"""Общее для проверочных сценариев: путь к проекту, QApplication, check() и пошаговый запуск."""
import os
import sys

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
    app.setQuitOnLastWindowClosed(False)  # как в main.py
    return app


def run_steps(app, steps):
    """steps: [(функция, задержка мс)] — по очереди, затем итог и выход."""
    def run(i=0):
        if i < len(steps):
            fn, delay = steps[i]
            QTimer.singleShot(delay, lambda: (fn(), run(i + 1)))
        else:
            print("\nИТОГО:", sum(results), "из", len(results), flush=True)
            app.exit(0 if all(results) else 1)
    run()
    sys.exit(app.exec())
