"""Amprenta modelului deschis: aceeași amprentă = geometria citită se poate refolosi.

Cuprinde fișierul (cale, dimensiune, data modificării), starea analizei, numărul punctelor și al plăcilor, lista
combinațiilor și toate barele (nume, secțiune, etaj, noduri, coordonate, excentricități), citite cu un singur apel.
Ce NU detectează, dacă modelul nu a fost salvat între timp: docs/etabs_input.md, secțiunea 6.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import citire
from .conexiune import unitati
from .xml import ModelXml


def amprenta(sap) -> str:
    """Un text scurt, comparabil; se schimbă când se schimbă modelul (vezi limitele din modul)."""
    cale = str(sap.GetModelFilename())
    try:
        st = Path(cale).stat()
        fisier = [cale.replace("/", "\\").lower(), st.st_size, st.st_mtime_ns]
    except OSError:  # model nesalvat
        fisier = [cale, None, None]
    date = [fisier, citire.combinatii(sap)]
    if not isinstance(sap, ModelXml):
        with unitati(sap):
            date += [citire.analizat(sap), *(_numar(sap, x) for x in ("PointObj", "FrameObj", "AreaObj")), _bare(sap)]
    return hashlib.sha256(json.dumps(date, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:32]


def _numar(sap, obiect: str) -> int | None:
    try:
        return int(getattr(sap, obiect).Count())
    except Exception:  # noqa: BLE001 – versiune fără apel
        return None


def _bare(sap) -> list | None:
    try:
        return list(sap.FrameObj.GetAllFrames())
    except Exception:  # noqa: BLE001 – versiune fără apel
        return None
