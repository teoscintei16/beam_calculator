"""Lucrările lungi: progres, oprire, erori."""

from __future__ import annotations

import threading

import pytest

from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.evenimente import Evenimente
from beam_calculator.aplicatie.lucrari import Lucrari


@pytest.fixture
def mediu():
    evenimente, primite, final = Evenimente(), [], threading.Event()

    def abonat(nume, date):
        primite.append(date)
        if date["stare"] != "ruleaza":
            final.set()

    evenimente.aboneaza(abonat)
    return Lucrari(evenimente), primite, final


def test_progres_si_rezultat(mediu):
    lucrari, primite, final = mediu

    def f(lucrare):
        lucrare.progres(1, 2, "unu")
        lucrare.progres(2, 2, "doi")
        return 7

    info = lucrari.porneste("x.y", f)
    assert final.wait(10)
    assert primite[-1]["stare"] == "gata" and primite[-1]["rezultat"] == 7 and primite[-1]["id"] == info["id"]
    assert [d["text"] for d in primite if d["stare"] == "ruleaza"][-1] == "doi"
    assert lucrari.active() == [] and not lucrari.opreste(info["id"])


def test_oprirea_si_a_doua_pornire(mediu):
    lucrari, primite, final = mediu
    pornit, continua = threading.Event(), threading.Event()

    def f(lucrare):
        pornit.set()
        assert continua.wait(10)
        lucrare.progres(1, 2)
        raise AssertionError("nu trebuia să continue")

    info = lucrari.porneste("x.y", f)
    assert pornit.wait(10)
    with pytest.raises(EroareAplicatie) as e:
        lucrari.porneste("x.y", f)
    assert e.value.cod == "lucrare_activa" and lucrari.opreste(info["id"])
    continua.set()
    assert final.wait(10)
    assert primite[-1]["stare"] == "anulata" and "rezultat" not in primite[-1]


@pytest.mark.parametrize("eroare, cod, mesaj", [
    (EroareAplicatie("Nu merge.", "c", k=1), "c", "Nu merge."), (RuntimeError("bum"), "neprevazut", "bum"),
    (KeyError(), "neprevazut", "KeyError")])
def test_eroarea_ajunge_la_interfata(mediu, eroare, cod, mesaj, capsys):
    lucrari, primite, final = mediu

    def f(lucrare):
        raise eroare

    lucrari.porneste("x.y", f)
    assert final.wait(10)
    assert primite[-1]["stare"] == "eroare"
    assert primite[-1]["eroare"]["cod"] == cod and primite[-1]["eroare"]["mesaj"] == mesaj
    assert lucrari.active() == []
