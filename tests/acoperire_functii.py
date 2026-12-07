"""Acoperirea pe funcții: ce funcții publice ale programului nu sunt atinse de niciun test.

    python -X utf8 tests/acoperire_functii.py                  # rulează testele, scrie docs/acoperire_functii.md
    python -X utf8 tests/acoperire_functii.py --actualizeaza   # … și actualizează registrul tests/functii_publice.json

Fără pachete suplimentare (fără `coverage`): testele rulează în același proces cu `sys.setprofile`, care notează
fiecare funcție Python apelată (și cele apelate de Qt). Funcție publică = funcție de modul sau metodă a unei clase
de modul, al cărei nume (și al clasei) nu începe cu „_”.

Regula pentru funcțiile noi (verificată la fiecare rulare de `tests/test_regula_functii_noi.py`): orice funcție
publică nouă trebuie să apară în registru, iar `--actualizeaza` o adaugă numai dacă un test o atinge. Tot aici,
o funcție care era atinsă de teste și nu mai e oprește actualizarea. Excepțiile se acceptă explicit cu
`--accepta-netestate` (de exemplu funcțiile care cer ETABS deschis) și rămân marcate în registru ca netestate.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
import threading
from pathlib import Path

RADACINA = Path(__file__).resolve().parent.parent
PACHET = RADACINA / "beam_calculator"
REGISTRU = Path(__file__).resolve().parent / "functii_publice.json"
RAPORT = RADACINA / "docs" / "acoperire_functii.md"


def functii_publice() -> dict[str, tuple[str, int]]:
    """{„modul:Clasa.metoda” sau „modul:functie”: (fișier, prima linie a codului — decoratorul, dacă există)}."""
    out = {}
    for f in sorted(PACHET.rglob("*.py")):
        modul = ".".join(f.relative_to(RADACINA).with_suffix("").parts)
        arbore = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))

        def adauga(nod, prefix=""):
            if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)) and not nod.name.startswith("_"):
                linie = min([nod.lineno] + [d.lineno for d in nod.decorator_list])
                out[f"{modul}:{prefix}{nod.name}"] = (str(f.resolve()), linie)

        for nod in arbore.body:
            adauga(nod)
            if isinstance(nod, ast.ClassDef) and not nod.name.startswith("_"):
                for m in nod.body:
                    adauga(m, nod.name + ".")
    return out


class Profil:
    """Plugin pytest: notează (fișier, prima linie) pentru fiecare cod Python apelat din pachet."""

    def __init__(self):
        self.atinse: set[tuple[str, int]] = set()
        self._coduri: set = set()

    def _p(self, frame, event, arg):
        if event == "call":
            self._coduri.add(frame.f_code)

    def pytest_sessionstart(self, session):
        threading.setprofile(self._p)
        sys.setprofile(self._p)

    def pytest_sessionfinish(self, session, exitstatus):
        sys.setprofile(None)
        threading.setprofile(None)
        pachet = str(PACHET.resolve()).lower()
        for c in self._coduri:
            fisier = str(Path(c.co_filename).resolve())
            if fisier.lower().startswith(pachet):
                self.atinse.add((fisier.lower(), c.co_firstlineno))


def ruleaza_testele(argumente: list[str]) -> tuple[int, set[tuple[str, int]]]:
    import pytest
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    profil = Profil()
    # testul regulii citește registrul pe care rularea de față abia îl scrie (și pe care îl verifică main, mai strict)
    regula = RADACINA / "tests" / "test_regula_functii_noi.py"
    cod = pytest.main(["-q", "-p", "no:cacheprovider", str(RADACINA / "tests"), f"--ignore={regula}", *argumente],
                      plugins=[profil])
    return int(cod), profil.atinse


def raport(functii: dict, atinse_: dict[str, bool], cod_teste: int) -> str:
    pe_module: dict[str, list[str]] = {}
    for nume in functii:
        pe_module.setdefault(nume.split(":")[0], []).append(nume)
    total, bune = len(functii), sum(atinse_.values())
    r = ["# Acoperirea pe funcții", "",
         "Generat de `python -X utf8 tests/acoperire_functii.py` (toate testele, inclusiv cele pe instantaneele "
         "ETABS locale; fără testele live, care cer `--etabs-live`). Funcție publică = funcție de modul sau metodă "
         "a unei clase de modul, fără „_” la început. „Atinsă” = apelată măcar o dată de un test; nu spune că "
         "rezultatul ei e verificat.", "",
         f"Testele au ieșit cu codul {cod_teste}. Funcții publice atinse: **{bune} / {total}** "
         f"({100 * bune / max(total, 1):.0f} %).", "",
         "| modul | atinse | total | neatinse |", "|---|---:|---:|---|"]
    for modul, nume in sorted(pe_module.items()):
        lipsa = [n.split(":")[1] for n in nume if not atinse_[n]]
        r.append(f"| `{modul}` | {len(nume) - len(lipsa)} | {len(nume)} | "
                 f"{', '.join(f'`{x}`' for x in lipsa) or '—'} |")
    return "\n".join(r) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--actualizeaza", action="store_true", help="scrie registrul tests/functii_publice.json")
    ap.add_argument("--accepta-netestate", action="store_true",
                    help="cu --actualizeaza: acceptă și funcțiile noi (sau pierdute) neatinse de teste")
    ap.add_argument("pytest", nargs="*", help="argumente suplimentare pentru pytest (după --)")
    a = ap.parse_args(argv)

    functii = functii_publice()
    cod, atinse = ruleaza_testele(a.pytest)
    stare = {n: (f.lower(), l) in atinse for n, (f, l) in functii.items()}
    RAPORT.write_text(raport(functii, stare, cod), encoding="utf-8")
    print(f"\nFuncții publice atinse de teste: {sum(stare.values())} / {len(stare)} → {RAPORT}")

    vechi = json.loads(REGISTRU.read_text(encoding="utf-8")) if REGISTRU.exists() else {}
    noi_netestate = sorted(n for n in stare if n not in vechi and not stare[n])
    pierdute = sorted(n for n in stare if vechi.get(n) and not stare[n])
    for titlu, lista in (("Funcții publice noi, neatinse de niciun test", noi_netestate),
                         ("Funcții atinse înainte, acum neatinse", pierdute)):
        if lista:
            print(f"\n{titlu}:\n  " + "\n  ".join(lista))
    if not a.actualizeaza:
        return 0
    if cod != 0:
        print("Testele nu trec: registrul nu se actualizează.")
        return 1
    if (noi_netestate or pierdute) and not a.accepta_netestate:
        print("\nScrie teste pentru ele (sau, ca excepție motivată, --accepta-netestate). Registrul nu s-a schimbat.")
        return 1
    REGISTRU.write_text(json.dumps(dict(sorted(stare.items())), ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    print(f"Registru actualizat: {REGISTRU}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(RADACINA))
    raise SystemExit(main())
