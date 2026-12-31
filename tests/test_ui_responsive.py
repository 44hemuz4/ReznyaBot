import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import threading
import time
import unittest
try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QWidget
    from clipbot.ui.probe import BackgroundProbe
    from clipbot.ui.glass import GlassPanel,GlassBackdrop
    from clipbot.ui.styles import stylesheet_for_theme
except ImportError:
    QApplication=None

@unittest.skipIf(QApplication is None,"PySide6 unavailable")
class ResponsiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_slow_probe_does_not_block_qt_and_is_single_flight(self):
        parent=QWidget()
        results=[];entered=threading.Event();release=threading.Event();beats=[]
        probe=BackgroundProbe(parent,lambda result,error:results.append((result,error)))
        def slow(cancel):
            entered.set()
            release.wait(5)
            return "ready"
        try:
            self.assertTrue(probe.start(slow))
            self.assertTrue(entered.wait(2))
            self.assertFalse(probe.start(slow))
            QTimer.singleShot(0,lambda:beats.append("responsive"))
            self.app.processEvents()
            self.assertEqual(beats,["responsive"])
            self.assertEqual(results,[])
            probe.cancel()
        finally:
            release.set()
            if probe.thread:probe.thread.join(6)
        self.app.processEvents()
        self.assertFalse(probe.isRunning())
        self.assertEqual(results,[])

    def test_native_panels_have_no_python_paint_or_geometry_hooks(self):
        for cls in (GlassPanel,GlassBackdrop):
            for hook in ("paintEvent","resizeEvent","moveEvent","showEvent"):
                self.assertNotIn(hook,cls.__dict__)
        self.app.setStyleSheet(stylesheet_for_theme("dark"))
        backdrop=GlassBackdrop("dark")
        plate=GlassPanel(backdrop);plate.setObjectName("Panel");plate.resize(200,100)
        backdrop.resize(400,200);backdrop.show();self.app.processEvents()
        for i in range(10):
            backdrop.resize(400+i,200+i);self.app.processEvents()
        self.assertEqual(backdrop.generation,1)
        backdrop.close()
