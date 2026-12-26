"""Read the Windows "now playing" info (SMTC) through a small background reader process.

No extra Python packages are needed: Windows PowerShell 5.1 can talk to WinRT.
The reader only reads; it never controls playback.
Playback commands (previous / play-pause / next) are written to the stdin of
the already running native reader, which sends them to Apple Music and reports
the new state right away. Starting a new process for every click made the
controls react late. If the native reader is not available, a short-lived
PowerShell process sends the command instead. Commands only reach the Apple
Music session.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

def _reader_path(name: str) -> Path:
    """Path to smtc_reader.exe / .ps1 next to this module, including PyInstaller onedir."""
    here = Path(__file__).resolve().with_name(name)
    if here.exists():
        return here
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "lyrics_overlay" / name
        if bundled.exists():
            return bundled
    return here


SCRIPT = _reader_path("smtc_reader.ps1")
# Small native reader (built from smtc_reader.cpp). Same JSON lines as the PowerShell
# reader, but without the PowerShell/.NET runtime, so it uses far less memory.
NATIVE = _reader_path("smtc_reader.exe")

# Hide the PowerShell console window.
CREATE_NO_WINDOW = 0x08000000


class _KillOnCloseJob:
    """Windows job that ends its processes when this process ends, even if it is killed.

    Without it, force-stopping the overlay (or a crash) left the PowerShell reader running.
    """

    def __init__(self) -> None:
        self.handle = None
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateJobObjectW.restype = wintypes.HANDLE
            job = k32.CreateJobObjectW(None, None)
            if not job:
                return

            class BASIC(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                            ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD),
                            ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t),
                            ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t),
                            ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class IO(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in (
                    "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                    "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

            class EXTENDED(ctypes.Structure):
                _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO),
                            ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]

            info = EXTENDED()
            info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
                self.handle = job
        except Exception:
            self.handle = None

    def add(self, proc) -> None:
        if self.handle is None:
            return
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.AssignProcessToJobObject(wintypes.HANDLE(self.handle), wintypes.HANDLE(int(proc._handle)))
        except Exception:
            pass


@dataclass
class NowPlaying:
    has_session: bool = False
    app: str = ""
    title: str = ""
    artist: str = ""
    album: str = ""
    status: str = ""
    position: float = 0.0
    duration: float = 0.0
    updated: float = 0.0
    rate: float = 1.0
    received_at: float = 0.0  # time.time() when Python received this snapshot
    error: str = ""

    @property
    def is_playing(self) -> bool:
        return self.status == "Playing"

    def current_position(self) -> float:
        """Playback position now, interpolated since the last SMTC update."""
        pos = self.position
        if self.is_playing:
            anchor = self.updated if self.updated > 0 else self.received_at
            elapsed = time.time() - anchor
            # Guard against weird clocks / stale timestamps.
            if 0 <= elapsed < 3600:
                pos += elapsed * (self.rate or 1.0)
        if self.duration > 0:
            pos = min(pos, self.duration)
        return max(pos, 0.0)


def split_artist_album(artist: str, album: str) -> tuple[str, str]:
    """Apple Music reports artist as "Artist — Album" and leaves album empty."""
    artist = (artist or "").strip()
    album = (album or "").strip()
    for sep in (" — ", " – "):
        if sep in artist:
            name, rest = artist.split(sep, 1)
            return name.strip(), album or rest.strip()
    return artist, album


class MediaWatcher:
    """Keeps the latest NowPlaying snapshot, updated by a reader thread."""

    def __init__(self, interval_ms: int = 500) -> None:
        self.interval_ms = interval_ms
        self._latest = NowPlaying()
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._job = _KillOnCloseJob()
        self._stdin_ok = False
        self._write_lock = threading.Lock()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="smtc-reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def send_command(self, action: str) -> bool:
        """Send prev / toggle / next through the running native reader. False if not possible."""
        if action not in PLAYBACK_COMMANDS or not self._stdin_ok:
            return False
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        try:
            with self._write_lock:
                proc.stdin.write(action + "\n")
                proc.stdin.flush()
            return True
        except (OSError, ValueError, TypeError):
            return False

    def snapshot(self) -> NowPlaying:
        with self._lock:
            return self._latest

    def _set(self, snap: NowPlaying) -> None:
        with self._lock:
            self._latest = snap

    def _run(self) -> None:
        if sys.platform != "win32":
            self._set(NowPlaying(error="只支援 Windows"))
            return
        use_native = NATIVE.exists()
        while not self._stop.is_set():
            try:
                if use_native:
                    cmd = [str(NATIVE), "-IntervalMs", str(self.interval_ms)]
                else:
                    cmd = [
                        "powershell.exe", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                        "-IntervalMs", str(self.interval_ms),
                    ]
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.PIPE if use_native else subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                    encoding="utf-8",
                    errors="replace",
                )
                self._job.add(self._proc)
                self._stdin_ok = bool(use_native and self._proc.stdin is not None)
                assert self._proc.stdout is not None
                started = time.monotonic()
                got_line = False
                for line in self._proc.stdout:
                    if self._stop.is_set():
                        break
                    got_line = True
                    self._handle_line(line)
                if (use_native and not got_line and not self._stop.is_set()
                        and time.monotonic() - started < 3):
                    # The native reader could not run here (blocked or damaged); use PowerShell.
                    use_native = False
                    continue
            except Exception as exc:  # keep the overlay alive
                self._set(NowPlaying(error=str(exc)))
            if not self._stop.is_set():
                # PowerShell exited unexpectedly; restart after a short pause.
                self._stop.wait(3)

    def _handle_line(self, line: str) -> None:
        line = line.strip().lstrip("\ufeff")
        if not line.startswith("{"):
            return
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return
        now = time.time()
        if not data.get("ok"):
            self._set(NowPlaying(error=str(data.get("error", "讀取失敗")), received_at=now))
            return
        if not data.get("session"):
            self._set(NowPlaying(has_session=False, received_at=now))
            return
        artist, album = split_artist_album(data.get("artist", ""), data.get("album", ""))
        self._set(NowPlaying(
            has_session=True,
            app=data.get("app", "") or "",
            title=(data.get("title", "") or "").strip(),
            artist=artist,
            album=album,
            status=data.get("status", "") or "",
            position=float(data.get("position") or 0.0),
            duration=float(data.get("duration") or 0.0),
            updated=float(data.get("updated") or 0.0),
            rate=float(data.get("rate") or 1.0),
            received_at=now,
        ))


PLAYBACK_COMMANDS = ("prev", "toggle", "next")


def _send_playback_command(action: str) -> None:
    try:
        if NATIVE.exists():
            cmd = [str(NATIVE), "-Command", action]
        else:
            cmd = [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                "-Command", action,
            ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=10)
    except Exception:
        pass


def send_playback_command(action: str, watcher: "MediaWatcher | None" = None) -> None:
    """Send prev / toggle / next to Apple Music without blocking the overlay."""
    if sys.platform != "win32" or action not in PLAYBACK_COMMANDS:
        return
    if watcher is not None and watcher.send_command(action):
        return
    threading.Thread(target=_send_playback_command, args=(action,),
                     name="smtc-command", daemon=True).start()
