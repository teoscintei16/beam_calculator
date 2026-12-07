"""Grinzi continue: lanțul manual, eforturile pe deschidere (ETABS simulat), panoul și schița."""

import math
import os

import pytest

from beam_calculator.etabs.conexiune import EtabsError
from beam_calculator.etabs.citire import RandEfort
from beam_calculator.etabs.continuitate.continuity import ChainMember, build_chains
from beam_calculator.etabs.lanturi import (
    ModelLanturi,
    citeste_deschidere,
    detecteaza,
    etaje_regula,
    in_deschidere,
    lant_care_contine,
    lant_din_bare,
    lant_din_etichete,
    lanturi_etaj,
)
from tests.etabs_simulat import Model, SapSimulat
from tests.test_continuitate_lanturi import Builder


def trei_deschideri():
    """Stâlpi la x = 0, 5, 11, 15; trei grinzi pe X și una perpendiculară, pe etajul S1."""
    b = Builder()
    for x in (0, 5, 11, 15):
        b.column(x, 0)
    bare = [b.beam((0, 0, 3), (5, 0, 3)), b.beam((5, 0, 3), (11, 0, 3)), b.beam((11, 0, 3), (15, 0, 3))]
    transversala = b.beam((5, 0, 3), (5, 6, 3))
    return ModelLanturi(b.finish()), bare, transversala


# ---------------------------------------------------------------- lanț manual


def test_lant_manual_egal_cu_detectia_in_orice_ordine():
    ml, bare, _ = trei_deschideri()
    auto = lant_care_contine(detecteaza(ml, "S1"), bare[1])
    manual = lant_din_bare(ml, [bare[2], bare[0], bare[1]])
    assert manual.id == auto.id == "+".join(bare)
    assert [round(d.length, 3) for d in manual.spans] == [5, 6, 4]
    assert [s.kind for s in manual.supports] == ["column"] * 4


def test_lant_manual_respinge_bare_necoliniare():
    ml, bare, transversala = trei_deschideri()
    with pytest.raises(EtabsError, match="nu formează o singură grindă continuă"):
        lant_din_bare(ml, [bare[0], transversala])


def test_lant_manual_respinge_bare_care_nu_sunt_grinzi():
    ml, _, _ = trei_deschideri()
    with pytest.raises(EtabsError, match="Nu sunt grinzi"):
        lant_din_bare(ml, ["1"])  # stâlp


def test_o_singura_bara_e_un_lant_cu_o_deschidere():
    ml, bare, _ = trei_deschideri()
    assert len(lant_din_bare(ml, [bare[1]]).spans) == 1


# ---------------------------------------------------------------- eforturi pe deschidere


def test_randurile_unei_bare_inversate_se_intorc_in_sensul_lantului():
    r = [RandEfort(0.0, "C", "Max", 10.0, 100.0, "e1", 0.0), RandEfort(4.0, "C", "Max", -20.0, 50.0, "e1", 4.0)]
    direct = in_deschidere(r, ChainMember("b", "S", False, 6.0, 10.0), s0=5.0)
    assert [x.statie for x in direct] == [1.0, 5.0] and [x.V2 for x in direct] == [10.0, -20.0]
    invers = in_deschidere(r, ChainMember("b", "S", True, 6.0, 10.0), s0=5.0)
    assert [x.statie for x in invers] == [5.0, 1.0]
    assert [x.V2 for x in invers] == [-10.0, 20.0] and [x.M3 for x in invers] == [100.0, 50.0]


def _grinda_E8(inversata: bool):
    b = Builder()
    b.column(0, 0)
    b.column(4.95, 0)
    capete = ((0, 0, 3), (4.95, 0, 3))
    nume = b.beam(*(reversed(capete) if inversata else capete))
    ml = ModelLanturi(b.finish())
    return ml, ml and build_chains(ml.model)[0], SapSimulat(Model(nume=nume))


def test_deschiderea_reproduce_citirea_grinzii_E8():
    ml, lant, sap = _grinda_E8(inversata=False)
    d = citeste_deschidere(sap, ml, lant, 1)
    e = d.eforturi
    assert (e.M_max_0, e.M_min_0, e.V_G_0) == (321.44, -568.27, -100.51)
    assert (e.M_max_L, e.M_min_L, e.V_G_L) == (462.50, -421.88, 33.34)
    assert e.M_max_camp == 150.0 and d.L == pytest.approx(4.95)
    assert (d.b, d.h) == (pytest.approx(400), pytest.approx(650))
    assert sap.unitati == 3  # restaurate
    # detecția dă zonă rigidă 0.30 m (stâlp C40x60), ETABS simulat 0 → semnalat
    assert any("Zona rigidă la începutul" in a for a in d.avertizari)


