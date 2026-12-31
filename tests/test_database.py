import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from clipbot.database import Database
from clipbot.services.clip_service import ClipService
from clipbot.services.job_service import JobService


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp_dir.name) / "test.sqlite3")
        self.jobs = JobService(self.db)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_job_persists_and_can_be_cancelled(self):
        job_id = self.jobs.create_job(
            "https://youtu.be/test", 4, 45, "9:16", "source_1080"
        )
        records = self.jobs.list_jobs()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], job_id)
        self.assertEqual(records[0]["source"], "youtube")
        self.assertEqual(records[0]["status"], "queued")
        self.assertEqual(records[0]["whisper_model"], "base")
        self.assertTrue(self.jobs.cancel_job(job_id))
        self.assertEqual(self.jobs.list_jobs()[0]["status"], "cancelled")
        self.assertTrue(self.jobs.delete_job(job_id))
        self.assertEqual(self.jobs.list_jobs(), [])

    def test_rejects_unsupported_source(self):
        with self.assertRaises(ValueError):
            self.jobs.create_job("https://example.com", 3, 30, "9:16", "720p")

    def test_clip_feedback_is_persisted_with_features(self):
        job_id = self.jobs.create_job("https://youtu.be/test", 2, 30, "9:16", "720p")
        clips = ClipService(self.db)
        clips.add_clip({
            "id": "clip-1", "job_id": job_id, "file_path": "clip.mp4", "title": "Test clip",
            "start_sec": 10, "end_sec": 40, "duration": 30, "score": 87,
            "transcript": "hello", "features": {"score_audio": 0.8, "cue_hits": 2},
        })
        clips.save_feedback("clip-1", 1, "")
        clips.save_feedback("clip-1", -1, "Не хватает контекста")
        feedback = clips.feedback_for_clip("clip-1")
        self.assertEqual(feedback["rating"], -1)
        self.assertEqual(feedback["reason"], "Не хватает контекста")
        self.assertEqual(clips.statistics(), {"total": 1, "likes": 0, "dislikes": 1})
        row = self.db.fetch_one("SELECT features_json FROM feedback WHERE clip_id='clip-1'")
        self.assertEqual(json.loads(row["features_json"])["cue_hits"], 2)

    def test_compact_clip_cards_preserve_search_and_omit_saved_drafts(self):
        jid = self.jobs.create_job("https://youtu.be/test", 2, 30, "9:16", "720p")
        service = ClipService(self.db)
        service.add_clip(dict(id="c", job_id=jid, file_path="clip.mp4", title="Clip",
            start_sec=0, end_sec=20, duration=20, transcript="searchable speech"))
        service.save_publication_draft("c", {"description": "saved draft"})
        service.save_feedback("c", 1)
        card = service.list_clip_cards(feed=True)[0]
        self.assertEqual(card["rating"], 1)
        self.assertNotIn("transcript", card)
        self.assertNotIn("publication_draft_json", card)
        self.assertEqual(service.list_clip_cards(feed=True, search=True)[0]["transcript"], "searchable speech")
        self.assertNotIn("features_json", service.list_clip_cards()[0])
        self.assertIn("saved draft", service.get_clip("c")["publication_draft_json"])

    def test_recover_interrupted_jobs(self):
        job_id = self.jobs.create_job("https://youtu.be/test", 2, 30, "9:16", "720p")
        self.db.execute("UPDATE jobs SET status='running', progress=55 WHERE id=?", (job_id,))
        self.assertEqual(self.db.recover_interrupted_jobs(), 1)
        job = self.jobs.get_job(job_id)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["progress"], 0)

    def test_migrates_existing_v01_database_without_dropping_jobs(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        connection = sqlite3.connect(legacy_path)
        connection.executescript("""
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY, source_url TEXT NOT NULL, source TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued', clip_count INTEGER NOT NULL,
                clip_duration INTEGER NOT NULL, aspect_ratio TEXT NOT NULL,
                quality TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                error TEXT
            );
            CREATE TABLE streamer_profiles (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
            );
            CREATE TABLE feedback (
                id TEXT PRIMARY KEY, job_id TEXT, rating INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
            );
            INSERT INTO jobs (id, source_url, source, status, clip_count, clip_duration,
                aspect_ratio, quality, created_at, updated_at)
            VALUES ('legacy-job', 'https://youtu.be/legacy', 'youtube', 'queued',
                2, 30, '9:16', '720p', '2026-01-01', '2026-01-01');
        """)
        connection.commit()
        connection.close()

        migrated = Database(legacy_path)
        job = migrated.fetch_one("SELECT * FROM jobs WHERE id='legacy-job'")
        self.assertIsNotNone(job)
        self.assertEqual(job["whisper_model"], "base")
        self.assertIn("progress", job)
        self.assertEqual(migrated.integrity_check(), "ok")

    def test_failed_job_can_be_requeued(self):
        job_id = self.jobs.create_job("https://youtu.be/retry", 2, 30, "9:16", "720p")
        self.jobs.fail_job(job_id, "temporary error")
        self.assertTrue(self.jobs.requeue_job(job_id))
        job = self.jobs.get_job(job_id)
        self.assertEqual(job["status"], "queued")
        self.assertIsNone(job["error"])
        self.assertFalse(self.jobs.requeue_job(job_id))

    def test_deleting_failed_job_removes_generated_clips_and_feedback(self):
        job_id = self.jobs.create_job("https://youtu.be/delete", 1, 30, "9:16", "720p")
        clip_file = Path(self.temp_dir.name) / "clip.mp4"
        clip_file.write_bytes(b"video")
        clips = ClipService(self.db)
        clips.add_clip({
            "id": "clip-delete", "job_id": job_id, "file_path": str(clip_file),
            "title": "Delete test", "start_sec": 0, "end_sec": 30, "duration": 30,
            "score": 80, "features": {"score_audio": 0.5},
        })
        clips.save_feedback("clip-delete", -1, "test")
        self.jobs.fail_job(job_id, "failed")
        self.assertTrue(self.jobs.delete_job(job_id))
        self.assertFalse(clip_file.exists())
        self.assertEqual(clips.statistics(), {"total": 0, "likes": 0, "dislikes": 0})

    def test_integrity(self):
        self.assertEqual(self.db.integrity_check(), "ok")


if __name__ == "__main__":
    unittest.main()
