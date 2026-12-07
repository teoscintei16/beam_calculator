"""Linia de comandă: proiecte, calcul, propunerea armării, raport, reguli și ETABS.

    python -m beam_calculator <comandă> …        (sau `grinzi-cli` după `pip install -e .`)

Comenzile (detalii: `python -m beam_calculator <comandă> -h`, documentație: docs/cli.md):

    proiect nou | info                 fișierul de proiect (*.grinzi)
    grinda  nou | arata | seteaza | sterge
    calcul                             verificarea grinzilor (nucleul de calcul)
    propune                            motorul de propunere a armării (opțional --aplica)
    raport                             raportul de calcul (HTML sau PDF)
    reguli  arata | export | seteaza   regulile motorului de propunere
    etabs   model | grinda | lanturi | schita | importa | reciteste   (ETABS deschis)

Orice comandă primește `--json`: rezultatul se scrie ca un singur obiect JSON pe stdout (pentru
scripturi și pentru AI). Coduri de ieșire: 0 = în regulă, 1 = eroare (date, fișier, ETABS),
2 = rezultat negativ (verificări care nu trec, propunere fără soluție).
"""

from __future__ import annotations

import argparse
import math
import json
import os
import sys
from dataclasses import fields
from pathlib import Path

from . import armare as arm
from .proiect import (
    CAPETE,
    EFORTURI,
    SECTIUNI,
    GrindaProiect,
    Proiect,
    configuratie,
    date_grinda,
    deschideri_manuale,
    rezumat,
    seteaza_configuratie,
)


class EroareCli(Exception):
    """Eroare de utilizare (fișier, grindă negăsită, valoare greșită): mesaj și cod 1."""


# ---------------------------------------------------------------- utilitare


def _incarca(cale: str) -> Proiect:
    p = Path(cale)
    if not p.exists():
        raise EroareCli(f"Nu există fișierul {p}")
    try:
        return Proiect.incarca(p)
    except (ValueError, json.JSONDecodeError) as e:
        raise EroareCli(f"{p}: {e}") from e


def _salveaza(proiect: Proiect, cale: str) -> str:
    return str(proiect.salveaza(cale))


def _grinda(proiect: Proiect, sel: str) -> GrindaProiect:
    """Grinda după număr (1, 2, … din `proiect info`), id, titlu sau „titlu@etaj”."""
    g = proiect.grinzi
    s = sel.strip()
    if s.isdigit() and 1 <= int(s) <= len(g):
        return g[int(s) - 1]
    if (x := proiect.grinda(s)) is not None:
        return x
    titlu, _, etaj = s.partition("@")
    gasite = [x for x in g if x.titlu.lower() == titlu.strip().lower() and (not etaj or x.etaj.lower() == etaj.strip().lower())]
    if len(gasite) == 1:
        return gasite[0]
    if len(gasite) > 1:
        raise EroareCli(f"„{sel}” nu e unic ({', '.join(f'{x.titlu}@{x.etaj}' for x in gasite)}): adaugă @etaj sau "
                        "folosește numărul / id-ul din `proiect info`.")
    raise EroareCli(f"Nu găsesc grinda „{sel}”. Grinzile proiectului: "
                    + ("; ".join(f"{i}: {x.titlu}@{x.etaj} ({x.id})" for i, x in enumerate(g, 1)) or "niciuna"))


def _grinzi(proiect: Proiect, sel: list[str] | None) -> list[GrindaProiect]:
    return [_grinda(proiect, s) for s in sel] if sel else list(proiect.grinzi)


def _deschideri(g: GrindaProiect, sel: str | None) -> list[int]:
    """Indicii deschiderilor: „1,3”, „2-4”, „toate” (implicit)."""
    n = len(g.deschideri)
    if not sel or sel.strip().lower() == "toate":
        return list(range(n))
    out = []
    for parte in sel.split(","):
        a, _, b = parte.strip().partition("-")
        try:
            i, j = int(a), int(b or a)
        except ValueError as e:
            raise EroareCli(f"deschiderea „{parte}” nu e un număr") from e
        if not (1 <= i <= j <= n):
            raise EroareCli(f"grinda {g.titlu} are deschiderile 1–{n}, nu „{parte}”")
        out += range(i - 1, j)
    return list(dict.fromkeys(out))


def _float(v: str, cheie: str) -> float:
    try:
        numar = float(str(v).replace(",", "."))
        if not math.isfinite(numar):
            raise ValueError(v)
        return numar
    except ValueError as e:
        raise EroareCli(f"{cheie}: „{v}” nu e un număr") from e


def _atribuiri(perechi: list[str]) -> list[tuple[str, str]]:
    out = []
    for p in perechi:
        if "=" not in p:
            raise EroareCli(f"„{p}” nu e de forma cheie=valoare")
        k, v = p.split("=", 1)
        out.append((k.strip(), v.strip()))
    return out


