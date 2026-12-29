import unittest

from clipbot.validators import identify_source


class IdentifySourceTests(unittest.TestCase):
    def test_youtube_urls(self):
        self.assertEqual(identify_source("https://www.youtube.com/watch?v=abc"), "youtube")
        self.assertEqual(identify_source("youtu.be/abc"), "youtube")

    def test_twitch_urls(self):
        self.assertEqual(identify_source("https://www.twitch.tv/someone/video/123"), "twitch")
        self.assertEqual(identify_source("https://clips.twitch.tv/example"), "twitch")

    def test_unsupported_urls(self):
        self.assertIsNone(identify_source("https://example.com/video"))
        self.assertIsNone(identify_source(""))
        self.assertIsNone(identify_source("not a url"))
        self.assertIsNone(identify_source("ftp://youtube.com/video"))


if __name__ == "__main__":
    unittest.main()
