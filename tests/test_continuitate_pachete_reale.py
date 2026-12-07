"""Lanțuri, continuitate și pachete pe modelul real (instantaneele ETABS), comparate cu reconstrucția independentă din
geometrie (tests/etalon_independent.py): bare, stâlpi cu axele lor locale, pereți cu grosimea lor.

Regula proiectantului: armarea e continuă peste stâlpi și peste pereții traversați pe mai puțin de 1 m (prag strict);
reazemele pe grinzi și pereții mai lungi o întrerup. Barele dummy sunt doar punți peste pereți.
"""

from __future__ import annotations

import json
from collections import Counter
from math import isclose

import pytest

from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect
from tests.etabs_inregistrare import SapReluat
from tests.etalon_independent import (
    _amprente,
    _interval,
    TOL,
    asteptat,
    bare_reale,
    din_proiect,
    lanturi_asteptate,
)
from tests.test_etabs_instantanee import INSTANTANEE, cli

pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")
PACHET = "P–E2"


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def inst(request) -> dict:
    d = json.loads(request.param.read_text(encoding="utf-8"))
    if "pereti" not in d["etalon"]:
        pytest.skip("instantaneu vechi, fără pereți în etalon: refă captura")
    return d


def importa(tmp_path, inst, etaj, prag=1.0, nume="p.grinzi", *bare):
    """Importul unui etaj (sau al barelor date) prin reluarea instantaneului, cu pragul de perete dat."""
    cale = tmp_path / nume
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        if not cale.exists():
            cli("proiect", "nou", cale, "--seism", inst["seism"], "--grav", inst["grav"])
        cli("etabs", "importa", cale, etaj, *(bare or ("--toate",)), "--doar-stalpi-pereti", "--perete-max", prag)
    return cale


def _etichete_reale(inst, etaj):
    return {inst["etalon"]["bare"][n]["eticheta"] for n in bare_reale(inst["etalon"], etaj)}


def _lanturi_program(pr: Proiect, reale: set[str], etaj: str | None = None) -> set[frozenset]:
    return {frozenset(m for m in g.membri if m in reale) for g in pr.grinzi if etaj is None or g.etaj == etaj}


# ---------------------------------------------------------------- 17. continuitatea peste pereți și stâlpi


@pytest.mark.parametrize("prag", [0.4, 0.41, 1.0, 2.2, 2.31, 3.8, 3.81])
def test_lanturile_coincid_cu_geometria_la_orice_prag(inst, tmp_path, prag):
    """0.40 m = grosimea pereților perpendiculari; 2.2 / 2.3 / 3.8 m = pereții coliniari traversați de punți dummy."""
    for etaj in inst["etaje"]:
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, prag, nume=f"{etaj}_{prag}.grinzi"))
        asteptate, _ = lanturi_asteptate(inst["etalon"], etaj, prag)
        assert _lanturi_program(pr, _etichete_reale(inst, etaj)) == {frozenset(c) for c in asteptate}, (etaj, prag)


def test_jonctiunile_disputate_sunt_continue_peste_peretele_de_40_cm(inst, tmp_path):
    """B127+B134, B124+B125, B130+B71, B77+B126: un perete perpendicular de 0.40 m < 1 m, deci continuitate."""
    for etaj in inst["etaje"]:
        _, legaturi = lanturi_asteptate(inst["etalon"], etaj, 1.0)
        pereti = {(l.a, l.b): l for l in legaturi if l.reazem == "perete" and not l.punti}
        assert pereti and all(isclose(l.traversat, 0.4) and l.continua for l in pereti.values())
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        lanturi = _lanturi_program(pr, _etichete_reale(inst, etaj))
        for a, b in pereti:
            assert any({a, b} <= c for c in lanturi), (etaj, a, b)
        # pereții lungi traversați de punți (2.2–3.8 m) separă
        lungi = [l for l in legaturi if l.punti]
        assert lungi and all(l.traversat >= 1.0 and not l.continua for l in lungi)
        for l in lungi:
            assert not any({l.a, l.b} <= c for c in lanturi), (etaj, l.a, l.b)


