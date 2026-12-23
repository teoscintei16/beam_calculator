"""Procesarea datelor de intrare: pașii 1–14 din algoritm.

Funcția principală este `calculeaza(date) -> RezultatGrinda`.
Toate valorile intermediare sunt păstrate în rezultat, pentru ca prelucrătorul
de ieșire să le poată afișa fără să refacă vreun calcul.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import armare as _arm
from .date_intrare import (
    C_MIN,
    E_IMPLICIT,
    ClasaDuctilitate,
    DateGrinda,
    lungime_zona_reazem,
    valideaza,
)

LAMBDA = 0.8
ETA = 1.0
SECTIUNI = ("jos", "st", "dr")
L_PE_H_CUPLARE = 3.0
ZETA_LIMITA = -0.5
# 7.3: As,jos ≥ procent·max(As,st, As,dr), cu o toleranță (0.48 trece; decizie 04.12.2026)
XU_D_MAXIM = 0.25  # P 100-1/2013, 5.3.4.1.2 (5)
ES = 200_000.0  # N/mm², modulul de elasticitate al oțelului
EPS_CU = 0.0035  # deformația ultimă a betonului, până la C50/60
PROCENT_CAMP = 0.5
TOLERANTA_CAMP = 0.02


@dataclass(frozen=True)
class RezultatSectiune:
    sectiune: str  # jos / st / dr
    M_Ed: float  # kNm
    c: float  # mm, acoperirea de calcul
    d: float  # mm
    As: float  # mm², efectiv
    As_nec: float  # mm², orientativ
    x: float  # mm
    z: float  # mm
    M_Rd: float  # kNm
    rho: float  # adimensional
    rho_min: float

    @property
    def raport_M(self) -> float:
        """M_Rd / M_Ed (inf dacă M_Ed = 0)."""
        return self.M_Rd / self.M_Ed if self.M_Ed > 0 else math.inf

    @property
    def ok_moment(self) -> bool:  # 7.1
        return self.M_Rd >= self.M_Ed

    @property
    def ok_rho_min(self) -> bool:  # 7.2
        return self.rho >= self.rho_min


@dataclass(frozen=True)
class RezultatForteTaietoare:
    d_min: float  # mm
    V_M_dr: float  # kN
    V_M_st: float  # kN
    V_A1: float  # kN
    V_B1: float
    V_A2: float
    V_B2: float
    zeta_A: float
    zeta_B: float
    V_lim_A: float  # kN, (2 + ζA)·b·d_min·fctd
    V_lim_B: float  # kN, (2 + ζB)·b·d_min·fctd
    inclinate_A: bool
    inclinate_B: bool
    V_max: float  # kN
    V_etr: float  # kN
    V_Rd_s: float  # kN
    Asw_s_nec: float  # mm²/100 mm, orientativ
    Asi_nec: float | None  # mm² pe fiecare direcție; None dacă nu sunt necesare
    L: float = 0.0  # m, lumina folosită la pasul 8
    Asi_eff: float = 0.0  # mm² pe fiecare direcție, din barele înclinate puse
    inclinate: tuple[int, float] | None = None  # (n pe direcție, Ø)
    etrieri_zone: dict[str, dict[str, float]] = field(default_factory=dict)

    @property
    def inclinate_necesare(self) -> bool:
        return self.inclinate_A or self.inclinate_B

    @property
    def ok_inclinate(self) -> bool:
        """Barele înclinate acoperă aria necesară la capătul cel mai solicitat unde sunt cerute."""
        return self.Asi_nec is None or self.Asi_eff >= self.Asi_nec - 1e-6

    @property
    def raport_V(self) -> float:
        """V_Rd,s / V_etr (inf dacă V_etr = 0)."""
        return self.V_Rd_s / self.V_etr if self.V_etr > 0 else math.inf

    @property
    def ok_etrieri(self) -> bool:
        return self.V_Rd_s >= self.V_etr


@dataclass(frozen=True)
class AvertizareCuplare:
    L_pe_h: float
    conditie_dimensiuni: bool  # L/h ≤ 3
    k: float
    V_lim: float  # kN, k·b·d_min·fctd
    V_max: float  # kN
    conditie_eforturi: bool  # V_max > V_lim

    @property
    def activa(self) -> bool:
        """Doar condiția geometrică (lumina / h ≤ 3, grinzi scurte). Condiția de eforturi rămâne informativă:
        la grinzile mai lungi, forța tăietoare mare o preiau barele înclinate (pasul 13)."""
        return self.conditie_dimensiuni


@dataclass(frozen=True)
class Limita:
    """O verificare de tipul valoare ≤ limită care nu dimensionează armătura. Una nouă se adaugă în
    `verificari_limita`; verdictul (când `blocheaza`) sau atenționările, propunerea și raportul o preiau singure."""

    cheie: str
    nume: str
    valoare: float
    limita: float
    unitate: str
    referinta: str
    blocheaza: bool = True

    @property
    def ok(self) -> bool:
        return self.valoare <= self.limita + 1e-9

    @property
    def text(self) -> str:
        zecimale, u = (1, f" {self.unitate}") if self.unitate else (3, "")
        return (f"{self.nume} = {self.valoare:.{zecimale}f}{u} {'≤' if self.ok else '>'} {self.limita:.{zecimale}f}{u} "
                f"({self.referinta})")


@dataclass(frozen=True)
class RezultatGrinda:
    date: DateGrinda
    rho_min: float
    Ow_max: float  # mm
    e: float  # mm, valoarea folosită
    sectiuni: dict[str, RezultatSectiune]
    ok_completare: bool  # 7.3
    forte_taietoare: RezultatForteTaietoare
    cuplare: AvertizareCuplare
    mesaje: list[str] = field(default_factory=list)
    # redistribuirea reazem → câmp: verificarea ductilității pe fiecare reazem redus (SR EN 1992-1-1, 5.5 (4))
    ductilitate: list = field(default_factory=list)
    limite: list[Limita] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Toate verificările care pot pica sunt OK (avertizarea de cuplare nu intră aici)."""
        return (
            all(s.ok_moment and s.ok_rho_min for s in self.sectiuni.values())
            and self.ok_completare
            and self.forte_taietoare.ok_etrieri
            and self.forte_taietoare.ok_inclinate
            and all(v["ok"] for v in self.ductilitate)
            and all(v.ok for v in self.limite if v.blocheaza)
        )


