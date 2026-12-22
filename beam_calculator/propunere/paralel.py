"""Propunerea pentru mai multe grinzi deodată, pe procese separate.

Grinzile sunt independente la căutarea armării, deci rezultatul e același ca la rularea pe rând, oricâte procese ar fi.
Dacă procesele nu pornesc sau cad, restul se calculează pe rând, în procesul acesta.
"""

from __future__ import annotations

import multiprocessing
import os
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool

from ..proiect import GrindaProiect
from .motor import Propunere, propune
from .reguli import Reguli

GRINZI_MINIM = 4  # sub atât, pornirea proceselor durează cât calculul
PAS_S = 0.25  # cât de des se întreabă dacă s-a cerut oprirea

Progres = Callable[[int, int, str], object]


def numar_procese(grinzi: int, cerute: int = 0) -> int:
    """Câte procese se folosesc: `cerute` (0 = automat), cel mult nuclee − 2 și cel mult câte grinzi sunt."""
    if grinzi < GRINZI_MINIM or multiprocessing.parent_process() is not None:
        return 1
    limita = max(1, (os.cpu_count() or 1) - 2)
    return min(limita, grinzi, cerute if cerute > 0 else limita)


def propune_multe(grinzi: list[GrindaProiect], reguli: Reguli, procese: int = 0, progres: Progres | None = None
                  ) -> list[Propunere | Exception | None]:
    """Propunerea fiecărei grinzi, în ordinea dată; grinzile nu se modifică.

    O eroare la o grindă îi ia locul propunerii. `progres(k, n, text)`: k = câte s-au terminat; False oprește, iar
    grinzile neterminate dau None. O excepție din `progres` oprește și ea procesele, apoi trece mai departe."""
    rezultate: list = [None] * len(grinzi)
    n = numar_procese(len(grinzi), procese)
    ramase = list(range(len(grinzi)))
    if n > 1:
        ramase = _pe_procese(grinzi, reguli, n, progres, rezultate)
    for i in ramase:
        if _oprit(progres, sum(r is not None for r in rezultate), grinzi, i):
            break
        rezultate[i] = _una(grinzi[i], reguli)
    return rezultate


def _una(grinda: GrindaProiect, reguli: Reguli) -> Propunere | Exception:
    try:
        return propune(grinda, reguli)
    except Exception as e:  # noqa: BLE001 – o grindă cu date greșite nu oprește restul
        return RuntimeError(str(e))  # excepțiile proprii nu trec sigur între procese


def _oprit(progres: Progres | None, gata: int, grinzi: list[GrindaProiect], i: int) -> bool:
    g = grinzi[i]
    return progres is not None and progres(gata, len(grinzi), f"propunere: {g.titlu} · {g.etaj}") is False


def _pe_procese(grinzi, reguli, procese: int, progres: Progres | None, rezultate: list) -> list[int]:
    """Umple `rezultate`; întoarce grinzile rămase de calculat pe rând (procesele au căzut)."""
    try:
        executor = ProcessPoolExecutor(procese)
    except (OSError, ValueError, NotImplementedError):
        return list(range(len(grinzi)))
    lucrari: dict[Future, int] = {}
    try:
        # grinzile lungi întâi, ca să nu rămână una mare singură la sfârșit
        for i in sorted(range(len(grinzi)), key=lambda i: -len(grinzi[i].deschideri)):
            lucrari[executor.submit(_una, grinzi[i], reguli)] = i
        while lucrari:
            if _oprit(progres, len(grinzi) - len(lucrari), grinzi, min(lucrari.values())):
                return []
            gata, _ = wait(lucrari, timeout=PAS_S, return_when=FIRST_COMPLETED)
            for f in gata:
                rezultate[lucrari[f]] = f.result()
                del lucrari[f]
        return []
    except (OSError, BrokenProcessPool):
        return [i for i, r in enumerate(rezultate) if r is None]
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
