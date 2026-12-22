"""Exportul SVG al unui desen. Culorile vin din temă; ecranul are propriile culori, din variabilele CSS."""

from __future__ import annotations

import re
from html import escape

from .etichete import INALTIME, latime_text
from .primitive import Desen, triunghi_varf, varf_curba

# tipar: fundal alb, tonuri de gri, culoare numai la armături, stări și redistribuiri
TEMA_TIPAR = {
    "fundal": "#ffffff", "beton": "#eceef0", "beton_contur": "#4a4d52", "reazem": "#c9ccd1", "text": "#1c1d1f",
    "text_secundar": "#5c5f66", "armare": "#b3261e", "etrieri": "#1f5fa8", "inclinate": "#b3261e",
    "redistribuire": "#8a5a00", "eforturi": "#6b6f78", "capacitate": "#1c1d1f", "ok": "#1e7a3c", "nu": "#b3261e",
}
_INDICE = re.compile(r"\b(M|V|A|c)_(Rd,s|Rd|Ed|etr|G|sup|inf|s)\b(.?)")  # semnul de după indice revine pe rând
OPACITATE = ' fill-opacity="0.18"'  # umplerea eforturilor
_ANCORE = {"stanga": "start", "centru": "middle", "dreapta": "end"}
_STRATURI = {"armare", "etrieri", "inclinate", "redistribuire", "eforturi", "capacitate"}  # cu culoarea lor din temă
_DEPASIRI = ("nu", "redistribuire")  # stările hașurate pe diagrame


