"""Subprocess runner with real-time progress parsing for HandBrakeCLI."""

import platform
import re
import subprocess
from typing import Callable

IS_WINDOWS = platform.system() == "Windows"

# HandBrakeCLI progress line pattern:
# "Encoding: task 1 of 1, 45.23 % (112.45 fps, avg 98.32 fps, ETA 00h03m12s)"
PROGRESS_RE = re.compile(
    r"Encoding:.*?(\d+\.\d+)\s*%"
    r"(?:.*?ETA\s+(\d+h\d+m\d+s))?"
)


class RipProcess:
    """Wraps a subprocess for ripping, providing progress callbacks and cancellation."""

    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def run(
        self,
        cmd: list[str],
        on_progress: Callable[[float, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> int:
        """Run a command, parsing stdout for progress.

        Args:
            cmd: Command and arguments to execute.
            on_progress: Callback(percent, eta_string) called on each progress update.
            on_log: Callback(line) called for every stdout/stderr line.

        Returns:
            Process return code (0 = success), or -1 if cancelled.
        """
        self._cancelled = False
        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            **kwargs,
        )

        for line in self._proc.stdout:
            line = line.rstrip("\n")
            if on_log:
                on_log(line)

            if on_progress:
                m = PROGRESS_RE.search(line)
                if m:
                    pct = float(m.group(1))
                    eta = m.group(2) or ""
                    on_progress(pct, eta)

            if self._cancelled:
                self._kill()
                return -1

        self._proc.wait()
        rc = self._proc.returncode
        self._proc = None
        return rc

    def cancel(self):
        self._cancelled = True
        self._kill()

    def _kill(self):
        if self._proc and self._proc.poll() is None:
            if IS_WINDOWS:
                self._proc.terminate()
            else:
                import signal
                self._proc.send_signal(signal.SIGTERM)
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
