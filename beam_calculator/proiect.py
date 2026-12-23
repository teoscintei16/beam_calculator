"""Proiectul: grinzile lucrate (simple sau continue), cu datele de intrare și rezultatele, salvate
într-un fișier JSON (`*.grinzi`).

Structura:
- `Proiect` – modelul ETABS, combinațiile, barele ignorate, regulile de lanț, lista grinzilor;
- `GrindaProiect` – o grindă (continuă sau simplă): materialele comune și deschiderile;
- `DeschidereProiect` – datele unei deschideri (`intrari`, ca în formular), ce s-a citit din ETABS
  (`etabs`) și rezumatul ultimului calcul (`rezultat`).

Modulul nu depinde de interfață: îl pot folosi și CLI-ul, și testele. Rezultatele se recalculează la
deschiderea proiectului (calculul e determinist); rezumatul din fișier e pentru citire directă.
"""

from __future__ import annotations

import json
import math
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import armare as _arm
from . import eforturi_reazem as _reazem
from .calcul import RezultatGrinda
from .date_intrare import (
    ArmareSectiune,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    etrieri_din_liste,
)
from .materiale import Beton, Otel

FORMAT = "beam_calculator.proiect"
VERSIUNE = 1
EXTENSIE = ".grinzi"

CAPETE = ("I", "camp", "J")
EFORTURI = ("M_max", "M_min", "V_G")
SECTIUNI = ("jos", "st", "dr")

MATERIALE_IMPLICITE = {"beton": "C30/37", "fyk": 500.0, "fyd": 435.0, "gamma_Rd": 1.2,
                       "c_inf": 25.0, "c_sup": 25.0, "e": None, "forta_taietoare": "capete"}
# reazemul la un capăt al deschiderii: „zona” = cât intră reazemul spre deschidere de la nod (zona rigidă),
# „dincolo” = cât se întinde de cealaltă parte a nodului (m); un stâlp de 40 cm: 0.20 / 0.20
REAZEM_IMPLICIT = {"tip": "stâlp", "zona": 0.20, "dincolo": 0.20}
# datele lucrării pentru antetul și cartușul raportului de calcul: (cheie, eticheta)
CAMPURI_ANTET = (
    ("lucrare", "Lucrarea"), ("amplasament", "Amplasament"), ("beneficiar", "Beneficiar"),
    ("proiectant", "Proiectant (firma)"), ("nr_proiect", "Nr. proiect"), ("faza", "Faza"),
    ("sef_proiect", "Șef proiect"), ("proiectat", "Proiectat"), ("verificat", "Verificat"), ("data", "Data"),
)


DC_IMPLICIT = "DCH"  # clasa de ductilitate a unei deschideri noi / fără DC în ETABS


def intrari_implicite() -> dict:
    """Datele unei deschideri noi (introducere manuală)."""
    return {
        "b": 300.0, "h": 500.0, "L": 5.0, "dc": DC_IMPLICIT,
        "eforturi": {c: {e: 0.0 for e in EFORTURI} for c in CAPETE},
        "statii": {c: None for c in CAPETE},
        "armare": {"jos": [3, 20, 0, 0, 1], "st": [4, 20, 0, 0, 1], "dr": [4, 20, 0, 0, 1]},
        # armarea completă pe rânduri, când nu se poate scrie ca n1Ø1 + n2Ø2 (vezi beam_calculator.armare)
        "armare_detaliu": {"jos": None, "st": None, "dr": None},
        "etrieri": [[8, 100, 2]],
        "inclinate": None,  # barele înclinate: [n pe direcție, Ø] sau None
        "L0": None,  # lumina impusă [m]; None = automat (L − zonele rigide ale reazemelor la ETABS, altfel L)
        # transferurile redistribuirii pe verticală (vezi beam_calculator.redistribuire_verticala); None = fără
        "redistribuire_verticala": None,
        # redistribuirea reazem → câmp (vezi beam_calculator.redistribuire_camp): {"I": δ, "J": δ, …}; None = fără
        "redistribuire_camp": None,
        # redistribuirea aleasă între două reazeme ale grinzii (vezi beam_calculator.redistribuire); None = fără
        "redistribuire_reazeme": None,
        # {I, J: {V, V_seism}} [kN]: forța tăietoare din combinațiile momentului; None = necunoscută
        "V_calcul": None,
        "surse": {},  # câmpurile citite din ETABS: cheie → sursa (ex. "b", "L", "I.M_max", "dc")
    }


# ---------------------------------------------------------------- structura


