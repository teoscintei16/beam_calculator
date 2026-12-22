"""Operațiile regulilor de armare: schema din metadate, validarea, implicitele, anularea."""

from __future__ import annotations

import json

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale
from beam_calculator.propunere.reguli import Reguli, campuri_editabile


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


def apel(s, op, **date):
    return registru.apeleaza(s, f"reguli.{op}", date)


def test_schema_cuprinde_toate_campurile_cu_metadate(s):
    r = apel(s, "schema")
    campuri = [c for g in r["grupuri"] for c in g["campuri"]]
    assert sorted(c["cheie"] for c in campuri) == sorted(f.name for f in campuri_editabile())
    assert all(c["eticheta"] for c in campuri) and r["criterii"]
    tipuri = {c["cheie"]: c["tip"] for c in campuri}
    assert tipuri["diametre"] == "lista_numere" and tipuri["bare_rand1_dupa_latime"] == "tabel_latime"
    assert tipuri["metoda_Mrd"] == "alegere" and tipuri["randuri_maxim"] == "intreg"
    assert tipuri["raport_minim"] == "numar" and tipuri["mix_simetric"] == "comutator"
    json.dumps(r)


def test_valorile_fara_reguli_in_proiect(s):
    assert apel(s, "valori")["sursa"] == "documente"
    s.setari.seteaza_implicit("reguli", {"raport_maxim": 2.0})
    r = apel(s, "valori")
    assert r["sursa"] == "implicite" and r["valori"]["raport_maxim"] == 2.0


def test_implicitele_stricate_cad_pe_documente(s):
    s.setari.seteaza_implicit("reguli", {"raport_maxim": "mult"})
    assert apel(s, "valori")["sursa"] == "documente"


def test_seteaza_partial_si_anulare(s):
    r = apel(s, "seteaza", valori={"raport_maxim": 2, "diametre": [20, 14, 14]})
    assert r["sursa"] == "proiect" and r["valori"]["raport_maxim"] == 2.0 and r["valori"]["diametre"] == [14.0, 20.0]
    assert Reguli.din_dict(s.proiect.reguli_armare).raport_maxim == 2.0 and s.modificat
    assert s.setari.implicit("reguli") is None
    s.anuleaza()
    assert s.proiect.reguli_armare == {}


def test_ca_implicite_fara_schimbari_nu_face_pas_de_istoric(s):
    apel(s, "seteaza", valori={}, ca_implicite=True)
    assert s.setari.implicit("reguli")["raport_maxim"] == 1.5 and s.istoric()["anulare"] is None


@pytest.mark.parametrize("valori", [
    {"raport_maxim": 99}, {"raport_maxim": "2"}, {"inventata": 1}, {"diametre": []}, {"diametre": [-1]},
    {"bare_rand1_dupa_latime": [[250]]}, {"bare_rand1_dupa_latime": [[250, 2.5]]}, {"metoda_Mrd": "alta"},
    {"profile": []}, {"profile": [{"max_randuri": 2}]}, {"profile": [{"nume": "x", "max_randuri": 9}]},
    {"profile": [{"nume": "x", "max_bare_rand1": "multe"}]}, {"profile": [{"nume": "x", "max_bare_rand2": -1}]}])
def test_valorile_gresite_nu_schimba_proiectul(s, valori):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "seteaza", valori=valori)
    assert e.value.cod in ("regula_invalida", "regula_necunoscuta")
    assert s.proiect.reguli_armare == {} and not s.modificat


def test_mesajul_foloseste_eticheta(s):
    with pytest.raises(EroareAplicatie, match="MRd / MEd maxim"):
        apel(s, "seteaza", valori={"raport_maxim": 99})


def test_criteriile_se_pot_reordona(s):
    criterii = apel(s, "valori")["valori"]["criterii_simpla"]
    r = apel(s, "seteaza", valori={"criterii_simpla": criterii[::-1]})
    assert r["valori"]["criterii_simpla"][0]["cheie"] == criterii[-1]["cheie"]


class Dialoguri:
    def __init__(self, cale):
        self.cale, self.cerute = cale, []

    def deschide(self, filtru, director=""):
        return self.cale

    def salveaza(self, filtru, nume, director=""):
        self.cerute.append(nume)
        return self.cale


def test_salvare_si_incarcare(s, tmp_path):
    cale = tmp_path / "r.json"
    apel(s, "seteaza", valori={"raport_maxim": 2})
    s.dialoguri = Dialoguri(str(cale))
    assert apel(s, "salveaza") == str(cale) and s.dialoguri.cerute == ["reguli_armare.json"]
    # fișierul e cel citit și de CLI și de interfața veche
    assert Reguli.incarca(cale).raport_maxim == 2.0
    alta = Sesiune(Setari(tmp_path / "alta.json"))
    r = apel(alta, "incarca", cale=str(cale))
    assert r["valori"]["raport_maxim"] == 2.0 and r["sursa"] == "proiect" and alta.modificat
    alta.anuleaza()
    assert alta.proiect.reguli_armare == {}


def test_renuntarea_la_dialog_nu_schimba_nimic(s):
    s.dialoguri = Dialoguri(None)
    assert apel(s, "incarca") is None and apel(s, "salveaza") is None and not s.modificat


@pytest.mark.parametrize("continut", [None, "{", "[1]", '{"format": "altceva"}', '{"raport_maxim": 99}',
                                      '{"profile": []}'])
def test_fisierul_de_reguli_gresit(s, tmp_path, continut):
    cale = tmp_path / "r.json"
    if continut is not None:
        cale.write_text(continut, encoding="utf-8")
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "incarca", cale=str(cale))
    assert e.value.cod == "fisier" and not s.modificat


def test_salvarea_intr_un_folder_inexistent(s, tmp_path):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "salveaza", cale=str(tmp_path / "nu" / "r.json"))
    assert e.value.cod == "fisier"


def test_din_documente_trece_peste_implicitele_utilizatorului(s):
    s.setari.seteaza_implicit("reguli", {"raport_maxim": 2.0})
    r = apel(s, "din_documente")
    assert r["valori"]["raport_maxim"] == 1.5 and r["implicite"]["raport_maxim"] == 2.0 and r["sursa"] == "proiect"


def test_regulile_schimbate_nu_recalculeaza(s):
    """Ca în interfața veche: rezultatele salvate rămân până la recalculare."""
    g = GrindaProiect(id="g", titlu="B1", deschideri=deschideri_manuale(1))
    g.deschideri[0].rezultat = {"ok": True, "atentionari": ["veche"]}
    s.inlocuieste_proiectul(Proiect(grinzi=[g]), None)
    apel(s, "seteaza", valori={"raport_maxim": 2})
    assert s.grinda("g").deschideri[0].rezultat == {"ok": True, "atentionari": ["veche"]}
