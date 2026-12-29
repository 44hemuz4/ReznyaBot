"""Responsive portrait feed dimensions, in Qt logical pixels."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FeedGeometry:
    stage_width: int
    stage_height: int
    info_width: int
    rail_width: int


def feed_geometry(page_width: int, page_height: int) -> FeedGeometry:
    """Fit the 9:16 stage in the space left by the two readable side panels.

    The page height excludes the main application's header/status bar.
    Reserve 94px for the feed header, margins and seek bar, plus 120px
    horizontally for margins, layout spacing and a small safety margin.
    No upper height cap: larger screens get larger video.
    """
    info = max(218, min(420, round(page_width * 0.25)))
    rail = 112
    available_width = max(1, page_width - info - rail - 120)
    available_height = max(1, page_height - 94)
    # Exact 9:16 with integer dimensions. On ordinary desktop windows k>=23.
    k = max(1, min(available_width // 9, available_height // 16))
    return FeedGeometry(9 * k, 16 * k, info, rail)
