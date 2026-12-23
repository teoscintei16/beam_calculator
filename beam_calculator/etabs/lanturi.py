"""Grinzi continue: legătura dintre detecția din `continuitate` și calculul pe deschideri.

O grindă continuă (lanț) = șir de bare ETABS coliniare, împărțit de reazeme (stâlpi, pereți,
grinzi) în deschideri. Fiecare deschidere se calculează cu algoritmul de grindă simplă; ca date
de intrare se citesc eforturile de la începutul primei bare, de la sfârșitul ultimei și din
stația cea mai apropiată de mijlocul deschiderii (deciziile D2, D3 din docs/etabs_input.md).

Fluxul:
1. `citeste_model_lanturi(sap)` – citește geometria modelului o singură dată (~10 s pe un model mare);
2. `detecteaza(ml)` – lanțurile detectate automat (instant), sau `lant_din_bare(ml, bare)` – lanțul
   compus manual din barele selectate;
3. `citeste_deschidere(sap, ml, lant, index, setari)` → `DateEtabs` pentru deschiderea aleasă.
"""

from __future__ import annotations

import fnmatch
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from . import citire
from .conexiune import EtabsError, unitati
from .continuitate.api import _read
from .continuitate.connection import EtabsSession
from .continuitate.continuity import (
    Chain,
    ChainMember,
    Span,
    Support,
    _belt_on_wall,
    _pair_at_nodes,
    _seq_ends,
    _split_on_wall,
    build_all,
    construieste_portiuni,
    secvente_cu_punti,
)
from .continuitate.geometry import end_on_beam_hits
from .continuitate.models import ModelData, Tolerances
from .eforturi import CititorEforturi, sesiune
from .furnizor import (
    CLASA_ALEASA,
    CLASA_DIN_PROIECT,
    DateEtabs,
    SetariEtabs,
    _diagrama_V_G,
    _eforturi_statii,
    _verifica_combinatii,
    extreme_statii,
    infasuratoare_M,
    pe_reazem,
    text_ductilitate,
)
from ..date_intrare import ClasaDuctilitate
from ..eforturi_reazem import NOD

TOLERANTA_ZONA = 0.01  # m, diferență semnalată între zona rigidă ETABS și cea din detecție
UNGHI_MAX = 45.0  # grade: două bare care se întâlnesc sub un unghi mai mare nu sunt niciodată continue
PERETE_TRAVERSAT_MAX = 3.0  # m: un perete mai lung între două grinzi le desparte (armarea nu mai trece)
IGNORATE_IMPLICIT = ("dummy*",)  # bare de modelare (centuri peste pereți): legături, nu grinzi de calculat


def toleranta(perete_max: float = PERETE_TRAVERSAT_MAX, *, doar_stalpi_pereti: bool = False) -> Tolerances:
    """Toleranțele detecției pentru calculul grinzilor: coliniaritate până la ±45° (clădiri curbe),
    continuitate peste pereții de cel mult `perete_max` m dintre două grinzi."""
    return Tolerances(angle_deg=UNGHI_MAX, wall_max_cross=perete_max,
                      columns_and_short_walls_only=doar_stalpi_pereti)

TIPURI_REAZEM = {
    "column": "stâlp", "wall": "perete", "column+wall": "stâlp + perete", "restraint": "reazem",
    "beam": "grindă", "free": "liber", "none": "—",
}


