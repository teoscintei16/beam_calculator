"""Modelul unei grinzi pentru propunerea armării: zonele ei, cu secțiunile și momentele din nucleul de calcul, și
entitățile (zonele care primesc aceeași armare)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..calcul import momente_de_calcul, rho_minim
from ..date_intrare import C_MIN, E_IMPLICIT, DateInvalide, valideaza
from ..proiect import GrindaProiect, date_grinda
from .reguli import Reguli
from .zone import Entitate, Parte, Sectiune, Zona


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
