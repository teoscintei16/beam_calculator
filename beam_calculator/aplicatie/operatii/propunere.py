"""Propunerea armării: pe o grindă (variante, cu previzualizare pe schiță) și pe tot proiectul.

Propunerea lucrează pe copii și nu schimbă proiectul; ultimul rezultat rămâne ținut minte pe sesiune, până când este
aplicat sau grinda se schimbă.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, fields, replace
from typing import Literal, TypedDict
from weakref import WeakKeyDictionary

from ... import armare as arm
from ... import avertizari, diferente, propunere
from ... import redistribuire_automata as ra
from ...desen.primitive import Desen
from ...propunere import Propunere, Reguli, Solutie
from ...proiect import GrindaProiect, Proiect, configuratie
from ..erori import EroareAplicatie
from ..lucrari import Lucrare
from ..registru import operatie
from ..sesiune import Sesiune
from .comune import RezumatGrinda, rezumat_grinda
from .grinda import VedereGrinda, calculeaza_grinzi, cere_diagramele, deseneaza, nume
from .grinda_date import FataGrinda, LocEcran, finit


class ZonaPropusa(TypedDict):
    """Armătura propusă într-o zonă, lângă cea de acum."""

    eticheta: str
    fete: list[FataGrinda]
    acum: str
    propus: str
    As_acum: float
    As: float
    M_Ed: float
    M_Rd: float
    raport: float | None
    schimbata: bool


class EtrieriPropusi(TypedDict):
    deschidere: int
    eticheta: str
    acum: str
    propus: str
    inclinate: str
    ok: bool
    motiv: str
    schimbati: bool


class VerificarePropunere(TypedDict):
    eticheta: str
    ok: bool
    probleme: list[str]
    avertizari: list[str]


class MetriciPropunere(TypedDict):
    bare: int
    familii: int
    randuri: int
    diametru_maxim: float
    arie: float


class VariantaPropunere(TypedDict):
    index: int
    profil: str
    ok: bool  # se poate aplica: etrierii ajung și toate deschiderile trec
    rezumat: RezumatGrinda  # grinda, dacă se aplică varianta
    zone: list[ZonaPropusa]
    etrieri: list[EtrieriPropusi]
    verificari: list[VerificarePropunere]
    metrici: MetriciPropunere
    diferente: list[str]


class RezultatPropunere(TypedDict):
    """Propunerea pe o grindă; `variante` e goală când armătura maximă nu ajunge sau datele sunt incomplete."""

    id: str
    stare: Literal["ok", "insuficient", "date"]
    variante: list[VariantaPropunere]
    mesaje: list[str]
    diagnostic: list[str]
    timp: float


class GrindaPropunereTot(TypedDict):
    id: str
    titlu: str
    etaj: str
    ok: bool
    text: str
    inainte: RezumatGrinda
    dupa: RezumatGrinda
    schimbari: list[str]


class RezultatPropunereTot(TypedDict):
    """Propunerea pe mai multe grinzi, înainte de aplicare."""

    revizie: int
    total: int
    verificate: int
    schimbate: int
    redistribuiri_eliminate: bool
    grinzi: list[GrindaPropunereTot]


@dataclass
class _PeGrinda:
    sursa: GrindaProiect  # grinda pentru care s-a căutat
    reguli: Reguli
    solutii: list[Solutie]
    candidati: list[GrindaProiect]  # câte o copie cu varianta aplicată și calculată
    aplicabile: list[bool]


@dataclass
class _Memorie:
    grinda: _PeGrinda | None = None
    tot: tuple[int, Proiect, set[str]] | None = None  # revizia, proiectul candidat, grinzile schimbate


_memorii: WeakKeyDictionary[Sesiune, _Memorie] = WeakKeyDictionary()


def _memorie(s: Sesiune) -> _Memorie:
    return _memorii.setdefault(s, _Memorie())


def _date_de_calcul(g: GrindaProiect) -> tuple:
    return (g.materiale, g.armare_continua,
            [(d.intrari, d.lumina(), d.separata_de_precedenta, d.rand1_comun_cu_precedenta) for d in g.deschideri])


# ---------------------------------------------------------------- o grindă


def _zone(g: GrindaProiect, p: Propunere, sol: Solutie) -> list[ZonaPropusa]:
    out = []
    for z in p.model.zone:
        v = sol.variante[z.id]
        acum = [configuratie(g.deschideri[x.deschidere].intrari, x.fata) for x in z.parti]
        out.append(ZonaPropusa(
            eticheta=z.eticheta, fete=[FataGrinda(deschidere=x.deschidere, sectiune=x.fata) for x in z.parti],
            acum=" | ".join(dict.fromkeys(arm.text(c) for c in acum)), propus=v.text,
            As_acum=min(arm.arie(c) for c in acum), As=float(v.As), M_Ed=float(v.M_Ed), M_Rd=float(v.M_Rd),
            raport=finit(v.raport), schimbata=any(c != v.cfg for c in acum)))
    return out


def _etrieri(g: GrindaProiect, candidat: GrindaProiect, sol: Solutie) -> list[EtrieriPropusi]:
    out = []
    for e in sol.etrieri:
        acum = diferente.text_etrieri(g.deschideri[e.deschidere].intrari)
        propus = diferente.text_etrieri(candidat.deschideri[e.deschidere].intrari)
        out.append(EtrieriPropusi(deschidere=e.deschidere, eticheta=e.eticheta, acum=acum, propus=propus,
                                  inclinate=e.text_inclinate, ok=bool(e.ok), motiv=e.motiv, schimbati=acum != propus))
    return out


def _varianta(k: int, g: GrindaProiect, candidat: GrindaProiect, p: Propunere, sol: Solutie, reguli: Reguli
              ) -> VariantaPropunere:
    verificari = p.verificare if sol is p.solutie else propunere.verifica(g, sol, reguli)
    m = sol.metrici
    return VariantaPropunere(
        index=k, profil=p.reguli.profile[sol.profil].nume,
        ok=sol.ok_etrieri and bool(verificari) and all(v["ok"] for v in verificari),
        rezumat=rezumat_grinda(candidat), zone=_zone(g, p, sol), etrieri=_etrieri(g, candidat, sol),
        verificari=[VerificarePropunere(eticheta=str(v["eticheta"]), ok=bool(v["ok"]), probleme=list(v["probleme"]),
                                        avertizari=list(v["avertizari"])) for v in verificari],
        metrici=MetriciPropunere(bare=int(m["bare"]), familii=int(m["familii"]), randuri=int(m["randuri"]),
                                 diametru_maxim=float(m["dmax"]), arie=float(m["arie"])),
        diferente=diferente.diferente_grinda(g, candidat))


@operatie("propunere.grinda", modul="propunere", lucrare=True)
def grinda(s: Sesiune, lucrare: Lucrare, id: str, cu_redistribuire_camp: bool = False  # noqa: A002
           ) -> RezultatPropunere:
    """Caută armătura grinzii; întoarce variantele, fără să schimbe proiectul."""
    with s.lacat:
        proiect = replace(s.proiect, grinzi=[])
        g = deepcopy(s.grinda(id))
        reguli = deepcopy(avertizari.reguli_din(proiect.reguli_armare))
    if cu_redistribuire_camp:
        if not s.setari.modul_activ("redistribuire_camp"):
            raise EroareAplicatie("Redistribuirea reazem → câmp este oprită. O poți porni din Setări.", "modul_oprit",
                                  modul="redistribuire_camp")
        reguli.redistribuire_camp = True
    lucrare.progres(0, 2, f"Se caută armătura pentru {nume(g)}")
    p = propunere.propune(g, reguli)
    lucrare.progres(1, 2, "Se verifică variantele")
    solutii = [p.solutie, *p.alternative] if p.ok else []
    candidati = []
    for sol in solutii:
        c = deepcopy(g)
        propunere.aplica(c, sol)
        candidati.append(c)
    calculeaza_grinzi(proiect, candidati)
    variante = [_varianta(k, g, c, p, sol, reguli) for k, (sol, c) in enumerate(zip(solutii, candidati))]
    lucrare.progres(2, 2)
    with s.lacat:
        _memorie(s).grinda = _PeGrinda(g, reguli, solutii, candidati, [v["ok"] for v in variante])
    return RezultatPropunere(id=id, stare=p.status, variante=variante, mesaje=list(p.mesaje),
                             diagnostic=list(p.diagnostic), timp=round(p.timp, 3))


def _varianta_curenta(s: Sesiune, id_: str, k: int) -> tuple[GrindaProiect, _PeGrinda]:
    """Grinda și propunerea ținută minte, dacă încă se potrivesc."""
    g, m = s.grinda(id_), _memorie(s).grinda
    if m is None or m.sursa.id != id_ or not 0 <= k < len(m.solutii):
        raise EroareAplicatie("Propunerea nu mai este disponibilă. Caut-o din nou.", "propunere_lipsa")
    if _date_de_calcul(g) != _date_de_calcul(m.sursa):
        raise EroareAplicatie("Grinda s-a schimbat după propunere. Caută din nou armătura.", "proiect_schimbat")
    return g, m


@operatie("propunere.desen", modul="propunere")
def desen(s: Sesiune, id: str, varianta: int, vedere: VedereGrinda, deschidere: int | None = None,  # noqa: A002
          cu_sectiuni: bool = True, loc: LocEcran | None = None) -> Desen:
    """Desenul grinzii (sau eforturile ei) cu o variantă propusă, înainte de aplicare."""
    cere_diagramele(s, vedere)
    with s.lacat:
        _, m = _varianta_curenta(s, id, varianta)
        return deseneaza(s.proiect, m.candidati[varianta], vedere, deschidere, cu_sectiuni, loc)


@operatie("propunere.aplica", modul="propunere")
def aplica(s: Sesiune, id: str, varianta: int = 0) -> RezumatGrinda:  # noqa: A002
    """Scrie în proiect varianta aleasă și calculează grinda."""
    with s.lacat:
        g, m = _varianta_curenta(s, id, varianta)
        if not m.aplicabile[varianta]:
            raise EroareAplicatie("Varianta nu trece toate verificările, deci nu se aplică.", "propunere_neverificata")
        with s.modifica(f"Propunerea de armare, {nume(g)}", [id]) as p:
            propunere.aplica(g, m.solutii[varianta])
            calculeaza_grinzi(p, [g])
        _memorie(s).grinda = None
        return rezumat_grinda(g)


# ---------------------------------------------------------------- mai multe grinzi


@operatie("propunere.tot", modul="propunere_tot", lucrare=True)
def tot(s: Sesiune, lucrare: Lucrare, ids: list[str] | None = None) -> RezultatPropunereTot:
    """Armează grinzile alese (fără listă: toate) pe o copie și arată ce s-ar schimba; proiectul rămâne neatins.

    Ca „Propune și calculează tot” din interfața veche: numai propunerea, cu redistribuirile salvate eliminate."""
    with s.lacat:
        revizie = s.revizie
        vechi, candidat = deepcopy(s.proiect), deepcopy(s.proiect)
        alese = list(dict.fromkeys(ids)) if ids is not None else [g.id for g in vechi.grinzi]
        for i in alese:
            s.grinda(i)
    if not alese:
        raise EroareAplicatie("Nu există grinzi de armat. Adaugă sau importă întâi o grindă.", "fara_grinzi")
    grinzi = [candidat.grinda(i) for i in alese]
    eliminate = bool(ra.anuleaza_pentru(candidat, grinzi))
    reguli = replace(avertizari.reguli_din(candidat.reguli_armare), redistribuire_reazem_comun=False,
                     permite_redistribuire=False, redistribuire_camp=False)
    stari = ra.armeaza_tot(candidat, grinzi, reguli, pasi=(), progres=lucrare.progres, fara_reazem_comun=set(alese),
                            procese=int(s.setari["calcul.procese"]))
    texte = {st.grinda.id: st.text() for st in stari}
    out, schimbate = [], set()
    for a in vechi.grinzi:
        b = candidat.grinda(a.id)
        schimbari = diferente.diferente_grinda(a, b)
        if schimbari:
            schimbate.add(a.id)
        if schimbari or a.id in texte:
            dupa = rezumat_grinda(b)
            out.append(GrindaPropunereTot(
                id=a.id, titlu=a.titlu, etaj=a.etaj, ok=dupa["stare"] in ("ok", "atentie"),
                text=texte.get(a.id, "redistribuirea comună eliminată"), inainte=rezumat_grinda(a), dupa=dupa,
                schimbari=schimbari))
    with s.lacat:
        _memorie(s).tot = (revizie, candidat, schimbate | set(alese))
    return RezultatPropunereTot(revizie=revizie, total=len(alese), schimbate=len(schimbate),
                                verificate=sum(x["ok"] for x in out if x["id"] in texte),
                                redistribuiri_eliminate=eliminate, grinzi=out)


@operatie("propunere.aplica_tot", modul="propunere_tot")
def aplica_tot(s: Sesiune) -> list[RezumatGrinda]:
    """Scrie în proiect ultimul rezultat „pe tot”, dacă proiectul nu s-a schimbat între timp."""
    with s.lacat:
        ultim = _memorie(s).tot
        if ultim is None:
            raise EroareAplicatie("Nu există o propunere de aplicat. Rulează întâi propunerea.", "propunere_lipsa")
        revizie, candidat, ids = ultim
        if revizie != s.revizie:
            raise EroareAplicatie("Proiectul s-a schimbat după propunere. Rulează din nou propunerea.",
                                  "proiect_schimbat")
        atinse = [g.id for g in s.proiect.grinzi if g.id in ids]
        with s.modifica(f"Propunerea de armare, {len(atinse)} grinzi", atinse) as p:
            for i in atinse:
                g, nou = p.grinda(i), candidat.grinda(i)
                for f in fields(g):
                    setattr(g, f.name, deepcopy(getattr(nou, f.name)))
        _memorie(s).tot = None
        return [rezumat_grinda(p.grinda(i)) for i in atinse]
