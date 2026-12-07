"""Teste live pe ETABS-ul deschis, cu etalonul independent și cu instantaneele locale.

    python -m pytest tests/test_etabs_live_instantanee.py --etabs-live [--etabs-pid 26720]

Etajele și barele se iau din instantaneele din tests/date_etabs_locale (tests/captura_etabs.py). Comenzile rulează în
proces, cu atașarea reală la ETABS; nu se folosește niciun export XML.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect
from tests.captura_etabs import etalon as citeste_etalon
from tests.etabs_inregistrare import SapReluat, stare_initiala
from tests.test_etabs_instantanee import INSTANTANEE, _verifica_proiect, cli, importa

pytestmark = [pytest.mark.etabs_live,
              pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")]

KN_M_C, KIP_IN_F, N_MM_C = 6, 3, 9


@pytest.fixture(scope="module")
def sap(pytestconfig):
    if not pytestconfig.getoption("--etabs-live"):
        pytest.skip("Pornește explicit testele pe ETABS cu --etabs-live.")
    try:
        return conexiune.ataseaza(pytestconfig.getoption("--etabs-pid"))
    except conexiune.EtabsError as e:
        pytest.fail(f"ETABS live nu este accesibil prin COM. {e}", pytrace=False)


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def inst(request) -> dict:
    return json.loads(request.param.read_text(encoding="utf-8"))


@pytest.fixture
def live(monkeypatch, sap):
    monkeypatch.setattr(conexiune, "ataseaza", lambda pid=None: sap)
    return sap


def _etaje(inst):
    return sorted({*inst["etaje"], *(c["etaj"] for c in inst["cazuri"])})


def _stare_completa(sap):
    s = stare_initiala(sap)
    fisier = Path(sap.GetModelFilename(True))
    return {"unitati": s.unitati, "combo": s.combo, "caz": s.caz, "multi": s.multi,
            "blocat": bool(sap.GetModelIsLocked()), "fisier": str(fisier),
            "modificat_fisier": fisier.stat().st_mtime if fisier.exists() else None,
            "combinatii": list(sap.RespCombo.GetNameList()[1]), "bare": int(sap.FrameObj.Count())}


def _restaureaza(sap, s):
    setup = sap.Results.Setup
    setup.DeselectAllCasesAndCombosForOutput()
    for c, v in s["combo"].items():
        if v:
            setup.SetComboSelectedForOutput(c, True)
    for c, v in s["caz"].items():
        if v:
            setup.SetCaseSelectedForOutput(c, True)
    sap.SetPresentUnits(s["unitati"])


# ---------------------------------------------------------------- 2. modelul încă e cel din instantaneu


def test_modelul_deschis_concorda_cu_instantaneul(sap, inst):
    acum = citeste_etalon(sap, _etaje(inst), [inst["seism"], inst["grav"]])
    vechi = inst["etalon"]
    assert acum["fisier"] == vechi["fisier"], "alt model deschis decât la captură"
    assert set(acum["bare"]) == set(vechi["bare"]), "bare adăugate / șterse în model"
    schimbate = [n for n in vechi["bare"] if acum["bare"][n] != vechi["bare"][n]]
    assert not schimbate, f"geometrie / secțiune schimbată: {schimbate[:10]}"
    assert acum["sectiuni"] == vechi["sectiuni"]
    assert acum["pereti"] == vechi.get("pereti", acum["pereti"]), "pereți schimbați în model"
    diferite = []
    for n, combos in vechi["eforturi"].items():
        for combo, randuri in combos.items():
            noi = acum["eforturi"][n][combo]
            if len(noi) != len(randuri) or any(
                    abs(a[k] - b[k]) > 1e-6 * max(1.0, abs(b[k])) for a, b in zip(noi, randuri)
                    for k in ("statie", "M3", "V2", "P", "T")):
                diferite.append((vechi["bare"][n]["etaj"], vechi["bare"][n]["eticheta"], combo))
    assert not diferite, f"eforturi schimbate (analiza refăcută?): {diferite[:10]}; refă captura"


# ---------------------------------------------------------------- 3. importul live comparat cu cititorul independent


def test_importul_live_al_etajelor_concorda_cu_cititorul_independent(live, inst, tmp_path):
    etalon_live = citeste_etalon(live, inst["etaje"], [inst["seism"], inst["grav"]])
    for etaj in inst["etaje"]:
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        assert not _verifica_proiect(pr, {**inst, "etalon": etalon_live})


def test_importul_live_e_identic_cu_reluarea_instantaneului(live, inst, tmp_path, monkeypatch):
    for i, caz in enumerate(inst["cazuri"]):
        pr_live = Proiect.incarca(importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=f"live{i}.grinzi"))
        reluat = SapReluat(inst["jurnal"])
        monkeypatch.setattr(conexiune, "ataseaza", lambda pid=None: reluat)
        pr_rel = Proiect.incarca(importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=f"rel{i}.grinzi"))
        monkeypatch.setattr(conexiune, "ataseaza", lambda pid=None: live)
        fara_id = lambda pr: [{**g, "id": None} for g in pr.ca_dict()["grinzi"]]  # noqa: E731
        assert fara_id(pr_live) == fara_id(pr_rel)


# ---------------------------------------------------------------- 4. ETABS rămâne neatins


def test_comenzile_nu_schimba_starea_etabs(live, inst, tmp_path):
    original = _stare_completa(live)
    try:
        # o stare de pornire diferită de cea pe care o setează programul
        live.SetPresentUnits(N_MM_C)
        setup = live.Results.Setup
        setup.DeselectAllCasesAndCombosForOutput()
        caz = next(iter(original["caz"]))
        setup.SetCaseSelectedForOutput(caz, True)
        initial = _stare_completa(live)
        for c in inst["comenzi"]:
            argv = [a.replace("<tmp>", str(tmp_path)) for a in c["argv"]]
            cli(*argv, cod=c["cod"])
            assert _stare_completa(live) == initial, f"starea ETABS schimbată după {argv[:3]}"
    finally:
        _restaureaza(live, original)
    assert _stare_completa(live) == original


# ---------------------------------------------------------------- 5. unitățile setate în ETABS nu contează


def test_importul_live_nu_depinde_de_unitatile_din_etabs(live, inst, tmp_path):
    original = _stare_completa(live)
    caz = inst["cazuri"][0]
    rezultate = []
    try:
        for unitati in (KN_M_C, KIP_IN_F, N_MM_C):
            live.SetPresentUnits(unitati)
            pr = Proiect.incarca(importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=f"u{unitati}.grinzi"))
            assert live.GetPresentUnits() == unitati
            rezultate.append([(d.intrari, d.lumina()) for g in pr.grinzi for d in g.deschideri])
    finally:
        _restaureaza(live, original)
    assert rezultate[0] == rezultate[1] == rezultate[2]


# ---------------------------------------------------------------- 6. proiecte reale din ETABS: salvare / încărcare


def test_proiect_live_salvare_reincarcare_si_recitire(live, inst, tmp_path):
    cale = tmp_path / "live.grinzi"
    for caz in inst["cazuri"]:
        importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=cale.name)
    pr = Proiect.incarca(cale)
    assert len(pr.grinzi) == len(inst["cazuri"])
    assert Proiect.incarca(pr.salveaza(tmp_path / "copie.grinzi", copie=False)).ca_dict() == pr.ca_dict()
    initial = cale.read_bytes()
    cli("etabs", "reciteste", cale)
    recitit = Proiect.incarca(cale)
    assert [[d.intrari for d in g.deschideri] for g in recitit.grinzi] == \
           [[d.intrari for d in g.deschideri] for g in pr.grinzi]
    assert cale.with_name(cale.name + ".bak").read_bytes() == initial
    assert os.path.getsize(cale) > 0
