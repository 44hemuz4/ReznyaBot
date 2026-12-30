from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from ..database import Database
from ..validators import identify_source


class JobService:
    def __init__(self, database: Database, config=None) -> None:
        self.database = database
        self.config = config

    def create_job(
        self,
        source_url: str,
        clip_count: int,
        clip_duration: int,
        aspect_ratio: str,
        quality: str,
        whisper_model: str = "base",
        keep_source: bool = False,
        moment_type: str = "all",
        streamer_profile_id: str = "",
        hint_times: str = "",
        editor_prompt: str = "",
        game_profile: str = "",
        trim_pauses: bool = False,
    ) -> str:
        from pathlib import Path
        candidate=Path(source_url)
        try: local=candidate.is_absolute() and candidate.is_file()
        except OSError: local=False
        source = "local" if local else identify_source(source_url)
        if source is None:
            raise ValueError("Поддерживаются ссылки на YouTube / Twitch и локальные видеофайлы.")
        if not 1 <= int(clip_count) <= 30:
            raise ValueError("Количество клипов должно быть от 1 до 30.")
        if int(clip_duration) < 10:
            raise ValueError("Длительность клипа должна быть не менее 10 секунд.")
        if whisper_model not in {"base", "small", "medium", "large-v3-turbo", "large-v3"}:
            raise ValueError("Неизвестная модель распознавания речи.")
        from ..processing.smart_candidates import parse_hint_times
        import json
        if moment_type not in {"all","funny","epic","emotional","other"}: raise ValueError("Неизвестный тип момента")
        hints=parse_hint_times(hint_times)
        from ..processing.highlights import GAME_PROFILES, requested_count
        editor_prompt = editor_prompt.strip()
        clip_count=requested_count(editor_prompt,clip_count)
        if len(editor_prompt)>1200: raise ValueError("Промпт: максимум 1200 символов.")
        if game_profile not in GAME_PROFILES: raise ValueError("Неизвестный игровой профиль.")
        from .channel_profiles import ChannelProfileService, job_snapshot
        profile=ChannelProfileService(self.database).get(streamer_profile_id) if streamer_profile_id else None
        if streamer_profile_id and profile is None:
            raise ValueError("Профиль канала больше не существует. Выбери другой.")
        snapshot=job_snapshot(profile,self.config) if profile is not None or self.config is not None else {}
        profile_name=profile["name"] if profile else ""
        profile_notes=profile["notes"] if profile else ""
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        job_id = uuid4().hex
        self.database.execute(
            """INSERT INTO jobs (
                id, source_url, source, status, clip_count, clip_duration,
                aspect_ratio, quality, created_at, updated_at, whisper_model, keep_source, moment_type, streamer_profile_id, hint_times, editor_prompt, game_profile, trim_pauses, profile_settings_json, profile_name, profile_notes
            ) VALUES (?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id, source_url.strip(), source, int(clip_count), int(clip_duration),
                aspect_ratio, quality, now, now, whisper_model, int(keep_source), moment_type, streamer_profile_id, json.dumps(hints), editor_prompt, game_profile, int(trim_pauses), json.dumps(snapshot,ensure_ascii=False), profile_name, profile_notes,
            ),
        )
        return job_id

    def get_job(self, job_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM jobs WHERE id=?", (job_id,))

    def list_jobs(self, limit: int = 200) -> list[dict]:
        return self.database.fetch_all(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        )

    def next_queued_job(self) -> dict | None:
        return self.database.fetch_one(
            "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at ASC LIMIT 1"
        )

    def mark_running(self, job_id: str) -> None:
        self.update_progress(job_id, 1, "Подготовка", "running")

    def update_progress(
        self, job_id: str, progress: int, stage: str, status: str | None = None
    ) -> None:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        if status:
            self.database.execute(
                "UPDATE jobs SET progress=?, stage=?, status=?, updated_at=? WHERE id=?",
                (max(0, min(100, int(progress))), stage, status, now, job_id),
            )
        else:
            self.database.execute(
                "UPDATE jobs SET progress=?, stage=?, updated_at=? WHERE id=?",
                (max(0, min(100, int(progress))), stage, now, job_id),
            )

    def complete_job(self, job_id: str, source_path: str | None = None) -> None:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        self.database.execute(
            """UPDATE jobs SET status='completed', progress=100, stage='Готово',
               source_path=?, error=NULL, updated_at=? WHERE id=?""",
            (source_path, now, job_id),
        )

    def fail_job(self, job_id: str, error: str) -> None:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        self.database.execute(
            """UPDATE jobs SET status='failed', stage='Ошибка', error=?, updated_at=?
               WHERE id=?""",
            (error[:4000], now, job_id),
        )

    def cancel_job(self, job_id: str) -> bool:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        changed = self.database.execute(
            """UPDATE jobs SET status='cancelled', stage='Отменено', updated_at=?
               WHERE id=? AND status IN ('queued','paused')""",
            (now, job_id),
        )
        return changed > 0

    def requeue_job(self, job_id: str) -> bool:
        """Retry a failed/cancelled job; its temp folder is retained for yt-dlp resume."""
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        changed = self.database.execute(
            """UPDATE jobs SET status='queued', progress=0, stage='Повторно поставлено в очередь',
               error=NULL, updated_at=? WHERE id=? AND status IN ('cancelled', 'failed', 'paused')""",
            (now, job_id),
        )
        return changed > 0

    def delete_job(self, job_id: str) -> bool:
        """Delete only failed/cancelled jobs and their generated clip files/feedback."""
        from pathlib import Path

        clip_paths: list[dict] = []
        with self.database.connection() as connection:
            job = connection.execute(
                "SELECT status FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
            if not job or job["status"] not in {"cancelled", "failed", "paused"}:
                return False
            clip_paths = [
                dict(row) for row in connection.execute(
                    "SELECT file_path FROM clips WHERE job_id=?", (job_id,)
                ).fetchall()
            ]
            connection.execute("DELETE FROM feedback WHERE job_id=?", (job_id,))
            cursor = connection.execute(
                "DELETE FROM jobs WHERE id=? AND status IN ('cancelled', 'failed', 'paused')",
                (job_id,),
            )
            changed = cursor.rowcount

        if changed:
            for row in clip_paths:
                try:
                    Path(row["file_path"]).unlink(missing_ok=True)
                except OSError:
                    # DB cleanup succeeds; a file that cannot be removed remains visible in the output folder.
                    pass
        return changed > 0

    def resume_paused(self, job_id=None):
        sql="UPDATE jobs SET status='queued', stage='Продолжение с сохранённого этапа' WHERE status='paused'"
        return self.database.execute(sql+" AND id=?", (job_id,)) if job_id else self.database.execute(sql)

    def counts(self) -> dict[str, int]:
        rows = self.database.fetch_all(
            "SELECT status, COUNT(*) AS amount FROM jobs GROUP BY status"
        )
        return {row["status"]: int(row["amount"]) for row in rows}
