"""Etalon calculat de mână, pașii 1–14 din Algoritm_grinzi_simple.md, pe o grindă fictivă de tipul celor din P–E2
(grindă scurtă lângă perete, 400 × 650, C35/45, DCH). Toate valorile așteptate sunt scrise ca formule cu numere,
fără funcțiile programului, ca o greșeală din nucleu să nu se poată „autoverifica”.

Date: b = 400, h = 650, L₀ = 2.80 m, c = 30 mm până la fața etrierului, e = 28 mm între rânduri,
fcd = 35/1.5, fctd = 2.2/1.5, fyd = 435, γRd = 1.2, etrieri 3 seturi Ø8/100 (6 ramuri),
sus I 4Ø22 + 3Ø16 (2 rânduri), sus J 4Ø22 + 2Ø16 (2 rânduri), jos 4Ø22,
M_min,0 = −485, M_min,L = −247, M_max,câmp = 358 kNm, V_G(0) = 93, V_G(L) = −21 kN.
"""

from math import pi, sin, radians

import pytest

from beam_calculator.calcul import calculeaza
from beam_calculator.date_intrare import DateInvalide
from beam_calculator.proiect import date_grinda, intrari_implicite

MAT = {"beton": "C35/45", "fyk": 500.0, "fyd": 435.0, "gamma_Rd": 1.2, "c_inf": 30.0, "c_sup": 30.0, "e": 28.0}
b, h, L0 = 400.0, 650.0, 2.80
fcd, fctd, fyd, gRd = 35 / 1.5, 2.2 / 1.5, 435.0, 1.2
c, Ow, e = 30.0, 8.0, 28.0
A22, A16, A8 = pi * 22 ** 2 / 4, pi * 16 ** 2 / 4, pi * 8 ** 2 / 4


def _intrari(**schimbari):
    x = intrari_implicite()
    x.update(b=b, h=h, L=L0, dc="DCH", etrieri=[[8, 100, 2]] * 3,
             armare={"st": [4, 22, 3, 16, 2], "dr": [4, 22, 2, 16, 2], "jos": [4, 22, 0, 0, 1]})
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -485.0, "V_G": 93.0},
                     "camp": {"M_max": 358.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -247.0, "V_G": -21.0}}
    x.update(schimbari)
    return x


@pytest.fixture(scope="module")
def r():
    return calculeaza(date_grinda(_intrari(), MAT, "FA"))


# ---- pașii 2–6, manual


def _sectiune_doua_randuri(n1, A1, d1, n2, A2, d2):
    """d până la centrul de greutate: rândul 1 la Ø1/2, rândul 2 la Ø1 + e + Ø2/2 de la fața barelor exterioare."""
    As = n1 * A1 + n2 * A2
    y = (n1 * A1 * d1 / 2 + n2 * A2 * (d1 + e + d2 / 2)) / As
    return As, h - c - Ow - y


As_st, d_st = _sectiune_doua_randuri(4, A22, 22, 3, A16, 16)
As_dr, d_dr = _sectiune_doua_randuri(4, A22, 22, 2, A16, 16)
As_jos, d_jos = 4 * A22, h - c - Ow - 22 / 2


def _MRd(As, d):
    x = As * fyd / (0.8 * b * fcd)
    return x, d - 0.4 * x, As * fyd * (d - 0.4 * x) / 1e6


def test_pasul_1_momentele_de_calcul(r):
    assert r.sectiuni["st"].M_Ed == 485.0 and r.sectiuni["dr"].M_Ed == 247.0 and r.sectiuni["jos"].M_Ed == 358.0


def test_pasul_2_inaltimea_utila(r):
    assert d_jos == 601.0
    assert r.sectiuni["jos"].d == pytest.approx(601.0, abs=1e-9)
    assert r.sectiuni["st"].d == pytest.approx(d_st, abs=1e-9) == pytest.approx(587.651, abs=1e-3)
    assert r.sectiuni["dr"].d == pytest.approx(d_dr, abs=1e-9) == pytest.approx(591.170, abs=1e-3)


def test_pasul_3_rho_min(r):
    assert r.rho_min == pytest.approx(0.5 * 3.2 / 500)


@pytest.mark.parametrize("k,As,d", [("st", As_st, d_st), ("dr", As_dr, d_dr), ("jos", As_jos, d_jos)])
def test_pasii_4_6_moment_capabil(r, k, As, d):
    x, z, M = _MRd(As, d)
    s = r.sectiuni[k]
    assert (s.As, s.x, s.z, s.M_Rd) == pytest.approx((As, x, z, M), rel=1e-12)
    assert s.rho == pytest.approx(As / (b * d))


