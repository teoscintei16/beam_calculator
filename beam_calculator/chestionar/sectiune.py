"""Adapter peste nucleul existent. Unități: mm, MPa, mm², kNm."""
from dataclasses import dataclass, field, asdict, replace
import math
from .. import armare as arm
from ..materiale import Beton
from ..propunere import candidati
from ..propunere.reguli import Reguli, Profil
from ..propunere.zone import Sectiune


@dataclass
class Parametri:
    diametre: list = field(default_factory=lambda: [12, 14, 16, 18, 20, 22, 25, 28, 32])
    c_lat: float = 25
    agregat: float = 16
    vibrare: float = 25
    vertical: float = 25
    xi_lim: float = .45
    # P100-1/2013 §5.3.4.1.2(5), prin §5.4.4.1.2 și pentru DCM.
    xi_critic: dict = field(default_factory=lambda: {"DCL": .45, "DCM": .25, "DCH": .25})
    diametru_min_dc: dict = field(default_factory=lambda: {"DCL": 12, "DCM": 14, "DCH": 14})
    # Plafoane suplimentare de explorare; ξ limitează și ρ în modelul simplu armat.
    rho_max: dict = field(default_factory=lambda: {"DCL": .04, "DCM": .025, "DCH": .02})
    max_bare: list = field(default_factory=lambda: [6, 4, 4])
    max_randuri: int = 3
    mix_trepte: int = 3
    banda: float = .10
    dispersie: float = .06
    banda_calibrare: float = .50
    carduri: int = 4
    calibrare_la: int = 8
    repetare_la: int = 13
    explorare: float = .25
    max_configuratii: int = 1000000
    mod: str = 'sectiune'
    deschideri_min: int = 2
    deschideri_max: int = 4
    variante_pe_zona: int = 16
    cautare_continua: int = 256

    def valideaza(self):
        if self.mod not in ('sectiune','continua'):
            raise ValueError('Modul trebuie să fie sectiune sau continua.')
        if any(type(x) is not int for x in (self.deschideri_min,self.deschideri_max,self.variante_pe_zona,self.cautare_continua)):
            raise ValueError('Limitele căutării continue trebuie să fie întregi.')
        if not 2<=self.deschideri_min<=self.deschideri_max<=6 or not 5<=self.variante_pe_zona<=40 or not 32<=self.cautare_continua<=2000:
            raise ValueError('Grinzi continue: 2–6 deschideri, 5–40 variante/zonă, 32–2000 configurații în căutare.')
        numeric=[*self.diametre,self.c_lat,self.agregat,self.vibrare,self.vertical,self.xi_lim,
                 self.banda,self.dispersie,self.banda_calibrare,self.explorare,*self.rho_max.values(),
                 *self.xi_critic.values(),*self.diametru_min_dc.values()]
        if any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in numeric):
            raise ValueError('Parametrii numerici trebuie să fie numere finite.')
        if any(type(x) is not int for x in [*self.max_bare,self.max_randuri,self.carduri,self.calibrare_la,self.repetare_la,self.mix_trepte,self.max_configuratii]):
            raise ValueError('Numărul de bare, rânduri, carduri și frecvențele trebuie să fie întregi.')
        if not self.diametre or any(d <= 0 or d > 40 for d in self.diametre):
            raise ValueError("Diametrele trebuie să fie în (0, 40] mm.")
        if len(set(self.diametre)) != len(self.diametre):
            raise ValueError("Diametre duplicate.")
        if not 1 <= self.max_randuri <= 3 or len(self.max_bare) != 3 or any(not 2 <= n <= 12 for n in self.max_bare):
            raise ValueError("Profil: 1–3 rânduri, 2–12 bare pe fiecare rând.")
        if not 3 <= self.carduri <= 5 or not 0 < self.dispersie <= self.banda <= self.banda_calibrare:
            raise ValueError("Verifică numărul de carduri și benzile de comparabilitate.")
        if not 0 < self.xi_lim <= .6 or any(not 0 < self.rho_max.get(dc, 0) <= .04 for dc in ('DCL', 'DCM', 'DCH')):
            raise ValueError("Limite ξ sau ρ invalide.")
        if any(not 0 < self.xi_critic.get(dc, 0) <= .6 or not 0 < self.diametru_min_dc.get(dc,0) <= max(self.diametre)
               for dc in ('DCL','DCM','DCH')):
            raise ValueError('Limitele pe clase de ductilitate sunt invalide.')
        if min(self.c_lat, self.agregat, self.vertical) <= 0 or not 0 <= self.vibrare <= 50:
            raise ValueError("Geometrie invalidă.")
        if min(self.calibrare_la, self.repetare_la, self.mix_trepte) < 1 or not 0 <= self.explorare <= 1:
            raise ValueError("Frecvențe / explorare invalide.")
        if not 1<=self.max_configuratii<=2000000:
            raise ValueError('Bugetul explicit al enumerării trebuie să fie între 1 și 2.000.000 configurații.')

    def reguli(self):
        self.valideaza()
        return Reguli(diametre=self.diametre, diametru_minim=min(self.diametre),
                      min_bare_rand1=2, randuri_maxim=self.max_randuri,
                      acoperire_laterala=self.c_lat, spatiu_vibrare=max(20, self.vibrare),
                      diametru_max_agregat=self.agregat, mix_max_trepte=self.mix_trepte, mix_diametru_mic=0.0,
                      mix_doar_rand1=False, mix_doar_daca_aduce_avantaj=False,
                      rand_superior_max_bare_rand1=False, rand_superior_diametru_max_rand1=False)

    def profil(self):
        return Profil("Explorare chestionar", self.max_randuri, max(self.diametre),
                      str(self.max_bare[0]), self.max_bare[1], self.max_bare[2], True)