@dataclass
class DeschidereProiect:
    index: int  # numărul deschiderii în lanț (1, 2, …)
    eticheta: str  # ex. "B28" sau "B28+B29"
    nume: str = ""  # numele unice ETABS
    intrari: dict = field(default_factory=intrari_implicite)
    reazem_st: dict = field(default_factory=lambda: dict(REAZEM_IMPLICIT))
    reazem_dr: dict = field(default_factory=lambda: dict(REAZEM_IMPLICIT))
    s0: float | None = None  # m, abscisa începutului deschiderii pe lanț (pentru ansamblu); None = la rând
    etabs: dict | None = None  # DateEtabs ca dicționar (surse, stații, rânduri, avertizări)
    rezultat: dict | None = None  # rezumatul ultimului calcul
    separata_de_precedenta: bool = False  # legătură exclusiv grafică într-un lanț compus forțat
    rand1_comun_cu_precedenta: bool = False  # călăreții se dispun separat spre fiecare deschidere

    def lumina(self) -> float:
        """Lumina [m] pentru forța tăietoare din capacitate (P100-1: l_cl) și pentru avertizarea de cuplare:
        cea impusă (`intrari["L0"]`), altfel, la deschiderile din ETABS, L minus zonele rigide ale reazemelor
        (jumătate din stâlp, porțiunea de perete), altfel L."""
        L = lungime_ax(self.intrari)
        impusa = _lumina_intrari(self.intrari)
        if impusa:
            return min(impusa, L)
        if not self.etabs:
            return L
        try:
            din_etabs = sum(float(v) for v in self.intrari.get("zone_rigide", ()))
            z = din_etabs or (float(self.reazem_st.get("zona") or 0) + float(self.reazem_dr.get("zona") or 0))
        except (TypeError, ValueError):
            return L
        return L - z if 0 <= z < L else L


@dataclass
class GrindaProiect:
    titlu: str  # numele afișat: etichetele („B28 + B48”) sau cel dat de utilizator („Grinda Ax 5”)
    etaj: str = ""
    sursa: str = "manual"  # "etabs" | "manual"
    lant_id: str = ""  # numele unice ETABS ale barelor lanțului
    membri: list[str] = field(default_factory=list)  # etichetele barelor (inclusiv cele ignorate)
    materiale: dict = field(default_factory=lambda: dict(MATERIALE_IMPLICITE))
    armare_continua: bool = True  # armătura de pe un reazem interior e comună deschiderilor vecine
    deschideri: list[DeschidereProiect] = field(default_factory=list)
    avertizari: list[str] = field(default_factory=list)  # ale lanțului
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    # capetele grinzii în plan, în sensul deschiderilor: [[x0, y0], [x1, y1]] (m, din ETABS); None = necunoscute
    pozitie: list | None = None
    pachet: str = ""
    surse_pachet: list[str] = field(default_factory=list)
    familie: str = ""
    titlu_initial: str = ""  # etichetele, când utilizatorul a dat alt nume; „” = nume neschimbat

    @property
    def identitate(self) -> str:
        """După ce se recunoaște aceeași grindă pe alt etaj: titlul dinainte de redenumire."""
        return (self.titlu_initial or self.titlu).strip().lower()

    @property
    def titlu_complet(self) -> str:
        """Numele dat de utilizator, cu etichetele în paranteză (pentru hârtie)."""
        return f"{self.titlu} ({self.titlu_initial})" if self.titlu_initial else self.titlu

    @property
    def lungime(self) -> float:
        return sum(lungime_ax(d.intrari) for d in self.deschideri)


