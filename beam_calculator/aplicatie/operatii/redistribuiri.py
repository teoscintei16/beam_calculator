"""Redistribuirile de momente ale unei grinzi: reazem → câmp, reazem → reazem, în plan, pe verticală, automat.

Fiecare fel are modulul lui, deci se poate opri din Setări. O redistribuire care atinge mai multe grinzi le
recalculează pe toate și se anulează cu un singur pas.
"""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from functools import partial
from typing import Literal, TypedDict
from weakref import WeakKeyDictionary

from ... import avertizari, desen
from ... import redistribuire as red
from ... import redistribuire_automata as ra
from ... import redistribuire_camp as rc
from ... import redistribuire_legaturi as rl
from ... import redistribuire_manuala as rm
from ... import redistribuire_plan as rp
from ... import redistribuire_verticala as rv
from ...desen import Desen
from ...proiect import GrindaProiect
from ..erori import EroareAplicatie
from ..lucrari import Lucrare
from ..registru import operatie
from ..sesiune import Sesiune
from .comune import RezumatGrinda, rezumat_grinda
from .grinda import alege_deschiderea, calculeaza_grinzi, dupa_modificare, nume, transferuri
from .grinda_date import Fata, FataGrinda, LocEcran

SENS = {"st": "I", "dr": "J"}
Directie = Literal["plan", "verticala"]
_ANALIZE = {"plan": rp, "verticala": rv}


class SageataReazeme(TypedDict):
    """O redistribuire aleasă între două reazeme ale grinzii."""

    cedeaza: FataGrinda
    preia: FataGrinda
    deficit: float | None  # null = acum reazemul nu are deficit
    ok: bool
    text: str


class FactorSeism(TypedDict):
    """Factorul momentelor din seism pe un reazem, din redistribuirile în plan și pe verticală."""

    deschidere: int
    sectiune: Fata
    factor: float


class StareRedistribuiri(TypedDict):
    """Redistribuirile active ale grinzii."""

    reazeme: list[SageataReazeme]
    camp: list[str]
    plan: bool
    verticala: bool
    manuala: bool
    factori: list[FactorSeism]


class AnalizaRedistribuire(TypedDict):
    """Ce ar face redistribuirea în plan sau pe verticală, înainte de aplicare."""

    necesara: bool
    aplicabila: bool
    text: str
    avertizari: list[str]


class GrindaLegata(TypedDict):
    """O grindă din desenul redistribuirii."""

    id: str
    titlu: str
    etaj: str
    cedat: float  # kNm, pe toate deschiderile și sensurile
    preluat: float
    factor_minim: float  # factorul momentelor din seism, cel mai mic / cel mai mare
    factor_maxim: float


class DesenLegaturi(TypedDict):
    """Desenul unei redistribuiri între grinzi; `cheie.deschidere` din desen = indexul în `grinzi`."""

    desen: Desen
    aleasa: int  # indexul grinzii cerute
    grinzi: list[GrindaLegata]
    mutat: float  # kNm, în total


class CandidatRedistribuire(TypedDict):
    cheie: str
    eticheta: str
    tip: Directie
    rezerva: float


class CandidatiRedistribuire(TypedDict):
    """Grinzile care pot prelua moment de la un reazem ales."""

    moment: float
    factor: float
    factor_minim: float
    reducere_necesara: float
    candidati: list[CandidatRedistribuire]


class RezultatRedistribuire(TypedDict):
    ok: bool
    mesaj: str
    grinzi: list[RezumatGrinda]  # grinzile atinse


class RezultatAutomat(TypedDict):
    """Redistribuirile automate, în ordine: reazem → câmp, în plan, pe verticală."""

    ok: bool
    folosite: list[str]
    jurnal: list[str]
    grinzi: list[RezumatGrinda]


def _rezumate(grinzi: Iterable[GrindaProiect]) -> list[RezumatGrinda]:
    return [rezumat_grinda(g) for g in grinzi]


