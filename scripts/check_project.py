#!/usr/bin/env python3
"""Automated release-readiness audit for NNN Countdown.

Checks the checklist used by CI: declared dependencies, no machine-specific
absolute paths, no committed config, bundled resource files, PyInstaller data
collection, and OS-standard config directories. Runs with the standard library
only (plus this project's own modules).
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import resources  # noqa: E402

SOURCE_FILES = (
    sorted(ROOT.glob("*.py"))
    + sorted((ROOT / "scripts").glob("*.py"))
    + sorted((ROOT / "tests").glob("*.py"))
    + [ROOT / "nnn-countdown.spec"]
)
TEXT_FILES = (
    SOURCE_FILES
    + sorted((ROOT / ".github" / "workflows").glob("*.yml"))
    + [
        ROOT / name
        for name in (
            "README.md",
            "README.ru.md",
            "requirements.txt",
            "requirements-build.txt",
            ".gitignore",
        )
    ]
)

# Project paths, developer home directories and Windows drive paths must never
# be hard-coded. Standard OS locations discovered at runtime are allowed.
# Assemble the two home-directory patterns from fragments so this audit does
# not flag its own regular expression as a forbidden path.
_HOME_RE = re.escape("/" + "home" + "/") + r"[^/\s'\"`]+"
_USERS_RE = re.escape("/" + "Users" + "/") + r"[^/\s'\"`]+"
_WSL_USERS_RE = (
    re.escape("/" + "mnt" + "/")
    + r"[a-z]"
    + re.escape("/" + "Users" + "/")
)
FORBIDDEN_PATH_RE = re.compile(
    r"(?ix)" + _HOME_RE + " | " + _USERS_RE + " | " + _WSL_USERS_RE + r"""
        | [a-z]:[\\/][^\s'"`]+
    """
)

FALLBACK_STDLIB = {
    "__future__", "argparse", "ast", "calendar", "contextlib", "datetime",
    "hashlib", "io", "json", "ntpath", "os", "pathlib", "re", "subprocess",
    "sys", "tempfile", "tkinter", "types", "unittest", "webbrowser",
    "zipfile", "typing",
}

DISTRIBUTION_IMPORTS = {
    "customtkinter": {"customtkinter"},
    "pillow": {"PIL"},
    "darkdetect": {"darkdetect"},
    "pyinstaller": {"PyInstaller"},
    "packaging": {"packaging"},
    "typing-extensions": {"typing_extensions"},
}


def declared_distributions():
    names = set()
    for filename in ("requirements.txt", "requirements-build.txt"):
        for line in (ROOT / filename).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-r", "--")):
                continue
            match = re.match(r"^([A-Za-z0-9_.-]+)", line)
            if match:
                names.add(match.group(1).lower())
    return names


def imported_top_level_modules():
    for path in SOURCE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield path, alias.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                yield path, node.module.split(".")[0]


def check_dependencies(issues):
    declared = declared_distributions()
    required = {"customtkinter", "pillow", "darkdetect", "pyinstaller"}
    for name in sorted(required - declared):
        issues.append("dependency not declared: {}".format(name))

    stdlib = set(getattr(sys, "stdlib_module_names", ())) or FALLBACK_STDLIB
    local_modules = {path.stem for path in SOURCE_FILES if path.suffix == ".py"}
    allowed = set(stdlib) | local_modules
    for distribution in declared:
        allowed |= DISTRIBUTION_IMPORTS.get(distribution, {distribution})

    for path, module in imported_top_level_modules():
        if module not in allowed:
            issues.append(
                "{} imports {}, which is not stdlib, local or declared in a "
                "requirements file".format(path.relative_to(ROOT), module)
            )


def check_paths_and_resources(issues):
    for path in TEXT_FILES:
        if not path.exists():
            issues.append("missing expected file: {}".format(path.relative_to(ROOT)))
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN_PATH_RE.search(line):
                issues.append(
                    "machine-specific absolute path in {}:{}".format(
                        path.relative_to(ROOT), lineno
                    )
                )

    for name in resources.RESOURCE_FILES:
        if not (ROOT / name).is_file():
            issues.append("missing bundled resource: {}".format(name))
    missing = resources.missing_resources()
    if missing:
        issues.append("resource_path() cannot find: {}".format(", ".join(missing)))

    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    if "resources.readme_path" not in main_text:
        issues.append("main.py must resolve README through resources.readme_path()")
    if "APP_DIR" in main_text:
        issues.append("main.py still uses an ad-hoc application directory")

    resources_text = (ROOT / "resources.py").read_text(encoding="utf-8")
    if 'getattr(sys, "_MEIPASS"' not in resources_text:
        issues.append("resources.py does not handle PyInstaller sys._MEIPASS")

    spec_path = ROOT / "nnn-countdown.spec"
    workflow_path = ROOT / ".github" / "workflows" / "release.yml"
    if spec_path.is_file():
        spec_text = spec_path.read_text(encoding="utf-8")
        for expected in (
            "from resources import RESOURCE_FILES",
            'collect_all("customtkinter")',
            'collect_all("darkdetect")',
            'PIL._tkinter_finder',
        ):
            if expected not in spec_text:
                issues.append("build spec is missing: {}".format(expected))
    else:
        issues.append("missing PyInstaller build spec")

    if workflow_path.is_file():
        workflow_text = workflow_path.read_text(encoding="utf-8")
        for expected in (
            "tags:",
            "'v*'",
            "requirements-build.txt",
            "gh release create",
        ):
            if expected not in workflow_text:
                issues.append("release workflow is missing: {}".format(expected))
    else:
        issues.append("missing tag-driven release workflow")

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    if "/config.json" not in gitignore:
        issues.append(".gitignore must exclude a project-root config.json")

    # In a Git checkout, verify that resources are actually versioned and that
    # no root-level config file has been committed.
    try:
        tracked = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=str(ROOT),
            check=True,
            stdout=subprocess.PIPE,
            universal_newlines=False,
        ).stdout.decode("utf-8").split("\0")
    except (OSError, subprocess.CalledProcessError):
        tracked = None  # source archives do not contain .git
    if tracked is not None:
        tracked_set = set(tracked)
        for name in resources.RESOURCE_FILES:
            if name not in tracked_set:
                issues.append("resource is not tracked by Git: {}".format(name))
        if "config.json" in tracked_set:
            issues.append("config.json must not be committed in the project root")


def check_config_directories(issues):
    """Verify per-OS config paths without touching the real user config."""
    with tempfile.TemporaryDirectory() as tmp_home:
        home = os.path.abspath(tmp_home)
        xdg = os.path.join(home, "xdg-config")
        appdata = os.path.join(home, "AppData", "Roaming")
        cases = (
            ("linux", {"XDG_CONFIG_HOME": xdg}, xdg),
            ("darwin", {"XDG_CONFIG_HOME": ""},
             os.path.join(home, "Library", "Application Support")),
            ("win32", {"APPDATA": appdata}, appdata),
            # Relative values must not redirect the config into the project/cwd.
            ("linux", {"XDG_CONFIG_HOME": "relative-config"},
             os.path.join(home, ".config")),
            ("win32", {"APPDATA": "relative-appdata"},
             os.path.join(home, "AppData", "Roaming")),
        )
        for platform, extra_env, expected_base in cases:
            env = {
                "HOME": home,
                "USERPROFILE": home,
                "XDG_CONFIG_HOME": "",
                "APPDATA": "",
            }
            env.update(extra_env)
            with mock.patch.dict(config.os.environ, env, clear=True), \
                    mock.patch.object(config.sys, "platform", platform):
                path = Path(config.config_dir()).resolve()
            expected = (Path(expected_base) / config.APP_DIR_NAME).resolve()
            if path != expected:
                issues.append(
                    "config_dir() on {} returned {} instead of {}".format(
                        platform, path, expected
                    )
                )
            if path == ROOT or ROOT in path.parents:
                issues.append(
                    "config_dir() on {} is inside the project root".format(platform)
                )


def main():
    issues = []
    check_dependencies(issues)
    check_paths_and_resources(issues)
    check_config_directories(issues)
    if issues:
        print("Release-readiness audit FAILED:", file=sys.stderr)
        for issue in issues:
            print(" - {}".format(issue), file=sys.stderr)
        return 1
    print(
        "Release-readiness audit passed: dependencies, paths, resources, "
        "build spec and OS config directories are OK."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
