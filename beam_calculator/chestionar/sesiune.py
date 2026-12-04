from dataclasses import asdict
from pathlib import Path
import json
import random
import math
from collections import Counter
import numpy as np
from .sectiune import Parametri
from .intrebari import Intrebare, Generator, tipare
from .trasaturi import matrice, NUME, eticheta
from .model import Model
from .lexicografic import Lexicografic
from .jurnal import Jurnal
from ..propunere.reguli import Reguli

REGULI_TEXT = {'mix_doar_rand1':'Fără rânduri mixte în rândurile 2 și 3',
               'fara_mix':'Fără rânduri mixte', 'max_doua_randuri':'Cel mult două rânduri',
               'max_diametru_25':'Diametrul maxim 25 mm'}
REGULI_TEXT.update({f'mix_max_trepte_{n}':f'Cel mult {n} trepte între diametrele unui rând mixt' for n in (1,2)})
REGULI_TEXT.update({f'max_familii_{n}':f'Cel mult {n} familii pe grindă (câmp și reazem numărate separat)' for n in (3,4)})
INDICII = {'prea multe bare':[('bare',1)],'bare prea groase':[('diametru_max',1)],
           'rând mixt':[(f'mix_rand{i}',1) for i in (1,2,3)],'rândul 2 inutil':[('bare_rand2',1)],
           'diametre prea multe':[('diametre_distincte',1)],'rând 1 prea plin':[('umplere_rand1',1)],
           'rând 1 prea gol':[('umplere_rand1',-1)],'prea multă armătură':[('surplus_As',1)]}
INDICII.update({'prea multe familii':[('familii_grinda',1)],'prea multe tranziții':[('tranzitii_grinda',1)],
                'primul rând discontinuu':[('continuitate_rand1',-1)]})
for _lo,_hi in [(0,250),(250,350),(350,500),(500,100000)]:
    for _n in (2,3,4,5):
        REGULI_TEXT[f'bare_rand1_{_hi}_{_n}']=f'Cel mult {_n} bare în rândul 1 pentru {_lo} < b ≤ {_hi} mm'


