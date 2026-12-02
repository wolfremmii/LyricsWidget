#!/usr/bin/env python3
"""LyricsWidget — карточка «сейчас играет» для Windows с синхронизированным текстом песни.

Точка входа. Сам код лежит в пакете lw/ (см. DEVELOPMENT.md).
Обычный запуск — Start.bat. С консолью (видны ошибки) — debug.bat.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lw.main import main  # noqa: E402

if __name__ == "__main__":
    main()
