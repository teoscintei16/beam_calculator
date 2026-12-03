"""Panoul cu datele de intrare: alegerea grinzii din ETABS, geometrie și eforturi,
materiale și parametri, armare longitudinală, etrieri."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..date_intrare import (
    C_MIN,
    E_IMPLICIT,
    ArmareSectiune,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    SetEtrieri,
)
from ..etabs.furnizor import DateEtabs, ModelEtabs
from ..materiale import CLASE_BETON, Beton, Otel
from . import widgeturi as w

SECTIUNI = (("jos", "jos (inferior)"), ("st", "st (reazem stânga, sus)"), ("dr", "dr (reazem dreapta, sus)"))
CAPETE = (("I", "I (stânga)"), ("camp", "câmp"), ("J", "J (dreapta)"))
EFORTURI = (("M_max", "M max [kNm]"), ("M_min", "M min [kNm]"), ("V_G", "V_G [kN]"))


def _antet(text: str) -> QLabel:
    e = QLabel(f"<b>{text}</b>")
    e.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return e


class PanouIntrari(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._nume_grinda = ""
        strat = QVBoxLayout(self)
        strat.addWidget(self._grup_etabs())
        strat.addWidget(self._grup_grinda())
        strat.addWidget(self._grup_materiale())
        strat.addWidget(self._grup_armare())
        strat.addWidget(self._grup_etrieri())
        self.btn_calcul = QPushButton("Calculează  (F5)")
        self.btn_calcul.setMinimumHeight(32)
        strat.addWidget(self.btn_calcul)
        strat.addStretch()

    # ------------------------------------------------------------ grupuri

    def _grup_etabs(self) -> QGroupBox:
        g = QGroupBox("Grinda din ETABS")
        l = QGridLayout(g)
        self.btn_conectare = QPushButton("Conectează la ETABS")
        self.lbl_model = QLabel("neconectat")
        self.lbl_model.setWordWrap(True)
        self.cb_etaj, self.cb_grinda = QComboBox(), QComboBox()
        self.cb_grinda.setEditable(True)
        self.cb_grinda.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.cb_seism, self.cb_grav = QComboBox(), QComboBox()
        for cb in (self.cb_seism, self.cb_grav):
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)
        self.btn_citire = QPushButton("Citește grinda")
        l.addWidget(self.btn_conectare, 0, 0)
        l.addWidget(self.lbl_model, 0, 1, 1, 3)
        l.addWidget(QLabel("Etaj"), 1, 0)
        l.addWidget(self.cb_etaj, 1, 1)
        l.addWidget(QLabel("Grindă"), 1, 2)
        l.addWidget(self.cb_grinda, 1, 3)
        l.addWidget(QLabel("Înfășurătoare seismică (M)"), 2, 0)
        l.addWidget(self.cb_seism, 2, 1, 1, 3)
        l.addWidget(QLabel("Gravitațională GS (V_G)"), 3, 0)
        l.addWidget(self.cb_grav, 3, 1, 1, 3)
        l.addWidget(self.btn_citire, 4, 0, 1, 4)
        self.activeaza_etabs(False)
        return g

    def _grup_grinda(self) -> QGroupBox:
        g = QGroupBox("Geometrie și eforturi")
        l = QGridLayout(g)
        self.lbl_grinda = QLabel("<i>introducere manuală</i>")
        self.b, self.h = w.numar(1, 5000, 0, "mm", 300), w.numar(1, 5000, 0, "mm", 500)
        self.L = w.numar(0.01, 100, 3, "m", 5.0)
        self.cb_dc = QComboBox()
        self.cb_dc.addItem("—", "")  # Qt transformă enum-urile str în str simplu: păstrăm textul
        for dc in ClasaDuctilitate:
            self.cb_dc.addItem(dc.value, dc.value)
        l.addWidget(self.lbl_grinda, 0, 0, 1, 4)
        for i, (eticheta, camp) in enumerate((("b", self.b), ("h", self.h), ("L", self.L), ("DC", self.cb_dc))):
            l.addWidget(QLabel(eticheta), 1 + i // 2, 2 * (i % 2))
            l.addWidget(camp, 1 + i // 2, 2 * (i % 2) + 1)
        self.lbl_L = QLabel("")
        self.lbl_L.setWordWrap(True)
        l.addWidget(self.lbl_L, 3, 0, 1, 4)

        t = QGridLayout()
        t.addWidget(_antet("stație [m]"), 0, 1)
        for j, (_, text) in enumerate(EFORTURI):
            t.addWidget(_antet(text), 0, 2 + j)
        self.statii: dict[str, QLabel] = {}
        self.eforturi: dict[tuple[str, str], object] = {}
        for i, (cheie, text) in enumerate(CAPETE):
            t.addWidget(QLabel(text), 1 + i, 0)
            self.statii[cheie] = QLabel("—")
            self.statii[cheie].setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.addWidget(self.statii[cheie], 1 + i, 1)
            for j, (ef, _) in enumerate(EFORTURI):
                camp = w.numar(-1e6, 1e6, 2)
                self.eforturi[cheie, ef] = camp
                t.addWidget(camp, 1 + i, 2 + j)
        # în câmp algoritmul folosește doar M max
        for ef in ("M_min", "V_G"):
            self.eforturi["camp", ef].setEnabled(False)
            self.eforturi["camp", ef].setToolTip("informativ – nu intră în calcul")
        l.addLayout(t, 4, 0, 1, 4)

        self.lbl_camp = QLabel("")
        self.lbl_camp.setTextFormat(Qt.TextFormat.RichText)
        l.addWidget(self.lbl_camp, 5, 0, 1, 4)
        self.lbl_avertizari = QLabel("")
        self.lbl_avertizari.setWordWrap(True)
        self.lbl_avertizari.setStyleSheet("color: #9a3412;")
        l.addWidget(self.lbl_avertizari, 6, 0, 1, 4)

        for camp in (self.b, self.h, self.L, self.cb_dc, *self.eforturi.values()):
            w.urmareste_editarea(camp)
        return g

    def _grup_materiale(self) -> QGroupBox:
        g = QGroupBox("Materiale și parametri (manual)")
        l = QGridLayout(g)
        self.cb_beton = QComboBox()
        self.cb_beton.addItems(list(CLASE_BETON))
        w.seteaza_combo(self.cb_beton, "C30/37")
        self.fyk = w.numar(1, 2000, 1, "N/mm²", 500)
        self.fyd = w.numar(1, 2000, 2, "N/mm²", 435)
        self.gamma_Rd = w.numar(0.5, 3, 2, "", 1.2)
        self.c_inf = w.numar(0, 200, 0, "mm", 25)
        self.c_sup = w.numar(0, 200, 0, "mm", 25)
        self.e = w.numar(0, 200, 0, "mm", E_IMPLICIT)
        self.chk_e = QCheckBox(f"implicit ({E_IMPLICIT:g} mm)")
        self.chk_e.setChecked(True)
        self.e.setEnabled(False)
        self.chk_e.toggled.connect(lambda bifat: self.e.setEnabled(not bifat))
        campuri = (
            ("Beton", self.cb_beton), ("γ_Rd", self.gamma_Rd),
            ("f_yk", self.fyk), ("f_yd", self.fyd),
            ("c_inf", self.c_inf), ("c_sup", self.c_sup),
        )
        for i, (text, camp) in enumerate(campuri):
            l.addWidget(QLabel(text), i // 2, 2 * (i % 2))
            l.addWidget(camp, i // 2, 2 * (i % 2) + 1)
        l.addWidget(QLabel("e (rânduri)"), 3, 0)
        e = QHBoxLayout()
        e.addWidget(self.e)
        e.addWidget(self.chk_e)
        l.addLayout(e, 3, 1, 1, 3)
        nota = QLabel(f"Acoperirile sunt până la etrier; minimul folosit este {C_MIN:g} mm.")
        nota.setStyleSheet("color: gray;")
        l.addWidget(nota, 4, 0, 1, 4)
        return g

    def _grup_armare(self) -> QGroupBox:
        g = QGroupBox("Armare longitudinală:  n1 Ø1 + n2 Ø2")
        l = QGridLayout(g)
        for j, text in enumerate(("n1", "Ø1", "n2", "Ø2", "rânduri")):
            l.addWidget(_antet(text), 0, 1 + j)
        self.armare: dict[str, tuple] = {}
        implicit = {"jos": (3, 20), "st": (4, 20), "dr": (4, 20)}
        for i, (cheie, text) in enumerate(SECTIUNI):
            n1, d1 = implicit[cheie]
            campuri = (w.intreg(0, 30, n1), w.diametru(valoare=d1), w.intreg(0, 30, 0),
                       w.diametru(optional=True), w.intreg(1, 2, 1))
            self.armare[cheie] = campuri
            l.addWidget(QLabel(text), 1 + i, 0)
            for j, camp in enumerate(campuri):
                l.addWidget(camp, 1 + i, 1 + j)
        nota = QLabel("La 2 rânduri: grupa 1 = rândul exterior, grupa 2 = rândul interior.")
        nota.setStyleSheet("color: gray;")
        l.addWidget(nota, 4, 0, 1, 6)
        return g

    def _grup_etrieri(self) -> QGroupBox:
        g = QGroupBox("Etrieri (seturi suprapuse)")
        self._strat_etrieri = QGridLayout()
        for j, text in enumerate(("Ø_w", "pas s [mm]", "ramuri")):
            self._strat_etrieri.addWidget(_antet(text), 0, 1 + j)
        self.etrieri: list[tuple] = []
        butoane = QHBoxLayout()
        self.btn_adauga_etrier = QPushButton("+ set")
        self.btn_sterge_etrier = QPushButton("− set")
        for b in (self.btn_adauga_etrier, self.btn_sterge_etrier):
            b.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            butoane.addWidget(b)
        butoane.addStretch()
        self.btn_adauga_etrier.clicked.connect(lambda: self.adauga_etrier())
        self.btn_sterge_etrier.clicked.connect(self.sterge_etrier)
        l = QVBoxLayout(g)
        l.addLayout(self._strat_etrieri)
        l.addLayout(butoane)
        self.adauga_etrier(8, 100, 2)
        return g

    def adauga_etrier(self, diametru: int = 8, pas: float = 150, ramuri: int = 2) -> None:
        i = len(self.etrieri) + 1
        campuri = (QLabel(f"setul {i}"), w.diametru(valoare=diametru), w.numar(1, 1000, 0, "", pas), w.intreg(1, 12, ramuri))
        for j, camp in enumerate(campuri):
            self._strat_etrieri.addWidget(camp, i, j)
        self.etrieri.append(campuri)
        self.btn_sterge_etrier.setEnabled(len(self.etrieri) > 1)

    def sterge_etrier(self) -> None:
        if len(self.etrieri) <= 1:
            return
        for camp in self.etrieri.pop():
            self._strat_etrieri.removeWidget(camp)
            camp.deleteLater()
        self.btn_sterge_etrier.setEnabled(len(self.etrieri) > 1)

    # ------------------------------------------------------------ ETABS

    def activeaza_etabs(self, conectat: bool) -> None:
        for camp in (self.cb_etaj, self.cb_grinda, self.cb_seism, self.cb_grav, self.btn_citire):
            camp.setEnabled(conectat)

    def incarca_model(self, model: ModelEtabs, seism: str = "", grav: str = "") -> None:
        """Completează listele după conectare; `seism` / `grav` = alegerile salvate."""
        self.lbl_model.setText(model.fisier.replace("\\", "/").rsplit("/", 1)[-1])
        self.lbl_model.setToolTip(model.fisier)
        simple = [c for c in model.combinatii if c not in model.infasuratori]
        for cb, lista, ales in (
            (self.cb_seism, model.combinatii,  # toate combinațiile; implicit o înfășurătoare seismică
             seism or _primul(model.infasuratori or model.combinatii, "SEISM")),
            (self.cb_grav, model.combinatii, grav or _primul(simple, "GS")),
        ):
            cb.clear()
            cb.addItems(lista)
            if ales in lista:
                cb.setCurrentText(ales)
        self.cb_etaj.blockSignals(True)
        self.cb_etaj.clear()
        self.cb_etaj.addItems(model.etaje)
        self.cb_etaj.blockSignals(False)
        self.activeaza_etabs(True)

    def seteaza_grinzi(self, etichete: list[str]) -> None:
        text = self.cb_grinda.currentText()
        self.cb_grinda.clear()
        self.cb_grinda.addItems(etichete)
        if text in etichete:
            self.cb_grinda.setCurrentText(text)

    def incarca_etabs(self, d: DateEtabs) -> None:
        """Pune în formular ce s-a citit din ETABS, marcat cu albastru."""
        self._nume_grinda = f"{d.eticheta} / {d.etaj}"
        self.lbl_grinda.setText(
            f"<b>{escape(self._nume_grinda)}</b> — obiect ETABS {escape(d.nume)}, secțiunea {escape(d.sectiune)}"
        )
        valori = [
            (self.b, d.b, d.surse.get("b, h")), (self.h, d.h, d.surse.get("b, h")),
            (self.L, d.L, d.surse.get("L")),
        ]
        for cheie, s in (("I", d.capat_i), ("camp", d.camp), ("J", d.capat_j)):
            sursa = d.surse.get("eforturi")
            valori += [(self.eforturi[cheie, ef], getattr(s, ef), sursa) for ef, _ in EFORTURI]
            self.statii[cheie].setText(f"{s.statie:.3f}")
        for camp, valoare, sursa in valori:
            camp.blockSignals(True)
            camp.setValue(valoare)
            camp.blockSignals(False)
            w.marcheaza(camp, sursa or "ETABS")
        self.cb_dc.blockSignals(True)
        w.seteaza_combo(self.cb_dc, d.clasa_ductilitate.value if d.clasa_ductilitate else "")
        self.cb_dc.blockSignals(False)
        w.marcheaza(self.cb_dc, d.surse.get("DC") if d.clasa_ductilitate else None)

        lumina = d.L - d.zona_rigida_i - d.zona_rigida_j
        self.lbl_L.setText(
            f"L între noduri; zone rigide I {d.zona_rigida_i:.3f} m, J {d.zona_rigida_j:.3f} m"
            + (f" → lumina {lumina:.3f} m" if d.zona_rigida_i or d.zona_rigida_j else "")
        )
        self.lbl_camp.setText(_html_detaliu_camp(d))
        self.lbl_avertizari.setText("\n".join(f"⚠ {a}" for a in d.avertizari))

    # ------------------------------------------------------------ date

    def date_grinda(self) -> DateGrinda:
        """Construiește intrarea nucleului din formular. Validarea completă o face `calculeaza`."""
        dc = self.clasa_ductilitate()
        if dc is None:
            raise DateInvalide(["alege clasa de ductilitate (DC)"])
        v = {k: camp.value() for k, camp in self.eforturi.items()}
        armare = {
            k: ArmareSectiune(n1.value(), d1.currentData(), n2.value(), d2.currentData(), r.value())
            for k, (n1, d1, n2, d2, r) in self.armare.items()
        }
        return DateGrinda(
            nume=self._nume_grinda,
            eforturi=Eforturi(
                M_max_0=v["I", "M_max"], M_max_L=v["J", "M_max"],
                M_min_0=v["I", "M_min"], M_min_L=v["J", "M_min"],
                V_G_0=v["I", "V_G"], V_G_L=v["J", "V_G"],
                M_max_camp=v["camp", "M_max"],
            ),
            b=self.b.value(), h=self.h.value(), L=self.L.value(),
            beton=Beton.din_clasa(self.cb_beton.currentText()),
            otel=Otel(fyk=self.fyk.value(), fyd=self.fyd.value()),
            clasa_ductilitate=dc,
            gamma_Rd=self.gamma_Rd.value(),
            armare_jos=armare["jos"], armare_st=armare["st"], armare_dr=armare["dr"],
            etrieri=tuple(SetEtrieri(d.currentData(), s.value(), n.value()) for _, d, s, n in self.etrieri),
            c_inf=self.c_inf.value(), c_sup=self.c_sup.value(),
            e=None if self.chk_e.isChecked() else self.e.value(),
        )

    def clasa_ductilitate(self) -> ClasaDuctilitate | None:
        return ClasaDuctilitate(self.cb_dc.currentData()) if self.cb_dc.currentData() else None

    # ------------------------------------------------------------ setări

    def salveaza(self, s: QSettings) -> None:
        s.setValue("etabs/seism", self.cb_seism.currentText())
        s.setValue("etabs/grav", self.cb_grav.currentText())
        s.setValue("material/beton", self.cb_beton.currentText())
        for nume in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup", "e"):
            s.setValue(f"parametri/{nume}", getattr(self, nume).value())
        s.setValue("parametri/e_implicit", self.chk_e.isChecked())

    def restaureaza(self, s: QSettings) -> None:
        if s.contains("material/beton"):
            w.seteaza_combo(self.cb_beton, s.value("material/beton"))
        for nume in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup", "e"):
            if s.contains(f"parametri/{nume}"):
                getattr(self, nume).setValue(float(s.value(f"parametri/{nume}")))
        if s.contains("parametri/e_implicit"):
            self.chk_e.setChecked(str(s.value("parametri/e_implicit")).lower() == "true")


def _primul(combinatii: list[str], text: str) -> str:
    """Prima combinație care conține `text` (fără diferență între litere mari și mici), altfel prima."""
    return next((c for c in combinatii if text.lower() in c.lower()), combinatii[0] if combinatii else "")


def _html_detaliu_camp(d: DateEtabs) -> str:
    """Rândurile ETABS din stația de câmp, pe element, ca inginerul să le poată verifica."""
    s = d.camp
    randuri = []
    for el in dict.fromkeys(r.element for r in s.randuri_seism + s.randuri_grav):
        m = [r.M3 for r in s.randuri_seism if r.element == el]
        g = [r.V2 for r in s.randuri_grav if r.element == el]
        celule = [escape(el)] + [f"{x:.2f}" if x is not None else "—" for x in
                                 (max(m, default=None), min(m, default=None), g[0] if g else None)]
        randuri.append("<tr>" + "".join(f"<td align='right'>&nbsp;&nbsp;{c}&nbsp;&nbsp;</td>" for c in celule) + "</tr>")
    return (
        f"<span style='color:gray'>Câmp: stația {s.statie:.3f} m, cea mai apropiată de L/2 = {d.L / 2:.3f} m. "
        "Rândurile ETABS:</span>"
        "<table cellspacing='0' cellpadding='2' style='color:gray'><tr>"
        + "".join(f"<th>&nbsp;&nbsp;{h}&nbsp;&nbsp;</th>" for h in ("element", "M3 Max", "M3 Min", "V2 grav."))
        + f"</tr>{''.join(randuri)}</table>"
    )
