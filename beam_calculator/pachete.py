"""Înfașurători pe niveluri cu păstrarea grinzilor sursă."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from math import isclose
from uuid import uuid4

from .proiect import CAPETE, EFORTURI, DeschidereProiect, GrindaProiect, Proiect, lungime_ax


def _schema(g: GrindaProiect) -> tuple:
    return tuple((d.eticheta, d.reazem_st.get("tip"), d.reazem_dr.get("tip")) for d in g.deschideri)


def _compatibile(a: GrindaProiect, b: GrindaProiect) -> bool:
    if a.materiale != b.materiale or a.armare_continua != b.armare_continua:
        return False
    for x, y in zip(a.deschideri, b.deschideri):
        i, j = x.intrari, y.intrari
        if any(i.get(k) != j.get(k) for k in ("b", "h", "dc", "etrieri", "etrieri_zone", "lungimi_zone")):
            return False
        geometrie = [(x.lumina(), y.lumina()), (lungime_ax(i), lungime_ax(j))]
        for r, s in ((x.reazem_st, y.reazem_st), (x.reazem_dr, y.reazem_dr)):
            geometrie.extend((r.get(k) or 0, s.get(k) or 0) for k in ("zona", "dincolo"))
        if not all(isclose(float(u), float(v), abs_tol=1e-6) for u, v in geometrie):
            return False
    return True


def _infasoara(d: DeschidereProiect, nume: str, surse: list[tuple[GrindaProiect, DeschidereProiect]]) -> dict:
    """Pune în deschiderea pachetului eforturile cele mai mari dintre deschiderile sursă; întoarce de unde vine
    fiecare."""
    provenienta = {}
    for c in CAPETE:
        for e in EFORTURI:
            def valoare(x):
                return x[1].intrari["eforturi"][c][e]

            control = min(surse, key=valoare) if e == "M_min" else max(
                surse, key=(lambda x: abs(valoare(x))) if e == "V_G" else valoare)
            g, src = control
            d.intrari["eforturi"][c][e] = valoare(control)
            detalii = (src.etabs or {}).get({"I": "capat_i", "camp": "camp", "J": "capat_j"}[c]) or {}
            provenienta[f"{c}.{e}"] = {"grinda": g.id, "etaj": g.etaj, "obiect": src.nume,
                                       "statie": detalii.get("statie", src.intrari["statii"][c]), "etabs": detalii}
            d.intrari["surse"][f"{c}.{e}"] = f"Pachet {nume}: {g.titlu} @ {g.etaj}"
    V = [x.intrari["V_calcul"] for _, x in surse if x.intrari.get("V_calcul")]
    d.intrari["V_calcul"] = {c: {k: max(v[c][k] for v in V) for k in ("V", "V_seism")}
                             for c in ("I", "J")} if V else None
    return provenienta


def actualizeaza_eforturi(pr: Proiect, g: GrindaProiect) -> bool:
    """Reface eforturile grinzii de pachet din sursele ei, după ce acestea s-au schimbat; armarea rămâne. Eforturile
    introduse manual în pachet nu se ating. Întoarce dacă s-a schimbat ceva."""
    surse = [x for i in g.surse_pachet if (x := pr.grinda(i)) and len(x.deschideri) == len(g.deschideri)]
    if not surse:
        return False
    schimbat = False
    for i, d in enumerate(g.deschideri):
        vechi = deepcopy(d.intrari)
        din_pachet = {k for k, v in (vechi.get("surse") or {}).items() if str(v).startswith("Pachet ")}
        d.etabs = {**(d.etabs or {}), "surse_pachet": _infasoara(d, g.pachet, [(x, x.deschideri[i]) for x in surse])}
        for c in CAPETE:
            for e in EFORTURI:
                if f"{c}.{e}" not in din_pachet:
                    d.intrari["eforturi"][c][e] = vechi["eforturi"][c][e]
                    d.intrari["surse"].pop(f"{c}.{e}", None)
        schimbat |= d.intrari != vechi
    return schimbat


def formeaza(pr: Proiect, nume: str, niveluri: list[str], *, inlocuieste: bool = False) -> list[GrindaProiect]:
    """Un obiect de armare pe grindă și schemă; sursele rămân în proiect."""
    niveluri = list(dict.fromkeys(niveluri))
    if not nume.strip() or not niveluri or any(not n.strip() for n in niveluri):
        raise ValueError("Pachetul are nevoie de nume și niveluri explicite.")
    if nume in pr.pachete and not inlocuieste:
        raise ValueError(f"Pachetul {nume} există deja. Folosește --inlocuieste pentru a-l regenera.")
    surse = [g for g in pr.grinzi if not g.pachet and g.etaj in niveluri]
    lipsa = set(niveluri) - {g.etaj for g in surse}
    if lipsa:
        raise ValueError(f"Niveluri fără grinzi sursă: {', '.join(sorted(lipsa))}")
    familii = defaultdict(dict)
    for g in surse:
        # Lanțurile cu același prim tronson rămân în aceeași familie când schema se schimbă.
        familie = g.familie or (g.membri or [g.titlu])[0]
        variante = familii[familie]
        variante.setdefault(_schema(g), []).append(g)
    out = []
    for familie, variante in familii.items():
        folosite = set()
        for k, grup in enumerate(variante.values(), 1):
            if len({g.etaj for g in grup}) != len(grup) or any(g.etaj in folosite for g in grup):
                raise ValueError(f"Identitate ambiguă pentru grinda {familie} în pachetul {nume}.")
            folosite.update(g.etaj for g in grup)
            prima = grup[0]
            if not all(_compatibile(prima, g) for g in grup[1:]):
                nivele = ", ".join(g.etaj for g in grup)
                raise ValueError(f"{familie} ({nivele}): aceeași schemă cu geometrie sau date de calcul diferite.")
            nou = deepcopy(prima)
            nou.id = uuid4().hex[:12]
            nou.etaj = nume
            nou.pachet = nume
            nou.sursa = "pachet"
            nou.surse_pachet = [g.id for g in grup]
            if len(variante) > 1:
                nou.titlu += f" [varianta {k}]"
                nou.titlu_initial += f" [varianta {k}]" if nou.titlu_initial else ""
            for i, d in enumerate(nou.deschideri):
                d.rezultat = None
                d.intrari["L0"] = prima.deschideri[i].lumina()
                for cheie in ("diagrama_V_G", "redistribuire_camp", "redistribuire_reazeme", "redistribuire_verticala"):
                    d.intrari.pop(cheie, None)
                candidat = [(g, g.deschideri[i]) for g in grup]
                provenienta = _infasoara(d, nume, candidat)
                d.intrari["statii"] = dict.fromkeys(CAPETE)
                d.etabs = {"surse_pachet": provenienta,
                           "avertizari": list(dict.fromkeys(w for _, src in candidat
                                                           for w in (src.etabs or {}).get("avertizari", [])))}
            out.append(nou)
    pr.grinzi = [g for g in pr.grinzi if g.pachet != nume] + out
    pr.pachete[nume] = niveluri
    return out
