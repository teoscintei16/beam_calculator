"""Un set de situații diferite pentru motorul de propunere, nucleu și raport, plus verificarea
invarianților pe fiecare. Folosit de tests/test_scenarii.py și, direct, ca script:

    python -m tests.scenarii            # rulează tot și afișează un rezumat
    python -m tests.scenarii --aleator 300
"""

from __future__ import annotations

import json
import math
import random
import sys
import traceback
from copy import deepcopy
from dataclasses import dataclass, field

from beam_calculator import armare as arm
from beam_calculator.calcul import calculeaza
from beam_calculator.date_intrare import DateInvalide
from beam_calculator.proiect import (
    GrindaProiect,
    Proiect,
    configuratie,
    date_grinda,
    deschideri_manuale,
)
from beam_calculator.propunere import Profil, Reguli, aplica, propune
from beam_calculator.raport import raport_proiect


@dataclass
class Scenariu:
    nume: str
    grinda: GrindaProiect
    reguli: Reguli = field(default_factory=Reguli)
    asteptat: str | None = None  # "ok" / "insuficient" / "date"; None = oricare


def _grinda(M, b=300, h=550, L=6.0, dc="DCM", beton="C30/37", etrieri=((10, 100, 2),), c=25.0, e=None,
            comun=True, Mmax_capete=None, VG=80.0) -> GrindaProiect:
    """M: pe deschideri (M reazem stânga, M câmp, M reazem dreapta) ≥ 0; b, h, L, dc: valoare sau listă."""
    n = len(M)
    lista = lambda v: list(v) if isinstance(v, (list, tuple)) else [v] * n  # noqa: E731
    b, h, L, dc = lista(b), lista(h), lista(L), lista(dc)
    g = GrindaProiect("S", armare_continua=comun)
    g.materiale.update(beton=beton, c_inf=c, c_sup=c, e=e)
    g.deschideri = deschideri_manuale(n)
    for i, (d, (st, camp, dr)) in enumerate(zip(g.deschideri, M)):
        x = d.intrari
        x.update(b=float(b[i]), h=float(h[i]), L=float(L[i]), dc=dc[i])
        x["eforturi"]["I"]["M_min"] = -st
        x["eforturi"]["J"]["M_min"] = -dr
        x["eforturi"]["camp"]["M_max"] = camp
        if Mmax_capete:
            x["eforturi"]["I"]["M_max"], x["eforturi"]["J"]["M_max"] = Mmax_capete[i]
        x["eforturi"]["I"]["V_G"] = VG
        x["eforturi"]["J"]["V_G"] = -VG
        x["etrieri"] = [list(s) for s in etrieri]
    return g


