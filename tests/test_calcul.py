"""Teste pentru nucleul de calcul. Referința: exemplul E8 din algoritm, secțiunea 6."""

from dataclasses import replace

import pytest

from beam_calculator import (
    ArmareSectiune,
    Beton,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    SetEtrieri,
    calculeaza,
)


def grinda_E8(**modificari) -> DateGrinda:
    date = DateGrinda(
        nume="E8",
        eforturi=Eforturi(
            M_max_0=321.44, M_max_L=462.50, M_min_0=-568.27, M_min_L=-421.88,
            V_G_0=-100.51, V_G_L=33.34,
            M_max_camp=0.0,  # exemplul din document nu dă momentul din câmp
        ),
        b=400, h=650, L=4.95,
        beton=Beton.din_clasa("C35/45"),
        clasa_ductilitate=ClasaDuctilitate.DCH,
        gamma_Rd=1.2,
        c_inf=25, c_sup=25,
        armare_jos=ArmareSectiune(4, 20, 2, 20),
        armare_st=ArmareSectiune(4, 25, 2, 16),
        armare_dr=ArmareSectiune(4, 25),
        etrieri=(SetEtrieri(8, 100, 2), SetEtrieri(8, 150, 2)),
    )
    return replace(date, **modificari)


# toleranță absolută = jumătate din ultima zecimală afișată în algoritm (+ fcd = 23.33 rotunjit)
APROX = dict(abs=0.06)


class TestExempluE8:
    @pytest.fixture(scope="class")
    def r(self):
        return calculeaza(grinda_E8())

    @pytest.mark.parametrize(
        "k, d, As, As_nec, x, M_Rd, M_Ed",
        [
            ("jos", 607.0, 1885.0, 1751.6, 109.8, 461.7, 462.5),
            ("st", 604.5, 2365.6, 2161.1, 137.8, 565.3, 568.3),
            ("dr", 604.5, 1963.5, 1604.4, 114.4, 477.2, 421.9),
        ],
    )
    def test_sectiuni(self, r, k, d, As, As_nec, x, M_Rd, M_Ed):
        s = r.sectiuni[k]
        assert s.d == pytest.approx(d, **APROX)
        assert s.As == pytest.approx(As, **APROX)
        assert s.As_nec == pytest.approx(As_nec, **APROX)
        assert s.x == pytest.approx(x, **APROX)
        assert s.M_Rd == pytest.approx(M_Rd, **APROX)
        assert s.M_Ed == pytest.approx(M_Ed, **APROX)

    def test_verificari_incovoiere(self, r):
        jos, st, dr = (r.sectiuni[k] for k in ("jos", "st", "dr"))
        assert not jos.ok_moment and jos.raport_M == pytest.approx(0.998, abs=5e-4)
        assert not st.ok_moment and st.raport_M == pytest.approx(0.995, abs=5e-4)
        assert dr.ok_moment and dr.raport_M == pytest.approx(1.131, abs=5e-4)
        assert r.rho_min == pytest.approx(0.0032)
        assert jos.rho * 100 == pytest.approx(0.776, abs=5e-4)
        assert st.rho * 100 == pytest.approx(0.978, abs=5e-4)
        assert dr.rho * 100 == pytest.approx(0.812, abs=5e-4)
        assert all(s.ok_rho_min for s in r.sectiuni.values())
        assert r.ok_completare
        assert not r.ok  # pică 7.1 la jos și st

    def test_forte_taietoare(self, r):
        f = r.forte_taietoare
        assert f.d_min == pytest.approx(604.5)
        assert f.V_M_dr == pytest.approx(227.6, **APROX)
        assert f.V_M_st == pytest.approx(249.0, **APROX)
        # pasul 9 din statică (corectura din 07.12.2026): sensul 1 = sus plastificat la A + jos la B (V_M,st),
        # sensul 2 = sus la B + jos la A (V_M,dr). Exemplul inițial din document avea perechile inversate
        # (V_A1 = 100.51 + 227.6 = 328.1).
        assert f.V_A1 == pytest.approx(100.51 + 248.98, **APROX)  # 349.5
        assert f.V_B1 == pytest.approx(-(33.34 - 248.98), **APROX)  # 215.6
        assert f.V_A2 == pytest.approx(100.51 - 227.62, **APROX)  # -127.1
        assert f.V_B2 == pytest.approx(-(33.34 + 227.62), **APROX)  # -261.0
        assert f.zeta_A == pytest.approx(-127.11 / 349.49, abs=5e-4)
        assert f.zeta_B == pytest.approx(215.64 / -260.96, abs=5e-4)
        baza = 400 * 604.5 * 1.4667 / 1000  # b·d_min·fctd = 354.6 kN (C35/45: fctd = 2.2/1.5)
        assert f.V_lim_B == pytest.approx((2 + f.zeta_B) * baza, abs=0.1)  # 416.2 > 261.0: fără bare înclinate
        assert not f.inclinate_necesare and f.Asi_nec is None
        assert f.V_etr == pytest.approx(349.5, **APROX)
        assert f.V_Rd_s == pytest.approx(396.5, **APROX)
        assert f.raport_V == pytest.approx(396.53 / 349.49, abs=5e-4)
        assert f.ok_etrieri
        assert f.Asw_s_nec == pytest.approx(349.49e5 / (0.9 * 604.5 * 500 / 1.15), abs=0.1)  # 147.7

    def test_cuplare(self, r):
        c = r.cuplare
        assert c.L_pe_h == pytest.approx(7.6, abs=0.05)
        assert c.V_lim == pytest.approx(354.6, **APROX)
        assert not c.activa

    def test_fara_mesaje(self, r):
        assert r.mesaje == []


