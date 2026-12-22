"""Registrul operațiilor: parametri greșiți, modul oprit, lucrări."""

from __future__ import annotations

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.lucrari import Lucrare
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


@pytest.fixture
def operatii(monkeypatch):
    """Operații de probă, scoase din registru după test."""
    registru.incarca_o_data()
    monkeypatch.setattr(registru, "_OPERATII", dict(registru._OPERATII))

    @registru.operatie("test.aduna", modul="raport")
    def aduna(s, a: int, b: float = 1.0, c: list[int] | None = None) -> float:
        """Adună."""
        return a + b + sum(c or [])

    @registru.operatie("test.lucreaza", lucrare=True)
    def lucreaza(s, lucrare: Lucrare, n: int = 2) -> int:
        """Numără."""
        for k in range(n):
            lucrare.progres(k + 1, n)
        return n


def test_apel_bun(s, operatii):
    assert registru.apeleaza(s, "test.aduna", {"a": 1, "b": 2, "c": [3]}) == 6
    assert registru.apeleaza(s, "test.aduna", {"a": 1, "c": None}) == 2


@pytest.mark.parametrize("date", [
    {}, {"a": "1"}, {"a": True}, {"a": 1.5}, {"a": 1, "b": None}, {"a": 1, "c": [1, "2"]}, {"a": 1, "d": 0}])
def test_parametrii_gresiti(s, operatii, date):
    with pytest.raises(EroareAplicatie) as e:
        registru.apeleaza(s, "test.aduna", date)
    assert e.value.cod == "parametri"


def test_operatia_necunoscuta(s):
    with pytest.raises(EroareAplicatie) as e:
        registru.apeleaza(s, "nu.exista")
    assert e.value.cod == "operatie_necunoscuta"


def test_modulul_oprit_refuza_operatia(s, operatii):
    s.setari.seteaza_modul("raport", False)
    with pytest.raises(EroareAplicatie) as e:
        registru.apeleaza(s, "test.aduna", {"a": 1})
    assert e.value.cod == "modul_oprit" and e.value.detalii == {"modul": "raport"}


def test_lucrarea_intoarce_imediat_id_ul(s, operatii):
    gata = []
    s.evenimente.aboneaza(lambda nume, d: nume == "lucrare" and d["stare"] == "gata" and gata.append(d))
    info = registru.apeleaza(s, "test.lucreaza", {"n": 3})
    assert info["id"] and info["nume"] == "test.lucreaza"
    lucrare = s.lucrari.activa(info["id"])
    if lucrare:
        assert lucrare.terminata.wait(10)
    for _ in range(1000):
        if gata:
            break
        __import__("time").sleep(0.01)
    assert gata[0]["rezultat"] == 3


@pytest.mark.parametrize("nume", ["faradomeniu", "a.b.c"])
def test_numele_gresit(nume):
    with pytest.raises(ValueError):
        registru.operatie(nume)


def test_semnatura_gresita(operatii):
    def fara_s(x) -> None:
        """."""

    def fara_lucrare(s) -> None:
        """."""

    with pytest.raises(ValueError, match="sesiunea"):
        registru.operatie("test.a")(fara_s)
    with pytest.raises(ValueError, match="lucrare"):
        registru.operatie("test.b", lucrare=True)(fara_lucrare)
    with pytest.raises(ValueError, match="există deja"):
        fara_lucrare.__module__ = "alt_modul"
        registru.operatie("test.aduna")(fara_lucrare)
