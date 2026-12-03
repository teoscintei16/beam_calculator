"""Materiale: clase de beton (EN 1992-1-1, tabelul 3.1) și oțel.

Unități: N/mm².
"""

from __future__ import annotations

from dataclasses import dataclass

GAMMA_C = 1.5
GAMMA_S = 1.15
ALPHA_CC = 1.0
ALPHA_CT = 1.0

# clasa: (fck, fctm, fctk_0.05) – EN 1992-1-1, tabelul 3.1
CLASE_BETON: dict[str, tuple[float, float, float]] = {
    "C12/15": (12, 1.6, 1.1),
    "C16/20": (16, 1.9, 1.3),
    "C20/25": (20, 2.2, 1.5),
    "C25/30": (25, 2.6, 1.8),
    "C30/37": (30, 2.9, 2.0),
    "C35/45": (35, 3.2, 2.2),
    "C40/50": (40, 3.5, 2.5),
    "C45/55": (45, 3.8, 2.7),
    "C50/60": (50, 4.1, 2.9),
    "C55/67": (55, 4.2, 3.0),
    "C60/75": (60, 4.4, 3.1),
    "C70/85": (70, 4.6, 3.2),
    "C80/95": (80, 4.8, 3.4),
    "C90/105": (90, 5.0, 3.5),
}


@dataclass(frozen=True)
class Beton:
    clasa: str
    fck: float
    fctm: float
    fctk_005: float

    @property
    def fcd(self) -> float:
        return ALPHA_CC * self.fck / GAMMA_C

    @property
    def fctd(self) -> float:
        return ALPHA_CT * self.fctk_005 / GAMMA_C

    @classmethod
    def din_clasa(cls, clasa: str) -> "Beton":
        cheie = clasa.strip().upper().replace(" ", "")
        if cheie not in CLASE_BETON:
            raise ValueError(
                f"Clasă de beton necunoscută: {clasa!r}. "
                f"Clase disponibile: {', '.join(CLASE_BETON)}"
            )
        fck, fctm, fctk = CLASE_BETON[cheie]
        return cls(cheie, fck, fctm, fctk)


@dataclass(frozen=True)
class Otel:
    """Oțel pentru armătură.

    `fyd` implicit 435 N/mm² pentru B500, ca în algoritm și în fișierul sursă
    (valoarea exactă fyk/γs = 434.78 se poate impune explicit).
    """

    fyk: float = 500.0
    fyd: float = 435.0

    @classmethod
    def din_fyk(cls, fyk: float) -> "Otel":
        """fyd calculat exact: fyk / γs."""
        return cls(fyk=fyk, fyd=fyk / GAMMA_S)
