"""Erorile care ajung la utilizator: un cod stabil (pentru interfață) și un mesaj în română."""

from __future__ import annotations


class EroareAplicatie(Exception):
    """O situație prevăzută, cu mesaj pentru utilizator. `cod` e folosit de interfață ca să propună un pas."""

    def __init__(self, mesaj: str, cod: str = "eroare", **detalii):
        super().__init__(mesaj)
        self.mesaj, self.cod, self.detalii = mesaj, cod, detalii


class LucrareAnulata(Exception):
    """Ridicată de `Lucrare.progres` după ce utilizatorul a cerut oprirea."""
