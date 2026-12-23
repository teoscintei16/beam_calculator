"""Grinda continuă întreagă: deschiderile la abscisa lor pe lanț, barele continue peste reazemele interioare (și prin
pereții traversați) când armătura e aceeași, etrierii, rapoartele, redistribuirile și cotele."""

from __future__ import annotations

from ..proiect import GrindaProiect
from . import armatura as A
from . import redistribuiri
from .asezare import Asezare
from .elevatie import Elevatie
from .etichete import (
    NOTA, TEXT, TEXT_MIC, raport_sectiune, redistribuire_sectiune, text_armare, linii_etrieri,
)
from .primitive import O_COTE, O_RAPOARTE, O_SAGETI, Desen, Plansa, cheie, cutie, muta


class _Ansamblu(Elevatie):
    """Elevația cu etichete: ține minte locurile ocupate deasupra și dedesubt."""

    def __init__(self, g: GrindaProiect, scara: float | None):
        super().__init__(g, "ansamblu", scara)
        self.reazeme()
        self.sus, self.jos = (Asezare(self.k, sens, self.P.reazeme()) for sens in (-1, +1))

    def deschidere(self, i: int) -> None:
        P, k, z, (f_st, f_dr) = self.P, self.k, self.geo[i], self.fete(i)
        d, cx = self.g.deschideri[i], (f_st + f_dr) / 2
        self.corp(i)
        # rândurile rămân împreună: dacă unul nu încape între reazeme, coboară toate sub ele
        randuri = [P.text(f"jos: {text_armare(z.arm['jos'])}", cx, z.h + 170 * k, TEXT_MIC, "centru",
                          strat="armare", aldin=True, id_=f"text-{i}-jos", tinta=cheie("armare", i, "jos"))]
        r = raport_sectiune(d.rezultat, "jos", "M_Rd / M_Ed = ")
        if r:
            randuri.append(self._raport(r, i, "jos", cx, z.h + 300 * k, "centru"))
        y = z.h + 420 * k
        for text in linii_etrieri(d.intrari):
            randuri.append(P.text(text, cx, y, TEXT_MIC * 0.9, "centru", strat="etrieri",
                                  id_=f"text-{i}-etrieri", tinta=cheie("etrieri", i)))
            y += 120 * k
        if z.inclinate:
            randuri.append(P.text(f"{z.inclinate[0]}Ø{z.inclinate[1]:g} înclinate / dir.", cx, y, TEXT_MIC * 0.9,
                                  "centru", strat="inclinate", id_=f"text-{i}-inclinate", tinta=cheie("inclinate", i)))
        self.jos.pune(*randuri)

    def eticheta(self, i: int, fata: str, text: str, x: float, ancora: str, *, calareti: bool = False) -> None:
        y = -A.SUS_REAZEM - 80 * self.k if ancora == "centru" else -170 * self.k  # pe reazem: deasupra lui
        self.sus.pune(self.P.text(text, x, y, TEXT_MIC, ancora, strat="armare", aldin=True,
                                  id_=f"text-{i}-{fata}" + ("-calareti" if calareti else ""),
                                  tinta=cheie("armare", i, fata)))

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
    nume = g.titlu_complet + (f" · etaj {g.etaj}" if g.etaj else "")
    if not g.deschideri:
        P = Plansa("ansamblu")
        P.text("Grinda nu are deschideri.", 0, 0, TEXT, rol="nota")
        return P.desen(nume)
    a = _Ansamblu(g, scara)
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
