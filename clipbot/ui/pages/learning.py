from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget, QPushButton, QFileDialog, QMessageBox
import json
from ...services.learning import train_if_needed

from ...database import Database
from .common import muted_label, page_heading, panel


class LearningPage(QWidget):
    def __init__(self, database: Database, defer_refresh=False) -> None:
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
            "Локальный ранжировщик обучается автоматически перед новым заданием. Модель включается только "
            "если улучшает базовое ранжирование на отдельных записях. Qwen не дообучается; оценки влияют на финальный рейтинг."
        ))
        self.training_state = QLabel("Ранжировщик ещё не обучался")
        self.training_state.setObjectName("SectionTitle")
        self.training_state.setWordWrap(True)
        info_layout.addWidget(self.training_state)
        train=QPushButton("Обучить и проверить сейчас")
        def update():
            train_if_needed(self.database)
            self.refresh()
        train.clicked.connect(update)
        info_layout.addWidget(train)
        backup=QPushButton("Сохранить резервную копию памяти")
        def save_backup():
            import sqlite3
            from pathlib import Path
            from datetime import date
            name,_=QFileDialog.getSaveFileName(self,"Копия SQLite",f"ReznyaBot_memory_{date.today()}.sqlite3","SQLite (*.sqlite3)")
            if not name: return
            dst=Path(name)
            if dst.resolve()==self.database.path.resolve():
                QMessageBox.warning(self,"Резервная копия","Выбери другое имя."); return
            try:
                # sqlite backup includes committed WAL data; no partial copy even while rating.
                import tempfile
                with tempfile.TemporaryDirectory(dir=dst.parent) as temp:
                    target=Path(temp)/"memory.sqlite3"
                    source=self.database.connect(); out=sqlite3.connect(target)
                    try: source.backup(out)
                    finally: source.close(); out.close()
                    target.replace(dst)
                QMessageBox.information(self,"Сохранено","Память и база заданий скопированы. Видео и модели не входят в резервную копию.")
            except (OSError,sqlite3.Error) as exc: QMessageBox.warning(self,"Ошибка копирования",str(exc))
        backup.clicked.connect(save_backup)
        info_layout.addWidget(backup)
        root.addWidget(info)
        root.addStretch(1)
        if not defer_refresh: self.refresh()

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
        row=self.database.fetch_one("SELECT state_json FROM ranker_state WHERE id=1")
        if row:
            state=json.loads(row["state_json"])
            detail=state.get("reason","")
            if "blended_auc" in state:
                detail+=f" · AUC база {state['baseline_auc']:.3f} → персонально {state['blended_auc']:.3f} (тест: {state['test_samples']})"
            detail+=f" · Учтено оценок: {state.get('samples',0)}. Новые оценки учитываются при следующем обучении."
            self.training_state.setText(detail)
        else:
            self.training_state.setText(f"Первое обучение: 30+ оценок (сейчас {total}), минимум 8 каждого типа, из нескольких записей.")
