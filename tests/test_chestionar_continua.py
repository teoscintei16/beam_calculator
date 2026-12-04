from dataclasses import replace
import json
import numpy as np
import pytest
from beam_calculator import armare as arm
from beam_calculator.chestionar.continua import GeneratorContinua, SolutieGrinda, verifica, metrici_grinda
from beam_calculator.chestionar.sectiune import Parametri, evalueaza
from beam_calculator.chestionar.intrebari import Intrebare, tipare
from beam_calculator.chestionar.trasaturi import matrice, NUME
from beam_calculator.chestionar.sesiune import Sesiune
from beam_calculator.chestionar.lexicografic import metrici_intrebare
from beam_calculator.propunere.reguli import Reguli


def params(**kwargs):
    return Parametri(mod='continua',diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2,**kwargs)


@pytest.mark.parametrize('seed,n',[(2026,0),(102029,1),(402038,4),(702047,7)])
def test_toate_zonele_si_ambele_parti(seed,n):
    p=params()
    q=GeneratorContinua(p).urmatoarea(seed,n)
    assert len(q.solutii)==p.carduri
    assert q.calibrare==((n+1)%p.calibrare_la==0)
    assert all(not verifica(q.context,s,p) for s in q.solutii)
    assert len({s.cfg for s in q.solutii})==p.carduri
    width=p.banda_calibrare if q.calibrare else p.banda
    all_parts=list(q.context.reazeme)+[(c,) for c in q.context.campuri]
    for zone,(c,parts) in enumerate(zip(q.context.zone,all_parts)):
        ratios=[s.zone[zone].mrd/c.med for s in q.solutii]
        assert min(ratios)>=1-1e-10 and max(ratios)<=1+width+1e-10
        if not q.calibrare: assert np.ptp(ratios)<=p.dispersie+1e-10
        for part in parts:
            ratios=[evalueaza(part,s.zone[zone].cfg,p).mrd/part.med for s in q.solutii]
            assert min(ratios)>=1-1e-10 and max(ratios)<=1+width+1e-10
            if not q.calibrare: assert np.ptp(ratios)<=p.dispersie+1e-10
    for s in q.solutii:
        for i,field in enumerate(s.campuri):
            assert field.As>.5*max(s.reazeme[i].As,s.reazeme[i+1].As)
    x=matrice(q.solutii,q.context,p,q.calibrare)
    assert x.shape==(p.carduri,len(NUME)) and np.isfinite(x).all()
    assert any(np.ptp(x[:,i])>0 for i in range(len(NUME)-6,len(NUME)))
    assert Intrebare.din_dict(json.loads(json.dumps(q.ca_dict()))).ca_dict()==q.ca_dict()


def test_reproductibilitate_secțiuni_diferite_si_anvelopa():
    p=params()
    for seed in range(30):
        a=GeneratorContinua(p).urmatoarea(seed,1)
        if len({c.b for c in a.context.campuri})>1: break
    b=GeneratorContinua(p).urmatoarea(seed,1)
    assert a.ca_dict()==b.ca_dict()
    assert len({c.b for c in a.context.campuri})>1
    for i,parts in enumerate(a.context.reazeme[1:-1],1):
        assert len(parts)==2 and parts[0].med!=parts[1].med
        for s in a.solutii:
            caps=[evalueaza(c,s.reazeme[i].cfg,p).mrd for c in parts]
            assert s.reazeme[i].mrd==min(caps)
            assert a.context.zone[i].med==max(c.med for c in parts)


def test_regula_50_si_reazemul_comun_nu_se_verifica_numai_pe_o_parte():
    p=params()
    q=GeneratorContinua(p).urmatoarea(102029,1)
    s=q.solutii[0]
    field=replace(s.campuri[0],As=.5*max(s.reazeme[0].As,s.reazeme[1].As))
    bad=replace(s,campuri=(field,)+s.campuri[1:])
    assert any('50%' in error for error in verifica(q.context,bad,p))
    parts=q.context.reazeme[1]
    narrowed=(parts[0],replace(parts[1],b=90))
    ctx=replace(q.context,reazeme=(q.context.reazeme[0],narrowed)+q.context.reazeme[2:])
    assert any('Reazem R1' in error for error in verifica(ctx,s,p))


def test_metrici_familii_si_tranzitii_reutilizeaza_motorul():
    p=params()
    q=GeneratorContinua(p).urmatoarea(42)
    for s,m in zip(q.solutii,metrici_intrebare(q)):
        assert m['familii']==s.familii
        assert m['tranzitii']==s.tranzitii
        assert m['zone']==2*q.context.n+1
        assert m['arie']==s.As
    s=q.solutii[0]
    uniform=SolutieGrinda((s.reazeme[0],)*(q.context.n+1),(s.campuri[0],)*q.context.n)
    metrics=metrici_grinda(q.context,uniform)
    assert metrics['familii']==2 and metrics['tranzitii']==0 and metrics['familii_rand1']==2


