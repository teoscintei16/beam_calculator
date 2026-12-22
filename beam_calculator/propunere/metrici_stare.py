"""Metricile stărilor din căutarea globală, calculate incremental.

O stare = entitățile deja alese, fiecare cu `Fisa` variantei ei. La un pas al căutării aceeași stare se extinde cu
zeci de variante ale unei singure entități: `Extindere` adună o dată tot ce nu depinde de variantă, iar `valori(fisa)`
adaugă doar contribuția ei. Rezultatul e identic, bit cu bit, cu `metrici_complete`: sumele reale se fac în aceeași
ordine a zonelor.
"""

from __future__ import annotations

import math

from .. import armare as arm
from .criterii import Stat, metrici
from .model import Model
from .reguli import Reguli
from .zone import Varianta

# metricile reazemelor cu același rând 1 și călăreți pe fiecare față; se compară înaintea criteriilor
CHEI_RAND1 = ("reazeme_cu_calareti_pe_ambele_fete", "arie_rand1_la_reazeme", "arie_calareti_la_reazeme")


class Numere:
    """Numere de ordine pentru armări, rânduri 1 și diametre: se compară și se caută în mulțimi mult mai repede."""

    def __init__(self):
        self.armari: dict[tuple, int] = {}
        self.randuri: dict[tuple, int] = {}
        self.diametre: dict[float, int] = {}

    @staticmethod
    def numar(unde: dict, ce) -> int:
        return unde.setdefault(ce, len(unde))


class Fisa:
    """Ce aduce o variantă la metrici. `nr` / `nr1` identifică armarea și rândul ei 1 prin întregi."""

    __slots__ = ("v", "s", "nr", "nr1", "diametre", "abatere", "arie1", "arie_rest", "mai_multe_randuri")

    def __init__(self, v: Varianta, s: Stat, n: Numere):
        self.v, self.s = v, s
        self.nr, self.nr1 = n.numar(n.armari, v.cfg), n.numar(n.randuri, s.rand1)
        self.diametre = sum(1 << n.numar(n.diametre, d) for d in s.diametre)  # mască: un bit pe diametru
        self.abatere = abs(v.raport - 1) if math.isfinite(v.raport) else 0.0
        self.arie1 = arm.arie_rand(v.cfg[0])
        self.arie_rest = arm.arie(v.cfg[1:])
        self.mai_multe_randuri = len(v.cfg) > 1

    def metrici(self) -> dict:
        """Metricile variantei singure (comparatorul local); aceleași valori ca `criterii.metrici` pe o zonă."""
        s = self.s
        return {"familii": 1, "tranzitii": 0, "familii_rand1": 1, "tranzitii_rand1": 0, "randuri": s.randuri,
                "diametru_max": s.dmax, "bare": s.bare, "randuri_mixte": s.randuri_mixte,
                "diametre_distincte": len(s.diametre), "bare_rand2": s.bare_rand2, "bare_rand3": s.bare_rand3,
                "bare_secundare": s.bare_secundare, "simetrie": 0, "raport": self.abatere, "arie": self.v.As,
                "dmax": s.dmax, "zone": 1}


class Legaturi:
    """Vecinătățile dintre zone, pe entități: calculate o dată pentru un model și niște reguli."""

    def __init__(self, model: Model, reguli: Reguli):
        self.model = model
        ez = model.entitate_zonei
        self.tip = [e.tip if reguli.familii_separate_pe_tip else "*" for e in model.entitati]
        # perechile (entitate, entitate) ale zonelor alăturate, respectiv simetrice; în aceeași entitate nu contează
        self.alaturate = [(ez[a], ez[b]) for s in model.secvente for a, b in zip(s, s[1:]) if ez[a] != ez[b]]
        perechi = [] if reguli.simetrie_fortata else model.perechi_similare
        self.simetrice = [(ez[a], ez[b]) for a, b in perechi if ez[a] != ez[b]]
        self.rand1 = list(model.reazeme_rand1.values())


def _pe_entitate(perechi: list[tuple[int, int]], e: int, stare: dict) -> tuple[list, list[Fisa]]:
    """Din perechile cu ambele entități alese: cele fără `e` (fișele lor) și, separat, fișele perechilor lui `e`."""
    raman, vecini = [], []
    for a, b in perechi:
        if a == e or b == e:
            alta = stare.get(b if a == e else a)
            if alta is not None:
                vecini.append(alta)
        elif a in stare and b in stare:
            raman.append((stare[a], stare[b]))
    return raman, vecini


