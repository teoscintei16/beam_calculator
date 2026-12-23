"""Redistribuirea pe verticală între grinzile aliniate (P 100-1/2013, 5.2.3.3.3 (6); NP 007/2025, 4.1.6)."""

import json

import pytest

from beam_calculator import redistribuire_verticala as rv
from beam_calculator.calcul import calculeaza
from beam_calculator.cli import calculeaza_grinda, main
from beam_calculator.proiect import GrindaProiect, Proiect, date_deschidere, deschideri_manuale
from beam_calculator.propunere import Reguli, aplica, propune

ETAJE = ["E5", "E4", "E3", "E2", "E1", "P", "S1"]
S30 = rv.Setari(activa=True, limita=0.30, limita_cuplare=0.30, cascada=False)
S30C = rv.Setari(activa=True, limita=0.30, limita_cuplare=0.30, cascada=True, cascada_max=6)
FARA = rv.Setari(cascada=False)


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
    assert not s.activa and s.etaje == 2 and s.limita == pytest.approx(0.05) and s.reducere_max == pytest.approx(0.20)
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
    assert [(x.etaj, dz) for x, dz in rv.stiva(pr, g, FARA)] == [("E3", 2), ("E2", 1), ("E1", 0), ("P", -1)]
    g = pr.grinzi[ETAJE.index("E3")]
    assert [x.etaj for x, _ in rv.stiva(pr, g, rv.Setari(etaje=1, cascada=False))] == ["E4", "E3", "E2"]
    assert len(rv.stiva(pr, g, rv.Setari(toleranta_L=1.5, cascada=False))) == 6  # cu toleranță mare intră și L = 6 m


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


def test_limita_implicita_de_5_la_suta(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.15, "E2": 0.8}, M_max)
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True))
    assert an.necesar and not an.ok and "5%" in _sens(an).motiv
    assert rv.analizeaza(pr, pr.grinzi[1], setari=S30).ok


def test_etajele_apropiate_intai(M_max):
    pr = _proiect({"E5": 0.8, "E4": 0.8, "E3": 1.05, "E2": 0.8, "E1": 0.8}, M_max)
    a = _sens(rv.analizeaza(pr, pr.grinzi[2], setari=rv.Setari(activa=True, ordine=rv.ORDINI[1])))
    k = {m.etaj: m.k for m in a.donatori}
    assert k["E4"] > 1 and k["E2"] > 1 and k["E5"] == 1 and k["E1"] == 1
    a = _sens(rv.analizeaza(pr, pr.grinzi[2], setari=rv.Setari(activa=True)))
    assert all(m.k > 1 for m in a.donatori)  # proporțional: toți


def test_grinzile_de_cuplare_au_limita_de_20(M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.3, "E2": 0.8}, M_max)
    for x in pr.grinzi:
        x.deschideri[0].reazem_st["tip"] = "perete"
    # implicit: un perete la un capăt și L₀/h = 10 → nu e grindă de cuplare, limita generală
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True, limita=0.30, reducere_max=0.30))
    assert an.ok and not any("cuplare" in w for w in an.avertizari)
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True, limita=0.30, reducere_max=0.30,
                                                          cuplare=rv.CUPLARE[2]))
    assert not an.ok and "20%" in _sens(an).motiv
    assert any("cuplare" in w for w in an.avertizari)


