"""Operațiile raportului: HTML, datele lucrării, exportul ca lucrare."""

from __future__ import annotations

import threading
from copy import deepcopy
from pathlib import Path

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.lucrari import Lucrare
from beam_calculator.aplicatie.operatii import raport
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import Proiect

EXEMPLU = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(Proiect.incarca(EXEMPLU), None)
    return s


@pytest.fixture(autouse=True)
def fara_furnizor(monkeypatch):
    monkeypatch.setattr(raport, "_furnizor", None)


class TiparSimulat:
    def __init__(self):
        self.apeluri = []

    def pdf(self, html, cale):
        self.apeluri.append(cale)
        Path(cale).write_bytes(b"%PDF-" + html.encode("utf-8"))


def apel(s, op, **date):
    return registru.apeleaza(s, f"raport.{op}", date)


def asteapta(s, **date):
    final, primite = threading.Event(), []

    def abonat(nume, d):
        if nume == "lucrare" and d["stare"] != "ruleaza":
            primite.append(d)
            final.set()

    renunta = s.evenimente.aboneaza(abonat)
    apel(s, "exporta", **date)
    assert final.wait(120)
    renunta()
    return primite[0]


def test_html_pe_grinda_si_pe_deschidere(s):
    g = s.proiect.grinzi[0]
    r = apel(s, "html", id=g.id, deschideri=[0])
    assert r["html"].startswith("<!DOCTYPE html>") and r["titlu"] == g.titlu and not r["cu_schite"]
    assert f"deschiderea {g.deschideri[0].index} ·" in r["html"]
    assert f"deschiderea {g.deschideri[1].index} ·" not in r["html"]


def test_schitele_vin_implicit_din_desen(s):
    g = s.proiect.grinzi[0]
    schite = raport.schite_din_desen(s.proiect, [g], {g.id: {1}})
    assert list(schite) == [(g.id, 1)] and schite[(g.id, 1)].lstrip().startswith(("<svg", "<?xml"))
    raport.seteaza_furnizor_schite(raport.schite_din_desen)
    assert apel(s, "html", id=g.id, deschideri=[0])["cu_schite"]


def test_furnizorul_de_schite(s, monkeypatch):
    primit = []

    def schite(proiect, grinzi, deschideri):
        primit.append(deschideri)
        return {(grinzi[0].id, 0): "<svg xmlns='http://www.w3.org/2000/svg'/>"}

    raport.seteaza_furnizor_schite(schite)
    r = apel(s, "html")
    assert r["cu_schite"] and "schița armării" in r["html"] and r["titlu"] == "Tot proiectul" and primit == [None]


@pytest.mark.parametrize("date, cod", [
    ({"id": "nu"}, "grinda_lipsa"), ({"deschideri": [0]}, "parametri"), ({"id": "PRIMA", "deschideri": []}, "deschidere"),
    ({"id": "PRIMA", "deschideri": [99]}, "deschidere")])
def test_html_cu_alegeri_gresite(s, date, cod):
    if date.get("id") == "PRIMA":
        date["id"] = s.proiect.grinzi[0].id
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "html", **date)
    assert e.value.cod == cod


def test_proiect_gol_si_modul_oprit(tmp_path):
    s = Sesiune(Setari(tmp_path / "s.json"))
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "html")
    assert e.value.cod == "raport_gol"
    s.setari.seteaza_modul("raport", False)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "antet")
    assert e.value.cod == "modul_oprit"


def test_antetul(s):
    r = apel(s, "seteaza_antet", valori={"lucrare": "  Bloc P+4 ", "beneficiar": ""}, ca_implicite=True)
    assert next(c for c in r if c["cheie"] == "lucrare")["valoare"] == "Bloc P+4"
    assert s.proiect.antet["lucrare"] == "Bloc P+4" and "beneficiar" not in s.proiect.antet
    assert s.setari.implicit("antet")["lucrare"] == "Bloc P+4"
    assert "Bloc P+4" in apel(s, "html")["html"]
    s.anuleaza()
    assert s.proiect.antet.get("lucrare") != "Bloc P+4"


@pytest.mark.parametrize("valori", [{"inventat": "x"}, {"lucrare": 3}])
def test_antet_invalid(s, valori):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "seteaza_antet", valori=valori)
    assert e.value.cod == "antet_invalid" and not s.modificat


def test_export_pdf_prin_tiparul_ferestrei(s, tmp_path):
    s.tipar = TiparSimulat()
    cale = tmp_path / "r.pdf"
    d = asteapta(s, cale=str(cale))
    assert d["stare"] == "gata" and d["rezultat"] == {"cale": str(cale), "grinzi": len(s.proiect.grinzi)}
    assert cale.read_bytes().startswith(b"%PDF-<!DOCTYPE html>") and b"<math" in cale.read_bytes()
    assert Path(s.tipar.apeluri[0]).suffix == ".pdf" and list(tmp_path.iterdir()) == [cale]


def test_pdf_fara_fereastra_spune_ce_sa_faci(s, tmp_path):
    d = asteapta(s, cale=str(tmp_path / "r.pdf"))
    assert d["stare"] == "eroare" and d["eroare"]["cod"] == "fara_tipar" and "HTML" in d["eroare"]["mesaj"]
    assert list(tmp_path.glob("*.pdf")) == []


