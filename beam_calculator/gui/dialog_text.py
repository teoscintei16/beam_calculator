"""Un dialog simplu: un text (analiza unei redistribuiri, jurnalul ordinii automate) și câteva butoane de acțiune."""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout


class DialogText(QDialog):
    """`actiuni`: [(cheie, eticheta, activ)]; butonul ales se citește din `actiune` după `exec()`."""

    def __init__(self, titlu: str, text: str, actiuni: list[tuple[str, str, bool]], parent=None):
        super().__init__(parent)
        self.setWindowTitle(titlu)
        self.resize(900, 560)
        self.actiune: str | None = None
        self.text = QTextBrowser()
        f = QFont("Consolas")
        f.setStyleHint(QFont.StyleHint.Monospace)
        self.text.setFont(f)
        self.text.setPlainText(text)
        jos = QHBoxLayout()
        jos.addStretch(1)
        self.butoane = {}
        for cheie, eticheta, activ in actiuni:
            b = QPushButton(eticheta)
            b.setEnabled(activ)
            b.clicked.connect(lambda _=False, c=cheie: self._alege(c))
            jos.addWidget(b)
            self.butoane[cheie] = b
        if actiuni:
            next(iter(self.butoane.values())).setProperty("primar", True)
        inchide = QPushButton("Închide")
        inchide.clicked.connect(self.reject)
        jos.addWidget(inchide)
        l = QVBoxLayout(self)
        l.addWidget(self.text, 1)
        l.addLayout(jos)

    def _alege(self, cheie: str) -> None:
        self.actiune = cheie
        self.accept()
