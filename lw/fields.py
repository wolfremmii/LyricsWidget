"""Settings fields built from a widget's FIELDS. Shared by the settings window and the edit panel.

kind: text | bool | choice | slider (min/max/step/unit/factor, fallback) | seconds | font | color | action
Layout: {"section": "Card title", "tab": "Tab"} starts a card (and a tab).
"hint" is a text below the field, or {value: text} to describe the chosen option of a choice.
"enabled_if": "key" follows a switch, "enabled_if": ("key", value) requires a particular value.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFontComboBox,
                               QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from .i18n import tr

ACCENT = QColor(128, 144, 173)


def hint_label(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName("hint")
    lb.setWordWrap(True)
    return lb


class Switch(QAbstractButton):
    """A pill-shaped switch instead of a checkbox, with a short animation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 22)
        self._t = 0.0
        self._anim = QVariantAnimation(self, duration=120)
        self._anim.valueChanged.connect(self._step)
        self.toggled.connect(self._animate)

    def _step(self, v):
        self._t = float(v)
        self.update()

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        self._anim.stop()
        self._t = 1.0 if on else 0.0
        self.update()

    def sizeHint(self):
        return QSize(40, 22)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off, on = QColor(60, 60, 64), ACCENT
        track = QColor(round(off.red() + (on.red() - off.red()) * self._t),
                       round(off.green() + (on.green() - off.green()) * self._t),
                       round(off.blue() + (on.blue() - off.blue()) * self._t))
        if not self.isEnabled():
            track.setAlpha(90)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, 40, 22), 11, 11)
        p.setBrush(QColor(240, 242, 246) if self.isEnabled() else QColor(120, 120, 120))
        p.drawEllipse(QRectF(2 + 18 * self._t, 2, 18, 18))


class SwitchRow(QWidget):
    """Text on the left, switch on the right; clicking the text toggles it too."""

    def __init__(self, text: str, checked: bool):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.switch = Switch()
        self.switch.setChecked(checked)
        h.addWidget(self.label, 1)
        h.addWidget(self.switch, 0, Qt.AlignVCenter)
        self.toggled = self.switch.toggled

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.switch.toggle()


def _swatch(c: QColor) -> QIcon:
    pm = QPixmap(18, 18)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor(255, 255, 255, 90))
    p.setBrush(c)
    p.drawRoundedRect(1, 1, 16, 16, 4, 4)
    p.end()
    return QIcon(pm)


