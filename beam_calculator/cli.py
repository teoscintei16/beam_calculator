"""Linia de comandă: proiecte, calcul, propunerea armării, raport, reguli și ETABS.

    python -m beam_calculator <comandă> …        (sau `grinzi-cli` după `pip install -e .`)

Comenzile (detalii: `python -m beam_calculator <comandă> -h`, documentație: docs/cli.md):

    proiect nou | info | avertizari    fișierul de proiect (*.grinzi); avertizările, ca în interfață
    grinda  nou | arata | seteaza | sterge
    calcul                             verificarea grinzilor (nucleul de calcul)
    propune                            motorul de propunere a armării (opțional --aplica)
    armeaza                            propune și verifică armarea fără redistribuiri, cu opțiune explicită
                                       pentru redistribuirile automate
    manual  arata | reazem | delta | transfer   redistribuirile alese (ca săgețile din „Schiță interactivă”)
    schita                             schița armării ca în program (cu redistribuirile), PNG / SVG / PDF
    raport                             raportul de calcul (HTML sau PDF)
    vertical                           redistribuirea pe verticală (cu cascadă)
    plan                               redistribuirea în plan (grinzile paralele de pe etaj)
    rezolva                            redistribuirile în ordine: reazem → câmp, în plan, pe verticală
    diagrama                           schițele redistribuirilor (elevația verticală, reazem → câmp), SVG
    reguli  arata | export | seteaza   regulile motorului de propunere
    etabs   model | grinda | lanturi | schita | importa | reciteste   (ETABS deschis)

Orice comandă primește `--json`: rezultatul se scrie ca un singur obiect JSON pe stdout (pentru
scripturi și pentru AI). Coduri de ieșire: 0 = în regulă, 1 = eroare (date, fișier, ETABS),
2 = rezultat negativ (verificări care nu trec, propunere fără soluție).
"""

from __future__ import annotations

import argparse
import contextvars
import json
import math
import os
import sys
from copy import deepcopy
from dataclasses import fields, replace
from pathlib import Path

from . import armare as arm
from .calcul_grinda import calculeaza_grinda
from .date_intrare import FORTA_TAIETOARE, SetEtrieri, etrieri_din_liste
from .formatare import raport as fmt_raport
from .propunere.etrieri import etrier_text
from .proiect import (
    _json_sigur,
    CAPETE,
    EFORTURI,
    SECTIUNI,
    GrindaProiect,
    Proiect,
    citeste_json,
    configuratie,
    date_deschidere,
    deschideri_manuale,
    lungime_ax,
    rezumat,
    seteaza_armare_fata,
)


class EroareCli(Exception):
    """Eroare de utilizare (fișier, grindă negăsită, valoare greșită): mesaj și cod 1."""


class ParserCli(argparse.ArgumentParser):
    def error(self, message):
        raise EroareCli(message)


# ---------------------------------------------------------------- utilitare


def _citeste_json(cale: str, codare: str = "utf-8"):
    try:
        return citeste_json(cale, codare)
    except (FileNotFoundError, ValueError) as e:  # mesajele sunt deja în română, cu calea
        raise EroareCli(str(e)) from e


def _incarca(cale: str) -> Proiect:
    try:
        return Proiect.incarca(cale)
    except (FileNotFoundError, ValueError) as e:
        raise EroareCli(str(e)) from e


# `--simulare`: lista în care _salveaza pune ce s-ar fi scris (None = se scrie normal)
_SIMULARE: contextvars.ContextVar[list | None] = contextvars.ContextVar("simulare", default=None)


def simulare_activa() -> bool:
    return _SIMULARE.get() is not None


def _recalculeaza_pentru_diferente(pr: Proiect, g: GrindaProiect) -> None:
    calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)


def _salveaza(proiect: Proiect, cale: str) -> str:
    """Scrie proiectul; cu `--simulare` nu scrie nimic și reține ce s-ar schimba față de fișierul de pe disc
    (sau, pentru un fișier nou, față de proiectul de la care a plecat comanda)."""
    sim = _SIMULARE.get()
    if sim is None:
        return str(proiect.salveaza(cale))
    from .diferente import diferente_proiect
    tinta = Path(cale) if Path(cale).suffix else Path(cale).with_suffix(".grinzi")
    sursa = sim[0]["sursa"] if sim and "sursa" in sim[0] else None
    reper = tinta if tinta.is_file() else (Path(sursa) if sursa and Path(sursa).is_file() else None)
    try:
        vechi = Proiect.incarca(reper) if reper is not None else None
    except (FileNotFoundError, ValueError):
        vechi, reper = None, None
    dif = diferente_proiect(vechi, proiect, _recalculeaza_pentru_diferente)
    sim.append({**dif, "fisier": str(tinta), "exista": tinta.is_file(),
                "comparat_cu": str(reper) if reper else None})
    return str(tinta)


def _grinda(proiect: Proiect, sel: str) -> GrindaProiect:
    """Grinda după număr (1, 2, … din `proiect info`), id, titlu sau „titlu@etaj”."""
    g = proiect.grinzi
    s = sel.strip()
    if s.isdigit() and 1 <= int(s) <= len(g):
        return g[int(s) - 1]
    if (x := proiect.grinda(s)) is not None:
        return x
    titlu, _, etaj = s.partition("@")
    gasite = [x for x in g if titlu.strip().lower() in (x.titlu.lower(), x.titlu_initial.lower())
              and (not etaj or x.etaj.lower() == etaj.strip().lower())]
    if len(gasite) == 1:
        return gasite[0]
    if len(gasite) > 1:
        raise EroareCli(f"„{sel}” nu e unic ({', '.join(f'{x.titlu}@{x.etaj}' for x in gasite)}): adaugă @etaj sau "
                        "folosește numărul / id-ul din `proiect info`.")
    raise EroareCli(f"Nu găsesc grinda „{sel}”. Grinzile proiectului: "
                    + ("; ".join(f"{i}: {x.titlu}@{x.etaj} ({x.id})" for i, x in enumerate(g, 1)) or "niciuna"))


def _grinzi(proiect: Proiect, sel: list[str] | None, etaje: list[str] | None = None) -> list[GrindaProiect]:
    """Grinzile alese (implicit toate), opțional doar de pe etajele date."""
    out = [_grinda(proiect, s) for s in sel] if sel else list(proiect.grinzi)
    if etaje:
        e = {x.strip().lower() for x in etaje}
        necunoscute = e - {x.etaj.lower() for x in proiect.grinzi}
        if necunoscute:
            raise EroareCli(f"etajele {', '.join(sorted(necunoscute))} nu au grinzi în proiect (etajele cu grinzi: "
                            f"{', '.join(sorted({x.etaj for x in proiect.grinzi}))})")
        out = [x for x in out if x.etaj.lower() in e]
    return out


FETE = {"st": "st", "stanga": "st", "stânga": "st", "i": "st", "dr": "dr", "dreapta": "dr", "j": "dr"}


def _fata(g: GrindaProiect, s: str) -> tuple[int, str]:
    """„D1:st”, „1:dr”, „D2.stanga” → (indicele deschiderii, „st” / „dr”)."""
    import re
    m = re.match(r"^\s*[Dd]?(\d+)\s*[:.\s]\s*(\w+)\s*$", s or "")
    if not m or m.group(2).lower() not in FETE:
        raise EroareCli(f"„{s}”: reazemul se dă ca D<deschidere>:st sau D<deschidere>:dr (ex. D1:st)")
    i = int(m.group(1))
    if not 1 <= i <= len(g.deschideri):
        raise EroareCli(f"grinda {g.titlu} / {g.etaj} are deschiderile 1–{len(g.deschideri)}, nu {i}")
    return i - 1, FETE[m.group(2).lower()]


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
    except ValueError as e:
        raise EroareCli(f"{cheie}: „{v}” nu e un număr") from e
    if not math.isfinite(numar):
        raise EroareCli(f"{cheie}: „{v}” trebuie să fie un număr finit")
    return numar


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
    if os.environ["QT_QPA_PLATFORM"] == "offscreen" and "QT_QPA_FONTDIR" not in os.environ:
        # platforma „offscreen” nu vede fonturile sistemului: fără ele schițele PNG ies fără text
        fonturi = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" if os.name == "nt" else None
        if fonturi is not None and fonturi.is_dir():
            os.environ["QT_QPA_FONTDIR"] = str(fonturi)
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(["beam_calculator"])


# ---------------------------------------------------------------- calcul


def _prag(pr: Proiect) -> tuple[float, bool]:
    """Pragul și activarea redistribuirii pe reazemele comune, din regulile de armare ale proiectului."""
    from .redistribuire import prag_din_reguli
    return prag_din_reguli(pr.reguli_armare)


def _text_redistribuire(red: dict | None) -> str:
    if not red or not red.get("ok"):
        return ""
    if red["rol"] == "cedeaza":
        return f"  ⇄ redistribuit către {red['cu']} (ΔM {red['deficit']:.1f} kNm) → 1.00"
    return f"  ⇄ preia ΔM {red['deficit']:.1f} kNm de la {red['cu']} → {fmt_raport(red['raport_final'])}"


def _text_calcul(g: GrindaProiect, rez: list[dict]) -> str:
    L = [f"{g.titlu}" + (f" / {g.etaj}" if g.etaj else "") + f"  ({len(g.deschideri)} deschideri)"]
    nume = {"jos": "câmp", "st": "reazem st", "dr": "reazem dr"}
    for r in rez:
        r = {**r, "eticheta": "" if r["eticheta"] == f"D{r['deschidere']}" else r["eticheta"]}
        if r["ok"] is None:
            L.append(f"  D{r['deschidere']} {r['eticheta']}".rstrip() + ": DATE INVALIDE – " + "; ".join(r["erori"]))
            continue
        L.append(f"  D{r['deschidere']} {r['eticheta']}".rstrip() + ": " + ("NU TRECE" if not r["ok"] else
                 "OK cu atenționări" if r.get("atentionari") else "OK"))
        for k in SECTIUNI:
            s = r["sectiuni"][k]
            L.append(f"    {nume[k]:10} {r['armare'][k]:22} MEd {s['M_Ed']:8.1f}  MRd {s['M_Rd']:8.1f}  "
                     f"MRd/MEd {fmt_raport(s['raport'], 2, 5)}  ρ {s['rho']:.4f} (min {s['rho_min']:.4f})  {'ok' if s['ok'] else 'NU'}"
                     + _text_redistribuire(s.get("redistribuire")))
        L.append(f"    etrieri: Vetr {r['V_etr']:.1f} kN, VRd,s {r['V_Rd_s']:.1f} kN  {'ok' if r['ok_etrieri'] else 'NU'}"
                 + (f"; bare înclinate A_si,nec {r['Asi_nec']:.0f} mm², puse {r['Asi_eff']:.0f} mm² "
                    f"{'ok' if r['ok_inclinate'] else 'NU'}" if r["inclinate"] else "")
                 + (f"; grindă scurtă (cuplare), L₀ = {r['L0']:g} m" if r["cuplare"] else "")
                 + ("" if r["ok_completare"] else "; câmp sub 50 % din reazeme (7.3)"))
        for k, v in r["etrieri_zone"].items():
            zona = {"st": "stânga", "dr": "dreapta", "camp": "câmp"}[k]
            l = f"{v['lungime']:.3f} m, " if "lungime" in v else ""
            L.append(f"      {zona}: {l}Vetr {v['V_etr']:.1f} kN, VRd,s {v['V_Rd_s']:.1f} kN")
        for m in r["mesaje"]:
            L.append(f"    · {m}")
        for m in r.get("atentionari") or []:
            L.append(f"    ⚠ {m}")
        for m in r["avertizari"]:
            if m not in (r.get("atentionari") or []) and f"armare: {m}" not in (r.get("atentionari") or []):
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
    from .avertizari import NUME_STARE, stare_grinda
    pr = _incarca(a.fisier)
    grinzi = []
    for i, g in enumerate(pr.grinzi, 1):
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)  # verdictul cu versiunea de acum, nu cel salvat (proiectul nu se schimbă)
        stari = [None if d.rezultat is None else bool(d.rezultat.get("ok")) for d in g.deschideri]
        grinzi.append({"nr": i, "id": g.id, "titlu": g.titlu, "etaj": g.etaj, "sursa": g.sursa,
                       "pachet": g.pachet, "surse_pachet": g.surse_pachet,
                       "deschideri": len(g.deschideri), "lungime": round(g.lungime, 3),
                       "armare_continua": g.armare_continua, "beton": g.materiale.get("beton"),
                       "ok": None if None in stari or not stari else all(stari), "avertizari": list(g.avertizari),
                       "stare": stare_grinda(g),
                       "atentionari": sum(len((d.rezultat or {}).get("atentionari") or []) for d in g.deschideri)})
    d = {"fisier": a.fisier, "model_etabs": pr.model_etabs, "combinatie_seismica": pr.combinatie_seismica,
         "combinatie_gravitationala": pr.combinatie_gravitationala, "ignorate": pr.ignorate,
         "eforturi_reazem": pr.eforturi_reazem, "perete_max": pr.perete_max, "reguli_lanturi": pr.reguli, "reguli_armare_proprii": bool(pr.reguli_armare),
         "grinzi": grinzi, "pachete": pr.pachete}
    L = [f"Proiect {a.fisier}",
         f"  model ETABS: {pr.model_etabs or '—'};  combinații: {pr.combinatie_seismica or '—'} / "
         f"{pr.combinatie_gravitationala or '—'}",
         f"  bare ignorate: {', '.join(pr.ignorate) or '—'};  reguli de armare: "
         f"{'ale proiectului' if pr.reguli_armare else 'implicite'}",
         f"  {len(grinzi)} grinzi:"]
    for x in grinzi:
        L.append(f"  {x['nr']:3}. {x['titlu']}{'@' + x['etaj'] if x['etaj'] else ''}  [{x['id']}]  "
                 f"{x['deschideri']} desch., L = {x['lungime']:.2f} m, {NUME_STARE[x['stare']]}"
                 + (f" (⚠ {x['atentionari']})" if x["atentionari"] else "")
                 + (f"  ({len(x['avertizari'])} avertizări)" if x["avertizari"] else ""))
    return d, "\n".join(L)


