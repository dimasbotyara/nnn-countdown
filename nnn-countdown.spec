# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build definition for NNN Countdown.

All paths are derived from SPECPATH (set by PyInstaller), never from a local
machine. ``RESOURCE_FILES`` and ``collect_all`` keep the README files, license,
customtkinter themes/fonts/icons and darkdetect data inside the bundle.
"""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()
sys.path.insert(0, str(ROOT))
from resources import RESOURCE_FILES  # noqa: E402

# customtkinter loads theme JSON and font files at runtime. PyInstaller's
# static analysis cannot discover those files, so collect the whole package.
ctk_datas, ctk_binaries, ctk_hiddenimports = collect_all("customtkinter")
dark_datas, dark_binaries, dark_hiddenimports = collect_all("darkdetect")

datas = (
    ctk_datas
    + dark_datas
    + [(str(ROOT / name), ".") for name in RESOURCE_FILES]
)
binaries = ctk_binaries + dark_binaries
hiddenimports = sorted(
    set(ctk_hiddenimports + dark_hiddenimports + ["PIL._tkinter_finder"])
)

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe_options = dict(
    name="nnn-countdown",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

if sys.platform == "darwin":
    # A macOS .app is an onedir bundle. This avoids PyInstaller's deprecated
    # onefile-windowed-on-macOS mode and keeps resources in the .app bundle.
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        **exe_options,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="nnn-countdown",
    )
    app = BUNDLE(
        coll,
        name="nnn-countdown.app",
        icon=None,
        bundle_identifier="io.github.dimasbotyara.nnn-countdown",
        info_plist={"NSHighResolutionCapable": True},
    )
else:
    # One self-contained executable for Linux and Windows.
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        runtime_tmpdir=None,
        upx_exclude=[],
        **exe_options,
    )
