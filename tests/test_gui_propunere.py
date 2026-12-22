"""Interfața motorului de propunere: editorul regulilor, dialogul propunerii, aplicarea pe grindă."""

import os
from copy import deepcopy

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from beam_calculator import armare as arm  # noqa: E402
from beam_calculator.gui.dialog_propunere import DialogPropunere  # noqa: E402
from beam_calculator.gui.dialog_reguli import DialogReguli  # noqa: E402
from beam_calculator.gui.fereastra import FereastraPrincipala  # noqa: E402
from beam_calculator.gui.tema import tema  # noqa: E402
from beam_calculator.proiect import Proiect, configuratie  # noqa: E402
from beam_calculator.propunere import Reguli  # noqa: E402
from tests.test_propunere import grinda  # noqa: E402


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


def test_editorul_regulilor_intoarce_aceleasi_reguli(app):
    r = Reguli()
    r.raport_maxim = 1.4
    r.diametre = [12.0, 14.0, 16.0, 20.0]
    r.profile[0].max_bare_rand1 = "3"
    r.criterii_simpla[2].activ = False
    dlg = DialogReguli(r)
    assert dlg.reguli() == r
    dlg.editori["spatiu_vibrare"].w.setValue(40)
    dlg.editori["metoda_Mrd"].w.setCurrentText("simplificat")
    dlg.profile.item(1, 2).setText("22")
    dlg.profile.setCurrentCell(1, 0)
    dlg._sterge_profil()
    x = dlg.reguli()
    assert x.spatiu_vibrare == 40 and x.metoda_Mrd == "simplificat"
    assert len(x.profile) == len(r.profile) - 1
    # criteriile se pot reordona
    t = dlg.tab_simpla.t
    t.setCurrentCell(1, 0)
    from beam_calculator.gui.dialog_reguli import _muta
    _muta(t, -1)
    assert [c.cheie for c in dlg.reguli().criterii_simpla][:2] == ["diametru_max", "randuri"]


def test_calareti_locali_implicit_si_dezactivare_salvata(app, tmp_path):
    dlg = DialogReguli(Reguli())
    assert dlg.editori["calareti_locali"].w.isChecked()
    dlg.editori["calareti_locali"].w.setChecked(False)
    cale = tmp_path / "reguli.json"
    dlg.reguli().salveaza(cale)
    assert not Reguli.incarca(cale).calareti_locali
    vechi = Reguli.din_dict({"reazem_comun": "rand1"})
    assert vechi.reazem_comun == "da" and vechi.calareti_locali


def test_pasii_etrierilor_din_interfata_ajung_in_propunere(app, tmp_path):
    from beam_calculator.propunere.etrieri import propune_etrieri
    from tests.test_propunere import grinda

    dlg = DialogReguli(Reguli())
    for nume in ("etrieri_pasuri_reazem", "etrieri_pasuri_camp", "etrieri_permite_rezerva", "etrieri_ordine",
                 "etrieri_pas_treapta", "etrieri_pas_cel_mai_des"):
        assert nume not in dlg.editori  # regulile vechi de pași au fost înlocuite (07–08.12.2026)
    assert dlg.editori["etrieri_pasi"].w.text() == "100, 150, 200"
    dlg.editori["etrieri_pasi"].w.setText("200, 100, 150")
    dlg.editori["etrieri_camp_factor"].w.setValue(1.5)
    dlg.editori["etrieri_seturi_max"].w.setValue(1)
    cale = tmp_path / "reguli.json"
    dlg.reguli().salveaza(cale)
    r = Reguli.incarca(cale)
    assert (r.etrieri_pasi, r.etrieri_camp_factor, r.etrieri_seturi_max) == ([100, 150, 200], 1.5, 1)
    e = propune_etrieri(grinda(1, [(50, 50, 50)]), r)[0]
    o, s, n, c = e.seturi[0]
    # s_max = h/4 = 137.5 → singurul pas permis 100 (125 nu e permis); câmp ≤ 1.5 × 100: 150 nu preia forța
    # (Φ8/150 dă 2/3 din V_Rd,s de la 100), deci tot 100
    assert e.ok and len(e.seturi) == 1 and n == 2 and s == 100 and c == 100
    assert e.zone["camp"]["V_Rd_s"] * 100 / 150 < e.zone["camp"]["V_etr"]