def cmd_proiect_avertizari(a) -> tuple[dict, str, int]:
    """Lista avertizărilor proiectului (ca panoul „Avertizări” din interfață), cu verdictul recalculat."""
    from .avertizari import GRAVITATI, NUME_GRAVITATE, avertizari_proiect
    pr = _incarca(a.fisier)
    if a.gravitate and a.gravitate not in GRAVITATI:
        raise EroareCli(f"gravitate: {' / '.join(GRAVITATI)}")
    grinzi = _grinzi(pr, a.grinda, a.etaj)
    for g in grinzi:
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)  # proiectul nu se schimbă
    lista = [x for x in avertizari_proiect(pr, grinzi) if not a.gravitate or x.gravitate == a.gravitate]
    numar = {k: sum(x.gravitate == k for x in lista) for k in GRAVITATI}
    L = [f"Avertizări: {numar['blocant']} blocante, {numar['atentie']} atenționări, {numar['info']} informative"]
    simbol = {"blocant": "✘", "atentie": "⚠", "info": "i"}
    for x in lista:
        loc = f"{x.grinda}{'@' + x.etaj if x.etaj else ''}" + (f" {x.eticheta}" if x.eticheta else "")
        L.append(f"  {simbol[x.gravitate]} {NUME_GRAVITATE[x.gravitate]:10} {loc}: {x.text}")
    return ({"numar": numar, "avertizari": [x.ca_dict() for x in lista]}, "\n".join(L),
            2 if numar["blocant"] else 0)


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


def cmd_proiect_antet(a) -> tuple[dict, str]:
    from .proiect import CAMPURI_ANTET
    pr = _incarca(a.fisier)
    chei = dict(CAMPURI_ANTET)
    for k, v in _atribuiri(a.valori or []):
        if k not in chei:
            raise EroareCli(f"câmp necunoscut „{k}”. Câmpuri: {', '.join(chei)}")
        if v:
            pr.antet[k] = v
        else:
            pr.antet.pop(k, None)
    if a.valori:
        _salveaza(pr, a.fisier)
    return dict(pr.antet), "\n".join(f"  {chei[k]:20} {pr.antet.get(k, '—')}  ({k})" for k in chei)


def cmd_proiect_reazeme(a) -> tuple[dict, str]:
    from .eforturi_reazem import ALEGERI, schimba, text_schimbare
    from .redistribuire_automata import anuleaza_pentru
    pr = _incarca(a.fisier)
    if a.alegere is None:
        return {"eforturi_reazem": pr.eforturi_reazem}, f"Eforturile pe reazem: {ALEGERI[pr.eforturi_reazem]}"
    schimbate, de_recitit = schimba(pr, a.alegere)
    for g in {g.id: g for g in [*schimbate, *anuleaza_pentru(pr, schimbate)]}.values():
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)
    _salveaza(pr, a.fisier)
    text = f"Eforturile pe reazem: {ALEGERI[a.alegere]}. {text_schimbare(schimbate, de_recitit)}"
    return {"eforturi_reazem": a.alegere, "schimbate": [g.id for g in schimbate],
            "de_recitit": [g.id for g in de_recitit]}, text


def cmd_proiect_importa(a) -> tuple[dict, str]:
    from .proiect import importa_grinzi
    pr = _incarca(a.fisier)
    if Path(a.sursa).resolve() == Path(a.fisier).resolve():
        raise EroareCli("Sursa e chiar proiectul în care importi.")
    sursa = _incarca(a.sursa)
    ids = [g.id for g in _grinzi(sursa, a.grinzi)] if a.grinzi else None
    try:
        adaugate, sarite, avert = importa_grinzi(pr, sursa, ids, a.dubluri)
    except ValueError as ex:
        raise EroareCli(str(ex)) from ex
    if adaugate:
        _salveaza(pr, a.fisier)
    linii = [f"Importate {len(adaugate)} grinzi din {Path(a.sursa).name}: "
             + (", ".join(f"{g.titlu}@{g.etaj}" if g.etaj else g.titlu for g in adaugate) or "—")]
    if sarite:
        linii.append("Sărite (există deja): " + ", ".join(sarite))
    linii += [f"Atenție: {x}" for x in avert]
    return ({"importate": [{"id": g.id, "titlu": g.titlu, "etaj": g.etaj} for g in adaugate], "sarite": sarite,
             "avertizari": avert}, "\n".join(linii))


def cmd_proiect_exporta(a) -> tuple[dict, str]:
    from .proiect import proiect_cu_grinzi
    pr = _incarca(a.fisier)
    tinta = Path(a.iesire)
    if tinta.resolve() == Path(a.fisier).resolve():
        raise EroareCli("Alege alt fișier decât proiectul sursă.")
    if tinta.exists() and not a.suprascrie:
        raise EroareCli(f"{tinta} există deja (folosește --suprascrie)")
    ids = {g.id for g in _grinzi(pr, a.grinzi)}
    try:
        nou = proiect_cu_grinzi(pr, list(ids))
    except ValueError as e:
        raise EroareCli(str(e)) from e
    cale = _salveaza(nou, str(tinta))
    legate = [{"id": g.id, "titlu": g.titlu, "etaj": g.etaj} for g in nou.grinzi if g.id not in ids]
    return {"fisier": cale, "grinzi": len(nou.grinzi), "incluse_prin_transferuri": legate}, (
        f"Exportate {len(nou.grinzi)} grinzi în {cale}."
        + (f" {len(legate)} incluse pentru a păstra transferurile." if legate else "")
    )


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
    return {"deschidere": d.index, "eticheta": d.eticheta, "nume": d.nume, "b": x["b"], "h": x["h"],
            "L": lungime_ax(x), "L_ax": lungime_ax(x), "L_liber": d.lumina(),
            "L0": round(d.lumina(), 4), "L0_impusa": x.get("L0"), "inclinate": x.get("inclinate"),
            "dc": x["dc"], "eforturi": x["eforturi"],
            "armare": {k: arm.text(configuratie(x, k)) for k in SECTIUNI},
            "etrieri": x["etrieri"], "reazem_st": d.reazem_st, "reazem_dr": d.reazem_dr,
            "etrieri_zone": x.get("etrieri_zone", {}), "lungimi_zone": x.get("lungimi_zone", {}),
            "surse_pachet": (d.etabs or {}).get("surse_pachet", {}),
            "extreme_etabs": (d.etabs or {}).get("extreme", {}),
            "surse": x.get("surse", {}), "rezultat": d.rezultat,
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
                 f"L₀ = {x['L0']:g} m{' (impusă)' if x['L0_impusa'] else ''}, DC {x['dc'] or '—'}")
        ef = x["eforturi"]
        for c in CAPETE:
            L.append(f"    {c:5} M_max {ef[c]['M_max']:9.2f}  M_min {ef[c]['M_min']:9.2f}  V_G {ef[c]['V_G']:9.2f}")
        L.append(f"    armare: jos {x['armare']['jos']}, st {x['armare']['st']}, dr {x['armare']['dr']};  etrieri "
                 + ", ".join(etrier_text(e) for e in etrieri_din_liste(x["etrieri"]))
                 + (f";  înclinate {x['inclinate'][0]}Ø{x['inclinate'][1]:g} / direcție" if x["inclinate"] else ""))
    return d, "\n".join(L)


CHEI_MATERIALE = ("beton", "fyk", "fyd", "gamma_Rd", "c_inf", "c_sup", "e", "forta_taietoare")


