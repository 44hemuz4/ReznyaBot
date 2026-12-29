from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"
MODELS_DIR = PROJECT_ROOT / "models"
CONFIG_FILE = PROJECT_ROOT / "config.json"
DATABASE_FILE = DATA_DIR / "clipbot.sqlite3"
OUTPUT_DIR = DATA_DIR / "output"
TEMP_DIR = DATA_DIR / "temp"
SOURCES_DIR = DATA_DIR / "sources"


def ensure_directories() -> None:
    for path in (DATA_DIR, LOG_DIR, MODELS_DIR, OUTPUT_DIR, TEMP_DIR, SOURCES_DIR):
        path.mkdir(parents=True, exist_ok=True)
