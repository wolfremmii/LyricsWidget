"""Окно «Текст песни»: выбрать другой вариант с lrclib.net, отредактировать вручную или вернуть
автоматический выбор. Варианты ищутся в фоне; у каждого видны название, альбом, длительность,
число строк, где начинается текст и первые строки — чтобы узнать нужный."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from . import lyrics, system
from .common import APP_NAME
from .draw import app_icon, fmt_time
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
        self.setWindowTitle(f"{APP_NAME} — текст песни")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(QSS + EXTRA_QSS)
        self.resize(720, 560)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)
        v.addWidget(QLabel(state.title or "Без названия", objectName="h1"))
        v.addWidget(QLabel(state.artist, objectName="sub"))
        self.status = QLabel("Ищу варианты на lrclib.net…", objectName="hint")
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
        b_edit = QPushButton("✎  Редактировать вручную…")
        b_edit.setToolTip("Открыть текст в Блокноте: можно исправить слова и время строк")
        b_edit.clicked.connect(self._edit)
        self.b_reset = QPushButton("Вернуть автоматический")
        self.b_reset.clicked.connect(self._reset)
        self.b_reset.setEnabled(lyrics.has_custom(state.artist, state.title) or lyrics.is_pinned(state.artist, state.title))
        row.addWidget(b_edit)
        row.addWidget(self.b_reset)
        row.addStretch(1)
        b_cancel = QPushButton("Отмена")
        b_cancel.clicked.connect(self.reject)
        self.b_choose = QPushButton("Выбрать этот текст", objectName="primary")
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
            self.status.setText(f"Не получилось связаться с lrclib.net (нет интернета?): {found}")
            return
        self.variants = found
        if not found:
            self.status.setText("На lrclib.net нет других вариантов. Можно написать текст самому — "
                                "«Редактировать вручную».")
            return
        custom = lyrics.has_custom(self.st.artist, self.st.title)
        self.status.setText(f"Вариантов: {len(found)}. Выбери тот, где первые строки совпадают с песней "
                            f"(двойной клик — сразу выбрать)."
                            + ("  Сейчас показан твой текст из Блокнота." if custom else ""))
        for v in found:
            kind = {"synced": f"{v['lines']} строк с таймингом", "plain": f"{v['lines']} строк без тайминга",
                    "instrumental": "инструментал"}.get(v["status"], v["status"])
            start = f" · текст с {fmt_time(v['first_t'])}" if v["first_t"] is not None else ""
            dur = f" · {fmt_time(v['duration'])}" if v["duration"] else ""
            album = f" · альбом «{v['album']}»" if v["album"] else ""
            mark = "✓ сейчас  " if (not custom and self._is_current(v)) else ""
            head = f"{mark}«{v['track']}» — {v['artist']}{album}{dur}"
            preview = "  /  ".join(v["preview"]) if v["preview"] else "—"
            it = QListWidgetItem(f"{head}\n{kind}{start}\n«{preview}»")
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
