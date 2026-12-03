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

from collections import defaultdict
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
    _build_member_chains,
    _make_chain,
    _pair_at_nodes,
    _seq_ends,
    build_all,
)
from .continuitate.geometry import end_on_beam_hits
from .continuitate.models import ModelData, Tolerances
from .furnizor import DateEtabs, SetariEtabs, _eforturi_statii, _verifica_combinatii
from ..date_intrare import ClasaDuctilitate

TOLERANTA_ZONA = 0.01  # m, diferență semnalată între zona rigidă ETABS și cea din detecție

TIPURI_REAZEM = {
    "column": "stâlp", "wall": "perete", "column+wall": "stâlp + perete", "restraint": "reazem",
    "beam": "grindă", "free": "liber", "none": "—",
}


@dataclass
class ModelLanturi:
    """Geometria modelului (pentru schiță și detecție), citită o singură dată."""

    model: ModelData
    fisier: str = ""
    toleranta: Tolerances = field(default_factory=Tolerances)
    _detectate: list[Chain] | None = None

    def etaje_cu_grinzi(self) -> list[str]:
        return sorted({self.model.frames[b].story for b in self.model.beam_names})

    def eticheta(self, bara: str) -> str:
        return self.model.frames[bara].label

    def etichete(self, lant: Chain) -> list[str]:
        return [self.eticheta(m.frame) for m in lant.members]


def citeste_model_lanturi(sap, toleranta: Tolerances | None = None) -> ModelLanturi:
    tol = toleranta or Tolerances()
    sesiune = EtabsSession(sap)
    return ModelLanturi(_read(sesiune, tol), str(sap.GetModelFilename()), tol)


def detecteaza(ml: ModelLanturi, etaj: str | None = None) -> list[Chain]:
    """Lanțurile detectate automat (calculate o dată, apoi din cache), opțional doar pe un etaj."""
    if ml._detectate is None:
        ml._detectate, _, _ = build_all(ml.model, ml.toleranta)
    return [c for c in ml._detectate if etaj is None or c.story == etaj]


def lant_din_bare(ml: ModelLanturi, bare: list[str]) -> Chain:
    """Lanțul format din barele alese de utilizator (nume unice ETABS, în orice ordine).

    Barele trebuie să fie grinzi coliniare legate cap la cap. Reazemele se determină față de tot
    modelul (stâlpi, pereți, grinzile care trec prin noduri), ca la detecția automată."""
    md, tol = ml.model, ml.toleranta
    necunoscute = [b for b in bare if b not in md.beam_names]
    if necunoscute:
        raise EtabsError(f"Nu sunt grinzi: {', '.join(ml.eticheta(b) if b in md.frames else b for b in necunoscute)}")
    if len({md.frames[b].story for b in bare}) > 1:
        raise EtabsError("Grinzile selectate sunt pe etaje diferite.")

    _, pereche = _pair_at_nodes(md, list(bare), tol)
    secvente, bucle = _build_member_chains(list(bare), pereche)
    if bucle:
        raise EtabsError("Grinzile selectate formează o buclă închisă.")
    if len(secvente) != 1:
        grupuri = [" + ".join(ml.eticheta(b) for b, _ in s) for s in secvente]
        raise EtabsError(
            "Grinzile selectate nu formează o singură grindă continuă (coliniară, legată cap la cap): "
            + " | ".join(grupuri)
        )
    seq = secvente[0]
    p0, p1 = _seq_ends(md, seq)
    if (round(p0[0], 3), round(p0[1], 3)) > (round(p1[0], 3), round(p1[1], 3)):
        seq = [(b, not inv) for b, inv in reversed(seq)]  # același sens ca detecția automată

    toate = md.beam_names
    incident, partener = _pair_at_nodes(md, toate, tol)
    tee: dict[str, list[str]] = defaultdict(list)
    for _f, p, g in end_on_beam_hits(md, toate):
        tee[p].append(g)
    lant = _make_chain(md, seq, incident, partener, tol, "beam", True, frozenset(), tee, None)
    lant.id = "+".join(m.frame for m in lant.members)
    return lant


def lant_care_contine(lanturi: list[Chain], bara: str) -> Chain | None:
    return next((c for c in lanturi if any(m.frame == bara for m in c.members)), None)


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
    sap, ml: ModelLanturi, lant: Chain, index: int, setari: SetariEtabs = SetariEtabs()
) -> DateEtabs:
    """Datele ETABS pentru deschiderea `index` (1, 2, …) a lanțului, ca pentru o grindă simplă."""
    d = next((s for s in lant.spans if s.index == index), None)
    if d is None:
        raise EtabsError(f"Lanțul {lant.id} nu are deschiderea {index}.")
    membri = membri_deschidere(lant, d)
    etichete = [ml.eticheta(m.frame) for m in membri]
    eticheta = "+".join(etichete)
    avertizari: list[str] = []
    surse: dict[str, str] = {}

    if d.cantilever:
        avertizari.append("Deschiderea este o consolă: algoritmul de grindă simplă nu se aplică direct.")
    if d.section_change:
        avertizari.append(
            f"Secțiunea se schimbă în deschidere ({', '.join(d.sections)}); s-a folosit secțiunea primei bare."
        )

    with unitati(sap):
        primul = citire.obiect_frame(sap, membri[0].frame)
        sectiune = citire.sectiune_dreptunghiulara(sap, primul.sectiune)
        surse["b, h"] = f"ETABS: proprietățile secțiunii „{sectiune.nume}” (T2, T3)"
        surse["L"] = f"detecție: deschiderea {index} a lanțului {'+'.join(ml.etichete(lant))}, între reazeme (axă la axă)"

        dc_uri = {citire.clasa_ductilitate_ec2(sap, m.frame) for m in membri}
        dc, motiv = next(iter(dc_uri))
        if len(dc_uri) > 1:
            avertizari.append("Barele deschiderii au clase de ductilitate diferite în ETABS; DC trebuie ales manual.")
            dc = None
        elif dc:
            surse["DC"] = f"ETABS: {motiv}"
        else:
            avertizari.append(f"Clasa de ductilitate nu se poate lua din ETABS: {motiv}. Trebuie introdusă manual.")

        zone = {m.frame: citire.zone_rigide(sap, m.frame) for m in (membri[0], membri[-1])}
        _verifica_combinatii(sap, setari, avertizari)
        seism, grav = [], []
        for m in membri:
            seism += in_deschidere(citire.eforturi_frame(sap, m.frame, setari.combinatie_seismica), m, d.s0)
            grav += in_deschidere(citire.eforturi_frame(sap, m.frame, setari.combinatie_gravitationala), m, d.s0)

    capat_i, capat_j, camp = _eforturi_statii(seism, grav, d.length, avertizari)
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
        eticheta=eticheta, etaj=lant.story, nume="+".join(m.frame for m in membri), sectiune=sectiune.nume,
        b=sectiune.b * 1000, h=sectiune.h * 1000, L=d.length,
        zona_rigida_i=zi, zona_rigida_j=zj,
        clasa_ductilitate=ClasaDuctilitate(dc) if dc else None,
        combinatii=setari, capat_i=capat_i, capat_j=capat_j, camp=camp,
        surse=surse, avertizari=avertizari,
    )


def descriere_reazem(s: Support | None) -> str:
    if s is None:
        return "capăt liber"
    return TIPURI_REAZEM.get(s.kind, s.kind)
