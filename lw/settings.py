"""Settings window.

Left: the logo, the "Settings" section (startup, player, weather, lyrics) and "Widgets" with a "+" button.
Right: the page of the selected item, cards with fields; a widget also has tabs
(General / Appearance / Compact mode / Lyrics) built from its FIELDS.
Changes are applied immediately.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from . import i18n, system
from .common import APP_NAME, DATA_DIR, VERSION
from .draw import C_ICON, app_icon, draw_note, draw_weather, make_icon_pixmap
from .fields import SwitchRow, build_cards, card, hint_label, split_tabs
from .i18n import tr
from .lyrics import cache_size, clear_cache
from .weather import fmt_temp, geocode
from .widgets import WIDGET_TYPES

QSS = """
QWidget { background: #1c1c1e; color: #e6e6e6; font-family: "Segoe UI"; font-size: 13px; }
QFrame#side { background: #151516; border-right: 1px solid #262628; }
QLabel#brand { font-size: 15px; font-weight: 600; color: #f4f4f4; background: transparent; }
QLabel#brandSub { color: #6f6f74; font-size: 11px; background: transparent; }
QListWidget#nav { background: transparent; border: none; outline: 0; }
QListWidget#nav::item { padding: 7px 10px; border-radius: 8px; margin: 1px 0; color: #cfcfd4; }
QListWidget#nav::item:hover { background: #222225; }
QListWidget#nav::item:selected { background: #2c3240; color: #ffffff; }
QLabel#navHead { color: #6f6f74; font-size: 11px; font-weight: 600; background: transparent; padding-left: 10px; }
QToolButton#navAdd { background: transparent; color: #a8b6d4; border: none; font-size: 16px; font-weight: 600;
    border-radius: 6px; padding: 0 6px; }
QToolButton#navAdd:hover { background: #2a2a2e; color: #ffffff; }
QPushButton#link { background: transparent; border: none; color: #8a8a90; text-align: left; padding: 6px 10px; }
QPushButton#link:hover { color: #d0d6e4; }
QScrollArea, QScrollArea > QWidget > QWidget { border: none; background: #1c1c1e; }
QLabel#h1 { font-size: 22px; font-weight: 600; color: #f4f4f4; }
QLabel#sub { color: #8a8a90; }
QLabel#hint { color: #7c7c82; font-size: 12px; }
QFrame#card { background: #232326; border: 1px solid #2c2c30; border-radius: 12px; }
QFrame#card QWidget { background: transparent; }
QLabel#cardTitle { color: #8b9dc0; font-size: 11px; font-weight: 600; }
QFrame#tabbar { background: #151516; border-radius: 10px; }
QFrame#tabbar QPushButton { background: transparent; border: none; color: #9a9aa0; padding: 7px 14px;
    border-radius: 8px; }
