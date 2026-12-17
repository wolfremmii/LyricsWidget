"""Edit mode panel: a small window next to the widget that follows it.
The fields come from EDIT_KEYS of the widget type (the same descriptions as in the settings window)."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .fields import build_form, hint_label
from .i18n import tr
from .settings import QSS
from .widgets import WIDGET_TYPES

PANEL_QSS = QSS + """
QFrame#panel { background: #1e1e1e; border: 1px solid #3a4152; border-radius: 12px; }
QFrame#panel QWidget { background: transparent; }
QFrame#panel QLineEdit, QFrame#panel QComboBox, QFrame#panel QPushButton { background: #2a2a2a; }
QFrame#panel QComboBox QAbstractItemView { background: #262626; }
QPushButton#done { background: #3b4558; border-color: #56637d; color: #ffffff; font-weight: 600; }
QPushButton#done:hover { background: #46526a; }
QLabel#ptitle { font-size: 15px; font-weight: 600; color: #f4f4f4; }
"""
GAP = 10


class EditPanel(QWidget):
    def __init__(self, manager, wid: str):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.m = manager
        self.wid = wid
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(PANEL_QSS)
        self.setFixedWidth(480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QFrame(objectName="panel")
        outer.addWidget(self.frame)
        self.body = None
        self._build()

    def _build(self):
        w = self.m.widget_cfg(self.wid)
        if w is None:
            return
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.body = QWidget()
        v = QVBoxLayout(self.body)
        v.setContentsMargins(16, 12, 16, 14)
        v.setSpacing(6)

        head = QHBoxLayout()
        title = QLabel(tr("✎  Editing"), objectName="ptitle")
        head.addWidget(title)
        head.addStretch(1)
        done = QPushButton(tr("Done"), objectName="done")
        done.clicked.connect(self.m.stop_editing)
        head.addWidget(done)
        v.addLayout(head)
        v.addWidget(hint_label(tr("Drag the widget with the mouse; pull the ↘ corner to change its size for the "
                                  "current placement. Click the note to preview the lyrics.")))

        form = QFormLayout()
        form.setContentsMargins(0, 8, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(7)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        v.addLayout(form)

        cls = WIDGET_TYPES[w["type"]]
        # the panel has no long hints and uses full labels (there are no cards with titles here)
        fields = [dict(f, hint=None, label=f.get("panel_label", f.get("label", ""))) for f in cls.edit_fields()]
        holder = {}

        def set_(key, value):
            self.m.set_value(self.wid, key, value, source=self)
            holder["deps"]()

        holder["deps"] = build_form(form, fields, w, set_, lambda key: self.m.run_action(self.wid, key))
        lay = self.frame.layout() or QVBoxLayout(self.frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.body)
        self.adjustSize()

    def refresh(self, wid: str):
        if wid == self.wid:
            self._build()
            self.follow()

    def follow(self):
        """Below the widget; if there is no room, above it; otherwise beside it."""
        win = self.m.windows.get(self.wid)
        if win is None:
            return
        self.adjustSize()
        g: QRect = win.frameGeometry()
        scr = QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        w, h = self.width(), self.height()
        x = g.right() - w + 1 if g.center().x() > a.center().x() else g.left()
        if g.bottom() + GAP + h <= a.bottom():
            y = g.bottom() + GAP
        elif g.top() - GAP - h >= a.top():
            y = g.top() - GAP - h
        else:  # beside it
            y = g.top()
            x = g.left() - GAP - w if g.center().x() > a.center().x() else g.right() + GAP
        x = min(max(x, a.left()), a.right() - w + 1)
        y = min(max(y, a.top()), a.bottom() - h + 1)
        self.move(x, y)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.m.stop_editing()
        else:
            super().keyPressEvent(e)
