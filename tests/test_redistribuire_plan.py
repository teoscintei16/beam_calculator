"""Redistribuirea în plan (grinzile paralele de pe etaj), poziția în plan la alinierea verticală, limita combinată,
δ pe reazemul comun și ordinea automată a redistribuirilor."""

from copy import deepcopy

import pytest

from beam_calculator import redistribuire_automata as ra
from beam_calculator import redistribuire_camp as rc
from beam_calculator import redistribuire_plan as rp
from beam_calculator import redistribuire_verticala as rv
from beam_calculator.cli import main
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale
from beam_calculator.propunere import Reguli, propune
from tests.test_redistribuire_verticala import _grinda

ETAJE = ["E4", "E3", "E2"]


@pytest.fixture(scope="module")
def M_max() -> float:
    cap = rv.capacitate_maxima(_grinda("E3", 100.0))[0]
    return min(cap["jos"], cap["dr"])


def _cu_pozitie(g: GrindaProiect, p0, p1) -> GrindaProiect:
    g.pozitie = [list(p0), list(p1)]
    return g


def _etaj(M_max: float, f_tinta: float, etaj="E3", f_paralele=(0.8, 0.8)) -> list[GrindaProiect]:
    """B1 (ținta) pe y = 0, B2 paralelă pe y = 6, B3 paralelă orientată invers pe y = 12, B4 pe direcția Y."""
    g = [_cu_pozitie(_grinda(etaj, f_tinta * M_max, titlu="B1"), (0, 0), (5, 0)),
         _cu_pozitie(_grinda(etaj, f_paralele[0] * M_max, titlu="B2"), (0, 6), (5, 6)),
         _cu_pozitie(_grinda(etaj, f_paralele[1] * M_max, titlu="B3"), (5, 12), (0, 12)),
         _cu_pozitie(_grinda(etaj, 0.5 * M_max, titlu="B4"), (0, 0), (0, 5))]
    return g


def test_paralele_si_orientarea(M_max):
    pr = Proiect(etaje=ETAJE, grinzi=_etaj(M_max, 1.04))
    par = {x.titlu: semn for x, semn in rp.paralele(pr, pr.grinzi[0])}
    assert par == {"B2": 1, "B3": -1}
    g = pr.grinzi[0]
    g.pozitie = None
    assert rp.paralele(pr, g) == []
    assert any("poziția în plan" in w for w in rp.analizeaza(pr, g, setari=rp.Setari(activa=True)).avertizari)


def test_analiza_in_plan_pastreaza_suma(M_max):
    pr = Proiect(etaje=ETAJE, grinzi=_etaj(M_max, 1.04))
    an = rp.analizeaza(pr, pr.grinzi[0], setari=rp.Setari(activa=True))
    assert an.necesar and an.ok
    a = next(s for s in an.sensuri if s.necesar)
    assert a.sens == "J" and a.tinta.k == pytest.approx(int(a.tinta.cap_max * 1000) / 1000)
    assert sum((m.k - m.k0) * m.S for m in [a.tinta] + a.donatori) == pytest.approx(0, abs=1e-6)
    assert {m.grinda.titlu for m in a.donatori} == {"B2", "B3"}
    assert all(m.sens == "I" for m in a.donatori if m.grinda.titlu == "B3")  # orientată invers: sensul opus
    assert all(m.k <= m.baza + 0.05 + 1e-9 for m in a.donatori)


def test_peste_limita_si_partial(M_max):
    pr = Proiect(etaje=ETAJE, grinzi=_etaj(M_max, 1.09))
    an = rp.analizeaza(pr, pr.grinzi[0], setari=rp.Setari(activa=True))
    assert an.necesar and not an.ok and "5%" in next(s for s in an.sensuri if s.necesar).motiv
    an = rp.analizeaza(pr, pr.grinzi[0], setari=rp.Setari(activa=True), partial=True)
    a = next(s for s in an.sensuri if s.necesar)
    assert a.partial and a.ok and 0.95 - 1e-9 <= a.tinta.k < 1  # cât permit limita (5 %) și rezerva
    assert an.aplicabil


