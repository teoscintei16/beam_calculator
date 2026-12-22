"""Căutarea armării pe un profil: variantele valide ale fiecărei entități, apoi beam search peste entități.

Sortările folosesc `cmp_to_key` pe chei pregătite: relația de comparare are praguri și nu e tranzitivă, deci
rezultatul depinde de succesiunea comparațiilor (vezi `criterii.Comparator`).
"""

from __future__ import annotations

import math
from functools import cmp_to_key

from .. import armare as arm
from . import candidati
from .criterii import Comparator, Stat
from .metrici_stare import CHEI_RAND1, Extindere, Fisa, Legaturi, Numere, metrici_complete
from .model import Model, raport_minim, redistribuire
from .reguli import Profil, Reguli
from .zone import Entitate, Varianta, evalueaza


class FaraSolutie(Exception):
    """Profilul nu dă nicio armare; mesajul spune de ce."""


class Memorie:
    """Ce se refolosește între profilele aceleiași grinzi, cu același model și aceleași reguli."""

    def __init__(self):
        self.stat: dict[tuple, Stat] = {}
        self.variante: dict[tuple[int, tuple], Varianta] = {}  # (entitatea, armarea) → evaluarea
        self.numere = Numere()

    def stat_pentru(self, cfg: arm.Configuratie) -> Stat:
        s = self.stat.get(cfg)
        if s is None:
            s = self.stat[cfg] = Stat.din(cfg)
        return s


def comparator_grinda(model: Model, reguli: Reguli) -> Comparator:
    """Comparatorul soluțiilor întregi."""
    criterii = reguli.criterii_simpla if model.n == 1 else reguli.criterii_continua
    return Comparator(criterii, reguli, CHEI_RAND1 if model.reazeme_rand1 else ())


