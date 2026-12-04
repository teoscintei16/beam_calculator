"""Redistribuirea pe verticală între grinzile aliniate (P 100-1/2013, 5.2.3.3.2; NP 007/2025, 4.1.6)."""

import json

import pytest

from beam_calculator import redistribuire_verticala as rv
from beam_calculator.calcul import calculeaza
from beam_calculator.cli import calculeaza_grinda, main
from beam_calculator.proiect import GrindaProiect, Proiect, date_deschidere, deschideri_manuale
from beam_calculator.propunere import Reguli, aplica, propune

ETAJE = ["E5", "E4", "E3", "E2", "E1", "P", "S1"]
S30 = rv.Setari(activa=True, limita=0.30, limita_cuplare=0.30)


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


def _sens(an, sens="J"):
    return next(s for s in an.sensuri if s.sens == sens)


def test_setarile_implicite_din_reguli():
    s = rv.Setari.din_reguli(Reguli())
    assert not s.activa and s.etaje == 2 and s.limita == pytest.approx(0.10)
    assert s.limita_cuplare == pytest.approx(0.20) and s.ordine == "proporțional" and s.armare_pusa_intai
    r = Reguli.din_dict({"redistribuire_verticala": True, "redistribuire_verticala_excluse": "S*, P"})
    s = rv.Setari.din_reguli(r)
    assert s.activa and rv.exclus("P", s.excluse) and not rv.exclus("E1", s.excluse)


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
    assert [x.etaj for x, _ in rv.stiva(pr, g, rv.Setari(etaje=1))] == ["E4", "E3", "E2"]
    assert len(rv.stiva(pr, g, rv.Setari(toleranta_L=1.5))) == 6  # cu toleranță mare intră și L = 6 m


def test_deficitul_e_preluat_de_etajele_vecine_cu_echilibru(M_max):
    pr = _proiect({"E5": 0.8, "E4": 0.85, "E3": 1.12, "E2": 0.9, "E1": 0.8}, M_max)
    g = pr.grinzi[2]
    assert propune(g).status == "insuficient"
    an = rv.analizeaza(pr, g, setari=S30)
    a = _sens(an)
    assert an.aplicabil and a.ok
    assert a.tinta.k == pytest.approx(int(1000 / 1.12) / 1000)
    assert {m.etaj for m in a.donatori} == {"E5", "E4", "E2", "E1"}
    assert sum((m.k - 1) * m.S for m in a.membri) == pytest.approx(0, abs=1e-6)  # echilibrul
    assert all(1 < m.k <= 1.3 + 1e-9 for m in a.donatori)
    assert not _sens(an, "I").necesar

    atinse = rv.aplica(pr, an)
    assert {x.etaj for x in atinse} == {"E5", "E4", "E3", "E2", "E1"}
    x = g.deschideri[0].intrari
    assert rv.factor(x, "J") == pytest.approx(a.tinta.k) and rv.factor(x, "I") == 1
    r = calculeaza(date_deschidere(g.deschideri[0], g.materiale, "E3"))
    assert r.sectiuni["dr"].M_Ed == pytest.approx(1.12 * M_max * a.tinta.k)
    assert r.sectiuni["st"].M_Ed == pytest.approx(0.3 * 1.12 * M_max)  # sensul „I” nemodificat
    assert any("verticală" in m for m in r.mesaje)
    assert propune(g).status == "ok"


def test_limita_implicita_de_10_la_suta(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.15, "E2": 0.8}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True))
    assert an.necesar and not an.ok and "10%" in _sens(an).motiv
    assert rv.analizeaza(pr, pr.grinzi[1], setari=S30).ok


def test_etajele_apropiate_intai(M_max):
    pr = _proiect({"E5": 0.8, "E4": 0.8, "E3": 1.05, "E2": 0.8, "E1": 0.8}, M_max)
    a = _sens(rv.analizeaza(pr, pr.grinzi[2], setari=rv.Setari(activa=True, ordine=rv.ORDINI[1])))
    k = {m.etaj: m.k for m in a.donatori}
    assert k["E4"] > 1 and k["E2"] > 1 and k["E5"] == 1 and k["E1"] == 1
    a = _sens(rv.analizeaza(pr, pr.grinzi[2], setari=rv.Setari(activa=True)))
    assert all(m.k > 1 for m in a.donatori)  # proporțional: toți


def test_grinzile_pe_pereti_au_limita_de_cuplare(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.3, "E2": 0.8}, M_max)
    for x in pr.grinzi:
        x.deschideri[0].reazem_st["tip"] = "perete"
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True, limita=0.30))
    assert not an.ok and "20%" in _sens(an).motiv
    assert any("cuplare" in w for w in an.avertizari)