def _n(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _culoare(e: dict, t: dict) -> str:
    if e["stare"] != "neutru":
        return t[e["stare"]]
    if e["strat"] in _STRATURI:
        return t[e["strat"]]
    return t["text"] if e["rol"] == "titlu" else t["text_secundar"]


def _puncte(p) -> str:
    return " ".join(f"{_n(x)},{_n(y)}" for x, y in p)


def _indici(text: str, marime: float) -> str:
    """„M_Rd” scris cu indice."""
    jos = _n(0.18 * marime)
    return _INDICE.sub(rf'\1<tspan dy="{jos}" font-size="{_n(0.72 * marime)}">\2</tspan>'
                       rf'<tspan dy="-{jos}">\3</tspan>', escape(text))


def _text(x, y, text, marime, culoare, ancora="centru", aldin=False) -> str:
    return (f'<text x="{_n(x)}" y="{_n(y + marime * 0.36)}" font-size="{_n(marime)}" fill="{culoare}" '
            f'text-anchor="{_ANCORE[ancora]}" xml:space="preserve"{" font-weight=" + chr(34) + "600" + chr(34) if aldin else ""}>'
            f"{_indici(text, marime)}</text>")


def _poligon(e: dict, t: dict) -> str:
    contur = f'stroke="{t["beton_contur"]}" stroke-width="{_n(e["grosime"])}"'
    (x1, y1), _, (x2, y2), _ = e["puncte"]
    if not e["plin"]:
        umplere, contur = "none", f'stroke="{_culoare(e, t)}" stroke-width="{_n(e["grosime"])}"'
    elif e["rol"] in ("perete", "grinda"):
        umplere = f"url(#hasura-{e['rol']})"
    else:
        umplere = t["beton"] if e["rol"] == "beton" else t["reazem"]
    return (f'<rect x="{_n(x1)}" y="{_n(y1)}" width="{_n(x2 - x1)}" height="{_n(y2 - y1)}" rx="{_n(e["raza"])}" '
            f'fill="{umplere}" {contur}/>')


def _curba(e: dict, t: dict) -> str:
    c, puncte = _culoare(e, t), _puncte(e["puncte"])
    if e["plin"]:
        umplere = f'url(#hasura-{e["stare"]})' if e["stare"] in _DEPASIRI else c
        return f'<polygon points="{puncte}" fill="{umplere}"{"" if e["stare"] in _DEPASIRI else OPACITATE}/>'
    linie = f' stroke-dasharray="{_n(4 * e["grosime"])} {_n(3 * e["grosime"])}"' if e["punctat"] else ""
    return f'<polyline points="{puncte}" fill="none" stroke="{c}" stroke-width="{_n(e["grosime"])}"{linie}/>'


def _cota(e: dict, t: dict) -> str:
    x1, x2, y, c = e["x1"], e["x2"], e["y"], t["text_secundar"]
    cale = f"M{_n(x1)} {_n(y)}H{_n(x2)}" + "".join(
        f"M{_n(x)} {_n(y - 60)}V{_n(y + 60)}M{_n(x - 30)} {_n(y + 30)}L{_n(x + 30)} {_n(y - 30)}" for x in (x1, x2))
    return (f'<path d="{cale}" fill="none" stroke="{c}" stroke-width="6"/>'
            + _text((x1 + x2) / 2, y - 1.2 * e["marime"], e["text"], e["marime"], c))


def _sageata(e: dict, t: dict) -> str:
    c, (mx, my), m = _culoare(e, t), varf_curba(e), e["marime"]
    lat = latime_text(e["text"], m, True) + m * 0.5
    return (f'<path d="M{_n(e["x1"])} {_n(e["y1"])}Q{_n(e["cx"])} {_n(e["cy"])} {_n(e["x2"])} {_n(e["y2"])}" '
            f'fill="none" stroke="{c}" stroke-width="{_n(e["grosime"])}"/>'
            f'<polygon points="{_puncte(triunghi_varf(e))}" fill="{c}"/>'
            f'<rect x="{_n(mx - lat / 2)}" y="{_n(my - m * INALTIME / 2)}" width="{_n(lat)}" '
            f'height="{_n(m * INALTIME)}" fill="{t["fundal"]}"/>' + _text(mx, my, e["text"], m, c, aldin=True))


def _element(e: dict, t: dict) -> str:
    tip, c = e["tip"], _culoare(e, t)
    if tip == "linie":
        return (f'<path d="M{_n(e["x1"])} {_n(e["y1"])}L{_n(e["x2"])} {_n(e["y2"])}" fill="none" stroke="{c}" '
                f'stroke-width="{_n(e["grosime"])}"/>')
    if tip == "traseu":
        cale = "".join("M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in l) for l in e["linii"])
        return f'<path d="{cale}" fill="none" stroke="{c}" stroke-width="{_n(e["grosime"])}"/>'
    if tip == "cerc":
        return f'<circle cx="{_n(e["x"])}" cy="{_n(e["y"])}" r="{_n(e["raza"])}" fill="{c}"/>'
    if tip == "text":
        return _text(e["x"], e["y"], e["text"], e["marime"], c, e["ancora"], e["aldin"])
    return {"poligon": _poligon, "cota": _cota, "sageata": _sageata, "curba": _curba}[tip](e, t)


def _hasuri(t: dict) -> str:
    linii = {"perete": "M0 80L80 0", "grinda": "M0 80L80 0M0 0L80 80"}
    return "<defs>" + "".join(
        f'<pattern id="hasura-{k}" width="80" height="80" patternUnits="userSpaceOnUse"><rect width="80" height="80" '
        f'fill="{t["fundal"]}"/><path d="{d}" stroke="{t["reazem"]}" stroke-width="8"/></pattern>'
        for k, d in linii.items()) + "".join(
        f'<pattern id="hasura-{k}" width="60" height="60" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<path d="M0 0V60" stroke="{t[k]}" stroke-width="26"/></pattern>' for k in _DEPASIRI) + "</defs>"


def ca_svg(desen: Desen, tema: dict[str, str] | None = None, latime: int | None = 2400, straturi=None) -> str:
    """Desenul ca SVG. `latime` în pixeli (None: fără mărime fixă, pentru raport); `straturi`: numai cele date."""
    t, l = {**TEMA_TIPAR, **(tema or {})}, desen["limite"]
    marime = "" if latime is None else (f' width="{latime}" height="'
                                        f'{max(1, round(latime * l["inaltime"] / max(l["latime"], 1e-9)))}"')
    corp = "\n".join(_element(e, t) for e in desen["elemente"] if straturi is None or e["strat"] in straturi)
    return (f'<svg xmlns="http://www.w3.org/2000/svg"{marime} viewBox="{_n(l["x"])} {_n(l["y"])} {_n(l["latime"])} '
            f'{_n(l["inaltime"])}" font-family="Segoe UI, Arial, sans-serif" stroke-linecap="round" '
            f'stroke-linejoin="round">\n<title>{escape(desen["titlu"])}</title>{_hasuri(t)}'
            f'<rect x="{_n(l["x"])}" y="{_n(l["y"])}" width="{_n(l["latime"])}" height="{_n(l["inaltime"])}" '
            f'fill="{t["fundal"]}"/>\n{corp}\n</svg>\n')
