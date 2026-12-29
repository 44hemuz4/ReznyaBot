import os
import struct
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipbot.windows_shell import APP_USER_MODEL_ID

ROOT = Path(__file__).resolve().parents[1]

try:
    from PySide6.QtWidgets import QApplication, QMainWindow
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from clipbot.ui.log_dock import LogDock, read_log_tail
except ImportError:
    QApplication = None


class WindowsAssetsTests(unittest.TestCase):
    def test_icon_sizes(self):
        data = (ROOT / "clipbot/assets/reznyabot.ico").read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = {data[6 + i * 16] or 256 for i in range(count)}
        self.assertTrue({16, 32, 48, 256}.issubset(sizes))

    def test_launch_contract(self):
        shortcut = (ROOT / "scripts/create_shortcut.ps1").read_text(encoding="utf-8-sig")
        self.assertIn(APP_USER_MODEL_ID, shortcut)
        self.assertIn("РезняБот.lnk", shortcut)
        self.assertIn("reznyabot.ico", shortcut)
        self.assertIn("launch.vbs", shortcut)
        launcher = (ROOT / "scripts/launch.vbs").read_text()
        self.assertIn("shell.Run(command, 0, True)", launcher)
        self.assertIn("start.ps1", launcher)


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class LogDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_ico_load(self):
        self.assertFalse(QIcon(str(ROOT / "clipbot/assets/reznyabot.ico")).isNull())

    def test_tail_and_live_panel(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            log = path / "clipbot.log"
            log.write_text("старое\n" * 100 + "последняя запись\n", encoding="utf-8")
            self.assertIn("последняя запись", read_log_tail(log, 100))
            self.assertLess(len(read_log_tail(log, 100)), 100)
            self.assertIn("пуст", read_log_tail(path / "nonexistent"))
            window = QMainWindow()
            dock = LogDock(window, path)
            window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
            window.show()
            dock.show()
            dock.refresh()
            self.assertIn("последняя запись", dock.viewer.toPlainText())
            log.write_text("новая строка", encoding="utf-8")
            dock.refresh()
            self.assertEqual(dock.viewer.toPlainText(), "новая строка")
            dock.source.setCurrentIndex(1)
            self.assertIn("пуст", dock.viewer.toPlainText())
            dock.hide()
            self.assertFalse(dock.timer.isActive())
            window.close()
