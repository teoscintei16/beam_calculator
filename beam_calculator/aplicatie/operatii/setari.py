"""Operațiile de setări: schema și valorile, modulele și profilurile, exportul și importul."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, TypedDict

from ...eforturi_reazem import ALEGERI, schimba, text_schimbare
from ...propunere.reguli import Reguli
from ...redistribuire_automata import anuleaza_pentru
from .. import module as catalog
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune
from ..setari import DUPA_CHEIE, FORMAT, SCHEMA, VERSIUNE
from .grinda import dupa_modificare

# valorile implicite ale utilizatorului păstrate de `Setari`, care intră în export
FILTRU = "Setări (*.json)"
FORMAT_VECHI = "beam_calculator.setari"  # exportul interfeței PySide6 (gui/setari_program.py)
VERSIUNE_VECHE = 1
_TEME_VECHI = {"auto": "sistem", "deschisa": "deschisa", "inchisa": "inchisa"}
_VECHI_VALORI = {"interfata/tema": "aspect.tema", "lant/perete_max": "etabs.perete_max",
                 "lant/ignorate": "etabs.ignorate"}
_VECHI_IMPLICITE = {"materiale/implicite": "materiale", "propunere/reguli": "reguli", "raport/antet": "antet"}
_VECHI_COMBINATII = {"etabs/seism": "seismica", "etabs/grav": "gravitationala"}
IMPLICITE = ("materiale", "reguli", "antet", "combinatii", "reguli_lant")


class VariantaSetare(TypedDict):
    valoare: str
    eticheta: str


class CampSetare(TypedDict):
    """O setare din schemă; ecranul își construiește câmpul din ea."""

    cheie: str
    tip: str
    implicit: object
    eticheta: str
    sectiune: str
    ajutor: str
    variante: list[VariantaSetare]
    minim: float | None
    maxim: float | None
    pas: float | None
    modul: str | None


class StareModul(TypedDict):
    cheie: str
    nume: str
    descriere: str
    grup: str
    activ: bool
    in_simplu: bool
    depinde: list[str]
    date_in_proiect: bool


class ToateSetarile(TypedDict):
    schema: list[CampSetare]
    valori: dict[str, object]
    module: list[StareModul]
    profil: Literal["simplu", "complet", "personalizat"]
    mesaj: str | None  # ce s-a schimbat în proiectul deschis


def _camp(x) -> CampSetare:
    return CampSetare(
        cheie=x.cheie, tip=x.tip, implicit=x.implicit, eticheta=x.eticheta, sectiune=x.sectiune, ajutor=x.ajutor,
        variante=[VariantaSetare(valoare=v, eticheta=e) for v, e in x.variante], minim=x.minim, maxim=x.maxim,
        pas=x.pas, modul=x.modul)


def _modul(s: Sesiune, m: catalog.Modul) -> StareModul:
    activ = s.setari.modul_activ(m.cheie)
    # datele se caută numai la modulele oprite: acolo ar rămâne ascunse
    are = not activ and m.date_in_proiect is not None and bool(m.date_in_proiect(s.proiect))
    return StareModul(cheie=m.cheie, nume=m.nume, descriere=m.descriere, grup=m.grup, activ=activ,
                      in_simplu=m.in_simplu, depinde=list(m.depinde), date_in_proiect=are)


@operatie("setari.toate")
def toate(s: Sesiune) -> ToateSetarile:
    """Schema setărilor, valorile, modulele și profilul curent."""
    with s.lacat:
        valori = s.setari.valori()
        if any(g.sursa == "etabs" for g in s.proiect.grinzi):  # se arată ce folosește proiectul deschis
            valori |= {x.cheie: getattr(s.proiect, x.proiect) for x in SCHEMA if x.proiect}
        return ToateSetarile(schema=[_camp(x) for x in SCHEMA], valori=valori, mesaj=None,
                             module=[_modul(s, m) for m in catalog.CATALOG],
                             profil=catalog.nume_profil(s.setari.module()))




@operatie("setari.seteaza")
def seteaza(s: Sesiune, cheie: str, valoare: object) -> ToateSetarile:
    """Schimbă o setare."""
    s.setari.seteaza(cheie, valoare)
    mesaj = _in_proiect(s, valoare) if cheie == "etabs.moment_reazem" else None
    return {**toate(s), "mesaj": mesaj}


def _in_proiect(s: Sesiune, alegere: str) -> str | None:
    """Trece proiectul deschis pe altă secțiune pentru eforturile de pe reazem și recalculează ce s-a schimbat."""
    with s.lacat:
        if s.proiect.eforturi_reazem == alegere:
            return None
        if not any(g.sursa == "etabs" for g in s.proiect.grinzi):
            s.proiect.eforturi_reazem = alegere  # nimic de recalculat: nu e o modificare de anulat
            return None
        with s.modifica(f"Momentul pe reazem: {ALEGERI[alegere]}") as p:
            schimbate, de_recitit = schimba(p, alegere)
            dupa_modificare(s, p, {g.id: g for g in [*schimbate, *anuleaza_pentru(p, schimbate)]}.values())
    return text_schimbare(schimbate, de_recitit)


@operatie("setari.modul")
def modul(s: Sesiune, cheie: str, activ: bool) -> ToateSetarile:
    """Pornește sau oprește un modul, cu dependențele lui."""
    s.setari.seteaza_modul(cheie, activ)
    return toate(s)


@operatie("setari.profil")
def profil(s: Sesiune, nume: str) -> ToateSetarile:
    """Aplică profilul „simplu” sau „complet”."""
    s.setari.aplica_profil(nume)
    return toate(s)


@operatie("setari.reseteaza")
def reseteaza(s: Sesiune) -> ToateSetarile:
    """Setările și modulele revin la valorile implicite."""
    s.setari.reseteaza()
    return toate(s)


@operatie("setari.materiale_implicite")
def materiale_implicite(s: Sesiune, id: str) -> str:  # noqa: A002
    """Materialele grinzii devin implicite pentru grinzile noi; întoarce un rezumat al lor."""
    with s.lacat:
        m = dict(s.grinda(id).materiale)
    s.setari.seteaza_implicit("materiale", m)
    return f"{m['beton']}, fyk = {m['fyk']:g}"


@operatie("setari.exporta")
def exporta(s: Sesiune, cale: str | None = None) -> str | None:
    """Salvează setările într-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare."""
    cale = cale or s.dialoguri.salveaza(FILTRU, "setari_grinzi.json")
    if not cale:
        return None
    implicite = {k: v for k in IMPLICITE if (v := s.setari.implicit(k)) is not None}
    date = {"format": FORMAT, "versiune": VERSIUNE, "valori": s.setari.valori(), "module": s.setari.module(),
            "implicite": implicite}
    try:
        Path(cale).write_text(json.dumps(date, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        raise EroareAplicatie(f"Setările nu au putut fi salvate în „{cale}”: {e.strerror or e}. "
                              "Alege alt folder.", "fisier") from e
    return str(cale)


@operatie("setari.importa")
def importa(s: Sesiune, cale: str | None = None) -> list[str] | None:
    """Aplică setările dintr-un fișier; întoarce problemele (ce s-a sărit), `null` = renunțare."""
    cale = cale or s.dialoguri.deschide(FILTRU)
    if not cale:
        return None
    d = _citeste(cale)
    probleme: list[str] = []
    if d["format"] == FORMAT_VECHI:
        d = _din_vechi(s, d, probleme)
    for cheie, v in _sectiune(d, "valori", probleme).items():
        if cheie not in DUPA_CHEIE:
            probleme.append(f"{cheie}: setare necunoscută.")
            continue
        try:
            s.setari.seteaza(cheie, v)
        except EroareAplicatie as e:
            probleme.append(e.mesaj)
    _importa_module(s, _sectiune(d, "module", probleme), probleme)
    for cheie, v in _sectiune(d, "implicite", probleme).items():
        problema = _verifica_implicit(cheie, v)
        if problema:
            probleme.append(problema)
        else:
            s.setari.seteaza_implicit(cheie, v)
    return probleme


def _citeste(cale: str) -> dict:
    try:
        d = json.loads(Path(cale).read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise EroareAplicatie(f"Fișierul „{cale}” nu poate fi deschis: {e.strerror or e}.", "fisier") from e
    except ValueError as e:
        raise EroareAplicatie("Fișierul nu conține JSON valid. Alege un fișier exportat din Setări.",
                              "fisier") from e
    if not isinstance(d, dict) or d.get("format") not in (FORMAT, FORMAT_VECHI):
        raise EroareAplicatie("Fișierul nu conține setări ale programului. Alege un fișier exportat din Setări.",
                              "format")
    versiune = d.get("versiune")
    maxima = VERSIUNE if d["format"] == FORMAT else VERSIUNE_VECHE
    if not isinstance(versiune, int) or versiune > maxima:
        raise EroareAplicatie(f"Setările au versiunea {versiune}; programul citește până la {maxima}.", "versiune")
    return d


def _din_vechi(s: Sesiune, d: dict, probleme: list[str]) -> dict:
    """Exportul vechi adus la forma celui nou; ce nu are corespondent se adaugă la probleme."""
    valori, implicite, combinatii = {}, {}, {}
    for cheie, v in _sectiune(d, "setari", probleme).items():
        if cheie in _VECHI_VALORI:
            if cheie == "interfata/tema":
                v = _TEME_VECHI.get(v, v) if isinstance(v, str) else v
            valori[_VECHI_VALORI[cheie]] = v
        elif cheie in _VECHI_IMPLICITE:
            implicite[_VECHI_IMPLICITE[cheie]] = v
        elif cheie in _VECHI_COMBINATII:
            if isinstance(v, str):
                combinatii[_VECHI_COMBINATII[cheie]] = v
            else:
                probleme.append(f"{cheie}: aștept numele combinației.")
        elif cheie.startswith("reguli_lanturi/"):
            probleme.append(f"{cheie}: regulile de lanț ale unui model nu au corespondent în interfața nouă.")
        else:
            probleme.append(f"{cheie}: nu are corespondent în interfața nouă.")
    if combinatii:
        implicite["combinatii"] = {**(s.setari.implicit("combinatii") or {}), **combinatii}
    return {"valori": valori, "implicite": implicite}


def _sectiune(d: dict, nume: str, probleme: list[str]) -> dict:
    v = d.get(nume) or {}
    if isinstance(v, dict):
        return v
    probleme.append(f"Secțiunea „{nume}” din fișier nu are forma așteptată.")
    return {}


def _importa_module(s: Sesiune, stare: dict, probleme: list[str]) -> None:
    for cheie, v in list(stare.items()):
        if cheie not in catalog.DUPA_CHEIE:
            probleme.append(f"Modulul „{cheie}” nu există.")
        elif not isinstance(v, bool):
            probleme.append(f"Modulul „{cheie}”: aștept pornit sau oprit.")
    bune = {k: v for k, v in stare.items() if k in catalog.DUPA_CHEIE and isinstance(v, bool)}
    # întâi opririle, apoi pornirile: o stare coerentă din fișier se regăsește exact
    for activ in (False, True):
        for cheie, v in bune.items():
            if v is activ:
                s.setari.seteaza_modul(cheie, activ)
    for cheie, v in bune.items():
        if s.setari.modul_activ(cheie) != v:
            probleme.append(f"Modulul „{catalog.DUPA_CHEIE[cheie].nume}” a rămas "
                            f"{'pornit' if not v else 'oprit'} din cauza dependențelor.")


def _verifica_implicit(cheie: str, v) -> str | None:
    if cheie not in IMPLICITE:
        return f"{cheie}: valoare implicită necunoscută."
    if cheie == "reguli":
        try:
            if not isinstance(v, dict):
                raise ValueError("aștept un obiect")
            Reguli.din_dict(v)
        except (TypeError, ValueError, KeyError) as e:
            return f"Regulile de armare implicite nu sunt valide: {e}."
    elif cheie in ("materiale", "antet") and not isinstance(v, dict):
        return f"{cheie}: aștept un obiect."
    elif not isinstance(v, (dict, list)):
        return f"{cheie}: valoarea nu are forma așteptată."
    return None
