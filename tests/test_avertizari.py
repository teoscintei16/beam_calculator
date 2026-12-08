"""Avertizările centralizate (beam_calculator.avertizari): gravitatea (blocant / atenție / informativ), verdictul
„OK cu atenționări” și aceeași listă în CLI (`proiect avertizari`, `proiect info`, `calcul`), în raport și în
interfață (panoul „Avertizări”, lista proiectului, tabul grinzii)."""

from __future__ import annotations

import json
import os

import pytest

from beam_calculator import avertizari as av
from beam_calculator.cli import main
from beam_calculator.proiect import Proiect
from beam_calculator.propunere import Reguli

DC_ETABS = ("Clasa de ductilitate nu se poate lua din ETABS: tipul de cadru din ETABS este „Secondary”. "
            "Trebuie introdusă manual.")
ZONE_RIGIDE = "Zone rigide ETABS: început 0.200 m, sfârșit 0.000 m."
COMPUSA = "Grindă compusă forțat: B1 și B2 nu sunt coliniare."
EXCLUSA = "Bară exclusă la capătul lanțului. B9 traversează un perete de 2.30 m, mai lung decât limita de 1.00 m."


def rulez(capsys, *args) -> tuple[int, dict]:
    cod = main([*map(str, args), "--json"])
    return cod, json.loads(capsys.readouterr().out)


def text(capsys, *args) -> tuple[int, str]:
    cod = main([*map(str, args)])
    return cod, capsys.readouterr().out


@pytest.fixture
def proiect(tmp_path, capsys):
    """G1@P: D1 OK, D2 OK cu atenționări (pasul la reazem > 8·Φ20 = 160 mm, DCM). G2@E1: ETABS (clasa de
    ductilitate) + lanț (compusă forțat → atenție, bară exclusă → informativ). G3@E1: D1 nu trece (moment)."""
    p = tmp_path / "t.grinzi"
    assert main(["proiect", "nou", str(p)]) == 0
    for titlu, etaj, n in (("G1", "P", 2), ("G2", "E1", 1), ("G3", "E1", 1)):
        assert main(["grinda", "nou", str(p), "--titlu", titlu, "--etaj", etaj, "--deschideri", str(n), "--L", "6"]) == 0
        assert main(["grinda", "seteaza", str(p), f"{titlu}@{etaj}", "dc=DCM", "b=300", "h=550", "I.V_G=80",
                     "J.V_G=-80", "I.M_min=-80", "camp.M_max=90", "J.M_min=-120"]) == 0
    assert main(["grinda", "seteaza", str(p), "G1@P", "--deschidere", "2", "etrieri=10/150/2"]) == 0
    assert main(["grinda", "seteaza", str(p), "G3@E1", "J.M_min=-600"]) == 0
    pr = Proiect.incarca(p)
    g2 = pr.grinzi[1]
    g2.avertizari = [COMPUSA, EXCLUSA]
    g2.deschideri[0].etabs = {"avertizari": [DC_ETABS, ZONE_RIGIDE, f"Lanț: {EXCLUSA}"]}
    pr.salveaza(p, copie=False)
    capsys.readouterr()
    return p


# ------------------------------------------------------------ modulul


def test_stari_si_nume():
    assert av.stare(None) is None
    assert av.stare({"ok": False, "atentionari": ["x"]}) == av.NU
    assert av.stare({"ok": True, "atentionari": ["x"]}) == av.CU_ATENTIONARI
    assert av.stare({"ok": True, "atentionari": []}) == av.stare({"ok": True}) == av.OK
    assert [av.NUME_STARE[k] for k in (None, av.NU, av.CU_ATENTIONARI, av.OK)] == [
        "date incomplete", "NU TRECE", "OK cu atenționări", "OK"]
    a = av.Avertizare(av.ATENTIE, "etrieri", "t", grinda_id="x", deschidere=0)
    assert a.ca_dict() == {"gravitate": "atentie", "sursa": "etrieri", "text": "t", "grinda_id": "x", "grinda": "",
                           "etaj": "", "deschidere": 0, "eticheta": ""}


