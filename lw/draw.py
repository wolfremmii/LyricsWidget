"""Shared drawing code: colors, icons as paths (no icon fonts), application icon."""
from __future__ import annotations

import struct

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap

# standard card theme (the default look is verified pixel by pixel, change it deliberately)
C_CARD = QColor(37, 37, 37, 246)
C_BORDER = QColor(255, 255, 255, 24)
C_TITLE = QColor(244, 244, 244)
C_ARTIST = QColor(160, 160, 160)
C_TIME = QColor(138, 138, 138)
C_TRACK = QColor(74, 74, 74)
C_FILL = QColor(128, 144, 173)
C_ICON = QColor(220, 227, 242)
C_ICON_HOVER = QColor(255, 255, 255)
C_ACCENT = QColor(139, 157, 192)
C_DIM = QColor(105, 105, 105)
C_LYR_PAST = QColor(104, 104, 104)
C_LYR_CUR = QColor(148, 167, 202)
C_LYR_NEXT = QColor(212, 212, 212)


DEFAULT_BG = "#252525"
DEFAULT_TEXT = "#f4f4f4"
DEFAULT_ACCENT = "#8090ad"


def _qc(v):
    if not v:
        return None
    c = QColor(v)
    return c if c.isValid() else None


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    """a + (b − a)·t; t > 1 continues further away from the background."""
    def ch(x, y):
        return max(0, min(255, round(x + (y - x) * t)))
    return QColor(ch(a.red(), b.red()), ch(a.green(), b.green()), ch(a.blue(), b.blue()))


def _scale(c: QColor, f: float) -> QColor:
    return QColor(min(255, round(c.red() * f)), min(255, round(c.green() * f)), min(255, round(c.blue() * f)))


class Palette:
    """Widget colors from the config (color_bg / color_text / color_accent).
    While a color is not set (None), the standard theme constants are used as they are;
    once set, its shades are computed in the same proportions as in the standard theme."""

    def __init__(self, cfg: dict):
        bg, text, acc = _qc(cfg.get("color_bg")), _qc(cfg.get("color_text")), _qc(cfg.get("color_accent"))
        self.bg = bg or QColor(C_CARD.red(), C_CARD.green(), C_CARD.blue())
        if bg is None and text is None:
            self.title, self.artist, self.time, self.track = C_TITLE, C_ARTIST, C_TIME, C_TRACK
            self.icon, self.icon_hover, self.dim = C_ICON, C_ICON_HOVER, C_DIM
            self.lyr_past, self.lyr_next = C_LYR_PAST, C_LYR_NEXT
            self.note = QColor(240, 240, 240)
            self.placeholder, self.placeholder_note = QColor(50, 50, 50), QColor(105, 105, 105)
        else:
            t, b = text or C_TITLE, self.bg
            self.title = t
            self.artist = _mix(b, t, 0.594)
            self.time = _mix(b, t, 0.488)
            self.track = _mix(b, t, 0.179)
            self.icon = _mix(b, t, 0.93)
            self.icon_hover = _mix(b, t, 1.08)
            self.dim = _mix(b, t, 0.329)
            self.lyr_past = _mix(b, t, 0.324)
            self.lyr_next = _mix(b, t, 0.845)
            self.note = _mix(b, t, 0.98)
            self.placeholder = _mix(b, t, 0.062)
            self.placeholder_note = _mix(b, t, 0.329)
        if acc is None:
            self.fill, self.lyr_cur, self.accent = C_FILL, C_LYR_CUR, C_ACCENT
        else:
            self.fill, self.lyr_cur, self.accent = acc, _scale(acc, 1.16), _scale(acc, 1.085)
        self.lyr_bg = self.bg           # other styles use a separate background for lyrics (styles.py)
        self.fill_hover = self.fill


