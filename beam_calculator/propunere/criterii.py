"""Criteriile de comparare a soluțiilor: metricile și comparatorul lexicografic.

Aceleași metrici servesc comparatorul local (o singură zonă, la ordonarea variantelor unei zone) și pe
cel global (toate zonele grinzii). Ordinea și activarea criteriilor sunt în `Reguli.criterii_simpla` /
`Reguli.criterii_continua`; utilizatorul le poate reordona, dezactiva și le poate schimba pragurile.
Toate metricile sunt „mai mic = mai bine”.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .. import armare as arm
from .reguli import Criteriu, Reguli

# cheie → (etichetă, descriere)
CRITERII: dict[str, tuple[str, str]] = {
    "familii": ("Familii distincte de armare",
                "Numărul de configurații distincte pe grindă (separat câmp / reazeme, dacă e bifat în reguli)."),
    "tranzitii": ("Schimbări consecutive de armare",
                  "De câte ori se schimbă armarea între zone vecine de același fel (reazem → reazem, câmp → câmp)."),
    "familii_rand1": ("Familii distincte pe rândul 1",
                      "Preferă aceeași armare de bază (rândul 1) pe toată grinda, cu suplimentări locale."),
    "tranzitii_rand1": ("Schimbări consecutive pe rândul 1",
                        "Ca „schimbări consecutive”, dar compară doar rândul 1: o bară suplimentară (rândul 2) doar pe "
                        "reazemul care o cere nu contează ca schimbare."),
    "randuri": ("Rânduri (total)", "Suma numărului de rânduri din toate zonele."),
    "diametru_max": ("Diametrul maxim",
                     "Câștigă diametrul maxim mai mic doar dacă diferența de bare totale e cel mult „prag” și "
                     "diametrele diferă cu cel puțin „trepte” trepte; altfel criteriul se sare."),
    "bare": ("Bare (total)", "Numărul total de bare."),
    "randuri_mixte": ("Rânduri mixte", "Numărul de rânduri cu două diametre."),
    "diametre_distincte": ("Diametre distincte", "Câte diametre diferite se folosesc."),
    "bare_rand2": ("Bare în rândul 2", "Total pe toate zonele."),
    "bare_rand3": ("Bare în rândul 3", "Total pe toate zonele."),
    "bare_secundare": ("Bare de diametru secundar", "Barele grupei a doua, pe rândurile mixte."),
    "simetrie": ("Asimetrie între zone similare",
                 "Perechile de zone simetrice (stânga–dreapta), cu aceeași secțiune și momente apropiate, care au "
                 "armări diferite."),
    "raport": ("MRd / MEd departe de 1", "Suma abaterilor |MRd/MEd − 1| (zonele cu MEd = 0 nu contează)."),
    "arie": ("As total", "Suma ariilor de armătură [mm²]."),
}


@dataclass(frozen=True)
class Stat:
    """Mărimile unei configurații, calculate o singură dată."""

    randuri: int
    bare: int
    dmax: float
    randuri_mixte: int
    diametre: frozenset
    bare_rand2: int
    bare_rand3: int
    bare_secundare: int
    rand1: tuple

    @classmethod
    def din(cls, cfg: arm.Configuratie) -> "Stat":
        return cls(
            randuri=len(cfg), bare=arm.bare(cfg), dmax=arm.diametru_max(cfg),
            randuri_mixte=sum(1 for r in cfg if arm.este_mixt(r)), diametre=frozenset(arm.diametre(cfg)),
            bare_rand2=arm.bare_rand(cfg[1]) if len(cfg) > 1 else 0,
            bare_rand3=arm.bare_rand(cfg[2]) if len(cfg) > 2 else 0,
            bare_secundare=sum(n for r in cfg if arm.este_mixt(r) for n, _ in r[1:]),
            rand1=cfg[0] if cfg else (),
        )


def metrici(alocare: list[tuple], perechi: list[tuple[int, int]] = (), separat_pe_tip: bool = True,
            secvente: list[list[int]] = ()) -> dict:
    """`alocare` – pe fiecare zonă fizică atribuită: (tip, Varianta, Stat), sau None dacă zona nu are încă
    armare (soluție parțială); `perechi` – indicii zonelor similare simetrice; `secvente` – șirurile de
    indici ale zonelor vecine (reazemele, câmpurile), pentru tranziții."""
    m = {k: 0 for k in CRITERII}
    m["arie"] = m["raport"] = 0.0
    m["dmax"] = 0.0
    familii: dict[str, set] = {}
    familii1: dict[str, set] = {}
    diam: set = set()
    m["zone"] = 0
    for x in alocare:
        if x is None:
            continue
        m["zone"] += 1
        tip, v, s = x
        cheie = tip if separat_pe_tip else "*"
        familii.setdefault(cheie, set()).add(v.cfg)
        familii1.setdefault(cheie, set()).add(s.rand1)
        m["randuri"] += s.randuri
        m["bare"] += s.bare
        m["dmax"] = max(m["dmax"], s.dmax)
        m["randuri_mixte"] += s.randuri_mixte
        diam |= s.diametre
        m["bare_rand2"] += s.bare_rand2
        m["bare_rand3"] += s.bare_rand3
        m["bare_secundare"] += s.bare_secundare
        r = v.raport
        if math.isfinite(r):
            m["raport"] += abs(r - 1)
        m["arie"] += v.As
    m["familii"] = sum(len(f) for f in familii.values())
    m["familii_rand1"] = sum(len(f) for f in familii1.values())
    m["diametre_distincte"] = len(diam)
    m["diametru_max"] = m["dmax"]
    for i, j in perechi:
        a, b = alocare[i], alocare[j]
        if a is not None and b is not None and a[1].cfg != b[1].cfg:
            m["simetrie"] += 1
    for sec in secvente:
        prev = prev1 = None
        for i in sec:
            x = alocare[i]
            if x is None:
                prev = prev1 = None
                continue
            if prev is not None and prev != x[1].cfg:
                m["tranzitii"] += 1
            if prev1 is not None and prev1 != x[2].rand1:
                m["tranzitii_rand1"] += 1
            prev, prev1 = x[1].cfg, x[2].rand1
    return m


def _poz(lista: list[float], d: float) -> int:
    return sum(1 for x in lista if x < d - 1e-9)


def compara(a: dict, b: dict, criterii: list[Criteriu], reguli: Reguli) -> int:
    """-1 dacă `a` e mai bună, 1 dacă `b`, 0 la egalitate."""
    lista = sorted({float(x) for x in reguli.diametre})
    for c in criterii:
        if not c.activ or c.cheie not in CRITERII:
            continue
        if c.cheie == "diametru_max":
            if a["dmax"] == b["dmax"]:
                continue
            prag = 0 if c.prag is None else c.prag
            if reguli.prag_bare_pe_zona:
                prag *= max(a.get("zone", 1), b.get("zone", 1), 1)
            trepte = 1 if c.trepte is None else int(c.trepte)
            if abs(a["bare"] - b["bare"]) <= prag and abs(_poz(lista, a["dmax"]) - _poz(lista, b["dmax"])) >= trepte:
                return -1 if a["dmax"] < b["dmax"] else 1
            continue
        x, y = a[c.cheie], b[c.cheie]
        if abs(x - y) > 1e-9:
            return -1 if x < y else 1
    return 0
