"""Battery of wireless headphones by part (left, right, case) from their Bluetooth LE messages.

Windows only knows the overall level of connected headphones (battery.py reads it). The level of each
earbud and of the case is broadcast by the headphones themselves; phones use these messages for their
battery popup. The headphones do not have to be connected to the computer, but they must be nearby and
awake (out of the case or with the lid open). Two common formats are supported:

- **Apple** (AirPods and Beats): manufacturer data 0x004C, type 0x07 "proximity pairing",
  left/right/case in 10% steps and charging flags. AirPodsDesktop and MagicPods work the same way.
- **Google Fast Pair** (most Android-friendly headphones: Sony, JBL, Pixel Buds,
  Jabra, Bose, Nothing, OnePlus, Xiaomi and others): service data 0xFE2C, the "battery" field with
  left, right and case, 1 byte each (bit 7: charging, 0x7F: unknown). Not every model sends this
  field; for the others the overall level is still shown through Windows once they are connected.

Other people's headphones broadcast too, so only strong (≥ MIN_RSSI) and recent messages count.
Runs in the WinRT thread (MediaWorker); watcher callbacks arrive from a thread pool.
"""
from __future__ import annotations

import threading
import time

APPLE = 0x004C
FAST_PAIR = 0xFE2C
# Apple/Beats models; single-battery ones (over-ear, neckband) are listed in SINGLE
MODELS = {
    0x2002: "AirPods", 0x200F: "AirPods 2", 0x2013: "AirPods 3", 0x2019: "AirPods 4", 0x201B: "AirPods 4",
    0x200E: "AirPods Pro", 0x2014: "AirPods Pro 2", 0x2024: "AirPods Pro 2", 0x2027: "AirPods Pro 3",
    0x200A: "AirPods Max", 0x201F: "AirPods Max",
    0x2003: "Powerbeats3", 0x2005: "BeatsX", 0x2006: "Beats Solo3", 0x2009: "Beats Studio3",
    0x200B: "Powerbeats Pro", 0x200C: "Beats Solo Pro", 0x200D: "Powerbeats", 0x2010: "Beats Flex",
    0x2011: "Beats Studio Buds", 0x2012: "Beats Fit Pro", 0x2016: "Beats Studio Buds+", 0x2017: "Beats Studio Pro",
    0x2025: "Beats Solo 4", 0x2026: "Beats Solo Buds",
}
SINGLE = {0x200A, 0x201F, 0x2003, 0x2005, 0x2006, 0x2009, 0x200C, 0x200D, 0x2010, 0x2017, 0x2025}
GENERIC_NAME = "Headphones"  # used when the message carries no name (Fast Pair)
MIN_RSSI = -72        # dBm: anything weaker is probably somebody else's headphones behind a wall
FRESH_SEC = 40        # after this many seconds without messages the headphones are considered gone
MAX_DEVICES = 2


def _result(name, left, right, case, lc=False, rc=False, cc=False, single=False, source=""):
    """Common format: single-battery headphones (over-ear) only have "level"."""
    d = {"name": name, "source": source, "single": single,
         "left": left, "right": right, "case": case,
         "left_charging": lc, "right_charging": rc, "case_charging": cc}
    if single:
        known = [(v, c) for v, c in ((left, lc), (right, rc)) if v is not None]
        if not known:
            return None
        d["level"], d["charging"] = max(known)
        d["left"] = d["right"] = d["case"] = None
    elif left is None and right is None and case is None:
        return None
    return d


def parse_apple(b: bytes) -> dict | None:
    """Apple manufacturer data (without the 2-byte company code)."""
    if len(b) < 9 or b[0] != 0x07 or b[1] < 0x09:
        return None
    model = (b[4] << 8) | b[3]
    flip = (b[5] & 0x20) == 0  # which nibble is the left earbud
    hi, lo = b[6] >> 4, b[6] & 0x0F
    left, right = (hi, lo) if flip else (lo, hi)
    chg, case = b[7] >> 4, b[7] & 0x0F

    def pct(n):
        return n * 10 if 0 <= n <= 10 else None  # 15: unknown (earbud in the case or out of reach)

    name = MODELS.get(model) or ("Beats headphones" if model >= 0x2003 else "AirPods")
    d = _result(name, pct(left), pct(right), pct(case),
                bool(chg & (0b10 if flip else 0b01)), bool(chg & (0b01 if flip else 0b10)), bool(chg & 0b100),
                single=model in SINGLE, source="apple")
    if d:
        d["model"] = model
    return d


