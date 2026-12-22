"""Serverul MCP: uneltele sunt exact comenzile CLI (generate din parser), cu aceleași argumente și același rezultat;
protocolul cap-coadă cu clientul MCP oficial (subproces stdio)."""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import pytest

from beam_calculator import cli
from beam_calculator import mcp_unelte as mu
from beam_calculator.cli import main

RADACINA = Path(__file__).resolve().parents[1]


def cli_json(capsys, *args) -> tuple[int, dict]:
    cod = main([*map(str, args), "--json"])
    return cod, json.loads(capsys.readouterr().out)


@pytest.fixture
def proiect(tmp_path, capsys):
    p = tmp_path / "t.grinzi"
    assert main(["proiect", "nou", str(p)]) == 0
    assert main(["grinda", "nou", str(p), "--titlu", "G1", "--etaj", "P", "--deschideri", "2", "--L", "6"]) == 0
    assert main(["grinda", "seteaza", str(p), "G1@P", "dc=DCM", "b=300", "h=550", "I.V_G=80", "J.V_G=-80",
                 "I.M_min=-80", "camp.M_max=90", "J.M_min=-120"]) == 0
    capsys.readouterr()
    return p


# ------------------------------------------------------------ uneltele = comenzile CLI


def test_o_unealta_pentru_fiecare_comanda():
    comenzi = [c for c, _ in mu._comenzi(cli.parser())]
    u = mu.unelte()
    assert [x.comanda for x in u] == comenzi and len(u) == len(set(x.nume for x in u)) >= 34
    assert all(re.fullmatch(r"[a-z0-9_]{1,64}", x.nume) for x in u)
    dupa_nume = {x.nume: x for x in u}
    assert dupa_nume["proiect_info"].comanda == ("proiect", "info") and dupa_nume["calcul"].comanda == ("calcul",)
    # documentația le enumeră pe toate
    doc = (RADACINA / "docs" / "mcp.md").read_text(encoding="utf-8")
    assert [n for n in dupa_nume if f"| `{n}` |" not in doc] == []


def test_schema_si_adnotari():
    jsonschema = pytest.importorskip("jsonschema")
    u = {x.nume: x for x in mu.unelte()}
    for x in u.values():
        jsonschema.Draft7Validator.check_schema(x.schema)
        assert x.schema["additionalProperties"] is False and "json" not in x.schema["properties"]
        assert ("simulare" in x.schema["properties"]) == x.simulabila == (
            x.parser.get_default("functie").__name__ in cli.SIMULABILE)
        a = x.adnotari
        assert a["destructiveHint"] == (not a["readOnlyHint"]) and a["idempotentHint"] == a["readOnlyHint"]
        assert a["openWorldHint"] == (x.comanda[0] == "etabs")
        assert ("Doar citește" in x.descriere) == a["readOnlyHint"]
        assert x.ca_dict()["inputSchema"] is x.schema and x.ca_dict()["title"] == " ".join(x.comanda)
    citesc = sorted(n for n, x in u.items() if x.adnotari["readOnlyHint"])
    assert citesc == ["etabs_grinda", "etabs_lanturi", "etabs_model", "grinda_arata", "manual_arata",
                      "proiect_avertizari", "proiect_info", "reguli_arata"]
    p = u["proiect_avertizari"].schema
    assert p["required"] == ["fisier"] and p["properties"]["grinda"]["type"] == "array"
    assert p["properties"]["etaj"] == {"type": "array", "items": {"type": "string"}, "minItems": 1,
                                       "description": "doar grinzile de pe aceste etaje (CLI: --etaj)"}
    assert u["raport"].schema["required"] == ["fisier", "iesire"]  # -o obligatoriu
    s = u["schita"].schema["properties"]
    assert s["format"]["enum"] == ["png", "svg", "pdf"] and s["latime"]["type"] == "integer"
    assert u["grinda_nou"].schema["properties"]["L"]["type"] == "number"
    assert u["vertical"].schema["properties"]["cascada"]["type"] == "boolean"
    assert "default" not in u["vertical"].schema["properties"]["cascada"]  # trei stări
    assert "false: --fara-cascada" in u["vertical"].schema["properties"]["cascada"]["description"]
    assert u["propune"].schema["properties"]["aplica"]["anyOf"] == [{"type": "boolean"}, {"type": "integer"}]
    assert u["manual_transfer"].schema["properties"]["spre"]["items"]["minItems"] == 2
    assert "Cel mult unul dintre: pid, xml." in u["etabs_model"].descriere
    assert "ETABS deschis" in u["etabs_model"].descriere and "simulare=true" in u["armeaza"].descriere
    assert "Scrie fișierul de ieșire" in u["raport"].descriere


