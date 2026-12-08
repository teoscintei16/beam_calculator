"""Previzualizarea înainte de suprascriere: `--simulare` în CLI (nimic nu se scrie, se arată ce s-ar schimba) și
dialogul de previzualizare din interfață (aceeași comparație, `beam_calculator.diferente`)."""

from __future__ import annotations

import inspect
import json
import os
from copy import deepcopy

import pytest

from beam_calculator import cli as modul
from beam_calculator import diferente as dif
from beam_calculator.cli import main
from beam_calculator.proiect import Proiect


def rulez(capsys, *args) -> tuple[int, dict]:
    cod = main([*map(str, args), "--json"])
    return cod, json.loads(capsys.readouterr().out)


def text(capsys, *args) -> tuple[int, str]:
    cod = main([*map(str, args)])
    return cod, capsys.readouterr().out


@pytest.fixture
def proiect(tmp_path, capsys):
    p = tmp_path / "t.grinzi"
    assert main(["proiect", "nou", str(p)]) == 0
    for titlu, n in (("G1", 2), ("G2", 1)):
        assert main(["grinda", "nou", str(p), "--titlu", titlu, "--etaj", "P", "--deschideri", str(n), "--L", "6"]) == 0
        assert main(["grinda", "seteaza", str(p), f"{titlu}@P", "dc=DCM", "b=300", "h=550", "I.V_G=80", "J.V_G=-80",
                     "I.M_min=-80", "camp.M_max=90", "J.M_min=-120"]) == 0
    assert main(["calcul", str(p), "--salveaza"]) == 0
    p.with_name(p.name + ".bak").unlink()  # copia de la ultima salvare: simularea nu trebuie să facă alta
    capsys.readouterr()
    return p


def _neatins(p, inainte: bytes) -> None:
    assert p.read_bytes() == inainte and not p.with_name(p.name + ".bak").exists()


# ------------------------------------------------------------ CLI


def test_simulabile_sunt_exact_comenzile_care_scriu():
    """--simulare e pe toate comenzile care scriu proiectul și numai pe ele (o comandă nouă care scrie fără
    rând în SIMULABILE oprește testul)."""
    scriu = {n for n, f in vars(modul).items() if n.startswith("cmd_") and callable(f)
             and ("_salveaza(" in inspect.getsource(f))}
    assert scriu == set(modul.SIMULABILE)
    p = modul.parser()
    cu = set()
    for grup in p._subparsers._group_actions[0].choices.values():
        subs = [grup] if grup.get_default("functie") else [
            x for a in grup._subparsers._group_actions for x in a.choices.values()]
        for x in subs:
            if any("--simulare" in a.option_strings for a in x._actions):
                cu.add(x.get_default("functie").__name__)
    assert cu == set(modul.SIMULABILE)


def test_seteaza_simulat(proiect, capsys):
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "grinda", "seteaza", proiect, "G1@P", "--deschidere", "2", "b=350", "J.M_min=-600",
                   "--simulare")
    assert cod == 0
    _neatins(proiect, inainte)
    (s,) = d["simulare"]
    assert s["fisier"] == str(proiect) and s["exista"] and s["comparat_cu"] == str(proiect)
    assert s["neschimbate"] == 1 and not (s["adaugate"] or s["sterse"] or s["inlocuite"] or s["proiect"])
    (m,) = s["modificate"]
    assert m["grinda"] == "G1@P"
    (linie,) = m["schimbari"]
    assert linie.startswith("D2 D2: b 300 → 350; ") and "M_min J -120 → -600" in linie
    assert linie.endswith("verdict OK → NU TRECE")  # verdictul recalculat, nu cel salvat
    cod, t = text(capsys, "grinda", "seteaza", proiect, "G1@P", "b=350", "--simulare")
    assert "\n\nSIMULARE – nu s-a scris nimic. Ce s-ar schimba în " in t and "  ~ G1@P\n      D1 D1: b 300 → 350" in t
    assert "  1 grindă neschimbată" in t
    _neatins(proiect, inainte)