def test_doua_randuri_d_la_centrul_de_greutate_si_e_implicit():
    r = calculeaza(grinda_E8(armare_jos=ArmareSectiune(4, 20, 2, 20, randuri=2)))
    # y1 = 25+8+10 = 43 ; y2 = 25+8+20+25+10 = 88 ; A1:A2 = 2:1
    assert r.sectiuni["jos"].d == pytest.approx(650 - (2 * 43 + 88) / 3)
    assert r.mesaje == ["e = 25 mm (implicit)"]


def test_e_introdus_nu_e_semnalat():
    r = calculeaza(grinda_E8(armare_jos=ArmareSectiune(4, 20, 2, 20, randuri=2), e=30))
    assert r.sectiuni["jos"].d == pytest.approx(650 - (2 * 43 + 93) / 3)
    assert r.mesaje == []


def test_acoperire_sub_minim_e_ridicata_la_20():
    r = calculeaza(grinda_E8(c_inf=15))
    assert r.sectiuni["jos"].c == 20
    assert r.sectiuni["jos"].d == pytest.approx(650 - 20 - 8 - 10)
    assert any("c_inf" in m for m in r.mesaje)


def test_rho_min_DCL():
    r = calculeaza(grinda_E8(clasa_ductilitate=ClasaDuctilitate.DCL))
    assert r.rho_min == pytest.approx(max(0.26 * 3.2 / 500, 0.0013))


def test_armaturi_inclinate_la_inversare_puternica():
    # VG mic + capacitate mare → ζ aproape de -1
    r = calculeaza(grinda_E8(
        eforturi=Eforturi(300, 300, -300, -300, V_G_0=5, V_G_L=5, M_max_camp=0),
        L=2.5,
    ))
    f = r.forte_taietoare
    assert f.zeta_A < -0.5 and f.inclinate_A
    assert f.V_etr == pytest.approx(f.V_max / 2)
    assert f.Asi_nec == pytest.approx(f.V_max / 2 * 1e3 / (2 * 435 * 2**0.5 / 2))


def test_x_la_un_singur_capat_nu_reduce_forta_celuilalt_capat_sau_a_campului():
    d = grinda_E8(
        eforturi=Eforturi(300, 300, -300, -300, V_G_0=3, V_G_L=240, M_max_camp=50,
                          V_G_statii=((0, 3), (0.25, 50), (0.5, 40), (0.75, 35), (1, 240))),
        L=3.0, etrieri=(SetEtrieri(12, 100, 2, 150),),
    )
    f = calculeaza(d).forte_taietoare
    assert f.inclinate_A and not f.inclinate_B
    assert f.etrieri_zone["st"]["V_etr"] == max(abs(f.V_A1), abs(f.V_A2)) / 2
    assert f.etrieri_zone["dr"]["V_etr"] == max(abs(f.V_B1), abs(f.V_B2))
    assert f.etrieri_zone["camp"]["V_etr"] == 50 + max(f.V_M_st, f.V_M_dr)
    assert f.etrieri_zone["camp"]["V_Rd_s"] == pytest.approx(f.etrieri_zone["st"]["V_Rd_s"] * 2 / 3)


def test_armare_introdusa_care_nu_incape_pe_latime():
    with pytest.raises(DateInvalide, match="rândul 1 cere cel puțin"):
        calculeaza(grinda_E8(b=300, armare_st=ArmareSectiune(6, 28)))


def test_avertizare_cuplare_dupa_dimensiuni():
    r = calculeaza(grinda_E8(L=1.9))
    assert r.cuplare.conditie_dimensiuni and r.cuplare.activa


