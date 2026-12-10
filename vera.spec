# -*- mode: python ; coding: utf-8 -*-
"""
V.E.R.A — Bağımsız PyInstaller Spec (Windows)
"""

from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    ['run_vorion_chat.py'],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        ('assets', 'assets'),
    ],
    hiddenimports=[
        'PIL._tkinter_finder',
        'psutil',
        'requests',
        'pyaudio',
        'google.genai',
        'google.genai.types',
        'websockets',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VERA',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ROOT / 'assets' / 'vorion_chat_logo.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='VERA',
)
