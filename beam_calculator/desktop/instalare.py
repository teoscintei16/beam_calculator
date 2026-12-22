"""Ce știe Windows despre programul instalat: scurtăturile, fișierele `*.grinzi` și lista de aplicații.

Totul numai pentru utilizatorul curent, deci fără drepturi de administrator. Instalatorul (`instalare/instalator.cs`)
copiază fișierele, apoi cheamă `python -m beam_calculator.desktop.instalare inregistreaza <folder>`.
"""

from __future__ import annotations

import argparse
import ctypes
import winreg
from collections.abc import Iterable
from pathlib import Path

ID_APLICATIE = "Grinzi"  # aceeași pe fereastră și pe scurtătură: așa merge fixarea pe bara de activități
TIP_FISIER = "Grinzi.Proiect"
SOFTWARE = "Software"
DEZINSTALARE = r"Microsoft\Windows\CurrentVersion\Uninstall\Grinzi"
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
CSIDL_PROGRAME, CSIDL_DESKTOP = 0x02, 0x10


def webview2_instalat() -> bool:
    """Componenta Windows în care se desenează fereastra; pe Windows 10 și 11 la zi există deja."""
    for radacina, cale in ((winreg.HKEY_CURRENT_USER, WEBVIEW2), (winreg.HKEY_LOCAL_MACHINE, WEBVIEW2),
                           (winreg.HKEY_LOCAL_MACHINE, rf"WOW6432Node\{WEBVIEW2}")):
        try:
            with winreg.OpenKey(radacina, rf"{SOFTWARE}\{cale}") as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def identifica_procesul() -> None:
    """Fereastra apare pe bara de activități ca „Grinzi”, nu ca Python."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APLICATIE)


def _folder_windows(csidl: int) -> Path:
    cale = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, cale)
    return Path(cale.value)


def scurtaturi() -> list[Path]:
    """Meniul Start și desktopul, în ordinea aceasta."""
    return [_folder_windows(c) / "Grinzi.lnk" for c in (CSIDL_PROGRAME, CSIDL_DESKTOP)]


def scrie_scurtatura(cale: Path, tinta: Path) -> None:
    """Scurtătură spre `tinta`, cu identitatea programului pe ea."""
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
    from comtypes.client import CreateObject
    from comtypes.persist import IPersistFile
    from comtypes.shelllink import IShellLinkW, ShellLink

    class Cheie(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", ctypes.c_ulong)]

    class Valoare(ctypes.Structure):  # PROPVARIANT cu un text
        _fields_ = [("vt", ctypes.c_ushort), ("rezervat", ctypes.c_ushort * 3), ("text", ctypes.c_wchar_p),
                    ("rest", ctypes.c_void_p)]

    class IPropertyStore(IUnknown):
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], ctypes.POINTER(ctypes.c_ulong), "n")),
            COMMETHOD([], HRESULT, "GetAt", (["in"], ctypes.c_ulong, "i"), (["out"], ctypes.POINTER(Cheie), "k")),
            COMMETHOD([], HRESULT, "GetValue", (["in"], ctypes.POINTER(Cheie), "k"),
                      (["out"], ctypes.POINTER(Valoare), "v")),
            COMMETHOD([], HRESULT, "SetValue", (["in"], ctypes.POINTER(Cheie), "k"),
                      (["in"], ctypes.POINTER(Valoare), "v")),
            COMMETHOD([], HRESULT, "Commit"),
        ]

    comtypes.CoInitialize()
    s = CreateObject(ShellLink, interface=IShellLinkW)
    s.SetPath(str(tinta))
    s.SetWorkingDirectory(str(Path.home()))
    s.SetDescription("Calculul grinzilor din beton armat")
    proprietati = s.QueryInterface(IPropertyStore)
    cheie = Cheie(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)  # System.AppUserModel.ID
    proprietati.SetValue(cheie, Valoare(vt=31, text=ID_APLICATIE))  # VT_LPWSTR
    proprietati.Commit()
    cale.parent.mkdir(parents=True, exist_ok=True)
    s.QueryInterface(IPersistFile).Save(str(cale), True)


def _scrie(cheie: str, valori: dict[str, str | int]) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, cheie) as k:
        for nume, v in valori.items():
            winreg.SetValueEx(k, nume, 0, winreg.REG_DWORD if isinstance(v, int) else winreg.REG_SZ, v)


def _citeste(cheie: str, nume: str = "") -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cheie) as k:
            return winreg.QueryValueEx(k, nume)[0]
    except OSError:
        return None


def _sterge(cheie: str) -> None:
    """Șterge cheia cu tot ce are sub ea; una care lipsește nu e o eroare."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cheie) as k:
            copii = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return
    for c in copii:
        _sterge(rf"{cheie}\{c}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, cheie)


def _anunta_windows() -> None:
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED


def inregistreaza(folder: Path, versiune: str, legaturi: Iterable[Path], fisiere: bool = True,
                  software: str = SOFTWARE) -> None:
    """Scurtăturile date, programul în lista de aplicații și, la cerere, deschiderea fișierelor `*.grinzi`."""
    program, scoate_ = folder / "Grinzi.exe", folder / "Dezinstaleaza.exe"
    for cale in legaturi:
        scrie_scurtatura(cale, program)
    marime = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) // 1024
    _scrie(rf"{software}\{DEZINSTALARE}", {
        "DisplayName": "Grinzi", "DisplayVersion": versiune, "DisplayIcon": str(program), "InstallLocation": str(folder),
        "UninstallString": f'"{scoate_}"', "QuietUninstallString": f'"{scoate_}" /tacut', "EstimatedSize": marime,
        "NoModify": 1, "NoRepair": 1})
    if fisiere:
        tip = rf"{software}\Classes\{TIP_FISIER}"
        _scrie(tip, {"": "Proiect Grinzi"})
        _scrie(rf"{tip}\DefaultIcon", {"": f'"{program}",0'})
        _scrie(rf"{tip}\shell\open\command", {"": f'"{program}" "%1"'})
        _scrie(rf"{software}\Classes\.grinzi", {"": TIP_FISIER})
    _anunta_windows()


def scoate(legaturi: Iterable[Path], software: str = SOFTWARE) -> None:
    """Anulează `inregistreaza`. Setările și proiectele utilizatorului rămân."""
    for cale in legaturi:
        cale.unlink(missing_ok=True)
    _sterge(rf"{software}\{DEZINSTALARE}")
    _sterge(rf"{software}\Classes\{TIP_FISIER}")
    if _citeste(rf"{software}\Classes\.grinzi") == TIP_FISIER:  # altfel fișierele au fost legate de alt program
        _sterge(rf"{software}\Classes\.grinzi")
    _anunta_windows()


def main(argv: list[str] | None = None) -> int:
    from ..aplicatie.operatii.aplicatie import versiune
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("actiune", choices=("inregistreaza", "scoate"))
    p.add_argument("folder", type=Path)
    p.add_argument("--fara-desktop", action="store_true")
    p.add_argument("--fara-fisiere", action="store_true", help="*.grinzi rămâne cum e")
    a = p.parse_args(argv)
    meniu, desktop = scurtaturi()
    if a.actiune == "scoate":
        scoate((meniu, desktop))
    else:
        inregistreaza(a.folder.resolve(), versiune(), [meniu] if a.fara_desktop else [meniu, desktop], not a.fara_fisiere)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
