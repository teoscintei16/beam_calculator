"""Compararea cu alt proiect, importul și exportul de grinzi."""

from __future__ import annotations

from pathlib import Path

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import Proiect

EXEMPLU = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.setari.seteaza_modul("comparare", True)
    s.inlocuieste_proiectul(Proiect.incarca(EXEMPLU), None)
    return s


@pytest.fixture
def altul(tmp_path):
    """Un proiect cu aceeași grindă (alt h) și una nouă."""
    p = Proiect.incarca(EXEMPLU)
    g = p.grinzi[0]
    g.deschideri[0].intrari["h"] += 50
    noua = Proiect.incarca(EXEMPLU).grinzi[0]
    noua.id, noua.titlu, noua.lant_id = "noua", "B nouă", ""
    p.grinzi.append(noua)
    return str(p.salveaza(tmp_path / "altul.grinzi"))


def apel(s, op, **date):
    return registru.apeleaza(s, f"comparare.{op}", date)


def cerere(s, altul, alese=(0, 1), dubluri="redenumeste"):
    f = apel(s, "deschide", cale=altul)
    return {"cale": f["cale"], "amprenta": f["amprenta"], "alese": list(alese), "dubluri": dubluri}


def test_deschide_arata_diferentele_fara_sa_schimbe_proiectul(s, altul):
    f = apel(s, "deschide", cale=altul)
    veche, noua = f["grinzi"]
    assert veche["existenta"] and any("h " in x for x in veche["diferente"])
    assert noua["existenta"] is None and noua["diferente"] == [] and noua["titlu"] == "B nouă"
    assert f["nume"] == "altul.grinzi" and not s.modificat and len(s.proiect.grinzi) == 1


@pytest.mark.parametrize("dubluri, adaugate, inlocuite, sarite, total", [
    ("redenumeste", 2, 0, 0, 3), ("sari", 1, 0, 1, 2), ("inlocuieste", 1, 1, 0, 2)])
def test_previzualizare_apoi_import_anulabil(s, altul, dubluri, adaugate, inlocuite, sarite, total):
    c = cerere(s, altul, dubluri=dubluri)
    p = apel(s, "previzualizeaza", **c)
    assert (len(p["adaugate"]), len(p["inlocuite"]), len(p["sarite"])) == (adaugate, inlocuite, sarite)
    assert p["confirmare"] == bool(inlocuite) and not s.modificat and len(s.proiect.grinzi) == 1
    r = apel(s, "importa", **c)
    assert len(r["adaugate"]) == adaugate + inlocuite and len(s.proiect.grinzi) == total and s.modificat
    assert all(d.rezultat for g in s.proiect.grinzi if g.titlu == "B nouă" for d in g.deschideri)
    s.anuleaza()
    assert len(s.proiect.grinzi) == 1


def test_totul_sarit_nu_lasa_pas_de_anulare(s, altul):
    r = apel(s, "importa", **cerere(s, altul, alese=[0], dubluri="sari"))
    assert r["adaugate"] == [] and r["sarite"] and not s.modificat and s.istoric()["anulare"] is None


def test_fisier_schimbat_intre_timp(s, altul):
    c = cerere(s, altul)
    p = Proiect.incarca(altul)
    p.grinzi.pop()
    p.salveaza(altul)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "importa", **c)
    assert e.value.cod == "fisier_schimbat" and not s.modificat


@pytest.mark.parametrize("continut, cod", [("nu e json", "proiect_necitit"), (None, "fara_grinzi")])
def test_fisiere_nepotrivite(s, tmp_path, continut, cod):
    f = tmp_path / "x.grinzi"
    if continut is None:
        Proiect().salveaza(f)
    else:
        f.write_text(continut, encoding="utf-8")
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "deschide", cale=str(f))
    assert e.value.cod == cod


def test_proiectul_deschis_si_alegerile_gresite(s, altul):
    for date in (cerere(s, altul, alese=[]), cerere(s, altul, alese=[9])):
        with pytest.raises(EroareAplicatie) as e:
            apel(s, "importa", **date)
        assert e.value.cod == "parametri"
    s.inlocuieste_proiectul(Proiect.incarca(altul), altul)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "deschide", cale=altul)
    assert e.value.cod == "acelasi_proiect"


def test_dialogurile_si_renuntarea(s, altul, tmp_path):
    class Dialoguri:
        def deschide(self, filtru, director=""):
            return None

        def salveaza(self, filtru, nume, director=""):
            assert nume == "grinzi_export.grinzi"
            return None

    s.dialoguri = Dialoguri()
    assert apel(s, "deschide") is None
    assert apel(s, "exporta", ids=[s.proiect.grinzi[0].id]) is None


def test_export(s, tmp_path):
    g = s.proiect.grinzi[0]
    r = apel(s, "exporta", ids=[g.id], cale=str(tmp_path / "doar"))
    assert r == {"cale": str(tmp_path / "doar.grinzi"), "grinzi": 1}
    assert Proiect.incarca(r["cale"]).grinzi[0].titlu == g.titlu and not s.modificat
    for date, cod in (({"ids": []}, "parametri"), ({"ids": ["nu"]}, "grinda_lipsa")):
        with pytest.raises(EroareAplicatie) as e:
            apel(s, "exporta", cale=str(tmp_path / "y"), **date)
        assert e.value.cod == cod


def test_modul_oprit(s):
    s.setari.seteaza_modul("comparare", False)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "deschide")
    assert e.value.cod == "modul_oprit"
