"""Lucrările lungi (citire ETABS, propunere pe tot proiectul, raport): fir propriu, progres și oprire.

O lucrare lucrează pe o copie a datelor și le aplică la sfârșit cu `sesiune.modifica(...)`: oprirea sau o eroare
lasă proiectul neschimbat.
"""

from __future__ import annotations

import itertools
import threading
import time
import traceback
from collections.abc import Callable

from .erori import EroareAplicatie, LucrareAnulata
from .evenimente import Evenimente

PAS_MINIM_S = 0.05  # evenimentele de progres mai dese decât atât nu se mai văd


class Lucrare:
    def __init__(self, id_: str, nume: str, evenimente: Evenimente):
        self.id, self.nume = id_, nume
        self.stare = "ruleaza"  # ruleaza | gata | eroare | anulata
        self.rezultat, self.eroare = None, None
        self.k, self.n, self.text = 0, 0, ""
        self._oprita, self._evenimente, self._ultimul = threading.Event(), evenimente, 0.0
        self.terminata = threading.Event()

    def opreste(self) -> None:
        self._oprita.set()

    @property
    def oprita(self) -> bool:
        return self._oprita.is_set()

    def progres(self, k: int, n: int, text: str = "") -> bool:
        """Raportează pasul k din n; ridică `LucrareAnulata` dacă utilizatorul a oprit lucrarea."""
        if self.oprita:
            raise LucrareAnulata(self.nume)
        self.k, self.n, self.text = k, n, text
        acum = time.monotonic()
        if acum - self._ultimul >= PAS_MINIM_S or k >= n:
            self._ultimul = acum
            self.anunta()
        return True

    def ca_dict(self) -> dict:
        return {"id": self.id, "nume": self.nume, "stare": self.stare, "k": self.k, "n": self.n, "text": self.text,
                "eroare": self.eroare}

    def anunta(self) -> None:
        date = self.ca_dict()
        if self.stare == "gata":
            date["rezultat"] = self.rezultat
        self._evenimente.trimite("lucrare", **date)


class Lucrari:
    """O singură lucrare de același fel la un moment dat."""

    def __init__(self, evenimente: Evenimente):
        # numerotarea nu se repetă la repornire: o pagină rămasă deschisă nu confundă o lucrare nouă cu una veche
        self._evenimente, self._numar = evenimente, itertools.count(int(time.time()))
        self._active: dict[str, Lucrare] = {}
        self._lacat = threading.Lock()

    def porneste(self, nume: str, f: Callable[[Lucrare], object]) -> dict:
        with self._lacat:
            if any(x.nume == nume for x in self._active.values()):
                raise EroareAplicatie("Aceeași lucrare rulează deja.", "lucrare_activa")
            lucrare = Lucrare(f"L{next(self._numar)}", nume, self._evenimente)
            self._active[lucrare.id] = lucrare
        threading.Thread(target=self._ruleaza, args=(lucrare, f), name=f"lucrare-{nume}", daemon=True).start()
        return lucrare.ca_dict()

    def _ruleaza(self, lucrare: Lucrare, f) -> None:
        try:
            lucrare.rezultat = f(lucrare)
            lucrare.stare = "gata"
        except LucrareAnulata:
            lucrare.stare = "anulata"
        except EroareAplicatie as e:
            lucrare.stare, lucrare.eroare = "eroare", {"cod": e.cod, "mesaj": e.mesaj, "detalii": e.detalii}
        except Exception as e:  # noqa: BLE001 – o eroare neprevăzută se arată, nu închide programul
            traceback.print_exc()
            lucrare.stare = "eroare"
            lucrare.eroare = {"cod": "neprevazut", "mesaj": str(e) or type(e).__name__, "detalii": {}}
        finally:
            with self._lacat:
                self._active.pop(lucrare.id, None)
            lucrare.terminata.set()
            lucrare.anunta()

    def activa(self, id_: str) -> Lucrare | None:
        with self._lacat:
            return self._active.get(id_)

    def opreste(self, id_: str) -> bool:
        lucrare = self.activa(id_)
        if lucrare is not None:
            lucrare.opreste()
        return lucrare is not None

    def active(self) -> list[dict]:
        with self._lacat:
            return [x.ca_dict() for x in self._active.values()]