def test_reguli_din():
    r = Reguli()
    assert av.reguli_din(r) is r
    assert av.reguli_din(None) == Reguli() == av.reguli_din({})
    assert av.reguli_din({"etrieri_pas_max_DCM": 150}).etrieri_pas_max_DCM == 150
    assert av.reguli_din({"regula_inexistenta": 1}) == Reguli()  # necunoscută: ignorată
    assert av.reguli_din({"etrieri_pas_max_DCM": "mult"}) == Reguli()  # nu se poate citi: implicite
    assert av.reguli_din([1]) == Reguli()


def test_limite_etrieri_reazem_si_camp(proiect):
    from beam_calculator.calcul import calculeaza
    from beam_calculator.proiect import date_deschidere
    pr = Proiect.incarca(proiect)
    d = pr.grinzi[0].deschideri[1]
    r = calculeaza(date_deschidere(d, pr.grinzi[0].materiale, "x"))
    out = av.limite_etrieri(d.intrari, r)
    assert len(out) == 1 and out[0].startswith("etrieri la reazem: pasul 150 mm > pasul maxim din zona critică")
    assert "DCM: min(h/4 = 138, 200, 8·Φl,min = 160) = 138 mm (P 100-1/2013, 5.3.4.1.2)" in out[0]
    d1 = pr.grinzi[0].deschideri[0]
    r1 = calculeaza(date_deschidere(d1, pr.grinzi[0].materiale, "x"))
    assert av.limite_etrieri(d1.intrari, r1) == []
    # în câmp: pasul > 0.75·d
    d.intrari["etrieri"] = [[8.0, 100.0, 2, 500.0]]
    r = calculeaza(date_deschidere(d, pr.grinzi[0].materiale, "x"))
    camp = [x for x in av.limite_etrieri(d.intrari, r) if x.startswith("etrieri în câmp")]
    assert len(camp) == 1 and "pasul 500 mm > 0.75·d" in camp[0] and "9.2.2 (6)" in camp[0]


def test_reguli_proiectului_schimba_limita(proiect):
    from beam_calculator.calcul import calculeaza
    from beam_calculator.proiect import date_deschidere
    pr = Proiect.incarca(proiect)
    d = pr.grinzi[0].deschideri[1]
    r = calculeaza(date_deschidere(d, pr.grinzi[0].materiale, "x"))
    assert av.limite_etrieri(d.intrari, r)
    stricte = {"etrieri_pas_max_DCM": 90}
    assert av.limite_etrieri(d.intrari, r, stricte)[0].endswith("200, 90, 8·Φl,min = 160) = 90 mm (P 100-1/2013, "
                                                                 "5.3.4.1.2)") or "= 90 mm" in av.limite_etrieri(
        d.intrari, r, stricte)[0]
    d1 = pr.grinzi[0].deschideri[0]  # pasul 100: trece cu regulile implicite, nu și cu pasul maxim 90
    r1 = calculeaza(date_deschidere(d1, pr.grinzi[0].materiale, "x"))
    assert av.limite_etrieri(d1.intrari, r1) == [] and len(av.limite_etrieri(d1.intrari, r1, stricte)) == 1


def test_atentionari_deschidere_surse(proiect):
    from beam_calculator.calcul import calculeaza
    from beam_calculator.proiect import date_deschidere
    pr = Proiect.incarca(proiect)
    g = pr.grinzi[1]
    d = g.deschideri[0]
    from beam_calculator import armare as arm
    from beam_calculator.proiect import seteaza_configuratie
    seteaza_configuratie(d.intrari, "st", arm.parseaza("2Ø20 / 2Ø20 / 2Ø20"))
    d.intrari["L"] = d.intrari["L_liber"] = d.intrari["L0"] = 1.5
    r = calculeaza(date_deschidere(d, g.materiale, "x"))
    out = av.atentionari_deschidere(g, d, r)
    assert any(x.startswith("posibilă grindă de cuplare: L₀ = 1.50 m") for x in out), out
    assert any(x.startswith("armare: reazem stânga: 3 rânduri") for x in out), out
    assert DC_ETABS in out and ZONE_RIGIDE not in out  # zonele rigide sunt doar informative
    rez = av.rezultat_deschidere(g, d, r)
    assert rez["atentionari"] == out and "sectiuni" in rez


