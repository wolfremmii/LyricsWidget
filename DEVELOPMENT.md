# LyricsWidget — заметки для разработки

Пользовательское описание — в `README.md`. Здесь — как всё устроено и как проверять.

## Что это
Виджеты для рабочего стола Windows. Основной — «Сейчас играет»: тёмная карточка с обложкой,
названием, прогрессом и кнопками (повтор/назад/пауза/вперёд); по клику — синхронизированный
текст песни. Трек берётся из Windows SMTC (любой плеер из всплывашки громкости), текст —
с LRCLIB. Есть компактная полоска, экран «ничего не играет» (часы, погода, последний трек),
полноэкранный режим, режим редактирования и окно настроек под несколько виджетов.

**Стандартный вид карточки** (раскладка, цвета, иконки) проверяется попиксельно с эталоном
`tests/reference/player_demo.png` — менять его осознанно (см. «Проверка»).

## Как устроено
- `Start.bat` → `setup.ps1` (первый запуск: Python, `.venv`, зависимости; метка —
  `.venv\installed-requirements.txt`, копия requirements.txt) → `pythonw widget.py`.
  В .bat только ASCII и CRLF; `setup.ps1` — UTF-8 с BOM. Зависимости: `PySide6-Essentials`
  и модульный pywinrt (`winrt-*`), HTTP — стандартный `urllib`.
- `widget.py` — точка входа, код в пакете `lw/`:
  - `common.py` — пути (`%APPDATA%\LyricsWidget`), лог, конфиг v2 + миграция с v1;
  - `lyrics.py` — LRCLIB + кеш; `media.py` — `MediaWorker` (SMTC, свой поток и asyncio,
    winrt только в нём) и `DemoWorker` (выдуманный трек и текст для снимков);
  - `weather.py` — Open-Meteo (геокодер + текущая погода), раз в 15 мин;
  - `draw.py` — стандартная тема, `Palette` (цвета из конфига; при None — константы темы
    один в один), иконки путями (без иконочных шрифтов), значки погоды, иконка приложения
    (`make_icon_image` — QImage, можно в фоновом потоке) и `.ico`, обрезка обложки Spotify;
  - `fields.py` — поля настроек по описанию (общее для окна настроек и панели редактирования);
  - `editor.py` — панель режима редактирования (ходит за виджетом, поля из `EDIT_KEYS`);
  - `fullscreen.py` — полноэкранный режим;
  - `system.py` — автозапуск (HKCU Run), ярлыки (WScript.Shell через PowerShell), тёмный
    заголовок окна, определение «рабочий стол на переднем плане»;
  - `widgets/` — реестр `WIDGET_TYPES`; `base.py` (слой, масштаб, перетаскивание, меню,
    режим редактирования, общие поля) и `now_playing.py` (карточка, текст, полоска, экран
    «ничего не играет»);
  - `manager.py` — один воркер на все виджеты, окна по конфигу, трей, `QLocalServer`
    (повторный запуск открывает настройки), первый запуск (автозапуск + ярлыки + уведомление),
    последний трек, погода, полный экран;
  - `settings.py` — окно настроек: слева разделы (`SECTIONS`: startup/player/weather/lyrics,
    страницы `_sec_*`) и виджеты с «+»; страница виджета — вкладки и карточки по `FIELDS`
    (разметка `{"section": ..., "tab": ...}`, `fields.split_tabs/build_cards`; kind:
    text/bool(переключатель `Switch`)/choice/slider/seconds/font/color/action, `enabled_if`,
    `fallback`, `panel_label` — подпись на панели редактирования).
- Новый тип виджета: класс от `BaseWidget` (TYPE, TITLE, DEFAULTS, FIELDS, EDIT_KEYS,
  BASE_W/H, методы on_state/on_cover/on_lyrics/on_weather/on_idle) + запись в `WIDGET_TYPES`.
