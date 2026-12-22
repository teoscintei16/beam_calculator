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


def ataseaza(pid: int | None = None):
    """Întoarce `SapModel` al instanței ETABS deja pornite."""
    if pid is not None and pid <= 0:
        raise EtabsError("--pid trebuie să fie pozitiv.")
    try:
        import comtypes.client  # import local: restul pachetului merge și fără comtypes
        from comtypes import COMError
    except ImportError as e:
        raise EtabsError("Pentru importul live ETABS instalează dependențele opționale (pip install .[etabs]).") from e

    try:
        if pid is None:
            obiect = comtypes.client.GetActiveObject(PROG_ID)
        else:
            helper = _cu_interfata(comtypes.client.CreateObject("ETABSv1.Helper"))
            obiect = helper.GetObjectProcess(PROG_ID, pid)
            if obiect is None:
                raise EtabsError(f"ETABS nu a expus modelul pentru PID {pid}. Verifică sesiunea Windows și PID-ul.")
        return obiect.SapModel
    except (OSError, AttributeError, COMError) as e:
        tinta = f"PID {pid}" if pid is not None else "instanța activă"
        hresult = getattr(e, "hresult", getattr(e, "winerror", None))
        if hresult is None and e.args and isinstance(e.args[0], int):
            hresult = e.args[0]
        detaliu = f"HRESULT 0x{hresult & 0xFFFFFFFF:08X}, {e}" if hresult is not None else str(e)
        raise EtabsError(f"Conectarea ETABS ({tinta}) a eșuat: {detaliu}. "
                         "Verifică sesiunea Windows, versiunea API sau folosește un export --xml.") from e


def _cu_interfata(helper):
    """Helper-ul cu interfața `cHelper`: `CreateObject` poate întoarce un obiect fără metodele ei."""
    try:
        from comtypes.gen.ETABSv1 import cHelper
    except ImportError:  # biblioteca de tipuri nu e generată: se folosește obiectul așa cum e
        return helper
    return helper.QueryInterface(cHelper)


@contextmanager
def unitati(sap, cod: int = KN_M_C):
    """Setează temporar unitățile API (implicit kN, m) și le restaurează la ieșire.

    Unitățile API sunt independente de cele afișate în interfața ETABS.
    """
    from .xml import ModelXml

    if isinstance(sap, ModelXml):
        yield
        return
    anterioare = sap.GetPresentUnits()
    ok(sap.SetPresentUnits(cod), "SetPresentUnits")
    try:
        yield
    finally:
        sap.SetPresentUnits(anterioare)
