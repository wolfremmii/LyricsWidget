"""Startup. Flags for checking the rendering without Windows media:
  --demo [--cover img] [--lyrics] [--compact] [--size 1.0] [--layer top]
  --screenshot out.png        a picture of the first widget after 1.5 s, then exit
  --lang en|ru                interface language for this run
  --settings-shot out.png     a picture of the settings window (with --page N: menu item)
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from . import i18n
from .common import APP_NAME, load_config, log
from .draw import app_icon
from .i18n import ENV_VAR, tr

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

    if _arg(args, "--lang"):
        os.environ[ENV_VAR] = _arg(args, "--lang")
    i18n.set_language(load_config()["general"].get("language"))  # for messages shown before Manager starts

    demo = "--demo" in args
    shot = _arg(args, "--screenshot")
    settings_shot = _arg(args, "--settings-shot")
    # a test run with a screenshot: saves nothing and does not yield to a widget that is already running
    test_run = any(_arg(args, f) for f in ("--screenshot", "--settings-shot", "--fullscreen-shot", "--panel-shot"))

    from .manager import Manager, notify_running_instance
    if not demo:
        if sys.platform != "win32":
            QMessageBox.warning(None, APP_NAME, tr("This widget only works on Windows.\n"
                                                   "Use the --demo flag for a preview."))
            return
        if not test_run and notify_running_instance():
            return  # already running: that instance opens the settings
        try:
            import winrt.windows.media.control  # noqa: F401
        except Exception as e:
            from .common import FROZEN
            hint = tr("Download the application again.") if FROZEN else tr("Run Start.bat.")
            text = tr("Windows Media components (winrt) were not found.")
            QMessageBox.critical(None, APP_NAME, f"{text}\n{hint}\n\n{e!r}")
            return

    # a test run with a screenshot saves nothing and does not touch the startup setting
    mgr = Manager(app, demo=demo, demo_cover=_arg(args, "--cover"), readonly=test_run)
    if demo and ("--idle" in args or "--weather" in args):  # made-up weather
        mgr.weather.set_demo({"temp": float(_arg(args, "--temp", "-4")), "code": int(_arg(args, "--wcode", "61")),
                              "is_day": True})
    if demo and "--idle" in args:  # idle screen with a made-up track
        mgr.worker.idle = True
        mgr.last_track = {"title": "City Lights", "artist": "Demo Artist", "album": "", "app": "Spotify.exe"}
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
    if demo and _arg(args, "--battery"):  # made-up connected headphones
        mgr._on_battery([{"name": "Demo Headphones", "level": int(_arg(args, "--battery"))}])
    first = next(iter(mgr.windows.values()), None)
    if "--lyrics" in args and first is not None:
        first.mode = "lyrics"

    for kv in [a for a in args if a.startswith("--set=")]:  # --set=color_bg=#203040 and so on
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
            if _arg(args, "--tab"):  # tab on the widget page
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
