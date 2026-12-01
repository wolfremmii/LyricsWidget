"""Интеграция с Windows: автозапуск (HKCU Run), ярлыки, тёмный заголовок окна."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys

from .common import APP_NAME, ENTRY, ICON_PATH, ROOT, log

IS_WIN = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw_path() -> str:
    exe = sys.executable
    d, b = os.path.split(exe)
    if b.lower() == "python.exe" and os.path.exists(os.path.join(d, "pythonw.exe")):
        return os.path.join(d, "pythonw.exe")
    return exe


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{pythonw_path()}" "{ENTRY}"'


# ───────────────────────────── автозапуск ─────────────────────────────

def _autostart_value():
    if not IS_WIN:
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, APP_NAME)[0]
    except OSError:
        return None


def autostart_enabled() -> bool:
    return _autostart_value() is not None


def set_autostart(on: bool):
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def refresh_autostart():
    """Если папку проекта перенесли, путь в автозапуске устареет — обновляем при каждом старте."""
    v = _autostart_value()
    if v is not None and v != launch_command():
        try:
            set_autostart(True)
            log("autostart path updated")
        except Exception as e:
            log("autostart refresh error:", e)


# ───────────────────────────── ярлыки ─────────────────────────────

def _shell_folder(csidl: int) -> str | None:
    if not IS_WIN:
        return None
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
        return buf.value
    return None


def shortcut_paths() -> list:
    out = []
    for csidl in (0x0002, 0x0010):  # CSIDL_PROGRAMS («Пуск» → Программы), CSIDL_DESKTOPDIRECTORY
        d = _shell_folder(csidl)
        if d:
            out.append(os.path.join(d, APP_NAME + ".lnk"))
    return out


def shortcuts_exist() -> bool:
    return any(os.path.exists(p) for p in shortcut_paths())


def ensure_icon() -> str:
    if not os.path.exists(ICON_PATH):
        from .draw import write_ico
        write_ico(ICON_PATH)
    return ICON_PATH


def refresh_icon_and_shortcuts():
    """Новая версия иконки: записать .ico и пересоздать уже существующие ярлыки."""
    if os.path.exists(ICON_PATH):
        return
    ensure_icon()
    old = os.path.join(os.path.dirname(ICON_PATH), "icon.ico")
    try:
        os.remove(old)
    except OSError:
        pass
    if shortcuts_exist():
        create_shortcuts()
        log("shortcuts updated with new icon")


_PS_SHORTCUT = (
    "$sh = New-Object -ComObject WScript.Shell; "
    "foreach ($p in $env:LW_LNKS.Split('|')) { "
    "$s = $sh.CreateShortcut($p); $s.TargetPath = $env:LW_TARGET; $s.Arguments = $env:LW_ARGS; "
    "$s.WorkingDirectory = $env:LW_DIR; $s.IconLocation = $env:LW_ICON; "
    "$s.Description = $env:LW_DESC; $s.Save() }"
)


def create_shortcuts() -> bool:
    """Ярлыки в «Пуске» и на рабочем столе. Через WScript.Shell — без pywin32."""
    if not IS_WIN:
        return False
    paths = shortcut_paths()
    if not paths:
        return False
    env = dict(os.environ)
    env.update(LW_LNKS="|".join(paths), LW_TARGET=pythonw_path(), LW_ARGS=f'"{ENTRY}"',
               LW_DIR=ROOT, LW_ICON=ensure_icon(), LW_DESC="Виджет «сейчас играет» с текстом песен")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SHORTCUT],
                           env=env, capture_output=True, timeout=30,
                           creationflags=0x08000000)  # CREATE_NO_WINDOW
        if r.returncode != 0:
            log("shortcut error:", r.stderr.decode("cp866", "replace")[-500:])
            return False
        return True
    except Exception as e:
        log("shortcut error:", repr(e))
        return False


def remove_shortcuts():
    for p in shortcut_paths():
        try:
            os.remove(p)
        except OSError:
            pass


# ───────────────────────────── окна ─────────────────────────────

DESKTOP_CLASSES = ("WorkerW", "Progman")


def foreground_desktop():
    """hwnd рабочего стола, если сейчас на переднем плане он (после Win+D или клика по пустому
    месту рабочего стола), иначе None."""
    if not IS_WIN:
        return None
    u32 = ctypes.windll.user32
    u32.GetForegroundWindow.restype = ctypes.c_void_p
    h = u32.GetForegroundWindow()
    if not h:
        return None
    buf = ctypes.create_unicode_buffer(64)
    u32.GetClassNameW(ctypes.c_void_p(h), buf, 64)
    return h if buf.value in DESKTOP_CLASSES else None

def dark_title_bar(widget):
    if not IS_WIN:
        return
    try:
        hwnd = int(widget.winId())
        on = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 — старые сборки Win10)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), 4) == 0:
                break
    except Exception:
        pass
