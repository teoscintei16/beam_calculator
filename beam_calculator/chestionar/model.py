"""Logit online cu prior L2 și precizie Laplace diagonală acumulată."""
import numpy as np
from .trasaturi import NUME, VERSION, REGISTRU, CONTEXT, GLOBALE


class Model:
    def __init__(self, dim=None, pas=.4, l2=.001):
        self.w = np.zeros(dim or len(NUME))
        self.precizie = np.ones_like(self.w)*l2
        self.pas, self.l2, self.n = pas, l2, 0
        self.prag = 0.

    def probabilitati(self, x):
        u = x@self.w
        e = np.exp(u-u.max())
        return e/e.sum()

    def prezice(self, x):
        return int(np.argmax(x@self.w))

    def informativitate(self, x):
        # Incertitudinea comparației care decide alegerea: primii doi concurenți.
        # Penalizarea marjei evită întrebările cu un câștigător deja evident.
        utility=x@self.w
        top=np.argsort(utility)[-2:]
        delta=x[top[1]]-x[top[0]]
        variance=float(np.sum(delta*delta/self.precizie))
        margin=float(utility[top[1]]-utility[top[0]])
        return variance/(1+margin*margin)

    def actualizeaza(self, x, tip='alegere', ordine=None, indicii=()):
        x = np.asarray(x)
        grad = np.zeros_like(self.w)
        info = np.zeros_like(self.w)
        if tip in ('alegere', 'clasament'):
            remaining = list(range(len(x)))
            for chosen in (ordine or [])[:1 if tip=='alegere' else len(x)-1]:
                z = x[remaining]
                p = self.probabilitati(z)
                mean = p@z
                grad += x[chosen]-mean
                info += np.sum(p[:,None]*(z-mean)**2, axis=0)
                remaining.remove(chosen)
        elif tip == 'echivalente':
            z = x-x.mean(axis=0)
            grad = -z.T@(z@self.w)/len(x)
            info = np.mean(z*z, axis=0)
        elif tip == 'niciuna':
            prob = 1/(1+np.exp(-np.clip(x@self.w-self.prag, -35, 35)))
            grad = -np.mean(prob[:,None]*x, axis=0)
            info = np.mean((prob*(1-prob))[:,None]*x*x, axis=0)
            self.prag += .1*float(prob.mean())
            # Motivele explicite de respingere sunt indicii slabe, nu filtre hard.
            for index,direction in indicii:
                grad[index] -= .1*direction
        else:
            raise ValueError('Tip de răspuns necunoscut')
        rate = self.pas/(1+self.n/100)**.55
        self.w += rate*(grad-self.l2*self.w)
        self.precizie += info
        self.n += 1

    def export(self):
        return {'format':'beam_calculator.chestionar.model', 'versiune':VERSION, 'n':self.n,
                'trasaturi':NUME, 'ponderi':self.w.tolist(), 'precizie_diagonala':self.precizie.tolist(),
                'prag_acceptabilitate':self.prag, 'pas':self.pas, 'l2':self.l2,
                'normalizare':{name:scale for name,(_,scale) in REGISTRU.items()},
                'indicatori_context':CONTEXT,'scara_interactiuni':1/3,
                'trasaturi_grinda':GLOBALE,'agregare_grinda':'media trăsăturilor pe zone; trăsăturile globale sunt rapoarte; masa fizică nu este evaluată',
                'numai_calibrare':['surplus_As','surplus_MRd','masa','surplus_regula_50'],
                'normalizare_grinda':{'familii_grinda':'familii/(2n+1)','tranzitii_grinda':'tranzitii/(2n-1)',
                    'familii_rand1_grinda':'familii_rand1/(2n+1)','tranzitii_reazem_camp':'diferente/(2n)',
                    'continuitate_rand1':'1-schimbari_rand1/(2n-1)','surplus_regula_50':'media(As_camp/(0.5*max_As_reazeme)-1)'},
                'interval_95':(1.96/np.sqrt(self.precizie)).tolist(),
                'incertitudine':'Laplace diagonală; ignoră corelațiile, intervale aproximative'}