def test_bara_inversata_isi_schimba_capetele_si_semnul_lui_V():
    ml, lant, sap = _grinda_E8(inversata=True)
    assert lant.members[0].reversed
    e = citeste_deschidere(sap, ml, lant, 1).eforturi
    assert (e.M_max_0, e.M_min_0, e.V_G_0) == (462.50, -421.88, -33.34)
    assert (e.M_max_L, e.M_min_L, e.V_G_L) == (321.44, -568.27, 100.51)


def test_deschidere_inexistenta():
    ml, lant, sap = _grinda_E8(inversata=False)
    with pytest.raises(EtabsError, match="deschiderea 7"):
        citeste_deschidere(sap, ml, lant, 7)


# ---------------------------------------------------------------- panou și schiță


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_panou_selectie_manuala_si_automata(app):
    from beam_calculator.gui.panou_lant import PanouLant
    ml, bare, transversala = trei_deschideri()
    p = PanouLant()
    p.seteaza_model(ml, "S1")
    assert set(p.scena.bare) == {*bare, transversala}

    p.clic_bara(bare[0])
    p.clic_bara(bare[1])
    assert p.lant is not None and len(p.lant.spans) == 2 and p.tabel.rowCount() == 2
    p.clic_bara(transversala)  # forțat: lanțul se compune, motivul e afișat ca avertizare
    assert p.lant is not None and p.lant.forced and "nu formează" in p.lbl_info.text()
    p.clic_bara(transversala)  # al doilea clic o scoate
    assert p.lant is not None and not p.lant.forced

    p.rb_auto.setChecked(True)
    p.clic_bara(bare[2])
    assert p.lant.id == "+".join(bare) and p.tabel.rowCount() == 3
    deschise = []
    p.deschide_lant.connect(deschise.append)
    p.btn_citeste.click()
    assert [c.id for c in deschise] == [p.lant.id]

    p.rb_manual.setChecked(True)  # pornește din lanțul detectat
    assert p.selectie == bare


def test_export_schita_png_si_svg(app, tmp_path):
    from beam_calculator.gui.schita import exporta_schita
    ml, bare, _ = trei_deschideri()
    lanturi = detecteaza(ml, "S1")
    png = exporta_schita(ml, "S1", tmp_path / "s.png", lanturi, lant=lanturi[0])
    svg = exporta_schita(ml, "S1", tmp_path / "s.svg", lanturi, selectie=bare[:1])
    assert png.stat().st_size > 1000
    assert "<svg" in svg.read_text(encoding="utf-8")


# ---------------------------------------------------------------- perete între grinzi, unghi, reguli


def perete_intre_grinzi(etaje=("S1",), lungime_perete=1.80, acoperire=None):
    """Pe fiecare etaj: stâlpi la x = 0 și 14.5; grinzile B28 (0–6.35) și B48 (8.15–14.5), legate prin bara
    B47 de peste un perete de 1.80 m (6.35–8.15), ca în modelul real (B47 = „dummy40”). Aceleași etichete pe
    toate etajele, nume unice diferite."""
    from beam_calculator.etabs.continuitate.models import COLUMN, Frame

    b = Builder()
    bare = {}
    fata_dr = 6.35 + lungime_perete
    capat = fata_dr + 6.35
    for k, et in enumerate(etaje):
        z = 3.0 * (k + 1)
        for x in (0, capat):
            b.n += 1
            top, bot = b.pt(x, 0, z), b.pt(x, 0, z - 3)
            b.md.frames[str(b.n)] = Frame(str(b.n), f"C{b.n}", et, "C40x60", bot, top, (x, 0, z - 3), (x, 0, z),
                                          orientation=COLUMN)
            b.md.node_frames.setdefault(top, []).append(str(b.n))
        for et_, (x0, x1) in (("B28", (0, 6.35)), ("B47", (6.35, fata_dr)), ("B48", (fata_dr, capat))):
            n = b.beam((x0, 0, z), (x1, 0, z), story=et)
            b.md.frames[n].label = et_
            bare[et, et_] = n
        L_perete = lungime_perete if acoperire is None else acoperire
        if L_perete > 0:
            b.wall(f"W{et}", (6.35, 0, z - 3), (6.35 + L_perete, 0, z))
            b.md.walls[f"W{et}"].story = et
    return ModelLanturi(b.finish()), bare


