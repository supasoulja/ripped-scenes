"""DVD detection and title scanning using HandBrakeCLI.

Supports macOS (diskutil + /Volumes) and Windows (WMI + drive letters).
"""

import json
import os
import platform
import re
import shutil
import string
import subprocess
from dataclasses import dataclass, field

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


@dataclass
class AudioTrack:
    index: int
    language: str
    codec: str
    channels: str  # e.g. "5.1", "2.0"


@dataclass
class SubtitleTrack:
    index: int
    language: str
    format: str  # e.g. "VOBSUB"


@dataclass
class Chapter:
    index: int
    duration: str  # "HH:MM:SS"


@dataclass
class Title:
    index: int
    duration: str  # "HH:MM:SS"
    duration_seconds: int
    resolution: str  # e.g. "720x480"
    audio_tracks: list[AudioTrack] = field(default_factory=list)
    subtitle_tracks: list[SubtitleTrack] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)


@dataclass
class DiscInfo:
    name: str
    device: str  # e.g. "/dev/disk4" (macOS) or "D:" (Windows)
    mount_point: str  # e.g. "/Volumes/MY_DVD" or "D:\"
    titles: list[Title] = field(default_factory=list)


def detect_dvd_drive() -> DiscInfo | None:
    """Detect a mounted DVD disc. Works on macOS and Windows."""
    if IS_WINDOWS:
        return _detect_dvd_windows()
    return _detect_dvd_macos()


def _detect_dvd_macos() -> DiscInfo | None:
    """Detect a DVD on macOS by scanning /Volumes for VIDEO_TS."""
    volumes_dir = "/Volumes"
    if not os.path.isdir(volumes_dir):
        return None

    for name in os.listdir(volumes_dir):
        vol_path = os.path.join(volumes_dir, name)
        video_ts = os.path.join(vol_path, "VIDEO_TS")
        if os.path.isdir(video_ts):
            device = _find_device_for_mount_macos(vol_path)
            return DiscInfo(name=name, device=device or "", mount_point=vol_path)
    return None