def _r(**kw) -> Reguli:
    r = Reguli()
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def scenarii_fixe() -> list[Scenariu]:
    S = Scenariu
    s = [
        # --- o deschidere
        S("simplă obișnuită", _grinda([(120, 90, 140)]), asteptat="ok"),
        S("momente zero", _grinda([(0, 0, 0)]), asteptat="ok"),
        S("doar câmp", _grinda([(0, 150, 0)]), asteptat="ok"),
        S("doar reazeme", _grinda([(200, 0, 180)]), asteptat="ok"),
        S("moment pozitiv mare pe reazeme (seism)", _grinda([(250, 60, 260)], Mmax_capete=[(180, 190)]), asteptat="ok"),
        S("foarte mare → profil de rezervă", _grinda([(420, 250, 430)]), asteptat="ok"),
        S("insuficientă", _grinda([(500, 300, 500)], b=250, h=400), asteptat="insuficient"),
        # 3Φ14 (minimul) nu încape în 200 mm cu 5 cm între bare: insuficientă cu regulile implicite
        S("îngustă b = 200", _grinda([(60, 50, 70)], b=200, h=450), asteptat="insuficient"),
        S("îngustă b = 200, minim 2 bare", _grinda([(60, 50, 70)], b=200, h=450), _r(min_bare_rand1=2),
          asteptat="ok"),
        S("lată b = 800, înaltă", _grinda([(900, 600, 950)], b=800, h=1000), asteptat="ok"),
        S("joasă h = 300", _grinda([(40, 30, 45)], b=300, h=300), asteptat="ok"),
        S("DCL", _grinda([(120, 90, 140)], dc="DCL"), asteptat="ok"),
        S("DCH, beton slab", _grinda([(120, 90, 140)], dc="DCH", beton="C20/25"), asteptat="ok"),
        S("beton foarte bun", _grinda([(300, 200, 300)], beton="C50/60"), asteptat="ok"),
        S("acoperire 50, etrieri Ø12 × 4", _grinda([(200, 150, 210)], b=400, h=600, c=50, etrieri=((12, 100, 4),)),
          asteptat="ok"),
        S("e explicit 40", _grinda([(300, 200, 320)], e=40.0), asteptat="ok"),
        S("lipsește DC", _grinda([(100, 80, 100)], dc=""), asteptat="date"),
        S("L = 0", _grinda([(100, 80, 100)], L=0.0), asteptat="date"),
        S("b = 0", _grinda([(100, 80, 100)], b=0.0), asteptat="date"),
        S("beton necunoscut", _grinda([(100, 80, 100)], beton="C31/38"), asteptat="date"),
        S("momente negative în câmp (doar M_min)", _grinda([(100, -40, 100)]), asteptat="ok"),
        # --- grinzi continue
        S("2 deschideri", _grinda([(80, 90, 200), (190, 70, 85)]), asteptat="ok"),
        S("3 deschideri, câmp central mare", _grinda([(80, 90, 210), (200, 160, 205), (210, 90, 85)]), asteptat="ok"),
        S("8 deschideri", _grinda([(80, 90, 210)] + [(200, 80, 210)] * 6 + [(210, 90, 85)]), asteptat="ok"),
        S("secțiuni diferite", _grinda([(80, 90, 200), (190, 70, 220), (210, 90, 85)], b=[300, 400, 250],
                                       h=[550, 700, 500]), asteptat="ok"),
        S("reazeme separate", _grinda([(80, 90, 200), (150, 70, 85)], comun=False), asteptat="ok"),
        S("o deschidere fără DC", _grinda([(80, 90, 200), (190, 70, 85)], dc=["DCM", ""]), asteptat="date"),
        S("continuă cu o deschidere insuficientă", _grinda([(80, 90, 200), (700, 500, 720)], b=[300, 250],
                                                            h=[550, 400]), asteptat="insuficient"),
        S("DC diferite pe deschideri", _grinda([(80, 90, 200), (190, 70, 85)], dc=["DCL", "DCH"]), asteptat="ok"),
        S("deschideri scurte (cuplare)", _grinda([(300, 50, 300), (300, 50, 300)], L=1.2, h=600), asteptat="ok"),
        # --- reguli schimbate
        S("simetrie forțată, 3 deschideri", _grinda([(80, 90, 210), (200, 70, 160), (150, 90, 85)]),
          _r(simetrie_fortata=True), asteptat="ok"),
        S("simetrie forțată, 2 deschideri", _grinda([(80, 90, 200), (190, 70, 85)]), _r(simetrie_fortata=True),
          asteptat="ok"),
        S("simetrie forțată, reazeme separate", _grinda([(80, 90, 200), (150, 70, 85)], comun=False),
          _r(simetrie_fortata=True), asteptat="ok"),
        S("redistribuire", _grinda([(80, 90, 255), (240, 70, 200), (195, 90, 85)]), _r(permite_redistribuire=True),
          asteptat="ok"),
        S("redistribuire, o deschidere (fără reazem interior)", _grinda([(120, 90, 140)]),
          _r(permite_redistribuire=True), asteptat="ok"),
        S("max 3 familii", _grinda([(80, 90, 210)] + [(200, 80, 210)] * 3 + [(210, 90, 85)]),
          _r(max_familii=3, familii_separate_pe_tip=False), asteptat="ok"),
        S("fără rânduri mixte", _grinda([(380, 250, 400)]), _r(permite_diametre_mixte=False), asteptat="ok"),
        S("rânduri mixte și pe rândul 2", _grinda([(380, 250, 400)]), _r(mix_doar_rand1=False), asteptat="ok"),
        S("o bară în rândul 2", _grinda([(250, 150, 260)]), _r(min_bare_rand_superior=1), asteptat="ok"),
        S("fără raport maxim", _grinda([(120, 90, 140)]), _r(raport_maxim=0.0), asteptat="ok"),
        S("toleranță constructivă 0", _grinda([(40, 30, 45)]), _r(toleranta_constructiva=0.0), asteptat="ok"),
        S("fără regula de 50 %", _grinda([(250, 20, 260)]), _r(procent_camp=0.0), asteptat="ok"),
        S("metoda simplificată", _grinda([(300, 200, 320)]), _r(metoda_Mrd="simplificat"), asteptat="ok"),
        S("toate profilele comparate", _grinda([(250, 150, 260)]), _r(oprire_la_primul_profil=False), asteptat="ok"),
        S("căutare foarte îngustă", _grinda([(80, 90, 210), (200, 70, 205), (210, 90, 85)]),
          _r(latime_cautare=10, variante_per_zona=3), asteptat="ok"),
        S("fără alternative", _grinda([(120, 90, 140)]), _r(alternative=0), asteptat="ok"),
        S("diametre 12–32", _grinda([(600, 400, 620)], b=400, h=700), _r(diametre=[12.0, 14, 16, 20, 25, 32],
                                                                            diametru_minim=12.0), asteptat="ok"),
        S("un singur diametru", _grinda([(120, 90, 140)]), _r(diametre=[16.0]), asteptat=None),
        S("diametre sub minim", _grinda([(120, 90, 140)]), _r(diametre=[10.0, 12.0]), asteptat="insuficient"),
        S("acoperire laterală uriașă", _grinda([(120, 90, 140)]), _r(acoperire_laterala=200.0), asteptat="insuficient"),
        S("un singur profil, 1 rând", _grinda([(250, 150, 260)]),
          _r(profile=[Profil("unic", 1, 28.0, "", 0, 0, True)]), asteptat=None),
        S("profil fără rândul 1 limitat numeric", _grinda([(250, 150, 260)], b=400),
          _r(profile=[Profil("p", 2, 25.0, "3", 2, 0, False)]), asteptat="ok"),
        S("toate criteriile dezactivate", _grinda([(80, 90, 200), (190, 70, 85)]),
          _r(criterii_simpla=[], criterii_continua=[]), asteptat="ok"),
        S("lățime cu o bară per rând max 2", _grinda([(120, 90, 140)], b=200), _r(bare_rand1_dupa_latime=[[100000, 2]]),
          asteptat=None),
    ]
    return s