def test_adaugare_stergere_si_fisier_nou(proiect, tmp_path, capsys):
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "grinda", "nou", proiect, "--titlu", "G3", "--deschideri", "3", "--simulare")
    assert cod == 0 and d["simulare"][0]["adaugate"][0]["grinda"] == "G3" and d["simulare"][0]["adaugate"][0][
        "deschideri"] == 3
    cod, d = rulez(capsys, "grinda", "sterge", proiect, "G2@P", "--simulare")
    assert [x["grinda"] for x in d["simulare"][0]["sterse"]] == ["G2@P"]
    _neatins(proiect, inainte)
    nou = tmp_path / "n.grinzi"
    cod, d = rulez(capsys, "proiect", "exporta", proiect, "G1@P", "-o", nou, "--simulare")
    (s,) = d["simulare"]
    assert not nou.exists() and not s["exista"] and s["comparat_cu"] == str(proiect)
    assert [x["grinda"] for x in s["sterse"]] == ["G2@P"] and s["neschimbate"] == 1
    _, t = text(capsys, "proiect", "nou", tmp_path / "gol", "--simulare")
    assert "(fișier nou)" in t and "  fișier nou" in t and not (tmp_path / "gol.grinzi").exists()


def test_propunere_armare_calcul_simulate(proiect, capsys):
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "armeaza", proiect, "--de-la-zero", "--simulare")
    assert cod in (0, 2)
    _neatins(proiect, inainte)
    sch = [s for m in d["simulare"][0]["modificate"] for s in m["schimbari"]]
    assert sch and any("etrieri" in s or "armare" in s for s in sch)
    cod, d = rulez(capsys, "propune", proiect, "G2@P", "--aplica", "--simulare")
    _neatins(proiect, inainte)
    assert [m["grinda"] for m in d["simulare"][0]["modificate"]] == ["G2@P"]
    cod, d = rulez(capsys, "calcul", proiect, "--salveaza", "--simulare")
    assert d["simulare"][0]["modificate"] == [] and d["simulare"][0]["neschimbate"] == 2
    _, t = text(capsys, "calcul", proiect, "--salveaza", "--simulare")
    assert t.rstrip().endswith("  nicio schimbare")
    _, t = text(capsys, "calcul", proiect, "--simulare")  # fără --salveaza: nu scrie oricum
    assert t.rstrip().endswith("SIMULARE – comanda nu ar fi scris nimic.")
    _neatins(proiect, inainte)


def test_reguli_si_schita_simulate(proiect, tmp_path, capsys):
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "reguli", "seteaza", "--proiect", proiect, "etrieri_pas_max_DCM=150", "--simulare")
    assert cod == 0 and d["simulare"][0]["proiect"] == ["regulile de armare schimbate"]
    _neatins(proiect, inainte)
    r = tmp_path / "r.json"
    cod, t = text(capsys, "reguli", "seteaza", "--fisier", r, "etrieri_pas_max_DCM=150", "--simulare")
    assert not r.exists() and f"SIMULARE – nu s-a scris {r}; s-ar seta 1 reguli." in t
    cod, t = text(capsys, "reguli", "seteaza", "--fisier", r, "etrieri_pas_max_DCM=150")
    assert r.exists()  # fără --simulare se scrie


def test_eroarea_si_codul_raman(proiect, capsys):
    inainte = proiect.read_bytes()
    cod, d = rulez(capsys, "grinda", "seteaza", proiect, "G9", "b=1", "--simulare")
    assert cod == 1 and set(d) == {"eroare"}
    _neatins(proiect, inainte)
    assert modul._SIMULARE.get() is None  # simularea nu rămâne activă după comandă
    cod, d = rulez(capsys, "grinda", "seteaza", proiect, "G1@P", "b=350")
    assert cod == 0 and "simulare" not in d and proiect.read_bytes() != inainte


# ------------------------------------------------------------ comparația


