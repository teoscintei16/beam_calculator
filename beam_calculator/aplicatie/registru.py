"""Registrul operațiilor: singura poartă dintre interfață și program.

O operație este o funcție decorată din `operatii/`:

    @operatie("etaj.schita", modul="etaj")
    def schita(s: Sesiune, etaj: str) -> SchitaEtaj: ...

- numele are forma `domeniu.actiune`;
- parametrii și rezultatul sunt adnotați: din ele se verifică apelurile și se generează `interfata/src/api/tipuri.ts`;
- `lucrare=True`: rulează în fundal, primește și `lucrare: Lucrare` (progres, oprire) și întoarce imediat id-ul;
- `modul`: modulul din `module.py`; când utilizatorul îl oprește, operația e refuzată.

Fișierele din `operatii/` se descoperă singure: o funcționalitate nouă nu cere modificarea altui fișier.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import types
import typing
from collections.abc import Callable
from dataclasses import dataclass

from .erori import EroareAplicatie

_SIMPLE = {str: (str,), int: (int,), float: (int, float), bool: (bool,), dict: (dict,), list: (list,)}


@dataclass(frozen=True)
class Operatie:
    nume: str
    functie: Callable
    modul: str | None
    lucrare: bool
    descriere: str
    parametri: dict[str, tuple[object, bool]]  # nume → (tipul, obligatoriu)
    rezultat: object


_OPERATII: dict[str, Operatie] = {}
_INTERNI = ("s", "lucrare")


def operatie(nume: str, *, modul: str | None = None, lucrare: bool = False):
    if nume.count(".") != 1:
        raise ValueError(f"Numele operației are forma domeniu.actiune: {nume}")

    def inregistreaza(f: Callable) -> Callable:
        vechi = _OPERATII.get(nume)
        if vechi is not None and vechi.functie.__module__ != f.__module__:
            raise ValueError(f"Operația {nume} există deja în {vechi.functie.__module__}")
        tipuri = typing.get_type_hints(f)
        semnatura = inspect.signature(f).parameters
        if next(iter(semnatura), None) != "s":
            raise ValueError(f"{nume}: primul parametru este sesiunea, `s`")
        if lucrare != ("lucrare" in semnatura):
            raise ValueError(f"{nume}: parametrul `lucrare` și lucrare=True merg împreună")
        parametri = {p: (tipuri.get(p, object), x.default is inspect.Parameter.empty)
                     for p, x in semnatura.items() if p not in _INTERNI}
        doc = (inspect.getdoc(f) or "").strip()
        _OPERATII[nume] = Operatie(nume, f, modul, lucrare, doc, parametri, tipuri.get("return", type(None)))
        return f
    return inregistreaza


def incarca() -> dict[str, Operatie]:
    """Importă toate fișierele din `operatii/` și întoarce registrul."""
    from . import operatii
    for m in pkgutil.iter_modules(operatii.__path__):
        importlib.import_module(f"{operatii.__name__}.{m.name}")
    return dict(sorted(_OPERATII.items()))


def _potrivit(valoare, tip) -> bool:
    """Verificare de suprafață: prinde apelurile greșite din interfață, fără să refacă un validator complet."""
    if tip in (object, typing.Any, inspect.Parameter.empty):
        return True
    origine, arg = typing.get_origin(tip), typing.get_args(tip)
    if origine in (typing.Union, types.UnionType):
        return any(_potrivit(valoare, a) for a in arg)
    if tip in (None, type(None)):
        return valoare is None
    if origine is typing.Literal:
        return valoare in arg
    if origine in (list, tuple):
        return isinstance(valoare, (list, tuple)) and (not arg or origine is tuple
                                                       or all(_potrivit(v, arg[0]) for v in valoare))
    if origine is dict or typing.is_typeddict(tip):
        return isinstance(valoare, dict)
    if tip in _SIMPLE:
        return isinstance(valoare, _SIMPLE[tip]) and (tip is bool or not isinstance(valoare, bool))
    return True


def apeleaza(sesiune, nume: str, date: dict | None = None):
    """Verifică și execută operația. Erorile prevăzute sunt `EroareAplicatie`."""
    op = incarca_o_data().get(nume)
    if op is None:
        raise EroareAplicatie(f"Operația „{nume}” nu există.", "operatie_necunoscuta")
    if op.modul and not sesiune.setari.modul_activ(op.modul):
        raise EroareAplicatie(f"Modulul „{op.modul}” este oprit. Îl poți porni din Setări.", "modul_oprit",
                              modul=op.modul)
    date = dict(date or {})
    straine = sorted(set(date) - set(op.parametri))
    if straine:
        raise EroareAplicatie(f"{nume}: parametri necunoscuți: {', '.join(straine)}.", "parametri")
    for p, (tip, obligatoriu) in op.parametri.items():
        if p not in date:
            if obligatoriu:
                raise EroareAplicatie(f"{nume}: lipsește parametrul „{p}”.", "parametri")
        elif not _potrivit(date[p], tip):
            raise EroareAplicatie(f"{nume}: parametrul „{p}” are tip greșit.", "parametri")
    if op.lucrare:
        return sesiune.lucrari.porneste(nume, lambda lucrare: op.functie(sesiune, lucrare=lucrare, **date))
    return op.functie(sesiune, **date)


_incarcate = False


def incarca_o_data() -> dict[str, Operatie]:
    global _incarcate
    if not _incarcate:
        incarca()
        _incarcate = True
    return _OPERATII
