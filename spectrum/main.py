"""Entry point for SpectrumEditor."""

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from spectrum.ui.main_window import MainWindow


def _application_icon() -> QIcon:
    """Load the application icon from source checkout or PyInstaller bundle."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    candidates = []
    if bundle_root:
        candidates.append(Path(bundle_root) / "logo.png")
    candidates.append(Path(__file__).resolve().parents[1] / "logo.png")

    for path in candidates:
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def main():
    """Create and run the application."""
    app = QApplication(sys.argv)
    icon = _application_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    window = MainWindow()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
