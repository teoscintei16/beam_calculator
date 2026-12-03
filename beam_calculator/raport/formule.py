"""Formule matematice formatate: sintaxă LaTeX → SVG, cu `matplotlib.mathtext`.

De ce așa: nu cere LaTeX instalat și nici internet (MathJax / KaTeX), merge identic pe orice calculator
cu matplotlib, iar SVG-ul are glifele ca trasee (se tipărește și se exportă în PDF fără fonturi).
Subsetul LaTeX al lui mathtext: indici / exponenți, \\frac, \\sqrt, \\sum, \\left( \\right), litere
grecești, \\mathrm{…}, \\O (Ø); nu are \\text – se folosește \\mathrm{…} cu „\\ ” pentru spații.
"""

from __future__ import annotations

import io
import re
from functools import lru_cache

from matplotlib import mathtext, rc_context
from matplotlib.font_manager import FontProperties

_META = re.compile(r"<metadata>.*?</metadata>", re.DOTALL)
_FRAC = re.compile(r"(?<![a-z])\\frac")


@lru_cache(maxsize=8192)
def svg(tex: str, marime: float = 11.5, culoare: str = "#111827") -> str:
    """SVG-ul formulei (fără $…$), gata de inserat în HTML."""
    tex = _FRAC.sub(lambda m: r"\dfrac", tex)  # fracțiile la mărimea textului, nu ca indici
    buf = io.BytesIO()
    with rc_context({"mathtext.fontset": "cm", "svg.fonttype": "path", "svg.hashsalt": "raport"}):
        mathtext.math_to_image(f"${tex}$", buf, prop=FontProperties(size=marime), format="svg", color=culoare)
    s = buf.getvalue().decode("utf-8")
    s = _META.sub("", s[s.index("<svg"):])
    s = re.sub(r">\s+<", "><", s)
    return s.replace("<svg ", '<svg class="f" ', 1)


def formula(tex: str, **kw) -> str:
    """Formula inline, ca element HTML."""
    try:
        return f'<span class="formula">{svg(tex, **kw)}</span>'
    except Exception as e:  # o formulă greșită nu strică raportul
        return f'<code class="eroare" title="{e}">{tex}</code>'


def num(x: float, z: int = 2) -> str:
    """Număr pentru formule: punct zecimal, minus matematic."""
    if x is None:
        return "—"
    if x == float("inf"):
        return r"\infty"
    return f"{x:.{z}f}"
