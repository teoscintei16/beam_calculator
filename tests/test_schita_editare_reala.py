"""Editarea din schița interactivă pe grinzile reale (instantaneele ETABS, armate de program cu regulile
proiectantului): armătura și etrierii schimbați în editoarele schiței ajung în `intrari`, se recalculează, se văd pe
schiță, dau același rezultat ca `grinda seteaza` + `calcul` din CLI și se pot readuce exact la starea inițială
(programul nu are „Anulează” / Ctrl+Z: revenirea se face din același editor)."""

from __future__ import annotations

import copy
import json
import math
import os
import shutil

import pytest

from beam_calculator import armare as arm
from beam_calculator.etabs import conexiune
from beam_calculator.proiect import Proiect, configuratie, fata_vecina
from tests.etabs_inregistrare import SapReluat
from tests.test_etabs_instantanee import INSTANTANEE, cli, importa
from tests.test_gui_cli_echivalenta import _aproape
from tests.test_reguli_propunere import MATERIALE_PE2, _reguli_teo

pytestmark = pytest.mark.skipif(not INSTANTANEE, reason="fără instantanee ETABS locale (tests/captura_etabs.py)")

DIAM_URMATOR = {12: 14, 14: 16, 16: 18, 18: 20, 20: 22, 22: 25, 25: 28, 28: 32}


@pytest.fixture(scope="module", params=INSTANTANEE, ids=[p.stem for p in INSTANTANEE])
def armat(request, tmp_path_factory):
    inst = json.loads(request.param.read_text(encoding="utf-8"))
    tmp = tmp_path_factory.mktemp("schita_editare")
    with pytest.MonkeyPatch.context() as mp:
        sap = SapReluat(inst["jurnal"])
        mp.setattr(conexiune, "ataseaza", lambda pid=None: sap)
        for caz in inst["cazuri"]:
            cale = importa(tmp, inst, caz["etaj"], *caz["bare"], nume="e.grinzi")
    pr = Proiect.incarca(cale)
    for g in pr.grinzi:
        g.materiale.update(MATERIALE_PE2)
    pr.reguli_armare = _reguli_teo().ca_dict()
    pr.salveaza(cale, copie=False)
    cli("armeaza", cale)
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


def _arie(cfg) -> float:
    return sum(n * math.pi * d * d / 4 for r in cfg for n, d in r)


def _mai_gros(cfg):
    """Rândul 1 cu diametrul următor (aceleași bare, deci încape la fel); rândurile 2+ neschimbate."""
    r1 = tuple((n, float(DIAM_URMATOR[int(d)])) for n, d in cfg[0])
    return arm.normalizeaza((r1, *cfg[1:]))


def _asw_s(etrieri) -> float:
    """Σ Asw/s la reazem (mm²/mm), pe seturile de etrieri [Ø, pas, ramuri, pas câmp]."""
    return sum(n * math.pi * o * o / 4 / s for o, s, n, *_ in etrieri)


def _texte(vedere) -> list[str]:
    from PySide6.QtWidgets import QGraphicsSimpleTextItem
    return [t.text() for t in vedere.scene().items() if isinstance(t, QGraphicsSimpleTextItem)]


def _cu_reazem_interior(pr):
    return [g for g in pr.grinzi if len(g.deschideri) > 1 and not g.deschideri[1].separata_de_precedenta
            and g.armare_continua]


def _deschide(fereastra, armat, tmp_path):
    b = tmp_path / "gui.grinzi"
    shutil.copy(armat, b)
    assert fereastra.deschide_proiect(b)
    return b