def test_avertizari_proiect_gravitati(proiect):
    from beam_calculator.cli import calculeaza_grinda
    pr = Proiect.incarca(proiect)
    # nimic calculat: toate deschiderile „necalculată”, blocante
    lista = av.avertizari_proiect(pr)
    assert [a.text for a in lista if a.gravitate == av.BLOCANT] == ["necalculată"] * 4
    for g in pr.grinzi:
        calculeaza_grinda(g)
    lista = av.avertizari_proiect(pr)
    ordine = [a.gravitate for a in lista]
    assert ordine == sorted(ordine, key=av.GRAVITATI.index)
    blocante = [a for a in lista if a.gravitate == av.BLOCANT]
    assert [(a.grinda, a.deschidere) for a in blocante] == [("G3", 0)]
    assert blocante[0].text.startswith("reazem dreapta: M_Rd / M_Ed = ")
    atentie = [(a.grinda, a.sursa, a.text[:22]) for a in lista if a.gravitate == av.ATENTIE]
    assert atentie == [("G1", "etrieri", "etrieri la reazem: pas"), ("G2", "lant", COMPUSA[:22]),
                       ("G2", "etabs", DC_ETABS[:22])]  # în ordinea grinzilor
    info = [(a.grinda, a.sursa, a.deschidere, a.text) for a in lista if a.gravitate == av.INFO]
    # bara exclusă apare o singură dată, la grindă (nu și ca „Lanț: …” la deschidere)
    assert ("G2", "lant", None, EXCLUSA) in info and ("G2", "etabs", 0, ZONE_RIGIDE) in info
    assert not any(t.startswith("Lanț:") for *_, t in info)
    assert av.avertizari_proiect(pr, [pr.grinzi[0]]) == [a for a in lista if a.grinda == "G1"]
    assert [av.stare_grinda(g) for g in pr.grinzi] == [av.CU_ATENTIONARI, av.CU_ATENTIONARI, av.NU]
    pr.grinzi[1].deschideri[0].etabs = {}
    pr.grinzi[1].deschideri[0].rezultat["atentionari"] = []
    assert av.stare_grinda(pr.grinzi[1]) == av.CU_ATENTIONARI  # grinda compusă forțat rămâne
    pr.grinzi[1].avertizari = [EXCLUSA]
    assert av.stare_grinda(pr.grinzi[1]) == av.OK


def test_date_incomplete_sunt_blocante(proiect):
    pr = Proiect.incarca(proiect)
    pr.grinzi[2].deschideri[0].intrari["b"] = 0
    lista = [a for a in av.avertizari_proiect(pr, [pr.grinzi[2]]) if a.gravitate == av.BLOCANT]
    assert lista and all(a.text.startswith("date incomplete: ") for a in lista)
    assert av.stare_grinda(pr.grinzi[2]) is None


# ------------------------------------------------------------ CLI


def test_cli_proiect_avertizari(proiect, capsys):
    cod, d = rulez(capsys, "proiect", "avertizari", proiect)
    assert cod == 2  # există blocante
    assert d["numar"] == {"blocant": 1, "atentie": 3, "info": sum(a["gravitate"] == "info" for a in d["avertizari"])}
    assert d["numar"]["info"] >= 2
    assert {a["grinda"] for a in d["avertizari"]} == {"G1", "G2", "G3"}
    cod, d = rulez(capsys, "proiect", "avertizari", proiect, "--gravitate", "atentie")
    assert cod == 0 and {a["gravitate"] for a in d["avertizari"]} == {"atentie"} and len(d["avertizari"]) == 3
    cod, d = rulez(capsys, "proiect", "avertizari", proiect, "--etaj", "P")
    assert cod == 0 and [a["grinda"] for a in d["avertizari"]] == ["G1"]
    cod, d = rulez(capsys, "proiect", "avertizari", proiect, "G3")
    assert cod == 2 and {a["grinda"] for a in d["avertizari"]} == {"G3"}
    cod, t = text(capsys, "proiect", "avertizari", proiect, "--etaj", "E1")
    assert t.startswith("Avertizări: 1 blocante, 2 atenționări, ")
    assert "  ✘ blocant    G3@E1 D1 · D1: reazem dreapta" in t and "  ⚠ atenție    G2@E1: Grindă compusă" in t
    assert "  i informativ G2@E1 D1 · D1: Zone rigide" in t
    assert main(["proiect", "avertizari", str(proiect), "--gravitate", "grav"]) == 1
    assert "gravitate: blocant / atentie / info" in capsys.readouterr().err
    # proiectul nu se schimbă
    assert all(d.rezultat is None for g in Proiect.incarca(proiect).grinzi for d in g.deschideri)


