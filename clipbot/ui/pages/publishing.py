import random
from pathlib import Path
import json
import logging
from threading import Event
from datetime import datetime
from PySide6.QtCore import QThread, Signal, Slot, Qt, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QLineEdit,QTextEdit,QFileDialog,QMessageBox,QScrollArea,QProgressBar,QSlider,QInputDialog)
from ...paths import DATA_DIR
from ...processing.visual import best_reference, frame_jpeg
from ...processing.local_ai import LocalAI
from ...runtime_tools import find_ffmpeg_pair
from ...services.publishing import youtube_credentials, upload_youtube
from ...services.preview_runtime import generate_preview, installation_needed, PreviewCancelled
from ...services.preview_prompt import split_scene_and_caption, translate_local, compose_prompt, needs_translation, translator_ready, make_cover_brief, validated_cover_prompt
from ..preview_caption import compose_cover
from ...services.browser_export import existing_file, open_upload_page, tiktok_caption, UPLOAD_URLS

class Task(QThread):
    done=Signal(object)
    failed=Signal(str)
    def __init__(self, fn):
        super().__init__(); self.fn=fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as e: self.failed.emit(str(e))

class PreviewTask(QThread):
    progress=Signal(str,int)
    translated=Signal(str)
    done=Signal(object)
    failed=Signal(str)

    def __init__(self,scene,ratio,output,options,parent=None):
        super().__init__(parent)
        self.scene=scene; self.ratio=ratio; self.output=output; self.options=options
        self.cancel_event=Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            def check():
                if self.cancel_event.is_set(): raise PreviewCancelled("Генерация остановлена")
            if self.options.get("smart_reference"):
                self.progress.emit("Подбор читаемого кадра…",-1)
                ffmpeg,_=find_ffmpeg_pair()
                if not ffmpeg:
                    import imageio_ffmpeg
                    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
                self.options["timestamp"]=best_reference(ffmpeg,self.options["reference"],self.options["duration"],check)
            scene=self.scene
            if self.options.get("refine_prompt"):
                try:
                    self.progress.emit("Qwen уточняет идею обложки по кадру и репликам…",-1)
                    images=[]
                    if self.options.get("reference"):
                        ffmpeg,_=find_ffmpeg_pair()
                        if not ffmpeg:
                            import imageio_ffmpeg
                            ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
                        images=[frame_jpeg(ffmpeg,self.options["reference"],self.options.get("timestamp") or 0,check)]
                    with LocalAI(self.options["vision_model"],check,lambda s:self.progress.emit(s,-1)) as ai:
                        scene=validated_cover_prompt(ai.ask(make_cover_brief(scene,self.options.get("transcript",""),
                            self.options["caption"],bool(images)),images,max_tokens=350))
                except Exception:
                    check()
                    logging.getLogger(__name__).exception("Cover prompt refinement failed")
                    self.progress.emit("AI-подготовка недоступна · локальный перевод",-1)
            english=translate_local(scene,self.progress.emit,self.cancel_event.is_set)
            self.translated.emit(english)
            prompt=compose_prompt(english,self.options["style"],self.options["caption"])
            final=generate_preview(prompt,self.ratio,self.output,self.progress.emit,self.cancel_event.is_set,
                quality=self.options["quality"],model=self.options["model"],
                reference=self.options["reference"],timestamp=self.options["timestamp"],denoise=self.options["denoise"], backend=self.options.get("backend", "auto"), custom_root=self.options.get("custom_root"))
            self.done.emit({"path":final,"english":english,"caption":self.options["caption"],"position":self.options["position"],"logos":self.options["logos"]})
        except PreviewCancelled as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            logging.getLogger(__name__).exception("Preview generation failed")
            self.failed.emit(str(exc))


