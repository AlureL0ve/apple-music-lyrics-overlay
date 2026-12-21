"""Frameless, transparent, always-on-top lyrics window."""
from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from .lrc import current_index
from .lyrics import Lyrics, LyricsCache
from .media import MediaWatcher, NowPlaying

PROJECT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_DIR / "cache"
SETTINGS_FILE = CACHE_DIR / "settings.json"

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(30, 30, 30, 230))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    p.setPen(QPen(QColor(255, 255, 255), 5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(14, 22, 50, 22)
    p.setPen(QPen(QColor(120, 220, 255), 6, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(14, 34, 44, 34)
    p.setPen(QPen(QColor(255, 255, 255, 150), 5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(14, 46, 36, 46)
    p.end()
    return QIcon(pm)


class LyricsOverlay(QWidget):
    lyrics_ready = Signal(object, object)  # song key, Lyrics

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Apple Music 歌詞懸浮窗")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        self.settings = load_settings()
        self.locked = bool(self.settings.get("locked", False))
        self.click_through = False
        self.offset = float(self.settings.get("offset", 0.0))  # lyrics timing offset, seconds
        self.font_scale = float(self.settings.get("font_scale", 1.0))

        screen = QApplication.primaryScreen().availableGeometry()
        width = int(min(1100, screen.width() * 0.62))
        self.resize(width, int(250 * self.font_scale))
        if "x" in self.settings and "y" in self.settings:
            self.move(int(self.settings["x"]), int(self.settings["y"]))
            self._keep_on_screen()
        else:
            self.move(screen.x() + (screen.width() - width) // 2,
                      screen.y() + screen.height() - self.height() - 60)

        self._drag_start: QPoint | None = None

        # What to draw: a header and a list of (text, role) rows.
        self.header = ""
        self.rows: list[tuple[str, str]] = [("正在啟動…", "message")]
        self._last_drawn = None

        self.watcher = MediaWatcher()
        self.cache = LyricsCache(CACHE_DIR / "lyrics")
        self.song_key: tuple | None = None
        self.lyrics: Lyrics | None = None
        self.lyrics_state = "idle"  # idle | loading | ready | error
        self._pending_since = 0.0
        self._candidate_key: tuple | None = None

        self.lyrics_ready.connect(self._on_lyrics_ready)

        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip("Apple Music 歌詞懸浮窗")
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)

        self.top_timer = QTimer(self)
        self.top_timer.timeout.connect(self._reassert_top)
        self.top_timer.start(3000)

        self.watcher.start()

    # ---------- menus ----------
    def _build_menu(self) -> QMenu:
        menu = QMenu()
        self.act_lock = QAction("鎖定位置（不能拖動）", menu, checkable=True)
        self.act_lock.setChecked(self.locked)
        self.act_lock.toggled.connect(self.set_locked)
        menu.addAction(self.act_lock)

        self.act_click = QAction("滑鼠穿透（點擊會穿過歌詞窗）", menu, checkable=True)
        self.act_click.setChecked(self.click_through)
        self.act_click.toggled.connect(self.set_click_through)
        menu.addAction(self.act_click)

        menu.addSeparator()
        menu.addAction("歌詞提前 0.5 秒", lambda: self.adjust_offset(0.5))
        menu.addAction("歌詞延後 0.5 秒", lambda: self.adjust_offset(-0.5))
        menu.addAction("重設歌詞時間", lambda: self.adjust_offset(None))
        menu.addSeparator()
        menu.addAction("字放大", lambda: self.adjust_font(1.15))
        menu.addAction("字縮小", lambda: self.adjust_font(1 / 1.15))
        menu.addSeparator()
        menu.addAction("移回螢幕底部中央", self.reset_position)
        menu.addSeparator()
        menu.addAction("結束", self.quit)
        return menu

    def contextMenuEvent(self, event) -> None:
        self._build_menu_popup(event.globalPos())

    def _build_menu_popup(self, pos) -> None:
        menu = self._build_menu()
        menu.exec(pos)

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.show()
            self.raise_()

    # ---------- actions ----------
    def set_locked(self, value: bool) -> None:
        self.locked = bool(value)
        self._save()

    def set_click_through(self, value: bool) -> None:
        self.click_through = bool(value)
        self._apply_click_through()

    def _apply_click_through(self) -> None:
        if sys.platform != "win32":
            return
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        style = get_long(hwnd, GWL_EXSTYLE)
        if self.click_through:
            style |= WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            style &= ~WS_EX_TRANSPARENT
        set_long(hwnd, GWL_EXSTYLE, style)

    def adjust_offset(self, delta: float | None) -> None:
        self.offset = 0.0 if delta is None else round(self.offset + delta, 2)
        self._save()

    def adjust_font(self, factor: float) -> None:
        self.font_scale = min(2.5, max(0.6, self.font_scale * factor))
        self.resize(self.width(), int(250 * self.font_scale))
        self._keep_on_screen()
        self._save()
        self.update()

    def reset_position(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.x() + (screen.width() - self.width()) // 2,
                  screen.y() + screen.height() - self.height() - 60)
        self._save()

    def quit(self) -> None:
        self._save()
        self.watcher.stop()
        self.tray.hide()
        QApplication.quit()

    def _save(self) -> None:
        self.settings.update({
            "x": self.x(), "y": self.y(), "locked": self.locked,
            "offset": self.offset, "font_scale": round(self.font_scale, 3),
        })
        save_settings(self.settings)

    def _keep_on_screen(self) -> None:
        for screen in QApplication.screens():
            if screen.availableGeometry().intersects(self.frameGeometry()):
                return
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.x() + (screen.width() - self.width()) // 2,
                  screen.y() + screen.height() - self.height() - 60)

    def _reassert_top(self) -> None:
        # Some apps steal the top; quietly put the overlay back on top without focusing it.
        if self.isVisible():
            self.raise_()

    # ---------- mouse drag ----------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.locked:
            self._drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_start)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_start is not None:
            self._drag_start = None
            self._save()

    # ---------- lyrics loading ----------
    def _request_lyrics(self, key: tuple, snap: NowPlaying) -> None:
        self.lyrics_state = "loading"

        def work() -> None:
            try:
                lyr = self.cache.get(snap.title, snap.artist, snap.album, snap.duration)
            except Exception as exc:
                lyr = Lyrics(error=str(exc))
            self.lyrics_ready.emit(key, lyr)

        threading.Thread(target=work, name="lyrics-fetch", daemon=True).start()

    def _on_lyrics_ready(self, key, lyr: Lyrics) -> None:
        if key != self.song_key:
            return  # song changed while loading
        self.lyrics = lyr
        self.lyrics_state = "error" if lyr.error else "ready"

    # ---------- main update loop ----------
    def tick(self) -> None:
        snap = self.watcher.snapshot()
        header = ""
        rows: list[tuple[str, str]]

        if snap.error:
            rows = [("無法讀取播放資訊", "message"), (snap.error[:80], "dim")]
        elif not snap.has_session or not snap.title:
            rows = [("目前沒有播放音樂", "message"), ("在 Apple Music 播放一首歌就會顯示歌詞", "dim")]
            self.song_key = None
            self.lyrics = None
        else:
            key = (snap.title, snap.artist, int(round(snap.duration)))
            if key != self.song_key:
                # Debounce: Apple Music sometimes reports a new title a moment before duration settles.
                if self._candidate_key != key:
                    self._candidate_key = key
                    self._pending_since = time.time()
                elif time.time() - self._pending_since >= 0.6 or self.song_key is None:
                    self.song_key = key
                    self.lyrics = None
                    self._request_lyrics(key, snap)
            song = snap.title + (f" — {snap.artist}" if snap.artist else "")
            header = song
            if snap.status == "Paused":
                header += "（已暫停）"

            if key != self.song_key or self.lyrics_state == "loading" or self.lyrics is None:
                rows = [(snap.title, "current"), (snap.artist or "", "side"), ("正在尋找歌詞…", "dim")]
            elif self.lyrics_state == "error":
                rows = [(snap.title, "current"), (snap.artist or "", "side"),
                        ("歌詞下載失敗，請檢查網路", "dim")]
            elif self.lyrics.instrumental:
                rows = [(snap.title, "current"), ("♪ 純音樂 ♪", "side")]
            elif self.lyrics.has_synced:
                rows = self._synced_rows(snap)
                header = ""  # keep the view clean while lyrics are showing
            elif any(p.strip() for p in self.lyrics.plain):
                plain = [p for p in self.lyrics.plain if p.strip()]
                rows = [(snap.title + "（無時間軸歌詞）", "dim")]
                rows += [(p, "side") for p in plain[:4]]
                if len(plain) > 4:
                    rows.append(("…", "dim"))
            else:
                rows = [(snap.title, "current"), (snap.artist or "", "side"), ("找不到歌詞", "dim")]

        state = (header, rows)
        if state != self._last_drawn:
            self._last_drawn = state
            self.header = header
            self.rows = rows
            self.update()

    def _synced_rows(self, snap: NowPlaying) -> list[tuple[str, str]]:
        lines = self.lyrics.synced
        pos = snap.current_position() + self.offset
        idx = current_index(lines, pos)

        def text(i: int) -> str:
            if 0 <= i < len(lines):
                return lines[i][1] or "♪"
            return ""

        rows: list[tuple[str, str]] = []
        if idx < 0:
            rows.append(("", "side"))
            rows.append(("♪", "current"))
            rows.append((text(0), "side"))
            rows.append((text(1), "faint"))
        else:
            rows.append((text(idx - 1), "side"))
            rows.append((text(idx), "current"))
            rows.append((text(idx + 1), "side"))
            rows.append((text(idx + 2), "faint"))
        return rows

    # ---------- painting ----------
    def _font(self, role: str) -> QFont:
        base = 26 * self.font_scale
        sizes = {"current": base, "side": base * 0.68, "faint": base * 0.58,
                 "dim": base * 0.55, "message": base * 0.8, "header": base * 0.45}
        f = QFont("Microsoft JhengHei UI")
        f.setStyleHint(QFont.SansSerif)
        f.setPixelSize(max(10, int(sizes.get(role, base))))
        f.setBold(role in ("current", "message"))
        return f

    @staticmethod
    def _colors(role: str) -> tuple[QColor, QColor]:
        fill = {
            "current": QColor(255, 255, 255, 255),
            "message": QColor(255, 255, 255, 245),
            "side": QColor(235, 235, 235, 175),
            "faint": QColor(225, 225, 225, 115),
            "dim": QColor(225, 225, 225, 150),
            "header": QColor(200, 230, 255, 190),
        }.get(role, QColor(255, 255, 255))
        outline = QColor(0, 0, 0, 220 if role in ("current", "message") else 160)
        return fill, outline

    def _wrap(self, text: str, font: QFont, max_width: int, max_lines: int = 2) -> list[str]:
        if not text:
            return [""]
        fm = QFontMetrics(font)
        if fm.horizontalAdvance(text) <= max_width:
            return [text]
        # Wrap by words when possible, otherwise by characters (CJK).
        units = text.split(" ") if " " in text else list(text)
        joiner = " " if " " in text else ""
        lines, cur = [], ""
        for u in units:
            trial = u if not cur else cur + joiner + u
            if fm.horizontalAdvance(trial) <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = u
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = fm.elidedText(lines[-1] + "…", Qt.ElideRight, max_width)
        return lines

    def _draw_text(self, p: QPainter, rect: QRectF, text: str, role: str) -> None:
        if not text:
            return
        font = self._font(role)
        fill, outline = self._colors(role)
        path = QPainterPath()
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(text)
        x = rect.x() + (rect.width() - w) / 2
        y = rect.y() + (rect.height() + fm.ascent() - fm.descent()) / 2
        path.addText(x, y, font, text)
        width = 4.5 if role in ("current", "message") else 3.0
        p.setPen(QPen(outline, width * self.font_scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.fillPath(path, fill)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        # Very faint background so the window can be found and dragged; invisible otherwise.
        if not self.click_through:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 28))
            p.drawRoundedRect(QRectF(self.rect()), 18, 18)

        margin = 24
        max_width = self.width() - margin * 2
        blocks: list[tuple[str, str]] = []
        if self.header:
            blocks.append((self.header, "header"))
        for text, role in self.rows:
            max_lines = 2 if role == "current" else 1
            for piece in self._wrap(text, self._font(role), max_width, max_lines):
                blocks.append((piece, role))

        heights = [QFontMetrics(self._font(role)).height() * 1.12 for _, role in blocks]
        total = sum(heights)
        y = max(6.0, (self.height() - total) / 2)
        for (text, role), h in zip(blocks, heights):
            self._draw_text(p, QRectF(margin, y, max_width, h), text, role)
            y += h
        p.end()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_click_through()

    def closeEvent(self, event) -> None:
        self._save()
        self.watcher.stop()
        super().closeEvent(event)
