"""Motorul de propunere a armării longitudinale.

    propune(grinda, reguli) -> Propunere
    aplica(grinda, solutie)            # scrie armarea în datele deschiderilor

Pașii (docs/motor_armare.md):
1. modelul: zonele grinzii (câmpuri, reazeme exterioare, reazeme interioare – comune sau nu), cu
   secțiunile și momentele din nucleul de calcul; la simetrie forțată, zonele simetrice devin o entitate;
2. pentru fiecare profil, în ordine: variantele valide ale fiecărei entități (reguli hard), ordonate cu
   comparatorul local; în câmp variantele depind de armarea aleasă pe reazeme (regula de 50 %);
3. căutare globală (beam search) peste entități, cu comparatorul global; la o grindă simplă e exhaustivă;
4. verificarea finală a fiecărei deschideri cu nucleul de calcul (`calculeaza`).
"""

from __future__ import annotations

import time
from copy import deepcopy
from dataclasses import dataclass, field, replace
from functools import cmp_to_key

from ..calcul import calculeaza
from ..date_intrare import DateInvalide
from ..proiect import GrindaProiect, date_grinda, seteaza_configuratie
from .cautare import Cautare, FaraSolutie, Memorie, comparator_grinda
from .etrieri import aplica_etrieri, propune_etrieri
from .metrici_stare import metrici_complete
from .model import Model, construieste_model, raport_minim, reazem_comun, redistribuire  # noqa: F401 – API-ul modulului
from .reguli import Profil, Reguli


# ---------------------------------------------------------------- rezultatul


@dataclass
class Solutie:
    variante: dict  # zona.id → Varianta
    metrici: dict
    profil: int  # indexul profilului
    armare: list  # pe deschideri: {"jos": cfg, "st": cfg, "dr": cfg}
    etrieri: list = field(default_factory=list)  # EtrieriDeschidere pe deschideri (gol = nepropuși)
    # redistribuirea reazem → câmp folosită (intrari["redistribuire_camp"] pe deschideri); None = nu se atinge
    redistribuire_camp: list | None = None
    reazeme_rand1: tuple[int, ...] | None = None

    @property
    def ok_etrieri(self) -> bool:
        return all(e.ok for e in self.etrieri)

    def text(self, model: Model) -> list[str]:
        return [f"{z.eticheta}: {self.variante[z.id].text}" for z in model.zone]


@dataclass
class Propunere:
    status: str  # "ok" | "insuficient" | "date"
    model: Model | None = None
    reguli: Reguli | None = None
    solutie: Solutie | None = None
    alternative: list = field(default_factory=list)
    mesaje: list = field(default_factory=list)
    diagnostic: list = field(default_factory=list)  # de ce au căzut profilele încercate
    verificare: list = field(default_factory=list)  # pe deschideri, după aplicare: {eticheta, ok, probleme}
    timp: float = 0.0

    @property
    def profil(self) -> Profil | None:
        return self.reguli.profile[self.solutie.profil] if self.solutie and self.reguli else None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


# ---------------------------------------------------------------- API


def copie_de_lucru(grinda: GrindaProiect) -> GrindaProiect:
    """Grinda cu `intrari` proprii, pe care se poate încerca o armare; ce nu se modifică (datele ETABS, rezultatele,
    diagrama V_G) rămâne comun cu originalul. Mult mai rapid decât `deepcopy`."""
    return replace(grinda, deschideri=[replace(d, intrari=_copie(d.intrari)) for d in grinda.deschideri])


_COMUNE = ("diagrama_V_G", "surse")


def _copie(x):
    if isinstance(x, dict):
        return {k: v if k in _COMUNE else _copie(v) for k, v in x.items()}
    return [_copie(v) for v in x] if isinstance(x, list) else x


def _solutie(model: Model, reguli: Reguli, stare: dict, ip: int) -> Solutie:
    variante = {z.id: stare[model.entitate_zonei[k]] for k, z in enumerate(model.zone)}
    armare = [{} for _ in range(model.n)]
    for z in model.zone:
        for p in z.parti:
            armare[p.deschidere][p.fata] = variante[z.id].cfg
    return Solutie(variante, metrici_complete(model, reguli, stare), ip, armare, reazeme_rand1=tuple(model.reazeme_rand1))