def test_diferente_deschidere_toate_campurile(proiect):
    pr = Proiect.incarca(proiect)
    a = pr.grinzi[0].deschideri[0]
    b = deepcopy(a)
    x = b.intrari
    x["L0"] = 5.2
    x["dc"] = "DCH"
    x["inclinate"] = [2, 16]
    x["etrieri"] = [[10, 100, 2, 150], [8, 100, 2]]
    x["eforturi"]["I"]["M_min"] += 0.0001  # sub toleranță
    x["eforturi"]["camp"]["V_G"] = 12.5
    x["redistribuire_camp"] = {"I": 0.1}
    x["cheie_noua"] = 1
    b.rand1_comun_cu_precedenta = True
    b.reazem_st = {"tip": "perete"}
    b.etabs = {"avertizari": ["x"]}
    out = dif.diferente_deschidere(a, b, "ok", "nu")
    assert out == ["L₀ — → 5.2", "clasa DCM → DCH", "etrieri Ø8/100 → Ø10/100 (câmp 150) + Ø8/100",
                   "bare înclinate — → 2Ø16", "V_G câmp 0 → 12.5", "redistribuirea reazem → câmp adăugată",
                   "rândul 1 comun cu deschiderea precedentă: nu → da", "reazemul stâng schimbat",
                   "datele ETABS schimbate", "alte date: cheie_noua", "verdict OK → NU TRECE"], out
    assert "verdict" not in " ".join(dif.diferente_deschidere(a, b))  # stări necunoscute
    c = deepcopy(b)
    c.intrari["redistribuire_camp"] = {"I": 0.2}
    assert "redistribuirea reazem → câmp schimbată" in dif.diferente_deschidere(b, c)
    assert "redistribuirea reazem → câmp eliminată" in dif.diferente_deschidere(b, a)
    c = deepcopy(a)
    c.intrari["etrieri_zone"] = {"I": [[10, 100, 2]]}
    assert dif.diferente_deschidere(a, c) == ["etrierii pe zone"]
    c.intrari["armare"]["st"] = "nu e armare"
    assert any(s.startswith("armare reazem st 4Ø20 → ") for s in dif.diferente_deschidere(a, c))


def test_diferente_proiect_potrivire_si_inlocuire(proiect):
    pr = Proiect.incarca(proiect)
    for g in pr.grinzi:
        g.sursa, g.lant_id = "etabs", g.titlu
    nou = deepcopy(pr)
    # aceeași grindă cu alt id (import cu înlocuire): se potrivește după lanț + etaj
    nou.grinzi[1].id = "altid"
    nou.grinzi[1].materiale["beton"] = "C35/45"
    # G1 înlocuită de un lanț G1+G9
    g = deepcopy(nou.grinzi[0])
    g.id, g.titlu, g.lant_id = "lant", "G1 + G9", "G1+G9"
    nou.grinzi[0] = g
    nou.combinatie_seismica = "ENVE"
    nou.antet = {"lucrare": "x"}
    d = dif.diferente_proiect(pr, nou)
    assert d["inlocuite"] == [{"grinda": "G1 + G9@P", "id": "lant", "deschideri": 2, "inlocuieste": ["G1@P"],
                               "se_pierde": [d["inlocuite"][0]["se_pierde"][0]]}]
    assert d["inlocuite"][0]["se_pierde"][0].startswith("G1 / P (D1: 4Ø20 / 3Ø20 / 4Ø20")
    assert [(m["grinda"], m["schimbari"]) for m in d["modificate"]] == [("G2@P", ["materiale: beton C30/37 → C35/45"])]
    assert d["proiect"] == ["combinația pentru M:  → ENVE", "datele raportului schimbate"]
    t = dif.text_diferente(d)
    assert "⇄ G1 + G9@P (2 desch.) înlocuiește G1@P\n    se pierde: G1 / P" in t
    assert "proiect: combinația pentru M:  → ENVE" in t and "~ G2@P\n    materiale: beton C30/37 → C35/45" in t
    assert dif.numar_schimbari(d) == 4
    # alt etaj: nu înlocuiește
    g.etaj = "E1"
    d = dif.diferente_proiect(pr, nou)
    assert not d["inlocuite"] and [x["grinda"] for x in d["sterse"]] == ["G1@P"]
    g.etaj = "P"
    # fără bare comune: adăugată + ștearsă
    g.lant_id = "X1"
    d = dif.diferente_proiect(pr, nou)
    assert [x["grinda"] for x in d["adaugate"]] == ["G1 + G9@P"] and [x["grinda"] for x in d["sterse"]] == ["G1@P"]
    assert dif.text_diferente(dif.diferente_proiect(pr, deepcopy(pr))) == "nicio schimbare"
    d = dif.diferente_proiect(None, pr)
    assert not d["exista"] and len(d["adaugate"]) == 2 and dif.text_diferente(d).startswith("fișier nou\n+ adăugată")


