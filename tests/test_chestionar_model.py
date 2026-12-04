import numpy as np
from beam_calculator.chestionar.model import Model
from beam_calculator.chestionar.simulator import benchmark


def test_recuperare_utilitate_cunoscuta_cu_zgomot():
    rng=np.random.default_rng(2026)
    truth=np.array([-2.,1.,-.7,1.3,-1.2,.5])
    model=Model(dim=6)
    for _ in range(2500):
        x=rng.normal(size=(4,6))
        u=x@truth
        prob=np.exp(u-u.max()); prob/=prob.sum()
        model.actualizeaza(x,'alegere',[int(rng.choice(4,p=prob))])
    cosine=np.dot(model.w,truth)/(np.linalg.norm(model.w)*np.linalg.norm(truth))
    validation=rng.normal(size=(1000,4,6))
    accuracy=np.mean([model.prezice(x)==np.argmax(x@truth) for x in validation])
    assert cosine>.98
    assert accuracy>.92
    assert np.all(model.precizie>model.l2)


def test_clasament_echivalenta_niciuna():
    x=np.eye(3)
    m=Model(dim=3)
    for _ in range(30): m.actualizeaza(x,'clasament',[2,1,0])
    assert m.w[2]>m.w[1]>m.w[0]
    spread=np.ptp(x@m.w)
    for _ in range(50): m.actualizeaza(x,'echivalente')
    assert np.ptp(x@m.w)<spread
    before=(x@m.w-m.prag).mean()
    for _ in range(20): m.actualizeaza(x,'niciuna')
    assert (x@m.w-m.prag).mean()<before
    no_hint, hint = Model(dim=3),Model(dim=3)
    no_hint.actualizeaza(x,'niciuna')
    hint.actualizeaza(x,'niciuna',indicii=[(0,1)])
    assert hint.w[0]<no_hint.w[0]


def test_inginer_virtual_armare_activ_si_lexicografic():
    result=benchmark()
    random=np.mean(result['curves']['aleator'],axis=0)
    active=np.mean(result['curves']['activ'],axis=0)
    def first(curve):
        return next(n for n,accuracy in zip(result['checkpoints'],curve) if accuracy>=.75)
    assert first(active)<first(random)
    assert active[-1]>=.75
    assert result['lex_accuracy']>=.9
