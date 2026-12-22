"""Sesiunea de citire a eforturilor: o selecție pe combinație, memorie, starea ETABS restaurată."""

from __future__ import annotations

import pytest

from beam_calculator.avertizari import _ETABS_ATENTIE, _e_atentie
from beam_calculator.etabs import citire, lanturi
from beam_calculator.etabs.conexiune import EtabsError, unitati
from beam_calculator.etabs.eforturi import CititorEforturi, StareIesire, sesiune
from beam_calculator.etabs.furnizor import SetariEtabs, infasuratoare_M
from beam_calculator.etabs.lanturi import bare_de_citit, citeste_deschidere, grinda_din_lant, lant_din_bare
from tests.etabs_model import SapComplet, etaj_trei_deschideri


def test_sesiunea_da_aceleasi_randuri_cu_o_selectie_pe_combinatie():
    _, bare, sap = etaj_trei_deschideri()
    inainte = sap.stare()
    separat = {(b, c): citire.eforturi_frame(sap, b, c) for b in bare for c in ("ENVE", "GS")}
    assert sap.stare() == inainte
    sap.selectari.clear()
    with CititorEforturi(sap) as cititor:
        assert cititor.preincarca(bare, ["ENVE", "GS"])
        citite = len(sap.apeluri_frameforce)
        assert {k: cititor.eforturi(*k) for k in separat} == separat
        assert len(sap.apeluri_frameforce) == citite  # totul din memorie
        assert sap.selectari == ["ENVE", "GS"]
    assert sap.stare() == inainte


@pytest.mark.parametrize("eroare", [EtabsError, KeyboardInterrupt])
def test_starea_se_restaureaza_la_eroare(eroare):
    sap = SapComplet()
    inainte = sap.stare()
    with pytest.raises(eroare):
        with CititorEforturi(sap) as cititor:
            cititor.eforturi("125", "ENVE")
            raise eroare("oprit")
    assert sap.stare() == inainte


def test_unitatile_revin_si_cand_prima_citire_e_intr_un_bloc_cu_alte_unitati():
    """Ca la import și la recitire: cititorul e deschis afară, iar geometria se citește într-un bloc în kN și m."""
    sap = SapComplet()
    sap.unitati = 9
    inainte = sap.stare()
    with CititorEforturi(sap) as cititor:
        with unitati(sap):
            cititor.eforturi("125", "ENVE")
        assert sap.unitati == 9
    assert sap.stare() == inainte


def test_selectia_de_afisare_se_citeste_fara_numele_goale():
    sap = SapComplet()
    stare = StareIesire.citeste(sap)
    assert (stare.cazuri_afisate, stare.combinatii_afisate) == (("DEAD",), ())
    del sap.DatabaseTables  # versiune fără apel: nu e nimic de restaurat
    fara = StareIesire.citeste(sap)
    assert fara.cazuri_afisate is None and fara.combinatii_afisate is None
    fara.restaureaza(sap)


def test_selectie_iesire_pastreaza_afisarea():
    sap = SapComplet()
    inainte = sap.stare()
    with citire.selectie_iesire(sap, "ENVE"):
        assert sap.selectie_combo == {"ENVE": True} and sap.afisate["combinatii"] == ["ENVE"]
    assert sap.stare() == inainte


def test_lista_de_combinatii_aduna_randurile():
    with CititorEforturi(SapComplet()) as cititor:
        ambele = cititor.eforturi("125", "S1; S3")
        assert ambele == cititor.eforturi("125", "S1") + cititor.eforturi("125", "S3")
    assert {r.M3 for r in ambele} == {100.0, 700.0}


def test_preincarcarea_raporteaza_progresul_si_se_opreste():
    _, bare, sap = etaj_trei_deschideri()
    pasi = []
    with CititorEforturi(sap) as cititor:
        assert cititor.preincarca(bare, ["ENVE", "GS"], lambda k, n, t: pasi.append((k, n)))
        assert pasi == [(k, 6) for k in range(7)]
    sap.apeluri_frameforce.clear()
    with CititorEforturi(sap) as cititor:
        assert cititor.preincarca(bare, ["ENVE"], lambda k, n, t: k < 2) is False
    assert len(sap.apeluri_frameforce) == 2


def test_bara_fara_rezultate_nu_opreste_preincarcarea():
    sap = SapComplet()
    sap.m.gs = {}
    with CititorEforturi(sap) as cititor:
        assert cititor.preincarca(["125"], ["GS", "ENVE"])
        assert cititor.eforturi("125", "ENVE")
        with pytest.raises(EtabsError, match="nu are rezultate"):
            cititor.eforturi("125", "GS")


def test_cititorul_cere_with():
    with pytest.raises(RuntimeError, match="with"):
        CititorEforturi(SapComplet()).eforturi("125", "ENVE")


def test_sesiune_foloseste_cititorul_primit():
    sap = SapComplet()
    with CititorEforturi(sap) as cititor:
        with sesiune(sap, cititor) as c:
            assert c is cititor
        c.eforturi("125", "ENVE")  # sesiunea primită rămâne deschisă
    with sesiune(sap) as c:
        assert isinstance(c, CititorEforturi) and c is not cititor


def test_grinda_citita_cu_si_fara_cititor_e_aceeasi():
    ml, bare, sap = etaj_trei_deschideri()
    lant, setari = lant_din_bare(ml, bare), SetariEtabs("ENVE", "GS")
    assert bare_de_citit(ml, [lant]) == bare
    fara = [citeste_deschidere(sap, ml, lant, i, setari) for i in (1, 2, 3)]
    with CititorEforturi(sap) as cititor:
        cu = [citeste_deschidere(sap, ml, lant, i, setari, cititor) for i in (1, 2, 3)]
    assert cu == fara


