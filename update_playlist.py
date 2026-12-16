import argparse
import asyncio
import json
import logging
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import truststore

truststore.inject_into_ssl()

import aiohttp

ROOT = Path(__file__).resolve().parent
CHANNELS = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
SOURCE_URLS = (
    "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u",
    "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8",
)
ALLOWED_HOSTS = (
    "trt.com.tr", "turknet.ercdn.net", "daioncdn.net", "ercdn.net",
    "dogus-live.daioncdn.net", "dogus.daioncdn.net", "tv8.daioncdn.net",
    "kanal7-live.daioncdn.net", "beyaztv-live.daioncdn.net",
    "demiroren.daioncdn.net", "tgrthaber.com", "githubusercontent.com",
    "github.io", "raw.githubusercontent.com", "duhnet.tv", "blutv.com",
    "mncdn.com", "85.117.61.84", "217.174.229.138",
)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
LOCAL_ADDRESS = os.environ.get("IPTV_LOCAL_ADDRESS")


def make_connector():
    options = {"limit": 8}
    if LOCAL_ADDRESS:
        options["local_addr"] = (LOCAL_ADDRESS, 0)
    return aiohttp.TCPConnector(**options)


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.upper().replace("İ", "I").replace("ı", "I")
    return re.sub(r"[^A-Z0-9]+", "", value)


def match_channel(name: str):
    name = re.sub(r"\s*\([^)]*\)", "", name)
    name = re.sub(r"\s*\[[^]]*\]", "", name)
    target = norm(name)
    best = None
    best_score = 0
    for channel in CHANNELS:
        for alias in channel["aliases"]:
            alias_norm = norm(alias)
            if target == alias_norm:
                return channel
            if target.startswith(alias_norm + " ") or alias_norm.startswith(target + " "):
                score = len(set(alias_norm.split()) & set(target.split()))
                if score > best_score:
                    best, best_score = channel, score
    return best


def parse_m3u(text: str):
    records = []
    header = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF"):
            header = line
        elif line.startswith("#"):
            continue
        elif header:
            records.append((header, line))
            header = ""
    return records


def allowed_url(url: str) -> bool:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname or ""
    return any(host == item or host.endswith("." + item) for item in ALLOWED_HOSTS)


@dataclass
class Result:
    url: str
    latency: float
    score: int
    resolution: str = "unknown"


async def fetch(session, url: str):
    if not allowed_url(url):
        return None
    started = asyncio.get_running_loop().time()
    try:
        async with session.get(url, headers={"User-Agent": UA, "Accept": "*/*"}, timeout=aiohttp.ClientTimeout(total=12), allow_redirects=True) as response:
            if response.status not in range(200, 400):
                return None
            body = await response.text(errors="replace")
            latency = (asyncio.get_running_loop().time() - started) * 1000
            if "#EXTM3U" not in body and ".m3u8" not in url:
                return None
            score = 100 if "#EXT-X-STREAM-INF" in body or "#EXT-X-MEDIA-SEQUENCE" in body else 70
            resolution = "unknown"
            match = re.search(r"RESOLUTION=(\d+x\d+)", body)
            if match:
                resolution = match.group(1)
                width = int(resolution.split("x")[0])
                score += min(width // 180, 20)
            return Result(str(response.url), latency, score, resolution)
    except Exception:
        return None


async def harvest(session):
    candidates = {channel["name"]: [] for channel in CHANNELS}
    for channel in CHANNELS:
        if allowed_url(channel["official"]):
            candidates[channel["name"]].append(channel["official"])

    for source in SOURCE_URLS:
        try:
            async with session.get(source, headers={"User-Agent": UA}, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status != 200:
                    continue
                text = await response.text(errors="replace")
        except Exception:
            continue
        for header, url in parse_m3u(text):
            name_match = re.search(r'tvg-name="([^"]*)"', header)
            name = name_match.group(1) if name_match else re.sub(r'^#EXTINF:[^,]*,', "", header).strip()
            channel = match_channel(name)
            if channel and allowed_url(url):
                candidates[channel["name"]].append(url)
    return candidates


async def validate_all(candidates):
    connector = make_connector()
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = []
        keys = []
        for name, urls in candidates.items():
            for url in dict.fromkeys(urls):
                tasks.append(fetch(session, url))
                keys.append(name)
        results = await asyncio.gather(*tasks)
    healthy = {channel["name"]: [] for channel in CHANNELS}
    for name, result in zip(keys, results):
        if result:
            healthy[name].append(result)
    for name in healthy:
        healthy[name].sort(key=lambda item: (-item.score, item.latency))
    return healthy


def build_m3u(healthy, candidates):
    lines = ['#EXTM3U x-tvg-url="https://epg.kanya.io/us/guide.xml.gz"']
    for index, channel in enumerate(CHANNELS, 1):
        name = channel["name"].strip()
        logo = channel["logo"].strip()
        if not healthy[channel["name"]]:
            logging.warning("No live result: keeping reviewed fallback for %s", name)
            urls = candidates[channel["name"]]
            if not urls:
                raise RuntimeError(f"No fallback candidate for {name}")
            selected_url = urls[0]
        else:
            selected_url = healthy[channel["name"]][0].url
        lines.extend([
            f'#EXTINF:-1 tvg-id="{index}" tvg-name="{name}" tvg-logo="{logo}" group-title="TR Ulusal",{name}',
            selected_url,
        ])
    return "\n".join(lines) + "\n"


async def run():
    connector = make_connector()
    async with aiohttp.ClientSession(connector=connector) as session:
        candidates = await harvest(session)
    healthy = await validate_all(candidates)
    content = build_m3u(healthy, candidates)
    (ROOT / "tr_ulusal.m3u").write_text(content, encoding="utf-8")
    for channel in CHANNELS:
        results = healthy[channel["name"]]
        status = results[0].url if results else "UNAVAILABLE"
        print(f"{channel['name']}: {status}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run())