def test_sesiune_continua_replay_export_si_repetitie(tmp_path):
    s=Sesiune(tmp_path/'a.sqlite',params(),seed=42)
    for i in range(12):
        q=s.genereaza(); s.prezinta(q)
        s.raspunde({'tip':'alegere','ordine':[min(range(4),key=lambda j:q.solutii[j].familii)]},2)
    weights=s.model.w.copy()
    s.reconstruieste()
    np.testing.assert_array_equal(weights,s.model.w)
    assert s.genereaza().repetata_din is not None
    assert s.lex.suport>0
    s.regula('max_familii_3',True)
    s.regula('max_familii_4',True)
    s.exporta(tmp_path/'out')
    r=Reguli.incarca(tmp_path/'out'/'reguli_armare.json')
    assert [c.cheie for c in r.criterii_continua]==[c.cheie for c in s.lex.criterii]
    assert r.max_familii==3 and r.procent_camp==.5 and r.reazem_comun=='da'
    assert not r.permite_redistribuire
    assert {c.cheie for c in r.criterii_continua}>={'familii','tranzitii','familii_rand1'}
    s.jurnal.inchide()
    reopened=Sesiune(tmp_path/'a.sqlite')
    assert reopened.p.mod=='continua' and len(reopened.raspunsuri)==12
    assert 'grinzi continue' in reopened.raport()
    reopened.jurnal.inchide()


def test_filtre_hard_pe_intreaga_grinda_si_anulare():
    p=params()
    q=GeneratorContinua(p).urmatoarea(2026,hard=['fara_mix','max_familii_3'])
    assert all(not set(tipare(s,p,q.context))&{'fara_mix','max_familii_3'} for s in q.solutii)
    with pytest.raises(RuntimeError,match='întreruptă'):
        GeneratorContinua(p).urmatoarea(42,cancel=lambda:True)
    with pytest.raises(ValueError): params(deschideri_min=1).valideaza()


def test_tipare_pe_ambele_latimi_ale_reazemului():
    p=params()
    q=GeneratorContinua(p).urmatoarea(2026)
    s=q.solutii[0]
    support=replace(s.reazeme[1],cfg=arm.parseaza('4Ø20'))
    s=replace(s,reazeme=(s.reazeme[0],support)+s.reazeme[2:])
    parts=q.context.reazeme[1]
    c=replace(q.context,reazeme=(q.context.reazeme[0],(replace(parts[0],b=250),replace(parts[1],b=350)))+q.context.reazeme[2:])
    patterns=tipare(s,p,c)
    assert 'bare_rand1_250_3' in patterns and 'bare_rand1_350_3' in patterns


def test_sase_deschideri():
    p=params(deschideri_min=6,deschideri_max=6)
    q=GeneratorContinua(p).urmatoarea(42)
    assert q.context.n==6 and len(q.solutii[0].zone)==13
    assert all(not verifica(q.context,s,p) for s in q.solutii)


def test_jurnal_vechi_fara_discriminator_se_reconstruieste(tmp_path):
    from beam_calculator.chestionar.jurnal import Jurnal
    from beam_calculator.chestionar.intrebari import Generator
    from dataclasses import asdict
    p=Parametri(diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2)
    config=asdict(p)
    for key in ('mod','deschideri_min','deschideri_max','variante_pe_zona','cautare_continua'): config.pop(key)
    q=Generator(p).urmatoarea(42).ca_dict()
    q.pop('tip'); q.pop('versiune')
    journal=Jurnal(tmp_path/'old.sqlite')
    journal.scrie('config',{'versiune':1,'parametri':config,'seed':42})
    ident=journal.scrie('intrebare',{'intrebare':q,'predictie':0,'predictie_lex':0})
    journal.scrie('raspuns',{'intrebare_id':ident,'raspuns':{'tip':'alegere','ordine':[1]},'secunde':2})
    journal.inchide()
    s=Sesiune(tmp_path/'old.sqlite')
    assert s.p.mod=='sectiune' and len(s.raspunsuri)==1
    assert len(s.model.w)==len(NUME)
    assert np.all(s.model.w[-6:]==0)
    s.jurnal.inchide()


def test_inginer_virtual_pe_grinzi_continue():
    from beam_calculator.chestionar.simulator import benchmark_continua
    result=benchmark_continua()
    active=np.mean(result['curves']['activ'],axis=0)
    random=np.mean(result['curves']['aleator'],axis=0)
    # În acest benchmark contextual nu presupunem avantaj universal de viteză.
    np.testing.assert_array_equal(np.array(result['curves']['activ'])[:,0],np.array(result['curves']['aleator'])[:,0])
    assert active[-1]>=.85 and random[-1]>=.85
    assert result['lex_accuracy']>=.85


def test_moduri_nu_se_amesteca_in_acelasi_jurnal(tmp_path):
    s=Sesiune(tmp_path/'section.sqlite',Parametri())
    q=GeneratorContinua(params()).urmatoarea(42)
    with pytest.raises(ValueError,match='modul sesiunii'): s.prezinta(q)
    assert not s.intrebari
    s.jurnal.inchide()
