import unittest
from update_playlist import CHANNELS, match_channel, norm, parse_m3u, allowed_url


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

    def test_url_allowlist_rejects_unsafe_scheme(self):
        self.assertFalse(allowed_url("file:///tmp/live.m3u8"))
        self.assertFalse(allowed_url("rtmp://example.com/live"))
        self.assertFalse(allowed_url("https://evil.example/live.m3u8"))


if __name__ == "__main__":
    unittest.main()
