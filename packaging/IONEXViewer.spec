# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the portable Windows x64 build."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata


ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"
ASSETS = SRC / "ionex_viewer" / "assets"

datas = [(str(ASSETS), "ionex_viewer/assets")]
datas += collect_data_files("spinifex")
datas += copy_metadata("spinifex")
datas += collect_data_files("PyIRI")
datas += copy_metadata("PyIRI")
datas += copy_metadata("fortranformat")

a = Analysis(
    [str(ROOT / "run_ionex_viewer.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "spinifex.ionospheric.ionex_parser",
        "spinifex.ionospheric.tec_data",
        "unlzw_cython",
        "matplotlib.backends.backend_qtagg",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "pytest",
        "IPython",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtQml",
        "PySide6.QtQuick",
    ],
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
    name="IONEXViewer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ASSETS / "ionex.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)