def test_pdf_esuat_nu_strica_fisierul_existent(s, tmp_path):
    class Stricat:
        def pdf(self, html, cale):
            Path(cale).write_bytes(b"pe jumatate")
            raise EroareAplicatie("PDF-ul nu a putut fi scris.", "pdf")

    s.tipar = Stricat()
    cale = tmp_path / "r.pdf"
    cale.write_bytes(b"vechi")
    d = asteapta(s, cale=str(cale))
    assert d["eroare"]["cod"] == "pdf" and cale.read_bytes() == b"vechi" and list(tmp_path.iterdir()) == [cale]


@pytest.mark.parametrize("dat, format_, scris", [
    ("r.pdf", "html", "r.html"), ("r.html", "pdf", "r.pdf"), ("r", "html", "r.html"),
    ("raport v1.2", "pdf", "raport v1.2.pdf"), ("r.HTM", "html", "r.HTM")])
def test_extensia_urmeaza_formatul(s, tmp_path, dat, format_, scris):
    s.tipar = TiparSimulat()
    d = asteapta(s, cale=str(tmp_path / dat), format=format_)
    assert d["stare"] == "gata" and Path(d["rezultat"]["cale"]) == tmp_path / scris and (tmp_path / scris).exists()


def test_export(s, tmp_path):
    cale = tmp_path / "r.html"
    d = asteapta(s, cale=str(cale), format="html")
    assert d["stare"] == "gata" and d["rezultat"] == {"cale": str(cale), "grinzi": len(s.proiect.grinzi)}
    assert cale.read_text(encoding="utf-8").startswith("<!DOCTYPE html>") and not s.modificat


def test_export_in_folder_inexistent(s, tmp_path):
    d = asteapta(s, cale=str(tmp_path / "nu" / "r.html"), format="html")
    assert d["stare"] == "eroare" and d["eroare"]["cod"] == "fisier"


def test_oprirea_exportului_nu_lasa_fisier(s, tmp_path, monkeypatch):
    original = Lucrare.progres

    def opreste(self, k, n, text=""):
        if k >= 1:
            self.opreste()
        return original(self, k, n, text)

    monkeypatch.setattr(Lucrare, "progres", opreste)
    d = asteapta(s, cale=str(tmp_path / "r.html"), format="html")
    assert d["stare"] == "anulata" and not (tmp_path / "r.html").exists()


def test_export_fara_cale_cere_dialogul(s, tmp_path):
    cerute, filtre = [], []

    class Dialoguri:
        def salveaza(self, filtru, nume, director=""):
            cerute.append(nume)
            filtre.append(filtru)
            return str(tmp_path / nume) if len(cerute) == 1 else None

    s.dialoguri, s.tipar = Dialoguri(), TiparSimulat()
    g = s.proiect.grinzi[0]
    d = asteapta(s, ids=[g.id])
    assert d["stare"] == "gata" and Path(d["rezultat"]["cale"]).exists() and cerute[0].startswith("raport_")
    d = asteapta(s, format="html")
    assert d["stare"] == "gata" and d["rezultat"] is None
    assert filtre == ["Raport PDF (*.pdf)", "Raport HTML (*.html)"] and cerute[0].endswith(".pdf")


def test_export_numai_unele_deschideri(s, tmp_path):
    g = s.proiect.grinzi[0]
    cale = tmp_path / "d.html"
    assert asteapta(s, cale=str(cale), ids=[g.id], deschideri=[1], format="html")["stare"] == "gata"
    text = cale.read_text(encoding="utf-8")
    assert f"deschiderea {g.deschideri[1].index} ·" in text and f"deschiderea {g.deschideri[0].index} ·" not in text
    d = asteapta(s, cale=str(cale), deschideri=[0])
    assert d["stare"] == "eroare" and d["eroare"]["cod"] == "parametri"


@pytest.mark.parametrize("cu_desen", [False, True])
def test_progresul_pe_grinda_nu_schimba_raportul(s, tmp_path, monkeypatch, cu_desen):
    if cu_desen:
        monkeypatch.setattr(raport, "_furnizor", raport.schite_din_desen)
    with s.modifica("două grinzi") as p:
        a = p.grinzi[0]
        b = deepcopy(a)
        b.id, b.titlu = "a-doua", "B9"
        p.grinzi.append(b)
        p.antet = {"data": "1.01.2026"}
    pasi = []
    original = Lucrare.progres

    def noteaza(self, k, n, text=""):
        pasi.append((k, n, text))
        return original(self, k, n, text)

    monkeypatch.setattr(Lucrare, "progres", noteaza)
    cale = tmp_path / "r.html"
    assert asteapta(s, cale=str(cale), format="html")["stare"] == "gata"
    assert cale.read_text(encoding="utf-8") == apel(s, "html")["html"]
    assert [(k, n) for k, n, _ in pasi] == [(k, 5) for k in range(0 if cu_desen else 2, 6)]
    assert "B9" in pasi[-3][2] and a.titlu in pasi[-4][2]


def test_oprirea_intre_grinzi(s, tmp_path, monkeypatch):
    with s.modifica("două grinzi") as p:
        b = deepcopy(p.grinzi[0])
        b.id = "a-doua"
        p.grinzi.append(b)
    original, texte = Lucrare.progres, []

    def opreste(self, k, n, text=""):
        texte.append(text)
        if k == 2:
            self.opreste()
        return original(self, k, n, text)

    monkeypatch.setattr(Lucrare, "progres", opreste)
    assert asteapta(s, cale=str(tmp_path / "r.html"))["stare"] == "anulata"
    assert len(texte) == 1 and not (tmp_path / "r.html").exists()
