r"""Read lyrics that Apple Music for Windows has cached locally.

Apple Music stores lyric responses under
%LOCALAPPDATA%\Packages\AppleInc.AppleMusicWin_*\AC\INetCache
as syllable-lyrics*.json (word timing) or ttmlLyrics*.json (line timing).
The files contain the TTML and an Apple catalog id, but not the song title,
so the catalog id is looked up with Apple's public iTunes lookup service to
see which song the file belongs to. If that lookup is unavailable, a file is
used only when its duration matches and the match is unambiguous.

Files are only read, never modified or deleted.
"""
from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


STOREFRONTS = ("hk", "tw", "cn", "us", "jp", "gb")
LOOKUP_TIMEOUT = 5
DURATION_TOLERANCE = 6.0
FALLBACK_DURATION_TOLERANCE = 3.0

_lookup_cache: dict[int, list[dict]] = {}
_lookup_lock = threading.Lock()
_parse_cache: dict[str, tuple[float, int, dict | None]] = {}


def cache_roots() -> list[Path]:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    packages = Path(base) / "Packages"
    roots: list[Path] = []
    try:
        for folder in packages.glob("AppleInc.AppleMusicWin_*"):
            root = folder / "AC" / "INetCache"
            if root.is_dir():
                roots.append(root)
    except OSError:
        pass
    return roots


def lyric_files() -> list[Path]:
    files: list[Path] = []
    for root in cache_roots():
        try:
            for path in root.rglob("*.json"):
                name = path.name.lower()
                if name.startswith("syllable-lyrics") or name.startswith("ttmllyrics"):
                    files.append(path)
        except OSError:
            continue
    return files


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def _payloads(root: object) -> list[tuple[dict, dict]]:
    """Return (resource, attributes) pairs that carry TTML."""
    found: list[tuple[dict, dict]] = []
    if not isinstance(root, dict):
        return found
    if isinstance(root.get("ttmlLocalizations"), str) or isinstance(root.get("ttml"), str):
        found.append((root, root))
    data = root.get("data")
    items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("attributes"), dict):
            attrs = item["attributes"]
            if isinstance(attrs.get("ttmlLocalizations"), str) or isinstance(attrs.get("ttml"), str):
                found.append((item, attrs))
    if not found and isinstance(root.get("attributes"), dict):
        attrs = root["attributes"]
        if isinstance(attrs.get("ttmlLocalizations"), str) or isinstance(attrs.get("ttml"), str):
            found.append((root, attrs))
    return found


def _catalog_id(resource: dict, attrs: dict) -> int | None:
    play = attrs.get("playParams") if isinstance(attrs.get("playParams"), dict) else {}
    for value in (play.get("catalogId"), resource.get("id"), play.get("id")):
        if value is None:
            continue
        text = str(value).strip()
        if text.upper().startswith("AP_"):
            text = text[3:]
        text = text.split("-", 1)[0]
        if text.isdigit():
            return int(text)
    return None


_CLOCK = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$")
_SECONDS = re.compile(r"^(\d+(?:\.\d+)?)s$")
_MILLIS = re.compile(r"^(\d+(?:\.\d+)?)ms$")


