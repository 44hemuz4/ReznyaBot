from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ... import __version__
from ...config import ConfigStore
from ...database import Database
from ...hardware import get_hardware_snapshot
from ...paths import LOG_DIR, PROJECT_ROOT
from ...runtime_tools import get_runtime_status
from .common import page_heading, panel
from ..probe import BackgroundProbe


class DiagnosticsPage(QWidget):
    content_ready = Signal()
    def __init__(self, database: Database, config: ConfigStore) -> None:
        super().__init__()
        self.database = database
        self.config = config
        self.probe = BackgroundProbe(self,self._show_result)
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
        self.refresh_button=refresh
        open_logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR))))
        self.values["app"].setText(f"Версия {__version__}")
        # The diagnostic page is lazy. No subprocesses on MainWindow construction.

    def refresh(self) -> None:
        if self.probe.start(self._collect):
            self.refresh_button.setEnabled(False)
            self.values["db"].setText("Проверяю…")

    def _collect(self, cancel):
        snapshot = get_hardware_snapshot(PROJECT_ROOT)
        if cancel.is_set(): return None
        from ...processing.local_ai import locate_ollama
        vision=("Ollama найден" if locate_ollama() else "Установка при первом умном задании")+" · "+str(self.config.get("vision_model","qwen2.5vl:3b"))
        media=get_runtime_status()
        if cancel.is_set(): return None
        try:
            integrity=self.database.integrity_check()
            db_status="OK · integrity_check" if integrity=="ok" else integrity
        except Exception as exc:
            db_status=f"Ошибка: {exc}"
        # Read only a bounded tail, never load an arbitrarily large log into RAM.
        log_path=LOG_DIR/"clipbot.log"
        try:
            if log_path.exists():
                with log_path.open("rb") as f:
                    f.seek(0,2);size=f.tell();f.seek(max(0,size-128*1024))
                    raw=f.read(128*1024)
                log="\n".join(raw.decode("utf-8",errors="replace").splitlines()[-180:])
            else: log="Журнал пока пуст."
        except OSError as exc: log=f"Не удалось прочитать журнал: {exc}"
        return snapshot,vision,media,db_status,log

    def _show_result(self, result, error):
        self.refresh_button.setEnabled(True)
        if error or result is None:
            self.values["db"].setText(f"Ошибка проверки: {error or 'отменено'}")
            self.content_ready.emit()
            return
        snapshot,vision,runtime,db_status,log=result
        self.values["app"].setText(f"Версия {__version__}")
        for key in ("os", "python", "cpu", "ram", "gpu_name", "gpu_memory", "disk_free"):
            self.values[key].setText(snapshot.get(key, "—"))
        self.values["vision"].setText(vision)
        self.values["ffmpeg"].setText(runtime["ffmpeg_status"])
        self.values["ffmpeg"].setToolTip(runtime["ffmpeg_path"] or "FFmpeg не найден")
        self.values["ffprobe"].setText(runtime["ffprobe_status"])
        self.values["ffprobe"].setToolTip(runtime["ffprobe_path"] or "FFprobe не найден")
        self.values["deno"].setText(runtime["deno_status"])
        self.values["deno"].setToolTip(runtime["deno_path"] or "Deno не найден")
        self.values["db"].setText(db_status)
        self.log_view.setPlainText(log)
        self.content_ready.emit()
