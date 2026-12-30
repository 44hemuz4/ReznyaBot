"""Persist channel presets and freeze only content settings into each job."""
from __future__ import annotations

import json
import sqlite3
from copy import deepcopy
from datetime import datetime
from uuid import uuid4

from ..config import DEFAULT_CONFIG
from ..processing.vertical_layout import MODES, validated_rect
from ..processing.highlights import GAME_PROFILES

PROCESS_KEYS = (
    "portrait_preset",
    "vertical_layout_mode", "content_rect", "avatar_rect", "avatar_height", "analysis_mode",
    "vision_model", "subtitles", "personal_ranking", "yamnet_enabled",
)
PROFILE_KINDS = ("custom", "vtuber", "webcam")
TASK_DEFAULTS = {
    "portrait_preset": "custom",
    "clip_count": 5, "clip_duration": 30, "aspect_ratio": "9:16",
    "quality": "source_1080", "whisper_model": "base", "moment_type": "all",
    "game_profile": "", "trim_pauses": False, "keep_source": False,
}
CHOICES = {
    "vertical_layout_mode": MODES,
    "portrait_preset": PROFILE_KINDS,
    "analysis_mode": ("fast", "smart", "deep"),
    "vision_model": ("qwen2.5vl:3b", "qwen2.5vl:7b"),
    "subtitles": ("pop", "turquoise", "minimal", "off"),
    "clip_duration": (30, 45, 60, 90, 180),
    "aspect_ratio": ("9:16", "16:9", "1:1"),
    "quality": ("source_1080", "720p", "1080p"),
    "whisper_model": ("base", "small", "medium", "large-v3-turbo", "large-v3"),
    "moment_type": ("all", "funny", "epic", "emotional", "other"),
    "game_profile": tuple(GAME_PROFILES),
}
BOOL_KEYS = ("personal_ranking", "yamnet_enabled", "trim_pauses", "keep_source")

def _object(raw):
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}

def defaults(config=None):
    """Inheritance is explicit: shared defaults are copied, not linked to profiles."""
    cfg = config if config is not None else DEFAULT_CONFIG
    values = {k: deepcopy(cfg.get(k, DEFAULT_CONFIG.get(k, "custom"))) for k in PROCESS_KEYS}
    values.update(TASK_DEFAULTS)
    values["whisper_model"] = cfg.get("whisper_model_default", "base")
    return normalize(values, strict=False)

def normalize(values, strict=True):
    values = _object(values)
    result = {k:deepcopy(DEFAULT_CONFIG.get(k, "custom")) for k in PROCESS_KEYS}
    result.update(TASK_DEFAULTS)
    for k, allowed in CHOICES.items():
        if k not in values: continue
        if values[k] in allowed: result[k] = values[k]
        elif strict: raise ValueError(f"Недопустимое значение настройки: {k}")
    for k in BOOL_KEYS:
        if k not in values: continue
        if isinstance(values[k], bool): result[k] = values[k]
        elif strict: raise ValueError(f"Некорректный переключатель: {k}")
    try:
        result["content_rect"] = list(validated_rect(values.get("content_rect",result["content_rect"])))
    except (ValueError,TypeError):
        if strict: raise ValueError("Область основного видео должна находиться внутри кадра.")
    try:
        result["avatar_rect"] = list(validated_rect(values.get("avatar_rect",result["avatar_rect"])))
    except (ValueError,TypeError):
        if strict: raise ValueError("Область камеры должна находиться внутри кадра.")
    for key, lo, hi in (("avatar_height",15,45),("clip_count",1,30)):
        try:
            v=int(values.get(key,result[key]))
            if not lo<=v<=hi: raise ValueError
            result[key]=v
        except (ValueError,TypeError):
            if strict: raise ValueError(f"Недопустимое значение настройки: {key}")
    return result

def profile_settings(profile, config=None):
    values=defaults(config)
    values.update(_object((profile or {}).get("settings_json")))
    return normalize(values,strict=False)

