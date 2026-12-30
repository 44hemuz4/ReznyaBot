"""One-way migration for the retired, app-owned preview generator.

Run after first launch of the new version, not inside the updater's rollback
transaction. An older updater only overlays files; this migration also removes
obsolete modules. Never enumerate arbitrary user folders or external installs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
import shutil
import stat

from .cleanup import absolute, safe_path, is_reparse

log = logging.getLogger(__name__)

RETIRED_CACHES = ("preview_runtime", "preview_translation")
RETIRED_FILES = (
    "clipbot/services/preview_runtime.py",
    "clipbot/services/preview_prompt.py",
    "clipbot/ui/preview_caption.py",
    "tests/test_preview_runtime.py",
    "tests/test_preview_prompt.py",
)
RETIRED_SETTINGS = ("preview_supported", "preview_quality", "preview_model",
                    "preview_disk_ready", "preview_backend", "preview_custom_root")


@dataclass
class RetirementResult:
    freed_bytes: int = 0
    removed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _paths_overlap(a, b):
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def _tree_size(path):
    """Refuse entire trees containing links, reparse points or special files."""
    if not safe_path(path) or not path.is_dir():
        raise ValueError("небезопасный путь или не папка")
    size = 0
    pending = [path]
    while pending:
        for item in pending.pop().iterdir():
            if is_reparse(item):
                raise ValueError(f"ссылка или точка перенаправления: {item}")
            info = item.lstat()
            if stat.S_ISDIR(info.st_mode):
                pending.append(item)
            elif stat.S_ISREG(info.st_mode):
                size += info.st_size
            else:
                raise ValueError(f"необычный тип файла: {item}")
    return size


def _running_inside(path):
    import psutil
    for process in psutil.process_iter(["exe"]):
        try:
            exe = process.info.get("exe")
            if exe and absolute(exe).is_relative_to(path):
                return True
        except (psutil.Error, OSError, ValueError):
            continue
    return False


def retire_preview_components(root, config, protected_paths=()):
    """Remove only app-owned former generator caches and known obsolete code.

    Repeated launches retry locked/skipped items without touching any other
    model, source recordings, generated covers or a configured custom runtime.
    """
    root = absolute(root)
    result = RetirementResult()
    if not safe_path(root):
        result.skipped.append("Папка приложения перенаправлена; автоочистка отключена.")
        return result

    protected = []
    for value in (*protected_paths, config.get("preview_custom_root", ""),
                  config.get("output_dir", ""), config.get("temp_dir", ""),
                  config.get("cookies_file", "")):
        if value:
            try:
                p = absolute(value)
                protected.extend((p, p.resolve()))
            except (OSError, RuntimeError, TypeError, ValueError):
                result.skipped.append("Не удалось проверить один из защищённых путей.")
                return result

    for name in RETIRED_CACHES:
        folder = root / "models" / name
        try:
            if not folder.exists() and not is_reparse(folder):
                continue
            if not safe_path(folder):
                raise ValueError("папка перенаправлена")
            if any(_paths_overlap(folder, p) for p in protected):
                raise ValueError("пересекается с пользовательской папкой или файлом")
            if _running_inside(folder):
                raise ValueError("в папке ещё работает процесс; повтор при следующем запуске")
            size = _tree_size(folder)
            # If someone manually used the bundled ComfyUI, keep its possible
            # hand-created inputs, outputs, workflows and custom nodes. Remove
            # the runtime and model payload around these folders regardless.
            preserve = []
            if name == "preview_runtime":
                comfy = folder / "ComfyUI_windows_portable" / "ComfyUI"
                for sub in ("input", "output", "user", "custom_nodes"):
                    p = comfy / sub
                    if p.is_dir() and any(p.iterdir()):
                        preserve.append(p)
            if preserve:
                def prune(path):
                    if path in preserve:
                        return
                    if path.is_dir() and any(p.is_relative_to(path) for p in preserve):
                        for child in list(path.iterdir()):
                            prune(child)
                        return
                    amount = _tree_size(path) if path.is_dir() else path.stat().st_size
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                    result.freed_bytes += amount
                    result.removed.append(str(path.relative_to(root)))
                prune(folder)
                result.skipped.append(f"{name}: сохранены возможные пользовательские файлы в input/output/user/custom_nodes.")
            else:
                shutil.rmtree(folder)
                result.freed_bytes += size
                result.removed.append(str(folder.relative_to(root)))
        except (OSError, ValueError, RuntimeError) as exc:
            result.skipped.append(f"{name}: {exc}")

    for rel in RETIRED_FILES:
        path = root / rel
        try:
            if not path.exists() and not is_reparse(path):
                continue
            if not safe_path(path) or not path.is_file():
                raise ValueError("небезопасный путь")
            if any(_paths_overlap(path, p) for p in protected):
                raise ValueError("пересекается с пользовательской папкой или файлом")
            size = path.stat().st_size
            path.unlink()
            result.freed_bytes += size
            result.removed.append(rel)
        except (OSError, ValueError) as exc:
            result.skipped.append(f"{rel}: {exc}")

    # Retain the old custom path if a cache was protected by it, so subsequent
    # startups cannot accidentally delete the protected location.
    if not result.skipped:
        changed = False
        for key in RETIRED_SETTINGS:
            if key in config.data:
                del config.data[key]
                changed = True
        if changed:
            try:
                config.save()
            except OSError as exc:
                result.skipped.append(f"Настройки: {exc}")
    if result.removed:
        log.info("Удалены устаревшие компоненты: %s; освобождено %.2f ГиБ",
                 ", ".join(result.removed), result.freed_bytes / 1024**3)
    for reason in result.skipped:
        log.warning("Автоочистка: %s", reason)
    return result
