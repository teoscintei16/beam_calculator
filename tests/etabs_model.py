"""Un ETABS simulat cu selecția de afișare și combinații compuse, și un etaj cu trei deschideri."""

from __future__ import annotations

from types import SimpleNamespace

from beam_calculator.etabs.lanturi import ModelLanturi
from tests.etabs_simulat import Model, SapSimulat
from tests.test_continuitate_lanturi import Builder

LINIARA, INFASURATOARE = 0, 1
CAZ, COMBINATIE = 0, 1
# înfășurătoarea ENVE conține S1 și, prin SUB, S2; S3 rămâne afară
COMPONENTE = {"ENVE": [(COMBINATIE, "S1", 1.0), (COMBINATIE, "SUB", 1.0)], "SUB": [(COMBINATIE, "S2", 1.0)],
              "S1": [(CAZ, "EX", 1.0)], "S2": [(CAZ, "EX", 1.0)], "S3": [(CAZ, "EX", 1.0)], "GS": [(CAZ, "DEAD", 1.0)],
              "ULS": [(CAZ, "DEAD", 1.35)]}
TIPURI = {c: INFASURATOARE if c in ("ENVE", "SUB") else LINIARA for c in COMPONENTE}


class SapComplet(SapSimulat):
    """ETABS 22: selectarea pentru ieșire se adaugă și la afișare, iar lista afișată e completată cu nume goale."""

    def __init__(self, model: Model | None = None, blocat: bool = True):
        super().__init__(model or Model(combinatii=dict(TIPURI)))
        self.blocat = blocat
        self.afisate = {"cazuri": ["DEAD"], "combinatii": []}
        self.selectari: list[str] = []
        self.RespCombo.GetCaseList = self._componente
        self.LoadCases.GetTypeOAPI = lambda c: [4 if c == "EX" else 1, 0, 0]
        self.LoadCases.StaticLinear = SimpleNamespace(GetLoads=lambda c: [0, [], [], [], 0])
        self.DatabaseTables = SimpleNamespace(
            GetLoadCasesSelectedForDisplay=lambda: self._afisate("cazuri"),
            GetLoadCombinationsSelectedForDisplay=lambda: self._afisate("combinatii"),
            SetLoadCasesSelectedForDisplay=lambda x: self._afiseaza("cazuri", x),
            SetLoadCombinationsSelectedForDisplay=lambda x: self._afiseaza("combinatii", x))
        self.Results.Setup.SetComboSelectedForOutput = self._selecteaza

    def GetModelIsLocked(self):
        return self.blocat

    def stare(self) -> tuple:
        return (self.unitati, dict(self.selectie_combo), dict(self.selectie_caz), self.optiune_multi,
                {k: list(v) for k, v in self.afisate.items()})

    def _componente(self, nume):
        c = COMPONENTE[nume]
        return [len(c), [x[0] for x in c], [x[1] for x in c], [x[2] for x in c], 0]

    def _afisate(self, fel):
        nume = self.afisate[fel]
        return [len(nume), (*nume, "", ""), 0 if nume else 1]

    def _afiseaza(self, fel, nume):
        self.afisate[fel] = list(nume)
        return 0

    def _selecteaza(self, nume, valoare=True):
        self.selectari.append(nume)
        if nume not in self.afisate["combinatii"]:
            self.afisate["combinatii"].append(nume)
        self.selectie_combo[nume] = valoare
        return 0

    def _frame_force(self, nume, tip, *rest):
        """S1, S2, S3 dau valori constante; restul, ca la ETABS-ul simulat."""
        r = super()._frame_force(nume, tip, *rest)
        for c, m3 in (("S1", 100.0), ("S2", -200.0), ("S3", 700.0)):
            if self.selectie_combo.get(c):
                for s in sorted(self.m.enve):
                    for col, v in zip(r[1:-1], (nume, s, f"{nume}-1", 0.0, c, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, m3)):
                        col.append(v)
                    r[0] += 1
        return r


def etaj_trei_deschideri() -> tuple[ModelLanturi, list[str], SapComplet]:
    """Stâlpi la x = 0, 4.95, 9.9, 14.85; trei bare continue pe X, pe etajul S1."""
    b = Builder()
    x = [4.95 * i for i in range(4)]
    for xi in x:
        b.column(xi, 0)
    bare = [b.beam((x[i], 0, 3), (x[i + 1], 0, 3)) for i in range(3)]
    alte = [(n, f"B{n}", "S1", 2) for n in bare[1:]]
    sap = SapComplet(Model(nume=bare[0], etaj="S1", combinatii=dict(TIPURI), alte_frame=alte))
    return ModelLanturi(b.finish(), fisier=sap.GetModelFilename()), bare, sap