@dataclass
class ModelLanturi:
    """Geometria modelului (pentru schiță și detecție), citită o singură dată."""

    model: ModelData
    fisier: str = ""
    toleranta: Tolerances = field(default_factory=toleranta)
    ignorate: list[str] = field(default_factory=lambda: list(IGNORATE_IMPLICIT))
    _detectate: tuple | None = None
    _context: tuple | None = None
    _dupa_eticheta: dict | None = None

    def ignorata(self, bara: str) -> bool:
        """Bară de modelare (ex. „dummy”): șablonul se potrivește cu secțiunea sau cu eticheta.
        Poate apărea ca punte peste un perete confirmat; nu intră în calcul și nu este reazem."""
        f = self.model.frames.get(bara)
        if f is None or not self.ignorate:
            return False
        valori = (f.section.lower(), f.label.lower())
        return any(fnmatch.fnmatchcase(v, p.strip().lower()) for p in self.ignorate if p.strip() for v in valori)

    def sectiuni_grinzi(self) -> list[tuple[str, int]]:
        """Secțiunile grinzilor din model, cu numărul de bare (pentru alegerea celor ignorate)."""
        c = Counter(self.model.frames[b].section for b in self.model.beam_names)
        return sorted(c.items(), key=lambda x: x[0].lower())

    def etichete_reale(self, lant: Chain) -> list[str]:
        """Etichetele grinzilor de calculat (fără barele ignorate)."""
        return [self.eticheta(m.frame) for m in lant.members if not self.ignorata(m.frame)]

    def titlu(self, lant: Chain) -> str:
        reale = self.etichete_reale(lant)
        ign = [self.eticheta(m.frame) for m in lant.members if self.ignorata(m.frame)]
        return " + ".join(reale or self.etichete(lant)) + (f" (legate prin {', '.join(ign)})" if ign and reale else "")

    def schimba_perete_max(self, perete_max: float) -> None:
        """Altă limită pentru pereții traversați: detecția se reface la următoarea cerere."""
        self.toleranta = replace(self.toleranta, wall_max_cross=perete_max)
        self._detectate = None

    def etaje_cu_grinzi(self) -> list[str]:
        """Etajele cu grinzi, de sus în jos (ca în ETABS)."""
        cota: dict[str, float] = {}
        for b in self.model.beam_names:
            f = self.model.frames[b]
            cota[f.story] = max(cota.get(f.story, -1e9), f.start[2], f.end[2])
        return sorted(cota, key=lambda e: -cota[e])

    def eticheta(self, bara: str) -> str:
        return self.model.frames[bara].label

    def etichete(self, lant: Chain) -> list[str]:
        return [self.eticheta(m.frame) for m in lant.members]

    def bara(self, eticheta: str, etaj: str) -> str | None:
        """Numele unic ETABS al grinzii cu eticheta dată pe etaj (eticheta + etaj identifică grinda, D5)."""
        if self._dupa_eticheta is None:
            md = self.model
            self._dupa_eticheta = {(md.frames[b].label, md.frames[b].story): b
                                   for b in (*md.belt_names, *md.beam_names)}
        return self._dupa_eticheta.get((eticheta, etaj))


def citeste_model_lanturi(sap, tol: Tolerances | None = None) -> ModelLanturi:
    from .xml import ModelXml

    tol = tol or toleranta()
    if isinstance(sap, ModelXml):
        try:
            return ModelLanturi(sap.model_geometric(tol), str(sap.cale), tol)
        except (KeyError, ValueError) as exc:
            raise EtabsError(f"Geometria din exportul {sap.cale} este incompletă sau invalidă: {exc}") from exc
    sesiune = EtabsSession(sap)
    return ModelLanturi(_read(sesiune, tol), str(sap.GetModelFilename()), tol)


def detecteaza(ml: ModelLanturi, etaj: str | None = None) -> list[Chain]:
    """Lanțurile detectate automat (calculate o dată, apoi din cache), opțional doar pe un etaj."""
    cheie = ml.toleranta, tuple(ml.ignorate)
    if ml._detectate is None or ml._detectate[0] != cheie:
        excluse = {n for n in ml.model.beam_names if ml.ignorata(n)} | set(ml.model.belt_names)
        lanturi, _, _ = build_all(ml.model, ml.toleranta, excluse=excluse)
        ml._detectate = cheie, lanturi
    return [c for c in ml._detectate[1] if etaj is None or c.story == etaj]


def lant_din_bare(ml: ModelLanturi, bare: list[str], fortat: bool = False) -> Chain:
    """Lanțul format din barele alese de utilizator (nume unice ETABS, în orice ordine).

    Barele trebuie să fie grinzi legate cap la cap, sub un unghi de cel mult ±45°. Două grinzi
    despărțite de un perete se leagă prin bara de peste perete (grindă sau centură „dummy”), adăugată
    automat, dacă peretele nu e mai lung decât limita (`toleranta.wall_max_cross`). Reazemele se
    determină față de tot modelul (stâlpi, pereți, grinzile care trec prin noduri), ca la detecție.

    `fortat`: dacă barele nu formează o grindă continuă (unghi, perete lung, bare nelegate, buclă),
    lanțul se compune totuși, pe grupuri (vezi `_lant_fortat`), iar motivul apare ca avertizare.
    Barele care nu sunt grinzi și etajele diferite rămân erori."""
    md = ml.model
    necunoscute = [b for b in bare if b not in md.beam_names]
    if necunoscute:
        raise EtabsError(f"Nu sunt grinzi: {', '.join(ml.eticheta(b) if b in md.frames else b for b in necunoscute)}")
    bare = [b for b in bare if not ml.ignorata(b)]
    if not bare:
        raise EtabsError("Selecția nu conține grinzi de calculat.")
    if len({md.frames[b].story for b in bare}) > 1:
        raise EtabsError("Grinzile selectate sunt pe etaje diferite.")
    alese = list(dict.fromkeys(bare))
    try:
        return _lant_strict(ml, alese)
    except EtabsError as e:
        if not fortat:
            raise
        return _lant_fortat(ml, alese, str(e))


