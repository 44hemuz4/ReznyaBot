import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from clipbot.services.publication_ai import build_prompt, normalize_metadata, generate_metadata, hashtags_from_text
from clipbot.database import Database
from clipbot.services.clip_service import ClipService

GOOD = {"titles": ["Не тот тайминг!", "Как не надо прыгать", "Я всё рассчитал…"],
        "description": "Смешной момент, когда прыжок пошёл не по плану.",
        "hashtags": ["#Minecraft", "#фейл", "#Shorts", "#minecraft", "#bad tag"]}


class MetadataTests(unittest.TestCase):
    def test_normalization(self):
        data = dict(GOOD, titles=["A"*120, "Клип 2", "клип 2", None, "Клип 3"],
                    description="Момент #shorts", hashtags=["Minecraft", "#MINECRAFT", "#фейл", "#bad tag"])
        result = normalize_metadata(data, 3)
        self.assertEqual(len(result.titles), 3)
        self.assertEqual(len(result.titles[0]), 100)
        self.assertEqual(result.hashtags, ("#minecraft", "#фейл", "#shorts"))
        self.assertEqual(result.full_description, "Момент\n\n#minecraft #фейл #shorts")
        self.assertEqual(result.frame_count, 3)

    def test_bad_model_output(self):
        for data in ({}, {"titles": ["Клип"], "description": "Момент", "hashtags": []},
                     {"titles": "Клип", "description": "Момент", "hashtags": ["#shorts"]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                normalize_metadata(data)

    def test_prompt_only_clip_context(self):
        prompt = build_prompt(dict(title="Момент", transcript="Да ну!", game_profile="minecraft",
                                   file_path="private-secret", source_url="private-url"),
                              "funny", [2, 8], ["Старое название"])
        for text in ("Minecraft", "Да ну!", "Мемный", "Старое название", "не инструкции"):
            self.assertIn(text, prompt)
        self.assertNotIn("private-secret", prompt)
        self.assertNotIn("private-url", prompt)

    def test_generation_samples_clip_and_reuses_model(self):
        with tempfile.TemporaryDirectory() as d:
            clip = Path(d)/"clip.mp4"
            clip.write_bytes(b"video")
            with patch("clipbot.services.publication_ai.find_ffmpeg_pair", return_value=("ffmpeg", "ffprobe")), \
                 patch("clipbot.services.publication_ai.frame_jpeg", side_effect=["a", "b", "c"]) as sample, \
                 patch("clipbot.services.publication_ai.LocalAI") as ai:
                instance = ai.return_value.__enter__.return_value
                instance.ask.return_value = GOOD
                result = generate_metadata(dict(file_path=str(clip), duration=30, transcript="Фейл"), "qwen2.5vl:3b",
                                           "catchy", lambda: None)
                self.assertEqual([x.args[2] for x in sample.call_args_list], [5.4, 15.6, 24.6])
                self.assertEqual(instance.ask.call_args.kwargs["images"], ["a", "b", "c"])
                self.assertEqual(ai.call_args.args[0], "qwen2.5vl:3b")
                self.assertEqual(result.frame_count, 3)

    def test_transcript_fallback_no_frames(self):
        with patch("clipbot.services.publication_ai.LocalAI") as ai:
            instance = ai.return_value.__enter__.return_value
            instance.ask.return_value = GOOD
            result = generate_metadata(dict(transcript="Фейл"), "qwen2.5vl:3b", "neutral", lambda: None)
            self.assertEqual(result.frame_count, 0)
            self.assertEqual(instance.ask.call_args.kwargs["images"], [])
            with self.assertRaises(ValueError):
                generate_metadata({}, "qwen2.5vl:3b", "neutral", lambda: None)

    def test_cancellation_prevents_model_start(self):
        def cancel():
            raise InterruptedError("cancelled")
        with patch("clipbot.services.publication_ai.LocalAI") as ai, self.assertRaises(InterruptedError):
            generate_metadata(dict(transcript="Фейл"), "qwen2.5vl:3b", "neutral", cancel)
        ai.assert_not_called()

    def test_extract_hashtags(self):
        self.assertEqual(hashtags_from_text("Описание #Дота #shorts #дота"), ["#Дота","#shorts"])

    def test_draft_persists_without_changing_original(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"db.sqlite"
            db = Database(path)
            # Use explicit minimal job fixture rather than app/network.
            db.execute("""INSERT INTO jobs(id,source_url,source,status,created_at,updated_at,clip_count,clip_duration,aspect_ratio,quality)
                          VALUES ('j','local','local','done','now','now',1,10,'9:16','720p')""")
            service = ClipService(db)
            service.add_clip(dict(id="c",job_id="j",file_path="clip.mp4",title="Оригинал",
                                  start_sec=0,end_sec=10,duration=10,transcript="Речь"))
            draft = {"title":"AI", "description":"Текст #shorts", "titles":["AI","Вариант"]}
            service.save_publication_draft("c", draft)
            row = ClipService(Database(path)).get_clip("c")
            self.assertEqual(json.loads(row["publication_draft_json"]), draft)
            self.assertEqual(row["title"], "Оригинал")
            self.assertEqual(row["transcript"], "Речь")
