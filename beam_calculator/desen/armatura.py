"""Betonul, reazemele, barele și etrierii în elevație – comune ansamblului și deschiderii."""

from __future__ import annotations

from .. import armare as arm
from ..date_intrare import lungime_zona_reazem
from .geometrie import Geometrie
from .primitive import (
    O_BETON, O_ETRIERI, O_INCLINATE, O_JOS, O_REAZEM, O_SUS, Plansa, cheie,
)

SUS_REAZEM, JOS_REAZEM = 350.0, 900.0  # mm, cât se desenează din reazem deasupra / sub grindă
ANCORARE_MAX = 600.0  # mm, cât se desenează bara dincolo de fața reazemului
CARLIG = 150.0
GROSIME_MIN = 14.0  # mm, grosimea minimă a unei bare desenate
_FETE = {"st": +1, "dr": -1}  # sensul în care intră în deschidere barele de pe reazem


def reazem(P: Plansa, x1: float, x2: float, h: float, tip: str, nume: str,
           sub_grinda: float = JOS_REAZEM) -> None:
    if tip == "liber":  # capătul liber al unei console
        return
    if "grind" in tip:  # grindă care reazemă: secțiunea ei, pe înălțimea grinzii
        P.dreptunghi(x1, -40, x2, h + 40, 6, "reazem", "grinda", O_REAZEM, id_=nume)
        return
    rol = "perete" if "perete" in tip else "stalp"
    P.dreptunghi(x1, -SUS_REAZEM, x2, h + sub_grinda, 6, "reazem", rol, O_REAZEM, id_=nume)


def beton(P: Plansa, i: int, x1: float, x2: float, h: float) -> None:
    P.dreptunghi(x1, 0, x2, h, 8, "beton", "beton", O_BETON, id_=f"beton-{i}")


def zone(P: Plansa, i: int, f_st: float, f_dr: float, h: float, x_st: float, x_dr: float) -> None:
    """Zonele active: reazemele până la o treime din lumină, câmpul între ele."""
    t = (f_dr - f_st) / 3
    P.zona(i, "st", x_st, f_st + t, -40, h * 0.5)
    P.zona(i, "dr", f_dr - t, x_dr, -40, h * 0.5)
    P.zona(i, "jos", f_st + t * 0.5, f_dr - t * 0.5, h * 0.5, h + 40)


def _bara(P: Plansa, puncte, rand, i: int, sectiune: str, nr: int, ordine: int) -> None:
    P.traseu([puncte], max(arm.diametru_max_rand(rand), GROSIME_MIN), "armare", "bara", ordine,
             id_=f"bara-{i}-{sectiune}-{nr}", tinta=cheie("armare", i, sectiune))


def bare_jos(P: Plansa, g: Geometrie, i: int, x0: float) -> None:
    """Barele de jos, pe toată lumina, ancorate în reazeme."""
    cfg = g.arm["jos"]
    f_st, f_dr = g.fete(x0)
    x1 = f_st - min(g.st_in + g.st_out - 60, ANCORARE_MAX)
    x2 = f_dr + min(g.dr_in + g.dr_out - 60, ANCORARE_MAX)
    for nr, rand in enumerate(cfg, start=1):
        y = g.y_jos(nr, cfg)
        _bara(P, [(x1, y - CARLIG), (x1, y), (x2, y), (x2, y - CARLIG)], rand, i, "jos", nr, O_JOS)


def bare_reazem(P: Plansa, g: Geometrie, i: int, sectiune: str, x_fata: float, primul_rand: int = 1,
                continua_rand1: bool = False) -> None:
    """Barele de sus de pe un reazem: ancorate dincolo de fața lui, L₀/3 în deschidere. `primul_rand` = 2 desenează
    numai călăreții; `continua_rand1`: rândul 1 trece în deschiderea vecină, deci nu are cârlig."""
    cfg, spre = g.arm[sectiune], _FETE[sectiune]
    latime = g.st_in + g.st_out if sectiune == "st" else g.dr_in + g.dr_out
    xa, xb = x_fata - spre * min(latime - 60, ANCORARE_MAX), x_fata + spre * g.L0 / 3
    for nr, rand in enumerate(cfg[primul_rand - 1:], start=primul_rand):
        y = g.y_sus(nr, cfg)
        puncte = [(xa, y), (xb, y)]
        if not (continua_rand1 and nr == 1):
            puncte.insert(0, (xa, y + CARLIG))
        _bara(P, puncte, rand, i, sectiune, nr, O_SUS)