@dataclass(frozen=True)
class Context:
    b: float = 300
    h: float = 550
    c: float = 25
    etrier: float = 8
    beton: str = "C25/30"
    dc: str = "DCM"
    zona: str = "reazem"
    med: float = 100
    nivel: int = 1
    solicitare: float = .5
    critic: bool = True

    def sectiune(self, cfg, p):
        beton = Beton.din_clasa(self.beton)
        rho = max(.26 * beton.fctm / 500, .0013)
        if self.dc in ("DCM", "DCH"):
            rho = max(rho, .5 * beton.fctm / 500)
        # Același e pe toate rândurile: conservator, compatibil cu nucleul.
        e = max(p.vertical, arm.diametru_max(cfg))
        return Sectiune(self.b, self.h, self.c, self.etrier, e, beton.fcd, 500 / 1.15, rho)


@dataclass(frozen=True)
class Solutie:
    cfg: tuple
    As: float
    mrd: float
    d: float
    rho: float
    xi: float
    liber: float
    rezerva: float

    @property
    def text(self):
        return arm.text(self.cfg)


def evalueaza(ctx, cfg, p, reguli=None):
    r = reguli or p.reguli()
    sec = ctx.sectiune(cfg, p)
    d = sec.d(cfg)
    if d <= 0 or any(not candidati.incape(row, ctx.b, ctx.etrier, r) for row in cfg):
        return None
    ys = arm.y_randuri(cfg, ctx.c, ctx.etrier, sec.e)
    if ys[-1] + arm.diametru_max_rand(cfg[-1]) / 2 > ctx.h - ctx.c - ctx.etrier:
        return None
    area = arm.arie(cfg)
    rho = area / (ctx.b * d)
    xi = area * sec.fyd / (.8 * ctx.b * sec.fcd * d)
    xi_lim = min(p.xi_lim,p.xi_critic[ctx.dc]) if ctx.critic else p.xi_lim
    rho_lim = min(p.rho_max[ctx.dc],.8*xi_lim*sec.fcd/sec.fyd)
    if min(arm.diametre(cfg)) < p.diametru_min_dc[ctx.dc]: return None
    if rho < sec.rho_min - 1e-12 or rho > rho_lim + 1e-12 or xi > xi_lim + 1e-12:
        return None
    gaps = [(ctx.b - 2*p.c_lat - 2*ctx.etrier - sum(n*dia for n, dia in row)) /
            (arm.bare_rand(row)-1) for row in cfg]
    reserve = min(g-r.spatiu_liber(arm.diametru_max_rand(row)) for g, row in zip(gaps, cfg))
    return Solutie(cfg, area, sec.M_Rd(cfg, r), d, rho, xi, min(gaps), reserve)


def genereaza(ctx, p, cancel=None):
    r = p.reguli()
    ds=r.diametre_profil(p.profil())
    counts=[len(candidati._randuri(ds,2,n,True,ctx.b,ctx.etrier,r)) for n in p.max_bare]
    total=counts[0]*(1+(counts[1] if p.max_randuri>=2 else 0)+(counts[1]*counts[2] if p.max_randuri>=3 else 0))
    if total>p.max_configuratii:
        raise ValueError(f'Profilul produce {total:,} configurații, peste bugetul explicit {p.max_configuratii:,}. '
                         'Redu numărul permis de bare / diametre sau mărește explicit bugetul. Nu s-au omis candidați.')
    out=[]
    for i,cfg in enumerate(candidati.genereaza(p.profil(), r, ctx.b, ctx.etrier)):
        if i%1024==0 and cancel and cancel(): raise RuntimeError('Generare întreruptă')
        s=evalueaza(ctx,cfg,p,r)
        if s is not None: out.append(s)
    return out
