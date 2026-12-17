import argparse
import asyncio
import json
import logging
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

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
    redirect_count: int = 0


async def fetch(session, url: str):
    if not allowed_url(url):
        return None
    started = asyncio.get_running_loop().time()
    try:
        async with session.get(url, headers={"User-Agent": UA, "Accept": "*/*"}, timeout=aiohttp.ClientTimeout(total=12), allow_redirects=True) as response:
            if response.status != 200:
                return None
            body = await response.text(errors="replace")
            latency = (asyncio.get_running_loop().time() - started) * 1000
            if "#EXTM3U" not in body:
                return None
            redirect_count = len(response.history)
            if redirect_count > 2:
                return None
            if latency >= 3000:
                return None
            score = 100 if "#EXT-X-STREAM-INF" in body or "#EXT-X-MEDIA-SEQUENCE" in body else 70
            resolution = "unknown"
            match = re.search(r"RESOLUTION=(\d+x\d+)", body)
            if match:
                resolution = match.group(1)
                width = int(resolution.split("x")[0])
                score += min(width // 180, 20)
            return Result(str(response.url), latency, score, resolution, redirect_count)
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


def build_m3u(healthy, candidate_pool):
    lines = ['#EXTM3U url-tvg="https://epgshare01.online"']
    for index, channel in enumerate(CHANNELS, 1):
        name = channel["name"].strip()
        logo = channel["logo"].strip()
        tvg_id = channel.get("tvg_id", f"{index}")
        results = healthy[channel["name"]][:2]
        if not results:
            fallback_urls = candidate_pool.get(channel["name"], [])
            if not fallback_urls:
                continue
            results = [Result(fallback_urls[0], 12000, 0)]
        for result in results:
            lines.extend([
                f'#EXTINF:-1 tvg-id="{tvg_id}" tvg-name="{name}" tvg-logo="{logo}" group-title="ULUSAL",{name}',
                result.url,
                "#EXTVLCOPT:http-user-agent=Mozilla/5.0",
            ])
    return "\n".join(lines) + "\n"


async def run():
    current_path = ROOT / "tr_ulusal.m3u"
    current_content = current_path.read_text(encoding="utf-8") if current_path.exists() else ""
    current_records = parse_m3u(current_content)
    sticky_candidates = {channel["name"]: [] for channel in CHANNELS}
    for header, url in current_records:
        name_match = re.search(r'tvg-name="([^"]*)"', header)
        name = name_match.group(1) if name_match else re.sub(r'^#EXTINF:[^,]*,', "", header).strip()
        channel = match_channel(name)
        if channel:
            sticky_candidates[channel["name"]].append(url)

    connector = make_connector()
    async with aiohttp.ClientSession(connector=connector) as session:
        sticky = await validate_all(sticky_candidates)
        needs_fallback = [name for name in sticky if len(sticky[name]) < 2]
        harvested = await harvest(session) if needs_fallback else {name: [] for name in sticky}
    added_candidates = {channel["name"]: [] for channel in CHANNELS}
    for channel in CHANNELS:
        name = channel["name"]
        sticky_urls = {item.url for item in sticky[name]}
        added_candidates[name] = [
            url for url in dict.fromkeys(harvested.get(name, []))
            if url not in sticky_urls
        ]
    added = await validate_all(added_candidates)

    healthy = {}
    replaced = []
    for channel in CHANNELS:
        name = channel["name"]
        results = sticky[name] + added[name]
        seen = set()
        healthy[name] = []
        for item in sorted(results, key=lambda value: (-value.score, value.latency)):
            if item.url not in seen:
                seen.add(item.url)
                healthy[name].append(item)
            if len(healthy[name]) == 2:
                break
        if not sticky[name] and healthy[name]:
            replaced.append(name)
        elif sticky[name] and healthy[name] and sticky[name][0].url != healthy[name][0].url:
            replaced.append(name)

    candidate_pool = {
        channel["name"]: [
            item.url for item in (sticky[channel["name"]] + added[channel["name"]])
        ] + harvested.get(channel["name"], [])
        for channel in CHANNELS
    }
    content = build_m3u(healthy, candidate_pool)
    (ROOT / "tr_ulusal.m3u").write_text(content, encoding="utf-8")
    active_names = [channel["name"] for channel in CHANNELS if healthy[channel["name"]]]
    fallback_count = sum(min(len(healthy[channel["name"]]), 2) for channel in CHANNELS)
    checked_at = datetime.now().astimezone().isoformat(timespec="seconds")
    replaced_text = ", ".join(replaced) if replaced else "Yok"
    status_lines = [
        "# CANLI DURUM RAPORU",
        "",
        f"- **Son kontrol:** `{checked_at}`",
        f"- **Aktif kanal:** `{len(active_names)}/{len(CHANNELS)} Aktif`",
        f"- **Toplam doğrulanmış akış:** `{fallback_count}`",
        f"- **Ana/yedek listesine eklenen veya değişen kanallar:** {replaced_text}",
        "",
        "## Kanal Durumu",
        "",
    ]
    for channel in CHANNELS:
        results = healthy[channel["name"]]
        if results:
            detail = f"{len(results)} akış"
        else:
            detail = "Aktif yedek bulunamadı"
        status_lines.append(f"- {channel['name']}: {detail}")
    (ROOT / "STATUS.md").write_text("\n".join(status_lines) + "\n", encoding="utf-8")

    progress_lines = [
        "# İLERLEME DURUMU — TR_IPTV_Otomasyon",
        "",
        f"- **Son Güncelleme:** {checked_at}",
        "- **Aktif Araç:** GitHub Actions / Yerel Python otomasyonu",
        "- **Mevcut Faz:** Hiremco uyumlu canlı M3U üretimi",
        "",
        "## Tamamlanan",
        "- [x] Sticky URL kontrolü ve 3 saniye eşiği uygulandı.",
        "- [x] Her kanalda en fazla 2 doğrulanmış akış üretildi.",
        "- [x] `#EXTVLCOPT:http-user-agent=Mozilla/5.0` uyumluluk satırı ekleniyor.",
        "- [x] EPG ve logo etiketleri Hiremco uyumlu biçimde güncelleniyor.",
        "- [x] STATUS.md canlı durum raporu üretiliyor.",
        "",
        "## Canlı Durum",
        f"- Aktif kanal: {len(active_names)}/{len(CHANNELS)}",
        f"- Değişen veya yedeklenen kanallar: {replaced_text}",
        "",
    ]
    (ROOT / "PROGRESS.md").write_text("\n".join(progress_lines) + "\n", encoding="utf-8")

    for channel in CHANNELS:
        results = healthy[channel["name"]]
        status = results[0].url if results else "UNAVAILABLE"
        print(f"{channel['name']}: {status}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run())
