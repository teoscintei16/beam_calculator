"""Captura instantaneelor ETABS pentru teste (rulează doar cu ETABS deschis și analizat).

    python tests/captura_etabs.py --seism "906.ENVE TOT" --grav "900.GS" --etaj P --caz P:B277,B276,B271 ...

Pentru fiecare captură:
- rulează comenzile CLI de citire (model, grinda, lanturi, importa, reciteste) printr-un `Inregistrator`, care
  notează toate apelurile COM și răspunsurile lor;
- citește separat, direct prin COM și fără codul programului, etalonul: geometria barelor de pe etajele capturate
  și eforturile brute (M3, V2, P, T) pe stații din cele două combinații.

Rezultatul se scrie în tests/date_etabs_locale/<nume>.json. Folderul e ignorat de Git: datele vin dintr-un proiect
real și nu se publică. Testele care le folosesc se omit când folderul lipsește.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

RADACINA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADACINA))
sys.path.insert(0, str(RADACINA / "tests"))

from etabs_inregistrare import Inregistrator, stare_initiala  # noqa: E402

DOSAR = RADACINA / "tests" / "date_etabs_locale"
KN_M_C = 6


def etalon(sap, etaje: list[str], combinatii: list[str]) -> dict:
    """Citire minimală, independentă de program: bare, secțiuni, offseturi, eforturi brute. Restaurează starea."""
    initial = stare_initiala(sap)
    setup = sap.Results.Setup
    out = {"etaje_model": list(sap.Story.GetNameList()[1]), "combinatii_model": list(sap.RespCombo.GetNameList()[1]),
           "fisier": sap.GetModelFilename(True), "bare": {}, "sectiuni": {}, "eforturi": {}, "pereti": {}}
    try:
        sap.SetPresentUnits(KN_M_C)
        for etaj in etaje:
            for n in sap.FrameObj.GetNameListOnStory(etaj)[1]:
                eticheta, etaj_bara = sap.FrameObj.GetLabelFromName(n)[:2]
                sectiune = sap.FrameObj.GetSection(n)[0]
                p1, p2 = sap.FrameObj.GetPoints(n, "", "")[:2]
                ci = list(sap.PointObj.GetCoordCartesian(p1, 0, 0, 0)[:3])
                cj = list(sap.PointObj.GetCoordCartesian(p2, 0, 0, 0)[:3])
                if sectiune not in out["sectiuni"]:
                    r = sap.PropFrame.GetRectangle(sectiune, "", "", 0, 0, 0, "", "")
                    out["sectiuni"][sectiune] = {"h": r[2], "b": r[3], "dreptunghi": r[-1] == 0}
                out["bare"][n] = {"eticheta": eticheta, "etaj": etaj_bara, "sectiune": sectiune, "ci": ci, "cj": cj,
                                  "orientare": sap.FrameObj.GetDesignOrientation(n)[0],
                                  "offset": list(sap.FrameObj.GetEndLengthOffset(n, False, 0, 0, 0)[:4])}
                if out["bare"][n]["orientare"] == 1:  # stâlp: axa locală 2 rotită cu unghiul din ETABS
                    out["bare"][n]["unghi"] = sap.FrameObj.GetLocalAxes(n)[0]
            out["pereti"].update(_pereti(sap, etaj))
        grinzi = [n for n, b in out["bare"].items() if b["orientare"] == 2]
        for combo in combinatii:
            setup.DeselectAllCasesAndCombosForOutput()
            assert setup.SetComboSelectedForOutput(combo, True) == 0, combo
            for n in grinzi:
                r = sap.Results.FrameForce(n, 0, 0, [], [], [], [], [], [], [], [], [], [], [], [], [])
                out["eforturi"].setdefault(n, {})[combo] = [
                    {"statie": r[2][i], "element": r[3][i], "pas": r[6][i], "P": r[8][i], "V2": r[9][i],
                     "T": r[11][i], "M3": r[13][i]} for i in range(r[0])]
    finally:
        setup.DeselectAllCasesAndCombosForOutput()
        for c, v in initial.combo.items():
            if v:
                setup.SetComboSelectedForOutput(c, True)
        for c, v in initial.caz.items():
            if v:
                setup.SetCaseSelectedForOutput(c, True)
        sap.SetPresentUnits(initial.unitati)
    return out


def _pereti(sap, etaj: str) -> dict:
    """Pereții etajului (obiecte de suprafață cu orientarea de proiectare „perete”): colțuri și grosime."""
    out, grosimi = {}, {}
    for n in sap.AreaObj.GetNameListOnStory(etaj)[1]:
        if sap.AreaObj.GetDesignOrientation(n)[0] != 1:
            continue
        prop = sap.AreaObj.GetProperty(n)[0]
        if prop not in grosimi:
            grosimi[prop] = sap.PropArea.GetWall(prop)[3]
        puncte = sap.AreaObj.GetPoints(n)[1]
        out[n] = {"eticheta": sap.AreaObj.GetLabelFromName(n)[0], "etaj": etaj, "proprietate": prop,
                  "grosime": grosimi[prop], "puncte": [list(sap.PointObj.GetCoordCartesian(p, 0, 0, 0)[:3])
                                                         for p in puncte]}
    return out


def ruleaza_cli(argv: list[str]) -> tuple[int, object]:
    from beam_calculator import cli
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cod = cli.main([*map(str, argv), "--json"])
    text = buf.getvalue()
    return cod, (json.loads(text) if text.strip() else None)


def captureaza(nume: str, seism: str, grav: str, etaje: list[str], cazuri: list[tuple[str, list[str]]],
               pid: int | None = None) -> Path:
    from beam_calculator.etabs import conexiune

    sap = conexiune.ataseaza(pid)
    inreg = Inregistrator(sap)
    original = conexiune.ataseaza
    conexiune.ataseaza = lambda pid=None: inreg
    comenzi = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            def pas(*argv):
                cod, iesire = ruleaza_cli(list(argv))
                comenzi.append({"argv": [str(a).replace(tmp, "<tmp>") for a in argv], "cod": cod})
                if cod != 0:
                    raise RuntimeError(f"{argv}: cod {cod}, {iesire}")
                return iesire

            pas("etabs", "model")
            for etaj in etaje:
                pas("etabs", "lanturi", etaj, "--toate", "--doar-stalpi-pereti", "--perete-max", "1")
                if _qt():
                    pas("etabs", "schita", etaj, "-o", Path(tmp) / f"schita_{etaj}.png",
                        "--doar-stalpi-pereti", "--perete-max", "1")
                cale = Path(tmp) / f"toate_{etaj}.grinzi"
                pas("proiect", "nou", cale, "--seism", seism, "--grav", grav)
                pas("etabs", "importa", cale, etaj, "--toate", "--doar-stalpi-pereti", "--perete-max", "1")
            for i, (etaj, bare) in enumerate(cazuri):
                for b in bare:
                    pas("etabs", "grinda", b, etaj, "--seism", seism, "--grav", grav)
                cale = Path(tmp) / f"caz_{i}.grinzi"
                pas("proiect", "nou", cale, "--seism", seism, "--grav", grav)
                pas("etabs", "importa", cale, etaj, *bare, "--doar-stalpi-pereti", "--perete-max", "1")
                pas("etabs", "reciteste", cale)
    finally:
        conexiune.ataseaza = original

    toate_etajele = sorted({*etaje, *(e for e, _ in cazuri)})
    date = {"format": 1, "seism": seism, "grav": grav, "etaje": etaje,
            "cazuri": [{"etaj": e, "bare": b} for e, b in cazuri], "comenzi": comenzi,
            "jurnal": inreg.jurnal(), "etalon": etalon(sap, toate_etajele, [seism, grav])}
    DOSAR.mkdir(exist_ok=True)
    tinta = DOSAR / f"{nume}.json"
    tinta.write_text(json.dumps(date, ensure_ascii=False), encoding="utf-8")
    return tinta


def _qt() -> bool:
    try:
        import PySide6  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--nume", default="instantaneu")
    p.add_argument("--seism", required=True)
    p.add_argument("--grav", required=True)
    p.add_argument("--etaj", action="append", default=[], help="etaj importat complet (--toate); se poate repeta")
    p.add_argument("--caz", action="append", default=[], metavar="ETAJ:B1,B2", help="lanț importat după etichete")
    p.add_argument("--pid", type=int)
    a = p.parse_args()
    cazuri = []
    for c in a.caz:
        etaj, _, bare = c.partition(":")
        cazuri.append((etaj, [b for b in bare.split(",") if b]))
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    tinta = captureaza(a.nume, a.seism, a.grav, a.etaj, cazuri, a.pid)
    print(f"Instantaneu: {tinta} ({tinta.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
