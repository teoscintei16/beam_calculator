"""Redistribuirea pe reazemul comun: bilanțul ΔM, marcajele din rezultat, CLI, raport, schiță (galben, săgeată)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from beam_calculator import calculeaza  # noqa: E402
from beam_calculator import redistribuire as red  # noqa: E402
from beam_calculator.formatare import raport  # noqa: E402
from beam_calculator.proiect import GrindaProiect, date_grinda, deschideri_manuale, rezumat  # noqa: E402
from tests.test_gui import ARMARE_E8, MATERIALE_E8, intrari_E8  # noqa: E402


def _grinda(q_cedeaza: float = 0.95, q_preia: float = 1.35, calculata: bool = True) -> GrindaProiect:
    """Două deschideri cu reazemul comun 4Φ25: D2 (stânga) are MRd/MEd = q_cedeaza, D1 (dreapta) q_preia."""
    g = GrindaProiect("G", materiale=dict(MATERIALE_E8), deschideri=deschideri_manuale(2, 4.95))
    for d in g.deschideri:
        d.intrari = intrari_E8()
    g.deschideri[1].intrari["armare"]["st"] = list(ARMARE_E8["dr"])  # aceeași armătură peste reazem
    M_Rd = calculeaza(date_grinda(g.deschideri[0].intrari, g.materiale)).sectiuni["dr"].M_Rd
    g.deschideri[0].intrari["eforturi"]["J"]["M_min"] = -M_Rd / q_preia
    g.deschideri[1].intrari["eforturi"]["I"]["M_min"] = -M_Rd / q_cedeaza
    if calculata:
        for d in g.deschideri:
            d.rezultat = rezumat(calculeaza(date_grinda(d.intrari, g.materiale)))
    return g


# ---------------------------------------------------------------- bilanțul


def test_exemplul_din_cerinta_095_si_135_dau_100_si_130():
    t = red.Transfer(1, (1, "st"), (0, "dr"), M_Ed_c=100.0, M_Rd_c=95.0, M_Ed_p=100.0, M_Rd_p=135.0, prag=0.9)
    assert t.ok and t.deficit == pytest.approx(5.0)
    assert t.raport_preia_final == pytest.approx(1.30)


@pytest.mark.parametrize("Rc, Rp, motiv", [(85.0, 200.0, "sub pragul"), (95.0, 103.0, "nu acoperă")])
def test_redistribuirea_se_respinge_sub_prag_sau_fara_surplus(Rc, Rp, motiv):
    t = red.Transfer(1, (1, "st"), (0, "dr"), 100.0, Rc, 100.0, Rp, 0.9)
    assert not t.ok and motiv in t.motiv


def test_reazemul_e_comun_doar_cu_aceeasi_armatura_si_latime():
    g = _grinda(calculata=False)
    assert red.reazem_comun(g, 1)
    g.armare_continua = False
    assert not red.reazem_comun(g, 1)
    g.armare_continua = True
    g.deschideri[1].intrari["b"] = 450.0
    assert not red.reazem_comun(g, 1)
    g.deschideri[1].intrari["b"] = 400.0
    g.deschideri[1].intrari["armare"]["st"] = [5, 25, 0, 0, 1]
    assert not red.reazem_comun(g, 1)


# ---------------------------------------------------------------- marcajele din rezultat


def test_aplica_marcheaza_fetele_si_reface_starea():
    g = _grinda()
    d1, d2 = (d.rezultat for d in g.deschideri)
    assert not d2["sectiuni"]["st"]["ok"]  # 0.95 fără redistribuire
    t = red.aplica(g)
    assert len(t) == 1 and t[0].ok and t[0].cedeaza == (1, "st") and t[0].preia == (0, "dr")
    c, p = d2["sectiuni"]["st"]["redistribuire"], d1["sectiuni"]["dr"]["redistribuire"]
    assert c["rol"] == "cedeaza" and c["cu"] == "D1" and c["raport_final"] == 1.0
    assert p["rol"] == "preia" and p["cu"] == "D2" and p["raport_final"] == pytest.approx(t[0].raport_preia_final)
    assert d2["sectiuni"]["st"]["ok"]
    assert d2["ok"] == (d2["ok_completare"] and d2["ok_etrieri"] and d2["sectiuni"]["jos"]["ok"]
                        and d2["sectiuni"]["dr"]["ok"])
    # idempotent; dezactivată: marcajele dispar și fața rămâne sub 1
    assert len(red.aplica(g)) == 1
    assert red.aplica(g, activ=False) == []
    assert "redistribuire" not in d2["sectiuni"]["st"] and not d2["sectiuni"]["st"]["ok"]
    # pragul mai mare decât raportul feței: transfer respins, marcat ca atare
    t = red.aplica(g, prag=0.97)
    assert len(t) == 1 and not t[0].ok
    assert not d2["sectiuni"]["st"]["ok"] and d2["sectiuni"]["st"]["redistribuire"]["ok"] is False


def test_fara_surplus_pe_fata_vecina_nu_se_redistribuie():
    g = _grinda(q_cedeaza=0.95, q_preia=1.02)
    t = red.aplica(g)
    assert len(t) == 1 and not t[0].ok and "nu acoperă" in t[0].motiv


def test_pragul_vine_din_regulile_proiectului():
    assert red.prag_din_reguli({}) == (0.9, True)
    assert red.prag_din_reguli({"raport_minim_redistribuire": 0.85, "redistribuire_reazem_comun": False}) == (0.85,
                                                                                                             False)
    assert red.prag_din_reguli({"raport_minim_redistribuire": "x"}) == (0.9, True)


# ---------------------------------------------------------------- CLI și raport


def test_cli_si_raportul_arata_redistribuirea():
    from beam_calculator.cli import calculeaza_grinda
    from beam_calculator.raport.raport import raport_grinda
    g = _grinda(calculata=False)
    out = calculeaza_grinda(g)
    assert out[1]["sectiuni"]["st"]["redistribuire"]["ok"]
    assert any("cedează ΔM" in m for m in out[1]["mesaje"]) and any("cedează ΔM" in m for m in out[0]["mesaje"])
    html = raport_grinda(g)
    assert "Redistribuirea momentelor între reazeme" in html and "⇄ acoperit" in html
    assert "→ 1.00 ⇄" in html
    assert "Redistribuirea momentelor" not in raport_grinda(g, redistribuire=False)
    out = calculeaza_grinda(g, redistribuire=False)
    assert "redistribuire" not in out[1]["sectiuni"]["st"]


# ---------------------------------------------------------------- schița


def test_schita_arata_redistribuirea_cu_galben_si_sageata():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QGraphicsPathItem, QGraphicsSimpleTextItem

    from beam_calculator.gui.armare_schita import scena_ansamblu, scena_deschidere
    from beam_calculator.gui.tema import tema
    QApplication.instance() or QApplication([])
    g = _grinda()
    [t] = red.aplica(g)
    c = tema().c
    s = scena_ansamblu(g, c)
    texte = {x.text(): x for x in s.items() if isinstance(x, QGraphicsSimpleTextItem)}
    sc, sp = g.deschideri[1].rezultat["sectiuni"]["st"], g.deschideri[0].rezultat["sectiuni"]["dr"]
    cedeaza = f"D2: {raport(sc['raport'])} → 1.00 ⇄"
    preia = f"D1: {raport(sp['raport'])} → {raport(t.raport_preia_final)} ⇄"
    assert cedeaza in texte and preia in texte and f"ΔM = {t.deficit:.1f} kNm" in texte
    galben = c["redistribuire"].lower()
    assert texte[cedeaza].brush().color().name() == galben
    assert any(x.pen().color().name() == galben for x in s.items() if isinstance(x, QGraphicsPathItem))  # săgeata
    assert any(x.startswith("  Galben ⇄") for x in texte)  # legenda
    s2 = scena_deschidere(g.deschideri[1], g.materiale, c, "D2", g.deschideri[1].rezultat)  # scena trăiește cât textele
    t2 = [x.text() for x in s2.items() if isinstance(x, QGraphicsSimpleTextItem)]
    assert f"M_Rd / M_Ed = {cedeaza[4:]}" in t2 and any("cedează ΔM" in x for x in t2)


def test_etichetele_schitei_nu_se_suprapun_pe_deschideri_scurte():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QGraphicsSimpleTextItem

    from beam_calculator.gui.armare_schita import scena_ansamblu
    from beam_calculator.gui.tema import tema
    QApplication.instance() or QApplication([])
    g = GrindaProiect("G", materiale=dict(MATERIALE_E8), deschideri=deschideri_manuale(3, 5.0))
    for d, L in zip(g.deschideri, (2.15, 9.15, 2.15)):
        d.intrari = intrari_E8()
        d.intrari["L"] = L
        d.intrari["armare"]["st"] = d.intrari["armare"]["dr"] = list(ARMARE_E8["dr"])
        d.rezultat = rezumat(calculeaza(date_grinda(d.intrari, g.materiale)))
    red.aplica(g)
    s = scena_ansamblu(g, tema().c, "G")
    r = [x.sceneBoundingRect() for x in s.items()
         if isinstance(x, QGraphicsSimpleTextItem) and x.text().strip() not in ("", "|")]
    if not any(x.width() > 0 for x in r):
        pytest.skip("platforma Qt nu are fonturi (dimensiunile textelor sunt nule)")
    sus = [x for x in r if x.bottom() < 0]  # deasupra grinzii: reazemele, numele, săgețile
    for i, a in enumerate(sus):
        for b in sus[i + 1:]:
            assert not a.intersects(b), (a, b)


def test_redistribuirea_aleasa_intre_reazeme_oarecare():
    """Săgeata reazem → reazem (schița interactivă): deficitul feței care cedează trece la o față oarecare a grinzii
    care are surplus; pragul rămâne, iar fețele aceluiași reazem comun nu se aleg (redistribuirea lor e automată)."""
    from beam_calculator.proiect import GrindaProiect, deschideri_manuale
    g = GrindaProiect("G", deschideri=deschideri_manuale(3))
    g.armare_continua = False
    momente = [{"st": (100.0, 95.0), "jos": (50.0, 80.0), "dr": (100.0, 130.0)},
               {"st": (100.0, 130.0), "jos": (50.0, 80.0), "dr": (100.0, 100.0)},
               {"st": (100.0, 100.0), "jos": (50.0, 80.0), "dr": (100.0, 102.0)}]
    assert red.analizeaza(g, momente) == []
    red.seteaza_manual(g, (0, "st"), (2, "dr"))  # deficit 5, surplus 2: nu ajunge
    t, = red.analizeaza(g, momente)
    assert t.manual and not t.ok and "nu acoperă" in t.motiv
    red.seteaza_manual(g, (0, "st"), (1, "st"))  # înlocuiește săgeata aceleiași fețe; surplus 30
    t, = red.analizeaza(g, momente)
    assert t.manual and t.ok and t.preia == (1, "st") and t.deficit == pytest.approx(5.0)
    assert "aleasă între reazeme" in red.text(g, t) and "(ales)" in red.nume_reazem(g, t)
    assert red.fete_comune(g, (0, "dr"), (1, "st")) and not red.fete_comune(g, (0, "st"), (1, "st"))
    assert red.sterge_manual(g, (0, "st")) and red.manuale(g) == []
