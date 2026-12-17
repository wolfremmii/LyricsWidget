"""Battery level of Bluetooth headphones.

Windows keeps the headset battery level in device property {104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2
(the one shown in Settings → Bluetooth). The value remains after the device disconnects, so the
connection is checked separately through WinRT BluetoothDevice.connection_status.

read_connected() is a coroutine; call it from the WinRT thread (MediaWorker).
"""
from __future__ import annotations

import ctypes
import re
import sys
import uuid

from .i18n import tr
from .locales.ru import WORD_HEADPHONES

IS_WIN = sys.platform == "win32"


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]


class _DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_ulong)]


def _key(guid: str, pid: int) -> _DEVPROPKEY:
    u = uuid.UUID(guid)
    k = _DEVPROPKEY()
    k.fmtid.Data1, k.fmtid.Data2, k.fmtid.Data3 = u.fields[0], u.fields[1], u.fields[2]
    k.fmtid.Data4[:] = u.bytes[8:]
    k.pid = pid
    return k


_BATTERY = _key("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
# address in the device ID: "…&0&E461F4A2089E_C00000000" (classic Bluetooth) or "BTHLE\DEV_E461F4A2089E\…"
_MAC = re.compile(r"[&_]([0-9A-F]{12})(?:_|\\|$)", re.I)


def _battery_nodes() -> dict:
    """{Bluetooth address (int): battery %} for every device whose level Windows knows."""
    if not IS_WIN:
        return {}
    cfg = ctypes.WinDLL("cfgmgr32")
    size = ctypes.c_ulong()
    if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), None, 0x100) != 0:  # present devices only
        return {}
    buf = ctypes.create_unicode_buffer(size.value)
    if cfg.CM_Get_Device_ID_ListW(None, buf, size.value, 0x100) != 0:
        return {}
    out = {}
    for iid in buf[:size.value].split("\0"):
        if not iid or not iid.upper().startswith(("BTHENUM", "BTHLE")):
            continue
        dev = ctypes.c_ulong()
        if cfg.CM_Locate_DevNodeW(ctypes.byref(dev), iid, 0) != 0:
            continue
        ptype, val, sz = ctypes.c_ulong(), ctypes.c_ubyte(), ctypes.c_ulong(1)
        if cfg.CM_Get_DevNode_PropertyW(dev, ctypes.byref(_BATTERY), ctypes.byref(ptype), ctypes.byref(val),
                                        ctypes.byref(sz), 0) != 0 or ptype.value != 0x03:  # DEVPROP_TYPE_BYTE
            continue
        m = _MAC.search(iid)
        if m and 0 <= val.value <= 100:
            out[int(m.group(1), 16)] = val.value
    return out


def _kind_classic(dev) -> str:
    """Kind by Bluetooth Class of Device: headphones, mouse, keyboard, phone…"""
    try:
        raw = int(dev.class_of_device.raw_value)
    except Exception:
        return "other"
    major, minor = (raw >> 8) & 0x1F, (raw >> 2) & 0x3F
    if major == 4:
        return "headphones"
    if major == 5:
        return {0x10: "keyboard", 0x20: "mouse", 0x30: "keyboard"}.get(minor & 0x30, "other")
    if major == 2:
        return "phone"
    if major == 1:
        return "computer"
    return "other"


def _kind_le(dev) -> str:
    """Kind by the BLE device appearance (GAP Appearance)."""
    name = (dev.name or "").casefold()
    if any(w in name for w in ("pods", "buds", "headphone", "headset", WORD_HEADPHONES)):
        return "headphones"
    try:
        cat, sub = int(dev.appearance.category), int(dev.appearance.subcategory)
    except Exception:
        return "other"
    if cat == 1:
        return "phone"
    if cat == 2:
        return "computer"
    if cat == 0x0F:
        return {1: "keyboard", 2: "mouse"}.get(sub, "other")
    if cat in (0x25, 0x0941 >> 6):  # "wearable audio"
        return "headphones"
    return "other"


async def read_connected() -> list:
    """[{"name", "level", "kind"}]: only devices connected right now with a known battery level.
    kind: headphones | mouse | keyboard | phone | computer | other."""
    nodes = _battery_nodes()
    if not nodes:
        return []
    from winrt.windows.devices.bluetooth import BluetoothConnectionStatus, BluetoothDevice, BluetoothLEDevice
    out = []
    for addr, level in nodes.items():
        dev = kind = None
        try:  # classic Bluetooth
            dev = await BluetoothDevice.from_bluetooth_address_async(addr)
            if dev is not None:
                kind = _kind_classic(dev)
        except Exception:
            dev = None
        if dev is None:  # Bluetooth LE (mice, watches, phones)
            try:
                dev = await BluetoothLEDevice.from_bluetooth_address_async(addr)
                if dev is not None:
                    kind = _kind_le(dev)
            except Exception:
                dev = None
        if dev is not None and dev.connection_status == BluetoothConnectionStatus.CONNECTED:
            out.append({"name": dev.name or tr("Device"), "level": int(level), "kind": kind or "other"})
    return out
