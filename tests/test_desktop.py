"""Puntea dintre interfață și program: din fereastră și prin serverul de dezvoltare."""

from __future__ import annotations

import json
import re
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytest

from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.desktop import __main__ as pornire, chenar, dezvoltare, fereastra
from beam_calculator.desktop.dezvoltare import creeaza_server
from beam_calculator.desktop.fereastra import ApiFereastra, DialoguriFereastra, leaga_evenimentele
from beam_calculator.desktop.tipar import TiparFereastra
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


@pytest.fixture
def s(tmp_path):
    return Sesiune(Setari(tmp_path / "setari.json"))


class FereastraSimulata:
    def __init__(self, raspuns=True, cale=None):
        self.raspuns, self.cale, self.chemate, self.js = raspuns, cale, [], []

    def __getattr__(self, nume):
        return lambda *a, **k: self.chemate.append(nume)

    def create_confirmation_dialog(self, _titlu, text):
        self.chemate.append(text)
        return self.raspuns

    def create_file_dialog(self, *_a, **k):
        self.chemate.append(k)
        return self.cale

    def run_js(self, cod):
        self.js.append(cod)


def test_puntea_raspunde_si_la_erori(s):
    api = ApiFereastra(s)
    assert json.loads(api.apel("proiect.stare", {}))["ok"] is True
    r = json.loads(api.apel("nu.exista", {}))
    assert r["ok"] is False and r["eroare"]["mesaj"]


def test_primul_apel_asteapta_proiectul_din_linia_de_comanda(s, tmp_path):
    cale = Proiect(grinzi=[GrindaProiect(id="a", titlu="A", deschideri=deschideri_manuale(1))]).salveaza(tmp_path / "x.grinzi")
    api = ApiFereastra(s)
    api._incarca(str(cale))
    assert json.loads(api.apel("proiect.stare", {}))["date"]["nume"] == "x"


def test_comenzile_ferestrei(s):
    api = ApiFereastra(s)
    api.fereastra("minimizeaza")  # înainte să existe fereastra: fără efect
    api._fereastra = f = FereastraSimulata()
    api.fereastra("minimizeaza")
    api.fereastra("maximizeaza")
    api._maximizata = True
    api.fereastra("maximizeaza")
    assert f.chemate == ["minimize", "maximize", "restore"]


@pytest.mark.parametrize("raspuns, inchisa", [(True, True), (False, False)])
def test_inchiderea_intreaba_daca_s_ar_pierde_ceva(s, raspuns, inchisa):
    api = ApiFereastra(s)
    api._fereastra = f = FereastraSimulata(raspuns)
    with s.modifica("Ceva"):
        pass
    api._inchide()
    assert "nesalvate" in f.chemate[0] and ("destroy" in f.chemate) is inchisa


def test_inchiderea_fara_modificari_nu_intreaba(s):
    api = ApiFereastra(s)
    api._fereastra = f = FereastraSimulata()
    assert api._la_inchidere() is True
    api._inchide()
    assert f.chemate == ["destroy"]


def test_evenimentele_ajung_in_pagina(s):
    f = FereastraSimulata()
    leaga_evenimentele(s, f)
    s.evenimente.trimite("proiect", grinzi=['a"</script>'])
    assert len(f.js) == 1 and "window.__grinzi" in f.js[0] and json.dumps("proiect") in f.js[0]


@pytest.mark.parametrize("intors, cale", [(None, None), ((), None), (("C:/a.grinzi",), "C:/a.grinzi"), ("C:/b.grinzi", "C:/b.grinzi")])
def test_dialogurile_intorc_o_cale(intors, cale):
    class Webview:
        class FileDialog:
            OPEN, SAVE, FOLDER = 1, 2, 3
    f = FereastraSimulata(cale=intors)
    d = DialoguriFereastra(f, Webview)
    assert d.deschide("x (*.x)") == cale and d.salveaza("x (*.x)", "a.x") == cale
    assert f.chemate[1]["save_filename"] == "a.x" and f.chemate[1]["file_types"] == ("x (*.x)",)
    d.salveaza(["x (*.x)", "y (*.y)"], "a")
    assert d.folder("C:/d") == cale and f.chemate[2]["file_types"] == ("x (*.x)", "y (*.y)")
    assert f.chemate[3] == {"directory": "C:/d"}


def test_zonele_de_redimensionare():
    assert len(set(chenar.ZONE.values())) == len(chenar.ZONE) == 9
    chenar.trage(None, "necunoscuta")  # ignorată, fără eroare