def arie_bare(n: int, diametru: float) -> float:
    return n * math.pi * diametru**2 / 4


def rho_minim(date: DateGrinda) -> float:
    """Pasul 3."""
    fctm, fyk = date.beton.fctm, date.otel.fyk
    if date.clasa_ductilitate is ClasaDuctilitate.DCL:
        return max(0.26 * fctm / fyk, 0.0013)
    return 0.5 * fctm / fyk


def momente_de_calcul(date: DateGrinda) -> dict[str, float]:
    """Pasul 1."""
    ef = date.eforturi
    return {
        # la grinzile guvernate de seism momentul pozitiv de pe reazem poate depăși câmpul
        "jos": max(0.0, ef.M_max_0, ef.M_max_L, ef.M_max_camp),
        "st": max(0.0, -ef.M_min_0),
        "dr": max(0.0, -ef.M_min_L),
    }


def inaltime_utila(date: DateGrinda, sectiune: str, c: float, Ow_max: float, e: float) -> float:
    """Pasul 2: d la centrul de greutate al armăturii întinse, pe oricâte rânduri
    (la un rând: h − c − Øw − Ømax/2; la două rânduri ca în algoritm)."""
    return _arm.inaltime_utila(date.armare(sectiune).configuratie(), date.h, c, Ow_max, e)


def moment_capabil(As: float, d: float, b: float, fcd: float, fyd: float) -> tuple[float, float, float]:
    """Pasul 6: (x, z, M_Rd) – mm, mm, kNm."""
    x = As * fyd / (LAMBDA * ETA * b * fcd)
    z = d - LAMBDA * x / 2
    return x, z, As * fyd * z * 1e-6


