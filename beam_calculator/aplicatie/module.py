"""Catalogul modulelor pe care utilizatorul le poate porni sau opri.

Un modul oprit dispare din interfață și operațiile lui sunt refuzate. Verificările din normativ nu sunt module:
nu se pot opri. Dacă proiectul conține deja date ale unui modul oprit, `date_in_proiect` le găsește, ca interfața
să anunțe în loc să le ascundă.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

SIMPLU, COMPLET = "simplu", "complet"


@dataclass(frozen=True)
class Modul:
    cheie: str
    nume: str
    descriere: str
    grup: str
    in_simplu: bool = False  # activ și în profilul „Simplu”
    depinde: tuple[str, ...] = ()
    date_in_proiect: Callable[[object], bool] | None = None


def _are(cheie: str, tip: str = "") -> Callable[[object], bool]:
    def test(proiect) -> bool:
        for g in proiect.grinzi:
            for d in g.deschideri:
                v = d.intrari.get(cheie)
                if v and (not tip or any(str(x.get("tip", "")) == tip for x in v if isinstance(x, dict))):
                    return True
        return False
    return test


CATALOG: tuple[Modul, ...] = (
    Modul("propunere", "Propunerea de armare", "Motorul care alege barele și etrierii", "Calcul", True),
    Modul("propunere_tot", "Propunere pe tot proiectul", "Armează și verifică toate grinzile odată", "Calcul", True,
          ("propunere",)),
    Modul("redistribuire_camp", "Redistribuire reazem → câmp", "Reduce momentul de pe reazem și crește câmpul",
          "Redistribuiri", False, (), _are("redistribuire_camp")),
    Modul("redistribuire_reazeme", "Redistribuire între reazeme", "Săgeți între reazemele aceleiași grinzi",
          "Redistribuiri", False, (), _are("redistribuire_reazeme")),
    Modul("redistribuire_plan", "Redistribuire în plan", "Între grinzile paralele de pe etaj", "Redistribuiri", False,
          (), _are("redistribuire_verticala", "plan")),
    Modul("redistribuire_verticala", "Redistribuire pe verticală", "Între etajele vecine, ±2 etaje", "Redistribuiri",
          False, (), _are("redistribuire_verticala", "verticala")),
    Modul("avertizari", "Lista de avertizări", "Toate avertizările proiectului, pe gravitate", "Lucru", True),
    Modul("previzualizare", "Previzualizare înainte de suprascriere", "Arată ce se schimbă înainte de aplicare",
          "Lucru", True),
    Modul("diagrame", "Diagramele de eforturi", "Momentele și forța tăietoare de-a lungul grinzii, lângă capacitate",
          "Rezultate"),
    Modul("raport", "Raportul de calcul", "Pașii 1–14 cu formule, PDF sau HTML", "Rezultate", True),
    Modul("comparare", "Import din alt proiect", "Copiază grinzi între proiecte", "Rezultate"),
    Modul("chestionar", "Chestionarul de preferințe", "Învață preferințele tale de armare", "Extra"),
    Modul("mcp", "Asistent AI (MCP)", "Serverul prin care un asistent AI folosește programul", "Extra"),
)
DUPA_CHEIE = {m.cheie: m for m in CATALOG}


def profil(nume: str) -> dict[str, bool]:
    """Starea modulelor în profilul „simplu” sau „complet”."""
    return {m.cheie: nume == COMPLET or m.in_simplu for m in CATALOG}


def nume_profil(stare: dict[str, bool]) -> str:
    for nume in (SIMPLU, COMPLET):
        if stare == profil(nume):
            return nume
    return "personalizat"


def cu_dependente(stare: dict[str, bool], cheie: str, activ: bool) -> dict[str, bool]:
    """Pornirea unui modul pornește și ce îi trebuie; oprirea oprește și ce depinde de el."""
    if cheie not in DUPA_CHEIE:
        raise KeyError(cheie)
    nou = {**stare, cheie: activ}
    schimbat = True
    while schimbat:
        schimbat = False
        for m in CATALOG:
            for d in m.depinde:
                if nou.get(m.cheie) and not nou.get(d):
                    nou[d if activ else m.cheie] = activ
                    schimbat = True
    return nou
