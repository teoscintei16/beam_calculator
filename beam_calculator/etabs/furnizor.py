"""Furnizorul de input din ETABS.

Fluxul:
1. inginerul alege grinda după etichetă și etaj;
2. `citeste_grinda` extrage din ETABS tot ce se poate → `DateEtabs`;
3. inginerul completează ce nu există în ETABS → `DateManuale`;
4. `date_grinda` le combină în `DateGrinda`, intrarea nucleului de calcul.

Fiecare valoare păstrează sursa (ETABS / manual / implicit), ca raportul să o poată afișa.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..date_intrare import (
    C_MIN,
    ArmareSectiune,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    SetEtrieri,
)
from ..materiale import CLASE_BETON, Beton, Otel
from . import citire
from .conexiune import EtabsError, unitati

TOLERANTA_STATIE = 1e-6  # m
TOLERANTA_FCK = 0.5  # N/mm²


@dataclass(frozen=True)
class SetariEtabs:
    combinatie_seismica: str = "ENVE"  # înfășurătoarea seismică (M3 max / min)
    combinatie_gravitationala: str = "GS"  # gravitațională din gruparea seismică (V2)


@dataclass(frozen=True)
class EforturiStatie:
    """Eforturile dintr-o stație: M3 max / min din înfășurătoare, V2 din GS."""

    statie: float  # m, de la capătul I
    M_max: float  # kNm
    M_min: float  # kNm
    V_G: float  # kN


@dataclass(frozen=True)
class DateEtabs:
    """Tot ce s-a putut extrage din ETABS pentru o grindă. Unități ca în DateGrinda."""

    eticheta: str
    etaj: str
    nume: str  # numele unic ETABS
    sectiune: str
    b: float  # mm
    h: float  # mm
    L: float  # m, între nodurile I și J
    material_beton: str
    fck: float  # N/mm²
    clasa_beton: str | None  # None dacă fck nu corespunde unei clase standard
    material_armatura: str | None
    fyk: float | None  # N/mm²
    clasa_ductilitate: ClasaDuctilitate | None
    acoperire_sus_cg: float | None  # mm, până la centrul de greutate al armăturii (informativ)
    acoperire_jos_cg: float | None  # mm
    combinatii: SetariEtabs
    capat_i: EforturiStatie  # stația 0
    capat_j: EforturiStatie  # ultima stație
    camp: EforturiStatie  # stația cea mai apropiată de mijlocul deschiderii (informativ)
    surse: dict[str, str] = field(default_factory=dict)
    avertizari: list[str] = field(default_factory=list)

    @property
    def eforturi(self) -> Eforturi:
        return Eforturi(
            M_max_0=self.capat_i.M_max, M_max_L=self.capat_j.M_max,
            M_min_0=self.capat_i.M_min, M_min_L=self.capat_j.M_min,
            V_G_0=self.capat_i.V_G, V_G_L=self.capat_j.V_G,
        )


@dataclass(frozen=True)
class DateManuale:
    """Ce introduce inginerul. Câmpurile `None` se iau din ETABS."""

    armare_jos: ArmareSectiune
    armare_st: ArmareSectiune
    armare_dr: ArmareSectiune
    etrieri: tuple[SetEtrieri, ...]
    gamma_Rd: float
    c_inf: float = C_MIN
    c_sup: float = C_MIN
    e: float | None = None
    L: float | None = None
    clasa_ductilitate: ClasaDuctilitate | None = None
    clasa_beton: str | None = None
    otel: Otel | None = None


# ---------------------------------------------------------------- citire


def citeste_grinda(sap, eticheta: str, etaj: str, setari: SetariEtabs = SetariEtabs()) -> DateEtabs:
    """Extrage din ETABS datele grinzii `eticheta` de la etajul `etaj`."""
    surse: dict[str, str] = {}
    avertizari: list[str] = []

    with unitati(sap):
        nume = citire.nume_din_eticheta(sap, eticheta, etaj)
        obiect = citire.obiect_frame(sap, nume)
        if obiect.orientare != citire.ORIENTARE_GRINDA:
            raise EtabsError(f"Obiectul {eticheta} / {etaj} (nume {nume}) nu este o grindă în ETABS.")

        sectiune = citire.sectiune_dreptunghiulara(sap, obiect.sectiune)
        surse["b, h"] = f"ETABS: secțiunea „{sectiune.nume}”"
        surse["L"] = "ETABS: distanța între nodurile I și J"

        if citire.tip_material(sap, sectiune.material) != citire.MATERIAL_BETON:
            raise EtabsError(f"Materialul „{sectiune.material}” al secțiunii „{sectiune.nume}” nu este beton.")
        fck = citire.fck_beton(sap, sectiune.material)
        clasa = clasa_din_fck(fck)
        if clasa is None:
            avertizari.append(
                f"f_ck = {fck:g} N/mm² (materialul „{sectiune.material}”) nu corespunde unei clase "
                "de beton standard; clasa trebuie introdusă manual."
            )
        else:
            surse["clasa betonului"] = f"ETABS: materialul „{sectiune.material}”, f_ck = {fck:g} N/mm²"
            clasa_nume = clasa_din_nume(sectiune.material)
            if clasa_nume and clasa_nume != clasa:
                avertizari.append(
                    f"Numele materialului „{sectiune.material}” sugerează {clasa_nume}, "
                    f"dar f_ck = {fck:g} N/mm² corespunde clasei {clasa}. S-a folosit {clasa}."
                )

        mat_arm = fyk = acop_sus = acop_jos = None
        try:
            armare = citire.armare_sectiune(sap, sectiune.nume)
            mat_arm = armare.material_long
            acop_sus, acop_jos = armare.acoperire_sus * 1000, armare.acoperire_jos * 1000
            fyk = citire.fyk_armatura(sap, mat_arm)
            surse["f_yk"] = f"ETABS: materialul armăturii longitudinale „{mat_arm}”"
        except EtabsError as e:
            avertizari.append(f"Armătura secțiunii nu a putut fi citită ({e}); se folosește B500.")

        dc, motiv = citire.clasa_ductilitate_ec2(sap, nume)
        if dc:
            surse["DC"] = f"ETABS: {motiv}"
        else:
            avertizari.append(f"Clasa de ductilitate nu se poate lua din ETABS: {motiv}. Trebuie introdusă manual.")

        _verifica_combinatii(sap, setari, avertizari)
        randuri_seism = citire.eforturi_frame(sap, nume, setari.combinatie_seismica)
        randuri_grav = citire.eforturi_frame(sap, nume, setari.combinatie_gravitationala)

    capat_i, capat_j, camp = _eforturi_statii(randuri_seism, randuri_grav, obiect.lungime, avertizari)
    surse["eforturi"] = (
        f"ETABS: M3 din „{setari.combinatie_seismica}”, V2 din „{setari.combinatie_gravitationala}”, "
        f"stațiile {capat_i.statie:.3f} m și {capat_j.statie:.3f} m"
    )

    return DateEtabs(
        eticheta=eticheta, etaj=etaj, nume=nume, sectiune=sectiune.nume,
        b=sectiune.b * 1000, h=sectiune.h * 1000, L=obiect.lungime,
        material_beton=sectiune.material, fck=fck, clasa_beton=clasa,
        material_armatura=mat_arm, fyk=fyk,
        clasa_ductilitate=ClasaDuctilitate(dc) if dc else None,
        acoperire_sus_cg=acop_sus, acoperire_jos_cg=acop_jos,
        combinatii=setari, capat_i=capat_i, capat_j=capat_j, camp=camp,
        surse=surse, avertizari=avertizari,
    )


def clasa_din_fck(fck: float) -> str | None:
    for clasa, (f, _, _) in CLASE_BETON.items():
        if abs(f - fck) <= TOLERANTA_FCK:
            return clasa
    return None


def clasa_din_nume(nume_material: str) -> str | None:
    m = re.search(r"C\s?(\d{2,3})\s?/\s?(\d{2,3})", nume_material.upper())
    if not m:
        return None
    clasa = f"C{m.group(1)}/{m.group(2)}"
    return clasa if clasa in CLASE_BETON else None


def _verifica_combinatii(sap, setari: SetariEtabs, avertizari: list[str]) -> None:
    existente = citire.combinatii(sap)
    for nume in (setari.combinatie_seismica, setari.combinatie_gravitationala):
        if nume not in existente:
            raise EtabsError(
                f"Combinația „{nume}” nu există în model. Combinații disponibile: {', '.join(existente)}"
            )
    if citire.tip_combinatie(sap, setari.combinatie_seismica) != citire.COMBINATIE_INFASURATOARE:
        avertizari.append(
            f"Combinația „{setari.combinatie_seismica}” nu este de tip Envelope în ETABS."
        )


def _grupeaza(randuri: list[citire.RandEfort]) -> dict[float, list[citire.RandEfort]]:
    statii: dict[float, list[citire.RandEfort]] = {}
    for r in sorted(randuri, key=lambda r: r.statie):
        cheie = next((s for s in statii if abs(s - r.statie) <= TOLERANTA_STATIE), r.statie)
        statii.setdefault(cheie, []).append(r)
    return statii


def _eforturi_statii(
    seism: list[citire.RandEfort],
    grav: list[citire.RandEfort],
    lungime: float,
    avertizari: list[str],
) -> tuple[EforturiStatie, EforturiStatie, EforturiStatie]:
    """Capetele = prima și ultima stație; câmpul = stația cea mai apropiată de L/2."""
    s_seism, s_grav = _grupeaza(seism), _grupeaza(grav)
    statii = sorted(s_seism)
    mijloc = min(statii, key=lambda s: abs(s - lungime / 2))
    rezultat = []
    for s in (statii[0], statii[-1], mijloc):
        m3 = [r.M3 for r in s_seism[s]]
        g = next((v for k, v in s_grav.items() if abs(k - s) <= TOLERANTA_STATIE), None)
        if g is None:
            raise EtabsError(f"Combinația gravitațională nu are rezultate în stația {s:.3f} m.")
        V_G = max((r.V2 for r in g), key=abs)
        if len(g) > 1:
            avertizari.append(
                f"Combinația gravitațională are {len(g)} valori în stația {s:.3f} m "
                "(este înfășurătoare?); s-a luat V2 maxim în valoare absolută."
            )
        rezultat.append(EforturiStatie(statie=s, M_max=max(m3), M_min=min(m3), V_G=V_G))
    return rezultat[0], rezultat[1], rezultat[2]


# ---------------------------------------------------------------- combinare


def date_grinda(etabs: DateEtabs, manual: DateManuale) -> DateGrinda:
    """Combină datele din ETABS cu cele introduse de inginer. Valorile manuale au prioritate."""
    erori: list[str] = []

    dc = manual.clasa_ductilitate or etabs.clasa_ductilitate
    if dc is None:
        erori.append("clasa de ductilitate lipsește: nu e setată în ETABS și nu a fost introdusă")

    clasa = manual.clasa_beton or etabs.clasa_beton
    beton = None
    if clasa is None:
        erori.append(f"clasa betonului lipsește: f_ck = {etabs.fck:g} N/mm² din ETABS nu e o clasă standard")
    else:
        try:
            beton = Beton.din_clasa(clasa)
        except ValueError as e:
            erori.append(str(e))

    if erori:
        raise DateInvalide(erori)

    return DateGrinda(
        nume=f"{etabs.eticheta} / {etabs.etaj}",
        eforturi=etabs.eforturi,
        b=etabs.b, h=etabs.h,
        L=manual.L if manual.L is not None else etabs.L,
        beton=beton,
        clasa_ductilitate=dc,
        gamma_Rd=manual.gamma_Rd,
        armare_jos=manual.armare_jos, armare_st=manual.armare_st, armare_dr=manual.armare_dr,
        etrieri=manual.etrieri,
        otel=manual.otel or otel_din_fyk(etabs.fyk),
        c_inf=manual.c_inf, c_sup=manual.c_sup, e=manual.e,
    )


def otel_din_fyk(fyk: float | None) -> Otel:
    """B500 → f_yd = 435, ca în algoritm; altfel f_yd = f_yk / γs."""
    if fyk is None or abs(fyk - 500) < 0.5:
        return Otel()
    return Otel.din_fyk(fyk)
