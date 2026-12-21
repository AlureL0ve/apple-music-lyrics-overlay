"""Entry point: python -m lyrics_overlay"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "overlay.log"


def main() -> int:
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # keep running via tray
    app.setApplicationName("Apple Music Lyrics Overlay")

    # Only one overlay at a time.
    name = "apple-music-lyrics-overlay-single-instance"
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(300):
        print("歌詞懸浮窗已經在執行中。")
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    from .overlay import LyricsOverlay

    window = LyricsOverlay()
    window.show()
    code = app.exec()
    server.close()
    window.cache.clear()  # also when the app ends without quit(), e.g. system logoff
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        LOG_FILE.write_text(traceback.format_exc(), encoding="utf-8")
        raise
