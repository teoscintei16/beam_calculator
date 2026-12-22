"""Regulile de armare ale proiectului: schema din metadatele `Reguli`, valorile și salvarea lor.

Câmpurile nu sunt enumerate aici: un câmp nou în `propunere/reguli.py`, cu metadate, apare singur în ecran.
Profilele de relaxare și ordinea criteriilor sunt liste de obiecte și se editează separat.
"""

from __future__ import annotations

from dataclasses import fields
from typing import Literal, TypedDict

from ...propunere.criterii import CRITERII
from ...propunere.reguli import Profil, Reguli, campuri_editabile
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune

FILTRU = "Reguli (*.json)"


class CampRegula(TypedDict):
    """O regulă din metadatele lui `Reguli`."""

    cheie: str
    eticheta: str
    ajutor: str
    tip: Literal["comutator", "numar", "intreg", "text", "alegere", "lista_numere", "tabel_latime"]
    minim: float | None
    maxim: float | None
    pas: float | None
    variante: list[str]
    implicit: object


class GrupReguli(TypedDict):
    nume: str
    campuri: list[CampRegula]


class CriteriuDisponibil(TypedDict):
    cheie: str
    eticheta: str
    ajutor: str


class SchemaReguli(TypedDict):
    grupuri: list[GrupReguli]
    criterii: list[CriteriuDisponibil]


class ValoriReguli(TypedDict):
    """Regulile în vigoare, cele „implicite” (ale utilizatorului sau din documente) și de unde vin."""

    valori: dict[str, object]
    implicite: dict[str, object]
    sursa: Literal["proiect", "implicite", "documente"]


def _tip(f, implicit) -> str:
    m = f.metadata
    if m.get("tip") in ("lista_numere", "tabel_latime"):
        return m["tip"]
    if "variante" in m:
        return "alegere"
    if isinstance(implicit, bool):
        return "comutator"
    if isinstance(implicit, int):
        return "intreg"
    if isinstance(implicit, float):
        return "numar"
    return "text"


@operatie("reguli.schema")
def schema(s: Sesiune) -> SchemaReguli:
    """Grupurile și câmpurile regulilor de armare."""
    documente, grupuri = Reguli(), {}
    for f in campuri_editabile():
        m, implicit = f.metadata, getattr(documente, f.name)
        grupuri.setdefault(m["grup"], []).append(CampRegula(
            cheie=f.name, eticheta=m["eticheta"], ajutor=m.get("ajutor", ""), tip=_tip(f, implicit),
            minim=m.get("min"), maxim=m.get("max"), pas=m.get("pas"), variante=list(m.get("variante") or []),
            implicit=implicit))
    return SchemaReguli(
        grupuri=[GrupReguli(nume=n, campuri=c) for n, c in grupuri.items()],
        criterii=[CriteriuDisponibil(cheie=k, eticheta=e, ajutor=a) for k, (e, a) in CRITERII.items()])


def _implicite(s: Sesiune) -> tuple[Reguli, str]:
    """Regulile salvate ca implicite; dacă lipsesc sau sunt stricate, cele din documente."""
    salvate = s.setari.implicit("reguli")
    if salvate:
        try:
            return Reguli.din_dict(salvate), "implicite"
        except (TypeError, ValueError, KeyError):
            pass
    return Reguli(), "documente"


def reguli_in_vigoare(s: Sesiune) -> tuple[Reguli, str]:
    if s.proiect.reguli_armare:
        try:
            return Reguli.din_dict(s.proiect.reguli_armare), "proiect"
        except (TypeError, ValueError, KeyError):
            pass  # regulile stricate din proiect nu blochează editorul: se pot rescrie
    return _implicite(s)


@operatie("reguli.valori")
def valori(s: Sesiune) -> ValoriReguli:
    """Regulile proiectului sau, dacă proiectul nu are, cele implicite."""
    with s.lacat:
        r, sursa = reguli_in_vigoare(s)
        return ValoriReguli(valori=r.ca_dict(), implicite=_implicite(s)[0].ca_dict(), sursa=sursa)


@operatie("reguli.seteaza")
def seteaza(s: Sesiune, valori: dict, ca_implicite: bool = False) -> ValoriReguli:
    """Schimbă regulile de armare ale proiectului; `valori` poate conține numai câmpurile schimbate."""
    straine = sorted(set(valori) - {f.name for f in fields(Reguli)})
    if straine:
        raise EroareAplicatie(f"Reguli necunoscute: {', '.join(straine)}.", "regula_necunoscuta")
    with s.lacat:
        actuale = reguli_in_vigoare(s)[0].ca_dict()
        try:
            noi = _verifica(Reguli.din_dict({**actuale, **valori}))
        except (TypeError, ValueError, KeyError, AttributeError) as e:
            raise EroareAplicatie(_mesaj(e), "regula_invalida") from e
        return _aplica(s, noi if valori else None, ca_implicite)


