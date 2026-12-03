"""Pornește interfața: python -m beam_calculator.gui"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .fereastra import FereastraPrincipala


def main() -> int:
    try:  # QtWebEngine (raportul de calcul) trebuie încărcat înainte de QApplication
        from PySide6 import QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    f = FereastraPrincipala()
    f.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
