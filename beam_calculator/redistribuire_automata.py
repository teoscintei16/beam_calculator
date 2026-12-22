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


def anuleaza_pentru(pr: Proiect, grinzi: list[GrindaProiect]) -> list[GrindaProiect]:
    """Șterge redistribuirile grinzilor alese și transferurile pereche din restul proiectului."""
    ids = {g.id for g in grinzi}
    grupuri = {r.get("grup") for g in grinzi for d in g.deschideri for r in rv.inregistrari(d.intrari)}
    atinse = []
    for g in pr.grinzi:
        schimbata = False
        for d in g.deschideri:
            x = d.intrari
            transferuri = rv.inregistrari(x)
            ramase = [r for r in transferuri if r.get("grup") not in grupuri]
            transfer_anulat = len(ramase) != len(transferuri)
            redistribuire_locala = g.id in ids and (x.get("redistribuire_camp") or x.get("redistribuire_reazeme"))
            if transfer_anulat:
                x["redistribuire_verticala"] = ramase or None
            if redistribuire_locala:
                x["redistribuire_camp"] = None
                x["redistribuire_reazeme"] = None
            if transfer_anulat or redistribuire_locala:
                d.rezultat = None
                schimbata = True
        if schimbata:
            atinse.append(g)
    return atinse


def _recalculeaza(grinzi, pr: Proiect, fara_reazem_comun=()) -> None:
    from .calcul_grinda import calculeaza_grinda
    from .redistribuire import prag_din_reguli
    prag, activ = prag_din_reguli(pr.reguli_armare)
    for x in grinzi:
        calculeaza_grinda(x, prag, activ and x.id not in fara_reazem_comun, pr.reguli_armare)


def rezolva(pr: Proiect, g: GrindaProiect, reguli=None, pasi=PASI, progres=None) -> Rezolvare:
    """Încearcă redistribuirile în ordine pentru `g`; modifică proiectul doar dacă se găsește o armare. `progres(k, n,
    text)` se cheamă înaintea fiecărei căutări; o excepție ridicată de el oprește lucrul la mijloc (proiectul rămâne
    cum era atunci, deci cine vrea să poată opri dă o copie)."""
    from .propunere import Reguli, aplica, propune
    reguli = deepcopy(reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli()))
    r_camp = deepcopy(reguli)
    r_camp.redistribuire_camp = "camp" in pasi
    rez = Rezolvare(g)
    inst = _instantaneu(pr)
    atinse: dict[str, GrindaProiect] = {}

    def anunta(text: str) -> None:
        if progres:
            progres(len(rez.folosite), len(pasi) + 1, text)

    def incearca(eticheta: str) -> bool:
        anunta(f"{eticheta}: se caută armarea")
        p = propune(g, r_camp)
        if p.ok and p.solutie.ok_etrieri and all(v["ok"] for v in p.verificare):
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
    if "camp" in pasi:
        anunta("Reazem → câmp: se caută δ necesar")
        # δ parțial (≤ limită) pe țintă, ca pașii următori să vadă momentele reduse
        delte, motive = rc.necesar(g, r_camp, s_camp, partial=True)
        if delte is not None:
            rc.seteaza(g, delte, s_camp, "necesar")
            atinse[g.id] = g
            rez.folosite.append("camp")
            rez.pasi.append("Reazem → câmp: " + "; ".join(rc.text(g)))
        rez.pasi += [f"   {m}" for m in motive]
    if "plan" in pasi:
        anunta("În plan: se verifică grinzile paralele")
        an = rp.analizeaza(pr, g, reguli, partial=True)
        rez.pasi += ["   " + x for x in rp.text(an).splitlines()]
        if an.aplicabil:
            for x, _st in rp.aplica_si_rearmeaza(pr, an, r_camp, anunta):
                atinse[x.id] = x
            rez.folosite.append("plan")
            _recalculeaza(list(atinse.values()), pr)
            if incearca("După redistribuirea în plan"):
                return _final(pr, rez, atinse, True, inst)
    if "verticala" in pasi:
        anunta("Pe verticală: se verifică etajele vecine")
        an = rv.analizeaza(pr, g, reguli)
        rez.pasi += ["   " + x for x in rv.text(an).splitlines()]
        if an.aplicabil:
            for x, _st in rv.aplica_si_rearmeaza(pr, an, r_camp, anunta):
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


