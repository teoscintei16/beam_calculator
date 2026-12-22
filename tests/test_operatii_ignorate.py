"""Barele ignorate ale proiectului deschis."""

from __future__ import annotations

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.conexiune_etabs import ModelDeschis
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from tests.test_lanturi import trei_deschideri


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


def cheama(s, nume, **date):
    return registru.apeleaza(s, nume, date)


def test_fara_etabs(s):
    r = cheama(s, "etaj.seteaza_ignorate", sabloane=[" dummy* ", "", "B9?", "dummy*"])
    assert r == {"sabloane": ["dummy*", "B9?"], "sectiuni": []}
    assert s.proiect.ignorate == r["sabloane"] == s.setari["etabs.ignorate"] and s.modificat
    s.anuleaza()
    assert s.proiect.ignorate != r["sabloane"]


def test_cu_modelul_planul_urmeaza_proiectul_si_dupa_anulare(s):
    ml, bare, _ = trei_deschideri()
    s.etabs.seteaza(ModelDeschis(sap=None, fisier="model.EDB", pid=1, geometrie=ml))
    sectiuni = cheama(s, "etaj.ignorate")["sectiuni"]
    assert sectiuni and not any(x["ignorata"] for x in sectiuni)
    r = cheama(s, "etaj.seteaza_ignorate", sabloane=[sectiuni[0]["nume"]])
    assert r["sectiuni"][0]["ignorata"] and ml.ignorate == [sectiuni[0]["nume"]]
    assert any(b["ignorata"] for b in cheama(s, "etaj.plan")["bare"])
    s.anuleaza()
    assert not any(b["ignorata"] for b in cheama(s, "etaj.plan")["bare"])


def test_fara_schimbare_nu_apare_pas_de_anulare(s):
    cheama(s, "etaj.seteaza_ignorate", sabloane=list(s.proiect.ignorate))
    assert s.istoric()["anulare"] is None and not s.modificat
