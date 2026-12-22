"""Construiește instalatorul: `python instalare/construieste.py` → `instalare/iesire/Grinzi-<versiune>.exe`.

În el intră Python-ul cu care rulează scriptul, pachetele din `EXTRA` cu tot ce cer ele și programul. Nu descarcă
nimic: ia fișierele de pe acest calculator și compilează părțile C# cu compilatorul din Windows. Programul instalat
rămâne un Python obișnuit, deci procesele paralele, chestionarul și serverul MCP merg ca în dezvoltare.
"""

from __future__ import annotations

import argparse
import compileall
import py_compile
import re
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Iterator
from importlib import metadata
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

AICI = Path(__file__).resolve().parent
RADACINA = AICI.parent
PACHET = RADACINA / "beam_calculator"
IESIRE = AICI / "iesire"
PICTOGRAMA = PACHET / "desktop" / "grinzi.ico"
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")

EXTRA = ("interfata", "etabs", "mcp", "chestionar")  # din pyproject.toml; scoate de aici ce nu vrei în instalator

# din Python nu se copiază ce nu folosește programul
FARA_DIN_LIB = {"site-packages", "test", "tkinter", "idlelib", "lib2to3", "ensurepip", "turtledemo", "venv", "pydoc_data"}
FARA_DLL = re.compile(r"(?i)^(tcl|tk|_tkinter|_test|_ctypes_test|.*_d\.)|\.(ico|pdb)$")
FARA_FOLDERE = {"__pycache__", "tests", "testing/tests"}
# din Qt se iau numai modulele chestionarului; restul (motorul web, 3D, media) ar tripla instalatorul
FARA_PACHETE = {"pyside6-addons", "pyside6-webengine", "pyside6-pdf"}
QT = ("Core", "Gui", "Widgets", "Svg", "SvgWidgets")
QT_PLUGINURI = ("platforms", "styles", "imageformats", "iconengines")

PTH = ".\nDLLs\nLib\n..\\program\nimport site\n"


def versiune() -> str:
    return re.search(r'(?m)^version = "(.+)"', (RADACINA / "pyproject.toml").read_text(encoding="utf-8")).group(1)


def cerinte() -> list[str]:
    """Cerințele grupelor `EXTRA`, așa cum sunt scrise în pyproject.toml."""
    text = (RADACINA / "pyproject.toml").read_text(encoding="utf-8")
    grupe = [re.search(rf"(?m)^{e} = \[(.*?)\]", text).group(1) for e in EXTRA]
    return [x for g in grupe for x in re.findall(r'"([^"]+)"', g)]


def pachete() -> dict[str, metadata.Distribution]:
    """Pachetele cerute și tot ce cer ele, din mediul în care rulează scriptul."""
    gasite: dict[str, metadata.Distribution] = {}
    de_vazut = [Requirement(c) for c in cerinte()]
    while de_vazut:
        c = de_vazut.pop()
        nume = canonicalize_name(c.name)
        if nume in gasite or nume in FARA_PACHETE or (c.marker and not c.marker.evaluate({"extra": ""})):
            continue
        try:
            gasite[nume] = metadata.distribution(nume)
        except metadata.PackageNotFoundError:
            raise SystemExit(f'Lipsește „{nume}”. Instalează întâi: python -m pip install -e ".[{",".join(EXTRA)}]"') from None
        de_vazut += [Requirement(r) for r in gasite[nume].requires or []]
    return gasite


def _din_qt(f: PurePosixPath) -> bool:
    """Ce rămâne din PySide6: modulele din `QT`, bibliotecile de care depind și pluginurile lor."""
    if f.parts[0] != "PySide6":
        return True
    if len(f.parts) > 2:
        return f.parts[1] == "plugins" and f.parts[2] in QT_PLUGINURI
    baza = f.name.split(".")[0]
    if f.suffix == ".pyd":
        return baza.removeprefix("Qt") in QT
    if f.suffix == ".dll":
        return baza.removeprefix("Qt6") in QT or baza.lower().startswith(("pyside6", "msvcp", "vcruntime", "concrt"))
    return f.suffix == ".py"


def fisiere_pachet(d: metadata.Distribution) -> Iterator[tuple[Path, PurePosixPath]]:
    """Fișierele unui pachet: (de unde, calea în site-packages)."""
    for f in d.files or []:
        cale = PurePosixPath(f.as_posix())
        if ".." in cale.parts or FARA_FOLDERE & set(cale.parts[:-1]) or cale.suffix in (".pyi", ".pyc", ".pdb", ".jar"):
            continue
        sursa = Path(d.locate_file(f))
        if _din_qt(cale) and sursa.is_file():
            yield sursa, cale


def _copiaza(sursa: Path, tinta: Path) -> None:
    tinta.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sursa, tinta)