- Изменения настроек: `Manager.set_value(wid, key, value, source)` → `widget.apply_config(key)`
  → `notify()` (сохранить + обновить окно настроек и панель, кроме `source`).
- Конфиг: `{"version": 2, "general": {preferred_app, first_run_done, cache_limit_mb,
  weather_enabled, weather_place, weather_lat, weather_lon}, "widgets": [{id, type, name,
  enabled, x, y, size, size_top, layer, ...поля типа}]}`. Поля now_playing: font_family,
  bg_opacity, corner_radius, color_bg/text/accent (None — стандартная тема), lyrics_offset_ms,
  start_in_lyrics, compact, compact_expand, compact_opacity, weather_in_player.
- Размер: `k = base_scale × size` (или `size_top` в слое «поверх окон»; None → как `size`),
  `base_scale = 1 / масштаб экрана Windows` (0.5…1.0): `size = 1.0` — физически 492×232
  на любом экране. `k` не больше, чем влезает на экран.
- Слой: `desktop` — `WindowDoesNotAcceptFocus`, «внизу» держим сами: `nativeEvent` подменяет
  `hwndInsertAfter = HWND_BOTTOM` в `WM_WINDOWPOSCHANGING`. **Не** `WindowStaysOnBottomHint`:
  с ним Qt всегда прижимает окно вниз, и после Win+D его закрывает слой рабочего стола
  (`WorkerW`). Win+D: `Manager._watch_desktop` раз в 150 мс смотрит, не рабочий ли стол на
  переднем плане, и тогда `raise_above_desktop` ставит виджет сразу над ним (не выше
  остальных окон). `top` — `WindowStaysOnTopHint`; после смены флагов `_sync_z_order()`
  явно вызывает `SetWindowPos`, иначе TOPMOST на лету не меняется.
- Границы экрана: виджет всегда целиком в рабочей области (`clamp_into` при перетаскивании,
  уголок не растит за край, `card_rect` прижимает сохранённую позицию,
  `Manager._relayout_all` при смене экранов/разрешения/панели задач).
- Режим редактирования: `Manager.edit_widget/stop_editing`; виджет на это время «поверх»,
  рамка + уголок (`paint_edit_overlay`, `_grip_drag`), кнопки карточки не нажимаются.
- Текст песни: 19 px; прокрутка «пружиной» (`spring_step`, без перелёта, шаг ≤ 1/30 с),
  подсветка `step_emphasis` (~0.3 с): цвет перетекает в акцент, строка растёт на 4 %,
  жирность — обводкой векторного контура (`text_path` + `strokePath`), а не сменой шрифта
  (иначе обычный и жирный текст двоятся). Таймер просыпается к смене строки (`_ms_to_next_line`).
- Компактный режим: полоска 300×48, прижата к углу карточки, ближнему к краю экрана;
  раскрытие при наведении (180 мс) или по клику, сворачивание через 650 мс.
- Экран «ничего не играет» (нет сессии SMTC): часы, дата (`ru_date`), погода, «Недавно
  играло» (`last_track.json`, `last_cover.img` в данных приложения) и ▶ — только для Spotify
  (`os.startfile("spotify:")`, затем при появлении сессии на паузе один раз `toggle`).
- Полный экран (`FullscreenView`): получает те же данные через `Manager._views()`; виджеты на
  это время спрятаны. Открывается кнопкой ⛶ на обложке (видна только при наведении —
  `full_btn_alpha`), двойным кликом по обложке, из меню и трея. Фон — обложка, ужатая до
  10×10 и растянутая, + затемнение; фон, обложка и строки — готовые QPixmap, при прокрутке
  перерисовывается только колонка текста, `Qt.PreciseTimer` (кадр ≈6 мс, ровные 60 к/с).
  Клик по строке — перемотка к ней.