def test_diferente_grinda_campuri(proiect):
    pr = Proiect.incarca(proiect)
    a = pr.grinzi[0]
    b = deepcopy(a)
    b.titlu, b.armare_continua, b.avertizari = "G1b", False, ["x"]
    b.deschideri.pop()
    assert dif.diferente_grinda(a, b) == ["titlul: G1 → G1b", "armătura continuă pe reazeme: da → nu",
                                          "avertizările lanțului schimbate", "numărul deschiderilor: 2 → 1"]
    assert dif._f(None) == "—" and dif._f(2.0) == "2" and dif._f(0.126) == "0.13" and dif._f(1234.5) == "1234.5"


def test_recalcularea_nu_schimba_proiectele(proiect):
    pr = Proiect.incarca(proiect)
    nou = deepcopy(pr)
    nou.grinzi[0].deschideri[0].intrari["b"] = 200
    inainte = (deepcopy(pr.grinzi[0].deschideri[0].rezultat), deepcopy(nou.grinzi[0].deschideri[0].rezultat))
    vazute = []
    d = dif.diferente_proiect(pr, nou, lambda p, g: (vazute.append(g.titlu), modul._recalculeaza_pentru_diferente(p, g)))
    assert vazute == ["G1", "G1"]  # doar grinda schimbată, în ambele proiecte
    assert (pr.grinzi[0].deschideri[0].rezultat, nou.grinzi[0].deschideri[0].rezultat) == inainte
    assert d["modificate"][0]["schimbari"][0].startswith("D1 D1: b 300 → 200")


# ------------------------------------------------------------ interfață