def test_armatura_editata_in_schita_e_ca_seteaza_din_cli(armat, fereastra, tmp_path):
    from PySide6.QtCore import QPoint
    b = _deschide(fereastra, armat, tmp_path)
    grinzi = _cu_reazem_interior(fereastra.proiect)
    assert len(grinzi) >= 2
    editari = []
    for g in grinzi:
        tab = fereastra.arata_grinda(g.id)
        p = tab.interactiv_grinda
        p.actualizeaza()
        for j in range(1, len(g.deschideri)):  # fiecare reazem interior, din ambele fețe pe rând
            for i, cheie in ((j, "st"), (j - 1, "dr")):
                k, fata, doar_rand1 = fata_vecina(g, i, cheie)
                d, dv = g.deschideri[i], g.deschideri[k]
                vechi, vecin_vechi = configuratie(d.intrari, cheie), configuratie(dv.intrari, fata)
                nou = _mai_gros(vechi)
                pop = p.editeaza_armare(i, cheie, QPoint(0, 0))
                pop._text_scris(arm.text(nou))
                pop.close()  # închis înainte de pauza de 0.25 s: se aplică ce s-a scris
                assert arm.normalizeaza(configuratie(d.intrari, cheie)) == nou, (g.titlu, i, cheie)
                # reazemul interior e comun: fața vecină primește rândul 1 (sau tot, dacă nu doar rândul 1 e comun)
                vecin = arm.normalizeaza(configuratie(dv.intrari, fata))
                assert vecin == (arm.normalizeaza((nou[0], *vecin_vechi[1:])) if doar_rand1 else nou), (g.titlu, i)
                # recalculat pe loc, cu ariile noi
                assert d.rezultat["sectiuni"][cheie]["As"] == pytest.approx(_arie(nou), rel=1e-6), (g.titlu, i)
                assert dv.rezultat["sectiuni"][fata]["As"] == pytest.approx(_arie(vecin), rel=1e-6), (g.titlu, k)
                p.actualizeaza()
                # pe schiță: rândul 1 al reazemului („… continuu”), rândurile 2+ separat („… călăreți”)
                assert any(arm.text(nou[:1]) in t for t in _texte(p.vedere) if "Ø" in t), (g.titlu, i, cheie)
                editari.append((g.id, i, cheie, arm.text(nou)))
    assert fereastra.salveaza(cale=b)

    # aceleași editări, în aceeași ordine, din CLI: aceeași armătură pe toate fețele (și pe cele vecine)
    a = tmp_path / "cli.grinzi"
    shutil.copy(armat, a)
    for gid, i, cheie, text in editari:
        k, fata, _ = fata_vecina(next(x for x in fereastra.proiect.grinzi if x.id == gid), i, cheie)
        js = cli("grinda", "seteaza", a, gid, f"{cheie}={text}", "--deschidere", str(i + 1))
        assert js["fete_vecine"] == [f"D{k + 1}:{fata}"]
    pr_a, pr_b = Proiect.incarca(a), Proiect.incarca(b)
    for gid in {e[0] for e in editari}:
        ga, gb = (next(x for x in pr.grinzi if x.id == gid) for pr in (pr_a, pr_b))
        for da, db in zip(ga.deschideri, gb.deschideri):
            for k in ("st", "jos", "dr"):
                assert configuratie(da.intrari, k) == configuratie(db.intrari, k), (ga.titlu, da.eticheta, k)

    # ce a calculat interfața după editare = `calcul` din CLI pe proiectul salvat de interfață
    calcul = cli("calcul", b, cod=None)
    js = {(g["id"], d["eticheta"]): d for g in calcul["grinzi"] for d in g["deschideri"]}
    for gid in {e[0] for e in editari}:
        g = next(x for x in pr_b.grinzi if x.id == gid)
        for d in g.deschideri:
            j = js[(gid, d.eticheta)]
            assert d.rezultat["ok"] == j["ok"], (g.titlu, d.eticheta)
            for k in ("st", "jos", "dr"):
                assert d.rezultat["sectiuni"][k]["M_Rd"] == pytest.approx(j["sectiuni"][k]["M_Rd"], rel=1e-9)


def test_seteaza_din_cli_pe_reazem_comun_schimba_si_fata_vecina(armat, tmp_path):
    """Ca în schiță: armătura de pe un reazem interior comun e aceeași pe ambele fețe (rândul 1, dacă doar el e comun)."""
    a = tmp_path / "cli.grinzi"
    shutil.copy(armat, a)
    pr = Proiect.incarca(a)
    for g in _cu_reazem_interior(pr):
        nou = _mai_gros(configuratie(g.deschideri[1].intrari, "st"))
        cli("grinda", "seteaza", a, g.id, f"st={arm.text(nou)}", "--deschidere", "2")
    vechi = {g.id: g for g in pr.grinzi}
    for g in _cu_reazem_interior(Proiect.incarca(a)):
        st, dr = configuratie(g.deschideri[1].intrari, "st"), configuratie(g.deschideri[0].intrari, "dr")
        assert st[0] == dr[0], g.titlu
        if g.deschideri[1].rand1_comun_cu_precedenta:  # călăreții feței stângi rămân
            assert dr[1:] == configuratie(vechi[g.id].deschideri[0].intrari, "dr")[1:], g.titlu
        else:
            assert st == dr, g.titlu
        assert g.deschideri[0].rezultat is None and g.deschideri[1].rezultat is None  # de recalculat


