"""Mărimile diagramelor, fără desen: momentele de calcul de-a lungul deschiderii și zonele de forță tăietoare.

Abscisa x merge de la 0 la 1 între fețele reazemelor. Valorile de la capete și din câmp sunt exact cele din calcul; din
ETABS (`etabs["infasuratoare_M"]`) vine numai forma dintre ele.
"""

from __future__ import annotations

from ..calcul import calculeaza
from ..date_intrare import lungime_zona_reazem
from ..proiect import DeschidereProiect, date_deschidere
from ..schite_redistribuire import momente_deschidere
from .primitive import Punct

TREIME = 1 / 3  # din lumină: cât intră barele de sus în deschidere (la fel ca în elevație)
Infasuratoare = list[tuple[float, float, float]]  # (x, M_max, M_min)


def infasuratoare(d: DeschidereProiect, cu_camp: bool = True) -> tuple[Infasuratoare, bool]:
    """(înfășurătoarea momentelor de calcul, True dacă forma e doar aproximată). `cu_camp` = False: dinainte de
    redistribuirea reazem → câmp."""
    M = momente_deschidere(d.intrari, cu_camp)
    tinte = [(M["max0"], M["maxc"], M["maxL"]), (M["min0"], M["minc"], M["minL"])]
    statii = _statii(d)
    if not statii:
        return [(x, *(_parabola(x, *t) for t in tinte)) for x in _grila([])], True
    camp = _abscisa_camp(d, statii)
    xs = _grila([camp, *(s[0] for s in statii)])
    curbe = [_potrivita([(s[0], s[k + 1]) for s in statii], xs, camp, *tinte[k]) for k in (0, 1)]
    return list(zip(xs, *curbe)), False


def _statii(d: DeschidereProiect) -> Infasuratoare:
    s = sorted(tuple(float(v) for v in r) for r in (d.etabs or {}).get("infasuratoare_M") or ())
    return s if len(s) >= 3 and s[0][0] == 0 and s[-1][0] == 1 else []


def _abscisa_camp(d: DeschidereProiect, statii: Infasuratoare) -> float:
    """Stația din care calculul ia valorile din câmp."""
    v, e = d.intrari.get("statii") or {}, d.etabs or {}
    try:
        # capetele barei din ETABS: eforturile de reazem pot fi luate și de la fața reazemului
        x_i, x_j = (float((e.get(k) or {}).get("statie", v[c])) for k, c in (("capat_i", "I"), ("capat_j", "J")))
        x = (float(v["camp"]) - x_i) / (x_j - x_i)
        if 0 < x < 1:
            return round(x, 4)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    return max(statii[1:-1], key=lambda s: s[1])[0]


def _grila(statii: list[float]) -> list[float]:
    """Abscise dese, cu stațiile și capetele barelor: aceleași cât timp stațiile nu se schimbă, deci curbele se pot
    anima punct cu punct."""
    return sorted({round(x, 4) for x in (*(i / 48 for i in range(49)), TREIME, 1 - TREIME, *statii)})


def _parabola(x: float, st: float, camp: float, dr: float) -> float:
    """Parabola prin cele trei valori, fără să le depășească."""
    y = st * (1 - x) * (1 - 2 * x) + camp * 4 * x * (1 - x) + dr * x * (2 * x - 1)
    return min(max(y, min(st, camp, dr)), max(st, camp, dr))


def _potrivita(curba: list[Punct], xs: list[float], xc: float, st: float, camp: float, dr: float) -> list[float]:
    """Curba din ETABS plus o corecție liniară pe porțiuni (0 … xc … 1), ca valorile din calcul să iasă exact: la
    fel se mută diagrama când se reduc momentele de pe reazeme."""
    c0, cc, c1 = (t - valoare(curba, x) for t, x in ((st, 0.0), (camp, xc), (dr, 1.0)))
    return [valoare(curba, x) + (c0 + (cc - c0) * x / xc if x <= xc else cc + (c1 - cc) * (x - xc) / (1 - xc))
            for x in xs]


def valoare(curba: list[Punct], x: float) -> float:
    """Valoarea la abscisa x, liniar între puncte."""
    for (x1, y1), (x2, y2) in zip(curba, curba[1:]):
        if x <= x2:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1) if x2 > x1 else y2
    return curba[-1][1]


def zone_taiere(d: DeschidereProiect, materiale: dict) -> tuple[list[dict], bool]:
    """(zonele verificate de calcul: nume, x1, x2, V_etr, V_Rd_s și V_M, partea din capacitatea la moment;
    True dacă barele înclinate preiau jumătate din V_Ed la un capăt)."""
    date = date_deschidere(d, materiale)
    f = calculeaza(date).forte_taietoare
    zone, V_M = f.etrieri_zone, {"st": f.V_M_st, "dr": f.V_M_dr, "camp": max(f.V_M_st, f.V_M_dr)}
    if "camp" in zone:
        implicit = lungime_zona_reazem(date.clasa_ductilitate.value, date.h, f.L)
        li, lj = (zone[k].get("lungime", implicit) / f.L for k in ("st", "dr"))
    else:
        li = lj = 0.5
    limite = {"st": (0.0, li), "camp": (li, 1 - lj), "dr": (1 - lj, 1.0)}
    return ([{"nume": k, "x1": limite[k][0], "x2": limite[k][1], "V_M": V_M[k], **zone[k]} for k in limite if k in zone],
            f.inclinate_A or f.inclinate_B)


def peste(cere: list[Punct], prag: float) -> list[Punct]:
    """Porțiunea curbei de peste prag, cu punctele în care îl traversează."""
    out: list[Punct] = []
    for (x1, m1), (x2, m2) in zip(cere, cere[1:]):
        if m1 > prag:
            out.append((x1, m1))
        if (m1 > prag) != (m2 > prag):
            out.append((x1 + (x2 - x1) * (prag - m1) / (m2 - m1), prag))
    if cere and cere[-1][1] > prag:
        out.append(cere[-1])
    return out


def cu_capacitatea(V_G: list[Punct], zone: list[dict]) -> list[Punct]:
    """V_Ed = V_G + V_M pe fiecare zonă; la marginea a două zone apar amândouă valorile."""
    return [(x, valoare(V_G, x) + z["V_M"]) for z in zone if V_G
            for x in (z["x1"], *(x for x, _ in V_G if z["x1"] < x < z["x2"]), z["x2"])]
