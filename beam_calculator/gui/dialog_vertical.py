"""Dialogul redistribuirii pe verticală: analiza pentru grinda curentă (grinzile aliniate de pe etajele vecine),
factorii propuși pe fiecare deschidere și sens, motivul când nu se poate; „Aplică” scrie transferurile (fereastra
re-armează și recalculează grinzile atinse), „Anulează transferurile” le șterge.

Calculul e în `beam_calculator.redistribuire_verticala`; parametrii în reguli (grupul „Redistribuire verticală”)."""

from __future__ import annotations

import html
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
)

from .. import redistribuire_verticala as rv
from ..proiect import GrindaProiect, Proiect
from ..propunere import Reguli
from .tema import tema

COLOANE = ("Deschidere · sens", "Etaj", "Δ etaje", "Rol", "S [kNm]", "MRd/MEd armare pusă", "MRd/MEd maxim",
           "Factor înainte", "Factor propus", "Observație")
ROL = {"tinta": "cedează", "donator": "preia", "fara": "fără rezervă"}


def _f(v: float, z: int = 2) -> str:
    return "—" if v is None or math.isinf(v) else f"{v:.{z}f}"


class DialogVertical(QDialog):
    cere_reguli = Signal()  # fereastra editează regulile și apelează `ruleaza`

    def __init__(self, proiect: Proiect, g: GrindaProiect, reguli: Reguli, parent=None):
        super().__init__(parent)
        self.proiect, self.g, self.reguli = proiect, g, reguli
        self.analiza: rv.AnalizaVerticala | None = None
        self.actiune: str | None = None  # "aplica" | "anuleaza"
        self.setWindowTitle(f"Redistribuire pe verticală – {g.titlu}" + (f" · {g.etaj}" if g.etaj else ""))
        self.setMinimumSize(1040, 600)

        self.lbl_stare = QLabel()
        self.lbl_stare.setProperty("rol", "titlu")
        self.lbl_info = QLabel()
        self.lbl_info.setProperty("rol", "estompat")
        self.lbl_info.setWordWrap(True)
        self.tabel = QTableWidget(0, len(COLOANE))
        self.tabel.setHorizontalHeaderLabels(COLOANE)
        self.tabel.verticalHeader().setVisible(False)
        self.tabel.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabel.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hh = self.tabel.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setStretchLastSection(True)
        self.detalii = QTextBrowser()
        self.detalii.setOpenLinks(False)

        self.btn_reguli = QPushButton("Reguli…")
        self.btn_reguli.setToolTip("Parametrii redistribuirii: grupul „Redistribuire verticală” din regulile de armare.")
        self.btn_reguli.clicked.connect(self.cere_reguli.emit)
        self.btn_anuleaza = QPushButton("Anulează transferurile")
        self.btn_anuleaza.setToolTip("Șterge redistribuirea aplicată anterior acestei grinzi (și grinzilor vecine).")
        self.btn_anuleaza.clicked.connect(lambda: self._gata("anuleaza"))
        self.btn_aplica = QPushButton("Aplică redistribuirea")
        self.btn_aplica.setProperty("primar", True)
        self.btn_aplica.clicked.connect(lambda: self._gata("aplica"))
        b_inchide = QPushButton("Închide")
        b_inchide.clicked.connect(self.reject)

        imparte = QSplitter(Qt.Orientation.Vertical)
        imparte.addWidget(self.tabel)
        self.taburi = QTabWidget()
        self.taburi.addTab(self.detalii, "Detalii")
        self.elevatie = None  # QSvgWidget, refăcut la fiecare analiză
        imparte.addWidget(self.taburi)
        imparte.setStretchFactor(0, 3)
        imparte.setStretchFactor(1, 2)
        jos = QHBoxLayout()
        jos.addWidget(self.btn_reguli)
        jos.addWidget(self.btn_anuleaza)
        jos.addStretch(1)
        jos.addWidget(self.btn_aplica)
        jos.addWidget(b_inchide)
        l = QVBoxLayout(self)
        l.addWidget(self.lbl_stare)
        l.addWidget(self.lbl_info)
        l.addWidget(imparte, 1)
        l.addLayout(jos)
        self.ruleaza()

    def _gata(self, actiune: str) -> None:
        self.actiune = actiune
        self.accept()

    # ------------------------------------------------------------ analiza

    def ruleaza(self, reguli: Reguli | None = None) -> None:
        if reguli is not None:
            self.reguli = reguli
        c = tema().c
        try:
            an = self.analiza = rv.analizeaza(self.proiect, self.g, self.reguli)
        except Exception as e:  # date incomplete (ex. DC lipsă): construirea modelului de propunere eșuează
            self.analiza = None
            self.lbl_stare.setText("Analiza nu se poate face")
            self.lbl_stare.setStyleSheet(f"color: {c['eroare']}")
            self.lbl_info.setText(str(e))
            self.tabel.setRowCount(0)
            self.detalii.clear()
            self.btn_aplica.setEnabled(False)
            self.btn_anuleaza.setEnabled(rv.are_transferuri(self.proiect, self.g))
            return
        s = an.setari
        if not an.necesar:
            self.lbl_stare.setText("Nu e nevoie de redistribuire: armarea maximă acoperă momentele")
            self.lbl_stare.setStyleSheet(f"color: {c['ok']}")
        elif an.ok:
            self.lbl_stare.setText("✔ Grinzile vecine preiau deficitul")
            self.lbl_stare.setStyleSheet(f"color: {c['ok']}")
        else:
            self.lbl_stare.setText("✘ Redistribuirea nu acoperă deficitul")
            self.lbl_stare.setStyleSheet(f"color: {c['eroare']}")
        self.lbl_info.setText(
            "Grinzi aliniate: " + (", ".join(f"{e} ({dz:+d})" for e, dz in an.fereastra) or "—")
            + f"  ·  ±{s.etaje} etaje" + (f", cascadă până la ±{rv.raza_maxima(s)}" if s.cascada else "")
            + f", limită {s.limita:.0%}"
            + ("" if s.cuplare == rv.CUPLARE[1] else f" (grinzi de cuplare {min(s.limita, s.limita_cuplare):.0%})")
            + ", "
              f"ordine: {s.ordine}, {'întâi armarea pusă' if s.armare_pusa_intai else 'direct re-armare'}"
            + ("" if s.rearmare else ", fără re-armare automată"))
        self.btn_aplica.setEnabled(an.aplicabil)
        self.btn_anuleaza.setEnabled(rv.are_transferuri(self.proiect, self.g))
        self._tabel(an)
        self._detalii(an)
        self._elevatie(an)

    def _elevatie(self, an: rv.AnalizaVerticala) -> None:
        from ..schite_redistribuire import randuri_analiza, svg_elevatie
        from .widgeturi import widget_svg
        if self.elevatie is not None:
            self.taburi.removeTab(self.taburi.indexOf(self.elevatie))
            self.elevatie.deleteLater()
        self.elevatie = widget_svg(svg_elevatie(randuri_analiza(an), f"Elevație – {self.g.titlu}"))
        self.taburi.addTab(self.elevatie, "Elevație")

    def _tabel(self, an: rv.AnalizaVerticala) -> None:
        c = tema()
        randuri = []
        for a in an.sensuri:
            if not a.necesar:
                continue
            nume = f"D{a.deschidere + 1} · M− la {a.sens}"
            for m in a.membri:
                rol = "tinta" if m is a.tinta or m in a.cedeaza else "donator" if m in a.donatori else "fara"
                obs = ("" if rol != "tinta" else ("" if a.ok else a.motiv)) or (
                    "se re-armează" if m.rearmare else "armarea pusă ajunge" if rol == "donator" and m.dk > 1e-6
                    else "")
                randuri.append(((nume, m.etaj, f"{m.dz:+d}", ROL[rol], f"{m.S:.0f}", _f(m.cap_act) if m.calculata else "—", _f(m.cap_max),
                                 f"{m.k0:.3f}", f"{m.k:.3f}", obs), rol, a.ok))
        self.tabel.setRowCount(len(randuri))
        for i, (vals, rol, ok) in enumerate(randuri):
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 8 and rol != "fara":
                    it.setForeground(c.culoare("ok" if ok else "eroare"))
                if rol == "fara":
                    it.setForeground(c.culoare("atentie"))
                self.tabel.setItem(i, j, it)

    def _detalii(self, an: rv.AnalizaVerticala) -> None:
        c = tema().c
        h = ["<p><b>Ce face:</b> grinda care nu se poate arma cedează o parte din momentul din seism (factorul ≤ 1, "
             "până la armarea maximă posibilă), iar aceeași grindă de pe etajele vecine preia diferența (factor > 1). "
             "Suma momentelor de capăt S = |M<sub>I</sub>| + |M<sub>J</sub>| pe fiecare sens rămâne aceeași "
             "(echilibrul; P 100-1/2013, 5.2.3.3.2 (7)).</p><ul>"]
        for a in an.sensuri:
            for t in rv.text_sens(a):
                h.append(f"<li>{html.escape(t.strip())}</li>")
        h.append("</ul>")
        if an.avertizari:
            h.append(f"<p style='color:{c['atentie']}'>" + "<br>".join(html.escape(w) for w in an.avertizari) + "</p>")
        if an.necesar:
            h.append(f"<p><i>{html.escape(rv.NOTA_VERIFICARI)}</i></p>")
        self.detalii.setHtml("".join(h))
