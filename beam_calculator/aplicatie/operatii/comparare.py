"""Grinzi între proiecte: compararea cu alt fișier, importul din el și exportul într-un proiect nou.

Un fișier ales se citește de fiecare dată de pe disc; grinzile lui se numesc prin poziția din fișier (fișierele
vechi nu au id-uri stabile), iar `amprenta` oprește importul dacă fișierul s-a schimbat între timp. Proiectul
deschis se modifică numai în `comparare.importa`.
"""

from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path
from typing import Literal, TypedDict

from ...diferente import diferente_grinda, nume_grinda
from ...proiect import EXTENSIE, GrindaProiect, Proiect, cheie_grinda, importa_grinzi, proiect_cu_grinzi
from ..dialoguri import PROIECT
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune
from .grinda import dupa_modificare

Dubluri = Literal["redenumeste", "sari", "inlocuieste"]


class GrindaDinFisier(TypedDict):
    indice: int
    titlu: str
    etaj: str
    deschideri: int
    sectiune: str
    existenta: str | None
    diferente: list[str]


class FisierComparat(TypedDict):
    """Grinzile unui alt proiect, lângă cele din proiectul deschis."""

    cale: str
    nume: str
    amprenta: str
    grinzi: list[GrindaDinFisier]


class PrevizualizareImport(TypedDict):
    adaugate: list[str]
    inlocuite: list[str]
    sarite: list[str]
    avertizari: list[str]
    confirmare: bool


class ImportGrinzi(TypedDict):
    adaugate: list[str]
    sarite: list[str]
    avertizari: list[str]


class ExportGrinzi(TypedDict):
    cale: str
    grinzi: int


def _director(s: Sesiune) -> str:
    return str(s.cale.parent) if s.cale else ""


def _acelasi(s: Sesiune, cale: str | Path) -> bool:
    return s.cale is not None and Path(cale).resolve() == s.cale.resolve()


def _citeste(s: Sesiune, cale: str) -> tuple[Proiect, str]:
    if _acelasi(s, cale):
        raise EroareAplicatie("Ăsta e proiectul deschis. Alege alt fișier.", "acelasi_proiect")
    try:
        amprenta = hashlib.sha256(Path(cale).read_bytes()).hexdigest()
        sursa = Proiect.incarca(cale)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise EroareAplicatie(f"Proiectul nu a putut fi citit: {e}", "proiect_necitit", cale=str(cale)) from e
    if not sursa.grinzi:
        raise EroareAplicatie("Proiectul ales nu are grinzi.", "fara_grinzi")
    return sursa, amprenta


def _randul(i: int, g: GrindaProiect, existente: dict[tuple, GrindaProiect]) -> GrindaDinFisier:
    veche = existente.get(cheie_grinda(g))
    sectiuni = dict.fromkeys(f"{d.intrari.get('b', 0):g} × {d.intrari.get('h', 0):g}" for d in g.deschideri)
    return GrindaDinFisier(indice=i, titlu=g.titlu, etaj=g.etaj, deschideri=len(g.deschideri),
                           sectiune=" / ".join(sectiuni), existenta=nume_grinda(veche) if veche else None,
                           diferente=diferente_grinda(veche, g) if veche else [])


@operatie("comparare.deschide", modul="comparare")
def deschide(s: Sesiune, cale: str | None = None) -> FisierComparat | None:
    """Grinzile din alt proiect, cu diferențele față de cele existente; fără `cale` arată dialogul."""
    cale = cale or s.dialoguri.deschide(PROIECT, _director(s))
    if not cale:
        return None
    sursa, amprenta = _citeste(s, cale)
    with s.lacat:
        existente = {cheie_grinda(g): g for g in s.proiect.grinzi}
        grinzi = [_randul(i, g, existente) for i, g in enumerate(sursa.grinzi)]
    return FisierComparat(cale=str(cale), nume=Path(cale).name, amprenta=amprenta, grinzi=grinzi)


