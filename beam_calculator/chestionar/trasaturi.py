"""Registru extensibil de funcții pe soluții. Scalări fixe, versionate."""
import numpy as np
from .. import armare as arm

VERSION = 2
REGISTRU = {}


def trasatura(nume, scara=1):
    def register(fn):
        REGISTRU[nume] = (fn, scara)
        return fn
    return register


@trasatura('bare', 18)
def bare(s, c, p, amin): return arm.bare(s.cfg)


@trasatura('randuri', 3)
def randuri(s, c, p, amin): return len(s.cfg)


def _rand(i):
    def calc(s, c, p, amin): return arm.bare_rand(s.cfg[i]) if len(s.cfg) > i else 0
    return calc


for _i in range(3):
    trasatura(f'bare_rand{_i+1}', 6)(_rand(_i))


@trasatura('diametru_max', 32)
def diamax(s, c, p, amin): return arm.diametru_max(s.cfg)


@trasatura('diametru_min', 32)
def diamin(s, c, p, amin): return min(arm.diametre(s.cfg))


@trasatura('diametre_distincte', 6)
def distincte(s, c, p, amin): return len(arm.diametre(s.cfg))


def _mix(i):
    def calc(s, c, p, amin): return int(len(s.cfg) > i and arm.este_mixt(s.cfg[i]))
    return calc


for _i in range(3):
    trasatura(f'mix_rand{_i+1}')(_mix(_i))


@trasatura('trepte_mix', 8)
def trepte_mix(s, c, p, amin):
    ds = sorted(p.diametre)
    return max(ds.index(max(d for _, d in r))-ds.index(min(d for _, d in r)) for r in s.cfg)


@trasatura('trepte_intre_randuri', 8)
def trepte_randuri(s, c, p, amin):
    idx = [sorted(p.diametre).index(arm.diametru_max_rand(r)) for r in s.cfg]
    return max(idx)-min(idx)


@trasatura('diametru_rand2_vs_1')
def relatie(s, c, p, amin):
    return int(np.sign(arm.diametru_max_rand(s.cfg[1])-arm.diametru_max_rand(s.cfg[0]))) if len(s.cfg)>1 else 0


@trasatura('umplere_rand1')
def umplere(s, c, p, amin):
    dm = arm.diametru_max_rand(s.cfg[0])
    gap = max(dm, p.agregat+5, 20, p.vibrare)
    # Capacitate echivalentă la diametrul mediu al rândului mixt.
    n = arm.bare_rand(s.cfg[0])
    avg = sum(n0*d for n0, d in s.cfg[0])/n
    cap = max(1, int((c.b-2*p.c_lat-2*c.etrier+gap)/(avg+gap)))
    return n/cap


@trasatura('abatere_rand1_preferat', 6)
def preferat(s, c, p, amin):
    return arm.bare_rand(s.cfg[0]) - next(n for b, n in [(250,3),(350,4),(500,5),(100000,6)] if c.b<=b)


@trasatura('rezerva_spatiu', 100)
def rezerva(s, c, p, amin): return s.rezerva


@trasatura('surplus_As')
def surplus(s, c, p, amin): return s.As/amin-1


@trasatura('surplus_MRd')
def raport(s, c, p, amin): return s.mrd/c.med-1


@trasatura('masa', 40)
def masa(s, c, p, amin): return s.As*.00785


@trasatura('simetrie')
def simetrie(s, c, p, amin):
    return int(all(arm.ordine_rand(r) == arm.ordine_rand(r)[::-1] for r in s.cfg))


@trasatura('colturi_groase')
def colturi(s, c, p, amin):
    return int(all(arm.ordine_rand(r)[0] == arm.diametru_max_rand(r) for r in s.cfg))


CONTEXT = ['ingust', 'mediu', 'lat', 'solicitare_mica', 'solicitare_mare', 'reazem', 'camp']
NUME = list(REGISTRU) + [f'{n}@{c}' for c in CONTEXT for n in REGISTRU]
GLOBALE = ['familii_grinda','tranzitii_grinda','familii_rand1_grinda',
           'tranzitii_reazem_camp','continuitate_rand1','surplus_regula_50']