@pytest.fixture
def fereastra(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from beam_calculator.gui.fereastra import FereastraPrincipala
    from beam_calculator.gui.tema import tema
    QApplication.instance() or QApplication([])
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    f.intreaba_la_inchidere = False
    yield f
    f.close()
    tema().aplica("deschisa")


def _armare(pr):
    return [(g.id, [deepcopy(d.intrari) for d in g.deschideri]) for g in pr.grinzi]


def test_gui_propune_tot_cu_previzualizare(proiect, fereastra, capsys):
    f = fereastra
    assert f.deschide_proiect(proiect)
    tab = f.arata_grinda(f.proiect.grinzi[0].id)
    inainte = _armare(f.proiect)
    f.previzualizare_automata = False  # „Închide”: nimic nu se aplică
    assert f.propune_si_calculeaza_tot() is None
    assert _armare(f.proiect) == inainte and not f.modificat
    assert "nu s-a aplicat nimic" in f.statusBar().currentMessage()
    _, cli = rulez(capsys, "armeaza", proiect, "--de-la-zero", "--simulare")
    gui = f.ultima_previzualizare
    assert [m["schimbari"] for m in gui["modificate"]] == [m["schimbari"] for m in cli["simulare"][0]["modificate"]]
    f.previzualizare_automata = True  # „Aplică”
    stari = f.propune_si_calculeaza_tot()
    assert stari and f.modificat and _armare(f.proiect) != inainte
    assert tab.g is f.proiect.grinzi[0]  # tabul păstrează obiectul grinzii, cu datele noi
    assert tab.g.deschideri[0].intrari == f.proiect.grinzi[0].deschideri[0].intrari


def test_gui_previzualizare_dialog(proiect, fereastra, monkeypatch):
    from beam_calculator.gui.dialog_text import DialogText
    f = fereastra
    assert f.deschide_proiect(proiect)
    candidat = deepcopy(f.proiect)
    candidat.grinzi[1].deschideri[0].intrari["h"] = 600
    vazut = {}

    def exec_(self):
        vazut["text"] = self.text.toPlainText()
        vazut["butoane"] = [b.text() for b in self.butoane.values()]
        self.actiune = vazut.get("raspuns")
        return 1

    monkeypatch.setattr(DialogText, "exec", exec_)
    assert f.previzualizeaza("T", candidat, "Aplică", "intro") is False  # „Închide”
    assert vazut["text"].startswith("intro\n\nCe se schimbă:\n~ G2@P\n    D1 D1: h 550 → 600")
    assert vazut["butoane"] == ["Aplică"]
    vazut["raspuns"] = "aplica"
    assert f.previzualizeaza("T", candidat) is True


def test_gui_inlocuirea_din_etabs_si_importul(proiect, fereastra, tmp_path):
    f = fereastra
    assert f.deschide_proiect(proiect)
    vechi = f.proiect.grinzi[0]
    vechi.lant_id = "G1"
    g = deepcopy(vechi)
    g.id, g.titlu, g.lant_id = "lant", "G1 + G9", "G1+G9"
    f.previzualizare_automata = False
    assert f._previzualizeaza_inlocuirea(g, [vechi]) is False
    assert f.ultima_previzualizare["inlocuite"][0]["inlocuieste"] == ["G1@P"]
    assert f.proiect.grinzi[0] is vechi  # proiectul nu s-a schimbat
    # importul din alt proiect, cu înlocuire: previzualizare; „Închide” → nimic
    sursa = deepcopy(Proiect.incarca(proiect))
    sursa.grinzi[1].deschideri[0].intrari["h"] = 700
    cale = tmp_path / "sursa.grinzi"
    sursa.salveaza(cale, copie=False)
    h = f.proiect.grinzi[1].deschideri[0].intrari["h"]
    assert f.importa_grinzi(cale, [sursa.grinzi[1].id], "inlocuieste") == []
    assert f.proiect.grinzi[1].deschideri[0].intrari["h"] == h
    assert "h 550 → 700" in f.ultima_previzualizare["modificate"][0]["schimbari"][0]
    f.previzualizare_automata = True
    assert len(f.importa_grinzi(cale, [sursa.grinzi[1].id], "inlocuieste")) == 1
    assert next(x for x in f.proiect.grinzi if x.titlu == "G2").deschideri[0].intrari["h"] == 700
    # fără înlocuire (doar grinzi noi): fără previzualizare
    f.ultima_previzualizare = None
    f.previzualizare_automata = False
    assert len(f.importa_grinzi(cale, [sursa.grinzi[1].id], "redenumeste")) == 1
    assert f.ultima_previzualizare is None


def test_gui_pachete_cu_inlocuire(fereastra):
    f = fereastra

    class Model:
        @staticmethod
        def titlu(c):
            return c.titlu

    class Lant:
        def __init__(self, titlu):
            self.titlu, self.story = titlu, "P"

    from beam_calculator.proiect import GrindaProiect
    f.model_lanturi = Model()
    v = GrindaProiect(titlu="B1", etaj="P")
    lista = [(Lant("B1 + B2"), [v])]
    f.previzualizare_automata = True
    assert f._previzualizeaza_pachetele(lista) == "inlocuieste"
    f.previzualizare_automata = False
    assert f._previzualizeaza_pachetele(lista) == "sari"
    assert f.ultima_previzualizare == {"inlocuite": [("B1 + B2@P", ["B1"])]}
