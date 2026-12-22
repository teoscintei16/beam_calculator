"""Planul etajului: geometria din ETABS (sau din proiect), lanțurile detectate și cele alese de utilizator."""

from __future__ import annotations

import fnmatch
import math
from typing import Literal, TypedDict

from ...etabs import lanturi as lt
from ...etabs.continuitate.models import COLUMN
from ..conexiune_etabs import ModelDeschis
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune

Punct = list[float]
SEPARATOR = "+"


class BaraPlan(TypedDict):
    nume: str
    eticheta: str
    sectiune: str
    a: Punct
    b: Punct
    ignorata: bool


class LantPlan(TypedDict):
    """O grindă de calcul: simplă sau continuă."""

    id: str
    titlu: str
    bare: list[str]
    a: Punct
    b: Punct
    lungime: float
    deschideri: int
    din_regula: bool
    fortat: bool  # barele nu sunt continue; utilizatorul le-a legat totuși, motivul e în avertizări
    avertizari: list[str]


class PlanEtaj(TypedDict):
    etaj: str
    etaje: list[str]
    sursa: Literal["etabs", "proiect"]
    limite: list[float]
    pereti: list[list[Punct]]
    stalpi: list[list[Punct]]
    bare: list[BaraPlan]
    lanturi: list[LantPlan]


class SectiuneGrinzi(TypedDict):
    nume: str
    bare: int
    ignorata: bool


class BareIgnorate(TypedDict):
    """Șabloanele barelor care nu se calculează și secțiunile grinzilor din model (goale fără ETABS)."""

    sabloane: list[str]
    sectiuni: list[SectiuneGrinzi]


def _aliniaza(s: Sesiune, m: ModelDeschis) -> None:
    """Geometria citită ignoră ce spune proiectul de acum (și după Anulează sau alt proiect)."""
    m.geometrie.ignorate = list(s.proiect.ignorate)


def _p(x) -> Punct:
    return [round(float(x[0]), 3), round(float(x[1]), 3)]


def _dreptunghi(x: float, y: float, u, v) -> list[Punct]:
    return [_p((x + a * u[0] + b * v[0], y + a * u[1] + b * v[1])) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))]


def _stalp(ml: lt.ModelLanturi, f) -> list[Punct]:
    """Conturul stâlpului: axa locală 2 pe adâncimea T3, axa 3 pe lățimea T2."""
    sec = ml.model.sections.get(f.section)
    t3 = (sec.depth if sec else None) or 0.3
    t2 = (sec.width if sec else None) or t3
    a = math.radians(f.angle)
    return _dreptunghi(f.start[0], f.start[1], (math.cos(a) * t3 / 2, math.sin(a) * t3 / 2),
                       (-math.sin(a) * t2 / 2, math.cos(a) * t2 / 2))


def _perete(w) -> list[Punct] | None:
    if not w.points:
        return None
    d, n, t = w.direction, (-w.direction[1], w.direction[0]), w.thickness / 2
    s = [p[0] * d[0] + p[1] * d[1] for p in w.points]
    c = sum(p[0] * n[0] + p[1] * n[1] for p in w.points) / len(w.points)
    m, jum = (min(s) + max(s)) / 2, (max(s) - min(s)) / 2
    return _dreptunghi(m * d[0] + c * n[0], m * d[1] + c * n[1], (jum * d[0], jum * d[1]), (t * n[0], t * n[1]))


def _lant(ml: lt.ModelLanturi, c, din_regula: bool) -> LantPlan:
    capete = lt.pozitie_lant(ml, c) or [[0, 0], [0, 0]]
    return LantPlan(id=c.id, titlu=" + ".join(ml.etichete_reale(c)) or " + ".join(ml.etichete(c)),
                    bare=[m.frame for m in c.members], a=_p(capete[0]), b=_p(capete[1]),
                    lungime=round(math.dist(capete[0], capete[1]), 3),
                    deschideri=len(lt.deschideri_de_calcul(ml, c)), din_regula=din_regula, fortat=c.forced,
                    avertizari=[str(x) for x in c.warnings])


def _limite(puncte: list[Punct]) -> list[float]:
    xs, ys = [p[0] for p in puncte] or [0, 1], [p[1] for p in puncte] or [0, 1]
    return [min(xs), min(ys), max(xs), max(ys)]


def _din_etabs(m: ModelDeschis, etaj: str, reguli) -> PlanEtaj:
    ml = m.geometrie
    etaje = ml.etaje_cu_grinzi()
    if etaj not in etaje:
        etaj = etaje[0] if etaje else ""
    lanturi, din_reguli = lt.lanturi_etaj(ml, etaj, reguli)
    md = ml.model
    pereti = [p for w in md.walls.values() if w.story == etaj and (p := _perete(w))]
    stalpi = [_stalp(ml, f) for f in md.frames.values() if f.story == etaj and f.orientation == COLUMN]
    bare = [BaraPlan(nume=b, eticheta=f.label, sectiune=f.section, a=_p(f.start), b=_p(f.end), ignorata=ml.ignorata(b))
            for b in md.beam_names if (f := md.frames[b]).story == etaj]
    puncte = [p for x in (*pereti, *stalpi) for p in x] + [p for b in bare for p in (b["a"], b["b"])]
    return PlanEtaj(etaj=etaj, etaje=etaje, sursa="etabs", limite=_limite(puncte), pereti=pereti, stalpi=stalpi,
                    bare=bare, lanturi=[_lant(ml, c, c.id in din_reguli) for c in lanturi])


