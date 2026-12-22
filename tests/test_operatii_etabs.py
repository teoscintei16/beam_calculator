"""Operațiile ETABS ale aplicației, pe un ETABS simulat."""

from __future__ import annotations

from dataclasses import replace

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie, LucrareAnulata
from beam_calculator.aplicatie.evenimente import Evenimente
from beam_calculator.aplicatie.lucrari import Lucrare
from beam_calculator.aplicatie.operatii import etabs as op
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.etabs.instante import Instanta
from tests.etabs_model import etaj_trei_deschideri


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    ml, bare, sap = etaj_trei_deschideri()
    citiri = []
    monkeypatch.setattr(op.conexiune, "ataseaza", lambda pid=None: sap)
    monkeypatch.setattr(op.inst, "instante", lambda: [Instanta(42, "22.0", "ETABS - m", "m")])
    monkeypatch.setattr(op.lt, "citeste_model_lanturi", lambda s, tol: citiri.append(tol) or ml)
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.ml, s.bare, s.sap, s.citiri = ml, bare, sap, citiri
    return s


def lucrare():
    return Lucrare("L1", "test", Evenimente())


def conectat(s, seismica="ENVE", gravitationala="GS"):
    op.conecteaza(s, lucrare())
    op.combinatii(s, seismica, gravitationala)
    return s


def tot(s):
    return {"id": "+".join(s.bare), "etaj": "S1"}


def test_operatiile_sunt_inregistrate():
    ops = registru.incarca()
    assert {n for n in ops if n.startswith("etabs.")} == {f"etabs.{x}" for x in (
        "instante", "stare", "conecteaza", "deconecteaza", "combinatii", "verifica_combinatii", "importa", "reciteste")}


def test_instante(mediu):
    assert op.instante(mediu) == [{"pid": 42, "versiune": "22.0", "titlu": "ETABS - m", "fisier": "m"}]


def test_conectare_stare_deconectare(mediu):
    s = mediu
    assert op.stare(s)["conectat"] is False
    r = op.conecteaza(s, lucrare(), pid=42)
    assert r == op.stare(s)
    assert (r["conectat"], r["pid"], r["analizat"], r["etaje"]) == (True, 42, True, ["Story3", "Story2", "Story1"])
    assert "ENVE" in r["combinatii"] and s.proiect.model_etabs == s.sap.GetModelFilename()
    revizie = s.revizie
    op.conecteaza(s, lucrare(), pid=42)  # același model: geometria se refolosește, proiectul nu se schimbă
    assert len(s.citiri) == 1 and s.revizie == revizie
    s.sap.blocat = False
    assert op.conecteaza(s, lucrare(), pid=42)["analizat"] is False and len(s.citiri) == 2
    op.deconecteaza(s)
    assert op.stare(s)["conectat"] is False
    with pytest.raises(EroareAplicatie, match="Conectează"):
        op.verifica_combinatii(s, "ENVE")


def test_verificarea_combinatiilor_nu_schimba_proiectul(mediu):
    s = mediu
    op.conecteaza(s, lucrare())
    revizie = s.revizie
    assert op.verifica_combinatii(s, "ENVE")["lipsa"] == ["S3"]
    assert op.verifica_combinatii(s, "ENVE; S3") == {"lipsa": [], "avertizari": []}
    assert "înfășurătoare" in op.verifica_combinatii(s, "S1")["avertizari"][0]
    s.setari.seteaza("etabs.combinatii_lipsa", False)
    assert op.verifica_combinatii(s, "ENVE")["lipsa"] == []
    assert s.revizie == revizie
    for gresit in ("ALTA", ""):
        with pytest.raises(EroareAplicatie):
            op.verifica_combinatii(s, gresit)


def test_combinatiile_se_salveaza(mediu):
    s = mediu
    op.conecteaza(s, lucrare())
    assert op.combinatii(s, "ENVE;S3", "GS")["lipsa"] == []
    assert (s.proiect.combinatie_seismica, s.proiect.combinatie_gravitationala) == ("ENVE; S3", "GS")
    assert op.stare(s)["combinatie_seismica"] == "ENVE; S3"
    with pytest.raises(EroareAplicatie, match="una singură"):
        op.combinatii(s, "ENVE", "GS; ULS")


