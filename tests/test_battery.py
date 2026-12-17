"""Device battery widget: parsing headphone messages, data, layouts, listening, settings (demo)."""
from _util import check, make_app, run_steps
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QButtonGroup, QMessageBox

from lw.buds import parse_apple, parse_fast_pair
from lw.manager import Manager

h = bytes.fromhex
# Apple: left 90%, right 100% (charging), case 100% (charging)
info = parse_apple(h("0719011420559a5a0a00"))
check("AirPods: left, right, case", info and info["name"] == "AirPods Pro 2" and (
    info["left"], info["right"], info["case"], info["right_charging"], info["left_charging"]) == (
    90, 100, 100, True, False))
info = parse_apple(h("07190109205505f60a00"))
check("Beats Studio3: over-ear, one level", info and info["single"] and info["level"] == 50)
check("other Apple messages are rejected", parse_apple(h("1005")) is None)
# Fast Pair: real messages without the battery field are skipped
check("Fast Pair without battery is skipped", parse_fast_pair(h("10600f171b044fe0218a49466a91d99e")) is None
      and parse_fast_pair(h("aabbcc")) is None)
info = parse_fast_pair(h("0040aabbccdd1155335ada7f"))  # 4-byte filter, salt, battery 90 / 90 ⚡ / case ?
check("Fast Pair: left, right ⚡, no case", info and (info["left"], info["right"], info["case"],
                                                         info["right_charging"]) == (90, 90, None, True))
info = parse_fast_pair(h("00001155334" "07f7f"))
check("Fast Pair: over-ear, one level", info and info["single"] and info["level"] == 64)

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
    check("no listening for headphones without the battery widget", not any(watch[-1:]))
    S["wid"] = wid = m.add_widget("battery")
    win = S["win"] = m.windows[wid]
    check("widget is added and on the screen", win.isVisible() and A.contains(win.geometry()))
    check("listening for headphones is on", watch and watch[-1] is True)
    m._on_buds([AIRPODS])
    m._on_battery([{"name": "JBL", "level": 80, "kind": "headphones"},
                   {"name": "iPhone", "level": 66, "kind": "phone"},
                   {"name": "AirPods Pro", "level": 70, "kind": "headphones"}])
    kinds = [k for k, *_ in win.items]
    check("AirPods by part, no phone and no duplicate", "airpod_l" in kinds and "case" in kinds
          and "airpod_r" not in kinds and "phone" not in kinds and kinds.count("headphones") == 1, str(kinds))
    # Fast Pair headphones connected to the computer: the name comes from Windows, no duplicate overall level
    m._on_buds([{"name": "Headphones", "source": "fastpair", "single": False, "left": 60, "right": 50, "case": None,
                 "left_charging": False, "right_charging": False, "case_charging": False}])
    m._on_battery([{"name": "WF-1000XM5", "level": 50, "kind": "headphones"}])
    names = [n for *_x, n in win.items]
    kinds = [k for k, *_ in win.items]
    check("Fast Pair: earbuds by part, name from Windows, no duplicate",
          kinds.count("bud_l") == 1 and "headphones" not in kinds and "WF-1000XM5: left" in names, str(names))
    m._on_battery([])
    m._on_buds([{"name": "Beats Studio3", "source": "apple", "single": True, "level": 40, "charging": True}])
    check("over-ear headphones have one ring", [k for k, *_ in win.items].count("headphones") == 1)
    w0 = win.width()
    m.set_value(wid, "layout", "grid")
    check("2×2 layout is square", abs(win.width() - win.height()) <= 1 and win.width() < w0)
    m.set_value(wid, "show_buds", False)
    check("headphones turned off: not shown and no listening",
          not any(k.startswith(("airpod", "bud")) for k, *_ in win.items) and watch[-1] is False)


def s2():
    m.open_settings(S["wid"])
    groups = m.settings.scroll.widget().findChildren(QButtonGroup)
    names = [b.text() for b in groups[0].buttons()] if groups else []
    check("own tabs in the settings", names == ["General", "Devices", "Appearance"], str(names))
    m.edit_widget(S["wid"])
    check("edit mode works", m.editor is not None and S["win"].editing)
    m.stop_editing()
    QMessageBox.exec = lambda self: self.buttons()[0].click() or 0
    m.settings._delete(S["wid"])
    check("deleted, listening is off", S["wid"] not in m.windows and watch[-1] is False)
    # the old key show_airpods (2.3) becomes show_buds
    old = {"type": "battery", "id": "old", "show_airpods": False}
    m.cfg["widgets"].append(old)
    m._normalize()
    check("the 2.3 setting (show_airpods) is migrated", old.get("show_buds") is False and "show_airpods" not in old)
    m.cfg["widgets"].remove(old)


run_steps(app, [(s1, 700), (s2, 800)])
