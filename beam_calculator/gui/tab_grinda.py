"""Tabul unei grinzi: materialele comune, „Ansamblu” (schița armării întregii grinzi și tabelul
deschiderilor) și câte un tab pentru fiecare deschidere (formular, schița armării, rezultate)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..calcul import RezultatGrinda, calculeaza
from ..date_intrare import DateInvalide
from .. import redistribuire as red
from ..avertizari import rezultat_deschidere
from ..avertizari import stare as stare_rezultat
from ..proiect import GrindaProiect, abateri_reguli, date_deschidere, fata_vecina
from .armare_schita import VedereDesen, exporta, fete_rand1_continuu, scena_ansamblu, scena_deschidere
from ..formatare import raport as fmt_raport
from .panou_deschidere import PanouDeschidere, PanouMateriale
from .rezultate import PanouRezultate
from .tema import CULORI, tema
from .schita_interactiva import SchitaInteractiva
from .vedere_raport import VedereRaport

# stările din avertizari.stare: date incomplete / NU TRECE / OK cu atenționări / OK
SIMBOL_STARE = {None: "○", "nu": "✘", "atentie": "⚠", "ok": "✔"}
TEXT_STARE = {None: "necalculată", "nu": "✘ neîndeplinit", "atentie": "⚠ cu atenționări", "ok": "✔ OK"}
CULOARE_STARE = {"nu": "eroare", "atentie": "atentie", "ok": "ok"}
COLOANE_ANSAMBLU = ("Deschiderea", "Bare", "L [m]", "b × h [mm]", "M_Rd/M_Ed st", "M_Rd/M_Ed câmp",
                    "M_Rd/M_Ed dr", "V_Rd,s/V_etr", "Stare")


class TabDeschidere(QWidget):
    """O deschidere: formularul în stânga; schița armării și rezultatele în dreapta."""

    def __init__(self, raport: VedereRaport | None = None, interactiv=None, parent=None):
        super().__init__(parent)
        self.formular = PanouDeschidere()
        self.btn_calcul = QPushButton("Calculează deschiderea  (F5)")
        self.btn_calcul.setProperty("primar", True)
        self.btn_calcul.setMinimumHeight(34)
        stanga = QWidget()
        ls = QVBoxLayout(stanga)
        ls.setContentsMargins(0, 0, 0, 0)
        ls.addWidget(self.formular)
        ls.addWidget(self.btn_calcul)
        scroll = QScrollArea()
        scroll.setWidget(stanga)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(stanga.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 6)

        self.desen = VedereDesen()
        self.rezultate = PanouRezultate()
        self.dreapta = QTabWidget()
        self.dreapta.addTab(self.desen, "Schița armării")
        self.dreapta.addTab(self.rezultate, "Rezultate")
        self.interactiv = interactiv
        if interactiv is not None:
            self.dreapta.addTab(interactiv, "Schiță interactivă")
        self.raport = raport
        if raport is not None:
            self.dreapta.addTab(raport, "Raport")
        imparte = QSplitter(Qt.Orientation.Horizontal)
        imparte.addWidget(scroll)
        imparte.addWidget(self.dreapta)
        imparte.setStretchFactor(1, 1)
        l = QVBoxLayout(self)
        l.setContentsMargins(6, 6, 6, 6)
        l.addWidget(imparte)


class TabGrinda(QWidget):
    modificat = Signal()
    cere_recitire = Signal(object)  # TabGrinda: recitește eforturile din ETABS
    cere_propunere = Signal(object)  # TabGrinda: propune armarea (motorul de propunere)
    cere_verticala = Signal(object)  # TabGrinda: redistribuirea pe verticală (grinzile aliniate de pe alte etaje)
    cere_plan = Signal(object)  # TabGrinda: redistribuirea în plan (grinzile paralele de pe etaj)
    cere_automat = Signal(object)  # TabGrinda: toate redistribuirile, în ordine
    stare_schimbata = Signal()  # un calcul s-a terminat (lista proiectului își actualizează simbolurile)
    # raportul HTML al grinzii (indici None) sau al unor deschideri; fereastra îl leagă de proiect
    genereaza_raport = None
    proiect = None  # () -> Proiect; fereastra îl leagă (redistribuirile alese manual, elevația)
    redistribuire_aplicata = Signal(list)  # grinzile atinse de un transfer manual (fereastra le recalculează)

    def __init__(self, g: GrindaProiect, parent=None):
        super().__init__(parent)
        self.g = g
        self.rezultate: dict[int, RezultatGrinda] = {}  # index deschidere → ultimul calcul (în memorie)
        # (pragul, activă) pentru redistribuirea pe reazemele comune; fereastra o leagă de regulile de armare
        self.reguli_redistribuire = lambda: (red.PRAG_IMPLICIT, True)
        self.grinzi_deschise = lambda: {self.g.id}
        self.transferuri: list[red.Transfer] = []
        self._redesenare = QTimer(self)
        self._redesenare.setSingleShot(True)
        self._redesenare.setInterval(250)
        self._redesenare.timeout.connect(self.actualizeaza_desene)
        # calculul automat: deschiderile modificate se recalculează la ~0.8 s după ultima modificare (fără F5)
        self._de_calculat: set[int] = set()
        self._calcul_automat = QTimer(self)
        self._calcul_automat.setSingleShot(True)
        self._calcul_automat.setInterval(800)
        self._calcul_automat.timeout.connect(self.calculeaza_modificate)

        # antet
        self.lbl_titlu = QLabel()
        self.lbl_titlu.setProperty("rol", "titlu")
        self.lbl_info = QLabel()
        self.lbl_info.setProperty("rol", "estompat")
        self.lbl_info.setWordWrap(True)
        self.btn_calcul_toate = QPushButton("Calculează toate deschiderile")
        self.btn_calcul_toate.setProperty("primar", True)
        self.cb_automat = QCheckBox("Calcul automat")
        self.cb_automat.setChecked(True)
        self.cb_automat.setToolTip("Recalculează deschiderea la scurt timp după fiecare modificare (fără F5).")
        self.btn_recitire = QPushButton("Recitește din ETABS")
        self.btn_recitire.setToolTip("Recitește geometria, DC și eforturile; armarea și etrierii rămân.")
        self.btn_export = QPushButton("Exportă schița…")
        self.btn_propune = QPushButton("Propune armarea…")
        self.btn_propune.setToolTip("Generează armarea longitudinală după regulile de armare (Ctrl+R).")
        self.btn_verticala = QPushButton("Redistribuire verticală…")
        self.btn_verticala.setToolTip("Pentru o grindă care nu se poate arma: caută aceeași grindă pe etajele vecine "
                                      "și mută acolo o parte din momentul din seism (opțiune din regulile de armare, "
                                      "implicit dezactivată).")
        self.btn_redistribuiri = QToolButton()
        self.btn_redistribuiri.setText("Alte redistribuiri")
        self.btn_redistribuiri.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_redistribuiri.setToolTip("Pentru o grindă care nu se poate arma: redistribuirea în plan (grinzile "
                                          "paralele de pe etaj) sau toate redistribuirile, în ordine.")
        meniu = QMenu(self.btn_redistribuiri)
        meniu.addAction("Automat: reazem → câmp → în plan → pe verticală…", lambda: self.cere_automat.emit(self))
        meniu.addAction("În plan (grinzile paralele de pe etaj)…", lambda: self.cere_plan.emit(self))
        meniu.addAction("Pe verticală (aceeași grindă pe alte etaje)…", lambda: self.cere_verticala.emit(self))
        self.btn_redistribuiri.setMenu(meniu)
        antet = QHBoxLayout()
        texte = QVBoxLayout()
        texte.addWidget(self.lbl_titlu)
        texte.addWidget(self.lbl_info)
        antet.addLayout(texte, 1)
        for b in (self.btn_recitire, self.btn_export, self.btn_propune, self.btn_verticala, self.btn_redistribuiri,
                  self.cb_automat, self.btn_calcul_toate):
            antet.addWidget(b)

        self.materiale = PanouMateriale()

        # ansamblu
        self.desen_ansamblu = VedereDesen()
        self.tabel = QTableWidget(0, len(COLOANE_ANSAMBLU))
        self.tabel.setHorizontalHeaderLabels(COLOANE_ANSAMBLU)
        self.tabel.verticalHeader().setVisible(False)
        self.tabel.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabel.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabel.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabel.horizontalHeader().setStretchLastSection(True)
        self.tabel.cellDoubleClicked.connect(lambda r, _: self.taburi.setCurrentIndex(r + 1))
        self.raport_grinda = VedereRaport(lambda: self._raport(None), lambda: self._nume_fisier(-1))
        self.sus_ansamblu = QTabWidget()
        self.sus_ansamblu.addTab(self.desen_ansamblu, "Schița armării")
        self.interactiv_grinda = SchitaInteractiva(self)
        self.sus_ansamblu.addTab(self.interactiv_grinda, "Schiță interactivă")
        self.sus_ansamblu.addTab(self.raport_grinda, "Raport")
        ansamblu = QSplitter(Qt.Orientation.Vertical)
        ansamblu.addWidget(self.sus_ansamblu)
        ansamblu.addWidget(self.tabel)
        ansamblu.setStretchFactor(0, 3)
        ansamblu.setStretchFactor(1, 1)

        self.taburi = QTabWidget()
        self.taburi.setDocumentMode(True)
        self.taburi.addTab(ansamblu, "Ansamblu")
        self.deschideri: list[TabDeschidere] = []
        for i, d in enumerate(g.deschideri):
            t = TabDeschidere(VedereRaport(lambda i=i: self._raport({i}), lambda i=i: self._nume_fisier(i)),
                              SchitaInteractiva(self, [i]))
            t.formular.seteaza(d, self._titlu_deschidere(d))
            t.formular.modificat.connect(lambda i=i: self._modificat_deschidere(i))
            t.formular.armare_schimbata.connect(lambda cheie, i=i: self._sincronizeaza_armare(i, cheie))
            t.btn_calcul.clicked.connect(lambda _=False, i=i: self.calculeaza_deschiderea(i))
            t.desen.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            t.desen.customContextMenuRequested.connect(
                lambda p, i=i: self.meniu_export(i, self.deschideri[i].desen.mapToGlobal(p)))
            self.deschideri.append(t)
            self.taburi.addTab(t, "")

        l = QVBoxLayout(self)
        l.setContentsMargins(8, 8, 8, 8)
        l.addLayout(antet)
        l.addWidget(self.materiale)
        l.addWidget(self.taburi, 1)

        self.materiale.seteaza(g.materiale, g.armare_continua)
        self.materiale.modificat.connect(self._modificat_materiale)
        self.btn_calcul_toate.clicked.connect(self.calculeaza_toate)
        self.btn_recitire.clicked.connect(lambda: self.cere_recitire.emit(self))
        self.btn_recitire.setVisible(g.sursa == "etabs")
        self.btn_export.clicked.connect(lambda: self._exporta())
        self.btn_propune.clicked.connect(lambda: self.cere_propunere.emit(self))
        self.btn_verticala.clicked.connect(lambda: self.cere_verticala.emit(self))
        # click dreapta: pe tabul unei deschideri, pe schițe sau pe rândul din tabel → schița / raportul
        bara = self.taburi.tabBar()
        bara.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bara.customContextMenuRequested.connect(lambda p: self.meniu_export(bara.tabAt(p) - 1, bara.mapToGlobal(p)))
        self.desen_ansamblu.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.desen_ansamblu.customContextMenuRequested.connect(
            lambda p: self.meniu_export(-1, self.desen_ansamblu.mapToGlobal(p)))
        self.tabel.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabel.customContextMenuRequested.connect(
            lambda p: self.meniu_export(self.tabel.rowAt(p.y()), self.tabel.viewport().mapToGlobal(p)))
        tema().schimbata.connect(self.actualizeaza_desene)
        self._actualizeaza_antet()
        self._actualizeaza_taburi()
        self.actualizeaza_desene()

    # ------------------------------------------------------------ date

    def _titlu_deschidere(self, d) -> str:
        return f"Deschiderea {d.index} · {d.eticheta}" + (f" · {self.g.etaj}" if self.g.etaj else "")

    def sincronizeaza(self) -> GrindaProiect:
        """Scrie formularele în `self.g` și îl întoarce."""
        self.g.materiale = self.materiale.materiale(self.g.materiale)
        self.g.armare_continua = self.materiale.armare_continua
        for t, d in zip(self.deschideri, self.g.deschideri):
            t.formular.scrie_in(d)
        return self.g

    def reincarca(self) -> None:
        """După ce `self.g` a fost modificat din afară (de exemplu recitit din ETABS)."""
        for t, d in zip(self.deschideri, self.g.deschideri):
            t.formular.seteaza(d, self._titlu_deschidere(d))
        self.rezultate.clear()
        for d in self.g.deschideri:
            d.rezultat = None
        self._actualizeaza_antet()
        self._actualizeaza_taburi()
        self.actualizeaza_desene()
        self._programeaza(range(len(self.deschideri)))

    def _modificat_deschidere(self, i: int) -> None:
        d = self.g.deschideri[i]
        if d.rezultat is not None or i in self.rezultate:
            d.rezultat = None
            self.rezultate.pop(i, None)
            self.deschideri[i].rezultate.goleste(vechi=True)
            self.aplica_redistribuirea()  # vecina pierde redistribuirea cu deschiderea invalidată
            self._actualizeaza_taburi()
        self._redesenare.start()
        self._programeaza([i])
        self.interactiv_grinda.programeaza()
        if self.deschideri[i].interactiv is not None:
            self.deschideri[i].interactiv.programeaza()
        self.modificat.emit()

    def deschidere_modificata(self, i: int) -> None:
        """`intrari` deschiderii i s-au modificat direct (nu din formular): invalidare și calcul automat."""
        self._modificat_deschidere(i)

    def reincarca_deschiderea(self, i: int) -> None:
        """Formularul deschiderii i se reface din `intrari` (ex. etrierii propuși), apoi calculul automat."""
        d = self.g.deschideri[i]
        self.deschideri[i].formular.seteaza(d, self._titlu_deschidere(d))
        self._modificat_deschidere(i)

    def recalculeaza(self, indici) -> None:
        """Deschiderile modificate direct în `intrari` (schița interactivă): formularul se reface din ele, apoi
        calculul imediat (fără să aștepte calculul automat), o singură reafișare la final."""
        indici = sorted({i for i in indici if 0 <= i < len(self.deschideri)})
        for i in indici:
            d = self.g.deschideri[i]
            self.deschideri[i].formular.seteaza(d, self._titlu_deschidere(d))
            self._modificat_deschidere(i)
        for i in indici:
            self.calculeaza_deschiderea(i, arata=False, dupa=False)
        self._dupa_calcul()

    def dupa_redistribuire(self, atinse: list) -> None:
        """Un transfer manual a modificat grinzi ale proiectului: fereastra le recalculează (și pe aceasta)."""
        if self.receivers("2redistribuire_aplicata(QVariantList)") > 0:  # legat de fereastră
            self.redistribuire_aplicata.emit(list(atinse))
        else:
            self.calculeaza_toate()

    def _programeaza(self, indici) -> None:
        """Calculul automat: deschiderile `indici` se recalculează după o pauză scurtă a editării."""
        if not self.cb_automat.isChecked():
            return
        self._de_calculat.update(indici)
        if self._de_calculat:
            self._calcul_automat.start()

    def calculeaza_modificate(self) -> None:
        """Recalculează deschiderile modificate de la ultimul calcul automat (o singură reafișare la final)."""
        indici, self._de_calculat = sorted(self._de_calculat), set()
        indici = [i for i in indici if i < len(self.deschideri)]
        if not indici:
            return
        for i in indici:
            self.calculeaza_deschiderea(i, arata=False, dupa=False)
        self._dupa_calcul()

    def _modificat_materiale(self) -> None:
        for i in range(len(self.deschideri)):
            self._modificat_deschidere(i)
        if not self.deschideri:
            self.modificat.emit()

    def _sincronizeaza_armare(self, i: int, cheie: str) -> None:
        """Păstrează armătura comună peste reazem, inclusiv în modul cu călăreți locali."""
        vecina = fata_vecina(self.g, i, cheie)
        if vecina is None:
            return
        j, fata, doar_rand1 = vecina
        if not (doar_rand1 or self.materiale.armare_continua):
            return
        cfg = self.deschideri[i].formular.configuratie(cheie)
        dest = self.deschideri[j].formular
        if doar_rand1:
            cfg = cfg[:1] + dest.configuratie(fata)[1:]
        dest.seteaza_configuratie(fata, cfg)
        self._modificat_deschidere(j)

    # ------------------------------------------------------------ calcul

    def calculeaza_deschiderea(self, i: int, arata: bool = True, dupa: bool = True) -> bool | None:
        """Calculează deschiderea i; întoarce True / False (verificări) sau None (date invalide).
        `dupa=False`: fără redistribuirea pe reazeme și reafișare (le face apelantul o dată, la final)."""
        self._de_calculat.discard(i)
        self.sincronizeaza()
        d, t = self.g.deschideri[i], self.deschideri[i]
        try:
            r = calculeaza(date_deschidere(d, self.g.materiale, f"{d.eticheta} / {self.g.etaj} – D{d.index}"))
        except DateInvalide as e:
            d.rezultat = None
            self.rezultate.pop(i, None)
            t.rezultate.afiseaza_erori(e.erori)
            if arata:
                t.dreapta.setCurrentWidget(t.rezultate)
            if dupa:
                self._dupa_calcul()
            return None
        self.rezultate[i] = r
        pr = self.proiect() if self.proiect is not None else None
        d.rezultat = rezultat_deschidere(self.g, d, r, pr.reguli_armare if pr is not None else None)
        if arata:
            t.dreapta.setCurrentWidget(t.rezultate)
        if dupa:  # redistribuirea pe reazemele comune poate schimba starea deschiderii și a vecinelor
            self._dupa_calcul()
        return bool(d.rezultat.get("ok"))

    def _avertizari(self, i: int) -> list[str]:
        d = self.g.deschideri[i]
        return ((d.etabs or {}).get("avertizari", []) + [f"Lanț: {a}" for a in self.g.avertizari]
                + abateri_reguli(d.intrari))

    def aplica_redistribuirea(self, fara_reazem_comun: bool = False) -> None:
        """Marchează redistribuirea pe reazemele comune în rezultate și reafișează panourile calculate."""
        try:
            prag, activ = self.reguli_redistribuire()
        except Exception:  # regulile proiectului nu se pot citi: pragul implicit
            prag, activ = red.PRAG_IMPLICIT, True
        self.transferuri = red.aplica(self.g, prag, activ and not fara_reazem_comun)
        for i, r in self.rezultate.items():
            if i < len(self.deschideri):
                self.deschideri[i].rezultate.afiseaza(r, self._avertizari(i), self.g.deschideri[i].rezultat)

    def calculeaza_toate(self, *, fara_reazem_comun: bool = False) -> None:
        for i in range(len(self.deschideri)):
            self.calculeaza_deschiderea(i, arata=False, dupa=False)
        self._dupa_calcul(fara_reazem_comun)
        self.taburi.setCurrentIndex(0)

    def calculeaza_curent(self) -> None:
        """F5: deschiderea afișată, sau toate dacă e afișat ansamblul."""
        i = self.taburi.currentIndex() - 1
        if i < 0:
            self.calculeaza_toate()
        else:
            self.calculeaza_deschiderea(i)

    def _dupa_calcul(self, fara_reazem_comun: bool = False) -> None:
        self.aplica_redistribuirea(fara_reazem_comun)
        self._actualizeaza_taburi()
        self.actualizeaza_desene()
        self._rapoarte_invechite()
        self.stare_schimbata.emit()

    def _rapoarte_invechite(self) -> None:
        """Rapoartele se regenerează la următoarea afișare (cel vizibil, imediat)."""
        self.interactiv_grinda.programeaza()
        for t in self.deschideri:
            if t.interactiv is not None:
                t.interactiv.programeaza()
        self.raport_grinda.marcheaza_invechit()
        for t in self.deschideri:
            if t.raport is not None:
                t.raport.marcheaza_invechit()

    # ------------------------------------------------------------ afișare

    def stare(self, i: int) -> bool | None:
        r = self.g.deschideri[i].rezultat
        return None if r is None else bool(r.get("ok"))

    def stare_detaliata(self, i: int) -> str | None:
        """None, „nu”, „atentie” (OK cu atenționări) sau „ok” – ca în CLI (`proiect info`) și în raport."""
        return stare_rezultat(self.g.deschideri[i].rezultat)

    def atentionari(self, i: int) -> list[str]:
        return list((self.g.deschideri[i].rezultat or {}).get("atentionari") or [])

    def _actualizeaza_antet(self) -> None:
        g = self.g
        self.lbl_titlu.setText(g.titlu + (f"  ·  etaj {g.etaj}" if g.etaj else ""))
        n = len(g.deschideri)
        info = [f"{n} {'deschidere' if n == 1 else 'deschideri'}", f"L total {g.lungime:.2f} m",
                "din ETABS" if g.sursa == "etabs" else "introdusă manual"]
        if g.membri:
            info.append("bare: " + " + ".join(g.membri))
        culoare = tema().c["atentie"]
        self.lbl_info.setText(" · ".join(info) + "".join(
            f"<br><span style='color:{culoare}'>⚠ {a}</span>" if a.startswith("Grindă compusă forțat") or
            a.startswith("Gol de") else f"<br>⚠ {a}" for a in g.avertizari))

    def _actualizeaza_taburi(self) -> None:
        for i, d in enumerate(self.g.deschideri):
            s = self.stare_detaliata(i)
            self.taburi.setTabText(i + 1, f"{SIMBOL_STARE[s]}  D{d.index} · {d.eticheta}")
            self.taburi.setTabToolTip(i + 1, {None: "necalculată (sau date modificate)", "ok": "toate verificările OK",
                                              "atentie": "verificările sunt îndeplinite, cu atenționări:",
                                              "nu": "există verificări neîndeplinite"}[s]
                                      + "".join(f"\n⚠ {a}" for a in self.atentionari(i)))
        self._completeaza_tabel()

    def _completeaza_tabel(self) -> None:
        self.tabel.setRowCount(0)
        for i, d in enumerate(self.g.deschideri):
            r = d.rezultat or {}
            sec = r.get("sectiuni", {})

            def raport(k):
                v = sec.get(k, {}).get("raport")
                red = (sec.get(k) or {}).get("redistribuire") or {}
                if v is not None and red.get("ok"):
                    return f"{fmt_raport(v)} → {fmt_raport(red['raport_final'])} ⇄"
                return "—" if v is None and not sec else ("∞" if v is None else fmt_raport(v))

            v = "—"
            if r:
                v = fmt_raport(r['V_Rd_s'] / r['V_etr']) if r.get("V_etr") else "∞"
            x = d.intrari
            valori = (f"D{d.index}", d.eticheta, f"{x['L']:.3f}", f"{x['b']:.0f} × {x['h']:.0f}",
                      raport("st"), raport("jos"), raport("dr"), v,
                      TEXT_STARE[self.stare_detaliata(i)])
            self.tabel.insertRow(i)
            for j, text in enumerate(valori):
                item = QTableWidgetItem(text)
                if 2 <= j <= 7:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == 8 and self.stare_detaliata(i) is not None:
                    item.setForeground(tema().culoare(CULOARE_STARE[self.stare_detaliata(i)]))
                    if self.atentionari(i):
                        item.setToolTip("\n".join(f"⚠ {a}" for a in self.atentionari(i)))
                self.tabel.setItem(i, j, item)

    def actualizeaza_desene(self) -> None:
        self.sincronizeaza()
        c = tema().c
        titlu = self.g.titlu + (f" · etaj {self.g.etaj}" if self.g.etaj else "")
        self.desen_ansamblu.seteaza(scena_ansamblu(self.g, c, titlu), pastreaza_vederea=True)
        for i, (t, d) in enumerate(zip(self.deschideri, self.g.deschideri)):
            t.desen.seteaza(scena_deschidere(d, self.g.materiale, c, self._titlu_deschidere(d), d.rezultat,
                                            rand1_continuu=fete_rand1_continuu(self.g, i)),
                            pastreaza_vederea=True)

    def _nume_fisier(self, i: int) -> str:
        return ("".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in self.g.titlu.replace("+", "_"))
                + (f"_{self.g.etaj}" if self.g.etaj else "") + (f"_D{i + 1}" if i >= 0 else ""))

    def _raport(self, deschideri: set[int] | None):
        """Raportul HTML (fișier) al grinzii sau al deschiderilor date; None dacă nu e legat de un proiect."""
        if self.genereaza_raport is None:
            return None
        self.sincronizeaza()
        return self.genereaza_raport(self.g, deschideri)

    def meniu_export(self, i: int, poz: QPoint, executa: bool = True) -> QMenu:
        """Meniul contextual: schița sau raportul, pe toată grinda sau doar pe deschiderea i (i < 0: grinda)."""
        m = QMenu(self)
        if 0 <= i < len(self.deschideri):
            d = self.g.deschideri[i]
            m.addSection(f"Deschiderea D{d.index} · {d.eticheta}")
            m.addAction("Exportă schița deschiderii…", lambda: self._exporta(i))
            m.addAction("Exportă raportul deschiderii…", lambda: self.exporta_raport(i))
            m.addAction("Arată raportul deschiderii", lambda: self._arata_raport(i))
        m.addSection(f"Grinda {self.g.titlu}")
        m.addAction("Exportă schița grinzii…", lambda: self._exporta(-1))
        m.addAction("Exportă raportul grinzii…", lambda: self.exporta_raport(-1))
        m.addAction("Arată raportul grinzii", lambda: self._arata_raport(-1))
        if executa:
            m.exec(poz)
        return m

    def _arata_raport(self, i: int) -> None:
        if i < 0:
            self.taburi.setCurrentIndex(0)
            self.sus_ansamblu.setCurrentWidget(self.raport_grinda)
        else:
            self.taburi.setCurrentIndex(i + 1)
            self.deschideri[i].dreapta.setCurrentWidget(self.deschideri[i].raport)

    def exporta_raport(self, i: int, destinatie: str | None = None) -> None:
        """Raportul grinzii (i < 0) sau al deschiderii i, în PDF sau HTML."""
        v = self.raport_grinda if i < 0 else self.deschideri[i].raport
        v.exporta(destinatie)

    def _exporta(self, i: int | None = None) -> None:
        if i is None or isinstance(i, bool):  # butonul „Exportă schița…”: vederea curentă
            i = self.taburi.currentIndex() - 1
        cale, _ = QFileDialog.getSaveFileName(self, "Exportă schița armării", f"armare_{self._nume_fisier(i)}.pdf",
                                              "PDF (*.pdf);;Imagine PNG (*.png);;Desen SVG (*.svg)")
        if cale:
            self.exporta(cale, i)

    def exporta(self, cale: str, i: int = -1) -> None:
        """Exportă ansamblul (i < 0) sau deschiderea i, pe fundal alb (tema deschisă)."""
        self.sincronizeaza()
        c = CULORI["deschisa"]
        titlu = self.g.titlu + (f" · etaj {self.g.etaj}" if self.g.etaj else "")
        if i < 0:
            scena = scena_ansamblu(self.g, c, titlu)
        else:
            d = self.g.deschideri[i]
            scena = scena_deschidere(d, self.g.materiale, c, self._titlu_deschidere(d), d.rezultat,
                                     rand1_continuu=fete_rand1_continuu(self.g, i))
        exporta(scena, cale, fundal=c["desen_fundal"])
