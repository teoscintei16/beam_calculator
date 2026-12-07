"""Citiri elementare din ETABS, câte o funcție pe sursă de date.

Toate funcțiile primesc `sap` (SapModel) și se apelează cu unitățile setate
la kN, m (vezi `conexiune.unitati`). Întorc date Python simple, fără obiecte COM.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from dataclasses import dataclass

from .conexiune import EtabsError, ok
from .xml import ModelXml

# enumerări ETABS
ORIENTARE_GRINDA = 2  # eFrameDesignOrientation.Beam
SECTIUNE_DREPTUNGHIULARA = 8  # eFramePropType.Rectangular
COMBINATIE_INFASURATOARE = 1  # RespCombo.GetTypeCombo: 1 = Envelope
OBIECT = 0  # eItemTypeElm.ObjectElm
ENVELOPES = 1  # SetOptionMultiValuedCombo: 1 = envelopes (în ETABS 22 metoda întoarce cod 1 – nesuportată)
PAS_INFASURATOARE = ("Max", "Min")
EC2_2004 = "Eurocode 2-2004"
EC2_FRAMING_TYPE = 1  # GetOverwrite item 1 = Framing type
EC2_DC = {1: "DCH", 2: "DCM", 3: "DCL"}  # 0 = Program Determined, 4 = Secondary


@dataclass(frozen=True)
class ObiectFrame:
    nume: str  # numele unic ETABS
    sectiune: str
    punct_i: tuple[float, float, float]  # m
    punct_j: tuple[float, float, float]  # m
    orientare: int

    @property
    def lungime(self) -> float:
        """Distanța între nodurile I și J, m."""
        return math.dist(self.punct_i, self.punct_j)


@dataclass(frozen=True)
class SectiuneDreptunghiulara:
    nume: str
    material: str
    b: float  # m (T2)
    h: float  # m (T3)


@dataclass(frozen=True)
class RandEfort:
    statie: float  # m, de la capătul I al obiectului
    caz: str
    tip_pas: str  # "Max" / "Min" la înfășurători, "Single Value" altfel
    V2: float  # kN
    M3: float  # kNm
    element: str = ""  # elementul de analiză (obiectul e împărțit la grinzile secundare)
    statie_element: float = 0.0  # m, de la începutul elementului
    obiect: str = ""


def nume_din_eticheta(sap, eticheta: str, etaj: str) -> str:
    if isinstance(sap, ModelXml):
        for et, nume in sap.etichete_grinzi(etaj):
            if et == eticheta:
                return nume
        raise EtabsError(f"Nu există grinda „{eticheta}” la etajul „{etaj}” în XML.")
    try:
        return ok(sap.FrameObj.GetNameFromLabel(eticheta, etaj), "GetNameFromLabel")[0]
    except EtabsError:
        raise EtabsError(f"Nu există grinda „{eticheta}” la etajul „{etaj}”.") from None


def obiect_frame(sap, nume: str) -> ObiectFrame:
    if isinstance(sap, ModelXml):
        tip, _, s, i, j = sap.geometrie(nume)
        return ObiectFrame(nume, s, i, j, ORIENTARE_GRINDA if tip == "Beam" else 0)
    sectiune = ok(sap.FrameObj.GetSection(nume), f"GetSection({nume})")[0]
    p1, p2 = ok(sap.FrameObj.GetPoints(nume, "", ""), f"GetPoints({nume})")[:2]
    c1 = tuple(ok(sap.PointObj.GetCoordCartesian(p1, 0, 0, 0), f"GetCoordCartesian({p1})")[:3])
    c2 = tuple(ok(sap.PointObj.GetCoordCartesian(p2, 0, 0, 0), f"GetCoordCartesian({p2})")[:3])
    orientare = ok(sap.FrameObj.GetDesignOrientation(nume), f"GetDesignOrientation({nume})")[0]
    return ObiectFrame(nume, sectiune, c1, c2, int(orientare))


def sectiune_dreptunghiulara(sap, sectiune: str) -> SectiuneDreptunghiulara:
    if isinstance(sap, ModelXml):
        if sectiune not in sap.sectiuni:
            raise EtabsError(f"XML: secțiunea „{sectiune}” nu apare în tabelul secțiunilor dreptunghiulare.")
        s = sap.sectiuni[sectiune]
        return SectiuneDreptunghiulara(sectiune, s["Material"], float(s["Width"]) * sap.l, float(s["Depth"]) * sap.l)
    tip = ok(sap.PropFrame.GetTypeOAPI(sectiune), f"GetTypeOAPI({sectiune})")[0]
    if int(tip) != SECTIUNE_DREPTUNGHIULARA:
        raise EtabsError(
            f"Secțiunea „{sectiune}” nu este dreptunghiulară (tip ETABS {tip}); "
            "algoritmul tratează doar secțiuni dreptunghiulare."
        )
    v = ok(sap.PropFrame.GetRectangle(sectiune), f"GetRectangle({sectiune})")
    # [FileName, MatProp, T3, T2, Color, Notes, GUID]
    return SectiuneDreptunghiulara(sectiune, v[1], b=float(v[3]), h=float(v[2]))


def zone_rigide(sap, nume: str) -> tuple[float, float]:
    """Lungimile zonelor rigide (end offset) la I și J, m – automate sau impuse."""
    if isinstance(sap, ModelXml):
        if nume not in sap.offseturi:
            raise EtabsError(f"XML: lipsesc zonele de capăt pentru obiectul {nume}. Exportă End Length Offsets.")
        r = sap.offseturi[nume]
        return float(r["Offset I"]) * sap.l, float(r["Offset J"]) * sap.l
    v = ok(sap.FrameObj.GetEndLengthOffset(nume), f"GetEndLengthOffset({nume})")
    # [AutoOffset, Length1, Length2, RZ]
    return float(v[1]), float(v[2])


def clasa_ductilitate_ec2(sap, nume: str) -> tuple[str | None, str]:
    """(DC sau None, explicație). DC se citește doar dacă codul de proiectare este EC2-2004
    și grinda are tipul de cadru setat explicit (DCH / DCM / DCL)."""
    if isinstance(sap, ModelXml):
        return None, "tipul de cadru EC2 nu este citit din exportul XML"
    try:
        cod = ok(sap.DesignConcrete.GetCode(), "DesignConcrete.GetCode")[0]
    except EtabsError:
        return None, "codul de proiectare la beton nu a putut fi citit"
    if cod != EC2_2004:
        return None, f"codul de proiectare la beton este „{cod}”, nu „{EC2_2004}”"
    try:
        valoare, _ = ok(
            sap.DesignConcrete.Eurocode_2_2004.GetOverwrite(nume, EC2_FRAMING_TYPE),
            "Eurocode_2_2004.GetOverwrite",
        )[:2]
    except EtabsError:
        return None, "tipul de cadru (Framing Type) nu a putut fi citit"
    dc = EC2_DC.get(int(valoare))
    if dc is None:
        motiv = {0: "Program Determined", 4: "Secondary"}.get(int(valoare), f"valoarea {valoare}")
        return None, f"tipul de cadru din ETABS este „{motiv}”"
    return dc, f"Framing Type = {dc} (EC2 overwrite)"


def etaje(sap) -> list[str]:
    """Etajele, în ordinea din ETABS (de sus în jos)."""
    return sap.etaje() if isinstance(sap, ModelXml) else list(ok(sap.Story.GetNameList(), "Story.GetNameList")[1])


def etichete_grinzi(sap, etaj: str) -> list[tuple[str, str]]:
    """(etichetă, nume) pentru obiectele frame de pe `etaj` care sunt grinzi."""
    if isinstance(sap, ModelXml):
        return sap.etichete_grinzi(etaj)
    _, nume, etichete, etaje_ = ok(sap.FrameObj.GetLabelNameList(), "FrameObj.GetLabelNameList")[:4]
    return [
        (e, n) for n, e, s in zip(nume, etichete, etaje_)
        if s == etaj and ok(sap.FrameObj.GetDesignOrientation(n))[0] == ORIENTARE_GRINDA
    ]


def combinatii(sap) -> list[str]:
    if isinstance(sap, ModelXml):
        return list(sap.cazuri)
    return list(ok(sap.RespCombo.GetNameList(), "RespCombo.GetNameList")[1])


SEPARATOR = ";"  # mai multe combinații: înfășurătoarea se face în program (max / min pe fiecare stație)
QUAKE = 5  # eLoadPatternType.Quake
RESPONSE_SPECTRUM = 4  # eLoadCaseType.ResponseSpectrum


def lista_combinatii(text: str) -> list[str]:
    """„A; B; C” → ["A", "B", "C"]; un singur nume → [nume]."""
    return [c.strip() for c in str(text or "").split(SEPARATOR) if c.strip()]


def combinatii_seismice(sap) -> list[str]:
    """Combinațiile simple (nu înfășurători) care conțin acțiunea seismică: un caz de tip spectru de răspuns sau
    un caz static cu o încărcare de tip Quake (direct sau printr-o altă combinație)."""
    tipuri_caz: dict[str, bool] = {}

    def caz_seismic(caz: str) -> bool:
        if caz not in tipuri_caz:
            seismic = False
            try:
                tip = sap.LoadCases.GetTypeOAPI(caz)
                if tip[-1] == 0 and int(tip[0]) == RESPONSE_SPECTRUM:
                    seismic = True
                else:
                    r = sap.LoadCases.StaticLinear.GetLoads(caz)
                    if r[-1] == 0:
                        seismic = any(int(sap.LoadPatterns.GetLoadType(p)[0]) == QUAKE
                                      for t, p in zip(r[1], r[2]) if str(t) == "Load")
            except Exception:  # alt tip de caz (neliniar, modal…): nu e seismic aici
                seismic = False
            tipuri_caz[caz] = seismic
        return tipuri_caz[caz]

    toate = combinatii(sap)
    cache: dict[str, bool] = {}

    def combo_seismic(nume: str, adancime: int = 0) -> bool:
        if nume in cache or adancime > 5:
            return cache.get(nume, False)
        r = sap.RespCombo.GetCaseList(nume)
        seismic = False
        if r[-1] == 0:
            for tip, c in zip(r[1], r[2]):
                if (int(tip) == 1 and combo_seismic(str(c), adancime + 1)) or (int(tip) == 0 and caz_seismic(str(c))):
                    seismic = True
                    break
        cache[nume] = seismic
        return seismic

    return [c for c in toate if tip_combinatie(sap, c) != COMBINATIE_INFASURATOARE and combo_seismic(c)]


def tip_combinatie(sap, nume: str) -> int:
    if isinstance(sap, ModelXml):
        return COMBINATIE_INFASURATOARE if sap.cazuri.get(nume, "").lower() == "envelope" else 0
    return int(ok(sap.RespCombo.GetTypeCombo(nume), f"GetTypeCombo({nume})")[0])


def detalii_combinatii(sap, nume_combinatii: list[str]) -> list[dict]:
    if isinstance(sap, ModelXml):
        return [{"nume": nume, "tip_etabs": tip_combinatie(sap, nume), "componente": [
            {"nume": r["Load Name"], "tip": "combinatie" if r["Load Name"] in sap.cazuri else "caz",
             "factor": float(r["SF"])}
            for r in sap.tabele["Load Combination Definitions"]
            if r.get("Name") == nume and r.get("Load Name") and r.get("SF")
        ]} for nume in nume_combinatii]
    detalii = []
    citeste_componente = getattr(sap.RespCombo, "GetCaseList", None)
    for nume in nume_combinatii:
        componente = None
        if citeste_componente is not None:
            rezultat = citeste_componente(nume)
            if rezultat[-1] == 0:
                componente = [
                    {"nume": str(nume_componenta), "tip": "combinatie" if int(tip) == 1 else "caz",
                     "factor": float(factor)}
                    for tip, nume_componenta, factor in zip(rezultat[1], rezultat[2], rezultat[3])
                ]
        detalii.append({"nume": nume, "tip_etabs": tip_combinatie(sap, nume), "componente": componente})
    return detalii


@contextmanager
def selectie_iesire(sap, combinatie: str):
    """Selectează combinația cerută pentru ieșirea API și restaurează la final selecția anterioară.

    Opțiunea MultiValuedCombo (înfășurători ca Max/Min) e setată doar dacă versiunea ETABS o
    suportă: ETABS 22 întoarce cod 1 la Get/Set, dar dă oricum rândurile Max/Min."""
    setup = sap.Results.Setup
    combo_sel = {c: bool(ok(setup.GetComboSelectedForOutput(c))[0]) for c in combinatii(sap)}
    cazuri = list(ok(sap.LoadCases.GetNameList(), "LoadCases.GetNameList")[1])
    caz_sel = {c: bool(ok(setup.GetCaseSelectedForOutput(c))[0]) for c in cazuri}
    r = setup.GetOptionMultiValuedCombo()
    optiune = r[0] if r[-1] == 0 else None
    try:
        ok(setup.DeselectAllCasesAndCombosForOutput(), "DeselectAllCasesAndCombosForOutput")
        nume = combinatie.strip()
        ok(setup.SetComboSelectedForOutput(nume, True), f"SetComboSelectedForOutput({nume})")
        if optiune is not None:
            setup.SetOptionMultiValuedCombo(ENVELOPES)
        yield
    finally:
        setup.DeselectAllCasesAndCombosForOutput()
        for c, sel in combo_sel.items():
            if sel:
                setup.SetComboSelectedForOutput(c, True)
        for c, sel in caz_sel.items():
            if sel:
                setup.SetCaseSelectedForOutput(c, True)
        if optiune is not None:
            setup.SetOptionMultiValuedCombo(optiune)


def eforturi_frame(sap, nume: str, combinatie: str) -> list[RandEfort]:
    """Eforturile V2 și M3 pe stațiile obiectului `nume`, pentru o combinație."""
    if isinstance(sap, ModelXml):
        return sap.eforturi_frame(nume, combinatie)
    with selectie_iesire(sap, combinatie):
        r = ok(
            sap.Results.FrameForce(nume, OBIECT, 0, [], [], [], [], [], [], [], [], [], [], [], [], []),
            f"FrameForce({nume}, {combinatie})",
        )
    # [NumberResults, Obj, ObjSta, Elm, ElmSta, LoadCase, StepType, StepNum, P, V2, V3, T, M2, M3]
    n, obj_sta, elm, elm_sta, caz, tip_pas, V2, M3 = r[0], r[2], r[3], r[4], r[5], r[6], r[9], r[13]
    if not n:
        raise EtabsError(
            f"ETABS nu are rezultate pentru grinda {nume} în combinația „{combinatie}”. "
            "Analiza a fost rulată?"
        )
    return [
        RandEfort(float(obj_sta[i]), str(caz[i]), str(tip_pas[i] or ""), float(V2[i]), float(M3[i]),
                  str(elm[i]), float(elm_sta[i]), nume)
        for i in range(n)
    ]
