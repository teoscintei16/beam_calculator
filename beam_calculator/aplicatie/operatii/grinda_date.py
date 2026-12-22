"""Ce arată ecranul „Grinda”: tipurile și transformarea grinzii în ele. Operațiile sunt în `grinda.py`."""

from __future__ import annotations

import math
from typing import Literal, TypedDict

from ... import armare as arm
from ... import avertizari
from ... import redistribuire_camp as rc
from ...date_intrare import DateInvalide, etrieri_din_liste, valideaza
from ...desen.etichete import linii_etrieri
from ...propunere.etrieri import pas_maxim
from ...proiect import (
    CAPETE, EFORTURI, SECTIUNI, DeschidereProiect, GrindaProiect, configuratie, date_deschidere,
    fata_vecina, lungime_ax,
)
from .comune import RezumatGrinda, Stare, Verificare, _stare, raport_critic

Fata = Literal["st", "dr"]
Sectiune = Literal["st", "jos", "dr"]
Capat = Literal["I", "camp", "J"]


# ---------------------------------------------------------------- tipurile ecranului


class GrupaBare(TypedDict):
    """n bare cu diametrul d (mm)."""

    n: int
    d: float


class LocEcran(TypedDict):
    """Locul desenului pe ecran, în pixeli."""

    latime: float
    inaltime: float


class FataGrinda(TypedDict):
    """O secțiune a grinzii: deschiderea (0, 1, …) și locul din ea."""

    deschidere: int
    sectiune: Sectiune


class ArmareSectiuneGrinda(TypedDict):
    randuri: list[list[GrupaBare]]
    text: str
    arie: float
    comuna_cu: FataGrinda | None  # fața vecină care se schimbă odată cu ea
    doar_rand1: bool  # numai rândul 1 e comun; rândul 2 rămâne al feței


class RedistribuireSectiune(TypedDict):
    rol: Literal["cedeaza", "preia"]
    cu: str
    deficit: float
    ok: bool
    raport_final: float | None
    manual: bool


class RezultatSectiune(TypedDict):
    M_Ed: float
    M_Rd: float
    raport: float | None
    As: float
    As_nec: float | None
    d: float
    rho: float
    rho_min: float
    ok: bool
    redistribuire: RedistribuireSectiune | None


class RezultatZona(TypedDict):
    """Forța tăietoare într-o zonă a deschiderii."""

    zona: Sectiune
    V_etr: float
    V_Rd_s: float
    raport: float | None


class RezultatTaiere(TypedDict):
    ok: bool
    V_etr: float
    V_Rd_s: float
    zone: list[RezultatZona]
    inclinate_necesare: bool
    Asi_nec: float | None
    Asi_eff: float | None
    ok_inclinate: bool


class RezultatDeschidere(TypedDict):
    ok: bool
    st: RezultatSectiune | None
    jos: RezultatSectiune | None
    dr: RezultatSectiune | None
    taiere: RezultatTaiere


class SetEtrieriDate(TypedDict):
    """Etrieri cu două ramuri: diametrul, pasul la reazem și, dacă diferă, pasul din câmp (mm)."""

    diametru: float
    pas: float
    pas_camp: float | None


class EtrieriDeschidereDate(TypedDict):
    seturi: list[SetEtrieriDate]
    zone: dict[str, list[SetEtrieriDate]]  # I / camp / J: zonele cu etrieri proprii
    lungimi: dict[str, float]  # I / J: lungimile zonelor proprii, m
    text: str
    pas_maxim: float
    pas_maxim_explicatie: str


class EforturiCapat(TypedDict):
    M_max: float
    M_min: float
    V_G: float


class DeltaReazem(TypedDict):
    """Redistribuirea reazem → câmp pe o față."""

    delta: float
    limita: float
    necesar: float  # δ cu care M_Ed coboară la M_Rd, în limita feței


class ReazemGrinda(TypedDict):
    tip: str
    zona: float


class DeschidereGrinda(TypedDict):
    index: int
    eticheta: str
    stare: Stare
    raport: float | None
    verificare: Verificare | None  # cea din care vine raportul
    b: float
    h: float
    L: float
    L0: float
    L0_impusa: float | None
    dc: str
    reazem_st: ReazemGrinda
    reazem_dr: ReazemGrinda
    eforturi: dict[str, EforturiCapat]
    surse: dict[str, str]  # câmpurile citite din ETABS; restul sunt introduse
    armare: dict[str, ArmareSectiuneGrinda]
    etrieri: EtrieriDeschidereDate
    inclinate: GrupaBare | None
    delta: dict[str, DeltaReazem]  # st / dr
    rezultat: RezultatDeschidere | None
    erori: list[str]  # de ce nu se poate calcula


class MaterialeGrinda(TypedDict):
    beton: str
    fyk: float
    fyd: float
    gamma_Rd: float
    c_inf: float
    c_sup: float
    e: float | None
    forta_taietoare: str


class AvertizareGrinda(TypedDict):
    """`deschidere` = null: ține de toată grinda."""

    deschidere: int | None
    gravitate: Literal["blocant", "atentie", "info"]
    text: str


class DetaliiGrinda(TypedDict):
    """Tot ce arată ecranul unei grinzi."""

    rezumat: RezumatGrinda
    revizie: int
    materiale: MaterialeGrinda
    clase_beton: list[str]
    armare_continua: bool
    familie: str
    deschideri: list[DeschidereGrinda]
    avertizari: list[AvertizareGrinda]


# ---------------------------------------------------------------- transformarea


