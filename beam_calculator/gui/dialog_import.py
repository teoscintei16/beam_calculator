"""Alegerea grinzilor de importat dintr-un alt proiect (sau de exportat într-un proiect nou)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from ..proiect import GrindaProiect

DUBLURI = (("redenumeste", "se adaugă ca o copie redenumită"), ("sari", "se sar"), ("inlocuieste", "se înlocuiesc"))


class DialogAlegeGrinzi(QDialog):
    def __init__(self, grinzi: list[GrindaProiect], titlu: str, info: str = "", cu_dubluri: bool = True,
                 existente: set | None = None, bifate: set | None = None, parent=None):
        super().__init__(parent)
        from ..proiect import cheie_grinda
        self.setWindowTitle(titlu)
        self.resize(520, 480)
        self.lista = QListWidget()
        for g in grinzi:
            dubla = existente is not None and cheie_grinda(g) in existente
            it = QListWidgetItem(f"{g.titlu}{' / ' + g.etaj if g.etaj else ''} – {len(g.deschideri)} deschideri"
                                 + ("  (există deja în proiect)" if dubla else ""))
            it.setData(Qt.ItemDataRole.UserRole, g.id)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if bifate is None or g.id in bifate else Qt.CheckState.Unchecked)
            self.lista.addItem(it)
        toate, niciuna = QPushButton("Toate"), QPushButton("Niciuna")
        toate.clicked.connect(lambda: self._bifeaza(True))
        niciuna.clicked.connect(lambda: self._bifeaza(False))
        self.cb_dubluri = QComboBox()
        for cheie, text in DUBLURI:
            self.cb_dubluri.addItem(text, cheie)
        butoane = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        butoane.accepted.connect(self.accept)
        butoane.rejected.connect(self.reject)
        l = QVBoxLayout(self)
        if info:
            lbl = QLabel(info)
            lbl.setWordWrap(True)
            lbl.setProperty("rol", "estompat")
            l.addWidget(lbl)
        l.addWidget(self.lista, 1)
        r = QHBoxLayout()
        r.addWidget(toate)
        r.addWidget(niciuna)
        r.addStretch(1)
        if cu_dubluri:
            r.addWidget(QLabel("Grinzile care există deja:"))
            r.addWidget(self.cb_dubluri)
        l.addLayout(r)
        l.addWidget(butoane)

    def _bifeaza(self, da: bool) -> None:
        for i in range(self.lista.count()):
            self.lista.item(i).setCheckState(Qt.CheckState.Checked if da else Qt.CheckState.Unchecked)

    def ids(self) -> list[str]:
        return [self.lista.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.lista.count())
                if self.lista.item(i).checkState() == Qt.CheckState.Checked]

    def dubluri(self) -> str:
        return self.cb_dubluri.currentData()
