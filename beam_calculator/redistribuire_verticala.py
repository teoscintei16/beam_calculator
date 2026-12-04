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
- limita fiecărei grinzi: `limita` (implicit 10 %, cel mult 30 %); la grinzile de cuplare cel mult `limita_cuplare`
  (P 100-1/2013: 20 %). Grinda de cuplare (`cuplare`): implicit o deschidere cu pereți la ambele capete și
  L₀/h ≤ `cuplare_L0_h` (3); „niciuna” sau „orice grindă pe perete” din reguli;
- **cascada** (`cascada`, implicit activă): când grinzile vecine sunt și ele deficitare (aceeași grindă nu se poate
  arma nici la E2, E4, E5), cedează și ele, iar fereastra se lărgește etaj cu etaj (până la `cascada_max`) până
  când rezerva grinzilor cu capacitate acoperă suma deficitelor – ex. E3 și E5 cedează, E6 / E7 preiau. Echilibrul
  se păstrează pe toată fereastra (Σ (k − 1)·S = 0); pe lanț, fiecare etaj transmite mai departe cel mult `etaje`
  niveluri, deci etajele din fereastră trebuie să fie contigue (fără goluri mai mari de `etaje`);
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
CUPLARE = ("L₀/h ≤ prag, între doi pereți", "niciuna", "orice grindă pe perete")
TOL = 1e-9


