"""Desktop notifications using the operating system's notification area."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSystemTrayIcon

from .branding import ICON_PATH

logger = logging.getLogger(__name__)


class JobNotifier(QObject):
    def __init__(self, window, config):
        super().__init__(window)
        self.window = window
        self.config = config
        self.last_page = None
        self.icon = QIcon(str(ICON_PATH))
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip("РезняБот")
        self.tray.messageClicked.connect(self._open_message)
        self.tray.activated.connect(self._activate)
        self.sync_enabled()

    def sync_enabled(self):
        if (self.config.get("desktop_notifications", True) or self.config.get("close_to_tray",False)) and self.tray.isSystemTrayAvailable():
            self.tray.show()
        else:
            self.tray.hide()

    def _send(self, title: str, message: str, page=None) -> bool:
        if not self.config.get("desktop_notifications", True):
            return False
        if not self.tray.isSystemTrayAvailable() or not self.tray.supportsMessages():
            logger.warning("Системные уведомления недоступны на этом ПК")
            return False
        if not self.tray.isVisible():
            self.tray.show()
        self.last_page = page
        self.tray.showMessage(title, message, self.icon, 10000)
        return True

    def completed(self, job_id: str, count: int) -> bool:
        if count == 0:
            return self._send("РезняБот · Задание завершено",
                              f"Задание {job_id[:8]}: подходящих моментов не найдено.", "queue")
        return self._send("РезняБот · Нарезка готова!",
                          f"Готовых клипов: {count}. Задание {job_id[:8]}. Можно смотреть!",
                          "clips")

    def failed(self, job_id: str) -> bool:
        # Keep raw errors/URLs and private paths in the in-app journal.
        return self._send("РезняБот · Ошибка обработки",
                          f"Задание {job_id[:8]} не завершено. Подробности в очереди и журнале.",
                          "queue")

    def test_message(self) -> bool:
        return self._send("РезняБот · Проверка уведомлений",
                          "Так будет выглядеть уведомление о готовой нарезке.")

    def _restore(self):
        self.window.setWindowState(self.window.windowState() & ~Qt.WindowState.WindowMinimized)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _open_message(self):
        self._restore()
        if self.last_page:
            self.window.show_page(self.last_page)

    def _activate(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self._restore()
