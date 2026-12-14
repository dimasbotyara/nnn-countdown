"""Tests for source-checkout and PyInstaller resource resolution."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import resources  # noqa: E402


class TestResourcePaths(unittest.TestCase):
    def test_source_checkout_resolves_tracked_resources(self):
        with mock.patch.object(sys, "frozen", False, create=True), \
                mock.patch.object(sys, "_MEIPASS", None, create=True):
            root = resources.resource_root()
            self.assertEqual(root, Path(resources.__file__).resolve().parent)
            self.assertEqual(resources.missing_resources(), [])
            for name in resources.RESOURCE_FILES:
                self.assertTrue(resources.resource_path(name).is_file())

    def test_frozen_bundle_uses_meipass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in resources.RESOURCE_FILES:
                (root / name).write_text("bundled", encoding="utf-8")
            with mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "_MEIPASS", tmp, create=True):
                self.assertEqual(resources.resource_root(), root)
                self.assertEqual(resources.resource_path("README.md"), root / "README.md")
                self.assertEqual(resources.readme_path("ru"), root / "README.ru.md")
                self.assertEqual(resources.readme_path("en"), root / "README.md")
                self.assertEqual(resources.missing_resources(), [])

    def test_missing_bundled_resources_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(sys, "_MEIPASS", tmp, create=True):
                self.assertEqual(
                    resources.missing_resources(), list(resources.RESOURCE_FILES)
                )

    def test_unsafe_resource_names_are_rejected(self):
        posix_absolute = os.path.join(os.sep, "etc", "passwd")
        windows_drive = "C:" + chr(92) + "secret"
        for parts in (
            ("../secret",),
            (posix_absolute,),
            (windows_drive,),
            ("README.md", "..", "x"),
            ("README.md", os.sep + "etc"),
            ("README.md", windows_drive),
            (),
        ):
            with self.assertRaises(ValueError):
                resources.resource_path(*parts)

    def test_check_cli_exit_codes(self):
        with mock.patch.object(resources, "missing_runtime_assets", return_value=[]):
            self.assertEqual(resources.check_cli(), 0)
        with mock.patch.object(
            resources, "missing_runtime_assets", return_value=["README.md"]
        ):
            self.assertEqual(resources.check_cli(), 1)


if __name__ == "__main__":
    unittest.main()
