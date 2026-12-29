from __future__ import annotations

import logging
import json
import gc
import hashlib
import os
import shutil
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QThread, Signal

from ..config import ConfigStore
from ..database import Database
from ..paths import MODELS_DIR, OUTPUT_DIR, SOURCES_DIR, TEMP_DIR
from ..runtime_tools import find_ffmpeg_pair, find_runtime_binary
from ..services.clip_service import ClipService
from ..services.job_service import JobService
from .candidate_finder import ClipCandidate, read_second_rms, title_from_transcript
from .smart_candidates import proposals, pool_candidates, analyze_pool, select, forced_candidates
from .visual import scan_visual
from .local_ai import LocalAI
from .subtitles import write_ass
from ..services.learning import train_if_needed, predictor
from .whisper_audio import transcribe_wav
from .vertical_layout import build_vertical_filter, DEFAULT_RECT


logger = logging.getLogger(__name__)


class ProcessingCancelled(Exception):
    pass


class ClipProcessingWorker(QThread):
    progress_changed = Signal(str, int, str)
    clip_created = Signal(dict)
    completed = Signal(str, int)
    failed = Signal(str, str)
    cancelled = Signal(str)

    def __init__(self, job_id: str, config: ConfigStore) -> None:
        super().__init__()
        self.job_id = job_id
        self.config = dict(config.data)
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def _check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise ProcessingCancelled("Обработка остановлена пользователем.")

    def _set_progress(self, database: Database, progress: int, stage: str) -> None:
        self._check_cancelled()
        JobService(database).update_progress(self.job_id, progress, stage, "running")
        self.progress_changed.emit(self.job_id, progress, stage)

    @staticmethod
    def _creation_flags() -> int:
        return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

    def _get_ffmpeg(self) -> str:
        system_ffmpeg, system_ffprobe = find_ffmpeg_pair()
        if system_ffmpeg:
            binary_dir = str(Path(system_ffmpeg).parent)
            os.environ["PATH"] = binary_dir + os.pathsep + os.environ.get("PATH", "")
            os.environ["CLIPBOT_FFMPEG_PATH"] = system_ffmpeg
            if system_ffprobe:
                os.environ["CLIPBOT_FFPROBE_PATH"] = system_ffprobe
            else:
                logger.warning("FFmpeg найден, но FFprobe отсутствует: %s", system_ffmpeg)
            return system_ffmpeg
        try:
            import imageio_ffmpeg
            bundled = imageio_ffmpeg.get_ffmpeg_exe()
            logger.warning("System FFmpeg was not found; using imageio-ffmpeg fallback: %s", bundled)
            return bundled
        except Exception as exc:
            raise RuntimeError(
                "Не найден FFmpeg. Закрой РезняБот и запусти START.bat для проверки системных компонентов."
            ) from exc

    def _download(self, database: Database, job: dict, source_dir: Path, ffmpeg: str, temp_used_bytes: int = 0) -> tuple[Path, dict]:
        try:
            from yt_dlp import YoutubeDL
        except ImportError as exc:
            raise RuntimeError("Не установлен yt-dlp. Закрой РезняБот и запусти START.bat.") from exc

        source_dir.mkdir(parents=True, exist_ok=True)
        output_template = str(source_dir / "source.%(ext)s")
        cookie_path = str(self.config.get("cookies_file", "") or "").strip()

        last_progress_at = 0.0
        last_percent = -1

        def progress_hook(data: dict) -> None:
            nonlocal last_progress_at, last_percent
            self._check_cancelled()
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = int(data.get("downloaded_bytes") or 0)
                if total:
                    percent = min(100, max(0, int(downloaded * 100 / total)))
                    now = monotonic()
                    if percent != last_percent and (now - last_progress_at >= 1.0 or percent >= 100):
                        self._set_progress(
                            database,
                            3 + int(percent * 0.30),
                            f"Скачивание исходника · {percent}%",
                        )
                        last_progress_at = now
                        last_percent = percent
                max_temp = int(self.config.get("max_temp_gb", 40)) * 1024**3
                if temp_used_bytes + downloaded > max_temp:
                    raise RuntimeError(
                        f"Исходник превышает лимит временных файлов ({self.config.get('max_temp_gb', 40)} ГБ)."
                    )
            elif data.get("status") == "finished":
                self._set_progress(database, 34, "Скачивание завершено · подготовка файла")

        # Deno is the recommended JavaScript runtime for yt-dlp's YouTube challenge solver.
        deno_candidates = [
            find_runtime_binary("deno"),
            str(Path.home() / ".deno" / "bin" / ("deno.exe" if os.name == "nt" else "deno")),
        ]
        deno_path = next((candidate for candidate in deno_candidates if candidate and Path(candidate).is_file()), None)
        if deno_path:
            os.environ["PATH"] = str(Path(deno_path).parent) + os.pathsep + os.environ.get("PATH", "")
        elif str(job["source"]) == "youtube":
            logger.warning("Deno JavaScript runtime was not found. Some YouTube formats may be unavailable.")

        # Prefer a complete system FFmpeg/FFprobe pair. If only the bundled ffmpeg
        # executable exists, yt-dlp can still attempt the merge and report any limitation.
        system_ffmpeg, system_ffprobe = find_ffmpeg_pair()
        if not system_ffprobe:
            system_ffprobe = find_runtime_binary("ffprobe")
        # Put the system tools on PATH and tell yt-dlp where the executable pair lives.
        # This is important for WinGet portable installs, whose package bin folder may
        # not have been added to the current process PATH yet.
        tool_directories = {str(Path(ffmpeg).parent)}
        if system_ffmpeg:
            tool_directories.add(str(Path(system_ffmpeg).parent))
        if system_ffprobe:
            tool_directories.add(str(Path(system_ffprobe).parent))
            os.environ["CLIPBOT_FFPROBE_PATH"] = system_ffprobe
        os.environ["PATH"] = os.pathsep.join(tool_directories) + os.pathsep + os.environ.get("PATH", "")
        if not system_ffprobe:
            logger.warning("FFprobe was not found. yt-dlp may be unable to merge some separate streams.")
        concurrent_fragments = max(
            1, min(16, int(self.config.get("download_concurrent_fragments", 4)))
        )
        logger.info(
            "Starting source download with %d concurrent HLS/DASH fragments",
            concurrent_fragments,
        )
        options = {
            "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
            "outtmpl": output_template,
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": False,
            "retries": 5,
            "fragment_retries": 5,
            "concurrent_fragment_downloads": concurrent_fragments,
            "continuedl": True,
            "overwrites": False,
            "cachedir": False,
            "progress_hooks": [progress_hook],
            "windowsfilenames": True,
        }
        if system_ffmpeg and system_ffprobe:
            options["ffmpeg_location"] = str(Path(system_ffmpeg).parent)
        if cookie_path:
            if not Path(cookie_path).is_file():
                raise RuntimeError("Указанный cookies-файл не найден. Проверь путь на странице «Настройки».")
            options["cookiefile"] = cookie_path

        self._set_progress(database, 2, "Получение информации об источнике")
        with YoutubeDL(options) as downloader:
            preview = downloader.extract_info(job["source_url"], download=False)
            if not preview:
                raise RuntimeError("Не удалось получить информацию о записи.")
            if preview.get("is_live"):
                raise RuntimeError("Сейчас поддерживаются завершённые записи/VOD, а не активные прямые эфиры.")
            expected_size = preview.get("filesize_approx") or preview.get("filesize") or 0
            if not expected_size and preview.get("duration"):
                expected_size = int(float(preview["duration"]) * 1.2 * 1024 * 1024)
            free_bytes = shutil.disk_usage(source_dir).free
            reserve_bytes = int(self.config.get("disk_reserve_gb", 60)) * 1024**3
            if expected_size and expected_size + reserve_bytes > free_bytes:
                raise RuntimeError(
                    f"Недостаточно места для исходника. Оценка размера: {expected_size / 1024**3:.1f} ГБ; "
                    f"свободно: {free_bytes / 1024**3:.1f} ГБ; резерв: {reserve_bytes / 1024**3:.0f} ГБ."
                )
            info = downloader.extract_info(job["source_url"], download=True)
        self._check_cancelled()
        if not info:
            raise RuntimeError("yt-dlp не вернул данные о видео.")
        # Prefer yt-dlp's resolved final path. A merged video may coexist briefly
        # with separate video/audio download components; selecting the largest
        # glob match could accidentally pick a video-only component.
        preferred_paths: list[Path] = []
        if info.get("filepath"):
            preferred_paths.append(Path(str(info["filepath"])))
        for item in info.get("requested_downloads") or []:
            if item.get("filepath"):
                preferred_paths.append(Path(str(item["filepath"])))
        for preferred in preferred_paths:
            if preferred.is_file() and preferred.suffix.lower() not in {".part", ".ytdl", ".json"}:
                return preferred, info

        candidates = [
            path for path in source_dir.glob("source.*")
            if path.is_file() and path.suffix.lower() not in {".part", ".ytdl", ".json"}
        ]
        if not candidates:
            fallback = info.get("_filename")
            if fallback and Path(fallback).is_file():
                candidates = [Path(fallback)]
        if not candidates:
            raise RuntimeError("Загрузка завершилась, но итоговый видеофайл не найден.")
        # Prefer a probable final container over format-suffixed components.
        final_candidates = [path for path in candidates if ".f" not in path.stem]
        source_path = max(final_candidates or candidates, key=lambda path: path.stat().st_size)
        return source_path, info

    def _run_ffmpeg(self, command: list[str], stage: str, cwd=None) -> None:
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=self._creation_flags(),
            cwd=cwd,
        )
        try:
            while True:
                if self.cancel_event.is_set():
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                    raise ProcessingCancelled("Обработка остановлена пользователем.")
                try:
                    _stdout, stderr = process.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except ProcessingCancelled:
            raise
        if process.returncode != 0:
            details = (stderr or "").strip().splitlines()
            message = "\n".join(details[-8:])
            raise RuntimeError(f"FFmpeg: {stage} завершился с ошибкой.\n{message[-1800:]}")

    def _extract_audio(self, ffmpeg: str, source: Path, wav_path: Path) -> None:
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path),
        ]
        self._run_ffmpeg(command, "извлечение аудио")
        if not wav_path.is_file() or wav_path.stat().st_size < 44:
            raise RuntimeError("Не удалось извлечь аудиодорожку. Возможно, в записи нет звука.")

    def _transcribe(self, database: Database, wav_path: Path, model_name: str) -> list[dict]:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("Faster-Whisper не установлен. Закрой РезняБот и запусти START.bat.") from exc

        model_root = MODELS_DIR / "whisper"
        model_root.mkdir(parents=True, exist_ok=True)
        from ..acceleration import speech_retry
        def attempt(device):
            self._set_progress(database, 40, f"Загрузка Whisper {model_name} · {device.upper()}")
            model = WhisperModel(
                model_name,
                device=device,
                compute_type="int8_float16" if device == "cuda" else "int8",
                cpu_threads=max(1, min(10, int(self.config.get("whisper_threads", (os.cpu_count() or 2) - 2)))),
                download_root=str(model_root),
            )
            self._check_cancelled()
            self._set_progress(database, 47, "Распознавание речи · русский/автоопределение")
            logger.info("Whisper input: FFmpeg PCM16 -> NumPy float32 (no PyAV decoding)")
            segments_iter, info = transcribe_wav(model, wav_path, self._check_cancelled)
            segments: list[dict] = []
            import wave
            with wave.open(str(wav_path),"rb") as audio:
                total_duration=audio.getnframes()/audio.getframerate()
            last_update=0.
            for segment in segments_iter:
                self._check_cancelled()
                segments.append({
                    "start": float(segment.start),
                    "end": float(segment.end),
                    "text": str(segment.text).strip(),
                    "words": [{"start": float(w.start), "end": float(w.end), "word": str(w.word)}
                              for w in (segment.words or []) if w.start is not None and w.end is not None],
                })
                if monotonic()-last_update>2:
                    percent=min(100,max(0,int(segment.end/max(1,total_duration)*100)))
                    self._set_progress(database,47+int(19*percent/100),f"Распознавание речи · {percent}% · {device.upper()}")
                    last_update=monotonic()
            logger.info(
                "Whisper completed for %s: language=%s, segments=%s",
                self.job_id, getattr(info, "language", "unknown"), len(segments),
            )
            return segments
        return speech_retry(model_name, self.config.get("speech_backend", "auto"), attempt,
                            self._check_cancelled, lambda msg: self._set_progress(database, 40, msg))

    @staticmethod
    def _video_filter(
        aspect_ratio: str, quality: str, source_width: int = 0, source_height: int = 0
    ) -> tuple[str, int, int]:
        dimensions = {
            "9:16": {"720p": (720, 1280), "1080p": (1080, 1920), "source_1080": (1080, 1920)},
            "16:9": {"720p": (1280, 720), "1080p": (1920, 1080), "source_1080": (1920, 1080)},
            "1:1": {"720p": (720, 720), "1080p": (1080, 1080), "source_1080": (1080, 1080)},
        }
        width, height = dimensions.get(aspect_ratio, dimensions["9:16"]).get(quality, (1080, 1920))
        if source_width > 0 and source_height > 0:
            source_ratio = source_width / source_height
            target_ratio = width / height
            if abs(source_ratio - target_ratio) < 0.02:
                output_width = min(width, source_width) // 2 * 2
                output_height = min(height, source_height) // 2 * 2
                return f"scale={output_width}:{output_height},setsar=1", output_width, output_height
        # First version preserves the complete gameplay frame. Mismatched formats
        # are fitted into a target canvas with padding instead of center-cropping
        # important HUD/gameplay content. Smart subject tracking comes later.
        vf = (
            f"scale=w='min({width},iw)':h='min({height},ih)':force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
        )
        return vf, width, height

    def _render_clip(
        self, ffmpeg: str, source: Path, output: Path, start: float,
        duration: float, aspect_ratio: str, quality: str,
        source_width: int = 0, source_height: int = 0,
        transcript_segments=None, work_dir=None,
    ) -> None:
        if aspect_ratio == "9:16":
            width, height = (720, 1280) if quality == "720p" else (1080, 1920)
            graph = build_vertical_filter(
                width, height, str(self.config.get("vertical_layout_mode", "center")),
                self.config.get("avatar_rect", DEFAULT_RECT), self.config.get("avatar_height", 30),
            )
            vf = None
        else:
            vf, width, height = self._video_filter(aspect_ratio, quality, source_width, source_height)
        style = self.config.get("subtitles", "pop")
        has_ass = False
        if style != "off" and transcript_segments and work_dir:
            avatar = int(self.config.get("avatar_height", 37)) if aspect_ratio == "9:16" and self.config.get("vertical_layout_mode") != "center" else 0
            has_ass = bool(write_ass(work_dir / "captions.ass", transcript_segments, start, start+duration, width, height, style, avatar))
        if aspect_ratio == "9:16":
            if has_ass: graph += ";[vout]ass=filename=captions.ass[captioned]"
            filter_args = ["-filter_complex_threads", "2", "-filter_complex", graph, "-map", "[captioned]" if has_ass else "[vout]"]
        else:
            if has_ass: vf += ",ass=filename=captions.ass"
            filter_args = ["-vf", vf, "-map", "0:v:0"]
        temporary = output.with_name(output.stem + ".partial.mp4")
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}",
            "-i", str(source.resolve()), "-t", f"{duration:.3f}", *filter_args, "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", str(temporary.resolve()),
        ]
        try:
            from ..hardware import get_gpu_info
            use_nvenc=self.config.get("encoding_backend","auto")!="cpu" and get_gpu_info().get("available")=="yes"
            if use_nvenc:
                i=command.index("-c:v")
                accelerated=command[:i]+["-c:v","h264_nvenc","-preset","p4","-rc","vbr","-cq","21","-b:v","0"]+command[i+6:]
                try:
                    self._run_ffmpeg(accelerated,f"NVENC: {output.name}",cwd=work_dir)
                except RuntimeError:
                    self._check_cancelled()
                    logger.warning("NVENC failed; using CPU",exc_info=True)
                    temporary.unlink(missing_ok=True)
                    self._run_ffmpeg(command,f"создание клипа {output.name}",cwd=work_dir)
            else:
                self._run_ffmpeg(command, f"создание клипа {output.name}", cwd=work_dir)
            if not temporary.is_file() or temporary.stat().st_size < 10_000:
                raise RuntimeError(f"FFmpeg создал пустой или слишком маленький клип: {output.name}")
            temporary.replace(output)
        except Exception:
            # Never leave a partial MP4 in the user's output/library folder.
            temporary.unlink(missing_ok=True)
            raise

    def run(self) -> None:
        database: Database | None = None
        source_dir: Path | None = None
        try:
            database = Database()
            job = database.fetch_one("SELECT * FROM jobs WHERE id=?", (self.job_id,))
            if not job:
                raise RuntimeError("Задание не найдено в базе данных.")
            JobService(database).mark_running(self.job_id)

            temp_root = Path(str(self.config.get("temp_dir") or TEMP_DIR))
            output_root = Path(str(self.config.get("output_dir") or OUTPUT_DIR))
            source_dir = temp_root / "jobs" / self.job_id
            output_root.mkdir(parents=True, exist_ok=True)
            source_dir.mkdir(parents=True, exist_ok=True)

            temp_limit = int(self.config.get("max_temp_gb", 40)) * 1024**3
            existing_temp = sum(path.stat().st_size for path in temp_root.rglob("*") if path.is_file())
            if existing_temp > temp_limit:
                raise RuntimeError(
                    f"Временное хранилище уже занимает {existing_temp / 1024**3:.1f} ГБ "
                    f"при лимите {self.config.get('max_temp_gb', 40)} ГБ. Удали ненужные временные данные после неудачных задач."
                )
            free_bytes = shutil.disk_usage(temp_root if temp_root.exists() else temp_root.parent).free
            reserve_bytes = int(self.config.get("disk_reserve_gb", 60)) * 1024**3
            if free_bytes < reserve_bytes + 2 * 1024**3:
                raise RuntimeError(
                    f"Мало свободного места: {free_bytes / 1024**3:.1f} ГБ. "
                    f"Нужно оставить резерв {self.config.get('disk_reserve_gb', 60)} ГБ и минимум 2 ГБ на обработку."
                )

            current_job_bytes = sum(
                path.stat().st_size for path in source_dir.rglob("*") if path.is_file()
            )
            other_temp_bytes = max(0, existing_temp - current_job_bytes)
            ffmpeg = self._get_ffmpeg()
            if job["source"] == "local":
                source_path = Path(job["source_url"]).resolve(strict=True)
                if not source_path.is_file(): raise RuntimeError("Локальная запись отсутствует")
                _, probe = find_ffmpeg_pair()
                if not probe: raise RuntimeError("Для локального видео необходим FFprobe")
                result = subprocess.run([probe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(source_path)],
                                        capture_output=True, timeout=30, check=True, creationflags=self._creation_flags())
                metadata = json.loads(result.stdout)
                video = next((stream for stream in metadata["streams"] if stream.get("codec_type")=="video"),None)
                if not video: raise RuntimeError("В файле нет видеодорожки")
                info = dict(duration=metadata["format"].get("duration"),width=video.get("width"),height=video.get("height"),
                            has_audio=any(stream.get("codec_type")=="audio" for stream in metadata["streams"]))
            else:
                source_path, info = self._download(database, job, source_dir, ffmpeg, other_temp_bytes)
            duration = float(info.get("duration") or 0)
            if duration <= 0:
                raise RuntimeError("Не удалось определить длительность исходного видео.")
            actual_temp_bytes = sum(
                path.stat().st_size for path in temp_root.rglob("*") if path.is_file()
            )
            if actual_temp_bytes > temp_limit:
                raise RuntimeError(
                    f"Временные файлы заняли {actual_temp_bytes / 1024**3:.1f} ГБ при лимите "
                    f"{self.config.get('max_temp_gb', 40)} ГБ. Освободи место в настройках/папке temp."
                )

            # Cache only successful stages, invalidate if source or settings changed.
            model_name = str(job.get("whisper_model") or "base")
            stat=source_path.stat()
            fingerprint=[str(source_path.resolve()),stat.st_size,stat.st_mtime_ns,model_name,"words_v1"]
            cache=source_dir/"transcript.json"
            transcript_segments=None
            try:
                cached=json.loads(cache.read_text(encoding="utf-8"))
                if cached["fingerprint"]==fingerprint: transcript_segments=cached["segments"]
            except (OSError,ValueError,KeyError,TypeError): pass
            audio_path=source_dir/"audio_16k.wav"
            if transcript_segments is None or not audio_path.exists():
                self._set_progress(database,36,"Извлечение аудио · 16 кГц")
                if info.get("has_audio") is False:
                    self._run_ffmpeg([ffmpeg,"-v","error","-y","-f","lavfi","-i","anullsrc=r=16000:cl=mono","-t",str(duration),"-c:a","pcm_s16le",str(audio_path)],"создание пустой дорожки")
                    transcript_segments=[]
                else:
                    self._extract_audio(ffmpeg,source_path,audio_path)
                    transcript_segments=self._transcribe(database,audio_path,model_name)
                cache_tmp=cache.with_suffix(".tmp")
                cache_tmp.write_text(json.dumps(dict(fingerprint=fingerprint,segments=transcript_segments),ensure_ascii=False),encoding="utf-8")
                cache_tmp.replace(cache)
            else:
                self._set_progress(database,66,"Распознавание восстановлено из кеша")
            actual_temp_bytes=sum(p.stat().st_size for p in temp_root.rglob("*") if p.is_file())
            if actual_temp_bytes>temp_limit: raise RuntimeError("После извлечения звука превышен лимит временных файлов")
            gc.collect()
            rms_by_second,audio_duration=read_second_rms(audio_path)
            actual_duration=min(duration,audio_duration or duration)
            mode=self.config.get("analysis_mode","smart")
            count=int(job["clip_count"]); window=int(job["clip_duration"])
            # Persist candidate choices across retries, even if feedback changes.
            plan=source_dir/"candidates.json"
            candidates=None
            plan_key=[fingerprint,count,window,job.get("moment_type"),job.get("hint_times"),job.get("streamer_profile_id")]
            try:
                cached=json.loads(plan.read_text(encoding="utf-8"))
                if cached["key"]==plan_key and cached["candidates"]: candidates=[ClipCandidate(**c) for c in cached["candidates"]]
            except (OSError,ValueError,KeyError,TypeError): pass
            if candidates is None:
                visual=None
                profile=database.fetch_one("SELECT notes FROM streamer_profiles WHERE id=?",(job.get("streamer_profile_id",""),)) or {}
                moment_type=job.get("moment_type","all")
                forced=forced_candidates(json.loads(job.get("hint_times") or "[]"),actual_duration,window,transcript_segments,count)
                if mode!="fast":
                    self._set_progress(database,67,"Анализ экрана · движение и смены сцен")
                    try:
                        last_visual_update=0.
                        def report_visual(seconds):
                            nonlocal last_visual_update
                            if monotonic()-last_visual_update>5:
                                last_visual_update=monotonic()
                                percent=min(100,int(100*seconds/max(1,actual_duration)))
                                self._set_progress(database,67,f"Анализ экрана · {percent}%")
                        visual=scan_visual(ffmpeg,source_path,self._check_cancelled,report_visual,interval=1 if mode=="deep" else 2)
                    except Exception:
                        self._check_cancelled(); logger.exception("Visual scan failed")
                        self._set_progress(database,68,"Анализ экрана недоступен · продолжаем по звуку")
                all_candidates=proposals(rms_by_second,actual_duration,transcript_segments,window,visual)
                shortlist=pool_candidates(all_candidates,count)
                analyzed=0
                if mode!="fast" and shortlist:
                    try:
                        with LocalAI(self.config.get("vision_model","qwen2.5vl:3b"),self._check_cancelled,
                                     lambda msg:self._set_progress(database,69,msg)) as ai:
                            analyzed=analyze_pool(shortlist,ai,ffmpeg,source_path,transcript_segments,actual_duration,window,
                                self._check_cancelled,lambda i,n:self._set_progress(database,70+int(9*i/n),f"AI изучает кадры и диалог · {i}/{n}"),
                                profile.get("notes",""),moment_type)
                        logger.info("VLM analyzed %s/%s proposals",analyzed,len(shortlist))
                        if analyzed==0: self._set_progress(database,79,"AI не ответил · резервный анализ")
                    except Exception:
                        self._check_cancelled(); logger.exception("Local AI unavailable; see ollama.log")
                        self._set_progress(database,79,"Локальная AI недоступна · резервный отбор (логи)")
                # Prioritize actual semantic results; only supplement when necessary.
                state=train_if_needed(database) if self.config.get("personal_ranking",True) else {}
                rank=predictor(state)
                # Explicit hints get measured features, but are not automatically labeled.
                for c in forced:
                    if all_candidates:
                        near=min(all_candidates,key=lambda item:abs(item.start_sec-c.start_sec))
                        c.features={k:v for k,v in near.features.items() if k not in {"semantic_score","semantic_visual","semantic_available","category","reason","ai_title","cover_time","cover_prompt"}}
                        c.features["manual"]=1
                for c in all_candidates:
                    c.features["analysis_mode"]=mode
                if analyzed:
                    eligible=[c for c in shortlist if c.features.get("semantic_available") and c.features.get("category")!="boring" and c.features.get("semantic_score",0)>=.35]
                else:
                    eligible=all_candidates
                candidates=forced+select(eligible,count-len(forced),rank,moment_type,exclude=forced)
                plan_tmp=plan.with_suffix(".tmp")
                plan_tmp.write_text(json.dumps(dict(key=plan_key,candidates=[c.to_dict() for c in candidates]),ensure_ascii=False),encoding="utf-8")
                plan_tmp.replace(plan)
            if not candidates:
                raise RuntimeError("Не найдено достаточно интересных моментов. Попробуй другой режим, запись или добавь таймкоды вручную.")

            clip_service = ClipService(database)
            created_count = 0
            for index, candidate in enumerate(candidates, start=1):
                self._check_cancelled()
                clip_duration = candidate.end_sec - candidate.start_sec
                timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
                # Deterministic IDs make a recovered/retried job update, not duplicate, its clips.
                clip_id = f"{self.job_id}_{index:02d}"
                title = candidate.features.get("ai_title") or title_from_transcript(candidate.transcript, index, candidate.start_sec)
                safe_name = f"{self.job_id[:8]}_clip_{index:02d}.mp4"
                output_path = output_root / safe_name
                self._set_progress(
                    database,
                    80 + int((index - 1) / max(1, len(candidates)) * 18),
                    f"Монтаж клипа {index}/{len(candidates)}",
                )
                existing=clip_service.get_clip(clip_id)
                if existing and Path(existing["file_path"]).is_file() and abs(existing["start_sec"]-candidate.start_sec)<.01 and abs(existing["end_sec"]-candidate.end_sec)<.01:
                    created_count+=1
                    continue
                # Protect prior ratings when a retry changes boundaries.
                if existing:
                    suffix=hashlib.sha256(f"{candidate.start_sec}:{candidate.end_sec}".encode()).hexdigest()[:10]
                    clip_id=f"{clip_id}_{suffix}"
                    output_path=output_root/f"{self.job_id[:8]}_clip_{index:02d}_{suffix}.mp4"
                    alternative=clip_service.get_clip(clip_id)
                    if alternative and Path(alternative["file_path"]).is_file():
                        created_count+=1
                        continue
                self._render_clip(
                    ffmpeg, source_path, output_path, candidate.start_sec, clip_duration,
                    str(job["aspect_ratio"]), str(job["quality"]),
                    int(info.get("width") or 0), int(info.get("height") or 0),
                    transcript_segments, source_dir,
                )
                clip_record = {
                    "id": clip_id,
                    "job_id": self.job_id,
                    "file_path": str(output_path),
                    "title": title,
                    "start_sec": candidate.start_sec,
                    "end_sec": candidate.end_sec,
                    "duration": clip_duration,
                    "score": candidate.score,
                    "transcript": candidate.transcript,
                    "features": candidate.features,
                    "created_at": timestamp,
                }
                clip_service.add_clip(clip_record)
                self.clip_created.emit(clip_record)
                created_count += 1

            kept_source_path: str | None = None
            if bool(job.get("keep_source")) and job["source"] != "local":
                SOURCES_DIR.mkdir(parents=True, exist_ok=True)
                source_target_dir = SOURCES_DIR / self.job_id
                source_target_dir.mkdir(parents=True, exist_ok=True)
                source_target = source_target_dir / source_path.name
                shutil.move(str(source_path), str(source_target))
                kept_source_path = str(source_target)
            JobService(database).complete_job(self.job_id, kept_source_path)
            shutil.rmtree(source_dir, ignore_errors=True)
            self.progress_changed.emit(self.job_id, 100, "Готово")
            self.completed.emit(self.job_id, created_count)
        except ProcessingCancelled:
            if database is not None:
                now = datetime.now().astimezone().isoformat(timespec="seconds")
                database.execute(
                    "UPDATE jobs SET status='cancelled', stage='Остановлено пользователем', updated_at=? WHERE id=?",
                    (now, self.job_id),
                )
            self.cancelled.emit(self.job_id)
        except Exception as exc:
            if self.cancel_event.is_set():
                logger.info("Clip processing cancellation requested for job %s", self.job_id)
                if database is not None:
                    now = datetime.now().astimezone().isoformat(timespec="seconds")
                    database.execute(
                        "UPDATE jobs SET status='cancelled', stage='Остановлено пользователем', updated_at=? WHERE id=?",
                        (now, self.job_id),
                    )
                self.cancelled.emit(self.job_id)
            else:
                logger.exception("Clip processing failed for job %s", self.job_id)
                if database is not None:
                    JobService(database).fail_job(self.job_id, str(exc))
                self.failed.emit(self.job_id, str(exc))
