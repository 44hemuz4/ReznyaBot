import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch
try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage
    from PySide6.QtCore import QEventLoop, QTimer
except ImportError:
    QApplication = None
else:
    from clipbot.ui.pages.publishing import PublishingPage
    from clipbot.services.publication_ai import MetadataResult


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

    def save_publication_draft(self, cid, draft):
        self.get_clip(cid)["publication_draft_json"] = json.dumps(draft)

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


    def test_ai_fills_and_persists_metadata(self):
        result = MetadataResult(("Клип 1", "Клип 2", "Клип 3"), "Описание момента.", ("#shorts", "#dota"), 3)
        loop = QEventLoop()
        self.page.ai_finished.connect(loop.quit)
        with patch("clipbot.ui.pages.publishing.generate_metadata", return_value=result):
            self.page.start_ai()
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
        self.assertFalse(self.page.ai_busy)
        self.assertEqual(self.page.title.text(), "Клип 1")
        self.assertEqual(self.page.description.toPlainText(), "Описание момента.\n\n#shorts #dota")
        self.page.select_variant(1)
        self.page.copy_hashtags()
        self.assertEqual(self.app.clipboard().text(), "#shorts #dota")
        self.page._store_draft()
        reopened = PublishingPage(self.service)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.title.text(), "Клип 2")
        self.assertEqual(reopened.variants.count(), 3)

    def test_ai_blocks_when_queue_active(self):
        self.page.can_generate = lambda: False
        with patch("clipbot.ui.pages.publishing.generate_metadata") as generate:
            self.page.start_ai()
        self.assertFalse(self.page.ai_busy)
        generate.assert_not_called()
        self.assertIn("паузу", self.page.ai_status.text())

    def test_ai_error_keeps_draft(self):
        self.page.title.setText("Мой заголовок")
        self.page.description.setPlainText("Мой текст")
        loop = QEventLoop()
        self.page.ai_finished.connect(loop.quit)
        with patch("clipbot.ui.pages.publishing.generate_metadata", side_effect=ValueError("Ошибка модели")):
            self.page.start_ai()
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
        self.assertEqual(self.page.title.text(), "Мой заголовок")
        self.assertEqual(self.page.description.toPlainText(), "Мой текст")
        self.assertIn("Ошибка модели", self.page.ai_status.text())


    def test_ai_cancellation_keeps_draft(self):
        self.page.title.setText("Мой заголовок")
        def fake(clip, model, tone, check, report, prior):
            # Wait cooperatively for cancellation without using a model.
            import time
            for _ in range(100):
                check()
                time.sleep(.01)
            return MetadataResult(("Новый",), "Новый текст", ("#shorts",), 0)
        loop = QEventLoop()
        self.page.ai_finished.connect(loop.quit)
        with patch("clipbot.ui.pages.publishing.generate_metadata", side_effect=fake):
            self.page.start_ai()
            self.page.cancel_ai()
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
        self.assertFalse(self.page.ai_busy)
        self.assertEqual(self.page.title.text(), "Мой заголовок")
        self.assertIn("отменено", self.page.ai_status.text())
