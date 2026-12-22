"""Styles of the player widget and of full screen.

standard  the original look, colors can be changed in the settings (draw.Palette)
cover     the background takes its color from the cover; lines not sung yet are dark, the rest are white
green     almost black with a green progress bar

"cover" and "green" share a layout: a round white play button, bold lyrics and, in full screen, a bar with
the controls at the bottom.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from .draw import Palette, _mix

STANDARD, COVER, GREEN = "standard", "cover", "green"
STYLE_OPTIONS = [(STANDARD, "standard"), (COVER, "cover color"), (GREEN, "dark and green")]
# descriptions of the chosen style in the settings
WIDGET_HINTS = {
    STANDARD: "Dark gray card with a blue-gray progress bar. You can change the colors below.",
    COVER: "The card takes the main color of the cover, so it changes with every song. In the lyrics the current "
           "line is white and the next ones are dark.",
    GREEN: "Almost black card with a green progress bar, the same for every song. In the lyrics the current line "
           "is green and the others are gray.",
}
FULLSCREEN_HINTS = {
    STANDARD: "The background is a blurred cover. The cover and the buttons are on the left, the lyrics are on the "
              "right.",
    COVER: "The whole screen takes the color of the cover, and large lyrics fill almost all of it. A small cover, "
           "the title and the buttons are at the bottom.",
    GREEN: "Black background with a large cover on the left and the lyrics on the right. The title, the buttons and "
           "a green progress bar are at the bottom.",
}

WHITE, BLACK = QColor(255, 255, 255), QColor(0, 0, 0)
ACCENT_GREEN = QColor(30, 215, 96)
NO_COVER = QColor(128, 144, 173)     # the color used when a track has no cover
# relative luminance of the backgrounds: white text is readable on both, dark text also on the lyrics one
LUM_CARD, LUM_LYRICS = 0.05, 0.17
MAX_SATURATION = 0.48


def style_of(cfg: dict, key: str = "style") -> str:
    """The style from the config; an unknown one (from a newer version) falls back to the standard look."""
    value = cfg.get(key)
    return value if value in (COVER, GREEN) else STANDARD


def luminance(c: QColor) -> float:
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def tone(c: QColor, lum: float) -> QColor:
    """The same hue with the given luminance, so that text stays readable on any cover."""
    h, s, _l, _a = c.getHslF()
    h, s = max(0.0, h), min(s, MAX_SATURATION)
    lo, hi = 0.0, 1.0
    for _ in range(14):
        mid = (lo + hi) / 2
        if luminance(QColor.fromHslF(h, s, mid)) < lum:
            lo = mid
        else:
            hi = mid
    return QColor.fromHslF(h, s, (lo + hi) / 2)


def dominant_color(img: QImage | None) -> QColor:
    """The main color of a cover. Colorful areas outweigh black, white and gray ones, which cover most of
    many pictures; a cover without noticeable colors gives gray."""
    if img is None or img.isNull():
        return QColor(NO_COVER)
    small = img.scaled(40, 40, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
    groups: dict = {}
    for y in range(small.height()):
        for x in range(small.width()):
            c = small.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            top = max(r, g, b)
            sat = (top - min(r, g, b)) / top if top else 0.0
            colorful = sat > 0.2 and top > 36
            key = c.hsvHue() // 20 if colorful else -1
            weight = 0.08 + sat * min(1.0, top / 160) if colorful else 0.08
            acc = groups.setdefault(key, [0.0, 0.0, 0.0, 0.0])
            for i, v in enumerate((r, g, b)):
                acc[i] += v * weight
            acc[3] += weight
    r, g, b, total = max(groups.values(), key=lambda a: a[3])
    return QColor(round(r / total), round(g / total), round(b / total))


class StylePalette(Palette):
    """Colors of the "cover" and "green" styles under the same names as in the standard palette."""

    def __init__(self, style: str, tint: QColor):
        super().__init__({})
        cover = style == COVER
        self.bg = tone(tint, LUM_CARD) if cover else QColor(18, 18, 18)
        self.lyr_bg = tone(tint, LUM_LYRICS) if cover else self.bg
        self.panel = self.bg if cover else QColor(24, 24, 24)   # the bottom bar in full screen
        self.title = self.icon_hover = self.note = WHITE
        self.artist = _mix(self.bg, WHITE, 0.72)
        self.time = _mix(self.bg, WHITE, 0.66)
        self.icon = _mix(self.bg, WHITE, 0.82)
        self.dim = _mix(self.bg, WHITE, 0.5)
        self.track = _mix(self.bg, WHITE, 0.26)
        self.placeholder = _mix(self.bg, WHITE, 0.12)
        self.placeholder_note = _mix(self.bg, WHITE, 0.45)
        self.accent = self.fill_hover = ACCENT_GREEN
        if cover:
            self.fill = self.lyr_cur = WHITE
            self.lyr_past = _mix(self.lyr_bg, WHITE, 0.62)
            self.lyr_next = _mix(self.lyr_bg, BLACK, 0.8)
        else:
            self.fill = self.lyr_cur = ACCENT_GREEN
            self.lyr_past = QColor(112, 112, 112)
            self.lyr_next = QColor(179, 179, 179)


class Tint:
    """The color of the cover, flowing smoothly into the color of the next one."""
    SEC = 0.6

    def __init__(self):
        self.color = QColor(NO_COVER)
        self._from = self._to = self.color
        self._t = 1.0
        self._fresh = True

    def aim(self, color: QColor):
        if color == self._to and not self._fresh:
            return
        self._from, self._to, self._t = self.color, QColor(color), 0.0
        if self._fresh:  # the first cover is shown at once
            self._from, self._fresh = self._to, False

    def step(self, dt: float) -> bool:
        """True while the color is changing."""
        if self._t >= 1.0:
            return False
        self._t = min(1.0, self._t + dt / self.SEC)
        self.color = _mix(self._from, self._to, self._t)
        return True
