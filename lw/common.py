"""Paths, log and config (format v2: general + widgets[])."""
from __future__ import annotations

import json
import os
import sys
import time

APP_NAME = "LyricsWidget"
VERSION = "2.4"
FROZEN = bool(getattr(sys, "frozen", False))  # running as the built LyricsWidget.exe (PyInstaller)
# application folder and what to launch (for startup and shortcuts)
ROOT = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = sys.executable if FROZEN else os.path.join(ROOT, "widget.py")


def _data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    d = os.path.join(base, APP_NAME)
    os.makedirs(os.path.join(d, "cache"), exist_ok=True)
    return d


DATA_DIR = _data_dir()
CACHE_DIR = os.path.join(DATA_DIR, "cache")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
LOG_PATH = os.path.join(DATA_DIR, "log.txt")
LAST_TRACK_PATH = os.path.join(DATA_DIR, "last_track.json")   # for the idle screen
LAST_COVER_PATH = os.path.join(DATA_DIR, "last_cover.img")
# the number in the name keeps Windows from showing the old icon from its cache after a redesign
ICON_PATH = os.path.join(DATA_DIR, "icon-v2.ico")


def log(*parts):
    msg = time.strftime("%H:%M:%S ") + " ".join(str(p) for p in parts)
    try:
        print(msg)
    except Exception:
        pass
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 512_000:
            os.remove(LOG_PATH)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


# ───────────────────────────── config ─────────────────────────────
# {
#   "version": 2,
#   "general": {"preferred_app": "Spotify", "first_run_done": true},
#   "widgets": [{"id": "w1", "type": "now_playing", "name": "...", "enabled": true, ...}]
# }
# Widget defaults are defined by the widget type itself (see lw/widgets).

GENERAL_DEFAULTS = {
    "language": "auto",           # interface language: "auto" (same as Windows), "en" or "ru"
    "preferred_app": "Spotify",   # which player to prefer when several are playing
    "first_run_done": False,      # startup and shortcuts are already set up
    "cache_limit_mb": 20,         # lyrics cache limit, 0 means unlimited
    "hires_covers": True,         # look for a high-quality cover (iTunes / Deezer)
    "weather_enabled": True,      # weather on the idle screen
    "weather_place": "",          # city found in the settings (for example, "London, England, United Kingdom")
    "weather_lat": None,
    "weather_lon": None,
}


def _migrate_v1(data: dict) -> dict:
    """Old flat config of version 1 → v2. The size ("scale") is not carried over: it is now measured
    differently (from the standard physical size). "Always on top" is reset as well: in v2 the widget
    lives on the desktop by default."""
    w = {"id": "w1", "type": "now_playing"}
    for k in ("x", "y", "font_family", "lyrics_offset_ms", "start_in_lyrics"):
        if k in data:
            w[k] = data[k]
    return {"version": 2,
            "general": {"preferred_app": data.get("preferred_app", "Spotify")},
            "widgets": [w]}


def load_config() -> dict:
    data = {}
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        pass
    except Exception as e:
        log("config read error:", e)
        try:  # do not silently overwrite a damaged file
            os.replace(CONFIG_PATH, CONFIG_PATH + ".bad")
        except OSError:
            pass
    if not isinstance(data, dict):
        data = {}
    if data and not isinstance(data.get("widgets"), list):
        data = _migrate_v1(data)
    general = dict(GENERAL_DEFAULTS)
    general.update(data.get("general") or {})
    widgets = [w for w in data.get("widgets") or [] if isinstance(w, dict)]
    return {"version": 2, "general": general, "widgets": widgets}


def save_config(cfg: dict):
    tmp = CONFIG_PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
    except Exception as e:
        log("config write error:", e)
