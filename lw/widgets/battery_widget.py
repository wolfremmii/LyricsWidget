"""Виджет «Заряд устройств» в духе виджета заряда iOS: кольца с иконками и процентами.

Что показывает: этот ноутбук, беспроводные наушники по отдельности (левый, правый, кейс — из их
Bluetooth-сообщений, см. lw/buds.py: AirPods/Beats и наушники с Google Fast Pair) и
подключённые Bluetooth-устройства, заряд которых знает Windows (наушники, мыши, клавиатуры). Два вида: «в ряд» (до 4 колец с процентами,
492×232) и «квадрат» (2×2 без процентов, 232×232).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen

from .. import system
from ..draw import C_BORDER, DEFAULT_BG, Palette, draw_bolt, draw_device, font
from .base import BaseWidget

GREEN = QColor(48, 209, 88)    # как в iOS
RED = QColor(255, 69, 58)
TRACK = QColor(255, 255, 255, 38)
LAYOUTS = {"row": (492.0, 232.0), "grid": (232.0, 232.0)}
MARGIN = 24
PARTS = (("left", "левый"), ("right", "правый"), ("case", "кейс"))


class BatteryWidget(BaseWidget):
    TYPE = "battery"
    TITLE = "Заряд устройств"
    DEFAULTS = {
        "layout": "row",            # row — в ряд с процентами; grid — квадрат 2×2
        "show_laptop": True,
        "show_buds": True,
        "show_bluetooth": True,
        "color_bg": None,
        "bg_opacity": 246 / 255,
        "corner_radius": 22,
    }
    FIELDS = [
        {"section": "Что показывать", "tab": "Устройства"},
        {"key": "show_laptop", "label": "", "kind": "bool", "text": "Этот ноутбук"},
        {"key": "show_buds", "label": "", "kind": "bool",
         "text": "Беспроводные наушники: левый, правый и кейс (когда вынуты из кейса или крышка открыта)",
         "hint": "AirPods и Beats, а также наушники с Google Fast Pair (Sony, JBL, Pixel Buds, Jabra, Bose, "
                 "Nothing и др.). Подключать их к компьютеру не обязательно, но они должны быть рядом. "
                 "У AirPods заряд виден шагом 10 %."},
        {"key": "show_bluetooth", "label": "", "kind": "bool",
         "text": "Другие Bluetooth-устройства, заряд которых знает Windows (наушники, мышь, клавиатура)"},
        {"section": "Вид", "tab": "Вид"},
        {"key": "layout", "label": "Форма", "kind": "choice",
         "options": [("row", "в ряд с процентами"), ("grid", "квадрат 2×2")]},
        {"key": "color_bg", "label": "Фон", "kind": "color", "default": DEFAULT_BG},
        {"key": "corner_radius", "label": "Скругление углов", "kind": "slider", "min": 0, "max": 40, "step": 1,
         "unit": " px"},
        {"key": "bg_opacity", "label": "Непрозрачность фона", "kind": "slider", "min": 40, "max": 100, "step": 1,
         "unit": "%", "factor": 0.01},
    ]
    EDIT_KEYS = ["layer", "size", "size_top", "layout", "color_bg", "corner_radius", "bg_opacity"]

    def __init__(self, cfg: dict, manager):
        super().__init__(cfg, manager)
        self.BASE_W, self.BASE_H = LAYOUTS.get(cfg.get("layout"), LAYOUTS["row"])
        self.pal = Palette(cfg)
        self.laptop = system.laptop_power()
        self.buds: list = []
        self.bluetooth: list = []
        self.items: list = []
        self.hover_item = None
        self.f_pct = font("Segoe UI", 30, QFont.DemiBold)
        self.f_empty = font("Segoe UI", 15)
        self._rebuild()
        self.apply_geometry()
        self.timer = QTimer(self, interval=20000)  # заряд ноутбука меняется медленно
        self.timer.timeout.connect(self._poll_laptop)
        self.timer.start()

    # ───────────── данные ─────────────
    def _poll_laptop(self):
        cur = system.laptop_power()
        if cur != self.laptop:
            self.laptop = cur
            self._rebuild()

    def on_battery(self, devices):
        self.bluetooth = devices or []
        self._rebuild()

    def on_buds(self, devices):
        self.buds = devices or []
        self._rebuild()

    # остальным виджетам нужен трек — этому нет
    def on_state(self, st): pass
    def on_cover(self, payload): pass
    def on_lyrics(self, payload): pass
    def on_failed(self, msg): pass
    def on_weather(self, data): pass
    def on_idle(self, last_track, cover_bytes): pass

    def _rebuild(self):
        """Список колец: (иконка, %, заряжается, подпись)."""
        c, items = self.cfg, []
        if c.get("show_laptop", True) and self.laptop:
            items.append(("laptop", self.laptop["level"], self.laptop["plugged"], "Этот ноутбук"))
        bluetooth = [d for d in self.bluetooth if d.get("kind") != "phone"]  # телефон не показываем
        for b in (self.buds if c.get("show_buds", True) else []):
            name = b.get("name") or "Наушники"
            # те же наушники, подключённые к компьютеру, — второй раз общим зарядом не показываем
            same = [d for d in bluetooth if d.get("kind") == "headphones" and (
                d.get("name", "").casefold() == name.casefold()
                or (b.get("source") == "apple" and any(w in d.get("name", "").casefold()
                                                       for w in ("airpods", "beats")))
                or (b.get("source") == "fastpair" and name == "Наушники"))]
            if same:
                if name == "Наушники":  # у Fast Pair имени в сообщении нет — берём у Windows
                    name = same[0].get("name") or name
                bluetooth.remove(same[0])
            if b.get("single"):
                items.append(("headphones", b["level"], b.get("charging", False), name))
                continue
            apple = b.get("source") == "apple"
            for key, word in PARTS:
                if b.get(key) is not None:
                    icon = "case" if key == "case" else ("airpod_" if apple else "bud_") + key[0]
                    items.append((icon, b[key], b.get(f"{key}_charging", False), f"{name}: {word}"))
        if c.get("show_bluetooth", True):
            for d in bluetooth:
                items.append((d.get("kind") or "other", d["level"], False, d.get("name", "")))
        self.items = items[:4]
        self.update()

    # ───────────── геометрия ─────────────
    def card_size(self) -> QSize:
        return QSize(round(self.BASE_W * self.k), round(self.BASE_H * self.k))

    def card_rect(self) -> QRect:
        s = self.card_size()
        x, y = self.cfg.get("x"), self.cfg.get("y")
        if x is None or y is None or not any(
                sc.availableGeometry().contains(int(x) + 20, int(y) + 20) for sc in QGuiApplication.screens()):
            g = QGuiApplication.primaryScreen().availableGeometry()
            return QRect(g.right() - s.width() - MARGIN + 1, g.top() + MARGIN + round(260 * self.k), s.width(),
                         s.height())
        r = QRect(int(x), int(y), s.width(), s.height())
        scr = QGuiApplication.screenAt(r.center()) or QGuiApplication.primaryScreen()
        return self.clamp_into(r, scr.availableGeometry())

    def apply_geometry(self):
        self.setGeometry(self.card_rect())
        self.update()

    def apply_config(self, key: str):
        if key == "layout":
            self.BASE_W, self.BASE_H = LAYOUTS.get(self.cfg.get("layout"), LAYOUTS["row"])
            self.apply_geometry()
        elif key in ("color_bg",):
            self.pal = Palette(self.cfg)
        elif key.startswith("show_"):
            self._rebuild()
        super().apply_config(key)

    def _slots(self):
        """Центры колец, радиус и где писать проценты."""
        n = max(1, len(self.items))
        if self.cfg.get("layout") == "grid":
            pos = [(61, 61), (171, 61), (61, 171), (171, 171)]
            if n == 1:
                pos = [(116, 116)]
            elif n == 2:
                pos = [(61, 116), (171, 116)]
            elif n == 3:
                pos = [(61, 61), (171, 61), (116, 171)]
            return [QPointF(*p) for p in pos[:n]], 42.0, None
        step = 113.0
        x0 = self.BASE_W / 2 - step * (n - 1) / 2
        return [QPointF(x0 + i * step, 94) for i in range(n)], 42.0, 178.0

    # ───────────── рисование ─────────────
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.scale(self.k, self.k)
        bg = QColor(self.pal.bg)
        bg.setAlpha(int(255 * min(1.0, max(0.0, float(self.cfg.get("bg_opacity", 246 / 255))))))
        r = max(0.0, min(60.0, float(self.cfg.get("corner_radius", 22))))
        card = QPainterPath()
        card.addRoundedRect(QRectF(0.5, 0.5, self.BASE_W - 1, self.BASE_H - 1), r, r)
        p.fillPath(card, bg)
        p.setPen(QPen(C_BORDER, 1))
        p.drawPath(card)

        if not self.items:
            p.setFont(self.f_empty)
            p.setPen(self.pal.time)
            p.drawText(QRectF(16, 0, self.BASE_W - 32, self.BASE_H), Qt.AlignCenter | Qt.TextWordWrap,
                       "Нет устройств\nс известным зарядом")
        else:
            centers, rad, text_y = self._slots()
            for (kind, level, charging, _name), c in zip(self.items, centers):
                self._paint_ring(p, c, rad, kind, level, charging, bg)
                if text_y is not None:
                    p.setFont(self.f_pct)
                    p.setPen(self.pal.title)
                    p.drawText(QRectF(c.x() - 56, text_y - 22, 112, 44), Qt.AlignCenter, f"{level}%")
        if self.editing:
            self.paint_edit_overlay(p, r)
        p.end()

    def _paint_ring(self, p, c, rad, kind, level, charging, bg):
        width = 8.5
        rect = QRectF(c.x() - rad, c.y() - rad, rad * 2, rad * 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(TRACK, width, Qt.SolidLine, Qt.FlatCap))
        p.drawEllipse(rect)
        frac = max(0.0, min(1.0, level / 100))
        color = RED if (level <= 20 and not charging) else GREEN
        if frac > 0:
            p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap if frac < 1 else Qt.FlatCap))
            p.drawArc(rect, 90 * 16, -round(360 * 16 * frac))  # от 12 часов по часовой
        draw_device(p, c, kind, self.pal.title, self.pal.bg, 1.5)
        if charging:
            draw_bolt(p, QPointF(c.x(), c.y() - rad), color, bg if bg.alpha() > 200 else self.pal.bg, 1.15)

    # ───────────── мышь ─────────────
    def on_hover_move(self, e):
        if not self.items:
            return
        pt = QPointF(e.position().x() / self.k, e.position().y() / self.k)
        centers, rad, _ = self._slots()
        hit = None
        for item, c in zip(self.items, centers):
            if math.hypot(pt.x() - c.x(), pt.y() - c.y()) <= rad + 10:
                hit = item
        if hit != self.hover_item:
            self.hover_item = hit
            self.setToolTip(f"{hit[3]}: {hit[1]}%" + (" — заряжается" if hit[2] else "") if hit else "")

    def _fill_menu(self):
        m = self.menu
        m.clear()
        lay = m.addMenu("Форма")
        for val, text in (("row", "В ряд с процентами"), ("grid", "Квадрат 2×2")):
            a = lay.addAction(text)
            a.setCheckable(True)
            a.setChecked(self.cfg.get("layout", "row") == val)
            a.triggered.connect(lambda _=False, v=val: self.set_value("layout", v))
        self.add_common_menu(m)