QFrame#tabbar QPushButton:hover { color: #e6e6e6; }
QFrame#tabbar QPushButton:checked { background: #2c3240; color: #ffffff; }
QLineEdit, QComboBox, QDoubleSpinBox, QFontComboBox {
    background: #2a2a2e; border: 1px solid #36363b; border-radius: 7px; padding: 5px 8px; min-height: 18px; }
QFrame#card QLineEdit, QFrame#card QComboBox, QFrame#card QDoubleSpinBox, QFrame#card QFontComboBox {
    background: #2a2a2e; }
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus { border-color: #8090ad; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #26262a; border: 1px solid #36363b;
    selection-background-color: #343a46; outline: 0; }
QPushButton { background: #2c2c30; border: 1px solid #3a3a3f; border-radius: 7px; padding: 6px 14px; }
QFrame#card QPushButton { background: #2c2c30; }
QPushButton:hover { background: #36363b; border-color: #4a4a50; }
QPushButton:pressed { background: #2a2f3a; }
QPushButton:disabled { color: #666; border-color: #2e2e2e; }
QPushButton#primary { background: #3b4558; border-color: #56637d; color: #ffffff; }
QPushButton#primary:hover { background: #46526a; }
QPushButton#danger { color: #e8a0a0; }
QPushButton#danger:hover { background: #4a2a2a; border-color: #6a3a3a; color: #ffd0d0; }
QSlider::groove:horizontal { height: 4px; background: #45454a; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #8090ad; border-radius: 2px; }
QSlider::handle:horizontal { background: #dce3f2; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::sub-page:horizontal:disabled { background: #444; }
QSlider::handle:horizontal:disabled { background: #666; }
QLabel:disabled { color: #5c5c60; }
QScrollBar:vertical { background: #1c1c1e; width: 8px; }
QScrollBar::handle:vertical { background: #3a3a3f; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""

# general settings sections: key → (title, icon, subtitle), translated when shown
SECTIONS = {
    "startup": ("Language and startup", "power", "Interface language, starting with Windows and shortcuts"),
    "player": ("Player", "note", "Which player to show, and cover art"),
    "weather": ("Weather", "weather", "For the idle screen and the corner of the player"),
    "lyrics": ("Lyrics", "lines", "Cache of lyrics from lrclib.net"),
}


def nav_icon(kind: str) -> QIcon:
    """Menu icons are drawn in code, in the same style as the widget."""
    pm = QPixmap(40, 40)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(C_ICON)
    pen = QPen(c, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if kind == "power":
        p.setPen(pen)
        p.drawArc(QRectF(9, 10, 22, 22), 120 * 16, 300 * 16)
        p.drawLine(QPointF(20, 6), QPointF(20, 19))
    elif kind == "note":
        draw_note(p, QPointF(19, 20), c, 1.55, 1.7)
    elif kind == "weather":
        draw_weather(p, QPointF(20, 21), "partly_day", c, 1.05, 1.9)
    elif kind == "lines":
        p.setPen(pen)
        for y, x1 in ((11, 31), (20, 27), (29, 22)):
            p.drawLine(QPointF(9, y), QPointF(x1, y))
    elif kind == "battery":
        p.setPen(QPen(QColor(255, 255, 255, 60), 3.2))
        p.drawEllipse(QRectF(8, 8, 24, 24))
        p.setPen(QPen(QColor(48, 209, 88), 3.2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(8, 8, 24, 24), 90 * 16, -250 * 16)
    elif kind == "widget":
        p.setPen(QPen(c, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(6, 10, 28, 20), 5, 5)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(10, 14, 9, 12), 2, 2)
    p.end()
    return QIcon(pm)


class SettingsWindow(QWidget):
    def __init__(self, manager):
        super().__init__(None, Qt.Window)
        self.m = manager
        self.setWindowTitle(tr("{app}: settings").format(app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(QSS)
        self.resize(860, 640)
        self.setMinimumSize(720, 480)
        self._current = None
        self._tab_of = {}         # which tab is open for each widget
        self._city_results = []

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_side())
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)
        self._fill_nav("startup")

    # ───────────── left panel ─────────────
    def _build_side(self):
        side = QFrame(objectName="side")
        side.setFixedWidth(236)
        v = QVBoxLayout(side)
        v.setContentsMargins(12, 16, 12, 12)
        v.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_icon_pixmap(64).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setStyleSheet("background: transparent;")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(QLabel(APP_NAME, objectName="brand"))
        names.addWidget(QLabel(tr("version {version}").format(version=VERSION), objectName="brandSub"))
        brand.addWidget(logo)
        brand.addSpacing(6)
        brand.addLayout(names, 1)
        v.addLayout(brand)
        v.addSpacing(12)
        self.nav = QListWidget(objectName="nav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.currentItemChanged.connect(lambda cur, _p: self._show(cur.data(Qt.UserRole)) if cur else None)
        v.addWidget(self.nav, 1)
        b_dir = QPushButton(tr("Settings and log folder"), objectName="link")
        b_dir.clicked.connect(lambda: os.startfile(DATA_DIR) if hasattr(os, "startfile") else None)
        v.addWidget(b_dir)
        return side

    def _head_item(self, text: str, add_button: bool = False):
        it = QListWidgetItem()
        it.setFlags(Qt.NoItemFlags)
        it.setSizeHint(QSize(10, 34))
        self.nav.addItem(it)
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 10, 4, 0)
        h.addWidget(QLabel(text.upper(), objectName="navHead"), 1)
        if add_button:
            b = QToolButton(objectName="navAdd")
            b.setText("+")
            b.setToolTip(tr("Add a widget"))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(self._add)
            h.addWidget(b)
        self.nav.setItemWidget(it, w)

    def _widget_label(self, w: dict) -> str:
        label = w.get("name") or WIDGET_TYPES[w["type"]].title()
        return label + (tr("  · hidden") if not w.get("enabled", True) else "")

    def _fill_nav(self, select=None):
        self.nav.blockSignals(True)
        self.nav.clear()
        self._head_item(tr("Settings"))
        for key, (title, icon, _sub) in SECTIONS.items():
            it = QListWidgetItem(nav_icon(icon), tr(title))
            it.setData(Qt.UserRole, key)
            self.nav.addItem(it)
        self._head_item(tr("Widgets"), add_button=True)
        icons = {"now_playing": nav_icon("widget"), "battery": nav_icon("battery")}
        for w in self.m.cfg["widgets"]:
            if w.get("type") in WIDGET_TYPES:
                it = QListWidgetItem(icons.get(w["type"], icons["now_playing"]), self._widget_label(w))
                it.setData(Qt.UserRole, w["id"])
                self.nav.addItem(it)
        self.nav.blockSignals(False)
        self._select(select or self._current or "startup")

    def _select(self, key):
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == key:
                self.nav.setCurrentRow(i)
                self._show(key)
                return
        self._select("startup") if key != "startup" else None

    def select_index(self, i: int):
        """The i-th selectable menu item (for screenshots: --page N)."""
        keys = [self.nav.item(j).data(Qt.UserRole) for j in range(self.nav.count())
                if self.nav.item(j).data(Qt.UserRole)]
        if 0 <= i < len(keys):
            self._select(keys[i])

    def _update_nav_labels(self):
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            w = self.m.widget_cfg(it.data(Qt.UserRole)) if it.data(Qt.UserRole) else None
            if w is not None:
                it.setText(self._widget_label(w))

    # ───────────── open / refresh ─────────────
    def open(self, select: str | None = None):
        self._fill_nav(select or self._current or "startup")
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def showEvent(self, e):
        super().showEvent(e)
        system.dark_title_bar(self)

    def refresh(self, wid: str):
        """A value was changed elsewhere (widget menu, edit panel): redraw."""
        if not self.isVisible():
            return
        if wid == self._current:
            self._show(wid)
        self._update_nav_labels()

    def _show(self, key):
        if key is None:
            return
        self._current = key
        page = self._section_page(key) if key in SECTIONS else self._widget_page(key)
        if page is None:
            return
        old = self.scroll.takeWidget()
        if old is not None:  # deleteLater: the page may be rebuilt by its own button
            old.deleteLater()
        self.scroll.setWidget(page)

    def _page(self, title: str, subtitle: str, buttons=()):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 24, 30, 24)
        v.setSpacing(14)
        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        t = QLabel(title, objectName="h1")
        titles.addWidget(t)
        if subtitle:
            titles.addWidget(QLabel(subtitle, objectName="sub"))
        head.addLayout(titles, 1)
        for b in buttons:
            head.addWidget(b, 0, Qt.AlignTop)
        v.addLayout(head)
        return page, v, t

    # ───────────── general sections ─────────────
    def _section_page(self, key):
        title, _icon, sub = SECTIONS[key]
        page, v, _t = self._page(tr(title), tr(sub))
        getattr(self, f"_sec_{key}")(v)
        v.addStretch(1)
        return page

    def _sec_startup(self, v):
        frame, form = card(tr("Language"))
        lang = QComboBox()
        for code, name in [("auto", tr("Same as Windows"))] + i18n.LANGUAGES:
            lang.addItem(name, code)
        lang.setCurrentIndex(max(0, lang.findData(self.m.general.get("language", "auto"))))
        lang.currentIndexChanged.connect(lambda i: self.m.set_general("language", lang.itemData(i)))
        form.addRow(tr("Interface language"), lang)
        v.addWidget(frame)

        frame, form = card(tr("Startup"))
        auto = SwitchRow(tr("Start with Windows"), system.autostart_enabled())
        auto.toggled.connect(self._set_autostart)
        form.addRow(auto)
        v.addWidget(frame)

        frame, form = card(tr("Shortcuts"))
        self.sc_label = QLabel()
        form.addRow(self.sc_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        b_make = QPushButton(tr("Create shortcuts"))
        b_make.clicked.connect(self._make_shortcuts)
        b_del = QPushButton(tr("Remove"))
        b_del.clicked.connect(self._remove_shortcuts)
        row.addWidget(b_make)
        row.addWidget(b_del)
        row.addStretch(1)
        form.addRow(row)
        self._update_shortcut_label()
        v.addWidget(frame)

    def _sec_player(self, v):
        frame, form = card(tr("Preferred player"))
        player = QComboBox()
        player.setEditable(True)
        names = ["Spotify"]
        for sid in self.m.session_ids():
            n = sid[:-4] if sid.lower().endswith(".exe") else sid
            if n and n not in names:
                names.append(n)
        player.addItems(names)
        player.setCurrentText(self.m.general.get("preferred_app") or "")
        player.editTextChanged.connect(lambda t: self.m.set_general("preferred_app", t.strip()))
        form.addRow(tr("Player"), player)
        found = ", ".join(self.m.session_ids()) or tr("nothing")
        form.addRow(hint_label(tr("If several applications are playing, the widget shows this one. "
                                  "Found now: {found}.").format(found=found)))
        v.addWidget(frame)

        frame, form = card(tr("Cover art"))
        hires = SwitchRow(tr("High-quality covers"), bool(self.m.general.get("hires_covers", True)))
        hires.toggled.connect(lambda on: self.m.set_general("hires_covers", on))
        form.addRow(hires)
        form.addRow(hint_label(tr("Windows provides small covers (300×300) that look blurry in full screen. The "
                                  "widget looks for the same cover in iTunes and Deezer (by title and artist) and "
                                  "uses it only if it matches the image from the player. Covers are stored on disk "
                                  "(up to {size} MB).").format(size=40)))
        v.addWidget(frame)

    def _sec_weather(self, v):
        frame, form = card(tr("Weather"))
        w_on = SwitchRow(tr("Show weather"), bool(self.m.general.get("weather_enabled", True)))
        w_on.toggled.connect(lambda on: self.m.set_general("weather_enabled", on))
        form.addRow(w_on)
        v.addWidget(frame)

        frame, form = card(tr("City"))
        row = QHBoxLayout()
        self.city_edit = QLineEdit()
        self.city_edit.setPlaceholderText(tr("for example, London"))
        self.city_edit.setText((self.m.general.get("weather_place") or "").split(",")[0])
        self.city_edit.returnPressed.connect(self._find_city)
        b_find = QPushButton(tr("Find"), objectName="primary")
        b_find.clicked.connect(self._find_city)
        row.addWidget(self.city_edit, 1)
        row.addWidget(b_find)
        form.addRow(row)
        self.city_choice = QComboBox()
        self.city_choice.hide()
        self.city_choice.activated.connect(self._pick_city)
        form.addRow(self.city_choice)
        self.city_label = hint_label("")
        form.addRow(self.city_label)
        self._update_city_label()
        v.addWidget(frame)

    def _sec_lyrics(self, v):
        frame, form = card(tr("Lyrics cache"))
        row = QHBoxLayout()
        self.cache_label = QLabel()
        b_cache = QPushButton(tr("Clear"))
        b_cache.clicked.connect(self._clear_cache)
        row.addWidget(self.cache_label, 1)
        row.addWidget(b_cache)
        form.addRow(row)
        self._update_cache_label()
        limit = QComboBox()
        opts = [(0, tr("unlimited"))] + [(mb, tr("{size} MB  (≈{songs} songs)").format(size=mb, songs=n)) for mb, n in
                                         ((1, "250"), (5, "1 200"), (20, "5 000"), (100, "25 000"))]
        cur = int(self.m.general.get("cache_limit_mb") or 0)
        if cur not in [x for x, _ in opts]:
            opts.append((cur, tr("{size} MB").format(size=cur)))
        for _x, lbl in opts:
            limit.addItem(lbl)
        limit.setCurrentIndex([x for x, _ in opts].index(cur))

        def set_limit(i):
            self.m.set_general("cache_limit_mb", opts[i][0])
            self._update_cache_label()

        limit.currentIndexChanged.connect(set_limit)
        form.addRow(tr("Limit"), limit)
        form.addRow(hint_label(tr("Lyrics come from lrclib.net and are saved to disk so they are not downloaded again. "
                                  "When the cache exceeds the limit, the lyrics of the songs played least recently "
                                  "are removed.")))
        v.addWidget(frame)

    # - startup -
    def _set_autostart(self, on: bool):
        try:
            system.set_autostart(on)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not change the startup setting:\n{error}").format(error=e))

    def _update_shortcut_label(self):
        self.sc_label.setText(tr("Shortcuts exist in the Start menu and on the desktop.") if system.shortcuts_exist()
                              else tr("There are no shortcuts."))

    def _make_shortcuts(self):
        self.setCursor(Qt.WaitCursor)
        ok = system.create_shortcuts()
        self.unsetCursor()
        if not ok:
            QMessageBox.warning(self, APP_NAME, tr("Could not create shortcuts. See log.txt for details."))
        self._update_shortcut_label()

    def _remove_shortcuts(self):
        system.remove_shortcuts()
        self._update_shortcut_label()

    # - weather -
    def _update_city_label(self):
        g = self.m.general
        if g.get("weather_lat") is None:
            self.city_label.setText(tr("No city selected, so the weather is not shown. Weather data: open-meteo.com."))
            return
        wd = self.m.weather.current()
        now = tr(", now {temp}").format(temp=fmt_temp(wd["temp"])) if wd else ""
        self.city_label.setText(tr("Selected: {place}{now}. The weather is updated every 15 minutes (open-meteo.com).")
                                .format(place=g.get("weather_place") or "—", now=now))

    def _find_city(self):
        name = self.city_edit.text().strip()
        if not name:
            return
        self.setCursor(Qt.WaitCursor)
        try:
            found = geocode(name)
        except Exception as e:
            found = None
            QMessageBox.warning(self, APP_NAME,
                                tr("Could not find the city (no internet connection?):\n{error}").format(error=e))
        finally:
            self.unsetCursor()
        if found is None:
            return
        if not found:
            self.city_label.setText(tr("“{name}” was not found. Try a different spelling.").format(name=name))
            return
        self._city_results = found
        self.city_choice.clear()
        for r in found:
            self.city_choice.addItem(r["place"])
        self.city_choice.setVisible(len(found) > 1)
        self._pick_city(0)
        if len(found) > 1:
            self.city_label.setText(self.city_label.text() + tr(" Not the right one? Choose from the list above."))

    def _pick_city(self, i):
        r = self._city_results[i]
        # both coordinates first, then a single change, which is what triggers the weather update
        self.m.general["weather_lat"], self.m.general["weather_lon"] = r["lat"], r["lon"]
        self.m.set_general("weather_place", r["place"])
        self._update_city_label()

    # - cache -
    def _update_cache_label(self):
        n, size = cache_size()
        mb = size / 1024 / 1024
        if mb >= 0.1:
            text = tr("Songs: {count}, {size} MB used").format(count=n, size=f"{mb:.1f}")
        else:
            text = tr("Songs: {count}, {size} KB used").format(count=n, size=f"{size / 1024:.0f}")
        self.cache_label.setText(text)

    def _clear_cache(self):
        clear_cache()
        self._update_cache_label()

    # ───────────── widget page ─────────────
    def _widget_page(self, wid: str):
        w = self.m.widget_cfg(wid)
        if w is None:
            return None
        cls = WIDGET_TYPES[w["type"]]
        b_edit = QPushButton(tr("✎  Edit on screen"), objectName="primary")
        b_edit.clicked.connect(lambda: self.m.edit_widget(wid))
        b_full = QPushButton(tr("⛶  Full screen"))
        b_full.clicked.connect(lambda: self.m.open_fullscreen(wid))
        page, v, title = self._page(w.get("name") or cls.title(),
                                    tr("“{title}” widget").format(title=cls.title()), (b_full, b_edit))

        tabs = split_tabs(cls.fields())
        bar = QFrame(objectName="tabbar")
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(4, 4, 4, 4)
        bh.setSpacing(2)
        group = QButtonGroup(bar)
        stack = QStackedWidget()
        updaters = []

        def set_(key, value):
            self.m.set_value(wid, key, value, source=self)
            if key == "name":
                title.setText(value or cls.title())
            if key in ("name", "enabled"):
                self._update_nav_labels()
            for u in updaters:
                u()

        def action(key):
            if key == "delete_widget":
                self._delete(wid)
            else:
                self.m.run_action(wid, key)

        for i, (tab_name, sections) in enumerate(tabs):
            b = QPushButton(tab_name)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            group.addButton(b, i)
            bh.addWidget(b)
            content = QWidget()
            cv = QVBoxLayout(content)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(14)
            updaters.append(build_cards(cv, sections, w, set_, action))
            cv.addStretch(1)
            stack.addWidget(content)
        bh.addStretch(1)
        idx = min(self._tab_of.get(wid, 0), len(tabs) - 1)
        group.button(idx).setChecked(True)
        stack.setCurrentIndex(idx)

        def switch(i):
            self._tab_of[wid] = i
            stack.setCurrentIndex(i)

        group.idClicked.connect(switch)
        v.addWidget(bar)
        v.addWidget(stack)
        v.addStretch(1)
        return page

    # ───────────── add / delete ─────────────
    def _add(self):
        """"+": choose which widget to add."""
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        for type_name, cls in WIDGET_TYPES.items():
            menu.addAction(cls.title(), lambda t=type_name: self._add_type(t))
        menu.exec(QCursor.pos())

    def _add_type(self, type_name: str):
        wid = self.m.add_widget(type_name)
        self._fill_nav(wid)

    def _delete(self, wid):
        w = self.m.widget_cfg(wid)
        if w is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(tr("Delete the “{name}” widget?").format(name=w.get("name") or WIDGET_TYPES[w["type"]].title()))
        box.setInformativeText(tr("Its settings will be lost. To simply remove it from the screen, "
                                  "turn off “Show widget”."))
        yes = box.addButton(tr("Delete"), QMessageBox.AcceptRole)
        box.addButton(tr("Cancel"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.m.remove_widget(wid)
            self._current = None
            self._fill_nav("startup")
