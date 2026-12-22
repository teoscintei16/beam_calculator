"""Legăturile unei redistribuiri între grinzi: cine cedează, cine preia și cât trece de la una la alta.

Aceeași formă pentru o analiză (înainte de aplicare) și pentru ce e scris deja în proiect; o folosesc desenele
(`desen/legaturi.py`) și rezumatul din interfață:

    din_analiza(an, directie)        redistribuirea propusă
    din_proiect(pr, g, directie)     transferurile aplicate, ale grinzilor aliniate / paralele cu `g`

Calculul păstrează numai sumele (Σ cedat = Σ preluat pe fiecare grup). Când cedează mai multe grinzi (cascada),
împărțirea lor pe săgeți e aleasă aici, cât mai scurtă, și nu schimbă nimic din rezultate.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import redistribuire_plan as rp
from . import redistribuire_verticala as rv
from .proiect import GrindaProiect, Proiect
from .schite_redistribuire import Celula, Rand, rand_aplicat, randuri_analiza, randuri_proiect, suma_momente

NEGLIJABIL = 0.05  # kNm; sub atât nu se desenează


@dataclass(frozen=True)
class Capat:
    """Un capăt de săgeată: grinda (indexul rândului), deschiderea și sensul seismic."""

    rand: int
    deschidere: int
    sens: str


@dataclass(frozen=True)
class Transfer:
    dela: Capat
    spre: Capat
    dS: float  # kNm


@dataclass
class Legaturi:
    directie: str  # „plan” / „verticala”
    randuri: list[Rand]  # verticala: de sus în jos; plan: ținta, apoi grinzile paralele
    transferuri: list[Transfer]

    @property
    def tinta(self) -> Rand:
        return next(r for r in self.randuri if r.tinta)

    @property
    def cedat(self) -> float:
        """Momentul mutat, în total (kNm)."""
        return sum(t.dS for t in self.transferuri)


def din_analiza(an, directie: str) -> Legaturi:
    """Redistribuirea propusă de `redistribuire_plan` / `redistribuire_verticala`."""
    randuri = randuri_analiza(an) if directie == rv.TIP else _randuri_plan(an)
    index = {id(r.grinda): i for i, r in enumerate(randuri)}
    transferuri: list[Transfer] = []
    for a in an.sensuri:
        if a.necesar and (a.ok or a.partial):
            transferuri += imparte([(Capat(index[id(m.grinda)], m.j if m.j >= 0 else a.deschidere, m.sens or a.sens),
                                     m.dk * m.S) for m in a.membri])
    return Legaturi(directie, _fara_neglijabile(randuri), transferuri)


def din_proiect(pr: Proiect, g: GrindaProiect, directie: str) -> Legaturi:
    """Transferurile de felul dat, scrise în grinzile aliniate (pe verticală) sau paralele (în plan) cu `g`."""
    if directie == rv.TIP:
        randuri = randuri_proiect(pr, g, directie)
    else:
        randuri = [rand_aplicat(g, 0, True, directie)] + [rand_aplicat(x, 0, False, directie)
                                                          for x, _ in rp.paralele(pr, g, _setari_plan(pr))]
    grupuri: dict[str, list[tuple[Capat, float]]] = {}
    for i, r in enumerate(randuri):
        for j, d in enumerate(r.grinda.deschideri):
            for x in rv.inregistrari(d.intrari):
                if rv.tip(x) == directie:
                    grupuri.setdefault(x.get("grup", ""), []).append(
                        (Capat(i, j, x["sens"]), float(x["dk"]) * suma_momente(d.intrari, x["sens"])))
    return Legaturi(directie, _fara_neglijabile(randuri), [t for v in grupuri.values() for t in imparte(v)])


def _fara_neglijabile(randuri: list[Rand]) -> list[Rand]:
    """O grindă care ar scrie „+0.0” apare ca neschimbată."""
    for c in (c for r in randuri for v in r.celule for c in v.values()):
        if abs(c.dS) <= NEGLIJABIL and not c.lipsa:
            c.rol = "fara"
    return randuri


def imparte(capete: list[tuple[Capat, float]]) -> list[Transfer]:
    """Săgețile dintre cei care cedează (ΔS < 0) și cei care preiau (ΔS > 0), luați pe rând, în ordinea rândurilor:
    cel mult n + m − 1 săgeți, care nu se încrucișează."""
    def coada(semn: int) -> list[list]:
        return [[c, abs(v)] for c, v in sorted(capete, key=lambda x: (x[0].rand, x[0].deschidere))
                if v * semn > NEGLIJABIL]
    dau, iau = coada(-1), coada(+1)
    out = []
    while dau and iau:
        cat = min(dau[0][1], iau[0][1])
        if cat > NEGLIJABIL:
            out.append(Transfer(dau[0][0], iau[0][0], cat))
        for c in (dau, iau):
            c[0][1] -= cat
            if c[0][1] <= NEGLIJABIL:
                c.pop(0)
    return out


def _setari_plan(pr: Proiect) -> rp.Setari:
    from .propunere import Reguli
    return rp.Setari.din_reguli(Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())


def _randuri_plan(an) -> list[Rand]:
    """Ținta și toate grinzile paralele; aceeași deschidere poate prelua de la mai multe deschideri ale țintei."""
    randuri: dict[int, Rand] = {}

    def rand(x) -> Rand:
        return randuri.setdefault(id(x), Rand(x.etaj, 0, [float(d.intrari["L"]) for d in x.deschideri],
                                              [{} for _ in x.deschideri], x is an.grinda, x))
    rand(an.grinda)
    for a in an.sensuri:
        for m in a.membri:
            celule = rand(m.grinda).celule[m.j]
            if not a.necesar:
                continue
            tinta = m is a.tinta
            c = celule.setdefault(m.sens, Celula(m.k0))
            c.k += m.dk
            c.dS += m.dk * m.S
            c.rol = "cedeaza" if tinta else "preia"
            if tinta and not a.ok:
                c.lipsa = a.deficit
    return list(randuri.values())
