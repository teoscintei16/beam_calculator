"""Redistribuirile peste schiță: δ reazem → câmp, săgețile reazem → reazem și factorii momentelor din seism."""

from __future__ import annotations

from .. import redistribuire as red
from .. import redistribuire_camp as rc
from .. import redistribuire_verticala as rv
from ..proiect import GrindaProiect
from .asezare import Asezare
from .etichete import TEXT_MIC
from .primitive import O_SAGETI, Plansa, Punct, cheie, cutie

SENS = {"st": "I", "dr": "J"}  # reazemul cu moment negativ al sensului seismic


def capete(a: dict, b: dict) -> tuple[Punct, Punct, bool]:
    """Capetele săgeții dintre două etichete și dacă ele sunt pe același rând."""
    ax1, ay1, ax2, ay2 = cutie(a)
    bx1, by1, bx2, by2 = cutie(b)
    ax, ay, bx, by = (ax1 + ax2) / 2, (ay1 + ay2) / 2, (bx1 + bx2) / 2, (by1 + by2) / 2
    if abs(ay - by) < max(ay2 - ay1, by2 - by1):
        return ((ax2, ay), (bx1, by), True) if ax < bx else ((ax1, ay), (bx2, by), True)
    return ((ax, ay2), (bx, by1), False) if ay < by else ((ax, ay1), (bx, by2), False)


def curba(a: Punct, b: Punct, curbura: float) -> Punct:
    """Punctul de control al curbei de la a la b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (a[0] + b[0]) / 2 - dy * curbura, (a[1] + b[1]) / 2 + dx * curbura


def _delta(P: Plansa, i: int, sectiune: str, valoare: float) -> None:
    a, b = P.gaseste("armare", i, sectiune), P.gaseste("armare", i, "jos")
    if valoare <= rc.TOL or a is None or b is None:
        return
    p, q, _ = capete(a, b)
    P.sageata(p, curba(p, q, 0.18 if sectiune == "st" else -0.18), q, f"δ = {valoare:.0%}", a["marime"] * 0.95,
              max(a["marime"] * 0.09, 6), stare="redistribuire", id_=f"delta-{i}-{sectiune}",
              tinta=cheie("delta", i, sectiune))


def _factor(P: Plansa, sus: Asezare, i: int, sectiune: str, k: float) -> None:
    a = P.gaseste("raport", i, sectiune) or P.gaseste("armare", i, sectiune)
    if abs(k - 1) <= 1e-6 or a is None:
        return
    x1, y1, x2, _ = cutie(a)
    sus.pune(P.text(f"seism × {k:.3f}", (x1 + x2) / 2, y1 - a["marime"], TEXT_MIC * 0.85, "centru",
                    strat="redistribuire", ordine=O_SAGETI, stare="redistribuire", aldin=True,
                    id_=f"factor-{i}-{sectiune}", tinta=cheie("factor", i, sectiune)))


def _reazeme(P: Plansa, sus: Asezare, g: GrindaProiect, indici, transferuri) -> None:
    """Săgețile alese între reazemele grinzii, cu ΔM din ultimul calcul: arcuri peste toate etichetele."""
    dupa_fata = {t.cedeaza: t for t in transferuri if t.manual}
    for c, p in red.manuale(g):
        if c[0] not in indici or p[0] not in indici:
            continue
        a = P.gaseste("raport", *c) or P.gaseste("armare", *c)
        b = P.gaseste("raport", *p) or P.gaseste("armare", *p)
        if a is None or b is None:
            continue
        t = dupa_fata.get(c)
        text = "fără deficit" if t is None else f"ΔM = {t.deficit:.1f} kNm" + ("" if t.ok else " ✘")
        (ax1, ay, ax2, _), (bx1, by, bx2, _) = cutie(a), cutie(b)
        x, y, m = ((ax1 + ax2) / 2, ay), ((bx1 + bx2) / 2, by), a["marime"]
        varf = min(sus.sus, ay, by) - 0.9 * m
        control = (x[0] + y[0]) / 2, 2 * varf - (ay + by) / 2  # curba trece prin `varf` la mijloc
        P.sageata(x, control, y, text, m, max(m * 0.08, 5), stare="redistribuire" if t is None or t.ok else "nu",
                  id_=f"reazem-{c[0]}-{c[1]}", tinta=cheie("reazem", *c))
        sus.ocupate.append((min(x[0], y[0]), varf - m, max(x[0], y[0]), varf + m))


def deseneaza(P: Plansa, sus: Asezare, g: GrindaProiect, indici, transferuri=()) -> None:
    """Toate redistribuirile deschiderilor `indici`, peste etichetele deja puse."""
    for i in indici:
        x = g.deschideri[i].intrari
        for sectiune, valoare in zip(("st", "dr"), rc.factori(x)):
            _delta(P, i, sectiune, valoare)
            _factor(P, sus, i, sectiune, rv.factor(x, SENS[sectiune]))
    _reazeme(P, sus, g, indici, transferuri)