def make_field(f: dict, cfg: dict, on_set, on_action) -> QWidget:
    """Creates a field editor. on_set(key, value): new value, on_action(key): action button."""
    key, kind = f.get("key"), f["kind"]
    val = cfg.get(key)
    if val is None and f.get("fallback"):
        val = cfg.get(f["fallback"])

    if kind == "text":
        e = QLineEdit(val or "")
        e.setPlaceholderText(f.get("placeholder", ""))
        e.textChanged.connect(lambda t: on_set(key, t))
        return e

    if kind == "bool":
        row = SwitchRow(f.get("text", ""), bool(val))
        row.toggled.connect(lambda on: on_set(key, on))
        return row

    if kind == "choice":
        c = QComboBox()
        opts = f["options"]
        for _v, lbl in opts:
            c.addItem(lbl)
        c.setCurrentIndex(next((i for i, (ov, _l) in enumerate(opts) if ov == val), 0))
        c.currentIndexChanged.connect(lambda i: on_set(key, opts[i][0]))
        return c

    if kind in ("slider", "percent"):
        unit = f.get("unit", "%")
        factor = f.get("factor", 0.01 if kind == "percent" else 1)
        step = f.get("step", 1)
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Horizontal)
        s.setRange(f.get("min", 0) // step, f.get("max", 100) // step)
        cur = float(val if val is not None else (1.0 if factor != 1 else 0))
        s.setValue(round(cur / factor / step))
        lbl = QLabel()
        lbl.setFixedWidth(48)
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl.setText(f"{s.value() * step}{unit}")

        def changed(x):
            lbl.setText(f"{x * step}{unit}")
            v = x * step * factor
            on_set(key, round(v, 3) if factor != 1 else int(v))

        s.valueChanged.connect(changed)
        h.addWidget(s, 1)
        h.addWidget(lbl)
        return box

    if kind == "seconds":
        sp = QDoubleSpinBox()
        sp.setRange(f.get("min", -10.0), f.get("max", 10.0))
        sp.setSingleStep(f.get("step", 0.25))
        sp.setDecimals(2)
        sp.setSuffix(tr(" s"))
        sp.setValue((val or 0) / 1000.0)
        sp.valueChanged.connect(lambda x: on_set(key, int(round(x * 1000))))
        return sp

    if kind == "font":
        fc = QFontComboBox()
        fc.setCurrentFont(QFont(val or "Segoe UI"))
        fc.currentFontChanged.connect(lambda fnt: on_set(key, fnt.family()))
        return fc

    if kind == "color":
        default = QColor(f.get("default", "#ffffff"))
        state = {"v": val}
        b = QPushButton()
        b.setStyleSheet("text-align: left; padding-left: 10px;")

        def cur_color():
            c = QColor(state["v"]) if state["v"] else default
            return c if c.isValid() else default

        def show():
            c = cur_color()
            b.setIcon(_swatch(c))
            b.setText("  " + c.name().upper() + ("" if state["v"] else tr("   · default")))

        def pick():
            old = state["v"]
            dlg = QColorDialog(cur_color(), b.window())
            dlg.setWindowTitle(tr("Color: {name}").format(name=f.get("label", "")))

            def live(c):
                if c.isValid():
                    state["v"] = c.name()
                    show()
                    on_set(key, c.name())

            dlg.currentColorChanged.connect(live)
            if dlg.exec() != QDialog.Accepted:
                state["v"] = old
                show()
                on_set(key, old)
            elif dlg.selectedColor().isValid():
                live(dlg.selectedColor())

        show()
        b.clicked.connect(pick)
        return b

    if kind == "action":
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        b = QPushButton(f.get("text", key))
        if f.get("danger"):
            b.setObjectName("danger")
        b.clicked.connect(lambda: on_action(key))
        h.addWidget(b)
        h.addStretch(1)
        return box

    return QLabel(tr("(unknown field {kind})").format(kind=kind))


def build_form(form: QFormLayout, fields: list, cfg: dict, on_set, on_action, section_label=None):
    """Fills a QFormLayout with fields. Fields with enabled_if follow the value of another field.
    Returns a function to call after every change (it updates enabled_if)."""
    deps, live_hints = [], []
    for f in fields:
        if "section" in f:
            if section_label is not None:
                form.addRow(section_label(f["section"]))
            continue
        field = make_field(f, cfg, on_set, on_action)
        label = QLabel(f["label"]) if f.get("label") else None
        if label is not None:
            form.addRow(label, field)
        else:
            form.addRow(field)  # switches and buttons take the full width
        parts = [field] + ([label] if label is not None else [])
        if f.get("hint"):
            hint = hint_label("" if isinstance(f["hint"], dict) else f["hint"])
            if isinstance(f["hint"], dict):
                live_hints.append((f, hint))
            form.addRow("", hint) if label is not None else form.addRow(hint)
            parts.append(hint)
        if f.get("enabled_if"):
            deps.append((f["enabled_if"], parts))

    def update_deps():
        for f, lb in live_hints:  # an unknown value is shown as the first option, like in the list itself
            lb.setText(f["hint"].get(cfg.get(f["key"])) or f["hint"][f["options"][0][0]])
        for dep, ws in deps:
            on = cfg.get(dep[0]) == dep[1] if isinstance(dep, tuple) else bool(cfg.get(dep))
            for x in ws:
                x.setEnabled(on)

    update_deps()
    return update_deps


def card(title: str | None = None):
    """Group card: a rounded frame with a title and a form inside. → (frame, form)"""
    frame = QFrame()
    frame.setObjectName("card")
    v = QVBoxLayout(frame)
    v.setContentsMargins(18, 14, 18, 16)
    v.setSpacing(10)
    if title:
        t = QLabel(title.upper())
        t.setObjectName("cardTitle")
        v.addWidget(t)
    form = QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(10)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    v.addLayout(form)
    return frame, form


def split_tabs(fields: list) -> list:
    """[(tab, [(card title, [fields])])] according to the section/tab markup."""
    tabs, cur_tab, cur_sec = [], None, None
    for f in fields:
        if "section" in f:
            tab = f.get("tab") or (cur_tab[0] if cur_tab else tr("General"))
            if cur_tab is None or tab != cur_tab[0]:
                cur_tab = (tab, [])
                tabs.append(cur_tab)
            cur_sec = (f["section"], [])
            cur_tab[1].append(cur_sec)
            continue
        if cur_sec is None:
            cur_tab = (tr("General"), [])
            tabs.append(cur_tab)
            cur_sec = (None, [])
            cur_tab[1].append(cur_sec)
        cur_sec[1].append(f)
    # merge tabs with the same name that are not adjacent
    merged = {}
    for name, secs in tabs:
        merged.setdefault(name, []).extend(secs)
    return list(merged.items())


def build_cards(layout, sections: list, cfg: dict, on_set, on_action):
    """Cards in a vertical layout. Returns the function that updates enabled_if."""
    updaters = []
    for title, fields in sections:
        frame, form = card(title)
        updaters.append(build_form(form, fields, cfg, on_set, on_action))
        layout.addWidget(frame)

    def update_all():
        for u in updaters:
            u()

    return update_all
