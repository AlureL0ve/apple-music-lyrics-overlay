"""Parse LRC (timed lyrics) text."""
from __future__ import annotations

import re
from bisect import bisect_right

_TIME_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_OFFSET_TAG = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)
_META_TAG = re.compile(r"^\[[a-zA-Z]+:.*\]$")


def parse_lrc(text: str) -> list[tuple[float, str]]:
    """Return [(seconds, line)], sorted by time. Empty lines are kept (instrumental gaps)."""
    if not text:
        return []
    offset = 0.0
    m = _OFFSET_TAG.search(text)
    if m:
        offset = int(m.group(1)) / 1000.0

    lines: list[tuple[float, str]] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw or _META_TAG.match(raw):
            continue
        tags = list(_TIME_TAG.finditer(raw))
        if not tags or tags[0].start() != 0:
            continue
        content = _TIME_TAG.sub("", raw).strip()
        # Drop word-level tags like <00:12.34> if present.
        content = re.sub(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>", "", content).strip()
        for tag in tags:
            minutes = int(tag.group(1))
            seconds = int(tag.group(2))
            frac = tag.group(3) or "0"
            frac_val = int(frac) / (10 ** len(frac))
            t = minutes * 60 + seconds + frac_val - offset
            lines.append((max(t, 0.0), content))
    lines.sort(key=lambda x: x[0])
    return lines


def current_index(lines: list[tuple[float, str]], position: float) -> int:
    """Index of the line active at the given position, or -1 before the first line."""
    times = [t for t, _ in lines]
    return bisect_right(times, position) - 1
