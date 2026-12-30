import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage
except ImportError:
    QApplication = None
else:
    from clipbot.ui.pages.publishing import PublishingPage


class FakeService:
    def __init__(self, path):
        self.clips = [dict(id="a", title="Момент A", file_path=str(path), duration=30,
                           profile_name="Dota", streamer_profile_id="game", published=0),
                      dict(id="b", title="Момент B", file_path=str(path), duration=20,
                           profile_name="Chat", streamer_profile_id="chat", published=0)]

    def list_clips(self):
        return self.clips

    def get_clip(self, cid):
        return next((c for c in self.clips if c["id"] == cid), None)

    def set_published(self, cid, value):
        self.get_clip(cid)["published"] = int(value)


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class PublishingPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"video.mp4"
        self.path.write_bytes(b"video")
        self.service = FakeService(self.path)
        self.page = PublishingPage(self.service)
        self.addCleanup(self.page.close)

    def test_manual_export_and_publication_filter(self):
        with patch("clipbot.ui.pages.publishing.open_upload_page", return_value=True) as open_page:
            self.page.browser_export("youtube")
        open_page.assert_called_once_with("youtube")
        self.assertEqual(self.app.clipboard().text(), str(self.path.resolve()))
        self.assertEqual(self.service.clips[0]["published"], 0)
        self.page.toggle_published()
        self.assertEqual(self.service.clips[0]["published"], 1)
        self.page.state_filter.setCurrentIndex(self.page.state_filter.findData("unpublished"))
        self.assertEqual(self.page.clips.currentData(), "b")

    def test_drafts_and_ready_cover(self):
        cover = self.path.with_suffix(".png")
        image = QImage(120, 240, QImage.Format.Format_RGB32)
        image.fill(0xff00ccff)
        self.assertTrue(image.save(str(cover)))
        original = cover.read_bytes()
        self.page.title.setText("Мой заголовок")
        self.assertTrue(self.page.show_image(cover))
        self.page.channel.setCurrentIndex(self.page.channel.findData("chat"))
        self.assertEqual(self.page.title.text(), "Момент B")
        self.page.channel.setCurrentIndex(self.page.channel.findData("game"))
        self.assertEqual(self.page.title.text(), "Мой заголовок")
        self.assertEqual(self.page.image_path, str(cover))
        self.page.clear_cover()
        self.assertEqual(cover.read_bytes(), original)
        self.assertIsNone(self.page.image_path)

    def test_missing_video(self):
        self.path.unlink()
        self.page.refresh()
        self.assertFalse(self.page.youtube_button.isEnabled())
        self.assertFalse(self.page.tiktok_button.isEnabled())