def seteaza_valoare(g: GrindaProiect, idx: list[int], cheie: str, v: str, vecine: list | None = None) -> None:
    """O atribuire `cheie=valoare` pe grindă (materiale, titlu) sau pe deschiderile `idx`; în `vecine` se notează
    fețele de reazem schimbate odată cu armătura de pe un reazem interior comun („D1:dr”)."""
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
        elif cheie == "forta_taietoare":
            if v.strip().lower() not in FORTA_TAIETOARE:
                raise EroareCli(f"forta_taietoare: {' sau '.join(FORTA_TAIETOARE)} "
                                f"({'; '.join(f'{k} = {t}' for k, t in FORTA_TAIETOARE.items())})")
            g.materiale["forta_taietoare"] = v.strip().lower()
        else:
            g.materiale[cheie] = _float(v, cheie)
        for d in g.deschideri:
            d.rezultat = None
        return
    if cheie == "titlu":
        if g.sursa == "manual":
            g.titlu = v
        else:  # etichetele se păstrează: după ele se recunoaște grinda pe alt etaj; titlu= (gol) revine la ele
            initial = g.titlu_initial or g.titlu
            g.titlu, g.titlu_initial = v or initial, initial if v and v != initial else ""
        return
    if cheie in ("etaj", "familie"):
        setattr(g, cheie, v)
        return
    if cheie == "armare_continua":
        g.armare_continua = v.lower() in ("1", "da", "true", "yes")
        return
    for i in idx:
        d = g.deschideri[i]
        x = d.intrari
        if cheie in ("b", "h", "L", "L_ax"):
            k = "L" if cheie == "L_ax" else cheie
            x[k] = _float(v, cheie)
            if k == "L":
                x.pop("L_ax", None)
        elif cheie in ("L0", "L_liber"):  # lumina impusă; „auto” / 0 = automată
            x["L0"] = None if v.strip().lower() in ("", "auto", "0") else _float(v, "L0")
            x.pop("L_liber", None)
        elif cheie == "inclinate":  # „2/20” = 2Ø20 pe direcție; „-” = fără
            if v.strip() in ("", "-", "0"):
                x["inclinate"] = None
            else:
                parti = v.replace("Ø", "/").replace("fi", "/").split("/")
                if len(parti) != 2:
                    raise EroareCli(f"inclinate: „{v}” nu e de forma n/Ø (ex. 2/20)")
                x["inclinate"] = [int(_float(parti[0], "n")), _float(parti[1], "Ø")]
        elif cheie == "dc":
            if v.upper() not in ("DCL", "DCM", "DCH", ""):
                raise EroareCli("dc: DCL, DCM sau DCH")
            x["dc"] = v.upper()
        elif cheie == "eticheta":
            d.eticheta = v
        elif cheie in SECTIUNI:  # pe reazemul interior comun se schimbă și fața vecină, ca în schița interactivă
            try:
                cfg = arm.parseaza(v)
            except ValueError as e:
                raise EroareCli(f"{cheie}: {e}") from e
            for j, fata in seteaza_armare_fata(g, i, cheie, cfg)[1:]:
                g.deschideri[j].rezultat = None
                if vecine is not None:
                    vecine.append(f"D{j + 1}:{fata}")
        elif cheie in ("zona.I", "zona.J"):
            x.setdefault("lungimi_zone", {})[cheie[-1]] = _float(v, cheie)
        elif cheie in ("etrieri", "etrieri.I", "etrieri.camp", "etrieri.J"):
            zona = cheie.partition(".")[2]
            if zona and v.strip() == "-":
                x.get("etrieri_zone", {}).pop(zona, None)
                d.rezultat = None
                continue
            seturi = []
            for s in v.replace(";", " ").split():
                parti = s.split("/")
                if len(parti) not in (2, 3, 4) or (len(parti) >= 3 and parti[2] != "2"):
                    raise EroareCli(f"etrieri: „{s}” trebuie să fie Ø/pas_reazem/2/pas_câmp (ex. 8/100/2/150)")
                diam, pas = _float(parti[0], "Ø"), _float(parti[1], "pas reazem")
                camp = _float(parti[3], "pas câmp") if len(parti) == 4 else None
                if min(diam, pas, camp if camp is not None else pas) <= 0:
                    raise EroareCli("etrieri: diametrul și pașii trebuie să fie pozitivi")
                seturi.append(SetEtrieri(diam, pas, 2, camp).ca_lista())
            if not seturi:
                raise EroareCli("etrieri: cel puțin un set")
            if zona:
                x.setdefault("etrieri_zone", {})[zona] = seturi
            else:
                x["etrieri"] = seturi
        elif "." in cheie and cheie.split(".", 1)[0] in CAPETE and cheie.split(".", 1)[1] in EFORTURI:
            c, e = cheie.split(".", 1)
            x["eforturi"][c][e] = _float(v, cheie)
            x["surse"].pop(cheie, None)
        else:
            raise EroareCli(f"cheie necunoscută „{cheie}”. Chei: {', '.join(CHEI_MATERIALE)}, titlu, etaj, "
                            "armare_continua; pe deschidere: b, h, L, L0, dc, eticheta, jos, st, dr, etrieri, "
                            "inclinate, "
                            "I|camp|J.M_max|M_min|V_G")
        d.rezultat = None


def cmd_grinda_seteaza(a) -> tuple[dict, str]:
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    idx = _deschideri(g, a.deschidere)
    vecine: list[str] = []
    for k, v in _atribuiri(a.valori):
        seteaza_valoare(g, idx, k, v, vecine)
    _salveaza(pr, a.fisier)
    vecine = list(dict.fromkeys(vecine))
    return ({"id": g.id, "deschideri": [i + 1 for i in idx], "setate": dict(_atribuiri(a.valori)),
             "fete_vecine": vecine},
            f"{g.titlu}: {len(a.valori)} valori setate pe deschiderile {', '.join(str(i + 1) for i in idx)}."
            + (f" Reazem interior comun: s-a schimbat și {', '.join(vecine)}." if vecine else ""))


def cmd_grinda_sterge(a) -> tuple[dict, str]:
    from .redistribuire_automata import anuleaza_pentru

    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    atinse = anuleaza_pentru(pr, [g])
    pr.grinzi.remove(g)
    _recalculeaza_salveaza(pr, (x for x in atinse if x is not g), a.fisier)
    return {"id": g.id, "titlu": g.titlu}, f"Grinda {g.titlu} a fost scoasă din proiect."


def cmd_calcul(a) -> tuple[dict, str, int]:
    pr = _incarca(a.fisier)
    grinzi = _grinzi(pr, a.grinda, a.etaj)
    if not grinzi:
        raise EroareCli("Nu există grinzi de verificat în selecție.")
    if a.fara_redistribuiri:
        from .redistribuire_automata import anuleaza_pentru
        anuleaza_pentru(pr, grinzi)
    prag, reazem_comun = _prag(pr)
    rez = {g.id: calculeaza_grinda(g, prag, reazem_comun and not a.fara_redistribuiri, pr.reguli_armare)
           for g in grinzi}
    if a.salveaza:
        _salveaza(pr, a.fisier)
    out = [{"id": g.id, "titlu": g.titlu, "etaj": g.etaj, "ok": bool(rez[g.id]) and all(r["ok"] for r in rez[g.id]),
            "deschideri": rez[g.id]} for g in grinzi]
    ok = all(g["ok"] for g in out)
    d = {"ok": ok, "fara_redistribuiri": a.fara_redistribuiri, "grinzi": out}
    t = "" if a.json else "\n\n".join(_text_calcul(g, rez[g.id]) for g in grinzi)
    return d, t, (0 if ok else 2)


# ---------------------------------------------------------------- propunere


def reguli_pentru(a, pr: Proiect | None):
    """Regulile: --reguli fișier > regulile proiectului > implicite."""
    from .propunere import Reguli
    if getattr(a, "reguli", None):
        try:
            return Reguli.incarca(a.reguli), f"fișierul {a.reguli}"
        except FileNotFoundError as e:
            raise EroareCli(str(e)) from e
        except ValueError as e:
            raise EroareCli(str(e) if str(e).startswith(str(Path(a.reguli))) else f"{a.reguli}: {e}") from e
        except (OSError, TypeError) as e:
            raise EroareCli(f"{a.reguli}: {e}") from e
    if pr is not None and pr.reguli_armare:
        try:
            return Reguli.din_dict(pr.reguli_armare), "proiect"
        except (ValueError, TypeError) as e:
            raise EroareCli(f"regulile de armare ale proiectului nu sunt valide: {e}") from e
    return Reguli(), "implicite"


def _solutie_dict(prop, s) -> dict:
    zone = []
    for z in prop.model.zone:
        v = s.variante[z.id]
        zone.append({"zona": z.id, "eticheta": z.eticheta, "tip": z.tip, "M_Ed": round(v.M_Ed, 2),
                     "armare": v.text, "As": round(v.As, 1), "M_Rd": round(v.M_Rd, 2), "raport": round(v.raport, 3)})
    return {"profil": prop.reguli.profile[s.profil].nume, "zone": zone,
            "armare": [{k: arm.text(c) for k, c in x.items()} for x in s.armare],
            "reazeme_rand1_comun": list(s.reazeme_rand1 or ()),
            "etrieri": [{"deschidere": e.deschidere + 1, "eticheta": e.eticheta, "ok": e.ok, "diametru": e.diametru,
                         "pas": e.pas, "ramuri": e.ramuri, "text": e.text, "V_etr": round(e.V_etr, 2),
                         "V_Rd_s": round(e.V_Rd_s, 2), "s_max": round(e.s_max, 1), "motiv": e.motiv,
                         "seturi": e.seturi, "zone": e.zone, "inclinate": list(e.inclinate) if e.inclinate else None,
                         "Asi_nec": None if e.Asi_nec is None else round(e.Asi_nec, 1)}
                        for e in s.etrieri],
            "metrici": {k: v for k, v in s.metrici.items() if isinstance(v, (int, float, str))}}


def _propune_grinda(a, pr, g, reguli, sursa) -> tuple[dict, str, int]:
    from .propunere import aplica, propune, verifica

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
    ales = a.aplica if a.aplica is not None else 0
    if not 0 <= ales < len(sol):
        raise EroareCli(f"--aplica {ales}: sunt {len(sol) - 1} alternative (0 = soluția recomandată)")
    candidata = deepcopy(g)
    aplica(candidata, sol[ales])
    calcul = calculeaza_grinda(candidata, *_prag(pr), reguli=pr.reguli_armare)
    ok = bool(calcul) and all(v["ok"] for v in calcul) and sol[ales].ok_etrieri
    d["selectata"] = ales
    d["ok_calcul"] = ok
    d["detaliere_necesara"] = any(v.get("cuplare") or (v.get("inclinate") and not v.get("ok_inclinate"))
                                  for v in calcul)
    d["verificare_calcul"] = calcul
    d["verificare"] = verifica(g, sol[ales], reguli) if ales else prop.verificare
    selectata = d["alternative"][ales - 1] if ales else d["solutie"]
    L.append(f"  profil {selectata['profil']}")
    for j in selectata["reazeme_rand1_comun"]:
        L.append(f"  reazem {prop.model.etichete[j - 1]}–{prop.model.etichete[j]}: rândul 1 comun, călăreți locali")
    for z in selectata["zone"]:
        L.append(f"  {z['eticheta']:42} {z['armare']:22} As {z['As']:7.0f}  MEd {z['M_Ed']:8.1f}  "
                 f"MRd {z['M_Rd']:8.1f}  {fmt_raport(z['raport'], 2, 5)}")
    for e in selectata["etrieri"]:
        incl = (f", înclinate {e['inclinate'][0]}Ø{e['inclinate'][1]:g} / direcție" if e["inclinate"] else "")
        L.append(f"  etrieri {e['eticheta']}: {e['text']}{incl} {'' if e['ok'] else '– NU AJUNG '}({e['motiv']})")
    for v, c in zip(d["verificare"], calcul):
        if v["ok"] and not c["ok"]:
            v["probleme"].append("Verificarea armării aplicate nu trece. Vezi rezultatul calculului deschiderii.")
        v["ok"] = bool(c["ok"])
        v["atentionari"] = list(c.get("atentionari") or [])
        L.append(f"  verificare {v['eticheta']}: "
                 + ("NU TRECE" if not v["ok"] else "OK cu atenționări" if v["atentionari"] else "OK")
                 + "".join(f"\n    ⚠ {w}" for w in v["atentionari"])
                 + "".join(f"\n    - {p}" for p in v["probleme"]) + "".join(f"\n    · {w}" for w in v["avertizari"]))
    for m in prop.mesaje:
        L.append(f"  · {m}")
    if a.alternative:
        for k, alt in enumerate(d["alternative"], 1):
            L.append(f"  alternativa {k} (profil {alt['profil']}): "
                     + "; ".join(f"{z['zona']} {z['armare']}" for z in alt["zone"])
                     + ("; etrieri " + ", ".join(e["text"] for e in alt["etrieri"]) if alt["etrieri"] else ""))
    elif prop.alternative:
        L.append(f"  ({len(prop.alternative)} alternative: --alternative le arată)")
    if not ok or (a.strict and d["detaliere_necesara"]):
        d["status"] = "insuficient"
        L.append("Armarea aleasă nu trece verificarea completă." if not ok
                 else "--strict: armarea aleasă necesită verificări de detaliere.")
        return d, "\n".join(L), 2
    if a.aplica is not None:
        g.deschideri = candidata.deschideri
    return d, "\n".join(L), 0


def _grinzi_din_pachet(pr: Proiect, pachet: str) -> list[GrindaProiect]:
    if pachet not in pr.pachete:
        raise EroareCli(f"Pachet necunoscut: {pachet}")
    return [g for g in pr.grinzi if g.pachet == pachet]


