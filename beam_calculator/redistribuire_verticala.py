"""Redistribuirea pe verticală a momentelor din seism între grinzile aliniate de pe etaje vecine.

Opțiune a regulilor de armare (`Reguli.redistribuire_verticala`, implicit **oprită**): se folosește la cerere, pentru
o grindă care nu se poate arma (propunerea dă „insuficient”). Toți parametrii sunt în grupul „Redistribuire
verticală” al regulilor (`Setari` = vederea lor folosită aici).

Baza normativă:

- P 100-1/2013, 5.2.3.3.2 (6)–(7) (în vigoare): la structurile cu pereți, eforturile din seism se pot redistribui
  între elementele verticale în limita a 30 % și între elementele orizontale (grinzile de cuplare) în limita a 20 %;
  după redistribuire, suma eforturilor nu scade sub cea din calculul structural;
- NP 007/2025, 4.1.6 (cadre; și P 100-1/2025, 5.4.1.7): (133) între grinzile din aceeași elevație, aliniate pe
  verticală; (134) cel mult 30 % din momentul din calcul, toate momentele grinzii în aceeași proporție; (135)
  echilibrul de ansamblu și local, momentul de răsturnare neschimbat; (130)–(131) rigidități fisurate în model,
  DCH / DCM, doar partea din seism, doar deasupra secțiunii convenționale de încastrare.

Implementarea:

- grinzile „aliniate” = același titlu (aceleași etichete ETABS), aceleași deschideri (număr, lungimi ± toleranța),
  pe cel mult `etaje` niveluri în jos și în sus;
- fiecare deschidere are câte un factor pe sens seismic: sensul „J” (moment negativ la J, pozitiv la I) și sensul
  „I” (invers). Factorul înmulțește ambele momente de capăt ale sensului (aceeași proporție); câmpul (dominat de
  gravitație) rămâne neschimbat – acoperitor;
- echilibrul: S = |M_I| + |M_J| al unui sens (∝ forța tăietoare din seism a grinzii, deci ∝ forța axială din stâlpi /
  pereți; componenta gravitațională se anulează în sumă) se păstrează pe grinzile implicate: Σ (k − 1)·S = 0;
- ținta coboară exact până la capacitatea maximă: k = min(MRd,max / MEd) pe fețele sensului (MRd,max = cea mai mare
  armare din profilele propunerii care încape și respectă ρmin), rotunjit în jos la 0.001;
- donatorii (grinzile cu rezervă) preiau deficitul: întâi cu armarea pusă (fără schimbări, opțional), apoi până la
  MRd,max (se re-armează); proporțional cu rezerva, sau întâi etajele cele mai apropiate;
- limita fiecărei grinzi: `limita` (implicit 10 %, cel mult 30 %); la grinzile care reazemă pe pereți (grinzi de
  cuplare) cel mult `limita_cuplare` (P 100-1/2013: 20 %);
- transferurile se scriu în `intrari["redistribuire_verticala"]` ({grup, sens, dk, rol, tinta, grinda}); factorul
  unui sens = 1 + Σ dk, aplicat de `proiect.date_grinda`. O analiză nouă a aceleiași ținte le ignoră pe ale ei vechi,
  iar aplicarea le înlocuiește.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field

from .proiect import GrindaProiect, Proiect

SENSURI = ("J", "I")  # sensul = capătul cu moment negativ
# fețele (secțiunile de calcul) și momentele de capăt ale fiecărui sens: (fața, capătul, mărimea)
FETE_SENS = {"J": (("jos", "I", "M_max"), ("dr", "J", "M_min")),
             "I": (("st", "I", "M_min"), ("jos", "J", "M_max"))}
LIMITA_MAXIMA = 0.30  # NP 007/2025, 4.1.6 (134); P 100-1/2013, 5.2.3.3.2 (6) pentru elementele verticale
LIMITA_CUPLARE = 0.20  # P 100-1/2013, 5.2.3.3.2 (6): elementele orizontale ale structurilor cu pereți
ORDINI = ("proporțional", "etajele apropiate întâi")
TOL = 1e-9


@dataclass
class Setari:
    """Parametrii redistribuirii (din `Reguli`, grupul „Redistribuire verticală”)."""

    activa: bool = False
    etaje: int = 2
    limita: float = 0.10
    limita_cuplare: float = LIMITA_CUPLARE
    excluse: str = "S*"
    ordine: str = ORDINI[0]
    armare_pusa_intai: bool = True
    toleranta_L: float = 0.05  # m
    rearmare: bool = True

    @classmethod
    def din_reguli(cls, reguli) -> "Setari":
        return cls(
            activa=bool(reguli.redistribuire_verticala),
            etaje=int(reguli.redistribuire_verticala_etaje),
            limita=min(float(reguli.redistribuire_verticala_limita), LIMITA_MAXIMA),
            limita_cuplare=min(float(reguli.redistribuire_verticala_limita_cuplare), LIMITA_MAXIMA),
            excluse=str(reguli.redistribuire_verticala_excluse),
            ordine=str(reguli.redistribuire_verticala_ordine),
            armare_pusa_intai=bool(reguli.redistribuire_verticala_armare_pusa_intai),
            toleranta_L=float(reguli.redistribuire_verticala_toleranta_L),
            rearmare=bool(reguli.redistribuire_verticala_rearmare),
        )


# ---------------------------------------------------------------- factori (folosiți de calcul)


def inregistrari(intrari: dict) -> list[dict]:
    v = intrari.get("redistribuire_verticala")
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def factor(intrari: dict, sens: str, fara_grup: str | None = None) -> float:
    """Factorul momentelor din seism pe sensul dat (1 = nemodificat); `fara_grup` – fără transferurile acelui grup."""
    try:
        return 1.0 + sum(float(x.get("dk", 0)) for x in inregistrari(intrari)
                         if x.get("sens") == sens and x.get("grup") != fara_grup)
    except (TypeError, ValueError):
        return 1.0


def factori(intrari: dict) -> dict[str, float]:
    return {s: factor(intrari, s) for s in SENSURI}


def are_factori(intrari: dict) -> bool:
    return any(abs(k - 1) > 1e-6 for k in factori(intrari).values())


def are_transferuri(pr: Proiect, g: GrindaProiect) -> bool:
    """Există transferuri cu ținta `g` (pe oricare grindă a proiectului)."""
    pref = f"{g.id}:"
    return any(str(r.get("grup", "")).startswith(pref)
               for x in pr.grinzi for d in x.deschideri for r in inregistrari(d.intrari))


# ---------------------------------------------------------------- etaje


def _cheie_etaj(nume: str) -> float | None:
    """Poziția unui etaj după nume, când proiectul nu are ordinea din ETABS: P / Parter = 0, E3 / Etaj 3 = 3,
    S1 / Subsol 1 = −1, M / Mansardă și T / Terasă deasupra. None = necunoscut."""
    s = nume.strip().upper().replace(" ", "")
    if s in ("P", "PARTER", "GF"):
        return 0.0
    m = re.fullmatch(r"(E|ET|ETAJ|L|LEVEL|STORY|S|SUBSOL|B)?(\d+)", s)
    if m:
        pref, n = m.group(1) or "", int(m.group(2))
        return -float(n) if pref in ("S", "SUBSOL", "B") else float(n)
    if s in ("M", "MANSARDA", "ETH"):
        return 1000.0
    if s in ("T", "TERASA", "ACOPERIS"):
        return 1001.0
    return None


def ordine_etaje(pr: Proiect) -> list[str]:
    """Etajele de sus în jos: cele din modelul ETABS (`Proiect.etaje`), altfel deduse din nume."""
    if pr.etaje:
        return list(pr.etaje)
    nume = sorted({g.etaj for g in pr.grinzi if g.etaj})
    cu = [(k, n) for n in nume if (k := _cheie_etaj(n)) is not None]
    return [n for _, n in sorted(cu, reverse=True)]


def exclus(etaj: str, sabloane: str) -> bool:
    return any(fnmatch.fnmatch(etaj.strip().upper(), s.strip().upper())
               for s in re.split(r"[,;\s]+", sabloane or "") if s.strip())


def aliniate(a: GrindaProiect, b: GrindaProiect, toleranta_L: float = 0.05) -> bool:
    """Aceeași grindă pe alt etaj: același titlu, aceleași deschideri (număr și lungimi)."""
    if a.titlu.strip().lower() != b.titlu.strip().lower() or len(a.deschideri) != len(b.deschideri):
        return False
    try:
        return all(abs(float(x.intrari["L"]) - float(y.intrari["L"])) <= toleranta_L + 1e-9
                   for x, y in zip(a.deschideri, b.deschideri))
    except (KeyError, TypeError, ValueError):
        return False


def stiva(pr: Proiect, g: GrindaProiect, s: Setari | None = None) -> list[tuple[GrindaProiect, int]]:
    """Grinzile aliniate cu `g` (inclusiv ea), cu distanța în etaje (+ = deasupra), de sus în jos."""
    s = s or Setari()
    ordine = ordine_etaje(pr)
    if g.etaj not in ordine:
        return [(g, 0)]
    i0 = ordine.index(g.etaj)
    out = []
    for x in pr.grinzi:
        if x is not g and (x.etaj == g.etaj or x.etaj not in ordine or not aliniate(g, x, s.toleranta_L)):
            continue
        dz = i0 - ordine.index(x.etaj)  # lista e de sus în jos
        if abs(dz) <= s.etaje and (x is g or not exclus(x.etaj, s.excluse)):
            out.append((x, dz))
    return sorted(out, key=lambda t: -t[1])


def pe_pereti(g: GrindaProiect) -> bool:
    """Grinda reazemă pe pereți (grindă de cuplare)."""
    return any(r.get("tip") == "perete" for d in g.deschideri for r in (d.reazem_st, d.reazem_dr))


# ---------------------------------------------------------------- capacitatea


def capacitate_maxima(g: GrindaProiect, reguli=None) -> list[dict[str, float]]:
    """MRd maxim posibil pe fiecare față a fiecărei deschideri: cea mai mare armare din profilele de propunere care
    încape în lățime și respectă ρmin (din motorul de propunere)."""
    from .propunere import Reguli
    from .propunere.motor import _Cautare, construieste_model

    reguli = reguli or Reguli()
    m = construieste_model(g, reguli)
    stat: dict = {}
    out: list[dict[str, float]] = [{} for _ in g.deschideri]
    for ip, prof in enumerate(reguli.profile):
        c = _Cautare(m, reguli, prof, ip, stat)
        for e in range(len(m.entitati)):
            for v in c.toate(e):
                if not v.ok_rho:
                    continue
                for j, fata, _d, MRd in v.detalii:
                    if MRd > out[j].get(fata, 0.0):
                        out[j][fata] = MRd
    return out


def capacitate_actuala(g: GrindaProiect) -> list[dict[str, float]]:
    """MRd al armării puse (din ultimul calcul); {} dacă deschiderea nu e calculată."""
    out = []
    for d in g.deschideri:
        try:
            out.append({k: float(s["M_Rd"]) for k, s in d.rezultat["sectiuni"].items()})
        except (KeyError, TypeError, ValueError, AttributeError):
            out.append({})
    return out


# ---------------------------------------------------------------- analiza


@dataclass
class Membru:
    """O grindă a ferestrei, pe o deschidere și un sens."""

    grinda: GrindaProiect
    dz: int  # etaje față de țintă (+ = deasupra)
    S: float  # |M_I| + |M_J| din calcul (kNm), sensul dat
    k0: float  # factorul existent (din alte redistribuiri)
    cap_act: float  # factorul maxim cu armarea pusă: min(MRd / MEd,0) pe fețele sensului
    cap_max: float  # factorul maxim cu armarea cea mai mare posibilă
    limita: float  # modificarea maximă admisă (fracțiune)
    dk: float = 0.0  # modificarea propusă
    rearmare: bool = False  # donatorul trebuie re-armat (depășește armarea pusă)
    calculata: bool = True  # armarea pusă are un calcul (altfel cap_act = 0: nu se contează pe ea)

    @property
    def etaj(self) -> str:
        return self.grinda.etaj

    @property
    def k(self) -> float:
        return self.k0 + self.dk

    def sus(self, cu_armarea_pusa: bool) -> float:
        """Cât mai poate crește factorul (≥ 0)."""
        cap = self.cap_act if cu_armarea_pusa else self.cap_max
        return max(min(1 + self.limita, cap) - self.k0, 0.0)


@dataclass
class AnalizaSens:
    deschidere: int
    sens: str
    tinta: Membru | None
    donatori: list[Membru] = field(default_factory=list)
    deficitare: list[Membru] = field(default_factory=list)  # alte grinzi ale ferestrei, fără rezervă
    deficit: float = 0.0  # kNm (în S)
    rezerva_act: float = 0.0
    rezerva_max: float = 0.0
    ok: bool = True
    motiv: str = ""

    @property
    def necesar(self) -> bool:
        return self.tinta is not None and self.deficit > TOL

    @property
    def membri(self) -> list[Membru]:
        return ([self.tinta] if self.tinta else []) + self.donatori + self.deficitare


@dataclass
class AnalizaVerticala:
    grinda: GrindaProiect
    setari: Setari
    sensuri: list[AnalizaSens]
    avertizari: list[str]
    fereastra: list[tuple[str, int]]  # (etaj, dz) al grinzilor găsite

    @property
    def necesar(self) -> bool:
        return any(a.necesar for a in self.sensuri)

    @property
    def ok(self) -> bool:
        return all(a.ok for a in self.sensuri if a.necesar)

    @property
    def aplicabil(self) -> bool:
        return self.necesar and self.ok


def _momente(intrari: dict, sens: str) -> list[tuple[str, float]]:
    """[(fața, |M|)] ale capetelor unui sens, din calcul (nemodificate)."""
    ef = intrari["eforturi"]
    return [(fata, abs(float(ef[cap][marime]))) for fata, cap, marime in FETE_SENS[sens]]


def _cap(momente: list[tuple[str, float]], MRd: dict[str, float]) -> float:
    """Factorul maxim admis de capacitățile `MRd` (inf dacă momentele sunt nule; 0 dacă lipsește o capacitate)."""
    k = float("inf")
    for fata, M in momente:
        if M > TOL:
            k = min(k, MRd.get(fata, 0.0) / M)
    return k


def grup(g: GrindaProiect, j: int, sens: str) -> str:
    return f"{g.id}:{j}:{sens}"


def analizeaza(pr: Proiect, g: GrindaProiect, reguli=None, setari: Setari | None = None) -> AnalizaVerticala:
    """Ce s-ar redistribui pentru grinda țintă `g` (cu transferurile ei vechi ignorate). Nu modifică proiectul.
    Opțiunea `activa` nu se verifică aici (o verifică interfața și CLI-ul)."""
    from .propunere import Reguli
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    s = setari or Setari.din_reguli(reguli)
    avert = []
    membri = stiva(pr, g, s)
    if exclus(g.etaj, s.excluse):
        avert.append(f"Etajul {g.etaj} e exclus (infrastructura, sub secțiunea convențională de încastrare): "
                     "redistribuirea nu se aplică.")
    if not pr.etaje and g.etaj and _cheie_etaj(g.etaj) is None:
        avert.append(f"Ordinea etajelor nu e cunoscută (etajul „{g.etaj}”): reimportă din ETABS.")
    if len(membri) == 1:
        avert.append("Nicio grindă aliniată pe etajele vecine în proiect: importă grinda și de pe etajele de "
                     f"deasupra / dedesubt (cel mult {s.etaje}).")
    for x, _ in membri:
        dc = {str(d.intrari.get("dc") or "") for d in x.deschideri}
        if not dc <= {"DCH", "DCM"}:
            avert.append(f"{x.etaj}: clasa de ductilitate {', '.join(sorted(dc)) or '—'} – redistribuirea se "
                         "admite doar la DCH / DCM.")
    if any(pe_pereti(x) for x, _ in membri):
        avert.append(f"Grinzi pe pereți (grinzi de cuplare): limita lor este {min(s.limita, s.limita_cuplare):.0%} "
                     "(P 100-1/2013, 5.2.3.3.2 (6): 20 % între elementele orizontale); vezi și CR 2-1-1.1.")
    cap_max = {x.id: capacitate_maxima(x, reguli) for x, _ in membri}
    cap_act = {x.id: capacitate_actuala(x) for x, _ in membri}
    sensuri = []
    for j in range(len(g.deschideri)):
        for sens in SENSURI:
            gr = grup(g, j, sens)
            lista = []
            for x, dz in membri:
                intr = x.deschideri[j].intrari
                mom = _momente(intr, sens)
                lim = min(s.limita, s.limita_cuplare) if pe_pereti(x) else s.limita
                lim = min(max(lim, 0.0), LIMITA_MAXIMA)
                act = _cap(mom, cap_act[x.id][j])
                # armarea pusă (ex. din alt profil sau manuală) poate depăși maximul căutat: rezerva e cea mai mare
                lista.append(Membru(x, dz, sum(M for _, M in mom), factor(intr, sens, fara_grup=gr),
                                    act, max(act, _cap(mom, cap_max[x.id][j])), lim,
                                    calculata=bool(cap_act[x.id][j])))
            sensuri.append(_echilibreaza(j, sens, lista, g, s))
    return AnalizaVerticala(g, s, sensuri, list(dict.fromkeys(avert)), [(x.etaj, dz) for x, dz in membri])


def _echilibreaza(j: int, sens: str, lista: list[Membru], g: GrindaProiect, s: Setari) -> AnalizaSens:
    tinta = next(m for m in lista if m.grinda is g)
    a = AnalizaSens(j, sens, tinta)
    if tinta.S <= TOL or tinta.cap_max >= tinta.k0 - TOL:
        return a  # ținta poate fi armată: nimic de redistribuit
    k_t = max(int(tinta.cap_max * 1000) / 1000, 0.0)  # rotunjit în jos: MEd,red ≤ MRd,max
    tinta.dk = k_t - tinta.k0
    a.deficit = -tinta.dk * tinta.S
    if k_t < 1 - tinta.limita - TOL:
        a.ok = False
        a.motiv = (f"momentul ar trebui redus cu {1 - k_t:.0%} (MRd,max / MEd = {tinta.cap_max:.2f}), peste limita de "
                   f"{tinta.limita:.0%} – mărește secțiunea" + ("" if tinta.limita >= LIMITA_MAXIMA - TOL else
                                                                 " sau limita din reguli"))
        return a
    for m in lista:
        if m is tinta:
            continue
        if m.sus(False) <= TOL:
            a.deficitare.append(m)
        else:
            a.donatori.append(m)
            a.rezerva_act += m.sus(True) * m.S
            a.rezerva_max += m.sus(False) * m.S
    if not a.donatori:
        a.ok = False
        a.motiv = "nicio grindă aliniată din fereastră nu are rezervă"
        return a
    if a.rezerva_max < a.deficit - TOL:
        a.ok = False
        a.motiv = (f"rezerva grinzilor aliniate ({a.rezerva_max:.0f} kNm) nu acoperă deficitul ({a.deficit:.0f} kNm) – "
                   "mărește secțiunea")
        return a
    _aloca(a, s)
    return a


def _aloca(a: AnalizaSens, s: Setari) -> None:
    """Împarte deficitul donatorilor: pe faze (armarea pusă, apoi re-armare) și pe trepte (toți / pe distanță)."""
    rest = a.deficit
    faze = (True, False) if s.armare_pusa_intai else (False,)
    if s.ordine == ORDINI[1]:
        trepte = [[m for m in a.donatori if abs(m.dz) == d] for d in sorted({abs(m.dz) for m in a.donatori})]
    else:
        trepte = [a.donatori]
    for cu_pusa in faze:
        for treapta in trepte:
            if rest <= TOL:
                return
            cap = {id(m): max(m.sus(cu_pusa) - m.dk, 0.0) * m.S for m in treapta}  # kNm disponibili în fază
            total = sum(cap.values())
            if total <= TOL:
                continue
            f = min(1.0, rest / total)
            for m in treapta:
                if cap[id(m)] > TOL:
                    m.dk += cap[id(m)] * f / m.S
                    if not cu_pusa and m.k > m.cap_act + 1e-9:
                        m.rearmare = True
            rest -= total * f
    for m in a.donatori:
        m.rearmare = m.rearmare or m.k > m.cap_act + 1e-9


# ---------------------------------------------------------------- aplicare


def anuleaza(pr: Proiect, g: GrindaProiect) -> list[GrindaProiect]:
    """Șterge transferurile al căror țintă e `g` din toate grinzile proiectului. Întoarce grinzile atinse."""
    pref = f"{g.id}:"
    atinse = []
    for x in pr.grinzi:
        sters = False
        for d in x.deschideri:
            v = inregistrari(d.intrari)
            rest = [r for r in v if not str(r.get("grup", "")).startswith(pref)]
            if len(rest) != len(v):
                sters = True
                d.intrari["redistribuire_verticala"] = rest or None
        if sters:
            atinse.append(x)
    return atinse


def aplica(pr: Proiect, analiza: AnalizaVerticala) -> list[GrindaProiect]:
    """Scrie transferurile sensurilor reușite (le înlocuiește pe cele vechi ale țintei). Întoarce grinzile atinse."""
    g = analiza.grinda
    atinse = {x.id: x for x in anuleaza(pr, g)}
    for a in analiza.sensuri:
        if not a.necesar or not a.ok:
            continue
        gr = grup(g, a.deschidere, a.sens)
        for m, rol in [(a.tinta, "cedeaza")] + [(d, "preia") for d in a.donatori]:
            if abs(m.dk) <= 1e-6:
                continue
            intr = m.grinda.deschideri[a.deschidere].intrari
            intr["redistribuire_verticala"] = inregistrari(intr) + [
                {"grup": gr, "sens": a.sens, "dk": round(m.dk, 5), "rol": rol, "tinta": g.etaj, "grinda": g.titlu}]
            atinse[m.grinda.id] = m.grinda
    return list(atinse.values())


def aplica_si_rearmeaza(pr: Proiect, analiza: AnalizaVerticala, reguli=None) -> list[tuple[GrindaProiect, str]]:
    """`aplica`, apoi (cu `Setari.rearmare`) propune și aplică armarea grinzilor atinse. Întoarce (grinda, starea
    propunerii: „ok” / „insuficient” / „date” / „—” fără re-armare). Recalculul rămâne în grija apelantului."""
    from .propunere import Reguli
    from .propunere import aplica as aplica_armarea
    from .propunere import propune
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    out = []
    for x in aplica(pr, analiza):
        if not analiza.setari.rearmare:
            out.append((x, "—"))
            continue
        p = propune(x, reguli)
        if p.ok:
            aplica_armarea(x, p.solutie)
        out.append((x, p.status))
    return out


# ---------------------------------------------------------------- text


def text_sens(a: AnalizaSens) -> list[str]:
    nume = f"D{a.deschidere + 1}, sensul „{a.sens}” (moment negativ la {a.sens})"
    if not a.necesar:
        return [f"{nume}: armarea încape, nu e nevoie de redistribuire."]
    t = a.tinta
    L = [f"{nume}: {t.etaj} are MRd,max / MEd = {t.cap_max:.3f} → factor {t.k:.3f} "
         f"(cedează {a.deficit:.0f} kNm din S = {t.S:.0f} kNm)"]
    if not a.ok:
        L.append(f"   ✘ nu se poate: {a.motiv}")
    for m in a.donatori:
        act = f"{m.cap_act:.2f}" if m.calculata else "— (necalculată)"
        L.append(f"   {m.etaj} ({m.dz:+d}): S = {m.S:.0f} kNm, MRd / MEd cu armarea pusă {act}, maxim "
                 f"{m.cap_max:.2f} → factor {m.k:.3f}"
                 + (" (se re-armează)" if m.rearmare else " (armarea pusă ajunge)" if m.dk > 1e-6 else ""))
    for m in a.deficitare:
        L.append(f"   {m.etaj} ({m.dz:+d}): fără rezervă (MRd,max / MEd = {m.cap_max:.2f})")
    return L


def text(an: AnalizaVerticala) -> str:
    s = an.setari
    L = [f"Redistribuire pe verticală pentru {an.grinda.titlu} / {an.grinda.etaj} (±{s.etaje} etaje, limită "
         f"{s.limita:.0%}, ordine: {s.ordine})",
         "  grinzi aliniate: " + (", ".join(f"{e} ({dz:+d})" for e, dz in an.fereastra) or "—")]
    for a in an.sensuri:
        L += ["  " + x for x in text_sens(a)]
    L += [f"  ! {w}" for w in an.avertizari]
    if an.necesar:
        L.append("  " + NOTA_VERIFICARI)
    return "\n".join(L)


NOTA_VERIFICARI = ("De verificat: modelul ETABS cu rigidități fisurate; stâlpii / pereții de la nodurile grinzilor "
                   "modificate se dimensionează cu MRd-urile efective ale grinzilor (ierarhizarea capacităților).")
