"""Acoperirea pe funcții: ce funcții publice ale programului nu sunt atinse de niciun test.

    python -X utf8 tests/acoperire_functii.py                  # rulează testele, scrie docs/acoperire_functii.md
    python -X utf8 tests/acoperire_functii.py --actualizeaza   # … și actualizează registrul tests/functii_publice.json

Fără pachete suplimentare (fără `coverage`): testele rulează în câteva procese (`--procese`), fiecare cu
`sys.settrace`, care notează fiecare funcție Python apelată (și cele apelate de Qt). Funcție publică = funcție
de modul sau metodă a unei clase de modul, al cărei nume (și al clasei) nu începe cu „_”; metodele unui
`Protocol` nu au cod, deci nu se numără.

Regula pentru funcțiile noi (verificată la fiecare rulare de `tests/test_regula_functii_noi.py`): orice funcție
publică nouă trebuie să apară în registru, iar `--actualizeaza` o adaugă numai dacă un test o atinge. Tot aici,
o funcție care era atinsă de teste și nu mai e oprește actualizarea. Excepțiile se acceptă explicit cu
`--accepta-netestate` (de exemplu funcțiile care cer ETABS deschis) și rămân marcate în registru ca netestate.
Pe un calculator fără instantaneele ETABS locale, testele lor se sar: funcțiile atinse numai de ele își păstrează
starea din registru, iar raportul le numără.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

RADACINA = Path(__file__).resolve().parent.parent
PACHET = RADACINA / "beam_calculator"
REGISTRU = Path(__file__).resolve().parent / "functii_publice.json"
RAPORT = RADACINA / "docs" / "acoperire_functii.md"
INSTANTANEE = RADACINA / "tests" / "date_etabs_locale"  # din proiecte reale, numai pe unele calculatoare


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
            protocol = isinstance(nod, ast.ClassDef) and any(getattr(b, "id", "") == "Protocol" for b in nod.bases)
            if isinstance(nod, ast.ClassDef) and not nod.name.startswith("_") and not protocol:
                for m in nod.body:
                    adauga(m, nod.name + ".")
    return out


class Profil:
    """Plugin pytest: notează (fișier, prima linie) pentru fiecare funcție Python apelată din pachet."""

    def __init__(self):
        self.atinse: set[tuple[str, int]] = set()
        self._coduri: set = set()

    def _apel(self, frame, event, arg):
        self._coduri.add(frame.f_code)  # fără valoare întoarsă: liniile funcției nu se mai urmăresc, deci e rapid

    def pytest_sessionstart(self, session):
        threading.settrace(self._apel)
        sys.settrace(self._apel)

    def pytest_sessionfinish(self, session, exitstatus):
        sys.settrace(None)
        threading.settrace(None)
        pachet = str(PACHET.resolve()).lower()
        for c in self._coduri:
            fisier = str(Path(c.co_filename).resolve())
            if fisier.lower().startswith(pachet):
                self.atinse.add((fisier.lower(), c.co_firstlineno))


def ruleaza_partea(iesire: str, argumente: list[str]) -> int:
    """Un proces: testele date, cu funcțiile atinse scrise în `iesire`."""
    import pytest
    profil = Profil()
    cod = pytest.main(["-q", "-p", "no:cacheprovider", *argumente], plugins=[profil])
    Path(iesire).write_text(json.dumps(sorted(profil.atinse)), encoding="utf-8")
    return 0 if cod == pytest.ExitCode.NO_TESTS_COLLECTED else int(cod)


def ruleaza_testele(procese: int, argumente: list[str]) -> tuple[int, set[tuple[str, int]]]:
    """Toate testele, în grupe de fișiere rulate în paralel; codul e primul diferit de 0."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # testul regulii citește registrul pe care rularea de față abia îl scrie (și pe care îl verifică main, mai strict)
    fisiere = sorted((f for f in (RADACINA / "tests").rglob("test_*.py") if f.name != "test_regula_functii_noi.py"),
                     key=lambda f: -f.stat().st_size)
    numar = max(1, procese) * 3
    grupe = [g for i in range(numar) if (g := fisiere[i::numar])]
    with TemporaryDirectory() as director:
        def o_grupa(i: int) -> tuple[int, set[tuple[str, int]]]:
            iesire = Path(director) / f"{i}.json"
            r = subprocess.run([sys.executable, "-X", "utf8", __file__, "--parte", str(iesire), "--",
                                *map(str, grupe[i]), *argumente],
                               cwd=RADACINA, capture_output=True, text=True, encoding="utf-8", errors="replace")
            print(f"grupa {i + 1}/{len(grupe)}: {(r.stdout.strip().splitlines() or ['fără ieșire'])[-1]}", flush=True)
            if r.returncode or not iesire.exists():
                print(r.stdout[-6000:], r.stderr[-3000:], flush=True)
                return r.returncode or 1, set()
            return 0, {(f, l) for f, l in json.loads(iesire.read_text(encoding="utf-8"))}
        with ThreadPoolExecutor(max(1, procese)) as bazin:
            rezultate = list(bazin.map(o_grupa, range(len(grupe))))
    return next((c for c, _ in rezultate if c), 0), set().union(*(a for _, a in rezultate))


def raport(functii: dict, atinse_: dict[str, bool], cod_teste: int, pastrate: list[str]) -> str:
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
         *([f"Rulare fără instantaneele ETABS locale: {len(pastrate)} funcții sunt socotite atinse după registrul "
            f"anterior ({', '.join(f'`{n}`' for n in pastrate)}).", ""] if pastrate else []),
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
    ap.add_argument("--procese", type=int, default=4, help="câte procese de teste rulează odată (implicit 4)")
    ap.add_argument("--parte", metavar="JSON", help=argparse.SUPPRESS)  # folosit de script pentru procesele lui
    ap.add_argument("pytest", nargs="*", help="argumente suplimentare pentru pytest (după --)")
    a = ap.parse_args(argv)
    if a.parte:
        return ruleaza_partea(a.parte, a.pytest)

    functii = functii_publice()
    cod, atinse = ruleaza_testele(a.procese, a.pytest)
    stare = {n: (f.lower(), l) in atinse for n, (f, l) in functii.items()}
    vechi = json.loads(REGISTRU.read_text(encoding="utf-8")) if REGISTRU.exists() else {}
    pastrate = [] if INSTANTANEE.is_dir() else sorted(n for n in stare if vechi.get(n) and not stare[n])
    stare.update(dict.fromkeys(pastrate, True))
    RAPORT.write_text(raport(functii, stare, cod, pastrate), encoding="utf-8")
    print(f"\nFuncții publice atinse de teste: {sum(stare.values())} / {len(stare)} → {RAPORT}")
    if pastrate:
        print("Fără instantaneele ETABS locale, starea veche rămâne la:\n  " + "\n  ".join(pastrate))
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
