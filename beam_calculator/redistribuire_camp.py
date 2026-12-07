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
    return [(j, j + 1) for j in range(len(g.deschideri) - 1) if not g.deschideri[j + 1].separata_de_precedenta]


def seteaza(g, delte: list[tuple[float, float]], s: Setari, sursa: str) -> None:
    """Scrie δ pe deschideri; pe reazemele interioare ambele fețe primesc maximul."""
    delte = [list(x) for x in delte]
    for j, k in _reazeme_comune(g):
        m = max(delte[j][1], delte[k][0])
        delte[j][1] = delte[k][0] = m
    for d, (dI, dJ) in zip(g.deschideri, delte):
        d.intrari["redistribuire_camp"] = ({"I": round(dI, 4), "J": round(dJ, 4), "suprarezistenta": s.suprarezistenta,
                                            "sursa": sursa} if dI > TOL or dJ > TOL else None)


def seteaza_fata(g, i: int, cheie: str, valoare: float, s: Setari) -> list[int]:
    """δ ales manual pe fața `cheie` („st” / „dr”) a deschiderii i (0 = elimină); cu armătura continuă, și pe fața
    vecină a reazemului comun. Întoarce deschiderile atinse."""
    def scrie(j: int, cap_: str) -> None:
        x = g.deschideri[j].intrari
        w = dict(citeste(x) or {"I": 0.0, "J": 0.0, "suprarezistenta": s.suprarezistenta})
        w[cap_] = round(max(valoare, 0.0), 4)
        w["sursa"] = "manual"
        x["redistribuire_camp"] = w if (w["I"] > TOL or w["J"] > TOL) else None

    scrie(i, "I" if cheie == "st" else "J")
    atinse = [i]
    if g.armare_continua:
        if cheie == "dr" and i + 1 < len(g.deschideri) and not g.deschideri[i + 1].separata_de_precedenta:
            scrie(i + 1, "I")
            atinse.append(i + 1)
        elif cheie == "st" and i > 0 and not g.deschideri[i].separata_de_precedenta:
            scrie(i - 1, "J")
            atinse.append(i - 1)
    return atinse


def limita_fata(g, i: int, cheie: str, reguli) -> float:
    """δ maxim pe fața `cheie` a deschiderii i, din reguli (limita și reducerea combinată)."""
    from .redistribuire_verticala import REDUCERE_MAXIMA
    return _limita_fata(g.deschideri[i].intrari, "I" if cheie == "st" else "J", Setari.din_reguli(reguli),
                        float(getattr(reguli, "redistribuire_reducere_maxima", REDUCERE_MAXIMA)))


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


def _limita_fata(intrari: dict, cap_: str, s: Setari, reducere_max: float) -> float:
    """δ maxim pe fața capătului `cap_` („I” / „J”): limita regulii și reducerea combinată cu factorul redistribuirilor
    din seism al sensului cu moment negativ la acel capăt: k·(1 − δ) ≥ 1 − reducere_max."""
    from .redistribuire_verticala import factor
    k = factor(intrari, cap_)
    lim = s.limita
    if k < 1 - TOL:
        lim = min(lim, max(1 - (1 - reducere_max) / k, 0.0))
    return math.floor(lim / s.pas + 1e-6) * s.pas


def _acopera(MEd: list[float], MRd: list[float], delta: float, prag: float | None) -> bool:
    """Fețele unui reazem (una sau două, cu armătura comună) sunt acoperite la δ: fiecare MRd ≥ MEd·(1 − δ) sau, cu
    redistribuirea pe reazemul comun (pragul `prag`), fața deficitară are MRd / MEd·(1 − δ) ≥ prag și
    ΣMRd ≥ ΣMEd·(1 − δ)."""
    red = [M * (1 - delta) for M in MEd]
    if all(R >= E - 1e-6 for R, E in zip(MRd, red)):
        return True
    if prag is None or len(MEd) < 2:
        return False
    return (sum(MRd) >= sum(red) - 1e-6
            and all(R >= E - 1e-6 or R >= prag * E - 1e-6 for R, E in zip(MRd, red)))


