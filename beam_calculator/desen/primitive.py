"""Elementele unui desen și planșa pe care se pun.

Unități: mm, cu y în jos (fața de sus a grinzii la y = 0). Un element spune ce este (`strat`, `rol`, `stare`), nu
cum arată: culorile le alege cine îl afișează. `cheie` = ce se întâmplă la clic pe el; `ordine` = când apare în
animația de desenare (elementele cu aceeași ordine apar odată).
"""

from __future__ import annotations

import math
from typing import Literal, TypedDict, Union

from .etichete import Cutie, cutie_text

# ansamblu / deschidere / sectiuni = armarea; eforturi = diagramele M și V; verticala / plan = grinzile legate
Vedere = Literal["ansamblu", "deschidere", "sectiuni", "eforturi", "verticala", "plan"]
Strat = Literal["beton", "reazem", "armare", "etrieri", "inclinate", "cote", "rapoarte", "redistribuire", "eforturi",
                "capacitate"]
Rol = Literal["beton", "stalp", "perete", "grinda", "bara", "etrier", "inclinata", "cota", "titlu", "nota", "eticheta",
              "raport", "separator", "sageata", "diagrama"]
StareElement = Literal["ok", "nu", "redistribuire", "neutru"]
Punct = tuple[float, float]

# ordinea apariției în animația de desenare
O_REAZEM, O_BETON, O_JOS, O_SUS, O_INCLINATE, O_ETRIERI, O_ETICHETE, O_RAPOARTE, O_COTE, O_SAGETI = range(10)
_PLAN = {"diagrama": 0, "stalp": 0, "perete": 0, "grinda": 0, "beton": 1, "etrier": 2, "inclinata": 3, "bara": 3, "cota": 4,
         "sageata": 6}  # restul (texte): 5


class CheieDesen(TypedDict):
    """Ce reprezintă elementul: ținta clicului și a săgeților trase."""

    rol: Literal["armare", "etrieri", "inclinate", "raport", "delta", "reazem", "factor", "grinda"]  # „grinda”: la redistribuiri, deschidere = rândul
    deschidere: int
    sectiune: Literal["st", "jos", "dr"] | None


class LimiteDesen(TypedDict):
    x: float
    y: float
    latime: float
    inaltime: float


class NumarDesen(TypedDict):
    """Numărul dintr-un text, ca interfața să îl poată anima (rapoartele se rotunjesc în jos, la 2 zecimale)."""

    prefix: str
    valoare: float
    sufix: str


