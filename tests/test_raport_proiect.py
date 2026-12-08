"""Raportul HTML spune același lucru ca proiectul și ca `calcul --json`, pe deschiderile reale armate de program
(instantaneele ETABS, regulile proiectantului): momente, momente capabile, lumina, etrierii pe zone, barele
înclinate, armarea, verdictul pe deschidere și în rezumat."""

from __future__ import annotations

import html as _html
import json
import re

import pytest

from beam_calculator import armare as arm
from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect, configuratie
from tests.etabs_inregistrare import SapReluat
from tests.test_etabs_instantanee import INSTANTANEE, cli, importa
from tests.test_reguli_propunere import MATERIALE_PE2, _reguli_teo

pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")
from beam_calculator.raport.raport import NUME  # noqa: E402  (numele secțiunilor din raport)


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def armat(request, tmp_path_factory):
    inst = json.loads(request.param.read_text(encoding="utf-8"))
    tmp = tmp_path_factory.mktemp("raport")
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        for caz in inst["cazuri"]:
            cale = importa(tmp, inst, caz["etaj"], *caz["bare"], nume="r.grinzi")
    pr = Proiect.incarca(cale)
    for g in pr.grinzi:
        g.materiale.update(MATERIALE_PE2)
    pr.salveaza(cale, copie=False)
    _reguli_teo().salveaza(tmp / "reguli.json")
    cli("armeaza", cale, "--reguli", tmp / "reguli.json")
    calcul = cli("calcul", cale, cod=None)
    rapoarte = {}
    for compact in (False, True):
        iesire = tmp / f"r{int(compact)}.html"
        cli("raport", cale, "-o", iesire, "--fara-schite", *(["--compact"] if compact else []))
        rapoarte[compact] = iesire.read_text(encoding="utf-8")
    return Proiect.incarca(cale), calcul, rapoarte


def _blocuri(html: str) -> dict[str, str]:
    out = {}
    for b in html.split('<div class="deschidere">')[1:]:
        eticheta = _html.unescape(re.search(r"– deschiderea \d+ · ([^<]+)</h2>", b).group(1))
        assert eticheta not in out
        out[eticheta] = b
    return out


def _json(calcul):
    return {d["eticheta"]: d for g in calcul["grinzi"] for d in g["deschideri"]}


def _deschideri(pr):
    return [(g, d) for g in pr.grinzi for d in g.deschideri]


def test_fiecare_deschidere_are_un_bloc_in_ambele_rapoarte(armat):
    pr, calcul, rapoarte = armat
    etichete = {d.eticheta for _, d in _deschideri(pr)}
    assert set(_blocuri(rapoarte[False])) == set(_blocuri(rapoarte[True])) == etichete == set(_json(calcul))


def test_momentele_si_momentele_capabile_din_raport(armat):
    pr, calcul, rapoarte = armat
    blocuri, js = _blocuri(rapoarte[False]), _json(calcul)
    for g, d in _deschideri(pr):
        ef = d.intrari["eforturi"]
        M_Ed = {"st": max(0.0, -ef["I"]["M_min"]), "dr": max(0.0, -ef["J"]["M_min"]),
                "jos": max(0.0, ef["I"]["M_max"], ef["J"]["M_max"], ef["camp"]["M_max"])}
        for k in ("st", "jos", "dr"):
            m = re.search(rf"<td class='t'>{re.escape(NUME[k])}</td><td>([-\d.]+)</td><td>([-\d.]+)</td>",
                          blocuri[d.eticheta])
            assert m, (d.eticheta, k)
            assert float(m.group(1)) == pytest.approx(M_Ed[k], abs=0.005), (d.eticheta, k)
            s = js[d.eticheta]["sectiuni"][k]
            assert float(m.group(1)) == pytest.approx(s["M_Ed"], abs=0.005)
            assert float(m.group(2)) == pytest.approx(s["M_Rd"], abs=0.005), (d.eticheta, k)
            assert d.rezultat["sectiuni"][k]["M_Rd"] == pytest.approx(s["M_Rd"])  # salvat în proiect = CLI


