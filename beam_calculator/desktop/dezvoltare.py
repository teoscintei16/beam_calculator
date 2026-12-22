"""Server local numai pentru dezvoltare: aceeași punte, prin HTTP, pentru `npm run dev` și testele din browser.

    python -m beam_calculator.desktop.dezvoltare [--port 5199] [proiect.grinzi]

Programul livrat nu îl folosește (fereastra vorbește direct cu Python). Ascultă numai pe 127.0.0.1 și acceptă
numai cereri JSON venite de la pagina locală.
"""

from __future__ import annotations

import argparse
import json
import queue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..aplicatie import registru
from ..aplicatie.sesiune import Sesiune
from .punte import Punte, ca_json

ORIGINI = ("http://127.0.0.1:", "http://localhost:")


def creeaza_server(sesiune: Sesiune, port: int = 5199) -> ThreadingHTTPServer:
    punte = Punte(sesiune)

    class Cereri(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _permis(self) -> bool:
            origine, gazda = self.headers.get("Origin"), (self.headers.get("Host") or "").split(":")[0]
            return gazda in ("127.0.0.1", "localhost") and (origine is None or origine.startswith(ORIGINI))

        def _raspunde(self, cod: int, text: str) -> None:
            corp = text.encode("utf-8")
            self.send_response(cod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corp)))
            self.end_headers()
            self.wfile.write(corp)

        def do_POST(self) -> None:  # noqa: N802
            lungime = int(self.headers.get("Content-Length") or 0)
            corp = self.rfile.read(lungime)
            if not self._permis() or self.path != "/api/apel" \
                    or not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._raspunde(403, "{}")
            cerere = json.loads(corp or b"{}")
            self._raspunde(200, punte.apel(str(cerere.get("nume")), cerere.get("date")))

        def do_GET(self) -> None:  # noqa: N802
            if not self._permis() or self.path != "/api/evenimente":
                return self._raspunde(404, "{}")
            coada: queue.Queue = queue.Queue()
            renunta = sesiune.evenimente.aboneaza(lambda nume, date: coada.put((nume, date)))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(b": gata\n\n")
                self.wfile.flush()
                while True:
                    try:
                        nume, date = coada.get(timeout=10)
                        self.wfile.write(f"data: {ca_json({'nume': nume, 'date': date})}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": viu\n\n")
                    self.wfile.flush()
            except OSError:
                pass  # pagina s-a închis
            finally:
                renunta()

        def log_message(self, *_args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Cereri)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Puntea de dezvoltare a interfeței")
    p.add_argument("proiect", nargs="?")
    p.add_argument("--port", type=int, default=5199)
    a = p.parse_args(argv)
    sesiune = Sesiune()
    if a.proiect:
        registru.apeleaza(sesiune, "proiect.deschide", {"cale": a.proiect})
    server = creeaza_server(sesiune, a.port)
    print(f"Puntea de dezvoltare: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
