from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSpinBox, QVBoxLayout, QWidget, QScrollArea, QFrame,
)

from ...services.job_service import JobService
from .common import muted_label, page_heading, panel


class NewTaskPage(QWidget):
    job_created = Signal(str)

    def __init__(self, job_service: JobService, config=None) -> None:
        super().__init__()
        self.job_service = job_service
        outer=QVBoxLayout(self)
        scroll=QScrollArea(self); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        content=QWidget(); scroll.setWidget(content); outer.addWidget(scroll)
        root = QVBoxLayout(content)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading(
            "Новая задача",
            "Добавь ссылку на доступную запись YouTube или Twitch и настрой будущие клипы.",
        ))

        form_panel, form_layout = panel("Источник и параметры обработки", self)
        form = QFormLayout()
        form.setVerticalSpacing(13)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://www.youtube.com/watch?v=… или https://www.twitch.tv/videos/…")
        self.url_input.setClearButtonEnabled(True)
        source_row=QHBoxLayout()
        source_row.addWidget(self.url_input,1)
        browse=QPushButton("Файл…")
        def pick():
            file,_=QFileDialog.getOpenFileName(self,"Запись стрима","","Видео (*.mp4 *.mkv *.mov *.webm *.avi *.ts);;Все файлы (*)")
            if file: self.url_input.setText(file)
        browse.clicked.connect(pick)
        source_row.addWidget(browse)
        form.addRow("Ссылка или файл",source_row)

        self.clip_count = QSpinBox()
        self.clip_count.setRange(1, 30)
        self.clip_count.setValue(5)
        form.addRow("Количество клипов", self.clip_count)

        self.clip_duration = QComboBox()
        for label, seconds in (
            ("До 30 секунд", 30), ("До 45 секунд", 45), ("До 60 секунд", 60),
            ("До 90 секунд", 90), ("До 3 минут", 180),
        ):
            self.clip_duration.addItem(label, seconds)
        form.addRow("Максимальная длительность", self.clip_duration)

        self.aspect_ratio = QComboBox()
        self.aspect_ratio.addItem("Вертикальный · 9:16 (на весь экран)", "9:16")
        self.aspect_ratio.addItem("Горизонтальный · 16:9", "16:9")
        self.aspect_ratio.addItem("Квадратный · 1:1", "1:1")
        form.addRow("Формат кадра", self.aspect_ratio)

        self.quality = QComboBox()
        self.quality.addItem("Автоматически · до 1080p", "source_1080")
        self.quality.addItem("720p", "720p")
        self.quality.addItem("1080p", "1080p")
        form.addRow("Качество экспорта", self.quality)

        self.whisper_model = QComboBox()
        self.whisper_model.addItem("Base · быстрее", "base")
        self.whisper_model.addItem("Small · точнее, дольше", "small")
        self.whisper_model.addItem("Medium · высокая точность", "medium")
        self.whisper_model.addItem("Large v3 Turbo · тяжёлая", "large-v3-turbo")
        self.whisper_model.addItem("Large v3 · тяжёлая", "large-v3")
        if config:
            self.whisper_model.setCurrentIndex(max(0,self.whisper_model.findData(config.get("whisper_model_default"))))
        form.addRow("Распознавание речи", self.whisper_model)
        self.moment_type=QComboBox()
        for label,key in [("Все интересные","all"),("Смешные","funny"),("Эпичные игровые","epic"),("Эмоциональные","emotional"),("Необычные","other")]:
            self.moment_type.addItem(label,key)
        form.addRow("Приоритет моментов",self.moment_type)
        self.profile=QComboBox()
        form.addRow("Профиль стримера",self.profile)
        self.hints=QLineEdit()
        self.hints.setPlaceholderText("Например 12:31, 1:05:10")
        self.hints.setToolTip("Известные интересные таймкоды; бот обязательно попробует их вырезать в рамках количества клипов")
        form.addRow("Моменты вручную (необязательно)",self.hints)
        from ...processing.highlights import GAME_PROFILES
        self.game = QComboBox()
        for key,(label,_) in GAME_PROFILES.items(): self.game.addItem(label,key)
        form.addRow("Игра",self.game)
        self.editor_prompt = QLineEdit()
        self.editor_prompt.setMaxLength(1200)
        self.editor_prompt.setPlaceholderText("Например: сделай нарезку с моими фейлами")
        self.editor_prompt.setToolTip("Необязательно. Запускает локальный AI-поиск по запросу; если совпадений нет, лишние клипы не создаются. Явное число клипов в промпте заменяет поле количества; без числа используется поле выше.")
        form.addRow("Что искать (AI-промпт)",self.editor_prompt)
        self.trim_pauses = QCheckBox("Убирать длинные тихие паузы без речи и движения")
        self.trim_pauses.setChecked(False)
        form.addRow("",self.trim_pauses)
        self.refresh()
        form_layout.addLayout(form)

        self.keep_source = QCheckBox("Сохранить полный исходник после обработки")
        self.keep_source.setChecked(False)
        form_layout.addWidget(self.keep_source)
        hint = muted_label(
            "Умный отбор учитывает речь, звук и события на экране. В настройках можно выбрать скорость анализа и стиль субтитров. "
            "Первый запуск скачивает локальные модели. Исходные файлы с ПК не перемещаются и не удаляются."
        )
        hint.setObjectName("PanelHint")
        form_layout.addWidget(hint)

        create_button = QPushButton("Добавить в очередь")
        create_button.setObjectName("PrimaryButton")
        create_button.clicked.connect(self._create_job)
        form_layout.addWidget(create_button)
        root.addWidget(form_panel, 0)
        root.addStretch(1)

    def refresh(self):
        current=self.profile.currentData()
        self.profile.clear()
        self.profile.addItem("Без профиля","")
        for p in self.job_service.database.fetch_all("SELECT id,name FROM streamer_profiles ORDER BY name"):
            self.profile.addItem(p["name"],p["id"])
        self.profile.setCurrentIndex(max(0,self.profile.findData(current)))

    def _create_job(self) -> None:
        url = self.url_input.text().strip()
        try:
            from ...processing.highlights import requested_count
            self.clip_count.setValue(requested_count(self.editor_prompt.text(),self.clip_count.value()))
            job_id = self.job_service.create_job(
                source_url=url,
                clip_count=self.clip_count.value(),
                clip_duration=int(self.clip_duration.currentData()),
                aspect_ratio=str(self.aspect_ratio.currentData()),
                quality=str(self.quality.currentData()),
                whisper_model=str(self.whisper_model.currentData()),
                keep_source=self.keep_source.isChecked(),
                moment_type=self.moment_type.currentData(),
                streamer_profile_id=self.profile.currentData(),
                hint_times=self.hints.text(),
                editor_prompt=self.editor_prompt.text(), game_profile=self.game.currentData(), trim_pauses=self.trim_pauses.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Проверь ссылку", str(exc))
            return
        self.url_input.clear()
        self.hints.clear()
        self.editor_prompt.clear()
        QMessageBox.information(
            self,
            "Задача добавлена",
            "Задание сохранено. Открой «Очередь» и нажми «Запустить очередь».\n\n"
            "При первом запуске Whisper скачает выбранную локальную модель. Для YouTube может понадобиться Deno.",
        )
        self.job_created.emit(job_id)
