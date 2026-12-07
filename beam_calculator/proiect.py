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
from .calcul import RezultatGrinda
from .date_intrare import (
    ArmareSectiune,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    SetEtrieri,
)
from .materiale import Beton, Otel

FORMAT = "beam_calculator.proiect"
VERSIUNE = 1
EXTENSIE = ".grinzi"

CAPETE = ("I", "camp", "J")
EFORTURI = ("M_max", "M_min", "V_G")
SECTIUNI = ("jos", "st", "dr")

MATERIALE_IMPLICITE = {"beton": "C30/37", "fyk": 500.0, "fyd": 435.0, "gamma_Rd": 1.2,
                       "c_inf": 25.0, "c_sup": 25.0, "e": None}
# reazemul la un capăt al deschiderii: „zona” = cât intră reazemul spre deschidere de la nod (zona rigidă),
# „dincolo” = cât se întinde de cealaltă parte a nodului (m); un stâlp de 40 cm: 0.20 / 0.20
REAZEM_IMPLICIT = {"tip": "stâlp", "zona": 0.20, "dincolo": 0.20}


def intrari_implicite() -> dict:
    """Datele unei deschideri noi (introducere manuală)."""
    return {
        "b": 300.0, "h": 500.0, "L": 5.0, "dc": "",
        "eforturi": {c: {e: 0.0 for e in EFORTURI} for c in CAPETE},
        "statii": {c: None for c in CAPETE},
        "armare": {"jos": [3, 20, 0, 0, 1], "st": [4, 20, 0, 0, 1], "dr": [4, 20, 0, 0, 1]},
        # armarea completă pe rânduri, când nu se poate scrie ca n1Ø1 + n2Ø2 (vezi beam_calculator.armare)
        "armare_detaliu": {"jos": None, "st": None, "dr": None},
        "etrieri": [[8, 100, 2]],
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


@dataclass
class GrindaProiect:
    titlu: str  # ex. "B28 + B48"
    etaj: str = ""
    sursa: str = "manual"  # "etabs" | "manual"
    lant_id: str = ""  # numele unice ETABS ale barelor lanțului
    membri: list[str] = field(default_factory=list)  # etichetele barelor (inclusiv cele ignorate)
    materiale: dict = field(default_factory=lambda: dict(MATERIALE_IMPLICITE))
    armare_continua: bool = True  # armătura de pe un reazem interior e comună deschiderilor vecine
    deschideri: list[DeschidereProiect] = field(default_factory=list)
    avertizari: list[str] = field(default_factory=list)  # ale lanțului
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    pachet: str = ""
    surse_pachet: list[str] = field(default_factory=list)
    familie: str = ""  # identificator opțional comun schemelor aceleiași grinzi

    @property
    def lungime(self) -> float:
        return sum(float(d.intrari.get("L_ax", d.intrari["L"])) for d in self.deschideri)


@dataclass
class Proiect:
    model_etabs: str = ""
    combinatie_seismica: str = ""
    combinatie_gravitationala: str = ""
    ignorate: list[str] = field(default_factory=lambda: ["dummy*"])
    perete_max: float = 3.0
    reguli: list[list[str]] = field(default_factory=list)
    grinzi: list[GrindaProiect] = field(default_factory=list)
    note: str = ""
    reguli_armare: dict = field(default_factory=dict)  # regulile motorului de propunere; gol = implicite
    pachete: dict[str, list[str]] = field(default_factory=dict)

    def grinda(self, id_: str) -> GrindaProiect | None:
        return next((g for g in self.grinzi if g.id == id_), None)

    # ------------------------------------------------------------ fișier

    def ca_dict(self) -> dict:
        d = asdict(self)
        return {"format": FORMAT, "versiune": VERSIUNE, **_json_sigur(d)}

    @classmethod
    def din_dict(cls, d: dict) -> "Proiect":
        if d.get("format") != FORMAT:
            raise ValueError("Fișierul nu este un proiect de grinzi.")
        if int(d.get("versiune", 0)) > VERSIUNE:
            raise ValueError(f"Proiectul are versiunea {d['versiune']}; programul citește până la {VERSIUNE}.")
        grinzi = []
        for g in d.get("grinzi", []):
            g = dict(g)
            deschideri = [DeschidereProiect(**_campuri(DeschidereProiect, x)) for x in g.pop("deschideri", [])]
            for x in deschideri:
                x.intrari = _completeaza(intrari_implicite(), x.intrari)
            grinzi.append(GrindaProiect(**_campuri(GrindaProiect, g), deschideri=deschideri))
        rest = {k: v for k, v in d.items() if k not in ("format", "versiune", "grinzi")}
        return cls(**_campuri(cls, rest), grinzi=grinzi)

    def salveaza(self, cale: str | Path) -> Path:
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
            tmp.replace(cale)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        return cale

    @classmethod
    def incarca(cls, cale: str | Path) -> "Proiect":
        return cls.din_dict(json.loads(Path(cale).read_text(encoding="utf-8")))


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


def date_grinda(intrari: dict, materiale: dict, nume: str = "") -> DateGrinda:
    """Intrarea nucleului de calcul din datele unei deschideri și materialele grinzii.
    Validarea completă o face `calculeaza`."""
    if not intrari.get("dc"):
        raise DateInvalide(["alege clasa de ductilitate (DC)"])
    ef = intrari["eforturi"]
    try:
        beton = Beton.din_clasa(materiale["beton"])
    except ValueError as e:
        raise DateInvalide([str(e)]) from e
    armare = {k: ArmareSectiune.din_configuratie(configuratie(intrari, k)) for k in SECTIUNI}
    zone = intrari.get("etrieri_zone") or {}
    lungimi = intrari.get("lungimi_zone") or {}
    return DateGrinda(
        nume=nume,
        eforturi=Eforturi(
            M_max_0=ef["I"]["M_max"], M_max_L=ef["J"]["M_max"],
            M_min_0=ef["I"]["M_min"], M_min_L=ef["J"]["M_min"],
            V_G_0=ef["I"]["V_G"], V_G_L=ef["J"]["V_G"],
            M_max_camp=ef["camp"]["M_max"],
        ),
        b=float(intrari["b"]), h=float(intrari["h"]), L=lungime_libera(intrari),
        beton=beton,
        otel=Otel(fyk=float(materiale["fyk"]), fyd=float(materiale["fyd"])),
        clasa_ductilitate=ClasaDuctilitate(intrari["dc"]),
        gamma_Rd=float(materiale["gamma_Rd"]),
        armare_jos=armare["jos"], armare_st=armare["st"], armare_dr=armare["dr"],
        etrieri=tuple(SetEtrieri(float(d), float(s), int(n)) for d, s, n in intrari["etrieri"]),
        c_inf=float(materiale["c_inf"]), c_sup=float(materiale["c_sup"]),
        e=None if materiale.get("e") is None else float(materiale["e"]),
        etrieri_zone={z: tuple(SetEtrieri(float(d), float(s), int(n)) for d, s, n in seturi)
                      for z, seturi in zone.items()},
        lungimi_zone=(float(lungimi.get("I", 0)), float(lungimi.get("J", 0))) if zone else None,
    )


def configuratie(intrari: dict, cheie: str) -> _arm.Configuratie:
    """Armarea secțiunii `cheie` (jos / st / dr): detaliul pe rânduri, dacă există, altfel n1Ø1 + n2Ø2."""
    detaliu = (intrari.get("armare_detaliu") or {}).get(cheie)
    return _arm.din_json(detaliu) if detaliu else _arm.din_lista(intrari["armare"][cheie])


def seteaza_configuratie(intrari: dict, cheie: str, cfg: _arm.Configuratie) -> None:
    """Scrie armarea: în n1Ø1 + n2Ø2 dacă se poate, altfel în detaliu (cu o aproximare în câmpurile vechi)."""
    cfg = _arm.normalizeaza(cfg)
    exact = _arm.in_lista(cfg)
    intrari["armare"][cheie] = exact if exact is not None else _arm.aproximare_lista(cfg)
    intrari.setdefault("armare_detaliu", {"jos": None, "st": None, "dr": None})[cheie] = (
        None if exact is not None else _arm.ca_json(cfg))


def intrari_din_etabs(d, intrari: dict | None = None) -> dict:
    """Pune peste `intrari` (armarea și etrierii rămân) ce s-a citit din ETABS (`DateEtabs`)."""
    x = deepcopy(intrari) if intrari else intrari_implicite()
    surse = {}
    x["b"], x["h"], x["L"] = d.b, d.h, d.L
    x["L_ax"] = d.L
    x["L_liber"] = d.L - d.zona_rigida_i - d.zona_rigida_j
    x["zone_rigide"] = [d.zona_rigida_i, d.zona_rigida_j]
    surse["b"] = surse["h"] = d.surse.get("b, h", "ETABS")
    surse["L"] = d.surse.get("L", "ETABS")
    surse["L_ax"] = surse["L"]
    surse["L_liber"] = "L_ax minus zonele rigide ETABS la I și J"
    for c, s in (("I", d.capat_i), ("camp", d.camp), ("J", d.capat_j)):
        x["statii"][c] = s.statie
        for e in EFORTURI:
            x["eforturi"][c][e] = getattr(s, e)
            surse[f"{c}.{e}"] = d.surse.get("eforturi", "ETABS")
    if d.clasa_ductilitate:
        x["dc"] = d.clasa_ductilitate.value
        surse["dc"] = d.surse.get("DC", "ETABS")
    elif "dc" in x.get("surse", {}):
        x["dc"] = ""
    x["surse"] = surse
    return x


def lungime_libera(intrari: dict) -> float:
    L = float(intrari.get("L_liber", intrari["L"]))
    if "L_ax" in intrari:
        ax = float(intrari["L_ax"])
        if not math.isfinite(ax) or ax <= 0 or L > ax + 1e-6:
            raise DateInvalide(["L_ax trebuie să fie pozitivă și cel puțin egală cu L_liber"])
    return L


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
        "V_etr": f.V_etr, "V_Rd_s": f.V_Rd_s, "ok_etrieri": f.ok_etrieri,
        "etrieri_zone": {z: asdict(v) | {"raport": v.raport, "ok": v.ok} for z, v in f.zone.items()},
        "Asw_s_nec": f.Asw_s_nec, "inclinate": f.inclinate_necesare,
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
