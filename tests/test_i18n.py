"""Interface language: every visible text is translated, placeholders match, switching works live (demo)."""
import ast
import glob
import os
import re

from _util import ROOT, check, make_app, run_steps

app = make_app()

from lw import i18n, settings  # noqa: E402
from lw.buds import GENERIC_NAME  # noqa: E402
from lw.manager import Manager  # noqa: E402
from lw.widgets import WIDGET_TYPES  # noqa: E402
from lw.widgets.base import COMMON_FIELDS  # noqa: E402
from lw.widgets.battery_widget import PARTS  # noqa: E402

CYRILLIC = re.compile(f"[{chr(0x400)}-{chr(0x4FF)}]")


def source_texts():
    """Literals passed to tr() and the texts translated through field descriptions and tables."""
    found = {GENERIC_NAME, "Beats headphones", *PARTS}
    for path in glob.glob(os.path.join(ROOT, "lw", "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as f:
            for node in ast.walk(ast.parse(f.read())):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr" \
                        and node.args and isinstance(node.args[0], ast.Constant):
                    found.add(node.args[0].value)
    for title, _icon, subtitle in settings.SECTIONS.values():
        found |= {title, subtitle}
    for cls in WIDGET_TYPES.values():
        found.add(cls.TITLE)
        for f in COMMON_FIELDS + cls.FIELDS:
            for text in (f[k] for k in i18n._FIELD_TEXTS if f.get(k)):
                found |= set(text.values()) if isinstance(text, dict) else {text}
            found |= {label for _value, label in f.get("options", [])}
    return found


texts = source_texts()
for code, mod in i18n.LOCALES.items():
    missing = sorted(texts - set(mod.STRINGS))
    check(f"{code}: every text is translated ({len(texts)})", not missing, str(missing) if missing else "")
    unused = sorted(set(mod.STRINGS) - texts)
    check(f"{code}: no unused translations", not unused, str(unused) if unused else "")
    broken = [k for k, v in mod.STRINGS.items() if set(re.findall(r"{\w+}", k)) != set(re.findall(r"{\w+}", v))]
    check(f"{code}: placeholders match", not broken, str(broken) if broken else "")

stray = []
for pattern in ("*.py", "*.ps1", "*.bat", "README.md", "DEVELOPMENT.md", "CHANGELOG.md",
                "lw/**/*.py", "tests/*.py", "tools/*.py", "packaging/*", "docs/*.md", ".github/**/*.yml"):
    for path in glob.glob(os.path.join(ROOT, pattern), recursive=True):
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        if name == "lw/locales/ru.py" or not name.endswith((".py", ".md", ".ps1", ".bat", ".spec", ".txt", ".yml")):
            continue
        with open(path, encoding="utf-8-sig") as f:
            if CYRILLIC.search(f.read()):
                stray.append(name)
check("Russian text only in lw/locales/ru.py", not stray, str(stray) if stray else "")

T = 1764676800  # December 2, 2025
check("date in English", i18n.format_date(T) == "Tuesday, December 2", i18n.format_date(T))

os.environ.pop(i18n.ENV_VAR)  # below the language comes from the setting
m = Manager(app, demo=True)
m.set_general("language", "en")
m.start()


def s1():
    m.open_settings()
    w = m.cfg["widgets"][0]
    check("default widget name follows the language", w["name"] == "" and
          m.windows[w["id"]].windowTitle().endswith("Now Playing"), m.windows[w["id"]].windowTitle())
    check("English settings window", m.settings.windowTitle() == "LyricsWidget: settings", m.settings.windowTitle())
    m.set_general("language", "ru")


def s2():
    ru = i18n.LOCALES["ru"]
    w = m.cfg["widgets"][0]
    check("settings window is rebuilt in Russian", m.settings.isVisible() and
          m.settings.windowTitle() == ru.STRINGS["{app}: settings"].format(app="LyricsWidget"))
    check("widget title is Russian", m.windows[w["id"]].windowTitle().endswith(ru.STRINGS["Now Playing"]))
    check("date in Russian", i18n.format_date(T) == f"{ru.WEEKDAYS[1]}, 2 {ru.MONTHS[11]}")
    w["name"] = ru.STRINGS["Now Playing"]  # configs up to version 2.4 contain the default title
    m._normalize()
    check("the default title saved by 2.4 is migrated", w["name"] == "")
    m.set_general("language", "en")


def s3():
    check("switched back to English", m.settings.windowTitle() == "LyricsWidget: settings")


run_steps(app, [(s1, 700), (s2, 500), (s3, 500)])
