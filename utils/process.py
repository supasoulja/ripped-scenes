"""Subprocess runner with real-time progress parsing for HandBrakeCLI."""

import platform
import re
import subprocess
import threading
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
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        with self._lock:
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
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            **kwargs,
        )
        with self._lock:
            self._proc = proc

        try:
            for line in proc.stdout:
                line = line.rstrip("\n")
                if on_log:
                    try:
                        on_log(line)
                    except Exception:
                        pass

                if on_progress:
                    m = PROGRESS_RE.search(line)
                    if m:
                        pct = float(m.group(1))
                        eta = m.group(2) or ""
                        try:
                            on_progress(pct, eta)
                        except Exception:
                            pass

                if self._cancelled:
                    self._kill()
                    return -1

            proc.wait()
            return proc.returncode
        except Exception:
            self._kill()
            return -1
        finally:
            if proc.stdout:
                proc.stdout.close()
            # Ensure process is reaped even on unexpected exits
            try:
                proc.wait(timeout=1)
            except Exception:
                proc.kill()
                proc.wait()
            with self._lock:
                self._proc = None

    def cancel(self):
        self._cancelled = True
        self._kill()

    def _kill(self):
        with self._lock:
            proc = self._proc
        if proc is None:
            return
        if proc.poll() is not None:
            return
        if IS_WINDOWS:
            # Kill the entire process tree on Windows
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True, timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception:
                proc.kill()
        else:
            import os
            import signal
            try:
                # Kill the process group to catch child processes
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    proc.kill()
