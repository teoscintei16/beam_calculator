"""Formularele unei grinzi: materialele comune (`PanouMateriale`) și datele unei deschideri
(`PanouDeschidere`: geometrie, eforturi, armare longitudinală, etrieri).

Datele circulă ca în `beam_calculator.proiect`: `seteaza(deschidere)` pune în formular, `scrie_in(deschidere)`
scrie înapoi. Valorile citite din ETABS au fundal albastru și sursa în tooltip; o modificare manuală
șterge marcajul.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import armare as arm
from ..date_intrare import C_MIN, E_IMPLICIT, FORTA_TAIETOARE, ClasaDuctilitate, SetEtrieri, etrieri_din_liste
from ..materiale import CLASE_BETON
from ..proiect import CAPETE, EFORTURI, DeschidereProiect, configuratie, seteaza_configuratie
from . import widgeturi as w
from .tema import tema

NUME_CAPETE = {"I": "I (stânga)", "camp": "câmp", "J": "J (dreapta)"}
NUME_EFORTURI = {"M_max": "M max [kNm]", "M_min": "M min [kNm]", "V_G": "V_G [kN]"}
SECTIUNI = (("jos", "jos (inferior, câmp)"), ("st", "st (reazem stânga, sus)"), ("dr", "dr (reazem dreapta, sus)"))


def _antet(text: str) -> QLabel:
    e = QLabel(f"<b>{text}</b>")
    e.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return e


def _estompat(text: str) -> QLabel:
    e = QLabel(text)
    e.setProperty("rol", "estompat")
    e.setWordWrap(True)
    return e


def _semnal(camp):
    if isinstance(camp, QComboBox):
        return camp.currentIndexChanged
    if isinstance(camp, QCheckBox):
        return camp.toggled
    return camp.valueChanged


# ---------------------------------------------------------------- materiale


class PanouMateriale(QGroupBox):
    """Materialele și parametrii comuni tuturor deschiderilor grinzii (introduse manual, D6)."""

    modificat = Signal()

    def __init__(self, parent=None):
        super().__init__("Materiale și parametri (comuni deschiderilor)", parent)
        self.cb_beton = QComboBox()
        self.cb_beton.addItems(list(CLASE_BETON))
        self.fyk = w.numar(1, 2000, 1, "N/mm²", 500)
        self.fyd = w.numar(1, 2000, 2, "N/mm²", 435)
        self.gamma_Rd = w.numar(0.5, 3, 2, "", 1.2)
        self.c_inf = w.numar(0, 200, 0, "mm", 25)
        self.c_sup = w.numar(0, 200, 0, "mm", 25)
        self.e = w.numar(0, 200, 0, "mm", E_IMPLICIT)
        self.chk_e = QCheckBox(f"e implicit ({E_IMPLICIT:g} mm)")
        self.chk_e.setChecked(True)
        self.e.setEnabled(False)
        self.chk_e.toggled.connect(lambda bifat: self.e.setEnabled(not bifat))
        self.chk_continua = QCheckBox("Armătura de pe reazemele interioare e comună deschiderilor vecine")
        self.chk_continua.setToolTip("Modificarea armăturii „dr” a unei deschideri se copiază la „st” a celei următoare "
                                     "și invers; în ansamblu barele trec peste reazem (și prin pereții traversați).")
        self.chk_continua.setChecked(True)
        self.cb_forta = QComboBox()
        for cheie, text in FORTA_TAIETOARE.items():
            self.cb_forta.addItem(text, cheie)
        self.cb_forta.setToolTip("Forța tăietoare din capacitate (pasul 9): „pe capete” – fiecare capăt cu forța lui, "
                                 "din statică; „maximă” – forța și barele înclinate ale capătului celui mai solicitat, "
                                 "la ambele capete (aceeași armare transversală).")

        l = QGridLayout(self)
        campuri = (("Beton", self.cb_beton), ("f_yk", self.fyk), ("f_yd", self.fyd), ("γ_Rd", self.gamma_Rd),
                   ("c_inf", self.c_inf), ("c_sup", self.c_sup), ("e (rânduri)", self.e))
        for i, (text, camp) in enumerate(campuri):
            l.addWidget(QLabel(text), i // 4, 2 * (i % 4))
            l.addWidget(camp, i // 4, 2 * (i % 4) + 1)
        l.addWidget(self.chk_e, 1, 6, 1, 2)
        l.addWidget(self.chk_continua, 2, 0, 1, 6)
        l.addWidget(QLabel("Forța tăietoare"), 3, 0)
        l.addWidget(self.cb_forta, 3, 1, 1, 3)
        l.addWidget(_estompat(f"Acoperirile sunt până la etrier; minimul folosit este {C_MIN:g} mm."), 2, 6, 1, 2)
        for camp in (self.cb_beton, self.fyk, self.fyd, self.gamma_Rd, self.c_inf, self.c_sup, self.e, self.chk_e,
                     self.chk_continua, self.cb_forta):
            _semnal(camp).connect(lambda *_: self.modificat.emit())

    def seteaza(self, m: dict, armare_continua: bool = True) -> None:
        campuri = (self.cb_beton, self.fyk, self.fyd, self.gamma_Rd, self.c_inf, self.c_sup, self.e, self.chk_e,
                   self.chk_continua, self.cb_forta)
        for c in campuri:
            c.blockSignals(True)
        w.seteaza_combo(self.cb_beton, m.get("beton", "C30/37"))
        for nume in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup"):
            getattr(self, nume).setValue(float(m.get(nume, getattr(self, nume).value())))
        self.chk_e.setChecked(m.get("e") is None)
        self.e.setEnabled(m.get("e") is not None)
        if m.get("e") is not None:
            self.e.setValue(float(m["e"]))
        self.chk_continua.setChecked(armare_continua)
        self.cb_forta.setCurrentIndex(max(0, self.cb_forta.findData(m.get("forta_taietoare") or "capete")))
        for c in campuri:
            c.blockSignals(False)

    def materiale(self, vechi: dict | None = None) -> dict:
        """Valorile formularului; cu `vechi` (materialele grinzii), cele neatinse își păstrează precizia salvată."""
        v = vechi or {}
        m = {"beton": self.cb_beton.currentText()}
        for nume in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup"):
            m[nume] = w.valoare(getattr(self, nume), v.get(nume))
        m["e"] = None if self.chk_e.isChecked() else w.valoare(self.e, v.get("e"))
        m["forta_taietoare"] = self.cb_forta.currentData()
        return m

    @property
    def armare_continua(self) -> bool:
        return self.chk_continua.isChecked()


# ---------------------------------------------------------------- deschidere


class PanouDeschidere(QWidget):
    modificat = Signal()
    armare_schimbata = Signal(str)  # "jos" / "st" / "dr"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._incarcare = False
        strat = QVBoxLayout(self)
        strat.setContentsMargins(4, 4, 4, 4)
        self.lbl_titlu = QLabel("")
        self.lbl_titlu.setProperty("rol", "titlu")
        self.lbl_info = _estompat("")
        strat.addWidget(self.lbl_titlu)
        strat.addWidget(self.lbl_info)
        strat.addWidget(self._grup_geometrie())
        strat.addWidget(self._grup_eforturi())
        strat.addWidget(self._grup_armare())
        strat.addWidget(self._grup_etrieri())
        strat.addStretch()

    # ------------------------------------------------------------ grupuri

    def _grup_geometrie(self) -> QGroupBox:
        g = QGroupBox("Geometrie")
        l = QGridLayout(g)
        self.b, self.h = w.numar(1, 5000, 0, "mm", 300), w.numar(1, 5000, 0, "mm", 500)
        self.L = w.numar(0.01, 100, 3, "m", 5.0)
        self.cb_dc = QComboBox()
        self.cb_dc.addItem("—", "")  # Qt transformă enum-urile str în str simplu: păstrăm textul
        for dc in ClasaDuctilitate:
            self.cb_dc.addItem(dc.value, dc.value)
        for i, (text, camp) in enumerate((("b", self.b), ("h", self.h), ("L", self.L), ("DC", self.cb_dc))):
            l.addWidget(QLabel(text), 0, 2 * i)
            l.addWidget(camp, 0, 2 * i + 1)
        self.L0 = w.numar(0, 100, 3, "m", 0)
        self.L0.setSpecialValueText("auto")
        self.L0.setToolTip("Lumina (între fețele reazemelor), pentru forța tăietoare din capacitate (P100-1: l_cl) și "
                           "avertizarea de grindă scurtă. „auto” (0): la grinzile din ETABS L minus zonele rigide ale "
                           "reazemelor, la cele introduse manual L.")
        l.addWidget(QLabel("L₀"), 1, 0)
        l.addWidget(self.L0, 1, 1)
        self.lbl_L = _estompat("")
        l.addWidget(self.lbl_L, 1, 2, 1, 6)
        self.L0.valueChanged.connect(self._schimbat)
        self._campuri = {"b": self.b, "h": self.h, "L": self.L, "dc": self.cb_dc}
        return g

    def _grup_eforturi(self) -> QGroupBox:
        g = QGroupBox("Eforturi")
        l = QVBoxLayout(g)
        t = QGridLayout()
        t.addWidget(_antet("stație [m]"), 0, 1)
        for j, ef in enumerate(EFORTURI):
            t.addWidget(_antet(NUME_EFORTURI[ef]), 0, 2 + j)
        self.statii: dict[str, QLabel] = {}
        for i, c in enumerate(CAPETE):
            t.addWidget(QLabel(NUME_CAPETE[c]), 1 + i, 0)
            self.statii[c] = QLabel("—")
            self.statii[c].setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.addWidget(self.statii[c], 1 + i, 1)
            for j, ef in enumerate(EFORTURI):
                camp = w.numar(-1e6, 1e6, 2)
                self._campuri[f"{c}.{ef}"] = camp
                t.addWidget(camp, 1 + i, 2 + j)
        for ef in ("M_min", "V_G"):  # în câmp algoritmul folosește doar M max
            camp = self._campuri[f"camp.{ef}"]
            camp.setEnabled(False)
            camp.setToolTip("informativ – nu intră în calcul")
        l.addLayout(t)
        self.lbl_camp = QLabel("")
        self.lbl_camp.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_camp.setProperty("rol", "estompat")
        l.addWidget(self.lbl_camp)
        self.lbl_avertizari = QLabel("")
        self.lbl_avertizari.setWordWrap(True)
        self.lbl_avertizari.setProperty("rol", "avertizare")
        l.addWidget(self.lbl_avertizari)
        for camp in self._campuri.values():
            w.urmareste_editarea(camp)
            _semnal(camp).connect(self._schimbat)
        return g

    def _grup_armare(self) -> QGroupBox:
        g = QGroupBox("Armare longitudinală:  n1 Ø1 + n2 Ø2, sau pe rânduri")
        l = QGridLayout(g)
        for j, text in enumerate(("n1", "Ø1", "n2", "Ø2", "rânduri", "sau pe rânduri")):
            l.addWidget(_antet(text), 0, 1 + j)
        self.armare: dict[str, tuple] = {}
        self.detaliu: dict[str, QLineEdit] = {}
        for i, (cheie, text) in enumerate(SECTIUNI):
            campuri = (w.intreg(0, 30, 3), w.diametru(valoare=20), w.intreg(0, 30, 0),
                       w.diametru(optional=True), w.intreg(1, 2, 1))
            self.armare[cheie] = campuri
            l.addWidget(QLabel(text), 1 + i, 0)
            for j, camp in enumerate(campuri):
                l.addWidget(camp, 1 + i, 1 + j)
                _semnal(camp).connect(lambda *_, k=cheie: self._armare_schimbata(k))
            det = QLineEdit()
            det.setPlaceholderText("ex. 2Ø22+2Ø16 / 2Ø16")
            det.setClearButtonEnabled(True)
            det.setMinimumWidth(150)
            det.setToolTip("Armarea pe rânduri, de la margine spre interior, separate prin „/”; pe un rând cel mult "
                           "două diametre („+”). Când e completată, înlocuiește n1 Ø1 + n2 Ø2. Se acceptă și „fi”.")
            det.textChanged.connect(lambda _t, k=cheie: self._detaliu_schimbat(k))
            self.detaliu[cheie] = det
            l.addWidget(det, 1 + i, 6)
        l.addWidget(_estompat("La 2 rânduri: grupa 1 = rândul exterior, grupa 2 = rândul interior. Pe rânduri: "
                              "„3Ø20 / 2Ø16” (rândul 1 / rândul 2), „2Ø22 + 2Ø16” (rând mixt)."), 4, 0, 1, 7)
        return g

    def _detaliu_valid(self, cheie: str) -> arm.Configuratie | None:
        text = self.detaliu[cheie].text().strip()
        if not text:
            return None
        try:
            return arm.parseaza(text)
        except ValueError:
            return None

    def _detaliu_schimbat(self, cheie: str) -> None:
        camp = self.detaliu[cheie]
        text = camp.text().strip()
        cfg = self._detaliu_valid(cheie)
        eroare = bool(text) and cfg is None
        camp.setProperty("eroare", eroare)
        camp.setStyleSheet(f"border: 1px solid {tema().c['eroare']};" if eroare else "")
        for c in self.armare[cheie]:
            c.setEnabled(cfg is None)
        if eroare:
            try:
                arm.parseaza(text)
            except ValueError as e:
                camp.setToolTip(f"Nu se poate citi: {e}")
        self._armare_schimbata(cheie)

    def _grup_etrieri(self) -> QGroupBox:
        g = QGroupBox("Etrieri (seturi suprapuse)")
        self._strat_etrieri = QGridLayout()
        for j, text in enumerate(("Ø_w", "pas reazem [mm]", "ramuri", "pas câmp [mm]")):
            self._strat_etrieri.addWidget(_antet(text), 0, 1 + j)
        self.etrieri: list[tuple] = []
        butoane = QHBoxLayout()
        self.btn_adauga_etrier = QPushButton("+ set")
        self.btn_sterge_etrier = QPushButton("− set")
        for b in (self.btn_adauga_etrier, self.btn_sterge_etrier):
            b.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            butoane.addWidget(b)
        butoane.addStretch()
        self.btn_adauga_etrier.clicked.connect(lambda: (self.adauga_etrier(), self._schimbat()))
        self.btn_sterge_etrier.clicked.connect(lambda: (self.sterge_etrier(), self._schimbat()))
        l = QVBoxLayout(g)
        l.addLayout(self._strat_etrieri)
        l.addLayout(butoane)
        incl = QHBoxLayout()
        incl.addWidget(QLabel("Bare înclinate, pe fiecare direcție (±45°):"))
        self.incl_n = w.intreg(0, 12, 0)
        self.incl_n.setSpecialValueText("—")
        self.incl_d = w.diametru(valoare=16)
        for c in (self.incl_n, self.incl_d):
            incl.addWidget(c)
            _semnal(c).connect(self._schimbat)
        incl.addStretch()
        l.addLayout(incl)
        self.adauga_etrier(8, 100, 2)
        return g

    def adauga_etrier(self, diametru: float = 8, pas: float = 150, ramuri: int = 2) -> None:
        i = len(self.etrieri) + 1
        nr = w.intreg(2, max(2, ramuri), ramuri)
        nr.setToolTip("Două ramuri pe set. Adaugă un set pentru încă două ramuri.")
        camp = w.numar(0, 1000, 2, "", 0)
        camp.setSpecialValueText("Ca la reazem")
        campuri = (QLabel(f"setul {i}"), w.diametru(valoare=diametru), w.numar(1, 1000, 2, "", pas),
                   nr, camp)
        for j, camp in enumerate(campuri):
            self._strat_etrieri.addWidget(camp, i, j)
            if j:
                _semnal(camp).connect(self._schimbat)
        self.etrieri.append(campuri)
        self.btn_sterge_etrier.setEnabled(len(self.etrieri) > 1)

    def sterge_etrier(self) -> None:
        if len(self.etrieri) <= 1:
            return
        for camp in self.etrieri.pop():
            self._strat_etrieri.removeWidget(camp)
            camp.deleteLater()
        self.btn_sterge_etrier.setEnabled(len(self.etrieri) > 1)

    # ------------------------------------------------------------ semnale

    def _schimbat(self, *_) -> None:
        if not self._incarcare:
            self.modificat.emit()

    def _armare_schimbata(self, cheie: str) -> None:
        if not self._incarcare:
            self.armare_schimbata.emit(cheie)
            self.modificat.emit()

    # ------------------------------------------------------------ date

    def camp(self, cheie: str):
        """Câmpul de geometrie / eforturi: "b", "h", "L", "dc", "I.M_max", "camp.M_max", …"""
        return self._campuri[cheie]

    def seteaza(self, d: DeschidereProiect, titlu: str = "") -> None:
        self._incarcare = True
        try:
            x = d.intrari
            self.lbl_titlu.setText(titlu or f"Deschiderea {d.index}")
            surse = x.get("surse", {})
            valori = {"b": x["b"], "h": x["h"], "L": x["L"]}
            for c in CAPETE:
                for e in EFORTURI:
                    valori[f"{c}.{e}"] = x["eforturi"][c][e]
            for cheie, v in valori.items():
                camp = self._campuri[cheie]
                camp.blockSignals(True)
                camp.setValue(float(v))
                camp.blockSignals(False)
                w.marcheaza(camp, surse.get(cheie))
            self.L0.setValue(float(x.get("L0") or 0))
            incl = x.get("inclinate") or [0, 16]
            self.incl_n.setValue(int(incl[0]))
            w.seteaza_diametru(self.incl_d, float(incl[1]))
            self.cb_dc.blockSignals(True)
            w.seteaza_combo(self.cb_dc, x.get("dc") or "")
            self.cb_dc.blockSignals(False)
            w.marcheaza(self.cb_dc, surse.get("dc"))
            for c in CAPETE:
                s = x.get("statii", {}).get(c)
                self.statii[c].setText("—" if s is None else f"{s:.3f}")
            for cheie in self.armare:
                self.seteaza_configuratie(cheie, configuratie(x, cheie))
            etrieri = etrieri_din_liste(x["etrieri"])
            while len(self.etrieri) > len(etrieri) and len(self.etrieri) > 1:
                self.sterge_etrier()
            while len(self.etrieri) < len(etrieri):
                self.adauga_etrier()
            for (_, dw, s, n, c), e in zip(self.etrieri, etrieri):
                w.seteaza_diametru(dw, e.diametru)
                s.setValue(e.pas)
                n.setMaximum(max(2, e.ramuri))
                n.setValue(e.ramuri)
                c.setValue(e.pas_camp or 0)
            self._info(d)
        finally:
            self._incarcare = False

    def _info(self, d: DeschidereProiect) -> None:
        e = d.etabs
        parti = []
        if e:
            parti.append(f"obiect ETABS {escape(str(e.get('nume', '')))} · secțiunea {escape(str(e.get('sectiune', '')))}")
        parti.append(f"reazeme: {escape(d.reazem_st.get('tip', '?'))} → {escape(d.reazem_dr.get('tip', '?'))}")
        self.lbl_info.setText(" · ".join(parti))
        lumina = f"lumina folosită L₀ = {d.lumina():.3f} m" + (" (impusă)" if d.intrari.get("L0") else "")
        if e:
            zi, zj = e.get("zona_rigida_i", 0) or 0, e.get("zona_rigida_j", 0) or 0
            self.lbl_L.setText(f"L între reazeme (axă la axă); zone rigide ETABS: început {zi:.3f} m, sfârșit {zj:.3f} m"
                               f"; reazeme {d.reazem_st.get('zona', 0) or 0:.3f} / {d.reazem_dr.get('zona', 0) or 0:.3f} m"
                               f" → {lumina}")
            self.lbl_camp.setText(_html_detaliu_camp(e))
            self.lbl_avertizari.setText("\n".join(f"⚠ {a}" for a in e.get("avertizari", [])))
        else:
            self.lbl_L.setText(f"introducere manuală; {lumina}")
            self.lbl_camp.setText("")
            self.lbl_avertizari.setText("")

    def scrie_in(self, d: DeschidereProiect) -> None:
        x = d.intrari
        x["b"], x["h"], x["L"] = (w.valoare(self.b, x.get("b")), w.valoare(self.h, x.get("h")),
                                  w.valoare(self.L, x.get("L")))
        x["dc"] = self.cb_dc.currentData() or ""
        x["L0"] = w.valoare(self.L0, x.get("L0")) if self.L0.value() else None
        x["inclinate"] = [self.incl_n.value(), self.incl_d.currentData()] if self.incl_n.value() else None
        for c in CAPETE:
            for e in EFORTURI:
                x["eforturi"][c][e] = w.valoare(self._campuri[f"{c}.{e}"], x["eforturi"][c].get(e))
        x["surse"] = {k: camp.toolTip() for k, camp in self._campuri.items() if w.din_etabs(camp)}
        for k in self.armare:
            seteaza_configuratie(x, k, self.configuratie(k))
        x["etrieri"] = [
            SetEtrieri(d_.currentData(), s.value(), n.value(), c.value() or None).ca_lista()
            for _, d_, s, n, c in self.etrieri
        ]

    def armare_lista(self, cheie: str) -> list:
        n1, d1, n2, d2, r = self.armare[cheie]
        return [n1.value(), d1.currentData(), n2.value(), d2.currentData(), r.value()]

    def seteaza_armare(self, cheie: str, valori) -> None:
        campuri = self.armare[cheie]
        for c in campuri:
            c.blockSignals(True)
        n1, d1, n2, d2, r = campuri
        n1.setValue(int(valori[0]))
        w.seteaza_diametru(d1, float(valori[1]))
        n2.setValue(int(valori[2]))
        w.seteaza_diametru(d2, float(valori[3]))
        r.setValue(int(valori[4]))
        for c in campuri:
            c.blockSignals(False)

    def configuratie(self, cheie: str) -> arm.Configuratie:
        """Armarea secțiunii: câmpul „pe rânduri” dacă e completat corect, altfel n1Ø1 + n2Ø2."""
        return self._detaliu_valid(cheie) or arm.din_lista(self.armare_lista(cheie))

    def seteaza_configuratie(self, cheie: str, cfg: arm.Configuratie) -> None:
        exact = arm.in_lista(cfg)
        self.seteaza_armare(cheie, exact if exact is not None else arm.aproximare_lista(cfg))
        det = self.detaliu[cheie]
        det.blockSignals(True)
        det.setText("" if exact is not None else arm.text(cfg))
        det.blockSignals(False)
        incarcare, self._incarcare = self._incarcare, True
        try:
            self._detaliu_schimbat(cheie)
        finally:
            self._incarcare = incarcare

    def clasa_ductilitate(self) -> ClasaDuctilitate | None:
        return ClasaDuctilitate(self.cb_dc.currentData()) if self.cb_dc.currentData() else None


def _html_detaliu_camp(e: dict) -> str:
    """Rândurile ETABS din stația de câmp, pe element, ca inginerul să le poată verifica."""
    s = e.get("camp") or {}
    rs, rg = s.get("randuri_seism", []), s.get("randuri_grav", [])
    if not rs and not rg:
        return ""
    randuri = []
    for el in dict.fromkeys(r.get("element", "") for r in rs + rg):
        m = [r["M3"] for r in rs if r.get("element", "") == el]
        g = [r["V2"] for r in rg if r.get("element", "") == el]
        celule = [escape(str(el))] + [f"{x:.2f}" if x is not None else "—" for x in
                                      (max(m, default=None), min(m, default=None), g[0] if g else None)]
        randuri.append("<tr>" + "".join(f"<td align='right'>&nbsp;&nbsp;{c}&nbsp;&nbsp;</td>" for c in celule) + "</tr>")
    return (
        f"Câmp: stația {s.get('statie', 0):.3f} m, cea mai apropiată de L/2 = {(e.get('L') or 0) / 2:.3f} m. "
        "Rândurile ETABS:"
        "<table cellspacing='0' cellpadding='2'><tr>"
        + "".join(f"<th>&nbsp;&nbsp;{h}&nbsp;&nbsp;</th>" for h in ("element", "M3 Max", "M3 Min", "V2 grav."))
        + f"</tr>{''.join(randuri)}</table>"
    )
