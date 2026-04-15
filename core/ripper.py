"""Ripping engine — orchestrates HandBrakeCLI for MP4/MKV and dd/hdiutil for ISO.

Cross-platform: supports macOS and Windows.
"""

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from core.disc import Title
from utils.process import RipProcess

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


class OutputFormat(Enum):
    MP4 = "mp4"
    MKV = "mkv"
    ISO = "iso"


# HandBrakeCLI presets that ship by default
PRESETS = [
    "Very Fast 2160p60 4K",
    "Fast 2160p60 4K",
    "HQ 2160p60 4K Surround",
    "Very Fast 1080p30",
    "Fast 1080p30",
    "HQ 1080p30 Surround",
    "Super HQ 1080p30 Surround",
    "Very Fast 720p30",
    "Fast 720p30",
    "HQ 720p30 Surround",
    "Very Fast 480p30",
    "Fast 480p30",
]


def _find_handbrake_cli() -> str:
    """Locate HandBrakeCLI executable."""
    path = shutil.which("HandBrakeCLI")
    if path:
        return path
    if IS_WINDOWS:
        for candidate in [
            r"C:\Program Files\HandBrake\HandBrakeCLI.exe",
            r"C:\Program Files (x86)\HandBrake\HandBrakeCLI.exe",
        ]:
            if os.path.isfile(candidate):
                return candidate
    raise RuntimeError("HandBrakeCLI not found")


@dataclass
class RipJob:
    source: str  # DVD device path or mount point
    title: Title
    output_format: OutputFormat
    output_dir: str
    preset: str = "Fast 1080p30"
    include_all_audio: bool = True
    include_subtitles: bool = True
    disc_name: str = "DVD"

    @property
    def output_filename(self) -> str:
        safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in self.disc_name)
        ext = self.output_format.value
        return f"{safe_name}_T{self.title.index:02d}.{ext}"

    @property
    def output_path(self) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, self.output_filename)


class Ripper:
    """Executes rip jobs using HandBrakeCLI or dd."""

    def __init__(self):
        self._process = RipProcess()

    @property
    def is_running(self) -> bool:
        return self._process.is_running

    def cancel(self):
        self._process.cancel()

    def rip(
        self,
        job: RipJob,
        on_progress: Callable[[float, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> bool:
        """Execute a rip job. Returns True on success."""
        if job.output_format == OutputFormat.ISO:
            return self._rip_iso(job, on_progress, on_log)
        return self._rip_encode(job, on_progress, on_log)

    def _rip_encode(
        self,
        job: RipJob,
        on_progress: Callable[[float, str], None] | None,
        on_log: Callable[[str], None] | None,
    ) -> bool:
        """Rip to MP4 or MKV using HandBrakeCLI."""
        handbrake = _find_handbrake_cli()

        cmd = [
            handbrake,
            "-i", job.source,
            "-o", job.output_path,
            "--title", str(job.title.index),
            "--preset", job.preset,
        ]

        if job.output_format == OutputFormat.MKV:
            cmd.extend(["--format", "av_mkv"])
        else:
            cmd.extend(["--format", "av_mp4"])

        if job.include_all_audio and job.title.audio_tracks:
            audio_indices = ",".join(str(a.index) for a in job.title.audio_tracks)
            cmd.extend(["--audio", audio_indices])

        if job.include_subtitles and job.title.subtitle_tracks:
            sub_indices = ",".join(str(s.index) for s in job.title.subtitle_tracks)
            cmd.extend(["--subtitle", sub_indices])

        rc = self._process.run(cmd, on_progress=on_progress, on_log=on_log)
        return rc == 0

    def _rip_iso(
        self,
        job: RipJob,
        on_progress: Callable[[float, str], None] | None,
        on_log: Callable[[str], None] | None,
    ) -> bool:
        """Create an ISO image.

        macOS: uses dd with raw device for speed.
        Windows: uses dd if available (Git Bash / WSL), otherwise falls back
                 to a PowerShell raw-device copy.
        """
        output = job.output_path
        source = job.source

        if IS_MACOS:
            # Use raw device for faster reads
            if source.startswith("/dev/disk"):
                source = source.replace("/dev/disk", "/dev/rdisk")
            cmd = ["dd", f"if={source}", f"of={output}", "bs=2048"]
        elif IS_WINDOWS:
            dd_path = shutil.which("dd")
            if dd_path:
                # dd available (Git for Windows, WSL, etc.)
                # On Windows, the device path is like \\.\D:
                device = source.rstrip("\\")
                if len(device) == 2 and device[1] == ":":
                    device = f"\\\\.\\{device}"
                cmd = [dd_path, f"if={device}", f"of={output}", "bs=2048"]
            else:
                # Fallback: use PowerShell to do a raw copy
                device = source.rstrip("\\")
                if len(device) == 2 and device[1] == ":":
                    device = f"\\\\.\\{device}"
                # Escape single quotes for PowerShell single-quoted strings
                safe_device = device.replace("'", "''")
                safe_output = output.replace("'", "''")
                ps_script = (
                    f"$src = [System.IO.File]::OpenRead('{safe_device}'); "
                    f"$dst = [System.IO.File]::Create('{safe_output}'); "
                    f"$src.CopyTo($dst); $src.Close(); $dst.Close()"
                )
                cmd = ["powershell", "-NoProfile", "-Command", ps_script]
        else:
            cmd = ["dd", f"if={source}", f"of={output}", "bs=2048"]

        if on_log:
            on_log(f"Creating ISO: {source} -> {output}")

        rc = self._process.run(cmd, on_progress=on_progress, on_log=on_log)
        return rc == 0
