"""Dialoguri: barele ignorate, grinda introdusă manual."""

from __future__ import annotations

import fnmatch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
)


class DialogIgnorate(QDialog):
    """Barele ignorate: secțiunile bifate din model și șabloane (ex. „dummy*”, „B9?”).

    O bară e ignorată dacă secțiunea sau eticheta ei se potrivește cu un șablon. Barele ignorate rămân
    legături (de exemplu peste un perete), dar nu sunt grinzi de calculat."""

    def __init__(self, sabloane: list[str], sectiuni: list[tuple[str, int]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bare ignorate")
        self.setMinimumSize(420, 480)
        self.txt = QLineEdit(", ".join(p for p in sabloane if not _sectiune_exacta(p, sectiuni)))
        self.txt.setPlaceholderText("ex. dummy*, *rigid*")
        self.lista = QListWidget()
        for nume, n in sectiuni:
            it = QListWidgetItem(f"{nume}   ({n} bare)")
            it.setData(Qt.ItemDataRole.UserRole, nume)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if _potrivit(nume, sabloane) else Qt.CheckState.Unchecked)
            self.lista.addItem(it)
        self.txt.textChanged.connect(self._actualizeaza_bife)
        info = QLabel("Barele ignorate nu se calculează: se folosesc doar ca legături (de exemplu centurile "
                      "„dummy” peste pereți, prin care trece armătura). În schiță apar punctate.")
        info.setWordWrap(True)
        info.setProperty("rol", "estompat")
        butoane = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        butoane.accepted.connect(self.accept)
        butoane.rejected.connect(self.reject)
        l = QVBoxLayout(self)
        l.addWidget(info)
        l.addWidget(QLabel("Șabloane (separate prin virgulă; se potrivesc cu secțiunea sau eticheta):"))
        l.addWidget(self.txt)
        l.addWidget(QLabel("Secțiunile grinzilor din model:"))
        l.addWidget(self.lista, 1)
        l.addWidget(butoane)

    def _sabloane_text(self) -> list[str]:
        return [p.strip() for p in self.txt.text().split(",") if p.strip()]

    def _actualizeaza_bife(self) -> None:
        p = self._sabloane_text()
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            if _potrivit(it.data(Qt.ItemDataRole.UserRole), p):
                it.setCheckState(Qt.CheckState.Checked)

    def sabloane(self) -> list[str]:
        p = self._sabloane_text()
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            nume = it.data(Qt.ItemDataRole.UserRole)
            if it.checkState() == Qt.CheckState.Checked and not _potrivit(nume, p):
                p.append(nume)
        return p


def _potrivit(nume: str, sabloane) -> bool:
    return any(fnmatch.fnmatchcase(nume.lower(), s.strip().lower()) for s in sabloane if s.strip())


def _sectiune_exacta(sablon: str, sectiuni) -> bool:
    return any(sablon.lower() == n.lower() for n, _ in sectiuni)


class DialogGrindaManuala(QDialog):
    """Grindă nouă, fără ETABS: titlul, etajul, numărul de deschideri și lungimea lor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Grindă nouă (introducere manuală)")
        self.titlu = QLineEdit("Grinda 1")
        self.etaj = QLineEdit()
        self.etaj.setPlaceholderText("opțional")
        self.n = QSpinBox()
        self.n.setRange(1, 20)
        self.n.setValue(1)
        self.L = QDoubleSpinBox()
        self.L.setRange(0.1, 50)
        self.L.setDecimals(2)
        self.L.setSuffix(" m")
        self.L.setValue(5.0)
        f = QFormLayout(self)
        f.addRow("Titlu", self.titlu)
        f.addRow("Etaj", self.etaj)
        f.addRow("Deschideri", self.n)
        f.addRow("Lungimea fiecăreia", self.L)
        butoane = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        butoane.accepted.connect(self.accept)
        butoane.rejected.connect(self.reject)
        f.addRow(butoane)
