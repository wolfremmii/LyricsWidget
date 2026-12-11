"""Заряд AirPods (левый, правый, кейс) из их Bluetooth LE-сообщений.

Windows не показывает заряд AirPods по отдельности. Сами AirPods, когда вынуты из кейса или
крышка открыта, постоянно рассылают короткое сообщение Apple «proximity pairing»
(данные производителя 0x004C, тип 0x07) с зарядом левого, правого и кейса шагом 10 % и
признаками зарядки — по нему их видит iPhone. Так же работают AirPodsDesktop и MagicPods.

Сообщения рассылают и чужие AirPods поблизости, поэтому берём самые «громкие» (сильный сигнал)
и свежие. Подключать AirPods к компьютеру для этого не обязательно.
Работает в потоке с WinRT (MediaWorker); колбэки watcher'а приходят из пула потоков.
"""
from __future__ import annotations

import threading
import time

APPLE = 0x004C
MODELS = {
    0x2002: "AirPods", 0x200F: "AirPods 2", 0x2013: "AirPods 3", 0x2019: "AirPods 4", 0x201B: "AirPods 4",
    0x200E: "AirPods Pro", 0x2014: "AirPods Pro 2", 0x2024: "AirPods Pro 2", 0x2027: "AirPods Pro 3",
    0x200A: "AirPods Max", 0x201F: "AirPods Max",
}
MIN_RSSI = -72        # дБм: слабее — скорее чужие наушники за стеной
FRESH_SEC = 40        # сообщения старше — считаем, что наушники ушли/закрыты в кейсе


def parse(b: bytes) -> dict | None:
    """Разбор данных производителя Apple (без 2 байт кода компании)."""
    if len(b) < 9 or b[0] != 0x07 or b[1] < 0x09:
        return None
    model = (b[4] << 8) | b[3]
    flip = (b[5] & 0x20) == 0  # какой полубайт — левый наушник
    hi, lo = b[6] >> 4, b[6] & 0x0F
    left, right = (hi, lo) if flip else (lo, hi)
    chg, case = b[7] >> 4, b[7] & 0x0F

    def pct(n):
        return n * 10 if 0 <= n <= 10 else None  # 15 — неизвестно (наушник в кейсе / не на связи)

    return {
        "model": model, "name": MODELS.get(model, "Наушники Apple"),
        "left": pct(left), "right": pct(right), "case": pct(case),
        "left_charging": bool(chg & (0b10 if flip else 0b01)),
        "right_charging": bool(chg & (0b01 if flip else 0b10)),
        "case_charging": bool(chg & 0b100),
    }


class AirPodsWatcher:
    def __init__(self):
        self._lock = threading.Lock()
        self._seen = {}  # model → (время, rssi, разобранное)
        self._watcher = None

    def start(self):
        from winrt.windows.devices.bluetooth.advertisement import BluetoothLEAdvertisementWatcher
        self._watcher = BluetoothLEAdvertisementWatcher()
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
            from winrt.windows.storage.streams import DataReader
            for md in args.advertisement.manufacturer_data:
                if md.company_id != APPLE:
                    continue
                n = md.data.length
                if n < 9:
                    continue
                buf = bytearray(n)
                DataReader.from_buffer(md.data).read_bytes(buf)
                info = parse(bytes(buf))
                if info is None:
                    continue
                rssi = args.raw_signal_strength_in_d_bm
                with self._lock:
                    prev = self._seen.get(info["model"])
                    # от одной модели держим самое сильное из свежих (свои наушники ближе всех)
                    if prev is None or rssi >= prev[1] - 3 or time.monotonic() - prev[0] > 10:
                        self._seen[info["model"]] = (time.monotonic(), rssi, info)
        except Exception:
            pass

    def current(self) -> dict | None:
        now = time.monotonic()
        with self._lock:
            fresh = [(rssi, info) for t, rssi, info in self._seen.values()
                     if now - t <= FRESH_SEC and rssi >= MIN_RSSI]
        if not fresh:
            return None
        return max(fresh, key=lambda x: x[0])[1]
