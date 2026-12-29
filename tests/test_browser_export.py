import tempfile
import unittest
import webbrowser
from pathlib import Path
from unittest.mock import patch

from clipbot.services.browser_export import existing_file, open_upload_page, tiktok_caption


class BrowserExportTests(unittest.TestCase):
    def test_existing_clip_with_spaces_and_cyrillic(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "мой клип.mp4"
            path.touch()
            self.assertEqual(existing_file(path), path.resolve())

    def test_rejects_missing_path_and_directory(self):
        with tempfile.TemporaryDirectory() as root:
            for path in (None, "", root, Path(root) / "missing.mp4"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    existing_file(path)

    def test_caption_preserves_text_and_hashtags(self):
        self.assertEqual(tiktok_caption(" Шутка ", "#dota\n#twitch"), "Шутка\n\n#dota\n#twitch")
        self.assertEqual(tiktok_caption("", "#dota"), "#dota")
        self.assertEqual(tiktok_caption("Название", " "), "Название")

    @patch("clipbot.services.browser_export.webbrowser.open_new_tab", return_value=True)
    def test_opens_only_official_upload_pages(self, browser):
        self.assertTrue(open_upload_page("youtube"))
        browser.assert_called_once_with("https://www.youtube.com/upload")
        browser.reset_mock()
        self.assertTrue(open_upload_page("tiktok"))
        browser.assert_called_once_with("https://www.tiktok.com/tiktokstudio/upload")

    @patch("clipbot.services.browser_export.webbrowser.open_new_tab", return_value=False)
    def test_browser_failure_is_reported(self, browser):
        self.assertFalse(open_upload_page("youtube"))

    @patch("clipbot.services.browser_export.webbrowser.open_new_tab", side_effect=webbrowser.Error("no browser"))
    def test_browser_exception_is_reported(self, browser):
        self.assertFalse(open_upload_page("youtube"))

    @patch("clipbot.services.browser_export.webbrowser.open_new_tab")
    def test_unknown_platform_never_opens_browser(self, browser):
        with self.assertRaises(ValueError):
            open_upload_page("unknown")
        browser.assert_not_called()
