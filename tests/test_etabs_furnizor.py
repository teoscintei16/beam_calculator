"""Furnizorul de input ETABS, testat pe un SapModel simulat (fără ETABS)."""

import pytest

from beam_calculator import ArmareSectiune, ClasaDuctilitate, DateInvalide, SetEtrieri, calculeaza
from beam_calculator.etabs import DateManuale, EtabsError, SetariEtabs, citeste_grinda, date_grinda
from tests.etabs_simulat import Model, SapSimulat


def manual(**modificari) -> DateManuale:
    date = dict(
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

    def test_geometrie_si_materiale(self, rez):
        _, d = rez
        assert (d.nume, d.sectiune) == ("125", "G40x65")
        assert d.b == pytest.approx(400) and d.h == pytest.approx(650)
        assert d.L == pytest.approx(4.95)
        assert d.clasa_beton == "C35/45" and d.fck == pytest.approx(35)
        assert d.fyk == pytest.approx(500)
        assert d.clasa_ductilitate is ClasaDuctilitate.DCH
        assert d.acoperire_sus_cg == pytest.approx(45)
        assert d.avertizari == []

    def test_eforturi_la_capete_si_in_camp(self, rez):
        _, d = rez
        e = d.eforturi
        assert (e.M_max_0, e.M_min_0, e.V_G_0) == (321.44, -568.27, -100.51)
        assert (e.M_max_L, e.M_min_L, e.V_G_L) == (462.50, -421.88, 33.34)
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
        assert r.forte_taietoare.V_A1 == pytest.approx(328.1, abs=0.06)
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


def test_fck_nestandard():
    _, d = citeste(fck=33000.0, material="BETON33")
    assert d.clasa_beton is None
    with pytest.raises(DateInvalide, match="clasa betonului"):
        date_grinda(d, manual(clasa_ductilitate=ClasaDuctilitate.DCH))
    assert date_grinda(d, manual(clasa_beton="C30/37")).beton.clasa == "C30/37"


def test_nume_material_contrazice_fck():
    _, d = citeste(material="C30/37", fck=35000.0)
    assert d.clasa_beton == "C35/45"
    assert any("C30/37" in a for a in d.avertizari)


def test_combinatie_lipsa():
    sap = SapSimulat()
    with pytest.raises(EtabsError, match="ENVE_X"):
        citeste_grinda(sap, "B12", "Story3", SetariEtabs(combinatie_seismica="ENVE_X"))
    assert sap.unitati == 3


def test_combinatie_seismica_care_nu_e_infasuratoare():
    _, d = citeste(combinatii={"ENVE": 0, "GS": 0})
    assert any("Envelope" in a for a in d.avertizari)


def test_armatura_necitita_foloseste_B500():
    _, d = citeste(armatura=None)
    assert d.fyk is None
    assert any("B500" in a for a in d.avertizari)
    assert date_grinda(d, manual()).otel.fyd == 435


def test_L_manual_are_prioritate():
    _, d = citeste()
    assert date_grinda(d, manual(L=4.2)).L == 4.2