@dataclass
class Proiect:
    model_etabs: str = ""
    combinatie_seismica: str = ""
    combinatie_gravitationala: str = ""
    eforturi_reazem: str = _reazem.IMPLICIT  # secțiunea din care se iau eforturile pe reazem
    ignorate: list[str] = field(default_factory=lambda: ["dummy*"])
    perete_max: float = 3.0
    continuitate_doar_stalpi_pereti: bool = False
    reguli: list[list[str]] = field(default_factory=list)
    grinzi: list[GrindaProiect] = field(default_factory=list)
    note: str = ""
    reguli_armare: dict = field(default_factory=dict)  # regulile motorului de propunere; gol = implicite
    etaje: list[str] = field(default_factory=list)  # etajele modelului ETABS, de sus în jos (redistribuirea verticală)
    antet: dict = field(default_factory=dict)  # datele lucrării pentru raport (CAMPURI_ANTET)
    pachete: dict[str, list[str]] = field(default_factory=dict)

    def grinda(self, id_: str) -> GrindaProiect | None:
        return next((g for g in self.grinzi if g.id == id_), None)

    # ------------------------------------------------------------ fișier

    def ca_dict(self) -> dict:
        d = asdict(self)
        return {"format": FORMAT, "versiune": VERSIUNE, **_json_sigur(d)}

    @classmethod
    def din_dict(cls, d: dict) -> "Proiect":
        if not isinstance(d, dict) or d.get("format") != FORMAT:
            raise ValueError("Fișierul nu este un proiect de grinzi.")
        if int(d.get("versiune", 0)) > VERSIUNE:
            raise ValueError(f"Proiectul are versiunea {d['versiune']}; programul citește până la {VERSIUNE}.")
        try:
            grinzi = []
            for g in d.get("grinzi", []):
                g = dict(g)
                date_deschideri = g.pop("deschideri", [])
                deschideri = [DeschidereProiect(**_campuri(DeschidereProiect, x)) for x in date_deschideri]
                fortat_vechi = any(m.startswith("Grupuri puse cap la cap:") for m in g.get("avertizari", []))
                for i, (x, brut) in enumerate(zip(deschideri, date_deschideri)):
                    x.intrari = _completeaza(intrari_implicite(), x.intrari)
                    if "L_ax" in x.intrari:
                        x.intrari["L"] = x.intrari.pop("L_ax")
                    if "L_liber" in x.intrari:
                        lumina_veche = x.intrari.pop("L_liber")
                        if x.intrari["L0"] is None:
                            x.intrari["L0"] = lumina_veche
                    etrieri = etrieri_din_liste(x.intrari["etrieri"])
                    x.intrari["etrieri"] = [s.ca_lista() for s in etrieri]
                    if fortat_vechi and "separata_de_precedenta" not in brut:
                        x.separata_de_precedenta = i > 0
                        x.rezultat = None
                    if any(s.ramuri != 2 for s in etrieri):
                        x.rezultat = None
                gp = GrindaProiect(**_campuri(GrindaProiect, g), deschideri=deschideri)
                gp.materiale = {**MATERIALE_IMPLICITE, **(gp.materiale or {})}  # fișiere mai vechi / editate
                grinzi.append(gp)
            rest = {k: v for k, v in d.items() if k not in ("format", "versiune", "grinzi")}
            if rest.get("eforturi_reazem") not in _reazem.ALEGERI:  # fișier mai vechi: eforturile erau din nod
                rest["eforturi_reazem"] = _reazem.NOD
            p = cls(**_campuri(cls, rest), grinzi=grinzi)
        except (TypeError, AttributeError, KeyError) as e:
            raise ValueError(f"Proiectul e deteriorat (structură neașteptată: {e}).") from e
        vazute = set()
        for g in p.grinzi:  # id-uri duble (fișier editat de mână / copiat): fiecare grindă primește unul propriu
            if not g.id or g.id in vazute:
                g.id = uuid.uuid4().hex[:12]
            vazute.add(g.id)
        return p

    def salveaza(self, cale: str | Path, copie: bool = True) -> Path:
        """Scriere atomică; cu `copie`, versiunea anterioară a fișierului rămâne în `*.grinzi.bak`."""
        cale = Path(cale)
        if not cale.suffix:
            cale = cale.with_suffix(EXTENSIE)
        continut = json.dumps(self.ca_dict(), ensure_ascii=False, indent=1, allow_nan=False)
        tmp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", prefix=cale.name + ".", suffix=".tmp",
                                    dir=cale.parent, delete=False) as flux:
                tmp = Path(flux.name)
                flux.write(continut)
            if copie and cale.exists():
                try:
                    cale.with_name(cale.name + ".bak").write_bytes(cale.read_bytes())
                except OSError:
                    pass  # copia de siguranță nu oprește salvarea
            tmp.replace(cale)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        return cale

    @classmethod
    def incarca(cls, cale: str | Path) -> "Proiect":
        """Ridică FileNotFoundError sau ValueError, cu mesajul în română și calea fișierului."""
        p = Path(cale)
        date = citeste_json(p)
        try:
            return cls.din_dict(date)
        except ValueError as e:
            raise ValueError(f"{p}: {e}") from e


def citeste_json(cale: str | Path, codare: str = "utf-8"):
    """Conținutul JSON al fișierului; erorile cu mesaj în română (textul intern Python e în engleză):
    FileNotFoundError dacă fișierul lipsește, ValueError dacă nu e text UTF-8 sau JSON valid."""
    p = Path(cale)
    if not p.is_file():
        raise FileNotFoundError(f"Nu există fișierul {p}")
    try:
        return json.loads(p.read_text(encoding=codare))
    except json.JSONDecodeError as e:
        raise ValueError(f"{p}: nu e un fișier JSON valid (linia {e.lineno}, coloana {e.colno})") from None
    except UnicodeDecodeError:
        raise ValueError(f"{p}: nu e un fișier text UTF-8") from None


# ---------------------------------------------------------------- import / export de grinzi


def cheie_grinda(g: GrindaProiect) -> tuple:
    """Identitatea unei grinzi între proiecte: lanțul ETABS + etaj, sau (manual) titlul + etajul."""
    return ("lant", g.lant_id, g.etaj) if g.lant_id else ("titlu", g.titlu.strip().lower(), g.etaj)


def redenumeste(pr: Proiect, g: GrindaProiect, nume: str, toate_etajele: bool = False) -> list[GrindaProiect]:
    """Dă grinzii un nume propriu; „” sau etichetele ei înseamnă revenirea la etichete. Cu `toate_etajele`, și grinzilor
    cu aceleași etichete de pe celelalte etaje. Întoarce grinzile schimbate. ValueError: nume gol la o grindă manuală
    sau folosit deja pe același etaj."""
    nume = " ".join(nume.split())
    tinte = [x for x in pr.grinzi if x is g or (toate_etajele and x.identitate == g.identitate)]
    schimbate = []
    for x in tinte:
        initial = x.titlu_initial or ("" if x.sursa == "manual" else x.titlu)
        nou = nume or initial
        if not nou:
            raise ValueError("Scrie un nume pentru grindă.")
        if any(y.etaj == x.etaj and y not in tinte and y.titlu.strip().lower() == nou.lower() for y in pr.grinzi):
            raise ValueError(f"Pe {x.etaj or 'același etaj'} există deja o grindă numită „{nou}”.")
        if (x.titlu, x.titlu_initial) != (nou, "" if nou == initial else initial):
            schimbate.append((x, nou, "" if nou == initial else initial))
    for x, nou, initial in schimbate:
        x.titlu, x.titlu_initial = nou, initial
    return [x for x, _, _ in schimbate]