def _toate(s: Sesiune) -> list[str]:
    """Redistribuirile între grinzi pot atinge orice grindă: istoricul le ține pe toate."""
    return [g.id for g in s.proiect.grinzi]


def _anunta_atinse(s: Sesiune, descriere: str, f) -> tuple[list[GrindaProiect], object]:
    """Rulează `f(proiect) -> (grinzile atinse, rezultat)` ca o singură modificare, cu recalcul."""
    with s.modifica(descriere, _toate(s)) as p:
        atinse, rezultat = f(p)
        calculeaza_grinzi(p, atinse)
    return atinse, rezultat


# ---------------------------------------------------------------- starea


@operatie("redistribuiri.stare")
def stare(s: Sesiune, id: str) -> StareRedistribuiri:  # noqa: A002 – numele din contract
    """Redistribuirile active ale grinzii."""
    with s.lacat:
        g, p = s.grinda(id), s.proiect
        dupa = {t.cedeaza: t for t in transferuri(p, g) if t.manual}
        sageti = []
        for c, pr in red.manuale(g):
            t = dupa.get(c)
            sageti.append(SageataReazeme(
                cedeaza=FataGrinda(deschidere=c[0], sectiune=c[1]), preia=FataGrinda(deschidere=pr[0], sectiune=pr[1]),
                deficit=None if t is None else float(t.deficit), ok=t is None or bool(t.ok),
                text="Reazemul nu are deficit acum, deci nu cedează nimic." if t is None else red.text(g, t)))
        factori = [FactorSeism(deschidere=i, sectiune=f, factor=float(k)) for i, d in enumerate(g.deschideri)
                   for f, sens in SENS.items() if abs((k := rv.factor(d.intrari, sens)) - 1) > 1e-6]
        return StareRedistribuiri(
            reazeme=sageti, camp=rc.text(g) if rc.are(g) else [], plan=rp.are_transferuri(p, g),
            verticala=rv.are_transferuri(p, g), manuala=rm.are_transferuri(p, g), factori=factori)


# ---------------------------------------------------------------- în interiorul grinzii


@operatie("redistribuiri.camp", modul="redistribuire_camp")
def camp(s: Sesiune, id: str, deschidere: int, fata: Fata, delta: float) -> list[int]:  # noqa: A002
    """Mută fracțiunea δ din momentul reazemului în câmp (0 = fără); întoarce deschiderile atinse."""
    g = s.grinda(id)
    alege_deschiderea(g, deschidere)
    reguli = avertizari.reguli_din(s.proiect.reguli_armare)
    limita = rc.limita_fata(g, deschidere, fata, reguli)
    if not 0 <= delta <= limita + 1e-9:
        raise EroareAplicatie(f"δ poate fi între 0 și {limita:.0%} pe acest reazem (limita din reguli și reducerea "
                              "combinată).", "delta", limita=limita)
    with s.modifica(f"Redistribuire reazem → câmp D{deschidere + 1} {fata}, {nume(g)}", [id]) as p:
        atinse = rc.seteaza_fata(g, deschidere, fata, delta, rc.Setari.din_reguli(reguli))
        dupa_modificare(s, p, [g])
    return atinse


@operatie("redistribuiri.reazeme", modul="redistribuire_reazeme")
def reazeme(s: Sesiune, id: str, cedeaza: FataGrinda, preia: FataGrinda | None) -> StareRedistribuiri:  # noqa: A002
    """Alege reazemul care preia deficitul altui reazem al grinzii; null = șterge săgeata."""
    g = s.grinda(id)
    fete = []
    for f in (cedeaza, preia):
        if f is not None:
            if f.get("sectiune") not in SENS:
                raise EroareAplicatie("Săgeata leagă două reazeme.", "reazem")
            alege_deschiderea(g, f.get("deschidere", -1))
            fete.append((f["deschidere"], f["sectiune"]))
    if preia is not None and fete[0] == fete[1]:
        raise EroareAplicatie("Reazemul care cedează și cel care preia sunt aceleași.", "reazem")
    if preia is not None and red.fete_comune(g, *fete):
        raise EroareAplicatie("Cele două fețe ale aceluiași reazem se redistribuie automat.", "reazem_comun")
    with s.modifica(f"Redistribuire între reazeme, {nume(g)}", [id]) as p:
        try:
            if preia is None:
                red.sterge_manual(g, fete[0])
            else:
                red.seteaza_manual(g, *fete)
        except ValueError as e:
            raise EroareAplicatie(str(e), "reazem") from e
        dupa_modificare(s, p, [g])
    return stare(s, id)


