"""Formulele raportului se pot desena toate: o comandă necunoscută ar apărea în raport ca LaTeX brut."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from beam_calculator.raport import formule, raport


@pytest.mark.parametrize("comanda", sorted(set(re.findall(r"\\(leq|geq|le|ge|neq|approx)\b",
                                                         Path(raport.__file__).read_text(encoding="utf-8")))))
def test_semnele_de_comparatie_exista_in_ambele_formate(comanda):
    tex = rf"x \{comanda} 1"
    assert "eroare" not in formule.formula(tex)
    with formule.format_formule("mathml"):
        assert "<math" in formule.formula(tex)
