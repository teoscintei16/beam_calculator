"""Schița armării: elevația deschiderii (reazeme, beton, bare, etrieri, cote) și secțiunile
transversale 1-1 (reazem stânga), 2-2 (câmp), 3-3 (reazem dreapta); ansamblul grinzii continue.

Unități în scenă: mm, cu y în jos (fața de sus a grinzii la y = 0). Textele au mărimea în mm, deci
desenul se scalează unitar la zoom și la export.

Lungimile barelor sunt schematice: barele de jos se ancorează în reazeme, cele de sus de pe reazeme
intră în deschidere L₀/3. Ancorarea, înnădirile și zonele critice nu sunt calculate (motorul de
armare cu continuitate vine ulterior).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPageSize, QPdfWriter
from PySide6.QtWidgets import QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView

from .. import armare as arm
from ..formatare import raport as fmt_raport
from ..date_intrare import E_IMPLICIT, etrieri_din_liste, lungime_zona_reazem
from ..proiect import SECTIUNI, DeschidereProiect, GrindaProiect, configuratie, fata_vecina, lungime_ax
from ..propunere.etrieri import etrier_text

TEXT = 110  # mm, înălțimea textului
TEXT_MIC = 90
SUS_REAZEM, JOS_REAZEM = 350, 900  # mm, cât se desenează din reazem deasupra / sub grindă
SCARA_SECTIUNE = 2.0
NOTA = ("Lungimile barelor sunt schematice: barele de jos ancorate în reazeme, cele de pe reazeme intră L₀/3 "
        "în deschidere. Ancorarea și înnădirile nu sunt calculate.")


# ---------------------------------------------------------------- marcaje (schița interactivă)

MARCAJ = 0  # QGraphicsItem.data(MARCAJ) = (rol, deschiderea, cheie): „armare” / „etrieri” / „inclinate” / „raport”
GRINDA = 1  # QGraphicsItem.data(GRINDA) = id-ul grinzii (îl pune schița interactivă)


def marcheaza(items, rol: str, i: int, cheie: str | None = None) -> list:
    """Marchează elementele desenate ale unei secțiuni (nu schimbă desenul)."""
    items = [t for t in (items if isinstance(items, (list, tuple)) else [items]) if t is not None]
    for t in items:
        t.setData(MARCAJ, (rol, i, cheie))
    return items


# ---------------------------------------------------------------- date


class _G:
    """Geometria de armare a unei deschideri, în mm."""

    def __init__(self, d: DeschidereProiect, materiale: dict):
        x = d.intrari
        self.b, self.h, self.L = float(x["b"]), float(x["h"]), lungime_ax(x) * 1000
        self.arm = {k: configuratie(x, k) for k in SECTIUNI}  # rânduri de grupe (n, Ø)
        self.etrieri = etrieri_din_liste(x["etrieri"])
        self.etrieri_zone = {z: etrieri_din_liste(v) for z, v in (x.get("etrieri_zone") or {}).items()}
        self.lungimi_zone = x.get("lungimi_zone") or {}
        self.Ow = max((e.diametru for v in (self.etrieri, *self.etrieri_zone.values()) for e in v), default=8.0)
        self.dc = x.get("dc", "")
        self.c_inf, self.c_sup = float(materiale.get("c_inf", 25)), float(materiale.get("c_sup", 25))
        self.e = float(materiale["e"]) if materiale.get("e") is not None else E_IMPLICIT
        self.st_in, self.st_out = _reazem_mm(d.reazem_st)  # spre deschidere / dincolo de nod
        self.dr_in, self.dr_out = _reazem_mm(d.reazem_dr)
        if d.etabs or x.get("L0") is not None or x.get("L_liber") is not None:
            rigid = self.L - d.lumina() * 1000
            zi, zj = x.get("zone_rigide") or (0, 0)
            if not zi + zj:
                zi, zj = self.st_in, self.dr_in
            if rigid > 1e-6 and zi + zj <= 0:
                raise ValueError("Lungimile declarate impun zone rigide, dar capetele sunt libere")
            self.st_in = rigid * zi / (zi + zj) if zi + zj else 0
            self.dr_in = rigid - self.st_in
        self.tip_st, self.tip_dr = d.reazem_st.get("tip", "stâlp"), d.reazem_dr.get("tip", "stâlp")
        self.L0 = max(self.L - self.st_in - self.dr_in, 0.0)
        incl = x.get("inclinate")
        try:
            self.inclinate = (int(incl[0]), float(incl[1])) if incl and int(incl[0]) > 0 else None
        except (TypeError, ValueError, IndexError):
            self.inclinate = None
        r = d.rezultat or {}
        capete_pachet = set(x.get("pachet_inclinate_capete") or ())
        self.inclinate_capete = tuple(k in capete_pachet or r.get(f"inclinate_{k}", not capete_pachet)
                                      for k in ("st", "dr"))

    def y_jos(self, rand: int, a) -> float:
        """Ordonata (de la fața de sus) a rândului `rand` (1, 2, …) al armăturii de jos `a`."""
        return self.h - arm.y_randuri(a, self.c_inf, self.Ow, self.e)[rand - 1]

    def y_sus(self, rand: int, a) -> float:
        return arm.y_randuri(a, self.c_sup, self.Ow, self.e)[rand - 1]


def _reazem_mm(r: dict) -> tuple[float, float]:
    """(spre deschidere, dincolo de nod) în mm; un reazem fără zone rigide se desenează de 250 mm."""
    if r.get("tip") == "liber":
        return 0.0, 0.0
    zona = float(r.get("zona") or 0) * 1000
    dincolo = float(r.get("dincolo", r.get("zona")) or 0) * 1000
    if zona + dincolo < 50:
        zona = dincolo = 125.0
    return zona, dincolo


def text_armare(a) -> str:
    """„3Ø20”, „2Ø22 + 2Ø16”, „3Ø20 / 2Ø16” (rândurile, de la margine spre interior)."""
    return arm.text(a if not a or isinstance(a[0], tuple) else arm.din_lista(a))


def raport_sectiune(rezultat: dict | None, cheie: str) -> tuple[str, str] | None:
    """(„1.05 ✔”, culoarea) pentru M_Rd / M_Ed din ultimul calcul al secțiunii, sau None (necalculată).
    Cu redistribuire pe reazemul comun (galben): „0.95 → 1.00 ⇄” pe fața care cedează, „1.35 → 1.28 ⇄” pe cea
    care preia."""
    s = ((rezultat or {}).get("sectiuni") or {}).get(cheie) or {}
    if s.get("raport") is None:
        return None
    red = s.get("redistribuire")
    if red and red.get("ok"):
        return f"{fmt_raport(s['raport'])} → {fmt_raport(red['raport_final'])} ⇄", "redistribuire"
    ok = bool(s.get("ok"))
    return f"{fmt_raport(s['raport'])} {'✔' if ok else '✘'}", ("ok" if ok else "eroare")


def _redistribuire(rezultat: dict | None, cheie: str) -> dict | None:
    s = ((rezultat or {}).get("sectiuni") or {}).get(cheie) or {}
    red = s.get("redistribuire")
    return red if red and red.get("ok") else None


def text_etrieri(etrieri) -> str:
    return " + ".join(etrier_text(e) for e in etrieri) or "—"


# ---------------------------------------------------------------- primitive


class _Desen:
    def __init__(self, scena: QGraphicsScene, c: dict, k: float = 1.0):
        self.s, self.c = scena, c
        self.k = k  # scara textului (ansamblul unei grinzi lungi se vede mai de departe)

    def creion(self, culoare: str, grosime: float, stil=Qt.PenStyle.SolidLine) -> QPen:
        p = QPen(QColor(self.c[culoare]), grosime)
        p.setStyle(stil)
        p.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return p

    def text(self, text: str, x: float, y: float, culoare: str = "cota", marime: float = TEXT,
             ancora: str = "stanga", bold: bool = False, z: float = 5) -> QGraphicsSimpleTextItem:
        t = QGraphicsSimpleTextItem(text)
        f = QFont("Segoe UI")
        f.setPixelSize(max(1, int(marime * self.k)))
        f.setBold(bold)
        t.setFont(f)
        t.setBrush(QBrush(QColor(self.c[culoare])))
        r = t.boundingRect()
        dx = {"stanga": 0, "centru": -r.width() / 2, "dreapta": -r.width()}[ancora]
        t.setPos(x + dx, y - r.height() / 2)
        t.setZValue(z)
        self.s.addItem(t)
        return t

    def linie(self, x1, y1, x2, y2, culoare: str, grosime: float, z: float = 3, stil=Qt.PenStyle.SolidLine):
        l = self.s.addLine(x1, y1, x2, y2, self.creion(culoare, grosime, stil))
        l.setZValue(z)
        return l

    def cale(self, puncte, culoare: str, grosime: float, z: float = 3):
        p = QPainterPath(QPointF(*puncte[0]))
        for q in puncte[1:]:
            p.lineTo(QPointF(*q))
        item = self.s.addPath(p, self.creion(culoare, grosime))
        item.setZValue(z)
        return item

    def sageata(self, x1: float, x2: float, y: float, culoare: str, inaltime: float) -> list:
        """Săgeată curbă de la x1 la x2 (vârful la x2), arcuită în sus cu `inaltime`."""
        p = QPainterPath(QPointF(x1, y))
        p.quadTo(QPointF((x1 + x2) / 2, y - 2 * inaltime), QPointF(x2, y))
        item = self.s.addPath(p, self.creion(culoare, 9 * self.k))
        item.setZValue(6)
        # vârful: tangenta la capăt are direcția (x2 - xc, y - yc)
        import math as _m
        dx, dy = x2 - (x1 + x2) / 2, 2 * inaltime
        L = _m.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        a = 70 * self.k
        varf = QPainterPath(QPointF(x2, y))
        for s in (+1, -1):
            varf.moveTo(QPointF(x2, y))
            varf.lineTo(QPointF(x2 - a * ux + s * a * 0.5 * uy, y - a * uy - s * a * 0.5 * ux))
        v = self.s.addPath(varf, self.creion(culoare, 9 * self.k))
        v.setZValue(6)
        return [item, v]

    def cota(self, x1: float, x2: float, y: float, text: str) -> None:
        t = 60
        self.linie(x1, y, x2, y, "cota", 6, z=4)
        for x in (x1, x2):
            self.linie(x, y - t, x, y + t, "cota", 6, z=4)
            self.linie(x - t / 2, y + t / 2, x + t / 2, y - t / 2, "cota", 8, z=4)  # tick oblic
        self.text(text, (x1 + x2) / 2, y - 110 * self.k, "cota", TEXT_MIC, "centru")

    def reazem(self, x1: float, x2: float, h: float, tip: str) -> None:
        if tip == "liber":  # capătul liber al unei console
            return
        if "grind" in tip:  # grindă care reazemă: secțiunea ei, pe înălțimea grinzii
            r = QRectF(x1, -40, x2 - x1, h + 80)
            perie = QBrush(QColor(self.c["reazem"]), Qt.BrushStyle.DiagCrossPattern)
        elif "perete" in tip:
            r = QRectF(x1, -SUS_REAZEM, x2 - x1, SUS_REAZEM + h + JOS_REAZEM)
            perie = QBrush(QColor(self.c["reazem"]), Qt.BrushStyle.BDiagPattern)
        else:
            r = QRectF(x1, -SUS_REAZEM, x2 - x1, SUS_REAZEM + h + JOS_REAZEM)
            col = QColor(self.c["reazem"])
            col.setAlpha(110)
            perie = QBrush(col)
        item = self.s.addRect(r, self.creion("beton_contur", 6), perie)
        item.setZValue(0)
        item.setToolTip(f"reazem: {tip}, {x2 - x1:.0f} mm")

    def beton(self, x1: float, x2: float, h: float) -> None:
        item = self.s.addRect(QRectF(x1, 0, x2 - x1, h), self.creion("beton_contur", 8),
                              QBrush(QColor(self.c["beton"])))
        item.setZValue(1)


# ---------------------------------------------------------------- elevație


ANCORARE_MAX = 600  # mm, cât se desenează bara dincolo de fața reazemului


def _bare_jos(D: _Desen, g: _G, x0: float) -> list:
    a = g.arm["jos"]
    out = []
    x1 = x0 + g.st_in - min(g.st_in + g.st_out - 60, ANCORARE_MAX)
    x2 = x0 + g.L - g.dr_in + min(g.dr_in + g.dr_out - 60, ANCORARE_MAX)
    carlig = 150
    for rand, r in enumerate(a, start=1):
        d = arm.diametru_max_rand(r)
        y = g.y_jos(rand, a)
        out.append(D.cale([(x1, y - carlig), (x1, y), (x2, y), (x2, y - carlig)], "armatura", max(d, 14)))
    return out


def _bare_sus(D: _Desen, g: _G, cheie: str, x_fata: float, ancorare: float, spre: int, lungime: float,
              primul_rand: int = 1, continua_rand1: bool = False) -> list:
    """Barele de pe reazem: ancorate `ancorare` dincolo de fața reazemului, `lungime` în deschidere
    (spre = +1 pentru reazemul din stânga, −1 pentru cel din dreapta)."""
    a = g.arm[cheie]
    carlig = 150
    xa = x_fata - spre * min(ancorare, ANCORARE_MAX)
    xb = x_fata + spre * lungime
    out = []
    for rand, r in enumerate(a[primul_rand - 1:], start=primul_rand):
        d = arm.diametru_max_rand(r)
        y = g.y_sus(rand, a)
        puncte = [(xa, y), (xb, y)]
        if not (continua_rand1 and rand == 1):
            puncte.insert(0, (xa, y + carlig))
        out.append(D.cale(puncte, "armatura", max(d, 14)))
    return out


def text_inclinate(g: _G) -> str:
    return f"înclinate {g.inclinate[0]}Ø{g.inclinate[1]:g} / direcție (±45°)" if g.inclinate else ""


def _bare_inclinate(D: _Desen, g: _G, f_st: float, f_dr: float) -> list:
    """Barele înclinate: un X la 45° lângă fiecare reazem (pe ambele direcții), între rândurile 1."""
    if not g.inclinate:
        return []
    y1, y2 = g.c_sup + g.Ow + 30, g.h - g.c_inf - g.Ow - 30
    dz = y2 - y1
    if dz <= 0 or f_dr - f_st < 2 * dz:
        dz = max((f_dr - f_st) / 2 - 50, 0)
    gros = max(g.inclinate[1], 12)
    out = []
    for (x, s), necesar in zip(((f_st + 50, +1), (f_dr - 50, -1)), g.inclinate_capete):
        if not necesar:
            continue
        out.append(D.linie(x, y1, x + s * dz, y1 + dz, "armatura", gros, z=3))
        out.append(D.linie(x, y1 + dz, x + s * dz, y1, "armatura", gros, z=3))
    return out


def _etrieri(D: _Desen, g: _G, x1: float, x2: float) -> list:
    if not g.etrieri:
        return []
    y1, y2 = g.c_sup, g.h - g.c_inf
    if g.etrieri_zone:
        i = x1 + 1000 * float(g.lungimi_zone.get("I", 0))
        j = x2 - 1000 * float(g.lungimi_zone.get("J", 0))
        if not x1 < i < j < x2:
            raise ValueError("Lungimile zonelor I/J sunt incompatibile cu lumina deschiderii")
        out = []
        for zona, st, dr in (("I", x1, i), ("camp", i, j), ("J", j, x2)):
            for et in g.etrieri_zone.get(zona, g.etrieri):
                pas = (et.pas_camp or et.pas) if zona == "camp" else et.pas
                if pas <= 0:
                    raise ValueError(f"Pas invalid în zona {zona}")
                margine = min(50, pas / 2, (dr - st) / 2)
                x = st + margine
                while x <= dr - margine + 1e-6:
                    out.append(D.linie(x, y1, x, y2, "etrier", max(et.diametru, 6), z=2))
                    x += pas
                if x - pas < dr - margine - 1e-6:
                    out.append(D.linie(dr - margine, y1, dr - margine, y2, "etrier", max(et.diametru, 6), z=2))
        return out
    s = min(e.pas for e in g.etrieri)
    c = min(e.pas_camp or e.pas for e in g.etrieri)
    l = 1000 * lungime_zona_reazem(g.dc, g.h, (x2 - x1) / 1000)
    zone = [(x1, x2, s)] if c == s else [(x1, x1 + l, s), (x1 + l, x2 - l, c), (x2 - l, x2, s)]
    out = []
    for st, dr, pas in zone:
        x = st + min(50, pas / 2)
        while x < dr:
            out.append(D.linie(x, y1, x, y2, "etrier", max(g.Ow, 6), z=2))
            x += max(pas, 30)
    return out


def fete_rand1_continuu(grinda: GrindaProiect, i: int) -> frozenset[str]:
    fete = set()
    for k in ("st", "dr"):
        vecina = fata_vecina(grinda, i, k)
        if vecina and vecina[2]:
            j, fata, _ = vecina
            a, b = configuratie(grinda.deschideri[i].intrari, k), configuratie(grinda.deschideri[j].intrari, fata)
            if a and b and a[0] == b[0]:
                fete.add(k)
    return frozenset(fete)


def deseneaza_deschidere(scena: QGraphicsScene, d: DeschidereProiect, materiale: dict, c: dict,
                         titlu: str = "", rezultat: dict | None = None, i: int | None = None,
                         *, rand1_continuu: frozenset[str] = frozenset()) -> None:
    """Elevația unei deschideri și cele trei secțiuni transversale (`i`: indicele deschiderii în grindă, pentru
    marcaje; implicit `d.index − 1`)."""
    D = _Desen(scena, c)
    g = _G(d, materiale)
    i = d.index - 1 if i is None else i
    x0 = 0.0
    f_st, f_dr = x0 + g.st_in, x0 + g.L - g.dr_in
    D.reazem(x0 - g.st_out, f_st, g.h, g.tip_st)
    D.reazem(f_dr, x0 + g.L + g.dr_out, g.h, g.tip_dr)
    D.beton(f_st, f_dr, g.h)
    marcheaza(_etrieri(D, g, f_st, f_dr), "etrieri", i)
    marcheaza(_bare_jos(D, g, x0), "armare", i, "jos")
    l_sus = g.L0 / 3
    marcheaza(_bare_sus(D, g, "st", f_st, g.st_in + g.st_out - 60, +1, l_sus,
                        continua_rand1="st" in rand1_continuu), "armare", i, "st")
    marcheaza(_bare_sus(D, g, "dr", f_dr, g.dr_in + g.dr_out - 60, -1, l_sus,
                        continua_rand1="dr" in rand1_continuu), "armare", i, "dr")
    marcheaza(_bare_inclinate(D, g, f_st, f_dr), "inclinate", i)

    # etichete bare
    for cheie, x, ancora in (("st", f_st + 60, "stanga"), ("dr", f_dr - 60, "dreapta")):
        cfg = g.arm[cheie]
        text = f"{cheie}: {text_armare(cfg)}"
        if cheie in rand1_continuu:
            text = f"{cheie}: {text_armare(cfg[:1])} continuu"
            if cfg[1:]:
                text += f" + {text_armare(cfg[1:])} local"
        marcheaza(D.text(text, x, -170, "armatura", TEXT, ancora, True), "armare", i, cheie)
    marcheaza(D.text(f"jos: {text_armare(g.arm['jos'])}", (f_st + f_dr) / 2, g.h + 430, "armatura", TEXT, "centru",
                     True), "armare", i, "jos")
    etr = text_etrieri(g.etrieri)
    if g.etrieri_zone:
        etr = "  ·  ".join(f"{z}: {text_etrieri(g.etrieri_zone.get(z, g.etrieri))}" for z in ("I", "camp", "J"))
    marcheaza(D.text(f"etrieri: {etr}" + (f"  ·  {text_inclinate(g)}" if g.inclinate else ""),
                     (f_st + f_dr) / 2, g.h + 690, "etrier", TEXT_MIC, "centru"), "etrieri", i)
    # M_Rd / M_Ed lângă armătură (din ultimul calcul)
    for cheie, x, y, ancora in (("st", f_st + 60, -320, "stanga"), ("dr", f_dr - 60, -320, "dreapta"),
                                ("jos", (f_st + f_dr) / 2, g.h + 545, "centru")):
        r = raport_sectiune(rezultat, cheie)
        if r:
            marcheaza(D.text(f"M_Rd / M_Ed = {r[0]}", x, y, r[1], TEXT_MIC, ancora, True), "raport", i, cheie)
            red = _redistribuire(rezultat, cheie)
            if red:
                ce = (f"cedează ΔM = {red['deficit']:.1f} kNm către {red['cu']}" if red["rol"] == "cedeaza"
                      else f"preia ΔM = {red['deficit']:.1f} kNm de la {red['cu']}")
                loc = "între reazeme (ales)" if red.get("manual") else "pe reazemul comun"
                D.text(f"redistribuire {loc}: {ce}", x, y - 130, "redistribuire", TEXT_MIC * 0.85,
                       ancora)

    # cote
    y_cota = g.h + JOS_REAZEM + 200
    D.cota(x0, x0 + g.L, y_cota + 260, f"L = {g.L / 1000:.3f} m (axă la axă)")
    D.cota(f_st, f_dr, y_cota, f"L₀ = {g.L0 / 1000:.3f} m (lumina desenată)")
    stanga = x0 - g.st_out
    D.text(f"h = {g.h:.0f}", stanga - 80, g.h / 2, "cota", TEXT_MIC, "dreapta")

    # secțiuni (marcate sub grindă)
    poz = [f_st + max(g.h * 0.6, 250), (f_st + f_dr) / 2, f_dr - max(g.h * 0.6, 250)]
    for i, x in enumerate(poz, start=1):
        D.linie(x, g.h + 60, x, g.h + 220, "cota", 8, z=4)
        D.text(str(i), x, g.h + 290, "cota", TEXT_MIC, "centru", True)

    if titlu:
        D.text(titlu, stanga, -SUS_REAZEM - 260, "cota", TEXT * 1.4, "stanga", True)
        D.text(f"b × h = {g.b:.0f} × {g.h:.0f} mm · {materiale.get('beton', '')} · "
               f"c_sup / c_inf = {g.c_sup:g} / {g.c_inf:g} mm",
               stanga, -SUS_REAZEM - 90, "cota", TEXT_MIC)

    S = SCARA_SECTIUNE
    y_sec = y_cota + 900
    latime_sec = g.b * S
    pas = max(g.L / 3, latime_sec + 900)
    centru = x0 + g.L / 2
    rez = (rezultat or {}).get("sectiuni", {})
    for i, (nume, sus, cheie_rez) in enumerate((("1–1  reazem stânga", "st", "st"), ("2–2  câmp", None, "jos"),
                                                ("3–3  reazem dreapta", "dr", "dr"))):
        cx = centru + (i - 1) * pas
        _sectiune(D, g, cx, y_sec, S, nume, g.arm[sus] if sus else None, g.arm["jos"], rez.get(cheie_rez), cheie_rez)
    D.text(NOTA, stanga, y_sec + g.h * S + 700, "cota", TEXT_MIC * 0.9)


def _rand_bare(D: _Desen, g: _G, cx: float, y: float, S: float, diametre: list[float]) -> None:
    if not diametre:
        return
    c_lat = max(g.c_sup, g.c_inf)
    dmax = max(diametre)
    xs, xd = c_lat + g.Ow + dmax / 2, g.b - c_lat - g.Ow - dmax / 2
    n = len(diametre)
    for k, d in enumerate(diametre):
        x = (xs + xd) / 2 if n == 1 else xs + k * (xd - xs) / (n - 1)
        r = d / 2 * S
        X, Y = cx - g.b * S / 2 + x * S, y
        cerc = D.s.addEllipse(QRectF(X - r, Y - r, 2 * r, 2 * r), D.creion("armatura", 2),
                              QBrush(QColor(D.c["armatura"])))
        cerc.setZValue(4)
        cerc.setToolTip(f"Ø{d:g}")


def _sectiune(D: _Desen, g: _G, cx: float, y0: float, S: float, titlu: str, sus, jos, rez: dict | None,
              cheie: str) -> None:
    b, h = g.b * S, g.h * S
    x0 = cx - b / 2
    item = D.s.addRect(QRectF(x0, y0, b, h), D.creion("beton_contur", 8), QBrush(QColor(D.c["beton"])))
    item.setZValue(1)
    c_lat = max(g.c_sup, g.c_inf)
    et = QRectF(x0 + (c_lat + g.Ow / 2) * S, y0 + (g.c_sup + g.Ow / 2) * S,
                b - 2 * (c_lat + g.Ow / 2) * S, h - (g.c_sup + g.c_inf + g.Ow) * S)
    cale = QPainterPath()
    cale.addRoundedRect(et, 3 * g.Ow * S / 2, 3 * g.Ow * S / 2)
    e = D.s.addPath(cale, D.creion("etrier", max(g.Ow * S, 8)))
    e.setZValue(2)

    for arm_, y_rand in ((jos, g.y_jos), (sus, g.y_sus)):
        if not arm_:
            continue
        for k, r in enumerate(arm_, start=1):
            _rand_bare(D, g, cx, y0 + y_rand(k, arm_) * S, S, arm.ordine_rand(r))

    D.text(titlu, cx, y0 - 170, "cota", TEXT, "centru", True)
    D.text(f"{g.b:.0f}", cx, y0 + h + 110, "cota", TEXT_MIC, "centru")
    D.text(f"{g.h:.0f}", x0 - 60, y0 + h / 2, "cota", TEXT_MIC, "dreapta")
    rand = y0 + h + 280
    D.text(f"sus: {text_armare(sus) if sus is not None else 'nedefinită'}", cx, rand, "armatura", TEXT_MIC, "centru")
    D.text(f"jos: {text_armare(jos)}", cx, rand + 140, "armatura", TEXT_MIC, "centru")
    r = raport_sectiune({"sectiuni": {cheie: rez}} if rez else None, cheie)
    if r:
        D.text(f"M_Rd / M_Ed ({cheie}) = {r[0]}", cx, rand + 300, r[1], TEXT_MIC, "centru", True)


# ---------------------------------------------------------------- ansamblu


def deseneaza_ansamblu(scena: QGraphicsScene, g: GrindaProiect, c: dict, titlu: str = "", compact: bool = False) -> None:
    """Grinda continuă întreagă: reazemele, betonul, barele de jos pe deschideri, barele de pe reazeme
    (continue peste reazemele interioare – și prin pereții traversați – când armătura e aceeași),
    etrierii și cotele. Deschiderile stau la abscisa lor pe lanț (`s0`), deci pereții dintre ele se văd.
    `compact` (schița interactivă, mai multe grinzi una sub alta): fără legendă, cota totală și nota."""
    if not g.deschideri:
        _Desen(scena, c).text("Grinda nu are deschideri.", 0, 0)
        return
    geo = [_G(d, g.materiale) for d in g.deschideri]
    xs, x = [], 0.0
    for d, x_ in zip(g.deschideri, geo):
        x = d.s0 * 1000 if d.s0 is not None else x
        xs.append(x)
        x += x_.L
    k = min(max((xs[-1] + geo[-1].L - xs[0]) / 7000, 1.0), 2.5)  # textul crește cu lungimea grinzii
    D = _Desen(scena, c, k)
    h_max = max(x_.h for x_ in geo)
    desenate = set()
    for x0, x_ in zip(xs, geo):
        for a, b, tip in ((x0 - x_.st_out, x0 + x_.st_in, x_.tip_st),
                          (x0 + x_.L - x_.dr_in, x0 + x_.L + x_.dr_out, x_.tip_dr)):
            cheie = (round(a / 50), round(b / 50))
            if cheie not in desenate:
                desenate.add(cheie)
                D.reazem(a, b, h_max, tip)
    # cotele: sub reazeme, dar și sub textele câmpurilor (care cresc cu scara k)
    y_cota = max(h_max + JOS_REAZEM + 250, h_max + (730 if any(x_.inclinate for x_ in geo) else 600) * k)
    ocupate: list[tuple[float, float, float, float]] = []

    def liber(*items) -> None:
        """Urcă grupul de etichete până nu mai atinge etichetele deja așezate, apoi îi rezervă locul.
        Pe deschiderile scurte etichetele reazemelor, săgețile redistribuirii și numele deschiderilor
        ar cădea altfel unele peste altele."""
        items = [t for t in items if t is not None]
        if not items:
            return
        m, pas = 25 * k, 30 * k

        def dreptunghi():
            r = [t.sceneBoundingRect() for t in items]
            return (min(x.left() for x in r), min(x.top() for x in r), max(x.right() for x in r),
                    max(x.bottom() for x in r))

        r = dreptunghi()
        for _ in range(400):
            if not any(r[0] - m < o[2] and o[0] < r[2] + m and r[1] - m / 2 < o[3] and o[1] < r[3] + m / 2
                       for o in ocupate):
                break
            for t in items:
                t.moveBy(0, -pas)
            r = dreptunghi()
        ocupate.append(r)

    centre = []
    for i, (x0, x_) in enumerate(zip(xs, geo)):
        f_st, f_dr = x0 + x_.st_in, x0 + x_.L - x_.dr_in
        D.beton(f_st, f_dr, x_.h)
        marcheaza(_etrieri(D, x_, f_st, f_dr), "etrieri", i)
        marcheaza(_bare_jos(D, x_, x0), "armare", i, "jos")
        marcheaza(_bare_inclinate(D, x_, f_st, f_dr), "inclinate", i)
        d = g.deschideri[i]
        centre.append((f_st + f_dr) / 2)
        if x_.inclinate:
            marcheaza(D.text(f"{x_.inclinate[0]}Ø{x_.inclinate[1]:g} înclinate / dir.", (f_st + f_dr) / 2,
                             x_.h + 430 * k, "armatura", TEXT_MIC * 0.9, "centru"), "inclinate", i)
        marcheaza(D.text(f"jos: {text_armare(x_.arm['jos'])}", (f_st + f_dr) / 2, x_.h + 170 * k, "armatura",
                         TEXT_MIC, "centru"), "armare", i, "jos")
        r = raport_sectiune(d.rezultat, "jos")
        if r:
            marcheaza(D.text(f"M_Rd / M_Ed = {r[0]}", (f_st + f_dr) / 2, x_.h + 300 * k, r[1], TEXT_MIC, "centru",
                             True), "raport", i, "jos")
        D.cota(x0, x0 + x_.L, y_cota, f"{x_.L / 1000:.3f} m")
    # barele de pe reazeme: capetele lanțului și perechile de deschideri vecine; etichetele de armare acum,
    # rapoartele M_Rd / M_Ed după (întâi pe reazemele comune, de care țin săgețile, apoi la capete)
    n = len(geo)
    comune, capete = [], []
    for i in range(n + 1):
        st = geo[i - 1] if i > 0 else None  # deschiderea din stânga (armătura ei „dr”)
        dr = geo[i] if i < n else None
        f_st = xs[i - 1] + st.L - st.dr_in if st else None  # fața dreaptă a deschiderii din stânga
        f_dr = xs[i] + dr.st_in if dr else None  # fața stângă a deschiderii din dreapta
        doar_rand1 = st is not None and dr is not None and g.deschideri[i].rand1_comun_cu_precedenta
        st_cfg = st.arm["dr"] if st else ()
        dr_cfg = dr.arm["st"] if dr else ()
        comuna = (st is not None and dr is not None and (g.armare_continua or doar_rand1)
                  and not g.deschideri[i].separata_de_precedenta and st_cfg and dr_cfg
                  and (st_cfg[0] == dr_cfg[0] if doar_rand1 else st_cfg == dr_cfg))
        if comuna:
            a = st_cfg[:1] if doar_rand1 else st_cfg
            for rand, r in enumerate(a, start=1):
                y_st, y_dr = st.y_sus(rand, st_cfg), dr.y_sus(rand, dr_cfg)
                marcheaza(D.cale([(f_st - st.L0 / 3, y_st), (f_st, y_st), (f_dr, y_dr),
                                  (f_dr + dr.L0 / 3, y_dr)], "armatura",
                                 max(arm.diametru_max_rand(r), 14)), "armare", i, "st")
            cx = (f_st + f_dr) / 2
            eticheta = f"{text_armare(a)} continuu" if doar_rand1 else text_armare(a)
            liber(*marcheaza(D.text(eticheta, cx, -170 * k, "armatura", TEXT_MIC, "centru", True),
                             "armare", i, "st"))
            if doar_rand1:
                for geo_, cheie, fata, spre, j in ((st, "dr", f_st, -1, i - 1), (dr, "st", f_dr, 1, i)):
                    if len(geo_.arm[cheie]) < 2:
                        continue
                    ancorare = geo_.dr_in + geo_.dr_out - 60 if cheie == "dr" else geo_.st_in + geo_.st_out - 60
                    marcheaza(_bare_sus(D, geo_, cheie, fata, ancorare, spre, geo_.L0 / 3, primul_rand=2),
                              "armare", j, cheie)
                    eticheta = f"D{j + 1} +{text_armare(geo_.arm[cheie][1:])} călăreți"
                    liber(*marcheaza(D.text(eticheta, fata + spre * 40, -170 * k, "armatura", TEXT_MIC,
                                            "dreapta" if spre < 0 else "stanga", True), "armare", j, cheie))
            comune.append((i, cx))
            continue
        if st is not None:
            marcheaza(_bare_sus(D, st, "dr", f_st, st.dr_in + st.dr_out - 60, -1, st.L0 / 3), "armare", i - 1, "dr")
            liber(*marcheaza(D.text(text_armare(st.arm["dr"]), f_st - 40, -170 * k, "armatura", TEXT_MIC, "dreapta",
                                    True), "armare", i - 1, "dr"))
            capete.append((i - 1, "dr", f_st - 40, "dreapta"))
        if dr is not None:
            marcheaza(_bare_sus(D, dr, "st", f_dr, dr.st_in + dr.st_out - 60, +1, dr.L0 / 3), "armare", i, "st")
            liber(*marcheaza(D.text(text_armare(dr.arm["st"]), f_dr + 40, -170 * k, "armatura", TEXT_MIC, "stanga",
                                    True), "armare", i, "st"))
            capete.append((i, "st", f_dr + 40, "stanga"))
    y = -310 * k
    sageti = []
    for i, cx in comune:
        # reazem comun: M_Rd / M_Ed pentru fiecare deschidere (stânga | dreapta)
        r_st = raport_sectiune(g.deschideri[i - 1].rezultat, "dr")
        r_dr = raport_sectiune(g.deschideri[i].rezultat, "st")
        if not (r_st or r_dr):
            continue
        t_st = t_dr = None
        bara = D.text("|", cx, y, "cota", TEXT_MIC, "centru")
        if r_st:
            t_st = D.text(f"D{g.deschideri[i - 1].index}: {r_st[0]}", cx - 40 * k, y, r_st[1], TEXT_MIC,
                          "dreapta", True)
            marcheaza(t_st, "raport", i - 1, "dr")
        if r_dr:
            t_dr = D.text(f"D{g.deschideri[i].index}: {r_dr[0]}", cx + 40 * k, y, r_dr[1], TEXT_MIC,
                          "stanga", True)
            marcheaza(t_dr, "raport", i, "st")
        liber(bara, t_st, t_dr)
        red = _redistribuire(g.deschideri[i - 1].rezultat, "dr")
        if red and t_st is not None and t_dr is not None:
            sageti.append((red, t_st, t_dr, cx))
    for i, cheie, x, ancora in capete:
        r = raport_sectiune(g.deschideri[i].rezultat, cheie)
        if r:
            liber(*marcheaza(D.text(f"D{g.deschideri[i].index}: {r[0]}", x, y, r[1], TEXT_MIC, ancora, True),
                             "raport", i, cheie))
    for red, t_st, t_dr, cx in sageti:
        # săgeata: de la fața care preia la fața care cedează, cu ΔM deasupra
        a, b = t_st.sceneBoundingRect(), t_dr.sceneBoundingRect()
        x1, x2 = (a.center().x(), b.center().x()) if red["rol"] == "preia" else (b.center().x(), a.center().x())
        ys = min(a.top(), b.top()) - 30 * k
        elemente = D.sageata(x1, x2, ys, "redistribuire", 110 * k)
        elemente.append(D.text(f"ΔM = {red['deficit']:.1f} kNm", cx, ys - 190 * k, "redistribuire",
                               TEXT_MIC * 0.9, "centru", True))
        liber(*elemente)
    for d, cx in zip(g.deschideri, centre):
        nume = f"D{d.index}" + (f" · {d.eticheta}" if d.eticheta != f"D{d.index}" else "")
        liber(D.text(nume, cx, -SUS_REAZEM - 110 * k, "cota", TEXT, "centru", True))
    stanga = xs[0] - geo[0].st_out
    sus = min([o[1] for o in ocupate] + [-SUS_REAZEM - 200 * k])
    if any(d.rezultat for d in g.deschideri) and not compact:
        t = D.text("Deasupra reazemelor și sub câmpuri: M_Rd / M_Ed din ultimul calcul, pe deschideri.",
                   stanga, sus - 140 * k, "cota", TEXT_MIC * 0.9)
        if any(_redistribuire(d.rezultat, f) for d in g.deschideri for f in ("st", "dr")):
            D.text("  Galben ⇄ = redistribuit pe reazemul comun (fața slabă ajunge la 1.00, vecina preia ΔM).",
                   t.sceneBoundingRect().right(), sus - 140 * k, "redistribuire", TEXT_MIC * 0.9)
        sus -= 140 * k
    total = xs[-1] + geo[-1].L - xs[0]
    y_total = y_cota + 310 * k
    if not compact:
        D.cota(xs[0], xs[-1] + geo[-1].L, y_total, f"L total = {total / 1000:.3f} m")
    if titlu:
        D.text(titlu, stanga, sus - 180 * k, "cota", TEXT * 1.4, "stanga", True)
    if not compact:
        D.text(NOTA, stanga, y_total + 340 * k, "cota", TEXT_MIC * 0.9)


# ---------------------------------------------------------------- vedere și export


class VedereDesen(QGraphicsView):
    """Desen cu zoom (rotița) și deplasare (tragere), cu cursorul obișnuit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self._deplasare = None
        self._potrivita = True

    def seteaza(self, scena: QGraphicsScene, pastreaza_vederea: bool = False) -> None:
        t = self.transform() if pastreaza_vederea and not self._potrivita else None
        self.setScene(scena)
        if t is None:
            self.potriveste()
        else:
            self.setTransform(t)

    def potriveste(self) -> None:
        if self.scene():
            self.fitInView(self.scene().itemsBoundingRect().marginsAdded(QMarginsF(300, 300, 300, 300)),
                           Qt.AspectRatioMode.KeepAspectRatio)
            self._potrivita = True

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if self._potrivita:
            self.potriveste()

    def wheelEvent(self, ev) -> None:
        f = 1.2 if ev.angleDelta().y() > 0 else 1 / 1.2
        self.scale(f, f)
        self._potrivita = False

    def mousePressEvent(self, ev) -> None:
        if ev.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._deplasare = (ev.position().toPoint(), self.horizontalScrollBar().value(),
                               self.verticalScrollBar().value())
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        if self._deplasare is not None:
            p0, h, v = self._deplasare
            p = ev.position().toPoint()
            self.horizontalScrollBar().setValue(h - (p.x() - p0.x()))
            self.verticalScrollBar().setValue(v - (p.y() - p0.y()))
            self._potrivita = False
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        self._deplasare = None
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(ev)

    def mouseDoubleClickEvent(self, ev) -> None:
        self.potriveste()