def test_stalpii_pastreaza_continuitatea_si_cand_au_peste_1_m_pe_axa(inst, tmp_path):
    etaj = inst["etaje"][0]
    _, legaturi = lanturi_asteptate(inst["etalon"], etaj, 1.0)
    stalpi = [l for l in legaturi if l.reazem == "stâlp"]
    assert stalpi and all(l.continua for l in stalpi)
    # pe axa grinzii, stâlpul St40x120 are 1.20 m: mai mult decât pragul pereților, dar e stâlp
    bare = {b["eticheta"]: b for b in inst["etalon"]["bare"].values() if b["etaj"] == etaj}
    lungi = 0
    for l in stalpi:
        a, b = bare[l.a], bare[l.b]
        nod = next(p for p in (a["ci"], a["cj"]) if p[:2] in (b["ci"][:2], b["cj"][:2]))
        u = (a["cj"][0] - a["ci"][0], a["cj"][1] - a["ci"][1])
        n = (u[0] ** 2 + u[1] ** 2) ** 0.5
        for am in _amprente(inst["etalon"], etaj):
            i = _interval(am, nod, (u[0] / n, u[1] / n)) if am[0] == "stâlp" else None
            if i and i[0] <= TOL <= i[1] + 2 * TOL:
                lungi += (i[1] - i[0]) >= 1.0
    assert lungi > 0
    pr = Proiect.incarca(importa(tmp_path, inst, etaj))
    lanturi = _lanturi_program(pr, _etichete_reale(inst, etaj))
    for l in stalpi:
        assert any({l.a, l.b} <= c for c in lanturi)


def test_zona_de_reazem_la_pereti_si_stalpi_e_pana_la_fata(inst, tmp_path):
    """Corectat 07.12.2026 (decizia proiectantului): lumina e până la fața reazemului, și la pereții perpendiculari.
    Zona de reazem și lumina din calcul se compară cu amprentele stâlpilor și pereților din etalonul independent."""
    erori, la_pereti = [], 0
    E = inst["etalon"]
    for etaj in inst["etaje"]:
        am = _amprente(E, etaj)
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        for g in pr.grinzi:
            for d in g.deschideri:
                bare = [E["bare"][n] for n in d.nume.split("+")]
                ux, uy = bare[0]["cj"][0] - bare[0]["ci"][0], bare[0]["cj"][1] - bare[0]["ci"][1]
                n = (ux * ux + uy * uy) ** 0.5
                ux, uy = ux / n, uy / n
                pts = sorted((p for b in bare for p in (b["ci"], b["cj"])), key=lambda p: p[0] * ux + p[1] * uy)
                zone = []
                for P, u, r in ((pts[0], (ux, uy), d.reazem_st), (pts[-1], (-ux, -uy), d.reazem_dr)):
                    z = max((i[1] for a in am if (i := _interval(a, P, u)) and i[0] <= TOL and i[1] >= -TOL),
                            default=0.0)
                    if not isclose(r.get("zona") or 0.0, z, abs_tol=1e-3):
                        erori.append(f"{etaj} {d.eticheta}: {r['tip']} zona {r.get('zona')} față de {z:.2f}")
                    la_pereti += r["tip"] == "perete" and z > 0
                    zone.append(z)
                # lumina folosită de calcul (V din capacitate): distanța dintre capete minus cele două porțiuni
                ax = (pts[-1][0] - pts[0][0]) * ux + (pts[-1][1] - pts[0][1]) * uy
                if not isclose(d.lumina(), ax - sum(zone), abs_tol=2e-3):
                    erori.append(f"{etaj} {d.eticheta}: lumina {d.lumina():.3f} față de {ax - sum(zone):.3f}")
    assert la_pereti > 20, la_pereti
    assert not erori, "\n".join(erori)


# ---------------------------------------------------------------- 18. toate grinzile etajelor


