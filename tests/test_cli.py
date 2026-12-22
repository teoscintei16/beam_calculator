"""Linia de comandă (beam_calculator.cli): comenzile fără ETABS, pe un proiect temporar."""

import json
from types import SimpleNamespace

import pytest

from beam_calculator.cli import main
from beam_calculator.proiect import Proiect, configuratie
from beam_calculator.propunere import Reguli


def rulez(capsys, *args) -> tuple[int, dict]:
    cod = main([*map(str, args), "--json"])
    out = capsys.readouterr().out
    return cod, json.loads(out)


@pytest.fixture
def proiect(tmp_path, capsys):
    p = tmp_path / "t.grinzi"
    assert main(["proiect", "nou", str(p)]) == 0
    assert main(["grinda", "nou", str(p), "--titlu", "G1", "--etaj", "P", "--deschideri", "2", "--L", "6"]) == 0
    assert main(["grinda", "seteaza", str(p), "G1", "dc=DCM", "b=300", "h=550", "I.V_G=80", "J.V_G=-80"]) == 0
    assert main(["grinda", "seteaza", str(p), "G1@P", "--deschidere", "1",
                 "I.M_min=-80", "camp.M_max=90", "J.M_min=-200"]) == 0
    assert main(["grinda", "seteaza", str(p), "1", "--deschidere", "2",
                 "I.M_min=-190", "camp.M_max=70", "J.M_min=-85"]) == 0
    capsys.readouterr()
    return p


def test_proiect_si_grinda(proiect, capsys):
    cod, d = rulez(capsys, "proiect", "info", proiect)
    assert cod == 0 and len(d["grinzi"]) == 1
    g = d["grinzi"][0]
    assert (g["titlu"], g["etaj"], g["deschideri"], g["ok"]) == ("G1", "P", 2, True)  # info recalculează
    cod, d = rulez(capsys, "grinda", "arata", proiect, g["id"], "--deschidere", "2")
    assert [x["deschidere"] for x in d["deschideri"]] == [2]
    assert d["deschideri"][0]["eforturi"]["I"]["M_min"] == -190
    assert d["deschideri"][0]["h"] == 550


def test_seteaza_armare_etrieri_materiale(proiect, capsys):
    assert main(["grinda", "seteaza", str(proiect), "1", "--deschidere", "1-2", "jos=2Ø22 + 2Ø16 / 2Ø16",
                 "etrieri=10/100/2; 8/150/2", "beton=C25/30", "e=40"]) == 0
    g = Proiect.incarca(proiect).grinzi[0]
    assert configuratie(g.deschideri[1].intrari, "jos") == (((2, 22.0), (2, 16.0)), ((2, 16.0),))
    assert g.deschideri[0].intrari["etrieri"] == [[10.0, 100.0, 2], [8.0, 150.0, 2]]
    assert g.materiale["beton"] == "C25/30" and g.materiale["e"] == 40.0
    capsys.readouterr()
    for gresit in ("jos=3x20x", "beton=C99", "dc=DCX", "necunoscut=1", "b=abc"):
        cod, d = rulez(capsys, "grinda", "seteaza", proiect, "1", gresit)
        assert cod == 1 and d["eroare"], gresit
    cod, d = rulez(capsys, "grinda", "seteaza", proiect, "1", "--deschidere", "3", "b=300")
    assert cod == 1 and "1–2" in d["eroare"]


def test_grinda_negasita_si_fisier_lipsa(proiect, tmp_path, capsys):
    cod, d = rulez(capsys, "grinda", "arata", proiect, "G9")
    assert cod == 1 and "G1@P" in d["eroare"]
    cod, d = rulez(capsys, "calcul", tmp_path / "lipsa.grinzi")
    assert cod == 1 and "Nu există" in d["eroare"]


