"""Importul unui lanț complet peste o parte a lui importată separat (decizia proiectantului, 07.12.2026):
lanțul complet înlocuiește grinda parțială, cu avertisment despre ce s-a suprascris; o grindă care are și alte bare
(sau e sursa unui pachet) nu se atinge, iar lanțul nou se sare. La fel în CLI și în interfață."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter

import pytest

from beam_calculator.etabs import conexiune
from beam_calculator.proiect import (
    DeschidereProiect,
    GrindaProiect,
    Proiect,
    inlocuieste_grinzi,
    suprapuneri_lant,
    text_suprascris,
)
from tests.etabs_inregistrare import SapReluat
from tests.test_continuitate_pachete_reale import _etichete_reale, importa
from tests.test_etabs_instantanee import INSTANTANEE, cli
from tests.test_etalon_manual import _intrari


def _g(titlu, lant_id, etaj="P", **kw):
    return GrindaProiect(titlu, etaj=etaj, sursa="etabs", lant_id=lant_id, membri=titlu.split("+"),
                         deschideri=[DeschidereProiect(1, titlu, intrari=_intrari())], **kw)


# ---------------------------------------------------------------- regula, pe un proiect fictiv


def test_partea_importata_separat_se_inlocuieste():
    a, b, c = _g("B1", "f1"), _g("B2", "f2"), _g("B9", "f9")
    pr = Proiect(grinzi=[a, c, b])
    vechi, conflicte = suprapuneri_lant(pr, "f1+f2+f3", "P")
    assert vechi == [a, b] and conflicte == []
    nou = _g("B1+B2+B3", "f1+f2+f3")
    text, atinse = inlocuieste_grinzi(pr, vechi, nou)
    assert pr.grinzi == [nou, c] and atinse == []          # la locul primei grinzi înlocuite
    assert "a înlocuit grinzile importate separat" in text
    assert text_suprascris(a) in text and text_suprascris(b) in text
    assert "4Ø22" in text_suprascris(a)                                   # armarea de la reazem
    assert "Ø8/100" in text_suprascris(a)                                 # și etrierii


def test_alt_etaj_sau_lantul_identic_nu_conteaza():
    pr = Proiect(grinzi=[_g("B1", "f1", etaj="E1"), _g("B1+B2", "f1+f2")])
    assert suprapuneri_lant(pr, "f1+f2", "P") == ([], [])


def test_grinda_cu_alte_bare_e_conflict():
    g = _g("B2+B4", "f2+f4")
    pr = Proiect(grinzi=[g])
    vechi, conflicte = suprapuneri_lant(pr, "f1+f2+f3", "P")
    assert vechi == [] and [x for x, _ in conflicte] == [g] and "și alte bare" in conflicte[0][1]


def test_sursa_unui_pachet_e_conflict():
    g = _g("B1", "f1")
    pachet = GrindaProiect("P", etaj="P–E2", sursa="pachet", surse_pachet=[g.id])
    vechi, conflicte = suprapuneri_lant(Proiect(grinzi=[g, pachet]), "f1+f2", "P")
    assert vechi == [] and "sursa unui pachet" in conflicte[0][1]


# ---------------------------------------------------------------- CLI pe modelul real (instantaneu)


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def inst(request) -> dict:
    d = json.loads(request.param.read_text(encoding="utf-8"))
    if "pereti" not in d["etalon"]:
        pytest.skip("instantaneu vechi, fără pereți în etalon")
    return d


pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")


def _importa_tot(inst, cale, etaj, *extra):
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        return cli("etabs", "importa", cale, etaj, "--toate", "--doar-stalpi-pereti", "--perete-max", 1, *extra)


def test_importul_complet_inlocuieste_bara_importata_separat(inst, tmp_path):
    etaj = inst["etaje"][0]
    cale = importa(tmp_path, inst, etaj, 1.0, "p.grinzi", "B127")
    cli("grinda", "seteaza", cale, "1", "st=5Ø25")            # armare introdusă de mână: se pierde, cu avertisment
    r = _importa_tot(inst, cale, etaj)
    pr = Proiect.incarca(cale)
    reale = _etichete_reale(inst, etaj)
    numarate = Counter(m for g in pr.grinzi for m in g.membri if m in reale)
    assert numarate and set(numarate.values()) == {1}, numarate    # fiecare bară reală într-o singură grindă
    (x,) = r["inlocuite"]
    assert x["inlocuite"] == ["B127"] and "B127" in x["titlu"] and x["titlu"] != "B127"
    assert "s-a suprascris" in x["text"] and f"B127 / {etaj}" in x["text"] and "5Ø25" in x["text"]
    g = pr.grinda(x["id"])
    assert "B127" in g.membri and len(g.membri) > 1
    assert "5Ø25" not in json.dumps([d.intrari["armare"] for d in g.deschideri], ensure_ascii=False)


def test_conflictul_din_cli_sare_lantul_si_spune_de_ce(inst, tmp_path):
    """O grindă cu bare comune cu lanțul, dar și cu alte bare: nu se atinge, iar lanțul complet se sare."""
    etaj = inst["etaje"][0]
    cale = importa(tmp_path, inst, etaj, 1.0, "p.grinzi", "B127")
    pr = Proiect.incarca(cale)
    pr.grinzi[0].lant_id += "+BARA_FICTIVA"
    pr.salveaza(cale, copie=False)
    r = _importa_tot(inst, cale, etaj)
    assert r["inlocuite"] == []
    (x,) = [s for s in r["sarite"] if "B127" in s]
    assert "și alte bare" in x
    pr = Proiect.incarca(cale)
    assert sum("B127" in g.membri for g in pr.grinzi) == 1


def test_al_doilea_import_complet_nu_mai_schimba_nimic(inst, tmp_path):
    etaj = inst["etaje"][0]
    cale = importa(tmp_path, inst, etaj, 1.0, "p.grinzi", "B127")
    _importa_tot(inst, cale, etaj)
    inainte = Proiect.incarca(cale)
    r = _importa_tot(inst, cale, etaj)
    assert r["adaugate"] == [] and r["inlocuite"] == [] and len(r["sarite"]) == len(inainte.grinzi)


def test_cu_dubluri_nu_se_inlocuieste(inst, tmp_path):
    etaj = inst["etaje"][0]
    cale = importa(tmp_path, inst, etaj, 1.0, "p.grinzi", "B127")
    r = _importa_tot(inst, cale, etaj, "--dubluri")
    assert r["inlocuite"] == []
    pr = Proiect.incarca(cale)
    assert sum("B127" in g.membri for g in pr.grinzi) == 2  # --dubluri: proiectantul cere explicit copia


# ---------------------------------------------------------------- interfața: aceeași regulă


def test_interfata_inlocuieste_la_fel_ca_cli(inst, tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox

    from beam_calculator.cli import _model_lanturi
    from beam_calculator.gui.fereastra import FereastraPrincipala
    from beam_calculator.gui.tema import tema

    QApplication.instance() or QApplication([])
    etaj = inst["etaje"][0]
    (tmp_path / "cli").mkdir()
    (tmp_path / "gui").mkdir()
    cale_cli = importa(tmp_path / "cli", inst, etaj, 1.0, "p.grinzi", "B127")
    cale_gui = importa(tmp_path / "gui", inst, etaj, 1.0, "p.grinzi", "B127")
    r = _importa_tot(inst, cale_cli, etaj)

    mesaje = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: mesaje.append(a[2]))
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    f.intreaba_la_inchidere = False
    try:
        assert f.deschide_proiect(cale_gui)
        vechi = f.proiect.grinzi[0]
        f.arata_grinda(vechi.id)                                  # tabul grindei vechi e deschis
        sap = SapReluat(inst["jurnal"])
        f.conecteaza(sap)
        ml = _model_lanturi(sap, argparse.Namespace(doar_stalpi_pereti=True, perete_max=1.0), f.proiect)
        f.model_lanturi = ml
        f.lant.seteaza_model(ml, etaj)
        alese = [c for c in f.lant.lanturi_pachete(toate=True) if c.story == etaj]
        f.previzualizare_automata = False  # „Creează doar grinzile fără înlocuiri”: B127 rămâne
        sarite = f.creeaza_pachete(alese)
        assert vechi in f.proiect.grinzi and vechi.id in f.taburi_grinzi and not mesaje
        assert [x[1] for x in f.ultima_previzualizare["inlocuite"]] == [["B127"]]
        for g in sarite:
            f.proiect.grinzi.remove(g)
        f.previzualizare_automata = True  # „Înlocuiește”
        create = f.creeaza_pachete(alese)
        assert vechi.id not in f.taburi_grinzi and vechi not in f.proiect.grinzi
        assert len(mesaje) == 1 and r["inlocuite"][0]["text"] in mesaje[0], mesaje[-1][:3000]
        assert "au înlocuit grinzi importate separat" in f.statusBar().currentMessage()
        cli_pr = Proiect.incarca(cale_cli)
        assert sorted(g.lant_id for g in f.proiect.grinzi) == sorted(g.lant_id for g in cli_pr.grinzi)
        assert len(create) == len(cli_pr.grinzi)
    finally:
        f.close()
        tema().aplica("deschisa")
