"""Panoul „Grindă continuă”: schița etajului, selecția manuală sau detecția automată a lanțului,
lista deschiderilor și trimiterea unei deschideri în formular."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..etabs.conexiune import EtabsError
from ..etabs.continuitate.continuity import Chain
from ..etabs.lanturi import (
    ModelLanturi,
    descriere_reazem,
    detecteaza,
    lant_care_contine,
    lant_din_bare,
    reazeme_deschidere,
)
from .schita import ScenaEtaj, SchitaEtaj, exporta_schita

COLOANE = ("Nr.", "Bare", "L [m]", "Lumina [m]", "Reazem început", "Reazem sfârșit", "Secțiuni")


class PanouLant(QWidget):
    cere_model = Signal()  # utilizatorul vrea schița: fereastra citește geometria din ETABS
    citeste_deschidere = Signal(object, int)  # (lanț, indexul deschiderii)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ml: ModelLanturi | None = None
        self.etaj = ""
        self.selectie: list[str] = []
        self.lant: Chain | None = None
        self.scena: ScenaEtaj | None = None

        self.btn_incarca = QPushButton("Încarcă schița etajului")
        self.btn_incarca.setToolTip("Citește geometria întregului model din ETABS (~10 s), o singură dată pe conexiune.")
        self.rb_manual = QRadioButton("Selecție manuală")
        self.rb_auto = QRadioButton("Detectare automată")
        self.rb_manual.setChecked(True)
        self._mod = QButtonGroup(self)
        self._mod.addButton(self.rb_manual)
        self._mod.addButton(self.rb_auto)
        self.btn_goleste = QPushButton("Golește selecția")
        self.btn_potriveste = QPushButton("Încadrează")
        self.btn_export = QPushButton("Exportă schița…")
        sus = QHBoxLayout()
        for w in (self.btn_incarca, self.rb_manual, self.rb_auto, self.btn_goleste, self.btn_potriveste, self.btn_export):
            sus.addWidget(w)
        sus.addStretch()

        self.vedere = SchitaEtaj()
        self.lbl_info = QLabel("Conectează-te la ETABS și încarcă schița etajului.")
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
        self.btn_citeste = QPushButton("Citește deschiderea selectată în formular")

        l = QVBoxLayout(self)
        l.addLayout(sus)
        l.addWidget(self.vedere, 1)
        l.addWidget(self.lbl_info)
        l.addWidget(self.tabel)
        l.addWidget(self.btn_citeste)

        self.btn_incarca.clicked.connect(self.cere_model)
        self.rb_auto.toggled.connect(self._schimba_mod)
        self.btn_goleste.clicked.connect(self.goleste)
        self.btn_potriveste.clicked.connect(self.vedere.potriveste)
        self.btn_export.clicked.connect(self._exporta)
        self.vedere.clic_bara.connect(self.clic_bara)
        self.btn_citeste.clicked.connect(self._citeste)
        self.tabel.cellDoubleClicked.connect(lambda *_: self._citeste())
        self._actualizeaza_butoane()

    # ------------------------------------------------------------ stare

    @property
    def automat(self) -> bool:
        return self.rb_auto.isChecked()

    def seteaza_model(self, ml: ModelLanturi | None, etaj: str = "") -> None:
        self.ml = ml
        self.seteaza_etaj(etaj or self.etaj)

    def seteaza_etaj(self, etaj: str) -> None:
        self.etaj = etaj
        self.selectie, self.lant = [], None
        if self.ml is None or not etaj:
            self._actualizeaza_butoane()
            return
        self.scena = ScenaEtaj(self.ml, etaj)
        self.vedere.afiseaza(self.scena)
        self._redeseneaza()
        if not self.scena.bare:
            self.lbl_info.setText(f"Etajul {etaj} nu are grinzi.")

    def goleste(self) -> None:
        self.selectie, self.lant = [], None
        self._redeseneaza()

    def _schimba_mod(self) -> None:
        if not self.automat and self.lant is not None:
            self.selectie = [m.frame for m in self.lant.members]  # pornești din lanțul detectat
        self._redeseneaza()

    # ------------------------------------------------------------ selecție

    def clic_bara(self, nume: str) -> None:
        if self.ml is None:
            return
        if self.automat:
            self.lant = lant_care_contine(detecteaza(self.ml, self.etaj), nume)
            self.selectie = [m.frame for m in self.lant.members] if self.lant else [nume]
            self._redeseneaza(eroare=None if self.lant else
                              f"Grinda {self.ml.eticheta(nume)} nu face parte dintr-un lanț detectat "
                              "(de exemplu, e peste un perete lung).")
            return
        if nume in self.selectie:
            self.selectie.remove(nume)
        else:
            self.selectie.append(nume)
        self.alege_bare(self.selectie)

    def alege_bare(self, bare: list[str]) -> None:
        """Compune lanțul din barele date (mod manual)."""
        self.selectie = list(bare)
        self.lant, eroare = None, None
        if self.selectie:
            try:
                self.lant = lant_din_bare(self.ml, self.selectie)
            except EtabsError as e:
                eroare = str(e)
        self._redeseneaza(eroare)

    def _redeseneaza(self, eroare: str | None = None) -> None:
        if self.scena is None:
            return
        self.scena.coloreaza_lanturi(detecteaza(self.ml, self.etaj) if self.automat else None)
        self.scena.evidentiaza(self.selectie, self.lant)
        self._completeaza_tabel()
        if eroare:
            self.lbl_info.setText(f"<span style='color:#b91c1c'>{eroare}</span>")
        elif self.lant:
            etichete = " + ".join(self.ml.etichete(self.lant))
            self.lbl_info.setText(
                f"<b>Grindă continuă:</b> {etichete} — {len(self.lant.spans)} deschideri, "
                f"L = {self.lant.length:.2f} m" + (f"<br>⚠ {'; '.join(self.lant.warnings)}" if self.lant.warnings else "")
            )
        elif self.automat:
            n = len(detecteaza(self.ml, self.etaj))
            self.lbl_info.setText(f"{n} lanțuri detectate pe etajul {self.etaj} (cele continue sunt colorate). "
                                  "Clic pe o grindă alege lanțul ei.")
        else:
            self.lbl_info.setText("Clic pe grinzile care formează grinda continuă (clic din nou o scoate). "
                                  "Trage cu mouse-ul pentru deplasare, rotița pentru zoom.")
        self._actualizeaza_butoane()

    def _completeaza_tabel(self) -> None:
        self.tabel.setRowCount(0)
        if not self.lant:
            return
        for d in self.lant.spans:
            st, dr = reazeme_deschidere(self.lant, d)
            valori = (
                str(d.index), " + ".join(self.ml.eticheta(b) for b in d.members), f"{d.length:.3f}",
                f"{d.clear_length:.3f}", _reazem(descriere_reazem(st), st, "after"),
                _reazem(descriere_reazem(dr), dr, "before"), ", ".join(d.sections) + (" (consolă)" if d.cantilever else ""),
            )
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
        for w in (self.rb_manual, self.rb_auto, self.btn_goleste, self.btn_potriveste, self.btn_export):
            w.setEnabled(are_model)
        self.btn_citeste.setEnabled(self.lant is not None)

    def deschidere_selectata(self) -> int | None:
        r = self.tabel.currentRow()
        return int(self.tabel.item(r, 0).text()) if r >= 0 and self.tabel.item(r, 0) else None

    def _citeste(self) -> None:
        index = self.deschidere_selectata()
        if self.lant is not None and index is not None:
            self.citeste_deschidere.emit(self.lant, index)

    def _exporta(self) -> None:
        if self.ml is None:
            return
        cale, _ = QFileDialog.getSaveFileName(self, "Exportă schița", f"schita_{self.etaj}.png",
                                              "Imagine PNG (*.png);;Desen SVG (*.svg)")
        if cale:
            exporta_schita(self.ml, self.etaj, cale, detecteaza(self.ml, self.etaj) if self.automat else None,
                           self.selectie, self.lant)


def _reazem(text: str, s, latura: str) -> str:
    if s is None:
        return text
    zona = s.offset_after if latura == "after" else s.offset_before
    return f"{text}  (zonă rigidă {zona:.2f} m)" if zona else text
