"""Redistribuirea pe verticală între grinzile aliniate (NP 007/2025, 4.1.6)."""

import json

import pytest

from beam_calculator import redistribuire_verticala as rv
from beam_calculator.calcul import calculeaza
from beam_calculator.cli import calculeaza_grinda, main
from beam_calculator.proiect import GrindaProiect, Proiect, date_deschidere, deschideri_manuale
from beam_calculator.propunere import Reguli, propune

ETAJE = ["E5", "E4", "E3", "E2", "E1", "P", "S1"]


def _grinda(etaj: str, M: float, L: float = 5.0, titlu: str = "B1") -> GrindaProiect:
    g = GrindaProiect(titlu, etaj=etaj, deschideri=deschideri_manuale(1, L))
    x = g.deschideri[0].intrari
    x.update(b=300.0, h=500.0, dc="DCH")
    # sensul „J”: M+ la I și M− la J (mari); sensul „I”: mic
    x["eforturi"] = {"I": {"M_max": M, "M_min": -0.3 * M, "V_G": -60.0},
                     "camp": {"M_max": 40.0, "M_min": 10.0, "V_G": 0.0},
                     "J": {"M_max": 0.3 * M, "M_min": -M, "V_G": 60.0}}
    return g


@pytest.fixture(scope="module")
def M_max() -> float:
    """MRd maxim al secțiunii 300 × 500 cu regulile implicite."""
    cap = rv.capacitate_maxima(_grinda("E3", 100.0))[0]
    return min(cap["jos"], cap["dr"])


def _proiect(factori: dict[str, float], M_max: float, etaje=None) -> Proiect:
    pr = Proiect(etaje=list(ETAJE) if etaje is None else etaje)
    pr.grinzi = [_grinda(e, f * M_max) for e, f in factori.items()]
    return pr


def test_ordinea_etajelor_din_nume():
    pr = Proiect(grinzi=[_grinda(e, 100) for e in ("E1", "S1", "E10", "P", "E2")])
    assert rv.ordine_etaje(pr) == ["E10", "E2", "E1", "P", "S1"]
    pr.etaje = ["E2", "E1"]  # ordinea din ETABS are prioritate
    assert rv.ordine_etaje(pr) == ["E2", "E1"]


def test_fereastra_doua_etaje_fara_infrastructura_si_doar_aliniate(M_max):
    pr = _proiect({e: 0.8 for e in ETAJE}, M_max)
    pr.grinzi.append(_grinda("E4", 0.8 * M_max, L=6.0))  # alt L: nu e aliniată
    pr.grinzi.append(_grinda("E2", 0.8 * M_max, titlu="B2"))  # altă grindă
    g = pr.grinzi[ETAJE.index("E1")]
    assert [(x.etaj, dz) for x, dz in rv.stiva(pr, g)] == [("E3", 2), ("E2", 1), ("E1", 0), ("P", -1)]
    g = pr.grinzi[ETAJE.index("E3")]
    assert [x.etaj for x, _ in rv.stiva(pr, g, etaje=1)] == ["E4", "E3", "E2"]


def test_deficitul_e_preluat_de_etajele_vecine_cu_echilibru(M_max):
    pr = _proiect({"E5": 0.8, "E4": 0.85, "E3": 1.12, "E2": 0.9, "E1": 0.8}, M_max)
    g = pr.grinzi[2]
    assert propune(g).status == "insuficient"
    an = rv.analizeaza(pr, g)
    a = next(s for s in an.sensuri if s.sens == "J")
    assert an.necesar and an.ok and a.ok
    assert a.tinta.k == pytest.approx(int(1000 / 1.12) / 1000)
    assert {m.etaj for m in a.donatori} == {"E5", "E4", "E2", "E1"}
    # echilibrul: suma momentelor de capăt se păstrează
    assert sum((m.k - 1) * m.S for m in [a.tinta] + a.donatori) == pytest.approx(0, abs=1e-6)
    assert all(1 < m.k <= 1.3 + 1e-9 for m in a.donatori)
    assert not next(s for s in an.sensuri if s.sens == "I").necesar

    atinse = rv.aplica(pr, an)
    assert {x.etaj for x in atinse} == {"E5", "E4", "E3", "E2", "E1"}
    x = g.deschideri[0].intrari
    assert rv.factor(x, "J") == pytest.approx(a.tinta.k) and rv.factor(x, "I") == 1
    r = calculeaza(date_deschidere(g.deschideri[0], g.materiale, "E3"))
    assert r.sectiuni["dr"].M_Ed == pytest.approx(1.12 * M_max * a.tinta.k)
    assert r.sectiuni["st"].M_Ed == pytest.approx(0.3 * 1.12 * M_max)  # sensul „I” nemodificat
    assert any("verticală" in m for m in r.mesaje)
    assert propune(g).status == "ok"


