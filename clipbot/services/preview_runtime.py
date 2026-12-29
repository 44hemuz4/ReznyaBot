"""Private, on-demand ComfyUI runtime for local SDXL generation on Windows.

The application owns the subprocess it starts; no external ComfyUI instance
is contacted or stopped. All model inference uses a loopback-only server.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib import error, parse, request
from uuid import uuid4

from ..paths import MODELS_DIR, LOG_DIR
from ..runtime_tools import find_ffmpeg_pair
from .preview_prompt import NEGATIVE

log = logging.getLogger(__name__)
RUNTIME_DIR = MODELS_DIR / "preview_runtime"
PORTABLE_DIR = RUNTIME_DIR / "ComfyUI_windows_portable"
MODEL_NAME = "sd_xl_base_1.0.safetensors"
MODEL_RELATIVE = Path("ComfyUI/models/checkpoints") / MODEL_NAME
RUNTIME_URL = "https://github.com/Comfy-Org/ComfyUI/releases/download/v0.49.0/ComfyUI_windows_portable_nvidia.7z"
RUNTIME_SHA256 = "e9b0c0ca2cb171082f814489e106e377aaa20034aa3a9acb3ffd32667e95405d"
MODEL_URL = "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors"
MODEL_SHA256 = "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b"
FORMATS = {"16:9": (1024, 576), "9:16": (576, 1024)}
HIGH_FORMATS = {"16:9": (1280, 720), "9:16": (720, 1280)}
MODELS = {
    "base": (MODEL_NAME, MODEL_URL, MODEL_SHA256),
    "juggernaut": (
        "Juggernaut-XL_v9_RunDiffusionPhoto_v2.safetensors",
        "https://huggingface.co/RunDiffusion/Juggernaut-XL-v9/resolve/e5bdb43736462585b2f05d1d97a0527c84c5a147/Juggernaut-XL_v9_RunDiffusionPhoto_v2.safetensors",
        "c9e3e68f89b8e38689e1097d4be4573cf308de4e3fd044c64ca697bdb4aa8bca",
    ),
}
GIB = 1024 ** 3
LOCAL_HTTP = request.build_opener(request.ProxyHandler({}))


class PreviewCancelled(RuntimeError):
    pass


def check_cancel(cancel):
    if cancel():
        raise PreviewCancelled("Генерация остановлена. Загруженные компоненты сохранены.")


def portable_ready(root: Path) -> bool:
    return all((root / p).is_file() for p in ("python_embeded/python.exe", "ComfyUI/main.py"))


def model_ready(root: Path, model="base") -> bool:
    name, _, sha = MODELS[model]
    p = root / MODEL_RELATIVE.parent / name
    try:
        stat = p.stat()
        marker = json.loads(p.with_suffix(".verified.json").read_text(encoding="utf-8"))
        return p.is_file() and marker == {"sha256": sha, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    except (OSError, ValueError):
        return False


def record_model_verified(path: Path, sha=MODEL_SHA256):
    stat = path.stat()
    marker = path.with_suffix(".verified.json")
    temporary = marker.with_suffix(".tmp")
    temporary.write_text(json.dumps({"sha256": sha, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}), encoding="utf-8")
    temporary.replace(marker)


def installation_needed(root: Path = PORTABLE_DIR, model="base") -> bool:
    return not (portable_ready(root) and model_ready(root, model))


def digest(path: Path, cancel) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            check_cancel(cancel)
            sha.update(chunk)
    return sha.hexdigest()


def verified_download(url, dest: Path, expected_sha, label, progress, cancel):
    """Resume interrupted downloads where supported; never execute partial bytes."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if dest.exists():
        progress(f"Проверка {label}…", -1)
        if digest(dest, cancel) == expected_sha:
            return
        dest.unlink()
    for attempt in range(3):
        check_cancel(cancel)
        offset = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": "ReznyaBot/0.2.15", "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            try:
                response = request.urlopen(request.Request(url, headers=headers), timeout=30)
            except error.HTTPError as exc:
                if exc.code != 416 or not offset:
                    raise
                progress(f"Проверка {label}…", -1)
                if digest(part, cancel) == expected_sha:
                    part.replace(dest)
                    return
                part.unlink()
                continue
            with response:
                resumed = offset > 0 and response.status == 206
                if resumed:
                    range_value = response.headers.get("Content-Range", "")
                    if not range_value.startswith(f"bytes {offset}-"):
                        raise RuntimeError("Сервер вернул неверный диапазон скачивания.")
                else:
                    offset = 0
                remaining = int(response.headers.get("Content-Length") or 0)
                total = offset + remaining if remaining else 0
                current = offset
                last_report = 0.0
                with part.open("ab" if resumed else "wb") as out:
                    while True:
                        check_cancel(cancel)
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        current += len(chunk)
                        if time.monotonic() - last_report >= 0.6:
                            pct = min(100, int(current * 100 / total)) if total else -1
                            progress(f"{label}: {current / GIB:.2f} ГБ" +
                                     (f" / {total / GIB:.2f} ГБ" if total else ""), pct)
                            last_report = time.monotonic()
                if total and current != total:
                    raise OSError("Скачивание прервалось.")
            progress(f"Проверка SHA-256: {label}…", -1)
            if digest(part, cancel) != expected_sha:
                part.unlink()
                raise RuntimeError(f"Контрольная сумма {label} не совпала. Повтори загрузку.")
            part.replace(dest)
            return
        except PreviewCancelled:
            raise
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 2:
                raise RuntimeError(f"Не удалось скачать {label}: {exc}. Проверь интернет и повтори.") from exc
            progress(f"Соединение прервалось, повтор {attempt + 2}/3…", -1)
            for _ in range(10):
                check_cancel(cancel)
                time.sleep(0.2)
    raise RuntimeError(f"Не удалось проверить {label}.")


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def extract_portable(archive: Path, target: Path, logfile: Path, progress, cancel):
    tar = shutil.which("tar.exe")
    if not tar:
        raise RuntimeError("Не найден tar.exe Windows. Обнови Windows 11 и повтори.")
    progress("Распаковка ComfyUI (несколько минут)…", -1)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="extract_", dir=target.parent) as stage:
        with logfile.open("ab") as log_file:
            process = subprocess.Popen([tar, "-xf", str(archive), "-C", stage],
                                       stdout=log_file, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                while process.poll() is None:
                    check_cancel(cancel)
                    time.sleep(0.25)
                if process.returncode:
                    raise RuntimeError("Ошибка распаковки ComfyUI. См. logs/preview_runtime.log.")
            finally:
                stop_process(process)
        check_cancel(cancel)
        extracted = Path(stage) / "ComfyUI_windows_portable"
        if not portable_ready(extracted):
            raise RuntimeError("Архив ComfyUI имеет неожиданную структуру.")
        if target.exists():
            # Never recursively delete an unknown pre-existing install.
            raise RuntimeError(f"Неполная папка ComfyUI: {target}. Переименуй её и повтори.")
        extracted.rename(target)


def ensure_runtime(root: Path, logfile: Path, progress, cancel, model="base"):
    if os.name != "nt":
        raise RuntimeError("Встроенный генератор рассчитан на Windows 11 и NVIDIA.")
    root.parent.mkdir(parents=True, exist_ok=True)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    if not portable_ready(root):
        if root.exists():
            raise RuntimeError(f"Неполная папка ComfyUI: {root}. Переименуй её и повтори.")
        if shutil.disk_usage(root.parent).free < 24 * GIB:
            raise RuntimeError("Для первой установки ComfyUI и SDXL нужно не менее 24 ГиБ свободного места.")
        archive = root.parent / "comfyui-nvidia-v0.49.0.7z"
        verified_download(RUNTIME_URL, archive, RUNTIME_SHA256, "ComfyUI", progress, cancel)
        extract_portable(archive, root, logfile, progress, cancel)
        archive.unlink()
    if not model_ready(root, model):
        if shutil.disk_usage(root).free < 9 * GIB:
            raise RuntimeError("Для скачивания модели нужно не менее 9 ГиБ свободного места.")
        name, url, sha = MODELS[model]
        path = root / MODEL_RELATIVE.parent / name
        verified_download(url, path, sha, name, progress, cancel)
        record_model_verified(path, sha)
    check_cancel(cancel)


def workflow(prompt: str, ratio: str, seed: int, *, quality="standard", model="base",
             reference_name=None, denoise=0.55) -> dict:
    if ratio not in FORMATS or quality not in ("standard", "high") or model not in MODELS:
        raise ValueError("Неизвестный формат, модель или качество превью.")
    if not prompt.strip():
        raise ValueError("Введи промпт.")
    if not 0.15 <= denoise <= 0.9:
        raise ValueError("Сила перерисовки должна быть 15–90%.")
    width, height = (HIGH_FORMATS if quality == "high" else FORMATS)[ratio]
    graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": MODELS[model][0]}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 32 if quality=="high" else 26, "cfg": 6, "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1, "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "ReznyaBot", "images": ["6", 0]}},
    }
    if reference_name:
        graph.pop("4")
        graph["8"] = {"class_type": "LoadImage", "inputs": {"image": reference_name}}
        graph["9"] = {"class_type": "ImageScale", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}}
        graph["10"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["9", 0], "vae": ["1", 2]}}
        graph["5"]["inputs"].update(latent_image=["10", 0], denoise=denoise)
    return graph


