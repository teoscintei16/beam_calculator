"""Panoul „Grindă continuă”: schițele etajelor (pregătite toate la încărcare, schimbate din listă),
selecția manuală sau detecția automată a lanțului, regulile pe etichete (un lanț stabilit pe un etaj
se aplică pe toate etajele cu aceleași etichete), lista deschiderilor și trimiterea unei deschideri
în formular."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..etabs.conexiune import EtabsError
from ..etabs.continuitate.continuity import Chain
from ..etabs.lanturi import (
    PERETE_TRAVERSAT_MAX,
    ModelLanturi,
    descriere_reazem,
    deschideri_de_calcul,
    etaje_regula,
    lant_care_contine,
    lant_din_bare,
    lanturi_etaj,
    reazeme_deschidere,
)
from .schita import ScenaEtaj, SchitaEtaj, exporta_schita
from .tema import tema

COLOANE = ("Nr.", "Bare", "L [m]", "Lumina [m]", "Reazem început", "Reazem sfârșit", "Secțiuni")


class PanouLant(QWidget):
    cere_model = Signal()  # utilizatorul vrea geometria recitită din ETABS
    deschide_lant = Signal(object)  # lanțul ales → tab de grindă
    cere_pachete = Signal(list)  # lanțurile detectate (simple și continue) → grinzi în proiect, fără taburi
    etaj_schimbat = Signal(str)  # etajul ales în panou (fereastra își sincronizează lista)
    reguli_schimbate = Signal(list)  # [[etichete], …] – fereastra le salvează pentru modelul curent
    perete_schimbat = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ml: ModelLanturi | None = None
        self.etaj = ""
        self.selectie: list[str] = []
        self.lant: Chain | None = None
        self.scena: ScenaEtaj | None = None
        self.scene: dict[str, ScenaEtaj] = {}
        self.reguli: list[tuple[str, ...]] = []
        self._lanturi: dict[str, tuple[list[Chain], set[str]]] = {}  # cache pe etaj

        # rândul 1: etaj, mod, limita peretelui
        self.cb_etaj = QComboBox()
        self.cb_etaj.setMinimumContentsLength(6)
        self.btn_sus, self.btn_jos = QToolButton(), QToolButton()
        self.btn_sus.setArrowType(Qt.ArrowType.UpArrow)
        self.btn_jos.setArrowType(Qt.ArrowType.DownArrow)
        self.btn_sus.setToolTip("Etajul de deasupra (Page Up)")
        self.btn_jos.setToolTip("Etajul de dedesubt (Page Down)")
        self.btn_sus.setShortcut("PgUp")
        self.btn_jos.setShortcut("PgDown")
        self.rb_manual = QRadioButton("Selecție manuală")
        self.rb_auto = QRadioButton("Detectare automată")
        self.rb_manual.setChecked(True)
        self.btn_pachete = QPushButton("Creează pachetele de calcul")
        self.btn_pachete.setToolTip("Citește din ETABS toate grinzile detectate automat (simple și continue) și le "
                                    "adaugă în lista proiectului din stânga, câte un pachet de calcul pe grindă. "
                                    "Grinzile deja din proiect rămân neschimbate.")
        meniu = QMenu(self.btn_pachete)
        self.act_pachete_etaj = meniu.addAction("Etajul curent", lambda: self.cere_pachete.emit(self.lanturi_pachete()))
        meniu.addAction("Toate etajele", lambda: self.cere_pachete.emit(self.lanturi_pachete(toate=True)))
        self.btn_pachete.setMenu(meniu)
        self._mod = QButtonGroup(self)
        self._mod.addButton(self.rb_manual)
        self._mod.addButton(self.rb_auto)
        self.sb_perete = QDoubleSpinBox()
        self.sb_perete.setRange(0.0, 50.0)
        self.sb_perete.setDecimals(2)
        self.sb_perete.setSingleStep(0.1)
        self.sb_perete.setSuffix(" m")
        self.sb_perete.setValue(PERETE_TRAVERSAT_MAX)
        self.sb_perete.setToolTip(
            "Două grinzi despărțite de un perete cel mult atât de lung rămân continue (armarea trece prin perete).\n"
            "Un perete mai lung le desparte. Bare care se întâlnesc sub un unghi de peste ±45° nu sunt niciodată continue."
        )
        sus = QHBoxLayout()
        for w in (QLabel("Etaj:"), self.cb_etaj, self.btn_sus, self.btn_jos):
            sus.addWidget(w)
        sus.addSpacing(12)
        for w in (self.rb_manual, self.rb_auto, self.btn_pachete):
            sus.addWidget(w)
        sus.addSpacing(12)
        sus.addWidget(QLabel("Perete traversat ≤"))
        sus.addWidget(self.sb_perete)
        sus.addStretch()
        self.txt_cauta = QLineEdit()
        self.txt_cauta.setPlaceholderText("Caută eticheta (ex. B57) + Enter")
        self.txt_cauta.setClearButtonEnabled(True)
        self.txt_cauta.setMaximumWidth(240)
        sus.addWidget(self.txt_cauta)

        # rândul 2: acțiuni
        self.btn_goleste = QPushButton("Golește selecția")
        self.btn_regula = QPushButton("Aplică pe toate etajele")
        self.btn_regula.setToolTip("Salvează lanțul ales ca regulă pe etichete: pe orice etaj cu aceleași etichete "
                                   "grinzile formează aceeași grindă continuă.")
        self.btn_sterge_regula = QPushButton("Șterge regula")
        self.btn_potriveste = QPushButton("Încadrează")
        self.btn_export = QPushButton("Exportă schița…")
        self.btn_incarca = QPushButton("Recitește geometria")
        self.btn_incarca.setToolTip("Recitește geometria modelului din ETABS (după modificări în model).")
        actiuni = QHBoxLayout()
        for w in (self.btn_goleste, self.btn_regula, self.btn_sterge_regula, self.btn_potriveste, self.btn_export):
            actiuni.addWidget(w)
        actiuni.addStretch()
        actiuni.addWidget(self.btn_incarca)

        self.vedere = SchitaEtaj()
        self.lbl_info = QLabel("Conectează-te la ETABS: schițele etajelor se pregătesc automat.")
        self.lbl_info.setWordWrap(True)
        self.tabel = QTableWidget(0, len(COLOANE))
        self.tabel.setHorizontalHeaderLabels(COLOANE)
        self.tabel.verticalHeader().setVisible(False)
        self.tabel.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabel.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabel.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabel.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabel.horizontalHeader().setStretchLastSection(True)
        self.tabel.setMaximumHeight(180)
        self.btn_citeste = QPushButton("Deschide grinda  →")
        self.btn_citeste.setProperty("primar", True)
        self.btn_citeste.setMinimumHeight(34)
        self.btn_citeste.setToolTip("Citește din ETABS toate deschiderile lanțului ales și le deschide într-un tab "
                                    "(câte un sub-tab pentru fiecare deschidere).")

        l = QVBoxLayout(self)
        l.addLayout(sus)
        l.addLayout(actiuni)
        l.addWidget(self.vedere, 1)
        l.addWidget(self.lbl_info)
        l.addWidget(self.tabel)
        l.addWidget(self.btn_citeste)

        self.cb_etaj.currentTextChanged.connect(self._etaj_ales)
        self.btn_sus.clicked.connect(lambda: self._pas_etaj(-1))
        self.btn_jos.clicked.connect(lambda: self._pas_etaj(+1))
        self.btn_incarca.clicked.connect(self.cere_model)
        self.rb_auto.toggled.connect(self._schimba_mod)
        self.sb_perete.editingFinished.connect(self._perete_modificat)
        self.btn_goleste.clicked.connect(self.goleste)
        self.btn_regula.clicked.connect(self.salveaza_regula)
        self.btn_sterge_regula.clicked.connect(self.sterge_regula)
        self.btn_potriveste.clicked.connect(self.vedere.potriveste)
        self.btn_export.clicked.connect(self._exporta)
        self.vedere.clic_bara.connect(self.clic_bara)
        self.btn_citeste.clicked.connect(self._citeste)
        self.tabel.cellDoubleClicked.connect(lambda *_: self._citeste())
        self.txt_cauta.returnPressed.connect(self.cauta)
        tema().schimbata.connect(self._tema)
        self._actualizeaza_butoane()

    # ------------------------------------------------------------ model și etaje

    @property
    def automat(self) -> bool:
        return self.rb_auto.isChecked()

    def seteaza_model(self, ml: ModelLanturi | None, etaj: str = "", reguli=()) -> None:
        """Pregătește schițele tuturor etajelor; după aceea schimbarea etajului e instantanee."""
        self.ml = ml
        self.reguli = [tuple(r) for r in reguli]
        self._lanturi = {}
        self.scene = {}
        self.selectie, self.lant, self.scena = [], None, None
        self.cb_etaj.blockSignals(True)
        self.cb_etaj.clear()
        if ml is not None:
            ml.schimba_perete_max(self.sb_perete.value())
            etaje = ml.etaje_cu_grinzi()
            self.scene = {e: ScenaEtaj(ml, e) for e in etaje}
            self.cb_etaj.addItems(etaje)
        self.cb_etaj.blockSignals(False)
        if ml is None:
            self.vedere.setScene(None)
            self.vedere.scena = None
            self.tabel.setRowCount(0)
            self.lbl_info.setText("Conectează-te la ETABS: schițele etajelor se pregătesc automat.")
            self._actualizeaza_butoane()
            return
        self.seteaza_etaj(etaj if etaj in self.scene else (self.cb_etaj.itemText(0) if self.scene else ""))

    def seteaza_etaj(self, etaj: str) -> None:
        """Arată schița etajului. Lanțul ales se păstrează după etichete, dacă există și pe noul etaj."""
        if etaj == self.etaj and self.scena is not None and self.scena is self.scene.get(etaj):
            return
        etichete = [self.ml.eticheta(b) for b in self.selectie] if self.ml and self.selectie else []
        self.etaj = etaj
        if self.cb_etaj.currentText() != etaj and self.cb_etaj.findText(etaj) >= 0:
            self.cb_etaj.blockSignals(True)
            self.cb_etaj.setCurrentText(etaj)
            self.cb_etaj.blockSignals(False)
        self.selectie, self.lant = [], None
        self.scena = self.scene.get(etaj)
        if self.scena is None:
            self._actualizeaza_butoane()
            if self.ml is not None and etaj:
                self.lbl_info.setText(f"Etajul {etaj} nu are grinzi.")
            return
        self.vedere.afiseaza(self.scena)
        bare = [self.ml.bara(e, etaj) for e in etichete]
        if bare and None not in bare:
            if self.automat:
                self.lant = lant_care_contine(self.lanturi(), bare[0])
                self.selectie = [m.frame for m in self.lant.members] if self.lant else []
            else:
                self.alege_bare(bare)
                return
        self._redeseneaza()

    def _etaj_ales(self, etaj: str) -> None:
        self.seteaza_etaj(etaj)
        self.etaj_schimbat.emit(etaj)

    def _pas_etaj(self, pas: int) -> None:
        i = self.cb_etaj.currentIndex() + pas
        if 0 <= i < self.cb_etaj.count():
            self.cb_etaj.setCurrentIndex(i)

    def lanturi(self, etaj: str | None = None) -> list[Chain]:
        return self._lanturi_etaj(etaj or self.etaj)[0]

    def lanturi_pachete(self, toate: bool = False) -> list[Chain]:
        """Grinzile de calcul (lanțurile din reguli și cele detectate, simple sau continue) ale etajului curent
        sau ale tuturor etajelor, în ordinea etajelor din listă. Lanțurile fără deschideri de calcul se sar."""
        if self.ml is None:
            return []
        etaje = [self.cb_etaj.itemText(k) for k in range(self.cb_etaj.count())] if toate else [self.etaj]
        return [c for e in etaje if e for c in self.lanturi(e) if deschideri_de_calcul(self.ml, c)]

    def _lanturi_etaj(self, etaj: str) -> tuple[list[Chain], set[str]]:
        if etaj not in self._lanturi:
            self._lanturi[etaj] = lanturi_etaj(self.ml, etaj, self.reguli)
        return self._lanturi[etaj]

    def _perete_modificat(self) -> None:
        if self.ml is None or abs(self.ml.toleranta.wall_max_cross - self.sb_perete.value()) < 1e-9:
            return
        self.ml.schimba_perete_max(self.sb_perete.value())
        self._lanturi = {}
        self.perete_schimbat.emit(self.sb_perete.value())
        if self.automat and self.selectie:
            self.lant = lant_care_contine(self.lanturi(), self.selectie[0])
            self.selectie = [m.frame for m in self.lant.members] if self.lant else [self.selectie[0]]
            self._redeseneaza()
        else:
            self.alege_bare(self.selectie)

    def goleste(self) -> None:
        self.selectie, self.lant = [], None
        self._redeseneaza()

    def _schimba_mod(self) -> None:
        if not self.automat and self.lant is not None:
            self.selectie = [m.frame for m in self.lant.members]  # pornești din lanțul detectat
        self._redeseneaza()

    # ------------------------------------------------------------ reguli pe etichete

    def regula_curenta(self) -> tuple[str, ...] | None:
        """Regula (etichetele) din care face parte lanțul ales, dacă există."""
        if self.lant is None or self.ml is None:
            return None
        etichete = set(self.ml.etichete(self.lant))
        return next((r for r in self.reguli if set(r) <= etichete and self.lant.id in self._lanturi_etaj(self.etaj)[1]),
                    None)

    def salveaza_regula(self) -> None:
        if self.lant is None or len(self.lant.spans) < 2 or self.ml is None:
            return
        alese = set(self.selectie) or {m.frame for m in self.lant.members}
        etichete = tuple(self.ml.eticheta(m.frame) for m in self.lant.members
                         if m.frame in alese and not self.ml.ignorata(m.frame))
        folosite = set(etichete)
        self.reguli = [r for r in self.reguli if not (set(r) & folosite)] + [etichete]
        self._dupa_reguli()

    def sterge_regula(self) -> None:
        r = self.regula_curenta()
        if r is not None:
            self.reguli.remove(r)
            self._dupa_reguli()

    def _dupa_reguli(self) -> None:
        self._lanturi = {}
        self.reguli_schimbate.emit([list(r) for r in self.reguli])
        if self.lant is not None:  # lanțul ales, recompus din reguli
            self.lant = lant_care_contine(self.lanturi(), self.lant.members[0].frame) or self.lant
        self._redeseneaza()

    # ------------------------------------------------------------ selecție

    def clic_bara(self, nume: str) -> None:
        if self.ml is None:
            return
        if self.automat:
            self.lant = lant_care_contine(self.lanturi(), nume)
            self.selectie = [m.frame for m in self.lant.members] if self.lant else [nume]
            self._redeseneaza(eroare=None if self.lant else
                              f"Grinda {self.ml.eticheta(nume)} nu face parte dintr-un lanț detectat "
                              "(de exemplu, e în întregime peste un perete).")
            return
        if nume in self.selectie:
            self.selectie.remove(nume)
        elif self.ml.ignorata(nume):
            self._redeseneaza(eroare=f"{self.ml.eticheta(nume)} ({self.ml.model.frames[nume].section}) e în lista barelor "
                                     "ignorate: se adaugă singură ca legătură peste perete, nu se alege.")
            return
        else:
            self.selectie.append(nume)
        self.alege_bare(self.selectie)

    def alege_bare(self, bare: list[str]) -> None:
        """Compune lanțul din barele date (mod manual)."""
        self.selectie = list(bare)
        self.lant, eroare = None, None
        if self.selectie:
            try:
                # utilizatorul decide: barele care nu formează o grindă continuă se leagă totuși (forțat),
                # iar motivul apare ca avertizare; rămân erori doar barele de pe etaje diferite
                self.lant = lant_din_bare(self.ml, self.selectie, fortat=True)
            except EtabsError as e:
                eroare = str(e)
        self._redeseneaza(eroare)

    def _redeseneaza(self, eroare: str | None = None) -> None:
        if self.scena is None:
            return
        lanturi, din_reguli = self._lanturi_etaj(self.etaj)
        if self.automat:
            self.scena.coloreaza_lanturi(lanturi, din_reguli)
        else:  # în modul manual se văd doar regulile
            self.scena.coloreaza_lanturi([c for c in lanturi if c.id in din_reguli], din_reguli)
        self.scena.evidentiaza(self.selectie, self.lant)
        self._completeaza_tabel()
        regula = self.regula_curenta()
        if eroare:
            self.lbl_info.setText(f"<span style='color:{tema().c['eroare']}'>{eroare}</span>")
        elif self.lant:
            n = len(deschideri_de_calcul(self.ml, self.lant))
            text = (f"<b>{'Grindă continuă' if n > 1 else 'Grindă'}:</b> {self.ml.titlu(self.lant)} — "
                    f"{n} {'deschideri' if n != 1 else 'deschidere'}, L = {self.lant.length:.2f} m")
            if regula:
                text += f"<br>Regulă pe etichete, aplicată pe etajele: {', '.join(etaje_regula(self.ml, list(regula)))}"
            if self.lant.warnings:
                culoare = tema().c["atentie"]
                text += "".join(f"<br><span style='color:{culoare}'>⚠ {w}</span>" if self.lant.forced and k < 3
                                else f"<br>⚠ {w}" for k, w in enumerate(self.lant.warnings))
            self.lbl_info.setText(text)
        elif self.automat:
            n = sum(len(c.spans) > 1 for c in lanturi)
            simple = sum(len(c.spans) == 1 for c in lanturi)
            self.lbl_info.setText(f"{n} grinzi continue și {simple} simple pe etajul {self.etaj} (colorate; cele din "
                                  "reguli mai groase). Clic pe o grindă alege lanțul ei; „Creează pachetele de "
                                  "calcul” le adaugă pe toate în proiect.")
        else:
            self.lbl_info.setText(
                "Clic pe grinzile care formează grinda continuă (clic din nou o scoate); grinzile despărțite de un "
                "perete se leagă prin bara de peste perete. Tragere pe spațiul gol: deplasare; rotița: zoom."
                + (f" {len(din_reguli)} lanțuri din reguli pe acest etaj (colorate)." if din_reguli else "")
            )
        self._actualizeaza_butoane()

    def _completeaza_tabel(self) -> None:
        self.tabel.setRowCount(0)
        if not self.lant:
            return
        for d in deschideri_de_calcul(self.ml, self.lant):
            st, dr = reazeme_deschidere(self.lant, d)
            valori = (
                str(d.index), " + ".join(self.ml.eticheta(b) for b in d.members), f"{d.length:.3f}",
                f"{d.clear_length:.3f}", _reazem(descriere_reazem(st), st, "after"),
                _reazem(descriere_reazem(dr), dr, "before"), ", ".join(d.sections) + (" (consolă)" if d.cantilever else ""),
            )
            valori = (valori[0], " + ".join(self.ml.eticheta(b) for b in d.members if not self.ml.ignorata(b))
                      or valori[1], *valori[2:])
            r = self.tabel.rowCount()
            self.tabel.insertRow(r)
            for c, v in enumerate(valori):
                item = QTableWidgetItem(v)
                if c in (0, 2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabel.setItem(r, c, item)
        self.tabel.selectRow(0)

    def _actualizeaza_butoane(self) -> None:
        are_model = self.ml is not None
        for w in (self.cb_etaj, self.btn_sus, self.btn_jos, self.rb_manual, self.rb_auto, self.sb_perete,
                  self.btn_goleste, self.btn_potriveste, self.btn_export, self.btn_incarca, self.txt_cauta,
                  self.btn_pachete):
            w.setEnabled(are_model)
        regula = self.regula_curenta() if are_model else None
        self.btn_regula.setEnabled(self.lant is not None and len(self.lant.spans) > 1 and regula is None)
        self.btn_sterge_regula.setEnabled(regula is not None)
        self.btn_citeste.setEnabled(self.lant is not None and bool(deschideri_de_calcul(self.ml, self.lant)))

    def deschidere_selectata(self) -> int | None:
        r = self.tabel.currentRow()
        return int(self.tabel.item(r, 0).text()) if r >= 0 and self.tabel.item(r, 0) else None

    def _citeste(self) -> None:
        if self.lant is not None:
            self.deschide_lant.emit(self.lant)

    def cauta(self) -> None:
        """Alege grinda cu eticheta scrisă, pe etajul curent, și o aduce în centrul vederii."""
        text = self.txt_cauta.text().strip()
        if not text or self.ml is None:
            return
        nume = self.ml.bara(text, self.etaj) or self.ml.bara(text.upper(), self.etaj)
        if nume is None or self.scena is None or nume not in self.scena.bare:
            self.lbl_info.setText(f"<span style='color:{tema().c['eroare']}'>Eticheta {text} nu e o grindă "
                                  f"pe etajul {self.etaj}.</span>")
            return
        if nume not in self.selectie or self.automat:
            self.clic_bara(nume)
        self.vedere.centerOn(self.scena.bare[nume])

    def seteaza_ignorate(self, sabloane: list[str]) -> None:
        """Altă listă de bare ignorate: schițele și lanțurile se refac."""
        if self.ml is None:
            return
        self.ml.ignorate = list(sabloane)
        etaj = self.etaj
        self.seteaza_model(self.ml, etaj, self.reguli)

    def _tema(self) -> None:
        for sc in self.scene.values():
            sc.aplica_tema()
        self._redeseneaza()

    def _exporta(self) -> None:
        if self.ml is None:
            return
        cale, _ = QFileDialog.getSaveFileName(self, "Exportă schița", f"schita_{self.etaj}.png",
                                              "Imagine PNG (*.png);;Desen SVG (*.svg)")
        if cale:
            lanturi, din_reguli = self._lanturi_etaj(self.etaj)
            exporta_schita(self.ml, self.etaj, cale, lanturi if self.automat else
                           [c for c in lanturi if c.id in din_reguli], self.selectie, self.lant)


def _reazem(text: str, s, latura: str) -> str:
    if s is None:
        return text
    zona = s.offset_after if latura == "after" else s.offset_before
    return f"{text}  (zonă rigidă {zona:.2f} m)" if zona else text
