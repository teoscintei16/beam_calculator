"""Pornirea programului: `python -m beam_calculator.desktop [proiect.grinzi]`."""

from __future__ import annotations

import argparse
import multiprocessing


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()  # propunerea pe mai multe procese, în programul împachetat
    p = argparse.ArgumentParser(prog="grinzi", description="Calculul grinzilor din beton armat")
    p.add_argument("proiect", nargs="?", help="proiectul de deschis (*.grinzi)")
    p.add_argument("--clasic", action="store_true", help="interfața veche (PySide6)")
    p.add_argument("--depanare", action="store_true", help="uneltele de dezvoltare din fereastră")
    a = p.parse_args(argv)
    if a.clasic:
        from ..gui.__main__ import main as clasic
        return int(clasic() or 0)
    from .fereastra import porneste
    return porneste(a.proiect, a.depanare)


if __name__ == "__main__":
    raise SystemExit(main())
