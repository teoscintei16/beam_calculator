"""Motorul de propunere a armării (faza 3): reguli, candidați, comparator, căutare, aplicare."""

import math

import pytest

from beam_calculator import armare as arm
from beam_calculator.proiect import GrindaProiect, configuratie, deschideri_manuale
from beam_calculator.propunere import Criteriu, Profil, Reguli, aplica, construieste_model, propune
from beam_calculator.propunere import candidati
from beam_calculator.propunere.criterii import Stat, compara, metrici
from beam_calculator.propunere.zone import Varianta


def grinda(n, M, b=300, h=550, L=6.0, dc="DCM"):
    """M: pe deschideri (M reazem stânga, M câmp, M reazem dreapta), valori pozitive [kNm]."""
    g = GrindaProiect("T")
    g.deschideri = deschideri_manuale(n, L)
    for d, (st, camp, dr) in zip(g.deschideri, M):
        x = d.intrari
        x["b"], x["h"], x["dc"] = b, h, dc
        x["eforturi"]["I"]["M_min"] = -st
        x["eforturi"]["J"]["M_min"] = -dr
        x["eforturi"]["camp"]["M_max"] = camp
        x["eforturi"]["I"]["V_G"] = 80
        x["eforturi"]["J"]["V_G"] = -80
        x["etrieri"] = [[10, 100, 2]]
    return g


# ---------------------------------------------------------------- candidați


def test_latimea_si_spatiul_de_vibrare():
    r = Reguli()
    assert candidati.incape(((4, 20.0),), 300, 8, r)  # 2·25 + 2·8 + 80 + 3·50 = 296
    assert not candidati.incape(((5, 16.0),), 300, 8, r)  # „5Φ16 într-o grindă de 30 cm”: nu e spațiu
    r.spatiu_vibrare = 20
    r.diametru_max_agregat = 16
    assert r.spatiu_liber(28) == 28  # spațiul liber nu scade sub diametrul barei


def test_reguli_rand_mixt():
    r = Reguli()
    assert candidati.mix_admis(2, 22, 2, 16, r)  # exemplul ideal: 3 trepte
    assert not candidati.mix_admis(2, 20, 1, 14, r)  # o singură bară Φ14
    assert not candidati.mix_admis(3, 20, 3, 16, r)  # nesimetric
    assert not candidati.mix_admis(2, 25, 2, 14, r)  # 5 trepte
    # diametre mici: cel mult 2 trepte sub Φ16 (2Φ20 + 2Φ14 e exagerat, 2Φ18 + 2Φ14 e bun)
    assert not candidati.mix_admis(2, 20, 2, 14, r)
    assert candidati.mix_admis(2, 18, 2, 14, r)
    assert candidati.mix_admis(2, 22, 2, 16, r)
    r.mix_diametru_mic = 0
    assert candidati.mix_admis(2, 20, 2, 14, r)
    r.mix_diametru_mic = 16
    r.mix_max_diferenta_mm = 4
    assert not candidati.mix_admis(2, 22, 2, 16, r)


def test_profilul_strict_si_profilul_cu_rand_mixt():
    r = Reguli()
    p0 = candidati.genereaza(r.profile[0], r, 300, 8)
    assert p0 and all(arm.diametru_max(c) <= 20 for c in p0)
    assert all(arm.bare_rand(c[0]) >= 3 for c in p0)  # 3Φ14 e armarea minimă
    assert not any(arm.este_mixt(x) for c in p0 for x in c)
    assert all(len(c) <= 2 and arm.bare_rand(c[0]) <= 4 for c in p0)  # b = 300 → max 4 bare în rândul 1
    assert all(arm.bare_rand(c[1]) <= 2 for c in p0 if len(c) > 1)
    assert all(arm.bare_rand(x) >= 2 for c in p0 for x in c)
    p1 = candidati.genereaza(r.profile[1], r, 300, 8)
    assert (((2, 22.0), (2, 16.0)),) in p1
    assert not any(arm.este_mixt(c[1]) for c in p1 if len(c) > 1)  # mixt doar pe rândul 1
    r.permite_diametre_mixte = False
    assert not any(arm.este_mixt(x) for c in candidati.genereaza(r.profile[1], r, 300, 8) for x in c)


