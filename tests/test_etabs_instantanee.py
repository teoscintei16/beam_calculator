"""Importul ETABS pe date reale, fără ETABS și fără XML: reluarea instantaneelor capturate live.

Instantaneele (tests/date_etabs_locale/*.json, doar local) se fac cu tests/captura_etabs.py. Fiecare conține jurnalul
apelurilor COM ale programului și un etalon citit separat, direct prin COM. Valorile așteptate se calculează din etalon
în tests/etalon_independent.py, nu din program. Fără instantanee, testele se omit.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
from collections import Counter
from pathlib import Path

import pytest

from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect, configuratie
from tests.etabs_inregistrare import SapReluat
from tests.etalon_independent import asteptat, bare_reale, diferente

DOSAR = Path(__file__).resolve().parent / "date_etabs_locale"
INSTANTANEE = sorted(DOSAR.glob("*.json")) if DOSAR.is_dir() else []
pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")

KN_M_C, KIP_IN_F, N_MM_C = 6, 3, 9


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def inst(request) -> dict:
    return json.loads(request.param.read_text(encoding="utf-8"))


@pytest.fixture
def etabs(monkeypatch, inst):
    """Fabrică de SapReluat legat la `conexiune.ataseaza` (folosit de CLI și de interfață)."""
    def nou(unitati: int | None = None, selectie: dict | None = None) -> SapReluat:
        sap = SapReluat(inst["jurnal"])
        if unitati is not None:
            sap.stare.unitati = unitati
        if selectie is not None:
            sap.stare.combo = {c: c in selectie for c in sap.stare.combo}
            sap.stare.caz = {c: c in selectie for c in sap.stare.caz}
        monkeypatch.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        return sap
    return nou


def cli(*argv, cod: int | None = 0):
    """Comanda CLI în proces, cu --json. `cod=None`: codul de ieșire nu se verifică."""
    from beam_calculator import cli as modul
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rez = modul.main([*map(str, argv), "--json"])
    text = buf.getvalue()
    assert cod is None or rez == cod, text
    return json.loads(text) if text.strip() else None


def importa(tmp_path, inst, etaj, *bare, nume="p.grinzi"):
    cale = tmp_path / nume
    if not cale.exists():
        cli("proiect", "nou", cale, "--seism", inst["seism"], "--grav", inst["grav"])
    argumente = bare or ("--toate",)
    cli("etabs", "importa", cale, etaj, *argumente, "--doar-stalpi-pereti", "--perete-max", "1")
    return cale


def _stare(sap: SapReluat):
    s = sap.stare
    return s.unitati, dict(s.combo), dict(s.caz), list(s.multi)


# ---------------------------------------------------------------- 1. reluarea


def test_comenzile_capturate_se_reiau_fara_etabs(etabs, inst, tmp_path):
    etabs()
    for c in inst["comenzi"]:
        argv = [a.replace("<tmp>", str(tmp_path)) for a in c["argv"]]
        cli(*argv, cod=c["cod"])


# ---------------------------------------------------------------- 3. importul comparat cu etalonul independent


def _verifica_proiect(pr: Proiect, inst: dict) -> list[str]:
    erori = []
    for g in pr.grinzi:
        for d in g.deschideri:
            for k, (p, a) in diferente(d, inst["etalon"], g.pozitie, inst["seism"], inst["grav"]).items():
                erori.append(f"{g.etaj} {d.eticheta} {k}: proiect {p:.4f}, ETABS {a:.4f}")
    return erori


def test_importul_etajelor_complete_concorda_cu_etabs(etabs, inst, tmp_path):
    etabs()
    for etaj in inst["etaje"]:
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        assert not _verifica_proiect(pr, inst)


def test_importul_acopera_fiecare_grinda_reala_o_singura_data(etabs, inst, tmp_path):
    etabs()
    for etaj in inst["etaje"]:
        pr = Proiect.incarca(importa(tmp_path, inst, etaj, nume=f"{etaj}.grinzi"))
        importate = Counter(n for g in pr.grinzi for d in g.deschideri for n in d.nume.split("+"))
        reale = bare_reale(inst["etalon"], etaj)
        assert set(importate) == reale, (sorted(reale - set(importate)), sorted(set(importate) - reale))
        assert all(v == 1 for v in importate.values()), [n for n, v in importate.items() if v > 1]


def test_importul_dupa_etichete_concorda_cu_etabs(etabs, inst, tmp_path):
    etabs()
    for i, caz in enumerate(inst["cazuri"]):
        pr = Proiect.incarca(importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=f"c{i}.grinzi"))
        g, = pr.grinzi
        assert [d.eticheta for d in g.deschideri] == caz["bare"] or set(caz["bare"]) <= set(g.membri)
        assert not _verifica_proiect(pr, inst)


def test_comanda_grinda_da_capetele_si_extremele_etabs(etabs, inst):
    etabs()
    et = inst["etalon"]
    for caz in inst["cazuri"]:
        for eticheta in caz["bare"]:
            g = cli("etabs", "grinda", eticheta, caz["etaj"], "--seism", inst["seism"], "--grav", inst["grav"])
            nume, = [n for n, b in et["bare"].items() if (b["eticheta"], b["etaj"]) == (eticheta, caz["etaj"])]
            b = et["bare"][nume]
            a = asteptat(et, [nume], [b["ci"][:2], b["cj"][:2]], inst["seism"], inst["grav"])
            assert g["nume"] == nume
            assert (g["b"], g["h"]) == pytest.approx((a.b, a.h))
            assert g["L_ax"] == pytest.approx(math.dist(b["ci"], b["cj"]))
            assert g["capat_i"]["M_min"] == pytest.approx(a.M_min_I)
            assert g["capat_j"]["M_min"] == pytest.approx(a.M_min_J)
            assert max(g[k]["M_max"] for k in ("capat_i", "camp", "capat_j")) == pytest.approx(a.M_max)
            assert abs(g["capat_i"]["V_G"]) == pytest.approx(a.V_G_I)
            assert abs(g["capat_j"]["V_G"]) == pytest.approx(a.V_G_J)


def test_modelul_raporteaza_etajele_si_combinatiile_etabs(etabs, inst):
    etabs()
    m = cli("etabs", "model")
    assert m["etaje"] == inst["etalon"]["etaje_model"]
    assert set(m["combinatii"]) == set(inst["etalon"]["combinatii_model"])
    assert m["fisier"] == inst["etalon"]["fisier"]


# ---------------------------------------------------------------- 4. ETABS rămâne cum era


@pytest.mark.parametrize("unitati", [KIP_IN_F, N_MM_C])
def test_fiecare_comanda_lasa_unitatile_si_selectia_neschimbate(etabs, inst, tmp_path, unitati):
    """Starea de pornire e aleasă diferit de cea cerută de program (alte unități, alt caz selectat)."""
    caz = next(iter(SapReluat(inst["jurnal"]).stare.caz))
    sap = etabs(unitati=unitati, selectie={caz})
    initial = _stare(sap)
    for c in inst["comenzi"]:
        argv = [a.replace("<tmp>", str(tmp_path)) for a in c["argv"]]
        cli(*argv, cod=c["cod"])
        assert _stare(sap) == initial, f"starea ETABS schimbată după {argv[:3]}"
    assert "Results.FrameForce" in sap.apeluri


def test_nicio_comanda_nu_modifica_sau_salveaza_modelul(etabs, inst, tmp_path):
    sap = etabs()
    for c in inst["comenzi"]:
        cli(*[a.replace("<tmp>", str(tmp_path)) for a in c["argv"]], cod=c["cod"])
    # Doar citiri: Get*, Count, plus unitățile și selecția de ieșire (restaurate, vezi testul de mai sus).
    permise = {"SetPresentUnits", "Results.Setup.DeselectAllCasesAndCombosForOutput",
               "Results.Setup.SetComboSelectedForOutput", "Results.Setup.SetCaseSelectedForOutput",
               "Results.Setup.SetOptionMultiValuedCombo", "Results.FrameForce",
               "DatabaseTables.GetTableForDisplayArray"}
    scrieri = {a for a in sap.apeluri
               if a not in permise and not a.rsplit(".", 1)[-1].startswith(("Get", "Count"))}
    assert not scrieri


# ---------------------------------------------------------------- 5. unitățile din ETABS nu contează


def test_importul_nu_depinde_de_unitatile_setate_in_etabs(etabs, inst, tmp_path):
    caz = inst["cazuri"][0]
    rezultate = []
    for unitati in (KN_M_C, KIP_IN_F, N_MM_C):
        sap = etabs(unitati=unitati)
        pr = Proiect.incarca(importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=f"u{unitati}.grinzi"))
        assert sap.stare.unitati == unitati
        rezultate.append([(d.intrari, d.lumina()) for g in pr.grinzi for d in g.deschideri])
    assert rezultate[0] == rezultate[1] == rezultate[2]


# ---------------------------------------------------------------- 6. proiecte reale: salvare și încărcare


def test_proiect_real_salvare_reincarcare_identica(etabs, inst, tmp_path):
    etabs()
    cale = tmp_path / "real.grinzi"
    for caz in inst["cazuri"]:
        importa(tmp_path, inst, caz["etaj"], *caz["bare"], nume=cale.name)
    pr = Proiect.incarca(cale)
    assert len(pr.grinzi) == len(inst["cazuri"])
    copie = pr.salveaza(tmp_path / "copie.grinzi", copie=False)
    assert Proiect.incarca(copie).ca_dict() == pr.ca_dict()
    assert copie.read_bytes() == Proiect.incarca(copie).salveaza(tmp_path / "copie2.grinzi", copie=False).read_bytes()
    initial = cale.read_bytes()
    pr.note = "modificat"
    pr.salveaza(cale)
    assert cale.with_name(cale.name + ".bak").read_bytes() == initial
    assert Proiect.incarca(cale).note == "modificat"


def test_proiect_real_calculul_e_acelasi_dupa_reincarcare(etabs, inst, tmp_path):
    etabs()
    cale = importa(tmp_path, inst, inst["cazuri"][0]["etaj"], *inst["cazuri"][0]["bare"])
    # armarea implicită a importului nu verifică grinzile reale: codul 2 (neverificat) e așteptat
    inainte = cli("calcul", cale, cod=None)
    cli("calcul", cale, "--salveaza", cod=None)
    assert cli("calcul", cale, cod=None) == inainte
    pr = Proiect.incarca(cale)
    assert all(d.rezultat for g in pr.grinzi for d in g.deschideri)


def test_recitirea_pastreaza_armarea_si_reface_eforturile(etabs, inst, tmp_path):
    etabs()
    caz = inst["cazuri"][0]
    cale = importa(tmp_path, inst, caz["etaj"], *caz["bare"])
    g, = Proiect.incarca(cale).grinzi
    cli("grinda", "seteaza", cale, g.id, "--deschidere", "1", "jos=3Ø16", "etrieri=8/100/2/150")
    pr = Proiect.incarca(cale)
    pr.grinzi[0].deschideri[0].intrari["eforturi"]["I"]["M_min"] = -1.0  # stricat intenționat
    pr.salveaza(cale)
    cli("etabs", "reciteste", cale, g.id)
    d = Proiect.incarca(cale).grinzi[0].deschideri[0]
    assert configuratie(d.intrari, "jos") == (((3, 16.0),),)
    assert d.intrari["etrieri"] == [[8.0, 100.0, 2, 150.0]]
    assert not diferente(d, inst["etalon"], Proiect.incarca(cale).grinzi[0].pozitie, inst["seism"], inst["grav"])


def test_pachetul_pe_niveluri_ia_maximul_de_pe_fiecare_nivel(etabs, inst, tmp_path):
    if len(inst["etaje"]) < 2:
        pytest.skip("instantaneul are un singur etaj complet")
    etabs()
    cale = tmp_path / "pachet.grinzi"
    for etaj in inst["etaje"]:
        importa(tmp_path, inst, etaj, nume=cale.name)
    nume = "–".join((inst["etaje"][0], inst["etaje"][-1]))
    r = cli("proiect", "pachet", cale, nume, *inst["etaje"])
    pr = Proiect.incarca(cale)
    assert pr.pachete[nume] == inst["etaje"]
    sursa = {g.id: g for g in pr.grinzi}
    verificate = 0
    for info in r["grinzi"]:
        g = sursa[info["id"]]
        membri = [sursa[i] for i in info["surse"]]
        for k, d in enumerate(g.deschideri):
            ds = [m.deschideri[k] for m in membri]
            ef = d.intrari["eforturi"]
            assert ef["I"]["M_min"] == pytest.approx(min(x.intrari["eforturi"]["I"]["M_min"] for x in ds))
            assert ef["J"]["M_min"] == pytest.approx(min(x.intrari["eforturi"]["J"]["M_min"] for x in ds))
            assert abs(ef["I"]["V_G"]) == pytest.approx(max(abs(x.intrari["eforturi"]["I"]["V_G"]) for x in ds))
            assert abs(ef["J"]["V_G"]) == pytest.approx(max(abs(x.intrari["eforturi"]["J"]["V_G"]) for x in ds))
            assert d.intrari["b"] == min(x.intrari["b"] for x in ds)
            assert d.intrari["h"] == min(x.intrari["h"] for x in ds)
            verificate += 1
    assert verificate
    salvat = cale.read_bytes()
    assert Proiect.incarca(cale).ca_dict() == pr.ca_dict() and "–".encode() in salvat
