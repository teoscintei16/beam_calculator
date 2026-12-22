"""Operațiile ecranului „Grinda”: detalii, desen, modificări, calcul identic cu linia de comandă, anulare."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from beam_calculator import cli
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import MATERIALE_IMPLICITE, Proiect, configuratie

EXEMPLU = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(Proiect.incarca(EXEMPLU), None)
    return s


@pytest.fixture
def g(s):
    return s.proiect.grinzi[0]


def apel(s, nume, **date):
    return registru.apeleaza(s, f"grinda.{nume}", date)


def bare(*randuri):
    return [[{"n": n, "d": float(d)} for n, d in r] for r in randuri]


def test_detaliile_sunt_json_si_au_tot_ce_arata_ecranul(s, g):
    apel(s, "calculeaza", ids=[g.id])
    d = json.loads(json.dumps(apel(s, "detalii", id=g.id), allow_nan=False))
    assert d["rezumat"]["id"] == g.id and len(d["deschideri"]) == len(g.deschideri)
    x, brut = d["deschideri"][0], g.deschideri[0]
    assert x["b"] == brut.intrari["b"] and x["L0"] == brut.lumina()
    for k in ("st", "jos", "dr"):
        assert x["rezultat"][k]["M_Rd"] == brut.rezultat["sectiuni"][k]["M_Rd"]
    assert {z["zona"] for z in x["rezultat"]["taiere"]["zone"]} <= {"st", "jos", "dr"}
    assert x["armare"]["dr"]["comuna_cu"] == {"deschidere": 1, "sectiune": "st"}
    assert x["armare"]["st"]["comuna_cu"] is None


def test_calculul_e_cel_din_cli(s, g):
    copie = deepcopy(s.proiect)
    prag, activ = cli._prag(copie)
    for x in copie.grinzi:
        cli.calculeaza_grinda(x, prag, activ, copie.reguli_armare)
    apel(s, "calculeaza")
    assert [d.rezultat for x in s.proiect.grinzi for d in x.deschideri] == \
           [d.rezultat for x in copie.grinzi for d in x.deschideri]


def test_armarea_schimba_si_fata_vecina_apoi_se_anuleaza(s, g):
    g.deschideri[1].rand1_comun_cu_precedenta = False
    vechi = [deepcopy(d.intrari) for d in g.deschideri]
    scrise = apel(s, "seteaza_armare", id=g.id, deschidere=0, sectiune="dr", randuri=bare([(4, 25)], [(2, 20)]))
    assert scrise == [{"deschidere": 0, "sectiune": "dr"}, {"deschidere": 1, "sectiune": "st"}]
    g = s.grinda(g.id)
    assert configuratie(g.deschideri[1].intrari, "st") == (((4, 25.0),), ((2, 20.0),))
    assert g.deschideri[0].rezultat and g.deschideri[1].rezultat
    s.anuleaza()
    assert [d.intrari for d in s.grinda(g.id).deschideri] == vechi


def test_cu_randul_1_comun_calaretii_vecinului_raman(s, g):
    assert g.deschideri[1].rand1_comun_cu_precedenta
    vechi = configuratie(g.deschideri[1].intrari, "st")
    apel(s, "seteaza_armare", id=g.id, deschidere=0, sectiune="dr", randuri=bare([(5, 25)], [(3, 14)]))
    assert configuratie(g.deschideri[1].intrari, "st") == (((5, 25.0),), *vechi[1:])


def test_fara_calcul_automat_rezultatele_vechi_se_sterg(s, g):
    s.setari.seteaza("calcul.automat", False)
    apel(s, "seteaza_armare", id=g.id, deschidere=0, sectiune="jos", randuri=bare([(5, 20)]))
    assert all(d.rezultat is None for d in s.grinda(g.id).deschideri)
    assert apel(s, "detalii", id=g.id)["deschideri"][0]["stare"] == "necalculata"


@pytest.mark.parametrize(("randuri", "cod"), [
    ([], "armare_goala"),
    (bare([(0, 20)]), "armare_goala"),
    (bare([(2, 20)], [(2, 20)], [(2, 20)]), "armare_randuri"),
    (bare([(1, 20), (1, 18), (1, 16), (1, 14)]), "armare_randuri"),
])
def test_armarea_gresita_e_refuzata(s, g, randuri, cod):
    revizie = s.revizie
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "seteaza_armare", id=g.id, deschidere=0, sectiune="jos", randuri=randuri)
    assert e.value.cod == cod and s.revizie == revizie


def test_etrieri_pe_deschidere_si_pe_zona(s, g):
    set_ = {"diametru": 10.0, "pas": 100.0, "pas_camp": 150.0}
    apel(s, "seteaza_etrieri", id=g.id, deschidere=0, seturi=[set_])
    d = apel(s, "detalii", id=g.id)["deschideri"][0]
    assert d["etrieri"]["seturi"] == [set_] and d["etrieri"]["pas_maxim"] > 0
    zona = {"diametru": 12.0, "pas": 80.0, "pas_camp": None}
    apel(s, "seteaza_etrieri", id=g.id, deschidere=0, seturi=[zona], zona="I")
    d = apel(s, "detalii", id=g.id)["deschideri"][0]
    assert d["etrieri"]["zone"] == {"I": [zona]} and not d["erori"] and d["rezultat"]
    apel(s, "seteaza_etrieri", id=g.id, deschidere=0, seturi=[], zona="I")
    assert apel(s, "detalii", id=g.id)["deschideri"][0]["etrieri"]["zone"] == {}
    with pytest.raises(EroareAplicatie):
        apel(s, "seteaza_etrieri", id=g.id, deschidere=0, seturi=[])


def test_barele_inclinate(s, g):
    apel(s, "seteaza_inclinate", id=g.id, deschidere=0, bare={"n": 2, "d": 16.0})
    assert s.grinda(g.id).deschideri[0].intrari["inclinate"] == [2, 16.0]
    apel(s, "seteaza_inclinate", id=g.id, deschidere=0, bare=None)
    assert s.grinda(g.id).deschideri[0].intrari["inclinate"] is None


def test_o_valoare_scrisa_nu_mai_e_din_etabs(s, g):
    g.deschideri[0].intrari["surse"] = {"b": "ETABS", "h": "ETABS", "I.M_max": "ETABS", "I.V_G": "ETABS"}
    apel(s, "seteaza_geometrie", id=g.id, deschidere=0, valori={"b": 350})
    apel(s, "seteaza_eforturi", id=g.id, deschidere=0, capat="I", valori={"M_max": 12.5})
    assert set(s.grinda(g.id).deschideri[0].intrari["surse"]) == {"h", "I.V_G"}


def test_geometria_si_materialele_gresite_sunt_refuzate(s, g):
    g.deschideri[1].rand1_comun_cu_precedenta = False
    for nume, valori in (("b", {"b": -1}), ("L0", {"L0": 99.0}), ("dc", {"dc": "XX"}), ("camp", {"x": 1})):
        with pytest.raises(EroareAplicatie):
            apel(s, "seteaza_geometrie", id=g.id, deschidere=0, valori=valori)
    with pytest.raises(EroareAplicatie):
        apel(s, "seteaza_materiale", id=g.id, valori={"beton": "C1/2"})
    apel(s, "seteaza_materiale", id=g.id, valori={"beton": "C35/45", "e": None, "armare_continua": False})
    d = apel(s, "detalii", id=g.id)
    assert d["materiale"]["beton"] == "C35/45" and d["armare_continua"] is False
    assert d["deschideri"][0]["armare"]["dr"]["comuna_cu"] is None


def test_grinda_manuala_si_stergerea(s, g):
    noua = apel(s, "adauga_manuala", titlu=" G1 ", etaj="P", numar=2, lungime=4.5)
    assert noua["titlu"] == "G1" and noua["lungime"] == 9.0 and noua["stare"] == "necalculata"
    n = len(s.proiect.grinzi)
    assert apel(s, "sterge", ids=[noua["id"], g.id]) == 2
    assert len(s.proiect.grinzi) == n - 2
    s.anuleaza()
    assert len(s.proiect.grinzi) == n
    with pytest.raises(EroareAplicatie):
        apel(s, "adauga_manuala", titlu="")


def test_grinda_noua_ia_materialele_implicite(s, g):
    s.setari.seteaza_implicit("materiale", {"beton": "C35/45", "c_sup": 35.0})
    noua = s.grinda(apel(s, "adauga_manuala", titlu="G2")["id"])
    assert noua.materiale == {**MATERIALE_IMPLICITE, "beton": "C35/45", "c_sup": 35.0}


def test_desenul_pe_vederi(s, g):
    for vedere, i in (("ansamblu", None), ("deschidere", 0), ("sectiuni", 1)):
        d = apel(s, "desen", id=g.id, vedere=vedere, deschidere=i)
        assert d["vedere"] == vedere and d["elemente"]
    cu, fara = (apel(s, "desen", id=g.id, vedere="deschidere", deschidere=0, cu_sectiuni=v) for v in (True, False))
    assert len(cu["elemente"]) > len(fara["elemente"])
    with pytest.raises(EroareAplicatie):
        apel(s, "desen", id=g.id, vedere="deschidere", deschidere=9)


def test_eforturile_grinzii_si_ale_unei_deschideri(s, g):
    apel(s, "calculeaza", ids=[g.id])
    toata, una = (apel(s, "desen", id=g.id, vedere="eforturi", deschidere=i, loc={"latime": 1100, "inaltime": 560})
                  for i in (None, 0))
    assert toata["vedere"] == una["vedere"] == "eforturi"
    assert {d["deschidere"] for d in toata["diagrame"]} == set(range(len(g.deschideri)))
    assert {d["deschidere"] for d in una["diagrame"]} == {0}
    s.setari.seteaza_modul("diagrame", False)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "desen", id=g.id, vedere="eforturi")
    assert e.value.cod == "modul_oprit"
    apel(s, "desen", id=g.id, vedere="ansamblu")


def test_exportul_scrie_svg_in_tema_de_tipar(s, g, tmp_path):
    cale = tmp_path / "grinda.svg"
    assert apel(s, "exporta_desen", id=g.id, vedere="ansamblu", cale=str(cale)) == "grinda.svg"
    assert cale.read_text(encoding="utf-8").startswith("<svg") and g.titlu in cale.read_text(encoding="utf-8")
