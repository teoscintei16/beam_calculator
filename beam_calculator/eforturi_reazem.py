"""Din ce secțiune se iau eforturile de pe reazeme: din nod, de la fața reazemului sau maximul dintre ele.

Bara ETABS se termină în nod, în axul stâlpului sau în interiorul peretelui. Secțiunea critică de pe reazem este la fața
lui (SR EN 1992-1-1, 5.3.2.2 (3)). De obicei momentul din nod e mai mare; peste un perete, unde încărcarea trece treptat
din grindă în perete, poate fi mai mic decât cel de la față.

La citire se păstrează cele trei seturi de valori (`DateEtabs.pe_reazem`), deci alegerea se schimbă fără ETABS. Calculul
folosește numai `intrari["eforturi"]`, unde `aplica` pune setul ales; valorile introduse manual nu se ating.
"""

from __future__ import annotations

from collections import defaultdict

NOD, FATA, MAXIM = "nod", "fata", "maxim"
ALEGERI = {NOD: "din nod", FATA: "de la fața reazemului", MAXIM: "maximul dintre nod și față"}
IMPLICIT = MAXIM  # la proiectele noi; un proiect mai vechi, fără alegere, rămâne pe „nod”
CAPETE = ("I", "camp", "J")
EFORTURI = ("M_max", "M_min", "V_G")
TOLERANTA = 1e-6  # m
PRAG_AVERTIZARE = 0.01  # cu cât poate fi mai mare momentul de la față înainte să apară atenționarea


# ---------------------------------------------------------------- la citire


def variante(seism: list, grav: list, nod: dict, lungime: float, zona_i: float, zona_j: float) -> dict:
    """{alegere: {capăt: {statie, M_max, M_min, V_G, V}}} pentru o deschidere.

    `seism`, `grav`: rândurile ETABS (statie, V2, M3 …) în abscisa deschiderii; `nod`: valorile de la prima și ultima
    stație și din câmp; `zona_i`, `zona_j`: distanța de la nod la fața reazemului. `V`, `V_seism`: forța tăietoare din
    combinațiile momentului, în valoare absolută (vezi `_taietoare`)."""
    x_i, x_j = nod["I"]["statie"], nod["J"]["statie"]
    f_i, f_j = max(x_i, zona_i), min(x_j, lungime - zona_j)
    if f_j - f_i <= TOLERANTA:  # reazemele acoperă toată deschiderea
        return {k: nod for k in ALEGERI}
    fata = {"I": _la_abscisa(seism, grav, f_i, 1) or nod["I"], "J": _la_abscisa(seism, grav, f_j, -1) or nod["J"],
            "camp": _camp(seism, grav, nod["camp"], f_i, f_j)}
    maxim = {c: _extreme(nod[c], fata[c]) for c in ("I", "J")} | {"camp": nod["camp"]}
    return {NOD: nod, FATA: fata, MAXIM: maxim}


def valori(statie: float, seism: list, grav: list) -> dict:
    """Extremele rândurilor date, ca un capăt din `variante`."""
    return {"statie": statie, "M_max": max(r.M3 for r in seism), "M_min": min(r.M3 for r in seism),
            **_taietoare([r.V2 for r in seism], [r.V2 for r in grav])}


def _taietoare(din_moment: list[float], din_grav: list[float]) -> dict:
    """V_G, V = cea mai mare forță din înfășurătoarea momentului și V_seism = cât poate veni din combinațiile seismice.

    Înfășurătoarea are, de obicei, și combinațiile gravitaționale (1.35 G + 1.5 Q), cărora nu li se aplică γ_Rd. Seismul
    intră cu ambele semne, V_G ± V_E, iar extrema opusă lui V_G dă V_E. Un caz care intră în înfășurătoare fără
    încărcările permanente aduce extrema opusă la zero; atunci V_seism e doar o limită superioară."""
    V_G = max(din_grav, key=abs)
    opus = min(din_moment) if V_G > 0 else max(din_moment)
    V, V_E = max(map(abs, din_moment)), max(0.0, V_G - opus if V_G > 0 else opus - V_G)
    return {"V_G": V_G, "V": V, "V_seism": min(V, abs(V_G) + V_E)}


def _extreme(a: dict, b: dict) -> dict:
    """Pe fiecare efort, valoarea mai mare; stația e a momentului negativ mai mare."""
    return {"statie": (a if a["M_min"] <= b["M_min"] else b)["statie"], "M_max": max(a["M_max"], b["M_max"]),
            "M_min": min(a["M_min"], b["M_min"]), "V_G": max(a["V_G"], b["V_G"], key=abs),
            **{k: max(a[k], b[k]) for k in ("V", "V_seism")}}


def _la_abscisa(seism: list, grav: list, x: float, parte: int) -> dict | None:
    """Valorile la abscisa x, privite dinspre deschidere (`parte` = 1: spre dreapta, −1: spre stânga)."""
    m, g = _taie(seism, x, parte), _taie(grav, x, parte)
    if not m or not g:
        return None
    return {"statie": round(x, 6), "M_max": max(M for _, M in m), "M_min": min(M for _, M in m),
            **_taietoare([V for V, _ in m], [V for V, _ in g])}


