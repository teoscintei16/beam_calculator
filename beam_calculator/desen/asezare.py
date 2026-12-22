"""Așezarea etichetelor fără suprapuneri."""

from __future__ import annotations

from collections.abc import Iterable

from .etichete import Cutie
from .primitive import cutie, muta


def _se_ating(a: Cutie, b: Cutie, mx: float = 0.0, my: float = 0.0) -> bool:
    return a[0] - mx < b[2] and b[0] < a[2] + mx and a[1] - my < b[3] and b[1] < a[3] + my


class Asezare:
    """Mută grupurile de etichete (în sus sau în jos) până nu mai ating ce s-a așezat înaintea lor. Pe deschiderile
    scurte, etichetele reazemelor, săgețile și numele deschiderilor ar cădea altfel unele peste altele.
    `obstacole`: dreptunghiurile (reazemele) peste care nu se scrie, oricât de aproape de ele stă textul."""

    def __init__(self, k: float, sens: int = -1, obstacole: Iterable[Cutie] = ()):
        self.k, self.sens, self.ocupate, self.obstacole = k, sens, [], list(obstacole)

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
            if not (any(_se_ating(r, o, m, m / 2) for o in self.ocupate)
                    or any(_se_ating(c, o) for c in map(cutie, elemente) for o in self.obstacole)):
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