def parse_time(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    m = _CLOCK.match(value)
    if m:
        hours = int(m.group(1) or 0)
        return hours * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = _SECONDS.match(value)
    if m:
        return float(m.group(1))
    m = _MILLIS.match(value)
    if m:
        return float(m.group(1)) / 1000.0
    try:
        return float(value)
    except ValueError:
        return None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _role(el: ET.Element) -> str:
    for key, val in el.attrib.items():
        if _local(key) == "role":
            return val.lower()
    return ""


def _skip(el: ET.Element) -> bool:
    role = _role(el)
    if "x-translation" in role or "x-roman" in role:
        return True
    for key, val in el.attrib.items():
        if _local(key) == "ruby" and val in ("text", "textContainer"):
            return True
    return False


def _line_text(el: ET.Element) -> str:
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        if node.text:
            parts.append(node.text)
        for child in list(node):
            if _local(child.tag) == "br":
                parts.append(" ")
            elif not _skip(child):
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(el)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def parse_ttml(ttml: str) -> tuple[list[tuple[float, str]], list[str], float | None, str]:
    """Return (synced lines, plain lines, duration seconds, timing mode)."""
    xml = ET.fromstring(ttml)
    timing = ""
    for key, val in xml.attrib.items():
        if _local(key) == "timing":
            timing = val
    duration = None
    synced: list[tuple[float, str]] = []
    plain: list[str] = []
    for el in xml.iter():
        if _local(el.tag) == "body":
            duration = parse_time(el.attrib.get("dur"))
            break
    for el in xml.iter():
        if _local(el.tag) != "p" or _skip(el):
            continue
        text = _line_text(el)
        if not text:
            continue
        begin = parse_time(el.attrib.get("begin"))
        plain.append(text)
        if begin is not None:
            synced.append((max(begin, 0.0), text))
    synced.sort(key=lambda item: item[0])
    if timing.lower() == "none":
        synced = []
    return synced, plain, duration, timing


def parse_lyric_file(path: Path) -> dict | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    key = str(path)
    cached = _parse_cache.get(key)
    if cached and cached[0] == stat.st_mtime and cached[1] == stat.st_size:
        return cached[2]
    doc = None
    try:
        root = json.loads(_read_text(path))
        for resource, attrs in _payloads(root):
            ttml = attrs.get("ttmlLocalizations") or attrs.get("ttml")
            if not isinstance(ttml, str) or not ttml.strip():
                continue
            synced, plain, duration, timing = parse_ttml(ttml)
            if not synced and not any(p.strip() for p in plain):
                continue
            doc = {
                "path": key,
                "catalog_id": _catalog_id(resource, attrs),
                "synced": synced,
                "plain": plain,
                "duration": duration,
                "timing": timing,
                "mtime": stat.st_mtime,
                "syllable": path.name.lower().startswith("syllable-lyrics"),
            }
            break
    except (OSError, ValueError, ET.ParseError):
        doc = None
    _parse_cache[key] = (stat.st_mtime, stat.st_size, doc)
    return doc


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


def _lookup(catalog_id: int) -> list[dict] | None:
    """Apple catalog records for this id. None means the lookup could not be done."""
    with _lookup_lock:
        if catalog_id in _lookup_cache:
            return _lookup_cache[catalog_id]
    records: list[dict] = []
    reached = False
    for country in STOREFRONTS:
        url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode({"id": catalog_id, "country": country})
        req = urllib.request.Request(url, headers={"User-Agent": "apple-music-lyrics-overlay/1.1"})
        try:
            with urllib.request.urlopen(req, timeout=LOOKUP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue
        reached = True
        results = data.get("results") if isinstance(data, dict) else None
        if isinstance(results, list) and results:
            records = [r for r in results if isinstance(r, dict)]
            break
    if not reached:
        return None
    with _lookup_lock:
        _lookup_cache[catalog_id] = records
    return records


def _record_matches(record: dict, title: str, artist: str, duration: float) -> bool:
    if not _names_match(title, str(record.get("trackName") or "")):
        return False
    rec_artist = str(record.get("artistName") or "")
    if artist and rec_artist and not _names_match(artist, rec_artist):
        return False
    millis = record.get("trackTimeMillis")
    if duration and duration > 0 and isinstance(millis, (int, float)) and millis > 0:
        if abs(millis / 1000.0 - duration) > DURATION_TOLERANCE:
            return False
    return True


def _duration_delta(doc: dict, duration: float) -> float | None:
    if not duration or duration <= 0 or not doc.get("duration"):
        return None
    return abs(float(doc["duration"]) - duration)


def _title_in_lyrics(title: str, doc: dict) -> bool:
    want = _norm(title)
    if len(want) < 4:
        return False
    blob = _norm(" ".join(doc.get("plain") or []))
    return want in blob


def _to_lyrics(doc: dict) -> Lyrics:
    from .lyrics import Lyrics
    return Lyrics(
        synced=list(doc["synced"]),
        plain=list(doc["plain"]),
        instrumental=False,
        found=True,
        source="apple",
    )


def find_apple_lyrics(title: str, artist: str, album: str = "", duration: float = 0.0) -> Lyrics | None:
    """Lyrics for this song from Apple Music's cache, or None if there is no confident match."""
    docs = []
    for path in lyric_files():
        doc = parse_lyric_file(path)
        if doc:
            docs.append(doc)
    if not docs:
        return None

    confirmed: list[dict] = []
    unknown: list[dict] = []
    for doc in docs:
        cid = doc.get("catalog_id")
        if not cid:
            unknown.append(doc)
            continue
        records = _lookup(int(cid))
        if not records:
            # Lookup failed, or this id was not found in the storefronts tried.
            unknown.append(doc)
            continue
        if any(_record_matches(rec, title, artist, duration) for rec in records):
            # The catalog id already identifies the song, and _record_matches
            # compares the catalog track length with playback. The TTML body
            # duration is only the end of the lyric timeline, so it can be much
            # shorter than the song and must not reject a confirmed match.
            confirmed.append(doc)

    chosen = None
    if confirmed:
        confirmed.sort(key=lambda d: (0 if d["synced"] else 1, 0 if d["syllable"] else 1, -d["mtime"]))
        chosen = confirmed[0]
    elif unknown:
        close = []
        for doc in unknown:
            delta = _duration_delta(doc, duration)
            if delta is not None and delta <= FALLBACK_DURATION_TOLERANCE:
                close.append(doc)
        titled = [d for d in close if _title_in_lyrics(title, d)]
        if len(titled) == 1:
            chosen = titled[0]
        elif len(close) == 1:
            chosen = close[0]
    if chosen is None:
        return None
    return _to_lyrics(chosen)
