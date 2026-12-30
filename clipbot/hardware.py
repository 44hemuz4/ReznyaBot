from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import psutil


def _format_bytes(value: int) -> str:
    amount = float(value)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if amount < 1024 or unit == "ТБ":
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} ТБ"


def get_gpu_info() -> dict[str, str]:
    executable = shutil.which("nvidia-smi")
    if not executable and os.name == "nt":
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe",
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "nvidia-smi.exe",
        ]
        executable = next((str(path) for path in candidates if path.is_file()), None)
    if not executable:
        return {"available": "no", "name": "Не обнаружена через nvidia-smi", "memory": "—", "driver": "—"}
    try:
        result = subprocess.run(
            [
                executable,
                "--query-gpu=name,memory.total,memory.free,driver_version,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return {"available": "no", "name": "NVIDIA GPU не отвечает", "memory": "—", "driver": "—"}
        parts = [part.strip() for part in result.stdout.splitlines()[0].split(",")]
        if len(parts) < 4:
            raise ValueError("Unexpected nvidia-smi response")
        return {
            "available": "yes",
            "name": parts[0],
            "memory": f"{parts[2]} МБ свободно / {parts[1]} МБ всего",
            "driver": parts[3],
            "memory_total_mib": parts[1],
            "memory_free_mib": parts[2],
            "utilization": parts[4] if len(parts)>4 else "—",
        }
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"available": "no", "name": "Не удалось прочитать данные GPU", "memory": "—", "driver": "—"}


def get_hardware_snapshot(path: Path) -> dict[str, str]:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(path.anchor or path))
    cpu_name = platform.processor().strip() or platform.machine()
    try:
        cpu_frequency = psutil.cpu_freq()
        frequency = f" · {cpu_frequency.max / 1000:.2f} ГГц" if cpu_frequency and cpu_frequency.max else ""
    except (AttributeError, OSError):
        frequency = ""
    gpu = get_gpu_info()
    return {
        "os": f"{platform.system()} {platform.release()}",
        "python": sys.version.split()[0],
        "cpu": f"{cpu_name}{frequency}",
        "cpu_cores": f"{psutil.cpu_count(logical=False) or '—'} физических / {psutil.cpu_count(logical=True) or '—'} логических",
        "ram": f"{_format_bytes(memory.total)} всего · {_format_bytes(memory.available)} доступно",
        "ram_total": _format_bytes(memory.total),
        "ram_available": _format_bytes(memory.available),
        "disk_free": _format_bytes(disk.free),
        "disk_total": _format_bytes(disk.total),
        "disk_percent": f"{disk.percent}% занято",
        "gpu_name": gpu["name"],
        "gpu_memory": gpu["memory"],
        "gpu_driver": gpu["driver"],
        "gpu_available": gpu["available"],
    }
