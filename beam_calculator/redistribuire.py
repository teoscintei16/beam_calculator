"""Redistribuirea momentelor negative pe un reazem comun a două deschideri.

Pe un reazem interior cu armătura de sus comună (aceleași bare trec peste reazem), fața cu MRd / MEd sub 1 poate
ceda deficitul feței vecine, dacă:

- raportul ei e cel puțin pragul (`Reguli.raport_minim_redistribuire`, implicit 0.9);
- fața vecină are surplus suficient: ΔM = MEd,c − MRd,c ≤ MRd,p − MEd,p.

După redistribuire fața care cedează ajunge la 1.00, iar cea care preia rămâne cu (MRd,p − ΔM) / MEd,p –
suprarezistența finală a reazemului. Exemplu (momente egale pe fețe): 0.95 și 1.35 → 1.00 și ≈ 1.30.

Se aplică doar momentelor de pe reazeme (niciodată câmpului); ρmin, etrierii și celelalte verificări rămân pe
fiecare față.

**Între două reazeme oarecare ale grinzii** (ales de utilizator: săgeata reazem → reazem din schița interactivă,
`intrari["redistribuire_reazeme"]` al deschiderii care cedează = [{"fata": "dr", "spre": [k, "st"]}, …]): aceleași
condiții – fața care cedează are MRd / MEd ≥ prag, iar surplusul feței care preia (după ce a preluat de pe reazemul
comun sau din alte săgeți) acoperă deficitul. Deficitul e cel din ultimul calcul, deci săgeata rămâne valabilă după
modificarea armării. Se aplică indiferent de opțiunea reazemului comun. Modulul nu depinde de interfață: îl folosesc calculul din tabul grinzii,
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
    manual: bool = False  # ales între două reazeme oarecare (nu reazemul comun)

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
            return (f"surplusul feței care preia ({self.surplus:.1f} kNm) nu acoperă deficitul "
                    f"({self.deficit:.1f} kNm)")
        return ""


def reazem_comun(g: GrindaProiect, i: int) -> bool:
    """Reazemul dintre deschiderile i - 1 și i are armătura de sus comună (aceleași bare)."""
    if not (1 <= i < len(g.deschideri)) or not g.armare_continua:
        return False
    if g.deschideri[i].separata_de_precedenta or g.deschideri[i].rand1_comun_cu_precedenta:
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


CHEIE_MANUAL = "redistribuire_reazeme"
FETE = ("st", "dr")


def acelasi_grup(g: GrindaProiect, i: int, j: int) -> bool:
    st, dr = sorted((i, j))
    return not any(d.separata_de_precedenta for d in g.deschideri[st + 1:dr + 1])


def manuale(g: GrindaProiect) -> list[tuple[tuple[int, str], tuple[int, str]]]:
    """Săgețile reazem → reazem alese: [((deschiderea, fața) care cedează, (deschiderea, fața) care preia)]."""
    out = []
    for i, d in enumerate(g.deschideri):
        v = d.intrari.get(CHEIE_MANUAL)
        for x in v if isinstance(v, list) else []:
            try:
                f, (k, fk) = str(x["fata"]), x["spre"]
                k = int(k)
            except (KeyError, TypeError, ValueError):
                continue
            if (f in FETE and fk in FETE and 0 <= k < len(g.deschideri)
                    and (i, f) != (k, fk) and acelasi_grup(g, i, k)):
                out.append(((i, f), (k, str(fk))))
    return out


def fete_comune(g: GrindaProiect, a: tuple[int, str], b: tuple[int, str]) -> bool:
    """a și b sunt cele două fețe ale aceluiași reazem interior (redistribuirea lor e automată)."""
    (i, f), (k, fk) = sorted([a, b])
    return k == i + 1 and f == "dr" and fk == "st" and acelasi_grup(g, i, k)


def seteaza_manual(g: GrindaProiect, cedeaza: tuple[int, str], preia: tuple[int, str]) -> None:
    """Adaugă săgeata cedeaza → preia (înlocuiește o săgeată a aceleiași fețe; o fața cedează spre un singur reazem)."""
    if not acelasi_grup(g, cedeaza[0], preia[0]):
        raise ValueError("Reazemele sunt în grupuri separate ale lanțului.")
    sterge_manual(g, cedeaza)
    i, f = cedeaza
    x = g.deschideri[i].intrari
    x[CHEIE_MANUAL] = (x.get(CHEIE_MANUAL) or []) + [{"fata": f, "spre": [preia[0], preia[1]]}]


def sterge_manual(g: GrindaProiect, cedeaza: tuple[int, str]) -> bool:
    i, f = cedeaza
    x = g.deschideri[i].intrari
    v = [r for r in (x.get(CHEIE_MANUAL) or []) if not (isinstance(r, dict) and r.get("fata") == f)]
    schimbat = len(v) != len(x.get(CHEIE_MANUAL) or [])
    x[CHEIE_MANUAL] = v or None
    return schimbat


def analizeaza(g: GrindaProiect, momente: list[dict | None], prag: float = PRAG_IMPLICIT,
               comun: bool = True) -> list[Transfer]:
    """Transferurile posibile (și cele care nu se justifică, cu `ok` = False): pe reazemele comune ale grinzii
    (`comun`), apoi săgețile reazem → reazem alese (`manual`)."""
    out = _comune(g, momente, prag) if comun else []
    ocupate = {t.cedeaza for t in out} | {t.preia for t in out if not t.ok}
    preluat: dict[tuple[int, str], float] = {}
    for t in out:
        if t.ok:
            preluat[t.preia] = preluat.get(t.preia, 0.0) + t.deficit
    for c, p in manuale(g):
        if c in ocupate or fete_comune(g, c, p) or momente[c[0]] is None or momente[p[0]] is None:
            continue
        (Ec, Rc), (Ep, Rp) = momente[c[0]][c[1]], momente[p[0]][p[1]]
        if Ec <= 0 or Ep <= 0 or Rc >= Ec:  # nimic de cedat
            continue
        t = Transfer(-1, c, p, Ec, Rc, Ep, Rp - preluat.get(p, 0.0), prag, manual=True)
        if t.ok:
            preluat[p] = preluat.get(p, 0.0) + t.deficit
        ocupate.add(c)
        out.append(t)
    return out


def _comune(g: GrindaProiect, momente: list[dict | None], prag: float) -> list[Transfer]:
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
            and bool(rez.get("ok_etrieri", True)) and bool(rez.get("ok_inclinate", True))
            and bool(rez.get("ok_ductilitate", True)))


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
    transferuri = analizeaza(g, [momente_rezultat(d.rezultat) for d in g.deschideri], prag, comun=activ)
    for t in transferuri:
        (ic, fc), (ip, fp) = t.cedeaza, t.preia
        sc, sp = g.deschideri[ic].rezultat["sectiuni"][fc], g.deschideri[ip].rezultat["sectiuni"][fp]
        cu_c = eticheta(g, ip) + (f" {FATA[fp]}" if t.manual else "")
        cu_p = eticheta(g, ic) + (f" {FATA[fc]}" if t.manual else "")
        sc["redistribuire"] = {"rol": "cedeaza", "cu": cu_c, "deficit": t.deficit, "ok": t.ok,
                               "raport_final": 1.0 if t.ok else t.raport_cedeaza, "motiv": t.motiv,
                               "manual": t.manual}
        vechi = sp.get("redistribuire")
        if vechi and vechi.get("rol") == "preia" and vechi.get("ok") and t.ok:  # preia de pe mai multe reazeme
            sp["redistribuire"] = {**vechi, "cu": f"{vechi['cu']}, {cu_p}", "deficit": vechi["deficit"] + t.deficit,
                                   "raport_final": t.raport_preia_final}
        else:
            sp["redistribuire"] = {"rol": "preia", "cu": cu_p, "deficit": t.deficit, "ok": t.ok,
                                   "raport_final": t.raport_preia_final if t.ok else t.raport_preia,
                                   "motiv": t.motiv, "manual": t.manual}
        if t.ok:
            sc["ok"] = float(sc["rho"]) >= float(sc["rho_min"])  # momentul e acoperit; ρmin rămâne
            g.deschideri[ic].rezultat["ok"] = _ok_deschidere(g.deschideri[ic].rezultat)
    return transferuri


FATA = {"st": "stânga", "dr": "dreapta"}


def nume_reazem(g: GrindaProiect, t: Transfer) -> str:
    """„D1–D2” (reazemul comun) sau „D1 dreapta → D3 stânga” (ales între reazeme)."""
    if t.manual:
        (ic, fc), (ip, fp) = t.cedeaza, t.preia
        return f"{eticheta(g, ic)} {FATA[fc]} → {eticheta(g, ip)} {FATA[fp]} (ales)"
    return f"{eticheta(g, t.reazem - 1)}–{eticheta(g, t.reazem)}"


def text(g: GrindaProiect, t: Transfer) -> str:
    """Descrierea unui transfer, pentru mesaje, CLI și raport."""
    (ic, fc), (ip, fp) = t.cedeaza, t.preia
    c, p = f"{eticheta(g, ic)} ({FATA[fc]})", f"{eticheta(g, ip)} ({FATA[fp]})"
    loc = (f"Redistribuire aleasă între reazeme" if t.manual
           else f"Reazemul {eticheta(g, t.reazem - 1)}–{eticheta(g, t.reazem)}")
    if not t.ok:
        return f"{loc}: {c} are MRd/MEd = {t.raport_cedeaza:.2f} și nu se poate redistribui: {t.motiv}."
    return (f"{loc}: {c} MRd/MEd = {t.raport_cedeaza:.2f} cedează ΔM = {t.deficit:.1f} kNm către {p} "
            f"({t.raport_preia:.2f} → {t.raport_preia_final:.2f}).")


def prag_din_reguli(reguli_dict: dict | None) -> tuple[float, bool]:
    """(pragul, activ) din regulile de armare ale proiectului (dict gol = implicite)."""
    from .propunere import Reguli
    try:
        r = Reguli.din_dict(reguli_dict or {})
    except (TypeError, ValueError):
        r = Reguli()
    return float(r.raport_minim_redistribuire), bool(r.redistribuire_reazem_comun)