def test_editorul_semnaleaza_valorile_gresite(app):
    dlg = DialogReguli(Reguli())
    dlg.profile.item(0, 1).setText("abc")
    with pytest.raises(ValueError, match="Profilul 1"):
        dlg.reguli()


def test_dialogul_propunerii_si_alternativele(app):
    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    dlg = DialogPropunere(g, Reguli())
    assert dlg.p.ok and dlg.btn_aplica.isEnabled()
    assert dlg.tabel.rowCount() == len(dlg.p.model.zone) == 6
    assert "rândul 1 comun, călăreți locali" in dlg.lbl_info.text()
    assert dlg.cb_solutie.count() == 1 + Reguli().alternative
    dlg.cb_solutie.setCurrentIndex(2)
    assert dlg.solutie() is dlg.p.alternative[1]
    assert dlg.tabel.item(0, 2).text() == dlg.p.alternative[1].variante["R0"].text
    r = Reguli()
    r.simetrie_fortata = True
    dlg.ruleaza(r)
    assert dlg.cb_solutie.currentIndex() == 0 and "simetrie" in dlg.lbl_info.text()


def test_dialogul_pentru_sectiune_insuficienta(app):
    dlg = DialogPropunere(grinda(1, [(500, 300, 500)], b=250, h=400), Reguli())
    assert not dlg.btn_aplica.isEnabled() and dlg.solutie() is None
    assert "insuficient" in dlg.lbl_stare.text()
    assert "Profil 3" in dlg.detalii.toPlainText()


def test_aplicarea_pe_grinda_din_proiect(fereastra):
    g = grinda(3, [(80, 90, 210), (200, 70, 205), (210, 90, 85)])
    fereastra.proiect.grinzi.append(g)
    tab = fereastra.arata_grinda(g.id)
    dlg = DialogPropunere(tab.g, fereastra.reguli_armare())
    fereastra.aplica_propunerea(tab, dlg.solutie())
    for d, a in zip(g.deschideri, dlg.solutie().armare):
        for k in ("jos", "st", "dr"):
            assert configuratie(d.intrari, k) == a[k]
            assert tab.deschideri[d.index - 1].formular.configuratie(k) == a[k]
    assert all(tab.stare(i) for i in range(3))  # calculate după aplicare, toate OK
    assert fereastra.modificat


def test_regulile_se_pastreaza_in_proiect_si_ca_implicite(fereastra, tmp_path):
    assert fereastra.reguli_armare() == Reguli()
    r = Reguli()
    r.raport_maxim = 1.3
    fereastra.proiect.reguli_armare = r.ca_dict()
    cale = fereastra.proiect.salveaza(tmp_path / "p.grinzi")
    assert Reguli.din_dict(Proiect.incarca(cale).reguli_armare).raport_maxim == 1.3
    fereastra.proiect = Proiect()
    assert fereastra.reguli_armare() == Reguli()
    import json
    fereastra.setari.setValue("propunere/reguli", json.dumps(r.ca_dict()))
    assert fereastra.reguli_armare().raport_maxim == 1.3


def test_butonul_din_tab_deschide_propunerea(fereastra, monkeypatch):
    g = grinda(1, [(120, 90, 140)])
    fereastra.proiect.grinzi.append(g)
    tab = fereastra.arata_grinda(g.id)
    vazut = {}

    def exec_(self):
        vazut["dlg"] = self
        return DialogPropunere.DialogCode.Accepted

    monkeypatch.setattr(DialogPropunere, "exec", exec_)
    inainte = deepcopy(g.deschideri[0].intrari)
    fereastra.previzualizare_automata = False  # previzualizarea: „Închide” → armarea rămâne
    tab.btn_propune.click()
    assert g.deschideri[0].intrari == inainte
    assert [x["grinda"] for x in fereastra.ultima_previzualizare["modificate"]] == [g.titlu]
    fereastra.previzualizare_automata = True  # „Aplică”
    tab.btn_propune.click()
    sol = vazut["dlg"].solutie()
    assert arm.text(configuratie(g.deschideri[0].intrari, "st")) == sol.variante["R0"].text


# ---------------------------------------------------------------- raportul de calcul