def test_criteriul_grinzii_de_cuplare():
    g = _grinda("E3", 100.0, L=1.4)  # h = 0.5 m: L₀/h = 2.8
    d = g.deschideri[0]
    assert not rv.de_cuplare(g)  # fără pereți
    d.reazem_st["tip"] = "perete"
    assert not rv.de_cuplare(g)  # perete doar la un capăt
    d.reazem_dr["tip"] = "perete"
    assert rv.de_cuplare(g)
    assert not rv.de_cuplare(g, rv.Setari(cuplare=rv.CUPLARE[1]))  # „niciuna”
    assert not rv.de_cuplare(g, rv.Setari(cuplare_L0_h=2.5))
    g = _grinda("E3", 100.0, L=3.05)  # L₀/h = 6.1, între pereți (ca B77): nu e de cuplare
    g.deschideri[0].reazem_st["tip"] = g.deschideri[0].reazem_dr["tip"] = "perete"
    assert not rv.de_cuplare(g) and rv.de_cuplare(g, rv.Setari(cuplare=rv.CUPLARE[2]))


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
        {"redistribuire_verticala_limita": 0.3, "redistribuire_reducere_maxima": 0.3})))
    assert not an.ok and "30%" in _sens(an).motiv
    an = rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari.din_reguli(Reguli.din_dict(
        {"redistribuire_verticala_limita": 0.3})))
    assert not an.ok and "reducerii combinate" in _sens(an).motiv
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
    pr = _proiect({"E4": 0.8, "E3": 1.04, "E2": 0.8}, M_max)
    rez = rv.aplica_si_rearmeaza(pr, rv.analizeaza(pr, pr.grinzi[1], setari=rv.Setari(activa=True)))
    assert sorted(x.etaj for x, _ in rez) == ["E2", "E3", "E4"] and all(st == "ok" for _, st in rez)
    rez = rv.aplica_si_rearmeaza(pr, rv.analizeaza(pr, pr.grinzi[1],
                                                   setari=rv.Setari(activa=True, rearmare=False)))
    assert all(st == "—" for _, st in rez)


