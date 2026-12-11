"""Автовыбор текста с lrclib.net (нужен интернет): тот же трек, даже с «застрявшей» длительностью;
самоисправление неверного кеша."""
import json
import sys
import tempfile
import time

from _util import check, results

from lw import lyrics

cases = [
    ("Lil Peep", "girls", "HELLBOY", 238.4),
    ("Lil Peep", "girls", "HELLBOY", 156.0),  # длительность прошлого трека — раньше давала «giving girls cocaine»
    ("Willie Colón", "Oh Qué Será?", "", 302.0),
    ("Lil Uzi Vert", "Aye (feat. Travis Scott)", "Pink Tape", 207.0),
]
for a, t, al, d in cases:
    r = lyrics.fetch_lrclib(a, t, al, d)
    check(f"{a} — {t} @ {d:.0f} с: тот же трек", r and lyrics._same_song(r, a, t) and r.get("syncedLyrics"),
          repr(r and r.get("trackName")))

lyrics.CACHE_DIR = tempfile.mkdtemp()
lyrics.CUSTOM_DIR = tempfile.mkdtemp()
wrong = lyrics._http_json("get", {"artist_name": "Lil Peep", "track_name": "giving girls cocaine"})
with open(lyrics.cache_path("Lil Peep", "girls"), "w", encoding="utf-8") as f:
    json.dump({"t": time.time(), "data": {k: wrong.get(k) for k in ("syncedLyrics", "plainLyrics", "instrumental",
                                                                     "duration")}}, f)
lyr = lyrics.load_lyrics("Lil Peep", "girls", "HELLBOY", 238.4)
check("неверный кеш исправился сам", len(lyr.lines) != len(lyrics._to_lyrics(wrong).lines))
vs = lyrics.search_variants("Lil Peep", "girls", 238.0)
check("варианты текста находятся", len(vs) > 3, f"{len(vs)} шт.")
print("\nИТОГО:", sum(results), "из", len(results))
sys.exit(0 if all(results) else 1)