def test_raportul_de_calcul_reproduce_E8_si_are_formulele_formatate():
    from beam_calculator.proiect import DeschidereProiect, GrindaProiect
    from beam_calculator.raport import raport_proiect
    from tests.test_gui import MATERIALE_E8, intrari_E8

    g = GrindaProiect("E8", etaj="Story8", materiale=dict(MATERIALE_E8))
    g.deschideri = [DeschidereProiect(1, "E8", intrari=intrari_E8())]
    h = raport_proiect(Proiect(grinzi=[g]))
    assert h.startswith("<!DOCTYPE html>") and "Pasul 14" in h
    assert h.count('<svg class="f"') > 50  # formulele sunt SVG
    assert 'class="eroare" title' not in h  # nicio formulă nu a căzut pe text
    assert "461.70" in h and "565.33" in h and "349.49" in h  # M_Rd jos / st, V_A1 din exemplul E8 (statică)
    assert h.count("✘ NU") >= 2  # 7.1 pică la jos și st (0.998, 0.995)


def test_raportul_cu_date_incomplete_si_armare_pe_randuri():
    from beam_calculator.raport import raport_proiect

    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    g.deschideri[0].intrari["armare_detaliu"]["st"] = [[[2, 22], [2, 16]], [[2, 16]]]
    g.deschideri[1].intrari["dc"] = ""
    h = raport_proiect(Proiect(grinzi=[g]))
    assert "2Ø22 + 2Ø16 / 2Ø16" in h and "$y_2 = y_1" in h  # rândul 2: formula SVG (sursa TeX e în comentariu)
    assert "date incomplete" in h and "DC" in h


def test_raportul_din_fereastra(fereastra):
    g = grinda(1, [(120, 90, 140)])
    fereastra.proiect.grinzi.append(g)
    fereastra.arata_grinda(g.id)
    cale = fereastra.raport(arata_dialogul=False)
    h = cale.read_text(encoding="utf-8")
    assert "data:image/svg+xml;base64," in h  # schița armării e inclusă
    assert fereastra.raport(tot=True, arata_dialogul=False).exists()


def test_dialogul_datelor_pentru_raport(app):
    from beam_calculator.gui.dialog_antet import DialogAntet
    d = DialogAntet({"lucrare": "Bloc", "faza": "PT"})
    assert d.campuri["lucrare"].text() == "Bloc"
    d.campuri["verificat"].setText("  Ing. B ")
    d.campuri["faza"].setText("")
    assert d.antet() == {"lucrare": "Bloc", "verificat": "Ing. B"}


def test_antetul_din_fereastra_se_pastreaza_ca_implicit(fereastra):
    fereastra.proiect.antet = {"lucrare": "Bloc"}
    fereastra.setari.setValue("raport/antet", '{"proiectant": "Firma"}')
    assert fereastra.antet_implicit() == {"proiectant": "Firma"}
    fereastra.proiect_nou()
    assert fereastra.proiect.antet == {"proiectant": "Firma"}


# ---------------------------------------------------------------- redistribuirea pe verticală


def _proiect_vertical():
    from tests.test_redistribuire_verticala import _grinda
    from beam_calculator import redistribuire_verticala as rv
    cap = rv.capacitate_maxima(_grinda("E3", 100.0))[0]
    M = min(cap["jos"], cap["dr"])
    pr = Proiect(etaje=["E4", "E3", "E2"])
    pr.grinzi = [_grinda(e, f * M) for e, f in (("E4", 0.8), ("E3", 1.04), ("E2", 0.8))]
    return pr


def test_dialogul_redistribuirii_verticale(app):
    from beam_calculator.gui.dialog_vertical import DialogVertical
    pr = _proiect_vertical()
    dlg = DialogVertical(pr, pr.grinzi[1], Reguli.din_dict({"redistribuire_verticala": True}))
    assert dlg.btn_aplica.isEnabled() and not dlg.btn_anuleaza.isEnabled()
    assert dlg.tabel.rowCount() == 3  # ținta + 2 donatori, sensul „J”
    assert {dlg.tabel.item(i, 3).text() for i in range(3)} == {"cedează", "preia"}
    dlg.ruleaza(Reguli.din_dict({"redistribuire_verticala": True, "redistribuire_verticala_limita": 0.02}))
    assert not dlg.btn_aplica.isEnabled() and "nu" in dlg.lbl_stare.text()


