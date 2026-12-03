"""Pornește interfața: python -m beam_calculator.gui"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .fereastra import FereastraPrincipala


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    f = FereastraPrincipala()
    f.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
