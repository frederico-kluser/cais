import unittest

from cais.links import canonical_url

VIDEO = "A-b_c012345"
LIST = "PL01-Ab_CDefg1234567890hijklmnopqrs"
WATCH_URL = f"https://www.youtube.com/watch?v={VIDEO}"
LIST_URL = f"https://www.youtube.com/playlist?list={LIST}"


class LinkTests(unittest.TestCase):
    def test_video_forms(self):
        for link in (
            WATCH_URL,
            f"  HTTP://YouTube.COM/watch/?t=5&v={VIDEO}#section  ",
            f"youtu.be/{VIDEO}?si=abc",
            f"m.youtube.com/shorts/{VIDEO}/",
            f"https://www.youtube.com/live/{VIDEO}",
            f"music.youtube.com/watch?v={VIDEO}&feature=share",
            f"https://youtube.com/embed/{VIDEO}?start=3",
        ):
            with self.subTest(link=link):
                self.assertEqual(canonical_url(link), WATCH_URL)
                self.assertEqual(canonical_url(link, "video"), WATCH_URL)
                with self.assertRaises(ValueError):
                    canonical_url(link, "playlist")

    def test_playlist_forms(self):
        for link in (
            LIST_URL,
            f"youtube.com/watch?list={LIST}",
            f"m.youtube.com/playlist/?list={LIST}&si=abc",
            f"https://www.youtube.com/embed/videoseries?list={LIST}",
            f"https://youtube.com/embed/?listType=playlist&list={LIST}",
        ):
            with self.subTest(link=link):
                self.assertEqual(canonical_url(link), LIST_URL)
                self.assertEqual(canonical_url(link, "playlist"), LIST_URL)
                with self.assertRaises(ValueError):
                    canonical_url(link, "video")

    def test_mixed_link(self):
        for link in (
            f"{WATCH_URL}&list={LIST}&index=4",
            f"https://youtu.be/{VIDEO}?list={LIST}&si=demo",
            f"music.youtube.com/watch?list={LIST}&v={VIDEO}",
            f"youtube.com/shorts/{VIDEO}?list={LIST}",
        ):
            with self.subTest(link=link):
                self.assertEqual(canonical_url(link), LIST_URL)
                self.assertEqual(canonical_url(link, "playlist"), LIST_URL)
                self.assertEqual(canonical_url(link, "video"), WATCH_URL)

    def test_rejects_untrusted_hosts_and_schemes(self):
        for link in (
            "http://127.0.0.1",
            "http://[::1]",
            "https://www.youtube.com.evil.invalid",
            "https://youtube.com@evil.invalid",
            "https://evil.invalid@youtube.com",
            "https://youtube.com:443",
            "https://youtu.be:8080",
            "http://www.you\ntube.com",
            "https://evil.invalid\\@youtube.com",
            "https://[youtube.com",
            "ftp://youtube.com",
            "javascript:youtube.com",
            "file:///youtube.com",
        ):
            with self.subTest(link=link), self.assertRaises(ValueError):
                canonical_url(f"{link}/watch?v={VIDEO}")

    def test_rejects_invalid_inputs_and_ambiguous_identifiers(self):
        for link in (
            None,
            12,
            [],
            "",
            " ",
            VIDEO,
            "x" * 8193,
            "youtube.com",
            "youtube.com/watch",
            "youtube.com/watch?v=short",
            "youtube.com/watch?v=1234567890á",
            "youtube.com/playlist?list=",
            "youtube.com/playlist?list=AB%2FCD",
            "youtube.com/watch?v=0123456789%0A",
            "youtube.com/playlist?list=" + "a" * 129,
            f"youtube.com/redirect?v={VIDEO}",
            f"youtu.be/{VIDEO}/another",
            f"{WATCH_URL}&v={VIDEO}",
            f"{LIST_URL}&list=other",
            f"{WATCH_URL}&list=%26",
            f"youtu.be/{VIDEO}?v=12345678901",
            f"youtube.com/watch?v={VIDEO}x",
            f"youtube.com/shorts/{VIDEO}/extra",
            f"{WATCH_URL}&" + "extra=x&" * 120,
        ):
            with self.subTest(link=link), self.assertRaises(ValueError):
                canonical_url(link)
        with self.assertRaises(ValueError):
            canonical_url(WATCH_URL, "other")


if __name__ == "__main__":
    unittest.main()
