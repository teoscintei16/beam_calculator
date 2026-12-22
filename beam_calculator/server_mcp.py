"""Serverul MCP al programului (stdio): uneltele sunt comenzile CLI (`mcp_unelte`), cu aceleași argumente și
același rezultat JSON. Pornire:

    python -X utf8 -m beam_calculator.server_mcp

Configurarea în Claude (Code / Desktop) e în docs/mcp.md. Are nevoie de pachetul `mcp` (pip install "mcp<2").
"""

from __future__ import annotations

import json
import sys

from . import mcp_unelte

NUME = "grinzi"

INSTRUCTIUNI = """\
Calculul grinzilor din beton armat în gruparea seismică (P 100-1/2013, SR EN 1992-1-1), pe fișiere de proiect
*.grinzi. Uneltele sunt comenzile CLI ale programului (`python -m beam_calculator … --json`), cu aceleași argumente
și același rezultat JSON; `cod_iesire`: 0 OK, 1 eroare (mesajul în `eroare`), 2 verificări neîndeplinite sau
avertizări blocante.

Flux recomandat:
1. proiect_info – grinzile proiectului și verdictul lor (NU TRECE / OK cu atenționări / OK).
2. proiect_avertizari – avertizările pe gravitate (blocant, atentie, info), aceeași listă ca panoul din interfață.
3. Înainte de orice unealtă care scrie proiectul (cele cu argumentul `simulare`), apeleaz-o întâi cu
   simulare=true și arată utilizatorului ce s-ar schimba (cheia `simulare`); scrie doar după acordul lui.
4. grinda_arata / calcul – datele și verificările unei grinzi; armeaza / propune – armarea propusă.

Selecția grinzii (argumentul `grinda`): numărul din proiect_info, id-ul, titlul sau „titlu@etaj”.
Uneltele etabs_* au nevoie de ETABS deschis pe același calculator.
"""


def _rezultat(nume: str, argumente: dict | None):
    rezultat, cod = mcp_unelte.apeleaza(nume, argumente)
    return {"cod_iesire": cod, **rezultat}, cod == 1


def server():
    """Serverul MCP (SDK-ul oficial, nivelul de jos): lista de unelte și apelul lor."""
    import anyio
    import mcp.types as types
    from mcp.server.lowlevel import Server

    srv = Server(NUME, instructions=INSTRUCTIUNI)
    lista = mcp_unelte.unelte()

    @srv.list_tools()
    async def _lista() -> list[types.Tool]:
        return [types.Tool(name=u.nume, title=" ".join(u.comanda), description=u.descriere, inputSchema=u.schema,
                           annotations=types.ToolAnnotations(**u.adnotari)) for u in lista]

    @srv.call_tool()
    async def _apel(nume: str, argumente: dict) -> types.CallToolResult:
        # comanda rulează într-un fir separat: serverul răspunde între timp (ping, anulare)
        rezultat, eroare = await anyio.to_thread.run_sync(_rezultat, nume, argumente)
        text = json.dumps(rezultat, ensure_ascii=False, indent=1, default=str)
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)],
                                    structuredContent=rezultat, isError=eroare)

    return srv


async def ruleaza() -> None:
    from mcp.server.stdio import stdio_server
    srv = server()
    async with stdio_server() as (citire, scriere):
        await srv.run(citire, scriere, srv.create_initialization_options())


def main() -> int:
    try:
        import anyio
        import mcp  # noqa: F401
    except ImportError:
        print('Serverul MCP are nevoie de pachetul „mcp”: pip install "mcp<2"', file=sys.stderr)
        return 1
    anyio.run(ruleaza)
    return 0


if __name__ == "__main__":
    sys.exit(main())