def test_lanturile_afisate_sunt_cele_importate_si_cele_din_geometrie(inst, tmp_path):
    for etaj in inst["etaje"]:
        reale = _etichete_reale(inst, etaj)
        with pytest.MonkeyPatch.context() as mp:
            sap = SapReluat(inst["jurnal"])
            mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
            afisate = cli("etabs", "lanturi", etaj, "--toate", "--doar-stalpi-pereti", "--perete-max", "1")["lanturi"]
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        asteptate = {frozenset(c) for c in lanturi_asteptate(inst["etalon"], etaj, 1.0)[0]}
        assert {frozenset(set(l["etichete"]) & reale) for l in afisate} == _lanturi_program(pr, reale) == asteptate
        numarate = Counter(e for c in asteptate for e in c)
        assert set(numarate) == reale and set(numarate.values()) == {1}
        # deschiderile: fiecare grindă reală într-o singură deschidere, deschiderile cu L₀ ≤ L
        for l in afisate:
            assert all(0 < d["L0"] <= d["L"] + 1e-9 for d in l["deschideri"])


def test_importul_complet_nu_dubleaza_o_bara_importata_separat(inst, tmp_path):
    etaj = inst["etaje"][0]
    importa(tmp_path, inst, etaj, 1.0, "p.grinzi", "B127")
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        r = cli("etabs", "importa", tmp_path / "p.grinzi", etaj, "--toate", "--doar-stalpi-pereti", "--perete-max", 1)
    pr = Proiect.incarca(tmp_path / "p.grinzi")
    reale = _etichete_reale(inst, etaj)
    numarate = Counter(m for g in pr.grinzi for m in g.membri if m in reale)
    assert numarate["B127"] == 1 and r["inlocuite"]  # corectat 07.12.2026: înlocuită, cu avertisment


# ---------------------------------------------------------------- 15. pachetul: înfășurătoarea, din etalon


