"""Fereastra fără chenar păstrează ce știe Windows să facă: redimensionare de margini, alipire, umbră.

pywebview scoate chenarul cu totul. Aici fereastra primește înapoi stilul redimensionabil, iar mesajele Windows
care ar desena chenarul sunt preluate: `WM_NCCALCSIZE` dă paginii toată suprafața. Pagina acoperă și marginile, așa că
ea anunță când utilizatorul apasă pe bara de titlu sau pe o margine, iar `trage` predă mișcarea către Windows.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

GWL_STYLE, GWLP_WNDPROC = -16, -4
WS_THICKFRAME, WS_MAXIMIZEBOX, WS_MINIMIZEBOX = 0x00040000, 0x00010000, 0x00020000
WM_NCCALCSIZE, WM_NCDESTROY = 0x0083, 0x0082
SWP_CADRU = 0x0001 | 0x0002 | 0x0004 | 0x0020  # fără mutare, mărime sau ordine; doar recalcularea cadrului

WM_NCLBUTTONDOWN = 0x00A1
# zonele din fereastră, cum le numește Windows (valorile HT…)
ZONE = {"titlu": 2, "stanga": 10, "dreapta": 11, "sus": 12, "stanga-sus": 13, "dreapta-sus": 14, "jos": 15,
        "stanga-jos": 16, "dreapta-jos": 17}

_LRESULT = ctypes.c_ssize_t
_PROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_pastrate: dict[int, object] = {}  # funcțiile date Windows-ului trebuie să trăiască cât fereastra


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindowLongPtrW.restype = u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.CallWindowProcW.restype = _LRESULT
    u.CallWindowProcW.argtypes = [ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.IsZoomed.argtypes = [wintypes.HWND]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
    u.MonitorFromWindow.restype = wintypes.HMONITOR
    u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    return u


class _InfoMonitor(ctypes.Structure):
    _fields_ = [("marime", wintypes.DWORD), ("tot", wintypes.RECT), ("lucru", wintypes.RECT), ("semne", wintypes.DWORD)]


def zona_de_lucru(u, hwnd) -> wintypes.RECT:
    info = _InfoMonitor(marime=ctypes.sizeof(_InfoMonitor))
    u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    return info.lucru


class _Asezare(ctypes.Structure):  # WINDOWPLACEMENT
    _fields_ = [("marime", wintypes.UINT), ("semne", wintypes.UINT), ("stare", wintypes.UINT),
                ("minim", wintypes.POINT), ("maxim", wintypes.POINT), ("normal", wintypes.RECT)]


MAXIMIZATA, NORMALA = 3, 1


def citeste_locul(hwnd: int) -> list[int]:
    """[stânga, sus, dreapta, jos, maximizată]: locul ferestrei nemaximizate și starea ei."""
    a = _Asezare(marime=ctypes.sizeof(_Asezare))
    ctypes.windll.user32.GetWindowPlacement(wintypes.HWND(hwnd), ctypes.byref(a))
    r = a.normal
    return [r.left, r.top, r.right, r.bottom, int(a.stare == MAXIMIZATA)]


def pune_locul(hwnd: int, loc: list[int]) -> None:
    """Așază fereastra ca în `citeste_locul`. Dacă monitorul de atunci lipsește, Windows o aduce pe ecran."""
    a = _Asezare(marime=ctypes.sizeof(_Asezare))
    a.stare, a.normal = MAXIMIZATA if loc[4] else NORMALA, wintypes.RECT(*loc[:4])
    ctypes.windll.user32.SetWindowPlacement(wintypes.HWND(hwnd), ctypes.byref(a))


def _pe_fir(fereastra, f) -> None:
    """Rulează `f(hwnd)` pe firul ferestrei. O eroare lasă fereastra simplă, fără chenar."""
    try:
        forma = fereastra.native
        hwnd = int(forma.Handle.ToInt64())
        from System import Action  # pythonnet, încărcat de pywebview
        forma.BeginInvoke(Action(lambda: f(hwnd)))
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()


def pregateste(fereastra, loc: list[int] | None = None) -> None:
    """Pune stilul redimensionabil, preia calculul cadrului și, la cerere, așază fereastra (vezi `citeste_locul`)."""
    def f(hwnd: int) -> None:
        _preia_cadrul(hwnd)
        if loc:
            pune_locul(hwnd, loc)
    _pe_fir(fereastra, f)


def trage(fereastra, zona: str) -> None:
    """Continuă în Windows o apăsare începută în pagină: mutare (cu alipire la margini) sau redimensionare."""
    cod = ZONE.get(zona)
    if cod is None:
        return

    def f(hwnd: int) -> None:
        u = _user32()
        u.ReleaseCapture()
        u.PostMessageW(hwnd, WM_NCLBUTTONDOWN, cod, 0)
    _pe_fir(fereastra, f)


def _preia_cadrul(hwnd: int) -> None:
    u = _user32()
    vechi = u.GetWindowLongPtrW(hwnd, GWLP_WNDPROC)

    def proc(h, mesaj, w, l):  # noqa: E741
        if mesaj == WM_NCCALCSIZE and w:
            if u.IsZoomed(h):  # maximizată: altfel marginile ar ieși din ecran și ar acoperi bara de activități
                ctypes.cast(l, ctypes.POINTER(wintypes.RECT))[0] = zona_de_lucru(u, h)
            return 0
        if mesaj == WM_NCDESTROY:
            _pastrate.pop(hwnd, None)
        return u.CallWindowProcW(vechi, h, mesaj, w, l)

    _pastrate[hwnd] = nou = _PROC(proc)
    u.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(nou, ctypes.c_void_p).value)
    stil = u.GetWindowLongPtrW(hwnd, GWL_STYLE)
    u.SetWindowLongPtrW(hwnd, GWL_STYLE, stil | WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX)
    u.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_CADRU)