def _lant_strict(ml: ModelLanturi, alese: list[str]) -> Chain:
    md, tol = ml.model, ml.toleranta
    secvente, bucle, avertizari = secvente_cu_punti(md, alese, _punti_peste_pereti(ml, alese), tol)
    explicatii = list(dict.fromkeys(w for b in alese for w in avertizari.get(b, ())))
    if bucle:
        raise EtabsError("Grinzile selectate formează o buclă închisă.")
    if len(secvente) != 1:
        grupuri = [" + ".join(ml.eticheta(b) for b, _ in s) for s in secvente]
        raise EtabsError(
            "Grinzile selectate nu formează o singură grindă continuă (legate cap la cap, sau printr-un perete, "
            f"sub un unghi de cel mult ±{tol.angle_deg:g}°): " + " | ".join(grupuri)
            + (" " + " ".join(explicatii) if explicatii else "")
        )
    seq = secvente[0]
    p0, p1 = _seq_ends(md, seq)
    if (round(p0[0], 3), round(p0[1], 3)) > (round(p1[0], 3), round(p1[1], 3)):
        seq = [(b, not inv) for b, inv in reversed(seq)]  # același sens ca detecția automată

    portiuni, pe_perete = _split_on_wall(md, seq, tol)
    if len(portiuni) != 1:
        lung = max((p.wall_length for p in pe_perete), default=0.0)
        raise EtabsError(
            f"Grinzile sunt despărțite de un perete de {lung:.2f} m, mai lung decât limita de "
            f"{tol.wall_max_cross:.2f} m peste care se consideră că armarea trece: nu formează o grindă continuă."
        )
    seq, fortate = portiuni[0]
    lipsa = [b for b in alese if b not in {x for x, _ in seq}]
    if lipsa:
        raise EtabsError(f"Grinzile {', '.join(ml.eticheta(b) for b in lipsa)} sunt în întregime peste un perete.")

    incident, partener, tee, tee_centuri = _context(ml)
    parti = construieste_portiuni(md, seq, incident, partener, tol, "beam", True, fortate, tee, tee_centuri)
    if len(parti) != 1:
        raise EtabsError("Grinzile selectate traversează un reazem unde continuitatea nu este permisă.")
    lant = parti[0]
    lant.warnings.extend(explicatii)
    lant.id = "+".join(m.frame for m in lant.members)
    return lant


def _lant_fortat(ml: ModelLanturi, alese: list[str], motiv: str) -> Chain:
    """Lanțul cerut de utilizator deși barele nu formează o grindă continuă.

    Barele se împart în grupuri continue (fiecare cu reazemele și deschiderile lui, ca un lanț normal;
    o bară izolată e un grup); grupurile se ordonează de-a lungul direcției principale a selecției și
    se pun cap la cap, cu golurile dintre ele păstrate în abscisă. Motivul pentru care lanțul nu e
    continuu și fiecare legătură forțată apar în avertizări."""
    md, tol = ml.model, ml.toleranta
    alese_set = set(alese)
    secvente, bucle, _ = secvente_cu_punti(md, alese, _punti_peste_pereti(ml, alese), tol)
    in_bucle = {m for bucla in bucle for m in bucla}
    grupuri: list[tuple[list, frozenset]] = []
    for seq in secvente:
        if {b for b, _ in seq} & in_bucle:
            continue  # buclele se rup în bare izolate
        portiuni, _ = _split_on_wall(md, seq, tol)
        grupuri += [(p, f) for p, f in portiuni if any(b in alese_set for b, _ in p)]
    acoperite = {b for p, _ in grupuri for b, _ in p}
    grupuri += [([(b, False)], frozenset()) for b in alese if b not in acoperite]

    # direcția principală: între cele mai depărtate capete ale barelor alese, de la x, y mic la mare
    puncte = [md.frames[b].start for b in alese] + [md.frames[b].end for b in alese]
    a, b_ = max(((p, q) for p in puncte for q in puncte), key=lambda pq: math.dist(pq[0][:2], pq[1][:2]))
    if (round(a[0], 3), round(a[1], 3)) > (round(b_[0], 3), round(b_[1], 3)):
        a, b_ = b_, a
    ux, uy = b_[0] - a[0], b_[1] - a[1]
    norma = math.hypot(ux, uy) or 1.0
    ux, uy = ux / norma, uy / norma

    def proiectie(p) -> float:
        return (p[0] - a[0]) * ux + (p[1] - a[1]) * uy

    orientate = []
    for seq, fortate in grupuri:
        p0, p1 = _seq_ends(md, seq)
        if proiectie(p0) > proiectie(p1) + 1e-9:
            seq = [(b, not inv) for b, inv in reversed(seq)]
            p0, p1 = p1, p0
        orientate.append((min(proiectie(p0), proiectie(p1)), seq, fortate, p0, p1))
    orientate.sort(key=lambda g: g[0])

    incident, partener, tee, tee_centuri = _context(ml)
    lanturi_grup = []
    for _, seq, fortate, _, _ in orientate:
        for lant in construieste_portiuni(md, seq, incident, partener, tol, "beam", True, fortate, tee, tee_centuri):
            traseu = [(m.frame, m.reversed) for m in lant.members]
            lanturi_grup.append((lant, *_seq_ends(md, traseu)))
    avert = [f"Grindă compusă forțat: {motiv}"]
    if len(lanturi_grup) > 1:
        avert.append("Grupuri puse cap la cap: " + " | ".join(
            " + ".join(ml.eticheta(m.frame) for m in c.members) for c, _, _ in lanturi_grup))
    rezultat = _uneste(ml, lanturi_grup, avert)
    rezultat.id = "+".join(m.frame for m in rezultat.members)
    return rezultat