def nume_mostenit(pr: Proiect, g: GrindaProiect) -> str:
    """Numele propriu pe care îl au deja toate grinzile cu etichetele lui `g` (de pe alte etaje); „” dacă nu e unul."""
    nume = {(x.titlu, bool(x.titlu_initial)) for x in pr.grinzi if x is not g and x.identitate == g.identitate}
    titlu, propriu = next(iter(nume)) if len(nume) == 1 else ("", False)
    ocupat = any(x is not g and x.etaj == g.etaj and x.titlu == titlu for x in pr.grinzi)
    return titlu if propriu and not ocupat else ""


def importa_grinzi(dest: Proiect, sursa: Proiect, ids: list[str] | None = None,
                   dubluri: str = "redenumeste") -> tuple[list[GrindaProiect], list[str], list[str]]:
    """Copiază grinzile din `sursa` (toate sau `ids`) în `dest`, cu id-uri noi.

    `dubluri`: ce se face cu o grindă care există deja în `dest` (același lanț + etaj, sau același titlu +
    etaj): "redenumeste" (se adaugă cu titlul „… (2)”), "sari", "inlocuieste".
    Întoarce (grinzile adăugate, titlurile sărite, avertizările)."""
    from .redistribuire_automata import anuleaza_pentru
    from .redistribuire_verticala import inregistrari

    alese = [g for g in sursa.grinzi if ids is None or g.id in ids]
    if ids is not None:
        alese = proiect_cu_grinzi(sursa, ids).grinzi
    existente_initial = {cheie_grinda(g) for g in dest.grinzi}
    pachete_cerute = {g.pachet for g in alese if g.pachet and
                     (dubluri != "sari" or cheie_grinda(g) not in existente_initial)}
    definitii = {n: sursa.pachete[n] for n in pachete_cerute if n in sursa.pachete}
    for nume, niveluri in definitii.items():
        if nume in dest.pachete and dest.pachete[nume] != niveluri:
            raise ValueError(f"Pachetul „{nume}” are alte niveluri în proiectul destinație.")
    avert = []
    if ids is not None and any(g.id not in ids for g in alese):
        avert.append("Au fost incluse și grinzile legate prin transferuri.")
    if not dest.model_etabs and not dest.grinzi:
        dest.model_etabs = sursa.model_etabs  # proiect gol: preia modelul grinzilor
        dest.eforturi_reazem = sursa.eforturi_reazem
    if sursa.model_etabs and dest.model_etabs and Path(sursa.model_etabs).name.lower() != Path(dest.model_etabs).name.lower():
        avert.append(f"Grinzile vin din modelul {Path(sursa.model_etabs).name}, proiectul e pe "
                     f"{Path(dest.model_etabs).name}: recitirea din ETABS poate să nu le mai găsească.")
    for nume, a, b in (("combinația seismică", sursa.combinatie_seismica, dest.combinatie_seismica),
                       ("combinația gravitațională", sursa.combinatie_gravitationala, dest.combinatie_gravitationala)):
        if a and b and a != b:
            avert.append(f"Proiectele au altă {nume} ({a} / {b}): eforturile grinzilor importate rămân cele citite "
                         "cu combinația lor până la o recitire.")
    if sursa.eforturi_reazem != dest.eforturi_reazem and any(g.sursa == "etabs" for g in alese):
        avert.append("Proiectele iau din secțiuni diferite momentul de pe reazem: grinzile importate îl păstrează pe al "
                     "lor până la o recitire.")
    adaugate, sarite = [], []
    copii, inlocuite = {}, set()
    referinte_pachet = {}
    for g in alese:
        nou = deepcopy(g)
        nou.id = uuid.uuid4().hex[:12]
        existente = [x for x in dest.grinzi if cheie_grinda(x) == cheie_grinda(g)]
        if existente:
            if dubluri == "sari":
                sarite.append(g.titlu)
                referinte_pachet[g.id] = existente[0].id
                continue
            if dubluri == "inlocuieste":
                veche = existente[0]
                i = dest.grinzi.index(veche)
                nou.id = veche.id
                if veche.id not in inlocuite:
                    anuleaza_pentru(dest, [veche])
                inlocuite.add(nou.id)
                dest.grinzi[i] = copii[g.id] = nou
                adaugate.append(nou)
                continue
            titluri = {x.titlu for x in dest.grinzi}
            k = 2
            while f"{g.titlu} ({k})" in titluri:
                k += 1
            nou.titlu = f"{g.titlu} ({k})"
            if g.lant_id:  # copia nu mai e legată de lanț (altfel două grinzi ar avea același lanț)
                nou.lant_id = ""
                nou.titlu_initial = ""
                nou.sursa = "manual" if g.sursa == "etabs" else g.sursa
                nou.avertizari = list(nou.avertizari) + [
                    f"Copie importată a grinzii {g.titlu}: nu se mai recitește din ETABS."]
        dest.grinzi.append(nou)
        copii[g.id] = nou
        adaugate.append(nou)

    # Un proiect sursă poate conține mai multe copii ale aceleiași grinzi. Păstrăm doar copiile finale.
    copii = {k: g for k, g in copii.items() if dest.grinda(g.id) is g}
    adaugate = list(copii.values())
    referinte_pachet.update({vechi: g.id for vechi, g in copii.items()})
    for g in adaugate:
        if g.pachet in definitii:
            dest.pachete[g.pachet] = list(definitii[g.pachet])
        g.surse_pachet = [referinte_pachet.get(k, k) for k in g.surse_pachet]
        for d in g.deschideri:
            for provenienta in (d.etabs or {}).get("surse_pachet", {}).values():
                id_vechi = provenienta.get("grinda")
                if id_vechi in referinte_pachet:
                    provenienta["grinda"] = referinte_pachet[id_vechi]
    grupuri = {}
    for g in alese:
        for d in g.deschideri:
            for r in inregistrari(d.intrari):
                membri, roluri = grupuri.setdefault(r.get("grup", ""), (set(), set()))
                membri.add(g.id)
                roluri.add(r.get("rol"))
    origini = {prefix + k: prefix + g.id for k, g in copii.items() for prefix in ("", "plan-", "man-")}
    grupuri_noi = {}
    for grup, (membri, roluri) in grupuri.items():
        if not grup or len(membri) < 2 or not {"cedeaza", "preia"} <= roluri or not membri <= copii.keys():
            continue
        origine, sep, rest = grup.partition(":")
        grupuri_noi[grup] = origini.get(origine, uuid.uuid4().hex[:12]) + sep + rest
    anulate = set()
    for g in adaugate:
        for d in g.deschideri:
            v = inregistrari(d.intrari)
            if not v:
                continue
            d.intrari["redistribuire_verticala"] = [
                {**r, "grup": grupuri_noi[r["grup"]]} for r in v if r.get("grup") in grupuri_noi
            ] or None
            d.rezultat = None
            anulate.update(r.get("grup", "") for r in v if r.get("grup") not in grupuri_noi)
    if anulate:
        avert.append(f"Transferuri eliminate la import din lipsa tuturor participanților ({len(anulate)} grupuri).")
    return adaugate, sarite, avert


