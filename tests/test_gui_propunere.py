"""Interfața motorului de propunere: editorul regulilor, dialogul propunerii, aplicarea pe grindă."""

import os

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


def test_editorul_semnaleaza_valorile_gresite(app):
    dlg = DialogReguli(Reguli())
    dlg.profile.item(0, 1).setText("abc")
    with pytest.raises(ValueError, match="Profilul 1"):
        dlg.reguli()


def test_dialogul_propunerii_si_alternativele(app):
    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    dlg = DialogPropunere(g, Reguli())
    assert dlg.p.ok and dlg.btn_aplica.isEnabled()
    assert dlg.tabel.rowCount() == len(dlg.p.model.zone) == 5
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
    assert "461.70" in h and "565.33" in h and "328.13" in h  # M_Rd jos / st, V_A1 din exemplul E8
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
    pr.grinzi = [_grinda(e, f * M) for e, f in (("E4", 0.8), ("E3", 1.08), ("E2", 0.8))]
    return pr


def test_dialogul_redistribuirii_verticale(app):
    from beam_calculator.gui.dialog_vertical import DialogVertical
    pr = _proiect_vertical()
    dlg = DialogVertical(pr, pr.grinzi[1], Reguli.din_dict({"redistribuire_verticala": True}))
    assert dlg.btn_aplica.isEnabled() and not dlg.btn_anuleaza.isEnabled()
    assert dlg.tabel.rowCount() == 3  # ținta + 2 donatori, sensul „J”
    assert {dlg.tabel.item(i, 3).text() for i in range(3)} == {"cedează", "preia"}
    dlg.ruleaza(Reguli.din_dict({"redistribuire_verticala": True, "redistribuire_verticala_limita": 0.05}))
    assert not dlg.btn_aplica.isEnabled() and "nu acoperă" in dlg.lbl_stare.text()


def test_butonul_redistribuirii_verticale_activeaza_aplica_si_anuleaza(fereastra, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from beam_calculator import redistribuire_verticala as rv
    from beam_calculator.gui.dialog_vertical import DialogVertical
    fereastra.proiect = _proiect_vertical()
    tinta = fereastra.proiect.grinzi[1]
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
    assert any("Redistribuire verticală" in m for m in dlg.p.mesaje)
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