def _taie(randuri: list, x: float, parte: int) -> list[tuple[float, float]]:
    """(V2, M3) la x pentru fiecare combinație, interpolate în elementul dinspre deschidere: la fața peretelui forța
    tăietoare sare, iar valoarea din perete nu e a grinzii."""
    linii = defaultdict(list)
    for r in randuri:
        linii[r.obiect, r.element, r.caz, r.tip_pas].append((r.statie, r.V2, r.M3))
    out = []
    for puncte in linii.values():
        puncte.sort(key=lambda p: p[0])
        if parte < 0:
            puncte.reverse()
        k = max((i for i, p in enumerate(puncte) if (x - p[0]) * parte >= -TOLERANTA), default=None)
        if k is None or k == len(puncte) - 1:
            continue
        (x1, V1, M1), (x2, V2, M2) = puncte[k], puncte[k + 1]
        t = 0.0 if abs(x - x1) <= TOLERANTA else (x - x1) / (x2 - x1)
        out.append((V1 + (V2 - V1) * t, M1 + (M2 - M1) * t))
    return out


def _camp(seism: list, grav: list, camp: dict, f_i: float, f_j: float) -> dict:
    """Câmpul: stația folosită de la un nod la altul sau, dacă ea cade peste un reazem, maximul dintre fețe."""
    def intre(x: float) -> bool:
        return f_i + TOLERANTA < x < f_j - TOLERANTA

    if intre(camp["statie"]):
        return camp
    libere = [r for r in seism if intre(r.statie)]
    if not libere:
        return camp
    statie = max(libere, key=lambda r: r.M3).statie
    aici = [[r for r in randuri if abs(r.statie - statie) <= TOLERANTA] for randuri in (seism, grav)]
    return valori(statie, *aici) if all(aici) else camp


# ---------------------------------------------------------------- în proiect


def aplica(intrari: dict, etabs: dict | None, alegere: str) -> bool:
    """Pune în `intrari` eforturile din secțiunea aleasă; întoarce dacă s-a schimbat vreo valoare. Cele introduse manual
    (fără sursă ETABS) rămân, la fel deschiderile citite înainte să se păstreze variantele."""
    set_ales = ((etabs or {}).get("pe_reazem") or {}).get(alegere)
    if not set_ales:
        return False
    surse, schimbat = intrari.get("surse") or {}, False
    baza = ((etabs or {}).get("surse") or {}).get("eforturi", "ETABS")
    for c in CAPETE:
        for e in EFORTURI:
            if f"{c}.{e}" in surse:
                schimbat |= intrari["eforturi"][c][e] != set_ales[c][e]
                intrari["eforturi"][c][e] = set_ales[c][e]
                surse[f"{c}.{e}"] = baza if alegere == NOD or c == "camp" else f"{baza}; {ALEGERI[alegere]}"
        intrari["statii"][c] = set_ales[c]["statie"]
    V = {c: {k: set_ales[c][k] for k in ("V", "V_seism")} for c in ("I", "J")}
    schimbat |= intrari.get("V_calcul") != V
    intrari["V_calcul"] = V
    return schimbat


def are_variante(d) -> bool:
    return bool((d.etabs or {}).get("pe_reazem"))


def schimba(pr, alegere: str) -> tuple[list, list]:
    """Trece proiectul pe altă alegere: (grinzile cu eforturi schimbate, grinzile care trebuie recitite din ETABS,
    fiindcă au fost citite fără variante). Redistribuirile și recalculul rămân în seama celui care apelează."""
    from .pachete import actualizeaza_eforturi
    if alegere not in ALEGERI:
        raise ValueError(f"Eforturile de pe reazem: „{alegere}” (variante: {', '.join(ALEGERI)})")
    pr.eforturi_reazem = alegere
    schimbate, de_recitit = [], []
    for g in pr.grinzi:
        if g.sursa != "etabs":
            continue
        if not all(are_variante(d) for d in g.deschideri):
            de_recitit.append(g)
        if any([aplica(d.intrari, d.etabs, alegere) for d in g.deschideri]):  # toate, nu până la prima schimbată
            schimbate.append(g)
    atinse = {g.id for g in schimbate}
    schimbate += [g for g in pr.grinzi if g.pachet and atinse & set(g.surse_pachet) and actualizeaza_eforturi(pr, g)]
    return schimbate, de_recitit


def text_schimbare(schimbate: list, de_recitit: list) -> str:
    """Rezultatul lui `schimba`, după recalcul, în cuvinte."""
    def cate(n: int) -> str:
        return "o grindă" if n == 1 else f"{n} {'grinzi' if n % 100 in range(1, 20) or n == 0 else 'de grinzi'}"
    text = f"Eforturile s-au schimbat la {cate(len(schimbate))}." if schimbate else "Nicio grindă nu și-a schimbat eforturile."
    if de_recitit:
        text += f" Recitește din ETABS {cate(len(de_recitit))}: la import nu s-a păstrat momentul de la fața reazemului."
    return text


def nota_fata(d) -> list[str]:
    """Reazemele unde momentul de la față e mai mare decât cel folosit în calcul."""
    fata, surse = ((d.etabs or {}).get("pe_reazem") or {}).get(FATA), d.intrari.get("surse") or {}
    if not fata:
        return []
    out = []
    for c, nume in (("I", "stânga"), ("J", "dreapta")):
        folosit, la_fata = min(d.intrari["eforturi"][c]["M_min"], 0.0), min(fata[c]["M_min"], 0.0)
        if f"{c}.M_min" in surse and la_fata < folosit * (1 + PRAG_AVERTIZARE) - 0.1:
            out.append(f"reazem {nume}: la fața reazemului momentul este {la_fata:.1f} kNm, iar calculul folosește "
                       f"{folosit:.1f} kNm, din nod (Setări, ETABS: „Momentul pe reazem”)")
    return out
