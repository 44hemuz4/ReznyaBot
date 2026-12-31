from __future__ import annotations

from PySide6.QtCore import QUrl, Signal, Qt
import threading
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ...config import ConfigStore
from ...services.library_service import LibraryService
from .common import page_heading, panel


class LibraryPage(QWidget):
    cleanup_requested = Signal(bool)
    scan_finished = Signal(object)
    content_ready = Signal()

    def __init__(self, config: ConfigStore, library_service: LibraryService, defer_refresh=False) -> None:
        super().__init__()
        self.config = config
        self.library_service = library_service
        self._async_scan = defer_refresh
        self._scan_running = False
        self._scan_again = False
        self.scan_finished.connect(self._receive_scan, Qt.ConnectionType.QueuedConnection)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading("Библиотека", "Готовые видео из выбранной папки экспорта."))
        card, layout = panel(parent=self)
        actions = QHBoxLayout()
        refresh = QPushButton("Обновить список")
        open_folder = QPushButton("Открыть папку")
        actions.addWidget(refresh)
        actions.addStretch(1)
        actions.addWidget(open_folder)
        layout.addLayout(actions)
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._open_selected)
        layout.addWidget(self.list_widget, 1)
        self.location_label = QLabel("")
        self.location_label.setObjectName("Muted")
        self.location_label.setWordWrap(True)
        layout.addWidget(self.location_label)
        root.addWidget(card, 1)
        clean_card, clean_layout = panel("Очистка хранилища", self)
        hint = QLabel("Удаляются только исходники, временные файлы и клипы РезняБота. Оценки, модели и настройки сохраняются.")
        hint.setWordWrap(True); clean_layout.addWidget(hint)
        clean_actions = QHBoxLayout()
        keep = QPushButton("Оставить только лайкнутые")
        keep.setToolTip("Удалить исходники стримов и все клипы без лайка")
        keep.setObjectName("WarningButton")
        purge = QPushButton("Очистить всё")
        purge.setToolTip("Удалить все исходники, временные файлы, клипы и задания")
        purge.setObjectName("DangerButton")
        keep.setMinimumHeight(44); purge.setMinimumHeight(44)
        clean_actions.addWidget(keep); clean_actions.addWidget(purge)
        clean_layout.addLayout(clean_actions); root.addWidget(clean_card)
        keep.clicked.connect(lambda: self.cleanup_requested.emit(True))
        purge.clicked.connect(lambda: self.cleanup_requested.emit(False))
        refresh.clicked.connect(self.refresh)
        open_folder.clicked.connect(self._open_folder)
        if not defer_refresh: self.refresh()

    def refresh(self) -> None:
        folder = self.config.path_value("output_dir")
        self.location_label.setText(f"Папка экспорта: {folder}")
        if not self._async_scan:
            try: self._apply_scan(self._scan(folder))
            except OSError as exc: QMessageBox.warning(self, "Ошибка папки", str(exc))
            return
        if self._scan_running:
            self._scan_again = True
            return
        self._scan_running = True
        self.location_label.setText(f"Папка экспорта: {folder} · обновление…")
        def work():
            try: rows, error = self._scan(folder), None
            except Exception as exc: rows, error = [], str(exc)
            try: self.scan_finished.emit((folder, rows, error))
            except RuntimeError: pass
        threading.Thread(target=work, daemon=True, name="ReznyaBot-library-scan").start()

    def _scan(self, folder):
        rows = []
        for path in self.library_service.list_videos(folder):
            try: size = path.stat().st_size
            except OSError: continue
            rows.append((f"  {path.name}   ·   {size / (1024 * 1024):.1f} МБ", str(path)))
        return rows

    def _receive_scan(self, result):
        self._scan_running = False
        folder, rows, error = result
        if self.isHidden():
            self._scan_again = False
            return
        if self._scan_again or folder != self.config.path_value("output_dir"):
            self._scan_again = False
            self.refresh()
            return
        if error:
            self.location_label.setText(f"Ошибка папки: {error}")
            self.content_ready.emit()
            return
        self.location_label.setText(f"Папка экспорта: {folder}")
        try:
            self._apply_scan(rows)
        finally:
            self.content_ready.emit()

    def _apply_scan(self, rows):
        self.list_widget.setUpdatesEnabled(False)
        try:
            self.list_widget.clear()
            for label, path in rows:
                item = QListWidgetItem(label)
                item.setData(256, path)
                self.list_widget.addItem(item)
            if not rows:
                self.list_widget.addItem("Пока нет готовых видео. Создай задание для нарезки.")
        finally:
            self.list_widget.setUpdatesEnabled(True)

    def _open_selected(self, item: QListWidgetItem) -> None:
        path = item.data(256)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_folder(self) -> None:
        folder = self.config.path_value("output_dir")
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
