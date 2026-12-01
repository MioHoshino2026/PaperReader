from pathlib import Path

root = Path(SPECPATH)
a = Analysis([str(root / 'src' / 'main.py')], pathex=[str(root / 'src')],
             binaries=[], datas=[], hiddenimports=[], hookspath=[], hooksconfig={},
             runtime_hooks=[], excludes=[], noarchive=False)
# Qt uses Windows ICU. Exclude incompatible Anaconda DLLs before bundling.
a.binaries = [entry for entry in a.binaries
              if Path(entry[0]).name.lower() not in ('icuuc.dll', 'icudt73.dll')]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='PaperReader',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, icon=str(root / 'assets' / 'PaperReader.ico'))
