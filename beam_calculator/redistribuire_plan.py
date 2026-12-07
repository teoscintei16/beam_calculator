"""Redistribuirea în plan a momentelor din seism între grinzile paralele de pe același etaj.

Opțiune a regulilor (`Reguli.redistribuire_plan`, implicit **oprită**), grupul „Redistribuire în plan”. Ca la
redistribuirea pe verticală (P 100-1/2013, 5.2.3.3.2 (6)–(7)): o grindă care nu se poate arma cedează o parte din
momentul din seism, iar grinzile cu rezervă de pe același etaj, **paralele** cu ea (aceeași direcție în plan, deci
aceeași direcție seismică), îl preiau. Suma S = |M_I| + |M_J| pe sensul seismic (∝ forța tăietoare din seism a
grinzilor, deci partea de forță tăietoare de etaj preluată de grinzile pe direcția respectivă) se păstrează:
Σ (k − 1)·S = 0.

- paralele = același etaj, direcțiile capetelor (salvate la import, `GrindaProiect.pozitie`) la cel mult `unghi`
  grade; fără coordonate grinzile nu se pot compara (avertizare: recitește din ETABS);
- sensul seismic: sensul „J” al unei grinzi (moment negativ la J) corespunde seismului în sensul grinzii; o grindă
  paralelă orientată invers participă cu sensul opus;
- fiecare deschidere a grinzilor paralele e un donator separat (factorul ei pe sens); limita `limita` (implicit
  5 %) se măsoară față de factorul celorlalte redistribuiri (pe verticală) – se adună, fiecare cu limita ei; toate,
  cu reazem → câmp, reduc un moment de reazem cel mult cu `reducere_max` (20 %);
- transferurile se scriu tot în `intrari["redistribuire_verticala"]`, cu `"tip": "plan"` și grupul
  `plan-<id>:<j>:<sens>`; factorul unui sens e produsul aditiv al tuturor (vezi `redistribuire_verticala.factor`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import redistribuire_verticala as rv
from .proiect import GrindaProiect, Proiect

TIP = "plan"
PREFIX = "plan-"
OPUS = {"J": "I", "I": "J"}


@dataclass
class Setari:
    activa: bool = False
    limita: float = 0.05
    unghi: float = 5.0  # grade
    armare_pusa_intai: bool = True
    rearmare: bool = True
    reducere_max: float = rv.REDUCERE_MAXIMA
    excluse: str = "S*"

    @classmethod
    def din_reguli(cls, reguli) -> "Setari":
        return cls(
            activa=bool(getattr(reguli, "redistribuire_plan", False)),
            limita=min(float(getattr(reguli, "redistribuire_plan_limita", 0.05)), rv.LIMITA_MAXIMA),
            unghi=float(getattr(reguli, "redistribuire_plan_unghi", 5.0)),
            armare_pusa_intai=bool(getattr(reguli, "redistribuire_verticala_armare_pusa_intai", True)),
            rearmare=bool(getattr(reguli, "redistribuire_plan_rearmare", True)),
            reducere_max=float(getattr(reguli, "redistribuire_reducere_maxima", rv.REDUCERE_MAXIMA)),
            excluse=str(getattr(reguli, "redistribuire_verticala_excluse", "S*")),
        )


# ---------------------------------------------------------------- geometrie


def directie(g: GrindaProiect) -> tuple[float, float] | None:
    """Versorul grinzii în plan (de la primul la ultimul capăt), din coordonatele salvate la import."""
    try:
        (x0, y0), (x1, y1) = g.pozitie
        L = math.hypot(x1 - x0, y1 - y0)
    except (TypeError, ValueError):
        return None
    return ((x1 - x0) / L, (y1 - y0) / L) if L > 1e-6 else None


def paralele(pr: Proiect, g: GrindaProiect, s: Setari | None = None) -> list[tuple[GrindaProiect, int]]:
    """Grinzile de pe etajul lui `g`, paralele cu ea (fără ea): (grinda, +1 același sens / −1 sens opus)."""
    s = s or Setari()
    u = directie(g)
    if u is None:
        return []
    cos_min = math.cos(math.radians(s.unghi)) - 1e-9
    out = []
    for x in pr.grinzi:
        if x is g or x.etaj != g.etaj:
            continue
        v = directie(x)
        if v is None:
            continue
        c = u[0] * v[0] + u[1] * v[1]
        if abs(c) >= cos_min:
            out.append((x, 1 if c > 0 else -1))
    return out


# ---------------------------------------------------------------- analiza


@dataclass
class AnalizaPlan:
    grinda: GrindaProiect
    setari: Setari
    sensuri: list[rv.AnalizaSens]
    avertizari: list[str]
    paralele: list[tuple[str, int]] = field(default_factory=list)  # (titlu, ±1)

    @property
    def necesar(self) -> bool:
        return any(a.necesar for a in self.sensuri)

    @property
    def ok(self) -> bool:
        return all(a.ok for a in self.sensuri if a.necesar)

    @property
    def aplicabil(self) -> bool:
        return self.necesar and (self.ok or any(a.partial and a.ok for a in self.sensuri))


class _SetariEchilibru:
    """Ce folosește algoritmul comun (`redistribuire_verticala._incearca` / `_aloca`): fără cascadă, proporțional."""

    def __init__(self, s: Setari):
        self.armare_pusa_intai = s.armare_pusa_intai
        self.ordine = rv.ORDINI[0]
        self.etaje = 0


def grup(g: GrindaProiect, j: int, sens: str) -> str:
    return PREFIX + rv.grup(g, j, sens)


def analizeaza(pr: Proiect, g: GrindaProiect, reguli=None, setari: Setari | None = None,
               partial: bool = False) -> AnalizaPlan:
    """Ce s-ar redistribui în plan pentru grinda țintă `g` (cu transferurile ei în plan vechi ignorate). Nu modifică
    proiectul. `partial` (ordinea automată): ținta cedează cât permit limita și rezerva, chiar dacă nu ajunge."""
    from .propunere import Reguli
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    s = setari or Setari.din_reguli(reguli)
    avert = []
    if rv.exclus(g.etaj, s.excluse):
        avert.append(f"Etajul {g.etaj} e exclus (infrastructura, sub secțiunea convențională de încastrare): "
                     "redistribuirea nu se aplică.")
    if directie(g) is None:
        avert.append("Grinda nu are poziția în plan salvată (proiect mai vechi sau introdusă manual): recitește-o "
                     "din ETABS ca să se găsească grinzile paralele.")
    par = paralele(pr, g, s)
    if directie(g) is not None and not par:
        avert.append(f"Nicio grindă paralelă pe etajul {g.etaj} în proiect: creează pachetele de calcul pentru tot "
                     "etajul (butonul din schiță).")
    fara_poz = [x.titlu for x in pr.grinzi if x is not g and x.etaj == g.etaj and directie(x) is None]
    if fara_poz:
        avert.append(f"Fără poziție în plan (nu se pot compara): {', '.join(fara_poz[:8])}"
                     + (" …" if len(fara_poz) > 8 else ""))
    cap_max = {x.id: rv.capacitate_maxima(x, reguli) for x in [g] + [p for p, _ in par]}
    cap_act = {x.id: rv.capacitate_actuala(x) for x in [g] + [p for p, _ in par]}
    se = _SetariEchilibru(s)
    sensuri = []
    for j in range(len(g.deschideri)):
        for sens in rv.SENSURI:
            gr = grup(g, j, sens)
            lista = [rv.membru(g, j, sens, gr, TIP, s.limita, cap_act[g.id][j], cap_max[g.id][j], s.reducere_max,
                               eticheta=f"{g.titlu} D{j + 1}", rearmata=partial)]
            for x, semn in par:
                sx = sens if semn > 0 else OPUS[sens]
                for jx in range(len(x.deschideri)):
                    lista.append(rv.membru(x, jx, sx, gr, TIP, s.limita, cap_act[x.id][jx], cap_max[x.id][jx],
                                           s.reducere_max, eticheta=f"{x.titlu} D{jx + 1}"
                                           + (" (orientată invers)" if semn < 0 else "")))
            sensuri.append(rv._echilibreaza(j, sens, lista, g, se, partial))
    return AnalizaPlan(g, s, sensuri, list(dict.fromkeys(avert)), [(x.titlu, semn) for x, semn in par])


# ---------------------------------------------------------------- aplicare


def are_transferuri(pr: Proiect, g: GrindaProiect) -> bool:
    return any(rv._origine(r.get("grup", "")) == PREFIX + g.id
               for x in pr.grinzi for d in x.deschideri for r in rv.inregistrari(d.intrari))


def anuleaza(pr: Proiect, g: GrindaProiect) -> list[GrindaProiect]:
    """Șterge transferurile în plan cu ținta `g`. Întoarce grinzile atinse."""
    return rv._sterge(pr, {PREFIX + g.id})


def aplica(pr: Proiect, an: AnalizaPlan) -> list[GrindaProiect]:
    return rv.scrie(pr, an.grinda, an.sensuri, TIP, PREFIX)


def aplica_si_rearmeaza(pr: Proiect, an: AnalizaPlan, reguli=None) -> list[tuple[GrindaProiect, str]]:
    """`aplica`, apoi (cu `Setari.rearmare`) propune și aplică armarea grinzilor atinse."""
    from .propunere import Reguli
    from .propunere import aplica as aplica_armarea
    from .propunere import propune
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    out = []
    for x in aplica(pr, an):
        if not an.setari.rearmare:
            out.append((x, "—"))
            continue
        p = propune(x, reguli)
        if p.ok:
            aplica_armarea(x, p.solutie)
        out.append((x, p.status))
    return out


# ---------------------------------------------------------------- text


def text_sens(a: rv.AnalizaSens) -> list[str]:
    nume = f"D{a.deschidere + 1}, sensul „{a.sens}” (moment negativ la {a.sens})"
    if not a.necesar:
        return [f"{nume}: armarea încape, nu e nevoie de redistribuire."]
    t = a.tinta
    L = [f"{nume}: MRd,max / MEd = {t.cap_max:.3f} → factor {t.k:.3f} (cedează {-(t.k - t.k0) * t.S:.0f} kNm din "
         f"S = {t.S:.0f} kNm)" + (" – parțial, cât permit limita și rezerva" if a.partial and a.ok else "")]
    if not a.ok:
        L.append(f"   ✘ nu se poate: {a.motiv}")
    for m in a.donatori:
        if m.dk > 1e-6:
            L.append(f"   {m.etaj}: S = {m.S:.0f} kNm, MRd / MEd maxim {m.cap_max:.2f} → factor {m.k:.3f}"
                     + (" (se re-armează)" if m.rearmare else " (armarea pusă ajunge)"))
    nefolosite = [m for m in a.donatori if m.dk <= 1e-6]
    if nefolosite:
        L.append(f"   {len(nefolosite)} alte deschideri paralele cu rezervă, nefolosite")
    return L


def text(an: AnalizaPlan) -> str:
    s = an.setari
    L = [f"Redistribuire în plan pentru {an.grinda.titlu} / {an.grinda.etaj} (limită {s.limita:.0%}, paralele la "
         f"±{s.unghi:g}°, reducere combinată ≤ {s.reducere_max:.0%})",
         "  grinzi paralele: " + (", ".join(t + (" (inversă)" if semn < 0 else "") for t, semn in an.paralele) or "—")]
    for a in an.sensuri:
        L += ["  " + x for x in text_sens(a)]
    L += [f"  ! {w}" for w in an.avertizari]
    if an.necesar:
        L.append("  " + rv.NOTA_VERIFICARI)
    return "\n".join(L)
