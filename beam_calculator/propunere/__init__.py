"""Generatorul automat de propuneri de armare longitudinală (faza 3).

Module: `reguli` (toți parametrii, editabili), `candidati` (configurațiile admise de un profil),
`zone` (zonele grinzii și evaluarea), `criterii` (metricile și comparatorul), `motor` (căutarea).
Vezi docs/motor_armare.md.
"""

from .motor import Model, Propunere, Solutie, aplica, construieste_model, propune, verifica
from .reguli import Criteriu, Profil, Reguli

__all__ = ["Criteriu", "Model", "Profil", "Propunere", "Reguli", "Solutie", "aplica", "construieste_model",
           "propune", "verifica"]
