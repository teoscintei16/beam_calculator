"""Algoritmul de alegere a etrierilor (deciziile proiectantului, 07–08.12.2026).

Un set de etrieri are MEREU două ramuri. Pașii folosiți sunt doar 100, 150 și 200 mm (fără 75, 125 …).
Ordinea încercării:
  primul set: Φ8 la toți pașii permiși ≤ pasul maxim (de la cel mai rar), apoi Φ10, apoi Φ12;
  când nici Φ12/100 nu ajunge, se adaugă al doilea set (încă două ramuri), iar de la Φ8, cu pasul primului set.
Dacă pasul maxim e sub 100 mm (ex. 7·Φ14 = 98), se folosește tot 100 mm, cu avertisment: mai bine
Φ10/100 + Φ10/100 decât Φ10/75.
În câmp: cel mai rar pas permis ≤ 2 × reazem (cel puțin jumătate din Asw/s de la capete, DCH) și ≤ 0.75·d, apoi
mai des până verifică.

Oracolul de aici e scris independent de motor: ordinea e scrisă de mână, iar capacitatea unui set e
2 · π·Ø²/4 / s · 0.9·d · fywd (cotθ = 1, P 100-1/2013 la DCH); din calcul se iau doar d și forțele de proiectare.
"""

from __future__ import annotations

import math

import pytest

from beam_calculator.calcul import calculeaza
from beam_calculator.date_intrare import SetEtrieri
from beam_calculator.proiect import DeschidereProiect, GrindaProiect, Proiect, date_grinda
from beam_calculator.propunere.etrieri import ordinea_etrierilor, pasi_camp, pasi_reazem, propune_deschidere
from beam_calculator.propunere.reguli import Reguli
from tests.test_etabs_instantanee import cli
from tests.test_etalon_manual import MAT, _intrari

FYWD = 435.0
PASI_PERMISI = (100.0, 150.0, 200.0)
ORDINEA_LA_150 = ([((8.0,), s) for s in (150.0, 100.0)] + [((10.0,), s) for s in (150.0, 100.0)]
                  + [((12.0,), s) for s in (150.0, 100.0)]
                  + [((12.0, 8.0), 100.0), ((12.0, 10.0), 100.0), ((12.0, 12.0), 100.0)])


# ---------------------------------------------------------------- ordinea și pașii, scriși de mână


def test_ordinea_ceruta_de_proiectant():
    assert ordinea_etrierilor(Reguli(), bare1=4, diam_min=0.0, s_max=150.0) == ORDINEA_LA_150


def test_al_treilea_set_porneste_iar_de_la_phi_mic_cu_pasul_primului():
    r = Reguli()
    r.etrieri_seturi_max = 3
    o = ordinea_etrierilor(r, bare1=6, diam_min=0.0, s_max=150.0)
    assert o[:9] == ORDINEA_LA_150
    assert o[9:] == [((12.0, 12.0, 8.0), 100.0), ((12.0, 12.0, 10.0), 100.0), ((12.0, 12.0, 12.0), 100.0)]
    # 6 ramuri cer cel puțin 6 bare în rândul 1: cu 5 bare rămân două seturi
    assert ordinea_etrierilor(r, bare1=5, diam_min=0.0, s_max=150.0) == ORDINEA_LA_150


def test_cu_trei_bare_in_randul_1_un_singur_set():
    assert ordinea_etrierilor(Reguli(), bare1=3, diam_min=0.0, s_max=150.0) == ORDINEA_LA_150[:6]
    r = Reguli()
    r.etrieri_ramuri_max_bare = False
    assert ordinea_etrierilor(r, bare1=3, diam_min=0.0, s_max=150.0) == ORDINEA_LA_150


