from __future__ import annotations

import logging
import json
import gc
import hashlib
import os
import shutil
import subprocess
from ..runtime_processes import runtime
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
from .highlights import GAME_PROFILES, pause_cuts, kept_intervals, audience_potential, laughter_signal
from .audio_events import detect_audio_events
from .local_ai import LocalAI
from .subtitles import write_ass
from ..services.learning import train_if_needed, predictor
from .whisper_audio import transcribe_chunks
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
        self.pause_requested = False
        self.started_at = monotonic()
        self.stage_eta = None

    def cancel(self) -> None:
        self.cancel_event.set()

    def pause(self):
        self.pause_requested=True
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
        download_meta=source_dir/"download_info.json"
        try:
            saved=json.loads(download_meta.read_text(encoding="utf-8"))
            path=(source_dir/saved["name"]).resolve()
            if path.parent==source_dir.resolve() and path.is_file() and path.stat().st_size==saved["size"] and saved["url"]==job["source_url"]:
                self._set_progress(database,34,"Исходник восстановлен из кеша")
                return path,saved["info"]
        except (OSError,ValueError,TypeError,KeyError): pass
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
                            f"Скачивание исходника · {percent}% · {float(data.get('speed') or 0)/1024**2:.1f} МБ/с · осталось этапу {int(data.get('eta') or 0)//60} мин",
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
        download_info={key:info.get(key) for key in ("duration","width","height","has_audio")}
        download_info["has_audio"]=info.get("acodec")!="none" if info.get("acodec") else True
        tmp=download_meta.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(name=source_path.name,size=source_path.stat().st_size,url=job["source_url"],info=download_info)),encoding="utf-8")
        tmp.replace(download_meta)
        return source_path, download_info

    def _run_ffmpeg(self, command: list[str], stage: str, cwd=None) -> None:
        process = runtime.popen(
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

    def _transcribe(self, database: Database, wav_path: Path, model_name: str, fingerprint=None) -> list[dict]:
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
            self._set_progress(database, 47, "Распознавание речи · русский/автоопределение")
            logger.info("Whisper input: FFmpeg PCM16 -> NumPy float32 (no PyAV decoding)")
            last_update=0.
            first_position=None
            began=monotonic()
            def report(position,total):
                nonlocal last_update,first_position,began
                if first_position is None: first_position=position; began=monotonic()
                now=monotonic()
                if now-last_update<2 and position<total: return
                percent=min(100,max(0,int(position/max(1,total)*100)))
                elapsed=now-began
                eta=(total-position)*elapsed/max(1,position-first_position) if position-first_position>10 and elapsed>3 else None
                text=f"Распознавание речи · {percent}% · {device.upper()}"
                if eta is not None: text+=f" · осталось этапу ~{round(eta/60)} мин"
                self._set_progress(database,47+int(19*percent/100),text)
                last_update=now
            try:
                self._check_cancelled()
                return transcribe_chunks(model,wav_path,wav_path.parent/"whisper_checkpoint.json",
                    [fingerprint,model_name,"chunks_v1"],self._check_cancelled,report)
            finally:
                # CTranslate2 owns native CPU/GPU allocations. In particular,
                # a CUDA failure's traceback can otherwise keep the model alive.
                try:
                    native = getattr(model, "model", None)
                    unload = getattr(native, "unload_model", None)
                    if callable(unload): unload()
                except Exception:
                    logger.debug("Whisper model unload failed", exc_info=True)
                del model
                gc.collect()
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
                self.config.get("avatar_rect", DEFAULT_RECT), self.config.get("avatar_height", 30), self.config.get("content_rect"),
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

    def _remove_pauses(self, ffmpeg, source, output, duration, cuts, has_audio):
        intervals=kept_intervals(duration,cuts)
        graph=[]; labels=[]
        for i,(a,b) in enumerate(intervals):
            graph.append(f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]")
            labels.append(f"[v{i}]")
            if has_audio:
                graph.append(f"[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{i}]")
                labels.append(f"[a{i}]")
        graph.append("".join(labels)+f"concat=n={len(intervals)}:v=1:a={int(bool(has_audio))}[vout]"+("[aout]" if has_audio else ""))
        tmp=output.with_name(output.stem+".partial.mp4")
        command=[ffmpeg,"-v","error","-y","-i",str(source),"-filter_complex_threads","2","-filter_complex",";".join(graph),"-map","[vout]"]
        if has_audio: command+=["-map","[aout]","-c:a","aac","-b:a","160k"]
        command+=["-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-movflags","+faststart",str(tmp)]
        try:
            self._run_ffmpeg(command,"удаление тихих пауз")
            if not tmp.is_file() or tmp.stat().st_size<10000: raise RuntimeError("Не удалось удалить паузы")
            tmp.replace(output)
        finally: tmp.unlink(missing_ok=True)

    def run(self) -> None:
        database: Database | None = None
        source_dir: Path | None = None
        try:
            database = Database()
            job = database.fetch_one("SELECT * FROM jobs WHERE id=?", (self.job_id,))
            if not job:
                raise RuntimeError("Задание не найдено в базе данных.")
            from ..services.channel_profiles import apply_job_snapshot
            self.config=apply_job_snapshot(self.config,job)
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
                    marker=source_dir/"audio_fingerprint.json"
                    try: audio_ok=audio_path.is_file() and json.loads(marker.read_text(encoding="utf-8"))==fingerprint
                    except (OSError,ValueError): audio_ok=False
                    if not audio_ok:
                        self._extract_audio(ffmpeg,source_path,audio_path)
                        marker.write_text(json.dumps(fingerprint),encoding="utf-8")
                    transcript_segments=self._transcribe(database,audio_path,model_name,fingerprint)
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
            editor_prompt=job.get("editor_prompt","")
            game_profile=GAME_PROFILES.get(job.get("game_profile",""),GAME_PROFILES[""])[1]
            mode=self.config.get("analysis_mode","smart")
            if (editor_prompt or game_profile) and mode=="fast": mode="smart"
            count=int(job["clip_count"]); window=int(job["clip_duration"])
            # Persist candidate choices across retries, even if feedback changes.
            plan=source_dir/"candidates.json"
            candidates=None
            previous=[]
            plan_key=[fingerprint,count,window,job.get("moment_type"),job.get("hint_times"),job.get("streamer_profile_id"),editor_prompt,game_profile,mode,self.config.get("vision_model"),bool(job.get("trim_pauses")),bool(self.config.get("yamnet_enabled",True)),"v040"]
            if job.get("profile_settings_json") not in (None,"{}",""): plan_key += [job.get("profile_notes",""),bool(self.config.get("personal_ranking",True))]
            try:
                cached=json.loads(plan.read_text(encoding="utf-8"))
                if cached["key"]==plan_key and cached["candidates"]: candidates=[ClipCandidate(**c) for c in cached["candidates"]]
            except (OSError,ValueError,KeyError,TypeError): pass
            if candidates is None:
                visual=None
                profile={"notes":job.get("profile_notes","")}
                moment_type=job.get("moment_type","all")
                forced=forced_candidates(json.loads(job.get("hint_times") or "[]"),actual_duration,window,transcript_segments,count)
                if mode!="fast" or job.get("trim_pauses"):
                    self._set_progress(database,67,"Анализ экрана · движение и смены сцен")
                    try:
                        last_visual_update=0.
                        def report_visual(seconds):
                            nonlocal last_visual_update
                            if monotonic()-last_visual_update>5:
                                last_visual_update=monotonic()
                                percent=min(100,int(100*seconds/max(1,actual_duration)))
                                self._set_progress(database,67,f"Анализ экрана · {percent}%")
                        scan_cache=source_dir/"visual.json"
                        scan_key=[fingerprint,mode]
                        try:
                            data=json.loads(scan_cache.read_text(encoding="utf-8"))
                            if data["key"]==scan_key: visual=data["visual"]
                        except (OSError,ValueError,TypeError,KeyError): pass
                        if visual is None:
                            visual=scan_visual(ffmpeg,source_path,self._check_cancelled,report_visual,interval=1 if mode=="deep" else 2)
                            tmp=scan_cache.with_suffix(".tmp")
                            tmp.write_text(json.dumps(dict(key=scan_key,visual=visual)),encoding="utf-8"); tmp.replace(scan_cache)
                    except Exception:
                        self._check_cancelled(); logger.exception("Visual scan failed")
                        self._set_progress(database,68,"Анализ экрана недоступен · продолжаем по звуку")
                self._set_progress(database,68,"Аудио · поиск вероятного смеха")
                audio_cache=source_dir/"audio_events.json"
                event_key=[fingerprint,"yamnet-v1",bool(self.config.get("yamnet_enabled",True))]
                try:
                    data=json.loads(audio_cache.read_text(encoding="utf-8"))
                    if data["key"]!=event_key: raise ValueError("stale")
                    laughs,shouts,audio_model=data["laughs"],data["shouts"],data["model"]
                except (OSError,ValueError,TypeError,KeyError):
                    last_event=0.
                    def report_events(msg):
                        nonlocal last_event
                        if monotonic()-last_event>2 or "Загрузка" in msg or "недоступна" in msg:
                            last_event=monotonic(); self._set_progress(database,68,msg)
                    if self.config.get("yamnet_enabled",True):
                        laughs,shouts,audio_model=detect_audio_events(audio_path,MODELS_DIR,self._check_cancelled,report_events)
                    else:
                        laughs,shouts,audio_model=laughter_signal(audio_path,self._check_cancelled),[],"heuristic"
                    if audio_model=="yamnet":
                        tmp=audio_cache.with_suffix(".tmp")
                        tmp.write_text(json.dumps(dict(key=event_key,laughs=laughs,shouts=shouts,model=audio_model)),encoding="utf-8"); tmp.replace(audio_cache)
                all_candidates=proposals(rms_by_second,actual_duration,transcript_segments,window,visual,laughs,editor_prompt,shouts,audio_model)
                shortlist=pool_candidates(all_candidates,count,editor_prompt)
                analyzed=0
                ai_cache=source_dir/"ai_pool.json"
                try:
                    data=json.loads(ai_cache.read_text(encoding="utf-8"))
                    if data["key"]==plan_key: shortlist=[ClipCandidate(**c) for c in data["candidates"]]
                except (OSError,ValueError,TypeError,KeyError): pass
                def save_ai_pool(pool):
                    tmp=ai_cache.with_suffix(".tmp")
                    tmp.write_text(json.dumps(dict(key=plan_key,candidates=[c.to_dict() for c in pool]),ensure_ascii=False),encoding="utf-8"); tmp.replace(ai_cache)
                if mode!="fast" and shortlist:
                    analyzed=sum(bool(c.features.get("semantic_available")) for c in shortlist)
                    try:
                        with LocalAI(self.config.get("vision_model","qwen2.5vl:3b"),self._check_cancelled,
                                     lambda msg:self._set_progress(database,69,msg)) as ai:
                            analyzed=analyze_pool(shortlist,ai,ffmpeg,source_path,transcript_segments,actual_duration,window,
                                self._check_cancelled,lambda i,n:self._set_progress(database,70+int(9*i/n),f"AI изучает кадры и диалог · {i}/{n}"),
                                profile.get("notes",""),moment_type,editor_prompt,game_profile,save_ai_pool)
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
                if editor_prompt and shortlist and not analyzed:
                    raise RuntimeError("Поиск по промпту требует доступной локальной Qwen. Проверь журнал Ollama или убери промпт.")
                if editor_prompt:
                    eligible=[c for c in shortlist if c.features.get("semantic_available") and c.features.get("query_match",0)>=.65]
                elif analyzed:
                    eligible=[c for c in shortlist if c.features.get("semantic_available") and c.features.get("category")!="boring" and c.features.get("semantic_score",0)>=.35]
                else:
                    eligible=all_candidates
                old=database.fetch_all("""SELECT clips.start_sec,clips.end_sec,clips.transcript,clips.file_path FROM clips JOIN jobs ON clips.job_id=jobs.id
                    WHERE jobs.source_url=? AND jobs.aspect_ratio=? AND jobs.streamer_profile_id=? AND jobs.id!=? AND jobs.status='completed'""",(job["source_url"],job["aspect_ratio"],job.get("streamer_profile_id",""),self.job_id))
                previous=[ClipCandidate(r["start_sec"],r["end_sec"],0,r["transcript"],{}) for r in old if Path(r["file_path"]).is_file()]
                candidates=forced+select(eligible,count-len(forced),rank,moment_type,exclude=forced,editor_prompt=editor_prompt,history=previous)
                for c in candidates:
                    c.features["audience_potential"]=audience_potential(c.features)
                    if job.get("trim_pauses"):
                        c.features["pause_cuts"]=pause_cuts(c.start_sec,c.end_sec,rms_by_second,transcript_segments,visual)
                plan_tmp=plan.with_suffix(".tmp")
                plan_tmp.write_text(json.dumps(dict(key=plan_key,candidates=[c.to_dict() for c in candidates]),ensure_ascii=False),encoding="utf-8")
                plan_tmp.replace(plan)
            if not candidates and (editor_prompt or previous):
                kept_source_path=None
                if bool(job.get("keep_source")) and job["source"]!="local":
                    dest=SOURCES_DIR/self.job_id/source_path.name; dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.move(str(source_path),str(dest)); kept_source_path=str(dest)
                JobService(database).complete_job(self.job_id,kept_source_path)
                shutil.rmtree(source_dir,ignore_errors=True)
                self.progress_changed.emit(self.job_id,100,"Готово · подходящих новых моментов нет")
                self.completed.emit(self.job_id,0)
                return
            if not candidates:
                raise RuntimeError("Не найдено достаточно интересных моментов. Попробуй другой режим, запись или добавь таймкоды вручную.")

            # Resolve the overlay once for this VOD, not for each clip.
            portrait_kind=self.config.get("portrait_preset","custom")
            portrait_status=""
            if job["aspect_ratio"]=="9:16" and portrait_kind in ("vtuber","webcam"):
                from ..services.channel_profiles import ChannelProfileService
                from .portrait_detection import locate_portrait
                from .vertical_layout import validated_rect
                profiles=ChannelProfileService(database)
                profile_id=job.get("streamer_profile_id","")
                detection_file=source_dir/"portrait_layout.json"
                detection_key=[fingerprint,portrait_kind,self.config.get("vision_model"),"portrait-v1"]
                rect=None
                try:
                    cached=json.loads(detection_file.read_text(encoding="utf-8"))
                    if cached["key"]==detection_key: rect=list(validated_rect(cached["rect"]))
                except (OSError,ValueError,KeyError,TypeError): pass
                if rect is None:
                    self._set_progress(database,79,"AI: поиск аватара / веб-камеры")
                    try:
                        reference=profiles.reference(profile_id,portrait_kind)
                        times=[max(0,min(duration-.05,duration*f)) for f in (.2,.5,.8)]
                        with LocalAI(self.config.get("vision_model","qwen2.5vl:3b"),self._check_cancelled,
                                     lambda stage:self._set_progress(database,79,stage)) as ai:
                            rect,new_reference=locate_portrait(ai,ffmpeg,source_path,times,portrait_kind,reference,self._check_cancelled)
                        if rect is not None:
                            tmp=detection_file.with_suffix(".tmp")
                            tmp.write_text(json.dumps({"key":detection_key,"rect":rect}),encoding="utf-8")
                            tmp.replace(detection_file)
                            if new_reference: profiles.remember_reference(profile_id,portrait_kind,new_reference)
                    except ProcessingCancelled: raise
                    except Exception:
                        self._check_cancelled()
                        logger.exception("Автопоиск области не удался; используется центр кадра")
                if rect is not None:
                    self.config.update(vertical_layout_mode="panel",avatar_rect=rect,content_rect=[0,0,100,100],avatar_height=37 if portrait_kind=="vtuber" else 30)
                    portrait_status="AI: область найдена"
                else:
                    self.config.update(vertical_layout_mode="center",content_rect=[0,0,100,100])
                    portrait_status="AI: область не подтверждена, монтаж по центру"
                    logger.warning(portrait_status)
                self._set_progress(database,79,portrait_status)

            clip_service = ClipService(database)
            created_count = 0
            render_started=monotonic()
            rendered_count=0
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
                    f"Монтаж клипа {index}/{len(candidates)}"+(f" · осталось ~{round((monotonic()-render_started)/rendered_count*(len(candidates)-index+1)/60)} мин" if rendered_count else ""),
                )
                cuts=candidate.features.get("pause_cuts",[])
                render_key=hashlib.sha256(json.dumps([job["quality"],job["aspect_ratio"],cuts,self.config.get("subtitles"),self.config.get("avatar_rect"),self.config.get("avatar_height"),self.config.get("vertical_layout_mode")]+([self.config["content_rect"]] if self.config.get("content_rect",[0,0,100,100])!=[0,0,100,100] else []),sort_keys=True).encode()).hexdigest()[:12]
                candidate.features["render_key"]=render_key
                if portrait_status: candidate.features["portrait_status"]=portrait_status
                existing=clip_service.get_clip(clip_id)
                if existing and Path(existing["file_path"]).is_file() and abs(existing["start_sec"]-candidate.start_sec)<.01 and abs(existing["end_sec"]-candidate.end_sec)<.01 and json.loads(existing.get("features_json") or "{}").get("render_key")==render_key:
                    created_count+=1
                    continue
                # Protect prior ratings when a retry changes boundaries.
                if existing:
                    suffix=hashlib.sha256(f"{candidate.start_sec}:{candidate.end_sec}:{render_key}".encode()).hexdigest()[:10]
                    clip_id=f"{clip_id}_{suffix}"
                    output_path=output_root/f"{self.job_id[:8]}_clip_{index:02d}_{suffix}.mp4"
                    alternative=clip_service.get_clip(clip_id)
                    if alternative and Path(alternative["file_path"]).is_file():
                        created_count+=1
                        continue
                render_target=source_dir/(output_path.stem+".uncut.mp4") if cuts else output_path
                self._render_clip(
                    ffmpeg, source_path, render_target, candidate.start_sec, clip_duration,
                    str(job["aspect_ratio"]), str(job["quality"]),
                    int(info.get("width") or 0), int(info.get("height") or 0),
                    transcript_segments, source_dir,
                )
                if cuts:
                    try:
                        self._remove_pauses(ffmpeg,render_target,output_path,clip_duration,cuts,info.get("has_audio",True))
                        clip_duration-=sum(b-a for a,b in cuts)
                    finally:
                        render_target.unlink(missing_ok=True)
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
                rendered_count+=1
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
            if portrait_status: database.execute("UPDATE jobs SET stage=? WHERE id=?",("Готово · "+portrait_status,self.job_id))
            self.progress_changed.emit(self.job_id, 100, "Готово"+(" · "+portrait_status if portrait_status else ""))
            self.completed.emit(self.job_id, created_count)
        except ProcessingCancelled:
            if database is not None:
                now = datetime.now().astimezone().isoformat(timespec="seconds")
                database.execute(
                    "UPDATE jobs SET status=?, stage=?, updated_at=? WHERE id=?",
                    ("paused" if self.pause_requested else "cancelled","Пауза · прогресс сохранён" if self.pause_requested else "Остановлено пользователем",now,self.job_id),
                )
            self.cancelled.emit(self.job_id)
        except Exception as exc:
            if self.cancel_event.is_set():
                logger.info("Clip processing cancellation requested for job %s", self.job_id)
                if database is not None:
                    now = datetime.now().astimezone().isoformat(timespec="seconds")
                    database.execute(
                        "UPDATE jobs SET status=?, stage=?, updated_at=? WHERE id=?",
                        ("paused" if self.pause_requested else "cancelled","Пауза · прогресс сохранён" if self.pause_requested else "Остановлено пользователем",now,self.job_id),
                    )
                self.cancelled.emit(self.job_id)
            else:
                logger.exception("Clip processing failed for job %s", self.job_id)
                if database is not None:
                    JobService(database).fail_job(self.job_id, str(exc))
                self.failed.emit(self.job_id, str(exc))
