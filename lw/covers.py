"""High-quality cover art.

Windows gives the player a 300×300 cover (Spotify also adds its logo, so the picture itself is
234×234), which looks blurry in full screen. The same cover is looked up in open catalogs that need no
key, iTunes Search API (up to 1200×1200) and Deezer (1000×1000), and used only if it resembles the
picture from Windows (12×12 thumbnails are compared). If nothing similar is found, the regular cover
stays. Covers are stored on disk (in a separate folder with its own size limit).

The functions work with QImage (not QPixmap), so they can be called from a background thread.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from .common import DATA_DIR, VERSION, log
from .draw import crop_spotify_thumb
from .lyrics import clean_title, first_artist

COVER_DIR = os.path.join(DATA_DIR, "covers")
USER_AGENT = f"LyricsWidget/{VERSION}"
LIMIT_MB = 40
RETRY_SEC = 7 * 86400        # "not found" is checked again once a week
# mean color difference of the thumbnails (0…255). Measured: the same cover ≈1, other covers and other
# editions of the same album 40…60
MAX_DIST = 20.0
_lock = threading.Lock()


def _get(url: str, timeout=10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _norm(s: str) -> str:
    s = clean_title(s or "").casefold()
    s = re.sub(r"[^\w]+", " ", s)
    return " ".join(s.split())


def _same_track(artist: str, title: str, r_artist: str, r_title: str) -> bool:
    t1, t2 = _norm(title), _norm(r_title)
    if not t1 or not t2 or not (t1 == t2 or t1 in t2 or t2 in t1):
        return False
    a1, a2 = _norm(first_artist(artist)), _norm(r_artist)
    return bool(a1) and (a1 in a2 or a2 in a1)


def signature(img: QImage) -> list | None:
    if img is None or img.isNull():
        return None
    side = min(img.width(), img.height())
    img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
    small = img.scaled(12, 12, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return [small.pixelColor(x, y).getRgb()[:3] for y in range(12) for x in range(12)]


def distance(a: list, b: list) -> float:
    return sum(abs(p[i] - q[i]) for p, q in zip(a, b) for i in range(3)) / (len(a) * 3)


def _candidates(artist: str, title: str) -> list:
    """[(small image, large image)] from iTunes and Deezer."""
    out = []
    try:
        q = urllib.parse.urlencode({"term": f"{first_artist(artist)} {clean_title(title)}", "entity": "song",
                                    "limit": 10})
        for r in json.loads(_get("https://itunes.apple.com/search?" + q)).get("results", []):
            small = r.get("artworkUrl100") or ""
            if small and _same_track(artist, title, r.get("artistName", ""), r.get("trackName", "")):
                out.append((small, small.replace("100x100bb", "1200x1200bb")))
    except Exception as e:
        log("itunes cover error:", repr(e))
    try:
        q = urllib.parse.urlencode({"q": f'artist:"{first_artist(artist)}" track:"{clean_title(title)}"', "limit": 6})
        for r in json.loads(_get("https://api.deezer.com/search?" + q)).get("data", []):
            alb = r.get("album") or {}
            if alb.get("cover_xl") and _same_track(artist, title, (r.get("artist") or {}).get("name", ""),
                                                    r.get("title", "")):
                out.append((alb.get("cover_medium") or alb["cover_xl"], alb["cover_xl"]))
    except Exception as e:
        log("deezer cover error:", repr(e))
    seen, uniq = set(), []
    for c in out:
        if c[1] not in seen:
            seen.add(c[1])
            uniq.append(c)
    return uniq


def _path(artist: str, title: str) -> str:
    key = hashlib.sha1(f"{artist.casefold()}|{title.casefold()}".encode("utf-8")).hexdigest()
    return os.path.join(COVER_DIR, key)


def find_hires(artist: str, title: str, thumb: bytes | None) -> bytes | None:
    """High-quality cover for the track or None. thumb is the picture from Windows (for comparison)."""
    if not title:
        return None
    os.makedirs(COVER_DIR, exist_ok=True)
    base = _path(artist, title)
    try:  # cache
        with open(base + ".jpg", "rb") as f:
            data = f.read()
        os.utime(base + ".jpg", None)
        return data
    except OSError:
        pass
    try:
        if time.time() - os.path.getmtime(base + ".none") < RETRY_SEC:
            return None
    except OSError:
        pass

    ref = None
    if thumb:
        img = QImage.fromData(thumb)
        if not img.isNull():
            ref = signature(crop_spotify_thumb(img))
    best, best_d = None, None
    for small_url, big_url in _candidates(artist, title)[:6]:
        if ref is None:  # nothing to compare with: take the first match by title and artist
            best = big_url
            break
        try:
            d = distance(ref, signature(QImage.fromData(_get(small_url))))
        except Exception:
            continue
        if d <= MAX_DIST and (best_d is None or d < best_d):
            best, best_d = big_url, d
    data = None
    if best:
        try:
            data = _get(best, timeout=15)
            img = QImage.fromData(data)
            if img.isNull() or min(img.width(), img.height()) < 500:
                data = None
        except Exception as e:
            log("cover download error:", repr(e))
            data = None
    try:
        if data:
            with open(base + ".jpg", "wb") as f:
                f.write(data)
            _enforce_limit()
        else:
            open(base + ".none", "w").close()
    except OSError as e:
        log("cover cache error:", e)
    return data


def _enforce_limit():
    with _lock:
        items = []
        for name in os.listdir(COVER_DIR):
            p = os.path.join(COVER_DIR, name)
            try:
                st = os.stat(p)
                items.append((st.st_mtime, st.st_size, p))
            except OSError:
                pass
        total = sum(s for _, s, _ in items)
        for _, size, p in sorted(items):
            if total <= LIMIT_MB * 1024 * 1024:
                break
            try:
                os.remove(p)
                total -= size
            except OSError:
                pass
