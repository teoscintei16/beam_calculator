"""Căutarea rapidă dă exact ce ar da calculul de la zero: comparatorul, metricile incrementale, copia, procesele."""

from __future__ import annotations

import itertools
import random
from concurrent.futures.process import BrokenProcessPool
from copy import deepcopy

import pytest

from beam_calculator.propunere import Reguli, construieste_model, paralel, propune
from beam_calculator.propunere.cautare import Cautare, FaraSolutie, Memorie, comparator_grinda
from beam_calculator.propunere.criterii import CRITERII, Comparator, compara
from beam_calculator.propunere.metrici_stare import CHEI_RAND1, Extindere, metrici_complete
from beam_calculator.propunere.motor import copie_de_lucru
from beam_calculator.propunere.paralel import numar_procese, propune_multe
from beam_calculator.redistribuire_automata import armeaza_tot
from beam_calculator.proiect import Proiect
from tests.scenarii import scenarii_fixe


def compara_referinta(a, b, criterii, reguli) -> int:
    """Comparatorul scris direct după reguli (implementarea dinaintea cheilor pregătite)."""
    lista = sorted({float(x) for x in reguli.diametre})
    pozitie = lambda d: min(range(len(lista)), key=lambda i: abs(lista[i] - d))  # noqa: E731
    for c in criterii:
        if not c.activ or c.cheie not in CRITERII:
            continue
        if c.cheie != "diametru_max":
            if abs(a[c.cheie] - b[c.cheie]) > 1e-9:
                return -1 if a[c.cheie] < b[c.cheie] else 1
        elif a["dmax"] != b["dmax"]:
            prag = (c.prag or 0) * (max(a["zone"], b["zone"], 1) if reguli.prag_bare_pe_zona else 1)
            trepte = 1 if c.trepte is None else int(c.trepte)
            if abs(a["bare"] - b["bare"]) <= prag and abs(pozitie(a["dmax"]) - pozitie(b["dmax"])) >= trepte:
                return -1 if a["dmax"] < b["dmax"] else 1
    return 0


def grinzi_scenarii(n):
    """Scenariile fixe cu mai multe deschideri întâi: acolo sunt vecinătăți, simetrii și reazeme comune."""
    return sorted(scenarii_fixe(), key=lambda s: -len(s.grinda.deschideri))[:n]


@pytest.mark.parametrize("pe_zona", [True, False])
def test_comparatorul_cu_chei_e_cel_din_reguli(pe_zona):
    r, rng = Reguli(prag_bare_pe_zona=pe_zona), random.Random(1)
    chei = {c.cheie for c in (*r.criterii_simpla, *r.criterii_continua)} | set(CRITERII)
    stari = [{**{c: rng.randint(0, 2) for c in chei}, "dmax": rng.choice(r.diametre), "bare": rng.randint(4, 14),
              "zone": rng.randint(1, 4)} for _ in range(60)]
    for criterii in (r.criterii_simpla, r.criterii_continua):
        c = Comparator(criterii, r)
        for a, b in itertools.product(stari, stari):
            asteptat = compara_referinta(a, b, criterii, r)
            assert c.compara(c.cheie(a), c.cheie(b)) == compara(a, b, criterii, r) == asteptat


def test_comparatorul_grinzii_pune_intai_randul_1_comun():
    for sc in grinzi_scenarii(6):
        model = construieste_model(sc.grinda, sc.reguli)
        c = comparator_grinda(model, sc.reguli)
        assert isinstance(c, Comparator)
        if model.reazeme_rand1:
            baza = {x: 0 for x in (*CRITERII, *CHEI_RAND1)} | {"dmax": 20.0, "bare": 4, "zone": 1}
            assert c.compara(c.cheie(baza), c.cheie(baza | {CHEI_RAND1[0]: 1})) == -1


@pytest.mark.parametrize("k", range(6))
def test_metricile_incrementale_sunt_cele_complete(k):
    sc = grinzi_scenarii(6)[k]
    model = construieste_model(sc.grinda, sc.reguli)
    c = Cautare(model, sc.reguli, sc.reguli.profile[0], Memorie())
    rng, stare = random.Random(k), {}
    for e in model.ordine():
        fise = c.valide(e)
        if not fise:
            continue
        x = Extindere(c.legaturi, e, stare)
        for f in rng.sample(fise, min(8, len(fise))):
            complet = metrici_complete(model, sc.reguli, {**{a: b.v for a, b in stare.items()}, e: f.v})
            assert x.valori(f) == complet == c.metrici({**{a: b.v for a, b in stare.items()}, e: f.v})
        stare[e] = rng.choice(fise)
    assert stare


