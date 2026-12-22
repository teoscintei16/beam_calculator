"""Setările aplicației: fișierul JSON, valorile greșite, profilurile și implicitele. Totul în `tmp_path`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from beam_calculator.aplicatie import module
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.setari import FORMAT, MAX_RECENTE, SCHEMA, Setari, director_date


@pytest.fixture
def cale(tmp_path):
    return tmp_path / "setari.json"


def test_fara_fisier_sunt_valorile_implicite_si_nu_se_scrie_nimic(cale):
    s = Setari(cale)
    assert s.valori() == {x.cheie: x.implicit for x in SCHEMA}
    assert s.module() == module.profil(module.COMPLET)
    assert not cale.exists()


def test_schema_are_chei_unice_si_implicite_valide():
    assert len({x.cheie for x in SCHEMA}) == len(SCHEMA)
    for x in SCHEMA:
        assert x.verifica(x.implicit) == x.implicit, x.cheie


def test_grinzi_date_schimba_folderul(monkeypatch, tmp_path):
    monkeypatch.setenv("GRINZI_DATE", str(tmp_path))
    assert director_date() == tmp_path
    Setari().seteaza("aspect.tema", "deschisa")
    assert (tmp_path / "setari.json").exists()


@pytest.mark.parametrize("text", ["{nu e json", "[1, 2]", '{"format": "altceva"}', ""])
def test_fisierul_stricat_da_implicitele(cale, text):
    cale.write_text(text, encoding="utf-8")
    assert Setari(cale)["aspect.tema"] == "inchisa"


def test_valorile_gresite_din_fisier_se_sar_cele_bune_raman(cale):
    cale.write_text(json.dumps({"format": FORMAT, "valori": {
        "aspect.tema": "mov", "desen.color": False, "etabs.perete_max": 500, "necunoscuta": 1},
        "module": {"raport": False, "inventat": True}}), encoding="utf-8")
    s = Setari(cale)
    assert s["aspect.tema"] == "inchisa" and s["etabs.perete_max"] == 3.0 and s["desen.color"] is False
    assert not s.modul_activ("raport") and "inventat" not in s.module()


@pytest.mark.parametrize("sectiune", [{"valori": [1]}, {"module": "abc"}, {"recente": 5}])
def test_sectiunile_de_alt_tip_nu_opresc_programul(cale, sectiune):
    cale.write_text(json.dumps({"format": FORMAT, **sectiune}), encoding="utf-8")
    Setari(cale)


@pytest.mark.parametrize("cheie, valoare", [
    ("aspect.tema", "mov"), ("desen.color", 1), ("etabs.perete_max", -1), ("etabs.perete_max", True),
    ("etabs.perete_max", float("nan")), ("desen.culoare_armare", "rosu"), ("desen.culoare_armare", "#12345g"),
    ("etabs.ignorate", ["a", 1]), ("etabs.ignorate", "a")])
def test_valoarea_gresita_e_refuzata_si_nu_se_salveaza(cale, cheie, valoare):
    s = Setari(cale)
    with pytest.raises(EroareAplicatie) as e:
        s.seteaza(cheie, valoare)
    assert e.value.cod == "setare_invalida" and not cale.exists()


def test_setarea_se_pastreaza_intre_sesiuni(cale):
    Setari(cale).seteaza("etabs.ignorate", ["x*"])
    assert Setari(cale)["etabs.ignorate"] == ["x*"]


@pytest.mark.parametrize("apel, cod", [
    (lambda s: s.seteaza("nu.exista", 1), "setare_necunoscuta"),
    (lambda s: s.seteaza_modul("nu_exista", True), "modul_necunoscut"),
    (lambda s: s.aplica_profil("mediu"), "profil_necunoscut")])
def test_numele_necunoscute(cale, apel, cod):
    with pytest.raises(EroareAplicatie) as e:
        apel(Setari(cale))
    assert e.value.cod == cod


def test_recentele_fara_dubluri_si_limitate(cale):
    s = Setari(cale)
    for i in range(MAX_RECENTE + 3):
        s.adauga_recent(f"C:/p{i}.grinzi")
    s.adauga_recent("c:/P5.grinzi")
    s.adauga_recent("c:\\P5.grinzi")  # același fișier, scris altfel
    assert len(s.recente()) == MAX_RECENTE and Path(s.recente()[0]) == Path("c:/P5.grinzi")
    assert len({Path(x) for x in s.recente()}) == MAX_RECENTE
    s.scoate_recent("C:/p5.grinzi")
    assert len(s.recente()) == MAX_RECENTE - 1 and Path("c:/P5.grinzi") not in map(Path, s.recente())


def test_resetarea_pastreaza_doar_recentele(cale):
    s = Setari(cale)
    s.seteaza("aspect.tema", "deschisa")
    s.seteaza_modul("raport", False)
    s.seteaza_implicit("antet", {"lucrare": "x"})
    s.adauga_recent("a.grinzi")
    s.reseteaza()
    s = Setari(cale)
    assert s["aspect.tema"] == "inchisa" and s.modul_activ("raport") and s.implicit("antet") is None
    assert s.recente() == ["a.grinzi"]
