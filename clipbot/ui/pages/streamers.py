from __future__ import annotations

from datetime import datetime
import sqlite3
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from ...database import Database
from .common import page_heading, panel


class StreamersPage(QWidget):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.database = database
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading("Стримеры", "Локальные профили и заметки о характере контента."))
        card, layout = panel(parent=self)
        controls = QHBoxLayout()
        add_button = QPushButton("＋  Добавить профиль")
        add_button.setObjectName("PrimaryButton")
        delete_button = QPushButton("Удалить выбранный")
        controls.addWidget(add_button)
        controls.addStretch(1)
        controls.addWidget(delete_button)
        layout.addLayout(controls)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Имя профиля", "Заметки", "Создан"])
        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(1, 520)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)
        root.addWidget(card, 1)
        add_button.clicked.connect(self._add_profile)
        delete_button.clicked.connect(self._delete_profile)
        self.refresh()

    def refresh(self) -> None:
        profiles = self.database.fetch_all(
            "SELECT * FROM streamer_profiles ORDER BY name COLLATE NOCASE"
        )
        self.table.setRowCount(len(profiles))
        for row, profile in enumerate(profiles):
            values = [profile["name"], profile["notes"], profile["created_at"][:10]]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, profile["id"])
                if column == 1:
                    item.setToolTip(profile["notes"])
                self.table.setItem(row, column, item)

    def _add_profile(self) -> None:
        name, accepted = QInputDialog.getText(self, "Новый стример", "Имя или название профиля:")
        if not accepted:
            return
        name = name.strip()
        if not name:
            QMessageBox.warning(self, "Пустое имя", "Укажи название профиля.")
            return
        notes, accepted_notes = QInputDialog.getMultiLineText(
            self,
            "Заметки о стримере",
            "Локальные мемы, особенности юмора, имена участников (необязательно):",
        )
        if not accepted_notes:
            notes = ""
        try:
            self.database.execute(
                "INSERT INTO streamer_profiles (id, name, notes, created_at) VALUES (?, ?, ?, ?)",
                (uuid4().hex, name, notes.strip(), datetime.now().astimezone().isoformat(timespec="seconds")),
            )
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Профиль существует", "Профиль с таким именем уже есть.")
            return
        self.refresh()

    def _delete_profile(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Не выбрано", "Сначала выбери профиль.")
            return
        item = self.table.item(row, 0)
        profile_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if profile_id and QMessageBox.question(self, "Удалить профиль?", "Удалить выбранный профиль и его заметки?") == QMessageBox.StandardButton.Yes:
            self.database.execute("DELETE FROM streamer_profiles WHERE id = ?", (str(profile_id),))
            self.refresh()
