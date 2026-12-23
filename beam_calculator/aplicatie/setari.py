"""Setările programului, declarate într-un singur loc și păstrate într-un fișier JSON.

Interfața construiește ecranul de setări din `SCHEMA`: o setare nouă înseamnă un rând aici, fără cod de interfață.
Regulile de armare au schema lor (`propunere.reguli.Reguli`) și se salvează în proiect sau ca implicite.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..eforturi_reazem import IMPLICIT
from . import module
from .erori import EroareAplicatie

FORMAT = "beam_calculator.setari_aplicatie"
VERSIUNE = 1
MAX_RECENTE = 8


@dataclass(frozen=True)
class Setare:
    cheie: str
    tip: str  # comutator | numar | text | alegere | culoare | lista
    implicit: object
    eticheta: str
    sectiune: str
    ajutor: str = ""
    variante: tuple[tuple[str, str], ...] = ()  # (valoare, etichetă) pentru „alegere”
    minim: float | None = None
    maxim: float | None = None
    pas: float | None = None
    modul: str | None = None  # setarea apare numai când modulul e activ
    proiect: str | None = None  # câmpul din `Proiect` care o păstrează: se aplică și proiectului deschis

    def verifica(self, v):
        """Valoarea acceptată (convertită) sau EroareAplicatie."""
        bun = {"comutator": isinstance(v, bool), "text": isinstance(v, str),
               "numar": isinstance(v, (int, float)) and not isinstance(v, bool),
               "alegere": v in [x for x, _ in self.variante],
               "culoare": isinstance(v, str) and len(v) == 7 and v[0] == "#"
               and all(c in "0123456789abcdefABCDEF" for c in v[1:]),
               "lista": isinstance(v, list) and all(isinstance(x, str) for x in v)}[self.tip]
        if bun and self.tip == "numar":
            bun = (self.minim is None or v >= self.minim) and (self.maxim is None or v <= self.maxim)
        if not bun:
            raise EroareAplicatie(f"„{self.eticheta}”: valoarea nu este validă.", "setare_invalida", cheie=self.cheie)
        return v


A, E, C, D = "Aspect", "ETABS", "Calcul", "Desene"
SCHEMA: tuple[Setare, ...] = (
    Setare("aspect.tema", "alegere", "inchisa", "Tema", A, variante=(("inchisa", "Închisă"), ("deschisa", "Deschisă"),
                                                                     ("sistem", "Ca Windows"))),
    Setare("aspect.animatii", "alegere", "complete", "Animații", A, "„Reduse” păstrează doar tranzițiile scurte.",
           (("complete", "Complete"), ("reduse", "Reduse"), ("fara", "Fără"))),
    Setare("aspect.densitate", "alegere", "normala", "Densitate", A, variante=(("aerisita", "Aerisită"),
                                                                               ("normala", "Normală"),
                                                                               ("compacta", "Compactă"))),
    Setare("aspect.loc_fereastra", "comutator", True, "Ține minte locul ferestrei", A,
           "Fereastra se deschide unde ai închis-o, cu aceeași mărime."),
    Setare("desen.color", "comutator", True, "Culoare în desene", D, "Oprit: totul în tonuri de gri."),
    Setare("desen.culoare_armare", "culoare", "#f09595", "Culoarea armăturii longitudinale", D),
    Setare("desen.culoare_etrieri", "culoare", "#85b7eb", "Culoarea etrierilor", D),
    Setare("desen.etrieri", "comutator", True, "Etrierii pe schiță", D),
    Setare("desen.rapoarte", "comutator", True, "MRd / MEd pe schiță", D),
    Setare("desen.cote", "comutator", True, "Cotele pe schiță", D),
    Setare("desen.sectiuni", "comutator", True, "Secțiunile transversale", D),
    Setare("etabs.moment_reazem", "alegere", IMPLICIT, "Momentul pe reazem", E,
           "De unde se iau M și V_G la capete. Se aplică și grinzilor din proiectul deschis, fără recitire.",
           (("nod", "Din nod"), ("fata", "De la față"), ("maxim", "Maxim")), proiect="eforturi_reazem"),
    Setare("etabs.pastreaza_model", "comutator", True, "Păstrează geometria citită", E,
           "Modelul se recitește numai dacă s-a schimbat în ETABS."),
    Setare("etabs.combinatii_lipsa", "comutator", True, "Verifică înfășurătoarea aleasă", E,
           "Avertizează când din înfășurătoare lipsesc combinații seismice ale modelului."),
    Setare("etabs.ductilitate_secundare", "alegere", "intreaba", "Bare „Secondary” sau fără clasă", E,
           "Clasa de ductilitate folosită când ETABS nu dă una.",
           (("intreaba", "Întreabă la import"), ("DCH", "DCH"), ("DCM", "DCM"))),
    Setare("etabs.ignorate", "lista", ["dummy*"], "Bare ignorate", E, "Șabloane pentru secțiune sau etichetă."),
    Setare("etabs.perete_max", "numar", 3.0, "Peretele traversat maxim [m]", E, minim=0, maxim=20, pas=0.1),
    Setare("calcul.automat", "comutator", True, "Calcul automat", C, "Recalculează după fiecare modificare."),
    Setare("calcul.procese", "numar", 0, "Procese pentru propunere", C, "0 = automat, după procesor.", minim=0,
           maxim=32, pas=1),
)
DUPA_CHEIE = {x.cheie: x for x in SCHEMA}


def director_date() -> Path:
    """Folderul setărilor; `GRINZI_DATE` îl schimbă (teste, dezvoltare)."""
    if ales := os.environ.get("GRINZI_DATE"):
        return Path(ales)
    return Path(os.environ.get("APPDATA") or Path.home()) / "Grinzi"


@dataclass
class _Date:
    valori: dict = field(default_factory=dict)
    module: dict = field(default_factory=lambda: module.profil(module.COMPLET))
    recente: list = field(default_factory=list)
    implicite: dict = field(default_factory=dict)  # „materiale”, „reguli”, „antet”, „combinatii”, „reguli_lant”


class Setari:
    def __init__(self, cale: str | Path | None = None):
        self.cale = Path(cale) if cale else director_date() / "setari.json"
        self._lacat = threading.RLock()
        self._date = self._citeste()
        self.la_schimbare: Callable[[], None] = lambda: None

    def _citeste(self) -> _Date:
        """Un fișier lipsă sau stricat înseamnă valorile implicite; ce e valid se păstrează."""
        d = _Date()
        try:
            brut = json.loads(self.cale.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return d
        if not isinstance(brut, dict) or brut.get("format") != FORMAT:
            return d

        def sectiune(cheie: str, tip: type):
            x = brut.get(cheie)
            return x if isinstance(x, tip) else tip()
        for k, v in sectiune("valori", dict).items():
            if k in DUPA_CHEIE:
                try:
                    d.valori[k] = DUPA_CHEIE[k].verifica(v)
                except EroareAplicatie:
                    pass
        d.module.update({k: bool(v) for k, v in sectiune("module", dict).items() if k in module.DUPA_CHEIE})
        d.recente = [str(x) for x in sectiune("recente", list)][:MAX_RECENTE]
        d.implicite = sectiune("implicite", dict)
        return d

    def _scrie(self) -> None:
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"format": FORMAT, "versiune": VERSIUNE, **asdict(self._date)}, ensure_ascii=False, indent=1)
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.cale.parent, suffix=".tmp", delete=False) as f:
            f.write(text)
        Path(f.name).replace(self.cale)
        self.la_schimbare()

    def __getitem__(self, cheie: str):
        return self._date.valori.get(cheie, DUPA_CHEIE[cheie].implicit)

    def valori(self) -> dict:
        return {s.cheie: self[s.cheie] for s in SCHEMA}

    def seteaza(self, cheie: str, valoare) -> None:
        if cheie not in DUPA_CHEIE:
            raise EroareAplicatie(f"Setarea „{cheie}” nu există.", "setare_necunoscuta")
        with self._lacat:
            self._date.valori[cheie] = DUPA_CHEIE[cheie].verifica(valoare)
            self._scrie()

    def reseteaza(self) -> None:
        """Valorile și modulele revin la implicite; proiectele recente rămân."""
        with self._lacat:
            self._date = _Date(recente=self._date.recente)
            self._scrie()

    # ------------------------------------------------------------ module

    def modul_activ(self, cheie: str) -> bool:
        return bool(self._date.module.get(cheie, True))

    def module(self) -> dict[str, bool]:
        return {m.cheie: self.modul_activ(m.cheie) for m in module.CATALOG}

    def seteaza_modul(self, cheie: str, activ: bool) -> None:
        if cheie not in module.DUPA_CHEIE:
            raise EroareAplicatie(f"Modulul „{cheie}” nu există.", "modul_necunoscut")
        with self._lacat:
            self._date.module = module.cu_dependente(self.module(), cheie, activ)
            self._scrie()

    def aplica_profil(self, nume: str) -> None:
        if nume not in (module.SIMPLU, module.COMPLET):
            raise EroareAplicatie(f"Profilul „{nume}” nu există.", "profil_necunoscut")
        with self._lacat:
            self._date.module = module.profil(nume)
            self._scrie()

    # ------------------------------------------------------------ recente și implicite

    def recente(self) -> list[str]:
        return list(self._date.recente)

    def adauga_recent(self, cale: str | Path) -> None:
        cale = str(Path(cale))
        with self._lacat:
            self._date.recente = [cale, *self._fara(cale)][:MAX_RECENTE]
            self._scrie()

    def scoate_recent(self, cale: str) -> None:
        with self._lacat:
            self._date.recente = self._fara(cale)
            self._scrie()

    def _fara(self, cale: str) -> list[str]:
        """Proiectele recente fără fișierul dat, scris cu „/” sau „\\”, cu litere mari sau mici."""
        return [x for x in self._date.recente if os.path.normcase(x) != os.path.normcase(cale)]

    def implicit(self, cheie: str, altfel=None):
        return self._date.implicite.get(cheie, altfel)

    def seteaza_implicit(self, cheie: str, valoare) -> None:
        with self._lacat:
            self._date.implicite[cheie] = valoare
            self._scrie()
