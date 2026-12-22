"""Sesiunea: anulare / refacere pe grinzi și pe tot proiectul, revenire la eroare, evenimente."""

from __future__ import annotations

import pytest

from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import MAX_ISTORIC, Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(Proiect(grinzi=[
        GrindaProiect(id=i, titlu=i.upper(), deschideri=deschideri_manuale(1)) for i in ("a", "b")]), None)
    return s


def titluri(s):
    return [g.titlu for g in s.proiect.grinzi]


def test_anulare_si_refacere_pe_o_grinda(s):
    obiect = s.grinda("a")
    with s.modifica("Redenumire", grinzi=["a"]):
        obiect.titlu = "nou"
        obiect.deschideri[0].intrari["b"] = 450.0
    assert s.modificat and s.istoric() == {"anulare": "Redenumire", "refacere": None}
    assert s.anuleaza() == "Redenumire"
    # obiectul grinzii rămâne același: referințele ținute de operații nu se învechesc
    assert s.grinda("a") is obiect and obiect.titlu == "A" and obiect.deschideri[0].intrari["b"] == 300.0
    assert s.refa() == "Redenumire" and obiect.titlu == "nou"


def test_anulare_si_refacere_pe_tot_proiectul(s):
    with s.modifica("Grindă nouă") as p:
        p.grinzi.append(GrindaProiect(id="c", titlu="C"))
    s.anuleaza()
    assert titluri(s) == ["A", "B"]
    s.refa()
    assert titluri(s) == ["A", "B", "C"]


def test_fara_istoric_nu_se_intampla_nimic(s):
    revizie = s.revizie
    assert s.anuleaza() is None and s.refa() is None and s.revizie == revizie and not s.modificat


@pytest.mark.parametrize("grinzi", [None, ["a"]])
def test_eroarea_readuce_proiectul(s, grinzi):
    with pytest.raises(RuntimeError):
        with s.modifica("Strică", grinzi=grinzi):
            s.grinda("a").titlu = "stricat"
            raise RuntimeError
    assert titluri(s) == ["A", "B"] and not s.modificat and s.istoric()["anulare"] is None


def test_modificarea_noua_sterge_refacerea(s):
    for titlu in ("x", "y"):
        with s.modifica(titlu, grinzi=["a"]):
            s.grinda("a").titlu = titlu
    s.anuleaza()
    with s.modifica("z", grinzi=["b"]):
        s.grinda("b").titlu = "z"
    assert s.refa() is None and titluri(s) == ["x", "z"]


def test_istoricul_e_limitat(s):
    for i in range(MAX_ISTORIC + 5):
        with s.modifica(str(i), grinzi=["a"]):
            s.grinda("a").titlu = str(i)
    pasi = 0
    while s.anuleaza() is not None:
        pasi += 1
    assert pasi == MAX_ISTORIC and s.grinda("a").titlu == "4"


def test_grinda_lipsa(s):
    with pytest.raises(EroareAplicatie) as e:
        s.grinda("z")
    assert e.value.cod == "grinda_lipsa"
    with pytest.raises(EroareAplicatie):
        with s.modifica("x", grinzi=["z"]):
            pass


def test_evenimentele_si_salvarea(s, tmp_path):
    primite = []
    s.evenimente.aboneaza(lambda nume, date: primite.append(date))
    revizie = s.revizie
    with s.modifica("x", grinzi=["a", "a"]):
        pass
    s.marcheaza_salvat(tmp_path / "p.grinzi")
    assert [d["grinzi"] for d in primite] == [["a"], []]
    assert primite[0]["modificat"] and not primite[1]["modificat"] and s.revizie == revizie + 1
    s.anuleaza()
    assert s.modificat


def test_proiectul_nou_goleste_istoricul(s):
    with s.modifica("x", grinzi=["a"]):
        pass
    s.inlocuieste_proiectul(Proiect(), None)
    assert s.istoric() == {"anulare": None, "refacere": None} and not s.modificat
