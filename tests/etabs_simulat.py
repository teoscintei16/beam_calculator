"""Un SapModel simulat: răspunde la apelurile folosite de furnizor, în stilul comtypes
(`[valori..., cod]`). Datele sunt în kN, m; verifică faptul că unitățile au fost setate."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

KN_M_C = 6


@dataclass
class Model:
    eticheta: str = "B12"
    etaj: str = "Story3"
    nume: str = "125"
    sectiune: str = "G40x65"
    b: float = 0.40
    h: float = 0.65
    material: str = "C35/45"
    tip_sectiune: int = 8
    orientare: int = 2
    zone_rigide: tuple = (0.0, 0.0)  # end offset I, J (m)
    cod: str = "Eurocode 2-2004"
    framing_type: int = 1  # DCH
    L: float = 4.95
    combinatii: dict = field(default_factory=lambda: {"ENVE": 1, "GS": 0, "ULS": 0})
    # stație → (M3 max, M3 min) în ENVE și V2 în GS
    enve: dict = field(default_factory=lambda: {
        0.0: (321.44, -568.27), 2.475: (150.0, -20.0), 4.95: (462.50, -421.88),
    })
    gs: dict = field(default_factory=lambda: {0.0: -100.51, 2.475: 5.0, 4.95: 33.34})
    # stații unde obiectul e împărțit în elemente (grinzi secundare): GS dă două rânduri,
    # capătul elementului din stânga și începutul celui din dreapta: stație → V2 al celui de-al doilea
    rupturi_gs: dict = field(default_factory=dict)
    multi_suportat: bool = True
    # alte obiecte frame din model: (nume, etichetă, etaj, orientare)
    alte_frame: list = field(default_factory=lambda: [
        ("126", "B10", "Story3", 2), ("127", "B2", "Story3", 2), ("128", "C1", "Story3", 1), ("129", "B12", "Story2", 2),
    ])  # ETABS 22: Get/SetOptionMultiValuedCombo întorc cod 1


class SapSimulat:
    def __init__(self, model: Model | None = None):
        self.m = model or Model()
        self.unitati = 3  # kip_in_F, ca să prindem citirile fără unități setate
        self.selectie_combo = {"ULS": True}
        self.selectie_caz = {"DEAD": True}
        self.optiune_multi = 2
        self.apeluri_frameforce = []
        m = self.m

        self.FrameObj = SimpleNamespace(
            GetNameFromLabel=lambda lab, st: [m.nume, 0] if (lab, st) == (m.eticheta, m.etaj) else ["", 1],
            GetSection=lambda n: [m.sectiune, "", 0],
            GetPoints=lambda n, a, b: ["1", "2", 0],
            GetDesignOrientation=lambda n: [m.orientare if n == m.nume else self._frame(n)[3], 0],
            GetLabelNameList=self._label_name_list,
            GetEndLengthOffset=lambda n: self._u([True, *m.zone_rigide, 0.0, 0]),
        )
        self.PointObj = SimpleNamespace(GetCoordCartesian=self._coord)
        self.PropFrame = SimpleNamespace(
            GetTypeOAPI=lambda s: [m.tip_sectiune, 0],
            GetRectangle=lambda s: self._u(["", m.material, m.h, m.b, 0, "", "", 0]),
        )
        self.DesignConcrete = SimpleNamespace(
            GetCode=lambda: [m.cod, 0],
            Eurocode_2_2004=SimpleNamespace(GetOverwrite=lambda n, item: [m.framing_type, m.framing_type == 0, 0]),
        )
        self.RespCombo = SimpleNamespace(
            GetNameList=lambda: [len(m.combinatii), list(m.combinatii), 0],
            GetTypeCombo=lambda n: [m.combinatii[n], 0],
        )
        self.Story = SimpleNamespace(GetNameList=lambda: [3, ["Story3", "Story2", "Story1"], 0])
        self.LoadCases = SimpleNamespace(GetNameList=lambda: [1, ["DEAD"], 0])
        setup = SimpleNamespace(
            GetComboSelectedForOutput=lambda n: [self.selectie_combo.get(n, False), 0],
            GetCaseSelectedForOutput=lambda n: [self.selectie_caz.get(n, False), 0],
            DeselectAllCasesAndCombosForOutput=self._deselect,
            SetComboSelectedForOutput=lambda n, v=True: self._set(self.selectie_combo, n, v),
            SetCaseSelectedForOutput=lambda n, v=True: self._set(self.selectie_caz, n, v),
            GetOptionMultiValuedCombo=lambda: [self.optiune_multi, 0] if m.multi_suportat else [0, 1],
            SetOptionMultiValuedCombo=self._set_optiune,
        )
        self.Results = SimpleNamespace(Setup=setup, FrameForce=self._frame_force)

    def GetModelFilename(self, include_path=True):
        return r"C:\modele	est.EDB"

    def _frame(self, n):
        return next(f for f in self.m.alte_frame if f[0] == n)

    def _label_name_list(self):
        toate = [(self.m.nume, self.m.eticheta, self.m.etaj, self.m.orientare), *self.m.alte_frame]
        return [len(toate), [f[0] for f in toate], [f[1] for f in toate], [f[2] for f in toate], 0]

    # ---- unități
    def GetPresentUnits(self):
        return self.unitati

    def SetPresentUnits(self, cod):
        self.unitati = cod
        return 0

    def _u(self, valori):
        assert self.unitati == KN_M_C, "citire ETABS fără unitățile kN, m setate"
        return valori

    # ---- implementări
    def _coord(self, p, x, y, z, csys="Global"):
        return self._u([0.0, 0.0, 9.0, 0] if p == "1" else [self.m.L, 0.0, 9.0, 0])

    def _deselect(self):
        self.selectie_combo, self.selectie_caz = {}, {}
        return 0

    @staticmethod
    def _set(d, n, v):
        d[n] = v
        return 0

    def _set_optiune(self, v):
        if not self.m.multi_suportat:
            return 1
        self.optiune_multi = v
        return 0

    def _frame_force(self, nume, tip, *_):
        self._u(None)
        selectate = [c for c, v in self.selectie_combo.items() if v]
        self.apeluri_frameforce.append((nume, tuple(selectate), self.optiune_multi))
        rows = []
        statii = sorted(self.m.enve)
        el = lambda s, a_doua=False: f"{nume}-{statii.index(s) + (2 if a_doua else 1)}"  # noqa: E731
        for c in selectate:
            if c == "ENVE":
                for s, (mx, mn) in self.m.enve.items():
                    rows += [(s, c, "Max", 0.0, mx, el(s)), (s, c, "Min", 0.0, mn, el(s))]
            elif c == "GS":
                for s, v in self.m.gs.items():
                    rows.append((s, c, "Single Value", v, 0.0, el(s)))
                    if s in self.m.rupturi_gs:
                        rows.append((s, c, "Single Value", self.m.rupturi_gs[s], 0.0, el(s, True)))
        n = len(rows)
        col = lambda i: [r[i] for r in rows]  # noqa: E731
        return [n, [nume] * n, col(0), col(5), [0.0] * n, col(1), col(2), [0.0] * n,
                [0.0] * n, col(3), [0.0] * n, [0.0] * n, [0.0] * n, col(4), 0]
