"""Motorul de propunere a armării longitudinale.

    propune(grinda, reguli) -> Propunere
    aplica(grinda, solutie)            # scrie armarea în datele deschiderilor

Pașii (docs/motor_armare.md):
1. modelul: zonele grinzii (câmpuri, reazeme exterioare, reazeme interioare – comune sau nu), cu
   secțiunile și momentele din nucleul de calcul; la simetrie forțată, zonele simetrice devin o entitate;
2. pentru fiecare profil, în ordine: variantele valide ale fiecărei entități (reguli hard), ordonate cu
   comparatorul local; în câmp variantele depind de armarea aleasă pe reazeme (regula de 50 %);
3. căutare globală (beam search) peste entități, cu comparatorul global; la o grindă simplă e exhaustivă;
4. verificarea finală a fiecărei deschideri cu nucleul de calcul (`calculeaza`).
"""

from __future__ import annotations

import math
import time
from copy import deepcopy
from dataclasses import dataclass, field
from functools import cmp_to_key

from .. import armare as arm
from ..calcul import calculeaza, momente_de_calcul, rho_minim
from ..date_intrare import C_MIN, E_IMPLICIT, DateInvalide, valideaza
from ..proiect import GrindaProiect, date_grinda, seteaza_configuratie
from . import candidati
from .etrieri import aplica_etrieri, propune_etrieri
from .criterii import Stat, compara, metrici
from .reguli import Profil, Reguli
from .zone import Entitate, Parte, Sectiune, Varianta, Zona, evalueaza


# ---------------------------------------------------------------- modelul grinzii


@dataclass
class Model:
    zone: list[Zona]
    entitati: list[Entitate]
    entitate_zonei: list[int]  # zona i → indexul entității
    secvente: list[list[int]]  # [reazemele de la stânga la dreapta, câmpurile]
    perechi_similare: list[tuple[int, int]]  # zone simetrice cu aceeași secțiune și momente apropiate
    etichete: list[str]  # deschiderile
    zona_fetei: dict  # (deschidere, fața) → indexul zonei
    mesaje: list = field(default_factory=list)  # observații despre model (ex. reazeme separate la schimbarea lățimii)
    reazeme_rand1: dict[int, tuple[int, int]] = field(default_factory=dict)  # j → fețele cu același rând exterior

    @property
    def n(self) -> int:
        return len(self.etichete)

    def ordine(self) -> list[int]:
        """Entitățile în ordinea căutării: reazemele de la stânga la dreapta, fiecare câmp imediat după ce
        sunt alese reazemele deschiderilor lui."""
        dep = {}
        for e, ent in enumerate(self.entitati):
            if ent.tip == "camp":
                dep[e] = {self.entitate_zonei[self.zona_fetei[(i, f)]] for i in ent.deschideri for f in ("st", "dr")}
        out, puse, asteapta = [], set(), []
        for i in range(self.n):
            for f in ("st", "dr"):
                e = self.entitate_zonei[self.zona_fetei[(i, f)]]
                if e not in puse:
                    out.append(e)
                    puse.add(e)
            e = self.entitate_zonei[self.zona_fetei[(i, "jos")]]
            if e not in puse and e not in asteapta:
                asteapta.append(e)
            for e in list(asteapta):
                if dep[e] <= puse:
                    out.append(e)
                    puse.add(e)
                    asteapta.remove(e)
        return out + [e for e in asteapta if e not in puse]


def raport_minim(ent: Entitate, reguli: Reguli) -> float:
    """MRd/MEd minim al unei entități: pragul de redistribuire pe reazemele care pot ceda moment."""
    if ent.tip == "reazem" and reguli.permite_redistribuire and (
            reguli.redistribuire_reazeme == "toate" or ent.interior):
        return min(reguli.raport_minim, reguli.raport_minim_redistribuire)
    return reguli.raport_minim


def redistribuire(model: Model, stare: dict) -> list[tuple[str, float, float]] | None:
    """Bilanțul momentelor negative: întoarce [(zona, MRd − MEd, MRd/MEd)] pe reazeme dacă deficitele (sub 1)
    sunt acoperite de surplusurile celorlalte reazeme ale grinzii, altfel None. Câmpurile nu participă."""
    x = []
    for k, z in enumerate(model.zone):
        v = stare.get(model.entitate_zonei[k])
        if z.tip == "reazem" and v is not None and v.M_Ed > 0:
            x.append((z.id, v.surplus, v.raport))
    deficit = -sum(d for _, d, _ in x if d < 0)
    surplus = sum(d for _, d, _ in x if d > 0)
    return x if deficit <= surplus + 1e-9 else None


