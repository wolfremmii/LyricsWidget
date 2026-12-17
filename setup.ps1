# LyricsWidget setup: Python (if missing) -> .venv -> dependencies.
# Started by Start.bat on the first run or after requirements.txt changes.
# Saved as UTF-8 with BOM: Windows PowerShell 5.1 misreads non-ASCII text without it.
# Not 'Stop': in PowerShell 5.1 any pip warning on stderr would become a fatal error.
# External commands are checked through $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'LyricsWidget - setup'

function Say([string]$text, [string]$color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Test-Python([string]$exe, [string[]]$pre = @()) {
    # Returns the path to python.exe if it is Python 3.10+, otherwise $null.
    try {
        $out = & $exe @pre -c "import sys; print('%d.%d|%s' % (sys.version_info[0], sys.version_info[1], sys.executable))" 2>$null
    } catch { return $null }
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    $ver, $path = ($out | Select-Object -Last 1).Trim().Split('|', 2)
    $major, $minor = $ver.Split('.') | ForEach-Object { [int]$_ }
    if ($major -eq 3 -and $minor -ge 10) { return $path }
    Say "  Found Python $ver, which is too old (3.10 or newer is required)." 'DarkYellow'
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
    # standard per-user installation folders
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
Say '=== LyricsWidget: first-time setup ===' 'Cyan'
Say ''

# --- 1. Python ---
Say '[1/3] Looking for Python...'
$py = Find-Python
if (-not $py) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say '  Python was not found. Installing Python 3.13 with winget (current user only)...' 'Yellow'
        & winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $py = Find-Python
    }
    if (-not $py) {
        Say ''
        Say 'Python could not be found or installed automatically.' 'Red'
        Say 'Install Python 3.10+ from python.org (select "Add python.exe to PATH" in the installer),'
        Say 'then run Start.bat again. The download page will open now.'
        Start-Process 'https://www.python.org/downloads/windows/'
        exit 1
    }
}
Say "  Python: $py" 'Green'

# --- 2. The .venv environment ---
Say '[2/3] Preparing the .venv environment...'
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ok = $false
if (Test-Path $venvPy) {
    & $venvPy -c "import sys" 2>$null
    $ok = ($LASTEXITCODE -eq 0)
    if (-not $ok) {
        Say '  The old environment does not work (Python was probably updated); recreating it.' 'DarkYellow'
        Remove-Item -Recurse -Force (Join-Path $PSScriptRoot '.venv')
    }
}
if (-not $ok) {
    & $py -m venv .venv
    if ($LASTEXITCODE -ne 0) { Say 'Could not create .venv' 'Red'; exit 1 }
}
Say '  Done.' 'Green'

# --- 3. Dependencies ---
Say '[3/3] Installing dependencies (PySide6 and winrt, about 90 MB, only once)...'
& $venvPy -m pip install --disable-pip-version-check -q --upgrade pip
& $venvPy -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Say ''
    Say 'Could not install the dependencies. Check the internet connection and run Start.bat again.' 'Red'
    exit 1
}
# "installed" marker: a copy of requirements.txt that Start.bat compares with the current one
Copy-Item -Force requirements.txt (Join-Path $PSScriptRoot '.venv\installed-requirements.txt')

Say ''
Say 'Setup is complete, starting the widget. This window will close by itself.' 'Green'
Start-Sleep -Seconds 2
exit 0
