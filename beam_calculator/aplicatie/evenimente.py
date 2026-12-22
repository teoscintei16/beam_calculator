"""Evenimentele trimise interfeței (proiect schimbat, progresul unei lucrări, conexiunea ETABS)."""

from __future__ import annotations

import threading
from collections.abc import Callable


class Evenimente:
    """Abonații primesc (nume, date). Un abonat care dă eroare nu îi oprește pe ceilalți."""

    def __init__(self):
        self._abonati: list[Callable[[str, dict], None]] = []
        self._lacat = threading.Lock()

    def aboneaza(self, f: Callable[[str, dict], None]) -> Callable[[], None]:
        with self._lacat:
            self._abonati.append(f)

        def renunta() -> None:
            with self._lacat:
                if f in self._abonati:
                    self._abonati.remove(f)
        return renunta

    def trimite(self, nume: str, /, **date) -> None:
        with self._lacat:
            abonati = list(self._abonati)
        for f in abonati:
            try:
                f(nume, date)
            except Exception:  # noqa: BLE001 – fereastra închisă nu trebuie să oprească un calcul
                pass
