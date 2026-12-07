"""Teste pe proiecte .grinzi complete, cu exemple fictive deschise și de CLI sau GUI."""

import math
import shutil
from pathlib import Path

import pytest

from beam_calculator import armare, calculeaza
from beam_calculator.proiect import Proiect, configuratie, date_deschidere, fata_vecina

from .test_cli import rulez


EXEMPLE = Path(__file__).with_name("proiecte")
FISIERE = ("grinda_simpla", "grinda_continua", "pachet_niveluri", "proiect_vechi")


def _copie(tmp_path, nume):
    cale = tmp_path / f"{nume}.grinzi"
    shutil.copyfile(EXEMPLE / cale.name, cale)
    return cale


@pytest.mark.parametrize("nume", FISIERE)
def test_salvare_reincarcare_fara_pierdere_de_date(nume, tmp_path):
    cale = _copie(tmp_path, nume)
    vechi = cale.read_bytes()
    initial = Proiect.incarca(cale)
    initial.salveaza(cale)
    assert Proiect.incarca(cale).ca_dict() == initial.ca_dict()
    assert cale.with_suffix(".grinzi.bak").read_bytes() == vechi
    assert not list(tmp_path.glob("*.tmp"))


def test_inlocuire_esuată_pastreaza_proiectul_deschis(tmp_path, monkeypatch):
    cale = _copie(tmp_path, "grinda_simpla")
    vechi = cale.read_bytes()
    pr = Proiect.incarca(cale)
    pr.note = "Această scriere este întreruptă."

    def esueaza(*_):
        raise PermissionError("Destinația este blocată de alt proces.")

    monkeypatch.setattr(Path, "replace", esueaza)
    with pytest.raises(PermissionError):
        pr.salveaza(cale)
    assert cale.read_bytes() == vechi
    assert not list(tmp_path.glob("*.tmp"))


def test_referinta_independenta_la_incovoiere_si_taiere():
    g, = Proiect.incarca(EXEMPLE / "grinda_simpla.grinzi").grinzi
    d, = g.deschideri
    r = calculeaza(date_deschidere(d, g.materiale))
    As = 3 * math.pi * 20**2 / 4
    d_jos = 600 - 30 - 10 - 20 / 2
    fcd = 35 / 1.5
    x = As * 435 / (0.8 * 400 * fcd)
    MRd = As * 435 * (d_jos - 0.4 * x) / 1e6
    assert r.sectiuni["jos"].M_Ed == 110.0
    assert r.sectiuni["jos"].M_Rd == pytest.approx(MRd)
    assert r.forte_taietoare.L == 4.9
    assert r.forte_taietoare.V_A1 == pytest.approx(58 + 1.2 * (r.sectiuni["st"].M_Rd + MRd) / 4.9)  # statică
    zone = r.forte_taietoare.etrieri_zone
    assert [zone[k]["lungime"] for k in ("st", "camp", "dr")] == pytest.approx([0.9, 3.2, 0.8])
    assert zone["st"]["V_Rd_s"] / zone["dr"]["V_Rd_s"] == pytest.approx((10**2 + 8**2) / 10**2)


def test_calcul_si_editare_intrerupta_lasa_fisierul_neschimbat(tmp_path, capsys):
    cale = _copie(tmp_path, "grinda_simpla")
    initial = cale.read_bytes()
    cod, r = rulez(capsys, "calcul", cale, "G-S")
    assert cod == 0 and r["grinzi"][0]["deschideri"][0]["ok"]
    assert cale.read_bytes() == initial
    cod, eroare = rulez(capsys, "grinda", "seteaza", cale, "G-S", "b=450", "camp.M_max=abc")
    assert cod == 1 and "camp.M_max" in eroare["eroare"]
    assert cale.read_bytes() == initial


def test_grinda_continua_pastreaza_randul_comun_si_calaretii(tmp_path, capsys):
    cale = _copie(tmp_path, "grinda_continua")
    assert rulez(capsys, "calcul", cale, "--salveaza")[0] == 0
    g, = Proiect.incarca(cale).grinzi
    d1, d2 = g.deschideri
    assert fata_vecina(g, 0, "dr") == (1, "st", True)
    r1, r2 = configuratie(d1.intrari, "dr"), configuratie(d2.intrari, "st")
    assert r1[0] == r2[0] == ((4, 22.0),)
    assert r1[1:] == (((2, 20.0),),) and r2[1:] == (((2, 16.0),),)
    assert d1.rezultat["sectiuni"]["dr"]["As"] > d2.rezultat["sectiuni"]["st"]["As"]


def test_afisarea_alternativelor_nu_schimba_varianta_aplicata(tmp_path, capsys):
    cale = _copie(tmp_path, "grinda_simpla")
    cod, r = rulez(capsys, "propune", cale, "G-S", "--alternative", "--aplica", "1")
    assert cod == 0 and r["selectata"] == r["aplicata"] == 1
    asteptat = r["alternative"][0]["armare"]
    g, = Proiect.incarca(cale).grinzi
    salvat = [{k: armare.text(configuratie(d.intrari, k)) for k in ("jos", "st", "dr")} for d in g.deschideri]
    assert salvat == asteptat
    assert [d["armare"] for d in r["verificare_calcul"]] == asteptat


def test_format_istoric_lungimi_si_etrieri(tmp_path):
    cale = _copie(tmp_path, "proiect_vechi")
    pr = Proiect.incarca(cale)
    g, = pr.grinzi
    d, = g.deschideri
    assert (d.intrari["L"], d.lumina()) == (5.2, 4.8)
    assert d.intrari["etrieri"] == [[8.0, 120.0, 2, 180.0], [8.0, 120.0, 2, 180.0]]
    assert g.materiale["beton"] == "C25/30" and g.materiale["fyd"] == 435.0
    pr.salveaza(cale)
    assert Proiect.incarca(cale).ca_dict() == pr.ca_dict()


