"""Soluții pe grinzi continue: zone comune, familii și verificare pe fiecare parte.

Enumerarea locală rămâne exhaustivă; combinarea globală este o căutare limitată,
diversificată, fără a schimba benzile de comparabilitate sau condițiile de rezistență.
"""
from collections import Counter
from dataclasses import dataclass, replace, fields
import random
import numpy as np
from .sectiune import Context, Solutie, evalueaza
from .. import armare as arm
from ..propunere.criterii import Stat, metrici
from ..propunere.zone import Varianta


@dataclass(frozen=True)
class ContextGrinda(Context):
    campuri: tuple = ()
    reazeme: tuple = ()  # n+1 reazeme; câte una sau două secțiuni de verificat
    lungimi: tuple = ()  # metri; exclusiv pentru desenul longitudinal la scară

    @property
    def n(self): return len(self.campuri)

    @property
    def zone(self):
        return tuple(replace(parts[0], med=max(c.med for c in parts)) for parts in self.reazeme)+self.campuri

    @classmethod
    def din_dict(cls, data):
        return cls(**{**data,'campuri':tuple(Context(**c) for c in data['campuri']),
                      'reazeme':tuple(tuple(Context(**c) for c in parts) for parts in data['reazeme']),
                      'lungimi':tuple(data['lungimi'])})


@dataclass(frozen=True)
class SolutieGrinda:
    reazeme: tuple
    campuri: tuple

    @property
    def zone(self): return self.reazeme+self.campuri

    @property
    def cfg(self): return tuple(s.cfg for s in self.zone)

    @property
    def As(self):
        """Sumă de arii pe zone, NU arie a unei secțiuni și NU cantitate de oțel."""
        return sum(s.As for s in self.zone)

    @property
    def mrd(self): return sum(s.mrd for s in self.zone)

    @property
    def text(self):
        return '; '.join([f'R{i}: {s.text}' for i,s in enumerate(self.reazeme)]+
                         [f'C{i+1}: {s.text}' for i,s in enumerate(self.campuri)])

    @property
    def familii(self):
        return len({s.cfg for s in self.reazeme})+len({s.cfg for s in self.campuri})

    @property
    def tranzitii(self):
        return sum(a.cfg!=b.cfg for seq in (self.reazeme,self.campuri) for a,b in zip(seq,seq[1:]))

    @classmethod
    def din_dict(cls, data):
        def decode(items):
            return tuple(Solutie(**{**s,'cfg':arm.normalizeaza(s['cfg'])}) for s in items)
        return cls(decode(data['reazeme']),decode(data['campuri']))


