"""Запуск. Флаги для проверки отрисовки без Windows-медиа:
  --demo [--cover img] [--lyrics] [--compact] [--size 1.0] [--layer top]
  --screenshot out.png        снимок первого виджета через 1.5 с и выход
  --settings-shot out.png     снимок окна настроек (с --page N — пункт списка)
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from .common import APP_NAME, log
from .draw import app_icon

MENU_QSS = """
QMenu { background: #262626; color: #e8e8e8; border: 1px solid #3a3a3a; padding: 5px; }
QMenu::item { padding: 6px 24px 6px 28px; border-radius: 5px; }
QMenu::item:selected { background: #343a46; }
QMenu::item:disabled { color: #777; }
QMenu::separator { height: 1px; background: #3a3a3a; margin: 5px 8px; }
QMenu::indicator { width: 14px; height: 14px; left: 7px; }
QMenu::indicator:checked { image: none; background: #8090ad; border-radius: 3px; }
"""


def _arg(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main():
    args = sys.argv[1:]
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    app.setStyleSheet(MENU_QSS)

    demo = "--demo" in args
    shot = _arg(args, "--screenshot")
    settings_shot = _arg(args, "--settings-shot")
    # проверочный запуск со снимком: ничего не сохраняет и не уступает уже запущенному виджету
    test_run = any(_arg(args, f) for f in ("--screenshot", "--settings-shot", "--fullscreen-shot", "--panel-shot"))

    from .manager import Manager, notify_running_instance
    if not demo:
        if sys.platform != "win32":
            QMessageBox.warning(None, APP_NAME, "Этот виджет работает только в Windows.\n"
                                                "Для предпросмотра запусти с флагом --demo.")
            return
        if not test_run and notify_running_instance():
            return  # уже запущен — он сам откроет настройки
        try:
            import winrt.windows.media.control  # noqa: F401
        except Exception as e:
            from .common import FROZEN
            hint = "Скачай программу заново." if FROZEN else "Запусти Start.bat."
            QMessageBox.critical(None, APP_NAME, f"Не найдены компоненты Windows Media (winrt).\n{hint}\n\n"
                                                 + repr(e))
            return

    # проверочный запуск со снимком ничего не сохраняет и не трогает автозапуск
    mgr = Manager(app, demo=demo, demo_cover=_arg(args, "--cover"), readonly=test_run)
    if demo and ("--idle" in args or "--weather" in args):  # выдуманная погода
        mgr.weather.set_demo({"temp": float(_arg(args, "--temp", "-4")), "code": int(_arg(args, "--wcode", "61")),
                              "is_day": True})
    if demo and "--idle" in args:  # экран «ничего не играет» с выдуманным треком
        mgr.worker.idle = True
        mgr.last_track = {"title": "Ночной город", "artist": "Демо-исполнитель", "album": "", "app": "Spotify.exe"}
        if _arg(args, "--cover"):
            with open(_arg(args, "--cover"), "rb") as f:
                mgr.last_track_cover = f.read()
    for w in mgr.cfg["widgets"]:
        if "--compact" in args:
            w["compact"] = True
        if _arg(args, "--size"):
            w["size"] = float(_arg(args, "--size"))
        if _arg(args, "--layer"):
            w["layer"] = _arg(args, "--layer")
    mgr.start()
    if demo and _arg(args, "--battery"):  # выдуманные подключённые наушники
        mgr._on_battery([{"name": "Демо-наушники", "level": int(_arg(args, "--battery"))}])
    first = next(iter(mgr.windows.values()), None)
    if "--lyrics" in args and first is not None:
        first.mode = "lyrics"

    for kv in [a for a in args if a.startswith("--set=")]:  # --set=color_bg=#203040 и т. п.
        k, _, v = kv[6:].partition("=")
        for w in mgr.cfg["widgets"]:
            mgr.set_value(w["id"], k, None if v == "None" else (float(v) if v.replace(".", "").isdigit() else v))
    fs_shot = _arg(args, "--fullscreen-shot")
    if fs_shot:
        QTimer.singleShot(300, mgr.open_fullscreen)
        QTimer.singleShot(int(_arg(args, "--delay", "2500")),
                          lambda: (mgr.fullscreen.grab().save(fs_shot), mgr.fullscreen.close(), app.quit()))
    panel_shot = _arg(args, "--panel-shot")
    if ("--edit" in args or panel_shot) and first is not None:
        mgr.edit_widget(first.cfg["id"])
    if panel_shot:
        QTimer.singleShot(1200, lambda: mgr.editor.grab().save(panel_shot))
    if shot and first is not None:
        QTimer.singleShot(1500, lambda: (first.grab().save(shot), app.quit()))
    if settings_shot:
        def grab_settings():
            mgr.open_settings()
            mgr.settings.select_index(int(_arg(args, "--page", "0")))
            if _arg(args, "--tab"):  # вкладка на странице виджета
                from PySide6.QtWidgets import QButtonGroup
                for g in mgr.settings.scroll.widget().findChildren(QButtonGroup):
                    g.button(int(_arg(args, "--tab"))).click()
            QTimer.singleShot(400, lambda: (mgr.settings.grab().save(settings_shot), app.quit()))
        QTimer.singleShot(800, grab_settings)

    try:
        sys.exit(app.exec())
    except SystemExit:
        raise
    except Exception as e:  # pragma: no cover
        log("fatal:", repr(e))
        raise