def propune(grinda: GrindaProiect, reguli: Reguli | None = None) -> Propunere:
    """Propunerea armării. Cu redistribuirea reazem → câmp activă (`Reguli.redistribuire_camp`): din start, toate
    reazemele pornesc cu momentul negativ redus; altfel, doar dacă grinda e insuficientă se caută δ minim pe
    reazemele deficitare. Soluția poartă δ folosit (`Solutie.redistribuire_camp`), scris de `aplica`."""
    from .. import redistribuire_camp as rc
    t0 = time.perf_counter()
    reguli = reguli or Reguli()
    s = rc.Setari.din_reguli(reguli)
    lucru = copie_de_lucru(grinda)
    rc.sterge(lucru)  # se pornește mereu de la momentele din calcul (δ vechi nu se moștenesc)
    if s.activa and s.din_start:
        rc.start(lucru, s)
    p = _propune(lucru, reguli, t0)
    if p.status == "insuficient" and s.activa:
        try:
            delte, motive = rc.necesar(lucru, reguli, s)
        except DateInvalide:
            delte, motive = None, []
        if delte is not None:
            rc.seteaza(lucru, delte, s, "necesar")
            p2 = _propune(lucru, reguli, t0)
            if p2.ok:
                p = p2
                p.mesaje.insert(0, "Redistribuire reazem → câmp: " + "; ".join(rc.text(lucru)))
            else:
                p.mesaje.append("Nici cu redistribuirea reazem → câmp nu se găsește o soluție.")
        for m in motive:
            p.mesaje.append(f"Redistribuirea reazem → câmp nu ajunge: {m}.")
    elif p.ok and rc.are(lucru):
        p.mesaje.insert(0, "Redistribuire reazem → câmp: " + "; ".join(rc.text(lucru)))
    if p.status == "insuficient" and not s.activa:
        p.mesaje.append("Se poate încerca redistribuirea din reazeme în câmp sau toate redistribuirile, în ordine "
                        "(Redistribuiri → Automat).")
    delte_finale = [deepcopy(d.intrari.get("redistribuire_camp")) for d in lucru.deschideri]
    for sol in ([p.solutie] if p.solutie else []) + list(p.alternative):
        sol.redistribuire_camp = delte_finale
    p.timp = time.perf_counter() - t0
    return p