def suprapuneri_lant(pr: Proiect, lant_id: str, etaj: str) -> tuple[list[GrindaProiect], list[tuple[GrindaProiect, str]]]:
    """Grinzile etajului care au bare ETABS comune cu lanțul `lant_id` (numele unice ale barelor, unite cu „+”).

    Întoarce (de_inlocuit, conflicte): de înlocuit = grinzile ale căror bare sunt toate în lanț (o parte importată
    separat, pe care lanțul complet o înlocuiește); conflicte = (grinda, motiv) pentru cele care au și alte bare sau
    sunt sursa unui pachet: acolo lanțul nu se importă, ca aceeași bară să nu ajungă în două grinzi."""
    nou = set(lant_id.split("+"))
    surse = {i for g in pr.grinzi for i in g.surse_pachet}
    inlocuite, conflicte = [], []
    for g in pr.grinzi:
        if g.etaj != etaj or not g.lant_id or g.lant_id == lant_id:
            continue
        vechi = set(g.lant_id.split("+"))
        if not vechi & nou:
            continue
        if not vechi <= nou:
            conflicte.append((g, f"are bare comune cu {g.titlu}, care conține și alte bare"))
        elif g.id in surse:
            conflicte.append((g, f"{g.titlu} e sursa unui pachet de calcul"))
        else:
            inlocuite.append(g)
    return inlocuite, conflicte


def text_suprascris(g: GrindaProiect) -> str:
    """Ce se pierde când grinda e înlocuită: armarea fiecărei deschideri (sus st / jos / sus dr, etrieri)."""
    parti = []
    for d in g.deschideri:
        x = d.intrari
        arm = " / ".join(_arm.text(configuratie(x, k)) or "—" for k in ("st", "jos", "dr"))
        etr = " + ".join(f"Ø{s.diametru:g}/{s.pas:g}" for s in etrieri_din_liste(x.get("etrieri") or []))
        parti.append(f"{d.eticheta}: {arm}" + (f", etrieri {etr}" if etr else ""))
    return f"{g.titlu} / {g.etaj} ({'; '.join(parti)})"


