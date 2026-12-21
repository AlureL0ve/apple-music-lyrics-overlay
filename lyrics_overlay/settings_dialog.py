"""Secondary settings window: lyric size, colours, background opacity, lock, on/off."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QPushButton, QSlider, QVBoxLayout,
)

PRESET_COLORS = [
    ("白色", "#FFFFFF"), ("黃色", "#FFE14D"), ("青色", "#6FE3FF"),
    ("綠色", "#7CFC8A"), ("粉紅色", "#FF8AD1"), ("黑色", "#000000"),
]


class SettingsDialog(QDialog):
    def __init__(self, overlay) -> None:
        super().__init__(None)
        self.overlay = overlay
        self._syncing = False
        self.setWindowTitle("歌詞懸浮窗設定")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(380)

        root = QVBoxLayout(self)

        # --- display on/off and lock ---
        state_box = QGroupBox("開關與鎖定")
        state_layout = QVBoxLayout(state_box)
        self.chk_on = QCheckBox("顯示歌詞")
        self.chk_on.toggled.connect(self._on_toggle)
        state_layout.addWidget(self.chk_on)
        self.chk_lock = QCheckBox("鎖定（滑鼠穿透：點擊、拖動、右鍵都不會影響懸浮窗）")
        self.chk_lock.toggled.connect(self._lock_toggle)
        state_layout.addWidget(self.chk_lock)
        self.lock_hint = QLabel()
        self.lock_hint.setWordWrap(True)
        state_layout.addWidget(self.lock_hint)
        root.addWidget(state_box)

        # --- lyrics appearance ---
        look_box = QGroupBox("歌詞外觀")
        grid = QGridLayout(look_box)
        grid.addWidget(QLabel("歌詞大小"), 0, 0)
        self.sld_size = QSlider(Qt.Horizontal)
        self.sld_size.setRange(50, 300)
        self.sld_size.valueChanged.connect(self._size_changed)
        grid.addWidget(self.sld_size, 0, 1)
        self.lbl_size = QLabel()
        grid.addWidget(self.lbl_size, 0, 2)

        # --- overlay window size (independent of lyric text size) ---
        win_box = QGroupBox("懸浮窗大小（只改變視窗，不改變歌詞文字大小）")
        win_grid = QGridLayout(win_box)
        win_grid.addWidget(QLabel("視窗寬度"), 0, 0)
        self.sld_w = QSlider(Qt.Horizontal)
        self.sld_w.setRange(220, 1700)
        self.sld_w.valueChanged.connect(self._width_changed)
        win_grid.addWidget(self.sld_w, 0, 1)
        self.lbl_w = QLabel()
        win_grid.addWidget(self.lbl_w, 0, 2)
        win_grid.addWidget(QLabel("視窗高度"), 1, 0)
        self.sld_h = QSlider(Qt.Horizontal)
        self.sld_h.setRange(60, 1000)
        self.sld_h.valueChanged.connect(self._height_changed)
        win_grid.addWidget(self.sld_h, 1, 1)
        self.lbl_h = QLabel()
        win_grid.addWidget(self.lbl_h, 1, 2)
        win_grid.addWidget(QLabel("視窗比文字小時，歌詞會自動換行，超出的部分會被裁掉。"), 2, 0, 1, 3)

        grid.addWidget(QLabel("歌詞顏色"), 1, 0)
        color_row = QHBoxLayout()
        self.btn_color = QPushButton("選擇顏色…")
        self.btn_color.clicked.connect(self._pick_text_color)
        color_row.addWidget(self.btn_color)
        for name, hexcode in PRESET_COLORS:
            b = QPushButton()
            b.setToolTip(name)
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background-color: {hexcode}; border: 1px solid #888; border-radius: 4px;")
            b.clicked.connect(lambda _=False, h=hexcode: self._set_text_color(QColor(h)))
            color_row.addWidget(b)
        color_row.addStretch(1)
        grid.addLayout(color_row, 1, 1, 1, 2)
        root.addWidget(look_box)
        root.addWidget(win_box)

        # --- background ---
        bg_box = QGroupBox("背景")
        bg_grid = QGridLayout(bg_box)
        bg_grid.addWidget(QLabel("背景不透明度"), 0, 0)
        self.sld_bg = QSlider(Qt.Horizontal)
        self.sld_bg.setRange(0, 100)
        self.sld_bg.valueChanged.connect(self._bg_changed)
        bg_grid.addWidget(self.sld_bg, 0, 1)
        self.lbl_bg = QLabel()
        bg_grid.addWidget(self.lbl_bg, 0, 2)
        bg_grid.addWidget(QLabel("背景顏色"), 1, 0)
        self.btn_bg_color = QPushButton("選擇背景顏色…")
        self.btn_bg_color.clicked.connect(self._pick_bg_color)
        bg_grid.addWidget(self.btn_bg_color, 1, 1)
        hint = QLabel("0% 為完全透明，100% 為完全不透明。")
        bg_grid.addWidget(hint, 2, 0, 1, 3)
        root.addWidget(bg_box)

        # --- timing ---
        time_box = QGroupBox("歌詞時間")
        time_row = QHBoxLayout(time_box)
        b_early = QPushButton("提前 0.5 秒")
        b_early.clicked.connect(lambda: self.overlay.adjust_offset(0.5))
        b_late = QPushButton("延後 0.5 秒")
        b_late.clicked.connect(lambda: self.overlay.adjust_offset(-0.5))
        b_reset = QPushButton("重設")
        b_reset.clicked.connect(lambda: self.overlay.adjust_offset(None))
        self.lbl_offset = QLabel()
        for w in (b_early, b_late, b_reset, self.lbl_offset):
            time_row.addWidget(w)
        time_row.addStretch(1)
        root.addWidget(time_box)

        # --- bottom buttons ---
        bottom = QHBoxLayout()
        b_pos = QPushButton("移回螢幕底部中央")
        b_pos.clicked.connect(self.overlay.reset_position)
        b_def = QPushButton("恢復預設外觀")
        b_def.clicked.connect(self.overlay.reset_defaults)
        b_close = QPushButton("關閉")
        b_close.clicked.connect(self.close)
        bottom.addWidget(b_pos)
        bottom.addWidget(b_def)
        bottom.addStretch(1)
        bottom.addWidget(b_close)
        root.addLayout(bottom)

        note = QLabel("設定會自動儲存。關閉這個視窗不會結束懸浮窗。")
        root.addWidget(note)

        self.sync_from_overlay()

    # ---------- from dialog to overlay ----------
    def _on_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_lyrics_on(value)

    def _lock_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_locked(value)

    def _size_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_font_scale(value / 100.0)
        self.lbl_size.setText(f"{value}%")

    def _width_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_window_size(width=value)
        self.lbl_w.setText(f"{value}")

    def _height_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_window_size(height=value)
        self.lbl_h.setText(f"{value}")

    def _bg_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_bg_opacity(value)
        self.lbl_bg.setText("完全透明" if value == 0 else f"{value}%")

    def _set_text_color(self, color: QColor) -> None:
        self.overlay.set_text_color(color)
        self._update_color_button()

    def _pick_text_color(self) -> None:
        c = QColorDialog.getColor(self.overlay.text_color, self, "選擇歌詞顏色")
        if c.isValid():
            self._set_text_color(c)

    def _pick_bg_color(self) -> None:
        c = QColorDialog.getColor(self.overlay.bg_color, self, "選擇背景顏色")
        if c.isValid():
            self.overlay.set_bg_color(c)
            self._update_color_button()

    def _update_color_button(self) -> None:
        self.btn_color.setStyleSheet(
            f"background-color: {self.overlay.text_color.name()};"
            f"color: {'#000' if self.overlay.text_color.lightness() > 140 else '#fff'};")
        self.btn_bg_color.setStyleSheet(
            f"background-color: {self.overlay.bg_color.name()};"
            f"color: {'#000' if self.overlay.bg_color.lightness() > 140 else '#fff'};")

    # ---------- from overlay to dialog ----------
    def sync_from_overlay(self) -> None:
        o = self.overlay
        self._syncing = True
        try:
            self.chk_on.setChecked(o.lyrics_on)
            self.chk_lock.setChecked(o.locked)
            self.sld_size.setValue(int(round(o.font_scale * 100)))
            self.lbl_size.setText(f"{int(round(o.font_scale * 100))}%")
            self.sld_w.setValue(int(o.width()))
            self.lbl_w.setText(f"{o.width()}")
            self.sld_h.setValue(int(o.height()))
            self.lbl_h.setText(f"{o.height()}")
            self.sld_bg.setValue(int(o.bg_opacity))
            self.lbl_bg.setText("完全透明" if o.bg_opacity == 0 else f"{o.bg_opacity}%")
            off = o.offset
            self.lbl_offset.setText("目前：0 秒" if off == 0 else
                                    f"目前：{'提前' if off > 0 else '延後'} {abs(off):.1f} 秒")
            if o.hotkey_ok:
                self.lock_hint.setText("鎖定後要解除：按懸浮窗右上角的「解鎖」按鈕、按 Ctrl+Alt+Shift+L，"
                                       "或在系統匣（右下角）圖示按右鍵選「解除鎖定」，或在這裡取消勾選。")
            else:
                self.lock_hint.setText("鎖定後要解除：按懸浮窗右上角的「解鎖」按鈕、在系統匣（右下角）圖示按右鍵選「解除鎖定」，或在這裡取消勾選。"
                                       "（Ctrl+Alt+Shift+L 已被其他程式使用，無法註冊）")
            self._update_color_button()
        finally:
            self._syncing = False
