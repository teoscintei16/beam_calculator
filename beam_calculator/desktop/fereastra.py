"""Fereastra programului: pagina React într-o fereastră WebView2 fără chenar, cu bara ei de titlu.

Pagina e un singur fișier de pe disc și vorbește direct cu Python, fără server și fără port.
"""

from __future__ import annotations

import ctypes
import json
import sys
import threading
from pathlib import Path

from ..aplicatie import registru
from ..aplicatie.setari import director_date
from ..aplicatie.sesiune import Sesiune
from .punte import Punte, ca_json
from .tipar import TiparFereastra

TITLU = "Grinzi"
PAGINA = Path(__file__).resolve().parent / "pagina" / "index.html"
PICTOGRAMA = Path(__file__).resolve().parent / "grinzi.ico"
FUNDAL = "#0f1011"


class ApiFereastra(Punte):
    """Puntea din pagină: operațiile și comenzile ferestrei."""

    def __init__(self, sesiune: Sesiune):
        super().__init__(sesiune)
        self._fereastra = None
        self._maximizata = False
        self._gata = threading.Event()  # operațiile și proiectul din linia de comandă sunt încărcate
        self._gata.set()

    def apel(self, nume: str, date: dict | None = None) -> str:
        self._gata.wait()
        return super().apel(nume, date)

    def _incarca(self, proiect: str | None) -> None:
        """Încarcă programul în paralel cu fereastra, care apare astfel mai repede; primul apel așteaptă."""
        self._gata.clear()

        def f() -> None:
            try:
                registru.incarca_o_data()
                if proiect:
                    registru.apeleaza(self._sesiune, "proiect.deschide", {"cale": proiect})
            except Exception as e:  # noqa: BLE001 – programul pornește oricum, cu mesajul
                _mesaj(str(e))
            finally:
                self._gata.set()
        threading.Thread(target=f, name="incarcare", daemon=True).start()

    def fereastra(self, actiune: str, valoare: str | None = None) -> None:
        f = self._fereastra
        if f is None:
            return
        if actiune == "minimizeaza":
            f.minimize()
        elif actiune == "maximizeaza":
            f.restore() if self._maximizata else f.maximize()
        elif actiune == "trage" and sys.platform == "win32":
            from .chenar import trage
            trage(f, str(valoare))
        elif actiune == "inchide":
            threading.Thread(target=self._inchide, daemon=True).start()

    def _inchide(self) -> None:
        """Închide după ce întreabă, dacă s-ar pierde ceva."""
        s, f = self._sesiune, self._fereastra
        motive = []
        if s.modificat:
            motive.append("Proiectul are modificări nesalvate.")
        if s.lucrari.active():
            motive.append("O lucrare este în curs și va fi oprită.")
        if motive and not f.create_confirmation_dialog(TITLU, "\n".join([*motive, "", "Închizi totuși?"])):
            return
        self._permis = True
        f.destroy()

    _permis = False

    def _la_inchidere(self) -> bool:
        """Alt+F4 și bara de activități trec prin aceeași întrebare."""
        if self._permis or not (self._sesiune.modificat or self._sesiune.lucrari.active()):
            _tine_minte_locul(self._fereastra)
            return True
        threading.Thread(target=self._inchide, daemon=True).start()
        return False


class DialoguriFereastra:
    """Dialogurile Windows de deschidere și salvare."""

    def __init__(self, fereastra, webview):
        self._fereastra, self._tip = fereastra, webview.FileDialog

    @staticmethod
    def _cale(r) -> str | None:
        return str(r[0] if isinstance(r, (list, tuple)) else r) if r else None

    def deschide(self, filtru: str, director: str = "") -> str | None:
        return self._cale(self._fereastra.create_file_dialog(self._tip.OPEN, directory=director, file_types=(filtru,)))

    def salveaza(self, filtru: str | list[str], nume: str, director: str = "") -> str | None:
        tipuri = (filtru,) if isinstance(filtru, str) else tuple(filtru)
        return self._cale(self._fereastra.create_file_dialog(self._tip.SAVE, directory=director, save_filename=nume,
                                                             file_types=tipuri))

    def folder(self, director: str = "") -> str | None:
        return self._cale(self._fereastra.create_file_dialog(self._tip.FOLDER, directory=director))


