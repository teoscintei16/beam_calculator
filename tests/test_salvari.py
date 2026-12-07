"""Salvări: copia de siguranță, fișiere deteriorate, import / export de grinzi între proiecte, setările
programului (export / import / resetare), proiectele recente, raportul M_Rd / M_Ed pe schiță."""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QGraphicsSimpleTextItem  # noqa: E402

from beam_calculator import calculeaza  # noqa: E402
from beam_calculator.cli import main  # noqa: E402
from beam_calculator.formatare import raport  # noqa: E402
from beam_calculator.gui import setari_program as sp  # noqa: E402
from beam_calculator.gui.armare_schita import scena_ansamblu, scena_deschidere  # noqa: E402
from beam_calculator.gui.fereastra import FereastraPrincipala  # noqa: E402
from beam_calculator.gui.tema import tema  # noqa: E402
from beam_calculator.proiect import (  # noqa: E402
    GrindaProiect,
    Proiect,
    date_grinda,
    deschideri_manuale,
    importa_grinzi,
    proiect_cu_grinzi,
    rezumat,
)
from beam_calculator.propunere import Reguli  # noqa: E402
from tests.test_gui import ARMARE_E8, MATERIALE_E8, intrari_E8  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def setari(tmp_path):
    return QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat)


@pytest.fixture
def fereastra(app, setari):
    f = FereastraPrincipala(setari)
    f.intreaba_la_inchidere = False
    yield f
    f.close()
    tema().aplica("deschisa")


def _proiect(*titluri, model="M.EDB") -> Proiect:
    p = Proiect(model_etabs=model)
    for t in titluri:
        titlu, _, etaj = t.partition("@")
        p.grinzi.append(GrindaProiect(titlu, etaj=etaj, deschideri=deschideri_manuale(2, 5.0)))
    return p


# ---------------------------------------------------------------- fișierul de proiect


def test_raportul_se_rotunjeste_in_jos():
    assert raport(0.998) == "0.99" and raport(1.0) == "1.00" and raport(1.3466) == "1.34"
    assert raport(0.9996, 3) == "0.999" and raport(float("inf")) == "∞" and raport(None) == "—"
    assert raport(0.5, 2, 5) == " 0.50"


def test_salvarea_pastreaza_versiunea_anterioara(tmp_path):
    cale = tmp_path / "p.grinzi"
    p = _proiect("G1")
    p.salveaza(cale)
    assert not (tmp_path / "p.grinzi.bak").exists()
    p.grinzi.append(GrindaProiect("G2"))
    p.salveaza(cale)
    assert len(Proiect.incarca(tmp_path / "p.grinzi.bak").grinzi) == 1
    assert len(Proiect.incarca(cale).grinzi) == 2 and not (tmp_path / "p.grinzi.tmp").exists()


@pytest.mark.parametrize("continut", ['[1, 2]', '{"format": "beam_calculator.proiect", "grinzi": [5]}',
                                      '{"format": "altceva"}', '{"format": "beam_calculator.proiect", "versiune": 99}',
                                      'nu e json'])
def test_fisierele_deteriorate_dau_eroare_clara(tmp_path, continut):
    cale = tmp_path / "rau.grinzi"
    cale.write_text(continut, encoding="utf-8")
    with pytest.raises(ValueError):
        Proiect.incarca(cale)


def test_id_uri_duble_si_materiale_lipsa_se_repara(tmp_path):
    p = _proiect("G1", "G2")
    d = p.ca_dict()
    d["grinzi"][1]["id"] = d["grinzi"][0]["id"]
    d["grinzi"][0]["materiale"] = {"beton": "C25/30"}
    q = Proiect.din_dict(d)
    assert q.grinzi[0].id != q.grinzi[1].id
    assert q.grinzi[0].materiale["beton"] == "C25/30" and q.grinzi[0].materiale["fyk"] == 500.0


# ---------------------------------------------------------------- import / export de grinzi


