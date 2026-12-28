"""Frameless, transparent, always-on-top lyrics window (v2)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import math
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import (
    QAbstractNativeEventFilter, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from .i18n import DEFAULT_LANGUAGE, normalize, tr
from .lrc import current_index
from .lyrics import Lyrics, LyricsCache
from .paths import app_dir
from . import autostart
from .media import MediaWatcher, NowPlaying, send_playback_command

PROJECT_DIR = app_dir()
CACHE_DIR = PROJECT_DIR / "cache"
SETTINGS_FILE = CACHE_DIR / "settings.json"

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 0x4C59  # "LY"
HOTKEY_TEXT = "Ctrl+Alt+Shift+L"   # default lock / unlock shortcut

DEFAULTS = {
    "font_scale": 1.0,
    "win_width": 0,   # 0 = automatic default
    "win_height": 0,
    "text_color": "#FFFFFF",
    "bg_opacity": 0,       # 0-100 %
    "bg_color": "#000000",
    "offset": 0.0,
    "locked": False,
    "lyrics_on": True,
    "edge_snap": True,
    "snap_distance": 8,    # px: snap strength for edges and the screen centre
    "button_pos": "top_right",
    "language": DEFAULT_LANGUAGE,
    "follow_font": False,
    "text_outline": True,  # lyric text outline (描邊), on by default
    "outline_color": "",   # "" = automatic outline colour (as before)
    "lock_hotkey": HOTKEY_TEXT,  # "" = no shortcut
    "show_album_artist": False,  # album and artist centred below the lyrics
    "settings_win_height": 0,    # 0 = automatic
}

BUTTON_POSITIONS = {
    "top_right": "右上角",
    "bottom_right": "右下角",
    "right_vertical": "右側直排",
    "top_center": "頂部置中",
}

SNAP_DISTANCE = 8    # px: while dragging, cursor this close to a screen edge or centre line -> window snaps
SNAP_ANIM_MS = 150   # short ease-out movement when a snap takes hold


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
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


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback) -> None:
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type, message):
        try:
            if bytes(event_type) == b"windows_generic_MSG":
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self.callback()
        except Exception:
            pass
        return False, 0


ICON_SIZE = 18.0      # thin-line icons, B2 「幾何線條」 + B3 eye
ICON_STROKE = 2.0          # a bit thicker than before (1.5)
ICON_OUTLINE_EXTRA = 1.2   # dark outline extends this much beyond the white stroke
ICON_OUTLINE_ALPHA = 120   # subtle dark outline
ICON_DRAW_SCALE = 0.81  # icons drawn 10% smaller, then another 10%
EDGE_GAP_RIGHT = 10.8  # gap from the right edge to the button click area (6 -> 7.2 -> 10.8)
EDGE_GAP_TOP = 9.0     # 5 -> 6 -> 9
EDGE_GAP_BOTTOM = 9.0  # 5 -> 6 -> 9

# Top of the lyric block: the block is moved up instead of being centred vertically,
# so the gap above the first line is small. Kept above 0 so the outline is not clipped.
TEXT_TOP = 0.0
# Playback controls (scheme 3): previous, play/pause, next, centred near the bottom.
PLAYBACK_BUTTONS = ("prev", "playpause", "next")
PLAYBACK_SIZE = 21.0        # click area, about 20% smaller than the other buttons (26)
PLAYBACK_GAP = 8.0
# Unlock icon and playback icons are drawn about 20% smaller than the eye/lock/menu/close icons.
SMALL_ICON_SCALE = 0.8
UNLOCK_SIZE = 24            # click area, about 20% smaller than before (30)
PLAYBACK_BOTTOM_GAP = 4.0  # click area to the bottom edge
PLAYBACK_TEXT_GAP = 6.0    # space between the text and the playback click area


def _icon_pen(alpha: int = 235) -> QPen:
    return QPen(QColor(255, 255, 255, alpha), ICON_STROKE, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def draw_icon(p: QPainter, name: str, cx: float, cy: float, alpha: int = 255,
              lyrics_on: bool = True, scale: float = 1.0) -> None:
    """Draw a small rounded white icon centred at (cx, cy).

    Fully opaque white strokes, a bit thicker than before, with a subtle dark
    outline so the icon stays visible on light backgrounds.
    """
    p.save()
    outline_alpha = int(ICON_OUTLINE_ALPHA * min(255, max(0, alpha)) / 255)
    p.setOpacity(1.0)
    _draw_icon_lines(p, name, cx, cy, outline_alpha, lyrics_on,
                     QPen(QColor(0, 0, 0, outline_alpha), ICON_STROKE + ICON_OUTLINE_EXTRA,
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin), scale)
    _draw_icon_lines(p, name, cx, cy, alpha, lyrics_on, _icon_pen(255), scale)
    p.restore()


def _draw_icon_lines(p: QPainter, name: str, cx: float, cy: float, alpha: int = 255,
                     lyrics_on: bool = True, pen: QPen | None = None, scale: float = 1.0) -> None:
    """Draw a small thin-line white icon centred at (cx, cy), about 18 px.

    Theme B2 「幾何線條」 (square lock, three-line settings, thin ×), with the
    eye icon from B3 for the lyrics on/off switch.
    """
    r = ICON_SIZE / 2.0
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen if pen is not None else _icon_pen(alpha))
    # Draw 10% smaller around the same centre (stroke scales too).
    p.translate(cx, cy)
    p.scale(ICON_DRAW_SCALE * scale, ICON_DRAW_SCALE * scale)
    p.translate(-cx, -cy)
    if name == "power":
        # B3 eye: almond outline from two arcs, small circle pupil.
        lower = QRectF(cx - r * 0.8, cy - r * 0.55, r * 1.6, r * 1.3)
        upper = QRectF(cx - r * 0.8, cy - r * 0.75, r * 1.6, r * 1.3)
        p.drawArc(lower, 200 * 16, 140 * 16)
        p.drawArc(upper, 20 * 16, 140 * 16)
        rr = r * 0.2
        p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))
        if not lyrics_on:
            # Thin slash so the off state is visible.
            p.drawLine(QPointF(cx - r * 0.75, cy + r * 0.7), QPointF(cx + r * 0.75, cy - r * 0.7))
    elif name in ("lock", "unlock"):
        bw, bh = r * 1.1, r * 0.8
        top = cy - bh * 0.05
        p.drawRoundedRect(QRectF(cx - bw / 2, top, bw, bh), r * 0.42, r * 0.42)
        if name == "lock":
            p.drawArc(QRectF(cx - bw * 0.28, top - bh * 0.8, bw * 0.56, bh * 0.9), 0, 180 * 16)
            p.drawLine(QPointF(cx - bw * 0.28, top - bh * 0.35), QPointF(cx - bw * 0.28, top))
            p.drawLine(QPointF(cx + bw * 0.28, top - bh * 0.35), QPointF(cx + bw * 0.28, top))
        else:
            # Shackle open on the left side.
            p.drawArc(QRectF(cx + bw * 0.02, top - bh * 0.8, bw * 0.56, bh * 0.9), 0, 180 * 16)
            p.drawLine(QPointF(cx + bw * 0.58, top - bh * 0.35), QPointF(cx + bw * 0.58, top - bh * 0.1))
    elif name == "settings":
        # Three plain horizontal lines, like a menu icon (no knobs).
        for yy in (-0.45, 0.0, 0.45):
            y = cy + yy * r
            p.drawLine(QPointF(cx - r * 0.75, y), QPointF(cx + r * 0.75, y))
    elif name == "close":
        d = 5.5
        p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
        p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))
    elif name in ("prev", "next", "play", "pause"):
        # Thin-line playback icons: outlined triangles and bars, rounded joins.
        def tri(direction: float) -> None:
            # Outlined triangle pointing left (direction -1) or right (+1).
            path = QPainterPath()
            path.moveTo(cx - direction * r * 0.38, cy - r * 0.58)
            path.lineTo(cx - direction * r * 0.38, cy + r * 0.58)
            path.lineTo(cx + direction * r * 0.42, cy)
            path.closeSubpath()
            p.drawPath(path)

        if name in ("prev", "next"):
            direction = -1.0 if name == "prev" else 1.0
            bx = cx + direction * r * 0.62   # bar on the side the triangle points to
            p.drawLine(QPointF(bx, cy - r * 0.55), QPointF(bx, cy + r * 0.55))
            tri(direction)
        elif name == "play":
            tri(1.0)
        else:
            for xx in (-0.28, 0.28):
                x = cx + xx * r
                p.drawLine(QPointF(x, cy - r * 0.55), QPointF(x, cy + r * 0.55))
    p.restore()


class UnlockButton(QWidget):
    """Small separate always-on-top window shown while the overlay is locked.

    The overlay itself is click-through when locked, so this separate window
    stays clickable and lets the user unlock from the overlay.
    """

    def __init__(self, overlay: "LyricsOverlay") -> None:
        super().__init__(None)
        self.overlay = overlay
        self.setWindowTitle(tr(overlay.language, "unlock_window_title"))
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(UNLOCK_SIZE, UNLOCK_SIZE)  # about 20% smaller than before (30)
        self.setToolTip(tr(overlay.language, "unlock_tip"))
        self.setCursor(Qt.PointingHandCursor)
        self._pressed = False

    def place(self) -> None:
        o = self.overlay
        # Centre the unlock icon on the (hidden) lock icon, in every position.
        # Other positions: centre the unlock icon on the (hidden) lock icon.
        lock = o._button_rects()["lock"]
        c = lock.center()
        self.move(int(round(o.x() + c.x() - self.width() / 2)),
                  int(round(o.y() + c.y() - self.height() / 2)))

    def paintEvent(self, event) -> None:
        # Style A: only a small thin-line open-lock icon, no background, no text.
        p = QPainter(self)
        # Nearly invisible fill (alpha 1) so the whole icon area can be clicked,
        # even where no line is drawn. It does not look like a background.
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        draw_icon(p, "unlock", self.width() / 2, self.height() / 2,
                  255 if self.underMouse() or self._pressed else 225, True, SMALL_ICON_SCALE)
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.overlay.set_locked(False)
            event.accept()


class LockedPlaybackBar(QWidget):
    """Separate always-on-top window with previous, play/pause and next, used while locked.

    The overlay is click-through when locked, so these controls live in their own
    small window (like the unlock icon) and stay clickable. Clicking them controls
    Apple Music and does not unlock or move the overlay.
    """

    def __init__(self, overlay: "LyricsOverlay") -> None:
        super().__init__(None)
        self.overlay = overlay
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self._pressed: str | None = None
        self._rects: dict[str, QRectF] = {}

    def place(self) -> None:
        o = self.overlay
        rects = o._playback_rects()
        left = min(r.left() for r in rects.values())
        top = min(r.top() for r in rects.values())
        right = max(r.right() for r in rects.values())
        bottom = max(r.bottom() for r in rects.values())
        self._rects = {n: r.translated(-left, -top) for n, r in rects.items()}
        self.setGeometry(int(round(o.x() + left)), int(round(o.y() + top)),
                         int(round(right - left)), int(round(bottom - top)))

    def _at(self, pos) -> str | None:
        for name, r in self._rects.items():
            if r.contains(pos):
                return name
        return None

    def paintEvent(self, event) -> None:
        o = self.overlay
        p = QPainter(self)
        # Nearly invisible fill so the whole click area works, without looking like a background.
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        from PySide6.QtGui import QCursor
        hovered = self._at(self.mapFromGlobal(QCursor.pos()))
        for name, r in self._rects.items():
            alpha = 255 if hovered == name else 215
            if self._pressed == name:
                alpha = 160
            if name == "playpause":
                name = "pause" if o.playback_status == "Playing" else "play"
            draw_icon(p, name, r.center().x(), r.center().y(), alpha, o.lyrics_on, SMALL_ICON_SCALE)
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = self._at(event.position())
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            btn = self._pressed
            self._pressed = None
            self.update()
            if btn is not None and self._at(event.position()) == btn:
                self.overlay.playback_command(btn)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        self.update()


def btn_rect_hidden(btn: QWidget):
    """Geometry the unlock button would have if it were visible."""
    from PySide6.QtCore import QRect
    return QRect(btn.pos(), btn.size())


class LyricsOverlay(QWidget):
    lyrics_ready = Signal(object, object)  # song key, Lyrics
    apple_lyrics_ready = Signal(object, object)  # song key, Lyrics or None

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Apple Music 歌詞懸浮窗")  # replaced after settings load
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)

        self.settings = load_settings()
        s = self.settings
        self.language = normalize(s.get("language", DEFAULT_LANGUAGE))
        self.setWindowTitle(tr(self.language, "overlay_title"))
        self.font_scale = float(s.get("font_scale", DEFAULTS["font_scale"]))
        self.text_color = QColor(s.get("text_color", DEFAULTS["text_color"]))
        if not self.text_color.isValid():
            self.text_color = QColor(DEFAULTS["text_color"])
        self.text_outline = bool(s.get("text_outline", DEFAULTS["text_outline"]))
        self.outline_color = QColor(str(s.get("outline_color", "") or ""))  # invalid = automatic
        self.show_album_artist = bool(s.get("show_album_artist", DEFAULTS["show_album_artist"]))
        self.lock_hotkey = str(s.get("lock_hotkey", DEFAULTS["lock_hotkey"]) or "")
        try:
            self.settings_win_height = int(s.get("settings_win_height", 0) or 0)
        except (TypeError, ValueError):
            self.settings_win_height = 0
        self._album = ""
        self._artist = ""
        self.bg_opacity = int(s.get("bg_opacity", DEFAULTS["bg_opacity"]))
        self.bg_color = QColor(s.get("bg_color", DEFAULTS["bg_color"]))
        self.offset = float(s.get("offset", 0.0))  # lyrics timing offset, seconds
        self.locked = bool(s.get("locked", False))
        self.lyrics_on = bool(s.get("lyrics_on", True))
        self.edge_snap = bool(s.get("edge_snap", DEFAULTS["edge_snap"]))
        try:
            self.snap_distance = int(s.get("snap_distance", DEFAULTS["snap_distance"]))
        except (TypeError, ValueError):
            self.snap_distance = DEFAULTS["snap_distance"]
        self.snap_distance = min(32, max(1, self.snap_distance))
        self.button_pos = str(s.get("button_pos", DEFAULTS["button_pos"]))
        # No language saved yet -> English.
        self.language = normalize(s.get("language", DEFAULT_LANGUAGE))
        # Overlay size follows lyric size (optional, default off).
        self.follow_font = bool(s.get("follow_font", DEFAULTS["follow_font"]))
        self._follow_base = None  # (width, chosen height, font scale) proportion base
        if self.button_pos not in BUTTON_POSITIONS:
            self.button_pos = DEFAULTS["button_pos"]
        # Height the user chose. The window may temporarily grow taller than this
        # so the current text is not clipped; it returns to this height afterwards.
        self.user_height = 0
        self._auto_expanded = False
        self._anchor_y: int | None = None   # top position while not auto-expanded
        self._saved_w = int(s.get("win_width", 0) or 0)
        self._saved_h = int(s.get("win_height", 0) or 0)

        screen = QApplication.primaryScreen().availableGeometry()
        self.default_width = int(min(1100, screen.width() * 0.62))
        width = self._saved_w if self._saved_w > 0 else self.default_width
        # Older settings had no window size: keep the old look (height followed font size).
        height = self._saved_h if self._saved_h > 0 else int(250 * self.font_scale)
        self.user_height = max(60, height)
        self.setMinimumSize(220, 60)
        self.resize(width, self.user_height)
        restored = False
        if "x" in s and "y" in s:
            try:
                self.move(int(s["x"]), int(s["y"]))
                restored = self._position_is_visible()
            except (TypeError, ValueError):
                restored = False
        if not restored:
            # No saved position, or it is off-screen (e.g. monitor changed): default.
            self.move(screen.x() + (screen.width() - width) // 2,
                      screen.y() + screen.height() - self.height() - 60)
        self._anchor_y = self.y()
        self._follow_base = (self.width(), self.user_height, self.font_scale)

        self._drag_start: QPoint | None = None
        self._snap_anim_target: QPoint | None = None
        self._snap_anim = QPropertyAnimation(self, b"pos", self)
        self._snap_anim.setDuration(SNAP_ANIM_MS)
        self._snap_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._snap_anim.finished.connect(self._snap_anim_finished)
        self._hover = False
        self._pressed_button: str | None = None
        self.playback_status = ""  # SMTC status, for the play/pause icon
        # Locked-state unlock icon: hidden unless the mouse is inside the overlay
        # and moving toward it.
        self._unlock_visible = False
        self._unlock_last_toward = 0.0
        self._last_cursor: QPoint | None = None

        # What to draw: a header and a list of (text, role) rows.
        self.header = ""
        self.rows: list[tuple[str, str]] = [(tr(self.language, "starting"), "message")]
        self._last_drawn = None

        self.watcher = MediaWatcher()
        self.default_lyrics_dir = CACHE_DIR / "lyrics"
        self.cache = LyricsCache(self.default_lyrics_dir)
        # Custom cache folder chosen by the user ("" = default). Falls back to the default
        # if that folder is missing or not writable.
        self.cache_dir_setting = str(self.settings.get("lyrics_cache_dir", "") or "")
        self.cache_fallback = False
        self._apply_cache_dir()
        # Lyric files are not kept between runs: remove leftovers from an abnormal close.
        self.cache.clear()
        self.song_key: tuple | None = None
        self.lyrics: Lyrics | None = None
        self.lyrics_state = "idle"  # idle | loading | ready | error
        self._pending_since = 0.0
        self._candidate_key: tuple | None = None

        self.lyrics_ready.connect(self._on_lyrics_ready)
        self.apple_lyrics_ready.connect(self._on_apple_lyrics_ready)
        self._apple_checking = False
        self._apple_checked_at = 0.0
        # Auto-open Apple Music's lyrics panel once per song when local Apple lyrics are missing.
        self._apple_load_key: tuple | None = None
        self._apple_load_count = 0
        self._apple_load_busy = False
        self._apple_load_at = 0.0

        self.settings_dialog = None  # lazily created SettingsDialog
        self.hotkey_ok = False

        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()
        self._update_tray_tip()

        # Global shortcut Ctrl+Alt+Shift+L toggles the lock (Ctrl+Alt+L is QQ's lock shortcut).
        self.hotkey_ok = False
        self._hotkey_filter = None
        if sys.platform == "win32":
            self._hotkey_filter = _HotkeyFilter(self.toggle_lock)
            QApplication.instance().installNativeEventFilter(self._hotkey_filter)
            self.hotkey_ok = self._register_hotkey(self.lock_hotkey)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)
        # After startup allocations settle, drop unused resident pages.
        # Private bytes stay the same; the working set falls until those pages are used again.
        QTimer.singleShot(8000, self._trim_working_set)
        self._mem_trim_timer = QTimer(self)
        self._mem_trim_timer.setInterval(60000)
        self._mem_trim_timer.timeout.connect(self._trim_working_set)
        self._mem_trim_timer.start()

        self.top_timer = QTimer(self)
        self.top_timer.timeout.connect(self._reassert_top)
        self.top_timer.start(3000)

        self.unlock_button = UnlockButton(self)
        self._update_unlock_button()
        self.locked_playback = LockedPlaybackBar(self)

        self.watcher.start()

    # ---------- geometry helpers ----------
    def _button_rects(self) -> dict[str, QRectF]:
        size = 26.0   # click area; the drawn icon is about 18 px
        gap = 2.0
        names = ["power", "lock", "settings", "close"]
        n_count = len(names)
        row = n_count * size + (n_count - 1) * gap
        pos = getattr(self, "button_pos", "top_right")
        rects = {}
        if pos == "right_vertical":
            if self.height() >= row + 4:
                x = self.width() - size - EDGE_GAP_RIGHT
                y = (self.height() - row) / 2
                for n in names:
                    rects[n] = QRectF(x, y, size, size)
                    y += size + gap
                return rects
            # Too short to stack all four at full size: lay them out horizontally
            # at the top right, keeping the normal hit area (26 px, larger than the icon).
        if pos == "bottom_right":
            y = self.height() - size - EDGE_GAP_BOTTOM
        else:
            y = EDGE_GAP_TOP
        if pos == "top_center":
            x = (self.width() - row) / 2
        else:
            x = self.width() - row - EDGE_GAP_RIGHT
        for n in names:
            rects[n] = QRectF(x, y, size, size)
            x += size + gap
        return rects

    def set_button_pos(self, value: str) -> None:
        if value not in BUTTON_POSITIONS:
            return
        self.button_pos = value
        self._save()
        self._update_unlock_button()
        self._apply_auto_height()
        self._sync_dialog()
        self.update()

    def _playback_rects(self) -> dict[str, QRectF]:
        """Previous, play/pause and next, centred near the bottom edge."""
        size = PLAYBACK_SIZE
        gap = PLAYBACK_GAP
        row = len(PLAYBACK_BUTTONS) * size + (len(PLAYBACK_BUTTONS) - 1) * gap
        x = (self.width() - row) / 2
        y = self.height() - size - PLAYBACK_BOTTOM_GAP
        rects = {}
        for n in PLAYBACK_BUTTONS:
            rects[n] = QRectF(x, y, size, size)
            x += size + gap
        # Narrow window with the buttons at the bottom right or stacked on the right:
        # move the row left so it does not sit under those buttons.
        others = list(self._button_rects().values())
        band_top = y - 2
        blocking = [o for o in others if o.bottom() > band_top and o.top() < y + size + 2]
        if blocking:
            limit = min(o.left() for o in blocking) - 4
            right = max(r.right() for r in rects.values())
            if right > limit:
                shift = right - limit
                for n in rects:
                    rects[n].translate(-shift, 0)
        return rects

    def _button_at(self, pos) -> str | None:
        if not self._controls_visible():
            return None
        for name, r in self._button_rects().items():
            if r.contains(pos):
                return name
        for name, r in self._playback_rects().items():
            if r.contains(pos):
                return name
        return None

    def _controls_visible(self) -> bool:
        return self._hover and not self.locked

    def _top_reserve(self) -> float:
        """Space kept free at the top for the centred buttons (頂部置中) while they are shown.

        Returns 0 when the buttons are hidden or placed elsewhere, so the lyrics go back
        to their normal position.
        """
        if getattr(self, "button_pos", "top_right") != "top_center":
            return 0.0
        shown = self._controls_visible()
        ub = getattr(self, "unlock_button", None)
        locked_shown = self.locked and ub is not None and ub.isVisible()
        if not (shown or locked_shown):
            return 0.0
        bottom = max(r.bottom() for r in self._button_rects().values())
        if locked_shown:
            bottom = max(bottom, ub.y() + ub.height() - self.y())
        return float(bottom) + 4.0

    # ---------- menus ----------
    def _build_menu(self) -> QMenu:
        menu = QMenu()
        t = lambda key, **kw: tr(self.language, key, **kw)
        act_on = QAction(t("menu_show_lyrics"), menu, checkable=True)
        act_on.setChecked(self.lyrics_on)
        act_on.toggled.connect(self.set_lyrics_on)
        menu.addAction(act_on)

        lock_text = t("menu_unlock") if self.locked else t("menu_lock")
        if self.hotkey_ok and self.lock_hotkey:
            lock_text += f"\t{self.lock_hotkey}"
        act_lock = QAction(lock_text, menu)
        act_lock.triggered.connect(self.toggle_lock)
        menu.addAction(act_lock)

        menu.addAction(t("menu_settings"), self.open_settings)
        menu.addSeparator()

        menu.addAction(t("menu_earlier"), lambda: self.adjust_offset(0.5))
        menu.addAction(t("menu_later"), lambda: self.adjust_offset(-0.5))
        menu.addAction(t("menu_reset_timing"), lambda: self.adjust_offset(None))
        menu.addSeparator()
        menu.addAction(t("menu_reset_pos"), self.reset_position)
        menu.addSeparator()
        act_auto = QAction(t("menu_autostart"), menu, checkable=True)
        act_auto.setChecked(autostart.is_enabled())
        act_auto.triggered.connect(self.set_autostart)
        menu.addAction(act_auto)
        # Read the shortcut again whenever the menu opens, so a change made in the
        # settings window (or outside the program) is shown correctly.
        menu.aboutToShow.connect(lambda a=act_auto: a.setChecked(autostart.is_enabled()))
        menu.addSeparator()
        menu.addAction(t("menu_quit"), self.quit)
        return menu

    def contextMenuEvent(self, event) -> None:
        if self.locked:
            return
        self._build_menu().exec(event.globalPos())

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.open_settings()
        elif reason == QSystemTrayIcon.DoubleClick:
            self.set_lyrics_on(not self.lyrics_on)

    def _update_tray_tip(self) -> None:
        t = lambda key, **kw: tr(self.language, key, **kw)
        state = t("tray_locked") if self.locked else t("tray_unlocked")
        on = t("tray_lyrics_on") if self.lyrics_on else t("tray_lyrics_off")
        tip = t("tray_tip", state=state, on=on)
        if self.hotkey_ok and self.lock_hotkey:
            tip += t("tray_tip_hotkey", hotkey=self.lock_hotkey)
        self.tray.setToolTip(tip)

    # ---------- actions ----------
    # ---------- lyrics cache location ----------
    def lyrics_cache_in_use(self) -> Path:
        return self.cache.folder

    def _folder_usable(self, folder: Path) -> bool:
        try:
            if not folder.is_dir():
                return False
            probe = folder / ".lyrics_overlay_write_test"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            return True
        except OSError:
            return False

    def _apply_cache_dir(self) -> None:
        """Point the lyrics cache at the chosen folder, or at the default if it cannot be used."""
        chosen = self.cache_dir_setting.strip()
        target = self.default_lyrics_dir
        self.cache_fallback = False
        if chosen:
            folder = Path(chosen)
            if self._folder_usable(folder):
                target = folder
            else:
                self.cache_fallback = True
        if target != self.cache.folder:
            try:
                self.cache.set_folder(target)
            except OSError:
                self.cache_fallback = bool(chosen)
                if self.cache.folder != self.default_lyrics_dir:
                    try:
                        self.cache.set_folder(self.default_lyrics_dir)
                    except OSError:
                        pass
        self.cache.owned_only = self.cache.folder != self.default_lyrics_dir

    def set_cache_dir(self, folder: str | None) -> bool:
        """Choose a folder for the lyrics cache, or None to go back to the default.

        Returns False if the chosen folder cannot be used (nothing is changed then).
        """
        if folder:
            path = Path(folder)
            if not self._folder_usable(path):
                return False
            new_setting = str(path)
        else:
            new_setting = ""
        old_folder = self.cache.folder
        self.cache.clear()  # the old location is emptied, as when the overlay closes
        self.cache_dir_setting = new_setting
        self.settings["lyrics_cache_dir"] = new_setting
        self._apply_cache_dir()
        self._save()
        save_settings(self.settings)  # _save skips writing when only this key changed
        self.song_key = None  # reload the current song's lyrics into the new folder
        self._candidate_key = None
        self._sync_dialog()
        return True

    def choose_cache_dir(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        start = str(self.cache.folder if self.cache.folder.is_dir() else self.default_lyrics_dir)
        folder = QFileDialog.getExistingDirectory(None, tr(self.language, "cache_choose_title"), start)
        if not folder:
            return
        if not self.set_cache_dir(folder):
            QMessageBox.warning(None, tr(self.language, "overlay_title"), tr(self.language, "cache_not_writable"))

    def reset_cache_dir(self) -> None:
        self.set_cache_dir(None)

    def set_autostart(self, value: bool) -> None:
        """Menu toggle: create or remove the shortcut in the user Startup folder."""
        if not autostart.set_enabled(bool(value)):
            self.tray.showMessage(tr(self.language, "overlay_title"), tr(self.language, "menu_autostart"),
                                  QSystemTrayIcon.MessageIcon.Warning, 3000)
        dlg = getattr(self, "settings_dialog", None)
        if dlg is not None:
            dlg._refresh_autostart()

    def set_lyrics_on(self, value: bool) -> None:
        self.lyrics_on = bool(value)
        self._save()
        self._update_tray_tip()
        self._apply_auto_height()
        self._sync_dialog()
        self.update()

    def set_language(self, lang: str) -> None:
        """Switch interface language immediately (no restart)."""
        self.language = normalize(lang)
        self._save()
        self.setWindowTitle(tr(self.language, "overlay_title"))
        self.unlock_button.setWindowTitle(tr(self.language, "unlock_window_title"))
        self.unlock_button.setToolTip(tr(self.language, "unlock_tip"))
        old_menu = self.tray.contextMenu()
        self.tray.setContextMenu(self._build_menu())
        if old_menu is not None:
            old_menu.deleteLater()
        self._update_tray_tip()
        self._last_drawn = None
        self.tick()
        self._sync_dialog()
        self.update()

    def set_edge_snap(self, value: bool) -> None:
        self.edge_snap = bool(value)
        self._save()
        self._sync_dialog()

    def set_snap_distance(self, value: int) -> None:
        self.snap_distance = min(32, max(1, int(value)))
        self._save()
        self._sync_dialog()

    def playback_command(self, btn: str) -> None:
        """Previous / play-pause / next from either the overlay buttons or the locked bar."""
        action = {"prev": "prev", "playpause": "toggle", "next": "next"}.get(btn)
        if action is None:
            return
        if action == "toggle" and self.playback_status in ("Playing", "Paused"):
            # Show the expected icon immediately; the reader's next report confirms it.
            self.playback_status = "Paused" if self.playback_status == "Playing" else "Playing"
            self._optimistic_until = time.monotonic() + 1.5
            self.update()
            bar = getattr(self, "locked_playback", None)
            if bar is not None and bar.isVisible():
                bar.update()
        else:
            # Track change requested by the user: accept the new song without the usual wait.
            self._skip_fast_until = time.time() + 4.0
        send_playback_command(action, self.watcher)

    def toggle_lock(self) -> None:
        self.set_locked(not self.locked)

    def set_locked(self, value: bool) -> None:
        self.locked = bool(value)
        self._apply_click_through()
        self._save()
        self._update_tray_tip()
        self._sync_dialog()
        self._update_unlock_button()
        self._update_locked_playback()
        self.update()
        if self.locked:
            t = lambda key, **kw: tr(self.language, key, **kw)
            how = t("locked_how")
            if self.hotkey_ok and self.lock_hotkey:
                how += t("locked_how_hotkey", hotkey=self.lock_hotkey)
            how += t("locked_how_end")
            self.tray.showMessage(t("locked_title"), t("locked_msg") + how,
                                  make_icon(), 3000)

    def _update_unlock_button(self) -> None:
        btn = getattr(self, "unlock_button", None)
        if btn is None:
            return
        if self.locked and self.isVisible():
            btn.place()
            if not getattr(self, "_in_unlock_visibility_change", False):
                self._track_unlock_button()
        else:
            self._unlock_visible = False
            btn.hide()

    def _set_unlock_visible(self, visible: bool) -> None:
        btn = self.unlock_button
        if visible == self._unlock_visible and btn.isVisible() == visible:
            return
        self._unlock_visible = visible
        if visible:
            btn.place()
            btn.show()
            btn.raise_()
        else:
            btn.hide()
        if getattr(self, "button_pos", "top_right") == "top_center":
            # Re-layout for the reserved top space without re-deciding unlock visibility.
            self._in_unlock_visibility_change = True
            try:
                self._apply_auto_height()
            finally:
                self._in_unlock_visibility_change = False
            self.update()

    def _track_unlock_button(self) -> None:
        """Show the unlock icon only while the mouse is over the overlay and moving toward it."""
        from PySide6.QtGui import QCursor
        pos = QCursor.pos()
        prev = self._last_cursor
        self._last_cursor = pos
        now = time.monotonic()
        overlay_rect = self.frameGeometry()
        btn = self.unlock_button
        btn_rect = btn.frameGeometry() if btn.isVisible() else btn_rect_hidden(btn)
        inside = overlay_rect.contains(pos)
        over_button = btn.isVisible() and btn_rect.adjusted(-3, -3, 3, 3).contains(pos)
        if over_button:
            # Keep it while the mouse is on it so it can be clicked.
            self._unlock_last_toward = now
            self._set_unlock_visible(True)
            return
        if not inside:
            self._set_unlock_visible(False)
            return
        if prev is not None and prev != pos:
            mx, my = pos.x() - prev.x(), pos.y() - prev.y()
            c = btn_rect.center()
            tx, ty = c.x() - prev.x(), c.y() - prev.y()
            dist = (mx * mx + my * my) ** 0.5
            tlen = (tx * tx + ty * ty) ** 0.5
            if dist >= 2 and tlen > 0 and (mx * tx + my * ty) / (dist * tlen) > 0.5:
                self._unlock_last_toward = now
                self._set_unlock_visible(True)
                return
            if dist >= 2:
                # Moving, but not toward the icon: hide.
                self._set_unlock_visible(False)
                return
        # Mouse stopped: keep it briefly after the last move toward it, then hide.
        if self._unlock_visible and now - self._unlock_last_toward > 1.5:
            self._set_unlock_visible(False)

    def _update_locked_playback(self) -> None:
        """While locked, show the playback controls while the mouse is over the overlay."""
        bar = getattr(self, "locked_playback", None)
        if bar is None:
            return
        if self.locked and self.isVisible():
            from PySide6.QtGui import QCursor
            show = self.frameGeometry().contains(QCursor.pos())
        else:
            show = False
        if show:
            bar.place()
            if not bar.isVisible():
                bar.show()
            bar.raise_()
            bar.update()
        elif bar.isVisible():
            bar.hide()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if getattr(self, "unlock_button", None) is not None and self.locked:
            self.unlock_button.place()
        if getattr(self, "locked_playback", None) is not None and self.locked_playback.isVisible():
            self.locked_playback.place()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if getattr(self, "unlock_button", None) is not None and self.locked:
            self.unlock_button.place()
        if getattr(self, "locked_playback", None) is not None and self.locked_playback.isVisible():
            self.locked_playback.place()

    def _apply_click_through(self) -> None:
        if sys.platform != "win32":
            return
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        style = get_long(hwnd, GWL_EXSTYLE)
        if self.locked:
            style |= WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            style &= ~WS_EX_TRANSPARENT
        set_long(hwnd, GWL_EXSTYLE, style)

    def set_font_scale(self, value: float) -> None:
        """Change lyric text size. The window size is independent unless follow_font is on."""
        old_scale = self.font_scale
        self.font_scale = min(3.0, max(0.5, float(value)))
        self._last_drawn = None
        if self.follow_font and self.font_scale != old_scale:
            self._scale_window_with_font()
        self._save()
        self._apply_auto_height()
        self._sync_dialog()
        self.update()

    def _scale_window_with_font(self) -> None:
        if self._follow_base is None:
            self._follow_base = (self.width(), self.user_height, self.font_scale)
        bw, bh, bs = self._follow_base
        ratio = self.font_scale / bs if bs > 0 else 1.0
        self._applying_follow = True
        try:
            self.set_window_size(int(round(bw * ratio)), int(round(bh * ratio)))
        finally:
            self._applying_follow = False

    def set_follow_font(self, value: bool) -> None:
        self.follow_font = bool(value)
        # Current size and lyric size become the base for later lyric-size changes.
        self._follow_base = (self.width(), self.user_height, self.font_scale)
        self._save()
        self._sync_dialog()

    def set_window_size(self, width: int | None = None, height: int | None = None) -> None:
        """Change overlay window size only; lyric text size is independent."""
        w = self.width() if width is None else int(width)
        # The height setting is the user's chosen height, not a temporary auto expansion.
        h = self.user_height if height is None else int(height)
        screen = QApplication.primaryScreen().availableGeometry()
        w = max(220, min(w, screen.width()))
        h = max(60, min(h, screen.height()))
        self.user_height = h
        self._return_to_anchor()
        self._auto_expanded = False
        self.resize(w, h)
        self._keep_on_screen()
        self._anchor_y = self.y()
        self._apply_auto_height()
        self._update_unlock_button()
        self._last_drawn = None
        if self.follow_font and not getattr(self, "_applying_follow", False):
            # A manual size change becomes the new base for later lyric-size changes.
            self._follow_base = (self.width(), self.user_height, self.font_scale)
        self._save()
        self._sync_dialog()
        self.update()

    def set_text_color(self, color: QColor) -> None:
        if color.isValid():
            self.text_color = QColor(color)
            self._save()
            self.update()

    def set_text_outline(self, value: bool) -> None:
        self.text_outline = bool(value)
        self._save()
        self._sync_dialog()
        self.update()

    def set_bg_opacity(self, value: int) -> None:
        self.bg_opacity = min(100, max(0, int(value)))
        self._save()
        self.update()

    def set_bg_color(self, color: QColor) -> None:
        if color.isValid():
            self.bg_color = QColor(color)
            self._save()
            self.update()

    def adjust_offset(self, delta: float | None) -> None:
        self.offset = 0.0 if delta is None else round(self.offset + delta, 2)
        self._save()
        self._sync_dialog()

    def adjust_font(self, factor: float) -> None:
        self.set_font_scale(self.font_scale * factor)
        self._sync_dialog()

    def reset_defaults(self) -> None:
        self.text_color = QColor(DEFAULTS["text_color"])
        self.text_outline = DEFAULTS["text_outline"]
        self.bg_opacity = DEFAULTS["bg_opacity"]
        self.bg_color = QColor(DEFAULTS["bg_color"])
        self.offset = 0.0
        self.set_font_scale(DEFAULTS["font_scale"])
        self.set_window_size(self.default_width, 250)
        self._save()
        self._sync_dialog()
        self.update()

    def reset_position(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self._auto_expanded = False
        self.resize(self.width(), self.user_height)
        self.move(screen.x() + (screen.width() - self.width()) // 2,
                  screen.y() + screen.height() - self.height() - 60)
        self._anchor_y = self.y()
        self._apply_auto_height()
        self._save()

    def open_settings(self) -> None:
        if self.settings_dialog is None:
            from .settings_dialog import SettingsDialog
            self.settings_dialog = SettingsDialog(self)
        self._sync_dialog()
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()
        self.settings_dialog.setFocus(Qt.OtherFocusReason)

    def _sync_dialog(self) -> None:
        if self.settings_dialog is not None:
            self.settings_dialog.sync_from_overlay()

    # ---------- lock / unlock shortcut ----------
    @staticmethod
    def hotkey_parts(text: str):
        """(RegisterHotKey modifiers, virtual key) for a shortcut like "Ctrl+Alt+Shift+L", or None."""
        from PySide6.QtGui import QKeySequence
        if not text:
            return None
        seq = QKeySequence(text, QKeySequence.SequenceFormat.PortableText)
        if seq.count() != 1:
            return None
        comb = seq[0]
        mods = comb.keyboardModifiers()
        key = comb.key()
        m = MOD_NOREPEAT
        if mods & Qt.KeyboardModifier.ControlModifier:
            m |= MOD_CONTROL
        if mods & Qt.KeyboardModifier.AltModifier:
            m |= MOD_ALT
        if mods & Qt.KeyboardModifier.ShiftModifier:
            m |= MOD_SHIFT
        if mods & Qt.KeyboardModifier.MetaModifier:
            m |= 0x0008  # MOD_WIN
        vk = None
        k = int(key.value) if hasattr(key, "value") else int(key)
        if ord("A") <= k <= ord("Z") or ord("0") <= k <= ord("9"):
            vk = k
        elif int(Qt.Key.Key_F1.value) <= k <= int(Qt.Key.Key_F24.value):
            vk = 0x70 + (k - int(Qt.Key.Key_F1.value))
        else:
            named = {
                int(Qt.Key.Key_Space.value): 0x20, int(Qt.Key.Key_Left.value): 0x25,
                int(Qt.Key.Key_Up.value): 0x26, int(Qt.Key.Key_Right.value): 0x27,
                int(Qt.Key.Key_Down.value): 0x28, int(Qt.Key.Key_Home.value): 0x24,
                int(Qt.Key.Key_End.value): 0x23, int(Qt.Key.Key_PageUp.value): 0x21,
                int(Qt.Key.Key_PageDown.value): 0x22, int(Qt.Key.Key_Insert.value): 0x2D,
                int(Qt.Key.Key_Delete.value): 0x2E, int(Qt.Key.Key_Pause.value): 0x13,
            }
            vk = named.get(k)
        if vk is None:
            return None
        return m, vk

    def _register_hotkey(self, text: str) -> bool:
        if sys.platform != "win32" or not text:
            return False
        parts = self.hotkey_parts(text)
        if parts is None:
            return False
        return bool(ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, parts[0], parts[1]))

    def _unregister_hotkey(self) -> None:
        if sys.platform == "win32":
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
        self.hotkey_ok = False

    def set_lock_hotkey(self, text: str) -> bool:
        """Change the lock shortcut. Returns False (and keeps the old one) if it cannot be registered."""
        text = text or ""
        old = self.lock_hotkey
        if text == old:
            return True
        self._unregister_hotkey()
        if text:
            if not self._register_hotkey(text):
                self.hotkey_ok = self._register_hotkey(old)
                return False
            self.hotkey_ok = True
        self.lock_hotkey = text
        self._save()
        self.tray.setContextMenu(self._build_menu())
        self._update_tray_tip()
        self._sync_dialog()
        return True

    def set_outline_color(self, color) -> None:
        self.outline_color = QColor(color) if color is not None and QColor(color).isValid() else QColor()
        self._save()
        self.update()

    def set_show_album_artist(self, value: bool) -> None:
        self.show_album_artist = bool(value)
        self._save()
        self._last_drawn = None
        self.tick()
        self._sync_dialog()
        self.update()

    def quit(self) -> None:
        self._save()
        self.watcher.stop()
        self.cache.clear()
        if sys.platform == "win32" and self.hotkey_ok:
            self._unregister_hotkey()
        self.tray.hide()
        self.unlock_button.hide()
        self.locked_playback.hide()
        QApplication.quit()

    def _save(self) -> None:
        save_x, save_y = self.x(), self.y()
        if self._snap_anim_target is not None:
            # Save the snap destination, not a point the animation is still passing through.
            save_x, save_y = self._snap_anim_target.x(), self._snap_anim_target.y()
        anchor_y = save_y
        if self._auto_expanded and self._anchor_y is not None:
            anchor_y = self._anchor_y
        before = dict(self.settings)
        self.settings.update({
            "x": save_x, "y": anchor_y,
            "edge_snap": self.edge_snap,
            "snap_distance": self.snap_distance,
            "button_pos": self.button_pos,
            "language": self.language,
            "follow_font": self.follow_font,
            "locked": self.locked,
            "lyrics_on": self.lyrics_on,
            "offset": self.offset,
            "font_scale": round(self.font_scale, 3),
            "win_width": self.width(),
            "win_height": self.user_height,
            "text_color": self.text_color.name(),
            "bg_opacity": self.bg_opacity,
            "bg_color": self.bg_color.name(),
            "text_outline": self.text_outline,
            "outline_color": self.outline_color.name() if self.outline_color.isValid() else "",
            "lock_hotkey": self.lock_hotkey,
            "show_album_artist": self.show_album_artist,
            "settings_win_height": self.settings_win_height,
        })
        if self.settings != before or not SETTINGS_FILE.exists():
            save_settings(self.settings)

    def _position_is_visible(self) -> bool:
        """True if enough of the window is inside some screen's available area."""
        rect = self.frameGeometry()
        need_w = min(80, rect.width())
        need_h = min(40, rect.height())
        for screen in QApplication.screens():
            inter = screen.availableGeometry().intersected(rect)
            if inter.width() >= need_w and inter.height() >= need_h:
                return True
        return False

    def _keep_on_screen(self) -> None:
        if self._position_is_visible():
            return
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.x() + (screen.width() - self.width()) // 2,
                  screen.y() + screen.height() - self.height() - 60)

    def _screen_geometry(self):
        """Available geometry of the screen that shows most of the window."""
        rect = self.frameGeometry()
        best, best_area = None, -1
        for screen in QApplication.screens():
            g = screen.availableGeometry()
            inter = g.intersected(rect)
            area = max(0, inter.width()) * max(0, inter.height())
            if area > best_area:
                best, best_area = g, area
        if best is None or best_area <= 0:
            best = QApplication.primaryScreen().availableGeometry()
        return best

    # ---------- automatic height ----------
    def _content_blocks(self) -> tuple[list[tuple[str, str]], list[float]]:
        """Text blocks (after wrapping) and their line heights, as painted."""
        margin = 24
        max_width = self.width() - margin * 2
        blocks: list[tuple[str, str]] = []
        if self.header:
            blocks.append((self.header, "header"))
        for text, role in self.rows:
            max_lines = 2 if role == "current" else (6 if role == "meta" else 1)
            for piece in self._wrap(text, self._font(role), max_width, max_lines):
                blocks.append((piece, role))
        heights = [QFontMetrics(self._font(role)).height() * 1.12 for _, role in blocks]
        return blocks, heights

    def _text_top(self) -> float:
        """Top of the lyric block: near the top edge, or below the centred top buttons."""
        top = TEXT_TOP
        reserve = self._top_reserve()
        if reserve > 0 and top < reserve:
            top = reserve
        return top

    def _bottom_reserve(self) -> float:
        """Space kept free at the bottom for the playback controls.

        Always reserved (also while the controls are hidden), so the lyrics and the
        album line never move or get covered when the controls appear on hover.
        """
        return PLAYBACK_BOTTOM_GAP + PLAYBACK_SIZE + PLAYBACK_TEXT_GAP

    def _needed_height(self) -> int:
        """Window height needed so the text shown now is fully visible (incl. outline)
        and stays clear of the playback controls at the bottom."""
        if not self.lyrics_on:
            return 0
        blocks, heights = self._content_blocks()
        if not any(text for text, _ in blocks):
            return 0
        total = sum(heights)
        # The outline stroke is drawn around the glyphs and can extend past the line box.
        stroke = 4.5 * self.font_scale
        bottom_pad = stroke / 2 + 1
        return int(math.ceil(self._text_top() + total + bottom_pad + self._bottom_reserve()))

    def _return_to_anchor(self) -> None:
        if self._auto_expanded and self._anchor_y is not None and self.y() != self._anchor_y:
            self.move(self.x(), self._anchor_y)

    def _apply_auto_height(self) -> None:
        """Grow the window if the current text would be clipped; otherwise use the chosen height."""
        if not hasattr(self, "user_height") or self.user_height <= 0:
            return
        screen = self._screen_geometry()
        needed = self._needed_height()
        target = max(self.user_height, needed)
        target = max(60, min(target, screen.height()))
        if target <= self.user_height:
            if self._auto_expanded or self.height() != self.user_height:
                self._return_to_anchor()
                self._auto_expanded = False
                self.resize(self.width(), self.user_height)
                self._update_unlock_button()
                self.update()
            return
        if not self._auto_expanded:
            self._anchor_y = self.y()
        anchor = self._anchor_y if self._anchor_y is not None else self.y()
        y = anchor
        bottom_limit = screen.y() + screen.height()
        if y + target > bottom_limit:
            # Not enough room below: grow upward instead.
            y = max(screen.y(), bottom_limit - target)
        if self.height() != target:
            self.resize(self.width(), target)
        if self.y() != y:
            self.move(self.x(), y)
        self._auto_expanded = True
        self._update_unlock_button()
        self.update()

    # ---------- edge snapping ----------
    def _snap_anim_finished(self) -> None:
        self._snap_anim_target = None

    def _stop_snap_animation(self) -> None:
        if self._snap_anim.state() == QPropertyAnimation.State.Running:
            self._snap_anim.stop()
        self._snap_anim_target = None

    def _animate_snap(self, x: int, y: int) -> None:
        target = QPoint(int(x), int(y))
        if self.pos() == target:
            self._stop_snap_animation()
            return
        if (self._snap_anim_target == target
                and self._snap_anim.state() == QPropertyAnimation.State.Running):
            return
        self._snap_anim.stop()
        self._snap_anim.setStartValue(self.pos())
        self._snap_anim.setEndValue(target)
        self._snap_anim_target = target
        self._snap_anim.start()

    def _snap_target(self, cursor) -> tuple[int, int, bool]:
        """Where the drag should put the window, and whether that place is a snap.

        Edges and the screen centre use the mouse cursor, not the window edge.
        The centre snaps one axis at a time: the cursor near the vertical centre
        line centres the window horizontally, and near the horizontal centre line
        centres it vertically.
        """
        free = cursor - self._drag_start
        x, y = free.x(), free.y()
        snapped = False
        if self.edge_snap:
            screen = QApplication.screenAt(cursor)
            g = screen.availableGeometry() if screen is not None else self._screen_geometry()
            w, h = self.width(), self.height()
            left, top = g.x(), g.y()
            right, bottom = g.x() + g.width(), g.y() + g.height()
            centre_x = left + g.width() / 2
            centre_y = top + g.height() / 2
            if cursor.x() - left <= self.snap_distance:
                x = left
                snapped = True
            elif right - cursor.x() <= self.snap_distance:
                x = right - w
                snapped = True
            elif abs(cursor.x() - centre_x) <= self.snap_distance:
                x = int(round(centre_x - w / 2))
                snapped = True
            if cursor.y() - top <= self.snap_distance:
                y = top
                snapped = True
            elif bottom - cursor.y() <= self.snap_distance:
                y = bottom - h
                snapped = True
            elif abs(cursor.y() - centre_y) <= self.snap_distance:
                y = int(round(centre_y - h / 2))
                snapped = True
        return x, y, snapped

    def _snap_to_edges(self, cursor, animate: bool = True) -> None:
        """Place the dragged window, snapping to edges or the screen centre when enabled.

        A snap moves with a short ease-out animation. Following the mouse stays immediate,
        and moving the cursor away from the snap zone while dragging follows the mouse again.
        """
        if self._drag_start is None:
            return
        x, y, snapped = self._snap_target(cursor)
        if snapped and animate:
            self._animate_snap(x, y)
            return
        self._stop_snap_animation()
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def _trim_working_set(self) -> None:
        """Ask Windows to release resident pages that are not needed right now."""
        if sys.platform != "win32":
            return
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
            psapi.EmptyWorkingSet(k32.GetCurrentProcess())
        except Exception:
            pass

    def _reassert_top(self) -> None:
        if self.isVisible():
            self.raise_()
            if self.locked and self.unlock_button.isVisible():
                self.unlock_button.raise_()
            if self.locked and self.locked_playback.isVisible():
                self.locked_playback.raise_()
            self._keep_settings_above()

    def _keep_settings_above(self) -> None:
        """The settings window (and any colour dialog it opens) stays above the overlay."""
        dlg = getattr(self, "settings_dialog", None)
        if dlg is None or not dlg.isVisible():
            return
        dlg.raise_()
        for child in dlg.findChildren(QWidget):
            if child.isWindow() and child.isVisible():
                child.raise_()
        for top in QApplication.topLevelWidgets():
            if top is not dlg and top.isVisible() and top.windowModality() != Qt.NonModal and top.parentWidget() is not None:
                if top.window() is not self and top.window() is not self.unlock_button:
                    top.raise_()

    # ---------- mouse ----------
    def enterEvent(self, event) -> None:
        self._hover = True
        self._apply_auto_height()
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self._apply_auto_height()
        self.update()

    def mousePressEvent(self, event) -> None:
        if self.locked:
            return
        if event.button() == Qt.LeftButton:
            btn = self._button_at(event.position())
            if btn:
                self._pressed_button = btn
                event.accept()
                return
            if self._snap_anim_target is not None:
                # Finish a snap animation before measuring the grab point.
                target = self._snap_anim_target
                self._stop_snap_animation()
                self.move(target)
            self._drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None and event.buttons() & Qt.LeftButton:
            cursor = event.globalPosition().toPoint()
            self._snap_to_edges(cursor)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._pressed_button is not None:
            btn = self._pressed_button
            self._pressed_button = None
            if self._button_at(event.position()) == btn:
                if btn in PLAYBACK_BUTTONS:
                    self.playback_command(btn)
                elif btn == "power":
                    self.set_lyrics_on(not self.lyrics_on)
                elif btn == "lock":
                    self.set_locked(True)
                elif btn == "settings":
                    self.open_settings()
                elif btn == "close":
                    self.quit()
            return
        if self._drag_start is not None:
            # Snap first (if the cursor is still near an edge), then remember the final position.
            self._snap_to_edges(event.globalPosition().toPoint())
            self._drag_start = None
            self._anchor_y = (self._snap_anim_target.y()
                              if self._snap_anim_target is not None else self.y())
            if self._auto_expanded:
                # Keep the expansion consistent with the new position.
                self._auto_expanded = False
                self._apply_auto_height()
                if not self._auto_expanded:
                    self._anchor_y = self.y()
            self._save()

    # ---------- lyrics loading ----------
    def _request_lyrics(self, key: tuple, snap: NowPlaying) -> None:
        self.lyrics_state = "loading"
        title, artist, album, duration = snap.title, snap.artist, snap.album, snap.duration

        def work() -> None:
            try:
                apple = self.cache.get_apple(title, artist, album, duration)
                if apple is not None and apple.found:
                    lyr = apple
                else:
                    # Open Apple Music's lyrics panel so it writes the local cache, wait for it,
                    # then close the panel only if we opened it.
                    lyr = self._load_apple_lyrics_via_panel(key, title, artist, album, duration)
                    if lyr is None:
                        lyr = self.cache.get(title, artist, album, duration)
            except Exception as exc:
                lyr = Lyrics(error=str(exc))
            self.lyrics_ready.emit(key, lyr)

        threading.Thread(target=work, name="lyrics-fetch", daemon=True).start()

    def _on_lyrics_ready(self, key, lyr: Lyrics) -> None:
        if key != self.song_key:
            return  # song changed while loading
        self.lyrics = lyr
        self.lyrics_state = "error" if lyr.error else "ready"

    def _note_apple_load_attempt(self, key: tuple) -> None:
        if key != self._apple_load_key:
            self._apple_load_key = key
            self._apple_load_count = 0
        self._apple_load_count += 1
        self._apple_load_at = time.monotonic()

    def _load_apple_lyrics_via_panel(
        self, key: tuple, title: str, artist: str, album: str, duration: float,
    ):
        """Open the lyrics panel if needed, wait for Apple cache, then close if we opened it."""
        from .apple_lyrics_load import lyrics_panel_state, set_lyrics_panel

        self._note_apple_load_attempt(key)
        opened_by_us = False
        try:
            status = lyrics_panel_state()
            if status.get("ok") and status.get("state") != "On":
                opened = set_lyrics_panel(True)
                opened_by_us = bool(opened.get("ok") and opened.get("toggled"))
            for _ in range(12):
                time.sleep(0.5)
                apple = self.cache.get_apple(title, artist, album, duration)
                if apple is not None and apple.found:
                    return apple
            return None
        finally:
            if opened_by_us:
                try:
                    set_lyrics_panel(False)
                except Exception:
                    pass

    def _trigger_apple_lyrics_load(self, key: tuple, snap: NowPlaying) -> None:
        """One delayed retry of the lyrics-panel load if Apple lyrics are still missing."""
        if key != self._apple_load_key:
            self._apple_load_key = key
            self._apple_load_count = 0
            self._apple_load_at = 0.0
        if self._apple_load_busy:
            return
        if self._apple_load_count >= 2:
            return
        # First attempt runs inside _request_lyrics; retry only after a short wait.
        if self._apple_load_count == 0:
            return
        now = time.monotonic()
        if now - self._apple_load_at < 6.0:
            return
        self._apple_load_busy = True
        title, artist, album, duration = snap.title, snap.artist, snap.album, snap.duration

        def work() -> None:
            try:
                lyr = self._load_apple_lyrics_via_panel(key, title, artist, album, duration)
                if lyr is not None and lyr.found:
                    self.apple_lyrics_ready.emit(key, lyr)
            except Exception:
                pass
            finally:
                self._apple_load_busy = False

        threading.Thread(target=work, name="apple-lyrics-load", daemon=True).start()

    def _maybe_refresh_apple(self, key: tuple, snap: NowPlaying) -> None:
        """If Apple Music caches this song's lyrics after LRCLIB was already shown, switch to them."""
        if self._apple_checking or self.lyrics_state == "loading":
            return
        if self.lyrics is not None and self.lyrics.source == "apple":
            return
        # One delayed retry of the lyrics-panel load if Apple lyrics still missing.
        self._trigger_apple_lyrics_load(key, snap)
        now = time.monotonic()
        if now - self._apple_checked_at < 2.0:
            return
        self._apple_checked_at = now
        self._apple_checking = True
        title, artist, album, duration = snap.title, snap.artist, snap.album, snap.duration

        def work() -> None:
            try:
                lyr = self.cache.get_apple(title, artist, album, duration)
            except Exception:
                lyr = None
            self.apple_lyrics_ready.emit(key, lyr)

        threading.Thread(target=work, name="apple-lyrics", daemon=True).start()

    def _on_apple_lyrics_ready(self, key, lyr) -> None:
        self._apple_checking = False
        if key != self.song_key or lyr is None or not lyr.found:
            return
        if self.lyrics is not None and self.lyrics.source == "apple" and self.lyrics_state == "ready":
            return
        self.lyrics = lyr
        self.lyrics_state = "ready"

    # ---------- main update loop ----------
    def tick(self) -> None:
        if self.locked and self.isVisible():
            self._track_unlock_button()
        if self.isVisible():
            self._update_locked_playback()
        # Keep hover state correct even if enter/leave events were missed.
        if not self.locked and self.isVisible():
            from PySide6.QtGui import QCursor
            inside = self.frameGeometry().contains(QCursor.pos())
            if inside != self._hover and self._drag_start is None:
                self._hover = inside
                self._apply_auto_height()
                self.update()

        snap = self.watcher.snapshot()
        status = snap.status if snap.has_session else ""
        if (status != self.playback_status and time.monotonic() < getattr(self, "_optimistic_until", 0.0)
                and status in ("Playing", "Paused")):
            # Still the old state reported before the command took effect: keep the expected icon.
            status = self.playback_status
        elif status == self.playback_status:
            self._optimistic_until = 0.0
        if status != self.playback_status:
            self.playback_status = status
            self.update()
            bar = getattr(self, "locked_playback", None)
            if bar is not None and bar.isVisible():
                bar.update()
        header = ""
        rows: list[tuple[str, str]]
        key_is_current = False
        album_rows_shown = False

        if snap.error:
            rows = [(tr(self.language, "read_error"), "message"), (snap.error[:80], "dim")]
        elif not snap.has_session or not snap.title:
            rows = [(tr(self.language, "nothing_playing"), "message"), (tr(self.language, "nothing_playing_hint"), "dim")]
            self.song_key = None
            self.lyrics = None
        else:
            key = (snap.title, snap.artist, int(round(snap.duration)))
            if key != self.song_key:
                if self._candidate_key != key:
                    self._candidate_key = key
                    self._pending_since = time.time()
                elif (time.time() - self._pending_since >= 0.6 or self.song_key is None
                      or time.time() < getattr(self, "_skip_fast_until", 0.0)):
                    self.song_key = key
                    self.lyrics = None
                    self._request_lyrics(key, snap)
            song = snap.title + (f" — {snap.artist}" if snap.artist else "")
            header = song
            if snap.status == "Paused":
                header += tr(self.language, "paused")

            if key != self.song_key or self.lyrics_state == "loading" or self.lyrics is None:
                rows = [(snap.title, "current"), (snap.artist or "", "side"), (tr(self.language, "searching"), "dim")]
            elif self.lyrics_state == "error":
                rows = [(snap.title, "current"), (snap.artist or "", "side"),
                        (tr(self.language, "download_failed"), "dim")]
            elif self.lyrics.instrumental:
                # Instrumental tracks are treated as having no lyrics.
                album_rows_shown = True
                rows = self._album_artist_rows(snap, tr(self.language, "no_lyrics"))
                header = ""
            elif self.lyrics.has_synced:
                rows = self._synced_rows(snap)
                header = ""
                key_is_current = True
            elif any(p.strip() for p in self.lyrics.plain):
                # Unsynced lyrics: show album, artist and a note, not the lyric text.
                album_rows_shown = True
                rows = self._album_artist_rows(snap, tr(self.language, "unsynced"))
                header = ""
            else:
                album_rows_shown = True
                rows = self._album_artist_rows(snap, tr(self.language, "no_lyrics"))
                header = ""

            if key == self.song_key and self.lyrics_state in ("ready", "error"):
                self._maybe_refresh_apple(key, snap)

        if snap.has_session and snap.title:
            self._album = (snap.album or "").strip()
            self._artist = (snap.artist or "").strip()
            self._title = (snap.title or "").strip()
        # Optional "album-title-artist" line, centred below synced lyrics, small and faint.
        # Songs without synced lyrics get the same line, with 無時間軸 / 無歌詞 kept on its
        # own line below it. Missing album or artist (and its hyphen) is left out.
        if (self.show_album_artist and self.lyrics_on and snap.has_session and snap.title
                and self.lyrics is not None and self.lyrics_state == "ready"):
            parts = [x for x in (self._album, getattr(self, "_title", ""), self._artist) if x]
            meta = "-".join(parts)
            if key_is_current and self.lyrics.has_synced and not self.lyrics.instrumental:
                if meta:
                    rows = list(rows) + [(meta, "meta")]
            elif album_rows_shown and meta:
                note = rows[-1] if rows else ("", "dim")
                rows = [(meta, "meta"), note]

        state = (header, rows)
        if state != self._last_drawn:
            self._last_drawn = state
            self.header = header
            self.rows = rows
            self._apply_auto_height()
            self.update()

    @staticmethod
    def _album_artist_rows(snap: NowPlaying, note: str) -> list[tuple[str, str]]:
        """Album, artist, and a final note (無時間軸 / 無歌詞). No lyric text.

        Apple Music reports the album inside the artist field ("Artist — Album"),
        which media.split_artist_album already separates into snap.album.
        If no album is known, the song title is shown instead.
        """
        first = snap.album.strip() if snap.album else ""
        if not first:
            first = snap.title
        rows: list[tuple[str, str]] = [(first, "current")]
        if snap.artist:
            rows.append((snap.artist, "side"))
        rows.append((note, "dim"))
        return rows

    def _synced_rows(self, snap: NowPlaying) -> list[tuple[str, str]]:
        lines = self.lyrics.synced
        pos = snap.current_position() + self.offset
        idx = current_index(lines, pos)

        def text(i: int) -> str:
            if 0 <= i < len(lines):
                return lines[i][1] or "♪"
            return ""

        if idx < 0:
            return [("", "side"), ("♪", "current"), (text(0), "side"), (text(1), "faint")]
        return [(text(idx - 1), "side"), (text(idx), "current"),
                (text(idx + 1), "side"), (text(idx + 2), "faint")]

    # ---------- painting ----------
    def _font(self, role: str) -> QFont:
        base = 26 * self.font_scale
        sizes = {"current": base, "side": base * 0.68, "faint": base * 0.58, "meta": base * 0.58,
                 "dim": base * 0.55, "message": base * 0.8, "header": base * 0.45}
        f = QFont("Microsoft JhengHei UI")
        f.setStyleHint(QFont.SansSerif)
        f.setPixelSize(max(10, int(sizes.get(role, base))))
        f.setBold(role in ("current", "message"))
        return f

    def _colors(self, role: str) -> tuple[QColor, QColor]:
        alpha = {"current": 255, "message": 245, "side": 175, "faint": 115, "meta": 115,
                 "dim": 150, "header": 190}.get(role, 255)
        fill = QColor(self.text_color)
        fill.setAlpha(alpha)
        lum = 0.299 * fill.red() + 0.587 * fill.green() + 0.114 * fill.blue()
        if lum > 140:
            outline = QColor(0, 0, 0, 220 if role in ("current", "message") else 160)
        else:
            outline = QColor(255, 255, 255, 220 if role in ("current", "message") else 170)
        return fill, outline

    def _wrap(self, text: str, font: QFont, max_width: int, max_lines: int = 2) -> list[str]:
        if not text:
            return [""]
        fm = QFontMetrics(font)
        if fm.horizontalAdvance(text) <= max_width:
            return [text]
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
        custom = getattr(self, "outline_color", None)
        if custom is not None and custom.isValid():
            outline = QColor(custom)
            outline.setAlpha(220)
        path = QPainterPath()
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(text)
        x = rect.x() + (rect.width() - w) / 2
        y = rect.y() + (rect.height() + fm.ascent() - fm.descent()) / 2
        path.addText(x, y, font, text)
        width = 4.5 if role in ("current", "message") else 3.0
        if getattr(self, "text_outline", True):
            p.setPen(QPen(outline, width * self.font_scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.fillPath(path, fill)

    def _draw_controls(self, p: QPainter) -> None:
        # Style A 「極簡線條」: small thin-line white icons, no backgrounds or circles.
        from PySide6.QtGui import QCursor
        hovered = self._button_at(self.mapFromGlobal(QCursor.pos()))
        for name, r in self._button_rects().items():
            alpha = 255 if hovered == name else 215
            if self._pressed_button == name:
                alpha = 160
            draw_icon(p, name, r.center().x(), r.center().y(), alpha, self.lyrics_on)
        for name, r in self._playback_rects().items():
            alpha = 255 if hovered == name else 215
            if self._pressed_button == name:
                alpha = 160
            if name == "playpause":
                # Pause while playing, play otherwise (paused, stopped, or unknown).
                name = "pause" if self.playback_status == "Playing" else "play"
            draw_icon(p, name, r.center().x(), r.center().y(), alpha, self.lyrics_on, SMALL_ICON_SCALE)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setClipRect(self.rect())

        show_lyrics = self.lyrics_on
        hover_hint = self._controls_visible()

        # Background panel.
        alpha = int(round(self.bg_opacity * 255 / 100)) if show_lyrics else 0
        if hover_hint and show_lyrics:
            alpha = max(alpha, 36)  # faint hint so the hover area is visible
        if not show_lyrics and hover_hint:
            alpha = 60  # when off, hovering shows a faint panel with the switch
        if alpha > 0:
            c = QColor(self.bg_color)
            c.setAlpha(alpha)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)

        if show_lyrics:
            margin = 24
            max_width = self.width() - margin * 2
            blocks, heights = self._content_blocks()
            total = sum(heights)
            # Moved up towards the top edge (was vertically centred).
            y = self._text_top()
            for (text, role), h in zip(blocks, heights):
                self._draw_text(p, QRectF(margin, y, max_width, h), text, role)
                y += h
        elif hover_hint:
            hy = (self.height() - self._bottom_reserve()) / 2 - 16
            reserve = self._top_reserve()
            if reserve > 0 and hy < reserve:
                hy = reserve
            self._draw_text(p, QRectF(24, hy, self.width() - 48, 32),
                            tr(self.language, "lyrics_off_hint"), "dim")

        if hover_hint:
            self._draw_controls(p)
        p.end()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_click_through()
        self._update_unlock_button()

    def closeEvent(self, event) -> None:
        self._save()
        self.unlock_button.hide()
        self.locked_playback.hide()
        self.watcher.stop()
        self.cache.clear()
        super().closeEvent(event)
