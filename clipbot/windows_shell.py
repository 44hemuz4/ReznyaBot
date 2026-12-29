"""Windows shell identity and desktop shortcut setup."""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess

from .paths import LOG_DIR, PROJECT_ROOT

APP_USER_MODEL_ID = "ReznyaBot.Desktop"
logger = logging.getLogger(__name__)


def register_app_identity() -> None:
    """Set a stable taskbar identity before any Qt windows are constructed."""
    if os.name != "nt":
        return
    try:
        result = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            ctypes.c_wchar_p(APP_USER_MODEL_ID)
        )
        if result != 0:
            logger.warning("Не удалось установить идентификатор панели задач: %s", result)
    except (AttributeError, OSError):
        logger.exception("Не удалось установить идентификатор панели задач")


def install_shortcut() -> None:
    """Asynchronously create the branded shortcut, including after an update."""
    if os.name != "nt":
        return
    try:
        with (LOG_DIR / "shortcut.log").open("wb") as stream:
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                 "Bypass", "-File", str(PROJECT_ROOT / "scripts" / "create_shortcut.ps1")],
                cwd=PROJECT_ROOT, stdout=stream, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    except OSError:
        logger.exception("Не удалось создать ярлык рабочего стола")