def test_calcul_propune_aplica(proiect, capsys):
    cod, d = rulez(capsys, "calcul", proiect)
    assert cod in (0, 2) and len(d["grinzi"][0]["deschideri"]) == 2
    cod, d = rulez(capsys, "propune", proiect, "G1")
    assert cod == 0 and d["status"] == "ok" and d["reguli"] == "implicite"
    assert {z["zona"] for z in d["solutie"]["zone"]} == {"R0", "R1a", "R1b", "R2", "C1", "C2"}
    assert d["solutie"]["reazeme_rand1_comun"] == [1]
    assert all(v["ok"] for v in d["verificare"])
    assert "aplicata" not in d
    recomandata = d["solutie"]["armare"]
    cod, d = rulez(capsys, "propune", proiect, "G1", "--aplica")
    assert cod == 0 and d["aplicata"] == 0
    g = Proiect.incarca(proiect).grinzi[0]
    from beam_calculator import armare as arm
    assert g.deschideri[1].rand1_comun_cu_precedenta
    assert [{k: arm.text(configuratie(x.intrari, k)) for k in ("jos", "st", "dr")} for x in g.deschideri] == recomandata
    assert all(x.rezultat and x.rezultat["ok"] for x in g.deschideri)  # recalculată la aplicare
    cod, d = rulez(capsys, "calcul", proiect)
    assert cod == 0 and d["ok"]
    cod, d = rulez(capsys, "propune", proiect, "G1", "--aplica", "99")
    assert cod == 1


def test_propune_date_lipsa_si_insuficienta(proiect, capsys):
    main(["grinda", "seteaza", str(proiect), "1", "--deschidere", "2", "dc="])
    capsys.readouterr()
    cod, d = rulez(capsys, "propune", proiect, "1")
    assert cod == 1 and d["status"] == "date"
    main(["grinda", "seteaza", str(proiect), "1", "dc=DCM", "b=200", "h=300", "I.M_min=-900"])
    capsys.readouterr()
    cod, d = rulez(capsys, "propune", proiect, "1")
    assert cod == 2 and d["status"] == "insuficient" and d["diagnostic"]


def test_reguli(proiect, tmp_path, capsys):
    f = tmp_path / "r.json"
    cod, d = rulez(capsys, "reguli", "seteaza", "--fisier", f, "raport_maxim=1.3", "diametre=[14,16,20]",
                   "simetrie_fortata=da", "metoda_Mrd=simplificat", "variante_per_zona=10")
    assert cod == 0
    r = Reguli.incarca(f)
    assert (r.raport_maxim, r.diametre, r.simetrie_fortata, r.metoda_Mrd, r.variante_per_zona) == (
        1.3, [14, 16, 20], True, "simplificat", 10)
    assert isinstance(r.variante_per_zona, int)
    for gresit in ("metoda_Mrd=altceva", "nu_exista=1", "diametre=14"):
        cod, d = rulez(capsys, "reguli", "seteaza", "--fisier", f, gresit)
        assert cod == 1, gresit
    cod, d = rulez(capsys, "reguli", "arata", "--fisier", f)
    assert d["sursa"].startswith("fișierul") and d["raport_maxim"] == 1.3
    # regulile proiectului, folosite de propunere
    cod, d = rulez(capsys, "reguli", "seteaza", "--proiect", proiect, "diametre=[16,20]", "calareti_locali=false")
    assert Proiect.incarca(proiect).reguli_armare["diametre"] == [16, 20]
    cod, d = rulez(capsys, "propune", proiect, "1")
    assert d["reguli"] == "proiect"
    assert d["solutie"]["reazeme_rand1_comun"] == []
    assert {z["zona"] for z in d["solutie"]["zone"]} == {"R0", "R1", "R2", "C1", "C2"}
    assert all("14" not in z["armare"] and "18" not in z["armare"] for z in d["solutie"]["zone"])
    cod, d = rulez(capsys, "propune", proiect, "1", "--reguli", f)
    assert d["reguli"].startswith("fișierul")
    cod, d = rulez(capsys, "reguli", "export", "-o", tmp_path / "e.json", "--proiect", proiect)
    assert Reguli.incarca(tmp_path / "e.json").diametre == [16, 20]
    # textul se poate afișa
    assert main(["reguli", "arata", "--ajutor"]) == 0
    assert "[Profile]" in capsys.readouterr().out


def test_raport_html(proiect, tmp_path, capsys):
    cod, d = rulez(capsys, "raport", proiect, "-o", tmp_path / "r.html", "--fara-schite")
    assert cod == 0
    h = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert "<svg" in h and 'class="eroare" title' not in h and "G1" in h
    cod, d = rulez(capsys, "raport", proiect, "-o", tmp_path / "r.txt")
    assert cod == 1


def test_textul_comenzilor(proiect, capsys):
    """Ieșirea pentru oameni (fără --json) nu crapă."""
    p = str(proiect)
    for args in (["proiect", "info", p], ["grinda", "arata", p, "1"], ["calcul", p],
                 ["propune", p, "1", "--alternative"], ["reguli", "arata", "--proiect", p]):
        assert main(args) in (0, 2), args
    out = capsys.readouterr().out
    assert "G1" in out and "MRd" in out


