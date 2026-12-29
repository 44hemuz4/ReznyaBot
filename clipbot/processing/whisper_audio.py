"""Feed FFmpeg's already decoded PCM directly to Faster-Whisper."""
from __future__ import annotations

import wave
from pathlib import Path
from typing import Callable

import numpy as np


def read_whisper_pcm(wav_path: Path, check_cancelled: Callable[[], None] | None = None) -> np.ndarray:
    """Read mono 16 kHz PCM16 as normalized, contiguous float32 samples.

    Read blocks to avoid holding another complete int16 recording in memory.
    Faster-Whisper accepts this array without invoking its PyAV decoder.
    """
    with wave.open(str(wav_path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (1, 2, 16000, "NONE"):
            raise ValueError("Для Whisper нужен WAV PCM16, моно, 16000 Гц.")
        count = audio.getnframes()
        if count <= 0:
            raise ValueError("Аудиодорожка для Whisper пуста.")
        samples = np.empty(count, dtype=np.float32)
        offset = 0
        while offset < count:
            if check_cancelled is not None:
                check_cancelled()
            raw = audio.readframes(min(16000 * 30, count - offset))
            if not raw or len(raw) % 2:
                raise ValueError("Аудиодорожка WAV повреждена или обрезана.")
            block = np.frombuffer(raw, dtype="<i2")
            end = offset + len(block)
            np.multiply(block, np.float32(1.0 / 32768.0), out=samples[offset:end], casting="unsafe")
            offset = end
    return samples


def transcribe_wav(model, wav_path: Path, check_cancelled=None, word_timestamps=True):
    """Use the ndarray path, bypassing incompatible av.open keyword arguments."""
    samples = read_whisper_pcm(wav_path, check_cancelled)
    if check_cancelled is not None:
        check_cancelled()
    return model.transcribe(
        samples, language=None, beam_size=3, vad_filter=True, word_timestamps=word_timestamps,
    )
