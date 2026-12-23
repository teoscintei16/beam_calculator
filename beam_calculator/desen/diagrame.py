"""Diagramele de eforturi sub elevația grinzii, la aceeași abscisă: M și V față de capacitate.

Momentele se desenează pe fibra întinsă (negative sus). M_Rd și rapoartele vin din rezultatul salvat, curbele și forța
tăietoare din `curbe`. Ce nu există în calcul nu se desenează: capacitatea de sus dincolo de barele desenate, V_G
fără stații.
"""

from __future__ import annotations

from ..proiect import GrindaProiect
from ..redistribuire_camp import citeste as redistribuire_camp
from ..schite_redistribuire import momente_deschidere
from .asezare import Asezare
from .armatura import SUS_REAZEM
from .curbe import TREIME, Infasuratoare, cu_capacitatea, infasuratoare, peste, zone_taiere
from .elevatie import Elevatie
from .etichete import TEXT, TEXT_MIC, latime_text, raport_sectiune, redistribuire_sectiune, sectiune_rezultat
from .primitive import O_BETON, O_ETICHETE, O_ETRIERI, O_RAPOARTE, O_SAGETI, O_SUS, Desen, Plansa, Punct, cheie

INALTIME_M, INALTIME_V = 1200.0, 700.0  # mm în desen, la grinzile de cel mult 7 m; cresc cu lungimea
SUB_GRINDA = 150.0  # mm, cât se vede reazemul sub grindă
SUBTIRE, GROASA = 9.0, 20.0
NOTA_BARE = ("Valorile scrise sunt cele folosite în calcul. Barele de sus sunt desenate schematic pe L₀/3; dincolo de "
             "ele M_Rd nu e calculat.")
NOTA_FORMA = "Forma momentelor e aproximată prin cele trei valori din calcul."
NOTA_VARF = ("Hașurat, cu raport verificat: lângă reazem ETABS dă un moment mai mare decât la capătul grinzii, de unde ia "
             "calculul valoarea.")
NOTA_INCLINATE = "Unde lucrează barele înclinate, V_etr = V_Ed / 2."
NOTA_V_G = "V_G pe lungime lipsește: se vede numai V_etr."
_TREPTE = (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)


def _rotund(v: float) -> float:
    """Capătul scării, în trepte: schimbarea barelor mută linia capacității, nu toată diagrama."""
    if v <= 0:
        return 0.0
    p = 10.0 ** (len(str(int(v))) - 1)
    return next(t * p for t in _TREPTE if v <= t * p + 1e-9)


# ---------------------------------------------------------------- desenul


