import os
import unittest
from unittest.mock import patch, Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipbot.config import DEFAULT_CONFIG

try:
    from PySide6.QtWidgets import QApplication, QMainWindow
    from clipbot.ui.notifications import JobNotifier
except ImportError:
    QApplication = None


class NotificationConfigTests(unittest.TestCase):
    def test_enabled_by_default(self):
        self.assertIs(DEFAULT_CONFIG["desktop_notifications"], True)


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class NotificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QMainWindow()
        self.config = {"desktop_notifications": True}
        self.tray = Mock()
        self.tray.isSystemTrayAvailable.return_value = True
        self.tray.supportsMessages.return_value = True
        self.tray.isVisible.return_value = True
        with patch("clipbot.ui.notifications.QSystemTrayIcon", return_value=self.tray):
            self.notifier = JobNotifier(self.window, self.config)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_completion_count(self):
        self.assertTrue(self.notifier.completed("abcdefgh123", 8))
        args = self.tray.showMessage.call_args.args
        self.assertIn("8", args[1])
        self.assertEqual(self.notifier.last_page, "clips")

    def test_zero_clips(self):
        self.notifier.completed("abcdefgh123", 0)
        self.assertIn("не найдено", self.tray.showMessage.call_args.args[1])
        self.assertEqual(self.notifier.last_page, "queue")

    def test_failure(self):
        self.notifier.failed("abcdefgh123")
        self.assertIn("Ошибка", self.tray.showMessage.call_args.args[0])
        self.assertEqual(self.notifier.last_page, "queue")

    def test_disabled_and_unsupported(self):
        self.config["desktop_notifications"] = False
        self.notifier.sync_enabled()
        self.tray.hide.assert_called()
        self.assertFalse(self.notifier.completed("abcdefgh123", 1))
        self.config["desktop_notifications"] = True
        self.tray.supportsMessages.return_value = False
        self.assertFalse(self.notifier.test_message())
        self.tray.showMessage.assert_not_called()

    def test_test_message(self):
        self.assertTrue(self.notifier.test_message())
        self.assertIn("Проверка", self.tray.showMessage.call_args.args[0])
        self.assertIsNone(self.notifier.last_page)

    def test_notification_click(self):
        self.notifier.completed("abcdefgh123", 2)
        self.window.show_page = Mock()
        with patch.object(self.notifier, "_restore") as restore:
            self.notifier._open_message()
            restore.assert_called_once()
        self.window.show_page.assert_called_once_with("clips")