def metrici_grinda(ctx, s):
    n=ctx.n
    alocare=[(c.zona,Varianta(v.cfg,v.As,c.med,v.mrd,True),Stat.din(v.cfg)) for c,v in zip(ctx.zone,s.zone)]
    secvente=[list(range(n+1)),list(range(n+1,2*n+1))]
    pairs=[]
    for seq in secvente:
        for i,j in zip(seq[:len(seq)//2],reversed(seq)):
            a,b=ctx.zone[i],ctx.zone[j]
            if (a.b,a.h)==(b.b,b.h) and abs(a.med-b.med)<=.15*max(a.med,b.med): pairs.append((i,j))
    return metrici(alocare,perechi=pairs,secvente=secvente)


def reuneste(parti):
    """O configurație comună, cu anvelopa conservatoare a capacităților și limitelor."""
    return Solutie(parti[0].cfg,parti[0].As,min(s.mrd for s in parti),min(s.d for s in parti),
                   max(s.rho for s in parti),max(s.xi for s in parti),min(s.liber for s in parti),
                   min(s.rezerva for s in parti))


def verifica(ctx, solutie, p):
    """Reevaluare independentă a soluției, inclusiv fiecare parte a reazemelor comune."""
    errors=[]
    if len(solutie.reazeme)!=ctx.n+1 or len(solutie.campuri)!=ctx.n:
        return ['Număr de zone incompatibil cu grinda']
    for j,(parts,s) in enumerate(zip(ctx.reazeme,solutie.reazeme)):
        evaluated=[evalueaza(c,s.cfg,p) for c in parts]
        if any(v is None or v.mrd+1e-8<c.med for c,v in zip(parts,evaluated)):
            errors.append(f'Reazem R{j}: rezistență/geometrie pe cel puțin o parte')
        elif reuneste(evaluated)!=s:
            errors.append(f'Reazem R{j}: mărimi salvate diferite de reevaluare')
        if s.mrd+1e-8<max(c.med for c in parts): errors.append(f'R{j}: anvelopa comună insuficientă')
    for i,(c,s) in enumerate(zip(ctx.campuri,solutie.campuri)):
        recalculated=evalueaza(c,s.cfg,p)
        if recalculated!=s or s.mrd+1e-8<c.med: errors.append(f'Câmp C{i+1}: rezistență/geometrie')
        if s.As<=.5*max(solutie.reazeme[i].As,solutie.reazeme[i+1].As)+1e-9:
            errors.append(f'Câmp C{i+1}: As trebuie să fie strict > 50% din maximul reazemelor vecine')
    return errors


class GeneratorContinua:
    def __init__(self,p):
        from .intrebari import Generator
        self.p=p
        self.local=Generator(p)
        self.acoperire=Counter()

    def inregistreaza(self,q):
        self.acoperire[(q.context.n,q.context.nivel,'continua')]+=1

    def _pool(self,parts,hard,cancel):
        from .intrebari import tipare
        pools=[{s.cfg:s for s in self.local.pool(c,cancel) if not set(tipare(s,self.p,c))&set(hard)} for c in parts]
        common=set.intersection(*(set(pool) for pool in pools))
        # Ordine stabilă: nu iterăm seturi la eșantionare.
        return [reuneste([pool[cfg] for pool in pools]) for cfg in sorted(common)]

    def _banda(self,pool,med,calibration,parts=()):
        p=self.p
        width=p.banda_calibrare if calibration else p.banda
        candidates=sorted((s for s in pool if 1<=s.mrd/med<=1+width+1e-12),key=lambda s:(s.mrd,s.cfg))
        if parts:
            ratios=np.array([[evalueaza(c,s.cfg,p).mrd/c.med for c in parts] for s in candidates])
            if not candidates: return []
            keep=np.all((ratios>=1-1e-12)&(ratios<=1+width+1e-12),axis=1)
            candidates=[s for s,k in zip(candidates,keep) if k]
            ratios=ratios[keep]
            if not candidates: return []
            if calibration: return candidates
            # Fereastră comună inclusiv pentru ambele părți ale reazemului.
            ratios=np.column_stack([np.array([s.mrd/med for s in candidates]),ratios])
            best=[]
            for index in np.unique(np.linspace(0,len(candidates)-1,min(32,len(candidates)),dtype=int)):
                mask=np.all((ratios>=ratios[index]-1e-12)&(ratios<=ratios[index]+p.dispersie+1e-12),axis=1)
                ids=np.flatnonzero(mask)
                if len(ids)>len(best): best=ids
            return [candidates[i] for i in best]
        if calibration or not candidates: return candidates
        # Aceeași fereastră pe fiecare zonă pentru toate soluțiile globale.
        right=0
        best=(0,0)
        for left,s in enumerate(candidates):
            while right<len(candidates) and (candidates[right].mrd-s.mrd)/med<=p.dispersie+1e-12: right+=1
            if right-left>best[1]-best[0]: best=left,right
        return candidates[best[0]:best[1]]

    def _combina(self,ctx,pools,rng,cancel):
        p=self.p
        # Familiile comune nu trebuie pierdute prin eșantionare locală independentă.
        frequency=Counter(s.cfg for pool in pools for s in pool)
        reduced=[]
        for pool in pools:
            common=sorted(pool,key=lambda s:(-frequency[s.cfg],s.cfg))[:p.variante_pe_zona//2]
            remaining=[s for s in pool if s not in common]
            reduced.append(common+rng.sample(remaining,min(len(remaining),p.variante_pe_zona-len(common))))
        n=ctx.n
        order=[0]
        for i in range(n): order.extend([i+1,n+1+i])
        beam=[{}]
        for zone in order:
            if cancel and cancel(): raise RuntimeError('Generare întreruptă')
            expanded=[]
            for state in beam:
                for s in reduced[zone]:
                    if zone>n:
                        i=zone-n-1
                        if s.As<=.5*max(state[i].As,state[i+1].As)+1e-9: continue
                    expanded.append({**state,zone:s})
            if not expanded: return []
            if len(expanded)>p.cautare_continua:
                def families(state):
                    return len({(i<=n,s.cfg) for i,s in state.items()})
                # Păstrăm simultan familii repetate, puține rânduri și explorare.
                k=p.cautare_continua//3
                first=sorted(expanded,key=families)[:k]
                second=sorted(expanded,key=lambda st:sum(len(s.cfg) for s in st.values()))[:k]
                randoms=rng.sample(expanded,p.cautare_continua)
                unique={}
                for st in first+second+randoms:
                    unique.setdefault(tuple((i,st[i].cfg) for i in sorted(st)),st)
                    if len(unique)>=p.cautare_continua: break
                beam=list(unique.values())
            else: beam=expanded
        return [SolutieGrinda(tuple(st[i] for i in range(n+1)),tuple(st[i] for i in range(n+1,2*n+1))) for st in beam]

    def urmatoarea(self,seed,n=0,model=None,hard=(),cancel=None,capture=None):
        from .intrebari import Intrebare, divers, tipare
        from .trasaturi import matrice
        rng=random.Random(seed)
        p=self.p
        calibration=(n+1)%p.calibrare_la==0
        cells=[(count,level) for count in range(p.deschideri_min,p.deschideri_max+1) for level in range(3)]
        for attempt in range(30):
            if cancel and cancel(): raise RuntimeError('Generare întreruptă')
            count,level=rng.choices(cells,[1/(1+self.acoperire[(k,l,'continua')])**2 for k,l in cells])[0]
            widths=[200,250,300,350,400,450,500,600]
            base=Context(b=rng.choice(widths),h=rng.randrange(350,901,50),
                         beton=rng.choice(['C25/30','C30/37']),dc=rng.choice(['DCL','DCM','DCH']),nivel=level)
            heterogen=rng.random()<.35
            neighbor=widths[widths.index(base.b)+1] if base.b<600 else 500
            sections=[replace(base,b=neighbor if heterogen and i%2 else base.b) for i in range(count)]
            supports=[(sections[0],)]+[(sections[i-1],sections[i]) for i in range(1,count)]+[(sections[-1],)]
            support_pools=[self._pool(parts,hard,cancel) for parts in supports]
            if any(not pool for pool in support_pools): continue
            demand=min(max(s.mrd for s in pool) for pool in support_pools)*rng.uniform(*[(.30,.48),(.48,.70),(.70,.90)][level])
            # Momente apropiate permit atât familii comune cât și schimbări locale.
            support_meds=[demand*rng.choice([1.,1.02,1.04]) for _ in supports]
            supports=[tuple(replace(c,med=med*(.98 if len(parts)==2 and i==0 else 1),solicitare=med/max(s.mrd for s in pool)) for i,c in enumerate(parts))
                      for parts,med,pool in zip(supports,support_meds,support_pools)]
            field_factor=rng.uniform(.68,.92)
            campuri=tuple(replace(c,zona='camp',critic=False,med=field_factor*max(support_meds[i:i+2])) for i,c in enumerate(sections))
            field_pools=[self._pool((c,),hard,cancel) for c in campuri]
            campuri=tuple(replace(c,solicitare=c.med/max(s.mrd for s in pool)) if pool else c for c,pool in zip(campuri,field_pools))
            ctx=ContextGrinda(**{f.name:getattr(base,f.name) for f in fields(Context)},
                              campuri=campuri,reazeme=tuple(supports),lungimi=tuple(rng.choice([4.,4.5,5.,5.5,6.]) for _ in sections))
            ctx=replace(ctx,zona='continua',med=sum(c.med for c in ctx.zone),
                        solicitare=demand/min(max(s.mrd for s in pool) for pool in support_pools))
            parts=list(ctx.reazeme)+[(c,) for c in ctx.campuri]
            pools=[self._banda(pool,c.med,calibration,ps) for pool,c,ps in zip(support_pools+field_pools,ctx.zone,parts)]
            if any(not pool for pool in pools): continue
            candidates=[s for s in self._combina(ctx,pools,rng,cancel) if not set(tipare(s,p,ctx))&set(hard)]
            if len(candidates)<p.carduri: continue
            x=matrice(candidates,ctx,p,False)
            sets=[divers(x,p.carduri,rng) for _ in range(12)]
            sets=[ids for ids in sets if min(np.linalg.norm(x[i]-x[j]) for k,i in enumerate(ids) for j in ids[k+1:])>=.04]
            if not sets: continue
            if capture is not None:
                capture(ctx,[[candidates[i] for i in ids] for ids in sets],calibration)
            if n>=30 and model is not None and rng.random()>p.explorare:
                selected=max(sets,key=lambda ids:model.informativitate(matrice([candidates[i] for i in ids],ctx,p,calibration)))
            else: selected=sets[0]
            solutions=[candidates[i] for i in selected]
            if any(verifica(ctx,s,p) for s in solutions): raise RuntimeError('Soluție globală inconsistentă')
            rng.shuffle(solutions)
            return Intrebare(ctx,solutions,seed,calibration)
        raise RuntimeError('Nu există set comparabil de grinzi continue după 30 de contexte. Modifică explicit profilul sau bugetul de căutare.')
