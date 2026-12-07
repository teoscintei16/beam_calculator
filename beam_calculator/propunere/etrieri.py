"""Propune etrieri cu două ramuri pe set, cu pași separați la reazeme și în câmp."""

from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import dataclass, field
from itertools import combinations_with_replacement

from .. import armare as arm
from ..calcul import calculeaza
from ..date_intrare import DateInvalide, SetEtrieri, etrieri_din_liste
from ..proiect import GrindaProiect, configuratie, date_grinda
from .reguli import Reguli


@dataclass
class EtrieriDeschidere:
    deschidere: int  # indexul (0, 1, …)
    eticheta: str
    ok: bool
    diametru: float | None = None
    pas: float | None = None
    ramuri: int | None = None
    V_etr: float = 0.0
    V_Rd_s: float = 0.0
    s_max: float = 0.0
    motiv: str = ""  # cum s-a ales / de ce nu se poate
    inclinate: tuple[int, float] | None = None  # (n pe direcție, Φ)
    Asi_nec: float | None = None  # mm² pe direcție; None = nu sunt necesare
    seturi: list[list] = field(default_factory=list)
    zone: dict = field(default_factory=dict)

    @property
    def text_inclinate(self) -> str:
        if self.Asi_nec is None:
            return ""
        if self.inclinate is None:
            return f"bare înclinate: nu încap (A_si,nec = {self.Asi_nec:.0f} mm²/direcție)"
        n, d = self.inclinate
        return f"înclinate {n}Φ{d:g} / direcție"

    @property
    def text(self) -> str:
        if self.diametru is None:
            return "—"
        return " + ".join(etrier_text(s) for s in etrieri_din_liste(self.seturi or [self.ca_lista()]))

    def ca_lista(self) -> list:
        return [self.diametru, self.pas, self.ramuri]


def etrier_text(s: SetEtrieri) -> str:
    text = f"Φ{s.diametru:g}/{s.pas:g}"
    if s.pas_camp is not None:
        text += f" reazem, {s.pas_camp:g} câmp"
    return text + f" ({s.ramuri} ramuri)"


def pas_maxim(intrari: dict, reguli: Reguli) -> tuple[float, str]:
    """Pasul maxim în zona critică după DC: min(h/4, s_max, k·Φl,min) (DCL: min(0.75·d ≈ 0.75·0.9h, s_max))."""
    dc = (intrari.get("dc") or "").upper()
    h = float(intrari["h"])
    diam = [d for k in ("jos", "st", "dr") for d in arm.diametre(configuratie(intrari, k))]
    dl = min(diam) if diam else 14.0
    if dc == "DCH":
        s, k = reguli.etrieri_pas_max_DCH, reguli.etrieri_k_dbL_DCH
    elif dc == "DCM":
        s, k = reguli.etrieri_pas_max_DCM, reguli.etrieri_k_dbL_DCM
    else:
        v = min(0.75 * 0.9 * h, reguli.etrieri_pas_max_DCL)
        return v, f"DCL: min(0.75·d, {reguli.etrieri_pas_max_DCL:g}) = {v:.0f} mm"
    v = min(h / 4, s, k * dl)
    return v, f"{dc}: min(h/4 = {h / 4:.0f}, {s:g}, {k:g}·Φl,min = {k * dl:.0f}) = {v:.0f} mm"


def propune_inclinate(Asi_nec: float, reguli: Reguli) -> tuple[int, float] | None:
    """(n, Φ) pe direcție: cele mai puține bare, apoi cel mai mic diametru, cu n·πΦ²/4 ≥ A_si,nec."""
    diam = sorted({float(x) for x in reguli.inclinate_diametre})
    for n in range(max(1, int(reguli.inclinate_min_bare)), int(reguli.inclinate_max_bare) + 1):
        for d in diam:
            if arm.arie_grupa(n, d) >= Asi_nec - 1e-6:
                return n, d
    return None


