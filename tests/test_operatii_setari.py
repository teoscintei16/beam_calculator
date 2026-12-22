"""Operațiile de setări, prin registru, cu fișierul de setări în `tmp_path`."""

from __future__ import annotations

import json

import pytest

from beam_calculator.aplicatie import module, registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import FORMAT, SCHEMA, Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


def apel(s, op, **date):
    return registru.apeleaza(s, f"setari.{op}", date)


def test_toate_da_schema_valorile_si_modulele(s):
    r = apel(s, "toate")
    assert [c["cheie"] for c in r["schema"]] == [x.cheie for x in SCHEMA]
    assert set(r["valori"]) == {x.cheie for x in SCHEMA} and r["profil"] == "complet"
    assert [m["cheie"] for m in r["module"]] == [m.cheie for m in module.CATALOG]
    json.dumps(r)


def test_seteaza_modul_profil_reseteaza(s):
    primite = []
    s.evenimente.aboneaza(lambda nume, d: primite.append(nume))
    assert apel(s, "seteaza", cheie="aspect.tema", valoare="deschisa")["valori"]["aspect.tema"] == "deschisa"
    assert apel(s, "modul", cheie="raport", activ=False)["profil"] == "personalizat"
    assert apel(s, "profil", nume="simplu")["profil"] == "simplu"
    r = apel(s, "reseteaza")
    assert r["profil"] == "complet" and r["valori"]["aspect.tema"] == "inchisa"
    assert primite == ["setari"] * 4


def test_modulul_oprit_cu_date_in_proiect_se_anunta(s):
    g = GrindaProiect(id="g", titlu="B1", deschideri=deschideri_manuale(1))
    g.deschideri[0].intrari["redistribuire_camp"] = {"I": 0.1, "J": 0.0}
    s.inlocuieste_proiectul(Proiect(grinzi=[g]), None)

    def stare(r):
        return next(m for m in r["module"] if m["cheie"] == "redistribuire_camp")

    assert not stare(apel(s, "toate"))["date_in_proiect"]  # pornit: nimic de anunțat
    assert stare(apel(s, "modul", cheie="redistribuire_camp", activ=False))["date_in_proiect"]


def test_export_si_import(s, tmp_path):
    s.setari.seteaza("aspect.tema", "deschisa")
    s.setari.seteaza_modul("propunere", False)
    s.setari.seteaza_implicit("antet", {"lucrare": "Bloc"})
    s.setari.adauga_recent("secret.grinzi")
    cale = tmp_path / "export.json"
    assert apel(s, "exporta", cale=str(cale)) == str(cale)
    assert "secret" not in cale.read_text(encoding="utf-8")
    alta = Sesiune(Setari(tmp_path / "alta.json"))
    assert apel(alta, "importa", cale=str(cale)) == []
    assert alta.setari.valori() == s.setari.valori() and alta.setari.module() == s.setari.module()
    assert alta.setari.implicit("antet") == {"lucrare": "Bloc"}


def test_importul_sare_si_raporteaza_valorile_gresite(s, tmp_path):
    cale = tmp_path / "i.json"
    cale.write_text(json.dumps({"format": FORMAT, "versiune": 1, "valori": {
        "aspect.tema": "mov", "desen.color": False, "x.y": 1},
        "module": {"inventat": True, "raport": "da", "propunere": False, "propunere_tot": True},
        "implicite": {"reguli": {"diametru_minim": 999}, "altceva": 1, "antet": 3}}), encoding="utf-8")
    probleme = apel(s, "importa", cale=str(cale))
    text = "\n".join(probleme)
    for bucata in ("Tema", "x.y", "inventat", "raport", "Regulile de armare", "altceva", "antet", "dependențelor"):
        assert bucata in text
    assert s.setari["desen.color"] is False and s.setari.implicit("reguli") is None
    assert s.setari.modul_activ("propunere_tot") and s.setari.modul_activ("propunere")


