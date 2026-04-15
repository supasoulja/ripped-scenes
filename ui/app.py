"""Main application window for Ripped Scenes."""

import os
import platform

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QPushButton, QFileDialog, QMessageBox, QScrollArea,
    QMenuBar, QApplication, QLineEdit,
)

from core.config import AppConfig
from core.disc import DiscInfo, Title, detect_dvd_drive, scan_titles
from core.ripper import Ripper, RipJob, OutputFormat, PRESETS
from ui.widgets import TitleList, ProgressPanel, LogPanel
from utils.deps import missing_deps


class ScanWorker(QThread):
    """Background thread for scanning DVD titles."""
    finished = pyqtSignal(list)  # list[Title]
    error = pyqtSignal(str)

    def __init__(self, source: str):
        super().__init__()
        self.source = source

    def run(self):
        try:
            titles = scan_titles(self.source)
            self.finished.emit(titles)
        except Exception as e:
            self.error.emit(str(e))


class RipWorker(QThread):
    """Background thread for ripping."""
    progress = pyqtSignal(float, str)  # percent, eta
    log = pyqtSignal(str)
    title_started = pyqtSignal(int, int)  # current_index, total
    finished = pyqtSignal(bool)  # success

    def __init__(self, ripper: Ripper, jobs: list[RipJob]):
        super().__init__()
        self.ripper = ripper
        self.jobs = jobs
        self._completed_files: list[str] = []

    def run(self):
        all_ok = True
        for i, job in enumerate(self.jobs):
            self.title_started.emit(i + 1, len(self.jobs))
            ok = self.ripper.rip(
                job,
                on_progress=lambda pct, eta: self.progress.emit(pct, eta),
                on_log=lambda line: self.log.emit(line),
            )
            if ok:
                self._completed_files.append(job.output_path)
            else:
                # Clean up partial output file on failure/cancel
                try:
                    output = job.output_path
                    if os.path.exists(output) and output not in self._completed_files:
                        os.remove(output)
                except OSError:
                    pass
                all_ok = False
                break
        self.finished.emit(all_ok)


