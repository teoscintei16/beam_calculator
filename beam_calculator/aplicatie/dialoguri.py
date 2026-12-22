"""Porturile prin care aplicația cere lucruri interfeței: alegerea unui fișier, tipărirea în PDF și PNG.

Fereastra desktop pune implementările native; în teste și în modul fără fereastră se pun simulări sau cele
care refuză cu un mesaj clar. `filtru` e de forma „Proiect de grinzi (*.grinzi)”; la salvare pot fi mai multe.
"""

from __future__ import annotations

from typing import NamedTuple, Protocol

from .erori import EroareAplicatie

PROIECT = "Proiect de grinzi (*.grinzi)"


class Dialoguri(Protocol):
    def deschide(self, filtru: str, director: str = "") -> str | None:
        """Calea aleasă sau `None` dacă utilizatorul renunță."""

    def salveaza(self, filtru: str | list[str], nume: str, director: str = "") -> str | None: ...

    def folder(self, director: str = "") -> str | None: ...


class FaraDialoguri:
    def _refuz(self):
        raise EroareAplicatie("Alegerea fișierelor merge numai în fereastra programului.", "fara_dialog")

    def deschide(self, filtru: str, director: str = "") -> str | None:
        self._refuz()

    def salveaza(self, filtru: str | list[str], nume: str, director: str = "") -> str | None:
        self._refuz()

    def folder(self, director: str = "") -> str | None:
        self._refuz()


class Pagina(NamedTuple):
    """Foaia unui PDF, în milimetri: mărimea și marginile."""

    latime: float
    inaltime: float
    sus: float  # și jos
    lateral: float


A4_RAPORT = Pagina(210, 297, 16, 14)


class Tipar(Protocol):
    def pdf(self, html: str, cale: str, pagina: Pagina = A4_RAPORT) -> None:
        """Scrie pagina HTML ca PDF, pe foi de mărimea dată."""

    def png(self, svg: str, cale: str, latime: int) -> None:
        """Scrie desenul SVG ca imagine de `latime` pixeli, cu proporția lui."""


class FaraTipar:
    def _refuz(self):
        raise EroareAplicatie("PDF-ul și PNG-ul se pot scrie numai din fereastra programului. Alege HTML sau SVG.", "fara_tipar")

    def pdf(self, html: str, cale: str, pagina: Pagina = A4_RAPORT) -> None:
        self._refuz()

    def png(self, svg: str, cale: str, latime: int) -> None:
        self._refuz()