# ---------------------------------------------------------------- toate grinzile („Propune și calculează tot”)


@dataclass
class StareGrinda:
    grinda: GrindaProiect
    stare: str  # "propunere" | "redistribuiri" | "insuficienta" | "date" | "eroare" | "oprit"
    mesaj: str = ""
    rezolvare: Rezolvare | None = None

    @property
    def ok(self) -> bool:
        return bool(self.grinda.deschideri) and all((d.rezultat or {}).get("ok") for d in self.grinda.deschideri)

    def text(self) -> str:
        if self.stare == "redistribuiri" and self.rezolvare is not None:
            return "armată cu redistribuiri (" + ", ".join(NUME[p] for p in self.rezolvare.folosite) + ")"
        return {"propunere": "armată din propunere", "insuficienta": "armare insuficientă",
                "date": "date incomplete", "eroare": "eroare", "oprit": "neprelucrată (oprit)"}[self.stare] + (
            f": {self.mesaj}" if self.mesaj else "")


def armeaza_tot(pr: Proiect, grinzi: list[GrindaProiect] | None = None, reguli=None, pasi=PASI,
                progres=None, *, fara_reazem_comun=(), procese: int = 0) -> list[StareGrinda]:
    """Propunerea de armare pentru grinzile date (implicit toate), apoi calculul proiectului, apoi – pentru cele
    insuficiente – redistribuirile în ordine (`rezolva`, cu pașii `pasi`; fără pași = doar propunerea), apoi calculul
    final al tuturor grinzilor. Ordinea (întâi toate propunerile) face ca donorii redistribuirilor să aibă deja armarea
    propusă. `progres(k, n, text) -> bool`: False oprește (grinzile rămase se marchează „oprit”).
    `procese`: câte procese caută propunerile (0 = automat; vezi `propunere.paralel`); rezultatul e același."""
    from .propunere import Reguli, aplica
    from .propunere.paralel import propune_multe
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    grinzi = list(pr.grinzi if grinzi is None else grinzi)
    stari: dict[str, StareGrinda] = {}
    n = len(grinzi)
    propuneri = propune_multe(grinzi, reguli, procese,
                              None if progres is None else lambda k, _n, text: progres(k, 2 * n, text))
    for g, p in zip(grinzi, propuneri):
        if p is None:
            stari[g.id] = StareGrinda(g, "oprit")
        elif isinstance(p, Exception):
            stari[g.id] = StareGrinda(g, "eroare", str(p))
        elif p.ok and p.solutie.ok_etrieri and all(v["ok"] for v in p.verificare):
            aplica(g, p.solutie)
            stari[g.id] = StareGrinda(g, "propunere")
        else:
            stari[g.id] = StareGrinda(g, "date" if p.status == "date" else "insuficienta", "; ".join(p.mesaje[:1]))
    oprit = any(p is None for p in propuneri)
    _recalculeaza(pr.grinzi, pr, fara_reazem_comun)
    for k, g in enumerate(grinzi):
        st = stari[g.id]
        if st.stare != "insuficienta" or not pasi:
            continue
        if oprit or (progres is not None and progres(n + k, 2 * n, f"redistribuiri: {g.titlu} · {g.etaj}") is False):
            oprit = True
            continue
        try:
            rez = rezolva(pr, g, reguli, pasi)
        except Exception as e:  # noqa: BLE001
            st.stare, st.mesaj = "eroare", str(e)
            continue
        st.rezolvare = rez
        if rez.ok:
            st.stare, st.mesaj = "redistribuiri", ""
    _recalculeaza(pr.grinzi, pr, fara_reazem_comun)
    if progres is not None:
        progres(2 * n, 2 * n, "gata")
    return [stari[g.id] for g in grinzi]