def test_import_repetat_si_inlocuire(mediu):
    s = conectat(mediu)
    inainte = s.sap.stare()
    r = op.importa(s, lucrare(), [{"id": s.bare[0], "etaj": "S1"}])
    assert (r["adaugate"], r["sarite"], r["inlocuite"], r["erori"]) == (1, 0, 0, [])
    assert s.sap.stare() == inainte
    assert op.importa(s, lucrare(), [{"id": s.bare[0], "etaj": "S1"}])["sarite"] == 1
    with pytest.raises(EroareAplicatie) as e:
        op.importa(s, lucrare(), [tot(s)])
    assert e.value.cod == "inlocuire"
    assert [isinstance(x, str) for x in e.value.detalii["grinzi"]] == [True] and len(s.proiect.grinzi) == 1
    r = op.importa(s, lucrare(), [tot(s)], inlocuieste=True)
    assert (r["adaugate"], r["inlocuite"]) == (1, 1)
    assert [g.id for g in s.proiect.grinzi] == r["ids"] and len(s.proiect.grinzi[0].deschideri) == 3
    s.anuleaza()
    assert len(s.proiect.grinzi[0].deschideri) == 1


def test_import_din_toate_etajele(mediu):
    s = conectat(mediu)
    s.etabs.model.date = replace(s.etabs.model.date, etaje=["S1"])  # geometria simulată are alte nume de etaje decât modelul simulat
    r = op.importa(s, lucrare())
    assert r["adaugate"] == len(s.proiect.grinzi) > 0 and not r["erori"]
    assert op.importa(s, lucrare())["sarite"] == r["adaugate"]


def test_import_cu_lista_si_ductilitate(mediu):
    s = conectat(mediu, "ENVE; S3")
    s.sap.m.framing_type = 4
    op.importa(s, lucrare(), [tot(s)], ductilitate="DCM")
    d = s.proiect.grinzi[0].deschideri[0]
    assert d.intrari["dc"] == "DCM" and d.intrari["eforturi"]["I"]["M_max"] == 700.0
    with pytest.raises(EroareAplicatie, match="DCH sau DCM"):
        op.importa(s, lucrare(), [tot(s)], ductilitate="DCL")


def test_erorile_de_import_nu_opresc_restul(mediu):
    s = conectat(mediu)
    r = op.importa(s, lucrare(), [{"id": "999", "etaj": "S1"}, tot(s)])
    assert r["adaugate"] == 1 and len(r["erori"]) == 1 and "999" in r["erori"][0]


def test_importul_cere_combinatii_si_analiza(mediu):
    s = mediu
    op.conecteaza(s, lucrare())
    if not op.stare(s)["combinatie_seismica"]:
        with pytest.raises(EroareAplicatie, match="Alege combinația"):
            op.importa(s, lucrare(), [tot(s)])
    op.combinatii(s, "ENVE", "GS")
    s.sap.blocat = False
    with pytest.raises(EroareAplicatie) as e:
        op.importa(s, lucrare(), [tot(s)])
    assert e.value.cod == "neanalizat"


def test_oprirea_lasa_proiectul_si_etabs_neschimbate(mediu):
    s = conectat(mediu)
    inainte, L = s.sap.stare(), lucrare()
    original = L.progres
    L.progres = lambda k, n, t="": (L.opreste() if k == 2 else None, original(k, n, t))[1]
    with pytest.raises(LucrareAnulata):
        op.importa(s, L, [tot(s)])
    assert s.proiect.grinzi == [] and s.sap.stare() == inainte


def test_recitirea_pastreaza_armarea(mediu):
    s = conectat(mediu)
    i, = op.importa(s, lucrare(), [tot(s)])["ids"]
    with s.modifica("armare", [i]):
        s.grinda(i).deschideri[0].intrari["armare_test"] = "x"
    s.sap.m.enve[0.0] = (400.0, -600.0)
    r = op.reciteste(s, lucrare(), [i])
    assert r == {"adaugate": 0, "sarite": 0, "inlocuite": 1, "erori": [], "ids": [i]}
    d = s.grinda(i).deschideri[0]
    assert d.intrari["eforturi"]["I"]["M_min"] == -600.0 and d.intrari["armare_test"] == "x"
