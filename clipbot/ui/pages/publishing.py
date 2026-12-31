"""A compact publication workspace. No image generation or image mutation."""
from __future__ import annotations

from datetime import datetime
import json
import logging
from threading import Event
from pathlib import Path

from PySide6.QtCore import QThread, Signal, Qt, QUrl, QTimer
from PySide6.QtGui import QPixmap, QImageReader, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QBoxLayout, QLabel, QPushButton,
    QComboBox, QLineEdit, QTextEdit, QFileDialog, QMessageBox, QScrollArea,
    QFrame, QSizePolicy,
)

from ...paths import DATA_DIR
from ...services.publishing import youtube_credentials, upload_youtube
from ...services.publication_ai import generate_metadata, hashtags_from_text, contains_instruction
from ...services.browser_export import existing_file, open_upload_page, tiktok_caption, UPLOAD_URLS
from .common import page_heading, panel, muted_label


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as exc:
            self.failed.emit(str(exc))


class MetadataCancelled(Exception):
    pass


class MetadataTask(Task):
    progress = Signal(str)

    def __init__(self, clip, model, tone, prior_titles):
        super().__init__(lambda: generate_metadata(clip, model, tone, self.check,
                                                   self.progress.emit, prior_titles))
        self.cancel_event = Event()

    def check(self):
        if self.cancel_event.is_set():
            raise MetadataCancelled("AI-заполнение отменено. Черновик сохранён.")

    def cancel(self):
        self.cancel_event.set()


