from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ...config import ConfigStore
from ...services.library_service import LibraryService
from .common import page_heading, panel


class LibraryPage(QWidget):
    cleanup_requested = Signal(bool)

    def __init__(self, config: ConfigStore, library_service: LibraryService) -> None:
        super().__init__()
        self.config = config
        self.library_service = library_service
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
        self.refresh()

    def refresh(self) -> None:
        folder = self.config.path_value("output_dir")
        self.location_label.setText(f"Папка экспорта: {folder}")
        self.list_widget.clear()
        try:
            videos = self.library_service.list_videos(folder)
        except OSError as exc:
            QMessageBox.warning(self, "Ошибка папки", str(exc))
            return
        for path in videos:
            item = QListWidgetItem(f"  {path.name}   ·   {path.stat().st_size / (1024 * 1024):.1f} МБ")
            item.setData(256, str(path))
            self.list_widget.addItem(item)
        if not videos:
            self.list_widget.addItem("Пока нет готовых видео. Создай задание для нарезки.")

    def _open_selected(self, item: QListWidgetItem) -> None:
        path = item.data(256)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_folder(self) -> None:
        folder = self.config.path_value("output_dir")
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