def test_pachet_provenienta_si_fisier_exportat(tmp_path, capsys):
    cale = _copie(tmp_path, "pachet_niveluri")
    cod, rezultat = rulez(capsys, "proiect", "pachet", cale, "P-E2", "P", "E1", "E2")
    assert cod == 0 and len(rezultat["grinzi"]) == 2
    simpla, = [g for g in Proiect.incarca(cale).grinzi if g.pachet and len(g.deschideri) == 1]
    d, = simpla.deschideri
    assert d.intrari["eforturi"]["I"]["M_min"] == -150
    assert d.etabs["surse_pachet"]["I.M_min"]["etaj"] == "E1"
    assert d.etabs["surse_pachet"]["I.V_G"]["etaj"] == "P"

    extras = tmp_path / "varianta.grinzi"
    cod, _ = rulez(capsys, "proiect", "exporta", cale, simpla.id, "-o", extras)
    assert cod == 0 and Proiect.incarca(extras).grinzi[0].surse_pachet == simpla.surse_pachet
    dest = tmp_path / "dest.grinzi"
    assert rulez(capsys, "proiect", "nou", dest)[0] == 0
    assert rulez(capsys, "proiect", "importa", dest, cale)[0] == 0
    pr = Proiect.incarca(dest)
    assert pr.pachete == {"P-E2": ["P", "E1", "E2"]}
    importata, = [g for g in pr.grinzi if g.pachet and len(g.deschideri) == 1]
    assert all(pr.grinda(id_) is not None for id_ in importata.surse_pachet)
    r = importata.deschideri[0].etabs["surse_pachet"]["I.M_min"]
    assert pr.grinda(r["grinda"]).etaj == "E1"


def test_conflict_de_pachet_opreste_importul_inainte_de_scriere(tmp_path, capsys):
    cale = _copie(tmp_path, "pachet_niveluri")
    assert rulez(capsys, "proiect", "pachet", cale, "P-E2", "P", "E1", "E2")[0] == 0
    dest = tmp_path / "dest.grinzi"
    Proiect(pachete={"P-E2": ["E1", "E2"]}).salveaza(dest)
    initial = dest.read_bytes()
    cod, r = rulez(capsys, "proiect", "importa", dest, cale)
    assert cod == 1 and "P-E2" in r["eroare"]
    assert dest.read_bytes() == initial and not dest.with_suffix(".grinzi.bak").exists()


@pytest.mark.parametrize(("format_", "magic"), [("png", b"\x89PNG\r\n\x1a\n"), ("svg", b"<?xml"), ("pdf", b"%PDF-")])
def test_schita_nativa_are_formatul_cerut(format_, magic, tmp_path, capsys):
    pytest.importorskip("PySide6")
    cale = _copie(tmp_path, "grinda_continua")
    iesire = tmp_path / "schite"
    cod, _ = rulez(capsys, "schita", cale, "G-C", "-o", iesire, "--format", format_, "--vederi", "grinda")
    assert cod == 0
    schita, = iesire.rglob(f"*.{format_}")
    assert schita.read_bytes().startswith(magic)


def test_raport_compact_pastreaza_schita_si_rezultatele(tmp_path, capsys):
    pytest.importorskip("PySide6")
    pytest.importorskip("matplotlib")
    cale = _copie(tmp_path, "grinda_simpla")
    integral, compact = (tmp_path / f"{n}.html" for n in ("integral", "compact"))
    cod, i = rulez(capsys, "raport", cale, "G-S", "-o", integral)
    assert cod == 0
    cod, c = rulez(capsys, "raport", cale, "G-S", "--compact", "-o", compact)
    assert cod == 0 and c["schite_numar"] == i["schite_numar"] == 1
    assert not c["schite_lipsa"] and c["octeti"] < i["octeti"]
    a, b = [h.read_text(encoding="utf-8") for h in (integral, compact)]
    assert "Pasul 12" in a and "Pasul 12" not in b
    assert "V<sub>Rd,s</sub>" in a and "V<sub>Rd,s</sub>" in b


def test_raport_indica_deschiderea_cu_schita_lipsa(tmp_path, capsys, monkeypatch):
    pytest.importorskip("PySide6")
    from beam_calculator.gui import dialog_raport

    cale = _copie(tmp_path, "grinda_continua")
    original = dialog_raport.schite_svg

    def schite_partial(grinzi, director):
        return original(grinzi, director, {grinzi[0].id: {0}})

    monkeypatch.setattr(dialog_raport, "schite_svg", schite_partial)
    html = tmp_path / "raport.html"
    cod, r = rulez(capsys, "raport", cale, "G-C", "--compact", "-o", html)
    assert cod == 0 and (r["schite_numar"], r["schite_asteptate"]) == (1, 2)
    assert r["schite_lipsa"] == [{"grinda": "f00000000002", "deschidere": 2}]
    assert html.read_text(encoding="utf-8").count("data:image/svg+xml;base64") == 1


def test_grinda_stearsa_din_copie_ramane_in_backup(tmp_path, capsys):
    cale = _copie(tmp_path, "grinda_simpla")
    assert rulez(capsys, "grinda", "sterge", cale, "G-S")[0] == 0
    assert not Proiect.incarca(cale).grinzi
    assert Proiect.incarca(cale.with_suffix(".grinzi.bak")).grinzi[0].titlu == "G-S"
