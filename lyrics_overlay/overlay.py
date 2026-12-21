"""Frameless, transparent, always-on-top lyrics window (v2)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import (
    QAbstractNativeEventFilter, QPoint, QRectF, Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from .lrc import current_index
from .lyrics import Lyrics, LyricsCache
from .media import MediaWatcher, NowPlaying
from .settings_dialog import SettingsDialog

PROJECT_DIR = Path(__file__).resolve().parent.parent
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
HOTKEY_TEXT = "Ctrl+Alt+Shift+L"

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
}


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


ICON_SIZE = 18.0      # thin-line icons, style A 「極簡線條」
ICON_STROKE = 1.5


def _icon_pen(alpha: int = 235) -> QPen:
    return QPen(QColor(255, 255, 255, alpha), ICON_STROKE, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def draw_icon(p: QPainter, name: str, cx: float, cy: float, alpha: int = 235,
              lyrics_on: bool = True) -> None:
    """Draw a small thin-line white icon centred at (cx, cy), about 18 px."""
    import math
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(Qt.NoBrush)
    p.setPen(_icon_pen(alpha))
    if name == "power":
        if not lyrics_on:
            p.setPen(_icon_pen(int(alpha * 0.55)))
        p.drawArc(QRectF(cx - 6.5, cy - 6.0, 13, 13), 125 * 16, 290 * 16)
        p.drawLine(QPoint(int(round(cx)), int(round(cy - 8.5))), QPoint(int(round(cx)), int(round(cy - 0.5))))
    elif name == "lock":
        p.drawRoundedRect(QRectF(cx - 6, cy - 1, 12, 8.5), 1.8, 1.8)
        p.drawArc(QRectF(cx - 3.8, cy - 8, 7.6, 9), 0, 180 * 16)
    elif name == "unlock":
        # Open padlock: shackle swung open to the right.
        p.drawRoundedRect(QRectF(cx - 6, cy - 1, 12, 8.5), 1.8, 1.8)
        path = QPainterPath()
        path.moveTo(cx - 3.2, cy - 1)
        path.lineTo(cx - 3.2, cy - 4.5)
        path.arcTo(QRectF(cx - 3.2, cy - 8.3, 7.6, 7.6), 180, -200)
        p.drawPath(path)
    elif name == "settings":
        teeth = QPainterPath()
        pts = []
        for i in range(8):
            a0 = i * math.pi / 4 - math.pi / 2
            for da, r in ((-0.20, 5.3), (-0.12, 7.6), (0.12, 7.6), (0.20, 5.3)):
                pts.append((cx + r * math.cos(a0 + da), cy + r * math.sin(a0 + da)))
        teeth.moveTo(*pts[0])
        for pt in pts[1:]:
            teeth.lineTo(*pt)
        teeth.closeSubpath()
        p.drawPath(teeth)
        p.drawEllipse(QRectF(cx - 2.6, cy - 2.6, 5.2, 5.2))
    elif name == "close":
        d = 5.5
        p.drawLine(QPoint(int(round(cx - d)), int(round(cy - d))), QPoint(int(round(cx + d)), int(round(cy + d))))
        p.drawLine(QPoint(int(round(cx + d)), int(round(cy - d))), QPoint(int(round(cx - d)), int(round(cy + d))))
    p.restore()


class UnlockButton(QWidget):
    """Small separate always-on-top window shown while the overlay is locked.

    The overlay itself is click-through when locked, so this separate window
    stays clickable and lets the user unlock from the overlay.
    """

    def __init__(self, overlay: "LyricsOverlay") -> None:
        super().__init__(None)
        self.overlay = overlay
        self.setWindowTitle("解除鎖定歌詞懸浮窗")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(30, 30)
        self.setToolTip("按一下解除鎖定")
        self.setCursor(Qt.PointingHandCursor)
        self._pressed = False

    def place(self) -> None:
        o = self.overlay
        # Same spot as the (hidden) lock / close area at the top right.
        self.move(o.x() + o.width() - self.width() - 8, o.y() + 3)

    def paintEvent(self, event) -> None:
        # Style A: only a small thin-line open-lock icon, no background, no text.
        p = QPainter(self)
        # Nearly invisible fill (alpha 1) so the whole icon area can be clicked,
        # even where no line is drawn. It does not look like a background.
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        draw_icon(p, "unlock", self.width() / 2, self.height() / 2,
                  255 if self.underMouse() or self._pressed else 225)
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


def btn_rect_hidden(btn: QWidget):
    """Geometry the unlock button would have if it were visible."""
    from PySide6.QtCore import QRect
    return QRect(btn.pos(), btn.size())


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
        self.setMouseTracking(True)

        self.settings = load_settings()
        s = self.settings
        self.font_scale = float(s.get("font_scale", DEFAULTS["font_scale"]))
        self.text_color = QColor(s.get("text_color", DEFAULTS["text_color"]))
        if not self.text_color.isValid():
            self.text_color = QColor(DEFAULTS["text_color"])
        self.bg_opacity = int(s.get("bg_opacity", DEFAULTS["bg_opacity"]))
        self.bg_color = QColor(s.get("bg_color", DEFAULTS["bg_color"]))
        self.offset = float(s.get("offset", 0.0))  # lyrics timing offset, seconds
        self.locked = bool(s.get("locked", False))
        self.lyrics_on = bool(s.get("lyrics_on", True))
        self._saved_w = int(s.get("win_width", 0) or 0)
        self._saved_h = int(s.get("win_height", 0) or 0)

        screen = QApplication.primaryScreen().availableGeometry()
        self.default_width = int(min(1100, screen.width() * 0.62))
        width = self._saved_w if self._saved_w > 0 else self.default_width
        # Older settings had no window size: keep the old look (height followed font size).
        height = self._saved_h if self._saved_h > 0 else int(250 * self.font_scale)
        self.setMinimumSize(220, 60)
        self.resize(width, height)
        if "x" in s and "y" in s:
            self.move(int(s["x"]), int(s["y"]))
            self._keep_on_screen()
        else:
            self.move(screen.x() + (screen.width() - width) // 2,
                      screen.y() + screen.height() - self.height() - 60)

        self._drag_start: QPoint | None = None
        self._hover = False
        self._pressed_button: str | None = None
        # Locked-state unlock icon: hidden unless the mouse is inside the overlay
        # and moving toward it.
        self._unlock_visible = False
        self._unlock_last_toward = 0.0
        self._last_cursor: QPoint | None = None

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

        self.settings_dialog: SettingsDialog | None = None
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
            self.hotkey_ok = bool(ctypes.windll.user32.RegisterHotKey(
                None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, ord("L")))

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)

        self.top_timer = QTimer(self)
        self.top_timer.timeout.connect(self._reassert_top)
        self.top_timer.start(3000)

        self.unlock_button = UnlockButton(self)
        self._update_unlock_button()

        self.watcher.start()

    # ---------- geometry helpers ----------
    def _wanted_height(self) -> int:
        return int(max(250 * self.font_scale, 250 * self.font_scale))

    def _button_rects(self) -> dict[str, QRectF]:
        size = 26.0   # click area; the drawn icon is about 18 px
        gap = 2.0
        top = 5.0
        names = ["power", "lock", "settings", "close"]
        total = len(names) * size + (len(names) - 1) * gap
        x = self.width() - total - 6
        rects = {}
        for n in names:
            rects[n] = QRectF(x, top, size, size)
            x += size + gap
        return rects

    def _button_at(self, pos) -> str | None:
        if not self._controls_visible():
            return None
        for name, r in self._button_rects().items():
            if r.contains(pos):
                return name
        return None

    def _controls_visible(self) -> bool:
        return self._hover and not self.locked

    # ---------- menus ----------
    def _build_menu(self) -> QMenu:
        menu = QMenu()
        act_on = QAction("顯示歌詞", menu, checkable=True)
        act_on.setChecked(self.lyrics_on)
        act_on.toggled.connect(self.set_lyrics_on)
        menu.addAction(act_on)

        lock_text = "解除鎖定" if self.locked else "鎖定（滑鼠穿透，防止誤觸）"
        if self.hotkey_ok:
            lock_text += f"\t{HOTKEY_TEXT}"
        act_lock = QAction(lock_text, menu)
        act_lock.triggered.connect(self.toggle_lock)
        menu.addAction(act_lock)

        menu.addAction("設定…（大小、顏色、背景透明度）", self.open_settings)
        menu.addSeparator()

        menu.addAction("歌詞提前 0.5 秒", lambda: self.adjust_offset(0.5))
        menu.addAction("歌詞延後 0.5 秒", lambda: self.adjust_offset(-0.5))
        menu.addAction("重設歌詞時間", lambda: self.adjust_offset(None))
        menu.addSeparator()
        menu.addAction("移回螢幕底部中央", self.reset_position)
        menu.addSeparator()
        menu.addAction("結束", self.quit)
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
        state = "已鎖定" if self.locked else "未鎖定"
        on = "歌詞顯示中" if self.lyrics_on else "歌詞已關閉"
        tip = f"Apple Music 歌詞懸浮窗（{state}，{on}）"
        if self.hotkey_ok:
            tip += f"\n{HOTKEY_TEXT}：鎖定／解除鎖定"
        self.tray.setToolTip(tip)

    # ---------- actions ----------
    def set_lyrics_on(self, value: bool) -> None:
        self.lyrics_on = bool(value)
        self._save()
        self._update_tray_tip()
        self._sync_dialog()
        self.update()

    def toggle_lock(self) -> None:
        self.set_locked(not self.locked)

    def set_locked(self, value: bool) -> None:
        self.locked = bool(value)
        self._apply_click_through()
        self._save()
        self._update_tray_tip()
        self._sync_dialog()
        self._update_unlock_button()
        self.update()
        if self.locked:
            how = "把滑鼠移到懸浮窗上並往右上角移動，會出現開鎖圖示，按一下即可解除鎖定"
            if self.hotkey_ok:
                how += f"、按 {HOTKEY_TEXT}"
            how += "，或在系統匣圖示選單選「解除鎖定」。"
            self.tray.showMessage("歌詞懸浮窗已鎖定", "其他地方的滑鼠操作不會影響懸浮窗。" + how,
                                  make_icon(), 3000)

    def _update_unlock_button(self) -> None:
        btn = getattr(self, "unlock_button", None)
        if btn is None:
            return
        if self.locked and self.isVisible():
            btn.place()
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

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if getattr(self, "unlock_button", None) is not None and self.locked:
            self.unlock_button.place()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if getattr(self, "unlock_button", None) is not None and self.locked:
            self.unlock_button.place()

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
        """Change lyric text size only; the window size is independent."""
        self.font_scale = min(3.0, max(0.5, float(value)))
        self._last_drawn = None
        self._save()
        self.update()

    def set_window_size(self, width: int | None = None, height: int | None = None) -> None:
        """Change overlay window size only; lyric text size is independent."""
        w = self.width() if width is None else int(width)
        h = self.height() if height is None else int(height)
        screen = QApplication.primaryScreen().availableGeometry()
        w = max(220, min(w, screen.width()))
        h = max(60, min(h, screen.height()))
        self.resize(w, h)
        self._keep_on_screen()
        self._update_unlock_button()
        self._last_drawn = None
        self._save()
        self.update()

    def set_text_color(self, color: QColor) -> None:
        if color.isValid():
            self.text_color = QColor(color)
            self._save()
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
        self.move(screen.x() + (screen.width() - self.width()) // 2,
                  screen.y() + screen.height() - self.height() - 60)
        self._save()

    def open_settings(self) -> None:
        if self.settings_dialog is None:
            self.settings_dialog = SettingsDialog(self)
        self._sync_dialog()
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def _sync_dialog(self) -> None:
        if self.settings_dialog is not None:
            self.settings_dialog.sync_from_overlay()

    def quit(self) -> None:
        self._save()
        self.watcher.stop()
        if sys.platform == "win32" and self.hotkey_ok:
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
        self.tray.hide()
        self.unlock_button.hide()
        QApplication.quit()

    def _save(self) -> None:
        self.settings.update({
            "x": self.x(), "y": self.y(),
            "locked": self.locked,
            "lyrics_on": self.lyrics_on,
            "offset": self.offset,
            "font_scale": round(self.font_scale, 3),
            "win_width": self.width(),
            "win_height": self.height(),
            "text_color": self.text_color.name(),
            "bg_opacity": self.bg_opacity,
            "bg_color": self.bg_color.name(),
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
        if self.isVisible():
            self.raise_()
            if self.locked and self.unlock_button.isVisible():
                self.unlock_button.raise_()

    # ---------- mouse ----------
    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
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
            self._drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_start)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._pressed_button is not None:
            btn = self._pressed_button
            self._pressed_button = None
            if self._button_at(event.position()) == btn:
                if btn == "power":
                    self.set_lyrics_on(not self.lyrics_on)
                elif btn == "lock":
                    self.set_locked(True)
                elif btn == "settings":
                    self.open_settings()
                elif btn == "close":
                    self.quit()
            return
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
        if self.locked and self.isVisible():
            self._track_unlock_button()
        # Keep hover state correct even if enter/leave events were missed.
        if not self.locked and self.isVisible():
            from PySide6.QtGui import QCursor
            inside = self.frameGeometry().contains(QCursor.pos())
            if inside != self._hover and self._drag_start is None:
                self._hover = inside
                self.update()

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
                # Instrumental tracks are treated as having no lyrics.
                rows = self._album_artist_rows(snap, "無歌詞")
                header = ""
            elif self.lyrics.has_synced:
                rows = self._synced_rows(snap)
                header = ""
            elif any(p.strip() for p in self.lyrics.plain):
                # Unsynced lyrics: show album, artist and a note, not the lyric text.
                rows = self._album_artist_rows(snap, "無時間軸")
                header = ""
            else:
                rows = self._album_artist_rows(snap, "無歌詞")
                header = ""

        state = (header, rows)
        if state != self._last_drawn:
            self._last_drawn = state
            self.header = header
            self.rows = rows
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
        sizes = {"current": base, "side": base * 0.68, "faint": base * 0.58,
                 "dim": base * 0.55, "message": base * 0.8, "header": base * 0.45}
        f = QFont("Microsoft JhengHei UI")
        f.setStyleHint(QFont.SansSerif)
        f.setPixelSize(max(10, int(sizes.get(role, base))))
        f.setBold(role in ("current", "message"))
        return f

    def _colors(self, role: str) -> tuple[QColor, QColor]:
        alpha = {"current": 255, "message": 245, "side": 175, "faint": 115,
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

    def _draw_controls(self, p: QPainter) -> None:
        # Style A 「極簡線條」: small thin-line white icons, no backgrounds or circles.
        from PySide6.QtGui import QCursor
        hovered = self._button_at(self.mapFromGlobal(QCursor.pos()))
        for name, r in self._button_rects().items():
            alpha = 255 if hovered == name else 215
            if self._pressed_button == name:
                alpha = 160
            draw_icon(p, name, r.center().x(), r.center().y(), alpha, self.lyrics_on)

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
        elif hover_hint:
            self._draw_text(p, QRectF(24, self.height() / 2 - 16, self.width() - 48, 32),
                            "歌詞已關閉，按右上角的開關重新開啟", "dim")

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
        self.watcher.stop()
        super().closeEvent(event)
