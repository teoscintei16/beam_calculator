from dataclasses import dataclass, asdict, replace
from collections import Counter, OrderedDict
import random
import numpy as np
from .sectiune import Context, Solutie, genereaza
from .trasaturi import matrice
from .. import armare as arm


@dataclass
class Intrebare:
    context: Context
    solutii: list
    seed: int
    calibrare: bool = False
    repetata_din: int | None = None

    def ca_dict(self):
        return {**asdict(self),'tip':'continua' if hasattr(self.context,'campuri') else 'sectiune','versiune':2}

    @classmethod
    def din_dict(cls, d):
        if d.get('tip')=='continua':
            from .continua import ContextGrinda, SolutieGrinda
            return cls(ContextGrinda.din_dict(d['context']),[SolutieGrinda.din_dict(s) for s in d['solutii']],
                       d['seed'],d.get('calibrare',False),d.get('repetata_din'))
        return cls(Context(**d['context']), [Solutie(**{**s, 'cfg':arm.normalizeaza(s['cfg'])}) for s in d['solutii']],
                   d['seed'], d.get('calibrare', False), d.get('repetata_din'))


def tipare(s, p=None, ctx=None):
    if hasattr(s,'zone'):
        out=set(k for value,parts in zip(s.reazeme,ctx.reazeme) for c in parts for k in tipare(value,p,c))
        out.update(k for value,c in zip(s.campuri,ctx.campuri) for k in tipare(value,p,c))
        for limit in (3,4):
            if s.familii>limit: out.add(f'max_familii_{limit}')
        return sorted(out)
    out = []
    if any(arm.este_mixt(r) for r in s.cfg[1:]): out.append('mix_doar_rand1')
    if any(arm.este_mixt(r) for r in s.cfg): out.append('fara_mix')
    if len(s.cfg)>2: out.append('max_doua_randuri')
    if arm.diametru_max(s.cfg)>25: out.append('max_diametru_25')
    ds=sorted(p.diametre if p else [12,14,16,18,20,22,25,28,32])
    span=max(ds.index(max(d for _,d in r))-ds.index(min(d for _,d in r)) for r in s.cfg)
    for limit in (1,2):
        if span>limit: out.append(f'mix_max_trepte_{limit}')
    if ctx:
        bucket=next(b for b in (250,350,500,100000) if ctx.b<=b)
        for limit in (2,3,4,5):
            if arm.bare_rand(s.cfg[0])>limit: out.append(f'bare_rand1_{bucket}_{limit}')
    return out


def divers(x, n, rng):
    # Distanță numai în dimensiunile dispunerii, fără surplus/masă.
    chosen = [rng.randrange(len(x))]
    while len(chosen)<n:
        dist = np.min(np.sum((x[:,None,:]-x[chosen][None,:,:])**2,axis=2),axis=1)
        dist[chosen] = -1
        chosen.append(int(np.argmax(dist)))
    return chosen


class Generator:
    def __init__(self, p):
        self.p = p
        self.acoperire = Counter()
        self.cache = OrderedDict()

    def pool(self, ctx, cancel=None):
        key = replace(ctx, med=0, nivel=0, solicitare=0)
        if key not in self.cache:
            self.cache[key] = genereaza(key, self.p, cancel)
            if len(self.cache)>4: self.cache.popitem(last=False)
        return self.cache[key]

    def urmatoarea(self, seed, n=0, model=None, hard=(), cancel=None):
        rng = random.Random(seed)
        p = self.p
        calibration = (n+1)%p.calibrare_la == 0
        cells = [(b, level, zona) for b in (200,250,300,350,400,450,500,600)
                 for level in range(3) for zona in ('camp','reazem')]
        for _ in range(80):
            if cancel and cancel(): raise RuntimeError('Generare întreruptă')
            cell = rng.choices(cells, [1/(1+self.acoperire[c])**2 for c in cells])[0]
            b, level, zona = cell
            lo, hi = ((.25,.48),(.48,.72),(.72,.95))[level]
            load = rng.uniform(lo, hi)
            ctx = Context(b=b, h=rng.randrange(350,901,50), c=rng.choice([25,30,35]),
                          etrier=rng.choice([8,10]), beton=rng.choice(['C20/25','C25/30','C30/37','C35/45']),
                          dc=rng.choice(['DCL','DCM','DCH']), zona=zona, nivel=level,
                          solicitare=load, critic=zona=='reazem')
            pool = [s for s in self.pool(ctx,cancel) if not set(tipare(s,p,ctx)).intersection(hard)]
            if not pool: continue
            ctx = replace(ctx, med=load*max(s.mrd for s in pool))
            width = p.banda_calibrare if calibration else p.banda
            eligible = sorted([s for s in pool if 1-1e-12<=s.mrd/ctx.med<=1+width+1e-12], key=lambda s:s.mrd)
            if len(eligible)<p.carduri: continue
            if not calibration:
                starts = list(range(len(eligible)))
                rng.shuffle(starts)
                for start in starts:
                    lower = eligible[start].mrd/ctx.med
                    band = [s for s in eligible[start:] if s.mrd/ctx.med<=lower+p.dispersie+1e-12]
                    if len(band)>=p.carduri:
                        eligible = band
                        break
                else: continue
            # Enumerare exhaustivă înaintea filtrării; eșantionare numai pentru compunerea cardurilor.
            candidates = rng.sample(eligible, min(len(eligible),160))
            x = matrice(candidates, ctx, p, False)
            sets = [divers(x, p.carduri, rng) for _ in range(12)]
            if n>=30 and model is not None and rng.random()>p.explorare:
                idx = max(sets, key=lambda ids:model.informativitate(
                    matrice([candidates[i] for i in ids],ctx,p,calibration)))
            else: idx = sets[0]
            distances=np.sum((x[idx,None,:]-x[np.array(idx)[None,:],:])**2,axis=2)
            np.fill_diagonal(distances,np.inf)
            if distances.min()<.0064: continue
            selected = [candidates[i] for i in idx]
            rng.shuffle(selected)
            return Intrebare(ctx, selected, seed, calibration)
        raise RuntimeError('Nicio bandă comparabilă după 80 de încercări. Modifică explicit profilul / parametrii.')

    def inregistreaza(self, q):
        c = q.context
        self.acoperire[(c.b,c.nivel,c.zona)] += 1
