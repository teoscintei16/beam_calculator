"""Momentul pe reazem: din nod, de la fața reazemului sau maximul lor."""

from __future__ import annotations

from copy import deepcopy

import pytest

from beam_calculator import eforturi_reazem as er
from beam_calculator import cli, pachete
from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.operatii import etabs as op
from beam_calculator.aplicatie.operatii import setari as op_setari
from beam_calculator.etabs.citire import RandEfort
from beam_calculator.proiect import Proiect
from tests.test_operatii_etabs import conectat, lucrare, mediu, tot  # noqa: F401 – `mediu` este fixture


def rand(x, V, M, element="1", caz="ENVE", pas="Max"):
    return RandEfort(statie=x, caz=caz, tip_pas=pas, V2=V, M3=M, element=element, statie_element=x, obiect="1")


def perete():
    """Perete până la 1.0 m: în el momentul crește spre față, iar la față forța tăietoare sare (alt element)."""
    seism = [rand(0.0, -10, -100, pas="Min"), rand(1.0, -200, -180, pas="Min"),
             rand(1.0, -150, -180, "2", pas="Min"), rand(3.0, -50, 40, "2", pas="Min"), rand(5.0, 90, -60, "2", pas="Min"),
             rand(0.0, 5, 20), rand(1.0, 6, 60), rand(1.0, 7, 60, "2"), rand(3.0, 8, 90, "2"), rand(5.0, 95, 30, "2")]
    grav = [rand(0.0, -5, -20, caz="GS"), rand(1.0, -90, -50, caz="GS"), rand(1.0, -70, -50, "2", "GS"),
            rand(3.0, 0, 30, "2", "GS"), rand(5.0, 60, -40, "2", "GS")]
    return seism, grav


def nod(seism, grav):
    return {c: er.valori(x, [r for r in seism if r.statie == x], [r for r in grav if r.statie == x])
            for c, x in (("I", 0.0), ("camp", 3.0), ("J", 5.0))}


def test_la_fata_se_ia_valoarea_din_deschidere_nu_din_perete():
    seism, grav = perete()
    v = er.variante(seism, grav, nod(seism, grav), 5.0, 1.0, 0.0)
    assert v[er.NOD]["I"] == {"statie": 0.0, "M_max": 20, "M_min": -100, "V_G": -5, "V": 10, "V_seism": 10}
    assert v[er.FATA]["I"] == {"statie": 1.0, "M_max": 60, "M_min": -180, "V_G": -70, "V": 150, "V_seism": 147}
    assert v[er.MAXIM]["I"] == v[er.FATA]["I"]
    assert v[er.FATA]["J"] == v[er.NOD]["J"]  # fără reazem de traversat, fața e nodul


def test_intre_statii_se_interpoleaza_iar_maximul_e_pe_fiecare_efort():
    seism, grav = perete()
    v = er.variante(seism, grav, nod(seism, grav), 5.0, 1.0, 1.0)
    assert v[er.FATA]["J"] == pytest.approx({"statie": 4.0, "M_max": 60, "M_min": -10, "V_G": 30, "V": 51.5, "V_seism": 40})
    # M+ vine de la față, M− și V_G din nod; stația este a momentului negativ
    assert v[er.MAXIM]["J"] == pytest.approx({"statie": 5.0, "M_max": 60, "M_min": -60, "V_G": 60, "V": 95, "V_seism": 60})


def test_partea_seismica_se_separa_de_combinatiile_gravitationale():
    # V_G = −100, V_E = ±80; 1.35 G + 1.5 Q dă −190, mai mult decât −180 din seism
    assert er._taietoare([-190, -20], [-100]) == {"V_G": -100, "V": 190, "V_seism": 180}
    assert er._taietoare([180, 20], [100]) == {"V_G": 100, "V": 180, "V_seism": 180}  # numai seism
    assert er._taietoare([-140, -90], [-100]) == {"V_G": -100, "V": 140, "V_seism": 110}


def test_reazemele_care_acopera_deschiderea_lasa_valorile_din_nod():
    seism, grav = perete()
    n = nod(seism, grav)
    assert er.variante(seism, grav, n, 5.0, 3.0, 2.5) == dict.fromkeys(er.ALEGERI, n)


@pytest.fixture
def importat(mediu):  # noqa: F811
    s = conectat(mediu)
    op.importa(s, lucrare(), [tot(s)])
    # ETABS-ul simulat are aceleași eforturi în nod și la față: un vârf la fața reazemului din stânga
    g = s.proiect.grinzi[0]
    for k in (er.FATA, er.MAXIM):
        v = deepcopy(g.deschideri[0].etabs["pe_reazem"][k])
        v["I"]["M_min"], v["I"]["V_G"] = 1.5 * v["I"]["M_min"] - 10, 2 * v["I"]["V_G"] + 1
        g.deschideri[0].etabs["pe_reazem"][k] = v
    er.schimba(s.proiect, er.NOD)
    return s