class Cautare:
    def __init__(self, model: Model, reguli: Reguli, profil: Profil, memorie: Memorie | None = None):
        self.m, self.r, self.p = model, reguli, profil
        self.memorie = memorie or Memorie()
        self.local = Comparator(reguli.criterii_simpla, reguli)
        self.global_ = comparator_grinda(model, reguli)
        self.legaturi = Legaturi(model, reguli)
        self.K = max(1, int(reguli.variante_per_zona))
        self.pool: dict[str, set] = {}
        self.entitati_rand1 = {e for pereche in model.reazeme_rand1.values() for e in pereche}
        self.vecini_rand1: dict[int, set[int]] = {}
        for a, b in model.reazeme_rand1.values():
            if a != b:
                self.vecini_rand1.setdefault(a, set()).add(b)
                self.vecini_rand1.setdefault(b, set()).add(a)
        self.randuri_admise: dict[int, set] = {}
        self._candidati: dict[tuple, list] = {}
        self._toate: dict[int, list[Varianta]] = {}
        self._pregatite: dict[int, _Pregatite] = {}
        self._valide: dict[tuple, list[Fisa]] = {}
        self._incercate: dict[tuple, list[Fisa]] = {}

    # ------------------------------------------------------------ variantele unei entități

    def toate(self, e: int) -> list[Varianta]:
        """Toate configurațiile profilului, evaluate în entitatea `e`."""
        if e not in self._toate:
            ent = self.m.entitati[e]
            locali = e in self.entitati_rand1
            cheie = (round(ent.b_min, 3), round(ent.Ow_max, 3), locali)
            if cheie not in self._candidati:
                self._candidati[cheie] = candidati.genereaza(self.p, self.r, ent.b_min, ent.Ow_max,
                                                             calareti_locali=locali)
            self._toate[e] = [self._varianta(e, ent, cfg) for cfg in self._candidati[cheie]]
        return self._toate[e]

    def _varianta(self, e: int, ent: Entitate, cfg: arm.Configuratie) -> Varianta:
        v = self.memorie.variante.get((e, cfg))
        if v is None:
            v = self.memorie.variante[e, cfg] = evalueaza(ent, cfg, self.r)
        return v

    def valide(self, e: int, As_nec: float = 0.0) -> list[Fisa]:
        """Variantele care respectă regulile hard, ordonate cu comparatorul local. `As_nec` – aria pe care
        armătura din câmp trebuie s-o depășească (regula de 50 %)."""
        cheie = (e, round(As_nec, 3))
        if cheie not in self._valide:
            if e not in self._pregatite:
                self._pregatite[e] = _Pregatite(self, e)
            self._valide[cheie] = self._pregatite[e].alege(As_nec)
        return self._valide[cheie]

    def _de_incercat(self, e: int, As_nec: float, stare: dict[int, Fisa]) -> list[Fisa]:
        """Variantele entității `e` încercate din `stare`: primele K, apoi cele din familiile deja folosite și, la
        reazemele cu același rând 1, câte una pentru fiecare rând 1 admis."""
        randuri = self.randuri_admise.get(e)
        impuse = frozenset() if randuri is None else frozenset(stare[v].v.cfg[0] for v in self.vecini_rand1[e]
                                                               if v in stare)
        cheie = (e, round(As_nec, 3), impuse)
        if cheie not in self._incercate:
            self._incercate[cheie] = self._primele(e, self.valide(e, As_nec), randuri, impuse)
        return self._incercate[cheie]

    def _primele(self, e: int, L: list[Fisa], randuri: set | None, impuse: frozenset) -> list[Fisa]:
        if randuri is not None:
            if impuse:
                randuri = randuri & impuse if len(impuse) == 1 else set()
            L = [f for f in L if f.v.cfg[0] in randuri]
        top = L[:self.K]
        pool = self.pool.get(self.m.entitati[e].tip)
        if pool:
            top = top + [f for f in L[self.K:] if f.nr in pool]
        if randuri is not None:
            vazute = {f.nr1 for f in top}
            for f in L:
                if f.nr1 not in vazute:
                    top.append(f)
                    vazute.add(f.nr1)
        return top

    # ------------------------------------------------------------ căutarea globală

    def cauta(self) -> list[tuple[dict[int, Varianta], tuple]]:
        """Soluțiile găsite, de la cea mai bună: (entitate → variantă, cheia comparatorului). Ridică `FaraSolutie`."""
        self._randuri_comune()
        if self.r.familii_pool:
            for e, ent in enumerate(self.m.entitati):
                self.pool.setdefault(ent.tip, set()).update(f.nr for f in self.valide(e)[:self.K])
        ordine = self.m.ordine()
        ultimul_reazem = next((e for e in reversed(ordine) if self.m.entitati[e].tip == "reazem"), None)
        latime = max(1, int(self.r.latime_cautare))
        compara = cmp_to_key(lambda a, b: self.global_.compara(a[0], b[0]))
        stari: list[tuple[tuple, dict[int, Fisa]]] = [((), {})]
        for e in ordine:
            noi = self._extinde(e, [s for _, s in stari], bilant=e == ultimul_reazem)
            if len(noi) > latime:
                noi.sort(key=compara)
                del noi[latime:]
            stari = [(cheie, {**stare, e: f}) for cheie, stare, f in noi]
        stari.sort(key=compara)
        return [({e: f.v for e, f in stare.items()}, cheie) for cheie, stare in stari]

    def _extinde(self, e: int, stari: list[dict[int, Fisa]], bilant: bool) -> list[tuple[tuple, dict, Fisa]]:
        """Fiecare stare cu fiecare variantă a entității `e`: (cheia, starea de pornire, varianta)."""
        r, camp, noi, gasite = self.r, self.m.entitati[e].tip == "camp", [], False
        for stare in stari:
            fise = self._de_incercat(e, self._As_necesar(e, stare) if camp else 0.0, stare)
            if not fise:
                continue
            gasite = True
            extindere = Extindere(self.legaturi, e, stare)
            for f in fise:
                m = extindere.valori(f)
                if r.max_familii <= 0 or m["familii"] <= r.max_familii:
                    noi.append((self.global_.cheie(m), stare, f))
        if not gasite:
            raise FaraSolutie(self._diagnostic(e))
        if not noi:
            raise FaraSolutie(f"nicio soluție nu are cel mult {r.max_familii} familii de armare")
        if r.permite_redistribuire and bilant:  # toate reazemele sunt alese
            noi = [x for x in noi if redistribuire(self.m, {**{k: f.v for k, f in x[1].items()}, e: x[2].v}) is not None]
            if not noi:
                raise FaraSolutie("redistribuirea nu se justifică: deficitul reazemelor sub 1 nu poate fi "
                                  "preluat de surplusul celorlalte reazeme")
        return noi

    def _As_necesar(self, e: int, stare: dict[int, Fisa]) -> float:
        As = 0.0
        for i in self.m.entitati[e].deschideri:
            for fata in ("st", "dr"):
                f = stare.get(self.m.entitate_zonei[self.m.zona_fetei[i, fata]])
                if f is not None:
                    As = max(As, f.v.As)
        return self.r.procent_camp * As

    def _randuri_comune(self) -> None:
        """Rândurile 1 admise pe toate fețele legate între ele (reazeme cu același rând 1)."""
        nevazute = set(self.vecini_rand1)
        while nevazute:
            e = nevazute.pop()
            grup = {e}
            frontiera = self.vecini_rand1[e] & nevazute
            while frontiera:
                grup.update(frontiera)
                nevazute.difference_update(frontiera)
                frontiera = set().union(*(self.vecini_rand1[j] for j in frontiera)) & nevazute
            comune = set.intersection(*({f.v.cfg[0] for f in self.valide(j)} for j in grup))
            if not comune:
                etichete = " / ".join(self.m.entitati[j].eticheta for j in sorted(grup))
                raise FaraSolutie(f"{etichete}: nicio armare comună pe rândul 1 cu suplimente admise")
            for j in grup:
                self.randuri_admise[j] = comune

    def metrici(self, stare: dict[int, Varianta]) -> dict:
        """Metricile complete ale unei soluții."""
        return metrici_complete(self.m, self.r, stare)

    def _diagnostic(self, e: int) -> str:
        ent = self.m.entitati[e]
        if self.valide(e):
            return (f"{ent.eticheta}: nicio armare nu respectă împreună regula de {self.r.procent_camp:.0%} din "
                    f"armarea reazemelor și MRd/MEd ≤ {self.r.raport_maxim:g}")
        toate = self.toate(e)
        if not toate:
            return f"{ent.eticheta}: nicio configurație nu încape în lățimea b = {ent.b_min:g} mm"
        Mmax = max(v.M_Rd for v in toate)
        prag = raport_minim(ent, self.r)
        if self.r.redistribuire_reazem_comun and ent.tip == "reazem" and any(
                len({p.deschidere for p in z.parti}) > 1 for z in ent.zone):
            prag = min(prag, self.r.raport_minim_redistribuire)
        if Mmax < ent.M_Ed * prag:
            return f"{ent.eticheta}: MEd = {ent.M_Ed:.1f} kNm > cel mai mare MRd posibil = {Mmax:.1f} kNm"
        return f"{ent.eticheta}: nicio armare nu respectă împreună MRd/MEd ≥ 1, ρmin și MRd/MEd ≤ {self.r.raport_maxim:g}"


