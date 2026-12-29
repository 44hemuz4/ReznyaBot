from __future__ import annotations

from pathlib import Path


VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


class LibraryService:
    def list_videos(self, folder: Path) -> list[Path]:
        folder.mkdir(parents=True, exist_ok=True)
        return sorted(
            (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS and not path.name.endswith(".partial.mp4")),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