def test_valorile_capabile_numerice(r):
    """Același calcul, cu rezultatele rotunjite scrise explicit (control vizual pentru inginer)."""
    assert r.sectiuni["st"].M_Rd == pytest.approx(497.16, abs=0.01)
    assert r.sectiuni["dr"].M_Rd == pytest.approx(456.96, abs=0.01)
    assert r.sectiuni["jos"].M_Rd == pytest.approx(374.08, abs=0.01)


def test_pasul_7_completare_in_camp(r):
    assert r.ok_completare == (As_jos >= 0.48 * max(As_st, As_dr))


# ---- pașii 8–14, după specificație (pasul 9 – vezi testul de statică de mai jos)

MRd = {k: _MRd(*v)[2] for k, v in {"st": (As_st, d_st), "dr": (As_dr, d_dr), "jos": (As_jos, d_jos)}.items()}
V_M_dr = gRd * (MRd["dr"] + MRd["jos"]) / L0
V_M_st = gRd * (MRd["st"] + MRd["jos"]) / L0
d_min = min(d_st, d_dr, d_jos)


def test_pasul_8_forte_din_capacitate(r):
    f = r.forte_taietoare
    assert (f.V_M_dr, f.V_M_st) == pytest.approx((V_M_dr, V_M_st), rel=1e-12)
    assert (f.V_M_dr, f.V_M_st) == pytest.approx((356.16, 373.39), abs=0.01)


def test_pasii_9_11_conform_specificatiei(r):
    f = r.forte_taietoare
    VA1, VA2 = 93 + V_M_st, 93 - V_M_dr  # sensul 1: sus la A + jos la B; sensul 2: sus la B + jos la A
    VB1, VB2 = -(21 - V_M_st), -(21 + V_M_dr)
    assert (f.V_A1, f.V_A2, f.V_B1, f.V_B2) == pytest.approx((VA1, VA2, VB1, VB2), rel=1e-12)
    zA = VA2 / VA1 if abs(VA1) >= abs(VA2) else VA1 / VA2
    zB = VB1 / VB2 if abs(VB2) >= abs(VB1) else VB2 / VB1
    baza = b * d_min * fctd / 1000
    assert (f.zeta_A, f.zeta_B) == pytest.approx((zA, zB), rel=1e-12)
    assert (f.V_lim_A, f.V_lim_B) == pytest.approx(((2 + zA) * baza, (2 + zB) * baza), rel=1e-12)
    assert f.inclinate_A == (zA < -0.5 and max(abs(VA1), abs(VA2)) > (2 + zA) * baza)
    assert f.inclinate_B == (zB < -0.5 and max(abs(VB1), abs(VB2)) > (2 + zB) * baza)
    assert f.V_max == pytest.approx(max(abs(VA1), abs(VA2), abs(VB1), abs(VB2)))


def test_pasul_12_etrierii(r):
    f = r.forte_taietoare
    VRd = 6 * A8 / 100 * 0.9 * d_min * fyd / 1000
    assert f.V_Rd_s == pytest.approx(VRd, rel=1e-12) == pytest.approx(693.86, abs=0.01)
    assert f.ok_etrieri == (VRd >= f.V_etr)


def test_pasul_13_bare_inclinate_cand_sunt_cerute():
    """Grindă scurtă (L₀ = 1.55 m) de tipul celor dintre perete și stâlp: forța își schimbă semnul, ζ < −0.5."""
    x = _intrari(L=1.55, armare={"st": [4, 20, 3, 20, 2], "dr": [4, 22, 3, 14, 2], "jos": [4, 16, 3, 16, 2]},
                 etrieri=[[10, 100, 2]] * 2)
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -221.0, "V_G": 52.0},
                     "camp": {"M_max": 328.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -462.0, "V_G": -90.0}}
    f = calculeaza(date_grinda(x, MAT, "FS")).forte_taietoare
    assert f.inclinate_necesare
    V_incl = max(max(abs(f.V_A1), abs(f.V_A2)) if f.inclinate_A else 0,
                 max(abs(f.V_B1), abs(f.V_B2)) if f.inclinate_B else 0) / 2
    assert f.Asi_nec == pytest.approx(V_incl * 1000 / (2 * fyd * sin(radians(45))), rel=1e-12)
    # etrierii preiau jumătate la capătul cu bare înclinate
    assert f.V_etr == pytest.approx(max(v["V_etr"] for v in f.etrieri_zone.values()))


