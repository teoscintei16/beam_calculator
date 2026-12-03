"""Armarea longitudinală a unei secțiuni, pe rânduri.

O configurație e un tuplu de rânduri, de la fața întinsă spre interior (rândul 1 = cel mai apropiat
de margine). Un rând e un tuplu de grupe `(n, Ø)`: un singur diametru (rând uniform) sau două (rând
mixt; prima grupă e cea de la colțuri). Exemple:

    ((3, 20.0),),                  # 3Ø20
    ((2, 22.0), (2, 16.0)),        # 2Ø22 + 2Ø16 pe același rând
    ((3, 20.0),), ((2, 16.0),),    # 3Ø20 / 2Ø16 – două rânduri

Formatul vechi al formularului, `[n1, Ø1, n2, Ø2, rânduri]`, e un caz particular (`din_lista`,
`in_lista`). Unități: mm, mm².
"""

from __future__ import annotations

import math
import re

Grupa = tuple[int, float]
Rand = tuple[Grupa, ...]
Configuratie = tuple[Rand, ...]


def normalizeaza(cfg) -> Configuratie:
    """Tupluri imutabile, n întreg, Ø real; grupele goale și rândurile goale dispar."""
    out = []
    for rand in cfg or ():
        r = tuple((int(n), float(d)) for n, d in rand if int(n) > 0 and float(d) > 0)
        if r:
            out.append(r)
    return tuple(out)


def din_lista(a) -> Configuratie:
    """Din formatul `[n1, Ø1, n2, Ø2, rânduri]`: la 2 rânduri grupa 2 e rândul interior."""
    n1, d1, n2, d2, r = int(a[0]), float(a[1]), int(a[2]), float(a[3]), int(a[4]) if len(a) > 4 else 1
    g1 = ((n1, d1),) if n1 > 0 and d1 > 0 else ()
    g2 = ((n2, d2),) if n2 > 0 and d2 > 0 else ()
    if r == 2 and g1 and g2:
        return (g1, g2)
    return normalizeaza((g1 + g2,))


def in_lista(cfg: Configuratie) -> list | None:
    """Formatul `[n1, Ø1, n2, Ø2, rânduri]`, dacă configurația se poate scrie așa, altfel None."""
    cfg = normalizeaza(cfg)
    if not cfg:
        return [0, 0.0, 0, 0.0, 1]
    if len(cfg) == 1 and len(cfg[0]) <= 2:
        (n1, d1), *rest = cfg[0]
        n2, d2 = rest[0] if rest else (0, 0.0)
        return [n1, d1, n2, d2, 1]
    if len(cfg) == 2 and len(cfg[0]) == 1 and len(cfg[1]) == 1:
        (n1, d1), (n2, d2) = cfg[0][0], cfg[1][0]
        return [n1, d1, n2, d2, 2]
    return None


def aproximare_lista(cfg: Configuratie) -> list:
    """Formatul vechi cel mai apropiat (pentru câmpurile formularului când configurația are detalii)."""
    exact = in_lista(cfg)
    if exact is not None:
        return exact
    cfg = normalizeaza(cfg)
    (n1, d1) = cfg[0][0]
    rest = [g for r in cfg for g in r][1:]
    n2, d2 = (sum(n for n, _ in rest), max(d for _, d in rest)) if rest else (0, 0.0)
    return [n1, d1, n2, d2, 2 if len(cfg) > 1 else 1]


# ---------------------------------------------------------------- mărimi


def arie_grupa(n: int, d: float) -> float:
    return n * math.pi * d * d / 4


def arie_rand(rand: Rand) -> float:
    return sum(arie_grupa(n, d) for n, d in rand)


def arie(cfg: Configuratie) -> float:
    return sum(arie_rand(r) for r in cfg)


def bare_rand(rand: Rand) -> int:
    return sum(n for n, _ in rand)


def bare(cfg: Configuratie) -> int:
    return sum(bare_rand(r) for r in cfg)


def diametru_max_rand(rand: Rand) -> float:
    return max((d for _, d in rand), default=0.0)


def diametru_max(cfg: Configuratie) -> float:
    return max((diametru_max_rand(r) for r in cfg), default=0.0)


def diametre(cfg: Configuratie) -> set[float]:
    return {d for r in cfg for _, d in r}