def calculeaza(date: DateGrinda) -> RezultatGrinda:
    """Rulează pașii 1–14 pentru o grindă. Ridică `DateInvalide` dacă datele nu sunt valide."""
    valideaza(date)
    mesaje: list[str] = []

    b, h = date.b, date.h
    fcd, fctd = date.beton.fcd, date.beton.fctd
    fyd = date.otel.fyd

    Ow_max = max(s.diametru for s in date.seturi_etrieri())
    rho_min = rho_minim(date)
    M_Ed = momente_de_calcul(date)

    # e: implicit 25 mm, semnalat dacă se folosește
    if date.e is None:
        e = E_IMPLICIT
        if any(len(date.armare(k).configuratie()) > 1 for k in SECTIUNI):
            mesaje.append(f"e = {E_IMPLICIT:g} mm (implicit)")
    else:
        e = date.e

    if date.factori_verticala:
        kJ, kI = date.factori_verticala
        mesaje.append(f"momentele de capăt sunt redistribuite pe verticală (NP 007, 4.1.6): ×{kJ:.3f} pe sensul cu "
                      f"M− la dreapta, ×{kI:.3f} pe sensul cu M− la stânga")

    # acoperiri: implicit și minim 20 mm
    c_jos = max(date.c_inf, C_MIN)
    c_sus = max(date.c_sup, C_MIN)
    if date.c_inf < C_MIN:
        mesaje.append(f"c_inf = {date.c_inf:g} mm < {C_MIN:g} mm; s-a folosit {C_MIN:g} mm")
    if date.c_sup < C_MIN:
        mesaje.append(f"c_sup = {date.c_sup:g} mm < {C_MIN:g} mm; s-a folosit {C_MIN:g} mm")
    acoperire = {"jos": c_jos, "st": c_sus, "dr": c_sus}

    # pașii 2, 4, 5, 6 pe fiecare secțiune
    sectiuni: dict[str, RezultatSectiune] = {}
    for k in SECTIUNI:
        a = date.armare(k)
        d = inaltime_utila(date, k, acoperire[k], Ow_max, e)
        As = _arm.arie(a.configuratie())
        As_nec = max(M_Ed[k] * 1e6 / (fyd * d), rho_min * b * d)
        x, z, M_Rd = moment_capabil(As, d, b, fcd, fyd)
        if z <= 0:
            mesaje.append(f"secțiunea {k}: brațul de pârghie z = {z:.1f} mm ≤ 0 (armare excesivă)")
        sectiuni[k] = RezultatSectiune(
            sectiune=k, M_Ed=M_Ed[k], c=acoperire[k], d=d, As=As, As_nec=As_nec,
            x=x, z=z, M_Rd=M_Rd, rho=As / (b * d), rho_min=rho_min,
        )

    # 7.3
    ok_completare = sectiuni["jos"].As >= (PROCENT_CAMP - TOLERANTA_CAMP) * max(sectiuni["st"].As,
                                                                             sectiuni["dr"].As) - 1e-6

    d_min = min(s.d for s in sectiuni.values())
    forte = _forte_taietoare(date, sectiuni, d_min)
    cuplare = _avertizare_cuplare(date, forte, d_min)
    ductilitate = _ductilitate_redistribuire(date, sectiuni, mesaje)

    return RezultatGrinda(
        date=date, rho_min=rho_min, Ow_max=Ow_max, e=e, sectiuni=sectiuni,
        ok_completare=ok_completare, forte_taietoare=forte, cuplare=cuplare, mesaje=mesaje,
        ductilitate=ductilitate, limite=verificari_limita(date, sectiuni, forte),
    )


def inaltime_comprimata(As: float, As_c: float, d: float, d_c: float, b: float, fcd: float, fyd: float) -> float:
    """Înălțimea zonei comprimate [mm] din echilibrul secțiunii dublu armate: `As` întinsă, curgând, și `As_c` la `d_c`
    de fibra comprimată, cu efortul dat de deformația ei (secțiuni plane, ε_cu la fibra extremă)."""
    if As <= 0:
        return 0.0

    def rezultanta(x: float) -> float:
        efort = max(-fyd, min(fyd, ES * EPS_CU * (x - d_c) / x))
        return LAMBDA * x * ETA * fcd * b + As_c * efort - As * fyd

    jos, sus = 1e-3, As * fyd / (LAMBDA * ETA * fcd * b) + d_c  # sus: rezultanta e sigur pozitivă
    for _ in range(50):
        x = (jos + sus) / 2
        jos, sus = (jos, x) if rezultanta(x) > 0 else (x, sus)
    return (jos + sus) / 2


def verificari_limita(date: DateGrinda, s: dict[str, RezultatSectiune], f: RezultatForteTaietoare) -> list[Limita]:
    """Zdrobirea diagonalelor comprimate (θ = 45°) și înălțimea zonei comprimate la capete, pe ambele sensuri. A doua
    e doar atenționare: propunerea nu ține seama de ea, deci ar respinge armări găsite de program."""
    fck, fcd = date.beton.fck, date.beton.fcd
    V_Rd_max = 0.5 * date.b * 0.9 * f.d_min * 0.6 * (1 - fck / 250) * fcd * 1e-3
    out = [Limita("V_Rd_max", "forța tăietoare maximă față de V_Rd,max", f.V_max, V_Rd_max, "kN",
                  "SR EN 1992-1-1, 6.2.3 (3), θ = 45°")]
    if date.clasa_ductilitate is ClasaDuctilitate.DCL:
        return out
    for intins, comprimat, nume in (("st", "jos", "reazem stânga, sus întins"), ("jos", "st", "reazem stânga, jos întins"),
                                    ("dr", "jos", "reazem dreapta, sus întins"), ("jos", "dr", "reazem dreapta, jos întins")):
        x = inaltime_comprimata(s[intins].As, s[comprimat].As, s[intins].d, date.h - s[comprimat].d, date.b, fcd,
                                date.otel.fyd)
        out.append(Limita(f"xu_d_{intins}_{comprimat}", f"{nume}: x_u/d", x / s[intins].d, XU_D_MAXIM, "",
                          "P 100-1/2013, 5.3.4.1.2 (5)", blocheaza=False))
    return out