# ---------------------------------------------------------------- comparator


def _m(text):
    cfg = arm.parseaza(text)
    v = Varianta(cfg, arm.arie(cfg), 100.0, 110.0, True)
    return metrici([("reazem", v, Stat.din(cfg))])


@pytest.mark.parametrize("bun, rau", [
    ("2Ø14", "3Ø14"), ("2Ø16", "3Ø14"), ("2Ø18", "3Ø16"), ("3Ø14", "2Ø18"), ("2Ø20", "4Ø14"),
    ("3Ø20", "2Ø25"), ("2Ø20", "3Ø18"), ("3Ø20 / 2Ø16", "3Ø20 / 3Ø16"), ("3Ø20", "2Ø20 / 2Ø14"),
    ("3Ø20", "2Ø22 + 2Ø16"),
])
def test_comparatorul_reproduce_exemplele_din_reguli(bun, rau):
    r = Reguli()
    assert compara(_m(bun), _m(rau), r.criterii_simpla, r) == -1
    assert compara(_m(rau), _m(bun), r.criterii_simpla, r) == 1


def test_criteriile_se_pot_reordona_si_dezactiva():
    r = Reguli()
    # „bare” înaintea lui „randuri”: 2 rânduri cu 4 bare bat un rând cu 5
    crit = [Criteriu("bare"), Criteriu("randuri")]
    assert compara(_m("2Ø20 / 2Ø20"), _m("5Ø16"), crit, r) == -1
    assert compara(_m("2Ø20 / 2Ø20"), _m("5Ø16"), [Criteriu("bare", activ=False), Criteriu("randuri")], r) == 1


# ---------------------------------------------------------------- motor


def _verifica_reguli_hard(p, reguli):
    for z in p.model.zone:
        v = p.solutie.variante[z.id]
        cfg = v.cfg
        assert all(arm.bare_rand(x) >= 2 for x in cfg)
        assert arm.diametru_max(cfg) <= p.profil.max_diametru
        assert min(d for _, d in (g for x in cfg for g in x)) >= reguli.diametru_minim
        assert v.ok_rho
        assert v.raport >= reguli.raport_minim - 1e-9
    for a in p.solutie.armare:
        assert arm.arie(a["jos"]) > reguli.procent_camp * max(arm.arie(a["st"]), arm.arie(a["dr"]))


def test_grinda_simpla():
    r = Reguli()
    p = propune(grinda(1, [(120, 90, 140)]), r)
    assert p.ok and p.profil.nume.startswith("0")
    _verifica_reguli_hard(p, r)
    assert all(x["ok"] for x in p.verificare)  # trece verificarea nucleului
    assert all(v.raport <= r.raport_maxim for v in p.solutie.variante.values())
    assert len(p.alternative) == r.alternative


def test_legatura_fortata_peste_perete_ramane_separata_in_motor():
    from beam_calculator import redistribuire

    g = grinda(2, [(120, 90, 140), (150, 100, 120)])
    g.deschideri[1].separata_de_precedenta = True
    r = Reguli(reazem_comun="da")
    model = construieste_model(g, r)
    assert not redistribuire.reazem_comun(g, 1)
    assert all(len(z.parti) == 1 for z in model.zone)
    with pytest.raises(ValueError, match="grupuri separate"):
        redistribuire.seteaza_manual(g, (0, "dr"), (1, "st"))


def r_profil(p):
    return p.reguli.profile[p.solutie.profil]


def test_niciodata_trei_randuri_si_randul_2_sub_randul_1():
    from beam_calculator.propunere.reguli import Profil
    r = Reguli()
    p = Profil("trei", 3, 25.0, "", 3, 2, True)
    toate = candidati.genereaza(p, r, 400, 10)
    assert toate and all(len(c) <= 2 for c in toate)  # randuri_maxim = 2 bate profilul
    assert all(arm.bare_rand(c[1]) <= arm.bare_rand(c[0]) for c in toate if len(c) > 1)
    r.randuri_maxim = 3
    assert any(len(c) == 3 for c in candidati.genereaza(p, r, 400, 10))