def necesar(g, reguli, s: Setari, partial: bool = False) -> tuple[list[tuple[float, float]] | None, list[str]]:
    """δ minim pe fiecare reazem cu MEd > MRd,max (peste δ existent), ca listă pe deschideri; None + motivele dacă
    unul ar depăși limita. Capacitatea maximă vine din motorul de propunere (toate profilele). Pe un reazem
    interior ambele fețe au același δ și contează redistribuirea între fețe (`Reguli.redistribuire_reazem_comun`):
    deficitul unei fețe acoperit de surplusul celeilalte nu cere δ. Limita fiecărei fețe ține cont și de reducerea
    combinată cu redistribuirile din seism. `partial` (ordinea automată): δ se plafonează la limită în loc să eșueze
    (grinda rămâne deficitară, următoarea redistribuire continuă)."""
    from .calcul import momente_de_calcul
    from .proiect import date_grinda
    from .redistribuire_verticala import REDUCERE_MAXIMA, capacitate_maxima

    cap = capacitate_maxima(g, reguli)
    prag = (float(getattr(reguli, "raport_minim_redistribuire", 0.9))
            if getattr(reguli, "redistribuire_reazem_comun", True) and getattr(g, "armare_continua", True) else None)
    reducere = float(getattr(reguli, "redistribuire_reducere_maxima", REDUCERE_MAXIMA))
    n = len(g.deschideri)
    MEd, d0, lim = [], [], []
    for d in g.deschideri:
        x = d.intrari
        salvat = x.get("redistribuire_camp")
        x["redistribuire_camp"] = None  # MEd fără redistribuirea în câmp (dar cu cele din seism)
        try:
            M = momente_de_calcul(date_grinda(x, g.materiale, d.eticheta, d.lumina()))
        finally:
            x["redistribuire_camp"] = salvat
        MEd.append({"I": M["st"], "J": M["dr"]})
        d0.append(dict(zip(("I", "J"), factori(x))))
        lim.append({c: _limita_fata(x, c, s, reducere) for c in ("I", "J")})
    MRd = [{"I": cap[j].get("st", 0.0), "J": cap[j].get("dr", 0.0)} for j in range(n)]
    # reazemele: (fețele [(j, capăt)]); cele interioare au două fețe cu armătura comună
    reazeme = [[(0, "I")]]
    for j in range(1, n):
        fete = [(j - 1, "J"), (j, "I")]
        reazeme.extend([[f] for f in fete] if g.deschideri[j].separata_de_precedenta else [fete])
    reazeme.append([(n - 1, "J")])
    out = [dict(x) for x in d0]
    motive, schimbat = [], False
    for fete in reazeme:
        E = [MEd[j][c] for j, c in fete]
        R = [MRd[j][c] for j, c in fete]
        if all(e <= TOL for e in E):
            continue
        start = max(d0[j][c] for j, c in fete)
        L = min(lim[j][c] for j, c in fete)
        if _acopera(E, R, start, prag):
            continue
        delta, gasit = start, False
        while delta <= max(L, start) + 1e-9:
            if _acopera(E, R, delta, prag):
                gasit = True
                break
            delta = round(delta + s.pas, 6)
        nume = " / ".join(f"{g.deschideri[j].eticheta or f'D{j + 1}'} {'st' if c == 'I' else 'dr'}" for j, c in fete)
        if not gasit:
            necesar_ = max((1 - r / e) for r, e in zip(R, E) if e > TOL)
            motive.append(f"{nume}: ar trebui δ ≈ {necesar_:.0%} (MRd,max = {max(R):.0f} < MEd = {max(E):.0f} kNm), "
                          f"peste limita de {L:.0%}" + (" (redusă de redistribuirile din seism – reducerea "
                                                        "combinată)" if L < s.limita - 1e-9 else ""))
            if not partial:
                continue
            delta = max(L, start)
        for j, c in fete:
            out[j][c] = max(out[j][c], delta)
        schimbat = schimbat or delta > start + 1e-9
    if (motive and not partial) or not schimbat:
        return None, motive
    return [(x["I"], x["J"]) for x in out], motive if partial else []


def text(g) -> list[str]:
    L = []
    for j, d in enumerate(g.deschideri):
        v = citeste(d.intrari)
        if v:
            L.append(f"{d.eticheta or f'D{j + 1}'}: momentul negativ redus cu {v['I']:.0%} la stânga și {v['J']:.0%} la "
                     f"dreapta, câmpul preia (suprarezistență minimă {v['suprarezistenta']:.2f})"
                     + (" – din start" if v["sursa"] == "start" else ""))
    return L