def test_python_m_beam_calculator(proiect):
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-m", "beam_calculator", "proiect", "info", str(proiect), "--json"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and json.loads(r.stdout)["grinzi"][0]["titlu"] == "G1"


def test_antetul_raportului(proiect, tmp_path, capsys):
    cod, d = rulez(capsys, "proiect", "antet", proiect, "lucrare=Bloc P+10", "beneficiar=SC Test SRL",
                   "sef_proiect=Ing. A", "verificat=Ing. B")
    assert cod == 0 and d["lucrare"] == "Bloc P+10"
    assert Proiect.incarca(proiect).antet["verificat"] == "Ing. B"
    cod, d = rulez(capsys, "proiect", "antet", proiect, "beneficiar=")
    assert "beneficiar" not in d
    cod, d = rulez(capsys, "proiect", "antet", proiect, "necunoscut=1")
    assert cod == 1
    rulez(capsys, "raport", proiect, "-o", tmp_path / "r.html", "--fara-schite")
    h = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert "Bloc P+10" in h and "class='cartus'" in h and "Ing. A" in h and "P100-1" in h


def test_propune_arata_etrierii(proiect, capsys):
    cod, d = rulez(capsys, "propune", proiect, "1")
    assert d["solutie"]["etrieri"] and all(e["ok"] for e in d["solutie"]["etrieri"])
    cod, d = rulez(capsys, "propune", proiect, "1", "--aplica")
    g = Proiect.incarca(proiect).grinzi[0]
    assert [x.intrari["etrieri"] for x in g.deschideri] == [
        e["seturi"] for e in d["solutie"]["etrieri"]]


def _stiva_salvata(tmp_path, f_tinta=1.04):
    from beam_calculator import redistribuire_verticala as rv
    from tests.test_redistribuire_plan import _stiva
    from tests.test_redistribuire_verticala import _grinda
    cap = rv.capacitate_maxima(_grinda("E3", 100.0))[0]
    pr = _stiva(min(cap["jos"], cap["dr"]), f_tinta)
    p = tmp_path / "stiva.grinzi"
    pr.salveaza(p)
    return p


def test_armeaza_schita_si_etaj(tmp_path, capsys):
    p = _stiva_salvata(tmp_path, 1.09)
    fara = tmp_path / "eforturi_brute.grinzi"
    cod, d = rulez(capsys, "armeaza", p, "--etaj", "E3", "-o", fara)
    assert cod == 2 and not d["cu_redistribuiri"] and d["pasi"] == []
    assert not next(g for g in d["grinzi"] if g["titlu"] == "B1")["ok"]

    cod, d = rulez(capsys, "armeaza", p, "--etaj", "E3", "--cu-redistribuiri", "--jurnal")
    assert {g["etaj"] for g in d["grinzi"]} == {"E3"}
    b1 = next(g for g in d["grinzi"] if g["titlu"] == "B1")
    assert b1["stare"] == "redistribuiri" and b1["ok"] and b1["folosite"]
    assert cod == (0 if all(g["ok"] for g in d["grinzi"]) else 2)
    cod, d = rulez(capsys, "calcul", p, "--etaj", "E3")
    assert {g["etaj"] for g in d["grinzi"]} == {"E3"}
    cod, d = rulez(capsys, "manual", "arata", p, "B1@E3")
    assert cod == 0 and d["seism"]
    cod, d = rulez(capsys, "schita", p, "B1@E3", "-o", tmp_path / "schite", "--vederi", "auto", "deschideri")
    assert cod == 0
    nume = {f.split("\\")[-1].split("/")[-1] for f in d["fisiere"]}
    assert any(n.endswith("_B1.png") for n in nume) and any(n.endswith("_B1_D1.png") for n in nume)
    assert any("_verticala" in n or "_plan" in n for n in nume)
    assert all((tmp_path / "schite" / "E3" / n).stat().st_size > 1000 for n in nume)
    assert rulez(capsys, "calcul", p, "--etaj", "E99")[0] == 1


def test_armeaza_ignora_redistribuirea_din_start_la_eforturi_brute(proiect, capsys):
    p = Proiect.incarca(proiect)
    p.reguli_armare = Reguli(redistribuire_camp=True, redistribuire_camp_din_start=True).ca_dict()
    p.salveaza(proiect)
    cod, d = rulez(capsys, "armeaza", proiect, "--fara-redistribuiri")
    assert cod == 0 and not d["cu_redistribuiri"]
    assert all(not x.intrari.get("redistribuire_camp") for x in Proiect.incarca(proiect).grinzi[0].deschideri)


