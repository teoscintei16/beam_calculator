"""Conexiunea ETABS a sesiunii: un singur fir face toate apelurile COM.

ETABS execută apelurile pe un singur fir, iar obiectele COM nu trec între fire. De aceea operațiile nu ating `sap`
direct, ci cer: `s.etabs.ruleaza(lambda c: citeste_ceva(c.sap, ...))`.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field

from ..etabs.conexiune import EtabsError
from .erori import EroareAplicatie
from .evenimente import Evenimente


@dataclass
class ModelDeschis:
    """Ce s-a citit din instanța la care suntem conectați. Se folosește numai pe firul ETABS."""

    sap: object
    fisier: str
    pid: int | None = None
    date: object = None  # etabs.furnizor.ModelEtabs: combinații, etaje
    geometrie: object = None  # etabs.lanturi.ModelLanturi
    memorie: dict = field(default_factory=dict)  # rezultate refolosite cât timp modelul nu se schimbă


class ConexiuneEtabs:
    def __init__(self, evenimente: Evenimente):
        self._evenimente = evenimente
        self._coada: queue.Queue = queue.Queue()
        self._fir: threading.Thread | None = None
        self._lacat = threading.Lock()
        self.model: ModelDeschis | None = None

    # ------------------------------------------------------------ firul COM

    def _bucla(self) -> None:
        try:
            import comtypes
            comtypes.CoInitialize()
        except (ImportError, OSError):
            pass  # exportul XML și testele nu au nevoie de COM
        while True:
            f, viitor = self._coada.get()
            if viitor.set_running_or_notify_cancel():
                try:
                    viitor.set_result(f())
                except BaseException as e:  # noqa: BLE001 – eroarea se ridică în firul care a cerut
                    viitor.set_exception(e)

    def pe_fir(self, f: Callable[[], object]):
        """Rulează `f` pe firul ETABS și întoarce rezultatul; erorile ETABS devin `EroareAplicatie`."""
        with self._lacat:
            if self._fir is None:
                self._fir = threading.Thread(target=self._bucla, name="etabs", daemon=True)
                self._fir.start()
        if threading.current_thread() is self._fir:
            return f()
        viitor: Future = Future()
        self._coada.put((f, viitor))
        try:
            return viitor.result()
        except EtabsError as e:
            raise EroareAplicatie(str(e), "etabs") from e

    def ruleaza(self, f: Callable[[ModelDeschis], object]):
        """Ca `pe_fir`, cu modelul deschis; cere o conexiune."""
        def cu_model():
            if self.model is None:
                raise EroareAplicatie("Conectează-te întâi la ETABS.", "etabs_neconectat")
            return f(self.model)
        return self.pe_fir(cu_model)

    # ------------------------------------------------------------ starea

    def seteaza(self, model: ModelDeschis | None) -> None:
        self.model = model
        self._evenimente.trimite("etabs", **self.stare())

    def stare(self) -> dict:
        m = self.model
        return {"conectat": m is not None, "fisier": m.fisier if m else "", "pid": m.pid if m else None}