- Автовыбор текста (`fetch_lrclib`/`_pick`): берём только тот же трек — `_same_song`
  (название без «(feat.…)»/«[…]»/« - …» и без диакритики совпадает, исполнитель пересекается),
  длительность — подсказка, а не фильтр; `get` сначала с длительностью, потом без. Причина:
  Spotify сообщает новое название раньше новой длительности, и с длительностью прошлого трека
  находилась чужая песня того же исполнителя («girls» → «giving girls cocaine»). Ещё
  `MediaWorker._lyrics_job` ждёт до 3 с смены длительности (`_stale_duration`), а кеш с
  длительностью, отличной больше чем на 15 с, перезапрашивается (самоисправление).
- Свой текст и выбор варианта: меню «Текст песни» → «Другой вариант текста…»
  (`lyrics_dialog.LyricsDialog`, `lyrics.search_variants` — все варианты без повторов, с превью)
  → `pin_variant` (кеш с `"pinned": true`, не перезапрашивается); «Редактировать вручную…» —
  `%APPDATA%\LyricsWidget\lyrics\Исполнитель - Название.lrc` в Блокноте, `QFileSystemWatcher`
  в `Manager` перечитывает при сохранении; свой .lrc важнее всего; «Вернуть автоматический» —
  `reset_choice`.
- Кеш текстов: LRU по mtime, `enforce_cache_limit()` после записи и при старте; при наличии
  syncedLyrics plainLyrics не храним. Погода: город задаёт пользователь, по IP не определяем.
- Обложки в высоком качестве (`lw/covers.py`, `general.hires_covers`): после обычной обложки
  `MediaWorker._cover_job` ищет ту же в iTunes Search API (1200×1200) и Deezer (1000×1000),
  сверяя уменьшенные копии 12×12 с картинкой из SMTC (`distance` ≤ 20; замер: та же ≈1,
  чужие и другие издания 40–60). Кеш `%APPDATA%\LyricsWidget\covers`, 40 МБ, «не нашли» —
  `.none` на неделю. `crop_spotify_thumb` трогает только картинки ровно 300×300.
- Заряд наушников (`lw/battery.py`): свойство устройства {104EA319-…} 2 через CfgMgr32
  (≈3 мс) + подключение через WinRT `BluetoothDevice.connection_status` (значение заряда
  Windows помнит и после отключения). Опрос раз в 15 с в `MediaWorker._battery_loop`,
  сигнал `battery_changed` → `on_battery`; в углу плеера слева от погоды, ≤20 % — красноватым.
  Нужны пакеты `winrt-Windows.Devices.Bluetooth/Enumeration` (без них просто нет заряда).
  Демо: `--battery 64`.
- Виджет «Заряд устройств» (`widgets/battery_widget.py`, тип `battery`): кольца как в iOS
  (зелёные, ≤20 % красные, молния — заряжается), формы `row` 492×232 (до 4 колец с %) и `grid`
  232×232. Источники: ноутбук — `system.laptop_power` (GetSystemPowerStatus, раз в 20 с);
  наушники по отдельности — `lw/buds.py` (`BudsWatcher`, активное сканирование
  `BluetoothLEAdvertisementWatcher`): Apple/Beats — данные производителя 0x004C тип 0x07
  (`parse_apple`, шаг 10 %, накладные из `SINGLE` — один заряд), Google Fast Pair — данные службы
  0xFE2C, поле типа 3/4 длиной 3 (`parse_fast_pair`; имени в сообщении нет — берём из ответа на
  сканирование или у подключённых наушников Windows, тогда их общий заряд не дублируем). Берём
  свежие (≤ 40 с) с сигналом ≥ −72 дБм, до 2 наушников; слушаем только пока есть видимый виджет
  с `show_buds` (`Manager._update_buds_watch` → `MediaWorker.set_buds_watch`; старый ключ
  `show_airpods` переносится в `_normalize`). Атрибут силы сигнала — `raw_signal_strength_in_dbm`.
  Остальное — `battery.read_connected` с типом устройства (`kind` по Class of Device / BLE Appearance). Телефоны не показываем
  (пользователь не хочет), мышь с USB-приёмником CompX (VID 3554) заряд стандартно не отдаёт.
  «+» в настройках предлагает тип виджета.
