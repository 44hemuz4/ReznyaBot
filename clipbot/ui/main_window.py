from __future__ import annotations

import logging
from time import monotonic
import psutil
import threading

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget, QMenu,
)

from .. import APP_NAME, __version__
from ..config import ConfigStore
from ..database import Database
from ..processing.clip_worker import ClipProcessingWorker
from ..services.clip_service import ClipService
from ..services.cleanup import CleanupService
from ..services.job_service import JobService
from ..services.library_service import LibraryService
from .pages.clips import ClipsPage
from .pages.publishing import PublishingPage
from .pages.dashboard import DashboardPage
from .pages.diagnostics import DiagnosticsPage
from .pages.learning import LearningPage
from .pages.library import LibraryPage
from .pages.new_task import NewTaskPage
from .pages.queue import QueuePage
from .pages.settings import SettingsPage
from .pages.streamers import StreamersPage
from .styles import stylesheet_for_theme
from .branding import LOGO_PATH, ICON_PATH
from .log_dock import LogDock
from .notifications import JobNotifier


logger = logging.getLogger(__name__)

NAV_ITEMS = [
    ("Обзор", "⌂", "dashboard"),
    ("Новая задача", "＋", "new_task"),
    ("Очередь", "≡", "queue"),
    ("Лента клипов", "▶", "clips"),
    ("Публикация", "↑", "publishing"),
    ("Библиотека", "▣", "library"),
    ("Профили каналов", "◎", "streamers"),
    ("Обучение", "✦", "learning"),
    ("Настройки", "⚙", "settings"),
    ("Диагностика", "⌁", "diagnostics"),
]
PAGE_TITLES = {key: title for title, _icon, key in NAV_ITEMS}