class LinieDesen(TypedDict):
    tip: Literal["linie"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    x1: float
    y1: float
    x2: float
    y2: float
    grosime: float


class TraseuDesen(TypedDict):
    """Una sau mai multe linii frânte cu același aspect (toți etrierii unei zone sunt un singur traseu)."""

    tip: Literal["traseu"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    linii: list[list[Punct]]
    grosime: float


class PoligonDesen(TypedDict):
    tip: Literal["poligon"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    puncte: list[Punct]
    raza: float
    plin: bool
    grosime: float


class CercDesen(TypedDict):
    """O bară în secțiune."""

    tip: Literal["cerc"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    x: float
    y: float
    raza: float


class TextDesen(TypedDict):
    tip: Literal["text"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    x: float
    y: float
    text: str
    numar: NumarDesen | None
    marime: float
    ancora: Literal["stanga", "centru", "dreapta"]
    aldin: bool


class CotaDesen(TypedDict):
    """Linie de cotă orizontală, cu liniuțe la capete și textul deasupra."""

    tip: Literal["cota"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    x1: float
    x2: float
    y: float
    text: str
    marime: float


class SageataDesen(TypedDict):
    """Curbă de gradul doi de la (x1, y1) la (x2, y2), prin punctul de control (cx, cy), cu vârful la capăt."""

    tip: Literal["sageata"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    x1: float
    y1: float
    cx: float
    cy: float
    x2: float
    y2: float
    text: str
    marime: float
    grosime: float


class CurbaDesen(TypedDict):
    """O linie frântă sau, cu `plin`, suprafața ei închisă. Cât timp are același id și tot atâtea puncte, interfața o
    duce lin dintr-o stare în alta (un `TraseuDesen` se desenează din nou). `punctat` = starea dinainte."""

    tip: Literal["curba"]
    id: str
    strat: Strat
    rol: Rol
    stare: StareElement
    cheie: CheieDesen | None
    ordine: int
    puncte: list[Punct]
    grosime: float
    plin: bool
    punctat: bool


ElementDesen = Union[LinieDesen, TraseuDesen, PoligonDesen, CercDesen, TextDesen, CotaDesen, SageataDesen, CurbaDesen]


class ZonaDesen(TypedDict):
    """Dreptunghiul unei secțiuni (reazem stânga / câmp / reazem dreapta): evidențierea și ținta săgeților."""

    deschidere: int
    sectiune: Literal["st", "jos", "dr"]
    x: float
    y: float
    latime: float
    inaltime: float


class SerieDesen(TypedDict):
    """O mărime citită cu cursorul: `puncte` = (abscisa din desen, valoarea reală), liniar între ele."""

    grup: str
    nume: str
    puncte: list[Punct]


class DiagramaDesen(TypedDict):
    """Locul unei diagrame (de la o față de reazem la cealaltă) și mărimile ei."""

    deschidere: int
    unitate: str
    x1: float
    x2: float
    y1: float
    y2: float
    serii: list[SerieDesen]


class Desen(TypedDict):
    """Un desen complet: limitele, elementele în ordinea suprapunerii, zonele active și diagramele de citit cu
    cursorul. `nota` = ce trebuie știut despre desen, într-un rând."""

    vedere: Vedere
    titlu: str
    scara_text: float
    limite: LimiteDesen
    elemente: list[ElementDesen]
    zone: list[ZonaDesen]
    diagrame: list[DiagramaDesen]
    nota: str


def cheie(rol: str, deschidere: int, sectiune: str | None = None) -> CheieDesen:
    return {"rol": rol, "deschidere": deschidere, "sectiune": sectiune}


def _r(v: float) -> float:
    return round(float(v), 2)


class Plansa:
    """Adună elementele unui desen. `k` = scara textului (grinzile lungi se văd de mai departe)."""

    def __init__(self, vedere: str, k: float = 1.0):
        self.vedere, self.k = vedere, k
        self.elemente: list[dict] = []
        self.zone: list[ZonaDesen] = []
        self.diagrame: list[DiagramaDesen] = []
        self.nota = ""
        self._folosite: dict[str, int] = {}

    def _pune(self, tip: str, strat: str, rol: str, ordine: int, *, id_: str = "", stare: str = "neutru",
              tinta: CheieDesen | None = None, **date) -> dict:
        """`id_` rămâne același când se schimbă armarea, ca interfața să anime elementul, nu să îl refacă."""
        baza = id_ or f"{rol}-{tip}"
        n = self._folosite[baza] = self._folosite.get(baza, 0) + 1
        e = {"tip": tip, "id": baza if n == 1 else f"{baza}~{n}", "strat": strat, "rol": rol, "stare": stare,
             "cheie": tinta, "ordine": ordine, **date}
        self.elemente.append(e)
        return e

    def linie(self, x1, y1, x2, y2, grosime, strat, rol, ordine, **o) -> dict:
        return self._pune("linie", strat, rol, ordine, x1=_r(x1), y1=_r(y1), x2=_r(x2), y2=_r(y2),
                          grosime=_r(grosime), **o)

    def traseu(self, linii, grosime, strat, rol, ordine, **o) -> dict:
        return self._pune("traseu", strat, rol, ordine, linii=[[(_r(x), _r(y)) for x, y in l] for l in linii],
                          grosime=_r(grosime), **o)

    def curba(self, puncte, grosime, strat, ordine, *, plin=False, punctat=False, **o) -> dict:
        return self._pune("curba", strat, "diagrama", ordine, puncte=[(_r(x), _r(y)) for x, y in puncte],
                          grosime=_r(grosime), plin=plin, punctat=punctat, **o)

    def dreptunghi(self, x1, y1, x2, y2, grosime, strat, rol, ordine, *, raza=0.0, plin=True, **o) -> dict:
        puncte = [(_r(x), _r(y)) for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
        return self._pune("poligon", strat, rol, ordine, puncte=puncte, raza=_r(raza), plin=plin,
                          grosime=_r(grosime), **o)

    def cerc(self, x, y, raza, strat, rol, ordine, **o) -> dict:
        return self._pune("cerc", strat, rol, ordine, x=_r(x), y=_r(y), raza=_r(raza), **o)

    def text(self, text: str, x, y, marime, ancora="stanga", *, strat="cote", rol="eticheta", ordine=O_ETICHETE,
             aldin=False, numar: NumarDesen | None = None, **o) -> dict:
        return self._pune("text", strat, rol, ordine, x=_r(x), y=_r(y), text=text, numar=numar,
                          marime=_r(marime * self.k), ancora=ancora, aldin=aldin, **o)

    def cota(self, x1, x2, y, text: str, marime, **o) -> dict:
        return self._pune("cota", "cote", "cota", O_COTE, x1=_r(x1), x2=_r(x2), y=_r(y), text=text,
                          marime=_r(marime * self.k), **o)

    def sageata(self, a: Punct, c: Punct, b: Punct, text: str, marime, grosime, **o) -> dict:
        return self._pune("sageata", "redistribuire", "sageata", O_SAGETI, x1=_r(a[0]), y1=_r(a[1]), cx=_r(c[0]),
                          cy=_r(c[1]), x2=_r(b[0]), y2=_r(b[1]), text=text, marime=_r(marime), grosime=_r(grosime), **o)

    def zona(self, i: int, sectiune: str, x1, x2, y1, y2) -> None:
        self.zone.append({"deschidere": i, "sectiune": sectiune, "x": _r(x1), "y": _r(y1), "latime": _r(x2 - x1),
                          "inaltime": _r(y2 - y1)})

    def diagrama(self, i: int, unitate: str, x1, x2, y1, y2, serii: list[tuple[str, str, list[Punct]]]) -> None:
        """`serii`: (grupul, numele, punctele) fiecărei mărimi citite cu cursorul."""
        self.diagrame.append({"deschidere": i, "unitate": unitate, "x1": _r(x1), "x2": _r(x2), "y1": _r(y1), "y2": _r(y2),
                              "serii": [{"grup": g, "nume": n, "puncte": [(_r(x), _r(v)) for x, v in p]}
                                        for g, n, p in serii]})

    def reazeme(self) -> list[Cutie]:
        """Dreptunghiurile reazemelor desenate, ca etichetele să le ocolească."""
        return [cutie(e) for e in self.elemente if e["strat"] == "reazem"]

    def gaseste(self, rol: str, i: int, sectiune: str | None = None) -> dict | None:
        """Textul cu cheia dată (ancora săgeților și a etichetelor puse lângă el)."""
        c = cheie(rol, i, sectiune)
        return next((e for e in self.elemente if e["tip"] == "text" and e["cheie"] == c), None)

    def desen(self, titlu: str, margine: float = 100.0) -> Desen:
        cutii = [cutie(e) for e in self.elemente] or [(0.0, 0.0, 1000.0, 1000.0)]
        x1, y1 = min(c[0] for c in cutii) - margine, min(c[1] for c in cutii) - margine
        x2, y2 = max(c[2] for c in cutii) + margine, max(c[3] for c in cutii) + margine
        elemente = sorted(self.elemente, key=lambda e: _PLAN.get(e["rol"], 5) if e["tip"] != "text" else 5)
        return {"vedere": self.vedere, "titlu": titlu, "scara_text": self.k, "elemente": elemente, "zone": self.zone,
                "diagrame": self.diagrame, "nota": self.nota,
                "limite": {"x": _r(x1), "y": _r(y1), "latime": _r(x2 - x1), "inaltime": _r(y2 - y1)}}


def cutie(e: dict) -> Cutie:
    """Dreptunghiul (x1, y1, x2, y2) ocupat de un element."""
    tip = e["tip"]
    if tip == "text":
        return cutie_text(e)
    if tip == "cerc":
        return e["x"] - e["raza"], e["y"] - e["raza"], e["x"] + e["raza"], e["y"] + e["raza"]
    if tip == "cota":
        return e["x1"], e["y"] - 1.9 * e["marime"], e["x2"], e["y"] + 90
    if tip == "linie":
        puncte = [(e["x1"], e["y1"]), (e["x2"], e["y2"])]
    elif tip == "sageata":
        mx, my = varf_curba(e)
        puncte = [(e["x1"], e["y1"]), (e["x2"], e["y2"]), (mx, my - e["marime"]), (mx, my + e["marime"])]
    else:
        puncte = e["puncte"] if "puncte" in e else [p for l in e["linii"] for p in l]
    return (min(p[0] for p in puncte), min(p[1] for p in puncte), max(p[0] for p in puncte),
            max(p[1] for p in puncte))


def varf_curba(e: dict) -> Punct:
    """Mijlocul curbei unei săgeți (acolo stă textul ei)."""
    return 0.25 * e["x1"] + 0.5 * e["cx"] + 0.25 * e["x2"], 0.25 * e["y1"] + 0.5 * e["cy"] + 0.25 * e["y2"]


def triunghi_varf(e: dict) -> list[Punct]:
    """Vârful săgeții, pe tangenta de la capăt."""
    ux, uy = e["x2"] - e["cx"], e["y2"] - e["cy"]
    lung = math.hypot(ux, uy) or 1.0
    ux, uy, h = ux / lung, uy / lung, 6 * e["grosime"]
    x, y = e["x2"], e["y2"]
    return [(x, y), (x - h * ux - h / 2 * uy, y - h * uy + h / 2 * ux), (x - h * ux + h / 2 * uy, y - h * uy - h / 2 * ux)]


def muta(e: dict, dx: float, dy: float) -> None:
    """Deplasează un element pe loc."""
    for k in ("x", "x1", "x2", "cx"):
        if k in e:
            e[k] = _r(e[k] + dx)
    for k in ("y", "y1", "y2", "cy"):
        if k in e:
            e[k] = _r(e[k] + dy)
    if "puncte" in e:
        e["puncte"] = [(_r(x + dx), _r(y + dy)) for x, y in e["puncte"]]
    if "linii" in e:
        e["linii"] = [[(_r(x + dx), _r(y + dy)) for x, y in l] for l in e["linii"]]
