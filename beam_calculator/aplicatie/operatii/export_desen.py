"""Exportul schițelor în SVG, PNG sau PDF: o grindă, sau mai multe deodată (etaj, proiect).

PNG-ul și PDF-ul le face fereastra (`s.tipar`) din același SVG în tema de tipar.
"""

from __future__ import annotations

import traceback
from copy import deepcopy
from pathlib import Path
from typing import Literal, TypedDict

from ... import desen
from ...desen.primitive import Desen
from ...proiect import GrindaProiect, Proiect
from ..dialoguri import Pagina
from ..erori import EroareAplicatie
from ..fisiere import EXTENSII, cu_extensia, nume_sigur, scrie_intreg
from ..lucrari import Lucrare
from ..registru import operatie
from ..sesiune import Sesiune
from .grinda import alege_deschiderea, cere_diagramele, nume, transferuri

Format = Literal["svg", "png", "pdf"]
FILTRE = {"svg": "Desen SVG (*.svg)", "png": "Imagine PNG (*.png)", "pdf": "Document PDF (*.pdf)"}
LATIME_PNG = 3200
MARGINE_MM = 10
FOI_MM = ((297, 210), (420, 297))  # A4, A3 (latura lungă, latura scurtă)
TEXT_MINIM_MM = 1.8  # sub atât, textul tipărit nu se mai citește


class DeseneExportate(TypedDict):
    cale: str
    grinzi: int
    nedesenate: list[str]


# ---------------------------------------------------------------- desenul și foaia


def _desen(p: Proiect, g: GrindaProiect, vedere: str, i: int | None = None) -> Desen:
    """Desenul pentru hârtie, cu titlu. `i`: deschiderea; la eforturi, `None` = toată grinda."""
    if vedere == "deschidere":
        i = i or 0
    if i is not None and vedere != "ansamblu":
        alege_deschiderea(g, i)
    try:
        if vedere == "eforturi":
            return desen.eforturi(g, i)
        t = transferuri(p, g)
        return desen.deschidere(g, i, t) if vedere == "deschidere" else desen.ansamblu(g, t)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        raise EroareAplicatie(f"Desenul grinzii {g.titlu} nu se poate face: {e}.", "desen") from e


def alege_foaia(desene: list[Desen]) -> Pagina:
    """A4 dacă textul tuturor desenelor se mai citește, altfel A3; portret numai dacă toate sunt înalte."""
    portret = all(d["limite"]["inaltime"] > d["limite"]["latime"] for d in desene)
    for lung, scurt in FOI_MM:
        lat, inalt = (scurt, lung) if portret else (lung, scurt)
        if all(_text_tiparit(d, lat - 2 * MARGINE_MM, inalt - 2 * MARGINE_MM) >= TEXT_MINIM_MM for d in desene):
            break
    return Pagina(lat, inalt, MARGINE_MM, MARGINE_MM)


def _text_tiparit(d: Desen, lat: float, inalt: float) -> float:
    """Înălțimea pe hârtie a celui mai mic text, când desenul umple o suprafață de `lat` × `inalt` mm."""
    limite = d["limite"]
    scara = min(lat / max(limite["latime"], 1e-9), inalt / max(limite["inaltime"], 1e-9))
    return min((e["marime"] for e in d["elemente"] if "marime" in e), default=float("inf")) * scara


def _pagini_html(desene: list[Desen], foaie: Pagina) -> str:
    """Câte un desen centrat pe pagină, cât suprafața dintre margini."""
    lat, inalt = foaie.latime - 2 * foaie.lateral, foaie.inaltime - 2 * foaie.sus - 1  # 1 mm: fără pagină goală
    stil = (f"html,body{{margin:0;padding:0;background:#fff}}div{{width:{lat}mm;height:{inalt}mm;break-after:page}}"
            "div:last-child{break-after:auto}svg{display:block;width:100%;height:100%}")
    corp = "".join(f"<div>{desen.ca_svg(d, latime=None)}</div>" for d in desene)
    return f'<!doctype html><html lang="ro"><meta charset="utf-8"><style>{stil}</style><body>{corp}</body></html>'


def _scrie_desene(s: Sesiune, desene: list[Desen], destinatie: Path, format: str) -> None:  # noqa: A002
    """Un fișier: un desen (SVG, PNG) sau câte unul pe pagină (PDF)."""
    if format == "pdf":
        foaie = alege_foaia(desene)
        scriitor = lambda t: s.tipar.pdf(_pagini_html(desene, foaie), str(t), foaie)  # noqa: E731
    elif format == "png":
        scriitor = lambda t: s.tipar.png(desen.ca_svg(desene[0], latime=LATIME_PNG), str(t), LATIME_PNG)  # noqa: E731
    else:
        scriitor = lambda t: t.write_text(desen.ca_svg(desene[0]), encoding="utf-8")  # noqa: E731
    scrie_intreg(destinatie, scriitor, "Desenul")


