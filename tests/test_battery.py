"""Виджет «Заряд устройств»: данные, формы, прослушивание AirPods, настройки, удаление (демо)."""
from _util import check, make_app, run_steps
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QButtonGroup, QMessageBox

from lw.airpods import parse
from lw.manager import Manager

# разбор сообщения AirPods: левый 90 %, правый 100 % (заряжается), кейс 100 % (заряжается)
info = parse(bytes.fromhex("0719011420559a5a0a00"))
check("разбор сообщения AirPods", info and (info["left"], info["right"], info["case"], info["right_charging"],
                                            info["case_charging"], info["left_charging"]) == (90, 100, 100, True,
                                                                                              True, False))
check("чужие сообщения отбрасываются", parse(bytes.fromhex("1005")) is None)

app = make_app()
m = Manager(app, demo=True)
watch = []
m.worker.set_airpods_watch = lambda on: watch.append(on)
m.start()
A = QGuiApplication.primaryScreen().availableGeometry()
S = {}


def s1():
    check("без виджета заряда AirPods не слушаем", not any(watch[-1:]))
    S["wid"] = wid = m.add_widget("battery")
    win = S["win"] = m.windows[wid]
    check("виджет добавлен и на экране", win.isVisible() and A.contains(win.geometry()))
    check("включилось прослушивание AirPods", watch and watch[-1] is True)
    m._on_airpods({"name": "AirPods Pro 2", "left": 70, "right": None, "case": 100, "left_charging": True,
                   "right_charging": False, "case_charging": False})
    m._on_battery([{"name": "JBL", "level": 80, "kind": "headphones"},
                   {"name": "iPhone", "level": 66, "kind": "phone"},
                   {"name": "AirPods Pro", "level": 70, "kind": "headphones"}])
    kinds = [k for k, *_ in win.items]
    check("AirPods по отдельности, без телефона и без дубля", "airpod_l" in kinds and "case" in kinds
          and "airpod_r" not in kinds and "phone" not in kinds and kinds.count("headphones") == 1, str(kinds))
    w0 = win.width()
    m.set_value(wid, "layout", "grid")
    check("квадрат 2×2 — квадратный", abs(win.width() - win.height()) <= 1 and win.width() < w0)
    m.set_value(wid, "show_airpods", False)
    check("AirPods выключены — их нет и не слушаем",
          not any(k.startswith("airpod") for k, *_ in win.items) and watch[-1] is False)


def s2():
    m.open_settings(S["wid"])
    groups = m.settings.scroll.widget().findChildren(QButtonGroup)
    names = [b.text() for b in groups[0].buttons()] if groups else []
    check("свои вкладки в настройках", names == ["Основное", "Устройства", "Вид"], str(names))
    m.edit_widget(S["wid"])
    check("режим редактирования работает", m.editor is not None and S["win"].editing)
    m.stop_editing()
    QMessageBox.exec = lambda self: self.buttons()[0].click() or 0
    m.settings._delete(S["wid"])
    check("удалён, прослушивание выключено", S["wid"] not in m.windows and watch[-1] is False)


run_steps(app, [(s1, 700), (s2, 800)])
