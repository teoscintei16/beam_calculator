"""Formule matematice: subsetul LaTeX folosit de raport → MathML, fără nicio dependență.

Față de SVG (vezi `formule`), MathML se scrie într-o clipă și ocupă puțin, dar îl desenează doar un motor care
îl cunoaște (WebView2 / Chromium, Firefox, Safari) – nu și dialogul PDF din interfața veche.

Subsetul: cifre, litere (și grecești), + - = < > / , ( ) | , indici și exponenți, {…}, \\frac, \\sqrt, \\sum,
\\max, \\min, \\sin, \\left … \\right cu ( și |, \\mathrm{…}, spațiile „\\,” și „\\ ”, simbolurile din `SIMBOLURI`.
Orice altceva ridică `ValueError`: o comandă ignorată ar schimba pe tăcute formula.
"""

from __future__ import annotations

import html
import re
from functools import lru_cache

_TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|\d+(?:\.\d+)?|\s+|.", re.DOTALL)

SIMBOLURI = {  # comandă → (element MathML, caracter)
    **{rf"\{nume}": ("mi", c) for nume, c in (
        ("alpha", "α"), ("beta", "β"), ("gamma", "γ"), ("delta", "δ"), ("epsilon", "ε"), ("zeta", "ζ"),
        ("eta", "η"), ("theta", "θ"), ("lambda", "λ"), ("mu", "μ"), ("nu", "ν"), ("xi", "ξ"), ("pi", "π"),
        ("rho", "ρ"), ("sigma", "σ"), ("tau", "τ"), ("phi", "φ"), ("chi", "χ"), ("psi", "ψ"), ("omega", "ω"),
        ("infty", "∞"), ("O", "Ø"))},
    **{rf"\{nume}": ("mo", c) for nume, c in (
        ("cdot", "⋅"), ("times", "×"), ("pm", "±"), ("leq", "≤"), ("le", "≤"), ("geq", "≥"), ("ge", "≥"),
        ("neq", "≠"), ("approx", "≈"), ("circ", "∘"), ("to", "→"))},
}
_OPERATORI = {"+": "+", "-": "−", "=": "=", "<": "<", ">": ">", "/": "/", ",": ",", ";": ";", ":": ":"}
_FUNCTII = {r"\max": "max", r"\min": "min", r"\sin": "sin", r"\cos": "cos", r"\tan": "tan"}
_SPATII = {r"\,": "0.167em", "\\ ": "0.333em"}
_CU_LIMITE = (r"\sum", r"\max", r"\min")  # indicele stă dedesubt, ca în SVG
_GARDURI = {"(": ")", "|": "|"}  # ce poate urma după \left, cu perechea obișnuită
_INCHIDERI = (")", "|")


def _el(tag: str, continut: str, atribute: str = "") -> str:
    return f"<{tag}{atribute}>{html.escape(continut, quote=False)}</{tag}>"


def _rand(parti: list[str]) -> str:
    return parti[0] if len(parti) == 1 else f"<mrow>{''.join(parti)}</mrow>"


