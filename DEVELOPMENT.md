# Development notes

How LyricsWidget works and how to verify changes. For the user documentation, see [README.md](README.md).

## Overview

LyricsWidget shows desktop widgets on Windows. The main one, Now Playing, is a dark card with cover art,
the title, a progress bar and buttons; a click switches it to synchronized lyrics. Tracks come from
Windows SMTC (any player in the volume flyout) and lyrics from LRCLIB. There is also a compact bar, an
idle screen (clock, weather, last track), a full-screen mode, an edit mode and a settings window that
supports several widgets.

**The standard look of the card** (layout, colors, icons) is compared pixel by pixel with
`tests/reference/player_demo.png`. Change it deliberately; see [Verification](#verification).

## Project structure

| Path | Purpose |
|---|---|
| `widget.py` | Entry point |
| `lw/main.py` | Startup and command-line flags |
| `lw/manager.py` | One worker for all widgets, windows by config, tray, first run, last track, full screen |
| `lw/common.py` | Paths (`%APPDATA%\LyricsWidget`), log, config v2 and migration from v1 |
| `lw/i18n.py`, `lw/locales/` | Interface language and translations |
| `lw/media.py` | `MediaWorker` (SMTC, its own thread and asyncio loop, the only place that uses WinRT) and `DemoWorker` (made-up track and lyrics) |
| `lw/lyrics.py`, `lw/lyrics_dialog.py` | LRCLIB client, cache, custom lyrics and the version dialog |
| `lw/covers.py` | High-quality covers from iTunes and Deezer |
| `lw/weather.py` | Open-Meteo geocoder and current weather, every 15 minutes |
| `lw/battery.py`, `lw/buds.py` | Battery of Bluetooth devices known to Windows; battery of headphones by part |
| `lw/draw.py` | Standard theme, `Palette`, icons drawn as paths, application icon and `.ico` |
| `lw/styles.py` | The "cover" and "green" styles: colors, the main color of a cover |
| `lw/widgets/` | Widget registry `WIDGET_TYPES`, `base.py`, `now_playing.py`, `battery_widget.py` |
| `lw/settings.py`, `lw/fields.py`, `lw/editor.py` | Settings window, fields built from descriptions, edit panel |
| `lw/fullscreen.py` | Full-screen mode |
| `lw/system.py` | Startup (HKCU Run), shortcuts, dark title bar, desktop detection |
| `Start.bat`, `setup.ps1`, `debug.bat` | Launch from source, first-time setup, launch with a console |
| `build.ps1`, `packaging/` | Executable build |

`Start.bat` runs `setup.ps1` on the first launch (Python, `.venv`, dependencies). The marker
`.venv\installed-requirements.txt` is a copy of `requirements.txt`. Batch files must stay ASCII with CRLF
line endings. The dependencies are `PySide6-Essentials` and the modular pywinrt packages (`winrt-*`);
HTTP requests use the standard `urllib`.

## Architecture

### Configuration

```text
{"version": 2,
 "general": {language, preferred_app, first_run_done, cache_limit_mb, hires_covers,
             weather_enabled, weather_place, weather_lat, weather_lon},
 "widgets": [{id, type, name, enabled, x, y, size, size_top, layer, ...type fields}]}
```

- A setting is changed through `Manager.set_value(wid, key, value, source)` → `widget.apply_config(key)` →
  `notify()`, which saves the config and refreshes the settings window and the edit panel, except for
  `source`.
- An empty `name` means the title of the widget type in the current language. Version 2.4 and earlier
  saved the default title itself; `Manager._normalize` clears it.

### Widgets and fields

- To add a widget type, subclass `BaseWidget` (`TYPE`, `TITLE`, `DEFAULTS`, `FIELDS`, `EDIT_KEYS`,
  `BASE_W`/`BASE_H`, `on_state`/`on_cover`/`on_lyrics`/`on_weather`/`on_idle`) and register it in
  `WIDGET_TYPES`.
- The settings page is built from `FIELDS`. `{"section": ..., "tab": ...}` starts a card and a tab. Field
  kinds: text, bool, choice, slider, seconds, font, color, action. `enabled_if` makes a field depend on
  another one (`"key"` for a switch, `("key", value)` for a particular value), `fallback` takes the value of another key, and `panel_label` is the label in the edit panel.

### Styles

- The keys `style` (widget) and `fullscreen_style` are independent; `standard` is the default, and an unknown
  value falls back to it. The colors from the settings apply only to the standard style of the widget.
- `StylePalette` has the same attributes as `draw.Palette`, so most of the painting code is shared. The
  layout of the buttons differs (`STYLED_BTN`, `NowPlayingWidget.buttons`). In full screen the styled looks are
  painted by `_paint_styled` and `_paint_bar`, and the bar is not repainted while the lyrics scroll.
- `dominant_color` groups the pixels of a 40×40 thumbnail by hue and prefers colorful ones. `tone` then keeps
  the hue but sets a fixed luminance, so text stays readable on any cover. `Tint` flows from one cover color
  to the next in 0.6 s.
- To add a style, add its id to `STYLE_OPTIONS` and `style_of`, its descriptions to `WIDGET_HINTS` and
  `FULLSCREEN_HINTS`, its colors to `StylePalette`, and a branch in
  `FullscreenView._metrics`.

### Interface language

- English strings in the code are the keys of `STRINGS` in `lw/locales/<code>.py`. Pass every visible text
  through `tr()`, but never at import time, because the language can change while the application runs.
  Texts in `FIELDS` and `SECTIONS` stay in English and are translated when shown.
- Use named placeholders, for example `tr("version {version}").format(version=VERSION)`, instead of
  f-strings.
- `general.language` is `auto` (the Windows display language), `en` or `ru`. `--lang` and the
  `LYRICSWIDGET_LANG` environment variable override it.
- To add a language, copy `lw/locales/ru.py` and register the module in `LOCALES` (`lw/i18n.py`).
  `tests/test_i18n.py` reports missing and unused translations.

### Size and layer

- `k = base_scale × size` (or `size_top` on top of windows; `None` means the same as `size`).
  `base_scale` is 1 / Windows screen scale (0.5…1.0), so `size = 1.0` is physically 492×232 on any
  screen. `k` never exceeds what fits on the screen.
- The `desktop` layer uses `WindowDoesNotAcceptFocus`, and `nativeEvent` keeps the window at the bottom by
  replacing `hwndInsertAfter` with `HWND_BOTTOM` in `WM_WINDOWPOSCHANGING`. **Do not** use
  `WindowStaysOnBottomHint`: Qt then always pushes the window down, and after Win+D the desktop layer
  (`WorkerW`) covers it.
- For Win+D, `Manager._watch_desktop` checks every 150 ms whether the desktop is in the foreground, and
  `raise_above_desktop` then places the widget right above it, no higher than other windows.
- The `top` layer uses `WindowStaysOnTopHint`. After the flags change, `_sync_z_order()` calls
  `SetWindowPos` explicitly; otherwise TOPMOST does not change on the fly.
- Widgets always stay inside the work area: `clamp_into` while dragging, a limit on the resize corner,
  `card_rect` for a saved position, and `Manager._relayout_all` when screens, the resolution or the
  taskbar change.
- In edit mode (`Manager.edit_widget`/`stop_editing`) the widget is temporarily on top, with a frame and
  a corner (`paint_edit_overlay`, `_grip_drag`), and the card buttons are inactive.

### Lyrics

- **Rendering.** 19 px text, spring scrolling (`spring_step`, no overshoot, step ≤ 1/30 s) and a ~0.3 s
  highlight (`step_emphasis`): the color flows into the accent and the line grows by 4%. Bold is drawn as
  a stroke of the vector outline (`text_path` + `strokePath`) rather than by changing the font, which
  would make the text look doubled. The timer wakes up at the line change (`_ms_to_next_line`).
- **Automatic choice** (`fetch_lrclib`/`_pick`). Only the same track is accepted (`_same_song`): the titles
  match without notes in brackets and diacritics, and the artists overlap. The duration is a hint, not a
  filter, because Spotify reports a new title before the new duration and the previous duration used to
  match another song by the same artist. `MediaWorker._lyrics_job` waits up to 3 s for the duration to
  change (`_stale_duration`), and a cache entry whose duration differs by more than 15 s is requested
  again.
- **Manual choice.** `lyrics.search_variants` lists all versions and `pin_variant` keeps the chosen one in
  the cache with `"pinned": true`. Custom lyrics are stored in
  `%APPDATA%\LyricsWidget\lyrics\Artist - Title.lrc` and take priority over everything; a
  `QFileSystemWatcher` in `Manager` reloads the file when it is saved. `reset_choice` undoes both.
- **Cache.** LRU by mtime; `enforce_cache_limit()` runs after writing and at startup. `plainLyrics` is not
  stored when `syncedLyrics` is present.

### Cover art

- Spotify provides a 300×300 image with its logo at the bottom; `crop_spotify_thumb` cuts out the 234×234
  cover at (33, 0) and touches only images of exactly 300×300.
- `MediaWorker._cover_job` then looks for the same cover in the iTunes Search API (1200×1200) and Deezer
  (1000×1000) and compares 12×12 thumbnails with the SMTC image. The accepted `distance` is ≤ 20: the same
  cover measures about 1, other covers and editions 40–60. The cache in `%APPDATA%\LyricsWidget\covers` is
  limited to 40 MB, and "not found" is remembered for a week (`.none`).

### Compact mode, idle screen and full screen

- The compact bar is 300×48 and attached to the card corner closest to the screen edge. It expands on hover
  (180 ms) or on click and collapses after 650 ms. The equalizer (`_paint_eq`, `eq_height`) uses two sine
  waves and a 33 ms timer while visible.
- The idle screen appears when there is no SMTC session. The last track is stored in `last_track.json` and
  `last_cover.img`. The ▶ button works for Spotify only: `os.startfile("spotify:")`, then a single `toggle`
  once a paused session appears.
- `FullscreenView` receives the same data through `Manager._views()`; widgets are hidden meanwhile. The
  background is the cover shrunk to 10×10 and enlarged. The background, cover and lines are prerendered
  QPixmaps, and only the lyrics column is repainted while scrolling (about 6 ms per frame).
- Repaints happen every 16 ms during animation only, otherwise every 100–250 ms (about 1% CPU in the
  background).

### Battery levels

- `lw/battery.py` reads device property {104EA319-…} 2 through CfgMgr32 (about 3 ms) and checks the
  connection with WinRT `BluetoothDevice.connection_status`, because Windows remembers the level after a
  disconnect. `MediaWorker._battery_loop` polls every 15 s.
- `lw/buds.py` (`BudsWatcher`) actively scans Bluetooth LE advertisements. Apple and Beats use manufacturer
  data 0x004C, type 0x07 (`parse_apple`). Google Fast Pair uses service data 0xFE2C, a field of type 3 or 4
  and length 3 (`parse_fast_pair`). Fast Pair messages carry no name, so it comes from the scan response or
  from the headphones connected to Windows, whose overall level is then not shown twice.
- Messages count when they are at most 40 s old and at least −72 dBm, for up to two headphones. Scanning
  runs only while a battery widget with `show_buds` is visible. The signal strength attribute is
  `raw_signal_strength_in_dbm`.
- Phones are intentionally not shown. Mice with a USB receiver do not report a level in a standard way.

## Building the executable

`build.ps1` runs PyInstaller with `packaging/LyricsWidget.spec`: a one-folder build (faster start, fewer
antivirus false positives), `collect_all("winrt")`, no console, and version information from `VERSION` in
`lw/common.py`. The output is `dist/LyricsWidget/` (about 100 MB) and
`dist/LyricsWidget-<version>-win64.zip` (about 40 MB).

In the executable `common.FROZEN` is `True`, `ROOT` is the folder of the exe, and startup and shortcuts
point to the exe (`system.launch_target`). On startup `refresh_icon_and_shortcuts` and `refresh_autostart`
correct paths that point elsewhere, for example after switching from the Python version. The number in
`icon-v2.ico` works around the Windows icon cache.

## Verification

Run all checks, or skip the ones that need lrclib.net with `--no-net`:

```powershell
.venv\Scripts\python.exe tests\run_all.py
```

The scenarios in `tests/test_*.py` cover layers, editing and screen bounds, screens and settings, styles, the
battery widget, the interface language and the choice of lyrics, followed by a comparison with the
reference image. Windows appear on the screen for a few seconds and the cursor moves. User settings are
not modified. Add new checks to this folder.

Screenshots neither save anything nor interfere with a running widget:

```powershell
.venv\Scripts\python.exe widget.py --demo --lang en --screenshot out.png
```

| Flag | Effect |
|---|---|
| `--demo` | Made-up track, no Windows media |
| `--lang en\|ru` | Interface language for this run |
| `--lyrics`, `--compact`, `--idle`, `--edit` | Mode to show |
| `--size 2.5`, `--layer top` | Size and layer |
| `--set=color_bg=#e9e4da` | Any widget setting |
| `--weather --wcode 61 --temp -4`, `--battery 64` | Made-up weather and headphones battery |
| `--cover img` | Cover image |
| `--screenshot out.png` | Picture of the first widget after 1.5 s |
| `--panel-shot p.png` | Picture of the edit panel |
| `--fullscreen-shot f.png [--delay 6000]` | Picture of full-screen mode |
| `--settings-shot s.png --page N [--tab M]` | Picture of the settings window |

To check the standard look:

```powershell
.venv\Scripts\python.exe widget.py --demo --size 1.25 --screenshot out.png
.venv\Scripts\python.exe tools\pixel_compare.py tests\reference\player_demo.png out.png
```

No differences are expected beyond antialiasing, although the displayed time may differ by a second. When
checking Win+D with `WindowFromPoint`, use **physical** pixels (`GetWindowRect`); Qt geometry is logical.
The executable starts more slowly than the Python version, so use `--fullscreen-shot` with
`--delay 6000` for a live picture.

## Not tested

Several monitors with different scales, players other than Spotify, and installing Python through winget on
a clean computer.
