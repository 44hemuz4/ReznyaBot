from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ... import __version__
from ...config import ConfigStore
from ...database import Database
from ...hardware import get_hardware_snapshot
from ...paths import LOG_DIR, PROJECT_ROOT
from ...runtime_tools import get_runtime_status
from .common import page_heading, panel


class DiagnosticsPage(QWidget):
    def __init__(self, database: Database, config: ConfigStore) -> None:
        super().__init__()
        self.database = database
        self.config = config
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading("Диагностика", "Сведения о системе, состоянии SQLite и журнале приложения."))
        status, status_layout = panel("Состояние компонентов", self)
        self.values: dict[str, QLabel] = {}
        grid = QGridLayout()
        entries = [
            ("app", "РезняБот"), ("os", "Операционная система"),
            ("python", "Python"), ("cpu", "Процессор"),
            ("ram", "ОЗУ"), ("gpu_name", "GPU"),
            ("gpu_memory", "VRAM"), ("disk_free", "Свободно на диске"),
            ("db", "SQLite"),
            ("ffmpeg", "FFmpeg"), ("ffprobe", "FFprobe"),
            ("deno", "Deno"), ("vision","Локальный AI"),
        ]
        for index, (key, title) in enumerate(entries):
            row, col = divmod(index, 2)
            label = QLabel("—")
            label.setWordWrap(True)
            self.values[key] = label
            caption = QLabel(title)
            caption.setObjectName("Muted")
            grid.addWidget(caption, row, col * 2)
            grid.addWidget(label, row, col * 2 + 1)
        status_layout.addLayout(grid)
        root.addWidget(status)

        logs, logs_layout = panel("Последние записи журнала", self)
        actions = QGridLayout()
        refresh = QPushButton("Обновить диагностику")
        open_logs = QPushButton("Открыть папку логов")
        actions.addWidget(refresh, 0, 0)
        actions.addWidget(open_logs, 0, 1)
        logs_layout.addLayout(actions)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(300)
        self.log_view.setMinimumHeight(190)
        logs_layout.addWidget(self.log_view)
        root.addWidget(logs, 1)
        refresh.clicked.connect(self.refresh)
        open_logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR))))
        self.refresh()

    def refresh(self) -> None:
        snapshot = get_hardware_snapshot(PROJECT_ROOT)
        self.values["app"].setText(f"Версия {__version__}")
        for key in ("os", "python", "cpu", "ram", "gpu_name", "gpu_memory", "disk_free"):
            self.values[key].setText(snapshot.get(key, "—"))
        from ...processing.local_ai import locate_ollama
        self.values["vision"].setText(("Ollama найден" if locate_ollama() else "Установка при первом умном задании")+" · "+str(self.config.get("vision_model","qwen2.5vl:3b")))
        runtime = get_runtime_status()
        self.values["ffmpeg"].setText(runtime["ffmpeg_status"])
        self.values["ffmpeg"].setToolTip(runtime["ffmpeg_path"] or "FFmpeg не найден")
        self.values["ffprobe"].setText(runtime["ffprobe_status"])
        self.values["ffprobe"].setToolTip(runtime["ffprobe_path"] or "FFprobe не найден")
        self.values["deno"].setText(runtime["deno_status"])
        self.values["deno"].setToolTip(runtime["deno_path"] or "Deno не найден")
        try:
            integrity = self.database.integrity_check()
            self.values["db"].setText("OK · integrity_check" if integrity == "ok" else integrity)
        except Exception as exc:  # diagnostics must show failures rather than crash the page
            self.values["db"].setText(f"Ошибка: {exc}")
        log_path = LOG_DIR / "clipbot.log"
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else "Журнал пока пуст."
        except OSError as exc:
            text = f"Не удалось прочитать журнал: {exc}"
        self.log_view.setPlainText("\n".join(text.splitlines()[-180:]))
