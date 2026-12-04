"""Redistribuirea momentelor negative pe un reazem comun a două deschideri.

Pe un reazem interior cu armătura de sus comună (aceleași bare trec peste reazem), fața cu MRd / MEd sub 1 poate
ceda deficitul feței vecine, dacă:

- raportul ei e cel puțin pragul (`Reguli.raport_minim_redistribuire`, implicit 0.9);
- fața vecină are surplus suficient: ΔM = MEd,c − MRd,c ≤ MRd,p − MEd,p.

După redistribuire fața care cedează ajunge la 1.00, iar cea care preia rămâne cu (MRd,p − ΔM) / MEd,p –
suprarezistența finală a reazemului. Exemplu (momente egale pe fețe): 0.95 și 1.35 → 1.00 și ≈ 1.30.

Se aplică doar momentelor de pe reazeme (niciodată câmpului) și doar reazemelor comune; ρmin, etrierii și
celelalte verificări rămân pe fiecare față. Modulul nu depinde de interfață: îl folosesc calculul din tabul grinzii,
schița, raportul, CLI-ul și verificarea propunerii.
"""

from __future__ import annotations

from dataclasses import dataclass

from .proiect import GrindaProiect, configuratie

PRAG_IMPLICIT = 0.9
TOLERANTA_LATIME = 1.0  # mm: la lățimi diferite reazemul nu mai e comun (armătura nu se continuă)


@dataclass(frozen=True)
class Transfer:
    """Redistribuirea pe reazemul dintre deschiderile `reazem - 1` și `reazem` (indici 0, 1, …)."""

    reazem: int
    cedeaza: tuple[int, str]  # (deschiderea, fața) cu MRd < MEd
    preia: tuple[int, str]
    M_Ed_c: float
    M_Rd_c: float
    M_Ed_p: float
    M_Rd_p: float
    prag: float

    @property
    def deficit(self) -> float:  # kNm
        return self.M_Ed_c - self.M_Rd_c

    @property
    def surplus(self) -> float:  # kNm, înainte de redistribuire
        return self.M_Rd_p - self.M_Ed_p

    @property
    def raport_cedeaza(self) -> float:
        return self.M_Rd_c / self.M_Ed_c

    @property
    def raport_preia(self) -> float:
        return self.M_Rd_p / self.M_Ed_p

    @property
    def raport_preia_final(self) -> float:
        return (self.M_Rd_p - self.deficit) / self.M_Ed_p

    @property
    def ok(self) -> bool:
        return self.raport_cedeaza >= self.prag - 1e-9 and self.surplus >= self.deficit - 1e-9

    @property
    def motiv(self) -> str:
        if self.raport_cedeaza < self.prag - 1e-9:
            return f"MRd/MEd = {self.raport_cedeaza:.3f} sub pragul de redistribuire {self.prag:g}"
        if self.surplus < self.deficit - 1e-9:
            return (f"surplusul feței vecine ({self.surplus:.1f} kNm) nu acoperă deficitul ({self.deficit:.1f} kNm)")
        return ""


def reazem_comun(g: GrindaProiect, i: int) -> bool:
    """Reazemul dintre deschiderile i - 1 și i are armătura de sus comună (aceleași bare)."""
    if not (1 <= i < len(g.deschideri)) or not g.armare_continua:
        return False
    a, b = g.deschideri[i - 1].intrari, g.deschideri[i].intrari
    try:
        if abs(float(a["b"]) - float(b["b"])) > TOLERANTA_LATIME:
            return False
        return configuratie(a, "dr") == configuratie(b, "st")
    except (KeyError, TypeError, ValueError, IndexError):
        return False


def momente_rezultat(rez: dict | None) -> dict | None:
    """{fața: (M_Ed, M_Rd)} din rezumatul unui calcul (`DeschidereProiect.rezultat`)."""
    if not rez:
        return None
    try:
        return {k: (float(s["M_Ed"]), float(s["M_Rd"])) for k, s in rez["sectiuni"].items()}
    except (KeyError, TypeError, ValueError):
        return None


def momente_calcul(r) -> dict | None:
    """{fața: (M_Ed, M_Rd)} dintr-un `RezultatGrinda` (sau None)."""
    return None if r is None else {k: (s.M_Ed, s.M_Rd) for k, s in r.sectiuni.items()}