def _uneste(ml: ModelLanturi, grupuri: list, avert: list[str]) -> Chain:
    """Lanțurile grupurilor, unul după altul: abscisele fiecăruia se decalează cu lungimea celor dinainte
    plus golul (distanța în spațiu) până la el."""
    membri, noduri, statii, reazeme, deschideri, zone = [], [], [], [], [], []
    decalaj, capat_anterior = 0.0, None
    for grup, (c, p0, p1) in enumerate(grupuri):
        if capat_anterior is not None:
            gol = math.dist(capat_anterior, p0)
            if gol > 1e-3:
                avert.append(f"Gol de {gol:.2f} m înainte de {ml.eticheta(c.members[0].frame)} (abscisa "
                             f"{decalaj:.2f} m): armarea nu se continuă acolo")
            decalaj += gol
        membri += [replace(m, s0=m.s0 + decalaj, s1=m.s1 + decalaj) for m in c.members]
        noduri += c.nodes
        statii += [s + decalaj for s in c.node_stations]
        reazeme += [replace(r, station=r.station + decalaj) for r in c.supports]
        for d in c.spans:
            deschideri.append(replace(d, index=len(deschideri) + 1, s0=d.s0 + decalaj, s1=d.s1 + decalaj,
                                      face_s0=d.face_s0 + decalaj, face_s1=d.face_s1 + decalaj,
                                      grup_continuu=grup))
        zone += [{**z, "a": z["a"] + decalaj, "b": z["b"] + decalaj} for z in c.wall_zones]
        avert += [w for w in c.warnings if w not in avert]
        decalaj += c.length
        capat_anterior = p1
    c0 = grupuri[0][0]
    return Chain("", c0.kind, c0.story, membri, noduri, statii, reazeme, deschideri, avert, zone, forced=True)


def _context(ml: ModelLanturi):
    """Perechile din noduri și grinzile traversate, pentru tot modelul (calculate o dată)."""
    cheie = ml.toleranta, tuple(ml.ignorate)
    if ml._context is None or ml._context[0] != cheie:
        md, tol = ml.model, ml.toleranta
        reale = [n for n in md.beam_names if not ml.ignorata(n)]
        incident, partener = _pair_at_nodes(md, reale, tol)
        tee: dict[str, list[str]] = defaultdict(list)
        for _f, p, g in end_on_beam_hits(md, reale):
            tee[p].append(g)
        ml._context = cheie, (incident, partener, tee, {})
    return ml._context[1]


def _punti_peste_pereti(ml: ModelLanturi, alese: list[str]) -> list[str]:
    """Barele de peste pereți (grinzi sau centuri) legate de capetele barelor alese, din aproape în aproape."""
    md, tol = ml.model, ml.toleranta
    etaj = md.frames[alese[0]].story
    candidati = [b for b in (*md.beam_names, *md.belt_names)
                 if b not in alese and md.frames[b].story == etaj]
    noduri = {p for b in alese for p in (md.frames[b].p1, md.frames[b].p2)}
    punti: list[str] = []
    gasit = True
    while gasit:
        gasit = False
        for b in candidati:
            f = md.frames[b]
            if b in punti or not ({f.p1, f.p2} & noduri):
                continue
            if not ml.ignorata(b) and b not in md.belt_names and not _belt_on_wall(md, b, tol):
                continue
            punti.append(b)
            noduri |= {f.p1, f.p2}
            gasit = True
    return punti

def deschideri_de_calcul(ml: ModelLanturi, lant: Chain) -> list[Span]:
    """Deschiderile care au cel puțin o grindă de calculat (nu doar bare ignorate)."""
    return [d for d in lant.spans if any(not ml.ignorata(b) for b in d.members)]


