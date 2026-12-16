# -*- mode: python ; coding: utf-8 -*-
import os
import shutil
import sys
from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []

for pkg in ('spotdlextended', 'spotify_scraper'):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

if sys.platform == 'win32':
    sockseek_win = os.path.join('bin', 'sockseek.exe')
    if not os.path.exists(sockseek_win) or os.path.getsize(sockseek_win) < 1_000_000:
        raise FileNotFoundError(
            f"{sockseek_win} missing or appears to be an unpulled Git LFS pointer. Run 'git lfs pull'."
        )
    binaries.append((sockseek_win, '.'))

    ffmpeg_win = os.path.join('bin', 'ffmpeg.exe')
    if not os.path.exists(ffmpeg_win):
        ffmpeg_win = shutil.which('ffmpeg') or ''
    if ffmpeg_win and os.path.exists(ffmpeg_win):
        binaries.append((ffmpeg_win, '.'))
    else:
        print("WARNING: ffmpeg.exe not found in bin/ or PATH; SpotDLextended.exe will require ffmpeg on PATH.")
else:
    for candidate in (os.path.join('bin', 'sockseek'), os.path.expanduser('~/.local/bin/sockseek')):
        if os.path.exists(candidate):
            binaries.append((candidate, '.'))
            break

icon_path = 'icon.ico' if os.path.exists('icon.ico') else None

a = Analysis(
    ['spotdlextended/__main__.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SpotDLextended',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)
