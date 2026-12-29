from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from ...database import Database
from .common import muted_label, page_heading, panel


class LearningPage(QWidget):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.database = database
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.addLayout(page_heading(
            "Обучение",
            "Локальная память РезняБота о том, какие моменты тебе нравятся.",
        ))

        overview, overview_layout = panel("Твоя разметка клипов", self)
        grid = QGridLayout()
        self.total_value = QLabel("0")
        self.total_value.setObjectName("MetricValue")
        self.likes_value = QLabel("0")
        self.likes_value.setObjectName("MetricValue")
        self.dislikes_value = QLabel("0")
        self.dislikes_value.setObjectName("MetricValue")
        for col, (value, caption) in enumerate((
            (self.total_value, "Всего оценок"),
            (self.likes_value, "Понравилось"),
            (self.dislikes_value, "Не понравилось"),
        )):
            grid.addWidget(value, 0, col)
            label = QLabel(caption)
            label.setObjectName("MetricCaption")
            grid.addWidget(label, 1, col)
        overview_layout.addLayout(grid)
        self.profiles_value = QLabel("0")
        self.profiles_value.setObjectName("MetricValue")
        overview_layout.addWidget(self.profiles_value)
        overview_layout.addWidget(muted_label("Профилей стримеров"))
        root.addWidget(overview)

        info, info_layout = panel("Как оценки станут обучением", self)
        info_layout.addWidget(muted_label(
            "Каждый лайк и дизлайк сохраняется вместе с признаками клипа: плотностью речи, аудиоэнергией, "
            "характерными словами и итоговым базовым баллом. Причина дизлайка также сохраняется, если ты её выбрал."
        ))
        info_layout.addWidget(muted_label(
            "Сейчас это сбор качественной обучающей выборки, а не переобучение нейросети после каждого нажатия. "
            "Когда накопится достаточно размеченных примеров, добавим CatBoost-ранжировщик, проверку на отложенной "
            "выборке и безопасное переключение модели только при улучшении качества. Qwen пока не дообучается."
        ))
        self.training_state = QLabel("Ранжировщик ещё не обучался")
        self.training_state.setObjectName("SectionTitle")
        info_layout.addWidget(self.training_state)
        root.addWidget(info)
        root.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        feedback = self.database.fetch_one(
            """SELECT COUNT(*) AS total,
               SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS likes,
               SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS dislikes
               FROM feedback WHERE clip_id IS NOT NULL"""
        ) or {}
        profiles = self.database.fetch_one("SELECT COUNT(*) AS amount FROM streamer_profiles") or {}
        total = int(feedback.get("total") or 0)
        likes = int(feedback.get("likes") or 0)
        dislikes = int(feedback.get("dislikes") or 0)
        self.total_value.setText(str(total))
        self.likes_value.setText(str(likes))
        self.dislikes_value.setText(str(dislikes))
        self.profiles_value.setText(str(profiles.get("amount") or 0))
        if total < 30:
            self.training_state.setText(f"Нужно ещё примеров для обучения: ориентир — 30+ оценок (сейчас {total})")
        else:
            self.training_state.setText("Данных достаточно для первого эксперимента с CatBoost — обучение будет отдельным шагом")