@pytest.fixture(scope="module")
def pachet(inst, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pachet")
    for etaj in inst["etaje"]:
        cale = importa(tmp, inst, etaj, nume="pachet.grinzi")
    rez = cli("proiect", "pachet", cale, PACHET, *inst["etaje"])
    return cale, rez, Proiect.incarca(cale)


def _surse(pr, g):
    dupa_id = {x.id: x for x in pr.grinzi}
    return [dupa_id[i] for i in g.surse_pachet]


def test_pachetul_acopera_fiecare_grinda_sursa_o_data_si_aceeasi_pozitie_in_plan(inst, pachet):
    _, _, pr = pachet
    pachete = [g for g in pr.grinzi if g.pachet == PACHET]
    surse = Counter(i for g in pachete for i in g.surse_pachet)
    assert set(surse) == {g.id for g in pr.grinzi if not g.pachet} and set(surse.values()) == {1}
    E = inst["etalon"]["bare"]
    for g in pachete:
        s = _surse(pr, g)
        assert sorted(x.etaj for x in s) == sorted(inst["etaje"]), g.titlu  # schema e aceeași pe P, E1, E2
        # aceeași grindă fizică: capetele în plan coincid pe toate nivelurile
        plan = {tuple(round(c, 3) for b in d.nume.split("+") for c in (*E[b]["ci"][:2], *E[b]["cj"][:2]))
                for x in s for d in x.deschideri[:1]}
        assert len(plan) == 1, g.titlu


def test_pachetul_ia_infasuratoarea_din_etabs_si_nivelul_de_provenienta(inst, pachet):
    _, _, pr = pachet
    extrem = {"M_min_I": min, "M_min_J": min, "M_max_I": max, "M_max_J": max, "M_max": max, "V_G_I": max,
              "V_G_J": max}
    cheie_sursa = {"M_min_I": "I.M_min", "M_min_J": "J.M_min", "V_G_I": "I.V_G", "V_G_J": "J.V_G",
                   "M_max_I": "I.M_max", "M_max_J": "J.M_max"}
    erori, verificate = [], 0
    for g in (x for x in pr.grinzi if x.pachet == PACHET):
        s = _surse(pr, g)
        for k, d in enumerate(g.deschideri):
            pe_nivel = {x.etaj: asteptat(inst["etalon"], x.deschideri[k].nume.split("+"), x.pozitie,
                                         inst["seism"], inst["grav"]).__dict__ for x in s}
            p = din_proiect(d)
            for m, f in extrem.items():
                a = f(v[m] for v in pe_nivel.values())
                if not isclose(p[m], a, rel_tol=1e-9, abs_tol=1e-6):
                    erori.append(f"{d.eticheta} {m}: pachet {p[m]:.3f}, ETABS {a:.3f}")
                if m in cheie_sursa:
                    nivel = d.etabs["surse_pachet"][cheie_sursa[m]]["etaj"]
                    if not isclose(pe_nivel[nivel][m], a, rel_tol=1e-9, abs_tol=1e-6):
                        erori.append(f"{d.eticheta} {m}: proveniența {nivel} nu are valoarea extremă")
            for m in ("b", "h", "L_ax"):
                assert all(isclose(p[m], v[m], abs_tol=1e-6) for v in pe_nivel.values()), (d.eticheta, m)
            assert d.intrari["L0"] == pytest.approx(s[0].deschideri[k].lumina())
            verificate += 1
    assert verificate and not erori, "\n".join(erori[:30])


def test_pachetul_reincarcat_si_calculat(pachet, tmp_path):
    cale, _, pr = pachet
    assert Proiect.incarca(cale).ca_dict() == pr.ca_dict()
    d = cli("calcul", cale, "--etaj", PACHET, cod=None)
    assert {g["etaj"] for g in d["grinzi"]} == {PACHET}


# ---------------------------------------------------------------- 16. variante: un nivel cu altă schemă


def test_un_nivel_cu_alta_schema_da_variante(inst, tmp_path):
    """E1 vine dintr-un alt proiect, importat cu pragul de 0.40 m, care rupe cele 4 lanțuri peste pereții
    perpendiculari; pe P și E2 rămân continue. Proiectele se reunesc cu `proiect importa`."""
    etaje = inst["etaje"]
    if len(etaje) < 3:
        pytest.skip("trebuie trei etaje complete")
    alt = etaje[1]
    for etaj in etaje:
        if etaj != alt:
            cale = importa(tmp_path, inst, etaj, 1.0, nume="v.grinzi")
    cli("proiect", "importa", cale, importa(tmp_path, inst, alt, 0.4, nume="alt.grinzi"))
    rez = cli("proiect", "pachet", cale, PACHET, *etaje)
    pr = Proiect.incarca(cale)
    pachete = [g for g in pr.grinzi if g.pachet == PACHET]
    assert len(pachete) == len(rez["grinzi"])
    surse = Counter(i for g in pachete for i in g.surse_pachet)
    assert set(surse) == {g.id for g in pr.grinzi if not g.pachet} and set(surse.values()) == {1}
    rupte = [l for l in lanturi_asteptate(inst["etalon"], alt, 1.0)[1] if l.reazem == "perete" and not l.punti]
    assert len(rupte) == 4
    dupa_id = {x.id: x for x in pr.grinzi}
    for l in rupte:
        variante = [g for g in pachete if g.titlu.startswith(l.a) and "[varianta" in g.titlu]
        assert len(variante) == 2, l.a
        niveluri = sorted(sorted(dupa_id[i].etaj for i in g.surse_pachet) for g in variante)
        assert niveluri == sorted([[alt], sorted(set(etaje) - {alt})])
        for g in variante:
            s = [dupa_id[i] for i in g.surse_pachet]
            assert len({len(x.deschideri) for x in s}) == 1
            for k, d in enumerate(g.deschideri):  # înfășurătoarea doar peste nivelurile variantei
                assert d.intrari["eforturi"]["I"]["M_min"] == min(x.deschideri[k].intrari["eforturi"]["I"]["M_min"]
                                                                   for x in s)
        # al doilea tronson, separat doar pe E1, devine un obiect de armare cu o singură sursă
        singur = [g for g in pachete if g.titlu == l.b]
        assert len(singur) == 1 and [dupa_id[i].etaj for i in singur[0].surse_pachet] == [alt]