def test_o_analiza_noua_inlocuieste_transferurile_vechi(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.08, "E2": 0.8}, M_max)
    g = pr.grinzi[1]
    rv.aplica(pr, rv.analizeaza(pr, g, setari=S30))
    assert rv.are_transferuri(pr, g)
    k = {x.etaj: rv.factor(x.deschideri[0].intrari, "J") for x in pr.grinzi}
    rv.aplica(pr, rv.analizeaza(pr, g, setari=S30))
    assert {x.etaj: rv.factor(x.deschideri[0].intrari, "J") for x in pr.grinzi} == pytest.approx(k)
    assert len(rv.anuleaza(pr, g)) == 3
    assert not rv.are_transferuri(pr, g)
    assert all(rv.factor(x.deschideri[0].intrari, "J") == 1 for x in pr.grinzi)


def test_peste_30_la_suta_nu_se_poate(M_max):
    pr = _proiect({"E4": 0.5, "E3": 1.5, "E2": 0.5}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True, limita=0.9))  # plafonată la 30 %
    assert an.necesar and not an.ok
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari.din_reguli(Reguli.din_dict(
        {"redistribuire_verticala_limita": 0.3})))
    assert not an.ok and "30%" in _sens(an).motiv
    assert rv.aplica(pr, an) == []


def test_rezerva_insuficienta_si_etaje_fara_rezerva(M_max):
    pr = _proiect({"E4": 1.05, "E3": 1.1, "E2": 0.99}, M_max)
    a = _sens(rv.analizeaza(pr, pr.grinzi[1], setari=S30))
    assert not a.ok and "rezerva" in a.motiv
    assert [m.etaj for m in a.deficitare] == ["E4"]


def _armeaza_cu_rezerva(x):
    """Armează grinda pentru momente cu 40 % mai mari, ca să aibă rezervă fără re-armare."""
    ef = x.deschideri[0].intrari["eforturi"]
    ef["J"]["M_min"] *= 1.4
    ef["I"]["M_max"] *= 1.4
    aplica(x, propune(x).solutie)
    ef["J"]["M_min"] /= 1.4
    ef["I"]["M_max"] /= 1.4
    calculeaza_grinda(x)


def test_rezerva_armarii_puse_se_foloseste_intai(M_max):
    pr = _proiect({"E4": 0.7, "E3": 1.05, "E2": 0.7}, M_max)
    for x in (pr.grinzi[0], pr.grinzi[2]):
        _armeaza_cu_rezerva(x)
    a = _sens(rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True)))
    assert a.ok and a.rezerva_act >= a.deficit
    assert not any(m.rearmare for m in a.donatori)


def test_avertizari_ductilitate_infrastructura_si_fara_vecini(M_max):
    pr = _proiect({"P": 0.8, "S1": 1.1}, M_max)
    pr.grinzi[0].deschideri[0].intrari["dc"] = "DCL"
    an = rv.analizeaza(pr, pr.grinzi[1], setari=S30)
    assert any("exclus" in w for w in an.avertizari)
    assert any("DCL" in w for w in an.avertizari)
    pr = _proiect({"E3": 1.1}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[0], setari=S30)
    assert any("Nicio grindă aliniată" in w for w in an.avertizari) and not an.ok


def test_aplica_si_rearmeaza(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.08, "E2": 0.8}, M_max)
    rez = rv.aplica_si_rearmeaza(pr, rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True)))
    assert sorted(x.etaj for x, _ in rez) == ["E2", "E3", "E4"] and all(st == "ok" for _, st in rez)
    rez = rv.aplica_si_rearmeaza(pr, rv.analizeaza(pr, pr.grinzi[1],
                                                   setari=rv.Setari(activa=True, rearmare=False)))
    assert all(st == "—" for _, st in rez)


def test_cli_vertical(tmp_path, capsys, M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.08, "E2": 0.8}, M_max)
    cale = tmp_path / "v.grinzi"
    pr.salveaza(cale)
    assert main(["vertical", str(cale), "B1@E3"]) == 1  # opțiunea e dezactivată implicit
    assert "dezactivată" in capsys.readouterr().err
    assert main(["vertical", str(cale), "B1@E3", "--permite", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["ok"] and d["necesar"] and d["fereastra"] == [["E4", 1], ["E3", 0], ["E2", -1]] and d["limita"] == 0.1
    assert main(["reguli", "seteaza", "--proiect", str(cale), "redistribuire_verticala=true"]) == 0
    assert main(["vertical", str(cale), "B1@E3", "--aplica"]) == 0
    capsys.readouterr()
    g = next(x for x in Proiect.incarca(cale).grinzi if x.etaj == "E3")
    assert g.deschideri[0].rezultat["ok"] and rv.factor(g.deschideri[0].intrari, "J") < 1
    assert main(["vertical", str(cale), "B1@E3", "--anuleaza"]) == 0
    capsys.readouterr()
    g = next(x for x in Proiect.incarca(cale).grinzi if x.etaj == "E3")
    assert rv.factor(g.deschideri[0].intrari, "J") == 1