class MainWindow(QMainWindow):
    """Ripped Scenes main window."""

    def __init__(self):
        super().__init__()
        self.config = AppConfig.load()
        self.ripper = Ripper()
        self.disc_info: DiscInfo | None = None
        self._scan_worker: ScanWorker | None = None
        self._rip_worker: RipWorker | None = None

        self._init_ui()
        self._init_menu()
        self._restore_geometry()
        self._check_deps()

        # Poll for DVD insertion every 3 seconds
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_dvd)
        self._poll_timer.start(3000)

        # Initial check
        self._poll_dvd()

    def _init_ui(self):
        self.setWindowTitle("Ripped Scenes")
        self.setMinimumSize(700, 500)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        # -- Header --
        header = QHBoxLayout()
        app_label = QLabel("<h2>Ripped Scenes</h2>")
        header.addWidget(app_label)
        header.addStretch()
        self.disc_status = QLabel("No disc detected")
        self.disc_status.setStyleSheet("color: #888; font-size: 13px;")
        header.addWidget(self.disc_status)
        layout.addLayout(header)

        # -- Title list (scrollable) --
        self.title_list = TitleList()
        scroll = QScrollArea()
        scroll.setWidget(self.title_list)
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(200)
        layout.addWidget(scroll, stretch=1)

        # -- Controls row --
        controls = QHBoxLayout()

        controls.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["MP4 (H.264)", "MKV", "ISO (Disc Image)"])
        self.format_combo.setCurrentIndex(
            {"mp4": 0, "mkv": 1, "iso": 2}.get(self.config.default_format, 0)
        )
        controls.addWidget(self.format_combo)

        controls.addSpacing(16)

        controls.addWidget(QLabel("Preset:"))
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(PRESETS)
        if self.config.quality_preset in PRESETS:
            self.preset_combo.setCurrentText(self.config.quality_preset)
        controls.addWidget(self.preset_combo)

        controls.addStretch()
        layout.addLayout(controls)

        # -- Output directory --
        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel("Output:"))
        self.dir_edit = QLineEdit(self.config.output_dir)
        self.dir_edit.setReadOnly(True)
        dir_row.addWidget(self.dir_edit, stretch=1)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_output)
        dir_row.addWidget(browse_btn)
        layout.addLayout(dir_row)

        # -- Progress --
        self.progress_panel = ProgressPanel()
        layout.addWidget(self.progress_panel)

        # -- Action buttons --
        btn_row = QHBoxLayout()

        self.scan_btn = QPushButton("Scan Disc")
        self.scan_btn.clicked.connect(self._scan_disc)
        btn_row.addWidget(self.scan_btn)

        self.rip_btn = QPushButton("Start Rip")
        self.rip_btn.setStyleSheet(
            "background-color: #2d7d46; color: white; font-weight: bold; "
            "padding: 8px 24px; border-radius: 4px;"
        )
        self.rip_btn.clicked.connect(self._start_rip)
        btn_row.addWidget(self.rip_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_rip)
        btn_row.addWidget(self.cancel_btn)

        self.eject_btn = QPushButton("Eject")
        self.eject_btn.clicked.connect(self._eject_disc)
        btn_row.addWidget(self.eject_btn)

        layout.addLayout(btn_row)

        # -- Log panel --
        self.log_panel = LogPanel()
        layout.addWidget(self.log_panel)

    def _init_menu(self):
        menu_bar = self.menuBar()

        # File menu
        file_menu = menu_bar.addMenu("File")
        file_menu.addAction("Open VIDEO_TS Folder...", self._open_folder)
        file_menu.addSeparator()
        file_menu.addAction("Quit", QApplication.quit, Qt.Key.Key_Q)

        # Help menu
        help_menu = menu_bar.addMenu("Help")
        help_menu.addAction("About Ripped Scenes", self._show_about)

    def _restore_geometry(self):
        self.setGeometry(
            self.config.window_x, self.config.window_y,
            self.config.window_width, self.config.window_height,
        )

    def _save_geometry(self):
        geo = self.geometry()
        self.config.window_x = geo.x()
        self.config.window_y = geo.y()
        self.config.window_width = geo.width()
        self.config.window_height = geo.height()
        self.config.save()

    def _wait_for_worker(self, worker: QThread | None, timeout_ms: int = 5000):
        """Wait for a QThread to finish, preventing thread leaks."""
        if worker is not None and worker.isRunning():
            worker.quit()
            worker.wait(timeout_ms)

    def closeEvent(self, event):
        self._save_geometry()
        self._poll_timer.stop()

        if self.ripper.is_running:
            reply = QMessageBox.question(
                self, "Rip in Progress",
                "A rip is in progress. Cancel and quit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                self._poll_timer.start(3000)
                return
            self.ripper.cancel()

        # Wait for worker threads to finish before exiting
        self._wait_for_worker(self._rip_worker)
        self._wait_for_worker(self._scan_worker)
        event.accept()

    def _check_deps(self):
        missing = missing_deps()
        if missing:
            msg = "Missing dependencies:\n\n"
            for d in missing:
                msg += f"  - {d.name}: {d.install_hint}\n"
            msg += "\nInstall them and restart the app."
            QMessageBox.warning(self, "Missing Dependencies", msg)

    # -- DVD detection --

    def _poll_dvd(self):
        info = detect_dvd_drive()
        if info and (self.disc_info is None or info.mount_point != self.disc_info.mount_point):
            self.disc_info = info
            self.disc_status.setText(f"Disc: {info.name}")
            self.disc_status.setStyleSheet("color: #2d7d46; font-weight: bold; font-size: 13px;")
            self._scan_disc()
        elif not info and self.disc_info is not None:
            self.disc_info = None
            self.disc_status.setText("No disc detected")
            self.disc_status.setStyleSheet("color: #888; font-size: 13px;")
            self.title_list.set_titles([])

    def _scan_disc(self):
        source = None
        if self.disc_info:
            source = self.disc_info.mount_point
        if not source:
            QMessageBox.information(self, "No Disc", "No DVD detected. Insert a disc first.")
            return

        # Wait for any previous scan to finish before starting a new one
        self._wait_for_worker(self._scan_worker, timeout_ms=2000)

        self.scan_btn.setEnabled(False)
        self.progress_panel.set_status("Scanning disc...")
        self.log_panel.append(f"Scanning: {source}")

        self._scan_worker = ScanWorker(source)
        self._scan_worker.finished.connect(self._on_scan_done)
        self._scan_worker.error.connect(self._on_scan_error)
        self._scan_worker.start()

    def _on_scan_done(self, titles: list[Title]):
        self.scan_btn.setEnabled(True)
        self.title_list.set_titles(titles)
        self.progress_panel.set_status(f"Found {len(titles)} title(s)")
        self.log_panel.append(f"Scan complete: {len(titles)} titles found")

    def _on_scan_error(self, msg: str):
        self.scan_btn.setEnabled(True)
        self.progress_panel.set_status("Scan failed")
        QMessageBox.critical(self, "Scan Error", msg)

    # -- Ripping --

    def _get_output_format(self) -> OutputFormat:
        idx = self.format_combo.currentIndex()
        return [OutputFormat.MP4, OutputFormat.MKV, OutputFormat.ISO][idx]

    def _start_rip(self):
        selected = self.title_list.selected_titles()
        if not selected:
            QMessageBox.information(self, "No Titles", "Select at least one title to rip.")
            return

        source = ""
        disc_name = "DVD"
        if self.disc_info:
            source = self.disc_info.mount_point
            disc_name = self.disc_info.name

        fmt = self._get_output_format()
        preset = self.preset_combo.currentText()
        output_dir = self.dir_edit.text()

        jobs = [
            RipJob(
                source=source,
                title=t,
                output_format=fmt,
                output_dir=output_dir,
                preset=preset,
                include_all_audio=self.config.include_all_audio,
                include_subtitles=self.config.include_subtitles,
                disc_name=disc_name,
            )
            for t in selected
        ]

        # Warn before overwriting existing files
        existing = [j.output_filename for j in jobs if os.path.exists(j.output_path)]
        if existing:
            names = "\n".join(existing)
            reply = QMessageBox.question(
                self, "Overwrite Files?",
                f"These files already exist and will be overwritten:\n\n{names}\n\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                return

        self.rip_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.scan_btn.setEnabled(False)
        self.log_panel.clear()
        self.progress_panel.reset()

        self._rip_worker = RipWorker(self.ripper, jobs)
        self._rip_worker.progress.connect(self.progress_panel.set_progress)
        self._rip_worker.log.connect(self.log_panel.append)
        self._rip_worker.title_started.connect(
            lambda cur, tot: self.progress_panel.set_status(f"Ripping title {cur} of {tot}...")
        )
        self._rip_worker.finished.connect(self._on_rip_done)
        self._rip_worker.start()

    def _on_rip_done(self, success: bool):
        self.rip_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.scan_btn.setEnabled(True)

        if success:
            self.progress_panel.set_status("Rip complete!")
            self.progress_panel.set_progress(100.0)
            QMessageBox.information(
                self, "Done",
                f"Rip complete! Files saved to:\n{self.dir_edit.text()}",
            )
            if self.config.auto_eject:
                self._eject_disc()
        else:
            self.progress_panel.set_status("Rip failed or cancelled")

    def _cancel_rip(self):
        self.ripper.cancel()
        self.progress_panel.set_status("Cancelling...")

    # -- File operations --

    def _browse_output(self):
        path = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.dir_edit.text())
        if path:
            self.dir_edit.setText(path)
            self.config.output_dir = path
            self.config.save()

    def _open_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select VIDEO_TS Folder")
        if path:
            # Accept either the VIDEO_TS folder itself or its parent
            if os.path.basename(path) != "VIDEO_TS":
                video_ts = os.path.join(path, "VIDEO_TS")
                if os.path.isdir(video_ts):
                    path = os.path.dirname(video_ts)

            folder_name = os.path.basename(path)
            self.disc_info = DiscInfo(name=folder_name, device="", mount_point=path)
            self.disc_status.setText(f"Folder: {folder_name}")
            self.disc_status.setStyleSheet("color: #2d7d46; font-weight: bold; font-size: 13px;")
            self._scan_disc()

    def _eject_disc(self):
        if self.disc_info and self.disc_info.device:
            import subprocess
            try:
                if platform.system() == "Darwin":
                    subprocess.run(["drutil", "eject"], timeout=10)
                elif platform.system() == "Windows":
                    drive = self.disc_info.device.rstrip("\\")
                    safe_drive = drive.replace("'", "''")
                    ps_cmd = (
                        f"(New-Object -ComObject Shell.Application)"
                        f".Namespace(17).ParseName('{safe_drive}\\').InvokeVerb('Eject')"
                    )
                    subprocess.run(
                        ["powershell", "-NoProfile", "-Command", ps_cmd],
                        timeout=10,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
            except Exception:
                pass

    def _show_about(self):
        QMessageBox.about(
            self, "About Ripped Scenes",
            "<h3>Ripped Scenes</h3>"
            "<p>A cross-platform DVD ripper for macOS and Windows.</p>"
            "<p>Rip your DVDs to MP4, MKV, or ISO.</p>"
            "<p>Powered by HandBrakeCLI.</p>",
        )