def test_comparare_intre_profile_3fi22_bate_5fi18():
    """Cu profilele comparate (implicit), o armare cu bare mai puține și mai groase din profilul 1 bate
    armarea cu multe bare subțiri din profilul 0."""
    r = Reguli()
    assert compara(_m("3Ø22"), _m("5Ø18"), r.criterii_simpla, r) == -1
    # dar la o singură bară diferență și 2 trepte, diametrul mai mic câștigă
    assert compara(_m("4Ø18"), _m("3Ø22"), r.criterii_simpla, r) == -1
    assert compara(_m("3Ø20"), _m("4Ø18"), r.criterii_simpla, r) == -1
    assert not r.oprire_la_primul_profil


def test_profilele_se_relaxeaza_si_diagnosticul_explica_de_ce():
    p = propune(grinda(1, [(420, 250, 430)]))
    assert p.ok and p.solutie.profil == 3  # rezervă: Φ25
    assert r_profil(p).rezerva and any("profilul de rezervă" in m for m in p.mesaje)
    assert all(len(v.cfg) <= 2 for v in p.solutie.variante.values())
    assert len(p.diagnostic) == 3 and "MEd = 420.0 kNm > cel mai mare MRd posibil" in p.diagnostic[0]
    assert all(x["ok"] for x in p.verificare)


def test_sectiune_insuficienta():
    p = propune(grinda(1, [(500, 300, 500)], b=250, h=400))
    assert p.status == "insuficient" and p.solutie is None
    assert len(p.diagnostic) == 5  # profilele 0–4 (4 = Φ28)


def test_date_lipsa():
    p = propune(grinda(1, [(100, 80, 100)], dc=""))
    assert p.status == "date" and "DC" in p.mesaje[0]


def test_zona_guvernata_de_armarea_minima_foloseste_toleranta_constructiva():
    r = Reguli()
    p = propune(grinda(1, [(40, 30, 45)]), r)
    assert p.ok
    # momente mici: decide ρmin, raportul trece de 1.5, dar aria e cea minimă posibilă
    assert all(v.raport > r.raport_maxim for v in p.solutie.variante.values())
    assert {v.text for v in p.solutie.variante.values()} == {"3Ø14"}


def test_simetrie_fortata():
    r = Reguli()
    fara = propune(grinda(1, [(100, 90, 170)]), r).solutie.armare[0]
    assert fara["st"] != fara["dr"]
    r.simetrie_fortata = True
    cu = propune(grinda(1, [(100, 90, 170)]), r)
    assert cu.solutie.armare[0]["st"] == cu.solutie.armare[0]["dr"]
    assert len(cu.model.entitati) == 2


def test_grinda_continua_reazem_comun():
    M = [(80, 90, 210), (200, 70, 205), (210, 90, 85)]
    r = Reguli(calareti_locali=False)
    p = propune(grinda(3, M), r)
    assert p.ok and len(p.model.zone) == 2 * 3 + 1
    a = p.solutie.armare
    assert a[0]["dr"] == a[1]["st"] and a[1]["dr"] == a[2]["st"]
    _verifica_reguli_hard(p, r)
    assert all(x["ok"] for x in p.verificare)
    # reazemul comun: MEd = maximul celor două părți
    z = next(z for z in p.model.zone if z.id == "R1")
    assert p.solutie.variante["R1"].M_Ed == 210 and len(z.parti) == 2


def test_reazem_necomun_are_doua_zone():
    r = Reguli()
    r.reazem_comun = "nu"
    p = propune(grinda(2, [(80, 90, 200), (150, 70, 85)]), r)
    assert p.ok and [z.id for z in p.model.zone] == ["R0", "R1a", "R1b", "R2", "C1", "C2"]
    g = grinda(2, [(80, 90, 200), (150, 70, 85)])
    g.armare_continua = False
    assert [z.id for z in construieste_model(g, Reguli()).zone][1:3] == ["R1a", "R1b"]


