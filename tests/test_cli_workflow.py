import json
from xml.etree import ElementTree as ET

import pytest

from beam_calculator.proiect import GrindaProiect, Proiect, date_grinda, deschideri_manuale
from beam_calculator.propunere import Reguli
from beam_calculator.propunere.candidati import genereaza
from beam_calculator.propunere.reguli import Profil

from .test_cli import proiect, rulez  # fixture și helper pentru aceeași intrare CLI


def test_calcul_json_cu_moment_nul(proiect, capsys):
    cod, r = rulez(capsys, "calcul", proiect, "G1")
    assert cod in (0, 2)
    assert r["grinzi"][0]["deschideri"][0]["sectiuni"]["jos"]["raport"] is not None
    rulez(capsys, "grinda", "seteaza", proiect, "G1", "camp.M_max=0", "I.M_min=0", "J.M_min=0")
    cod, r = rulez(capsys, "calcul", proiect, "G1")
    assert r["grinzi"][0]["deschideri"][0]["sectiuni"]["jos"]["raport"] is None


def test_propune_strict_lot_nu_scrie_proiect_partial(proiect, capsys):
    pr = Proiect.incarca(proiect)
    pr.reguli_armare["propune_etrieri"] = False  # verifică etrierii existenți în acest test
    d = deschideri_manuale(1, 6)[0]
    d.intrari.update(dc="DCM", b=300, h=550, etrieri=[[4, 200, 2]])
    d.intrari["eforturi"]["I"].update(M_min=-80, V_G=80)
    d.intrari["eforturi"]["J"].update(M_min=-80, V_G=-80)
    d.intrari["eforturi"]["camp"]["M_max"] = 70
    pr.grinzi.append(GrindaProiect("Etrieri insuficienți", deschideri=[d]))
    pr.salveaza(proiect)
    original = proiect.read_bytes()
    cod, r = rulez(capsys, "propune", proiect, "--toate", "--strict", "--aplica")
    assert cod == 2 and proiect.read_bytes() == original and "salvat" not in r
    assert r["grinzi"][0]["ok_calcul"] and not r["grinzi"][1]["ok_calcul"]
    assert "etrierii" in r["grinzi"][1]["verificare"][0]["probleme"][-1]


def test_pachet_pastreaza_surse_si_variantă(tmp_path, capsys):
    cale = tmp_path / "p.grinzi"
    grinzi = [GrindaProiect("B1", etaj=n, deschideri=deschideri_manuale(d))
              for n, d in (("P", 1), ("E1", 1), ("E2", 2))]
    for g, M in zip(grinzi, (-90, -110, -75)):
        g.deschideri[0].intrari["eforturi"]["I"]["M_min"] = M
    Proiect(grinzi=grinzi).salveaza(cale)
    cod, out = rulez(capsys, "proiect", "pachet", cale, "P-E2", "P", "E1", "E2")
    assert cod == 0 and len(out["grinzi"]) == 2
    p = Proiect.incarca(cale)
    a, b = [g for g in p.grinzi if g.pachet == "P-E2"]
    assert len(b.deschideri) == 2 and a.surse_pachet == [g.id for g in grinzi[:2]]
    d = a.deschideri[0]
    assert d.intrari["eforturi"]["I"]["M_min"] == -110
    assert d.etabs["surse_pachet"]["I.M_min"]["etaj"] == "E1"


def test_lungimi_si_etrieri_pe_zone_in_calcul_si_raport(proiect, tmp_path, capsys):
    pytest.importorskip("PySide6")
    from beam_calculator.gui.armare_schita import _G

    cod, _ = rulez(capsys, "grinda", "seteaza", proiect, "G1", "L_ax=6.4", "L_liber=6",
                   "etrieri.I=8/100/2; 8/100/2", "etrieri.camp=8/150/2", "zona.I=1", "zona.J=1")
    assert cod == 0
    g = Proiect.incarca(proiect).grinzi[0]
    date = date_grinda(g.deschideri[0].intrari, g.materiale)
    assert (date.L, date.L_lumina) == (6.4, 6)
    desen = _G(g.deschideri[0], g.materiale)
    assert (desen.L, desen.L0) == (6400.0, 6000.0)
    _, r = rulez(capsys, "calcul", proiect)
    zone = r["grinzi"][0]["deschideri"][0]["etrieri_zone"]
    assert [zone[z]["lungime"] for z in ("st", "camp", "dr")] == [1, 4, 1]
    assert zone["st"]["V_Rd_s"] == pytest.approx(3 * zone["camp"]["V_Rd_s"])
    html = tmp_path / "pachet.html"
    cod, r = rulez(capsys, "raport", proiect, "--compact", "-o", html)
    assert cod == 0 and r["schite_numar"] == r["schite_asteptate"] == 2
    assert not r["schite_lipsa"]
    pagina = html.read_text(encoding="utf-8")
    assert "Ø8/150 (2 ram.)" in pagina and "Pasul 12" not in pagina
    assert pagina.count("data:image/svg+xml;base64") == 2


