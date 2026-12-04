import numpy as np
import pytest
from beam_calculator.chestionar.sectiune import Parametri
from beam_calculator.chestionar.sesiune import Sesiune
from beam_calculator.propunere.reguli import Reguli


def test_jurnal_replay_export_si_revizie(tmp_path):
    p=Parametri(diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2)
    s=Sesiune(tmp_path/'a.db',p,42)
    q=s.genereaza()
    s.prezinta(q)
    prediction=s.curenta[1]['predictie']
    s.jurnal.inchide()
    s=Sesiune(tmp_path/'a.db')
    assert s.curenta[1]['predictie']==prediction
    for i in range(12):
        if not s.curenta: s.prezinta(s.genereaza())
        s.raspunde({'tip':'alegere','ordine':[i%4],'niciodata':[]},1.5)
    w=s.model.w.copy()
    s.reconstruieste()
    np.testing.assert_array_equal(w,s.model.w)
    assert len(s.scoruri())==12
    q=s.genereaza()
    assert q.repetata_din
    s.regula('mix_doar_rand1',True)
    s.regula('fara_mix',False)
    s.exporta(tmp_path/'export')
    rules=Reguli.incarca(tmp_path/'export'/'reguli_armare.json')
    assert rules.mix_doar_rand1
    assert [c.cheie for c in rules.criterii_simpla]==[c.cheie for c in s.lex.criterii]
    rid=s.raspunsuri[0][0]
    s.revizuieste(rid,{'tip':'alegere','ordine':[3]})
    assert len(s.scoruri())==11
    assert 'fara_mix' in s.respinse
    assert any(t=='revizie' for _,t,_ in s.jurnal.citeste())
    s.jurnal.inchide()


def test_validare_raspuns(tmp_path):
    s=Sesiune(tmp_path/'a.db',Parametri(diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2))
    s.prezinta(s.genereaza())
    with pytest.raises(ValueError): s.raspunde({'tip':'niciuna'},1)
    with pytest.raises(ValueError): s.raspunde({'tip':'alegere','ordine':[0],'niciodata':[0]},1)
    with pytest.raises(ValueError): s.raspunde({'tip':'clasament','ordine':[0,1]},1)
    assert not s.raspunsuri
    s.raspunde({'tip':'echivalente'},1)
    assert len(s.raspunsuri)==1
    s.jurnal.inchide()


def test_reguli_hard_confirmate_si_respinse(tmp_path):
    s=Sesiune(tmp_path/'a.db')
    s.never['mix_max_trepte_1']=3
    s.never['mix_max_trepte_2']=3
    assert s.propuneri()==['mix_max_trepte_1']
    s.regula('mix_max_trepte_1',False)
    assert 'mix_max_trepte_1' not in s.propuneri()
    s.regula('mix_max_trepte_2',True)
    s.regula('bare_rand1_250_2',True)
    q=s.genereaza()
    from beam_calculator.chestionar.intrebari import tipare
    assert not any(set(tipare(x,s.p,q.context)) & s.hard for x in q.solutii)
    s.exporta(tmp_path/'out')
    r=Reguli.incarca(tmp_path/'out'/'reguli_armare.json')
    assert r.mix_max_trepte==2
    assert r.bare_rand1_maxim(200)==2
    assert r.bare_rand1_maxim(300)==s.p.max_bare[0]
    s.jurnal.inchide()


def test_un_singur_proces_per_jurnal(tmp_path):
    s=Sesiune(tmp_path/'a.db')
    with pytest.raises(RuntimeError,match='deja deschis'): Sesiune(tmp_path/'a.db')
    s.jurnal.inchide()
    s2=Sesiune(tmp_path/'a.db')
    s2.jurnal.inchide()
