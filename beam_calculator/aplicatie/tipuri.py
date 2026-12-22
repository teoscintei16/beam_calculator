"""Generează `interfata/src/api/tipuri.ts` din adnotările operațiilor, ca interfața și programul să nu se despartă.

    python -m beam_calculator.aplicatie.tipuri            # scrie fișierul
    python -m beam_calculator.aplicatie.tipuri --verifica # cod 1 dacă fișierul e vechi
"""

from __future__ import annotations

import dataclasses
import sys
import types
import typing
from pathlib import Path

from .registru import incarca

TINTA = Path(__file__).resolve().parents[2] / "interfata" / "src" / "api" / "tipuri.ts"
_SIMPLE = {str: "string", int: "number", float: "number", bool: "boolean", type(None): "null", None: "null",
           dict: "Record<string, unknown>", list: "unknown[]", object: "unknown", typing.Any: "unknown"}


class _Generator:
    def __init__(self):
        self.interfete: dict[str, str] = {}
        self._sursa: dict[str, object] = {}

    def tip(self, t) -> str:
        if t in _SIMPLE:
            return _SIMPLE[t]
        origine, arg = typing.get_origin(t), typing.get_args(t)
        if origine in (typing.Union, types.UnionType):
            return " | ".join(dict.fromkeys(self.tip(a) for a in arg))
        if origine is typing.Literal:
            return " | ".join(_literal(a) for a in arg)
        if origine is list:
            x = self.tip(arg[0])
            return f"({x})[]" if "|" in x else f"{x}[]"
        if origine is tuple:
            if len(arg) == 2 and arg[1] is Ellipsis:
                return f"({self.tip(arg[0])})[]"
            return "[" + ", ".join(self.tip(a) for a in arg) + "]"
        if origine is dict:
            return f"Record<string, {self.tip(arg[1])}>"
        if typing.is_typeddict(t) or dataclasses.is_dataclass(t):
            return self._interfata(t)
        raise TypeError(f"Tip fără corespondent TypeScript: {t!r}")

    def _interfata(self, t) -> str:
        nume = t.__name__
        if self._sursa.setdefault(nume, t) is not t:
            raise TypeError(f"Două tipuri diferite cu numele {nume}")
        if nume not in self.interfete:
            self.interfete[nume] = ""  # tipurile recursive
            optionale = getattr(t, "__optional_keys__", frozenset())
            linii = [f"  {k}{'?' if k in optionale else ''}: {self.tip(v)};"
                     for k, v in typing.get_type_hints(t).items()]
            doc = (t.__doc__ or "").strip().splitlines()
            antet = f"/** {doc[0]} */\n" if doc and not doc[0].startswith(nume + "(") else ""
            self.interfete[nume] = f"{antet}export interface {nume} {{\n" + "\n".join(linii) + "\n}"
        return nume


def _literal(v) -> str:
    return "'" + v.replace("'", "\\'") + "'" if isinstance(v, str) else str(v).lower()


def genereaza() -> str:
    g, linii = _Generator(), []
    for nume, op in incarca().items():
        cere = "; ".join(f"{p}{'' if obligatoriu else '?'}: {g.tip(t)}"
                         for p, (t, obligatoriu) in op.parametri.items())
        if op.descriere:
            linii.append(f"  /** {op.descriere.splitlines()[0]} */")
        linii.append(f"  '{nume}': {{ cere: {{ {cere} }}; da: {g.tip(op.rezultat)}; lucrare: "
                     f"{'true' if op.lucrare else 'false'} }};".replace("{  }", "Record<string, never>"))
    return ("// Generat de `python -m beam_calculator.aplicatie.tipuri`. Nu se modifică de mână.\n\n"
            + "\n\n".join(g.interfete[k] for k in sorted(g.interfete))
            + "\n\nexport interface Operatii {\n" + "\n".join(linii) + "\n}\n")


def main(argv: list[str] | None = None) -> int:
    text = genereaza()
    actual = TINTA.read_text(encoding="utf-8") if TINTA.exists() else ""
    if "--verifica" in (sys.argv[1:] if argv is None else argv):
        return int(text != actual)
    if text != actual:
        TINTA.parent.mkdir(parents=True, exist_ok=True)
        TINTA.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