def test_importul_pastreaza_variantele_si_foloseste_alegerea_proiectului(mediu):  # noqa: F811
    s = conectat(mediu)
    op_setari.seteaza(s, "etabs.moment_reazem", "fata")
    op.importa(s, lucrare(), [tot(s)])
    assert s.proiect.eforturi_reazem == "fata"
    for d in s.proiect.grinzi[0].deschideri:
        assert set(d.etabs["pe_reazem"]) == set(er.ALEGERI)
        assert d.intrari["V_calcul"] == {
            c: {k: d.etabs["pe_reazem"]["fata"][c][k] for k in ("V", "V_seism")} for c in "IJ"}
        assert "de la fața reazemului" in d.intrari["surse"]["I.M_min"]


def test_setarea_schimba_proiectul_deschis_si_se_poate_anula(importat):
    s = importat
    d = s.proiect.grinzi[0].deschideri[0]
    din_nod = deepcopy(d.intrari["eforturi"])
    r = op_setari.seteaza(s, "etabs.moment_reazem", "maxim")
    d = s.proiect.grinzi[0].deschideri[0]
    assert "o grindă" in r["mesaj"] and r["valori"]["etabs.moment_reazem"] == "maxim"
    assert d.intrari["eforturi"]["I"]["M_min"] == pytest.approx(1.5 * din_nod["I"]["M_min"] - 10)
    assert d.intrari["eforturi"]["J"] == din_nod["J"] and d.rezultat
    s.anuleaza()
    assert s.proiect.eforturi_reazem == "nod" and s.proiect.grinzi[0].deschideri[0].intrari["eforturi"] == din_nod
    assert op_setari.toate(s)["valori"]["etabs.moment_reazem"] == "nod"  # setarea arată proiectul deschis


def test_valoarea_introdusa_manual_ramane(importat):
    s = importat
    d = s.proiect.grinzi[0].deschideri[0]
    d.intrari["eforturi"]["I"]["M_min"] = -77.0
    d.intrari["surse"].pop("I.M_min")
    er.schimba(s.proiect, er.FATA)
    e = s.proiect.grinzi[0].deschideri[0].intrari["eforturi"]["I"]
    assert e["M_min"] == -77.0 and e["V_G"] == d.etabs["pe_reazem"]["fata"]["I"]["V_G"]


def test_nota_apare_doar_cand_fata_e_mai_mare_decat_ce_se_foloseste(importat):
    d = importat.proiect.grinzi[0].deschideri[0]
    assert len(er.nota_fata(d)) == 1 and "stânga" in er.nota_fata(d)[0]
    er.schimba(importat.proiect, er.MAXIM)
    assert er.nota_fata(d) == []


def test_pachetul_urmeaza_grinzile_din_care_e_facut(importat):
    pr = importat.proiect
    g2 = deepcopy(pr.grinzi[0])
    g2.id, g2.etaj = "alt-etaj", "S2"
    pr.grinzi.append(g2)
    pr.etaje = ["S2", "S1"]
    pachet = pachete.formeaza(pr, "P1", ["S1", "S2"])[0]
    pachet.deschideri[0].intrari["armare"] = {"marcaj": 1}
    vechi = pachet.deschideri[0].intrari["eforturi"]["I"]["M_min"]
    schimbate, _ = er.schimba(pr, er.FATA)
    assert pachet in schimbate
    assert pachet.deschideri[0].intrari["eforturi"]["I"]["M_min"] < vechi
    assert pachet.deschideri[0].intrari["armare"] == {"marcaj": 1}


def test_proiectul_vechi_ramane_pe_nod_si_cere_recitire(importat, tmp_path):
    p = tmp_path / "vechi.grinzi"
    importat.proiect.salveaza(p)
    vechi = Proiect.incarca(p)
    for x in vechi.grinzi[0].deschideri:
        x.etabs.pop("pe_reazem")
    assert er.schimba(vechi, er.MAXIM) == ([], [vechi.grinzi[0]])
    with pytest.raises(ValueError):
        er.schimba(vechi, "mijloc")
    fara = importat.proiect.ca_dict()
    fara.pop("eforturi_reazem")
    assert Proiect.din_dict(fara).eforturi_reazem == "nod"
    assert Proiect().eforturi_reazem == er.IMPLICIT == "maxim"


def test_linia_de_comanda_schimba_alegerea(importat, tmp_path, capsys):
    p = tmp_path / "p.grinzi"
    importat.proiect.salveaza(p)
    assert cli.main(["proiect", "reazeme", str(p)]) == 0
    assert "din nod" in capsys.readouterr().out
    assert cli.main(["proiect", "reazeme", str(p), "maxim"]) == 0
    assert "o grindă" in capsys.readouterr().out
    pr = Proiect.incarca(p)
    assert pr.eforturi_reazem == "maxim" and pr.grinzi[0].deschideri[0].rezultat


def test_operatia_e_in_registru(importat):
    r = registru.apeleaza(importat, "setari.toate", {})
    camp = next(c for c in r["schema"] if c["cheie"] == "etabs.moment_reazem")
    assert [v[0] if isinstance(v, (list, tuple)) else v["valoare"] for v in camp["variante"]] == list(er.ALEGERI)
