"""Conectarea la o instanță ETABS pornită (COM, prin comtypes) și ajutoare comune.

Tiparele (atașare, `ok`, unități temporare) sunt preluate din etabs-check.
"""

from __future__ import annotations

from contextlib import contextmanager

PROG_ID = "CSI.ETABS.API.ETABSObject"
KN_M_C = 6  # eUnits.kN_m_C


class EtabsError(RuntimeError):
    """Eroare la comunicarea cu ETABS sau date care lipsesc din model."""


def ok(rezultat, ce: str = ""):
    """Verifică codul de retur (ultimul element) și întoarce valorile fără el.

    În comtypes, parametrii `ref` se întorc ca listă `[valori..., cod]`;
    metodele fără parametri `ref` întorc direct codul.
    """
    if isinstance(rezultat, (list, tuple)):
        if rezultat[-1] != 0:
            raise EtabsError(f"{ce or 'apelul ETABS'} a eșuat (cod {rezultat[-1]})")
        return list(rezultat[:-1])
    if rezultat != 0:
        raise EtabsError(f"{ce or 'apelul ETABS'} a eșuat (cod {rezultat})")
    return []


def ataseaza():
    """Întoarce `SapModel` al instanței ETABS deja pornite."""
    import comtypes.client  # import local: restul pachetului merge și fără comtypes

    try:
        obiect = comtypes.client.GetActiveObject(PROG_ID)
    except OSError as e:
        raise EtabsError("Nu am găsit o instanță ETABS pornită.") from e
    return obiect.SapModel


@contextmanager
def unitati(sap, cod: int = KN_M_C):
    """Setează temporar unitățile API (implicit kN, m) și le restaurează la ieșire.

    Unitățile API sunt independente de cele afișate în interfața ETABS.
    """
    anterioare = sap.GetPresentUnits()
    ok(sap.SetPresentUnits(cod), "SetPresentUnits")
    try:
        yield
    finally:
        sap.SetPresentUnits(anterioare)
