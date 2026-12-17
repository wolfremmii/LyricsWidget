"""Song lyrics: LRCLIB (lrclib.net) + disk cache."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .common import CACHE_DIR, VERSION, log
from .locales.ru import WORD_AND, WORD_RADIO

LRCLIB = "https://lrclib.net/api"
USER_AGENT = f"LyricsWidget/{VERSION} (desktop lyrics widget for Windows)"  # LRCLIB asks for a name and version


@dataclass
class Lyrics:
    status: str                                   # loading | synced | plain | instrumental | none | error
    lines: list = field(default_factory=list)     # [(seconds | None, line)]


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
    t = re.sub(rf"\s+-\s+[^-]*(remaster|version|edit|live|mix|mono|stereo|{WORD_RADIO})[^-]*$", "", t, flags=re.I)
    return t.strip()


def first_artist(a: str) -> str:
    return re.split(rf",|&|;| feat\.? | ft\.? | x | {WORD_AND} ", a, flags=re.I)[0].strip()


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


def _base_title(t: str) -> str:
    """Title without "(feat. …)", "[Explicit]", " - Remastered" and punctuation: girls (feat. X) → girls."""
    t = clean_title(t or "")
    t = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", t)
    t = t.split(" - ")[0]
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))  # Qué → Que
    return " ".join(re.sub(r"[^\w]+", " ", t.casefold()).split())


def _same_song(r: dict, artist: str, title: str) -> bool:
    """Whether it is the same track: the title matches (ignoring notes in brackets) and the artists overlap.
    Needed so that a longer title by the same artist that contains this one is not picked up."""
    if _base_title(r.get("trackName", "")) != _base_title(title):
        return False
    def norm(s):
        s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))
        return " ".join(re.sub(r"[^\w]+", " ", s.casefold()).split())

    a1, a2 = norm(first_artist(artist)), norm(r.get("artistName"))
    return not a1 or not a2 or a1 in a2 or a2 in a1


def _pick(results, duration: float, artist: str = "", title: str = ""):
    """The best version: only the same track (by title and artist); the duration is a hint,
    not a filter (right after a track change the player may still report the previous duration)."""
    best, best_score = None, None
    for r in results or []:
        has_sync, has_plain = bool(r.get("syncedLyrics")), bool(r.get("plainLyrics"))
        if not (has_sync or has_plain or r.get("instrumental")):
            continue
        if title and not _same_song(r, artist, title):
            continue
        rd = r.get("duration") or 0
        diff = abs(rd - duration) if (duration > 0 and rd) else 0
        score = (diff > 8, 0 if has_sync else 1 if has_plain else 2, round(diff))
        if best_score is None or score < best_score:
            best, best_score = r, score
    return best


def fetch_lrclib(artist: str, title: str, album: str, duration: float):
    variants = _variants(artist, title)
    fallback = None

    def good(d):
        return d and (d.get("syncedLyrics") or d.get("plainLyrics") or d.get("instrumental"))

    # exact request: first with the duration (it tells versions of a track apart), then without it,
    # in case the duration is inaccurate
    with_dur = 1 <= duration <= 3600
    for use_dur in ((True, False) if with_dur else (False,)):
        for a, t in variants[:2]:
            if not a:
                continue
            for with_album in ((True, False) if album else (False,)):
                p = {"artist_name": a, "track_name": t}
                if use_dur:
                    p["duration"] = int(round(duration))
                if with_album:
                    p["album_name"] = album
                d = _http_json("get", p)
                if good(d) and _same_song(d, artist, title):
                    if d.get("syncedLyrics"):
                        return d
                    fallback = fallback or d
    for a, t in variants:
        params = {"track_name": t}
        if a:
            params["artist_name"] = a
        r = _pick(_http_json("search", params), duration, artist, title)
        if r and r.get("syncedLyrics"):
            return r
        fallback = fallback or r
    q = f"{first_artist(artist)} {clean_title(title)}".strip()
    r = _pick(_http_json("search", {"q": q}), duration, artist, title)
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
    """(number of songs, bytes)"""
    files = cache_files()
    total = 0
    for p in files:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    return len(files), total


_limit_mb = 0          # 0 means unlimited; set by Manager from the settings
_limit_lock = threading.Lock()


def set_cache_limit(mb):
    global _limit_mb
    _limit_mb = int(mb or 0)


def enforce_cache_limit() -> int:
    """Deletes the lyrics opened least recently until the cache fits the limit.
    The "last opened" time is the file's mtime (updated when read from the cache)."""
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


# ───────────── custom lyrics and chosen version ─────────────
# Custom lyrics are a regular .lrc in %APPDATA%\LyricsWidget\lyrics ("Artist - Title.lrc"): the file
# can be edited in Notepad and takes priority over everything else. A version chosen manually on LRCLIB
# is kept in the cache with the "pinned" mark: it is neither requested again nor replaced automatically.

CUSTOM_DIR = os.path.join(os.path.dirname(CACHE_DIR), "lyrics")


def _safe_name(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s).strip().rstrip(".")[:80] or "_"