def test_date_invalide_raporteaza_toate_erorile():
    with pytest.raises(DateInvalide) as exc:
        calculeaza(grinda_E8(b=0, L=-1, etrieri=(), armare_dr=ArmareSectiune(0, 0)))
    erori = exc.value.erori
    assert len(erori) == 4
    assert any("b" in e for e in erori)
    assert any("etrieri" in e for e in erori)


def test_clasa_beton_necunoscuta():
    with pytest.raises(ValueError):
        Beton.din_clasa("C33/40")


def test_M_Ed_jos_guvernat_de_camp():
    ef = replace(grinda_E8().eforturi, M_max_0=-67.43, M_max_L=-54.73, M_max_camp=165.86)
    r = calculeaza(grinda_E8(eforturi=ef))
    assert r.sectiuni["jos"].M_Ed == pytest.approx(165.86)


def test_M_Ed_jos_guvernat_de_reazem_la_grinzi_seismice():
    ef = replace(grinda_E8().eforturi, M_max_camp=101.38)
    assert calculeaza(grinda_E8(eforturi=ef)).sectiuni["jos"].M_Ed == pytest.approx(462.50)


# ---------------------------------------------------------------- decizii 04.12.2026


def test_lumina_in_forta_taietoare_din_capacitate():
    r, r0 = calculeaza(grinda_E8()), calculeaza(grinda_E8(L0=4.35))
    f, f0 = r.forte_taietoare, r0.forte_taietoare
    assert f0.L == pytest.approx(4.35) and f.L == pytest.approx(4.95)
    assert f0.V_M_dr == pytest.approx(f.V_M_dr * 4.95 / 4.35)
    assert r0.cuplare.L_pe_h == pytest.approx(4350 / 650)


def test_completarea_admite_toleranta_048():
    from beam_calculator.calcul import PROCENT_CAMP, TOLERANTA_CAMP
    assert PROCENT_CAMP - TOLERANTA_CAMP == pytest.approx(0.48)
    # sus 4Ø25 = 1963 mm²; jos 0.49 · 1963 = 962 mm² (3Ø20 = 942.5 → 0.48; 2Ø20 + 1Ø16 = 829 → 0.42)
    assert calculeaza(grinda_E8(armare_st=ArmareSectiune(4, 25), armare_jos=ArmareSectiune(3, 20))).ok_completare
    assert not calculeaza(grinda_E8(armare_st=ArmareSectiune(4, 25),
                                    armare_jos=ArmareSectiune(2, 20, 1, 16))).ok_completare


def test_cuplarea_doar_geometrica():
    # forță tăietoare mare la o grindă lungă: condiția de eforturi e informativă, fără avertizare
    r = calculeaza(grinda_E8(eforturi=Eforturi(300, 300, -300, -300, V_G_0=900, V_G_L=900, M_max_camp=0)))
    assert r.cuplare.conditie_eforturi and not r.cuplare.conditie_dimensiuni and not r.cuplare.activa


def test_barele_inclinate_puse_se_verifica():
    date = grinda_E8(eforturi=Eforturi(300, 300, -300, -300, V_G_0=5, V_G_L=5, M_max_camp=0), L=2.5)
    r = calculeaza(date)
    f = r.forte_taietoare
    assert f.inclinate_necesare and not f.ok_inclinate and not r.ok
    r2 = calculeaza(replace(date, inclinate=(6, 25)))
    assert r2.forte_taietoare.Asi_eff == pytest.approx(6 * 3.14159265 * 25 ** 2 / 4)
    assert r2.forte_taietoare.ok_inclinate


def test_zeta_dupa_P100_2013():
    """ζ = V_Ed,min / V_Ed,max, cu V_Ed,max = forța mai mare în valoare absolută (rel. 5.17): −1 ≤ ζ ≤ 1."""
    from beam_calculator.calcul import zeta
    assert zeta(194.3, -282.3) == pytest.approx(-194.3 / 282.3)
    assert zeta(-282.3, 194.3) == pytest.approx(-194.3 / 282.3)  # ordinea sensurilor nu contează
    assert zeta(-300.0, 256.4) == pytest.approx(-0.8547, abs=1e-4)  # vechea formulă dădea −1.17
    assert zeta(100.0, 50.0) == pytest.approx(0.5) and zeta(0.0, 0.0) == 0.0
    f = calculeaza(grinda_E8()).forte_taietoare
    assert -1 <= f.zeta_A <= 1 and -1 <= f.zeta_B <= 1
    assert f.zeta_B == pytest.approx(f.V_B1 / f.V_B2)  # E8: |V_B2| > |V_B1|