def test_profil_modele_exacte():
    profil = Profil("modele", max_diametru=22, max_bare_rand1="4", max_bare_rand2=3,
                    modele_randuri=[[4, 2], [3, 3]])
    r = Reguli(diametre=[22], acoperire_laterala=30)
    configuratii = genereaza(profil, r, 400, 8)
    assert {tuple(sum(n for n, _ in rand) for rand in config) for config in configuratii} == {(4, 2), (3, 3)}
    assert all(len(config[0]) == 1 for config in configuratii)


def test_etabs_xml_extreme_cu_provenienta(tmp_path, capsys):
    rad = ET.Element("NewDataSet")

    def rand(tabel, **campuri):
        el = ET.SubElement(rad, tabel.replace(" ", "_x0020_"))
        for k, v in campuri.items():
            ET.SubElement(el, k.replace(" ", "_x0020_")).text = str(v)

    rand("Program Control", CurrUnits="N, mm, C")
    rand("Story Definitions", Name="P")
    rand("Point Object Connectivity", UniqueName="1", X=0, Y=0, Z=0)
    rand("Point Object Connectivity", UniqueName="2", X=5000, Y=0, Z=0)
    rand("Beam Object Connectivity", **{"Unique Name": "B123"}, Story="P", BeamBay="B1", UniquePtI=1, UniquePtJ=2)
    rand("Frame Assignments - Summary", UniqueName="B123", Label="B1", **{"Analysis Section": "GR"})
    rand("Frame Section Property Definitions - Concrete Rectangular", Name="GR", Material="C35/45", Depth=600, Width=400)
    rand("Frame Assignments - End Length Offsets", UniqueName="B123", **{"Offset I": 200, "Offset J": 300})
    for caz, tip in (("ENVE", "Envelope"), ("GS", "Linear Add")):
        rand("Load Combination Definitions", Name=caz, Type=tip)
        for statie, M in ((200, -30), (1000, 100), (2500, 60), (4700, -50)):
            rand("Element Forces - Beams", Story="P", Station=statie, M3=M * 1_000_000, V2=30_000,
                 Element="E", **{"Unique Name": "B123", "Output Case": caz})
    cale = tmp_path / "etabs.xml"
    ET.ElementTree(rad).write(cale, encoding="utf-8")
    cod, r = rulez(capsys, "etabs", "grinda", "B1", "P", "--xml", cale, "--seism", "ENVE", "--grav", "GS")
    assert cod == 0 and (r["b"], r["h"], r["L"]) == (400, 600, 5)
    assert r["camp"]["statie"] == 1 and r["camp"]["M_max"] == 100
    assert r["extreme"]["M_max"]["obiect"] == "B123" and r["extreme"]["V_G_abs"]["V2"] == 30


def test_redistribuire_pe_caz_semnat(tmp_path, capsys):
    cale = tmp_path / "studiu.json"
    d = {"id": "1", "nod_I": "A", "nod_J": "B", "redistribuie_I": True, "statii": [
        {"x": 0.2, "M": -120, "V": -70}, {"x": 2.45, "M": 100, "V": 1},
        {"x": 4.7, "M": -100, "V": 55},
    ]}
    c = {"id": "C1", "tip": "static_liniar", "deschideri": [d]}
    date = {"semn_dM_dx": -1, "cazuri": [c]}
    cale.write_text(json.dumps(date), encoding="utf-8")
    cod, r = rulez(capsys, "redistribuire", cale, "--procent", 10)
    assert cod == 0 and not r["noduri_verificate"]
    assert r["cazuri"][0]["delta_moment_la_noduri"] == {"A": 12, "B": 0}
    studiu = r["cazuri"][0]["deschideri"][0]
    assert [s["M"] for s in studiu["studiu"]] == pytest.approx([-108, 106, -100])
    assert studiu["delta_V"] == pytest.approx(12 / 4.5)
    c["tip"] = "envelope"
    cale.write_text(json.dumps(date), encoding="utf-8")
    assert rulez(capsys, "redistribuire", cale, "--procent", 10)[0] == 1