def lant_care_contine(lanturi: list[Chain], bara: str) -> Chain | None:
    return next((c for c in lanturi if any(m.frame == bara for m in c.members)), None)


# ---------------------------------------------------------------- reguli pe etichete


def lant_din_etichete(ml: ModelLanturi, etichete: list[str], etaj: str, fortat: bool = True) -> Chain | None:
    """Lanțul unei reguli pe etajul dat: aceleași etichete (numele unice diferă de la etaj la etaj).
    None dacă una din etichete lipsește pe etaj. Regula e decizia utilizatorului, deci implicit lanțul
    se compune și forțat (cu avertizări) dacă barele nu formează acolo o grindă continuă."""
    bare = [ml.bara(e, etaj) for e in etichete]
    if not bare or None in bare:
        return None
    try:
        return lant_din_bare(ml, bare, fortat=fortat)
    except EtabsError:
        return None


def etaje_regula(ml: ModelLanturi, etichete: list[str]) -> list[str]:
    """Etajele pe care există toate etichetele regulii (lanțul se compune, forțat dacă e nevoie)."""
    return [e for e in ml.etaje_cu_grinzi() if lant_din_etichete(ml, etichete, e) is not None]


def lanturi_etaj(ml: ModelLanturi, etaj: str, reguli=()) -> tuple[list[Chain], set[str]]:
    """Lanțurile etajului: cele din reguli (etichetele alese de utilizator), apoi cele detectate automat
    care nu folosesc barele lor. Întoarce și id-urile lanțurilor venite din reguli."""
    din_reguli = [c for r in reguli if (c := lant_din_etichete(ml, list(r), etaj)) is not None]
    folosite = {m.frame for c in din_reguli for m in c.members}
    detectate = [c for c in detecteaza(ml, etaj) if not any(m.frame in folosite for m in c.members)
                 and any(not ml.ignorata(m.frame) for m in c.members)]  # fără lanțuri doar din bare ignorate
    return din_reguli + detectate, {c.id for c in din_reguli}


# ---------------------------------------------------------------- deschideri


def membri_deschidere(lant: Chain, d: Span) -> list[ChainMember]:
    return [m for m in lant.members if m.frame in d.members]


def reazeme_deschidere(lant: Chain, d: Span) -> tuple[Support | None, Support | None]:
    """Reazemul de la începutul și de la sfârșitul deschiderii (None la capătul liber al unei console)."""
    dupa_nod = {s.node: s for s in lant.supports}
    st, dr = dupa_nod.get(d.start_node), dupa_nod.get(d.end_node)
    return (st if st and st.kind not in ("none", "free") else None,
            dr if dr and dr.kind not in ("none", "free") else None)


def in_deschidere(randuri: list[citire.RandEfort], m: ChainMember, s0: float) -> list[citire.RandEfort]:
    """Rândurile unei bare, mutate în abscisa deschiderii (de la începutul ei, în sensul lanțului).

    O bară parcursă J→I (`reversed`) are stațiile numărate de la celălalt capăt și V2 cu semn opus;
    M3 nu își schimbă semnul (axa locală 2 rămâne în sus)."""
    if m.reversed:
        return [replace(r, statie=m.s1 - r.statie - s0, V2=-r.V2) for r in randuri]
    return [replace(r, statie=m.s0 + r.statie - s0) for r in randuri]


