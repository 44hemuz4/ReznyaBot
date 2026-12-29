from __future__ import annotations

import re
import wave
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path


CUE_PATTERNS = (
    re.compile(r"\b(ахах+|хах+|ха-ха|лол|кек|смешно|ору|угар)\b", re.IGNORECASE),
    re.compile(r"\b(серь[её]зно|офигеть|ничего себе|вот это|капец|пиздец|жесть)\b", re.IGNORECASE),
    re.compile(r"\b(нет|что|как|почему|зачем|да ладно|ты видел)\b", re.IGNORECASE),
)


@dataclass(slots=True)
class ClipCandidate:
    start_sec: float
    end_sec: float
    score: float
    transcript: str
    features: dict[str, float | int]

    def to_dict(self) -> dict:
        return asdict(self)


def read_second_rms(wav_path: Path) -> tuple[list[float], float]:
    """Returns one RMS value per second without loading the complete WAV into RAM."""
    with wave.open(str(wav_path), "rb") as audio:
        channels = audio.getnchannels()
        sample_width = audio.getsampwidth()
        sample_rate = audio.getframerate()
        frame_count = audio.getnframes()
        if sample_width != 2:
            raise ValueError("Для анализа ожидается 16-битный WAV.")
        if channels < 1 or sample_rate < 1:
            raise ValueError("Некорректные параметры WAV.")

        values: list[float] = []
        while True:
            raw = audio.readframes(sample_rate)
            if not raw:
                break
            samples = array("h")
            samples.frombytes(raw)
            if not samples:
                continue

            # Decimate to about 2 kHz. RMS is used as a broad loudness feature,
            # so full 16 kHz sample-by-sample Python loops add cost without useful precision.
            sample_stride = max(1, sample_rate // 2000)
            if channels == 1:
                sampled = samples[::sample_stride]
                square_sum = sum(int(sample) * int(sample) for sample in sampled)
                sample_count = len(sampled)
            else:
                square_sum = 0
                sample_count = 0
                frame_total = len(samples) // channels
                for frame_index in range(0, frame_total, sample_stride):
                    offset = frame_index * channels
                    mono_sample = sum(int(samples[offset + ch]) for ch in range(channels)) // channels
                    square_sum += mono_sample * mono_sample
                    sample_count += 1
            if sample_count:
                values.append((square_sum / sample_count) ** 0.5)

    duration = frame_count / sample_rate
    return values, duration


def _segment_fields(segment: dict | object) -> tuple[float, float, str]:
    if isinstance(segment, dict):
        return float(segment.get("start", 0)), float(segment.get("end", 0)), str(segment.get("text", "")).strip()
    return float(getattr(segment, "start", 0)), float(getattr(segment, "end", 0)), str(getattr(segment, "text", "")).strip()


def find_candidates(
    rms_by_second: list[float],
    duration: float,
    transcript_segments: list[dict | object],
    clip_count: int,
    max_clip_duration: int,
) -> list[ClipCandidate]:
    """Baseline ranking: speech density, transcript cues and audio energy.

    This is deliberately deterministic and explainable. It is not a trained model.
    """
    if duration < 8 or clip_count <= 0:
        return []

    window = min(float(max_clip_duration), duration)
    if window < 8:
        return []
    step = max(5.0, min(15.0, window / 4.0))
    last_start = max(0.0, duration - window)
    starts: list[float] = []
    cursor = 0.0
    while cursor <= last_start + 0.01:
        starts.append(cursor)
        cursor += step
    if not starts or starts[-1] < last_start - 0.5:
        starts.append(last_start)

    parsed_segments = [_segment_fields(item) for item in transcript_segments]
    nonzero_rms = [value for value in rms_by_second if value > 0]
    p95 = sorted(nonzero_rms)[max(0, int((len(nonzero_rms) - 1) * 0.95))] if nonzero_rms else 1.0
    p80 = sorted(nonzero_rms)[max(0, int((len(nonzero_rms) - 1) * 0.80))] if nonzero_rms else 1.0
    p95 = max(p95, 1.0)
    p80 = max(p80, 1.0)

    raw: list[dict] = []
    for start in starts:
        end = min(duration, start + window)
        bucket_start = max(0, int(start))
        bucket_end = max(bucket_start + 1, min(len(rms_by_second), int(end + 0.999)))
        energy_values = rms_by_second[bucket_start:bucket_end]
        average_energy = sum(energy_values) / max(1, len(energy_values))
        peak_energy = max(energy_values, default=0.0)
        high_energy_seconds = sum(1 for value in energy_values if value >= p80) / max(1, len(energy_values))

        overlaps = [(a, b, text) for a, b, text in parsed_segments if b > start and a < end and text]
        text = " ".join(item[2] for item in overlaps)
        words = re.findall(r"[\w-]+", text, flags=re.UNICODE)
        word_count = len(words)
        speech_seconds = sum(max(0.0, min(b, end) - max(a, start)) for a, b, _ in overlaps)
        words_per_minute = word_count / max(window, 1.0) * 60.0
        cue_hits = sum(len(pattern.findall(text)) for pattern in CUE_PATTERNS)
        exclamations = min(text.count("!") + text.count("?"), 12)
        cue_score = min(1.0, cue_hits / 3.0 + exclamations / 12.0)
        speech_score = min(1.0, words_per_minute / 150.0)
        energy_score = min(1.0, average_energy / p95)
        peak_score = min(1.0, peak_energy / p95)
        activity_score = min(1.0, high_energy_seconds * 1.8)
        score = 100.0 * (
            0.28 * speech_score
            + 0.24 * cue_score
            + 0.22 * energy_score
            + 0.16 * peak_score
            + 0.10 * activity_score
        )
        raw.append({
            "start": start,
            "end": end,
            "score": score,
            "text": text,
            "features": {
                "word_count": word_count,
                "speech_seconds": round(speech_seconds, 2),
                "words_per_minute": round(words_per_minute, 2),
                "cue_hits": cue_hits,
                "exclamations": exclamations,
                "rms_mean": round(average_energy, 2),
                "rms_peak": round(peak_energy, 2),
                "loud_seconds_ratio": round(high_energy_seconds, 3),
                "score_speech": round(speech_score, 4),
                "score_text_cues": round(cue_score, 4),
                "score_audio": round(energy_score, 4),
                "score_peak": round(peak_score, 4),
                "ranker": "baseline_v1",
            },
        })

    raw.sort(key=lambda item: item["score"], reverse=True)
    selected: list[ClipCandidate] = []
    # Keep selected segments mostly independent; overlapping clips teach noisy feedback.
    min_gap = max(8.0, window + 2.5)
    for item in raw:
        if any(abs(item["start"] - old.start_sec) < min_gap for old in selected):
            continue
        # Keep a little lead-in for context; never exceed the user-selected maximum.
        start = max(0.0, item["start"] - 2.5)
        end = min(duration, start + window)
        text = item["text"].strip()
        if len(text) > 1600:
            text = text[:1597].rstrip() + "..."
        selected.append(ClipCandidate(
            start_sec=round(start, 3),
            end_sec=round(end, 3),
            score=round(float(item["score"]), 2),
            transcript=text,
            features=item["features"],
        ))
        if len(selected) >= clip_count:
            break

    return selected


def title_from_transcript(text: str, index: int, start_sec: float) -> str:
    compact = re.sub(r"\s+", " ", text).strip(" -—,.;:")
    if compact:
        sentence = re.split(r"(?<=[.!?])\s+", compact, maxsplit=1)[0]
        value = sentence[:84].rstrip()
        return value + ("…" if len(sentence) > 84 else "")
    minutes, seconds = divmod(int(start_sec), 60)
    return f"Момент {index:02d} · {minutes:02d}:{seconds:02d}"
