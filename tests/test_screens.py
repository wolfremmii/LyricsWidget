"""Idle screen, full screen, settings window, cache and covers (demo + network)."""
import os
import tempfile
import time

from _util import ROOT, check, make_app, run_steps
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QButtonGroup, QMessageBox

import lw.manager as mm
from lw import lyrics
from lw.media import TrackState
from lw.widgets.now_playing import COVER, FULL_BTN, I_PLAY

tmp = tempfile.mkdtemp()
mm.LAST_TRACK_PATH = os.path.join(tmp, "last_track.json")
mm.LAST_COVER_PATH = os.path.join(tmp, "last_cover.img")
started, commands = [], []
mm.os.startfile = lambda target: started.append(target)

app = make_app()
m = mm.Manager(app, demo=True)
m.start()
win = next(iter(m.windows.values()))
cover = open(os.path.join(ROOT, "assets", "icon.png"), "rb").read()
key = ("Spotify.exe", "Test Song", "Test Artist")


def click(target, pt, double=False):
    kinds = (QEvent.MouseButtonDblClick,) if double else (QEvent.MouseButtonPress, QEvent.MouseButtonRelease)
    for t in kinds:
        app.sendEvent(target, QMouseEvent(t, QPointF(pt), QPointF(target.mapToGlobal(pt)), Qt.LeftButton,
                                          Qt.LeftButton if t != QEvent.MouseButtonRelease else Qt.NoButton,
                                          Qt.NoModifier))


def s_fullscreen():
    pt = QPoint(round(COVER.center().x() * win.k), round(COVER.center().y() * win.k))
    mode0 = win.mode
    click(win, pt)
    click(win, pt, double=True)
    check("double click on the cover opens full screen", m.fullscreen is not None)
    check("widget mode is unchanged", win.mode == mode0)


def s_fullscreen2():
    fs = m.fullscreen
    check("the corner widget is hidden", not win.isVisible())
    lay = fs._layout()
    i = min(len(lay) - 1, fs.current_line() + 3)
    y, hh, _t = lay[i]
    _, lx0, _ = fs._metrics()
    pt = QPoint(round(lx0 + 30), round(y - fs.scroll + hh / 2))
    click(fs, pt)
    check("click on a line seeks to it", abs(fs.cur_pos() - fs.lyrics.lines[i][0]) < 0.6)
    app.sendEvent(fs, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))


def s_idle():
    check("Esc closes it, the widget is back", m.fullscreen is None and win.isVisible())
    btn = QPoint(round(FULL_BTN.x() * win.k), round(FULL_BTN.y() * win.k))
    check("the ⛶ button on the cover is in place", win.hit_at(btn) == "fullscreen")
    m.worker.timer.stop()
    m.command = lambda name, *a: commands.append(name)
    m.readonly = False
    m.save_later = lambda: None
    m._on_state(TrackState(key=key, has_session=True, title=key[1], artist=key[2], playing=True, duration=200,
                           stamp=time.monotonic()))
    m._on_cover((key, cover))
    lt, cv = m._load_last_track()
    check("last track and cover are saved", lt and lt["title"] == key[1] and cv == cover)
    m._on_state(TrackState(stamp=time.monotonic()))
    check("nothing is playing: screen with a clock", win.idle and win.idle_cover is not None)
    pos = QPoint(round(I_PLAY.x() * win.k), round(I_PLAY.y() * win.k))
    win.on_click("idle_play", pos)
    m._on_state(TrackState(key=key, has_session=True, title=key[1], artist=key[2], playing=False, duration=200,
                           stamp=time.monotonic()))
    check("▶ launches Spotify and starts the music", started == ["spotify:"] and commands == ["toggle"])
    m.readonly = True


def s_settings():
    m.open_settings()
    s = m.settings
    keys = [s.nav.item(i).data(Qt.UserRole) for i in range(s.nav.count())]
    check("4 sections in the settings menu", keys[1:5] == ["startup", "player", "weather", "lyrics"])
    wid = m.cfg["widgets"][0]["id"]
    s._select(wid)
    groups = s.scroll.widget().findChildren(QButtonGroup)
    names = [b.text() for b in groups[0].buttons()] if groups else []
    check("widget tabs", names == ["General", "Appearance", "Compact mode", "Lyrics"], str(names))
    n0 = len(m.cfg["widgets"])
    s._add_type("now_playing")
    new = m.cfg["widgets"][-1]["id"]
    QMessageBox.exec = lambda self: self.buttons()[0].click() or 0
    s._delete(new)
    check("add and delete a widget", len(m.cfg["widgets"]) == n0)


def s_cache():
    d = tempfile.mkdtemp()
    old = lyrics.CACHE_DIR
    lyrics.CACHE_DIR = d
    for i in range(30):
        p = os.path.join(d, f"{i:02d}.json")
        with open(p, "wb") as f:
            f.write(b"x" * 100_000)
        os.utime(p, (1000 + i, 1000 + i))
    os.utime(os.path.join(d, "00.json"), None)
    lyrics.set_cache_limit(1)
    lyrics.enforce_cache_limit()
    left = os.listdir(d)
    check("cache limit: old entries removed, a recent one kept",
          lyrics.cache_size()[1] <= 1024 * 1024 and "00.json" in left and "01.json" not in left)
    lyrics.set_cache_limit(0)
    lyrics.CACHE_DIR = old


run_steps(app, [(s_fullscreen, 800), (s_fullscreen2, 1500), (s_idle, 800), (s_settings, 500), (s_cache, 300)])
