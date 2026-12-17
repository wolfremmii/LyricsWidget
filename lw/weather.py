"""Weather from Open-Meteo (open-meteo.com): free, no key or registration.

The user chooses the city in the settings (search through the Open-Meteo geocoder). The location is
never detected from the IP address: that would send data to a third party without asking.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, QTimer, Signal

from .common import VERSION, log
from .i18n import language

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = f"LyricsWidget/{VERSION}"
REFRESH_MS = 15 * 60 * 1000
STALE_SEC = 2 * 3600       # old data is shown for two hours at most


def _get(url: str, params: dict):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(name: str) -> list:
    """[{name, place, lat, lon}]: up to 5 options (for example, several cities with the same name)."""
    d = _get(GEO_URL, {"name": name.strip(), "count": 5, "language": language(), "format": "json"})
    out = []
    for r in d.get("results") or []:
        parts = [r.get("name"), r.get("admin1"), r.get("country")]
        place = ", ".join(dict.fromkeys(p for p in parts if p))  # without repeats ("Berlin, Berlin")
        out.append({"name": r.get("name") or name, "place": place,
                    "lat": float(r["latitude"]), "lon": float(r["longitude"])})
    return out


def fetch(lat: float, lon: float) -> dict:
    d = _get(FORECAST_URL, {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
                            "current": "temperature_2m,weather_code,is_day", "timezone": "auto"})
    cur = d["current"]
    return {"temp": float(cur["temperature_2m"]), "code": int(cur["weather_code"]),
            "is_day": bool(cur.get("is_day", 1)), "t": time.time()}


def weather_kind(code: int, is_day: bool) -> str:
    """WMO weather code → which icon to draw."""
    if code == 0:
        return "clear_day" if is_day else "clear_night"
    if code in (1, 2):
        return "partly_day" if is_day else "partly_night"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "thunder"
    return "cloudy"


def fmt_temp(t: float) -> str:
    n = round(t)
    return f"+{n}°" if n > 0 else (f"−{abs(n)}°" if n < 0 else "0°")


class WeatherService(QObject):
    """Updates the weather for the city from general every 15 minutes. Signal updated(dict | None)."""
    updated = Signal(object)

    def __init__(self, general: dict):
        super().__init__()
        self.general = general
        self.data = None
        self._busy = False
        self.timer = QTimer(self, interval=REFRESH_MS)
        self.timer.timeout.connect(self.refresh)

    def start(self):
        self.timer.start()
        self.refresh()

    def current(self):
        if not self.general.get("weather_enabled", True) or self.general.get("weather_lat") is None:
            return None
        if self.data and time.time() - self.data["t"] < STALE_SEC:
            return self.data
        return None

    def refresh(self):
        lat, lon = self.general.get("weather_lat"), self.general.get("weather_lon")
        if not self.general.get("weather_enabled", True) or lat is None or lon is None or self._busy:
            self.updated.emit(self.current())
            return
        self._busy = True

        def job():
            try:
                self.data = fetch(lat, lon)
            except Exception as e:
                log("weather error:", repr(e))
            finally:
                self._busy = False
            self.updated.emit(self.current())

        threading.Thread(target=job, daemon=True).start()

    def set_demo(self, data: dict):
        self.data = dict(data, t=time.time())
        self.general["weather_lat"] = self.general["weather_lon"] = 0.0
        self.general["weather_place"] = "Demo"
