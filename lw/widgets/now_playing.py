"""Now playing widget: player card / synchronized lyrics + compact bar.

The card layout uses base coordinates 492×232; scaling is done with painter.scale(k).
Colors come from Palette (draw.py): without user settings it is the standard theme.
The default look is verified pixel by pixel (see DEVELOPMENT.md), change it deliberately.
"""
from __future__ import annotations

import bisect
import time

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath, QPen, \
    QPixmap, QTextLayout, QTextOption

from ..draw import (C_BORDER, DEFAULT_ACCENT, DEFAULT_BG, DEFAULT_TEXT, Palette, _mix, crop_spotify_thumb, draw_expand,
                    draw_headphones, draw_next,
                    draw_note, draw_pause, draw_play, draw_play_disc, draw_prev, draw_repeat, draw_skip, draw_weather,
                    fmt_time, font)
from .. import lyrics as lyrics_mod
from .. import styles
from ..i18n import format_date, tr
from ..lyrics import Lyrics
from ..media import TrackState
from ..weather import fmt_temp, weather_kind
from .base import BaseWidget

# card
W, H = 492.0, 232.0
COVER = QRectF(21, 21, 190, 190)
COL_X0, COL_X1 = 228.0, 472.0
NOTE_C = QPointF(457, 36)
BAR_Y = 128.0
CTRL_Y = 186.0
BTN = {"repeat": QPointF(295, CTRL_Y), "prev": QPointF(331, CTRL_Y),
       "toggle": QPointF(367, CTRL_Y), "next": QPointF(403, CTRL_Y)}
FULL_BTN = QPointF(COVER.right() - 20, COVER.bottom() - 20)  # "full screen": in the corner of the cover,
FULL_R = 14.0                                                # visible only when hovering over the widget
# the same column in the "cover" and "green" styles (styles.py): the play button is a disc in the center
STYLED_CTRL_Y = 184.0
STYLED_BTN = {"prev": QPointF(306, STYLED_CTRL_Y), "toggle": QPointF(350, STYLED_CTRL_Y),
              "next": QPointF(394, STYLED_CTRL_Y), "repeat": QPointF(440, STYLED_CTRL_Y)}
DISC_R = 20.0
LYR_X, LYR_W = 32.0, 410.0
LYR_ANCHOR = 104.0
LYR_GAP = 10.5
LYR_PX = 19            # lyrics font size
LYR_GROW = 0.04        # the current line grows slightly
LYR_WRAP = LYR_W / (1 + LYR_GROW)  # wrap with a margin so that the enlarged line still fits
EMPH_SEC = 0.32        # duration of the highlight transition between lines
SPRING_K = 70.0        # scrolling spring: smooth acceleration and braking without overshoot


def spring_step(x: float, v: float, target: float, dt: float, k: float = SPRING_K):
    """Critically damped spring: moves x smoothly towards target. → (x, v)"""
    c = 2.0 * k ** 0.5
    steps = max(1, int(dt / 0.008) + 1)
    h = dt / steps
    for _ in range(steps):
        v += (k * (target - x) - c * v) * h
        x += v * h
    return x, v


BOLD_PEN = 1.0         # weight of the current line: an outline stroke that grows smoothly from 0


def text_path(text: str, fnt: QFont, width: float):
    """Wrapped text as a vector outline (QPainterPath) and its height. The outline allows a line
    to become bold gradually with a stroke, without overlaying the regular and bold fonts."""
    lay = QTextLayout(text, fnt)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WordWrap)
    lay.setTextOption(opt)
    lay.beginLayout()
    lines, y = [], 0.0
    while True:
        line = lay.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        line.setPosition(QPointF(0, y))
        y += line.height()
        lines.append(line)
    lay.endLayout()
    path = QPainterPath()
    for line in lines:
        s = text[line.textStart(): line.textStart() + line.textLength()].rstrip()
        if s:
            path.addText(QPointF(line.position().x(), line.position().y() + line.ascent()), fnt, s)
    return path, y


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def step_emphasis(emph: dict, cur: int, dt: float, sec: float = EMPH_SEC) -> bool:
    """Smooth highlight: the value of the current line rises to 1, the others fall to 0.
    Returns True while something is changing."""
    if cur >= 0 and cur not in emph:
        emph[cur] = 0.0
    moving = False
    for i in list(emph):
        tgt = 1.0 if i == cur else 0.0
        v = emph[i]
        v = min(tgt, v + dt / sec) if v < tgt else max(tgt, v - dt / sec)
        if v <= 0.0 and i != cur:
            del emph[i]
            continue
        emph[i] = v
        moving = moving or v != tgt
    return moving

# compact bar
SW, SH = 300.0, 48.0
S_COVER = QRectF(7, 7, 34, 34)
S_X0, S_X1 = 51.0, SW - 14.0
S_BAR_Y = 41.5
# equalizer on the right side of the bar while music is playing
EQ_X0, EQ_BOTTOM, EQ_W, EQ_STEP, EQ_MAX = SW - 30.0, 33.0, 3.0, 5.5, 17.0
EQ_WAVES = ((7.1, 0.0, 11.3, 1.7), (9.4, 2.1, 5.9, 0.4), (6.3, 4.2, 13.1, 2.9))  # bar frequencies and phases


def eq_height(i: int, t: float) -> float:
    """0…1: a mix of two sine waves with different frequencies that looks like a live equalizer."""
    import math
    w1, p1, w2, p2 = EQ_WAVES[i]
    v = 0.5 + 0.32 * math.sin(t * w1 + p1) + 0.18 * math.sin(t * w2 + p2)
    return min(1.0, max(0.0, v))

MARGIN = 24  # default distance from the screen edge
COLOR_KEYS = ("color_bg", "color_text", "color_accent")

# idle screen: clock, date, weather, last track
I_COVER = QRectF(32, 156, 52, 52)
I_TEXT_X = 98.0
I_PLAY = QPointF(447, 182)


