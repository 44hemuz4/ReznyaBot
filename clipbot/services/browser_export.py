"""Prepare a manual upload in the user's normal browser; never access sessions."""
from pathlib import Path
import webbrowser

UPLOAD_URLS = {
    "youtube": "https://www.youtube.com/upload",
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
}


def existing_file(value, *, label="Клип") -> Path:
    if not value:
        raise ValueError(f"{label} не выбран.")
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"{label}: файл не найден. Проверь папку с результатами.")
    return path


def tiktok_caption(title: str, description: str) -> str:
    return "\n\n".join(part.strip() for part in (title, description) if part.strip())


def open_upload_page(platform: str) -> bool:
    """Use the OS default browser, without inspecting cookies or credentials."""
    if platform not in UPLOAD_URLS:
        raise ValueError("Неизвестная площадка.")
    try:
        return webbrowser.open_new_tab(UPLOAD_URLS[platform])
    except (webbrowser.Error, OSError):
        return False