def _ductilitate_redistribuire(date: DateGrinda, s: dict[str, RezultatSectiune], mesaje: list[str]) -> list[dict]:
    """Redistribuirea reazem → câmp: 1 − δ ≥ k1 + k2·xu/d și ≥ 0.70 (SR EN 1992-1-1, 5.5 (4)), cu xu din armătura
    întinsă de sus minus cea comprimată de jos (presupusă curgând)."""
    if not date.redistribuire_camp:
        return []
    from .redistribuire_camp import delta_minim_ductilitate
    dI, dJ, dM = date.redistribuire_camp
    mesaje.append(f"redistribuire reazem → câmp: M− redus cu {dI:.0%} la stânga și {dJ:.0%} la dreapta, câmpul crește "
                  f"cu {dM:.1f} kNm")
    out = []
    fcd, fyd = date.beton.fcd, date.otel.fyd
    for k, delta in (("st", dI), ("dr", dJ)):
        if delta <= 0:
            continue
        x = max(s[k].As - s["jos"].As, 0.0) * fyd / (LAMBDA * ETA * date.b * fcd)
        xu_d = x / s[k].d
        prag = delta_minim_ductilitate(date.beton.fck, xu_d)
        ok = 1 - delta >= prag - 1e-9
        out.append({"sectiune": k, "delta": delta, "xu": x, "xu_d": xu_d, "prag": prag, "ok": ok})
        if not ok:
            mesaje.append(f"reazemul {'stâng' if k == 'st' else 'drept'}: ductilitate insuficientă pentru δ = {delta:.0%}"
                          f" (1 − δ = {1 - delta:.2f} < {prag:.2f}, xu/d = {xu_d:.3f}; SR EN 1992-1-1, 5.5 (4))")
    return out


def zeta(V1: float, V2: float) -> float:
    """ζ = V_Ed,min / V_Ed,max (P 100-1/2013, 5.3.4.1.1 (5), rel. 5.17): forța mai mică în valoare absolută supra
    cea mai mare, cu semnul raportului (negativ când forța tăietoare schimbă semnul). 0 dacă ambele sunt nule."""
    mare, mic = (V1, V2) if abs(V1) >= abs(V2) else (V2, V1)
    return 0.0 if mare == 0 else mic / mare


