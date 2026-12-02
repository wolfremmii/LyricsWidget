"""Окно настроек: слева «Общие» и список виджетов, справа страница выбранного пункта.
Страница виджета строится по описанию полей его типа (FIELDS), изменения применяются сразу."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import system
from .common import APP_NAME, DATA_DIR, VERSION
from .draw import app_icon
from .fields import build_form, hint_label as _hint
from .lyrics import cache_size, clear_cache
from .weather import fmt_temp, geocode
from .widgets import WIDGET_TYPES

QSS = """
QWidget { background: #1e1e1e; color: #e6e6e6; font-family: "Segoe UI"; font-size: 13px; }
QListWidget#nav { background: #181818; border: none; padding: 8px 6px; outline: 0; }
QListWidget#nav::item { padding: 8px 10px; border-radius: 6px; margin: 1px 0; }
QListWidget#nav::item:hover { background: #262626; }
QListWidget#nav::item:selected { background: #2f3542; color: #ffffff; }
QFrame#side { background: #181818; }
QScrollArea, QScrollArea > QWidget > QWidget { border: none; background: #1e1e1e; }
QLabel#h1 { font-size: 20px; font-weight: 600; color: #f4f4f4; }
QLabel#sub { color: #8a8a8a; }
QLabel#section { color: #8b9dc0; font-weight: 600; padding-top: 10px; }
QLabel#hint { color: #7c7c7c; font-size: 12px; }
QLineEdit, QComboBox, QDoubleSpinBox, QFontComboBox {
    background: #2a2a2a; border: 1px solid #3a3a3a; border-radius: 6px; padding: 5px 8px; min-height: 18px; }
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus { border-color: #8090ad; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #262626; border: 1px solid #3a3a3a;
    selection-background-color: #343a46; outline: 0; }
QPushButton { background: #2d2d2d; border: 1px solid #3d3d3d; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { background: #363636; border-color: #4a4a4a; }
QPushButton:pressed { background: #2a2f3a; }
QPushButton:disabled { color: #666; border-color: #2e2e2e; }
QPushButton#danger:hover { background: #4a2a2a; border-color: #6a3a3a; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #555; background: #2a2a2a; }
QCheckBox::indicator:checked { background: #8090ad; border-color: #8090ad; }
QCheckBox:disabled, QLabel:disabled { color: #666; }
QSlider::groove:horizontal { height: 4px; background: #4a4a4a; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #8090ad; border-radius: 2px; }
QSlider::handle:horizontal { background: #dce3f2; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::sub-page:horizontal:disabled { background: #444; }
QSlider::handle:horizontal:disabled { background: #666; }
QScrollBar:vertical { background: #1e1e1e; width: 8px; }
QScrollBar::handle:vertical { background: #3a3a3a; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""

GENERAL = "__general__"


class SettingsWindow(QWidget):
    def __init__(self, manager):
        super().__init__(None, Qt.Window)
        self.m = manager
        self.setWindowTitle(f"{APP_NAME} — настройки")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(QSS)
        self.resize(780, 640)
        self.setMinimumSize(640, 420)
        self._current = None
        self._building = False

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QFrame(objectName="side")
        side.setFixedWidth(220)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(8, 10, 8, 10)
        self.nav = QListWidget(objectName="nav")
        self.nav.currentItemChanged.connect(lambda cur, _prev: self._show(cur.data(Qt.UserRole) if cur else None))
        sv.addWidget(self.nav, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton("+ Добавить")
        self.btn_add.setToolTip("Добавить ещё один виджет")
        self.btn_add.clicked.connect(self._add)
        self.btn_del = QPushButton("Удалить", objectName="danger")
        self.btn_del.clicked.connect(self._delete)
        row.addWidget(self.btn_add)
        row.addWidget(self.btn_del)
        sv.addLayout(row)
        root.addWidget(side)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)

        self._fill_nav(GENERAL)

    # ───────────── навигация ─────────────
    def open(self, select: str | None = None):
        self._fill_nav(select or self._current or GENERAL)
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def showEvent(self, e):
        super().showEvent(e)
        system.dark_title_bar(self)

    def _fill_nav(self, select=None):
        self.nav.blockSignals(True)
        self.nav.clear()
        it = QListWidgetItem("⚙  Общие")
        it.setData(Qt.UserRole, GENERAL)
        self.nav.addItem(it)
        for w in self.m.cfg["widgets"]:
            if w.get("type") not in WIDGET_TYPES:
                continue
            label = "♫  " + (w.get("name") or WIDGET_TYPES[w["type"]].TITLE)
            if not w.get("enabled", True):
                label += "  (скрыт)"
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, w["id"])
            self.nav.addItem(it)
        self.nav.blockSignals(False)
        target = select or GENERAL
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == target:
                self.nav.setCurrentRow(i)
                break
        else:
            self.nav.setCurrentRow(0)
        if self.nav.currentItem() is not None:
            self._show(self.nav.currentItem().data(Qt.UserRole))

    def refresh(self, wid: str):
        """Значение поменяли не отсюда (например, из меню виджета) — перерисовать."""
        if not self.isVisible():
            return
        if wid == self._current:
            self._fill_nav(wid)
        else:
            self._update_nav_labels()

    def _update_nav_labels(self):
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            w = self.m.widget_cfg(it.data(Qt.UserRole))
            if w is not None:
                label = "♫  " + (w.get("name") or WIDGET_TYPES[w["type"]].TITLE)
                if not w.get("enabled", True):
                    label += "  (скрыт)"
                it.setText(label)

    def _show(self, key):
        if key is None:
            return
        self._current = key
        self.btn_del.setEnabled(key != GENERAL)
        page = self._general_page() if key == GENERAL else self._widget_page(key)
        if page is not None:
            old = self.scroll.takeWidget()
            if old is not None:  # deleteLater: страницу могли пересобрать из её же кнопки
                old.deleteLater()
            self.scroll.setWidget(page)

    def _page(self, title: str, subtitle: str):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(28, 22, 28, 22)
        v.setSpacing(6)
        h = QLabel(title, objectName="h1")
        v.addWidget(h)
        if subtitle:
            v.addWidget(QLabel(subtitle, objectName="sub"))
        form = QFormLayout()
        form.setContentsMargins(0, 14, 0, 0)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        v.addLayout(form)
        v.addStretch(1)
        return page, v, form

    # ───────────── «Общие» ─────────────
    def _general_page(self):
        page, v, form = self._page("Общие", f"{APP_NAME} {VERSION}")

        form.addRow(QLabel("Запуск", objectName="section"))
        auto = QCheckBox("Запускать вместе с Windows")
        auto.setChecked(system.autostart_enabled())
        auto.toggled.connect(self._set_autostart)
        form.addRow(auto)

        sc_row = QHBoxLayout()
        self.sc_label = QLabel()
        b_make = QPushButton("Создать ярлыки")
        b_make.clicked.connect(self._make_shortcuts)
        b_del = QPushButton("Убрать")
        b_del.clicked.connect(self._remove_shortcuts)
        sc_row.addWidget(self.sc_label, 1)
        sc_row.addWidget(b_make)
        sc_row.addWidget(b_del)
        form.addRow("Ярлыки", sc_row)
        self._update_shortcut_label()

        form.addRow(QLabel("Плеер", objectName="section"))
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
        form.addRow("Предпочитать", player)
        found = ", ".join(self.m.session_ids()) or "ничего"
        form.addRow("", _hint(f"Если музыка играет в нескольких программах, виджет покажет эту. "
                              f"Сейчас найдено: {found}."))

        form.addRow(QLabel("Погода", objectName="section"))
        w_on = QCheckBox("Показывать погоду, когда музыка не играет")
        w_on.setChecked(bool(self.m.general.get("weather_enabled", True)))
        w_on.toggled.connect(lambda on: self.m.set_general("weather_enabled", on))
        form.addRow(w_on)
        city_row = QHBoxLayout()
        self.city_edit = QLineEdit()
        self.city_edit.setPlaceholderText("например, Москва")
        self.city_edit.setText((self.m.general.get("weather_place") or "").split(",")[0])
        self.city_edit.returnPressed.connect(self._find_city)
        b_find = QPushButton("Найти")
        b_find.clicked.connect(self._find_city)
        city_row.addWidget(self.city_edit, 1)
        city_row.addWidget(b_find)
        form.addRow("Город", city_row)
        self.city_choice = QComboBox()
        self.city_choice.hide()
        self.city_choice.activated.connect(self._pick_city)
        form.addRow("", self.city_choice)
        self.city_label = _hint("")
        form.addRow("", self.city_label)
        self._update_city_label()

        form.addRow(QLabel("Тексты песен", objectName="section"))
        cache_row = QHBoxLayout()
        self.cache_label = QLabel()
        b_cache = QPushButton("Очистить кеш")
        b_cache.clicked.connect(self._clear_cache)
        cache_row.addWidget(self.cache_label, 1)
        cache_row.addWidget(b_cache)
        form.addRow("Кеш", cache_row)
        self._update_cache_label()

        limit = QComboBox()
        opts = [(0, "без ограничения"), (1, "1 МБ  (≈250 песен)"), (5, "5 МБ  (≈1 200 песен)"),
                (20, "20 МБ  (≈5 000 песен)"), (100, "100 МБ  (≈25 000 песен)")]
        cur = int(self.m.general.get("cache_limit_mb") or 0)
        if cur not in [v for v, _ in opts]:
            opts.append((cur, f"{cur} МБ"))
        for _v, lbl in opts:
            limit.addItem(lbl)
        limit.setCurrentIndex([v for v, _ in opts].index(cur))

        def set_limit(i):
            self.m.set_general("cache_limit_mb", opts[i][0])
            self._update_cache_label()

        limit.currentIndexChanged.connect(set_limit)
        form.addRow("Ограничение", limit)
        form.addRow("", _hint("Тексты берутся с lrclib.net и сохраняются на диск, чтобы не скачивать заново. "
                              "Когда кеш больше ограничения, удаляются тексты песен, "
                              "которые дольше всех не играли."))

        form.addRow(QLabel("Прочее", objectName="section"))
        b_dir = QPushButton("Открыть папку с настройками и логом")
        b_dir.clicked.connect(lambda: os.startfile(DATA_DIR) if hasattr(os, "startfile") else None)
        form.addRow(b_dir)
        return page

    def _set_autostart(self, on: bool):
        try:
            system.set_autostart(on)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось изменить автозапуск:\n{e}")

    def _update_shortcut_label(self):
        self.sc_label.setText("есть в «Пуске» и на рабочем столе" if system.shortcuts_exist() else "нет")

    def _make_shortcuts(self):
        self.setCursor(Qt.WaitCursor)
        ok = system.create_shortcuts()
        self.unsetCursor()
        if not ok:
            QMessageBox.warning(self, APP_NAME, "Не получилось создать ярлыки. Подробности в log.txt.")
        self._update_shortcut_label()

    def _remove_shortcuts(self):
        system.remove_shortcuts()
        self._update_shortcut_label()

    # — погода —
    def _update_city_label(self):
        g = self.m.general
        if g.get("weather_lat") is None:
            self.city_label.setText("Город не выбран — погода не показывается. Данные о погоде: open-meteo.com.")
            return
        wd = self.m.weather.current()
        now = f", сейчас {fmt_temp(wd['temp'])}" if wd else ""
        self.city_label.setText(f"Выбран: {g.get('weather_place') or '—'}{now}. Погода обновляется раз в 15 минут "
                                f"(open-meteo.com).")

    def _find_city(self):
        name = self.city_edit.text().strip()
        if not name:
            return
        self.setCursor(Qt.WaitCursor)
        try:
            found = geocode(name)
        except Exception as e:
            found = None
            QMessageBox.warning(self, APP_NAME, f"Не получилось найти город (нет интернета?):\n{e}")
        finally:
            self.unsetCursor()
        if found is None:
            return
        if not found:
            self.city_label.setText(f"«{name}» не найден. Попробуй написать иначе.")
            return
        self._city_results = found
        if len(found) == 1:
            self.city_choice.hide()
            self._pick_city(0)
            return
        self.city_choice.clear()
        for r in found:
            self.city_choice.addItem(r["place"])
        self.city_choice.show()
        self._pick_city(0)
        self.city_label.setText(self.city_label.text() + " Если не тот — выбери в списке выше.")

    def _pick_city(self, i):
        r = self._city_results[i]
        # координаты сразу обе, а потом одно изменение — оно и запускает обновление погоды
        self.m.general["weather_lat"], self.m.general["weather_lon"] = r["lat"], r["lon"]
        self.m.set_general("weather_place", r["place"])
        self._update_city_label()

    def _update_cache_label(self):
        n, size = cache_size()
        mb = size / 1024 / 1024
        self.cache_label.setText(f"песен: {n}, занято {mb:.1f} МБ" if mb >= 0.1 else
                                 f"песен: {n}, занято {size / 1024:.0f} КБ")

    def _clear_cache(self):
        clear_cache()
        self._update_cache_label()

    # ───────────── страница виджета ─────────────
    def _widget_page(self, wid: str):
        w = self.m.widget_cfg(wid)
        if w is None:
            return None
        cls = WIDGET_TYPES[w["type"]]
        page, v, form = self._page(w.get("name") or cls.TITLE, f"Тип: {cls.TITLE}")
        title_label = page.findChild(QLabel, "h1")
        holder = {}

        def set_(key, value):
            self.m.set_value(wid, key, value, source=self)
            if key == "name":
                title_label.setText(value or cls.TITLE)
                self._update_nav_labels()
            elif key == "enabled":
                self._update_nav_labels()
            holder["deps"]()

        holder["deps"] = build_form(form, cls.fields(), w, set_, lambda key: self.m.run_action(wid, key),
                                    lambda text: QLabel(text, objectName="section"))
        return page

    # ───────────── добавить / удалить ─────────────
    def _add(self):
        wid = self.m.add_widget("now_playing")
        self._fill_nav(wid)

    def _delete(self):
        wid = self._current
        w = self.m.widget_cfg(wid) if wid and wid != GENERAL else None
        if w is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(f"Удалить виджет «{w.get('name') or 'без названия'}»?")
        box.setInformativeText("Его настройки пропадут. Если нужно просто убрать с экрана — "
                               "сними галочку «Показывать виджет».")
        yes = box.addButton("Удалить", QMessageBox.AcceptRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.m.remove_widget(wid)
            self._current = None
            self._fill_nav(GENERAL)