def test_calcul_si_editare_date_invalide(tmp_path, proiect, capsys):
    gol = tmp_path / "gol.grinzi"
    Proiect().salveaza(gol)
    assert rulez(capsys, "calcul", gol)[0] == 1
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "grinda", "seteaza", proiect, "G1", "I.M_min=nan")
    assert cod == 1 and "finit" in d["eroare"]
    assert proiect.read_bytes() == inainte
    cod, d = rulez(capsys, "calcul", proiect, "--optiune-necunoscuta")
    assert cod == 1 and "--optiune-necunoscuta" in d["eroare"]


def test_propunere_cauta_etrieri_dincolo_de_lista_afisata(tmp_path, capsys):
    from tests.test_propunere import grinda

    g = grinda(1, [(173, 168, 211)], b=400, h=500, L=3, dc="DCH")
    eforturi = g.deschideri[0].intrari["eforturi"]
    # 600 kN: abia Φ12/100 + Φ12/100 ajunge (pașii doar 100 / 150 / 200, decizia din 08.12.2026; la 660 kN
    # soluția de dinainte folosea 75 mm, acum exclus)
    eforturi["I"]["V_G"], eforturi["J"]["V_G"] = 600, -600
    p = tmp_path / "etrieri.grinzi"
    Proiect(grinzi=[g], reguli_armare=Reguli(alternative=0).ca_dict()).salveaza(p)
    cod, d = rulez(capsys, "propune", p, "1")
    assert cod == 0 and not d["alternative"] and d["verificare_calcul"][0]["ok"]
    assert d["solutie"]["etrieri"][0]["seturi"] == [[12.0, 100.0, 2, 100.0]] * 2

    eforturi["I"]["V_G"], eforturi["J"]["V_G"] = 1500, -1500
    Proiect(grinzi=[g]).salveaza(p)
    inainte = p.read_bytes()
    cod, d = rulez(capsys, "propune", p, "1", "--aplica")
    assert cod == 2 and not d["verificare_calcul"][0]["ok"]
    assert p.read_bytes() == inainte


def test_ductilitatea_ramane_blocanta_dupa_redistribuire(tmp_path, capsys):
    from beam_calculator import calculeaza
    from beam_calculator.proiect import date_deschidere, seteaza_configuratie
    from tests.test_propunere import grinda

    g = grinda(1, [(90, 90, 90)], b=400, h=400, L=7, dc="DCH")
    d = g.deschideri[0]
    for k in ("st", "dr"):
        seteaza_configuratie(d.intrari, k, (((5, 25),), ((3, 25),)))
    seteaza_configuratie(d.intrari, "jos", (((4, 25),),))
    d.intrari["etrieri"] = [[12, 75, 4]]
    d.intrari["inclinate"] = [4, 25]
    initial = calculeaza(date_deschidere(d, g.materiale))
    d.intrari["eforturi"]["I"]["M_min"] = -1.05 * initial.sectiuni["st"].M_Rd
    p = tmp_path / "ductilitate.grinzi"
    Proiect(grinzi=[g]).salveaza(p)
    assert rulez(capsys, "manual", "delta", p, "1", "D1:st", "10")[0] == 0
    cod, data = rulez(capsys, "calcul", p)
    calcul = data["grinzi"][0]["deschideri"][0]
    assert cod == 2 and calcul["ok_ductilitate"] is False
    assert all(v["ok"] for v in calcul["sectiuni"].values())
    assert calcul["ok_etrieri"] and calcul["ok_inclinate"]
    html = tmp_path / "raport.html"
    assert rulez(capsys, "raport", p, "-o", html, "--fara-schite")[0] == 0
    assert "✔ cu redistribuire" not in html.read_text(encoding="utf-8")


def test_combinatiile_etabs_se_aleg_explicit(tmp_path, capsys, monkeypatch):
    from beam_calculator import cli

    def fara_com():
        pytest.fail("Lipsa combinațiilor trebuie raportată înaintea conectării la ETABS.")

    monkeypatch.setattr(cli, "_sap", fara_com)
    p = tmp_path / "p.grinzi"
    Proiect().salveaza(p)
    for args in (("grinda", "B1", "E3"), ("importa", p, "E3", "--toate")):
        cod, d = rulez(capsys, "etabs", *args)
        assert cod == 1 and "etabs model --json" in d["eroare"]


