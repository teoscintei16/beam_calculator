"""Dialogul propunerii de armare: rulează motorul pe o grindă, arată soluția (și alternativele) pe zone,
diagnosticul profilelor încercate și verificarea fiecărei deschideri; „Aplică” scrie armarea aleasă."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..proiect import GrindaProiect
from ..propunere import Propunere, Reguli, propune, verifica
from .tema import tema

COLOANE = ("Zona", "MEd [kNm]", "Armare propusă", "As [mm²]", "MRd [kNm]", "MRd/MEd", "Actual")


class DialogPropunere(QDialog):
    cere_reguli = Signal()  # utilizatorul vrea să editeze regulile (fereastra le schimbă și apelează `ruleaza`)

    def __init__(self, g: GrindaProiect, reguli: Reguli, parent=None):
        super().__init__(parent)
        self.g, self.reguli = g, reguli
        self.p: Propunere | None = None
        self.vrea_verticala = False  # utilizatorul a ales redistribuirea pe verticală (secțiune insuficientă)
        self.vrea_automat = False  # utilizatorul a ales toate redistribuirile, în ordine
        self.setWindowTitle(f"Propunere de armare – {g.titlu}" + (f" · {g.etaj}" if g.etaj else ""))
        self.setMinimumSize(980, 620)

        self.lbl_stare = QLabel()
        self.lbl_stare.setProperty("rol", "titlu")
        self.lbl_info = QLabel()
        self.lbl_info.setProperty("rol", "estompat")
        self.lbl_info.setWordWrap(True)
        self.cb_solutie = QComboBox()
        self.cb_solutie.currentIndexChanged.connect(self._arata_solutia)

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
        self.btn_reguli.clicked.connect(self.cere_reguli.emit)
        self.btn_aplica = QPushButton("Aplică armarea")
        self.btn_aplica.setProperty("primar", True)
        self.btn_aplica.clicked.connect(self.accept)
        self.btn_verticala = QPushButton("Redistribuire verticală…")
        self.btn_verticala.setToolTip("Mută o parte din momentul din seism pe aceeași grindă de pe etajele vecine.")
        self.btn_verticala.clicked.connect(self._verticala)
        self.btn_camp = QPushButton("Redistribuire în câmp")
        self.btn_camp.setToolTip("Reduce momentele negative de pe reazeme (cel mult limita din reguli) și le trece în "
                                 "câmp; activează opțiunea „Redistribuire în câmp” pentru proiect la aplicare.")
        self.btn_camp.clicked.connect(self._camp)
        self.btn_automat = QPushButton("Redistribuiri automate…")
        self.btn_automat.setToolTip("Încearcă, în ordine: reazem → câmp (≤ 10 %), în plan (≤ 5 %), pe verticală "
                                    "(≤ 5 %, ±2 etaje), combinate; se aplică doar dacă se găsește o armare.")
        self.btn_automat.clicked.connect(self._automat)
        b_inchide = QPushButton("Închide")
        b_inchide.clicked.connect(self.reject)

        sus = QHBoxLayout()
        texte = QVBoxLayout()
        texte.addWidget(self.lbl_stare)
        texte.addWidget(self.lbl_info)
        sus.addLayout(texte, 1)
        sus.addWidget(QLabel("Soluția:"))
        sus.addWidget(self.cb_solutie)
        imparte = QSplitter(Qt.Orientation.Vertical)
        imparte.addWidget(self.tabel)
        self.taburi = QTabWidget()  # „Detalii” + câte o diagramă pe deschiderile cu redistribuire în câmp
        self.taburi.addTab(self.detalii, "Detalii")
        imparte.addWidget(self.taburi)
        imparte.setStretchFactor(0, 3)
        imparte.setStretchFactor(1, 2)
        jos = QHBoxLayout()
        jos.addWidget(self.btn_reguli)
        jos.addStretch(1)
        jos.addWidget(self.btn_camp)
        jos.addWidget(self.btn_verticala)
        jos.addWidget(self.btn_automat)
        jos.addWidget(self.btn_aplica)
        jos.addWidget(b_inchide)
        l = QVBoxLayout(self)
        l.addLayout(sus)
        l.addWidget(imparte, 1)
        l.addLayout(jos)
        self.ruleaza()

    # ------------------------------------------------------------ motor

    def ruleaza(self, reguli: Reguli | None = None) -> None:
        if reguli is not None:
            self.reguli = reguli
        self.p = propune(self.g, self.reguli)
        p = self.p
        c = tema().c
        self.cb_solutie.blockSignals(True)
        self.cb_solutie.clear()
        if p.ok:
            for k, s in enumerate([p.solutie] + p.alternative):
                m = s.metrici
                eticheta = "Cea mai bună" if k == 0 else f"Alternativa {k}"
                et = ("" if not s.etrieri else
                      ", etrieri " + ("✔" if s.ok_etrieri else "✘") + " " +
                      " / ".join(dict.fromkeys(e.text for e in s.etrieri if e.ok)))
                self.cb_solutie.addItem(f"{eticheta}: {m['bare']} bare, Φmax {m['dmax']:g}, "
                                        f"{m['familii']} familii, As {m['arie']:.0f} mm²{et}", k)
        self.cb_solutie.blockSignals(False)
        self.cb_solutie.setEnabled(p.ok)
        self.btn_verticala.setVisible(p.status == "insuficient" and bool(self.reguli.redistribuire_verticala))
        self.btn_camp.setVisible(p.status == "insuficient" and not self.reguli.redistribuire_camp)
        self.btn_automat.setVisible(p.status == "insuficient")

        if p.status == "date":
            self.lbl_stare.setText("Datele grinzii nu sunt complete")
            self.lbl_stare.setStyleSheet(f"color: {c['eroare']}")
            self.lbl_info.setText("Completează datele de mai jos, apoi rulează din nou.")
        elif p.status == "insuficient":
            self.lbl_stare.setText("✘ Secțiune insuficientă")
            self.lbl_stare.setStyleSheet(f"color: {c['eroare']}")
            self.lbl_info.setText("Nicio soluție în profilele definite. Schimbă secțiunea, betonul, oțelul sau regulile "
                                  "(de exemplu redistribuirea sau un profil suplimentar).")
        else:
            n = p.model.n
            reazem = ("rândul 1 comun, călăreți locali" if p.model.reazeme_rand1 else
                      "comun" if any(z.interior and len(z.parti) == 2 for z in p.model.zone) else "separat")
            self.lbl_info.setText(
                f"{n} {'deschidere' if n == 1 else 'deschideri'}, {len(p.model.zone)} zone · "
                f"reazem interior {reazem}"
                f" · MRd: {self.reguli.metoda_Mrd} · {p.timp * 1000:.0f} ms"
                + (" · simetrie forțată" if self.reguli.simetrie_fortata else "")
                + (" · redistribuire permisă" if self.reguli.permite_redistribuire else ""))
        self._arata_solutia()

    def _camp(self) -> None:
        """Rulează din nou cu redistribuirea reazem → câmp activă (regula se salvează în proiect la aplicare)."""
        from copy import deepcopy
        r = deepcopy(self.reguli)
        r.redistribuire_camp = True
        self.ruleaza(r)

    def _verticala(self) -> None:
        self.vrea_verticala = True
        self.reject()

    def _automat(self) -> None:
        self.vrea_automat = True
        self.reject()

    def solutie(self):
        if not (self.p and self.p.ok):
            return None
        k = max(0, self.cb_solutie.currentIndex())
        return ([self.p.solutie] + self.p.alternative)[k]

    # ------------------------------------------------------------ afișare

    def _arata_solutia(self) -> None:
        p, s = self.p, self.solutie()
        c = tema().c
        self.tabel.setRowCount(0)
        verificari = []
        ok = False
        if s is not None:
            verificari = p.verificare if s is p.solutie else verifica(self.g, s, self.reguli)
            ok = s.ok_etrieri and bool(verificari) and all(v["ok"] for v in verificari)
            profil = p.reguli.profile[s.profil].nume
            self.lbl_stare.setText(("✔ " if ok else "⚠ ") + f"Profil {profil}")
            self.lbl_stare.setStyleSheet(f"color: {c['ok'] if ok else c['atentie']}")
            actual = self._armare_actuala()
            for z in p.model.zone:
                v = s.variante[z.id]
                r = v.raport
                act = {actual.get((x.deschidere, x.fata)) for x in z.parti}
                valori = (z.eticheta, f"{v.M_Ed:.1f}", v.text, f"{v.As:.0f}", f"{v.M_Rd:.1f}",
                          "∞" if not math.isfinite(r) else f"{r:.2f}", " | ".join(sorted(a for a in act if a)))
                i = self.tabel.rowCount()
                self.tabel.insertRow(i)
                for j, t in enumerate(valori):
                    it = QTableWidgetItem(t)
                    if j in (1, 3, 4, 5):
                        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    if j == 2:
                        f = it.font()
                        f.setBold(True)
                        it.setFont(f)
                    if j == 5:
                        if r < 1:
                            it.setForeground(tema().culoare("atentie"))
                        elif math.isfinite(r) and r > self.reguli.raport_maxim > 0:
                            it.setToolTip("Zonă guvernată de armarea minimă sau de regula de 50 % "
                                          "(toleranța constructivă).")
                            it.setForeground(tema().culoare("estompat"))
                    self.tabel.setItem(i, j, it)
        self.btn_aplica.setEnabled(ok)
        self.detalii.setHtml(self._html(c, verificari))
        self._diagrame(s)

    def _diagrame(self, s) -> None:
        """Diagrama reazem → câmp pe fiecare deschidere cu redistribuire (soluția curentă)."""
        from copy import deepcopy

        from ..redistribuire_camp import citeste
        from ..schite_redistribuire import svg_camp
        from .widgeturi import widget_svg
        while self.taburi.count() > 1:
            w = self.taburi.widget(1)
            self.taburi.removeTab(1)
            w.deleteLater()
        if s is None or not s.redistribuire_camp:
            return
        for d, v in zip(self.g.deschideri, s.redistribuire_camp):
            x = deepcopy(d.intrari)
            x["redistribuire_camp"] = v
            if citeste(x):
                self.taburi.addTab(widget_svg(svg_camp(x, f"Redistribuire reazem → câmp – D{d.index} · {d.eticheta}")),
                                   f"Diagrama D{d.index}")

    def _armare_actuala(self) -> dict:
        from .. import armare as arm
        from ..proiect import configuratie
        out = {}
        for i, d in enumerate(self.g.deschideri):
            for k in ("jos", "st", "dr"):
                out[(i, k)] = arm.text(configuratie(d.intrari, k))
        return out

    def _html(self, c: dict, verificari: list) -> str:
        p = self.p
        h = []
        if p.mesaje:
            h.append("<p>" + "<br>".join(f"<span style='color:{c['atentie']}'>⚠ {m}</span>" for m in p.mesaje) + "</p>")
        if verificari:
            h.append("<b>Verificarea deschiderilor cu armarea propusă</b><ul>")
            for v in verificari:
                culoare = c["ok"] if v["ok"] else c["eroare"]
                txt = "toate verificările OK" if v["ok"] else "; ".join(v["probleme"])
                av = ("; " + "; ".join(v["avertizari"])) if v["avertizari"] else ""
                h.append(f"<li><span style='color:{culoare}'>{'✔' if v['ok'] else '✘'} {v['eticheta']}</span>: {txt}{av}</li>")
            h.append("</ul>")
        if p.diagnostic:
            h.append("<b>Profile încercate fără soluție</b><ul>" + "".join(f"<li>{d}</li>" for d in p.diagnostic) + "</ul>")
        s = self.solutie()
        if s is not None:
            m = s.metrici
            h.append("<b>Metricile soluției</b> (comparate în ordinea criteriilor din reguli): "
                     f"{m['familii']} familii, {m['tranzitii']} schimbări, {m['randuri']} rânduri, {m['bare']} bare, "
                     f"Φmax {m['dmax']:g}, {m['randuri_mixte']} rânduri mixte, {m['diametre_distincte']} diametre, "
                     f"asimetrii {m['simetrie']}, Σ|MRd/MEd − 1| = {m['raport']:.2f}, As = {m['arie']:.0f} mm²")
        if s is not None and s.etrieri:
            h.append("<b>Etrieri propuși</b> (se aplică odată cu armarea)<ul>")
            for e in s.etrieri:
                culoare = c["ok"] if e.ok else c["eroare"]
                h.append(f"<li><span style='color:{culoare}'>{'✔' if e.ok else '✘'} {e.eticheta}: {e.text}"
                         f"{'; ' + e.text_inclinate if e.text_inclinate else ''}</span>"
                         f" – {e.motiv}</li>")
            h.append("</ul>")
        elif s is not None:
            h.append(f"<p style='color:{c['estompat']}'>Etrierii nu se propun (Reguli → Etrieri): verifică forța "
                     "tăietoare după aplicare (MRd mai mare înseamnă forță tăietoare de calcul mai mare).</p>")
        return "".join(h)