def test_cli_info_si_calcul(proiect, capsys):
    cod, d = rulez(capsys, "proiect", "info", proiect)
    assert [(g["stare"], g["ok"], g["atentionari"]) for g in d["grinzi"]] == [
        ("atentie", True, 1), ("atentie", True, 1), ("nu", False, 0)]
    _, t = text(capsys, "proiect", "info", proiect)
    assert "L = 12.00 m, OK cu atenționări (⚠ 1)" in t and "L = 6.00 m, NU TRECE" in t
    assert "OK cu atenționări (⚠ 1)  (2 avertizări)" in t  # G2: clasa de ductilitate; lanțul are două
    cod, d = rulez(capsys, "calcul", proiect, "G1@P")
    rez = d["grinzi"][0]["deschideri"] if "grinzi" in d else d[next(iter(d))]
    _, t = text(capsys, "calcul", proiect, "G1@P", "G2@E1")
    assert "  D1: OK\n" in t and "  D2: OK cu atenționări\n" in t
    assert "    ⚠ etrieri la reazem: pasul 150 mm" in t
    assert t.count("Clasa de ductilitate nu se poate lua") == 1  # o dată, ca ⚠ (nu și ca „!”)
    assert rez is not None


def test_cli_reguli_proiectului_si_abateri(proiect, capsys):
    pr = Proiect.incarca(proiect)
    pr.reguli_armare = {"etrieri_pas_max_DCM": 90}
    pr.salveaza(proiect, copie=False)
    cod, d = rulez(capsys, "proiect", "avertizari", proiect, "G1@P", "--gravitate", "atentie")
    assert [a["deschidere"] for a in d["avertizari"]] == [0, 1]  # cu pasul maxim 90 și D1 (pasul 100)
    assert main(["grinda", "seteaza", str(proiect), "G3@E1", "J.M_min=-120", "st=2Ø20 / 2Ø20 / 2Ø20"]) == 0
    capsys.readouterr()
    _, t = text(capsys, "calcul", proiect, "G3@E1")
    linii = [x for x in t.splitlines() if "3 rânduri de bare" in x]
    assert len(linii) == 1 and linii[0].startswith("    ⚠ armare: reazem stânga: 3 rânduri"), t  # nu și ca „!”


# ------------------------------------------------------------ raport


def test_raport_cu_atentionari(proiect, tmp_path, capsys):
    from beam_calculator.raport.raport import raport_proiect
    pr = Proiect.incarca(proiect)
    h = raport_proiect(pr, [pr.grinzi[0]])
    assert h.count('<span class="atentie">⚠ cu atenționări</span>') == 1  # rezumat: D2
    assert h.count("⚠ Verificările sunt îndeplinite, cu atenționări:") == 1
    assert "<li>etrieri la reazem: pasul 150 mm &gt; pasul maxim din zona critică" in h
    assert h.count("✔ Toate verificările sunt îndeplinite.") == 1  # D1
    pr.reguli_armare = {"etrieri_pas_max_DCM": 90}  # regulile proiectului: și D1 (pasul 100) primește atenționarea
    assert raport_proiect(pr, [pr.grinzi[0]]).count('<span class="atentie">⚠ cu atenționări</span>') == 2
    h = raport_proiect(pr, [pr.grinzi[2]])
    assert "✘ Există verificări neîndeplinite." in h and "cu atenționări" not in h


# ------------------------------------------------------------ interfață