@dataclass
class Setari:
    """Parametrii redistribuirii (din `Reguli`, grupul „Redistribuire verticală”)."""

    activa: bool = False
    etaje: int = 2
    limita: float = 0.10
    limita_cuplare: float = LIMITA_CUPLARE
    cuplare: str = CUPLARE[0]  # criteriul grinzilor de cuplare
    cuplare_L0_h: float = 3.0
    excluse: str = "S*"
    ordine: str = ORDINI[0]
    armare_pusa_intai: bool = True
    toleranta_L: float = 0.05  # m
    rearmare: bool = True
    cascada: bool = True  # vecinii deficitari cedează și ei, fereastra se lărgește până la `cascada_max`
    cascada_max: int = 6  # etaje față de țintă

    @classmethod
    def din_reguli(cls, reguli) -> "Setari":
        return cls(
            cascada=bool(getattr(reguli, "redistribuire_verticala_cascada", True)),
            cascada_max=int(getattr(reguli, "redistribuire_verticala_cascada_max", 6)),
            activa=bool(reguli.redistribuire_verticala),
            etaje=int(reguli.redistribuire_verticala_etaje),
            limita=min(float(reguli.redistribuire_verticala_limita), LIMITA_MAXIMA),
            limita_cuplare=min(float(reguli.redistribuire_verticala_limita_cuplare), LIMITA_MAXIMA),
            cuplare=str(getattr(reguli, "redistribuire_verticala_cuplare", CUPLARE[0])),
            cuplare_L0_h=float(getattr(reguli, "redistribuire_verticala_cuplare_L0_h", 3.0)),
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


def _origine(grup_: str) -> str:
    return str(grup_).split(":", 1)[0]


def grupuri_legate(g: GrindaProiect) -> set[str]:
    """Țintele (id-uri) ale căror transferuri o privesc pe `g` ca țintă sau ca grindă care cedează (în cascadă)."""
    out = {g.id}
    for d in g.deschideri:
        out |= {_origine(r.get("grup", "")) for r in inregistrari(d.intrari) if r.get("rol") == "cedeaza"}
    return out


def are_transferuri(pr: Proiect, g: GrindaProiect) -> bool:
    """Există transferuri cu ținta `g` sau în care `g` cedează (pe oricare grindă a proiectului)."""
    tinte = grupuri_legate(g)
    return any(_origine(r.get("grup", "")) in tinte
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


def raza_maxima(s: Setari) -> int:
    return max(s.etaje, s.cascada_max) if s.cascada else s.etaje


def stiva(pr: Proiect, g: GrindaProiect, s: Setari | None = None, raza: int | None = None
          ) -> list[tuple[GrindaProiect, int]]:
    """Grinzile aliniate cu `g` (inclusiv ea), cu distanța în etaje (+ = deasupra), de sus în jos; cel mult `raza`
    etaje (implicit `etaje`, iar cu cascada `cascada_max`). Cu cascada, lanțul se oprește la primul gol mai mare de
    `etaje` niveluri (un etaj fără grinda aliniată în proiect nu poate transmite)."""
    s = s or Setari()
    raza = raza_maxima(s) if raza is None else raza
    ordine = ordine_etaje(pr)
    if g.etaj not in ordine:
        return [(g, 0)]
    i0 = ordine.index(g.etaj)
    out = []
    for x in pr.grinzi:
        if x is not g and (x.etaj == g.etaj or x.etaj not in ordine or not aliniate(g, x, s.toleranta_L)):
            continue
        dz = i0 - ordine.index(x.etaj)  # lista e de sus în jos
        if abs(dz) <= raza and (x is g or not exclus(x.etaj, s.excluse)):
            out.append((x, dz))
    if raza > s.etaje:  # contiguitatea lanțului, pe fiecare parte
        pastrate = []
        for semn in (1, -1):
            ultim = 0
            for x, dz in sorted((t for t in out if t[1] * semn > 0), key=lambda t: abs(t[1])):
                if abs(dz) - ultim > s.etaje:
                    break
                pastrate.append((x, dz))
                ultim = abs(dz)
        out = [t for t in out if t[1] == 0] + pastrate
    return sorted(out, key=lambda t: -t[1])


def de_cuplare(g: GrindaProiect, s: Setari | None = None) -> bool:
    """Grindă de cuplare după criteriul din reguli: implicit o deschidere cu pereți la ambele capete și
    L₀/h ≤ prag (riglă de cuplare); „niciuna”; „orice grindă pe perete”."""
    s = s or Setari()
    if s.cuplare == CUPLARE[1]:
        return False
    if s.cuplare == CUPLARE[2]:
        return pe_pereti(g)
    for d in g.deschideri:
        try:
            scurta = d.lumina() * 1000 / float(d.intrari["h"]) <= s.cuplare_L0_h + 1e-9
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
        if scurta and d.reazem_st.get("tip") == "perete" and d.reazem_dr.get("tip") == "perete":
            return True
    return False


def pe_pereti(g: GrindaProiect) -> bool:
    """Grinda reazemă pe cel puțin un perete."""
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
    dist: int = 0  # etaje până la cea mai apropiată grindă care cedează (ordinea „etajele apropiate întâi”)

    @property
    def etaj(self) -> str:
        return self.grinda.etaj

    @property
    def deficitar(self) -> bool:
        """Nu se poate arma nici cu armarea maximă: trebuie să cedeze moment."""
        return self.S > TOL and self.cap_max < self.k0 - TOL

    @property
    def k_tinta(self) -> float:
        """Factorul până la care coboară o grindă deficitară (rotunjit în jos: MEd,red ≤ MRd,max)."""
        return max(int(self.cap_max * 1000) / 1000, 0.0)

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
    cedeaza: list[Membru] = field(default_factory=list)  # cascada: alte grinzi deficitare care cedează și ele
    deficit: float = 0.0  # kNm (în S), suma tuturor celor care cedează
    rezerva_act: float = 0.0
    rezerva_max: float = 0.0
    ok: bool = True
    motiv: str = ""
    raza: int = 0  # cât s-a lărgit fereastra (etaje față de țintă)

    @property
    def necesar(self) -> bool:
        return self.tinta is not None and self.deficit > TOL

    @property
    def membri(self) -> list[Membru]:
        return ([self.tinta] if self.tinta else []) + self.cedeaza + self.donatori + self.deficitare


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
    cupl = sorted({x.etaj for x, _ in membri if de_cuplare(x, s)})
    if cupl:
        avert.append(f"Grinzi de cuplare ({s.cuplare}) la {', '.join(cupl)}: limita lor este "
                     f"{min(s.limita, s.limita_cuplare):.0%} (P 100-1/2013, 5.2.3.3.2 (6): 20 % între elementele "
                     "orizontale); vezi și CR 2-1-1.1.")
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
                lim = min(s.limita, s.limita_cuplare) if de_cuplare(x, s) else s.limita
                lim = min(max(lim, 0.0), LIMITA_MAXIMA)
                act = _cap(mom, cap_act[x.id][j])
                # armarea pusă (ex. din alt profil sau manuală) poate depăși maximul căutat: rezerva e cea mai mare
                lista.append(Membru(x, dz, sum(M for _, M in mom), factor(intr, sens, fara_grup=gr),
                                    act, max(act, _cap(mom, cap_max[x.id][j])), lim,
                                    calculata=bool(cap_act[x.id][j])))
            sensuri.append(_echilibreaza(j, sens, lista, g, s))
    return AnalizaVerticala(g, s, sensuri, list(dict.fromkeys(avert)), [(x.etaj, dz) for x, dz in membri])


def _peste_limita(m: Membru) -> bool:
    return m.k_tinta < 1 - m.limita - TOL


def _echilibreaza(j: int, sens: str, lista: list[Membru], g: GrindaProiect, s: Setari) -> AnalizaSens:
    """Fereastra ±`etaje`; cu cascada, vecinii deficitari cedează și ei, iar fereastra se lărgește câte un etaj
    până când rezerva acoperă deficitul (sau până la `cascada_max`)."""
    tinta = next(m for m in lista if m.grinda is g)
    a = AnalizaSens(j, sens, tinta)
    if not tinta.deficitar:
        return a  # ținta poate fi armată: nimic de redistribuit
    if _peste_limita(tinta):
        tinta.dk = tinta.k_tinta - tinta.k0
        a.deficit = -tinta.dk * tinta.S
        a.ok = False
        a.motiv = (f"momentul ar trebui redus cu {1 - tinta.k_tinta:.0%} (MRd,max / MEd = {tinta.cap_max:.2f}), peste "
                   f"limita de {tinta.limita:.0%} – mărește secțiunea" + (
                       "" if tinta.limita >= LIMITA_MAXIMA - TOL else " sau limita din reguli"))
        return a
    raze = range(s.etaje, raza_maxima(s) + 1) if s.cascada else (s.etaje,)
    for raza in raze:
        a = _incearca(j, sens, [m for m in lista if abs(m.dz) <= raza], tinta, s)
        a.raza = raza
        if a.ok:
            break
    return a


def _incearca(j: int, sens: str, lista: list[Membru], tinta: Membru, s: Setari) -> AnalizaSens:
    a = AnalizaSens(j, sens, tinta)
    for m in lista:
        m.dk, m.rearmare = 0.0, False
    ced = [tinta] + ([m for m in lista if m is not tinta and m.deficitar and not _peste_limita(m)]
                     if s.cascada else [])
    for m in ced:
        m.dk = m.k_tinta - m.k0
    a.cedeaza = ced[1:]
    a.deficit = -sum(m.dk * m.S for m in ced)
    for m in lista:
        if m in ced:
            continue
        m.dist = min(abs(m.dz - c.dz) for c in ced)
        if m.sus(False) <= TOL:
            a.deficitare.append(m)
        else:
            a.donatori.append(m)
            a.rezerva_act += m.sus(True) * m.S
            a.rezerva_max += m.sus(False) * m.S
    if not a.donatori:
        a.ok = False
        a.motiv = "nicio grindă aliniată din fereastră nu are rezervă" + (
            f" (fereastra lărgită până la ±{max(abs(m.dz) for m in lista)} etaje)" if s.cascada else "")
        return a
    if a.rezerva_max < a.deficit - TOL:
        a.ok = False
        a.motiv = (f"rezerva grinzilor aliniate ({a.rezerva_max:.0f} kNm) nu acoperă deficitul ({a.deficit:.0f} kNm"
                   + (f", cu {len(a.cedeaza)} alte etaje deficitare care cedează" if a.cedeaza else "") + ") – "
                   "mărește secțiunea" + (" sau importă și alte etaje" if s.cascada else
                                         " sau activează cascada"))
        return a
    _aloca(a, s)
    return a


def _aloca(a: AnalizaSens, s: Setari) -> None:
    """Împarte deficitul donatorilor: pe faze (armarea pusă, apoi re-armare) și pe trepte (toți / pe distanță)."""
    rest = a.deficit
    faze = (True, False) if s.armare_pusa_intai else (False,)
    if s.ordine == ORDINI[1]:
        trepte = [[m for m in a.donatori if m.dist == d] for d in sorted({m.dist for m in a.donatori})]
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
    """Șterge din toate grinzile proiectului transferurile al căror țintă e `g`, sau în care `g` cedează (o cascadă
    pornită de la altă grindă). Întoarce grinzile atinse."""
    return _sterge(pr, grupuri_legate(g))


def _sterge(pr: Proiect, tinte: set[str]) -> list[GrindaProiect]:
    """Șterge transferurile cu originea (ținta) în `tinte`. Întoarce grinzile atinse."""
    atinse = []
    for x in pr.grinzi:
        sters = False
        for d in x.deschideri:
            v = inregistrari(d.intrari)
            rest = [r for r in v if _origine(r.get("grup", "")) not in tinte]
            if len(rest) != len(v):
                sters = True
                d.intrari["redistribuire_verticala"] = rest or None
        if sters:
            atinse.append(x)
    return atinse


def aplica(pr: Proiect, analiza: AnalizaVerticala) -> list[GrindaProiect]:
    """Scrie transferurile sensurilor reușite (le înlocuiește pe cele vechi ale țintei). Întoarce grinzile atinse."""
    g = analiza.grinda
    atinse = {x.id: x for x in _sterge(pr, {g.id})}  # doar ale țintei: cascadele altor ținte rămân
    for a in analiza.sensuri:
        if not a.necesar or not a.ok:
            continue
        gr = grup(g, a.deschidere, a.sens)
        for m, rol in [(c, "cedeaza") for c in [a.tinta] + a.cedeaza] + [(d, "preia") for d in a.donatori]:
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
         f"(cedează {-(t.k - t.k0) * t.S:.0f} kNm din S = {t.S:.0f} kNm)"]
    for m in a.cedeaza:
        L.append(f"   {m.etaj} ({m.dz:+d}): deficitară și ea, MRd,max / MEd = {m.cap_max:.3f} → factor {m.k:.3f} "
                 f"(cedează {-(m.k - m.k0) * m.S:.0f} kNm, în cascadă)")
    if a.cedeaza or a.raza > 0:
        L.append(f"   deficit total {a.deficit:.0f} kNm, rezerva {a.rezerva_max:.0f} kNm, fereastra ±{a.raza} etaje")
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
         f"{s.limita:.0%}, ordine: {s.ordine}"
         + (f", cascadă până la ±{raza_maxima(s)} etaje)" if s.cascada else ", fără cascadă)"),
         "  grinzi aliniate: " + (", ".join(f"{e} ({dz:+d})" for e, dz in an.fereastra) or "—")]
    for a in an.sensuri:
        L += ["  " + x for x in text_sens(a)]
    L += [f"  ! {w}" for w in an.avertizari]
    if an.necesar:
        L.append("  " + NOTA_VERIFICARI)
    return "\n".join(L)


NOTA_VERIFICARI = ("De verificat: modelul ETABS cu rigidități fisurate; stâlpii / pereții de la nodurile grinzilor "
                   "modificate se dimensionează cu MRd-urile efective ale grinzilor (ierarhizarea capacităților).")
