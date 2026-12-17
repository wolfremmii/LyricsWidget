"""Windows integration: startup (HKCU Run), shortcuts, dark title bar."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys

from .common import APP_NAME, ENTRY, FROZEN, ICON_PATH, ROOT, log
from .i18n import tr

IS_WIN = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw_path() -> str:
    exe = sys.executable
    d, b = os.path.split(exe)
    if b.lower() == "python.exe" and os.path.exists(os.path.join(d, "pythonw.exe")):
        return os.path.join(d, "pythonw.exe")
    return exe


def launch_target() -> tuple:
    """(what to launch, arguments) for startup and shortcuts."""
    if FROZEN:
        return sys.executable, ""
    return pythonw_path(), f'"{ENTRY}"'


def launch_command() -> str:
    exe, args = launch_target()
    return f'"{exe}" {args}'.strip()


# ───────────────────────────── startup ─────────────────────────────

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
    """The startup path becomes outdated if the project folder is moved, so it is updated on every start."""
    v = _autostart_value()
    if v is not None and v != launch_command():
        try:
            set_autostart(True)
            log("autostart path updated")
        except Exception as e:
            log("autostart refresh error:", e)


# ───────────────────────────── shortcuts ─────────────────────────────

def _shell_folder(csidl: int) -> str | None:
    if not IS_WIN:
        return None
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
        return buf.value
    return None


def shortcut_paths() -> list:
    out = []
    for csidl in (0x0002, 0x0010):  # CSIDL_PROGRAMS (Start menu → Programs), CSIDL_DESKTOPDIRECTORY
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


def _shortcut_targets() -> list:
    """Where the existing shortcuts point (through WScript.Shell)."""
    paths = [p for p in shortcut_paths() if os.path.exists(p)]
    if not paths:
        return []
    env = dict(os.environ, LW_LNKS="|".join(paths))
    ps = ("$sh = New-Object -ComObject WScript.Shell; foreach ($p in $env:LW_LNKS.Split('|')) "
          "{ $sh.CreateShortcut($p).TargetPath }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, timeout=30, creationflags=0x08000000)
        return [s.strip() for s in r.stdout.decode("utf-8", "replace").splitlines() if s.strip()]
    except Exception:
        return []


def refresh_icon_and_shortcuts():
    """Shortcuts must point to what is running now (for example, after moving from the Python version
    to LyricsWidget.exe) and have the current icon. Called in the background at startup."""
    new_icon = not os.path.exists(ICON_PATH)
    if new_icon:
        ensure_icon()
        try:
            os.remove(os.path.join(os.path.dirname(ICON_PATH), "icon.ico"))
        except OSError:
            pass
    if not shortcuts_exist():
        return
    exe, _args = launch_target()
    targets = _shortcut_targets()
    if new_icon or any(os.path.normcase(t) != os.path.normcase(exe) for t in targets):
        create_shortcuts()
        log("shortcuts updated:", exe)


_PS_SHORTCUT = (
    "$sh = New-Object -ComObject WScript.Shell; "
    "foreach ($p in $env:LW_LNKS.Split('|')) { "
    "$s = $sh.CreateShortcut($p); $s.TargetPath = $env:LW_TARGET; $s.Arguments = $env:LW_ARGS; "
    "$s.WorkingDirectory = $env:LW_DIR; $s.IconLocation = $env:LW_ICON; "
    "$s.Description = $env:LW_DESC; $s.Save() }"
)


def create_shortcuts() -> bool:
    """Shortcuts in the Start menu and on the desktop. Uses WScript.Shell, no pywin32 needed."""
    if not IS_WIN:
        return False
    paths = shortcut_paths()
    if not paths:
        return False
    exe, args = launch_target()
    env = dict(os.environ)
    env.update(LW_LNKS="|".join(paths), LW_TARGET=exe, LW_ARGS=args,
               LW_DIR=ROOT, LW_ICON=ensure_icon(), LW_DESC=tr("“Now playing” widget with song lyrics"))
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


# ───────────────────────────── windows ─────────────────────────────

class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def laptop_power():
    """Battery of this computer: {"level", "plugged", "charging"} or None if there is no battery."""
    if not IS_WIN:
        return None
    s = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    if s.BatteryFlag & 128 or s.BatteryFlag == 255 or s.BatteryLifePercent > 100:  # no battery / unknown
        return None
    return {"level": int(s.BatteryLifePercent), "plugged": s.ACLineStatus == 1,
            "charging": bool(s.BatteryFlag & 8)}


DESKTOP_CLASSES = ("WorkerW", "Progman")


def foreground_desktop():
    """hwnd of the desktop if it is in the foreground now (after Win+D or a click on an empty
    area of the desktop), otherwise None."""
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
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19: older Windows 10 builds)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), 4) == 0:
                break
    except Exception:
        pass
