"""Ce se schimbă în proiect: comparația dintre proiectul de pe disc (sau cel din fereastră) și cel care s-ar scrie.

Aceeași comparație în CLI (`--simulare` pe comenzile care scriu proiectul: nimic nu se scrie, se afișează ce s-ar
schimba) și în interfață (previzualizarea înainte de înlocuirea grinzilor din ETABS, de aplicarea propunerii de
armare și de „Propune și calculează tot”).

    diferente_proiect(vechi, nou, recalculeaza=None) -> dict   # grinzi adăugate / șterse / înlocuite / modificate
    text_diferente(d) -> str                                   # textul pentru om
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict

from . import armare as arm
from .avertizari import NUME_STARE, stare
from .date_intrare import etrieri_din_liste

_SECTIUNI = (("st", "reazem st"), ("jos", "câmp"), ("dr", "reazem dr"))
_ZONE = (("I", "I"), ("camp", "câmp"), ("J", "J"))
_EFORTURI = ("M_max", "M_min", "V_G")
_REDISTRIBUIRI = (("redistribuire_camp", "redistribuirea reazem → câmp"),
                  ("redistribuire_reazeme", "redistribuirea pe reazemele comune"),
                  ("redistribuire_verticala", "redistribuirea pe verticală"))
# cheile deschiderii comparate explicit; celelalte apar ca „alte date” dacă diferă
_CHEI_DESCHIDERE = {"b", "h", "L", "L0", "dc", "armare", "armare_detaliu", "etrieri", "etrieri_zone", "inclinate",
                    "eforturi", *(k for k, _ in _REDISTRIBUIRI)}
_CAMPURI_GRINDA = (("titlu", "titlul"), ("etaj", "etajul"), ("materiale", "materialele"),
                   ("armare_continua", "armătura continuă pe reazeme"), ("avertizari", "avertizările lanțului"))
_CAMPURI_PROIECT = (("model_etabs", "modelul ETABS"), ("combinatie_seismica", "combinația pentru M"),
                    ("combinatie_gravitationala", "combinația pentru V_G"), ("ignorate", "barele ignorate"),
                    ("eforturi_reazem", "momentul pe reazem"), ("perete_max", "lungimea maximă a peretelui"),
                    ("reguli_armare", "regulile de armare"),
                    ("antet", "datele raportului"), ("reguli", "regulile lanțurilor"), ("pachete", "pachetele"),
                    ("etaje", "etajele"), ("note", "notele"),
                    ("continuitate_doar_stalpi_pereti", "continuitatea doar pe stâlpi / pereți"))


def nume_grinda(g) -> str:
    return g.titlu + (f"@{g.etaj}" if g.etaj else "")


def _f(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "da" if v else "nu"
    if isinstance(v, float):
        return f"{v:g}" if abs(v) >= 100 or v == int(v) else f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _armare(x: dict, k: str) -> str:
    from .proiect import configuratie
    try:
        return arm.text(configuratie(x, k)) or "—"
    except (TypeError, ValueError, KeyError, IndexError):
        return "?"


def text_etrieri(x: dict) -> str:
    try:
        seturi = etrieri_din_liste(x.get("etrieri") or [])
    except (TypeError, ValueError, IndexError):
        return "?"
    return " + ".join(f"Ø{s.diametru:g}/{s.pas:g}" + (f" (câmp {s.pas_camp:g})" if s.pas_camp else "")
                      for s in seturi) or "—"


def _inclinate(x: dict) -> str:
    v = x.get("inclinate")
    return f"{v[0]}Ø{v[1]:g}" if v else "—"


def _schimbare(nume: str, a, b) -> str | None:
    return None if a == b else f"{nume} {_f(a)} → {_f(b)}"


def diferente_deschidere(dv, dn, sv: str | None = "", sn: str | None = "") -> list[str]:
    """Schimbările unei deschideri (`dv` → `dn`), fiecare ca text scurt; `sv` / `sn` – stările verdictului
    (avertizari.stare), "" = necunoscute."""
    xv, xn = dv.intrari, dn.intrari
    out = [s for s in (_schimbare(n, xv.get(k), xn.get(k)) for k, n in
                       (("b", "b"), ("h", "h"), ("L", "L"), ("L0", "L₀"), ("dc", "clasa"))) if s]
    for k, n in _SECTIUNI:
        if (s := _schimbare(f"armare {n}", _armare(xv, k), _armare(xn, k))):
            out.append(s)
    if (s := _schimbare("etrieri", text_etrieri(xv), text_etrieri(xn))):
        out.append(s)
    elif xv.get("etrieri_zone") != xn.get("etrieri_zone"):
        out.append("etrierii pe zone")
    if (s := _schimbare("bare înclinate", _inclinate(xv), _inclinate(xn))):
        out.append(s)
    ev, en = xv.get("eforturi") or {}, xn.get("eforturi") or {}
    for z, nz in _ZONE:
        for k in _EFORTURI:
            a, b = (ev.get(z) or {}).get(k), (en.get(z) or {}).get(k)
            if a != b and not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 5e-4):
                out.append(f"{k} {nz} {_f(a)} → {_f(b)}")
    for k, n in _REDISTRIBUIRI:
        a, b = bool(xv.get(k)), bool(xn.get(k))
        if a != b:
            out.append(f"{n} {'eliminată' if a else 'adăugată'}")
        elif a and xv.get(k) != xn.get(k):
            out.append(f"{n} schimbată")
    for k, n in (("rand1_comun_cu_precedenta", "rândul 1 comun cu deschiderea precedentă"),
                 ("reazem_st", "reazemul stâng"), ("reazem_dr", "reazemul drept"), ("eticheta", "eticheta")):
        if getattr(dv, k) != getattr(dn, k):
            a, b = getattr(dv, k), getattr(dn, k)
            out.append(f"{n}: {_f(a)} → {_f(b)}" if not isinstance(a, dict) else f"{n} schimbat")
    if (dv.etabs or {}) != (dn.etabs or {}):
        out.append("datele ETABS schimbate")
    alte = sorted(k for k in (set(xv) | set(xn)) - _CHEI_DESCHIDERE if xv.get(k) != xn.get(k))
    if alte:
        out.append("alte date: " + ", ".join(alte))
    if sv != "" and sn != "" and sv != sn:
        out.append(f"verdict {NUME_STARE[sv]} → {NUME_STARE[sn]}")
    return out


def diferente_grinda(gv, gn) -> list[str]:
    """Schimbările unei grinzi, câte un rând pe grindă (date generale) și pe deschidere."""
    out = []
    for k, n in _CAMPURI_GRINDA:
        a, b = getattr(gv, k), getattr(gn, k)
        if a == b:
            continue
        if k == "materiale":
            chei = sorted(c for c in set(a) | set(b) if a.get(c) != b.get(c))
            out.append("materiale: " + ", ".join(f"{c} {_f(a.get(c))} → {_f(b.get(c))}" for c in chei))
        elif k == "avertizari":
            out.append(n + " schimbate")
        else:
            out.append(f"{n}: {_f(a)} → {_f(b)}")
    if len(gv.deschideri) != len(gn.deschideri):
        out.append(f"numărul deschiderilor: {len(gv.deschideri)} → {len(gn.deschideri)}")
    for i, (dv, dn) in enumerate(zip(gv.deschideri, gn.deschideri)):
        sch = diferente_deschidere(dv, dn, stare(dv.rezultat), stare(dn.rezultat))
        if sch:
            out.append(f"D{dn.index} {dn.eticheta}: " + "; ".join(sch))
    return out


def _cheie(g) -> tuple:
    from .proiect import cheie_grinda
    return cheie_grinda(g)


def diferente_proiect(vechi, nou, recalculeaza=None) -> dict:
    """Comparația a două proiecte (`vechi` poate fi None: fișier nou). Grinzile se potrivesc după id, apoi după
    identitate (lanțul ETABS + etaj, sau titlul + etajul); o grindă din ETABS ale cărei bare le cuprind pe ale unor
    grinzi șterse de pe același etaj le „înlocuiește”. `recalculeaza(proiect, grinda)` recalculează verdictul
    (pe copii: proiectele date nu se schimbă), ca verdictul comparat să fie cel cu versiunea de acum."""
    if recalculeaza is not None:
        vechi, nou = deepcopy(vechi), deepcopy(nou)
    out = {"exista": vechi is not None, "proiect": [], "adaugate": [], "sterse": [], "inlocuite": [],
           "modificate": [], "neschimbate": 0}
    gv = list(vechi.grinzi) if vechi is not None else []
    perechi, ramase_v = [], []
    dupa_id = {g.id: g for g in nou.grinzi}
    folosite = set()
    for g in gv:
        if g.id in dupa_id:
            perechi.append((g, dupa_id[g.id]))
            folosite.add(g.id)
        else:
            ramase_v.append(g)
    dupa_cheie = {_cheie(g): g for g in nou.grinzi if g.id not in folosite}
    sterse = []
    for g in ramase_v:
        n = dupa_cheie.pop(_cheie(g), None)
        if n is not None:
            perechi.append((g, n))
            folosite.add(n.id)
        else:
            sterse.append(g)
    noi = [g for g in nou.grinzi if g.id not in folosite]
    for n in noi:
        bare = set(n.lant_id.split("+")) if n.lant_id else set()
        inlocuite = [g for g in sterse if bare and g.etaj == n.etaj and g.lant_id
                     and set(g.lant_id.split("+")) <= bare]
        if inlocuite:
            from .proiect import text_suprascris
            out["inlocuite"].append({"grinda": nume_grinda(n), "id": n.id, "deschideri": len(n.deschideri),
                                     "inlocuieste": [nume_grinda(g) for g in inlocuite],
                                     "se_pierde": [text_suprascris(g) for g in inlocuite]})
            sterse = [g for g in sterse if g not in inlocuite]
        else:
            out["adaugate"].append({"grinda": nume_grinda(n), "id": n.id, "deschideri": len(n.deschideri)})
    out["sterse"] = [{"grinda": nume_grinda(g), "id": g.id, "deschideri": len(g.deschideri)} for g in sterse]
    for g_v, g_n in perechi:
        if recalculeaza is not None and _date_schimbate(g_v, g_n):
            recalculeaza(vechi, g_v)
            recalculeaza(nou, g_n)
        sch = diferente_grinda(g_v, g_n)
        if sch:
            out["modificate"].append({"grinda": nume_grinda(g_n), "id": g_n.id, "schimbari": sch})
        else:
            out["neschimbate"] += 1
    if vechi is not None:
        for k, n in _CAMPURI_PROIECT:
            a, b = getattr(vechi, k), getattr(nou, k)
            if a != b:
                out["proiect"].append(f"{n}: {_f(a)} → {_f(b)}" if isinstance(a, (str, int, float))
                                      else f"{n} schimbate")
    return out


def _date_schimbate(gv, gn) -> bool:
    """Intrările diferă (verdictul salvat poate fi vechi doar dacă s-a schimbat ceva de recalculat)."""
    a, b = asdict(gv), asdict(gn)
    for x in (a, b):
        x.pop("id", None)
        for d in x["deschideri"]:
            d.pop("rezultat", None)
    return a != b or any(dv.rezultat != dn.rezultat for dv, dn in zip(gv.deschideri, gn.deschideri))


def numar_schimbari(d: dict) -> int:
    return len(d["proiect"]) + len(d["adaugate"]) + len(d["sterse"]) + len(d["inlocuite"]) + len(d["modificate"])


def text_diferente(d: dict) -> str:
    """Textul comparației (diferente_proiect), câte un rând pe grindă; deschiderile indentate."""
    if not d["exista"]:
        L = ["fișier nou"]
    elif not numar_schimbari(d):
        return "nicio schimbare"
    else:
        L = []
    L += [f"proiect: {x}" for x in d["proiect"]]
    L += [f"+ adăugată {x['grinda']} ({x['deschideri']} desch.)" for x in d["adaugate"]]
    L += [f"− ștearsă {x['grinda']} ({x['deschideri']} desch.)" for x in d["sterse"]]
    for x in d["inlocuite"]:
        L.append(f"⇄ {x['grinda']} ({x['deschideri']} desch.) înlocuiește {', '.join(x['inlocuieste'])}")
        L += [f"    se pierde: {t}" for t in x["se_pierde"]]
    for x in d["modificate"]:
        L.append(f"~ {x['grinda']}")
        L += [f"    {s}" for s in x["schimbari"]]
    if d["neschimbate"]:
        L.append(f"{d['neschimbate']} {'grindă neschimbată' if d['neschimbate'] == 1 else 'grinzi neschimbate'}")
    return "\n".join(L)
