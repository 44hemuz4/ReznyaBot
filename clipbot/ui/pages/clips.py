from __future__ import annotations

import shutil
import json
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import (
    QFileDialog, QInputDialog, QComboBox, QLineEdit, QPushButton, QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSlider,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget

    MULTIMEDIA_AVAILABLE = True
except ImportError:  # defensive fallback for stripped-down Qt installs
    QAudioOutput = QMediaPlayer = QVideoWidget = None  # type: ignore[assignment,misc]
    MULTIMEDIA_AVAILABLE = False

from ...services.clip_service import ClipService
from .common import muted_label
from ..feed_geometry import feed_geometry
from ..glass import GlassPanel


if MULTIMEDIA_AVAILABLE:
    class FeedVideoWidget(QVideoWidget):
        """Portrait feed surface with mouse-wheel and drag navigation."""

        navigate_requested = Signal(int)
        tapped = Signal()
        double_tapped = Signal()

        def __init__(self, parent: QWidget | None = None) -> None:
            super().__init__(parent)
            self._press_position = None
            self._tap_timer = QTimer(self)
            self._tap_timer.setSingleShot(True)
            self._tap_timer.setInterval(240)
            self._tap_timer.timeout.connect(self.tapped.emit)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setObjectName("FeedVideoSurface")
            self.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)

        def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
            if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_PageDown):
                self.navigate_requested.emit(1)
                event.accept()
                return
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_PageUp):
                self.navigate_requested.emit(-1)
                event.accept()
                return
            if event.key() == Qt.Key.Key_Space:
                self.tapped.emit()
                event.accept()
                return
            super().keyPressEvent(event)

        def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
            delta = event.angleDelta().y() or event.pixelDelta().y()
            if delta:
                self.navigate_requested.emit(-1 if delta > 0 else 1)
                event.accept()
                return
            super().wheelEvent(event)

        def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
            if event.button() == Qt.MouseButton.LeftButton:
                self.setFocus(Qt.FocusReason.MouseFocusReason)
                self._press_position = event.position().toPoint()
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
            if event.button() == Qt.MouseButton.LeftButton and self._press_position is not None:
                end = event.position().toPoint()
                dx = end.x() - self._press_position.x()
                dy = end.y() - self._press_position.y()
                self._press_position = None
                if abs(dy) >= 60 and abs(dy) > abs(dx) * 1.2:
                    self.navigate_requested.emit(1 if dy < 0 else -1)
                else:
                    # Delay a single click briefly so a second click can become
                    # the familiar double-tap-to-like action without pausing.
                    self._tap_timer.start()
                event.accept()
                return
            super().mouseReleaseEvent(event)

        def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt override
            if event.button() == Qt.MouseButton.LeftButton:
                self._tap_timer.stop()
                self.double_tapped.emit()
                event.accept()
                return
            super().mouseDoubleClickEvent(event)
else:
    FeedVideoWidget = None  # type: ignore[assignment,misc]


