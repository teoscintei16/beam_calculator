"""Interfața, rulată fără ecran (QT_QPA_PLATFORM=offscreen) pe ETABS-ul simulat."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from beam_calculator import ClasaDuctilitate, calculeaza  # noqa: E402
from beam_calculator.etabs import citeste_model, grinzi_pe_etaj  # noqa: E402
from beam_calculator.gui import widgeturi as w  # noqa: E402
from beam_calculator.gui.fereastra import FereastraPrincipala  # noqa: E402
from tests.etabs_simulat import Model, SapSimulat  # noqa: E402

APROX = dict(abs=0.06)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def fereastra(app, tmp_path):
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    yield f
    f.close()


def completeaza_E8(i) -> None:
    """Materialele, armarea și etrierii din exemplul E8."""
    w.seteaza_combo(i.cb_beton, "C35/45")
    i.fyk.setValue(500)
    i.fyd.setValue(435)
    i.gamma_Rd.setValue(1.2)
    i.c_inf.setValue(25)
    i.c_sup.setValue(25)
    for k, (n1, d1, n2, d2) in {"jos": (4, 20, 2, 20), "st": (4, 25, 2, 16), "dr": (4, 25, 0, 0)}.items():
        c = i.armare[k]
        c[0].setValue(n1)
        w.seteaza_combo(c[1], d1)
        c[2].setValue(n2)
        w.seteaza_combo(c[3], d2)
    i.adauga_etrier(8, 150, 2)
    _, d, s, n = i.etrieri[0]
    w.seteaza_combo(d, 8)
    s.setValue(100)
    n.setValue(2)


def test_listari_model():
    sap = SapSimulat()
    m = citeste_model(sap)
    assert m.etaje == ["Story3", "Story2", "Story1"]
    assert m.infasuratori == ["ENVE"]
    assert grinzi_pe_etaj(sap, "Story3") == ["B2", "B10", "B12"]  # sortare naturală, fără stâlpul C1


def test_flux_complet_E8(fereastra):
    f, i = fereastra, fereastra.intrari
    f.conecteaza(SapSimulat())
    assert f.sap is not None and i.cb_etaj.currentText() == "Story3"
    # toate combinațiile la seism (alegere liberă), implicit înfășurătoarea
    assert [i.cb_seism.itemText(k) for k in range(i.cb_seism.count())] == ["ENVE", "GS", "ULS"]
    assert i.cb_seism.currentText() == "ENVE" and i.cb_grav.currentText() == "GS"
    # simulatorul nu are tabele de geometrie: schița arată eroarea, fără fereastră de dialog
    assert "Geometria nu a putut fi citită" in f.lant.lbl_info.text()
    assert [i.cb_grinda.itemText(k) for k in range(i.cb_grinda.count())] == ["B2", "B10", "B12"]
    i.cb_grinda.setCurrentText("B12")
    f.citeste()

    assert i.b.value() == 400 and i.h.value() == 650 and i.L.value() == pytest.approx(4.95)
    assert i.eforturi["J", "M_max"].value() == pytest.approx(462.50)
    assert i.clasa_ductilitate() is ClasaDuctilitate.DCH
    assert w.din_etabs(i.b) and w.din_etabs(i.eforturi["I", "M_min"])
    assert "125-2" in i.lbl_camp.text()

    completeaza_E8(i)
    g = i.date_grinda()
    assert g.clasa_ductilitate is ClasaDuctilitate.DCH
    r = calculeaza(g)
    assert r.sectiuni["jos"].M_Rd == pytest.approx(461.7, **APROX)
    assert r.forte_taietoare.V_A1 == pytest.approx(328.1, **APROX)
    assert r.forte_taietoare.V_Rd_s == pytest.approx(396.5, **APROX)

    f.calculeaza()
    html = f.rezultate.toHtml()
    assert "Încovoiere" in html and "B12 / Story3" in html


def test_editarea_scoate_marcajul_etabs(fereastra):
    fereastra.conecteaza(SapSimulat())
    fereastra.intrari.cb_grinda.setCurrentText("B12")
    fereastra.citeste()
    camp = fereastra.intrari.L
    camp.setValue(4.2)
    assert not w.din_etabs(camp)
    assert fereastra.intrari.date_grinda().L == 4.2


def test_dc_lipsa_afiseaza_eroare(fereastra):
    fereastra.conecteaza(SapSimulat(Model(framing_type=0)))
    fereastra.intrari.cb_grinda.setCurrentText("B12")
    fereastra.citeste()
    assert fereastra.intrari.clasa_ductilitate() is None
    fereastra.calculeaza()
    assert "ductilitate" in fereastra.rezultate.toPlainText()


def test_erori_de_validare_sunt_afisate(fereastra):
    i = fereastra.intrari
    w.seteaza_combo(i.cb_dc, "DCM")
    i.armare["st"][0].setValue(0)  # secțiune fără armare
    fereastra.calculeaza()
    assert "Datele nu pot fi calculate" in fereastra.rezultate.toPlainText()


def test_setarile_se_pastreaza(app, tmp_path):
    fisier = str(tmp_path / "setari.ini")
    f = FereastraPrincipala(QSettings(fisier, QSettings.Format.IniFormat))
    w.seteaza_combo(f.intrari.cb_beton, "C40/50")
    f.intrari.fyd.setValue(434.78)
    f.intrari.chk_e.setChecked(False)
    f.close()
    g = FereastraPrincipala(QSettings(fisier, QSettings.Format.IniFormat))
    assert g.intrari.cb_beton.currentText() == "C40/50"
    assert g.intrari.fyd.value() == pytest.approx(434.78)
    assert not g.intrari.chk_e.isChecked()
    g.close()