def test_diametrul_minim_din_barele_longitudinale():
    # Φl,max = 32 → Øw ≥ 0.25 · 32 = 8; Φl,max = 36 → Øw ≥ 9 → Φ8 nu se mai încearcă
    assert ordinea_etrierilor(Reguli(), 4, 8.0, 150.0) == ORDINEA_LA_150
    assert ordinea_etrierilor(Reguli(), 4, 9.0, 150.0) == [o for o in ORDINEA_LA_150 if 8.0 not in o[0]]


@pytest.mark.parametrize("s_max, asteptat", [
    (150.0, [150.0, 100.0]),
    (162.5, [150.0, 100.0]),
    (137.5, [100.0]),              # h/4 = 550/4: 125 nu e permis
    (112.0, [100.0]),              # 7 · Φ16
    (100.0, [100.0]),
    (98.0, [100.0]),               # 7 · Φ14: sub 100 → tot 100 (cu avertisment), nu 75
    (84.0, [100.0]),               # 7 · Φ12
    (200.0, [200.0, 150.0, 100.0]),  # DCM
    (300.0, [200.0, 150.0, 100.0]),  # DCL
])
def test_pasii_la_reazem(s_max, asteptat):
    assert pasi_reazem(s_max, Reguli()) == asteptat
    assert all(p in PASI_PERMISI for p in pasi_reazem(s_max, Reguli()))


def test_pasii_permisi_se_pot_schimba_din_reguli():
    r = Reguli()
    r.etrieri_pasi = [200, 75, 100, 150, 100]
    assert pasi_reazem(150.0, r) == [150.0, 100.0, 75.0]
    assert pasi_reazem(60.0, r) == [75.0]


@pytest.mark.parametrize("s, s_camp_max, factor, asteptat", [
    (100.0, 450.0, 2.0, [200.0, 150.0, 100.0]),   # 8/10 la capete → 8/20 în câmp
    (100.0, 190.0, 2.0, [150.0, 100.0]),          # 0.75·d = 190 → 150 (nu 175)
    (150.0, 450.0, 2.0, [200.0, 150.0]),          # 2 × 150 = 300, dar cel mai rar pas permis e 200
    (100.0, 1000.0, 1.5, [150.0, 100.0]),         # 1.5 × 100 = 150
    (100.0, 450.0, 1.0, [100.0]),
    (100.0, 60.0, 2.0, [100.0]),                  # niciodată mai des decât la reazem
])
def test_pasii_in_camp(s, s_camp_max, factor, asteptat):
    r = Reguli()
    r.etrieri_camp_factor = factor
    assert pasi_camp(s, s_camp_max, r) == asteptat


def test_sub_pasul_maxim_de_100_se_pune_100_cu_avertisment():
    """Φ14 peste tot: 7·Φ14 = 98 mm. Proiectantul: mai bine Φ10/100 + Φ10/100 decât Φ10/75."""
    x = _intrari(L=6.0, armare={"st": [5, 14, 0, 0, 1], "dr": [5, 14, 0, 0, 1], "jos": [5, 14, 0, 0, 1]})
    x["eforturi"]["I"]["V_G"], x["eforturi"]["J"]["V_G"] = 400.0, -400.0
    e = propune_deschidere(x, MAT, "F", Reguli(), L0=6.0)
    assert e.ok and e.s_max == pytest.approx(98.0)
    assert {s for _, s, _, _ in e.seturi} == {100.0} and all(c in PASI_PERMISI for *_, c in e.seturi)
    assert "ATENȚIE: pasul 100 mm depășește pasul maxim din zona critică (98 mm)" in e.motiv


# ---------------------------------------------------------------- oracolul pe o grindă cu forța crescătoare


def _grinda(VG: float) -> dict:
    """Φ22 peste tot: s_max = min(h/4 = 162, 150, 7·22 = 154) = 150 → pașii 150, 100."""
    x = _intrari(L=6.0, armare={"st": [4, 22, 0, 0, 1], "dr": [4, 22, 0, 0, 1], "jos": [4, 22, 0, 0, 1]})
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -300.0, "V_G": VG},
                     "camp": {"M_max": 250.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -300.0, "V_G": -VG}}
    return x


