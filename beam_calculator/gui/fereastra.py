"""Fereastra principală.

- bara de sus: proiectul (nou / deschide / salvează), conexiunea ETABS și combinațiile, tema;
- stânga: lista proiectului (grinzile și deschiderile lor, cu starea verificărilor);
- centru, pe taburi: „Schița etajului” (alegerea grinzilor simple sau continue) și câte un tab pentru
  fiecare grindă deschisă, cu sub-taburi pe deschideri.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import fields, replace
from pathlib import Path

from PySide6.QtCore import QSettings, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSizePolicy,
    QStyle,
    QTabBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from ..etabs import lanturi
from ..etabs.furnizor import SetariEtabs, citeste_model
from ..proiect import (
    EXTENSIE,
    MATERIALE_IMPLICITE,
    GrindaProiect,
    Proiect,
    cheie_grinda,
    deschideri_manuale,
    importa_grinzi,
    inlocuieste_grinzi,
    proiect_cu_grinzi,
    suprapuneri_lant,
    text_suprascris,
)
from ..propunere import Reguli, aplica
from . import setari_program as sp
from .widgeturi import blocheaza_rotita
from .dialog_import import DialogAlegeGrinzi
from .dialog_propunere import DialogPropunere
from .dialog_reguli import DialogReguli
from .dialoguri import DialogGrindaManuala, DialogIgnorate
from .panou_lant import PanouLant
from ..avertizari import stare, stare_grinda
from .panou_avertizari import PanouAvertizari
from .tab_grinda import CULOARE_STARE, SIMBOL_STARE, TabGrinda
from .tema import MODURI, tema

ORGANIZATIE, APLICATIE = "beam_calculator", "Grinzi"
FILTRU = f"Proiect grinzi (*{EXTENSIE});;Toate fișierele (*)"
FILTRU_SETARI = "Setări Grinzi (*.json);;Toate fișierele (*)"


class FereastraPrincipala(QMainWindow):
    def __init__(self, setari: QSettings | None = None):
        super().__init__()
        blocheaza_rotita()  # rotița mouse-ului nu mai schimbă valorile câmpurilor (derulează formularul)
        self.setari = setari or QSettings(ORGANIZATIE, APLICATIE)
        self.sap = None  # SapModel după conectare
        self.model_lanturi: lanturi.ModelLanturi | None = None  # geometria, citită o dată pe conexiune
        self.proiect = Proiect(ignorate=self._ignorate_implicite(), antet=self.antet_implicit())
        self.cale: Path | None = None
        self.modificat = False
        self.intreaba_la_inchidere = True  # testele o opresc
        # previzualizarea înainte de suprascriere: testele dau răspunsul (True / False) fără dialog
        self.previzualizare_automata: bool | None = None
        self.ultima_previzualizare: dict | None = None
        self.taburi_grinzi: dict[str, TabGrinda] = {}

        self.lant = PanouLant()
        self.taburi = QTabWidget()
        self.taburi.setTabsClosable(True)
        self.taburi.setMovable(True)
        self.taburi.setDocumentMode(True)
        self.taburi.addTab(self.lant, "Schița etajului")
        self.taburi.tabBar().setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        self.taburi.tabCloseRequested.connect(self._inchide_tab)
        self.setCentralWidget(self.taburi)

        self._bara_sus()
        self._lista_proiect()
        self._meniuri()
        self.statusBar().showMessage("ETABS: neconectat")

        self.lant.cere_model.connect(lambda: self.incarca_schita(recitire=True))
        self.lant.deschide_lant.connect(self.deschide_lant)
        self.lant.cere_pachete.connect(self.creeaza_pachete)
        self.lant.reguli_schimbate.connect(self._reguli_schimbate)
        self.lant.perete_schimbat.connect(self._perete_schimbat)
        try:
            perete = float(self.setari.value("lant/perete_max", lanturi.PERETE_TRAVERSAT_MAX))
        except (TypeError, ValueError):
            perete = lanturi.PERETE_TRAVERSAT_MAX
        self.lant.sb_perete.setValue(perete)
        self.proiect.perete_max = self.lant.sb_perete.value()

        self.schimba_tema(str(self.setari.value("interfata/tema", "auto")), memoreaza=False)
        if self.setari.contains("fereastra/geometrie"):
            self.restoreGeometry(self.setari.value("fereastra/geometrie"))
        else:
            self.resize(1500, 950)
        self._actualizeaza_titlu()

    # ------------------------------------------------------------ construcție

    def _bara_sus(self) -> None:
        b = QToolBar("Principală")
        b.setObjectName("bara_principala")
        b.setMovable(False)
        b.setIconSize(QSize(18, 18))
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(b)
        st = self.style()
        self.act_nou = QAction(st.standardIcon(QStyle.StandardPixmap.SP_FileIcon), "Nou", self)
        self.act_deschide = QAction(st.standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton), "Deschide…", self)
        self.act_salveaza = QAction(st.standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton), "Salvează", self)
        self.act_salveaza_ca = QAction("Salvează ca…", self)
        self.act_nou.setShortcut(QKeySequence.StandardKey.New)
        self.act_deschide.setShortcut(QKeySequence.StandardKey.Open)
        self.act_salveaza.setShortcut(QKeySequence.StandardKey.Save)
        self.act_salveaza_ca.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.act_nou.triggered.connect(self.proiect_nou)
        self.act_deschide.triggered.connect(lambda: self.deschide_proiect())
        self.act_salveaza.triggered.connect(lambda: self.salveaza())
        self.act_salveaza_ca.triggered.connect(lambda: self.salveaza(ca=True))
        for a in (self.act_nou, self.act_deschide, self.act_salveaza):
            b.addAction(a)
        b.addSeparator()
        self.act_propune_tot = QAction(st.standardIcon(QStyle.StandardPixmap.SP_BrowserReload),
                                       "Propune și calculează tot", self)
        self.act_propune_tot.setShortcut(QKeySequence("Ctrl+Shift+R"))
        self.act_propune_tot.setToolTip("Propunerea de armare pentru toate grinzile proiectului (cu redistribuirile "
                                        "automate unde nu ajunge), apoi calculul tuturor (Ctrl+Shift+R)")
        self.act_propune_tot.triggered.connect(lambda: self.propune_si_calculeaza_tot())
        b.addAction(self.act_propune_tot)
        b.addSeparator()

        self.btn_conectare = QPushButton("Conectează la ETABS")
        self.btn_conectare.setProperty("primar", True)
        self.btn_conectare.clicked.connect(lambda: self.conecteaza())
        self.lbl_model = QLabel("neconectat")
        self.lbl_model.setProperty("rol", "estompat")
        self.cb_seism, self.cb_grav = QComboBox(), QComboBox()
        for cb in (self.cb_seism, self.cb_grav):
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)
            cb.setEnabled(False)
            cb.activated.connect(self._combinatii_schimbate)
        self.cb_seism.setPlaceholderText("Alege combinația pentru M")
        self.cb_grav.setPlaceholderText("Alege combinația pentru V_G")
        self.cb_seism.setToolTip("Combinația ETABS din care se citesc M max / M min.")
        self.cb_grav.setToolTip("Combinația din care se ia V_G (gravitațională din gruparea seismică)")
        b.addWidget(self.btn_conectare)
        b.addWidget(_spatiere(6))
        b.addWidget(self.lbl_model)
        b.addSeparator()
        b.addWidget(QLabel(" M din "))
        b.addWidget(self.cb_seism)
        b.addWidget(QLabel("  V_G din "))
        b.addWidget(self.cb_grav)
        spatiu = QWidget()
        spatiu.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        b.addWidget(spatiu)
        self.btn_tema = QToolButton()
        self.btn_tema.setText("◐  Temă")
        self.btn_tema.setToolTip("Tema deschisă / închisă (Ctrl+T comută)")
        self.btn_tema.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.addWidget(self.btn_tema)

    def _lista_proiect(self) -> None:
        self.arbore = QTreeWidget()
        self.arbore.setHeaderLabels(["Grindă / deschidere", "Stare"])
        self.arbore.setRootIsDecorated(True)
        self.arbore.setColumnWidth(0, 190)
        self.arbore.itemActivated.connect(self._element_ales)
        self.arbore.itemClicked.connect(self._element_ales)
        self.arbore.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arbore.customContextMenuRequested.connect(self._meniu_arbore)
        dock = QDockWidget("Proiect", self)
        dock.setObjectName("dock_proiect")
        dock.setWidget(self.arbore)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        self.resizeDocks([dock], [250], Qt.Orientation.Horizontal)
        self.dock = dock
        self.avertizari = PanouAvertizari()
        self.avertizari.ales.connect(self._avertizare_aleasa)
        dock = QDockWidget("Avertizări", self)
        dock.setObjectName("dock_avertizari")
        dock.setWidget(self.avertizari)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.resizeDocks([dock], [160], Qt.Orientation.Vertical)
        self.dock_avertizari = dock

    def _meniuri(self) -> None:
        m = self.menuBar().addMenu("&Fișier")
        for a in (self.act_nou, self.act_deschide, self.act_salveaza, self.act_salveaza_ca):
            m.addAction(a)
        self.meniu_recente = m.addMenu("Proiecte recente")
        self._actualizeaza_recente()
        m.addSeparator()
        m.addAction("Importă grinzi din alt proiect…", QKeySequence("Ctrl+I"), lambda: self.importa_grinzi())
        m.addAction("Exportă grinzi ca proiect nou…", lambda: self.exporta_grinzi())
        m.addSeparator()
        m.addAction("Exportă schița…", QKeySequence("Ctrl+E"), self._exporta_curent)
        m.addAction("Raport de calcul – grinda curentă…", QKeySequence("Ctrl+P"), lambda: self.raport())
        m.addAction("Raport de calcul – tot proiectul…", QKeySequence("Ctrl+Shift+P"), lambda: self.raport(tot=True))
        m.addSeparator()
        m.addAction("Ieșire", QKeySequence.StandardKey.Quit, self.close)

        g = self.menuBar().addMenu("&Grindă")
        g.addAction("Grindă nouă, introdusă manual…", QKeySequence("Ctrl+M"), self.grinda_manuala)
        g.addSeparator()
        g.addAction("Calculează deschiderea curentă", QKeySequence("F5"), self.calculeaza)
        g.addAction("Calculează toate grinzile", QKeySequence("Shift+F5"), self.calculeaza_tot)
        g.addSeparator()
        g.addAction("Propune armarea…", QKeySequence("Ctrl+R"), lambda: self.propune_armarea())
        g.addAction(self.act_propune_tot)
        g.addAction("Redistribuire pe verticală…", lambda: self.redistribuie_vertical())
        g.addAction("Redistribuire în plan…", lambda: self.redistribuie_in_plan())
        g.addAction("Redistribuiri automate (în ordine)…", lambda: self.redistribuie_automat())
        g.addSeparator()
        g.addAction("Închide tabul", QKeySequence("Ctrl+W"), lambda: self._inchide_tab(self.taburi.currentIndex()))
        g.addAction("Șterge grinda din proiect…", self.sterge_grinda_curenta)

        s = self.menuBar().addMenu("&Setări")
        s.addAction("Bare ignorate (dummy)…", self.alege_ignorate)
        s.addAction("Reguli de armare…", lambda: self.editeaza_reguli())
        s.addAction("Chestionarul preferințelor de armare…", self.deschide_chestionar)
        s.addAction("Chestionar — grinzi continue…", lambda: self.deschide_chestionar(continua=True))
        s.addAction("Date pentru raport…", self.editeaza_antet)
        s.addAction("Recitește geometria din ETABS", lambda: self.incarca_schita(recitire=True))
        s.addSeparator()
        s.addAction("Materialele grinzii curente devin implicite", self.seteaza_materiale_implicite)
        s.addSeparator()
        s.addAction("Exportă setările programului…", lambda: self.exporta_setarile())
        s.addAction("Importă setările programului…", lambda: self.importa_setarile())
        s.addAction("Resetează setările programului…", lambda: self.reseteaza_setarile())

        v = self.menuBar().addMenu("&Vizualizare")
        meniu_tema = v.addMenu("Temă")
        self._actiuni_tema = QActionGroup(self)
        for cheie, text in MODURI.items():
            a = meniu_tema.addAction(text)
            a.setCheckable(True)
            a.setData(cheie)
            self._actiuni_tema.addAction(a)
            a.triggered.connect(lambda _=False, k=cheie: self.schimba_tema(k))
        v.addAction("Comută tema deschisă / închisă", QKeySequence("Ctrl+T"), self.comuta_tema)
        v.addSeparator()
        v.addAction(self.dock.toggleViewAction())
        a = self.dock_avertizari.toggleViewAction()
        a.setText("Avertizări")
        a.setShortcut(QKeySequence("Ctrl+Shift+A"))
        v.addAction(a)
        self.btn_tema.setMenu(meniu_tema)

    # ------------------------------------------------------------ temă

    def deschide_chestionar(self, continua=False) -> None:
        import sys
        from PySide6.QtCore import QProcess
        import importlib.util
        if importlib.util.find_spec('numpy') is None:
            QMessageBox.information(self, 'Chestionar', 'Instalează dependențele: python -m pip install -e ".[chestionar]"')
            return
        args=['-m','beam_calculator.chestionar']+(['--mod','continua'] if continua else [])
        ok, _ = QProcess.startDetached(sys.executable, args,
                                      str(Path(__file__).resolve().parents[2]))
        if not ok:
            QMessageBox.warning(self, 'Chestionar', 'Nu am putut porni chestionarul.')

    def schimba_tema(self, mod: str, memoreaza: bool = True) -> None:
        tema().aplica(mod)
        if memoreaza:
            self.setari.setValue("interfata/tema", tema().mod)
        for a in self._actiuni_tema.actions():
            a.setChecked(a.data() == tema().mod)
        self._actualizeaza_arbore()

    def comuta_tema(self) -> None:
        self.schimba_tema("deschisa" if tema().inchisa else "inchisa")

    # ------------------------------------------------------------ ETABS

    @contextmanager
    def _lucru_etabs(self, ce: str):
        """Cursor de așteptare și mesaj de eroare pentru orice apel ETABS."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            yield
        except Exception as e:  # noqa: BLE001 – EtabsError, COMError dacă ETABS s-a închis etc.
            QApplication.restoreOverrideCursor()
            self.statusBar().showMessage(f"ETABS: {ce.lower()}")
            QMessageBox.warning(self, "ETABS", f"{ce}:\n\n{e}")
            return
        QApplication.restoreOverrideCursor()

    def setari_etabs(self) -> SetariEtabs:
        return SetariEtabs(self.cb_seism.currentText(), self.cb_grav.currentText(),
                           eforturi_reazem=self.proiect.eforturi_reazem)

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
            self.lbl_model.setText(Path(model.fisier).name or model.fisier)
            self.lbl_model.setToolTip(model.fisier)
            for cb, ales in (
                (self.cb_seism, self.proiect.combinatie_seismica),
                (self.cb_grav, self.proiect.combinatie_gravitationala),
            ):
                cb.blockSignals(True)
                cb.clear()
                cb.addItems(model.combinatii)  # toate combinațiile modelului
                cb.setCurrentIndex(cb.findText(ales))
                cb.setEnabled(True)
                cb.blockSignals(False)
            are_grinzi_etabs = any(g.sursa == "etabs" for g in self.proiect.grinzi)
            if not are_grinzi_etabs:
                self.proiect.combinatie_seismica = self.cb_seism.currentText()
                self.proiect.combinatie_gravitationala = self.cb_grav.currentText()
            if not self.proiect.model_etabs:
                self.proiect.model_etabs = model.fisier
            self.proiect.etaje = list(model.etaje)  # ordinea etajelor (redistribuirea pe verticală)
            self.btn_conectare.setText("Reconectează")
            self.btn_conectare.setProperty("primar", False)
            self.btn_conectare.style().unpolish(self.btn_conectare)
            self.btn_conectare.style().polish(self.btn_conectare)
            self.statusBar().showMessage(f"ETABS: conectat la {model.fisier}")
            conectat = True
        if conectat:
            self.incarca_schita(tacut=True)
            if are_grinzi_etabs and self.model_lanturi is not None:
                self._combinatii_schimbate()

    def _combinatii_schimbate(self) -> None:
        if not self.cb_seism.isEnabled() or self.sap is None:
            return
        from ..etabs.citire import combinatii
        from ..etabs.conexiune import EtabsError
        from ..redistribuire_automata import anuleaza_pentru

        proiect = self.proiect
        vechi = SetariEtabs(proiect.combinatie_seismica, proiect.combinatie_gravitationala,
                            eforturi_reazem=proiect.eforturi_reazem)
        nou = self.setari_etabs()
        if not nou.combinatie_seismica or not nou.combinatie_gravitationala:
            self.statusBar().showMessage("Alege combinațiile ETABS pentru M și V_G.")
            return
        if nou == vechi:
            return

        grinzi = [g for g in proiect.grinzi if g.sursa == "etabs"]
        actualizate = []
        eroare = ""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            disponibile = set(combinatii(self.sap))
            if not {nou.combinatie_seismica, nou.combinatie_gravitationala} <= disponibile:
                raise EtabsError("Alege combinații existente în modelul ETABS.")
            if grinzi and self.model_lanturi is None:
                raise EtabsError("Așteaptă citirea geometriei modelului.")
            if grinzi and proiect.model_etabs and Path(proiect.model_etabs) != Path(self.lbl_model.toolTip()):
                raise EtabsError("Grinzile proiectului provin din alt model ETABS.")
            self._sincronizeaza()
            for g in grinzi:
                copie = deepcopy(g)
                lanturi.reciteste_grinda(self.sap, self.model_lanturi, copie, nou)
                actualizate.append(copie)
        except Exception as e:  # noqa: BLE001 – include erorile COM
            eroare = str(e) or type(e).__name__
        finally:
            QApplication.restoreOverrideCursor()
        if eroare:
            with QSignalBlocker(self.cb_seism), QSignalBlocker(self.cb_grav):
                self.cb_seism.setCurrentIndex(self.cb_seism.findText(vechi.combinatie_seismica))
                self.cb_grav.setCurrentIndex(self.cb_grav.findText(vechi.combinatie_gravitationala))
            QMessageBox.warning(self, "Combinații ETABS", eroare)
            return

        for g, actualizata in zip(grinzi, actualizate):
            g.deschideri = actualizata.deschideri
            g.lant_id, g.membri = actualizata.lant_id, actualizata.membri
            g.avertizari, g.pozitie = actualizata.avertizari, actualizata.pozitie
        anulate = anuleaza_pentru(proiect, grinzi)
        proiect.combinatie_seismica = nou.combinatie_seismica
        proiect.combinatie_gravitationala = nou.combinatie_gravitationala
        self.setari.setValue("etabs/seism", nou.combinatie_seismica)
        self.setari.setValue("etabs/grav", nou.combinatie_gravitationala)
        self._recalculeaza({g.id: g for g in [*grinzi, *anulate]}.values())
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        mesaj = f"Combinații aplicate. Recalculate {len(grinzi)} grinzi din ETABS."
        if anulate:
            mesaj += f" Redistribuiri anulate pe {len(anulate)} grinzi."
        self.statusBar().showMessage(mesaj)

    def incarca_schita(self, recitire: bool = False, tacut: bool = False) -> None:
        """Citește geometria modelului (~1 s, o dată pe conexiune) și pregătește schițele tuturor etajelor.
        `tacut`: la conectare, o eroare apare în panou, nu într-o fereastră de dialog."""
        if self.sap is None:
            QMessageBox.information(self, "ETABS", "Conectează-te întâi la ETABS.")
            return
        if tacut:
            try:
                self._incarca_schita(recitire)
            except Exception as e:  # noqa: BLE001 – geometria e opțională
                self.lant.lbl_info.setText(f"<span style='color:{tema().c['eroare']}'>Geometria nu a putut fi "
                                           f"citită: {e}</span> – încearcă „Recitește geometria”.")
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
                tol = lanturi.toleranta(self.proiect.perete_max,
                                        doar_stalpi_pereti=self.proiect.continuitate_doar_stalpi_pereti)
                self.model_lanturi = lanturi.citeste_model_lanturi(self.sap, tol)
            self.model_lanturi.ignorate = list(self.proiect.ignorate)
            reguli = self.proiect.reguli or self._reguli_salvate()
            self.lant.seteaza_model(self.model_lanturi, self.lant.etaj, reguli)
            self.proiect.reguli = [list(r) for r in self.lant.reguli]
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(
            f"ETABS: geometria citită, {len(self.lant.scene)} etaje în schiță"
            + (f", {len(self.lant.reguli)} reguli de grinzi continue" if self.lant.reguli else "")
        )

    def _cheie_reguli(self) -> str:
        fisier = (self.model_lanturi.fisier if self.model_lanturi else "").lower()
        return "reguli_lanturi/" + hashlib.md5(fisier.encode("utf-8")).hexdigest()[:16]

    def _reguli_salvate(self) -> list[list[str]]:
        try:
            return json.loads(str(self.setari.value(self._cheie_reguli(), "[]")))
        except (ValueError, TypeError):
            return []

    def _reguli_schimbate(self, reguli: list) -> None:
        self.proiect.reguli = [list(r) for r in reguli]
        self.setari.setValue(self._cheie_reguli(), json.dumps([list(r) for r in reguli], ensure_ascii=False))
        self._seteaza_modificat()

    def _perete_schimbat(self, v: float) -> None:
        self.proiect.perete_max = v
        self.setari.setValue("lant/perete_max", v)
        self._seteaza_modificat()
        if any(g.sursa == "etabs" for g in self.proiect.grinzi):
            self.statusBar().showMessage("Pragul se aplică detecției. Recitește grinzile ETABS pentru a le actualiza.")

    def _ignorate_implicite(self) -> list[str]:
        try:
            return list(json.loads(str(self.setari.value("lant/ignorate",
                                                         json.dumps(list(lanturi.IGNORATE_IMPLICIT))))))
        except (ValueError, TypeError):
            return list(lanturi.IGNORATE_IMPLICIT)

    def alege_ignorate(self) -> None:
        sectiuni = self.model_lanturi.sectiuni_grinzi() if self.model_lanturi else []
        d = DialogIgnorate(self.proiect.ignorate, sectiuni, self)
        if d.exec():
            self.seteaza_ignorate(d.sabloane())

    def seteaza_ignorate(self, sabloane: list[str]) -> None:
        self.proiect.ignorate = list(sabloane)
        self.setari.setValue("lant/ignorate", json.dumps(self.proiect.ignorate, ensure_ascii=False))
        self.lant.seteaza_ignorate(self.proiect.ignorate)
        self._seteaza_modificat()
        self.statusBar().showMessage("Bare ignorate: " + (", ".join(sabloane) or "niciuna"))

    # ------------------------------------------------------------ grinzi

    def _materiale_implicite(self) -> dict:
        try:
            m = json.loads(str(self.setari.value("materiale/implicite", "{}")))
            return {**MATERIALE_IMPLICITE, **(m if isinstance(m, dict) else {})}
        except (ValueError, TypeError):
            return dict(MATERIALE_IMPLICITE)

    def deschide_lant(self, lant) -> TabGrinda | None:
        """Grinda (simplă sau continuă) aleasă în schiță: toate deschiderile ei, citite din ETABS, într-un tab."""
        existenta = next((g for g in self.proiect.grinzi if g.lant_id == lant.id and g.etaj == lant.story), None)
        if existenta is not None:
            return self.arata_grinda(existenta.id)
        if self.sap is None or self.model_lanturi is None:
            QMessageBox.information(self, "ETABS", "Conectează-te întâi la ETABS.")
            return None
        setari = self.setari_etabs()
        if not (setari.combinatie_seismica and setari.combinatie_gravitationala):
            self.statusBar().showMessage("Alege combinațiile ETABS pentru M și V_G înainte de citire.")
            return None
        vechi, conflicte = suprapuneri_lant(self.proiect, lant.id, lant.story)
        if conflicte:
            QMessageBox.warning(self, "ETABS", f"{self.model_lanturi.titlu(lant)} / {lant.story} nu se citește: "
                                + "; ".join(m for _, m in conflicte) + ".")
            return None
        tab = None
        with self._lucru_etabs("Citirea grinzii din ETABS a eșuat"):
            g = lanturi.grinda_din_lant(self.sap, self.model_lanturi, lant, setari,
                                        self._materiale_implicite())
            if vechi and not self._previzualizeaza_inlocuirea(g, vechi):
                self.statusBar().showMessage(f"{g.titlu} / {g.etaj} nu s-a citit: grinzile existente au rămas "
                                             "neschimbate.")
                return None
            inlocuire = self._adauga_din_lant(g, vechi)
            tab = self.arata_grinda(g.id)
            self._seteaza_modificat()
            self._actualizeaza_arbore()
            self.statusBar().showMessage(inlocuire or f"ETABS: citită grinda {g.titlu} / {g.etaj}, "
                                                      f"{len(g.deschideri)} deschideri")
        return tab

    def _previzualizeaza_inlocuirea(self, g: GrindaProiect, vechi: list[GrindaProiect]) -> bool:
        candidat = deepcopy(self.proiect)
        inlocuieste_grinzi(candidat, [candidat.grinda(x.id) for x in vechi], deepcopy(g))
        return self.previzualizeaza(
            "Înlocuiește grinzile importate separat", candidat, "Înlocuiește",
            f"{g.titlu} / {g.etaj} cuprinde {'grinda importată' if len(vechi) == 1 else 'grinzile importate'} "
            "separat de mai jos. Dacă o citești, le înlocuiește: armarea lor se pierde, iar redistribuirile "
            "legate de ele se anulează.")

    # ------------------------------------------------------------ previzualizare

    def previzualizeaza(self, titlu: str, candidat: Proiect, aplica: str = "Aplică", intro: str = "") -> bool:
        """Ce s-ar schimba dacă proiectul ar deveni `candidat` (aceeași comparație ca `--simulare` din CLI:
        grinzi adăugate / șterse / înlocuite, armare, etrieri, eforturi, verdict). True = utilizatorul aplică."""
        from ..calcul_grinda import calculeaza_grinda
        from ..diferente import diferente_proiect, text_diferente
        from ..redistribuire import prag_din_reguli

        def recalculeaza(pr, g):
            calculeaza_grinda(g, *prag_din_reguli(pr.reguli_armare), reguli=pr.reguli_armare)

        self._sincronizeaza()
        dif = diferente_proiect(self.proiect, candidat, recalculeaza)
        self.ultima_previzualizare = dif
        if self.previzualizare_automata is not None:  # testele: răspunsul fără dialog
            return self.previzualizare_automata
        from .dialog_text import DialogText
        dlg = DialogText(titlu, (intro + "\n\n" if intro else "") + "Ce se schimbă:\n" + text_diferente(dif),
                         [("aplica", aplica, True)], self)
        dlg.exec()
        return dlg.actiune == "aplica"

    def _adauga_din_lant(self, g: GrindaProiect, vechi: list[GrindaProiect]) -> str | None:
        """Adaugă grinda citită dintr-un lanț; dacă lanțul conține grinzi importate separat, le înlocuiește (cu
        tabul lor) și întoarce avertizarea cu ce s-a suprascris (aceeași regulă ca `etabs importa` din CLI)."""
        if not vechi:
            self.proiect.grinzi.append(g)
            return None
        for x in vechi:
            t = self.taburi_grinzi.pop(x.id, None)
            if t is not None:
                self.taburi.removeTab(self.taburi.indexOf(t))
                t.deleteLater()
        text, atinse = inlocuieste_grinzi(self.proiect, vechi, g)
        self._recalculeaza(atinse)
        return text

    def _previzualizeaza_pachetele(self, cu_inlocuire: list) -> str | None:
        """Lanțurile care ar înlocui grinzi importate separat: „inlocuieste”, „sari” (doar celelalte) sau None."""
        L = [f"{len(cu_inlocuire)} {'grindă continuă înlocuiește' if len(cu_inlocuire) == 1 else 'grinzi continue înlocuiesc'}"
             " grinzi importate separat; armarea lor se pierde, iar redistribuirile legate de ele se anulează.", ""]
        for c, vechi in cu_inlocuire:
            L.append(f"⇄ {self.model_lanturi.titlu(c)} / {c.story} înlocuiește {', '.join(g.titlu for g in vechi)}")
            L += [f"    se pierde: {text_suprascris(g)}" for g in vechi]
        self.ultima_previzualizare = {"inlocuite": [(f"{self.model_lanturi.titlu(c)}@{c.story}",
                                                     [g.titlu for g in vechi]) for c, vechi in cu_inlocuire]}
        if self.previzualizare_automata is not None:
            return "inlocuieste" if self.previzualizare_automata else "sari"
        from .dialog_text import DialogText
        dlg = DialogText("Creează pachetele de calcul", "\n".join(L),
                         [("inlocuieste", "Înlocuiește", True), ("sari", "Creează doar grinzile fără înlocuiri", True)],
                         self)
        dlg.exec()
        return dlg.actiune

    def creeaza_pachete(self, lanturi_alese: list) -> list[GrindaProiect]:
        """„Creează pachetele de calcul”: fiecare lanț detectat (grindă simplă sau continuă) devine o grindă a
        proiectului, citită din ETABS, fără tab deschis (apare în lista din stânga). Cele existente se sar."""
        if self.sap is None or self.model_lanturi is None:
            QMessageBox.information(self, "ETABS", "Conectează-te întâi la ETABS.")
            return []
        setari = self.setari_etabs()
        if not (setari.combinatie_seismica and setari.combinatie_gravitationala):
            self.statusBar().showMessage("Alege combinațiile ETABS pentru M și V_G înainte de citire.")
            return []
        existente = {(g.lant_id, g.etaj) for g in self.proiect.grinzi}
        noi = [c for c in lanturi_alese if (c.id, c.story) not in existente]
        cu_inlocuire = []
        for c in noi:
            vechi, conflicte = suprapuneri_lant(self.proiect, c.id, c.story)
            if vechi and not conflicte:
                cu_inlocuire.append((c, vechi))
        if cu_inlocuire:
            alegere = self._previzualizeaza_pachetele(cu_inlocuire)
            if alegere is None:
                return []
            if alegere == "sari":
                sarite = {(c.id, c.story) for c, _ in cu_inlocuire}
                noi = [c for c in noi if (c.id, c.story) not in sarite]
        create: list[GrindaProiect] = []
        erori: list[str] = []
        inlocuiri: list[str] = []
        if noi:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                materiale = self._materiale_implicite()
                for k, c in enumerate(noi, 1):
                    self.statusBar().showMessage(f"ETABS: pachetele de calcul {k}/{len(noi)} "
                                                 f"({self.model_lanturi.titlu(c)} / {c.story})…")
                    QApplication.processEvents()
                    vechi, conflicte = suprapuneri_lant(self.proiect, c.id, c.story)
                    if conflicte:
                        erori.append(f"{self.model_lanturi.titlu(c)} / {c.story}: "
                                     + "; ".join(m for _, m in conflicte))
                        continue
                    try:
                        g = lanturi.grinda_din_lant(self.sap, self.model_lanturi, c, setari, materiale)
                    except Exception as e:  # noqa: BLE001 – o grindă care nu se citește nu oprește restul
                        erori.append(f"{self.model_lanturi.titlu(c)} / {c.story}: {e}")
                        continue
                    if (text := self._adauga_din_lant(g, vechi)):
                        inlocuiri.append(text)
                    create.append(g)
            finally:
                QApplication.restoreOverrideCursor()
        if create:
            self._seteaza_modificat()
            self._actualizeaza_arbore()
        simple = sum(len(g.deschideri) == 1 for g in create)
        self.statusBar().showMessage(
            f"Pachete de calcul: {len(create)} grinzi noi ({len(create) - simple} continue, {simple} simple)"
            + (f", {len(lanturi_alese) - len(noi)} erau deja în proiect" if len(noi) < len(lanturi_alese) else "")
            + (f", {len(inlocuiri)} au înlocuit grinzi importate separat" if inlocuiri else "")
            + (f", {len(erori)} nu s-au putut citi" if erori else ""))
        if inlocuiri:
            QMessageBox.warning(self, "ETABS", "Grinzi importate separat, înlocuite de lanțul complet:\n\n"
                                + "\n\n".join(inlocuiri[:20])
                                + (f"\n… și încă {len(inlocuiri) - 20}" if len(inlocuiri) > 20 else ""))
        if erori:
            QMessageBox.warning(self, "ETABS", "Unele grinzi nu s-au putut citi:\n\n" + "\n".join(erori[:20])
                                + (f"\n… și încă {len(erori) - 20}" if len(erori) > 20 else ""))
        return create

    def grinda_manuala(self) -> TabGrinda | None:
        d = DialogGrindaManuala(self)
        if not d.exec():
            return None
        return self.adauga_grinda_manuala(d.titlu.text().strip() or "Grindă", d.etaj.text().strip(), d.n.value(),
                                          d.L.value())

    def adauga_grinda_manuala(self, titlu: str, etaj: str = "", n: int = 1, L: float = 5.0) -> TabGrinda:
        g = GrindaProiect(titlu=titlu, etaj=etaj, sursa="manual", materiale=self._materiale_implicite(),
                          deschideri=deschideri_manuale(n, L))
        self.proiect.grinzi.append(g)
        self._seteaza_modificat()
        return self.arata_grinda(g.id)

    def arata_grinda(self, id_: str) -> TabGrinda:
        tab = self.taburi_grinzi.get(id_)
        if tab is None:
            g = self.proiect.grinda(id_)
            tab = TabGrinda(g)
            tab.reguli_redistribuire = self._reguli_redistribuire
            tab.genereaza_raport = self._raport_pentru_tab
            tab.proiect = lambda: self.proiect
            tab.grinzi_deschise = lambda: set(self.taburi_grinzi)
            tab.redistribuire_aplicata.connect(self._dupa_transfer_manual)
            tab.modificat.connect(self._seteaza_modificat)
            tab.stare_schimbata.connect(self._actualizeaza_arbore)
            tab.cere_recitire.connect(self.reciteste_grinda)
            tab.cere_propunere.connect(self.propune_armarea)
            tab.cere_verticala.connect(self.redistribuie_vertical)
            tab.cere_plan.connect(self.redistribuie_in_plan)
            tab.cere_automat.connect(self.redistribuie_automat)
            self.taburi_grinzi[id_] = tab
            self.taburi.addTab(tab, self._titlu_tab(g))
            self.taburi.setTabToolTip(self.taburi.indexOf(tab), f"{len(g.deschideri)} deschideri")
        self.taburi.setCurrentWidget(tab)
        self._actualizeaza_arbore()
        return tab

    @staticmethod
    def _titlu_tab(g: GrindaProiect) -> str:
        return g.titlu + (f" · {g.etaj}" if g.etaj else "")

    def _inchide_tab(self, index: int) -> None:
        tab = self.taburi.widget(index)
        if not isinstance(tab, TabGrinda):
            return
        tab.sincronizeaza()  # grinda rămâne în proiect; se redeschide din lista din stânga
        self.taburi.removeTab(index)
        self.taburi_grinzi.pop(tab.g.id, None)
        tab.deleteLater()

    def sterge_grinda_curenta(self) -> None:
        tab = self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            return
        r = QMessageBox.question(self, "Șterge grinda", f"Ștergi grinda {tab.g.titlu} din proiect?")
        if r == QMessageBox.StandardButton.Yes:
            from ..redistribuire_automata import anuleaza_pentru
            self._sincronizeaza()
            atinse = anuleaza_pentru(self.proiect, [tab.g])
            self.proiect.grinzi = [g for g in self.proiect.grinzi if g.id != tab.g.id]
            self._inchide_tab(self.taburi.currentIndex())
            self._recalculeaza(g for g in atinse if g is not tab.g)
            self._seteaza_modificat()
            self._actualizeaza_arbore()

    def reciteste_grinda(self, tab: TabGrinda) -> None:
        if self.sap is None or self.model_lanturi is None:
            QMessageBox.information(self, "ETABS", "Conectează-te întâi la ETABS (și așteaptă citirea geometriei).")
            return
        with self._lucru_etabs(f"Recitirea grinzii {tab.g.titlu} a eșuat"):
            from ..redistribuire_automata import anuleaza_pentru
            self._sincronizeaza()
            intrari_vechi = [(d.intrari, d.lumina(), d.separata_de_precedenta) for d in tab.g.deschideri]
            lanturi.reciteste_grinda(self.sap, self.model_lanturi, tab.g, self.setari_etabs())
            schimbata = any((d.intrari, d.lumina(), d.separata_de_precedenta) != x
                            for d, x in zip(tab.g.deschideri, intrari_vechi))
            atinse = anuleaza_pentru(self.proiect, [tab.g]) if schimbata else []
            self._recalculeaza({g.id: g for g in [tab.g, *atinse]}.values())
            self._seteaza_modificat()
            self._actualizeaza_arbore()
            self.statusBar().showMessage(f"ETABS: recitită grinda {tab.g.titlu} / {tab.g.etaj}")

    def calculeaza(self) -> None:
        tab = self.taburi.currentWidget()
        if isinstance(tab, TabGrinda):
            tab.calculeaza_curent()

    def calculeaza_tot(self) -> None:
        curent = self.taburi.currentWidget()
        for g in self.proiect.grinzi:
            self.arata_grinda(g.id).calculeaza_toate()
        self.taburi.setCurrentWidget(curent)

    # ------------------------------------------------------------ raportul de calcul

    def raport(self, tot: bool = False, arata_dialogul: bool = True) -> Path | None:
        """Raportul de calcul al grinzii curente (sau al proiectului); întoarce fișierul HTML."""
        from .dialog_raport import arata, cale_raport, genereaza
        self._sincronizeaza()
        tab = self.taburi.currentWidget()
        if tot or not isinstance(tab, TabGrinda):
            grinzi, titlu = self.proiect.grinzi, f"Raport de calcul – {self.cale.stem if self.cale else 'proiect nou'}"
        else:
            grinzi, titlu = [tab.g], f"Raport de calcul – {tab.g.titlu}" + (f" · {tab.g.etaj}" if tab.g.etaj else "")
        if not grinzi:
            QMessageBox.information(self, "Raport de calcul", "Proiectul nu are grinzi.")
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.statusBar().showMessage("Se generează raportul de calcul…")
        try:
            cale = genereaza(self.proiect, grinzi, cale_raport(titlu))
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Raport generat: {cale}")
        if arata_dialogul:
            arata(cale, titlu, self)
        return cale

    def _raport_pentru_tab(self, g: GrindaProiect, deschideri: set[int] | None) -> Path:
        """Raportul (HTML) al unei grinzi sau al unor deschideri, pentru tabul „Raport” și exportul din meniu."""
        from .dialog_raport import cale_raport, genereaza
        titlu = f"Raport de calcul – {g.titlu}" + (f" · {g.etaj}" if g.etaj else "")
        if deschideri is not None:
            titlu += " – " + ", ".join(f"D{g.deschideri[i].index}" for i in sorted(deschideri))
        return genereaza(self.proiect, [g], cale_raport(titlu + f" {g.id}"),
                         deschideri=None if deschideri is None else {g.id: set(deschideri)}, titlu=titlu)

    # ------------------------------------------------------------ propunerea de armare

    def reguli_implicite(self) -> Reguli | None:
        """Regulile salvate ca implicite (QSettings), sau None."""
        text = self.setari.value("propunere/reguli", "")
        if not text:
            return None
        try:
            return Reguli.din_dict(json.loads(str(text)))
        except (ValueError, TypeError, KeyError):
            return None

    def reguli_armare(self) -> Reguli:
        """Regulile proiectului; dacă proiectul nu are, cele implicite."""
        if self.proiect.reguli_armare:
            try:
                return Reguli.din_dict(self.proiect.reguli_armare)
            except (ValueError, TypeError, KeyError) as e:
                self.statusBar().showMessage(f"Regulile de armare ale proiectului nu sunt valide ({e}); "
                                             "folosesc regulile implicite.")
        return self.reguli_implicite() or Reguli()

    def _reguli_redistribuire(self) -> tuple[float, bool]:
        r = self.reguli_armare()
        return float(r.raport_minim_redistribuire), bool(r.redistribuire_reazem_comun)

    def antet_implicit(self) -> dict:
        try:
            return dict(json.loads(str(self.setari.value("raport/antet", "{}") or "{}")))
        except (ValueError, TypeError):
            return {}

    def editeaza_antet(self) -> bool:
        from .dialog_antet import DialogAntet
        dlg = DialogAntet(self.proiect.antet, self)
        if dlg.exec() != DialogAntet.DialogCode.Accepted:
            return False
        self.proiect.antet = dlg.antet()
        if dlg.cb_implicite.isChecked():
            self.setari.setValue("raport/antet", json.dumps(self.proiect.antet, ensure_ascii=False))
        self._seteaza_modificat()
        return True

    def editeaza_reguli(self, parinte=None) -> Reguli | None:
        dlg = DialogReguli(self.reguli_armare(), self.reguli_implicite(), parinte or self)
        if dlg.exec() != DialogReguli.DialogCode.Accepted:
            return None
        r = dlg.rezultat
        self.proiect.reguli_armare = r.ca_dict()
        if dlg.salveaza_implicite:
            self.setari.setValue("propunere/reguli", json.dumps(r.ca_dict()))
        self._seteaza_modificat()
        return r

    def propune_armarea(self, tab: TabGrinda | None = None) -> None:
        tab = tab or self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            QMessageBox.information(self, "Propunere de armare", "Deschide întâi o grindă.")
            return
        tab.sincronizeaza()
        dlg = DialogPropunere(tab.g, self.reguli_armare(), self)

        def reguli():
            r = self.editeaza_reguli(dlg)
            if r is not None:
                dlg.ruleaza(r)

        dlg.cere_reguli.connect(reguli)
        if dlg.exec() != DialogPropunere.DialogCode.Accepted or dlg.solutie() is None:
            if dlg.vrea_verticala:
                self.redistribuie_vertical(tab)
            elif dlg.vrea_automat:
                self.redistribuie_automat(tab)
            return
        if dlg.reguli.redistribuire_camp and not self.reguli_armare().redistribuire_camp:
            self.proiect.reguli_armare = dlg.reguli.ca_dict()  # butonul „Redistribuire în câmp” al dialogului
            self._seteaza_modificat()
        candidat = deepcopy(self.proiect)
        aplica(candidat.grinda(tab.g.id), dlg.solutie())
        if not self.previzualizeaza("Aplică propunerea de armare", candidat, "Aplică",
                                    f"Armarea propusă pentru {tab.g.titlu} / {tab.g.etaj} înlocuiește armarea "
                                    "introdusă (și etrierii, dacă propunerea îi conține)."):
            self.statusBar().showMessage(f"Propunerea nu s-a aplicat; armarea grinzii {tab.g.titlu} a rămas.")
            return
        self.aplica_propunerea(tab, dlg.solutie())

    def propune_si_calculeaza_tot(self, confirma: bool = True) -> list | None:
        """Propune și verifică toate grinzile plecând de la eforturile brute."""
        from .. import redistribuire_automata as ra
        grinzi = list(self.proiect.grinzi)
        if not grinzi:
            QMessageBox.information(self, "Propune și calculează tot", "Proiectul nu are grinzi.")
            return None
        self._sincronizeaza()
        candidat = deepcopy(self.proiect)  # se calculează pe o copie; se preia numai după previzualizare
        grinzi = list(candidat.grinzi)
        prog = QProgressDialog("Se propune armarea…", "Oprește", 0, 2 * len(grinzi), self)
        prog.setWindowTitle("Propune și calculează tot")
        prog.setMinimumDuration(300)

        def progres(k, n, text):
            prog.setMaximum(n)
            prog.setValue(k)
            prog.setLabelText(text)
            QApplication.processEvents()
            return not prog.wasCanceled()

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ra.anuleaza_pentru(candidat, grinzi)
            reguli = replace(self.reguli_armare(), redistribuire_reazem_comun=False,
                             permite_redistribuire=False, redistribuire_camp=False)
            stari = ra.armeaza_tot(candidat, grinzi, reguli, pasi=(), progres=progres,
                                   fara_reazem_comun={g.id for g in grinzi})
        finally:
            QApplication.restoreOverrideCursor()
            prog.close()
        ok = sum(st.ok for st in stari)
        L = [f"Grinzi: {len(stari)} · verificate complet: {ok} · cu probleme: {len(stari) - ok}", ""]
        L += [f"{'✔' if st.ok else '✘'} {st.grinda.titlu} · {st.grinda.etaj}: {st.text()}" for st in stari]
        L += ["", "Armarea propusă înlocuiește armarea introdusă (etrierii inclusiv); redistribuirile salvate se "
              "elimină."]
        if confirma and not self.previzualizeaza("Propune și calculează tot", candidat, "Aplică", "\n".join(L)):
            self.statusBar().showMessage("Propune și calculează tot: nu s-a aplicat nimic.")
            return None
        for g in self.proiect.grinzi:  # tabelele deschise păstrează obiectele grinzilor: se preiau câmpurile
            c = candidat.grinda(g.id)
            for f in fields(g):
                setattr(g, f.name, getattr(c, f.name))
        for t in self.taburi_grinzi.values():  # tabelele deschise: formularele din proiect, rezultatele noi
            curent = t.taburi.currentIndex()
            t.reincarca()
            t.calculeaza_toate(fara_reazem_comun=True)
            t.taburi.setCurrentIndex(curent)
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        self.statusBar().showMessage(f"Propune și calculează tot: {ok} / {len(stari)} grinzi verificate")
        return stari

    def _proiect_transfer(self, g: GrindaProiect) -> Proiect | None:
        """Analiza unui transfer nou folosește doar grinzile cu tab deschis."""
        from ..redistribuire_verticala import inregistrari

        legate = {r.get("grup") for d in g.deschideri for r in inregistrari(d.intrari)}
        inchise = [x.titlu for x in self.proiect.grinzi if x.id not in self.taburi_grinzi and
                   any(r.get("grup") in legate for d in x.deschideri for r in inregistrari(d.intrari))]
        if inchise:
            self.statusBar().showMessage("Deschide grinzile din transferul existent: " + ", ".join(inchise))
            return None
        return replace(self.proiect, grinzi=[x for x in self.proiect.grinzi if x.id in self.taburi_grinzi])

    def redistribuie_vertical(self, tab: TabGrinda | None = None) -> None:
        """Redistribuirea pe verticală pentru grinda tabului: analiza (dialog), apoi aplicarea sau anularea
        transferurilor, re-armarea (din reguli) și recalculul grinzilor atinse, deschise sau nu."""
        from .. import redistribuire_verticala as rv
        from .dialog_vertical import DialogVertical
        tab = tab or self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            QMessageBox.information(self, "Redistribuire pe verticală", "Deschide întâi o grindă.")
            return
        self._sincronizeaza()
        proiect_transfer = self._proiect_transfer(tab.g)
        if proiect_transfer is None:
            return
        reguli = self.reguli_armare()
        if not reguli.redistribuire_verticala and not rv.are_transferuri(self.proiect, tab.g):
            r = QMessageBox.question(
                self, "Redistribuire pe verticală",
                "Redistribuirea pe verticală este dezactivată în regulile de armare ale proiectului.\n\n"
                f"O activez? (limita implicită {reguli.redistribuire_verticala_limita:.0%}; restul parametrilor în "
                "Setări → Reguli de armare → Redistribuire verticală)")
            if r != QMessageBox.StandardButton.Yes:
                return
            reguli.redistribuire_verticala = True
            self.proiect.reguli_armare = reguli.ca_dict()
            self._seteaza_modificat()
        dlg = DialogVertical(proiect_transfer, tab.g, reguli, self)

        def editeaza():
            r_ = self.editeaza_reguli(dlg)
            if r_ is not None:
                dlg.ruleaza(r_)

        dlg.cere_reguli.connect(editeaza)
        if dlg.exec() != DialogVertical.DialogCode.Accepted or dlg.actiune is None:
            return
        if dlg.actiune == "aplica" and dlg.analiza is not None:
            rezultat = rv.aplica_si_rearmeaza(self.proiect, dlg.analiza, dlg.reguli)
        else:
            rezultat = [(x, "—") for x in rv.anuleaza(self.proiect, tab.g)]
        self._recalculeaza([x for x, _ in rezultat])
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        nok = [f"{x.titlu} / {x.etaj}: {st}" for x, st in rezultat if st not in ("ok", "—")]
        nok += [f"{x.titlu} / {x.etaj}: verificarea nu trece" for x, _ in rezultat
                if any(d.rezultat is not None and not d.rezultat.get("ok") for d in x.deschideri)]
        actiune = "aplicată" if dlg.actiune == "aplica" else "anulată"
        self.statusBar().showMessage(f"Redistribuirea pe verticală a fost {actiune}: {len(rezultat)} grinzi "
                                     "recalculate")
        if nok:
            QMessageBox.warning(self, "Redistribuire pe verticală",
                                f"Redistribuirea a fost {actiune}, dar:\n\n" + "\n".join(dict.fromkeys(nok)))

    def redistribuie_in_plan(self, tab: TabGrinda | None = None) -> None:
        """Redistribuirea în plan pentru grinda tabului: analiza (dialog cu textul ei), apoi aplicarea sau anularea."""
        from .. import redistribuire_plan as rp
        from .dialog_text import DialogText
        tab = tab or self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            QMessageBox.information(self, "Redistribuire în plan", "Deschide întâi o grindă.")
            return
        self._sincronizeaza()
        proiect_transfer = self._proiect_transfer(tab.g)
        if proiect_transfer is None:
            return
        reguli = self.reguli_armare()
        if not reguli.redistribuire_plan and not rp.are_transferuri(self.proiect, tab.g):
            r = QMessageBox.question(
                self, "Redistribuire în plan",
                "Redistribuirea în plan este dezactivată în regulile de armare ale proiectului.\n\n"
                f"O activez? (limita implicită {reguli.redistribuire_plan_limita:.0%}; restul în Setări → Reguli de "
                "armare → Redistribuire în plan)")
            if r != QMessageBox.StandardButton.Yes:
                return
            reguli.redistribuire_plan = True
            self.proiect.reguli_armare = reguli.ca_dict()
            self._seteaza_modificat()
        an = rp.analizeaza(proiect_transfer, tab.g, reguli)
        dlg = DialogText(f"Redistribuire în plan – {tab.g.titlu} · {tab.g.etaj}", rp.text(an),
                         [("aplica", "Aplică", an.aplicabil), ("anuleaza", "Anulează transferurile",
                                                               rp.are_transferuri(self.proiect, tab.g))], self)
        if not dlg.exec() or dlg.actiune is None:
            return
        if dlg.actiune == "aplica":
            rezultat = rp.aplica_si_rearmeaza(self.proiect, an, reguli)
        else:
            rezultat = [(x, "—") for x in rp.anuleaza(self.proiect, tab.g)]
        self._recalculeaza([x for x, _ in rezultat])
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        self.statusBar().showMessage(f"Redistribuirea în plan: {len(rezultat)} grinzi recalculate")

    def redistribuie_automat(self, tab: TabGrinda | None = None) -> None:
        """Toate redistribuirile, în ordine (reazem → câmp, în plan, pe verticală); se aplică doar dacă ajung."""
        from .. import redistribuire_automata as ra
        from .dialog_text import DialogText
        tab = tab or self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            QMessageBox.information(self, "Redistribuiri automate", "Deschide întâi o grindă.")
            return
        self._sincronizeaza()
        proiect_transfer = self._proiect_transfer(tab.g)
        if proiect_transfer is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rez = ra.rezolva(proiect_transfer, tab.g, self.reguli_armare())
        finally:
            QApplication.restoreOverrideCursor()
        if rez.ok:
            self._recalculeaza(rez.atinse)
            self._seteaza_modificat()
            self._actualizeaza_arbore()
        self.statusBar().showMessage("Redistribuiri automate: " + ("armare găsită, " + ", ".join(
            ra.NUME[p] for p in rez.folosite) if rez.ok else "nu ajung (nimic modificat)"))
        DialogText("Redistribuiri automate", rez.text(), [], self).exec()

    def _dupa_transfer_manual(self, grinzi: list) -> None:
        self._recalculeaza(grinzi)
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        self.statusBar().showMessage(f"Redistribuire aleasă manual: {len(grinzi)} grinzi recalculate")

    def _recalculeaza(self, grinzi) -> None:
        """Recalculează grinzile (tabul lor, dacă e deschis; altfel direct în proiect)."""
        from ..calcul_grinda import calculeaza_grinda
        prag, activ = self._reguli_redistribuire()
        for x in grinzi:
            t = self.taburi_grinzi.get(x.id)
            if t is not None:
                curent = t.taburi.currentIndex()  # rămâne pe tabul în care lucra utilizatorul
                t.reincarca()
                t.calculeaza_toate()
                t.taburi.setCurrentIndex(curent)
            else:
                calculeaza_grinda(x, prag, activ, self.proiect.reguli_armare)

    def aplica_propunerea(self, tab: TabGrinda, solutie) -> None:
        aplica(tab.g, solutie)
        tab.reincarca()
        tab.calculeaza_toate()
        self._seteaza_modificat()
        self._actualizeaza_arbore()
        self.statusBar().showMessage(f"Armarea propusă a fost aplicată grinzii {tab.g.titlu}")

    def _exporta_curent(self) -> None:
        tab = self.taburi.currentWidget()
        if isinstance(tab, TabGrinda):
            tab._exporta()
        elif self.lant.ml is not None:
            self.lant._exporta()

    # ------------------------------------------------------------ lista proiectului

    def _actualizeaza_arbore(self) -> None:
        if not hasattr(self, "arbore"):
            return
        self.arbore.clear()
        for g in self.proiect.grinzi:  # stările ca în CLI: ✘ NU TRECE, ⚠ OK cu atenționări, ✔ OK, ○ necalculată
            total = stare_grinda(g)
            it = QTreeWidgetItem([self._titlu_tab(g), SIMBOL_STARE[total]])
            it.setData(0, Qt.ItemDataRole.UserRole, (g.id, -1))
            it.setToolTip(0, f"{len(g.deschideri)} deschideri, L = {g.lungime:.2f} m")
            if total is not None:
                it.setForeground(1, tema().culoare(CULOARE_STARE[total]))
            for i, d in enumerate(g.deschideri):
                s = stare(d.rezultat)
                fiu = QTreeWidgetItem([f"D{d.index} · {d.eticheta}", SIMBOL_STARE[s]])
                fiu.setData(0, Qt.ItemDataRole.UserRole, (g.id, i))
                if s is not None:
                    fiu.setForeground(1, tema().culoare(CULOARE_STARE[s]))
                atentie = (d.rezultat or {}).get("atentionari") or []
                if atentie:
                    fiu.setToolTip(1, "\n".join(f"⚠ {a}" for a in atentie))
                it.addChild(fiu)
            self.arbore.addTopLevelItem(it)
            it.setExpanded(True)
        if hasattr(self, "avertizari"):
            self.avertizari.actualizeaza(self.proiect)

    def _meniu_arbore(self, p) -> None:
        """Click dreapta pe o grindă / deschidere din listă: exportul schiței sau al raportului."""
        item = self.arbore.itemAt(p)
        if item is None:
            return
        id_, i = item.data(0, Qt.ItemDataRole.UserRole)
        curent = self.taburi.currentWidget()
        tab = self.arata_grinda(id_)
        if curent is not None and curent is not tab:
            self.taburi.setCurrentWidget(curent)  # meniul nu schimbă tabul afișat
        tab.meniu_export(i, self.arbore.viewport().mapToGlobal(p))

    def _avertizare_aleasa(self, id_: str, i: int) -> None:
        """Dublu-clic în panoul „Avertizări”: tabul grinzii, pe deschiderea avertizării (sau „Ansamblu”)."""
        if self.proiect.grinda(id_) is None:
            return
        tab = self.arata_grinda(id_)
        tab.taburi.setCurrentIndex(i + 1)

    def _element_ales(self, item: QTreeWidgetItem) -> None:
        id_, i = item.data(0, Qt.ItemDataRole.UserRole)
        tab = self.arata_grinda(id_)
        tab.taburi.setCurrentIndex(i + 1)  # -1 → „Ansamblu”

    # ------------------------------------------------------------ proiect

    def _seteaza_modificat(self, valoare: bool = True) -> None:
        self.modificat = valoare
        self._actualizeaza_titlu()

    def _actualizeaza_titlu(self) -> None:
        nume = self.cale.name if self.cale else "proiect nou"
        self.setWindowTitle(f"{nume}{' *' if self.modificat else ''} — Grinzi BA, calcul seismic")

    def _sincronizeaza(self) -> None:
        for tab in self.taburi_grinzi.values():
            tab.sincronizeaza()
        self.proiect.perete_max = self.lant.sb_perete.value()
        if self.lant.ml is not None:
            self.proiect.reguli = [list(r) for r in self.lant.reguli]

    def salveaza(self, ca: bool = False, cale: str | Path | None = None) -> bool:
        if cale is None and (ca or self.cale is None):
            initial = str(self.cale or Path(str(self.setari.value("proiect/director", ""))) / f"grinzi{EXTENSIE}")
            ales, _ = QFileDialog.getSaveFileName(self, "Salvează proiectul", initial, FILTRU)
            if not ales:
                return False
            cale = ales
        self._sincronizeaza()
        try:
            self.cale = Path(self.proiect.salveaza(cale or self.cale))
        except OSError as e:
            QMessageBox.warning(self, "Salvare", f"Proiectul nu a putut fi salvat:\n\n{e}")
            return False
        self.setari.setValue("proiect/director", str(self.cale.parent))
        self._adauga_recent(self.cale)
        self._memoreaza_materiale()
        self._seteaza_modificat(False)
        self.statusBar().showMessage(f"Proiect salvat: {self.cale}")
        return True

    def _confirma_abandonarea(self) -> bool:
        if not self.modificat or not self.intreaba_la_inchidere:
            return True
        r = QMessageBox.question(
            self, "Proiect nesalvat", "Proiectul are modificări nesalvate. Le salvezi?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if r == QMessageBox.StandardButton.Save:
            return self.salveaza()
        return r == QMessageBox.StandardButton.Discard

    def _goleste_taburi(self) -> None:
        for tab in list(self.taburi_grinzi.values()):
            self.taburi.removeTab(self.taburi.indexOf(tab))
            tab.deleteLater()
        self.taburi_grinzi.clear()

    def proiect_nou(self) -> None:
        if not self._confirma_abandonarea():
            return
        self._goleste_taburi()
        self.proiect = Proiect(ignorate=self._ignorate_implicite(), perete_max=self.lant.sb_perete.value(),
                               continuitate_doar_stalpi_pereti=self.proiect.continuitate_doar_stalpi_pereti,
                               combinatie_seismica=self.cb_seism.currentText(),
                               combinatie_gravitationala=self.cb_grav.currentText(),
                               model_etabs=self.lbl_model.toolTip(),
                               reguli=[list(r) for r in self.lant.reguli], antet=self.antet_implicit())
        if self.model_lanturi is not None:
            self.lant.seteaza_ignorate(self.proiect.ignorate)
        self.cale = None
        self._actualizeaza_arbore()
        self._seteaza_modificat(False)
        self.taburi.setCurrentIndex(0)

    def deschide_proiect(self, cale: str | Path | None = None) -> bool:
        if not self._confirma_abandonarea():
            return False
        if cale is None:
            cale, _ = QFileDialog.getOpenFileName(self, "Deschide proiectul",
                                                  str(self.setari.value("proiect/director", "")), FILTRU)
            if not cale:
                return False
        try:
            p = Proiect.incarca(cale)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            QMessageBox.warning(self, "Deschidere", f"Proiectul nu a putut fi citit:\n\n{e}"
                                + self._sugestie_bak(cale))
            return False
        self._goleste_taburi()
        self.proiect, self.cale = p, Path(cale)
        self.setari.setValue("proiect/director", str(self.cale.parent))
        self._adauga_recent(self.cale)
        self.lant.sb_perete.blockSignals(True)
        self.lant.sb_perete.setValue(p.perete_max)
        self.lant.sb_perete.blockSignals(False)
        with QSignalBlocker(self.cb_seism), QSignalBlocker(self.cb_grav):
            for cb, valoare in ((self.cb_seism, p.combinatie_seismica), (self.cb_grav, p.combinatie_gravitationala)):
                cb.setCurrentIndex(cb.findText(valoare))
        if self.model_lanturi is not None:
            self.model_lanturi.ignorate = list(p.ignorate)
            self.model_lanturi.toleranta = lanturi.toleranta(p.perete_max,
                                                            doar_stalpi_pereti=p.continuitate_doar_stalpi_pereti)
            self.lant.seteaza_model(self.model_lanturi, self.lant.etaj, p.reguli or self._reguli_salvate())
        for g in p.grinzi:
            self._deschide_cu_rezultate(g)
        self._actualizeaza_arbore()
        self.taburi.setCurrentIndex(1 if p.grinzi else 0)
        self._seteaza_modificat(False)
        avert = ""
        model_deschis = self.lbl_model.toolTip()
        if p.model_etabs and model_deschis and Path(p.model_etabs).name.lower() != Path(model_deschis).name.lower():
            avert = f" – atenție: proiectul e făcut pe {Path(p.model_etabs).name}, în ETABS e deschis alt model"
        self.statusBar().showMessage(f"Proiect deschis: {self.cale} ({len(p.grinzi)} grinzi){avert}")
        return True

    def _deschide_cu_rezultate(self, g: GrindaProiect) -> TabGrinda:
        """Tabul grinzii, cu rezultatele refăcute din date (calculul e determinist)."""
        tab = self.arata_grinda(g.id)
        for i, d in enumerate(g.deschideri):
            if d.rezultat is not None:
                tab.calculeaza_deschiderea(i, arata=False)
        tab.taburi.setCurrentIndex(0)
        return tab

    @staticmethod
    def _sugestie_bak(cale) -> str:
        bak = Path(str(cale) + ".bak")
        return (f"\n\nExistă o copie a versiunii anterioare: {bak.name} (redenumește-o în {EXTENSIE} ca s-o deschizi)."
                if bak.exists() else "")

    # ------------------------------------------------------------ proiecte recente

    def _adauga_recent(self, cale) -> None:
        sp.adauga_recent(self.setari, cale)
        self._actualizeaza_recente()

    def _actualizeaza_recente(self) -> None:
        if not hasattr(self, "meniu_recente"):
            return
        self.meniu_recente.clear()
        lista = sp.recente(self.setari)
        for c in lista:
            a = self.meniu_recente.addAction(f"{Path(c).name}   —   {Path(c).parent}")
            a.setStatusTip(c)
            a.triggered.connect(lambda _=False, c=c: self.deschide_recent(c))
        if lista:
            self.meniu_recente.addSeparator()
            self.meniu_recente.addAction("Golește lista", self._goleste_recente)
        self.meniu_recente.setEnabled(bool(lista))

    def _goleste_recente(self) -> None:
        self.setari.remove("proiect/recente")
        self._actualizeaza_recente()

    def deschide_recent(self, cale: str) -> bool:
        if not Path(cale).exists():
            QMessageBox.warning(self, "Proiecte recente", f"Fișierul nu mai există:\n{cale}\n\nL-am scos din listă.")
            sp.scoate_recent(self.setari, cale)
            self._actualizeaza_recente()
            return False
        return self.deschide_proiect(cale)

    # ------------------------------------------------------------ import / export de grinzi

    def importa_grinzi(self, cale: str | Path | None = None, ids: list[str] | None = None,
                       dubluri: str = "redenumeste") -> list[GrindaProiect]:
        """Copiază grinzi din alt proiect `*.grinzi` în cel deschis. Cu `cale` dată, fără dialoguri."""
        interactiv = cale is None
        if cale is None:
            cale, _ = QFileDialog.getOpenFileName(self, "Importă grinzi din proiectul",
                                                  str(self.setari.value("proiect/director", "")), FILTRU)
            if not cale:
                return []
        try:
            sursa = Proiect.incarca(cale)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            QMessageBox.warning(self, "Import", f"Proiectul nu a putut fi citit:\n\n{e}")
            return []
        if self.cale and Path(cale).resolve() == self.cale.resolve():
            QMessageBox.information(self, "Import", "Ăsta e proiectul deschis.")
            return []
        if not sursa.grinzi:
            QMessageBox.information(self, "Import", "Proiectul nu are grinzi.")
            return []
        self._sincronizeaza()
        if interactiv:
            existente = {cheie_grinda(g) for g in self.proiect.grinzi}
            dlg = DialogAlegeGrinzi(sursa.grinzi, "Importă grinzi", f"Din {Path(cale).name}. Grinzile se copiază "
                                    "cu materialele, eforturile, armarea și regulile de lanț ale lor; rezultatele "
                                    "se recalculează.", existente=existente, parent=self)
            if dlg.exec() != DialogAlegeGrinzi.DialogCode.Accepted or not dlg.ids():
                return []
            ids, dubluri = dlg.ids(), dlg.dubluri()
        if interactiv or self.previzualizare_automata is not None:
            candidat = deepcopy(self.proiect)
            try:
                importa_grinzi(candidat, deepcopy(sursa), ids, dubluri)
            except ValueError:
                candidat = None  # eroarea apare mai jos, la importul propriu-zis
            if candidat is not None:
                from ..diferente import diferente_proiect
                dif = diferente_proiect(self.proiect, candidat)
                if (dif["modificate"] or dif["sterse"] or dif["inlocuite"]) and not self.previzualizeaza(
                        "Importă grinzi", candidat, "Importă",
                        f"Din {Path(cale).name}: grinzile cu același nume se înlocuiesc."):
                    self.statusBar().showMessage("Importul nu s-a făcut; proiectul a rămas neschimbat.")
                    return []
        try:
            adaugate, sarite, avert = importa_grinzi(self.proiect, sursa, ids, dubluri)
        except ValueError as e:
            QMessageBox.warning(self, "Import", str(e))
            return []
        for g in adaugate:
            vechi = self.taburi_grinzi.pop(g.id, None)  # grinda înlocuită: tabul vechi arată alt obiect
            if vechi is not None:
                self.taburi.removeTab(self.taburi.indexOf(vechi))
                vechi.deleteLater()
            self._deschide_cu_rezultate(g)
        if adaugate:
            self._seteaza_modificat()
        self._actualizeaza_arbore()
        mesaj = f"Importate {len(adaugate)} grinzi din {Path(cale).name}"
        if sarite:
            mesaj += f"; sărite (există deja): {', '.join(sarite)}"
        self.statusBar().showMessage(mesaj)
        if interactiv and avert:
            QMessageBox.information(self, "Import", mesaj + ".\n\n" + "\n".join(avert))
        return adaugate

    def exporta_grinzi(self, cale: str | Path | None = None, ids: list[str] | None = None) -> Path | None:
        """Salvează grinzile alese (implicit: grinda curentă) într-un proiect nou, cu aceleași setări."""
        self._sincronizeaza()
        if not self.proiect.grinzi:
            QMessageBox.information(self, "Export", "Proiectul nu are grinzi.")
            return None
        if cale is None:
            tab = self.taburi.currentWidget()
            curenta = {tab.g.id} if isinstance(tab, TabGrinda) else None
            dlg = DialogAlegeGrinzi(self.proiect.grinzi, "Exportă grinzi ca proiect nou",
                                    "Proiectul nou păstrează modelul ETABS, combinațiile, regulile și datele pentru "
                                    "raport. Include automat grinzile legate prin transferuri.",
                                    cu_dubluri=False, bifate=curenta, parent=self)
            if dlg.exec() != DialogAlegeGrinzi.DialogCode.Accepted or not dlg.ids():
                return None
            ids = dlg.ids()
            initial = str(Path(str(self.setari.value("proiect/director", ""))) / f"grinzi_export{EXTENSIE}")
            cale, _ = QFileDialog.getSaveFileName(self, "Exportă grinzile în proiectul", initial, FILTRU)
            if not cale:
                return None
        if self.cale and Path(cale).resolve() == self.cale.resolve():
            QMessageBox.warning(self, "Export", "Alege alt fișier decât proiectul deschis.")
            return None
        try:
            p = proiect_cu_grinzi(self.proiect, ids if ids is not None else [g.id for g in self.proiect.grinzi])
            cale = p.salveaza(cale)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Export", f"Proiectul nu a putut fi salvat:\n\n{e}")
            return None
        self.statusBar().showMessage(f"Exportate {len(p.grinzi)} grinzi în {cale}")
        return Path(cale)

    # ------------------------------------------------------------ setările programului

    def _memoreaza_materiale(self) -> None:
        """La salvare și la închidere, materialele grinzii afișate devin implicite pentru grinzile noi."""
        tab = self.taburi.currentWidget()
        if isinstance(tab, TabGrinda):
            self.setari.setValue("materiale/implicite", json.dumps(tab.materiale.materiale()))

    def seteaza_materiale_implicite(self) -> bool:
        tab = self.taburi.currentWidget()
        if not isinstance(tab, TabGrinda):
            QMessageBox.information(self, "Materiale implicite", "Deschide întâi grinda ale cărei materiale le vrei.")
            return False
        m = tab.materiale.materiale()
        self.setari.setValue("materiale/implicite", json.dumps(m))
        self.statusBar().showMessage(f"Materiale implicite pentru grinzile noi: {m.get('beton')}, fyk = {m.get('fyk')}")
        return True

    def exporta_setarile(self, cale: str | Path | None = None) -> Path | None:
        if cale is None:
            initial = str(Path(str(self.setari.value("proiect/director", ""))) / "setari_grinzi.json")
            cale, _ = QFileDialog.getSaveFileName(self, "Exportă setările programului", initial, FILTRU_SETARI)
            if not cale:
                return None
        try:
            cale = sp.exporta(self.setari, cale)
        except OSError as e:
            QMessageBox.warning(self, "Setări", f"Setările nu au putut fi salvate:\n\n{e}")
            return None
        self.statusBar().showMessage(f"Setări exportate: {cale}")
        return cale

    def importa_setarile(self, cale: str | Path | None = None) -> list[str]:
        interactiv = cale is None
        if cale is None:
            cale, _ = QFileDialog.getOpenFileName(self, "Importă setările programului",
                                                  str(self.setari.value("proiect/director", "")), FILTRU_SETARI)
            if not cale:
                return []
        try:
            importate, sarite = sp.importa(self.setari, cale)
        except ValueError as e:
            QMessageBox.warning(self, "Setări", str(e))
            return []
        self._aplica_setarile()
        mesaj = (f"Importate {len(importate)} setări. Regulile, materialele și datele pentru raport se aplică "
                 "proiectelor și grinzilor noi; proiectul deschis își păstrează valorile lui.")
        if sarite:
            mesaj += "\n\nSărite:\n" + "\n".join(f"• {x}" for x in sarite)
        self.statusBar().showMessage(f"Setări importate din {Path(cale).name}: {len(importate)}")
        if interactiv:
            QMessageBox.information(self, "Setări", mesaj)
        return importate

    def reseteaza_setarile(self, confirmat: bool = False) -> bool:
        if not confirmat:
            r = QMessageBox.question(
                self, "Resetează setările",
                "Revin la valorile din program: tema, combinațiile, barele ignorate, regulile de lanț, materialele, "
                "regulile de armare și datele pentru raport implicite. Proiectele salvate nu se schimbă.\n\n"
                "Exportă întâi setările dacă vrei să le poți reface. Continui?")
            if r != QMessageBox.StandardButton.Yes:
                return False
        sp.reseteaza(self.setari)
        self._aplica_setarile()
        self.statusBar().showMessage("Setările programului au revenit la valorile implicite.")
        return True

    def _aplica_setarile(self) -> None:
        """Ce ține de program (nu de proiect) se aplică imediat: tema."""
        self.schimba_tema(str(self.setari.value("interfata/tema", "auto")), memoreaza=False)

    def closeEvent(self, ev) -> None:
        if not self._confirma_abandonarea():
            ev.ignore()
            return
        self._memoreaza_materiale()
        self.setari.setValue("fereastra/geometrie", self.saveGeometry())
        super().closeEvent(ev)


def _spatiere(px: int) -> QWidget:
    w = QWidget()
    w.setFixedWidth(px)
    return w