def cmd_propune(a) -> tuple[dict, str, int]:
    pr = _incarca(a.fisier)
    if sum(bool(x) for x in (a.grinda, a.toate, a.pachet)) != 1:
        raise EroareCli("Alege o grindă, --toate sau --pachet.")
    if a.grinda:
        grinzi = [_grinda(pr, a.grinda)]
    else:
        grinzi = _grinzi_din_pachet(pr, a.pachet) if a.pachet else pr.grinzi
    if not grinzi:
        raise EroareCli("Selecția nu conține grinzi.")
    reguli, sursa = reguli_pentru(a, pr)
    rezultate = [_propune_grinda(a, pr, g, reguli, sursa) for g in grinzi]
    date, mesaje, coduri = zip(*rezultate)
    cod = max(coduri)
    out = date[0] if a.grinda else {"grinzi": list(date), "pachet": a.pachet}
    text = "\n".join(mesaje)
    if a.aplica is not None and cod == 0:
        cale = _salveaza(pr, a.iesire or a.fisier)
        for d in date:
            d["aplicata"] = a.aplica
        out["salvat"] = cale
        text += f"\nProiect salvat în {cale}"
    return out, text, cod


# ---------------------------------------------------------------- propune și calculează tot


def cmd_armeaza(a) -> tuple[dict, str, int]:
    """Propune și verifică grinzile alese. Redistribuirile automate se cer explicit."""
    import time

    from . import redistribuire_automata as ra
    from . import redistribuire_verticala as rv
    pr = _incarca(a.fisier)
    grinzi = _grinzi(pr, a.grinda, a.etaj)
    if not grinzi:
        raise EroareCli("nicio grindă aleasă")
    reguli, sursa = reguli_pentru(a, pr)
    if a.fara_redistribuiri and a.fara is not None:
        raise EroareCli("Alege --fara-redistribuiri sau --fara pentru a exclude numai pașii indicați.")
    cu_redistribuiri = a.cu_redistribuiri or a.fara is not None
    pasi = tuple(p for p in ra.PASI if p not in (a.fara or ())) if cu_redistribuiri else ()
    if cu_redistribuiri:
        if "camp" not in pasi:
            reguli = replace(reguli, redistribuire_camp=False)
    else:
        reguli = replace(reguli, redistribuire_reazem_comun=False, permite_redistribuire=False,
                        redistribuire_camp=False, redistribuire_plan=False, redistribuire_verticala=False)
        if not a.de_la_zero and any(
            d.intrari.get("redistribuire_camp") or d.intrari.get("redistribuire_reazeme")
            or rv.inregistrari(d.intrari) for g in grinzi for d in g.deschideri
        ):
            raise EroareCli("Selecția are redistribuiri deja salvate. Folosește --de-la-zero cu -o pentru o copie "
                            "fără ele, sau --cu-redistribuiri pentru a le păstra.")
    if a.de_la_zero:
        ra.anuleaza_pentru(pr, grinzi)
    t0 = time.time()

    def progres(k, n, text):
        if a.progres:
            print(f"[{k}/{n}] {text}", file=sys.stderr, flush=True)
        return True

    fara_reazem = {g.id for g in grinzi} if not cu_redistribuiri else ()
    stari = ra.armeaza_tot(pr, grinzi, reguli, pasi, progres, fara_reazem_comun=fara_reazem)
    cale = _salveaza(pr, a.iesire or a.fisier)
    ok = sum(st.ok for st in stari)
    d = {"reguli": sursa, "cu_redistribuiri": cu_redistribuiri, "pasi": list(pasi),
         "timp": round(time.time() - t0, 1), "salvat": cale,
         "grinzi": [{"id": st.grinda.id, "titlu": st.grinda.titlu, "etaj": st.grinda.etaj, "stare": st.stare,
                     "ok": st.ok, "folosite": st.rezolvare.folosite if st.rezolvare else [], "mesaj": st.mesaj,
                     "jurnal": st.rezolvare.pasi if st.rezolvare and a.jurnal else None,
                     "verificari": [{"deschidere": d.index, "eticheta": d.eticheta, "rezultat": d.rezultat}
                                    for d in st.grinda.deschideri]} for st in stari]}
    L = [f"Propune și calculează tot (reguli {sursa}; redistribuiri: "
         f"{', '.join(ra.NUME[p] for p in pasi) or 'niciuna'}): {len(stari)} grinzi, {time.time() - t0:.0f} s"]
    for st in stari:
        L.append(f"  {'OK ' if st.ok else 'NU '} {st.grinda.titlu} / {st.grinda.etaj}: {st.text()}")
        if a.jurnal and st.rezolvare is not None:
            L += [f"        {x}" for x in st.rezolvare.pasi]
    L.append(f"verificate complet: {ok} / {len(stari)}; salvat în {cale}")
    return d, "\n".join(L), 0 if ok == len(stari) else 2


# ---------------------------------------------------------------- redistribuiri alese manual


def _recalculeaza_salveaza(pr: Proiect, grinzi, cale: str) -> None:
    for x in {id(x): x for x in grinzi}.values():
        calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
    _salveaza(pr, cale)


def cmd_manual_arata(a) -> tuple[dict, str]:
    from . import redistribuire as red
    from . import redistribuire_camp as rc
    from . import redistribuire_manuala as rm
    from . import redistribuire_verticala as rv
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    transferuri = {t.cedeaza: t for t in red.aplica(g, *_prag(pr)) if t.manual} if all(
        d.rezultat for d in g.deschideri) else {}
    reazeme = []
    for c, p in red.manuale(g):
        t = transferuri.get(c)
        reazeme.append({"cedeaza": f"D{c[0] + 1}:{c[1]}", "preia": f"D{p[0] + 1}:{p[1]}",
                        "deficit": None if t is None else round(t.deficit, 2), "ok": None if t is None else t.ok,
                        "motiv": None if t is None else t.motiv})
    delte = [{"deschidere": i + 1, "st": rc.factori(d.intrari)[0], "dr": rc.factori(d.intrari)[1],
              "sursa": (rc.citeste(d.intrari) or {}).get("sursa")} for i, d in enumerate(g.deschideri)
             if rc.citeste(d.intrari)]
    seism = [{"deschidere": i + 1, "sens": r.get("sens"), "dk": r.get("dk"), "rol": r.get("rol"), "tip": rv.tip(r),
              "grup": r.get("grup"), "manual": str(r.get("grup", "")).startswith(rm.PREFIX),
              "tinta": f"{r.get('grinda', '')}@{r.get('tinta', '')}"}
             for i, d in enumerate(g.deschideri) for r in rv.inregistrari(d.intrari)]
    L = [f"Redistribuirile grinzii {g.titlu} / {g.etaj}"]
    L.append("  reazem → reazem (ales): " + ("niciuna" if not reazeme else ""))
    for r in reazeme:
        L.append(f"    {r['cedeaza']} → {r['preia']}: " + ("fără deficit (nimic de cedat)" if r["deficit"] is None else
                                                          f"ΔM {r['deficit']:.1f} kNm, {'ok' if r['ok'] else 'NU: ' + str(r['motiv'])}"))
    L.append("  reazem → câmp (δ): " + ("niciuna" if not delte else ""))
    for x in delte:
        L.append(f"    D{x['deschidere']}: st {x['st']:.0%}, dr {x['dr']:.0%} ({x['sursa']})")
    L.append("  din seism (pe verticală / în plan): " + ("niciuna" if not seism else ""))
    for x in seism:
        L.append(f"    D{x['deschidere']} sensul {x['sens']}: {float(x['dk']):+.3f} ({x['rol']}, {x['tip']}"
                 f"{', ales' if x['manual'] else ''}; ținta {x['tinta']})")
    for i, d in enumerate(g.deschideri):
        k = {s: rv.factor(d.intrari, s) for s in ("I", "J")}
        if any(abs(v - 1) > 1e-6 for v in k.values()):
            L.append(f"    D{i + 1}: factorul momentelor din seism I × {k['I']:.3f}, J × {k['J']:.3f}")
    return {"grinda": {"id": g.id, "titlu": g.titlu, "etaj": g.etaj}, "reazem_reazem": reazeme, "delta": delte,
            "seism": seism}, "\n".join(L)


def cmd_manual_reazem(a) -> tuple[dict, str]:
    from . import redistribuire as red
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    c = _fata(g, a.cedeaza)
    if a.sterge:
        if not red.sterge_manual(g, c):
            raise EroareCli(f"D{c[0] + 1}:{c[1]} nu are o redistribuire aleasă spre alt reazem")
        _recalculeaza_salveaza(pr, [g], a.fisier)
        return {"sters": f"D{c[0] + 1}:{c[1]}"}, f"Săgeata D{c[0] + 1} {red.FATA[c[1]]} → … a fost ștearsă."
    if not a.preia:
        raise EroareCli("dă reazemul care preia (ex. D3:dr) sau --sterge")
    p = _fata(g, a.preia)
    if c == p:
        raise EroareCli("reazemul care cedează și cel care preia sunt aceleași")
    if red.fete_comune(g, c, p):
        raise EroareCli("fețele aceluiași reazem interior se redistribuie automat (reazemul comun), nu se aleg")
    red.seteaza_manual(g, c, p)
    calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)
    t = next((t for t in red.aplica(g, *_prag(pr)) if t.manual and t.cedeaza == c), None)
    _salveaza(pr, a.fisier)
    txt = (red.text(g, t) if t is not None else
           f"D{c[0] + 1} {red.FATA[c[1]]} → D{p[0] + 1} {red.FATA[p[1]]}: pusă; acum reazemul nu are deficit "
           "(M_Rd ≥ M_Ed), deci nu cedează nimic.")
    return ({"cedeaza": f"D{c[0] + 1}:{c[1]}", "preia": f"D{p[0] + 1}:{p[1]}",
             "deficit": None if t is None else t.deficit, "ok": None if t is None else t.ok}, txt)


def cmd_manual_delta(a) -> tuple[dict, str]:
    from . import redistribuire_camp as rc
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    i, f = _fata(g, a.reazem)
    reguli, _ = reguli_pentru(a, pr)
    v = a.valoare / 100 if a.valoare > 1 else a.valoare
    lim = rc.limita_fata(g, i, f, reguli)
    if v > lim + 1e-9:
        raise EroareCli(f"δ = {v:.0%} peste limita feței ({lim:.0%}: limita din reguli și reducerea combinată)")
    atinse = rc.seteaza_fata(g, i, f, v, rc.Setari.din_reguli(reguli))
    _recalculeaza_salveaza(pr, [g], a.fisier)
    s = (g.deschideri[i].rezultat or {}).get("sectiuni", {}).get(f, {})
    return ({"deschideri": [j + 1 for j in atinse], "delta": v, "raport": s.get("raport")},
            f"δ = {v:.0%} pe D{i + 1} {f} (deschiderile {', '.join(f'D{j + 1}' for j in atinse)}); "
            f"MRd/MEd = {fmt_raport(s.get('raport'))}")


