"""Avertizările grupate pe grindă și cauză."""

from __future__ import annotations

import pytest

from beam_calculator import avertizari
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.operatii.avertizari import grupeaza
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    sectiune = {"ok": False, "raport": 0.8}
    rezultat = {"ok": False, "sectiuni": {"st": sectiune, "dr": {"ok": False, "raport": 0.95}},
                "atentionari": ["etrieri în câmp: pasul 400 mm > 0.75·d = 340 mm (SR EN 1992-1-1, 9.2.2 (6))"]}
    a = GrindaProiect(id="a", titlu="B1", etaj="E1", deschideri=deschideri_manuale(2))
    for d in a.deschideri:
        d.rezultat = rezultat
    b = GrindaProiect(id="b", titlu="B2", etaj="E2", deschideri=deschideri_manuale(1))
    s.inlocuieste_proiectul(Proiect(grinzi=[a, b]), None)
    return s


def test_cauza_repetata_apare_o_data_cu_numarul_de_aparitii(s):
    r = registru.apeleaza(s, "avertizari.lista")
    moment = [g for g in r["grupuri"] if g["grinda_id"] == "a" and "M_Rd" in g["cauza"]]
    assert len(moment) == 1 and moment[0]["numar"] == 4
    assert moment[0]["cauza"] == "M_Rd / M_Ed = … < 1"
    assert {a["deschidere"] for a in moment[0]["aparitii"]} == {0, 1}
    assert r["etaje"] == ["E1", "E2"]
    brute = avertizari.avertizari_proiect(s.proiect)
    assert sum(g["numar"] for g in r["grupuri"]) == len(brute) == sum(r["totaluri"].values())
    ordine = [avertizari.GRAVITATI.index(g["gravitate"]) for g in r["grupuri"]]
    assert ordine == sorted(ordine)
    assert len({g["cheie"] for g in r["grupuri"]}) == len(r["grupuri"])


def test_valorile_egale_raman_in_cauza(s):
    r = registru.apeleaza(s, "avertizari.lista", {"etaj": "E1"})
    etrieri = next(g for g in r["grupuri"] if g["sursa"] == "etrieri")
    assert "pasul 400 mm" in etrieri["cauza"] and etrieri["numar"] == 2
    assert {g["etaj"] for g in r["grupuri"]} == {"E1"} and r["etaje"] == ["E1", "E2"]


def test_barele_diferite_nu_se_contopesc():
    lista = [avertizari.Avertizare("info", "calcul", t, "a") for t in ("lipsește Φ14", "lipsește Φ20")]
    assert len(grupeaza(lista)) == 2


def test_proiect_gol_si_modul_oprit(tmp_path):
    s = Sesiune(Setari(tmp_path / "s.json"))
    r = registru.apeleaza(s, "avertizari.lista")
    assert r["grupuri"] == [] and r["totaluri"] == {"blocant": 0, "atentie": 0, "info": 0}
    s.setari.seteaza_modul("avertizari", False)
    with pytest.raises(EroareAplicatie) as e:
        registru.apeleaza(s, "avertizari.lista")
    assert e.value.cod == "modul_oprit"
