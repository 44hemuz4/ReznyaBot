from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _unique_paths(paths: list[Path]) -> list[Path]:
    seen: set[str] = set()
    result: list[Path] = []
    for path in paths:
        try:
            resolved = path.expanduser().resolve(strict=False)
        except OSError:
            resolved = path
        key = os.path.normcase(str(resolved))
        if key not in seen:
            seen.add(key)
            result.append(resolved)
    return result


def _known_binary_paths(binary_name: str) -> list[Path]:
    executable = binary_name if binary_name.lower().endswith(".exe") else f"{binary_name}.exe"
    candidates: list[Path] = []

    explicit_key = "CLIPBOT_FFMPEG_PATH" if binary_name.lower().startswith("ffmpeg") else (
        "CLIPBOT_FFPROBE_PATH" if binary_name.lower().startswith("ffprobe") else "CLIPBOT_DENO_PATH"
    )
    explicit = os.environ.get(explicit_key, "").strip()
    if explicit:
        candidates.append(Path(explicit))

    located = shutil.which(executable) or shutil.which(binary_name)
    if located:
        candidates.append(Path(located))

    local_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    roots = [
        local_app / "Microsoft" / "WinGet" / "Links",
        program_files / "WinGet" / "Links",
        Path(r"C:\ffmpeg\bin"),
        Path(r"C:\Program Files\ffmpeg\bin"),
        Path(r"C:\ProgramData\chocolatey\bin"),
    ]
    for root in roots:
        candidates.append(root / executable)

    package_roots = [
        local_app / "Microsoft" / "WinGet" / "Packages",
        program_files / "WinGet" / "Packages",
    ]
    for packages_root in package_roots:
        if not packages_root.is_dir():
            continue
        try:
            package_dirs = [
                item for item in packages_root.iterdir()
                if item.is_dir() and item.name.lower().startswith(("gyan.ffmpeg", "denoland.deno"))
            ]
        except OSError:
            continue
        for package_dir in package_dirs:
            try:
                # WinGet's portable Gyan package keeps binaries under a versioned
                # folder ending in /bin. Restrict the search to matching packages.
                candidates.extend(package_dir.rglob(executable))
            except OSError:
                continue

    return [path for path in _unique_paths(candidates) if path.is_file()]


def find_runtime_binary(binary_name: str) -> str | None:
    candidates = _known_binary_paths(binary_name)
    return str(candidates[0]) if candidates else None


def find_ffmpeg_pair() -> tuple[str | None, str | None]:
    ffmpeg_candidates = _known_binary_paths("ffmpeg")
    ffprobe_candidates = _known_binary_paths("ffprobe")

    # Prefer a matching pair from the same directory to avoid mixing builds.
    ffprobe_by_dir = {os.path.normcase(str(path.parent)): path for path in ffprobe_candidates}
    for ffmpeg_path in ffmpeg_candidates:
        matching = ffprobe_by_dir.get(os.path.normcase(str(ffmpeg_path.parent)))
        if matching:
            return str(ffmpeg_path), str(matching)

    return (
        str(ffmpeg_candidates[0]) if ffmpeg_candidates else None,
        str(ffprobe_candidates[0]) if ffprobe_candidates else None,
    )


def _read_version(executable: str | None, argument: str = "-version") -> str:
    if not executable:
        return "Не найден"
    try:
        result = subprocess.run(
            [executable, argument],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        first_line = next((line.strip() for line in output.splitlines() if line.strip()), "")
        if result.returncode != 0:
            return f"Найден, но проверка завершилась с кодом {result.returncode}"
        match = re.search(r"(?:ffmpeg|ffprobe) version\s+([^\s]+)", first_line, re.IGNORECASE)
        version = match.group(1) if match else first_line[:100]
        return f"OK · {version}"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Ошибка запуска: {exc}"


def get_runtime_status() -> dict[str, Any]:
    ffmpeg, ffprobe = find_ffmpeg_pair()
    deno = find_runtime_binary("deno")
    return {
        "ffmpeg_path": ffmpeg or "",
        "ffprobe_path": ffprobe or "",
        "deno_path": deno or "",
        "ffmpeg_status": _read_version(ffmpeg),
        "ffprobe_status": _read_version(ffprobe),
        "deno_status": _read_version(deno, "--version"),
        "ffmpeg_ready": bool(ffmpeg),
        "ffprobe_ready": bool(ffprobe),
        "deno_ready": bool(deno),
    }
