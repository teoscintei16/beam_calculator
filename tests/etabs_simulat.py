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
    fck: float = 35000.0  # kN/m²
    tip_material: int = 2
    tip_sectiune: int = 8
    orientare: int = 2
    armatura: str | None = "B500C"
    fy: float = 500000.0  # kN/m²
    cod: str = "Eurocode 2-2004"
    framing_type: int = 1  # DCH
    L: float = 4.95
    combinatii: dict = field(default_factory=lambda: {"ENVE": 1, "GS": 0, "ULS": 0})
    # stație → (M3 max, M3 min) în ENVE și V2 în GS
    enve: dict = field(default_factory=lambda: {
        0.0: (321.44, -568.27), 2.475: (150.0, -20.0), 4.95: (462.50, -421.88),
    })
    gs: dict = field(default_factory=lambda: {0.0: -100.51, 2.475: 5.0, 4.95: 33.34})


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
            GetDesignOrientation=lambda n: [m.orientare, 0],
        )
        self.PointObj = SimpleNamespace(GetCoordCartesian=self._coord)
        self.PropFrame = SimpleNamespace(
            GetTypeOAPI=lambda s: [m.tip_sectiune, 0],
            GetRectangle=lambda s: self._u(["", m.material, m.h, m.b, 0, "", "", 0]),
            GetRebarBeam=lambda s: (
                self._u([m.armatura, m.armatura, 0.045, 0.045, 0, 0, 0, 0, 0]) if m.armatura else ["", "", 0, 0, 0, 0, 0, 0, 1]
            ),
        )
        self.PropMaterial = SimpleNamespace(
            GetMaterial=lambda n: [m.tip_material, 0, "", "", 0],
            GetOConcrete_1=lambda n: self._u([m.fck, False, 1, 1, 1, 0.002, 0.0035, -0.1, 0, 0, 0]),
            GetORebar_1=lambda n: self._u([m.fy, 1.25 * m.fy, m.fy, m.fy, 1, 1, 0.01, 0.09, -0.1, False, 0]),
        )
        self.DesignConcrete = SimpleNamespace(
            GetCode=lambda: [m.cod, 0],
            Eurocode_2_2004=SimpleNamespace(GetOverwrite=lambda n, item: [m.framing_type, m.framing_type == 0, 0]),
        )
        self.RespCombo = SimpleNamespace(
            GetNameList=lambda: [len(m.combinatii), list(m.combinatii), 0],
            GetTypeCombo=lambda n: [m.combinatii[n], 0],
        )
        self.LoadCases = SimpleNamespace(GetNameList=lambda: [1, ["DEAD"], 0])
        setup = SimpleNamespace(
            GetComboSelectedForOutput=lambda n: [self.selectie_combo.get(n, False), 0],
            GetCaseSelectedForOutput=lambda n: [self.selectie_caz.get(n, False), 0],
            DeselectAllCasesAndCombosForOutput=self._deselect,
            SetComboSelectedForOutput=lambda n, v=True: self._set(self.selectie_combo, n, v),
            SetCaseSelectedForOutput=lambda n, v=True: self._set(self.selectie_caz, n, v),
            GetOptionMultiValuedCombo=lambda: [self.optiune_multi, 0],
            SetOptionMultiValuedCombo=self._set_optiune,
        )
        self.Results = SimpleNamespace(Setup=setup, FrameForce=self._frame_force)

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
        self.optiune_multi = v
        return 0

    def _frame_force(self, nume, tip, *_):
        self._u(None)
        selectate = [c for c, v in self.selectie_combo.items() if v]
        self.apeluri_frameforce.append((nume, tuple(selectate), self.optiune_multi))
        rows = []
        for c in selectate:
            if c == "ENVE":
                for s, (mx, mn) in self.m.enve.items():
                    rows += [(s, c, "Max", 0.0, mx), (s, c, "Min", 0.0, mn)]
            elif c == "GS":
                for s, v in self.m.gs.items():
                    rows.append((s, c, "", v, 0.0))
        n = len(rows)
        col = lambda i: [r[i] for r in rows]  # noqa: E731
        return [n, [nume] * n, col(0), ["e"] * n, col(0), col(1), col(2), [0.0] * n,
                [0.0] * n, col(3), [0.0] * n, [0.0] * n, [0.0] * n, col(4), 0]
