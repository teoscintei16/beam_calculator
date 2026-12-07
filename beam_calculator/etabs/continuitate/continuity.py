"""Detectie grinzi continue, reazeme si deschideri. Logica pura (fara ETABS)."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from itertools import groupby

from .geometry import end_on_beam_hits
from .models import COLUMN, Frame, ModelData, Tolerances, warn
from .walls import Zone, chain_zones, shell_intervals, walls_at_point


@dataclass
class ChainMember:
    frame: str
    section: str
    reversed: bool                 # True daca I->J e opus sensului lantului
    s0: float                      # abscisa la inceputul membrului [m]
    s1: float
    depth: float | None = None
    width: float | None = None


@dataclass
class Support:
    node: str
    station: float                 # abscisa pe lant [m]
    kind: str                      # column | wall | column+wall | restraint | beam | free | none
    offset_before: float = 0.0     # zona rigida (stalp / portiune peste perete) spre inceputul lantului [m]
    offset_after: float = 0.0      # ... spre sfarsitul lantului [m]
    elements: list[str] = field(default_factory=list)
    fixed_end: bool = False        # True: capat incastrat in perete (inclusiv perete cu centura/dummy)


@dataclass
class Span:
    index: int
    start_node: str
    end_node: str
    s0: float                      # abscise axa-la-axa
    s1: float
    length: float
    face_s0: float                 # abscise la fata reazemelor
    face_s1: float
    clear_length: float
    cantilever: bool
    members: list[str]
    sections: list[str]
    section_change: bool
    grup_continuu: int = 0        # deschiderile din lanțuri forțate pot aparține unor grupuri distincte


@dataclass
class OnWall:
    """Portiune de grinda situata peste un perete lung (fara continuitate / fara deschidere)."""
    frames: list[str]
    sections: list[str]
    story: str
    length: float
    wall_length: float


@dataclass
class Chain:
    id: str
    kind: str                      # beam | belt
    story: str
    members: list[ChainMember]
    nodes: list[str]
    node_stations: list[float]
    supports: list[Support]
    spans: list[Span]
    warnings: list[str] = field(default_factory=list)
    wall_zones: list[dict] = field(default_factory=list)
    forced: bool = False           # compus fortat de utilizator, desi barele nu formeaza o grinda continua

    @property
    def length(self) -> float:
        return self.node_stations[-1]

    @property
    def continuity(self) -> str:
        return "single_span" if len(self.spans) == 1 else "continuous"


# ---------------------------------------------------------------- pereche in nod
def _away_dir(f: Frame, end: str):
    d = f.direction
    return d if end == "I" else tuple(-c for c in d)


def _pair_at_nodes(model: ModelData, beams: list[str], tol: Tolerances, punti=frozenset()):
    incident: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for b in beams:
        f = model.frames[b]
        incident[f.p1].append((b, "I"))
        incident[f.p2].append((b, "J"))

    partner: dict[tuple[str, str], tuple[str, str]] = {}
    cos_lim = -math.cos(math.radians(tol.angle_deg))
    for node, items in incident.items():
        if len(items) < 2:
            continue
        cands = []
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                (a, ea), (b, eb) = items[i], items[j]
                fa, fb = model.frames[a], model.frames[b]
                if (ea == "I" and fa.release_i) or (ea == "J" and fa.release_j):
                    continue
                if (eb == "I" and fb.release_i) or (eb == "J" and fb.release_j):
                    continue
                da, db = _away_dir(fa, ea), _away_dir(fb, eb)
                dot = sum(x * y for x, y in zip(da, db))
                if dot <= cos_lim:
                    cands.append((dot, items[i], items[j]))
        cands.sort(key=lambda c: (c[1][0] in punti or c[2][0] in punti, c[0]))
        used = set()
        for dot, x, y in cands:
            if x in used or y in used:
                continue
            partner[x] = y
            partner[y] = x
            used.update((x, y))
    return incident, partner


# ---------------------------------------------------------------- lanturi
def _build_member_chains(beams, partner):
    """Intoarce liste de (grinda, flip) ordonate; flip=True => parcurs J->I."""
    visited: set[str] = set()
    out, loops = [], []
    for b in beams:
        if b in visited:
            continue
        visited.add(b)
        seq = [(b, False)]
        closed = False
        cur, exit_end = b, "J"                    # inainte
        while True:
            p = partner.get((cur, exit_end))
            if p is None:
                break
            nb, entered = p
            if nb == b:
                closed = True
                break
            if nb in visited:
                break
            visited.add(nb)
            flip = entered == "J"
            seq.append((nb, flip))
            cur, exit_end = nb, ("I" if flip else "J")
        cur, entry_end = b, "I"                   # inapoi
        while not closed:
            p = partner.get((cur, entry_end))
            if p is None:
                break
            pb, pend = p                           # pb iese prin capatul pend
            if pb == b or pb in visited:
                break
            visited.add(pb)
            flip = pend == "I"
            seq.insert(0, (pb, flip))
            cur, entry_end = pb, ("J" if flip else "I")
        if closed:
            loops.append([m for m, _ in seq])
        out.append(seq)
    return out, loops


def _depth(model: ModelData, frame: Frame) -> float:
    sec = model.sections.get(frame.section)
    return (sec.depth or 0.0) if sec else 0.0


def column_half_extent(model: ModelData, f: Frame, d_xy, warnings) -> float:
    """Jumatate din dimensiunea stalpului paralela cu directia d_xy a grinzii."""
    sec = model.sections.get(f.section)
    if sec is None or sec.depth is None:
        warn(warnings, "column_section_unknown", "Dimensiunea stalpului nu a putut fi citita; offset 0", [("frame", f.name)])
        return 0.0
    if sec.kind == "circle":
        return sec.depth / 2
    a = math.radians(f.angle)
    # CORECTAT față de sursă: în ETABS adâncimea T3 e măsurată pe axa locală 2, lățimea T2 pe axa 3
    # (sursa le inversa: la B57 / P, stâlp ST40x120 rotit 90°, dădea 0.60 m în loc de 0.20 m ca ETABS)
    u = (math.cos(a), math.sin(a))             # axa locala 2 (adancime T3)
    v = (-math.sin(a), math.cos(a))            # axa locala 3 (latime T2)
    du = abs(d_xy[0] * u[0] + d_xy[1] * u[1])
    dv = abs(d_xy[0] * v[0] + d_xy[1] * v[1])
    lim = []
    if du > 1e-9:
        lim.append(sec.depth / 2 / du)
    if dv > 1e-9:
        lim.append((sec.width or 0.0) / 2 / dv)
    return min(lim) if lim else 0.0


def perete_transversal(w, xyz, d_xy, tol) -> tuple[float, float] | None:
    """Porțiunea de grindă din grosimea unui perete pe care grinda îl traversează (perpendicular sau oblic), în
    lungul grinzii, de la nod spre începutul și spre sfârșitul lanțului: (înainte, după) [m]. None dacă peretele e
    în lungul grinzii (atunci porțiunea vine din zonele de perete) sau dacă nu i se cunoaște poziția.

    Amprenta peretelui în plan e fâșia |n·p − c| ≤ t/2 (n = normala planului): grinda P + λ·d o străbate pentru
    λ între (−t/2 − δ)/k și (t/2 − δ)/k, cu δ = n·P − c și k = n·d. Lumina se măsoară până la fața peretelui."""
    if not w.points or w.thickness <= 0:
        return None
    n = (-w.direction[1], w.direction[0])
    k = n[0] * d_xy[0] + n[1] * d_xy[1]
    if abs(k) <= tol.wall_parallel_sin:
        return None
    delta = n[0] * (xyz[0] - w.points[0][0]) + n[1] * (xyz[1] - w.points[0][1])
    l1, l2 = sorted(((-w.thickness / 2 - delta) / k, (w.thickness / 2 - delta) / k))
    if l1 > tol.eps or l2 < -tol.eps:
        return None  # nodul nu e în grosimea peretelui
    return max(0.0, -l1), max(0.0, l2)


def _unit_xy(d):
    L = math.hypot(d[0], d[1])
    return (d[0] / L, d[1] / L) if L > 1e-12 else (1.0, 0.0)


def _end_xyz(f: Frame, end: str):
    return f.start if end == "I" else f.end


def _seq_ends(model, seq):
    """Coordonatele primului si ultimului nod ale unei secvente orientate."""
    (b0, r0), (b1, r1) = seq[0], seq[-1]
    f0, f1 = model.frames[b0], model.frames[b1]
    return (f0.end if r0 else f0.start), (f1.start if r1 else f1.end)


def _node_start(model, item):
    f = model.frames[item[0]]
    return f.p2 if item[1] else f.p1


def _node_end(model, item):
    f = model.frames[item[0]]
    return f.p1 if item[1] else f.p2


def _node_xyz(model, seq, i):
    """Coordonatele nodului i al unei secvente orientate (i = 0..n)."""
    if i == 0:
        return _seq_ends(model, seq)[0]
    b, rev = seq[i - 1]
    f = model.frames[b]
    return f.start if rev else f.end


def _belt_on_wall(model: ModelData, belt: str, tol: Tolerances) -> bool:
    cache = model.__dict__.setdefault("_belt_on_wall", {})
    if belt not in cache:
        f = model.frames[belt]
        L = f.length
        ov = 0.0
        for a, b in shell_intervals(model, f.start, f.end, tol):
            ov += max(0.0, min(b, L) - max(a, 0.0))
        cache[belt] = L > 0 and ov >= tol.wall_member_frac * L
    return cache[belt]


def perete_traversabil(lungime: float, tol: Tolerances) -> bool:
    if tol.columns_and_short_walls_only:
        return lungime < tol.wall_max_cross - tol.eps
    return lungime <= tol.wall_max_cross + tol.eps


def motiv_punte(model: ModelData, nume: str, tol: Tolerances) -> str:
    """O bară exclusă poate traversa numai o zonă de perete shell care o acoperă integral."""
    f = model.frames[nume]
    L = f.length
    zone = [(a, b) for a, b in shell_intervals(model, f.start, f.end, tol)
            if min(b, L) - max(a, 0) > tol.eps]
    if not zone:
        return f"{f.label} traversează {L:.2f} m fără perete"
    integrale = [b - a for a, b in zone if a <= tol.wall_gap_tol and b >= L - tol.wall_gap_tol]
    if not integrale:
        return f"{f.label} nu este acoperită integral de perete"
    lungime = max(L, *integrale)
    if not perete_traversabil(lungime, tol):
        return (f"{f.label} traversează un perete de {lungime:.2f} m, "
                f"mai lung decât limita de {tol.wall_max_cross:.2f} m" if lungime > tol.wall_max_cross + tol.eps
                else f"{f.label} traversează {lungime:.2f} m și atinge pragul exclusiv de {tol.wall_max_cross:.2f} m")
    return ""


def secvente_cu_punti(model: ModelData, grinzi: list[str], punti: list[str], tol: Tolerances):
    """Secvențe de grinzi reale, legate doar de punți interioare cu perete confirmat."""
    motive = {n: motiv_punte(model, n, tol) for n in punti}
    reale = set(grinzi)
    _, perechi_initiale = _pair_at_nodes(model, grinzi + punti, tol, set(punti))
    initiale, _ = _build_member_chains(grinzi + punti, perechi_initiale)
    avertizari = defaultdict(list)

    def avertizeaza(grupuri, i, motiv):
        inainte = grupuri[i - 1][1][-1][0] if i else None
        dupa = grupuri[i + 1][1][0][0] if i < len(grupuri) - 1 else None
        if inainte and dupa:
            a, b = model.frames[inainte].label, model.frames[dupa].label
            mesaj = f"{a}–{b} separate. {motiv}."
        else:
            mesaj = f"Bară exclusă la capătul lanțului. {motiv}."
        for n in (inainte, dupa):
            if n and mesaj not in avertizari[n]:
                avertizari[n].append(mesaj)

    for seq in initiale:
        grupuri = [(k, list(v)) for k, v in groupby(seq, key=lambda x: x[0] in reale)]
        for i, (real, grup) in enumerate(grupuri):
            if not real and (motiv := next((motive[n] for n, _ in grup if motive[n]), "")):
                avertizeaza(grupuri, i, motiv)

    admise = [n for n in punti if not motive[n]]
    _, perechi = _pair_at_nodes(model, grinzi + admise, tol, set(admise))
    secvente, bucle = _build_member_chains(grinzi + admise, perechi)
    rezultat = []
    for seq in secvente:
        grupuri = [(k, list(v)) for k, v in groupby(seq, key=lambda x: x[0] in reale)]
        parte = []
        for i, (real, grup) in enumerate(grupuri):
            if real:
                parte.extend(grup)
            elif 0 < i < len(grupuri) - 1:
                parcurs = sum(model.frames[n].length for n, _ in grup)
                if perete_traversabil(parcurs, tol):
                    parte.extend(grup)
                else:
                    avertizeaza(grupuri, i, f"Traversarea cumulată de {parcurs:.2f} m depășește pragul admis")
                    rezultat.append(parte)
                    parte = []
        if parte:
            rezultat.append(parte)
    return rezultat, bucle, avertizari


# ---------------------------------------------------------------- construire
def build_all(model: ModelData, tol: Tolerances | None = None, *, excluse: set[str] | None = None):
    """Intoarce (lanturi_grinzi, lanturi_centuri, portiuni_pe_perete)."""
    tol = tol or Tolerances()
    belts, _ = _build(model, tol, model.belt_names, "belt", walls=False)
    model.belt_segments = []
    for c in belts:
        f0, f1 = model.frames[c.members[0].frame], model.frames[c.members[-1].frame]
        p0 = f0.end if c.members[0].reversed else f0.start
        p1 = f1.start if c.members[-1].reversed else f1.end
        model.belt_segments.append((p0, p1, [m.frame for m in c.members], c.id))
    if excluse is None:
        beams, on_wall = _build(model, tol, model.beam_names, "beam", walls=True)
    else:
        # În calculul grinzilor numai shell-urile pot confirma o traversare sau un reazem pe perete.
        model.belt_segments = []
        reale = [n for n in model.beam_names if n not in excluse]
        punti = [n for n in (*model.beam_names, *model.belt_names) if n in excluse]
        beams, on_wall = _build(model, tol, reale, "beam", walls=True, punti=punti)
    return beams, belts, on_wall


def build_chains(model: ModelData, tol: Tolerances | None = None) -> list[Chain]:
    return build_all(model, tol)[0]


def _build(model, tol, names, kind, walls, punti=None):
    incident, partner = _pair_at_nodes(model, names, tol)
    avertizari = {}
    if punti:
        seqs, loops, avertizari = secvente_cu_punti(model, names, punti, tol)
    else:
        seqs, loops = _build_member_chains(names, partner)
    for lp in loops:
        warn(model.warnings, "closed_loop", "Grinda continua inchisa (bucla)", [("frame", x) for x in lp])

    tee: dict[str, list[str]] = defaultdict(list)       # nod -> grinzi traversate (capat pe interiorul lor)
    if kind == "beam":
        for _f, p, g in end_on_beam_hits(model, names):
            tee[p].append(g)

    belt_tee: dict[str, list[str]] = defaultdict(list)  # nod -> centuri pe al caror interior se termina o grinda
    if kind == "beam" and model.belt_names and punti is None:
        for _f, p, g in end_on_beam_hits(model, names, targets=model.belt_names):
            belt_tee[p].append(g)

    chains: list[Chain] = []
    on_wall: list[OnWall] = []
    for seq in seqs:
        p_first, p_last = _seq_ends(model, seq)
        if (round(p_first[0], 3), round(p_first[1], 3)) > (round(p_last[0], 3), round(p_last[1], 3)):
            seq = [(b, not fl_) for b, fl_ in reversed(seq)]    # sens deterministic
        if walls:
            runs, removed = _split_on_wall(model, seq, tol)
            on_wall.extend(removed)
        else:
            runs = [(seq, frozenset())]
        for run, forced in runs:
            for c in construieste_portiuni(model, run, incident, partner, tol, kind, walls, forced, tee, belt_tee):
                c.warnings.extend(dict.fromkeys(w for m in c.members for w in avertizari.get(m.frame, ())))
                chains.append(c)

    chains.sort(key=lambda c: (c.story, *_first_xyz(model, c)))
    for c in chains:        # id = numele unice ETABS ale barelor, in ordinea lantului (ex. "2080+2079+2078")
        c.id = "+".join(m.frame for m in c.members)
    return chains, on_wall


def _straight_runs(model, seq, tol):
    """Imparte o secventa (posibil curba, pana la angle_deg intre bare) in portiuni drepte:
    [(i, j, abscisa_de_inceput)], cu abaterea fata de directia primei bare <= straight_deg."""
    runs, i, s = [], 0, 0.0
    cos_lim = math.cos(math.radians(tol.straight_deg))
    while i < len(seq):
        d0 = _unit_xy(_oriented_dir(model, seq[i]))
        j, L = i + 1, model.frames[seq[i][0]].length
        while j < len(seq):
            d = _unit_xy(_oriented_dir(model, seq[j]))
            if d0[0] * d[0] + d0[1] * d[1] < cos_lim:
                break
            L += model.frames[seq[j][0]].length
            j += 1
        runs.append((i, j, s))
        s += L
        i = j
    return runs


def _oriented_dir(model, item):
    d = model.frames[item[0]].direction
    return tuple(-c for c in d) if item[1] else d


def _zones(model, seq, tol, check):
    """Zonele de perete in abscisa lantului, calculate pe fiecare portiune dreapta (lanturi curbe)."""
    runs = _straight_runs(model, seq, tol)
    out: list[Zone] = []
    for k, (i, j, s0) in enumerate(runs):
        part = seq[i:j]
        p0, p1 = _seq_ends(model, part)
        L = sum(model.frames[b].length for b, _ in part)
        for z in chain_zones(model, p0, p1, tol, check=check, ref=[b for b, _ in part]):
            a = z.a if k == 0 else max(z.a, 0.0)
            b = z.b if k == len(runs) - 1 else min(z.b, L)
            if b - a <= tol.eps:
                continue
            if out and a + s0 <= out[-1].b + tol.wall_gap_tol and k > 0 and a <= tol.wall_gap_tol:
                prev = out[-1]          # zona continua peste frangerea lantului
                out[-1] = replace(prev, b=max(prev.b, b + s0), walls=sorted({*prev.walls, *z.walls}),
                                  belt_frames=sorted({*prev.belt_frames, *z.belt_frames}))
                continue
            out.append(replace(z, a=a + s0, b=b + s0))
    out.sort(key=lambda z: z.a)
    return out


def _first_xyz(model, c: Chain):
    f = model.frames[c.members[0].frame]
    p = f.end if c.members[0].reversed else f.start
    return round(p[0], 3), round(p[1], 3), round(p[2], 3)


def _split_on_wall(model, seq, tol):
    """Rupe lantul la portiunile peste pereti care depasesc pragul de traversare.

    Intoarce ([(secventa, noduri_taiate)], [OnWall]); nodurile taiate devin reazem de tip perete."""
    zones = _zones(model, seq, tol, check=True)
    limita = min(tol.wall_min_length, tol.wall_max_cross)
    long = [z for z in zones if z.length > limita + 1e-9]
    if not long:
        return [(seq, frozenset())], []
    s = 0.0
    flags = []
    for b, rev in seq:
        L = model.frames[b].length
        ov = sum(max(0.0, min(z.b, s + L) - max(z.a, s)) for z in long)
        frac = ov / L if L else 0.0
        zone_walls = sorted({w for z in long for w in z.walls})
        if 0.05 < frac < 0.95:
            warn(model.warnings, "wall_edge_mid_member",
                 f"Peretele se termina in interiorul grinzii {b} ({frac:.0%} peste perete): taiat la limita de element",
                 [("frame", b)] + [("wall", w) for w in zone_walls], {"overlap_fraction": round(frac, 3)})
        flags.append(frac >= tol.wall_member_frac)
        s += L

    # segmente consecutive cu acelasi statut (pe perete / nu)
    segs, i, n = [], 0, len(seq)
    while i < n:
        j = i
        while j < n and flags[j] == flags[i]:
            j += 1
        segs.append((i, j, flags[i]))
        i = j

    def zone_len(i, j):
        a = sum(model.frames[b].length for b, _ in seq[:i])
        b_ = a + sum(model.frames[b].length for b, _ in seq[i:j])
        return max((z.length for z in long if min(z.b, b_) - max(z.a, a) > 1e-9), default=0.0)

    # un perete intre doua portiuni de grinda, nu mai lung decat wall_max_cross, e traversat (continuitate)
    cross = {k for k, (i, j, fl) in enumerate(segs)
             if fl and 0 < k < len(segs) - 1 and perete_traversabil(zone_len(i, j), tol)}

    runs, removed = [], []
    k = 0
    while k < len(segs):
        i, j, fl = segs[k]
        if fl and k not in cross:
            fr = [model.frames[b] for b, _ in seq[i:j]]
            removed.append(OnWall([f.name for f in fr], sorted({f.section for f in fr}), fr[0].story,
                                  sum(f.length for f in fr), zone_len(i, j)))
            k += 1
            continue
        m = k
        while m + 2 < len(segs) and (m + 1) in cross:
            m += 2                                  # grinda - perete traversat - grinda
        j = segs[m][1]
        part = seq[i:j]
        forced = set()
        if i > 0:
            forced.add(_node_start(model, part[0]))
        if j < n:
            forced.add(_node_end(model, part[-1]))
        runs.append((part, frozenset(forced)))
        k = m + 1
    return runs, removed


def construieste_portiuni(model, seq, incident, partner, tol, kind="beam", walls=True,
                         forced=frozenset(), tee=None, belt_tee=None) -> list[Chain]:
    lant = _make_chain(model, seq, incident, partner, tol, kind, walls, forced, tee, belt_tee)
    if kind != "beam" or not tol.columns_and_short_walls_only:
        return [lant]

    def continua(i):
        s = lant.supports[i]
        tipuri = s.kind.split("+")
        if s.kind in ("none", "free") or "column" in tipuri:
            return True
        if "wall" not in tipuri:
            return False
        lungime = s.offset_before + s.offset_after
        if lungime <= tol.eps:
            dx, dy = _unit_xy(_oriented_dir(model, seq[i]))
            for n in s.elements:
                w = model.walls.get(n)
                if w:
                    c = abs(dx * w.direction[1] - dy * w.direction[0])
                    if c > tol.wall_parallel_sin:
                        lungime = max(lungime, w.thickness / c)
        return lungime > tol.eps and perete_traversabil(lungime, tol)

    taieri = [i for i in range(1, len(seq)) if not continua(i)]
    if not taieri:
        return [lant]
    noduri_taiate = {lant.nodes[i] for i in taieri}
    out = []
    limite = [0, *taieri, len(seq)]
    for st, dr in zip(limite, limite[1:]):
        parte = _make_chain(model, seq[st:dr], incident, partner, tol, kind, walls, forced, tee, belt_tee)
        for r in parte.supports:
            if r.node in noduri_taiate:
                parte.warnings.append(f"Continuitate separată la nodul {r.node} ({r.kind}).")
        out.append(parte)
    return out


def _make_chain(model, seq, incident, partner, tol, kind="beam", walls=True, forced=frozenset(), tee=None, belt_tee=None) -> Chain:
    members, nodes, stations = [], [], [0.0]
    warns: list[str] = []
    s = 0.0
    dirs = []
    for b, rev in seq:
        f = model.frames[b]
        sec = model.sections.get(f.section)
        L = f.length
        members.append(ChainMember(b, f.section, rev, s, s + L,
                                   sec.depth if sec else None, sec.width if sec else None))
        if not nodes:
            nodes.append(f.p2 if rev else f.p1)
        nodes.append(f.p1 if rev else f.p2)
        s += L
        stations.append(s)
        d = f.direction
        dirs.append(tuple(-c for c in d) if rev else d)
    story = model.frames[seq[0][0]].story
    total = stations[-1]

    zones: list[Zone] = []
    if walls:
        zones = _zones(model, seq, tol, check=False)

    chain_beams = {b for b, _ in seq}
    belt_set = set(model.belt_names) if model.belt_segments else set()
    supports: list[Support] = []
    last = len(nodes) - 1
    for i, node in enumerate(nodes):
        d_xy = _unit_xy(dirs[i] if i < len(dirs) else dirs[-1])
        sn = stations[i]
        kinds: list[str] = []
        ob = oa = 0.0
        elems: list[str] = []
        fixed = False

        cols = [fn for fn in model.node_frames.get(node, [])
                if fn in model.frames and model.frames[fn].orientation == COLUMN]
        if cols:
            kinds.append("column")
            for fn in cols:
                h = column_half_extent(model, model.frames[fn], d_xy, model.warnings)
                ob, oa = max(ob, h), max(oa, h)
            elems += cols
        if walls:
            wl = list(model.node_areas.get(node, []))
            wl += [w for w in walls_at_point(model, _node_xyz(model, seq, i), tol) if w not in wl]   # perete atins fara nod comun
            zone_hit = [z for z in zones if z.a - tol.wall_gap_tol <= sn <= z.b + tol.wall_gap_tol]
            belts_here = [fn for fn in list(model.node_frames.get(node, [])) + list((belt_tee or {}).get(node, []))
                          if fn in belt_set and _belt_on_wall(model, fn, tol)]
            if wl or node in forced or zone_hit or belts_here:
                kinds.append("wall")
                fixed = True            # capat incastrat in perete (si cand reazemul e o centura pe perete)
                elems += wl + belts_here
                for z in zone_hit:      # portiunea de grinda peste perete = zona rigida (offset)
                    ob = max(ob, max(0.0, sn - max(z.a, 0.0)))
                    oa = max(oa, max(0.0, min(z.b, total) - sn))
                xyz = _node_xyz(model, seq, i)
                for w in wl:            # perete traversat (perpendicular / oblic): până la fața lui
                    p = perete_transversal(model.walls[w], xyz, d_xy, tol) if w in model.walls else None
                    if p:
                        ob, oa = max(ob, p[0]), max(oa, p[1])
        if node in model.restrained:
            kinds.append("restraint")
        if kinds:
            supports.append(Support(node, sn, "+".join(kinds), ob, oa, elems, fixed))
            continue

        others = [(o, e) for o, e in incident.get(node, []) if o not in chain_beams]
        passing = [o for o, e in others if (o, e) in partner]
        passing += [g for g in (tee or {}).get(node, []) if g not in chain_beams and g not in passing]
        end_node = i in (0, last)
        if end_node and passing:
            supports.append(Support(node, sn, "beam", 0.0, 0.0, passing))
        elif end_node and others:
            supports.append(Support(node, sn, "beam", 0.0, 0.0, [o for o, _ in others]))
            warns.append(f"Capat sprijinit doar pe grinzi care se termina in nodul {node} (colt fara stalp)")
        elif passing:
            mine = max(_depth(model, model.frames[b]) for b in chain_beams
                       if node in (model.frames[b].p1, model.frames[b].p2))
            theirs = max(_depth(model, model.frames[o]) for o in passing)
            if mine < theirs - 1e-6:
                supports.append(Support(node, sn, "beam", 0.0, 0.0, passing))
            elif abs(mine - theirs) <= 1e-6:
                supports.append(Support(node, sn, "beam", 0.0, 0.0, passing))
                warns.append(f"Intersectie grinzi de aceeasi inaltime in nodul {node}: considerata reazem pentru ambele")
            else:
                supports.append(Support(node, sn, "none", 0.0, 0.0, passing))
        else:
            supports.append(Support(node, sn, "free" if end_node else "none"))

    chain = Chain("", kind, story, members, nodes, stations, supports, [], warns,
                  [{"a": z.a, "b": z.b, "length": z.length, "source": z.source,
                    "shell_length": z.shell_len, "belt_length": z.belt_len,
                    "walls": z.walls, "belt_frames": z.belt_frames} for z in zones])
    chain.spans = _make_spans(chain)
    return chain


def _make_spans(chain: Chain) -> list[Span]:
    sup = [s for s in chain.supports if s.kind not in ("none", "free")]
    total = chain.length
    spans: list[Span] = []

    def peste_perete(s0, s1):
        g = 0.05
        return next((z for z in chain.wall_zones if z["a"] - g <= s0 and s1 <= z["b"] + g), None)

    def add(a, b, s0, s1, n0, n1, cant):
        z = peste_perete(s0, s1)
        if z is not None:       # portiune peste perete (traversat sau la capat): zona rigida, nu deschidere
            if not cant:
                chain.warnings.append(f"Grinda traverseaza un perete de {z['length']:.2f} m "
                                      f"(abscisa {s0:.2f}-{s1:.2f} m): continuitate pastrata, armarea trece prin perete")
            return
        fs0 = s0 + (a.offset_after if a else 0.0)
        fs1 = s1 - (b.offset_before if b else 0.0)
        mem = [m for m in chain.members if m.s1 > s0 + 1e-9 and m.s0 < s1 - 1e-9]
        secs: list[str] = []
        for m in mem:
            if m.section not in secs:
                secs.append(m.section)
        spans.append(Span(len(spans) + 1, n0, n1, s0, s1, s1 - s0, fs0, fs1, max(fs1 - fs0, 0.0), cant,
                          [m.frame for m in mem], secs, len(secs) > 1))

    if not sup:
        chain.warnings.append("Niciun reazem detectat pe grinda continua")
        add(None, None, 0.0, total, chain.nodes[0], chain.nodes[-1], False)
        return spans
    if sup[0].station > 1e-9:
        add(None, sup[0], 0.0, sup[0].station, chain.nodes[0], sup[0].node, True)
    for a, b in zip(sup, sup[1:]):
        add(a, b, a.station, b.station, a.node, b.node, False)
    if sup[-1].station < total - 1e-9:
        add(sup[-1], None, sup[-1].station, total, sup[-1].node, chain.nodes[-1], True)
    return spans
