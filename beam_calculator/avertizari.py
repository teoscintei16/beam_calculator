"""Avertizările proiectului, într-un singur loc, pentru CLI, interfață și raport.

Trei niveluri de gravitate:
- blocant   – deschiderea nu trece verificările sau are date incomplete (verdict NU / date incomplete);
- atentie   – deschiderea trece, dar ceva trebuie privit de proiectant (verdict „OK cu atenționări”): de exemplu
              un pas de etrieri peste limita din P 100-1 (decizia proiectantului: nu blochează verdictul), o
              posibilă grindă de cuplare, armătura în afara regulilor programului, o consolă din ETABS;
- info      – de reținut, fără efect asupra verdictului (zona rigidă ETABS, e implicit …).

Atenționările unei deschideri se calculează odată cu ea și se salvează în `rezultat["atentionari"]`, ca lista
proiectului să le arate fără recalcul. Toate textele se construiesc aici, iar CLI-ul și interfața doar le afișează.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

BLOCANT, ATENTIE, INFO = "blocant", "atentie", "info"
GRAVITATI = (BLOCANT, ATENTIE, INFO)
NUME_GRAVITATE = {BLOCANT: "blocant", ATENTIE: "atenție", INFO: "informativ"}
# stările unei deschideri (sau ale unei grinzi), de la cea mai gravă
NU, CU_ATENTIONARI, OK = "nu", "atentie", "ok"
NUME_STARE = {None: "date incomplete", NU: "NU TRECE", CU_ATENTIONARI: "OK cu atenționări", OK: "OK"}

# avertizările de import ETABS / de lanț care cer atenția proiectantului (restul sunt informative)
_ETABS_ATENTIE = ("Deschiderea este o consolă", "Secțiunea se schimbă", "Barele deschiderii au clase",
                  "Clasa de ductilitate nu")
_LANT_ATENTIE = ("Grindă compusă forțat", "Gol de")
_NUME_SECTIUNI = {"st": "reazem stânga", "jos": "câmp", "dr": "reazem dreapta"}
_NUME_ZONE = {"st": "reazem stânga", "camp": "câmp", "dr": "reazem dreapta"}


@dataclass(frozen=True)
class Avertizare:
    gravitate: str  # blocant | atentie | info
    sursa: str  # calcul | etrieri | armare | etabs | lant
    text: str
    grinda_id: str = ""
    grinda: str = ""
    etaj: str = ""
    deschidere: int | None = None  # indicele deschiderii (0, 1, …); None = toată grinda
    eticheta: str = ""

    def ca_dict(self) -> dict:
        return asdict(self)


def _e_atentie(text: str, prefixe: tuple[str, ...]) -> bool:
    return text.startswith(prefixe)


def reguli_din(reguli=None):
    """Regulile de armare: obiectul Reguli, dicționarul proiectului (`reguli_armare`) sau None / dict gol =
    implicite; un dicționar care nu se poate citi dă tot regulile implicite (ca pragul redistribuirii)."""
    from .propunere.reguli import Reguli
    if isinstance(reguli, Reguli):
        return reguli
    try:
        return Reguli.din_dict(reguli or {})
    except (TypeError, ValueError, KeyError):
        return Reguli()


def limite_etrieri(intrari: dict, r, reguli=None) -> list[str]:
    """Pașii etrierilor față de limite: la reazem min(h/4, 150 / 200, k·Φl,min) (P 100-1/2013, 5.3.4.1.2), în
    câmp 0.75·d (SR EN 1992-1-1, 9.2.2 (6)). Nu blochează verdictul (decizia proiectantului, 07.12.2026)."""
    from .propunere.etrieri import pas_maxim
    s_max, expl = pas_maxim(intrari, reguli_din(reguli))
    date, f = r.date, r.forte_taietoare
    out = []
    reazem = sorted({s.pas for zona in ("I", "J") for s in date.etrieri_in_zona(zona)})
    peste = [p for p in reazem if p > s_max + 1e-9]
    if peste:
        out.append(f"etrieri la reazem: pasul {max(peste):g} mm > pasul maxim din zona critică, {expl} "
                   "(P 100-1/2013, 5.3.4.1.2)")
    if "camp" in f.etrieri_zone:
        camp = sorted({(s.pas_camp or s.pas) for s in date.etrieri_in_zona("camp")})
        if camp and camp[-1] > 0.75 * f.d_min + 1e-9:
            out.append(f"etrieri în câmp: pasul {camp[-1]:g} mm > 0.75·d = {0.75 * f.d_min:.0f} mm "
                       "(SR EN 1992-1-1, 9.2.2 (6))")
    return out


def taiere_din_calcul(intrari: dict, r) -> list[str]:
    """Etrierii de la reazem trebuie să ducă și forța tăietoare din calculul structural, iar pe cea din combinația
    seismică înmulțită cu γ_Rd (P 100-1/2013, 5.3.3.2 (2)). La capătul cu bare înclinate, etrierii preiau jumătate."""
    f, gamma, out = r.forte_taietoare, r.date.gamma_Rd, []
    for c, z, inclinate in (("I", "st", f.inclinate_A), ("J", "dr", f.inclinate_B)):
        v, parte = (intrari.get("V_calcul") or {}).get(c), 2 if inclinate else 1
        capabil = f.etrieri_zone[z]["V_Rd_s"]
        if not v:
            continue
        if v["V"] / parte > capabil + 0.1:
            calcul, nota = f"{v['V']:.1f}", "SR EN 1992-1-1, 6.2.1 (5)"
        elif gamma * v["V_seism"] / parte > capabil + 0.1:
            calcul, nota = f"{gamma:g} · {v['V_seism']:.1f}", "P 100-1/2013, 5.3.3.2 (2)"
            if v["V_seism"] >= v["V"] - 0.1:  # înfășurătoarea nu spune din ce combinație vine
                nota += ", dacă V vine din combinația seismică"
        else:
            continue
        out.append(f"etrieri, {_NUME_ZONE[z]}: V din calculul structural = {calcul}{' / 2' if inclinate else ''} kN > "
                   f"V_Rd,s = {capabil:.1f} kN ({nota})")
    return out


def atentionari_deschidere(g, d, r, reguli=None) -> list[str]:
    """Atenționările deschiderii calculate `r` (RezultatGrinda): nu schimbă verdictul, dar îl fac „OK cu
    atenționări”. Aceeași listă în CLI, interfață și raport."""
    from .eforturi_reazem import nota_fata
    from .proiect import abateri_reguli
    out = taiere_din_calcul(d.intrari, r) + limite_etrieri(d.intrari, r, reguli)
    out += [v.text for v in r.limite if not v.ok and not v.blocheaza]
    if r.cuplare.activa:
        out.append(f"posibilă grindă de cuplare: L₀ = {r.forte_taietoare.L:.2f} m, L₀/h ≤ 3 (pasul 14)")
    out += nota_fata(d)
    out += [f"armare: {a}" for a in abateri_reguli(d.intrari)]
    out += [m for m in r.mesaje if "s-a folosit" in m]  # acoperire sub minim, înlocuită de program
    out += [a for a in (d.etabs or {}).get("avertizari", []) if _e_atentie(a, _ETABS_ATENTIE)]
    return out


def rezultat_deschidere(g, d, r, reguli=None) -> dict:
    """Rezumatul salvat în proiect (`d.rezultat`): cel al calculului, plus atenționările."""
    from .proiect import rezumat
    out = rezumat(r)
    out["atentionari"] = atentionari_deschidere(g, d, r, reguli)
    return out


def stare(rezultat: dict | None) -> str | None:
    """None (date incomplete / necalculată), „nu”, „atentie” (OK cu atenționări) sau „ok”."""
    if rezultat is None:
        return None
    if not rezultat.get("ok"):
        return NU
    return CU_ATENTIONARI if rezultat.get("atentionari") else OK


def stare_grinda(g) -> str | None:
    """Starea grinzii: cea mai gravă dintre deschideri; „atentie” și pentru avertizările de lanț importante."""
    stari = [stare(d.rezultat) for d in g.deschideri]
    if not stari:
        return None
    if NU in stari:
        return NU
    if None in stari:
        return None
    if CU_ATENTIONARI in stari or any(_e_atentie(a, _LANT_ATENTIE) for a in g.avertizari):
        return CU_ATENTIONARI
    return OK


def _blocante(rez: dict) -> list[str]:
    """De ce nu trece deschiderea, din rezumatul salvat."""
    out = []
    for k, s in (rez.get("sectiuni") or {}).items():
        if s.get("ok") or (s.get("redistribuire") or {}).get("ok"):
            continue
        raport = s.get("raport")
        if raport is not None and raport < 1:
            out.append(f"{_NUME_SECTIUNI.get(k, k)}: M_Rd / M_Ed = {raport:.3f} < 1")
        else:
            out.append(f"{_NUME_SECTIUNI.get(k, k)}: ρ = {s.get('rho', 0):.4f} < ρ_min = {s.get('rho_min', 0):.4f}")
    if rez.get("ok_completare") is False:
        out.append("câmp: armătura de jos sub 50 % din cea de la reazeme (pasul 7.3)")
    if rez.get("ok_etrieri") is False:
        for z, v in (rez.get("etrieri_zone") or {}).items():
            if v.get("V_Rd_s", 0) + 1e-9 < v.get("V_etr", 0):
                out.append(f"etrieri, {_NUME_ZONE.get(z, z)}: V_Rd,s = {v['V_Rd_s']:.1f} kN < V_etr = "
                           f"{v['V_etr']:.1f} kN")
    if rez.get("ok_inclinate") is False:
        out.append(f"bare înclinate necesare: A_si = {rez.get('Asi_eff') or 0:.0f} / {rez.get('Asi_nec') or 0:.0f} "
                   "mm² pe direcție")
    if rez.get("ok_ductilitate") is False:
        out.append("ductilitate insuficientă pentru redistribuirea reazem → câmp (SR EN 1992-1-1, 5.5 (4))")
    out += rez.get("limite_depasite") or []
    return out or ["verificări neîndeplinite"]


def avertizari_proiect(pr, grinzi=None) -> list[Avertizare]:
    """Toate avertizările, din rezultatele salvate ale deschiderilor (calculate înainte de CLI sau interfață), de
    la cele blocante la cele informative, în ordinea grinzilor."""
    from .date_intrare import DateInvalide, valideaza
    from .proiect import date_deschidere
    out: list[Avertizare] = []
    for g in (pr.grinzi if grinzi is None else grinzi):
        comun = {"grinda_id": g.id, "grinda": g.titlu, "etaj": g.etaj}
        for a in g.avertizari:
            out.append(Avertizare(ATENTIE if _e_atentie(a, _LANT_ATENTIE) else INFO, "lant", a, **comun))
        for i, d in enumerate(g.deschideri):
            loc = {**comun, "deschidere": i, "eticheta": f"D{d.index} · {d.eticheta}"}
            rez = d.rezultat
            if rez is None:
                try:
                    valideaza(date_deschidere(d, g.materiale, d.eticheta))
                    erori = ["necalculată"]
                except DateInvalide as e:
                    erori = [f"date incomplete: {x}" for x in e.erori]
                out += [Avertizare(BLOCANT, "calcul", t, **loc) for t in erori]
            elif not rez.get("ok"):
                out += [Avertizare(BLOCANT, "calcul", t, **loc) for t in _blocante(rez)]
            atentie = list((rez or {}).get("atentionari") or [])
            for t in atentie:
                sursa = ("etrieri" if t.startswith("etrieri") else "armare" if t.startswith("armare")
                         else "etabs" if _e_atentie(t, _ETABS_ATENTIE) else "calcul")
                out.append(Avertizare(ATENTIE, sursa, t, **loc))
            for t in (d.etabs or {}).get("avertizari", []):
                if t not in atentie and t.removeprefix("Lanț: ") not in g.avertizari:  # o dată, la grindă
                    out.append(Avertizare(INFO, "etabs", t, **loc))
            for t in (rez or {}).get("mesaje") or []:
                if t not in atentie:
                    out.append(Avertizare(INFO, "calcul", t, **loc))
    ordine = {k: n for n, k in enumerate(GRAVITATI)}
    return sorted(out, key=lambda a: ordine[a.gravitate])  # sortare stabilă: grinzile își păstrează ordinea