def cmd_manual_transfer(a) -> tuple[dict, str, int]:
    from . import redistribuire_manuala as rm
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    if a.anuleaza:
        atinse = rm.anuleaza(pr, g)
        _recalculeaza_salveaza(pr, atinse, a.fisier)
        return {"atinse": [f"{x.titlu}@{x.etaj}" for x in atinse]}, \
            f"Transferurile alese cu ținta {g.titlu} / {g.etaj} au fost șterse ({len(atinse)} grinzi).", 0
    if not a.reazem:
        raise EroareCli("dă reazemul care cedează (ex. D1:st) sau --anuleaza")
    j, f = _fata(g, a.reazem)
    sens = "I" if f == "st" else "J"
    reguli, _ = reguli_pentru(a, pr)
    tinta, cand = rm.candidati(pr, g, j, sens, reguli)

    def descrie(c):
        m = c.membru
        return (f"{m.grinda.titlu}@{m.grinda.etaj} D{m.j + 1}:{'st' if m.sens == 'I' else 'dr'} ({c.tip}, "
                f"rezervă {c.rezerva:.0f} kNm)")

    if a.lista or not a.spre:
        L = [f"{g.titlu} / {g.etaj} D{j + 1}:{f} (sensul {sens}): S = {tinta.S:.0f} kNm, factor {tinta.k0:.3f}, "
             f"minim admis {tinta.k_jos:.3f}; poate prelua:"]
        L += [f"  {descrie(c)}" for c in cand]
        return {"tinta": {"S": tinta.S, "k0": tinta.k0, "k_jos": tinta.k_jos},
                "candidati": [descrie(c) for c in cand]}, "\n".join(L), 0
    for sel, fata in a.spre:
        gx = _grinda(pr, sel)
        jx, fx = _fata(gx, fata)
        sx = "I" if fx == "st" else "J"
        c = next((c for c in cand if c.membru.grinda is gx and c.membru.j == jx and c.membru.sens == sx), None)
        if c is None:
            raise EroareCli(f"{gx.titlu}@{gx.etaj} D{jx + 1}:{fx} nu poate prelua de la {g.titlu} / {g.etaj} "
                            f"D{j + 1}:{f} (nu e aliniată / paralelă sau sensul nu corespunde). Candidații: "
                            + "; ".join(descrie(c) for c in cand))
        c.ales = True
    if a.reducere is not None:
        reducere = a.reducere / 100 if a.reducere > 1 else a.reducere
    else:
        reducere = max(min(tinta.k0 - tinta.k_tinta if tinta.deficitar else 0.0, tinta.k0 - tinta.k_jos), 0.0)
        if reducere <= 1e-9:
            raise EroareCli("reazemul nu are deficit: dă reducerea dorită cu --reducere (ex. 0.03)")
    ok, mesaj = rm.distribuie(tinta, cand, reducere)
    atinse = rm.aplica(pr, g, j, sens, tinta, cand)
    _recalculeaza_salveaza(pr, atinse, a.fisier)
    L = [f"Transfer ales: {g.titlu} / {g.etaj} D{j + 1}:{f} factor {tinta.k0:.3f} → {tinta.k:.3f} – {mesaj}"]
    L += [f"  preia {descrie(c)}: factor {c.membru.k0:.3f} → {c.membru.k:.3f}" for c in cand if c.ales]
    L += [f"  {x.titlu} / {x.etaj}: verificare {'ok' if all((d.rezultat or {}).get('ok') for d in x.deschideri) else 'NU'}"
          for x in atinse]
    return ({"ok": ok, "mesaj": mesaj, "factor": tinta.k, "atinse": [f"{x.titlu}@{x.etaj}" for x in atinse]},
            "\n".join(L), 0 if ok else 2)


# ---------------------------------------------------------------- schița armării, ca în program


def _nume_fisier(s: str) -> str:
    import re
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_") or "grinda"


def cmd_schita(a) -> tuple[dict, str]:
    """Schița fiecărei grinzi exact ca în tabul „Schiță interactivă”: armătura, M_Rd / M_Ed, etrierii, redistribuirea
    pe reazemele comune, δ reazem → câmp, „seism × k”, săgețile reazem → reazem, plus – unde există – vederile „Pe
    verticală” și „În plan” cu transferurile din seism."""
    from . import redistribuire as red
    from . import redistribuire_verticala as rv
    pr = _incarca(a.fisier)
    grinzi = _grinzi(pr, a.grinda, a.etaj)
    if not grinzi:
        raise EroareCli("nicio grindă aleasă")
    _qt_aplicatie()
    from .gui.armare_schita import exporta
    from .gui.schita_interactiva import DesenSchita
    from .gui.tema import CULORI
    reguli, _ = reguli_pentru(a, pr)
    c = CULORI[a.tema]
    vederi = set(a.vederi or ["auto"])
    director = Path(a.iesire)
    prag = _prag(pr)
    for x in pr.grinzi:  # transferurile din seism și δ schimbă și vecinii: totul calculat cu datele curente
        if a.recalculeaza or any(d.rezultat is None for d in x.deschideri):
            calculeaza_grinda(x, *prag, reguli=pr.reguli_armare)
    scrise = []
    for g in grinzi:
        transferuri = red.aplica(g, *prag)
        nr = pr.grinzi.index(g) + 1
        baza = director / _nume_fisier(g.etaj or "fara_etaj") / f"{nr:03d}_{_nume_fisier(g.titlu)}"
        baza.parent.mkdir(parents=True, exist_ok=True)
        tipuri = {rv.tip(r) for d in g.deschideri for r in rv.inregistrari(d.intrari)}
        moduri = ["grinda"] if vederi & {"auto", "grinda"} else []
        for m in ("verticala", "plan"):
            if m in vederi or ("auto" in vederi and m in tipuri):
                moduri.append(m)
        desen = DesenSchita(g, pr, reguli, transferuri)
        for m in moduri:
            cale = baza.with_name(baza.name + ("" if m == "grinda" else f"_{m}") + f".{a.format}")
            exporta(desen.scena(m, c), cale, a.latime, c["desen_fundal"])
            scrise.append(str(cale))
        if "deschideri" in vederi:
            for i, d in enumerate(g.deschideri):
                cale = baza.with_name(baza.name + f"_D{d.index}.{a.format}")
                exporta(DesenSchita(g, pr, reguli, transferuri, [i]).scena("grinda", c), cale, a.latime,
                        c["desen_fundal"])
                scrise.append(str(cale))
    return ({"fisiere": scrise, "grinzi": len(grinzi)},
            f"{len(scrise)} schițe pentru {len(grinzi)} grinzi în {director}")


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


def cmd_vertical(a) -> tuple[dict, str, int]:
    from dataclasses import replace

    from . import redistribuire_verticala as rv
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    reguli, _ = reguli_pentru(a, pr)
    if a.anuleaza:
        atinse = rv.anuleaza(pr, g)
        for x in atinse:
            calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
        _salveaza(pr, a.fisier)
        return ({"atinse": [f"{x.titlu}@{x.etaj}" for x in atinse]},
                f"Transferurile cu ținta {g.titlu} / {g.etaj} au fost șterse ({len(atinse)} grinzi recalculate).", 0)
    s = rv.Setari.din_reguli(reguli)
    if not (s.activa or a.permite):
        raise EroareCli("redistribuirea pe verticală e dezactivată în regulile de armare: activeaz-o cu "
                        "`reguli seteaza --proiect P.grinzi redistribuire_verticala=true` sau rulează cu --permite")
    if a.etaje:
        s = replace(s, etaje=a.etaje)
    if a.limita is not None:
        s = replace(s, limita=min(a.limita, rv.LIMITA_MAXIMA))
    if a.cascada is not None:
        s = replace(s, cascada=a.cascada)
    if a.cascada_max:
        s = replace(s, cascada_max=a.cascada_max)
    an = rv.analizeaza(pr, g, reguli, s)
    if a.schita and not simulare_activa():
        from .schite_redistribuire import randuri_analiza, svg_elevatie
        Path(a.schita).write_text(svg_elevatie(randuri_analiza(an), f"Redistribuire pe verticală – {g.titlu} / "
                                                                  f"{g.etaj}"), encoding="utf-8")
    d = {"grinda": {"id": g.id, "titlu": g.titlu, "etaj": g.etaj}, "etaje": s.etaje, "limita": s.limita,
         "cascada": s.cascada, "cascada_max": s.cascada_max,
         "fereastra": an.fereastra, "necesar": an.necesar, "ok": an.ok, "avertizari": an.avertizari,
         "sensuri": [{"deschidere": s.deschidere + 1, "sens": s.sens, "necesar": s.necesar, "ok": s.ok,
                      "motiv": s.motiv, "deficit": s.deficit, "rezerva_actuala": s.rezerva_act,
                      "rezerva_maxima": s.rezerva_max, "fereastra_etaje": s.raza,
                      "membri": [{"etaj": m.etaj, "dz": m.dz, "S": m.S, "k0": m.k0, "k": m.k,
                                  "cap_actuala": m.cap_act, "cap_maxima": m.cap_max, "rearmare": m.rearmare,
                                  "rol": "tinta" if m is s.tinta else "cedeaza" if m in s.cedeaza
                                  else "donator" if m in s.donatori else "fara_rezerva"}
                                 for m in s.membri]}
                     for s in an.sensuri]}
    L = [rv.text(an)]
    if not a.aplica:
        return d, "\n".join(L), 0 if an.ok else 2
    if not an.necesar:
        return d, "\n".join(L + ["Nimic de aplicat."]), 0
    if not an.ok:
        return d, "\n".join(L + ["Nu se aplică: redistribuirea nu acoperă deficitul."]), 2
    rezultate = []
    for x, stare in rv.aplica_si_rearmeaza(pr, an, reguli):
        calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
        rezultate.append({"titlu": x.titlu, "etaj": x.etaj, "status": stare,
                          "ok": all((dd.rezultat or {}).get("ok") for dd in x.deschideri)})
        L.append(f"  {x.titlu} / {x.etaj}: re-armare {stare}, verificare {'ok' if rezultate[-1]['ok'] else 'NU'}")
    _salveaza(pr, a.fisier)
    d["aplicat"] = rezultate
    return d, "\n".join(L), 0 if all(r["ok"] for r in rezultate) else 2


def cmd_plan(a) -> tuple[dict, str, int]:
    from dataclasses import replace

    from . import redistribuire_plan as rp
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    reguli, _ = reguli_pentru(a, pr)
    if a.anuleaza:
        atinse = rp.anuleaza(pr, g)
        for x in atinse:
            calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
        _salveaza(pr, a.fisier)
        return ({"atinse": [f"{x.titlu}@{x.etaj}" for x in atinse]},
                f"Transferurile în plan cu ținta {g.titlu} / {g.etaj} au fost șterse ({len(atinse)} grinzi).", 0)
    s = rp.Setari.din_reguli(reguli)
    if not (s.activa or a.permite):
        raise EroareCli("redistribuirea în plan e dezactivată în regulile de armare: activeaz-o cu "
                        "`reguli seteaza --proiect P.grinzi redistribuire_plan=true` sau rulează cu --permite")
    if a.limita is not None:
        s = replace(s, limita=min(a.limita, 0.30))
    an = rp.analizeaza(pr, g, reguli, s)
    d = {"grinda": {"id": g.id, "titlu": g.titlu, "etaj": g.etaj}, "limita": s.limita, "paralele": an.paralele,
         "necesar": an.necesar, "ok": an.ok, "avertizari": an.avertizari,
         "sensuri": [{"deschidere": x.deschidere + 1, "sens": x.sens, "necesar": x.necesar, "ok": x.ok,
                      "motiv": x.motiv, "deficit": x.deficit, "rezerva_maxima": x.rezerva_max,
                      "membri": [{"grinda": m.etaj, "sens": m.sens, "S": m.S, "k0": m.k0, "k": m.k,
                                  "rol": "tinta" if m is x.tinta else "donator" if m in x.donatori else "fara_rezerva"}
                                 for m in x.membri]} for x in an.sensuri]}
    L = [rp.text(an)]
    if not a.aplica:
        return d, "\n".join(L), 0 if an.ok else 2
    if not an.necesar or not an.ok:
        return d, "\n".join(L + ["Nimic de aplicat." if not an.necesar else "Nu se aplică: nu acoperă deficitul."]), \
            0 if not an.necesar else 2
    rezultate = []
    for x, stare in rp.aplica_si_rearmeaza(pr, an, reguli):
        calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
        ok = all((dd.rezultat or {}).get("ok") for dd in x.deschideri)
        rezultate.append({"titlu": x.titlu, "etaj": x.etaj, "status": stare, "ok": ok})
        L.append(f"  {x.titlu} / {x.etaj}: re-armare {stare}, verificare {'ok' if ok else 'NU'}")
    _salveaza(pr, a.fisier)
    d["aplicat"] = rezultate
    return d, "\n".join(L), 0 if all(r["ok"] for r in rezultate) else 2


