"""Redistribuirea reazem → câmp (SR EN 1992-1-1, 5.5) și profilul Φ28."""

from dataclasses import asdict

import pytest

from beam_calculator import redistribuire_camp as rc
from beam_calculator import redistribuire_verticala as rv
from beam_calculator.calcul import calculeaza
from beam_calculator.proiect import GrindaProiect, date_deschidere, date_grinda, deschideri_manuale
from beam_calculator.propunere import Reguli, aplica, propune
from beam_calculator.propunere.reguli import PROFILE_IMPLICITE


def _grinda(M_J: float, M_I: float | None = None, camp: float = 40.0) -> GrindaProiect:
    g = GrindaProiect("B1", etaj="E3", deschideri=deschideri_manuale(1, 5.0))
    x = g.deschideri[0].intrari
    x.update(b=300.0, h=500.0, dc="DCH")
    M_I = 0.5 * M_J if M_I is None else M_I
    x["eforturi"] = {"I": {"M_max": 0.3 * M_J, "M_min": -M_I, "V_G": -60.0},
                     "camp": {"M_max": camp, "M_min": 10.0, "V_G": 0.0},
                     "J": {"M_max": 0.3 * M_J, "M_min": -M_J, "V_G": 60.0}}
    return g


@pytest.fixture(scope="module")
def M_cap() -> float:
    return rv.capacitate_maxima(_grinda(100.0))[0]["dr"]


def test_momentele_dupa_redistribuire():
    x = {"redistribuire_camp": {"I": 0.05, "J": 0.05, "suprarezistenta": 1.1}}
    M0, ML, Mc, dM = rc.momente(-400.0, -300.0, 100.0, x)
    assert (M0, ML) == pytest.approx((-380.0, -285.0))
    assert dM == pytest.approx(17.5) and Mc == pytest.approx(117.5)  # echilibrul: (20 + 15) / 2
    x["redistribuire_camp"]["suprarezistenta"] = 1.3
    assert rc.momente(-400.0, -300.0, 100.0, x)[2] == pytest.approx(130.0)  # suprarezistența minimă guvernează
    assert rc.momente(-400.0, 50.0, 100.0, x)[1] == 50.0  # momentele pozitive nu se modifică
    assert rc.momente(-400.0, -300.0, 100.0, {})[:3] == (-400.0, -300.0, 100.0)


def test_ductilitatea_sr_en_1992():
    assert rc.delta_minim_ductilitate(30, 0.2) == pytest.approx(0.70)  # 0.44 + 0.25 < 0.70
    assert rc.delta_minim_ductilitate(30, 0.4) == pytest.approx(0.94)
    assert rc.delta_minim_ductilitate(60, 0.2) > 0.70


def test_date_grinda_si_calculul_aplica_redistribuirea():
    g = _grinda(200.0)
    d = g.deschideri[0]
    d.intrari["redistribuire_camp"] = {"I": 0.1, "J": 0.1, "suprarezistenta": 1.1, "sursa": "necesar"}
    dg = date_grinda(d.intrari, g.materiale, "D1")
    assert dg.eforturi.M_min_L == pytest.approx(-180.0) and dg.eforturi.M_min_0 == pytest.approx(-90.0)
    assert dg.eforturi.M_max_camp == pytest.approx(40.0 + 15.0)
    r = calculeaza(date_deschidere(d, g.materiale, "D1"))
    assert {v["sectiune"] for v in r.ductilitate} == {"st", "dr"}
    assert any("reazem → câmp" in m for m in r.mesaje)


def test_propunerea_insuficienta_gaseste_delta_minim(M_cap):
    g = _grinda(1.06 * M_cap)
    p = propune(g)
    assert p.status == "insuficient" and any("redistribuirea din reazeme în câmp" in m for m in p.mesaje)
    r = Reguli.din_dict({"redistribuire_camp": True})
    p = propune(g, r)
    assert p.ok, p.mesaje
    v = p.solutie.redistribuire_camp[0]
    assert v["sursa"] == "necesar" and v["J"] == pytest.approx(0.06) and v["I"] == 0.0
    assert g.deschideri[0].intrari.get("redistribuire_camp") is None  # propunerea nu modifică grinda
    aplica(g, p.solutie)
    assert rc.factori(g.deschideri[0].intrari) == (0.0, pytest.approx(0.06))
    r_ = calculeaza(date_deschidere(g.deschideri[0], g.materiale, "D1"))
    assert r_.sectiuni["dr"].ok_moment and all(v["ok"] for v in r_.ductilitate)
    p = propune(g, Reguli())  # opțiunea oprită: δ vechi se șterge la aplicare
    if p.solutie is not None:
        aplica(g, p.solutie)
        assert not rc.are(g)


def test_peste_limita_nu_se_redistribuie(M_cap):
    g = _grinda(1.3 * M_cap)
    p = propune(g, Reguli.din_dict({"redistribuire_camp": True}))
    assert p.status == "insuficient" and any("peste limita" in m for m in p.mesaje)


def test_din_start_toate_reazemele_pornesc_reduse():
    g = _grinda(150.0)
    p = propune(g, Reguli.din_dict({"redistribuire_camp": True, "redistribuire_camp_din_start": True}))
    assert p.ok
    v = p.solutie.redistribuire_camp[0]
    assert v["sursa"] == "start" and v["I"] == pytest.approx(0.05) and v["J"] == pytest.approx(0.05)
    assert p.mesaje[0].startswith("Redistribuire reazem → câmp")


def test_reazem_interior_ambele_fete_au_acelasi_delta():
    g = GrindaProiect("B1", etaj="E3", deschideri=deschideri_manuale(2, 5.0))
    s = rc.Setari(activa=True)
    rc.seteaza(g, [(0.0, 0.04), (0.07, 0.0)], s, "necesar")
    assert rc.factori(g.deschideri[0].intrari) == (0.0, 0.07) and rc.factori(g.deschideri[1].intrari) == (0.07, 0.0)


def test_profilul_phi28_si_migrarea():
    assert PROFILE_IMPLICITE[-1].max_diametru == 28.0 and PROFILE_IMPLICITE[-1].rezerva
    vechi = [asdict(p) for p in PROFILE_IMPLICITE[:4]]
    r = Reguli.din_dict({"profile": vechi})
    assert [p.max_diametru for p in r.profile] == [20.0, 22.0, 22.0, 25.0, 28.0]
    r = Reguli.din_dict({"profile": vechi[:2]})  # profile personalizate: nu se ating
    assert len(r.profile) == 2


def test_diagrama_si_raportul(M_cap, tmp_path):
    from beam_calculator.cli import calculeaza_grinda, main
    from beam_calculator.proiect import Proiect
    from beam_calculator.raport.raport import raport_proiect
    from beam_calculator.schite_redistribuire import svg_camp
    g = _grinda(1.06 * M_cap)
    aplica(g, propune(g, Reguli.din_dict({"redistribuire_camp": True})).solutie)
    svg = svg_camp(g.deschideri[0].intrari)
    assert svg.startswith("<svg") and "câmp" in svg and "stroke-dasharray" in svg
    calculeaza_grinda(g)
    pr = Proiect(grinzi=[g])
    html = raport_proiect(pr)
    assert "diagrama redistribuirii în câmp" in html and "5.5 (4)" in html
    f = tmp_path / "P.grinzi"
    pr.salveaza(f)
    assert main(["diagrama", str(f), g.id, "-o", str(tmp_path / "B1.svg")]) == 0
    assert (tmp_path / "B1_D1_camp.svg").exists()
