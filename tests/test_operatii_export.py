"""Exportul schițelor: formate, mai multe grinzi deodată, nume de fișiere și mesajele de eroare."""

from __future__ import annotations

from pathlib import Path

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.dialoguri import FaraDialoguri, FaraTipar
from beam_calculator.aplicatie.erori import EroareAplicatie, LucrareAnulata
from beam_calculator.aplicatie.fisiere import cu_extensia, nume_sigur, scrie_intreg
from beam_calculator.aplicatie.operatii import export_desen as exp
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


class Tipar:
    def __init__(self):
        self.pagini = []

    def pdf(self, html, cale, pagina):
        self.pagini.append((html, pagina))
        Path(cale).write_bytes(b"%PDF")

    def png(self, svg, cale, latime):
        assert svg.startswith("<svg") and f'width="{latime}"' in svg
        Path(cale).write_bytes(b"PNG")


class Dialoguri:
    def __init__(self, cale=None):
        self.cale, self.cereri = cale, []

    def salveaza(self, filtru, nume, director=""):
        self.cereri.append((filtru, nume))
        return self.cale

    def folder(self, director=""):
        self.cereri.append("folder")
        return self.cale


class Progres:
    def __init__(self, opreste_la=None):
        self.pasi, self.opreste_la = [], opreste_la

    def progres(self, k, n, text=""):
        if k == self.opreste_la:
            raise LucrareAnulata("export")
        self.pasi.append((k, n))


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.proiect = Proiect(grinzi=[GrindaProiect(id=i, titlu=t, etaj=e, deschideri=deschideri_manuale(n))
                                for i, t, e, n in (("a", "G1", "E1", 1), ("b", "G2", "E1", 3), ("c", "G3", "E2", 1))])
    s.tipar, s.dialoguri = Tipar(), Dialoguri()
    return s


def unul(s, **date):
    return registru.apeleaza(s, "grinda.exporta_desen", {"id": "b", "vedere": "ansamblu", **date})


def multe(s, lucrare=None, **date):
    return exp.exporta_desene(s, lucrare or Progres(), **date)


def test_cele_trei_formate_dupa_nume_sau_cerute(s, tmp_path):
    assert unul(s, cale=str(tmp_path / "a.svg")) == "a.svg"
    assert unul(s, cale=str(tmp_path / "a.PNG")) == "a.PNG"
    assert unul(s, format="pdf", cale=str(tmp_path / "v1.2")) == "v1.2.pdf"
    assert unul(s, format="png", cale=str(tmp_path / "b.svg"), vedere="deschidere", deschidere=2) == "b.png"
    assert (tmp_path / "a.svg").read_text(encoding="utf-8").startswith("<svg")
    assert (tmp_path / "v1.2.pdf").read_bytes() == b"%PDF"
    html, pagina = s.tipar.pagini[0]
    assert html.count("<svg") == 1 and pagina.latime > pagina.inaltime  # grinda lungă: peisaj
    with pytest.raises(EroareAplicatie, match="se termine"):
        unul(s, cale=str(tmp_path / "a.txt"))
    assert not list(tmp_path.glob("~*"))


def test_dialogul_propune_numele_grinzii(s, tmp_path):
    assert unul(s, format="pdf") is None  # utilizatorul renunță
    assert unul(s) is None
    (un_filtru, nume), (filtre, fara_extensie) = s.dialoguri.cereri
    assert (un_filtru, nume) == (exp.FILTRE["pdf"], "G2 _ E1.pdf")
    assert filtre == list(exp.FILTRE.values()) and fara_extensie == "G2 _ E1"


def test_fara_fereastra_numai_svg(s, tmp_path):
    s.tipar, s.dialoguri = FaraTipar(), FaraDialoguri()
    assert unul(s, cale=str(tmp_path / "a.svg")) == "a.svg"
    for f in ("png", "pdf"):
        with pytest.raises(EroareAplicatie, match="fereastra"):
            unul(s, cale=str(tmp_path / f"a.{f}"))
    with pytest.raises(EroareAplicatie, match="fereastra"):
        s.dialoguri.folder()
    assert sorted(p.name for p in tmp_path.glob("a.*")) == ["a.svg"]


