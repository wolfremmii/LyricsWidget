"""Общая основа виджетов: слой (рабочий стол / поверх окон), масштаб (свой для каждого слоя),
перетаскивание, режим редактирования (рамка + уголок для размера), меню.

Чтобы добавить новый тип виджета: унаследоваться от BaseWidget, задать TYPE, TITLE,
DEFAULTS, FIELDS (поля для окна настроек), EDIT_KEYS (что показывать на панели
редактирования), BASE_W/BASE_H и зарегистрировать класс в lw/widgets/__init__.py.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget

from ..common import APP_NAME

IS_WIN = sys.platform == "win32"
WM_WINDOWPOSCHANGING = 0x0046
SWP_NOZORDER = 0x0004
HWND_BOTTOM = 1
GRIP = 22.0          # размер зоны «уголка» в базовых координатах
MIN_SIZE, MAX_SIZE = 0.5, 2.0


class _WINDOWPOS(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("hwndInsertAfter", ctypes.c_void_p),
                ("x", ctypes.c_int), ("y", ctypes.c_int), ("cx", ctypes.c_int), ("cy", ctypes.c_int),
                ("flags", ctypes.c_uint)]


# общие для всех типов настройки
COMMON_DEFAULTS = {
    "name": "",
    "enabled": True,
    "x": None, "y": None,      # левый верхний угол полной карточки (логические пиксели)
    "size": 1.0,               # размер на рабочем столе; 1.0 = стандартный (492×232 физических пикселя)
    "size_top": None,          # размер поверх окон; None — такой же, как на рабочем столе
    "layer": "desktop",        # desktop — под окнами, на рабочем столе; top — поверх всех окон
}

# описание полей для окна настроек и панели редактирования (см. lw/fields.py)
COMMON_FIELDS = [
    {"section": "Виджет", "tab": "Основное"},
    {"key": "enabled", "label": "", "kind": "bool", "text": "Показывать виджет"},
    {"key": "name", "label": "Название", "kind": "text"},
    {"key": "layer", "label": "Где показывать", "kind": "choice",
     "options": [("desktop", "на рабочем столе"), ("top", "поверх всех окон")]},
    {"section": "Размер и место"},
    {"key": "size", "label": "На рабочем столе", "panel_label": "Размер на рабочем столе", "kind": "slider",
     "min": 50, "max": 200, "step": 5, "unit": "%", "factor": 0.01},
    {"key": "size_top", "label": "Поверх окон", "panel_label": "Размер поверх окон", "kind": "slider",
     "min": 50, "max": 200, "step": 5, "unit": "%", "factor": 0.01, "fallback": "size",
     "hint": "100% — стандартный размер. Размеры можно сделать разными: например, большой виджет "
             "на рабочем столе и маленький поверх окон во время работы."},
    {"key": "reset_position", "label": "", "kind": "action", "text": "Вернуть в правый верхний угол"},
    {"section": "Удаление"},
    {"key": "delete_widget", "label": "", "kind": "action", "text": "Удалить этот виджет", "danger": True},
]


class BaseWidget(QWidget):
    TYPE = ""
    TITLE = ""
    DEFAULTS: dict = {}
    FIELDS: list = []
    EDIT_KEYS: list = ["layer", "size", "size_top"]
    BASE_W, BASE_H = 100.0, 100.0

    def __init__(self, cfg: dict, manager):
        super().__init__(None, self.flags_for(cfg))
        self.cfg = cfg
        self.manager = manager
        self.editing = False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setWindowTitle(f"{APP_NAME}: {cfg.get('name') or self.TITLE}")
        self.press = None
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._fill_menu)
        self._screen_hooked = False

    @classmethod
    def defaults(cls) -> dict:
        d = dict(COMMON_DEFAULTS)
        d.update(cls.DEFAULTS)
        d["name"] = cls.TITLE
        return d

    @classmethod
    def fields(cls) -> list:
        return COMMON_FIELDS + cls.FIELDS

    @classmethod
    def edit_fields(cls) -> list:
        by_key = {f["key"]: f for f in cls.fields() if "key" in f}
        return [by_key[k] for k in cls.EDIT_KEYS if k in by_key]

    # ───────────── слой ─────────────
    @staticmethod
    def flags_for(cfg: dict, editing: bool = False):
        f = Qt.FramelessWindowHint | Qt.Tool
        if cfg.get("layer") == "top" or editing:  # во время редактирования — поверх, чтобы было видно
            f |= Qt.WindowStaysOnTopHint
        else:
            # на рабочем столе: под окнами и не перехватывает фокус. «Внизу» держим сами в nativeEvent,
            # а не флагом Qt WindowStaysOnBottomHint: Qt прижимает такое окно вниз всегда, и после
            # Win+D его закрывает слой рабочего стола (WorkerW), а поднять его над ним нельзя.
            f |= Qt.WindowDoesNotAcceptFocus
        return f

    @property
    def on_desktop(self) -> bool:
        return self.cfg.get("layer") != "top"

    @property
    def pinned_bottom(self) -> bool:
        # во время редактирования виджет временно поверх всего, чтобы его было видно;
        # когда на переднем плане рабочий стол (Win+D) — стоит прямо над ним, см. raise_above_desktop
        return self.on_desktop and not self.editing and not self.manager.desktop_shown

    def nativeEvent(self, event_type, message):
        # Держим окно внизу: Windows поднимает его при клике, а мы подменяем место в z-порядке.
        if IS_WIN and self.pinned_bottom:
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_WINDOWPOSCHANGING and msg.lParam:
                    wp = _WINDOWPOS.from_address(msg.lParam)
                    if not (wp.flags & SWP_NOZORDER):
                        wp.hwndInsertAfter = HWND_BOTTOM
            except Exception:
                pass
        return False, 0

    def raise_above_desktop(self, desktop_hwnd):
        """Win+D поднимает слой рабочего стола над всеми окнами. Ставим виджет сразу над ним —
        не выше остальных окон, так что обычный клик по рабочему столу ничего не перекрывает."""
        if not IS_WIN or not self.isVisible() or not self.on_desktop or self.editing:
            return
        u32 = ctypes.windll.user32
        u32.GetWindow.restype = ctypes.c_void_p
        u32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        hwnd = int(self.winId())
        prev = u32.GetWindow(ctypes.c_void_p(desktop_hwnd), 3)  # GW_HWNDPREV — окно над рабочим столом
        if prev == hwnd:
            return
        sw = u32.SetWindowPos
        sw.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        sw(hwnd, ctypes.c_void_p(prev or 0), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # над рабочим столом

    def apply_layer(self):
        geo, vis = self.geometry(), self.isVisible()
        self.setWindowFlags(self.flags_for(self.cfg, self.editing))
        self.setGeometry(geo)
        if vis:
            self.show()
        self._sync_z_order()

    def _sync_z_order(self):
        """Qt при смене флагов на лету не всегда меняет «поверх всех» в самой Windows —
        выставляем слой явно."""
        if not IS_WIN or not self.isVisible():
            return
        hwnd = int(self.winId())
        flags = 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        sw = ctypes.windll.user32.SetWindowPos
        sw.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        if self.on_desktop and not self.editing:
            sw(hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, flags)          # HWND_NOTOPMOST
            if self.manager.desktop_shown:
                self.raise_above_desktop(self.manager.desktop_hwnd)
            else:
                sw(hwnd, ctypes.c_void_p(HWND_BOTTOM), 0, 0, 0, 0, flags)
        else:
            sw(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, flags)          # HWND_TOPMOST

    # ───────────── масштаб ─────────────
    def base_scale(self) -> float:
        """Windows с масштабом экрана 125% увеличивает окно; делим на него, чтобы при
        size = 1.0 карточка была физически одного размера на любом экране (492×232 px)."""
        scr = self.screen()
        dpr = scr.devicePixelRatio() if scr else 1.0
        return min(1.0, max(0.5, 1.0 / (dpr or 1.0)))

    def size_key(self) -> str:
        return "size_top" if self.cfg.get("layer") == "top" else "size"

    def cur_size(self) -> float:
        v = self.cfg.get(self.size_key())
        if v is None:
            v = self.cfg.get("size")
        return float(v or 1.0)

    def avail_rect(self, pt=None) -> QRect:
        """Рабочая область экрана (без панели задач): под точкой pt, иначе экран окна."""
        scr = (QGuiApplication.screenAt(pt) if pt is not None else None) or self.screen() \
            or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    @property
    def k(self) -> float:
        # размер не больше экрана: иначе часть виджета неизбежно окажется за краем
        bs = self.base_scale()
        g = self.avail_rect()
        fit = min(g.width() / (self.BASE_W * bs), g.height() / (self.BASE_H * bs))
        return bs * min(self.cur_size(), fit)

    @staticmethod
    def clamp_into(r: QRect, g: QRect) -> QRect:
        """Сдвинуть прямоугольник внутрь области g (если больше — прижать к левому верхнему углу)."""
        r = QRect(r)
        r.moveLeft(max(g.left(), min(r.left(), g.right() - r.width() + 1)))
        r.moveTop(max(g.top(), min(r.top(), g.bottom() - r.height() + 1)))
        return r

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_z_order()
        if not self._screen_hooked and self.windowHandle():
            self.windowHandle().screenChanged.connect(self._on_screen_changed)
            self._screen_hooked = True

    def _on_screen_changed(self, _screen):
        # перетаскивают на другой монитор — пересчитаем, когда отпустят (иначе окно прыгнет назад)
        if self.press:
            self._relayout_after_drag = True
        else:
            self.apply_geometry()

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.editing:
            self.manager.editor_follow()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.editing:
            self.manager.editor_follow()

    # ───────────── режим редактирования ─────────────
    def set_editing(self, on: bool):
        self.editing = on
        self.press = None
        if self.on_desktop:
            self.apply_layer()  # на время редактирования — поверх окон, потом обратно вниз
        self.apply_geometry()
        if on and not self.isVisible():
            self.show()
        self._sync_z_order()
        self.update()

    def paint_edit_overlay(self, p: QPainter, radius: float):
        """Пунктирная рамка и уголок ↘ (в базовых координатах виджета)."""
        accent = QColor(150, 170, 210)
        pen = QPen(accent, 1.6, Qt.DashLine)
        pen.setDashPattern([4, 3])
        p.setOpacity(1.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.addRoundedRect(QRectF(1.5, 1.5, self.BASE_W - 3, self.BASE_H - 3), radius, radius)
        p.drawPath(path)
        # уголок: кружок с диагональными штрихами
        c = QPointF(self.BASE_W - 13, self.BASE_H - 13)
        hot = self.press and self.press.get("target") == "grip"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 255 if hot else 215))
        p.drawEllipse(c, 9, 9)
        p.setPen(QPen(QColor(30, 30, 30), 1.6, Qt.SolidLine, Qt.RoundCap))
        for d in (3.0, 6.5):
            p.drawLine(QPointF(c.x() + 4.5 - d, c.y() + 4.5), QPointF(c.x() + 4.5, c.y() + 4.5 - d))

    def edit_hit(self, pos) -> str | None:
        if not self.editing:
            return None
        x, y = pos.x() / self.k, pos.y() / self.k
        if x > self.BASE_W - GRIP - 6 and y > self.BASE_H - GRIP - 6:
            return "grip"
        return None

    def _grip_drag(self, e):
        """Тянем уголок: размер по ширине, левый верхний угол стоит на месте."""
        g = self.press["start_geo"]
        dx = e.globalPosition().x() - self.press["global"].x()
        dy = e.globalPosition().y() - self.press["global"].y()
        # берём то направление, куда тянут сильнее (с учётом пропорций карточки)
        grow_w = (g.width() + dx) / g.width()
        grow_h = (g.height() + dy) / g.height()
        grow = grow_w if abs(dx) * self.BASE_H >= abs(dy) * self.BASE_W else grow_h
        size = min(MAX_SIZE, max(MIN_SIZE, round(self.press["start_size"] * grow, 2)))
        # не растём за край экрана: левый верхний угол стоит, правый нижний — до края рабочей области
        a, bs = self.avail_rect(), self.base_scale()
        fit = min((a.right() - g.left() + 1) / (self.BASE_W * bs), (a.bottom() - g.top() + 1) / (self.BASE_H * bs))
        size = max(MIN_SIZE, min(size, int(fit * 100) / 100))
        if size != self.cur_size():
            self.cfg[self.size_key()] = size
            self.apply_geometry()

    # ───────────── переопределяется в типах ─────────────
    def apply_geometry(self):
        pass

    def on_buds(self, devices):
        """Заряд беспроводных наушников по отдельности (нужен только виджету «Заряд устройств»)."""

    def on_battery(self, devices):
        """Заряд подключённых Bluetooth-устройств."""

    def apply_config(self, key: str):
        if key == "layer":
            self.apply_layer()
            self.apply_geometry()
        elif key == "name":
            self.setWindowTitle(f"{APP_NAME}: {self.cfg.get('name') or self.TITLE}")
        elif key in ("size", "size_top"):
            self.apply_geometry()
        self.update()

    def run_action(self, name: str):
        if name == "reset_position":
            self.cfg["x"] = self.cfg["y"] = None
            self.apply_geometry()
            self.manager.notify(self.cfg["id"])

    def hit_at(self, pos) -> str:
        return "card"

    def draggable(self, target: str) -> bool:
        return True

    def on_dragged(self):
        self.cfg["x"], self.cfg["y"] = self.x(), self.y()

    def on_click(self, target: str, pos):
        pass

    def on_hover_move(self, e):
        pass

    def _fill_menu(self):
        self.menu.clear()
        self.add_common_menu(self.menu)

    def add_common_menu(self, m: QMenu):
        top = m.addAction("Поверх всех окон")
        top.setCheckable(True)
        top.setChecked(not self.on_desktop)
        top.toggled.connect(lambda on: self.set_value("layer", "top" if on else "desktop"))
        m.addSeparator()
        if self.editing:
            m.addAction("✓  Готово — выйти из редактирования", self.manager.stop_editing)
        else:
            m.addAction("✎  Редактировать…", lambda: self.manager.edit_widget(self.cfg["id"]))
        m.addAction("Настройки…", lambda: self.manager.open_settings(self.cfg["id"]))
        m.addAction("Скрыть виджет", lambda: self.set_value("enabled", False))
        m.addAction("Выход", self.manager.quit)

    def set_value(self, key, value):
        self.manager.set_value(self.cfg["id"], key, value)

    # ───────────── мышь ─────────────
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        target = self.edit_hit(e.position()) or self.hit_at(e.position())
        self.press = {"target": target, "global": e.globalPosition().toPoint(),
                      "win": self.pos(), "moved": False}
        if target == "grip":
            self.cfg["x"], self.cfg["y"] = self.x(), self.y()
            self.press["start_geo"] = self.geometry()
            self.press["start_size"] = self.cur_size()
        self.update()

    def mouseMoveEvent(self, e):
        if self.press:
            if self.press["target"] == "grip":
                self._grip_drag(e)
                return
            d: QPoint = e.globalPosition().toPoint() - self.press["global"]
            if not self.press["moved"] and d.manhattanLength() > 5:
                self.press["moved"] = True
            if self.press["moved"] and self.draggable(self.press["target"]):
                # внутри рабочей области экрана под курсором (на другой монитор перетащить можно)
                r = QRect(self.press["win"] + d, self.size())
                self.move(self.clamp_into(r, self.avail_rect(QCursor.pos())).topLeft())
        else:
            if self.edit_hit(e.position()) == "grip":
                self.setCursor(Qt.SizeFDiagCursor)
                return
            self.on_hover_move(e)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.press:
            return
        pr, self.press = self.press, None
        if pr["target"] == "grip":
            self.manager.notify(self.cfg["id"])
        elif pr["moved"] and self.draggable(pr["target"]):
            self.on_dragged()
            if getattr(self, "_relayout_after_drag", False):  # переехали на другой монитор
                self._relayout_after_drag = False
                self.apply_geometry()
            self.manager.notify(self.cfg["id"])
        else:
            self.on_click(pr["target"], e.position())
        self.update()

    def contextMenuEvent(self, e):
        self.menu.popup(e.globalPos())
