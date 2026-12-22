"""Elevația unei deschideri: reazemele, betonul, barele, etrierii, etichetele și cotele, cu secțiunile sub ea."""

from __future__ import annotations

from ..proiect import GrindaProiect, configuratie, fata_vecina
from . import armatura as A
from . import redistribuiri, sectiune
from .asezare import Asezare
from .etichete import (
    NOTA, TEXT, TEXT_MIC, raport_sectiune, redistribuire_sectiune, text_armare, linii_etrieri,
)
from .geometrie import Geometrie
from .primitive import O_COTE, O_RAPOARTE, O_SAGETI, Desen, Plansa, cheie


def fete_rand1_continuu(g: GrindaProiect, i: int) -> frozenset[str]:
    """Fețele deschiderii la care numai rândul 1 trece peste reazem (călăreți locali pe fiecare parte)."""
    fete = set()
    for k in ("st", "dr"):
        vecina = fata_vecina(g, i, k)
        if vecina and vecina[2]:
            a = configuratie(g.deschideri[i].intrari, k)
            b = configuratie(g.deschideri[vecina[0]].intrari, vecina[1])
            if a and b and a[0] == b[0]:
                fete.add(k)
    return frozenset(fete)


def _etichete_sus(P: Plansa, sus: Asezare, g: Geometrie, i: int, f_st: float, f_dr: float, continue_,
                  rezultat: dict | None) -> None:
    capete = (("st", f_st + 60, "stanga"), ("dr", f_dr - 60, "dreapta"))
    for k, x, ancora in capete:
        cfg = g.arm[k]
        text = f"{k}: {text_armare(cfg)}"
        if k in continue_:
            text = f"{k}: {text_armare(cfg[:1])} continuu" + (f" + {text_armare(cfg[1:])} local" if cfg[1:] else "")
        sus.pune(P.text(text, x, -170 * P.k, TEXT, ancora, strat="armare", aldin=True, id_=f"text-{i}-{k}",
                        tinta=cheie("armare", i, k)))
    for k, x, ancora in capete:
        r = raport_sectiune(rezultat, k, "M_Rd / M_Ed = ")
        if not r:
            continue
        t = P.text(r["text"], x, -320 * P.k, TEXT_MIC, ancora, strat="rapoarte", rol="raport", ordine=O_RAPOARTE,
                   stare=r["stare"], numar=r["numar"], aldin=True, id_=f"raport-{i}-{k}", tinta=cheie("raport", i, k))
        red = redistribuire_sectiune(rezultat, k)
        nota = None
        if red:
            ce = (f"cedează ΔM = {red['deficit']:.1f} kNm către {red['cu']}" if red["rol"] == "cedeaza"
                  else f"preia ΔM = {red['deficit']:.1f} kNm de la {red['cu']}")
            loc = "între reazeme (ales)" if red.get("manual") else "pe reazemul comun"
            nota = P.text(f"redistribuire {loc}: {ce}", x, -450 * P.k, TEXT_MIC * 0.85, ancora, strat="redistribuire",
                          ordine=O_SAGETI, stare="redistribuire", id_=f"nota-{i}-{k}")
        sus.pune(t, nota)


def _etichete_jos(P: Plansa, jos: Asezare, g: Geometrie, i: int, cx: float, intrari: dict,
                  rezultat: dict | None) -> None:
    jos.pune(P.text(f"jos: {text_armare(g.arm['jos'])}", cx, g.h + 240 + 190 * P.k, TEXT, "centru", strat="armare", aldin=True,
                    id_=f"text-{i}-jos", tinta=cheie("armare", i, "jos")))
    r = raport_sectiune(rezultat, "jos", "M_Rd / M_Ed = ")
    if r:
        jos.pune(P.text(r["text"], cx, g.h + 240 + 330 * P.k, TEXT_MIC, "centru", strat="rapoarte", rol="raport",
                        ordine=O_RAPOARTE, stare=r["stare"], numar=r["numar"], aldin=True, id_=f"raport-{i}-jos",
                        tinta=cheie("raport", i, "jos")))
    for text in linii_etrieri(intrari):
        jos.pune(P.text(text, cx, g.h + 240 + 470 * P.k, TEXT_MIC, "centru", strat="etrieri",
                        id_=f"text-{i}-etrieri", tinta=cheie("etrieri", i)))
    if g.inclinate:
        jos.pune(P.text(A.text_inclinate(g), cx, g.h + 240 + 600 * P.k, TEXT_MIC, "centru", strat="inclinate",
                        id_=f"text-{i}-inclinate", tinta=cheie("inclinate", i)))


