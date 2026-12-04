"""Beam search pe comparații perechi, cu semantica exactă a comparatorului motorului."""
from functools import cmp_to_key
import numpy as np
from ..propunere.criterii import Stat, metrici, compara
from ..propunere.reguli import Criteriu, CRITERII_SIMPLA, CRITERII_CONTINUA
from ..propunere.zone import Varianta


def metrici_intrebare(q):
    if hasattr(q.context,'campuri'):
        from .continua import metrici_grinda
        return [metrici_grinda(q.context,s) for s in q.solutii]
    return [metrici([(q.context.zona, Varianta(s.cfg,s.As,q.context.med,s.mrd,True),Stat.din(s.cfg))])
            for s in q.solutii]


class Lexicografic:
    def __init__(self, reguli, continua=False):
        self.reguli = reguli
        self.chei=CRITERII_CONTINUA if continua else CRITERII_SIMPLA
        self.criterii = [Criteriu(c.cheie, prag=c.prag, trepte=c.trepte) for c in self.chei]
        self.suport = 0

    def prezice(self, q):
        ms = metrici_intrebare(q)
        # Ordine canonică la egalitate; nu depinde de poziția cardului.
        ids = sorted(range(len(ms)), key=lambda i:q.solutii[i].text)
        return sorted(ids,key=cmp_to_key(lambda a,b:compara(ms[a],ms[b],self.criterii,self.reguli)))[0]

    def antreneaza(self, exemple, latime=5):
        pairs = []
        for q, response in exemple:
            if response['tip'] not in ('alegere','clasament'): continue
            m = metrici_intrebare(q)
            order = response['ordine']
            if response['tip']=='alegere':
                pairs += [(m[order[0]],m[j]) for j in range(len(m)) if j!=order[0]]
            else:
                pairs += [(m[i],m[j]) for k,i in enumerate(order) for j in order[k+1:]]
        self.suport = len(pairs)
        if not pairs: return
        options = [Criteriu(c.cheie) for c in self.chei if c.cheie!='diametru_max']
        options += [Criteriu('diametru_max',prag=p,trepte=t) for p in (0,1,2,3,6) for t in (1,2,3)]
        results = [np.array([compara(a,b,[c],self.reguli) for a,b in pairs],dtype=np.int8) for c in options]
        beam = [([],np.zeros(len(pairs),dtype=np.int8),frozenset())]
        for _ in range(len(self.chei)):
            expanded = []
            for order, outcome, used in beam:
                for i,c in enumerate(options):
                    if c.cheie in used: continue
                    value = np.where(outcome==0,results[i],outcome)
                    score = float(np.mean(value<0)+.5*np.mean(value==0))
                    expanded.append((score,order+[i],value,used|{c.cheie}))
            expanded.sort(key=lambda t:t[0],reverse=True)
            beam = [(order,value,used) for _,order,value,used in expanded[:latime]]
        self.criterii = [options[i] for i in beam[0][0]]
