import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from beam_calculator.chestionar.gui import Fereastra, Desen
from beam_calculator.chestionar.sesiune import Sesiune
from beam_calculator.chestionar.sectiune import Parametri


def test_alegere_tasta_clasament_si_redeschidere(tmp_path):
    app=QApplication.instance() or QApplication([])
    s=Sesiune(tmp_path/'a.db',Parametri(diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2))
    s.prezinta(s.genereaza())
    f=Fereastra(s)
    f.show()
    app.processEvents()
    assert len(f.findChildren(Desen))==4
    assert not f.grab().isNull()
    f.tasta(1)
    assert s.raspunsuri[0][1]['raspuns']['ordine']==[1]
    assert s.curenta is None
    q=s.genereaza()
    f.afiseaza(q)
    item=f.ranking.takeItem(3)
    f.ranking.insertItem(0,item)
    f.trimite('clasament')
    assert s.raspunsuri[-1][1]['raspuns']['ordine']==[3,0,1,2]
    s.prezinta(s.genereaza())
    f.close()
    again=Sesiune(tmp_path/'a.db')
    assert again.curenta is not None and len(again.raspunsuri)==2
    again.jurnal.inchide()


def test_inchidere_in_timpul_generarii(tmp_path):
    app=QApplication.instance() or QApplication([])
    s=Sesiune(tmp_path/'a.db')
    f=Fereastra(s)
    f.close()
    app.processEvents()
    assert not f.worker.isRunning()
    reopened=Sesiune(tmp_path/'a.db')
    reopened.jurnal.inchide()


def test_interfata_grinda_continua_si_detalii(tmp_path):
    from beam_calculator.chestionar.gui import DesenGrinda,DetaliiGrinda,text_grinda
    app=QApplication.instance() or QApplication([])
    p=Parametri(mod='continua',diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2)
    s=Sesiune(tmp_path/'continua.sqlite',p,102029)
    q=s.genereaza(); s.prezinta(q)
    f=Fereastra(s); f.show(); app.processEvents()
    assert len(f.findChildren(DesenGrinda))==4
    assert 'GRINDĂ CONTINUĂ' in f.titlu.text()
    assert f.coverage.rowCount()==3
    assert '> 50%' in text_grinda(q,q.solutii[0])
    assert not f.grab().isNull()
    details=DetaliiGrinda(q,q.solutii[0],p,f)
    details.show(); app.processEvents()
    assert len(details.findChildren(Desen))==3*q.context.n
    assert not details.grab().isNull()
    details.close()
    f.tasta(2)
    assert s.raspunsuri[0][1]['raspuns']['ordine']==[2]
    f.close()
