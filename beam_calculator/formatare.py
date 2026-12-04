"""Formatarea rapoartelor de verificare (M_Rd / M_Ed, V_Rd / V_Ed).

Un raport se afișează rotunjit **în jos**: 0.998 apare 0.99, nu 1.00 – altfel o secțiune care nu trece
(✘) ar arăta un raport egal cu 1.
"""

from __future__ import annotations

import math


def raport(r: float | None, zecimale: int = 2, latime: int = 0) -> str:
    if r is None or (isinstance(r, float) and math.isnan(r)):
        return "—".rjust(latime)
    if not math.isfinite(r):
        return "∞".rjust(latime)
    f = 10 ** zecimale
    return f"{math.floor(r * f + 1e-9) / f:{latime}.{zecimale}f}"
