"""Numele proprii ale grinzilor: „Grinda Ax 5” în loc de „B12 + B13 + B14”."""

from __future__ import annotations

import pytest

from beam_calculator import cli
from beam_calculator import redistribuire_verticala as rv
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.operatii import etabs as op
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale, importa_grinzi, nume_mostenit, redenumeste
from beam_calculator.raport.raport import raport_grinda
from tests.test_operatii_etabs import conectat, lucrare, mediu, tot  # noqa: F401 – `mediu` este fixture

ET = "B12 + B13"


def grinda(etaj, titlu=ET, sursa="etabs"):
    return GrindaProiect(titlu, etaj=etaj, sursa=sursa, deschideri=deschideri_manuale(2, 5.0))


@pytest.fixture
def pr():
    return Proiect(etaje=["E3", "E2", "E1"], grinzi=[grinda("E3"), grinda("E2"), grinda("E1"), grinda("E3", "B40")])


@pytest.fixture
def s(tmp_path, pr):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(pr, None)
    return s


def test_numele_se_da_pe_un_etaj_sau_pe_toate(pr):
    a, b, c, _ = pr.grinzi
    assert redenumeste(pr, a, "  Grinda   Ax 5 ") == [a]
    assert (a.titlu, a.titlu_initial, b.titlu) == ("Grinda Ax 5", ET, ET)
    assert redenumeste(pr, a, "Grinda Ax 5", toate_etajele=True) == [b, c]
    assert redenumeste(pr, b, "", toate_etajele=True) == [a, b, c]
    assert {(g.titlu, g.titlu_initial) for g in (a, b, c)} == {(ET, "")}


def test_numele_folosit_pe_acelasi_etaj_se_refuza_si_nu_schimba_nimic(pr):
    a = pr.grinzi[0]
    with pytest.raises(ValueError, match="E3"):
        redenumeste(pr, pr.grinzi[1], "b40", toate_etajele=True)
    assert {g.titlu for g in pr.grinzi} == {ET, "B40"}
    a.sursa = "manual"
    with pytest.raises(ValueError):
        redenumeste(pr, a, " ")


def test_grinda_cu_nume_se_potriveste_tot_cu_cea_de_pe_alt_etaj(pr):
    a, b, *_ = pr.grinzi
    redenumeste(pr, a, "Grinda Ax 5")
    assert rv.aliniate(a, b)
    assert not rv.aliniate(a, pr.grinzi[3])


def test_o_grinda_noua_ia_numele_dat_pe_celelalte_etaje(pr):
    redenumeste(pr, pr.grinzi[0], "Grinda Ax 5", toate_etajele=True)
    noua = grinda("E4")
    assert nume_mostenit(pr, noua) == "Grinda Ax 5"
    redenumeste(pr, pr.grinzi[1], "Altfel")  # nume diferite: nu se ghicește
    assert nume_mostenit(pr, noua) == ""
    assert nume_mostenit(pr, grinda("E4", "B99")) == ""


def test_recitirea_pastreaza_numele(mediu):  # noqa: F811
    s = conectat(mediu)
    op.importa(s, lucrare(), [tot(s)])
    g = s.proiect.grinzi[0]
    etichete = g.titlu
    redenumeste(s.proiect, g, "Grinda Ax 5")
    op.reciteste(s, lucrare(), [g.id])
    g = s.proiect.grinzi[0]
    assert (g.titlu, g.titlu_initial) == ("Grinda Ax 5", etichete)


def test_operatia_se_poate_anula_si_spune_cate(s):
    a = s.proiect.grinzi[0]
    r = registru.apeleaza(s, "grinda.redenumeste", {"id": a.id, "nume": "Grinda Ax 5", "toate_etajele": True})
    assert r == 3
    rezumat = registru.apeleaza(s, "proiect.stare", {})["grinzi"][0]
    assert (rezumat["titlu"], rezumat["etichete"]) == ("Grinda Ax 5", ET)
    s.anuleaza()
    assert s.proiect.grinzi[0].titlu == ET
    with pytest.raises(EroareAplicatie):
        registru.apeleaza(s, "grinda.redenumeste", {"id": a.id, "nume": "B40"})


def test_importul_din_alt_proiect(pr):
    redenumeste(pr, pr.grinzi[0], "Grinda Ax 5")
    pr.grinzi[0].lant_id = "12+13"
    pr.eforturi_reazem = "fata"
    gol = Proiect()
    importa_grinzi(gol, pr)
    assert gol.eforturi_reazem == "fata" and gol.grinzi[0].titlu_initial == ET
    altul = Proiect(eforturi_reazem="nod", grinzi=[grinda("E9")])
    assert any("momentul de pe reazem" in a for a in importa_grinzi(altul, pr)[2])
    copie = importa_grinzi(gol, pr)[0][0]  # a doua oară: o copie, ruptă de ETABS și de etichete
    assert (copie.titlu, copie.titlu_initial, copie.sursa) == ("Grinda Ax 5 (2)", "", "manual")


def test_fisierul_raportul_si_linia_de_comanda(pr, tmp_path):
    p = tmp_path / "p.grinzi"
    redenumeste(pr, pr.grinzi[0], "Grinda Ax 5")
    pr.salveaza(p)
    citit = Proiect.incarca(p)
    assert (citit.grinzi[0].titlu, citit.grinzi[0].titlu_initial) == ("Grinda Ax 5", ET)
    assert f"Grinda Ax 5 ({ET})" in raport_grinda(citit.grinzi[0])
    for sel in ("grinda ax 5", "B12 + B13@E3"):  # după nume sau după etichete
        assert cli._grinda(citit, sel) is citit.grinzi[0]
