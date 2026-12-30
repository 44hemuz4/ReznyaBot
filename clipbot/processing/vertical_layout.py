"""FFmpeg layout for vertical gameplay, optionally with a second crop of the same stream."""
from __future__ import annotations

DEFAULT_RECT = [0, 62, 33, 38]
MODES = ("center", "overlay", "panel")


def validated_rect(rect) -> tuple[int, int, int, int]:
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise ValueError("Укажи X, Y, ширину и высоту области аватара.")
    x, y, w, h = (int(value) for value in rect)
    if min(x, y) < 0 or min(w, h) < 2 or x + w > 100 or y + h > 100:
        raise ValueError("Область аватара должна находиться внутри исходного кадра (0–100%).")
    return x, y, w, h


def _cover(width: int, height: int) -> str:
    # Crop before scaling, avoiding an unnecessarily large intermediate video.
    return (
        f"crop=w='max(2,trunc(min(iw,ih*{width}/{height})/2)*2)'"
        f":h='max(2,trunc(min(ih,iw*{height}/{width})/2)*2)',"
        f"scale={width}:{height},setsar=1"
    )


def _region_crop(rect) -> str:
    x, y, w, h = validated_rect(rect)
    return (
        f"crop=w='max(2,trunc(iw*{w}/200)*2)'"
        f":h='max(2,trunc(ih*{h}/200)*2)'"
        f":x='trunc(iw*{x}/200)*2':y='trunc(ih*{y}/200)*2'"
    )


def build_vertical_filter(width: int, height: int, mode: str, rect, avatar_height: int = 30, content_rect=None) -> str:
    """Return a filter_complex graph with labeled output [vout]."""
    if mode not in MODES:
        raise ValueError("Неизвестный режим вертикального монтажа.")
    main = "" if content_rect is None or list(content_rect)==[0,0,100,100] else _region_crop(content_rect)+","
    if mode == "center":
        return f"[0:v:0]{main}{_cover(width, height)}[vout]"
    region = _region_crop(rect)
    percentage = max(15, min(45, int(avatar_height)))
    bottom_h = max(2, height * percentage // 200 * 2)
    if mode == "panel":
        upper_h = height - bottom_h
        return (
            f"[0:v:0]split=2[game][avatar];"
            f"[game]{main}{_cover(width, upper_h)}[top];"
            f"[avatar]{region},{_cover(width, bottom_h)}[bottom];"
            f"[top][bottom]vstack=inputs=2[vout]"
        )
    return (
        f"[0:v:0]split=2[game][avatar];"
        f"[game]{main}{_cover(width, height)}[base];"
        f"[avatar]{region},scale={width}:{bottom_h}:force_original_aspect_ratio=decrease"
        f":force_divisible_by=2,setsar=1[reaction];"
        f"[base][reaction]overlay=x=(W-w)/2:y=H-h:shortest=1[vout]"
    )