def _seturi(reguli: Reguli, bare1: int, diam_min: float) -> list[tuple[float, ...]]:
    diametre = sorted({float(d) for d in reguli.etrieri_diametre if d >= diam_min})
    limita = reguli.etrieri_seturi_max
    if reguli.etrieri_ramuri_max_bare:
        limita = min(limita, bare1 // 2)
    seturi = [v for n in range(1, limita + 1) for v in combinations_with_replacement(diametre, n)]
    if reguli.etrieri_ordine == "diametru":
        seturi.sort(key=lambda v: (max(v), len(v), v))
    return seturi


def propune_deschidere(intrari: dict, materiale: dict, eticheta: str, reguli: Reguli, i: int = 0,
                       L0: float | None = None, *, impuse: list[list] | None = None) -> EtrieriDeschidere:
    """Diminuează pasul ori adaugă seturi cu două ramuri până când toate zonele sunt verificate."""
    s_max, expl = pas_maxim(intrari, reguli)
    configuratii = [configuratie(intrari, k) for k in ("jos", "st", "dr")]
    bare1 = min((arm.bare_rand(cfg[0]) for cfg in configuratii if cfg), default=2)
    diam_min = reguli.etrieri_raport_dbL * max(arm.diametru_max(cfg) for cfg in configuratii)
    candidate = _seturi(reguli, bare1, diam_min)
    if impuse is not None:
        etrieri = etrieri_din_liste(impuse)
        if tuple(sorted(s.diametru for s in etrieri)) not in candidate:
            return EtrieriDeschidere(i, eticheta, False, motiv="configurația uniformă nu încape în regulile deschiderii")
    perechi = sorted(zip(reguli.etrieri_pasuri_reazem, reguli.etrieri_pasuri_camp), reverse=True)
    preferat = min(reguli.etrieri_pasuri_reazem)
    treapta = reguli.etrieri_pas_treapta
    prima_rezerva = min(math.floor(s_max / treapta), math.ceil(preferat / treapta) - 1)
    ultima_rezerva = math.ceil(reguli.etrieri_pas_minim / treapta)
    rezerva = ([(k * treapta, k * treapta) for k in range(prima_rezerva, ultima_rezerva - 1, -1)]
               if reguli.etrieri_permite_rezerva else [])

    probe = {}

    def verifica(liste: list[list], limita_respectata: bool) -> EtrieriDeschidere:
        r = calculeaza(date_grinda({**intrari, "etrieri": liste}, materiale, eticheta, L0))
        f = r.forte_taietoare
        e = EtrieriDeschidere(i, eticheta, f.ok_etrieri and limita_respectata, max(s[0] for s in liste),
                              min(s[1] for s in liste), 2 * len(liste), f.V_etr, f.V_Rd_s, s_max,
                              f"V_etr = {f.V_etr:.1f} kN, V_Rd,s = {f.V_Rd_s:.1f} kN; pas maxim la reazem {expl}",
                              seturi=liste, zone=f.etrieri_zone)
        _cu_inclinate(e, f, reguli)
        return e

    if intrari.get("etrieri_zone"):
        date = date_grinda(intrari, materiale, eticheta, L0)
        p_max = all(s.pas <= s_max + 1e-9 for zona in ("I", "J") for s in date.etrieri_in_zona(zona))
        e = verifica(intrari["etrieri"], p_max)
        e.motiv += "; seturile declarate pe zone au fost păstrate"
        return e

    if impuse is not None:
        return verifica(impuse, all(s.pas <= s_max + 1e-9 for s in etrieri))

    for optiuni in (perechi, rezerva):
        for diametre in candidate:
            diametru = max(diametre)
            if diametru not in probe:
                x = {**intrari, "etrieri": [[diametru, 100, 2, 100]]}
                try:
                    probe[diametru] = calculeaza(date_grinda(x, materiale, eticheta, L0)).forte_taietoare
                except DateInvalide:
                    probe[diametru] = None
            f = probe[diametru]
            if f is None:
                continue
            if f.Asi_nec is not None and propune_inclinate(f.Asi_nec, reguli) is None:
                continue
            rezistenta_100 = f.etrieri_zone["st"]["V_Rd_s"] * sum((d / diametru) ** 2 for d in diametre)
            V_reazem = max(f.etrieri_zone[cap]["V_etr"] for cap in ("st", "dr"))
            V_camp = f.etrieri_zone.get("camp", {}).get("V_etr", 0.0)
            for s, c in optiuni:
                if (not reguli.etrieri_pas_minim <= s <= s_max + 1e-9
                        or ("camp" in f.etrieri_zone and intrari["dc"] == "DCH" and c > 2 * s)
                        or rezistenta_100 * 100 / s < V_reazem - 1e-6
                        or rezistenta_100 * 100 / c < V_camp - 1e-6):
                    continue
                liste = [SetEtrieri(d, s, 2, c).ca_lista() for d in diametre]
                e = verifica(liste, True)
                if e.ok:
                    if optiuni is rezerva:
                        e.motiv += f"; pas de rezervă {s:g} mm"
                    return e
    return EtrieriDeschidere(i, eticheta, False, s_max=s_max,
                             motiv=f"nicio configurație cu seturi de două ramuri nu ajunge; pas maxim {expl}")


def _cu_inclinate(e: EtrieriDeschidere, f, reguli: Reguli) -> None:
    """Completează barele înclinate (din forțele tăietoare `f` ale calculului)."""
    if f.Asi_nec is None:
        return
    e.Asi_nec = f.Asi_nec
    e.inclinate = propune_inclinate(f.Asi_nec, reguli)
    if e.inclinate is None:
        e.ok = False
        e.motiv += (f"; bare înclinate: A_si,nec = {f.Asi_nec:.0f} mm²/direcție nu încape în "
                    f"{reguli.inclinate_max_bare} bare (mărește numărul maxim sau diametrele din reguli)")
    else:
        n, d = e.inclinate
        e.motiv += (f"; bare înclinate {n}Φ{d:g} / direcție = {arm.arie_grupa(n, d):.0f} mm² ≥ A_si,nec = "
                    f"{f.Asi_nec:.0f} mm² (etrierii preiau jumătate din forță la capătul cu diagonale)")


def propune_etrieri(grinda: GrindaProiect, reguli: Reguli) -> list[EtrieriDeschidere]:
    """Etrierii pe toate deschiderile, cu armarea longitudinală din grindă."""
    out = []
    for i, d in enumerate(grinda.deschideri):
        et = d.eticheta or f"D{i + 1}"
        try:
            out.append(propune_deschidere(d.intrari, grinda.materiale, et, reguli, i, L0=d.lumina()))
        except DateInvalide as ex:
            out.append(EtrieriDeschidere(i, et, False, motiv="; ".join(ex.erori)))
    if (reguli.etrieri_uniformi and len(out) > 1 and all(e.ok for e in out)
            and not any(d.intrari.get("etrieri_zone") for d in grinda.deschideri)):
        # Uniformizarea folosește un pachet verificat din soluțiile deschiderilor, cu pașii minimi.
        cea_mai_densa = max(out, key=lambda e: sum(s.diametru ** 2 / s.pas for s in etrieri_din_liste(e.seturi)))
        s = min(r[1] for e in out for r in e.seturi)
        c = min(r[3] for e in out for r in e.seturi)
        pachet = [[r[0], s, 2, c] for r in cea_mai_densa.seturi]
        out = [propune_deschidere(d.intrari, grinda.materiale, d.eticheta or f"D{i + 1}", reguli, i,
                                  L0=d.lumina(), impuse=pachet)
               for i, d in enumerate(grinda.deschideri)]
    return out


def aplica_etrieri(grinda: GrindaProiect, etrieri: list[EtrieriDeschidere]) -> None:
    for e in etrieri:
        if e.ok:
            intrari = grinda.deschideri[e.deschidere].intrari
            intrari["etrieri"] = deepcopy(e.seturi)
            intrari["inclinate"] = list(e.inclinate) if e.inclinate else None