def test_aplica_anuleaza_si_limitele_pe_tip(M_max):
    pr = Proiect(etaje=ETAJE, grinzi=_etaj(M_max, 1.04))
    g = pr.grinzi[0]
    an = rp.analizeaza(pr, g, setari=rp.Setari(activa=True))
    atinse = rp.aplica(pr, an)
    assert {x.titlu for x in atinse} == {"B1", "B2", "B3"}
    r = rv.inregistrari(g.deschideri[0].intrari)
    assert r and all(x["tip"] == "plan" and x["grup"].startswith("plan-") for x in r)
    k_plan = rv.factor(g.deschideri[0].intrari, "J")
    assert k_plan < 1 and rp.are_transferuri(pr, g) and not rv.are_transferuri(pr, g)
    # o redistribuire pe verticală a aceleiași grinzi pornește de la factorul din plan (baza), cu limita ei
    m = rv.membru(g, 0, "J", "x", rv.TIP, 0.05, {}, {"jos": 1.0, "dr": 1.0}, 0.20)
    assert m.baza == pytest.approx(k_plan) and m.k_jos == pytest.approx(max(k_plan - 0.05, 0.8))
    assert rv.anuleaza(pr, g) == [] and rp.are_transferuri(pr, g)  # anularea verticală nu atinge planul
    rp.anuleaza(pr, g)
    assert not rp.are_transferuri(pr, g) and rv.factor(g.deschideri[0].intrari, "J") == 1


def test_alinierea_verticala_cere_aceeasi_pozitie(M_max):
    a = _cu_pozitie(_grinda("E3", 100.0), (0, 0), (5, 0))
    b = _cu_pozitie(_grinda("E4", 100.0), (0, 0.05), (5, 0.05))
    assert rv.aliniate(a, b)
    b.pozitie = [[0, 6], [5, 6]]  # aceeași etichetă, alt loc în plan
    assert not rv.aliniate(a, b)
    b.pozitie = [[5, 0], [0, 0]]  # același loc, sens invers: nu (deschiderile și sensurile s-ar inversa)
    assert not rv.aliniate(a, b)
    b.pozitie = None  # proiect vechi: doar etichete și lungimi
    assert rv.aliniate(a, b)


def test_delta_pe_reazemul_comun_tine_cont_de_redistribuirea_intre_fete():
    g = GrindaProiect("B9", etaj="E3", deschideri=deschideri_manuale(2, 5.0))
    for d in g.deschideri:
        d.intrari.update(b=300.0, h=500.0, dc="DCH")
    cap = rv.capacitate_maxima(g)
    M = cap[0]["dr"]
    ef = [{"I": {"M_max": 30.0, "M_min": -0.4 * M, "V_G": -60.0}, "camp": {"M_max": 40.0, "M_min": 10.0, "V_G": 0.0},
           "J": {"M_max": 30.0, "M_min": -1.04 * M, "V_G": 60.0}},
          {"I": {"M_max": 30.0, "M_min": -0.6 * M, "V_G": -60.0}, "camp": {"M_max": 40.0, "M_min": 10.0, "V_G": 0.0},
           "J": {"M_max": 30.0, "M_min": -0.4 * M, "V_G": 60.0}}]
    for d, e in zip(g.deschideri, ef):
        d.intrari["eforturi"] = e
    s = rc.Setari(activa=True)
    # fața D1 dr e deficitară cu 4 %, dar D2 st are surplus: pe reazemul comun nu e nevoie de δ
    assert rc.necesar(g, Reguli(), s) == (None, [])
    delte, _ = rc.necesar(g, Reguli.din_dict({"redistribuire_reazem_comun": False}), s)
    assert delte[0][1] == pytest.approx(0.04) and delte[1][0] == pytest.approx(0.04)


def test_limita_combinata_reduce_delta():
    g = GrindaProiect("B9", etaj="E3", deschideri=deschideri_manuale(1, 5.0))
    x = g.deschideri[0].intrari
    x.update(b=300.0, h=500.0, dc="DCH")
    M = rv.capacitate_maxima(g)[0]["dr"]
    x["eforturi"] = {"I": {"M_max": 30.0, "M_min": -0.4 * M, "V_G": -60.0},
                     "camp": {"M_max": 40.0, "M_min": 10.0, "V_G": 0.0},
                     "J": {"M_max": 30.0, "M_min": -1.25 * M, "V_G": 60.0}}
    s = rc.Setari(activa=True)
    x["redistribuire_verticala"] = [{"grup": "a:0:J", "sens": "J", "dk": -0.10, "rol": "cedeaza"}]  # k = 0.90
    # k·(1 − δ) ≥ 0.80 → δ ≤ 0.111…: limita regulii (10 %) rămâne; cu reducerea maximă 15 % → δ ≤ 5 %
    r15 = Reguli.din_dict({"redistribuire_reducere_maxima": 0.15})
    delte, motive = rc.necesar(g, r15, s)
    assert delte is None and any("reducerea combinată" in m for m in motive)
    delte, _ = rc.necesar(g, r15, s, partial=True)
    assert delte[0][1] == pytest.approx(0.05)