def test_lista_seismica_da_infasuratoarea_pe_deschidere():
    ml, bare, sap = etaj_trei_deschideri()
    lant = lant_din_bare(ml, bare)
    e = citeste_deschidere(sap, ml, lant, 1, SetariEtabs("ENVE; S3", "GS")).eforturi
    assert (e.M_max_0, e.M_min_0) == (700.0, -568.27)


# ---------------------------------------------------------------- clasa de ductilitate


@pytest.mark.parametrize(("ceruta", "dc"), [(None, "DCH"), ("DCM", "DCM")])
def test_ductilitatea_lipsa_se_presupune_sau_se_alege(ceruta, dc):
    """Presupusă de program: atenționare. Aleasă la citire: numai o notă informativă."""
    ml, bare, sap = etaj_trei_deschideri()
    sap.m.framing_type = 4  # Secondary
    g = grinda_din_lant(sap, ml, lant_din_bare(ml, bare), SetariEtabs("ENVE", "GS", ductilitate_implicita=ceruta))
    for d in g.deschideri:
        assert d.intrari["dc"] == dc and d.etabs["ductilitate_presupusa"] == dc
        nota, = (a for a in d.etabs["avertizari"] if a.startswith("Clasa de ductilitate"))
        assert "Secondary" in nota and (f"S-a presupus {dc}" in nota if ceruta is None else f"{dc}, aleasă" in nota)
        assert _e_atentie(nota, _ETABS_ATENTIE) is (ceruta is None)


def test_ductilitatea_din_etabs_nu_se_schimba():
    ml, bare, sap = etaj_trei_deschideri()
    g = grinda_din_lant(sap, ml, lant_din_bare(ml, bare), SetariEtabs("ENVE", "GS", ductilitate_implicita="DCM"))
    assert {d.intrari["dc"] for d in g.deschideri} == {"DCH"}
    assert not any("presupus" in a for d in g.deschideri for a in d.etabs["avertizari"])


def test_recitirea_pastreaza_clasa_aleasa_de_utilizator():
    ml, bare, sap = etaj_trei_deschideri()
    sap.m.framing_type = 4
    setari = SetariEtabs("ENVE", "GS")
    g = grinda_din_lant(sap, ml, lant_din_bare(ml, bare), setari)
    g.deschideri[0].intrari["dc"] = "DCM"  # ales de utilizator
    lanturi.reciteste_grinda(sap, ml, g, setari)
    assert [d.intrari["dc"] for d in g.deschideri] == ["DCM", "DCH", "DCH"]
    note = [next(a for a in d.etabs["avertizari"] if a.startswith("Clasa")) for d in g.deschideri]
    assert "DCM, păstrată din proiect" in note[0] and "S-a presupus DCH" in note[1]
    lanturi.reciteste_grinda(sap, ml, g, SetariEtabs("ENVE", "GS", ductilitate_implicita="DCM"))
    assert [d.intrari["dc"] for d in g.deschideri] == ["DCM", "DCM", "DCM"]
    lanturi.reciteste_grinda(sap, ml, g, setari)  # fără altă alegere, cea făcută la citire rămâne aleasă
    assert "DCM, aleasă la citire" in next(a for a in g.deschideri[1].etabs["avertizari"] if a.startswith("Clasa"))


# ---------------------------------------------------------------- înfășurătoarea M pentru desen


def _infasuratori(g):
    return [d.etabs["infasuratoare_M"] for d in g.deschideri]


def test_infasuratoarea_M_la_import_si_recitire_fara_citiri_in_plus():
    ml, bare, sap = etaj_trei_deschideri()
    setari = SetariEtabs("ENVE", "GS")
    g = grinda_din_lant(sap, ml, lant_din_bare(ml, bare), setari)
    assert len(sap.apeluri_frameforce) == 2 * len(bare)
    asteptat = [[0.0, 321.44, -568.27], [0.5, 150.0, -20.0], [1.0, 462.5, -421.88]]
    assert [[list(p) for p in x] for x in _infasuratori(g)] == [asteptat] * 3
    assert all("infasuratoare_M" not in d.intrari for d in g.deschideri)
    sap.m.enve[2.475] = (160.0, -25.0)
    lanturi.reciteste_grinda(sap, ml, g, setari)
    assert [tuple(x[1]) for x in _infasuratori(g)] == [(0.5, 160.0, -25.0)] * 3


def test_infasuratoarea_M_a_unei_liste_si_a_doua_bare():
    rand = lambda s, m, c="A": citire.RandEfort(s, c, "", 0.0, m, "e", s)  # noqa: E731
    doua_bare = [rand(0.2, 10), rand(2.0, 5), rand(2.0, 7), rand(4.2, -3)]  # la 2.0 m se întâlnesc barele
    assert infasuratoare_M(doua_bare) == ((0.0, 10, 10), (0.45, 7, 5), (1.0, -3, -3))
    lista = doua_bare + [rand(s, -20.126, "B") for s in (0.2, 2.0, 4.2)]
    assert infasuratoare_M(lista) == ((0.0, 10, -20.13), (0.45, 7, -20.13), (1.0, -3, -20.13))
    assert infasuratoare_M([rand(1.0, 5)]) == ()