def exporta(scena: QGraphicsScene, cale: str | Path, latime: int = 2400, fundal: str = "#ffffff") -> Path:
    """Desenul în PNG, SVG sau PDF (după extensie)."""
    cale = Path(cale)
    r = scena.itemsBoundingRect().marginsAdded(QMarginsF(300, 300, 300, 300))
    inaltime = max(1, int(latime * r.height() / max(r.width(), 1e-9)))
    ext = cale.suffix.lower()
    if ext == ".svg":
        from PySide6.QtSvg import QSvgGenerator
        gen = QSvgGenerator()
        gen.setFileName(str(cale))
        gen.setSize(QSize(latime, inaltime))
        gen.setViewBox(QRectF(0, 0, latime, inaltime))
        p = QPainter(gen)
        tinta = QRectF(0, 0, latime, inaltime)
    elif ext == ".pdf":
        pdf = QPdfWriter(str(cale))
        pdf.setPageSize(QPageSize(QPageSize.PageSizeId.A3))
        from PySide6.QtGui import QPageLayout
        pdf.setPageOrientation(QPageLayout.Orientation.Landscape)
        pdf.setResolution(300)
        p = QPainter(pdf)
        tinta = QRectF(0, 0, pdf.width(), pdf.height())
    else:
        img = QImage(latime, inaltime, QImage.Format.Format_ARGB32)
        img.fill(QColor(fundal))
        p = QPainter(img)
        tinta = QRectF(0, 0, latime, inaltime)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(tinta, QColor(fundal))
    scena.render(p, tinta, r, Qt.AspectRatioMode.KeepAspectRatio)
    p.end()
    if ext not in (".svg", ".pdf"):
        img.save(str(cale))
    return cale


def scena_deschidere(d: DeschidereProiect, materiale: dict, c: dict, titlu: str = "",
                     rezultat: dict | None = None, *, rand1_continuu: frozenset[str] = frozenset()) -> QGraphicsScene:
    s = QGraphicsScene()
    s.setBackgroundBrush(QBrush(QColor(c["desen_fundal"])))
    deseneaza_deschidere(s, d, materiale, c, titlu, rezultat, rand1_continuu=rand1_continuu)
    return s


def scena_ansamblu(g: GrindaProiect, c: dict, titlu: str = "") -> QGraphicsScene:
    s = QGraphicsScene()
    s.setBackgroundBrush(QBrush(QColor(c["desen_fundal"])))
    deseneaza_ansamblu(s, g, c, titlu)
    return s