def parse_fast_pair(b: bytes) -> dict | None:
    """Fast Pair service data (without the 2-byte UUID). 3 bytes mean a model ID in pairing mode
    (no battery there). Otherwise: a version/flags byte and 0bLLLLTTTT fields; type 3/4 is battery (3 bytes)."""
    if len(b) < 2:
        return None
    i = 1
    while i < len(b):
        ln, typ = b[i] >> 4, b[i] & 0x0F
        val = b[i + 1:i + 1 + ln]
        if len(val) < ln:
            return None
        if typ in (3, 4) and ln == 3:
            def pct(x):
                v = x & 0x7F
                return v if v <= 100 else None

            left, right, case = (pct(x) for x in val)
            lc, rc, cc = (bool(x & 0x80) and pct(x) is not None for x in val)
            single = right is None and case is None  # over-ear: one level in the first byte
            return _result(GENERIC_NAME, left, right, case, lc, rc, cc, single=single, source="fastpair")
        i += 1 + ln
    return None


def _read(buf) -> bytes:
    from winrt.windows.storage.streams import DataReader
    out = bytearray(buf.length)
    DataReader.from_buffer(buf).read_bytes(out)
    return bytes(out)


class BudsWatcher:
    def __init__(self):
        self._lock = threading.Lock()
        self._seen = {}   # key → (time, rssi, parsed)
        self._names = {}  # address → name from the scan response (Fast Pair messages carry no name)
        self._watcher = None

    def start(self):
        from winrt.windows.devices.bluetooth.advertisement import (BluetoothLEAdvertisementWatcher,
                                                                   BluetoothLEScanningMode)
        self._watcher = BluetoothLEAdvertisementWatcher()
        self._watcher.scanning_mode = BluetoothLEScanningMode.ACTIVE  # to receive names as well
        self._token = self._watcher.add_received(self._on_received)
        self._watcher.start()

    def stop(self):
        try:
            if self._watcher is not None:
                self._watcher.stop()
        except Exception:
            pass

    def _on_received(self, _w, args):
        try:
            adv, addr = args.advertisement, args.bluetooth_address
            rssi = args.raw_signal_strength_in_dbm
            if adv.local_name:
                self._names[addr] = adv.local_name
            found = []
            for md in adv.manufacturer_data:
                if md.company_id == APPLE and md.data.length >= 9:
                    info = parse_apple(_read(md.data))
                    if info:
                        found.append((("apple", info["model"]), info))
            for sec in adv.data_sections:
                if sec.data_type == 0x16 and sec.data.length > 5:  # service data, 16-bit UUID
                    raw = _read(sec.data)
                    if raw[0] | (raw[1] << 8) == FAST_PAIR:
                        info = parse_fast_pair(raw[2:])
                        if info:
                            found.append((("fastpair", addr), info))
            if not found:
                return
            now = time.monotonic()
            with self._lock:
                for key, info in found:
                    prev = self._seen.get(key)
                    # keep the strongest recent signal per model (the user's own headphones are the closest)
                    if prev is None or rssi >= prev[1] - 3 or now - prev[0] > 10:
                        self._seen[key] = (now, rssi, info)
        except Exception:
            pass

    def current(self) -> list:
        """Headphones seen nearby recently, closest first (at most MAX_DEVICES)."""
        now = time.monotonic()
        with self._lock:
            for k in [k for k, (t, _r, _i) in self._seen.items() if now - t > FRESH_SEC]:
                del self._seen[k]
            fresh = sorted(((rssi, k, info) for k, (t, rssi, info) in self._seen.items() if rssi >= MIN_RSSI),
                           key=lambda x: -x[0])
        out = []
        for _rssi, key, info in fresh[:MAX_DEVICES]:
            info = dict(info)
            if key[0] == "fastpair" and key[1] in self._names:
                info["name"] = self._names[key[1]]
            out.append(info)
        return out
