"""Ecranul „Grinda”: tot ce afișează (detalii, desen) și modificările făcute din el.

Modificările trec prin `s.modifica`, respectă armătura comună pe reazemele interioare și recalculează cu același
calcul ca linia de comandă (dacă setarea „Calcul automat” e pornită; altfel rezultatele vechi se șterg).
"""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from typing import Literal, TypedDict

from ... import armare as arm
from ... import avertizari, desen
from ... import redistribuire as red
from ...date_intrare import FORTA_TAIETOARE, SetEtrieri, lungime_zona_reazem
from ...desen.primitive import Desen
from ...materiale import CLASE_BETON
from ...calcul_grinda import calculeaza_grinzi
from ...proiect import (
    EFORTURI, MATERIALE_IMPLICITE, RANDURI_MAXIM, DeschidereProiect, GrindaProiect, Proiect, deschideri_manuale, lungime_ax,
    redenumeste, seteaza_armare_fata,
)
from ..erori import EroareAplicatie
from ..registru import operatie
from ..sesiune import Sesiune
from .comune import RezumatGrinda, rezumat_grinda
from .grinda_date import (
    AvertizareGrinda, Capat, DetaliiGrinda, FataGrinda, GrupaBare, LocEcran, MaterialeGrinda, Sectiune, SetEtrieriDate,
    date_deschidere_grinda, finit,
)

GRUPE_MAXIM = 3
VedereGrinda = Literal["ansamblu", "deschidere", "sectiuni", "eforturi"]


# ---------------------------------------------------------------- ajutoare folosite și de celelalte operații


def nume(g: GrindaProiect) -> str:
    return g.titlu + (f" · {g.etaj}" if g.etaj else "")


def alege_deschiderea(g: GrindaProiect, i: int) -> DeschidereProiect:
    if not 0 <= i < len(g.deschideri):
        raise EroareAplicatie(f"Grinda {g.titlu} are {len(g.deschideri)} deschideri.", "deschidere_lipsa")
    return g.deschideri[i]


def dupa_modificare(s: Sesiune, p: Proiect, grinzi: Iterable[GrindaProiect]) -> None:
    """Recalculează grinzile atinse sau, cu calculul automat oprit, le marchează necalculate."""
    if s.setari["calcul.automat"]:
        calculeaza_grinzi(p, grinzi)
        return
    for g in grinzi:
        for d in g.deschideri:
            d.rezultat = None


def transferuri(p: Proiect, g: GrindaProiect) -> list[red.Transfer]:
    """Redistribuirile pe reazemele grinzii, din ultimul calcul (pentru săgețile din desen)."""
    prag, activ = red.prag_din_reguli(p.reguli_armare)
    return red.analizeaza(g, [red.momente_rezultat(d.rezultat) for d in g.deschideri], prag, activ)


def cere_diagramele(s: Sesiune, vedere: str) -> None:
    """Vederea „eforturi” ține de modulul ei, nu de operație."""
    if vedere == "eforturi" and not s.setari.modul_activ("diagrame"):
        raise EroareAplicatie("Diagramele de eforturi sunt oprite. Pornește-le din Setări, la module.", "modul_oprit",
                              modul="diagrame")


def deseneaza(p: Proiect, g: GrindaProiect, vedere: str, i: int | None, cu_sectiuni: bool,
              loc: LocEcran | None = None) -> Desen:
    """Desenul cerut (eforturile: ale deschiderii i sau, cu None, ale întregii grinzi), cu textele potrivite pentru locul de pe ecran; o geometrie imposibilă devine un mesaj."""
    if i is not None or vedere in ("deschidere", "sectiuni"):
        alege_deschiderea(g, i or 0)
    try:
        t = transferuri(p, g)
        if vedere == "sectiuni":
            return desen.sectiuni(g, i or 0)

        def fa(scara: float | None) -> Desen:
            if vedere == "ansamblu":
                return desen.ansamblu(g, t, titlu=False, scara=scara)
            if vedere == "eforturi":
                return desen.eforturi(g, i, titlu=False, scara=scara)
            return desen.deschidere(g, i or 0, t, cu_sectiuni=cu_sectiuni, titlu=False, scara=scara)

        return desen.pentru_ecran(fa, loc["latime"], loc["inaltime"]) if loc else fa(None)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        raise EroareAplicatie(f"Desenul nu se poate face: {e}. Verifică lungimile și reazemele.", "desen") from e


# ---------------------------------------------------------------- citire


