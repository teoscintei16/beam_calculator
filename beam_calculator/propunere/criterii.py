"""Criteriile de comparare a soluțiilor: metricile și comparatorul lexicografic.

Aceleași metrici servesc comparatorul local (o singură zonă, la ordonarea variantelor unei zone) și pe
cel global (toate zonele grinzii). Ordinea și activarea criteriilor sunt în `Reguli.criterii_simpla` /
`Reguli.criterii_continua`; utilizatorul le poate reordona, dezactiva și le poate schimba pragurile.
Toate metricile sunt „mai mic = mai bine”.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from operator import itemgetter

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


# felurile de comparare ale pașilor unui `Comparator`
_EXACT, _REAL = "exact", "real"  # mai mic = mai bine: întregi (sau tupluri de întregi), respectiv reale cu toleranță
TOL = 1e-9


@dataclass(frozen=True)
class _DiametruMax:
    """Criteriul condiționat: diametrul mai mic câștigă numai la un număr apropiat de bare."""

    prag: float
    trepte: int
    pe_zona: bool

    def compara(self, x: tuple, y: tuple) -> int:
        (dx, bare_x, zone_x, poz_x), (dy, bare_y, zone_y, poz_y) = x, y
        if dx == dy:
            return 0
        prag = self.prag * max(zone_x, zone_y, 1) if self.pe_zona else self.prag
        if abs(bare_x - bare_y) <= prag and abs(poz_x - poz_y) >= self.trepte:
            return -1 if dx < dy else 1
        return 0


class Comparator:
    """Comparatorul lexicografic pregătit pentru multe comparații cu aceleași criterii.

    `cheie(metrici)` scoate o singură dată ce compară criteriile active; `compara(cheie_a, cheie_b)` întoarce −1 dacă
    `a` e mai bună, 1 dacă `b`, 0 la egalitate. Criteriile întregi vecine formează un singur tuplu. Relația nu e
    tranzitivă (diametrul maxim are prag), deci ordinea unei liste depinde și de ordinea ei de pornire: se sortează
    mereu cu `cmp_to_key(compara)`, nu direct după chei. `intai`: metrici comparate exact înaintea criteriilor."""

    def __init__(self, criterii: list[Criteriu], reguli: Reguli, intai: tuple[str, ...] = ()):
        self._diametre = sorted({float(x) for x in reguli.diametre})
        self._pozitii: dict[float, int] = {}
        pasi: list[tuple[object, list[str]]] = [(_EXACT, list(intai))] if intai else []
        for c in criterii:
            if not c.activ or c.cheie not in CRITERII:
                continue
            if c.cheie == "diametru_max":
                pasi.append((_DiametruMax(0 if c.prag is None else c.prag, 1 if c.trepte is None else int(c.trepte),
                                          bool(reguli.prag_bare_pe_zona)), []))
            elif c.cheie in ("raport", "arie"):
                pasi.append((_REAL, [c.cheie]))
            elif pasi and pasi[-1][0] is _EXACT:
                pasi[-1][1].append(c.cheie)
            else:
                pasi.append((_EXACT, [c.cheie]))
        self._feluri = [fel for fel, _ in pasi]
        self._citiri = [itemgetter(*chei) if chei else self._diametru for _, chei in pasi]

    def _diametru(self, m: dict) -> tuple:
        d = m["dmax"]
        poz = self._pozitii.get(d)
        if poz is None:
            poz = self._pozitii[d] = sum(1 for x in self._diametre if x < d - TOL)
        return d, m["bare"], m.get("zone", 1), poz

    def cheie(self, m: dict) -> tuple:
        return tuple([citeste(m) for citeste in self._citiri])

    def compara(self, a: tuple, b: tuple) -> int:
        for fel, x, y in zip(self._feluri, a, b):
            if x == y:
                continue
            if fel is _EXACT:
                return -1 if x < y else 1
            if fel is _REAL:
                if abs(x - y) > TOL:
                    return -1 if x < y else 1
            elif rezultat := fel.compara(x, y):
                return rezultat
        return 0


def compara(a: dict, b: dict, criterii: list[Criteriu], reguli: Reguli) -> int:
    """-1 dacă `a` e mai bună, 1 dacă `b`, 0 la egalitate (o singură comparație; altfel, `Comparator`)."""
    c = Comparator(criterii, reguli)
    return c.compara(c.cheie(a), c.cheie(b))
