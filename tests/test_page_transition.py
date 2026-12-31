"""Offscreen Qt coverage for one temporary flat transition layer."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import patch
try:
    from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtTest import QTest
    from clipbot.ui.page_transition import PageTransition
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class PageTransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_covered_until_ready_and_no_idle_animation(self):
        stack=QStackedWidget();stack.resize(400,300)
        stack.addWidget(QWidget());stack.addWidget(QWidget())
        stack.show();self.app.processEvents()
        cover=PageTransition(stack)
        try:
            with patch("clipbot.ui.page_transition.motion_enabled",return_value=True):
                cover.begin("dark")
                stack.setCurrentIndex(1);cover.raise_()
                self.assertTrue(cover.isVisible())
                self.assertFalse(cover.effect.isEnabled())
                cover.reveal()
                self.assertEqual(cover.animation.state(),QAbstractAnimation.State.Running)
                # A fast second navigation cancels the first animation.
                cover.begin("light")
                self.assertEqual(cover.animation.state(),QAbstractAnimation.State.Stopped)
                self.assertTrue(cover.isVisible())
                cover.reveal()
                QTest.qWait(250)
                self.assertTrue(cover.isHidden())
                self.assertFalse(cover.effect.isEnabled())
                self.assertFalse(cover.hint.isActive())
            with patch("clipbot.ui.page_transition.motion_enabled",return_value=False):
                cover.begin("dark");cover.reveal()
                self.assertTrue(cover.isHidden())
        finally:
            cover.finish();stack.close()
