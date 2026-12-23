"""Tipuri și transformări folosite de mai multe domenii: rezumatul unei grinzi, starea proiectului."""

from __future__ import annotations

from typing import Literal, TypedDict

from ... import avertizari
from ...proiect import DeschidereProiect, GrindaProiect
from ..registru import operatie
from ..sesiune import Sesiune

Stare = Literal["necalculata", "ok", "atentie", "nu"]
Verificare = Literal["moment", "taiere", "inclinate"]


class RezumatDeschidere(TypedDict):
    eticheta: str
    stare: Stare
    raport: float | None
    verificare: Verificare | None  # cea din care vine raportul


class RezumatGrinda(TypedDict):
    """O grindă în liste și pe planul etajului."""

    id: str
    titlu: str
    etichete: str  # din ETABS, când grinda are alt nume; altfel „”
    etaj: str
    sursa: str
    lant_id: str
    lungime: float
    sectiune: str
    stare: Stare
    raport: float | None
    verificare: Verificare | None
    pozitie: list[list[float]] | None
    deschideri: list[RezumatDeschidere]
    avertizari: int


class Istoric(TypedDict):
    anulare: str | None
    refacere: str | None


class StareProiect(TypedDict):
    nume: str
    cale: str | None
    modificat: bool
    revizie: int
    model_etabs: str
    combinatie_seismica: str
    combinatie_gravitationala: str
    etaje: list[str]
    grinzi: list[RezumatGrinda]
    schimbate: list[str]
    istoric: Istoric


def raport_critic(rezultat: dict | None) -> tuple[float | None, Verificare | None]:
    """Cel mai mic raport capacitate / efort al deschiderii și verificarea din care vine: MRd / MEd (după
    redistribuirea pe reazem, dacă trece), VRd,s / V la etrieri sau Asi / Asi,nec la barele înclinate. Fără efort,
    verificarea nu contează."""
    r = rezultat or {}
    valori: list[tuple[float, Verificare]] = []
    for x in (r.get("sectiuni") or {}).values():
        red = x.get("redistribuire") or {}
        v = red.get("raport_final") if red.get("ok") else x.get("raport")
        if isinstance(v, (int, float)) and v > 0:
            valori.append((float(v), "moment"))
    for z in (r.get("etrieri_zone") or {"": r}).values():
        if (z.get("V_etr") or 0) > 0 and z.get("V_Rd_s") is not None:
            valori.append((float(z["V_Rd_s"] / z["V_etr"]), "taiere"))
    if r.get("inclinate") and (r.get("Asi_nec") or 0) > 0:
        valori.append((float((r.get("Asi_eff") or 0) / r["Asi_nec"]), "inclinate"))
    return min(valori) if valori else (None, None)


def raport_minim(rezultat: dict | None) -> float | None:
    return raport_critic(rezultat)[0]


def _stare(cod: str | None) -> Stare:
    return cod if cod in ("ok", "atentie", "nu") else "necalculata"


def _rezumat_deschidere(d: DeschidereProiect) -> RezumatDeschidere:
    raport, verificare = raport_critic(d.rezultat)
    return RezumatDeschidere(eticheta=d.eticheta, stare=_stare(avertizari.stare(d.rezultat)), raport=raport,
                             verificare=verificare)


def rezumat_grinda(g: GrindaProiect) -> RezumatGrinda:
    deschideri = [_rezumat_deschidere(d) for d in g.deschideri]
    critica = min((d for d in deschideri if d["raport"] is not None), key=lambda d: d["raport"], default=None)
    sectiuni = dict.fromkeys(f"{d.intrari['b']:g} × {d.intrari['h']:g}" for d in g.deschideri)
    return RezumatGrinda(
        id=g.id, titlu=g.titlu, etichete=g.titlu_initial, etaj=g.etaj, sursa=g.sursa, lant_id=g.lant_id, lungime=round(g.lungime, 3),
        sectiune=" / ".join(sectiuni), stare=_stare(avertizari.stare_grinda(g)),
        raport=critica and critica["raport"], verificare=critica and critica["verificare"], pozitie=g.pozitie,
        deschideri=deschideri, avertizari=len(g.avertizari))


def stare_proiect(s: Sesiune) -> StareProiect:
    p = s.proiect
    return StareProiect(
        nume=s.cale.stem if s.cale else "Proiect nou", cale=str(s.cale) if s.cale else None, modificat=s.modificat,
        revizie=s.revizie, model_etabs=p.model_etabs, combinatie_seismica=p.combinatie_seismica,
        combinatie_gravitationala=p.combinatie_gravitationala, etaje=list(p.etaje),
        grinzi=[rezumat_grinda(g) for g in p.grinzi], schimbate=list(s.schimbate), istoric=s.istoric())


@operatie("proiect.stare")
def stare(s: Sesiune) -> StareProiect:
    """Proiectul deschis, cu rezumatul grinzilor."""
    with s.lacat:
        return stare_proiect(s)


@operatie("proiect.anuleaza")
def anuleaza(s: Sesiune) -> str | None:
    """Anulează ultima modificare; întoarce descrierea ei."""
    return s.anuleaza()


@operatie("proiect.refa")
def refa(s: Sesiune) -> str | None:
    """Reface modificarea anulată."""
    return s.refa()


@operatie("lucrari.opreste")
def opreste_lucrarea(s: Sesiune, id: str) -> bool:  # noqa: A002 – numele din contract
    """Cere oprirea unei lucrări."""
    return s.lucrari.opreste(id)
