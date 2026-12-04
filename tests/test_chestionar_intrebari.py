from beam_calculator.chestionar.sectiune import Parametri, evalueaza
from beam_calculator.chestionar.intrebari import Generator


def test_banda_reproductibila():
    p = Parametri(diametre=[14,16,20,25], max_bare=[4,4,4], max_randuri=2)
    a = Generator(p).urmatoarea(42)
    b = Generator(p).urmatoarea(42)
    assert a.ca_dict() == b.ca_dict()
    ratios = [s.mrd/a.context.med for s in a.solutii]
    assert min(ratios)>=1 and max(ratios)<=1+p.banda
    assert max(ratios)-min(ratios)<=p.dispersie+1e-12
    assert len({s.cfg for s in a.solutii}) == p.carduri
    for s in a.solutii:
        assert evalueaza(a.context,s.cfg,p) == s


def test_calibrare_si_filtru():
    p = Parametri(diametre=[14,16,20,25], max_bare=[4,4,4], max_randuri=2)
    q = Generator(p).urmatoarea(8,n=7,hard=['fara_mix'])
    assert q.calibrare
    assert all(len(r)==1 for s in q.solutii for r in s.cfg)
    assert all(1<=s.mrd/q.context.med<=1+p.banda_calibrare for s in q.solutii)