def scenarii_aleatoare(n: int, seed: int = 1) -> list[Scenariu]:
    rnd = random.Random(seed)
    out = []
    for k in range(n):
        nd = rnd.choice([1, 1, 2, 3, 4, 5])
        b = [rnd.choice([250, 300, 350, 400, 500]) for _ in range(nd)]
        h = [rnd.choice([400, 450, 500, 550, 600, 700, 800]) for _ in range(nd)]
        M = []
        for i in range(nd):
            cap = 0.0008 * b[i] * h[i] ** 2 / 1000 * rnd.uniform(0.05, 1.3)  # ordinul de mărime al capacității
            M.append((round(cap * rnd.uniform(0.3, 1.2), 1), round(cap * rnd.uniform(0, 0.8), 1),
                      round(cap * rnd.uniform(0.3, 1.2), 1)))
        r = Reguli()
        r.simetrie_fortata = rnd.random() < 0.2
        r.permite_redistribuire = rnd.random() < 0.2
        r.reazem_comun = rnd.choice(["grinda", "da", "nu"])
        r.metoda_Mrd = rnd.choice(["nucleu", "nucleu", "simplificat"])
        r.permite_diametre_mixte = rnd.random() < 0.8
        r.oprire_la_primul_profil = rnd.random() < 0.8
        if rnd.random() < 0.2:
            r.max_familii = rnd.choice([3, 4, 5])
        g = _grinda(M, b=b, h=h, L=[rnd.choice([3.0, 4.5, 6.0, 7.5]) for _ in range(nd)],
                    dc=[rnd.choice(["DCL", "DCM", "DCH"]) for _ in range(nd)],
                    beton=rnd.choice(["C20/25", "C25/30", "C30/37", "C35/45", "C40/50"]),
                    etrieri=((rnd.choice([8, 10, 12]), rnd.choice([100, 150]), rnd.choice([2, 4])),),
                    c=rnd.choice([20.0, 25.0, 30.0, 40.0]), e=rnd.choice([None, 25.0, 40.0]),
                    comun=rnd.random() < 0.7)
        out.append(Scenariu(f"aleator {k}", g, r))
    return out


# ---------------------------------------------------------------- invarianți


