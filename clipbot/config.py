from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from .paths import CONFIG_FILE, OUTPUT_DIR, TEMP_DIR


DEFAULT_CONFIG: dict[str, Any] = {
    "output_dir": str(OUTPUT_DIR),
    "temp_dir": str(TEMP_DIR),
    "disk_warning_gb": 100,
    "disk_reserve_gb": 60,
    "max_temp_gb": 40,
    "max_parallel_jobs": 1,
    "layout_v028": True,
    "theme": "dark",  # dark | light
    "desktop_notifications": True,
    "close_to_tray": False,
    "game_pause": False,
    "game_processes": "dota2.exe, cs2.exe, minecraft.windows.exe",
    "feed_repeat": False,
    "yamnet_enabled": True,
    "cookies_file": "",
    "whisper_model_default": "base",
    # Number of HLS/DASH fragments yt-dlp downloads in parallel.
    "download_concurrent_fragments": 4,
    "vertical_layout_mode": "panel",
    "content_rect": [0, 0, 100, 100],
    "avatar_rect": [0, 62, 33, 38],
    "avatar_height": 37,
    "analysis_mode": "smart",  # fast | smart | deep
    "vision_model": "qwen2.5vl:3b",
    "subtitles": "pop",
    "personal_ranking": True,
    "encoding_backend": "auto",
}


class ConfigStore:
    """Небольшое хранилище конфигурации с безопасными значениями по умолчанию."""

    def __init__(self, path: Path = CONFIG_FILE) -> None:
        self.path = path
        self.data = deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data.update(raw)
                if not raw.get("layout_v028") and raw.get("vertical_layout_mode", "center") == "center":
                    self.data.update(vertical_layout_mode="panel", avatar_rect=[0, 62, 33, 38], avatar_height=37)
                self.data["layout_v028"] = True
                self.data["close_to_tray"] = False
                if self.data.get("theme") not in {"dark", "light"}:
                    self.data["theme"] = "dark"
        except (OSError, json.JSONDecodeError):
            # Не перезаписываем повреждённый файл молча: сохраняем безопасные defaults,
            # а диагностика и логирование сообщат об ошибке.
            self.data = deepcopy(DEFAULT_CONFIG)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".json.tmp")
        temp_path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temp_path.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()

    def path_value(self, key: str) -> Path:
        return Path(str(self.get(key)))