class Sesiune:
    def __init__(self, cale, p=None, seed=2026):
        self.jurnal = Jurnal(cale)
        events = self.jurnal.citeste()
        if not events:
            (p or Parametri()).valideaza()
            self.jurnal.scrie('config',{'parametri':asdict(p or Parametri()),'seed':seed,'versiune':2})
        try: self.reconstruieste()
        except Exception:
            self.jurnal.inchide()
            raise

    def reconstruieste(self):
        events = self.jurnal.citeste()
        config = next(d for _,t,d in events if t=='config')
        if config.get('versiune') not in (1,2): raise ValueError('Versiune de jurnal nesuportată')
        self.p = Parametri(**config['parametri'])
        self.p.valideaza()
        self.seed = config['seed']
        self.model = Model()
        self.lex = Lexicografic(self.p.reguli(),continua=self.p.mod=='continua')
        if self.p.mod=='continua':
            from .continua import GeneratorContinua
            self.generator=GeneratorContinua(self.p)
        else: self.generator = Generator(self.p)
        self.hard, self.respinse, self.raspunsuri, self.intrebari = set(),set(),[],{}
        self.never, self.excluderi, self.acceptari, self.contradictii = Counter(), Counter(), Counter(), []
        revisions = {d['raspuns_id']:d['raspuns'] for _,t,d in events if t=='revizie'}
        answered = set()
        for ident, tip, d in events:
            if tip=='intrebare': self.intrebari[ident] = d
            elif tip=='regula':
                (self.hard if d['confirmata'] else self.respinse).add(d['cheie'])
            elif tip=='raspuns':
                d = {**d, 'raspuns':revisions.get(ident,d['raspuns'])}
                d['revizuit'] = ident in revisions
                answered.add(d['intrebare_id'])
                self._invata(ident,d)
        pending = [(i,d) for i,d in self.intrebari.items() if i not in answered]
        self.curenta = pending[-1] if pending else None

    def _invata(self, ident, d):
        stored = self.intrebari[d['intrebare_id']]
        q = Intrebare.din_dict(stored['intrebare'])
        r = d['raspuns']
        x = matrice(q.solutii,q.context,self.p,q.calibrare)
        hints=[(NUME.index(name),direction) for reason in r.get('motive',[]) for name,direction in INDICII.get(reason,[])
               if (name!='surplus_As' or q.calibrare) and (name not in ('familii_grinda','tranzitii_grinda','continuitate_rand1') or self.p.mod=='continua')]
        self.model.actualizeaza(x,r['tip'],r.get('ordine'),hints)
        self.generator.inregistreaza(q)
        for i in r.get('niciodata',[]):
            self.never.update(set(tipare(q.solutii[i],self.p,q.context)))
        if r['tip'] in ('alegere','clasament'):
            chosen = q.solutii[r['ordine'][0]]
            self.acceptari.update(set(tipare(chosen,self.p,q.context)))
            for pattern in set(k for s in q.solutii for k in tipare(s,self.p,q.context))-set(tipare(chosen,self.p,q.context)):
                self.excluderi[pattern]+=1
            if q.repetata_din:
                old = next((v for _,v in self.raspunsuri if v['intrebare_id']==q.repetata_din),None)
                if old and old['raspuns']['tip'] in ('alegere','clasament'):
                    oq = Intrebare.din_dict(self.intrebari[q.repetata_din]['intrebare'])
                    if oq.solutii[old['raspuns']['ordine'][0]].cfg != chosen.cfg:
                        self.contradictii.append((ident,q.repetata_din))
        self.raspunsuri.append((ident,d))
        if len(self.raspunsuri)%10==0:
            self.lex.antreneaza([(Intrebare.din_dict(self.intrebari[v['intrebare_id']]['intrebare']),v['raspuns'])
                                for _,v in self.raspunsuri])

    def genereaza(self, cancel=None):
        """Pur pentru worker-ul GUI: nu atinge SQLite sau ponderile."""
        n = len(self.raspunsuri)
        seed = self.seed+n*100003
        rng = random.Random(seed)
        if n and (n+1)%self.p.repetare_la==0:
            # Numai întrebări încă admise de regulile hard curente.
            previous = [(i,d) for i,d in self.intrebari.items() if
                        not any(set(tipare(s,self.p,Intrebare.din_dict(d['intrebare']).context)).intersection(self.hard)
                                for s in Intrebare.din_dict(d['intrebare']).solutii)]
            if previous:
                ident, stored = rng.choice(previous)
                q = Intrebare.din_dict(stored['intrebare'])
                rng.shuffle(q.solutii)
                q.seed, q.repetata_din = seed, ident
                return q
        return self.generator.urmatoarea(seed,n,self.model,self.hard,cancel)

    def prezinta(self, q):
        if hasattr(q.context,'campuri')!=(self.p.mod=='continua'):
            raise ValueError('Tipul întrebării diferă de modul sesiunii; folosește un jurnal separat.')
        x = matrice(q.solutii,q.context,self.p,q.calibrare)
        data = {'intrebare':q.ca_dict(),'predictie':self.model.prezice(x),'predictie_lex':self.lex.prezice(q),
                'probabilitati':self.model.probabilitati(x).tolist(),'n_antrenare':len(self.raspunsuri)}
        ident = self.jurnal.scrie('intrebare',data)
        self.intrebari[ident] = data
        self.curenta = (ident,data)
        return ident

    def raspunde(self, r, secunde):
        if not self.curenta: raise ValueError('Nu există întrebare activă')
        ident, stored = self.curenta
        q = Intrebare.din_dict(stored['intrebare'])
        n = len(q.solutii)
        if r['tip'] not in ('alegere','clasament','echivalente','niciuna'): raise ValueError('Răspuns invalid')
        order = r.get('ordine',[])
        if r['tip']=='alegere' and (len(order)!=1 or order[0] not in range(n)): raise ValueError('Alege un card')
        if r['tip']=='clasament' and sorted(order)!=list(range(n)): raise ValueError('Clasament incomplet')
        if any(i not in range(n) for i in r.get('niciodata',[])): raise ValueError('Card invalid')
        if r['tip'] in ('alegere','clasament') and order[0] in r.get('niciodata',[]): raise ValueError('Soluția ideală este marcată „niciodată”')
        if r['tip']=='niciuna' and not (r.get('motive') or r.get('comentariu','').strip()): raise ValueError('Notează motivul pentru „niciuna”')
        if not np.isfinite(secunde) or secunde<0: raise ValueError('Timp invalid')
        data = {'intrebare_id':ident,'raspuns':r,'secunde':secunde}
        rid = self.jurnal.scrie('raspuns',data)
        self._invata(rid,data)
        self.curenta = None
        return stored

    def propuneri(self):
        candidates=[k for k in REGULI_TEXT if (self.never[k]>=3 or (self.excluderi[k]>=12 and self.acceptari[k]==0))
                    and k not in self.hard|self.respinse]
        # Nu propune mai multe praguri ale aceleiași reguli în același dialog.
        selected=[]
        for k in candidates:
            group=k.rsplit('_',1)[0] if k.startswith(('bare_rand1_','mix_max_trepte_','max_familii_')) else k
            if k.startswith(('bare_rand1_','mix_max_trepte_','max_familii_')) and any(x.startswith(group+'_') for x in list(self.hard)+selected):
                continue
            selected.append(k)
        return selected

    def regula(self, key, confirmed):
        if key not in REGULI_TEXT: raise ValueError('Regulă necunoscută')
        self.jurnal.scrie('regula',{'cheie':key,'confirmata':bool(confirmed)})
        (self.hard if confirmed else self.respinse).add(key)

    def revizuieste(self, rid, r):
        previous = next(d for i,d in self.raspunsuri if i==rid)
        n = len(self.intrebari[previous['intrebare_id']]['intrebare']['solutii'])
        if r['tip']!='alegere' or len(r.get('ordine',[]))!=1 or r['ordine'][0] not in range(n):
            raise ValueError('Revizia cere o soluție ideală validă')
        self.jurnal.scrie('revizie',{'raspuns_id':rid,'raspuns':r})
        self.reconstruieste()

    def scoruri(self):
        # Reviziile și repetițiile nu sunt probe independente de generalizare.
        rows = []
        for _,d in self.raspunsuri:
            st = self.intrebari[d['intrebare_id']]
            if d.get('revizuit') or st['intrebare'].get('repetata_din'): continue
            r = d['raspuns']
            if r['tip'] in ('alegere','clasament'):
                rows.append((st['predictie']==r['ordine'][0],st['predictie_lex']==r['ordine'][0],
                             st['intrebare']['calibrare'],st['intrebare']['context']))
        return rows

    def raport(self):
        scores = self.scoruri()
        last = scores[-50:]
        lines = ['Sistemul tău de armare — '+('grinzi continue' if self.p.mod=='continua' else 'secțiuni'),
                 f'{len(self.raspunsuri)} răspunsuri; {len(last)} predicții independente în fereastra recentă.']
        if last:
            a,b = np.mean([[x[0],x[1]] for x in last],axis=0)
            lines += [f'Acuratețe ultimele 50: liniar {a:.1%}; lexicografic {b:.1%}.']
            wins=sum(x[0] and not x[1] for x in last)
            losses=sum(x[1] and not x[0] for x in last)
            discord= wins+losses
            # McNemar exact bilateral pe predicțiile pereche, nu pe scorul de antrenare.
            pvalue=min(1.,2*sum(math.comb(discord,k) for k in range(min(wins,losses)+1))/2**discord)
            significant = len(last)>=30 and wins>losses and pvalue<.05
            lines += ['Modelul liniar prezice semnificativ mai bine; alegerile sugerează compromisuri.' if significant
                      else 'Nu există încă dovezi suficiente că preferințele sunt sau nu lexicografice.']
            for label,flag in [('Comparabile',False),('Calibrare',True)]:
                subset = [x for x in last if x[2]==flag]
                if subset: lines += [f'{label}: liniar {np.mean([x[0] for x in subset]):.1%}, lexicografic {np.mean([x[1] for x in subset]):.1%}, n={len(subset)}.']
        calibration=[]
        for _,d in self.raspunsuri:
            st=self.intrebari[d['intrebare_id']]
            r=d['raspuns']
            if st['intrebare']['calibrare'] and r['tip'] in ('alegere','clasament'):
                q=Intrebare.din_dict(st['intrebare'])
                chosen=q.solutii[r['ordine'][0]]
                complexity=lambda s:s.familii if hasattr(s,'zone') else len(s.cfg)
                simpler=[s for s in q.solutii if s.As<chosen.As and complexity(s)>complexity(chosen)]
                if simpler: calibration.append(chosen.As/min(s.As for s in simpler)-1)
        if calibration:
            tradeoff='familii pe grindă' if self.p.mod=='continua' else 'rânduri'
            lines += [f'În {len(calibration)} întrebări de calibrare ai acceptat până la {max(calibration):.1%} surplus As pentru mai puține {tradeoff}. '
                      'Este o observație din răspunsuri, nu un prag hard estimat cu certitudine.']
        else: lines += ['Nu există încă observații suficiente pentru surplusul de As acceptat în schimbul unui rând mai puțin.']
        lines += ['', 'Preferințe (coeficient pe trăsătură normalizată; IC 95% aproximativ):']
        ci = 1.96/np.sqrt(self.model.precizie)
        for i in np.argsort(-np.abs(self.model.w))[:18]:
            w, half = self.model.w[i],ci[i]
            confidence = 'susținută în aproximația diagonală' if abs(w)>half else 'incertă'
            direction=('tendință spre valori '+('mai mari' if w>0 else 'mai mici')) if abs(w)>1e-8 else 'fără direcție estimată'
            lines.append(f'Preferință pentru {eticheta(NUME[i])}: {direction}; w={w:.3f}, IC [{w-half:.3f}, {w+half:.3f}], {confidence}.')
        lines += ['Intervalele ignoră corelațiile dintre trăsături. Simetria și colțurile groase sunt constante în profil și nu pot fi învățate.',
                  '', 'Reguli hard confirmate: '+(', '.join(REGULI_TEXT[k] for k in sorted(self.hard)) or 'niciuna'),
                  'Ordine lexicografică: '+' → '.join(c.cheie+(f' (prag={c.prag}, trepte={c.trepte})' if c.cheie=='diametru_max' else '') for c in self.lex.criterii),
                  f'Contradicții la întrebări repetate: {len(self.contradictii)}.',
                  'Profilele și barele preferate după lățime sunt parametri configurați, nu reguli deduse.',
                  '', 'Acoperire (b / nivel / zonă):']
        for key in sorted(self.hard):
            lines.insert(-2,f'{REGULI_TEXT[key]}: confirmată explicit; {self.never[key]} marcaje „niciodată”, '
                            f'{self.excluderi[key]} evitări, {self.acceptari[key]} acceptări istorice ale tiparului exclus.')
        for b in (200,250,300,350,400,450,500,600):
            for zona in ('camp','reazem'):
                if self.p.mod=='sectiune': lines.append(f'{b} / {zona}: '+', '.join(str(self.generator.acoperire[(b,n,zona)]) for n in range(3)))
        if self.p.mod=='continua':
            lines += ['Acoperire grinzi continue (deschideri / solicitare mică, medie, mare):']
            for count in range(self.p.deschideri_min,self.p.deschideri_max+1):
                lines.append(f'{count} deschideri: '+', '.join(str(self.generator.acoperire[(count,n,'continua')]) for n in range(3)))
            lines += ['Reazemele interioare au configurație comună verificată pe ambele părți. As câmp > 50% din maximul reazemelor vecine.',
                      'Familiile și tranzițiile sunt evaluate pe toată grinda; surplusul global folosește suma ariilor pe zone, nu masa fizică.']
        failures = Counter((len(x[3]['campuri']) if 'campuri' in x[3] else x[3]['b'],x[3]['nivel'],x[3]['zona']) for x in scores if not x[0])
        lines += ['', 'Cele mai multe erori: '+str(failures.most_common(5)),
                  'Domeniu: secțiune simplu armată. ξ critic = 0,25 implicit pentru DCM/DCH, conform P100-1/2013; '
                  'ρmax efectiv = min(plafon configurat, 0,8·ξ_lim·fcd/fyd). Verificarea completă P100, armătura comprimată, ancorările și fasonarea nu sunt incluse.']
        return '\n'.join(lines)

    def exporta(self, folder):
        folder = Path(folder)
        folder.mkdir(parents=True,exist_ok=True)
        r = self.p.reguli()
        # Motorul nu are diametru minim dependent de DC: exportul folosește maximul limitelor.
        r.diametru_minim=max(self.p.diametru_min_dc.values())
        if self.p.mod=='continua':
            r.criterii_continua=self.lex.criterii
            r.reazem_comun='da'
            r.procent_camp=.5
            r.permite_redistribuire=False
        else: r.criterii_simpla = self.lex.criterii
        r.profile = [self.p.profil()]
        r.oprire_la_primul_profil = False
        if 'mix_doar_rand1' in self.hard: r.mix_doar_rand1 = True
        if 'fara_mix' in self.hard: r.permite_diametre_mixte = False
        if 'max_doua_randuri' in self.hard:
            for profile in r.profile: profile.max_randuri=min(profile.max_randuri,2)
        if 'max_diametru_25' in self.hard:
            for profile in r.profile: profile.max_diametru=min(profile.max_diametru,25)
        if any(key.startswith('bare_rand1_') for key in self.hard):
            r.bare_rand1_dupa_latime=[[b,self.p.max_bare[0]] for b in (250,350,500,100000)]
        for key in self.hard:
            if key.startswith('max_familii_'):
                limit=int(key.rsplit('_',1)[1])
                r.max_familii=min(r.max_familii,limit) if r.max_familii else limit
            if key.startswith('mix_max_trepte_'): r.mix_max_trepte=min(r.mix_max_trepte,int(key.rsplit('_',1)[1]))
            if key.startswith('bare_rand1_'):
                _,_,width,limit=key.split('_')
                for entry in r.bare_rand1_dupa_latime:
                    if entry[0]==int(width): entry[1]=min(entry[1],int(limit))
                # Aplică tabelul în profile; el este acum o limită confirmată.
                r.profile[0].max_bare_rand1='auto'
        r.salveaza(folder/'reguli_armare.json')
        # Verifică imediat că formatul este acceptat de loader-ul real.
        assert Reguli.incarca(folder/'reguli_armare.json').ca_dict()==r.ca_dict()
        (folder/'model_liniar.json').write_text(json.dumps(self.model.export(),ensure_ascii=False,indent=2),encoding='utf-8')
        (folder/'regulile_mele.txt').write_text(self.raport(),encoding='utf-8')
        (folder/'parametri_chestionar.json').write_text(json.dumps(asdict(self.p),ensure_ascii=False,indent=2),encoding='utf-8')
        (folder/'note_export.txt').write_text(
            f'Format verificat prin Reguli.incarca. Mod învățat: {self.p.mod}; celălalt set de criterii păstrează valorile implicite.\n'
            'Profilul de explorare este configurat, nu dedus. Grinzile continue folosesc reazeme comune și regula strictă de 50%.\n'
            'Motorul are un singur diametru minim: exportul folosește maximul limitelor pe DC (conservator).\n'
            'Limitele ξ/ρ și benzile chestionarului nu sunt chei ale motorului; sunt păstrate în parametri_chestionar.json.\n'
            'Importul regulilor de preferință nu înlocuiește verificarea structurală a grinzii.\n',encoding='utf-8')
        return folder