def _propune(grinda: GrindaProiect, reguli: Reguli, t0: float) -> Propunere:
    try:
        model = construieste_model(grinda, reguli)
    except DateInvalide as ex:
        return Propunere("date", reguli=reguli, mesaje=list(ex.erori), timp=time.perf_counter() - t0)

    memorie = Memorie()
    gasite: list[tuple[tuple[dict, tuple], int]] = []  # ((entitate → variantă, cheia comparatorului), profilul)
    diagnostic = []
    rezerva = False
    for doar_rezerva in (False, True):  # profilele de rezervă: doar dacă cele obișnuite nu dau nimic
        if gasite:
            break
        for ip, profil in enumerate(reguli.profile):
            if bool(profil.rezerva) != doar_rezerva:
                continue
            try:
                sol = Cautare(model, reguli, profil, memorie).cauta()
            except FaraSolutie as ex:
                diagnostic.append(f"Profil {profil.nume}: {ex}")
                continue
            gasite += [(x, ip) for x in sol]
            rezerva = doar_rezerva
            if reguli.oprire_la_primul_profil or doar_rezerva:
                break

    if not gasite:
        return Propunere("insuficient", model, reguli, diagnostic=diagnostic,
                         mesaje=["Nicio soluție în profilele definite (armarea maximă nu ajunge): încearcă "
                                 "redistribuirile – între reazeme, reazem → câmp, în plan, pe verticală."]
                         + (["Se poate încerca redistribuirea pe verticală, cu grinda aliniată de pe etajele "
                             "vecine."] if reguli.redistribuire_verticala else []),
                         timp=time.perf_counter() - t0)

    compara = comparator_grinda(model, reguli).compara
    gasite.sort(key=cmp_to_key(lambda a, b: compara(a[0][1], b[0][1]) or (a[1] - b[1])))
    # aceeași armare poate ieși din mai multe profile (cu `oprire_la_primul_profil` oprit): o singură dată
    unice, vazute = [], set()
    for (stare, _), ip in gasite:
        cheie = tuple(stare[e].cfg for e in sorted(stare))
        if cheie not in vazute:
            vazute.add(cheie)
            unice.append((stare, ip))
    de_afisat = 1 + max(0, int(reguli.alternative))
    solutii = [_solutie(model, reguli, stare, ip) for stare, ip in unice[:de_afisat]]
    mesaje = list(model.mesaje)
    memorie_etrieri: dict = {}

    def etrieri(solutie: Solutie) -> list:
        g = copie_de_lucru(grinda)
        aplica(g, solutie, etrieri=False)
        return propune_etrieri(g, reguli, memorie_etrieri)

    if reguli.propune_etrieri:
        for s in solutii:
            s.etrieri = etrieri(s)
        if not solutii[0].ok_etrieri:
            k = next((i for i, s in enumerate(solutii) if s.ok_etrieri), None)
            if k is not None:
                mesaje.append(f"Soluția cea mai bună după criterii nu are etrieri posibili "
                              f"({'; '.join(e.motiv for e in solutii[0].etrieri if not e.ok)}); s-a ales "
                              f"alternativa {k}, care are.")
                solutii.insert(0, solutii.pop(k))
            else:
                for stare, profil in unice[de_afisat:]:
                    s = _solutie(model, reguli, stare, profil)
                    s.etrieri = etrieri(s)
                    if s.ok_etrieri:
                        solutii = [s] + solutii[:de_afisat - 1]
                        mesaje.append("S-a găsit o armare verificabilă la tăiere după extinderea căutării.")
                        break
                else:
                    mesaje.append("Etrierii nu ajung pentru nicio soluție: " +
                                  "; ".join(f"{e.eticheta}: {e.motiv}" for e in solutii[0].etrieri if not e.ok))
    prop = Propunere("ok", model, reguli, solutii[0], solutii[1:], mesaje=mesaje, diagnostic=diagnostic)
    prop.verificare = verifica(grinda, solutii[0], reguli)
    if rezerva:
        prop.mesaje.append(f"Soluția folosește profilul de rezervă „{reguli.profile[solutii[0].profil].nume}”: "
                           "profilele obișnuite nu au dat nicio soluție.")
    bilant = redistribuire(model, {model.entitate_zonei[k]: solutii[0].variante[z.id]
                                   for k, z in enumerate(model.zone)}) or []
    if any(d < -1e-9 for _, d, _ in bilant):
        ced = ", ".join(f"{z} (MRd/MEd = {q:.2f}, −{-d:.1f} kNm)" for z, d, q in bilant if d < -1e-9)
        prim = ", ".join(f"{z} (+{d:.1f} kNm)" for z, d, _ in bilant if d > 1e-9)
        prop.mesaje.append(f"Redistribuire a momentelor negative: {ced} cedează, preiau {prim}.")
    prop.timp = time.perf_counter() - t0
    return prop


def aplica(grinda: GrindaProiect, solutie: Solutie, etrieri: bool = True) -> None:
    """Scrie armarea soluției în datele deschiderilor; cu `etrieri`, și etrierii propuși (dacă sunt posibili).
    Restul datelor rămân."""
    for d, a in zip(grinda.deschideri, solutie.armare):
        for k, cfg in a.items():
            seteaza_configuratie(d.intrari, k, cfg)
    if solutie.reazeme_rand1 is not None:
        for i, d in enumerate(grinda.deschideri):
            d.rand1_comun_cu_precedenta = i in solutie.reazeme_rand1
    if solutie.redistribuire_camp is not None:
        for d, v in zip(grinda.deschideri, solutie.redistribuire_camp):
            d.intrari["redistribuire_camp"] = deepcopy(v)
    if etrieri and solutie.etrieri:
        aplica_etrieri(grinda, solutie.etrieri)


