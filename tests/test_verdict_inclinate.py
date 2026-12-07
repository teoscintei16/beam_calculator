"""O deschidere care cere bare înclinate și nu le are trebuie să fie NEVERIFICATĂ peste tot: în calcul, în CLI (cod 2),
în raport și în interfață. Și nicio față a programului nu are voie să afișeze un verdict vechi salvat în proiect.

Cazul real: pachetul P–E2 livrat avea `rezultat.ok = true` salvat de o versiune fără verificarea barelor înclinate,
iar programul actual dă NU la 12 deschideri.
"""

from __future__ import annotations

import contextlib
import io
import json
import os

import pytest

from beam_calculator.calcul import calculeaza
from beam_calculator.proiect import DeschidereProiect, GrindaProiect, Proiect, date_grinda
from tests.test_etalon_manual import MAT, _intrari


def _scurta():
    """Grindă scurtă fictivă (L₀ = 1.55 m) între perete și stâlp; momentele și etrierii verifică, înclinatele lipsesc."""
    x = _intrari(L=1.55, armare={"st": [4, 20, 3, 20, 2], "dr": [4, 22, 3, 14, 2], "jos": [4, 16, 3, 16, 2]},
                 etrieri=[[10, 100, 2]] * 2)
    x["eforturi"] = {"I": {"M_max": 0.0, "M_min": -221.0, "V_G": 52.0},
                     "camp": {"M_max": 328.0, "M_min": 0.0, "V_G": 0.0},
                     "J": {"M_max": 0.0, "M_min": -462.0, "V_G": -90.0}}
    return x


def _proiect(tmp_path, *, verdict_vechi: bool = False):
    g = GrindaProiect("FS", etaj="P", materiale=dict(MAT),
                      deschideri=[DeschidereProiect(1, "FS", intrari=_scurta())])
    if verdict_vechi:  # ce a salvat o versiune mai veche a programului
        g.deschideri[0].rezultat = {"ok": True, "inclinate": False, "sectiuni": {}}
    pr = Proiect(grinzi=[g])
    cale = tmp_path / "fs.grinzi"
    pr.salveaza(cale, copie=False)
    return cale, g.id


def cli(*argv):
    from beam_calculator import cli as modul
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cod = modul.main([*map(str, argv), "--json"])
    return cod, json.loads(buf.getvalue())


def test_nucleul_cazul_verifica_tot_mai_putin_barele_inclinate():
    r = calculeaza(date_grinda(_scurta(), MAT, "FS"))
    f = r.forte_taietoare
    assert all(s.ok_moment and s.ok_rho_min for s in r.sectiuni.values()) and r.ok_completare and f.ok_etrieri
    assert f.inclinate_necesare and f.Asi_nec > 0 and f.Asi_eff == 0
    assert not f.ok_inclinate and not r.ok


def test_cli_calcul_da_cod_2_si_spune_de_ce(tmp_path):
    cale, _ = _proiect(tmp_path)
    cod, d = cli("calcul", cale)
    desch = d["grinzi"][0]["deschideri"][0]
    assert cod == 2 and d["ok"] is False and desch["ok"] is False
    assert desch["inclinate"] and desch["Asi_nec"] > 0 and desch["Asi_eff"] == 0 and desch["ok_inclinate"] is False


def test_barele_puse_rezolva_verdictul(tmp_path):
    cale, gid = _proiect(tmp_path)
    _, d = cli("calcul", cale)
    nec = d["grinzi"][0]["deschideri"][0]["Asi_nec"]
    insuficiente = "1/14"  # 154 mm² < A_si,nec
    assert 154 < nec
    cli("grinda", "seteaza", cale, gid, f"inclinate={insuficiente}")
    assert cli("calcul", cale)[0] == 2
    cli("grinda", "seteaza", cale, gid, "inclinate=3/20")  # 942 mm² pe direcție
    cod, d = cli("calcul", cale)
    assert 942 > nec and cod == 0 and d["grinzi"][0]["deschideri"][0]["ok_inclinate"] is True


@pytest.mark.parametrize("compact", [False, True])
def test_raportul_marcheaza_deschiderea_neverificata(tmp_path, compact):
    cale, _ = _proiect(tmp_path, verdict_vechi=True)
    iesire = tmp_path / "r.html"
    cli("raport", cale, "-o", iesire, "--fara-schite", *(["--compact"] if compact else []))
    html = iesire.read_text(encoding="utf-8")
    assert "Există verificări neîndeplinite" in html
    assert "✔ Toate verificările sunt îndeplinite" not in html
    rezumat = html[html.index("<h3>Rezumat</h3>"):]
    rand = rezumat[rezumat.index("FS"):rezumat.index("</tr>", rezumat.index("FS"))]
    assert "✘ NU" in rand
    assert ("Barele înclinate lipsesc" in html) if not compact else ("Armături înclinate necesare" in html)


def test_proiect_info_nu_afiseaza_verdict_vechi(tmp_path):
    cale, _ = _proiect(tmp_path, verdict_vechi=True)
    """Corectat 07.12.2026: `proiect info` recalculează (verdictul salvat de o versiune veche nu mai apare)."""
    inainte = cale.read_bytes()
    _, d = cli("proiect", "info", cale)
    assert d["grinzi"][0]["ok"] is False
    assert cale.read_bytes() == inainte  # doar afișează: fișierul nu se rescrie


def test_calcul_salvat_inlocuieste_verdictul_vechi(tmp_path):
    cale, _ = _proiect(tmp_path, verdict_vechi=True)
    cli("calcul", cale, "--salveaza")
    assert Proiect.incarca(cale).grinzi[0].deschideri[0].rezultat["ok"] is False


@pytest.fixture
def fereastra(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from beam_calculator.gui.fereastra import FereastraPrincipala
    from beam_calculator.gui.tema import tema
    QApplication.instance() or QApplication([])
    f = FereastraPrincipala(QSettings(str(tmp_path / "setari.ini"), QSettings.Format.IniFormat))
    f.intreaba_la_inchidere = False
    yield f
    f.close()
    tema().aplica("deschisa")


@pytest.mark.parametrize("verdict_vechi", [False, True])
def test_interfata_arata_neverificat(fereastra, tmp_path, verdict_vechi):
    cale, gid = _proiect(tmp_path, verdict_vechi=verdict_vechi)
    assert fereastra.deschide_proiect(cale)
    tab = fereastra.taburi_grinzi[gid]  # fără apăsarea „Calculează”: ce vede utilizatorul la deschidere
    text = tab.deschideri[0].rezultate.toPlainText()
    assert "Verificările sunt îndeplinite" not in text and "Toate verificările sunt îndeplinite" not in text
    if verdict_vechi:  # proiectul avea un rezultat salvat: se recalculează la deschidere
        assert not tab.rezultate[0].ok and "Există verificări neîndeplinite" in text
    tab.calculeaza_deschiderea(0)
    assert not tab.rezultate[0].ok
    assert "Există verificări neîndeplinite" in tab.deschideri[0].rezultate.toPlainText()
