"""Valorile așteptate ale importului, calculate din eforturile brute ETABS fără codul programului.

Etalonul (vezi tests/captura_etabs.py) conține, pe fiecare bară, coordonatele capetelor, secțiunea și rândurile
FrameForce din cele două combinații. Aici se reconstituie, pentru o deschidere importată, ce ar trebui să conțină
proiectul:
- poziția stațiilor de-a lungul lanțului, din coordonatele globale (independent de sensul I–J al barei);
- capetele deschiderii = prima și ultima stație de ieșire (fața reazemului, unde ETABS raportează după offset);
- M3 maxim / minim la fiecare capăt, M3 maxim pe toată deschiderea, |V2| din combinația gravitațională la capete;
- b, h din secțiune, L ax la ax din capetele barelor, lumina dintre prima și ultima stație.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TOL_POZ = 1e-4  # m


@dataclass(frozen=True)
class Asteptat:
    b: float
    h: float
    L_ax: float
    lumina: float
    M_max_I: float
    M_min_I: float
    M_max_J: float
    M_min_J: float
    M_max: float  # pe toată deschiderea
    V_G_I: float  # |V2|
    V_G_J: float


def bare_reale(etalon: dict, etaj: str) -> set[str]:
    """Grinzile de pe etaj care trebuie calculate: orientare Beam, fără secțiunile „dummy”."""
    return {n for n, b in etalon["bare"].items()
            if b["etaj"] == etaj and b["orientare"] == 2 and not b["sectiune"].lower().startswith("dummy")}


def _axa(pozitie) -> tuple[tuple[float, float], tuple[float, float]]:
    (x0, y0), (x1, y1) = pozitie
    lung = math.hypot(x1 - x0, y1 - y0)
    return (x0, y0), ((x1 - x0) / lung, (y1 - y0) / lung)


def asteptat(etalon: dict, bare: list[str], pozitie, seism: str, grav: str) -> Asteptat:
    """`bare` – numele unice ETABS ale barelor deschiderii; `pozitie` – capetele lanțului în plan [m]."""
    (x0, y0), (ux, uy) = _axa(pozitie)

    def x_global(c):
        return (c[0] - x0) * ux + (c[1] - y0) * uy

    capete, randuri = [], {seism: [], grav: []}
    for n in bare:
        b = etalon["bare"][n]
        ci, cj = b["ci"], b["cj"]
        lung = math.dist(ci, cj)
        capete += [x_global(ci), x_global(cj)]
        for combo in (seism, grav):
            for r in etalon["eforturi"][n][combo]:
                t = r["statie"] / lung
                punct = [ci[k] + (cj[k] - ci[k]) * t for k in range(3)]
                randuri[combo].append({**r, "x": x_global(punct)})
    xs = [r["x"] for r in randuri[seism]]
    xa, xb = min(xs), max(xs)
    la = lambda combo, x: [r for r in randuri[combo] if abs(r["x"] - x) <= TOL_POZ]  # noqa: E731
    sect = [etalon["sectiuni"][etalon["bare"][n]["sectiune"]] for n in bare]
    return Asteptat(
        b=min(s["b"] for s in sect) * 1000, h=min(s["h"] for s in sect) * 1000,
        L_ax=max(capete) - min(capete), lumina=xb - xa,
        M_max_I=max(r["M3"] for r in la(seism, xa)), M_min_I=min(r["M3"] for r in la(seism, xa)),
        M_max_J=max(r["M3"] for r in la(seism, xb)), M_min_J=min(r["M3"] for r in la(seism, xb)),
        M_max=max(r["M3"] for r in randuri[seism]),
        V_G_I=max(abs(r["V2"]) for r in la(grav, xa)), V_G_J=max(abs(r["V2"]) for r in la(grav, xb)),
    )


def din_proiect(d) -> dict:
    """Aceleași mărimi, citite din deschiderea importată (`DeschidereProiect`)."""
    x, ef = d.intrari, d.intrari["eforturi"]
    from beam_calculator.proiect import lungime_ax
    return {
        "b": x["b"], "h": x["h"], "L_ax": lungime_ax(x), "lumina": d.lumina(),
        "M_max_I": ef["I"]["M_max"], "M_min_I": ef["I"]["M_min"],
        "M_max_J": ef["J"]["M_max"], "M_min_J": ef["J"]["M_min"],
        "M_max": max(ef["I"]["M_max"], ef["camp"]["M_max"], ef["J"]["M_max"]),
        "V_G_I": abs(ef["I"]["V_G"]), "V_G_J": abs(ef["J"]["V_G"]),
    }


REAZEM_MAX = 0.6  # m, cea mai mare jumătate de reazem din proiect (stâlp 40×120)


def diferente(d, etalon: dict, pozitie, seism: str, grav: str, rel: float = 1e-6) -> dict[str, tuple]:
    """{mărime: (proiect, așteptat)} pentru valorile care diferă peste toleranță.

    Lumina: ETABS dă eforturile de la fața offsetului; fără offset (grinda intră în perete), stațiile ajung la ax, iar
    lumina de calcul (P 100-1: l_cl, față la față) e mai mică cu porțiunea din reazem. Se cere deci
    distanța dintre stații − 2·REAZEM_MAX ≤ lumina ≤ distanța dintre stații."""
    a = asteptat(etalon, d.nume.split("+"), pozitie, seism, grav).__dict__
    p = din_proiect(d)
    out = {k: (p[k], a[k]) for k in a if k != "lumina"
           and not math.isclose(p[k], a[k], rel_tol=rel, abs_tol=1e-6)}
    if not a["lumina"] - 2 * REAZEM_MAX - 1e-6 <= p["lumina"] <= a["lumina"] + 1e-6:
        out["lumina"] = (p["lumina"], a["lumina"])
    return out


# ---------------------------------------------------------------- continuitatea, din geometria ETABS


SIN_COLINIAR = math.sin(math.radians(5))  # clădirea e ortogonală; 5° separă clar barele coliniare de rest
TOL = 1e-3  # m


@dataclass
class Legatura:
    """Ce se află între două grinzi reale succesive de pe aceeași linie."""
    etaj: str
    a: str  # etichete
    b: str
    reazem: str  # stâlp / perete / grindă / nimic / punte fără perete
    traversat: float  # m, lungimea peretelui pe axa grinzii (0 dacă nu e perete)
    punti: tuple  # etichetele barelor dummy dintre ele
    continua: bool


def _xy(p):
    return (round(p[0], 3), round(p[1], 3))


def _dir(b):
    dx, dy = b["cj"][0] - b["ci"][0], b["cj"][1] - b["ci"][1]
    L = math.hypot(dx, dy)
    return dx / L, dy / L, L


def _amprente(etalon: dict, etaj: str):
    """Amprentele în plan (tip, colțul A, axa e, lungimea în lungul lui e, grosimea) pentru stâlpi și pereți."""
    out = []
    for b in etalon["bare"].values():
        if b["etaj"] == etaj and b["orientare"] == 1:
            s = etalon["sectiuni"][b["sectiune"]]
            u = math.radians(b.get("unghi", 0.0))
            e = (math.cos(u), math.sin(u))  # axa locală 2: t3 (= h) în lungul ei, t2 (= b) transversal
            A = (b["ci"][0] - e[0] * s["h"] / 2, b["ci"][1] - e[1] * s["h"] / 2)
            out.append(("stâlp", A, e, s["h"], s["b"]))
    for w in etalon.get("pereti", {}).values():
        if w["etaj"] != etaj:
            continue
        z = min(p[2] for p in w["puncte"])
        jos = sorted({_xy(p) for p in w["puncte"] if abs(p[2] - z) < TOL})
        if len(jos) != 2:
            continue
        (x1, y1), (x2, y2) = jos
        L = math.hypot(x2 - x1, y2 - y1)
        out.append(("perete", (x1, y1), ((x2 - x1) / L, (y2 - y1) / L), L, w["grosime"]))
    return out


def _interval(am, P, u):
    """Intervalul de λ pentru care P + λ·u e în amprenta `am`, sau None."""
    _, A, e, L, t = am
    n = (-e[1], e[0])
    s0 = (P[0] - A[0]) * e[0] + (P[1] - A[1]) * e[1]
    n0 = (P[0] - A[0]) * n[0] + (P[1] - A[1]) * n[1]
    lo, hi = -math.inf, math.inf
    for p0, dp, a, b in ((s0, u[0] * e[0] + u[1] * e[1], 0.0, L), (n0, u[0] * n[0] + u[1] * n[1], -t / 2, t / 2)):
        if abs(dp) < 1e-12:
            if not a - TOL <= p0 <= b + TOL:
                return None
            continue
        l1, l2 = sorted(((a - p0) / dp, (b - p0) / dp))
        lo, hi = max(lo, l1), min(hi, l2)
    return (lo, hi) if hi >= lo - TOL else None


def _contine(am, P) -> bool:
    i = _interval(am, P, (1.0, 0.0))
    return i is not None and i[0] <= TOL and i[1] >= -TOL


def _traversat(amprente, P, u, a: float, b: float) -> float:
    """Lungimea pe axă a pereților care ating porțiunea [a, b], reuniți cât timp se ating unii pe alții."""
    intervale = [i for am in amprente if am[0] == "perete" and (i := _interval(am, P, u))]
    lo, hi, atins, schimbat = a, b, False, True
    folosite = [False] * len(intervale)
    while schimbat:
        schimbat = False
        for k, (x, y) in enumerate(intervale):
            if not folosite[k] and x <= hi + TOL and y >= lo - TOL:
                folosite[k] = schimbat = atins = True
                lo, hi = min(lo, x), max(hi, y)
    return hi - lo if atins else 0.0


def lanturi_asteptate(etalon: dict, etaj: str, perete_max: float = 1.0) -> tuple[list[tuple[str, ...]], list[Legatura]]:
    """Lanțurile de grinzi reale după regula proiectantului: continuitate peste stâlpi și peste pereți traversați pe
    mai puțin de `perete_max`; reazemele pe grinzi separă. Barele dummy contează doar ca punți peste pereți."""
    bare = {n: b for n, b in etalon["bare"].items() if b["etaj"] == etaj and b["orientare"] == 2}
    reale = bare_reale(etalon, etaj)
    amprente = _amprente(etalon, etaj)
    noduri: dict = {}
    for n, b in bare.items():
        for capat in ("ci", "cj"):
            noduri.setdefault(_xy(b[capat]), []).append(n)

    def capete(n):
        return _xy(bare[n]["ci"]), _xy(bare[n]["cj"])

    def vecin(n, nod):
        """Bara coliniară cu `n` care pleacă din același nod."""
        ux, uy, _ = _dir(bare[n])
        out = [m for m in noduri[nod]
               if m != n and abs(ux * _dir(bare[m])[1] - uy * _dir(bare[m])[0]) < SIN_COLINIAR]
        return out[0] if len(out) == 1 else None

    def alt_capat(n, nod):
        i, j = capete(n)
        return j if i == nod else i

    vazute, linii = set(), []
    for n in bare:
        if n in vazute:
            continue
        sir, nod = [n], capete(n)[0]
        while (m := vecin(sir[0], nod)) and m not in sir:
            sir.insert(0, m)
            nod = alt_capat(m, nod)
        nod = capete(n)[1]
        while (m := vecin(sir[-1], nod)) and m not in sir:
            sir.append(m)
            nod = alt_capat(m, nod)
        vazute.update(sir)
        linii.append(sir)

    lanturi, legaturi = [], []
    for sir in linii:
        idx = [i for i, n in enumerate(sir) if n in reale]
        if not idx:
            continue
        lant = [sir[idx[0]]]
        for i, j in zip(idx, idx[1:]):
            a, b = sir[i], sir[j]
            punti = sir[i + 1:j]
            comun = (set(capete(a)) & set(capete(sir[i + 1]))).pop()
            ux, uy, _ = _dir(bare[a])
            sens = 1 if (comun[0] - bare[a]["ci"][0]) * ux + (comun[1] - bare[a]["ci"][1]) * uy > 0 else -1
            u = (ux * sens, uy * sens)  # de la `a` spre `b`
            continua, reazem, traversat = True, "nimic", 0.0
            if punti:
                lung = sum(_dir(bare[p])[2] for p in punti)
                acoperite = all(
                    any(_contine(am, ((bare[p]["ci"][0] + bare[p]["cj"][0]) / 2, (bare[p]["ci"][1] + bare[p]["cj"][1]) / 2))
                        for am in amprente if am[0] == "perete") for p in punti)
                traversat = max(lung, _traversat(amprente, comun, u, 0.0, lung))
                reazem = "perete" if acoperite else "punte fără perete"
                continua = acoperite and traversat < perete_max - 1e-9
            elif any(am[0] == "stâlp" and _contine(am, comun) for am in amprente):
                reazem = "stâlp"
            elif any(am[0] == "perete" and _contine(am, comun) for am in amprente):
                reazem = "perete"
                traversat = _traversat(amprente, comun, u, 0.0, 0.0)
                continua = traversat < perete_max - 1e-9
            elif len(noduri[comun]) > 2:
                reazem, continua = "grindă", False
            legaturi.append(Legatura(etaj, bare[a]["eticheta"], bare[b]["eticheta"], reazem, round(traversat, 4),
                                     tuple(bare[p]["eticheta"] for p in punti), continua))
            if continua:
                lant.append(b)
            else:
                lanturi.append(tuple(bare[x]["eticheta"] for x in lant))
                lant = [b]
        lanturi.append(tuple(bare[x]["eticheta"] for x in lant))
    return lanturi, legaturi