def template(kind, config=None):
    values=defaults(config)
    if kind in ("vtuber","webcam"):
        values.update(portrait_preset=kind, vertical_layout_mode="panel", content_rect=[0,0,100,100], avatar_height=37 if kind=="vtuber" else 30)
    elif kind=="gaming":
        values.update(vertical_layout_mode="panel",avatar_rect=[0,62,33,38],avatar_height=37)
    elif kind=="irl":
        values.update(vertical_layout_mode="panel",avatar_rect=[72,0,28,30],avatar_height=30,game_profile="",moment_type="all")
    return normalize(values)

def job_snapshot(profile, config=None):
    values=profile_settings(profile,config)
    return {k: deepcopy(values[k]) for k in PROCESS_KEYS}

def apply_job_snapshot(runtime_config, job):
    """Do not allow a stored snapshot to override global paths, cookies or hardware."""
    result=deepcopy(dict(runtime_config))
    snapshot=_object(job.get("profile_settings_json"))
    if snapshot:
        normalized=normalize(snapshot,strict=False)
        result.update({k:deepcopy(normalized[k]) for k in PROCESS_KEYS if k in snapshot})
    return result

class ChannelProfileService:
    def __init__(self, database):
        self.database=database

    def list(self):
        return self.database.fetch_all("SELECT * FROM streamer_profiles ORDER BY name COLLATE NOCASE")

    def get(self, profile_id):
        return self.database.fetch_one("SELECT * FROM streamer_profiles WHERE id=?",(profile_id,))

    @staticmethod
    def _name(name):
        name=str(name).strip()
        if not name or len(name)>80: raise ValueError("Название профиля: от 1 до 80 символов.")
        return name

    def create(self,name,notes,settings):
        profile_id=uuid4().hex
        name=self._name(name)
        try:
            self.database.execute("INSERT INTO streamer_profiles(id,name,notes,created_at,settings_json) VALUES(?,?,?,?,?)",
                (profile_id,name,str(notes).strip()[:10000],datetime.now().astimezone().isoformat(timespec="seconds"),json.dumps(normalize(settings),ensure_ascii=False)))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Профиль с таким названием уже существует.") from exc
        return profile_id

    def update(self,profile_id,name,notes,settings):
        try:
            changed=self.database.execute("UPDATE streamer_profiles SET name=?,notes=?,settings_json=? WHERE id=?",
                (self._name(name),str(notes).strip()[:10000],json.dumps(normalize(settings),ensure_ascii=False),profile_id))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Профиль с таким названием уже существует.") from exc
        if not changed: raise ValueError("Профиль не найден.")

    def reference(self, profile_id, kind):
        row=self.get(profile_id)
        if not row or profile_settings(row).get("portrait_preset")!=kind: return {}
        ref=_object(row.get("avatar_reference_json"))
        return ref if ref.get("kind")==kind else {}

    def remember_reference(self, profile_id, kind, reference):
        row=self.get(profile_id)
        if not row or profile_settings(row).get("portrait_preset")!=kind: return False
        # Compare-and-swap prevents overriding a concurrent reset or edit.
        old=row.get("avatar_reference_json","{}")
        if _object(old).get("kind")==kind: return False
        return bool(self.database.execute("UPDATE streamer_profiles SET avatar_reference_json=? WHERE id=? AND settings_json=? AND avatar_reference_json=?",
            (json.dumps(reference,ensure_ascii=False),profile_id,row["settings_json"],old)))

    def reset_reference(self,profile_id):
        self.database.execute("UPDATE streamer_profiles SET avatar_reference_json='{}' WHERE id=?",(profile_id,))

    def delete(self,profile_id):
        # A queued job keeps its frozen profile; legacy jobs get names/notes
        # migrated before deletion. Clips and preference history are never removed.
        return self.database.execute("DELETE FROM streamer_profiles WHERE id=?",(profile_id,))>0
