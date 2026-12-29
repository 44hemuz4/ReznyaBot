import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipbot.database import Database
from clipbot.services.cleanup import CleanupService
from clipbot.services.clip_service import ClipService
from clipbot.services.job_service import JobService


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "test.sqlite3")
        self.jobs = JobService(self.db)
        self.clips = ClipService(self.db)
        self.output = self.root / "output"
        self.cache = self.root / "temp"
        self.sources = self.root / "sources"
        self.service = CleanupService(self.db, self.output, self.cache, sources_dir=self.sources,
                                      default_output_dir=self.output, default_temp_dir=self.cache)
        self.job = self.jobs.create_job("https://youtu.be/test", 4, 30, "9:16", "720p")
        self.source = self.write(self.sources / self.job / "source.mp4")
        self.jobs.complete_job(self.job, str(self.source))
        self.temp_file = self.write(self.cache / "jobs" / self.job / "audio.wav")
        self.partial = self.write(self.cache / "jobs" / self.job / "source.mp4.part")
        self.other_media = self.write(self.output / "my_personal_video.mp4")
        self.cover = self.write(self.output / "preview_abc.png")
        self.other_cache = self.write(self.cache / "keep_me.txt")
        self.model = self.write(self.root / "models" / "weights.bin")
        self.liked = self.add_clip("liked", 1, 1)
        self.disliked = self.add_clip("disliked", 2, -1)
        self.unrated = self.add_clip("unrated", 3)
        self.orphan = self.write(self.output / "deadbeef_clip_11.mp4")

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def write(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test media")
        return path

    def add_clip(self, clip_id, n, rating=None, path=None):
        path = path or self.write(self.output / f"{self.job[:8]}_clip_{n:02d}.mp4")
        self.clips.add_clip({"id":clip_id, "job_id":self.job, "file_path":str(path),
                             "title":"Test", "start_sec":0, "end_sec":30, "duration":30,
                             "features":{"score":1}})
        if rating is not None:
            self.clips.save_feedback(clip_id, rating)
        return path

    def test_selective_cleanup_keeps_liked_and_training(self):
        plan = self.service.plan(True)
        self.assertEqual(plan.kept_clips, 1)
        self.assertNotIn(self.liked, plan.files)
        self.assertIn(self.orphan, plan.files)
        result = self.service.execute(plan)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.deleted_clips, 2)
        self.assertEqual(result.deleted_files, 6)
        self.assertEqual(result.freed_bytes, 60)
        for file in (self.source, self.temp_file, self.partial, self.disliked, self.unrated, self.orphan):
            self.assertFalse(file.exists(), file)
        for file in (self.liked, self.other_media, self.cover, self.other_cache, self.model):
            self.assertTrue(file.exists(), file)
        self.assertIsNone(self.jobs.get_job(self.job)["source_path"])
        self.assertEqual([c["id"] for c in self.clips.list_clips()], ["liked"])
        self.assertEqual(self.clips.statistics(), {"total":2, "likes":1, "dislikes":1})
        self.assertEqual(self.db.integrity_check(), "ok")

    def test_clear_all_removes_queue_and_clips_preserves_feedback(self):
        self.jobs.create_job("https://youtu.be/second", 1, 20, "9:16", "720p")
        result = self.service.execute(self.service.plan(False))
        self.assertFalse(result.errors)
        self.assertEqual(result.deleted_clips, 3)
        self.assertEqual(result.deleted_jobs, 2)
        self.assertFalse(self.liked.exists())
        self.assertFalse(self.source.exists())
        self.assertEqual(self.jobs.list_jobs(), [])
        self.assertEqual(self.clips.list_clips(), [])
        self.assertEqual(self.clips.statistics()["total"], 2)
        self.assertTrue(self.other_media.exists())
        self.assertTrue(self.cover.exists())
        self.assertTrue(self.model.exists())

    def test_shared_path_does_not_delete_liked_file(self):
        self.add_clip("duplicate", 4, -1, self.liked)
        result = self.service.execute(self.service.plan(True))
        self.assertFalse(result.errors)
        self.assertTrue(self.liked.exists())
        self.assertIsNone(self.clips.get_clip("duplicate"))

    def test_running_job_blocks_cleanup(self):
        self.jobs.mark_running(self.job)
        with self.assertRaisesRegex(RuntimeError, "останови"):
            self.service.plan(False)
        self.assertTrue(self.source.exists())

    def test_rating_change_after_confirmation_aborts(self):
        plan = self.service.plan(True)
        self.clips.save_feedback("unrated", 1)
        with self.assertRaisesRegex(RuntimeError, "изменился"):
            self.service.execute(plan)
        self.assertTrue(self.unrated.exists())
        self.assertTrue(self.source.exists())

    def test_locked_file_keeps_database_record(self):
        plan = self.service.plan(False)
        original = Path.unlink
        def fail_locked(path, *args, **kwargs):
            if path == self.disliked:
                raise PermissionError("locked")
            return original(path,*args,**kwargs)
        with patch.object(Path,"unlink",fail_locked):
            result = self.service.execute(plan)
        self.assertTrue(result.errors)
        self.assertTrue(self.disliked.exists())
        self.assertIsNotNone(self.clips.get_clip("disliked"))
        self.assertFalse(self.liked.exists())
        self.assertIsNotNone(self.jobs.get_job(self.job))

    def test_symlink_dir_is_never_followed(self):
        outside = self.write(self.root / "outside" / "data.mp4")
        link = self.cache / "jobs" / ("a"*32)
        try:
            link.symlink_to(outside.parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        result = self.service.execute(self.service.plan(False))
        self.assertTrue(result.errors)
        self.assertTrue(outside.exists())
        self.assertTrue(link.is_symlink())

    def test_registered_clip_in_old_output_is_deleted(self):
        old = self.write(self.root / "old_export" / "oldfile.mp4")
        self.add_clip("old", 4, path=old)
        self.service.execute(self.service.plan(True))
        self.assertFalse(old.exists())

    def test_missing_clip_removes_stale_record(self):
        self.unrated.unlink()
        self.service.execute(self.service.plan(True))
        self.assertIsNone(self.clips.get_clip("unrated"))

    def test_unrelated_source_path_is_not_deleted(self):
        self.jobs.complete_job(self.job, str(self.other_media))
        result = self.service.execute(self.service.plan(False))
        self.assertTrue(result.errors)
        self.assertTrue(self.other_media.exists())
        self.assertIsNotNone(self.jobs.get_job(self.job))