def este_mixt(rand: Rand) -> bool:
    return len({d for _, d in rand}) > 1


def y_randuri(cfg: Configuratie, c: float, Ow: float, e: float) -> list[float]:
    """Distanța de la fața întinsă la axa fiecărui rând: rândul 1 se sprijină pe etrier, rândurile
    următoare la distanța liberă `e` sub cel anterior (cu diametrul maxim al fiecărui rând)."""
    ys, y = [], None
    prev = 0.0
    for r in cfg:
        dm = diametru_max_rand(r)
        y = c + Ow + dm / 2 if y is None else y + prev / 2 + e + dm / 2
        ys.append(y)
        prev = dm
    return ys


def inaltime_utila(cfg: Configuratie, h: float, c: float, Ow: float, e: float) -> float:
    """d la centrul de greutate al armăturii întinse (pasul 2 din algoritm, generalizat la n rânduri)."""
    ys = y_randuri(cfg, c, Ow, e)
    arii = [arie_rand(r) for r in cfg]
    total = sum(arii)
    if total <= 0:
        return h - c - Ow
    return h - sum(a * y for a, y in zip(arii, ys)) / total


def ordine_rand(rand: Rand) -> list[float]:
    """Diametrele barelor unui rând, de la stânga la dreapta: prima grupă la colțuri, a doua printre ele,
    alternând, simetric când se poate."""
    if not rand:
        return []
    (n1, d1), *rest = rand
    n2, d2 = (sum(n for n, _ in rest), rest[0][1]) if rest else (0, 0.0)
    if n1 < 2:  # o singură bară de colț: grupa 2 de o parte și de alta
        return [d2] * (n2 // 2) + [d1] * n1 + [d2] * (n2 - n2 // 2)
    a, b = n1 - 2, n2  # bare interioare din fiecare grupă
    if a % 2 and b % 2:  # nu se poate simetric: alternează
        interior = []
        while a or b:
            if b:
                interior.append(d2)
                b -= 1
            if a:
                interior.append(d1)
                a -= 1
        return [d1] + interior + [d1]
    stanga = []
    pa, pb = a // 2, b // 2
    while pa or pb:  # jumătatea stângă, alternând (grupa 2 lângă colț)
        if pb:
            stanga.append(d2)
            pb -= 1
        if pa:
            stanga.append(d1)
            pa -= 1
    centru = [d1] if a % 2 else ([d2] if b % 2 else [])
    return [d1] + stanga + centru + stanga[::-1] + [d1]


# ---------------------------------------------------------------- text


def _num(d: float) -> str:
    return f"{d:g}"


def text_rand(rand: Rand) -> str:
    return " + ".join(f"{n}Ø{_num(d)}" for n, d in rand)


def text(cfg: Configuratie) -> str:
    """„3Ø20”, „2Ø22 + 2Ø16”, „3Ø20 / 2Ø16” (rândurile separate prin „/”, de la margine spre interior)."""
    cfg = normalizeaza(cfg)
    return " / ".join(text_rand(r) for r in cfg) if cfg else "—"


_GRUPA = re.compile(r"^\s*(\d+)\s*(?:Ø|Φ|φ|ø|fi|phi|d|x|×)\s*(\d+(?:[.,]\d+)?)\s*$", re.IGNORECASE)


def parseaza(s: str) -> Configuratie:
    """Inversul lui `text`: „2Ø22+2Ø16 / 2Ø16”, „3fi20 / 2fi16”, „4 x 20”. Ridică ValueError."""
    s = (s or "").strip()
    if not s:
        return ()
    randuri = []
    for parte in s.split("/"):
        grupe = []
        for g in parte.split("+"):
            m = _GRUPA.match(g)
            if not m:
                raise ValueError(f"„{g.strip()}” nu e de forma nØd (ex. 3Ø20)")
            grupe.append((int(m.group(1)), float(m.group(2).replace(",", "."))))
        randuri.append(tuple(grupe))
    cfg = normalizeaza(randuri)
    if not cfg:
        raise ValueError("armare fără bare")
    return cfg


def ca_json(cfg: Configuratie | None):
    return None if cfg is None else [[[n, d] for n, d in r] for r in cfg]


def din_json(x) -> Configuratie | None:
    return None if not x else normalizeaza(x)
