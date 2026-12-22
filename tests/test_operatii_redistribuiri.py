"""Redistribuirile prin operații: aceleași rezultate ca funcțiile din nucleu, limite, module și anulare."""

from __future__ import annotations

import threading
from copy import deepcopy

import pytest

from beam_calculator import redistribuire as red
from beam_calculator import redistribuire_camp as rc
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.cli import calculeaza_grinda
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


def grinda(titlu, etaj, M, pozitie):
    g = GrindaProiect(titlu=titlu, etaj=etaj, deschideri=deschideri_manuale(2, 6.0), pozitie=pozitie)
    for d in g.deschideri:
        d.intrari["eforturi"] = {"I": {"M_max": 60.0, "M_min": -M, "V_G": -40.0},
                                 "camp": {"M_max": 80.0, "M_min": 0.0, "V_G": 0.0},
                                 "J": {"M_max": 60.0, "M_min": -M, "V_G": 40.0}}
    calculeaza_grinda(g)
    return g


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    for m in ("camp", "reazeme", "plan", "verticala"):
        s.setari.seteaza_modul(f"redistribuire_{m}", True)
    p = Proiect(etaje=["E3", "E2", "E1"], grinzi=[
        grinda("G1", "E2", 150.0, [[0, 0], [12, 0]]), grinda("G1", "E3", 60.0, [[0, 0], [12, 0]]),
        grinda("G2", "E2", 60.0, [[0, 5], [12, 5]])])
    s.inlocuieste_proiectul(p, None)
    return s


def apel(s, nume, **date):
    return registru.apeleaza(s, f"redistribuiri.{nume}", date)


def test_delta_pe_reazem_ca_in_nucleu_si_limita(s):
    g = s.proiect.grinzi[0]
    copie = deepcopy(g)
    atinse = apel(s, "camp", id=g.id, deschidere=0, fata="dr", delta=0.05)
    assert atinse == [0, 1]
    from beam_calculator.propunere import Reguli
    rc.seteaza_fata(copie, 0, "dr", 0.05, rc.Setari.din_reguli(Reguli()))
    calculeaza_grinda(copie)
    assert [d.rezultat for d in g.deschideri] == [d.rezultat for d in copie.deschideri]
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "camp", id=g.id, deschidere=0, fata="st", delta=0.5)
    assert e.value.cod == "delta"
    assert apel(s, "stare", id=g.id)["camp"]
    apel(s, "anuleaza", id=g.id, fel="camp")
    assert not apel(s, "stare", id=g.id)["camp"]


def test_sageata_intre_reazeme(s):
    g = s.proiect.grinzi[0]
    a, b = {"deschidere": 0, "sectiune": "st"}, {"deschidere": 1, "sectiune": "dr"}
    r = apel(s, "reazeme", id=g.id, cedeaza=a, preia=b)
    assert [(x["cedeaza"], x["preia"]) for x in r["reazeme"]] == [(a, b)]
    assert red.manuale(g) == [((0, "st"), (1, "dr"))]
    comun = {"deschidere": 0, "sectiune": "dr"}, {"deschidere": 1, "sectiune": "st"}
    for x, y, cod in ((a, a, "reazem"), (*comun, "reazem_comun"), (a, {"deschidere": 0, "sectiune": "jos"}, "reazem")):
        with pytest.raises(EroareAplicatie) as e:
            apel(s, "reazeme", id=g.id, cedeaza=x, preia=y)
        assert e.value.cod == cod
    assert apel(s, "reazeme", id=g.id, cedeaza=a, preia=None)["reazeme"] == []


def test_transfer_ales_intre_grinzi_si_anulare(s):
    g = s.proiect.grinzi[0]
    c = apel(s, "candidati", id=g.id, deschidere=0, fata="st")
    assert {x["tip"] for x in c["candidati"]} == {"plan", "verticala"}
    ales = max(c["candidati"], key=lambda x: x["rezerva"])
    inainte = deepcopy(s.proiect)
    r = apel(s, "transfera", id=g.id, deschidere=0, fata="st", spre=[ales["cheie"]], reducere=0.01)
    assert len(r["grinzi"]) == 2
    f = apel(s, "stare", id=g.id)
    assert f["manuala"] and f["factori"][0]["factor"] == pytest.approx(0.99, abs=1e-4)
    s.anuleaza()
    assert s.proiect == inainte
    with pytest.raises(EroareAplicatie):
        apel(s, "transfera", id=g.id, deschidere=0, fata="st", spre=["alta"], reducere=0.01)


@pytest.mark.parametrize("directie", ["plan", "verticala"])
def test_analiza_si_aplicarea(s, directie):
    g = s.proiect.grinzi[0]
    a = apel(s, f"analiza_{directie}", id=g.id)
    assert a["text"]
    if not a["aplicabila"]:
        revizie = s.revizie
        with pytest.raises(EroareAplicatie) as e:
            apel(s, f"aplica_{directie}", id=g.id)
        assert e.value.cod == "redistribuire_neaplicabila" and s.revizie == revizie


def test_modulul_oprit_refuza(s):
    g = s.proiect.grinzi[0]
    s.setari.seteaza_modul("redistribuire_camp", False)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "camp", id=g.id, deschidere=0, fata="st", delta=0.05)
    assert e.value.cod == "modul_oprit"
    s.setari.seteaza_modul("redistribuire_plan", False)
    assert {x["tip"] for x in apel(s, "candidati", id=g.id, deschidere=0, fata="st")["candidati"]} == {"verticala"}


def test_automat_lucreaza_pe_copie(s):
    g = s.proiect.grinzi[0]
    final, primite = threading.Event(), []

    def abonat(nume, d):
        if nume == "lucrare" and d["stare"] != "ruleaza":
            primite.append(d)
            final.set()

    s.evenimente.aboneaza(abonat)
    inainte = deepcopy(s.proiect)
    apel(s, "automat", id=g.id)
    assert final.wait(180)
    r = primite[0]["rezultat"]
    assert r["jurnal"]
    if r["ok"]:
        assert {x["id"] for x in r["grinzi"]} >= {g.id}
        s.anuleaza()
    assert s.proiect == inainte
