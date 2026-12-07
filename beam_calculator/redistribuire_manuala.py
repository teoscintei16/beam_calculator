"""Redistribuirea din seism aleasă manual (săgețile din tabul „Schiță interactivă”): utilizatorul alege de unde și unde.

Ținta (o deschidere și un sens seismic al grinzii) cedează o reducere aleasă; grinzile bifate – aceeași grindă pe
etajele vecine (aliniată: etichetă și poziție în plan) și / sau grinzile paralele de pe etaj – preiau diferența,
proporțional cu rezerva lor, fiecare în limita tipului ei (verticală / în plan) și a reducerii combinate. Suma
S = |M_I| + |M_J| se păstrează (Σ (k − 1)·S = 0), ca la redistribuirile automate.

Înregistrările se scriu în `intrari["redistribuire_verticala"]` cu grupul `man-<id>:<j>:<sens>` și tipul fiecărui
donator ("verticala" / "plan"); reducerea țintei se împarte pe tipuri în proporția preluată de fiecare, ca limitele
pe tip să rămână corecte.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import redistribuire_plan as rp
from . import redistribuire_verticala as rv
from .proiect import GrindaProiect, Proiect

PREFIX = "man-"
TOL = 1e-9


@dataclass
class Candidat:
    membru: rv.Membru
    tip: str  # "verticala" | "plan"
    ales: bool = False

    @property
    def rezerva(self) -> float:
        """kNm (în S) pe care îi poate prelua, până la armarea maximă și limita tipului."""
        return self.membru.sus(False) * self.membru.S

    @property
    def eticheta(self) -> str:
        m = self.membru
        if self.tip == "verticala":
            return f"{m.grinda.titlu} / {m.grinda.etaj} ({m.dz:+d} etaje) D{m.j + 1}"
        return f"{m.etaj} / {m.grinda.etaj}"


def grup(g: GrindaProiect, j: int, sens: str) -> str:
    return PREFIX + rv.grup(g, j, sens)


def candidati(pr: Proiect, g: GrindaProiect, j: int, sens: str, reguli=None) -> tuple[rv.Membru, list[Candidat]]:
    """Ținta și grinzile care ar putea prelua: cele aliniate pe ±`etaje` (aceeași deschidere) și cele paralele de pe
    etaj (toate deschiderile, cu sensul corespunzător orientării)."""
    from .propunere import Reguli
    reguli = reguli or (Reguli.din_dict(pr.reguli_armare) if pr.reguli_armare else Reguli())
    sv, sp = rv.Setari.din_reguli(reguli), rp.Setari.din_reguli(reguli)
    gr = grup(g, j, sens)
    vecini = [(x, dz) for x, dz in rv.stiva(pr, g, sv, raza=sv.etaje) if x is not g]
    paralele = rp.paralele(pr, g, sp)
    toate = [g] + [x for x, _ in vecini] + [x for x, _ in paralele]
    cap_max = {x.id: rv.capacitate_maxima(x, reguli) for x in toate}
    cap_act = {x.id: rv.capacitate_actuala(x) for x in toate}
    tinta = rv.membru(g, j, sens, gr, "manual", sv.limita + sp.limita, cap_act[g.id][j], cap_max[g.id][j],
                      sv.reducere_max, eticheta=f"{g.titlu} D{j + 1}")
    out = [Candidat(rv.membru(x, j, sens, gr, rv.TIP, sv.limita, cap_act[x.id][j], cap_max[x.id][j], sv.reducere_max,
                              dz), "verticala") for x, dz in vecini]
    for x, semn in paralele:
        sx = sens if semn > 0 else rp.OPUS[sens]
        for jx in range(len(x.deschideri)):
            out.append(Candidat(rv.membru(x, jx, sx, gr, rp.TIP, sp.limita, cap_act[x.id][jx], cap_max[x.id][jx],
                                          sp.reducere_max, eticheta=f"{x.titlu} D{jx + 1}"), "plan"))
    return tinta, out


def distribuie(tinta: rv.Membru, candidati_: list[Candidat], reducere: float) -> tuple[bool, str]:
    """Ținta coboară cu `reducere` (fracțiune, în limitele ei); cei aleși preiau proporțional cu rezerva. Întoarce
    (acoperit integral, mesaj). Setează `dk` pe membri."""
    alesi = [c for c in candidati_ if c.ales]
    for c in candidati_:
        c.membru.dk = 0.0
    tinta.dk = 0.0
    if tinta.S <= TOL or reducere <= TOL:
        return True, "nimic de redistribuit"
    k_dorit = max(tinta.k0 - reducere, tinta.k_jos)
    mesaje = []
    if k_dorit > tinta.k0 - reducere + 1e-9:
        mesaje.append(f"reducerea limitată la factorul {tinta.k_jos:.3f} (limitele din reguli)")
    deficit = (tinta.k0 - k_dorit) * tinta.S
    total = sum(c.rezerva for c in alesi)
    if total <= TOL:
        return False, "alege cel puțin o grindă cu rezervă"
    acoperit = min(deficit, total)
    if acoperit < deficit - 1e-6:
        mesaje.append(f"grinzile alese preiau doar {acoperit:.0f} din {deficit:.0f} kNm")
    tinta.dk = -acoperit / tinta.S
    for c in alesi:
        c.membru.dk = c.rezerva * acoperit / total / c.membru.S
    ok = acoperit >= deficit - 1e-6 and not mesaje
    return ok, "; ".join(mesaje) or (f"ținta cedează {acoperit:.0f} kNm (factor {tinta.k:.3f}), preiau "
                                     f"{len([c for c in alesi if c.membru.dk > TOL])} grinzi")


def aplica(pr: Proiect, g: GrindaProiect, j: int, sens: str, tinta: rv.Membru, candidati_: list[Candidat]
           ) -> list[GrindaProiect]:
    """Scrie transferul ales (înlocuiește transferul manual anterior al aceleiași ținte, deschideri și sens)."""
    gr = grup(g, j, sens)
    atinse = {}
    for x in pr.grinzi:  # doar grupul acesta
        for d in x.deschideri:
            v = rv.inregistrari(d.intrari)
            rest = [r for r in v if r.get("grup") != gr]
            if len(rest) != len(v):
                d.intrari["redistribuire_verticala"] = rest or None
                atinse[x.id] = x
    alesi = [c for c in candidati_ if c.ales and abs(c.membru.dk) > TOL]
    preluat = {}
    for c in alesi:
        preluat[c.tip] = preluat.get(c.tip, 0.0) + c.membru.dk * c.membru.S
        intr = c.membru.grinda.deschideri[c.membru.j].intrari
        intr["redistribuire_verticala"] = rv.inregistrari(intr) + [
            {"grup": gr, "sens": c.membru.sens, "dk": round(c.membru.dk, 5), "rol": "preia", "tinta": g.etaj,
             "grinda": g.titlu, "tip": c.tip}]
        atinse[c.membru.grinda.id] = c.membru.grinda
    total = sum(preluat.values())
    if total > TOL and abs(tinta.dk) > TOL:
        intr = g.deschideri[j].intrari
        intr["redistribuire_verticala"] = rv.inregistrari(intr) + [
            {"grup": gr, "sens": sens, "dk": round(tinta.dk * p / total, 5), "rol": "cedeaza", "tinta": g.etaj,
             "grinda": g.titlu, "tip": tip} for tip, p in preluat.items()]
        atinse[g.id] = g
    return list(atinse.values())


def anuleaza(pr: Proiect, g: GrindaProiect) -> list[GrindaProiect]:
    """Șterge toate transferurile manuale cu ținta `g`."""
    return rv._sterge(pr, {PREFIX + g.id})


def are_transferuri(pr: Proiect, g: GrindaProiect) -> bool:
    return any(rv._origine(r.get("grup", "")) == PREFIX + g.id
               for x in pr.grinzi for d in x.deschideri for r in rv.inregistrari(d.intrari))
