"""Shared code of the test scenarios: project path, QApplication, check() and step-by-step runs."""
import os
import sys

os.environ["LYRICSWIDGET_LANG"] = "en"  # the checks compare visible texts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

results = []


def check(name, ok, extra=""):
    ok = bool(ok)
    results.append(ok)
    print(("OK   " if ok else "FAIL ") + name, extra, flush=True)


def make_app():
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # as in main.py
    return app


def run_steps(app, steps):
    """steps: [(function, delay in ms)], run one after another, then the total and exit."""
    def run(i=0):
        if i < len(steps):
            fn, delay = steps[i]
            QTimer.singleShot(delay, lambda: (fn(), run(i + 1)))
        else:
            print("\nTOTAL:", sum(results), "of", len(results), flush=True)
            app.exit(0 if all(results) else 1)
    run()
    sys.exit(app.exec())
