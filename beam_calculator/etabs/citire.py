"""Citiri elementare din ETABS, câte o funcție pe sursă de date.

Toate funcțiile primesc `sap` (SapModel) și se apelează cu unitățile setate
la kN, m (vezi `conexiune.unitati`). Întorc date Python simple, fără obiecte COM.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from dataclasses import dataclass

from .conexiune import EtabsError, ok

# enumerări ETABS
ORIENTARE_GRINDA = 2  # eFrameDesignOrientation.Beam
SECTIUNE_DREPTUNGHIULARA = 8  # eFramePropType.Rectangular
MATERIAL_BETON = 2  # eMatType.Concrete
COMBINATIE_INFASURATOARE = 1  # RespCombo.GetTypeCombo: 1 = Envelope
OBIECT = 0  # eItemTypeElm.ObjectElm
ENVELOPES = 1  # SetOptionMultiValuedCombo: 1 = envelopes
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
class ArmareSectiuneEtabs:
    material_long: str
    material_etrieri: str
    acoperire_sus: float  # m, până la centrul de greutate al armăturii
    acoperire_jos: float  # m


@dataclass(frozen=True)
class RandEfort:
    statie: float  # m, de la capătul I al obiectului
    caz: str
    tip_pas: str  # "Max" / "Min" la înfășurători, gol altfel
    V2: float  # kN
    M3: float  # kNm


def nume_din_eticheta(sap, eticheta: str, etaj: str) -> str:
    try:
        return ok(sap.FrameObj.GetNameFromLabel(eticheta, etaj), "GetNameFromLabel")[0]
    except EtabsError:
        raise EtabsError(f"Nu există grinda „{eticheta}” la etajul „{etaj}”.") from None


def obiect_frame(sap, nume: str) -> ObiectFrame:
    sectiune = ok(sap.FrameObj.GetSection(nume), f"GetSection({nume})")[0]
    p1, p2 = ok(sap.FrameObj.GetPoints(nume, "", ""), f"GetPoints({nume})")[:2]
    c1 = tuple(ok(sap.PointObj.GetCoordCartesian(p1, 0, 0, 0), f"GetCoordCartesian({p1})")[:3])
    c2 = tuple(ok(sap.PointObj.GetCoordCartesian(p2, 0, 0, 0), f"GetCoordCartesian({p2})")[:3])
    orientare = ok(sap.FrameObj.GetDesignOrientation(nume), f"GetDesignOrientation({nume})")[0]
    return ObiectFrame(nume, sectiune, c1, c2, int(orientare))


def sectiune_dreptunghiulara(sap, sectiune: str) -> SectiuneDreptunghiulara:
    tip = ok(sap.PropFrame.GetTypeOAPI(sectiune), f"GetTypeOAPI({sectiune})")[0]
    if int(tip) != SECTIUNE_DREPTUNGHIULARA:
        raise EtabsError(
            f"Secțiunea „{sectiune}” nu este dreptunghiulară (tip ETABS {tip}); "
            "algoritmul tratează doar secțiuni dreptunghiulare."
        )
    v = ok(sap.PropFrame.GetRectangle(sectiune), f"GetRectangle({sectiune})")
    # [FileName, MatProp, T3, T2, Color, Notes, GUID]
    return SectiuneDreptunghiulara(sectiune, v[1], b=float(v[3]), h=float(v[2]))


def tip_material(sap, material: str) -> int:
    return int(ok(sap.PropMaterial.GetMaterial(material), f"GetMaterial({material})")[0])


def fck_beton(sap, material: str) -> float:
    """f_ck în N/mm² (ETABS întoarce kN/m² în unitățile kN, m)."""
    fc = ok(sap.PropMaterial.GetOConcrete_1(material), f"GetOConcrete_1({material})")[0]
    return float(fc) / 1000


def armare_sectiune(sap, sectiune: str) -> ArmareSectiuneEtabs:
    v = ok(sap.PropFrame.GetRebarBeam(sectiune), f"GetRebarBeam({sectiune})")
    # [MatPropLong, MatPropConfine, CoverTop, CoverBot, TopLeftArea, TopRightArea, BotLeftArea, BotRightArea]
    return ArmareSectiuneEtabs(v[0], v[1], float(v[2]), float(v[3]))


def fyk_armatura(sap, material: str) -> float:
    """f_yk în N/mm²."""
    fy = ok(sap.PropMaterial.GetORebar_1(material), f"GetORebar_1({material})")[0]
    return float(fy) / 1000


def clasa_ductilitate_ec2(sap, nume: str) -> tuple[str | None, str]:
    """(DC sau None, explicație). DC se citește doar dacă codul de proiectare este EC2-2004
    și grinda are tipul de cadru setat explicit (DCH / DCM / DCL)."""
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


def combinatii(sap) -> list[str]:
    return list(ok(sap.RespCombo.GetNameList(), "RespCombo.GetNameList")[1])


def tip_combinatie(sap, nume: str) -> int:
    return int(ok(sap.RespCombo.GetTypeCombo(nume), f"GetTypeCombo({nume})")[0])


@contextmanager
def selectie_iesire(sap, combinatie: str):
    """Selectează doar `combinatie` pentru ieșirea API (cu înfășurătorile ca Max/Min)
    și restaurează la final selecția și opțiunea anterioare."""
    setup = sap.Results.Setup
    combo_sel = {c: bool(ok(setup.GetComboSelectedForOutput(c))[0]) for c in combinatii(sap)}
    cazuri = list(ok(sap.LoadCases.GetNameList(), "LoadCases.GetNameList")[1])
    caz_sel = {c: bool(ok(setup.GetCaseSelectedForOutput(c))[0]) for c in cazuri}
    optiune = ok(setup.GetOptionMultiValuedCombo(), "GetOptionMultiValuedCombo")[0]
    try:
        ok(setup.DeselectAllCasesAndCombosForOutput(), "DeselectAllCasesAndCombosForOutput")
        ok(setup.SetComboSelectedForOutput(combinatie, True), f"SetComboSelectedForOutput({combinatie})")
        ok(setup.SetOptionMultiValuedCombo(ENVELOPES), "SetOptionMultiValuedCombo")
        yield
    finally:
        setup.DeselectAllCasesAndCombosForOutput()
        for c, sel in combo_sel.items():
            if sel:
                setup.SetComboSelectedForOutput(c, True)
        for c, sel in caz_sel.items():
            if sel:
                setup.SetCaseSelectedForOutput(c, True)
        setup.SetOptionMultiValuedCombo(optiune)


def eforturi_frame(sap, nume: str, combinatie: str) -> list[RandEfort]:
    """Eforturile V2 și M3 pe stațiile obiectului `nume`, pentru o combinație."""
    with selectie_iesire(sap, combinatie):
        r = ok(
            sap.Results.FrameForce(nume, OBIECT, 0, [], [], [], [], [], [], [], [], [], [], [], [], []),
            f"FrameForce({nume}, {combinatie})",
        )
    # [NumberResults, Obj, ObjSta, Elm, ElmSta, LoadCase, StepType, StepNum, P, V2, V3, T, M2, M3]
    n, obj_sta, caz, tip_pas, V2, M3 = r[0], r[2], r[5], r[6], r[9], r[13]
    if not n:
        raise EtabsError(
            f"ETABS nu are rezultate pentru grinda {nume} în combinația „{combinatie}”. "
            "Analiza a fost rulată?"
        )
    return [
        RandEfort(float(obj_sta[i]), str(caz[i]), str(tip_pas[i] or ""), float(V2[i]), float(M3[i]))
        for i in range(n)
    ]
