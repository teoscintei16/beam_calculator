"""Intrările modulelor „chestionar” și „mcp” din interfața nouă."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.operatii import chestionar, mcp
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    for m in ("chestionar", "mcp"):
        s.setari.seteaza_modul(m, True)
    return s


@pytest.fixture
def pornite(monkeypatch):
    out = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: out.append((a, k)))
    monkeypatch.setattr(chestionar.importlib.util, "find_spec", lambda m: object())
    return out


@pytest.mark.parametrize("continua", [False, True])
def test_chestionarul_porneste_separat(s, pornite, continua):
    registru.apeleaza(s, "chestionar.porneste", {"continua": continua})
    (comanda,), optiuni = pornite[0]
    assert comanda[:3] == [sys.executable, "-m", "beam_calculator.chestionar"]
    assert comanda[3:] == (["--mod", "continua"] if continua else [])
    assert (optiuni["cwd"] / "beam_calculator" / "chestionar" / "__main__.py").exists()
    assert optiuni["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_chestionarul_fara_dependente_spune_ce_sa_instalezi(s, pornite, monkeypatch):
    monkeypatch.setattr(chestionar.importlib.util, "find_spec", lambda m: None if m == "PySide6" else object())
    with pytest.raises(EroareAplicatie) as e:
        registru.apeleaza(s, "chestionar.porneste", {})
    assert e.value.cod == "dependente" and "PySide6" in e.value.mesaj and "[chestionar]" in e.value.mesaj
    assert not pornite


def test_configurarea_mcp_are_caile_reale(s):
    r = registru.apeleaza(s, "mcp.configurare", {})
    server = json.loads(r["claude_desktop"])["mcpServers"]["grinzi"]
    assert (mcp.RADACINA / "beam_calculator" / "server_mcp.py").exists()
    assert server["env"]["PYTHONPATH"] == str(mcp.RADACINA) and server["args"][-1] == "beam_calculator.server_mcp"
    assert str(mcp.RADACINA) in r["claude_code"] and server["command"] in r["claude_code"]


def test_modulele_oprite_refuza(s, pornite):
    for m, op in (("chestionar", "chestionar.porneste"), ("mcp", "mcp.configurare")):
        s.setari.seteaza_modul(m, False)
        with pytest.raises(EroareAplicatie) as e:
            registru.apeleaza(s, op, {})
        assert e.value.cod == "modul_oprit"
    assert not pornite