# ---------------------------------------------------------------- între grinzi


_analize: WeakKeyDictionary[Sesiune, dict] = WeakKeyDictionary()  # (id, directia) → (revizia, analiza)


def _analiza(s: Sesiune, id_: str, directie: Directie):
    """Analiza grinzii. Cea făcută pentru aceeași revizie a proiectului se refolosește: textul, desenul și aplicarea
    pornesc de la aceleași numere, iar căutarea armării maxime a vecinilor (partea lentă) se face o singură dată."""
    g, pastrate = s.grinda(id_), _analize.setdefault(s, {})
    revizie, an = pastrate.get((id_, directie), (None, None))
    if revizie != s.revizie:
        an = _ANALIZE[directie].analizeaza(s.proiect, g, avertizari.reguli_din(s.proiect.reguli_armare))
        pastrate[id_, directie] = s.revizie, an
    return g, an


def _arata(s: Sesiune, id_: str, directie: Directie) -> AnalizaRedistribuire:
    with s.lacat:
        _, an = _analiza(s, id_, directie)
        return AnalizaRedistribuire(necesara=an.necesar, aplicabila=an.aplicabil, text=_ANALIZE[directie].text(an),
                                    avertizari=list(an.avertizari))


def _aplica(s: Sesiune, id_: str, directie: Directie) -> RezultatRedistribuire:
    with s.lacat:
        g, an = _analiza(s, id_, directie)
        if not an.aplicabil:
            raise EroareAplicatie("Redistribuirea nu este necesară sau grinzile vecine nu au rezervă.",
                                  "redistribuire_neaplicabila", text=_ANALIZE[directie].text(an))

        def f(p):
            rezultat = _ANALIZE[directie].aplica_si_rearmeaza(p, an, avertizari.reguli_din(p.reguli_armare))
            return [x for x, _ in rezultat], rezultat
        atinse, rezultat = _anunta_atinse(s, f"Redistribuire {ra.NUME[directie]}, {nume(g)}", f)
        return RezultatRedistribuire(ok=all((d.rezultat or {}).get("ok") for x in atinse for d in x.deschideri),
                                     mesaj="; ".join(f"{nume(x)}: {st}" for x, st in rezultat),
                                     grinzi=_rezumate(atinse))


def _legata(r) -> GrindaLegata:
    celule = [c for v in r.celule for c in v.values()]
    k = [1.0, *(c.k for c in celule)]
    return GrindaLegata(id=r.grinda.id, titlu=r.grinda.titlu, etaj=r.grinda.etaj, factor_minim=float(min(k)),
                        factor_maxim=float(max(k)), cedat=float(-sum(c.dS for c in celule if c.dS < 0)),
                        preluat=float(sum(c.dS for c in celule if c.dS > 0)))


@operatie("redistribuiri.desen")
def desenul(s: Sesiune, id: str, directie: Directie, sursa: Literal["analiza", "proiect"],  # noqa: A002
            loc: LocEcran | None = None, compact: bool = False) -> DesenLegaturi:
    """Desenul redistribuirii între grinzi: cea propusă (`analiza`) sau cea aplicată deja (`proiect`). `compact`:
    numai săgețile și cifrele, pentru un loc mic."""
    if sursa == "analiza" and not s.setari.modul_activ(f"redistribuire_{directie}"):
        raise EroareAplicatie("Redistribuirea este oprită. O poți porni din Setări.", "modul_oprit")
    with s.lacat:
        g = s.grinda(id)
        legaturi = rl.din_analiza(_analiza(s, id, directie)[1], directie) if sursa == "analiza" else \
            rl.din_proiect(s.proiect, g, directie)
        fa = partial(desen.verticala if directie == "verticala" else desen.plan, legaturi, compact=compact)
        return DesenLegaturi(desen=desen.pentru_ecran(fa, loc["latime"], loc["inaltime"]) if loc else fa(),
                             aleasa=next(i for i, r in enumerate(legaturi.randuri) if r.tinta),
                             grinzi=[_legata(r) for r in legaturi.randuri], mutat=float(legaturi.cedat))


