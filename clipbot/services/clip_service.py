from __future__ import annotations

import json
from datetime import datetime
from uuid import uuid4

from ..database import Database


class ClipService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def add_clip(self, clip: dict) -> None:
        self.database.execute(
            """INSERT INTO clips (
                id, job_id, file_path, title, start_sec, end_sec, duration,
                score, transcript, features_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET file_path=excluded.file_path,title=excluded.title,
              start_sec=excluded.start_sec,end_sec=excluded.end_sec,duration=excluded.duration,
              score=excluded.score,transcript=excluded.transcript,features_json=excluded.features_json""",
            (
                clip["id"], clip["job_id"], clip["file_path"], clip["title"],
                float(clip["start_sec"]), float(clip["end_sec"]), float(clip["duration"]),
                float(clip.get("score", 0)), clip.get("transcript", ""),
                json.dumps(clip.get("features", {}), ensure_ascii=False),
                clip.get("created_at") or datetime.now().astimezone().isoformat(timespec="seconds"),
            ),
        )

    def list_clips(self, limit: int = 1000) -> list[dict]:
        return self.database.fetch_all(
            """SELECT clips.*, jobs.source, jobs.source_url, jobs.streamer_profile_id, jobs.game_profile,
               COALESCE(streamer_profiles.name,NULLIF(jobs.profile_name,''),'') AS profile_name,
               COALESCE(feedback.rating,0) AS rating
               FROM clips JOIN jobs ON jobs.id=clips.job_id
               LEFT JOIN feedback ON feedback.clip_id=clips.id
               LEFT JOIN streamer_profiles ON streamer_profiles.id=jobs.streamer_profile_id
               ORDER BY clips.created_at DESC LIMIT ?""",
            (limit,),
        )

    def list_clip_cards(self, *, feed=False, search=False, limit=1000):
        """Fetch compact UI indexes, not entire transcripts or saved drafts."""
        fields = "clips.id, clips.title, clips.published, jobs.streamer_profile_id, jobs.game_profile"
        if feed:
            fields += (", clips.file_path, clips.start_sec, clips.end_sec, clips.duration, clips.score,"
                       " clips.features_json, jobs.source, jobs.source_url, COALESCE(feedback.rating,0) AS rating")
            if search:
                fields += ", clips.transcript"
        return self.database.fetch_all(
            f"""SELECT {fields},
               COALESCE(streamer_profiles.name,NULLIF(jobs.profile_name,''),'') AS profile_name
               FROM clips JOIN jobs ON jobs.id=clips.job_id
               LEFT JOIN feedback ON feedback.clip_id=clips.id
               LEFT JOIN streamer_profiles ON streamer_profiles.id=jobs.streamer_profile_id
               ORDER BY clips.created_at DESC LIMIT ?""", (limit,))

    def get_clip(self, clip_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM clips WHERE id=?", (clip_id,))

    def save_publication_draft(self, clip_id, draft):
        self.database.execute("UPDATE clips SET publication_draft_json=? WHERE id=?",
                              (json.dumps(draft, ensure_ascii=False), clip_id))

    def save_feedback(self, clip_id: str, rating: int, reason: str = "") -> None:
        if rating not in (-1, 1):
            raise ValueError("Оценка должна быть лайком или дизлайком.")
        clip = self.get_clip(clip_id)
        if not clip:
            raise ValueError("Клип уже отсутствует в библиотеке.")
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        existing = self.database.fetch_one(
            "SELECT id FROM feedback WHERE clip_id=?", (clip_id,)
        )
        features_json = clip.get("features_json") or "{}"
        source = self.database.fetch_one("SELECT source_url FROM jobs WHERE id=?", (clip["job_id"],)) or {}
        group=source.get("source_url") or clip["job_id"]
        if existing:
            self.database.execute(
                """UPDATE feedback SET rating=?, reason=?, features_json=?, created_at=?, source_group=?
                   WHERE clip_id=?""",
                (rating, reason, features_json, now, group, clip_id),
            )
        else:
            self.database.execute(
                """INSERT INTO feedback (id, job_id, rating, reason, created_at, clip_id, features_json, source_group)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (uuid4().hex, clip["job_id"], rating, reason, now, clip_id, features_json, group),
            )

    def feedback_for_clip(self, clip_id: str) -> dict | None:
        return self.database.fetch_one(
            "SELECT rating, reason FROM feedback WHERE clip_id=?", (clip_id,)
        )

    def clear_feedback(self, clip_id):
        self.database.execute("DELETE FROM feedback WHERE clip_id=?", (clip_id,))

    def set_published(self, clip_id, published):
        self.database.execute("UPDATE clips SET published=? WHERE id=?", (int(bool(published)),clip_id))

    def statistics(self) -> dict[str, int]:
        row = self.database.fetch_one(
            """SELECT COUNT(*) AS total,
               SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS likes,
               SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS dislikes
               FROM feedback WHERE clip_id IS NOT NULL"""
        ) or {}
        return {key: int(row.get(key) or 0) for key in ("total", "likes", "dislikes")}
