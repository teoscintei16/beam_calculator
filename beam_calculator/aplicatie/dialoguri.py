"""Ce cer operațiile de la fereastră: dialogurile de fișiere și tipărirea în PDF. Fără fereastră (dezvoltare, teste)
lipsesc, iar cine le cere primește un mesaj."""

from __future__ import annotations

from typing import Protocol

from .erori import EroareAplicatie

PROIECT = "Proiect de grinzi (*.grinzi)"


class Dialoguri(Protocol):
    def deschide(self, filtru: str, director: str = "") -> str | None: ...

    def salveaza(self, filtru: str, nume: str, director: str = "") -> str | None: ...


class FaraDialoguri:
    def deschide(self, filtru: str, director: str = "") -> str | None:
        raise EroareAplicatie("Alegerea fișierelor merge numai în fereastra programului.", "fara_dialog")

    def salveaza(self, filtru: str, nume: str, director: str = "") -> str | None:
        raise EroareAplicatie("Alegerea fișierelor merge numai în fereastra programului.", "fara_dialog")


class Tipar(Protocol):
    def pdf(self, html: str, cale: str) -> None:
        """Scrie pagina HTML ca PDF A4."""


class FaraTipar:
    def pdf(self, html: str, cale: str) -> None:
        raise EroareAplicatie("PDF-ul se poate scrie numai din fereastra programului. Exportă HTML.", "fara_tipar")