def cmd_rezolva(a) -> tuple[dict, str, int]:
    from . import redistribuire_automata as ra
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    reguli, _ = reguli_pentru(a, pr)
    pasi = tuple(p for p in ra.PASI if p not in (a.fara or []))
    rez = ra.rezolva(pr, g, reguli, pasi)
    if rez.ok:
        _salveaza(pr, getattr(a, "iesire", None) or a.fisier)
    d = {"grinda": {"id": g.id, "titlu": g.titlu, "etaj": g.etaj}, "ok": rez.ok, "folosite": rez.folosite,
         "atinse": [f"{x.titlu}@{x.etaj}" for x in rez.atinse], "jurnal": rez.pasi}
    return d, rez.text(), 0 if rez.ok else 2


def cmd_diagrama(a) -> tuple[dict, str]:
    """Schițele redistribuirilor aplicate unei grinzi: elevația verticală și diagrama reazem → câmp, ca SVG."""
    from . import redistribuire_verticala as rv
    from .redistribuire_camp import citeste
    from .schite_redistribuire import randuri_proiect, svg_camp, svg_elevatie
    pr = _incarca(a.fisier)
    g = _grinda(pr, a.grinda)
    baza = Path(a.iesire)
    baza = baza.with_suffix("") if baza.suffix.lower() == ".svg" else baza
    scrise = []
    if any(rv.are_factori(d.intrari) for d in g.deschideri):
        cale = baza.parent / f"{baza.name}_elevatie.svg"
        cale.write_text(svg_elevatie(randuri_proiect(pr, g), f"Redistribuire pe verticală – {g.titlu}"),
                        encoding="utf-8")
        scrise.append(str(cale))
    for d in g.deschideri:
        if citeste(d.intrari):
            cale = baza.parent / f"{baza.name}_D{d.index}_camp.svg"
            cale.write_text(svg_camp(d.intrari, f"Redistribuire reazem → câmp – {g.titlu} D{d.index} · {d.eticheta}"),
                            encoding="utf-8")
            scrise.append(str(cale))
    return {"fisiere": scrise}, ("\n".join(scrise) if scrise else
                                 f"{g.titlu} / {g.etaj} nu are redistribuiri aplicate (verticală sau în câmp).")


def cmd_redistribuire(a) -> tuple[dict, str]:
    from .studiu_redistribuire import studiu

    date = _citeste_json(a.fisier, "utf-8-sig")
    try:
        rezultat = studiu(date, a.procent)
    except ValueError as exc:  # mesajele studiului sunt în română
        raise EroareCli(f"Diagrame de studiu invalide: {exc}") from exc
    except KeyError as exc:
        raise EroareCli(f"Diagrame de studiu invalide: lipsește cheia {exc}") from exc
    except (TypeError, IndexError, AttributeError) as exc:
        raise EroareCli("Diagrame de studiu invalide: structura nu e cea așteptată (un obiect cu „cazuri”, fiecare "
                        "cu „deschideri”, fiecare cu „id”, „nod_I”, „nod_J” și „statii” {x, M, V})") from exc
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
            for cheie in ("redistribuire_camp", "redistribuire_reazeme", "redistribuire_verticala"):
                d.intrari.pop(cheie, None)
            diagrame = [x[faza] for c in rezultat["cazuri"] for x in c["deschideri"] if str(x["id"]) == str(d.index)]
            for zona, randuri in (("I", [r[0] for r in diagrame]),
                                  ("camp", [x for r in diagrame for x in r[1:-1]]), ("J", [r[-1] for r in diagrame])):
                ef = d.intrari["eforturi"][zona]
                ef["M_max"] = max(0.0, max(x["M"] for x in randuri))
                ef["M_min"] = min(0.0, min(x["M"] for x in randuri))
        verificari[faza] = calculeaza_grinda(grinda, redistribuire=False)
    return verificari


def cmd_raport(a) -> tuple[dict, str]:
    import tempfile
    pr = _incarca(a.fisier)
    if a.pachet and (a.grinda or a.etaj):
        raise EroareCli("Alege grinzile, etajele sau --pachet.")
    grinzi = _grinzi_din_pachet(pr, a.pachet) if a.pachet else _grinzi(pr, a.grinda, a.etaj)
    if not grinzi:
        raise EroareCli("Proiectul nu are grinzi.")
    for g in grinzi:
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)  # raportul folosește rezultatele (și schițele lor)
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
        setate[k] = v
    reguli = r.ca_dict()
    Reguli.din_dict(reguli)
    if pr is not None:
        pr.reguli_armare = reguli
        _salveaza(pr, a.proiect)
        unde = a.proiect
    else:
        if simulare_activa():
            Reguli.din_dict(reguli)
            _SIMULARE.get().append({"fisier": a.fisier, "reguli": setate})
        else:
            r.salveaza(a.fisier)
        unde = a.fisier
    return {"fisier": unde, "setate": setate}, f"{len(setate)} reguli setate în {unde}"


# ---------------------------------------------------------------- ETABS


def _sap():
    from .etabs.conexiune import ataseaza
    return ataseaza()


def _sursa_etabs(a, pr: Proiect | None = None):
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
    return ataseaza(a.pid) if a.pid is not None else _sap()


def _setari(a, pr: Proiect | None = None):
    from .eforturi_reazem import NOD
    from .etabs.citire import lista_combinatii
    from .etabs.furnizor import SetariEtabs
    seism = lista_combinatii(a.seism if a.seism is not None else pr.combinatie_seismica if pr else "")
    grav = lista_combinatii(a.grav if a.grav is not None else pr.combinatie_gravitationala if pr else "")
    if not seism or len(grav) != 1:
        raise EroareCli("Alege combinația ETABS pentru --seism (sau o listă „A; B”) și o singură combinație pentru "
                        "--grav, sau folosește selecția salvată în proiect. Vezi `etabs model --json`.")
    reazem = getattr(a, "moment_reazem", None) or (pr.eforturi_reazem if pr else None) or NOD
    return SetariEtabs("; ".join(seism), grav[0], camp_maxim=a.camp == "maxim", eforturi_reazem=reazem)


def _combinatii_schimbate(pr: Proiect, setari) -> bool:
    from .etabs.citire import lista_combinatii
    return (set(lista_combinatii(pr.combinatie_seismica)) !=
            set(lista_combinatii(setari.combinatie_seismica))
            or pr.combinatie_gravitationala.strip() != setari.combinatie_gravitationala)


def _model_lanturi(sap, a, pr: Proiect | None = None):
    from .etabs.lanturi import citeste_model_lanturi, toleranta
    doar_stalpi_pereti = bool(getattr(a, "doar_stalpi_pereti", False)
                             or (pr and pr.continuitate_doar_stalpi_pereti))
    ml = citeste_model_lanturi(sap, toleranta(doar_stalpi_pereti=doar_stalpi_pereti))
    ign = a.ignorate if getattr(a, "ignorate", None) is not None else (pr.ignorate if pr else None)
    if ign is not None:
        ml.ignorate = [x for x in ign if x]
    perete = getattr(a, "perete_max", None)
    if perete is None and pr is not None:
        perete = pr.perete_max
    if perete is not None:
        limita = _float(perete, "perete-max")
        if limita < 0:
            raise EroareCli("perete-max trebuie să fie ≥ 0 m")
        ml.schimba_perete_max(limita)
    return ml


def _lant_dict(ml, lant, din_regula: bool = False) -> dict:
    from dataclasses import asdict
    from .etabs.lanturi import deschideri_de_calcul, descriere_reazem
    calc = deschideri_de_calcul(ml, lant)
    return {"id": lant.id, "titlu": ml.titlu(lant), "etaj": lant.story, "etichete": ml.etichete(lant),
            "ignorate": [ml.eticheta(m.frame) for m in lant.members if ml.ignorata(m.frame)],
            "lungime": round(lant.length, 3), "fortat": lant.forced, "din_regula": din_regula,
            "deschideri": [{"index": s.index, "L": round(s.length, 3), "L0": round(s.clear_length, 3),
                            "consola": s.cantilever,
                            "bare": [ml.eticheta(b) for b in s.members]} for s in calc],
            "reazeme": [descriere_reazem(s) for s in lant.supports],
            "reazeme_detalii": [asdict(s) for s in lant.supports], "avertizari": list(lant.warnings)}


def cmd_etabs_model(a) -> tuple[dict, str]:
    from .etabs import citire
    from .etabs.furnizor import citeste_model
    sap = _sursa_etabs(a)
    m = citeste_model(sap)
    d = {"fisier": m.fisier, "etaje": m.etaje, "combinatii": m.combinatii, "infasuratori": m.infasuratori,
         "seismice": m.seismice}
    if a.json:
        d["detalii_combinatii"] = citire.detalii_combinatii(sap, m.combinatii)
    return d, (f"Model: {m.fisier}\n  etaje: {', '.join(m.etaje)}\n  înfășurători: {', '.join(m.infasuratori) or '—'}"
               f"\n  combinații seismice (pentru --seism \"A; B; …\", înfășurătoare în program): "
               f"{m.lista_seismica or '—'}"
               f"\n  combinații: {', '.join(m.combinatii)}")


def cmd_etabs_grinda(a) -> tuple[dict, str] | int:
    from dataclasses import asdict

    from .etabs.furnizor import citeste_grinda
    setari = _setari(a)
    d = citeste_grinda(_sursa_etabs(a), a.eticheta, a.etaj, setari)
    if a.json:
        return _json_sigur({**asdict(d), "L_ax": d.L, "L_liber": d.L_liber}), ""
    from .etabs.__main__ import afiseaza
    return {}, afiseaza(d)


def cmd_etabs_lanturi(a) -> tuple[dict, str]:
    from .etabs.lanturi import lanturi_etaj
    pr = _incarca(a.proiect) if a.proiect else None
    ml = _model_lanturi(_sursa_etabs(a, pr), a, pr)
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
    ml = _model_lanturi(_sursa_etabs(a, pr), a, pr)
    _qt_aplicatie()
    from .gui.schita import exporta_schita
    lanturi, _ = lanturi_etaj(ml, a.etaj, pr.reguli if pr else ())
    lant = _lant_ales(ml, a.etaj, a.lant, a.fortat) if a.lant else None
    cale = exporta_schita(ml, a.etaj, a.iesire, lanturi, lant=lant, latime=a.latime)
    return {"fisier": str(cale), "lanturi": len(lanturi)}, f"Schița etajului {a.etaj}: {cale}"


