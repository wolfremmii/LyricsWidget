"""Lyrics window: choose another version from lrclib.net, edit manually or return to the automatic
choice. Versions are searched in the background; each one shows the title, album, duration, number of
lines, where the lyrics start and the first lines, which helps to recognize the right one."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from . import lyrics, system
from .common import APP_NAME
from .draw import app_icon, fmt_time
from .i18n import tr
from .settings import QSS

EXTRA_QSS = """
QListWidget#variants { background: #232326; border: 1px solid #2c2c30; border-radius: 12px; padding: 6px;
    outline: 0; }
QListWidget#variants::item { padding: 8px 10px; border-radius: 8px; margin: 2px 0; color: #e6e6e6; }
QListWidget#variants::item:hover { background: #2a2a2e; }
QListWidget#variants::item:selected { background: #2c3240; color: #ffffff; }
"""


class _Bridge(QObject):
    found = Signal(object)


class LyricsDialog(QDialog):
    def __init__(self, manager, state, current: lyrics.Lyrics):
        super().__init__(None, Qt.Window)
        self.m, self.st, self.current = manager, state, current
        self.variants = []
        self.setWindowTitle(tr("{app}: lyrics").format(app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(QSS + EXTRA_QSS)
        self.resize(720, 560)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)
        v.addWidget(QLabel(state.title or tr("Untitled"), objectName="h1"))
        v.addWidget(QLabel(state.artist, objectName="sub"))
        self.status = QLabel(tr("Searching lrclib.net…"), objectName="hint")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.list = QListWidget(objectName="variants")
        self.list.setIconSize(QSize(1, 1))
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(lambda _it: self._choose())
        self.list.currentRowChanged.connect(lambda _r: self.b_choose.setEnabled(self.list.currentRow() >= 0))
        v.addWidget(self.list, 1)

        row = QHBoxLayout()
        b_edit = QPushButton(tr("✎  Edit manually…"))
        b_edit.setToolTip(tr("Open the lyrics in Notepad to correct the words and line timing"))
        b_edit.clicked.connect(self._edit)
        self.b_reset = QPushButton(tr("Restore automatic choice"))
        self.b_reset.clicked.connect(self._reset)
        self.b_reset.setEnabled(lyrics.has_custom(state.artist, state.title) or lyrics.is_pinned(state.artist, state.title))
        row.addWidget(b_edit)
        row.addWidget(self.b_reset)
        row.addStretch(1)
        b_cancel = QPushButton(tr("Cancel"))
        b_cancel.clicked.connect(self.reject)
        self.b_choose = QPushButton(tr("Use these lyrics"), objectName="primary")
        self.b_choose.setEnabled(False)
        self.b_choose.clicked.connect(self._choose)
        row.addWidget(b_cancel)
        row.addWidget(self.b_choose)
        v.addLayout(row)

        self._bridge = _Bridge()
        self._bridge.found.connect(self._fill)
        threading.Thread(target=self._search, daemon=True).start()

    def showEvent(self, e):
        super().showEvent(e)
        system.dark_title_bar(self)

    def _search(self):
        try:
            found = lyrics.search_variants(self.st.artist, self.st.title, self.st.duration)
        except Exception as e:
            found = e
        self._bridge.found.emit(found)

    def _is_current(self, v) -> bool:
        cur = self.current
        if cur.status != "synced" or v["status"] != "synced":
            return False
        mine = lyrics._to_lyrics({"syncedLyrics": v["synced"]})
        return [t for t, _ in mine.lines[:8]] == [t for t, _ in cur.lines[:8]] and len(mine.lines) == len(cur.lines)

    def _fill(self, found):
        if isinstance(found, Exception):
            self.status.setText(tr("Could not reach lrclib.net (no internet connection?): {error}").format(error=found))
            return
        self.variants = found
        if not found:
            self.status.setText(tr("lrclib.net has no other versions. You can write the lyrics yourself with "
                                   "“Edit manually”."))
            return
        custom = lyrics.has_custom(self.st.artist, self.st.title)
        self.status.setText(tr("Versions found: {count}. Choose the one whose first lines match the song "
                               "(double-click to select it at once).").format(count=len(found))
                            + (tr("  Your own lyrics from Notepad are shown now.") if custom else ""))
        for v in found:
            kind = {"synced": tr("timed lines: {count}"), "plain": tr("lines without timing: {count}"),
                    "instrumental": tr("instrumental")}.get(v["status"], v["status"]).format(count=v["lines"])
            start = ""
            if v["first_t"] is not None:
                start = tr(" · lyrics start at {time}").format(time=fmt_time(v["first_t"]))
            dur = f" · {fmt_time(v['duration'])}" if v["duration"] else ""
            album = tr(" · album “{album}”").format(album=v["album"]) if v["album"] else ""
            mark = tr("✓ current  ") if (not custom and self._is_current(v)) else ""
            head = tr("{mark}“{track}” — {artist}{album}{duration}").format(
                mark=mark, track=v["track"], artist=v["artist"], album=album, duration=dur)
            preview = "  /  ".join(v["preview"]) if v["preview"] else "—"
            it = QListWidgetItem(f"{head}\n{kind}{start}\n" + tr("“{preview}”").format(preview=preview))
            it.setData(Qt.UserRole, v)
            self.list.addItem(it)

    def _choose(self):
        it = self.list.currentItem()
        if it is None:
            return
        self.m.choose_lyrics_variant(self.st, it.data(Qt.UserRole))
        self.accept()

    def _edit(self):
        self.m.edit_lyrics(self.st, self.current)
        self.accept()

    def _reset(self):
        self.m.reset_lyrics(self.st)
        self.accept()
