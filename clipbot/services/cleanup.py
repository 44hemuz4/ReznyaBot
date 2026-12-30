"""Plan and execute explicit cleanup of ReznyaBot-owned videos and job caches."""
from __future__ import annotations

import logging
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from ..database import Database
from ..paths import OUTPUT_DIR, SOURCES_DIR, TEMP_DIR

logger = logging.getLogger(__name__)
JOB_ID = re.compile(r"[0-9a-f]{32}", re.I)
GENERATED_CLIP = re.compile(r"[0-9a-f]{8}_clip_\d{2,}(?:_[0-9a-f]{10})?(?:\.partial)?\.mp4", re.I)
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}


def absolute(value) -> Path:
    return Path(os.path.abspath(os.fspath(value)))


def is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def safe_path(path: Path) -> bool:
    return not any(is_reparse(item) for item in (path, *path.parents))


@dataclass
class CleanupPlan:
    keep_liked: bool
    files: dict[Path, int] = field(default_factory=dict)
    signatures: dict[Path, tuple[int, int, int]] = field(default_factory=dict)
    directories: set[Path] = field(default_factory=set)
    clip_targets: dict[str, Path] = field(default_factory=dict)
    source_targets: dict[str, Path] = field(default_factory=dict)
    liked_paths: set[Path] = field(default_factory=set)
    skipped: set[str] = field(default_factory=set)
    kept_clips: int = 0
    job_count: int = 0

    @property
    def total_bytes(self):
        return sum(self.files.values())


@dataclass
class CleanupResult:
    deleted_files: int = 0
    freed_bytes: int = 0
    deleted_clips: int = 0
    deleted_jobs: int = 0
    errors: list[str] = field(default_factory=list)


