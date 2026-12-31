from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from time import monotonic
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...config import ConfigStore
from ...database import Database
from ...hardware import get_hardware_snapshot
from ...paths import PROJECT_ROOT
from .common import muted_label, page_heading, panel
from ..glass import GlassPanel
from ..probe import BackgroundProbe


class DashboardPage(QWidget):
    new_task_requested = Signal()
    refresh_requested = Signal()

    def __init__(self, database: Database, config: ConfigStore) -> None:
        super().__init__()
        self.database = database
        self.config = config
        self._snapshot=None;self._snapshot_at=0
        self.probe=BackgroundProbe(self,self._apply_snapshot)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 14, 8, 18)
        root.setSpacing(14)
        root.addLayout(page_heading("Обзор", ""))

        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        self.jobs_card, self.jobs_value = self._metric_card("Заданий в очереди", "0")
        self.clips_card, self.clips_value = self._metric_card("Готовых роликов", "0")
        self.disk_card, self.disk_value = self._metric_card("Свободно на диске", "—")
        top_row.addWidget(self.jobs_card)
        top_row.addWidget(self.clips_card)
        top_row.addWidget(self.disk_card)
        root.addLayout(top_row)

        content = QHBoxLayout()
        content.setSpacing(14)
        intro, intro_layout = panel(parent=self)
        intro_title = QLabel("Новая задача")
        intro_title.setObjectName("IntroTitle")
        intro_text = muted_label(
            "Добавь запись YouTube, Twitch или локальное видео. Нарезки появятся в ленте, где их можно оценить и подготовить к публикации."
        )
        intro_text.setMinimumHeight(52)
        start_button = QPushButton("Создать задачу")
        start_button.setObjectName("PrimaryButton")
        start_button.setFixedWidth(180)
        start_button.clicked.connect(self.new_task_requested.emit)
        intro_layout.addWidget(intro_title)
        intro_layout.addWidget(intro_text)
        intro_layout.addSpacing(6)
        intro_layout.addWidget(start_button, 0, Qt.AlignmentFlag.AlignLeft)
        content.addWidget(intro, 3)

        system, system_layout = panel("Система", self)
        self.system_labels: dict[str, QLabel] = {}
        for key, label_text in (
            ("cpu", "Процессор"),
            ("ram", "Оперативная память"),
            ("gpu_name", "Видеокарта"),
            ("gpu_memory", "Видеопамять"),
        ):
            row = QHBoxLayout()
            caption = QLabel(label_text)
            caption.setObjectName("Muted")
            value = QLabel("—")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setWordWrap(True)
            self.system_labels[key] = value
            row.addWidget(caption, 1)
            row.addWidget(value, 2)
            system_layout.addLayout(row)
        refresh = QPushButton("Обновить показатели")
        refresh.clicked.connect(lambda: self.refresh(force=True))
        self.refresh_button=refresh
        system_layout.addWidget(refresh)
        content.addWidget(system, 2)
        root.addLayout(content)

        recent, recent_layout = panel("Последние задания", self)
        self.recent_label = muted_label("Здесь появятся задания, которые ты добавишь в РезняБот.")
        recent_layout.addWidget(self.recent_label)
        root.addWidget(recent)
        root.addStretch(1)

    def _metric_card(self, caption: str, initial: str) -> tuple[QFrame, QLabel]:
        card = GlassPanel(self)
        card.setObjectName("MetricCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 13)
        value = QLabel(initial)
        value.setObjectName("MetricValue")
        label = QLabel(caption)
        label.setObjectName("MetricCaption")
        layout.addWidget(value)
        layout.addWidget(label)
        return card, value

    def refresh(self, force=False) -> None:
        counts = {row["status"]: row["amount"] for row in self.database.fetch_all(
            "SELECT status, COUNT(*) AS amount FROM jobs GROUP BY status"
        )}
        queued = int(counts.get("queued", 0))
        self.jobs_value.setText(str(queued))
        videos = 0
        output = self.config.path_value("output_dir")
        try:
            videos = sum(1 for path in output.iterdir() if path.is_file() and path.suffix.lower() in {".mp4", ".mkv", ".mov", ".webm", ".avi"})
        except OSError:
            pass
        self.clips_value.setText(str(videos))
        if force or self._snapshot is None or monotonic()-self._snapshot_at>30:
            if self.probe.start(lambda cancel: get_hardware_snapshot(PROJECT_ROOT)):
                self.refresh_button.setEnabled(False)
        jobs = self.database.fetch_all(
            "SELECT source, source_url, status, created_at FROM jobs ORDER BY created_at DESC LIMIT 3"
        )
        if jobs:
            lines = []
            for job in jobs:
                url = job["source_url"]
                short_url = url if len(url) <= 68 else url[:65] + "…"
                lines.append(f"• {job['source'].upper()}  ·  {short_url}  ·  {job['status']}")
            self.recent_label.setText("\n".join(lines))
        else:
            self.recent_label.setText("Здесь появятся задания, которые ты добавишь в РезняБот.")


    def _apply_snapshot(self, snapshot, error):
        self.refresh_button.setEnabled(True)
        if error or snapshot is None:
            self.disk_value.setText("—")
            self.system_labels["gpu_name"].setText("Не удалось получить показатели")
            return
        self._snapshot=snapshot
        self._snapshot_at=monotonic()
        self.disk_value.setText(snapshot.get("disk_free","—"))
        for key,label in self.system_labels.items():
            label.setText(snapshot.get(key,"—"))