def _VRd(diametre, s, d) -> float:
    return sum(2 * math.pi * o ** 2 / 4 / s for o in diametre) * 0.9 * d * FYWD / 1000


def _oracol(x: dict, L0: float = 6.0):
    """Prima configurație din ORDINEA_LA_150 care preia forța la ambele reazeme, cu pasul din câmp cel mai rar."""
    for diametre, s in ORDINEA_LA_150:
        f = calculeaza(date_grinda({**x, "etrieri": [[o, s, 2, s] for o in diametre]}, MAT, "F", L0)).forte_taietoare
        assert not f.inclinate_necesare
        z = f.etrieri_zone
        if all(_VRd(diametre, s, f.d_min) >= z[k]["V_etr"] - 1e-6 for k in ("st", "dr")):
            for c in [p for p in (200.0, 150.0) if s < p <= min(2 * s, 0.75 * f.d_min)] + [s]:
                if _VRd(diametre, c, f.d_min) >= z["camp"]["V_etr"] - 1e-6:
                    return [[o, s, 2, float(c)] for o in diametre]
    return None


SERIE_VG = [0.0, 20.0, 40.0, 80.0, 120.0, 160.0, 200.0, 250.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0]


@pytest.mark.parametrize("VG", SERIE_VG)
def test_motorul_alege_ce_alege_oracolul(VG):
    x = _grinda(VG)
    e = propune_deschidere(x, MAT, "F", Reguli(), L0=6.0)
    asteptat = _oracol(x)
    assert asteptat is not None, "seria trebuie să rămână rezolvabilă"
    assert e.ok and e.seturi == asteptat, (VG, e.seturi, asteptat, e.motiv)


def test_seria_trece_prin_toate_treptele_in_ordine():
    alese = []
    for VG in SERIE_VG:
        e = propune_deschidere(_grinda(VG), MAT, "F", Reguli(), L0=6.0)
        assert e.ok
        assert all(n == 2 for _, _, n, _ in e.seturi)                      # un set = două ramuri
        assert len({s for _, s, _, _ in e.seturi}) == 1                   # același pas în toate seturile
        assert len({c for _, _, _, c in e.seturi}) == 1
        alese.append((tuple(o for o, *_ in e.seturi), e.seturi[0][1]))
    poz = [ORDINEA_LA_150.index(a) for a in alese]
    assert poz == sorted(poz), alese                                        # forța crește → nu se coboară
    assert alese[0] == ((8.0,), 150.0)
    assert ((10.0,), 100.0) in alese and ((12.0,), 100.0) in alese
    assert alese[-1][0][:1] == (12.0,) and len(alese[-1][0]) == 2           # al doilea set, după Φ12/100


def test_al_doilea_set_doar_cand_nici_phi12_la_100_nu_ajunge():
    for VG in SERIE_VG:
        x = _grinda(VG)
        e = propune_deschidere(x, MAT, "F", Reguli(), L0=6.0)
        if len(e.seturi) == 2:
            f = calculeaza(date_grinda({**x, "etrieri": [[12, 100, 2, 100]]}, MAT, "F", 6.0)).forte_taietoare
            assert not f.ok_etrieri


def test_campul_la_jumatate_din_capete():
    """8/10 la capete → 8/20 în câmp; 12/10 × 2 seturi → 12/20 × 2 (cât timp câmpul verifică)."""
    for VG in SERIE_VG:
        e = propune_deschidere(_grinda(VG), MAT, "F", Reguli(), L0=6.0)
        f = calculeaza(date_grinda({**_grinda(VG), "etrieri": e.seturi}, MAT, "F", 6.0)).forte_taietoare
        for _, s, _, c in e.seturi:
            assert s <= c <= min(2 * s, 0.75 * f.d_min) and c in PASI_PERMISI and s in PASI_PERMISI
            mai_rare = [p for p in PASI_PERMISI if c < p <= min(2 * s, 0.75 * f.d_min)]
            for p in mai_rare:  # un pas permis mai rar nu verifică (altfel l-ar fi ales)
                rar = [[o, s, 2, p] for o, *_ in e.seturi]
                assert not calculeaza(date_grinda({**_grinda(VG), "etrieri": rar}, MAT, "F", 6.0)).ok


