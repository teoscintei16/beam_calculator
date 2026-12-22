"""Redistribuirile între grinzi, desenate din `redistribuire_legaturi.Legaturi` (propuse sau deja aplicate):

    verticala(l)    aceeași grindă pe etajele vecine, de sus în jos, cu săgețile de la cine cedează la cine preia
    plan(l)         grinzile paralele ale etajului, la poziția lor reală

Pe fiecare deschidere și sens seismic: „cedează” (starea „nu”), „preia” („ok”) sau „neschimbat” („neutru”), cu ΔM și
factorul momentelor din seism; starea se citește și din text, nu numai din culoare. Sensul seismic e scris lângă
reazemul lui cu moment negativ. Cu `compact` (locul mic din panou) rămân săgețile și cifrele cu semn: „−3.7” cedează,
„+1.1” preia, în kNm. `cheie.deschidere` = indexul grinzii în `l.randuri` (la clic se deschide grinda aceea).
"""

from __future__ import annotations

from ..redistribuire_legaturi import Capat, Legaturi, Transfer
from ..redistribuire_plan import directie as versor
from ..schite_redistribuire import Celula, Rand
from .asezare import Asezare
from .etichete import TEXT_MIC, latime_text
from .primitive import O_BETON, O_REAZEM, O_SAGETI, Desen, Plansa, Punct, cheie, cutie
from .redistribuiri import curba

STARE = {"cedeaza": "nu", "preia": "ok", "fara": "neutru"}
VERB = {"cedeaza": "cedează", "preia": "preia"}
RAND = 1.35  # distanța dintre două rânduri de text / mărimea lor
STALP, GRINDA = 250.0, 260.0  # mm, lățimea reazemelor și înălțimea (schematică) a grinzii pe verticală
RAZA_ETICHETA = 0.75  # din mărimea textului: distanța etichetelor față de grindă, în plan


def texte_celula(c: Celula, compact: bool = False) -> list[str]:
    """Ce scrie pe o deschidere și un sens: ce face grinda și factorul momentelor din seism."""
    if compact:
        if c.lipsa:
            return [f"lipsă {c.lipsa:.1f}"]
        return [] if c.rol == "fara" else [f"{'−' if c.dS < 0 else '+'}{abs(c.dS):.1f}"]
    if c.lipsa:
        return [f"deficit {c.lipsa:.1f} kNm", "neacoperit"]
    if c.rol == "fara":
        return ["neschimbat"]
    return [f"{VERB[c.rol]} {abs(c.dS):.1f} kNm", f"seism × {c.k:.3f}"]


def texte_grinda(celule: list[Celula]) -> list[tuple[str, str]]:
    """Ce scrie lângă o grindă în plan, cu rolul rândului: „preia 0.2 + 0.4 kNm”, câte un termen pe capăt."""
    def suma(v: list[float]) -> str:
        return " + ".join(f"{abs(x):.1f}" for x in v)
    out = [(f"{verb} {suma(v)} kNm", rol) for rol, verb in VERB.items()
           if (v := [c.dS for c in celule if c.rol == rol and not c.lipsa])]
    lipsa = [c.lipsa for c in celule if c.lipsa]
    return out + ([(f"deficit {suma(lipsa)} kNm, neacoperit", "cedeaza")] if lipsa else [])


def _etaje(dz: int) -> str:
    return f"{'+' if dz > 0 else '−'}{abs(dz)} {'etaj' if abs(dz) == 1 else 'etaje'}"


def _sageata(P: Plansa, a: Punct, c: Punct, b: Punct, t: Transfer, u: float, text: str = "") -> dict:
    d, s = t.dela, t.spre
    return P.sageata(a, c, b, text, 0.9 * u if text else 1.0, max(0.08 * u, 5), stare="redistribuire",
                     id_=f"transfer-{d.rand}-{d.deschidere}-{d.sens}-{s.rand}-{s.deschidere}-{s.sens}")


# ---------------------------------------------------------------- pe verticală


