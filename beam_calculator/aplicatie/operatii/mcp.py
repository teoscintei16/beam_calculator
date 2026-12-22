"""Asistentul AI (MCP): configurarea clientului, cu căile reale ale acestui calculator (vezi docs/mcp.md)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TypedDict

from ..registru import operatie
from ..sesiune import Sesiune

RADACINA = Path(__file__).resolve().parents[3]
ARGUMENTE = ["-X", "utf8", "-m", "beam_calculator.server_mcp"]


class ConfigurareMcp(TypedDict):
    claude_code: str
    claude_desktop: str
    sdk_instalat: bool


def _python() -> str:
    """Interpretorul programului, în varianta cu consolă: serverul vorbește prin stdin / stdout."""
    p = Path(sys.executable)
    return str(p.with_name("python.exe") if p.name.lower() == "pythonw.exe" else p)


@operatie("mcp.configurare", modul="mcp")
def configurare(s: Sesiune) -> ConfigurareMcp:
    """Comanda pentru Claude Code și blocul pentru Claude Desktop."""
    python = _python()
    server = {"command": python, "args": ARGUMENTE, "env": {"PYTHONPATH": str(RADACINA)}}
    return ConfigurareMcp(
        claude_code=f'claude mcp add grinzi -e PYTHONPATH="{RADACINA}" -- "{python}" {" ".join(ARGUMENTE)}',
        claude_desktop=json.dumps({"mcpServers": {"grinzi": server}}, ensure_ascii=False, indent=2),
        sdk_instalat=importlib.util.find_spec("mcp") is not None)