@pytest.mark.parametrize("continut, cod", [
    (None, "fisier"), ("{", "fisier"), ('{"format": "x"}', "format"),
    (json.dumps({"format": FORMAT, "versiune": 99}), "versiune")])
def test_importul_unui_fisier_nepotrivit(s, tmp_path, continut, cod):
    cale = tmp_path / "i.json"
    if continut is not None:
        cale.write_text(continut, encoding="utf-8")
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "importa", cale=str(cale))
    assert e.value.cod == cod


def test_exportul_intr_un_folder_inexistent(s, tmp_path):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "exporta", cale=str(tmp_path / "nu" / "e.json"))
    assert e.value.cod == "fisier"


class Dialoguri:
    def __init__(self, cale):
        self.cale = cale

    def deschide(self, filtru, director=""):
        return self.cale

    def salveaza(self, filtru, nume, director=""):
        return self.cale


def test_fara_cale_se_cere_dialogului(s, tmp_path):
    s.dialoguri = Dialoguri(str(tmp_path / "d.json"))
    assert apel(s, "exporta") == str(tmp_path / "d.json") and apel(s, "importa") == []
    s.dialoguri = Dialoguri(None)
    assert apel(s, "exporta") is None and apel(s, "importa") is None


def vechi(tmp_path, setari, versiune=1):
    cale = tmp_path / "vechi.json"
    cale.write_text(json.dumps({"format": "beam_calculator.setari", "versiune": versiune, "setari": setari}),
                    encoding="utf-8")
    return str(cale)


def test_importul_setarilor_din_interfata_veche(s, tmp_path):
    probleme = apel(s, "importa", cale=vechi(tmp_path, {
        "interfata/tema": "auto", "lant/perete_max": 4.5, "lant/ignorate": ["x*"], "etabs/seism": "ENVE",
        "etabs/grav": "GS", "materiale/implicite": {"beton": "C25/30"}, "propunere/reguli": {"raport_maxim": 2},
        "raport/antet": {"lucrare": "Bloc"}}))
    assert probleme == []
    assert s.setari["aspect.tema"] == "sistem" and s.setari["etabs.perete_max"] == 4.5
    assert s.setari["etabs.ignorate"] == ["x*"]
    assert s.setari.implicit("combinatii") == {"seismica": "ENVE", "gravitationala": "GS"}
    assert s.setari.implicit("materiale") == {"beton": "C25/30"}
    assert s.setari.implicit("reguli") == {"raport_maxim": 2} and s.setari.implicit("antet") == {"lucrare": "Bloc"}
    assert s.setari.module() == module.profil(module.COMPLET)


def test_importul_vechi_listeaza_ce_nu_are_corespondent(s, tmp_path):
    probleme = apel(s, "importa", cale=vechi(tmp_path, {
        "reguli_lanturi/abc": [["B1", "B2"]], "altceva/x": 1, "interfata/tema": "mov", "etabs/grav": 3,
        "propunere/reguli": {"raport_maxim": 99}, "lant/perete_max": 2}))
    text = "\n".join(probleme)
    for bucata in ("reguli_lanturi/abc", "altceva/x", "Tema", "etabs/grav", "Regulile de armare"):
        assert bucata in text
    assert len(probleme) == 5 and s.setari["etabs.perete_max"] == 2


def test_importul_vechi_de_versiune_mai_noua(s, tmp_path):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "importa", cale=vechi(tmp_path, {}, versiune=2))
    assert e.value.cod == "versiune"


def test_materialele_grinzii_devin_implicite(tmp_path):
    from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale
    s = Sesiune(Setari(tmp_path / "m.json"))
    g = GrindaProiect(id="g", titlu="B1", deschideri=deschideri_manuale(1))
    g.materiale.update(beton="C40/50", fyk=500.0)
    s.inlocuieste_proiectul(Proiect(grinzi=[g]), None)
    assert registru.apeleaza(s, "setari.materiale_implicite", {"id": "g"}) == "C40/50, fyk = 500"
    assert s.setari.implicit("materiale") == g.materiale and not s.modificat