def citeste_deschidere(
    sap, ml: ModelLanturi, lant: Chain, index: int, setari: SetariEtabs = SetariEtabs(),
    cititor: CititorEforturi | None = None,
) -> DateEtabs:
    """Datele ETABS pentru deschiderea `index` (1, 2, …) a lanțului, ca pentru o grindă simplă. `cititor`: sesiunea
    de citire a eforturilor, când se citesc mai multe deschideri."""
    from ..proiect import DC_IMPLICIT

    d = next((s for s in lant.spans if s.index == index), None)
    if d is None:
        raise EtabsError(f"Lanțul {lant.id} nu are deschiderea {index}.")
    membri = membri_deschidere(lant, d)
    reali = [m for m in membri if not ml.ignorata(m.frame) and m.frame not in ml.model.belt_names]
    if len(reali) != len(membri):
        excluse = ", ".join(ml.eticheta(m.frame) for m in membri if m not in reali)
        raise EtabsError(f"Deschiderea {index} include bare excluse din calcul ({excluse}). Verifică poziția pereților.")
    eticheta = "+".join(ml.eticheta(m.frame) for m in reali)
    avertizari: list[str] = []
    surse: dict[str, str] = {}

    if d.cantilever:
        avertizari.append("Deschiderea este o consolă: algoritmul de grindă simplă nu se aplică direct.")
    sectiuni = list(dict.fromkeys(m.section for m in reali))
    if len(sectiuni) > 1:
        avertizari.append(
            f"Secțiunea se schimbă în deschidere ({', '.join(sectiuni)}); s-a folosit secțiunea primei bare."
        )

    with unitati(sap):
        primul = citire.obiect_frame(sap, reali[0].frame)
        sectiune = citire.sectiune_dreptunghiulara(sap, primul.sectiune)
        surse["b, h"] = f"ETABS: proprietățile secțiunii „{sectiune.nume}” (T2, T3)"
        surse["L"] = f"detecție: deschiderea {index} a lanțului {ml.titlu(lant)}, între reazeme (axă la axă)"

        dc_uri = {citire.clasa_ductilitate_ec2(sap, m.frame) for m in reali}
        dc, motiv = next(iter(dc_uri))
        presupusa = setari.ductilitate_implicita or DC_IMPLICIT
        if len(dc_uri) > 1:
            avertizari.append(f"Barele deschiderii au clase de ductilitate diferite în ETABS. S-a presupus {presupusa}: "
                              "verific-o.")
            dc = None
        elif dc:
            surse["DC"] = f"ETABS: {motiv}"
        else:
            avertizari.append(text_ductilitate(motiv, presupusa, CLASA_ALEASA if setari.ductilitate_implicita else ""))

        zone = {m.frame: citire.zone_rigide(sap, m.frame) for m in (membri[0], membri[-1])}
        _verifica_combinatii(sap, setari, avertizari)
        seism, grav = [], []
        with sesiune(sap, cititor) as c:
            for m in membri:
                seism += in_deschidere(c.eforturi(m.frame, setari.combinatie_seismica), m, d.s0)
            for m in membri:
                grav += in_deschidere(c.eforturi(m.frame, setari.combinatie_gravitationala), m, d.s0)

    capat_i, capat_j, camp = _eforturi_statii(seism, grav, d.length, avertizari, camp_maxim=setari.camp_maxim)
    surse["eforturi"] = (
        f"ETABS: M3 din „{setari.combinatie_seismica}”, V2 din „{setari.combinatie_gravitationala}”, "
        f"stațiile {capat_i.statie:.3f} m și {capat_j.statie:.3f} m ale deschiderii"
    )

    # zona rigidă ETABS la capetele deschiderii, în sensul lanțului
    zi = zone[membri[0].frame][1 if membri[0].reversed else 0]
    zj = zone[membri[-1].frame][0 if membri[-1].reversed else 1]
    st, dr = reazeme_deschidere(lant, d)
    for capat, z_etabs, z_det in (("început", zi, st.offset_after if st else 0.0),
                                  ("sfârșit", zj, dr.offset_before if dr else 0.0)):
        if abs(z_etabs - z_det) > TOLERANTA_ZONA:
            avertizari.append(
                f"Zona rigidă la {capat}ul deschiderii: ETABS {z_etabs:.3f} m, detecția {z_det:.3f} m "
                "(jumătate din stâlp / porțiunea peste perete). Eforturile sunt luate la stațiile ETABS."
            )
    if zi or zj:
        avertizari.append(
            f"Zone rigide ETABS: început {zi:.3f} m, sfârșit {zj:.3f} m; eforturile de la capete sunt la fața "
            f"reazemului (stațiile {capat_i.statie:.3f} și {capat_j.statie:.3f} m), L = {d.length:.3f} m între reazeme."
        )
    avertizari += [f"Lanț: {w}" for w in lant.warnings]

    return DateEtabs(
        eticheta=eticheta, etaj=lant.story, nume="+".join(m.frame for m in reali), sectiune=sectiune.nume,
        b=sectiune.b * 1000, h=sectiune.h * 1000, L=d.length,
        zona_rigida_i=zi, zona_rigida_j=zj,
        clasa_ductilitate=ClasaDuctilitate(dc) if dc else None,
        combinatii=setari, capat_i=capat_i, capat_j=capat_j, camp=camp,
        surse=surse, avertizari=avertizari, diagrama_V_G=_diagrama_V_G(grav), extreme=extreme_statii(seism, grav),
        infasuratoare_M=infasuratoare_M(seism),
        pe_reazem=pe_reazem(seism, grav, (capat_i, camp, capat_j), d.length, st.offset_after if st else 0.0,
                            dr.offset_before if dr else 0.0),
        ductilitate_presupusa=None if dc else presupusa, ductilitate_motiv="" if dc else motiv,
    )


def descriere_reazem(s: Support | None) -> str:
    if s is None:
        return "capăt liber"
    return TIPURI_REAZEM.get(s.kind, s.kind)


