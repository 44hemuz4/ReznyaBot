import tempfile
import unittest
import wave
from array import array
from pathlib import Path

from clipbot.processing.candidate_finder import find_candidates, read_second_rms


class CandidateFinderTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.wav_path = Path(self.temp_dir.name) / "test.wav"
        sample_rate = 16000
        samples = array("h")
        # 120-second synthetic recording: a louder speech-like section in the middle.
        for second in range(120):
            amplitude = 5000 if 40 <= second <= 85 else 800
            samples.extend([amplitude] * sample_rate)
        with wave.open(str(self.wav_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(sample_rate)
            audio.writeframes(samples.tobytes())

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_reads_rms_from_audio(self):
        rms, duration = read_second_rms(self.wav_path)
        self.assertEqual(len(rms), 120)
        self.assertAlmostEqual(duration, 120.0, places=1)
        self.assertGreater(rms[50], rms[10])

    def test_reads_stereo_wav_without_loading_entire_file(self):
        stereo_path = Path(self.temp_dir.name) / "stereo.wav"
        samples = array("h")
        for _ in range(16000):
            samples.extend((4000, -4000))
        with wave.open(str(stereo_path), "wb") as audio:
            audio.setnchannels(2)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(samples.tobytes())
        rms, duration = read_second_rms(stereo_path)
        self.assertEqual(len(rms), 1)
        self.assertAlmostEqual(duration, 1.0, places=2)
        # Equal and opposite stereo channels downmix to silence.
        self.assertEqual(rms[0], 0.0)

    def test_returns_ranked_non_overlapping_candidates(self):
        rms, duration = read_second_rms(self.wav_path)
        transcript = [
            {"start": 42, "end": 44, "text": "Ахах, ничего себе!"},
            {"start": 50, "end": 54, "text": "Ты видел? Вот это было смешно!"},
            {"start": 72, "end": 76, "text": "Да ладно, серьёзно?"},
        ]
        candidates = find_candidates(rms, duration, transcript, 3, 30)
        self.assertGreaterEqual(len(candidates), 1)
        self.assertLessEqual(len(candidates), 3)
        self.assertTrue(all(0 <= item.start_sec < item.end_sec <= duration for item in candidates))
        ordered = sorted(candidates, key=lambda item: item.start_sec)
        self.assertTrue(all(left.end_sec <= right.start_sec + 0.001 for left, right in zip(ordered, ordered[1:])))
        self.assertTrue(all("ranker" in item.features for item in candidates))


if __name__ == "__main__":
    unittest.main()
