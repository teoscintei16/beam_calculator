"""Redistribuirea momentelor din reazeme în câmp (pe aceeași deschidere).

Opțiune a regulilor de armare (`Reguli.redistribuire_camp`, implicit **oprită**; grupul „Redistribuire în câmp”):

- momentul negativ de pe reazem se reduce cu δ (fracțiune, implicit cel mult 10 %); diagrama coboară pe reazeme și
  crește în câmp – echilibrul deschiderii cu aceleași încărcări: reducerea |M_I| cu δ_I·|M_I| ridică diagrama cu
  δ_I·|M_I|·(1 − x/L), deci la mijloc cu δ_I·|M_I| / 2 (analog la J). Câmpul se dimensionează la
  M_câmp + max((δ_I·|M_I| + δ_J·|M_J|) / 2, (s − 1)·|M_câmp|), unde s = suprarezistența minimă în câmp (implicit 1.10:
  „aport de 10 %”). Suma de la ambele capete e acoperitoare (pe un sens seismic doar un capăt e negativ);
- momentele pozitive de pe reazeme rămân neschimbate (acoperitor);
- ductilitatea (SR EN 1992-1-1, 5.5 (4), oțel clasa B / C): 1 − δ ≥ k1 + k2·xu/d și 1 − δ ≥ 0.70, cu k1 = 0.44,
  k2 = 1.25·(0.6 + 0.0014 / εcu2) (= 1.25 pentru fck ≤ 50); xu din armătura întinsă minus cea comprimată (armătura
  de jos, presupusă curgând) – o verifică `calcul.calculeaza`;
- două moduri: **la cerere** – grinda nu se poate arma; propunerea calculează δ minim pe fiecare reazem deficitar
  (MEd > MRd,max), rotunjit în sus la pas, ≤ limita; **din start** – toate reazemele pornesc cu δ = procentul de
  start (implicit 5 %), apoi optimizarea;
- pe un reazem interior (armătura de sus comună) ambele fețe primesc același δ;
- se scrie în `intrari["redistribuire_camp"]` = {"I": δ_I, "J": δ_J, "suprarezistenta": s, "sursa": "start" /
  "necesar"} și o aplică `proiect.date_grinda` (după redistribuirea pe verticală).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TOL = 1e-9
DELTA_MAXIM = 0.20  # plafonul regulii (SR EN 1992-1-1 admite până la 30 % la oțel B / C, cu ductilitatea verificată)
K5 = 0.70  # SR EN 1992-1-1, 5.5 (4): oțel clasa B sau C


@dataclass
class Setari:
    activa: bool = False
    limita: float = 0.10
    din_start: bool = False
    procent_start: float = 0.05
    suprarezistenta: float = 1.10
    pas: float = 0.01

    @classmethod
    def din_reguli(cls, reguli) -> "Setari":
        return cls(
            activa=bool(getattr(reguli, "redistribuire_camp", False)),
            limita=min(float(getattr(reguli, "redistribuire_camp_limita", 0.10)), DELTA_MAXIM),
            din_start=bool(getattr(reguli, "redistribuire_camp_din_start", False)),
            procent_start=min(float(getattr(reguli, "redistribuire_camp_procent_start", 0.05)), DELTA_MAXIM),
            suprarezistenta=max(float(getattr(reguli, "redistribuire_camp_suprarezistenta", 1.10)), 1.0),
            pas=max(float(getattr(reguli, "redistribuire_camp_pas", 0.01)), 0.001),
        )


# ---------------------------------------------------------------- datele unei deschideri


def citeste(intrari: dict) -> dict | None:
    v = intrari.get("redistribuire_camp")
    if not isinstance(v, dict):
        return None
    try:
        dI, dJ = float(v.get("I", 0) or 0), float(v.get("J", 0) or 0)
    except (TypeError, ValueError):
        return None
    if dI <= TOL and dJ <= TOL:
        return None
    return {"I": dI, "J": dJ, "suprarezistenta": float(v.get("suprarezistenta", 1.0) or 1.0),
            "sursa": str(v.get("sursa", ""))}


def factori(intrari: dict) -> tuple[float, float]:
    """(δ_I, δ_J); (0, 0) = fără."""
    v = citeste(intrari)
    return (v["I"], v["J"]) if v else (0.0, 0.0)


def momente(M_min_0: float, M_min_L: float, M_camp: float, intrari: dict) -> tuple[float, float, float, float]:
    """(M_min_0, M_min_L, M_câmp, ΔM_câmp) după redistribuire. Doar momentele negative de pe reazeme se reduc."""
    v = citeste(intrari)
    if not v:
        return M_min_0, M_min_L, M_camp, 0.0
    neg0, negL = max(-M_min_0, 0.0), max(-M_min_L, 0.0)
    dM_ech = (v["I"] * neg0 + v["J"] * negL) / 2
    dM = max(dM_ech, (v["suprarezistenta"] - 1.0) * abs(M_camp))
    return M_min_0 + v["I"] * neg0, M_min_L + v["J"] * negL, M_camp + dM, dM


def delta_minim_ductilitate(fck: float, xu_d: float) -> float:
    """1 − δ minim (raportul momentelor după / înainte) admis de SR EN 1992-1-1, 5.5 (4), oțel B / C."""
    if fck <= 50:
        k1, k2 = 0.44, 1.25
    else:
        ecu2 = (2.6 + 35 * ((90 - fck) / 100) ** 4) / 1000
        k1, k2 = 0.54, 1.25 * (0.6 + 0.0014 / ecu2)
    return max(k1 + k2 * max(xu_d, 0.0), K5)


# ---------------------------------------------------------------- grinda


def sterge(g) -> None:
    for d in g.deschideri:
        d.intrari["redistribuire_camp"] = None


def are(g) -> bool:
    return any(citeste(d.intrari) for d in g.deschideri)


def _reazeme_comune(g) -> list[tuple[int, int]]:
    """Perechile (deschiderea j, j + 1) cu reazem interior comun (armătura de sus trece)."""
    return [(j, j + 1) for j in range(len(g.deschideri) - 1)]


def seteaza(g, delte: list[tuple[float, float]], s: Setari, sursa: str) -> None:
    """Scrie δ pe deschideri; pe reazemele interioare ambele fețe primesc maximul."""
    delte = [list(x) for x in delte]
    for j, k in _reazeme_comune(g):
        m = max(delte[j][1], delte[k][0])
        delte[j][1] = delte[k][0] = m
    for d, (dI, dJ) in zip(g.deschideri, delte):
        d.intrari["redistribuire_camp"] = ({"I": round(dI, 4), "J": round(dJ, 4), "suprarezistenta": s.suprarezistenta,
                                            "sursa": sursa} if dI > TOL or dJ > TOL else None)


def start(g, s: Setari) -> None:
    """Modul „din start”: δ = procentul de start pe toate reazemele cu moment negativ."""
    delte = []
    for d in g.deschideri:
        ef = d.intrari["eforturi"]
        delte.append((s.procent_start if float(ef["I"]["M_min"]) < 0 else 0.0,
                      s.procent_start if float(ef["J"]["M_min"]) < 0 else 0.0))
    seteaza(g, delte, s, "start")


def _rotunjit_sus(x: float, pas: float) -> float:
    return math.ceil(x / pas - 1e-6) * pas


def necesar(g, reguli, s: Setari) -> tuple[list[tuple[float, float]] | None, list[str]]:
    """δ minim pe fiecare reazem cu MEd > MRd,max (peste δ existent), ca listă pe deschideri; None + motivele dacă
    unul ar depăși limita. Capacitatea maximă vine din motorul de propunere (toate profilele)."""
    from .calcul import momente_de_calcul
    from .proiect import date_grinda
    from .redistribuire_verticala import capacitate_maxima

    cap = capacitate_maxima(g, reguli)
    out, motive, schimbat = [], [], False
    fete = {"I": "st", "J": "dr"}
    for j, d in enumerate(g.deschideri):
        x = d.intrari
        dI0, dJ0 = factori(x)
        salvat = x.get("redistribuire_camp")
        x["redistribuire_camp"] = None  # MEd fără redistribuirea în câmp (dar cu cea pe verticală)
        try:
            M = momente_de_calcul(date_grinda(x, g.materiale, d.eticheta, d.lumina()))
        finally:
            x["redistribuire_camp"] = salvat
        nou = []
        for cap_, d0 in (("I", dI0), ("J", dJ0)):
            fata = fete[cap_]
            MEd, MRd = M[fata], cap[j].get(fata, 0.0)
            dn = d0
            if MEd > TOL and MRd < MEd * (1 - d0) - 1e-6:
                dn = _rotunjit_sus(1 - MRd / MEd, s.pas)
                schimbat = True
                if dn > s.limita + 1e-9:
                    motive.append(f"{d.eticheta or f'D{j + 1}'} reazemul {'stâng' if cap_ == 'I' else 'drept'}: ar "
                                  f"trebui δ = {dn:.0%} (MRd,max = {MRd:.0f} < MEd = {MEd:.0f} kNm), peste limita de "
                                  f"{s.limita:.0%}")
            nou.append(dn)
        out.append((nou[0], nou[1]))
    if motive or not schimbat:
        return None, motive
    return out, []


def text(g) -> list[str]:
    L = []
    for j, d in enumerate(g.deschideri):
        v = citeste(d.intrari)
        if v:
            L.append(f"{d.eticheta or f'D{j + 1}'}: momentul negativ redus cu {v['I']:.0%} la stânga și {v['J']:.0%} la "
                     f"dreapta, câmpul preia (suprarezistență minimă {v['suprarezistenta']:.2f})"
                     + (" – din start" if v["sursa"] == "start" else ""))
    return L
