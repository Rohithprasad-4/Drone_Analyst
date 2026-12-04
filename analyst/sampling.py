"""Keyframe selection: decide which frames are worth analysing at all.

One drone at 1 frame per second is 86,400 frames a day, and most of them show an unchanged scene.
Two rules: always keep a frame whose description changed, and while something is present and
unchanged keep a 'heartbeat' frame every N seconds so dwell-time rules (loitering) still see it.
Dropping the heartbeat makes a person standing still look like a single sighting (see experiments/scale.py).
"""
from __future__ import annotations

import re
from functools import lru_cache

from .models import RawFrame
from .parser import parse_frame


@lru_cache(maxsize=4096)
def _has_content(text: str) -> bool:
    return bool(parse_frame(text).detections)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def select_keyframes(frames: list[RawFrame], heartbeat: int | None = 30) -> list[RawFrame]:
    out: list[RawFrame] = []
    last_key, last_emit = None, None
    for f in sorted(frames, key=lambda x: x.t):
        key = _norm(f.text)
        changed = key != last_key
        beat = (heartbeat is not None and last_emit is not None and f.t - last_emit >= heartbeat
                and _has_content(f.text))
        if changed or beat:
            out.append(f)
            last_emit = f.t
        last_key = key
    return out
