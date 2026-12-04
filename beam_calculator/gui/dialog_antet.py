"""Datele lucrării pentru antetul și cartușul raportului de calcul (Setări → Date pentru raport…)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from ..proiect import CAMPURI_ANTET


class DialogAntet(QDialog):
    def __init__(self, antet: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Date pentru raport")
        self.setMinimumWidth(520)
        info = QLabel("Apar în antetul raportului de calcul și în cartușul cu semnături. Câmpurile goale nu se "
                      "afișează. Se salvează în proiect.")
        info.setWordWrap(True)
        info.setProperty("rol", "estompat")
        form = QFormLayout()
        self.campuri: dict[str, QLineEdit] = {}
        for cheie, eticheta in CAMPURI_ANTET:
            e = QLineEdit(str(antet.get(cheie, "") or ""))
            self.campuri[cheie] = e
            form.addRow(eticheta, e)
        self.cb_implicite = QCheckBox("Folosește și ca implicite pentru proiectele noi")
        butoane = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        butoane.accepted.connect(self.accept)
        butoane.rejected.connect(self.reject)
        l = QVBoxLayout(self)
        l.addWidget(info)
        l.addLayout(form)
        l.addWidget(self.cb_implicite)
        l.addWidget(butoane)

    def antet(self) -> dict:
        return {k: e.text().strip() for k, e in self.campuri.items() if e.text().strip()}