def _din_proiect(s: Sesiune, etaj: str) -> PlanEtaj:
    """Fără ETABS: grinzile proiectului la pozițiile salvate în fișier."""
    grinzi = s.proiect.grinzi
    folosite = list(dict.fromkeys(g.etaj for g in grinzi))
    etaje = [e for e in s.proiect.etaje if e in folosite] + [e for e in folosite if e not in s.proiect.etaje]
    if etaj not in etaje:
        etaj = etaje[0] if etaje else ""
    lanturi = [LantPlan(id=g.lant_id or g.id, titlu=g.titlu, bare=[], a=_p(g.pozitie[0]), b=_p(g.pozitie[1]),
                        lungime=round(g.lungime, 3), deschideri=len(g.deschideri), din_regula=False, fortat=False,
                        avertizari=[])
               for g in grinzi if g.etaj == etaj and g.pozitie]
    return PlanEtaj(etaj=etaj, etaje=etaje, sursa="proiect", limite=_limite([p for c in lanturi for p in (c["a"], c["b"])]),
                    pereti=[], stalpi=[], bare=[], lanturi=lanturi)


@operatie("etaj.plan")
def plan(s: Sesiune, etaj: str = "") -> PlanEtaj:
    """Planul unui etaj; un etaj necunoscut înseamnă primul."""
    m = s.etabs.model
    if m is not None and m.geometrie is not None:
        def citeste(x: ModelDeschis) -> PlanEtaj:
            _aliniaza(s, x)
            return _din_etabs(x, etaj, s.proiect.reguli)
        return s.etabs.ruleaza(citeste)
    return _din_proiect(s, etaj)


@operatie("etaj.compune")
def compune(s: Sesiune, bare: list[str]) -> LantPlan:
    """Lanțul format din barele alese pe plan; nu schimbă proiectul. Barele necontinue dau un lanț `fortat`."""
    if not bare:
        raise EroareAplicatie("Alege cel puțin o bară pe plan.", "fara_bare")

    def f(m: ModelDeschis) -> LantPlan:
        _aliniaza(s, m)
        try:
            return _lant(m.geometrie, lt.lant_din_bare(m.geometrie, bare, fortat=True), False)
        except (ValueError, KeyError) as e:
            raise EroareAplicatie(f"Barele alese nu formează o grindă: {e}", "lant_invalid") from e
    return s.etabs.ruleaza(f)


@operatie("etaj.leaga")
def leaga(s: Sesiune, bare: list[str]) -> list[list[str]]:
    """Barele alese devin o grindă pe toate etajele unde există aceleași etichete. Întoarce regulile proiectului."""
    etichete = s.etabs.ruleaza(lambda m: [m.geometrie.eticheta(b) for b in bare])
    if len(etichete) < 2:
        raise EroareAplicatie("Alege cel puțin două bare de legat.", "fara_bare")
    with s.modifica(f"Legare {' + '.join(etichete)}") as p:
        p.reguli = [r for r in p.reguli if not set(r) & set(etichete)] + [etichete]
    return s.proiect.reguli


@operatie("etaj.dezleaga")
def dezleaga(s: Sesiune, etichete: list[str]) -> list[list[str]]:
    """Șterge regula care leagă aceste bare; detecția automată hotărăște din nou."""
    with s.modifica(f"Dezlegare {' + '.join(etichete)}") as p:
        p.reguli = [r for r in p.reguli if not set(r) <= set(etichete)]
    return s.proiect.reguli


@operatie("etaj.ignorate")
def ignorate(s: Sesiune) -> BareIgnorate:
    """Barele ignorate ale proiectului deschis."""
    sabloane = list(s.proiect.ignorate)
    m = s.etabs.model
    din_model = s.etabs.ruleaza(lambda x: x.geometrie.sectiuni_grinzi()) if m and m.geometrie else []
    potrivit = [x.strip().lower() for x in sabloane]
    return BareIgnorate(sabloane=sabloane, sectiuni=[
        SectiuneGrinzi(nume=nume, bare=n, ignorata=any(fnmatch.fnmatchcase(nume.lower(), x) for x in potrivit))
        for nume, n in din_model])


@operatie("etaj.seteaza_ignorate")
def seteaza_ignorate(s: Sesiune, sabloane: list[str]) -> BareIgnorate:
    """Schimbă barele ignorate (se poate anula); lista devine și cea a proiectelor noi."""
    noi = list(dict.fromkeys(x.strip() for x in sabloane if x.strip()))
    if noi != s.proiect.ignorate:
        with s.modifica("Bare ignorate") as p:
            p.ignorate = noi
    s.setari.seteaza("etabs.ignorate", noi)
    m = s.etabs.model
    if m and m.geometrie:
        s.etabs.ruleaza(lambda x: _aliniaza(s, x))
    return ignorate(s)