def test_randul_1_comun_permite_calareti_numai_pe_fata_solicitata():
    g = grinda(2, [(115, 115, 138), (371, 200, 135)], b=400, h=650, dc="DCH")
    g.materiale["beton"] = "C35/45"
    r = Reguli(diametre=[16.0, 18.0], min_bare_rand1=4,
               profile=[Profil("limită", 2, 18, "4", 3)],
               redistribuire_reazem_comun=False, propune_etrieri=False)
    p = propune(g, r)
    assert p.ok and p.solutie.reazeme_rand1 == (1,)
    st, dr = p.solutie.armare[0]["dr"], p.solutie.armare[1]["st"]
    assert len(st) == 1 and len(dr) == 2 and st[0] == dr[0]
    aplica(g, p.solutie)
    assert g.deschideri[1].rand1_comun_cu_precedenta
    assert g.deschideri[0].rand1_comun_cu_precedenta is False
    r.calareti_locali = False
    p = propune(g, r)
    assert p.ok and p.solutie.reazeme_rand1 == ()
    assert p.solutie.armare[0]["dr"] == p.solutie.armare[1]["st"]
    aplica(g, p.solutie)
    assert not g.deschideri[1].rand1_comun_cu_precedenta


def test_saltul_calaretilor_ramane_limitat_cand_catalogul_are_diametre_departate():
    r = Reguli(diametre=[14.0, 28.0], rand_superior_diametru_max_rand1=False)
    cfgs = candidati.genereaza(Profil("limită", 2, 28, "4", 2), r, 400, 8, calareti_locali=True)
    assert any(len(c) == 2 for c in cfgs)
    assert all(len(c) == 1 or arm.diametru_max_rand(c[0]) == arm.diametru_max_rand(c[1]) for c in cfgs)


def test_reazem_comun_intre_sectiuni_diferite_ia_partea_defavorabila():
    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    g.deschideri[1].intrari["h"] = 650
    p = propune(g, Reguli(calareti_locali=False))
    v = p.solutie.variante["R1"]
    assert v.M_Rd == min(x[3] for x in v.detalii) and len(v.detalii) == 2
    assert v.detalii[0][3] < v.detalii[1][3]  # secțiunea mai joasă are brațul mai mic


def test_redistribuire():
    M = [(80, 90, 255), (240, 70, 200), (195, 90, 85)]
    fara = propune(grinda(3, M))
    assert all(v.raport >= 1 for v in fara.solutie.variante.values())
    r = Reguli()
    r.permite_redistribuire = True
    cu = propune(grinda(3, M), r)
    reazeme = [v for z, v in cu.solutie.variante.items() if z.startswith("R")]
    campuri = [v for z, v in cu.solutie.variante.items() if z.startswith("C")]
    assert min(v.raport for v in reazeme) < 1  # un reazem cedează …
    assert all(v.raport >= r.raport_minim_redistribuire - 1e-9 for v in reazeme)  # … dar cel mult până la 0.9
    assert all(v.raport >= 1 for v in campuri)  # niciodată în câmp
    deficit = sum(v.M_Ed - v.M_Rd for v in reazeme if v.M_Rd < v.M_Ed)
    surplus = sum(v.M_Rd - v.M_Ed for v in reazeme if v.M_Rd > v.M_Ed)
    assert surplus >= deficit > 0  # deficitul e preluat de celelalte reazeme
    assert cu.solutie.metrici["bare"] <= fara.solutie.metrici["bare"]
    assert any("Redistribuire a momentelor negative" in m and "cedează" in m for m in cu.mesaje)
    # verificarea pe deschidere: deficitul apare ca avertizare, nu ca problemă
    assert all(x["ok"] for x in cu.verificare)
    assert any("acoperit prin redistribuire" in w for x in cu.verificare for w in x["avertizari"])
    # doar reazemele interioare pot ceda
    r.redistribuire_reazeme = "interioare"
    p = propune(grinda(3, M), r)
    assert all(p.solutie.variante[z].raport >= 1 for z in ("R0", "R3"))


def test_redistribuirea_cere_surplus_pe_alte_reazeme():
    """Un singur reazem (grindă simplă, momente egale): nu are de la cine să preia, deci nu cedează."""
    from beam_calculator.propunere.motor import redistribuire
    r = Reguli()
    r.permite_redistribuire = True
    p = propune(grinda(1, [(200, 90, 200)]), r)
    b = redistribuire(p.model, {p.model.entitate_zonei[k]: p.solutie.variante[z.id]
                                for k, z in enumerate(p.model.zone)})
    assert b is not None
    assert -sum(d for _, d, _ in b if d < 0) <= sum(d for _, d, _ in b if d > 0)


