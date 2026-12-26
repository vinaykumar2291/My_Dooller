# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for AIAnswerOverlay.
Bundles the matching Anaconda Python 3.11 DLLs, VC++ runtime DLLs, and
Library/bin dependencies (libexpat, OpenSSL, ffi, lzma, bz2, zlib, sqlite3).
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

CONDA_ENV = Path(sys.base_prefix)
CONDA_DLLS = CONDA_ENV / "DLLs"
CONDA_LIB_BIN = CONDA_ENV / "Library" / "bin"

EXTRA_BINARIES = []
for pyd_name in [
    "pyexpat.pyd",
    "_ssl.pyd",
    "_hashlib.pyd",
    "_ctypes.pyd",
    "_bz2.pyd",
    "_lzma.pyd",
    "_sqlite3.pyd",
]:
    src = CONDA_DLLS / pyd_name
    if src.is_file():
        EXTRA_BINARIES.append((str(src), "."))

for lib_dll in [
    "libexpat.dll",
    "expat.dll",
    "libcrypto-3-x64.dll",
    "libssl-3-x64.dll",
    "ffi.dll",
    "ffi-8.dll",
    "ffi-7.dll",
    "liblzma.dll",
    "libbz2.dll",
    "zlib.dll",
    "sqlite3.dll",
]:
    src = CONDA_LIB_BIN / lib_dll
    if src.is_file():
        EXTRA_BINARIES.append((str(src), "."))

for vc_dll in CONDA_ENV.glob("msvcp140*.dll"):
    EXTRA_BINARIES.append((str(vc_dll), "."))
for vc_dll in CONDA_ENV.glob("vcruntime140*.dll"):
    EXTRA_BINARIES.append((str(vc_dll), "."))

for pkg in (
    "winrt.runtime",
    "winrt.windows.foundation",
    "winrt.windows.foundation.collections",
    "winrt.windows.graphics.imaging",
    "winrt.windows.media.ocr",
    "winrt.windows.storage.streams",
):
    try:
        EXTRA_BINARIES.extend(collect_dynamic_libs(pkg))
    except Exception:
        pass

WINRT_HIDDEN_IMPORTS = []
try:
    WINRT_HIDDEN_IMPORTS = [*collect_submodules("winrt"), "winrt._winrt"]
except Exception:
    pass

a = Analysis(
    ["main.py"],
    pathex=[str(CONDA_DLLS), str(CONDA_LIB_BIN), str(CONDA_ENV)],
    binaries=EXTRA_BINARIES,
    datas=[],
    hiddenimports=[
        "PyQt6.QtNetwork",
        "pyexpat",
        "xml",
        "xml.parsers",
        "xml.parsers.expat",
        "xml.etree",
        "xml.etree.ElementTree",
        "plistlib",
        "pkg_resources",
        "keyring",
        "keyring.backends",
        "keyring.backends.Windows",
        "keyring.backends.fail",
        "keyring.credentials",
        "keyboard",
        "keyboard._winkeyboard",
        "mss",
        "mss.windows",
        "openai",
        "httpx2",
        "httpcore2",
        "truststore",
        "PIL",
        "PIL.Image",
        "PIL.ImageDraw",
        "PIL.ImageFont",
        "dotenv",
        "pydantic",
        "anyio",
        "sniffio",
        *WINRT_HIDDEN_IMPORTS,
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "scipy", "cv2"],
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
    name="AIAnswerOverlay",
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
    icon="icon.ico",
)
