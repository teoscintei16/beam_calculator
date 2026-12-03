"""Test rapid pe ETABS-ul deschis: afișează ce se extrage pentru o grindă.

    python -m beam_calculator.etabs <eticheta> <etaj> [--enve ENVE] [--gs GS]
"""

from __future__ import annotations

import argparse
import sys

from .conexiune import EtabsError, ataseaza
from .furnizor import SetariEtabs, citeste_grinda


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):  # consola Windows redirecționată nu e UTF-8
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    p =argparse.ArgumentParser(prog="python -m beam_calculator.etabs", description=__doc__.splitlines()[0])
    p.add_argument("eticheta", help="eticheta grinzii, ex. B12")
    p.add_argument("etaj", help="numele etajului, ex. Story3")
    p.add_argument("--enve", default=SetariEtabs.combinatie_seismica, help="înfășurătoarea seismică (implicit ENVE)")
    p.add_argument("--gs", default=SetariEtabs.combinatie_gravitationala, help="combinația gravitațională (implicit GS)")
    a = p.parse_args(argv)

    try:
        d = citeste_grinda(ataseaza(), a.eticheta, a.etaj, SetariEtabs(a.enve, a.gs))
    except EtabsError as e:
        print(f"EROARE: {e}", file=sys.stderr)
        return 1

    print(f"Grinda {d.eticheta} / {d.etaj}  (nume ETABS {d.nume}, secțiunea {d.sectiune})")
    print(f"  b × h = {d.b:.0f} × {d.h:.0f} mm    L = {d.L:.3f} m (între noduri)")
    print(f"  beton: {d.material_beton}, f_ck = {d.fck:g} → {d.clasa_beton or '?'}")
    print(f"  armătură: {d.material_armatura or '?'}, f_yk = {d.fyk if d.fyk is not None else '?'}")
    print(f"  DC: {d.clasa_ductilitate.value if d.clasa_ductilitate else '?'}")
    if d.acoperire_sus_cg is not None:
        print(f"  acoperire ETABS (la centrul armăturii): sus {d.acoperire_sus_cg:.0f} mm, jos {d.acoperire_jos_cg:.0f} mm")
    print(f"  {'stație [m]':>12} {'M max':>10} {'M min':>10} {'V_G':>10}")
    for nume, s in (("I", d.capat_i), ("câmp", d.camp), ("J", d.capat_j)):
        print(f"  {nume:>5} {s.statie:6.3f} {s.M_max:10.2f} {s.M_min:10.2f} {s.V_G:10.2f}")
    print("Surse:")
    for k, v in d.surse.items():
        print(f"  {k}: {v}")
    if d.avertizari:
        print("Avertizări:")
        for w in d.avertizari:
            print(f"  - {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