def test_numarul_maxim_de_familii():
    M = [(80, 90, 210), (200, 70, 205), (210, 120, 220), (200, 70, 205), (210, 90, 85)]
    r = Reguli()
    r.familii_separate_pe_tip = False
    r.max_familii = 3
    p = propune(grinda(5, M), r)
    assert p.ok and p.solutie.metrici["familii"] <= 3
    # cu 2 familii, reazemele exterioare ar trebui să poarte armarea interioarelor (MRd/MEd > 1.5)
    r.max_familii = 2
    p = propune(grinda(5, M), r)
    assert p.status == "insuficient" and "cel mult 2 familii" in p.diagnostic[0]


def test_aplica_scrie_armarea_in_deschideri():
    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    p = propune(g)
    aplica(g, p.solutie)
    for d, a in zip(g.deschideri, p.solutie.armare):
        for k in ("jos", "st", "dr"):
            assert configuratie(d.intrari, k) == a[k]


def test_reguli_json(tmp_path):
    r = Reguli()
    r.raport_maxim = 1.4
    r.profile[0].max_diametru = 20
    r.profile.append(Profil("5 – al meu", 3, 32, "", 4, 3, True))
    r.criterii_simpla[0].activ = False
    r.diametre = [12, 14, 16, 20, 25, 32]
    r.salveaza(tmp_path / "r.json")
    q = Reguli.incarca(tmp_path / "r.json")
    assert q == r
    # un fișier vechi, fără câmpuri noi, ia valorile implicite
    assert Reguli.din_dict({"raport_maxim": 1.3}).spatiu_vibrare == 50
    with pytest.raises(ValueError):
        (tmp_path / "x.json").write_text('{"format": "altceva"}', encoding="utf-8")
        Reguli.incarca(tmp_path / "x.json")


def test_metoda_simplificata():
    r = Reguli()
    r.metoda_Mrd = "simplificat"
    p = propune(grinda(1, [(120, 90, 140)]), r)
    assert p.ok
    v = p.solutie.variante["R1"]
    h, c, Ow = 550, 25, 12  # Φ etrier: cel mai mare propus (acoperitor pentru MRd)
    y = c + Ow + arm.diametru_max(v.cfg) / 2
    if len(v.cfg) == 1:
        assert math.isclose(v.M_Rd, 0.85 * v.As * 435 * (h - y) * 1e-6)


def test_latimi_diferite_despart_reazemul_inaltimi_diferite_nu():
    g = grinda(3, [(80, 90, 200), (190, 70, 220), (210, 90, 85)])
    g.deschideri[1].intrari["b"] = 400.0  # lățimea se schimbă la ambele reazeme interioare ale lui D2
    g.deschideri[2].intrari["h"] = 650.0  # D3 doar mai înaltă decât D2 – dar și mai îngustă
    p = propune(g)
    assert p.ok
    ids = [z.id for z in p.model.zone if z.tip == "reazem"]
    assert ids == ["R0", "R1a", "R1b", "R2a", "R2b", "R3"]
    assert not p.model.reazeme_rand1
    assert sum("lățimi diferite" in m for m in p.mesaje) == 2
    # doar înălțimea diferă: reazemul rămâne comun, cu un mesaj
    g = grinda(2, [(80, 90, 200), (190, 70, 85)])
    g.deschideri[1].intrari["h"] = 700.0
    p = propune(g)
    assert p.solutie.reazeme_rand1 == (1,)
    assert any("înălțimi diferite" in m for m in p.mesaje)
    assert p.solutie.armare[0]["dr"][0] == p.solutie.armare[1]["st"][0]
    # regula se poate opri
    g.deschideri[1].intrari["b"] = 400.0
    r = Reguli()
    r.reazem_separat_la_latimi_diferite = False
    assert propune(g, r).solutie.reazeme_rand1 == (1,)


# ---------------------------------------------------------------- etrieri


