"""PDF din HTML și PNG din SVG, cu motorul ferestrei (WebView2): aceeași redare ca pe ecran, PDF cu text
selectabil."""

from __future__ import annotations

import base64
import json
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from ..aplicatie.dialoguri import A4_RAPORT, Pagina
from ..aplicatie.erori import EroareAplicatie

ASTEPTARE_S = 120
INCH = 1 / 25.4  # un milimetru în inch, unitatea WebView2

# desenul e încărcat ca imagine și pus pe o pânză: nu depinde de mărimea ferestrei ascunse
_PANZA = """(async () => {
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(%s);
  await img.decode();
  const c = document.createElement('canvas');
  c.width = %d;
  c.height = Math.max(1, Math.round(c.width * img.naturalHeight / img.naturalWidth));
  const x = c.getContext('2d');
  x.fillStyle = '#fff';
  x.fillRect(0, 0, c.width, c.height);
  x.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL('image/png').split(',')[1];
})()"""


class TiparFereastra:
    """Încarcă pagina într-o fereastră ascunsă și cere fișierul. Se cheamă din afara firului ferestrei."""

    def __init__(self, webview):
        self._webview = webview
        self._lacat = threading.Lock()  # o tipărire la un moment dat

    def pdf(self, html: str, cale: str, pagina: Pagina = A4_RAPORT) -> None:
        with self._ascunsa(html) as f:
            self._tipareste(f, str(Path(cale).resolve()), pagina)

    def png(self, svg: str, cale: str, latime: int) -> None:
        with self._ascunsa('<!doctype html><meta charset="utf-8">') as f:
            date = self._imagine(f, svg, latime)
        Path(cale).write_bytes(date)

    @contextmanager
    def _ascunsa(self, html: str):
        with self._lacat, tempfile.TemporaryDirectory(prefix="grinzi-") as folder:
            pagina = Path(folder) / "pagina.html"
            pagina.write_text(html, encoding="utf-8")
            f = self._webview.create_window("Tipar", pagina.as_uri(), hidden=True, width=900, height=1200)
            try:
                if not f.events.loaded.wait(ASTEPTARE_S):
                    raise EroareAplicatie("Pagina de tipărit nu s-a încărcat; fișierul nu a fost scris.", "pdf")
                yield f
            finally:
                f.destroy()

    @staticmethod
    def _tipareste(f, cale: str, pagina: Pagina) -> None:
        from System import Boolean

        def porneste(nucleu):
            s = nucleu.Environment.CreatePrintSettings()
            s.PageWidth, s.PageHeight = pagina.latime * INCH, pagina.inaltime * INCH
            s.MarginTop = s.MarginBottom = pagina.sus * INCH
            s.MarginLeft = s.MarginRight = pagina.lateral * INCH
            s.ShouldPrintBackgrounds = True
            s.ShouldPrintHeaderAndFooter = False
            return nucleu.PrintToPdfAsync(cale, s)

        ok, eroare = _pe_firul_ferestrei(f, porneste, Boolean)
        if not ok:
            motiv = eroare or "fișierul e deschis în alt program sau folderul nu permite scrierea"
            raise EroareAplicatie(f"PDF-ul nu a putut fi scris: {motiv}.", "pdf", cale=cale)

    @staticmethod
    def _imagine(f, svg: str, latime: int) -> bytes:
        from System import String
        cerere = json.dumps({"expression": _PANZA % (json.dumps(svg), latime), "awaitPromise": True,
                             "returnByValue": True})
        raspuns, eroare = _pe_firul_ferestrei(
            f, lambda nucleu: nucleu.CallDevToolsProtocolMethodAsync("Runtime.evaluate", cerere), String)
        date = json.loads(str(raspuns)).get("result", {}).get("value") if raspuns else None
        if not date:
            raise EroareAplicatie(f"Imaginea nu a putut fi făcută: {eroare or 'desen prea mare sau invalid'}.", "png")
        return base64.b64decode(date)


def _pe_firul_ferestrei(f, porneste, tip):
    """Pornește pe firul ferestrei o operație asincronă WebView2 și o așteaptă: (rezultatul, mesajul erorii)."""
    from System import Action  # pythonnet, încărcat de pywebview
    from System.Threading.Tasks import Task
    gata, raspuns = threading.Event(), {}

    def la_sfarsit(t) -> None:
        if t.IsFaulted:
            raspuns["eroare"] = str(t.Exception.InnerException.Message)
        else:
            raspuns["rezultat"] = t.Result
        gata.set()

    def cere() -> None:
        try:
            porneste(f.native.browser.webview.CoreWebView2).ContinueWith(Action[Task[tip]](la_sfarsit))
        except Exception as e:  # noqa: BLE001 – se ridică în firul care așteaptă
            raspuns["eroare"] = str(e)
            gata.set()

    f.native.BeginInvoke(Action(cere))
    gata.wait(ASTEPTARE_S)
    return raspuns.get("rezultat"), raspuns.get("eroare")
