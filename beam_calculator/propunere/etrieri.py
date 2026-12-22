"""Propune etrieri cu două ramuri pe set, cu pași separați la reazeme și în câmp."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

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


def pasi_permisi(reguli: Reguli) -> list[float]:
    """Pașii permiși de proiectant (implicit 100, 150, 200), de la cel mai rar la cel mai des."""
    return sorted({float(p) for p in reguli.etrieri_pasi if p > 0}, reverse=True)


def pasi_reazem(s_max: float, reguli: Reguli) -> list[float]:
    """Pașii încercați la reazem, de la cel mai rar la cel mai des: pașii permiși ≤ s_max. Dacă s_max e sub cel mai
    des pas permis (ex. 7·Φ14 = 98 mm < 100), doar cel mai des pas permis (decizia proiectantului, 08.12.2026: mai
    bine Φ10/100 + Φ10/100 decât Φ10/75); propunerea o semnalează."""
    pasi = pasi_permisi(reguli)
    return [p for p in pasi if p <= s_max + 1e-9] or pasi[-1:]


def ordinea_etrierilor(reguli: Reguli, bare1: int, diam_min: float, s_max: float) -> list[tuple[tuple[float, ...], float]]:
    """Configurațiile în ordinea încercării: (diametrele seturilor, pasul la reazem). Un set = două ramuri.

    Primul set: Φ mic la toți pașii (de la cel mai rar), apoi Φ următor la toți pașii … Când nici Φ maxim la pasul
    cel mai des nu ajunge, se adaugă un set, iar de la Φ mic, cu pasul primului set; la fel pentru seturile următoare."""
    diametre = sorted({float(d) for d in reguli.etrieri_diametre if d >= diam_min - 1e-9})
    pasi = pasi_reazem(s_max, reguli)
    if not diametre or not pasi:
        return []
    seturi_max = int(reguli.etrieri_seturi_max)
    if reguli.etrieri_ramuri_max_bare:
        seturi_max = min(seturi_max, max(1, bare1 // 2))  # fiecare ramură prinde o bară din rândul 1
    out = [((d,), s) for d in diametre for s in pasi]
    baza, s = (diametre[-1],), pasi[-1]
    for _ in range(2, seturi_max + 1):
        out += [(baza + (d,), s) for d in diametre]
        baza = baza + (diametre[-1],)
    return out


def pasi_camp(s: float, s_camp_max: float, reguli: Reguli) -> list[float]:
    """Pașii încercați în câmp, de la cel mai rar: pașii permiși între pasul de la reazem și min(factor × reazem,
    0.75·d); pasul de la reazem e mereu ultimul."""
    sus = min(reguli.etrieri_camp_factor * s, s_camp_max) + 1e-9
    return [p for p in pasi_permisi(reguli) if s + 1e-9 < p <= sus] + [s]


def propune_deschidere(intrari: dict, materiale: dict, eticheta: str, reguli: Reguli, i: int = 0,
                       L0: float | None = None, *, impuse: list[list] | None = None) -> EtrieriDeschidere:
    """Prima configurație din `ordinea_etrierilor` care preia forța la reazeme, cu pasul din câmp cel mai rar care
    preia forța din câmp (vezi `pasi_camp`)."""
    s_max, expl = pas_maxim(intrari, reguli)
    configuratii = [configuratie(intrari, k) for k in ("jos", "st", "dr")]
    bare1 = min((arm.bare_rand(cfg[0]) for cfg in configuratii if cfg), default=2)
    diam_min = reguli.etrieri_raport_dbL * max(arm.diametru_max(cfg) for cfg in configuratii)

    def verifica(liste: list[list], limita_respectata: bool) -> EtrieriDeschidere:
        r = calculeaza(date_grinda({**intrari, "etrieri": liste}, materiale, eticheta, L0))
        f = r.forte_taietoare
        e = EtrieriDeschidere(i, eticheta, f.ok_etrieri and limita_respectata, max(s[0] for s in liste),
                              min(s[1] for s in liste), 2 * len(liste), f.V_etr, f.V_Rd_s, s_max,
                              f"V_etr = {f.V_etr:.1f} kN, V_Rd,s = {f.V_Rd_s:.1f} kN; pas maxim la reazem {expl}",
                              seturi=liste, zone=f.etrieri_zone)
        if e.pas > s_max + 1e-9:
            e.motiv += (f"; ATENȚIE: pasul {e.pas:g} mm depășește pasul maxim din zona critică ({s_max:.0f} mm), "
                        "ales de proiectant în locul unui pas mai des; un Φl,min mai mare îl face admis")
        _cu_inclinate(e, f, reguli)
        return e

    if intrari.get("etrieri_zone"):
        date = date_grinda(intrari, materiale, eticheta, L0)
        p_max = all(s.pas <= s_max + 1e-9 for zona in ("I", "J") for s in date.etrieri_in_zona(zona))
        e = verifica(intrari["etrieri"], p_max)
        e.motiv += "; seturile declarate pe zone au fost păstrate"
        return e

    if impuse is not None:
        etrieri = etrieri_din_liste(impuse)
        admise = {float(d) for d in reguli.etrieri_diametre if d >= diam_min - 1e-9}
        if any(s.diametru not in admise for s in etrieri) or len(etrieri) > max(
                1, min(reguli.etrieri_seturi_max, bare1 // 2 if reguli.etrieri_ramuri_max_bare else 99)):
            return EtrieriDeschidere(i, eticheta, False, motiv="configurația uniformă nu încape în regulile deschiderii")
        return verifica(impuse, all(s.pas <= s_max + 1e-9 for s in etrieri))

    ordine = ordinea_etrierilor(reguli, bare1, diam_min, s_max)
    if not ordine:
        return EtrieriDeschidere(i, eticheta, False, s_max=s_max,
                                 motiv=f"niciun diametru de etrier admis sau pas posibil; pas maxim {expl}")
    s_camp_max = None
    for diametre, s in ordine:
        liste = [SetEtrieri(d, s, 2, s).ca_lista() for d in diametre]  # pasul din câmp, explicit
        try:
            e = verifica(liste, True)
        except DateInvalide:
            continue
        if e.Asi_nec is not None and e.inclinate is None:
            return e  # barele înclinate necesare nu încap: niciun etrier nu rezolvă (motivul e completat)
        if any(e.zone[z]["V_Rd_s"] + 1e-9 < e.zone[z]["V_etr"] for z in ("st", "dr")):
            continue
        if "camp" not in e.zone:
            return e  # fără zonă de câmp (zonele de reazem acoperă lumina)
        if s_camp_max is None:
            d_min = calculeaza(date_grinda({**intrari, "etrieri": liste}, materiale, eticheta, L0)).forte_taietoare.d_min
            s_camp_max = 0.75 * d_min  # SR EN 1992-1-1, 9.2.2 (6)
        for c in pasi_camp(s, s_camp_max, reguli):
            try:
                ec = verifica([SetEtrieri(d, s, 2, c).ca_lista() for d in diametre], True)
            except DateInvalide:
                continue
            if ec.ok:
                if c < pasi_camp(s, s_camp_max, reguli)[0]:
                    ec.motiv += f"; în câmp pas {c:g} mm (pașii mai rari nu preiau forța din câmp)"
                return ec
    return EtrieriDeschidere(i, eticheta, False, s_max=s_max,
                             motiv=f"nici {' + '.join(f'Φ{d:g}' for d in ordine[-1][0])}/{ordine[-1][1]:g} "
                                   f"({2 * len(ordine[-1][0])} ramuri) nu ajunge; pas maxim {expl}")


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


def propune_etrieri(grinda: GrindaProiect, reguli: Reguli, memorie: dict | None = None) -> list[EtrieriDeschidere]:
    """Etrierii pe toate deschiderile, cu armarea longitudinală din grindă. `memorie`: rezultatele deschiderilor
    deja calculate, pentru soluții ale aceleiași grinzi care diferă numai prin armarea longitudinală."""
    memorie = {} if memorie is None else memorie

    def deschidere(i: int, impuse: list[list] | None = None) -> EtrieriDeschidere:
        d = grinda.deschideri[i]
        cheie = (i, repr(impuse), *(configuratie(d.intrari, k) for k in ("jos", "st", "dr")))
        if cheie not in memorie:
            et = d.eticheta or f"D{i + 1}"
            try:
                memorie[cheie] = propune_deschidere(d.intrari, grinda.materiale, et, reguli, i, L0=d.lumina(),
                                                    impuse=impuse)
            except DateInvalide as ex:
                if impuse is not None:
                    raise
                memorie[cheie] = EtrieriDeschidere(i, et, False, motiv="; ".join(ex.erori))
        return deepcopy(memorie[cheie])

    out = [deschidere(i) for i in range(len(grinda.deschideri))]
    if (reguli.etrieri_uniformi and len(out) > 1 and all(e.ok for e in out)
            and not any(d.intrari.get("etrieri_zone") for d in grinda.deschideri)):
        # Uniformizarea folosește un pachet verificat din soluțiile deschiderilor, cu pașii minimi.
        cea_mai_densa = max(out, key=lambda e: sum(s.diametru ** 2 / s.pas for s in etrieri_din_liste(e.seturi)))
        s = min(r[1] for e in out for r in e.seturi)
        c = min(r[3] for e in out for r in e.seturi)
        pachet = [[r[0], s, 2, c] for r in cea_mai_densa.seturi]
        out = [deschidere(i, pachet) for i in range(len(grinda.deschideri))]
    return out


def aplica_etrieri(grinda: GrindaProiect, etrieri: list[EtrieriDeschidere]) -> None:
    for e in etrieri:
        if e.ok:
            intrari = grinda.deschideri[e.deschidere].intrari
            intrari["etrieri"] = deepcopy(e.seturi)
            intrari["inclinate"] = list(e.inclinate) if e.inclinate else None
