from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QInputDialog, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSpinBox, QTextEdit, QVBoxLayout, QWidget,
)

from ...services.channel_profiles import ChannelProfileService, defaults, profile_settings, template
from ...processing.highlights import GAME_PROFILES
from ..vertical_settings import VerticalSettings
from .common import page_heading, panel, muted_label


class StreamersPage(QWidget):
    """Reusable per-channel presets, including independently calibrated crops."""
    profile_selected = Signal(str)

    def __init__(self, database, config):
        super().__init__()
        self.config=config
        self.service=ChannelProfileService(database)
        self._loaded_id=""
        self._saved_state=None
        root=QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        scroll=QScrollArea(self); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        content=QWidget(); scroll.setWidget(content); root.addWidget(scroll)
        layout=QVBoxLayout(content); layout.setContentsMargins(26,22,26,24); layout.setSpacing(14)
        layout.addLayout(page_heading("Профили каналов","Настрой каждый канал один раз. Выбранные настройки сохраняются в новой задаче."))
        pick,pick_layout=panel("Выбор профиля",self)
        self.selector=QComboBox()
        pick_layout.addWidget(self.selector)
        commands=QHBoxLayout()
        for label,kind in [("＋ VTuber","vtuber"),("＋ Стример","webcam"),("＋ Кастомный","custom")]:
            button=QPushButton(label)
            button.clicked.connect(lambda checked=False,k=kind:self._create(k))
            commands.addWidget(button)
        pick_layout.addLayout(commands)
        manage=QHBoxLayout()
        self.use_button=QPushButton("Использовать в новой задаче"); self.use_button.setObjectName("PrimaryButton")
        self.save_button=QPushButton("Сохранить профиль")
        self.delete_button=QPushButton("Удалить профиль")
        for button in (self.use_button,self.save_button,self.delete_button): manage.addWidget(button)
        pick_layout.addLayout(manage)
        self.status=muted_label("Создай VTuber, Стример или Кастомный профиль.")
        self.status.setWordWrap(True); pick_layout.addWidget(self.status)
        layout.addWidget(pick)

        self.editor=QWidget()
        edit_layout=QVBoxLayout(self.editor); edit_layout.setContentsMargins(0,0,0,0); edit_layout.setSpacing(14)
        general,general_layout=panel("Канал и настройки нарезки",self)
        form=QFormLayout()
        self.name=QLineEdit(); self.name.setMaxLength(80); form.addRow("Название канала",self.name)
        self.preset=QComboBox()
        for label,key in (("VTuber · автоаватар","vtuber"),("Стример · автовеб-камера","webcam"),("Кастомный · вручную","custom")): self.preset.addItem(label,key)
        form.addRow("Пресет монтажа",self.preset)
        self.auto_hint=muted_label(""); self.auto_hint.setWordWrap(True); form.addRow(self.auto_hint)
        self.reset_reference=QPushButton("Забыть сохранённый образ VTuber")
        self.reset_reference.clicked.connect(self._forget_reference)
        form.addRow(self.reset_reference)
        general_layout.addLayout(form)
        self.advanced_button=QPushButton("Дополнительные настройки нарезки ▾")
        self.advanced_button.setCheckable(True)
        general_layout.addWidget(self.advanced_button)
        self.advanced=QWidget(); form=QFormLayout(self.advanced)
        self.advanced.setVisible(False); self.advanced_button.toggled.connect(self.advanced.setVisible)
        self.notes=QTextEdit(); self.notes.setMaximumHeight(90); self.notes.setPlaceholderText("Тематика, особенности юмора, имена участников…")
        form.addRow("Контекст для AI",self.notes)
        self.clip_count=QSpinBox(); self.clip_count.setRange(1,30); form.addRow("Количество клипов",self.clip_count)
        self.choices={}
        def combo(key,label,items):
            widget=QComboBox()
            for title,value in items: widget.addItem(title,value)
            self.choices[key]=widget; form.addRow(label,widget)
        combo("clip_duration","Максимальная длительность",[(f"{x} сек.",x) for x in (30,45,60,90,180)])
        combo("aspect_ratio","Формат",[(x,x) for x in ("9:16","16:9","1:1")])
        combo("quality","Качество",[("Авто · до 1080p","source_1080"),("720p","720p"),("1080p","1080p")])
        combo("whisper_model","Распознавание речи",[(x,x) for x in ("base","small","medium","large-v3-turbo","large-v3")])
        combo("moment_type","Приоритет моментов",[("Все интересные","all"),("Смешные","funny"),("Эпичные игровые","epic"),("Эмоциональные","emotional"),("Необычные","other")])
        combo("game_profile","Тип игры / контента",[(label,key) for key,(label,_) in GAME_PROFILES.items()])
        combo("analysis_mode","Режим анализа",[("Быстрый","fast"),("Умный","smart"),("Глубокий","deep")])
        combo("vision_model","Локальная AI-модель",[("Qwen2.5-VL 3B","qwen2.5vl:3b"),("Qwen2.5-VL 7B","qwen2.5vl:7b")])
        combo("subtitles","Стиль субтитров",[("Белый / жёлтый","pop"),("Бирюзовый","turquoise"),("Минимализм","minimal"),("Без субтитров","off")])
        self.checks={}
        for key,label in (("trim_pauses","Убирать длинные тихие паузы"),("keep_source","Сохранять полный исходник"),("personal_ranking","Учитывать персональные оценки"),("yamnet_enabled","YAMNet · смех и крики")):
            check=QCheckBox(label); self.checks[key]=check; form.addRow("",check)
        general_layout.addWidget(self.advanced); edit_layout.addWidget(general)
        crop,crop_layout=panel("Веб-камера или аватар · вертикальный монтаж",self)
        self.crop_panel=crop
        crop_layout.addWidget(muted_label("Настрой обе зоны по скриншоту: основное видео сверху, камера или аватар снизу. Предпросмотр показывает итоговую композицию."))
        self.vertical=VerticalSettings(config,standalone=False)
        crop_layout.addWidget(self.vertical); edit_layout.addWidget(crop)
        save_bottom=QPushButton("Сохранить все настройки профиля"); save_bottom.setObjectName("PrimaryButton"); save_bottom.clicked.connect(self._save)
        edit_layout.addWidget(save_bottom)
        layout.addWidget(self.editor); layout.addStretch(1)

        self.preset.currentIndexChanged.connect(self._preset_changed)
        self.selector.currentIndexChanged.connect(self._switch)
        self.save_button.clicked.connect(self._save)
        self.delete_button.clicked.connect(self._delete)
        self.use_button.clicked.connect(self._use)
        self.refresh()

    def _current_form(self):
        return (self.name.text().strip(),self.notes.toPlainText().strip(),dict(
            clip_count=self.clip_count.value(),portrait_preset=self.preset.currentData(),
            **{key:w.currentData() for key,w in self.choices.items()},
            **{key:w.isChecked() for key,w in self.checks.items()},
            **self.vertical.values(),
        ))

    def _dirty(self):
        if not self._loaded_id or self._saved_state is None: return False
        try: return self._current_form()!=self._saved_state
        except ValueError: return True

    def _confirm_switch(self):
        if not self._dirty(): return True
        result=QMessageBox.question(self,"Несохранённые настройки","Сохранить изменения текущего профиля перед переключением?",
            QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if result==QMessageBox.StandardButton.Save: return self._save()
        return result==QMessageBox.StandardButton.Discard

    def refresh(self):
        preferred=self._loaded_id or self.config.get("selected_channel_profile","")
        self._populate(preferred,force=False)

    def _populate(self,preferred="",force=True):
        self.selector.blockSignals(True)
        self.selector.clear()
        profiles=self.service.list()
        for profile in profiles: self.selector.addItem(profile["name"],profile["id"])
        idx=self.selector.findData(preferred)
        self.selector.setCurrentIndex(idx if idx>=0 else (0 if profiles else -1))
        self.selector.blockSignals(False)
        selected=self.selector.currentData() or ""
        if force or selected!=self._loaded_id: self._load(selected)
        self.editor.setVisible(bool(selected))
        for button in (self.use_button,self.save_button,self.delete_button): button.setEnabled(bool(selected))

    def _load(self,profile_id):
        self._loaded_id=profile_id
        profile=self.service.get(profile_id) if profile_id else None
        if not profile:
            self._saved_state=None; self.status.setText("Создай VTuber, Стример или Кастомный профиль."); return
        values=profile_settings(profile,self.config)
        self.name.setText(profile["name"]); self.notes.setPlainText(profile["notes"])
        self.clip_count.setValue(values["clip_count"])
        for key,w in self.choices.items(): w.setCurrentIndex(max(0,w.findData(values[key])))
        for key,w in self.checks.items(): w.setChecked(values[key])
        self.vertical.load_values(values,clear_preview=True)
        self.preset.setCurrentIndex(max(0,self.preset.findData(values["portrait_preset"])))
        self._preset_changed()
        self._saved_state=self._current_form()
        self.status.setText(f"Настраивается: {profile['name']}. Сохранение не изменяет ранее добавленные задачи.")

    def _switch(self):
        next_id=self.selector.currentData() or ""
        if next_id==self._loaded_id: return
        if not self._confirm_switch():
            self.selector.blockSignals(True); self.selector.setCurrentIndex(self.selector.findData(self._loaded_id)); self.selector.blockSignals(False); return
        self._load(next_id)

    def _create(self,kind):
        if not self._confirm_switch(): return
        suggested={"vtuber":"VTuber","webcam":"Стример","custom":"Мой канал"}[kind]
        name,ok=QInputDialog.getText(self,"Новый профиль","Название канала / профиля:",text=suggested)
        if not ok: return
        try:
            notes={"webcam":"Живое общение, реакции, шутки, истории, игры и неожиданные ситуации. Не требуй игровых событий.",
                   "vtuber":"VTuber: интересные моменты, реакции, фейлы и диалоги."}.get(kind,"")
            profile_id=self.service.create(name,notes,template(kind,self.config))
        except ValueError as exc:
            QMessageBox.warning(self,"Не удалось создать профиль",str(exc)); return
        self._populate(profile_id)
        self.status.setText("Профиль создан. "+("Выдели области по скриншоту и сохрани." if kind=="custom" else "Можно сразу создавать задачу — AI найдёт область автоматически."))

    def _preset_changed(self):
        kind=self.preset.currentData()
        self.crop_panel.setVisible(kind=="custom")
        self.reset_reference.setVisible(kind=="vtuber")
        remembered=bool(self.service.reference(self._loaded_id,"vtuber")) if self._loaded_id else False
        hints={
            "vtuber":"AI найдёт модель в любом углу или у края кадра. Сверху — центр стрима, снизу — модель. "+("Образ сохранён." if remembered else "Первый успешный поиск запомнит внешний вид."),
            "webcam":"AI найдёт неподвижную область веб-камеры с человеком. Сверху — центр стрима, снизу — камера. Подходит для игр и Just Chatting.",
            "custom":"Выдели области вручную на кадре и проверь вертикальный предпросмотр.",
        }
        self.auto_hint.setText(hints.get(kind,""))

    def _forget_reference(self):
        if self._loaded_id and QMessageBox.question(self,"Забыть образ?","Следующая задача заново определит внешний вид модели.")==QMessageBox.StandardButton.Yes:
            self.service.reset_reference(self._loaded_id)
            self._preset_changed()

    def _save(self):
        if not self._loaded_id: return False
        try:
            name,notes,settings=self._current_form()
            self.service.update(self._loaded_id,name,notes,settings)
        except ValueError as exc:
            QMessageBox.warning(self,"Проверь настройки",str(exc)); return False
        self._saved_state=self._current_form()
        idx=self.selector.findData(self._loaded_id)
        if idx>=0: self.selector.setItemText(idx,name)
        self.status.setText(f"Профиль «{name}» сохранён.")
        return True

    def _delete(self):
        if not self._loaded_id: return
        if QMessageBox.question(self,"Удалить профиль?","Удалится только набор настроек. Существующие клипы, оценки и задания останутся. Несохранённые изменения пропадут.")!=QMessageBox.StandardButton.Yes: return
        deleted=self._loaded_id
        self.service.delete(deleted)
        if self.config.get("selected_channel_profile","")==deleted: self.config.set("selected_channel_profile","")
        self._loaded_id=""; self._saved_state=None; self._populate()

    def _use(self):
        if not self._loaded_id: return
        if self._dirty() and not self._save(): return
        self.config.set("selected_channel_profile",self._loaded_id)
        self.profile_selected.emit(self._loaded_id)
