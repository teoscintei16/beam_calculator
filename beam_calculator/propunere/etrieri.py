"""Propunerea etrierilor (armarea transversală), după armarea longitudinală.

Pentru fiecare deschidere se încearcă perechile (ramuri, Φ) în ordinea preferinței (implicit: întâi 2 ramuri
Φ8, Φ10, Φ12, apoi mai multe ramuri – nu Φ14) și, pentru fiecare, cel mai mare pas care:
- dă VRd,s ≥ Vetr (pașii 8–12 ai nucleului de calcul, cu armarea longitudinală propusă: MRd mai mare înseamnă
  forță tăietoare de calcul mai mare);
- respectă pasul maxim din zona critică: min(h/4, s_max, k·Φl,min) după clasa de ductilitate;
- nu scade sub pasul minim preferat (implicit 100 mm); doar dacă nicio pereche nu ajunge, sub el până la pasul
  minim absolut (implicit 75 mm).
Numărul de ramuri nu depășește numărul de bare din rândul 1 (fiecare ramură prinde o bară).

Unde pasul 10 cere bare înclinate, etrierii preiau V_max / 2, iar barele înclinate restul: se propun cele mai
puține bare pe direcție (între `inclinate_min_bare` și `inclinate_max_bare`), cu cel mai mic diametru care dă
A_si ≥ A_si,nec (`propune_inclinate`).
"""

from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import dataclass

from .. import armare as arm
from ..calcul import calculeaza
from ..date_intrare import DateInvalide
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
        return f"Φ{self.diametru:g}/{self.pas:g}, {self.ramuri} ramuri"

    def ca_lista(self) -> list:
        return [self.diametru, self.pas, self.ramuri]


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


def _perechi(reguli: Reguli) -> list[tuple[int, float]]:
    ram = sorted({int(x) for x in reguli.etrieri_ramuri})
    diam = sorted({float(x) for x in reguli.etrieri_diametre})
    if reguli.etrieri_ordine == "diametru":
        return [(n, d) for d in diam for n in ram]
    return [(n, d) for n in ram for d in diam]


def propune_deschidere(intrari: dict, materiale: dict, eticheta: str, reguli: Reguli, i: int = 0,
                       pereche: tuple[int, float] | None = None, L0: float | None = None) -> EtrieriDeschidere:
    """Etrierii (și barele înclinate) unei deschideri, cu armarea longitudinală din `intrari`. `pereche` impune
    (ramuri, Φ); `L0` – lumina deschiderii."""
    x = deepcopy(intrari)
    s_max, expl = pas_maxim(x, reguli)
    bare1 = min((arm.bare_rand(configuratie(x, k)[0]) for k in ("jos", "st", "dr") if configuratie(x, k)), default=2)
    dl_max = max((arm.diametru_max(configuratie(x, k)) for k in ("jos", "st", "dr") if configuratie(x, k)), default=0)
    treapta = max(1.0, float(reguli.etrieri_pas_treapta))
    calc: dict = {}

    def rezultat(d: float, n: int, s: float):
        x["etrieri"] = [[d, s, n]]
        return calculeaza(date_grinda(x, materiale, eticheta, L0))

    perechi = [pereche] if pereche else _perechi(reguli)
    ultim = None
    for minim in dict.fromkeys((float(reguli.etrieri_pas_minim_preferat), float(reguli.etrieri_pas_minim))):
        for n, d in perechi:
            if d < reguli.etrieri_raport_dbL * dl_max - 1e-9:
                continue
            if reguli.etrieri_ramuri_max_bare and n > bare1:
                continue
            if d not in calc:  # Φ etrierului schimbă d, deci MRd și forța tăietoare
                calc[d] = rezultat(d, n, 100.0).forte_taietoare
            f = calc[d]
            nec = f.Asw_s_nec  # mm²/100 mm
            s_nec = arm.arie_grupa(n, d) * 100 / nec if nec > 0 else math.inf
            s = math.floor(min(s_nec, s_max) / treapta + 1e-9) * treapta
            ultim = (n, d, s, f)
            if s < minim - 1e-9:
                continue
            r = rezultat(d, n, s).forte_taietoare
            if not r.ok_etrieri:
                continue
            motiv = (f"Vetr = {r.V_etr:.1f} kN ≤ VRd,s = {r.V_Rd_s:.1f} kN; pas maxim {expl}"
                     + ("" if minim >= reguli.etrieri_pas_minim_preferat else
                        f"; sub pasul minim preferat ({reguli.etrieri_pas_minim_preferat:g} mm)"))
            e = EtrieriDeschidere(i, eticheta, True, d, s, n, r.V_etr, r.V_Rd_s, s_max, motiv)
            _cu_inclinate(e, r, reguli)
            return e
    if ultim is None:
        return EtrieriDeschidere(i, eticheta, False, s_max=s_max,
                                 motiv="nicio pereche ramuri / Φ admisă (verifică diametrele, ramurile și barele din rândul 1)")
    n, d, s, f = ultim
    e = EtrieriDeschidere(i, eticheta, False, d, max(s, float(reguli.etrieri_pas_minim)), n, f.V_etr, 0.0, s_max,
                          f"nici Φ{d:g} cu {n} ramuri la {reguli.etrieri_pas_minim:g} mm nu ajunge: Vetr = "
                          f"{f.V_etr:.1f} kN (Asw/s necesar {f.Asw_s_nec:.0f} mm²/100 mm). Mărește secțiunea "
                          f"sau reduce armarea longitudinală.")
    _cu_inclinate(e, f, reguli)
    return e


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
                    f"{f.Asi_nec:.0f} mm² (etrierii preiau V_max / 2)")


def propune_etrieri(grinda: GrindaProiect, reguli: Reguli) -> list[EtrieriDeschidere]:
    """Etrierii pe toate deschiderile, cu armarea longitudinală din grindă."""
    out = []
    for i, d in enumerate(grinda.deschideri):
        et = d.eticheta or f"D{i + 1}"
        try:
            out.append(propune_deschidere(d.intrari, grinda.materiale, et, reguli, i, L0=d.lumina()))
        except DateInvalide as ex:
            out.append(EtrieriDeschidere(i, et, False, motiv="; ".join(ex.erori)))
    if reguli.etrieri_uniformi and len(out) > 1 and all(e.ok for e in out):
        # aceeași pereche (cea mai „grea”) și cel mai mic pas pe toată grinda
        ordine = _perechi(reguli)
        n, d = max(((e.ramuri, e.diametru) for e in out), key=lambda p: ordine.index(p) if p in ordine else -1)
        out = [propune_deschidere(x.intrari, grinda.materiale, x.eticheta or f"D{i + 1}", reguli, i, (n, d),
                                  L0=x.lumina())
               for i, x in enumerate(grinda.deschideri)]
        if all(e.ok for e in out):
            s = min(e.pas for e in out)
            for e in out:
                e.pas = s
                e.motiv += "; uniformizat pe grindă"
    return out


def aplica_etrieri(grinda: GrindaProiect, etrieri: list[EtrieriDeschidere]) -> None:
    for e in etrieri:
        if e.diametru is not None and (e.ok or e.V_Rd_s > 0):
            grinda.deschideri[e.deschidere].intrari["etrieri"] = [e.ca_lista()]
        grinda.deschideri[e.deschidere].intrari["inclinate"] = list(e.inclinate) if e.inclinate else None