def cmd_etabs_importa(a) -> tuple[dict, str]:
    from .etabs.eforturi import CititorEforturi
    from .etabs.lanturi import grinda_din_lant, lanturi_etaj
    from .etabs.furnizor import citeste_model
    from .proiect import inlocuieste_grinzi, suprapuneri_lant
    pr = _incarca(a.fisier)
    setari = _setari(a, pr)
    if any(g.sursa == "etabs" for g in pr.grinzi):
        if setari.eforturi_reazem != pr.eforturi_reazem:
            raise EroareCli("Proiectul are altă alegere pentru momentul pe reazem. Schimb-o întâi cu "
                            "`proiect reazeme`.")
        if _combinatii_schimbate(pr, setari):
            raise EroareCli("Combinațiile diferă de cele ale grinzilor importate. Folosește `etabs reciteste` pe "
                            "întregul proiect înainte de a importa alte grinzi.")
        if a.perete_max is not None and a.perete_max != pr.perete_max:
            raise EroareCli("Pentru o altă limită a peretelui traversat, creează un proiect nou și importă toate "
                            "grinzile cu noua limită.")
        if a.doar_stalpi_pereti and not pr.continuitate_doar_stalpi_pereti:
            raise EroareCli("Pentru schimbarea regulii de continuitate, importă într-un proiect nou.")
    sap = _sursa_etabs(a, pr)
    ml = _model_lanturi(sap, a, pr)
    if a.toate:
        etaje = ml.etaje_cu_grinzi() if a.etaj.lower() == "toate" else [a.etaj]
        lanturi = [lant for etaj in etaje for lant in lanturi_etaj(ml, etaj, pr.reguli)[0]]
        if not lanturi:
            raise EroareCli(f"Selecția {a.etaj} nu conține lanțuri de grinzi.")
    elif a.etichete:
        lanturi = [_lant_ales(ml, a.etaj, a.etichete, a.fortat)]
    else:
        raise EroareCli("dă etichetele grinzilor (ex. B28 B48) sau --toate")
    adaugate, sarite, inlocuite, atinse, de_citit = [], [], [], {}, []
    existente = {(g.lant_id, g.etaj) for g in pr.grinzi}
    for lant in lanturi:
        if (lant.id, lant.story) in existente and not a.dubluri:
            sarite.append(ml.titlu(lant))
            continue
        vechi, conflicte = ([], []) if a.dubluri else suprapuneri_lant(pr, lant.id, lant.story)
        if conflicte:
            sarite.append(f"{ml.titlu(lant)} ({'; '.join(m for _, m in conflicte)})")
            continue
        de_citit.append((lant, vechi))
    with CititorEforturi(sap) as cititor:  # selecțiile ETABS se fac o singură dată, nu la fiecare grindă
        citite = [(lant, grinda_din_lant(sap, ml, lant, setari, None, cititor), vechi) for lant, vechi in de_citit]
    for lant, g, vechi in citite:
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)
        if vechi:
            text, alte = inlocuieste_grinzi(pr, vechi, g)
            inlocuite.append({"id": g.id, "titlu": g.titlu, "etaj": g.etaj, "inlocuite": [x.titlu for x in vechi],
                              "text": text})
            atinse.update({x.id: x for x in alte})
        else:
            pr.grinzi.append(g)
        adaugate.append({"nr": pr.grinzi.index(g) + 1, "id": g.id, "titlu": g.titlu, "etaj": g.etaj,
                         "deschideri": len(g.deschideri), "avertizari": g.avertizari})
        if a.regula and len(lant.members) > 1:
            reale = [e for e in ml.etichete(lant) if not ml.ignorata(ml.bara(e, lant.story) or "")]
            if reale not in pr.reguli:
                pr.reguli.append(reale)
    for x in atinse.values():
        calculeaza_grinda(x, *_prag(pr), reguli=pr.reguli_armare)
    if adaugate:
        model = citeste_model(sap)
        pr.model_etabs = pr.model_etabs or model.fisier
        pr.etaje = list(model.etaje)
        pr.combinatie_seismica, pr.combinatie_gravitationala = setari.combinatie_seismica, setari.combinatie_gravitationala
        pr.eforturi_reazem = setari.eforturi_reazem
        pr.perete_max = ml.toleranta.wall_max_cross
        pr.continuitate_doar_stalpi_pereti = ml.toleranta.columns_and_short_walls_only
        _salveaza(pr, a.fisier)
    L = [f"{len(adaugate)} grinzi adăugate în {a.fisier}"]
    L += [f"  {x['nr']}. {x['titlu']} / {x['etaj']}: {x['deschideri']} deschideri" +
          "".join(f"\n      ! {w}" for w in x["avertizari"]) for x in adaugate]
    for x in inlocuite:
        L.append(f"  ! {x['text']}")
    if sarite:
        L.append(f"  deja în proiect (sărite; --dubluri le adaugă): {', '.join(sarite)}")
    return {"adaugate": adaugate, "sarite": sarite, "inlocuite": inlocuite}, "\n".join(L)


def cmd_etabs_reciteste(a) -> tuple[dict, str]:
    from .etabs.eforturi import CititorEforturi
    from .etabs.lanturi import reciteste_grinda
    from .redistribuire_automata import anuleaza_pentru
    pr = _incarca(a.fisier)
    setari = _setari(a, pr)
    grinzi = [g for g in _grinzi(pr, a.grinda) if g.sursa == "etabs"]
    if not grinzi:
        raise EroareCli("Selecția nu conține grinzi ETABS de recitit.")
    combinatii_noi = _combinatii_schimbate(pr, setari)
    mod_nou = a.doar_stalpi_pereti and not pr.continuitate_doar_stalpi_pereti
    prag_nou = a.perete_max is not None and a.perete_max != pr.perete_max
    reazem_nou = setari.eforturi_reazem != pr.eforturi_reazem
    if (combinatii_noi or prag_nou or mod_nou or reazem_nou) and {g.id for g in grinzi} != {g.id for g in pr.grinzi if g.sursa == "etabs"}:
        raise EroareCli("La schimbarea combinațiilor, a pragului de traversare sau a momentului pe reazem, recitește toate grinzile ETABS, "
                        "fără selecție de grinzi.")
    sap = _sursa_etabs(a, pr)
    ml = _model_lanturi(sap, a, pr)
    schimbate = []
    chei = ("eforturi", "statii", "V_calcul", "b", "h", "L", "dc", "diagrama_V_G")

    def semnatura(g):
        return [(tuple(d.intrari.get(k) for k in chei), d.lumina(), d.separata_de_precedenta)
                for d in g.deschideri]

    with CititorEforturi(sap) as cititor:
        for g in grinzi:
            inainte = semnatura(g)
            reciteste_grinda(sap, ml, g, setari, cititor)
            if combinatii_noi or inainte != semnatura(g):
                schimbate.append(g)
    anulate = anuleaza_pentru(pr, schimbate)
    pr.combinatie_seismica, pr.eforturi_reazem = setari.combinatie_seismica, setari.eforturi_reazem
    pr.combinatie_gravitationala = setari.combinatie_gravitationala
    if prag_nou:
        pr.perete_max = ml.toleranta.wall_max_cross
    if mod_nou:
        pr.continuitate_doar_stalpi_pereti = True
    for g in {g.id: g for g in [*grinzi, *anulate]}.values():
        calculeaza_grinda(g, *_prag(pr), reguli=pr.reguli_armare)
    _salveaza(pr, a.fisier)
    out = [{"id": g.id, "titlu": g.titlu, "etaj": g.etaj,
            "ok": all((d.rezultat or {}).get("ok") for d in g.deschideri)} for g in grinzi]
    return {"recitite": out, "redistribuiri_anulate": [g.id for g in anulate]}, (
        f"{len(out)} grinzi recitite din ETABS și recalculate. Redistribuiri șterse pe {len(anulate)} grinzi."
    )


# ---------------------------------------------------------------- argparse

# comenzile care scriu proiectul (și primesc --simulare); testul le compară cu cele care apelează _salveaza
SIMULABILE = ("cmd_proiect_reazeme", "cmd_proiect_nou", "cmd_proiect_pachet", "cmd_proiect_antet", "cmd_proiect_importa",
              "cmd_proiect_exporta", "cmd_grinda_nou", "cmd_grinda_seteaza", "cmd_grinda_sterge", "cmd_calcul",
              "cmd_propune", "cmd_armeaza", "cmd_manual_reazem", "cmd_manual_delta", "cmd_manual_transfer",
              "cmd_vertical", "cmd_plan", "cmd_rezolva", "cmd_reguli_seteaza", "cmd_etabs_importa",
              "cmd_etabs_reciteste")


def _simulare(x: argparse.ArgumentParser, functie) -> None:
    if functie.__name__ in SIMULABILE:
        x.add_argument("--simulare", action="store_true",
                       help="nu scrie nimic; arată ce s-ar schimba în proiect (grinzi, armare, etrieri, verdict)")


def _text_simulare(scrieri: list) -> str:
    from .diferente import text_diferente
    if not scrieri:
        return "SIMULARE – comanda nu ar fi scris nimic."
    L = []
    for x in scrieri:
        if "reguli" in x:
            L.append(f"SIMULARE – nu s-a scris {x['fisier']}; s-ar seta {len(x['reguli'])} reguli.")
            continue
        unde = x["fisier"] + ("" if x["exista"] else " (fișier nou" + (f", comparat cu {x['comparat_cu']})"
                                                                         if x["comparat_cu"] else ")"))
        L.append(f"SIMULARE – nu s-a scris nimic. Ce s-ar schimba în {unde}:")
        L += ["  " + t for t in text_diferente(x).splitlines()]
    return "\n".join(L)



