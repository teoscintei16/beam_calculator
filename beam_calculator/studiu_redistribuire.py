"""Studiu de eforturi pe diagrame semnate, pe fiecare caz în parte."""

from __future__ import annotations

from collections import defaultdict
from math import isfinite


def _extreme(randuri):
    a = min(randuri, key=lambda x: x["M"])
    b = max(randuri, key=lambda x: x["M"])
    v = max(randuri, key=lambda x: abs(x["V"]))
    return {"M_min": a, "M_max": b, "V_max_abs": v}


def _studiu_deschidere(d: dict, fractie: float, semn: int) -> dict:
    if not d["id"] or any(not isinstance(d[c], str) or not d[c] for c in ("nod_I", "nod_J")):
        raise ValueError("Deschiderea trebuie să aibă identificator și noduri I/J.")
    if d["nod_I"] == d["nod_J"]:
        raise ValueError(f"{d['id']}: nodurile I și J trebuie să fie distincte.")
    if not all(type(d.get(f"redistribuie_{c}", False)) is bool for c in ("I", "J")):
        raise ValueError(f"{d['id']}: redistribuie_I/J trebuie să fie true sau false.")
    original = []
    for r in d["statii"]:
        valori = {k: float(r[k]) for k in ("x", "M", "V")}
        if not all(isfinite(x) for x in valori.values()):
            raise ValueError(f"{d['id']}: stații sau eforturi nefinite.")
        original.append({**r, **valori})
    original.sort(key=lambda r: r["x"])
    x0, x1 = original[0]["x"], original[-1]["x"]
    if x0 < 0 or x1 - x0 <= 1e-6 or len({r["x"] for r in original}) < 3:
        raise ValueError(f"{d['id']}: sunt necesare I, J și cel puțin o stație interioară distinctă.")
    if sum(r["x"] == x0 for r in original) != 1 or sum(r["x"] == x1 for r in original) != 1:
        raise ValueError(f"{d['id']}: eforturile la capete sunt ambigue.")
    di = fractie * max(0.0, -original[0]["M"]) if d.get("redistribuie_I") else 0.0
    dj = fractie * max(0.0, -original[-1]["M"]) if d.get("redistribuie_J") else 0.0
    panta = (dj - di) / (x1 - x0)
    ajustat = [{**r, "M": r["M"] + di + (r["x"] - x0) * panta, "V": r["V"] + semn * panta} for r in original]
    return {"id": d["id"], "nod_I": d["nod_I"], "nod_J": d["nod_J"], "delta_M_I": di, "delta_M_J": dj,
            "delta_V": semn * panta, "initial": original, "studiu": ajustat,
            "extreme_initiale": _extreme(original), "extreme_studiu": _extreme(ajustat)}


def studiu(date: dict, procent: float) -> dict:
    """x în m, M în kNm, V în kN. Pozitiv la încovoierea de câmp."""
    if not 0 <= procent < 100:
        raise ValueError("Procentul trebuie să fie în intervalul [0, 100).")
    semn = date["semn_dM_dx"]
    if type(semn) is not int or semn not in (-1, 1):
        raise ValueError("semn_dM_dx trebuie să fie 1 sau -1, potrivit convenției pentru V.")
    out = []
    vazute = set()
    for c in date["cazuri"]:
        if c["tip"] not in ("static_liniar", "combinatie_statica_liniara"):
            raise ValueError(f"{c['id']}: este necesară o diagramă statică semnată, fără înfășurătoare.")
        if not c["id"] or c["id"] in vazute or not c["deschideri"]:
            raise ValueError("Fiecare caz trebuie să aibă un ID unic și cel puțin o deschidere.")
        vazute.add(c["id"])
        deschideri = [_studiu_deschidere(d, procent / 100, semn) for d in c["deschideri"]]
        if len({d["id"] for d in deschideri}) != len(deschideri):
            raise ValueError(f"{c['id']}: identificatori de deschidere duplicați.")
        noduri = defaultdict(float)
        for d in deschideri:
            noduri[d["nod_I"]] += d["delta_M_I"]
            noduri[d["nod_J"]] -= d["delta_M_J"]
        out.append({"id": c["id"], "deschideri": deschideri, "delta_moment_la_noduri": dict(noduri)})
    if not out:
        raise ValueError("Nu există cazuri de studiat.")
    return {"status": "studiu", "procent": procent, "cazuri": out, "noduri_verificate": False,
            "unitati": {"x": "m", "M": "kNm", "V": "kN"}}
