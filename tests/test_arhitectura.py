"""Regulile dintre straturi (docs/arhitectura.md): cine pe cine are voie să importe, și tipurile la zi."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from beam_calculator.aplicatie import registru, tipuri

RADACINA = Path(__file__).resolve().parents[1] / "beam_calculator"
FERESTRE = ("PySide6", "webview", "beam_calculator.gui", "beam_calculator.desktop")
SUPERIOARE = {"aplicatie", "desktop", "gui", "chestionar", "cli", "mcp_unelte", "server_mcp", "__main__"}
# excepții moștenite din interfața veche; lista nu are voie să crească
MOSTENITE: dict[str, set[str]] = {}


def importuri(cale: Path) -> set[str]:
    """Modulele importate de un fișier, cu numele absolut (și importurile din funcții)."""
    pachet = ("beam_calculator", *cale.relative_to(RADACINA).parts[:-1])
    out = set()
    for n in ast.walk(ast.parse(cale.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            baza = ".".join(pachet[:len(pachet) - n.level + 1]) if n.level else ""
            modul = ".".join(x for x in (baza, n.module) if x)
            out.update({modul, *(f"{modul}.{a.name}" for a in n.names)})
    return out


def fisiere(*foldere: str) -> list[Path]:
    return [f for d in foldere for f in sorted((RADACINA / d).rglob("*.py"))]


def _incalcari(cai: list[Path], interzise: tuple[str, ...]) -> list[str]:
    out = []
    for f in cai:
        nume = f.relative_to(RADACINA).as_posix()
        for m in sorted(importuri(f)):
            if any(m == x or m.startswith(x + ".") for x in interzise) and m.split(".")[0] not in MOSTENITE.get(nume, ()):
                out.append(f"{nume} importă {m}")
    return out


def nucleu() -> list[Path]:
    return [f for f in sorted(RADACINA.rglob("*.py")) if f.relative_to(RADACINA).parts[0].removesuffix(".py")
            not in SUPERIOARE and f.name != "__main__.py"]


def test_aplicatia_nu_stie_de_fereastra():
    assert _incalcari(fisiere("aplicatie"), (*FERESTRE, "beam_calculator.cli")) == []


def test_nucleul_nu_stie_de_straturile_de_sus():
    interzise = (*FERESTRE, "beam_calculator.aplicatie", "beam_calculator.cli")
    assert _incalcari(nucleu(), interzise) == []


def test_tipurile_interfetei_sunt_la_zi():
    assert tipuri.main(["--verifica"]) == 0, "rulează: python -m beam_calculator.aplicatie.tipuri"


@pytest.mark.parametrize("nume", sorted(registru.incarca()))
def test_operatia_e_descrisa(nume):
    assert registru.incarca()[nume].descriere, f"{nume}: lipsește descrierea"