def inlocuieste_grinzi(pr: Proiect, vechi: list[GrindaProiect], noua: GrindaProiect) -> tuple[str, list[GrindaProiect]]:
    """Pune `noua` în locul grinzilor `vechi` (la poziția primei dintre ele) și anulează redistribuirile lor.
    Întoarce avertizarea (ce s-a suprascris) și grinzile rămase atinse de anularea redistribuirilor."""
    from .redistribuire_automata import anuleaza_pentru
    text = (f"{noua.titlu} / {noua.etaj} a înlocuit {'grinda importată' if len(vechi) == 1 else 'grinzile importate'} "
            f"separat; s-a suprascris: " + "; ".join(text_suprascris(g) for g in vechi))
    atinse = anuleaza_pentru(pr, vechi)
    ids = {g.id for g in vechi}
    poz = min(i for i, g in enumerate(pr.grinzi) if g.id in ids)
    pr.grinzi = [g for g in pr.grinzi if g.id not in ids]
    pr.grinzi.insert(poz, noua)
    return text, [g for g in atinse if g.id not in ids]


def proiect_cu_grinzi(sursa: Proiect, ids: list[str]) -> Proiect:
    """Un proiect nou cu grinzile alese și toate grinzile legate prin transferurile lor."""
    from .redistribuire_verticala import inregistrari

    alese = set(ids)
    grupuri: dict[str, set[str]] = {}
    roluri: dict[str, set[str]] = {}
    for g in sursa.grinzi:
        for d in g.deschideri:
            for r in inregistrari(d.intrari):
                grup = r.get("grup", "")
                grupuri.setdefault(grup, set()).add(g.id)
                roluri.setdefault(grup, set()).add(r.get("rol", ""))
    while True:
        necesare = set(alese)
        for grup, membri in grupuri.items():
            if membri & alese:
                if not grup or len(membri) < 2 or not {"cedeaza", "preia"} <= roluri[grup]:
                    raise ValueError(f"Transferul „{grup or '?'}” este incomplet în proiectul sursă.")
                necesare.update(membri)
        if necesare == alese:
            break
        alese = necesare
    p = deepcopy(sursa)
    p.grinzi = [g for g in p.grinzi if g.id in alese]
    return p


def _campuri(cls, d: dict) -> dict:
    nume = set(cls.__dataclass_fields__)
    return {k: v for k, v in d.items() if k in nume and k not in ("deschideri", "grinzi")}


