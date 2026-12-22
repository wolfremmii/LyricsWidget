"""Russian translation. Keys are the English strings used in the code."""

NAME = "Русский"

WEEKDAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
          "октября", "ноября", "декабря")
DATE_FORMAT = "{weekday}, {day} {month}"

# words matched in track metadata and device names, whatever the interface language is
WORD_RADIO = "радио"
WORD_AND = "и"
WORD_HEADPHONES = "наушник"

STRINGS = {
    # common
    "Settings": "Настройки",
    "Settings…": "Настройки…",
    "Exit": "Выход",
    "Cancel": "Отмена",
    "Delete": "Удалить",
    "Done": "Готово",
    "Untitled": "Без названия",
    " s": " с",
    "⛶  Full screen": "⛶  Во весь экран",
    "✓  Done: leave edit mode": "✓  Готово — выйти из редактирования",

    # startup messages
    "This widget only works on Windows.\nUse the --demo flag for a preview.":
        "Этот виджет работает только в Windows.\nДля предпросмотра запусти с флагом --demo.",
    "Download the application again.": "Скачай программу заново.",
    "Run Start.bat.": "Запусти Start.bat.",
    "Windows Media components (winrt) were not found.": "Не найдены компоненты Windows Media (winrt).",
    "The widget is running and will start with Windows.\n"
    "Shortcuts are in the Start menu and on the desktop. To open settings, click the note in the tray.":
        "Виджет запущен и будет стартовать вместе с Windows.\n"
        "Ярлыки — в «Пуске» и на рабочем столе. Настройки — клик по ноте в трее.",
    "“Now playing” widget with song lyrics": "Виджет «сейчас играет» с текстом песен",

    # tray menu
    "✎  Edit widget": "✎  Редактировать виджет",
    "✎  Edit": "✎  Редактировать",
    "Show widgets": "Показать виджеты",
    "Hide widgets": "Спрятать виджеты",

    # widget menu and common widget settings
    "Always on top": "Поверх всех окон",
    "✎  Edit…": "✎  Редактировать…",
    "Hide widget": "Скрыть виджет",
    "General": "Основное",
    "Widget": "Виджет",
    "Show widget": "Показывать виджет",
    "Name": "Название",
    "Placement": "Где показывать",
    "on the desktop": "на рабочем столе",
    "on top of all windows": "поверх всех окон",
    "Size and position": "Размер и место",
    "On the desktop": "На рабочем столе",
    "Size on the desktop": "Размер на рабочем столе",
    "On top of windows": "Поверх окон",
    "Size on top of windows": "Размер поверх окон",
    "100% is the standard size. The two sizes can differ: for example, a large widget on the desktop "
    "and a small one on top of windows while you work.":
        "100% — стандартный размер. Размеры можно сделать разными: например, большой виджет "
        "на рабочем столе и маленький поверх окон во время работы.",
    "Move back to the top right corner": "Вернуть в правый верхний угол",
    "Removal": "Удаление",
    "Delete this widget": "Удалить этот виджет",

    # settings fields
    "   · default": "   · по умолчанию",
    "Color: {name}": "Цвет: {name}",
    "(unknown field {kind})": "(неизвестное поле {kind})",

    # edit panel
    "✎  Editing": "✎  Редактирование",
    "Drag the widget with the mouse; pull the ↘ corner to change its size for the current placement. "
    "Click the note to preview the lyrics.":
        "Перетаскивай виджет мышью, тяни за уголок ↘ — меняется размер "
        "для текущего режима. Клик по ноте — посмотреть текст песни.",

    # “now playing” widget
    "Now Playing": "Сейчас играет",
    "Appearance": "Вид",
    "Style": "Стиль",
    "Player and lyrics": "Плеер и текст",
    "Full screen": "Полный экран",
    "Full-screen style": "Стиль полного экрана",
    "standard": "стандартный",
    "cover color": "цвет обложки",
    "dark and green": "тёмный с зелёным",
    "Dark gray card with a blue-gray progress bar. You can change the colors below.":
        "Тёмно-серая карточка с серо-голубой полосой прогресса. Цвета можно изменить ниже.",
    "The card takes the main color of the cover, so it changes with every song. In the lyrics the current "
    "line is white and the next ones are dark.":
        "Карточка окрашивается в главный цвет обложки и меняется с каждой песней. В тексте песни "
        "текущая строка белая, следующие — тёмные.",
    "Almost black card with a green progress bar, the same for every song. In the lyrics the current line "
    "is green and the others are gray.":
        "Почти чёрная карточка с зелёной полосой прогресса, одинаковая для всех песен. В тексте песни "
        "текущая строка зелёная, остальные серые.",
    "The background is a blurred cover. The cover and the buttons are on the left, the lyrics are on the "
    "right.":
        "Фон — размытая обложка. Слева обложка и кнопки, справа текст песни.",
    "The whole screen takes the color of the cover, and large lyrics fill almost all of it. A small cover, "
    "the title and the buttons are at the bottom.":
        "Весь экран в цвет обложки, почти всё место занимает крупный текст песни. Внизу маленькая "
        "обложка, название и кнопки.",
    "Black background with a large cover on the left and the lyrics on the right. The title, the buttons and "
    "a green progress bar are at the bottom.":
        "Чёрный фон, слева большая обложка, справа текст песни. Внизу название, кнопки и зелёная "
        "полоса прогресса.",
    "Colors of the standard style": "Цвета стандартного стиля",
    "Background": "Фон",
    "Accent": "Акцент",
    "progress bar, current lyrics line, repeat button": "прогресс, текущая строка текста, кнопка повтора",
    "Text": "Текст",
    "title and buttons; the artist, time and lyrics lines use shades of this color":
        "название и кнопки; исполнитель, время и строки текста — оттенки этого цвета",
    "Reset colors": "Сбросить цвета",
    "Shape and font": "Форма и шрифт",
    "Corner radius": "Скругление углов",
    "Background opacity": "Непрозрачность фона",
    "Font": "Шрифт",
    "Small weather indicator in the corner of the player": "Маленькая погода в углу плеера",
    "Bluetooth headphones battery in the corner of the player (when connected)":
        "Заряд Bluetooth-наушников в углу плеера (когда подключены)",
    "Compact mode": "Компактный режим",
    "Compact bar": "Полоска",
    "Collapse into a small translucent bar when not in use":
        "Сворачивать в маленькую полупрозрачную полоску, когда не нужен",
    "Expand": "Разворачивать",
    "on hover": "при наведении курсора",
    "on click": "по клику",
    "Bar opacity": "Видимость полоски",
    "Lyrics": "Текст песни",
    "Show at startup": "При запуске показывать",
    "player": "плеер",
    "lyrics": "текст песни",
    "Lyrics offset": "Сдвиг текста",
    "above zero: lines appear earlier; below zero: later":
        "больше нуля — строки появляются раньше, меньше — позже",
    "No access to Windows media controls": "Нет доступа к медиа Windows",
    "see log.txt for details": "подробности в log.txt",
    "Nothing is playing": "Ничего не играет",
    "play music in any player": "включи музыку в любом плеере",
    "Play music in any player": "Включи музыку в любом плеере",
    "Recently played": "Недавно играло",
    "Recently played: {title} — {artist}": "Недавно играло: {title} — {artist}",
    "Searching for lyrics…": "Ищу текст…",
    "Lyrics not found": "Текст не найден",
    "Could not load lyrics": "Не удалось загрузить текст",
    "Instrumental ♪": "Инструментал ♪",
    "Full screen (or double-click the cover)": "Во весь экран (или двойной клик по обложке)",
    "Show lyrics": "Показать текст",
    "Show player": "Показать плеер",
    "  (standard)": "  (стандартный)",
    "Lyrics offset: {value} s": "Сдвиг текста: {value} с",
    "Lyrics 0.25 s earlier": "Текст раньше на 0.25 с",
    "Lyrics 0.25 s later": "Текст позже на 0.25 с",
    "Reset": "Сбросить",
    "Choose another version…": "Другой вариант текста…",
    "Edit manually…": "Редактировать вручную…",
    "Restore automatic choice": "Вернуть автоматический",
    "Reload": "Перезагрузить",
    "{app}: full screen": "{app} — во весь экран",

    # battery widget
    "Device Battery": "Заряд устройств",
    "Devices": "Устройства",
    "What to show": "Что показывать",
    "This laptop": "Этот ноутбук",
    "Wireless headphones: left, right and case (when out of the case or with the lid open)":
        "Беспроводные наушники: левый, правый и кейс (когда вынуты из кейса или крышка открыта)",
    "AirPods and Beats, plus headphones with Google Fast Pair (Sony, JBL, Pixel Buds, Jabra, Bose, Nothing "
    "and others). They do not have to be connected to the computer but must be nearby. AirPods report the "
    "battery level in 10% steps.":
        "AirPods и Beats, а также наушники с Google Fast Pair (Sony, JBL, Pixel Buds, Jabra, Bose, "
        "Nothing и др.). Подключать их к компьютеру не обязательно, но они должны быть рядом. "
        "У AirPods заряд виден шагом 10 %.",
    "Other Bluetooth devices whose battery level Windows knows (headphones, mouse, keyboard)":
        "Другие Bluetooth-устройства, заряд которых знает Windows (наушники, мышь, клавиатура)",
    "Layout": "Форма",
    "row with percentages": "в ряд с процентами",
    "2×2 square": "квадрат 2×2",
    "Row with percentages": "В ряд с процентами",
    "2×2 Square": "Квадрат 2×2",
    "Headphones": "Наушники",
    "Beats headphones": "Наушники Beats",
    "Device": "Устройство",
    "left": "левый",
    "right": "правый",
    "case": "кейс",
    "No devices with a\nknown battery level": "Нет устройств\nс известным зарядом",
    "{device}: {level}% (charging)": "{device}: {level}% — заряжается",

    # lyrics dialog
    "{app}: lyrics": "{app} — текст песни",
    "Searching lrclib.net…": "Ищу варианты на lrclib.net…",
    "✎  Edit manually…": "✎  Редактировать вручную…",
    "Open the lyrics in Notepad to correct the words and line timing":
        "Открыть текст в Блокноте: можно исправить слова и время строк",
    "Use these lyrics": "Выбрать этот текст",
    "Could not reach lrclib.net (no internet connection?): {error}":
        "Не получилось связаться с lrclib.net (нет интернета?): {error}",
    "lrclib.net has no other versions. You can write the lyrics yourself with “Edit manually”.":
        "На lrclib.net нет других вариантов. Можно написать текст самому — «Редактировать вручную».",
    "Versions found: {count}. Choose the one whose first lines match the song (double-click to select it at once).":
        "Вариантов: {count}. Выбери тот, где первые строки совпадают с песней (двойной клик — сразу выбрать).",
    "  Your own lyrics from Notepad are shown now.": "  Сейчас показан твой текст из Блокнота.",
    "timed lines: {count}": "{count} строк с таймингом",
    "lines without timing: {count}": "{count} строк без тайминга",
    "instrumental": "инструментал",
    " · lyrics start at {time}": " · текст с {time}",
    " · album “{album}”": " · альбом «{album}»",
    "✓ current  ": "✓ сейчас  ",
    "{mark}“{track}” — {artist}{album}{duration}": "{mark}«{track}» — {artist}{album}{duration}",
    "“{preview}”": "«{preview}»",

    # settings window
    "{app}: settings": "{app} — настройки",
    "version {version}": "версия {version}",
    "Settings and log folder": "Папка с настройками и логом",
    "Add a widget": "Добавить виджет",
    "Widgets": "Виджеты",
    "  · hidden": "  · скрыт",
    "Language and startup": "Язык и запуск",
    "Interface language, starting with Windows and shortcuts": "Язык интерфейса, автозапуск и ярлыки",
    "Player": "Плеер",
    "Which player to show, and cover art": "Какой плеер показывать и обложки",
    "Weather": "Погода",
    "For the idle screen and the corner of the player": "Для экрана «ничего не играет» и угла плеера",
    "Cache of lyrics from lrclib.net": "Кеш текстов с lrclib.net",
    "Language": "Язык",
    "Interface language": "Язык интерфейса",
    "Same as Windows": "Как в Windows",
    "Startup": "Автозапуск",
    "Start with Windows": "Запускать вместе с Windows",
    "Shortcuts": "Ярлыки",
    "Create shortcuts": "Создать ярлыки",
    "Remove": "Убрать",
    "Preferred player": "Предпочитаемый плеер",
    "nothing": "ничего",
    "If several applications are playing, the widget shows this one. Found now: {found}.":
        "Если музыка играет в нескольких программах, виджет покажет эту. Сейчас найдено: {found}.",
    "Cover art": "Обложки",
    "High-quality covers": "Обложки в высоком качестве",
    "Windows provides small covers (300×300) that look blurry in full screen. The widget looks for the same "
    "cover in iTunes and Deezer (by title and artist) and uses it only if it matches the image from the "
    "player. Covers are stored on disk (up to {size} MB).":
        "Windows отдаёт обложки маленькими (300×300), во весь экран это мыльно. Виджет "
        "ищет ту же обложку в iTunes и Deezer (по названию и исполнителю) и берёт её, "
        "только если она совпадает с картинкой из плеера. Найденные хранятся на диске "
        "(до {size} МБ).",
    "Show weather": "Показывать погоду",
    "City": "Город",
    "for example, London": "например, Москва",
    "Find": "Найти",
    "Lyrics cache": "Кеш текстов",
    "Clear": "Очистить",
    "unlimited": "без ограничения",
    "{size} MB  (≈{songs} songs)": "{size} МБ  (≈{songs} песен)",
    "{size} MB": "{size} МБ",
    "Limit": "Ограничение",
    "Lyrics come from lrclib.net and are saved to disk so they are not downloaded again. When the cache "
    "exceeds the limit, the lyrics of the songs played least recently are removed.":
        "Тексты берутся с lrclib.net и сохраняются на диск, чтобы не скачивать заново. "
        "Когда кеш больше ограничения, удаляются тексты песен, которые дольше всех не играли.",
    "Could not change the startup setting:\n{error}": "Не получилось изменить автозапуск:\n{error}",
    "Shortcuts exist in the Start menu and on the desktop.": "Ярлыки есть в «Пуске» и на рабочем столе.",
    "There are no shortcuts.": "Ярлыков нет.",
    "Could not create shortcuts. See log.txt for details.": "Не получилось создать ярлыки. Подробности в log.txt.",
    "No city selected, so the weather is not shown. Weather data: open-meteo.com.":
        "Город не выбран — погода не показывается. Данные о погоде: open-meteo.com.",
    ", now {temp}": ", сейчас {temp}",
    "Selected: {place}{now}. The weather is updated every 15 minutes (open-meteo.com).":
        "Выбран: {place}{now}. Погода обновляется раз в 15 минут (open-meteo.com).",
    "Could not find the city (no internet connection?):\n{error}":
        "Не получилось найти город (нет интернета?):\n{error}",
    "“{name}” was not found. Try a different spelling.": "«{name}» не найден. Попробуй написать иначе.",
    " Not the right one? Choose from the list above.": " Если не тот — выбери в списке выше.",
    "Songs: {count}, {size} MB used": "Песен: {count}, занято {size} МБ",
    "Songs: {count}, {size} KB used": "Песен: {count}, занято {size} КБ",
    "✎  Edit on screen": "✎  Редактировать на экране",
    "“{title}” widget": "Виджет «{title}»",
    "Delete the “{name}” widget?": "Удалить виджет «{name}»?",
    "Its settings will be lost. To simply remove it from the screen, turn off “Show widget”.":
        "Его настройки пропадут. Если нужно просто убрать с экрана — выключи «Показывать виджет».",
}
