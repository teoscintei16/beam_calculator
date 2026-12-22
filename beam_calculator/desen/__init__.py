"""Desenele armării ca date (JSON), fără interfață și fără culori: aceeași geometrie pentru ecran, export și raport.

    ansamblu(grinda)              grinda întreagă
    deschidere(grinda, i)         elevația unei deschideri, cu secțiunile 1-1 / 2-2 / 3-3
    sectiuni(grinda, i)           numai secțiunile
    eforturi(grinda, i)           diagramele M și V sub elevație, față de capacitate
    verticala(l) / plan(l)        redistribuirile între grinzi (`redistribuire_legaturi.Legaturi`)
    pentru_ecran(f, l, h)         un desen cu textele destul de mari pentru un loc de l × h px
    ca_svg(desen, tema)           același desen, ca SVG

Rolurile fișierelor: `primitive` (elementele și planșa), `etichete` (mărimea și așezarea textelor), `geometrie`
(barele și reazemele în mm), `armatura` (bare, etrieri, beton), `elevatie` (grinda fără texte), `ansamblu`, `deschidere`,
`sectiune`, `curbe` și `diagrame` (M și V), `redistribuiri` (săgețile din grindă),
`legaturi` (săgețile între grinzi), `ecran` (mărimea textelor), `svg` (exportul).
Alt fel de a desena = o funcție nouă care întoarce un `Desen`.
"""

from .ansamblu import ansamblu
from .deschidere import deschidere
from .diagrame import eforturi
from .ecran import pentru_ecran
from .legaturi import plan, verticala
from .primitive import Desen
from .sectiune import sectiuni
from .svg import TEMA_TIPAR, ca_svg

__all__ = ["Desen", "TEMA_TIPAR", "ansamblu", "ca_svg", "deschidere", "eforturi", "pentru_ecran", "plan", "sectiuni",
           "verticala"]
