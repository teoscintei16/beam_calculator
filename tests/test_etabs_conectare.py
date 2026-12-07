"""Contractul conexiunii COM, cu dubluri pentru căile de eroare verificabile fără ETABS."""

import sys
from types import ModuleType, SimpleNamespace

import pytest

from beam_calculator.etabs.conexiune import PROG_ID, EtabsError, ataseaza
from beam_calculator.etabs.furnizor import citeste_grinda

from .etabs_simulat import Model, SapSimulat
from .test_cli import rulez


@pytest.fixture
def client_com(monkeypatch):
    pachet = ModuleType("comtypes")
    pachet.__path__ = []
    pachet.COMError = type("COMError", (Exception,), {})
    pachet.client = ModuleType("comtypes.client")
    monkeypatch.setitem(sys.modules, "comtypes", pachet)
    monkeypatch.setitem(sys.modules, "comtypes.client", pachet.client)
    return pachet.client, pachet.COMError


def test_cli_comtypes_lipsa_are_eroare_json(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "comtypes", None)
    monkeypatch.setitem(sys.modules, "comtypes.client", None)
    cod, r = rulez(capsys, "etabs", "model")
    assert cod == 1 and "pip install .[etabs]" in r["eroare"]


@pytest.mark.parametrize("pid", [0, -17])
def test_pid_invalid_esueaza_inainte_de_com(pid, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "comtypes", None)
    cod, r = rulez(capsys, "etabs", "model", "--pid", pid)
    assert cod == 1 and "--pid trebuie să fie pozitiv" in r["eroare"]


def test_pid_selecteaza_instanta_ceruta(client_com):
    client, _ = client_com
    sap = object()
    apeluri = []

    def helper(prog_id):
        apeluri.append(prog_id)

        def model(nume, pid):
            apeluri.append((nume, pid))
            return SimpleNamespace(SapModel=sap)

        return SimpleNamespace(GetObjectProcess=model)

    client.CreateObject = helper
    assert ataseaza(417) is sap
    assert apeluri == ["ETABSv1.Helper", (PROG_ID, 417)]


def test_pid_pentru_proces_care_nu_expune_model(client_com, capsys):
    client, _ = client_com
    client.CreateObject = lambda _: SimpleNamespace(GetObjectProcess=lambda *_: None)
    cod, r = rulez(capsys, "etabs", "model", "--pid", 417)
    assert cod == 1 and "PID 417" in r["eroare"]


def test_eroare_com_cu_hresult_in_cli(client_com, capsys):
    client, eroare_com = client_com

    def indisponibil(_):
        raise eroare_com(-2147221021, "Operation unavailable", None)

    client.GetActiveObject = indisponibil
    cod, r = rulez(capsys, "etabs", "model")
    assert cod == 1 and "0x800401E3" in r["eroare"]


def test_model_cli_publica_etaje_si_infasuratori(monkeypatch, capsys):
    from beam_calculator import cli

    sap = SapSimulat()
    monkeypatch.setattr(cli, "_sap", lambda: sap)
    cod, r = rulez(capsys, "etabs", "model")
    assert cod == 0 and r["fisier"] == sap.GetModelFilename()
    assert r["etaje"] == ["Story3", "Story2", "Story1"]
    assert r["infasuratori"] == ["ENVE"]
    assert {d["nume"]: d["tip_etabs"] for d in r["detalii_combinatii"]} == sap.m.combinatii


def _simulare_lanturi(monkeypatch, model):
    from beam_calculator import cli
    from beam_calculator.etabs import lanturi

    sap = SapSimulat()

    def citire_model(sursa, tol):
        assert sursa is sap
        return lanturi.ModelLanturi(model.model, fisier=sap.GetModelFilename(), toleranta=tol)

    monkeypatch.setattr(cli, "_sap", lambda: sap)
    monkeypatch.setattr(lanturi, "citeste_model_lanturi", citire_model)


@pytest.mark.parametrize(("lungime", "deschideri"), [(0.99, [2]), (1.0, [1, 1])])
def test_cli_lanturi_aplica_pragul_strict(lungime, deschideri, monkeypatch, capsys):
    from .test_lanturi import perete_intre_grinzi

    model, _ = perete_intre_grinzi(lungime_perete=lungime)
    _simulare_lanturi(monkeypatch, model)
    cod, r = rulez(capsys, "etabs", "lanturi", "S1", "--toate", "--doar-stalpi-pereti", "--perete-max", 1)
    assert cod == 0
    assert [len(l["deschideri"]) for l in r["lanturi"]] == deschideri
    assert sorted(b for l in r["lanturi"] for b in l["etichete"] if b != "B47") == ["B28", "B48"]


def test_cli_schita_etajului_cu_selectie(tmp_path, monkeypatch, capsys):
    pytest.importorskip("PySide6")
    from .test_lanturi import trei_deschideri

    model, bare, _ = trei_deschideri()
    _simulare_lanturi(monkeypatch, model)
    iesire = tmp_path / "etaj.svg"
    etichete = [model.eticheta(b) for b in bare]
    cod, r = rulez(capsys, "etabs", "schita", "S1", "--lant", *etichete, "-o", iesire, "--latime", 900)
    assert cod == 0 and r["lanturi"] == 2
    svg = iesire.read_text(encoding="utf-8")
    assert "<svg" in svg and "<title>Etajul S1</title>" in svg


@pytest.mark.parametrize("suporta_optiunea", [True, False])
def test_frameforce_esuat_restaureaza_unitatile_si_selectia(suporta_optiunea):
    sap = SapSimulat(Model(multi_suportat=suporta_optiunea))

    def esueaza(*_):
        assert sap.unitati == 6 and sap.selectie_combo == {"ENVE": True}
        assert not sap.selectie_caz
        return 7

    sap.Results.FrameForce = esueaza
    with pytest.raises(EtabsError, match="FrameForce.*cod 7"):
        citeste_grinda(sap, "B12", "Story3")
    assert sap.unitati == 3 and sap.optiune_multi == 2
    assert sap.selectie_combo == {"ULS": True} and sap.selectie_caz == {"DEAD": True}
