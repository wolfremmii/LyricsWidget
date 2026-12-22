"""Full-screen mode: a blurred cover in the background, on the left a large cover with the title,
progress bar and buttons, on the right large synchronized lyrics. Click a line to seek to it.
Esc exits, Space pauses. Without music: a large clock, the date and the weather.

This is the standard look. The "cover" and "green" styles (styles.py) have a plain background and a bar with
the controls at the bottom; "cover" gives the whole screen to the lyrics, "green" keeps the large cover."""
from __future__ import annotations

import bisect
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, \
    QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .common import APP_NAME
from . import styles
from .draw import (crop_spotify_thumb, draw_next, draw_note, draw_pause, draw_play, draw_play_disc, draw_prev,
                   draw_repeat, draw_skip, draw_weather, fmt_time, font)
from .i18n import format_date, tr
from .lyrics import Lyrics
from .media import TrackState
from .weather import fmt_temp, weather_kind
from .widgets.now_playing import smooth, spring_step, step_emphasis

WHITE = QColor(255, 255, 255)


def _white(a: float) -> QColor:
    return QColor(255, 255, 255, max(0, min(255, int(255 * a))))


class FullscreenView(QWidget):
    def __init__(self, manager, cfg: dict):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.m = manager
        self.cfg = cfg                      # config of the widget it was opened from (font, lyrics offset)
        self.style = styles.style_of(cfg, "fullscreen_style")
        self.styled = self.style != styles.STANDARD
        self.tint = styles.Tint()
        self.cover_color = self.idle_color = QColor(styles.NO_COVER)
        self.pal = styles.StylePalette(self.style, self.tint.color)  # used by the styled looks only
        self.thumb: QPixmap | None = None     # small cover in the bottom bar
        self.setWindowTitle(tr("{app}: full screen").format(app=APP_NAME))
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.StrongFocus)

        self.state = TrackState(stamp=time.monotonic())
        self.base_pos, self.base_t = 0.0, time.monotonic()
        self.cover_src: QImage | None = None
        self.cover: QPixmap | None = None
        self.bg: QPixmap | None = None
        self.lyrics = Lyrics("none")
        self.layout_cache = None
        self.scroll = 0.0
        self.scroll_v = 0.0
        self.emph: dict = {}
        self.manual_until = 0.0
        self.manual_scroll = 0.0
        self.weather = None
        self.last_track = None
        self.hover = None
        self.press = None
        self.fade = 0.0
        self.last_move = time.monotonic()
        self._last_tick = time.monotonic()
        self._last_full = 0.0
        self.bg_full: QPixmap | None = None   # the whole background (blurred cover + shade), prerendered
        self.cover_card: QPixmap | None = None  # cover with rounded corners and a shadow
        self.line_pm: dict = {}               # lyrics lines rendered in advance
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)  # the regular Windows timer gives uneven 15/31 ms
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    # ───────────── data (same as the widget) ─────────────
    def cur_pos(self) -> float:
        p = self.base_pos + ((time.monotonic() - self.base_t) if self.state.playing else 0.0)
        if self.state.duration > 0:
            p = min(p, self.state.duration)
        return max(0.0, p)

    def on_state(self, st: TrackState):
        old, predicted = self.state, self.cur_pos()
        new_now = st.position + ((time.monotonic() - st.stamp) if st.playing else 0.0)
        if st.key != old.key or st.playing != old.playing or abs(new_now - predicted) > 0.4 or not st.has_session:
            self.base_pos, self.base_t = new_now, time.monotonic()
        self.state = st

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
        if self.styled:
            self.cover_color = styles.dominant_color(self.cover_src)
        self._rebuild_images()

    def on_lyrics(self, payload):
        self.lyrics = payload[1]
        self.layout_cache = None
        self.line_pm = {}
        self.manual_until = 0.0
        self.scroll, self.scroll_v = self._target(), 0.0
        cur = self.current_line()
        self.emph = {cur: 1.0} if cur >= 0 else {}

    def on_failed(self, msg):
        pass

    def on_weather(self, data):
        self.weather = data

    def on_idle(self, last_track, cover_bytes):
        self.last_track = last_track
        img = QImage.fromData(cover_bytes) if cover_bytes and self.styled else None
        if img is not None and not img.isNull() and "spotify" in (last_track or {}).get("app", "").lower():
            img = crop_spotify_thumb(img)
        self.idle_color = styles.dominant_color(img)

    @property
    def idle(self) -> bool:
        return not self.state.has_session

    # ───────────── layout ─────────────
    def _bar_h(self) -> int:
        """Height of the bottom bar with the controls (the styled looks only). The bar starts at a multiple
        of 4, which is a whole pixel at any Windows scale, so partial repaints leave no seam."""
        if not self.styled:
            return 0
        return self.height() - (self.height() - max(96, round(self.height() * 0.125))) // 4 * 4

    def _area_h(self) -> int:
        """Height of the part of the screen where the lyrics are."""
        return self.height() - self._bar_h()

    def _metrics(self):
        w, h = self.width(), self.height()
        if self.style == styles.COVER:                         # the cover is shown instead of missing lyrics
            cs = min(self._area_h() * 0.56, w * 0.36)
            return QRectF((w - cs) / 2, self._area_h() * 0.44 - cs / 2, cs, cs), w * 0.09, w * 0.91
        if self.style == styles.GREEN:
            cs = min(self._area_h() * 0.62, w * 0.32)
            return QRectF(w * 0.25 - cs / 2, (self._area_h() - cs) / 2, cs, cs), w * 0.48, w * 0.93
        cs = min(h * 0.46, w * 0.30)                       # cover side
        cx = w * 0.25                                      # center of the left column
        y0 = h / 2 - (cs + 190) / 2                        # cover, captions and buttons centered vertically
        cover = QRectF(cx - cs / 2, y0, cs, cs)
        lx0, lx1 = w * 0.49, w * 0.93                      # lyrics column
        return cover, lx0, lx1

    def _fonts(self):
        fam = self.cfg.get("font_family") or "Segoe UI"
        h = self.height()
        lf = max(26, round(h * (0.054 if self.style == styles.COVER else 0.044)))
        k = 0.72 if self.styled else 1.0                       # the captions are in the bar and are smaller
        return {"title": font(fam, max(16, round(h * 0.031 * k)), QFont.Bold),
                "artist": font(fam, max(13, round(h * 0.022 * k))),
                "time": font(fam, max(12, round(h * 0.016))),
                "lyr": font(fam, lf, QFont.Bold), "lyr_px": lf,
                "status": font(fam, max(18, round(h * 0.028))),
                "clock": font(fam, max(80, round(h * 0.17)), QFont.DemiBold),
                "date": font(fam, max(20, round(h * 0.032))),
                "temp": font(fam, max(28, round(h * 0.05)))}

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.f = self._fonts()
        self.layout_cache = None
        self.line_pm = {}
        self._rebuild_images()

    def _rebuild_images(self):
        """The cover at the required size, a blurred background made from it (shrink, then enlarge
        smoothly) and prerendered background and cover images, so that a frame is drawn quickly."""
        if self.width() <= 0:
            return
        cover, _, _ = self._metrics()
        dpr = self.devicePixelRatioF()
        if self.cover_src is None:
            self.cover, self.bg, self.thumb = None, None, None
            self._compose()
            return
        side = int(cover.width() * dpr)
        self.cover = QPixmap.fromImage(self.cover_src.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if self.styled:                                        # a plain background, nothing to blur
            side = int(self._thumb_rect().width() * dpr)
            self.thumb = QPixmap.fromImage(self.cover_src.scaled(side, side, Qt.KeepAspectRatio,
                                                                 Qt.SmoothTransformation))
            self._compose()
            return
        # strong blur: shrink to 10×10 and enlarge smoothly in several steps
        img = self.cover_src.scaled(48, 48, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        img = img.scaled(10, 10, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        for side_ in (40, 160):
            img = img.scaled(side_, side_, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        w, h = int(self.width() * dpr), int(self.height() * dpr)
        big = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        big = big.copy((big.width() - w) // 2, (big.height() - h) // 2, w, h)
        pm = QPixmap.fromImage(big)
        pm.setDevicePixelRatio(dpr)
        self.bg = pm
        self._compose()

    def _compose(self):
        """The shaded background and the cover with a shadow are drawn once; a frame only copies them."""
        if not self.styled:
            self._compose_background()
        self._compose_cover()

    def _compose_background(self):
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        full = QPixmap(int(w * dpr), int(h * dpr))
        full.setDevicePixelRatio(dpr)
        p = QPainter(full)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.bg is not None:
            p.drawPixmap(0, 0, self.bg)
        else:
            g = QLinearGradient(0, 0, w, h)
            g.setColorAt(0, QColor(40, 42, 48))
            g.setColorAt(1, QColor(18, 18, 20))
            p.fillRect(QRectF(0, 0, w, h), g)
        shade = QLinearGradient(0, 0, w, 0)  # darker on the right, so lyrics are readable on any cover
        shade.setColorAt(0, QColor(0, 0, 0, 125))
        shade.setColorAt(1, QColor(0, 0, 0, 185))
        p.fillRect(QRectF(0, 0, w, h), shade)
        p.end()
        self.bg_full = full

        dark = QPixmap(int(w * dpr), int(h * dpr))  # without a cover (idle screen)
        dark.setDevicePixelRatio(dpr)
        p = QPainter(dark)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor(40, 42, 48))
        g.setColorAt(1, QColor(18, 18, 20))
        p.fillRect(QRectF(0, 0, w, h), g)
        p.fillRect(QRectF(0, 0, w, h), shade)
        p.end()
        self.bg_dark = dark

    def _compose_cover(self):
        dpr = self.devicePixelRatioF()
        cover, _, _ = self._metrics()
        m = 40  # margins for the shadow
        card = QPixmap(int((cover.width() + 2 * m) * dpr), int((cover.height() + 2 * m) * dpr))
        card.setDevicePixelRatio(dpr)
        card.fill(Qt.transparent)
        p = QPainter(card)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        local = QRectF(m, m, cover.width(), cover.height())
        if self.styled:  # many faint layers: on a bright plain background steps would be visible
            for i in range(28):
                sh = QPainterPath()
                sh.addRoundedRect(local.adjusted(-i, 6 - i, i, 10 + i), 8 + i, 8 + i)
                p.fillPath(sh, QColor(0, 0, 0, 3))
        else:
            for i, a in enumerate((0.10, 0.07, 0.04)):  # soft shadow
                sh = QPainterPath()
                sh.addRoundedRect(local.adjusted(-6 - i * 6, -2 - i * 4, 6 + i * 6, 12 + i * 8), 24 + i * 6, 24 + i * 6)
                p.fillPath(sh, QColor(0, 0, 0, int(255 * a)))
        path = QPainterPath()
        path.addRoundedRect(local, 8 if self.styled else 18, 8 if self.styled else 18)
        p.setClipPath(path)
        if self.cover is not None:
            p.drawPixmap(local, self.cover, QRectF(self.cover.rect()))
        else:
            p.fillRect(local, QColor(255, 255, 255, 20))
            draw_note(p, local.center(), _white(0.4), local.width() / 40, 1.4)
        p.end()
        self.cover_card = card

    def _line_pixmap(self, i: int, text: str, hh: float, width: float, dark: bool = False) -> QPixmap:
        """A lyrics line as a white (or black) image, with room for the enlarged current line."""
        pm = self.line_pm.get((i, dark))
        if pm is None:
            dpr = self.devicePixelRatioF()
            s = 1.045
            pm = QPixmap(int(width * s * dpr) + 2, int((hh + 8) * s * dpr) + 2)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            p.scale(s, s)
            p.setFont(self.f["lyr"])
            p.setPen(styles.BLACK if dark else WHITE)
            p.drawText(QRectF(0, 0, width, hh + 8), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, text)
            p.end()
            self.line_pm[(i, dark)] = pm
        return pm

    def _layout(self):
        """Wrapped lyrics lines: [(y, height, text)] in the lyrics column."""
        if self.layout_cache is not None:
            return self.layout_cache
        _, lx0, lx1 = self._metrics()
        fm = QFontMetricsF(self.f["lyr"])
        gap = self.f["lyr_px"] * 0.62
        y, out = 0.0, []
        for _t, text in self.lyrics.lines:
            text = text or "♪"
            hh = fm.boundingRect(QRectF(0, 0, (lx1 - lx0) / 1.045, 100000), Qt.TextWordWrap, text).height()
            out.append((y, hh, text))
            y += hh + gap
        self.layout_cache = out
        return out

    def current_line(self) -> int:
        if self.lyrics.status != "synced":
            return -1
        pos = self.cur_pos() + self.cfg.get("lyrics_offset_ms", 0) / 1000.0
        return bisect.bisect_right([t for t, _ in self.lyrics.lines], pos) - 1

    def _target(self) -> float:
        lay = self._layout() if self.width() > 0 and hasattr(self, "f") else []
        if not lay:
            return 0.0
        if self.manual_until > time.monotonic():
            return self.manual_scroll
        anchor = self._area_h() * 0.40
        if self.lyrics.status == "synced":
            y, hh, _ = lay[max(0, self.current_line())]
            return y + hh / 2 - anchor
        total = lay[-1][0] + lay[-1][1]
        frac = self.cur_pos() / self.state.duration if self.state.duration > 0 else 0
        return -anchor + frac * total

    # ───────────── loop ─────────────
    def tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self._last_tick)
        self._last_tick = now
        self.fade = min(1.0, self.fade + dt / 0.35)
        target = self._target()
        adt = min(dt, 1 / 30)  # after the timer has slept, the first step must not be a jump
        # softer than in the widget: the lines are large and travel farther
        self.scroll, self.scroll_v = spring_step(self.scroll, self.scroll_v, target, adt, 38.0)
        if abs(target - self.scroll) < 0.05 and abs(self.scroll_v) < 0.5:
            self.scroll, self.scroll_v = target, 0.0
        moving = step_emphasis(self.emph, self.current_line(), adt, 0.5)
        animating = self.fade < 1.0 or moving or abs(target - self.scroll) > 0.05 or self.press
        recolor = False
        if self.style == styles.COVER:
            self.tint.aim(self.idle_color if self.idle else self.cover_color)
            recolor = self.tint.step(dt)
            if recolor:
                self.pal = styles.StylePalette(self.style, self.tint.color)
                animating = True
        if now - self.last_move > 3.0 and self.cursor().shape() != Qt.BlankCursor and not self.press:
            self.setCursor(Qt.BlankCursor)  # the mouse is idle: hide the cursor and the close button
        interval = 16
        if not animating:  # sleep until the next line (but no longer than 100 ms)
            interval = 100
            cur = self.current_line()
            if self.state.playing and self.lyrics.status == "synced" and cur + 1 < len(self.lyrics.lines):
                pos = self.cur_pos() + self.cfg.get("lyrics_offset_ms", 0) / 1000.0
                interval = min(100, max(16, int((self.lyrics.lines[cur + 1][0] - pos) * 1000)))
        self.timer.setInterval(interval)
        if animating and not recolor and self.fade >= 1.0 and not self.idle and now - self._last_full < 0.25:
            _, lx0, lx1 = self._metrics()  # while scrolling, repaint only the lyrics column
            self.update(QRect(int(lx0) - 20, 0, int(lx1 - lx0) + 80, self._area_h()))
        else:
            self._last_full = now
            self.update()

    # ───────────── painting ─────────────
    def _paint_styled(self, p: QPainter, dirty: QRect):
        """The "cover" and "green" styles: a plain background and a bar with the controls at the bottom."""
        pal, area = self.pal, self._area_h()
        if self.idle:
            p.fillRect(self.rect(), pal.bg)
            p.setOpacity(self.fade)
            self._paint_idle(p)
            return
        p.fillRect(QRect(0, 0, self.width(), area), pal.lyr_bg)
        p.setOpacity(self.fade)
        cover, _, _ = self._metrics()
        missing = self.lyrics.status in ("none", "error", "instrumental")
        if self.cover_card is not None and (self.style == styles.GREEN or missing):
            p.drawPixmap(QPointF(cover.left() - 40, cover.top() - 40), self.cover_card)
        p.save()
        p.setClipRect(QRect(0, 0, self.width(), area))
        self._paint_lyrics(p)
        p.restore()
        p.setOpacity(1.0)
        if dirty.bottom() >= area:  # while only the lyrics move, the bar is not touched
            p.fillRect(QRect(0, area, self.width(), self.height() - area), pal.panel)
            p.setOpacity(self.fade)
            self._paint_bar(p)

    def _thumb_rect(self) -> QRectF:
        side = self._bar_h() * 0.64
        m = (self._bar_h() - side) / 2
        return QRectF(m, self._area_h() + m, side, side)

    def _paint_bar(self, p: QPainter):
        st, pal, bar = self.state, self.pal, self._bar()
        thumb = self._thumb_rect()
        x = thumb.left()
        if self.style == styles.COVER:  # "green" already shows a large cover
            path = QPainterPath()
            path.addRoundedRect(thumb, 6, 6)
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            if self.thumb is not None:
                p.drawPixmap(thumb, self.thumb, QRectF(self.thumb.rect()))
            else:
                p.fillRect(thumb, pal.placeholder)
                draw_note(p, thumb.center(), pal.placeholder_note, thumb.width() / 40, 1.5)
            p.restore()
            x = thumb.right() + 16
        tw = bar.left() - 76 - x
        cy = thumb.center().y()
        th = self.f["title"].pixelSize() * 1.5
        p.setFont(self.f["title"])
        p.setPen(pal.title)
        p.drawText(QRectF(x, cy - th + 2, tw, th), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f["title"]).elidedText(st.title or tr("Untitled"), Qt.ElideRight, tw))
        p.setFont(self.f["artist"])
        p.setPen(pal.artist)
        p.drawText(QRectF(x, cy + 2, tw, th), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f["artist"]).elidedText(st.artist, Qt.ElideRight, tw))

        frac = self.cur_pos() / st.duration if st.duration > 0 else 0.0
        hov = self.hover == "bar"
        bh = 6 if hov else 4
        r = QRectF(bar.left(), bar.center().y() - bh / 2, bar.width(), bh)
        p.setPen(Qt.NoPen)
        p.setBrush(pal.track)
        p.drawRoundedRect(r, bh / 2, bh / 2)
        p.setBrush(pal.fill_hover if hov else pal.fill)
        p.drawRoundedRect(QRectF(r.left(), r.top(), max(bh, r.width() * frac), bh), bh / 2, bh / 2)
        if hov:
            p.setBrush(WHITE)
            p.drawEllipse(QPointF(r.left() + r.width() * frac, r.center().y()), 7, 7)
        p.setFont(self.f["time"])
        p.setPen(pal.time)
        p.drawText(QRectF(bar.left() - 72, bar.center().y() - 12, 60, 24), Qt.AlignRight | Qt.AlignVCenter,
                   fmt_time(self.cur_pos()))
        p.drawText(QRectF(bar.right() + 12, bar.center().y() - 12, 60, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   fmt_time(st.duration) if st.duration > 0 else "--:--")

        for name, c in self._controls().items():
            if name == "toggle":
                radius = self._bar_h() * 0.19 + (1.5 if self.hover == name else 0)
                draw_play_disc(p, c, radius, st.playing, WHITE, styles.BLACK)
                continue
            col = pal.icon_hover if self.hover == name else pal.icon
            p.save()
            p.translate(c)
            s = self._bar_h() / 82
            p.scale(s, s)
            if name == "repeat":
                on = st.repeat in (1, 2)
                draw_repeat(p, QPointF(0, 0), pal.accent if on else (col if self.hover == name else pal.dim),
                            one=(st.repeat == 1))
            else:
                draw_skip(p, QPointF(0, 0), col, 1 if name == "next" else -1)
            p.restore()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        if self.styled:
            self._paint_styled(p, e.rect())
            p.setOpacity(1.0)
            if time.monotonic() - self.last_move < 3.0:
                self._paint_close(p)
            p.end()
            return
        if self.bg_full is None or self.bg_full.deviceIndependentSize().toSize() != self.size():
            self._compose()
        p.drawPixmap(0, 0, self.bg_dark if self.idle else self.bg_full)  # prerendered background

        p.setOpacity(self.fade)
        if self.idle:
            self._paint_idle(p)
        else:
            self._paint_left(p)
            self._paint_lyrics(p)
        p.setOpacity(1.0)
        if time.monotonic() - self.last_move < 3.0:
            self._paint_close(p)
        p.end()

    def _close_rect(self) -> QRectF:
        return QRectF(self.width() - 64, 24, 40, 40)

    def _paint_close(self, p: QPainter):
        r = self._close_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(_white(0.18 if self.hover == "close" else 0.08))
        p.drawEllipse(r)
        p.setPen(QPen(_white(0.9), 2.2, Qt.SolidLine, Qt.RoundCap))
        c, d = r.center(), 7
        p.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
        p.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))

    def _controls(self):
        if self.styled:
            cx, cy, step = self.width() / 2, self._area_h() + self._bar_h() * 0.37, self._bar_h() * 0.48
            return {"prev": QPointF(cx - step, cy), "toggle": QPointF(cx, cy), "next": QPointF(cx + step, cy),
                    "repeat": QPointF(cx + step * 1.9, cy)}
        cover, _, _ = self._metrics()
        cy = cover.bottom() + 168
        cx, step = cover.center().x(), 64
        return {"repeat": QPointF(cx - step * 1.5, cy), "prev": QPointF(cx - step * 0.5, cy),
                "toggle": QPointF(cx + step * 0.5, cy), "next": QPointF(cx + step * 1.5, cy)}

    def _bar(self) -> QRectF:
        if self.styled:
            bw = min(self.width() * 0.38, 720)
            return QRectF((self.width() - bw) / 2, self._area_h() + self._bar_h() * 0.76 - 2, bw, 4)
        cover, _, _ = self._metrics()
        return QRectF(cover.left(), cover.bottom() + 100, cover.width(), 4)

    def _paint_left(self, p: QPainter):
        st = self.state
        cover, _, _ = self._metrics()
        if self.cover_card is not None:  # prerendered cover with a shadow
            p.drawPixmap(QPointF(cover.left() - 40, cover.top() - 40), self.cover_card)

        tw = cover.width()
        p.setFont(self.f["title"])
        p.setPen(WHITE)
        p.drawText(QRectF(cover.left(), cover.bottom() + 22, tw, 40), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f["title"]).elidedText(st.title or tr("Untitled"), Qt.ElideRight, tw))
        p.setFont(self.f["artist"])
        p.setPen(_white(0.62))
        p.drawText(QRectF(cover.left(), cover.bottom() + 60, tw, 30), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f["artist"]).elidedText(st.artist, Qt.ElideRight, tw))

        bar = self._bar()
        frac = self.cur_pos() / st.duration if st.duration > 0 else 0.0
        hov = self.hover == "bar"
        bh = 6 if hov else 4
        r = QRectF(bar.left(), bar.center().y() - bh / 2, bar.width(), bh)
        p.setPen(Qt.NoPen)
        p.setBrush(_white(0.22))
        p.drawRoundedRect(r, bh / 2, bh / 2)
        p.setBrush(_white(0.9))
        p.drawRoundedRect(QRectF(r.left(), r.top(), max(bh, r.width() * frac), bh), bh / 2, bh / 2)
        if hov:
            p.drawEllipse(QPointF(r.left() + r.width() * frac, r.center().y()), 7, 7)
        p.setFont(self.f["time"])
        p.setPen(_white(0.55))
        p.drawText(QRectF(bar.left(), bar.bottom() + 8, 120, 22), Qt.AlignLeft | Qt.AlignVCenter, fmt_time(self.cur_pos()))
        p.drawText(QRectF(bar.right() - 120, bar.bottom() + 8, 120, 22), Qt.AlignRight | Qt.AlignVCenter,
                   fmt_time(st.duration) if st.duration > 0 else "--:--")

        btn = self._controls()
        for name, c in btn.items():
            col = _white(1.0 if self.hover == name else 0.85)
            if name == "repeat":
                col = _white(0.95 if st.repeat in (1, 2) else 0.35)
            p.save()
            p.translate(c)
            p.scale(1.6, 1.6)
            o = QPointF(0, 0)
            if name == "repeat":
                draw_repeat(p, o, col, one=(st.repeat == 1))
            elif name == "prev":
                draw_prev(p, o, col)
            elif name == "next":
                draw_next(p, o, col)
            else:
                (draw_pause if st.playing else draw_play)(p, o, col)
            p.restore()

    def _paint_lyrics(self, p: QPainter):
        cover, lx0, lx1 = self._metrics()
        h = self._area_h()
        status = {"loading": tr("Searching for lyrics…"), "none": tr("Lyrics not found"),
                  "error": tr("Could not load lyrics"), "instrumental": tr("Instrumental ♪")}.get(self.lyrics.status)
        lay = self._layout()
        if status or not lay:
            p.setFont(self.f["status"])
            if self.style == styles.COVER:  # under the large cover that takes the place of the lyrics
                p.setPen(_white(0.8))
                box = QRectF(0, cover.bottom() + 16, self.width(), 60)
                p.drawText(QRectF(0, 0, self.width(), h) if self.lyrics.status == "loading" else box,
                           Qt.AlignCenter, status or tr("Lyrics not found"))
                return
            p.setPen(_white(0.45))
            p.drawText(QRectF(lx0, 0, lx1 - lx0, h), Qt.AlignLeft | Qt.AlignVCenter, status or tr("Lyrics not found"))
            return
        synced = self.lyrics.status == "synced"
        width = (lx1 - lx0) / 1.045
        base_op = p.opacity()
        cur = self.current_line()
        for i, (y, hh, text) in enumerate(lay):
            dy = y - self.scroll
            if dy + hh < -10:
                continue
            if dy > h + 10:
                break
            cy = dy + hh / 2
            edge = min(1.0, max(0.0, cy / (h * 0.16)), max(0.0, (h - cy) / (h * 0.2)))  # fade at the edges
            e = smooth(self.emph.get(i, 0.0)) if synced else 0.0
            if synced:
                rest = 0.55 if self.hover == ("line", i) else 0.32
                a = rest + (1.0 - rest) * e     # brightness grows smoothly towards the current line
            else:
                a = 0.8
            layers = [(False, a)]               # (dark, opacity)
            if self.style == styles.COVER and synced:
                hot = self.hover == ("line", i)
                if i < cur:                     # already sung: a lighter shade of the background
                    rest = 0.8 if hot else 0.6
                    layers = [(False, rest + (1.0 - rest) * e)]
                else:                           # not sung yet: dark, flows into white
                    layers = [(True, (0.95 if hot else 0.78) * (1.0 - e)), (False, e)]
            for dark, alpha in layers:
                if alpha * edge <= 0.003:
                    continue
                # the line is a prerendered image (drawn 1.045 times larger); the current one is slightly bigger
                pm = self._line_pixmap(i, text, hh, width, dark)
                s = (1 + 0.045 * e) / 1.045
                size = pm.deviceIndependentSize()
                target = QRectF(lx0, cy - hh * 1.045 * s / 2, size.width() * s, size.height() * s)
                p.setOpacity(base_op * alpha * edge)
                p.drawPixmap(target, pm, QRectF(pm.rect()))
        p.setOpacity(base_op)

    def _paint_idle(self, p: QPainter):
        w, h = self.width(), self.height()
        p.setFont(self.f["clock"])
        p.setPen(WHITE)
        p.drawText(QRectF(0, h * 0.22, w, h * 0.24), Qt.AlignHCenter | Qt.AlignBottom, time.strftime("%H:%M"))
        p.setFont(self.f["date"])
        p.setPen(_white(0.6))
        p.drawText(QRectF(0, h * 0.47, w, h * 0.06), Qt.AlignCenter, format_date())
        wd = self.weather
        if wd:
            temp = fmt_temp(wd["temp"])
            tw = QFontMetricsF(self.f["temp"]).horizontalAdvance(temp)
            s = h * 0.0024
            total = 40 * s + 18 + tw
            x0 = w / 2 - total / 2
            draw_weather(p, QPointF(x0 + 20 * s, h * 0.6), weather_kind(wd["code"], wd["is_day"]), _white(0.85), s, 1.5)
            p.setFont(self.f["temp"])
            p.setPen(_white(0.9))
            p.drawText(QRectF(x0 + 40 * s + 18, h * 0.6 - 40, tw + 4, 80), Qt.AlignLeft | Qt.AlignVCenter, temp)
        lt = self.last_track
        if lt:
            p.setFont(self.f["time"])
            p.setPen(_white(0.45))
            txt = tr("Recently played: {title} — {artist}").format(title=lt.get("title", ""),
                                                                   artist=lt.get("artist", ""))
            p.drawText(QRectF(0, h * 0.72, w, 30), Qt.AlignCenter,
                       QFontMetricsF(self.f["time"]).elidedText(txt, Qt.ElideRight, w * 0.6))

    # ───────────── mouse and keys ─────────────
    def _hit(self, pt: QPointF):
        if self._close_rect().contains(pt):
            return "close"
        if self.idle:
            return None
        reach = max(24, self._bar_h() * 0.21)
        for name, c in self._controls().items():
            if abs(pt.x() - c.x()) <= reach and abs(pt.y() - c.y()) <= reach:
                return name
        bar = self._bar()
        if bar.left() - 6 <= pt.x() <= bar.right() + 6 and abs(pt.y() - bar.center().y()) <= 12:
            return "bar"
        if self.styled and pt.y() >= self._area_h():
            return "panel"                      # the empty part of the bar: nothing to click
        _, lx0, lx1 = self._metrics()
        if self.lyrics.status == "synced" and lx0 <= pt.x() <= lx1:
            for i, (y, hh, _t) in enumerate(self._layout()):
                dy = y - self.scroll
                if dy - 6 <= pt.y() <= dy + hh + 6:
                    return ("line", i)
        return None

    def mouseMoveEvent(self, e):
        self.last_move = time.monotonic()
        h = self._hit(e.position())
        self.hover = h
        self.setCursor(Qt.PointingHandCursor if h and h != "panel" else Qt.ArrowCursor)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = self._hit(e.position())

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        t, self.press = self.press, None
        if t in (None, "panel") or t != self._hit(e.position()):
            return
        if t == "close":
            self.close()
        elif t == "bar":
            if self.state.seek_enabled and self.state.duration > 0:
                bar = self._bar()
                sec = min(1.0, max(0.0, (e.position().x() - bar.left()) / bar.width())) * self.state.duration
                self.base_pos, self.base_t = sec, time.monotonic()
                self.m.command("seek", sec)
        elif isinstance(t, tuple):  # click on a line: seek to it
            sec = self.lyrics.lines[t[1]][0]
            if sec is not None and self.state.seek_enabled:
                sec = max(0.0, sec - self.cfg.get("lyrics_offset_ms", 0) / 1000.0)
                self.base_pos, self.base_t = sec, time.monotonic()
                self.manual_until = 0.0
                self.m.command("seek", sec)
        else:
            self.m.command(t)

    def mouseDoubleClickEvent(self, e):
        if self._hit(e.position()) is None:
            self.close()

    def wheelEvent(self, e):
        lay = self._layout()
        if not lay:
            return
        base = self.manual_scroll if self.manual_until > time.monotonic() else self.scroll
        self.manual_scroll = min(max(-self.height() * 0.4, base - e.angleDelta().y() / 120 * 70), lay[-1][0])
        self.manual_until = time.monotonic() + 4.0

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_F11):
            self.close()
        elif e.key() == Qt.Key_Space:
            self.m.command("toggle")
        elif e.key() == Qt.Key_Right:
            self.m.command("next")
        elif e.key() == Qt.Key_Left:
            self.m.command("prev")
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.m.fullscreen_closed(self)
        super().closeEvent(e)