def _find_device_for_mount_macos(mount_point: str) -> str | None:
    """Find the /dev/diskN device for a given mount point."""
    try:
        result = subprocess.run(
            ["mount"], capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.splitlines():
            if f"on {mount_point}" in line:
                parts = line.split()
                if parts:
                    return parts[0]
    except Exception:
        pass
    return None


def _detect_dvd_windows() -> DiscInfo | None:
    """Detect a DVD on Windows by checking optical drive letters for VIDEO_TS."""
    # Use WMIC to find optical drives
    optical_letters = _get_optical_drive_letters()

    for letter in optical_letters:
        drive_root = f"{letter}:\\"
        video_ts = os.path.join(drive_root, "VIDEO_TS")
        if os.path.isdir(video_ts):
            # Get the volume label
            label = _get_volume_label_windows(letter)
            return DiscInfo(
                name=label or f"DVD ({letter}:)",
                device=f"{letter}:",
                mount_point=drive_root,
            )
    return None


def _get_optical_drive_letters() -> list[str]:
    """Get drive letters of optical (CD/DVD) drives on Windows."""
    try:
        result = subprocess.run(
            ["wmic", "cdrom", "get", "Drive"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        letters = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if len(line) == 2 and line[0].isalpha() and line[1] == ":":
                letters.append(line[0].upper())
        if letters:
            return letters
    except Exception:
        pass

    # Fallback: check all drive letters for DVD type (type 5 = CDROM)
    try:
        import ctypes
        letters = []
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if bitmask & (1 << i):
                letter = chr(ord("A") + i)
                drive = f"{letter}:\\"
                drive_type = ctypes.windll.kernel32.GetDriveTypeW(drive)
                if drive_type == 5:  # DRIVE_CDROM
                    letters.append(letter)
        return letters
    except Exception:
        pass

    return []


def _get_volume_label_windows(letter: str) -> str | None:
    """Get the volume label for a drive letter on Windows."""
    try:
        result = subprocess.run(
            ["cmd", "/c", f"vol {letter}:"],
            capture_output=True, text=True, timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        for line in result.stdout.splitlines():
            # "Volume in drive D is MY_DVD"
            if "is" in line.lower():
                parts = line.split(" is ", 1)
                if len(parts) == 2:
                    label = parts[1].strip()
                    if label:
                        return label
    except Exception:
        pass
    return None


def scan_titles(source: str) -> list[Title]:
    """Scan a DVD source for titles using HandBrakeCLI --scan.

    Args:
        source: Path to DVD device, mount point, or VIDEO_TS folder.

    Returns:
        List of Title objects found on the disc.
    """
    handbrake = shutil.which("HandBrakeCLI")
    if not handbrake and IS_WINDOWS:
        for candidate in [
            r"C:\Program Files\HandBrake\HandBrakeCLI.exe",
            r"C:\Program Files (x86)\HandBrake\HandBrakeCLI.exe",
        ]:
            if os.path.isfile(candidate):
                handbrake = candidate
                break
    if not handbrake:
        handbrake = "HandBrakeCLI"

    try:
        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(
            [handbrake, "--scan", "--json", "-i", source],
            capture_output=True, text=True, timeout=120, **kwargs,
        )
    except FileNotFoundError:
        hint = "brew install handbrake" if IS_MACOS else "Download from https://handbrake.fr"
        raise RuntimeError(f"HandBrakeCLI not found. Install: {hint}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("DVD scan timed out after 120 seconds")

    # HandBrakeCLI --scan --json outputs JSON to stderr
    output = result.stderr
    json_start = output.find("JSON Title Set:")
    if json_start == -1:
        return _parse_scan_text(output)

    json_str = output[json_start + len("JSON Title Set:"):].strip()
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError:
        return _parse_scan_text(output)

    return _parse_scan_json(data)


def _parse_scan_json(data: dict) -> list[Title]:
    """Parse HandBrakeCLI JSON scan output."""
    titles = []
    for t in data.get("TitleList", []):
        dur = t.get("Duration", {})
        hours = dur.get("Hours", 0)
        minutes = dur.get("Minutes", 0)
        seconds = dur.get("Seconds", 0)
        duration_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        total_secs = hours * 3600 + minutes * 60 + seconds

        geo = t.get("Geometry", {})
        width = geo.get("Width", 0)
        height = geo.get("Height", 0)
        resolution = f"{width}x{height}" if width and height else "unknown"

        audio_tracks = []
        for i, a in enumerate(t.get("AudioList", []), 1):
            audio_tracks.append(AudioTrack(
                index=i,
                language=a.get("LanguageCode", a.get("Language", "und")),
                codec=a.get("CodecName", a.get("Description", "unknown")),
                channels=a.get("ChannelLayoutName", "unknown"),
            ))

        subtitle_tracks = []
        for i, s in enumerate(t.get("SubtitleList", []), 1):
            subtitle_tracks.append(SubtitleTrack(
                index=i,
                language=s.get("LanguageCode", s.get("Language", "und")),
                format=s.get("SourceName", "unknown"),
            ))

        chapters = []
        for i, c in enumerate(t.get("ChapterList", []), 1):
            cd = c.get("Duration", {})
            ch = cd.get("Hours", 0)
            cm = cd.get("Minutes", 0)
            cs = cd.get("Seconds", 0)
            chapters.append(Chapter(index=i, duration=f"{ch:02d}:{cm:02d}:{cs:02d}"))

        titles.append(Title(
            index=t.get("Index", len(titles) + 1),
            duration=duration_str,
            duration_seconds=total_secs,
            resolution=resolution,
            audio_tracks=audio_tracks,
            subtitle_tracks=subtitle_tracks,
            chapters=chapters,
        ))

    return titles


def _parse_scan_text(output: str) -> list[Title]:
    """Fallback parser for non-JSON HandBrakeCLI scan output."""
    titles = []
    title_re = re.compile(r"\+ title (\d+):")
    duration_re = re.compile(r"\+ duration: (\d+:\d+:\d+)")
    size_re = re.compile(r"\+ size: (\d+x\d+)")

    current_title = None

    for line in output.splitlines():
        tm = title_re.search(line)
        if tm:
            if current_title:
                titles.append(current_title)
            current_title = Title(
                index=int(tm.group(1)),
                duration="00:00:00",
                duration_seconds=0,
                resolution="unknown",
            )
            continue

        if current_title is None:
            continue

        dm = duration_re.search(line)
        if dm:
            current_title.duration = dm.group(1)
            parts = dm.group(1).split(":")
            current_title.duration_seconds = (
                int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            )
            continue

        sm = size_re.search(line)
        if sm:
            current_title.resolution = sm.group(1)
            continue

    if current_title:
        titles.append(current_title)

    return titles
