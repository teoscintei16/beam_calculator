"""Generarea configurațiilor de armare admise de un profil, pentru o lățime de grindă.

O configurație e în formatul din `beam_calculator.armare`: un tuplu de rânduri, un rând e un tuplu de
grupe (n, Ø), prima grupă la colțuri. Aici se aplică doar regulile care țin de configurație și de lățime
(diametre, număr de bare, rânduri mixte, spațiul liber dintre bare); rezistența se verifică în `zone`.
"""

from __future__ import annotations

from .. import armare as arm
from .reguli import Profil, Reguli

MAX_BARE_RAND = 12  # limita de siguranță a enumerării, când lățimea nu oprește mai devreme


def latime_necesara(rand: arm.Rand, Ow: float, reguli: Reguli) -> float:
    """2·c_lat + 2·Øw + ΣØ + (n − 1)·s, cu s = max(spațiul minim, d_g + rezerva, Ø max al rândului)."""
    n = arm.bare_rand(rand)
    s = reguli.spatiu_liber(arm.diametru_max_rand(rand))
    return 2 * reguli.acoperire_laterala + 2 * Ow + sum(k * d for k, d in rand) + (n - 1) * s


def incape(rand: arm.Rand, b: float, Ow: float, reguli: Reguli) -> bool:
    return latime_necesara(rand, Ow, reguli) <= b + 1e-9


def _trepte(lista: list[float], d1: float, d2: float) -> int:
    def poz(d):
        return sum(1 for x in lista if x < d - 1e-9)
    return abs(poz(d1) - poz(d2))


def mix_admis(n1: int, d1: float, n2: int, d2: float, reguli: Reguli) -> bool:
    """Regulile unui rând mixt n1Ø1 (colțuri) + n2Ø2, cu Ø1 > Ø2."""
    if d1 <= d2:
        return False
    if n1 < max(2, reguli.mix_min_bare_pe_diametru) or n2 < reguli.mix_min_bare_pe_diametru:
        return False
    lista = sorted({float(x) for x in reguli.diametre})
    maxim = reguli.mix_max_trepte
    if d2 < reguli.mix_diametru_mic - 1e-9:  # diametre mici: 2Φ20 + 2Φ14 e exagerat
        maxim = min(maxim, reguli.mix_trepte_diametre_mici)
    if _trepte(lista, d1, d2) > maxim:
        return False
    if reguli.mix_max_diferenta_mm > 0 and d1 - d2 > reguli.mix_max_diferenta_mm + 1e-9:
        return False
    if reguli.mix_simetric and n1 % 2 and n2 % 2:
        return False
    return True


def _randuri(diam: list[float], n_min: int, n_max: int | None, mix: bool, b: float, Ow: float,
             reguli: Reguli) -> list[arm.Rand]:
    """Rândurile posibile: uniforme și (dacă `mix`) cu două diametre."""
    out: list[arm.Rand] = []
    sus = MAX_BARE_RAND if n_max is None else min(n_max, MAX_BARE_RAND)
    for d in diam:
        for n in range(n_min, sus + 1):
            r = ((n, d),)
            if not incape(r, b, Ow, reguli):
                break
            out.append(r)
    if mix:
        for d1 in diam:
            for d2 in diam:
                if d2 >= d1:
                    continue
                for n1 in range(max(2, reguli.mix_min_bare_pe_diametru), sus + 1):
                    for n2 in range(reguli.mix_min_bare_pe_diametru, sus - n1 + 1):
                        if n1 + n2 < n_min or not mix_admis(n1, d1, n2, d2, reguli):
                            continue
                        r = ((n1, d1), (n2, d2))
                        if not incape(r, b, Ow, reguli):
                            break
                        out.append(r)
    return out


def genereaza(profil: Profil, reguli: Reguli, b: float, Ow: float, *,
              calareti_locali: bool = False) -> list[arm.Configuratie]:
    """Toate configurațiile admise de profil pentru lățimea `b` (cea mai mică, la un reazem comun)."""
    diam = reguli.diametre_profil(profil)
    if not diam:
        return []
    mix = bool(profil.permite_mix and reguli.permite_diametre_mixte)
    rand1 = _randuri(diam, reguli.min_bare_rand1, profil.limita_rand1(b, reguli), mix, b, Ow, reguli)
    limite = {2: int(profil.max_bare_rand2), 3: int(profil.max_bare_rand3)}
    superioare = {
        k: (_randuri(diam, reguli.min_bare_rand_superior, lim, mix and not reguli.mix_doar_rand1, b, Ow, reguli)
            if lim >= reguli.min_bare_rand_superior else [])
        for k, lim in limite.items()
    }

    def compatibil(r: arm.Rand, r1: arm.Rand) -> bool:
        if reguli.rand_superior_max_bare_rand1 and arm.bare_rand(r) > arm.bare_rand(r1):
            return False
        if reguli.rand_superior_diametru_max_rand1 and arm.diametru_max_rand(r) > arm.diametru_max_rand(r1) + 1e-9:
            return False
        if calareti_locali:
            return all(min(abs(d - d1) for _, d1 in r1) <= reguli.calareti_salt_maxim_mm + 1e-9 for _, d in r)
        return True

    out: list[arm.Configuratie] = []
    max_r = max(1, min(int(profil.max_randuri), int(reguli.randuri_maxim), 3))
    for r1 in rand1:
        out.append((r1,))
        if max_r < 2:
            continue
        for r2 in superioare[2]:
            if not compatibil(r2, r1):
                continue
            out.append((r1, r2))
            if max_r < 3:
                continue
            for r3 in superioare[3]:
                if compatibil(r3, r1):
                    out.append((r1, r2, r3))
    if profil.modele_randuri:
        admise = {tuple(model) for model in profil.modele_randuri}
        out = [cfg for cfg in out if tuple(arm.bare_rand(r) for r in cfg) in admise]
    return out
