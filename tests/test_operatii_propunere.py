"""Propunerea armării prin operații: variante fără schimbarea proiectului, aplicare, „pe tot” și revizia."""

from __future__ import annotations

import json
import threading
from copy import deepcopy
from pathlib import Path

import pytest

from beam_calculator import propunere as motor
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import Proiect, configuratie

EXEMPLU = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(Proiect.incarca(EXEMPLU), None)
    return s


def apel(s, nume, **date):
    return registru.apeleaza(s, f"propunere.{nume}", date)


def lucrare(s, nume, **date):
    """Pornește lucrarea și așteaptă sfârșitul ei."""
    final, primite = threading.Event(), []

    def abonat(eveniment, d):
        if eveniment == "lucrare" and d["stare"] != "ruleaza":
            primite.append(d)
            final.set()

    renunta = s.evenimente.aboneaza(abonat)
    apel(s, nume, **date)
    assert final.wait(180)
    renunta()
    return primite[0]


def armari(g):
    return [{k: configuratie(d.intrari, k) for k in ("st", "jos", "dr")} for d in g.deschideri]


def test_variantele_nu_schimba_proiectul_si_se_aplica(s):
    g = s.proiect.grinzi[0]
    inainte, revizie = deepcopy(g), s.revizie
    d = lucrare(s, "grinda", id=g.id)
    assert d["stare"] == "gata", d["eroare"]
    r = json.loads(json.dumps(d["rezultat"], allow_nan=False))
    assert r["stare"] == "ok" and r["variante"][0]["ok"]
    assert s.proiect.grinzi[0] == inainte and s.revizie == revizie

    p = motor.propune(deepcopy(g), motor.Reguli.din_dict(s.proiect.reguli_armare))
    v = r["variante"][0]
    assert [z["propus"] for z in v["zone"]] == [p.solutie.variante[z.id].text for z in p.model.zone]
    assert all((z["acum"] != z["propus"]) == z["schimbata"] for z in v["zone"])

    apel(s, "aplica", id=g.id, varianta=0)
    asteptat = deepcopy(inainte)
    motor.aplica(asteptat, p.solutie)
    assert armari(s.grinda(g.id)) == armari(asteptat)
    assert s.grinda(g.id).deschideri[0].rezultat
    s.anuleaza()
    assert armari(s.grinda(g.id)) == armari(inainte)


def test_desenul_variantei_si_grinda_schimbata(s):
    g = s.proiect.grinzi[0]
    r = lucrare(s, "grinda", id=g.id)["rezultat"]
    d = apel(s, "desen", id=g.id, varianta=0, vedere="ansamblu")
    t = [e["text"] for e in d["elemente"] if e["tip"] == "text"]
    camp = next(z for z in r["variante"][0]["zone"] if z["fete"][0]["sectiune"] == "jos")
    assert f"jos: {camp['propus']}" in t
    acum = registru.apeleaza(s, "grinda.desen", {"id": g.id, "vedere": "eforturi"})
    propus = apel(s, "desen", id=g.id, varianta=0, vedere="eforturi")
    assert propus["vedere"] == "eforturi" and propus["elemente"] != acum["elemente"]
    registru.apeleaza(s, "grinda.seteaza_geometrie", {"id": g.id, "deschidere": 0, "valori": {"b": 455}})
    for nume, date in (("aplica", {}), ("desen", {"vedere": "ansamblu"})):
        with pytest.raises(EroareAplicatie) as e:
            apel(s, nume, id=g.id, varianta=0, **date)
        assert e.value.cod == "proiect_schimbat"


def test_fara_propunere_nu_se_aplica_nimic(s):
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "aplica", id=s.proiect.grinzi[0].id)
    assert e.value.cod == "propunere_lipsa"
    with pytest.raises(EroareAplicatie):
        apel(s, "aplica_tot")


def test_pe_tot_se_aplica_numai_pe_aceeasi_revizie(s, tmp_path):
    inainte, revizie = deepcopy(s.proiect), s.revizie
    d = lucrare(s, "tot")
    assert d["stare"] == "gata", d["eroare"]
    r = json.loads(json.dumps(d["rezultat"], allow_nan=False))
    assert r["total"] == len(s.proiect.grinzi) and r["revizie"] == revizie
    assert s.proiect == inainte
    apel(s, "aplica_tot")
    dupa = {x["id"]: x["dupa"] for x in r["grinzi"]}
    from beam_calculator.aplicatie.operatii.comune import rezumat_grinda
    assert all(rezumat_grinda(g) == dupa[g.id] for g in s.proiect.grinzi)
    s.anuleaza()
    assert s.proiect == inainte

    lucrare(s, "tot", ids=[s.proiect.grinzi[0].id])
    s.marcheaza_salvat(tmp_path / "p.grinzi")  # salvarea nu schimbă grinzile: propunerea rămâne bună
    apel(s, "aplica_tot")

    lucrare(s, "tot", ids=[s.proiect.grinzi[0].id])
    registru.apeleaza(s, "grinda.calculeaza", {})
    with pytest.raises(EroareAplicatie) as e:
        apel(s, "aplica_tot")
    assert e.value.cod == "proiect_schimbat"
