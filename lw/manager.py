"""Manager: one track source for all widgets, windows by config, tray, settings, first run."""
from __future__ import annotations

import getpass
import json
import os
import threading
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import i18n, lyrics, system
from .common import (APP_NAME, GENERAL_DEFAULTS, LAST_COVER_PATH, LAST_TRACK_PATH, load_config, log,
                     save_config)
from .draw import app_icon
from .i18n import tr
from .lyrics import Lyrics
from .media import TrackState
from .weather import WeatherService
from .widgets import WIDGET_TYPES

SERVER_NAME = f"{APP_NAME}-{getpass.getuser()}"


def notify_running_instance(message: bytes = b"settings") -> bool:
    """If the application is already running, ask it to open the settings and return True."""
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(message)
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


class Manager(QObject):
    def __init__(self, app: QApplication, demo: bool = False, demo_cover: str | None = None,
                 readonly: bool = False):
        super().__init__()
        self.app = app
        self.demo = demo
        self.readonly = demo or readonly   # test run: nothing is saved or configured
        self.cfg = {"version": 2, "general": dict(GENERAL_DEFAULTS, first_run_done=True),
                    "widgets": []} if demo else load_config()
        self.general = self.cfg["general"]
        i18n.set_language(self.general.get("language"))
        self.windows: dict = {}
        self.settings = None
        self.editor = None
        self.editing_wid = None
        self.desktop_shown = False     # the desktop is in the foreground (Win+D), see _watch_desktop
        self.desktop_hwnd = None
        # last played track and weather, for the idle screen
        self.last_track, self.last_track_cover = (None, None) if demo else self._load_last_track()
        self._pending_play_until = 0.0
        self.fullscreen = None
        self.weather = WeatherService(self.general)
        self.weather.updated.connect(self._on_weather)
        self.last_state = TrackState(stamp=time.monotonic())
        self.last_cover = ((), None)
        self.last_lyrics = ((), Lyrics("none"))

        self._normalize()
        lyrics.set_cache_limit(self.general.get("cache_limit_mb", 0))

        if demo:
            from .media import DemoWorker
            self.worker = DemoWorker(demo_cover)
        else:
            from .media import MediaWorker
            self.worker = MediaWorker(self.general)
        self.worker.state_changed.connect(self._on_state)
        self.worker.cover_changed.connect(self._on_cover)
        self.worker.lyrics_changed.connect(self._on_lyrics)
        self.worker.failed.connect(self._on_failed)
        self.worker.battery_changed.connect(self._on_battery)
        self.worker.buds_changed.connect(self._on_buds)
        self.last_battery = []
        self.last_buds = []
        app.aboutToQuit.connect(self.worker.stop)

        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(self.save_now)

        # screens changed (a monitor was unplugged, the resolution changed, the taskbar moved):
        # bring the widgets back inside the screen
        self._relayout_timer = QTimer(self, singleShot=True, interval=300)
        self._relayout_timer.timeout.connect(self._relayout_all)
        app.screenAdded.connect(self._watch_screen)
        app.screenRemoved.connect(lambda _s: self._relayout_timer.start())
        for scr in app.screens():
            self._watch_screen(scr)

        # Win+D: watch whether the desktop became the active window (cheap: one WinAPI call per 150 ms)
        self._desk_timer = QTimer(self, interval=150)
        self._desk_timer.timeout.connect(self._watch_desktop)

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.tray.setToolTip(APP_NAME)
            self.tray_menu = QMenu()
            self.tray_menu.aboutToShow.connect(self._fill_tray_menu)
            self.tray.setContextMenu(self.tray_menu)
            self.tray.activated.connect(self._tray_click)

        self.server = None
        if not self.readonly:
            self.server = QLocalServer(self)
            QLocalServer.removeServer(SERVER_NAME)
            if self.server.listen(SERVER_NAME):
                self.server.newConnection.connect(self._on_connection)
            else:
                log("local server error:", self.server.errorString())

    # ───────────── config ─────────────
    def _normalize(self):
        used = set()
        for w in self.cfg["widgets"]:
            cls = WIDGET_TYPES.get(w.get("type"))
            if cls is None:
                continue  # unknown type (from a future version): leave it alone
            if "show_airpods" in w:  # 2.3: "AirPods" → any wireless headphones
                w.setdefault("show_buds", w.pop("show_airpods"))
            if w.get("name") in i18n.all_translations(cls.TITLE):  # up to 2.4 the default title was saved
                w["name"] = ""
            for k, v in cls.defaults().items():
                w.setdefault(k, v)
            if not w.get("id") or w["id"] in used:
                w["id"] = self._new_id()
            used.add(w["id"])
        if not self.cfg["widgets"]:
            self.cfg["widgets"].append(self._new_widget_cfg("now_playing"))

    def _new_id(self) -> str:
        ids = {w.get("id") for w in self.cfg["widgets"]}
        n = 1
        while f"w{n}" in ids:
            n += 1
        return f"w{n}"

    def _new_widget_cfg(self, type_name: str) -> dict:
        cls = WIDGET_TYPES[type_name]
        w = cls.defaults()
        w["id"] = self._new_id()
        w["type"] = type_name
        same = [x for x in self.cfg["widgets"] if x.get("type") == type_name]
        if same:
            w["name"] = f"{cls.title()} {len(same) + 1}"
        return w

    def widget_cfg(self, wid: str) -> dict | None:
        return next((w for w in self.cfg["widgets"] if w.get("id") == wid), None)

    def save_later(self):
        if not self.readonly:
            self._save_timer.start()

    def save_now(self):
        if not self.readonly:
            save_config(self.cfg)

    def set_value(self, wid: str, key: str, value, source=None):
        """Change a widget setting and apply it at once. source is the window the change came from
        (it is not rebuilt, so that the slider under the mouse is not disturbed)."""
        w = self.widget_cfg(wid)
        if w is None or w.get(key) == value:
            return
        w[key] = value
        if key == "enabled":
            if not value and wid == self.editing_wid:
                self.stop_editing()
            self._sync_window(w)
        elif wid in self.windows:
            self.windows[wid].apply_config(key)
        if key == "show_buds":
            self._update_buds_watch()
        self.notify(wid, source)

    def notify(self, wid: str, source=None):
        """Widget settings changed: save and refresh the open settings and editor windows."""
        self.save_later()
        for view in (self.settings, self.editor):
            if view is not None and view is not source:
                view.refresh(wid)
        self.editor_follow()

    # ───────────── edit mode ─────────────
    def edit_widget(self, wid: str):
        w = self.widget_cfg(wid)
        if w is None:
            return
        self.stop_editing()
        if not w.get("enabled", True):
            self.set_value(wid, "enabled", True)
        win = self.windows.get(wid)
        if win is None:
            return
        from .editor import EditPanel
        self.editing_wid = wid
        win.set_editing(True)
        self.editor = EditPanel(self, wid)
        self.editor.follow()
        self.editor.show()
        self.editor.raise_()
        self.editor.activateWindow()

    def stop_editing(self):
        if self.editor is not None:
            ed, self.editor = self.editor, None
            ed.hide()
            ed.deleteLater()
        wid, self.editing_wid = self.editing_wid, None
        if wid in self.windows:
            self.windows[wid].set_editing(False)
            self.save_later()

    def editor_follow(self):
        if self.editor is not None:
            self.editor.follow()

    def set_general(self, key: str, value):
        self.general[key] = value
        if key == "cache_limit_mb":
            lyrics.set_cache_limit(value)
            lyrics.enforce_cache_limit()
        elif key.startswith("weather_"):
            self.weather.refresh()
        elif key == "language":
            i18n.set_language(value)
            QTimer.singleShot(0, self._apply_language)  # later: the signal comes from the window being rebuilt
        self.save_later()

    def _apply_language(self):
        """Show everything in the new language. Menus are filled on every opening, so they need nothing."""
        for w in self.windows.values():
            w.apply_language()
        if self.editor is not None and self.editing_wid:
            self.editor.refresh(self.editing_wid)
        if self.settings is not None:
            old, self.settings = self.settings, None
            visible, geometry, current = old.isVisible(), old.geometry(), old._current
            old.close()
            old.deleteLater()
            if visible:
                self.open_settings(current)
                self.settings.setGeometry(geometry)

    # ───────────── windows ─────────────
    def start(self):
        for w in self.cfg["widgets"]:
            self._sync_window(w)
        if self.tray:
            self.tray.show()
        self.worker.start()
        if system.IS_WIN:
            self._desk_timer.start()
        if not self.demo:
            self.weather.start()
        if not self.readonly:
            system.refresh_autostart()
            threading.Thread(target=lyrics.enforce_cache_limit, daemon=True).start()
            if self.general.get("first_run_done"):
                threading.Thread(target=system.refresh_icon_and_shortcuts, daemon=True).start()
            QTimer.singleShot(0, self._first_run)

    def _sync_window(self, w: dict):
        wid = w["id"]
        cls = WIDGET_TYPES.get(w.get("type"))
        if w.get("enabled", True) and cls is not None:
            if wid not in self.windows:
                win = cls(w, self)
                win.on_cover(self.last_cover)
                win.on_lyrics(self.last_lyrics)
                win.on_state(self.last_state)
                win.on_idle(self.last_track, self.last_track_cover)
                win.on_weather(self.weather.current())
                win.on_battery(self.last_battery)
                win.on_buds(self.last_buds)
                self.windows[wid] = win
                win.show()
        elif wid in self.windows:
            win = self.windows.pop(wid)
            win.hide()
            win.deleteLater()
        self._update_buds_watch()

    def add_widget(self, type_name: str = "now_playing") -> str:
        w = self._new_widget_cfg(type_name)
        first = next(iter(self.windows.values()), None)
        if first is not None:  # shift it a little so that it does not cover the first one exactly
            r = first.card_rect()
            w["x"], w["y"] = r.x() - 40, r.y() + 40
        self.cfg["widgets"].append(w)
        self._sync_window(w)
        self.save_later()
        return w["id"]

    def remove_widget(self, wid: str):
        w = self.widget_cfg(wid)
        if w is None:
            return
        if wid == self.editing_wid:
            self.stop_editing()
        w["enabled"] = False
        self._sync_window(w)
        self.cfg["widgets"].remove(w)
        self.save_later()

    def run_action(self, wid: str, action: str):
        if action == "edit_on_screen":
            self.edit_widget(wid)
            return
        win = self.windows.get(wid)
        if win is not None:
            win.run_action(action)

    def _watch_screen(self, scr):
        scr.availableGeometryChanged.connect(lambda _g: self._relayout_timer.start())
        scr.geometryChanged.connect(lambda _g: self._relayout_timer.start())
        self._relayout_timer.start()

    def _relayout_all(self):
        for w in self.windows.values():
            if not w.press:
                w.apply_geometry()
        self.editor_follow()

    def _watch_desktop(self):
        desk = system.foreground_desktop()
        shown = desk is not None
        if shown == self.desktop_shown and desk == self.desktop_hwnd:
            return
        self.desktop_shown, self.desktop_hwnd = shown, desk
        for w in self.windows.values():
            if shown:
                w.raise_above_desktop(desk)
            else:
                w._sync_z_order()  # back down, below other windows

    # ───────────── track ─────────────
    def _views(self):
        """Everything that shows the track: widget windows and full-screen mode."""
        views = list(self.windows.values())
        if self.fullscreen is not None:
            views.append(self.fullscreen)
        return views

    def open_fullscreen(self, wid: str | None = None):
        from .fullscreen import FullscreenView
        if self.fullscreen is not None:
            self.fullscreen.raise_()
            self.fullscreen.activateWindow()
            return
        w = self.widget_cfg(wid) if wid else None
        if w is None or w.get("type") != "now_playing":  # the font and lyrics offset come from the player widget
            w = next((x for x in self.cfg["widgets"] if x.get("type") == "now_playing"), w)
        src = self.windows.get(w["id"]) if w else None
        fs = FullscreenView(self, w or {})
        fs.on_cover(self.last_cover)
        fs.on_lyrics(self.last_lyrics)
        fs.on_state(self.last_state)
        fs.on_idle(self.last_track, self.last_track_cover)
        fs.on_weather(self.weather.current())
        scr = (src.screen() if src is not None else None) or self.app.primaryScreen()
        fs.winId()
        fs.windowHandle().setScreen(scr)
        fs.setGeometry(scr.geometry())
        self.fullscreen = fs
        # corner widgets are hidden during full screen (those that were visible are restored afterwards)
        self.stop_editing()
        self._hidden_for_fullscreen = [w for w in self.windows.values() if w.isVisible()]
        for w in self._hidden_for_fullscreen:
            w.hide()
        fs.showFullScreen()
        fs.activateWindow()

    def fullscreen_closed(self, view):
        if self.fullscreen is view:
            self.fullscreen = None
            for w in getattr(self, "_hidden_for_fullscreen", []):
                if w in self.windows.values():
                    w.show()
            self._hidden_for_fullscreen = []

    def _on_state(self, st):
        self.last_state = st
        for w in self._views():
            w.on_state(st)
        if st.has_session and st.title:
            app = str(st.key[0]) if st.key else ""
            lt = {"title": st.title, "artist": st.artist, "album": st.album, "app": app}
            if self.last_track is None or any(self.last_track.get(k) != lt[k] for k in ("title", "artist", "app")):
                self.last_track, self.last_track_cover = lt, None
                self._save_last_track()
                self._emit_idle()
            # "play last track": Spotify was launched, so start playback as soon as it appears
            if self._pending_play_until and time.monotonic() < self._pending_play_until \
                    and "spotify" in app.lower():
                self._pending_play_until = 0.0
                if not st.playing:
                    self.command("toggle")

    def _on_cover(self, payload):
        self.last_cover = payload
        for w in self._views():
            w.on_cover(payload)
        key, data = payload
        lt = self.last_track
        if data and key and lt and (str(key[0]), key[1], key[2]) == (lt["app"], lt["title"], lt["artist"]) \
                and data != self.last_track_cover:
            self.last_track_cover = data
            self._save_last_track(cover=True)
            self._emit_idle()

    # ───────────── idle screen ─────────────
    def _load_last_track(self):
        try:
            with open(LAST_TRACK_PATH, encoding="utf-8") as f:
                lt = json.load(f)
            if not isinstance(lt, dict) or not lt.get("title"):
                return None, None
        except Exception:
            return None, None
        cover = None
        try:
            with open(LAST_COVER_PATH, "rb") as f:
                cover = f.read() or None
        except OSError:
            pass
        return lt, cover

    def _save_last_track(self, cover: bool = False):
        if self.readonly:
            return
        try:
            if cover:
                with open(LAST_COVER_PATH, "wb") as f:
                    f.write(self.last_track_cover or b"")
            else:
                with open(LAST_TRACK_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.last_track, f, ensure_ascii=False)
                if os.path.exists(LAST_COVER_PATH):  # the cover belonged to the previous track
                    os.remove(LAST_COVER_PATH)
        except Exception as e:
            log("last track save error:", e)

    def _emit_idle(self):
        for w in self._views():
            w.on_idle(self.last_track, self.last_track_cover)

    def _on_weather(self, data):
        for w in self._views():
            w.on_weather(data)

    def _on_battery(self, devices):
        self.last_battery = devices
        for w in self.windows.values():
            w.on_battery(devices)

    def _on_buds(self, devices):
        self.last_buds = devices or []
        for w in self.windows.values():
            w.on_buds(self.last_buds)

    def _update_buds_watch(self):
        """Listen for headphones only while a battery widget with headphones enabled is visible."""
        want = any(w.get("type") == "battery" and w.get("enabled", True) and w.get("show_buds", True)
                   for w in self.cfg["widgets"])
        self.worker.set_buds_watch(want)

    def can_play_last(self) -> bool:
        return bool(self.last_track) and "spotify" in self.last_track.get("app", "").lower()

    def play_last(self):
        """The Play button on the idle screen: launch Spotify and start the music."""
        if not self.can_play_last():
            return
        try:
            os.startfile("spotify:")
            self._pending_play_until = time.monotonic() + 30
        except Exception as e:
            log("start spotify error:", e)

    def _on_lyrics(self, payload):
        self.last_lyrics = payload
        for w in self._views():
            w.on_lyrics(payload)

    def _on_failed(self, msg):
        for w in self._views():
            w.on_failed(msg)

    def command(self, name, *args):
        self.worker.command(name, *args)

    # ───────────── choosing and editing lyrics ─────────────
    def open_lyrics_dialog(self):
        st = self.last_state
        if not st.has_session or not st.title:
            return
        from .lyrics_dialog import LyricsDialog
        if getattr(self, "_lyrics_dialog", None) is not None:
            self._lyrics_dialog.close()
        self._lyrics_dialog = LyricsDialog(self, st, self.last_lyrics[1])
        self._lyrics_dialog.show()
        self._lyrics_dialog.raise_()
        self._lyrics_dialog.activateWindow()

    def _show_lyrics_for(self, st):
        """Reload the lyrics of the current track (custom .lrc or chosen version) and show them."""
        if st.key != self.last_state.key:
            return
        lyr = lyrics.load_lyrics(st.artist, st.title, st.album, st.duration)
        self._on_lyrics((st.key, lyr))

    def choose_lyrics_variant(self, st, variant: dict):
        try:
            os.remove(lyrics.custom_path(st.artist, st.title))  # choosing a version replaces custom lyrics
        except OSError:
            pass
        lyrics.pin_variant(st.artist, st.title, variant)
        self._show_lyrics_for(st)

    def edit_lyrics(self, st, current):
        """Custom lyrics in Notepad: create an .lrc from what is shown now and watch for saving."""
        path = lyrics.custom_path(st.artist, st.title)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8-sig") as f:  # BOM, so that Notepad detects UTF-8 reliably
                f.write(lyrics.to_lrc(current, st.artist, st.title))
        self._watch_lrc(path, st)
        try:
            import subprocess
            subprocess.Popen(["notepad.exe", path])
        except Exception as e:
            log("notepad error:", e)
            os.startfile(os.path.dirname(path))

    def _watch_lrc(self, path, st):
        from PySide6.QtCore import QFileSystemWatcher
        if getattr(self, "_lrc_watcher", None) is None:
            self._lrc_watcher = QFileSystemWatcher(self)
            self._lrc_watcher.fileChanged.connect(self._on_lrc_changed)
            self._lrc_reload = QTimer(self, singleShot=True, interval=300)  # Notepad writes the file in several steps
            self._lrc_reload.timeout.connect(lambda: self._show_lyrics_for(self._lrc_state))
        self._lrc_state = st
        for old in self._lrc_watcher.files():
            self._lrc_watcher.removePath(old)
        self._lrc_watcher.addPath(path)

    def _on_lrc_changed(self, path):
        if os.path.exists(path) and path not in self._lrc_watcher.files():
            self._lrc_watcher.addPath(path)  # some editors save by replacing the file
        self._lrc_reload.start()

    def reset_lyrics(self, st):
        lyrics.reset_choice(st.artist, st.title)
        self._on_lyrics((st.key, Lyrics("loading")))
        self.worker.reload_lyrics(st)

    def reload_lyrics(self, st):
        self.worker.reload_lyrics(st)

    def session_ids(self) -> list:
        return list(getattr(self.worker, "session_ids", []) or [])

    # ───────────── tray, settings, exit ─────────────
    def _tray_click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_settings()

    def _fill_tray_menu(self):
        m = self.tray_menu
        m.clear()
        m.addAction(tr("Settings…"), self.open_settings)
        widgets = [w for w in self.cfg["widgets"] if w.get("type") in WIDGET_TYPES]
        if self.editing_wid:
            m.addAction(tr("✓  Done: leave edit mode"), self.stop_editing)
        elif len(widgets) == 1:
            m.addAction(tr("✎  Edit widget"), lambda: self.edit_widget(widgets[0]["id"]))
        elif widgets:
            sub = m.addMenu(tr("✎  Edit"))
            for w in widgets:
                sub.addAction(w.get("name") or WIDGET_TYPES[w["type"]].title(), lambda _=False, i=w["id"]: self.edit_widget(i))
        m.addAction(tr("⛶  Full screen"), self.open_fullscreen)
        hidden = not any(w.isVisible() for w in self.windows.values())
        m.addAction(tr("Show widgets") if hidden else tr("Hide widgets"), self.toggle_all)
        m.addSeparator()
        m.addAction(tr("Exit"), self.quit)

    def toggle_all(self):
        wins = list(self.windows.values())
        show = not any(w.isVisible() for w in wins)
        for w in wins:
            w.setVisible(show)

    def open_settings(self, select: str | None = None):
        from .settings import SettingsWindow
        if self.settings is None:
            self.settings = SettingsWindow(self)
        self.settings.open(select)

    def _on_connection(self):
        sock = self.server.nextPendingConnection()
        if sock is None:
            return

        def read():
            if b"settings" in bytes(sock.readAll().data()):
                self.open_settings()
                for w in self.windows.values():
                    w.show()

        sock.readyRead.connect(read)
        sock.disconnected.connect(sock.deleteLater)

    def quit(self):
        self.stop_editing()
        self.save_now()
        if self.tray:
            self.tray.hide()
        self.app.quit()

    # ───────────── first run ─────────────
    def _first_run(self):
        if self.general.get("first_run_done"):
            return
        log("first run: autostart + shortcuts")
        try:
            system.set_autostart(True)
        except Exception as e:
            log("autostart error:", e)
        self.general["first_run_done"] = True
        self.save_now()
        threading.Thread(target=system.create_shortcuts, daemon=True).start()
        if self.tray:
            QTimer.singleShot(1200, lambda: self.tray.showMessage(
                APP_NAME,
                tr("The widget is running and will start with Windows.\n"
                   "Shortcuts are in the Start menu and on the desktop. To open settings, click the note "
                   "in the tray."),
                app_icon(), 8000))
