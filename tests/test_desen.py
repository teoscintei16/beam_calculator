"""Desenele armării ca date: geometria față de datele grinzii, cheile, etichetele fără suprapuneri, SVG-ul."""

from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree

import pytest

from beam_calculator.cli import calculeaza_grinda
from beam_calculator.desen import TEMA_TIPAR, ansamblu, ca_svg, deschidere, pentru_ecran, sectiuni
from beam_calculator.desen.ecran import marime_minima
from beam_calculator.desen.primitive import cutie, triunghi_varf
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale, seteaza_armare_fata

EXEMPLU = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


@pytest.fixture
def g():
    """Două deschideri de 6 m, b × h = 300 × 500, reazeme de 200 mm de o parte și de alta a nodului."""
    g = GrindaProiect(titlu="Probă", etaj="E1", deschideri=deschideri_manuale(2, 6.0))
    for d in g.deschideri:
        d.intrari["eforturi"] = {"I": {"M_max": 60.0, "M_min": -90.0, "V_G": -50.0},
                                 "camp": {"M_max": 80.0, "M_min": 0.0, "V_G": 0.0},
                                 "J": {"M_max": 60.0, "M_min": -90.0, "V_G": 50.0}}
    calculeaza_grinda(g)
    return g


def dupa(desen, **filtre):
    return [e for e in desen["elemente"] if all(e.get(k) == v for k, v in filtre.items())]


def tinta(desen, rol, i, sectiune=None):
    cheie = {"rol": rol, "deschidere": i, "sectiune": sectiune}
    return [e for e in desen["elemente"] if e["cheie"] == cheie]


def texte(desen):
    return [e["text"] for e in dupa(desen, tip="text")]


def test_betonul_si_cotele_au_marimile_grinzii(g):
    d = deschidere(g, 0)
    (beton,) = [e for e in dupa(d, rol="beton", tip="poligon") if e["puncte"][0][1] == 0]
    (x1, y1), _, (x2, y2), _ = beton["puncte"]
    assert (x2 - x1, y2 - y1) == (6000 - 400, 500)
    cote = {e["text"]: e["x2"] - e["x1"] for e in dupa(d, tip="cota")}
    assert cote["L = 6.000 m (ax la ax)"] == 6000
    assert cote["L₀ = 5.600 m (lumina desenată)"] == 5600


def test_barele_de_sus_intra_o_treime_din_lumina(g):
    bare = [e for e in tinta(deschidere(g, 0), "armare", 0, "st") if e["tip"] == "traseu"]
    capat = max(x for e in bare for linie in e["linii"] for x, _ in linie)
    assert capat == pytest.approx(200 + 5600 / 3, abs=0.01)


