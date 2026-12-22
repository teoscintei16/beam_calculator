"""Grinda continuă întreagă: deschiderile la abscisa lor pe lanț, barele continue peste reazemele interioare (și prin
pereții traversați) când armătura e aceeași, etrierii, rapoartele, redistribuirile și cotele."""

from __future__ import annotations

from ..proiect import GrindaProiect
from . import armatura as A
from . import redistribuiri
from .asezare import Asezare
from .etichete import (
    NOTA, TEXT, TEXT_MIC, raport_sectiune, redistribuire_sectiune, text_armare, linii_etrieri,
)
from .geometrie import Geometrie, abscise
from .primitive import O_COTE, O_RAPOARTE, O_SAGETI, Desen, Plansa, cheie, cutie, muta


class _Ansamblu:
    """Starea desenării: planșa, geometria deschiderilor și locurile ocupate deasupra și dedesubt."""

    def __init__(self, g: GrindaProiect, scara: float | None):
        self.g = g
        self.geo = [Geometrie(d, g.materiale) for d in g.deschideri]
        self.xs = abscise(g, self.geo)
        self.x_st, self.x_dr = self.xs[0], self.xs[-1] + self.geo[-1].L
        self.k = scara or min(max((self.x_dr - self.x_st) / 7000, 1.0), 2.5)  # textul crește cu lungimea grinzii
        self.P = Plansa("ansamblu", self.k)
        self.h = max(z.h for z in self.geo)
        self.sus, self.jos = Asezare(self.k), Asezare(self.k, +1)
        self.comune: list[tuple[int, float]] = []  # (reazemul i, abscisa) cu armătura comună
        self.capete: list[tuple[int, str, float, str]] = []  # (deschiderea, fața, abscisa, ancora)

    # -------------------------------------------------------- grinda

    def reazeme(self) -> None:
        """Un reazem interior e un singur dreptunghi, între fețele deschiderilor vecine (și un perete traversat)."""
        n = len(self.geo)
        for i in range(n + 1):
            st, dr = self.geo[i - 1] if i else None, self.geo[i] if i < n else None
            nod_st = self.xs[i - 1] + st.L if st else 0.0
            nod_dr = self.xs[i] if dr else 0.0
            if st and dr and st.tip_dr == dr.tip_st and nod_dr - nod_st <= st.dr_out + dr.st_out + 1:
                A.reazem(self.P, nod_st - st.dr_in, nod_dr + dr.st_in, self.h, st.tip_dr, f"reazem-{i}")
                continue
            if st:
                A.reazem(self.P, nod_st - st.dr_in, nod_st + st.dr_out, self.h, st.tip_dr, f"reazem-{i}")
            if dr:
                A.reazem(self.P, nod_dr - dr.st_out, nod_dr + dr.st_in, self.h, dr.tip_st, f"reazem-{i}")

    def deschidere(self, i: int) -> None:
        P, k, x0, z = self.P, self.k, self.xs[i], self.geo[i]
        f_st, f_dr = z.fete(x0)
        d, cx = self.g.deschideri[i], (f_st + f_dr) / 2
        A.beton(P, i, f_st, f_dr, z.h)
        A.zone(P, i, f_st, f_dr, z.h, x0 - z.st_out, x0 + z.L + z.dr_out)
        A.etrieri(P, z, i, f_st, f_dr)
        A.bare_jos(P, z, i, x0)
        A.bare_inclinate(P, z, i, f_st, f_dr)
        self.jos.pune(P.text(f"jos: {text_armare(z.arm['jos'])}", cx, z.h + 170 * k, TEXT_MIC, "centru",
                             strat="armare", aldin=True, id_=f"text-{i}-jos", tinta=cheie("armare", i, "jos")))
        r = raport_sectiune(d.rezultat, "jos", "M_Rd / M_Ed = ")
        if r:
            self.jos.pune(self._raport(r, i, "jos", cx, z.h + 300 * k, "centru"))
        for text in linii_etrieri(d.intrari):
            self.jos.pune(P.text(text, cx, z.h + 420 * k, TEXT_MIC * 0.9, "centru", strat="etrieri",
                                 id_=f"text-{i}-etrieri", tinta=cheie("etrieri", i)))
        if z.inclinate:
            self.jos.pune(P.text(f"{z.inclinate[0]}Ø{z.inclinate[1]:g} înclinate / dir.", cx, z.h + 540 * k,
                                 TEXT_MIC * 0.9, "centru", strat="inclinate", id_=f"text-{i}-inclinate",
                                 tinta=cheie("inclinate", i)))

    # -------------------------------------------------------- armătura de sus

    def _eticheta(self, i: int, fata: str, text: str, x: float, ancora: str) -> None:
        y = -A.SUS_REAZEM - 80 * self.k if ancora == "centru" else -170 * self.k  # pe reazem: deasupra lui
        self.sus.pune(self.P.text(text, x, y, TEXT_MIC, ancora, strat="armare", aldin=True,
                                  id_=f"text-{i}-{fata}", tinta=cheie("armare", i, fata)))

    def reazem(self, i: int) -> None:
        """Barele de pe reazemul dintre deschiderile i − 1 și i (sau de la un capăt al grinzii)."""
        n = len(self.geo)
        st, dr = self.geo[i - 1] if i > 0 else None, self.geo[i] if i < n else None
        f_st = self.xs[i - 1] + st.L - st.dr_in if st else 0.0
        f_dr = self.xs[i] + dr.st_in if dr else 0.0
        if st and dr and self._comun(i, st, dr, f_st, f_dr):
            return
        for z, j, fata, x, ancora in ((st, i - 1, "dr", f_st - 40, "dreapta"), (dr, i, "st", f_dr + 40, "stanga")):
            if z is not None:
                A.bare_reazem(self.P, z, j, fata, f_st if fata == "dr" else f_dr)
                self._eticheta(j, fata, text_armare(z.arm[fata]), x, ancora)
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
        self._eticheta(i, "st", f"{text_armare(a[:1])} continuu" if rand1 else text_armare(a), cx, "centru")
        if rand1:
            for z, j, fata, x, spre in ((st, i - 1, "dr", f_st, -1), (dr, i, "st", f_dr, 1)):
                if len(z.arm[fata]) > 1:
                    A.bare_reazem(self.P, z, j, fata, x, primul_rand=2)
                    self.sus.pune(self.P.text(f"D{j + 1} +{text_armare(z.arm[fata][1:])} călăreți", x + spre * 40,
                                              -170 * self.k, TEXT_MIC, "dreapta" if spre < 0 else "stanga",
                                              strat="armare", aldin=True, id_=f"text-{j}-{fata}-calareti",
                                              tinta=cheie("armare", j, fata)))
        self.comune.append((i, cx))
        return True

    # -------------------------------------------------------- rapoarte

    def _raport(self, r: dict, i: int, fata: str, x: float, y: float, ancora: str) -> dict:
        return self.P.text(r["text"], x, y, TEXT_MIC, ancora, strat="rapoarte", rol="raport", ordine=O_RAPOARTE,
                           stare=r["stare"], numar=r["numar"], aldin=True, id_=f"raport-{i}-{fata}",
                           tinta=cheie("raport", i, fata))

    def rapoarte(self) -> None:
        """Întâi pe reazemele comune (de ele țin săgețile redistribuirii), apoi la capete, apoi săgețile."""
        g, k, y, sageti = self.g, self.k, -310 * self.k, []
        for i, cx in self.comune:
            st, dr = g.deschideri[i - 1], g.deschideri[i]
            r_st = raport_sectiune(st.rezultat, "dr", f"D{st.index}: ")
            r_dr = raport_sectiune(dr.rezultat, "st", f"D{dr.index}: ")
            if not (r_st or r_dr):
                continue
            t_st = self._raport(r_st, i - 1, "dr", cx - 40 * k, y, "dreapta") if r_st else None
            t_dr = self._raport(r_dr, i, "st", cx + 40 * k, y, "stanga") if r_dr else None
            bara = self.P.text("|", cx, y, TEXT_MIC, "centru", strat="rapoarte", rol="separator", ordine=O_RAPOARTE)
            self.sus.pune(bara, t_st, t_dr)
            red = redistribuire_sectiune(st.rezultat, "dr")
            if red and not red.get("manual") and t_st and t_dr:
                sageti.append((i, red, t_st, t_dr))
        for i, fata, x, ancora in self.capete:
            d = g.deschideri[i]
            r = raport_sectiune(d.rezultat, fata, f"D{d.index}: ")
            if r:
                self.sus.pune(self._raport(r, i, fata, x, y, ancora))
        for s in sageti:
            self._sageata_comuna(*s)

    def _sageata_comuna(self, i: int, red: dict, t_st: dict, t_dr: dict) -> None:
        """De la fața care preia la cea care cedează, cu ΔM deasupra."""
        a, b, k = cutie(t_st), cutie(t_dr), self.k
        xa, xb = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2
        x1, x2 = (xa, xb) if red["rol"] == "preia" else (xb, xa)
        y = min(a[1], b[1]) - 30 * k
        self.sus.pune(self.P.sageata((x1, y), ((x1 + x2) / 2, y - 220 * k), (x2, y), f"ΔM = {red['deficit']:.1f} kNm",
                                     TEXT_MIC * 0.9 * k, 9 * k, stare="redistribuire", id_=f"comun-{i}"))

    # -------------------------------------------------------- nume, cote, titlu

    def cote(self) -> None:
        P, k = self.P, self.k
        y = max(self.h + A.JOS_REAZEM + 250, self.jos.jos + 260 * k)
        for i, (x0, z) in enumerate(zip(self.xs, self.geo)):
            P.cota(x0, x0 + z.L, y, f"{z.L / 1000:.3f} m", TEXT_MIC, id_=f"cota-{i}")
        y += 310 * k
        if len(self.geo) > 1:
            P.cota(self.x_st, self.x_dr, y, f"L total = {(self.x_dr - self.x_st) / 1000:.3f} m", TEXT_MIC,
                   id_="cota-total")
        self.y_jos = y

    def nume(self) -> None:
        """Numele deschiderilor, pe un singur rând, deasupra tuturor etichetelor."""
        y = min(self.sus.sus, -A.SUS_REAZEM) - 100 * self.k
        for d, x0, z in zip(self.g.deschideri, self.xs, self.geo):
            f_st, f_dr = z.fete(x0)
            text = f"D{d.index}" + (f" · {d.eticheta}" if d.eticheta != f"D{d.index}" else "")
            self.sus.pune(self.P.text(text, (f_st + f_dr) / 2, y, TEXT, "centru",
                                      rol="titlu", aldin=True, id_=f"nume-{d.index}"))

    def titlu(self, titlu: str) -> None:
        P, k, stanga = self.P, self.k, self.x_st - self.geo[0].st_out
        y = min(self.sus.sus, -A.SUS_REAZEM - 200 * k)
        if any(d.rezultat for d in self.g.deschideri):
            y -= 140 * k
            t = P.text("Deasupra reazemelor și sub câmpuri: M_Rd / M_Ed din ultimul calcul, pe deschideri.", stanga, y,
                       TEXT_MIC * 0.9, rol="nota", ordine=O_COTE, id_="legenda")
            if any(redistribuire_sectiune(d.rezultat, f) for d in self.g.deschideri for f in ("st", "dr")):
                r = P.text("⇄ = redistribuit (fața slabă ajunge la 1.00, cealaltă preia ΔM).", stanga, y,
                           TEXT_MIC * 0.9, strat="redistribuire", rol="nota", ordine=O_SAGETI, stare="redistribuire",
                           id_="legenda-redistribuire")
                muta(r, cutie(t)[2] - stanga + 60 * k, 0)
        P.text(titlu, stanga, y - 180 * k, TEXT * 1.4, rol="titlu", aldin=True, id_="titlu")
        P.text(NOTA, stanga, self.y_jos + 300 * k, TEXT_MIC * 0.9, rol="nota", ordine=O_COTE, id_="nota")


def ansamblu(g: GrindaProiect, transferuri=(), *, titlu: bool = True, scara: float | None = None) -> Desen:
    """Desenul întregii grinzi. `transferuri`: rezultatul `redistribuire.analizeaza`, pentru ΔM al săgeților alese;
    `titlu` = False: fără titlu, legendă și notă (ecranul le are în altă parte);
    `scara` = mărimea textelor (implicit după lungimea grinzii)."""
    nume = g.titlu + (f" · etaj {g.etaj}" if g.etaj else "")
    if not g.deschideri:
        P = Plansa("ansamblu")
        P.text("Grinda nu are deschideri.", 0, 0, TEXT, rol="nota")
        return P.desen(nume)
    a = _Ansamblu(g, scara)
    a.reazeme()
    for i in range(len(a.geo)):
        a.deschidere(i)
    for i in range(len(a.geo) + 1):
        a.reazem(i)
    a.rapoarte()
    redistribuiri.deseneaza(a.P, a.sus, g, range(len(a.geo)), transferuri)
    a.nume()
    a.cote()
    if titlu:
        a.titlu(nume)
    return a.P.desen(nume)
