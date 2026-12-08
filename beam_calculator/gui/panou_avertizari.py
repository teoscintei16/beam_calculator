"""Panoul „Avertizări”: toate avertizările proiectului într-un singur loc, pe gravitate (blocant / atenție /
informativ), cu filtre și cu salt la grinda / deschiderea lor. Lista e cea din `avertizari.avertizari_proiect`,
aceeași cu `proiect avertizari` din CLI."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..avertizari import ATENTIE, BLOCANT, GRAVITATI, INFO, NUME_GRAVITATE, Avertizare, avertizari_proiect
from .tema import tema

SIMBOL_GRAVITATE = {BLOCANT: "✘", ATENTIE: "⚠", INFO: "i"}
CULOARE_GRAVITATE = {BLOCANT: "eroare", ATENTIE: "atentie"}
NUME_SURSA = {"lant": "lanț ETABS", "etabs": "ETABS", "etrieri": "etrieri", "armare": "armare", "calcul": "calcul"}
COLOANE = ["Gravitate", "Grindă", "Deschiderea", "Sursa", "Text"]


class PanouAvertizari(QWidget):
    # (id grindă, indicele deschiderii; -1 = toată grinda): fereastra deschide tabul
    ales = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._toate: list[Avertizare] = []
        self.cb_gravitate = QComboBox()
        self.cb_gravitate.addItem("Toate", "")
        for k in GRAVITATI:
            self.cb_gravitate.addItem(f"{SIMBOL_GRAVITATE[k]} {NUME_GRAVITATE[k]}", k)
        self.cb_gravitate.setToolTip("Blocante: verdictul nu trece sau datele lipsesc. Atenționări: verdictul trece, "
                                     "dar cere decizia proiectantului. Informative: de știut.")
        self.cb_etaj = QComboBox()
        self.cb_etaj.addItem("Toate etajele", None)
        self.lbl_numar = QLabel()
        for cb in (self.cb_gravitate, self.cb_etaj):
            cb.currentIndexChanged.connect(self._umple)
        sus = QHBoxLayout()
        sus.setContentsMargins(4, 2, 4, 2)
        sus.addWidget(QLabel("Arată:"))
        sus.addWidget(self.cb_gravitate)
        sus.addWidget(self.cb_etaj)
        sus.addStretch(1)
        sus.addWidget(self.lbl_numar)
        self.lista = QTreeWidget()
        self.lista.setHeaderLabels(COLOANE)
        self.lista.setRootIsDecorated(False)
        self.lista.setAlternatingRowColors(True)
        self.lista.setUniformRowHeights(True)
        for j, w in enumerate((95, 170, 110, 80)):
            self.lista.setColumnWidth(j, w)
        self.lista.itemActivated.connect(self._element_ales)
        self.lista.itemDoubleClicked.connect(self._element_ales)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addLayout(sus)
        lay.addWidget(self.lista)

    # ------------------------------------------------------------ date

    def actualizeaza(self, proiect) -> None:
        """Recitește avertizările din rezultatele salvate (după un calcul, import, ștergere…); filtrele rămân."""
        self._toate = avertizari_proiect(proiect)
        etaj = self.cb_etaj.currentData()
        etaje = sorted({g.etaj for g in proiect.grinzi if g.etaj})
        self.cb_etaj.blockSignals(True)
        self.cb_etaj.clear()
        self.cb_etaj.addItem("Toate etajele", None)
        for e in etaje:
            self.cb_etaj.addItem(f"etaj {e}", e)
        self.cb_etaj.setCurrentIndex(max(0, self.cb_etaj.findData(etaj)) if etaj in etaje else 0)
        self.cb_etaj.blockSignals(False)
        self._umple()

    def numar(self) -> dict[str, int]:
        """Câte avertizări de fiecare gravitate are proiectul (fără filtre)."""
        return {k: sum(a.gravitate == k for a in self._toate) for k in GRAVITATI}

    def afisate(self) -> list[Avertizare]:
        """Avertizările care trec de filtre, în ordinea din listă."""
        g, e = self.cb_gravitate.currentData(), self.cb_etaj.currentData()
        return [a for a in self._toate if (not g or a.gravitate == g) and (e is None or a.etaj == e)]

    def text_titlu(self) -> str:
        n = self.numar()
        return f"Avertizări  ✘ {n[BLOCANT]}  ⚠ {n[ATENTIE]}  i {n[INFO]}"

    # ------------------------------------------------------------ afișare

    def _umple(self) -> None:
        self.lista.clear()
        c = tema()
        for a in self.afisate():
            loc = a.grinda + (f"@{a.etaj}" if a.etaj else "")
            it = QTreeWidgetItem([f"{SIMBOL_GRAVITATE[a.gravitate]} {NUME_GRAVITATE[a.gravitate]}", loc,
                                  a.eticheta or "toată grinda", NUME_SURSA.get(a.sursa, a.sursa), a.text])
            it.setData(0, Qt.ItemDataRole.UserRole, (a.grinda_id, -1 if a.deschidere is None else a.deschidere))
            it.setToolTip(4, a.text)
            if a.gravitate in CULOARE_GRAVITATE:
                it.setForeground(0, c.culoare(CULOARE_GRAVITATE[a.gravitate]))
            self.lista.addTopLevelItem(it)
        n = self.numar()
        self.lbl_numar.setText(f"{len(self.afisate())} din {len(self._toate)}  ·  ✘ {n[BLOCANT]}  ⚠ {n[ATENTIE]}  "
                               f"i {n[INFO]}")
        dock = self.parent()
        if dock is not None and hasattr(dock, "setWindowTitle"):
            dock.setWindowTitle(self.text_titlu())

    def _element_ales(self, item: QTreeWidgetItem, _coloana: int = 0) -> None:
        id_, i = item.data(0, Qt.ItemDataRole.UserRole)
        self.ales.emit(id_, i)
