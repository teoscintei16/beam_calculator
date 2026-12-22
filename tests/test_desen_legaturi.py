"""Desenele redistribuirilor între grinzi: legăturile (cine, cui, cât), etajele, poziția în plan și stările."""

from __future__ import annotations

import json

import pytest

from beam_calculator import desen
from beam_calculator import redistribuire_plan as rp
from beam_calculator import redistribuire_verticala as rv
from beam_calculator.desen.ecran import marime_minima
from beam_calculator.desen.etichete import latime_text
from beam_calculator.desen.legaturi import texte_celula, texte_grinda
from beam_calculator.desen.primitive import cutie
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale
from beam_calculator.redistribuire_legaturi import Capat, din_analiza, din_proiect, imparte
from beam_calculator.schite_redistribuire import Celula, rand_aplicat, suma_momente

MODUL = {"plan": rp, "verticala": rv}


def grinda(titlu, etaj, M=100.0, pozitie=None):
    g = GrindaProiect(titlu=titlu, etaj=etaj, deschideri=deschideri_manuale(2, 6.0), pozitie=pozitie)
    for d in g.deschideri:
        d.intrari["eforturi"] = {"I": {"M_max": M, "M_min": -M, "V_G": -40.0},
                                 "camp": {"M_max": M, "M_min": 0.0, "V_G": 0.0},
                                 "J": {"M_max": M, "M_min": -M, "V_G": 40.0}}
    return g


@pytest.fixture
def pr():
    return Proiect(etaje=["E3", "E2", "E1"], grinzi=[
        grinda("G1", "E2", pozitie=[[0, 0], [12, 0]]), grinda("G1", "E3", pozitie=[[0, 0], [12, 0]]),
        grinda("G1", "E1", pozitie=[[0, 0], [12, 0]]), grinda("G2", "E2", pozitie=[[0, 5], [12, 5]]),
        grinda("G3", "E2", pozitie=[[3, 0], [3, 8]])])


def sens(tinta, *donatori, j=0):
    """Analiza unui sens: ținta cedează 8 % din S, donatorii preiau în părți egale."""
    a = rv.AnalizaSens(j, "J", rv.Membru(tinta, 0, 200.0, 1.0, 0, 0, 0.1, dk=-0.08, j=j), deficit=16.0)
    a.donatori = [rv.Membru(x, dz, 200.0, 1.0, 2, 2, 0.1, dk=0.08 / len(donatori), j=j, sens="J") for x, dz in donatori]
    return a


def analiza(pr, directie):
    t = pr.grinzi[0]
    if directie == "plan":
        return rp.AnalizaPlan(t, rp.Setari(), [sens(t, (pr.grinzi[3], 0)), sens(t, (pr.grinzi[3], 0), j=1)], [])
    return rv.AnalizaVerticala(t, rv.Setari(), [sens(t, (pr.grinzi[1], 1), (pr.grinzi[2], -1))], [], [])


def textele(d):
    return [e["text"] for e in d["elemente"] if e["tip"] == "text"]


@pytest.mark.parametrize("directie", ["plan", "verticala"])
def test_propus_si_aplicat_arata_la_fel(pr, directie):
    an = analiza(pr, directie)
    propus = din_analiza(an, directie)
    MODUL[directie].aplica(pr, an)
    aplicat = din_proiect(pr, pr.grinzi[0], directie)
    assert propus.cedat == pytest.approx(aplicat.cedat) == pytest.approx(16.0 * (2 if directie == "plan" else 1))
    assert [t.dS for t in propus.transferuri] == pytest.approx([t.dS for t in aplicat.transferuri])
    f = getattr(desen, directie)
    a, b = f(propus), f(aplicat)
    assert a["vedere"] == b["vedere"] == directie
    assert sorted(textele(a)) == sorted(textele(b))
    json.dumps(a)


def test_verticala_etajele_de_sus_in_jos_cu_starile_scrise(pr):
    l = din_analiza(analiza(pr, "verticala"), "verticala")
    d = desen.verticala(l)
    e = {x["id"]: x for x in d["elemente"]}
    assert [r.etaj for r in l.randuri] == ["E3", "E2", "E1"] and l.tinta.etaj == "E2"
    assert e["etaj-0"]["y"] < e["etaj-1"]["y"] < e["etaj-2"]["y"]
    assert [e[f"distanta-{i}"]["text"] for i in range(3)] == ["+1 etaj", "grinda aleasă", "−1 etaj"]
    assert [(e[f"celula-{i}-0-J-0"]["text"], e[f"celula-{i}-0-J-0"]["stare"]) for i in range(3)] == [
        ("preia 8.0 kNm", "ok"), ("cedează 16.0 kNm", "nu"), ("preia 8.0 kNm", "ok")]
    assert e["celula-1-0-J-1"]["text"] == "seism × 0.920"
    sageti = [x for x in d["elemente"] if x["tip"] == "sageata"]
    assert {(x["y2"] > x["y1"], x["text"]) for x in sageti} == {(True, "8.0 kNm"), (False, "8.0 kNm")}
    assert e["etaj-2"]["cheie"] == {"rol": "grinda", "deschidere": 2, "sectiune": None}  # clic = grinda de pe rând