def test_importul_de_grinzi_si_dublurile():
    dest, sursa = _proiect("G1@P"), _proiect("G1@P", "G2@P")
    sursa.grinzi[0].deschideri[0].intrari["b"] = 350.0
    adaugate, sarite, avert = importa_grinzi(dest, sursa)
    assert [g.titlu for g in dest.grinzi] == ["G1", "G1 (2)", "G2"] and not sarite and not avert
    assert {g.id for g in adaugate}.isdisjoint({g.id for g in sursa.grinzi})  # id-uri noi
    assert dest.grinzi[1].deschideri[0].intrari["b"] == 350.0
    adaugate[0].deschideri[0].intrari["b"] = 400.0  # copie, nu referință
    assert sursa.grinzi[0].deschideri[0].intrari["b"] == 350.0

    adaugate, sarite, _ = importa_grinzi(dest, sursa, dubluri="sari")
    assert not adaugate and sarite == ["G1", "G2"] and len(dest.grinzi) == 3

    id_vechi = dest.grinzi[0].id
    adaugate, _, _ = importa_grinzi(dest, sursa, [sursa.grinzi[0].id], dubluri="inlocuieste")
    assert len(dest.grinzi) == 3 and dest.grinzi[0].id == id_vechi
    assert dest.grinzi[0].deschideri[0].intrari["b"] == 350.0


def test_importul_transferului_include_partenerul_si_schimba_id_ul_grupului():
    from beam_calculator import redistribuire_verticala as rv

    p = _proiect("B1@E1", "B1@E2")
    a, b = p.grinzi
    grup = f"man-{a.id}:0:J"
    for g, rol, dk in ((a, "cedeaza", -0.02), (b, "preia", 0.02)):
        g.deschideri[0].intrari["redistribuire_verticala"] = [
            {"grup": grup, "sens": "J", "dk": dk, "rol": rol}
        ]
    q = Proiect()
    copii, sarite, _ = importa_grinzi(q, p, [a.id])
    assert len(copii) == 2 and not sarite
    assert {r["grup"] for g in copii for r in rv.inregistrari(g.deschideri[0].intrari)} == {
        f"man-{copii[0].id}:0:J"
    }


def test_importul_unei_grinzi_etabs_dubla_rupe_legatura_cu_lantul():
    dest, sursa = _proiect("B1@E1"), _proiect("B1@E1", model="ALT.EDB")
    for p in (dest, sursa):
        p.grinzi[0].lant_id, p.grinzi[0].sursa = "B1-B2", "etabs"
    dest.combinatie_seismica, sursa.combinatie_seismica = "ENV_S", "ENV_X"
    adaugate, _, avert = importa_grinzi(dest, sursa)
    g = adaugate[0]
    assert g.titlu == "B1 (2)" and g.lant_id == "" and g.sursa == "manual" and "nu se mai recitește" in g.avertizari[-1]
    assert any("ALT.EDB" in a for a in avert) and any("seismică" in a for a in avert)


def test_proiect_gol_preia_modelul_si_exportul_pastreaza_setarile():
    dest = Proiect()
    importa_grinzi(dest, _proiect("G1"))
    assert dest.model_etabs == "M.EDB"
    sursa = _proiect("G1", "G2")
    sursa.antet = {"lucrare": "Bloc"}
    sursa.reguli_armare = Reguli().ca_dict()
    nou = proiect_cu_grinzi(sursa, [sursa.grinzi[1].id])
    assert [g.titlu for g in nou.grinzi] == ["G2"] and nou.antet == {"lucrare": "Bloc"} and nou.reguli_armare
    assert len(sursa.grinzi) == 2