def test_grinzile_despartite_de_un_perete_scurt_sunt_continue():
    ml, bare = perete_intre_grinzi()
    c = lant_care_contine(detecteaza(ml, "S1"), bare["S1", "B28"])
    assert ml.etichete(c) == ["B28", "B47", "B48"]
    assert [round(d.length, 2) for d in c.spans] == [6.35, 6.35]  # porțiunea de peste perete nu e deschidere
    assert [d.members for d in c.spans] == [[bare["S1", "B28"]], [bare["S1", "B48"]]]
    assert any("traverseaza un perete de 1.80 m" in w for w in c.warnings)
    # manual: B28 + B48, bara de peste perete se adaugă singură
    m = lant_din_bare(ml, [bare["S1", "B48"], bare["S1", "B28"]])
    assert m.id == c.id


def test_peretele_mai_lung_decat_limita_desparte_grinzile():
    ml, bare = perete_intre_grinzi()
    ml.schimba_perete_max(1.80)
    assert len(lant_care_contine(detecteaza(ml, "S1"), bare["S1", "B28"]).spans) == 2
    ml.schimba_perete_max(1.79)
    assert lant_care_contine(detecteaza(ml, "S1"), bare["S1", "B28"]).id == bare["S1", "B28"]
    with pytest.raises(EtabsError, match="perete de 1.80 m, mai lung decât limita de 1.79 m"):
        lant_din_bare(ml, [bare["S1", "B28"], bare["S1", "B48"]])


def test_pragul_poate_fi_mai_mic_decat_lungimea_standard_a_unui_perete():
    ml, bare = perete_intre_grinzi(lungime_perete=0.60)
    ml.schimba_perete_max(0.50)
    c = lant_care_contine(detecteaza(ml, "S1"), bare["S1", "B28"])
    assert c.id == bare["S1", "B28"]


@pytest.mark.parametrize("acoperire, mesaj", [(0, "fără perete"), (1.2, "nu este acoperită integral")])
def test_dummy_ignorat_fara_acoperire_integrala_separa_lantul(acoperire, mesaj):
    ml, bare = perete_intre_grinzi(lungime_perete=2.0, acoperire=acoperire)
    a, punte, b = [bare["S1", n] for n in ("B28", "B47", "B48")]
    ml.ignorate = []
    assert len(detecteaza(ml, "S1")) == 1
    ml.ignorate.append("B47")
    assert [ml.etichete(c) for c in detecteaza(ml, "S1")] == [["B28"], ["B48"]]
    with pytest.raises(EtabsError, match=mesaj):
        lant_din_bare(ml, [a, punte, b])
    c = lant_din_bare(ml, [a, b], fortat=True)
    assert [d.grup_continuu for d in c.spans] == [0, 1]
    assert all(punte not in r.elements for r in c.supports)
    if not acoperire:
        assert all(r.kind in ("column", "free") for r in c.supports)


@pytest.mark.parametrize("lungime, n", [(0.99, 1), (1.0, 2)])
def test_modul_strict_trece_doar_peste_pereti_sub_un_metru(lungime, n):
    from beam_calculator.etabs.lanturi import toleranta

    ml, _ = perete_intre_grinzi(lungime_perete=lungime)
    ml.ignorate = ["B47"]
    ml.toleranta = toleranta(1.0, doar_stalpi_pereti=True)
    assert len(detecteaza(ml, "S1")) == n


def test_modul_strict_separa_continuitatea_la_reazemul_pe_grinda():
    from beam_calculator.etabs.lanturi import toleranta

    b = Builder()
    b.column(0, 0)
    b.column(10, 0)
    st = b.beam((0, 0, 3), (5, 0, 3))
    dr = b.beam((5, 0, 3), (10, 0, 3))
    b.beam((5, -4, 3), (5, 0, 3))
    b.beam((5, 0, 3), (5, 4, 3))
    ml = ModelLanturi(b.finish())
    assert lant_care_contine(detecteaza(ml), st) is lant_care_contine(detecteaza(ml), dr)
    ml.toleranta = toleranta(1, doar_stalpi_pereti=True)
    a = lant_care_contine(detecteaza(ml), st)
    c = lant_care_contine(detecteaza(ml), dr)
    assert a is not c
    assert (a.supports[-1].kind, c.supports[0].kind) == ("beam", "beam")

