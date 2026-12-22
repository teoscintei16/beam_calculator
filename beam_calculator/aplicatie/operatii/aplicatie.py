"""Starea programului (ce îi trebuie cadrului interfeței) și proiectele recente."""

from __future__ import annotations

import datetime as dt
from importlib import metadata
from pathlib import Path
from typing import TypedDict

from ..registru import operatie
from ..sesiune import Sesiune


class ConexiuneAfisata(TypedDict):
    conectat: bool
    fisier: str
    pid: int | None


class ProiectRecent(TypedDict):
    cale: str
    nume: str
    exista: bool
    modificat: str | None


class StareAplicatie(TypedDict):
    versiune: str
    setari: dict[str, object]
    module: dict[str, bool]
    etabs: ConexiuneAfisata


def versiune() -> str:
    try:
        return metadata.version("beam_calculator")
    except metadata.PackageNotFoundError:
        return "de lucru"


@operatie("aplicatie.stare")
def stare(s: Sesiune) -> StareAplicatie:
    """Versiunea, setările, modulele și conexiunea ETABS."""
    return StareAplicatie(versiune=versiune(), setari=s.setari.valori(), module=s.setari.module(),
                          etabs=ConexiuneAfisata(**s.etabs.stare()))


@operatie("aplicatie.recente")
def recente(s: Sesiune) -> list[ProiectRecent]:
    """Proiectele deschise sau salvate recent."""
    out = []
    for cale in s.setari.recente():
        try:
            data = dt.datetime.fromtimestamp(Path(cale).stat().st_mtime).isoformat(timespec="minutes")
        except OSError:
            data = None
        out.append(ProiectRecent(cale=cale, nume=Path(cale).stem, exista=data is not None, modificat=data))
    return out


@operatie("aplicatie.uita_recent")
def uita_recent(s: Sesiune, cale: str) -> list[ProiectRecent]:
    """Scoate un proiect din lista celor recente; fișierul rămâne."""
    s.setari.scoate_recent(cale)
    return recente(s)
