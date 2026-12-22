"""Raportul de calcul: HTML cu formule formatate matematic (LaTeX → SVG prin matplotlib.mathtext sau MathML)."""

from .formule import formula, svg
from .raport import document, raport_deschidere, raport_grinda, raport_proiect

__all__ = ["document", "formula", "raport_deschidere", "raport_grinda", "raport_proiect", "svg"]
