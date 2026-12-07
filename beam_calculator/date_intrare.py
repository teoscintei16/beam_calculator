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
    M_max_camp: float  # kNm, maxim în interiorul deschiderii, din combinația aleasă
    V_G_statii: tuple[tuple[float, float], ...] = ()  # poziția relativă și |V_G| [kN]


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
    pas_camp: float | None = None  # s separată în câmp; None = același pas în deschidere

    @classmethod
    def din_lista(cls, lista) -> "SetEtrieri":
        d, s, n, *camp = lista
        return cls(float(d), float(s), int(n), float(camp[0]) if camp and camp[0] is not None else None)

    def ca_lista(self) -> list:
        return [self.diametru, self.pas, self.ramuri] + ([self.pas_camp] if self.pas_camp is not None else [])


FORTA_TAIETOARE = {"capete": "pe capete (statică)", "maxima": "maximă, la ambele capete"}


def etrieri_din_liste(liste) -> tuple[SetEtrieri, ...]:
    """Compatibilitate cu seturile vechi cu un număr par de ramuri, la aceeași arie pe pas."""
    out = []
    for lista in liste:
        s = SetEtrieri.din_lista(lista)
        if s.ramuri > 2 and s.ramuri % 2 == 0:
            out.extend([SetEtrieri(s.diametru, s.pas, 2, s.pas_camp)] * (s.ramuri // 2))
        else:
            out.append(s)
    return tuple(out)


def lungime_zona_reazem(dc: str, h: float, lumina: float) -> float:
    """Lungimea [m] a unei zone de reazem, limitată la jumătate din lumină."""
    return min(lumina / 2, h / 1000 * (1.5 if dc == "DCH" else 1.0))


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
    L0: float | None = None  # m, lumina (între fețele reazemelor); None → L
    inclinate: tuple[int, float] | None = None  # barele înclinate puse: (n pe direcție, Ø mm)
    # redistribuirea pe verticală, deja aplicată în `eforturi`: (k_J, k_I) – sensul „J” = M+ la capătul 0 și M− la
    # L, sensul „I” = M− la 0 și M+ la L; None = fără (vezi beam_calculator.redistribuire_verticala)
    factori_verticala: tuple[float, float] | None = None
    # redistribuirea reazem → câmp, deja aplicată în `eforturi`: (δ_I, δ_J, ΔM_câmp kNm); None = fără
    # (vezi beam_calculator.redistribuire_camp)
    redistribuire_camp: tuple[float, float, float] | None = None
    etrieri_zone: dict[str, tuple[SetEtrieri, ...]] = field(default_factory=dict)
    lungimi_zone: tuple[float, float] | None = None
    # forța tăietoare pe capete: "capete" – fiecare capăt cu forța lui (statică, pasul 9); "maxima" – forța maximă
    # și barele înclinate ale capătului celui mai solicitat, la ambele capete (armare identică)
    forta_taietoare: str = "capete"

    def seturi_etrieri(self) -> tuple[SetEtrieri, ...]:
        return self.etrieri + tuple(s for seturi in self.etrieri_zone.values() for s in seturi)

    def etrieri_in_zona(self, zona: str) -> tuple[SetEtrieri, ...]:
        return self.etrieri_zone.get(zona, self.etrieri)

    @property
    def L_lumina(self) -> float:
        """Lumina folosită la forța tăietoare din capacitate și la avertizarea de cuplare (m)."""
        return self.L0 if self.L0 is not None else self.L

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
    if date.L0 is not None and not 0 < date.L0 <= date.L + 1e-9:
        erori.append(f"lumina L0 trebuie să fie în (0, L] (are {date.L0}, L = {date.L})")
    if date.inclinate is not None and (int(date.inclinate[0]) < 0 or float(date.inclinate[1]) < 0):
        erori.append(f"barele înclinate trebuie să aibă n ≥ 0 și Ø ≥ 0 (are {date.inclinate})")
    pozitiv(date.gamma_Rd, "γRd")
    if date.forta_taietoare not in FORTA_TAIETOARE:
        erori.append(f"forța tăietoare: „{date.forta_taietoare}” (variante: {', '.join(FORTA_TAIETOARE)})")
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

    if not date.etrieri:
        erori.append("trebuie cel puțin un set de etrieri")
    if date.etrieri_zone:
        if not date.lungimi_zone or not all(v > 0 for v in date.lungimi_zone) or sum(date.lungimi_zone) >= date.L_lumina:
            erori.append("etrieri: lungimile zonelor I/J trebuie să fie pozitive, iar suma lor sub lumina deschiderii")
        if set(date.etrieri_zone) - {"I", "camp", "J"} or any(not s for s in date.etrieri_zone.values()):
            erori.append("etrieri: fiecare zonă explicită I, camp sau J are nevoie de cel puțin un set")
    for j, s in enumerate(date.seturi_etrieri(), start=1):
        if not s.diametru > 0:
            erori.append(f"etrieri setul {j}: diametrul trebuie să fie > 0")
        if not s.pas > 0:
            erori.append(f"etrieri setul {j}: pasul trebuie să fie > 0")
        if s.ramuri != 2:
            erori.append(f"etrieri setul {j}: un set are două ramuri; refă configurația transversală")
        if s.pas_camp is not None and not s.pas_camp > 0:
            erori.append(f"etrieri setul {j}: pasul în câmp trebuie să fie > 0")

    if date.etrieri and date.b > 0 and not any(m.startswith(("etrieri ", "armare ")) for m in erori):
        diam_etrier = max(s.diametru for s in date.seturi_etrieri())
        for k in ("jos", "st", "dr"):
            for i, rand in enumerate(date.armare(k).configuratie(), start=1):
                liber = max(20.0, _arm.diametru_max_rand(rand))
                latime = 2 * (C_MIN + diam_etrier) + sum(n * d for n, d in rand) + (_arm.bare_rand(rand) - 1) * liber
                if latime > date.b + 1e-9:
                    erori.append(f"armare {k}: rândul {i} cere cel puțin {latime:g} mm, b = {date.b:g} mm")

    if (date.etrieri and not any(m.startswith("etrieri ") for m in erori)
            and date.clasa_ductilitate is ClasaDuctilitate.DCH
            and date.L_lumina > 3 * date.h / 1000):
        intensitate_reazem = max(sum(s.ramuri * s.diametru ** 2 / s.pas for s in date.etrieri_in_zona(zona))
                                 for zona in ("I", "J"))
        intensitate_camp = sum(s.ramuri * s.diametru ** 2 / (s.pas_camp or s.pas)
                              for s in date.etrieri_in_zona("camp"))
        if intensitate_camp + 1e-9 < 0.5 * intensitate_reazem:
            erori.append("etrieri: pentru DCH, în câmp este necesar cel puțin jumătate din Asw/s de la reazem")

    if erori:
        raise DateInvalide(erori)
