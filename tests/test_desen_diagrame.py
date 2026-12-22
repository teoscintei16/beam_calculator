"""Diagramele de eforturi: valorile din calcul, capacitatea pe zonele barelor, stările, cursorul și exportul."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from beam_calculator.cli import calculeaza_grinda
from beam_calculator.desen import ca_svg, deschidere, eforturi, pentru_ecran
from beam_calculator.desen.curbe import cu_capacitatea, infasuratoare, peste, valoare, zone_taiere
from beam_calculator.desen.ecran import marime_minima
from beam_calculator.desen.elevatie import Elevatie
from beam_calculator.desen.primitive import cutie
from beam_calculator.proiect import GrindaProiect, deschideri_manuale

STATII = [[0, 50, -100], [0.25, 60, -20], [0.5, 90, 5], [0.8, 70, -10], [1, 40, -80]]


@pytest.fixture
def g():
    """Două deschideri de 6 m (lumina 5.6 m), b × h = 300 × 500."""
    g = GrindaProiect(titlu="Probă", etaj="E1", deschideri=deschideri_manuale(2, 6.0))
    for d in g.deschideri:
        d.intrari["eforturi"] = {"I": {"M_max": 60.0, "M_min": -90.0, "V_G": -50.0},
                                 "camp": {"M_max": 80.0, "M_min": 0.0, "V_G": 0.0},
                                 "J": {"M_max": 60.0, "M_min": -90.0, "V_G": 50.0}}
    calculeaza_grinda(g)
    return g


def din_etabs(d):
    d.etabs = {"infasuratoare_M": STATII}
    d.intrari["statii"] = {"I": 0.2, "camp": 3.0, "J": 5.8}


def dupa_id(desen):
    return {e["id"]: e for e in desen["elemente"]}


def serie(desen, i, unitate, grup, nume):
    (d,) = [x for x in desen["diagrame"] if x["deschidere"] == i and x["unitate"] == unitate]
    return [s["puncte"] for s in d["serii"] if (s["grup"], s["nume"]) == (grup, nume)]


def la(curba, x):
    return next(p for p in curba if p[0] == x)


def test_valorile_din_calcul_ies_exact_cu_forma_din_etabs(g):
    d = g.deschideri[0]
    din_etabs(d)
    curba, aproximata = infasuratoare(d)
    assert not aproximata
    assert la(curba, 0)[1:] == (60, -90) and la(curba, 1)[1:] == (60, -90)
    assert la(curba, 0.5)[1:] == pytest.approx((80, 0))
    assert la(curba, 0.25)[1] == pytest.approx(60 + (10 - 10) / 2)  # corecția: +10 la capăt, −10 în câmp
    assert la(curba, 0.25)[2] == pytest.approx(-20 + (10 - 5) / 2)


def test_redistribuirea_in_camp_muta_curba_si_o_pastreaza_pe_cea_veche(g):
    d = g.deschideri[0]
    din_etabs(d)
    assert not [i for i in dupa_id(eforturi(g)) if i.startswith("inainte")]
    d.intrari["redistribuire_camp"] = {"I": 0.10, "J": 0.0, "suprarezistenta": 1.0}
    calculeaza_grinda(g)
    dupa, inainte = infasuratoare(d)[0], infasuratoare(d, cu_camp=False)[0]
    assert (la(inainte, 0)[2], la(dupa, 0)[2]) == pytest.approx((-90, -81))
    assert la(dupa, 0.5)[1] - la(inainte, 0.5)[1] == pytest.approx(0.10 * 90 / 2)
    e = dupa_id(eforturi(g))
    assert e["inainte-0-sus"]["punctat"] and not e["moment-0-sus"]["punctat"]
    assert "inainte-1-sus" not in e


def test_fara_statii_parabola_trece_prin_cele_trei_valori(g):
    d = g.deschideri[0]
    d.intrari["eforturi"]["I"]["M_max"] = 250.0
    curba, aproximata = infasuratoare(d)
    assert aproximata and "aproximată" in eforturi(g)["nota"]
    assert [la(curba, x)[1] for x in (0, 0.5, 1)] == pytest.approx([250, 80, 60])
    assert min(p[1] for p in curba) == 60  # nu coboară sub valorile din calcul


def test_o_infasuratoare_incompleta_nu_se_foloseste(g):
    g.deschideri[0].etabs = {"infasuratoare_M": [[0, 1, 1], [0.7, 2, 2]]}
    assert infasuratoare(g.deschideri[0])[1]


def test_diagrama_sta_exact_sub_bare(g):
    desen = eforturi(g)
    e = dupa_id(desen)
    for i in (0, 1):
        (x1, _), _, (x2, _), _ = e[f"beton-{i}"]["puncte"]
        for id_ in (f"moment-{i}-sus", f"umplere-{i}-V", f"capacitate-{i}-jos"):
            xs = [x for x, _ in e[id_]["puncte"]]
            assert (min(xs), max(xs)) == (x1, x2)
        capat_bara = max(x for l in e[f"bara-{i}-st-1"]["linii"] for x, _ in l)
        assert max(x for x, _ in e[f"capacitate-{i}-st"]["puncte"]) == pytest.approx(capat_bara, abs=0.02)


def test_capacitatea_si_momentele_au_aceeasi_scara(g):
    desen = eforturi(g, 0)
    e = dupa_id(desen)
    axa, r = e["axa-M-0"]["puncte"][0][1], g.deschideri[0].rezultat["sectiuni"]
    pe_kNm = {(e["capacitate-0-jos"]["puncte"][1][1] - axa) / r["jos"]["M_Rd"],
              (axa - e["capacitate-0-st"]["puncte"][1][1]) / r["st"]["M_Rd"],
              (axa - e["moment-0-sus"]["puncte"][0][1]) / r["st"]["M_Ed"]}
    assert max(pe_kNm) == pytest.approx(min(pe_kNm), rel=1e-3) and min(pe_kNm) > 0


def test_depasirea_are_starea_din_calcul(g):
    assert not [i for i in dupa_id(eforturi(g)) if i.startswith("depasire")]
    r = g.deschideri[0].rezultat["sectiuni"]["st"]
    r["M_Rd"] = 45.0
    e = dupa_id(eforturi(g))["depasire-0-st"]
    assert (e["stare"], e["plin"]) == ("nu", True)
    r["redistribuire"] = {"ok": True, "rol": "cedeaza", "deficit": 45.0, "cu": "D2", "raport_final": 1.0}
    assert dupa_id(eforturi(g))["depasire-0-st"]["stare"] == "redistribuire"


def test_varful_de_langa_reazem_se_explica(g):
    """Ultima stație ETABS poate cădea în perete, iar vârful la fața lui: hașura apare, raportul rămâne verificat."""
    d = g.deschideri[0]
    din_etabs(d)
    assert "lângă reazem" not in eforturi(g)["nota"]
    varf = [0.03, 0.0, -1.5 * d.rezultat["sectiuni"]["st"]["M_Rd"]]
    d.etabs = {"infasuratoare_M": [STATII[0], varf, *STATII[1:]]}
    desen = eforturi(g)
    assert dupa_id(desen)["depasire-0-st"]["stare"] == "nu" and "lângă reazem" in desen["nota"]
    d.rezultat["sectiuni"]["st"]["ok"] = False
    assert "lângă reazem" not in eforturi(g)["nota"]


def test_peste_prinde_traversarea():
    assert peste([(0, 10), (1, 0)], 4) == [(0, 10), (pytest.approx(0.6), 4)]
    assert peste([(0, 1), (1, 2)], 4) == []


def test_forta_taietoare_e_cea_din_calcul(g):
    d = g.deschideri[0]
    d.intrari["diagrama_V_G"] = [[0, 50], [0.5, 0], [1, 50]]
    d.intrari["surse"] = {f"{c}.V_G": "ETABS" for c in ("I", "camp", "J")}
    calculeaza_grinda(g)
    zone, _ = zone_taiere(d, g.materiale)
    assert {z["nume"]: (z["V_etr"], z["V_Rd_s"]) for z in zone} == {
        k: (v["V_etr"], v["V_Rd_s"]) for k, v in d.rezultat["etrieri_zone"].items()}
    assert (zone[0]["x1"], zone[-1]["x2"]) == (0, 1) and all(a["x2"] == b["x1"] for a, b in zip(zone, zone[1:]))
    desen = eforturi(g)
    (V_Ed,), (V_G,) = serie(desen, 0, "kN", "", "V_Ed"), serie(desen, 0, "kN", "", "V_G")
    assert V_G[0][1] == 50 and V_Ed[0][1] == pytest.approx(d.rezultat["etrieri_zone"]["st"]["V_etr"], abs=0.01)
    assert not serie(desen, 1, "kN", "", "V_G")  # deschiderea fără stații: nimic inventat
    assert "V_G pe lungime lipsește" in desen["nota"]


def test_cu_capacitatea_adauga_partea_fiecarei_zone():
    zone = [{"x1": 0, "x2": 0.4, "V_M": 10}, {"x1": 0.4, "x2": 1, "V_M": 20}]
    assert cu_capacitatea([(0, 100), (1, 0)], zone) == [(0, 110), (0.4, 70), (0.4, 80), (1, 20)]
    assert cu_capacitatea([], zone) == []


def test_valoare_intre_puncte():
    assert [valoare([(0, 0), (1, 10), (1, 20), (2, 20)], x) for x in (0.5, 1, 1.5, 9)] == [5, 10, 20, 20]


def test_cursorul_citeste_valorile_reale(g):
    desen = eforturi(g)
    r = g.deschideri[0].rezultat["sectiuni"]
    (M,) = serie(desen, 0, "kNm", "sus", "M_Ed")
    assert M[0][1] == 90 and min(v for _, v in M) == 0
    assert [p[0][1] for p in serie(desen, 0, "kNm", "sus", "M_Rd")] == pytest.approx(
        [r["st"]["M_Rd"], r["dr"]["M_Rd"]], abs=0.01)


def test_curbele_raman_aceleasi_elemente_cand_se_schimba_barele(g):
    """Interfața le animă numai cu același id și tot atâtea puncte; o schimbare mică mută numai capacitatea."""
    inainte = dupa_id(eforturi(g))
    g.deschideri[0].intrari["armare"]["jos"][0] += 1
    calculeaza_grinda(g)
    dupa = dupa_id(eforturi(g))
    curbe = [i for i, e in inainte.items() if e["tip"] == "curba"]
    assert {i: len(inainte[i]["puncte"]) for i in curbe} == {i: len(dupa[i]["puncte"]) for i in curbe}
    g.deschideri[0].rezultat["sectiuni"]["jos"]["M_Rd"] *= 0.99
    apoi = dupa_id(eforturi(g))
    assert dupa["moment-0-jos"]["puncte"] == apoi["moment-0-jos"]["puncte"]
    assert dupa["capacitate-0-jos"]["puncte"] != apoi["capacitate-0-jos"]["puncte"]


def test_o_grinda_necalculata_arata_numai_momentele(g):
    for d in g.deschideri:
        d.rezultat = None
    e = dupa_id(eforturi(g))
    assert "moment-0-sus" in e and not [i for i in e if i.startswith(("capacitate", "raport", "depasire"))]


def test_o_singura_deschidere_si_grinda_fara_deschideri(g):
    desen = eforturi(g, 1, titlu=False)
    assert {d["deschidere"] for d in desen["diagrame"]} == {1} and "titlu" not in dupa_id(desen)
    assert eforturi(GrindaProiect(titlu="Goală", etaj="", deschideri=[]))["diagrame"] == []
    assert deschidere(g, 0)["diagrame"] == []


def test_elevatia_simpla_nu_are_texte(g):
    e = Elevatie(g, "eforturi", i=1)
    e.reazeme()
    e.corp(1)
    for nod in e.noduri:
        e.reazem(nod)
    assert e.P.elemente and not [x for x in e.P.elemente if x["tip"] == "text"]
    assert {x["cheie"]["deschidere"] for x in e.P.elemente if x["cheie"]} == {1}


@pytest.mark.parametrize("loc", [(1100, 560), (760, 520)])
def test_valorile_se_citesc_si_nu_se_suprapun(g, loc):
    for scurt in (False, True):
        if scurt:  # o deschidere foarte scurtă, lângă una lungă
            g.deschideri[1].intrari["L"] = 1.8
            calculeaza_grinda(g)
        desen = pentru_ecran(lambda k: eforturi(g, titlu=False, scara=k), *loc)
        assert marime_minima(desen, *loc) >= 11
        cutii = [(e["id"], cutie(e)) for e in desen["elemente"] if e["tip"] == "text"]
        for nr, (a, x) in enumerate(cutii):
            for b, y in cutii[nr + 1:]:
                assert not (x[0] < y[2] - 1 and y[0] < x[2] - 1 and x[1] < y[3] - 1 and y[1] < x[3] - 1), (a, b)


def test_exportul_stie_straturile_noi(g):
    g.deschideri[0].intrari["redistribuire_camp"] = {"I": 0.10, "J": 0.10, "suprarezistenta": 1.0}
    calculeaza_grinda(g)
    g.deschideri[0].rezultat["sectiuni"]["jos"]["M_Rd"] = 40.0
    svg = ca_svg(eforturi(g), {"eforturi": "#123456", "capacitate": "#654321"})
    ElementTree.fromstring(svg)
    assert 'stroke="#123456"' in svg and 'stroke="#654321"' in svg and "fill-opacity" in svg
    assert "stroke-dasharray" in svg and 'fill="url(#hasura-nu)"' in svg
    assert 'V<tspan dy="' in svg and ">Rd,s</tspan>" in svg
