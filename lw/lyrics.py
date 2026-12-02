"""Текст песни: LRCLIB (lrclib.net) + кеш на диске."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .common import CACHE_DIR, VERSION, log

LRCLIB = "https://lrclib.net/api"
USER_AGENT = f"LyricsWidget/{VERSION} (desktop lyrics widget for Windows)"  # LRCLIB просит имя и версию


@dataclass
class Lyrics:
    status: str                                   # loading | synced | plain | instrumental | none | error
    lines: list = field(default_factory=list)     # [(секунды | None, строка)]


_TAG = re.compile(r"\[(\d+):(\d{1,2}(?:[.:]\d+)?)\]")


def parse_lrc(text: str) -> list:
    out, offset = [], 0.0
    for raw in text.splitlines():
        raw = raw.strip()
        m = re.match(r"\[offset:\s*([+-]?\d+)\]", raw, re.I)
        if m:
            offset = int(m.group(1)) / 1000.0
            continue
        times, pos = [], 0
        while True:
            m = _TAG.match(raw, pos)
            if not m:
                break
            times.append(int(m.group(1)) * 60 + float(m.group(2).replace(":", ".")))
            pos = m.end()
        if not times:
            continue
        txt = raw[pos:].strip()
        for t in times:
            out.append((max(0.0, t - offset), txt))
    out.sort(key=lambda x: x[0])
    return out


def clean_title(t: str) -> str:
    t = re.sub(r"\s*[(\[](feat\.?|ft\.?|with|prod\.?)\s[^)\]]*[)\]]", "", t, flags=re.I)
    t = re.sub(r"\s+-\s+[^-]*(remaster|version|edit|live|mix|mono|stereo|радио)[^-]*$", "", t, flags=re.I)
    return t.strip()


def first_artist(a: str) -> str:
    return re.split(r",|&|;| feat\.? | ft\.? | x | и ", a, flags=re.I)[0].strip()


def _http_json(path: str, params: dict):
    url = f"{LRCLIB}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return None
        raise


def _variants(artist: str, title: str) -> list:
    out = []
    for a, t in ((artist, title), (first_artist(artist), clean_title(title)),
                 (artist, clean_title(title)), (first_artist(artist), title)):
        a, t = a.strip(), t.strip()
        if t and (a, t) not in out:
            out.append((a, t))
    return out


def _pick(results, duration: float):
    best, best_score = None, None
    for r in results or []:
        has_sync, has_plain = bool(r.get("syncedLyrics")), bool(r.get("plainLyrics"))
        if not (has_sync or has_plain or r.get("instrumental")):
            continue
        rd = r.get("duration") or 0
        diff = abs(rd - duration) if (duration > 0 and rd) else 0
        if diff > 8:
            continue
        score = (0 if has_sync else 1 if has_plain else 2, round(diff))
        if best_score is None or score < best_score:
            best, best_score = r, score
    return best


def fetch_lrclib(artist: str, title: str, album: str, duration: float):
    variants = _variants(artist, title)
    fallback = None

    def good(d):
        return d and (d.get("syncedLyrics") or d.get("plainLyrics") or d.get("instrumental"))

    for a, t in variants[:2]:
        if not a:
            continue
        for with_album in ((True, False) if album else (False,)):
            p = {"artist_name": a, "track_name": t}
            if 1 <= duration <= 3600:
                p["duration"] = int(round(duration))
            if with_album:
                p["album_name"] = album
            d = _http_json("get", p)
            if good(d):
                if d.get("syncedLyrics"):
                    return d
                fallback = fallback or d
    for a, t in variants:
        params = {"track_name": t}
        if a:
            params["artist_name"] = a
        r = _pick(_http_json("search", params), duration)
        if r and r.get("syncedLyrics"):
            return r
        fallback = fallback or r
    q = f"{first_artist(artist)} {clean_title(title)}".strip()
    r = _pick(_http_json("search", {"q": q}), duration)
    if r and r.get("syncedLyrics"):
        return r
    return fallback or r


def _to_lyrics(d) -> Lyrics:
    if not d:
        return Lyrics("none")
    if d.get("syncedLyrics"):
        lines = parse_lrc(d["syncedLyrics"])
        if lines:
            return Lyrics("synced", lines)
    if d.get("plainLyrics"):
        return Lyrics("plain", [(None, s.strip()) for s in d["plainLyrics"].splitlines()])
    if d.get("instrumental"):
        return Lyrics("instrumental")
    return Lyrics("none")


def cache_path(artist: str, title: str) -> str:
    key = hashlib.sha1(f"{artist.lower()}|{title.lower()}".encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, key + ".json")


def drop_cache(artist: str, title: str):
    try:
        os.remove(cache_path(artist, title))
    except OSError:
        pass


def cache_files() -> list:
    return glob.glob(os.path.join(CACHE_DIR, "*.json"))


def clear_cache() -> int:
    n = 0
    for p in cache_files():
        try:
            os.remove(p)
            n += 1
        except OSError:
            pass
    return n


def cache_size() -> tuple:
    """(число песен, байт)"""
    files = cache_files()
    total = 0
    for p in files:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    return len(files), total


_limit_mb = 0          # 0 — без ограничения; задаёт Manager из настроек
_limit_lock = threading.Lock()


def set_cache_limit(mb):
    global _limit_mb
    _limit_mb = int(mb or 0)


def enforce_cache_limit() -> int:
    """Удаляет тексты, которые дольше всех не открывались, пока кеш не влезет в лимит.
    Время «последнего открытия» — mtime файла (обновляется при чтении из кеша)."""
    limit = _limit_mb * 1024 * 1024
    if limit <= 0:
        return 0
    with _limit_lock:
        items = []
        for p in cache_files():
            try:
                st = os.stat(p)
                items.append((st.st_mtime, st.st_size, p))
            except OSError:
                pass
        total = sum(s for _, s, _ in items)
        removed = 0
        for _, size, p in sorted(items):
            if total <= limit:
                break
            try:
                os.remove(p)
                total -= size
                removed += 1
            except OSError:
                pass
        if removed:
            log(f"cache limit: removed {removed} old lyrics")
        return removed


def load_lyrics(artist: str, title: str, album: str, duration: float) -> Lyrics:
    path = cache_path(artist, title)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        # «не найдено» перепроверяем раз в сутки
        if cached.get("data") or time.time() - cached.get("t", 0) < 86400:
            try:
                os.utime(path, None)  # отметка «недавно слушали» — для лимита кеша
            except OSError:
                pass
            return _to_lyrics(cached.get("data"))
    except FileNotFoundError:
        pass
    except Exception as e:
        log("cache read error:", e)
    try:
        d = fetch_lrclib(artist, title, album, duration)
    except Exception as e:
        log("lrclib error:", repr(e))
        return Lyrics("error")
    if d:
        d = {k: d.get(k) for k in ("syncedLyrics", "plainLyrics", "instrumental", "duration")}
        if d.get("syncedLyrics"):
            d["plainLyrics"] = None  # обычный текст не нужен, если есть синхронизированный — вдвое меньше места
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "artist": artist, "title": title, "data": d}, f, ensure_ascii=False)
    except Exception as e:
        log("cache write error:", e)
    enforce_cache_limit()
    return _to_lyrics(d)