def prepare_reference(source, timestamp, stage: Path, cancel):
    if source is None:
        return None
    source = Path(source)
    if not source.is_file():
        raise ValueError("Файл референса не найден.")
    check_cancel(cancel)
    if timestamp is None:
        suffix = source.suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError("Референс должен быть PNG, JPG или WebP.")
        if source.stat().st_size > 32*1024**2:
            raise ValueError("Референс слишком большой (максимум 32 МБ).")
        dest = stage / ("reference" + suffix)
        shutil.copyfile(source, dest)
    else:
        if float(timestamp) < 0:
            raise ValueError("Неверное время кадра.")
        ffmpeg, _ = find_ffmpeg_pair()
        if not ffmpeg:
            raise RuntimeError("Не найден FFmpeg для извлечения кадра.")
        dest = stage / "reference.png"
        process = subprocess.Popen([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", str(float(timestamp)),
                                    "-i", str(source), "-frames:v", "1", "-y", str(dest)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        start=time.monotonic()
        try:
            while process.poll() is None:
                check_cancel(cancel)
                if time.monotonic()-start>60:
                    raise TimeoutError("Не удалось извлечь кадр за минуту.")
                time.sleep(0.1)
            if process.returncode or not dest.is_file():
                raise RuntimeError("Не удалось извлечь кадр. Выбери другое время.")
        finally:
            stop_process(process)
    return dest.name


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def api(base, route, payload=None, timeout=5):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = request.Request(base + route, data=body, headers={"Content-Type": "application/json"})
    try:
        with LOCAL_HTTP.open(req, timeout=timeout) as response:
            return response.read()
    except error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", "replace")
        raise RuntimeError(f"ComfyUI HTTP {exc.code}: {detail}") from exc


def wait_ready(process, base, progress, cancel):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        check_cancel(cancel)
        if process.poll() is not None:
            raise RuntimeError("ComfyUI завершился при запуске. Проверь совместимость движка, драйвер и logs/preview_runtime.log.")
        try:
            stats = json.loads(api(base, "/system_stats", timeout=2))
            if isinstance(stats, dict) and "devices" in stats and "system" in stats:
                return
        except (OSError, ValueError, RuntimeError):
            pass
        progress("Запуск локального генератора…", -1)
        time.sleep(1)
    raise RuntimeError("ComfyUI не запустился за 3 минуты. Проверь logs/preview_runtime.log.")


def render(base, process, graph, output, progress, cancel):
    check_cancel(cancel)
    reply = json.loads(api(base, "/prompt", {"prompt": graph, "client_id": uuid4().hex}, timeout=30))
    prompt_id = reply.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI не принял задачу: {reply}")
    start = time.monotonic()
    while time.monotonic() - start < 1200:
        check_cancel(cancel)
        if process.poll() is not None:
            raise RuntimeError("Генератор завершился. Проверь видеопамять и logs/preview_runtime.log.")
        result = json.loads(api(base, "/history/" + parse.quote(prompt_id, safe=""))).get(prompt_id)
        if result:
            status = result.get("status", {})
            if status.get("status_str") == "error":
                log.error("ComfyUI execution error: %s", status)
                raise RuntimeError("Ошибка генерации ComfyUI. Проверь свободную VRAM и logs/preview_runtime.log.")
            images = result.get("outputs", {}).get("7", {}).get("images", [])
            if images:
                image = images[0]
                data = api(base, "/view?" + parse.urlencode({k: image[k] for k in ("filename", "subfolder", "type")}), timeout=30)
                if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise RuntimeError("ComfyUI не вернул PNG.")
                check_cancel(cancel)
                output.parent.mkdir(parents=True, exist_ok=True)
                temporary = output.with_suffix(".png.part")
                temporary.write_bytes(data)
                temporary.replace(output)
                return str(output)
            if status.get("completed"):
                raise RuntimeError("Генерация завершилась без изображения. См. logs/preview_runtime.log.")
        progress(f"Генерация SDXL… {int(time.monotonic() - start)} сек.", -1)
        time.sleep(1)
    raise TimeoutError("Генерация не завершилась за 20 минут.")


def generate_preview(prompt, ratio, output, progress, cancel, root=PORTABLE_DIR, logfile=LOG_DIR / "preview_runtime.log",
                     *, quality="standard", model="base", reference=None, timestamp=None, denoise=0.55, backend="auto", custom_root=None):
    # Validate settings before downloading any components.
    seed = int(time.time_ns() % 2**32)
    graph = workflow(prompt, ratio, seed, quality=quality, model=model, denoise=denoise)
    if custom_root:
        root = Path(custom_root).resolve()
        if not portable_ready(root):
            raise RuntimeError("Выбери папку ComfyUI с python_embeded/python.exe и ComfyUI/main.py.")
        if not model_ready(root, model):
            name, url, sha = MODELS[model]
            path = root / MODEL_RELATIVE.parent / name
            if not path.is_file() or digest(path, cancel) != sha:
                raise RuntimeError(f"Помести проверенную модель {name} в {path.parent}")
            record_model_verified(path, sha)
        logfile.parent.mkdir(parents=True, exist_ok=True)
    else:
        if backend in ('directml', 'native', 'cpu'):
            raise RuntimeError("Для этого режима укажи совместимую сборку ComfyUI в настройках.")
        ensure_runtime(root, logfile, progress, cancel, model)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    # Dedicated portable Python; never install PyTorch into the main app venv.
    args = [str(root / "python_embeded/python.exe"), "-s", str(root / "ComfyUI/main.py"),
            "--windows-standalone-build", "--disable-auto-launch", "--listen", "127.0.0.1",
            "--port", str(port), "--lowvram", "--disable-all-custom-nodes", "--disable-api-nodes"]
    if backend == 'directml':
        args += ['--directml']
    elif backend == 'cpu':
        args.remove('--lowvram')
        args += ['--cpu']
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    progress(f"Запуск ComfyUI · {backend}…", -1)
    check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix="render_", dir=root.parent) as stage:
        input_dir=Path(stage)/"input"; input_dir.mkdir()
        output_dir=Path(stage)/"output"; output_dir.mkdir()
        ref_name=prepare_reference(reference,timestamp,input_dir,cancel)
        if ref_name:
            graph=workflow(prompt,ratio,seed,quality=quality,model=model,reference_name=ref_name,denoise=denoise)
        args += ["--input-directory", str(input_dir), "--output-directory", str(output_dir)]
        with logfile.open("ab") as log_file:
            process = subprocess.Popen(args, cwd=root, env=env, stdout=log_file, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                wait_ready(process, base, progress, cancel)
                return render(base, process, graph, Path(output), progress, cancel)
            finally:
                progress("Освобождение видеопамяти…", -1)
                stop_process(process)
