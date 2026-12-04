"""Vizualizarea raportului de calcul (QtWebEngine) și exportul lui în PDF / HTML.

Raportul e un fișier HTML (formulele sunt SVG-uri generate cu matplotlib.mathtext, vezi
`beam_calculator.raport`); se încarcă din fișier, nu cu `setHtml`, care are o limită de 2 MB.
Dacă QtWebEngine lipsește, raportul se deschide în browserul implicit.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from ..proiect import GrindaProiect, Proiect
from ..raport import raport_proiect
from .armare_schita import exporta, scena_deschidere
from .tema import CULORI


def schite_svg(grinzi: list[GrindaProiect], director: Path, deschideri: dict | None = None) -> dict:
    """Schița armării fiecărei deschideri (sau doar a celor din `deschideri`: id → indici), ca text SVG
    (tema deschisă, pentru tipar)."""
    c = CULORI["deschisa"]
    out = {}
    for g in grinzi:
        titlu = g.titlu + (f" · {g.etaj}" if g.etaj else "")
        for i, d in enumerate(g.deschideri):
            if deschideri and g.id in deschideri and i not in deschideri[g.id]:
                continue
            cale = director / f"schita_{g.id}_{i}.svg"
            try:
                exporta(scena_deschidere(d, g.materiale, c, f"{titlu} – D{d.index} · {d.eticheta}", d.rezultat), cale,
                        latime=1600, fundal=c["desen_fundal"])
                out[(g.id, i)] = cale.read_text(encoding="utf-8")
            except Exception:  # o schiță care nu se poate desena nu oprește raportul
                continue
    return out


def genereaza(proiect: Proiect, grinzi: list[GrindaProiect], cale: Path, cu_schite: bool = True,
              deschideri: dict | None = None, titlu: str | None = None) -> Path:
    """Raportul HTML al grinzilor (opțional doar unele deschideri: id → indici) în fișierul `cale`."""
    with tempfile.TemporaryDirectory() as tmp:
        schite = schite_svg(grinzi, Path(tmp), deschideri) if cu_schite else None
        html = (raport_proiect(proiect, grinzi, schite, deschideri=deschideri) if titlu is None else
                raport_proiect(proiect, grinzi, schite, titlu=titlu, deschideri=deschideri))
    cale.write_text(html, encoding="utf-8")
    return cale


class DialogRaport(QDialog):
    def __init__(self, cale_html: Path, titlu: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWebEngineWidgets import QWebEngineView  # încărcat doar la nevoie

        self.cale = Path(cale_html)
        self.setWindowTitle(titlu)
        self.resize(1000, 900)
        self.view = QWebEngineView()
        self.view.load(QUrl.fromLocalFile(str(self.cale)))
        self.view.page().pdfPrintingFinished.connect(self._pdf_gata)
        self.lbl = QLabel()
        self.lbl.setProperty("rol", "estompat")
        b_pdf = QPushButton("Exportă PDF…")
        b_pdf.setProperty("primar", True)
        b_html = QPushButton("Salvează HTML…")
        b_browser = QPushButton("Deschide în browser")
        b_inchide = QPushButton("Închide")
        b_pdf.clicked.connect(lambda: self.exporta_pdf())
        b_html.clicked.connect(self._salveaza_html)
        b_browser.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.cale))))
        b_inchide.clicked.connect(self.accept)
        jos = QHBoxLayout()
        jos.addWidget(self.lbl, 1)
        for b in (b_browser, b_html, b_pdf, b_inchide):
            jos.addWidget(b)
        l = QVBoxLayout(self)
        l.addWidget(self.view, 1)
        l.addLayout(jos)

    def exporta_pdf(self, cale: str | None = None) -> None:
        if cale is None:
            cale, _ = QFileDialog.getSaveFileName(self, "Exportă raportul", str(self.cale.with_suffix(".pdf").name),
                                                  "PDF (*.pdf)")
            if not cale:
                return
        layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))
        self.lbl.setText("Se generează PDF-ul…")
        self.view.page().printToPdf(cale, layout)

    def _pdf_gata(self, cale: str, ok: bool) -> None:
        self.lbl.setText(f"PDF salvat: {cale}" if ok else "PDF-ul nu a putut fi salvat")
        if ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(cale))

    def _salveaza_html(self) -> None:
        cale, _ = QFileDialog.getSaveFileName(self, "Salvează raportul", self.cale.name, "HTML (*.html)")
        if cale:
            Path(cale).write_text(self.cale.read_text(encoding="utf-8"), encoding="utf-8")
            self.lbl.setText(f"HTML salvat: {cale}")


def cale_raport(titlu: str) -> Path:
    """Fișierul temporar al raportului (directorul temporar al sistemului)."""
    director = Path(tempfile.gettempdir()) / "beam_calculator_rapoarte"
    director.mkdir(exist_ok=True)
    return director / ("raport_" + "".join(ch if ch.isalnum() else "_" for ch in titlu)[:60] + ".html")


def web_disponibil() -> bool:
    """QtWebEngine se poate folosi doar dacă a fost încărcat înainte de QApplication (vezi `__main__`)."""
    import sys
    return "PySide6.QtWebEngineWidgets" in sys.modules


_PAGINI_PDF: list = []  # paginile care tipăresc (altfel le șterge colectorul înainte de final)


def exporta_raport(cale_html: Path, destinatie: str | Path, gata=None) -> bool:
    """Raportul generat (HTML) salvat ca HTML sau, după extensie, ca PDF A4 (QtWebEngine, asincron: `gata(ok)` la
    final). Fără QtWebEngine, un PDF cerut devine HTML lângă el; întoarce False în acest caz."""
    destinatie = Path(destinatie)
    if destinatie.suffix.lower() != ".pdf":
        destinatie.write_text(Path(cale_html).read_text(encoding="utf-8"), encoding="utf-8")
        if gata:
            gata(True)
        return True
    if not web_disponibil():
        destinatie.with_suffix(".html").write_text(Path(cale_html).read_text(encoding="utf-8"), encoding="utf-8")
        if gata:
            gata(False)
        return False
    from PySide6.QtWebEngineCore import QWebEnginePage
    pagina = QWebEnginePage()
    _PAGINI_PDF.append(pagina)
    layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))

    def incarcat(ok: bool) -> None:
        if ok:
            pagina.printToPdf(str(destinatie), layout)
        else:
            terminat(str(destinatie), False)

    def terminat(_cale: str, ok: bool) -> None:
        if pagina in _PAGINI_PDF:
            _PAGINI_PDF.remove(pagina)
        pagina.deleteLater()
        if gata:
            gata(ok)

    pagina.loadFinished.connect(incarcat)
    pagina.pdfPrintingFinished.connect(terminat)
    pagina.load(QUrl.fromLocalFile(str(Path(cale_html).resolve())))
    return True


def arata(cale: Path, titlu: str, parent=None) -> None:
    """Arată raportul generat; fără QtWebEngine, îl deschide în browserul implicit."""
    try:
        DialogRaport(cale, titlu, parent).exec()
    except ImportError:
        QMessageBox.information(parent, "Raport", "QtWebEngine nu e disponibil: raportul se deschide în browser.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(cale)))
