# LyricsWidget

A desktop widget for Windows that shows what is playing and displays time-synced lyrics, even for
tracks that have no lyrics in the player itself.

![Platform: Windows 10 and 11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Qt: PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

<p align="center">
  <img src="assets/screenshots/player.png" width="420" alt="Player card with cover art, progress bar and playback buttons">
  <img src="assets/screenshots/lyrics.png" width="420" alt="Time-synced lyrics with the current line highlighted">
</p>

## Contents

- [Features](#features)
- [Installation](#installation)
- [Usage](#usage)
- [Settings](#settings)
- [Device Battery widget](#device-battery-widget)
- [Privacy](#privacy)
- [Troubleshooting](#troubleshooting)
- [Uninstalling](#uninstalling)
- [Development](#development)
- [License](#license)

## Features

- **Works with any player.** Tracks come from the Windows system media controls: Spotify, YouTube and
  other sites in a browser, and any other player that appears in the Windows volume flyout.
- **Synced lyrics** from [LRCLIB](https://lrclib.net), an open lyrics database. The current line is
  highlighted, the text scrolls smoothly, and lyrics are cached on disk.
- **Correct lyrics under your control.** Choose another version from LRCLIB or edit the text and
  timing yourself.
- **On the desktop or on top of windows.** By default the widget stays on the desktop below other
  windows and remains visible after Win+D.
- **Compact mode.** The widget collapses into a small translucent bar and expands on hover or click.
- **Full-screen mode** with a blurred cover in the background. Click a line to seek to it.
- **Idle screen** with a clock, the date, the weather and the last played track.
- **High-quality cover art** from iTunes and Deezer, used only when it matches the player's image.
- **Three styles,** chosen separately for the widget and for full screen: standard, cover color and dark
  with green.
- **Customizable.** Size, colors, corner radius, opacity and font can be edited directly on screen.
- **English and Russian interface**, selected automatically from the Windows language.

<p align="center">
  <img src="assets/screenshots/fullscreen.png" width="860" alt="Full-screen mode with large synced lyrics">
</p>
<p align="center">
  <img src="assets/screenshots/idle.png" width="420" alt="Idle screen with a clock, weather and the last played track">
  <img src="assets/screenshots/compact.png" width="420" alt="Compact bar">
</p>

### Styles

The style is set in the settings (**Now Playing** → **Appearance**) or in the right-click menu. Custom colors
apply to the standard style of the widget.

<p align="center">
  <img src="assets/screenshots/style-cover.png" width="420" alt="Cover color style: the card takes its color from the cover">
  <img src="assets/screenshots/style-green.png" width="420" alt="Dark and green style">
</p>
<p align="center">
  <img src="assets/screenshots/fullscreen-cover.png" width="860" alt="Full-screen mode in the cover color style: large lyrics and a bar with the controls">
</p>

## Installation

Windows 10 or 11 is required. An internet connection is needed for lyrics, cover art and weather.

### Prebuilt application

1. Download `LyricsWidget-<version>-win64.zip` from the [Releases](../../releases) page and extract the
   `LyricsWidget` folder, for example to `%LOCALAPPDATA%\Programs`.
2. Run `LyricsWidget.exe`. Python is not required. On the first run the application enables starting
   with Windows and creates shortcuts in the Start menu and on the desktop.

The executable is not code-signed, so Windows SmartScreen may show a warning. To continue, select
**More info** → **Run anyway**.

To update, exit the widget (right-click → **Exit**) and replace the folder with the new version.
Settings are stored separately and are preserved.

### From source

1. Clone the repository or download it with **Code** → **Download ZIP**.
2. Run `Start.bat`. On the first run it finds Python 3.10 or newer (or installs it with winget when
   available), creates a `.venv` environment, and installs the dependencies.

Use the same `Start.bat` or the created shortcuts for later launches. If the widget is already running,
launching it again opens the settings.

## Usage

| Action | Result |
|---|---|
| Click the card or the note in its corner | Switch between the player and the lyrics |
| ⛶ button on the cover (shown on hover) or double-click the cover | Full-screen mode |
| Drag the widget | Move it; the position is remembered |
| Click the progress bar | Seek, if the player supports it |
| Mouse wheel over the lyrics | Scroll; the view returns to the current line after a few seconds |
| Right-click | Menu: always on top, compact mode, style, size, lyrics offset, editing, settings |
| Click the note in the system tray | Open the settings |

**Full-screen mode:** click a line to seek to it, <kbd>Space</kbd> to pause, <kbd>←</kbd> and
<kbd>→</kbd> for the previous and next track, <kbd>Esc</kbd> to exit.

**Edit mode:** right-click → **Edit…**, then drag the widget or pull its ↘ corner. A panel with colors
and sizes opens next to it. Select **Done** or press <kbd>Esc</kbd> to finish.

## Settings

<p align="center">
  <img src="assets/screenshots/settings.png" width="640" alt="Settings window">
</p>

Changes are applied immediately.

| Section | Contents |
|---|---|
| Language and startup | Interface language, starting with Windows, shortcuts |
| Player | Preferred player when several are active, high-quality covers |
| Weather | City. The weather is not shown until a city is selected |
| Lyrics | Lyrics cache and its size limit (20 MB by default) |
| Widgets | Add, configure and remove widgets. Each one has its own appearance and behavior |

## Device Battery widget

A second widget shows battery levels as rings, in the style of the iOS battery widget. To add it, open
the settings and select **+** next to **Widgets**, then **Device Battery**. Two layouts are available:
a row with percentages and a 2×2 square.

- **This laptop:** battery level and charging state.
- **Wireless headphones:** separate levels for the left earbud, right earbud and case; a single level
  for over-ear models. Windows does not provide this, so the widget reads the Bluetooth messages that
  headphones broadcast for phones. The headphones must be nearby and either out of the case or in a
  case with the lid open. Supported formats are Apple (AirPods and Beats, in 10% steps) and Google Fast
  Pair (many Sony, JBL, Pixel Buds, Jabra, Bose, Nothing, OnePlus and Xiaomi models).
- **Other Bluetooth devices** whose battery level is known to Windows, while they are connected.

Mice with a USB receiver usually report their battery level only to the manufacturer's software, so
they are not shown.

## Privacy

No account or API key is needed, and the widget collects no analytics. It contacts only these services:

| Service | Data sent | Purpose |
|---|---|---|
| lrclib.net | Track title, artist, album and duration | Lyrics |
| itunes.apple.com, deezer.com | Track title and artist | High-quality covers (can be turned off) |
| open-meteo.com | City name during a search, then its coordinates | Weather |

The location is never detected automatically. Battery data is read locally and is not sent or stored.

Settings, caches, the log and the last played track are stored in `%APPDATA%\LyricsWidget`.

## Troubleshooting

- **The widget does not start or behaves unexpectedly.** Check `%APPDATA%\LyricsWidget\log.txt`. When
  running from source, exit the widget and start `debug.bat` to see errors in a console.
- **"Nothing is playing" while music is on.** Make sure the player appears in the Windows volume
  flyout; the widget gets its tracks from there.
- **The lyrics are wrong.** Right-click → **Lyrics** → **Choose another version…** lists every version
  on LRCLIB with its first lines. **Edit manually…** opens the text in Notepad as lines such as
  `[00:16.00] text`, and the widget updates when the file is saved. **Restore automatic choice** undoes
  both.
- **No lyrics were found.** LRCLIB has no lyrics for this track. Add them manually, or contribute them
  to LRCLIB so that everyone can use them.
- **The ▶ button on the idle screen does nothing.** It can launch Spotify only.

## Uninstalling

1. In the settings, turn off **Start with Windows** and remove the shortcuts.
2. Exit the widget.
3. Delete the application folder and `%APPDATA%\LyricsWidget`.

## Development

LyricsWidget is written in Python with PySide6 (Qt). Media sessions are read through the Windows SMTC
API (pywinrt), and the interface is drawn in code. The architecture, command-line flags and design
decisions are described in [DEVELOPMENT.md](DEVELOPMENT.md); changes are listed in
[CHANGELOG.md](CHANGELOG.md).

Run the checks. Widget windows appear on the screen for a few seconds:

```powershell
.venv\Scripts\python.exe tests\run_all.py
```

Build the executable and a ZIP archive in `dist`:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

## License

Released under the [MIT License](LICENSE). Lyrics are provided by [LRCLIB](https://lrclib.net) and
weather data by [Open-Meteo](https://open-meteo.com). Lyrics and cover art belong to their respective
owners.
