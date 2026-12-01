"""Поля настроек по описанию из FIELDS виджета. Общие для окна настроек и панели редактирования.

kind: text | bool | choice | slider (min/max/step/unit/factor, fallback) | seconds | font | color | action
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFontComboBox,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider, QWidget)


def hint_label(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName("hint")
    lb.setWordWrap(True)
    return lb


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
    """Создаёт редактор поля. on_set(key, value) — новое значение, on_action(key) — кнопка-действие."""
    key, kind = f.get("key"), f["kind"]
    val = cfg.get(key)
    if val is None and f.get("fallback"):
        val = cfg.get(f["fallback"])

    if kind == "text":
        e = QLineEdit(val or "")
        e.textChanged.connect(lambda t: on_set(key, t))
        return e

    if kind == "bool":
        c = QCheckBox(f.get("text", ""))
        c.setChecked(bool(val))
        c.toggled.connect(lambda on: on_set(key, on))
        return c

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
        sp.setSuffix(" с")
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
            b.setText("  " + c.name().upper() + ("" if state["v"] else "   · исходный"))

        def pick():
            old = state["v"]
            dlg = QColorDialog(cur_color(), b.window())
            dlg.setWindowTitle(f"Цвет: {f.get('label', '')}")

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
        b = QPushButton(f.get("text", key))
        b.clicked.connect(lambda: on_action(key))
        return b

    return QLabel(f"(неизвестное поле {kind})")


def build_form(form: QFormLayout, fields: list, cfg: dict, on_set, on_action, section_label=None):
    """Заполняет QFormLayout полями. Поля с enabled_if включаются/выключаются по значению другого поля.
    Возвращает функцию, которую надо звать после каждого изменения (обновляет enabled_if)."""
    deps = []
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
            form.addRow("", field)
        parts = [field] + ([label] if label is not None else [])
        if f.get("hint"):
            hint = hint_label(f["hint"])
            form.addRow("", hint)
            parts.append(hint)
        if f.get("enabled_if"):
            deps.append((f["enabled_if"], parts))

    def update_deps():
        for dep_key, ws in deps:
            for x in ws:
                x.setEnabled(bool(cfg.get(dep_key)))

    update_deps()
    return update_deps