def test_o_analiza_noua_inlocuieste_transferurile_vechi(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.1, "E2": 0.8}, M_max)
    g = pr.grinzi[1]
    rv.aplica(pr, rv.analizeaza(pr, g))
    k = {x.etaj: rv.factor(x.deschideri[0].intrari, "J") for x in pr.grinzi}
    an = rv.analizeaza(pr, g)  # transferurile proprii nu se numără ca rezervă consumată
    rv.aplica(pr, an)
    assert {x.etaj: rv.factor(x.deschideri[0].intrari, "J") for x in pr.grinzi} == pytest.approx(k)
    assert rv.anuleaza(pr, g) == 3
    assert all(rv.factor(x.deschideri[0].intrari, "J") == 1 for x in pr.grinzi)


def test_peste_30_la_suta_nu_se_poate(M_max):
    pr = _proiect({"E4": 0.5, "E3": 1.5, "E2": 0.5}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[1])
    assert an.necesar and not an.ok
    assert "30%" in next(s for s in an.sensuri if s.necesar).motiv
    assert rv.aplica(pr, an) == []


def test_rezerva_insuficienta_si_etaje_fara_rezerva(M_max):
    pr = _proiect({"E4": 1.05, "E3": 1.1, "E2": 0.99}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[1])
    a = next(s for s in an.sensuri if s.necesar)
    assert not a.ok and "rezerva" in a.motiv
    assert [m.etaj for m in a.deficitare] == ["E4"]


def test_rezerva_armarii_puse_se_foloseste_intai(M_max):
    pr = _proiect({"E4": 0.7, "E3": 1.05, "E2": 0.7}, M_max)
    for x in (pr.grinzi[0], pr.grinzi[2]):  # vecinii armați cu armarea maximă: rezervă fără re-armare
        from beam_calculator.propunere import aplica
        x.deschideri[0].intrari["eforturi"]["J"]["M_min"] *= 1.4
        x.deschideri[0].intrari["eforturi"]["I"]["M_max"] *= 1.4
        p = propune(x)
        aplica(x, p.solutie)
        x.deschideri[0].intrari["eforturi"]["J"]["M_min"] /= 1.4
        x.deschideri[0].intrari["eforturi"]["I"]["M_max"] /= 1.4
        calculeaza_grinda(x)
    a = next(s for s in rv.analizeaza(pr, pr.grinzi[1]).sensuri if s.necesar)
    assert a.ok and a.rezerva_act >= a.deficit
    assert not any(m.rearmare for m in a.donatori)


def test_avertizari_ductilitate_si_infrastructura(M_max):
    pr = _proiect({"P": 0.8, "S1": 1.1}, M_max)
    pr.grinzi[0].deschideri[0].intrari["dc"] = "DCL"
    an = rv.analizeaza(pr, pr.grinzi[1])
    assert any("infrastructur" in w for w in an.avertizari)
    assert any("DCL" in w for w in an.avertizari)


def test_cli_vertical(tmp_path, capsys, M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.1, "E2": 0.8}, M_max)
    cale = tmp_path / "v.grinzi"
    pr.salveaza(cale)
    assert main(["vertical", str(cale), "B1@E3", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["ok"] and d["necesar"] and d["fereastra"] == [["E4", 1], ["E3", 0], ["E2", -1]]
    assert main(["vertical", str(cale), "B1@E3", "--aplica"]) == 0
    capsys.readouterr()
    pr2 = Proiect.incarca(cale)
    g = next(x for x in pr2.grinzi if x.etaj == "E3")
    assert g.deschideri[0].rezultat["ok"]
    assert rv.factor(g.deschideri[0].intrari, "J") < 1
    assert main(["vertical", str(cale), "B1@E3", "--anuleaza"]) == 0
    capsys.readouterr()
    assert rv.factor(next(x for x in Proiect.incarca(cale).grinzi if x.etaj == "E3").deschideri[0].intrari, "J") == 1


def test_regulile_redistribuirii_verticale():
    r = Reguli()
    assert (r.redistribuire_verticala_etaje, r.redistribuire_verticala_limita) == (2, 0.30)
    r2 = Reguli.din_dict({"redistribuire_verticala_excluse": "S*, P"})
    assert rv.exclus("P", r2.redistribuire_verticala_excluse) and not rv.exclus("E1", r2.redistribuire_verticala_excluse)

