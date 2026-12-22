"""Textele desenelor: mărimea lor (fără o bibliotecă de fonturi) și formulările comune."""

from __future__ import annotations

from .. import armare as arm
from ..date_intrare import etrieri_din_liste
from ..formatare import raport as fmt_raport
from ..propunere.etrieri import etrier_text

Cutie = tuple[float, float, float, float]  # x1, y1, x2, y2

TEXT = 110.0  # mm, mărimea textelor principale
TEXT_MIC = 90.0
INALTIME = 1.33  # înălțimea rândului / mărimea fontului (Segoe UI)
NOTA = ("Lungimile barelor sunt schematice: barele de jos ancorate în reazeme, cele de pe reazeme intră L₀/3 "
        "în deschidere. Ancorarea și înnădirile nu sunt calculate.")

# lățimile caracterelor Segoe UI, în miimi din mărimea fontului; cele care lipsesc au lățimea medie
_LATIMI = {
    239: "|", 217: ",.:;·", 230: "'", 242: "ijlî", 268: "I`Î", 274: " ", 284: "!", 302: "()[]{}", 313: "f",
    339: "tț", 348: "r", 366: "₀²³", 377: "„”°", 390: "/\\", 400: "-*", 424: "sș", 448: "?z", 462: "cxζ",
    471: "L", 484: "yvF", 500: "–kE", 509: "aăâ", 523: "eTȚγ", 539: "0123456789$_", 553: "YSȘΣ", 566: "hnu",
    573: "BZKP", 588: "bdgpqoXδρ#", 610: "CR", 645: "AĂÂVΔ", 684: "+=<>×÷±−~≥≤GU", 705: "DHw", 754: "OQNØΦφ&",
    817: "%✘∞", 863: "→←m", 939: "⇄WM@", 1000: "—", 1373: "✔⚠",
}
_LATIME = {c: v / 1000 for v, sir in _LATIMI.items() for c in sir}
_MEDIE, _ALDIN = 0.56, 1.06


def latime_text(text: str, marime: float, aldin: bool = False) -> float:
    return sum(_LATIME.get(c, _MEDIE) for c in text) * marime * (_ALDIN if aldin else 1.0)


def cutie_text(e: dict) -> Cutie:
    b = latime_text(e["text"], e["marime"], e["aldin"])
    x = e["x"] - {"stanga": 0.0, "centru": b / 2, "dreapta": b}[e["ancora"]]
    h = e["marime"] * INALTIME / 2
    return x, e["y"] - h, x + b, e["y"] + h


# ---------------------------------------------------------------- formulări


def text_armare(cfg) -> str:
    """„3Ø20”, „2Ø22 + 2Ø16”, „3Ø20 / 2Ø16” (rândurile, de la margine spre interior)."""
    return arm.text(cfg)


def text_etrieri(etrieri) -> str:
    return " + ".join(etrier_text(e) for e in etrieri) or "—"


def linii_etrieri(intrari: dict) -> list[str]:
    """Etrierii deschiderii, câte un rând pentru fiecare set sau, cu armare pe zone, pentru fiecare zonă: pe un
    singur rând, eticheta ar fi mai lungă decât deschiderea."""
    baza, zone = etrieri_din_liste(intrari.get("etrieri") or []), intrari.get("etrieri_zone") or {}
    if not zone:
        seturi = [etrier_text(e) for e in baza] or ["—"]
        return [f"etrieri: {seturi[0]}", *(f"+ {x}" for x in seturi[1:])]
    return [f"etrieri {nume}: {text_etrieri(etrieri_din_liste(zone[z]) if z in zone else baza)}"
            for z, nume in (("I", "st"), ("camp", "câmp"), ("J", "dr"))]


def sectiune_rezultat(rezultat: dict | None, sectiune: str) -> dict:
    return ((rezultat or {}).get("sectiuni") or {}).get(sectiune) or {}


def redistribuire_sectiune(rezultat: dict | None, sectiune: str) -> dict | None:
    r = sectiune_rezultat(rezultat, sectiune).get("redistribuire")
    return r if r and r.get("ok") else None


def raport_sectiune(rezultat: dict | None, sectiune: str, prefix: str = "") -> dict | None:
    """Textul M_Rd / M_Ed al secțiunii, cu starea lui, sau None (necalculată). Rapoartele se rotunjesc în jos.
    Cu redistribuire: „0.95 → 1.00 ⇄” pe fața care cedează, „1.35 → 1.28 ⇄” pe cea care preia."""
    s = sectiune_rezultat(rezultat, sectiune)
    if s.get("raport") is None:
        return None
    r = redistribuire_sectiune(rezultat, sectiune)
    if r:
        return {"text": f"{prefix}{fmt_raport(s['raport'])} → {fmt_raport(r['raport_final'])} ⇄", "numar": None,
                "stare": "redistribuire"}
    ok = bool(s.get("ok"))
    sufix = " ✔" if ok else " ✘"
    return {"text": f"{prefix}{fmt_raport(s['raport'])}{sufix}", "stare": "ok" if ok else "nu",
            "numar": {"prefix": prefix, "valoare": float(s["raport"]), "sufix": sufix}}
