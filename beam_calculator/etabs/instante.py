"""Instanțele ETABS pornite, fără să atingă COM: procesele și ferestrele lor, prin Win32 (ctypes).

Citirea nu trece prin ETABS, deci nu deranjează o analiză în curs. Numele modelului vine din titlul ferestrei: două
modele din foldere diferite pot avea același nume, iar calea completă se știe abia după conectare
(`GetModelFilename()`).
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

EXECUTABIL = "etabs.exe"
_PROCESE = 0x00000002  # TH32CS_SNAPPROCESS
_INFORMATII = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
_INVALID = ctypes.c_void_p(-1).value


@dataclass(frozen=True)
class Instanta:
    pid: int
    versiune: str = ""  # „22.1.0.3172”; "" = necunoscută
    titlu: str = ""  # titlul ferestrei principale
    fisier: str = ""  # numele modelului, din titlu (fără folder și, de obicei, fără extensie); "" = necunoscut


class _Proces(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


def instante() -> list[Instanta]:
    """Instanțele ETABS pornite, după PID."""
    pids = procese(EXECUTABIL)
    titluri = _titluri(set(pids)) if pids else {}
    out = []
    for pid in pids:
        cale = _cale_executabil(pid)
        titlu = _titlu_principal(titluri.get(pid, []))
        out.append(Instanta(pid, versiune_fisier(cale) if cale else "", titlu, fisier_din_titlu(titlu)))
    return out


def fisier_din_titlu(titlu: str) -> str:
    """„ETABS Ultimate C 22.0.0 - Model  ” → „Model”: numele modelului, cum îl scrie ETABS (de obicei fără extensie;
    poate conține „ - ”). "" când nu e deschis un model salvat."""
    if " - " not in titlu:
        return ""
    nume = titlu.split(" - ", 1)[1].replace("/", "\\").rsplit("\\", 1)[-1].strip()
    return "" if nume.strip("()").lower() in ("", "untitled") else nume


def _titlu_principal(titluri: list[str]) -> str:
    return max([t for t in titluri if "ETABS" in t.upper()] or titluri, key=len, default="")


# ---------------------------------------------------------------- Win32


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Proces)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                             ctypes.POINTER(wintypes.DWORD)]
    return k


def procese(executabil: str) -> list[int]:
    """PID-urile proceselor cu acest nume de executabil (indiferent de majuscule)."""
    if sys.platform != "win32":
        return []
    k = _kernel32()
    lista = k.CreateToolhelp32Snapshot(_PROCESE, 0)
    if not lista or lista == _INVALID:
        raise OSError(ctypes.get_last_error(), "Lista proceselor nu a putut fi citită")
    pids = []
    try:
        p = _Proces(dwSize=ctypes.sizeof(_Proces))
        exista = k.Process32FirstW(lista, ctypes.byref(p))
        while exista:
            if p.szExeFile.lower() == executabil.lower():
                pids.append(int(p.th32ProcessID))
            exista = k.Process32NextW(lista, ctypes.byref(p))
    finally:
        k.CloseHandle(lista)
    return sorted(pids)


def _cale_executabil(pid: int) -> str:
    k = _kernel32()
    proces = k.OpenProcess(_INFORMATII, False, pid)
    if not proces:
        return ""
    try:
        n = wintypes.DWORD(1024)
        text = ctypes.create_unicode_buffer(n.value)
        return text.value if k.QueryFullProcessImageNameW(proces, 0, text, ctypes.byref(n)) else ""
    finally:
        k.CloseHandle(proces)


def versiune_fisier(cale: str) -> str:
    """„a.b.c.d” din resursa de versiune a executabilului, sau ""."""
    if sys.platform != "win32":
        return ""
    v = ctypes.WinDLL("version", use_last_error=True)
    v.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    v.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    v.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                 ctypes.POINTER(wintypes.UINT)]
    n = v.GetFileVersionInfoSizeW(cale, None)
    if not n:
        return ""
    date = ctypes.create_string_buffer(n)
    adresa, lungime = ctypes.c_void_p(), wintypes.UINT()
    if not (v.GetFileVersionInfoW(cale, 0, n, date)
            and v.VerQueryValueW(date, "\\", ctypes.byref(adresa), ctypes.byref(lungime)) and adresa.value):
        return ""
    # VS_FIXEDFILEINFO: dwSignature, dwStrucVersion, dwFileVersionMS, dwFileVersionLS, …
    _, _, sus, jos = (wintypes.DWORD * 4).from_address(adresa.value)
    return f"{sus >> 16}.{sus & 0xFFFF}.{jos >> 16}.{jos & 0xFFFF}"


def _titluri(pids: set[int]) -> dict[int, list[str]]:
    """Titlurile ferestrelor vizibile, pe procese."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    functie = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [functie, wintypes.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.argtypes = u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    gasite: dict[int, list[str]] = {p: [] for p in pids}

    def fereastra(hwnd, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in gasite and u.IsWindowVisible(hwnd) and (n := u.GetWindowTextLengthW(hwnd)) > 0:
            text = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, text, n + 1)
            gasite[pid.value].append(text.value)
        return True

    u.EnumWindows(functie(fereastra), 0)
    return gasite
