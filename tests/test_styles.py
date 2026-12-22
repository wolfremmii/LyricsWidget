"""Styles of the widget and of full screen: colors, readable text, buttons, switching on the fly (demo)."""
import os
import time

from _util import ROOT, check, make_app, run_steps
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton

from lw import styles
from lw.fields import build_form, card
from lw.manager import Manager
from lw.widgets.now_playing import BTN, STYLED_BTN

app = make_app()
m = Manager(app, demo=True)
m.start()
win = next(iter(m.windows.values()))
wid = win.cfg["id"]
commands = []
m.command = lambda name, *a: commands.append((name, *a))
cover = open(os.path.join(ROOT, "assets", "icon.png"), "rb").read()


def solid(*colors):
    """A picture made of equal vertical stripes."""
    img = QImage(90, 90, QImage.Format_RGB32)
    for x in range(90):
        for y in range(90):
            img.setPixelColor(x, y, QColor(colors[x * len(colors) // 90]))
    return img


def click(target, pt):
    for t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
        app.sendEvent(target, QMouseEvent(t, QPointF(pt), QPointF(target.mapToGlobal(pt)), Qt.LeftButton,
                                          Qt.LeftButton if t == QEvent.MouseButtonPress else Qt.NoButton,
                                          Qt.NoModifier))


def pixel(target, x, y):
    img = target.grab().toImage()
    r = img.devicePixelRatio()
    return img.pixelColor(round(x * r), round(y * r))


def near(a, b, limit=6):
    return max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) <= limit


def s_colors():
    c = styles.dominant_color(solid("#101010", "#101010", "#c02040"))
    check("color of a cover: red wins over black", c.hsvHue() > 330 or c.hsvHue() < 15, c.name())
    gray = styles.dominant_color(solid("#101010", "#e0e0e0"))
    check("black and white cover gives gray", gray.hsvSaturation() < 12, gray.name())
    check("no cover: the neutral color", styles.dominant_color(None) == styles.NO_COVER)
    worst = {"white": 99.0, "past": 99.0, "next": 99.0, "artist": 99.0}
    for name in ("#ff0000", "#ffee00", "#00ff40", "#0010ff", "#ffffff", "#000000", "#ff80c0", "#806040"):
        pal = styles.StylePalette(styles.COVER, QColor(name))
        for key, text, bg in (("white", pal.lyr_cur, pal.lyr_bg), ("past", pal.lyr_past, pal.lyr_bg),
                              ("next", pal.lyr_next, pal.lyr_bg), ("artist", pal.artist, pal.bg)):
            worst[key] = min(worst[key], styles.contrast(text, bg))
    check("text is readable on any cover", worst["white"] >= 4.5 and worst["artist"] >= 4.5
          and worst["past"] >= 2.3 and worst["next"] >= 3, str({k: round(v, 1) for k, v in worst.items()}))
    check("an unknown style falls back to the standard one", styles.style_of({"style": "x"}) == styles.STANDARD)


def s_widget():
    check("the default style is standard", win.style == styles.STANDARD and win.buttons is BTN)
    m.set_value(wid, "style", styles.GREEN)
    win.mode = "player"
    check("style changes on the fly", win.styled and win.buttons is STYLED_BTN)


def s_widget2():
    bg = pixel(win, 240 * win.k, 12 * win.k)
    check("dark background", near(bg, QColor(18, 18, 18), 12), bg.name())
    c = STYLED_BTN["toggle"]
    disc = pixel(win, (c.x() - 13) * win.k, c.y() * win.k)
    check("white play button", near(disc, styles.WHITE), disc.name())
    for name, c in STYLED_BTN.items():
        click(win, QPoint(round(c.x() * win.k), round(c.y() * win.k)))
    check("every button works", [x[0] for x in commands] == list(STYLED_BTN), str(commands))
    commands.clear()
    m.set_value(wid, "style", styles.COVER)
    m._on_cover((("Demo", "a", "b"), cover))


def s_widget3():
    want = styles.StylePalette(styles.COVER, win.cover_color)
    check("the background takes the color of the cover", near(win.pal.bg, want.bg, 2), win.pal.bg.name())
    win.mode = "lyrics"


def s_widget4():
    bg = pixel(win, 240 * win.k, 6 * win.k)
    check("lyrics have a brighter background", styles.luminance(bg) > styles.luminance(win.pal.bg) * 2, bg.name())


def s_fields():
    cfg = dict(win.cfg)
    frame, form = card("x")
    fields = type(win).fields()
    update = build_form(form, fields, cfg, lambda *a: None, lambda *a: None)
    combos = [c for c in frame.findChildren(QComboBox) if c.itemText(0) == "standard"]
    check("the settings have a list of styles", len(combos) == 2 and combos[0].count() == len(styles.STYLE_OPTIONS))
    colors = [b for b in frame.findChildren(QPushButton) if b.text().strip().startswith("#")]
    off = [b.isEnabled() for b in colors]
    hints = [lb for lb in frame.findChildren(QLabel) if lb.text() == styles.WIDGET_HINTS[styles.COVER]]
    cfg["style"] = styles.STANDARD
    update()
    check("the description follows the chosen style",
          len(hints) == 1 and hints[0].text() == styles.WIDGET_HINTS[styles.STANDARD])
    check("colors can be edited in the standard style only",
          colors and not any(off) and all(b.isEnabled() for b in colors), f"{len(colors)} fields")
    m.set_value(wid, "fullscreen_style", styles.GREEN)
    m.open_fullscreen(wid)


def check_fullscreen(name):
    fs = m.fullscreen
    area = fs._area_h()
    check(f"{name}: a bar at the bottom", fs.styled and 0 < fs._bar_h() < fs.height() * 0.2 and area % 4 == 0)
    commands.clear()
    for c in fs._controls().values():
        click(fs, c.toPoint())
    check(f"{name}: every button works", [x[0] for x in commands] == list(fs._controls()), str(commands))
    commands.clear()
    click(fs, QPoint(8, fs.height() - 4))
    check(f"{name}: a click on the empty bar does nothing", not commands and m.fullscreen is fs)
    bar = fs._bar()
    click(fs, QPoint(round(bar.center().x()), round(bar.center().y())))
    check(f"{name}: seeking", commands and commands[0][0] == "seek"
          and abs(commands[0][1] - fs.state.duration / 2) < 2, str(commands))
    bg, panel = pixel(fs, 4, area - 8), pixel(fs, 4, area + 8)
    check(f"{name}: colors of the screen and of the bar", near(bg, fs.pal.lyr_bg, 3) and near(panel, fs.pal.panel, 3),
          f"{bg.name()} {panel.name()}")
    t0 = time.perf_counter()
    for _ in range(5):
        fs.grab()
    ms = (time.perf_counter() - t0) / 5 * 1000
    check(f"{name}: a frame is drawn quickly", ms < 60, f"{ms:.0f} ms")


def s_green():
    check_fullscreen("green")
    m.fullscreen.close()


def s_reopen():
    m.set_value(wid, "fullscreen_style", styles.COVER)
    m.open_fullscreen(wid)


def s_cover():
    check_fullscreen("cover")
    app.sendEvent(m.fullscreen, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))


def s_end():
    check("Esc closes full screen", m.fullscreen is None and win.isVisible())
    m.set_value(wid, "style", styles.STANDARD)
    check("back to the standard style", not win.styled and win.buttons is BTN)


run_steps(app, [(s_colors, 300), (s_widget, 200), (s_widget2, 700), (s_widget3, 900), (s_widget4, 600),
                (s_fields, 100), (s_green, 1400), (s_reopen, 200), (s_cover, 1600), (s_end, 400)])
