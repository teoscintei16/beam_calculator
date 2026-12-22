"""Secțiunile transversale 1-1 (reazem stânga), 2-2 (câmp) și 3-3 (reazem dreapta)."""

from __future__ import annotations

from .. import armare as arm
from ..proiect import GrindaProiect
from .etichete import TEXT, TEXT_MIC, raport_sectiune, text_armare
from .geometrie import Geometrie
from .primitive import O_BETON, O_COTE, O_ETRIERI, O_RAPOARTE, O_SUS, Desen, Plansa, cheie

SCARA = 2.0  # secțiunile sunt de două ori mai mari decât elevația
SECTIUNI_DESEN = (("1–1  reazem stânga", "st"), ("2–2  câmp", "jos"), ("3–3  reazem dreapta", "dr"))


def _rand(P: Plansa, g: Geometrie, i: int, vedere: str, fata: str, nr: int, cx: float, y: float,
          diametre: list[float], s: float) -> None:
    if not diametre:
        return
    c_lat, dmax, n = max(g.c_sup, g.c_inf), max(diametre), len(diametre)
    xs, xd = c_lat + g.Ow + dmax / 2, g.b - c_lat - g.Ow - dmax / 2
    for k, d in enumerate(diametre):
        x = (xs + xd) / 2 if n == 1 else xs + k * (xd - xs) / (n - 1)
        P.cerc(cx + (x - g.b / 2) * s, y, d / 2 * s, "armare", "bara", O_SUS,
               id_=f"sectiune-{i}-{vedere}-{fata}-{nr}-{k}", tinta=cheie("armare", i, fata))


def _sectiune(P: Plansa, g: Geometrie, i: int, cx: float, y0: float, titlu: str, vedere: str,
              rezultat: dict | None, s: float) -> None:
    k = P.k
    b, h = g.b * s, g.h * s
    x0 = cx - b / 2
    P.dreptunghi(x0, y0, x0 + b, y0 + h, 8, "beton", "beton", O_BETON, id_=f"sectiune-{i}-{vedere}")
    lat, sus, jos = max(g.c_sup, g.c_inf) + g.Ow / 2, g.c_sup + g.Ow / 2, g.c_inf + g.Ow / 2
    P.dreptunghi(x0 + lat * s, y0 + sus * s, x0 + b - lat * s, y0 + h - jos * s,
                 max(g.Ow * s, 8), "etrieri", "etrier", O_ETRIERI, raza=1.5 * g.Ow * s, plin=False,
                 id_=f"sectiune-{i}-{vedere}-etrier", tinta=cheie("etrieri", i))
    fete = [("jos", g.y_jos)] + ([(vedere, g.y_sus)] if vedere != "jos" else [])
    for fata, y_rand in fete:
        for nr, rand in enumerate(g.arm[fata], start=1):
            _rand(P, g, i, vedere, fata, nr, cx, y0 + y_rand(nr, g.arm[fata]) * s, arm.ordine_rand(rand), s)

    P.text(titlu, cx, y0 - 170 * k, TEXT, "centru", rol="titlu", aldin=True, id_=f"sectiune-{i}-{vedere}-titlu")
    P.text(f"{g.b:.0f}", cx, y0 + h + 110 * k, TEXT_MIC, "centru", rol="cota", ordine=O_COTE)
    P.text(f"{g.h:.0f}", x0 - 60 * k, y0 + h / 2, TEXT_MIC, "dreapta", rol="cota", ordine=O_COTE)
    y = y0 + h + 280 * k
    if vedere != "jos":
        P.text(f"sus: {text_armare(g.arm[vedere])}", cx, y, TEXT_MIC, "centru", strat="armare",
               id_=f"sectiune-{i}-{vedere}-sus", tinta=cheie("armare", i, vedere))
        y += 140 * k
    P.text(f"jos: {text_armare(g.arm['jos'])}", cx, y, TEXT_MIC, "centru", strat="armare",
           id_=f"sectiune-{i}-{vedere}-jos", tinta=cheie("armare", i, "jos"))
    r = raport_sectiune(rezultat, vedere, "M_Rd / M_Ed = ")
    if r:
        P.text(r["text"], cx, y0 + h + 580 * k, TEXT_MIC, "centru", strat="rapoarte", rol="raport", ordine=O_RAPOARTE,
               stare=r["stare"], numar=r["numar"], aldin=True, id_=f"sectiune-{i}-{vedere}-raport",
               tinta=cheie("raport", i, vedere))


def deseneaza(P: Plansa, g: Geometrie, i: int, centru: float, y: float, pas: float, rezultat: dict | None,
              s: float = SCARA) -> float:
    """Cele trei secțiuni, cu fața de sus la `y`; întoarce ordonata de sub ele. `s` = mărirea față de elevație."""
    for k, (titlu, vedere) in enumerate(SECTIUNI_DESEN):
        _sectiune(P, g, i, centru + (k - 1) * pas, y, titlu, vedere, rezultat, s)
    return y + g.h * s + 820 * P.k


def sectiuni(grinda: GrindaProiect, i: int) -> Desen:
    """Secțiunile 1-1, 2-2, 3-3 ale deschiderii `i` (0, 1, …), una lângă alta."""
    d = grinda.deschideri[i]
    P, g = Plansa("sectiuni"), Geometrie(d, grinda.materiale)
    deseneaza(P, g, i, 0.0, 0.0, max(g.b * SCARA + 700, 1500), d.rezultat)
    return P.desen(f"D{d.index} · {d.eticheta} · secțiuni")
