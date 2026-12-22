"""Așezarea etichetelor fără suprapuneri."""

from __future__ import annotations

from .etichete import Cutie
from .primitive import cutie, muta


class Asezare:
    """Mută grupurile de etichete (în sus sau în jos) până nu mai ating ce s-a așezat înaintea lor. Pe deschiderile
    scurte, etichetele reazemelor, săgețile și numele deschiderilor ar cădea altfel unele peste altele."""

    def __init__(self, k: float, sens: int = -1):
        self.k, self.sens, self.ocupate = k, sens, []

    def pune(self, *elemente: dict | None) -> None:
        elemente = [e for e in elemente if e is not None]
        if not elemente:
            return
        m, pas = 25 * self.k, 30 * self.k

        def reuniune() -> Cutie:
            c = [cutie(e) for e in elemente]
            return min(x[0] for x in c), min(x[1] for x in c), max(x[2] for x in c), max(x[3] for x in c)

        r = reuniune()
        for _ in range(400):
            if not any(r[0] - m < o[2] and o[0] < r[2] + m and r[1] - m / 2 < o[3] and o[1] < r[3] + m / 2
                       for o in self.ocupate):
                break
            for e in elemente:
                muta(e, 0, self.sens * pas)
            r = reuniune()
        self.ocupate.append(r)

    @property
    def sus(self) -> float:
        return min((o[1] for o in self.ocupate), default=0.0)

    @property
    def jos(self) -> float:
        return max((o[3] for o in self.ocupate), default=0.0)