def _alese(s: Sesiune, cale: str, amprenta: str, alese: list[int]) -> tuple[Proiect, list[str]]:
    sursa, acum = _citeste(s, cale)
    if acum != amprenta:
        raise EroareAplicatie("Fișierul s-a schimbat de când l-ai ales. Alege-l din nou.", "fisier_schimbat")
    if not alese or any(not 0 <= i < len(sursa.grinzi) for i in alese):
        raise EroareAplicatie("Alege cel puțin o grindă din listă.", "parametri")
    return sursa, [sursa.grinzi[i].id for i in dict.fromkeys(alese)]


def _importa(destinatie: Proiect, sursa: Proiect, ids: list[str], dubluri: str):
    try:
        return importa_grinzi(destinatie, deepcopy(sursa), ids, dubluri)
    except ValueError as e:
        raise EroareAplicatie(str(e), "import") from e


def _simulare(s: Sesiune, sursa: Proiect, ids: list[str], dubluri: str) -> PrevizualizareImport:
    """Ce ar face importul, pe o copie a proiectului."""
    with s.lacat:
        inainte = {g.id for g in s.proiect.grinzi}
        adaugate, sarite, avert = _importa(deepcopy(s.proiect), sursa, ids, dubluri)
    inlocuite = [nume_grinda(g) for g in adaugate if g.id in inainte]
    return PrevizualizareImport(
        adaugate=[nume_grinda(g) for g in adaugate if g.id not in inainte], inlocuite=inlocuite, sarite=sarite,
        avertizari=avert, confirmare=bool(inlocuite) and s.setari.modul_activ("previzualizare"))


@operatie("comparare.previzualizeaza", modul="comparare")
def previzualizeaza(s: Sesiune, cale: str, amprenta: str, alese: list[int], dubluri: Dubluri) -> PrevizualizareImport:
    """Ce s-ar adăuga, înlocui sau sări la import; nu schimbă nimic."""
    sursa, ids = _alese(s, cale, amprenta, alese)
    return _simulare(s, sursa, ids, dubluri)


@operatie("comparare.importa", modul="comparare")
def importa(s: Sesiune, cale: str, amprenta: str, alese: list[int], dubluri: Dubluri) -> ImportGrinzi:
    """Copiază grinzile alese în proiect (se poate anula)."""
    sursa, ids = _alese(s, cale, amprenta, alese)
    with s.lacat:
        plan = _simulare(s, sursa, ids, dubluri)
        if not plan["adaugate"] and not plan["inlocuite"]:  # totul sărit: fără pas de anulare gol
            return ImportGrinzi(adaugate=[], sarite=plan["sarite"], avertizari=plan["avertizari"])
        with s.modifica(f"Import din {Path(cale).name}") as p:
            adaugate, sarite, avert = _importa(p, sursa, ids, dubluri)
            dupa_modificare(s, p, adaugate)
    return ImportGrinzi(adaugate=[nume_grinda(g) for g in adaugate], sarite=sarite, avertizari=avert)


@operatie("comparare.exporta", modul="comparare")
def exporta(s: Sesiune, ids: list[str], cale: str | None = None) -> ExportGrinzi | None:
    """Salvează grinzile alese (și cele legate prin transferuri) într-un proiect nou; `null` = renunțare."""
    if not ids:
        raise EroareAplicatie("Alege cel puțin o grindă.", "parametri")
    with s.lacat:
        for i in ids:
            s.grinda(i)
        try:
            nou = proiect_cu_grinzi(s.proiect, ids)
        except ValueError as e:
            raise EroareAplicatie(str(e), "export") from e
    cale = cale or s.dialoguri.salveaza(PROIECT, f"grinzi_export{EXTENSIE}", _director(s))
    if not cale:
        return None
    if not Path(cale).suffix:
        cale += EXTENSIE
    if _acelasi(s, cale):
        raise EroareAplicatie("Alege alt fișier decât proiectul deschis.", "acelasi_proiect")
    try:
        scris = nou.salveaza(cale)
    except (OSError, ValueError) as e:
        raise EroareAplicatie(f"Proiectul nu a putut fi salvat: {e}", "salvare", cale=str(cale)) from e
    return ExportGrinzi(cale=str(scris), grinzi=len(nou.grinzi))