class _Verticala:
    """Etajele unul sub altul. Lângă fiecare reazem stau textele sensului său, apoi coloanele săgeților: o săgeată
    urcă sau coboară drept, pe prima coloană liberă, deci nu trece peste texte. Compact: deschiderile au numai lățimea
    textelor, nu lungimea lor."""

    def __init__(self, l: Legaturi, scara: float | None, compact: bool = False):
        self.l, self.compact = l, compact
        L = [max(r.L[j] for r in l.randuri if j < len(r.L)) * 1000 for j in range(max(len(r.L) for r in l.randuri))]
        self.k = scara or min(max(sum(L) / 7000, 1.0), 2.5)
        self.P, self.u = Plansa("verticala", self.k), TEXT_MIC * self.k
        self.pas = GRINDA + ((1 if compact else 2) * RAND + (1.0 if compact else 2.2)) * self.u
        self.coloane = self._coloane()
        self.L = L
        minim = [2.5 * self.u] * len(L) if compact else L
        self.xs = [0.0]
        for j, lung in enumerate(minim):
            nevoie = sum(self._latime(j, s) for s in ("I", "J")) + STALP + self.u
            self.xs.append(self.xs[-1] + max(lung, nevoie))

    def _coloane(self) -> dict[Transfer, int]:
        """Coloana fiecărei săgeți: cele scurte lângă text, cele lungi mai departe."""
        ocupate: dict[tuple[int, str], list[list[tuple[int, int]]]] = {}
        out = {}
        for t in sorted(self.l.transferuri, key=lambda t: abs(t.dela.rand - t.spre.rand)):
            a, b = sorted((t.dela.rand, t.spre.rand))
            v = ocupate.setdefault((t.dela.deschidere, t.dela.sens), [])
            n = next((i for i, c in enumerate(v) if all(b <= x or y <= a for x, y in c)), len(v))
            if n == len(v):
                v.append([])
            v[n].append((a, b))
            out[t] = n
        return out

    def _latime_texte(self, j: int, sens: str) -> float:
        celule = [r.celule[j][sens] for r in self.l.randuri if j < len(r.celule) and sens in r.celule[j]]
        return max((latime_text(x, self.u, True) + 0.8 * self.u for c in celule for x in texte_celula(c, self.compact)),
                   default=0.0)

    def _text_transfer(self, t: Transfer) -> str:
        return "" if self.compact else f"{t.dS:.1f} kNm"

    def _latime_coloana(self) -> float:
        return max((latime_text(self._text_transfer(t), 0.9 * self.u, True) for t in self.l.transferuri), default=0.0
                   ) + 0.8 * self.u

    def _latime(self, j: int, sens: str) -> float:
        n = max((c + 1 for t, c in self.coloane.items() if (t.dela.deschidere, t.dela.sens) == (j, sens)), default=0)
        return 0.5 * self.u + self._latime_texte(j, sens) + n * self._latime_coloana()

    def _x(self, j: int, sens: str, distanta: float) -> float:
        """Abscisa aflată la `distanta` de reazemul sensului, spre câmp."""
        return self.xs[j] + STALP / 2 + distanta if sens == "I" else self.xs[j + 1] - STALP / 2 - distanta

    def reazeme(self) -> None:
        jos = (len(self.l.randuri) - 1) * self.pas + GRINDA
        for i, x in enumerate(self.xs):
            self.P.dreptunghi(x - STALP / 2, -1.2 * self.u, x + STALP / 2, jos + 1.2 * self.u, 6, "reazem", "stalp",
                              O_REAZEM, id_=f"reazem-{i}")
        for j, (x1, x2, lung) in enumerate(zip(self.xs, self.xs[1:], self.L)):
            if self.compact:
                self.P.text(f"D{j + 1}", (x1 + x2) / 2, jos + 2.2 * self.u, TEXT_MIC, id_=f"deschidere-{j}")
            else:
                self.P.cota(x1, x2, jos + 3.6 * self.u, f"D{j + 1} · {lung / 1000:.2f} m", TEXT_MIC)

    def rand(self, i: int, r: Rand) -> None:
        P, u, y, tinta = self.P, self.u, i * self.pas, cheie("grinda", i)
        P.dreptunghi(-STALP / 2, y, self.xs[len(r.L)] + STALP / 2, y + GRINDA, 14 if r.tinta else 6, "beton", "beton",
                     O_BETON, id_=f"grinda-{i}", tinta=tinta)
        x = -STALP / 2 - 0.7 * u
        P.text(r.etaj, x, y + GRINDA / 2 - (0 if self.compact else 0.65 * u), TEXT_MIC * 1.15, "dreapta", rol="titlu", aldin=True,
               id_=f"etaj-{i}", tinta=tinta)
        if not self.compact:
            P.text("grinda aleasă" if r.tinta else _etaje(r.dz), x,
                   y + GRINDA / 2 + 0.7 * u, TEXT_MIC * 0.85, "dreapta", id_=f"distanta-{i}")
        for j, celule in enumerate(r.celule):
            for sens, c in celule.items():
                randuri = texte_celula(c, self.compact)
                for n, text in enumerate(randuri):
                    P.text(text, self._x(j, sens, 0.5 * u), y - (len(randuri) - n - 0.3) * RAND * u, TEXT_MIC,
                           "stanga" if sens == "I" else "dreapta", strat="redistribuire", stare=STARE[c.rol],
                           aldin=n == 0, id_=f"celula-{i}-{j}-{sens}-{n}", tinta=tinta)

    def sageti(self) -> None:
        for t, coloana in self.coloane.items():
            d, s = t.dela, t.spre
            x = self._x(d.deschidere, d.sens, 0.5 * self.u + self._latime_texte(d.deschidere, d.sens)
                        + (coloana + 0.5) * self._latime_coloana())
            jos = s.rand > d.rand
            a, b = (x, d.rand * self.pas + GRINDA * jos), (x, s.rand * self.pas + GRINDA * (not jos))
            _sageata(self.P, a, (x, (a[1] + b[1]) / 2), b, t, self.u, self._text_transfer(t))

    def deseneaza(self) -> Desen:
        self.reazeme()
        for i, r in enumerate(self.l.randuri):
            self.rand(i, r)
        self.sageti()
        t = self.l.tinta
        return self.P.desen(f"{t.grinda.titlu} / {t.etaj}: redistribuire pe verticală")