class _Eforturi(Elevatie):
    """`cu_V`: scrie și valorile forței tăietoare, nu numai raportul (pe ecran, toată grinda le arată la cursor)."""

    def __init__(self, g: GrindaProiect, i: int | None, scara: float | None, cu_V: bool):
        super().__init__(g, "eforturi", scara, i, SUB_GRINDA)
        self.cu_V = cu_V
        self.marire = min(max((self.x_dr - self.x_st) / 7000, 1.0), 2.5)
        self.stanga = self.x_st - self.geo[self.prima].st_out
        self.y = self.h + SUB_GRINDA + 60 * self.k
        self.note: list[str] = [NOTA_BARE]
        self.legenda: dict[str, dict] = {}

    def x(self, i: int, rel: float) -> float:
        a, b = self.fete(i)
        return a + (b - a) * rel

    def _titlu(self, text: str, y: float) -> None:
        self.P.text(text, self.stanga - 80, y, TEXT, "dreapta", rol="titlu", aldin=True, id_=f"titlu-{text[0]}")

    def _axa(self, i: int, y: float, nume: str) -> None:
        f_st, f_dr = self.fete(i)
        self.P.curba([(f_st, y), (f_dr, y)], 6, "eforturi", O_BETON, id_=f"axa-{nume}-{i}")

    def _nota(self, text: str) -> None:
        if text not in self.note:
            self.note.append(text)

    def _curba(self, i: int, puncte: list[Punct], y0: float, scara: float, grosime: float, strat: str, ordine: int,
               id_: str, **o) -> None:
        self.P.curba([(self.x(i, x), y0 + v * scara) for x, v in puncte], grosime * self.marire, strat, ordine, id_=id_,
                     **o)

    def _bloc(self, i: int, unde: str, randuri: list[str], raport: dict | None, id_: str, tinta: dict) -> list[dict]:
        """Valorile unei secțiuni, unele sub altele, cu raportul dedesubt; primul rând e la y = 0."""
        f_st, f_dr = self.fete(i)
        x, ancora = {"st": (f_st + 40, "stanga"), "dr": (f_dr - 40, "dreapta")}.get(unde, ((f_st + f_dr) / 2, "centru"))
        pas = 125 * self.k
        out = [self.P.text(t, x, nr * pas, TEXT_MIC, ancora, strat="eforturi" if nr == 0 else "capacitate",
                           id_=f"valoare-{id_}-{nr}") for nr, t in enumerate(randuri)]
        if raport:
            out.append(self.P.text(raport["text"], x, len(randuri) * pas, TEXT_MIC, ancora, strat="rapoarte",
                                   rol="raport", ordine=O_RAPOARTE, stare=raport["stare"], numar=raport["numar"], aldin=True,
                                   id_=f"raport-{id_}", tinta=tinta))
        return out

    def _aseaza(self, blocuri: list[list[dict]]) -> None:
        """Blocurile pe un rând de la `self.y` în jos; cele care s-ar atinge coboară. `self.y` trece sub ele."""
        a = Asezare(self.k, +1)
        for b in filter(None, blocuri):
            for e in b:
                e["y"] = round(e["y"] + self.y + 60 * self.k, 2)
            a.pune(*b)
        if a.ocupate:
            self.y = a.jos + 40 * self.k

    # -------------------------------------------------------- momente

    def momente(self) -> None:
        g, H = self.g, INALTIME_M * self.marire
        curbe = {i: infasuratoare(g.deschideri[i]) for i in self.deschideri}
        inainte = {i: infasuratoare(g.deschideri[i], False)[0] for i in self.deschideri
                   if redistribuire_camp(g.deschideri[i].intrari)}
        if any(aproximata for _, aproximata in curbe.values()):
            self._nota(NOTA_FORMA)
        M_Rd = {i: {k: sectiune_rezultat(g.deschideri[i].rezultat, k).get("M_Rd") for k in ("st", "jos", "dr")}
                for i in self.deschideri}
        toate = [p for c, _ in curbe.values() for p in c] + [p for c in inainte.values() for p in c]
        sus = _rotund(max([-p[2] for p in toate] + [r[k] or 0 for r in M_Rd.values() for k in ("st", "dr")]))
        jos = _rotund(max([p[1] for p in toate] + [r["jos"] or 0 for r in M_Rd.values()]))
        scara = H / ((sus + jos) or 1.0)

        self._aseaza([self._valori(i, k, M_Rd[i][k]) for i in self.deschideri for k in ("st", "dr")])
        y1, y0 = self.y, self.y + sus * scara
        y2 = y0 + jos * scara
        self._titlu("M, kNm", y0)
        for i in self.deschideri:
            self._moment(i, curbe[i][0], inainte.get(i), M_Rd[i], y0, scara, (y1, y2))
        self.y = y2
        self._aseaza([self._valori(i, "jos", M_Rd[i]["jos"]) for i in self.deschideri])

    def _valori(self, i: int, k: str, M_Rd: float | None) -> list[dict]:
        d = self.g.deschideri[i]
        M = momente_deschidere(d.intrari)
        M_Ed = sectiune_rezultat(d.rezultat, k).get("M_Ed")
        if M_Ed is None:
            M_Ed = max(0.0, {"st": -M["min0"], "dr": -M["minL"], "jos": max(M["max0"], M["maxc"], M["maxL"])}[k])
        randuri = [f"M_Ed {M_Ed:.1f}"] + ([f"M_Rd {M_Rd:.1f}"] if M_Rd is not None else [])
        return self._bloc(i, k, randuri, raport_sectiune(d.rezultat, k), f"{i}-{k}", cheie("raport", i, k))

    def _moment(self, i: int, curba: Infasuratoare, inainte: Infasuratoare | None, M_Rd: dict, y0: float,
                scara: float, y: tuple[float, float]) -> None:
        self._axa(i, y0, "M")
        serii = []
        # (grupul, fibra întinsă: sus = −1, coloana din înfășurătoare, armătura de pe porțiuni din lumină)
        for grup, semn, col, armatura in (("sus", -1, 2, (("st", 0.0, TREIME), ("dr", 1 - TREIME, 1.0))),
                                          ("jos", 1, 1, (("jos", 0.0, 1.0),))):
            cere = [(p[0], max(semn * p[col], 0.0)) for p in curba]
            self._curba(i, [(0, 0), *((x, semn * v) for x, v in cere), (1, 0)], y0, scara, 0, "eforturi", O_SUS,
                        f"umplere-{i}-{grup}", plin=True)
            self._curba(i, [(p[0], p[col]) for p in curba], y0, scara, SUBTIRE, "eforturi", O_SUS, f"moment-{i}-{grup}")
            serii.append((grup, "M_Ed", [(self.x(i, x), v) for x, v in cere]))
            for k, a, b in armatura:
                if M_Rd[k] is not None:
                    self._capacitate(i, k, a, b, M_Rd[k], semn, cere, y0, scara)
                    serii.append((grup, "M_Rd", [(self.x(i, a), M_Rd[k]), (self.x(i, b), M_Rd[k])]))
            if inainte:
                self._curba(i, [(p[0], p[col]) for p in inainte], y0, scara, SUBTIRE, "redistribuire", O_SAGETI,
                            f"inainte-{i}-{grup}", punctat=True)
                serii.append((grup, "înainte", [(self.x(i, p[0]), max(semn * p[col], 0.0)) for p in inainte]))
                self.legenda["înainte de redistribuirea în câmp"] = dict(strat="redistribuire", punctat=True)
        self.legenda["M_Ed, V_etr"] = dict(strat="eforturi", plin=True)
        self.P.diagrama(i, "kNm", *self.fete(i), *y, serii)

    def _capacitate(self, i: int, k: str, a: float, b: float, M_Rd: float, semn: int, cere: list[Punct], y0: float,
                    scara: float) -> None:
        v = semn * M_Rd
        self._curba(i, [(a, 0), (a, v), (b, v), (b, 0)], y0, scara, GROASA, "capacitate", O_ETRIERI,
                    f"capacitate-{i}-{k}")
        self.legenda["M_Rd, V_Rd,s"] = dict(strat="capacitate")
        rezultat = self.g.deschideri[i].rezultat
        admisa = redistribuire_sectiune(rezultat, k)
        zona = [(x, semn * m) for x, m in peste([p for p in cere if a <= p[0] <= b], M_Rd)]
        self._depasire(i, zona, v, y0, scara, f"depasire-{i}-{k}", "redistribuire" if admisa else "nu")
        if zona and not admisa and sectiune_rezultat(rezultat, k).get("ok"):
            self._nota(NOTA_VARF)

    def _depasire(self, i: int, puncte: list[Punct], prag: float, y0: float, scara: float, id_: str, stare: str) -> None:
        if puncte:
            self._curba(i, [*puncte, (puncte[-1][0], prag), (puncte[0][0], prag)], y0, scara, 0, "eforturi", O_ETICHETE,
                        id_, plin=True, stare=stare)
            text = "depășit" if stare == "nu" else "peste M_Rd, redistribuit"
            self.legenda[text] = dict(strat="eforturi", plin=True, stare=stare)

    # -------------------------------------------------------- forța tăietoare

    def taiere(self) -> None:
        zone = {}
        for i in self.deschideri:
            if self.g.deschideri[i].rezultat:
                zone[i], inclinate = zone_taiere(self.g.deschideri[i], self.g.materiale)
                if inclinate:
                    self._nota(NOTA_INCLINATE)
        if not zone:
            return
        V_G = {i: [(float(x), float(v)) for x, v in self.g.deschideri[i].intrari.get("diagrama_V_G") or ()] for i in zone}
        if not all(V_G.values()):
            self._nota(NOTA_V_G)
        V_Ed = {i: cu_capacitatea(V_G[i], zone[i]) for i in zone}
        maxim = _rotund(max([v for l in V_Ed.values() for _, v in l]
                            + [z[k] for l in zone.values() for z in l for k in ("V_etr", "V_Rd_s")]))
        scara = INALTIME_V * self.marire / (maxim or 1.0)
        self.y += 80 * self.k
        self._aseaza([self._valori_V(i, z) for i in zone for z in zone[i]])
        y1, y0 = self.y, self.y + maxim * scara
        self._titlu("V, kN", y0)
        for i in zone:
            self._forta(i, zone[i], V_G[i], V_Ed[i], y0, -scara, (y1, y0))
        self.y = y0

    def _valori_V(self, i: int, z: dict) -> list[dict]:
        r = z["V_Rd_s"] / z["V_etr"] if z["V_etr"] > 0 else None
        ok = z["V_Rd_s"] >= z["V_etr"]
        raport = r and raport_sectiune({"sectiuni": {"V": {"raport": r, "ok": ok}}}, "V")
        randuri = [f"V_etr {z['V_etr']:.1f}", f"V_Rd,s {z['V_Rd_s']:.1f}"] if self.cu_V else []
        return self._bloc(i, z["nume"], randuri, raport, f"V-{i}-{z['nume']}", cheie("etrieri", i))

    def _forta(self, i: int, zone: list[dict], V_G: list[Punct], V_Ed: list[Punct], y0: float, scara: float,
               y: tuple[float, float]) -> None:
        self._axa(i, y0, "V")

        def trepte(k: str) -> list[Punct]:
            return [(x, z[k]) for z in zone for x in (z["x1"], z["x2"])]

        etr, cap = trepte("V_etr"), trepte("V_Rd_s")
        self._curba(i, [(0, 0), *etr, (1, 0)], y0, scara, 0, "eforturi", O_SUS, f"umplere-{i}-V", plin=True)
        self._curba(i, etr, y0, scara, SUBTIRE * 1.4, "eforturi", O_SUS, f"taiere-{i}-etr")
        self._curba(i, [(0, 0), *cap, (1, 0)], y0, scara, GROASA, "capacitate", O_ETRIERI, f"capacitate-{i}-V")
        self.legenda["M_Rd, V_Rd,s"] = dict(strat="capacitate")
        serii = [("", "V_etr", etr), ("", "V_Rd,s", cap)]
        if V_G:
            self._curba(i, V_G, y0, scara, SUBTIRE * 0.7, "eforturi", O_SUS, f"taiere-{i}-G")
            self._curba(i, V_Ed, y0, scara, SUBTIRE * 0.7, "eforturi", O_SUS, f"taiere-{i}-Ed")
            serii = [("", "V_G", V_G), ("", "V_Ed", V_Ed), *serii]
            self.legenda["V_G (jos), V_Ed = V_G + partea din capacitate (sus)"] = dict(strat="eforturi",
                                                                                      grosime=SUBTIRE * 0.7)
        for z in zone:
            if z["V_etr"] > z["V_Rd_s"]:
                self._depasire(i, [(z["x1"], z["V_etr"]), (z["x2"], z["V_etr"])], z["V_Rd_s"], y0, scara,
                               f"depasire-{i}-V-{z['nume']}", "nu")
        self.P.diagrama(i, "kN", *self.fete(i), *y, [(g, n, [(self.x(i, x), v) for x, v in p]) for g, n, p in serii])

    # -------------------------------------------------------- în jur

    def fete_reazeme(self) -> None:
        """Fețele reazemelor, coborâte până la ultima axă: se vede că M stă exact sub bare."""
        for i in self.deschideri:
            for nume, x in zip(("st", "dr"), self.fete(i)):
                self.P.curba([(x, self.h + SUB_GRINDA), (x, self.y)], 4, "eforturi", O_BETON, id_=f"fata-{i}-{nume}")

    def nume(self) -> None:
        for i in self.deschideri:
            d, (f_st, f_dr) = self.g.deschideri[i], self.fete(i)
            self.P.text(f"D{d.index}" + (f" · {d.eticheta}" if d.eticheta != f"D{d.index}" else ""), (f_st + f_dr) / 2,
                        -SUS_REAZEM - 80 * self.k, TEXT, "centru", rol="titlu", aldin=True, id_=f"nume-{d.index}")

    def scrie_legenda(self) -> None:
        P, k, x = self.P, self.k, self.stanga
        y = self.y + 200 * k
        for nr, (text, stil) in enumerate(self.legenda.items()):
            latime = 420 * k + latime_text(text, TEXT_MIC * k)
            if x > self.stanga and x + latime > self.x_dr:
                x, y = self.stanga, y + 150 * k
            stil = {"grosime": GROASA if stil["strat"] == "capacitate" else SUBTIRE, **stil}
            x2, dy = x + 200 * k, 40 * k
            semn = [(x, y - dy), (x2, y - dy), (x2, y + dy), (x, y + dy)] if stil.get("plin") else [(x, y), (x2, y)]
            P.curba(semn, stil.pop("grosime") * self.marire, stil.pop("strat"), O_ETICHETE, id_=f"legenda-{nr}-semn", **stil)
            P.text(text, x + 260 * k, y, TEXT_MIC, rol="nota", id_=f"legenda-{nr}")
            x += latime
        self.y = y + 80 * k


