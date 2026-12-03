"""Setul de situații din tests/scenarii.py: invarianții motorului, nucleului și raportului.

Rularea completă (sute de scenarii aleatoare, cu raport): `python -m tests.scenarii --aleator 300`."""

import pytest

from tests.scenarii import scenarii_aleatoare, scenarii_fixe, verifica

FIXE = scenarii_fixe()
ALEATOARE = scenarii_aleatoare(25, seed=3)


@pytest.mark.parametrize("sc", FIXE, ids=[s.nume for s in FIXE])
def test_scenariu_fix(sc):
    assert verifica(sc, cu_raport=False) == []


@pytest.mark.parametrize("sc", ALEATOARE, ids=[s.nume for s in ALEATOARE])
def test_scenariu_aleator(sc):
    assert verifica(sc, cu_raport=False) == []


@pytest.mark.parametrize("nume", ["simplă obișnuită", "8 deschideri", "lipsește DC", "insuficientă",
                                  "redistribuire", "momente zero"])
def test_raport_pe_scenarii(nume):
    sc = next(s for s in FIXE if s.nume == nume)
    assert verifica(sc, cu_raport=True) == []