class PublishingPage(QWidget):
    publication_changed = Signal()
    ai_finished = Signal()

    def __init__(self, service, config=None, can_generate=None, defer_refresh=False):
        super().__init__()
        self.service = service
        self.config = config
        self.task = None
        self.can_generate = can_generate or (lambda: True)
        self.ai_busy = False
        self._ai_clip_id = None
        self._variants = []
        self._loading_draft = False
        self._saved_drafts = {}
        self.image_path = None
        self._active_clip_id = None
        self._drafts = {}
        self._clip_data = {}
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(500)
        self._draft_timer.timeout.connect(self._store_draft)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = self._scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(26, 22, 26, 24)
        layout.setSpacing(14)
        layout.addLayout(page_heading("Публикация", "Подготовь ролик и открой нужную площадку. Публикацию подтверждаешь сам в браузере."))

        def button(text, fn, parent_layout, primary=False):
            b = QPushButton(text)
            if primary:
                b.setObjectName("PrimaryButton")
            b.clicked.connect(fn)
            parent_layout.addWidget(b)
            return b

        clip_panel, clip_layout = panel("Выбранный клип", body)
        filters = QHBoxLayout()
        self.channel = QComboBox()
        self.channel.setMinimumWidth(140)
        filters.addWidget(self.channel, 1)
        self.state_filter = QComboBox()
        self.state_filter.addItem("Все клипы", "")
        self.state_filter.addItem("Не опубликованы", "unpublished")
        self.state_filter.addItem("Опубликованы", "published")
        filters.addWidget(self.state_filter, 1)
        clip_layout.addLayout(filters)
        self.clips = QComboBox()
        self.clips.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.clips.setMinimumContentsLength(12)
        clip_layout.addWidget(self.clips)
        self.clip_info = muted_label("В библиотеке пока нет клипов.")
        clip_layout.addWidget(self.clip_info)
        clip_actions = QHBoxLayout()
        self.path_button = button("Копировать путь к видео", self.copy_video_path, clip_actions)
        self.folder_button = button("Открыть папку", self.open_clip_folder, clip_actions)
        self.play_button = button("Смотреть клип", self.open_video, clip_actions)
        clip_layout.addLayout(clip_actions)
        layout.addWidget(clip_panel)

        # The common layout remains usable at the application's minimum width.
        details = self._details = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        details.setSpacing(14)
        meta_panel, meta_layout = panel("Название и описание", body)
        ai_row = QHBoxLayout()
        self.tone = QComboBox()
        for label, tone in (("Цепляющий", "catchy"), ("Мемный", "funny"), ("Лаконичный", "neutral")):
            self.tone.addItem(label, tone)
        self.tone.setToolTip("Стиль названий и описания")
        ai_row.addWidget(self.tone, 1)
        self.ai_button = button("✦ AI-заполнение", self.start_ai, ai_row, True)
        self.ai_button.setToolTip("Заменить название и описание, придумать варианты и хештеги по клипу")
        self.ai_cancel = button("Отмена", self.cancel_ai, ai_row)
        self.ai_cancel.hide()
        meta_layout.addLayout(ai_row)
        self.ai_status = muted_label("Локальная AI: речь и кадры клипа. Без платного API.")
        meta_layout.addWidget(self.ai_status)
        self.variants = QComboBox()
        self.variants.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.variants.setMinimumContentsLength(12)
        self.variants.setPlaceholderText("Выбрать вариант названия")
        self.variants.hide()
        self.variants.activated.connect(self.select_variant)
        meta_layout.addWidget(self.variants)
        self.title = QLineEdit()
        self.title.setMaxLength(100)
        self.title.setPlaceholderText("Название ролика")
        meta_layout.addWidget(QLabel("Название"))
        title_row = QHBoxLayout()
        title_row.addWidget(self.title, 1)
        self.copy_title = button("Копировать", lambda: self.copy_text(self.title.text(), "Название"), title_row)
        meta_layout.addLayout(title_row)
        self.title_count = muted_label("0 / 100")
        self.title_count.setAlignment(Qt.AlignmentFlag.AlignRight)
        meta_layout.addWidget(self.title_count)
        meta_layout.addWidget(QLabel("Описание и хештеги"))
        self.description = QTextEdit()
        self.description.setPlaceholderText("Описание ролика, ссылки и хештеги")
        self.description.setMinimumHeight(150)
        self.description.setMaximumHeight(220)
        meta_layout.addWidget(self.description)
        copy_row = QHBoxLayout()
        self.copy_desc = button("Копировать описание", lambda: self.copy_text(self.description.toPlainText(), "Описание"), copy_row)
        self.copy_tiktok = button("Подпись TikTok", lambda: self.copy_text(tiktok_caption(self.title.text(), self.description.toPlainText()), "Подпись TikTok"), copy_row)
        meta_layout.addLayout(copy_row)
        self.copy_tags = button("Копировать только хештеги", self.copy_hashtags, meta_layout)
        self.reset_metadata = button("Заполнить из клипа", self.metadata, meta_layout)
        meta_layout.addStretch(1)
        details.addWidget(meta_panel, 3)

        cover_panel, cover_layout = panel("Готовая обложка", body)
        self.preview = QLabel("Обложка не выбрана")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setObjectName("PanelHint")
        self.preview.setMinimumHeight(155)
        self.preview.setMaximumHeight(155)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        cover_layout.addWidget(self.preview)
        self.cover_name = muted_label("Необязательно. Выбери готовый PNG, JPG или WebP.")
        cover_layout.addWidget(self.cover_name)
        cover_buttons = QHBoxLayout()
        self.pick_cover = button("Выбрать файл", self.pick, cover_buttons)
        self.remove_cover = button("Убрать", self.clear_cover, cover_buttons)
        cover_layout.addLayout(cover_buttons)
        self.copy_cover = button("Копировать путь к обложке", self.copy_cover_path, cover_layout)
        cover_layout.addWidget(muted_label("Обложка остаётся отдельным файлом: добавь её на площадке, если она поддерживает загрузку."))
        cover_layout.addStretch(1)
        details.addWidget(cover_panel, 2)
        layout.addLayout(details)

        export_panel, export_layout = panel("Экспорт", body)
        export_layout.addWidget(muted_label("Выбери площадку — путь к видео скопируется автоматически. В окне загрузки вставь его через Ctrl+V."))
        platforms = QHBoxLayout()
        self.youtube_button = button("Открыть YouTube", lambda: self.browser_export("youtube"), platforms, True)
        self.tiktok_button = button("Открыть TikTok", lambda: self.browser_export("tiktok"), platforms, True)
        for b in (self.youtube_button, self.tiktok_button):
            b.setMinimumHeight(46)
        export_layout.addLayout(platforms)
        self.status = QLabel("Выбери клип.")
        self.status.setWordWrap(True)
        self.status.setObjectName("PanelHint")
        export_layout.addWidget(self.status)
        self.mark_button = button("Отметить опубликованным", self.toggle_published, export_layout)
        layout.addWidget(export_panel)

        # Optional integration is deliberately secondary, not mixed with browser export.
        self.api_toggle = QPushButton("Дополнительно · YouTube API")
        self.api_toggle.setCheckable(True)
        layout.addWidget(self.api_toggle)
        self.api_panel, api_layout = panel("Загрузка через YouTube API", body)
        api_layout.addWidget(muted_label("Не нужна для обычной публикации. Требуются OAuth Desktop client и зависимости publishing.txt. Обложка через API не загружается."))
        button("Подключить YouTube API", self.auth, api_layout)
        self.privacy = QComboBox()
        for title, key in (("Приватное", "private"), ("По ссылке", "unlisted"), ("Публичное", "public")):
            self.privacy.addItem(title, key)
        api_layout.addWidget(self.privacy)
        self.api_upload = button("Загрузить видео через API", self.upload, api_layout)
        self.api_panel.hide()
        self.api_toggle.toggled.connect(self.api_panel.setVisible)
        layout.addWidget(self.api_panel)
        layout.addStretch(1)

        self.clips.currentIndexChanged.connect(self.on_clip_changed)
        self.channel.currentIndexChanged.connect(self._apply_filters)
        self.state_filter.currentIndexChanged.connect(self._apply_filters)
        self.title.textChanged.connect(self._title_changed)
        self.title.textChanged.connect(self._schedule_draft)
        self.description.textChanged.connect(self._schedule_draft)
        if not defer_refresh: self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_details"):
            direction = (QBoxLayout.Direction.LeftToRight if self.width() >= 900
                         else QBoxLayout.Direction.TopToBottom)
            self._details.setDirection(direction)

    def _title_changed(self):
        self.title_count.setText(f"{len(self.title.text())} / 100")

    def _schedule_draft(self, *_):
        if not self._loading_draft and self._active_clip_id:
            self._draft_timer.start()

    def _store_draft(self):
        self._draft_timer.stop()
        cid = self._active_clip_id
        if not cid or self._loading_draft:
            return
        title, desc = self.title.text(), self.description.toPlainText()
        self._drafts[cid] = (title, desc, self.image_path, list(self._variants))
        draft = {"title": title, "description": desc, "titles": list(self._variants)}
        if self._saved_drafts.get(cid) == draft:
            return
        try:
            self.service.save_publication_draft(cid, draft)
            self._saved_drafts[cid] = draft
        except Exception:
            logging.getLogger(__name__).exception("Не удалось сохранить черновик публикации")
            self.ai_status.setText("Черновик сохранён только до закрытия приложения.")

    def _set_variants(self, titles):
        self._variants = [t[:100] for t in titles[:3] if isinstance(t, str) and t.strip()]
        self.variants.clear()
        for title in self._variants:
            self.variants.addItem(title, title)
        self.variants.setCurrentIndex(-1)
        self.variants.setVisible(bool(self._variants))

    def select_variant(self, index):
        if 0 <= index < len(self._variants):
            self.title.setText(self._variants[index])

    def copy_hashtags(self):
        self.copy_text(" ".join(hashtags_from_text(self.description.toPlainText())), "Хештеги")

    def start_ai(self):
        if self.ai_busy or (self.task and self.task.isRunning()):
            return
        if not self.can_generate():
            self.ai_status.setText("Сначала поставь очередь на паузу или дождись завершения нарезки.")
            return
        c = dict(self.clip())
        if not c:
            return
        data = self._clip_data.get(c["id"], {})
        c.update(game_profile=data.get("game_profile", ""), profile_name=data.get("profile_name", ""))
        self._store_draft()
        self.ai_busy = True
        self._ai_clip_id = c["id"]
        model = self.config.get("vision_model", "qwen2.5vl:3b") if self.config else "qwen2.5vl:3b"
        self.task = MetadataTask(c, model, self.tone.currentData(), list(self._variants))
        self.task.progress.connect(self.ai_status.setText)
        self.task.done.connect(self._receive_metadata)
        self.task.failed.connect(self.ai_status.setText)
        self.task.finished.connect(self._ai_done)
        self.task.finished.connect(self._release_finished_task)
        self.ai_status.setText("AI: начинаю анализ…")
        self._refresh_controls()
        self.task.start()

    def cancel_ai(self):
        if self.ai_busy and isinstance(self.task, MetadataTask):
            self.task.cancel()
            self.ai_cancel.setEnabled(False)
            self.ai_status.setText("Останавливаю AI…")

    def _receive_metadata(self, result):
        # The selectors are locked while AI works; never overwrite another clip.
        if self._active_clip_id != self._ai_clip_id or not self.clip():
            self.ai_status.setText("Клип изменился; результат не применён.")
            return
        self._set_variants(list(result.titles))
        self.title.setText(result.titles[0])
        self.description.setPlainText(result.full_description)
        self._store_draft()
        basis = f"кадров: {result.frame_count} + доступный текст речи" if result.frame_count else "текст речи"
        self.ai_status.setText(f"Готово · {basis}. Выбери вариант названия или поправь текст.")

    def _ai_done(self):
        self.ai_busy = False
        self._ai_clip_id = None
        self._refresh_controls()
        self.ai_finished.emit()

    def _release_finished_task(self):
        task = self.sender()
        if task is self.task:
            self.task = None
        if task is not None:
            task.deleteLater()

    def refresh(self):
        current = self.channel.currentData()
        cards = (self.service.list_clip_cards() if hasattr(self.service, "list_clip_cards")
                 else self.service.list_clips())
        self._clip_data = {c["id"]: c for c in cards}
        self.channel.blockSignals(True)
        self.channel.clear()
        self.channel.addItem("Все каналы", "")
        channels = {}
        for c in self._clip_data.values():
            pid = c.get("streamer_profile_id") or ""
            if pid:
                channels[pid] = c.get("profile_name") or "Удалённый профиль"
        for pid, name in sorted(channels.items(), key=lambda t: t[1].casefold()):
            self.channel.addItem(name, pid)
        self.channel.setCurrentIndex(max(0, self.channel.findData(current)))
        self.channel.blockSignals(False)
        self._apply_filters()

    def _apply_filters(self):
        current = self.clips.currentData()
        channel = self.channel.currentData()
        state = self.state_filter.currentData()
        self.clips.blockSignals(True)
        self.clips.clear()
        for c in self._clip_data.values():
            if channel and c.get("streamer_profile_id") != channel:
                continue
            if state == "published" and not c.get("published"):
                continue
            if state == "unpublished" and c.get("published"):
                continue
            label = (f"[{c['profile_name']}] " if c.get("profile_name") else "") + str(c["title"])
            self.clips.addItem(label, c["id"])
        i = self.clips.findData(current)
        self.clips.setCurrentIndex(i if i >= 0 else (0 if self.clips.count() else -1))
        self.clips.blockSignals(False)
        self.on_clip_changed()

    def clip(self):
        cid = self.clips.currentData()
        return (self.service.get_clip(cid) or {}) if cid else {}

    def on_clip_changed(self):
        cid = self.clips.currentData()
        if cid != self._active_clip_id:
            self._store_draft()
            self._active_clip_id = cid
            self._loading_draft = True
            try:
                self.image_path = None
                self.preview.clear()
                self.preview.setText("Обложка не выбрана")
                self.cover_name.setText("Необязательно. Выбери готовый PNG, JPG или WebP.")
                if cid in self._drafts:
                    title, desc, cover, titles = self._drafts[cid]
                    self.title.setText(title)
                    self.description.setPlainText(desc)
                    self._set_variants(titles)
                    if cover:
                        self.show_image(cover)
                else:
                    try:
                        draft = json.loads(self.clip().get("publication_draft_json") or "{}")
                    except (ValueError, TypeError):
                        draft = {}
                    if (isinstance(draft, dict) and isinstance(draft.get("title"), str)
                            and isinstance(draft.get("description"), str)):
                        self.title.setText(draft["title"][:100])
                        self.description.setPlainText(draft["description"])
                        titles = draft.get("titles", [])
                        self._set_variants(titles if isinstance(titles, list) else [])
                        self._saved_drafts[cid] = draft
                    else:
                        self.metadata()
            finally:
                self._loading_draft = False
            self.ai_status.setText("Старое описание похоже на инструкцию. Нажми AI-заполнение заново."
                                   if contains_instruction(self.description.toPlainText())
                                   else "Локальная AI: речь и кадры клипа. Без платного API.")
            self.status.setText("Выбери площадку для экспорта." if cid else "Нет клипов по выбранным фильтрам.")
        self._refresh_controls()

    def _refresh_controls(self):
        c = self.clip()
        available = bool(c)
        try:
            self.video_path()
            has_file = True
        except (ValueError, OSError):
            has_file = False
        for b in (self.path_button, self.folder_button, self.play_button, self.youtube_button, self.tiktok_button, self.api_upload):
            b.setEnabled(has_file)
        for b in (self.title, self.description, self.copy_title, self.copy_desc, self.copy_tiktok,
                  self.copy_tags, self.reset_metadata, self.mark_button, self.variants, self.tone):
            b.setEnabled(available and not self.ai_busy)
        self.pick_cover.setEnabled(available)
        self.ai_button.setEnabled(available and not self.ai_busy)
        self.ai_cancel.setVisible(self.ai_busy)
        self.ai_cancel.setEnabled(self.ai_busy)
        for selector in (self.channel, self.state_filter, self.clips):
            selector.setEnabled(not self.ai_busy)
        for b in (self.youtube_button, self.tiktok_button, self.api_upload):
            b.setEnabled(has_file and not self.ai_busy)
        for b in (self.copy_cover, self.remove_cover):
            b.setEnabled(available and bool(self.image_path))
        if not available:
            self.clip_info.setText("Нет клипов по выбранным фильтрам.")
            return
        data = self._clip_data.get(c["id"], {})
        duration = round(float(c.get("duration") or 0))
        state = "Опубликован" if c.get("published") else "Не опубликован"
        path_text = "Файл готов" if has_file else "Файл не найден"
        self.clip_info.setText(f"{data.get('profile_name') or 'Без профиля'} · {duration} сек. · {state} · {path_text}")
        self.mark_button.setText("Снять отметку публикации" if c.get("published") else "Отметить опубликованным")

    def metadata(self):
        c = self.clip()
        self._set_variants([])
        self.title.setText(str(c.get("title") or "")[:100])
        # Do not publish a full transcript by default: it is often noisy and
        # can spoil the joke. The user can freely edit this draft.
        self.description.setPlainText("#shorts #twitch" if c else "")

    def copy_text(self, value, label):
        if not value.strip():
            self.status.setText(f"{label}: нечего копировать.")
            return
        QApplication.clipboard().setText(value)
        self.status.setText(f"{label} скопировано. Вставь через Ctrl+V.")

    def video_path(self):
        return existing_file(self.clip().get("file_path"))

    def copy_video_path(self):
        try:
            self.copy_text(str(self.video_path()), "Путь к видео")
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))

    def copy_cover_path(self):
        try:
            self.copy_text(str(existing_file(self.image_path, label="Обложка")), "Путь к обложке")
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))

    def _open_local(self, directory=False):
        try:
            path = self.video_path()
            if directory:
                path = path.parent
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self.status.setText(f"Не удалось открыть: {path}")
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))

    def open_clip_folder(self):
        self._open_local(True)

    def open_video(self):
        self._open_local()

    def browser_export(self, platform):
        try:
            path = self.video_path()
            QApplication.clipboard().setText(str(path))
            opened = open_upload_page(platform)
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        if not opened:
            self.status.setText(f"Не удалось открыть браузер. Путь к видео скопирован. Открой вручную: {UPLOAD_URLS[platform]}")
            return
        name = "YouTube" if platform == "youtube" else "TikTok"
        self.status.setText(f"{name} открыт. Вставь путь к видео в окно выбора файла (Ctrl+V), затем перенеси название и описание. Проверь аккаунт и подтверди публикацию на сайте.")

    def show_image(self, path):
        # Scale the image during decode, avoid allocating enormous images.
        reader = QImageReader(str(path))
        size = reader.size()
        if size.isValid():
            size.scale(320, 145, Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        pix = QPixmap.fromImage(reader.read())
        if pix.isNull():
            self.status.setText("Не удалось открыть обложку. Выбери другой файл.")
            return False
        self.image_path = str(path)
        self.preview.setPixmap(pix)
        self.cover_name.setText(Path(path).name)
        self.cover_name.setToolTip(str(path))
        self._refresh_controls()
        return True

    def pick(self):
        if not self.clip():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Выбрать готовую обложку", "", "Изображения (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.show_image(path)

    def clear_cover(self):
        self.image_path = None
        self.preview.clear()
        self.preview.setText("Обложка не выбрана")
        self.cover_name.setText("Необязательно. Выбери готовый PNG, JPG или WebP.")
        self.cover_name.setToolTip("")
        self._refresh_controls()

    def toggle_published(self):
        c = self.clip()
        if not c:
            return
        published = not bool(c.get("published"))
        self.service.set_published(c["id"], published)
        self.refresh()
        self.publication_changed.emit()
        self.status.setText("Отметка публикации сохранена." if published else "Отметка публикации снята.")

    def run_task(self, fn, done):
        if self.ai_busy or (self.task and self.task.isRunning()):
            return
        self.status.setText("Выполняется…")
        self.task = Task(fn)
        self.task.done.connect(done)
        self.task.failed.connect(self.status.setText)
        self.task.finished.connect(self._release_finished_task)
        self.task.start()

    def auth(self):
        if self.ai_busy:
            self.status.setText("Сначала дождись AI-заполнения или отмени его.")
            return
        p, _ = QFileDialog.getOpenFileName(self, "OAuth Desktop client JSON", "", "JSON (*.json)")
        if p:
            self.run_task(lambda: bool(youtube_credentials(p)), lambda _: self.status.setText("YouTube подключён."))

    def upload(self):
        c = self.clip()
        title = self.title.text().strip()
        desc = self.description.toPlainText()
        privacy = self.privacy.currentData()
        try:
            path = self.video_path()
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        if not title:
            self.status.setText("Введи название ролика.")
            return
        if QMessageBox.question(self, "YouTube", f"Загрузить {title} ({self.privacy.currentText()})?") != QMessageBox.StandardButton.Yes:
            return

        def done(vid):
            self.service.set_published(c["id"], True)
            self.refresh()
            self.publication_changed.emit()
            self.status.setText("Загружено: https://youtu.be/" + str(vid))
            try:
                with (DATA_DIR / "publication_history.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"clip_id": c["id"], "video_id": vid, "date": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            except OSError:
                self.status.setText("Видео загружено, но не удалось записать историю: https://youtu.be/" + str(vid))

        self.run_task(lambda: upload_youtube(path, title, desc, privacy), done)
