"""Redistribuirile, în ordine, pentru o grindă care nu se poate arma (decizia din 04.12.2026):

1. reazemele grinzii – redistribuirea pe reazemul comun (`Reguli.redistribuire_reazem_comun`, activă implicit),
   inclusă în propunerea obișnuită;
2. reazem → câmp (`redistribuire_camp`, ≤ 10 %): δ minim pe reazemele deficitare;
3. în plan (`redistribuire_plan`, ≤ 5 %): grinzile paralele de pe etaj preiau cât pot (parțial: ținta cedează cât
   permit limita și rezerva, iar restul rămâne pentru pasul următor);
4. pe verticală (`redistribuire_verticala`, ≤ 5 %, ±2 etaje, cu cascada din reguli);

combinate: fiecare pas pornește de la factorii lăsați de cei dinainte, iar toate împreună reduc un moment de reazem
cel mult cu `redistribuire_reducere_maxima` (20 %). După fiecare pas se încearcă propunerea; la primul succes armarea
se aplică. Dacă nici la final nu se găsește o armare, toate modificările se anulează și se raportează deficitul
(mărirea secțiunii nu se propune). Ordinea rulează cu toate cele trei redistribuiri, indiferent de opțiunile lor din
reguli (se cere explicit), cu limitele din reguli.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

from . import redistribuire_camp as rc
from . import redistribuire_plan as rp
from . import redistribuire_verticala as rv
from .proiect import GrindaProiect, Proiect

PASI = ("camp", "plan", "verticala")
NUME = {"camp": "reazem → câmp", "plan": "în plan", "verticala": "pe verticală"}


@dataclass
class Rezolvare:
    grinda: GrindaProiect
    ok: bool = False
    pasi: list[str] = field(default_factory=list)  # jurnalul, pe rânduri
    atinse: list[GrindaProiect] = field(default_factory=list)  # grinzile modificate (de recalculat)
    folosite: list[str] = field(default_factory=list)  # redistribuirile care au rămas aplicate

    def text(self) -> str:
        return "\n".join([f"Redistribuiri automate pentru {self.grinda.titlu} / {self.grinda.etaj}: "
                          + ("✔ armare găsită" if self.ok else "✘ nu ajung")] + ["  " + p for p in self.pasi])


def _instantaneu(pr: Proiect) -> dict:
    return {x.id: [(deepcopy(d.intrari), deepcopy(d.rezultat)) for d in x.deschideri] for x in pr.grinzi}


def _restaureaza(pr: Proiect, inst: dict) -> None:
    for x in pr.grinzi:
        for d, (intr, rez) in zip(x.deschideri, inst.get(x.id, [])):
            d.intrari, d.rezultat = intr, rez


def _recalculeaza(grinzi, pr: Proiect) -> None:
    from .cli import _prag, calculeaza_grinda
    prag, activ = _prag(pr)
    for x in grinzi:
        calculeaza_grinda(x, prag, activ)


def rezolva(pr: Proiect, g: GrindaProiect, reguli=None, pasi=PASI) -> Rezolvare:
    """Încearcă redistribuirile în ordine pentru `g`; modifică proiectul doar dacă se găsește o armare."""
    from .propunere import Reguli, aplica, propune
    reguli = deepcopy(reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli()))
    r_camp = deepcopy(reguli)
    r_camp.redistribuire_camp = "camp" in pasi
    rez = Rezolvare(g)
    inst = _instantaneu(pr)
    atinse: dict[str, GrindaProiect] = {}

    def incearca(eticheta: str) -> bool:
        p = propune(g, r_camp)
        if p.ok:
            aplica(g, p.solutie)
            atinse[g.id] = g
            rez.pasi.append(f"{eticheta}: armarea se găsește – " + "; ".join(p.solutie.text(p.model)))
            for m in p.mesaje[:2]:
                rez.pasi.append(f"   {m}")
            return True
        rez.pasi.append(f"{eticheta}: încă insuficientă")
        return False

    if incearca("Reazemele grinzii" + (" + reazem → câmp" if "camp" in pasi else "")):
        return _final(pr, rez, atinse, True, inst)
    s_camp = rc.Setari.din_reguli(r_camp)
    if "camp" in pasi:  # δ parțial (≤ limită) pe țintă, ca pașii următori să vadă momentele reduse
        delte, motive = rc.necesar(g, r_camp, s_camp, partial=True)
        if delte is not None:
            rc.seteaza(g, delte, s_camp, "necesar")
            atinse[g.id] = g
            rez.folosite.append("camp")
            rez.pasi.append("Reazem → câmp: " + "; ".join(rc.text(g)))
        rez.pasi += [f"   {m}" for m in motive]
    if "plan" in pasi:
        an = rp.analizeaza(pr, g, reguli, partial=True)
        rez.pasi += ["   " + x for x in rp.text(an).splitlines()]
        if an.aplicabil:
            for x, _st in rp.aplica_si_rearmeaza(pr, an, r_camp):
                atinse[x.id] = x
            rez.folosite.append("plan")
            _recalculeaza(list(atinse.values()), pr)
            if incearca("După redistribuirea în plan"):
                return _final(pr, rez, atinse, True, inst)
    if "verticala" in pasi:
        an = rv.analizeaza(pr, g, reguli)
        rez.pasi += ["   " + x for x in rv.text(an).splitlines()]
        if an.aplicabil:
            for x, _st in rv.aplica_si_rearmeaza(pr, an, r_camp):
                atinse[x.id] = x
            rez.folosite.append("verticala")
            _recalculeaza(list(atinse.values()), pr)
            if incearca("După redistribuirea pe verticală"):
                return _final(pr, rez, atinse, True, inst)
    return _final(pr, rez, atinse, False, inst)


def _final(pr: Proiect, rez: Rezolvare, atinse: dict, ok: bool, inst: dict) -> Rezolvare:
    rez.ok = ok
    if not ok:
        _restaureaza(pr, inst)
        rez.folosite = []
        rez.atinse = []
        rez.pasi.append("Nici cu toate redistribuirile (în limitele din reguli) grinda nu se poate arma; modificările "
                        "s-au anulat. Deficitul rămâne de rezolvat de proiectant.")
        return rez
    rez.atinse = list(atinse.values())
    _recalculeaza(rez.atinse, pr)
    return rez