def finit(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def _armare(g: GrindaProiect, i: int, k: Sectiune) -> ArmareSectiuneGrinda:
    cfg, vecina = configuratie(g.deschideri[i].intrari, k), fata_vecina(g, i, k)
    if vecina and not (g.armare_continua or vecina[2]):
        vecina = None
    return ArmareSectiuneGrinda(
        randuri=[[GrupaBare(n=n, d=d) for n, d in r] for r in cfg], text=arm.text(cfg), arie=arm.arie(cfg),
        comuna_cu=FataGrinda(deschidere=vecina[0], sectiune=vecina[1]) if vecina else None,
        doar_rand1=bool(vecina and vecina[2]))


def _rezultat_sectiune(x: dict | None) -> RezultatSectiune | None:
    if not x:
        return None
    r = x.get("redistribuire")
    return RezultatSectiune(
        M_Ed=float(x["M_Ed"]), M_Rd=float(x["M_Rd"]), raport=finit(x.get("raport")), As=float(x["As"]),
        As_nec=finit(x.get("As_nec")), d=float(x["d"]), rho=float(x["rho"]), rho_min=float(x["rho_min"]),
        ok=bool(x["ok"]),
        redistribuire=RedistribuireSectiune(
            rol=r["rol"], cu=str(r["cu"]), deficit=float(r["deficit"]), ok=bool(r.get("ok")),
            raport_final=finit(r.get("raport_final")), manual=bool(r.get("manual"))) if r else None)


def _rezultat(r: dict | None) -> RezultatDeschidere | None:
    if not r:
        return None
    zone = []
    for k, v in (("st", "st"), ("jos", "camp"), ("dr", "dr")):
        z = (r.get("etrieri_zone") or {}).get(v)
        if z:
            zone.append(RezultatZona(zona=k, V_etr=float(z["V_etr"]), V_Rd_s=float(z["V_Rd_s"]),
                                     raport=float(z["V_Rd_s"]) / float(z["V_etr"]) if z["V_etr"] else None))
    taiere = RezultatTaiere(
        ok=bool(r.get("ok_etrieri", True)), V_etr=float(r["V_etr"]), V_Rd_s=float(r["V_Rd_s"]), zone=zone,
        inclinate_necesare=bool(r.get("inclinate")), Asi_nec=finit(r.get("Asi_nec")), Asi_eff=finit(r.get("Asi_eff")),
        ok_inclinate=bool(r.get("ok_inclinate", True)))
    s = r.get("sectiuni") or {}
    return RezultatDeschidere(ok=bool(r.get("ok")), taiere=taiere,
                              **{k: _rezultat_sectiune(s.get(k)) for k in ("st", "jos", "dr")})


def _seturi(liste) -> list[SetEtrieriDate]:
    return [SetEtrieriDate(diametru=e.diametru, pas=e.pas, pas_camp=e.pas_camp) for e in etrieri_din_liste(liste or [])]


def _etrieri(x: dict, reguli) -> EtrieriDeschidereDate:
    s_max, explicatie = pas_maxim(x, reguli)
    return EtrieriDeschidereDate(
        seturi=_seturi(x.get("etrieri")), zone={z: _seturi(v) for z, v in (x.get("etrieri_zone") or {}).items()},
        lungimi={z: float(v) for z, v in (x.get("lungimi_zone") or {}).items()},
        text="; ".join(linii_etrieri(x)), pas_maxim=float(s_max), pas_maxim_explicatie=explicatie)


def _delta(g: GrindaProiect, i: int, k: Fata, reguli) -> DeltaReazem:
    d = g.deschideri[i]
    limita = float(rc.limita_fata(g, i, k, reguli))
    actual = float(rc.factori(d.intrari)[0 if k == "st" else 1])
    r = finit((((d.rezultat or {}).get("sectiuni") or {}).get(k) or {}).get("raport"))
    necesar = 0.0 if r is None else max(math.ceil(round((1 - r * (1 - actual)) * 100, 6)) / 100, 0.0)
    return DeltaReazem(delta=actual, limita=limita, necesar=min(necesar, limita))


def _erori(g: GrindaProiect, d: DeschidereProiect) -> list[str]:
    try:
        valideaza(date_deschidere(d, g.materiale, d.eticheta))
    except DateInvalide as e:
        return list(e.erori)
    except (ValueError, KeyError, TypeError) as e:
        return [str(e)]
    return []


def _reazem(r: dict) -> ReazemGrinda:
    return ReazemGrinda(tip=str(r.get("tip") or "stâlp"), zona=float(r.get("zona") or 0))


def date_deschidere_grinda(g: GrindaProiect, i: int, reguli) -> DeschidereGrinda:
    d = g.deschideri[i]
    x = d.intrari
    raport, verificare = raport_critic(d.rezultat)
    return DeschidereGrinda(
        index=d.index, eticheta=d.eticheta, stare=_stare(avertizari.stare(d.rezultat)), raport=raport,
        verificare=verificare,
        b=float(x["b"]), h=float(x["h"]), L=lungime_ax(x), L0=d.lumina(), L0_impusa=finit(x.get("L0")),
        dc=x.get("dc") or "", reazem_st=_reazem(d.reazem_st), reazem_dr=_reazem(d.reazem_dr),
        eforturi={c: EforturiCapat(**{e: float(x["eforturi"][c][e]) for e in EFORTURI}) for c in CAPETE},
        surse={k: str(v) for k, v in (x.get("surse") or {}).items()},
        armare={k: _armare(g, i, k) for k in SECTIUNI}, etrieri=_etrieri(x, reguli),
        inclinate=GrupaBare(n=int(x["inclinate"][0]), d=float(x["inclinate"][1])) if x.get("inclinate") else None,
        delta={k: _delta(g, i, k, reguli) for k in ("st", "dr")}, rezultat=_rezultat(d.rezultat),
        erori=_erori(g, d) if d.rezultat is None else [])
