"""Redistribuirea pe verticală a momentelor din seism între grinzile aliniate de pe etaje vecine.

Baza normativă (NP 007/2025, 4.1.6; P 100-1/2025, 5.4.1.7):

- (133) redistribuirea se poate face între grinzile din aceeași elevație poziționate aliniat pe verticală;
- (134) într-o combinație seismică momentul unei grinzi se modifică cu cel mult 30 % din valoarea din calculul
  structural, iar momentele de pe lungimea grinzii se modifică în aceeași proporție;
- (135) echilibrul de ansamblu și local se păstrează: momentul global de răsturnare rămâne același;
- (130), (131) doar dacă modelul folosește rigiditățile reduse (fisurate), doar la DCH / DCM, doar pentru partea
  seismică a efortului și doar deasupra secțiunii convenționale de încastrare (nu în infrastructură).

Implementarea:

- grinzile „aliniate” = același titlu (aceleași etichete ETABS), același număr de deschideri, cu aceleași lungimi;
  se caută cel mult `etaje` niveluri în jos și în sus (regula proiectului: 2);
- fiecare deschidere are câte un factor pe sens de acțiune seismică: sensul „J” (moment negativ la capătul J și
  pozitiv la I) și sensul „I” (negativ la I, pozitiv la J). Factorul înmulțește ambele momente de capăt ale
  sensului (aceeași proporție pe lungime); câmpul (dominat de gravitație) rămâne neschimbat – acoperitor;
- echilibrul: suma momentelor de capăt S = |M_I| + |M_J| ale unui sens (∝ forța tăietoare din seism a grinzii, deci
  ∝ forța axială din stâlpi / pereți) se păstrează pe ansamblul grinzilor implicate: Σ ΔS = 0. Componenta
  gravitațională se anulează în S (e negativă la ambele capete), deci S măsoară partea din seism;
- grinda țintă (fără armare posibilă) coboară exact până la capacitatea maximă: k = min(MRd,max / MEd) pe fețele
  sensului; MRd,max = cel mai mare moment capabil pe care îl poate da propunerea (profilele de armare, lățimea);
- grinzile donatoare (cele cu rezervă, în fereastră) preiau deficitul proporțional cu rezerva: întâi cu armarea
  pe care o au (fără schimbări), apoi până la MRd,max (se re-armează);
- transferurile se scriu în datele deschiderilor (`intrari["redistribuire_verticala"]`), ca listă de înregistrări
  {grup, sens, dk, rol, tinta}; factorul unui sens = 1 + Σ dk. Calculul (`proiect.date_grinda`) aplică factorii.
  O nouă analiză a aceleiași ținte înlocuiește întâi transferurile ei vechi.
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
LIMITA_IMPLICITA = 0.30
ETAJE_IMPLICITE = 2
EXCLUSE_IMPLICITE = "S*"  # infrastructura (subsolurile): sub secțiunea convențională de încastrare
TOLERANTA_L = 0.05  # m
TOL = 1e-9


# ---------------------------------------------------------------- factori (folosiți de calcul)


def inregistrari(intrari: dict) -> list[dict]:
    v = intrari.get("redistribuire_verticala")
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def factor(intrari: dict, sens: str) -> float:
    """Factorul momentelor din seism pe sensul dat (1 = nemodificat)."""
    try:
        return 1.0 + sum(float(x.get("dk", 0)) for x in inregistrari(intrari) if x.get("sens") == sens)
    except (TypeError, ValueError):
        return 1.0


def factori(intrari: dict) -> dict[str, float]:
    return {s: factor(intrari, s) for s in SENSURI}


def are_factori(intrari: dict) -> bool:
    return any(abs(k - 1) > 1e-6 for k in factori(intrari).values())


# ---------------------------------------------------------------- etaje


def _cheie_etaj(nume: str) -> float | None:
    """Poziția unui etaj după nume, când proiectul nu are ordinea din ETABS: P / Parter = 0, E3 / Etaj 3 = 3,
    S1 / Subsol 1 = −1, M / Mansardă și T / Terasă deasupra. None = necunoscut."""
    s = nume.strip().upper().replace(" ", "")
    if s in ("P", "PARTER", "GF"):
        return 0.0
    m = re.fullmatch(r"(E|ET|ETAJ|L|LEVEL|STORY|S|SUBSOL|B|M|MANSARDA|T|TERASA|ETH)?(\d+)", s)
    if m:
        pref, n = m.group(1) or "", int(m.group(2))
        if pref in ("S", "SUBSOL", "B"):
            return -float(n)
        return float(n)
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


def aliniate(a: GrindaProiect, b: GrindaProiect) -> bool:
    """Aceeași grindă pe alt etaj: același titlu, aceleași deschideri (număr și lungimi)."""
    if a.titlu.strip().lower() != b.titlu.strip().lower() or len(a.deschideri) != len(b.deschideri):
        return False
    try:
        return all(abs(float(x.intrari["L"]) - float(y.intrari["L"])) <= TOLERANTA_L
                   for x, y in zip(a.deschideri, b.deschideri))
    except (KeyError, TypeError, ValueError):
        return False


def stiva(pr: Proiect, g: GrindaProiect, etaje: int = ETAJE_IMPLICITE,
          excluse: str = EXCLUSE_IMPLICITE) -> list[tuple[GrindaProiect, int]]:
    """Grinzile aliniate cu `g` (inclusiv ea), cu distanța în etaje (+ = deasupra), cel mult `etaje` niveluri."""
    ordine = ordine_etaje(pr)
    if g.etaj not in ordine:
        return [(g, 0)]
    i0 = ordine.index(g.etaj)
    out = []
    for x in pr.grinzi:
        if x is not g and (not aliniate(g, x) or x.etaj not in ordine or x.etaj == g.etaj):
            continue
        dz = i0 - ordine.index(x.etaj)  # lista e de sus în jos
        if abs(dz) <= etaje and (x is g or not exclus(x.etaj, excluse)):
            out.append((x, dz))
    return sorted(out, key=lambda t: -t[1])


# ---------------------------------------------------------------- capacitatea maximă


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
    dk: float = 0.0  # modificarea propusă
    rearmare: bool = False  # donatorul trebuie re-armat (depășește armarea pusă)

    @property
    def etaj(self) -> str:
        return self.grinda.etaj

    @property
    def k(self) -> float:
        return self.k0 + self.dk


@dataclass
class AnalizaSens:
    deschidere: int
    sens: str
    tinta: Membru | None
    donatori: list[Membru] = field(default_factory=list)
    deficitare: list[Membru] = field(default_factory=list)  # alte grinzi ale ferestrei, tot fără rezervă
    deficit: float = 0.0  # kNm (în S)
    rezerva_act: float = 0.0
    rezerva_max: float = 0.0
    ok: bool = True
    motiv: str = ""

    @property
    def necesar(self) -> bool:
        return self.tinta is not None and self.deficit > TOL


@dataclass
class AnalizaVerticala:
    grinda: GrindaProiect
    etaje: int
    limita: float
    sensuri: list[AnalizaSens]
    avertizari: list[str]
    fereastra: list[tuple[str, int]]  # (etaj, dz) al grinzilor găsite

    @property
    def necesar(self) -> bool:
        return any(a.necesar for a in self.sensuri)

    @property
    def ok(self) -> bool:
        return all(a.ok for a in self.sensuri if a.necesar)


def _momente(intrari: dict, sens: str) -> list[tuple[str, float]]:
    """[(fața, |M|)] ale capetelor unui sens, din calcul (nemodificate)."""
    ef = intrari["eforturi"]
    return [(fata, abs(float(ef[cap][marime]))) for fata, cap, marime in FETE_SENS[sens]]


def _cap(momente: list[tuple[str, float]], MRd: dict[str, float]) -> float:
    """Factorul maxim admis de capacitățile `MRd` (inf dacă momentele sunt nule; 0 dacă lipsește o capacitate)."""
    k = float("inf")
    for fata, M in momente:
        if M <= TOL:
            continue
        k = min(k, MRd.get(fata, 0.0) / M)
    return k


def grup(g: GrindaProiect, j: int, sens: str) -> str:
    return f"{g.id}:{j}:{sens}"


def analizeaza(pr: Proiect, g: GrindaProiect, reguli=None, etaje: int | None = None,
               limita: float | None = None) -> AnalizaVerticala:
    """Ce s-ar redistribui pentru grinda țintă `g` (cu transferurile ei vechi ignorate)."""
    from .propunere import Reguli
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    etaje = int(reguli.redistribuire_verticala_etaje if etaje is None else etaje)
    limita = float(reguli.redistribuire_verticala_limita if limita is None else limita)
    excluse = str(reguli.redistribuire_verticala_excluse)
    avert = []
    membri = stiva(pr, g, etaje, excluse)
    if exclus(g.etaj, excluse):
        avert.append(f"Etajul {g.etaj} e în infrastructură (sub secțiunea convențională de încastrare): "
                     "redistribuirea nu se aplică (NP 007, 4.1.6 (131)).")
    if not pr.etaje and g.etaj and _cheie_etaj(g.etaj) is None:
        avert.append(f"Ordinea etajelor nu e cunoscută (etajul „{g.etaj}”): reimportă din ETABS.")
    for x, _ in membri:
        dc = {str(d.intrari.get("dc") or "") for d in x.deschideri}
        if not dc <= {"DCH", "DCM"}:
            avert.append(f"{x.etaj}: clasa de ductilitate {', '.join(sorted(dc)) or '—'} – redistribuirea se "
                         "admite doar la DCH / DCM (NP 007, 4.1.6 (131)).")
        if any(r.get("tip") == "perete" for d in x.deschideri for r in (d.reazem_st, d.reazem_dr)):
            avert.append("Grinda reazemă pe pereți (grindă de cuplare) – pentru pereții cuplați "
                         "prevederile sunt în CR 2-1-1.1; principiul e același: suma forțelor tăietoare din grinzile "
                         "de cuplare se păstrează.")
            break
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
                k0 = 1.0 + sum(float(r.get("dk", 0)) for r in inregistrari(intr)
                               if r.get("sens") == sens and r.get("grup") != gr)
                lista.append(Membru(x, dz, sum(M for _, M in mom), k0, _cap(mom, cap_act[x.id][j]),
                                    _cap(mom, cap_max[x.id][j])))
            sensuri.append(_echilibreaza(j, sens, lista, g, limita))
    return AnalizaVerticala(g, etaje, limita, sensuri, list(dict.fromkeys(avert)),
                            [(x.etaj, dz) for x, dz in membri])


def _echilibreaza(j: int, sens: str, lista: list[Membru], g: GrindaProiect, limita: float) -> AnalizaSens:
    tinta = next(m for m in lista if m.grinda is g)
    a = AnalizaSens(j, sens, tinta)
    if tinta.S <= TOL or tinta.cap_max >= tinta.k0 - TOL:
        a.deficit = 0.0  # ținta poate fi armată: nimic de redistribuit
        return a
    k_t = max(int(tinta.cap_max * 1000) / 1000, 0.0)  # rotunjit în jos: MEd,red ≤ MRd,max
    a.deficit = (tinta.k0 - k_t) * tinta.S
    if k_t < 1 - limita - TOL:
        a.ok = False
        a.motiv = (f"momentul ar trebui redus cu {1 - k_t:.0%} (MRd,max / MEd = {tinta.cap_max:.2f}), peste limita "
                   f"de {limita:.0%} – mărește secțiunea")
        tinta.dk = k_t - tinta.k0
        return a
    tinta.dk = k_t - tinta.k0
    for m in lista:
        if m is tinta:
            continue
        sus = min(1 + limita, m.cap_max) - m.k0
        if sus <= TOL:
            a.deficitare.append(m)
            continue
        a.donatori.append(m)
        m_act = max(min(1 + limita, m.cap_act) - m.k0, 0.0)
        a.rezerva_act += m_act * m.S
        a.rezerva_max += sus * m.S
    if not a.donatori:
        a.ok = False
        a.motiv = "nicio grindă aliniată din fereastră nu are rezervă (toate sunt la limită)"
        return a
    if a.rezerva_max < a.deficit - TOL:
        a.ok = False
        a.motiv = (f"rezerva grinzilor aliniate ({a.rezerva_max:.0f} kNm) nu acoperă deficitul "
                   f"({a.deficit:.0f} kNm) – mărește secțiunea")
        return a
    # întâi rezerva armării puse (fără re-armare), apoi până la armarea maximă, proporțional cu rezerva
    rest = a.deficit
    act = {id(m): max(min(1 + limita, m.cap_act) - m.k0, 0.0) for m in a.donatori}
    if a.rezerva_act > TOL:
        f1 = min(1.0, rest / a.rezerva_act)
        for m in a.donatori:
            m.dk = act[id(m)] * f1
        rest -= a.rezerva_act * f1
    if rest > TOL:
        r2 = a.rezerva_max - a.rezerva_act
        for m in a.donatori:
            extra = (min(1 + limita, m.cap_max) - m.k0 - act[id(m)])
            if extra > TOL:
                m.dk += extra * rest / r2
                m.rearmare = True
    return a


# ---------------------------------------------------------------- aplicare


def anuleaza(pr: Proiect, g: GrindaProiect) -> int:
    """Șterge transferurile al căror țintă e `g` din toate grinzile proiectului. Întoarce câte s-au șters."""
    n = 0
    pref = f"{g.id}:"
    for x in pr.grinzi:
        for d in x.deschideri:
            v = inregistrari(d.intrari)
            rest = [r for r in v if not str(r.get("grup", "")).startswith(pref)]
            n += len(v) - len(rest)
            d.intrari["redistribuire_verticala"] = rest or None
    return n


def aplica(pr: Proiect, analiza: AnalizaVerticala) -> list[GrindaProiect]:
    """Scrie transferurile sensurilor reușite. Întoarce grinzile modificate (de recalculat / re-armat)."""
    g = analiza.grinda
    anuleaza(pr, g)
    atinse = {}
    for a in analiza.sensuri:
        if not a.necesar or not a.ok:
            continue
        gr = grup(g, a.deschidere, a.sens)
        for m, rol in [(a.tinta, "cedeaza")] + [(d, "preia") for d in a.donatori]:
            if abs(m.dk) <= 1e-6:
                continue
            intr = m.grinda.deschideri[a.deschidere].intrari
            intr["redistribuire_verticala"] = inregistrari(intr) + [
                {"grup": gr, "sens": a.sens, "dk": round(m.dk, 5), "rol": rol, "tinta": g.etaj,
                 "grinda": g.titlu}]
            atinse[m.grinda.id] = m.grinda
    return list(atinse.values())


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
        L.append(f"   {m.etaj} ({m.dz:+d}): S = {m.S:.0f} kNm, MRd / MEd cu armarea pusă {m.cap_act:.2f}, "
                 f"maxim {m.cap_max:.2f} → factor {m.k:.3f}"
                 + (" (se re-armează)" if m.rearmare else " (armarea pusă ajunge)" if m.dk > 1e-6 else ""))
    for m in a.deficitare:
        L.append(f"   {m.etaj} ({m.dz:+d}): fără rezervă (MRd,max / MEd = {m.cap_max:.2f})")
    return L


def text(an: AnalizaVerticala) -> str:
    L = [f"Redistribuire pe verticală pentru {an.grinda.titlu} / {an.grinda.etaj} (±{an.etaje} etaje, limită "
         f"{an.limita:.0%}; NP 007/2025, 4.1.6)",
         "  grinzi aliniate: " + (", ".join(f"{e} ({dz:+d})" for e, dz in an.fereastra) or "—")]
    for a in an.sensuri:
        L += ["  " + s for s in text_sens(a)]
    L += [f"  ! {w}" for w in an.avertizari]
    if an.necesar:
        L.append("  De verificat: modelul ETABS cu rigidități fisurate (NP 007, 3.4.2.1 (80)); stâlpii / pereții "
                 "de la nodurile grinzilor modificate se dimensionează cu MRd-urile efective ale grinzilor.")
    return "\n".join(L)