def _qt_aplicatie():
    """O QApplication fără fereastră (schițe, PDF). QtWebEngine trebuie importat înaintea ei."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(["beam_calculator"])


# ---------------------------------------------------------------- calcul


def calculeaza_grinda(g: GrindaProiect) -> list[dict]:
    """Calculează toate deschiderile; scrie rezumatul în proiect (`rezultat`) și îl întoarce."""
    from .calcul import calculeaza
    from .date_intrare import DateInvalide

    out = []
    for d in g.deschideri:
        x = {"deschidere": d.index, "eticheta": d.eticheta}
        try:
            r = calculeaza(date_grinda(d.intrari, g.materiale, f"{d.eticheta} / {g.etaj} – D{d.index}"))
        except DateInvalide as e:
            d.rezultat = None
            out.append({**x, "ok": None, "erori": list(e.erori)})
            continue
        d.rezultat = rezumat(r)
        out.append({**x, **d.rezultat,
                     "armare": {k: arm.text(configuratie(d.intrari, k)) for k in SECTIUNI},
                     "avertizari": list((d.etabs or {}).get("avertizari", []))})
    return out


def _text_calcul(g: GrindaProiect, rez: list[dict]) -> str:
    L = [f"{g.titlu}" + (f" / {g.etaj}" if g.etaj else "") + f"  ({len(g.deschideri)} deschideri)"]
    nume = {"jos": "câmp", "st": "reazem st", "dr": "reazem dr"}
    for r in rez:
        r = {**r, "eticheta": "" if r["eticheta"] == f"D{r['deschidere']}" else r["eticheta"]}
        if r["ok"] is None:
            L.append(f"  D{r['deschidere']} {r['eticheta']}".rstrip() + ": DATE INVALIDE – " + "; ".join(r["erori"]))
            continue
        L.append(f"  D{r['deschidere']} {r['eticheta']}".rstrip() + f": {'OK' if r['ok'] else 'NU TRECE'}")
        for k in SECTIUNI:
            s = r["sectiuni"][k]
            raport = "  n/a" if s["raport"] is None else f"{s['raport']:5.2f}"
            L.append(f"    {nume[k]:10} {r['armare'][k]:22} MEd {s['M_Ed']:8.1f}  MRd {s['M_Rd']:8.1f}  "
                     f"MRd/MEd {raport}  ρ {s['rho']:.4f} (min {s['rho_min']:.4f})  {'ok' if s['ok'] else 'NU'}")
        L.append(f"    etrieri: Vetr {r['V_etr']:.1f} kN, VRd,s {r['V_Rd_s']:.1f} kN  {'ok' if r['ok_etrieri'] else 'NU'}"
                 + ("; bare înclinate necesare" if r["inclinate"] else "") + ("; cuplare" if r["cuplare"] else "")
                 + ("" if r["ok_completare"] else "; câmp ≤ 50 % din reazeme (7.3)"))
        for zona, v in r["etrieri_zone"].items():
            L.append(f"      {zona}: {v['lungime']:.3f} m, Vetr {v['V_etr']:.1f} kN, "
                     f"VRd,s {v['V_Rd_s']:.1f} kN  {'ok' if v['ok'] else 'NU'}")
        for m in r["mesaje"]:
            L.append(f"    · {m}")
        for m in r["avertizari"]:
            L.append(f"    ! {m}")
    return "\n".join(L)


# ---------------------------------------------------------------- comenzi: proiect / grindă


def cmd_proiect_nou(a) -> tuple[dict, str]:
    p = Path(a.fisier)
    if p.exists() and not a.suprascrie:
        raise EroareCli(f"{p} există deja (folosește --suprascrie)")
    pr = Proiect(combinatie_seismica=a.seism or "", combinatie_gravitationala=a.grav or "")
    cale = _salveaza(pr, a.fisier)
    return {"fisier": cale}, f"Proiect nou: {cale}"


def cmd_proiect_info(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    grinzi = []
    for i, g in enumerate(pr.grinzi, 1):
        stari = [None if d.rezultat is None else bool(d.rezultat.get("ok")) for d in g.deschideri]
        grinzi.append({"nr": i, "id": g.id, "titlu": g.titlu, "etaj": g.etaj, "sursa": g.sursa,
                       "pachet": g.pachet, "surse_pachet": g.surse_pachet,
                       "deschideri": len(g.deschideri), "lungime": round(g.lungime, 3),
                       "armare_continua": g.armare_continua, "beton": g.materiale.get("beton"),
                       "ok": None if None in stari or not stari else all(stari), "avertizari": list(g.avertizari)})
    d = {"fisier": a.fisier, "model_etabs": pr.model_etabs, "combinatie_seismica": pr.combinatie_seismica,
         "combinatie_gravitationala": pr.combinatie_gravitationala, "ignorate": pr.ignorate,
         "perete_max": pr.perete_max, "reguli_lanturi": pr.reguli, "reguli_armare_proprii": bool(pr.reguli_armare),
         "grinzi": grinzi, "pachete": pr.pachete}
    L = [f"Proiect {a.fisier}",
         f"  model ETABS: {pr.model_etabs or '—'};  combinații: {pr.combinatie_seismica or '—'} / "
         f"{pr.combinatie_gravitationala or '—'}",
         f"  bare ignorate: {', '.join(pr.ignorate) or '—'};  reguli de armare: "
         f"{'ale proiectului' if pr.reguli_armare else 'implicite'}",
         f"  {len(grinzi)} grinzi:"]
    st = {None: "necalculată", True: "OK", False: "NU TRECE"}
    for x in grinzi:
        L.append(f"  {x['nr']:3}. {x['titlu']}{'@' + x['etaj'] if x['etaj'] else ''}  [{x['id']}]  "
                 f"{x['deschideri']} desch., L = {x['lungime']:.2f} m, {st[x['ok']]}"
                 + (f"  ({len(x['avertizari'])} avertizări)" if x["avertizari"] else ""))
    return d, "\n".join(L)


def cmd_proiect_pachet(a) -> tuple[dict, str]:
    from .pachete import formeaza

    pr = _incarca(a.fisier)
    try:
        grinzi = formeaza(pr, a.nume, a.niveluri, inlocuieste=a.inlocuieste)
    except ValueError as exc:
        raise EroareCli(str(exc)) from exc
    cale = _salveaza(pr, a.iesire or a.fisier)
    return {"pachet": a.nume, "niveluri": pr.pachete[a.nume], "salvat": cale,
            "grinzi": [{"id": g.id, "titlu": g.titlu, "surse": g.surse_pachet} for g in grinzi]}, (
                f"Pachet {a.nume} cu {len(grinzi)} grinzi, salvat în {cale}")


def cmd_grinda_nou(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    g = GrindaProiect(a.titlu, etaj=a.etaj or "", armare_continua=not a.reazeme_separate)
    g.deschideri = deschideri_manuale(a.deschideri, a.L)
    pr.grinzi.append(g)
    _salveaza(pr, a.fisier)
    return {"id": g.id, "nr": len(pr.grinzi)}, f"Grinda {g.titlu} adăugată (nr. {len(pr.grinzi)}, id {g.id})."


def _date_deschidere(g: GrindaProiect, i: int) -> dict:
    d = g.deschideri[i]
    x = d.intrari
    return {"deschidere": d.index, "eticheta": d.eticheta, "nume": d.nume, "b": x["b"], "h": x["h"], "L": x["L"],
            "L_ax": x.get("L_ax"), "L_liber": x.get("L_liber"), "dc": x["dc"], "eforturi": x["eforturi"],
            "armare": {k: arm.text(configuratie(x, k)) for k in SECTIUNI},
            "etrieri": x["etrieri"], "reazem_st": d.reazem_st, "reazem_dr": d.reazem_dr,
            "etrieri_zone": x.get("etrieri_zone", {}), "lungimi_zone": x.get("lungimi_zone", {}),
            "surse": x.get("surse", {}), "rezultat": d.rezultat,
            "surse_pachet": (d.etabs or {}).get("surse_pachet", {}),
            "extreme_etabs": (d.etabs or {}).get("extreme", {}),
            "avertizari": list((d.etabs or {}).get("avertizari", []))}


def cmd_grinda_arata(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    ds = [_date_deschidere(g, i) for i in _deschideri(g, a.deschidere)]
    d = {"id": g.id, "titlu": g.titlu, "etaj": g.etaj, "sursa": g.sursa, "membri": g.membri,
         "armare_continua": g.armare_continua, "materiale": g.materiale, "avertizari": g.avertizari, "deschideri": ds}
    m = g.materiale
    L = [f"{g.titlu}{' / ' + g.etaj if g.etaj else ''}  [{g.id}]  sursa {g.sursa}"
         + ("" if g.armare_continua else "  (reazeme interioare separate)"),
         f"  {m['beton']}, fyk {m['fyk']:g} / fyd {m['fyd']:g} MPa, γRd {m['gamma_Rd']:g}, "
         f"c {m['c_inf']:g} / {m['c_sup']:g} mm, e {m['e'] if m.get('e') is not None else 'implicit'}"]
    for w in g.avertizari:
        L.append(f"  ! {w}")
    for x in ds:
        L.append(f"  D{x['deschidere']} {x['eticheta']}: b × h = {x['b']:g} × {x['h']:g} mm, L = {x['L']:g} m, "
                 f"DC {x['dc'] or '—'}")
        ef = x["eforturi"]
        for c in CAPETE:
            L.append(f"    {c:5} M_max {ef[c]['M_max']:9.2f}  M_min {ef[c]['M_min']:9.2f}  V_G {ef[c]['V_G']:9.2f}")
        L.append(f"    armare: jos {x['armare']['jos']}, st {x['armare']['st']}, dr {x['armare']['dr']};  etrieri "
                 + ", ".join(f"Ø{e[0]:g}/{e[1]:g} × {e[2]}" for e in x["etrieri"]))
    return d, "\n".join(L)


CHEI_MATERIALE = ("beton", "fyk", "fyd", "gamma_Rd", "c_inf", "c_sup", "e")


def seteaza_valoare(g: GrindaProiect, idx: list[int], cheie: str, v: str) -> None:
    """O atribuire `cheie=valoare` pe grindă (materiale, titlu) sau pe deschiderile `idx`."""
    if cheie in CHEI_MATERIALE:
        if cheie == "beton":
            from .materiale import Beton
            try:
                Beton.din_clasa(v)
            except ValueError as e:
                raise EroareCli(str(e)) from e
            g.materiale["beton"] = v
        elif cheie == "e" and v.lower() in ("", "none", "implicit", "-"):
            g.materiale["e"] = None
        else:
            g.materiale[cheie] = _float(v, cheie)
        return
    if cheie in ("titlu", "etaj", "familie"):
        setattr(g, cheie, v)
        return
    if cheie == "armare_continua":
        g.armare_continua = v.lower() in ("1", "da", "true", "yes")
        return
    for i in idx:
        d = g.deschideri[i]
        x = d.intrari
        if cheie in ("b", "h", "L", "L_ax", "L_liber"):
            x[cheie] = _float(v, cheie)
            if cheie == "L":
                x.pop("L_liber", None)
                x.pop("L_ax", None)
                x.pop("zone_rigide", None)
        elif cheie == "dc":
            if v.upper() not in ("DCL", "DCM", "DCH", ""):
                raise EroareCli("dc: DCL, DCM sau DCH")
            x["dc"] = v.upper()
        elif cheie == "eticheta":
            d.eticheta = v
        elif cheie in SECTIUNI:
            try:
                seteaza_configuratie(x, cheie, arm.parseaza(v))
            except ValueError as e:
                raise EroareCli(f"{cheie}: {e}") from e
        elif cheie in ("zona.I", "zona.J"):
            x.setdefault("lungimi_zone", {})[cheie[-1]] = _float(v, cheie)
        elif cheie == "etrieri" or cheie in {f"etrieri.{z}" for z in CAPETE}:
            if "." in cheie and v == "-":
                x.get("etrieri_zone", {}).pop(cheie.split(".")[1], None)
                d.rezultat = None
                continue
            # „8/100/2” sau „8/100/2; 10/150/4”
            seturi = []
            for s in v.replace(";", " ").split():
                parti = s.split("/")
                if len(parti) not in (2, 3):
                    raise EroareCli(f"etrieri: „{s}” nu e de forma Ø/pas/ramuri (ex. 8/100/2)")
                try:
                    ramuri = int(parti[2]) if len(parti) == 3 else 2
                except ValueError as exc:
                    raise EroareCli(f"etrieri: numărul de ramuri din „{s}” trebuie să fie întreg") from exc
                seturi.append([_float(parti[0], "Ø"), _float(parti[1], "pas"), ramuri])
            if not seturi:
                raise EroareCli("etrieri: cel puțin un set")
            if cheie == "etrieri":
                x["etrieri"] = seturi
            else:
                x.setdefault("etrieri_zone", {})[cheie.split(".")[1]] = seturi
        elif "." in cheie and cheie.split(".", 1)[0] in CAPETE and cheie.split(".", 1)[1] in EFORTURI:
            c, e = cheie.split(".", 1)
            x["eforturi"][c][e] = _float(v, cheie)
        else:
            raise EroareCli(f"cheie necunoscută „{cheie}”. Chei: {', '.join(CHEI_MATERIALE)}, titlu, etaj, "
                            "armare_continua; pe deschidere: b, h, L, dc, eticheta, jos, st, dr, etrieri, "
                            "I|camp|J.M_max|M_min|V_G")
        d.rezultat = None


def cmd_grinda_seteaza(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    idx = _deschideri(g, a.deschidere)
    for k, v in _atribuiri(a.valori):
        seteaza_valoare(g, idx, k, v)
    _salveaza(pr, a.fisier)
    return ({"id": g.id, "deschideri": [i + 1 for i in idx], "setate": dict(_atribuiri(a.valori))},
            f"{g.titlu}: {len(a.valori)} valori setate pe deschiderile {', '.join(str(i + 1) for i in idx)}.")


def cmd_grinda_sterge(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    pr.grinzi.remove(g)
    _salveaza(pr, a.fisier)
    return {"id": g.id, "titlu": g.titlu}, f"Grinda {g.titlu} a fost scoasă din proiect."


def cmd_calcul(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    grinzi = _grinzi(pr, a.grinda)
    rez = {g.id: calculeaza_grinda(g) for g in grinzi}
    if a.salveaza:
        _salveaza(pr, a.fisier)
    ok = all(r["ok"] for v in rez.values() for r in v)
    d = {"ok": ok, "grinzi": [{"id": g.id, "titlu": g.titlu, "etaj": g.etaj, "deschideri": rez[g.id]} for g in grinzi]}
    t = "" if a.json else ("\n\n".join(_text_calcul(g, rez[g.id]) for g in grinzi) or "Proiectul nu are grinzi.")
    return d, t, (0 if ok else 2)


# ---------------------------------------------------------------- propunere


def reguli_pentru(a, pr: Proiect | None):
    """Regulile: --reguli fișier > regulile proiectului > implicite."""
    from .propunere import Reguli
    if getattr(a, "reguli", None):
        try:
            return Reguli.incarca(a.reguli), f"fișierul {a.reguli}"
        except (OSError, ValueError, TypeError) as e:
            raise EroareCli(f"{a.reguli}: {e}") from e
    if pr is not None and pr.reguli_armare:
        return Reguli.din_dict(pr.reguli_armare), "proiect"
    return Reguli(), "implicite"


def _solutie_dict(prop, s) -> dict:
    zone = []
    for z in prop.model.zone:
        v = s.variante[z.id]
        zone.append({"zona": z.id, "eticheta": z.eticheta, "tip": z.tip, "M_Ed": round(v.M_Ed, 2),
                     "armare": v.text, "As": round(v.As, 1), "M_Rd": round(v.M_Rd, 2), "raport": round(v.raport, 3)})
    return {"profil": prop.reguli.profile[s.profil].nume, "zone": zone,
            "armare": [{k: arm.text(c) for k, c in x.items()} for x in s.armare],
            "metrici": {k: v for k, v in s.metrici.items() if isinstance(v, (int, float, str))}}


def _propune_grinda(g, reguli, sursa, a) -> tuple[dict, str, int]:
    from .propunere import aplica, propune
    from .propunere.motor import verifica

    prop = propune(g, reguli)
    d = {"status": prop.status, "grinda": {"id": g.id, "titlu": g.titlu, "etaj": g.etaj}, "reguli": sursa,
         "timp": round(prop.timp, 3), "mesaje": prop.mesaje, "diagnostic": prop.diagnostic}
    L = [f"Propunere pentru {g.titlu}{' / ' + g.etaj if g.etaj else ''} (reguli {sursa}): {prop.status}, "
         f"{prop.timp:.2f} s"]
    if not prop.ok:
        L += [f"  {m}" for m in prop.mesaje + prop.diagnostic]
        return d, "\n".join(L), (1 if prop.status == "date" else 2)
    sol = [prop.solutie] + prop.alternative
    d["solutie"] = _solutie_dict(prop, prop.solutie)
    d["alternative"] = [_solutie_dict(prop, s) for s in prop.alternative]
    k = a.aplica or 0
    if not 0 <= k < len(sol):
        raise EroareCli(f"--aplica {k}: sunt {len(sol) - 1} alternative (0 = soluția recomandată)")
    d["selectata"] = k
    d["verificare"] = verifica(g, sol[k]) if k else prop.verificare
    d["ok_calcul"] = all(v["ok"] for v in d["verificare"])
    d["detaliere_necesara"] = any(v.get("inclinate", False) or v.get("cuplare", False) for v in d["verificare"])
    selectata = d["alternative"][k - 1] if k else d["solutie"]
    L.append(f"  profil {selectata['profil']}")
    for z in selectata["zone"]:
        L.append(f"  {z['eticheta']:42} {z['armare']:22} As {z['As']:7.0f}  MEd {z['M_Ed']:8.1f}  "
                 f"MRd {z['M_Rd']:8.1f}  {z['raport']:5.2f}")
    for v in d["verificare"]:
        L.append(f"  verificare {v['eticheta']}: {'OK' if v['ok'] else 'NU TRECE'}"
                 + "".join(f"\n    - {p}" for p in v["probleme"]) + "".join(f"\n    · {w}" for w in v["avertizari"]))
    for m in prop.mesaje:
        L.append(f"  · {m}")
    if a.alternative:
        for k, alt in enumerate(d["alternative"], 1):
            L.append(f"  alternativa {k} (profil {alt['profil']}): "
                     + "; ".join(f"{z['zona']} {z['armare']}" for z in alt["zone"]))
    elif prop.alternative:
        L.append(f"  ({len(prop.alternative)} alternative: --alternative le arată)")
    if a.strict and (not d["ok_calcul"] or d["detaliere_necesara"]):
        L.append("  --strict: soluția selectată nu poate fi aplicată.")
        return d, "\n".join(L), 2
    if a.aplica is not None:
        aplica(g, sol[k])
        calculeaza_grinda(g)
    return d, "\n".join(L), 0


def cmd_propune(a) -> tuple[dict, str, int]:
    pr = _incarca(a.fisier)
    if sum(bool(x) for x in (a.grinda, a.toate, a.pachet)) != 1:
        raise EroareCli("Alege o grindă, --toate sau --pachet.")
    if a.grinda:
        grinzi = [_grinda(pr, a.grinda)]
    elif a.pachet:
        if a.pachet not in pr.pachete:
            raise EroareCli(f"Pachet necunoscut: {a.pachet}")
        grinzi = [g for g in pr.grinzi if g.pachet == a.pachet]
    else:
        grinzi = pr.grinzi
    if not grinzi:
        raise EroareCli("Selecția nu conține grinzi.")
    reguli, sursa = reguli_pentru(a, pr)
    rezultate = [_propune_grinda(g, reguli, sursa, a) for g in grinzi]
    mesaje = [mesaj for _, mesaj, _ in rezultate]
    date = [d for d, _, _ in rezultate]
    cod = max(c for _, _, c in rezultate)
    out = date[0] if a.grinda else {"grinzi": date, "pachet": a.pachet}
    if a.aplica is not None and cod == 0:
        cale = _salveaza(pr, a.iesire or a.fisier)
        for d in date:
            d["aplicata"] = a.aplica
        out["salvat"] = cale
        mesaje.append(f"Proiect salvat în {cale}")
    return out, "\n".join(mesaje), cod


def cmd_redistribuire(a) -> tuple[dict, str]:
    from .redistribuire import studiu

    try:
        date = json.loads(Path(a.fisier).read_text(encoding="utf-8-sig"))
        rezultat = studiu(date, a.procent)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise EroareCli(f"Diagrame de studiu invalide: {exc}") from exc
    if bool(a.proiect) != bool(a.grinda):
        raise EroareCli("Pentru verificarea secțiunilor, specifică atât --proiect, cât și --grinda.")
    if a.proiect:
        rezultat["verificari"] = _verifica_studiu(_grinda(_incarca(a.proiect), a.grinda), rezultat)
    if a.iesire:
        cale = Path(a.iesire)
        cale.write_text(json.dumps(rezultat, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
        rezultat["fisier"] = str(cale)
    return rezultat, (f"Studiu {a.procent:g}% pe {len(rezultat['cazuri'])} cazuri semnate. "
                      "Verificarea nodurilor rămâne deschisă." + (f" Rezultate: {a.iesire}" if a.iesire else ""))


def _verifica_studiu(g, rezultat):
    from copy import deepcopy

    indici = {str(d.index) for d in g.deschideri}
    for c in rezultat["cazuri"]:
        if {str(d["id"]) for d in c["deschideri"]} != indici:
            raise EroareCli(f"{c['id']}: ID-urile deschiderilor trebuie să corespundă grinzii {g.titlu}.")
    verificari = {}
    for faza in ("initial", "studiu"):
        grinda = deepcopy(g)
        for d in grinda.deschideri:
            diagrame = [x[faza] for c in rezultat["cazuri"] for x in c["deschideri"] if str(x["id"]) == str(d.index)]
            for zona, randuri in (("I", [r[0] for r in diagrame]),
                                  ("camp", [x for r in diagrame for x in r[1:-1]]), ("J", [r[-1] for r in diagrame])):
                ef = d.intrari["eforturi"][zona]
                ef["M_max"] = max(0.0, max(x["M"] for x in randuri))
                ef["M_min"] = min(0.0, min(x["M"] for x in randuri))
        verificari[faza] = calculeaza_grinda(grinda)
    return verificari


# ---------------------------------------------------------------- raport


def html_in_pdf(cale_html: Path, cale_pdf: Path, timp_max: int = 120_000) -> Path:
    """Tipărește raportul HTML în PDF (A4) cu QtWebEngine, fără fereastră."""
    _qt_aplicatie()
    try:
        from PySide6.QtWebEngineCore import QWebEnginePage
    except ImportError as e:
        raise EroareCli("Pentru PDF e nevoie de QtWebEngine (PySide6 complet); salvează raportul ca .html") from e
    from PySide6.QtCore import QEventLoop, QMarginsF, QTimer, QUrl
    from PySide6.QtGui import QPageLayout, QPageSize

    pagina = QWebEnginePage()
    bucla = QEventLoop()
    stare = {}
    pagina.loadFinished.connect(lambda ok: (stare.__setitem__("incarcat", ok), bucla.quit()))
    pagina.pdfPrintingFinished.connect(lambda _c, ok: (stare.__setitem__("pdf", ok), bucla.quit()))
    QTimer.singleShot(timp_max, bucla.quit)
    pagina.load(QUrl.fromLocalFile(str(Path(cale_html).resolve())))
    bucla.exec()
    if not stare.get("incarcat"):
        raise EroareCli("Raportul HTML nu s-a putut încărca pentru PDF.")
    layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))
    pagina.printToPdf(str(Path(cale_pdf).resolve()), layout)
    bucla.exec()
    if not stare.get("pdf"):
        raise EroareCli("PDF-ul nu a putut fi generat.")
    return Path(cale_pdf)


def cmd_raport(a) -> tuple[dict, str]:
    import tempfile
    pr = _incarca(a.fisier)
    if a.pachet:
        if a.grinda:
            raise EroareCli("Alege grinzile sau --pachet.")
        if a.pachet not in pr.pachete:
            raise EroareCli(f"Pachet necunoscut: {a.pachet}")
        grinzi = [g for g in pr.grinzi if g.pachet == a.pachet]
    else:
        grinzi = _grinzi(pr, a.grinda)
    if not grinzi:
        raise EroareCli("Proiectul nu are grinzi.")
    for g in grinzi:
        calculeaza_grinda(g)  # raportul folosește rezultatele (și schițele lor)
    iesire = Path(a.iesire)
    ext = iesire.suffix.lower()
    if ext not in (".html", ".htm", ".pdf"):
        raise EroareCli("-o: fișier .html sau .pdf")
    with tempfile.TemporaryDirectory() as tmp:
        schite = None
        if not a.fara_schite:
            try:
                _qt_aplicatie()
                from .gui.dialog_raport import schite_svg
                schite = schite_svg(grinzi, Path(tmp))
            except ImportError:
                schite = None
        from .raport import raport_proiect
        titlu = a.titlu or ("Raport de calcul – " + (grinzi[0].titlu if len(grinzi) == 1 else Path(a.fisier).stem))
        html = raport_proiect(pr, grinzi, schite, titlu=titlu, compact=a.compact)
        if ext == ".pdf":
            h = Path(tmp) / "raport.html"
            h.write_text(html, encoding="utf-8")
            html_in_pdf(h, iesire)
        else:
            iesire.write_text(html, encoding="utf-8")
    schite = schite or {}
    asteptate = [] if a.fara_schite else [(g.id, i, d.index) for g in grinzi for i, d in enumerate(g.deschideri)]
    lipsa = [{"grinda": g, "deschidere": d} for g, i, d in asteptate if (g, i) not in schite]
    return ({"fisier": str(iesire), "grinzi": [g.id for g in grinzi], "schite": bool(schite),
             "schite_numar": len(schite), "schite_asteptate": len(asteptate), "schite_lipsa": lipsa,
             "octeti": iesire.stat().st_size},
            f"Raport: {iesire} ({len(grinzi)} grinzi, {iesire.stat().st_size / 1e6:.1f} MB), "
            f"schițe {len(schite)}/{len(asteptate)}"
            + ("; lipsesc: " + ", ".join(f"{x['grinda']}/D{x['deschidere']}" for x in lipsa) if lipsa else ""))


# ---------------------------------------------------------------- reguli


def _reguli_sursa(a):
    if a.proiect:
        pr = _incarca(a.proiect)
        return reguli_pentru(argparse.Namespace(reguli=None), pr)
    if a.fisier:
        return reguli_pentru(argparse.Namespace(reguli=a.fisier), None)
    from .propunere import Reguli
    return Reguli(), "implicite"


def cmd_reguli_arata(a) -> tuple[dict, str]:
    from .propunere.reguli import campuri_editabile
    r, sursa = _reguli_sursa(a)
    d = {"sursa": sursa, **r.ca_dict()}
    L = [f"Reguli de armare ({sursa})"]
    grup = None
    for f in campuri_editabile():
        m = f.metadata
        if a.grup and a.grup.lower() not in m["grup"].lower():
            continue
        if m["grup"] != grup:
            grup = m["grup"]
            L.append(f"\n[{grup}]")
        L.append(f"  {f.name} = {json.dumps(getattr(r, f.name), ensure_ascii=False)}    # {m['eticheta']}")
        if a.ajutor and m.get("ajutor"):
            L.append(f"      {m['ajutor']}")
    if not a.grup or "profil" in a.grup.lower():
        L.append("\n[Profile] (încercate în ordine)")
        for i, p in enumerate(r.profile):
            L.append(f"  {i}: {p.nume}: {p.max_randuri} rânduri, Ø ≤ {p.max_diametru:g}, rândul 1 "
                     f"{p.max_bare_rand1 or 'geometric'}, rândul 2 ≤ {p.max_bare_rand2}, rândul 3 ≤ {p.max_bare_rand3}, "
                     f"{'cu' if p.permite_mix else 'fără'} rânduri mixte")
    if not a.grup or "criter" in a.grup.lower():
        for nume, lista in (("simplă", r.criterii_simpla), ("continuă", r.criterii_continua)):
            L.append(f"\n[Criterii, grindă {nume}] " + " > ".join(
                c.cheie + ("" if c.activ else " (inactiv)") + (f" (prag {c.prag:g}, trepte {c.trepte})"
                                                               if c.cheie == "diametru_max" else "") for c in lista))
    return d, "\n".join(L)


def cmd_reguli_export(a) -> tuple[dict, str]:
    r, sursa = _reguli_sursa(a)
    r.salveaza(a.iesire)
    return {"fisier": a.iesire, "sursa": sursa}, f"Reguli ({sursa}) salvate în {a.iesire}"


def _valoare_regula(r, nume: str, text: str):
    from .propunere import Reguli
    from .propunere.reguli import Criteriu, Profil
    camp = {f.name: f for f in fields(Reguli)}.get(nume)
    if camp is None:
        raise EroareCli(f"regula „{nume}” nu există (vezi `reguli arata`)")
    actual = getattr(r, nume)
    try:
        v = json.loads(text)
    except json.JSONDecodeError:
        v = text
    if isinstance(actual, bool):
        if isinstance(v, str):
            v = v.lower() in ("1", "da", "true", "yes")
        v = bool(v)
    elif isinstance(actual, (int, float)) and not isinstance(actual, bool):
        if not isinstance(v, (int, float)):
            v = _float(str(v), nume)
        v = type(actual)(v) if isinstance(actual, float) or float(v).is_integer() else float(v)
    elif isinstance(actual, list):
        if not isinstance(v, list):
            raise EroareCli(f"{nume}: o listă JSON, ex. {json.dumps(Reguli().ca_dict()[nume])[:80]}")
        if nume == "profile":
            v = [Profil(**p) for p in v]
        elif nume.startswith("criterii_"):
            v = [Criteriu(**c) if isinstance(c, dict) else Criteriu(c) for c in v]
    elif isinstance(actual, str):
        meta = camp.metadata
        variante = meta.get("variante")
        if variante and str(v) not in [str(x[0]) if isinstance(x, (list, tuple)) else str(x) for x in variante]:
            raise EroareCli(f"{nume}: una din {variante}")
        v = str(v)
    return v


def cmd_reguli_seteaza(a) -> tuple[dict, str]:
    from .propunere import Reguli
    if a.proiect:
        pr = _incarca(a.proiect)
        r = Reguli.din_dict(pr.reguli_armare)
    else:
        pr = None
        r = Reguli.incarca(a.fisier) if a.fisier and Path(a.fisier).exists() else Reguli()
        if not a.fisier:
            raise EroareCli("dă fișierul de reguli (--fisier) sau proiectul (--proiect)")
    setate = {}
    for k, v in _atribuiri(a.valori):
        setattr(r, k, _valoare_regula(r, k, v))
        setate[k] = getattr(r, k) if not isinstance(getattr(r, k), list) else v
    if pr is not None:
        pr.reguli_armare = r.ca_dict()
        _salveaza(pr, a.proiect)
        unde = a.proiect
    else:
        r.salveaza(a.fisier)
        unde = a.fisier
    return {"fisier": unde, "setate": setate}, f"{len(setate)} reguli setate în {unde}"


# ---------------------------------------------------------------- ETABS


def _sap(a, pr: Proiect | None = None):
    from .etabs.conexiune import ataseaza
    if a.xml:
        from .etabs.xml import ModelXml

        nivel = getattr(a, "etaj", "")
        niveluri = {nivel} if nivel and nivel.lower() != "toate" else set()
        if pr and a.subcomanda == "reciteste" and not niveluri:
            niveluri = {g.etaj for g in _grinzi(pr, a.grinda) if g.sursa == "etabs"}
        combinatii = set()
        if a.subcomanda in {"grinda", "importa", "reciteste"}:
            setari = _setari(a, pr)
            combinatii = {setari.combinatie_seismica, setari.combinatie_gravitationala}
        try:
            return ModelXml(a.xml, niveluri, combinatii)
        except (KeyError, ValueError) as exc:
            raise EroareCli(f"Date XML ETABS invalide în {a.xml}: {exc}") from exc
    return ataseaza(a.pid) if a.pid is not None else ataseaza()


def _setari(a, pr: Proiect | None = None):
    from .etabs.furnizor import SetariEtabs
    s = a.seism or (pr.combinatie_seismica if pr else "") or SetariEtabs.combinatie_seismica
    g = a.grav or (pr.combinatie_gravitationala if pr else "") or SetariEtabs.combinatie_gravitationala
    return SetariEtabs(s, g, camp_maxim=a.camp == "maxim")


def _model_lanturi(sap, a, pr: Proiect | None = None):
    from .etabs.lanturi import citeste_model_lanturi
    ml = citeste_model_lanturi(sap)
    ign = a.ignorate if getattr(a, "ignorate", None) is not None else (pr.ignorate if pr else None)
    if ign is not None:
        ml.ignorate = [x for x in ign if x]
    perete = getattr(a, "perete_max", None) or (pr.perete_max if pr else None)
    if perete:
        ml.schimba_perete_max(float(perete))
    return ml


def _lant_dict(ml, lant, din_regula: bool = False) -> dict:
    from .etabs.lanturi import deschideri_de_calcul, descriere_reazem
    calc = deschideri_de_calcul(ml, lant)
    return {"id": lant.id, "titlu": ml.titlu(lant), "etaj": lant.story, "etichete": ml.etichete(lant),
            "ignorate": [ml.eticheta(m.frame) for m in lant.members if ml.ignorata(m.frame)],
            "lungime": round(lant.length, 3), "fortat": lant.forced, "din_regula": din_regula,
            "deschideri": [{"index": s.index, "L": round(s.length, 3), "consola": s.cantilever,
                            "bare": [ml.eticheta(b) for b in s.members]} for s in calc],
            "reazeme": [descriere_reazem(s) for s in lant.supports], "avertizari": list(lant.warnings)}


def cmd_etabs_model(a) -> tuple[dict, str]:
    from .etabs.furnizor import citeste_model
    sap = _sap(a)
    m = citeste_model(sap)
    d = {"fisier": m.fisier, "etaje": m.etaje, "combinatii": m.combinatii, "infasuratori": m.infasuratori}
    return d, (f"Model: {m.fisier}\n  etaje: {', '.join(m.etaje)}\n  înfășurători: {', '.join(m.infasuratori) or '—'}"
               f"\n  combinații: {', '.join(m.combinatii)}")


def cmd_etabs_grinda(a) -> tuple[dict, str] | int:
    from dataclasses import asdict

    from .etabs.furnizor import citeste_grinda
    from .proiect import _json_sigur
    d = citeste_grinda(_sap(a), a.eticheta, a.etaj, _setari(a))
    if a.json:
        return _json_sigur({**asdict(d), "L_ax": d.L, "L_liber": d.L_liber}), ""
    from .etabs.__main__ import afiseaza
    return {}, afiseaza(d)


def cmd_etabs_lanturi(a) -> tuple[dict, str]:
    from .etabs.lanturi import lanturi_etaj
    pr = _incarca(a.proiect) if a.proiect else None
    ml = _model_lanturi(_sap(a, pr), a, pr)
    etaje = ml.etaje_cu_grinzi() if a.etaj.lower() == "toate" else [a.etaj]
    if a.etaj.lower() != "toate" and a.etaj not in ml.etaje_cu_grinzi():
        raise EroareCli(f"Etajul „{a.etaj}” nu are grinzi. Etaje: {', '.join(ml.etaje_cu_grinzi())}")
    out = []
    for e in etaje:
        lanturi, din_reguli = lanturi_etaj(ml, e, pr.reguli if pr else ())
        out += [_lant_dict(ml, c, c.id in din_reguli) for c in lanturi]
    if not a.toate:
        out = [x for x in out if len(x["deschideri"]) > 1 or x["din_regula"]]
    L = [f"{len(out)} {'lanțuri' if a.toate else 'grinzi continue'} pe {a.etaj}"
         + ("" if a.toate else " (--toate arată și grinzile cu o deschidere)")]
    for x in out:
        L.append(f"  {x['titlu']} / {x['etaj']}: {len(x['deschideri'])} deschideri, L = {x['lungime']:.2f} m, "
                 f"deschideri " + ", ".join(f"{s['L']:.2f}" for s in x["deschideri"])
                 + (" [regulă]" if x["din_regula"] else "") + (" [FORȚAT]" if x["fortat"] else ""))
        for w in x["avertizari"]:
            L.append(f"      ! {w}")
    return {"lanturi": out}, "\n".join(L)


def _lant_ales(ml, etaj: str, etichete: list[str], fortat: bool):
    from .etabs.conexiune import EtabsError
    from .etabs.lanturi import lant_din_bare
    bare = []
    for e in etichete:
        b = ml.bara(e, etaj)
        if b is None:
            raise EroareCli(f"Nu există grinda {e} pe etajul {etaj}.")
        bare.append(b)
    try:
        return lant_din_bare(ml, bare, fortat=fortat)
    except EtabsError as ex:
        raise EroareCli(f"{ex}  (--fortat le compune totuși, cu avertizări)") from ex


def cmd_etabs_schita(a) -> tuple[dict, str]:
    from .etabs.lanturi import lanturi_etaj
    pr = _incarca(a.proiect) if a.proiect else None
    ml = _model_lanturi(_sap(a, pr), a, pr)
    _qt_aplicatie()
    from .gui.schita import exporta_schita
    lanturi, _ = lanturi_etaj(ml, a.etaj, pr.reguli if pr else ())
    lant = _lant_ales(ml, a.etaj, a.lant, a.fortat) if a.lant else None
    cale = exporta_schita(ml, a.etaj, a.iesire, lanturi, lant=lant, latime=a.latime)
    return {"fisier": str(cale), "lanturi": len(lanturi)}, f"Schița etajului {a.etaj}: {cale}"


def cmd_etabs_importa(a) -> tuple[dict, str]:
    from .etabs.lanturi import grinda_din_lant, lanturi_etaj
    from .etabs.furnizor import citeste_model
    pr = _incarca(a.fisier)
    sap = _sap(a, pr)
    ml = _model_lanturi(sap, a, pr)
    setari = _setari(a, pr)
    if a.toate:
        etaje = ml.etaje_cu_grinzi() if a.etaj.lower() == "toate" else [a.etaj]
        lanturi = [lant for etaj in etaje for lant in lanturi_etaj(ml, etaj, pr.reguli)[0]]
        if not lanturi:
            raise EroareCli(f"Selecția {a.etaj} nu conține lanțuri de grinzi.")
    elif a.etichete:
        lanturi = [_lant_ales(ml, a.etaj, a.etichete, a.fortat)]
    else:
        raise EroareCli("dă etichetele grinzilor (ex. B28 B48) sau --toate")
    adaugate, sarite = [], []
    existente = {(g.lant_id, g.etaj) for g in pr.grinzi}
    for lant in lanturi:
        if (lant.id, lant.story) in existente and not a.dubluri:
            sarite.append(ml.titlu(lant))
            continue
        g = grinda_din_lant(sap, ml, lant, setari, None)
        calculeaza_grinda(g)
        pr.grinzi.append(g)
        adaugate.append({"nr": len(pr.grinzi), "id": g.id, "titlu": g.titlu, "etaj": g.etaj,
                         "deschideri": len(g.deschideri), "avertizari": g.avertizari})
        if a.regula and len(lant.members) > 1:
            reale = [e for e in ml.etichete(lant) if not ml.ignorata(ml.bara(e, lant.story) or "")]
            if reale not in pr.reguli:
                pr.reguli.append(reale)
    if adaugate:
        pr.model_etabs = pr.model_etabs or citeste_model(sap).fisier
        pr.combinatie_seismica, pr.combinatie_gravitationala = setari.combinatie_seismica, setari.combinatie_gravitationala
        _salveaza(pr, a.fisier)
    L = [f"{len(adaugate)} grinzi adăugate în {a.fisier}"]
    L += [f"  {x['nr']}. {x['titlu']} / {x['etaj']}: {x['deschideri']} deschideri" +
          "".join(f"\n      ! {w}" for w in x["avertizari"]) for x in adaugate]
    if sarite:
        L.append(f"  deja în proiect (sărite; --dubluri le adaugă): {', '.join(sarite)}")
    return {"adaugate": adaugate, "sarite": sarite}, "\n".join(L)


def cmd_etabs_reciteste(a) -> tuple[dict, str]:
    from .etabs.lanturi import reciteste_grinda
    pr = _incarca(a.fisier)
    sap = _sap(a, pr)
    ml = _model_lanturi(sap, a, pr)
    setari = _setari(a, pr)
    out = []
    for g in _grinzi(pr, a.grinda):
        if g.sursa != "etabs":
            continue
        reciteste_grinda(sap, ml, g, setari)
        calculeaza_grinda(g)
        out.append({"id": g.id, "titlu": g.titlu, "etaj": g.etaj})
    _salveaza(pr, a.fisier)
    return {"recitite": out}, f"{len(out)} grinzi recitite din ETABS și recalculate."


# ---------------------------------------------------------------- argparse


def parser() -> argparse.ArgumentParser:
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--json", action="store_true", help="rezultatul ca JSON pe stdout")
    p = argparse.ArgumentParser(prog="python -m beam_calculator", description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(__doc__.splitlines()[4:]))
    sub = p.add_subparsers(dest="comanda", required=True, metavar="comanda")

    def cmd(parinte, nume, functie, ajutor):
        x = parinte.add_parser(nume, parents=[comun], help=ajutor, description=ajutor)
        x.set_defaults(functie=functie)
        return x

    def grupa(nume, ajutor):
        x = sub.add_parser(nume, help=ajutor, description=ajutor)
        return x.add_subparsers(dest="subcomanda", required=True, metavar="subcomanda")

    # proiect
    s = grupa("proiect", "fișierul de proiect")
    x = cmd(s, "nou", cmd_proiect_nou, "proiect nou, gol")
    x.add_argument("fisier")
    x.add_argument("--seism", help="combinația seismică (ETABS)")
    x.add_argument("--grav", help="combinația gravitațională (ETABS)")
    x.add_argument("--suprascrie", action="store_true")
    x = cmd(s, "info", cmd_proiect_info, "datele proiectului și lista grinzilor")
    x.add_argument("fisier")
    x = cmd(s, "pachet", cmd_proiect_pachet, "creează un pachet din grinzile nivelurilor selectate")
    x.add_argument("fisier")
    x.add_argument("nume")
    x.add_argument("niveluri", nargs="+")
    x.add_argument("--inlocuieste", action="store_true")
    x.add_argument("-o", "--iesire")

    # grinda
    s = grupa("grinda", "grinzile proiectului (selectate după număr, id, titlu sau titlu@etaj)")
    x = cmd(s, "nou", cmd_grinda_nou, "grindă introdusă manual")
    x.add_argument("fisier")
    x.add_argument("--titlu", required=True)
    x.add_argument("--etaj", default="")
    x.add_argument("--deschideri", type=int, default=1)
    x.add_argument("--L", type=float, default=5.0, help="lungimea deschiderilor [m]")
    x.add_argument("--reazeme-separate", action="store_true", help="armătură separată pe reazemele interioare")
    x = cmd(s, "arata", cmd_grinda_arata, "datele unei grinzi")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x.add_argument("--deschidere", help="ex. 1,3 sau 2-4 (implicit toate)")
    x = cmd(s, "seteaza", cmd_grinda_seteaza, "schimbă date: cheie=valoare")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x.add_argument("valori", nargs="+", metavar="cheie=valoare",
                    help="materiale: beton fyk fyd gamma_Rd c_inf c_sup e; titlu etaj familie armare_continua; pe deschidere: "
                        "b h L L_ax L_liber dc eticheta jos st dr (ex. jos='3Ø20 / 2Ø16') etrieri (ex. 8/100/2) "
                        "etrieri.I etrieri.camp etrieri.J zona.I zona.J I.M_max I.M_min I.V_G camp.M_max J.M_min …")
    x.add_argument("--deschidere", help="deschiderile la care se aplică (implicit toate)")
    x = cmd(s, "sterge", cmd_grinda_sterge, "scoate grinda din proiect")
    x.add_argument("fisier")
    x.add_argument("grinda")

    # calcul
    x = cmd(sub, "calcul", cmd_calcul, "verifică grinzile cu armarea din proiect")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate")
    x.add_argument("--salveaza", action="store_true", help="scrie rezultatele în proiect")

    # propune
    x = cmd(sub, "propune", cmd_propune, "propunerea automată a armării")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="?")
    x.add_argument("--toate", action="store_true", help="toate grinzile, cu o singură salvare")
    x.add_argument("--pachet", help="grinzile unui pachet")
    x.add_argument("--strict", action="store_true", help="refuză soluțiile care nu trec calculul sau necesită detaliere")
    x.add_argument("--reguli", help="fișier de reguli (implicit: regulile proiectului sau cele implicite)")
    x.add_argument("--alternative", action="store_true", help="arată și alternativele")
    x.add_argument("--aplica", type=int, nargs="?", const=0, metavar="K",
                   help="aplică soluția (0 = recomandată, k = alternativa k), recalculează și salvează")
    x.add_argument("-o", "--iesire", help="salvează proiectul în alt fișier (cu --aplica)")

    x = cmd(sub, "redistribuire", cmd_redistribuire, "studiază redistribuirea pe diagrame statice semnate")
    x.add_argument("fisier", help="diagramele cazurilor statice, în format JSON")
    x.add_argument("--procent", type=float, required=True)
    x.add_argument("--proiect", help="verifică armarea grinzii cu momentele din studiu, fără salvare în proiect")
    x.add_argument("--grinda", help="selectorul grinzii din proiect")
    x.add_argument("-o", "--iesire", help="scrie rezultatele studiului în JSON")

    # raport
    x = cmd(sub, "raport", cmd_raport, "raportul de calcul (HTML sau PDF)")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate")
    x.add_argument("-o", "--iesire", required=True, help="raport.html sau raport.pdf")
    x.add_argument("--titlu")
    x.add_argument("--fara-schite", action="store_true")
    x.add_argument("--compact", action="store_true", help="rezumatul verificărilor și schițele, fără pașii de calcul")
    x.add_argument("--pachet", help="raportul grinzilor din pachet")

    # reguli
    s = grupa("reguli", "regulile motorului de propunere")
    x = cmd(s, "arata", cmd_reguli_arata, "regulile (implicite, dintr-un fișier sau din proiect)")
    x.add_argument("--fisier")
    x.add_argument("--proiect")
    x.add_argument("--grup", help="doar un grup (ex. Rânduri, Profile, Criterii)")
    x.add_argument("--ajutor", action="store_true", help="cu explicațiile fiecărei reguli")
    x = cmd(s, "export", cmd_reguli_export, "scrie regulile într-un fișier JSON")
    x.add_argument("-o", "--iesire", required=True)
    x.add_argument("--fisier")
    x.add_argument("--proiect")
    x = cmd(s, "seteaza", cmd_reguli_seteaza, "schimbă reguli: cheie=valoare (valori JSON pentru liste)")
    x.add_argument("valori", nargs="+", metavar="cheie=valoare")
    x.add_argument("--fisier", help="fișierul de reguli (se creează din cele implicite dacă lipsește)")
    x.add_argument("--proiect", help="sau regulile proiectului")

    # etabs
    s = grupa("etabs", "citire din ETABS-ul deschis")
    combinatii = argparse.ArgumentParser(add_help=False)
    combinatii.add_argument("--seism", help="înfășurătoarea seismică (implicit a proiectului, apoi ENVE)")
    combinatii.add_argument("--grav", help="combinația gravitațională (implicit a proiectului, apoi GS)")
    combinatii.add_argument("--camp", choices=("maxim", "mijloc"), default="maxim", help="stația de calcul în câmp")
    geom = argparse.ArgumentParser(add_help=False)
    geom.add_argument("--ignorate", nargs="*", help="șabloanele barelor ignorate (implicit ale proiectului / dummy*)")
    geom.add_argument("--perete-max", type=float, help="peretele traversat maxim [m] (implicit 3.0)")

    def cmd_e(nume, functie, ajutor, *parinti):
        x = s.add_parser(nume, parents=[comun, *parinti], help=ajutor, description=ajutor)
        x.set_defaults(functie=functie)
        sursa = x.add_mutually_exclusive_group()
        sursa.add_argument("--pid", type=int, help="atașează instanța ETABS cu acest PID")
        sursa.add_argument("--xml", help="citește un export de tabele ETABS, fără COM")
        return x

    cmd_e("model", cmd_etabs_model, "modelul deschis: etaje și combinații")
    x = cmd_e("grinda", cmd_etabs_grinda, "ce se extrage pentru o grindă simplă (eticheta + etaj)", combinatii)
    x.add_argument("eticheta")
    x.add_argument("etaj")
    x = cmd_e("lanturi", cmd_etabs_lanturi, "grinzile continue de pe un etaj (sau „toate”)", geom)
    x.add_argument("etaj")
    x.add_argument("--proiect", help="folosește regulile de lanț și barele ignorate ale proiectului")
    x.add_argument("--toate", action="store_true", help="și grinzile cu o singură deschidere")
    x = cmd_e("schita", cmd_etabs_schita, "schița etajului (PNG / SVG), opțional cu un lanț evidențiat", geom)
    x.add_argument("etaj")
    x.add_argument("-o", "--iesire", required=True)
    x.add_argument("--lant", nargs="+", metavar="ETICHETA", help="evidențiază lanțul acestor grinzi")
    x.add_argument("--fortat", action="store_true")
    x.add_argument("--proiect")
    x.add_argument("--latime", type=int, default=1800)
    x = cmd_e("importa", cmd_etabs_importa, "adaugă în proiect grinda (lanțul) din etichete, sau toate de pe etaj",
              combinatii, geom)
    x.add_argument("fisier")
    x.add_argument("etaj", help="numele etajului sau toate, împreună cu --toate")
    x.add_argument("etichete", nargs="*", help="ex. B28 B48 (în orice ordine)")
    x.add_argument("--fortat", action="store_true", help="compune grinda chiar dacă barele nu sunt continue")
    x.add_argument("--toate", action="store_true", help="toate lanțurile etajului")
    x.add_argument("--regula", action="store_true", help="salvează alegerea ca regulă de lanț în proiect")
    x.add_argument("--dubluri", action="store_true", help="adaugă și lanțurile deja existente în proiect")
    x = cmd_e("reciteste", cmd_etabs_reciteste, "recitește din ETABS grinzile proiectului (armarea rămâne)",
              combinatii, geom)
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*")
    return p


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):  # consola Windows redirecționată nu e UTF-8
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    a = parser().parse_args(argv)
    from .date_intrare import DateInvalide
    from .etabs.conexiune import EtabsError
    from .proiect import _json_sigur
    try:
        rez = a.functie(a)
    except (EroareCli, EtabsError, DateInvalide, OSError) as e:
        mesaj = "; ".join(e.erori) if isinstance(e, DateInvalide) else str(e)
        if a.json:
            print(json.dumps({"eroare": mesaj}, ensure_ascii=False))
        else:
            print(f"EROARE: {mesaj}", file=sys.stderr)
        return 1
    d, text, *cod = rez
    if a.json:
        print(json.dumps(_json_sigur(d), ensure_ascii=False, indent=1, default=str, allow_nan=False))
    elif text:
        print(text)
    return cod[0] if cod else 0


if __name__ == "__main__":
    sys.exit(main())
