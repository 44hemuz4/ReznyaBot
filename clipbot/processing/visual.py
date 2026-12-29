"""Low-cost whole-video visual scan and timestamped frames for local VLM."""
from __future__ import annotations

import base64
import os
import subprocess
import tempfile
from pathlib import Path
import numpy as np


def _flags():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _run(command, check):
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=err, creationflags=_flags())
        try:
            while True:
                check()
                try:
                    output, _ = p.communicate(timeout=.3)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if p.returncode:
                err.seek(0)
                raise RuntimeError(err.read()[-1200:].decode(errors="replace"))
            return output
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def scan_visual(ffmpeg, source, check, report=lambda _: None, interval=2):
    """Sample tiny grayscale frames. Robust motion/scene changes plus detail.
    No video is held in RAM; motion is a proposal signal, not proof of a kill.
    """
    w, h = 160, 90
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-threads", "2", "-i", str(source),
           "-an", "-sn", "-filter_threads", "2", "-vf", f"fps=1/{interval},scale={w}:{h},format=gray",
           "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    # Disk-backed stream avoids unbounded memory or a blocked pipe on cancellation.
    with tempfile.TemporaryFile() as raw, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=raw, stderr=err, creationflags=_flags())
        rows = []
        previous = None
        try:
            while True:
                check()
                try:
                    p.wait(timeout=.5)
                    break
                except subprocess.TimeoutExpired:
                    report(os.fstat(raw.fileno()).st_size // (w*h) * interval)
            if p.returncode:
                err.seek(0)
                raise RuntimeError(err.read()[-1200:].decode(errors="replace"))
            raw.seek(0)
            while data := raw.read(w*h):
                check()
                if len(data) != w*h:
                    raise RuntimeError("Неполный кадр при анализе")
                frame = np.frombuffer(data, np.uint8).reshape(h,w).astype(np.float32)/255
                # Center-weighted activity; minimize edge overlays.
                center = frame[8:-8, 24:-24]
                motion = float(np.mean(np.abs(center-previous))) if previous is not None else 0.
                detail = float(np.mean(np.abs(np.diff(center, axis=1)))+np.mean(np.abs(np.diff(center,axis=0))))
                rows.append((motion, detail, float(center.mean())))
                previous = center
        finally:
            if p.poll() is None:
                p.kill(); p.wait()
    return rows, interval


def frame_jpeg(ffmpeg, source, second, check, width=640):
    output = _run([ffmpeg, "-nostdin", "-v", "error", "-ss", f"{max(0,second):.3f}",
                   "-i", str(source), "-frames:v", "1", "-vf",
                   f"scale={width}:{width}:force_original_aspect_ratio=decrease:force_divisible_by=2",
                   "-an", "-c:v", "mjpeg", "-threads", "1", "-f", "image2pipe", "pipe:1"], check)
    if not output:
        raise RuntimeError("Не удалось получить кадр")
    return base64.b64encode(output).decode("ascii")


def sample_times(start, end):
    return [round(start + (end-start)*x, 2) for x in (.18,.5,.82)]


def best_reference(ffmpeg, source, duration, check):
    """Choose a detailed, non-dark, non-cut frame instead of a random one."""
    rows, interval = scan_visual(ffmpeg, source, check, interval=max(1, int(duration/16)))
    if not rows:
        raise RuntimeError("Нет кадров для обложки")
    eligible = [(i, r) for i,r in enumerate(rows) if .06 < r[2] < .94 and i*interval < duration]
    if not eligible:
        return min(duration/2, max(0,duration-.1))
    i,_ = max(eligible, key=lambda pair: pair[1][1] - .15*pair[1][0])
    return min(i*interval + interval/2, max(0,duration-.1))
