from __future__ import annotations

import argparse
import logging
import sys
import traceback

from PySide6.QtCore import QLibraryInfo, QTranslator, QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME
from .config import ConfigStore
from .database import Database
from .logging_setup import configure_logging
from .paths import ensure_directories, PROJECT_ROOT
from .ui.main_window import MainWindow
from .ui.branding import ICON_PATH
from .windows_shell import register_app_identity, install_shortcut
from .ui.styles import stylesheet_for_theme


logger = logging.getLogger(__name__)


def _exception_hook(exc_type, exc_value, exc_traceback) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logger.critical("Необработанная ошибка", exc_info=(exc_type, exc_value, exc_traceback))


def _install_russian_qt(app: QApplication) -> None:
    """Translate built-in Qt buttons and dialogs where the language pack exists."""
    translator = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load("qtbase_ru", path) or translator.load("qt_ru", path):
        app.installTranslator(translator)
        app._russian_qt_translator = translator


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--diagnostics", action="store_true", help="Открыть страницу диагностики")
    args = parser.parse_args()

    ensure_directories()
    configure_logging()
    sys.excepthook = _exception_hook

    # Protect the queue and runtime from two simultaneous copies.
    instance = QLockFile(str(PROJECT_ROOT / "data" / "reznyabot.lock"))
    instance.setStaleLockTime(0)
    if not instance.tryLock(0):
        app = QApplication(sys.argv[:1])
        QMessageBox.information(None, APP_NAME, "РезняБот уже запущен. Закрой предыдущее окно.")
        return 0
    try:
        database = Database()
        recovered = database.recover_interrupted_jobs()
        if recovered:
            logger.warning("Recovered %s interrupted job(s) into the queue", recovered)
        config = ConfigStore()
        from .services.retired_components import retire_preview_components, RetirementResult
        retired = RetirementResult()
        try:
            protected = [r["file_path"] for r in database.fetch_all("SELECT file_path FROM clips")]
            protected += [r["source_path"] for r in database.fetch_all("SELECT source_path FROM jobs WHERE source_path IS NOT NULL")]
            protected += [r["source_url"] for r in database.fetch_all("SELECT source_url FROM jobs WHERE source='local'")]
            retired = retire_preview_components(PROJECT_ROOT, config, protected)
        except Exception:
            logger.exception("Автоочистка отложена; запуск продолжается.")
            retired.skipped.append("Автоочистка отложена.")
        register_app_identity()
        app = QApplication(sys.argv[:1])
        _install_russian_qt(app)
        app.setApplicationName(APP_NAME)
        app.setApplicationDisplayName(APP_NAME)
        app.setWindowIcon(QIcon(str(ICON_PATH)))
        app.setOrganizationName("ReznyaBot")
        app.setStyle("Fusion")
        app.setStyleSheet(stylesheet_for_theme(str(config.get("theme", "dark"))))
        if not config.get("hardware_profile_version"):
            from .hardware_profile import detect_profile, apply_profile
            profile = detect_profile()
            apply_profile(config, profile)
            QMessageBox.information(None, "Подбор моделей", profile["hardware_summary"] +
                "\n\nWhisper: " + profile["whisper_model_default"] + " (авто CUDA / CPU)" +
                "\nМодели скачиваются только при использовании. Профиль можно обновить в настройках.")
        if not config.get("analysis_profile_version"):
            from .hardware_profile import detect_profile
            profile=detect_profile()
            config.data.update(analysis_mode=profile["analysis_mode"],vision_model=profile["vision_model"],analysis_profile_version=1)
            config.save()
        window = MainWindow(database, config, diagnostics_mode=args.diagnostics)
        window.show()
        if retired.removed:
            message = f"Очистка обновления: освобождено {retired.freed_bytes / 1024**3:.2f} ГБ."
            if retired.skipped:
                message += " Некоторые защищённые или занятые файлы оставлены (подробности в журнале)."
            window.statusBar().showMessage(message, 20000)
        install_shortcut()
        logger.info("РезняБот запущен")
        return app.exec()
    except Exception as exc:
        logger.exception("Ошибка запуска приложения")
        try:
            app = QApplication.instance() or QApplication(sys.argv[:1])
            QMessageBox.critical(None, "Ошибка запуска РезняБота", f"Не удалось запустить приложение:\n\n{exc}")
        except Exception:
            print(f"Не удалось запустить РезняБота: {exc}", file=sys.stderr)
        return 1