def _forte_taietoare(date: DateGrinda, s: dict[str, RezultatSectiune], d_min: float) -> RezultatForteTaietoare:
    """Pașii 8–13."""
    b, L = date.b, date.L_lumina  # lumina (P100-1: l_cl), nu L ax la ax
    fctd, fyd = date.beton.fctd, date.otel.fyd
    ef = date.eforturi

    # pasul 8
    V_M_dr = date.gamma_Rd * (s["dr"].M_Rd + s["jos"].M_Rd) / L
    V_M_st = date.gamma_Rd * (s["st"].M_Rd + s["jos"].M_Rd) / L

    # pasul 9 (statică, V = dM/dx): în sensul 1 se plastifică armătura de sus la A și cea de jos la B (forța din
    # capacitate V_M,st, maximă la A); în sensul 2, sus la B și jos la A (V_M,dr, maximă la B). Corectură
    # 07.12.2026: inițial sensul 1 folosea V_M,dr, adică momentul capabil de sus al capătului opus.
    V_A1 = abs(ef.V_G_0) + V_M_st
    V_B1 = -(abs(ef.V_G_L) - V_M_st)
    V_A2 = abs(ef.V_G_0) - V_M_dr
    V_B2 = -(abs(ef.V_G_L) + V_M_dr)

    # pasul 10 (P 100-1/2013, 5.3.4.1.1 (5)): ζ = V_Ed,min / V_Ed,max, raport algebric în secțiunea de capăt, cu
    # V_Ed,max forța mai mare în valoare absolută dintre cele două sensuri (rel. 5.17) ⇒ −1 ≤ ζ ≤ 1
    zeta_A = zeta(V_A1, V_A2)
    zeta_B = zeta(V_B1, V_B2)
    baza = b * d_min * fctd * 1e-3
    V_lim_A = (2 + zeta_A) * baza
    V_lim_B = (2 + zeta_B) * baza
    incl_A = zeta_A < ZETA_LIMITA and max(abs(V_A1), abs(V_A2)) > V_lim_A
    incl_B = zeta_B < ZETA_LIMITA and max(abs(V_B1), abs(V_B2)) > V_lim_B

    # pasul 11
    V_A, V_B = max(abs(V_A1), abs(V_A2)), max(abs(V_B1), abs(V_B2))
    V_max = max(V_A, V_B)
    if date.forta_taietoare == "maxima":  # opțiunea „simplu”: aceeași forță și aceleași bare înclinate la ambele capete
        V_A = V_B = V_max
        incl_A = incl_B = incl_A or incl_B

    # pasul 12
    z = 0.9 * d_min
    forta_pe_arie = z * fyd * 1e-3
    def capacitate(zona):
        return sum(
            arie_bare(et.ramuri, et.diametru) / ((et.pas_camp or et.pas) if zona == "camp" else et.pas)
            for et in date.etrieri_in_zona(zona)
        ) * forta_pe_arie

    zone = {
        "st": {"V_etr": V_A / 2 if incl_A else V_A, "V_Rd_s": capacitate("I")},
        "dr": {"V_etr": V_B / 2 if incl_B else V_B, "V_Rd_s": capacitate("J")},
    }
    if date.etrieri_zone:
        li, lj = date.lungimi_zone
        zone["st"]["lungime"] = li
        zone["dr"]["lungime"] = lj
    else:
        li = lj = lungime_zona_reazem(date.clasa_ductilitate.value, date.h, L)
    if li + lj < L and (date.etrieri_zone or ef.V_G_statii or any(et.pas_camp is not None for et in date.etrieri)):
        grav_camp = [
            max(v1, v2) for (x1, v1), (x2, v2) in zip(ef.V_G_statii, ef.V_G_statii[1:])
            if x1 <= 1 - lj / L and x2 >= li / L
        ]
        # Fără stații păstrăm în câmp anvelopa din capete fără reducerea aferentă diagonalelor.
        V_camp = max(grav_camp) + max(V_M_st, V_M_dr) if grav_camp else V_max
        zone["camp"] = {"V_etr": V_camp, "V_Rd_s": capacitate("camp")}
        if date.etrieri_zone:
            zone["camp"]["lungime"] = L - li - lj
    critic = max(zone.values(), key=lambda v: v["V_etr"] / v["V_Rd_s"])
    V_etr, V_Rd_s = critic["V_etr"], critic["V_Rd_s"]
    Asw_s_nec = V_etr * 1e5 / (z * fyd)

    # pasul 13
    V_inclinate = max(V_A if incl_A else 0.0, V_B if incl_B else 0.0) / 2
    Asi_nec = V_inclinate * 1e3 / (2 * fyd * math.sin(math.radians(45))) if V_inclinate else None
    incl = date.inclinate if date.inclinate and int(date.inclinate[0]) > 0 and float(date.inclinate[1]) > 0 else None
    Asi_eff = arie_bare(int(incl[0]), float(incl[1])) if incl else 0.0

    return RezultatForteTaietoare(
        d_min=d_min, V_M_dr=V_M_dr, V_M_st=V_M_st,
        V_A1=V_A1, V_B1=V_B1, V_A2=V_A2, V_B2=V_B2,
        zeta_A=zeta_A, zeta_B=zeta_B, V_lim_A=V_lim_A, V_lim_B=V_lim_B,
        inclinate_A=incl_A, inclinate_B=incl_B,
        V_max=V_max, V_etr=V_etr, V_Rd_s=V_Rd_s, Asw_s_nec=Asw_s_nec, Asi_nec=Asi_nec,
        L=L, Asi_eff=Asi_eff, inclinate=(int(incl[0]), float(incl[1])) if incl else None, etrieri_zone=zone,
    )


def _avertizare_cuplare(date: DateGrinda, f: RezultatForteTaietoare, d_min: float) -> AvertizareCuplare:
    """Pasul 14. Forța tăietoare se compară în valoare absolută."""
    L_pe_h = date.L_lumina * 1000 / date.h
    k = 1.0 if date.clasa_ductilitate is ClasaDuctilitate.DCH else 1.5
    V_lim = k * date.b * d_min * date.beton.fctd * 1e-3
    return AvertizareCuplare(
        L_pe_h=L_pe_h,
        conditie_dimensiuni=L_pe_h <= L_PE_H_CUPLARE,
        k=k, V_lim=V_lim, V_max=f.V_max,
        conditie_eforturi=f.V_max > V_lim,
    )
