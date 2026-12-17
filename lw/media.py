"""Track source: Windows SMTC (MediaWorker) and a demo player for previews (DemoWorker).

One worker for the whole application; Manager passes its signals to all widgets.
"""
from __future__ import annotations

import asyncio
import ctypes
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QTimer, Signal

from .common import log
from .lyrics import Lyrics, drop_cache, load_lyrics


@dataclass
class TrackState:
    key: tuple = ()
    has_session: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    position: float = 0.0
    duration: float = 0.0
    playing: bool = False
    repeat: int | None = None        # 0: off, 1: track, 2: playlist
    repeat_enabled: bool = False
    seek_enabled: bool = False
    stamp: float = 0.0               # time.monotonic() of the moment when position was correct


def _secs(v) -> float:
    if v is None:
        return 0.0
    if hasattr(v, "total_seconds"):
        return v.total_seconds()
    if hasattr(v, "duration"):
        return int(v.duration) / 1e7
    return float(v) / 1e7


class MediaWorker(QObject):
    state_changed = Signal(object)
    cover_changed = Signal(object)    # (key, bytes | None)
    lyrics_changed = Signal(object)   # (key, Lyrics)
    battery_changed = Signal(object)  # [{"name", "level", "kind"}]: connected devices with a battery level
    buds_changed = Signal(object)     # [{"name", "left", "right", "case" | "level", …}]: headphones nearby (buds.py)
    failed = Signal(str)

    def __init__(self, general: dict):
        super().__init__()
        self.general = general            # general section of the config (preferred_app changes on the fly)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.manager = None
        self.session = None
        self.session_ids: list = []       # players found now, for the settings window
        self._session_id = None
        self._track_key = None
        self._last_duration = 0.0
        self._stopping = False
        self._buds_wanted = False   # listen for headphones (only the battery widget needs it)
        self._buds_task = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self._stopping = True

    def set_buds_watch(self, on: bool):
        """Turn listening for headphone messages on or off (from the main thread)."""
        self._buds_wanted = on
        if on and self.loop is not None:
            self.loop.call_soon_threadsafe(self._ensure_buds)

    def _ensure_buds(self):
        if self._buds_wanted and (self._buds_task is None or self._buds_task.done()):
            self._buds_task = asyncio.ensure_future(self._buds_loop())

    async def _buds_loop(self):
        try:
            from .buds import BudsWatcher
            w = BudsWatcher()
            w.start()
        except Exception as e:  # no Bluetooth LE or package: simply no per-part headphone battery
            log("buds disabled:", repr(e))
            return
        last = None
        try:
            while not self._stopping and self._buds_wanted:
                cur = w.current()
                if cur != last:
                    last = cur
                    self.buds_changed.emit(cur)
                await asyncio.sleep(3)
        finally:
            w.stop()
            if last:
                self.buds_changed.emit([])

    def command(self, name: str, *args):
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._command(name, *args), self.loop)

    def reload_lyrics(self, st: TrackState):
        if not st.title:
            return
        from .lyrics import has_custom, is_pinned
        if not (has_custom(st.artist, st.title) or is_pinned(st.artist, st.title)):
            drop_cache(st.artist, st.title)  # "Reload" does not drop manually chosen lyrics
        self.lyrics_changed.emit((st.key, Lyrics("loading")))

        def job():
            lyr = load_lyrics(st.artist, st.title, st.album, st.duration)
            if self._track_key == st.key:
                self.lyrics_changed.emit((st.key, lyr))

        threading.Thread(target=job, daemon=True).start()

    # - thread -
    def _run(self):
        try:
            ctypes.windll.ole32.CoInitializeEx(None, 0)  # MTA for WinRT
        except Exception:
            pass
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._main())
        except Exception as e:
            log("worker crashed:", repr(e))
            self.failed.emit(str(e))

    async def _main(self):
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionManager as Manager
        self.manager = await Manager.request_async()
        battery_task = asyncio.ensure_future(self._battery_loop())
        self._ensure_buds()
        try:
            await self._poll_loop()
        finally:  # on exit, stop the battery polling (it sleeps for 15 s) and the headphone watcher cleanly
            for task in (battery_task, self._buds_task):
                if task is None:
                    continue
                task.cancel()
                try:
                    await task
                except BaseException:
                    pass

    async def _poll_loop(self):
        errors = 0
        while not self._stopping:
            try:
                await self._poll()
                errors = 0
            except Exception as e:
                if self._stopping:
                    break
                errors += 1
                if errors <= 3 or errors % 100 == 0:
                    log("poll error:", repr(e))
                self.session = None
            await asyncio.sleep(0.25)

    async def _battery_loop(self):
        """Battery of Bluetooth headphones every 15 s (the poll itself takes ~0.1 s)."""
        try:
            from .battery import read_connected
        except Exception as e:  # no winrt-Windows.Devices.* packages: simply no battery level
            log("battery disabled:", repr(e))
            return
        last = None
        while not self._stopping:
            try:
                cur = await read_connected()
            except Exception as e:
                log("battery error:", repr(e))
                cur = []
            if cur != last:
                last = cur
                self.battery_changed.emit(cur)
            await asyncio.sleep(15)

    def _pick_session(self):
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
        try:
            sessions = list(self.manager.get_sessions())
        except Exception:
            sessions = []
        try:
            current = self.manager.get_current_session()
        except Exception:
            current = None

        def sid(s):
            try:
                return s.source_app_user_model_id or ""
            except Exception:
                return ""

        def playing(s):
            try:
                return s.get_playback_info().playback_status == Status.PLAYING
            except Exception:
                return False

        self.session_ids = [sid(s) for s in sessions]
        pref = (self.general.get("preferred_app") or "").lower()
        play = [s for s in sessions if playing(s)]
        if play:
            for s in play:
                if pref and pref in sid(s).lower():
                    return s
            for s in play:  # stay with the previous player while it is playing
                if sid(s) == self._session_id:
                    return s
            if current is not None and playing(current):
                return current
            return play[0]
        for s in sessions:
            if sid(s) == self._session_id:
                return s
        for s in sessions:
            if pref and pref in sid(s).lower():
                return s
        return current or (sessions[0] if sessions else None)

    async def _poll(self):
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
        s = self._pick_session()
        self.session = s
        if s is None:
            self._session_id = None
            if self._track_key is not None:
                self._track_key = None
                self.cover_changed.emit(((), None))
                self.lyrics_changed.emit(((), Lyrics("none")))
            self.state_changed.emit(TrackState(stamp=time.monotonic()))
            return
        self._session_id = s.source_app_user_model_id or ""

        props = await s.try_get_media_properties_async()
        title = (props.title or "").strip()
        artist = (props.artist or "").strip() or (props.album_artist or "").strip()
        album = (props.album_title or "").strip()

        info = s.get_playback_info()
        tl = s.get_timeline_properties()
        is_playing = info.playback_status == Status.PLAYING
        start = _secs(tl.start_time)
        duration = max(0.0, _secs(tl.end_time) - start)
        pos = _secs(tl.position) - start
        if is_playing:
            try:
                lu = tl.last_updated_time
                if lu is not None and lu.year > 1971:
                    if lu.tzinfo is None:
                        lu = lu.replace(tzinfo=timezone.utc)
                    delta = (datetime.now(timezone.utc) - lu).total_seconds()
                    if 0 <= delta < 6 * 3600:
                        pos += delta
            except Exception:
                pass
        if duration > 0:
            pos = min(max(pos, 0.0), duration)
        prev_duration, self._last_duration = self._last_duration, duration

        repeat, repeat_enabled, seek_enabled = None, False, False
        try:
            rm = info.auto_repeat_mode
            repeat = int(rm) if rm is not None else None
        except Exception:
            pass
        try:
            repeat_enabled = bool(info.controls.is_repeat_enabled)
            seek_enabled = bool(info.controls.is_playback_position_enabled)
        except Exception:
            pass

        key = (self._session_id, title, artist)
        if key != self._track_key:
            self._track_key = key
            # Spotify reports the new title slightly before the new duration: remember the duration
            # of the previous track in order to search for lyrics with the correct one (see _lyrics_job)
            self._stale_duration = prev_duration
            self.lyrics_changed.emit((key, Lyrics("loading" if title else "none")))
            asyncio.ensure_future(self._cover_job(key, s))
            if title:
                asyncio.ensure_future(self._lyrics_job(key, artist, title, album))

        self.state_changed.emit(TrackState(
            key=key, has_session=True, title=title, artist=artist, album=album,
            position=pos, duration=duration, playing=is_playing, repeat=repeat,
            repeat_enabled=repeat_enabled, seek_enabled=seek_enabled, stamp=time.monotonic()))

    async def _read_thumb(self, ref):
        if ref is None:
            return None
        from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions
        stream = await ref.open_read_async()
        try:
            size = int(stream.size)
            if size <= 0:
                return None
            buf = Buffer(size)
            res = await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
            n = int(res.length)
            try:
                return bytes(memoryview(res))[:n]
            except TypeError:
                reader = DataReader.from_buffer(res)
                arr = bytearray(n)
                reader.read_bytes(arr)
                return bytes(arr)
        finally:
            try:
                stream.close()
            except Exception:
                pass

    async def _cover_job(self, key, s):
        # Spotify often updates the cover after the title: read it again a couple of times
        last = None
        for delay in (0.0, 0.8, 2.0):
            await asyncio.sleep(delay)
            if self._track_key != key:
                return
            try:
                props = await s.try_get_media_properties_async()
                data = await self._read_thumb(props.thumbnail)
            except Exception as e:
                log("cover error:", repr(e))
                data = None
            if data and data != last:
                last = data
                self.cover_changed.emit((key, data))
        if last is None and self._track_key == key:
            self.cover_changed.emit((key, None))
        # the same cover in high quality (iTunes / Deezer) for full screen and a large widget
        if self.general.get("hires_covers", True) and self._track_key == key and key[1]:
            from .covers import find_hires
            try:
                hi = await self.loop.run_in_executor(None, find_hires, key[2], key[1], last)
            except Exception as e:
                log("hires cover error:", repr(e))
                hi = None
            if hi and self._track_key == key:
                self.cover_changed.emit((key, hi))

    async def _lyrics_job(self, key, artist, title, album):
        await asyncio.sleep(0.7)  # let the track duration settle
        # wait (up to 3 s) until the duration changes from that of the previous track
        stale = getattr(self, "_stale_duration", 0.0)
        waited = 0.0
        while stale > 0 and abs(self._last_duration - stale) < 0.5 and waited < 3.0:
            await asyncio.sleep(0.2)
            waited += 0.2
            if self._track_key != key:
                return
        if self._track_key != key:
            return
        lyr = await self.loop.run_in_executor(None, load_lyrics, artist, title, album, self._last_duration)
        if self._track_key == key:
            self.lyrics_changed.emit((key, lyr))

    async def _command(self, name, *args):
        s = self.session
        if s is None:
            return
        try:
            if name == "toggle":
                await s.try_toggle_play_pause_async()
            elif name == "next":
                await s.try_skip_next_async()
            elif name == "prev":
                await s.try_skip_previous_async()
            elif name == "repeat":
                from winrt.windows.media import MediaPlaybackAutoRepeatMode as R
                cur = s.get_playback_info().auto_repeat_mode
                cur = int(cur) if cur is not None else 0
                nxt = {0: R.LIST, 2: R.TRACK, 1: R.NONE}.get(cur, R.LIST)
                await s.try_change_auto_repeat_mode_async(nxt)
            elif name == "seek":
                start = _secs(s.get_timeline_properties().start_time)
                await s.try_change_playback_position_async(int((args[0] + start) * 1e7))
        except Exception as e:
            log(f"command {name} error:", repr(e))
        await asyncio.sleep(0.15)
        try:
            await self._poll()
        except Exception:
            pass


