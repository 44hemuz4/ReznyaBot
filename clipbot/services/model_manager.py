"""Manage only explicitly owned local model cache trees."""
from pathlib import Path
import shutil
GROUPS={"whisper":"Whisper · речь","yamnet":"YAMNet · смех и крики","ollama":"Qwen · Ollama","preview_translation":"Переводчик превью","preview_runtime":"ComfyUI · встроенный генератор и модели"}
def _owned(root,key):
    if key not in GROUPS: raise ValueError("Неизвестный кеш")
    root=Path(root).resolve()
    p=root/key
    if p.is_symlink() or p.resolve()!=p: raise ValueError("Кеш перенаправлен, удаление запрещено")
    return p
def model_groups(root):
    for key,label in GROUPS.items():
        size=0
        try:
            p=_owned(root,key)
            for item in p.rglob("*"):
                if not item.is_symlink() and item.is_file(): size+=item.stat().st_size
        except (OSError,ValueError): pass
        yield key,label,size
def remove_model_group(root,key):
    p=_owned(root,key)
    if p.exists(): shutil.rmtree(p)