@operatie("redistribuiri.analiza_plan", modul="redistribuire_plan")
def analiza_plan(s: Sesiune, id: str) -> AnalizaRedistribuire:  # noqa: A002
    """Ce ar prelua grinzile paralele de pe același etaj."""
    return _arata(s, id, "plan")


@operatie("redistribuiri.aplica_plan", modul="redistribuire_plan")
def aplica_plan(s: Sesiune, id: str) -> RezultatRedistribuire:  # noqa: A002
    """Redistribuie momentele din seism spre grinzile paralele și rearmează grinzile atinse."""
    return _aplica(s, id, "plan")


@operatie("redistribuiri.analiza_verticala", modul="redistribuire_verticala")
def analiza_verticala(s: Sesiune, id: str) -> AnalizaRedistribuire:  # noqa: A002
    """Ce ar prelua grinzile aliniate de pe etajele vecine."""
    return _arata(s, id, "verticala")


@operatie("redistribuiri.aplica_verticala", modul="redistribuire_verticala")
def aplica_verticala(s: Sesiune, id: str) -> RezultatRedistribuire:  # noqa: A002
    """Redistribuie momentele din seism spre etajele vecine și rearmează grinzile atinse."""
    return _aplica(s, id, "verticala")


def _cheie(c: rm.Candidat) -> str:
    m = c.membru
    return f"{m.grinda.id}:{m.j}:{m.sens}:{c.tip}"


def _candidati(s: Sesiune, id_: str, deschidere: int, fata: Fata):
    """Ținta și candidații din modulele pornite."""
    g = s.grinda(id_)
    alege_deschiderea(g, deschidere)
    active = {t for t in _ANALIZE if s.setari.modul_activ(f"redistribuire_{t}")}
    if not active:
        raise EroareAplicatie("Redistribuirile în plan și pe verticală sunt oprite. Le poți porni din Setări.",
                              "modul_oprit")
    tinta, lista = rm.candidati(s.proiect, g, deschidere, SENS[fata], avertizari.reguli_din(s.proiect.reguli_armare))
    return g, tinta, [c for c in lista if c.tip in active]


@operatie("redistribuiri.candidati")
def candidati(s: Sesiune, id: str, deschidere: int, fata: Fata) -> CandidatiRedistribuire:  # noqa: A002
    """Grinzile vecine care pot prelua moment de la un reazem, cu rezerva lor."""
    with s.lacat:
        _, t, lista = _candidati(s, id, deschidere, fata)
        return CandidatiRedistribuire(
            moment=float(t.S), factor=float(t.k0), factor_minim=float(t.k_jos), reducere_necesara=_necesara(t),
            candidati=[CandidatRedistribuire(cheie=_cheie(c), eticheta=c.eticheta, tip=c.tip, rezerva=float(c.rezerva))
                       for c in lista])


def _necesara(t: rv.Membru) -> float:
    return max(min(t.k0 - t.k_tinta if t.deficitar else 0.0, t.k0 - t.k_jos), 0.0)


