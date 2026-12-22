"""Formulele raportului: sintaxă LaTeX → SVG (`matplotlib.mathtext`) sau MathML (`mathml`).

SVG, implicit: nu cere LaTeX instalat și nici internet (MathJax / KaTeX), merge identic pe orice calculator
cu matplotlib, iar glifele sunt trasee (se tipărește și se exportă în PDF fără fonturi). Se desenează greu:
matplotlib se importă abia atunci, și nu e sigur pe mai multe fire.
MathML, pentru interfața nouă: imediat și mic, dar îl desenează browserul.
Subsetul LaTeX al lui mathtext: indici / exponenți, \\frac, \\sqrt, \\sum, \\left( \\right), litere
grecești, \\mathrm{…}, \\O (Ø); nu are \\text – se folosește \\mathrm{…} cu „\\ ” pentru spații.
"""

from __future__ import annotations

import io
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from .mathml import mathml

FORMATE = ("svg", "mathml")
_format: ContextVar[str] = ContextVar("format_formule", default="svg")

_META = re.compile(r"<metadata>.*?</metadata>", re.DOTALL)
_FRAC = re.compile(r"(?<![a-z])\\frac")


@lru_cache(maxsize=8192)
def svg(tex: str, marime: float = 11.5, culoare: str = "#111827") -> str:
    """SVG-ul formulei (fără $…$), gata de inserat în HTML."""
    from matplotlib import mathtext, rc_context
    from matplotlib.font_manager import FontProperties

    tex = _FRAC.sub(lambda m: r"\dfrac", tex)  # fracțiile la mărimea textului, nu ca indici
    buf = io.BytesIO()
    with rc_context({"mathtext.fontset": "cm", "svg.fonttype": "path", "svg.hashsalt": "raport"}):
        mathtext.math_to_image(f"${tex}$", buf, prop=FontProperties(size=marime), format="svg", color=culoare)
    s = buf.getvalue().decode("utf-8")
    s = _META.sub("", s[s.index("<svg"):])
    s = re.sub(r">\s+<", "><", s)
    return s.replace("<svg ", '<svg class="f" ', 1)


@contextmanager
def format_formule(format: str):  # noqa: A002
    """În interior, `formula` scrie în formatul dat („svg” sau „mathml”), numai pe firul curent."""
    if format not in FORMATE:
        raise ValueError(f"Format de formule necunoscut: {format!r}")
    anterior = _format.set(format)
    try:
        yield
    finally:
        _format.reset(anterior)


def formula(tex: str, **kw) -> str:
    """Formula inline, ca element HTML; `kw` (mărime, culoare) sunt ale SVG-ului."""
    try:
        corp = mathml(tex) if _format.get() == "mathml" else svg(tex, **kw)
        return f'<span class="formula">{corp}</span>'
    except Exception as e:  # o formulă greșită nu strică raportul
        return f'<code class="eroare" title="{e}">{tex}</code>'


def num(x: float, z: int = 2) -> str:
    """Număr pentru formule: punct zecimal, minus matematic."""
    if x is None:
        return "—"
    if x == float("inf"):
        return r"\infty"
    return f"{x:.{z}f}"
