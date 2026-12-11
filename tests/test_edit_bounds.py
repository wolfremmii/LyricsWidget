"""Режим редактирования (уголок, размер по слоям, цвета) и границы экрана (демо)."""
import ctypes

from _util import check, make_app, run_steps
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QMouseEvent

from lw.manager import Manager

app = make_app()
m = Manager(app, demo=True)
m.start()
w = m.cfg["widgets"][0]
wid = w["id"]
win = m.windows[wid]
A = QGuiApplication.primaryScreen().availableGeometry()


def topmost():
    return bool(ctypes.windll.user32.GetWindowLongW(int(win.winId()), -20) & 8)


def mouse(t, local, glob):
    app.sendEvent(win, QMouseEvent(t, QPointF(local), QPointF(glob), Qt.LeftButton,
                                   Qt.LeftButton if t != QEvent.MouseButtonRelease else Qt.NoButton, Qt.NoModifier))


def drag(dx, dy, local=None):
    local = local or QPoint(40, win.height() // 2)
    start = win.geometry().topLeft() + local
    mouse(QEvent.MouseButtonPress, local, start)
    for i in range(1, 6):
        mouse(QEvent.MouseMove, local, start + QPoint(dx * i // 5, dy * i // 5))
    mouse(QEvent.MouseButtonRelease, local, start + QPoint(dx, dy))


def s1():
    w["x"], w["y"] = 100, 100
    win.apply_geometry()
    m.edit_widget(wid)


def s2():
    check("редактирование: панель открыта и виджет поверх всех", m.editor and m.editor.isVisible() and topmost())
    check("панель не перекрывает виджет", not m.editor.frameGeometry().intersects(win.frameGeometry()))
    g = win.geometry()
    local = QPoint(g.width() - 8, g.height() - 8)
    start = g.topLeft() + local
    S["size0"] = win.cur_size()
    mouse(QEvent.MouseButtonPress, local, start)
    mouse(QEvent.MouseMove, local + QPoint(g.width() // 2, 0), start + QPoint(g.width() // 2, 0))
    mouse(QEvent.MouseButtonRelease, local + QPoint(g.width() // 2, 0), start + QPoint(g.width() // 2, 0))


def s3():
    check("уголок увеличил примерно в 1.5 раза", abs(win.cur_size() - S["size0"] * 1.5) < 0.05, str(w["size"]))
    m.set_value(wid, "layer", "top")
    m.set_value(wid, "size_top", 0.6)
    check("поверх окон — свой размер", abs(win.cur_size() - 0.6) < 0.01)
    m.set_value(wid, "layer", "desktop")
    check("на рабочем столе — прежний", abs(win.cur_size() - w["size"]) < 0.01)
    m.set_value(wid, "color_accent", "#c0623a")
    check("цвет акцента применился", win.pal.fill.name() == "#c0623a")
    m.run_action(wid, "reset_colors")
    check("сброс цветов", w["color_accent"] is None)
    m.stop_editing()
    m.set_value(wid, "size", 1.0)


def s4():
    check("после «Готово» — снова под окнами", not topmost() and not win.editing)
    for name, dx, dy in (("вправо", 3000, 0), ("вниз", 0, 3000), ("влево-вверх", -5000, -5000)):
        drag(dx, dy)
        check(f"перетаскивание {name}: на экране", A.contains(win.geometry()), str(win.geometry().getRect()))
    m.set_value(wid, "x", None)
    m.set_value(wid, "size", 2.0)
    check("200 % у края — сдвинулся внутрь", A.contains(win.geometry()))
    m.set_value(wid, "size", 1.0)
    w["x"], w["y"] = 5000, 5000
    m._relayout_all()
    check("позиция за всеми экранами — вернулся в угол", A.contains(win.geometry()))


S = {}
run_steps(app, [(s1, 700), (s2, 600), (s3, 500), (s4, 500)])
