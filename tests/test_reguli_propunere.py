"""Armarea propusă de `armeaza` pe deschiderile reale (instantaneele ETABS) respectă regulile, verificate aici cu
formule scrise separat de motor; plus etrierii pe zone (reazem / câmp): salvați, folosiți de calcul, afișați în raport.

Două seturi de reguli:
- „implicite”: regulile programului, neschimbate;
- „Teo”: preferințele proiectantului pentru P–E2 – acoperire laterală 30 mm (ca acoperirea până la fața etrierului),
  cel puțin 4 bare în rândul 1 la b ≥ 400, fără pași de rezervă (deci fără 75 mm): pași 100 / 150 / 200, iar când nu
  ajung se adaugă un set de etrieri.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from beam_calculator import armare as arm
from beam_calculator.calcul import calculeaza
from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect, configuratie, date_grinda
from beam_calculator.propunere import Reguli
from tests.etabs_inregistrare import SapReluat
from tests.test_etabs_instantanee import INSTANTANEE, cli, importa
from tests.test_etalon_manual import MAT, _intrari

MATERIALE_PE2 = {"beton": "C35/45", "c_inf": 30.0, "c_sup": 30.0, "e": 28.0}
SECT = ("st", "jos", "dr")
FYD = 435.0


def _reguli_teo() -> Reguli:
    r = Reguli()
    r.acoperire_laterala = 30.0
    r.min_bare_rand1 = 4  # toate deschiderile capturate au b ≥ 400 (verificat în test)
    return r


VARIANTE = {"implicite": Reguli, "Teo": _reguli_teo}


# ---------------------------------------------------------------- proiectul armat, o dată pe instantaneu și reguli


@pytest.fixture(scope="module", params=[(i, v) for i in INSTANTANEE for v in VARIANTE],
                ids=[f"{i.stem}-{v}" for i in INSTANTANEE for v in VARIANTE])
def armat(request, tmp_path_factory):
    cale_inst, varianta = request.param
    inst = json.loads(cale_inst.read_text(encoding="utf-8"))
    tmp = tmp_path_factory.mktemp(f"armat_{varianta}")
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        for caz in inst["cazuri"]:
            cale = importa(tmp, inst, caz["etaj"], *caz["bare"], nume="armat.grinzi")
    pr = Proiect.incarca(cale)
    for g in pr.grinzi:
        g.materiale.update(MATERIALE_PE2)
    pr.salveaza(cale, copie=False)
    reguli = VARIANTE[varianta]()
    fisier_reguli = tmp / "reguli.json"
    reguli.salveaza(fisier_reguli)
    rez = cli("armeaza", cale, "--reguli", fisier_reguli, cod=None)
    return {"cale": cale, "reguli": reguli, "varianta": varianta, "armeaza": rez, "pr": Proiect.incarca(cale)}


def _deschideri(pr: Proiect):
    for g in pr.grinzi:
        for d in g.deschideri:
            yield g, d


def _r(g, d):
    return calculeaza(date_grinda(d.intrari, g.materiale, d.eticheta, d.lumina()))


# ---------------------------------------------------------------- ideea 12: verdictul și regulile longitudinale


def test_armeaza_verifica_toate_grinzile_si_calculul_confirma(armat):
    assert all(g["ok"] for g in armat["armeaza"]["grinzi"]), [g["mesaj"] for g in armat["armeaza"]["grinzi"]]
    d = cli("calcul", armat["cale"])  # recalcul din fișierul salvat: cod 0
    assert d["ok"] is True


def _latime_necesara(rand, Ow: float, r: Reguli) -> float:
    n = sum(k for k, _ in rand)
    s = max(r.spatiu_vibrare, r.diametru_max_agregat + r.rezerva_agregat, max(dd for _, dd in rand))
    return 2 * r.acoperire_laterala + 2 * Ow + sum(k * dd for k, dd in rand) + (n - 1) * s


def test_armarea_longitudinala_respecta_regulile(armat):
    r: Reguli = armat["reguli"]
    diam_admise = {float(x) for x in r.diametre}
    d_max_profil = max(float(p.max_diametru) for p in r.profile)
    erori = []
    for g, d in _deschideri(armat["pr"]):
        x = d.intrari
        Ow = max(s[0] for s in x["etrieri"])
        arii = {}
        for k in SECT:
            cfg = configuratie(x, k)
            et = f"{g.etaj} {d.eticheta} {k} {arm.text(cfg)}"
            arii[k] = arm.arie(cfg)
            randuri = [[(n, float(dd)) for n, dd in rand] for rand in cfg]
            n1 = sum(n for n, _ in randuri[0])
            dmax1 = max(dd for _, dd in randuri[0])
            if not 1 <= len(randuri) <= r.randuri_maxim:
                erori.append(f"{et}: {len(randuri)} rânduri")
            toate = {dd for rand in randuri for _, dd in rand}
            if not toate <= diam_admise or min(toate) < r.diametru_minim or max(toate) > d_max_profil:
                erori.append(f"{et}: diametre {sorted(toate)}")
            if n1 < r.min_bare_rand1:
                erori.append(f"{et}: {n1} bare în rândul 1 < {r.min_bare_rand1}")
            for rand in randuri[1:]:
                n = sum(k_ for k_, _ in rand)
                if n < r.min_bare_rand_superior or n > n1 or max(dd for _, dd in rand) > dmax1:
                    erori.append(f"{et}: rândul superior nu respectă regulile")
            for rand in randuri:
                nec = _latime_necesara(rand, Ow, r)
                if nec > x["b"] + 1e-9:
                    erori.append(f"{et}: rândul cere {nec:.0f} mm > b = {x['b']:g}")
        if not arii["jos"] > r.procent_camp * max(arii["st"], arii["dr"]):
            erori.append(f"{g.etaj} {d.eticheta}: As jos {arii['jos']:.0f} ≤ 50 % din reazem")
    assert not erori, "\n".join(erori)


# ---------------------------------------------------------------- ideea 12: etrierii și barele înclinate


def test_etrierii_respecta_regulile(armat):
    r: Reguli = armat["reguli"]
    erori = []
    for g, d in _deschideri(armat["pr"]):
        x = d.intrari
        et = f"{g.etaj} {d.eticheta}"
        cfgs = [configuratie(x, k) for k in SECT]
        diam = [dd for c in cfgs for dd in arm.diametre(c)]
        dl_min, dl_max = min(diam), max(diam)
        bare1 = min(arm.bare_rand(c[0]) for c in cfgs)
        seturi = x["etrieri"]
        h = float(x["h"])
        assert x["dc"] == "DCH"
        s_max = min(h / 4, 150.0, 7 * dl_min)  # P 100-1/2013, 5.3.4.1.2, DCH (scris aici, nu luat din reguli)
        if any(s[2] != 2 for s in seturi) or len(seturi) > r.etrieri_seturi_max:
            erori.append(f"{et}: seturi {seturi}")
        if r.etrieri_ramuri_max_bare and 2 * len(seturi) > bare1:
            erori.append(f"{et}: {2 * len(seturi)} ramuri > {bare1} bare în rândul 1")
        if len({s[1] for s in seturi}) != 1 or len({s[3] for s in seturi}) != 1:
            erori.append(f"{et}: seturile au pași diferiți {seturi}")
        for o, s, _, c in seturi:
            if o not in {float(v) for v in r.etrieri_diametre} or o < r.etrieri_raport_dbL * dl_max:
                erori.append(f"{et}: Ø{o:g} etrier pentru Φl,max {dl_max:g}")
            # doar 100 / 150 / 200, ≤ s_max; sub s_max = 100 (ex. 7·Φ14 = 98) tot 100, cu avertisment (08.12.2026)
            if s not in (100, 150, 200) or s > max(s_max, 100) + 1e-9:
                erori.append(f"{et}: pas {s:g} nu e unul încercat (s_max {s_max:.0f})")
        rez = _r(g, d)
        f = rez.forte_taietoare
        if f.inclinate_necesare and not (x.get("inclinate") and f.Asi_eff >= f.Asi_nec - 1e-6):
            erori.append(f"{et}: bare înclinate necesare ({f.Asi_nec:.0f} mm²), puse {x.get('inclinate')}")
        if not f.inclinate_necesare and x.get("inclinate"):
            erori.append(f"{et}: bare înclinate puse fără să fie necesare")
        if not rez.ok:
            erori.append(f"{et}: calculul nu verifică")
    assert not erori, "\n".join(erori)


def test_preferintele_proiectantului(armat):
    if armat["varianta"] != "Teo":
        pytest.skip("doar cu regulile proiectantului")
    erori = []
    for g, d in _deschideri(armat["pr"]):
        x = d.intrari
        assert x["b"] >= 400
        for k in SECT:
            if arm.bare_rand(configuratie(x, k)[0]) < 4:
                erori.append(f"{d.eticheta} {k}: mai puțin de 4 bare în rândul 1")
        for o, s, _, c in x["etrieri"]:
            if s not in (100, 150) or c not in (100, 150, 200) or c < s:
                erori.append(f"{d.eticheta}: etrieri Ø{o:g}/{s:g}/{c:g}")
    assert not erori, "\n".join(erori)


# ---------------------------------------------------------------- ideea 14: etrierii din câmp


def _are_zona_de_camp(d) -> bool:
    return d.lumina() > 2 * 1.5 * float(d.intrari["h"]) / 1000  # l_cr = 1.5 h la DCH


def test_pasul_din_camp_e_salvat_si_respecta_limitele(armat):
    r: Reguli = armat["reguli"]
    erori, cu_camp = [], 0
    for g, d in _deschideri(armat["pr"]):
        if not _are_zona_de_camp(d):
            continue
        cu_camp += 1
        d_min = _r(g, d).forte_taietoare.d_min
        for o, s, _, c in d.intrari["etrieri"]:
            if c is None:
                erori.append(f"{d.eticheta}: fără pas în câmp")
            elif not s <= c <= 2 * s + 1e-9:  # DCH: în câmp cel puțin jumătate din Asw/s de la reazem
                erori.append(f"{d.eticheta}: pas câmp {c:g} față de reazem {s:g}")
            elif c > 0.75 * d_min:  # SR EN 1992-1-1, 9.2.2(6)
                erori.append(f"{d.eticheta}: pas câmp {c:g} > 0.75 d = {0.75 * d_min:.0f}")
            elif c not in (100, 150, 200):
                erori.append(f"{d.eticheta}: pas câmp {c:g} nu e 100 / 150 / 200 mm")
    assert cu_camp > 0
    assert not erori, "\n".join(erori)


def test_calculul_foloseste_pasul_din_camp(armat):
    """V_Rd,s în câmp = Σ n·A(Øw)/s_câmp · 0.9·d · fyd; V_Ed în câmp = |V_G| maxim pe zona de câmp + V din capacitate."""
    verificate = 0
    for g, d in _deschideri(armat["pr"]):
        if not _are_zona_de_camp(d):
            continue
        f = _r(g, d).forte_taietoare
        seturi = d.intrari["etrieri"]
        VRd = sum(n * math.pi * o ** 2 / 4 / c for o, s, n, c in seturi) * 0.9 * f.d_min * FYD / 1000
        VRd_reazem = sum(n * math.pi * o ** 2 / 4 / s for o, s, n, c in seturi) * 0.9 * f.d_min * FYD / 1000
        assert f.etrieri_zone["camp"]["V_Rd_s"] == pytest.approx(VRd, rel=1e-12)
        assert f.etrieri_zone["st"]["V_Rd_s"] == f.etrieri_zone["dr"]["V_Rd_s"] == pytest.approx(VRd_reazem)
        lcr = 1.5 * float(d.intrari["h"]) / 1000
        statii = d.intrari["diagrama_V_G"]
        x0, x1 = lcr / f.L, 1 - lcr / f.L
        VG = max(max(v1, v2) for (a, v1), (b, v2) in zip(statii, statii[1:]) if a <= x1 and b >= x0)
        assert f.etrieri_zone["camp"]["V_etr"] == pytest.approx(VG + max(f.V_M_st, f.V_M_dr), rel=1e-12)
        assert f.etrieri_zone["camp"]["V_etr"] <= f.etrieri_zone["camp"]["V_Rd_s"] + 1e-6
        verificate += 1
    assert verificate > 0


def test_raportul_afiseaza_pasul_din_camp(armat, tmp_path):
    iesire = tmp_path / "r.html"
    cli("raport", armat["cale"], "-o", iesire, "--fara-schite")
    html = iesire.read_text(encoding="utf-8")
    for g, d in _deschideri(armat["pr"]):
        for o, s, n, c in d.intrari["etrieri"]:
            assert f"Ø{o:g}, {s:g} mm la reazem, {c if c is not None else s:g} mm în câmp ({n} ramuri)" in html


# ---------------------------------------------------------------- ideea 14: etrieri declarați pe zone, din CLI


def _proiect_zone(tmp_path):
    from beam_calculator.proiect import DeschidereProiect, GrindaProiect
    x = _intrari(L=6.0, etrieri=[[10, 100, 2, 150]] * 2)
    x["eforturi"]["I"]["V_G"], x["eforturi"]["J"]["V_G"] = 60.0, -60.0
    x["diagrama_V_G"] = [[0.0, 60.0], [0.5, 0.0], [1.0, 60.0]]
    g = GrindaProiect("FZ", etaj="P", materiale=dict(MAT), deschideri=[DeschidereProiect(1, "FZ", intrari=x)])
    cale = tmp_path / "zone.grinzi"
    Proiect(grinzi=[g]).salveaza(cale, copie=False)
    return cale, g.id


def _zone_calcul(cale):
    pr = Proiect.incarca(cale)
    g = pr.grinzi[0]
    return g.deschideri[0].intrari, _r(g, g.deschideri[0]).forte_taietoare


def test_etrierii_pe_zone_se_salveaza_si_se_calculeaza_pe_fiecare_zona(tmp_path):
    cale, gid = _proiect_zone(tmp_path)
    cli("grinda", "seteaza", cale, gid, "etrieri.I=10/100/2 10/100/2", "etrieri.camp=10/150/2 10/150/2", "etrieri.J=12/100/2",
        "zona.I=1.2", "zona.J=0.9")
    x, f = _zone_calcul(cale)
    assert x["etrieri_zone"] == {"I": [[10.0, 100.0, 2]] * 2, "camp": [[10.0, 150.0, 2]] * 2, "J": [[12.0, 100.0, 2]]}
    assert x["lungimi_zone"] == {"I": 1.2, "J": 0.9}
    k = 0.9 * f.d_min * FYD / 1000
    A = lambda o: 2 * math.pi * o ** 2 / 4  # noqa: E731
    assert f.etrieri_zone["st"]["V_Rd_s"] == pytest.approx(2 * A(10) / 100 * k)
    assert f.etrieri_zone["camp"]["V_Rd_s"] == pytest.approx(2 * A(10) / 150 * k)
    assert f.etrieri_zone["dr"]["V_Rd_s"] == pytest.approx(A(12) / 100 * k)
    assert (f.etrieri_zone["st"]["lungime"], f.etrieri_zone["dr"]["lungime"]) == (1.2, 0.9)
    assert f.etrieri_zone["camp"]["lungime"] == pytest.approx(f.L - 2.1)
    iesire = tmp_path / "r.html"
    cli("raport", cale, "-o", iesire, "--fara-schite")
    html = iesire.read_text(encoding="utf-8")
    assert "I: Ø10/100 (2 ram.) + Ø10/100 (2 ram.) · camp: Ø10/150 (2 ram.) + Ø10/150 (2 ram.) · J: Ø12/100 (2 ram.)" in html


def test_zona_stearsa_revine_la_etrierii_deschiderii(tmp_path):
    cale, gid = _proiect_zone(tmp_path)
    cli("grinda", "seteaza", cale, gid, "etrieri.camp=10/150/2 10/150/2")
    cli("grinda", "seteaza", cale, gid, "etrieri.camp=-")
    x, f = _zone_calcul(cale)
    assert "camp" not in x.get("etrieri_zone", {})
    k = 0.9 * f.d_min * FYD / 1000
    assert f.etrieri_zone["camp"]["V_Rd_s"] == pytest.approx(2 * 2 * math.pi * 25 / 150 * k)


def test_pasul_din_camp_prea_mare_face_deschiderea_neverificata(tmp_path):
    cale, gid = _proiect_zone(tmp_path)
    assert cli("calcul", cale)["ok"] is True
    cli("grinda", "seteaza", cale, gid, "etrieri=10/100/2/200")  # un set; câmp la 200 mm = 2 × reazem
    d = cli("calcul", cale, cod=2)
    assert d["ok"] is False
    _, f = _zone_calcul(cale)
    assert f.etrieri_zone["camp"]["V_etr"] > f.etrieri_zone["camp"]["V_Rd_s"]
    assert f.etrieri_zone["st"]["V_etr"] <= f.etrieri_zone["st"]["V_Rd_s"]  # doar câmpul cade


# ---------------------------------------------------------------- limitele constructive ale pasului în verdict


def _rezistenta_mare(etrieri, dc="DCH"):
    x = _intrari(L=6.0, etrieri=etrieri, dc=dc)
    x["eforturi"]["I"]["V_G"], x["eforturi"]["J"]["V_G"] = 30.0, -30.0
    x["diagrama_V_G"] = [[0.0, 30.0], [0.5, 0.0], [1.0, 30.0]]
    return calculeaza(date_grinda(x, MAT, "FP"))


@pytest.mark.xfail(strict=True, reason="Decizie 07.12.2026 (proiectantul): nu se verifică în verdict, pașii vin din motorul de propunere. Limita: verdictul (calcul / raport / interfață) nu verifică pasul maxim din zona "
                   "critică, P 100-1/2013 5.3.4.1.2: min(h/4, 150, 7·Φl,min) la DCH. Limita e aplicată doar de motorul "
                   "de propunere; etrierii introduși manual sau dintr-un proiect vechi trec neobservați.")
def test_verdictul_respinge_pasul_peste_limita_din_zona_critica():
    r = _rezistenta_mare([[12, 250, 2, 250]] * 3)  # rezistența ajunge; 250 > min(162, 150, 7·16 = 112)
    assert r.forte_taietoare.ok_etrieri  # din rezistență e în regulă
    assert not r.ok or r.mesaje


def test_validarea_cere_la_dch_jumatate_din_asw_s_in_camp():
    from beam_calculator.date_intrare import DateInvalide
    with pytest.raises(DateInvalide, match="jumătate din Asw/s"):
        _rezistenta_mare([[12, 100, 2, 250]] * 3)
    assert _rezistenta_mare([[12, 100, 2, 200]] * 3).ok


@pytest.mark.xfail(strict=True, reason="Decizie 07.12.2026 (proiectantul): nu se verifică în verdict, pașii vin din motorul de propunere. Limita: verdictul nu verifică pasul maxim în câmp, SR EN 1992-1-1 9.2.2(6): "
                   "s ≤ 0.75·d. La DCH limita e acoperită indirect (câmp ≤ 2 × reazem ≤ 2 × 7Φl), la DCM nu.")
def test_verdictul_respinge_pasul_din_camp_peste_075d():
    r = _rezistenta_mare([[12, 120, 2, 450]] * 3, dc="DCM")  # 120 ≤ min(162, 200, 8·16); 450 > 0.75·d ≈ 438
    assert r.forte_taietoare.ok_etrieri
    assert not r.ok or r.mesaje


# ---------------------------------------------------------------- limite pe care datele reale nu le ating


def _mica(phi=14.0):
    """Grindă fictivă armată numai cu Φ14: 7·Φl,min = 98 mm < 100 mm, primul pas preferat."""
    x = _intrari(armare={"st": [5, phi, 0, 0, 1], "dr": [5, phi, 0, 0, 1], "jos": [4, phi, 0, 0, 1]},
                 etrieri=[[8, 100, 2, 150]])
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -150.0, "V_G": 50.0},
                     "camp": {"M_max": 100.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -150.0, "V_G": -50.0}}
    return x


def test_pasul_propus_respecta_7_phi_l_min():
    from beam_calculator.propunere.etrieri import propune_deschidere
    e = propune_deschidere(_mica(), MAT, "F14", Reguli(), L0=2.8)
    # P 100-1/2013: 7·Φ14 = 98 mm < 100. Proiectantul (08.12.2026): tot 100 mm, nu 75, cu avertisment explicit
    assert e.ok and all(s[1] == 100 for s in e.seturi)
    assert "depășește pasul maxim din zona critică (98 mm)" in e.motiv
    x = _mica(16.0)  # 7·Φ16 = 112 ≥ 100: fără avertisment
    e = propune_deschidere(x, MAT, "F16", Reguli(), L0=2.8)
    assert e.ok and "ATENȚIE" not in e.motiv


def test_motorul_nu_pune_in_camp_mai_mult_de_dublul_pasului_de_reazem():
    from beam_calculator.propunere.etrieri import propune_deschidere
    r = Reguli()
    x = _mica(16.0)
    x.update(L=8.0, armare={"st": [4, 16, 0, 0, 1], "dr": [4, 16, 0, 0, 1], "jos": [4, 16, 0, 0, 1]})
    d = calculeaza(date_grinda(x, MAT, "F16", 8.0)).forte_taietoare.d_min
    e = propune_deschidere(x, MAT, "F16", r, L0=8.0)
    # câmp ≤ 2 × reazem (DCH: cel puțin jumătate din Asw/s de la reazem) și ≤ 0.75·d
    assert e.ok and all(c <= 2 * s and c <= 0.75 * d and c in (100, 150, 200) for _, s, _, c in e.seturi)
    r.etrieri_camp_factor = 1.0  # proiectantul vrea același pas în câmp
    e = propune_deschidere(x, MAT, "F16", r, L0=8.0)
    assert e.ok and all(c == s for _, s, _, c in e.seturi)


@pytest.mark.parametrize("b", [300.0, 350.0, 390.0, 400.0, 450.0])
@pytest.mark.parametrize("Ow", [8.0, 10.0, 12.0])
def test_latimea_necesara_a_randului(b, Ow):
    """2·c_lat + 2·Øw + ΣΦ + (n − 1)·max(50, d_g + 5, Φ): cu etrierii incluși."""
    from beam_calculator.propunere.candidati import incape
    r = Reguli()
    for n in range(2, 8):
        for phi in (14.0, 16.0, 20.0, 22.0, 25.0, 28.0):
            nec = 2 * 25 + 2 * Ow + n * phi + (n - 1) * max(50.0, 16 + 5, phi)
            assert incape(((n, phi),), b, Ow, r) == (nec <= b), (n, phi)


def test_valorile_implicite_ale_regulilor_hard():
    """Regulile hard ale programului (Algoritm, P 100-1/2013 5.3.4.1.2) nu se schimbă pe tăcute."""
    r = Reguli()
    assert (r.etrieri_pas_max_DCH, r.etrieri_k_dbL_DCH, r.etrieri_pas_max_DCM, r.etrieri_k_dbL_DCM) == (150, 7, 200, 8)
    assert r.randuri_maxim == 2 and r.rand_superior_max_bare_rand1 and r.rand_superior_diametru_max_rand1
    assert r.diametru_minim == 14 and r.spatiu_vibrare == 50 and r.procent_camp == 0.5 and r.raport_minim == 1.0
    assert r.etrieri_pasi == [100, 150, 200] and r.etrieri_camp_factor == 2
    assert r.etrieri_raport_dbL == 0.25 and r.etrieri_seturi_max == 2
