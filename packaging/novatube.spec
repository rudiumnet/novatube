# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for NovaTube.

One-file (default):   pyinstaller --noconfirm --clean packaging/novatube.spec
One-folder (faster start-up, recommended for daily use):
                      set NOVATUBE_ONEDIR=1  (PowerShell: $env:NOVATUBE_ONEDIR="1")  then run the same command.

Qt WebEngine ships its own helper process (QtWebEngineProcess.exe) and ~100 MB of resources;
PyInstaller's PySide6 hooks collect them automatically. A one-file build unpacks everything to
%TEMP% on each launch, so it starts a few seconds slower than the one-folder build.
"""
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ONEDIR = os.environ.get("NOVATUBE_ONEDIR") == "1"
sys.path.insert(0, ROOT)

datas = [(os.path.join(ROOT, "novatube", "resources"), os.path.join("novatube", "resources"))]
hiddenimports = (
    collect_submodules("novatube")
    + ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel", "PySide6.QtSvg",
       "PySide6.QtNetwork", "keyring.backends.Windows", "win32ctypes.core"]
)
# Optional audio visualiser (Windows WASAPI loopback) — included when installed.
for optional in ("pyaudiowpatch", "numpy"):
    try:
        __import__(optional)
        hiddenimports.append(optional)
    except ImportError:
        pass

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtQuick3D", "PySide6.Qt3DCore", "PySide6.Qt3DRender",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtBluetooth",
              "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtDesigner", "PySide6.QtTest"],
    noarchive=False,
    optimize=1,
)
# Trim ~50 MB: NovaTube's UI is English, so Qt's .qm translations aren't needed, and Chromium only
# needs a few locale packs (it falls back to en-US for anything missing).
KEEP_LOCALES = {"en-US.pak", "en-GB.pak", "ro.pak", "de.pak", "fr.pak", "es.pak", "it.pak", "pt-BR.pak", "pl.pak",
                "nl.pak", "ru.pak", "uk.pak", "tr.pak", "ja.pak", "ko.pak", "zh-CN.pak"}


def _keep(entry) -> bool:
    dest = entry[0].replace("\\", "/")
    if "/translations/" in dest and dest.endswith(".qm"):
        return False
    if "qtwebengine_locales/" in dest and dest.rsplit("/", 1)[-1] not in KEEP_LOCALES:
        return False
    return True


a.datas = [entry for entry in a.datas if _keep(entry)]
pyz = PYZ(a.pure)

common = dict(
    name="NovaTube",
    icon=os.path.join(ROOT, "assets", "novatube.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,
    disable_windowed_traceback=False,
    upx=False,                 # UPX can corrupt Qt / WebEngine binaries
    debug=False,
    strip=False,
)

if ONEDIR:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **common)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="NovaTube")
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **common)
