"""Regula funcțiilor noi: fiecare funcție publică a programului e în registrul `tests/functii_publice.json`, iar
registrul se actualizează numai prin `tests/acoperire_functii.py --actualizeaza`, care refuză funcțiile noi
neatinse de niciun test. O funcție publică adăugată fără test (sau fără rularea acoperirii) oprește suita aici."""

from __future__ import annotations

import json

import pytest

from tests.acoperire_functii import REGISTRU, functii_publice

COMANDA = "python -X utf8 tests/acoperire_functii.py --actualizeaza"


@pytest.fixture(scope="module")
def registru():
    if not REGISTRU.exists():
        pytest.fail(f"lipsește {REGISTRU.name}: rulează {COMANDA}")
    return json.loads(REGISTRU.read_text(encoding="utf-8"))


def test_nicio_functie_publica_noua_fara_test(registru):
    noi = sorted(set(functii_publice()) - set(registru))
    assert not noi, ("Funcții publice noi, încă neverificate de acoperire: " + ", ".join(noi)
                     + f". Scrie un test care le folosește, apoi rulează {COMANDA}.")


def test_registrul_nu_are_functii_disparute(registru):
    disparute = sorted(set(registru) - set(functii_publice()))
    assert not disparute, (f"Funcții șterse sau redenumite: {', '.join(disparute)}. Rulează {COMANDA}.")