class CleanupService:
    def __init__(self, database: Database, output_dir: Path, temp_dir: Path,
                 *, sources_dir: Path = SOURCES_DIR, default_output_dir: Path = OUTPUT_DIR,
                 default_temp_dir: Path = TEMP_DIR):
        self.database = database
        self.output_dirs = {absolute(output_dir), absolute(default_output_dir)}
        self.temp_dirs = {absolute(temp_dir), absolute(default_temp_dir)}
        self.sources_dir = absolute(sources_dir)

    @staticmethod
    def _ensure_idle(connection):
        if connection.execute("SELECT 1 FROM jobs WHERE status IN ('running','paused') LIMIT 1").fetchone():
            raise RuntimeError("Сначала останови очередь и заверши или отмени приостановленные задачи: иначе очистка уничтожит сохранённый прогресс.")

    def _add_file(self, plan, path):
        if path in plan.liked_paths:
            return
        try:
            if not safe_path(path):
                plan.skipped.add(f"Ссылка или точка перенаправления: {path}")
                return
            try:
                info = path.lstat()
            except FileNotFoundError:
                return
            if not stat.S_ISREG(info.st_mode):
                plan.skipped.add(f"Необычный тип файла: {path}")
                return
            plan.files[path] = info.st_size
            plan.signatures[path] = (info.st_size, info.st_mtime_ns, info.st_ino)
        except OSError as exc:
            plan.skipped.add(f"{path}: {exc}")

    def _visit_task_folder(self, plan, folder):
        try:
            if not safe_path(folder):
                plan.skipped.add(f"Ссылка или точка перенаправления: {folder}")
                return
            if not folder.is_dir():
                return
            plan.directories.add(folder)
            for child in folder.iterdir():
                if is_reparse(child):
                    plan.skipped.add(f"Ссылка или точка перенаправления: {child}")
                elif child.is_dir():
                    self._visit_task_folder(plan, child)
                else:
                    self._add_file(plan, child)
        except OSError as exc:
            plan.skipped.add(f"{folder}: {exc}")

    def _scan_task_root(self, plan, root):
        try:
            if not safe_path(root):
                plan.skipped.add(f"Ссылка или точка перенаправления: {root}")
                return
            if not root.is_dir():
                return
            for folder in root.iterdir():
                if JOB_ID.fullmatch(folder.name):
                    self._visit_task_folder(plan, folder)
        except OSError as exc:
            plan.skipped.add(f"{root}: {exc}")

    def _plan(self, connection, keep_liked):
        self._ensure_idle(connection)
        plan = CleanupPlan(keep_liked)
        jobs = connection.execute("SELECT id, source_path FROM jobs").fetchall()
        plan.job_count = len(jobs)
        rows = connection.execute(
            """SELECT c.id, c.file_path, COALESCE(f.rating, 0) AS rating
               FROM clips c LEFT JOIN feedback f ON f.clip_id=c.id"""
        ).fetchall()

        for row in rows:
            if keep_liked and row["rating"] == 1:
                if row["file_path"]:
                    liked_path = absolute(row["file_path"])
                    plan.liked_paths.add(liked_path)
                    try:
                        plan.liked_paths.add(liked_path.resolve())
                    except (OSError, RuntimeError):
                        pass
                plan.kept_clips += 1
        for row in rows:
            if keep_liked and row["rating"] == 1:
                continue
            if not row["file_path"] or Path(row["file_path"]).suffix.lower() not in VIDEO_EXTENSIONS:
                plan.skipped.add(f"Некорректный путь клипа: {row['id']}")
                continue
            path = absolute(row["file_path"])
            plan.clip_targets[row["id"]] = path
            self._add_file(plan, path)

        # Only the app's deterministic clip filename, never arbitrary videos
        # in a user-selected export directory. DB-registered paths may be in
        # older export directories, so they are additionally handled above.
        for root in self.output_dirs:
            try:
                if not safe_path(root):
                    plan.skipped.add(f"Ссылка или точка перенаправления: {root}")
                    continue
                if root.is_dir():
                    for path in root.iterdir():
                        if GENERATED_CLIP.fullmatch(path.name):
                            self._add_file(plan, path)
            except OSError as exc:
                plan.skipped.add(f"{root}: {exc}")

        # The worker always uses app-owned UUID directories for saved VODs
        # and temporary downloads/audio. Also include orphaned UUID folders.
        self._scan_task_root(plan, self.sources_dir)
        for temp in self.temp_dirs:
            self._scan_task_root(plan, temp / "jobs")

        for row in jobs:
            value = row["source_path"]
            if not value:
                continue
            path = absolute(value)
            if (path.parent.name.lower() != row["id"].lower()
                    or not JOB_ID.fullmatch(row["id"])
                    or not path.name.lower().startswith("source.")
                    or path.parent.parent.name.lower() not in {"sources", "jobs"}):
                plan.skipped.add(f"Неподтверждённый путь исходника: {path}")
                continue
            plan.source_targets[row["id"]] = path
            self._add_file(plan, path)
        return plan

    def plan(self, keep_liked: bool) -> CleanupPlan:
        with self.database.connection() as connection:
            return self._plan(connection, keep_liked)

    @staticmethod
    def _gone(path):
        # A dangling symlink or an inaccessible path is not a successful deletion.
        try:
            if not safe_path(path):
                return False
            path.lstat()
            return False
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def execute(self, confirmed: CleanupPlan) -> CleanupResult:
        result = CleanupResult()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            plan = self._plan(connection, confirmed.keep_liked)
            if plan != confirmed:
                raise RuntimeError("Список файлов или оценок изменился. Открой очистку заново.")
            result.errors.extend(sorted(plan.skipped))
            for path, _size in plan.files.items():
                try:
                    if not safe_path(path):
                        raise OSError("путь стал ссылкой")
                    try:
                        info = path.lstat()
                    except FileNotFoundError:
                        continue
                    if not stat.S_ISREG(info.st_mode):
                        raise OSError("не обычный файл")
                    if (info.st_size, info.st_mtime_ns, info.st_ino) != plan.signatures[path]:
                        raise OSError("файл изменился после подтверждения")
                    path.unlink()
                    result.deleted_files += 1
                    result.freed_bytes += info.st_size
                except OSError as exc:
                    result.errors.append(f"{path}: {exc}")

            for folder in sorted(plan.directories, key=lambda p: len(p.parts), reverse=True):
                try:
                    if safe_path(folder):
                        folder.rmdir()
                except OSError:
                    # Non-empty/skipped directories must never be force-deleted.
                    pass

            for clip_id, path in plan.clip_targets.items():
                # Multiple records can refer to the same file. Removing the
                # non-liked record must not delete the liked file.
                if path in plan.liked_paths or self._gone(path):
                    result.deleted_clips += connection.execute(
                        "DELETE FROM clips WHERE id=?", (clip_id,)
                    ).rowcount
                else:
                    result.errors.append(f"Клип не удалён: {path}")
            for job_id, path in plan.source_targets.items():
                if self._gone(path):
                    connection.execute("UPDATE jobs SET source_path=NULL, keep_source=0 WHERE id=?", (job_id,))
                elif path not in plan.liked_paths:
                    result.errors.append(f"Исходник не удалён: {path}")

            if not plan.keep_liked:
                # Full cleanup removes pending jobs too, so no deleted stream
                # can silently be redownloaded. If cleanup is incomplete,
                # retain all job records for diagnosis; prevent automatic run.
                if result.errors:
                    connection.execute("UPDATE jobs SET status='cancelled', stage='Очистка' WHERE status='queued'")
                else:
                    # Feedback uses ON DELETE SET NULL, keeping ratings/features.
                    result.deleted_jobs = connection.execute(
                        "DELETE FROM jobs WHERE source_path IS NULL AND NOT EXISTS "
                        "(SELECT 1 FROM clips WHERE clips.job_id=jobs.id)"
                    ).rowcount

        result.errors = list(dict.fromkeys(result.errors))
        for message in result.errors:
            logger.warning("Cleanup: %s", message)
        logger.info("Cleanup keep_liked=%s files=%s bytes=%s clips=%s jobs=%s errors=%s",
                    confirmed.keep_liked, result.deleted_files, result.freed_bytes,
                    result.deleted_clips, result.deleted_jobs, len(result.errors))
        return result