def test_pasul_14_cuplare(r):
    assert r.cuplare.L_pe_h == pytest.approx(2800 / 650)
    assert not r.cuplare.activa
    scurta = calculeaza(date_grinda(_intrari(L=1.90), MAT, "FC"))
    assert scurta.cuplare.activa  # 1900 / 650 = 2.92 ≤ 3


# ---- statica pasului 9 (P 100-1/2013, 5.3.4.1.1), decisă de proiectant pe 07.12.2026


def test_pasul_9_statica_forta_maxima_la_capat(r):
    f = r.forte_taietoare
    V_A_max = 93 + gRd * (MRd["st"] + MRd["jos"]) / L0  # sus plastificat la A, jos la B
    V_B_max = 21 + gRd * (MRd["dr"] + MRd["jos"]) / L0  # sus plastificat la B, jos la A
    assert max(abs(f.V_A1), abs(f.V_A2)) == pytest.approx(V_A_max)
    assert max(abs(f.V_B1), abs(f.V_B2)) == pytest.approx(V_B_max)


# ---- opțiunea „forța tăietoare maximă la ambele capete” (materiale: forta_taietoare = "maxima")


def test_forta_maxima_la_ambele_capete(r):
    x = _intrari()
    m = calculeaza(date_grinda(x, {**MAT, "forta_taietoare": "maxima"}, "FM")).forte_taietoare
    f = r.forte_taietoare
    V_max = max(93 + V_M_st, 21 + V_M_dr)  # capătul cel mai solicitat, din statică
    assert m.V_max == pytest.approx(V_max) == f.V_max
    # grinda etalon cere bare înclinate doar la B; cu „maxima”, la ambele capete, deci etrierii preiau V_max / 2
    assert (f.inclinate_A, f.inclinate_B) == (False, True) and m.inclinate_A and m.inclinate_B
    assert m.etrieri_zone["st"]["V_etr"] == m.etrieri_zone["dr"]["V_etr"] == pytest.approx(V_max / 2)
    # pe capete, fiecare capăt are forța lui
    assert f.etrieri_zone["st"]["V_etr"] == pytest.approx(93 + V_M_st)
    assert f.etrieri_zone["dr"]["V_etr"] == pytest.approx((21 + V_M_dr) / 2)
    # pașii 9–10 (V pe sensuri, ζ) rămân aceiași: opțiunea schimbă doar forța de dimensionare a capetelor
    assert (m.V_A1, m.V_A2, m.V_B1, m.V_B2, m.zeta_A, m.zeta_B) == (f.V_A1, f.V_A2, f.V_B1, f.V_B2, f.zeta_A, f.zeta_B)


def test_forta_maxima_pune_barele_inclinate_la_ambele_capete():
    x = _intrari(L=1.55, armare={"st": [4, 20, 3, 20, 2], "dr": [4, 22, 3, 14, 2], "jos": [4, 16, 3, 16, 2]},
                 etrieri=[[10, 100, 2]] * 2)
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -221.0, "V_G": 52.0},
                     "camp": {"M_max": 328.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -462.0, "V_G": -250.0}}  # la B forța nu-și schimbă semnul
    f = calculeaza(date_grinda(x, MAT, "FS")).forte_taietoare
    m = calculeaza(date_grinda(x, {**MAT, "forta_taietoare": "maxima"}, "FS")).forte_taietoare
    assert (f.inclinate_A, f.inclinate_B) == (True, False)  # pe capete: barele înclinate doar la A (ζ_B > −0.5)
    assert m.inclinate_A and m.inclinate_B
    assert m.etrieri_zone["st"]["V_etr"] == m.etrieri_zone["dr"]["V_etr"] == pytest.approx(f.V_max / 2)
    assert f.etrieri_zone["dr"]["V_etr"] == pytest.approx(max(abs(f.V_B1), abs(f.V_B2)))  # fără înclinate la B
    assert m.Asi_nec == pytest.approx(f.V_max / 2 * 1000 / (2 * fyd * sin(radians(45))))


def test_varianta_necunoscuta_a_fortei_taietoare_e_respinsa():
    with pytest.raises(DateInvalide, match="forța tăietoare"):
        calculeaza(date_grinda(_intrari(), {**MAT, "forta_taietoare": "medie"}, "FX"))
