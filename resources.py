"""Locate read-only app resources in source checkouts and PyInstaller builds.

The project has no static media files: the window icon is drawn at runtime by
``icon.py``. The README files and the license are still application data (the
About window opens a localized README), and customtkinter ships JSON themes,
fonts and icons that the frozen app needs at runtime.

PyInstaller unpacks ``datas`` into ``sys._MEIPASS`` for onefile builds and into
the bundle directory for onedir / macOS .app builds. In both cases
``sys._MEIPASS`` is the correct resource root; a normal source checkout uses
the directory containing this module instead.
"""
from __future__ import annotations

import ntpath
import sys
from pathlib import Path

# Files that must be present next to the application, both in the repository
# and inside every PyInstaller bundle. Keep this list as the single source of
# truth for the build spec and the packaging audit.
RESOURCE_FILES = ("README.md", "README.ru.md", "LICENSE")

# customtkinter package data used by the UI. The globs are relative to its
# ``assets`` directory; the runtime smoke test verifies that they survived the
# build.
CUSTOMTKINTER_ASSET_GLOBS = (
    "themes/*.json",
    "fonts/*.otf",
    "fonts/Roboto/*.ttf",
    "icons/*.ico",
)


def resource_root() -> Path:
    """Return the directory that contains bundled application data."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).resolve()
    if getattr(sys, "frozen", False):
        # Defensive fallback for unusual bundlers that do not set _MEIPASS.
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(*parts: str) -> Path:
    """Return an absolute path to a bundled resource.

    Only safe relative names are accepted: an absolute path or ``..`` segment
    could otherwise escape the bundle and accidentally depend on a file that
    exists only on the developer's machine.
    """
    if not parts or any(not part for part in parts):
        raise ValueError("resource path must contain non-empty parts")
    # Check POSIX roots, Windows drive paths and ``..`` independently of the
    # host OS: tests and release builds run on Linux, Windows and macOS.
    for part in parts:
        drive_relative = len(part) > 1 and part[0].isalpha() and part[1] == ":"
        if drive_relative or part.startswith(("/", "\\")) or ntpath.isabs(part):
            raise ValueError("resource path must be relative")
    relative = Path(*parts)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("resource path must be relative and must not contain '..'")
    return resource_root() / relative


def readme_path(language: str) -> Path:
    """Path to the README matching the UI language."""
    return resource_path("README.ru.md" if language == "ru" else "README.md")


def missing_resources():
    """Return the names of missing project data files."""
    return [name for name in RESOURCE_FILES if not resource_path(name).is_file()]


def missing_runtime_assets():
    """Return missing project resources and required customtkinter assets.

    Used by ``main.py --check-resources`` after a build. It deliberately does
    not create a Tk window, so it also works on headless CI runners.
    """
    missing = list(missing_resources())
    try:
        import customtkinter
    except Exception as exc:  # pragma: no cover - depends on the build host
        missing.append("customtkinter ({})".format(exc))
        return missing

    asset_roots = [
        resource_path("customtkinter", "assets"),
        Path(customtkinter.__file__).resolve().parent / "assets",
    ]
    for pattern in CUSTOMTKINTER_ASSET_GLOBS:
        if not any(any(root.glob(pattern)) for root in asset_roots):
            missing.append("customtkinter assets: {}".format(pattern))
    return missing


def _emit(message, stream_name):
    stream = getattr(sys, stream_name, None)
    if stream is None:  # windowed builds on Windows may have no stdio streams
        return
    try:
        print(message, file=stream)
    except (OSError, ValueError):  # never let diagnostics break the smoke test
        pass


def check_cli():
    """CLI entry point: validate bundled resources and return an exit code."""
    missing = missing_runtime_assets()
    if missing:
        _emit("Missing bundled resources: " + ", ".join(missing), "stderr")
        return 1
    _emit("Resources OK: " + ", ".join(RESOURCE_FILES), "stdout")
    return 0
