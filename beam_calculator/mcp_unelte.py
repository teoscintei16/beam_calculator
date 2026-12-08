"""Uneltele serverului MCP, generate din parserul CLI: fiecare comandă (`proiect info`, `calcul`, `armeaza`,
`etabs importa` …) devine o unealtă cu aceleași argumente, iar apelul rulează exact codul CLI (`cli.main` cu
`--json`). O comandă nouă în CLI apare singură și în MCP. Fără dependența `mcp`: protocolul e în `server_mcp.py`.

    unelte() -> list[Unealta]                       # numele, descrierea, schema argumentelor, adnotările
    argv_pentru(unealta, argumente) -> list[str]    # argumentele CLI echivalente (ValueError dacă nu se potrivesc)
    apeleaza(nume, argumente) -> (dict, int)        # rezultatul JSON al comenzii și codul de ieșire
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import threading
from dataclasses import dataclass, field

from . import cli

# argumentele comune, puse de server (nu de client)
_ASCUNSE = {"help", "json"}
# unelte care vorbesc cu ETABS (instanța deschisă)
_GRUP_ETABS = "etabs"
_TIPURI = {int: "integer", float: "number"}
_blocare = threading.Lock()  # cli.main redirecționează stdout: un singur apel odată


@dataclass
class Unealta:
    nume: str  # ex. "proiect_info"
    comanda: tuple[str, ...]  # ex. ("proiect", "info")
    descriere: str
    schema: dict
    adnotari: dict
    simulabila: bool
    parser: argparse.ArgumentParser = field(repr=False)

    def ca_dict(self) -> dict:
        """Forma MCP (tools/list)."""
        return {"name": self.nume, "title": " ".join(self.comanda), "description": self.descriere,
                "inputSchema": self.schema, "annotations": self.adnotari}


def _comenzi(p: argparse.ArgumentParser, prefix: tuple[str, ...] = ()):
    """(comanda, parserul ei) pentru fiecare comandă finală a parserului, în ordinea din CLI."""
    for a in p._actions:
        if isinstance(a, argparse._SubParsersAction):
            for nume, x in a.choices.items():
                if x.get_default("functie") is not None:
                    yield (*prefix, nume), x
                else:
                    yield from _comenzi(x, (*prefix, nume))


def _argumente(x: argparse.ArgumentParser) -> list[argparse.Action]:
    return [a for a in x._actions if a.dest not in _ASCUNSE and not isinstance(a, argparse._SubParsersAction)]


def _ajutor(a: argparse.Action) -> str:
    text = a.help or ""
    if "%(" in text:
        try:
            text = text % {"default": a.default, "prog": "", "dest": a.dest}
        except (KeyError, TypeError, ValueError):
            pass
    return text


def _schema_argument(a: argparse.Action) -> dict:
    if isinstance(a, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
        s = {"type": "boolean"}
        if isinstance(a, argparse._StoreFalseAction):
            s["default"] = True
    elif isinstance(a, argparse._AppendAction):  # ex. --spre E5 1.2 --spre E6 0.8: o listă de grupuri
        grup = {"type": "array", "items": {"type": _TIPURI.get(a.type, "string")}}
        if isinstance(a.nargs, int):
            grup["minItems"] = grup["maxItems"] = a.nargs
        s = {"type": "array", "items": grup}
    elif a.option_strings and a.nargs == "?" and a.const is not None:  # ex. --aplica [K]
        s = {"anyOf": [{"type": "boolean"}, {"type": _TIPURI.get(a.type, "string")}]}
    else:
        baza: dict = {"type": _TIPURI.get(a.type, "string")}
        if a.choices is not None:
            baza["enum"] = [c for c in a.choices]
        if a.nargs in ("*", "+") or isinstance(a.nargs, int) and a.nargs > 1:
            s = {"type": "array", "items": baza}
            if a.nargs == "+":
                s["minItems"] = 1
            elif isinstance(a.nargs, int):
                s["minItems"] = s["maxItems"] = a.nargs
        else:
            s = baza
    descriere = _ajutor(a)
    optiuni = [o for o in a.option_strings if o.startswith("--")] or a.option_strings
    if optiuni:
        descriere = (descriere + " " if descriere else "") + f"(CLI: {optiuni[0]})"
    if descriere:
        s["description"] = descriere
    return s


def _exclusive(x: argparse.ArgumentParser) -> list[list[str]]:
    return [[a.dest for a in g._group_actions if a.dest not in _ASCUNSE] for g in x._mutually_exclusive_groups]


def _obligatoriu(a: argparse.Action) -> bool:
    if a.option_strings:
        return bool(a.required)
    return a.nargs not in ("*", "?")


def _citeste(x: argparse.ArgumentParser) -> bool:
    """Comanda doar citește (nu scrie proiectul și nici un fișier de ieșire)."""
    return (x.get_default("functie").__name__ not in cli.SIMULABILE
            and not any(a.dest in ("iesire", "schita") for a in _argumente(x)))


def _descriere(comanda: tuple[str, ...], x: argparse.ArgumentParser, simulabila: bool, citeste: bool) -> str:
    L = [(x.description or "").strip() or " ".join(comanda)]
    L.append(f"Echivalent CLI: python -m beam_calculator {' '.join(comanda)} … --json.")
    if simulabila:
        L.append("Scrie fișierul de proiect (cu copie .bak). Cu simulare=true nu scrie nimic și întoarce ce s-ar "
                 "schimba (cheia „simulare”: grinzi adăugate / șterse / înlocuite / modificate, verdictul).")
    elif not citeste:
        L.append("Scrie fișierul de ieșire dat (iesire / schita); proiectul nu se schimbă.")
    else:
        L.append("Doar citește; nu schimbă nimic.")
    if comanda[0] == _GRUP_ETABS:
        L.append("Are nevoie de ETABS deschis (COM) sau de un export XML (argumentul xml).")
    for grup in _exclusive(x):
        if len(grup) > 1:
            L.append("Cel mult unul dintre: " + ", ".join(grup) + ".")
    return " ".join(L)


def unelte() -> list[Unealta]:
    out = []
    for comanda, x in _comenzi(cli.parser()):
        args = _argumente(x)
        simulabila = x.get_default("functie").__name__ in cli.SIMULABILE
        citeste = _citeste(x)
        proprietati = {}
        for a in args:
            if a.dest not in proprietati:
                proprietati[a.dest] = _schema_argument(a)
            else:  # --cascada / --fara-cascada: același argument, trei stări (lipsă = implicit)
                proprietati[a.dest].pop("default", None)
                proprietati[a.dest]["description"] = (proprietati[a.dest].get("description", "") + "; false: "
                                                      + a.option_strings[0] + "; lipsă: implicit")
        schema = {"type": "object", "properties": proprietati,
                  "additionalProperties": False}
        obligatorii = [a.dest for a in args if _obligatoriu(a)]
        if obligatorii:
            schema["required"] = obligatorii
        adnotari = {"title": " ".join(comanda), "readOnlyHint": citeste, "destructiveHint": not citeste,
                    "idempotentHint": citeste, "openWorldHint": comanda[0] == _GRUP_ETABS}
        out.append(Unealta("_".join(comanda), comanda, _descriere(comanda, x, simulabila, citeste), schema,
                           adnotari, simulabila, x))
    return out


def unealta(nume: str) -> Unealta:
    for u in unelte():
        if u.nume == nume:
            return u
    raise ValueError(f"unealtă necunoscută: {nume}")


def _text(v) -> str:
    if isinstance(v, bool):
        raise ValueError("valoare booleană acolo unde se așteaptă text sau număr")
    return f"{v:g}" if isinstance(v, float) else str(v)


def argv_pentru(u: Unealta, argumente: dict | None) -> list[str]:
    """Argumentele CLI ale apelului (fără --json). ValueError: argument necunoscut, lipsă sau de alt tip."""
    argumente = dict(argumente or {})
    args = _argumente(u.parser)
    necunoscute = sorted(set(argumente) - {a.dest for a in args})
    if necunoscute:
        raise ValueError(f"argumente necunoscute pentru {u.nume}: {', '.join(necunoscute)}")
    lipsa = [a.dest for a in args if _obligatoriu(a) and argumente.get(a.dest) in (None, [])]
    if lipsa:
        raise ValueError(f"lipsesc argumentele: {', '.join(lipsa)}")
    pozitionale, optiuni = [], []
    facute = set()
    for a in args:
        v = argumente.get(a.dest)
        if v is None or a.dest in facute:
            continue
        facute.add(a.dest)
        lista = (a.nargs in ("*", "+") or isinstance(a.nargs, int) and a.nargs > 1
                 or isinstance(a, argparse._AppendAction))
        if lista and not isinstance(v, list):
            v = [v]
        if not lista and isinstance(v, list):
            raise ValueError(f"{a.dest}: o singură valoare, nu o listă")
        if not a.option_strings:
            pozitionale += [_text(x) for x in v] if lista else [_text(v)]
            continue
        optiune = next((o for o in a.option_strings if o.startswith("--")), a.option_strings[0])
        if isinstance(a, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            if not isinstance(v, bool):
                raise ValueError(f"{a.dest}: true sau false")
            x = next((b for b in args if b.dest == a.dest and b.const is v), None)  # opțiunea care dă valoarea
            if x is not None:  # store_true / store_false: valoarea opțiunii diferă de cea implicită
                optiuni.append(next((o for o in x.option_strings if o.startswith("--")), x.option_strings[0]))
        elif isinstance(a, argparse._AppendAction):
            for grup in v:
                grup = grup if isinstance(grup, list) else [grup]
                optiuni += [optiune, *(_text(x) for x in grup)]
        elif a.nargs == "?" and a.const is not None and isinstance(v, bool):
            if v:
                optiuni.append(optiune)
        elif lista:
            if v:
                optiuni += [optiune, *(_text(x) for x in v)]
        else:
            optiuni.append(f"{optiune}={_text(v)}")
    return [*u.comanda, *pozitionale, *optiuni]


def apeleaza(nume: str, argumente: dict | None = None) -> tuple[dict, int]:
    """Rulează comanda CLI a uneltei și întoarce (rezultatul JSON, codul de ieșire: 0 OK, 1 eroare, 2 verificări
    neîndeplinite / avertizări blocante). Erorile de argumente dau ({"eroare": …}, 1), ca în CLI."""
    try:
        u = unealta(nume)
        argv = argv_pentru(u, argumente)
    except ValueError as e:
        return {"eroare": str(e)}, 1
    out, err = io.StringIO(), io.StringIO()
    with _blocare, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cod = cli.main([*argv, "--json"])
        except SystemExit as e:  # argparse (-h) sau o comandă care iese direct
            cod = e.code if isinstance(e.code, int) else 1
    text = out.getvalue().strip()
    try:
        rezultat = json.loads(text) if text else {}
    except json.JSONDecodeError:
        rezultat = {"text": text}
    if not isinstance(rezultat, dict):
        rezultat = {"rezultat": rezultat}
    if cod == 1 and "eroare" not in rezultat:
        rezultat["eroare"] = err.getvalue().strip() or "comanda a eșuat"
    return rezultat, int(cod or 0)