def verifica(grinda: GrindaProiect, solutie: Solutie, reguli: Reguli | None = None) -> list[dict]:
    """Verificarea completă a fiecărei deschideri cu nucleul de calcul, cu armarea propusă. Cu redistribuirea
    permisă, un reazem cu MRd ≥ prag · MEd apare ca avertizare (deficitul e preluat de alte reazeme)."""
    from .. import redistribuire as _red
    prag = (reguli.raport_minim_redistribuire if reguli is not None and reguli.permite_redistribuire else None)
    g = copie_de_lucru(grinda)
    aplica(g, solutie)
    out = []
    nume = {"jos": "câmp", "st": "reazem stânga", "dr": "reazem dreapta"}
    calcule = []
    for i, d in enumerate(g.deschideri):
        try:
            calcule.append(calculeaza(date_grinda(d.intrari, g.materiale, d.eticheta or f"D{i + 1}", d.lumina())))
        except DateInvalide as ex:
            calcule.append(ex)
    comun = {}
    if reguli is None or reguli.redistribuire_reazem_comun:
        p_comun = reguli.raport_minim_redistribuire if reguli is not None else _red.PRAG_IMPLICIT
        for t in _red.analizeaza(g, [None if isinstance(r, DateInvalide) else _red.momente_calcul(r)
                                     for r in calcule], p_comun):
            if t.ok:
                comun[t.cedeaza] = _red.text(g, t)
    for i, d in enumerate(g.deschideri):
        et = d.eticheta or f"D{i + 1}"
        r = calcule[i]
        if isinstance(r, DateInvalide):
            out.append({"eticheta": et, "ok": False, "probleme": list(r.erori), "avertizari": []})
            continue
        prob, av = [], []
        for k, s in r.sectiuni.items():
            if not s.ok_moment and (i, k) in comun:
                av.append(f"{nume[k]}: acoperit prin redistribuire pe reazemul comun – {comun[(i, k)]}")
            elif not s.ok_moment and prag is not None and k != "jos" and s.M_Rd >= prag * s.M_Ed - 1e-6:
                av.append(f"{nume[k]}: MRd = {s.M_Rd:.1f} < MEd = {s.M_Ed:.1f} kNm (MRd/MEd = "
                          f"{s.M_Rd / s.M_Ed:.2f}), acoperit prin redistribuire")
            elif not s.ok_moment:
                prob.append(f"{nume[k]}: MRd = {s.M_Rd:.1f} < MEd = {s.M_Ed:.1f} kNm")
            if not s.ok_rho_min:
                prob.append(f"{nume[k]}: ρ = {s.rho:.4f} < ρmin = {s.rho_min:.4f}")
        if not r.ok_completare:
            prob.append("câmp: As sub 50 % din armătura reazemelor (7.3)")
        for v in r.limite:
            if not v.ok:
                (prob if v.blocheaza else av).append(v.text)
        if any(not v["ok"] for v in r.ductilitate):
            prob.extend(m for m in r.mesaje if "ductilitate insuficientă" in m)
        if not r.forte_taietoare.ok_etrieri:
            prob.append(f"etrierii nu mai sunt suficienți: VRd,s = {r.forte_taietoare.V_Rd_s:.1f} < "
                        f"Vetr = {r.forte_taietoare.V_etr:.1f} kN (forța tăietoare crește cu MRd)")
        f = r.forte_taietoare
        if f.inclinate_necesare and not f.ok_inclinate:
            prob.append(f"bare înclinate necesare: A_si,nec = {f.Asi_nec:.0f} mm²/direcție"
                        + (f" > {f.inclinate[0]}Ø{f.inclinate[1]:g} = {f.Asi_eff:.0f} mm²" if f.inclinate else
                           " (nepropuse)"))
        elif f.inclinate_necesare:
            av.append(f"bare înclinate {f.inclinate[0]}Ø{f.inclinate[1]:g} / direcție (A_si,nec = {f.Asi_nec:.0f} mm²)")
        if r.cuplare.activa:
            av.append(f"grindă scurtă (L₀/h = {r.cuplare.L_pe_h:.2f} ≤ 3): posibilă grindă de cuplare, armare diagonală")
        out.append({"eticheta": et, "ok": not prob, "probleme": prob, "avertizari": av,
                    "inclinate": f.inclinate_necesare and not f.ok_inclinate, "cuplare": r.cuplare.activa})
    return out
