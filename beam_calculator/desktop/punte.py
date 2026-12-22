"""Puntea interfață ↔ program: un singur apel, `apel(nume, date)`, și evenimente în sens invers.

Fereastra o folosește direct (`window.pywebview.api.apel`), iar serverul de dezvoltare prin HTTP local; codul din
interfață e același.
"""

from __future__ import annotations

import dataclasses
import json
import math
import traceback

from ..aplicatie import registru
from ..aplicatie.erori import EroareAplicatie
from ..aplicatie.sesiune import Sesiune


def _implicit(x):
    if dataclasses.is_dataclass(x):
        return dataclasses.asdict(x)
    if isinstance(x, (set, frozenset, tuple)):
        return list(x)
    if hasattr(x, "item"):  # numere numpy
        return x.item()
    return str(x)


def _finite(x):
    """JSON nu are NaN / infinit: devin null."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    return x


def ca_json(x) -> str:
    try:
        return json.dumps(x, ensure_ascii=False, default=_implicit, allow_nan=False)
    except ValueError:
        return json.dumps(_finite(json.loads(json.dumps(x, default=_implicit))), ensure_ascii=False)


class Punte:
    """`apel` întoarce mereu {"ok": true, "date": …} sau {"ok": false, "eroare": {cod, mesaj, detalii}}."""

    def __init__(self, sesiune: Sesiune):
        self._sesiune = sesiune  # cu „_”: pywebview nu îl expune în pagină

    def apel(self, nume: str, date: dict | None = None) -> str:
        try:
            return ca_json({"ok": True, "date": registru.apeleaza(self._sesiune, nume, date)})
        except EroareAplicatie as e:
            eroare = {"cod": e.cod, "mesaj": e.mesaj, "detalii": e.detalii}
        except Exception as e:  # noqa: BLE001 – o eroare neprevăzută se arată în interfață, nu închide programul
            traceback.print_exc()
            eroare = {"cod": "neprevazut", "mesaj": str(e) or type(e).__name__, "detalii": {}}
        return ca_json({"ok": False, "eroare": eroare})
