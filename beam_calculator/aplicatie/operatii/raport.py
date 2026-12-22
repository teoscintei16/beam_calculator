"""Raportul de calcul: previzualizarea HTML, datele lucrării și exportul.

HTML-ul vine din `beam_calculator.raport`; PDF-ul îl tipărește fereastra din același HTML.
Schițele armării intră printr-un furnizor (`seteaza_furnizor_schite`), ca stratul de desen să se poată schimba
fără să atingă operațiile; implicit vin din `desen/`, ca SVG în tema de tipar. Fără furnizor, raportul iese fără
schițe și o spune (`cu_schite`).
"""

from __future__ import annotations

import traceback
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Literal, TypedDict
from uuid import uuid4

from ...proiect import CAMPURI_ANTET, GrindaProiect, Proiect
from ...raport import raport_proiect
from ..erori import EroareAplicatie
from ..lucrari import Lucrare
from ..registru import operatie
from ..sesiune import Sesiune

# (proiect, grinzi, deschideri alese pe grindă) → {(id grindă, indicele deschiderii): SVG}
FurnizorSchite = Callable[[Proiect, list[GrindaProiect], dict[str, set[int]] | None], dict[tuple[str, int], str]]


def schite_din_desen(proiect: Proiect, grinzi: list[GrindaProiect], alese: dict[str, set[int]] | None) \
        -> dict[tuple[str, int], str]:
    """Schița fiecărei deschideri din raport; una care nu se poate desena nu oprește raportul."""
    from ...desen import TEMA_TIPAR, ca_svg, deschidere
    out = {}
    for g in grinzi:
        for i in range(len(g.deschideri)):
            if alese and g.id in alese and i not in alese[g.id]:
                continue
            try:
                out[(g.id, i)] = ca_svg(deschidere(g, i), TEMA_TIPAR, latime=1600)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
    return out


_furnizor: FurnizorSchite | None = schite_din_desen


def seteaza_furnizor_schite(f: FurnizorSchite | None) -> None:
    global _furnizor
    _furnizor = f

FILTRE = {"pdf": "Raport PDF (*.pdf)", "html": "Raport HTML (*.html)"}


class RaportHtml(TypedDict):
    html: str
    titlu: str
    cu_schite: bool


class CampAntet(TypedDict):
    cheie: str
    eticheta: str
    valoare: str
    implicit: str


class RaportExportat(TypedDict):
    cale: str
    grinzi: int


def _copie(s: Sesiune, ids: list[str] | None) -> tuple[Proiect, list[GrindaProiect]]:
    """O copie a proiectului și grinzile cerute din ea, ca raportul să nu țină sesiunea blocată."""
    with s.lacat:
        if ids is not None:
            for i in ids:
                s.grinda(i)
        proiect = deepcopy(s.proiect)
    grinzi = proiect.grinzi if ids is None else [proiect.grinda(i) for i in dict.fromkeys(ids)]
    if not grinzi:
        raise EroareAplicatie("Nu există grinzi pentru raport. Adaugă sau importă întâi o grindă.", "raport_gol")
    return proiect, grinzi


class _Urmarite(list):
    """Grinzile raportului, care anunță fiecare grindă când îi vine rândul.

    Progresul (și oprirea) pe grindă fără să împărțim `raport_proiect`, deci HTML-ul rămâne același."""

    def __init__(self, grinzi: list[GrindaProiect], anunta: Callable[[int, GrindaProiect], object]):
        super().__init__(grinzi)
        self._anunta = anunta

    def __iter__(self):
        for k, g in enumerate(super().__iter__()):
            self._anunta(k, g)
            yield g


def _compune(proiect: Proiect, grinzi: list[GrindaProiect], deschideri: dict[str, set[int]] | None,
             progres: Callable[[int, int, str], object] | None = None) -> tuple[str, bool]:
    """HTML-ul și dacă are schițe. `progres(k, n, text)`: n = schițele, apoi raportul fiecărei grinzi, plus salvarea."""
    def urmarite(baza: int, ce: str) -> list[GrindaProiect]:
        if progres is None:
            return grinzi
        n = len(grinzi)
        return _Urmarite(grinzi, lambda k, g: progres(baza + k, 2 * n + 1, f"{ce} {g.titlu}…"))

    schite = _furnizor(proiect, urmarite(0, "Schițele grinzii"), deschideri) if _furnizor else None
    # MathML: fereastra e WebView2; SVG-ul (matplotlib) ar dura secunde și ar da megaocteți
    text = raport_proiect(proiect, urmarite(len(grinzi), "Raportul grinzii"), schite, deschideri=deschideri,
                          formule="mathml")
    return text, bool(schite)


def _alese(grinzi: list[GrindaProiect] | None, deschideri: list[int] | None) -> dict[str, set[int]] | None:
    """Deschiderile cerute din singura grindă a raportului; `None` = toate."""
    if deschideri is None:
        return None
    if not grinzi or len(grinzi) != 1:
        raise EroareAplicatie("Alege întâi grinda, apoi deschiderile.", "parametri")
    g = grinzi[0]
    n = len(g.deschideri)
    if not deschideri or any(not 0 <= i < n for i in deschideri):
        raise EroareAplicatie(f"Grinda {g.titlu} are {n} deschideri. Alege dintre ele.", "deschidere")
    return {g.id: set(deschideri)}