def font(fam: str, px: int, weight=QFont.Normal) -> QFont:
    f = QFont(fam)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def fmt_time(s: float) -> str:
    s = int(max(0, s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _pen(color, width=2.0):
    pen = QPen(color, width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _tri(p: QPainter, pts, color, round_w=2.4):
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    p.setPen(_pen(color, round_w))
    p.setBrush(color)
    p.drawPath(path)


def draw_note(p: QPainter, c: QPointF, color: QColor, s=1.0, width=1.8):
    p.save()
    p.translate(c)
    p.scale(s, s)
    p.setPen(_pen(color, width))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(-4.6, 5.4), 3.0, 2.6)
    p.drawEllipse(QPointF(5.4, 3.6), 3.0, 2.6)
    path = QPainterPath(QPointF(-1.6, 5.4))
    path.lineTo(-1.6, -6.0)
    path.lineTo(8.4, -7.8)
    path.lineTo(8.4, 3.6)
    p.drawPath(path)
    p.restore()


def draw_prev(p, c, color):
    x, y = c.x(), c.y()
    _tri(p, [(x + 9, y - 7), (x, y), (x + 9, y + 7)], color)
    _tri(p, [(x, y - 7), (x - 9, y), (x, y + 7)], color)


def draw_next(p, c, color):
    x, y = c.x(), c.y()
    _tri(p, [(x - 9, y - 7), (x, y), (x - 9, y + 7)], color)
    _tri(p, [(x, y - 7), (x + 9, y), (x, y + 7)], color)


def draw_pause(p, c, color):
    x, y = c.x(), c.y()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(x - 6.8, y - 9, 5.2, 18), 1.8, 1.8)
    p.drawRoundedRect(QRectF(x + 1.6, y - 9, 5.2, 18), 1.8, 1.8)


def draw_play(p, c, color):
    x, y = c.x(), c.y()
    _tri(p, [(x - 5.5, y - 8.5), (x + 8.5, y), (x - 5.5, y + 8.5)], color, 2.6)


def draw_skip(p, c, color, direction=1, s=1.0):
    """Next (direction 1) or previous (-1) track: a triangle and a bar."""
    p.save()
    p.translate(c)
    p.scale(s * direction, s)
    _tri(p, [(-6, -6), (3.6, 0), (-6, 6)], color, 2.0)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(5.2, -7, 2.6, 14), 1.2, 1.2)
    p.restore()


def draw_play_disc(p, c, r, playing, disc, icon):
    """Round play/pause button: a disc with an icon in a contrasting color."""
    p.setPen(Qt.NoPen)
    p.setBrush(disc)
    p.drawEllipse(c, r, r)
    p.save()
    p.translate(c)
    s = r / 23
    p.scale(s, s)
    if playing:
        draw_pause(p, QPointF(0, 0), icon)
    else:
        draw_play(p, QPointF(0.6, 0), icon)
    p.restore()


def draw_headphones(p, c, color, s=1.0, width=1.7):
    """Headphones: a headband and two ear cups (a line icon in the style of the others)."""
    p.save()
    p.translate(c)
    p.scale(s, s)
    p.setPen(_pen(color, width))
    p.setBrush(Qt.NoBrush)
    arc = QPainterPath(QPointF(-7, 3))
    arc.lineTo(-7, 0)
    arc.arcTo(QRectF(-7, -7, 14, 14), 180, -180)
    arc.lineTo(7, 3)
    p.drawPath(arc)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(-8.6, 1.2, 4.4, 6.6), 1.6, 1.6)
    p.drawRoundedRect(QRectF(4.2, 1.2, 4.4, 6.6), 1.6, 1.6)
    p.restore()


# ───────────────────────────── device icons (battery widget) ─────────────────────────────
# Filled white silhouettes, ~28×28 around the center, like in the iOS battery widget.

