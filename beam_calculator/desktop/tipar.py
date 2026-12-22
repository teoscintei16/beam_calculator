"""PDF din HTML, cu motorul ferestrei (WebView2): aceeași pagină ca în previzualizare, cu text selectabil."""

from __future__ import annotations

import tempfile
import threading
from pathlib import Path

from ..aplicatie.erori import EroareAplicatie

ASTEPTARE_S = 120
INCH = 1 / 25.4  # un milimetru în inch, unitatea WebView2


class TiparFereastra:
    """Încarcă pagina într-o fereastră ascunsă și cere PDF-ul. Se cheamă de pe firul unei lucrări."""

    def __init__(self, webview):
        self._webview = webview
        self._lacat = threading.Lock()  # o tipărire la un moment dat

    def pdf(self, html: str, cale: str) -> None:
        with self._lacat, tempfile.TemporaryDirectory(prefix="grinzi-") as folder:
            pagina = Path(folder) / "raport.html"
            pagina.write_text(html, encoding="utf-8")
            f = self._webview.create_window("Raport", pagina.as_uri(), hidden=True, width=900, height=1200)
            try:
                if not f.events.loaded.wait(ASTEPTARE_S):
                    raise EroareAplicatie("Pagina raportului nu s-a încărcat; PDF-ul nu a fost scris.", "pdf")
                self._tipareste(f, str(Path(cale).resolve()))
            finally:
                f.destroy()

    @staticmethod
    def _tipareste(f, cale: str) -> None:
        from System import Action, Boolean  # pythonnet, încărcat de pywebview
        from System.Threading.Tasks import Task
        gata, rezultat = threading.Event(), {}

        def la_sfarsit(t) -> None:
            rezultat["eroare"] = str(t.Exception.InnerException.Message) if t.IsFaulted else None
            rezultat["ok"] = not t.IsFaulted and bool(t.Result)
            gata.set()

        def cere() -> None:
            try:
                nucleu = f.native.browser.webview.CoreWebView2
                s = nucleu.Environment.CreatePrintSettings()
                s.PageWidth, s.PageHeight = 210 * INCH, 297 * INCH
                s.MarginTop = s.MarginBottom = 16 * INCH
                s.MarginLeft = s.MarginRight = 14 * INCH
                s.ShouldPrintBackgrounds = True
                s.ShouldPrintHeaderAndFooter = False
                nucleu.PrintToPdfAsync(cale, s).ContinueWith(Action[Task[Boolean]](la_sfarsit))
            except Exception as e:  # noqa: BLE001 – se ridică în firul lucrării
                rezultat["eroare"] = str(e)
                gata.set()
        f.native.BeginInvoke(Action(cere))
        if not gata.wait(ASTEPTARE_S) or not rezultat.get("ok"):
            motiv = rezultat.get("eroare") or "fișierul e deschis în alt program sau folderul nu permite scrierea"
            raise EroareAplicatie(f"PDF-ul nu a putut fi scris: {motiv}.", "pdf", cale=cale)