@pytest.fixture
def fereastra(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from beam_calculator.gui.fereastra import FereastraPrincipala
    from beam_calculator.gui.tema import tema
    QApplication.instance() or QApplication([])
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    f.intreaba_la_inchidere = False
    yield f
    f.close()
    tema().aplica("deschisa")


def test_gui_panou_ca_cli(proiect, fereastra, capsys):
    f = fereastra
    assert f.deschide_proiect(proiect)
    f.calculeaza_tot()
    _, cli = rulez(capsys, "proiect", "avertizari", proiect)
    p = f.avertizari
    assert [a.ca_dict() for a in p.afisate()] == cli["avertizari"]  # aceeași listă, aceeași ordine
    assert p.numar() == cli["numar"]
    assert f.dock_avertizari.windowTitle() == p.text_titlu() == (
        f"Avertizări  ✘ 1  ⚠ 3  i {cli['numar']['info']}")
    assert p.lista.topLevelItemCount() == len(cli["avertizari"])
    # filtre: gravitate și etaj
    p.cb_gravitate.setCurrentIndex(p.cb_gravitate.findData("atentie"))
    assert p.lista.topLevelItemCount() == 3 and {a.gravitate for a in p.afisate()} == {"atentie"}
    p.cb_etaj.setCurrentIndex(p.cb_etaj.findData("P"))
    assert [a.grinda for a in p.afisate()] == ["G1"]
    it = p.lista.topLevelItem(0)
    assert [it.text(j) for j in range(4)] == ["⚠ atenție", "G1@P", "D2 · D2", "etrieri"]
    assert p.lbl_numar.text().startswith("1 din ")
    # dublu-clic: tabul grinzii, pe deschiderea avertizării
    p._element_ales(it)
    tab = f.taburi.currentWidget()
    assert tab.g.titlu == "G1" and tab.taburi.currentIndex() == 2
    assert tab.taburi.tabText(2).startswith("⚠") and tab.taburi.tabText(1).startswith("✔")
    assert "etrieri la reazem" in tab.taburi.tabToolTip(2)
    assert tab.tabel.item(1, 8).text() == "⚠ cu atenționări" and tab.tabel.item(0, 8).text() == "✔ OK"
    assert tab.stare(1) is True and tab.stare_detaliata(1) == "atentie"
    # avertizarea la nivel de grindă → „Ansamblu”
    p.cb_etaj.setCurrentIndex(p.cb_etaj.findData("E1"))
    it = next(p.lista.topLevelItem(k) for k in range(p.lista.topLevelItemCount())
              if p.lista.topLevelItem(k).text(2) == "toată grinda")
    p._element_ales(it)
    assert f.taburi.currentWidget().g.titlu == "G2" and f.taburi.currentWidget().taburi.currentIndex() == 0
    # filtrul de etaj rămâne după recalcul
    f.calculeaza_tot()
    assert p.cb_etaj.currentData() == "E1" and p.cb_gravitate.currentData() == "atentie"
    # lista proiectului
    simboluri = [(f.arbore.topLevelItem(k).text(1), [f.arbore.topLevelItem(k).child(j).text(1)
                  for j in range(f.arbore.topLevelItem(k).childCount())]) for k in range(f.arbore.topLevelItemCount())]
    assert simboluri == [("⚠", ["✔", "⚠"]), ("⚠", ["⚠"]), ("✘", ["✘"])]
    # meniul Vizualizare comută panoul
    act = f.dock_avertizari.toggleViewAction()
    assert act.text() == f.dock_avertizari.windowTitle() and act.shortcut().toString() == "Ctrl+Shift+A"


def test_gui_banner_rezultate(proiect, fereastra):
    from beam_calculator.calcul import calculeaza
    from beam_calculator.gui.rezultate import html_rezultat
    from beam_calculator.proiect import date_deschidere
    pr = Proiect.incarca(proiect)
    g = pr.grinzi[0]
    d = g.deschideri[1]
    r = calculeaza(date_deschidere(d, g.materiale, "x"))
    rez = av.rezultat_deschidere(g, d, r)
    h = html_rezultat(r, [], rez)
    assert "⚠ Verificările sunt îndeplinite, cu atenționări" in h and "etrieri la reazem: pasul 150 mm" in h
    assert "✔ Toate verificările sunt îndeplinite" not in h
    h = html_rezultat(r, [], {**rez, "atentionari": []})
    assert "✔ Toate verificările sunt îndeplinite" in h and "cu atenționări" not in h
