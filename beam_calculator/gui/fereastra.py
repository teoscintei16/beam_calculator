"""Fereastra principală: datele de intrare în stânga, rezultatele în dreapta."""

from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QScrollArea, QSplitter

from ..calcul import calculeaza
from ..date_intrare import DateInvalide
from ..etabs.furnizor import SetariEtabs, citeste_grinda, citeste_model, grinzi_pe_etaj
from .formular import PanouIntrari
from .rezultate import PanouRezultate

ORGANIZATIE, APLICATIE = "beam_calculator", "Grinzi"


class FereastraPrincipala(QMainWindow):
    def __init__(self, setari: QSettings | None = None):
        super().__init__()
        self.setWindowTitle("Grinzi simple – calcul seismic")
        self.setari = setari or QSettings(ORGANIZATIE, APLICATIE)
        self.sap = None  # SapModel după conectare
        self.avertizari_etabs: list[str] = []

        self.intrari = PanouIntrari()
        self.rezultate = PanouRezultate()
        scroll = QScrollArea()
        scroll.setWidget(self.intrari)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(self.intrari.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
        imparte = QSplitter(Qt.Orientation.Horizontal)
        imparte.addWidget(scroll)
        imparte.addWidget(self.rezultate)
        imparte.setStretchFactor(1, 1)
        self.setCentralWidget(imparte)
        self.statusBar().showMessage("ETABS: neconectat")

        i = self.intrari
        i.btn_conectare.clicked.connect(lambda: self.conecteaza())
        i.cb_etaj.currentTextChanged.connect(self.schimba_etaj)
        i.btn_citire.clicked.connect(self.citeste)
        i.btn_calcul.clicked.connect(lambda: self.calculeaza())
        calcul = QAction("Calculează", self)
        calcul.setShortcut(QKeySequence("F5"))
        calcul.triggered.connect(self.calculeaza)
        self.addAction(calcul)

        i.restaureaza(self.setari)
        if self.setari.contains("fereastra/geometrie"):
            self.restoreGeometry(self.setari.value("fereastra/geometrie"))
        else:
            self.resize(1400, 900)

    # ------------------------------------------------------------ ETABS

    @contextmanager
    def _lucru_etabs(self, ce: str):
        """Cursor de așteptare și mesaj de eroare pentru orice apel ETABS."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            yield
        except Exception as e:  # EtabsError, COMError dacă ETABS s-a închis etc.
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "ETABS", f"{ce}:\n\n{e}")
            self.statusBar().showMessage(f"ETABS: {ce.lower()} – eroare")
            return
        QApplication.restoreOverrideCursor()

    def conecteaza(self, sap=None) -> None:
        """Se atașează la ETABS-ul deschis (`sap` permite testarea fără ETABS)."""
        with self._lucru_etabs("Conectarea la ETABS a eșuat"):
            if sap is None:
                from ..etabs.conexiune import ataseaza
                sap = ataseaza()
            model = citeste_model(sap)
            self.sap = sap
            self.intrari.incarca_model(
                model, str(self.setari.value("etabs/seism", "")), str(self.setari.value("etabs/grav", ""))
            )
            self.schimba_etaj(self.intrari.cb_etaj.currentText())
            self.statusBar().showMessage(f"ETABS: conectat la {model.fisier}")

    def schimba_etaj(self, etaj: str) -> None:
        if self.sap is None or not etaj:
            return
        with self._lucru_etabs("Lista grinzilor nu a putut fi citită"):
            self.intrari.seteaza_grinzi(grinzi_pe_etaj(self.sap, etaj))

    def citeste(self) -> None:
        i = self.intrari
        eticheta, etaj = i.cb_grinda.currentText().strip(), i.cb_etaj.currentText()
        setari = SetariEtabs(i.cb_seism.currentText(), i.cb_grav.currentText())
        with self._lucru_etabs(f"Citirea grinzii {eticheta} / {etaj} a eșuat"):
            d = citeste_grinda(self.sap, eticheta, etaj, setari)
            i.incarca_etabs(d)
            self.avertizari_etabs = list(d.avertizari)
            self.rezultate.goleste()
            self.statusBar().showMessage(f"ETABS: citit {eticheta} / {etaj}")

    # ------------------------------------------------------------ calcul

    def calculeaza(self) -> None:
        try:
            r = calculeaza(self.intrari.date_grinda())
        except DateInvalide as e:
            self.rezultate.afiseaza_erori(e.erori)
            return
        self.rezultate.afiseaza(r, self.avertizari_etabs)

    def closeEvent(self, ev) -> None:
        self.intrari.salveaza(self.setari)
        self.setari.setValue("fereastra/geometrie", self.saveGeometry())
        super().closeEvent(ev)
