"""Calculul unei grinzi întregi: toate deschiderile, redistribuirea pe reazemele comune și atenționările.

`calcul.calculeaza` verifică o singură deschidere, pe date de intrare; aici se leagă de proiect. Linia de comandă,
serverul MCP și ambele interfețe trec prin aceste funcții, deci dau același verdict.
"""

from __future__ import annotations

from collections.abc import Iterable

from . import armare as arm
from .proiect import SECTIUNI, GrindaProiect, Proiect, abateri_reguli, configuratie, date_deschidere


def calculeaza_grinda(g: GrindaProiect, prag: float = 0.9, redistribuire: bool = True,
                      reguli: dict | None = None) -> list[dict]:
    """Calculează toate deschiderile; scrie rezumatul în proiect (`rezultat`), cu redistribuirea pe reazemele
    comune și atenționările (după `reguli`, regulile de armare ale proiectului), și îl întoarce."""
    from . import redistribuire as red
    from .avertizari import rezultat_deschidere
    from .calcul import calculeaza
    from .date_intrare import DateInvalide

    out = []
    for d in g.deschideri:
        x = {"deschidere": d.index, "eticheta": d.eticheta}
        try:
            r = calculeaza(date_deschidere(d, g.materiale, f"{d.eticheta} / {g.etaj} – D{d.index}"))
        except DateInvalide as e:
            d.rezultat = None
            out.append({**x, "ok": None, "erori": list(e.erori)})
            continue
        d.rezultat = rezultat_deschidere(g, d, r, reguli)
        out.append({**x, "armare": {k: arm.text(configuratie(d.intrari, k)) for k in SECTIUNI},
                    "avertizari": list((d.etabs or {}).get("avertizari", [])) + abateri_reguli(d.intrari)})
    transferuri = red.aplica(g, prag, redistribuire)
    for i, (x, d) in enumerate(zip(out, g.deschideri)):
        if d.rezultat is not None:
            x.update({**d.rezultat, "armare": x["armare"], "avertizari": x["avertizari"]})
            x["mesaje"] = list(x.get("mesaje", [])) + [red.text(g, t) for t in transferuri
                                                        if i in (t.cedeaza[0], t.preia[0])]
    return out


def calculeaza_grinzi(p: Proiect, grinzi: Iterable[GrindaProiect]) -> None:
    """Calculează grinzile date cu regulile proiectului."""
    from .redistribuire import prag_din_reguli
    prag, activ = prag_din_reguli(p.reguli_armare)
    for g in grinzi:
        calculeaza_grinda(g, prag, activ, p.reguli_armare)


def reverifica(p: Proiect) -> list[str]:
    """Recalculează grinzile care au rezultate, cu verificările de acum; întoarce titlurile celor mai defavorabile
    decât fuseseră salvate. Un „verificat” scris de o versiune mai veche nu se arată mai departe."""
    from .avertizari import stare_grinda
    ordine = {"ok": 0, "atentie": 1, "nu": 2}
    de_calculat = [g for g in p.grinzi if any(d.rezultat is not None for d in g.deschideri)]
    vechi = {g.id: ordine.get(stare_grinda(g) or "", 2) for g in de_calculat}
    calculeaza_grinzi(p, de_calculat)
    return [g.titlu for g in de_calculat if ordine.get(stare_grinda(g) or "", 2) > vechi[g.id]]
