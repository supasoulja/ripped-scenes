#!/usr/bin/env python3
"""Ripped Scenes — A DVD ripper for macOS."""

import sys
from PyQt6.QtWidgets import QApplication
from ui.app import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Ripped Scenes")
    app.setOrganizationName("RippedScenes")

    # macOS dark mode support
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