class NowPlayingWidget(BaseWidget):
    TYPE = "now_playing"
    TITLE = "Now Playing"
    BASE_W, BASE_H = W, H
    DEFAULTS = {
        "style": styles.STANDARD,
        "fullscreen_style": styles.STANDARD,
        "font_family": "Segoe UI",
        "bg_opacity": 246 / 255,       # opacity of the card background
        "corner_radius": 15,           # corner radius of the card
        "color_bg": None,              # None: colors of the standard theme
        "color_text": None,
        "color_accent": None,
        "lyrics_offset_ms": 0,         # >0: lyrics earlier, <0: later
        "start_in_lyrics": False,
        "compact": False,              # collapse into a bar
        "compact_expand": "hover",     # hover: expand on hover, click: expand on click
        "compact_opacity": 0.75,       # opacity of the bar
        "weather_in_player": True,     # small weather indicator in the corner of the player
        "battery_in_player": True,     # battery of connected Bluetooth headphones in the corner of the player
    }
    FIELDS = [
        {"section": "Style", "tab": "Appearance"},
        {"key": "style", "label": "Player and lyrics", "panel_label": "Style", "kind": "choice",
         "options": styles.STYLE_OPTIONS},
        {"key": "fullscreen_style", "label": "Full screen", "kind": "choice", "options": styles.STYLE_OPTIONS,
         "hint": "“Cover color” changes the background with every song"},
        {"section": "Colors of the standard style"},
        {"key": "color_bg", "label": "Background", "kind": "color", "default": DEFAULT_BG,
         "enabled_if": ("style", styles.STANDARD)},
        {"key": "color_accent", "label": "Accent", "kind": "color", "default": DEFAULT_ACCENT,
         "enabled_if": ("style", styles.STANDARD),
         "hint": "progress bar, current lyrics line, repeat button"},
        {"key": "color_text", "label": "Text", "kind": "color", "default": DEFAULT_TEXT,
         "enabled_if": ("style", styles.STANDARD),
         "hint": "title and buttons; the artist, time and lyrics lines use shades of this color"},
        {"key": "reset_colors", "label": "", "kind": "action", "text": "Reset colors",
         "enabled_if": ("style", styles.STANDARD)},
        {"section": "Shape and font"},
        {"key": "corner_radius", "label": "Corner radius", "kind": "slider", "min": 0, "max": 40, "step": 1,
         "unit": " px"},
        {"key": "bg_opacity", "label": "Background opacity", "kind": "slider", "min": 40, "max": 100, "step": 1,
         "unit": "%", "factor": 0.01},
        {"key": "font_family", "label": "Font", "kind": "font"},
        {"key": "weather_in_player", "label": "", "kind": "bool",
         "text": "Small weather indicator in the corner of the player"},
        {"key": "battery_in_player", "label": "", "kind": "bool",
         "text": "Bluetooth headphones battery in the corner of the player (when connected)"},
        {"section": "Compact bar", "tab": "Compact mode"},
        {"key": "compact", "label": "", "kind": "bool",
         "text": "Collapse into a small translucent bar when not in use"},
        {"key": "compact_expand", "label": "Expand", "kind": "choice", "enabled_if": "compact",
         "options": [("hover", "on hover"), ("click", "on click")]},
        {"key": "compact_opacity", "label": "Bar opacity", "kind": "slider",
         "min": 25, "max": 100, "step": 5, "unit": "%", "factor": 0.01, "enabled_if": "compact"},
        {"section": "Lyrics", "tab": "Lyrics"},
        {"key": "start_in_lyrics", "label": "Show at startup", "kind": "choice",
         "options": [(False, "player"), (True, "lyrics")]},
        {"key": "lyrics_offset_ms", "label": "Lyrics offset", "kind": "seconds", "min": -5.0, "max": 5.0,
         "step": 0.25, "hint": "above zero: lines appear earlier; below zero: later"},
    ]
    EDIT_KEYS = ["style", "layer", "size", "size_top", "color_bg", "color_accent", "color_text", "reset_colors",
                 "corner_radius", "bg_opacity", "compact"]

    def __init__(self, cfg: dict, manager):
        super().__init__(cfg, manager)
        self.state = TrackState(stamp=time.monotonic())
        self.base_pos, self.base_t = 0.0, time.monotonic()
        self.cover_src: QImage | None = None
        self.cover: QPixmap | None = None
        self.lyrics = Lyrics("none")
        self.lyr_layout: list = []
        self.lyr_total = 0.0
        self.scroll = 0.0
        self.scroll_v = 0.0             # scrolling speed (spring)
        self.emph: dict = {}            # smooth line highlight: index → 0..1
        self.manual_scroll_until = 0.0
        self.manual_scroll = 0.0
        self.mode = "lyrics" if cfg.get("start_in_lyrics") else "player"
        self.fade = 1.0
        self.hover = None
        self.error = None
        self.expanded = False
        self.style = styles.style_of(cfg)
        self.tint = styles.Tint()       # color of the current cover for the "cover" style
        self.cover_color = QColor(styles.NO_COVER)
        self.idle_color = QColor(styles.NO_COVER)
        self.lyr_bg_t = 1.0 if self.mode == "lyrics" else 0.0  # 0: card background, 1: background of the lyrics
        self.pal = self._make_palette()
        self.full_btn_alpha = 0.0       # visibility of the full-screen button on the cover
        self.eq_level = 0.0             # equalizer level in the bar: 1 while playing, 0 when paused
        self.battery: list = []         # connected headphones with a battery level
        self.last_track = None          # idle screen
        self.idle_cover: QPixmap | None = None
        self.weather = None
        self._last_tick = time.monotonic()

        self._enter_timer = QTimer(self, singleShot=True, interval=180)
        self._enter_timer.timeout.connect(self.expand)
        self._leave_timer = QTimer(self, singleShot=True, interval=650)
        self._leave_timer.timeout.connect(self._maybe_collapse)
        self.menu.aboutToHide.connect(self._after_menu)

        self._make_fonts()
        self.apply_geometry()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    @property
    def styled(self) -> bool:
        return self.style != styles.STANDARD

    @property
    def buttons(self) -> dict:
        return STYLED_BTN if self.styled else BTN

    def _make_palette(self) -> Palette:
        return styles.StylePalette(self.style, self.tint.color) if self.styled else Palette(self.cfg)

    def _make_fonts(self):
        fam = self.cfg.get("font_family") or "Segoe UI"
        self.f_title = font(fam, 21 if self.styled else 19, QFont.Bold)
        self.f_artist = font(fam, 15)
        self.f_time = font(fam, 13 if self.styled else 18)
        self.f_lyr = font(fam, LYR_PX, QFont.Bold if self.styled else QFont.Normal)
        self.f_lyr_b = font(fam, LYR_PX, QFont.Bold)
        self.f_status = font(fam, 15)
        self.f_s_title = font(fam, 13, QFont.Bold)
        self.f_s_sub = font(fam, 12)
        self.f_clock = font(fam, 60, QFont.DemiBold)
        self.f_date = font(fam, 17)
        self.f_temp = font(fam, 28)
        self.f_i_label = font(fam, 13)
        self.f_i_title = font(fam, 16, QFont.Bold)
        self.f_i_sub = font(fam, 14)
        self.f_w_small = font(fam, 13)

    @property
    def radius(self) -> float:
        return max(0.0, min(60.0, float(self.cfg.get("corner_radius", 15))))

    # ───────────── geometry ─────────────
    @property
    def collapsed(self) -> bool:
        return bool(self.cfg.get("compact")) and not self.expanded and not self.editing

    def _avail(self, pt):
        scr = QGuiApplication.screenAt(pt) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def card_size(self) -> QSize:
        return QSize(round(W * self.k), round(H * self.k))

    def strip_size(self) -> QSize:
        return QSize(round(SW * self.k), round(SH * self.k))

    def card_rect(self) -> QRect:
        s = self.card_size()
        x, y = self.cfg.get("x"), self.cfg.get("y")
        if x is None or y is None or not any(
                sc.availableGeometry().contains(int(x) + 40, int(y) + 40) for sc in QGuiApplication.screens()):
            g = QGuiApplication.primaryScreen().availableGeometry()
            return QRect(g.right() - s.width() - MARGIN + 1, g.top() + MARGIN, s.width(), s.height())
        r = QRect(int(x), int(y), s.width(), s.height())
        return self.clamp_into(r, self._avail(r.center()))  # the card is always fully on the screen

    def _anchor(self, r: QRect):
        """The bar is attached to the card corner closest to the screen edge,
        so the card expands towards the inside of the screen."""
        g = self._avail(r.center())
        return r.center().x() > g.center().x(), r.center().y() > g.center().y()

    def target_rect(self) -> QRect:
        r = self.card_rect()
        if not self.collapsed:
            return r
        s = self.strip_size()
        right, bottom = self._anchor(r)
        x = r.right() - s.width() + 1 if right else r.left()
        y = r.bottom() - s.height() + 1 if bottom else r.top()
        return QRect(x, y, s.width(), s.height())

    def apply_geometry(self):
        self.setGeometry(self.target_rect())
        self._rescale_cover()
        self._layout_lyrics()
        self.update()

    def on_dragged(self):
        g = self.geometry()
        if self.collapsed:
            c = self.card_size()
            right, bottom = self._anchor(g)
            card = QRect(g.right() - c.width() + 1 if right else g.left(),
                         g.bottom() - c.height() + 1 if bottom else g.top(), c.width(), c.height())
            card = self.clamp_into(card, self._avail(g.center()))
            self.cfg["x"], self.cfg["y"] = card.x(), card.y()
        else:
            self.cfg["x"], self.cfg["y"] = g.x(), g.y()

    def apply_config(self, key: str):
        if key == "font_family":
            self._make_fonts()
            self._layout_lyrics()
        elif key in COLOR_KEYS:
            self.pal = self._make_palette()
        elif key == "style":
            self.style = styles.style_of(self.cfg)
            self.pal = self._make_palette()
            self._make_fonts()
            self._layout_lyrics()
            self.fade = 0.0
        elif key == "compact":
            self.expanded = False
            self.fade = 0.0
            self.apply_geometry()
        super().apply_config(key)

    def run_action(self, name: str):
        if name == "reset_colors":
            for k in COLOR_KEYS:
                self.cfg[k] = None
            self.pal = self._make_palette()
            self.update()
            self.manager.notify(self.cfg["id"])
        else:
            super().run_action(name)

    def set_editing(self, on: bool):
        self._enter_timer.stop()
        self._leave_timer.stop()
        self.expanded = False
        self.hover = None
        super().set_editing(on)
        if not on and self.cfg.get("compact") and self.geometry().contains(QCursor.pos()):
            self.expanded = True  # the cursor is over the widget: do not collapse at once
            self.apply_geometry()
            self._leave_timer.start()

    # ───────────── compact mode ─────────────
    def expand(self):
        if not self.collapsed:
            return
        self.expanded = True
        self.fade = 0.0
        self.apply_geometry()

    def collapse(self):
        if not self.cfg.get("compact") or not self.expanded or self.editing:
            return
        self.expanded = False
        self.fade = 0.0
        self.hover = None
        self.apply_geometry()

    def _maybe_collapse(self):
        if self.press or self.menu.isVisible():
            self._leave_timer.start()
            return
        if self.geometry().contains(QCursor.pos()):
            return
        self.collapse()

    def _after_menu(self):
        if self.cfg.get("compact") and self.expanded:
            self._leave_timer.start()

    def enterEvent(self, _e):
        self._leave_timer.stop()
        if self.collapsed and self.cfg.get("compact_expand", "hover") == "hover":
            self._enter_timer.start()

    def leaveEvent(self, _e):
        self.hover = None
        self._enter_timer.stop()
        if self.cfg.get("compact") and self.expanded and not self.editing:
            self._leave_timer.start()

    # ───────────── data ─────────────
    def cur_pos(self) -> float:
        p = self.base_pos
        if self.state.playing:
            p += time.monotonic() - self.base_t
        if self.state.duration > 0:
            p = min(p, self.state.duration)
        return max(0.0, p)

    def on_state(self, st: TrackState):
        old = self.state
        predicted = self.cur_pos()
        new_now = st.position + ((time.monotonic() - st.stamp) if st.playing else 0.0)
        resync = (st.key != old.key or st.playing != old.playing or abs(new_now - predicted) > 0.4
                  or not st.has_session)
        self.state = st
        if resync:
            self.base_pos, self.base_t = new_now, time.monotonic()
        self.error = None

    def on_cover(self, payload):
        key, data = payload
        self.cover_src = None
        if data:
            img = QImage.fromData(data)
            if not img.isNull():
                if key and "spotify" in str(key[0]).lower():
                    img = crop_spotify_thumb(img)
                side = min(img.width(), img.height())
                self.cover_src = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        self.cover_color = styles.dominant_color(self.cover_src)
        self._rescale_cover()

    def _rescale_cover(self):
        if self.cover_src is None:
            self.cover = None
            return
        img = self.cover_src
        target = int(COVER.width() * self.k * self.devicePixelRatioF() * 1.5)
        if img.width() > target:
            img = img.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.cover = QPixmap.fromImage(img)

    def on_lyrics(self, payload):
        _key, lyr = payload
        self.lyrics = lyr
        self._layout_lyrics()
        self.scroll, self.scroll_v = self._lyrics_target(), 0.0
        self.emph = {}
        self.manual_scroll_until = 0.0

    def on_failed(self, msg):
        self.error = msg

    def on_idle(self, last_track, cover_bytes):
        self.last_track = last_track
        self.idle_cover = None
        self.idle_color = QColor(styles.NO_COVER)
        if cover_bytes:
            img = QImage.fromData(cover_bytes)
            if not img.isNull():
                if last_track and "spotify" in last_track.get("app", "").lower():
                    img = crop_spotify_thumb(img)
                side = min(img.width(), img.height())
                img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
                img = img.scaled(160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.idle_color = styles.dominant_color(img)
                self.idle_cover = QPixmap.fromImage(img)
        self.update()

    def on_weather(self, data):
        self.weather = data
        self.update()

    @property
    def idle(self) -> bool:
        """Nothing is playing: show the clock, the weather and the last track."""
        return not self.state.has_session and not self.error

    def _layout_lyrics(self):
        y, out = 0.0, []
        self.lyr_paths = []
        for _t, text in self.lyrics.lines:
            text = text or "♪"
            path, h = text_path(text, self.f_lyr, LYR_WRAP)
            out.append((y, h, text))
            self.lyr_paths.append(path)
            y += h + LYR_GAP
        self.lyr_layout = out
        self.lyr_total = max(0.0, y - LYR_GAP)

    def current_line(self) -> int:
        if self.lyrics.status != "synced":
            return -1
        pos = self.cur_pos() + self.cfg.get("lyrics_offset_ms", 0) / 1000.0
        times = [t for t, _ in self.lyrics.lines]
        return bisect.bisect_right(times, pos) - 1

    def _ms_to_next_line(self) -> int:
        if self.lyrics.status != "synced" or not self.state.playing:
            return 100
        cur = self.current_line()
        if cur + 1 >= len(self.lyrics.lines):
            return 100
        pos = self.cur_pos() + self.cfg.get("lyrics_offset_ms", 0) / 1000.0
        return max(16, int((self.lyrics.lines[cur + 1][0] - pos) * 1000))

    def _lyrics_target(self) -> float:
        if not self.lyr_layout:
            return 0.0
        if self.manual_scroll_until > time.monotonic():
            return self.manual_scroll
        if self.lyrics.status == "synced":
            i = max(0, self.current_line())
            top, h, _ = self.lyr_layout[i]
            return top + h / 2 - LYR_ANCHOR
        # plain lyrics without timing: scroll in proportion to the progress
        dur = self.state.duration
        frac = (self.cur_pos() / dur) if dur > 0 else 0.0
        return -40 + frac * max(0.0, self.lyr_total - 120)

    # ───────────── loop ─────────────
    def tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self._last_tick)
        self._last_tick = now
        if self.fade < 1.0:
            self.fade = min(1.0, self.fade + dt / 0.18)
        animating = self.fade < 1.0
        if self.style == styles.COVER:  # the background flows into the color of the new cover
            self.tint.aim(self.idle_color if self.idle else self.cover_color)
            if self.tint.step(dt):
                animating = True
                self.pal = self._make_palette()
        want_bg = 1.0 if self.mode == "lyrics" and not self.idle else 0.0
        if self.lyr_bg_t != want_bg:
            step = dt / 0.25
            self.lyr_bg_t = min(want_bg, self.lyr_bg_t + step) if want_bg > self.lyr_bg_t \
                else max(want_bg, self.lyr_bg_t - step)
            animating = animating or self.styled
        # button on the cover: visible while the cursor is over the widget (in player mode)
        want = 1.0 if (self.underMouse() and self.mode == "player" and not self.collapsed
                       and not self.idle and not self.editing) else 0.0
        if self.full_btn_alpha != want:
            step = dt / 0.18
            self.full_btn_alpha = min(want, self.full_btn_alpha + step) if want > self.full_btn_alpha \
                else max(want, self.full_btn_alpha - step)
            animating = True
        eq_active = False
        if self.collapsed and not self.idle:
            want_eq = 1.0 if self.state.playing else 0.0
            if self.eq_level != want_eq:  # comes alive smoothly on play and settles on pause
                step = dt / 0.45
                self.eq_level = min(want_eq, self.eq_level + step) if want_eq > self.eq_level \
                    else max(want_eq, self.eq_level - step)
            eq_active = self.eq_level > 0
        if self.mode == "lyrics" and not self.collapsed:
            target = self._lyrics_target()
            adt = min(dt, 1 / 30)  # after the timer has slept, the first step must not be a jump
            self.scroll, self.scroll_v = spring_step(self.scroll, self.scroll_v, target, adt)
            if abs(target - self.scroll) < 0.05 and abs(self.scroll_v) < 0.5:
                self.scroll, self.scroll_v = target, 0.0
            moving = step_emphasis(self.emph, self.current_line(), adt)
            animating = animating or moving or abs(target - self.scroll) > 0.05
        # without animation repaint less often to reduce the CPU load
        if animating or self.press:
            interval = 16
        elif eq_active:
            interval = 33  # 30 frames per second are enough for the equalizer
        elif self.mode == "lyrics" or self.collapsed:
            # wake up exactly at the line change so that the first transition frame is not late
            interval = min(100, self._ms_to_next_line())
        else:
            interval = 250
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        self.update()

    # ───────────── painting ─────────────
    def _card_color(self) -> QColor:
        c = QColor(self.pal.bg)
        if self.styled and not self.collapsed and self.lyr_bg_t > 0:
            c = _mix(c, self.pal.lyr_bg, smooth(self.lyr_bg_t))
        c.setAlpha(int(255 * min(1.0, max(0.0, float(self.cfg.get("bg_opacity", 246 / 255))))))
        return c

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.scale(self.k, self.k)
        if self.collapsed:
            self._paint_strip(p)
            p.end()
            return

        r = self.radius
        card = QPainterPath()
        card.addRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), r, r)
        p.fillPath(card, self._card_color())
        p.setPen(QPen(C_BORDER, 1))
        p.drawPath(card)

        p.setOpacity(self.fade)
        if self.idle:
            self._paint_idle(p)
        elif self.mode == "player":
            self._paint_player(p)
        else:
            self._paint_lyrics(p)
        p.setOpacity(1.0)
        draw_note(p, NOTE_C, self.pal.icon_hover if self.hover == "note" else self.pal.note, 1.0, 1.8)
        if self.editing:
            self.paint_edit_overlay(p, r)
        p.end()

    def _paint_cover(self, p: QPainter, rect: QRectF, radius: float, note_scale: float):
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.save()
        p.setClipPath(path)
        if self.cover is not None:
            p.drawPixmap(rect, self.cover, QRectF(self.cover.rect()))
        else:
            p.fillRect(rect, self.pal.placeholder)
            draw_note(p, rect.center(), self.pal.placeholder_note, note_scale, 1.6)
        p.restore()

    def _titles(self):
        st = self.state
        if self.error:
            return tr("No access to Windows media controls"), tr("see log.txt for details")
        if not st.has_session:
            return tr("Nothing is playing"), tr("play music in any player")
        return st.title or tr("Untitled"), st.artist

    def _paint_player(self, p: QPainter):
        st, pal = self.state, self.pal
        styled = self.styled
        self._paint_cover(p, COVER, self.radius * (0.4 if styled else 0.8), 2.4)
        title, artist = self._titles()

        col_w = COL_X1 - COL_X0
        p.setFont(self.f_title)
        p.setPen(pal.title)
        t = QFontMetricsF(self.f_title).elidedText(title, Qt.ElideRight, col_w - 22)
        p.drawText(QRectF(COL_X0, 60, col_w, 28), Qt.AlignLeft | Qt.AlignVCenter, t)
        p.setFont(self.f_artist)
        p.setPen(pal.artist)
        a = QFontMetricsF(self.f_artist).elidedText(artist, Qt.ElideRight, col_w)
        p.drawText(QRectF(COL_X0, 91, col_w, 22), Qt.AlignLeft | Qt.AlignVCenter, a)

        # progress
        dur = st.duration
        pos = self.cur_pos()
        frac = (pos / dur) if dur > 0 else 0.0
        hov = self.hover == "progress" and st.seek_enabled
        bh = 5.0 if hov else 3.0
        p.setPen(Qt.NoPen)
        p.setBrush(pal.track)
        p.drawRoundedRect(QRectF(COL_X0, BAR_Y - bh / 2, col_w, bh), bh / 2, bh / 2)
        if frac > 0:
            p.setBrush(pal.fill_hover if hov else pal.fill)
            p.drawRoundedRect(QRectF(COL_X0, BAR_Y - bh / 2, max(bh, col_w * frac), bh), bh / 2, bh / 2)
        if hov:
            p.setBrush(pal.icon)
            p.drawEllipse(QPointF(COL_X0 + col_w * frac, BAR_Y), 6, 6)

        p.setFont(self.f_time)
        p.setPen(pal.time)
        p.drawText(QRectF(COL_X0, 139, 120, 24), Qt.AlignLeft | Qt.AlignVCenter, fmt_time(pos))
        p.drawText(QRectF(COL_X1 - 120, 139, 120, 24), Qt.AlignRight | Qt.AlignVCenter,
                   fmt_time(dur) if dur > 0 else "--:--")

        # buttons
        def col(name, base=pal.icon):
            if self.press and self.press["target"] == name:
                return QColor(base).darker(125)
            return pal.icon_hover if self.hover == name else base

        btn = self.buttons
        rep_on = st.repeat in (1, 2)
        rep_base = pal.accent if rep_on else pal.dim
        if self.hover == "repeat":
            rep_base = QColor(rep_base).lighter(125)
        draw_repeat(p, btn["repeat"], rep_base, one=(st.repeat == 1))
        if styled:
            draw_skip(p, btn["prev"], col("prev"), -1)
            r = DISC_R + (1.0 if self.hover == "toggle" else 0.0)
            draw_play_disc(p, btn["toggle"], r, st.playing, col("toggle", styles.WHITE), styles.BLACK)
            draw_skip(p, btn["next"], col("next"))
        else:
            draw_prev(p, btn["prev"], col("prev"))
            (draw_pause if st.playing else draw_play)(p, btn["toggle"], col("toggle"))
            draw_next(p, btn["next"], col("next"))
        self._paint_full_button(p)
        self._paint_corner_weather(p)

    def _paint_full_button(self, p: QPainter):
        """Full-screen button over the corner of the cover: a dark translucent circle with an icon.
        Fades in while the cursor is over the widget and fades out when it leaves."""
        a = smooth(self.full_btn_alpha)
        if a <= 0.01:
            return
        p.save()
        p.setOpacity(p.opacity() * a)
        hot = self.hover == "fullscreen"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 175 if hot else 130))
        p.drawEllipse(FULL_BTN, FULL_R, FULL_R)
        c = QColor(255, 255, 255) if hot else QColor(235, 235, 240)
        if self.press and self.press["target"] == "fullscreen":
            c = c.darker(125)
        draw_expand(p, FULL_BTN, c, 5.2, 3.0, 1.6)
        p.restore()

    def _paint_corner_weather(self, p: QPainter):
        """Subtle details in the top right corner, from right to left starting at the note:
        the weather (icon and temperature), then the headphone battery (if connected)."""
        fm = QFontMetricsF(self.f_w_small)
        right = NOTE_C.x() - 20
        y = NOTE_C.y()
        p.save()
        p.setOpacity(p.opacity() * 0.8)
        p.setFont(self.f_w_small)
        wd = self.weather
        if wd and self.cfg.get("weather_in_player", True):
            temp = fmt_temp(wd["temp"])
            tw = fm.horizontalAdvance(temp)
            p.setPen(self.pal.time)
            p.drawText(QRectF(right - tw - 2, y - 10, tw + 4, 20), Qt.AlignRight | Qt.AlignVCenter, temp)
            draw_weather(p, QPointF(right - tw - 15, y - 0.5), weather_kind(wd["code"], wd["is_day"]),
                         self.pal.time, 0.62, 1.7)
            right -= tw + 15 + 24
        dev = self.battery[0] if self.battery and self.cfg.get("battery_in_player", True) else None
        if dev:
            low = dev["level"] <= 20
            color = QColor(224, 122, 110) if low else self.pal.time
            text = f"{dev['level']}%"
            tw = fm.horizontalAdvance(text)
            p.setPen(color)
            p.drawText(QRectF(right - tw - 2, y - 10, tw + 4, 20), Qt.AlignRight | Qt.AlignVCenter, text)
            draw_headphones(p, QPointF(right - tw - 13, y - 1), color, 0.72, 1.9)
        p.restore()

    def on_battery(self, devices):
        self.battery = devices or []
        self.update()

    def _paint_idle(self, p: QPainter):
        """Nothing is playing: a large clock and date, the weather on the right, the last track below."""
        pal = self.pal
        p.setFont(self.f_clock)
        p.setPen(pal.title)
        p.drawText(QRectF(30, 24, 300, 76), Qt.AlignLeft | Qt.AlignVCenter, time.strftime("%H:%M"))
        p.setFont(self.f_date)
        p.setPen(pal.artist)
        p.drawText(QRectF(33, 96, 300, 24), Qt.AlignLeft | Qt.AlignVCenter, format_date())

        wd = self.weather
        if wd:
            temp = fmt_temp(wd["temp"])
            tw = QFontMetricsF(self.f_temp).horizontalAdvance(temp)
            right = COL_X1 - 6
            p.setFont(self.f_temp)
            p.setPen(pal.title)
            p.drawText(QRectF(right - tw - 2, 64, tw + 4, 40), Qt.AlignRight | Qt.AlignVCenter, temp)
            draw_weather(p, QPointF(right - tw - 30, 82), weather_kind(wd["code"], wd["is_day"]), pal.icon, 1.35, 1.6)

        lt = self.last_track
        if not lt:
            p.setFont(self.f_i_sub)
            p.setPen(pal.time)
            p.drawText(QRectF(32, 150, 420, 60), Qt.AlignLeft | Qt.AlignVCenter, tr("Play music in any player"))
            return
        p.setFont(self.f_i_label)
        p.setPen(pal.time)
        p.drawText(QRectF(32, 130, 300, 20), Qt.AlignLeft | Qt.AlignVCenter, tr("Recently played"))
        path = QPainterPath()
        r = self.radius * 0.55
        path.addRoundedRect(I_COVER, r, r)
        p.save()
        p.setClipPath(path)
        if self.idle_cover is not None:
            p.drawPixmap(I_COVER, self.idle_cover, QRectF(self.idle_cover.rect()))
        else:
            p.fillRect(I_COVER, pal.placeholder)
            draw_note(p, I_COVER.center(), pal.placeholder_note, 1.0, 1.6)
        p.restore()
        can_play = self.manager.can_play_last()
        tw = (I_PLAY.x() - 28 if can_play else COL_X1) - I_TEXT_X
        p.setFont(self.f_i_title)
        p.setPen(pal.title)
        p.drawText(QRectF(I_TEXT_X, 158, tw, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f_i_title).elidedText(lt.get("title", ""), Qt.ElideRight, tw))
        p.setFont(self.f_i_sub)
        p.setPen(pal.artist)
        p.drawText(QRectF(I_TEXT_X, 182, tw, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f_i_sub).elidedText(lt.get("artist", ""), Qt.ElideRight, tw))
        if can_play:
            c = pal.icon_hover if self.hover == "idle_play" else pal.icon
            if self.press and self.press["target"] == "idle_play":
                c = QColor(c).darker(125)
            if self.styled:
                draw_play_disc(p, I_PLAY, DISC_R, False, styles.WHITE, styles.BLACK)
            else:
                draw_play(p, I_PLAY, c)

    def _paint_lyrics(self, p: QPainter):
        pal = self.pal
        clip = QRectF(16, 12, W - 32, H - 22)
        status_text = {
            "loading": tr("Searching for lyrics…"), "none": tr("Lyrics not found"),
            "error": tr("Could not load lyrics"), "instrumental": tr("Instrumental ♪"),
        }.get(self.lyrics.status)
        if not self.state.has_session:
            status_text = tr("Nothing is playing")
        if status_text or not self.lyr_layout:
            p.setFont(self.f_status)
            p.setPen(pal.time)
            p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, status_text or tr("Lyrics not found"))
            return

        p.save()
        p.setClipRect(clip)
        cur = self.current_line()
        synced = self.lyrics.status == "synced"
        top_y = 22.0
        for i, (y, h, text) in enumerate(self.lyr_layout):
            dy = top_y + y - self.scroll
            if dy + h < clip.top() - 4:
                continue
            if dy > clip.bottom() + 4:
                break
            cy = dy + h / 2
            fade = 1.0
            if cy < 74:
                fade = max(0.0, (cy - 50) / 24)
            elif cy > 172:
                fade = max(0.0, (H - 8 - cy) / (H - 8 - 172))
            path = self.lyr_paths[i]
            p.setOpacity(self.fade * fade)
            if not synced:
                p.fillPath(path.translated(LYR_X, dy), pal.lyr_next)
                continue
            # smooth highlight: the color flows into the accent, the line gets bolder and grows slightly
            e = smooth(self.emph.get(i, 0.0))
            base = pal.lyr_past if i < cur else pal.lyr_next
            color = _mix(base, pal.lyr_cur, e) if e > 0 else base
            p.save()
            if e > 0:
                s = 1 + LYR_GROW * e
                p.translate(LYR_X, cy)
                p.scale(s, s)
                p.translate(-LYR_X, -cy)
            moved = path.translated(LYR_X, dy)
            p.fillPath(moved, color)
            if e > 0 and not self.styled:  # in the other styles every line is bold already
                p.strokePath(moved, QPen(color, BOLD_PEN * e, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.restore()
        p.restore()

    def _paint_strip(self, p: QPainter):
        """Compact bar: a tiny cover, the title and artist (or the current lyrics line)
        and a thin progress bar. Translucent, so that it does not distract."""
        pal = self.pal
        p.setOpacity(float(self.cfg.get("compact_opacity", 0.75)) * (0.5 + 0.5 * self.fade))
        r = min(self.radius * 0.8, SH / 2)
        body = QPainterPath()
        body.addRoundedRect(QRectF(0.5, 0.5, SW - 1, SH - 1), r, r)
        p.fillPath(body, self._card_color())
        p.setPen(QPen(C_BORDER, 1))
        p.drawPath(body)

        if self.idle:  # nothing is playing: weather icon, time and date
            w = S_X1 - S_X0
            wd = self.weather
            if wd:
                draw_weather(p, S_COVER.center(), weather_kind(wd["code"], wd["is_day"]), pal.icon, 0.95, 1.6)
            else:
                draw_note(p, S_COVER.center(), pal.icon, 1.1, 1.6)
            line1 = time.strftime("%H:%M") + (f"  ·  {fmt_temp(wd['temp'])}" if wd else "")
            p.setFont(self.f_s_title)
            p.setPen(pal.title)
            p.drawText(QRectF(S_X0, 7, w, 19), Qt.AlignLeft | Qt.AlignVCenter, line1)
            p.setFont(self.f_s_sub)
            p.setPen(pal.artist)
            p.drawText(QRectF(S_X0, 24, w, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetricsF(self.f_s_sub).elidedText(format_date(), Qt.ElideRight, w))
            return

        self._paint_cover(p, S_COVER, self.radius * (0.27 if self.styled else 0.47), 1.0)

        st = self.state
        w = EQ_X0 - 8 - S_X0  # room for the equalizer on the right
        self._paint_eq(p)
        line1, line2 = self._titles()
        c1, f1 = pal.title, self.f_s_title
        cur = self.current_line()
        if self.mode == "lyrics" and st.has_session and 0 <= cur < len(self.lyrics.lines):
            lyric = self.lyrics.lines[cur][1] or "♪"
            line2 = f"{line1} — {line2}" if line2 else line1
            line1, c1 = lyric, pal.lyr_cur
        p.setFont(f1)
        p.setPen(c1)
        p.drawText(QRectF(S_X0, 5, w, 19), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(f1).elidedText(line1, Qt.ElideRight, w))
        p.setFont(self.f_s_sub)
        p.setPen(pal.artist)
        p.drawText(QRectF(S_X0, 21.5, w, 15), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f_s_sub).elidedText(line2, Qt.ElideRight, w))

        dur = st.duration
        frac = (self.cur_pos() / dur) if dur > 0 else 0.0
        bw = S_X1 - S_X0  # the progress bar takes the full width, also under the equalizer
        p.setPen(Qt.NoPen)
        p.setBrush(pal.track)
        p.drawRoundedRect(QRectF(S_X0, S_BAR_Y - 1, bw, 2), 1, 1)
        if frac > 0:
            p.setBrush(pal.fill)
            p.drawRoundedRect(QRectF(S_X0, S_BAR_Y - 1, max(2.0, bw * frac), 2), 1, 1)

    def _paint_eq(self, p: QPainter):
        """Three bars on the right side: they dance while music is playing and settle on pause."""
        lvl = smooth(self.eq_level)
        t = time.monotonic()
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(self.pal.fill)
        for i in range(3):
            h = 3.0 + (EQ_MAX - 3.0) * lvl * (0.25 + 0.75 * eq_height(i, t))
            p.drawRoundedRect(QRectF(EQ_X0 + i * EQ_STEP, EQ_BOTTOM - h, EQ_W, h), 1.5, 1.5)
        p.restore()

    # ───────────── mouse ─────────────
    def _to_base(self, pos) -> QPointF:
        return QPointF(pos.x() / self.k, pos.y() / self.k)

    def hit_at(self, pos) -> str:
        if self.collapsed:
            return "strip"
        pt = self._to_base(pos)
        if (pt - NOTE_C).manhattanLength() < 22:
            return "note"
        if self.editing:
            return "card"  # while editing, buttons are not pressed, the widget just moves
        if self.idle:
            if self.manager.can_play_last() and abs(pt.x() - I_PLAY.x()) <= 18 and abs(pt.y() - I_PLAY.y()) <= 18:
                return "idle_play"
            return "card"
        if self.mode == "player":
            for name, c in self.buttons.items():
                reach = DISC_R + 2 if self.styled and name == "toggle" else 16
                if abs(pt.x() - c.x()) <= reach and abs(pt.y() - c.y()) <= reach:
                    return name
            if (pt - FULL_BTN).manhattanLength() <= FULL_R + 6:
                return "fullscreen"
            if COL_X0 - 4 <= pt.x() <= COL_X1 + 4 and abs(pt.y() - BAR_Y) <= 9:
                return "progress"
        return "card"

    def draggable(self, target: str) -> bool:
        return target != "progress"

    def on_hover_move(self, e):
        h = self.hit_at(e.position())
        if h != self.hover:
            self.hover = h
            self.setToolTip(tr("Full screen (or double-click the cover)") if h == "fullscreen" else "")
        if self.editing:
            self.setCursor(Qt.PointingHandCursor if h == "note" else Qt.SizeAllCursor)
        else:
            self.setCursor(Qt.ArrowCursor if h == "card" else Qt.PointingHandCursor)

    def on_click(self, t: str, pos):
        if self.editing:
            if t == "note":  # preview how the lyrics look in the new colors
                self.toggle_mode()
            return
        if t == "strip":
            self._enter_timer.stop()
            self.expand()
        elif t == "idle_play":
            if self.hit_at(pos) == t:
                self.manager.play_last()
        elif t == "fullscreen":
            if self.hit_at(pos) == t:
                self.manager.open_fullscreen(self.cfg["id"])
        elif t in ("repeat", "prev", "toggle", "next"):
            if self.hit_at(pos) == t:
                self.manager.command(t)
        elif t == "progress":
            if self.state.seek_enabled and self.state.duration > 0:
                pt = self._to_base(pos)
                frac = min(1.0, max(0.0, (pt.x() - COL_X0) / (COL_X1 - COL_X0)))
                sec = frac * self.state.duration
                self.base_pos, self.base_t = sec, time.monotonic()
                self.manager.command("seek", sec)
        elif self.idle and t == "card":
            pass  # without music there is no point in switching player/lyrics: the change would be invisible
        else:
            self.toggle_mode()

    def wheelEvent(self, e):
        if self.collapsed or self.mode != "lyrics" or not self.lyr_layout:
            return
        base = self.manual_scroll if self.manual_scroll_until > time.monotonic() else self.scroll
        self.manual_scroll = min(max(-60.0, base - e.angleDelta().y() / 120 * 40), self.lyr_total)
        self.manual_scroll_until = time.monotonic() + 3.5

    def toggle_mode(self):
        self.mode = "lyrics" if self.mode == "player" else "player"
        self.fade = 0.0
        self.scroll, self.scroll_v = self._lyrics_target(), 0.0
        cur = self.current_line()
        self.emph = {cur: 1.0} if cur >= 0 else {}  # no flash when the lyrics open
        self.manual_scroll_until = 0.0

    # ───────────── menu ─────────────
    def _fill_menu(self):
        m = self.menu
        m.clear()
        m.addAction(tr("Show lyrics") if self.mode == "player" else tr("Show player"), self.toggle_mode)
        comp = m.addAction(tr("Compact mode"))
        comp.setCheckable(True)
        comp.setChecked(bool(self.cfg.get("compact")))
        comp.toggled.connect(lambda on: self.set_value("compact", on))

        for key, title in (("style", tr("Style")), ("fullscreen_style", tr("Full-screen style"))):
            sub = m.addMenu(title)
            for val, label in styles.STYLE_OPTIONS:
                a = sub.addAction(tr(label))
                a.setCheckable(True)
                a.setChecked(styles.style_of(self.cfg, key) == val)
                a.triggered.connect(lambda _=False, v=val, k=key: self.set_value(k, v))

        key = self.size_key()
        size = m.addMenu(tr("Size on top of windows") if key == "size_top" else tr("Size on the desktop"))
        for val in (0.6, 0.8, 1.0, 1.25, 1.5):
            a = size.addAction(f"{round(val * 100)}%" + (tr("  (standard)") if val == 1.0 else ""))
            a.setCheckable(True)
            a.setChecked(abs(self.cur_size() - val) < 0.01)
            a.triggered.connect(lambda _=False, v=val, k=key: self.set_value(k, v))

        off = self.cfg.get("lyrics_offset_ms", 0)
        sync = m.addMenu(tr("Lyrics offset: {value} s").format(value=f"{off / 1000:+.2f}"))
        sync.addAction(tr("Lyrics 0.25 s earlier"), lambda: self.set_value("lyrics_offset_ms", off + 250))
        sync.addAction(tr("Lyrics 0.25 s later"), lambda: self.set_value("lyrics_offset_ms", off - 250))
        sync.addAction(tr("Reset"), lambda: self.set_value("lyrics_offset_ms", 0))
        lyr = m.addMenu(tr("Lyrics"))
        has_track = self.state.has_session and bool(self.state.title)
        for text, fn in ((tr("Choose another version…"), self.manager.open_lyrics_dialog),
                         (tr("Edit manually…"), lambda: self.manager.edit_lyrics(self.state, self.lyrics)),
                         (tr("Restore automatic choice"), lambda: self.manager.reset_lyrics(self.state)),
                         (tr("Reload"), lambda: self.manager.reload_lyrics(self.state))):
            a = lyr.addAction(text, fn)
            a.setEnabled(has_track)
        lyr.actions()[2].setEnabled(has_track and (lyrics_mod.has_custom(self.state.artist, self.state.title)
                                                   or lyrics_mod.is_pinned(self.state.artist, self.state.title)))
        m.addAction(tr("⛶  Full screen"), lambda: self.manager.open_fullscreen(self.cfg["id"]))
        self.add_common_menu(m)

    def mouseDoubleClickEvent(self, e):
        """Double click on the cover: full screen. (The single click before it has already switched
        player/lyrics, so switch back.)"""
        if e.button() != Qt.LeftButton or self.collapsed or self.editing:
            return
        pt = self._to_base(e.position())
        if COVER.contains(pt) and not self.idle:
            self.toggle_mode()
            self.manager.open_fullscreen(self.cfg["id"])
