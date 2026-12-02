# Сборка LyricsWidget.exe: .\build.ps1  (нужно окружение .venv — его создаёт Start.bat)
# Результат: dist\LyricsWidget\LyricsWidget.exe и архив dist\LyricsWidget-<версия>-win64.zip
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Host 'Сначала запусти Start.bat — он создаст окружение .venv' -ForegroundColor Red; exit 1 }

& $py -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host 'Не удалось поставить зависимости' -ForegroundColor Red; exit 1 }

& $py -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging\LyricsWidget.spec
if ($LASTEXITCODE -ne 0) { Write-Host 'Сборка не удалась' -ForegroundColor Red; exit 1 }

$ver = (Select-String -Path lw\common.py -Pattern 'VERSION = "([\d.]+)"').Matches[0].Groups[1].Value
$zip = "dist\LyricsWidget-$ver-win64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\LyricsWidget -DestinationPath $zip
$size = [math]::Round((Get-ChildItem dist\LyricsWidget -Recurse | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "Готово: dist\LyricsWidget\LyricsWidget.exe ($size МБ в папке), архив $zip" -ForegroundColor Green