def test_cli_vertical(tmp_path, capsys, M_max):
    pr = _proiect({"E4": 0.8, "E3": 1.04, "E2": 0.8}, M_max)
    cale = tmp_path / "v.grinzi"
    pr.salveaza(cale)
    assert main(["vertical", str(cale), "B1@E3"]) == 1  # opțiunea e dezactivată implicit
    assert "dezactivată" in capsys.readouterr().err
    assert main(["vertical", str(cale), "B1@E3", "--permite", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["ok"] and d["necesar"] and d["fereastra"] == [["E4", 1], ["E3", 0], ["E2", -1]] and d["limita"] == 0.05
    assert main(["reguli", "seteaza", "--proiect", str(cale), "redistribuire_verticala=true"]) == 0
    assert main(["vertical", str(cale), "B1@E3", "--aplica"]) == 0
    capsys.readouterr()
    g = next(x for x in Proiect.incarca(cale).grinzi if x.etaj == "E3")
    assert g.deschideri[0].rezultat["ok"] and rv.factor(g.deschideri[0].intrari, "J") < 1
    assert main(["vertical", str(cale), "B1@E3", "--anuleaza"]) == 0
    capsys.readouterr()
    g = next(x for x in Proiect.incarca(cale).grinzi if x.etaj == "E3")
    assert rv.factor(g.deschideri[0].intrari, "J") == 1


# ---------------------------------------------------------------- cascada

ETAJE7 = ["E7", "E6", "E5", "E4", "E3", "E2", "E1"]
CASCADA = {"E7": 0.7, "E6": 0.7, "E5": 1.05, "E4": 1.05, "E3": 1.08, "E2": 0.99, "E1": 0.99}


def test_cascada_vecinii_deficitari_cedeaza_si_fereastra_se_largeste(M_max):
    pr = _proiect(CASCADA, M_max, ETAJE7)
    g = pr.grinzi[4]  # E3
    assert not _sens(rv.analizeaza(pr, g, setari=S30)).ok  # fără cascadă: E4 / E5 nu au rezervă
    a = _sens(rv.analizeaza(pr, g, setari=S30C))
    assert a.ok and a.raza == 3
    assert {m.etaj for m in a.cedeaza} == {"E4", "E5"}
    assert "E6" in {m.etaj for m in a.donatori} and "E7" not in {m.etaj for m in a.membri}
    assert sum((m.k - m.k0) * m.S for m in a.membri) == pytest.approx(0, abs=1e-6)  # echilibrul
    for m in [a.tinta] + a.cedeaza:
        assert m.k <= m.cap_max + 1e-9
    assert any("cascadă" in t for t in rv.text_sens(a))


def test_cascada_aplica_si_anuleaza_de_pe_un_etaj_care_cedeaza(M_max):
    pr = _proiect(CASCADA, M_max, ETAJE7)
    g = pr.grinzi[4]
    an = rv.analizeaza(pr, g, setari=S30C)
    atinse = {x.etaj for x in rv.aplica(pr, an)}
    assert {"E3", "E4", "E5", "E6"} <= atinse
    e4 = pr.grinzi[3]
    assert rv.factor(e4.deschideri[0].intrari, "J") < 1 and rv.are_transferuri(pr, e4)
    assert {x.etaj for x in rv.anuleaza(pr, e4)} == atinse  # cascada pornită de la E3 se anulează și din E4
    assert not any(rv.are_factori(x.deschideri[0].intrari) for x in pr.grinzi)


def test_cascada_se_opreste_la_un_gol_de_etaje(M_max):
    pr = _proiect({"E7": 0.5, "E3": 1.08}, M_max, ETAJE7)  # E4–E6 lipsesc: E7 e la 4 etaje
    assert [x.etaj for x, _ in rv.stiva(pr, pr.grinzi[1], S30C)] == ["E3"]
    pr = _proiect({"E7": 0.5, "E5": 0.95, "E3": 1.08}, M_max, ETAJE7)  # E5 face legătura
    assert [x.etaj for x, _ in rv.stiva(pr, pr.grinzi[2], S30C)] == ["E7", "E5", "E3"]


def test_setarile_cascadei_din_reguli():
    s = rv.Setari.din_reguli(Reguli())
    assert s.cascada and s.cascada_max == 6
    s = rv.Setari.din_reguli(Reguli.din_dict({"redistribuire_verticala_cascada": False}))
    assert not s.cascada and rv.raza_maxima(s) == s.etaje


def test_schita_elevatiei_analiza_proiect_cli_si_raport(M_max, tmp_path):
    from beam_calculator.raport.raport import raport_proiect
    from beam_calculator.schite_redistribuire import randuri_analiza, randuri_proiect, svg_elevatie
    pr = _proiect(CASCADA, M_max, ETAJE7)
    g = pr.grinzi[4]
    an = rv.analizeaza(pr, g, setari=S30C)
    rows = randuri_analiza(an)
    assert [r.etaj for r in rows][:2] == ["E6", "E5"] and any(r.tinta for r in rows)
    svg = svg_elevatie(rows, "test")
    assert svg.startswith("<svg") and "E3" in svg and "×" in svg and "#c0392b" in svg and "#1e8449" in svg
    rv.aplica(pr, an)
    assert {r.etaj for r in randuri_proiect(pr, g)} >= {"E3", "E4", "E5", "E6"}
    html = raport_proiect(pr, [g])
    assert "Redistribuire pe verticală</h3>" in html
    f = tmp_path / "P.grinzi"
    pr.salveaza(f)
    assert main(["diagrama", str(f), g.id, "-o", str(tmp_path / "s" / "B1"), "--json"]) == 1  # dosarul lipsește
    (tmp_path / "s").mkdir()
    assert main(["diagrama", str(f), g.id, "-o", str(tmp_path / "s" / "B1")]) == 0
    assert (tmp_path / "s" / "B1_elevatie.svg").exists()
    inainte = f.read_bytes()  # --simulare: nici proiectul, nici schița
    assert main(["vertical", str(f), g.id, "--permite", "--schita", str(tmp_path / "sim.svg"), "--simulare"]) in (0, 2)
    assert f.read_bytes() == inainte and not (tmp_path / "sim.svg").exists()
    assert main(["vertical", str(f), g.id, "--permite", "--schita", str(tmp_path / "v.svg")]) in (0, 2)
    assert (tmp_path / "v.svg").read_text(encoding="utf-8").startswith("<svg")


def test_aplicarea_unei_tinte_noi_nu_anuleaza_cascada_altei_tinte(M_max):
    pr = _proiect(CASCADA, M_max, ETAJE7)
    e3, e4 = pr.grinzi[4], pr.grinzi[3]
    rv.aplica(pr, rv.analizeaza(pr, e3, setari=S30C))
    k_e4 = rv.factor(e4.deschideri[0].intrari, "J")
    assert k_e4 < 1
    an = rv.analizeaza(pr, e4, setari=S30C)  # E4 e deja redus prin cascada lui E3: nimic nou
    rv.aplica(pr, an)
    assert rv.factor(e4.deschideri[0].intrari, "J") == pytest.approx(k_e4)
    assert rv.are_factori(e3.deschideri[0].intrari)