class Extindere:
    """Metricile stării `stare` (entitate → `Fisa`) după ce primește și entitatea `e`."""

    def __init__(self, leg: Legaturi, e: int, stare: dict[int, Fisa]):
        self.e, self.stare, self.leg = e, stare, leg
        tip = leg.tip
        fise = [(x, stare.get(x)) for x in leg.model.entitate_zonei]
        self.ori = sum(1 for x, _ in fise if x == e)  # zonele fizice ale entității
        randuri = bare = mixte = rand2 = rand3 = secundare = zone = diametre = 0
        dmax = 0.0
        familii: dict[str, set] = {}
        familii1: dict[str, set] = {}
        for x, f in fise:
            if f is None:
                continue
            s = f.s
            zone += 1
            familii.setdefault(tip[x], set()).add(f.nr)
            familii1.setdefault(tip[x], set()).add(f.nr1)
            randuri += s.randuri
            bare += s.bare
            dmax = max(dmax, s.dmax)
            mixte += s.randuri_mixte
            diametre |= f.diametre
            rand2 += s.bare_rand2
            rand3 += s.bare_rand3
            secundare += s.bare_secundare
        self.zone = zone + self.ori
        self.intregi = randuri, bare, mixte, rand2, rand3, secundare
        self.dmax, self.diametre = dmax, diametre
        self.familii = sum(len(x) for x in familii.values())
        self.familii1 = sum(len(x) for x in familii1.values())
        self.ale_tipului = familii.get(tip[e], frozenset())
        self.ale_tipului1 = familii1.get(tip[e], frozenset())
        self._sume_reale(fise)
        alaturate, self.vecini = _pe_entitate(leg.alaturate, e, stare)
        self.tranzitii = sum(a.nr != b.nr for a, b in alaturate)
        self.tranzitii1 = sum(a.nr1 != b.nr1 for a, b in alaturate)
        simetrice, self.perechi = _pe_entitate(leg.simetrice, e, stare)
        self.asimetrii = sum(a.nr != b.nr for a, b in simetrice)
        self._reazeme_rand1()

    def _sume_reale(self, fise: list) -> None:
        """Abaterile și ariile zonelor dinaintea entității, adunate; restul (cu `None` = entitatea), pe rând."""
        self.abatere, self.arie = 0.0, 0.0
        prima = next(k for k, (x, _) in enumerate(fise) if x == self.e)
        for _, f in fise[:prima]:
            if f is not None:
                self.abatere += f.abatere
                self.arie += f.v.As
        self.coada = [f for x, f in fise[prima:] if f is not None or x == self.e]

    def _reazeme_rand1(self) -> None:
        """Ca `_sume_reale`, pentru perechile de fețe cu același rând 1."""
        perechi = self.leg.rand1
        prima = next((k for k, p in enumerate(perechi) if self.e in p), len(perechi))
        self.inceput1 = self._aduna_rand1((0, 0.0, 0.0), perechi[:prima], None)
        self.coada1 = perechi[prima:]

    def _aduna_rand1(self, de_la: tuple, perechi: list, noua: Fisa | None) -> tuple:
        ambele, continuu, suplimentar = de_la
        stare, e = self.stare, self.e
        for a, b in perechi:
            fa = noua if a == e else stare.get(a)
            fb = noua if b == e else stare.get(b)
            if fa is None or fb is None:
                una = fb if fa is None else fa
                if una is not None:
                    continuu += una.arie1
                    suplimentar += una.arie_rest
                continue
            continuu += fa.arie1
            suplimentar += fa.arie_rest + fb.arie_rest
            ambele += fa.mai_multe_randuri and fb.mai_multe_randuri
        return ambele, continuu, suplimentar

    def valori(self, f: Fisa) -> dict:
        s, ori = f.s, self.ori
        randuri, bare, mixte, rand2, rand3, secundare = self.intregi
        abatere, arie = self.abatere, self.arie
        for x in self.coada:
            x = x or f
            abatere += x.abatere
            arie += x.v.As
        dmax = self.dmax if self.dmax >= s.dmax else s.dmax
        nr, nr1 = f.nr, f.nr1
        tranzitii, tranzitii1, asimetrii = self.tranzitii, self.tranzitii1, self.asimetrii
        for x in self.vecini:
            if x.nr != nr:
                tranzitii += 1
                if x.nr1 != nr1:
                    tranzitii1 += 1
        for x in self.perechi:
            asimetrii += x.nr != nr
        m = {"familii": self.familii + (nr not in self.ale_tipului), "tranzitii": tranzitii,
             "familii_rand1": self.familii1 + (nr1 not in self.ale_tipului1), "tranzitii_rand1": tranzitii1,
             "randuri": randuri + ori * s.randuri, "diametru_max": dmax, "bare": bare + ori * s.bare,
             "randuri_mixte": mixte + ori * s.randuri_mixte,
             "diametre_distincte": (self.diametre | f.diametre).bit_count(),
             "bare_rand2": rand2 + ori * s.bare_rand2, "bare_rand3": rand3 + ori * s.bare_rand3,
             "bare_secundare": secundare + ori * s.bare_secundare, "simetrie": asimetrii, "raport": abatere,
             "arie": arie, "dmax": dmax, "zone": self.zone}
        if self.leg.rand1:
            m.update(zip(CHEI_RAND1, self._aduna_rand1(self.inceput1, self.coada1, f)))
        return m


def metrici_complete(model: Model, reguli: Reguli, stare: dict[int, Varianta]) -> dict:
    """Metricile unei stări (entitate → variantă), calculate de la zero."""
    alocare = []
    for k, z in enumerate(model.zone):
        v = stare.get(model.entitate_zonei[k])
        alocare.append(None if v is None else (z.tip, v, Stat.din(v.cfg)))
    perechi = [] if reguli.simetrie_fortata else model.perechi_similare
    valori = metrici(alocare, perechi, reguli.familii_separate_pe_tip, model.secvente)
    if model.reazeme_rand1:
        ambele, continuu, suplimentar = 0, 0.0, 0.0
        for a, b in model.reazeme_rand1.values():
            fete = [stare[e].cfg for e in (a, b) if e in stare]
            if fete:
                continuu += arm.arie_rand(fete[0][0])
                suplimentar += sum(arm.arie(cfg[1:]) for cfg in fete)
                ambele += len(fete) == 2 and all(len(cfg) > 1 for cfg in fete)
        valori.update(zip(CHEI_RAND1, (ambele, continuu, suplimentar)))
    return valori
