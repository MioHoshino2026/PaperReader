$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:TEMP = Join-Path $PSScriptRoot 'build\temp'
$env:TMP = $env:TEMP
$env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\pyinstaller-cache'
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
& '.\.buildenv\Scripts\python.exe' -m PyInstaller --noconfirm --distpath build\dist --workpath build\pyinstaller PaperReader.spec
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
Copy-Item -LiteralPath 'build\dist\PaperReader.exe' -Destination 'PaperReader.exe' -Force
Write-Output 'PaperReader.exe is ready in the current folder.'
