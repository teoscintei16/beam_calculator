"""Citirea eforturilor într-o singură sesiune: starea ETABS se salvează și se restaurează o dată, iar combinațiile
se selectează o dată fiecare, nu la fiecare bară.

    with CititorEforturi(sap) as cititor:
        cititor.preincarca(bare, ["ENVE", "GS"], progres)     # opțional, cu progres și oprire
        randuri = cititor.eforturi("125", "ENVE")             # din memorie, dacă s-a citit deja

Unitățile se citesc la intrare, selecțiile înaintea primei schimbări. La ieșire (și la eroare) ETABS are exact
unitățile, selecția de ieșire și selecția de afișare dinainte.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from . import citire
from .citire import RandEfort
from .conexiune import KN_M_C, EtabsError, ok
from .xml import ModelXml


@dataclass(frozen=True)
class StareIesire:
    """Ce schimbă citirea eforturilor în ETABS. Selectarea unei combinații pentru ieșire o adaugă și în selecția de
    afișare a tabelelor, deci se salvează amândouă; `None` = versiunea ETABS nu are apelul."""

    combinatii: tuple[str, ...]
    cazuri: tuple[str, ...]
    multi: int | None  # opțiunea MultiValuedCombo (ETABS 22 întoarce cod 1: nesuportată)
    cazuri_afisate: tuple[str, ...] | None
    combinatii_afisate: tuple[str, ...] | None

    @classmethod
    def citeste(cls, sap) -> "StareIesire":
        setup = sap.Results.Setup
        cazuri = list(ok(sap.LoadCases.GetNameList(), "LoadCases.GetNameList")[1])
        multi = setup.GetOptionMultiValuedCombo()
        return cls(
            combinatii=tuple(c for c in citire.combinatii(sap) if ok(setup.GetComboSelectedForOutput(c))[0]),
            cazuri=tuple(c for c in cazuri if ok(setup.GetCaseSelectedForOutput(c))[0]),
            multi=multi[0] if multi[-1] == 0 else None,
            cazuri_afisate=_afisate(sap, "GetLoadCasesSelectedForDisplay"),
            combinatii_afisate=_afisate(sap, "GetLoadCombinationsSelectedForDisplay"))

    def restaureaza(self, sap) -> None:
        setup = sap.Results.Setup
        try:
            setup.DeselectAllCasesAndCombosForOutput()
            for c in self.combinatii:
                setup.SetComboSelectedForOutput(c, True)
            for c in self.cazuri:
                setup.SetCaseSelectedForOutput(c, True)
            if self.multi is not None:
                setup.SetOptionMultiValuedCombo(self.multi)
        finally:  # după selecția de ieșire, care o modifică pe cea de afișare
            if self.cazuri_afisate is not None:
                sap.DatabaseTables.SetLoadCasesSelectedForDisplay(list(self.cazuri_afisate))
            if self.combinatii_afisate is not None:
                sap.DatabaseTables.SetLoadCombinationsSelectedForDisplay(list(self.combinatii_afisate))


def _afisate(sap, metoda: str) -> tuple[str, ...] | None:
    """Selecția de afișare. ETABS 22 completează lista cu nume goale până la numărul total și întoarce cod 1 când nu
    e nimic selectat, deci codul nu spune nimic; se păstrează numele nevide."""
    try:
        r = getattr(sap.DatabaseTables, metoda)()
        return tuple(str(x) for x in (r[1] or ()) if x)
    except Exception:  # noqa: BLE001 – versiune sau dublură de test fără apel: nu e nimic de restaurat
        return None


class CititorEforturi:
    """Sesiune de citire (context manager). Rezultatele rămân în memorie cât trăiește obiectul."""

    def __init__(self, sap):
        self.sap = sap
        self._xml = isinstance(sap, ModelXml)
        self._memorie: dict[tuple[str, str], list[RandEfort]] = {}
        self._deschis = False
        self._stare: StareIesire | None = None  # selecțiile se citesc abia înaintea primei schimbări a lor
        self._unitati = None
        self._selectata: str | None = None

    def __enter__(self) -> "CititorEforturi":
        if not self._xml:  # la intrare, nu la prima citire: un bloc interior poate schimba între timp unitățile
            self._unitati = self.sap.GetPresentUnits()
        self._deschis = True
        return self

    def __exit__(self, *_) -> None:
        stare, self._stare, self._selectata, self._deschis = self._stare, None, None, False
        if stare is not None:
            try:
                stare.restaureaza(self.sap)
            finally:
                self.sap.SetPresentUnits(self._unitati)

    def eforturi(self, nume: str, combinatie: str) -> list[RandEfort]:
        """V2 și M3 pe stațiile barei; pentru „A; B; C”, rândurile tuturor combinațiilor (înfășurătoarea o face
        cine le folosește, pe stații)."""
        combinatii = citire.lista_combinatii(combinatie)
        if len(combinatii) == 1:
            return self._una(nume, combinatii[0])
        return [r for c in combinatii for r in self._una(nume, c)]

    def preincarca(self, bare: Iterable[str], combinatii: Iterable[str],
                   progres: Callable[[int, int, str], object] | None = None) -> bool:
        """Citește din timp eforturile barelor, combinație cu combinație (fiecare selectată o singură dată).

        `progres(k, n, text)` întoarce False ca să oprească; atunci și rezultatul e False. O bară fără rezultate se
        sare: eroarea apare la `eforturi`, pentru grinda ei."""
        bare = list(dict.fromkeys(bare))
        nume = list(dict.fromkeys(c for x in combinatii for c in citire.lista_combinatii(x)))
        n = len(bare) * len(nume)
        for i, c in enumerate(nume):
            for j, bara in enumerate(bare):
                if progres is not None and progres(i * len(bare) + j, n, f"eforturi din {c}") is False:
                    return False
                try:
                    self._una(bara, c)
                except EtabsError:
                    continue
        return progres is None or progres(n, n, "eforturi citite") is not False

    def _una(self, nume: str, combinatie: str) -> list[RandEfort]:
        cheie = (nume, combinatie)
        if cheie not in self._memorie:
            self._memorie[cheie] = (self.sap.eforturi_frame(nume, combinatie) if self._xml
                                    else self._citeste(nume, combinatie))
        return self._memorie[cheie]

    def _citeste(self, nume: str, combinatie: str) -> list[RandEfort]:
        if self._selectata != combinatie:
            self.selecteaza(combinatie)
        ok(self.sap.SetPresentUnits(KN_M_C), "SetPresentUnits")
        r = ok(self.sap.Results.FrameForce(nume, citire.OBIECT, 0, [], [], [], [], [], [], [], [], [], [], [], [], []),
               f"FrameForce({nume}, {combinatie})")
        return _randuri(r, nume, combinatie)

    def selecteaza(self, combinatie: str) -> None:
        """Combinația dată devine singura selectată pentru ieșire, până la următoarea sau până la ieșirea din sesiune."""
        if not self._deschis:
            raise RuntimeError("CititorEforturi se folosește cu `with`.")
        if self._stare is None:
            self._stare = StareIesire.citeste(self.sap)
        setup = self.sap.Results.Setup
        self._selectata = None  # până reușește
        ok(setup.DeselectAllCasesAndCombosForOutput(), "DeselectAllCasesAndCombosForOutput")
        ok(setup.SetComboSelectedForOutput(combinatie, True), f"SetComboSelectedForOutput({combinatie})")
        if self._stare.multi is not None:
            setup.SetOptionMultiValuedCombo(citire.ENVELOPES)
        self._selectata = combinatie


def _randuri(r: list, nume: str, combinatie: str) -> list[RandEfort]:
    # [NumberResults, Obj, ObjSta, Elm, ElmSta, LoadCase, StepType, StepNum, P, V2, V3, T, M2, M3]
    n, obj_sta, elm, elm_sta, caz, tip_pas, V2, M3 = r[0], r[2], r[3], r[4], r[5], r[6], r[9], r[13]
    if not n:
        raise EtabsError(f"ETABS nu are rezultate pentru grinda {nume} în combinația „{combinatie}”. "
                         "Analiza a fost rulată?")
    return [RandEfort(float(obj_sta[i]), str(caz[i]), str(tip_pas[i] or ""), float(V2[i]), float(M3[i]),
                      str(elm[i]), float(elm_sta[i]), nume)
            for i in range(n)]


@contextmanager
def sesiune(sap, cititor: CititorEforturi | None = None) -> Iterator[CititorEforturi]:
    """Sesiunea primită de la apelant sau una nouă, numai pentru blocul acesta."""
    if cititor is not None:
        yield cititor
    else:
        with CititorEforturi(sap) as propriu:
            yield propriu
