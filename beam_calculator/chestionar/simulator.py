"""Inginer virtual reproductibil; evaluare pe întrebări separate de antrenare."""
import argparse
import json
from pathlib import Path
import numpy as np
from .model import Model
from .intrebari import Generator
from .sectiune import Parametri
from .trasaturi import matrice, NUME
from .lexicografic import Lexicografic
from ..propunere.reguli import Criteriu


def benchmark(seed=19, n=600, runs=5):
    p=Parametri(diametre=[14,16,20,25],max_bare=[4,4,4],max_randuri=2)
    gen=Generator(p)
    questions=[gen.urmatoarea(seed*1000+i,i) for i in range(160)]
    xs=[matrice(q.solutii,q.context,p,q.calibrare) for q in questions]
    truth=np.zeros(len(NUME))
    for key,value in {'bare':-3,'randuri':-5,'diametru_max':-1.5,'mix_rand1':-1,'mix_rand2':-2,'surplus_As':-3}.items():
        truth[NUME.index(key)]=value
    train,test=xs[:100],xs[100:]
    target=[int(np.argmax(x@truth)) for x in test]
    checkpoints=list(range(20,n+1,20))
    curves={'aleator':[],'activ':[]}
    for run in range(runs):
        for mode in curves:
            rng=np.random.default_rng(seed+run)
            model=Model()
            accuracy=[]
            for step in range(1,n+1):
                pool=rng.choice(len(train),12,replace=False)
                idx=int(pool[0])
                if mode=='activ' and step>30 and rng.random()>.25:
                    idx=int(max(pool,key=lambda i:model.informativitate(train[i])))
                x=train[idx]
                choice=int(np.argmax(x@truth)) if rng.random()>.05 else int(rng.integers(len(x)))
                model.actualizeaza(x,'alegere',[choice])
                if step in checkpoints:
                    accuracy.append(float(np.mean([model.prezice(x)==y for x,y in zip(test,target)])))
            curves[mode].append(accuracy)
    lex_truth=Lexicografic(p.reguli())
    lex_truth.criterii=[Criteriu('bare'),Criteriu('randuri'),Criteriu('diametru_max',prag=2,trepte=1),
                       Criteriu('randuri_mixte'),Criteriu('arie')]
    learned=Lexicografic(p.reguli())
    learned.antreneaza([(q,{'tip':'alegere','ordine':[lex_truth.prezice(q)]}) for q in questions[:100]])
    lex_accuracy=float(np.mean([learned.prezice(q)==lex_truth.prezice(q) for q in questions[100:]]))
    return {'seed':seed,'runs':runs,'noise':.05,'train_questions':100,'test_questions':60,
            'checkpoints':checkpoints,'curves':curves,'lex_accuracy':lex_accuracy,
            'truth':dict(zip(NUME,truth.tolist())),
            'note':'Întrebări de armare reale; date test separate; rezultate valabile pentru acest inginer virtual, nu garanție universală.'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=Path('docs/chestionar_validare'))
    parser.add_argument('--seed',type=int,default=19)
    args=parser.parse_args()
    result=benchmark(args.seed)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'rezultate.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,4.5))
    for name,runs in result['curves'].items():
        values=np.array(runs)
        mean=values.mean(axis=0)
        error=values.std(axis=0)/np.sqrt(len(values))
        ax.plot(result['checkpoints'],mean,label=name)
        ax.fill_between(result['checkpoints'],mean-error,mean+error,alpha=.18)
    ax.set(xlabel='Răspunsuri',ylabel='Acuratețe pe 60 de întrebări separate',ylim=(0,1),title='Inginer virtual · medie ± eroare standard, 5 rulări')
    ax.grid(alpha=.2)
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output/'invatare.png',dpi=150)
    print(json.dumps({k:v for k,v in result.items() if k not in ('truth','curves')},ensure_ascii=True))
    print({k:np.round(np.mean(v,axis=0),3).tolist() for k,v in result['curves'].items()})


if __name__=='__main__': main()