def parser() -> argparse.ArgumentParser:
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--json", action="store_true", help="rezultatul ca JSON pe stdout")
    p = ParserCli(prog="python -m beam_calculator", description=__doc__.splitlines()[0],
                  formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(__doc__.splitlines()[4:]))
    sub = p.add_subparsers(dest="comanda", required=True, metavar="comanda")

    def cmd(parinte, nume, functie, ajutor):
        x = parinte.add_parser(nume, parents=[comun], help=ajutor, description=ajutor)
        x.set_defaults(functie=functie)
        _simulare(x, functie)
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
    x = cmd(s, "avertizari", cmd_proiect_avertizari, "toate avertizările (blocante, atenționări, informative), "
            "ca panoul din interfață; cod 2 dacă există blocante")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate (sau cele de pe --etaj)")
    x.add_argument("--etaj", nargs="+", help="doar grinzile de pe aceste etaje")
    x.add_argument("--gravitate", help="doar: blocant / atentie / info")
    x = cmd(s, "pachet", cmd_proiect_pachet, "creează un pachet din grinzile nivelurilor selectate")
    x.add_argument("fisier")
    x.add_argument("nume")
    x.add_argument("niveluri", nargs="+")
    x.add_argument("--inlocuieste", action="store_true")
    x.add_argument("-o", "--iesire")
    x = cmd(s, "antet", cmd_proiect_antet, "datele lucrării pentru raport: arată sau setează cheie=valoare "
                                           "(lucrare, amplasament, beneficiar, proiectant, nr_proiect, faza, "
                                           "sef_proiect, proiectat, verificat, data; valoare goală = șterge)")
    x.add_argument("fisier")
    x.add_argument("valori", nargs="*", metavar="cheie=valoare")
    x = cmd(s, "reazeme", cmd_proiect_reazeme, "de unde se iau M și V_G pe reazeme: din nod, de la fața reazemului sau "
                                               "maximul lor; fără alegere, o arată")
    x.add_argument("fisier")
    x.add_argument("alegere", nargs="?", choices=("nod", "fata", "maxim"))
    x = cmd(s, "importa", cmd_proiect_importa, "copiază grinzi din alt proiect (cu id-uri noi; rezultatele "
                                               "se recalculează cu `calculeaza`)")
    x.add_argument("fisier", help="proiectul în care se importă")
    x.add_argument("sursa", help="proiectul din care se copiază")
    x.add_argument("grinzi", nargs="*", help="grinzile sursei (număr, id, titlu, titlu@etaj); implicit toate")
    x.add_argument("--dubluri", choices=("redenumeste", "sari", "inlocuieste"), default="redenumeste",
                   help="grinzile care există deja (același lanț + etaj sau titlu + etaj); implicit redenumește")
    x = cmd(s, "exporta", cmd_proiect_exporta, "salvează grinzi într-un proiect nou, cu aceleași setări")
    x.add_argument("fisier")
    x.add_argument("grinzi", nargs="*", help="implicit toate")
    x.add_argument("-o", "--iesire", required=True, help="proiectul nou (*.grinzi)")
    x.add_argument("--suprascrie", action="store_true")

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
                    help="materiale: beton fyk fyd gamma_Rd c_inf c_sup e forta_taietoare (capete|maxima); titlu etaj familie armare_continua; "
                         "b h L L0 dc eticheta jos st dr etrieri etrieri.I etrieri.camp etrieri.J zona.I zona.J "
                        "I.M_max I.M_min I.V_G camp.M_max J.M_min …")
    x.add_argument("--deschidere", help="deschiderile la care se aplică (implicit toate)")
    x = cmd(s, "sterge", cmd_grinda_sterge, "scoate grinda din proiect")
    x.add_argument("fisier")
    x.add_argument("grinda")

    # calcul
    x = cmd(sub, "calcul", cmd_calcul, "verifică grinzile cu armarea din proiect")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate")
    x.add_argument("--etaj", nargs="+", help="doar grinzile de pe aceste etaje (ex. --etaj E3 E11)")
    mod_calcul = x.add_mutually_exclusive_group()
    mod_calcul.add_argument("--salveaza", action="store_true", help="scrie rezultatele în proiect")
    mod_calcul.add_argument("--fara-redistribuiri", action="store_true",
                           help="verifică armarea existentă pe eforturile brute, fără a scrie în proiect")

    # propune
    x = cmd(sub, "propune", cmd_propune, "propunerea automată a armării")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="?")
    x.add_argument("--toate", action="store_true", help="toate grinzile, cu o singură salvare")
    x.add_argument("--pachet", help="grinzile unui pachet")
    x.add_argument("--strict", action="store_true", help="refuză soluțiile care mai necesită detaliere")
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

    # propune și calculează tot
    x = cmd(sub, "armeaza", cmd_armeaza, "propune și verifică armarea fără redistribuiri, cu opțiune explicită "
                                         "pentru redistribuiri automate; salvează proiectul")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate (sau cele de pe --etaj)")
    x.add_argument("--etaj", nargs="+", help="doar grinzile de pe aceste etaje")
    x.add_argument("--reguli", help="fișier de reguli (implicit: regulile proiectului sau cele implicite)")
    x.add_argument("--fara", nargs="*", choices=["camp", "plan", "verticala"], help="redistribuirile care nu se încearcă")
    mod_armare = x.add_mutually_exclusive_group()
    mod_armare.add_argument("--cu-redistribuiri", action="store_true", help="activează și redistribuirile automate")
    mod_armare.add_argument("--fara-redistribuiri", action="store_true", help="folosește eforturile brute (implicit)")
    x.add_argument("--de-la-zero", action="store_true",
                   help="șterge întâi redistribuirile grinzilor alese (δ, reazem → reazem, transferurile din seism "
                        "în care sunt implicate)")
    x.add_argument("--jurnal", action="store_true", help="și jurnalul redistribuirilor pe grinzi")
    x.add_argument("--progres", action="store_true", help="progresul pe stderr")
    x.add_argument("-o", "--iesire", help="salvează proiectul în alt fișier")

    # redistribuiri alese manual
    s = grupa("manual", "redistribuirile alese (ca săgețile trase în „Schiță interactivă”)")
    x = cmd(s, "arata", cmd_manual_arata, "redistribuirile unei grinzi: reazem → reazem, δ reazem → câmp, din seism")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x = cmd(s, "reazem", cmd_manual_reazem, "reazemul CEDEAZA își trece deficitul la reazemul PREIA al aceleiași "
                                            "grinzi (prag MRd/MEd ≥ 0.9, surplusul celui care preia); salvează")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x.add_argument("cedeaza", help="ex. D1:st")
    x.add_argument("preia", nargs="?", help="ex. D3:dr")
    x.add_argument("--sterge", action="store_true", help="șterge săgeata reazemului CEDEAZA")
    x = cmd(s, "delta", cmd_manual_delta, "δ reazem → câmp ales pe un reazem (0 = elimină); salvează")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x.add_argument("reazem", help="ex. D1:dr")
    x.add_argument("valoare", type=float, help="δ: fracțiune (0.08) sau procente (8)")
    x.add_argument("--reguli", help="fișier de reguli (limitele)")
    x = cmd(s, "transfer", cmd_manual_transfer, "transferul ales al momentului din seism de la un reazem la reazemele "
                                                "altor grinzi (aliniate pe verticală sau paralele în plan); fără --spre "
                                                "arată candidații")
    x.add_argument("fisier")
    x.add_argument("grinda", help="grinda care cedează, ex. B77@E5")
    x.add_argument("reazem", nargs="?", help="reazemul care cedează, ex. D1:st")
    x.add_argument("--spre", nargs=2, action="append", metavar=("GRINDA", "REAZEM"),
                   help="o grindă care preia și reazemul ei (repetabil), ex. --spre B77@E6 D1:st")
    x.add_argument("--reducere", type=float, help="cât cedează (fracțiune sau %%; implicit cât e nevoie)")
    x.add_argument("--lista", action="store_true", help="doar candidații")
    x.add_argument("--anuleaza", action="store_true", help="șterge transferurile alese cu ținta GRINDA")
    x.add_argument("--reguli", help="fișier de reguli (limitele)")

    # schița armării
    x = cmd(sub, "schita", cmd_schita, "schița armării ca în program (tabul „Schiță interactivă”), cu toate "
                                       "redistribuirile; un fișier pe grindă (și vederile pe verticală / în plan)")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate (sau cele de pe --etaj)")
    x.add_argument("--etaj", nargs="+", help="doar grinzile de pe aceste etaje")
    x.add_argument("-o", "--iesire", required=True, help="directorul (subdirectoare pe etaje)")
    x.add_argument("--format", choices=["png", "svg", "pdf"], default="png")
    x.add_argument("--vederi", nargs="+", choices=["auto", "grinda", "verticala", "plan", "deschideri"],
                   help="implicit auto: grinda + pe verticală / în plan unde are transferuri din seism")
    x.add_argument("--tema", choices=["deschisa", "inchisa"], default="deschisa")
    x.add_argument("--latime", type=int, default=2400, help="lățimea imaginii PNG [px]")
    x.add_argument("--reguli", help="fișier de reguli")
    x.add_argument("--recalculeaza", action="store_true", help="recalculează toate grinzile înainte")

    # redistribuire pe verticală
    x = cmd(sub, "vertical", cmd_vertical, "redistribuirea pe verticală a momentelor din seism (grinzile aliniate "
                                           "de pe etajele vecine; NP 007/2025, 4.1.6)")
    x.add_argument("fisier")
    x.add_argument("grinda", help="grinda țintă (care nu se poate arma), ex. B37@E3")
    x.add_argument("--etaje", type=int, help="câte etaje în jos și în sus (implicit din reguli: 2)")
    x.add_argument("--limita", type=float, help="modificarea maximă (fracțiune, ex. 0.2; implicit din reguli: 0.10)")
    x.add_argument("--permite", action="store_true",
                   help="rulează chiar dacă opțiunea e dezactivată în reguli (doar pentru această comandă)")
    x.add_argument("--aplica", action="store_true",
                   help="scrie transferurile, re-armează grinzile atinse, recalculează și salvează")
    x.add_argument("--anuleaza", action="store_true", help="șterge transferurile grinzii țintă și salvează")
    x.add_argument("--cascada", dest="cascada", action="store_true", default=None,
                   help="vecinii deficitari cedează și ei, fereastra se lărgește (implicit din reguli: da)")
    x.add_argument("--fara-cascada", dest="cascada", action="store_false")
    x.add_argument("--cascada-max", type=int, help="fereastra maximă a cascadei, în etaje (implicit din reguli: 6)")
    x.add_argument("--schita", help="scrie elevația redistribuirii analizate (SVG)")

    # redistribuire în plan
    x = cmd(sub, "plan", cmd_plan, "redistribuirea în plan a momentelor din seism (grinzile paralele de pe etaj)")
    x.add_argument("fisier")
    x.add_argument("grinda", help="grinda țintă, ex. B37@E3")
    x.add_argument("--limita", type=float, help="modificarea maximă (fracțiune; implicit din reguli: 0.05)")
    x.add_argument("--permite", action="store_true", help="rulează chiar dacă opțiunea e dezactivată în reguli")
    x.add_argument("--aplica", action="store_true",
                   help="scrie transferurile, re-armează grinzile atinse, recalculează și salvează")
    x.add_argument("--anuleaza", action="store_true", help="șterge transferurile în plan ale țintei și salvează")

    # toate redistribuirile, în ordine
    x = cmd(sub, "rezolva", cmd_rezolva, "redistribuirile în ordine pentru o grindă care nu se poate arma: reazemele "
                                         "grinzii, reazem → câmp, în plan, pe verticală (combinate)")
    x.add_argument("fisier")
    x.add_argument("grinda", help="grinda țintă, ex. B37@E3")
    x.add_argument("--fara", nargs="*", choices=["camp", "plan", "verticala"], help="pașii care nu se încearcă")
    x.add_argument("-o", "--iesire", help="salvează proiectul în alt fișier")

    # diagrama
    x = cmd(sub, "diagrama", cmd_diagrama, "schițele redistribuirilor aplicate unei grinzi (SVG): elevația pe "
                                           "verticală și diagrama reazem → câmp")
    x.add_argument("fisier")
    x.add_argument("grinda")
    x.add_argument("-o", "--iesire", required=True, help="prefixul fișierelor (ex. schite/B37)")

    # raport
    x = cmd(sub, "raport", cmd_raport, "raportul de calcul (HTML sau PDF)")
    x.add_argument("fisier")
    x.add_argument("grinda", nargs="*", help="implicit toate")
    x.add_argument("-o", "--iesire", required=True, help="raport.html sau raport.pdf")
    x.add_argument("--etaj", nargs="+", help="doar grinzile de pe aceste etaje")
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
    combinatii.add_argument("--seism", help="combinația etalon pentru M, de regulă o înfășurătoare ETABS, sau o listă „A; B”")
    combinatii.add_argument("--grav", help="o combinație gravitațională (ori selecția proiectului)")
    combinatii.add_argument("--moment-reazem", choices=("nod", "fata", "maxim"),
                            help="secțiunea din care se iau eforturile pe reazem (implicit alegerea proiectului)")
    combinatii.add_argument("--camp", choices=("maxim", "mijloc"), default="maxim", help="stația de calcul în câmp")
    geom = argparse.ArgumentParser(add_help=False)
    geom.add_argument("--ignorate", nargs="*", help="șabloanele barelor ignorate (implicit ale proiectului / dummy*)")
    geom.add_argument("--perete-max", type=float,
                      help="lungimea maximă [m] parcursă peste perete cu armare continuă (implicit 3.0)")
    geom.add_argument("--doar-stalpi-pereti", action="store_true",
                      help="continuitate doar peste stâlpi sau pereți strict sub lungimea dată cu --perete-max")

    def cmd_e(nume, functie, ajutor, *parinti):
        x = s.add_parser(nume, parents=[comun, *parinti], help=ajutor, description=ajutor)
        x.set_defaults(functie=functie)
        _simulare(x, functie)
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
    x.add_argument("etaj")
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
    argv = list(sys.argv[1:] if argv is None else argv)
    json_cerut = "--json" in argv[:argv.index("--")] if "--" in argv else "--json" in argv
    from .date_intrare import DateInvalide
    from .etabs.conexiune import EtabsError
    jeton = None
    try:
        a = parser().parse_args(argv)
        if getattr(a, "simulare", False):
            jeton = _SIMULARE.set([{"sursa": getattr(a, "fisier", None) or getattr(a, "proiect", None)}])
        rez = a.functie(a)
    except (EroareCli, EtabsError, DateInvalide, OSError) as e:
        mesaj = "; ".join(e.erori) if isinstance(e, DateInvalide) else str(e)
        if json_cerut:
            print(json.dumps({"eroare": mesaj}, ensure_ascii=False))
        else:
            print(f"EROARE: {mesaj}", file=sys.stderr)
        return 1
    finally:
        scrieri = _SIMULARE.get()
        if jeton is not None:
            _SIMULARE.reset(jeton)
    d, text, *cod = rez
    if scrieri is not None:
        scrieri = [x for x in scrieri if "sursa" not in x]
        d = {**d, "simulare": scrieri} if isinstance(d, dict) else {"rezultat": d, "simulare": scrieri}
        text = ((text + "\n\n") if text else "") + _text_simulare(scrieri)
    if a.json:
        print(json.dumps(_json_sigur(d), ensure_ascii=False, indent=1, default=str, allow_nan=False))
    elif text:
        print(text)
    return cod[0] if cod else 0


if __name__ == "__main__":
    sys.exit(main())
