"""Limitele care nu dimensionează armătura: V_Rd,max și x_u/d."""

from __future__ import annotations

from dataclasses import replace

import pytest

from beam_calculator import calculeaza
from beam_calculator.avertizari import atentionari_deschidere
from beam_calculator.calcul import inaltime_comprimata
from beam_calculator.proiect import date_grinda, seteaza_configuratie
from beam_calculator.propunere import propune
from beam_calculator.raport.raport import raport_deschidere
from tests.test_redistribuire_verticala import _grinda


def grinda(jos=((4, 20.0),), sus=((4, 20.0),), M=150.0):
    g = _grinda("E1", M)
    for k, r in (("jos", jos), ("st", sus), ("dr", sus)):
        seteaza_configuratie(g.deschideri[0].intrari, k, (r,))
    return g


def calcul(g):
    d = g.deschideri[0]
    return calculeaza(date_grinda(d.intrari, g.materiale, "D1", d.lumina()))


def limita(r, cheie):
    return next(v for v in r.limite if v.cheie.startswith(cheie))


def test_inaltimea_comprimata_simplu_armata_e_cea_din_echilibru():
    x = inaltime_comprimata(1000, 0, 450, 50, 300, 20, 435)
    assert x == pytest.approx(1000 * 435 / (0.8 * 20 * 300), rel=1e-6)
    assert inaltime_comprimata(0, 500, 450, 50, 300, 20, 435) == 0


def test_armatura_comprimata_care_curge_scade_inaltimea_comprimata():
    x = inaltime_comprimata(4000, 1500, 450, 40, 300, 20, 435)
    assert 0.0035 * (x - 40) / x > 435 / 200_000  # curge
    assert x == pytest.approx((4000 - 1500) * 435 / (0.8 * 20 * 300), rel=1e-6)


def test_echilibrul_se_verifica_si_cand_armatura_comprimata_nu_curge():
    x = inaltime_comprimata(1500, 1500, 450, 45, 300, 20, 435)
    efort = 200_000 * 0.0035 * (x - 45) / x
    assert abs(efort) < 435
    assert 0.8 * x * 20 * 300 + 1500 * efort == pytest.approx(1500 * 435, rel=1e-6)


def test_v_rd_max_dupa_formula_si_blocheaza():
    r = calcul(grinda())
    v, b = limita(r, "V_Rd_max"), r.date.beton
    assert v.limita == pytest.approx(300 * 0.9 * r.forte_taietoare.d_min * 0.6 * (1 - b.fck / 250) * b.fcd / 2 / 1000)
    assert v.ok and v.blocheaza and v.valoare == r.forte_taietoare.V_max
    depasit = replace(r, limite=[replace(v, limita=1.0)])
    assert not depasit.ok and "V_Rd,max" in depasit.limite[0].text and ">" in depasit.limite[0].text


def test_zona_comprimata_mare_e_atentionare_fara_sa_schimbe_verdictul():
    g = grinda(jos=((4, 28.0),), sus=((3, 16.0),), M=100.0)
    r = calcul(g)
    v = limita(r, "xu_d_jos_st")
    assert not v.ok and not v.blocheaza and v.valoare > 0.25
    text = [a for a in atentionari_deschidere(g, g.deschideri[0], r) if "x_u/d" in a]
    assert text and all("5.3.4.1.2 (5)" in a for a in text)
    assert "x_u/d" in raport_deschidere(r, "D1")
    assert r.ok == replace(r, limite=[]).ok


def test_dcl_nu_are_limita_zonei_comprimate():
    g = grinda()
    g.deschideri[0].intrari["dc"] = "DCL"
    assert [v.cheie for v in calcul(g).limite] == ["V_Rd_max"]


def test_propunerea_arata_limita_ca_avertizare():
    p = propune(_grinda("E1", 400.0))
    v, = p.verificare
    assert p.ok and v["ok"] and any("x_u/d" in a for a in v["avertizari"])
