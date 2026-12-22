"""Geometria de armare a unei deschideri, în mm: reazemele, lumina, rândurile de bare."""

from __future__ import annotations

from .. import armare as arm
from ..date_intrare import E_IMPLICIT, etrieri_din_liste
from ..proiect import SECTIUNI, DeschidereProiect, GrindaProiect, configuratie, lungime_ax


class Geometrie:
    """`st_in` / `st_out`: cât intră reazemul stâng spre deschidere / dincolo de nod (la fel `dr_`)."""

    def __init__(self, d: DeschidereProiect, materiale: dict):
        x = d.intrari
        self.b, self.h, self.L = float(x["b"]), float(x["h"]), lungime_ax(x) * 1000
        self.arm = {k: configuratie(x, k) for k in SECTIUNI}
        self.etrieri = etrieri_din_liste(x.get("etrieri") or [])
        self.etrieri_zone = {z: etrieri_din_liste(v) for z, v in (x.get("etrieri_zone") or {}).items()}
        self.lungimi_zone = x.get("lungimi_zone") or {}
        self.Ow = max((e.diametru for v in (self.etrieri, *self.etrieri_zone.values()) for e in v), default=8.0)
        self.dc = x.get("dc", "")
        self.c_inf, self.c_sup = float(materiale.get("c_inf", 25)), float(materiale.get("c_sup", 25))
        self.e = float(materiale["e"]) if materiale.get("e") is not None else E_IMPLICIT
        self.tip_st, self.tip_dr = d.reazem_st.get("tip", "stâlp"), d.reazem_dr.get("tip", "stâlp")
        self.st_in, self.st_out = reazem_mm(d.reazem_st)
        self.dr_in, self.dr_out = reazem_mm(d.reazem_dr)
        self._lumina(d, x)
        self.inclinate, self.inclinate_capete = _inclinate(x, d.rezultat or {})

    def _lumina(self, d: DeschidereProiect, x: dict) -> None:
        """Zonele rigide declarate (ETABS sau lumina impusă) corectează cât intră reazemele în deschidere."""
        if d.etabs or x.get("L0") is not None or x.get("L_liber") is not None:
            rigid = self.L - d.lumina() * 1000
            zi, zj = x.get("zone_rigide") or (0, 0)
            if not zi + zj:
                zi, zj = self.st_in, self.dr_in
            if rigid > 1e-6 and zi + zj <= 0:
                raise ValueError("Lungimile declarate impun zone rigide, dar capetele sunt libere")
            self.st_in = rigid * zi / (zi + zj) if zi + zj else 0
            self.dr_in = rigid - self.st_in
        self.L0 = max(self.L - self.st_in - self.dr_in, 0.0)

    def fete(self, x0: float) -> tuple[float, float]:
        """Abscisele fețelor reazemelor, cu nodul din stânga la x0."""
        return x0 + self.st_in, x0 + self.L - self.dr_in

    def y_jos(self, rand: int, cfg) -> float:
        """Ordonata (de la fața de sus) a rândului `rand` (1, 2, …) al armăturii de jos."""
        return self.h - arm.y_randuri(cfg, self.c_inf, self.Ow, self.e)[rand - 1]

    def y_sus(self, rand: int, cfg) -> float:
        return arm.y_randuri(cfg, self.c_sup, self.Ow, self.e)[rand - 1]


def reazem_mm(r: dict) -> tuple[float, float]:
    """(spre deschidere, dincolo de nod) în mm; un reazem fără zone rigide se desenează de 250 mm."""
    if r.get("tip") == "liber":
        return 0.0, 0.0
    zona = float(r.get("zona") or 0) * 1000
    dincolo = float(r.get("dincolo", r.get("zona")) or 0) * 1000
    if zona + dincolo < 50:
        zona = dincolo = 125.0
    return zona, dincolo


def _inclinate(x: dict, rezultat: dict) -> tuple[tuple[int, float] | None, tuple[bool, bool]]:
    """Barele înclinate puse (n pe direcție, Ø) și capetele la care sunt necesare."""
    v = x.get("inclinate")
    try:
        puse = (int(v[0]), float(v[1])) if v and int(v[0]) > 0 else None
    except (TypeError, ValueError, IndexError):
        puse = None
    pachet = set(x.get("pachet_inclinate_capete") or ())
    return puse, tuple(bool(k in pachet or rezultat.get(f"inclinate_{k}", not pachet)) for k in ("st", "dr"))


def abscise(g: GrindaProiect, geo: list[Geometrie]) -> list[float]:
    """Abscisa nodului din stânga al fiecărei deschideri: pe lanț (`s0`), deci pereții dintre ele se văd."""
    out, x = [], 0.0
    for d, z in zip(g.deschideri, geo):
        x = d.s0 * 1000 if d.s0 is not None else x
        out.append(x)
        x += z.L
    return out
