"""Interfața, rulată fără ecran (QT_QPA_PLATFORM=offscreen), pe ETABS-ul și geometria simulate."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from beam_calculator import calculeaza  # noqa: E402
from beam_calculator.etabs import citeste_model, grinzi_pe_etaj  # noqa: E402
from beam_calculator.etabs.lanturi import deschideri_de_calcul, detecteaza, lant_care_contine  # noqa: E402
from beam_calculator.gui import widgeturi as w  # noqa: E402
from beam_calculator.gui.fereastra import FereastraPrincipala  # noqa: E402
from beam_calculator.gui.tema import tema  # noqa: E402
from beam_calculator.proiect import (  # noqa: E402
    MATERIALE_IMPLICITE,
    GrindaProiect,
    Proiect,
    date_grinda,
    deschideri_manuale,
    intrari_implicite,
)
from tests.etabs_simulat import Model, SapSimulat  # noqa: E402
from tests.test_lanturi import _grinda_E8, perete_intre_grinzi  # noqa: E402

APROX = dict(abs=0.06)
MATERIALE_E8 = {"beton": "C35/45", "fyk": 500.0, "fyd": 435.0, "gamma_Rd": 1.2, "c_inf": 25.0, "c_sup": 25.0,
                "e": None}
ARMARE_E8 = {"jos": [4, 20, 2, 20, 1], "st": [4, 25, 2, 16, 1], "dr": [4, 25, 0, 0, 1]}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def fereastra(app, tmp_path):
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    f.intreaba_la_inchidere = False
    yield f
    f.close()
    tema().aplica("deschisa")


def intrari_E8() -> dict:
    x = intrari_implicite()
    x.update(b=400.0, h=650.0, L=4.95, dc="DCH", armare={k: list(v) for k, v in ARMARE_E8.items()},
             etrieri=[[8, 100, 2], [8, 150, 2]])
    x["eforturi"] = {"I": {"M_max": 321.44, "M_min": -568.27, "V_G": -100.51},
                     "camp": {"M_max": 150.0, "M_min": -20.0, "V_G": 5.0},
                     "J": {"M_max": 462.50, "M_min": -421.88, "V_G": 33.34}}
    return x


def verifica_E8(r) -> None:
    assert r.sectiuni["jos"].M_Rd == pytest.approx(461.7, **APROX)
    assert r.forte_taietoare.V_A1 == pytest.approx(349.5, **APROX)  # pasul 9 din statică
    assert r.forte_taietoare.V_Rd_s == pytest.approx(396.5, **APROX)


def completeaza_E8(tab, i: int = 0) -> None:
    """Materialele, armarea și etrierii din exemplul E8, introduse în formulare."""
    tab.materiale.seteaza(MATERIALE_E8, armare_continua=False)
    f = tab.deschideri[i].formular
    for k, v in ARMARE_E8.items():
        f.seteaza_armare(k, v)
    f.adauga_etrier(8, 150, 2)  # E8: Ø8/100 + Ø8/150, câte 2 ramuri
    f.L0.setValue(4.95)  # exemplul E8 (din Excel) folosește L ax la ax și la forța tăietoare
    _, d, s, n, _ = f.etrieri[0]
    w.seteaza_combo(d, 8)
    s.setValue(100)
    n.setValue(2)


# ---------------------------------------------------------------- proiect (fără interfață)


def test_listari_model():
    sap = SapSimulat()
    m = citeste_model(sap)
    assert m.etaje == ["Story3", "Story2", "Story1"]
    assert m.infasuratori == ["ENVE"]
    assert grinzi_pe_etaj(sap, "Story3") == ["B2", "B10", "B12"]  # sortare naturală, fără stâlpul C1


def test_datele_proiectului_reproduc_E8():
    verifica_E8(calculeaza(date_grinda(intrari_E8(), MATERIALE_E8, "E8")))


def test_proiectul_se_salveaza_si_se_citeste_identic(tmp_path):
    g = GrindaProiect(titlu="B28 + B48", etaj="P", sursa="manual", materiale={**MATERIALE_IMPLICITE, **MATERIALE_E8},
                      deschideri=deschideri_manuale(2, 6.35))
    g.deschideri[0].intrari = intrari_E8()
    p = Proiect(model_etabs="model.EDB", combinatie_seismica="ENVE", ignorate=["dummy*"], reguli=[["B28", "B48"]],
                grinzi=[g], note="test")
    cale = p.salveaza(tmp_path / "p.grinzi")
    assert not (tmp_path / "p.grinzi.tmp").exists()
    q = Proiect.incarca(cale)
    assert q.ca_dict() == p.ca_dict()
    verifica_E8(calculeaza(date_grinda(q.grinzi[0].deschideri[0].intrari, q.grinzi[0].materiale)))


def test_barele_ignorate_raman_legaturi_dar_nu_se_calculeaza():
    ml, bare = perete_intre_grinzi()
    ml.model.frames[bare["S1", "B47"]].section = "dummy40"
    lant = lant_care_contine(detecteaza(ml, "S1"), bare["S1", "B28"])
    assert ml.ignorata(bare["S1", "B47"]) and not ml.ignorata(bare["S1", "B28"])
    assert ml.titlu(lant) == "B28 + B48 (legate prin B47)"
    assert [d.members for d in deschideri_de_calcul(ml, lant)] == [[bare["S1", "B28"]], [bare["S1", "B48"]]]
    ml.ignorate = ["B4?"]  # șablon pe etichetă: B47 și B48
    assert ml.ignorata(bare["S1", "B48"]) and not ml.ignorata(bare["S1", "B28"])


# ---------------------------------------------------------------- fereastra


def deschide_E8(f, model: Model | None = None):
    """Conectare la ETABS-ul simulat, geometria (fără tabele în simulator) pusă direct, grinda aleasă în schiță."""
    ml, lant, sap = _grinda_E8(inversata=False)
    if model is not None:
        model.nume = sap.m.nume
        sap = SapSimulat(model)
    f.proiect.combinatie_seismica = "ENVE"
    f.proiect.combinatie_gravitationala = "GS"
    f.conecteaza(sap)
    assert "Geometria nu a putut fi citită" in f.lant.lbl_info.text()  # fără fereastră de dialog
    f.model_lanturi = ml
    f.lant.seteaza_model(ml, lant.story)
    f.lant.clic_bara(lant.members[0].frame)
    f.lant.btn_citeste.click()
    return f.taburi.currentWidget()


def test_flux_complet_E8(fereastra):
    f = fereastra
    tab = deschide_E8(f)
    assert [f.cb_seism.itemText(k) for k in range(f.cb_seism.count())] == ["ENVE", "GS", "ULS"]
    assert f.cb_seism.currentText() == "ENVE" and f.cb_grav.currentText() == "GS"
    assert len(tab.deschideri) == 1 and f.proiect.grinzi == [tab.g] and f.modificat
    d = tab.deschideri[0].formular
    assert d.b.value() == 400 and d.h.value() == 650 and d.L.value() == pytest.approx(4.95)
    assert d.camp("J.M_max").value() == pytest.approx(462.50)
    assert d.cb_dc.currentData() == "DCH"
    assert w.din_etabs(d.b) and w.din_etabs(d.camp("I.M_min"))

    g0 = tab.g.deschideri[0]
    z = g0.reazem_st["zona"] + g0.reazem_dr["zona"]
    assert z > 0 and g0.lumina() == pytest.approx(4.95 - z)  # automat: L minus zonele rigide
    completeaza_E8(tab)
    assert tab.calculeaza_deschiderea(0) is not None
    assert g0.lumina() == pytest.approx(4.95) and g0.intrari["L0"] == pytest.approx(4.95)
    verifica_E8(tab.rezultate[0])
    assert tab.g.deschideri[0].rezultat["sectiuni"]["jos"]["M_Rd"] == pytest.approx(461.7, **APROX)
    assert "Încovoiere" in tab.deschideri[0].rezultate.toHtml()
    assert f.arbore.topLevelItemCount() == 1 and f.arbore.topLevelItem(0).childCount() == 1

    # aceeași grindă aleasă din nou: același tab
    f.lant.btn_citeste.click()
    assert f.taburi.currentWidget() is tab and len(f.proiect.grinzi) == 1


def test_editarea_scoate_marcajul_etabs_si_invalideaza_rezultatul(fereastra):
    tab = deschide_E8(fereastra)
    completeaza_E8(tab)
    tab.calculeaza_deschiderea(0)
    camp = tab.deschideri[0].formular.L
    camp.setValue(4.2)
    assert not w.din_etabs(camp)
    assert tab.g.deschideri[0].rezultat is None and tab.stare(0) is None
    d = tab.sincronizeaza().deschideri[0]
    assert d.intrari["L"] == 4.2 and "L" not in d.intrari["surse"] and "b" in d.intrari["surse"]


def test_recitirea_pastreaza_armarea(fereastra):
    tab = deschide_E8(fereastra)
    completeaza_E8(tab)
    tab.deschideri[0].formular.L.setValue(4.2)
    fereastra.reciteste_grinda(tab)
    x = tab.g.deschideri[0].intrari
    assert x["L"] == pytest.approx(4.95) and x["armare"]["st"] == ARMARE_E8["st"]
    assert w.din_etabs(tab.deschideri[0].formular.L)


def test_schimbarea_combinatiei_reciteste_si_recalculeaza(fereastra, monkeypatch):
    from copy import deepcopy
    from beam_calculator.etabs import lanturi

    f = fereastra
    tab = deschide_E8(f)
    completeaza_E8(tab)
    tab.calculeaza_deschiderea(0)
    g2 = deepcopy(tab.g)
    g2.id, g2.titlu = "g2", "G2"
    f.proiect.grinzi.append(g2)
    initial = [g.deschideri[0].intrari["eforturi"]["I"]["V_G"] for g in f.proiect.grinzi]
    mesaje = []
    monkeypatch.setattr("beam_calculator.gui.fereastra.QMessageBox.warning", lambda *args: mesaje.append(args[-1]))

    def reciteste(sap, ml, g, setari):
        assert setari.combinatie_gravitationala == "ULS"
        g.deschideri[0].intrari["eforturi"]["I"]["V_G"] = 112

    def esueaza(sap, ml, g, setari):
        reciteste(sap, ml, g, setari)
        if g.id == "g2":
            raise RuntimeError("Probă de citire eșuată")

    monkeypatch.setattr(lanturi, "reciteste_grinda", esueaza)
    f.cb_grav.setCurrentText("ULS")
    f.cb_grav.activated.emit(f.cb_grav.currentIndex())
    assert f.cb_grav.currentText() == f.proiect.combinatie_gravitationala == "GS"
    assert [g.deschideri[0].intrari["eforturi"]["I"]["V_G"] for g in f.proiect.grinzi] == initial
    assert mesaje

    monkeypatch.setattr(lanturi, "reciteste_grinda", reciteste)
    f.cb_grav.setCurrentText("ULS")
    f.cb_grav.activated.emit(f.cb_grav.currentIndex())
    assert f.modificat and f.proiect.combinatie_gravitationala == "ULS"
    assert tab.g.deschideri[0].intrari["armare"]["st"] == ARMARE_E8["st"]
    assert all(g.deschideri[0].intrari["eforturi"]["I"]["V_G"] == 112 and g.deschideri[0].rezultat
               for g in f.proiect.grinzi)


def test_dc_lipsa_in_etabs_devine_dch_si_alegerea_goala_da_eroare(fereastra):
    tab = deschide_E8(fereastra, Model(framing_type=0))
    f = tab.deschideri[0].formular
    assert f.clasa_ductilitate().value == "DCH" and not w.din_etabs(f.cb_dc)  # implicit, nu citit
    f.cb_dc.setCurrentIndex(0)  # „—”
    assert tab.calculeaza_deschiderea(0) is None
    assert "ductilitate" in tab.deschideri[0].rezultate.toPlainText()


def test_rotita_nu_schimba_valorile(fereastra):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    tab = fereastra.adauga_grinda_manuala("G", "P", 1, 5.0)
    f = tab.deschideri[0].formular
    for camp in (f.b, f.cb_dc):
        inainte = camp.value() if hasattr(camp, "value") else camp.currentIndex()
        ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(camp, ev)
        assert (camp.value() if hasattr(camp, "value") else camp.currentIndex()) == inainte


def test_calcul_automat_dupa_modificare(fereastra):
    from PySide6.QtTest import QTest
    tab = fereastra.adauga_grinda_manuala("G", "P", 2, 5.0)
    tab.calculeaza_toate()
    assert tab.g.deschideri[1].rezultat is not None
    tab.deschideri[1].formular.h.setValue(650)
    assert tab.g.deschideri[1].rezultat is None  # invalidată pe loc
    for _ in range(60):
        if tab.g.deschideri[1].rezultat is not None:
            break
        QTest.qWait(50)
    assert tab.g.deschideri[1].rezultat is not None
    tab.cb_automat.setChecked(False)
    tab.deschideri[1].formular.h.setValue(600)
    QTest.qWait(1200)
    assert tab.g.deschideri[1].rezultat is None


def test_armatura_comuna_pe_reazemele_interioare(fereastra):
    tab = fereastra.adauga_grinda_manuala("G", "P", 3, 5.0)
    assert tab.materiale.armare_continua
    tab.deschideri[0].formular.seteaza_armare("dr", [5, 25, 2, 16, 1])
    tab.deschideri[0].formular._armare_schimbata("dr")
    assert tab.deschideri[1].formular.armare_lista("st") == [5, 25, 2, 16, 1]
    tab.deschideri[2].formular.armare["st"][0].setValue(6)  # semnalul vine din câmp
    assert tab.deschideri[1].formular.armare_lista("dr")[0] == 6
    tab.materiale.chk_continua.setChecked(False)
    tab.deschideri[2].formular.armare["st"][0].setValue(7)
    assert tab.deschideri[1].formular.armare_lista("dr")[0] == 6


def test_calaretii_ramân_locali_la_editare_si_in_schita(fereastra):
    from beam_calculator.gui.armare_schita import scena_ansamblu
    from beam_calculator.proiect import configuratie

    tab = fereastra.adauga_grinda_manuala("G", "P", 2, 5.0)
    tab.g.deschideri[1].rand1_comun_cu_precedenta = True
    prima = tab.deschideri[0].formular
    a_doua = tab.deschideri[1].formular
    prima.seteaza_configuratie("dr", (((4, 20.0),),))
    a_doua.seteaza_configuratie("st", (((4, 18.0),), ((3, 16.0),)))
    tab._sincronizeaza_armare(1, "st")
    assert prima.configuratie("dr") == (((4, 18.0),),)
    g = tab.sincronizeaza()
    scena = scena_ansamblu(g, tema().c)
    etichete = [item.text() for item in scena.items() if hasattr(item, "text")]
    assert "4Ø18 continuu" in etichete and "D2 +3Ø16 călăreți" in etichete
    tab.interactiv_grinda.seteaza_armare(1, "st", (((4, 20.0),), ((2, 18.0),)))
    assert configuratie(g.deschideri[0].intrari, "dr") == (((4, 20.0),),)
    assert configuratie(g.deschideri[1].intrari, "st") == (((4, 20.0),), ((2, 18.0),))


def test_proiectul_salvat_se_redeschide_cu_rezultatele(fereastra, tmp_path):
    f = fereastra
    tab = deschide_E8(f)
    completeaza_E8(tab)
    tab.calculeaza_deschiderea(0)
    manuala = f.adauga_grinda_manuala("Manuală", "P", 2, 4.0)
    manuala.deschideri[1].formular.b.setValue(350)
    cale = tmp_path / "proiect.grinzi"
    assert f.salveaza(cale=cale) and not f.modificat and "proiect.grinzi" in f.windowTitle()

    f.proiect_nou()
    assert f.taburi.count() == 1 and not f.proiect.grinzi
    assert f.deschide_proiect(cale)
    assert f.taburi.count() == 3 and [g.titlu for g in f.proiect.grinzi] == [tab.g.titlu, "Manuală"]
    nou = f.taburi_grinzi[f.proiect.grinzi[0].id]
    verifica_E8(nou.rezultate[0])  # recalculată la deschidere
    assert w.din_etabs(nou.deschideri[0].formular.b)  # sursele ETABS se păstrează
    assert f.taburi_grinzi[f.proiect.grinzi[1].id].deschideri[1].formular.b.value() == 350
    assert not f.modificat


def test_tabul_inchis_se_redeschide_din_lista(fereastra):
    f = fereastra
    tab = f.adauga_grinda_manuala("G", "P", 2)
    tab.deschideri[1].formular.h.setValue(700)
    f._inchide_tab(f.taburi.indexOf(tab))
    assert f.taburi.count() == 1 and len(f.proiect.grinzi) == 1
    f._element_ales(f.arbore.topLevelItem(0).child(1))
    nou = f.taburi.currentWidget()
    assert nou is not tab and nou.taburi.currentIndex() == 2
    assert nou.deschideri[1].formular.h.value() == 700


def test_exportul_schitei_armarii(fereastra, tmp_path):
    tab = fereastra.adauga_grinda_manuala("G", "P", 2)
    for ext in ("png", "svg", "pdf"):
        tab.exporta(str(tmp_path / f"a.{ext}"))
        assert (tmp_path / f"a.{ext}").stat().st_size > 1000
    tab.exporta(str(tmp_path / "d2.png"), 1)
    assert (tmp_path / "d2.png").stat().st_size > 1000


def test_tema_si_barele_ignorate_se_pastreaza(app, tmp_path):
    fisier = str(tmp_path / "setari.ini")
    f = FereastraPrincipala(QSettings(fisier, QSettings.Format.IniFormat))
    f.schimba_tema("inchisa")
    assert tema().inchisa and app.palette().window().color().lightness() < 100
    f.seteaza_ignorate(["dummy*", "rigid*"])
    tab = f.adauga_grinda_manuala("G")
    tab.materiale.seteaza({**MATERIALE_E8, "beton": "C40/50"})
    f.intreaba_la_inchidere = False
    f.close()
    tema().aplica("deschisa")

    g = FereastraPrincipala(QSettings(fisier, QSettings.Format.IniFormat))
    assert tema().inchisa and g.proiect.ignorate == ["dummy*", "rigid*"]
    assert [a.data() for a in g._actiuni_tema.actions() if a.isChecked()] == ["inchisa"]
    assert g.adauga_grinda_manuala("H").materiale.cb_beton.currentText() == "C40/50"
    g.comuta_tema()
    assert not tema().inchisa and app.palette().window().color().lightness() > 150
    g.intreaba_la_inchidere = False
    g.close()
    tema().aplica("deschisa")


def test_creeaza_pachetele_de_calcul_include_grinzile_simple(fereastra):
    f = fereastra
    ml, lant, sap = _grinda_E8(inversata=False)
    f.proiect.combinatie_seismica = "ENVE"
    f.proiect.combinatie_gravitationala = "GS"
    f.conecteaza(sap)
    f.model_lanturi = ml
    f.lant.seteaza_model(ml, lant.story)
    alese = f.lant.lanturi_pachete(toate=True)
    assert [len(c.spans) for c in alese] == [1]  # grinda simplă e detectată
    taburi = f.taburi.count()
    create = f.creeaza_pachete(alese)
    assert len(create) == 1 and f.proiect.grinzi == create and f.taburi.count() == taburi  # fără taburi noi
    assert create[0].deschideri[0].intrari["dc"]  # DC din ETABS sau DCH implicit
    assert f.creeaza_pachete(alese) == [] and len(f.proiect.grinzi) == 1  # cele existente se sar
    assert "deja în proiect" in f.statusBar().currentMessage()


def test_raportul_unei_deschideri_si_meniul_de_export(fereastra, tmp_path):
    from PySide6.QtCore import QPoint
    tab = fereastra.adauga_grinda_manuala("G", "P", 2, 5.0)
    tab.calculeaza_toate()
    html = tab._raport({1}).read_text(encoding="utf-8")
    assert "deschiderea 2" in html and "deschiderea 1 " not in html
    tot = tab._raport(None).read_text(encoding="utf-8")
    assert "deschiderea 1 " in tot and "deschiderea 2" in tot
    texte = [a.text() for a in tab.meniu_export(1, QPoint(), executa=False).actions() if a.text()]
    assert "Exportă raportul deschiderii…" in texte and "Exportă schița grinzii…" in texte
    assert "Exportă raportul deschiderii…" not in [a.text() for a in tab.meniu_export(-1, QPoint(), executa=False).actions()]
    tab.exporta_raport(1, str(tmp_path / "D2.html"))
    assert "deschiderea 2" in (tmp_path / "D2.html").read_text(encoding="utf-8")
    assert [tab.deschideri[0].dreapta.tabText(k) for k in range(4)] == ["Schița armării", "Rezultate",
                                                                         "Schiță interactivă", "Raport"]
    assert tab.sus_ansamblu.tabText(1) == "Schiță interactivă" and tab.sus_ansamblu.tabText(2) == "Raport"


def test_proiectul_corupt_are_mesaj_in_romana(fereastra, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    mesaje = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: mesaje.append(a[2]))
    for nume, continut in (("corupt.grinzi", "nu e json"), ("binar.grinzi", b"\xff\xfe\x81")):
        cale = tmp_path / nume
        cale.write_bytes(continut if isinstance(continut, bytes) else continut.encode())
        assert not fereastra.deschide_proiect(cale)
    assert "nu e un fișier JSON valid (linia 1, coloana 1)" in mesaje[0]
    assert "nu e un fișier text UTF-8" in mesaje[1]
    assert not any(x in m for m in mesaje for x in ("Expecting", "codec", "Errno"))


def test_deschiderea_si_salvarea_fara_modificari_pastreaza_valorile(fereastra, tmp_path):
    """Formularul arată fyd cu 2 zecimale, e la 1 mm, eforturile cu 2 zecimale, L la 1 mm: valorile neatinse
    se salvează cu precizia din fișier, nu rotunjite."""
    import json
    import shutil
    from pathlib import Path
    cale = tmp_path / "p.grinzi"
    shutil.copy(Path(__file__).parent / "proiecte" / "grinda_continua.grinzi", cale)
    pr = Proiect.incarca(cale)
    g = pr.grinzi[0]
    g.materiale.update({"fyd": 500 / 1.15, "e": 28.4, "c_inf": 30.25})
    x = g.deschideri[0].intrari
    x["L"], x["L0"] = 6.0000004, 5.4000002
    x["eforturi"]["I"]["M_min"], x["eforturi"]["J"]["V_G"] = -212.34567, 81.0049
    pr.salveaza(cale, copie=False)
    inainte = json.loads(cale.read_text(encoding="utf-8"))
    assert fereastra.deschide_proiect(cale) and fereastra.salveaza(cale=cale)
    dupa = json.loads(cale.read_text(encoding="utf-8"))
    for a, b in zip(inainte["grinzi"], dupa["grinzi"]):
        assert a["materiale"] == b["materiale"]
        assert [d["intrari"] for d in a["deschideri"]] == [d["intrari"] for d in b["deschideri"]]


def test_forta_taietoare_maxima_din_interfata(fereastra, tmp_path):
    import shutil
    from pathlib import Path
    cale = tmp_path / "s.grinzi"
    shutil.copy(Path(__file__).parent / "proiecte" / "grinda_simpla.grinzi", cale)
    assert fereastra.deschide_proiect(cale)
    g = fereastra.proiect.grinzi[0]
    tab = fereastra.arata_grinda(g.id)
    tab.calculeaza_toate()
    z = g.deschideri[0].rezultat["etrieri_zone"]
    assert tab.materiale.cb_forta.currentData() == "capete" and z["st"]["V_etr"] != z["dr"]["V_etr"]
    tab.materiale.cb_forta.setCurrentIndex(tab.materiale.cb_forta.findData("maxima"))
    tab.calculeaza_toate()
    zm = g.deschideri[0].rezultat["etrieri_zone"]
    assert zm["st"]["V_etr"] == zm["dr"]["V_etr"] == max(z["st"]["V_etr"], z["dr"]["V_etr"])
    assert fereastra.salveaza(cale=cale)
    assert Proiect.incarca(cale).grinzi[0].materiale["forta_taietoare"] == "maxima"
    assert fereastra.deschide_proiect(cale)  # redeschis: combo-ul arată opțiunea salvată
    tab = fereastra.arata_grinda(fereastra.proiect.grinzi[0].id)
    assert tab.materiale.cb_forta.currentData() == "maxima"