class _Parser:
    def __init__(self, tex: str):
        self.tex = tex
        self.t = _TOKEN.findall(tex)
        self.i = 0

    def _eroare(self, ce: str) -> ValueError:
        return ValueError(f"{ce} în formula „{self.tex}”")

    def _urmator(self) -> str | None:
        """Următorul token care nu e spațiu, fără să-l consume."""
        while self.i < len(self.t) and self.t[self.i].isspace():
            self.i += 1
        return self.t[self.i] if self.i < len(self.t) else None

    def _ia(self, asteptat: str | None = None) -> str:
        tok = self._urmator()
        if tok is None or (asteptat is not None and tok != asteptat):
            raise self._eroare(f"Lipsește „{asteptat}”" if asteptat else "Formulă neterminată")
        self.i += 1
        return tok

    def sir(self, opriri: tuple[str, ...] = (), roman: bool = False) -> list[str]:
        """Elementele până la una dintre `opriri` (neconsumată) sau până la capăt."""
        out: list[str] = []
        dupa_operand = False  # altfel „-” e semnul numărului, nu scădere
        while (tok := self._urmator()) is not None and tok not in opriri:
            xml, operand = self._cu_indici(roman, dupa_operand)
            out.append(xml)
            if operand is not None:
                dupa_operand = operand
        if opriri and self._urmator() is None:
            raise self._eroare(f"Lipsește „{opriri[0]}”")
        return out

    def _cu_indici(self, roman: bool, dupa_operand: bool) -> tuple[str, bool | None]:
        tok = self._urmator()
        baza, operand = self._atom(roman, dupa_operand)
        indici: dict[str, str] = {}
        while (semn := self._urmator()) in ("_", "^"):
            self.i += 1
            if semn in indici:
                raise self._eroare(f"Două „{semn}” la rând")
            indici[semn] = self._argument(roman)
        if indici:
            jos, sus = indici.get("_"), indici.get("^")
            limite = tok in _CU_LIMITE
            if jos and sus:
                tag = "munderover" if limite else "msubsup"
            elif jos:
                tag = "munder" if limite else "msub"
            else:
                tag = "mover" if limite else "msup"
            baza = f"<{tag}>{baza}{jos or ''}{sus or ''}</{tag}>"
        if tok in _FUNCTII and self._urmator() not in (r"\left", "(", None):
            baza += '<mspace width="0.167em"/>'
        return baza, operand

    def _argument(self, roman: bool = False) -> str:
        """Argumentul unui indice, exponent, radical sau al unei fracții: un grup sau un singur simbol."""
        tok = self._urmator()
        if tok is None or tok in ("}", "_", "^"):
            raise self._eroare("Lipsește un argument")
        if tok == "{":
            return self._grup(roman)
        if tok[0].isdigit() and len(tok) > 1:  # ca în TeX: x^10 ia doar „1”
            self.t[self.i:self.i + 1] = [tok[0], tok[1:]]
        return self._atom(roman, False)[0]

    def _grup(self, roman: bool) -> str:
        self._ia("{")
        parti = self.sir(("}",), roman)
        self._ia("}")
        return _rand(parti) if parti else "<mrow></mrow>"

    def _atom(self, roman: bool, dupa_operand: bool) -> tuple[str, bool | None]:
        """(XML, e operand?); `None` = spațiu, nu schimbă contextul."""
        tok = self._ia()
        if tok[0].isdigit():
            return _el("mn", tok), True
        if tok.isalpha():
            if not roman:
                return _el("mi", tok), True
            while self.i < len(self.t) and self.t[self.i].isalpha():
                tok += self.t[self.i]
                self.i += 1
            return _el("mi", tok, ' mathvariant="normal"' if len(tok) == 1 else ""), True
        if tok in _OPERATORI:
            prefix = ' form="prefix"' if tok in "+-" and not dupa_operand else ""
            return _el("mo", _OPERATORI[tok], prefix), False
        if tok in ("(", ")", "|"):
            return _el("mo", tok, ' stretchy="false"'), tok != "("
        if tok == "{":
            self.i -= 1
            return self._grup(roman), True
        if tok in _SPATII:
            return f'<mspace width="{_SPATII[tok]}"/>', None
        if tok == r"\mathrm":
            return self._grup(True), True
        if tok in (r"\frac", r"\dfrac"):
            sus = self._argument(roman)
            return f"<mfrac>{sus}{self._argument(roman)}</mfrac>", True
        if tok == r"\sqrt":
            return f"<msqrt>{self._argument(roman)}</msqrt>", True
        if tok == r"\sum":
            return _el("mo", "∑", ' movablelimits="false"'), False
        if tok in _FUNCTII:
            return _el("mi", _FUNCTII[tok]), False
        if tok == r"\left":
            return self._garduri(roman), True
        if tok in SIMBOLURI:
            tag, c = SIMBOLURI[tok]
            return _el(tag, c, ' mathvariant="normal"' if c == "Ø" else ""), tag == "mi"
        if tok == "—":
            return _el("mtext", tok), True
        raise self._eroare(f"Comandă sau caracter necunoscut „{tok}”")

    def _gard(self, permise) -> str:
        tok = self._ia()
        if tok not in permise:
            raise self._eroare(f"Paranteză necunoscută „{tok}”")
        return _el("mo", tok, ' fence="true" stretchy="true"')

    def _garduri(self, roman: bool) -> str:
        stanga = self._gard(_GARDURI)
        interior = self.sir((r"\right",), roman)
        self._ia(r"\right")
        return f"<mrow>{stanga}{''.join(interior)}{self._gard(_INCHIDERI)}</mrow>"


@lru_cache(maxsize=8192)
def mathml(tex: str) -> str:
    """Elementul <math> al formulei (fără $…$). `ValueError` la orice nu face parte din subset."""
    p = _Parser(tex)
    parti = p.sir()
    return f'<math displaystyle="true">{"".join(parti)}</math>'
