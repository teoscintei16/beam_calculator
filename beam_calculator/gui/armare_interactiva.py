"""Tabul „Armare interactivă”: armarea cu toate rezultatele în timp real, pe o deschidere sau pe toată grinda.

- verificările (MRd / MEd pe reazeme și în câmp, V_Rd,s / V_etr, bare înclinate, ductilitatea) se recalculează la
  ~0.15 s după fiecare modificare din formular, fără F5 și fără să atingă rezultatele salvate;
- etrierii: pasul și aria necesară, „Propune etrierii” (motorul de etrieri) scrie etrierii și barele înclinate;
- reazem → câmp: δ pe fiecare reazem, ales direct (se vede efectul imediat);
- redistribuirea din seism aleasă manual: deschiderea și sensul, apoi grinzile care preiau (aceeași grindă pe
  etajele vecine – verticală; grinzile paralele de pe etaj – în plan), cu reducerea dorită;
- elevația: aceeași grindă pe etajele vecine, cu factorii aplicați (dacă există grinzi aliniate în proiect).

Schițele armării rămân în tabul lor; aici sunt doar cifre, bare de utilizare și controale."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import redistribuire_camp as rc
from .. import redistribuire_manuala as rm
from .. import redistribuire_verticala as rv
from ..calcul import calculeaza
from ..date_intrare import DateInvalide
from ..formatare import raport as fmt_raport
from ..proiect import date_deschidere
from .tema import tema

NUME_SECTIUNI = {"st": "reazem stânga (sus)", "jos": "armătura de jos (M+)", "dr": "reazem dreapta (sus)"}


def _bara(raport: float | None) -> QProgressBar:
    """Bara de utilizare: Ed / Rd în %, verde ≤ 100 %, galben ≤ 111 % (Rd/Ed ≥ 0.9), roșu peste."""
    b = QProgressBar()
    b.setRange(0, 150)
    b.setTextVisible(True)
    b.setMaximumHeight(16)
    if raport is None or raport <= 0 or math.isinf(raport):
        b.setValue(0)
        b.setFormat("—")
        return b
    u = 1 / raport
    b.setValue(int(min(u, 1.5) * 100))
    b.setFormat(f"{u:.0%}")
    c = tema().c
    culoare = c["ok"] if u <= 1 + 1e-9 else (c["atentie"] if u <= 1 / 0.9 else c["eroare"])
    b.setStyleSheet(f"QProgressBar::chunk {{ background: {culoare}; }}")
    return b


class PanouInteractiv(QWidget):
    """`tab`: TabGrinda; `indici`: deschiderile (None = toate)."""

    def __init__(self, tab, indici: list[int] | None = None, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.indici = indici
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self.actualizeaza)
        self._invechit = True
        self._tinta = None
        self._candidati: list[rm.Candidat] = []

        # verificări
        self.tabel = QTableWidget(0, 7)
        self.tabel.setHorizontalHeaderLabels(["Deschiderea", "Verificarea", "Armare / etrieri", "Ed", "Rd",
                                              "Rd / Ed", "Utilizare"])
        self.tabel.verticalHeader().setVisible(False)
        self.tabel.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabel.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabel.horizontalHeader().setStretchLastSection(True)
        self.lbl_stare = QLabel()
        self.lbl_stare.setWordWrap(True)
        g_ver = QGroupBox("Verificări în timp real")
        lv = QVBoxLayout(g_ver)
        lv.addWidget(self.lbl_stare)
        lv.addWidget(self.tabel)

        # etrieri
        self.lbl_etrieri = QLabel()
        self.lbl_etrieri.setWordWrap(True)
        self.btn_etrieri = QPushButton("Propune etrierii")
        self.btn_etrieri.setToolTip("Motorul de etrieri (regulile proiectului): diametrul, pasul, ramurile și barele "
                                    "înclinate unde ζ < −0.5 și V_max > (2 + ζ)·b·d·fctd (P 100-1/2013, 5.3.4.1.1).")
        self.btn_etrieri.clicked.connect(self.propune_etrierii)
        g_etr = QGroupBox("Etrieri și bare înclinate")
        le = QHBoxLayout(g_etr)
        le.addWidget(self.lbl_etrieri, 1)
        le.addWidget(self.btn_etrieri)

        # reazem → câmp
        self.g_camp = QGroupBox("Redistribuire reazem → câmp (δ pe reazem, aplicat imediat)")
        self.grila_camp = QGridLayout(self.g_camp)
        self.delte: list[tuple[QDoubleSpinBox, QDoubleSpinBox]] = []

        # din seism, manual
        self.cb_deschidere = QComboBox()
        self.cb_sens = QComboBox()
        self.cb_sens.addItem("sensul „J” (moment negativ la J)", "J")
        self.cb_sens.addItem("sensul „I” (moment negativ la I)", "I")
        self.sb_reducere = QDoubleSpinBox()
        self.sb_reducere.setRange(0.0, 30.0)
        self.sb_reducere.setSuffix(" %")
        self.sb_reducere.setDecimals(1)
        self.sb_reducere.setValue(5.0)
        self.btn_cauta = QPushButton("Găsește grinzile")
        self.btn_cauta.setToolTip("Aceeași grindă pe etajele vecine (aliniată) și grinzile paralele de pe etaj.")
        self.btn_aplica = QPushButton("Aplică transferul")
        self.btn_aplica.setProperty("primar", True)
        self.btn_anuleaza = QPushButton("Anulează transferurile manuale")
        self.lbl_transfer = QLabel("Alege deschiderea și sensul, apoi „Găsește grinzile” și bifează de unde se preia.")
        self.lbl_transfer.setWordWrap(True)
        self.tabel_cand = QTableWidget(0, 6)
        self.tabel_cand.setHorizontalHeaderLabels(["Preia", "Grinda", "Tip", "S [kNm]", "Rezervă [kNm]",
                                                   "Factor → nou"])
        self.tabel_cand.verticalHeader().setVisible(False)
        self.tabel_cand.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabel_cand.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabel_cand.horizontalHeader().setStretchLastSection(True)
        self.g_seism = QGroupBox("Redistribuire din seism, aleasă manual (de unde → unde)")
        ls = QVBoxLayout(self.g_seism)
        rand = QHBoxLayout()
        for w_ in (QLabel("Ținta:"), self.cb_deschidere, self.cb_sens, QLabel("reducere"), self.sb_reducere,
                   self.btn_cauta):
            rand.addWidget(w_)
        rand.addStretch(1)
        ls.addLayout(rand)
        ls.addWidget(self.tabel_cand)
        ls.addWidget(self.lbl_transfer)
        rand2 = QHBoxLayout()
        rand2.addStretch(1)
        rand2.addWidget(self.btn_anuleaza)
        rand2.addWidget(self.btn_aplica)
        ls.addLayout(rand2)
        self.btn_cauta.clicked.connect(self.cauta_candidati)
        self.sb_reducere.valueChanged.connect(lambda _: self._redistribuie())
        self.btn_aplica.clicked.connect(self.aplica_transferul)
        self.btn_anuleaza.clicked.connect(self.anuleaza_transferurile)

        # elevație
        self.g_elev = QGroupBox("Elevație – aceeași grindă pe etajele vecine")
        self.l_elev = QVBoxLayout(self.g_elev)

        corp = QWidget()
        lc = QVBoxLayout(corp)
        for g_ in (g_ver, g_etr, self.g_camp, self.g_seism, self.g_elev):
            lc.addWidget(g_)
        lc.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(corp)
        scroll.setWidgetResizable(True)
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        l.addWidget(scroll)
        self._construieste_camp()

    # ------------------------------------------------------------ date

    @property
    def deschideri(self) -> list[int]:
        return list(range(len(self.tab.g.deschideri))) if self.indici is None else list(self.indici)

    def proiect(self):
        f = getattr(self.tab, "proiect", None)
        return f() if callable(f) else None

    def programeaza(self) -> None:
        """O modificare în formular: recalculul la ~0.15 s (doar dacă tabul e vizibil; altfel la afișare)."""
        self._invechit = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        if self._invechit:
            self.actualizeaza()

    # ------------------------------------------------------------ verificări

    def actualizeaza(self) -> None:
        self._invechit = False
        g = self.tab.sincronizeaza()
        self.tabel.setRowCount(0)
        toate_ok, erori = True, []
        for i in self.deschideri:
            d = g.deschideri[i]
            try:
                r = calculeaza(date_deschidere(d, g.materiale, f"D{d.index}"))
            except DateInvalide as e:
                erori.append(f"D{d.index}: " + "; ".join(e.erori))
                toate_ok = False
                continue
            toate_ok = toate_ok and r.ok
            for k in ("st", "jos", "dr"):
                s = r.sectiuni[k]
                self._rand(f"D{d.index}", f"M – {NUME_SECTIUNI[k]}", _text_armare(r, k), s.M_Ed, s.M_Rd, s.raport_M)
            f = r.forte_taietoare
            etr = " + ".join(f"Φ{e[0]:g}/{e[1]:g}×{e[2]}" for e in d.intrari.get("etrieri") or [])
            self._rand(f"D{d.index}", "V – etrieri", etr, f.V_etr, f.V_Rd_s,
                       f.V_Rd_s / f.V_etr if f.V_etr > 0 else math.inf)
            if f.inclinate_necesare:
                self._rand(f"D{d.index}", f"bare înclinate (ζ = {min(f.zeta_A, f.zeta_B):.2f})",
                           (f"{f.inclinate[0]}Φ{f.inclinate[1]:g} / direcție" if f.inclinate else "lipsesc"),
                           f.Asi_nec, f.Asi_eff, f.Asi_eff / f.Asi_nec if f.Asi_nec else math.inf, unitate="mm²")
            for v in r.ductilitate:
                self._rand(f"D{d.index}", f"ductilitate δ = {v['delta']:.0%} ({NUME_SECTIUNI[v['sectiune']]})",
                           f"1 − δ ≥ {v['prag']:.2f}", v["prag"], 1 - v["delta"], None, text_ok=v["ok"])
        c = tema().c
        if erori:
            self.lbl_stare.setText(f"<span style='color:{c['eroare']}'>" + "<br>".join(erori) + "</span>")
        else:
            self.lbl_stare.setText(f"<b style='color:{c['ok'] if toate_ok else c['eroare']}'>"
                                   f"{'✔ toate verificările trec' if toate_ok else '✘ există verificări neîndeplinite'}"
                                   "</b> (calcul instantaneu, rezultatele salvate se actualizează la calcul)")
        self._etrieri_text()
        self._citeste_camp()
        self._elevatie()

    def _rand(self, desch: str, ce: str, armare: str, Ed, Rd, raport, unitate: str = "", text_ok=None) -> None:
        r = self.tabel.rowCount()
        self.tabel.insertRow(r)
        fmt = (lambda v: "—" if v is None else f"{v:.0f}" if unitate else f"{v:.1f}") if text_ok is None else \
            (lambda v: f"{v:.2f}")
        valori = [desch, ce, armare, fmt(Ed), fmt(Rd),
                  ("✔" if text_ok else "✘") if text_ok is not None else ("∞" if raport is None or math.isinf(raport)
                                                                       else fmt_raport(raport))]
        for k, v in enumerate(valori):
            it = QTableWidgetItem(v)
            if k >= 3:
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabel.setItem(r, k, it)
        if text_ok is None:
            self.tabel.setCellWidget(r, 6, _bara(raport))

    # ------------------------------------------------------------ etrieri

    def _etrieri_text(self) -> None:
        from ..propunere import Reguli
        from ..propunere.etrieri import pas_maxim
        g = self.tab.g
        reguli = self._reguli() or Reguli()
        L = []
        for i in self.deschideri:
            d = g.deschideri[i]
            try:
                s_max, expl = pas_maxim(d.intrari, reguli)
                L.append(f"D{d.index}: pas maxim {s_max:.0f} mm ({expl})")
            except Exception:  # noqa: BLE001 – date incomplete
                continue
        self.lbl_etrieri.setText("<br>".join(L) or "—")

    def _reguli(self):
        from ..propunere import Reguli
        pr = self.proiect()
        try:
            return Reguli.din_dict(pr.reguli_armare) if pr is not None and pr.reguli_armare else Reguli()
        except (ValueError, TypeError, KeyError):
            return Reguli()

    def propune_etrierii(self) -> None:
        from ..propunere.etrieri import aplica_etrieri, propune_deschidere
        g = self.tab.sincronizeaza()
        reguli = self._reguli()
        rezultate = []
        for i in self.deschideri:
            d = g.deschideri[i]
            e = propune_deschidere(d.intrari, g.materiale, d.eticheta or f"D{d.index}", reguli, i, L0=d.lumina())
            rezultate.append(e)
        aplica_etrieri(g, rezultate)
        for i in self.deschideri:
            self.tab.reincarca_deschiderea(i)
        self.lbl_etrieri.setText("<br>".join(f"D{e.deschidere + 1}: {e.text}"
                                             + (f", {e.text_inclinate}" if e.text_inclinate else "")
                                             + ("" if e.ok else f" – ✘ {e.motiv}") for e in rezultate))

    # ------------------------------------------------------------ reazem → câmp

    def _construieste_camp(self) -> None:
        for k, t in enumerate(("Deschiderea", "δ reazem stânga", "δ reazem dreapta")):
            self.grila_camp.addWidget(QLabel(f"<b>{t}</b>"), 0, k)
        for r, i in enumerate(self.deschideri, start=1):
            d = self.tab.g.deschideri[i]
            perechi = []
            for k in range(2):
                sb = QDoubleSpinBox()
                sb.setRange(0.0, rc.DELTA_MAXIM * 100)
                sb.setSingleStep(1.0)
                sb.setDecimals(1)
                sb.setSuffix(" %")
                sb.valueChanged.connect(lambda _v, i=i: self._scrie_camp(i))
                self.grila_camp.addWidget(sb, r, k + 1)
                perechi.append(sb)
            self.grila_camp.addWidget(QLabel(f"D{d.index} · {d.eticheta}"), r, 0)
            self.delte.append((perechi[0], perechi[1]))
        nota = QLabel("Momentul negativ de pe reazem scade cu δ, câmpul preia (≥ 1.10 × M câmp); pe un reazem interior "
                      "ambele fețe primesc același δ. Ductilitatea (SR EN 1992-1-1, 5.5) apare în verificări.")
        nota.setWordWrap(True)
        nota.setProperty("rol", "estompat")
        self.grila_camp.addWidget(nota, len(self.deschideri) + 1, 0, 1, 3)

    def _citeste_camp(self) -> None:
        for (sI, sJ), i in zip(self.delte, self.deschideri):
            dI, dJ = rc.factori(self.tab.g.deschideri[i].intrari)
            for sb, v in ((sI, dI), (sJ, dJ)):
                if abs(sb.value() - v * 100) > 1e-6:
                    sb.blockSignals(True)
                    sb.setValue(v * 100)
                    sb.blockSignals(False)

    def _scrie_camp(self, i: int) -> None:
        g = self.tab.g
        k = self.deschideri.index(i)
        sI, sJ = self.delte[k]
        dI, dJ = sI.value() / 100, sJ.value() / 100
        x = g.deschideri[i].intrari
        s = rc.Setari.din_reguli(self._reguli())
        vechi = rc.citeste(x)
        supra = vechi["suprarezistenta"] if vechi else s.suprarezistenta
        x["redistribuire_camp"] = ({"I": round(dI, 4), "J": round(dJ, 4), "suprarezistenta": supra,
                                    "sursa": "manual"} if dI > 0 or dJ > 0 else None)
        # reazemul interior comun: aceeași valoare pe fața vecină
        vecine = []
        if g.armare_continua and i + 1 < len(g.deschideri):
            vecine.append((i + 1, "I", dJ))
        if g.armare_continua and i > 0:
            vecine.append((i - 1, "J", dI))
        for j, cap, v in vecine:
            y = g.deschideri[j].intrari
            w_ = dict(rc.citeste(y) or {"I": 0.0, "J": 0.0, "suprarezistenta": supra, "sursa": "manual"})
            if abs(w_[cap] - v) > 1e-9:
                w_[cap] = round(v, 4)
                y["redistribuire_camp"] = w_ if (w_["I"] > 0 or w_["J"] > 0) else None
                self.tab.deschidere_modificata(j)
        self.tab.deschidere_modificata(i)

    # ------------------------------------------------------------ din seism, manual

    def _completeaza_deschideri(self) -> None:
        if self.cb_deschidere.count() == len(self.deschideri):
            return
        self.cb_deschidere.clear()
        for i in self.deschideri:
            d = self.tab.g.deschideri[i]
            self.cb_deschidere.addItem(f"D{d.index} · {d.eticheta}", i)

    def cauta_candidati(self) -> None:
        pr = self.proiect()
        self._completeaza_deschideri()
        if pr is None:
            self.lbl_transfer.setText("Grinda nu face parte dintr-un proiect.")
            return
        g = self.tab.sincronizeaza()
        j = self.cb_deschidere.currentData()
        j = self.deschideri[0] if j is None else j
        sens = self.cb_sens.currentData()
        self._tinta, self._candidati = rm.candidati(pr, g, j, sens, self._reguli())
        for c in self._candidati:  # implicit: bifate cele cu rezervă
            c.ales = c.rezerva > 1e-6
        self._redistribuie()

    def _redistribuie(self) -> None:
        if self._tinta is None:
            return
        ok, mesaj = rm.distribuie(self._tinta, self._candidati, self.sb_reducere.value() / 100)
        t = self._tinta
        self.tabel_cand.blockSignals(True)
        self.tabel_cand.setRowCount(0)
        for r, c in enumerate(self._candidati):
            self.tabel_cand.insertRow(r)
            cb = QCheckBox()
            cb.setChecked(c.ales)
            cb.setEnabled(c.rezerva > 1e-6)
            cb.toggled.connect(lambda v, c=c: self._bifa(c, v))
            self.tabel_cand.setCellWidget(r, 0, cb)
            m = c.membru
            for k, v in enumerate((c.eticheta, "verticală" if c.tip == "verticala" else "în plan", f"{m.S:.0f}",
                                   f"{c.rezerva:.0f}", f"{m.k0:.3f} → {m.k:.3f}"), start=1):
                it = QTableWidgetItem(v)
                if k >= 3:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabel_cand.setItem(r, k, it)
        self.tabel_cand.blockSignals(False)
        cul = tema().c["ok" if ok else "atentie"]
        self.lbl_transfer.setText(
            f"Ținta {t.etaj}, S = {t.S:.0f} kNm, MRd,max / MEd = {t.cap_max:.2f}: factor {t.k0:.3f} → {t.k:.3f} "
            f"(minim admis {t.k_jos:.3f}). <span style='color:{cul}'>{mesaj}</span>"
            + ("" if self._candidati else " – nicio grindă aliniată sau paralelă în proiect "
                                          "(creează pachetele de calcul pentru etaj / etajele vecine)."))
        self.btn_aplica.setEnabled(abs(t.dk) > 1e-9)

    def _bifa(self, c: rm.Candidat, v: bool) -> None:
        c.ales = v
        self._redistribuie()

    def aplica_transferul(self) -> None:
        pr = self.proiect()
        if pr is None or self._tinta is None:
            return
        j = self._tinta.j
        atinse = rm.aplica(pr, self.tab.g, j, self._tinta.sens, self._tinta, self._candidati)
        self.tab.dupa_redistribuire(atinse)
        self.lbl_transfer.setText(f"Transfer aplicat: {len(atinse)} grinzi modificate și recalculate.")
        self._tinta = None
        self.btn_aplica.setEnabled(False)

    def anuleaza_transferurile(self) -> None:
        pr = self.proiect()
        if pr is None:
            return
        atinse = rm.anuleaza(pr, self.tab.g)
        self.tab.dupa_redistribuire(atinse)
        self.lbl_transfer.setText(f"Transferurile manuale anulate ({len(atinse)} grinzi recalculate).")

    # ------------------------------------------------------------ elevație

    def _elevatie(self) -> None:
        while self.l_elev.count():
            it = self.l_elev.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        pr = self.proiect()
        g = self.tab.g
        stiva = rv.stiva(pr, g, rv.Setari.din_reguli(self._reguli())) if pr is not None else []
        self._completeaza_deschideri()
        if len(stiva) <= 1:
            self.g_elev.setVisible(False)
            return
        self.g_elev.setVisible(True)
        from ..schite_redistribuire import randuri_proiect, svg_elevatie
        from .widgeturi import widget_svg
        try:
            self.l_elev.addWidget(widget_svg(svg_elevatie(randuri_proiect(pr, g),
                                                          f"{g.titlu} – etajele {', '.join(x.etaj for x, _ in stiva)}")))
        except Exception as e:  # noqa: BLE001 – schița e informativă
            self.l_elev.addWidget(QLabel(f"Elevația nu s-a putut desena: {e}"))


def _text_armare(r, k: str) -> str:
    from .. import armare as arm
    try:
        return arm.text(r.date.armare(k).configuratie())
    except Exception:  # noqa: BLE001
        return ""
