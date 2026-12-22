"""Planul etajului: din modelul ETABS, din proiect, și legarea barelor de către utilizator."""

from __future__ import annotations

import json
import math

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.conexiune_etabs import ModelDeschis
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.operatii import etaj as ops
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale
from tests.test_lanturi import trei_deschideri


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


@pytest.fixture
def conectat(s):
    ml, bare, transversala = trei_deschideri()
    s.etabs.seteaza(ModelDeschis(sap=None, fisier="model.EDB", pid=1, geometrie=ml))
    return s, bare, transversala


def cheama(s, nume, **date):
    return registru.apeleaza(s, nume, date)


def test_planul_din_model(conectat):
    s, bare, transversala = conectat
    p = cheama(s, "etaj.plan")
    json.dumps(p)
    assert p["sursa"] == "etabs" and p["etaj"] == "S1" and p["etaje"] == ["S1"]
    assert {b["nume"] for b in p["bare"]} == {*bare, transversala}
    lung = next(c for c in p["lanturi"] if c["bare"] == bare)
    assert lung["deschideri"] == 3 and lung["lungime"] == pytest.approx(15) and not lung["din_regula"]
    assert len(p["stalpi"]) == 4
    x0, y0, x1, y1 = p["limite"]
    assert x0 <= 0 and x1 >= 15 and y0 <= 0 and y1 >= 6


def test_etajul_necunoscut_inseamna_primul(conectat):
    assert cheama(conectat[0], "etaj.plan", etaj="nu exista")["etaj"] == "S1"


def test_planul_din_proiect_fara_etabs(s):
    p = Proiect(etaje=["E2", "E1"], grinzi=[
        GrindaProiect(id="a", titlu="B1", etaj="E1", lant_id="7", deschideri=deschideri_manuale(2), pozitie=[[0, 0], [5, 0]]),
        GrindaProiect(id="b", titlu="B2", etaj="E2", deschideri=deschideri_manuale(1), pozitie=[[0, 0], [0, 4]]),
        GrindaProiect(id="c", titlu="manuală", etaj="E1", deschideri=deschideri_manuale(1))])
    s.inlocuieste_proiectul(p, None)
    r = cheama(s, "etaj.plan", etaj="E1")
    assert r["sursa"] == "proiect" and r["etaje"] == ["E2", "E1"]
    [c] = r["lanturi"]
    assert (c["id"], c["deschideri"], c["b"]) == ("7", 2, [5.0, 0.0])


def test_planul_gol(s):
    r = cheama(s, "etaj.plan")
    assert r["etaje"] == [] and r["limite"] == [0, 0, 1, 1]


def test_legare_si_dezlegare(conectat):
    s, bare, _ = conectat
    lant = cheama(s, "etaj.compune", bare=bare[:2])
    assert lant["deschideri"] == 2 and not s.modificat
    [regula] = cheama(s, "etaj.leaga", bare=bare[:2])
    assert s.modificat and any(c["din_regula"] and c["bare"] == bare[:2] for c in cheama(s, "etaj.plan")["lanturi"])
    # o bară stă într-o singură regulă: legarea nouă o înlocuiește pe cea veche
    assert len(cheama(s, "etaj.leaga", bare=bare[1:])) == 1
    s.anuleaza()
    assert s.proiect.reguli == [regula]
    assert cheama(s, "etaj.dezleaga", etichete=regula) == []


def test_barele_care_nu_formeaza_o_grinda(conectat):
    s, bare, transversala = conectat
    lant = cheama(s, "etaj.compune", bare=[bare[0], transversala])
    assert lant["fortat"] and any("nu formează" in a for a in lant["avertizari"])
    assert not cheama(s, "etaj.compune", bare=bare)["fortat"]
    with pytest.raises(EroareAplicatie, match="două bare"):
        cheama(s, "etaj.leaga", bare=bare[:1])
    assert not s.proiect.reguli


def test_fara_etabs_nu_se_pot_lega_bare(s):
    with pytest.raises(EroareAplicatie) as e:
        cheama(s, "etaj.leaga", bare=["1", "2"])
    assert e.value.cod == "etabs_neconectat"


def test_stalpul_rotit_si_peretele():
    colturi = ops._dreptunghi(1, 2, (0.3, 0), (0, 0.2))
    assert {tuple(c) for c in colturi} == {(1.3, 2.2), (1.3, 1.8), (0.7, 1.8), (0.7, 2.2)}

    class Perete:
        points = [(0, 0), (3, 3)]
        direction = (math.sqrt(0.5), math.sqrt(0.5))
        thickness = 0.4
    p = ops._perete(Perete())
    laturi = sorted(round(math.dist(p[i], p[(i + 1) % 4]), 2) for i in range(4))
    assert laturi == [0.4, 0.4, 4.24, 4.24]
