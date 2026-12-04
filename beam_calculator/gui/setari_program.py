"""Setările programului (QSettings): export / import într-un fișier JSON, resetare, proiecte recente.

Ce se păstrează între sesiuni (vezi docs/interfata.md): tema, combinațiile ETABS, peretele traversat maxim,
barele ignorate, regulile de lanț (pe fișierul modelului), materialele implicite, regulile de armare implicite,
datele implicite pentru raport, directorul și lista proiectelor recente, geometria ferestrei.
"""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

from PySide6.QtCore import QSettings

FORMAT = "beam_calculator.setari"
VERSIUNE = 1

# cheile exportate: cheie → (tip, descriere); "json" = valoare salvată ca text JSON în QSettings
CHEI = {
    "interfata/tema": ("text", "tema interfeței"),
    "etabs/seism": ("text", "combinația seismică"),
    "etabs/grav": ("text", "combinația gravitațională"),
    "lant/perete_max": ("numar", "peretele traversat maxim"),
    "lant/ignorate": ("json", "barele ignorate"),
    "materiale/implicite": ("json", "materialele implicite"),
    "propunere/reguli": ("json", "regulile de armare implicite"),
    "raport/antet": ("json", "datele implicite pentru raport"),
}
PREFIXE = {"reguli_lanturi/": ("json", "regulile de lanț ale modelelor")}
# nu se exportă: geometria ferestrei, directorul și proiectele recente (țin de calculator)
LOCALE = ("fereastra/geometrie", "proiect/director", "proiect/recente")
MAX_RECENTE = 8


def _tip(cheie: str) -> str | None:
    if cheie in CHEI:
        return CHEI[cheie][0]
    for p, (tip, _) in PREFIXE.items():
        if cheie.startswith(p):
            return tip
    return None


def ca_dict(setari: QSettings) -> dict:
    out = {}
    for cheie in setari.allKeys():
        tip = _tip(cheie)
        if tip is None:
            continue
        v = setari.value(cheie)
        if tip == "json":
            try:
                v = json.loads(str(v))
            except (TypeError, ValueError):
                continue
        elif tip == "numar":
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
        else:
            v = str(v)
        out[cheie] = v
    return out


def exporta(setari: QSettings, cale: str | Path) -> Path:
    cale = Path(cale)
    date = {"format": FORMAT, "versiune": VERSIUNE, "exportat": _dt.datetime.now().isoformat(timespec="seconds"),
            "setari": ca_dict(setari)}
    cale.write_text(json.dumps(date, ensure_ascii=False, indent=1), encoding="utf-8")
    return cale


def valideaza(cheie: str, v) -> str | None:
    """Mesajul de eroare pentru o valoare greșită, sau None."""
    if cheie == "propunere/reguli":
        from ..propunere import Reguli
        try:
            Reguli.din_dict(v)
        except (TypeError, ValueError, KeyError) as e:
            return f"regulile de armare nu sunt valide ({e})"
        return None if isinstance(v, dict) else "regulile de armare trebuie să fie un obiect"
    if cheie in ("materiale/implicite", "raport/antet") and not isinstance(v, dict):
        return f"{cheie}: trebuie să fie un obiect"
    if cheie == "lant/ignorate" and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
        return "barele ignorate: listă de șabloane"
    if cheie == "materiale/implicite" and "beton" in v:
        from ..materiale import Beton
        try:
            Beton.din_clasa(v["beton"])
        except ValueError as e:
            return str(e)
    if cheie.startswith("reguli_lanturi/") and not isinstance(v, list):
        return f"{cheie}: listă de reguli"
    if cheie == "interfata/tema":
        from .tema import MODURI
        if v not in MODURI:
            return f"tema „{v}” nu există"
    return None


def importa(setari: QSettings, cale: str | Path) -> tuple[list[str], list[str]]:
    """Scrie în QSettings setările din fișier. Întoarce (cheile importate, problemele: chei sărite).
    Ridică ValueError dacă fișierul nu e un export de setări."""
    try:
        d = json.loads(Path(cale).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"Fișierul nu poate fi citit: {e}") from e
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ValueError("Fișierul nu conține setări ale programului.")
    if int(d.get("versiune", 0)) > VERSIUNE:
        raise ValueError(f"Setările au versiunea {d['versiune']}; programul citește până la {VERSIUNE}.")
    importate, sarite = [], []
    for cheie, v in (d.get("setari") or {}).items():
        tip = _tip(cheie)
        if tip is None:
            sarite.append(f"{cheie}: cheie necunoscută")
            continue
        eroare = valideaza(cheie, v)
        if eroare:
            sarite.append(eroare)
            continue
        setari.setValue(cheie, json.dumps(v, ensure_ascii=False) if tip == "json" else v)
        importate.append(cheie)
    setari.sync()
    return importate, sarite


def reseteaza(setari: QSettings, pastreaza_locale: bool = True) -> None:
    for cheie in setari.allKeys():
        if pastreaza_locale and cheie in LOCALE:
            continue
        setari.remove(cheie)
    setari.sync()


# ---------------------------------------------------------------- proiecte recente


def recente(setari: QSettings) -> list[str]:
    try:
        v = json.loads(str(setari.value("proiect/recente", "[]") or "[]"))
        return [str(x) for x in v if isinstance(x, str)]
    except (TypeError, ValueError):
        return []


def adauga_recent(setari: QSettings, cale: str | Path) -> None:
    c = str(Path(cale).resolve())
    lista = [c] + [x for x in recente(setari) if Path(x) != Path(c)]
    setari.setValue("proiect/recente", json.dumps(lista[:MAX_RECENTE], ensure_ascii=False))


def scoate_recent(setari: QSettings, cale: str | Path) -> None:
    setari.setValue("proiect/recente", json.dumps([x for x in recente(setari) if Path(x) != Path(cale)],
                                                  ensure_ascii=False))
