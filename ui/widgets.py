"""Custom widgets for Ripped Scenes GUI."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QProgressBar, QPlainTextEdit, QPushButton, QFrame,
)

from core.disc import Title


class TitleRow(QWidget):
    """A single row representing a DVD title with a checkbox."""

    toggled = pyqtSignal(int, bool)  # title_index, checked

    def __init__(self, title: Title, parent=None):
        super().__init__(parent)
        self.title = title

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)

        self.checkbox = QCheckBox()
        self.checkbox.stateChanged.connect(
            lambda state: self.toggled.emit(self.title.index, state == Qt.CheckState.Checked.value)
        )
        layout.addWidget(self.checkbox)

        # Title number
        title_label = QLabel(f"<b>Title {title.index}</b>")
        title_label.setFixedWidth(70)
        layout.addWidget(title_label)

        # Duration
        dur_label = QLabel(f"⏱ {title.duration}")
        dur_label.setFixedWidth(90)
        layout.addWidget(dur_label)

        # Resolution
        res_label = QLabel(f"{title.resolution}")
        res_label.setFixedWidth(80)
        layout.addWidget(res_label)

        # Audio track count
        audio_label = QLabel(f"{len(title.audio_tracks)} audio")
        audio_label.setFixedWidth(70)
        layout.addWidget(audio_label)

        # Subtitle count
        sub_label = QLabel(f"{len(title.subtitle_tracks)} subs")
        sub_label.setFixedWidth(60)
        layout.addWidget(sub_label)

        # Chapters
        ch_label = QLabel(f"{len(title.chapters)} ch")
        layout.addWidget(ch_label)

        layout.addStretch()

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_checked(self, checked: bool):
        self.checkbox.setChecked(checked)


class TitleList(QWidget):
    """Scrollable list of DVD titles with checkboxes."""

    selection_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._rows: list[TitleRow] = []
        self._separators: list[QFrame] = []
        self._empty_label = QLabel("No DVD detected. Insert a disc or drag a VIDEO_TS folder here.")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #888; padding: 40px; font-size: 14px;")
        self._layout.addWidget(self._empty_label)

    def _clear_layout_items(self):
        """Remove all title rows, separators, and stretch items from the layout."""
        for row in self._rows:
            self._layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()

        for sep in self._separators:
            self._layout.removeWidget(sep)
            sep.deleteLater()
        self._separators.clear()

        # Remove stretch items (spacers)
        for i in reversed(range(self._layout.count())):
            item = self._layout.itemAt(i)
            if item and item.widget() is None and item.layout() is None:
                self._layout.takeAt(i)

    def set_titles(self, titles: list[Title]):
        self._clear_layout_items()

        if not titles:
            self._empty_label.show()
            return

        self._empty_label.hide()

        for title in titles:
            # Auto-check titles longer than 1 minute (skip menus)
            row = TitleRow(title)
            if title.duration_seconds > 60:
                row.set_checked(True)
            row.toggled.connect(self.selection_changed.emit)
            self._rows.append(row)
            self._layout.addWidget(row)

            # Separator line
            line = QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setStyleSheet("color: #ddd;")
            self._separators.append(line)
            self._layout.addWidget(line)

        self._layout.addStretch()

    def selected_titles(self) -> list[Title]:
        return [row.title for row in self._rows if row.is_checked()]


class ProgressPanel(QWidget):
    """Progress bar with status label and ETA."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Status row
        status_row = QHBoxLayout()
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("font-weight: bold;")
        status_row.addWidget(self.status_label)
        self.eta_label = QLabel("")
        self.eta_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        status_row.addWidget(self.eta_label)
        layout.addLayout(status_row)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        layout.addWidget(self.progress_bar)

    def set_progress(self, percent: float, eta: str = ""):
        self.progress_bar.setValue(int(percent * 10))
        if eta:
            self.eta_label.setText(f"ETA: {eta}")

    def set_status(self, text: str):
        self.status_label.setText(text)

    def reset(self):
        self.progress_bar.setValue(0)
        self.status_label.setText("Ready")
        self.eta_label.setText("")


class LogPanel(QWidget):
    """Collapsible log output panel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.toggle_btn = QPushButton("Show Log")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setStyleSheet("text-align: left; padding: 4px 8px;")
        self.toggle_btn.clicked.connect(self._toggle)
        layout.addWidget(self.toggle_btn)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setMaximumBlockCount(5000)
        self.text_edit.setStyleSheet("font-family: 'Menlo', 'Monaco', monospace; font-size: 11px;")
        self.text_edit.hide()
        layout.addWidget(self.text_edit)

    def _toggle(self):
        if self.toggle_btn.isChecked():
            self.text_edit.show()
            self.toggle_btn.setText("Hide Log")
        else:
            self.text_edit.hide()
            self.toggle_btn.setText("Show Log")

    def append(self, text: str):
        self.text_edit.appendPlainText(text)

    def clear(self):
        self.text_edit.clear()