def deschidere(grinda: GrindaProiect, i: int, transferuri=(), *, cu_sectiuni: bool = True, titlu: bool = True,
               scara: float | None = None) -> Desen:
    """Elevația deschiderii `i` (0, 1, …). `transferuri`: rezultatul `redistribuire.analizeaza`, pentru ΔM;
    `titlu` = False: fără titlu și notă; `scara` = mărimea textelor și a secțiunilor (implicit după lungime)."""
    d = grinda.deschideri[i]
    g = Geometrie(d, grinda.materiale)
    k0 = min(max(g.L / 5500, 1.0), 1.7)
    k = scara or k0
    marire = sectiune.SCARA * max(k0 * k0 / k, 1.0)  # secțiunile lasă loc textelor mai mari
    P = Plansa("deschidere", k)
    f_st, f_dr = g.fete(0.0)
    cx, stanga = (f_st + f_dr) / 2, -g.st_out
    continue_ = fete_rand1_continuu(grinda, i)
    A.reazem(P, stanga, f_st, g.h, g.tip_st, f"reazem-{i}")
    A.reazem(P, f_dr, g.L + g.dr_out, g.h, g.tip_dr, f"reazem-{i + 1}")
    A.beton(P, i, f_st, f_dr, g.h)
    A.zone(P, i, f_st, f_dr, g.h, stanga, g.L + g.dr_out)
    A.etrieri(P, g, i, f_st, f_dr)
    A.bare_jos(P, g, i, 0.0)
    A.bare_reazem(P, g, i, "st", f_st, continua_rand1="st" in continue_)
    A.bare_reazem(P, g, i, "dr", f_dr, continua_rand1="dr" in continue_)
    A.bare_inclinate(P, g, i, f_st, f_dr)

    sus, jos = (Asezare(k, sens, P.reazeme()) for sens in (-1, +1))
    _etichete_sus(P, sus, g, i, f_st, f_dr, continue_, d.rezultat)
    _etichete_jos(P, jos, g, i, cx, d.intrari, d.rezultat)
    redistribuiri.deseneaza(P, sus, grinda, [i], transferuri)

    y = max(g.h + A.JOS_REAZEM, jos.jos) + 260 * k
    P.cota(f_st, f_dr, y, f"L₀ = {g.L0 / 1000:.3f} m (lumina desenată)", TEXT_MIC, id_=f"cota-{i}-L0")
    P.cota(0.0, g.L, y + 270 * k, f"L = {g.L / 1000:.3f} m (ax la ax)", TEXT_MIC, id_=f"cota-{i}-L")
    P.text(f"h = {g.h:.0f}", stanga - 80, g.h / 2, TEXT_MIC, "dreapta", rol="cota", ordine=O_COTE, id_=f"cota-{i}-h")
    nume = f"Deschiderea {d.index} · {d.eticheta}" + (f" · {grinda.etaj}" if grinda.etaj else "")
    if titlu:
        varf = min(sus.sus, -A.SUS_REAZEM)
        P.text(nume, stanga, varf - 330 * k, TEXT * 1.4, rol="titlu", aldin=True, id_="titlu")
        P.text(f"b × h = {g.b:.0f} × {g.h:.0f} mm · {grinda.materiale.get('beton', '')} · c_sup / c_inf = "
               f"{g.c_sup:g} / {g.c_inf:g} mm", stanga, varf - 160 * k, TEXT_MIC, rol="nota", id_="subtitlu")
    if cu_sectiuni:
        for nr, x in enumerate((f_st + max(g.h * 0.6, 250), cx, f_dr - max(g.h * 0.6, 250)), start=1):
            P.linie(x, g.h + 60, x, g.h + 220, 8, "cote", "cota", O_COTE, id_=f"semn-{nr}")
            P.text(str(nr), x + 45 * k, g.h + 180, TEXT_MIC, rol="cota", ordine=O_COTE, aldin=True, id_=f"semn-{nr}-text")
        y = sectiune.deseneaza(P, g, i, g.L / 2, y + 750 * k, max(g.L / 3, g.b * marire + 900 * k, 1250 * k), d.rezultat, marire)
        if titlu:
            P.text(NOTA, stanga, y, TEXT_MIC * 0.9, rol="nota", ordine=O_COTE, id_="nota")
    return P.desen(nume)
