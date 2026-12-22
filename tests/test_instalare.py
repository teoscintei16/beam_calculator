"""Programul în Windows: scurtăturile și registrul, într-o cheie de probă, și ce intră în instalator."""

from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path, PurePosixPath

import pytest

if sys.platform != "win32":
    pytest.skip("numai pe Windows", allow_module_level=True)

import winreg

from beam_calculator.desktop import instalare

RADACINA = Path(__file__).resolve().parents[1]


@pytest.fixture
def software():
    cheie = rf"Software\GrinziProba-{uuid.uuid4().hex}"
    yield cheie
    instalare._sterge(cheie)


@pytest.fixture
def folder(tmp_path):
    f = tmp_path / "Program ș"
    f.mkdir()
    (f / "Grinzi.exe").write_bytes(b"x" * 4096)
    return f


def _exista(cheie: str) -> bool:
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, cheie).Close()
        return True
    except OSError:
        return False


def _tinta(scurtatura: Path) -> str:
    from comtypes.client import CreateObject
    from comtypes.persist import IPersistFile
    from comtypes.shelllink import IShellLinkW, ShellLink
    s = CreateObject(ShellLink, interface=IShellLinkW)
    s.QueryInterface(IPersistFile).Load(str(scurtatura), 0)
    return s.GetPath(0)


def test_inregistrarea_si_scoaterea(software, folder, tmp_path):
    legaturi = [tmp_path / "Meniu Start" / "Grinzi.lnk", tmp_path / "Grinzi.lnk"]
    instalare.inregistreaza(folder, "1.2.3", legaturi, software=software)
    assert [_tinta(x) for x in legaturi] == [str(folder / "Grinzi.exe")] * 2
    assert instalare.ID_APLICATIE.encode("utf-16-le") in legaturi[0].read_bytes()
    lista = rf"{software}\{instalare.DEZINSTALARE}"
    assert instalare._citeste(lista, "DisplayVersion") == "1.2.3"
    assert instalare._citeste(lista, "EstimatedSize") == 4
    assert instalare._citeste(rf"{software}\Classes\.grinzi") == instalare.TIP_FISIER
    assert instalare._citeste(rf"{software}\Classes\{instalare.TIP_FISIER}\shell\open\command") == f'"{folder}\\Grinzi.exe" "%1"'

    instalare.scoate(legaturi, software=software)
    assert not any(x.exists() for x in legaturi)
    assert not any(_exista(rf"{software}\{k}") for k in (instalare.DEZINSTALARE, r"Classes\.grinzi",
                                                          rf"Classes\{instalare.TIP_FISIER}"))
    instalare.scoate(legaturi, software=software)  # a doua oară nu are ce scoate


def test_fisierele_legate_de_alt_program_raman_asa(software, folder):
    instalare.inregistreaza(folder, "1", [], fisiere=False, software=software)
    assert instalare._citeste(rf"{software}\Classes\.grinzi") is None
    instalare._scrie(rf"{software}\Classes\.grinzi", {"": "Alt.Program"})
    instalare.scoate([], software=software)
    assert instalare._citeste(rf"{software}\Classes\.grinzi") == "Alt.Program"


def test_scurtaturile_si_componenta_windows_se_gasesc():
    assert [x.name for x in instalare.scurtaturi()] == ["Grinzi.lnk"] * 2
    assert all(x.parent.is_dir() for x in instalare.scurtaturi())
    assert isinstance(instalare.webview2_instalat(), bool)
    instalare.identifica_procesul()


@pytest.mark.parametrize(("argumente", "legaturi", "fisiere"), [([], 2, True), (["--fara-desktop", "--fara-fisiere"], 1, False)])
def test_comanda_instalatorului(monkeypatch, tmp_path, argumente, legaturi, fisiere):
    apeluri = []
    monkeypatch.setattr(instalare, "inregistreaza", lambda *a: apeluri.append(a))
    monkeypatch.setattr(instalare, "scoate", lambda x: apeluri.append(tuple(x)))
    assert instalare.main(["inregistreaza", str(tmp_path), *argumente]) == 0
    folder, _, cai, cu_fisiere = apeluri[0]
    assert (folder, len(cai), cu_fisiere) == (tmp_path.resolve(), legaturi, fisiere)
    assert instalare.main(["scoate", str(tmp_path)]) == 0
    assert len(apeluri[1]) == 2


# ---------------------------------------------------------------- scriptul de construire


@pytest.fixture(scope="module")
def construieste():
    pytest.importorskip("packaging")
    spec = importlib.util.spec_from_file_location("construieste", RADACINA / "instalare" / "construieste.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_cerintele_vin_din_pyproject(construieste):
    cerinte = " ".join(construieste.cerinte())
    assert all(x in cerinte for x in ("pywebview", "comtypes", "mcp", "PySide6"))
    assert construieste.versiune().count(".") == 2


@pytest.mark.parametrize(("cale", "intra"), [
    ("numpy/__init__.py", True), ("PySide6/QtCore.pyd", True), ("PySide6/Qt6Widgets.dll", True),
    ("PySide6/pyside6.abi3.dll", True), ("PySide6/plugins/platforms/qwindows.dll", True),
    ("PySide6/Qt6WebEngineCore.dll", False), ("PySide6/Qt6Quick.dll", False), ("PySide6/translations/qt_ro.qm", False),
    ("PySide6/plugins/multimedia/x.dll", False), ("PySide6/designer.exe", False)])
def test_din_qt_intra_numai_ce_se_foloseste(construieste, cale, intra):
    assert construieste._din_qt(PurePosixPath(cale)) is intra


def test_numele_din_folderul_programului_sunt_aceleasi_peste_tot(construieste):
    """Instalatorul șterge și înlocuiește numai aceste nume; construirea trebuie să le facă exact pe ele."""
    cs = (RADACINA / "instalare" / "fisiere.cs").read_text(encoding="utf-8")
    py = (RADACINA / "instalare" / "construieste.py").read_text(encoding="utf-8")
    for nume in ("python", "program", "Grinzi.exe", "Dezinstaleaza.exe"):
        assert f'"{nume}"' in cs and f'"{nume}"' in py