class PublishingPage(QWidget):
    def __init__(self, service, queue_busy=lambda:False, config=None):
        super().__init__(); self.service=service; self.task=None; self.image_path=None
        self.preview_task=None; self.queue_busy=queue_busy; self.config=config
        self.base_image_path=None; self.reference=None; self.reference_time=None; self.logos=[None,None]; self.auto_caption=""
        root=QVBoxLayout(self); scroll=QScrollArea(); scroll.setWidgetResizable(True); root.addWidget(scroll)
        body=QWidget(); scroll.setWidget(body); layout=QVBoxLayout(body); layout.setContentsMargins(22,18,22,22); layout.setSpacing(12)
        def section(text):
            label=QLabel(text); label.setObjectName("SectionTitle"); layout.addWidget(label)
        def note(text):
            label=QLabel(text); label.setWordWrap(True); label.setObjectName("Muted"); layout.addWidget(label)
        def button(text, fn):
            b=QPushButton(text); b.clicked.connect(fn); layout.addWidget(b); return b
        heading=QLabel('Публикация через браузер'); heading.setObjectName('PageTitle'); layout.addWidget(heading)
        hint=QLabel('Используется твой обычный браузер и уже открытый аккаунт. OAuth JSON не нужен. Выбери клип, открой площадку, вставь путь к файлу в окно загрузки и подтверди публикацию сам.')
        hint.setWordWrap(True); hint.setObjectName('PanelHint'); layout.addWidget(hint)
        section('1. Выбери клип')
        self.clips=QComboBox(); layout.addWidget(self.clips)
        preview_heading=QLabel('2. Создай обложку (необязательно)'); preview_heading.setObjectName('SectionTitle'); layout.addWidget(preview_heading)
        preview_hint=QLabel('Локальный перевод русского промпта, стили и перерисовка по референсу. Для узнаваемого аватара добавь свою картинку или кадр.')
        preview_hint.setWordWrap(True); layout.addWidget(preview_hint)
        self.prompt=QTextEdit(); self.prompt.setPlaceholderText('Опиши будущую обложку по-русски или по-английски'); self.prompt.setMaximumHeight(100); layout.addWidget(self.prompt)
        self.english_prompt=QTextEdit(); self.english_prompt.setPlaceholderText('Английский вариант заполняется автоматически; при желании измени вручную'); self.english_prompt.setMaximumHeight(84); layout.addWidget(self.english_prompt)
        self.prompt.textChanged.connect(self.prompt_changed)
        button('✨ Идея превью из клипа',self.suggest_cover)
        note('Формат, стиль и качество. Высокое качество требует больше времени и памяти.')
        options=QHBoxLayout(); layout.addLayout(options)
        self.ratio=QComboBox()
        self.ratio.addItem('16:9 · YouTube','16:9')
        self.ratio.addItem('9:16 · Shorts / TikTok','9:16')
        options.addWidget(self.ratio)
        self.style=QComboBox()
        for text,key in (('Игровой','gaming'),('Мемный','meme'),('Эпичный','epic'),('Без стилевого пресета','neutral')): self.style.addItem(text,key)
        options.addWidget(self.style)
        self.quality=QComboBox(); self.quality.addItem('Стандарт · 1024×576 / 26 шагов','standard'); self.quality.addItem('Высокое · 1280×720 / 32 шага','high'); options.addWidget(self.quality)
        self.model=QComboBox(); self.model.addItem('SDXL Base · существующая модель','base'); self.model.addItem('Juggernaut XL · кино/реализм (+7,1 ГБ)','juggernaut'); layout.addWidget(self.model)
        if config:
            self.quality.setCurrentIndex(max(0,self.quality.findData(config.get('preview_quality'))))
            note('Профиль ПК: '+str(config.get('hardware_summary',''))+' · модели скачиваются по запросу.')
        note('Умный кадр выбирается по AI-оценке события или чёткости/яркости. Можно выбрать случайный или ручной референс.')
        self.ref_mode=QComboBox(); self.ref_mode.addItem('Умный кадр клипа', 'smart'); self.ref_mode.addItem('Случайный кадр клипа', 'random'); self.ref_mode.addItem('Ручной референс', 'manual'); self.ref_mode.addItem('Без референса', 'none'); layout.addWidget(self.ref_mode)
        self.ref_mode.currentIndexChanged.connect(self.reference_mode_changed)
        refs=QHBoxLayout(); layout.addLayout(refs)
        for label, fn in (('Картинка-референс',self.pick_reference),('Кадр из клипа',self.pick_frame),('Убрать',self.clear_reference)):
            b=QPushButton(label); b.clicked.connect(fn); refs.addWidget(b)
        self.ref_label=QLabel('Умный подбор детального кадра'); self.ref_label.setWordWrap(True); layout.addWidget(self.ref_label)
        self.denoise_label=QLabel('Сила перерисовки: 55% (меньше — ближе к референсу)'); layout.addWidget(self.denoise_label)
        self.denoise=QSlider(Qt.Orientation.Horizontal); self.denoise.setRange(15,90); self.denoise.setValue(55); self.denoise.setEnabled(True); self.denoise.valueChanged.connect(lambda value:self.denoise_label.setText(f'Сила перерисовки: {value}% (меньше — ближе к референсу)')); layout.addWidget(self.denoise)
        self.preview=QLabel('Нет обложки'); self.preview.setMinimumHeight(200); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); layout.addWidget(self.preview)
        actions=QHBoxLayout(); layout.addLayout(actions)
        self.generate_button=QPushButton('Сгенерировать'); self.generate_button.setObjectName('PrimaryButton'); self.generate_button.clicked.connect(self.generate); actions.addWidget(self.generate_button)
        self.cancel_button=QPushButton('Остановить'); self.cancel_button.setObjectName('WarningButton'); self.cancel_button.setEnabled(False); self.cancel_button.clicked.connect(self.cancel_preview); actions.addWidget(self.cancel_button)
        self.preview_progress=QProgressBar(); self.preview_progress.setRange(0,100); self.preview_progress.setValue(0); self.preview_progress.hide(); layout.addWidget(self.preview_progress)
        self.preview_status=QLabel('Готов к генерации.'); self.preview_status.setWordWrap(True); self.preview_status.setObjectName('PanelHint'); layout.addWidget(self.preview_status)
        button('Загрузить свою обложку',self.pick)
        self.caption=QLineEdit(); self.caption.setPlaceholderText('Надпись (например, ДОЛГ). Берётся из кавычек после слова «надпись»'); self.caption.setMaxLength(120); layout.addWidget(self.caption)
        self.caption_position=QComboBox(); self.caption_position.addItem('Надпись сверху','top'); self.caption_position.addItem('Надпись снизу','bottom'); layout.addWidget(self.caption_position)
        logos=QHBoxLayout(); layout.addLayout(logos)
        self.logo_buttons=[]
        for i,label in enumerate(('Логотип слева','Логотип справа')):
            b=QPushButton(label); b.clicked.connect(lambda checked=False,i=i:self.pick_logo(i)); logos.addWidget(b); self.logo_buttons.append(b)
        clear_logos=QPushButton('Убрать логотипы'); clear_logos.clicked.connect(self.clear_logos); logos.addWidget(clear_logos)
        button('Сохранить обложку с надписью',self.save_image).setObjectName('SuccessButton')
        button('Копировать путь к обложке',self.copy_cover_path)
        section('3. Название и описание')
        self.title=QLineEdit(); self.title.setPlaceholderText('Название'); layout.addWidget(self.title)
        self.description=QTextEdit(); self.description.setPlaceholderText('Описание и хештеги'); self.description.setMaximumHeight(120); layout.addWidget(self.description)
        button('Заполнить из клипа',self.metadata)
        section('4. Экспорт в браузер')
        note('Откроется сайт площадки. Выбери файл, вставь название и описание и подтверди публикацию самостоятельно.')
        platforms=QHBoxLayout(); layout.addLayout(platforms)
        for platform,label in (('youtube','Экспорт в YouTube Shorts'),('tiktok','Экспорт в TikTok')):
            export=QPushButton(label); export.setObjectName('SuccessButton'); export.setMinimumHeight(48)
            export.clicked.connect(lambda checked=False, platform=platform: self.browser_export(platform))
            platforms.addWidget(export)
        path_actions=QHBoxLayout(); layout.addLayout(path_actions)
        for label, fn in (('Копировать путь к видео',self.copy_video_path),('Открыть папку клипа',self.open_clip_folder)):
            action=QPushButton(label); action.clicked.connect(fn); path_actions.addWidget(action)
        text_actions=QHBoxLayout(); layout.addLayout(text_actions)
        for label, fn in (
            ('Копировать название',lambda: self.copy_text(self.title.text(),'Название')),
            ('Копировать описание',lambda: self.copy_text(self.description.toPlainText(),'Описание')),
            ('Подпись TikTok',lambda: self.copy_text(tiktok_caption(self.title.text(),self.description.toPlainText()),'Подпись TikTok')),
        ):
            action=QPushButton(label); action.clicked.connect(fn); text_actions.addWidget(action)
        self.status=QLabel('Выбери клип для публикации.'); self.status.setWordWrap(True); self.status.setObjectName('PanelHint'); layout.addWidget(self.status)
        advanced=button('Дополнительно: YouTube API (OAuth JSON)',lambda checked: self.api_panel.setVisible(checked))
        advanced.setCheckable(True)
        self.api_panel=QWidget(); api_layout=QVBoxLayout(self.api_panel)
        api_hint=QLabel('Не требуется для экспорта через браузер. Нужен отдельный OAuth Desktop client и зависимости publishing.txt.')
        api_hint.setWordWrap(True); api_layout.addWidget(api_hint)
        auth=QPushButton('Подключить YouTube API'); auth.clicked.connect(self.auth); api_layout.addWidget(auth)
        self.privacy=QComboBox(); self.privacy.addItems(['private','unlisted','public']); api_layout.addWidget(self.privacy)
        upload=QPushButton('Загрузить через YouTube API'); upload.clicked.connect(self.upload); api_layout.addWidget(upload)
        layout.addWidget(self.api_panel); self.api_panel.hide()
        self.clips.currentIndexChanged.connect(self.on_clip_changed)
        layout.addStretch()

    def refresh(self):
        current=self.clips.currentData()
        self.clips.blockSignals(True)
        try:
            self.clips.clear()
            for c in self.service.list_clips(): self.clips.addItem((f"[{c['profile_name']}] " if c.get('profile_name') else '')+c['title'],c['id'])
            i=self.clips.findData(current)
            if i>=0: self.clips.setCurrentIndex(i)
        finally:
            self.clips.blockSignals(False)
        if current != self.clips.currentData(): self.on_clip_changed()

    def clip(self):
        clip_id=self.clips.currentData()
        return (self.service.get_clip(clip_id) or {}) if clip_id else {}

    def on_clip_changed(self):
        self.metadata()
        self.image_path=None; self.base_image_path=None; self.preview.clear(); self.preview.setText('Нет обложки')
        if self.reference_time is not None: self.clear_reference()
        self.status.setText('Выбери площадку для экспорта.' if self.clip() else 'В библиотеке пока нет клипов.')

    def metadata(self):
        c=self.clip()
        self.title.setText(str(c.get('title') or '')[:100])
        self.description.setPlainText(str(c.get('transcript') or '')[:4500]+'\n#shorts #gaming #twitch' if c else '')

    def copy_text(self, value, label):
        if not value.strip():
            self.status.setText(f'{label}: нечего копировать.')
            return
        QApplication.clipboard().setText(value)
        self.status.setText(f'{label} скопировано. Вставь в нужное поле (Ctrl+V).')

    def video_path(self):
        return existing_file(self.clip().get('file_path'))

    def copy_video_path(self):
        try: self.copy_text(str(self.video_path()),'Путь к видео')
        except (ValueError,OSError) as exc: self.status.setText(str(exc))

    def copy_cover_path(self):
        try: self.copy_text(str(existing_file(self.image_path,label='Обложка')),'Путь к обложке')
        except (ValueError,OSError) as exc: self.status.setText(str(exc))

    def open_clip_folder(self):
        try:
            path=self.video_path()
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent))):
                self.status.setText(f'Не удалось открыть папку: {path.parent}')
        except (ValueError,OSError) as exc: self.status.setText(str(exc))

    def browser_export(self, platform):
        try:
            path=self.video_path()
            QApplication.clipboard().setText(str(path))
            opened=open_upload_page(platform)
        except (ValueError,OSError) as exc:
            self.status.setText(str(exc)); return
        if not opened:
            self.status.setText(f'Не удалось открыть браузер. Путь к видео скопирован. Открой вручную: {UPLOAD_URLS[platform]}')
            return
        steps=('Если открылся кабинет YouTube Studio, нажми «Создать → Добавить видео». ' if platform=='youtube' else '')
        self.status.setText('Путь к видео скопирован. '+steps+'Нажми «Выбрать файл», вставь путь (Ctrl+V) и нажми Enter. Затем скопируй название и описание или подпись TikTok. Проверь аккаунт и подтверди публикацию на сайте.')
    def run_task(self,fn,done):
        if self.task and self.task.isRunning(): return
        self.status.setText('Выполняется…'); self.task=Task(fn); self.task.done.connect(done); self.task.failed.connect(self.status.setText); self.task.start()
    def auth(self):
        p,_=QFileDialog.getOpenFileName(self,'OAuth Desktop client JSON','','JSON (*.json)')
        if p: self.run_task(lambda: bool(youtube_credentials(p)),lambda _:self.status.setText('YouTube подключён'))
    def show_image(self,p):
        pix=QPixmap(str(p))
        if pix.isNull():
            self.preview_status.setText('Не удалось открыть изображение.'); return
        self.image_path=str(p)
        self.preview.setPixmap(pix.scaled(650,520,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.preview_status.setText('Обложка готова')
    def pick(self):
        p,_=QFileDialog.getOpenFileName(self,'Обложка','','Images (*.png *.jpg *.jpeg *.webp)')
        if p: self.base_image_path=p; self.show_image(p)

    def suggest_cover(self):
        c=self.clip()
        if not c:
            self.preview_status.setText("Сначала выбери клип.")
            return
        try: f=json.loads(c.get("features_json") or "{}")
        except (ValueError,TypeError): f={}
        prompt=f.get("cover_prompt")
        if prompt:
            self.prompt.setPlainText(prompt)
        else:
            self.prompt.setPlainText("Игровая сцена из выбранного кадра, выразительная реакция героя и яркий контраст. "+str(c.get("title",""))[:84])
        self.caption.setText(str(c.get("title",""))[:48])
        self.ref_mode.setCurrentIndex(self.ref_mode.findData("smart"))
        self.preview_status.setText("Идея и надпись готовы. При желании уточни промпт.")

    def prompt_changed(self):
        self.english_prompt.clear()
        if self.auto_caption and self.caption.text()==self.auto_caption:
            self.caption.clear()
        self.auto_caption=""

    def reference_mode_changed(self):
        mode=self.ref_mode.currentData()
        self.denoise.setEnabled(mode in ('smart','random') or (mode=='manual' and bool(self.reference)))
        if mode=='smart': self.ref_label.setText('Лучший доступный кадр по AI/детализации')
        elif mode=='random': self.ref_label.setText('Новый случайный кадр при каждой генерации')
        elif mode=='none': self.ref_label.setText('Генерация только по тексту')
        else: self.ref_label.setText('Выбери картинку или кадр вручную')

    def pick_reference(self):
        path,_=QFileDialog.getOpenFileName(self,'Картинка аватара или композиции','','Images (*.png *.jpg *.jpeg *.webp)')
        if path:
            self.ref_mode.setCurrentIndex(self.ref_mode.findData("manual"))
            self.reference=path; self.reference_time=None
            self.ref_label.setText('Картинка: '+Path(path).name); self.denoise.setEnabled(True)

    def pick_frame(self):
        try: path=self.video_path()
        except (ValueError,OSError) as exc: self.preview_status.setText(str(exc)); return
        duration=float(self.clip().get('duration') or 0)
        if duration<=0: self.preview_status.setText('Неизвестна длительность клипа.'); return
        value,ok=QInputDialog.getDouble(self,'Кадр из клипа','Время кадра от начала клипа, сек.',duration/2,0,max(0,duration-.1),1)
        if ok:
            self.ref_mode.setCurrentIndex(self.ref_mode.findData("manual"))
            self.reference=str(path); self.reference_time=value
            self.ref_label.setText(f'Кадр клипа: {value:.1f} сек.'); self.denoise.setEnabled(True)

    def clear_reference(self):
        self.reference=None; self.reference_time=None
        self.reference_mode_changed()

    def pick_logo(self,index):
        path,_=QFileDialog.getOpenFileName(self,'Логотип (желательно PNG с прозрачным фоном)','','Images (*.png *.jpg *.jpeg *.webp)')
        if path:
            self.logos[index]=path; self.logo_buttons[index].setText(Path(path).name)

    def clear_logos(self):
        self.logos=[None,None]
        for b,label in zip(self.logo_buttons,('Логотип слева','Логотип справа')): b.setText(label)

    def preview_running(self):
        return bool(self.preview_task and self.preview_task.isRunning())

    @Slot(str,int)
    def preview_update(self,message,percent):
        self.preview_status.setText(message)
        if percent<0:
            self.preview_progress.setRange(0,0)
        else:
            self.preview_progress.setRange(0,100); self.preview_progress.setValue(percent)

    def cancel_preview(self):
        if self.preview_running():
            self.preview_task.cancel()
            self.cancel_button.setEnabled(False)
            self.preview_status.setText('Останавливаю генератор…')

    @Slot()
    def preview_finished(self):
        self.generate_button.setEnabled(True); self.cancel_button.setEnabled(False)
        self.prompt.setEnabled(True); self.english_prompt.setEnabled(True)
        self.preview_progress.hide()
        if self.preview_task:
            self.preview_task.deleteLater()
            self.preview_task=None

    @Slot(str)
    def preview_translated(self,english):
        self.english_prompt.setPlainText(english)

    @Slot(object)
    def preview_done(self,result):
        raw=result["path"]; path=raw; warning=""
        if result["caption"] or any(result["logos"]):
            try:
                output=Path(raw).with_name(Path(raw).stem+"_cover.png")
                path=compose_cover(raw,output,result["caption"],result["position"],result["logos"])
            except (OSError,ValueError) as exc:
                warning=f'Картинка сохранена, не удалось наложить слои: {exc}'
        if self.clips.currentData()!=self.preview_clip_id:
            self.preview_status.setText(warning or f'Обложка сохранена: {path}'); return
        self.base_image_path=raw
        self.show_image(path)
        if warning: self.preview_status.setText(warning)

    @Slot(str)
    def preview_error(self,message):
        self.preview_status.setText(message)

    def generate(self):
        if self.preview_running(): return
        custom_root = self.config.get('preview_custom_root', '') if self.config else ''
        backend = self.config.get('preview_backend', 'auto') if self.config else 'auto'
        if self.config and not custom_root and not self.config.get('preview_supported', True):
            self.preview_status.setText('Локальный генератор не рекомендован: нужна NVIDIA от 6 ГиБ, RAM от 16 ГиБ и актуальный драйвер. Для AMD/Intel укажи совместимую сборку ComfyUI в настройках или загрузи готовую обложку.'); return
        if self.queue_busy():
            self.preview_status.setText('Сначала останови очередь нарезки или дождись её окончания, чтобы освободить GPU.'); return
        prompt=self.prompt.toPlainText().strip()
        scene, extracted=split_scene_and_caption(prompt)
        override=self.english_prompt.toPlainText().strip()
        if override: scene=override
        if not scene: self.preview_status.setText('Введи промпт.'); return
        if len(scene)>1500: self.preview_status.setText('Сократи промпт до 1500 символов.'); return
        caption=self.caption.text().strip() or extracted
        if len(caption)>120: self.preview_status.setText('Сократи надпись до 120 символов.'); return
        if extracted and not self.caption.text().strip():
            self.caption.setText(extracted); self.auto_caption=extracted
        model=self.model.currentData()
        if not custom_root and self.config and not self.config.get('preview_disk_ready', True) and installation_needed(model=model):
            self.preview_status.setText('Для установки генератора может потребоваться 24 ГиБ. Освободи место и повтори проверку ПК в настройках.'); return
        downloads=[]
        if not custom_root and installation_needed(model=model): downloads.append('ComfyUI/выбранная модель (до ~9 ГБ)')
        if needs_translation(scene) and not translator_ready(): downloads.append('локальный переводчик (~85 МБ)')
        refine=not override and bool(self.config and self.config.get("analysis_mode","smart")!="fast")
        if refine and not (Path(DATA_DIR).parent/"models"/"ollama"/"manifests").exists():
            downloads.append("Ollama + Qwen для понимания промпта (несколько ГБ)")
        if downloads:
            answer=QMessageBox.question(self,'Загрузка компонентов','Скачать: '+', '.join(downloads)+'? Уже установленные компоненты не скачиваются повторно.')
            if answer!=QMessageBox.StandardButton.Yes: return
        if self.queue_busy():
            self.preview_status.setText('Очередь уже запущена. Дождись её завершения.'); return
        from uuid import uuid4
        p=DATA_DIR/'output'/('preview_'+uuid4().hex+'.png')
        self.preview_clip_id=self.clips.currentData()
        reference, timestamp = self.reference, self.reference_time
        mode=self.ref_mode.currentData()
        if mode=='none': reference, timestamp=None,None
        elif mode in ('smart','random'):
            try:
                reference=str(self.video_path()); duration=float(self.clip().get('duration') or 0)
                if duration<=0: raise ValueError('Неизвестна длительность клипа.')
                timestamp=random.uniform(duration*.1,duration*.9)
                if mode=='smart':
                    try: features=json.loads(self.clip().get("features_json") or "{}")
                    except (ValueError,TypeError): features={}
                    timestamp=features.get("cover_time")
                    self.ref_label.setText("Подбор кадра при генерации" if timestamp is None else f"AI выбрала кадр: {timestamp:.1f} сек.")
                else: self.ref_label.setText(f'Случайный кадр: {timestamp:.1f} сек.')
            except (ValueError,OSError) as exc:
                self.preview_status.setText(str(exc)+' Выбери клип или режим без референса.'); return
        options={"backend":backend,"custom_root":custom_root,"style":self.style.currentData(),"quality":self.quality.currentData(),"model":model,
                 "reference":reference,"timestamp":timestamp,"denoise":self.denoise.value()/100,
                 "smart_reference":mode=="smart" and timestamp is None,"duration":float(self.clip().get("duration") or 0),
                 "refine_prompt":refine,"vision_model":self.config.get("vision_model","qwen2.5vl:3b") if self.config else "qwen2.5vl:3b",
                 "transcript":str(self.clip().get("transcript") or ""),
                 "caption":caption,"position":self.caption_position.currentData(),"logos":tuple(self.logos)}
        self.preview_task=PreviewTask(scene,self.ratio.currentData(),p,options,self)
        self.preview_task.progress.connect(self.preview_update)
        self.preview_task.translated.connect(self.preview_translated)
        self.preview_task.done.connect(self.preview_done)
        self.preview_task.failed.connect(self.preview_error)
        self.preview_task.finished.connect(self.preview_finished)
        self.generate_button.setEnabled(False); self.cancel_button.setEnabled(True)
        self.prompt.setEnabled(False); self.english_prompt.setEnabled(False)
        self.preview_progress.show(); self.preview_update('Подготовка генератора…',-1)
        self.preview_task.start()

    def save_image(self):
        if not self.base_image_path and not self.image_path: return
        p,_=QFileDialog.getSaveFileName(self,'Сохранить обложку','preview.png','PNG (*.png)')
        if not p:return
        try:
            self.show_image(compose_cover(self.base_image_path or self.image_path,p,self.caption.text(),self.caption_position.currentData(),tuple(self.logos)))
        except (OSError,ValueError) as exc:
            self.preview_status.setText(str(exc))

    def upload(self):
        c=self.clip(); path=Path(c.get('file_path','')); title=self.title.text().strip(); desc=self.description.toPlainText(); privacy=self.privacy.currentText()
        if not path.is_file() or not title: self.status.setText('Выбери клип и название.'); return
        if QMessageBox.question(self,'YouTube',f'Загрузить {title} ({privacy})?')!=QMessageBox.StandardButton.Yes:return
        def done(vid):
            self.status.setText('Загружено: https://youtu.be/'+vid)
            self.service.set_published(c['id'],True)
            with (DATA_DIR/'publication_history.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps({'clip_id':c['id'],'video_id':vid,'date':datetime.now().isoformat()},ensure_ascii=False)+'\n')
        self.run_task(lambda:upload_youtube(path,title,desc,privacy),done)
