import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class FeedLayoutTests(unittest.TestCase):
    def test_feed_uses_tiktok_style_vertical_actions_and_portrait_canvas(self):
        source = (ROOT / "clipbot/ui/pages/clips.py").read_text(encoding="utf-8")
        self.assertIn('"Для тебя"', source)
        self.assertIn('"FeedLikeButton"', source)
        self.assertIn('"FeedDislikeButton"', source)
        self.assertIn('"FeedDownloadButton"', source)
        self.assertIn("geometry = feed_geometry(self.width(), self.height()-80)", source)

    def test_feed_supports_wheel_swipe_and_keyboard_navigation(self):
        source = (ROOT / "clipbot/ui/pages/clips.py").read_text(encoding="utf-8")
        self.assertIn("def wheelEvent", source)
        self.assertIn("def mouseReleaseEvent", source)
        self.assertIn("Qt.Key.Key_Down", source)
        self.assertIn("Qt.Key.Key_Up", source)

    def test_feed_keeps_feedback_and_download_actions(self):
        source = (ROOT / "clipbot/ui/pages/clips.py").read_text(encoding="utf-8")
        self.assertIn("self.clip_service.save_feedback(clip_id, rating, reason)", source)
        self.assertIn("self.clip_service.feedback_for_clip(clip_id)", source)
        self.assertIn("QFileDialog.getSaveFileName", source)

    def test_old_dropdown_selector_is_removed(self):
        source = (ROOT / "clipbot/ui/pages/clips.py").read_text(encoding="utf-8")
        self.assertIn("self.filter=QComboBox()", source)
        self.assertIn("self.sort=QComboBox()", source)
        self.assertNotIn("clip_selector", source)

    def test_application_version_matches_release(self):
        source = (ROOT / "clipbot/__init__.py").read_text(encoding="utf-8")
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertIn(f'__version__ = "{version}"', source)
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_main_window_activates_and_deactivates_feed(self):
        source = (ROOT / "clipbot/ui/main_window.py").read_text(encoding="utf-8")
        self.assertIn("self.clips.activate()", source)
        self.assertIn("self.clips.deactivate()", source)

    def test_changed_python_files_parse(self):
        for relative in (
            "clipbot/ui/pages/clips.py",
            "clipbot/ui/main_window.py",
            "clipbot/ui/pages/settings.py",
            "clipbot/app.py",
            "clipbot/config.py",
            "clipbot/ui/styles.py",
        ):
            ast.parse((ROOT / relative).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
