"""Entry point: python -m lyrics_overlay"""
from __future__ import annotations

import ctypes
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "overlay.log"
SETTINGS_FILE = ROOT / "cache" / "settings.json"

MUTEX_NAME = "Local\\AppleMusicLyricsOverlay-SingleInstance"
ERROR_ALREADY_EXISTS = 183

# Kept open while this instance runs; Windows releases it when the process ends,
# including after a crash or a force-kill.
_mutex_handle = None

_ALREADY_RUNNING = {
    "zh_TW": ("歌詞懸浮窗", "歌詞懸浮窗已經在執行中。"),
    "zh_CN": ("歌词悬浮窗", "歌词悬浮窗已经在运行中。"),
    "en": ("Lyrics overlay", "The lyrics overlay is already running."),
}


def _acquire_single_instance() -> bool:
    """True if this process is the only instance (Windows named mutex)."""
    global _mutex_handle
    if sys.platform != "win32":
        return True
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    err = ctypes.get_last_error()
    if not handle:
        return True  # cannot create the mutex: do not block startup
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(ctypes.c_void_p(handle))
        return False
    _mutex_handle = handle
    return True


def _saved_language() -> str:
    """Read the saved language without writing anything."""
    try:
        lang = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("language", "en")
    except Exception:
        lang = "en"
    return lang if lang in _ALREADY_RUNNING else "en"


def _show_already_running() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    title, text = _ALREADY_RUNNING[_saved_language()]
    box = QMessageBox(QMessageBox.Icon.Information, title, text)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    box.show()
    box.raise_()
    box.activateWindow()
    box.exec()


def main() -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # keep running via tray
    app.setApplicationName("Apple Music Lyrics Overlay")

    # Only one overlay at a time. Checked before anything touches the lyric cache or settings.
    if not _acquire_single_instance():
        _show_already_running()
        return 0

    from .overlay import LyricsOverlay

    window = LyricsOverlay()
    window.show()
    code = app.exec()
    window.cache.clear()  # also when the app ends without quit(), e.g. system logoff
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        LOG_FILE.write_text(traceback.format_exc(), encoding="utf-8")
        raise