def verifica(sc: Scenariu, cu_raport: bool = True) -> list[str]:
    """Rulează scenariul și întoarce problemele găsite (listă goală = în regulă)."""
    probleme: list[str] = []
    g0 = deepcopy(sc.grinda)
    try:
        p = propune(sc.grinda, sc.reguli)
    except Exception:
        return [f"propune a ridicat o excepție:\n{traceback.format_exc()}"]
    if json.dumps(_stare(sc.grinda)) != json.dumps(_stare(g0)):
        probleme.append("propune a modificat grinda")
    if sc.asteptat and p.status != sc.asteptat:
        probleme.append(f"status {p.status}, așteptat {sc.asteptat}: {p.mesaje + p.diagnostic}")
    r = sc.reguli
    if p.ok:
        if p.solutie.profil >= len(r.profile):
            probleme.append("profil inexistent")
        prof = r.profile[p.solutie.profil]
        sol = [p.solutie] + p.alternative
        if len({json.dumps(arm.ca_json(v.cfg)) + z for s in sol for z, v in s.variante.items()}) < len(sol[0].variante):
            probleme.append("soluții incomplete")
        texte = [tuple(v.text for v in s.variante.values()) for s in sol]
        if len(set(texte)) != len(texte):
            probleme.append("alternative duplicate")
        for s in sol:
            probleme += _reguli_hard(p, s, r, prof if s is p.solutie else r.profile[s.profil])
        # verificarea finală: fără redistribuire, flexiunea trebuie să treacă
        if p.solutie.etrieri and p.solutie.ok_etrieri:
            for v in p.verificare:
                if any("etrierii" in x for x in v["probleme"]):
                    probleme.append(f"etrierii propuși nu trec verificarea: {v['eticheta']}")
        for v in p.verificare:
            flex = [x for x in v["probleme"] if "etrierii" not in x
                    and not ("(7.3)" in x and r.procent_camp < 0.5)]  # regula de 50 % slăbită de utilizator
            if flex:
                probleme.append(f"verificarea nucleului pică la încovoiere: {v['eticheta']}: {flex}")
        # aplicarea și citirea înapoi
        g = deepcopy(sc.grinda)
        aplica(g, p.solutie)
        for d, a in zip(g.deschideri, p.solutie.armare):
            for k in ("jos", "st", "dr"):
                if configuratie(d.intrari, k) != a[k]:
                    probleme.append(f"aplica: {d.eticheta} {k} diferă")
        zf = p.model.zona_fetei
        for i, (a, b) in enumerate(zip(p.solutie.armare, p.solutie.armare[1:])):
            comun = zf[(i, "dr")] == zf[(i + 1, "st")]
            rand1 = i + 1 in p.model.reazeme_rand1
            if comun and a["dr"] != b["st"]:
                probleme.append("reazem comun cu armări diferite")
            if rand1 and (a["dr"][0] != b["st"][0] or not g.deschideri[i + 1].rand1_comun_cu_precedenta):
                probleme.append("rândul continuu diferă între fețele reazemului")
            vrea_comun = (g.armare_continua and r.reazem_comun != "nu" or r.reazem_comun == "da") and not (
                r.reazem_separat_la_latimi_diferite
                and abs(g.deschideri[i].intrari["b"] - g.deschideri[i + 1].intrari["b"]) > r.toleranta_latime)
            if (comun or rand1) != vrea_comun or rand1 != (vrea_comun and r.calareti_locali):
                probleme.append(f"reazemul {i + 1}: continuitatea diferă de regulile proiectului")
        pr = Proiect(grinzi=[g])
        try:
            if json.dumps(Proiect.din_dict(json.loads(json.dumps(pr.ca_dict()))).ca_dict()) != json.dumps(pr.ca_dict()):
                probleme.append("proiectul nu se citește identic după aplicare")
        except Exception:
            probleme.append(f"JSON proiect:\n{traceback.format_exc()}")
        if r.simetrie_fortata:
            ids = [z.id for z in p.model.zone]
            for sec in p.model.secvente:
                for i, j in [(sec[k], sec[-1 - k]) for k in range(len(sec) // 2)]:
                    if p.solutie.variante[ids[i]].cfg != p.solutie.variante[ids[j]].cfg:
                        probleme.append("simetria forțată nu e respectată")
    if cu_raport:
        try:
            h = raport_proiect(Proiect(grinzi=[sc.grinda]))
            if 'class="eroare" title' in h:
                probleme.append("raport: formule care nu s-au putut afișa")
        except Exception:
            probleme.append(f"raportul a ridicat o excepție:\n{traceback.format_exc()}")
    # nucleul pe datele inițiale nu trebuie să crape (doar DateInvalide)
    for d in sc.grinda.deschideri:
        try:
            calculeaza(date_grinda(d.intrari, sc.grinda.materiale, d.eticheta))
        except DateInvalide:
            pass
        except Exception:
            probleme.append(f"calculeaza a ridicat o excepție:\n{traceback.format_exc()}")
    return probleme


def _stare(g: GrindaProiect) -> dict:
    from dataclasses import asdict
    return asdict(g)


def _reguli_hard(p, s, r: Reguli, prof: Profil) -> list[str]:
    out = []
    for z in p.model.zone:
        v = s.variante[z.id]
        cfg = v.cfg
        et = f"{z.eticheta} {v.text}"
        if not cfg:
            out.append(f"{et}: fără bare")
            continue
        if len(cfg) > min(prof.max_randuri, r.randuri_maxim):
            out.append(f"{et}: prea multe rânduri")
        if arm.bare_rand(cfg[0]) < r.min_bare_rand1:
            out.append(f"{et}: prea puține bare în rândul 1")
        if any(arm.bare_rand(x) < r.min_bare_rand_superior for x in cfg[1:]):
            out.append(f"{et}: prea puține bare într-un rând superior")
        if r.rand_superior_max_bare_rand1 and any(arm.bare_rand(x) > arm.bare_rand(cfg[0]) for x in cfg[1:]):
            out.append(f"{et}: rândul 2 are mai multe bare decât rândul 1")
        if arm.diametru_max(cfg) > prof.max_diametru + 1e-9 or min(arm.diametre(cfg)) < r.diametru_minim - 1e-9:
            out.append(f"{et}: diametru în afara limitelor")
        if not set(arm.diametre(cfg)) <= {float(x) for x in r.diametre}:
            out.append(f"{et}: diametru care nu e în listă")
        for x in cfg:
            if arm.este_mixt(x) and not (prof.permite_mix and r.permite_diametre_mixte):
                out.append(f"{et}: rând mixt nepermis")
            for p_ in z.parti:
                from beam_calculator.propunere.candidati import incape
                if not incape(x, p_.sectiune.b, p_.sectiune.Ow, r):
                    out.append(f"{et}: rândul nu încape în b = {p_.sectiune.b:g}")
        if not v.ok_rho:
            out.append(f"{et}: ρ < ρmin")
        rmin = r.raport_minim
        if z.tip == "reazem" and r.permite_redistribuire and (r.redistribuire_reazeme == "toate" or z.interior):
            rmin = min(rmin, r.raport_minim_redistribuire)
        if v.M_Ed > 0 and v.raport < rmin - 1e-9:
            out.append(f"{et}: MRd/MEd = {v.raport:.3f} < {rmin}")
        # MRd din motor = MRd din nucleu (metoda „nucleu”)
    for i, a in enumerate(s.armare):
        if r.procent_camp > 0 and not arm.arie(a["jos"]) > r.procent_camp * max(arm.arie(a["st"]), arm.arie(a["dr"])):
            out.append(f"D{i + 1}: regula de {r.procent_camp:.0%} nu e respectată")
    if r.permite_redistribuire:
        x = [(s.variante[z.id].M_Rd - s.variante[z.id].M_Ed) for z in p.model.zone
             if z.tip == "reazem" and s.variante[z.id].M_Ed > 0]
        if -sum(d for d in x if d < 0) > sum(d for d in x if d > 0) + 1e-6:
            out.append("redistribuire: deficitul reazemelor nu e acoperit")
    if r.max_familii > 0 and s.metrici["familii"] > r.max_familii:
        out.append("prea multe familii")
    return out


def main(argv=None) -> int:
    import argparse
    import time
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser()
    a.add_argument("--aleator", type=int, default=100)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--fara-raport", action="store_true")
    x = a.parse_args(argv)
    toate = scenarii_fixe() + scenarii_aleatoare(x.aleator, x.seed)
    rele, stari = 0, {}
    t0 = time.perf_counter()
    for sc in toate:
        t = time.perf_counter()
        pr = verifica(sc, cu_raport=not x.fara_raport)
        dt = time.perf_counter() - t
        st = propune(sc.grinda, sc.reguli).status
        stari[st] = stari.get(st, 0) + 1
        if pr or dt > 5:
            rele += bool(pr)
            print(f"--- {sc.nume} ({dt:.1f}s, {st})")
            for p in pr:
                print("   ", p)
    print(f"\n{len(toate)} scenarii, {rele} cu probleme, stări {stari}, {time.perf_counter() - t0:.0f}s")
    return 1 if rele else 0


if __name__ == "__main__":
    sys.exit(main())