def bare_comune(P: Plansa, st: Geometrie, dr: Geometrie, i: int, f_st: float, f_dr: float, randuri: int) -> None:
    """Primele `randuri` rânduri de sus, continue peste reazemul dintre deschiderile i − 1 și i."""
    a, b = st.arm["dr"], dr.arm["st"]
    for nr, rand in enumerate(a[:randuri], start=1):
        y1, y2 = st.y_sus(nr, a), dr.y_sus(nr, b)
        _bara(P, [(f_st - st.L0 / 3, y1), (f_st, y1), (f_dr, y2), (f_dr + dr.L0 / 3, y2)], rand, i, "st", nr, O_SUS)


def bare_inclinate(P: Plansa, g: Geometrie, i: int, f_st: float, f_dr: float) -> None:
    """Un X la 45° lângă fiecare reazem care are nevoie de bare înclinate, între rândurile 1."""
    if not g.inclinate:
        return
    y1, y2 = g.c_sup + g.Ow + 30, g.h - g.c_inf - g.Ow - 30
    dz = y2 - y1
    if dz <= 0 or f_dr - f_st < 2 * dz:
        dz = max((f_dr - f_st) / 2 - 50, 0)
    for capat, x, s, necesar in zip(("st", "dr"), (f_st + 50, f_dr - 50), (+1, -1), g.inclinate_capete):
        if necesar:
            P.traseu([[(x, y1), (x + s * dz, y1 + dz)], [(x, y1 + dz), (x + s * dz, y1)]],
                     max(g.inclinate[1], 12), "inclinate", "inclinata", O_INCLINATE, id_=f"inclinate-{i}-{capat}",
                     tinta=cheie("inclinate", i))


def text_inclinate(g: Geometrie) -> str:
    return f"înclinate {g.inclinate[0]}Ø{g.inclinate[1]:g} / direcție (±45°)" if g.inclinate else ""


def pozitii_etrieri(g: Geometrie, x1: float, x2: float) -> list[tuple[str, float, list[float]]]:
    """(zona, diametrul, abscisele) etrierilor între fețele reazemelor, la pasul real al fiecărei zone."""
    if g.etrieri_zone:
        return _pozitii_pe_zone(g, x1, x2)
    if not g.etrieri:
        return []
    pas = min(e.pas for e in g.etrieri)
    camp = min(e.pas_camp or e.pas for e in g.etrieri)
    l = 1000 * lungime_zona_reazem(g.dc, g.h, (x2 - x1) / 1000)
    zone_ = ([("camp", x1, x2, pas)] if camp == pas else
             [("st", x1, x1 + l, pas), ("camp", x1 + l, x2 - l, camp), ("dr", x2 - l, x2, pas)])
    out = []
    for nume, st, dr, p in zone_:
        x, xs = st + min(50, p / 2), []
        while x < dr:
            xs.append(x)
            x += max(p, 30)
        out.append((nume, g.Ow, xs))
    return out


def _pozitii_pe_zone(g: Geometrie, x1: float, x2: float) -> list[tuple[str, float, list[float]]]:
    i, j = x1 + 1000 * float(g.lungimi_zone.get("I", 0)), x2 - 1000 * float(g.lungimi_zone.get("J", 0))
    if not x1 < i < j < x2:
        raise ValueError("Lungimile zonelor I/J sunt incompatibile cu lumina deschiderii")
    out = []
    for cod, nume, st, dr in (("I", "st", x1, i), ("camp", "camp", i, j), ("J", "dr", j, x2)):
        for e in g.etrieri_zone.get(cod, g.etrieri):
            pas = (e.pas_camp or e.pas) if cod == "camp" else e.pas
            if pas <= 0:
                raise ValueError(f"Pas invalid în zona {cod}")
            margine = min(50, pas / 2, (dr - st) / 2)
            x, xs = st + margine, []
            while x <= dr - margine + 1e-6:
                xs.append(x)
                x += pas
            if x - pas < dr - margine - 1e-6:
                xs.append(dr - margine)
            out.append((nume, e.diametru, xs))
    return out


def etrieri(P: Plansa, g: Geometrie, i: int, x1: float, x2: float) -> None:
    """Fiecare zonă e un singur traseu cu mai multe linii: sute de etrieri rămân câteva elemente pe ecran."""
    y1, y2 = g.c_sup, g.h - g.c_inf
    for nume, diametru, xs in pozitii_etrieri(g, x1, x2):
        if xs:
            P.traseu([[(x, y1), (x, y2)] for x in xs], max(diametru, 6), "etrieri", "etrier", O_ETRIERI,
                     id_=f"etrieri-{i}-{nume}", tinta=cheie("etrieri", i))