NUME += GLOBALE
ETICHETE = {
    'bare':'numărul total de bare', 'randuri':'numărul de rânduri',
    'bare_rand1':'numărul de bare din rândul 1', 'bare_rand2':'numărul de bare din rândul 2',
    'bare_rand3':'numărul de bare din rândul 3', 'diametru_max':'diametrul maxim',
    'diametru_min':'diametrul minim', 'diametre_distincte':'numărul de diametre distincte',
    'mix_rand1':'folosirea unui rând mixt pe rândul 1', 'mix_rand2':'folosirea unui rând mixt pe rândul 2',
    'mix_rand3':'folosirea unui rând mixt pe rândul 3', 'trepte_mix':'diferența de trepte pe un rând mixt',
    'trepte_intre_randuri':'diferența de trepte între rânduri', 'diametru_rand2_vs_1':'diametrul rândului 2 față de rândul 1',
    'umplere_rand1':'umplerea primului rând', 'abatere_rand1_preferat':'abaterea de la umplerea de referință după lățime',
    'rezerva_spatiu':'rezerva de spațiu liber', 'surplus_As':'surplusul de arie de oțel',
    'surplus_MRd':'rezerva de rezistență', 'masa':'masa de oțel pe metru', 'simetrie':'simetria dispunerii',
    'colturi_groase':'barele cele mai groase la colțuri'}
ETICHETE_CONTEXT = dict(zip(CONTEXT,['la grinzi înguste','la grinzi medii','la grinzi late',
    'la solicitare mică','la solicitare mare','la reazem','în câmp']))
ETICHETE.update(dict(zip(GLOBALE,['numărul de familii pe grindă','schimbările între zone consecutive de același tip',
    'numărul de familii ale primului rând','diferențele de dispunere reazem–câmp',
    'continuitatea primului rând între zone de același tip','rezerva peste regula de 50% din câmp'])))


def eticheta(nume):
    base,*context=nume.split('@')
    return ETICHETE[base]+(' '+ETICHETE_CONTEXT[context[0]] if context else '')


def vector(s, c, p, amin, calibrare=False):
    if hasattr(s,'zone'):
        return vector_grinda(s,c,p,amin,calibrare)
    base = np.array([fn(s, c, p, amin)/scale for fn, scale in REGISTRU.values()], dtype=float)
    # Costul cantității se învață separat, numai pe întrebările cu bandă largă.
    if not calibrare:
        for name in ('surplus_As', 'surplus_MRd', 'masa'):
            base[list(REGISTRU).index(name)] = 0
    indicators = [c.b<=250, 250<c.b<=400, c.b>400, c.solicitare<.6, c.solicitare>=.6,
                  c.zona=='reazem', c.zona=='camp']
    # Interacțiunile sunt mai puternic regularizate prin scalarea lor fixă.
    return np.concatenate([base]+[base*flag/3 for flag in indicators]+[np.zeros(len(GLOBALE))])


def vector_grinda(s,c,p,amin,calibrare=False):
    from .continua import metrici_grinda
    result=np.mean([vector(v,ctx,p,v.As,calibrare) for v,ctx in zip(s.zone,c.zone)],axis=0)
    if calibrare:
        result[NUME.index('surplus_As')]=s.As/amin-1
    # Masa fizică necesită ancorări/lungimi de fasonare; nu inventăm un deviz din ariile pe zone.
    for i,name in enumerate(NUME):
        if name.split('@')[0]=='masa': result[i]=0
    metrics=metrici_grinda(c,s)
    same_type_edges=2*c.n-1
    row_changes=sum(a.cfg[0]!=b.cfg[0] for seq in (s.reazeme,s.campuri) for a,b in zip(seq,seq[1:]))
    global_values=[metrics['familii']/len(s.zone),metrics['tranzitii']/same_type_edges,
                   metrics['familii_rand1']/len(s.zone),
                   sum(field.cfg!=support.cfg for i,field in enumerate(s.campuri) for support in s.reazeme[i:i+2])/(2*c.n),
                   1-row_changes/same_type_edges,
                   np.mean([field.As/(.5*max(s.reazeme[i].As,s.reazeme[i+1].As))-1 for i,field in enumerate(s.campuri)]) if calibrare else 0]
    result[-len(GLOBALE):]=global_values
    return result


def matrice(solutii, ctx, p, calibrare=False):
    amin = min(s.As for s in solutii)
    return np.array([vector(s, ctx, p, amin, calibrare) for s in solutii])
