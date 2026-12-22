"""Sesiunea de lucru: proiectul deschis, istoricul modificărilor, conexiunea ETABS, setările și lucrările.

Toate modificările proiectului trec prin `modifica`: așa se obțin anularea (undo), marcajul „nesalvat”, revizia și
evenimentul către interfață, fără ca operațiile să se ocupe de ele.
"""

from __future__ import annotations

import pickle
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path

from ..proiect import GrindaProiect, Proiect
from .conexiune_etabs import ConexiuneEtabs
from .dialoguri import Dialoguri, FaraDialoguri, FaraTipar, Tipar
from .erori import EroareAplicatie
from .evenimente import Evenimente
from .lucrari import Lucrari
from .setari import Setari

MAX_ISTORIC = 50


@dataclass
class _Pas:
    """Starea dinaintea unei modificări: tot proiectul sau numai grinzile atinse."""

    descriere: str
    ids: tuple[str, ...] | None
    continut: bytes


class Sesiune:
    def __init__(self, setari: Setari | None = None):
        self.setari = setari or Setari()
        self.evenimente = Evenimente()
        self.setari.la_schimbare = lambda: self.evenimente.trimite("setari")
        self.dialoguri: Dialoguri = FaraDialoguri()
        self.tipar: Tipar = FaraTipar()
        self.lucrari = Lucrari(self.evenimente)
        self.etabs = ConexiuneEtabs(self.evenimente)
        self.proiect, self.cale = Proiect(), None
        self.modificat, self.revizie = False, 0  # `revizie` crește când se schimbă conținutul, nu la salvare
        self.schimbate: list[str] = []  # grinzile care, la deschidere, au ieșit mai slab decât erau salvate
        self.lacat = threading.RLock()
        self._anulare: list[_Pas] = []
        self._refacere: list[_Pas] = []

    # ------------------------------------------------------------ proiectul

    def inlocuieste_proiectul(self, proiect: Proiect, cale: str | Path | None, schimbate: Iterable[str] = ()) -> None:
        with self.lacat:
            self.proiect, self.cale = proiect, Path(cale) if cale else None
            self.schimbate = list(schimbate)
            self.modificat = False
            self._anulare.clear()
            self._refacere.clear()
            self.revizie += 1
            self._anunta(None, "proiect")

    def grinda(self, id_: str) -> GrindaProiect:
        g = self.proiect.grinda(id_)
        if g is None:
            raise EroareAplicatie("Grinda nu mai este în proiect.", "grinda_lipsa", id=id_)
        return g

    def marcheaza_salvat(self, cale: str | Path) -> None:
        with self.lacat:
            self.cale, self.modificat, self.schimbate = Path(cale), False, []
            self._anunta((), "salvare")

    # ------------------------------------------------------------ modificări

    @contextmanager
    def modifica(self, descriere: str, grinzi: Iterable[str] | None = None) -> Iterator[Proiect]:
        """Modificarea proiectului. `grinzi` = id-urile atinse (istoric mai mic); None = tot proiectul.
        La o eroare proiectul revine la starea dinainte."""
        with self.lacat:
            pas = self._pas(descriere, None if grinzi is None else tuple(dict.fromkeys(grinzi)))
            try:
                yield self.proiect
            except BaseException:
                self._restaureaza(pas)
                raise
            self._anulare = [*self._anulare, pas][-MAX_ISTORIC:]
            self._refacere.clear()
            self._dupa_schimbare(pas.ids, descriere)

    def anuleaza(self) -> str | None:
        return self._muta(self._anulare, self._refacere, "Anulat")

    def refa(self) -> str | None:
        return self._muta(self._refacere, self._anulare, "Refăcut")

    def istoric(self) -> dict:
        return {"anulare": self._anulare[-1].descriere if self._anulare else None,
                "refacere": self._refacere[-1].descriere if self._refacere else None}

    def _muta(self, din: list[_Pas], spre: list[_Pas], verb: str) -> str | None:
        with self.lacat:
            if not din:
                return None
            pas = din.pop()
            spre.append(self._pas(pas.descriere, pas.ids))
            self._restaureaza(pas)
            self._dupa_schimbare(pas.ids, f"{verb}: {pas.descriere}")
            return pas.descriere

    def _pas(self, descriere: str, ids: tuple[str, ...] | None) -> _Pas:
        obiect = self.proiect if ids is None else [self.grinda(i) for i in ids]
        return _Pas(descriere, ids, pickle.dumps(obiect, pickle.HIGHEST_PROTOCOL))

    def _restaureaza(self, pas: _Pas) -> None:
        obiect = pickle.loads(pas.continut)  # noqa: S301 – conținut produs de `_pas`, numai în memorie
        if pas.ids is None:
            self.proiect = obiect
            return
        for g in obiect:
            actuala = self.proiect.grinda(g.id)
            if actuala is not None:
                for f in fields(g):
                    setattr(actuala, f.name, getattr(g, f.name))

    def _dupa_schimbare(self, ids: tuple[str, ...] | None, motiv: str) -> None:
        self.modificat = True
        self.revizie += 1
        self._anunta(ids, motiv)

    def _anunta(self, ids: tuple[str, ...] | None, motiv: str) -> None:
        """`grinzi: null` = s-a putut schimba orice; altfel doar grinzile din listă."""
        self.evenimente.trimite("proiect", revizie=self.revizie, modificat=self.modificat, motiv=motiv,
                                grinzi=None if ids is None else list(ids), istoric=self.istoric())
