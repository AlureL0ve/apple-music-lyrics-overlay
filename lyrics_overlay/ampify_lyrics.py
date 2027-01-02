"""Read lyrics written by the Ampify lyrics-bridge extension.

The extension runs inside Apple Music through Ampify and writes
Ampify output folder lyrics-bridge/lyrics.json.
This module only reads that file. It does not open Apple Music's lyrics panel.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

from .lyrics import Lyrics


def bridge_path() -> Path:
    return Path(os.path.expanduser("~")) / "Ampify" / "output" / "lyrics-bridge" / "lyrics.json"


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", text)
    text = re.sub(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", " ", text)
    return "".join(ch for ch in text if ch.isalnum())


def _names_match(left: str, right: str) -> bool:
    a, b = _norm(left), _norm(right)
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = sorted((a, b), key=len)
    return len(shorter) / len(longer) >= 0.6 and shorter in longer


def find_ampify_lyrics(title: str, artist: str, album: str = "", duration: float = 0.0) -> Lyrics | None:
    """Return Ampify lyrics when the bridge file is for this song."""
    path = bridge_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if not _names_match(title, str(data.get("title") or "")):
        return None
    file_artist = str(data.get("artist") or "")
    if artist and file_artist and not _names_match(artist, file_artist):
        return None
    lyr = data.get("lyrics")
    if not isinstance(lyr, dict):
        return None
    synced: list[tuple[float, str]] = []
    plain: list[str] = []
    for line in lyr.get("lines") or []:
        if not isinstance(line, dict):
            continue
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        plain.append(text)
        start = line.get("start")
        if isinstance(start, (int, float)):
            synced.append((max(float(start) / 1000.0, 0.0), text))
    if not synced and not plain:
        text = str(lyr.get("text") or "")
        plain = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not synced and not plain:
        return None
    synced.sort(key=lambda item: item[0])
    return Lyrics(synced=synced, plain=plain, found=True, source="ampify")
