"""Fișierele scrise la cererea utilizatorului: nume sigur, extensie potrivită, scriere întreagă sau deloc."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from .erori import EroareAplicatie

EXTENSII = {".pdf": "pdf", ".html": "html", ".htm": "html", ".svg": "svg", ".png": "png"}


def nume_sigur(text: str, permise: str = "-+_") -> str:
    """Textul ca nume de fișier: literele, cifrele și semnele `permise` rămân, restul devine „_”."""
    return "".join(c if c.isalnum() or c in permise else "_" for c in text)


def cu_extensia(cale: Path, format: str) -> Path:  # noqa: A002
    """Extensia potrivită formatului; un alt „punct” din nume (ex. „raport v1.2”) rămâne."""
    sufix = cale.suffix.lower()
    if EXTENSII.get(sufix) == format:
        return cale
    return cale.with_suffix(f".{format}") if sufix in EXTENSII else cale.with_name(f"{cale.name}.{format}")


def scrie_intreg(destinatie: Path, scriitor: Callable[[Path], object], ce: str) -> None:
    """`scriitor` scrie alături, apoi fișierul se redenumește: nu rămâne niciodată unul pe jumătate.
    `ce`: cum se numește fișierul în mesajul de eroare."""
    temporar = destinatie.with_name(f"~{uuid4().hex[:12]}{destinatie.suffix}")  # încă nu există
    try:
        scriitor(temporar)
        temporar.replace(destinatie)
    except OSError as e:
        raise EroareAplicatie(f"{ce} nu a putut fi salvat în „{destinatie}”: {e.strerror or e}. "
                              "Închide fișierul dacă e deschis sau alege alt folder.", "fisier") from e
    finally:
        temporar.unlink(missing_ok=True)