def test_lumina_armarea_si_etrierii_din_raport(armat):
    pr, calcul, rapoarte = armat
    blocuri, js = _blocuri(rapoarte[False]), _json(calcul)
    for g, d in _deschideri(pr):
        b = _html.unescape(blocuri[d.eticheta])
        assert f"L0 = {d.lumina():.3f} m" in re.sub(r"</?sub>", "", b), d.eticheta
        assert js[d.eticheta]["L0"] == pytest.approx(d.lumina())
        for k in ("st", "jos", "dr"):
            assert f"<b>{arm.text(configuratie(d.intrari, k))}</b>" in b, (d.eticheta, k)
        for o, s, n, c in d.intrari["etrieri"]:
            assert f"Ø{o:g}, {s:g} mm la reazem, {c if c is not None else s:g} mm în câmp ({n} ramuri)" in b


def test_etrierii_pe_zone_si_barele_inclinate_din_raportul_compact(armat):
    pr, calcul, rapoarte = armat
    blocuri, js = _blocuri(rapoarte[True]), _json(calcul)
    for g, d in _deschideri(pr):
        b, j = blocuri[d.eticheta], js[d.eticheta]
        randuri = re.findall(r"<tr><td>(I|câmp|J)</td><td>([^<]+)</td><td>([-\d.]+)</td><td>([-\d.]+)</td>", b)
        zone = {"I": "st", "câmp": "camp", "J": "dr"}
        assert {zone[z] for z, *_ in randuri} == set(j["etrieri_zone"]), d.eticheta
        for z, _, v_etr, v_rd in randuri:
            assert float(v_etr) == pytest.approx(j["etrieri_zone"][zone[z]]["V_etr"], abs=0.005)
            assert float(v_rd) == pytest.approx(j["etrieri_zone"][zone[z]]["V_Rd_s"], abs=0.005)
        if j["inclinate"]:
            m = re.search(r"A<sub>si</sub> (\d+) / (\d+) mm²", b)
            assert m and int(m.group(1)) == round(j["Asi_eff"]) and int(m.group(2)) == round(j["Asi_nec"])
            assert d.intrari["inclinate"]
        else:
            assert "Armături înclinate necesare" not in b


def test_inclinatele_din_raportul_complet(armat):
    pr, calcul, rapoarte = armat
    blocuri, js = _blocuri(rapoarte[False]), _json(calcul)
    cu = 0
    for g, d in _deschideri(pr):
        b, j = blocuri[d.eticheta], js[d.eticheta]
        assert ("armături înclinate necesare" in b) == j["inclinate"], d.eticheta
        if j["inclinate"]:
            n, o = d.intrari["inclinate"]
            assert f"{n}Ø{o:g} pe fiecare direcție" in b
            cu += 1
    assert cu > 0  # instantaneul P–E2 are grinzi scurte care cer bare înclinate


@pytest.mark.parametrize("compact", [False, True])
def test_verdictul_pe_deschidere_si_in_rezumat(armat, compact):
    pr, calcul, rapoarte = armat
    html, js = rapoarte[compact], _json(calcul)
    for et, b in _blocuri(html).items():
        concluzie = re.search(r"<b>Concluzie:</b> (.*?)</p>", b).group(1)
        asteptat = ("✘ Există" if not js[et]["ok"] else "⚠ Verificările sunt îndeplinite, cu atenționări"
                    if js[et]["atentionari"] else "✔ Toate verificările")  # ca `calcul` (OK cu atenționări)
        assert asteptat in concluzie, et
    for g, d in _deschideri(pr):
        rand = re.search(rf"<tr><td class='t'>D{d.index} · {re.escape(_html.escape(d.eticheta))}</td>(.*?)</tr>",
                         html).group(1)
        celule = re.findall(r"<td class='t'>(.*?)</td>", rand)
        assert celule[:3] == [_html.escape(arm.text(configuratie(d.intrari, k))) for k in ("jos", "st", "dr")]
        assert (("⚠" if js[d.eticheta]["atentionari"] else "✔") in celule[-1] and "NU" not in celule[-1]) ==             js[d.eticheta]["ok"]
    assert calcul["ok"] == all(j["ok"] for j in js.values())