# ---------------------------------------------------------------- proiect


def _reazem_proiect(s: Support | None, spre: str) -> dict:
    """Reazemul pentru schița armării: `spre` = "after" la începutul deschiderii, "before" la sfârșit."""
    if s is None:
        return {"tip": "liber", "zona": 0.0, "dincolo": 0.0}
    zona, dincolo = (s.offset_after, s.offset_before) if spre == "after" else (s.offset_before, s.offset_after)
    return {"tip": descriere_reazem(s), "zona": round(zona, 4), "dincolo": round(dincolo, 4)}


def grinda_din_lant(sap, ml: ModelLanturi, lant: Chain, setari: SetariEtabs = SetariEtabs(),
                    materiale: dict | None = None, cititor: CititorEforturi | None = None):
    """Grinda de proiect pentru lanțul ales: câte o deschidere pentru fiecare deschidere de calcul,
    cu datele citite din ETABS. Armarea și etrierii pornesc de la valorile implicite."""
    from ..proiect import MATERIALE_IMPLICITE, DeschidereProiect, GrindaProiect, date_etabs_ca_dict, intrari_din_etabs

    with sesiune(sap, cititor) as c:
        citite = [(d, citeste_deschidere(sap, ml, lant, d.index, setari, c)) for d in deschideri_de_calcul(ml, lant)]
    deschideri = []
    grup_anterior = None
    for k, (d, de) in enumerate(citite, start=1):
        st, dr = reazeme_deschidere(lant, d)
        intrari = intrari_din_etabs(de)
        if de.ductilitate_presupusa:
            intrari["dc"] = de.ductilitate_presupusa
        deschideri.append(DeschidereProiect(
            index=k, eticheta=de.eticheta, nume=de.nume, intrari=intrari,
            reazem_st=_reazem_proiect(st, "after"), reazem_dr=_reazem_proiect(dr, "before"),
            s0=round(d.s0, 4), etabs=date_etabs_ca_dict(de),
            separata_de_precedenta=grup_anterior is not None and grup_anterior != d.grup_continuu,
        ))
        grup_anterior = d.grup_continuu
    if not deschideri:
        raise EtabsError(f"Lanțul {ml.titlu(lant)} nu are deschideri de calculat (doar bare ignorate).")
    return GrindaProiect(
        titlu=" + ".join(ml.etichete_reale(lant)) or " + ".join(ml.etichete(lant)), etaj=lant.story,
        sursa="etabs", lant_id=lant.id, membri=ml.etichete(lant),
        materiale=dict(materiale or MATERIALE_IMPLICITE), deschideri=deschideri,
        avertizari=list(lant.warnings) + avertizari_sectiune(deschideri), pozitie=pozitie_lant(ml, lant),
    )


def pozitie_lant(ml: ModelLanturi, lant: Chain) -> list | None:
    """Capetele lanțului în plan, în sensul lui: [[x0, y0], [x1, y1]] (m)."""
    try:
        m0, m1 = lant.members[0], lant.members[-1]
        f0, f1 = ml.model.frames[m0.frame], ml.model.frames[m1.frame]
    except (IndexError, KeyError, AttributeError):
        return None
    a = f0.end if m0.reversed else f0.start
    b = f1.start if m1.reversed else f1.end
    return [[round(a[0], 3), round(a[1], 3)], [round(b[0], 3), round(b[1], 3)]]


def avertizari_sectiune(deschideri) -> list[str]:
    """Schimbările de secțiune între deschiderile vecine: la lățimi diferite armătura de pe reazem nu se
    continuă; la înălțimi diferite se continuă doar cea de sus."""
    out = []
    for a, b in zip(deschideri, deschideri[1:]):
        xa, xb = a.intrari, b.intrari
        if abs(float(xa["b"]) - float(xb["b"])) > 1.0:
            out.append(f"Lățimea se schimbă între {a.eticheta} și {b.eticheta} ({xa['b']:g} → {xb['b']:g} mm): "
                       "armătura de pe reazem nu se continuă, fiecare deschidere are armarea ei pe reazem.")
        elif abs(float(xa["h"]) - float(xb["h"])) > 1.0:
            out.append(f"Înălțimea se schimbă între {a.eticheta} și {b.eticheta} ({xa['h']:g} → {xb['h']:g} mm): "
                       "armătura de sus se continuă, cea de jos diferă.")
    return out


def lant_grinda(ml: ModelLanturi, g) -> Chain:
    """Lanțul unei grinzi de proiect, recompus din etichetele ei (numele unice se pot schimba)."""
    reale = [e for e in g.membri if (b := ml.bara(e, g.etaj)) is not None and not ml.ignorata(b)]
    lant = lant_din_etichete(ml, reale or list(g.membri), g.etaj)
    if lant is None:
        raise EtabsError(f"Grinda {g.titlu} / {g.etaj} nu mai poate fi recompusă din model (etichete lipsă sau "
                         "bare care nu mai formează o grindă continuă).")
    return lant