def custom_path(artist: str, title: str) -> str:
    return os.path.join(CUSTOM_DIR, f"{_safe_name(artist)} - {_safe_name(title)}.lrc")


def lyrics_from_text(text: str) -> Lyrics:
    synced = parse_lrc(text)
    if synced:
        return Lyrics("synced", synced)
    plain = [s.strip() for s in text.splitlines() if not re.match(r"^\s*\[[a-z]+:.*\]\s*$", s, re.I)]
    while plain and not plain[0]:
        plain.pop(0)
    return Lyrics("plain", [(None, s) for s in plain]) if any(plain) else Lyrics("none")


def fmt_lrc_time(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"[{int(m):02d}:{s:05.2f}]"


def to_lrc(lyr: Lyrics, artist: str, title: str) -> str:
    head = f"[ar: {artist}]\n[ti: {title}]\n"
    if lyr.status == "synced":
        return head + "\n".join(f"{fmt_lrc_time(t)}{(' ' + s) if s else ''}" for t, s in lyr.lines) + "\n"
    if lyr.status == "plain":
        return head + "\n".join(s for _t, s in lyr.lines) + "\n"
    return head + "[00:00.00] \n"


def has_custom(artist: str, title: str) -> bool:
    return os.path.exists(custom_path(artist, title))


def is_pinned(artist: str, title: str) -> bool:
    try:
        with open(cache_path(artist, title), encoding="utf-8") as f:
            return bool(json.load(f).get("pinned"))
    except Exception:
        return False


def search_variants(artist: str, title: str, duration: float) -> list:
    """All versions of the lyrics for the track on LRCLIB, without repeats of the same text.
    [{id, track, artist, album, duration, synced, plain, instrumental, lines, first_t, preview}]"""
    seen, out = set(), []
    queries = [{"track_name": title, "artist_name": artist}]
    if clean_title(title) != title or first_artist(artist) != artist:
        queries.append({"track_name": clean_title(title), "artist_name": first_artist(artist)})
    queries.append({"q": f"{first_artist(artist)} {clean_title(title)}"})
    for q in queries:
        for r in _http_json("search", q) or []:
            text = (r.get("syncedLyrics") or r.get("plainLyrics") or "").strip()
            if not text and not r.get("instrumental"):
                continue
            sig = re.sub(r"\s+", " ", text.casefold())[:4000] or "instrumental"
            if sig in seen:
                continue
            seen.add(sig)
            lyr = _to_lyrics(r)
            words = [s for _t, s in lyr.lines if s]
            out.append({
                "id": r.get("id"), "track": r.get("trackName") or "", "artist": r.get("artistName") or "",
                "album": r.get("albumName") or "", "duration": float(r.get("duration") or 0),
                "synced": r.get("syncedLyrics"), "plain": r.get("plainLyrics"),
                "instrumental": bool(r.get("instrumental")), "status": lyr.status, "lines": len(lyr.lines),
                "first_t": lyr.lines[0][0] if lyr.status == "synced" and lyr.lines else None,
                "preview": words[:2],
            })
    # synchronized ones first, then the closest by duration
    out.sort(key=lambda v: (v["status"] != "synced", abs(v["duration"] - duration) if duration > 0 else 0))
    return out


def pin_variant(artist: str, title: str, v: dict):
    d = {"syncedLyrics": v.get("synced"), "plainLyrics": None if v.get("synced") else v.get("plain"),
         "instrumental": v.get("instrumental"), "duration": v.get("duration")}
    with open(cache_path(artist, title), "w", encoding="utf-8") as f:
        json.dump({"t": time.time(), "artist": artist, "title": title, "data": d, "pinned": True,
                   "lrclib_id": v.get("id")}, f, ensure_ascii=False)


def reset_choice(artist: str, title: str):
    """Return to the automatic choice: remove the custom .lrc and the pinned version."""
    for p in (custom_path(artist, title), cache_path(artist, title)):
        try:
            os.remove(p)
        except OSError:
            pass


def load_lyrics(artist: str, title: str, album: str, duration: float) -> Lyrics:
    # custom lyrics (.lrc) take priority over everything
    try:
        with open(custom_path(artist, title), encoding="utf-8-sig") as f:
            return lyrics_from_text(f.read())
    except FileNotFoundError:
        pass
    except Exception as e:
        log("custom lyrics read error:", e)
    path = cache_path(artist, title)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        data = cached.get("data") or {}
        cd = float(data.get("duration") or 0)
        # an old cache entry may hold another song's lyrics (the duration is far off): request again
        wrong = not cached.get("pinned") and duration > 0 and cd > 0 and abs(cd - duration) > 15
        # a manually chosen version is always used; "not found" is checked again once a day
        if not wrong and (cached.get("pinned") or cached.get("data") or time.time() - cached.get("t", 0) < 86400):
            try:
                os.utime(path, None)  # "recently played" mark for the cache limit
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
            d["plainLyrics"] = None  # plain text is not needed next to synchronized lyrics: half the size
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "artist": artist, "title": title, "data": d}, f, ensure_ascii=False)
    except Exception as e:
        log("cache write error:", e)
    enforce_cache_limit()
    return _to_lyrics(d)
