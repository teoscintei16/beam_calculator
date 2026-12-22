"""Schițele redistribuirilor, ca SVG (fără Qt – raportul, dialogurile și CLI-ul le folosesc la fel):

- `svg_elevatie` – elevația grinzii pe etaje (redistribuirea pe verticală): fiecare etaj al ferestrei cu grinda,
  reazemele, factorul pe fiecare deschidere și sens seismic și momentul cedat / preluat (ΔS); roșu = cedează,
  verde = preia, gri = neschimbat;
- `svg_camp` – diagrama momentelor unei deschideri înainte (punctat) și după redistribuirea reazem → câmp (plin):
  momentele negative de pe reazeme coboară, câmpul crește. Momentele se desenează pe fibra întinsă (negative sus).
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field

CULORI = {"cedeaza": "#c0392b", "preia": "#1e8449", "fara": "#7f8c8d", "grinda": "#34495e", "stalp": "#95a5a6",
          "inainte": "#95a5a6", "dupa": "#1f5fa8", "camp": "#1e8449", "text": "#222222", "fundal": "#ffffff"}
FONT = "font-family='Segoe UI, Arial, sans-serif'"


def _t(x: float, y: float, s: str, marime: int = 12, culoare: str = CULORI["text"], ancora: str = "start",
       gros: bool = False) -> str:
    return (f"<text x='{x:.1f}' y='{y:.1f}' {FONT} font-size='{marime}' fill='{culoare}' text-anchor='{ancora}'"
            + (" font-weight='bold'" if gros else "") + f">{html.escape(s)}</text>")


def _svg(latime: float, inaltime: float, corp: list[str]) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{latime:.0f}' height='{inaltime:.0f}' "
            f"viewBox='0 0 {latime:.0f} {inaltime:.0f}'><rect width='100%' height='100%' fill='{CULORI['fundal']}'/>"
            + "".join(corp) + "</svg>")


# ---------------------------------------------------------------- elevația (verticală)


@dataclass
class Celula:
    k: float = 1.0
    dS: float = 0.0  # kNm, + = preia
    rol: str = "fara"  # cedeaza / preia / fara
    lipsa: float = 0.0  # kNm, deficitul pe care nu îl poate prelua nimeni (analiza fără soluție)


@dataclass
class Rand:
    etaj: str
    dz: int
    L: list[float]
    celule: list[dict[str, Celula]] = field(default_factory=list)  # pe deschideri: sens → Celula
    tinta: bool = False
    grinda: object = None  # `GrindaProiect` a rândului


def randuri_analiza(an) -> list[Rand]:
    """Rândurile elevației dintr-o analiză (`redistribuire_verticala.AnalizaVerticala`) – redistribuirea propusă."""
    g = an.grinda
    randuri: dict[int, Rand] = {}
    for a in an.sensuri:
        for m in a.membri:
            r = randuri.setdefault(id(m.grinda), Rand(m.etaj, m.dz, [float(d.intrari["L"]) for d in m.grinda.deschideri],
                                                     [{} for _ in m.grinda.deschideri], m.grinda is g, m.grinda))
            if not a.necesar:
                continue
            rol = ("cedeaza" if m is a.tinta or m in a.cedeaza else "preia" if m in a.donatori and m.dk > 1e-6
                   else "fara")
            r.celule[a.deschidere][a.sens] = Celula(m.k, m.dk * m.S, rol,
                                                    0.0 if a.ok or m is not a.tinta else a.deficit)
    if not randuri:
        randuri[id(g)] = Rand(g.etaj, 0, [float(d.intrari["L"]) for d in g.deschideri],
                              [{} for _ in g.deschideri], True, g)
    return sorted(randuri.values(), key=lambda r: -r.dz)


def randuri_proiect(pr, g, tip: str | None = None) -> list[Rand]:
    """Rândurile elevației din transferurile aplicate (factorii salvați) ai grinzilor aliniate cu `g`; `tip`: numai
    transferurile de un fel („verticala” / „plan”)."""
    from . import redistribuire_verticala as rv
    s = rv.Setari.din_reguli(_reguli(pr))
    randuri = [rand_aplicat(x, dz, x is g, tip) for x, dz in rv.stiva(pr, g, s, raza=max(rv.raza_maxima(s), 15))]
    return [r for r in randuri if r.tinta or any(r.celule)]


def rand_aplicat(x, dz: int = 0, tinta: bool = False, tip: str | None = None) -> Rand:
    """Rândul unei grinzi, din factorii salvați în ea."""
    from . import redistribuire_verticala as rv
    r = Rand(x.etaj, dz, [float(d.intrari["L"]) for d in x.deschideri], [{} for _ in x.deschideri], tinta, x)
    for celule, d in zip(r.celule, x.deschideri):
        for sens in rv.SENSURI:
            k = rv.factor(d.intrari, sens, doar_tip=tip)
            if abs(k - 1) > 1e-6:
                celule[sens] = Celula(k, (k - 1) * suma_momente(d.intrari, sens), "cedeaza" if k < 1 else "preia")
    return r


def suma_momente(intrari: dict, sens: str) -> float:
    """S = |M_I| + |M_J| pe un sens seismic, din calcul (kNm)."""
    from .redistribuire_verticala import FETE_SENS
    ef = intrari["eforturi"]
    return sum(abs(float(ef[c][m])) for _f, c, m in FETE_SENS[sens])


def _reguli(pr):
    from .propunere import Reguli
    return Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli()


def svg_elevatie(randuri: list[Rand], titlu: str = "") -> str:
    """Elevația: un rând pe etaj (de sus în jos), grinda cu deschiderile la scară și stâlpii între etaje."""
    if not randuri:
        return ""
    st, dr, sus = 90.0, 30.0, 46.0
    latime_grinda = 760.0
    h_rand = 92.0
    L_tot = max(sum(r.L) for r in randuri) or 1.0
    sc = latime_grinda / L_tot
    W = st + latime_grinda + dr
    H = sus + h_rand * len(randuri) + 58
    c = [_t(st, 22, titlu or "Redistribuire pe verticală – elevație", 15, gros=True),
         _t(st, 38, "factorul momentelor din seism pe fiecare deschidere: M− la J (sus) și M− la I (jos)", 11,
            CULORI["fara"])]
    for i, r in enumerate(randuri):
        y = sus + h_rand * i + 30  # axa grinzii
        c.append(_t(st - 12, y + 4, r.etaj, 14, CULORI["text"], "end", gros=r.tinta))
        c.append(_t(st - 12, y + 18, f"{r.dz:+d}" if r.dz else "țintă", 10, CULORI["fara"], "end"))
        x = st
        reazeme = [x]
        for L in r.L:
            x += L * sc
            reazeme.append(x)
        for xr in reazeme:  # stâlpii (până la etajul de dedesubt)
            c.append(f"<line x1='{xr:.1f}' y1='{y - 30:.1f}' x2='{xr:.1f}' y2='{y + h_rand - 30:.1f}' "
                     f"stroke='{CULORI['stalp']}' stroke-width='5'/>")
        c.append(f"<line x1='{st:.1f}' y1='{y:.1f}' x2='{reazeme[-1]:.1f}' y2='{y:.1f}' stroke='{CULORI['grinda']}' "
                 f"stroke-width='{8 if r.tinta else 6}'/>")
        for j in range(len(r.L)):
            xm = (reazeme[j] + reazeme[j + 1]) / 2
            for k_, (sens, dy) in enumerate((("J", -10), ("I", 24))):
                cel = r.celule[j].get(sens) if j < len(r.celule) else None
                if cel is None or (abs(cel.k - 1) < 1e-6 and cel.rol == "fara"):
                    c.append(_t(xm, y + dy, f"M−{sens}: 1.000", 11, CULORI["fara"], "middle"))
                    continue
                culoare = CULORI.get(cel.rol, CULORI["fara"])
                c.append(_t(xm, y + dy, f"M−{sens}: ×{cel.k:.3f} ({cel.dS:+.0f} kNm)", 12, culoare, "middle",
                            gros=cel.rol == "cedeaza"))
    y = H - 20
    for i, (rol, txt) in enumerate((("cedeaza", "cedează (nu se poate arma)"), ("preia", "preia (are rezervă)"),
                                    ("fara", "neschimbat"))):
        x = st + i * 230
        c.append(f"<rect x='{x:.1f}' y='{y - 10:.1f}' width='14' height='10' fill='{CULORI[rol]}'/>")
        c.append(_t(x + 20, y, txt, 11))
    return _svg(W, H, c)


# ---------------------------------------------------------------- diagrama (reazem → câmp)


def _parabola(x0: float, x1: float, y0: float, ym: float, y1: float, n: int = 24) -> list[tuple[float, float]]:
    """Parabola prin (x0, y0), (mijloc, ym), (x1, y1)."""
    pts = []
    for i in range(n + 1):
        t = i / n
        y = y0 * (1 - t) * (1 - 2 * t) + ym * 4 * t * (1 - t) + y1 * t * (2 * t - 1)
        pts.append((x0 + (x1 - x0) * t, y))
    return pts


def _cale(pts, culoare: str, punctat: bool, gros: float = 2.2) -> str:
    d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
    return (f"<path d='{d}' fill='none' stroke='{culoare}' stroke-width='{gros}'"
            + (" stroke-dasharray='6,4'" if punctat else "") + "/>")


def momente_deschidere(intrari: dict, cu_camp: bool = True) -> dict[str, float]:
    """Momentele înfășurătoarei (cu redistribuirea pe verticală; cu / fără cea în câmp)."""
    from .proiect import _factori_verticala
    from .redistribuire_camp import momente
    ef = intrari["eforturi"]
    kJ, kI = _factori_verticala(intrari)
    M = {"max0": ef["I"]["M_max"] * kJ, "maxL": ef["J"]["M_max"] * kI, "min0": ef["I"]["M_min"] * kI,
         "minL": ef["J"]["M_min"] * kJ, "maxc": ef["camp"]["M_max"], "minc": ef["camp"]["M_min"]}
    if cu_camp:
        M["min0"], M["minL"], M["maxc"], _ = momente(M["min0"], M["minL"], M["maxc"], intrari)
    return M


def svg_camp(intrari: dict, titlu: str = "") -> str:
    """Diagrama înfășurătoarei pe deschidere, înainte și după redistribuirea reazem → câmp."""
    from .redistribuire_camp import citeste
    v = citeste(intrari)
    a, b = momente_deschidere(intrari, False), momente_deschidere(intrari, True)
    W, H, st, dr = 760.0, 330.0, 70.0, 70.0
    y_axa = 175.0
    Mmax = max(abs(x) for x in list(a.values()) + list(b.values())) or 1.0
    sc = 120.0 / Mmax

    def y(M):  # momentul pozitiv (fibra de jos întinsă) în jos
        return y_axa + M * sc

    x0, x1 = st, W - dr
    c = [_t(st, 22, titlu or "Redistribuire reazem → câmp", 15, gros=True)]
    if v:
        c.append(_t(st, 40, f"δ = {v['I']:.0%} la stânga, {v['J']:.0%} la dreapta; câmpul ≥ "
                            f"{v['suprarezistenta']:.2f} × M câmp și echilibrul (δ·|M|/2)", 11, CULORI["fara"]))
    c.append(f"<line x1='{x0}' y1='{y_axa}' x2='{x1}' y2='{y_axa}' stroke='{CULORI['grinda']}' stroke-width='4'/>")
    for xr in (x0, x1):
        c.append(f"<line x1='{xr}' y1='{y_axa - 16}' x2='{xr}' y2='{y_axa + 16}' stroke='{CULORI['stalp']}' "
                 "stroke-width='6'/>")
    for M, culoare, punctat in ((a, CULORI["inainte"], True), (b, CULORI["dupa"], False)):
        c.append(_cale(_parabola(x0, x1, y(M["min0"]), y(M["minc"]), y(M["minL"])), culoare, punctat))
        c.append(_cale(_parabola(x0, x1, y(M["max0"]), y(M["maxc"]), y(M["maxL"])), culoare, punctat))
    xm = (x0 + x1) / 2
    for cheie, x, anc, dx in (("min0", x0, "end", -6), ("minL", x1, "start", 6)):
        c.append(_t(x + dx, y(a[cheie]) - 2, f"{a[cheie]:.0f}", 11, CULORI["inainte"], anc))
        if abs(b[cheie] - a[cheie]) > 0.05:
            c.append(_t(x + dx, y(b[cheie]) + 13, f"{b[cheie]:.0f}", 12, CULORI["dupa"], anc, gros=True))
    c.append(_t(xm, y(a["maxc"]) + 14, f"câmp {a['maxc']:.0f}", 11, CULORI["inainte"], "middle"))
    if abs(b["maxc"] - a["maxc"]) > 0.05:
        c.append(_t(xm, y(b["maxc"]) + 30, f"câmp {b['maxc']:.0f} (+{b['maxc'] - a['maxc']:.0f})", 12, CULORI["camp"],
                    "middle", gros=True))
    y_l = H - 18
    c.append(_cale([(st, y_l - 4), (st + 30, y_l - 4)], CULORI["inainte"], True))
    c.append(_t(st + 36, y_l, "din calcul", 11))
    c.append(_cale([(st + 140, y_l - 4), (st + 170, y_l - 4)], CULORI["dupa"], False))
    c.append(_t(st + 176, y_l, "după redistribuire (kNm, pe fibra întinsă: negative sus)", 11))
    return _svg(W, H, c)