def draw_device(p: QPainter, c: QPointF, kind: str, color: QColor, bg: QColor, s: float = 1.0):
    p.save()
    p.translate(c)
    p.scale(s, s)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    if kind == "laptop":
        screen = QPainterPath()
        screen.addRoundedRect(QRectF(-11, -10, 22, 15), 2.2, 2.2)
        inner = QPainterPath()
        inner.addRoundedRect(QRectF(-9, -8, 18, 11), 1, 1)
        p.drawPath(screen.subtracted(inner))
        base = QPainterPath()
        base.addRoundedRect(QRectF(-14.5, 6.5, 29, 3.4), 1.6, 1.6)
        p.drawPath(base)
    elif kind in ("airpod_l", "airpod_r"):
        if kind == "airpod_r":
            p.scale(-1, 1)
        p.drawEllipse(QPointF(-2.5, -6.5), 6.8, 6.2)                  # head
        p.drawRoundedRect(QRectF(0.6, -5, 4.6, 18), 2.3, 2.3)          # stem
        p.setBrush(bg)
        p.drawEllipse(QPointF(-5.2, -6.6), 2.2, 2.2)                  # speaker grille
    elif kind in ("bud_l", "bud_r"):  # regular earbud without a stem
        if kind == "bud_r":
            p.scale(-1, 1)
        p.drawEllipse(QPointF(1.5, 1), 8.5, 9.5)                      # body
        p.drawEllipse(QPointF(-6, -6.5), 4.6, 4.2)                    # ear tip
        p.setBrush(bg)
        p.drawEllipse(QPointF(3, 2.5), 3.2, 3.2)                      # touch panel
    elif kind == "case":
        body = QPainterPath()
        body.addRoundedRect(QRectF(-13, -9.5, 26, 19), 6, 6)
        p.drawPath(body)
        p.setPen(QPen(bg, 1.1))
        p.drawLine(QPointF(-12.5, -3.2), QPointF(12.5, -3.2))          # lid
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(QPointF(0, 1.8), 1.4, 1.4)                      # indicator
    elif kind == "mouse":
        body = QPainterPath()
        body.addRoundedRect(QRectF(-7.5, -12, 15, 24), 7.5, 7.5)
        p.drawPath(body)
        p.setPen(QPen(bg, 1.3))
        p.drawLine(QPointF(0, -12), QPointF(0, -4))
        p.drawLine(QPointF(-7.5, -4), QPointF(7.5, -4))
    elif kind == "keyboard":
        body = QPainterPath()
        body.addRoundedRect(QRectF(-14, -8, 28, 16), 3, 3)
        p.drawPath(body)
        p.setBrush(bg)
        for row, y in enumerate((-4.5, -0.5)):
            for i in range(6):
                p.drawRect(QRectF(-11 + i * 4 + row * 1.5, y, 2.4, 2.4))
        p.drawRoundedRect(QRectF(-7, 3.5, 14, 2.2), 1, 1)
    elif kind == "headphones":
        p.restore()
        draw_headphones(p, c, color, 1.55 * s, 2.2)
        return
    else:  # some other Bluetooth device
        pen = _pen(color, 2.2)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(-6, -6))
        path.lineTo(6, 6)
        path.lineTo(0, 12)
        path.lineTo(0, -12)
        path.lineTo(6, -6)
        path.lineTo(-6, 6)
        p.drawPath(path)
    p.restore()


def draw_bolt(p: QPainter, c: QPointF, color: QColor, gap: QColor, s: float = 1.0):
    """Charging bolt over the ring: first a cutout in the background color, then the bolt itself."""
    path = QPainterPath(QPointF(1.5, -8))
    for pt in ((-5, 1), (-0.5, 1), (-2, 8), (5, -1.5), (0.5, -1.5), (2.5, -8)):
        path.lineTo(*pt)
    path.closeSubpath()
    p.save()
    p.translate(c)
    p.scale(s, s)
    p.setPen(QPen(gap, 5.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(gap)
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)
    p.restore()


def draw_expand(p, c, color, d=6.0, arm=3.6, width=1.8):
    """"Full screen": four corners of a square."""
    x, y = c.x(), c.y()
    p.setPen(_pen(color, width))
    p.setBrush(Qt.NoBrush)
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        path = QPainterPath(QPointF(x + sx * d, y + sy * (d - arm)))
        path.lineTo(x + sx * d, y + sy * d)
        path.lineTo(x + sx * (d - arm), y + sy * d)
        p.drawPath(path)


def draw_repeat(p, c, color, one=False):
    x, y = c.x(), c.y()
    p.setPen(_pen(color, 2.0))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(QPointF(x - 8.5, y + 1.5))
    path.lineTo(x - 8.5, y - 2)
    path.quadTo(x - 8.5, y - 6, x - 4.5, y - 6)
    path.lineTo(x + 6.5, y - 6)
    path.moveTo(x + 8.5, y - 1.5)
    path.lineTo(x + 8.5, y + 2)
    path.quadTo(x + 8.5, y + 6, x + 4.5, y + 6)
    path.lineTo(x - 6.5, y + 6)
    path.moveTo(x + 3.6, y - 9)
    path.lineTo(x + 6.6, y - 6)
    path.lineTo(x + 3.6, y - 3)
    path.moveTo(x - 3.6, y + 3)
    path.lineTo(x - 6.6, y + 6)
    path.lineTo(x - 3.6, y + 9)
    p.drawPath(path)
    if one:
        f = QFont(p.font())
        f.setPixelSize(8)
        f.setBold(True)
        p.setFont(f)
        p.setPen(color)
        p.drawText(QRectF(x - 5, y - 5, 10, 10), Qt.AlignCenter, "1")


# ───────────────────────────── weather icons ─────────────────────────────
# Line icons in the style of the card icons: round pen stroke, ~32×32 around the center.

def _cloud_path(cx, cy, s=1.0) -> QPainterPath:
    """A cloud: flat bottom and three bumps. (cx, cy) is the center of the cloud."""
    path = QPainterPath()
    path.moveTo(cx - 11 * s, cy + 7 * s)
    path.arcTo(QRectF(cx - 15 * s, cy - 1 * s, 8 * s, 8 * s), 270, -180)   # left
    path.arcTo(QRectF(cx - 9 * s, cy - 9 * s, 12 * s, 12 * s), 180, -150)  # middle
    path.arcTo(QRectF(cx + 1 * s, cy - 4 * s, 11 * s, 11 * s), 120, -210)  # right
    path.closeSubpath()
    return path


def _sun(p, cx, cy, r, color, rays=True, width=1.8):
    p.setPen(_pen(color, width))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)
    if rays:
        import math
        for i in range(8):
            a = math.pi / 4 * i
            p.drawLine(QPointF(cx + math.cos(a) * (r + 3.5), cy + math.sin(a) * (r + 3.5)),
                       QPointF(cx + math.cos(a) * (r + 6.5), cy + math.sin(a) * (r + 6.5)))


