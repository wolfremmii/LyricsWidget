"""Слой «рабочий стол / поверх окон», компактный режим, размер, окно настроек (живой Manager, readonly)."""
import ctypes
from ctypes import wintypes

from _util import check, make_app, run_steps
from PySide6.QtCore import QEvent
from PySide6.QtGui import QCursor, QEnterEvent
from PySide6.QtWidgets import QWidget

from lw.manager import Manager

u32 = ctypes.windll.user32
u32.GetWindow.restype = wintypes.HWND
u32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
u32.FindWindowW.restype = wintypes.HWND


def z_index(hwnd):
    h, i = u32.GetTopWindow(None), 0
    while h:
        if h == hwnd:
            return i
        h, i = u32.GetWindow(h, 2), i + 1
    return -1


def topmost(hwnd):
    return bool(u32.GetWindowLongW(hwnd, -20) & 8)


app = make_app()
m = Manager(app, readonly=True)
w0 = next(w for w in m.cfg["widgets"] if w.get("type") == "now_playing")
w0.update(layer="desktop", compact=False, x=None, y=None)
m.start()
win = m.windows[w0["id"]]
other = QWidget()
other.setGeometry(win.geometry().adjusted(-40, -40, 40, 40))
other.show()
progman = u32.FindWindowW("Progman", None)


def s_desktop():
    hwnd = int(win.winId())
    win.raise_()
    u32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x13)
    zi, zo, zp = z_index(hwnd), z_index(int(other.winId())), z_index(progman)
    check("рабочий стол: под обычным окном даже после поднятия", zi > zo, f"({zi} / {zo})")
    check("рабочий стол: над самим рабочим столом", zp == -1 or zi < zp)
    m.set_value(w0["id"], "layer", "top")


def s_top():
    other.raise_()
    check("поверх окон: TOPMOST", topmost(int(win.winId())))
    m.set_value(w0["id"], "layer", "desktop")


def s_compact():
    check("снова рабочий стол: не TOPMOST", not topmost(int(win.winId())))
    m.set_value(w0["id"], "compact", True)


def s_hover():
    g = win.geometry()
    check("компактный: полоска", g.height() < 80, f"{g.width()}×{g.height()}")
    QCursor.setPos(g.center())
    app.sendEvent(win, QEnterEvent(win.rect().center(), g.center(), g.center()))


def s_expanded():
    g = win.geometry()
    check("наведение разворачивает", g.height() > 150)
    check("карточка там же, где была", g == win.card_rect())
    QCursor.setPos(g.left() - 300, g.bottom() + 300)
    app.sendEvent(win, QEvent(QEvent.Leave))


def s_collapsed():
    check("ушёл курсор — свернулся", win.geometry().height() < 80)
    m.set_value(w0["id"], "compact", False)
    before = win.geometry().width()
    m.set_value(w0["id"], "size", 0.6)
    check("размер 60 % применился сразу", abs(win.geometry().width() - before * 0.6) <= 2)
    m.set_value(w0["id"], "size", 1.0)
    m.open_settings()
    check("окно настроек открылось", m.settings.isVisible())


run_steps(app, [(s_desktop, 1200), (s_top, 500), (s_compact, 400), (s_hover, 500), (s_expanded, 400),
                (s_collapsed, 1100)])