@operatie("redistribuiri.transfera")
def transfera(s: Sesiune, id: str, deschidere: int, fata: Fata, spre: list[str],  # noqa: A002
              reducere: float | None = None) -> RezultatRedistribuire:
    """Mută moment de la un reazem spre grinzile alese (`cheie` din candidați); fără reducere: cât este necesar."""
    with s.lacat:
        g, tinta, lista = _candidati(s, id, deschidere, fata)
        for c in lista:
            c.ales = _cheie(c) in spre
        if sum(c.ales for c in lista) != len(set(spre)) or not spre:
            raise EroareAplicatie("Alege grinzile care preiau din lista de candidați.", "candidati")
        cat = _necesara(tinta) if reducere is None else reducere
        if cat <= 1e-9:
            raise EroareAplicatie("Reazemul nu are deficit. Scrie cât vrei să reduci momentul.", "fara_deficit")
        ok, mesaj = rm.distribuie(tinta, lista, cat)
        if abs(tinta.dk) <= rm.TOL:
            raise EroareAplicatie(f"Nu s-a mutat nimic: {mesaj}.", "candidati")
        atinse, _ = _anunta_atinse(s, f"Redistribuire aleasă, {nume(g)}",
                                   lambda p: (rm.aplica(p, g, deschidere, SENS[fata], tinta, lista), None))
        return RezultatRedistribuire(ok=ok, mesaj=mesaj, grinzi=_rezumate(atinse))


# ---------------------------------------------------------------- automat și anulare


@operatie("redistribuiri.automat", lucrare=True)
def automat(s: Sesiune, lucrare: Lucrare, id: str) -> RezultatAutomat:  # noqa: A002
    """Încearcă redistribuirile în ordine (câmp, plan, verticală), numai cu modulele pornite; dacă nici așa armătura
    nu ajunge, proiectul rămâne neschimbat și se întoarce jurnalul. Se poate opri între două căutări."""
    pasi = tuple(x for x in ra.PASI if s.setari.modul_activ(f"redistribuire_{x}"))
    if not pasi:
        raise EroareAplicatie("Toate redistribuirile sunt oprite. Le poți porni din Setări.", "modul_oprit")
    with s.lacat:
        g = s.grinda(id)
        lucrare.progres(0, len(pasi) + 1, f"Se caută redistribuirile pentru {nume(g)}")
        candidat, revizie = deepcopy(s.proiect), s.revizie
    rez = ra.rezolva(candidat, candidat.grinda(id), avertizari.reguli_din(candidat.reguli_armare), pasi,
                     lucrare.progres)
    lucrare.progres(len(pasi) + 1, len(pasi) + 1)
    if not rez.ok:
        return RezultatAutomat(ok=False, folosite=[], jurnal=list(rez.pasi), grinzi=[])
    with s.lacat:
        if s.revizie != revizie:
            raise EroareAplicatie("Proiectul s-a schimbat între timp. Pornește din nou redistribuirea.",
                                  "proiect_schimbat")
        atinse = [x.id for x in rez.atinse]
        with s.modifica(f"Redistribuiri automate, {nume(g)}", atinse) as p:
            for i in atinse:
                p.grinda(i).deschideri = candidat.grinda(i).deschideri
        return RezultatAutomat(ok=True, folosite=[ra.NUME[x] for x in rez.folosite], jurnal=list(rez.pasi),
                               grinzi=_rezumate(s.grinda(i) for i in atinse))


@operatie("redistribuiri.anuleaza")
def anuleaza(s: Sesiune, id: str, fel: Literal["camp", "reazeme", "plan", "verticala", "manuala", "toate"] = "toate"  # noqa: A002
             ) -> list[RezumatGrinda]:
    """Șterge redistribuirile grinzii (toate sau de un singur fel), cu perechile lor din alte grinzi, și recalculează."""
    g = s.grinda(id)

    def f(p):
        if fel == "toate":
            return ra.anuleaza_pentru(p, [g]), None
        if fel in ("plan", "verticala"):
            return _ANALIZE[fel].anuleaza(p, g), None
        if fel == "manuala":
            return rm.anuleaza(p, g), None
        for d in g.deschideri:
            d.intrari[red.CHEIE_MANUAL if fel == "reazeme" else "redistribuire_camp"] = None
        return [g], None
    return _rezumate(_anunta_atinse(s, f"Redistribuiri anulate, {nume(g)}", f)[0])