def test_argv_pentru():
    u = mu.unealta
    assert mu.argv_pentru(u("proiect_avertizari"), {"fisier": "p", "grinda": ["G1", "G2"], "etaj": ["P", "E1"],
                                                    "gravitate": "atentie"}) == [
        "proiect", "avertizari", "p", "G1", "G2", "--etaj", "P", "E1", "--gravitate=atentie"]
    assert mu.argv_pentru(u("proiect_avertizari"), {"fisier": "p", "etaj": "E11"}) == [
        "proiect", "avertizari", "p", "--etaj", "E11"]  # o valoare devine listă
    assert mu.argv_pentru(u("calcul"), {"fisier": "p", "salveaza": True, "fara_redistribuiri": False}) == [
        "calcul", "p", "--salveaza"]
    assert mu.argv_pentru(u("grinda_nou"), {"fisier": "p", "titlu": "-G", "L": 6.0, "deschideri": 2}) == [
        "grinda", "nou", "p", "--titlu=-G", "--deschideri=2", "--L=6"]
    v = u("vertical")
    assert mu.argv_pentru(v, {"fisier": "p", "grinda": "1", "cascada": True})[-1] == "--cascada"
    assert mu.argv_pentru(v, {"fisier": "p", "grinda": "1", "cascada": False})[-1] == "--fara-cascada"
    assert mu.argv_pentru(v, {"fisier": "p", "grinda": "1"}) == ["vertical", "p", "1"]
    assert mu.argv_pentru(u("propune"), {"fisier": "p", "aplica": True}) == ["propune", "p", "--aplica"]
    assert mu.argv_pentru(u("propune"), {"fisier": "p", "aplica": 2}) == ["propune", "p", "--aplica=2"]
    assert mu.argv_pentru(u("propune"), {"fisier": "p", "aplica": False}) == ["propune", "p"]
    assert mu.argv_pentru(u("manual_transfer"), {"fisier": "p", "grinda": "1", "spre": [["B7@E6", "D1:st"]]}) == [
        "manual", "transfer", "p", "1", "--spre", "B7@E6", "D1:st"]
    for argumente, mesaj in (({"fisier": "p", "x": 1}, "argumente necunoscute pentru proiect_info: x"),
                             ({}, "lipsesc argumentele: fisier"), ({"fisier": ["a", "b"]}, "o singură valoare")):
        with pytest.raises(ValueError, match=mesaj):
            mu.argv_pentru(u("proiect_info"), argumente)
    with pytest.raises(ValueError, match="true sau false"):
        mu.argv_pentru(u("calcul"), {"fisier": "p", "salveaza": "da"})
    with pytest.raises(ValueError, match="booleană"):
        mu.argv_pentru(u("grinda_nou"), {"fisier": "p", "titlu": True})
    with pytest.raises(ValueError, match="necunoscută: x"):
        mu.unealta("x")