def test_cli_importa_si_exporta(tmp_path, capsys):
    a, b, c = (str(tmp_path / f"{x}.grinzi") for x in "abc")
    _proiect("G1@P", "G2").salveaza(a)
    _proiect("G1@P").salveaza(b)
    assert main(["proiect", "importa", b, a, "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert [x["titlu"] for x in d["importate"]] == ["G1 (2)", "G2"]
    assert main(["proiect", "importa", b, a, "G2", "--dubluri", "sari", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["sarite"] == ["G2"]
    assert main(["proiect", "importa", b, b]) == 1
    assert main(["proiect", "exporta", b, "G2", "-o", c]) == 0
    assert [g.titlu for g in Proiect.incarca(c).grinzi] == ["G2"]
    assert main(["proiect", "exporta", b, "-o", c]) == 1  # există deja
    assert main(["proiect", "exporta", b, "-o", c, "--suprascrie"]) == 0
    assert len(Proiect.incarca(c).grinzi) == 3


def test_importul_din_fereastra(fereastra, tmp_path):
    sursa = tmp_path / "sursa.grinzi"
    p = _proiect("G1@P", "G2@P")
    p.grinzi[0].deschideri[0].intrari = intrari_E8()
    p.grinzi[0].materiale = dict(MATERIALE_E8)
    p.grinzi[0].deschideri[0].rezultat = {"ok": True}  # se recalculează la import
    p.salveaza(sursa)
    f = fereastra
    adaugate = f.importa_grinzi(sursa, ids=[p.grinzi[0].id])
    assert len(adaugate) == 1 and f.modificat and len(f.proiect.grinzi) == 1
    tab = f.taburi_grinzi[adaugate[0].id]
    assert tab.rezultate[0].sectiuni["jos"].M_Rd == pytest.approx(461.7, abs=0.06)
    f.importa_grinzi(sursa, ids=[p.grinzi[0].id], dubluri="inlocuieste")
    assert len(f.proiect.grinzi) == 1 and len(f.taburi_grinzi) == 1
    assert f.taburi_grinzi[f.proiect.grinzi[0].id].g is f.proiect.grinzi[0]

    cale = f.exporta_grinzi(tmp_path / "export.grinzi")
    assert [g.titlu for g in Proiect.incarca(cale).grinzi] == ["G1"]


# ---------------------------------------------------------------- setările programului


def test_setarile_se_exporta_si_se_importa(setari, tmp_path, app):
    r = Reguli()
    r.diametru_minim = 16.0
    setari.setValue("interfata/tema", "inchisa")
    setari.setValue("etabs/seism", "ENV_S")
    setari.setValue("lant/perete_max", 2.5)
    setari.setValue("lant/ignorate", json.dumps(["dummy*", "rig*"]))
    setari.setValue("propunere/reguli", json.dumps(r.ca_dict()))
    setari.setValue("raport/antet", json.dumps({"proiectant": "Firma"}))
    setari.setValue("reguli_lanturi/abc", json.dumps([["B1", "B2"]]))
    setari.setValue("fereastra/geometrie", b"xx")
    setari.setValue("proiect/recente", json.dumps(["C:/p.grinzi"]))
    fisier = sp.exporta(setari, tmp_path / "s.json")
    d = json.loads(fisier.read_text(encoding="utf-8"))
    assert d["format"] == sp.FORMAT and d["setari"]["lant/ignorate"] == ["dummy*", "rig*"]
    assert "fereastra/geometrie" not in d["setari"] and "proiect/recente" not in d["setari"]
    assert d["setari"]["reguli_lanturi/abc"] == [["B1", "B2"]] and d["setari"]["lant/perete_max"] == 2.5

    alta = QSettings(str(tmp_path / "alta.ini"), QSettings.Format.IniFormat)
    importate, sarite = sp.importa(alta, fisier)
    assert not sarite and set(importate) == set(d["setari"])
    assert Reguli.din_dict(json.loads(alta.value("propunere/reguli"))).diametru_minim == 16.0
    assert sp.ca_dict(alta) == d["setari"]


def test_importul_sare_valorile_gresite(setari, tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"format": sp.FORMAT, "versiune": 1, "setari": {
        "interfata/tema": "mov", "propunere/reguli": {"diametru_minim": "mare"},
        "materiale/implicite": {"beton": "C99/99"}, "lant/ignorate": "dummy*", "necunoscuta": 1,
        "etabs/grav": "ENV_G"}}), encoding="utf-8")
    importate, sarite = sp.importa(setari, f)
    assert importate == ["etabs/grav"] and len(sarite) == 5
    f.write_text('{"format": "beam_calculator.proiect"}', encoding="utf-8")
    with pytest.raises(ValueError):
        sp.importa(setari, f)


def test_setarile_din_fereastra(fereastra, tmp_path, app):
    f = fereastra
    f.setari.setValue("raport/antet", json.dumps({"proiectant": "Firma"}))
    f.schimba_tema("inchisa")
    fisier = f.exporta_setarile(tmp_path / "s.json")
    assert f.reseteaza_setarile(confirmat=True)
    assert not f.setari.contains("raport/antet") and not tema().inchisa
    assert f.importa_setarile(fisier)
    assert tema().inchisa and f.antet_implicit() == {"proiectant": "Firma"}


def test_proiectele_recente(fereastra, tmp_path):
    f = fereastra
    for i in range(10):
        f.salveaza(cale=tmp_path / f"p{i}.grinzi")
    lista = sp.recente(f.setari)
    assert len(lista) == sp.MAX_RECENTE and lista[0].endswith("p9.grinzi")
    f.salveaza(cale=tmp_path / "p5.grinzi")
    assert sp.recente(f.setari)[0].endswith("p5.grinzi") and len(sp.recente(f.setari)) == sp.MAX_RECENTE
    assert len(f.meniu_recente.actions()) == sp.MAX_RECENTE + 2  # + separator, „Golește lista”
    lipsa = str(tmp_path / "lipsa.grinzi")
    sp.adauga_recent(f.setari, lipsa)
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.warning, vechi = (lambda *a, **k: None), QMessageBox.warning
    try:
        assert not f.deschide_recent(lipsa)
    finally:
        QMessageBox.warning = vechi
    assert all("lipsa" not in x for x in sp.recente(f.setari))
    f._goleste_recente()
    assert not sp.recente(f.setari) and not f.meniu_recente.isEnabled()


# ---------------------------------------------------------------- schița: M_Rd / M_Ed


def _texte(scena) -> list[str]:
    return [x.text() for x in scena.items() if isinstance(x, QGraphicsSimpleTextItem)]


def test_schita_arata_raportul_pe_reazeme_si_campuri(app):
    g = GrindaProiect("G", materiale=dict(MATERIALE_E8), deschideri=deschideri_manuale(3, 5.0))
    for d in g.deschideri:
        d.intrari = intrari_E8()
    g.deschideri[0].intrari["armare"]["dr"] = list(ARMARE_E8["st"])  # reazem comun 1–2
    g.deschideri[1].intrari["armare"]["dr"] = [3, 20, 0, 0, 1]  # 2–3 diferit
    t = _texte(scena_ansamblu(g, tema().c))
    assert not any("M_Rd" in x for x in t)  # necalculată: fără rapoarte
    for d in g.deschideri:
        d.rezultat = rezumat(calculeaza(date_grinda(d.intrari, g.materiale)))
    sec = [d.rezultat["sectiuni"] for d in g.deschideri]
    t = _texte(scena_ansamblu(g, tema().c))
    assert f"D1: {raport(sec[0]['dr']['raport'])} ✔" in t  # reazemul comun: stânga…
    assert f"D2: {raport(sec[1]['st']['raport'])} ✘" in t  # …și dreapta
    assert f"D2: {raport(sec[1]['dr']['raport'])} ✘" in t and f"D3: {raport(sec[2]['st']['raport'])} ✘" in t
    assert sum(x.startswith("M_Rd / M_Ed = ") for x in t) == 3  # câmpurile
    assert raport(sec[0]["jos"]["raport"]) == "0.99"  # 0.998 nu apare 1.00 ✘
    t = _texte(scena_deschidere(g.deschideri[1], g.materiale, tema().c, "D2", g.deschideri[1].rezultat))
    assert {f"M_Rd / M_Ed = {raport(sec[1][k]['raport'])} ✘" for k in ("st", "jos", "dr")} <= set(t)


@pytest.mark.parametrize("d", [{"diametru_minim": "mare"}, {"randuri_maxim": 5}, {"randuri_maxim": 1.5},
                               {"propune_etrieri": 1}, {"redistribuire_reazeme": "unele"}, {"profile": "x"},
                               {"etrieri_diametre": 8}, ["nu", "obiect"]])
def test_regulile_gresite_se_resping(d):
    with pytest.raises(ValueError):
        Reguli.din_dict(d)


def test_regulile_valide_se_citesc_cu_tipul_lor():
    r = Reguli.din_dict({"diametru_minim": 16, "randuri_maxim": 2.0, "necunoscuta": 1})
    assert r.diametru_minim == 16.0 and isinstance(r.randuri_maxim, int)
    assert Reguli.din_dict(Reguli().ca_dict()) == Reguli()


def test_armarea_introdusa_e_verificata_fata_de_regulile_hard():
    from beam_calculator.proiect import abateri_reguli, intrari_implicite, seteaza_configuratie
    x = intrari_implicite()
    assert abateri_reguli(x) == []
    x["armare"]["st"] = [2, 20, 3, 16, 2]  # rândul 2 cu mai multe bare decât rândul 1
    seteaza_configuratie(x, "jos", (((3, 20.0),), ((3, 20.0),), ((2, 16.0),)))  # 3 rânduri (proiect vechi)
    a = abateri_reguli(x)
    assert len(a) == 2 and any("rândul 1" in m for m in a) and any("3 rânduri" in m for m in a)
