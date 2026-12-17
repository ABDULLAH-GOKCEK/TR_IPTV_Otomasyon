import re
import unittest
from pathlib import Path
from update_playlist import CHANNELS, Result, allowed_url, build_m3u, match_channel, norm, parse_m3u


class ProjectTests(unittest.TestCase):
    def test_channel_count_and_order(self):
        self.assertEqual(len(CHANNELS), 17)
        self.assertEqual(CHANNELS[0]["name"], "TRT 1")
        self.assertEqual(CHANNELS[-1]["name"], "TV 8.5")

    def test_alias_matching(self):
        self.assertEqual(match_channel("A Haber")["name"], "ATV HABER (A Haber)")
        self.assertEqual(match_channel("A Spor")["name"], "ATV SPOR (A Spor)")
        self.assertEqual(match_channel("TRT1")["name"], "TRT 1")
        self.assertEqual(match_channel("TV85")["name"], "TV 8.5")
        self.assertEqual(match_channel("Kanal D (1080p)")["name"], "KANAL D")

    def test_m3u_parser(self):
        text = "#EXTM3U\n#EXTINF:-1 tvg-name=\"TRT 1\",TRT 1\nhttps://example.test/live.m3u8\n"
        records = parse_m3u(text)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0][1], "https://example.test/live.m3u8")

    def test_playlist_and_builder_emit_clean_m3u_tags(self):
        healthy = {
            channel["name"]: [
                Result(f"https://example.test/{index}-a.m3u8", 1, 100),
                Result(f"https://example.test/{index}-b.m3u8", 2, 90),
            ]
            for index, channel in enumerate(CHANNELS, 1)
        }
        candidates = {channel["name"]: [] for channel in CHANNELS}
        generated = build_m3u(healthy, candidates)
        checked_in = Path(__file__).with_name("tr_ulusal.m3u").read_text(encoding="utf-8")

        for content in (generated, checked_in):
            lines = content.splitlines()
            self.assertEqual(lines[0], '#EXTM3U url-tvg="https://epgshare01.online"')
            extinf_lines = [line for line in lines if line.startswith("#EXTINF")]
            self.assertGreaterEqual(len(extinf_lines), 17)
            self.assertLessEqual(len(extinf_lines), 34)
            self.assertTrue(all(not line.startswith("# EXTINF") for line in lines))
            self.assertTrue(all(not re.search(r'=\s+"', line) for line in extinf_lines))
            self.assertTrue(all(not re.search(r'="\s', line) for line in extinf_lines))
            self.assertTrue(all(line == "#EXTVLCOPT:http-user-agent=Mozilla/5.0"
                                for line in lines if line.startswith("#EXTVLCOPT")))
            self.assertTrue(all('tvg-id="' in line for line in extinf_lines))
            self.assertTrue(all('tvg-logo="' in line for line in extinf_lines))
            self.assertTrue(all('group-title="ULUSAL"' in line for line in extinf_lines))

    def test_url_allowlist_rejects_unsafe_scheme(self):
        self.assertFalse(allowed_url("file:///tmp/live.m3u8"))
        self.assertFalse(allowed_url("rtmp://example.com/live"))
        self.assertFalse(allowed_url("https://evil.example/live.m3u8"))


if __name__ == "__main__":
    unittest.main()
