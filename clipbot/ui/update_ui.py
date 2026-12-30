from pathlib import Path
from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)
from .. import __version__
from ..paths import PROJECT_ROOT
from .. import updater

class UpdateDialog(QDialog):
    """Update confirmation independent of the OS/Qt language."""

    def __init__(self, parent, version, notes):
        super().__init__(parent)
        self.setWindowTitle("Доступно обновление")
        self.setModal(True)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        label = QLabel(f"Версия {version} доступна. Скачать?")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)

        self.details_button = QPushButton("Показать подробности")
        self.details_button.setAutoDefault(False)
        layout.addWidget(self.details_button)
        self.details = QPlainTextEdit(notes or "Описание обновления отсутствует.")
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(180)
        self.details.hide()
        layout.addWidget(self.details)
        self.details_button.clicked.connect(self.toggle_details)

        buttons = QDialogButtonBox()
        self.yes_button = buttons.addButton("Да", QDialogButtonBox.ButtonRole.AcceptRole)
        self.no_button = buttons.addButton("Нет", QDialogButtonBox.ButtonRole.RejectRole)
        self.yes_button.setAutoDefault(False)
        self.no_button.setDefault(True)
        self.no_button.setFocus()
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def toggle_details(self):
        expanded = self.details.isHidden()
        self.details.setVisible(expanded)
        self.details_button.setText("Скрыть подробности" if expanded else "Показать подробности")
        if not expanded:
            self.adjustSize()


class UpdateTask(QThread):
    result=Signal(object); error=Signal(str)
    def __init__(self, info=None):
        super().__init__(); self.info=info
    def run(self):
        try:
            if self.info is None: self.result.emit(updater.check(__version__))
            else:
                path=PROJECT_ROOT/'logs'/'pending-update.zip'
                partial=path.with_suffix('.part')
                updater.download(self.info,partial)
                partial.replace(path)
                self.result.emit(path)
        except Exception as e: self.error.emit(str(e))

class UpdateController:
    def __init__(self, window, layout):
        self.window=window; self.task=None; self.manual=False
        self.button=QPushButton('Проверить обновления'); layout.addWidget(self.button)
        self.button.clicked.connect(lambda: self.check(True))
        QTimer.singleShot(3000,lambda:self.check(False))
    def check(self, manual):
        if self.task and self.task.isRunning(): return
        self.manual=manual; self.start(None)
    def start(self, info):
        self.button.setEnabled(False); self.task=UpdateTask(info)
        self.task.result.connect(self.done); self.task.error.connect(self.error)
        self.task.finished.connect(lambda:self.button.setEnabled(True)); self.task.start()
    def error(self, msg):
        if self.manual: QMessageBox.warning(self.window,'Обновления',msg)
    def done(self, info):
        if isinstance(info,Path):
            if self.window._cleanup_busy():
                QMessageBox.information(self.window,'Обновление','Архив скачан. Полностью выйди из программы (значок в трее → «Выйти») после завершения задач и запусти ярлык «РезняБот» или START.bat.'); return
            QMessageBox.information(self.window,'Обновление','Архив проверен. Полностью выйди из программы (значок в трее → «Выйти») и запусти ярлык «РезняБот» или START.bat для установки.'); return
        if info is None:
            if self.manual: QMessageBox.information(self.window,'Обновления','Установлена актуальная версия.')
            return
        if self.window._cleanup_busy(): return
        box = UpdateDialog(self.window, info[0], info[1])
        if box.exec() == QDialog.DialogCode.Accepted:
            self.manual=True; QTimer.singleShot(100,lambda:self.start(info))
