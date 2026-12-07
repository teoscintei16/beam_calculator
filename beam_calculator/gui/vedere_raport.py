"""Tabul „Raport” al unei grinzi sau deschideri: raportul de calcul generat la cerere (la prima afișare și după
fiecare calcul), cu exportul în PDF / HTML. Fără QtWebEngine, raportul se deschide în browser."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .dialog_raport import exporta_raport, web_disponibil


class VedereRaport(QWidget):
    """`generator()` scrie raportul HTML și întoarce fișierul (sau None, de exemplu fără grinzi)."""

    def __init__(self, generator: Callable[[], Path | None], nume_fisier: Callable[[], str], parent=None):
        super().__init__(parent)
        self.generator = generator
        self.nume_fisier = nume_fisier
        self.cale: Path | None = None
        self.invechit = True
        self.view = None
        self.lbl = QLabel("Raportul se generează la afișare.")
        self.lbl.setProperty("rol", "estompat")
        self.lbl.setWordWrap(True)
        self.btn_actualizeaza = QPushButton("Actualizează")
        self.btn_pdf = QPushButton("Exportă raportul…")
        self.btn_pdf.setProperty("primar", True)
        self.btn_browser = QPushButton("Deschide în browser")
        self.btn_actualizeaza.clicked.connect(self.actualizeaza)
        self.btn_pdf.clicked.connect(self.exporta)
        self.btn_browser.clicked.connect(self.in_browser)
        sus = QHBoxLayout()
        sus.addWidget(self.lbl, 1)
        for b in (self.btn_actualizeaza, self.btn_browser, self.btn_pdf):
            sus.addWidget(b)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.addLayout(sus)
        if web_disponibil():
            from PySide6.QtWebEngineWidgets import QWebEngineView
            self.view = QWebEngineView()
            self._layout.addWidget(self.view, 1)
        else:
            self._layout.addStretch(1)

    def marcheaza_invechit(self) -> None:
        """Datele s-au schimbat: raportul se regenerează la următoarea afișare."""
        self.invechit = True
        if self.isVisible():
            self.actualizeaza()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        if self.invechit:
            self.actualizeaza()

    def actualizeaza(self) -> Path | None:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.cale = self.generator()
        except Exception as e:  # noqa: BLE001 – un raport care nu se poate genera nu oprește interfața
            self.cale = None
            self.lbl.setText(f"Raportul nu s-a putut genera: {e}")
            return None
        finally:
            QApplication.restoreOverrideCursor()
        self.invechit = False
        if self.cale is None:
            self.lbl.setText("Nu există date pentru raport.")
            return None
        if self.view is not None:
            self.view.load(QUrl.fromLocalFile(str(self.cale)))
            self.lbl.setText("Raportul de calcul, actualizat după ultimul calcul.")
        else:
            self.lbl.setText("Raport generat. Vizualizarea în program cere QtWebEngine: „Deschide în browser”.")
        return self.cale

    def _cale_curenta(self) -> Path | None:
        if self.cale is None or self.invechit:
            self.actualizeaza()
        return self.cale

    def in_browser(self) -> None:
        cale = self._cale_curenta()
        if cale is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(cale)))

    def exporta(self, destinatie: str | None = None) -> None:
        cale = self._cale_curenta()
        if cale is None:
            return
        if destinatie is None:
            destinatie, _ = QFileDialog.getSaveFileName(self, "Exportă raportul", self.nume_fisier() + ".pdf",
                                                        "PDF (*.pdf);;HTML (*.html)")
            if not destinatie:
                return
        self.lbl.setText("Se exportă raportul…")
        exporta_raport(cale, destinatie, lambda ok: self.lbl.setText(
            f"Raport salvat: {destinatie}" if ok else f"PDF indisponibil: raportul s-a salvat ca HTML lângă {destinatie}"))