def verticala(l: Legaturi, scara: float | None = None, compact: bool = False) -> Desen:
    """Elevația grinzii pe etajele ferestrei. `scara`: mărimea textelor (implicit după lungimea grinzii)."""
    return _Verticala(l, scara, compact).deseneaza()


# ---------------------------------------------------------------- în plan


class _Plan:
    """Săgețile nu au text: cât preia fiecare grindă scrie lângă ea, iar de la o grindă pot pleca multe. Compact: fără
    numele grinzilor."""

    def __init__(self, l: Legaturi, scara: float | None, compact: bool = False):
        self.l, self.compact = l, compact
        self.capete = {i: [(x * 1000, -y * 1000) for x, y in r.grinda.pozitie] for i, r in enumerate(l.randuri)
                       if versor(r.grinda)}
        x, y = ([p[n] for c in self.capete.values() for p in c] or [0.0] for n in (0, 1))
        self.x0, self.y0 = min(x), min(y)
        self.k = scara or 1.5
        self.marime = max(max(x) - self.x0, max(y) - self.y0, 7000.0) * TEXT_MIC / (10000 if compact else 20000)  # mm
        self.P, self.u = Plansa("plan", self.k), self.marime * self.k
        self.asezare = Asezare(self.k)

    def _punct(self, i: int, t: float) -> Punct:
        """Punctul de la fracțiunea t din lungimea grinzii."""
        (x1, y1), (x2, y2) = self.capete[i]
        return x1 + (x2 - x1) * t - self.x0, y1 + (y2 - y1) * t - self.y0

    def _pe_sens(self, c: Capat) -> Punct:
        """Punctul deschiderii aflat spre reazemul cu moment negativ al sensului."""
        L, parte = self.l.randuri[c.rand].L, 0.25 if c.sens == "I" else 0.75
        return self._punct(c.rand, (sum(L[:c.deschidere]) + L[c.deschidere] * parte) / sum(L))

    def _eticheta(self, i: int, p: Punct, texte: list[dict]) -> None:
        """Rândurile de text (opțiunile lui `Plansa.text`) de lângă grindă: deasupra celor orizontale, în dreapta
        celor verticale."""
        ux, uy = versor(self.l.randuri[i].grinda)
        culcata, u = abs(ux) >= abs(uy), self.u
        x, y = (p[0], p[1] - RAZA_ETICHETA * u - self.grosime(i) / 2) if culcata else \
            (p[0] + RAZA_ETICHETA * u + self.grosime(i) / 2, p[1])
        self.asezare.pune(*[self.P.text(x=x, y=y - (len(texte) - 1 - n) * RAND * u, marime=self.marime,
                                        ancora="centru" if culcata else "stanga", tinta=cheie("grinda", i), **t)
                            for n, t in enumerate(texte)])

    def grosime(self, i: int) -> float:
        return max(float(self.l.randuri[i].grinda.deschideri[0].intrari["b"]), 0.5 * self.u)

    def grinda(self, i: int, r: Rand) -> None:
        roluri = {c.rol for celule in r.celule for c in celule.values()}
        rol = next((x for x in ("cedeaza", "preia") if x in roluri), "fara")
        self.P.linie(*self._punct(i, 0), *self._punct(i, 1), self.grosime(i), "beton", "beton", O_BETON,
                     stare=STARE[rol], id_=f"grinda-{i}", tinta=cheie("grinda", i))
        x1, y1, x2, y2 = cutie(self.P.elemente[-1])
        self.asezare.ocupate.append((x1, y1 - self.grosime(i) / 2, x2, y2 + self.grosime(i) / 2))

    def etichete(self, i: int, r: Rand) -> None:
        """Compact: o cifră la fiecare capăt. Altfel numele și, sub el, ce cedează și ce preia grinda în total, la
        capătul care participă sau, dacă sunt mai multe, la mijloc."""
        celule = [(Capat(i, j, sens), c) for j, v in enumerate(r.celule) for sens, c in v.items() if c.rol != "fara"]

        def rand(text: str, rol: str, id_: str) -> dict:
            return {"text": text, "aldin": True, "strat": "redistribuire", "stare": STARE[rol], "id_": f"celula-{i}-{id_}"}
        if self.compact:
            for capat, c in celule:
                self._eticheta(i, self._pe_sens(capat), [rand(texte_celula(c, True)[0], c.rol,
                                                              f"{capat.deschidere}-{capat.sens}")])
            return
        self._eticheta(i, self._pe_sens(celule[0][0]) if len(celule) == 1 else self._punct(i, 0.5), [
            {"text": r.grinda.titlu, "aldin": True, "id_": f"titlu-{i}", "rol": "titlu" if r.tinta else "eticheta"},
            *(rand(text, rol, rol) for text, rol in texte_grinda([c for _, c in celule]))])

    def sageti(self) -> None:
        for t in self.l.transferuri:
            if t.dela.rand in self.capete and t.spre.rand in self.capete:
                a, b = self._pe_sens(t.dela), self._pe_sens(t.spre)
                _sageata(self.P, a, curba(a, b, 0.12), b, t, self.u)

    def deseneaza(self) -> Desen:
        for i in self.capete:
            self.grinda(i, self.l.randuri[i])
        self.sageti()
        for i in sorted(self.capete, key=lambda i: not self.l.randuri[i].tinta):  # grinda aleasă își alege prima locul
            self.etichete(i, self.l.randuri[i])
        if not self.capete:
            self.P.text("Grinda nu are poziția în plan. Recitește-o din ETABS.", 0, 0, self.marime, rol="nota",
                        ordine=O_SAGETI)
        t = self.l.tinta
        d = self.P.desen(f"{t.grinda.titlu} / {t.etaj}: redistribuire în plan", margine=2 * self.u)
        d["elemente"].sort(key=lambda e: e["tip"] == "text")  # textele peste săgeți
        return d


def plan(l: Legaturi, scara: float | None = None, compact: bool = False) -> Desen:
    """Grinzile paralele de pe etaj, la poziția lor reală (nordul în sus), cu săgețile dintre ele."""
    return _Plan(l, scara, compact).deseneaza()
