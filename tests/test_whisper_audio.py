import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from clipbot.processing.whisper_audio import read_whisper_pcm, transcribe_wav


class WhisperAudioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.wav = Path(self.temp.name) / "audio.wav"

    def write_wav(self, samples, rate=16000, channels=1, width=2):
        with wave.open(str(self.wav), "wb") as audio:
            audio.setnchannels(channels)
            audio.setsampwidth(width)
            audio.setframerate(rate)
            audio.writeframes(np.asarray(samples, dtype="<i2").tobytes())

    def test_normalizes_signed_pcm_to_float32(self):
        self.write_wav([-32768, -16384, 0, 16384, 32767])
        result = read_whisper_pcm(self.wav)
        self.assertEqual(result.dtype, np.float32)
        self.assertTrue(result.flags.c_contiguous)
        np.testing.assert_array_equal(result, [-1, -.5, 0, .5, 32767 / 32768])

    def test_longer_than_block_has_no_lost_samples(self):
        samples = np.arange(30 * 16000 + 19, dtype=np.int16)
        self.write_wav(samples)
        np.testing.assert_array_equal(read_whisper_pcm(self.wav), samples.astype(np.float32) / 32768)

    def test_transcribe_receives_array_not_path(self):
        self.write_wav([0, 16384, -32768])
        model = Mock()
        model.transcribe.return_value = ("segments", "info")
        self.assertEqual(transcribe_wav(model, self.wav), ("segments", "info"))
        model.transcribe.assert_called_once()
        args, kwargs = model.transcribe.call_args
        self.assertIsInstance(args[0], np.ndarray)
        np.testing.assert_array_equal(args[0], [0, .5, -1])
        self.assertEqual(kwargs, dict(language=None, beam_size=3, vad_filter=True, word_timestamps=False))

    def test_rejects_wrong_format(self):
        self.write_wav([0, 1], rate=8000)
        with self.assertRaises(ValueError):
            read_whisper_pcm(self.wav)
        self.write_wav([0, 1], channels=2)
        with self.assertRaises(ValueError):
            read_whisper_pcm(self.wav)

    def test_rejects_empty_audio(self):
        self.write_wav([])
        with self.assertRaises(ValueError):
            read_whisper_pcm(self.wav)

    def test_cancellation_prevents_transcription(self):
        self.write_wav([0, 1])
        model = Mock()
        check = Mock(side_effect=RuntimeError("cancelled"))
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            transcribe_wav(model, self.wav, check)
        model.transcribe.assert_not_called()

    def test_rejects_truncated_file(self):
        self.write_wav([0, 1, 2, 3])
        self.wav.write_bytes(self.wav.read_bytes()[:-2])
        with self.assertRaises(ValueError):
            read_whisper_pcm(self.wav)

    def test_worker_uses_new_pcm_route(self):
        worker = (Path(__file__).parents[1] / "clipbot/processing/clip_worker.py").read_text(encoding="utf-8")
        self.assertIn("transcribe_wav(model, wav_path, self._check_cancelled)", worker)
        self.assertNotIn("model.transcribe(", worker)


if __name__ == "__main__":
    unittest.main()
