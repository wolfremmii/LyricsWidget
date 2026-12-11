"""Виджет «Заряд устройств»: разбор сообщений наушников, данные, формы, прослушивание, настройки (демо)."""
from _util import check, make_app, run_steps
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QButtonGroup, QMessageBox

from lw.buds import parse_apple, parse_fast_pair
from lw.manager import Manager

h = bytes.fromhex
# Apple: левый 90 %, правый 100 % (заряжается), кейс 100 % (заряжается)
info = parse_apple(h("0719011420559a5a0a00"))
check("AirPods: левый, правый, кейс", info and info["name"] == "AirPods Pro 2" and (
    info["left"], info["right"], info["case"], info["right_charging"], info["left_charging"]) == (
    90, 100, 100, True, False))
info = parse_apple(h("07190109205505f60a00"))
check("Beats Studio3: накладные — один заряд", info and info["single"] and info["level"] == 50)
check("чужие сообщения Apple отбрасываются", parse_apple(h("1005")) is None)
# Fast Pair: настоящие сообщения из эфира без поля заряда — пропускаем
check("Fast Pair без заряда — пропуск", parse_fast_pair(h("10600f171b044fe0218a49466a91d99e")) is None
      and parse_fast_pair(h("aabbcc")) is None)
info = parse_fast_pair(h("0040aabbccdd1155335ada7f"))  # фильтр 4 байта, соль, заряд 90 / 90 ⚡ / кейс ?
check("Fast Pair: левый, правый ⚡, кейса нет", info and (info["left"], info["right"], info["case"],
                                                         info["right_charging"]) == (90, 90, None, True))
info = parse_fast_pair(h("00001155334" "07f7f"))
check("Fast Pair: накладные — один заряд", info and info["single"] and info["level"] == 64)

app = make_app()
m = Manager(app, demo=True)
watch = []
m.worker.set_buds_watch = lambda on: watch.append(on)
m.start()
A = QGuiApplication.primaryScreen().availableGeometry()
S = {}
AIRPODS = {"name": "AirPods Pro 2", "source": "apple", "single": False, "left": 70, "right": None, "case": 100,
           "left_charging": True, "right_charging": False, "case_charging": False}


def s1():
    check("без виджета заряда наушники не слушаем", not any(watch[-1:]))
    S["wid"] = wid = m.add_widget("battery")
    win = S["win"] = m.windows[wid]
    check("виджет добавлен и на экране", win.isVisible() and A.contains(win.geometry()))
    check("включилось прослушивание наушников", watch and watch[-1] is True)
    m._on_buds([AIRPODS])
    m._on_battery([{"name": "JBL", "level": 80, "kind": "headphones"},
                   {"name": "iPhone", "level": 66, "kind": "phone"},
                   {"name": "AirPods Pro", "level": 70, "kind": "headphones"}])
    kinds = [k for k, *_ in win.items]
    check("AirPods по отдельности, без телефона и без дубля", "airpod_l" in kinds and "case" in kinds
          and "airpod_r" not in kinds and "phone" not in kinds and kinds.count("headphones") == 1, str(kinds))
    # наушники с Fast Pair, подключённые к компьютеру: имя берём у Windows, общий заряд не дублируем
    m._on_buds([{"name": "Наушники", "source": "fastpair", "single": False, "left": 60, "right": 50, "case": None,
                 "left_charging": False, "right_charging": False, "case_charging": False}])
    m._on_battery([{"name": "WF-1000XM5", "level": 50, "kind": "headphones"}])
    names = [n for *_x, n in win.items]
    kinds = [k for k, *_ in win.items]
    check("Fast Pair: вкладыши по отдельности, имя от Windows, без дубля",
          kinds.count("bud_l") == 1 and "headphones" not in kinds and "WF-1000XM5: левый" in names, str(names))
    m._on_battery([])
    m._on_buds([{"name": "Beats Studio3", "source": "apple", "single": True, "level": 40, "charging": True}])
    check("накладные — одно кольцо", [k for k, *_ in win.items].count("headphones") == 1)
    w0 = win.width()
    m.set_value(wid, "layout", "grid")
    check("квадрат 2×2 — квадратный", abs(win.width() - win.height()) <= 1 and win.width() < w0)
    m.set_value(wid, "show_buds", False)
    check("наушники выключены — их нет и не слушаем",
          not any(k.startswith(("airpod", "bud")) for k, *_ in win.items) and watch[-1] is False)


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
    # старый ключ show_airpods (2.3) переезжает в show_buds
    old = {"type": "battery", "id": "old", "show_airpods": False}
    m.cfg["widgets"].append(old)
    m._normalize()
    check("настройка из 2.3 (show_airpods) перенесена", old.get("show_buds") is False and "show_airpods" not in old)
    m.cfg["widgets"].remove(old)


run_steps(app, [(s1, 700), (s2, 800)])