def test_etrierii_au_pasul_real(g):
    g.deschideri[0].intrari["etrieri"] = [[8, 100, 2, 200]]
    xs = sorted({l[0][0] for e in dupa(deschidere(g, 0), rol="etrier", tip="traseu") for l in e["linii"]})
    pasi = [round(b - a) for a, b in zip(xs, xs[1:])]
    assert 100 in pasi and max(pasi) == 200
    assert pasi[0] == 100 and pasi[len(pasi) // 2] == 200


def test_reazemul_comun_are_o_singura_eticheta(g):
    d = ansamblu(g)
    assert len([e for e in tinta(d, "armare", 1, "st") if e["tip"] == "text"]) == 1
    assert not [e for e in tinta(d, "armare", 0, "dr") if e["tip"] == "text"]
    g.armare_continua = False
    d = ansamblu(g)
    assert [e for e in tinta(d, "armare", 0, "dr") if e["tip"] == "text"]


def test_calaretii_apar_pe_deschiderea_lor(g):
    g.deschideri[1].rand1_comun_cu_precedenta = True
    seteaza_armare_fata(g, 1, "st", (((3, 20.0),), ((2, 16.0),)))
    seteaza_armare_fata(g, 0, "dr", (((3, 20.0),),))
    t = texte(ansamblu(g))
    assert "3Ø20 continuu" in t and "D2 +2Ø16 călăreți" in t
    assert not any(x.startswith("D1 +") for x in t)


def test_rapoartele_se_rotunjesc_in_jos(g):
    s = g.deschideri[0].rezultat["sectiuni"]["jos"]
    s.update(raport=0.9991, ok=False)
    (r,) = tinta(deschidere(g, 0, cu_sectiuni=False), "raport", 0, "jos")
    assert "0.99" in r["text"] and r["stare"] == "nu"
    assert r["numar"]["valoare"] == 0.9991


def test_zonele_acopera_fiecare_sectiune(g):
    for d, deschideri in ((ansamblu(g), (0, 1)), (deschidere(g, 1), (1,))):
        chei = {(z["deschidere"], z["sectiune"]) for z in d["zone"]}
        assert chei == {(i, k) for i in deschideri for k in ("st", "jos", "dr")}


def test_sectiunile_au_toate_barele(g):
    d = sectiuni(g, 0)
    assert len(dupa(d, tip="cerc")) == (4 + 3) + 3 + (4 + 3)  # 1-1: sus + jos, 2-2: jos, 3-3: sus + jos


def test_delta_si_factorii_apar_ca_redistribuiri(g):
    x = g.deschideri[0].intrari
    x["redistribuire_camp"] = {"I": 0.1, "J": 0.0, "suprarezistenta": 1.0, "sursa": "manual"}
    x["redistribuire_verticala"] = [{"grup": "g", "sens": "J", "dk": -0.05, "rol": "cedeaza", "tip": "plan"}]
    d = deschidere(g, 0)
    assert [e["text"] for e in tinta(d, "delta", 0, "st")] == ["δ = 10%"]
    assert [e["text"] for e in tinta(d, "factor", 0, "dr")] == ["seism × 0.950"]


def test_desenul_e_json_cu_id_unice_si_in_limite(g):
    for g_ in (g, *Proiect.incarca(EXEMPLU).grinzi):
        for d in (ansamblu(g_), *(deschidere(g_, i) for i in range(len(g_.deschideri)))):
            assert json.loads(json.dumps(d, allow_nan=False))["elemente"]
            ids = [e["id"] for e in d["elemente"]]
            assert len(ids) == len(set(ids))
            l = d["limite"]
            for e in d["elemente"]:
                x1, y1, x2, y2 = cutie(e)
                assert l["x"] <= x1 and x2 <= l["x"] + l["latime"] and l["y"] <= y1 and y2 <= l["y"] + l["inaltime"]


def test_etichetele_nu_se_suprapun(g):
    for g_ in (g, *Proiect.incarca(EXEMPLU).grinzi):
        calculeaza_grinda(g_)
        for d in (ansamblu(g_), *(deschidere(g_, i) for i in range(len(g_.deschideri)))):
            for a, b in combinations(dupa(d, tip="text"), 2):
                (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = cutie(a), cutie(b)
                comun = min(ax2, bx2) - max(ax1, bx1) > 1 and min(ay2, by2) - max(ay1, by1) > 1
                assert not comun, (a["text"], b["text"])


def test_textele_unei_deschideri_scurte_ocolesc_reazemele():
    """Ca B277 + B276 + B271 de la E3: 3.40, 8.65 și 2.15 m, cu stâlpi de 1.2 m între ele."""
    g = GrindaProiect(titlu="Scurtă", etaj="E3", deschideri=deschideri_manuale(3, 3.4))
    for d, L in zip(g.deschideri, (3.4, 8.65, 2.15)):
        d.intrari["L"] = L
        d.intrari["eforturi"] = {"I": {"M_max": 280.0, "M_min": -430.0, "V_G": -109.0},
                                 "camp": {"M_max": 283.0, "M_min": -160.0, "V_G": -44.0},
                                 "J": {"M_max": 290.0, "M_min": -240.0, "V_G": -36.0}}
        d.intrari["armare_detaliu"] = {k: [[[4, 22.0], [2, 16.0]], [[3, 20.0]]] for k in ("st", "jos", "dr")}
        d.reazem_st = d.reazem_dr = {"tip": "stâlp", "zona": 0.4, "dincolo": 0.4}
    calculeaza_grinda(g)
    vederi = [lambda k: ansamblu(g, scara=k), lambda k: ansamblu(g, titlu=False, scara=k),
              *(lambda k, i=i: deschidere(g, i, titlu=False, scara=k) for i in range(3))]
    for fa in vederi:
        for d in (fa(None), pentru_ecran(fa, 1040, 560)):
            texte_ = [(e["text"], cutie(e)) for e in dupa(d, tip="text") if e["text"] != "|"]
            restul = [(e["id"], cutie(e)) for e in d["elemente"] if e["strat"] == "reazem" or e["tip"] == "cota"]
            for nr, (a, x) in enumerate(texte_):
                for b, y in texte_[nr + 1:] + restul:
                    assert not (x[0] < y[2] - 1 and y[0] < x[2] - 1 and x[1] < y[3] - 1 and y[1] < x[3] - 1), (a, b)


def test_animatia_porneste_de_la_beton_la_cote(g):
    d = ansamblu(g)
    ordine = {rol: min(e["ordine"] for e in dupa(d, rol=rol)) for rol in ("beton", "bara", "etrier", "raport")}
    assert ordine["beton"] < ordine["bara"] < ordine["etrier"] < ordine["raport"]


def test_svg_valid_cu_tema_si_straturi(g):
    d = ansamblu(g)
    radacina = ElementTree.fromstring(ca_svg(d, latime=1000))
    assert radacina.get("width") == "1000"
    assert TEMA_TIPAR["armare"] in ca_svg(d) and TEMA_TIPAR["etrieri"] in ca_svg(d)
    assert TEMA_TIPAR["etrieri"] not in ca_svg(d, straturi=("beton", "armare"))
    assert "#123456" in ca_svg(d, {"armare": "#123456"})


def test_desenul_nu_are_culori(g):
    assert not re.search(r"#[0-9a-fA-F]{6}", json.dumps(ansamblu(g)))


def test_grinda_fara_deschideri():
    assert texte(ansamblu(GrindaProiect(titlu="Goală"))) == ["Grinda nu are deschideri."]


@pytest.mark.parametrize(("latime", "inaltime"), [(888, 612), (1300, 760)])
def test_textele_se_citesc_la_incadrare(g, latime, inaltime):
    """Pe un ecran obișnuit, etichetele au cel puțin ~12 px și nu se suprapun."""
    vederi = [lambda k: ansamblu(g, titlu=False, scara=k)]
    vederi += [lambda k, i=i: deschidere(g, i, titlu=False, scara=k) for i in range(len(g.deschideri))]
    for fa in vederi:
        d = pentru_ecran(fa, latime, inaltime)
        assert marime_minima(d, latime, inaltime) >= 11.5
        c = [cutie(e) for e in d["elemente"] if e["tip"] == "text" and e["cheie"]]
        for i, x in enumerate(c):
            assert not any(x[0] < y[2] - 5 and y[0] < x[2] - 5 and x[1] < y[3] - 5 and y[1] < x[3] - 5 for y in c[i + 1:])


def test_indicii_din_svg(g):
    t = ca_svg(ansamblu(g))
    assert "M_Rd" not in t.split("</title>")[1] and ">Rd</tspan>" in t
    assert 'xml:space="preserve"' in t  # altfel unele programe pierd spațiul de după indice


def test_etrierii_pe_mai_multe_randuri(g):
    """Seturile și zonele se scriu pe rânduri separate, toate cu aceeași cheie, fără suprapuneri."""
    g.deschideri[0].intrari["etrieri"] = [[10.0, 100.0, 2, 150.0], [8.0, 100.0, 2, 150.0]]
    g.deschideri[1].intrari.update(etrieri_zone={"camp": [[12.0, 100.0, 2, None]]}, lungimi_zone={"I": 0.75, "J": 0.75})
    texte = [[e for e in tinta(ansamblu(g), "etrieri", i) if e["tip"] == "text"] for i in (0, 1)]
    assert [len(t) for t in texte] == [2, 3]
    assert texte[0][1]["text"].startswith("+ ") and len({e["y"] for e in texte[1]}) == 3


def test_barele_inclinate_au_textul_lor(g):
    g.deschideri[0].intrari["inclinate"] = [2, 14.0]
    calculeaza_grinda(g)
    assert "înclinate 2Ø14 / direcție (±45°)" in texte(deschidere(g, 0))


def test_varful_sagetii_sta_pe_tangenta_de_la_capat():
    varf, a, b = triunghi_varf({"x1": 0, "y1": 0, "cx": 50, "cy": 0, "x2": 100, "y2": 0, "grosime": 5})
    assert varf == (100, 0) and a[0] == b[0] == 70 and a[1] == -b[1] != 0