class _Pregatite:
    """Variantele unei entități care trec de regulile independente de armarea reazemelor, cu fișele și cheile
    locale calculate o dată; `alege` le filtrează după aria cerută în câmp și le ordonează."""

    def __init__(self, c: Cautare, e: int):
        self.r, ent = c.r, c.m.entitati[e]
        rmin = raport_minim(ent, c.r) - 1e-9
        bune = [v for v in c.toate(e) if v.ok_rho and (v.M_Ed <= 0 or v.raport >= rmin)]
        self.fise = [Fisa(v, c.memorie.stat_pentru(v.cfg), c.memorie.numere) for v in bune]
        self.limiteaza = c.r.raport_maxim > 0 and e not in c.entitati_rand1
        self.mixt = [any(arm.este_mixt(rand) for rand in v.cfg) for v in bune]
        self.chei = [c.local.cheie(f.metrici()) for f in self.fise]
        self._compara = c.local.compara
        self._mai_simple: dict[int, frozenset] = {}

    def alege(self, As_nec: float) -> list[Fisa]:
        fise = self.fise
        L = [i for i, f in enumerate(fise) if As_nec <= 0 or f.v.As > As_nec + 1e-9]
        if L and self.limiteaza:
            L = self._sub_raportul_maxim(L)
        if L and self.r.mix_doar_daca_aduce_avantaj:
            uniforme = {i for i in L if not self.mixt[i]}
            L = [i for i in L if not self.mixt[i] or uniforme.isdisjoint(self._uniforme_mai_simple(i))]
        L.sort(key=cmp_to_key(self._compara_doua))
        return [fise[i] for i in L]

    def _compara_doua(self, i: int, j: int) -> int:
        a, b = self.fise[i].v.As, self.fise[j].v.As
        return self._compara(self.chei[i], self.chei[j]) or (a > b) - (a < b)

    def _sub_raportul_maxim(self, L: list[int]) -> list[int]:
        fise, r = self.fise, self.r
        vmin = min((fise[i].v for i in L), key=lambda v: (v.As, -v.raport))
        if vmin.raport > r.raport_maxim + 1e-9:  # zonă guvernată de armarea minimă: toleranța constructivă
            return [i for i in L if fise[i].v.As <= vmin.As * (1 + r.toleranta_constructiva) + 1e-6]
        return [i for i in L if fise[i].v.raport <= r.raport_maxim + 1e-9]

    def _uniforme_mai_simple(self, i: int) -> frozenset:
        """Armările uniforme care fac inutilă varianta mixtă `i`: cel puțin la fel de simple, iar mixul nu apropie
        destul MRd de MEd."""
        if i not in self._mai_simple:
            f, avantaj = self.fise[i], self.r.mix_avantaj_raport
            s, abatere = f.s, _abatere(f.v)
            self._mai_simple[i] = frozenset(
                j for j, u in enumerate(self.fise)
                if not self.mixt[j] and u.s.randuri <= s.randuri and u.s.dmax <= s.dmax and u.s.bare <= s.bare
                and not (_abatere(u.v) - abatere >= avantaj and s.bare <= u.s.bare + 1))
        return self._mai_simple[i]


def _abatere(v: Varianta) -> float:
    return abs(v.raport - 1) if math.isfinite(v.raport) else math.inf