def _moon(p, cx, cy, r, color, width=1.8):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    cut = QPainterPath()
    cut.addEllipse(QPointF(cx + r * 0.75, cy - r * 0.55), r * 0.9, r * 0.9)
    p.setPen(_pen(color, width))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path.subtracted(cut))


def draw_weather(p: QPainter, c: QPointF, kind: str, color: QColor, s: float = 1.0, width: float = 1.8):
    """Weather icon of the given kind (see weather.weather_kind) centered at c."""
    p.save()
    p.translate(c)
    p.scale(s, s)
    w = width
    if kind == "clear_day":
        _sun(p, 0, 0, 6.5, color, width=w)
    elif kind == "clear_night":
        _moon(p, 0, 0, 9, color, width=w)
    elif kind in ("partly_day", "partly_night"):
        from PySide6.QtGui import QPainterPathStroker
        cloud = _cloud_path(3, 4, 0.95)
        # the cloud covers part of the sun/moon: draw them only outside the cloud outline (with a clip,
        # not by erasing, which would punch a hole in the translucent card background)
        st = QPainterPathStroker()
        st.setWidth(w + 3)
        outline = st.createStroke(cloud).united(cloud)
        area = QPainterPath()
        area.addRect(QRectF(-30, -30, 60, 60))
        p.save()
        p.setClipPath(area.subtracted(outline), Qt.IntersectClip)
        if kind == "partly_day":
            _sun(p, -5, -5, 5, color, width=w)
        else:
            _moon(p, -5, -6, 6.5, color, width=w)
        p.restore()
        p.setPen(_pen(color, w))
        p.setBrush(Qt.NoBrush)
        p.drawPath(cloud)
    else:
        top = -4 if kind in ("rain", "snow", "thunder") else 0
        p.setPen(_pen(color, w))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_cloud_path(0, top, 1.0))
        if kind == "rain":
            for x in (-6, 0, 6):
                p.drawLine(QPointF(x + 1.5, 7), QPointF(x - 1.0, 12.5))
        elif kind == "snow":
            for x in (-6, 0, 6):
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawEllipse(QPointF(x, 10), 1.6, 1.6)
        elif kind == "thunder":
            bolt = QPainterPath(QPointF(1.5, 4))
            for pt in ((-3, 10), (0.5, 10), (-2, 15.5), (4.5, 8), (1, 8), (3, 4)):
                bolt.lineTo(*pt)
            p.setPen(_pen(color, 1.4))
            p.setBrush(color)
            p.drawPath(bolt)
        elif kind == "fog":
            for i, (x0, x1) in enumerate(((-12, 10), (-9, 13), (-12, 6))):
                p.drawLine(QPointF(x0, 11 + i * 4 - 4), QPointF(x1, 11 + i * 4 - 4))
    p.restore()


