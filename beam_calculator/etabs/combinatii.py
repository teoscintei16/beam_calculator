"""Ce cuprinde o înfășurătoare și ce combinații seismice ale modelului rămân în afara ei."""

from __future__ import annotations

from . import citire


def cuprinse(sap, alese: str) -> set[str]:
    """Combinațiile acoperite de selecția „A; B; …”: cele alese și, recursiv, componentele înfășurătorilor.

    O componentă intră numai cu factorul 1: „0.9 × C” nu acoperă C. O combinație liniară cu o singură componentă
    (alt nume pentru ea) se tratează ca o înfășurătoare."""
    gasite: set[str] = set()
    de_vazut = citire.lista_combinatii(alese)
    while de_vazut:
        nume = de_vazut.pop()
        if nume in gasite:
            continue
        gasite.add(nume)
        d, = citire.detalii_combinatii(sap, [nume])
        componente = d["componente"] or []
        if d["tip_etabs"] == citire.COMBINATIE_INFASURATOARE or len(componente) == 1:
            de_vazut += [c["nume"] for c in componente if c["tip"] == "combinatie" and abs(c["factor"] - 1) < 1e-9]
    return gasite


def seismice_lipsa(sap, alese: str, seismice: list[str] | None = None) -> list[str]:
    """Combinațiile seismice ale modelului care nu intră în selecția „A; B; …”, în ordinea din ETABS.

    `seismice`: lista deja citită (`ModelEtabs.seismice`); altfel se citește din model."""
    if seismice is None:
        seismice = citire.combinatii_seismice(sap)
    acoperite = cuprinse(sap, alese) if seismice else set()
    return [c for c in seismice if c not in acoperite]
