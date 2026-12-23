"""Furnizorul de input din ETABS.

Fluxul:
1. inginerul alege grinda după etichetă și etaj;
2. `citeste_grinda` extrage din ETABS ce variază de la o grindă la alta (geometrie, secțiune,
   eforturi, DC) → `DateEtabs`;
3. inginerul introduce restul, inclusiv materialele (clasa betonului, f_yk, f_yd) → `DateManuale`;
4. `date_grinda` le combină în `DateGrinda`, intrarea nucleului de calcul.

Fiecare valoare păstrează sursa, ca raportul să o poată afișa.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..date_intrare import (
    C_MIN,
    ArmareSectiune,
    ClasaDuctilitate,
    DateGrinda,
    DateInvalide,
    Eforturi,
    SetEtrieri,
)
from ..eforturi_reazem import NOD, valori, variante
from ..materiale import Beton, Otel
from . import citire
from .conexiune import EtabsError, unitati
from .eforturi import CititorEforturi, sesiune

TOLERANTA_STATIE = 1e-6  # m


@dataclass(frozen=True)
class SetariEtabs:
    combinatie_seismica: str = "ENVE"  # înfășurătoarea seismică (M3 max / min)
    combinatie_gravitationala: str = "GS"  # gravitațională din gruparea seismică (V2)
    camp_maxim: bool = True
    ductilitate_implicita: str | None = None  # clasa barelor cărora ETABS nu le dă una („DCH” / „DCM”); None = nu se alege
    eforturi_reazem: str = NOD  # secțiunea din care se iau eforturile pe reazem (vezi eforturi_reazem.ALEGERI)


@dataclass(frozen=True)
class EforturiStatie:
    """Eforturile dintr-o stație: M3 max / min din înfășurătoare, V2 din GS.

    `randuri_seism` / `randuri_grav` sunt rândurile ETABS din care provin valorile; o stație are
    mai multe rânduri acolo unde obiectul e împărțit în elemente (capătul elementului din stânga și
    începutul celui din dreapta)."""

    statie: float  # m, de la capătul I
    M_max: float  # kNm
    M_min: float  # kNm
    V_G: float  # kN
    randuri_seism: tuple[citire.RandEfort, ...] = ()
    randuri_grav: tuple[citire.RandEfort, ...] = ()


@dataclass(frozen=True)
class DateEtabs:
    """Ce s-a extras din ETABS pentru o grindă. Unități ca în DateGrinda."""

    eticheta: str
    etaj: str
    nume: str  # numele unic ETABS
    sectiune: str
    b: float  # mm, din proprietățile secțiunii (T2)
    h: float  # mm, din proprietățile secțiunii (T3)
    L: float  # m, între nodurile I și J
    zona_rigida_i: float  # m, end offset la I
    zona_rigida_j: float  # m, end offset la J
    clasa_ductilitate: ClasaDuctilitate | None
    combinatii: SetariEtabs
    capat_i: EforturiStatie  # prima stație
    capat_j: EforturiStatie  # ultima stație
    camp: EforturiStatie  # stația interioară cu M3 maxim din combinația aleasă
    surse: dict[str, str] = field(default_factory=dict)
    avertizari: list[str] = field(default_factory=list)
    diagrama_V_G: tuple[tuple[float, float], ...] = ()
    extreme: dict[str, citire.RandEfort] = field(default_factory=dict)
    ductilitate_presupusa: str | None = None  # clasa pusă de program sau aleasă la citire, fiindcă ETABS nu o dă
    ductilitate_motiv: str = ""  # de ce nu o dă ETABS
    # (x relativ 0…1 între prima și ultima stație, M_max, M_min), kNm; numai pentru desen, nu intră în calcul
    infasuratoare_M: tuple[tuple[float, float, float], ...] = ()
    # eforturile din nod, de la fața reazemului și maximul lor (vezi eforturi_reazem.variante)
    pe_reazem: dict = field(default_factory=dict)

    @property
    def L_liber(self) -> float:
        return self.L - self.zona_rigida_i - self.zona_rigida_j

    @property
    def eforturi(self) -> Eforturi:
        return Eforturi(
            M_max_0=self.capat_i.M_max, M_max_L=self.capat_j.M_max,
            M_min_0=self.capat_i.M_min, M_min_L=self.capat_j.M_min,
            V_G_0=self.capat_i.V_G, V_G_L=self.capat_j.V_G,
            M_max_camp=self.camp.M_max,
            V_G_statii=self.diagrama_V_G,
        )


@dataclass(frozen=True)
class DateManuale:
    """Ce introduce inginerul: materialele, armarea și parametrii de calcul.
    `L` și `clasa_ductilitate` sunt opționale – dacă lipsesc se iau din ETABS."""

    clasa_beton: str  # ex. "C35/45"
    otel: Otel  # f_yk (pentru ρ_min) și f_yd
    armare_jos: ArmareSectiune
    armare_st: ArmareSectiune
    armare_dr: ArmareSectiune
    etrieri: tuple[SetEtrieri, ...]
    gamma_Rd: float
    c_inf: float = C_MIN
    c_sup: float = C_MIN
    e: float | None = None
    L: float | None = None
    clasa_ductilitate: ClasaDuctilitate | None = None


# ---------------------------------------------------------------- citire


@dataclass(frozen=True)
class ModelEtabs:
    """Ce trebuie interfeței ca să aleagă grinda: fișierul, etajele, combinațiile."""

    fisier: str
    etaje: list[str]
    combinatii: list[str]
    infasuratori: list[str]  # combinațiile de tip Envelope
    seismice: list[str] = field(default_factory=list)  # combinațiile simple cu acțiunea seismică

    @property
    def lista_seismica(self) -> str:
        """Combinațiile seismice ca listă „A; B; …” (înfășurătoarea se face în program)."""
        return f"{citire.SEPARATOR} ".join(self.seismice)


def citeste_model(sap) -> ModelEtabs:
    combinatii = citire.combinatii(sap)
    return ModelEtabs(
        fisier=str(sap.GetModelFilename()),
        etaje=citire.etaje(sap),
        combinatii=combinatii,
        infasuratori=[c for c in combinatii if citire.tip_combinatie(sap, c) == citire.COMBINATIE_INFASURATOARE],
        seismice=_seismice(sap),
    )


def _seismice(sap) -> list[str]:
    try:
        return citire.combinatii_seismice(sap)
    except Exception:  # versiune / model fără API-ul cazurilor: lista rămâne goală (se alege manual)
        return []


def grinzi_pe_etaj(sap, etaj: str) -> list[str]:
    """Etichetele grinzilor de pe `etaj`, sortate natural (B2 înaintea lui B10)."""
    return sorted({e for e, _ in citire.etichete_grinzi(sap, etaj)}, key=_cheie_naturala)


def _cheie_naturala(text: str) -> list:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", text)]



CLASA_ALEASA = "aleasă la citire"
CLASA_DIN_PROIECT = "păstrată din proiect"


def text_ductilitate(motiv: str, clasa: str | None, origine: str = "") -> str:
    """Nota unei deschideri căreia ETABS nu îi dă clasa de ductilitate. Cu `origine` (`CLASA_ALEASA` sau
    `CLASA_DIN_PROIECT`) clasa e hotărâtă de utilizator și nota e informativă; altfel cere verificarea."""
    if origine:
        return f"Clasa de ductilitate {clasa}, {origine}; din ETABS nu se poate lua: {motiv}."
    return (f"Clasa de ductilitate nu se poate lua din ETABS: {motiv}. "
            + (f"S-a presupus {clasa}: verific-o." if clasa else "Trebuie introdusă manual."))


def citeste_grinda(sap, eticheta: str, etaj: str, setari: SetariEtabs = SetariEtabs(),
                   cititor: CititorEforturi | None = None) -> DateEtabs:
    """Extrage din ETABS datele grinzii `eticheta` de la etajul `etaj`. `cititor`: sesiunea de citire a eforturilor,
    când se citesc mai multe grinzi."""
    surse: dict[str, str] = {}
    avertizari: list[str] = []

    with unitati(sap):
        nume = citire.nume_din_eticheta(sap, eticheta, etaj)
        obiect = citire.obiect_frame(sap, nume)
        if obiect.orientare != citire.ORIENTARE_GRINDA:
            raise EtabsError(f"Obiectul {eticheta} / {etaj} (nume {nume}) nu este o grindă în ETABS.")

        sectiune = citire.sectiune_dreptunghiulara(sap, obiect.sectiune)
        surse["b, h"] = f"ETABS: proprietățile secțiunii „{sectiune.nume}” (T2, T3)"
        surse["L"] = "ETABS: distanța între nodurile I și J"
        zona_i, zona_j = citire.zone_rigide(sap, nume)

        dc, motiv = citire.clasa_ductilitate_ec2(sap, nume)
        if dc:
            surse["DC"] = f"ETABS: {motiv}"
        else:
            avertizari.append(text_ductilitate(motiv, setari.ductilitate_implicita,
                                               CLASA_ALEASA if setari.ductilitate_implicita else ""))

        _verifica_combinatii(sap, setari, avertizari)
        with sesiune(sap, cititor) as c:
            randuri_seism = c.eforturi(nume, setari.combinatie_seismica)
            randuri_grav = c.eforturi(nume, setari.combinatie_gravitationala)

    capat_i, capat_j, camp = _eforturi_statii(randuri_seism, randuri_grav, obiect.lungime, avertizari,
                                            camp_maxim=setari.camp_maxim)
    surse["eforturi"] = (
        f"ETABS: M3 din „{setari.combinatie_seismica}”, V2 din „{setari.combinatie_gravitationala}”, "
        f"stațiile {capat_i.statie:.3f} m și {capat_j.statie:.3f} m"
    )
    if zona_i or zona_j:
        avertizari.append(
            f"Grinda are zone rigide (end offset) I = {zona_i:.3f} m, J = {zona_j:.3f} m: eforturile de la "
            f"capete sunt la fața reazemului (stațiile {capat_i.statie:.3f} și {capat_j.statie:.3f} m), "
            f"iar L = {obiect.lungime:.3f} m este între noduri (lumina = {obiect.lungime - zona_i - zona_j:.3f} m)."
        )

    return DateEtabs(
        eticheta=eticheta, etaj=etaj, nume=nume, sectiune=sectiune.nume,
        b=sectiune.b * 1000, h=sectiune.h * 1000, L=obiect.lungime,
        zona_rigida_i=zona_i, zona_rigida_j=zona_j,
        clasa_ductilitate=ClasaDuctilitate(dc) if dc else None,
        combinatii=setari, capat_i=capat_i, capat_j=capat_j, camp=camp,
        surse=surse, avertizari=avertizari, diagrama_V_G=_diagrama_V_G(randuri_grav),
        infasuratoare_M=infasuratoare_M(randuri_seism),
        pe_reazem=pe_reazem(randuri_seism, randuri_grav, (capat_i, camp, capat_j), obiect.lungime, zona_i, zona_j),
        extreme=extreme_statii(randuri_seism, randuri_grav),
        ductilitate_presupusa=None if dc else setari.ductilitate_implicita, ductilitate_motiv="" if dc else motiv,
    )


def _verifica_combinatii(sap, setari: SetariEtabs, avertizari: list[str]) -> None:
    existente = citire.combinatii(sap)
    seism = citire.lista_combinatii(setari.combinatie_seismica)
    grav = citire.lista_combinatii(setari.combinatie_gravitationala)
    if not seism or len(grav) != 1:
        raise EtabsError("Alege combinația ETABS pentru M (sau o listă „A; B”) și o singură combinație pentru V_G.")
    for nume in seism + grav:
        if nume not in existente:
            raise EtabsError(
                f"Combinația „{nume}” nu există în model. Combinații disponibile: {', '.join(existente)}"
            )
    if len(seism) == 1 and citire.tip_combinatie(sap, seism[0]) != citire.COMBINATIE_INFASURATOARE:
        avertizari.append(
            f"Combinația „{setari.combinatie_seismica}” nu este de tip Envelope în ETABS."
        )


def _grupeaza(randuri: list[citire.RandEfort]) -> dict[float, list[citire.RandEfort]]:
    statii: dict[float, list[citire.RandEfort]] = {}
    for r in sorted(randuri, key=lambda r: r.statie):
        cheie = next((s for s in statii if abs(s - r.statie) <= TOLERANTA_STATIE), r.statie)
        statii.setdefault(cheie, []).append(r)
    return statii


def _diagrama_V_G(randuri: list[citire.RandEfort]) -> tuple[tuple[float, float], ...]:
    grupate = _grupeaza(randuri)
    inceput, sfarsit = min(grupate), max(grupate)
    if sfarsit <= inceput:
        return ()
    return tuple(((s - inceput) / (sfarsit - inceput), max(abs(r.V2) for r in grupate[s]))
                 for s in sorted(grupate))


def infasuratoare_M(randuri: list[citire.RandEfort]) -> tuple[tuple[float, float, float], ...]:
    """(x relativ, M_max, M_min) pe stații, din toate rândurile combinației sau ale listei „A; B”. Unde barele se
    întâlnesc, stația apare o dată, cu extremele ambelor capete."""
    grupate = _grupeaza(randuri)
    inceput, sfarsit = min(grupate), max(grupate)
    if sfarsit <= inceput:
        return ()
    return tuple((round((s - inceput) / (sfarsit - inceput), 4), round(max(r.M3 for r in grupate[s]), 2),
                  round(min(r.M3 for r in grupate[s]), 2)) for s in sorted(grupate))


def pe_reazem(seism: list[citire.RandEfort], grav: list[citire.RandEfort], statii: tuple[EforturiStatie, ...],
              lungime: float, zona_i: float, zona_j: float) -> dict:
    """Variantele de eforturi pe reazeme (`eforturi_reazem.variante`), din stațiile folosite: capătul I, câmpul, J."""
    nod = {c: valori(s.statie, s.randuri_seism, s.randuri_grav) for c, s in zip(("I", "camp", "J"), statii)}
    return variante(seism, grav, nod, lungime, zona_i, zona_j)


def extreme_statii(seism: list[citire.RandEfort], grav: list[citire.RandEfort]) -> dict[str, citire.RandEfort]:
    return {"M_max": max(seism, key=lambda r: r.M3), "M_min": min(seism, key=lambda r: r.M3),
            "V_G_abs": max(grav, key=lambda r: abs(r.V2))}


def _eforturi_statii(
    seism: list[citire.RandEfort],
    grav: list[citire.RandEfort],
    lungime: float,
    avertizari: list[str],
    *,
    camp_maxim: bool = True,
) -> tuple[EforturiStatie, EforturiStatie, EforturiStatie]:
    """Capetele sunt stațiile extreme. În câmp se folosește maximul din stațiile interioare."""
    s_seism, s_grav = _grupeaza(seism), _grupeaza(grav)
    statii = sorted(s_seism)
    if len(statii) < 3:
        raise EtabsError("Combinația pentru M nu are stații interioare pe deschidere. Adaugă stații de ieșire în ETABS "
                         "pentru a verifica maximul din câmp.")
    if camp_maxim:
        critic = max(statii[1:-1],
                     key=lambda s: (max(r.M3 for r in s_seism[s]), -abs(s - lungime / 2)))
    else:
        critic = min(statii[1:-1], key=lambda s: abs(s - lungime / 2))
    rezultat = []
    for s in (statii[0], statii[-1], critic):
        m3 = [r.M3 for r in s_seism[s]]
        g = next((v for k, v in s_grav.items() if abs(k - s) <= TOLERANTA_STATIE), None)
        if g is None:
            raise EtabsError(f"Combinația gravitațională nu are rezultate în stația {s:.3f} m.")
        # mai multe rânduri pe stație: fie capetele a două elemente (grinda e divizată de
        # grinzile secundare – V2 sare din cauza forței concentrate), fie o înfășurătoare
        V_G = max((r.V2 for r in g), key=abs)
        if any(r.tip_pas in citire.PAS_INFASURATOARE for r in g):
            avertizari.append(
                f"Combinația gravitațională e înfășurătoare (rânduri Max/Min în stația {s:.3f} m); "
                "s-a luat V2 maxim în valoare absolută."
            )
        rezultat.append(EforturiStatie(
            statie=s, M_max=max(m3), M_min=min(m3), V_G=V_G,
            randuri_seism=tuple(s_seism[s]), randuri_grav=tuple(g),
        ))
    return rezultat[0], rezultat[1], rezultat[2]


# ---------------------------------------------------------------- combinare


def date_grinda(etabs: DateEtabs, manual: DateManuale) -> DateGrinda:
    """Combină datele din ETABS cu cele introduse de inginer. Valorile manuale au prioritate."""
    erori: list[str] = []

    dc = manual.clasa_ductilitate or etabs.clasa_ductilitate
    if dc is None:
        erori.append("clasa de ductilitate lipsește: nu e setată în ETABS și nu a fost introdusă")

    beton = None
    try:
        beton = Beton.din_clasa(manual.clasa_beton)
    except ValueError as e:
        erori.append(str(e))

    if erori:
        raise DateInvalide(erori)

    return DateGrinda(
        nume=f"{etabs.eticheta} / {etabs.etaj}",
        eforturi=etabs.eforturi,
        b=etabs.b, h=etabs.h,
        L=manual.L if manual.L is not None else etabs.L,
        L0=etabs.L_liber if manual.L is None else None,
        beton=beton,
        clasa_ductilitate=dc,
        gamma_Rd=manual.gamma_Rd,
        armare_jos=manual.armare_jos, armare_st=manual.armare_st, armare_dr=manual.armare_dr,
        etrieri=manual.etrieri,
        otel=manual.otel,
        c_inf=manual.c_inf, c_sup=manual.c_sup, e=manual.e,
    )
