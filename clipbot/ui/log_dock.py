"""Compact, live view of local logs without a console window."""
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDockWidget, QHBoxLayout,
    QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..paths import LOG_DIR


def read_log_tail(path: Path, limit: int = 128 * 1024) -> str:
    """Read only the latest bytes; tolerate rotation and incomplete UTF-8."""
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            offset = max(0, size - limit)
            stream.seek(offset)
            data = stream.read(limit)
        if offset and b"\n" in data:
            data = data.split(b"\n", 1)[1]
        # PowerShell can emit UTF-16 for redirected output.
        if not offset and data.startswith(b"\xff\xfe"):
            return data.decode("utf-16", errors="replace")
        return data.decode("utf-8-sig", errors="replace")
    except FileNotFoundError:
        return "Журнал пока пуст."
    except OSError as exc:
        return f"Не удалось прочитать журнал: {exc}"


class LogDock(QDockWidget):
    def __init__(self, parent=None, log_dir=LOG_DIR):
        super().__init__("Журнал работы", parent)
        self.log_dir = Path(log_dir)
        self._last_text = None
        self.setObjectName("LiveLogDock")
        self.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 4, 10, 8)
        row = QHBoxLayout()
        self.source = QComboBox()
        for label, file in [
            ("Приложение", "clipbot.log"), ("Запуск и обновления", "launcher.log"),
            ("Нейросеть анализа", "ollama.log"), ("Генератор превью", "preview_runtime.log"),
            ("Ярлык Windows", "shortcut.log"),
        ]:
            self.source.addItem(label, file)
        row.addWidget(self.source)
        self.follow = QCheckBox("Следить за новыми записями")
        self.follow.setChecked(True)
        row.addWidget(self.follow)
        row.addStretch()
        copy = QPushButton("Копировать")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.viewer.toPlainText()))
        row.addWidget(copy)
        folder = QPushButton("Папка журналов")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.log_dir))))
        row.addWidget(folder)
        layout.addLayout(row)
        self.viewer = QPlainTextEdit()
        self.viewer.setReadOnly(True)
        self.viewer.setMinimumHeight(90)
        self.viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.viewer.setPlaceholderText("Здесь появятся записи работы приложения")
        layout.addWidget(self.viewer)
        self.setWidget(panel)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.visibilityChanged.connect(self._visibility)
        self.source.currentIndexChanged.connect(self.refresh)

    def _visibility(self, visible):
        if visible:
            self.refresh()
            self.timer.start()
        else:
            self.timer.stop()

    def refresh(self):
        text = read_log_tail(self.log_dir / self.source.currentData())
        if text == self._last_text:
            return
        self._last_text = text
        scrollbar = self.viewer.verticalScrollBar()
        previous = scrollbar.value()
        self.viewer.setPlainText(text)
        if self.follow.isChecked():
            self.viewer.moveCursor(QTextCursor.MoveOperation.End)
        else:
            scrollbar.setValue(previous)