def eforturi(grinda: GrindaProiect, i: int | None = None, *, titlu: bool = True, scara: float | None = None) -> Desen:
    """Elevația și, sub ea, diagramele M și V ale întregii grinzi sau ale deschiderii `i` (0, 1, …). `titlu` = False:
    fără titlu și notă (nota rămâne în `Desen.nota`); `scara` = mărimea textelor."""
    nume = grinda.titlu_complet + (f" · etaj {grinda.etaj}" if grinda.etaj else "")
    if not grinda.deschideri:
        P = Plansa("eforturi")
        P.text("Grinda nu are deschideri.", 0, 0, TEXT, rol="nota")
        return P.desen(nume)
    a = _Eforturi(grinda, i, scara, cu_V=titlu or i is not None)
    if i is not None:
        nume += f" · D{grinda.deschideri[i].index}"
    a.reazeme()
    for j in a.deschideri:
        a.corp(j)
    for j in a.noduri:
        a.reazem(j)
    a.nume()
    a.momente()
    a.taiere()
    a.fete_reazeme()
    a.scrie_legenda()
    a.P.nota = " ".join(a.note)
    if titlu:
        a.P.text(f"Eforturi și capacitate: {nume}", a.stanga, -SUS_REAZEM - 300 * a.k, TEXT * 1.4, rol="titlu",
                 aldin=True, id_="titlu")
        a.P.text(a.P.nota, a.stanga, a.y + 160 * a.k, TEXT_MIC * 0.9, rol="nota", id_="nota")
    return a.P.desen(nume)