class MainWindow(QMainWindow):
    def __init__(
        self,
        database: Database,
        config: ConfigStore,
        diagnostics_mode: bool = False,
    ) -> None:
        super().__init__()
        self.database = database
        self.config = config
        self.job_service = JobService(database,config)
        self.clip_service = ClipService(database)
        self.library_service = LibraryService()
        self.nav_buttons: dict[str, QPushButton] = {}
        self.page_indices: dict[str, int] = {}
        self.worker: ClipProcessingWorker | None = None
        self.run_queue_requested = False
        self.last_worker_message = ""
        self._exit_requested=False
        self._game_wait=False
        self._started_at=monotonic()
        self._active_progress=0
        self._progress_anchor=None
        self._active_stage="Нет активной обработки"
        self._game_paused_job=None
        self._gpu_metrics="GPU —"
        self._gpu_poll=None

        self.setWindowTitle(f"{APP_NAME} · {__version__}")
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.resize(1380, 900)
        self.setMinimumSize(1080, 720)

        central = QWidget(self)
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(224)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(15, 20, 15, 17)
        side_layout.setSpacing(7)

        brand_row = QHBoxLayout()
        brand_mark = QLabel()
        brand_mark.setObjectName("BrandMark")
        brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_mark.setFixedSize(52, 52)
        brand_mark.setPixmap(QPixmap(str(LOGO_PATH)).scaled(
            52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
        ))
        brand_text = QVBoxLayout()
        brand_title = QLabel("РезняБот")
        brand_title.setObjectName("AppTitle")
        brand_subtitle = QLabel("на тиктоки")
        brand_subtitle.setObjectName("Subtitle")
        brand_text.addWidget(brand_title)
        brand_text.addWidget(brand_subtitle)
        brand_row.addWidget(brand_mark)
        brand_row.addSpacing(9)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        side_layout.addLayout(brand_row)
        side_layout.addSpacing(18)

        group_label = QLabel("РАБОЧЕЕ ПРОСТРАНСТВО")
        group_label.setObjectName("BrandGroup")
        side_layout.addWidget(group_label)

        for title, glyph, key in NAV_ITEMS:
            button = QPushButton(f"{glyph}   {title}")
            button.setObjectName("NavButton")
            button.setProperty("active", "false")
            button.setMinimumHeight(42)
            button.clicked.connect(lambda checked=False, page_key=key: self.show_page(page_key))
            self.nav_buttons[key] = button
            side_layout.addWidget(button)
        side_layout.addStretch(1)

        side_note = QFrame()
        side_note.setObjectName("PanelSoft")
        note_layout = QVBoxLayout(side_note)
        note_layout.setContentsMargins(11, 10, 11, 10)
        note_title = QLabel("Работает локально")
        note_title.setObjectName("SideNoteTitle")
        note_desc = QLabel("Загрузка источников требует интернет. Анализ и монтаж выполняются на этом ПК.")
        note_desc.setObjectName("Subtitle")
        note_desc.setWordWrap(True)
        note_layout.addWidget(note_title)
        note_layout.addWidget(note_desc)
        side_layout.addWidget(side_note)
        side_credit = QLabel("навайбкодил 4hemuz4")
        side_credit.setObjectName("BrandCredit")
        side_credit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side_layout.addSpacing(8)
        side_layout.addWidget(side_credit)
        shell.addWidget(sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(62)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(25, 0, 25, 0)
        self.header_title = QLabel("Обзор")
        self.header_title.setObjectName("HeaderTitle")
        header_layout.addWidget(self.header_title)
        header_layout.addStretch(1)
        self.theme_button = QPushButton()
        self.theme_button.setObjectName("ThemeToggle")
        self.theme_button.setMinimumHeight(36)
        self.theme_button.clicked.connect(self._toggle_theme)
        header_layout.addWidget(self.theme_button)
        local_badge = QLabel("●  Локальный режим")
        local_badge.setObjectName("LocalBadge")
        header_layout.addSpacing(12)
        header_layout.addWidget(local_badge)
        right_layout.addWidget(header)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(database, config)
        self.new_task = NewTaskPage(self.job_service, config)
        self.queue = QueuePage(self.job_service)
        self.clips = ClipsPage(self.clip_service,config)
        self.publishing = PublishingPage(self.clip_service, lambda: self.run_queue_requested or bool(self.worker and self.worker.isRunning()), config=config)
        self.library = LibraryPage(config, self.library_service)
        self.streamers = StreamersPage(database,config)
        self.learning = LearningPage(database)
        self.settings = SettingsPage(config)
        self.diagnostics = DiagnosticsPage(database, config)

        pages = {
            "dashboard": self.dashboard,
            "new_task": self.new_task,
            "queue": self.queue,
            "clips": self.clips,
            "library": self.library,
            "publishing": self.publishing,
            "streamers": self.streamers,
            "learning": self.learning,
            "settings": self.settings,
            "diagnostics": self.diagnostics,
        }
        for key, page in pages.items():
            self.page_indices[key] = self.stack.addWidget(page)
        right_layout.addWidget(self.stack, 1)
        shell.addWidget(right, 1)

        self.log_dock = LogDock(self)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.log_dock)
        self.log_dock.hide()
        self.log_button = QPushButton("Журнал")
        self.log_button.setCheckable(True)
        self.log_button.setToolTip("Открыть журнал работы и ошибок")
        self.log_button.toggled.connect(self.log_dock.setVisible)
        self.log_dock.visibilityChanged.connect(self.log_button.setChecked)
        header_layout.insertWidget(2, self.log_button)
        self.resizeDocks([self.log_dock], [220], Qt.Orientation.Vertical)

        self.statusBar().showMessage("Готово · локальная база данных подключена")
        self.dashboard.new_task_requested.connect(lambda: self.show_page("new_task"))
        self.new_task.profiles_requested.connect(lambda: self.show_page("streamers"))
        self.streamers.profile_selected.connect(lambda _id: self.show_page("new_task"))
        self.new_task.job_created.connect(self._on_job_created)
        self.queue.changed.connect(self._refresh_summary_pages)
        self.queue.start_queue_requested.connect(self._start_queue)
        self.queue.stop_processing_requested.connect(self._stop_current_job)
        self.queue.pause_processing_requested.connect(self._pause_current_job)
        self.settings.settings_saved.connect(self._refresh_summary_pages)
        self.settings.theme_changed.connect(self._apply_theme)
        self.notifier = JobNotifier(self, config)
        menu=QMenu(self)
        menu.addAction("Открыть",self.notifier._restore)
        menu.addAction("Пауза",self._pause_current_job)
        menu.addAction("Продолжить очередь",self._start_queue)
        menu.addSeparator()
        menu.addAction("Выйти",self._exit_application)
        self.notifier.tray.setContextMenu(menu)
        self._monitor_timer=QTimer(self)
        self._monitor_timer.setInterval(5000)
        self._monitor_timer.timeout.connect(self._monitor_work)
        self._monitor_timer.start()
        self.settings.busy_check=lambda: bool(self.worker and self.worker.isRunning()) or self.publishing.preview_running()
        self.settings.notifications_changed.connect(self.notifier.sync_enabled)
        self.settings.notification_test_requested.connect(self._test_notification)

        self.clips.feedback_saved.connect(self.learning.refresh)
        self.library.cleanup_requested.connect(self._cleanup_library)

        self._sync_theme_button()
        self.show_page("diagnostics" if diagnostics_mode else "dashboard")
        self.dashboard.refresh()
        self.queue.refresh()
        from .update_ui import UpdateController
        self.updates = UpdateController(self, header_layout)

    def _current_theme(self) -> str:
        return str(self.config.get("theme", "dark"))

    def _sync_theme_button(self) -> None:
        if self._current_theme() == "dark":
            self.theme_button.setText("☀  Светлая тема")
            self.theme_button.setToolTip("Переключить приложение на светлую тему")
        else:
            self.theme_button.setText("◐  Тёмная тема")
            self.theme_button.setToolTip("Переключить приложение на тёмную тему")

    def _apply_theme(self, theme: str) -> None:
        selected = theme if theme in {"dark", "light"} else "dark"
        self.config.set("theme", selected)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet_for_theme(selected))
        self._sync_theme_button()

    def _toggle_theme(self) -> None:
        selected = "light" if self._current_theme() == "dark" else "dark"
        self.config.set("theme", selected)
        index = self.settings.theme_combo.findData(selected)
        if index >= 0:
            self.settings.theme_combo.setCurrentIndex(index)
        self._apply_theme(selected)

    def show_page(self, key: str) -> None:
        if key not in self.page_indices:
            return
        if self.stack.currentWidget() is self.clips and key != "clips":
            self.clips.deactivate()
        self.stack.setCurrentIndex(self.page_indices[key])
        self.header_title.setText(PAGE_TITLES[key])
        for nav_key, button in self.nav_buttons.items():
            button.setProperty("active", "true" if nav_key == key else "false")
            button.style().unpolish(button)
            button.style().polish(button)
        page = self.stack.currentWidget()
        if key == "clips":
            self.clips.activate()
        else:
            refresh = getattr(page, "refresh", None)
            if callable(refresh):
                refresh()

    def _on_job_created(self, job_id: str) -> None:
        self.queue.refresh()
        self.dashboard.refresh()
        self.show_page("queue")
        self.statusBar().showMessage(f"Задание добавлено в очередь · {job_id[:8]}", 6000)

    def _game_running(self):
        if not self.config.get("game_pause",False): return False
        names={n.strip().casefold() for n in self.config.get("game_processes","").split(",") if n.strip()}
        try:
            return any(str(p.info.get("name") or "").casefold() in names for p in psutil.process_iter(["name"]))
        except (psutil.Error,OSError): return False

    def _monitor_work(self):
        active=bool(self.worker and self.worker.isRunning())
        game=self._game_running()
        if game and active and not self.worker.cancel_event.is_set():
            self._game_wait=True
            self._game_paused_job=self.worker.job_id
            self._pause_current_job(automatic=True)
        if self._game_wait and not game and not active and not self.publishing.preview_running():
            self._game_wait=False
            paused=self._game_paused_job; self._game_paused_job=None
            if paused: self.job_service.resume_paused(paused)
            else: self.job_service.resume_paused()
            self.run_queue_requested=True; self._start_next_job()
        if active:
            if self._gpu_poll is None or not self._gpu_poll.is_alive():
                def poll_gpu():
                    from ..hardware import get_gpu_info
                    g=get_gpu_info()
                    self._gpu_metrics=f"GPU {g.get('utilization','—')}% · VRAM {g.get('memory','—')}" if g.get("available")=="yes" else "GPU —"
                self._gpu_poll=threading.Thread(target=poll_gpu,daemon=True); self._gpu_poll.start()
            elapsed=int(monotonic()-self._started_at)
            ram=psutil.virtual_memory()
            msg=f"Прошло {elapsed//60:02}:{elapsed%60:02} · CPU {psutil.cpu_percent():.0f}% · RAM {(ram.total-ram.available)/1024**3:.1f} ГБ · {self._gpu_metrics}"
            if self._progress_anchor:
                t,p=self._progress_anchor
                dt=monotonic()-t; dp=self._active_progress-p
                if dt>=60 and dp>=4 and self._active_progress<100:
                    remaining=(100-self._active_progress)*dt/dp
                    msg+=f" · до конца грубо ~{max(1,round(remaining/60))} мин"
                else: msg+=" · до конца: расчёт…"
            self.queue.active_progress(self._active_progress,self._active_stage,msg)
            self.notifier.tray.setToolTip(f"РезняБот · {self._active_progress}% · {self._active_stage}"[:120])
        else:
            self.notifier.tray.setToolTip("РезняБот · ожидание игры" if self._game_wait else "РезняБот")

    def _pause_current_job(self, automatic=False):
        if not automatic: self._game_wait=False; self._game_paused_job=None
        if not self.worker or not self.worker.isRunning(): return
        self.run_queue_requested=False
        self.worker.pause()
        self.queue.pause_button.setEnabled(False)
        self.statusBar().showMessage("Игровой режим: сохраняю прогресс…" if automatic else "Пауза: сохраняю прогресс…")

    def _exit_application(self):
        self._exit_requested=True
        self.close()
        self._exit_requested=False

    def _start_queue(self) -> None:
        if self._game_running():
            self._game_wait=True; self.statusBar().showMessage("Игровой режим: очередь продолжится после выхода из игры.")
            return
        if self.publishing.preview_running():
            self.statusBar().showMessage("Сначала дождись завершения генерации превью или останови её", 6000)
            return
        if self.worker and self.worker.isRunning():
            self.statusBar().showMessage("Обработка уже запущена", 4000)
            return
        self.job_service.resume_paused()
        self.run_queue_requested = True
        self._start_next_job()

    def _start_next_job(self) -> None:
        if not self.run_queue_requested or (self.worker and self.worker.isRunning()):
            return
        if self._game_running():
            self.run_queue_requested=False; self._game_wait=True; self.queue.set_processing(False)
            return
        job = self.job_service.next_queued_job()
        if not job:
            self.run_queue_requested = False
            self.queue.set_processing(False)
            self.queue.refresh()
            self.statusBar().showMessage("Очередь обработана · новых заданий нет", 6000)
            return

        logger.info("Starting job %s", job["id"])
        self.queue.set_processing(True)
        self._started_at=monotonic()
        self._active_progress=0; self._progress_anchor=None
        self.worker = ClipProcessingWorker(job["id"], self.config)
        self.worker.progress_changed.connect(self._on_job_progress)
        self.worker.clip_created.connect(lambda _clip: self._refresh_clip_pages())
        self.worker.completed.connect(self._on_job_completed)
        self.worker.failed.connect(self._on_job_failed)
        self.worker.cancelled.connect(self._on_job_cancelled)
        self.worker.finished.connect(self._on_worker_finished)
        self.queue.refresh()
        self.worker.start()
        self.statusBar().showMessage(f"Обработка задания {job['id'][:8]} · {job['source'].upper()}")

    def _on_job_progress(self, _job_id: str, progress: int, stage: str) -> None:
        now=monotonic()
        if self._progress_anchor is None or progress<self._active_progress or (progress-self._active_progress>=20 and now-self._progress_anchor[0]<10):
            self._progress_anchor=(now,progress)
        self._active_progress=progress; self._active_stage=stage
        self.queue.active_progress(progress,stage)
        self.statusBar().showMessage(f"{stage} · {progress}%")
        self.queue.refresh()

    def _test_notification(self) -> None:
        if self.notifier.test_message():
            self.statusBar().showMessage("Запрос уведомления отправлен Windows", 6000)
        else:
            self.statusBar().showMessage("Системные уведомления недоступны или отключены", 8000)

    def _on_job_completed(self, job_id: str, count: int) -> None:
        self.last_worker_message = f"Готово: создано клипов — {count}. Задание {job_id[:8]}."
        logger.info(self.last_worker_message)
        self.notifier.completed(job_id, count)

    def _on_job_failed(self, job_id: str, error: str) -> None:
        self.last_worker_message = f"Ошибка задания {job_id[:8]}: {error}"
        logger.error(self.last_worker_message)
        self.notifier.failed(job_id)

    def _on_job_cancelled(self, job_id: str) -> None:
        self.last_worker_message = f"Задание {job_id[:8]} на паузе." if self.worker and self.worker.pause_requested else f"Обработка задания {job_id[:8]} отменена."
        self.run_queue_requested = False

    def _on_worker_finished(self) -> None:
        worker = self.sender()
        if worker is not None:
            worker.deleteLater()
        self.worker = None
        self.queue.active_progress(self._active_progress,self.last_worker_message or "Нет активной обработки")
        self.queue.refresh()
        self.dashboard.refresh()
        self.clips.refresh()
        self.library.refresh()
        self.learning.refresh()
        if self.stack.currentWidget() is self.publishing:
            self.publishing.refresh()
        if self.last_worker_message:
            self.statusBar().showMessage(self.last_worker_message, 12000)
        if self.run_queue_requested:
            QTimer.singleShot(250, self._start_next_job)
        else:
            self.queue.set_processing(False)

    def _stop_current_job(self) -> None:
        if not self.worker or not self.worker.isRunning():
            self.statusBar().showMessage("Сейчас нет активной обработки", 4000)
            return
        answer = QMessageBox.question(
            self,
            "Остановить обработку?",
            "Текущее задание будет отмечено как отменённое. Уже созданные клипы останутся в ленте.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.run_queue_requested = False
            self.worker.cancel()
            self.statusBar().showMessage("Останавливаю задание после безопасной точки…")

    def _cleanup_busy(self) -> bool:
        return bool(self.run_queue_requested or (self.worker and self.worker.isRunning())
                    or self.publishing.preview_running()
                    or (self.publishing.task and self.publishing.task.isRunning()))

    def _cleanup_library(self, keep_liked: bool) -> None:
        if self._cleanup_busy():
            QMessageBox.information(self, "Очистка недоступна", "Сначала дождись завершения очереди и генератора превью или останови их.")
            return
        service = CleanupService(self.database, self.config.path_value("output_dir"), self.config.path_value("temp_dir"))
        try:
            plan = service.plan(keep_liked)
        except Exception as exc:
            logger.exception("Cleanup planning failed")
            QMessageBox.warning(self, "Очистка", str(exc))
            return
        message = QMessageBox(self)
        message.setIcon(QMessageBox.Icon.Warning)
        message.setWindowTitle("Оставить только лайкнутые?" if keep_liked else "Очистить всё?")
        message.setText(
            "Удалить исходники стримов, временные файлы и клипы без лайка?" if keep_liked else
            "Удалить все клипы, все исходники стримов и задания, включая очередь?"
        )
        summary = (f"Файлов: {len(plan.files)} · около {plan.total_bytes / (1024**3):.2f} ГБ.\n"
                   f"Записей клипов: {len(plan.clip_targets)}. Сохранится лайкнутых: {plan.kept_clips}.\n"
                   "Файлы удаляются без корзины. Оценки обучения, модели, обложки и настройки не удаляются.")
        if plan.skipped:
            summary += f"\nПропущенные или защищённые пути: {len(plan.skipped)}."
        message.setInformativeText(summary)
        details = [str(path) for path in sorted(plan.files)]
        details += sorted(plan.skipped)
        if details:
            message.setDetailedText("\n".join(details[:200]) + ("\n… полный список в хранилище" if len(details)>200 else ""))
        message.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        message.setDefaultButton(QMessageBox.StandardButton.No)
        if message.exec() != QMessageBox.StandardButton.Yes:
            return
        if self._cleanup_busy():
            QMessageBox.warning(self, "Очистка", "Обработка запущена. Останови её и повтори.")
            return
        self.clips.release_media()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = service.execute(plan)
        except Exception as exc:
            logger.exception("Cleanup failed")
            QMessageBox.warning(self, "Ошибка очистки", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
            self._refresh_summary_pages()
            self.publishing.refresh()
        summary = (f"Удалено файлов: {result.deleted_files}.\n"
                   f"Удалено записей клипов: {result.deleted_clips}.\n"
                   f"Освобождено: {result.freed_bytes/(1024**3):.2f} ГБ.")
        if not keep_liked:
            summary += f"\nУдалено заданий: {result.deleted_jobs}."
        if result.errors:
            warning = QMessageBox(self)
            warning.setIcon(QMessageBox.Icon.Warning)
            warning.setWindowTitle("Очистка выполнена частично")
            warning.setText(summary + f"\nНе удалось обработать путей: {len(result.errors)}. Подробности в logs/clipbot.log.")
            warning.setDetailedText("\n".join(result.errors[:100]))
            warning.exec()
        else:
            QMessageBox.information(self, "Очистка завершена", summary)

    def _refresh_clip_pages(self) -> None:
        self.clips.refresh()
        self.dashboard.refresh()

    def _refresh_summary_pages(self) -> None:
        self.dashboard.refresh()
        self.queue.refresh()
        self.clips.refresh()
        self.learning.refresh()
        self.library.refresh()

    def closeEvent(self, event) -> None:
        if not self._exit_requested and self.config.get("close_to_tray",True) and self.notifier.tray.isSystemTrayAvailable():
            self.notifier.tray.show()
            self.clips.deactivate()
            self.hide()
            event.ignore()
            return
        if self.updates.task and self.updates.task.isRunning():
            QMessageBox.information(self, "Обновления", "Дождись завершения проверки или загрузки.")
            event.ignore()
            return
        if self.publishing.preview_running():
            if QMessageBox.question(self, "Генератор работает", "Остановить генерацию превью? Скачанные компоненты будут сохранены.") == QMessageBox.StandardButton.Yes:
                self.publishing.cancel_preview()
                self.statusBar().showMessage("Останавливаю генератор. Закрой окно после завершения.", 6000)
            event.ignore()
            return
        if self.publishing.task and self.publishing.task.isRunning():
            QMessageBox.information(self, "Публикация", "Дождись завершения операции публикации перед закрытием.")
            event.ignore()
            return
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Обработка ещё выполняется",
                "Поставить текущее задание на паузу и закрыть РезняБот? Продолжишь в очереди после запуска.",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.run_queue_requested = False
            self.worker.pause()
            self.statusBar().showMessage("Ожидаю безопасного завершения фоновой задачи…")
            if not self.worker.wait(60_000):
                QMessageBox.warning(
                    self,
                    "Обработка ещё не остановилась",
                    "РезняБот пока продолжает работу, чтобы не оборвать файл или базу данных. Дождись завершения текущего этапа и закрой окно ещё раз.",
                )
                event.ignore()
                return
        self.notifier.tray.hide()
        event.accept()