class DemoWorker(QObject):
    """A fake player for previews (--demo), works without Windows. The lyrics are made up."""
    state_changed = Signal(object)
    cover_changed = Signal(object)
    lyrics_changed = Signal(object)
    battery_changed = Signal(object)
    buds_changed = Signal(object)
    failed = Signal(str)

    def set_buds_watch(self, on: bool):
        pass

    def __init__(self, cover_path=None, start_pos=78.0):
        super().__init__()
        self.cover_path = cover_path
        self.t0 = time.monotonic() - start_pos
        self.playing = True
        self.repeat = 2
        self.key = ("demo", "City Lights", "Demo Artist")
        self.session_ids = ["Demo.exe"]
        self.idle = False  # --idle: pretend that nothing is playing

    def start(self):
        data = None
        if self.cover_path and os.path.exists(self.cover_path):
            with open(self.cover_path, "rb") as f:
                data = f.read()
        self.cover_changed.emit((self.key, data))
        words = ["A demo line of lyrics", "The current line goes here", "And this is the next line",
                 "One more line below", "The last visible line", "The lyrics continue"]
        lines = [(i * 4.0, words[i % len(words)]) for i in range(60)]
        lines[3] = (12.0, "")
        self.lyrics_changed.emit((self.key, Lyrics("synced", lines)))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._emit)
        self.timer.start(500)
        self._emit()

    def reload_lyrics(self, st):
        pass

    def stop(self):
        pass

    def _emit(self):
        if self.idle:
            self.state_changed.emit(TrackState(stamp=time.monotonic()))
            return
        pos = (time.monotonic() - self.t0) % 240
        self.state_changed.emit(TrackState(
            key=self.key, has_session=True, title="City Lights", artist="Demo Artist", album="",
            position=pos, duration=240.0, playing=self.playing, repeat=self.repeat,
            repeat_enabled=True, seek_enabled=True, stamp=time.monotonic()))

    def command(self, name, *args):
        if name == "toggle":
            self.playing = not self.playing
        elif name == "repeat":
            self.repeat = {0: 2, 2: 1, 1: 0}[self.repeat]
        elif name == "seek":
            self.t0 = time.monotonic() - args[0]
        self._emit()
