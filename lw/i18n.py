"""Interface language.

English strings in the source code are the keys; translations live in lw/locales, one module per
language. Never call tr() at import time: the language can be changed while the app is running.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QLocale

from .locales import ru

ENV_VAR = "LYRICSWIDGET_LANG"  # overrides the setting (the --lang flag and the tests use it)
LOCALES = {"ru": ru}
LANGUAGES = [("en", "English")] + [(code, mod.NAME) for code, mod in LOCALES.items()]

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")
DATE_FORMAT = "{weekday}, {month} {day}"

# keys of a settings field description that are shown to the user (see lw/fields.py)
_FIELD_TEXTS = ("section", "tab", "label", "panel_label", "text", "hint")

_current = "en"


def system_language() -> str:
    """The Windows display language if it is supported, otherwise English."""
    for name in QLocale.system().uiLanguages():
        code = name.replace("_", "-").split("-")[0].lower()
        if code == "en" or code in LOCALES:
            return code
    return "en"


def set_language(code: str | None) -> str:
    """Switch the interface language: "en", "ru" or "auto". Returns the language actually used."""
    global _current
    code = os.environ.get(ENV_VAR) or code
    _current = code if code == "en" or code in LOCALES else system_language()
    return _current


def language() -> str:
    return _current


def tr(text: str) -> str:
    """The text in the current language (the English original if there is no translation)."""
    mod = LOCALES.get(_current)
    return mod.STRINGS.get(text, text) if mod else text


def tr_field(field: dict) -> dict:
    """A copy of a settings field description with its visible texts translated."""
    out = dict(field)
    for key in _FIELD_TEXTS:
        if isinstance(out.get(key), dict):  # a hint for every option
            out[key] = {value: tr(text) for value, text in out[key].items()}
        elif out.get(key):
            out[key] = tr(out[key])
    if "options" in out:
        out["options"] = [(value, tr(label)) for value, label in out["options"]]
    return out


def all_translations(text: str) -> set:
    """The text in every supported language."""
    return {text} | {mod.STRINGS[text] for mod in LOCALES.values() if text in mod.STRINGS}


def format_date(t: float | None = None) -> str:
    """Weekday, day and month, for example "Wednesday, December 2"."""
    mod = LOCALES.get(_current)
    weekdays, months, fmt = (mod.WEEKDAYS, mod.MONTHS, mod.DATE_FORMAT) if mod else (WEEKDAYS, MONTHS, DATE_FORMAT)
    lt = time.localtime(t)
    return fmt.format(weekday=weekdays[lt.tm_wday], day=lt.tm_mday, month=months[lt.tm_mon - 1])