def test_foaia_creste_cand_textul_nu_s_ar_citi():
    desen = lambda lat, inalt: {"limite": {"latime": lat, "inaltime": inalt}, "elemente": [{"marime": 100}]}  # noqa: E731
    assert exp.alege_foaia([desen(10000, 3000)])[:2] == (297, 210)
    assert exp.alege_foaia([desen(3000, 5000)])[:2] == (210, 297)
    assert exp.alege_foaia([desen(10000, 3000), desen(40000, 3000)])[:2] == (420, 297)


def test_un_etaj_intr_un_singur_pdf(s, tmp_path):
    p = Progres()
    r = multe(s, p, etaj="E1", cale=str(tmp_path / "e1"))
    assert r == {"cale": str(tmp_path / "e1.pdf"), "grinzi": 2, "nedesenate": []}
    html, _ = s.tipar.pagini[0]
    assert html.count("<svg") == 2 and len(s.tipar.pagini) == 1
    assert p.pasi[0] == (0, 3) and p.pasi[-1] == (3, 3)


def test_cate_un_fisier_pe_grinda_fara_suprascriere(s, tmp_path):
    folder = tmp_path / "schite"
    folder.mkdir()
    (folder / "G1 _ E1.png").write_bytes(b"vechi")
    s.dialoguri.cale = str(folder)
    assert multe(s, format="png")["grinzi"] == 3
    assert (folder / "G1 _ E1.png").read_bytes() == b"vechi"
    assert sorted(p.name for p in folder.iterdir()) == ["G1 _ E1 (2).png", "G1 _ E1.png", "G2 _ E1.png", "G3 _ E2.png"]
    multe(s, format="pdf", un_singur_fisier=False, ids=["c"], cale=str(folder))
    assert (folder / "G3 _ E2.pdf").exists() and s.dialoguri.cereri == ["folder"]


def test_exportul_multiplu_refuza_clar_si_se_opreste(s, tmp_path):
    with pytest.raises(EroareAplicatie, match="Nu există grinzi"):
        multe(s, etaj="E9")
    with pytest.raises(EroareAplicatie, match="nu există"):
        multe(s, format="svg", cale=str(tmp_path / "lipsa"))
    assert multe(s) is None
    with pytest.raises(LucrareAnulata):
        multe(s, Progres(opreste_la=2), format="svg", cale=str(tmp_path))
    assert len(list(tmp_path.glob("*.svg"))) == 2  # cele scrise rămân


def test_o_grinda_care_nu_se_deseneaza_nu_opreste_restul(s, tmp_path, monkeypatch):
    real = exp._desen

    def stricat(p, g, vedere, i=None):
        if g.id == "b":
            raise EroareAplicatie("nu", "desen")
        return real(p, g, vedere, i)
    monkeypatch.setattr(exp, "_desen", stricat)
    r = multe(s, cale=str(tmp_path / "t.pdf"))
    assert r["grinzi"] == 2 and r["nedesenate"] == ["G2 · E1"]
    with pytest.raises(EroareAplicatie, match="Nicio grindă"):
        multe(s, ids=["b"], cale=str(tmp_path / "u.pdf"))


def test_eforturile_cer_modulul_pornit(s, tmp_path):
    s.setari.seteaza_modul("diagrame", True)
    assert unul(s, vedere="eforturi", cale=str(tmp_path / "m.svg")) == "m.svg"
    assert unul(s, vedere="eforturi", deschidere=1, cale=str(tmp_path / "d.svg")) == "d.svg"
    assert (tmp_path / "m.svg").read_text(encoding="utf-8") != (tmp_path / "d.svg").read_text(encoding="utf-8")
    s.setari.seteaza_modul("diagrame", False)
    with pytest.raises(EroareAplicatie, match="Diagramele de eforturi sunt oprite"):
        unul(s, vedere="eforturi", cale=str(tmp_path / "n.svg"))


def test_numele_extensia_si_scrierea_intreaga(tmp_path):
    assert nume_sigur("G1 · E+1", " -+") == "G1 _ E+1" and nume_sigur("a b") == "a_b"
    assert cu_extensia(Path("x.htm"), "html") == Path("x.htm")
    assert cu_extensia(Path("x.svg"), "pdf") == Path("x.pdf") and cu_extensia(Path("v1.2"), "png") == Path("v1.2.png")

    def cade(t):
        t.write_text("jumătate", encoding="utf-8")
        raise OSError("plin")
    with pytest.raises(EroareAplicatie, match="Desenul nu a putut fi salvat"):
        scrie_intreg(tmp_path / "d.svg", cade, "Desenul")
    assert not list(tmp_path.iterdir())