def analizeaza(g: GrindaProiect, momente: list[dict | None], prag: float = PRAG_IMPLICIT) -> list[Transfer]:
    """Transferurile posibile (și cele care nu se justifică, cu `ok` = False) pe reazemele comune ale grinzii."""
    out = []
    for i in range(1, len(g.deschideri)):
        if not reazem_comun(g, i) or momente[i - 1] is None or momente[i] is None:
            continue
        a, b = (i - 1, "dr"), (i, "st")
        (Ea, Ra), (Eb, Rb) = momente[i - 1]["dr"], momente[i]["st"]
        if Ea <= 0 or Eb <= 0:
            continue
        sub_a, sub_b = Ra < Ea, Rb < Eb
        if sub_a == sub_b:  # ambele trec, sau ambele au deficit: nu e nimic de redistribuit
            continue
        c, p = (a, b) if sub_a else (b, a)
        (Ec, Rc), (Ep, Rp) = ((Ea, Ra), (Eb, Rb)) if sub_a else ((Eb, Rb), (Ea, Ra))
        out.append(Transfer(i, c, p, Ec, Rc, Ep, Rp, prag))
    return out


def _ok_sectiune(s: dict) -> bool:
    try:
        return float(s["M_Rd"]) >= float(s["M_Ed"]) and float(s["rho"]) >= float(s["rho_min"])
    except (KeyError, TypeError, ValueError):
        return bool(s.get("ok"))


def _ok_deschidere(rez: dict) -> bool:
    return (all(s.get("ok") for s in rez["sectiuni"].values()) and bool(rez.get("ok_completare", True))
            and bool(rez.get("ok_etrieri", True)) and bool(rez.get("ok_inclinate", True)))


def eticheta(g: GrindaProiect, i: int) -> str:
    return f"D{g.deschideri[i].index}"


def aplica(g: GrindaProiect, prag: float = PRAG_IMPLICIT, activ: bool = True) -> list[Transfer]:
    """Marchează redistribuirea în rezumatele calculelor (`rezultat`) și refă starea „ok” a deschiderilor.
    Idempotent: marcajele vechi se șterg întâi (o deschidere recalculată sau invalidată schimbă și vecina)."""
    for d in g.deschideri:
        if not d.rezultat or "sectiuni" not in d.rezultat:
            continue
        for s in d.rezultat["sectiuni"].values():
            s.pop("redistribuire", None)
            s["ok"] = _ok_sectiune(s)
        d.rezultat["ok"] = _ok_deschidere(d.rezultat)
    if not activ:
        return []
    transferuri = analizeaza(g, [momente_rezultat(d.rezultat) for d in g.deschideri], prag)
    for t in transferuri:
        (ic, fc), (ip, fp) = t.cedeaza, t.preia
        sc, sp = g.deschideri[ic].rezultat["sectiuni"][fc], g.deschideri[ip].rezultat["sectiuni"][fp]
        sc["redistribuire"] = {"rol": "cedeaza", "cu": eticheta(g, ip), "deficit": t.deficit, "ok": t.ok,
                               "raport_final": 1.0 if t.ok else t.raport_cedeaza, "motiv": t.motiv}
        sp["redistribuire"] = {"rol": "preia", "cu": eticheta(g, ic), "deficit": t.deficit, "ok": t.ok,
                               "raport_final": t.raport_preia_final if t.ok else t.raport_preia, "motiv": t.motiv}
        if t.ok:
            sc["ok"] = float(sc["rho"]) >= float(sc["rho_min"])  # momentul e acoperit; ρmin rămâne
            g.deschideri[ic].rezultat["ok"] = _ok_deschidere(g.deschideri[ic].rezultat)
    return transferuri


def text(g: GrindaProiect, t: Transfer) -> str:
    """Descrierea unui transfer, pentru mesaje, CLI și raport."""
    (ic, fc), (ip, fp) = t.cedeaza, t.preia
    fata = {"st": "stânga", "dr": "dreapta"}
    c, p = f"{eticheta(g, ic)} ({fata[fc]})", f"{eticheta(g, ip)} ({fata[fp]})"
    if not t.ok:
        return (f"Reazemul {eticheta(g, t.reazem - 1)}–{eticheta(g, t.reazem)}: {c} are MRd/MEd = "
                f"{t.raport_cedeaza:.2f} și nu se poate redistribui: {t.motiv}.")
    return (f"Reazemul {eticheta(g, t.reazem - 1)}–{eticheta(g, t.reazem)}: {c} MRd/MEd = {t.raport_cedeaza:.2f} "
            f"cedează ΔM = {t.deficit:.1f} kNm către {p} ({t.raport_preia:.2f} → {t.raport_preia_final:.2f}).")


def prag_din_reguli(reguli_dict: dict | None) -> tuple[float, bool]:
    """(pragul, activ) din regulile de armare ale proiectului (dict gol = implicite)."""
    from .propunere import Reguli
    try:
        r = Reguli.din_dict(reguli_dict or {})
    except (TypeError, ValueError):
        r = Reguli()
    return float(r.raport_minim_redistribuire), bool(r.redistribuire_reazem_comun)
