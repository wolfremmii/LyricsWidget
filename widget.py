#!/usr/bin/env python3
"""LyricsWidget: a "now playing" card for Windows with synchronized song lyrics.

Entry point. The code itself is in the lw/ package (see DEVELOPMENT.md).
Normal start: Start.bat. With a console that shows errors: debug.bat.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lw.main import main  # noqa: E402

if __name__ == "__main__":
    main()
