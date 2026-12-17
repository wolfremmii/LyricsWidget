# Builds LyricsWidget.exe (PyInstaller, one-folder: faster start and fewer antivirus false positives).
# Run build.ps1 in the project root.
import os
import re

from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
_src = open(os.path.join(ROOT, "lw", "common.py"), encoding="utf-8").read()
VERSION = re.search(r'VERSION = "([\d.]+)"', _src).group(1)
_nums = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])

# pywinrt is a namespace package with .pyd extensions: collect all of it
datas, binaries, hidden = [], [], []
for pkg in ("winrt",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h

a = Analysis(
    [os.path.join(ROOT, "widget.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "unittest", "pydoc", "doctest", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtOpenGL", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml"],
    noarchive=False,
)
pyz = PYZ(a.pure)

version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_nums, prodvers=_nums),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "LyricsWidget: now playing with synced lyrics"),
            StringStruct("ProductName", "LyricsWidget"),
            StringStruct("FileVersion", VERSION),
            StringStruct("ProductVersion", VERSION),
            StringStruct("InternalName", "LyricsWidget"),
            StringStruct("OriginalFilename", "LyricsWidget.exe"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LyricsWidget",
    console=False,
    icon=os.path.join(ROOT, "assets", "icon.ico"),
    version=version,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="LyricsWidget", upx=False)
