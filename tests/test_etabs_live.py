"""Teste opționale de integrare cu ETABS prin COM, pe un model analizat și deschis."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from beam_calculator.etabs import citire
from beam_calculator.etabs.conexiune import EtabsError, ataseaza, ok
from beam_calculator.proiect import Proiect, configuratie


pytestmark = pytest.mark.etabs_live
RADACINA = Path(__file__).resolve().parents[1]


def _caz(text):
    nivel, sep, bare = text.partition(":")
    etichete = [b.strip() for b in bare.split(",")]
    if not sep or not nivel.strip() or any(not b for b in etichete) or len(set(etichete)) != len(etichete):
        raise pytest.UsageError(f"--etabs-caz {text!r}: formatul este ETAJ:BARĂ sau ETAJ:BARĂ1,BARĂ2.")
    return nivel.strip(), etichete


@pytest.fixture(scope="module")
def conexiune_live(pytestconfig):
    if not pytestconfig.getoption("--etabs-live"):
        pytest.skip("Pornește explicit testele pe ETABS cu --etabs-live.")
    pid = pytestconfig.getoption("--etabs-pid")
    seism = pytestconfig.getoption("--etabs-seism")
    grav = pytestconfig.getoption("--etabs-grav")
    cazuri = [_caz(x) for x in pytestconfig.getoption("--etabs-caz")]
    if not seism or not grav or not cazuri:
        raise pytest.UsageError("--etabs-live cere --etabs-caz, --etabs-seism și --etabs-grav.")
    try:
        sap = ataseaza(pid)
    except (EtabsError, ImportError) as e:
        pytest.fail(f"ETABS live nu este accesibil prin COM. {e}", pytrace=False)
    lista = set(citire.combinatii(sap))
    assert {seism, grav} <= lista, "Combinațiile cerute lipsesc din modelul ETABS deschis."
    assert {nivel for nivel, _ in cazuri} <= set(citire.etaje(sap)), "Cel puțin un etaj cerut lipsește din model."
    return sap, pid, seism, grav, cazuri


def _cli(*comanda, cod=0):
    rezultat = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "beam_calculator", *map(str, comanda), "--json"],
        cwd=RADACINA, capture_output=True, encoding="utf-8", timeout=180,
    )
    assert rezultat.returncode == cod, rezultat.stdout + rezultat.stderr
    return json.loads(rezultat.stdout)


def _pid(pid):
    return ("--pid", str(pid)) if pid is not None else ()


def _selectie(sap):
    setup = sap.Results.Setup
    cazuri = ok(sap.LoadCases.GetNameList(), "LoadCases.GetNameList")[1]
    combos = {c: bool(ok(setup.GetComboSelectedForOutput(c))[0]) for c in citire.combinatii(sap)}
    cases = {c: bool(ok(setup.GetCaseSelectedForOutput(c))[0]) for c in cazuri}
    optiune = setup.GetOptionMultiValuedCombo()
    return sap.GetPresentUnits(), combos, cases, tuple(optiune)


def test_model_live_potrivit_cu_instanta_com(conexiune_live):
    sap, pid, seism, grav, _ = conexiune_live
    model = _cli("etabs", "model", *_pid(pid))
    assert model["fisier"] == str(sap.GetModelFilename()) and Path(model["fisier"]).suffix.lower() == ".edb"
    assert model["etaje"] == citire.etaje(sap)
    assert {seism, grav} <= set(model["combinatii"])


def test_grinzi_live_statii_provenienta_si_restaurare(conexiune_live):
    sap, pid, seism, grav, cazuri = conexiune_live
    initial = _selectie(sap)
    incercate = set()
    for nivel, bare in cazuri:
        for eticheta in bare:
            if (nivel, eticheta) in incercate:
                continue
            incercate.add((nivel, eticheta))
            g = _cli("etabs", "grinda", eticheta, nivel, "--seism", seism, "--grav", grav, *_pid(pid))
            assert (g["eticheta"], g["etaj"]) == (eticheta, nivel)
            assert g["b"] > 0 and g["h"] > 0 and 0 < g["L_liber"] <= g["L_ax"]
            assert g["capat_i"]["statie"] < g["camp"]["statie"] < g["capat_j"]["statie"]
            for loc in ("capat_i", "camp", "capat_j"):
                randuri = g[loc]["randuri_seism"]
                assert {r["obiect"] for r in randuri} == {g["nume"]}
                assert {r["caz"] for r in randuri} == {seism}
                assert {r["caz"] for r in g[loc]["randuri_grav"]} == {grav}
                assert math.isfinite(g[loc]["M_max"]) and math.isfinite(g[loc]["V_G"])
                assert g[loc]["M_max"] == max(r["M3"] for r in randuri)
            assert g["extreme"]["V_G_abs"]["caz"] == grav
    assert _selectie(sap) == initial


def test_iesirea_etabs_se_restaureaza_dupa_exceptie(conexiune_live):
    sap, _, seism, _, _ = conexiune_live
    initial = _selectie(sap)
    with pytest.raises(RuntimeError, match="Oprire intenționată"):
        with citire.selectie_iesire(sap, seism):
            raise RuntimeError("Oprire intenționată din test")
    assert _selectie(sap) == initial


def test_import_live_proiecte_salvare_reincarcare_recitire(conexiune_live, tmp_path):
    _, pid, seism, grav, cazuri = conexiune_live
    for i, (nivel, bare) in enumerate(cazuri):
        cale = tmp_path / f"import_live_{i}.grinzi"
        _cli("proiect", "nou", cale, "--seism", seism, "--grav", grav)
        comanda = ("etabs", "importa", cale, nivel, *bare, "--doar-stalpi-pereti", "--perete-max", "1", *_pid(pid))
        rezultat = _cli(*comanda)
        assert len(rezultat["adaugate"]) == 1
        pr = Proiect.incarca(cale)
        g, = pr.grinzi
        assert g.id == rezultat["adaugate"][0]["id"] and g.sursa == "etabs" and g.etaj == nivel
        assert set(bare) <= set(g.membri)
        assert g.deschideri and all(d.etabs and d.etabs["extreme"] for d in g.deschideri)
        assert (pr.combinatie_seismica, pr.combinatie_gravitationala) == (seism, grav)
        fisier_initial = cale.read_bytes()
        repetat = _cli(*comanda)
        assert not repetat["adaugate"] and len(repetat["sarite"]) == 1
        assert cale.read_bytes() == fisier_initial
        _cli("grinda", "seteaza", cale, g.id, "--deschidere", "1", "jos=3Ø16", "etrieri=8/100/2/150")
        inainte = Proiect.incarca(cale).grinda(g.id).deschideri[0]
        assert _cli("etabs", "reciteste", cale, g.id, *_pid(pid))["recitite"][0]["id"] == g.id
        dupa = Proiect.incarca(cale).grinda(g.id).deschideri[0]
        assert configuratie(dupa.intrari, "jos") == (((3, 16.0),),)
        assert dupa.intrari["etrieri"] == [[8.0, 100.0, 2, 150.0]]
        assert dupa.intrari["eforturi"] == inainte.intrari["eforturi"]
        assert dupa.lumina() == pytest.approx(inainte.lumina())


def test_lanturi_si_schita_etajului_live(conexiune_live, tmp_path):
    pytest.importorskip("PySide6")
    _, pid, _, _, cazuri = conexiune_live
    for i, (nivel, bare) in enumerate(cazuri):
        optiuni = ("--doar-stalpi-pereti", "--perete-max", "1", *_pid(pid))
        lanturi = _cli("etabs", "lanturi", nivel, "--toate", *optiuni)["lanturi"]
        assert lanturi and all(l["etaj"] == nivel for l in lanturi)
        assert set(bare) <= {b for l in lanturi for b in l["etichete"]}
        svg = tmp_path / f"etaj_live_{i}.svg"
        r = _cli("etabs", "schita", nivel, "--lant", *bare, "-o", svg, *optiuni)
        assert r["lanturi"] == len(lanturi)
        assert "<svg" in svg.read_text(encoding="utf-8")