def _fisier_loc() -> Path:
    return director_date() / "fereastra.json"


def _tine_minte_locul(fereastra) -> None:
    """Locul ferestrei, pentru data viitoare; o eroare aici nu are voie să oprească închiderea."""
    try:
        from .chenar import citeste_locul
        loc = citeste_locul(int(fereastra.native.Handle.ToInt64()))
        _fisier_loc().write_text(json.dumps(loc), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _locul_tinut(sesiune: Sesiune) -> list[int] | None:
    if not sesiune.setari["aspect.loc_fereastra"]:
        return None
    try:
        loc = json.loads(_fisier_loc().read_text(encoding="utf-8"))
        return loc if len(loc) == 5 and all(isinstance(x, int) for x in loc) and loc[2] > loc[0] and loc[3] > loc[1] else None
    except (OSError, ValueError, TypeError):
        return None


def leaga_evenimentele(sesiune: Sesiune, fereastra) -> None:
    """Evenimentele programului ajung în pagină prin `window.__grinzi(nume, date)`."""
    def trimite(nume: str, date: dict) -> None:
        # „</” nu poate închide un script, iar JSON e valid ca expresie JavaScript
        fereastra.run_js(f"window.__grinzi && window.__grinzi({ca_json(nume)}, {ca_json(date)})")
    sesiune.evenimente.aboneaza(trimite)


def _mesaj(text: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(0, text, TITLU, 0x30)
    else:
        print(text, file=sys.stderr)


def porneste(proiect: str | None = None, depanare: bool = False) -> int:
    """Deschide fereastra; întoarce codul de ieșire al programului."""
    try:
        import webview
    except ImportError as e:
        _mesaj(f"Lipsește pywebview ({e}). Instalează programul cu: pip install -e .[interfata]")
        return 1
    if not PAGINA.is_file():
        _mesaj("Interfața nu este construită. În folderul „interfata”: npm install, apoi npm run build.")
        return 1
    if sys.platform == "win32":
        from .instalare import identifica_procesul, webview2_instalat
        if not webview2_instalat():  # altfel pywebview ar deschide pagina în Internet Explorer, goală
            _mesaj("Lipsește Microsoft Edge WebView2 Runtime. Instalează-l de pe site-ul Microsoft și pornește din nou.")
            return 1
        identifica_procesul()
    sesiune = Sesiune()
    api = ApiFereastra(sesiune)
    api._incarca(proiect)
    f = webview.create_window(TITLU, PAGINA.as_uri(), js_api=api, width=1480, height=920, min_size=(1000, 640),
                              frameless=True, easy_drag=False, background_color=FUNDAL, text_select=True)
    api._fereastra = f
    f.events.maximized += lambda: setattr(api, "_maximizata", True)
    f.events.restored += lambda: setattr(api, "_maximizata", False)
    f.events.closing += api._la_inchidere
    sesiune.dialoguri = DialoguriFereastra(f, webview)
    sesiune.tipar = TiparFereastra(webview)
    leaga_evenimentele(sesiune, f)
    if sys.platform == "win32":
        from .chenar import pregateste
        f.events.shown += lambda: pregateste(f, _locul_tinut(sesiune))
    memorie = director_date() / "webview"
    memorie.mkdir(parents=True, exist_ok=True)
    try:
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(memorie), debug=depanare,
                      icon=str(PICTOGRAMA))
    except Exception as e:  # noqa: BLE001 – lipsa WebView2 trebuie spusă, nu ascunsă
        _mesaj(f"Fereastra nu a putut porni: {e}\n\nInstalează Microsoft Edge WebView2 Runtime.")
        return 1
    return 0