class ClipsPage(QWidget):
    """TikTok-inspired single-clip feed backed by the local clip library."""

    feedback_saved = Signal()
    feed_loaded = Signal(object)
    content_ready = Signal()

    def __init__(self, clip_service: ClipService, config=None, defer_refresh=False) -> None:
        super().__init__()
        self.clip_service = clip_service
        self.config = config
        self._async_feed = defer_refresh
        self._feed_active = not defer_refresh
        self._feed_loading = False
        self._feed_generation = 0
        self._feed_autoplay = False
        self.feed_loaded.connect(self._receive_feed, Qt.ConnectionType.QueuedConnection)
        self._restore_id = config.get("last_feed_clip","") if config else ""
        self._search_timer=QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(250)
        self.clips: list[dict] = []
        self.current_index = -1
        self._loaded_clip_id: str | None = None

        self.setObjectName("ClipsFeedPage")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 8)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(12)
        title_column = QVBoxLayout()
        title_column.setSpacing(1)
        self.feed_title = QLabel("Для тебя")
        self.feed_title.setObjectName("FeedPageTitle")
        self.feed_underline = QFrame()
        self.feed_underline.setObjectName("FeedTitleUnderline")
        self.feed_underline.setFixedSize(38, 3)
        title_column.addWidget(self.feed_title)
        title_column.addWidget(self.feed_underline)
        header.addLayout(title_column)
        header.addStretch(1)
        self.counter_label = QLabel("0 клипов")
        self.counter_label.setObjectName("FeedCounter")
        header.addWidget(self.counter_label)
        self.navigation_hint = muted_label("Колёсико · свайп · ↑ / ↓")
        self.navigation_hint.setObjectName("FeedHint")
        header.addWidget(self.navigation_hint)
        root.addLayout(header)
        filters=QHBoxLayout()
        self.filter=QComboBox()
        for label,key in [("Все","all"),("Новые","new"),("Лайкнутые","liked"),("Дизлайкнутые","disliked"),("Готовые к публикации","ready"),("Опубликованные","published")]:
            self.filter.addItem(label,key)
        self.sort=QComboBox()
        for label,key in [("Сначала новые","date"),("По потенциалу","potential"),("По AI-оценке","score"),("По длительности","duration")]: self.sort.addItem(label,key)
        self.search=QLineEdit(); self.search.setPlaceholderText("Поиск по названию, речи, стриму")
        self.repeat=QCheckBox("Повтор")
        self.repeat.setChecked(bool(config and config.get("feed_repeat",False)))
        export=QPushButton("Экспорт лайкнутых")
        for w in (self.filter,self.sort,self.search): filters.addWidget(w)
        root.addLayout(filters)
        extra=QHBoxLayout()
        self.channel_filter=QComboBox(); self.channel_filter.addItem("Все каналы",None)
        extra.addWidget(self.channel_filter,1); extra.addStretch(1); extra.addWidget(self.repeat); extra.addWidget(export); root.addLayout(extra)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.sort.currentIndexChanged.connect(self.refresh)
        self.channel_filter.currentIndexChanged.connect(self.refresh)
        self._search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _: self._search_timer.start())
        self.repeat.toggled.connect(lambda checked: config.set("feed_repeat",checked) if config else None)
        export.clicked.connect(self._export_liked)

        self.feed_body = QWidget(self)
        # Do not let the previous fixed player size prevent shrinking the window.
        self.feed_body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        body = QHBoxLayout(self.feed_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(20)
        body.addStretch(1)

        # Left-side clip details, visually similar to the creator caption area.
        self.info_panel = QWidget(self.feed_body)
        self.info_panel.setObjectName("FeedInfoPanel")
        self.info_panel.setFixedWidth(260)
        info_layout = QVBoxLayout(self.info_panel)
        info_layout.setContentsMargins(6, 0, 6, 8)
        info_layout.setSpacing(12)
        info_layout.addStretch(1)

        self.info_eyebrow = QLabel("Найденный момент")
        self.info_eyebrow.setObjectName("FeedEyebrow")
        self.info_eyebrow.setWordWrap(True)
        self.clip_title = QLabel("Пока нет клипов")
        self.clip_title.setObjectName("FeedClipTitle")
        self.clip_title.setWordWrap(True)
        self.clip_title.setTextFormat(Qt.TextFormat.PlainText)
        self.clip_meta = muted_label("Информация о ролике появится после обработки записи.")
        self.clip_meta.setObjectName("FeedClipMeta")
        self.clip_score = muted_label("Оценка алгоритма: —")
        self.clip_score.setObjectName("FeedClipScore")
        self.clip_score.setTextFormat(Qt.TextFormat.PlainText)
        self.rating_label = muted_label("Оценка ещё не поставлена")
        self.rating_label.setObjectName("FeedRatingStatus")
        self.info_tip = muted_label("Листай вниз, чтобы перейти к следующему моменту. Двойной щелчок по видео — лайк.")
        self.info_tip.setObjectName("FeedHint")
        self.info_tip.setWordWrap(True)
        info_layout.addWidget(self.info_eyebrow)
        info_layout.addWidget(self.clip_title)
        info_layout.addWidget(self.clip_meta)
        info_layout.addSpacing(5)
        info_layout.addWidget(self.clip_score)
        info_layout.addWidget(self.rating_label)
        self.publish_button=QPushButton("Отметить опубликованным")
        self.publish_button.clicked.connect(self._toggle_published)
        self.undo_button=QPushButton("Убрать оценку")
        self.undo_button.clicked.connect(self._undo_rating)
        info_layout.addWidget(self.publish_button)
        info_layout.addWidget(self.undo_button)
        info_layout.addSpacing(12)
        info_layout.addWidget(self.info_tip)
        info_layout.addStretch(1)
        body.addWidget(self.info_panel, 0, Qt.AlignmentFlag.AlignVCenter)

        # Portrait player column. The video canvas is kept at 9:16 independently
        # of the source file's dimensions; Qt letterboxes landscape sources.
        self.video_column = QWidget(self.feed_body)
        self.video_column.setObjectName("FeedVideoColumn")
        video_layout = QVBoxLayout(self.video_column)
        video_layout.setContentsMargins(0, 0, 0, 0)
        video_layout.setSpacing(6)
        self.video_surface = QFrame(self.video_column)
        self.video_surface.setObjectName("FeedStage")
        self.video_surface.setMinimumSize(9, 16)
        surface_layout = QVBoxLayout(self.video_surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)

        if MULTIMEDIA_AVAILABLE:
            self.video_widget = FeedVideoWidget(self.video_surface)
            surface_layout.addWidget(self.video_widget)
            self.player = None
            self.audio_output = None
            self.video_widget.navigate_requested.connect(self._navigate)
            self.video_widget.tapped.connect(self._toggle_play)
            self.video_widget.double_tapped.connect(lambda: self._rate(1))
        else:
            self.player = None
            self.video_widget = None
            placeholder = muted_label(
                "Qt Multimedia недоступен. Перезапусти START.bat, чтобы восстановить видеоплеер."
            )
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            surface_layout.addWidget(placeholder)

        video_layout.addWidget(self.video_surface, 1, Qt.AlignmentFlag.AlignHCenter)
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.setObjectName("FeedTimeline")
        self.timeline.setRange(0, 0)
        self.timeline.sliderMoved.connect(self._seek)
        video_layout.addWidget(self.timeline, 0, Qt.AlignmentFlag.AlignHCenter)
        body.addWidget(self.video_column, 0, Qt.AlignmentFlag.AlignVCenter)

        # TikTok-like vertical action rail to the right of the video.
        self.action_rail = QWidget(self.feed_body)
        self.action_rail.setObjectName("FeedActionRail")
        self.action_rail.setFixedWidth(112)
        action_layout = QVBoxLayout(self.action_rail)
        action_layout.setContentsMargins(0, 0, 0, 8)
        action_layout.setSpacing(16)
        action_layout.addStretch(1)

        self.avatar_label = QLabel("CB")
        self.avatar_label.setObjectName("FeedAvatar")
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setFixedSize(62, 62)
        avatar_wrap = QHBoxLayout()
        avatar_wrap.addStretch(1)
        avatar_wrap.addWidget(self.avatar_label)
        avatar_wrap.addStretch(1)
        action_layout.addLayout(avatar_wrap)

        self.like_button, like_action = self._make_action("♥", "Лайк", "FeedLikeButton")
        self.dislike_button, dislike_action = self._make_action("👎", "Не моё", "FeedDislikeButton")
        self.download_button, download_action = self._make_action("↓", "Скачать", "FeedDownloadButton")
        action_layout.addLayout(like_action)
        action_layout.addLayout(dislike_action)
        action_layout.addLayout(download_action)
        action_layout.addStretch(1)
        body.addWidget(self.action_rail, 0, Qt.AlignmentFlag.AlignVCenter)
        body.addStretch(1)
        root.addWidget(self.feed_body, 1)

        self.empty_state = GlassPanel(self)
        self.empty_state.setObjectName("FeedEmptyState")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(30, 30, 30, 30)
        empty_layout.setSpacing(12)
        empty_layout.addStretch(1)
        empty_icon = QLabel("▶")
        empty_icon.setObjectName("FeedEmptyIcon")
        empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title = QLabel("Клипов пока нет")
        empty_title.setObjectName("FeedEmptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_description = muted_label(
            "Добавь запись YouTube или Twitch в «Новую задачу». После обработки найденные моменты появятся здесь."
        )
        empty_description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_description.setWordWrap(True)
        empty_layout.addWidget(empty_icon)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_description)
        empty_layout.addStretch(1)
        root.addWidget(self.empty_state, 1)

        self.like_button.clicked.connect(lambda: self._rate(1))
        self.dislike_button.clicked.connect(lambda: self._rate(-1))
        self.dislike_button.setToolTip("Дизлайк · правый клик, чтобы указать причину")
        self.dislike_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.dislike_button.customContextMenuRequested.connect(lambda _: self._dislike_reason())
        self.download_button.clicked.connect(self._download_clip)
        self._set_feed_enabled(False)
        if not defer_refresh: self.refresh()

    @staticmethod
    def _make_action(glyph: str, caption: str, object_name: str):
        wrapper = QVBoxLayout()
        wrapper.setContentsMargins(0, 0, 0, 0)
        wrapper.setSpacing(6)
        button = QToolButton()
        button.setObjectName(object_name)
        button.setText(glyph)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        button.setFixedSize(76, 76)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAccessibleName(caption)
        button.setToolTip(caption)
        label = QLabel(caption)
        label.setObjectName("FeedActionCaption")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wrapper.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        wrapper.addWidget(label)
        return button, wrapper

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._resize_feed()

    def _resize_feed(self) -> None:
        # Fit to both available dimensions, not a hardcoded 700px ceiling.
        geometry = feed_geometry(self.width(), self.height()-80)
        if getattr(self, "_last_feed_geometry", None) == geometry: return
        self._last_feed_geometry = geometry
        self.info_panel.setFixedWidth(geometry.info_width)
        self.action_rail.setFixedWidth(geometry.rail_width)
        self.video_surface.setFixedSize(geometry.stage_width, geometry.stage_height)
        self.timeline.setFixedWidth(geometry.stage_width)

    def _set_feed_enabled(self, enabled: bool) -> None:
        for widget in (
            self.video_surface,
            self.timeline,
            self.like_button,
            self.dislike_button,
            self.download_button,
        ):
            widget.setEnabled(enabled)
        self.feed_body.setVisible(enabled)
        self.empty_state.setVisible(not enabled)

    def _ensure_player(self):
        if MULTIMEDIA_AVAILABLE and self.player is None:
            self.player = QMediaPlayer(self)
            self.audio_output = QAudioOutput(self)
            self.audio_output.setVolume(0.85)
            self.player.setAudioOutput(self.audio_output)
            self.player.setVideoOutput(self.video_widget)
            self.player.positionChanged.connect(self._position_changed)
            self.player.durationChanged.connect(self._duration_changed)
            self.player.playbackStateChanged.connect(self._playback_state_changed)
            self.player.mediaStatusChanged.connect(self._media_status_changed)
            self.player.errorOccurred.connect(self._media_error)

    def activate(self) -> None:
        """Refresh and autoplay the current clip when the feed page is opened."""
        self._feed_active = True
        self._feed_autoplay = True
        self.refresh()
        if not self._async_feed and self.player and self.current_clip_id():
            self.player.play()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def deactivate(self) -> None:
        """Release decoder buffers and metadata when leaving the feed."""
        self._feed_active = False
        self._feed_generation += 1
        self._feed_autoplay = False
        self._restore_id = self.current_clip_id() or self._restore_id
        self._search_timer.stop()
        self.release_media()
        if self.player:
            self.player.setVideoOutput(None)
            self.player.setAudioOutput(None)
            self.player.deleteLater()
            self.audio_output.deleteLater()
            self.player = self.audio_output = None
        self.clips.clear()
        self.current_index = -1
        self._set_feed_enabled(False)

    def release_media(self) -> None:
        """Release file handles before storage cleanup (Windows)."""
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())
        self._loaded_clip_id = None

    def _feed_settings(self):
        return (self.channel_filter.currentData(), self.filter.currentData(),
                self.search.text().strip().casefold(), self.sort.currentData())

    @staticmethod
    def _load_feed(service, settings):
        selected, rating_filter, term, sort_key = settings
        all_clips = (service.list_clip_cards(feed=True, search=bool(term), limit=1000000)
                     if hasattr(service, "list_clip_cards") else service.list_clips(limit=1000000))
        channels = {}
        for clip in all_clips:
            pid = clip.get("streamer_profile_id") or ""
            channels.setdefault(pid, clip.get("profile_name") or ("Без профиля" if not pid else "Удалённый профиль"))
        if selected not in channels:
            selected = None
        clips = [c for c in all_clips if ClipsPage._matches_filter(c, selected, rating_filter, term)
                 and Path(c["file_path"]).is_file()]
        # Transcripts are only needed while matching a search, not in the live feed.
        clips = [{k: v for k, v in c.items() if k not in ("transcript", "publication_draft_json")} for c in clips]
        if sort_key == "potential":
            clips.sort(key=ClipsPage._potential, reverse=True)
        elif sort_key in ("score", "duration"):
            clips.sort(key=lambda c: float(c.get(sort_key) or 0), reverse=True)
        return channels, selected, clips

    def refresh(self) -> None:
        if not self._async_feed:
            self._apply_feed(self._load_feed(self.clip_service, self._feed_settings()))
            return
        if not self._feed_active:
            return
        self._feed_generation += 1
        self._start_feed_load()

    def _start_feed_load(self):
        if self._feed_loading or not self._feed_active:
            return
        self._feed_loading = True
        if not self.clips: self.counter_label.setText("Загружаю клипы…")
        generation, settings = self._feed_generation, self._feed_settings()
        service = self.clip_service
        def work():
            try:
                result, error = ClipsPage._load_feed(service, settings), None
            except Exception as exc:
                result, error = None, str(exc)
            try:
                self.feed_loaded.emit((generation, result, error))
            except RuntimeError:
                pass  # The window has been closed.
        threading.Thread(target=work, daemon=True, name="ReznyaBot-feed-load").start()

    def _receive_feed(self, payload):
        generation, result, error = payload
        self._feed_loading = False
        if not self._feed_active:
            return
        if generation != self._feed_generation:
            self._start_feed_load()
            return
        if error:
            self.counter_label.setText("Не удалось обновить клипы")
            self.counter_label.setToolTip(error)
            self.content_ready.emit()
            return
        try:
            self.counter_label.setToolTip("")
            self._apply_feed(result)
            if self._feed_autoplay and self.player and self.current_clip_id():
                self.player.play()
        finally:
            self._feed_autoplay = False
            self.content_ready.emit()

    def _apply_feed(self, result):
        previous_id = self.current_clip_id() or self._restore_id
        channels, selected, clips = result
        self.channel_filter.blockSignals(True)
        self.channel_filter.clear(); self.channel_filter.addItem("Все каналы",None)
        for pid,label in sorted(channels.items(),key=lambda x:x[1].casefold()):
            self.channel_filter.addItem(label,pid)
        self.channel_filter.setCurrentIndex(max(0,self.channel_filter.findData(selected)))
        self.channel_filter.blockSignals(False)
        self.clips = clips
        self.counter_label.setText(f"{len(self.clips)} клипов")
        if not self.clips:
            self.current_index = -1
            self._loaded_clip_id = None
            self._set_feed_enabled(False)
            self.clip_title.setText("Пока нет клипов")
            self.clip_meta.setText("Информация о ролике появится после обработки записи.")
            self.clip_score.setText("Оценка алгоритма: —")
            self.rating_label.setText("Оценка ещё не поставлена")
            if self.player:
                self.player.stop()
                self.player.setSource(QUrl())
            return

        self._set_feed_enabled(True)
        self._resize_feed()
        target_index = next(
            (index for index, clip in enumerate(self.clips) if clip["id"] == previous_id),
            0,
        )
        self._show_index(target_index, autoplay=False)
        self._restore_id=""

    def current_clip_id(self) -> str | None:
        if 0 <= self.current_index < len(self.clips):
            return str(self.clips[self.current_index]["id"])
        return None

    def _navigate(self, direction: int) -> None:
        if not self.clips:
            return
        self._show_index(self.current_index + (1 if direction > 0 else -1), autoplay=True)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_PageDown):
            self._navigate(1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_PageUp):
            self._navigate(-1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            self._toggle_play()
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_index(self, index: int, autoplay: bool = True) -> None:
        if not self.clips or index < 0 or index >= len(self.clips):
            return
        self.current_index = index
        clip = self.clips[self.current_index]
        clip_id = str(clip["id"])
        if self.config and self.config.get("last_feed_clip")!=clip_id: self.config.set("last_feed_clip",clip_id)
        self.publish_button.setText("Снять отметку публикации" if clip.get("published") else "Отметить опубликованным")

        source = str(clip.get("source") or "video").upper()
        start = float(clip["start_sec"])
        end = float(clip["end_sec"])
        duration = float(clip["duration"])
        self.info_eyebrow.setText(f"РЕЗНЯБОТ · {source}"+(f" · {clip['profile_name']}" if clip.get("profile_name") else ""))
        self.clip_title.setText(clip.get("title") or "Интересный момент")
        self.clip_meta.setText(
            f"{self._timecode(start)} – {self._timecode(end)}\n"
            f"Продолжительность · {duration:.0f} сек.\n"
            f"{Path(clip['file_path']).name}"
        )
        self.clip_score.setText(
            f"Оценка алгоритма · {float(clip.get('score') or 0):.0f}/100"
        )
        try: features=json.loads(clip.get("features_json") or "{}")
        except (ValueError,TypeError): features={}
        if "audience_potential" in features:
            self.clip_score.setText(self.clip_score.text()+f"\nПотенциал · {self._potential(clip):.0f}/100 (оценка, не прогноз)")
        if features.get("reason"):
            self.clip_score.setText(self.clip_score.text()+" · AI")
            self.clip_score.setToolTip(features["reason"])
        else:
            self.clip_score.setToolTip("Оценка по аудио, речи и доступным визуальным признакам")
        self.counter_label.setText(f"{self.current_index + 1:02d} / {len(self.clips):02d}")
        self._update_rating_label(clip_id)

        self._ensure_player()
        if self.player and clip_id != self._loaded_clip_id:
            self.player.stop()
            self.timeline.setRange(0, 0)
            self.timeline.setValue(0)
            self.player.setSource(QUrl.fromLocalFile(str(Path(clip["file_path"]).resolve())))
            self._loaded_clip_id = clip_id
        if self.player and autoplay:
            self.player.play()
        if autoplay: self.setFocus(Qt.FocusReason.OtherFocusReason)

    @staticmethod
    def _timecode(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, remainder = divmod(total, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

    def _toggle_play(self) -> None:
        if not self.player:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _playback_state_changed(self, state) -> None:
        # Keep a lightweight status hint without a permanent control bar.
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.navigation_hint.setText("Воспроизведение · листай колёсиком")
        else:
            self.navigation_hint.setText("Пауза · щёлкни по видео для продолжения")

    def _media_status_changed(self, status) -> None:
        if not self.player or status != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        if self.repeat.isChecked():
            self.player.setPosition(0); self.player.play(); return
        if self.current_index + 1 < len(self.clips):
            self._show_index(self.current_index + 1, autoplay=True)

    def _position_changed(self, position: int) -> None:
        if not self.timeline.isSliderDown():
            self.timeline.setValue(position)

    def _duration_changed(self, duration: int) -> None:
        self.timeline.setRange(0, max(0, duration))

    def _seek(self, position: int) -> None:
        if self.player:
            self.player.setPosition(position)

    def _media_error(self, _error, message: str) -> None:
        if message:
            self.rating_label.setText(f"Не удалось воспроизвести файл: {message}")

    def _dislike_reason(self):
        if not self.current_clip_id(): return
        reason,ok=QInputDialog.getItem(self,"Причина дизлайка","Что не так?",
            ["Скучный момент","Нет предыстории","Обрезана развязка","Неудачный игровой момент","Плохой монтаж / субтитры","Другое"],0,True)
        if ok: self._rate(-1,reason)

    def _rate(self, rating: int, reason: str = "") -> None:
        clip_id = self.current_clip_id()
        if not clip_id:
            return
        try:
            # Keep the feed interaction immediate. A dislike reason can be added
            # later from the Learning page without interrupting clip browsing.
            self.clip_service.save_feedback(clip_id, rating, reason)
        except Exception as exc:
            QMessageBox.warning(self, "Не удалось сохранить оценку", str(exc))
            return
        self._update_rating_label(clip_id)
        self.feedback_saved.emit()
        if self.filter.currentData()!="all": self.refresh()
        else: self.clips[self.current_index]["rating"]=rating

    def _update_rating_label(self, clip_id: str) -> None:
        feedback = self.clip_service.feedback_for_clip(clip_id)
        liked = bool(feedback and int(feedback["rating"]) > 0)
        disliked = bool(feedback and int(feedback["rating"]) < 0)
        self._set_action_active(self.like_button, liked)
        self._set_action_active(self.dislike_button, disliked)
        if not feedback:
            self.rating_label.setText("Оценка ещё не поставлена")
        elif liked:
            self.rating_label.setText("♥  Лайк сохранён · пример добавлен в обучающую выборку")
        else:
            reason = str(feedback.get("reason") or "")
            suffix = f" · {reason}" if reason else ""
            self.rating_label.setText(f"👎  Дизлайк сохранён{suffix}")

    @staticmethod
    def _set_action_active(button: QToolButton, active: bool) -> None:
        value = "true" if active else "false"
        if button.property("active") == value: return
        button.setProperty("active", value)
        button.style().unpolish(button)
        button.style().polish(button)

    @staticmethod
    def _potential(clip):
        try: return float(json.loads(clip.get("features_json") or "{}").get("audience_potential",0))
        except (ValueError,TypeError): return 0.

    def _matches(self,c):
        channel, f, term, _ = self._feed_settings()
        return self._matches_filter(c, channel, f, term)

    @staticmethod
    def _matches_filter(c, channel, f, term):
        if channel is not None and (c.get("streamer_profile_id") or "")!=channel: return False
        rating=int(c.get("rating") or 0)
        if f=="new" and rating!=0: return False
        if f=="liked" and rating!=1: return False
        if f=="disliked" and rating!=-1: return False
        if f=="ready" and (rating!=1 or c.get("published")): return False
        if f=="published" and not c.get("published"): return False
        return not term or term in " ".join(str(c.get(k) or "") for k in ("title","transcript","source_url","source")).casefold()

    def _undo_rating(self):
        cid=self.current_clip_id()
        if cid:
            self.clip_service.clear_feedback(cid)
            self.feedback_saved.emit()
            self.refresh()

    def _toggle_published(self):
        cid=self.current_clip_id()
        if cid:
            clip=self.clip_service.get_clip(cid)
            self.clip_service.set_published(cid,not bool(clip.get("published")))
            self.refresh()

    def _export_liked(self):
        folder=QFileDialog.getExistingDirectory(self,"Куда сохранить лайкнутые клипы")
        if not folder: return
        copied=skipped=failed=0
        for c in self.clip_service.list_clips(limit=1000000):
            if c.get("rating")!=1: continue
            channel=self.channel_filter.currentData()
            if channel is not None and (c.get("streamer_profile_id") or "")!=channel: continue
            src=Path(c["file_path"]); dst=Path(folder)/src.name
            if dst.exists(): skipped+=1; continue
            try: shutil.copy2(src,dst); copied+=1
            except OSError: failed+=1
        QMessageBox.information(self,"Экспорт",f"Скопировано: {copied} · Уже есть: {skipped} · Ошибок: {failed}")

    def _download_clip(self) -> None:
        clip_id = self.current_clip_id()
        if not clip_id:
            return
        clip = self.clip_service.get_clip(clip_id)
        if not clip:
            return
        source = Path(clip["file_path"])
        target, _ = QFileDialog.getSaveFileName(
            self, "Сохранить клип", source.name, "Видео MP4 (*.mp4)"
        )
        if not target:
            return
        try:
            shutil.copy2(source, target)
            self.rating_label.setText(f"Клип сохранён: {target}")
        except OSError as exc:
            QMessageBox.warning(self, "Ошибка сохранения", str(exc))