@pytest.fixture
def server(s):
    srv = creeaza_server(s, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def _cere(url, **antete):
    cerere = urllib.request.Request(url + "/api/apel", json.dumps({"nume": "proiect.stare", "date": {}}).encode(),
                                    {"Content-Type": "application/json", **antete})
    with urllib.request.urlopen(cerere, timeout=5) as r:
        return json.loads(r.read())


def test_serverul_de_dezvoltare_raspunde_numai_paginii_locale(server):
    assert _cere(server)["ok"] is True
    assert _cere(server, Origin="http://localhost:5173")["ok"] is True
    for antete in ({"Origin": "https://alt-site.ro"}, {"Host": "alt-site.ro"}, {"Content-Type": "text/plain"}):
        with pytest.raises(urllib.error.HTTPError) as e:
            _cere(server, **antete)
        assert e.value.code == 403


def test_lucrarea_isi_anunta_progresul_si_sfarsitul(s):
    """Datele lucrării au și ele cheia „nume”; anunțul nu are voie să se încurce cu numele evenimentului."""
    primite, gata = [], threading.Event()

    def asculta(nume, date):
        primite.append((nume, date["nume"], date["stare"], date["k"]))
        if date["stare"] == "gata":
            gata.set()
    s.evenimente.aboneaza(asculta)
    s.lucrari.porneste("proba.lunga", lambda lucrare: lucrare.progres(1, 1, "pas"))
    assert gata.wait(5)
    assert primite == [("lucrare", "proba.lunga", "ruleaza", 1), ("lucrare", "proba.lunga", "gata", 1)]


class _FereastraTipar:
    def __init__(self, url, se_incarca):
        self.url, self.inchisa = url, False
        self.events = SimpleNamespace(loaded=SimpleNamespace(wait=lambda _s: se_incarca))
        self.pagina = Path(url2pathname(urlparse(url).path)).read_text(encoding="utf-8")

    def destroy(self):
        self.inchisa = True


@pytest.mark.parametrize("se_incarca", [True, False])
def test_tiparul_incarca_pagina_ascuns_si_inchide_mereu_fereastra(monkeypatch, tmp_path, se_incarca):
    create, scrise = [], []

    def create_window(_titlu, url, hidden, **_):
        assert hidden
        create.append(_FereastraTipar(url, se_incarca))
        return create[-1]

    monkeypatch.setattr(TiparFereastra, "_tipareste", staticmethod(lambda f, cale, _pagina: scrise.append(cale)))
    tipar, cale = TiparFereastra(SimpleNamespace(create_window=create_window)), tmp_path / "r.pdf"
    if se_incarca:
        tipar.pdf("<p>Ødiametru</p>", str(cale))
    else:
        with pytest.raises(EroareAplicatie, match="nu s-a încărcat"):
            tipar.pdf("<p>Ødiametru</p>", str(cale))
    assert create[0].inchisa and create[0].pagina == "<p>Ødiametru</p>"
    assert scrise == ([str(cale.resolve())] if se_incarca else [])


def test_imaginea_se_face_din_fereastra_ascunsa(monkeypatch, tmp_path):
    create = []

    def create_window(_titlu, url, **_):
        create.append(_FereastraTipar(url, True))
        return create[-1]

    monkeypatch.setattr(TiparFereastra, "_imagine", staticmethod(lambda f, svg, latime: f"{svg}:{latime}".encode()))
    cale = tmp_path / "d.png"
    TiparFereastra(SimpleNamespace(create_window=create_window)).png("<svg/>", str(cale), 800)
    assert cale.read_bytes() == b"<svg/>:800" and create[0].inchisa


def test_pagina_construita_e_un_singur_fisier_complet():
    """Fereastra deschide pagina de pe disc: nimic nu se mai încarcă din afară și niciun marcaj Vite nu rămâne."""
    html = (Path(fereastra.__file__).parent / "pagina" / "index.html").read_text(encoding="utf-8")
    assert "__VITE_" not in html
    assert not re.search(r'<(script|link)[^>]+(src|href)="(?!data:)', html)


@pytest.mark.skipif(sys.platform != "win32", reason="cadrul ferestrei e numai pe Windows")
def test_fereastra_fara_chenar_ramane_redimensionabila(monkeypatch):
    """Pe o fereastră Windows adevărată, ascunsă: primește stilul, iar pagina ocupă toată suprafața ei."""
    import ctypes
    from ctypes import wintypes
    u = chenar._user32()
    u.CreateWindowExW.restype, u.DestroyWindow.argtypes = wintypes.HWND, [wintypes.HWND]
    u.GetWindowRect.argtypes = u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    h = u.CreateWindowExW(0, "STATIC", "probă", 0x80000000, 100, 100, 400, 300, None, None, None, None)
    monkeypatch.setattr(chenar, "_pe_fir", lambda _fereastra, f: f(h))
    try:
        chenar.pregateste(None)
        assert u.GetWindowLongPtrW(h, chenar.GWL_STYLE) & chenar.WS_THICKFRAME
        tot, pagina = wintypes.RECT(), wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(tot))
        u.GetClientRect(h, ctypes.byref(pagina))
        assert (pagina.right, pagina.bottom) == (tot.right - tot.left, tot.bottom - tot.top) == (400, 300)
        lucru = chenar.zona_de_lucru(u, h)
        assert lucru.right > lucru.left and lucru.bottom > lucru.top
    finally:
        u.DestroyWindow(h)
    assert h not in chenar._pastrate


class _Eveniment(list):
    def __iadd__(self, f):
        self.append(f)
        return self


