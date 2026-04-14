"""Dependency checker for Ripped Scenes.

Verifies that required external tools (HandBrakeCLI, libdvdcss, and
platform-specific ISO tools) are available on the system before the app starts.
"""

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


@dataclass
class DepStatus:
    name: str
    found: bool
    path: str | None = None
    version: str | None = None
    install_hint: str = ""


def check_handbrake_cli() -> DepStatus:
    path = shutil.which("HandBrakeCLI")
    # On Windows, also check common install locations
    if not path and IS_WINDOWS:
        for candidate in [
            r"C:\Program Files\HandBrake\HandBrakeCLI.exe",
            r"C:\Program Files (x86)\HandBrake\HandBrakeCLI.exe",
        ]:
            if os.path.isfile(candidate):
                path = candidate
                break

    if not path:
        hint = "brew install handbrake" if IS_MACOS else (
            "Download HandBrakeCLI from https://handbrake.fr/downloads2.php "
            "and add it to your PATH"
        )
        return DepStatus(name="HandBrakeCLI", found=False, install_hint=hint)

    try:
        result = subprocess.run(
            [path, "--version"],
            capture_output=True, text=True, timeout=10,
        )
        version = result.stdout.strip().splitlines()[0] if result.stdout.strip() else None
    except Exception:
        version = None
    return DepStatus(name="HandBrakeCLI", found=True, path=path, version=version)


def check_libdvdcss() -> DepStatus:
    """Check if libdvdcss is installed."""
    if IS_MACOS:
        search_paths = [
            "/usr/local/lib/libdvdcss.dylib",
            "/opt/homebrew/lib/libdvdcss.dylib",
            "/usr/lib/libdvdcss.dylib",
        ]
        hint = "brew install libdvdcss"
    elif IS_WINDOWS:
        search_paths = [
            r"C:\Program Files\VideoLAN\VLC\libdvdcss-2.dll",
            r"C:\Program Files (x86)\VideoLAN\VLC\libdvdcss-2.dll",
            r"C:\Program Files\HandBrake\libdvdcss-2.dll",
        ]
        # Also check next to HandBrakeCLI
        hb = shutil.which("HandBrakeCLI")
        if hb:
            search_paths.insert(0, os.path.join(os.path.dirname(hb), "libdvdcss-2.dll"))
        hint = (
            "Download libdvdcss-2.dll from https://www.videolan.org/developers/libdvdcss.html "
            "and place it next to HandBrakeCLI.exe or in your VLC folder"
        )
    else:
        search_paths = ["/usr/lib/libdvdcss.so", "/usr/local/lib/libdvdcss.so"]
        hint = "Install libdvdcss from your package manager"

    for p in search_paths:
        if os.path.exists(p):
            return DepStatus(name="libdvdcss", found=True, path=p)
    return DepStatus(name="libdvdcss", found=False, install_hint=hint)


def check_iso_tool() -> DepStatus:
    """Check for platform-specific ISO creation tool."""
    if IS_MACOS:
        path = shutil.which("hdiutil")
        if path:
            return DepStatus(name="hdiutil", found=True, path=path)
        return DepStatus(
            name="hdiutil", found=False,
            install_hint="hdiutil is built into macOS. Ensure you are running on macOS.",
        )
    else:
        # On Windows, we use dd from Git Bash or a bundled dd, or PowerShell copy
        # dd is optional — we can fall back to a raw file copy approach
        path = shutil.which("dd")
        if path:
            return DepStatus(name="dd", found=True, path=path)
        return DepStatus(
            name="dd (ISO support)", found=False,
            install_hint="ISO creation requires dd. Install Git for Windows (includes dd) or use WSL.",
        )


def check_all() -> list[DepStatus]:
    return [check_handbrake_cli(), check_libdvdcss(), check_iso_tool()]


def missing_deps() -> list[DepStatus]:
    return [d for d in check_all() if not d.found]
