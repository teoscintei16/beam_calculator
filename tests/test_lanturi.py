"""Grinzi continue: lanțul manual, eforturile pe deschidere (ETABS simulat), panoul și schița."""

import os

import pytest

from beam_calculator.etabs.conexiune import EtabsError
from beam_calculator.etabs.citire import RandEfort
from beam_calculator.etabs.continuitate.continuity import ChainMember, build_chains
from beam_calculator.etabs.lanturi import (
    ModelLanturi,
    citeste_deschidere,
    detecteaza,
    in_deschidere,
    lant_care_contine,
    lant_din_bare,
)
from tests.etabs_simulat import Model, SapSimulat
from tests.test_continuitate_lanturi import Builder


def trei_deschideri():
    """Stâlpi la x = 0, 5, 11, 15; trei grinzi pe X și una perpendiculară, pe etajul S1."""
    b = Builder()
    for x in (0, 5, 11, 15):
        b.column(x, 0)
    bare = [b.beam((0, 0, 3), (5, 0, 3)), b.beam((5, 0, 3), (11, 0, 3)), b.beam((11, 0, 3), (15, 0, 3))]
    transversala = b.beam((5, 0, 3), (5, 6, 3))
    return ModelLanturi(b.finish()), bare, transversala


# ---------------------------------------------------------------- lanț manual


def test_lant_manual_egal_cu_detectia_in_orice_ordine():
    ml, bare, _ = trei_deschideri()
    auto = lant_care_contine(detecteaza(ml, "S1"), bare[1])
    manual = lant_din_bare(ml, [bare[2], bare[0], bare[1]])
    assert manual.id == auto.id == "+".join(bare)
    assert [round(d.length, 3) for d in manual.spans] == [5, 6, 4]
    assert [s.kind for s in manual.supports] == ["column"] * 4


def test_lant_manual_respinge_bare_necoliniare():
    ml, bare, transversala = trei_deschideri()
    with pytest.raises(EtabsError, match="nu formează o singură grindă continuă"):
        lant_din_bare(ml, [bare[0], transversala])


def test_lant_manual_respinge_bare_care_nu_sunt_grinzi():
    ml, _, _ = trei_deschideri()
    with pytest.raises(EtabsError, match="Nu sunt grinzi"):
        lant_din_bare(ml, ["1"])  # stâlp


def test_o_singura_bara_e_un_lant_cu_o_deschidere():
    ml, bare, _ = trei_deschideri()
    assert len(lant_din_bare(ml, [bare[1]]).spans) == 1


# ---------------------------------------------------------------- eforturi pe deschidere


def test_randurile_unei_bare_inversate_se_intorc_in_sensul_lantului():
    r = [RandEfort(0.0, "C", "Max", 10.0, 100.0, "e1", 0.0), RandEfort(4.0, "C", "Max", -20.0, 50.0, "e1", 4.0)]
    direct = in_deschidere(r, ChainMember("b", "S", False, 6.0, 10.0), s0=5.0)
    assert [x.statie for x in direct] == [1.0, 5.0] and [x.V2 for x in direct] == [10.0, -20.0]
    invers = in_deschidere(r, ChainMember("b", "S", True, 6.0, 10.0), s0=5.0)
    assert [x.statie for x in invers] == [5.0, 1.0]
    assert [x.V2 for x in invers] == [-10.0, 20.0] and [x.M3 for x in invers] == [100.0, 50.0]


def _grinda_E8(inversata: bool):
    b = Builder()
    b.column(0, 0)
    b.column(4.95, 0)
    capete = ((0, 0, 3), (4.95, 0, 3))
    nume = b.beam(*(reversed(capete) if inversata else capete))
    ml = ModelLanturi(b.finish())
    return ml, ml and build_chains(ml.model)[0], SapSimulat(Model(nume=nume))


def test_deschiderea_reproduce_citirea_grinzii_E8():
    ml, lant, sap = _grinda_E8(inversata=False)
    d = citeste_deschidere(sap, ml, lant, 1)
    e = d.eforturi
    assert (e.M_max_0, e.M_min_0, e.V_G_0) == (321.44, -568.27, -100.51)
    assert (e.M_max_L, e.M_min_L, e.V_G_L) == (462.50, -421.88, 33.34)
    assert e.M_max_camp == 150.0 and d.L == pytest.approx(4.95)
    assert (d.b, d.h) == (pytest.approx(400), pytest.approx(650))
    assert sap.unitati == 3  # restaurate
    # detecția dă zonă rigidă 0.30 m (stâlp C40x60), ETABS simulat 0 → semnalat
    assert any("Zona rigidă la începutul" in a for a in d.avertizari)


def test_bara_inversata_isi_schimba_capetele_si_semnul_lui_V():
    ml, lant, sap = _grinda_E8(inversata=True)
    assert lant.members[0].reversed
    e = citeste_deschidere(sap, ml, lant, 1).eforturi
    assert (e.M_max_0, e.M_min_0, e.V_G_0) == (462.50, -421.88, -33.34)
    assert (e.M_max_L, e.M_min_L, e.V_G_L) == (321.44, -568.27, 100.51)


def test_deschidere_inexistenta():
    ml, lant, sap = _grinda_E8(inversata=False)
    with pytest.raises(EtabsError, match="deschiderea 7"):
        citeste_deschidere(sap, ml, lant, 7)


# ---------------------------------------------------------------- panou și schiță


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_panou_selectie_manuala_si_automata(app):
    from beam_calculator.gui.panou_lant import PanouLant
    ml, bare, transversala = trei_deschideri()
    p = PanouLant()
    p.seteaza_model(ml, "S1")
    assert set(p.scena.bare) == {*bare, transversala}

    p.clic_bara(bare[0])
    p.clic_bara(bare[1])
    assert p.lant is not None and len(p.lant.spans) == 2 and p.tabel.rowCount() == 2
    p.clic_bara(transversala)
    assert p.lant is None and "nu formează" in p.lbl_info.text()
    p.clic_bara(transversala)  # al doilea clic o scoate
    assert p.lant is not None

    p.rb_auto.setChecked(True)
    p.clic_bara(bare[2])
    assert p.lant.id == "+".join(bare) and p.tabel.rowCount() == 3
    citite = []
    p.citeste_deschidere.connect(lambda lant, i: citite.append(i))
    p.tabel.selectRow(1)
    p.btn_citeste.click()
    assert citite == [2]

    p.rb_manual.setChecked(True)  # pornește din lanțul detectat
    assert p.selectie == bare


def test_export_schita_png_si_svg(app, tmp_path):
    from beam_calculator.gui.schita import exporta_schita
    ml, bare, _ = trei_deschideri()
    lanturi = detecteaza(ml, "S1")
    png = exporta_schita(ml, "S1", tmp_path / "s.png", lanturi, lant=lanturi[0])
    svg = exporta_schita(ml, "S1", tmp_path / "s.svg", lanturi, selectie=bare[:1])
    assert png.stat().st_size > 1000
    assert "<svg" in svg.read_text(encoding="utf-8")
