# language: Python 3.10+, file: bootstrap.py
# Silent dependency bootstrap into a hidden TEMP folder.
# When frozen (PyInstaller onefile) pure-Python deps are already inside the exe.
# This module still handles:
#   - non-frozen runs (python kick_views.py)
#   - any missing package at runtime
#   - private site-packages under %TEMP% so nothing lands next to the exe

from __future__ import annotations

import os
import sys
import subprocess
import hashlib
from pathlib import Path


REQUIRED = [
    "requests>=2.31.0",
    "urllib3>=2.0.0",
    "certifi",
    "charset-normalizer",
    "idna",
]

# Packages we try to import to decide if bootstrap is needed
_IMPORT_CHECK = ("requests",)


def _temp_root() -> Path:
    # Hidden under local app data / temp — not next to the exe
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or os.environ.get("TMP")
    if not base:
        base = str(Path.home() / ".cache")
    # stable per-machine folder name (not obvious)
    tag = hashlib.sha1(b"kick-views-runtime-v1").hexdigest()[:12]
    root = Path(base) / f".{tag}"
    root.mkdir(parents=True, exist_ok=True)
    # try to mark hidden on Windows
    if sys.platform == "win32":
        try:
            import ctypes
            FILE_ATTRIBUTE_HIDDEN = 0x02
            ctypes.windll.kernel32.SetFileAttributesW(str(root), FILE_ATTRIBUTE_HIDDEN)
        except Exception:
            pass
    return root


def _site_packages() -> Path:
    sp = _temp_root() / "site"
    sp.mkdir(parents=True, exist_ok=True)
    return sp


def _ensure_path() -> None:
    sp = str(_site_packages())
    if sp not in sys.path:
        sys.path.insert(0, sp)


def _missing() -> list[str]:
    missing = []
    for name in _IMPORT_CHECK:
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    return missing


def _pip_install(packages: list[str]) -> bool:
    sp = str(_site_packages())
    # Use the same interpreter that is running us
    cmd = [
        sys.executable,
        "-m", "pip", "install",
        "--disable-pip-version-check",
        "--no-warn-script-location",
        "--quiet",
        "--target", sp,
        *packages,
    ]
    try:
        # Hide console window on Windows for the pip subprocess
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        r = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **kwargs,
        )
        return r.returncode == 0
    except Exception:
        return False


def ensure_deps(silent: bool = True) -> None:
    """
    Call as early as possible.
    - Frozen exe: most deps already embedded; only runs if something is missing.
    - Script: installs into hidden TEMP site-packages and injects it onto sys.path.
    """
    _ensure_path()

    if not _missing():
        return

    if not silent:
        print("  preparing runtime …")

    ok = _pip_install(REQUIRED)
    _ensure_path()

    if _missing():
        # last resort: try without version pins
        _pip_install(["requests"])
        _ensure_path()

    if _missing() and not silent:
        print("  failed to prepare runtime — install requests manually")
