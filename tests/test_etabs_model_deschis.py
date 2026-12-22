"""Combinațiile lipsă, amprenta modelului și instanțele ETABS."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from beam_calculator.etabs import conexiune, instante as inst
from beam_calculator.etabs.amprenta import amprenta
from beam_calculator.etabs.citire import analizat
from beam_calculator.etabs.combinatii import cuprinse, seismice_lipsa
from tests import etabs_model
from tests.etabs_model import COMBINATIE, SapComplet
from tests.etabs_simulat import SapSimulat


def test_combinatiile_lipsa_se_cauta_recursiv_si_pe_lista():
    sap = SapComplet()
    assert cuprinse(sap, "ENVE") == {"ENVE", "SUB", "S1", "S2"}
    assert seismice_lipsa(sap, "ENVE") == ["S3"]
    assert seismice_lipsa(sap, "S1") == ["S2", "S3"]
    assert seismice_lipsa(sap, "ENVE; S3") == []
    assert seismice_lipsa(sap, "S1", ["S1", "GS"]) == ["GS"]  # lista deja citită


def test_o_componenta_cu_alt_factor_nu_acopera(monkeypatch):
    monkeypatch.setitem(etabs_model.COMPONENTE, "ENVE", [(COMBINATIE, "S1", 0.9), (COMBINATIE, "S2", 1.0)])
    assert seismice_lipsa(SapComplet(), "ENVE") == ["S1", "S3"]


def test_analizat():
    assert analizat(SapComplet()) and not analizat(SapComplet(blocat=False))
    assert not analizat(SapSimulat())  # versiune fără apel


def test_amprenta_se_schimba_cu_modelul(tmp_path):
    fisier = tmp_path / "m.EDB"
    fisier.write_bytes(b"1")

    def model(**k):
        sap = SapComplet(**k)
        sap.GetModelFilename = lambda *_: str(fisier)
        sap.bare = [1, ["125"], ["G40x65"]]
        sap.FrameObj.GetAllFrames = lambda: [*sap.bare, 0]
        sap.FrameObj.Count = lambda: 1
        return sap

    sap = model()
    a = amprenta(sap)
    assert a == amprenta(model()) and sap.unitati == 3
    assert amprenta(model(blocat=False)) != a
    sap.bare = [1, ["125"], ["G30x50"]]  # altă secțiune, fără salvare
    assert amprenta(sap) != a
    sap = model()
    sap.m.combinatii = {**sap.m.combinatii, "NOUA": 0}
    assert amprenta(sap) != a
    fisier.write_bytes(b"12")
    assert amprenta(model()) != a


# ---------------------------------------------------------------- instanțe


@pytest.mark.parametrize(("titlu", "fisier"), [
    ("ETABS Ultimate C 22.0.0 - bloc A coef dinamic  ", "bloc A coef dinamic"),
    ("ETABS Ultimate 22.1.0 - Turn - varianta 2.EDB", "Turn - varianta 2.EDB"),
    (r"ETABS 21 - C:\modele\a.EDB", "a.EDB"), ("ETABS Ultimate 22.1.0 - (Untitled)", ""), ("ETABS Ultimate", ""), ("", ""),
])
def test_fisierul_din_titlu(titlu, fisier):
    assert inst.fisier_din_titlu(titlu) == fisier


def test_instantele_se_compun_din_procese_si_ferestre(monkeypatch):
    monkeypatch.setattr(inst, "procese", lambda exe: [7, 9])
    monkeypatch.setattr(inst, "_titluri", lambda pids: {7: ["Sprijin", "ETABS 22 - a"], 9: []})
    monkeypatch.setattr(inst, "_cale_executabil", lambda pid: "etabs.exe" if pid == 7 else "")
    monkeypatch.setattr(inst, "versiune_fisier", lambda cale: "22.0.0.1")
    assert inst.instante() == [inst.Instanta(7, "22.0.0.1", "ETABS 22 - a", "a"), inst.Instanta(9)]


@pytest.mark.skipif(sys.platform != "win32", reason="Win32")
def test_win32_pe_procesul_testului():
    import os
    assert os.getpid() in inst.procese(os.path.basename(inst._cale_executabil(os.getpid())))
    assert inst.versiune_fisier(os.path.join(os.environ["WINDIR"], "System32", "kernel32.dll")).count(".") == 3
    assert inst.versiune_fisier(r"C:\nu\exista.exe") == ""
    assert inst.procese("nu-exista.exe") == []


def test_atasarea_pe_pid_cere_interfata_helperului(monkeypatch):
    client = pytest.importorskip("comtypes.client")
    cerute = []
    helper = SimpleNamespace(GetObjectProcess=lambda prog, pid: SimpleNamespace(SapModel=pid) if pid == 5 else None)
    brut = SimpleNamespace(QueryInterface=lambda i: cerute.append(i) or helper)
    monkeypatch.setitem(sys.modules, "comtypes.gen.ETABSv1", SimpleNamespace(cHelper="cHelper"))
    monkeypatch.setattr(client, "CreateObject", lambda *_: brut)
    assert conexiune.ataseaza(5) == 5 and cerute == ["cHelper"]
    with pytest.raises(conexiune.EtabsError, match="PID 6"):  # proces închis
        conexiune.ataseaza(6)
