"""Actual Qt navigation and close path (runs in CI with PySide6)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
try:
    from PySide6.QtWidgets import QApplication
    from clipbot.ui.main_window import MainWindow, NAV_ITEMS
    from clipbot.ui.styles import stylesheet_for_theme
    from clipbot.ui.glass import GlassPanel
    from clipbot.database import Database
    from clipbot.config import ConfigStore
except ImportError:
    QApplication=None

@unittest.skipIf(QApplication is None,"PySide6 unavailable")
class EcosystemWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_navigation_and_close_even_with_legacy_tray_setting(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cfg=ConfigStore(root/"config.json")
            cfg.data.update(output_dir=str(root),temp_dir=str(root),close_to_tray=True)
            db=Database(root/"db.sqlite")
            self.app.setStyleSheet(stylesheet_for_theme("dark"))
            with patch("clipbot.ui.main_window.runtime") as owned, patch("clipbot.ui.update_ui.UpdateController.check"):
                window=MainWindow(db,cfg)
                window.resize(1080,720);window.show();self.app.processEvents()
                self.assertTrue(any(plate.isVisible() for plate in window.findChildren(GlassPanel)))
                start_generation=window.backdrop.generation
                for _,_,key in NAV_ITEMS:
                    window.show_page(key);self.app.processEvents()
                    self.assertEqual(window.stack.currentIndex(),window.page_indices[key])
                    self.assertEqual(window.nav_buttons[key].property("active"),"true")
                    button=window.nav_buttons[key]
                    self.assertTrue(button.parentWidget().rect().contains(button.geometry()))
                    self.assertEqual(window.backdrop.generation,start_generation)
                window._apply_theme("light");self.app.processEvents()
                self.assertEqual(window.backdrop.theme,"light")
                self.assertEqual(window.backdrop.generation,start_generation+1)
                window._apply_theme("dark");self.app.processEvents()
                self.assertEqual(window.backdrop.generation,start_generation+2)
                # Wait in tests only; the GUI itself never joins these probes.
                for probe in (window.dashboard.probe,window.diagnostics.probe):
                    if probe.thread:probe.thread.join(20)
                self.app.processEvents()
                worker=Mock()
                worker.isRunning.return_value=True
                window.worker=worker
                with patch("clipbot.ui.main_window.threading.Thread"):
                    window.close()
                self.assertTrue(window._closing)
                worker.pause.assert_called_once()
                owned.begin_close.assert_called_once()
                self.assertFalse(window.run_queue_requested)
                worker.isRunning.return_value=False
                window._finish_shutdown()
                self.app.processEvents()
                self.assertFalse(window.isVisible())
                owned.terminate.assert_called_once()
