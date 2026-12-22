"""Avertizările proiectului, grupate pe grindă și cauză, pentru ecranul de avertizări."""

from __future__ import annotations

import re
from typing import Literal, TypedDict

from ... import avertizari
from ..registru import operatie
from ..sesiune import Sesiune

# secțiunea sau zona cu care începe textul: aceeași cauză pe mai multe secțiuni se numără o dată
_LOC = re.compile(r"^(?:etrieri, )?(?:reazem stânga|reazem dreapta|câmp(?: \(jos\))?): ")
# numere de sine stătătoare: „B28”, „Φ14”, „D1” sau „5.3.4” lipite de litere rămân parte din cauză
_NUMAR = re.compile(r"(?<![\w.,/])-?\d+(?:[.,]\d+)?(?![\w/]|[.,]\d)")


class AparitieAvertizare(TypedDict):
    deschidere: int | None
    eticheta: str
    text: str


class GrupAvertizari(TypedDict):
    """O cauză la o grindă, cu toate locurile în care apare."""

    cheie: str
    gravitate: Literal["blocant", "atentie", "info"]
    sursa: str
    cauza: str
    grinda_id: str
    grinda: str
    etaj: str
    numar: int
    aparitii: list[AparitieAvertizare]


class TotaluriAvertizari(TypedDict):
    blocant: int
    atentie: int
    info: int


class ListaAvertizari(TypedDict):
    """Grupurile (blocante întâi) și totalurile de apariții pe gravitate."""

    grupuri: list[GrupAvertizari]
    totaluri: TotaluriAvertizari
    etaje: list[str]


def _fara_loc(text: str) -> str:
    rest = _LOC.sub("", text)
    return f"etrieri: {rest}" if text.startswith("etrieri, ") and rest != text else rest


def _cauza(texte: list[str]) -> str:
    """Textul comun: valorile care diferă între apariții devin „…”."""
    bucati = [_fara_loc(t) for t in texte]
    valori = [_NUMAR.findall(t) for t in bucati]
    comune = [len(set(x)) == 1 for x in zip(*valori)]
    pozitie = iter(comune)
    return _NUMAR.sub(lambda m: m.group() if next(pozitie) else "…", bucati[0])


def grupeaza(lista: list[avertizari.Avertizare]) -> list[GrupAvertizari]:
    grupuri: dict[tuple, list[avertizari.Avertizare]] = {}
    for a in lista:
        cheie = (a.gravitate, a.grinda_id, a.sursa, _NUMAR.sub("#", _fara_loc(a.text)))
        grupuri.setdefault(cheie, []).append(a)
    out = []
    for cheie, g in grupuri.items():
        a = g[0]
        out.append(GrupAvertizari(
            cheie="|".join(cheie), gravitate=a.gravitate, sursa=a.sursa, cauza=_cauza([x.text for x in g]),
            grinda_id=a.grinda_id, grinda=a.grinda, etaj=a.etaj, numar=len(g),
            aparitii=[AparitieAvertizare(deschidere=x.deschidere, eticheta=x.eticheta, text=x.text) for x in g]))
    return out


@operatie("avertizari.lista", modul="avertizari")
def lista(s: Sesiune, etaj: str | None = None) -> ListaAvertizari:
    """Avertizările proiectului (sau ale unui etaj), grupate pe grindă și cauză."""
    with s.lacat:
        grinzi = [g for g in s.proiect.grinzi if etaj is None or g.etaj == etaj]
        toate = avertizari.avertizari_proiect(s.proiect, grinzi)
        etaje = sorted({g.etaj for g in s.proiect.grinzi if g.etaj})
    totaluri = {k: sum(a.gravitate == k for a in toate) for k in avertizari.GRAVITATI}
    return ListaAvertizari(grupuri=grupeaza(toate), totaluri=TotaluriAvertizari(**totaluri), etaje=etaje)
