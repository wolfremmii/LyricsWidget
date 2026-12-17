# Builds LyricsWidget.exe: .\build.ps1  (requires the .venv environment created by Start.bat)
# Output: dist\LyricsWidget\LyricsWidget.exe and the archive dist\LyricsWidget-<version>-win64.zip
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Host 'Run Start.bat first: it creates the .venv environment' -ForegroundColor Red; exit 1 }

& $py -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host 'Could not install the dependencies' -ForegroundColor Red; exit 1 }

& $py -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging\LyricsWidget.spec
if ($LASTEXITCODE -ne 0) { Write-Host 'Build failed' -ForegroundColor Red; exit 1 }

$ver = (Select-String -Path lw\common.py -Pattern 'VERSION = "([\d.]+)"').Matches[0].Groups[1].Value
$zip = "dist\LyricsWidget-$ver-win64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\LyricsWidget -DestinationPath $zip
$size = [math]::Round((Get-ChildItem dist\LyricsWidget -Recurse | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "Done: dist\LyricsWidget\LyricsWidget.exe ($size MB in the folder), archive $zip" -ForegroundColor Green