def _doua_bare_cu_unghi(grade: float):
    b = Builder()
    a = math.radians(grade)
    capat = (round(5 * math.cos(a), 6), round(5 * math.sin(a), 6))
    n1 = b.beam((-5, 0, 3), (0, 0, 3))
    n2 = b.beam((0, 0, 3), (*capat, 3))
    b.column(-5, 0)
    b.column(*capat)
    return ModelLanturi(b.finish()), [n1, n2]


@pytest.mark.parametrize("grade, continua", [(30, True), (44, True), (46, False), (90, False)])
def test_unghiul_de_legatura_maxim_45_de_grade(grade, continua):
    ml, bare = _doua_bare_cu_unghi(grade)
    assert (len(lant_care_contine(detecteaza(ml), bare[0]).members) == 2) is continua
    if continua:
        assert len(lant_din_bare(ml, bare).members) == 2
    else:
        with pytest.raises(EtabsError, match="±45°"):
            lant_din_bare(ml, bare)


def test_regula_pe_etichete_se_aplica_pe_toate_etajele():
    ml, bare = perete_intre_grinzi(("E1", "E2", "E3"))
    del ml.model.frames[bare["E3", "B48"]]  # pe E3 lipsește B48
    ml.model.beam_names.remove(bare["E3", "B48"])
    assert etaje_regula(ml, ["B28", "B48"]) == ["E2", "E1"]  # de sus în jos; pe E3 lipsește o etichetă
    lanturi, din_reguli = lanturi_etaj(ml, "E2", [("B28", "B48")])
    assert din_reguli == {lanturi[0].id}
    assert ml.etichete(lanturi[0]) == ["B28", "B47", "B48"]
    assert lant_din_etichete(ml, ["B28", "B48"], "E3") is None


def test_panoul_pastreaza_lantul_la_schimbarea_etajului_si_salveaza_regula(app):
    from beam_calculator.gui.panou_lant import PanouLant
    ml, bare = perete_intre_grinzi(("E1", "E2"))
    p = PanouLant()
    salvate = []
    p.reguli_schimbate.connect(salvate.append)
    p.seteaza_model(ml, "E1")
    assert set(p.scene) == {"E1", "E2"} and [p.cb_etaj.itemText(k) for k in range(2)] == ["E2", "E1"]
    assert p.etaj == "E1"
    p.clic_bara(bare["E1", "B28"])
    p.clic_bara(bare["E1", "B48"])
    assert p.lant is not None and len(p.lant.spans) == 2
    assert p.btn_regula.isEnabled()
    p.btn_regula.click()
    assert salvate == [[["B28", "B48"]]]
    assert p.regula_curenta() == ("B28", "B48") and p.btn_sterge_regula.isEnabled()
    scena_E1 = p.scena
    p.cb_etaj.setCurrentText("E2")  # aceleași etichete pe E2: același lanț, cu barele de pe E2
    assert p.scena is p.scene["E2"] and p.scena is not scena_E1
    assert p.lant is not None
    assert {m.frame for m in p.lant.members} == {bare["E2", k] for k in ("B28", "B47", "B48")}
    p.btn_sterge_regula.click()
    assert salvate[-1] == [] and p.regula_curenta() is None


def test_clic_langa_grinda_o_alege(app):
    from beam_calculator.gui.schita import ScenaEtaj, SchitaEtaj
    ml, bare, _ = trei_deschideri()
    v = SchitaEtaj()
    v.resize(800, 400)
    v.afiseaza(ScenaEtaj(ml, "S1"))
    langa = v.mapFromScene(2.5, -0.02)  # 2 cm lângă axa primei grinzi
    assert v.bara_la(langa).nume == bare[0]
    assert v.bara_la(v.mapFromScene(2.5, -3.0)) is None
    assert v.dragMode() == v.DragMode.NoDrag