def _webview_simulat(monkeypatch, eroare=None):
    ferestre = []

    def creeaza(*a, **k):
        f = FereastraSimulata()
        f.events = SimpleNamespace(maximized=_Eveniment(), restored=_Eveniment(), closing=_Eveniment(), shown=_Eveniment())
        f.adresa, f.optiuni = a[1], k
        ferestre.append(f)
        return f

    def porneste(**k):
        if eroare:
            raise eroare
        ferestre[0].pornire = k
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(create_window=creeaza, start=porneste, FileDialog=None))
    return ferestre


def test_pornirea_leaga_fereastra_de_program(monkeypatch, tmp_path):
    monkeypatch.setenv("GRINZI_DATE", str(tmp_path))
    ferestre = _webview_simulat(monkeypatch)
    assert fereastra.porneste() == 0
    f, = ferestre
    assert f.adresa == fereastra.PAGINA.as_uri() and f.optiuni["frameless"]
    assert f.pornire["gui"] == "edgechromium" and Path(f.pornire["storage_path"]).is_relative_to(tmp_path)
    assert Path(f.pornire["icon"]).is_file()
    api = f.optiuni["js_api"]
    assert api._la_inchidere in f.events.closing and json.loads(api.apel("proiect.stare", {}))["ok"]
    f.events.maximized[0]()
    assert api._maximizata is True
    f.events.restored[0]()
    assert api._maximizata is False


@pytest.mark.skipif(sys.platform != "win32", reason="numai pe Windows")
def test_locul_ferestrei_se_tine_minte(monkeypatch, tmp_path, s):
    import ctypes
    monkeypatch.setenv("GRINZI_DATE", str(tmp_path))
    u = ctypes.WinDLL("user32")
    u.CreateWindowExW.restype = ctypes.c_void_p
    h = u.CreateWindowExW(0, "STATIC", "proba", 0x00CF0000, 10, 10, 300, 200, None, None, None, None)
    try:
        chenar.pune_locul(h, [120, 90, 620, 490, 0])
        api = fereastra.ApiFereastra(s)
        api._fereastra = SimpleNamespace(native=SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: h)))
        assert api._la_inchidere() is True
        assert fereastra._locul_tinut(s) == chenar.citeste_locul(h) == [120, 90, 620, 490, 0]
        s.setari.seteaza("aspect.loc_fereastra", False)
        assert fereastra._locul_tinut(s) is None
        s.setari.seteaza("aspect.loc_fereastra", True)
        (tmp_path / "fereastra.json").write_text("[1, 2]", encoding="utf-8")
        assert fereastra._locul_tinut(s) is None
    finally:
        u.DestroyWindow(ctypes.c_void_p(h))


def test_pornirea_spune_ce_lipseste(monkeypatch, tmp_path):
    monkeypatch.setenv("GRINZI_DATE", str(tmp_path))
    mesaje = []
    monkeypatch.setattr(fereastra, "_mesaj", mesaje.append)
    _webview_simulat(monkeypatch, RuntimeError("fără WebView2"))
    assert fereastra.porneste() == 1 and "WebView2 Runtime" in mesaje[-1]
    monkeypatch.setattr("beam_calculator.desktop.instalare.webview2_instalat", lambda: False)
    assert fereastra.porneste() == 1 and "Lipsește Microsoft Edge WebView2" in mesaje[-1]
    monkeypatch.setattr(fereastra, "PAGINA", tmp_path / "lipsa.html")
    assert fereastra.porneste() == 1 and "npm run build" in mesaje[-1]
    monkeypatch.setitem(sys.modules, "webview", None)
    assert fereastra.porneste() == 1 and "pywebview" in mesaje[-1]


def test_linia_de_comanda_alege_interfata(monkeypatch):
    cerute = []
    monkeypatch.setattr(fereastra, "porneste", lambda *a: cerute.append(a) or 0)
    assert pornire.main(["a.grinzi", "--depanare"]) == 0
    import beam_calculator.gui.__main__ as clasica
    monkeypatch.setattr(clasica, "main", lambda: cerute.append("clasic"))
    assert pornire.main(["--clasic"]) == 0
    assert cerute == [("a.grinzi", True), "clasic"]


def test_puntea_de_dezvoltare_porneste_cu_proiectul_dat(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GRINZI_DATE", str(tmp_path))
    cale = Proiect(grinzi=[GrindaProiect(id="a", titlu="A", deschideri=deschideri_manuale(1))]).salveaza(tmp_path / "x.grinzi")
    sesiuni = []

    def server(sesiune, port):
        sesiuni.append(sesiune)
        return SimpleNamespace(server_port=port, serve_forever=lambda: (_ for _ in ()).throw(KeyboardInterrupt))
    monkeypatch.setattr(dezvoltare, "creeaza_server", server)
    assert dezvoltare.main([str(cale), "--port", "5200"]) == 0
    assert sesiuni[0].proiect.grinzi[0].titlu == "A" and ":5200" in capsys.readouterr().out