- Эквалайзер в полоске: три столбика (`_paint_eq`, `eq_height` — две синусоиды), уровень
  `eq_level` плавно растёт при воспроизведении и опадает на паузе; таймер 33 мс, пока виден.
- Иконка: `%APPDATA%\LyricsWidget\icon-v2.ico` (номер в имени — против кеша иконок Windows);
  при новой версии ярлыки пересоздаются (`refresh_icon_and_shortcuts`).
- Перерисовка: 16 мс только во время анимации, иначе 100–250 мс (≈1 % CPU в фоне).
- Spotify отдаёт обложку 300×300 с логотипом внизу — вырезается (234×234 в точке 33,0).

## Сборка .exe
- `build.ps1` → PyInstaller по `packaging/LyricsWidget.spec`: сборка папкой (быстрее запуск,
  реже ложные срабатывания антивирусов), `collect_all("winrt")`, без консоли, иконка
  `assets/icon.ico`, сведения о файле с версией из `lw/common.py` (`VERSION`). Итог:
  `dist/LyricsWidget/` (~100 МБ) и `dist/LyricsWidget-<версия>-win64.zip` (~40 МБ).
- В exe `common.FROZEN = True`: `ROOT` — папка exe, автозапуск и ярлыки ведут на сам exe
  (`system.launch_target`). При старте `refresh_icon_and_shortcuts` пересоздаёт ярлыки, если
  они ведут не туда (например, после перехода с Python-версии), `refresh_autostart` — путь.
- Exe запускается чуть дольше Python-версии (первый трек через ~2–3 с): для живого снимка
  exe — `--fullscreen-shot f.png --delay 6000`, а не `--screenshot` (1.5 с).

## Проверка
- **Все проверки разом:** `.venv\Scripts\python.exe tests\run_all.py` (`--no-net` — без lrclib.net):
  сценарии `tests/test_*.py` (слои, редактирование и границы, экраны и настройки, виджет заряда,
  автовыбор текста) + сверка стандартного вида с эталоном. Окна на секунды появляются на
  экране, курсор двигается; настройки пользователя не трогаются (демо/readonly).
  Новые проверки класть сюда же, а не во временную папку.
- Снимки (запуск со снимком ничего не сохраняет и не мешает запущенному виджету):
  `.venv\Scripts\python.exe widget.py --screenshot out.png` (живые данные) или с `--demo`
  (без Windows-медиа). Флаги: `--lyrics`, `--compact`, `--size 2.5`, `--layer top`,
  `--set=color_bg=#e9e4da`, `--edit`, `--panel-shot p.png`, `--idle`, `--weather`
  (`--wcode 61 --temp -4`), `--cover img`, `--fullscreen-shot f.png`,
  `--settings-shot s.png --page N [--tab M]`.
- Стандартный вид: `widget.py --demo --size 1.25 --screenshot out.png`, затем
  `python tools\pixel_compare.py tests\reference\player_demo.png out.png` — отличий быть не
  должно (допуск — сглаживание; время на снимке может отличаться на секунду).
- Win+D проверять через WindowFromPoint в **физических** пикселях (GetWindowRect): геометрия
  Qt — логическая.
- С консолью: `debug.bat` (сначала закрыть работающий виджет).

## Не проверено
Несколько мониторов с разным масштабом, плееры кроме Spotify, установка Python через winget
на чистой машине.

## Идеи
- Новые параметры вида — поля в `FIELDS` и ключи в `EDIT_KEYS`.
- Сборка в один `.exe` (PyInstaller, понадобится `--collect-all winrt`) или переход на C#/.NET.