def test_peretii_din_tabelele_de_obiecte():
    import pandas as pd
    from beam_calculator.etabs.continuitate.elements import build_walls
    tabele = {
        "Area Assignments - Section Properties": pd.DataFrame(
            [{"Story": "P", "Label": "W1", "UniqueName": 10.0, "SectProp": "P30", "PropType": "Wall"},
             {"Story": "P", "Label": "F1", "UniqueName": 11.0, "SectProp": "S20", "PropType": "Slab"}]),
        "Area Section Property Definitions - Summary": pd.DataFrame([{"Name": "P30", "TotalThick": 0.3}]),
        "Wall Object Connectivity": pd.DataFrame(
            [{"UniqueName": 10.0, "Story": "P", "UniquePt1": 1.0, "UniquePt2": 2.0, "UniquePt3": 3.0,
              "UniquePt4": 4.0}]),
        "Point Object Connectivity": pd.DataFrame(
            [{"UniqueName": float(n), "X": x, "Y": 2.0, "Z": z}
             for n, x, z in ((1, 6.35, 0.0), (2, 8.15, 0.0), (3, 8.15, 3.0), (4, 6.35, 3.0))]),
    }
    walls = build_walls(lambda k: tabele.get(k, pd.DataFrame()), {})
    assert list(walls) == ["10"]
    w = walls["10"]
    assert w.thickness == 0.3 and w.label == "W1" and w.point_names == ["1", "2", "3", "4"]
    xs = sorted(p[0] for p in w.points)
    assert xs[0] == pytest.approx(6.35) and xs[-1] == pytest.approx(8.15) and (w.zmin, w.zmax) == (0.0, 3.0)


# ---------------------------------------------------------------- lanțuri forțate


def test_lant_fortat_peste_unghiul_maxim():
    ml, bare = _doua_bare_cu_unghi(90)
    with pytest.raises(EtabsError):
        lant_din_bare(ml, bare)
    c = lant_din_bare(ml, bare, fortat=True)
    assert c.forced and len(c.members) == 2 and len(c.spans) == 2
    assert c.warnings[0].startswith("Grindă compusă forțat") and "±45°" in c.warnings[0]
    assert [round(d.s0, 3) for d in c.spans] == [0.0, 5.0]  # cap la cap, fără gol
    assert c.length == pytest.approx(10.0)


def test_lant_fortat_peste_peretele_lung_pastreaza_golul():
    ml, bare = perete_intre_grinzi()
    ml.schimba_perete_max(1.5)
    c = lant_din_bare(ml, [bare["S1", "B28"], bare["S1", "B48"]], fortat=True)
    assert c.forced and [m.frame for m in c.members] == [bare["S1", "B28"], bare["S1", "B48"]]
    assert [round(d.s0, 2) for d in c.spans] == [0.0, 8.15] and c.length == pytest.approx(14.5)
    assert [d.grup_continuu for d in c.spans] == [0, 1]
    assert any("Gol de 1.80 m" in w for w in c.warnings)
    assert any("mai lung decât limita" in w for w in c.warnings)


def test_lant_fortat_din_bare_nelegate_si_invers_selectate():
    ml, bare, transversala = trei_deschideri()
    c = lant_din_bare(ml, [bare[2], bare[0]], fortat=True)  # lipsește bara din mijloc
    assert [m.frame for m in c.members] == [bare[0], bare[2]]
    assert [round(d.s0, 3) for d in c.spans] == [0, 11] and any("Gol de 6.00 m" in w for w in c.warnings)
    # o selecție corectă nu e marcată forțată
    assert not lant_din_bare(ml, bare, fortat=True).forced


def test_etaje_diferite_raman_eroare_si_fortat():
    ml, bare = perete_intre_grinzi(("E1", "E2"))
    with pytest.raises(EtabsError, match="etaje diferite"):
        lant_din_bare(ml, [bare["E1", "B28"], bare["E2", "B48"]], fortat=True)


def test_regula_fortata_se_aplica_pe_toate_etajele():
    ml, bare = perete_intre_grinzi(("E1", "E2"))
    ml.schimba_perete_max(1.0)
    c = lant_din_etichete(ml, ["B28", "B48"], "E2")
    assert c is not None and c.forced and len(c.spans) == 2
    assert lant_din_etichete(ml, ["B28", "B48"], "E2", fortat=False) is None