def reazem_comun(grinda: GrindaProiect, reguli: Reguli) -> bool:
    if reguli.reazem_comun in ("da", "rand1"):
        return True
    if reguli.reazem_comun == "nu":
        return False
    return bool(grinda.armare_continua)


def construieste_model(grinda: GrindaProiect, reguli: Reguli) -> Model:
    """Ridică `DateInvalide` dacă o deschidere nu are datele necesare (ex. clasa de ductilitate)."""
    erori, sus, jos, M = [], [], [], []
    et = [d.eticheta or f"D{i + 1}" for i, d in enumerate(grinda.deschideri)]
    if not grinda.deschideri:
        raise DateInvalide(["grinda nu are deschideri"])
    for i, d in enumerate(grinda.deschideri):
        x = d.intrari
        try:
            dg = date_grinda(x, grinda.materiale, et[i], d.lumina())
        except DateInvalide as ex:
            erori += [f"{et[i]}: {m}" for m in ex.erori]
            continue
        try:
            valideaza(dg)
        except DateInvalide as ex:  # armătura lipsește încă: o propune motorul
            ex_ = [m for m in ex.erori if not m.startswith("armare ")
                   and not (reguli.propune_etrieri and m.startswith("etrieri"))]
            if ex_:
                erori += [f"{et[i]}: {m}" for m in ex_]
                continue
        Ow = Ow_rho = max((s.diametru for s in dg.seturi_etrieri()), default=8.0)
        if reguli.propune_etrieri and reguli.etrieri_diametre:
            # etrierii propuși pot schimba d: MRd și lățimea cu Φ cel mai mare, ρmin cu cel mai mic (acoperitor)
            Ow = max(Ow, max(float(v) for v in reguli.etrieri_diametre))
            Ow_rho = min(Ow_rho, min(float(v) for v in reguli.etrieri_diametre))
        e = E_IMPLICIT if dg.e is None else dg.e
        rho = rho_minim(dg)
        f = dict(fcd=dg.beton.fcd, fyd=dg.otel.fyd, rho_min=rho, Ow_rho=Ow_rho)
        jos.append(Sectiune(dg.b, dg.h, max(dg.c_inf, C_MIN), Ow, e, **f))
        sus.append(Sectiune(dg.b, dg.h, max(dg.c_sup, C_MIN), Ow, e, **f))
        M.append(momente_de_calcul(dg))
    if erori:
        raise DateInvalide(erori)

    n = len(et)
    comun = reazem_comun(grinda, reguli)
    mesaje = []
    comun_j = {}
    for j in range(1, n):
        a, b = sus[j - 1], sus[j]
        latimi = abs(a.b - b.b) > reguli.toleranta_latime
        separata = grinda.deschideri[j].separata_de_precedenta
        comun_j[j] = comun and not separata and not (latimi and reguli.reazem_separat_la_latimi_diferite)
        if separata:
            mesaje.append(f"Reazemele {et[j - 1]} și {et[j]} aparțin unor grupuri separate. Armarea se dimensionează separat.")
        elif comun and latimi and reguli.reazem_separat_la_latimi_diferite:
            mesaje.append(f"Reazemul {et[j - 1]}–{et[j]}: lățimi diferite ({a.b:g} / {b.b:g} mm), armătura de pe "
                          "reazem nu se continuă – fiecare parte are armarea ei.")
        elif comun and abs(a.h - b.h) > reguli.toleranta_latime:
            continuitate = ("rândul 1 de sus se continuă și fiecare față are verificarea ei" if reguli.calareti_locali else
                            "armătura de sus se continuă, dimensionată pe secțiunea mai slabă")
            mesaje.append(f"Reazemul {et[j - 1]}–{et[j]}: înălțimi diferite ({a.h:g} / {b.h:g} mm), {continuitate}.")
    reazeme = [Zona("R0", "reazem", "Reazem stânga" if n == 1 else f"Reazem exterior stânga ({et[0]})",
                    [Parte(0, "st", sus[0], M[0]["st"])])]
    for j in range(1, n):
        a, b = Parte(j - 1, "dr", sus[j - 1], M[j - 1]["dr"]), Parte(j, "st", sus[j], M[j]["st"])
        if comun_j[j] and not reguli.calareti_locali:
            reazeme.append(Zona(f"R{j}", "reazem", f"Reazem interior {et[j - 1]}–{et[j]}", [a, b], interior=True))
        else:
            reazeme.append(Zona(f"R{j}a", "reazem", f"Reazem {et[j - 1]} dreapta", [a], interior=True))
            reazeme.append(Zona(f"R{j}b", "reazem", f"Reazem {et[j]} stânga", [b], interior=True))
    reazeme.append(Zona(f"R{n}", "reazem", "Reazem dreapta" if n == 1 else f"Reazem exterior dreapta ({et[-1]})",
                        [Parte(n - 1, "dr", sus[-1], M[-1]["dr"])]))
    campuri = [Zona(f"C{i + 1}", "camp", "Câmp" if n == 1 else f"Câmp {et[i]}", [Parte(i, "jos", jos[i], M[i]["jos"])])
               for i in range(n)]
    zone = reazeme + campuri
    secvente = [list(range(len(reazeme))), list(range(len(reazeme), len(zone)))]
    zona_fetei = {(p.deschidere, p.fata): k for k, z in enumerate(zone) for p in z.parti}

    oglinda = [(s[k], s[-1 - k]) for s in secvente for k in range(len(s) // 2)]

    def similare(i: int, j: int) -> bool:
        geo = lambda z: sorted((p.sectiune.b, p.sectiune.h, p.sectiune.c) for p in z.parti)  # noqa: E731
        if geo(zone[i]) != geo(zone[j]):
            return False
        a, b = zone[i].M_Ed, zone[j].M_Ed
        return abs(a - b) <= reguli.toleranta_similaritate * max(a, b) + 1e-9

    # entitățile: la simetrie forțată, perechile în oglindă primesc aceeași armare
    grup = list(range(len(zone)))
    if reguli.simetrie_fortata:
        for i, j in oglinda:
            grup[j] = grup[i]
    entitati, entitate_zonei, idx = [], [0] * len(zone), {}
    for k, z in enumerate(zone):
        g = grup[k]
        if g not in idx:
            idx[g] = len(entitati)
            entitati.append(Entitate(z.id, [z]))
        else:
            ent = entitati[idx[g]]
            ent.zone.append(z)
            ent.id += "=" + z.id
        entitate_zonei[k] = idx[g]
    reazeme_rand1 = ({j: (entitate_zonei[zona_fetei[j - 1, "dr"]], entitate_zonei[zona_fetei[j, "st"]])
                      for j, comun in comun_j.items() if comun} if reguli.calareti_locali else {})
    return Model(zone, entitati, entitate_zonei, secvente, [p for p in oglinda if similare(*p)], et, zona_fetei,
                 mesaje, reazeme_rand1)


# ---------------------------------------------------------------- rezultatul


@dataclass
class Solutie:
    variante: dict  # zona.id → Varianta
    metrici: dict
    profil: int  # indexul profilului
    armare: list  # pe deschideri: {"jos": cfg, "st": cfg, "dr": cfg}
    etrieri: list = field(default_factory=list)  # EtrieriDeschidere pe deschideri (gol = nepropuși)
    # redistribuirea reazem → câmp folosită (intrari["redistribuire_camp"] pe deschideri); None = nu se atinge
    redistribuire_camp: list | None = None
    reazeme_rand1: tuple[int, ...] | None = None

    @property
    def ok_etrieri(self) -> bool:
        return all(e.ok for e in self.etrieri)

    def text(self, model: Model) -> list[str]:
        return [f"{z.eticheta}: {self.variante[z.id].text}" for z in model.zone]


@dataclass
class Propunere:
    status: str  # "ok" | "insuficient" | "date"
    model: Model | None = None
    reguli: Reguli | None = None
    solutie: Solutie | None = None
    alternative: list = field(default_factory=list)
    mesaje: list = field(default_factory=list)
    diagnostic: list = field(default_factory=list)  # de ce au căzut profilele încercate
    verificare: list = field(default_factory=list)  # pe deschideri, după aplicare: {eticheta, ok, probleme}
    timp: float = 0.0

    @property
    def profil(self) -> Profil | None:
        return self.reguli.profile[self.solutie.profil] if self.solutie and self.reguli else None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class _FaraSolutie(Exception):
    pass


def _compara_solutii(a: dict, b: dict, criterii, reguli: Reguli) -> int:
    if "arie_rand1_la_reazeme" in a and "arie_rand1_la_reazeme" in b:
        chei = ("reazeme_cu_calareti_pe_ambele_fete", "arie_rand1_la_reazeme", "arie_calareti_la_reazeme")
        x, y = tuple(a[k] for k in chei), tuple(b[k] for k in chei)
        if x != y:
            return -1 if x < y else 1
    return compara(a, b, criterii, reguli)


# ---------------------------------------------------------------- căutarea


class _Cautare:
    def __init__(self, model: Model, reguli: Reguli, profil: Profil, ip: int, stat: dict):
        self.m, self.r, self.p, self.ip = model, reguli, profil, ip
        self.stat = stat  # cfg → Stat, comun profilelor
        self.cand: dict = {}
        self.evaluate: dict = {}
        self.valide_cache: dict = {}
        self.criterii = reguli.criterii_simpla if model.n == 1 else reguli.criterii_continua
        self.pool: dict[str, set] = {}
        self.entitati_rand1 = {e for pereche in model.reazeme_rand1.values() for e in pereche}
        self.vecini_rand1: dict[int, set[int]] = {}
        for a, b in model.reazeme_rand1.values():
            if a != b:
                self.vecini_rand1.setdefault(a, set()).add(b)
                self.vecini_rand1.setdefault(b, set()).add(a)
        self.randuri_admise: dict[int, set] = {}

    # --- variante locale

    def _stat(self, cfg) -> Stat:
        s = self.stat.get(cfg)
        if s is None:
            s = self.stat[cfg] = Stat.din(cfg)
        return s

    def toate(self, e: int) -> list[Varianta]:
        if e not in self.evaluate:
            ent = self.m.entitati[e]
            locali = e in self.entitati_rand1
            cheie = (round(ent.b_min, 3), round(ent.Ow_max, 3), locali)
            if cheie not in self.cand:
                self.cand[cheie] = candidati.genereaza(self.p, self.r, ent.b_min, ent.Ow_max, calareti_locali=locali)
            self.evaluate[e] = [evalueaza(ent, cfg, self.r) for cfg in self.cand[cheie]]
        return self.evaluate[e]

    def raport_minim(self, ent: Entitate) -> float:
        return raport_minim(ent, self.r)

    def valide(self, e: int, As_nec: float = 0.0) -> list[Varianta]:
        """Variantele care respectă regulile hard, ordonate cu comparatorul local. `As_nec` – aria pe care
        armătura din câmp trebuie s-o depășească (regula de 50 %)."""
        cheie = (e, round(As_nec, 3))
        if cheie in self.valide_cache:
            return self.valide_cache[cheie]
        ent, r = self.m.entitati[e], self.r
        rmin = self.raport_minim(ent)
        L = [v for v in self.toate(e)
             if v.ok_rho and (As_nec <= 0 or v.As > As_nec + 1e-9) and (v.M_Ed <= 0 or v.raport >= rmin - 1e-9)]
        if L and r.raport_maxim > 0 and e not in self.entitati_rand1:
            vmin = min(L, key=lambda v: (v.As, -v.raport))
            if vmin.raport > r.raport_maxim + 1e-9:  # zonă guvernată de armarea minimă: toleranța constructivă
                L = [v for v in L if v.As <= vmin.As * (1 + r.toleranta_constructiva) + 1e-6]
            else:
                L = [v for v in L if v.raport <= r.raport_maxim + 1e-9]
        if L and r.mix_doar_daca_aduce_avantaj:
            L = self._filtru_mixt(L)
        ent_tip = ent.tip
        cache = {}

        def met(v):
            if v.cfg not in cache:
                cache[v.cfg] = metrici([(ent_tip, v, self._stat(v.cfg))])
            return cache[v.cfg]

        L.sort(key=cmp_to_key(lambda a, b: compara(met(a), met(b), r.criterii_simpla, r) or (a.As > b.As) - (a.As < b.As)))
        self.valide_cache[cheie] = L
        return L

    def _filtru_mixt(self, L: list[Varianta]) -> list[Varianta]:
        def mixt(v):
            return any(arm.este_mixt(x) for x in v.cfg)

        def abatere(v):
            return abs(v.raport - 1) if math.isfinite(v.raport) else math.inf

        uniforme = [v for v in L if not mixt(v)]
        out = []
        for v in L:
            if not mixt(v):
                out.append(v)
                continue
            sv, pastreaza = self._stat(v.cfg), True
            for u in uniforme:
                su = self._stat(u.cfg)
                if su.randuri <= sv.randuri and su.dmax <= sv.dmax and su.bare <= sv.bare:
                    if not (abatere(u) - abatere(v) >= self.r.mix_avantaj_raport and sv.bare <= su.bare + 1):
                        pastreaza = False
                        break
            if pastreaza:
                out.append(v)
        return out

    def variante(self, e: int, As_nec: float, stare: dict) -> list[Varianta]:
        L = self.valide(e, As_nec)
        randuri = self.randuri_admise.get(e)
        if randuri is not None:
            impuse = {stare[v].cfg[0] for v in self.vecini_rand1[e] if v in stare}
            if impuse:
                randuri = randuri & impuse if len(impuse) == 1 else set()
            L = [v for v in L if v.cfg[0] in randuri]
        K = max(1, int(self.r.variante_per_zona))
        top = L[:K]
        pool = self.pool.get(self.m.entitati[e].tip)
        if pool:
            top = top + [v for v in L[K:] if v.cfg in pool]
        if randuri is not None:
            vazute = {v.cfg[0] for v in top}
            for v in L:
                if v.cfg[0] not in vazute:
                    top.append(v)
                    vazute.add(v.cfg[0])
        return top

    # --- căutarea globală

    def As_necesar(self, e: int, stare: dict) -> float:
        ent = self.m.entitati[e]
        As = 0.0
        for i in ent.deschideri:
            for f in ("st", "dr"):
                v = stare.get(self.m.entitate_zonei[self.m.zona_fetei[(i, f)]])
                if v is not None:
                    As = max(As, v.As)
        return self.r.procent_camp * As

    def alocare(self, stare: dict) -> list:
        out = []
        for k, z in enumerate(self.m.zone):
            v = stare.get(self.m.entitate_zonei[k])
            out.append(None if v is None else (z.tip, v, self._stat(v.cfg)))
        return out

    def metrici(self, stare: dict) -> dict:
        r = self.r
        perechi = [] if r.simetrie_fortata else self.m.perechi_similare
        valori = metrici(self.alocare(stare), perechi, r.familii_separate_pe_tip, self.m.secvente)
        if self.m.reazeme_rand1:
            ambele, continuu, suplimentar = 0, 0.0, 0.0
            for a, b in self.m.reazeme_rand1.values():
                fete = [stare[e].cfg for e in (a, b) if e in stare]
                if fete:
                    continuu += arm.arie_rand(fete[0][0])
                    suplimentar += sum(arm.arie(cfg[1:]) for cfg in fete)
                    ambele += len(fete) == 2 and all(len(cfg) > 1 for cfg in fete)
            valori.update(reazeme_cu_calareti_pe_ambele_fete=ambele, arie_rand1_la_reazeme=continuu,
                          arie_calareti_la_reazeme=suplimentar)
        return valori

    def ok_redistribuire(self, stare: dict) -> bool:
        return redistribuire(self.m, stare) is not None

    def compara(self, a, b) -> int:
        return _compara_solutii(a[1], b[1], self.criterii, self.r)

    def cauta(self) -> list[tuple[dict, dict]]:
        m, r = self.m, self.r
        nevazute = set(self.vecini_rand1)
        while nevazute:
            e = nevazute.pop()
            grup = {e}
            frontiera = self.vecini_rand1[e] & nevazute
            while frontiera:
                grup.update(frontiera)
                nevazute.difference_update(frontiera)
                frontiera = set().union(*(self.vecini_rand1[j] for j in frontiera)) & nevazute
            comune = set.intersection(*({v.cfg[0] for v in self.valide(j)} for j in grup))
            if not comune:
                etichete = " / ".join(m.entitati[j].eticheta for j in sorted(grup))
                raise _FaraSolutie(f"{etichete}: nicio armare comună pe rândul 1 cu suplimente admise")
            for j in grup:
                self.randuri_admise[j] = comune
        if r.familii_pool:
            for e, ent in enumerate(m.entitati):
                self.pool.setdefault(ent.tip, set()).update(v.cfg for v in self.valide(e)[: max(1, r.variante_per_zona)])
        W = max(1, int(r.latime_cautare))
        stari: list[tuple[dict, dict]] = [({}, {})]
        ordine = m.ordine()
        ultimul_reazem = max((e for e in ordine if m.entitati[e].tip == "reazem"), key=ordine.index, default=None)
        for e in ordine:
            ent = m.entitati[e]
            noi = []
            for stare, _ in stari:
                As_nec = self.As_necesar(e, stare) if ent.tip == "camp" else 0.0
                for v in self.variante(e, As_nec, stare):
                    s = dict(stare)
                    s[e] = v
                    noi.append((s, None))
            if not noi:
                raise _FaraSolutie(self._diagnostic(e))
            noi = [(s, self.metrici(s)) for s, _ in noi]
            if r.max_familii > 0:
                noi = [x for x in noi if x[1]["familii"] <= r.max_familii]
                if not noi:
                    raise _FaraSolutie(f"nicio soluție nu are cel mult {r.max_familii} familii de armare")
            if r.permite_redistribuire and e == ultimul_reazem:  # toate reazemele sunt alese: bilanțul
                noi = [x for x in noi if self.ok_redistribuire(x[0])]
                if not noi:
                    raise _FaraSolutie("redistribuirea nu se justifică: deficitul reazemelor sub 1 nu poate fi "
                                       "preluat de surplusul celorlalte reazeme")
            if len(noi) > W:
                noi.sort(key=cmp_to_key(self.compara))
                noi = noi[:W]
            stari = noi
        stari.sort(key=cmp_to_key(self.compara))
        return stari

    def _diagnostic(self, e: int) -> str:
        ent = self.m.entitati[e]
        if self.valide(e):
            return (f"{ent.eticheta}: nicio armare nu respectă împreună regula de {self.r.procent_camp:.0%} din "
                    f"armarea reazemelor și MRd/MEd ≤ {self.r.raport_maxim:g}")
        toate = self.toate(e)
        if not toate:
            return f"{ent.eticheta}: nicio configurație nu încape în lățimea b = {ent.b_min:g} mm"
        Mmax = max(v.M_Rd for v in toate)
        prag = self.raport_minim(ent)
        if self.r.redistribuire_reazem_comun and ent.tip == "reazem" and any(
                len({p.deschidere for p in z.parti}) > 1 for z in ent.zone):
            prag = min(prag, self.r.raport_minim_redistribuire)
        if Mmax < ent.M_Ed * prag:
            return f"{ent.eticheta}: MEd = {ent.M_Ed:.1f} kNm > cel mai mare MRd posibil = {Mmax:.1f} kNm"
        return f"{ent.eticheta}: nicio armare nu respectă împreună MRd/MEd ≥ 1, ρmin și MRd/MEd ≤ {self.r.raport_maxim:g}"


# ---------------------------------------------------------------- API


def _solutie(model: Model, stare: dict, met: dict, ip: int) -> Solutie:
    variante = {z.id: stare[model.entitate_zonei[k]] for k, z in enumerate(model.zone)}
    armare = [{} for _ in range(model.n)]
    for z in model.zone:
        for p in z.parti:
            armare[p.deschidere][p.fata] = variante[z.id].cfg
    return Solutie(variante, met, ip, armare, reazeme_rand1=tuple(model.reazeme_rand1))


def propune(grinda: GrindaProiect, reguli: Reguli | None = None) -> Propunere:
    """Propunerea armării. Cu redistribuirea reazem → câmp activă (`Reguli.redistribuire_camp`): din start, toate
    reazemele pornesc cu momentul negativ redus; altfel, doar dacă grinda e insuficientă se caută δ minim pe
    reazemele deficitare. Soluția poartă δ folosit (`Solutie.redistribuire_camp`), scris de `aplica`."""
    from .. import redistribuire_camp as rc
    t0 = time.perf_counter()
    reguli = reguli or Reguli()
    s = rc.Setari.din_reguli(reguli)
    lucru = deepcopy(grinda)
    rc.sterge(lucru)  # se pornește mereu de la momentele din calcul (δ vechi nu se moștenesc)
    if s.activa and s.din_start:
        rc.start(lucru, s)
    p = _propune(lucru, reguli, t0)
    if p.status == "insuficient" and s.activa:
        try:
            delte, motive = rc.necesar(lucru, reguli, s)
        except DateInvalide:
            delte, motive = None, []
        if delte is not None:
            rc.seteaza(lucru, delte, s, "necesar")
            p2 = _propune(lucru, reguli, t0)
            if p2.ok:
                p = p2
                p.mesaje.insert(0, "Redistribuire reazem → câmp: " + "; ".join(rc.text(lucru)))
            else:
                p.mesaje.append("Nici cu redistribuirea reazem → câmp nu se găsește o soluție.")
        for m in motive:
            p.mesaje.append(f"Redistribuirea reazem → câmp nu ajunge: {m}.")
    elif p.ok and rc.are(lucru):
        p.mesaje.insert(0, "Redistribuire reazem → câmp: " + "; ".join(rc.text(lucru)))
    if p.status == "insuficient" and not s.activa:
        p.mesaje.append("Se poate încerca redistribuirea din reazeme în câmp (Reguli → Redistribuire în câmp) sau "
                        "toate redistribuirile, în ordine (Redistribuiri → Automat).")
    delte_finale = [deepcopy(d.intrari.get("redistribuire_camp")) for d in lucru.deschideri]
    for sol in ([p.solutie] if p.solutie else []) + list(p.alternative):
        sol.redistribuire_camp = delte_finale
    p.timp = time.perf_counter() - t0
    return p


def _propune(grinda: GrindaProiect, reguli: Reguli, t0: float) -> Propunere:
    try:
        model = construieste_model(grinda, reguli)
    except DateInvalide as ex:
        return Propunere("date", reguli=reguli, mesaje=list(ex.erori), timp=time.perf_counter() - t0)

    stat: dict = {}
    gasite: list[tuple[tuple[dict, dict], int]] = []
    diagnostic = []
    rezerva = False
    for doar_rezerva in (False, True):  # profilele de rezervă: doar dacă cele obișnuite nu dau nimic
        if gasite:
            break
        for ip, profil in enumerate(reguli.profile):
            if bool(profil.rezerva) != doar_rezerva:
                continue
            c = _Cautare(model, reguli, profil, ip, stat)
            try:
                sol = c.cauta()
            except _FaraSolutie as ex:
                diagnostic.append(f"Profil {profil.nume}: {ex}")
                continue
            gasite += [(x, ip) for x in sol]
            rezerva = doar_rezerva
            if reguli.oprire_la_primul_profil or doar_rezerva:
                break

    if not gasite:
        return Propunere("insuficient", model, reguli, diagnostic=diagnostic,
                         mesaje=["Nicio soluție în profilele definite (armarea maximă nu ajunge): încearcă "
                                 "redistribuirile – între reazeme, reazem → câmp, în plan, pe verticală."]
                         + (["Se poate încerca redistribuirea pe verticală (grinda aliniată de pe etajele vecine): "
                             "butonul „Redistribuire verticală…”."] if reguli.redistribuire_verticala else []),
                         timp=time.perf_counter() - t0)

    crit = reguli.criterii_simpla if model.n == 1 else reguli.criterii_continua
    gasite.sort(key=cmp_to_key(lambda a, b: _compara_solutii(a[0][1], b[0][1], crit, reguli) or (a[1] - b[1])))
    # aceeași armare poate ieși din mai multe profile (cu `oprire_la_primul_profil` oprit): o singură dată
    unice, vazute = [], set()
    for (s, met), ip in gasite:
        cheie = tuple(s[e].cfg for e in sorted(s))
        if cheie not in vazute:
            vazute.add(cheie)
            unice.append(((s, met), ip))
    de_afisat = 1 + max(0, int(reguli.alternative))
    solutii = [_solutie(model, s, met, ip) for (s, met), ip in unice[:de_afisat]]
    mesaje = list(model.mesaje)
    if reguli.propune_etrieri:
        for s in solutii:
            g = deepcopy(grinda)
            aplica(g, s, etrieri=False)
            s.etrieri = propune_etrieri(g, reguli)
        if not solutii[0].ok_etrieri:
            k = next((i for i, s in enumerate(solutii) if s.ok_etrieri), None)
            if k is not None:
                mesaje.append(f"Soluția cea mai bună după criterii nu are etrieri posibili "
                              f"({'; '.join(e.motiv for e in solutii[0].etrieri if not e.ok)}); s-a ales "
                              f"alternativa {k}, care are.")
                solutii.insert(0, solutii.pop(k))
            else:
                for (stare, metrici), profil in unice[de_afisat:]:
                    s = _solutie(model, stare, metrici, profil)
                    g = deepcopy(grinda)
                    aplica(g, s, etrieri=False)
                    s.etrieri = propune_etrieri(g, reguli)
                    if s.ok_etrieri:
                        solutii = [s] + solutii[:de_afisat - 1]
                        mesaje.append("S-a găsit o armare verificabilă la tăiere după extinderea căutării.")
                        break
                else:
                    mesaje.append("Etrierii nu ajung pentru nicio soluție: " +
                                  "; ".join(f"{e.eticheta}: {e.motiv}" for e in solutii[0].etrieri if not e.ok))
    prop = Propunere("ok", model, reguli, solutii[0], solutii[1:], mesaje=mesaje, diagnostic=diagnostic)
    prop.verificare = verifica(grinda, solutii[0], reguli)
    if rezerva:
        prop.mesaje.append(f"Soluția folosește profilul de rezervă „{reguli.profile[solutii[0].profil].nume}”: "
                           "profilele obișnuite nu au dat nicio soluție.")
    bilant = redistribuire(model, {model.entitate_zonei[k]: solutii[0].variante[z.id]
                                   for k, z in enumerate(model.zone)}) or []
    if any(d < -1e-9 for _, d, _ in bilant):
        ced = ", ".join(f"{z} (MRd/MEd = {q:.2f}, −{-d:.1f} kNm)" for z, d, q in bilant if d < -1e-9)
        prim = ", ".join(f"{z} (+{d:.1f} kNm)" for z, d, _ in bilant if d > 1e-9)
        prop.mesaje.append(f"Redistribuire a momentelor negative: {ced} cedează, preiau {prim}.")
    prop.timp = time.perf_counter() - t0
    return prop


def aplica(grinda: GrindaProiect, solutie: Solutie, etrieri: bool = True) -> None:
    """Scrie armarea soluției în datele deschiderilor; cu `etrieri`, și etrierii propuși (dacă sunt posibili).
    Restul datelor rămân."""
    for d, a in zip(grinda.deschideri, solutie.armare):
        for k, cfg in a.items():
            seteaza_configuratie(d.intrari, k, cfg)
    if solutie.reazeme_rand1 is not None:
        for i, d in enumerate(grinda.deschideri):
            d.rand1_comun_cu_precedenta = i in solutie.reazeme_rand1
    if solutie.redistribuire_camp is not None:
        for d, v in zip(grinda.deschideri, solutie.redistribuire_camp):
            d.intrari["redistribuire_camp"] = deepcopy(v)
    if etrieri and solutie.etrieri:
        aplica_etrieri(grinda, solutie.etrieri)


def verifica(grinda: GrindaProiect, solutie: Solutie, reguli: Reguli | None = None) -> list[dict]:
    """Verificarea completă a fiecărei deschideri cu nucleul de calcul, cu armarea propusă. Cu redistribuirea
    permisă, un reazem cu MRd ≥ prag · MEd apare ca avertizare (deficitul e preluat de alte reazeme)."""
    from .. import redistribuire as _red
    prag = (reguli.raport_minim_redistribuire if reguli is not None and reguli.permite_redistribuire else None)
    g = deepcopy(grinda)
    aplica(g, solutie)
    out = []
    nume = {"jos": "câmp", "st": "reazem stânga", "dr": "reazem dreapta"}
    calcule = []
    for i, d in enumerate(g.deschideri):
        try:
            calcule.append(calculeaza(date_grinda(d.intrari, g.materiale, d.eticheta or f"D{i + 1}", d.lumina())))
        except DateInvalide as ex:
            calcule.append(ex)
    comun = {}
    if reguli is None or reguli.redistribuire_reazem_comun:
        p_comun = reguli.raport_minim_redistribuire if reguli is not None else _red.PRAG_IMPLICIT
        for t in _red.analizeaza(g, [None if isinstance(r, DateInvalide) else _red.momente_calcul(r)
                                     for r in calcule], p_comun):
            if t.ok:
                comun[t.cedeaza] = _red.text(g, t)
    for i, d in enumerate(g.deschideri):
        et = d.eticheta or f"D{i + 1}"
        r = calcule[i]
        if isinstance(r, DateInvalide):
            out.append({"eticheta": et, "ok": False, "probleme": list(r.erori), "avertizari": []})
            continue
        prob, av = [], []
        for k, s in r.sectiuni.items():
            if not s.ok_moment and (i, k) in comun:
                av.append(f"{nume[k]}: acoperit prin redistribuire pe reazemul comun – {comun[(i, k)]}")
            elif not s.ok_moment and prag is not None and k != "jos" and s.M_Rd >= prag * s.M_Ed - 1e-6:
                av.append(f"{nume[k]}: MRd = {s.M_Rd:.1f} < MEd = {s.M_Ed:.1f} kNm (MRd/MEd = "
                          f"{s.M_Rd / s.M_Ed:.2f}), acoperit prin redistribuire")
            elif not s.ok_moment:
                prob.append(f"{nume[k]}: MRd = {s.M_Rd:.1f} < MEd = {s.M_Ed:.1f} kNm")
            if not s.ok_rho_min:
                prob.append(f"{nume[k]}: ρ = {s.rho:.4f} < ρmin = {s.rho_min:.4f}")
        if not r.ok_completare:
            prob.append("câmp: As sub 50 % din armătura reazemelor (7.3)")
        if any(not v["ok"] for v in r.ductilitate):
            prob.extend(m for m in r.mesaje if "ductilitate insuficientă" in m)
        if not r.forte_taietoare.ok_etrieri:
            prob.append(f"etrierii nu mai sunt suficienți: VRd,s = {r.forte_taietoare.V_Rd_s:.1f} < "
                        f"Vetr = {r.forte_taietoare.V_etr:.1f} kN (forța tăietoare crește cu MRd)")
        f = r.forte_taietoare
        if f.inclinate_necesare and not f.ok_inclinate:
            prob.append(f"bare înclinate necesare: A_si,nec = {f.Asi_nec:.0f} mm²/direcție"
                        + (f" > {f.inclinate[0]}Ø{f.inclinate[1]:g} = {f.Asi_eff:.0f} mm²" if f.inclinate else
                           " (nepropuse)"))
        elif f.inclinate_necesare:
            av.append(f"bare înclinate {f.inclinate[0]}Ø{f.inclinate[1]:g} / direcție (A_si,nec = {f.Asi_nec:.0f} mm²)")
        if r.cuplare.activa:
            av.append(f"grindă scurtă (L₀/h = {r.cuplare.L_pe_h:.2f} ≤ 3): posibilă grindă de cuplare, armare diagonală")
        out.append({"eticheta": et, "ok": not prob, "probleme": prob, "avertizari": av,
                    "inclinate": f.inclinate_necesare and not f.ok_inclinate, "cuplare": r.cuplare.activa})
    return out
