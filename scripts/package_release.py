#!/usr/bin/env python3
"""Package a PyInstaller artifact for a GitHub release.

Creates ``nnn-countdown-<tag>-<platform>.zip`` with the executable (or macOS
.app bundle), the READMEs and the license, plus a SHA-256 checksum file. The
same Python implementation runs on Linux, Windows and macOS CI runners.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ("README.md", "README.ru.md", "LICENSE")


def safe_component(value):
    """Make a tag/platform safe to use as a single filename component."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-.")
    if not cleaned:
        raise ValueError("cannot make a filename from {!r}".format(value))
    return cleaned


def _add_file(archive, path, arcname):
    # ZipFile.write preserves the source file's mode bits, so the Linux binary
    # stays executable after extraction.
    archive.write(path, arcname)


def package(binary, output_dir, tag, platform):
    """Create the release ZIP and checksum; return their paths."""
    binary = Path(binary)
    output_dir = Path(output_dir)
    if not binary.exists():
        raise FileNotFoundError("build artifact not found: {}".format(binary))

    name = "nnn-countdown-{}-{}.zip".format(
        safe_component(tag), safe_component(platform)
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / name
    if archive_path.exists():
        archive_path.unlink()

    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        if binary.is_dir():
            for path in sorted(binary.rglob("*")):
                if path.is_file() and ".DS_Store" not in path.name:
                    arcname = Path(binary.name) / path.relative_to(binary)
                    _add_file(archive, path, str(arcname))
        else:
            _add_file(archive, binary, binary.name)
        for doc in DOCS:
            path = ROOT / doc
            if not path.is_file():
                raise FileNotFoundError("release document not found: {}".format(path))
            _add_file(archive, path, doc)

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    checksum_path = output_dir / (name + ".sha256")
    checksum_path.write_text("{}  {}\n".format(digest, name), encoding="utf-8")
    return archive_path, checksum_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--output", default="release_assets", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--platform", required=True)
    args = parser.parse_args(argv)

    archive, checksum = package(
        args.binary, args.output, args.tag, args.platform
    )
    print("Created {} and {}".format(archive.name, checksum.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
