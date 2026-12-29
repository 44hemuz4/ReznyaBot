"""Tests for the localized update prompt, independent of OS language."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QDialog
    from clipbot.ui.update_ui import UpdateDialog
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 not installed")
class UpdateDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dialog = UpdateDialog(None, "0.3.1", "Описание релиза")

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()

    def test_russian_labels_and_details(self):
        d = self.dialog
        self.assertEqual(d.yes_button.text(), "Да")
        self.assertEqual(d.no_button.text(), "Нет")
        self.assertTrue(d.no_button.isDefault())
        self.assertEqual(d.details_button.text(), "Показать подробности")
        self.assertTrue(d.details.isHidden())
        d.details_button.click()
        self.assertFalse(d.details.isHidden())
        self.assertEqual(d.details.toPlainText(), "Описание релиза")
        self.assertEqual(d.details_button.text(), "Скрыть подробности")
        d.details_button.click()
        self.assertTrue(d.details.isHidden())
        self.assertEqual(d.details_button.text(), "Показать подробности")

    def test_accept(self):
        self.dialog.yes_button.click()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)

    def test_reject(self):
        self.dialog.no_button.click()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Rejected)
