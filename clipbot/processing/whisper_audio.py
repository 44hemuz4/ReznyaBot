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


def transcribe_chunks(model, wav_path, checkpoint, fingerprint, check, report, chunk_seconds=300):
    """Checkpoint completed chunks atomically; 2 second overlap avoids hard cut words."""
    import json
    checkpoint=Path(checkpoint)
    segments=[]; next_frame=0
    try:
        state=json.loads(checkpoint.read_text(encoding="utf-8"))
        if state["fingerprint"]==fingerprint:
            segments=state["segments"]; next_frame=int(state["next_frame"])
    except (OSError,ValueError,TypeError,KeyError): pass
    with wave.open(str(wav_path),"rb") as wav:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(16000,1,2):
            raise ValueError("Для Whisper нужен WAV PCM16, моно, 16000 Гц.")
        rate=wav.getframerate(); total=wav.getnframes()
        if not 0<=next_frame<=total: segments=[]; next_frame=0
        while next_frame<total:
            check()
            start=next_frame; end=min(total,start+chunk_seconds*rate)
            read_start=max(0,start-2*rate); read_end=min(total,end+2*rate)
            wav.setpos(read_start)
            samples=np.frombuffer(wav.readframes(read_end-read_start),dtype="<i2").astype(np.float32)/32768
            iterator,_=model.transcribe(samples,language=None,beam_size=3,vad_filter=True,word_timestamps=True)
            offset=read_start/rate
            for seg in iterator:
                check()
                a,b=float(seg.start)+offset,float(seg.end)+offset
                if not start/rate<=(a+b)/2<end/rate: continue
                words=[dict(start=float(w.start)+offset,end=float(w.end)+offset,word=str(w.word))
                       for w in (seg.words or []) if w.start is not None and w.end is not None]
                segments.append(dict(start=a,end=b,text=str(seg.text).strip(),words=words))
                report(min(end/rate,b),total/rate)
            next_frame=end
            tmp=checkpoint.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(fingerprint=fingerprint,next_frame=next_frame,segments=segments),ensure_ascii=False),encoding="utf-8")
            tmp.replace(checkpoint)
            report(next_frame/rate,total/rate)
    return segments
