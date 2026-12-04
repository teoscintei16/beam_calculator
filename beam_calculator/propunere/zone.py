"""Zonele unei grinzi (câmpuri și reazeme) și evaluarea unei configurații într-o zonă.

- `Sectiune` – geometria și materialele feței întinse a unei deschideri (jos în câmp, sus pe reazem);
- `Parte` – o secțiune de verificat: deschiderea, fața (jos / st / dr), secțiunea și M_Ed;
- `Zona` – o zonă fizică a grinzii: un câmp, un reazem exterior, un reazem interior (comun: două părți,
  câte una din fiecare deschidere; necomun: două zone separate);
- `Entitate` – zonele care primesc aceeași armare (o zonă, sau perechea simetrică la simetrie forțată).

Momentul capabil: metoda „nucleu” e cea din verificarea programului (pasul 6, d la centrul de greutate al
rândurilor), deci o propunere validă trece verificarea; metoda „simplificat” e cea din pseudocod.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .. import armare as arm
from ..calcul import moment_capabil
from .reguli import Reguli


@dataclass(frozen=True)
class Sectiune:
    b: float  # mm
    h: float  # mm
    c: float  # mm, acoperirea feței întinse (cea folosită de calcul: ≥ 20 mm)
    Ow: float  # mm, diametrul maxim al etrierilor
    e: float  # mm, distanța liberă dintre rânduri
    fcd: float
    fyd: float
    rho_min: float
    Ow_rho: float | None = None  # Φ etrier pentru verificarea ρmin (cel mai mic posibil: d cel mai mare)

    def d(self, cfg: arm.Configuratie) -> float:
        return arm.inaltime_utila(cfg, self.h, self.c, self.Ow, self.e)

    def M_Rd(self, cfg: arm.Configuratie, reguli: Reguli) -> float:
        """kNm."""
        if reguli.metoda_Mrd == "simplificat":
            ys = arm.y_randuri(cfg, self.c, self.Ow, self.e)
            return sum(reguli.coef_simplificat * arm.arie_rand(r) * self.fyd * (self.h - y)
                       for r, y in zip(cfg, ys)) * 1e-6
        _, z, M = moment_capabil(arm.arie(cfg), self.d(cfg), self.b, self.fcd, self.fyd)
        return M if z > 0 else 0.0

    def ok_rho(self, cfg: arm.Configuratie) -> bool:
        Ow = self.Ow if self.Ow_rho is None else self.Ow_rho
        d = arm.inaltime_utila(cfg, self.h, self.c, Ow, self.e)
        return arm.arie(cfg) >= self.rho_min * self.b * d - 1e-9

    def As_min(self) -> float:
        """Aria minimă orientativă (cu d pentru un rând de Ø20), pentru mesaje."""
        return self.rho_min * self.b * self.d((((2, 20.0),),))


@dataclass(frozen=True)
class Parte:
    deschidere: int  # 0, 1, … (indexul în grindă)
    fata: str  # "jos" | "st" | "dr"
    sectiune: Sectiune
    M_Ed: float  # kNm, valoare absolută


@dataclass
class Zona:
    id: str  # "C1", "R0", "R1" (comun) sau "R1a" / "R1b" (necomun), …
    tip: str  # "camp" | "reazem"
    eticheta: str
    parti: list[Parte]
    interior: bool = False  # reazem interior (redistribuirea se poate aplica doar aici)

    @property
    def M_Ed(self) -> float:
        return max(p.M_Ed for p in self.parti)


@dataclass
class Entitate:
    """Zonele care primesc o singură armare."""

    id: str
    zone: list[Zona]

    @property
    def tip(self) -> str:
        return self.zone[0].tip

    @property
    def parti(self) -> list[Parte]:
        return [p for z in self.zone for p in z.parti]

    @property
    def interior(self) -> bool:
        return all(z.interior for z in self.zone)

    @property
    def M_Ed(self) -> float:
        return max(p.M_Ed for p in self.parti)

    @property
    def b_min(self) -> float:
        return min(p.sectiune.b for p in self.parti)

    @property
    def Ow_max(self) -> float:
        return max(p.sectiune.Ow for p in self.parti)

    @property
    def eticheta(self) -> str:
        return " = ".join(z.eticheta for z in self.zone)

    @property
    def deschideri(self) -> set[int]:
        return {p.deschidere for p in self.parti}


@dataclass(frozen=True)
class Varianta:
    """O configurație evaluată într-o entitate."""

    cfg: arm.Configuratie
    As: float  # mm²
    M_Ed: float  # kNm, cel mai mare dintre părți
    M_Rd: float  # kNm, cel mai mic dintre părți
    ok_rho: bool
    detalii: tuple = field(default=(), compare=False)  # (deschidere, fața, d, M_Rd) pe fiecare parte

    @property
    def raport(self) -> float:
        return self.M_Rd / self.M_Ed if self.M_Ed > 0 else math.inf

    @property
    def text(self) -> str:
        return arm.text(self.cfg)


def evalueaza(ent: Entitate, cfg: arm.Configuratie, reguli: Reguli) -> Varianta:
    detalii = []
    for p in ent.parti:
        detalii.append((p.deschidere, p.fata, p.sectiune.d(cfg), p.sectiune.M_Rd(cfg, reguli)))
    return Varianta(
        cfg=cfg, As=arm.arie(cfg), M_Ed=ent.M_Ed, M_Rd=min(x[3] for x in detalii),
        ok_rho=all(p.sectiune.ok_rho(cfg) for p in ent.parti), detalii=tuple(detalii),
    )