def copiaza_python(tinta: Path) -> None:
    baza = Path(sys.base_prefix)
    for f in [*baza.glob("*.dll"), baza / "python.exe", baza / "pythonw.exe", baza / "LICENSE.txt"]:
        _copiaza(f, tinta / f.name)
    for f in (baza / "DLLs").iterdir():
        if not FARA_DLL.search(f.name):
            _copiaza(f, tinta / "DLLs" / f.name)
    shutil.copytree(baza / "Lib", tinta / "Lib",
                    ignore=lambda d, nume: {n for n in nume if n == "__pycache__" or (Path(d) == baza / "Lib" and n in FARA_DIN_LIB)})
    # cu acest fișier, Python-ul copiat nu mai citește registrul, variabilele sau pachetele altui Python
    (tinta / f"python{sys.version_info.major}{sys.version_info.minor}._pth").write_text(PTH, encoding="utf-8")


def copiaza_programul(folder: Path, v: str) -> None:
    pagina = PACHET / "desktop" / "pagina" / "index.html"
    if not pagina.is_file():
        raise SystemExit("Lipsește pagina construită: în „interfata”, rulează npm run build.")
    shutil.copytree(PACHET, folder / "program" / "beam_calculator", ignore=shutil.ignore_patterns("__pycache__"))
    pachete_py = folder / "python" / "Lib" / "site-packages"
    for d in pachete().values():
        for sursa, cale in fisiere_pachet(d):
            _copiaza(sursa, pachete_py / cale)
    info = pachete_py / f"beam_calculator-{v}.dist-info"  # de aici își află programul versiunea
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: beam_calculator\nVersion: {v}\n", encoding="utf-8")


def compileaza_python(folder: Path) -> None:
    """Fișierele .pyc se fac acum: programul instalat nu scrie în folderul lui. Fără dată, ca arhivarea să nu le strice."""
    compileall.compile_dir(folder, quiet=2, workers=4, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


def compileaza_cs(iesire: Path, surse: list[str], v: str, *optiuni: str) -> None:
    info = iesire.parent / "versiune.cs"
    info.write_text(f'using System.Reflection;\n[assembly: AssemblyTitle("Grinzi")]\n[assembly: AssemblyProduct("Grinzi")]\n'
                    f'[assembly: AssemblyVersion("{v}.0")]\n[assembly: AssemblyFileVersion("{v}.0")]\n', encoding="utf-8")
    r = subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize", "/codepage:65001", "/utf8output",
                        f"/win32icon:{PICTOGRAMA}", f"/win32manifest:{AICI / 'setup.manifest'}",
                        "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", "/r:System.IO.Compression.dll",
                        "/r:System.IO.Compression.FileSystem.dll", f"/out:{iesire}", *optiuni,
                        str(info), *[str(AICI / s) for s in surse]], capture_output=True, encoding="utf-8")
    info.unlink()
    if r.returncode:
        raise SystemExit(f"{iesire.name}: compilarea C# a eșuat.\n{r.stdout}")


def verifica(folder: Path) -> None:
    """Pornește Python-ul copiat, izolat, și încarcă tot ce folosește programul."""
    cod = ("import beam_calculator.desktop.fereastra as f, webview, clr, comtypes.client, numpy, pandas; "
           "from beam_calculator.aplicatie import registru; from beam_calculator.aplicatie.operatii.aplicatie import versiune; "
           "assert f.PAGINA.is_file(); print(versiune(), len(registru.incarca()), 'operații')")
    if "mcp" in EXTRA:
        cod += "; import beam_calculator.server_mcp"
    if "chestionar" in EXTRA:
        cod += "; import PySide6.QtWidgets, PySide6.QtSvg, matplotlib.pyplot"
    r = subprocess.run([str(folder / "python" / "python.exe"), "-B", "-X", "utf8", "-c", cod], capture_output=True, encoding="utf-8",
                       cwd=folder)
    if r.returncode:
        raise SystemExit(f"Programul copiat nu pornește:\n{r.stderr}")
    print("Verificat:", r.stdout.strip())


def arhiveaza(folder: Path, zip_: Path) -> None:
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder).as_posix())


def construieste(iesire: Path) -> Path:
    v = versiune()
    folder, zip_ = iesire / "Grinzi", iesire / "continut.zip"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    copiaza_python(folder / "python")
    copiaza_programul(folder, v)
    compileaza_python(folder)
    verifica(folder)
    compileaza_cs(folder / "Grinzi.exe", ["lansator.cs"], v)
    surse = ["instalator.cs", "fisiere.cs"]
    compileaza_cs(folder / "Dezinstaleaza.exe", surse, v)
    arhiveaza(folder, zip_)
    instalator = iesire / f"Grinzi-{v}.exe"
    compileaza_cs(instalator, surse, v, f"/resource:{zip_},continut.zip")
    zip_.unlink()
    return instalator


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--iesire", type=Path, default=IESIRE, help="folderul în care se construiește")
    f = construieste(p.parse_args(argv).iesire.resolve())
    print(f"{f}  ({f.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