def bare_de_citit(ml: ModelLanturi, lanturi: list[Chain]) -> list[str]:
    """Barele ale căror eforturi le cere `grinda_din_lant` pentru aceste lanțuri (pentru preîncărcare)."""
    return [m.frame for c in lanturi for d in deschideri_de_calcul(ml, c) for m in membri_deschidere(c, d)]


def _pastreaza_ductilitatea(vechi, d, setari: SetariEtabs) -> str:
    """Clasa unei deschideri recitite când ETABS nu o dă. Rămâne cea din proiect dacă a introdus-o utilizatorul, sau
    dacă era presupusă și acum nu se cere alta; altfel, cea presupusă acum. Nota deschiderii spune care."""
    noua, veche = d.etabs["ductilitate_presupusa"], vechi.intrari.get("dc")
    citita = "dc" in (vechi.intrari.get("surse") or {})
    presupusa = veche == (vechi.etabs or {}).get("ductilitate_presupusa")
    if not veche or citita or (presupusa and setari.ductilitate_implicita):
        return noua
    if not presupusa:
        d.etabs["ductilitate_presupusa"] = None
    aleasa = any(CLASA_ALEASA in a for a in (vechi.etabs or {}).get("avertizari", []))
    origine = CLASA_DIN_PROIECT if not presupusa else CLASA_ALEASA if aleasa else ""
    d.etabs["avertizari"] = [
        text_ductilitate(d.etabs["ductilitate_motiv"], veche, origine) if a.startswith("Clasa de ductilitate")
        else a.replace(f"S-a presupus {noua}", f"S-a presupus {veche}" if presupusa else f"Rămâne {veche}, din proiect")
        for a in d.etabs["avertizari"]]
    return veche


def reciteste_grinda(sap, ml: ModelLanturi, g, setari: SetariEtabs = SetariEtabs(),
                     cititor: CititorEforturi | None = None) -> None:
    """Recitește din ETABS geometria, DC și eforturile deschiderilor; armarea și etrierii rămân."""
    from ..proiect import intrari_din_etabs

    nou = grinda_din_lant(sap, ml, lant_grinda(ml, g), setari, g.materiale, cititor)
    if len(nou.deschideri) != len(g.deschideri):
        raise EtabsError(f"Grinda {g.titlu} are acum {len(nou.deschideri)} deschideri în model, "
                         f"nu {len(g.deschideri)}: deschide-o din nou din schiță.")
    for vechi, d in zip(g.deschideri, nou.deschideri):
        dc = _pastreaza_ductilitatea(vechi, d, setari) if d.etabs["ductilitate_presupusa"] else None
        vechi.intrari = intrari_din_etabs(_DateDinDict(d.etabs), vechi.intrari)
        if dc:
            vechi.intrari["dc"] = dc
        vechi.etabs, vechi.reazem_st, vechi.reazem_dr, vechi.s0 = d.etabs, d.reazem_st, d.reazem_dr, d.s0
        vechi.separata_de_precedenta = d.separata_de_precedenta
        if vechi.separata_de_precedenta:
            vechi.rand1_comun_cu_precedenta = False
        vechi.eticheta, vechi.nume, vechi.rezultat = d.eticheta, d.nume, None
    g.lant_id, g.membri, g.avertizari, g.pozitie = nou.lant_id, nou.membri, nou.avertizari, nou.pozitie


class _DateDinDict:
    """`DateEtabs` reconstituit dintr-un dicționar (doar ce folosește `intrari_din_etabs`)."""

    def __init__(self, d: dict):
        from types import SimpleNamespace as NS
        self.b, self.h, self.L = d["b"], d["h"], d["L"]
        self.zona_rigida_i, self.zona_rigida_j = d.get("zona_rigida_i", 0), d.get("zona_rigida_j", 0)
        self.surse = d.get("surse", {})
        self.diagrama_V_G = d.get("diagrama_V_G", ())
        self.pe_reazem = d.get("pe_reazem") or {}
        self.combinatii = NS(eforturi_reazem=(d.get("combinatii") or {}).get("eforturi_reazem", NOD))
        self.capat_i, self.capat_j, self.camp = (NS(**{k: v for k, v in d[c].items() if k in ("statie", "M_max", "M_min", "V_G")})
                                                 for c in ("capat_i", "capat_j", "camp"))
        dc = d.get("clasa_ductilitate")
        self.clasa_ductilitate = ClasaDuctilitate(dc) if dc else None