def test_rezultatul_e_al_cli(proiect, capsys):
    """Fiecare unealtă dă exact JSON-ul și codul comenzii CLI."""
    for nume, argumente, argv in (
            ("proiect_info", {"fisier": str(proiect)}, ["proiect", "info", proiect]),
            ("proiect_avertizari", {"fisier": str(proiect), "gravitate": "blocant"},
             ["proiect", "avertizari", proiect, "--gravitate", "blocant"]),
            ("grinda_arata", {"fisier": str(proiect), "grinda": "G1@P", "deschidere": 2},
             ["grinda", "arata", proiect, "G1@P", "--deschidere", "2"]),
            ("calcul", {"fisier": str(proiect)}, ["calcul", proiect]),
            ("reguli_arata", {"grup": "etrieri"}, ["reguli", "arata", "--grup", "etrieri"])):
        rezultat, cod = mu.apeleaza(nume, argumente)
        assert (rezultat, cod) == tuple(reversed(cli_json(capsys, *argv))), nume


def test_scrierea_si_simularea(proiect, capsys):
    inainte = proiect.read_bytes()
    rezultat, cod = mu.apeleaza("grinda_seteaza", {"fisier": str(proiect), "grinda": "G1@P", "valori": ["b=350"],
                                                   "deschidere": "2", "simulare": True})
    assert cod == 0 and proiect.read_bytes() == inainte
    assert rezultat["simulare"][0]["modificate"][0]["schimbari"][0].startswith("D2 D2: b 300 → 350")
    rezultat, cod = mu.apeleaza("grinda_seteaza", {"fisier": str(proiect), "grinda": "G1@P", "valori": ["b=350"]})
    assert cod == 0 and "simulare" not in rezultat and proiect.read_bytes() != inainte
    _, d = cli_json(capsys, "grinda", "arata", proiect, "G1@P")
    assert [x["b"] for x in d["deschideri"]] == [350, 350]


def test_erorile(proiect, capsys):
    assert mu.apeleaza("proiect_info", {"fisier": "nu_exista.grinzi"}) == (
        {"eroare": "Nu există fișierul nu_exista.grinzi"}, 1)
    assert mu.apeleaza("proiect_info", {}) == ({"eroare": "lipsesc argumentele: fisier"}, 1)
    assert mu.apeleaza("x", {}) == ({"eroare": "unealtă necunoscută: x"}, 1)
    rezultat, cod = mu.apeleaza("proiect_avertizari", {"fisier": str(proiect), "gravitate": "grav"})
    assert cod == 1 and "gravitate: blocant / atentie / info" in rezultat["eroare"]
    rezultat, cod = mu.apeleaza("grinda_seteaza", {"fisier": str(proiect), "grinda": "G1@P", "valori": ["zzz=1"]})
    assert cod == 1 and rezultat["eroare"]
    assert capsys.readouterr().out == ""  # nimic pe stdout-ul real (canalul protocolului)


def test_iesirea_ciudata_a_comenzii(monkeypatch):
    """Comanda care iese direct (SystemExit), scrie text sau o listă: rezultatul rămâne un obiect JSON."""
    def iese(argv):
        raise SystemExit(3)
    monkeypatch.setattr(cli, "main", iese)
    assert mu.apeleaza("proiect_info", {"fisier": "p"}) == ({}, 3)

    def text(argv):
        print("nu e json")
        return 0
    monkeypatch.setattr(cli, "main", text)
    assert mu.apeleaza("proiect_info", {"fisier": "p"}) == ({"text": "nu e json"}, 0)

    def lista(argv):
        print("[1, 2]")
        return 0
    monkeypatch.setattr(cli, "main", lista)
    assert mu.apeleaza("proiect_info", {"fisier": "p"}) == ({"rezultat": [1, 2]}, 0)

    def eroare(argv):
        print("pe stderr", file=sys.stderr)
        return 1
    monkeypatch.setattr(cli, "main", eroare)
    assert mu.apeleaza("proiect_info", {"fisier": "p"}) == ({"eroare": "pe stderr"}, 1)


# ------------------------------------------------------------ protocolul (subproces, clientul MCP oficial)


