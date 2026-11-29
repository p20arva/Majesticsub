"""Start the Majesticsub desktop application."""

import sys

from PySide6.QtWidgets import QApplication

from . import __version__
from .settings import user_settings
from .theme import apply_theme
from .window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Majesticsub")
    app.setApplicationVersion(__version__)
    apply_theme(app)
    window = MainWindow(user_settings())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
