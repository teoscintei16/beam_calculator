"""Legătura cu ETABS: instanțele, conectarea, combinațiile și importul grinzilor. Modelul numai se citește."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import TypedDict

from ... import proiect as pr_
from ...etabs import citire, conexiune, instante as inst, lanturi as lt
from ...etabs.amprenta import amprenta
from ...etabs.combinatii import seismice_lipsa
from ...etabs.eforturi import CititorEforturi
from ...etabs.furnizor import SetariEtabs, citeste_model
from ...proiect import GrindaProiect, Proiect
from ...redistribuire_automata import anuleaza_pentru
from ..conexiune_etabs import ModelDeschis
from ..erori import EroareAplicatie, LucrareAnulata
from ..lucrari import Lucrare
from ..registru import operatie
from ..sesiune import Sesiune
from .grinda import dupa_modificare

DUCTILITATI = ("DCH", "DCM")


class InstantaEtabs(TypedDict):
    """Un ETABS pornit. `fisier` e numele modelului din titlul ferestrei, fără folder."""

    pid: int
    versiune: str
    titlu: str
    fisier: str


class StareEtabs(TypedDict):
    """Modelul conectat; combinațiile sunt cele alese care există în el („” = de ales)."""

    conectat: bool
    fisier: str
    pid: int | None
    etaje: list[str]
    combinatii: list[str]
    combinatie_seismica: str
    combinatie_gravitationala: str
    analizat: bool


class VerificareCombinatii(TypedDict):
    """`lipsa`: combinațiile seismice ale modelului pe care selecția nu le cuprinde."""

    lipsa: list[str]
    avertizari: list[str]


class LantAles(TypedDict):
    id: str
    etaj: str


class RezultatImport(TypedDict):
    """`ids`: grinzile adăugate sau actualizate."""

    adaugate: int
    sarite: int
    inlocuite: int
    erori: list[str]
    ids: list[str]


# ---------------------------------------------------------------- instanțe și conectare


@operatie("etabs.instante")
def instante(s: Sesiune) -> list[InstantaEtabs]:
    """ETABS-urile pornite. Nu se conectează la ele."""
    return [InstantaEtabs(pid=i.pid, versiune=i.versiune, titlu=i.titlu, fisier=i.fisier) for i in inst.instante()]


@operatie("etabs.stare")
def stare(s: Sesiune) -> StareEtabs:
    """Modelul la care suntem conectați, cu etajele și combinațiile lui."""
    m = s.etabs.model
    if m is None or m.date is None:
        return StareEtabs(conectat=False, fisier="", pid=None, etaje=[], combinatii=[], combinatie_seismica="",
                          combinatie_gravitationala="", analizat=False)
    seismica, gravitationala = _combinatii_alese(s, m)
    return StareEtabs(conectat=True, fisier=m.fisier, pid=m.pid, etaje=list(m.date.etaje),
                      combinatii=list(m.date.combinatii), combinatie_seismica=seismica,
                      combinatie_gravitationala=gravitationala, analizat=bool(m.memorie.get("analizat")))


@operatie("etabs.conecteaza", lucrare=True)
def conecteaza(s: Sesiune, lucrare: Lucrare, pid: int | None = None) -> StareEtabs:
    """Se conectează la un ETABS pornit și îi citește etajele, combinațiile și geometria."""
    def deschide() -> ModelDeschis:
        lucrare.progres(0, 3, "Conectare la ETABS")
        sap = conexiune.ataseaza(pid)
        anterior = s.etabs.model
        m = ModelDeschis(sap, str(sap.GetModelFilename()), pid if pid is not None else _pid_unic())
        if anterior is not None and anterior.fisier == m.fisier:
            m.date, m.geometrie, m.memorie = anterior.date, anterior.geometrie, dict(anterior.memorie)
        _actualizeaza(s, m, lucrare.progres)
        lucrare.progres(3, 3, "Conectat")
        return m

    m = s.etabs.pe_fir(deschide)
    s.etabs.seteaza(m)
    _scrie_modelul(s, m)
    return stare(s)


@operatie("etabs.deconecteaza")
def deconecteaza(s: Sesiune) -> None:
    """Renunță la conexiune; ETABS și modelul lui rămân cum sunt."""
    s.etabs.pe_fir(lambda: s.etabs.seteaza(None))


def _pid_unic() -> int | None:
    pornite = inst.instante()
    return pornite[0].pid if len(pornite) == 1 else None


def _actualizeaza(s: Sesiune, m: ModelDeschis, progres: Callable[[int, int, str], object] | None = None) -> None:
    """Citește combinațiile și geometria, dacă nu sunt citite sau modelul s-a schimbat. Numai pe firul ETABS."""
    p = s.proiect
    toleranta = lt.toleranta(p.perete_max, doar_stalpi_pereti=p.continuitate_doar_stalpi_pereti)
    acum = amprenta(m.sap)
    m.memorie["analizat"] = citire.analizat(m.sap)
    neschimbat = m.date is not None and m.geometrie is not None and m.memorie.get("amprenta") == acum
    if not (neschimbat and s.setari["etabs.pastreaza_model"]):
        if progres is not None:
            progres(1, 3, "Etajele și combinațiile")
        m.fisier, m.date = str(m.sap.GetModelFilename()), citeste_model(m.sap)
        if progres is not None:
            progres(2, 3, "Geometria modelului")
        m.geometrie = lt.citeste_model_lanturi(m.sap, toleranta)
        m.memorie["amprenta"] = acum
    elif m.geometrie.toleranta != toleranta:
        m.geometrie.toleranta = toleranta
    m.geometrie.ignorate = list(p.ignorate)


def _scrie_modelul(s: Sesiune, m: ModelDeschis) -> None:
    """Etajele, modelul și – cât timp proiectul nu are grinzi din ETABS – combinațiile; numai dacă diferă."""
    p, nou = s.proiect, {"etaje": list(m.date.etaje)}
    if not p.model_etabs:
        nou["model_etabs"] = m.fisier
    if not any(g.sursa == "etabs" for g in p.grinzi):
        nou["combinatie_seismica"], nou["combinatie_gravitationala"] = _combinatii_alese(s, m)
        nou["eforturi_reazem"] = s.setari["etabs.moment_reazem"]
    _seteaza(s, "Conectare la ETABS", nou)


def _seteaza(s: Sesiune, descriere: str, valori: dict) -> None:
    with s.lacat:
        schimbate = {k: v for k, v in valori.items() if getattr(s.proiect, k) != v}
        if schimbate:
            with s.modifica(descriere) as p:
                for k, v in schimbate.items():
                    setattr(p, k, v)


# ---------------------------------------------------------------- combinații


def _combinatii_alese(s: Sesiune, m: ModelDeschis) -> tuple[str, str]:
    """Combinațiile proiectului care există în model, altfel cele implicite din setări, altfel „” (de ales)."""
    implicite = s.setari.implicit("combinatii") or {}
    existente = set(m.date.combinatii)
    out = []
    for cheie in ("seismica", "gravitationala"):
        candidate = (getattr(s.proiect, f"combinatie_{cheie}"), str(implicite.get(cheie) or ""))
        out.append(next((c for c in candidate if (nume := citire.lista_combinatii(c)) and set(nume) <= existente), ""))
    return out[0], out[1]


def _verifica(s: Sesiune, m: ModelDeschis, seismica: str) -> VerificareCombinatii:
    alese = citire.lista_combinatii(seismica)
    necunoscute = [c for c in alese if c not in m.date.combinatii]
    if necunoscute or not alese:
        raise EroareAplicatie(f"Combinația „{necunoscute[0]}” nu există în model. Alege alta." if necunoscute
                              else "Alege combinația seismică.", "combinatii")
    lipsa = seismice_lipsa(m.sap, seismica, m.date.seismice) if s.setari["etabs.combinatii_lipsa"] else []
    avertizari = []
    if len(alese) == 1 and alese[0] not in m.date.infasuratori:
        avertizari.append(f"„{alese[0]}” nu este o înfășurătoare.")
    return VerificareCombinatii(lipsa=lipsa, avertizari=avertizari)


@operatie("etabs.verifica_combinatii")
def verifica_combinatii(s: Sesiune, seismica: str) -> VerificareCombinatii:
    """Ce combinații seismice ale modelului nu cuprinde selecția („A” sau „A; B; C”). Nu schimbă proiectul."""
    return s.etabs.ruleaza(lambda m: _verifica(s, m, seismica))


@operatie("etabs.combinatii")
def combinatii(s: Sesiune, seismica: str, gravitationala: str) -> VerificareCombinatii:
    """Salvează combinațiile în proiect. Cea seismică poate fi o listă „A; B; C”, din care se face înfășurătoarea."""
    def f(m: ModelDeschis) -> VerificareCombinatii:
        alese = citire.lista_combinatii(gravitationala)
        if len(alese) != 1 or alese[0] not in m.date.combinatii:
            raise EroareAplicatie(f"Combinația gravitațională „{gravitationala}” nu există în model. Alege una singură.",
                                  "combinatii")
        return _verifica(s, m, seismica)

    v = s.etabs.ruleaza(f)
    noi = {"combinatie_seismica": f"{citire.SEPARATOR} ".join(citire.lista_combinatii(seismica)),
           "combinatie_gravitationala": gravitationala.strip()}
    vechi = [g for g in s.proiect.grinzi if g.sursa == "etabs"]
    if vechi and any(getattr(s.proiect, k) != x for k, x in noi.items()):
        v["avertizari"].append(f"Grinzile importate ({len(vechi)}) au eforturile din combinațiile vechi: recitește-le.")
    _seteaza(s, "Combinațiile ETABS", noi)
    return v


def _setari_citire(s: Sesiune, m: ModelDeschis, ductilitate: str | None) -> SetariEtabs:
    seismica, gravitationala = _combinatii_alese(s, m)
    if not (seismica and gravitationala):
        raise EroareAplicatie("Alege combinația seismică și cea gravitațională înainte de citire.", "combinatii")
    if ductilitate is None and s.setari["etabs.ductilitate_secundare"] in DUCTILITATI:
        ductilitate = s.setari["etabs.ductilitate_secundare"]
    if ductilitate not in (None, *DUCTILITATI):
        raise EroareAplicatie(f"Clasa de ductilitate poate fi {' sau '.join(DUCTILITATI)}.", "parametri")
    return SetariEtabs(seismica, gravitationala, ductilitate_implicita=ductilitate,
                       eforturi_reazem=s.proiect.eforturi_reazem)


def _cere_analiza(m: ModelDeschis) -> None:
    if not m.memorie.get("analizat"):
        raise EroareAplicatie("Modelul nu are rezultate. Rulează analiza în ETABS, apoi încearcă din nou.", "neanalizat")


# ---------------------------------------------------------------- import


@operatie("etabs.importa", lucrare=True)
def importa(s: Sesiune, lucrare: Lucrare, lanturi: list[LantAles] | None = None, ductilitate: str | None = None,
            inlocuieste: bool = False) -> RezultatImport:
    """Citește grinzile alese (fără listă: toate, de pe toate etajele) și le adaugă în proiect. Cele existente se sar."""
    def citeste(m: ModelDeschis):
        _actualizeaza(s, m)
        _cere_analiza(m)
        setari = _setari_citire(s, m, ductilitate)
        alese, erori = ([c for e in m.date.etaje for c in lt.lanturi_etaj(m.geometrie, e, s.proiect.reguli)[0]], []) \
            if lanturi is None else _lanturi_alese(s.proiect, m.geometrie, lanturi)
        existente = {(g.lant_id, g.etaj) for g in s.proiect.grinzi}
        noi = [c for c in alese if (c.id, c.story) not in existente]
        noi, conflicte = _fara_conflicte(s.proiect, m.geometrie, noi, inlocuieste)
        erori += conflicte
        grinzi = []
        materiale = {**pr_.MATERIALE_IMPLICITE, **(s.setari.implicit("materiale") or {})}
        for c, g in _citeste_lanturi(m, noi, setari, lucrare, erori, lambda c, cititor: lt.grinda_din_lant(
                m.sap, m.geometrie, c, setari, materiale, cititor)):
            grinzi.append(g)
        return grinzi, len(alese) - len(noi) - len(conflicte), erori, setari

    grinzi, sarite, erori, setari = s.etabs.ruleaza(citeste)
    if not grinzi:
        return RezultatImport(adaugate=0, sarite=sarite, inlocuite=0, erori=erori, ids=[])
    inlocuite, atinse, adaugate = 0, {}, []
    with s.modifica(f"Import din ETABS: {_cate(len(grinzi))}") as p:
        for g in grinzi:
            vechi, conflicte = pr_.suprapuneri_lant(p, g.lant_id, g.etaj)
            if conflicte or any((x.lant_id, x.etaj) == (g.lant_id, g.etaj) for x in p.grinzi):
                erori.append(f"{g.titlu} / {g.etaj}: proiectul s-a schimbat în timpul citirii.")
                continue
            if vechi:
                _, alte = pr_.inlocuieste_grinzi(p, vechi, g)
                atinse.update({x.id: x for x in alte})
                inlocuite += len(vechi)
            else:
                p.grinzi.append(g)
            adaugate.append(g)
            if nume := pr_.nume_mostenit(p, g):  # botezată deja pe alt etaj
                pr_.redenumeste(p, g, nume)
        p.combinatie_seismica, p.combinatie_gravitationala = setari.combinatie_seismica, setari.combinatie_gravitationala
        ramase = {x.id for x in p.grinzi}
        dupa_modificare(s, p, [x for x in atinse.values() if x.id in ramase])
    return RezultatImport(adaugate=len(adaugate), sarite=sarite, inlocuite=inlocuite, erori=erori,
                          ids=[g.id for g in adaugate])


def _cate(n: int) -> str:
    return "o grindă" if n == 1 else f"{n} grinzi"


def _lanturi_alese(p: Proiect, ml: lt.ModelLanturi, cerute: list[LantAles]) -> tuple[list, list[str]]:
    """Lanțurile cerute: cele de pe etaj (reguli și detecție) sau, după id, compuse din barele lor."""
    pe_etaj: dict[str, dict] = {}
    gasite, erori = [], []
    for x in cerute:
        etaj, id_ = x["etaj"], x["id"]
        if etaj not in pe_etaj:
            pe_etaj[etaj] = {c.id: c for c in lt.lanturi_etaj(ml, etaj, p.reguli)[0]}
        lant = pe_etaj[etaj].get(id_)
        if lant is None:
            bare = id_.split("+")
            try:
                if any(b not in ml.model.frames or ml.model.frames[b].story != etaj for b in bare):
                    raise conexiune.EtabsError("nu mai există în model pe acest etaj.")
                lant = lt.lant_din_bare(ml, bare, fortat=True)
            except conexiune.EtabsError as e:
                erori.append(f"Grinda {id_} / {etaj}: {e}")
                continue
        gasite.append(lant)
    return gasite, erori


def _fara_conflicte(p: Proiect, ml: lt.ModelLanturi, lanturi: list, inlocuieste: bool) -> tuple[list, list[str]]:
    """Lanțurile care se pot importa și motivele celorlalte. Ridică „inlocuire” dacă ar înlocui grinzi fără acord."""
    bune, conflicte, inlocuiri = [], [], []
    for c in lanturi:
        vechi, motive = pr_.suprapuneri_lant(p, c.id, c.story)
        if motive:
            conflicte.append(f"{ml.titlu(c)} / {c.story}: " + "; ".join(m for _, m in motive))
            continue
        bune.append(c)
        if vechi:
            inlocuiri.append(f"{ml.titlu(c)} / {c.story} înlocuiește "
                             + "; ".join(pr_.text_suprascris(g) for g in vechi))
    if inlocuiri and not inlocuieste:
        raise EroareAplicatie("Importul ar înlocui grinzi existente, cu armarea lor.", "inlocuire", grinzi=inlocuiri)
    return bune, conflicte


def _citeste_lanturi(m: ModelDeschis, lanturi: list, setari: SetariEtabs, lucrare: Lucrare, erori: list[str], citeste):
    """(lanț, rezultatul lui `citeste(lanț, cititor)`) pe rând, într-o singură sesiune ETABS. O grindă care nu se
    poate citi ajunge în `erori`; oprirea lucrării trece mai departe, după restaurarea stării ETABS."""
    ml, out = m.geometrie, []
    with CititorEforturi(m.sap) as cititor:
        cititor.preincarca(lt.bare_de_citit(ml, lanturi),
                           [setari.combinatie_seismica, setari.combinatie_gravitationala],
                           lambda k, n, text: lucrare.progres(k, n + len(lanturi), text))
        n = lucrare.n
        for k, c in enumerate(lanturi):
            lucrare.progres(max(n - len(lanturi), 0) + k, max(n, len(lanturi)), f"{ml.titlu(c)} / {c.story}")
            try:
                out.append((c, citeste(c, cititor)))
            except LucrareAnulata:
                raise
            except Exception as e:  # noqa: BLE001 – o grindă care nu se citește nu oprește restul
                erori.append(f"{ml.titlu(c)} / {c.story}: {e}")
    return out


# ---------------------------------------------------------------- recitire


@operatie("etabs.reciteste", lucrare=True)
def reciteste(s: Sesiune, lucrare: Lucrare, ids: list[str]) -> RezultatImport:
    """Recitește geometria și eforturile grinzilor; armarea rămâne. Redistribuirile celor schimbate se anulează."""
    copii = {i: deepcopy(s.grinda(i)) for i in dict.fromkeys(ids)}
    din_etabs = {i: g for i, g in copii.items() if g.sursa == "etabs"}

    def citeste(m: ModelDeschis):
        _actualizeaza(s, m)
        _cere_analiza(m)
        setari, erori, perechi = _setari_citire(s, m, None), [], []
        for g in din_etabs.values():
            try:
                perechi.append((lt.lant_grinda(m.geometrie, g), g))
            except conexiune.EtabsError as e:
                erori.append(str(e))
        dupa_lant = {id(c): g for c, g in perechi}
        citite = _citeste_lanturi(m, [c for c, _ in perechi], setari, lucrare, erori, lambda c, cititor: _recitita(
            m, dupa_lant[id(c)], setari, cititor))
        return [g for _, g in citite], erori

    grinzi, erori = s.etabs.ruleaza(citeste)
    if grinzi:
        with s.modifica(f"Recitire din ETABS: {_cate(len(grinzi))}") as p:
            _aplica_recitirea(s, p, grinzi)
    return RezultatImport(adaugate=0, sarite=len(copii) - len(din_etabs), inlocuite=len(grinzi), erori=erori,
                          ids=[g.id for g in grinzi])


def _recitita(m: ModelDeschis, g: GrindaProiect, setari: SetariEtabs, cititor: CititorEforturi) -> GrindaProiect:
    lt.reciteste_grinda(m.sap, m.geometrie, g, setari, cititor)
    return g


CITITE = ("b", "h", "L", "zone_rigide", "eforturi", "statii", "dc", "surse", "diagrama_V_G",
          "V_calcul")


def _aplica_recitirea(s: Sesiune, p: Proiect, grinzi: list[GrindaProiect]) -> None:
    """Pune datele recitite în grinzile proiectului și recalculează; armarea e cea din proiect, de acum."""
    actuale, schimbate = [], []
    for noua in grinzi:
        g = p.grinda(noua.id)
        if g is None or len(g.deschideri) != len(noua.deschideri):
            continue
        inainte = [(deepcopy(d.intrari), d.lumina(), d.separata_de_precedenta) for d in g.deschideri]
        for d, vechi in zip(noua.deschideri, g.deschideri):  # restul (armarea) se putea schimba în timpul citirii
            d.intrari = {k: v for k, v in vechi.intrari.items() if k != "L_ax"} | {k: d.intrari[k] for k in CITITE}
        g.deschideri, g.lant_id, g.membri = noua.deschideri, noua.lant_id, noua.membri
        g.avertizari, g.pozitie = noua.avertizari, noua.pozitie
        actuale.append(g)
        if any((d.intrari, d.lumina(), d.separata_de_precedenta) != x for d, x in zip(g.deschideri, inainte)):
            schimbate.append(g)
    dupa_modificare(s, p, {g.id: g for g in [*actuale, *anuleaza_pentru(p, schimbate)]}.values())