def test_nicio_solutie_spune_ultima_configuratie_incercata():
    e = propune_deschidere(_grinda(1400.0), MAT, "F", Reguli(), L0=6.0)
    assert not e.ok and "Φ12 + Φ12/100 (4 ramuri)" in e.motiv


# ---------------------------------------------------------------- CLI și interfață: aceleași etrieri, mereu două ramuri


def _proiect(tmp_path, etrieri, VG=400.0):
    x = _grinda(VG)
    x["etrieri"] = etrieri
    g = GrindaProiect("G1", etaj="P", materiale=dict(MAT), deschideri=[DeschidereProiect(1, "G1", intrari=x)])
    cale = tmp_path / "p.grinzi"
    Proiect(grinzi=[g]).salveaza(cale, copie=False)
    return cale


def test_propunerea_din_cli_aplica_seturile_motorului(tmp_path):
    cale = _proiect(tmp_path, [[8, 150, 2, 300]])
    cli("propune", cale, "--toate", "--aplica", cod=None)
    g = Proiect.incarca(cale).grinzi[0]
    x = g.deschideri[0].intrari
    # armarea longitudinală se schimbă și ea; etrierii sunt cei ai motorului pentru armarea aplicată
    e = propune_deschidere(x, g.materiale, "G1", Reguli(), L0=6.0)
    assert e.ok and [list(map(float, s)) for s in x["etrieri"]] == [list(map(float, s)) for s in e.seturi]
    assert all(int(s[2]) == 2 for s in x["etrieri"])


def test_proiectul_vechi_cu_4_ramuri_se_citeste_ca_doua_seturi(tmp_path):
    cale = _proiect(tmp_path, [[8, 100, 4, 200], [8, 100, 2, 200]])
    iesire = tmp_path / "r.html"
    cli("raport", cale, "-o", iesire, "--fara-schite")
    html = iesire.read_text(encoding="utf-8")
    assert "4 ramuri" not in html and "6 ramuri" not in html
    assert html.count("Ø8, 100 mm la reazem, 200 mm în câmp (2 ramuri)") == 3
    d = date_grinda(Proiect.incarca(cale).grinzi[0].deschideri[0].intrari, MAT, "F", 6.0)
    assert d.etrieri == (SetEtrieri(8.0, 100.0, 2, 200.0),) * 3


def test_pasii_permisi_din_cli_ajung_in_propunere(tmp_path):
    """`reguli seteaza --proiect … etrieri_pasi=[100,200]`: fără 150, la reazem doar 100, în câmp 200 sau 100."""
    cale = _proiect(tmp_path, [[8, 150, 2, 300]], VG=0.0)
    cli("reguli", "seteaza", "--proiect", cale, "etrieri_pasi=[100,200]")
    cli("propune", cale, "--toate", "--aplica", cod=None)
    x = Proiect.incarca(cale).grinzi[0].deschideri[0].intrari
    assert x["etrieri"] and all(float(s[1]) == 100 and float(s[3]) in (100, 200) for s in x["etrieri"])
    cli("reguli", "seteaza", "--proiect", cale, "etrieri_pasi=[100,150,200]")
    cli("propune", cale, "--toate", "--aplica", cod=None)
    x = Proiect.incarca(cale).grinzi[0].deschideri[0].intrari
    assert [float(s[1]) for s in x["etrieri"]] == [150.0]  # la V_G = 0 ajunge Φ8/150
