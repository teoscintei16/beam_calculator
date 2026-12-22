"""Chestionarul preferințelor de armare: programul existent, pornit ca proces separat."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune

RADACINA = Path(__file__).resolve().parents[3]
NECESARE = ("PySide6", "numpy", "matplotlib")  # extra „chestionar” din pyproject.toml


@operatie("chestionar.porneste", modul="chestionar")
def porneste(s: Sesiune, continua: bool = False) -> None:
    """Deschide chestionarul în fereastra lui; `continua` = varianta pentru grinzi continue."""
    lipsa = [m for m in NECESARE if importlib.util.find_spec(m) is None]
    if lipsa:
        raise EroareAplicatie(
            f'Chestionarul are nevoie de: {", ".join(lipsa)}. Instalează cu: python -m pip install -e ".[chestionar]"',
            "dependente", lipsa=lipsa)
    comanda = [sys.executable, "-m", "beam_calculator.chestionar", *(["--mod", "continua"] if continua else [])]
    try:  # din folderul programului, ca `-m` să ia versiunea aceasta, nu una instalată mai veche
        subprocess.Popen(comanda, cwd=RADACINA, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        raise EroareAplicatie(f"Chestionarul nu a putut fi pornit: {e.strerror or e}.", "pornire") from e
