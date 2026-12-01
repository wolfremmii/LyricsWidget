# Установка LyricsWidget: Python (если нет) -> .venv -> зависимости.
# Запускается из Start.bat при первом запуске или после изменения requirements.txt.
# Файл в UTF-8 с BOM, иначе Windows PowerShell 5.1 испортит русский текст.
# не 'Stop': в PowerShell 5.1 любое предупреждение pip в stderr стало бы фатальной ошибкой.
# Успех внешних команд проверяем по $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'LyricsWidget - установка'

function Say([string]$text, [string]$color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Test-Python([string]$exe, [string[]]$pre = @()) {
    # Возвращает путь к python.exe, если это Python 3.10+, иначе $null.
    try {
        $out = & $exe @pre -c "import sys; print('%d.%d|%s' % (sys.version_info[0], sys.version_info[1], sys.executable))" 2>$null
    } catch { return $null }
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    $ver, $path = ($out | Select-Object -Last 1).Trim().Split('|', 2)
    $major, $minor = $ver.Split('.') | ForEach-Object { [int]$_ }
    if ($major -eq 3 -and $minor -ge 10) { return $path }
    Say "  Найден Python $ver - слишком старый (нужен 3.10 или новее)." 'DarkYellow'
    return $null
}

function Find-Python {
    $cands = @(
        @{ exe = 'py'; pre = @('-3') },
        @{ exe = 'python'; pre = @() }
    )
    foreach ($c in $cands) {
        if (-not (Get-Command $c.exe -ErrorAction SilentlyContinue)) { continue }
        $p = Test-Python $c.exe $c.pre
        if ($p) { return $p }
    }
    # стандартные места установки «для текущего пользователя»
    $dirs = @("$env:LOCALAPPDATA\Programs\Python", "$env:LOCALAPPDATA\Python")
    foreach ($d in $dirs) {
        if (-not (Test-Path $d)) { continue }
        $found = Get-ChildItem -Path $d -Filter python.exe -Recurse -Depth 2 -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending
        foreach ($f in $found) {
            $p = Test-Python $f.FullName
            if ($p) { return $p }
        }
    }
    return $null
}

Say ''
Say '=== LyricsWidget: первая настройка ===' 'Cyan'
Say ''

# --- 1. Python ---
Say '[1/3] Ищу Python...'
$py = Find-Python
if (-not $py) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say '  Python не найден. Ставлю Python 3.13 через winget (только для текущего пользователя)...' 'Yellow'
        & winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $py = Find-Python
    }
    if (-not $py) {
        Say ''
        Say 'Не получилось найти или поставить Python автоматически.' 'Red'
        Say 'Поставь Python 3.10+ с python.org (в установщике отметь "Add python.exe to PATH"),'
        Say 'потом снова запусти Start.bat. Сейчас открою страницу загрузки.'
        Start-Process 'https://www.python.org/downloads/windows/'
        exit 1
    }
}
Say "  Python: $py" 'Green'

# --- 2. Окружение .venv ---
Say '[2/3] Готовлю окружение .venv...'
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ok = $false
if (Test-Path $venvPy) {
    & $venvPy -c "import sys" 2>$null
    $ok = ($LASTEXITCODE -eq 0)
    if (-not $ok) {
        Say '  Старое окружение не работает (видимо, Python обновили) - пересоздаю.' 'DarkYellow'
        Remove-Item -Recurse -Force (Join-Path $PSScriptRoot '.venv')
    }
}
if (-not $ok) {
    & $py -m venv .venv
    if ($LASTEXITCODE -ne 0) { Say 'Не удалось создать .venv' 'Red'; exit 1 }
}
Say '  Готово.' 'Green'

# --- 3. Зависимости ---
Say '[3/3] Ставлю зависимости (PySide6 и winrt, около 90 МБ; это один раз)...'
& $venvPy -m pip install --disable-pip-version-check -q --upgrade pip
& $venvPy -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Say ''
    Say 'Не удалось поставить зависимости. Проверь интернет и запусти Start.bat ещё раз.' 'Red'
    exit 1
}
# метка «установлено»: копия requirements.txt; Start.bat сравнивает её с текущей
Copy-Item -Force requirements.txt (Join-Path $PSScriptRoot '.venv\installed-requirements.txt')

Say ''
Say 'Всё готово, запускаю виджет. Это окно закроется само.' 'Green'
Start-Sleep -Seconds 2
exit 0
