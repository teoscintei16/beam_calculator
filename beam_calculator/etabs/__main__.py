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

    print(f"Grinda {d.eticheta} / {d.etaj}  (nume ETABS {d.nume})")
    print(f"  secțiunea {d.sectiune}: b × h = {d.b:.0f} × {d.h:.0f} mm (din proprietățile secțiunii)")
    print(f"  L = {d.L:.3f} m între noduri;  zone rigide: I {d.zona_rigida_i:.3f} m, J {d.zona_rigida_j:.3f} m")
    print(f"  DC: {d.clasa_ductilitate.value if d.clasa_ductilitate else '?'}")
    print(f"Eforturi: M3 din „{d.combinatii.combinatie_seismica}”, V2 din „{d.combinatii.combinatie_gravitationala}” [kNm, kN]")
    print(f"  {'':5} {'stație [m]':>10} {'M max':>10} {'M min':>10} {'V_G':>10}")
    for nume, s in (("I", d.capat_i), ("câmp", d.camp), ("J", d.capat_j)):
        print(f"  {nume:5} {s.statie:10.3f} {s.M_max:10.2f} {s.M_min:10.2f} {s.V_G:10.2f}")
    loc, M = max((("I", d.capat_i.M_max), ("câmp", d.camp.M_max), ("J", d.capat_j.M_max)), key=lambda x: abs(x[1]))
    print(f"  M_Ed,jos = max(|M max| la I, câmp, J) = {abs(M):.2f} kNm  (guvernează: {loc})")
    print(f"Câmp: stația {d.camp.statie:.3f} m, cea mai apropiată de L/2 = {d.L / 2:.3f} m. Rândurile ETABS:")
    _detaliu(d.camp)
    print("Surse:")
    for k, v in d.surse.items():
        print(f"  {k}: {v}")
    if d.avertizari:
        print("Avertizări:")
        for w in d.avertizari:
            print(f"  - {w}")
    return 0


def _detaliu(s) -> None:
    """Rândurile ETABS ale unei stații, pe element (la rupturile de element sunt două)."""
    print(f"  {'element':>8} {'st. elem.':>9} {'M3 Max':>10} {'M3 Min':>10} {'V2 grav.':>10}")
    for el in dict.fromkeys(r.element for r in s.randuri_seism + s.randuri_grav):
        m = [r for r in s.randuri_seism if r.element == el]
        g = [r for r in s.randuri_grav if r.element == el]
        st = (m or g)[0].statie_element
        mx = max((r.M3 for r in m), default=None)
        mn = min((r.M3 for r in m), default=None)
        v = g[0].V2 if g else None
        f = lambda x: f"{x:10.2f}" if x is not None else f"{'-':>10}"  # noqa: E731
        print(f"  {el:>8} {st:9.3f} {f(mx)} {f(mn)} {f(v)}")


if __name__ == "__main__":
    sys.exit(main())