@pytest.mark.parametrize("scara", [1.0, 4.0])
def test_verticala_textele_nu_se_suprapun(pr, scara):
    pr.grinzi += [grinda("G1", "E4"), grinda("G1", "P")]
    pr.etaje = ["E4", "E3", "E2", "E1", "P"]
    t, sus, jos = pr.grinzi[0], pr.grinzi[1], pr.grinzi[2]
    an = rv.AnalizaVerticala(t, rv.Setari(), [
        sens(t, (pr.grinzi[-2], 2), (sus, 1), (jos, -1), (pr.grinzi[-1], -2), j=j) for j in (0, 1)], [], [])
    d = desen.verticala(din_analiza(an, "verticala"), scara)
    cutii = [cutie(e) for e in d["elemente"] if e["tip"] == "text"]
    for e in d["elemente"]:
        if e["tip"] == "sageata":  # textul e la mijlocul săgeții drepte
            b, h = latime_text(e["text"], e["marime"], True) / 2, e["marime"] / 2
            cutii.append((e["cx"] - b, e["cy"] - h, e["cx"] + b, e["cy"] + h))
    for i, a in enumerate(cutii):
        for b in cutii[i + 1:]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] - 1 and b[1] < a[3] - 1)


def test_plan_grinzile_la_pozitia_lor(pr):
    l = din_analiza(analiza(pr, "plan"), "plan")
    e = {x["id"]: x for x in desen.plan(l)["elemente"]}
    assert [r.grinda.titlu for r in l.randuri] == ["G1", "G2"]
    a, b = e["grinda-0"], e["grinda-1"]
    assert (a["x1"], a["x2"]) == (b["x1"], b["x2"]) == (0.0, 12000.0)
    assert a["y1"] - b["y1"] == 5000.0  # nordul în sus
    assert (a["stare"], b["stare"]) == ("nu", "ok")
    MODUL["plan"].aplica(pr, analiza(pr, "plan"))
    aplicat = din_proiect(pr, pr.grinzi[0], "plan")
    assert [r.grinda.titlu for r in aplicat.randuri] == ["G1", "G2"]  # G3 e perpendiculară


def test_plan_fara_pozitie_spune_de_ce(pr):
    pr.grinzi[0].pozitie = None
    d = desen.plan(din_proiect(pr, pr.grinzi[0], "plan"))
    assert "Recitește-o din ETABS" in textele(d)[0]


def test_fara_solutie_arata_deficitul_fara_sageti(pr):
    an = analiza(pr, "verticala")
    an.sensuri[0].ok = False
    l = din_analiza(an, "verticala")
    assert l.transferuri == []
    assert "deficit 16.0 kNm" in textele(desen.verticala(l))


@pytest.mark.parametrize("directie", ["plan", "verticala"])
def test_compact_se_citeste_in_panou(pr, directie):
    l = din_analiza(analiza(pr, directie), directie)
    f = getattr(desen, directie)
    mic = desen.pentru_ecran(lambda k: f(l, k, compact=True), 270, 280)
    assert marime_minima(mic, 270, 280) > max(9, marime_minima(desen.pentru_ecran(lambda k: f(l, k), 270, 280), 270, 280))
    assert {"−16.0", "+8.0" if directie == "verticala" else "+16.0"} <= set(textele(mic))
    assert not [t for t in textele(mic) if "kNm" in t or "seism" in t]
    assert len([e for e in mic["elemente"] if e["tip"] == "sageata"]) == len(l.transferuri)


def test_texte_celula():
    assert (texte_celula(Celula(0.9, -3.72, "cedeaza"), True), texte_celula(Celula(), True)) == (["−3.7"], [])
    assert texte_celula(Celula(1, 0, "cedeaza", 4.2), True) == ["lipsă 4.2"]
    assert texte_celula(Celula()) == ["neschimbat"]
    assert texte_celula(Celula(1.05, 12.34, "preia")) == ["preia 12.3 kNm", "seism × 1.050"]


def test_transferul_neglijabil_apare_neschimbat(pr):
    an = analiza(pr, "verticala")
    an.sensuri[0].donatori[1].dk = 0.0002  # 0.04 kNm
    l = din_analiza(an, "verticala")
    assert [r.celule[0]["J"].rol for r in l.randuri] == ["preia", "cedeaza", "fara"] and len(l.transferuri) == 1
    rv.aplica(pr, an)
    l = din_proiect(pr, pr.grinzi[0], "verticala")
    assert [r.celule[0]["J"].rol for r in l.randuri] == ["preia", "cedeaza", "fara"]


def test_texte_grinda_aduna_capetele():
    celule = [Celula(1.01, 0.24, "preia"), Celula(1.02, 0.41, "preia")]
    assert texte_grinda(celule) == [("preia 0.2 + 0.4 kNm", "preia")]
    assert texte_grinda([Celula(0.9, -3, "cedeaza"), Celula(1, 0, "cedeaza", 5)]) == [
        ("cedează 3.0 kNm", "cedeaza"), ("deficit 5.0 kNm, neacoperit", "cedeaza")]
    assert texte_grinda([]) == []


def test_imparte_pastreaza_sumele_si_are_putine_sageti():
    c = [Capat(i, 0, "J") for i in range(5)]
    v = [(c[0], 10.0), (c[1], -25.0), (c[2], -5.0), (c[3], 12.0), (c[4], 8.0)]
    t = imparte(v)
    assert len(t) <= 4
    for capat, x in v:
        assert sum(y.dS for y in t if y.spre == capat) - sum(y.dS for y in t if y.dela == capat) == pytest.approx(x)
    assert imparte([(c[0], 3.0)]) == []


def test_rand_aplicat_numai_felul_cerut(pr):
    rp.aplica(pr, analiza(pr, "plan"))
    g = pr.grinzi[3]
    assert suma_momente(g.deschideri[0].intrari, "J") == 200.0
    assert rand_aplicat(g, tip="plan").celule[0]["J"].dS == pytest.approx(16.0)
    assert not any(rand_aplicat(g, tip="verticala").celule)