def test_etrierii_editati_in_schita_se_recalculeaza_si_propunerea_ii_readuce(armat, fereastra, tmp_path):
    from PySide6.QtCore import QPoint
    b = _deschide(fereastra, armat, tmp_path)
    pr_cli = Proiect.incarca(armat)
    verificate = 0
    for g in fereastra.proiect.grinzi:
        tab = fereastra.arata_grinda(g.id)
        gc = next(x for x in pr_cli.grinzi if x.id == g.id)
        for i, d in enumerate(g.deschideri):
            p = tab.deschideri[i].interactiv
            p.actualizeaza()
            etr = copy.deepcopy(d.intrari["etrieri"])
            o, s, n, c = (etr[0] + [None])[:4]
            V_vechi = d.rezultat["etrieri_zone"]["st"]["V_Rd_s"]
            pop = p.editeaza_etrieri(i, QPoint(0, 0))
            sd, ss, sn, sc = pop.w_etr[0]
            ss.setValue(s + 25)  # pas mai rar la reazem; câmpul rămâne (Asw/s în câmp ≥ ½ din reazem)
            pop.aplica()
            assert d.intrari["etrieri"][0][:3] == [o, s + 25, n], (g.titlu, d.eticheta)
            # V_Rd,s în zona critică ∝ Σ Asw/s pe seturi (z, fyd, cotθ neschimbate): recalculat cu pasul nou
            raport = _asw_s(d.intrari["etrieri"]) / _asw_s(etr)
            assert d.rezultat["etrieri_zone"]["st"]["V_Rd_s"] == pytest.approx(V_vechi * raport, rel=1e-6),                 (g.titlu, d.eticheta)
            assert text_etrieri_in(p, d), (g.titlu, d.eticheta)
            # „Propune (motor)” readuce etrierii lui `armeaza` din CLI (armătura longitudinală e aceeași)
            pop.propune()
            pop.close()
            dc = gc.deschideri[i]
            assert d.intrari["etrieri"] == dc.intrari["etrieri"], (g.titlu, d.eticheta)
            assert d.intrari.get("inclinate") == dc.intrari.get("inclinate"), (g.titlu, d.eticheta)
            verificate += 1
    assert verificate == sum(len(g.deschideri) for g in fereastra.proiect.grinzi) >= 10
    assert fereastra.salveaza(cale=b)
    _aproape({g.id: [d.rezultat for d in g.deschideri] for g in Proiect.incarca(b).grinzi},
             {g.id: [d.rezultat for d in g.deschideri] for g in pr_cli.grinzi})


def text_etrieri_in(p, d) -> bool:
    from beam_calculator.gui.schita_interactiva import text_etrieri
    return text_etrieri(d.intrari["etrieri"]) in p._text_etrieri(d)


def test_revenirea_din_editoare_reface_exact_starea_initiala(armat, fereastra, tmp_path):
    """Fără „Anulează”: armătura și etrierii puși înapoi din editor dau aceleași intrări și același rezultat."""
    from PySide6.QtCore import QPoint
    _deschide(fereastra, armat, tmp_path)
    for g in _cu_reazem_interior(fereastra.proiect)[:4]:
        tab = fereastra.arata_grinda(g.id)
        p = tab.interactiv_grinda
        p.actualizeaza()
        tab.recalculeaza(range(len(g.deschideri)))
        intrari = copy.deepcopy([d.intrari for d in g.deschideri])
        rezultat = copy.deepcopy([d.rezultat for d in g.deschideri])
        st = configuratie(g.deschideri[1].intrari, "st")
        etr = copy.deepcopy(g.deschideri[1].intrari["etrieri"])
        # modific
        pop = p.editeaza_armare(1, "st", QPoint(0, 0))
        pop._text_scris(arm.text(_mai_gros(st)))
        pop.aplica()
        pe = p.editeaza_etrieri(1, QPoint(0, 0))
        pe.w_etr[0][1].setValue(etr[0][1] + 25)
        pe._adauga()
        pe.aplica()
        assert [d.intrari for d in g.deschideri] != intrari
        # revin din aceleași editoare
        pop = p.editeaza_armare(1, "st", QPoint(0, 0))
        pop._text_scris(arm.text(st))
        pop.aplica()
        pe = p.editeaza_etrieri(1, QPoint(0, 0))
        pe._sterge(1)
        pe.w_etr[0][1].setValue(etr[0][1])
        pe.aplica()
        pop.close()
        pe.close()
        assert [d.intrari for d in g.deschideri] == intrari, g.titlu
        _aproape([d.rezultat for d in g.deschideri], rezultat)
