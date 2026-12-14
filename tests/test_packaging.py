"""Tests for release packaging, project audit and bundled asset checks."""
import contextlib
import hashlib
import io
import os
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import check_project  # noqa: E402
import i18n  # noqa: E402
import package_release  # noqa: E402
import resources  # noqa: E402


class TestPackageRelease(unittest.TestCase):
    def test_safe_component(self):
        self.assertEqual(package_release.safe_component("v1.0.0"), "v1.0.0")
        self.assertEqual(package_release.safe_component("release/v1.0"), "release-v1.0")
        with self.assertRaises(ValueError):
            package_release.safe_component("../..")

    def test_single_executable_archive_and_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "nnn-countdown"
            binary.write_bytes(b"executable")
            output = Path(tmp) / "release_assets"
            archive, checksum = package_release.package(
                binary, output, "v1.0.0", "linux-x86_64"
            )
            self.assertEqual(archive.name, "nnn-countdown-v1.0.0-linux-x86_64.zip")
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
                self.assertIn(binary.name, names)
                for doc in package_release.DOCS:
                    self.assertIn(doc, names)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(
                checksum.read_text(encoding="utf-8"),
                "{}  {}\n".format(digest, archive.name),
            )

    def test_macos_app_bundle_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "nnn-countdown.app"
            macos_dir = bundle / "Contents" / "MacOS"
            macos_dir.mkdir(parents=True)
            (macos_dir / "nnn-countdown").write_bytes(b"executable")
            (bundle / "Contents" / "Info.plist").write_text("plist", encoding="utf-8")
            archive, _ = package_release.package(
                bundle, Path(tmp) / "out", "v1.0.0", "macos"
            )
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
                self.assertIn(
                    "nnn-countdown.app/Contents/MacOS/nnn-countdown", names
                )
                self.assertIn("LICENSE", names)

    def test_missing_binary_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                package_release.package(
                    Path(tmp) / "missing", Path(tmp) / "out", "v1.0.0", "linux"
                )


class TestProjectAudit(unittest.TestCase):
    def test_release_readiness_audit_passes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_project.main(), 0)

    def test_readme_error_strings_are_localized(self):
        for language in ("en", "ru"):
            for key in ("readme_error_title", "readme_error_text"):
                self.assertNotEqual(i18n.tr(language, key), key)

    def test_customtkinter_assets_are_detected_in_a_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in resources.RESOURCE_FILES:
                (root / name).write_text("bundled", encoding="utf-8")
            assets = root / "customtkinter" / "assets"
            files = (
                assets / "themes" / "dark-blue.json",
                assets / "fonts" / "shapes.otf",
                assets / "fonts" / "Roboto" / "Roboto-Regular.ttf",
                assets / "icons" / "icon.ico",
            )
            for path in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("asset", encoding="utf-8")

            fake_module = types.ModuleType("customtkinter")
            fake_module.__file__ = str(root / "customtkinter" / "__init__.py")
            with mock.patch.object(sys, "_MEIPASS", tmp, create=True), \
                    mock.patch.dict(sys.modules, {"customtkinter": fake_module}):
                self.assertEqual(resources.missing_runtime_assets(), [])
                files[0].unlink()
                missing = resources.missing_runtime_assets()
                self.assertTrue(any("themes/*.json" in item for item in missing))


if __name__ == "__main__":
    unittest.main()
