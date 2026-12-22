"""Furnizorul de input ETABS, testat pe un SapModel simulat (fără ETABS)."""

import pytest

from beam_calculator import ArmareSectiune, ClasaDuctilitate, DateInvalide, Otel, SetEtrieri, calculeaza
from beam_calculator.etabs import DateManuale, EtabsError, SetariEtabs, citeste_grinda, date_grinda
from tests.etabs_simulat import Model, SapSimulat


def manual(**modificari) -> DateManuale:
    date = dict(
        clasa_beton="C35/45", otel=Otel(fyk=500, fyd=435),
        armare_jos=ArmareSectiune(4, 20, 2, 20),
        armare_st=ArmareSectiune(4, 25, 2, 16),
        armare_dr=ArmareSectiune(4, 25),
        etrieri=(SetEtrieri(8, 100, 2), SetEtrieri(8, 150, 2)),
        gamma_Rd=1.2, c_inf=25, c_sup=25,
    )
    date.update(modificari)
    return DateManuale(**date)


def citeste(**model):
    sap = SapSimulat(Model(**model))
    return sap, citeste_grinda(sap, "B12", "Story3")


class TestGrindaE8:
    @pytest.fixture(scope="class")
    def rez(self):
        return citeste()

    def test_geometrie(self, rez):
        _, d = rez
        assert (d.nume, d.sectiune) == ("125", "G40x65")
        assert d.b == pytest.approx(400) and d.h == pytest.approx(650)
        assert d.L == pytest.approx(4.95)
        assert (d.zona_rigida_i, d.zona_rigida_j) == (0.0, 0.0)
        assert d.clasa_ductilitate is ClasaDuctilitate.DCH
        assert d.avertizari == []

    def test_eforturi_la_capete_si_in_camp(self, rez):
        _, d = rez
        e = d.eforturi
        assert (e.M_max_0, e.M_min_0, e.V_G_0) == (321.44, -568.27, -100.51)
        assert (e.M_max_L, e.M_min_L, e.V_G_L) == (462.50, -421.88, 33.34)
        assert e.M_max_camp == 150.0
        assert (d.capat_i.statie, d.capat_j.statie) == (0.0, 4.95)
        assert d.camp.statie == pytest.approx(2.475)
        assert (d.camp.M_max, d.camp.M_min, d.camp.V_G) == (150.0, -20.0, 5.0)

    def test_starea_etabs_e_restaurata(self, rez):
        sap, _ = rez
        assert sap.unitati == 3
        assert sap.selectie_combo == {"ULS": True}
        assert sap.selectie_caz == {"DEAD": True}
        assert sap.optiune_multi == 2

    def test_frameforce_cu_o_singura_combinatie_si_infasuratori(self, rez):
        sap, _ = rez
        assert sap.apeluri_frameforce == [("125", ("ENVE",), 1), ("125", ("GS",), 1)]

    def test_lant_complet_reproduce_exemplul_E8(self, rez):
        _, d = rez
        r = calculeaza(date_grinda(d, manual()))
        assert r.sectiuni["jos"].M_Rd == pytest.approx(461.7, abs=0.06)
        assert r.forte_taietoare.V_A1 == pytest.approx(349.5, abs=0.06)  # pasul 9 din statică
        assert r.forte_taietoare.V_Rd_s == pytest.approx(396.5, abs=0.06)


def test_eticheta_inexistenta():
    sap = SapSimulat()
    with pytest.raises(EtabsError, match="B99"):
        citeste_grinda(sap, "B99", "Story3")
    assert sap.unitati == 3


def test_obiect_care_nu_e_grinda():
    with pytest.raises(EtabsError, match="nu este o grindă"):
        citeste(orientare=1)


def test_sectiune_nedreptunghiulara():
    with pytest.raises(EtabsError, match="nu este dreptunghiulară"):
        citeste(tip_sectiune=35)


def test_dc_program_determined_cere_introducere_manuala():
    _, d = citeste(framing_type=0)
    assert d.clasa_ductilitate is None
    assert any("Program Determined" in a for a in d.avertizari)
    with pytest.raises(DateInvalide, match="ductilitate"):
        date_grinda(d, manual())
    assert date_grinda(d, manual(clasa_ductilitate=ClasaDuctilitate.DCM)).clasa_ductilitate is ClasaDuctilitate.DCM


def test_dc_ignorat_daca_codul_nu_e_ec2():
    _, d = citeste(cod="ACI 318-19")
    assert d.clasa_ductilitate is None


def test_combinatie_lipsa():
    sap = SapSimulat()
    with pytest.raises(EtabsError, match="ENVE_X"):
        citeste_grinda(sap, "B12", "Story3", SetariEtabs(combinatie_seismica="ENVE_X"))
    assert sap.unitati == 3