def crop_spotify_thumb(img: QImage) -> QImage:
    """Spotify reports a 300×300 square through SMTC: a 234×234 cover at (33, 0),
    with a black strip and the Spotify logo below it. Cut out the cover itself."""
    w, h = img.width(), img.height()
    if w != 300 or h != 300:  # only the picture from SMTC; large catalog covers are left alone
        return img
    k = 1.0

    def black(x, y):
        c = img.pixelColor(int(x * k), int(y * k))
        return c.red() + c.green() + c.blue() < 24

    # signs of this layout: black margins left and right of the cover and a black strip below it
    if all(black(x, y) for x in (2, 16, 284, 297) for y in (20, 117, 220)) and \
            all(black(x, 240) for x in (5, 60, 150, 240, 295)):
        return img.copy(round(33 * k), 0, round(234 * k), round(234 * k))
    return img


# ───────────────────────────── application icon ─────────────────────────────

def _icon_note(p: QPainter, brush):
    """Filled double note (two beamed eighths) in 256×256 coordinates."""
    p.setPen(Qt.NoPen)
    p.setBrush(brush)
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)  # otherwise the stem and beam intersections become holes
    # beam (slanted bar)
    path.moveTo(84, 70)
    path.lineTo(150, 54)
    path.lineTo(150, 78)
    path.lineTo(84, 94)
    path.closeSubpath()
    # stems
    path.addRoundedRect(QRectF(84, 74, 13, 104), 4, 4)
    path.addRoundedRect(QRectF(137, 58, 13, 104), 4, 4)
    p.drawPath(path)
    # heads: tilted ovals, the stem is at the right edge of the head
    for cx, cy in ((74, 178), (127, 162)):
        p.save()
        p.translate(cx, cy)
        p.rotate(-22)
        p.drawEllipse(QPointF(0, 0), 25, 18)
        p.restore()


def make_icon_pixmap(size: int = 64) -> QPixmap:
    return QPixmap.fromImage(make_icon_image(size))


def make_icon_image(size: int = 64) -> QImage:
    """Application icon: a dark card, a note in the accent color and three "lyrics lines"
    as in lyrics mode (dim previous, accented current, light next).
    Up to 32 px only the note is drawn, larger, so that it stays readable in the tray.
    QImage rather than QPixmap, so it can be drawn in a background thread too."""
    from PySide6.QtGui import QLinearGradient
    pm = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 256.0, size / 256.0)

    bg = QLinearGradient(0, 0, 0, 256)
    bg.setColorAt(0, QColor(52, 55, 63))
    bg.setColorAt(1, QColor(30, 31, 35))
    card = QPainterPath()
    card.addRoundedRect(QRectF(8, 8, 240, 240), 54, 54)
    p.fillPath(card, bg)
    p.setPen(QPen(QColor(255, 255, 255, 30), 3))
    p.drawPath(card)

    accent = QLinearGradient(0, 50, 0, 200)
    accent.setColorAt(0, QColor(176, 194, 228))
    accent.setColorAt(1, QColor(128, 144, 173))

    if size <= 32:
        p.translate(128, 130)
        p.scale(1.42, 1.42)
        p.translate(-100, -125)  # center of the note
        _icon_note(p, accent)
    else:
        p.save()
        p.translate(-22, 6)
        _icon_note(p, accent)
        p.restore()
        p.setPen(Qt.NoPen)
        for y, x1, color in ((82, 214, QColor(110, 112, 120)),
                             (122, 222, QColor(160, 178, 212)),
                             (162, 200, QColor(214, 214, 214))):
            p.setBrush(color)
            p.drawRoundedRect(QRectF(150, y, x1 - 150, 16), 8, 8)
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 256):
        icon.addPixmap(make_icon_pixmap(s))
    return icon


def write_ico(path: str, sizes=(16, 24, 32, 48, 64, 256)):
    """.ico with PNG inside (supported since Windows Vista), without Qt plugins."""
    pngs = []
    for s in sizes:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        make_icon_image(s).save(buf, "PNG")
        buf.close()
        pngs.append((s, bytes(ba.data())))
    out = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    body = b""
    for s, png in pngs:
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), offset + len(body))
        body += png
    with open(path, "wb") as f:
        f.write(out + body)