def test_etrierii_propusi_trec_verificarea_si_se_aplica():
    from beam_calculator.calcul import calculeaza
    from beam_calculator.proiect import date_grinda
    g = grinda(3, [(80, 90, 210), (200, 160, 205), (210, 90, 85)])
    p = propune(g)
    assert p.solutie.ok_etrieri and len(p.solutie.etrieri) == 3
    for e in p.solutie.etrieri:
        assert all(diam in (8, 10, 12) and n == 2 for diam, _, n, _ in e.seturi)
        assert all(75 <= pas <= e.s_max + 1e-9 and pas % 25 == 0 for _, pas, _, _ in e.seturi)
    assert all(x["ok"] for x in p.verificare)  # verificarea include etrierii propuși
    aplica(g, p.solutie)
    for d, e in zip(g.deschideri, p.solutie.etrieri):
        assert d.intrari["etrieri"] == e.seturi
        assert calculeaza(date_grinda(d.intrari, g.materiale)).forte_taietoare.ok_etrieri


def test_etrierii_prefera_diametre_mici_si_doua_ramuri():
    from beam_calculator.propunere.etrieri import propune_etrieri
    g = grinda(1, [(120, 90, 140)])
    p = propune(g)
    e = p.solutie.etrieri[0]
    assert (e.diametru, e.ramuri) == (8, 2)
    # forță tăietoare mare: mai multe ramuri de Φ12, niciodată Φ14
    g = grinda(1, [(420, 300, 430)], b=400, h=600, L=3.0)
    aplica(g, propune(g).solutie, etrieri=False)
    r = Reguli()
    e = propune_etrieri(g, r)[0]
    assert e.ok and e.diametru <= 12
    r.etrieri_ordine = "diametru"
    assert propune_etrieri(g, r)[0].ok


def test_etrierii_pasul_maxim_dupa_dc():
    from beam_calculator.propunere.etrieri import pas_maxim
    r = Reguli()
    g = grinda(1, [(120, 90, 140)], h=800)
    x = g.deschideri[0].intrari  # armarea implicită: Φ20 → 8·20 = 160
    assert pas_maxim(x, r)[0] == 160  # DCM: min(200, 200, 160)
    x["dc"] = "DCH"
    assert pas_maxim(x, r)[0] == 140  # min(200, 150, 7·20)
    x["dc"] = "DCL"
    assert pas_maxim(x, r)[0] == 300


def test_etrieri_imposibili_aleg_alta_solutie_sau_semnaleaza():
    g = grinda(1, [(280, 200, 290)], b=250, h=450, L=2.0)
    for d in g.deschideri:
        d.intrari["eforturi"]["I"]["V_G"] = 400.0
        d.intrari["eforturi"]["J"]["V_G"] = -400.0
    p = propune(g)
    assert p.ok
    if not p.solutie.ok_etrieri:
        assert any("Etrierii nu ajung" in m for m in p.mesaje)
        assert any("nu ajunge" in e.motiv for e in p.solutie.etrieri if not e.ok)
    r = Reguli()
    r.propune_etrieri = False
    assert propune(g, r).solutie.etrieri == []


def test_propunerea_barelor_inclinate():
    from beam_calculator.propunere.etrieri import propune_inclinate
    r = Reguli()
    assert propune_inclinate(200, r) == (2, 12.0)  # 2Φ12 = 226 mm²
    assert propune_inclinate(700, r) == (2, 22.0)  # 2Φ22 = 760 mm²
    assert propune_inclinate(1200, r) == (3, 25.0)  # 2Φ25 = 982 < 1200 ≤ 3Φ25 = 1473
    assert propune_inclinate(3000, r) is None  # 6Φ25 = 2945


def test_criteriile_vechi_se_migreaza_la_randul_1():
    from beam_calculator.propunere.reguli import _CRITERII_CONTINUA_V1, CRITERII_CONTINUA
    vechi = [{"cheie": k, "activ": a} for k, a in _CRITERII_CONTINUA_V1]
    r = Reguli.din_dict({"criterii_continua": vechi})
    assert [c.cheie for c in r.criterii_continua] == [c.cheie for c in CRITERII_CONTINUA]
    assert r.criterii_continua[0].cheie == "familii_rand1"
    # o ordine personalizată rămâne; criteriul nou se adaugă la sfârșit
    pers = [{"cheie": "bare", "activ": True}, {"cheie": "familii", "activ": True}]
    r = Reguli.din_dict({"criterii_continua": pers})
    chei = [c.cheie for c in r.criterii_continua]
    assert chei[:2] == ["bare", "familii"] and "tranzitii_rand1" in chei
