"""Înregistrarea și reluarea apelurilor COM către ETABS.

`Inregistrator` se pune între program și `SapModel`-ul real: transmite fiecare apel și îl notează
(calea metodei, argumentele, unitățile curente, selecția de ieșire) împreună cu răspunsul.
`SapReluat` răspunde din jurnal, fără ETABS: testele rulează codul real de import pe date reale.

Starea care se schimbă prin API (unitățile, selecția combinațiilor / cazurilor pentru ieșire, opțiunea
pentru combinațiile cu mai multe valori) e emulată la reluare, nu citită din jurnal. Un apel care nu e
în jurnal ridică `ApelNeinregistrat`: codul programului cere altceva decât la captură, iar instantaneul
trebuie refăcut cu ETABS deschis (vezi tests/captura_etabs.py).
"""

from __future__ import annotations

import json
from typing import Any

# metodele care schimbă starea emulată (nu se înregistrează ca răspunsuri)
_STARE = {
    "SetPresentUnits", "GetPresentUnits",
    "Results.Setup.DeselectAllCasesAndCombosForOutput",
    "Results.Setup.SetComboSelectedForOutput", "Results.Setup.SetCaseSelectedForOutput",
    "Results.Setup.GetComboSelectedForOutput", "Results.Setup.GetCaseSelectedForOutput",
    "Results.Setup.SetOptionMultiValuedCombo", "Results.Setup.GetOptionMultiValuedCombo",
    "DatabaseTables.GetLoadCasesSelectedForDisplay", "DatabaseTables.SetLoadCasesSelectedForDisplay",
    "DatabaseTables.GetLoadCombinationsSelectedForDisplay", "DatabaseTables.SetLoadCombinationsSelectedForDisplay",
}


# apelurile care întorc lungimi sau forțe: răspunsul depinde de unitățile curente. Celelalte (nume, etichete,
# tipuri, liste) se reiau indiferent de unități. Un apel dependent făcut cu alte unități decât la captură nu se
# găsește în jurnal – așa se prinde o citire făcută fără `conexiune.unitati`.
_DEPINDE_DE_UNITATI = ("Results.", "DatabaseTables.", "PointObj.GetCoordCartesian", "PropFrame.GetRectangle",
                       "PropFrame.GetCircle", "PropArea.GetWall", "FrameObj.GetEndLengthOffset",
                       "FrameObj.GetOutputStations", "LoadCases.StaticLinear.GetLoads")


def depinde_de_unitati(cale: str) -> bool:
    return cale.startswith(_DEPINDE_DE_UNITATI)


class ApelNeinregistrat(AssertionError):
    pass


def _simplu(v: Any) -> Any:
    """Răspunsul COM în tipuri JSON (tuplurile devin liste)."""
    if isinstance(v, (list, tuple)):
        return [_simplu(x) for x in v]
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    raise TypeError(f"valoare COM neserializabilă: {type(v).__name__}")


def _cheie_arg(args: tuple) -> str:
    return json.dumps(_simplu(list(args)), ensure_ascii=False)


class _Stare:
    """Unitățile și selecția de ieșire, în aceeași formă la captură și la reluare."""

    def __init__(self, unitati: int, combo: dict[str, bool], caz: dict[str, bool], multi: list):
        self.unitati = unitati
        self.combo = dict(combo)
        self.caz = dict(caz)
        self.multi = list(multi)
        self.afisate: dict[str, list[str]] = {}  # selecția tabelelor nu schimbă răspunsurile citite prin Results

    def cheie(self, cale: str) -> str:
        if cale.startswith("Results.") :
            sel = sorted(k for k, v in self.combo.items() if v) + ["|"] + sorted(k for k, v in self.caz.items() if v)
            return f"{self.unitati}|{','.join(sel)}"
        return str(self.unitati)

    def aplica(self, cale: str, args: tuple):
        """Emulează un apel de stare; întoarce răspunsul în stilul comtypes."""
        nume = cale.rsplit(".", 1)[-1]
        if cale.startswith("DatabaseTables."):
            ce = nume[3:]
            if nume.startswith("Set"):
                self.afisate[ce] = list(args[0])
                return 0
            return [len(self.afisate.get(ce, [])), list(self.afisate.get(ce, [])), 0]
        if nume == "GetPresentUnits":
            return self.unitati
        if nume == "SetPresentUnits":
            self.unitati = int(args[0])
            return 0
        if nume == "DeselectAllCasesAndCombosForOutput":
            self.combo = dict.fromkeys(self.combo, False)
            self.caz = dict.fromkeys(self.caz, False)
            return 0
        if nume in ("SetComboSelectedForOutput", "SetCaseSelectedForOutput"):
            tinta = self.combo if "Combo" in nume else self.caz
            if args[0] not in tinta:
                return 1
            tinta[args[0]] = bool(args[1]) if len(args) > 1 else True
            return 0
        if nume in ("GetComboSelectedForOutput", "GetCaseSelectedForOutput"):
            tinta = self.combo if "Combo" in nume else self.caz
            return [tinta.get(args[0], False), 0] if args[0] in tinta else [False, 1]
        if nume == "GetOptionMultiValuedCombo":
            return list(self.multi)
        if nume == "SetOptionMultiValuedCombo":
            if self.multi[-1] != 0:
                return 1
            self.multi = [int(args[0]), 0]
            return 0
        raise KeyError(cale)