def test_recitirea_noii_combinatii_este_pe_tot_proiectul(proiect, capsys, monkeypatch):
    from copy import deepcopy
    from beam_calculator import cli
    from beam_calculator.etabs import lanturi

    p = Proiect.incarca(proiect)
    a = p.grinzi[0]
    b = deepcopy(a)
    b.id, b.titlu = "g2", "G2"
    a.sursa = b.sursa = "etabs"
    p.grinzi.append(b)
    p.combinatie_seismica, p.combinatie_gravitationala = "S", "G"
    p.salveaza(proiect)
    sap = SimpleNamespace(GetPresentUnits=lambda: 6, SetPresentUnits=lambda u: 0)
    monkeypatch.setattr(cli, "_sap", lambda: sap)
    monkeypatch.setattr(cli, "_model_lanturi", lambda *args: None)

    def reciteste(sap, ml, g, setari, cititor=None):
        assert setari.combinatie_gravitationala == "G nou"
        for d in g.deschideri:
            d.intrari["eforturi"]["I"]["V_G"] = 110

    monkeypatch.setattr(lanturi, "reciteste_grinda", reciteste)
    inainte = proiect.read_bytes()
    assert rulez(capsys, "etabs", "reciteste", proiect, "G1", "--grav", "G nou")[0] == 1
    assert proiect.read_bytes() == inainte
    cod, d = rulez(capsys, "etabs", "reciteste", proiect, "--grav", "G nou")
    assert cod == 0 and len(d["recitite"]) == 2
    p = Proiect.incarca(proiect)
    assert p.combinatie_gravitationala == "G nou"
    assert all(x.intrari["eforturi"]["I"]["V_G"] == 110 and x.rezultat for g in p.grinzi for x in g.deschideri)


def test_exporta_grinzile_legate_prin_transfer(tmp_path, capsys):
    p = _stiva_salvata(tmp_path, 1.09)
    assert rulez(capsys, "rezolva", p, "B1@E3")[0] == 0
    f = tmp_path / "transfer.grinzi"
    cod, d = rulez(capsys, "proiect", "exporta", p, "B1@E3", "-o", f)
    assert cod == 0 and d["incluse_prin_transferuri"]
    g = next(x for x in Proiect.incarca(f).grinzi if x.titlu == "B1" and x.etaj == "E3")
    assert g.deschideri[0].intrari["redistribuire_verticala"]
    assert rulez(capsys, "calcul", f, "B1@E3")[0] == 0
    assert rulez(capsys, "calcul", f, "B1@E3", "--fara-redistribuiri")[0] == 2
    assert Proiect.incarca(f).grinda(g.id).deschideri[0].intrari["redistribuire_verticala"]


def test_manual_reazem_si_delta(proiect, capsys):
    from beam_calculator import redistribuire as red
    from beam_calculator import redistribuire_camp as rc
    cod, d = rulez(capsys, "manual", "reazem", proiect, "G1", "D1:st", "D2:dr")
    assert cod == 0 and d["cedeaza"] == "D1:st" and d["preia"] == "D2:dr"
    g = Proiect.incarca(proiect).grinzi[0]
    assert red.manuale(g) == [((0, "st"), (1, "dr"))]
    assert rulez(capsys, "manual", "reazem", proiect, "G1", "D1:dr", "D2:st")[0] == 1  # reazemul comun: automat
    cod, d = rulez(capsys, "manual", "arata", proiect, "G1")
    assert d["reazem_reazem"][0]["preia"] == "D2:dr"
    assert rulez(capsys, "manual", "reazem", proiect, "G1", "D1:st", "--sterge")[0] == 0
    assert not red.manuale(Proiect.incarca(proiect).grinzi[0])
    cod, d = rulez(capsys, "manual", "delta", proiect, "G1", "D1:dr", "5")
    assert cod == 0 and d["deschideri"] == [1, 2]
    g = Proiect.incarca(proiect).grinzi[0]
    assert rc.factori(g.deschideri[0].intrari)[1] == pytest.approx(0.05)
    assert rulez(capsys, "manual", "delta", proiect, "G1", "D1:dr", "50")[0] == 1  # peste limită
    assert rulez(capsys, "manual", "delta", proiect, "G1", "D1:x", "5")[0] == 1


