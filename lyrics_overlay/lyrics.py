"""Lyrics: Apple Music local cache first, then LRCLIB (https://lrclib.net), with a local file cache."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .lrc import parse_lrc

API = "https://lrclib.net/api"
USER_AGENT = "apple-music-lyrics-overlay/0.1 (personal project; https://lrclib.net)"
TIMEOUT = 10


@dataclass
class Lyrics:
    synced: list[tuple[float, str]] = field(default_factory=list)
    plain: list[str] = field(default_factory=list)
    instrumental: bool = False
    found: bool = False
    error: str = ""
    source: str = ""  # "apple" or "lrclib"

    @property
    def has_synced(self) -> bool:
        return bool(self.synced)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _strip_brackets(title: str) -> str:
    """Remove (...) and [...] parts, e.g. "Gorgeous (feat. Kid Cudi)" -> "Gorgeous"."""
    t = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", title or "")
    t = re.sub(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", "", t, flags=re.IGNORECASE)
    return t.strip()


def _request(path: str, params: dict) -> object | None:
    url = f"{API}/{path}?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def _from_record(rec: dict) -> Lyrics:
    synced = parse_lrc(rec.get("syncedLyrics") or "")
    plain = [ln.rstrip() for ln in (rec.get("plainLyrics") or "").splitlines()]
    instrumental = bool(rec.get("instrumental"))
    return Lyrics(synced=synced, plain=plain, instrumental=instrumental,
                  found=bool(synced or any(p.strip() for p in plain) or instrumental))


def _pick_best(results: list[dict], title: str, artist: str, duration: float) -> dict | None:
    """Choose the search result that best matches title/artist/duration, preferring synced."""
    want_title = _norm(_strip_brackets(title))
    want_artist = _norm(artist)
    best, best_score = None, float("-inf")
    for rec in results:
        if not isinstance(rec, dict):
            continue
        score = 0.0
        rt = _norm(_strip_brackets(rec.get("trackName") or ""))
        ra = _norm(rec.get("artistName") or "")
        if rt == want_title:
            score += 4
        elif want_title and (want_title in rt or rt in want_title):
            score += 2
        if want_artist and (ra == want_artist or want_artist in ra or ra in want_artist):
            score += 3
        if duration > 0 and rec.get("duration"):
            diff = abs(float(rec["duration"]) - duration)
            if diff <= 2:
                score += 3
            elif diff <= 5:
                score += 1.5
            elif diff > 15:
                score -= 4
        if rec.get("syncedLyrics"):
            score += 2
        elif rec.get("plainLyrics") or rec.get("instrumental"):
            score += 0.5
        if score > best_score:
            best, best_score = rec, score
    # Require at least a reasonable title match.
    return best if best_score >= 4 else None


def fetch_lyrics(title: str, artist: str, album: str = "", duration: float = 0.0) -> Lyrics:
    """Look up lyrics: exact get (with/without album), then search. Raises on network errors."""
    dur = int(round(duration)) if duration and duration > 0 else None
    attempts = [
        {"track_name": title, "artist_name": artist, "album_name": album, "duration": dur},
        {"track_name": title, "artist_name": artist, "duration": dur},
        {"track_name": title, "artist_name": artist},
    ]
    short = _strip_brackets(title)
    if short and short != title:
        attempts.append({"track_name": short, "artist_name": artist, "duration": dur})

    fallback_plain: Lyrics | None = None
    for params in attempts:
        rec = _request("get", params)
        if isinstance(rec, dict):
            lyr = _from_record(rec)
            if lyr.has_synced or lyr.instrumental:
                return lyr
            if lyr.found and fallback_plain is None:
                fallback_plain = lyr

    searches = [{"track_name": title, "artist_name": artist}]
    if short and short != title:
        searches.append({"track_name": short, "artist_name": artist})
    searches.append({"q": f"{title} {artist}".strip()})
    for params in searches:
        results = _request("search", params)
        if isinstance(results, list) and results:
            best = _pick_best(results, title, artist, duration or 0.0)
            if best:
                lyr = _from_record(best)
                if lyr.has_synced or lyr.instrumental:
                    return lyr
                if lyr.found and fallback_plain is None:
                    fallback_plain = lyr

    return fallback_plain or Lyrics(found=False)


def _is_cache_file(path: Path) -> bool:
    """True for files written by LyricsCache (name ends with '-' and 16 hex digits)."""
    stem = path.stem
    tail = stem[-16:]
    return len(stem) > 17 and stem[-17] == "-" and all(c in "0123456789abcdef" for c in tail)


class LyricsCache:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self._written: set[Path] = set()
        self.owned_only = False  # True in a folder chosen by the user: clear only our own files

    def _path(self, title: str, artist: str, duration: float) -> Path:
        key = f"{_norm(artist)}|{_norm(title)}|{int(round(duration or 0))}"
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        safe = re.sub(r"[^\w\-]+", "_", f"{artist}-{title}")[:60].strip("_")
        return self.folder / f"{safe}-{digest}.json"

    def get_apple(self, title: str, artist: str, album: str, duration: float) -> Lyrics | None:
        """Apple Music's own cached lyrics for this song, or None."""
        from .apple_lyrics import find_apple_lyrics
        return find_apple_lyrics(title, artist, album, duration)

    def get(self, title: str, artist: str, album: str, duration: float) -> Lyrics:
        apple = self.get_apple(title, artist, album, duration)
        if apple is not None and apple.found:
            return apple
        path = self._path(title, artist, duration)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return Lyrics(
                    synced=[(float(t), s) for t, s in data.get("synced", [])],
                    plain=list(data.get("plain", [])),
                    instrumental=bool(data.get("instrumental")),
                    found=bool(data.get("found")),
                    source="lrclib",
                )
            except (OSError, ValueError):
                pass
        lyr = fetch_lyrics(title, artist, album, duration)
        lyr.source = "lrclib"
        try:
            path.write_text(json.dumps({
                "title": title, "artist": artist, "album": album, "duration": duration,
                "synced": lyr.synced, "plain": lyr.plain,
                "instrumental": lyr.instrumental, "found": lyr.found,
            }, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
        else:
            self._written.add(path)
        return lyr

    def set_folder(self, folder: Path) -> None:
        """Use another folder from now on. Fails (raises OSError) if it cannot be created."""
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".lyrics_overlay_write_test"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        self.folder = folder

    def clear(self) -> None:
        """Delete the cached lyric files (only files inside the lyrics cache folder).

        In a folder chosen by the user only the files written by this program are
        removed, never other files that happen to be there.
        """
        try:
            if self.owned_only:
                files = [f for f in self._written if f.parent == self.folder]
                files += [f for f in self.folder.glob("*.json") if _is_cache_file(f)]
            else:
                files = list(self.folder.glob("*.json"))
        except OSError:
            return
        for f in set(files):
            try:
                f.unlink()
            except OSError:
                pass
        self._written.clear()