def _aplica(s: Sesiune, noi: Reguli | None, ca_implicite: bool = False) -> ValoriReguli:
    """Scrie regulile în proiect (un pas de anulare); `None` = proiectul rămâne cum e.

    Ca în interfața veche, rezultatele salvate nu se recalculează aici."""
    dictionar = (noi or reguli_in_vigoare(s)[0]).ca_dict()
    if noi is not None and dictionar != s.proiect.reguli_armare:
        with s.modifica("Reguli de armare") as p:
            p.reguli_armare = dictionar
    if ca_implicite:
        s.setari.seteaza_implicit("reguli", dictionar)
    return ValoriReguli(valori=dictionar, implicite=_implicite(s)[0].ca_dict(), sursa=reguli_in_vigoare(s)[1])


@operatie("reguli.din_documente")
def din_documente(s: Sesiune) -> ValoriReguli:
    """Regulile proiectului revin la valorile din documentele de reguli."""
    with s.lacat:
        return _aplica(s, Reguli())


@operatie("reguli.incarca")
def incarca(s: Sesiune, cale: str | None = None) -> ValoriReguli | None:
    """Ia regulile dintr-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare."""
    cale = cale or s.dialoguri.deschide(FILTRU)
    if not cale:
        return None
    try:
        r = _verifica(Reguli.incarca(cale))
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as e:
        raise EroareAplicatie(f"Fișierul de reguli nu a putut fi citit: {e}.", "fisier") from e
    with s.lacat:
        return _aplica(s, r)


@operatie("reguli.salveaza")
def salveaza(s: Sesiune, cale: str | None = None) -> str | None:
    """Salvează regulile în vigoare într-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare."""
    cale = cale or s.dialoguri.salveaza(FILTRU, "reguli_armare.json")
    if not cale:
        return None
    with s.lacat:
        r = reguli_in_vigoare(s)[0]
    try:
        r.salveaza(cale)
    except OSError as e:
        raise EroareAplicatie(f"Regulile nu au putut fi salvate în „{cale}”: {e.strerror or e}. Alege alt folder.",
                              "fisier") from e
    return str(cale)


def _mesaj(e: Exception) -> str:
    """Mesajul validării, cu eticheta câmpului în loc de numele intern."""
    text = str(e) if isinstance(e, ValueError) else "o valoare are forma greșită"
    for f in campuri_editabile():
        if text.startswith((f"{f.name}:", f"{f.name} =")):
            text = f"„{f.metadata['eticheta']}”" + text[len(f.name):]
            break
    return f"Regulile nu au fost salvate: {text}."


def _verifica(r: Reguli) -> Reguli:
    """Ce nu verifică `Reguli.din_dict`: tabelul de lățimi, listele de diametre, profilele."""
    for f in campuri_editabile():
        if f.metadata.get("tip") == "lista_numere":
            setattr(r, f.name, sorted({float(x) for x in getattr(r, f.name)}))
    tabel = r.bare_rand1_dupa_latime
    if not tabel or any(not isinstance(x, (list, tuple)) or len(x) != 2 or not _pozitiv(x[0])
                        or not _pozitiv(x[1]) or x[1] != int(x[1]) for x in tabel):
        raise ValueError("Bare preferate în rândul 1: fiecare rând cere o lățime pozitivă și un număr întreg de bare")
    r.bare_rand1_dupa_latime = sorted([b, int(n)] for b, n in tabel)
    if not r.profile:
        raise ValueError("trebuie cel puțin un profil")
    for p in r.profile:
        _verifica_profil(p)
    return r


def _pozitiv(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x < float("inf")


def _verifica_profil(p: Profil) -> None:
    unde = f"Profilul „{p.nume}”"
    if p.max_randuri not in (1, 2, 3):
        raise ValueError(f"{unde}: rândurile pot fi 1, 2 sau 3")
    if not _pozitiv(p.max_diametru):
        raise ValueError(f"{unde}: diametrul maxim trebuie să fie pozitiv")
    text = str(p.max_bare_rand1).strip().lower()
    if text not in ("", "auto", "none", "-") and not text.isdigit():
        raise ValueError(f"{unde}: „bare rând 1” este auto, un număr sau gol")
    for n in (p.max_bare_rand2, p.max_bare_rand3):
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError(f"{unde}: numărul de bare din rândurile 2 și 3 este un întreg de la 0 în sus")