def _nume_fisier(g: GrindaProiect, vedere: str) -> str:
    return nume_sigur(nume(g), " -_+") + (" - eforturi" if vedere == "eforturi" else "")


def _nefolosit(cale: Path) -> Path:
    """Într-un folder ales de utilizator nu se suprascrie nimic: „nume (2)”, „nume (3)”…"""
    k, noua = 1, cale
    while noua.exists():
        k += 1
        noua = cale.with_name(f"{cale.stem} ({k}){cale.suffix}")
    return noua


# ---------------------------------------------------------------- operații


@operatie("grinda.exporta_desen")
def exporta_desen(s: Sesiune, id: str, vedere: Literal["ansamblu", "deschidere", "eforturi"],  # noqa: A002
                  deschidere: int | None = None, format: Format | None = None,  # noqa: A002
                  cale: str | None = None) -> str | None:
    """Scrie schița unei grinzi; fără `format`, îl dă extensia aleasă. Întoarce numele fișierului, sau `null` dacă
    utilizatorul a renunțat."""
    cere_diagramele(s, vedere)
    with s.lacat:
        g = s.grinda(id)
        d = _desen(s.proiect, g, vedere, deschidere)
        propus = _nume_fisier(g, vedere) + (f".{format}" if format else "")
        director = str(s.cale.parent) if s.cale else ""
    filtre = FILTRE[format] if format else list(FILTRE.values())
    cale = cale or s.dialoguri.salveaza(filtre, propus, director)
    if not cale:
        return None
    format = format or EXTENSII.get(Path(cale).suffix.lower())  # noqa: A001
    if format not in FILTRE:
        raise EroareAplicatie("Numele fișierului trebuie să se termine în .svg, .png sau .pdf.", "format")
    destinatie = cu_extensia(Path(cale), format)
    _scrie_desene(s, [d], destinatie, format)
    return destinatie.name


@operatie("grinda.exporta_desene", lucrare=True)
def exporta_desene(s: Sesiune, lucrare: Lucrare, format: Format = "pdf",  # noqa: A002
                   vedere: Literal["ansamblu", "eforturi"] = "ansamblu", etaj: str | None = None,
                   ids: list[str] | None = None, un_singur_fisier: bool = True,
                   cale: str | None = None) -> DeseneExportate | None:
    """Schițele unui etaj (`etaj`), ale grinzilor `ids` sau ale tot proiectului. La PDF, implicit un singur fișier
    cu o pagină pe grindă; altfel câte un fișier pe grindă într-un folder (`cale`). Oprită pe drum, păstrează
    fișierele deja scrise."""
    cere_diagramele(s, vedere)
    with s.lacat:
        for i in ids or []:
            s.grinda(i)
        proiect = deepcopy(s.proiect)
        baza = s.cale.stem if s.cale else "proiect"
        director = str(s.cale.parent) if s.cale else ""
    grinzi = [g for g in proiect.grinzi if (ids is None or g.id in ids) and (etaj is None or g.etaj == etaj)]
    if not grinzi:
        raise EroareAplicatie("Nu există grinzi de exportat.", "export_gol")
    impreuna = format == "pdf" and un_singur_fisier
    if not cale:
        propus = nume_sigur(f"schite_{baza}" + (f"_{etaj}" if etaj else "")) + ".pdf"
        cale = s.dialoguri.salveaza(FILTRE["pdf"], propus, director) if impreuna else s.dialoguri.folder(director)
    if not cale:
        return None
    destinatie = cu_extensia(Path(cale), "pdf") if impreuna else Path(cale)
    if not impreuna and not destinatie.is_dir():
        raise EroareAplicatie(f"Folderul „{destinatie}” nu există.", "fisier")
    n, desene, nedesenate = len(grinzi), [], []
    for k, g in enumerate(grinzi):
        lucrare.progres(k, n + 1, f"Schița grinzii {g.titlu}…")
        try:
            d = _desen(proiect, g, vedere)
        except Exception:  # noqa: BLE001 – o grindă care nu se poate desena nu oprește restul
            traceback.print_exc()
            nedesenate.append(nume(g))
            continue
        if impreuna:
            desene.append(d)
        else:
            _scrie_desene(s, [d], _nefolosit(destinatie / f"{_nume_fisier(g, vedere)}.{format}"), format)
    if len(nedesenate) == n:
        raise EroareAplicatie("Nicio grindă nu a putut fi desenată.", "desen")
    if impreuna:
        lucrare.progres(n, n + 1, "Se scrie PDF-ul…")
        _scrie_desene(s, desene, destinatie, "pdf")
    lucrare.progres(n + 1, n + 1, "Schițe exportate.")
    return DeseneExportate(cale=str(destinatie), grinzi=n - len(nedesenate), nedesenate=nedesenate)
