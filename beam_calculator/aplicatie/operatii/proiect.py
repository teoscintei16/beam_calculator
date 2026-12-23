"""Fișierul proiectului: nou, deschidere, salvare."""

from __future__ import annotations

from pathlib import Path

from ...calcul_grinda import reverifica
from ...proiect import EXTENSIE, Proiect
from ..dialoguri import PROIECT
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune
from .comune import StareProiect, stare_proiect


def _director(s: Sesiune) -> str:
    recente = s.setari.recente()
    return str(s.cale.parent if s.cale else Path(recente[0]).parent if recente else "")


@operatie("proiect.nou")
def nou(s: Sesiune) -> StareProiect:
    """Închide proiectul curent și începe unul gol, cu setările implicite."""
    p = Proiect(ignorate=list(s.setari["etabs.ignorate"]), perete_max=float(s.setari["etabs.perete_max"]),
                eforturi_reazem=s.setari["etabs.moment_reazem"],
                reguli_armare=dict(s.setari.implicit("reguli") or {}), antet=dict(s.setari.implicit("antet") or {}))
    s.inlocuieste_proiectul(p, None)
    return stare_proiect(s)


@operatie("proiect.deschide")
def deschide(s: Sesiune, cale: str | None = None) -> StareProiect | None:
    """Deschide un proiect; fără `cale` arată dialogul. `null` = utilizatorul a renunțat.

    Rezultatele salvate se refac cu verificările de acum (sub 0,1 s la un etaj): starea arătată nu depinde de
    versiunea cu care a fost salvat fișierul."""
    cale = cale or s.dialoguri.deschide(PROIECT, _director(s))
    if not cale:
        return None
    try:
        p = Proiect.incarca(cale)
    except (OSError, ValueError) as e:
        copie = Path(str(cale) + ".bak")
        sfat = f" Versiunea anterioară este în „{copie.name}”." if copie.exists() else ""
        raise EroareAplicatie(f"Proiectul nu a putut fi citit: {e}.{sfat}", "proiect_necitit", cale=str(cale)) from e
    s.inlocuieste_proiectul(p, cale, reverifica(p))
    s.setari.adauga_recent(cale)
    return stare_proiect(s)


@operatie("proiect.salveaza")
def salveaza(s: Sesiune, ca_nou: bool = False, cale: str | None = None) -> str | None:
    """Salvează; întoarce numele fișierului, sau `null` dacă utilizatorul a renunțat."""
    tinta = cale or (None if ca_nou or s.cale is None else str(s.cale))
    if tinta is None:
        nume = s.cale.name if s.cale else (Path(s.proiect.model_etabs).stem or "Proiect") + EXTENSIE
        tinta = s.dialoguri.salveaza(PROIECT, nume, _director(s))
        if not tinta:
            return None
    try:
        with s.lacat:
            scris = s.proiect.salveaza(tinta)
            s.marcheaza_salvat(scris)
    except (OSError, ValueError) as e:
        raise EroareAplicatie(f"Proiectul nu a putut fi salvat: {e}", "salvare", cale=str(tinta)) from e
    s.setari.adauga_recent(scris)
    return scris.name