def _completeaza(implicit: dict, valori: dict) -> dict:
    """Valorile din fișier peste cele implicite (un fișier mai vechi poate să nu aibă toate cheile)."""
    out = deepcopy(implicit)
    for k, v in (valori or {}).items():
        out[k] = _completeaza(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _json_sigur(x):
    """inf / nan → None; enum → valoare; tuple → listă."""
    if isinstance(x, dict):
        return {str(k): _json_sigur(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_sigur(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, ClasaDuctilitate):
        return x.value
    return x


# ---------------------------------------------------------------- legătura cu calculul


def date_grinda(intrari: dict, materiale: dict, nume: str = "", L0: float | None = None) -> DateGrinda:
    """Intrarea nucleului de calcul din datele unei deschideri și materialele grinzii. `L0` – lumina (vezi
    `DeschidereProiect.lumina`); implicit cea impusă în `intrari`, altfel L. Validarea completă o face `calculeaza`."""
    if not intrari.get("dc"):
        raise DateInvalide(["alege clasa de ductilitate (DC)"])
    ef = intrari["eforturi"]
    kJ, kI = _factori_verticala(intrari)  # sensul „J”: M+ la I, M− la J; sensul „I”: M− la I, M+ la J
    try:
        beton = Beton.din_clasa(materiale["beton"])
    except ValueError as e:
        raise DateInvalide([str(e)]) from e
    armare = {k: ArmareSectiune.din_configuratie(configuratie(intrari, k)) for k in SECTIUNI}
    from .redistribuire_camp import factori as _factori_camp
    from .redistribuire_camp import momente as _momente_camp
    M_min_0, M_min_L, M_camp, dM_camp = _momente_camp(ef["I"]["M_min"] * kI, ef["J"]["M_min"] * kJ,
                                                      ef["camp"]["M_max"], intrari)
    dI, dJ = _factori_camp(intrari)
    zone = intrari.get("etrieri_zone") or {}
    lungimi = intrari.get("lungimi_zone") or {}
    return DateGrinda(
        nume=nume,
        eforturi=Eforturi(
            M_max_0=ef["I"]["M_max"] * kJ, M_max_L=ef["J"]["M_max"] * kI,
            M_min_0=M_min_0, M_min_L=M_min_L,
            V_G_0=ef["I"]["V_G"], V_G_L=ef["J"]["V_G"],
            M_max_camp=M_camp,
            V_G_statii=tuple(tuple(s) for s in intrari.get("diagrama_V_G", ()))
            if all(f"{c}.V_G" in intrari.get("surse", {}) for c in CAPETE) else (),
        ),
        b=float(intrari["b"]), h=float(intrari["h"]), L=lungime_ax(intrari),
        beton=beton,
        otel=Otel(fyk=float(materiale["fyk"]), fyd=float(materiale["fyd"])),
        clasa_ductilitate=ClasaDuctilitate(intrari["dc"]),
        gamma_Rd=float(materiale["gamma_Rd"]),
        armare_jos=armare["jos"], armare_st=armare["st"], armare_dr=armare["dr"],
        etrieri=etrieri_din_liste(intrari["etrieri"]),
        etrieri_zone={z: etrieri_din_liste(seturi) for z, seturi in zone.items()},
        lungimi_zone=(float(lungimi.get("I", 0)), float(lungimi.get("J", 0))) if zone else None,
        c_inf=float(materiale["c_inf"]), c_sup=float(materiale["c_sup"]),
        forta_taietoare=materiale.get("forta_taietoare") or "capete",
        e=None if materiale.get("e") is None else float(materiale["e"]),
        L0=_lumina_intrari(intrari) if L0 is None else float(L0),
        inclinate=_inclinate(intrari),
        factori_verticala=None if abs(kJ - 1) < 1e-9 and abs(kI - 1) < 1e-9 else (kJ, kI),
        redistribuire_camp=(dI, dJ, dM_camp) if dI > 0 or dJ > 0 else None,
    )


def _factori_verticala(intrari: dict) -> tuple[float, float]:
    """(k_J, k_I): factorii momentelor de capăt din redistribuirea pe verticală (1, 1 = fără)."""
    if not intrari.get("redistribuire_verticala"):
        return 1.0, 1.0
    from .redistribuire_verticala import factor
    return factor(intrari, "J"), factor(intrari, "I")


def _lumina_intrari(intrari: dict) -> float | None:
    try:
        v = intrari.get("L0")
        if v is None:
            v = intrari.get("L_liber")  # fișierele create de prima versiune a CLI-ului
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def lungime_ax(intrari: dict) -> float:
    return float(intrari.get("L_ax", intrari["L"]))


def _inclinate(intrari: dict) -> tuple[int, float] | None:
    v = intrari.get("inclinate")
    try:
        return (int(v[0]), float(v[1])) if v and int(v[0]) > 0 and float(v[1]) > 0 else None
    except (TypeError, ValueError, IndexError):
        return None


def date_deschidere(d: "DeschidereProiect", materiale: dict, nume: str = "") -> DateGrinda:
    """`date_grinda` cu lumina deschiderii (zonele rigide ale reazemelor)."""
    return date_grinda(d.intrari, materiale, nume, d.lumina())


def configuratie(intrari: dict, cheie: str) -> _arm.Configuratie:
    """Armarea secțiunii `cheie` (jos / st / dr): detaliul pe rânduri, dacă există, altfel n1Ø1 + n2Ø2."""
    detaliu = (intrari.get("armare_detaliu") or {}).get(cheie)
    return _arm.din_json(detaliu) if detaliu else _arm.din_lista(intrari["armare"][cheie])


RANDURI_MAXIM = 2  # regulă hard a programului (vezi propunere.Reguli.randuri_maxim)
NUME_SECTIUNI = {"st": "reazem stânga", "jos": "câmp (jos)", "dr": "reazem dreapta"}


def abateri_reguli(intrari: dict) -> list[str]:
    """Armătura introdusă (manual, din ETABS sau dintr-un proiect vechi) față de regulile hard ale programului:
    cel mult 2 rânduri, rândul 2 fără mai multe bare decât rândul 1. Avertizări, nu erori: calculul rămâne valid."""
    out = []
    for k in SECTIUNI:
        try:
            cfg = configuratie(intrari, k)
        except (TypeError, ValueError, IndexError):
            continue
        if len(cfg) > RANDURI_MAXIM:
            out.append(f"{NUME_SECTIUNI[k]}: {len(cfg)} rânduri de bare – regula programului: cel mult {RANDURI_MAXIM}.")
        if cfg and any(_arm.bare_rand(r) > _arm.bare_rand(cfg[0]) for r in cfg[1:]):
            out.append(f"{NUME_SECTIUNI[k]}: un rând interior are mai multe bare decât rândul 1 ({_arm.text(cfg)}).")
    return out


def seteaza_configuratie(intrari: dict, cheie: str, cfg: _arm.Configuratie) -> None:
    """Scrie armarea: în n1Ø1 + n2Ø2 dacă se poate, altfel în detaliu (cu o aproximare în câmpurile vechi)."""
    cfg = _arm.normalizeaza(cfg)
    exact = _arm.in_lista(cfg)
    intrari["armare"][cheie] = exact if exact is not None else _arm.aproximare_lista(cfg)
    intrari.setdefault("armare_detaliu", {"jos": None, "st": None, "dr": None})[cheie] = (
        None if exact is not None else _arm.ca_json(cfg))


def fata_vecina(g: GrindaProiect, i: int, cheie: str) -> tuple[int, str, bool] | None:
    """Fața alăturată la un reazem interior și dacă se sincronizează numai rândul 1."""
    if cheie == "dr" and i + 1 < len(g.deschideri) and not g.deschideri[i + 1].separata_de_precedenta:
        return i + 1, "st", g.deschideri[i + 1].rand1_comun_cu_precedenta
    if cheie == "st" and i > 0 and not g.deschideri[i].separata_de_precedenta:
        return i - 1, "dr", g.deschideri[i].rand1_comun_cu_precedenta
    return None


def seteaza_armare_fata(g: GrindaProiect, i: int, cheie: str, cfg: _arm.Configuratie) -> list[tuple[int, str]]:
    """Armătura secțiunii `cheie` a deschiderii `i`. Pe un reazem interior comun (armare continuă, sau rândul 1
    comun cu deschiderea vecină) se schimbă și fața vecină: toată armătura, respectiv doar rândul 1 (călăreții
    feței vecine rămân). Întoarce fețele scrise, (deschidere, cheie), începând cu cea cerută."""
    seteaza_configuratie(g.deschideri[i].intrari, cheie, cfg)
    scrise = [(i, cheie)]
    vecina = fata_vecina(g, i, cheie)
    if vecina and (g.armare_continua or vecina[2]):
        j, fata, doar_rand1 = vecina
        intrari = g.deschideri[j].intrari
        if doar_rand1:
            cfg = _arm.normalizeaza(cfg)[:1] + configuratie(intrari, fata)[1:]
        seteaza_configuratie(intrari, fata, cfg)
        scrise.append((j, fata))
    return scrise


def intrari_din_etabs(d, intrari: dict | None = None) -> dict:
    """Pune peste `intrari` (armarea și etrierii rămân) ce s-a citit din ETABS (`DateEtabs`)."""
    x = deepcopy(intrari) if intrari else intrari_implicite()
    surse = {}
    x["b"], x["h"], x["L"] = d.b, d.h, d.L
    # L0 impus manual are prioritate. Offseturile citite rămân separate de geometria detectată.
    x.pop("L_ax", None)
    x["zone_rigide"] = [getattr(d, "zona_rigida_i", 0.0), getattr(d, "zona_rigida_j", 0.0)]
    surse["b"] = surse["h"] = d.surse.get("b, h", "ETABS")
    surse["L"] = d.surse.get("L", "ETABS")
    for c, s in (("I", d.capat_i), ("camp", d.camp), ("J", d.capat_j)):
        x["statii"][c] = s.statie
        for e in EFORTURI:
            x["eforturi"][c][e] = getattr(s, e)
            surse[f"{c}.{e}"] = d.surse.get("eforturi", "ETABS")
    if d.clasa_ductilitate:
        x["dc"] = d.clasa_ductilitate.value
        surse["dc"] = d.surse.get("DC", "ETABS")
    elif not x.get("dc") or "dc" in x.get("surse", {}):
        x["dc"] = DC_IMPLICIT  # ETABS nu dă DC: clasa implicită (introdusă, nu citită)
    x["surse"] = surse
    x["diagrama_V_G"] = getattr(d, "diagrama_V_G", ())
    _reazem.aplica(x, {"pe_reazem": getattr(d, "pe_reazem", None), "surse": d.surse},
                   getattr(getattr(d, "combinatii", None), "eforturi_reazem", _reazem.NOD))
    return x


def date_etabs_ca_dict(d) -> dict:
    return _json_sigur(asdict(d))


def rezumat(r: RezultatGrinda) -> dict:
    """Rezumatul unui calcul, pentru fișierul proiectului și pentru lista grinzilor."""
    f = r.forte_taietoare
    return _json_sigur({
        "ok": r.ok,
        "sectiuni": {k: {"M_Ed": s.M_Ed, "M_Rd": s.M_Rd, "raport": s.raport_M, "As": s.As, "As_nec": s.As_nec,
                         "d": s.d, "rho": s.rho, "rho_min": s.rho_min, "ok": s.ok_moment and s.ok_rho_min}
                     for k, s in r.sectiuni.items()},
        "ok_completare": r.ok_completare,
        "ok_ductilitate": all(v["ok"] for v in r.ductilitate),
        "limite_depasite": [v.text for v in r.limite if v.blocheaza and not v.ok],
        "V_etr": f.V_etr, "V_Rd_s": f.V_Rd_s, "ok_etrieri": f.ok_etrieri,
        "etrieri_zone": f.etrieri_zone, "inclinate_st": f.inclinate_A, "inclinate_dr": f.inclinate_B,
        "Asw_s_nec": f.Asw_s_nec, "inclinate": f.inclinate_necesare, "Asi_nec": f.Asi_nec, "Asi_eff": f.Asi_eff,
        "ok_inclinate": f.ok_inclinate, "L0": f.L,
        "cuplare": r.cuplare.activa,
        "e": r.e,
        "mesaje": list(r.mesaje),
    })


def deschideri_manuale(n: int, L: float = 5.0) -> list[DeschidereProiect]:
    out = []
    for i in range(1, n + 1):
        x = intrari_implicite()
        x["L"] = L
        out.append(DeschidereProiect(index=i, eticheta=f"D{i}", intrari=x))
    return out
