# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys


PROJECT = Path(SPECPATH)
PYTHON_ROOT = Path(sys.base_prefix)
DLL_DIR = PYTHON_ROOT / "DLLs"
TCL_DIR = PYTHON_ROOT / "tcl"

binaries = [
    (str(path), ".")
    for path in (
        DLL_DIR / "_tkinter.pyd",
        DLL_DIR / "select.pyd",
        DLL_DIR / "tcl86t.dll",
        DLL_DIR / "tk86t.dll",
    )
    if path.exists()
]

datas = [(str(PROJECT / "assets"), "assets")]
for source, destination in (
    (PYTHON_ROOT / "Lib" / "tkinter", "tkinter"),
    (TCL_DIR / "tcl8.6", "_tcl_data"),
    (TCL_DIR / "tk8.6", "_tk_data"),
):
    if source.exists():
        datas.append((str(source), destination))

a = Analysis(
    [str(PROJECT / "LED Companion.pyw")],
    pathex=[str(PROJECT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "tkinter",
        "_tkinter",
        "select",
        "winrt.windows.media.control",
        "winrt.windows.storage.streams",
    ],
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
    [],
    exclude_binaries=True,
    name="LED Companion",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT / "assets" / "led-companion.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LED Companion",
)