@operatie("raport.html", modul="raport")
def html(s: Sesiune, id: str | None = None, deschideri: list[int] | None = None) -> RaportHtml:  # noqa: A002
    """HTML-ul raportului: o grindă (opțional numai unele deschideri) sau tot proiectul."""
    proiect, grinzi = _copie(s, None if id is None else [id])
    alese = _alese(None if id is None else grinzi, deschideri)
    text, cu_schite = _compune(proiect, grinzi, alese)
    titlu = "Tot proiectul" if id is None else grinzi[0].titlu
    return RaportHtml(html=text, titlu=titlu, cu_schite=cu_schite)


@operatie("raport.antet", modul="raport")
def antet(s: Sesiune) -> list[CampAntet]:
    """Datele lucrării pentru antetul și cartușul raportului."""
    with s.lacat:
        valori, implicite = s.proiect.antet or {}, s.setari.implicit("antet") or {}
        return [CampAntet(cheie=k, eticheta=e, valoare=str(valori.get(k) or ""), implicit=str(implicite.get(k) or ""))
                for k, e in CAMPURI_ANTET]


@operatie("raport.seteaza_antet", modul="raport")
def seteaza_antet(s: Sesiune, valori: dict, ca_implicite: bool = False) -> list[CampAntet]:
    """Schimbă datele lucrării; câmpurile golite dispar din raport."""
    chei = [k for k, _ in CAMPURI_ANTET]
    straine = sorted(set(valori) - set(chei))
    if straine or any(not isinstance(v, str) for v in valori.values()):
        raise EroareAplicatie("Datele lucrării conțin câmpuri necunoscute sau care nu sunt text.", "antet_invalid")
    with s.lacat:
        unite = {**(s.proiect.antet or {}), **valori}
        noi = {k: str(unite[k]).strip() for k in chei if str(unite.get(k) or "").strip()}
        if noi != s.proiect.antet:
            with s.modifica("Datele lucrării") as p:
                p.antet = noi
        if ca_implicite:
            s.setari.seteaza_implicit("antet", noi)
    return antet(s)


@operatie("raport.exporta", modul="raport", lucrare=True)
def exporta(s: Sesiune, lucrare: Lucrare, cale: str | None = None, ids: list[str] | None = None,
            deschideri: list[int] | None = None, format: Literal["pdf", "html"] = "pdf"  # noqa: A002
            ) -> RaportExportat | None:
    """Scrie raportul în PDF sau HTML (fără `cale` arată dialogul); `ids` lipsă = tot proiectul."""
    proiect, grinzi = _copie(s, ids)
    alese = _alese(None if ids is None else grinzi, deschideri)
    cale = cale or s.dialoguri.salveaza(FILTRE[format], _nume_fisier(s, grinzi if ids else None, format))
    if not cale:
        return None
    destinatie = _cu_extensia(Path(cale), format)
    n = 2 * len(grinzi) + 1
    text, _ = _compune(proiect, grinzi, alese, lucrare.progres)
    lucrare.progres(n - 1, n, "Se scrie PDF-ul…" if format == "pdf" else "Se salvează fișierul…")
    _scrie(destinatie, (lambda t: s.tipar.pdf(text, str(t))) if format == "pdf"
           else (lambda t: t.write_text(text, encoding="utf-8")))
    lucrare.progres(n, n, "Raport salvat.")
    return RaportExportat(cale=str(destinatie), grinzi=len(grinzi))


def _cu_extensia(cale: Path, format: str) -> Path:  # noqa: A002
    """Extensia potrivită formatului; un alt „punct” din nume (ex. „raport v1.2”) rămâne."""
    if cale.suffix.lower() in ((".pdf",) if format == "pdf" else (".html", ".htm")):
        return cale
    alta = cale.suffix.lower() in (".pdf", ".html", ".htm")
    return cale.with_suffix(f".{format}") if alta else cale.with_name(f"{cale.name}.{format}")


def _nume_fisier(s: Sesiune, grinzi: list[GrindaProiect] | None, format: str) -> str:  # noqa: A002
    baza = grinzi[0].titlu if grinzi and len(grinzi) == 1 else s.cale.stem if s.cale else "proiect"
    return "raport_" + "".join(c if c.isalnum() or c in "-+_" else "_" for c in baza) + f".{format}"


def _scrie(destinatie: Path, scriitor: Callable[[Path], object]) -> None:
    """Fișier întreg sau deloc: `scriitor` scrie alături, apoi fișierul se redenumește."""
    temporar = destinatie.with_name(f"~{uuid4().hex[:12]}{destinatie.suffix}")  # încă nu există
    try:
        scriitor(temporar)
        temporar.replace(destinatie)
    except OSError as e:
        raise EroareAplicatie(f"Raportul nu a putut fi salvat în „{destinatie}”: {e.strerror or e}. "
                              "Închide fișierul dacă e deschis sau alege alt folder.", "fisier") from e
    finally:
        temporar.unlink(missing_ok=True)
