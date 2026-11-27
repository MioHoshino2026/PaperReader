$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:TEMP = Join-Path $PSScriptRoot 'build\temp'
$env:TMP = $env:TEMP
$env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\pyinstaller-cache'
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
$appIcon = Join-Path $PSScriptRoot 'assets\PaperReader.ico'
& '.\.buildenv\Scripts\python.exe' -m PyInstaller --noconfirm --windowed --onedir --name PaperReader --icon $appIcon --distpath build\dist --workpath build\pyinstaller --specpath build --paths src src\main.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
Copy-Item -LiteralPath 'build\dist\PaperReader\PaperReader.exe' -Destination 'PaperReader.exe' -Force
Copy-Item -LiteralPath 'build\dist\PaperReader\_internal' -Destination '.' -Recurse -Force
# Qt on Windows 11 uses the OS ICU API. Do not ship the incompatible
# same-named ICU library that PyInstaller can discover in Anaconda's PATH.
foreach ($runtimeDir in @('_internal', 'build\dist\PaperReader\_internal')) {
    foreach ($dllName in @('icuuc.dll', 'icudt73.dll')) {
        $dllPath = Join-Path $PSScriptRoot (Join-Path $runtimeDir $dllName)
        if (Test-Path -LiteralPath $dllPath) { Remove-Item -LiteralPath $dllPath -Force }
    }
}
Write-Output 'PaperReader.exe is ready in the current folder.'
