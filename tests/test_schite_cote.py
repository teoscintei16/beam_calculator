"""Cotele schițelor pe grinzile reale (instantaneele ETABS): ce scrie și ce se desenează trebuie să fie ce se
calculează, iar lungimile ax la ax și pozițiile pe lanț trebuie să fie cele din coordonatele ETABS.

Prinde, de exemplu, scăderea de două ori a reazemelor din lumina desenată.
"""

from __future__ import annotations

import json
import math
import os

import pytest

from beam_calculator.proiect import Proiect
from tests.etalon_independent import TOL, _amprente, _interval
from tests.test_continuitate_pachete_reale import PACHET, importa
from tests.test_etabs_instantanee import INSTANTANEE, cli

pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def proiect(request, tmp_path_factory):
    inst = json.loads(request.param.read_text(encoding="utf-8"))
    if "pereti" not in inst["etalon"]:
        pytest.skip("instantaneu vechi, fără pereți: refă captura")
    tmp = tmp_path_factory.mktemp("schite")
    for etaj in inst["etaje"]:
        cale = importa(tmp, inst, etaj, nume="s.grinzi")
    cli("proiect", "pachet", cale, PACHET, *inst["etaje"])
    return inst, Proiect.incarca(cale)


def _texte(scena) -> list[str]:
    from PySide6.QtWidgets import QGraphicsSimpleTextItem
    return [t.text() for t in scena.items() if isinstance(t, QGraphicsSimpleTextItem)]


def _bare(inst, g, d):
    """Barele ETABS ale deschiderii; la pachet, cele ale primei surse (aceeași geometrie pe toate nivelurile)."""
    return [inst["etalon"]["bare"][n] for n in d.nume.split("+")]


def _lungime(b) -> float:
    return math.hypot(b["cj"][0] - b["ci"][0], b["cj"][1] - b["ci"][1])


def _geometrie(inst, g, pr):
    """Din coordonate: L ax la ax pe deschideri, abscisa începutului fiecărei deschideri pe lanț, lungimea totală."""
    sursa = g
    if g.pachet:
        sursa = next(x for x in pr.grinzi if x.id == g.surse_pachet[0])
    capete = [[p for b in _bare(inst, sursa, d) for p in (b["ci"], b["cj"])] for d in sursa.deschideri]
    if len(capete) == 1:
        b = _bare(inst, sursa, sursa.deschideri[0])[0]
        u = ((b["cj"][0] - b["ci"][0]) / _lungime(b), (b["cj"][1] - b["ci"][1]) / _lungime(b))
    else:
        c0 = [sum(p[k] for p in capete[0]) / len(capete[0]) for k in (0, 1)]
        c1 = [sum(p[k] for p in capete[-1]) / len(capete[-1]) for k in (0, 1)]
        n = math.hypot(c1[0] - c0[0], c1[1] - c0[1])
        u = ((c1[0] - c0[0]) / n, (c1[1] - c0[1]) / n)
    proiectii = [[p[0] * u[0] + p[1] * u[1] for p in c] for c in capete]
    start = min(min(x) for x in proiectii)
    L = [sum(_lungime(b) for b in _bare(inst, sursa, d)) for d in sursa.deschideri]
    s0 = [min(x) - start for x in proiectii]
    return L, s0, max(max(x) for x in proiectii) - start, sursa, u


def _grinzi(pr):
    return pr.grinzi  # nivelurile importate și pachetul


def test_cotele_deschiderii_sunt_ax_la_ax_din_etabs_si_lumina_din_calcul(qt, proiect):
    from beam_calculator.gui.armare_schita import _G, scena_deschidere
    from beam_calculator.gui.tema import CULORI
    from PySide6.QtWidgets import QGraphicsRectItem
    inst, pr = proiect
    verificate = 0
    for g in _grinzi(pr):
        L, _, _, _, _ = _geometrie(inst, g, pr)
        for k, d in enumerate(g.deschideri):
            texte = _texte(scena_deschidere(d, g.materiale, CULORI["deschisa"], rezultat=d.rezultat))
            assert f"L = {L[k]:.3f} m (axă la axă)" in texte, (g.etaj, d.eticheta, texte)
            assert f"L₀ = {d.lumina():.3f} m (lumina desenată)" in texte, (g.etaj, d.eticheta)
            geo = _G(d, g.materiale)
            assert geo.L0 == pytest.approx(d.lumina() * 1000, abs=1e-6)
            assert geo.st_in >= -1e-9 and geo.dr_in >= -1e-9
            assert geo.st_in + geo.dr_in == pytest.approx(L[k] * 1000 - d.lumina() * 1000, abs=1e-6)
            scena = scena_deschidere(d, g.materiale, CULORI["deschisa"])
            beton = [r.rect().width() for r in scena.items() if isinstance(r, QGraphicsRectItem) and r.zValue() == 1]
            assert max(beton) == pytest.approx(d.lumina() * 1000, abs=1e-6), (g.etaj, d.eticheta)  # elevația
            verificate += 1
    assert verificate > 100


def test_stalpii_desenati_au_latimea_din_etabs(qt, proiect):
    from beam_calculator.gui.armare_schita import scena_deschidere
    from beam_calculator.gui.tema import CULORI
    from PySide6.QtWidgets import QGraphicsRectItem
    inst, pr = proiect
    verificate = 0
    for g in (x for x in pr.grinzi if not x.pachet):
        am = [a for a in _amprente(inst["etalon"], g.etaj) if a[0] == "stâlp"]
        for d in g.deschideri:
            bare = _bare(inst, g, d)
            scena = scena_deschidere(d, g.materiale, CULORI["deschisa"])
            latimi = sorted(float(r.toolTip().split(", ")[1].split()[0]) for r in scena.items()
                            if isinstance(r, QGraphicsRectItem) and r.toolTip().startswith("reazem: stâlp"))
            asteptate = []
            u = ((bare[0]["cj"][0] - bare[0]["ci"][0]) / _lungime(bare[0]),
                 (bare[0]["cj"][1] - bare[0]["ci"][1]) / _lungime(bare[0]))
            for p in {(round(q[0], 3), round(q[1], 3)) for b in bare for q in (b["ci"], b["cj"])}:
                for a in am:
                    i = _interval(a, p, u)
                    if i and i[0] <= TOL and i[1] >= -TOL:
                        asteptate.append(round((i[1] - i[0]) * 1000))
            # capetele interioare ale deschiderii (noduri intermediare) nu au stâlpi; ordinea nu contează
            assert [round(x) for x in latimi] == sorted(asteptate), (g.etaj, d.eticheta)
            verificate += bool(asteptate)
    assert verificate > 0


def test_ansamblul_are_deschiderile_la_locul_lor_pe_lant(qt, proiect):
    from beam_calculator.gui.armare_schita import scena_ansamblu
    from beam_calculator.gui.tema import CULORI
    inst, pr = proiect
    for g in _grinzi(pr):
        L, s0, total, _, _ = _geometrie(inst, g, pr)
        texte = _texte(scena_ansamblu(g, CULORI["deschisa"]))
        for k, d in enumerate(g.deschideri):
            assert f"{L[k]:.3f} m" in texte, (g.etaj, g.titlu)
            if d.s0 is not None:
                assert d.s0 == pytest.approx(s0[k], abs=1e-3), (g.etaj, g.titlu, d.eticheta)
        if len(g.deschideri) > 1:
            assert f"L total = {total:.3f} m" in texte, (g.etaj, g.titlu, texte)