def test_combinatie_seismica_care_nu_e_infasuratoare():
    _, d = citeste(combinatii={"ENVE": 0, "GS": 0})
    assert any("Envelope" in a for a in d.avertizari)


def test_L_manual_are_prioritate():
    _, d = citeste()
    assert date_grinda(d, manual(L=4.2)).L == 4.2


def test_etabs22_fara_optiunea_multivaluedcombo():
    sap, d = citeste(multi_suportat=False)
    assert d.eforturi.M_min_0 == -568.27
    assert sap.optiune_multi == 2  # neatinsă
    assert [a[1] for a in sap.apeluri_frameforce] == [("ENVE",), ("GS",)]


def test_statii_duble_la_rupturile_de_element_nu_dau_avertizare():
    _, d = citeste(rupturi_gs={2.475: -12.0})
    assert d.camp.V_G == -12.0  # maxim în valoare absolută dintre cele două rânduri
    assert d.avertizari == []


def test_dimensiunile_vin_din_proprietati_nu_din_nume():
    _, d = citeste(sectiune="GR40X55", b=0.30, h=0.60)
    assert (d.b, d.h) == (pytest.approx(300), pytest.approx(600))


def test_materialele_vin_doar_din_datele_manuale():
    _, d = citeste()
    g = date_grinda(d, manual(clasa_beton="C30/37", otel=Otel(fyk=500, fyd=434.78)))
    assert g.beton.clasa == "C30/37" and g.otel.fyd == 434.78
    with pytest.raises(DateInvalide, match="C99"):
        date_grinda(d, manual(clasa_beton="C99/99"))


def test_zone_rigide_dau_avertizare_si_capatul_J_la_fata_reazemului():
    _, d = citeste(zone_rigide=(0.0, 0.2), enve={0.0: (1.0, -10.0), 2.4: (5.0, 1.0), 4.75: (2.0, -20.0)},
                   gs={0.0: -50.0, 2.4: 1.0, 4.75: 40.0})
    assert d.zona_rigida_j == 0.2 and d.capat_j.statie == 4.75
    assert any("zone rigide" in a and "lumina = 4.750" in a for a in d.avertizari)


def test_camp_pastreaza_randurile_etabs_pe_element():
    _, d = citeste(rupturi_gs={2.475: -12.0})
    assert [r.element for r in d.camp.randuri_grav] == ["125-2", "125-3"]
    assert [r.tip_pas for r in d.camp.randuri_seism] == ["Max", "Min"]


def test_maximul_din_camp_poate_fi_departe_de_mijloc():
    sap, d = citeste(enve={0.0: (90, -110), 1.0: (230, -20), 2.475: (100, -15), 4.95: (80, -110)},
                     gs={0.0: -45, 1.0: -16, 2.475: 5, 4.95: 25})
    assert (d.camp.statie, d.camp.M_max) == (1, 230)
    assert [a[1] for a in sap.apeluri_frameforce] == [("ENVE",), ("GS",)]
    with pytest.raises(EtabsError, match="singură combinație pentru V_G"):
        citeste_grinda(sap, "B12", "Story3", SetariEtabs("ENVE", "GS; ULS"))
    assert len(sap.apeluri_frameforce) == 2


def test_fara_statii_interioare_importul_cere_completarea_modelului():
    with pytest.raises(EtabsError, match="nu are stații interioare"):
        citeste(enve={0.0: (90, -110), 4.95: (80, -110)}, gs={0.0: -45, 4.95: 25})


def test_lista_de_combinatii_si_combinatiile_seismice():
    from beam_calculator.etabs import citire

    assert citire.lista_combinatii("1.T1_XPP; 25.T1_XPP+YNN ;") == ["1.T1_XPP", "25.T1_XPP+YNN"]
    assert citire.lista_combinatii("ENVE") == ["ENVE"]

    class _Sap:
        class RespCombo:
            combos = {"GS": (0, ["Dead"]), "X": (0, ["Dead", "EX"]), "XY": (1, ["X"]), "ENV": (1, ["X", "GS"])}

            @classmethod
            def GetNameList(cls):
                return [len(cls.combos), tuple(cls.combos), 0]

            @classmethod
            def GetCaseList(cls, n):
                t, c = cls.combos[n]
                return [len(c), tuple(t for _ in c), tuple(c), tuple(1.0 for _ in c), 0]

            @staticmethod
            def GetTypeCombo(n):
                return [1 if n == "ENV" else 0, 0]

        class LoadCases:
            @staticmethod
            def GetTypeOAPI(c):
                return [1, 0, 0]

            class StaticLinear:
                @staticmethod
                def GetLoads(c):
                    return [1, ("Load",), (c,), (1.0,), 0]

        class LoadPatterns:
            @staticmethod
            def GetLoadType(p):
                return [5 if p == "EX" else 1, 0]

    assert citire.combinatii_seismice(_Sap) == ["X", "XY"]  # „ENV” e înfășurătoare, „GS” nu are seism
