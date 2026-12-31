from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QProgressBar, QVBoxLayout, QWidget,
)

from ...services.job_service import JobService
from .common import page_heading, panel


STATUS_LABELS = {
    "queued": "В очереди",
    "cancelled": "Отменено",
    "failed": "Ошибка",
    "completed": "Готово",
    "running": "В обработке",
    "paused": "Пауза",
}


class QueuePage(QWidget):
    changed = Signal()
    start_queue_requested = Signal()
    stop_processing_requested = Signal()
    pause_processing_requested = Signal()

    def __init__(self, job_service: JobService, defer_refresh=False) -> None:
        super().__init__()
        self.job_service = job_service
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading(
            "Очередь",
            "Скачивание, распознавание речи и создание клипов выполняются локально на этом ПК.",
        ))
        card, layout = panel(parent=self)
        controls = QHBoxLayout()
        self.refresh_button = QPushButton("Обновить")
        self.start_button = QPushButton("▶ Запустить / продолжить")
        self.pause_button = QPushButton("Пауза")
        self.pause_button.setEnabled(False)
        self.start_button.setObjectName("PrimaryButton")
        self.stop_button = QPushButton("Остановить текущую")
        self.stop_button.setObjectName("WarningButton")
        self.stop_button.setEnabled(False)
        self.stop_button.setObjectName("WarningButton")
        self.cancel_button = QPushButton("Отменить выбранную")
        self.cancel_button.setObjectName("WarningButton")
        self.retry_button = QPushButton("Повторить выбранную")
        self.retry_button.setObjectName("PrimaryButton")
        self.delete_button = QPushButton("Удалить выбранную")
        self.delete_button.setObjectName("DangerButton")
        self.start_button.setToolTip("Начать обработку ожидающих задач по порядку")
        self.stop_button.setToolTip("Остановить текущую обработку")
        self.retry_button.setToolTip("Повторить выбранное задание")
        controls.addWidget(self.refresh_button)
        controls.addWidget(self.start_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        controls.addStretch(1)
        layout.addLayout(controls)
        secondary=QHBoxLayout()
        secondary.addWidget(self.retry_button); secondary.addWidget(self.cancel_button); secondary.addWidget(self.delete_button)
        secondary.addStretch(1); layout.addLayout(secondary)
        self.stage_label=QLabel("Нет активной обработки")
        self.stage_label.setWordWrap(True)
        self.progress_bar=QProgressBar(); self.progress_bar.setRange(0,100)
        self.metrics=QLabel("CPU · RAM · время работы")
        self.metrics.setWordWrap(True)
        layout.addWidget(self.stage_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.metrics)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "Профиль", "Источник", "Ссылка", "Роликов", "Формат", "Статус", "Прогресс", "Создано",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for column,width in enumerate((125,75,180,65,65,105,85)):
            self.table.setColumnWidth(column,width)
        layout.addWidget(self.table)
        self.note = QLabel("Очередь сохраняется в SQLite и переживает перезапуск приложения.")
        self.note.setObjectName("Muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        root.addWidget(card, 1)

        self.refresh_button.clicked.connect(self.refresh)
        self.start_button.clicked.connect(self.start_queue_requested.emit)
        self.stop_button.clicked.connect(self.stop_processing_requested.emit)
        self.pause_button.clicked.connect(self.pause_processing_requested.emit)
        self.cancel_button.clicked.connect(self._cancel_selected)
        self.retry_button.clicked.connect(self._retry_selected)
        self.delete_button.clicked.connect(self._delete_selected)
        if not defer_refresh: self.refresh()

    def set_processing(self, active: bool) -> None:
        self.start_button.setEnabled(not active)
        self.stop_button.setEnabled(active)
        self.pause_button.setEnabled(active)

    def active_progress(self, progress,stage,metrics=""):
        self.stage_label.setText(stage)
        self.progress_bar.setValue(progress)
        if metrics: self.metrics.setText(metrics)

    def refresh(self) -> None:
        jobs = self.job_service.list_jobs()
        selected = self._selected_job_id()
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(jobs))
        for row_index, job in enumerate(jobs):
            stage = str(job.get("stage") or STATUS_LABELS.get(job["status"], job["status"]))
            display = [
                job.get("profile_name") or ("Без профиля" if not job.get("streamer_profile_id") else "Удалённый профиль"),
                str(job["source"]).upper(),
                job["source_url"],
                str(job["clip_count"]),
                job["aspect_ratio"],
                STATUS_LABELS.get(job["status"], job["status"]),
                f"{int(job.get('progress') or 0)}%",
                job["created_at"].replace("T", " ")[:16],
            ]
            for column, value in enumerate(display):
                item = self.table.item(row_index, column)
                if item is None:
                    item = QTableWidgetItem(value)
                    self.table.setItem(row_index, column, item)
                elif item.text() != value:
                    item.setText(value)
                if item.data(Qt.ItemDataRole.UserRole) != job["id"]:
                    item.setData(Qt.ItemDataRole.UserRole, job["id"])
                if column == 0:
                    item.setToolTip(value)
                if column == 2:
                    item.setToolTip(job["source_url"])
                if column == 5:
                    item.setToolTip(stage)
            if selected == job["id"] and self.table.currentRow() != row_index:
                self.table.selectRow(row_index)
        self.table.setUpdatesEnabled(True)
        if not jobs:
            self.note.setText("Очередь пуста. Добавь запись на странице «Новая задача».")
        else:
            queued = sum(1 for job in jobs if job["status"] == "queued")
            running = sum(1 for job in jobs if job["status"] == "running")
            completed = sum(1 for job in jobs if job["status"] == "completed")
            self.note.setText(
                f"Всего заданий: {len(jobs)} · в очереди: {queued} · в обработке: {running} · готово: {completed}. "
                "Наведи курсор на статус, чтобы увидеть текущий этап."
            )

    def _selected_job_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _cancel_selected(self) -> None:
        job_id = self._selected_job_id()
        if not job_id:
            QMessageBox.information(self, "Не выбрано", "Сначала выбери задание в таблице.")
            return
        if self.job_service.cancel_job(job_id):
            self.refresh()
            self.changed.emit()
        else:
            QMessageBox.information(self, "Нельзя отменить", "Это задание уже обрабатывается или завершено. Для текущей обработки используй кнопку «Остановить текущую».")

    def _retry_selected(self) -> None:
        job_id = self._selected_job_id()
        if not job_id:
            QMessageBox.information(self, "Не выбрано", "Сначала выбери задание со статусом «Пауза», «Отменено» или «Ошибка».")
            return
        if self.job_service.requeue_job(job_id):
            self.refresh()
            self.changed.emit()
            QMessageBox.information(
                self, "Задача возвращена в очередь",
                "Можно исправить исходную причину ошибки (например, доступ к записи или свободное место), "
                "затем нажать «Запустить очередь». Временные файлы задания сохранены для продолжения загрузки.",
            )
        else:
            QMessageBox.information(self, "Повтор недоступен", "Повторять можно только отменённые, приостановленные задания или задания с ошибкой.")

    def _delete_selected(self) -> None:
        job_id = self._selected_job_id()
        if not job_id:
            QMessageBox.information(self, "Не выбрано", "Сначала выбери отменённое, приостановленное или ошибочное задание.")
            return
        if self.job_service.delete_job(job_id):
            self.refresh()
            self.changed.emit()
        else:
            QMessageBox.information(self, "Удаление недоступно", "Удалять можно только отменённые, приостановленные задания или задания с ошибкой.")
