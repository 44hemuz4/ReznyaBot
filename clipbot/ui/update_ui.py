from pathlib import Path
from PySide6.QtCore import QThread, Signal, QTimer
from PySide6.QtWidgets import QMessageBox, QPushButton
from .. import __version__
from ..paths import PROJECT_ROOT
from .. import updater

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
                QMessageBox.information(self.window,'Обновление','Архив скачан. Закрой программу после завершения задач и запусти START.bat.'); return
            QMessageBox.information(self.window,'Обновление','Архив проверен. Закрой программу и запусти START.bat для установки.'); return
        if info is None:
            if self.manual: QMessageBox.information(self.window,'Обновления','Установлена актуальная версия.')
            return
        if self.window._cleanup_busy(): return
        box=QMessageBox(self.window); box.setWindowTitle('Доступно обновление'); box.setText(f'Версия {info[0]} доступна. Скачать?'); box.setDetailedText(info[1]); box.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No); box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec()==QMessageBox.StandardButton.Yes:
            self.manual=True; QTimer.singleShot(100,lambda:self.start(info))