def stare_initiala(sap) -> _Stare:
    """Citește starea reală din ETABS (fără s-o schimbe)."""
    setup = sap.Results.Setup
    combo = {c: bool(setup.GetComboSelectedForOutput(c)[0]) for c in sap.RespCombo.GetNameList()[1]}
    caz = {c: bool(setup.GetCaseSelectedForOutput(c)[0]) for c in sap.LoadCases.GetNameList()[1]}
    return _Stare(int(sap.GetPresentUnits()), combo, caz, _simplu(setup.GetOptionMultiValuedCombo()))


class _Nod:
    def __init__(self, obiect, cale: str, inreg: "Inregistrator"):
        self._obiect, self._cale, self._inreg = obiect, cale, inreg

    def __getattr__(self, nume):
        if nume.startswith("__"):
            raise AttributeError(nume)
        cale = f"{self._cale}.{nume}" if self._cale else nume
        return _Nod(getattr(self._obiect, nume), cale, self._inreg)

    def __call__(self, *args):
        rezultat = self._obiect(*args)
        self._inreg.noteaza(self._cale, args, rezultat)
        return rezultat


class Inregistrator(_Nod):
    """Proxy peste un SapModel real; după rulare, `jurnal()` dă datele de salvat."""

    def __init__(self, sap):
        self._stare = stare_initiala(sap)
        self._initial = _Stare(self._stare.unitati, self._stare.combo, self._stare.caz, self._stare.multi)
        self._raspunsuri: dict[str, dict[str, Any]] = {}
        super().__init__(sap, "", self)

    def noteaza(self, cale: str, args: tuple, rezultat):
        if cale in _STARE:
            if not cale.rsplit(".", 1)[-1].startswith("Get"):
                self._stare.aplica(cale, args)
            return
        cheie = f"{self._stare.cheie(cale)}|{_cheie_arg(args)}"
        self._raspunsuri.setdefault(cale, {})[cheie] = _simplu(rezultat)

    def jurnal(self) -> dict:
        i = self._initial
        return {"stare_initiala": {"unitati": i.unitati, "combo": i.combo, "caz": i.caz, "multi": i.multi},
                "raspunsuri": self._raspunsuri}


class _NodReluat:
    def __init__(self, cale: str, sap: "SapReluat"):
        self._cale, self._sap = cale, sap

    def __getattr__(self, nume):
        if nume.startswith("__"):
            raise AttributeError(nume)
        return _NodReluat(f"{self._cale}.{nume}" if self._cale else nume, self._sap)

    def __call__(self, *args):
        return self._sap.raspunde(self._cale, args)


class SapReluat(_NodReluat):
    """SapModel care răspunde dintr-un jurnal; numără apelurile ca testele să vadă ce s-a cerut."""

    def __init__(self, jurnal: dict):
        s = jurnal["stare_initiala"]
        self.stare = _Stare(s["unitati"], s["combo"], s["caz"], s["multi"])
        self._raspunsuri = jurnal["raspunsuri"]
        self.apeluri: list[str] = []
        super().__init__("", self)

    def raspunde(self, cale: str, args: tuple):
        self.apeluri.append(cale)
        if cale in _STARE:
            return self.stare.aplica(cale, args)
        argumente = _cheie_arg(args)
        cheie = f"{self.stare.cheie(cale)}|{argumente}"
        raspunsuri = self._raspunsuri.get(cale, {})
        if cheie in raspunsuri:
            return raspunsuri[cheie]
        if not depinde_de_unitati(cale):
            for k, v in raspunsuri.items():
                if k.split("|", 1)[1] == argumente:
                    return v
        try:
            raise KeyError(cheie)
        except KeyError:
            raise ApelNeinregistrat(
                f"Apelul {cale}{_cheie_arg(args)} (unități {self.stare.unitati}) nu e în instantaneu. "
                "Refă captura cu ETABS deschis: python tests/captura_etabs.py") from None
