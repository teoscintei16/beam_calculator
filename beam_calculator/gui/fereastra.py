"""Fereastra principală: datele de intrare în stânga; în dreapta schița etajului (grinzi continue) și rezultatele."""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QScrollArea, QSplitter, QTabWidget

from ..calcul import calculeaza
from ..date_intrare import DateInvalide
from ..etabs.furnizor import SetariEtabs, citeste_grinda, citeste_model, grinzi_pe_etaj
from ..etabs import lanturi
from .formular import PanouIntrari
from .panou_lant import PanouLant
from .rezultate import PanouRezultate

ORGANIZATIE, APLICATIE = "beam_calculator", "Grinzi"


class FereastraPrincipala(QMainWindow):
    def __init__(self, setari: QSettings | None = None):
        super().__init__()
        self.setWindowTitle("Grinzi simple – calcul seismic")
        self.setari = setari or QSettings(ORGANIZATIE, APLICATIE)
        self.sap = None  # SapModel după conectare
        self.avertizari_etabs: list[str] = []
        self.model_lanturi: lanturi.ModelLanturi | None = None  # geometria, citită o dată pe conexiune

        self.intrari = PanouIntrari()
        self.rezultate = PanouRezultate()
        self.lant = PanouLant()
        self.taburi = QTabWidget()
        self.taburi.addTab(self.lant, "Grindă continuă (schița etajului)")
        self.taburi.addTab(self.rezultate, "Rezultate")
        scroll = QScrollArea()
        scroll.setWidget(self.intrari)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(self.intrari.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
        imparte = QSplitter(Qt.Orientation.Horizontal)
        imparte.addWidget(scroll)
        imparte.addWidget(self.taburi)
        imparte.setStretchFactor(1, 1)
        self.setCentralWidget(imparte)
        self.statusBar().showMessage("ETABS: neconectat")

        i = self.intrari
        i.btn_conectare.clicked.connect(lambda: self.conecteaza())
        i.cb_etaj.currentTextChanged.connect(self.schimba_etaj)
        i.btn_citire.clicked.connect(self.citeste)
        i.btn_calcul.clicked.connect(lambda: self.calculeaza())
        self.lant.cere_model.connect(lambda: self.incarca_schita(recitire=True))
        self.lant.citeste_deschidere.connect(self.citeste_deschidere)
        self.lant.etaj_schimbat.connect(self._etaj_din_schita)
        self.lant.reguli_schimbate.connect(self._salveaza_reguli)
        self.lant.perete_schimbat.connect(lambda v: self.setari.setValue("lant/perete_max", v))
        self.lant.sb_perete.setValue(float(self.setari.value("lant/perete_max", lanturi.PERETE_TRAVERSAT_MAX)))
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
        conectat = False
        with self._lucru_etabs("Conectarea la ETABS a eșuat"):
            if sap is None:
                from ..etabs.conexiune import ataseaza
                sap = ataseaza()
            model = citeste_model(sap)
            self.sap = sap
            self.model_lanturi = None
            self.lant.seteaza_model(None)
            self.intrari.incarca_model(
                model, str(self.setari.value("etabs/seism", "")), str(self.setari.value("etabs/grav", ""))
            )
            self.schimba_etaj(self.intrari.cb_etaj.currentText())
            self.statusBar().showMessage(f"ETABS: conectat la {model.fisier}")
            conectat = True
        if conectat:
            self.incarca_schita(tacut=True)

    def schimba_etaj(self, etaj: str) -> None:
        if self.sap is None or not etaj:
            return
        if self.model_lanturi is not None and etaj != self.lant.etaj:
            self.lant.seteaza_etaj(etaj)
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

    def incarca_schita(self, recitire: bool = False, tacut: bool = False) -> None:
        """Citește geometria modelului (~1 s, o dată pe conexiune) și pregătește schițele tuturor etajelor.
        `tacut`: la conectare, o eroare apare în panou, nu într-o fereastră de dialog."""
        if self.sap is None:
            QMessageBox.information(self, "ETABS", "Conectează-te întâi la ETABS.")
            return
        if tacut:
            try:
                self._incarca_schita(recitire)
            except Exception as e:  # noqa: BLE001 – geometria e opțională pentru grinzile simple
                self.lant.lbl_info.setText(f"<span style='color:#b91c1c'>Geometria nu a putut fi citită: {e}</span>"
                                           " – încearcă „Recitește geometria”.")
                self.lant.btn_incarca.setEnabled(True)
            return
        with self._lucru_etabs("Citirea geometriei modelului a eșuat"):
            self._incarca_schita(recitire)

    def _incarca_schita(self, recitire: bool) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self.model_lanturi is None or recitire:
                self.statusBar().showMessage("ETABS: se citește geometria modelului…")
                QApplication.processEvents()
                self.model_lanturi = lanturi.citeste_model_lanturi(self.sap)
            self.lant.seteaza_model(self.model_lanturi, self.intrari.cb_etaj.currentText(), self._reguli())
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(
            f"ETABS: geometria citită, {len(self.lant.scene)} etaje în schiță"
            + (f", {len(self.lant.reguli)} reguli de grinzi continue" if self.lant.reguli else "")
        )

    def _etaj_din_schita(self, etaj: str) -> None:
        if self.intrari.cb_etaj.findText(etaj) >= 0:
            self.intrari.cb_etaj.setCurrentText(etaj)

    def _cheie_reguli(self) -> str:
        fisier = (self.model_lanturi.fisier if self.model_lanturi else "").lower()
        return "reguli_lanturi/" + hashlib.md5(fisier.encode("utf-8")).hexdigest()[:16]

    def _reguli(self) -> list[list[str]]:
        try:
            return json.loads(str(self.setari.value(self._cheie_reguli(), "[]")))
        except (ValueError, TypeError):
            return []

    def _salveaza_reguli(self, reguli: list) -> None:
        self.setari.setValue(self._cheie_reguli(), json.dumps(reguli, ensure_ascii=False))

    def citeste_deschidere(self, lant, index: int) -> None:
        i = self.intrari
        setari = SetariEtabs(i.cb_seism.currentText(), i.cb_grav.currentText())
        with self._lucru_etabs(f"Citirea deschiderii {index} a eșuat"):
            d = lanturi.citeste_deschidere(self.sap, self.model_lanturi, lant, index, setari)
            i.incarca_etabs(d)
            self.avertizari_etabs = list(d.avertizari)
            self.rezultate.goleste()
            self.statusBar().showMessage(f"ETABS: citit {d.eticheta} / {d.etaj}, deschiderea {index} din {len(lant.spans)}")

    # ------------------------------------------------------------ calcul

    def calculeaza(self) -> None:
        try:
            r = calculeaza(self.intrari.date_grinda())
        except DateInvalide as e:
            self.rezultate.afiseaza_erori(e.erori)
            self.taburi.setCurrentWidget(self.rezultate)
            return
        self.rezultate.afiseaza(r, self.avertizari_etabs)
        self.taburi.setCurrentWidget(self.rezultate)

    def closeEvent(self, ev) -> None:
        self.intrari.salveaza(self.setari)
        self.setari.setValue("fereastra/geometrie", self.saveGeometry())
        super().closeEvent(ev)
