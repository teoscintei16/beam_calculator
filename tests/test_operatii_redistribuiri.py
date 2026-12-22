"""Redistribuirile prin operații: aceleași rezultate ca funcțiile din nucleu, limite, module și anulare."""

from __future__ import annotations

import threading
from copy import deepcopy

import pytest

from beam_calculator import avertizari
from beam_calculator import redistribuire as red
from beam_calculator import redistribuire_camp as rc
from beam_calculator import redistribuire_plan as rp
from beam_calculator import redistribuire_verticala as rv
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.operatii.grinda import calculeaza_grinzi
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


def supraincarca(s, peste=1.03):
    """Prima grindă ajunge cu `peste` mai încărcată decât poate duce armarea maximă din reguli, vecinele cu 0.85."""
    g = s.proiect.grinzi[0]
    cap = rv.capacitate_maxima(g, avertizari.reguli_din(s.proiect.reguli_armare))
    f = min(rv._cap(rv._momente_efective(d.intrari, sens), c) for d, c in zip(g.deschideri, cap) for sens in rv.SENSURI)
    ef = deepcopy(g.deschideri[0].intrari["eforturi"])
    with s.modifica("Eforturi mai mari") as p:
        for x in p.grinzi:
            k = f * (peste if x is g else 0.85)
            for d in x.deschideri:
                d.intrari["eforturi"] = {c: {**v, "M_max": v["M_max"] * k, "M_min": v["M_min"] * k}
                                         for c, v in ef.items()}
            calculeaza_grinda(x)
    return g


@pytest.mark.parametrize("directie", ["plan", "verticala"])
def test_analiza_neaplicabila_nu_schimba_nimic(s, directie):
    g = s.proiect.grinzi[0]
    a = apel(s, f"analiza_{directie}", id=g.id)
    assert a["text"] and not a["necesara"] and not a["aplicabila"]
    revizie = s.revizie
    with pytest.raises(EroareAplicatie) as e:
        apel(s, f"aplica_{directie}", id=g.id)
    assert e.value.cod == "redistribuire_neaplicabila" and s.revizie == revizie


@pytest.mark.parametrize("directie", ["plan", "verticala"])
def test_aplica_rearmeaza_tot_ce_atinge_intr_un_singur_pas(s, directie):
    with s.modifica("Limite", None) as p:
        p.reguli_armare = {"redistribuire_plan_limita": 0.1, "redistribuire_verticala_limita": 0.1}
    g = supraincarca(s)
    assert apel(s, f"analiza_{directie}", id=g.id)["aplicabila"]
    propus = apel(s, "desen", id=g.id, directie=directie, sursa="analiza")
    inainte = deepcopy(s.proiect)
    r = apel(s, f"aplica_{directie}", id=g.id)
    participa = {x["id"] for x in propus["grinzi"] if x["cedat"] or x["preluat"]}
    assert r["ok"] and {x["id"] for x in r["grinzi"]} == participa
    copie = deepcopy(s.proiect)  # rezultatele sunt cele ale unui calcul nou, cu factorii și armarea de acum
    calculeaza_grinzi(copie, copie.grinzi)
    assert [d.rezultat for x in copie.grinzi for d in x.deschideri] == [
        d.rezultat for x in s.proiect.grinzi for d in x.deschideri]
    aplicat = apel(s, "desen", id=g.id, directie=directie, sursa="proiect")
    assert aplicat["mutat"] == pytest.approx(propus["mutat"], abs=0.1) and aplicat["mutat"] > 0
    s.anuleaza()
    assert s.proiect == inainte
    assert apel(s, "desen", id=g.id, directie=directie, sursa="proiect")["mutat"] == 0


def test_desenul_si_textul_folosesc_aceeasi_analiza(s, monkeypatch):
    g, apeluri, analizeaza = s.proiect.grinzi[0], [], rv.analizeaza
    monkeypatch.setattr(rv, "analizeaza", lambda *a, **k: apeluri.append(1) or analizeaza(*a, **k))
    apel(s, "analiza_verticala", id=g.id)
    d = apel(s, "desen", id=g.id, directie="verticala", sursa="analiza", loc={"latime": 300, "inaltime": 200})
    assert len(apeluri) == 1 and d["grinzi"][d["aleasa"]]["id"] == g.id
    supraincarca(s)  # alt conținut: analiza veche nu mai e bună
    d = apel(s, "desen", id=g.id, directie="verticala", sursa="analiza")
    assert len(apeluri) == 2 and [x["etaj"] for x in d["grinzi"]] == ["E3", "E2"]
    s.setari.seteaza_modul("redistribuire_verticala", False)
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "desen", id=g.id, directie="verticala", sursa="analiza")
    assert e.value.cod == "modul_oprit"
    assert apel(s, "desen", id=g.id, directie="verticala", sursa="proiect")["mutat"] == 0


def test_automat_se_opreste_intre_cautari(s, monkeypatch):
    g = supraincarca(s, 1.3)
    final, primite, ajuns = threading.Event(), [], []

    def abonat(nume, d):
        if nume == "lucrare" and d["stare"] != "ruleaza":
            primite.append(d)
            final.set()

    def camp(*a, **k):  # prima etapă de după armarea obișnuită: aici se cere oprirea
        s.lucrari.opreste(id_lucrare)
        ajuns.append("camp")
        return None, []

    s.evenimente.aboneaza(abonat)
    monkeypatch.setattr(rc, "necesar", camp)
    monkeypatch.setattr(rp, "analizeaza", lambda *a, **k: ajuns.append("plan"))
    inainte = deepcopy(s.proiect)
    with s.lacat:  # lucrarea așteaptă lacătul sesiunii până când îi știm id-ul
        id_lucrare = apel(s, "automat", id=g.id)["id"]
    assert final.wait(180)
    assert primite[0]["stare"] == "anulata" and ajuns == ["camp"]
    assert s.proiect == inainte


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
