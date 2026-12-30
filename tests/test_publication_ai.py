import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from clipbot.services.publication_ai import build_prompt, normalize_metadata, generate_metadata, hashtags_from_text
from clipbot.database import Database
from clipbot.services.clip_service import ClipService

GOOD = {"titles": ["Не тот тайминг!", "Как не надо прыгать", "Я всё рассчитал…"],
        "description": "Казалось бы, обычный прыжок, что может пойти не так? Этот момент идеально показывает, как быстро уверенный план превращается в неожиданный фейл.",
        "hashtags": ["#Minecraft", "#фейл", "#Shorts", "#minecraft", "#bad tag"]}


class MetadataTests(unittest.TestCase):
    def test_normalization(self):
        data = dict(GOOD, titles=["A"*120, "Клип 2", "клип 2", None, "Клип 3"],
                    description=GOOD["description"]+" #shorts", hashtags=["Minecraft", "#MINECRAFT", "#фейл", "#bad tag"])
        result = normalize_metadata(data, 3)
        self.assertEqual(len(result.titles), 3)
        self.assertTrue(all(len(t) <= 100 for t in result.titles))
        self.assertTrue(all(1 <= len(hashtags_from_text(t)) <= 3 for t in result.titles))
        self.assertEqual(result.hashtags, ("#minecraft", "#фейл", "#shorts"))
        self.assertEqual(result.full_description, GOOD["description"]+"\n\n#minecraft #фейл #shorts")
        self.assertEqual(result.frame_count, 3)

    def test_bad_model_output(self):
        for data in ({}, {"titles": ["Клип"], "description": GOOD["description"], "hashtags": []},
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

    def test_reject_screenshot_prompt_echo_and_transcript(self):
        echo = "Описание: 1–2 естественные фразы, без клише, ссылок, призывов подписаться и хештегов."
        with self.assertRaisesRegex(ValueError, "инструкцию"):
            normalize_metadata(dict(GOOD, description=echo))
        with self.assertRaisesRegex(ValueError, "скопировала речь"):
            normalize_metadata(GOOD, clip={"transcript": GOOD["description"]})
        with self.assertRaisesRegex(ValueError, "короткое"):
            normalize_metadata(dict(GOOD, description="Вот это фейл!"))

    def test_retry_after_echo_preserves_model_and_frames(self):
        echo = "Описание: 1–2 естественные фразы, без клише, ссылок, призывов подписаться и хештегов."
        reports = []
        with patch("clipbot.services.publication_ai.LocalAI") as ai:
            instance = ai.return_value.__enter__.return_value
            instance.ask.side_effect = [dict(GOOD, description=echo), GOOD]
            result = generate_metadata({"transcript": "Неудачный прыжок", "game_profile": "minecraft"},
                                       "qwen2.5vl:3b", "funny", lambda: None, reports.append)
            self.assertEqual(instance.ask.call_count, 2)
            self.assertEqual(ai.call_count, 1)
            self.assertTrue(any("повтор" in r for r in reports))
            self.assertIn("#minecraft", result.titles[0])
            self.assertEqual(result.description, GOOD["description"])

    def test_two_bad_responses_fail_without_result(self):
        with patch("clipbot.services.publication_ai.LocalAI") as ai:
            instance = ai.return_value.__enter__.return_value
            instance.ask.return_value = dict(GOOD, description="Описание: 1–2 естественные фразы")
            with self.assertRaisesRegex(ValueError, "Черновик не изменён"):
                generate_metadata({"transcript": "Прыжок"}, "qwen2.5vl:3b", "funny", lambda: None)
            self.assertEqual(instance.ask.call_count, 2)

    def test_title_hashtags_all_variants_unique_and_whole(self):
        data = dict(GOOD, titles=["Очень длинный заголовок " * 8 + "#shorts",
                                  "Другой вариант #фейл #фейл", "Третий вариант"],
                    hashtags=["#minecraft", "#фейл", "#shorts", "#viral", "#"
                              + "а"*40, "#майнкрафт"])
        result = normalize_metadata(data, clip={"game_profile": "minecraft"})
        self.assertEqual(len(result.titles), 3)
        for title in result.titles:
            tags = hashtags_from_text(title)
            self.assertTrue(1 <= len(tags) <= 3)
            self.assertTrue(set(tags).issubset(result.hashtags))
            self.assertIn("#minecraft", tags)
            self.assertLessEqual(len(title), 100)
            self.assertEqual(title.count("#"), len(tags))
        self.assertNotIn("#viral", result.hashtags)
        self.assertNotIn("#"+"а"*40, result.hashtags)

    def test_styles_have_different_editorial_directions(self):
        for style, phrase in (("funny","самоиронию"),("neutral","понятные зрителю"),("catchy","интригующей зацепки")):
            prompt = build_prompt({}, style)
            self.assertIn(phrase, prompt)
            self.assertIn("литературная переработка", prompt)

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
