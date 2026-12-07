"""Structura datelor de intrare (secțiunea 2 din algoritm) și validarea lor.

Unități: mm, N/mm², kN, kNm; L în m.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from . import armare as _arm
from .materiale import Beton, Otel

C_MIN = 20.0  # acoperirea minimă admisă de algoritm, mm
E_IMPLICIT = 25.0  # distanța liberă verticală implicită între rânduri, mm


class ClasaDuctilitate(str, Enum):
    DCL = "DCL"
    DCM = "DCM"
    DCH = "DCH"


class DateInvalide(ValueError):
    """Datele de intrare nu pot fi procesate. `erori` conține toate problemele găsite."""

    def __init__(self, erori: list[str]):
        self.erori = erori
        super().__init__("Date de intrare invalide:\n- " + "\n- ".join(erori))


@dataclass(frozen=True)
class Eforturi:
    """Eforturi din calculul structural (ETABS), secțiunea 2.1."""

    M_max_0: float  # kNm, ENVE, capăt stâng
    M_max_L: float  # kNm, ENVE, capăt drept
    M_min_0: float  # kNm, ENVE, capăt stâng
    M_min_L: float  # kNm, ENVE, capăt drept
    V_G_0: float  # kN, GS, capăt stâng
    V_G_L: float  # kN, GS, capăt drept
    M_max_camp: float  # kNm, ENVE, câmp (stația cea mai apropiată de L/2)


@dataclass(frozen=True)
class ArmareSectiune:
    """n1 Ø1 + n2 Ø2. La 2 rânduri: grupa 1 = rândul exterior, grupa 2 = rândul interior.

    `detaliu` (opțional) descrie armarea complet, pe rânduri (vezi `beam_calculator.armare`): rânduri
    mixte, trei rânduri etc. Când există, înlocuiește n1, Ø1, n2, Ø2, rânduri."""

    n1: int
    d1: float  # Ø1, mm
    n2: int = 0
    d2: float = 0.0  # Ø2, mm
    randuri: int = 1
    detaliu: tuple | None = None

    def configuratie(self) -> _arm.Configuratie:
        if self.detaliu:
            return _arm.normalizeaza(self.detaliu)
        return _arm.din_lista([self.n1, self.d1, self.n2, self.d2, self.randuri])

    @classmethod
    def din_configuratie(cls, cfg) -> "ArmareSectiune":
        cfg = _arm.normalizeaza(cfg)
        lista = _arm.in_lista(cfg)
        if lista is not None:
            return cls(lista[0], lista[1], lista[2], lista[3], lista[4])
        a = _arm.aproximare_lista(cfg)
        return cls(a[0], a[1], a[2], a[3], a[4], detaliu=cfg)


@dataclass(frozen=True)
class SetEtrieri:
    diametru: float  # Øw, mm
    pas: float  # s, mm
    ramuri: int = 2  # nr


@dataclass(frozen=True)
class DateGrinda:
    """Toate datele de intrare pentru o grindă."""

    eforturi: Eforturi
    b: float  # mm
    h: float  # mm
    L: float  # m
    beton: Beton
    clasa_ductilitate: ClasaDuctilitate
    gamma_Rd: float
    armare_jos: ArmareSectiune
    armare_st: ArmareSectiune
    armare_dr: ArmareSectiune
    etrieri: tuple[SetEtrieri, ...]
    otel: Otel = field(default_factory=Otel)
    c_inf: float = C_MIN  # mm
    c_sup: float = C_MIN  # mm
    e: float | None = None  # mm; None → E_IMPLICIT, semnalat
    nume: str = ""
    etrieri_zone: dict[str, tuple[SetEtrieri, ...]] = field(default_factory=dict)
    lungimi_zone: tuple[float, float] | None = None  # m, la I și J; câmpul este restul luminii

    def seturi_etrieri(self) -> tuple[SetEtrieri, ...]:
        if self.etrieri_zone:
            return tuple(s for zona in ("I", "camp", "J") for s in self.etrieri_zone.get(zona, self.etrieri))
        return self.etrieri

    def armare(self, sectiune: str) -> ArmareSectiune:
        return {"jos": self.armare_jos, "st": self.armare_st, "dr": self.armare_dr}[sectiune]


def valideaza(date: DateGrinda) -> None:
    """Ridică `DateInvalide` cu lista completă a problemelor, dacă există."""
    erori: list[str] = []

    def pozitiv(valoare: float, nume: str) -> None:
        if not valoare > 0:
            erori.append(f"{nume} trebuie să fie > 0 (are {valoare})")

    pozitiv(date.b, "b")
    pozitiv(date.h, "h")
    pozitiv(date.L, "L")
    pozitiv(date.gamma_Rd, "γRd")
    pozitiv(date.otel.fyk, "fyk")
    pozitiv(date.otel.fyd, "fyd")
    if date.c_inf < 0:
        erori.append(f"c_inf nu poate fi negativ (are {date.c_inf})")
    if date.c_sup < 0:
        erori.append(f"c_sup nu poate fi negativ (are {date.c_sup})")
    if date.e is not None and date.e < 0:
        erori.append(f"e nu poate fi negativ (are {date.e})")
    if not isinstance(date.clasa_ductilitate, ClasaDuctilitate):
        erori.append(f"clasa de ductilitate invalidă: {date.clasa_ductilitate!r}")

    for k in ("jos", "st", "dr"):
        a = date.armare(k)
        if a.detaliu is not None:
            for i, rand in enumerate(a.detaliu, start=1):
                if not rand or any(int(n) <= 0 or float(d) <= 0 for n, d in rand):
                    erori.append(f"armare {k}: rândul {i} trebuie să aibă bare cu n > 0 și Ø > 0")
            if not a.detaliu:
                erori.append(f"armare {k}: secțiunea nu are armătură")
            continue
        if a.n1 < 0 or a.n2 < 0:
            erori.append(f"armare {k}: numărul de bare nu poate fi negativ")
        if a.d1 < 0 or a.d2 < 0:
            erori.append(f"armare {k}: diametrul nu poate fi negativ")
        if a.n1 * a.d1 <= 0 and a.n2 * a.d2 <= 0:
            erori.append(f"armare {k}: secțiunea nu are armătură")
        if a.n2 > 0 and a.d2 <= 0:
            erori.append(f"armare {k}: n2 = {a.n2} bare dar Ø2 = {a.d2}")
        if a.randuri not in (1, 2):
            erori.append(f"armare {k}: numărul de rânduri trebuie să fie 1 sau 2 (are {a.randuri})")
        if a.randuri == 2 and a.n1 * a.d1 <= 0:
            erori.append(f"armare {k}: la 2 rânduri, rândul exterior (grupa 1) trebuie să existe")

    if date.etrieri_zone:
        if not date.lungimi_zone or not all(v > 0 for v in date.lungimi_zone) or sum(date.lungimi_zone) >= date.L:
            erori.append("lungimile zonelor I/J trebuie să fie pozitive, iar suma lor sub L_liber")
        if set(date.etrieri_zone) - {"I", "camp", "J"}:
            erori.append("zonele de etrieri admise sunt I, camp și J")
        for zona in ("I", "camp", "J"):
            if not date.etrieri_zone.get(zona, date.etrieri):
                erori.append(f"zona {zona}: trebuie cel puțin un set de etrieri")
    if not date.seturi_etrieri():
        erori.append("trebuie cel puțin un set de etrieri")
    for j, s in enumerate(date.seturi_etrieri(), start=1):
        if not s.diametru > 0:
            erori.append(f"etrieri setul {j}: diametrul trebuie să fie > 0")
        if not s.pas > 0:
            erori.append(f"etrieri setul {j}: pasul trebuie să fie > 0")
        if not s.ramuri >= 1:
            erori.append(f"etrieri setul {j}: numărul de ramuri trebuie să fie ≥ 1")

    if erori:
        raise DateInvalide(erori)