def test_butonul_redistribuirii_verticale_activeaza_aplica_si_anuleaza(fereastra, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from beam_calculator import redistribuire_verticala as rv
    from beam_calculator.gui.dialog_vertical import DialogVertical
    fereastra.proiect = _proiect_vertical()
    tinta = fereastra.proiect.grinzi[1]
    for g in fereastra.proiect.grinzi:
        fereastra.arata_grinda(g.id)
    tab = fereastra.arata_grinda(tinta.id)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    actiune = {"v": "aplica"}

    def exec_(dlg):
        dlg.actiune = actiune["v"]
        return DialogVertical.DialogCode.Accepted

    monkeypatch.setattr(DialogVertical, "exec", exec_)
    tab.btn_verticala.click()
    assert fereastra.reguli_armare().redistribuire_verticala  # opțiunea s-a activat la cerere
    assert rv.are_transferuri(fereastra.proiect, tinta)
    assert all(d.rezultat and d.rezultat["ok"] for x in fereastra.proiect.grinzi for d in x.deschideri)
    assert rv.factor(tinta.deschideri[0].intrari, "J") < 1
    actiune["v"] = "anuleaza"
    tab.btn_verticala.click()
    assert not rv.are_transferuri(fereastra.proiect, tinta)
    assert rv.factor(tinta.deschideri[0].intrari, "J") == 1


def test_propunerea_insuficienta_ofera_redistribuirea_verticala(app):
    pr = _proiect_vertical()
    dlg = DialogPropunere(pr.grinzi[1], Reguli())
    assert dlg.p.status == "insuficient" and dlg.btn_verticala.isHidden()
    dlg.ruleaza(Reguli.din_dict({"redistribuire_verticala": True}))
    assert not dlg.btn_verticala.isHidden()
    assert any("redistribuirea pe verticală" in m for m in dlg.p.mesaje)
    dlg.btn_verticala.click()
    assert dlg.vrea_verticala


def test_dialogul_vertical_are_elevatia(app):
    from beam_calculator.gui.dialog_vertical import DialogVertical
    pr = _proiect_vertical()
    dlg = DialogVertical(pr, pr.grinzi[1], Reguli.din_dict({"redistribuire_verticala": True}))
    assert [dlg.taburi.tabText(i) for i in range(dlg.taburi.count())] == ["Detalii", "Elevație"]
    dlg.ruleaza()
    assert dlg.taburi.count() == 2  # elevația se reface, nu se adaugă


def test_butonul_redistribuirii_in_camp_si_diagrama(app):
    from beam_calculator import redistribuire_verticala as rv
    g = grinda(1, [(100, 300, 100)], b=300, h=500)
    cap = rv.capacitate_maxima(g)[0]["st"]
    g = grinda(1, [(1.05 * cap, 0.3 * cap, 0.5 * cap)], b=300, h=500)
    dlg = DialogPropunere(g, Reguli())
    if dlg.p.status != "insuficient":
        pytest.skip("grinda de test se armează fără redistribuire")
    assert not dlg.btn_camp.isHidden()
    dlg.btn_camp.click()
    assert dlg.reguli.redistribuire_camp and dlg.p.ok, dlg.p.mesaje
    assert dlg.btn_camp.isHidden()
    assert any(dlg.taburi.tabText(i).startswith("Diagrama") for i in range(dlg.taburi.count()))


def test_redistribuirile_automate_si_in_plan_din_fereastra(fereastra, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from beam_calculator import redistribuire_plan as rp
    from beam_calculator import redistribuire_verticala as rv
    from beam_calculator.gui.dialog_text import DialogText
    from tests.test_redistribuire_plan import _stiva
    cap = rv.capacitate_maxima(_grinda_v("E3"))[0]
    M = min(cap["jos"], cap["dr"])
    fereastra.proiect = _stiva(M, 1.09)
    tinta = next(x for x in fereastra.proiect.grinzi if x.titlu == "B1" and x.etaj == "E3")
    for g in fereastra.proiect.grinzi:
        fereastra.arata_grinda(g.id)
    tab = fereastra.arata_grinda(tinta.id)
    texte = []
    monkeypatch.setattr(DialogText, "exec", lambda dlg: texte.append(dlg.text.toPlainText()) or 0)
    tab.cere_automat.emit(tab)
    assert "✔" in texte[-1] and rp.are_transferuri(fereastra.proiect, tinta)
    assert all(d.rezultat and d.rezultat.get("ok") for d in tinta.deschideri)
    # dialogul planului arată analiza (aici: deja rezolvată, deci nimic necesar) și butoanele
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    tab.cere_plan.emit(tab)
    assert "Redistribuire în plan pentru B1 / E3" in texte[-1]


def _grinda_v(etaj):
    from tests.test_redistribuire_verticala import _grinda
    return _grinda(etaj, 100.0)


def test_schita_interactiva_editare_delta_si_transfer(fereastra):
    from PySide6.QtCore import QPoint
    from beam_calculator import redistribuire_camp as rc
    from beam_calculator import redistribuire_manuala as rm
    from beam_calculator import redistribuire_verticala as rv
    from beam_calculator.gui.schita_interactiva import Tinta, tintibil
    from tests.test_redistribuire_plan import _stiva
    cap = rv.capacitate_maxima(_grinda_v("E3"))[0]
    M = min(cap["jos"], cap["dr"])
    fereastra.proiect = _stiva(M, 1.04)
    tinta = next(x for x in fereastra.proiect.grinzi if x.titlu == "B1" and x.etaj == "E3")
    tab = fereastra.arata_grinda(tinta.id)
    p = tab.deschideri[0].interactiv
    assert tab.deschideri[0].dreapta.tabText(2) == "Schiță interactivă"
    p.actualizeaza()
    roluri = {(t.rol, t.cheie) for t in p.vedere._index}
    assert {("armare", "st"), ("armare", "dr"), ("armare", "jos"), ("etrieri", None)} <= roluri
    assert all(t.gid == tinta.id for t in p.vedere._index)
    # țintele de click sunt doar textele (nu barele)
    assert all(p.vedere.elemente(t) for t in p.vedere._index if t.rol in ("armare", "raport"))
    assert all(tintibil(x) for t in p.vedere._index for x in p.vedere.elemente(t))
    # editorul armăturii: rânduri și grupe, aplicate pe loc (fără Enter)
    pop = p.editeaza_armare(0, "jos", QPoint(0, 0))
    sn, sd = pop.widgeturi[0][0]
    sn.setValue(4)
    pop.aplica()  # (temporizatorul de 0.25 s)
    assert configuratie(tinta.deschideri[0].intrari, "jos")[0][0][0] == 4
    assert tinta.deschideri[0].rezultat is not None
    pop._adauga_grupa(0)
    pop._adauga_rand()
    assert len(pop.cfg) == 2 and len(pop.cfg[0]) == 2
    pop.aplica()
    cfg = configuratie(tinta.deschideri[0].intrari, "jos")
    assert len(cfg) == 2 and len(cfg[0]) == 2
    pop._text_scris("3Ø20")
    pop.aplica()
    assert configuratie(tinta.deschideri[0].intrari, "jos") == arm.parseaza("3Ø20")
    pop._text_scris("4 bare")  # text greșit: mesaj, nimic scris
    assert pop.err.text()
    pop.close()
    # δ reazem → câmp (săgeata trasă spre câmp deschide detaliile cu δ precompletat)
    p._sageata(Tinta("raport", tinta.id, 0, "dr"), Tinta("armare", tinta.id, 0, "jos"))
    assert p._popup is not None
    p._popup.close()
    p.seteaza_delta(0, "dr", 0.05)
    assert rc.factori(tinta.deschideri[0].intrari) == (0.0, pytest.approx(0.05))
    p.actualizeaza()
    assert any(t.rol == "delta" for t in p.vedere._index)
    ed = p.detalii(0, "dr", QPoint(0, 0))
    ed.sb.setValue(3.0)
    ed.aplica()
    assert rc.factori(tinta.deschideri[0].intrari)[1] == pytest.approx(0.03)
    ed.close()
    p.seteaza_delta(0, "dr", 0.0)
    assert rc.citeste(tinta.deschideri[0].intrari) is None
    # pe verticală: doar grinda aliniată (aceeași deschidere), fără grinzile paralele
    p.seteaza_mod("verticala")
    gid = {t.gid for t in p.vedere._index}
    sus = next(x for x in fereastra.proiect.grinzi if x.titlu == "B1" and x.etaj == "E4")
    paralela = next(x for x in fereastra.proiect.grinzi if x.titlu == "B2" and x.etaj == "E3")
    assert {tinta.id, sus.id} <= gid and paralela.id not in gid
    assert {t.i for t in p.vedere._index if t.rol != "transfer"} == {0}
    assert p.transfer(Tinta("raport", tinta.id, 0, "dr"), Tinta("raport", sus.id, 0, "dr"), executa=False) is None
    fereastra.arata_grinda(sus.id)
    fereastra.arata_grinda(tinta.id)
    dlg = p.transfer(Tinta("raport", tinta.id, 0, "dr"), Tinta("raport", sus.id, 0, "dr"), executa=False)
    assert dlg is not None and len(dlg.bife) == 1
    dlg.sb.setValue(2.0)
    assert dlg.tinta.k == pytest.approx(0.98) and dlg.btn_ok.isEnabled()
    p.aplica_transfer(tinta, 0, "J", dlg.tinta, dlg.cand)
    assert rm.are_transferuri(fereastra.proiect, tinta)
    assert rv.factor(tinta.deschideri[0].intrari, "J") == pytest.approx(0.98)
    assert rv.factor(sus.deschideri[0].intrari, "J") > 1
    p.actualizeaza()
    transfer = [t for t in p.vedere._index if t.rol == "transfer"]
    assert transfer
    # în plan: grinda și cele paralele; a doua săgeată a aceleiași ținte – transferul ales rămâne bifat
    p.seteaza_mod("plan")
    gid = {t.gid for t in p.vedere._index}
    assert {tinta.id, paralela.id} <= gid and sus.id not in gid
    fereastra.arata_grinda(paralela.id)
    fereastra.arata_grinda(tinta.id)
    dlg2 = p.transfer(Tinta("raport", tinta.id, 0, "dr"), Tinta("raport", paralela.id, 0, "dr"), executa=False)
    assert dlg2 is not None and len(dlg2.bife) == 2 and dlg2.sb.value() == pytest.approx(2.0)
    p.anuleaza_grup(transfer[0].i)
    assert not rm.are_transferuri(fereastra.proiect, tinta)
    # meniul contextual: acțiunile elementului și exportul
    m = p.meniu_pentru(Tinta("armare", tinta.id, 0, "dr"), QPoint(0, 0))
    texte = [a.text() for a in m.actions()]
    assert "Modifică armătura…" in texte and "Exportă schița grinzii…" in texte


def test_schita_interactiva_reazem_spre_reazem(fereastra):
    from PySide6.QtCore import QPoint
    from beam_calculator import redistribuire as red
    from beam_calculator.gui.schita_interactiva import Tinta
    tab = fereastra.adauga_grinda_manuala("G", "P", 3, 5.0)
    tab.calculeaza_toate()
    p = tab.interactiv_grinda
    g = tab.g
    p.actualizeaza()
    # fețele aceluiași reazem interior: automat, nu se trage
    p._sageata(Tinta("raport", g.id, 0, "dr"), Tinta("raport", g.id, 1, "st"))
    assert "automată" in p.lbl.text() and not red.manuale(g)
    # reazem → alt reazem al grinzii
    p._sageata(Tinta("raport", g.id, 0, "st"), Tinta("raport", g.id, 2, "dr"))
    assert red.manuale(g) == [((0, "st"), (2, "dr"))]
    p.actualizeaza()
    assert any(t.rol == "reazem" for t in p.vedere._index)
    m = p.meniu_pentru(Tinta("reazem", g.id, 0, "st"), QPoint(0, 0))
    assert "Anulează săgeata reazem → reazem" in [a.text() for a in m.actions()]
    p.sterge_reazem((0, "st"))
    assert not red.manuale(g)


def test_schita_interactiva_etrieri(fereastra):
    from PySide6.QtCore import QPoint
    from beam_calculator.gui.schita_interactiva import parseaza_etrieri, parseaza_inclinate
    assert parseaza_etrieri("Ø8/150 (2 ram.) + 10/100 x4") == [[8, 150.0, 2], [10, 100.0, 2], [10, 100.0, 2]]
    assert parseaza_inclinate("2Ø16") == [2, 16] and parseaza_inclinate("") is None
    with pytest.raises(ValueError):
        parseaza_etrieri("Ø7/150")
    tab = fereastra.adauga_grinda_manuala("G", "P", 2, 5.0)
    f = tab.deschideri[0].formular
    f.cb_dc.setCurrentIndex(f.cb_dc.findData("DCH"))
    tab.g.deschideri[0].intrari["eforturi"]["I"]["V_G"] = -80.0
    tab.reincarca_deschiderea(0)
    p = tab.deschideri[0].interactiv
    rez = p.propune_etrierii([0])
    assert rez and tab.g.deschideri[0].intrari["etrieri"]
    pop = p.editeaza_etrieri(0, QPoint(0, 0))
    sd, ss, sn, sc = pop.w_etr[0]
    sd.setCurrentIndex(sd.findData(10))
    ss.setValue(100)
    sn.setValue(2)
    sc.setValue(150)
    pop.sn_i.setValue(0)
    pop.aplica()
    assert tab.g.deschideri[0].intrari["etrieri"] == [[10, 100.0, 2, 150.0]]
    assert tab.g.deschideri[0].intrari["inclinate"] is None
    pop._adauga()
    pop.aplica()
    assert len(tab.g.deschideri[0].intrari["etrieri"]) == 2
    assert tab.g.deschideri[0].rezultat is not None
    pop.close()
    # în ansamblu etrierii au etichetă (ținta click-ului)
    pg = tab.interactiv_grinda
    pg.actualizeaza()
    assert {("etrieri", 0), ("etrieri", 1)} <= {(t.rol, t.i) for t in pg.vedere._index}


def test_propune_si_calculeaza_tot(fereastra):
    from beam_calculator import redistribuire_verticala as rv
    from tests.test_redistribuire_plan import _stiva
    cap = rv.capacitate_maxima(_grinda_v("E3"))[0]
    fereastra.proiect = _stiva(min(cap["jos"], cap["dr"]), 1.04)
    stari = fereastra.propune_si_calculeaza_tot(confirma=False)
    assert len(stari) == len(fereastra.proiect.grinzi)
    assert all(d.rezultat is not None for g in fereastra.proiect.grinzi for d in g.deschideri)
    assert any(st.stare == "propunere" for st in stari)
    assert fereastra.modificat


def test_etrierii_propusi_in_interfata_sunt_cei_din_cli(fereastra, tmp_path):
    """Același proiect: `propune --toate --aplica` din CLI și propunerea aplicată din interfață dau aceiași etrieri,
    seturi de câte două ramuri (algoritmul din 07.12.2026)."""
    from tests.test_etabs_instantanee import cli
    from tests.test_etrieri_algoritm import _proiect
    (tmp_path / "cli").mkdir()
    (tmp_path / "gui").mkdir()
    cale_cli = _proiect(tmp_path / "cli", [[8, 150, 2, 300]], VG=700.0)
    cale_gui = _proiect(tmp_path / "gui", [[8, 150, 2, 300]], VG=700.0)
    cli("propune", cale_cli, "--toate", "--aplica", cod=None)
    assert fereastra.deschide_proiect(cale_gui)
    g = fereastra.proiect.grinzi[0]
    tab = fereastra.arata_grinda(g.id)
    dlg = DialogPropunere(tab.g, fereastra.reguli_armare())
    fereastra.aplica_propunerea(tab, dlg.solutie())
    asteptat = Proiect.incarca(cale_cli).grinzi[0].deschideri[0].intrari["etrieri"]
    assert len(asteptat) == 2 and all(int(s[2]) == 2 for s in asteptat)  # la 700 kN: al doilea set
    norm = lambda l: [list(map(float, s)) for s in l]  # noqa: E731
    assert norm(g.deschideri[0].intrari["etrieri"]) == norm(asteptat)
    randuri = tab.deschideri[0].formular.etrieri
    assert len(randuri) == 2 and all(n.value() == 2 for _, _, _, n, _ in randuri)


def test_proiectul_vechi_cu_4_ramuri_apare_in_interfata_ca_seturi_de_doua(fereastra, tmp_path):
    from tests.test_etrieri_algoritm import _proiect
    cale = _proiect(tmp_path, [[8, 100, 4, 200], [8, 100, 2, 200]])
    assert fereastra.deschide_proiect(cale)
    tab = fereastra.arata_grinda(fereastra.proiect.grinzi[0].id)
    randuri = tab.deschideri[0].formular.etrieri
    assert [(dw.currentData() if hasattr(dw, "currentData") else None, s.value(), n.value(), c.value())
            for _, dw, s, n, c in randuri] == [(8.0, 100.0, 2, 200.0)] * 3
