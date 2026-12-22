"""Elevația grinzii fără texte: reazemele, betonul, barele și etrierii, pe toată grinda sau pe o deschidere.

`ansamblu` îi adaugă etichetele (suprascrie `eticheta`); `diagrame` o pune deasupra eforturilor, la aceeași abscisă.
"""

from __future__ import annotations

from ..proiect import GrindaProiect
from . import armatura as A
from .deschidere import fete_rand1_continuu
from .etichete import text_armare
from .geometrie import Geometrie, abscise
from .primitive import Plansa


class Elevatie:
    """Planșa și geometria deschiderilor `prima` … `ultima` − 1 (implicit toate)."""

    def __init__(self, g: GrindaProiect, vedere: str, scara: float | None = None, i: int | None = None,
                 sub_grinda: float = A.JOS_REAZEM):
        self.g, self.sub_grinda = g, sub_grinda
        self.prima, self.ultima = (0, len(g.deschideri)) if i is None else (i, i + 1)
        self.geo = [Geometrie(d, g.materiale) for d in g.deschideri]
        self.xs = abscise(g, self.geo)
        self.x_st, self.x_dr = self.xs[self.prima], self.xs[self.ultima - 1] + self.geo[self.ultima - 1].L
        self.k = scara or min(max((self.x_dr - self.x_st) / 7000, 1.0), 2.5)  # textul crește cu lungimea grinzii
        self.P = Plansa(vedere, self.k)
        self.h = max(z.h for z in self.geo[self.prima:self.ultima])
        self.comune: list[tuple[int, float]] = []  # (reazemul i, abscisa) cu armătura comună
        self.capete: list[tuple[int, str, float, str]] = []  # (deschiderea, fața, abscisa, ancora)

    @property
    def deschideri(self) -> range:
        return range(self.prima, self.ultima)

    @property
    def noduri(self) -> range:
        return range(self.prima, self.ultima + 1)

    def vecine(self, i: int) -> tuple[Geometrie | None, Geometrie | None]:
        """Deschiderile din stânga și din dreapta nodului i, dintre cele desenate."""
        return (self.geo[i - 1] if i > self.prima else None), (self.geo[i] if i < self.ultima else None)

    def fete(self, i: int) -> tuple[float, float]:
        """Abscisele fețelor între care e lumina deschiderii i."""
        return self.geo[i].fete(self.xs[i])

    def eticheta(self, i: int, fata: str, text: str, x: float, ancora: str, *, calareti: bool = False) -> None:
        """Textul armăturii de sus de pe o față; elevația simplă nu îl scrie."""

    # -------------------------------------------------------- părțile

    def reazeme(self) -> None:
        """Un reazem interior e un singur dreptunghi, între fețele deschiderilor vecine (și un perete traversat)."""
        def pune(x1: float, x2: float, tip: str, i: int) -> None:
            A.reazem(self.P, x1, x2, self.h, tip, f"reazem-{i}", self.sub_grinda)

        for i in self.noduri:
            st, dr = self.vecine(i)
            nod_st = self.xs[i - 1] + st.L if st else 0.0
            nod_dr = self.xs[i] if dr else 0.0
            if st and dr and st.tip_dr == dr.tip_st and nod_dr - nod_st <= st.dr_out + dr.st_out + 1:
                pune(nod_st - st.dr_in, nod_dr + dr.st_in, st.tip_dr, i)
                continue
            if st:
                pune(nod_st - st.dr_in, nod_st + st.dr_out, st.tip_dr, i)
            if dr:
                pune(nod_dr - dr.st_out, nod_dr + dr.st_in, dr.tip_st, i)

    def corp(self, i: int) -> None:
        """Betonul, zonele active, etrierii, barele de jos și cele înclinate ale unei deschideri."""
        P, x0, z = self.P, self.xs[i], self.geo[i]
        f_st, f_dr = self.fete(i)
        A.beton(P, i, f_st, f_dr, z.h)
        A.zone(P, i, f_st, f_dr, z.h, x0 - z.st_out, x0 + z.L + z.dr_out)
        A.etrieri(P, z, i, f_st, f_dr)
        A.bare_jos(P, z, i, x0)
        A.bare_inclinate(P, z, i, f_st, f_dr)

    def reazem(self, i: int) -> None:
        """Barele de pe reazemul dintre deschiderile i − 1 și i (sau de la un capăt al grinzii)."""
        st, dr = self.vecine(i)
        f_st = self.fete(i - 1)[1] if st else 0.0
        f_dr = self.fete(i)[0] if dr else 0.0
        if st and dr and self._comun(i, st, dr, f_st, f_dr):
            return
        for z, j, fata, x, ancora in ((st, i - 1, "dr", f_st - 40, "dreapta"), (dr, i, "st", f_dr + 40, "stanga")):
            if z is not None:
                trece = not (st and dr) and fata in fete_rand1_continuu(self.g, j)
                A.bare_reazem(self.P, z, j, fata, f_st if fata == "dr" else f_dr, continua_rand1=trece)
                self.eticheta(j, fata, text_armare(z.arm[fata]), x, ancora)
                self.capete.append((j, fata, x, ancora))

    def _comun(self, i: int, st: Geometrie, dr: Geometrie, f_st: float, f_dr: float) -> bool:
        """Armătura comună peste reazem: toată, sau numai rândul 1 cu călăreți pe fiecare parte."""
        d, a, b = self.g.deschideri[i], st.arm["dr"], dr.arm["st"]
        rand1 = d.rand1_comun_cu_precedenta
        if not ((self.g.armare_continua or rand1) and not d.separata_de_precedenta and a and b
                and (a[0] == b[0] if rand1 else a == b)):
            return False
        A.bare_comune(self.P, st, dr, i, f_st, f_dr, 1 if rand1 else len(a))
        cx = (f_st + f_dr) / 2
        self.eticheta(i, "st", f"{text_armare(a[:1])} continuu" if rand1 else text_armare(a), cx, "centru")
        if rand1:
            for z, j, fata, x, spre in ((st, i - 1, "dr", f_st, -1), (dr, i, "st", f_dr, 1)):
                if len(z.arm[fata]) > 1:
                    A.bare_reazem(self.P, z, j, fata, x, primul_rand=2)
                    self.eticheta(j, fata, f"D{j + 1} +{text_armare(z.arm[fata][1:])} călăreți", x + spre * 40,
                                  "dreapta" if spre < 0 else "stanga", calareti=True)
        self.comune.append((i, cx))
        return True