def _stiva(M_max: float, f_tinta: float) -> Proiect:
    pr = Proiect(etaje=ETAJE)
    for e in ETAJE:
        pr.grinzi += _etaj(M_max, f_tinta if e == "E3" else 0.8, etaj=e)
    return pr


def test_ordinea_automata_combina_planul_si_verticala(M_max):
    pr = _stiva(M_max, 1.09)  # peste 5 % în plan și peste 5 % pe verticală, sub 10 % împreună
    g = next(x for x in pr.grinzi if x.titlu == "B1" and x.etaj == "E3")
    assert propune(g).status == "insuficient"
    assert not rv.analizeaza(pr, g, setari=rv.Setari(activa=True)).ok
    rez = ra.rezolva(pr, g)
    assert rez.ok, rez.text()
    assert "plan" in rez.folosite and "verticala" in rez.folosite
    k = rv.factor(g.deschideri[0].intrari, "J")
    assert k == pytest.approx(0.917, abs=0.002)
    assert all((d.rezultat or {}).get("ok") for d in g.deschideri)
    assert "mărește" not in rez.text()


def test_ordinea_automata_anuleaza_tot_daca_nu_ajunge(M_max):
    pr = _stiva(M_max, 1.3)
    g = next(x for x in pr.grinzi if x.titlu == "B1" and x.etaj == "E3")
    inainte = deepcopy([d.intrari for x in pr.grinzi for d in x.deschideri])
    rez = ra.rezolva(pr, g)
    assert not rez.ok and rez.atinse == [] and "anulat" in rez.text()
    assert [d.intrari for x in pr.grinzi for d in x.deschideri] == inainte
    assert "mărește" not in rez.text()


def test_cli_plan_si_rezolva(tmp_path, capsys, M_max):
    pr = _stiva(M_max, 1.04)
    cale = tmp_path / "p.grinzi"
    pr.salveaza(cale)
    assert main(["plan", str(cale), "B1@E3"]) == 1  # opțiunea e dezactivată implicit
    capsys.readouterr()
    assert main(["plan", str(cale), "B1@E3", "--permite"]) == 0
    assert "paralele: B2, B3 (inversă)" in capsys.readouterr().out
    pr = _stiva(M_max, 1.09)
    pr.salveaza(cale)
    assert main(["rezolva", str(cale), "B1@E3"]) == 0
    out = capsys.readouterr().out
    assert "✔" in out
    pr2 = Proiect.incarca(cale)
    g = next(x for x in pr2.grinzi if x.titlu == "B1" and x.etaj == "E3")
    assert rp.are_transferuri(pr2, g) and rv.are_transferuri(pr2, g)


def test_tinta_rearmata_foloseste_doar_capacitatea_profilelor():
    """În ordinea automată ținta se re-armează cu profilele: armătura pusă (cu MRd de calcul mai mare decât maximul
    profilelor) nu trebuie să-i micșoreze cedarea (regresie B77 + B126, E4–E6)."""
    from tests.test_redistribuire_verticala import _grinda
    g = _grinda("E3", 100.0)
    cap_max = rv.capacitate_maxima(g)[0]
    mare = {k: v * 1.05 for k, v in cap_max.items()}  # armătura pusă: MRd peste maximul profilelor
    m_pus = rv.membru(g, 0, "J", "x", "plan", 0.05, mare, cap_max, 0.2)
    m_rearmat = rv.membru(g, 0, "J", "x", "plan", 0.05, mare, cap_max, 0.2, rearmata=True)
    assert m_rearmat.cap_max == pytest.approx(m_pus.cap_max / 1.05)
    assert m_rearmat.cap_max < m_pus.cap_max