def test_memoria_comuna_nu_schimba_rezultatul():
    def cauta(model, reguli, memorie):
        out = []
        for p in reguli.profile:
            try:
                out.append([{e: v.cfg for e, v in s.items()} for s, _ in Cautare(model, reguli, p, memorie()).cauta()])
            except FaraSolutie as ex:
                out.append(str(ex))
        return out

    sc = grinzi_scenarii(1)[0]
    model, comuna = construieste_model(sc.grinda, sc.reguli), Memorie()
    assert cauta(model, sc.reguli, lambda: comuna) == cauta(model, sc.reguli, Memorie)


def test_copia_de_lucru_nu_atinge_originalul():
    g = grinzi_scenarii(1)[0].grinda
    inainte, c = deepcopy(g), copie_de_lucru(g)
    assert c == g
    for d in c.deschideri:
        for k, v in d.intrari.items():
            if k in ("surse", "diagrama_V_G"):  # rămân comune: propunerea nu le modifică
                continue
            if isinstance(v, dict):
                v["nou"] = 1
            elif isinstance(v, list):
                v.append(1)
        d.intrari["b"] = -1
    assert g == inainte


# ---------------------------------------------------------------- pe procese


def test_numarul_de_procese(monkeypatch):
    monkeypatch.setattr(paralel.os, "cpu_count", lambda: 8)
    assert [numar_procese(28), numar_procese(28, 2), numar_procese(28, 50), numar_procese(5)] == [6, 2, 6, 5]
    assert numar_procese(3) == 1
    monkeypatch.setattr(paralel.os, "cpu_count", lambda: 2)
    assert numar_procese(28) == 1


def patru_grinzi():
    out = [deepcopy(sc.grinda) for sc in scenarii_fixe() if len(sc.grinda.deschideri) == 1][:4]
    for i, g in enumerate(out):
        g.id = f"g{i}"
    return out


def esenta(p):
    return p.status, p.mesaje, p.solutie and (p.solutie.armare, p.solutie.metrici), p.verificare


def test_procesele_dau_acelasi_rezultat(monkeypatch):
    monkeypatch.setattr(paralel.os, "cpu_count", lambda: 4)
    grinzi, pasi = patru_grinzi(), []
    pe_rand = [esenta(propune(g, Reguli())) for g in grinzi]
    rez = propune_multe(grinzi, Reguli(), 2, lambda k, n, t: pasi.append((k, n)))
    assert [esenta(p) for p in rez] == pe_rand
    assert pasi[0] == (0, 4) and [k for k, _ in pasi] == sorted(k for k, _ in pasi)


def test_oprirea_si_revenirea_la_un_proces(monkeypatch):
    grinzi = patru_grinzi()
    assert propune_multe(grinzi, Reguli(), 1, lambda k, n, t: k < 2)[2:] == [None, None]
    monkeypatch.setattr(paralel.os, "cpu_count", lambda: 4)
    assert propune_multe(grinzi, Reguli(), 2, lambda k, n, t: False) == [None] * 4

    class Cade:
        def __init__(self, n):
            pass

        def submit(self, *_):
            raise BrokenProcessPool("nu pornește")

        def shutdown(self, **_):
            pass

    monkeypatch.setattr(paralel, "ProcessPoolExecutor", Cade)
    assert all(p.status for p in propune_multe(grinzi, Reguli(), 2))


def test_o_grinda_cu_eroare_nu_opreste_restul(monkeypatch):
    original = paralel.propune
    monkeypatch.setattr(paralel, "propune", lambda g, r: original(g, r) if g.id != "g1" else 1 / 0)
    grinzi = patru_grinzi()
    rez = propune_multe(grinzi, Reguli(), 1)
    assert isinstance(rez[1], Exception) and all(not isinstance(rez[i], Exception) for i in (0, 2, 3))
    stari = armeaza_tot(Proiect(grinzi=grinzi), pasi=(), procese=1)
    assert [st.stare == "eroare" for st in stari] == [False, True, False, False]
