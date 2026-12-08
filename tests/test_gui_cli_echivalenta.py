"""Același proiect real (instantaneele ETABS) dă același rezultat în interfață și în CLI: „Propune și calculează
tot” din fereastră (fără afișare) și `armeaza` din linia de comandă produc aceeași armare, aceiași etrieri, aceleași
bare înclinate și aceleași verificări; interfața afișează verdictul pe care îl dă `calcul`."""

from __future__ import annotations

import json
import os
import shutil

import pytest

from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect
from beam_calculator.propunere import Reguli
from tests.etabs_inregistrare import SapReluat
from tests.test_etabs_instantanee import INSTANTANEE, cli, importa
from tests.test_reguli_propunere import MATERIALE_PE2, _reguli_teo

pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")


@pytest.fixture(scope="module", params=[(i, r) for i in INSTANTANEE for r in ("implicite", "Teo")],
                ids=[f"{i.stem}-{r}" for i in INSTANTANEE for r in ("implicite", "Teo")])
def proiect(request, tmp_path_factory):
    cale_inst, reguli = request.param
    inst = json.loads(cale_inst.read_text(encoding="utf-8"))
    tmp = tmp_path_factory.mktemp("gui_cli")
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        for caz in inst["cazuri"]:
            cale = importa(tmp, inst, caz["etaj"], *caz["bare"], nume="baza.grinzi")
    pr = Proiect.incarca(cale)
    for g in pr.grinzi:
        g.materiale.update(MATERIALE_PE2)
    pr.reguli_armare = (_reguli_teo() if reguli == "Teo" else Reguli()).ca_dict()  # regulile proiectului
    pr.salveaza(cale, copie=False)
    return cale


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


def _armare(pr: Proiect):
    chei = ("armare", "armare_detaliu", "etrieri", "etrieri_zone", "inclinate")
    return {(g.etaj, g.titlu): [{k: d.intrari.get(k) for k in chei} for d in g.deschideri] for g in pr.grinzi}


def _aproape(x, y, cale=""):
    """Egalitate exactă pentru tot ce nu e număr real (verdicte, texte, armări); numerele reale la 1e-4 relativ."""
    if isinstance(x, dict) and isinstance(y, dict):
        assert set(x) == set(y), cale
        for k in x:
            _aproape(x[k], y[k], f"{cale}.{k}")
    elif isinstance(x, list) and isinstance(y, list):
        assert len(x) == len(y), cale
        for i, (u, v) in enumerate(zip(x, y)):
            _aproape(u, v, f"{cale}[{i}]")
    elif isinstance(x, float) and isinstance(y, float):
        assert x == pytest.approx(y, rel=1e-4, abs=0.01), cale
    else:
        assert x == y and type(x) is type(y), cale


def test_deschiderea_si_salvarea_din_interfata_nu_schimba_intrarile(proiect, fereastra, tmp_path):
    """Formularul arată eforturile cu 2 zecimale și L la 1 mm; salvarea fără modificări păstrează valorile ETABS."""
    b = tmp_path / "gui.grinzi"
    shutil.copy(proiect, b)
    assert fereastra.deschide_proiect(b)
    assert fereastra.salveaza(cale=b)
    intrari = lambda pr: {(g.etaj, g.titlu): [d.intrari for d in g.deschideri] for g in pr.grinzi}  # noqa: E731
    vechi, nou = Proiect.incarca(proiect), Proiect.incarca(b)
    assert intrari(nou) == intrari(vechi)
    assert [g.materiale for g in nou.grinzi] == [g.materiale for g in vechi.grinzi]


def test_propune_si_calculeaza_tot_din_interfata_e_ca_armeaza_din_cli(proiect, fereastra, tmp_path):
    a, b = tmp_path / "cli.grinzi", tmp_path / "gui.grinzi"
    shutil.copy(proiect, a)
    shutil.copy(proiect, b)
    cli("armeaza", a, cod=None)
    assert fereastra.deschide_proiect(b)
    stari = fereastra.propune_si_calculeaza_tot(confirma=False)
    assert stari and fereastra.salveaza(cale=b)
    pr_cli, pr_gui = Proiect.incarca(a), Proiect.incarca(b)
    assert _armare(pr_gui) == _armare(pr_cli)
    rez = lambda pr: {(g.etaj, g.titlu): [d.rezultat for d in g.deschideri] for g in pr.grinzi}  # noqa: E731
    assert rez(pr_gui) == rez(pr_cli)

    # ce afișează interfața = verdictul lui `calcul` pe proiectul salvat de CLI
    calcul = cli("calcul", a, cod=None)
    ok_cli = {d["eticheta"]: d["ok"] for g in calcul["grinzi"] for d in g["deschideri"]}
    for gid, tab in fereastra.taburi_grinzi.items():
        for i, d in enumerate(tab.g.deschideri):
            assert tab.rezultate[i].ok == ok_cli[d.eticheta], d.eticheta
            text = tab.deschideri[i].rezultate.toPlainText()
            assert ("Există verificări neîndeplinite" in text) == (not ok_cli[d.eticheta]), d.eticheta
    assert [st.ok for st in stari] == [g["ok"] for g in calcul["grinzi"]]

    # panoul „Avertizări” = `proiect avertizari` (aceeași listă, aceeași ordine, cu regulile proiectului)
    avertizari = cli("proiect", "avertizari", a, cod=None)
    assert [x.ca_dict() for x in fereastra.avertizari.afisate()] == avertizari["avertizari"]
    assert fereastra.avertizari.numar() == avertizari["numar"]


def test_valoarea_schimbata_in_formular_se_salveaza(proiect, fereastra, tmp_path):
    b = tmp_path / "gui.grinzi"
    shutil.copy(proiect, b)
    assert fereastra.deschide_proiect(b)
    g = fereastra.proiect.grinzi[0]
    tab = fereastra.arata_grinda(g.id)
    vechi = dict(g.deschideri[0].intrari["eforturi"]["I"])
    f = tab.deschideri[0].formular
    f._campuri["I.M_min"].setValue(-300.124)  # caseta are 2 zecimale: −300.12
    tab.sincronizeaza()
    assert fereastra.salveaza(cale=b)
    ef = Proiect.incarca(b).grinzi[0].deschideri[0].intrari["eforturi"]["I"]
    assert ef["M_min"] == -300.12
    assert ef["M_max"] == vechi["M_max"] and ef["V_G"] == vechi["V_G"]  # celelalte, cu precizia din ETABS
