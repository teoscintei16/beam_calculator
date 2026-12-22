"""Mărimea textelor după locul de pe ecran: desenul se reface cu text mai mare până când etichetele se citesc."""

from __future__ import annotations

from collections.abc import Callable

from .primitive import Desen

TEXT_MINIM = 12.0  # px, cea mai mică etichetă care se poate alege, la încadrarea întregului desen
SCARA_MAXIMA = 4.5
CASTIG_MINIM = 1.005  # sub atât, textul mai mare nu face decât să micșoreze grinda
_INCERCARI = 8


def marime_minima(d: Desen, latime: float, inaltime: float) -> float | None:
    """Cea mai mică etichetă care se poate alege, în px, când tot desenul încape în `latime` × `inaltime`."""
    marimi = [e["marime"] for e in d["elemente"] if e["tip"] == "text" and e["cheie"]]
    l = d["limite"]
    return min(marimi) * min(latime / l["latime"], inaltime / l["inaltime"]) if marimi else None


def pentru_ecran(deseneaza: Callable[[float | None], Desen], latime: float, inaltime: float) -> Desen:
    """`deseneaza(k)` = desenul cu scara k a textelor (None = cea implicită); `latime` × `inaltime`: locul, în px.
    Etichetele se așază din nou la fiecare încercare, deci nu se suprapun nici când textul crește."""
    d = bun = deseneaza(None)
    px = px_bun = marime_minima(d, latime, inaltime) if latime > 0 and inaltime > 0 else None
    for _ in range(_INCERCARI):
        if px is None or px >= TEXT_MINIM or d["scara_text"] >= SCARA_MAXIMA:
            break
        d = deseneaza(min(d["scara_text"] * max(TEXT_MINIM / px, 1.02), SCARA_MAXIMA))
        px = marime_minima(d, latime, inaltime)
        if px >= px_bun * CASTIG_MINIM:
            bun, px_bun = d, px
    return bun