def test_manual_transfer(tmp_path, capsys):
    from beam_calculator import redistribuire_verticala as rv
    p = _stiva_salvata(tmp_path)
    cod, d = rulez(capsys, "manual", "transfer", p, "B1@E3", "D1:dr")
    assert cod == 0 and any("B1@E4" in c for c in d["candidati"])
    cod, d = rulez(capsys, "manual", "transfer", p, "B1@E3", "D1:dr", "--spre", "B1@E4", "D1:dr", "--reducere", "0.02")
    assert d["factor"] == pytest.approx(0.98)
    pr = Proiect.incarca(p)
    g = next(x for x in pr.grinzi if x.titlu == "B1" and x.etaj == "E3")
    assert rv.factor(g.deschideri[0].intrari, "J") == pytest.approx(0.98)
    assert rulez(capsys, "manual", "transfer", p, "B1@E3", "D1:dr", "--spre", "B2@E9", "D1:dr")[0] == 1
    assert rulez(capsys, "manual", "transfer", p, "B1@E3", "--anuleaza")[0] == 0
    g = next(x for x in Proiect.incarca(p).grinzi if x.titlu == "B1" and x.etaj == "E3")
    assert rv.factor(g.deschideri[0].intrari, "J") == pytest.approx(1.0)


def test_seteaza_pe_reazemul_comun_schimba_si_fata_vecina(tmp_path, capsys):
    """grinda_continua: rândul 1 e comun la reazemul interior, călăreții diferă (2Ø20 stânga, 2Ø16 dreapta)."""
    import shutil
    from pathlib import Path
    p = tmp_path / "c.grinzi"
    shutil.copy(Path(__file__).parent / "proiecte" / "grinda_continua.grinzi", p)
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "--deschidere", "2", "st=5Ø25 / 2Ø16")
    assert cod == 0 and d["fete_vecine"] == ["D1:dr"]
    g = Proiect.incarca(p).grinzi[0]
    assert configuratie(g.deschideri[1].intrari, "st") == (((5, 25.0),), ((2, 16.0),))
    assert configuratie(g.deschideri[0].intrari, "dr") == (((5, 25.0),), ((2, 20.0),))  # călăreții rămân
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "--deschidere", "1", "dr=4Ø22")
    assert d["fete_vecine"] == ["D2:st"]
    g = Proiect.incarca(p).grinzi[0]
    assert configuratie(g.deschideri[1].intrari, "st") == (((4, 22.0),), ((2, 16.0),))
    # reazemele de capăt nu au față vecină
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "--deschidere", "1", "st=3Ø20")
    assert d["fete_vecine"] == []
    # fără armare continuă, rândul 1 declarat comun tot trece pe fața vecină (ca în schița interactivă)
    assert main(["grinda", "seteaza", str(p), "1", "armare_continua=nu"]) == 0
    capsys.readouterr()
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "--deschidere", "2", "st=3Ø25 / 2Ø16")
    assert d["fete_vecine"] == ["D1:dr"]
    assert configuratie(Proiect.incarca(p).grinzi[0].deschideri[0].intrari, "dr") == (((3, 25.0),),)  # dr=4Ø22: fără călăreți


def test_forta_taietoare_maxima_din_cli(tmp_path, capsys):
    """Opțiunea grinzii: pe capete (implicit, statică) sau maximă la ambele capete."""
    import shutil
    from pathlib import Path
    p = tmp_path / "s.grinzi"
    shutil.copy(Path(__file__).parent / "proiecte" / "grinda_simpla.grinzi", p)
    cod, capete = rulez(capsys, "calcul", p)
    assert Proiect.incarca(p).grinzi[0].materiale["forta_taietoare"] == "capete"
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "forta_taietoare=maxima")
    assert cod == 0 and Proiect.incarca(p).grinzi[0].materiale["forta_taietoare"] == "maxima"
    cod, maxima = rulez(capsys, "calcul", p)
    zc, zm = (x["grinzi"][0]["deschideri"][0]["etrieri_zone"] for x in (capete, maxima))
    assert zm["st"]["V_etr"] == zm["dr"]["V_etr"] == max(zc["st"]["V_etr"], zc["dr"]["V_etr"])
    assert zc["st"]["V_etr"] != zc["dr"]["V_etr"]
    cod, d = rulez(capsys, "grinda", "seteaza", p, "1", "forta_taietoare=medie")
    assert cod == 1 and "capete sau maxima" in d["eroare"]