def test_protocol_cap_coada(proiect, tmp_path):
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def apeluri(s):
        init = await s.initialize()
        unelte = (await s.list_tools()).tools
        await s.send_ping()
        info = await s.call_tool("proiect_info", {"fisier": str(proiect)})
        sim = await s.call_tool("grinda_seteaza", {"fisier": str(proiect), "grinda": "G1@P", "valori": ["h=600"],
                                                   "simulare": True})
        gresit = await s.call_tool("proiect_info", {"fisier": str(proiect), "x": 1})
        lipsa = await s.call_tool("proiect_info", {"fisier": "nu_exista.grinzi"})
        return init, unelte, info, sim, gresit, lipsa

    async def sesiune():
        p = StdioServerParameters(command=sys.executable, args=["-X", "utf8", "-m", "beam_calculator.server_mcp"],
                                  cwd=str(RADACINA), env={**os.environ, "PYTHONPATH": str(RADACINA)})
        with open(tmp_path / "server.err", "w", encoding="utf-8") as jurnal:  # stderr-ul serverului
            async with stdio_client(p, errlog=jurnal) as (r, w), ClientSession(r, w) as s:
                return await apeluri(s)

    inainte = proiect.read_bytes()
    init, unelte, info, sim, gresit, lipsa = asyncio.run(sesiune())
    assert init.serverInfo.name == "grinzi" and "simulare=true" in init.instructions
    assert [t.name for t in unelte] == [u.nume for u in mu.unelte()]
    t = next(t for t in unelte if t.name == "proiect_info")
    assert t.annotations.readOnlyHint is True and t.title == "proiect info"
    assert t.inputSchema == mu.unealta("proiect_info").schema
    assert not info.isError and info.structuredContent["cod_iesire"] == 0
    assert info.structuredContent["grinzi"][0]["titlu"] == "G1"
    assert json.loads(info.content[0].text) == info.structuredContent
    assert not sim.isError and sim.structuredContent["simulare"][0]["modificate"][0]["grinda"] == "G1@P"
    assert proiect.read_bytes() == inainte
    assert gresit.isError and "x" in gresit.content[0].text
    assert lipsa.isError and lipsa.structuredContent == {"cod_iesire": 1,
                                                         "eroare": "Nu există fișierul nu_exista.grinzi"}


def test_serverul_in_proces(proiect, monkeypatch):
    """`ruleaza` (serverul pe stdio) cu fluxuri în memorie în locul stdin / stdout: același server, în proces."""
    pytest.importorskip("mcp")
    import anyio
    from contextlib import asynccontextmanager

    import mcp.server.stdio
    from mcp import ClientSession
    from mcp.shared.memory import create_client_server_memory_streams

    from beam_calculator import server_mcp

    async def test():
        async with create_client_server_memory_streams() as (client, server):
            @asynccontextmanager
            async def stdio_fals():
                yield server
            monkeypatch.setattr(mcp.server.stdio, "stdio_server", stdio_fals)
            async with anyio.create_task_group() as tg:
                tg.start_soon(server_mcp.ruleaza)
                async with ClientSession(*client) as s:
                    init = await s.initialize()
                    unelte = (await s.list_tools()).tools
                    rez = await s.call_tool("proiect_avertizari", {"fisier": str(proiect)})
                tg.cancel_scope.cancel()
        return init, unelte, rez

    init, unelte, rez = anyio.run(test)
    assert init.serverInfo.name == server_mcp.NUME and init.instructions == server_mcp.INSTRUCTIUNI
    assert len(unelte) == len(mu.unelte())
    assert not rez.isError and rez.structuredContent == {"cod_iesire": mu.apeleaza(
        "proiect_avertizari", {"fisier": str(proiect)})[1], **mu.apeleaza("proiect_avertizari",
                                                                          {"fisier": str(proiect)})[0]}


def test_fara_pachetul_mcp(monkeypatch, capsys):
    from beam_calculator import server_mcp
    monkeypatch.setitem(sys.modules, "mcp", None)  # import mcp → ImportError
    assert server_mcp.main() == 1
    assert 'pip install "mcp<2"' in capsys.readouterr().err
