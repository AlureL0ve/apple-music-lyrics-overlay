"""Secondary settings window: lyric size, colours, background opacity, lock, on/off."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QValidator
from PySide6.QtWidgets import (
    QLineEdit,
    QCheckBox, QColorDialog, QDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QComboBox, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)


from .i18n import LANGUAGES, tr

PRESET_COLORS = [
    ("color_white", "#FFFFFF"), ("color_yellow", "#FFE14D"), ("color_cyan", "#6FE3FF"),
    ("color_green", "#7CFC8A"), ("color_pink", "#FF8AD1"), ("color_black", "#000000"),
]


class ClampSpinBox(QSpinBox):
    """Number box that accepts any typed integer and clamps it to its range on Enter / focus loss."""

    def validate(self, text: str, pos: int):
        t = text.strip()
        if t in ("", "+", "-"):
            return (QValidator.Intermediate, text, pos)
        try:
            int(t)
        except ValueError:
            return (QValidator.Invalid, text, pos)
        return (QValidator.Acceptable, text, pos)

    def valueFromText(self, text: str) -> int:
        try:
            v = int(text.strip())
        except ValueError:
            return self.value()
        return min(self.maximum(), max(self.minimum(), v))

    def fixup(self, text: str) -> str:
        return str(self.valueFromText(text))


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
        state_box = QGroupBox()
        self.grp_state = state_box
        state_layout = QVBoxLayout(state_box)
        self.chk_on = QCheckBox()
        self.chk_on.toggled.connect(self._on_toggle)
        state_layout.addWidget(self.chk_on)
        self.chk_lock = QCheckBox()
        self.chk_lock.toggled.connect(self._lock_toggle)
        state_layout.addWidget(self.chk_lock)
        self.chk_snap = QCheckBox()
        self.chk_snap.toggled.connect(self._snap_toggle)
        state_layout.addWidget(self.chk_snap)
        pos_row = QHBoxLayout()
        self.lbl_pos = QLabel()
        pos_row.addWidget(self.lbl_pos)
        self.cmb_pos = QComboBox()
        from .overlay import BUTTON_POSITIONS
        for key, label in BUTTON_POSITIONS.items():
            self.cmb_pos.addItem(label, key)
        self.cmb_pos.currentIndexChanged.connect(self._pos_changed)
        pos_row.addWidget(self.cmb_pos)
        pos_row.addStretch(1)
        state_layout.addLayout(pos_row)
        lang_row = QHBoxLayout()
        self.lbl_lang = QLabel()
        lang_row.addWidget(self.lbl_lang)
        self.cmb_lang = QComboBox()
        for key, label in LANGUAGES.items():
            self.cmb_lang.addItem(label, key)
        self.cmb_lang.currentIndexChanged.connect(self._lang_changed)
        lang_row.addWidget(self.cmb_lang)
        lang_row.addStretch(1)
        state_layout.addLayout(lang_row)
        self.lock_hint = QLabel()
        self.lock_hint.setWordWrap(True)
        state_layout.addWidget(self.lock_hint)
        root.addWidget(state_box)

        # --- lyrics appearance ---
        look_box = QGroupBox()
        self.grp_look = look_box
        grid = QGridLayout(look_box)
        self.lbl_lyric_size = QLabel()
        grid.addWidget(self.lbl_lyric_size, 0, 0)
        self.sld_size = QSlider(Qt.Horizontal)
        self.sld_size.setRange(50, 300)
        self.sld_size.valueChanged.connect(self._size_changed)
        grid.addWidget(self.sld_size, 0, 1)
        self.spn_size = self._add_size_controls(grid, 0, self.sld_size, "%", 5)

        # --- overlay window size (independent of lyric text size) ---
        win_box = QGroupBox()
        self.grp_window = win_box
        win_grid = QGridLayout(win_box)
        self.lbl_win_width = QLabel()
        win_grid.addWidget(self.lbl_win_width, 0, 0)
        self.sld_w = QSlider(Qt.Horizontal)
        self.sld_w.setRange(220, 1700)
        self.sld_w.valueChanged.connect(self._width_changed)
        win_grid.addWidget(self.sld_w, 0, 1)
        self.spn_w = self._add_size_controls(win_grid, 0, self.sld_w, "px", 10)
        self.lbl_win_height = QLabel()
        win_grid.addWidget(self.lbl_win_height, 1, 0)
        self.sld_h = QSlider(Qt.Horizontal)
        self.sld_h.setRange(60, 1000)
        self.sld_h.valueChanged.connect(self._height_changed)
        win_grid.addWidget(self.sld_h, 1, 1)
        self.spn_h = self._add_size_controls(win_grid, 1, self.sld_h, "px", 10)
        note_h = QLabel()
        self.note_h = note_h
        note_h.setWordWrap(True)
        win_grid.addWidget(note_h, 2, 0, 1, 3)
        self.chk_follow = QCheckBox()
        self.chk_follow.toggled.connect(self._follow_toggle)
        win_grid.addWidget(self.chk_follow, 3, 0, 1, 3)

        self.lbl_lyric_color = QLabel()
        grid.addWidget(self.lbl_lyric_color, 1, 0)
        color_row = QHBoxLayout()
        self.btn_color = QPushButton()
        self.btn_color.clicked.connect(self._pick_text_color)
        color_row.addWidget(self.btn_color)
        self.preset_buttons = []
        for name, hexcode in PRESET_COLORS:
            b = QPushButton()
            self.preset_buttons.append((b, name))
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background-color: {hexcode}; border: 1px solid #888; border-radius: 4px;")
            b.clicked.connect(lambda _=False, h=hexcode: self._set_text_color(QColor(h)))
            color_row.addWidget(b)
        color_row.addStretch(1)
        grid.addLayout(color_row, 1, 1, 1, 2)
        # Outline on/off, inside the lyric colour area next to the colour choices.
        self.chk_outline = QCheckBox()
        self.chk_outline.toggled.connect(self._outline_toggle)
        grid.addWidget(self.chk_outline, 2, 1, 1, 2)
        root.addWidget(look_box)
        root.addWidget(win_box)

        # --- background ---
        bg_box = QGroupBox()
        self.grp_bg = bg_box
        bg_grid = QGridLayout(bg_box)
        self.lbl_bg_opacity = QLabel()
        bg_grid.addWidget(self.lbl_bg_opacity, 0, 0)
        self.sld_bg = QSlider(Qt.Horizontal)
        self.sld_bg.setRange(0, 100)
        self.sld_bg.valueChanged.connect(self._bg_changed)
        bg_grid.addWidget(self.sld_bg, 0, 1)
        self.lbl_bg = QLabel()
        bg_grid.addWidget(self.lbl_bg, 0, 2)
        self.lbl_bg_color = QLabel()
        bg_grid.addWidget(self.lbl_bg_color, 1, 0)
        self.btn_bg_color = QPushButton()
        self.btn_bg_color.clicked.connect(self._pick_bg_color)
        bg_grid.addWidget(self.btn_bg_color, 1, 1)
        hint = QLabel()
        self.hint_bg = hint
        bg_grid.addWidget(hint, 2, 0, 1, 3)
        root.addWidget(bg_box)

        # --- timing ---
        time_box = QGroupBox()
        self.grp_time = time_box
        time_row = QHBoxLayout(time_box)
        b_early = QPushButton()
        self.b_early = b_early
        b_early.clicked.connect(lambda: self.overlay.adjust_offset(0.5))
        b_late = QPushButton()
        self.b_late = b_late
        b_late.clicked.connect(lambda: self.overlay.adjust_offset(-0.5))
        b_reset = QPushButton()
        self.b_reset = b_reset
        b_reset.clicked.connect(lambda: self.overlay.adjust_offset(None))
        self.lbl_offset = QLabel()
        for w in (b_early, b_late, b_reset, self.lbl_offset):
            time_row.addWidget(w)
        time_row.addStretch(1)
        root.addWidget(time_box)

        # --- bottom buttons ---
        bottom = QHBoxLayout()
        b_pos = QPushButton()
        self.b_pos = b_pos
        b_pos.clicked.connect(self.overlay.reset_position)
        b_def = QPushButton()
        self.b_def = b_def
        b_def.clicked.connect(self.overlay.reset_defaults)
        b_close = QPushButton()
        self.b_close = b_close
        b_close.clicked.connect(self.close)
        bottom.addWidget(b_pos)
        bottom.addWidget(b_def)
        bottom.addStretch(1)
        bottom.addWidget(b_close)
        root.addLayout(bottom)

        note = QLabel()
        self.note_saved = note
        root.addWidget(note)

        self.retranslate()
        self.sync_from_overlay()
        self._install_edit_menus(self)
        # No control focused or shown as the default button when the window opens.
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)
        self.setFocusPolicy(Qt.StrongFocus)

    @staticmethod
    def _localized_edit_menu(edit: QLineEdit, lang: str):
        """Right-click menu of a text box, in the chosen language."""
        menu = edit.createStandardContextMenu()
        names = {"&Undo": "cm_undo", "&Redo": "cm_redo", "Cu&t": "cm_cut", "&Copy": "cm_copy",
                 "&Paste": "cm_paste", "Delete": "cm_delete", "Select All": "cm_select_all"}
        for a in menu.actions():
            text, _tab, shortcut = a.text().partition("\t")
            key = names.get(text)
            if key:
                label = tr(lang, key)
                a.setText(label + ("\t" + shortcut if shortcut else ""))
        return menu

    def _install_edit_menus(self, root: QWidget) -> None:
        for edit in root.findChildren(QLineEdit):
            if edit.property("localized_menu"):
                continue
            edit.setProperty("localized_menu", True)
            edit.setContextMenuPolicy(Qt.CustomContextMenu)
            edit.customContextMenuRequested.connect(
                lambda pos, e=edit: self._show_edit_menu(e, pos))

    def _show_edit_menu(self, edit: QLineEdit, pos) -> None:
        menu = self._localized_edit_menu(edit, self.overlay.language)
        menu.exec(edit.mapToGlobal(pos))
        menu.deleteLater()


    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.setFocus(Qt.OtherFocusReason)

    def retranslate(self) -> None:
        lang = self.overlay.language
        t = lambda key, **kw: tr(lang, key, **kw)
        self.setWindowTitle(t("settings_title"))
        self.grp_state.setTitle(t("grp_state"))
        self.chk_on.setText(t("chk_show"))
        self.chk_lock.setText(t("chk_lock"))
        self.chk_snap.setText(t("chk_snap"))
        self.lbl_pos.setText(t("lbl_button_pos"))
        for i in range(self.cmb_pos.count()):
            self.cmb_pos.setItemText(i, t("pos_" + str(self.cmb_pos.itemData(i))))
        self.lbl_lang.setText(t("lbl_language"))
        self.chk_follow.setText(t("chk_follow"))
        self.grp_look.setTitle(t("grp_look"))
        self.lbl_lyric_size.setText(t("lbl_lyric_size"))
        self.grp_window.setTitle(t("grp_window"))
        self.lbl_win_width.setText(t("lbl_win_width"))
        self.lbl_win_height.setText(t("lbl_win_height"))
        self.note_h.setText(t("note_height"))
        self.lbl_lyric_color.setText(t("lbl_lyric_color"))
        self.btn_color.setText(t("btn_pick_color"))
        for b, key in self.preset_buttons:
            b.setToolTip(t(key))
        self.chk_outline.setText(t("chk_outline"))
        self.grp_bg.setTitle(t("grp_bg"))
        self.lbl_bg_opacity.setText(t("lbl_bg_opacity"))
        self.lbl_bg_color.setText(t("lbl_bg_color"))
        self.btn_bg_color.setText(t("btn_pick_bg"))
        self.hint_bg.setText(t("hint_bg"))
        self.grp_time.setTitle(t("grp_time"))
        self.b_early.setText(t("btn_early"))
        self.b_late.setText(t("btn_late"))
        self.b_reset.setText(t("btn_reset"))
        self.b_pos.setText(t("btn_reset_pos"))
        self.b_def.setText(t("btn_defaults"))
        self.b_close.setText(t("btn_close"))
        self.note_saved.setText(t("note_saved"))
        for spin, step, unit in ((self.spn_size, 5, "%"), (self.spn_w, 10, "px"), (self.spn_h, 10, "px")):
            lay = spin.parentWidget().layout()
            lay.itemAt(0).widget().setToolTip(t("tip_decrease", step=step, unit=unit))
            lay.itemAt(2).widget().setToolTip(t("tip_increase", step=step, unit=unit))

    def _add_size_controls(self, grid: QGridLayout, row: int, slider: QSlider,
                           unit: str, step: int) -> "ClampSpinBox":
        """Right of a size slider: thin − button, editable number box, thin ＋ button, unit label."""
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        thin = ("QPushButton { border: 1px solid #999; border-radius: 3px; background: transparent;"
                " font-weight: 300; padding: 0px; }"
                "QPushButton:hover { border-color: #555; }"
                "QPushButton:pressed { background: rgba(128, 128, 128, 40); }")
        b_minus = QPushButton("−")
        b_plus = QPushButton("＋")
        for b in (b_minus, b_plus):
            b.setFixedSize(22, 22)
            b.setStyleSheet(thin)
            b.setAutoRepeat(True)
            b.setFocusPolicy(Qt.NoFocus)
        spin = ClampSpinBox()
        spin.setRange(slider.minimum(), slider.maximum())
        spin.setButtonSymbols(QSpinBox.NoButtons)
        spin.setAlignment(Qt.AlignCenter)
        spin.setKeyboardTracking(False)  # apply when Enter is pressed or the box loses focus
        spin.setFixedWidth(64)
        spin.setFixedHeight(22)
        lay.addWidget(b_minus)
        lay.addWidget(spin)
        lay.addWidget(b_plus)
        unit_label = QLabel(unit)
        unit_label.setMinimumWidth(18)
        lay.addWidget(unit_label)
        # Slider, typed value and −/＋ stay in sync.
        spin.valueChanged.connect(slider.setValue)
        slider.valueChanged.connect(spin.setValue)
        b_minus.clicked.connect(lambda: slider.setValue(slider.value() - step))
        b_plus.clicked.connect(lambda: slider.setValue(slider.value() + step))
        grid.addWidget(box, row, 2)
        return spin

    # ---------- from dialog to overlay ----------
    def _on_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_lyrics_on(value)

    def _lock_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_locked(value)

    def _lang_changed(self, index: int) -> None:
        if not self._syncing and index >= 0:
            self.overlay.set_language(self.cmb_lang.itemData(index))

    def _pos_changed(self, index: int) -> None:
        if not self._syncing and index >= 0:
            self.overlay.set_button_pos(self.cmb_pos.itemData(index))

    def _follow_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_follow_font(value)

    def _outline_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_text_outline(value)

    def _snap_toggle(self, value: bool) -> None:
        if not self._syncing:
            self.overlay.set_edge_snap(value)

    def _size_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_font_scale(value / 100.0)
        pass

    def _width_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_window_size(width=value)
        pass

    def _height_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_window_size(height=value)
        pass

    def _bg_changed(self, value: int) -> None:
        if not self._syncing:
            self.overlay.set_bg_opacity(value)
        self.lbl_bg.setText(tr(self.overlay.language, "transparent") if value == 0 else f"{value}%")

    def _set_text_color(self, color: QColor) -> None:
        self.overlay.set_text_color(color)
        self._update_color_button()

    def _color_dialog(self, initial: QColor, title_key: str) -> QColor:
        """Qt's own colour dialog with every label in the chosen language."""
        from PySide6.QtWidgets import QLabel, QGroupBox
        lang = self.overlay.language
        dlg = QColorDialog(initial, self)
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dlg.setWindowTitle(tr(lang, title_key))
        self._install_edit_menus(dlg)
        labels = {
            "&Basic colors": "cd_basic", "&Custom colors": "cd_custom",
            "&Pick Screen Color": "cd_pick_screen", "&Add to Custom Colors": "cd_add_custom",
            "Hu&e:": "cd_hue", "&Sat:": "cd_sat", "&Val:": "cd_val",
            "&Red:": "cd_red", "&Green:": "cd_green", "Bl&ue:": "cd_blue",
        }
        for lab in dlg.findChildren(QLabel) + dlg.findChildren(QGroupBox):
            src = lab.title() if isinstance(lab, QGroupBox) else lab.text()
            key = labels.get(src)
            if key:
                if isinstance(lab, QGroupBox):
                    lab.setTitle(tr(lang, key))
                else:
                    lab.setText(tr(lang, key))
        for b in dlg.findChildren(QPushButton):
            if b.text() == "OK":
                b.setText(tr(lang, "cd_ok"))
            elif b.text() == "&Pick Screen Color":
                b.setText(tr(lang, "cd_pick_screen"))
            elif b.text() == "&Add to Custom Colors":
                b.setText(tr(lang, "cd_add_custom"))
            elif b.text() == "Cancel":
                b.setText(tr(lang, "cd_cancel"))
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.selectedColor()
        return QColor()

    def _pick_text_color(self) -> None:
        c = self._color_dialog(self.overlay.text_color, "dlg_text_color")
        if c.isValid():
            self._set_text_color(c)

    def _pick_bg_color(self) -> None:
        c = self._color_dialog(self.overlay.bg_color, "dlg_bg_color")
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
            self.retranslate()
            li = self.cmb_lang.findData(o.language)
            self.cmb_lang.setCurrentIndex(max(0, li))
            self.chk_on.setChecked(o.lyrics_on)
            self.chk_lock.setChecked(o.locked)
            self.chk_snap.setChecked(o.edge_snap)
            self.chk_outline.setChecked(o.text_outline)
            self.chk_follow.setChecked(o.follow_font)
            # While the size follows the lyric size, window size controls are disabled.
            for spin in (self.spn_w, self.spn_h):
                lay = spin.parentWidget().layout()
                for idx in (0, 2):
                    lay.itemAt(idx).widget().setEnabled(not o.follow_font)
                spin.setEnabled(not o.follow_font)
            self.sld_w.setEnabled(not o.follow_font)
            self.sld_h.setEnabled(not o.follow_font)
            idx = self.cmb_pos.findData(o.button_pos)
            self.cmb_pos.setCurrentIndex(max(0, idx))
            self.sld_size.setValue(int(round(o.font_scale * 100)))
            self.spn_size.setValue(int(round(o.font_scale * 100)))
            self.sld_w.setValue(int(o.width()))
            self.spn_w.setValue(int(o.width()))
            # Show the height the user chose, not a temporary automatic expansion.
            self.sld_h.setValue(int(o.user_height))
            self.spn_h.setValue(int(o.user_height))
            self.sld_bg.setValue(int(o.bg_opacity))
            self.lbl_bg.setText(tr(o.language, "transparent") if o.bg_opacity == 0 else f"{o.bg_opacity}%")
            off = o.offset
            self.lbl_offset.setText(tr(o.language, "offset_zero") if off == 0 else
                                    tr(o.language, "offset_value",
                                       dir=tr(o.language, "dir_early" if off > 0 else "dir_late"),
                                       value=f"{abs(off):.1f}"))
            if o.hotkey_ok:
                self.lock_hint.setText(tr(o.language, "lock_hint", hotkey="Ctrl+Alt+Shift+L"))
            else:
                self.lock_hint.setText(tr(o.language, "lock_hint_no_hotkey", hotkey="Ctrl+Alt+Shift+L"))
            self._update_color_button()
        finally:
            self._syncing = False