@operatie("grinda.detalii")
def detalii(s: Sesiune, id: str) -> DetaliiGrinda:  # noqa: A002 – numele din contract
    """Tot ce arată ecranul unei grinzi: materiale, deschideri, armare, rezultate și avertizări."""
    with s.lacat:
        g, reguli = s.grinda(id), avertizari.reguli_din(s.proiect.reguli_armare)
        m = g.materiale
        return DetaliiGrinda(
            rezumat=rezumat_grinda(g), revizie=s.revizie, clase_beton=list(CLASE_BETON),
            materiale=MaterialeGrinda(
                beton=str(m["beton"]), e=finit(m.get("e")), forta_taietoare=m.get("forta_taietoare") or "capete",
                **{k: float(m[k]) for k in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup")}),
            armare_continua=g.armare_continua, familie=g.familie,
            deschideri=[date_deschidere_grinda(g, i, reguli) for i in range(len(g.deschideri))],
            avertizari=[AvertizareGrinda(deschidere=a.deschidere, gravitate=a.gravitate, text=a.text)
                        for a in avertizari.avertizari_proiect(s.proiect, [g])])


@operatie("grinda.desen")
def desenul(s: Sesiune, id: str, vedere: VedereGrinda, deschidere: int | None = None,  # noqa: A002
            cu_sectiuni: bool = True, loc: LocEcran | None = None) -> Desen:
    """Desenul armării: toată grinda, o deschidere (cu secțiunile ei) sau numai secțiunile; `eforturi`: diagramele M
    și V ale deschiderii sau, fără ea, ale întregii grinzi. `loc`: câți pixeli are pe ecran, ca textele să se citească
    la încadrare."""
    cere_diagramele(s, vedere)
    with s.lacat:
        return deseneaza(s.proiect, s.grinda(id), vedere, deschidere, cu_sectiuni, loc)


# ---------------------------------------------------------------- modificări


class ValoriGeometrie(TypedDict, total=False):
    b: float
    h: float
    L: float
    L0: float | None  # null = automată
    dc: Literal["DCL", "DCM", "DCH"]


class ValoriMateriale(TypedDict, total=False):
    beton: str
    fyk: float
    fyd: float
    gamma_Rd: float
    c_inf: float
    c_sup: float
    e: float | None
    forta_taietoare: Literal["capete", "maxima"]
    armare_continua: bool


def _pozitiv(v, ce: str, zero: bool = False) -> float:
    v = finit(v) if not isinstance(v, bool) else None
    if v is None or v < 0 or (v == 0 and not zero):
        raise EroareAplicatie(f"{ce}: scrie un număr {'cel puțin zero' if zero else 'mai mare ca zero'}.", "valoare")
    return v


def _straine(valori: dict, admise: Iterable[str]) -> None:
    straine = sorted(set(valori) - set(admise))
    if straine:
        raise EroareAplicatie(f"Câmpuri necunoscute: {', '.join(straine)}.", "parametri")


@operatie("grinda.seteaza_armare")
def seteaza_armare(s: Sesiune, id: str, deschidere: int, sectiune: Sectiune,  # noqa: A002
                   randuri: list[list[GrupaBare]]) -> list[FataGrinda]:
    """Schimbă barele unei secțiuni; întoarce secțiunile scrise (și fața vecină, când reazemul e comun)."""
    g = s.grinda(id)
    alege_deschiderea(g, deschidere)
    try:
        cfg = arm.normalizeaza([[(x["n"], x["d"]) for x in r] for r in randuri])
    except (KeyError, TypeError, ValueError) as e:
        raise EroareAplicatie("Armătura nu are forma așteptată: n bare × diametru.", "armare") from e
    if not cfg:
        raise EroareAplicatie("Secțiunea are nevoie de cel puțin o grupă de bare.", "armare_goala")
    if len(cfg) > RANDURI_MAXIM or any(len(r) > GRUPE_MAXIM for r in cfg):
        raise EroareAplicatie(f"Cel mult {RANDURI_MAXIM} rânduri și {GRUPE_MAXIM} grupe pe rând.", "armare_randuri")
    with s.modifica(f"Armătura D{deschidere + 1} {sectiune}, {nume(g)}", [id]) as p:
        scrise = seteaza_armare_fata(g, deschidere, sectiune, cfg)
        dupa_modificare(s, p, [g])
    return [FataGrinda(deschidere=j, sectiune=k) for j, k in scrise]


@operatie("grinda.seteaza_etrieri")
def seteaza_etrieri(s: Sesiune, id: str, deschidere: int, seturi: list[SetEtrieriDate],  # noqa: A002
                    zona: Capat | None = None, lungimi: dict[str, float] | None = None) -> None:
    """Schimbă etrierii deschiderii sau ai unei zone; o zonă fără seturi revine la etrierii deschiderii."""
    g = s.grinda(id)
    d = alege_deschiderea(g, deschidere)
    if not seturi and zona is None:
        raise EroareAplicatie("Deschiderea are nevoie de cel puțin un set de etrieri.", "etrieri_goi")
    liste = [SetEtrieri(_pozitiv(x.get("diametru"), "Diametrul etrierilor"), _pozitiv(x.get("pas"), "Pasul etrierilor"),
                        2, None if x.get("pas_camp") is None else _pozitiv(x["pas_camp"], "Pasul din câmp")).ca_lista()
             for x in seturi]
    lungimi = {k: _pozitiv(v, f"Lungimea zonei {k}") for k, v in (lungimi or {}).items()}
    _straine(lungimi, ("I", "J"))
    with s.modifica(f"Etrierii D{deschidere + 1}, {nume(g)}", [id]) as p:
        x = d.intrari
        if zona is None:
            x["etrieri"] = liste
        else:
            zone = {**(x.get("etrieri_zone") or {}), zona: liste}
            x["etrieri_zone"] = {k: v for k, v in zone.items() if v}
            # sub jumătate din lumină, ca suma celor două zone să rămână mai mică decât ea
            implicita = round(min(lungime_zona_reazem(x.get("dc") or "", float(x["h"]), d.lumina()),
                                  0.45 * d.lumina()), 3)
            lungimi = {"I": implicita, "J": implicita, **(x.get("lungimi_zone") or {}), **lungimi}
        if lungimi:
            x["lungimi_zone"] = {**(x.get("lungimi_zone") or {}), **lungimi}
        dupa_modificare(s, p, [g])


@operatie("grinda.seteaza_inclinate")
def seteaza_inclinate(s: Sesiune, id: str, deschidere: int, bare: GrupaBare | None) -> None:  # noqa: A002
    """Schimbă barele înclinate ale deschiderii (n pe direcție); null = fără."""
    g = s.grinda(id)
    d = alege_deschiderea(g, deschidere)
    valoare = None
    if bare and bare.get("n"):
        valoare = [int(_pozitiv(bare["n"], "Numărul barelor înclinate")), _pozitiv(bare.get("d"), "Diametrul")]
    with s.modifica(f"Barele înclinate D{deschidere + 1}, {nume(g)}", [id]) as p:
        d.intrari["inclinate"] = valoare
        dupa_modificare(s, p, [g])


@operatie("grinda.seteaza_geometrie")
def seteaza_geometrie(s: Sesiune, id: str, deschidere: int, valori: ValoriGeometrie) -> None:  # noqa: A002
    """Schimbă datele deschiderii: b, h, L, lumina impusă, clasa de ductilitate."""
    g = s.grinda(id)
    d = alege_deschiderea(g, deschidere)
    _straine(valori, ValoriGeometrie.__annotations__)
    noi = {k: _pozitiv(valori[k], k) for k in ("b", "h", "L") if k in valori}
    if "L0" in valori:
        noi["L0"] = None if valori["L0"] is None else _pozitiv(valori["L0"], "Lumina")
    if "dc" in valori:
        if valori["dc"] not in ("DCL", "DCM", "DCH"):
            raise EroareAplicatie("Clasa de ductilitate este DCL, DCM sau DCH.", "valoare")
        noi["dc"] = valori["dc"]
    L, L0 = noi.get("L", lungime_ax(d.intrari)), noi.get("L0", d.intrari.get("L0"))
    if L0 and L0 > L + 1e-9:
        raise EroareAplicatie(f"Lumina ({L0:g} m) nu poate depăși lungimea ax la ax ({L:g} m).", "valoare")
    with s.modifica(f"Datele D{deschidere + 1}, {nume(g)}", [id]) as p:
        x = d.intrari
        x.update(noi)
        if "L" in noi:
            x.pop("L_ax", None)
        if "L0" in noi:
            x.pop("L_liber", None)
        x["surse"] = {k: v for k, v in (x.get("surse") or {}).items() if k not in noi}
        dupa_modificare(s, p, [g])


@operatie("grinda.seteaza_eforturi")
def seteaza_eforturi(s: Sesiune, id: str, deschidere: int, capat: Capat,  # noqa: A002
                     valori: dict[str, float]) -> None:
    """Schimbă eforturile unui capăt sau din câmp (M_max, M_min, V_G); valoarea devine „introdusă”."""
    g = s.grinda(id)
    d = alege_deschiderea(g, deschidere)
    _straine(valori, EFORTURI)
    if any(isinstance(v, bool) or finit(v) is None for v in valori.values()):
        raise EroareAplicatie("Eforturile sunt numere.", "valoare")
    with s.modifica(f"Eforturile D{deschidere + 1}, {nume(g)}", [id]) as p:
        x = d.intrari
        x["eforturi"][capat].update({k: float(v) for k, v in valori.items()})
        x["surse"] = {k: v for k, v in (x.get("surse") or {}).items() if k not in {f"{capat}.{e}" for e in valori}}
        dupa_modificare(s, p, [g])


@operatie("grinda.seteaza_materiale")
def seteaza_materiale(s: Sesiune, id: str, valori: ValoriMateriale) -> None:  # noqa: A002
    """Schimbă materialele grinzii și continuitatea armăturii pe reazemele interioare."""
    g = s.grinda(id)
    _straine(valori, ValoriMateriale.__annotations__)
    noi = {k: v for k, v in valori.items() if k != "armare_continua"}
    if noi.get("beton", "C30/37") not in CLASE_BETON:
        raise EroareAplicatie(f"Clasa de beton „{noi['beton']}” nu există.", "valoare")
    if noi.get("forta_taietoare", "capete") not in FORTA_TAIETOARE:
        raise EroareAplicatie("Forța tăietoare se ia pe capete sau maximă.", "valoare")
    for k in ("fyk", "fyd", "gamma_Rd", "c_inf", "c_sup", "e"):
        if k in noi and not (k == "e" and noi[k] is None):
            noi[k] = _pozitiv(noi[k], k, zero=k in ("c_inf", "c_sup", "e"))
    with s.modifica(f"Materialele, {nume(g)}", [id]) as p:
        g.materiale.update(noi)
        g.armare_continua = bool(valori.get("armare_continua", g.armare_continua))
        dupa_modificare(s, p, [g])


@operatie("grinda.adauga_manuala")
def adauga_manuala(s: Sesiune, titlu: str, etaj: str = "", numar: int = 1, lungime: float = 5.0) -> RezumatGrinda:
    """Adaugă o grindă introdusă manual, cu deschideri egale și materialele implicite ale utilizatorului."""
    if not titlu.strip():
        raise EroareAplicatie("Scrie un nume pentru grindă.", "valoare")
    if not 1 <= numar <= 20:
        raise EroareAplicatie("O grindă are între 1 și 20 de deschideri.", "valoare")
    g = GrindaProiect(titlu=titlu.strip(), etaj=etaj.strip(),
                      materiale={**MATERIALE_IMPLICITE, **(s.setari.implicit("materiale") or {})},
                      deschideri=deschideri_manuale(numar, _pozitiv(lungime, "Lungimea deschiderii")))
    with s.modifica(f"Grindă nouă: {nume(g)}") as p:
        p.grinzi.append(g)
    return rezumat_grinda(g)


@operatie("grinda.redenumeste")
def redenumeste_grinda(s: Sesiune, id: str, nume: str, toate_etajele: bool = False) -> int:  # noqa: A002
    """Dă grinzii un nume propriu; gol = etichetele din ETABS. Cu `toate_etajele`, și celor cu aceleași etichete de pe
    celelalte etaje. Întoarce câte grinzi și-au schimbat numele."""
    with s.lacat:
        g, copie = s.grinda(id), deepcopy(s.proiect)
        try:
            ids = [x.id for x in redenumeste(copie, copie.grinda(id), nume, toate_etajele)]
        except ValueError as e:
            raise EroareAplicatie(str(e), "valoare") from e
        if ids:
            with s.modifica(f"Nume: {g.titlu} → {copie.grinda(id).titlu}", ids) as p:
                redenumeste(p, g, nume, toate_etajele)
        return len(ids)


@operatie("grinda.sterge")
def sterge(s: Sesiune, ids: list[str]) -> int:
    """Șterge grinzi din proiect (se poate anula)."""
    grinzi = [s.grinda(i) for i in dict.fromkeys(ids)]
    if grinzi:
        de_sters = {g.id for g in grinzi}
        ce = nume(grinzi[0]) if len(grinzi) == 1 else f"{len(grinzi)} grinzi"
        with s.modifica(f"Ștergere: {ce}") as p:
            p.grinzi = [g for g in p.grinzi if g.id not in de_sters]
    return len(grinzi)


@operatie("grinda.calculeaza")
def calculeaza(s: Sesiune, ids: list[str] | None = None) -> list[RezumatGrinda]:
    """Calculează grinzile alese sau, fără listă, toate."""
    with s.lacat:
        grinzi = list(s.proiect.grinzi) if ids is None else [s.grinda(i) for i in dict.fromkeys(ids)]
        if grinzi:
            ce = nume(grinzi[0]) if len(grinzi) == 1 else f"{len(grinzi)} grinzi"
            with s.modifica(f"Calcul: {ce}", [g.id for g in grinzi]) as p:
                calculeaza_grinzi(p, grinzi)
        return [rezumat_grinda(g) for g in grinzi]
