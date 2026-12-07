"""Regulile motorului de propunere a armării. Toate sunt parametri: utilizatorul le poate schimba
(interfața construiește editorul din metadatele câmpurilor), salva și încărca (JSON).

Sursa: docs/reguli_armare/ (regulile pentru grinzi cu o deschidere și pentru grinzi continue).
Unde documentele se contrazic, valoarea implicită aleasă e notată în `ajutor` și în docs/motor_armare.md.
"""

from __future__ import annotations

import json
import math
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

DIAMETRE_STANDARD = [14.0, 16.0, 18.0, 20.0, 22.0, 25.0, 28.0]


def _p(implicit, eticheta: str, grup: str, ajutor: str = "", **limite):
    """Câmp cu metadate pentru editor: eticheta, grupul (tabul), textul de ajutor, min / max / pas / variante."""
    meta = {"eticheta": eticheta, "grup": grup, "ajutor": ajutor, **limite}
    if isinstance(implicit, (list, dict)):
        return field(default_factory=lambda v=implicit: deepcopy(v), metadata=meta)
    return field(default=implicit, metadata=meta)


# ---------------------------------------------------------------- profile


@dataclass
class Profil:
    """O treaptă de relaxare. Motorul încearcă profilele în ordine și se oprește la primul care dă soluții."""

    nume: str
    max_randuri: int = 2
    max_diametru: float = 25.0
    max_bare_rand1: str = "auto"  # "auto" = după lățimea grinzii; un număr; "" = doar geometria
    max_bare_rand2: int = 2
    max_bare_rand3: int = 0
    permite_mix: bool = False
    descriere: str = ""
    rezerva: bool = False  # se încearcă doar dacă profilele obișnuite nu dau nicio soluție
    modele_randuri: list[list[int]] = field(default_factory=list)

    def __post_init__(self):
        if any(not model or len(model) > 3 or any(type(n) is not int or n < 1 for n in model)
               for model in self.modele_randuri):
            raise ValueError(f"{self.nume}: modele_randuri trebuie să conțină liste cu 1–3 numere pozitive de bare")

    def limita_rand1(self, b: float, reguli: "Reguli") -> int | None:
        v = str(self.max_bare_rand1).strip().lower()
        if v in ("", "none", "-"):
            return None
        if v == "auto":
            return reguli.bare_rand1_maxim(b)
        return int(float(v))


PROFILE_IMPLICITE = [
    Profil("0 – strict", 2, 20.0, "auto", 2, 0, False,
           "max 2 rânduri, Φ ≤ 20, max 2 bare în rândul 2, rânduri uniforme, rândul 1 după lățime"),
    Profil("1 – optimizare fină pe rând", 2, 22.0, "auto", 2, 0, True,
           "Φ ≤ 22; rânduri mixte (2 diametre apropiate, simetric) doar dacă evită un diametru mai mare, "
           "mai multe bare sau un rând în plus"),
    Profil("2 – relaxare pe rândul 2", 2, 22.0, "", 3, 0, True, "3 bare în rândul 2, dacă geometria permite"),
    Profil("3 – diametre mari", 2, 25.0, "", 3, 0, True,
           "rezervă: Φ25 – excepțional, doar dacă Φ ≤ 22 nu ajunge", rezerva=True),
    Profil("4 – extrem: Φ28", 2, 28.0, "", 3, 0, True,
           "rezervă extremă: Φ28 – diametrul maxim, doar dacă nici Φ25 nu ajunge", rezerva=True),
]
# profilele implicite de dinainte de Φ28 (04.12.2026): un proiect salvat cu exact acestea primește și profilul 4
_PROFILE_FARA_28 = [p.nume for p in PROFILE_IMPLICITE[:4]]


# ---------------------------------------------------------------- criterii de comparare


@dataclass
class Criteriu:
    cheie: str
    activ: bool = True
    prag: float | None = None  # criteriile condiționate: diferența maximă de bare (diametrul maxim)
    trepte: int | None = None  # diametrul maxim: diferența minimă între diametre, în trepte


CRITERII_SIMPLA = [
    Criteriu("randuri"), Criteriu("diametru_max", prag=1, trepte=2), Criteriu("bare"), Criteriu("randuri_mixte"),
    Criteriu("diametre_distincte"), Criteriu("bare_rand2"), Criteriu("bare_rand3"), Criteriu("bare_secundare"),
    Criteriu("simetrie"), Criteriu("raport"), Criteriu("arie"),
]
# Grinzile continue: întâi aceeași armare de bază (rândul 1) pe reazeme / câmpuri, iar bara suplimentară (rândul 2)
# doar pe reazemul care o cere (decizie 04.12.2026). Cu „familii” pe primul loc, un reazem puțin solicitat primea
# armarea completă a vecinului (ex. 5Φ25 / 2Φ25 la MRd/MEd = 1.47), iar regula de 50 % urca și câmpul.
CRITERII_CONTINUA = [
    Criteriu("familii_rand1"), Criteriu("randuri"), Criteriu("diametru_max", prag=1, trepte=2), Criteriu("bare"),
    Criteriu("randuri_mixte"), Criteriu("diametre_distincte"), Criteriu("bare_rand2"), Criteriu("bare_rand3"),
    Criteriu("bare_secundare"), Criteriu("tranzitii_rand1"), Criteriu("familii"), Criteriu("tranzitii"),
    Criteriu("simetrie"), Criteriu("raport"), Criteriu("arie"),
]
# ordinea implicită dinainte (o listă salvată identică se înlocuiește cu cea nouă)
_CRITERII_CONTINUA_V1 = [
    ("familii", True), ("tranzitii", True), ("familii_rand1", False), ("randuri", True), ("diametru_max", True),
    ("bare", True), ("randuri_mixte", True), ("diametre_distincte", True), ("bare_rand2", True), ("bare_rand3", True),
    ("bare_secundare", True), ("simetrie", True), ("raport", True), ("arie", True),
]


# ---------------------------------------------------------------- reguli


@dataclass
class Reguli:
    # --- diametre
    diametre: list = _p(DIAMETRE_STANDARD, "Diametre disponibile [mm]", "Diametre",
                        "Lista diametrelor din care se aleg barele, crescător. Treptele pentru rândurile mixte se "
                        "numără în această listă.", tip="lista_numere")
    diametru_minim: float = _p(14.0, "Diametrul minim [mm]", "Diametre", "Regulă hard: Φ ≥ 14.", min=6, max=40)

    # --- bare pe rânduri
    min_bare_rand1: int = _p(3, "Minim bare în rândul 1", "Rânduri",
                             "Regulă hard: 3Φ14 e armarea minimă absolută, deci cel puțin 3 bare în rândul 1 "
                             "(documentele cer cel puțin 2, la colțuri).", min=2, max=10)
    min_bare_rand_superior: int = _p(2, "Minim bare în rândurile 2 și 3", "Rânduri",
                                     "Documentele numesc „mic” 1–2 bare în rândul 2; implicit 2 (sub barele de colț). "
                                     "Pune 1 ca să permiți o singură bară centrală.", min=1, max=10)
    bare_rand1_dupa_latime: list = _p([[250, 3], [350, 4], [500, 5], [100000, 6]],
                                      "Bare preferate în rândul 1, după lățime", "Rânduri",
                                      "Perechi [b maxim în mm, număr maxim de bare]: profilele cu „auto” limitează rândul 1 "
                                      "(„preferabil max 3 sau 4 bare, în funcție de lățime”).", tip="tabel_latime")
    randuri_maxim: int = _p(2, "Număr maxim de rânduri", "Rânduri",
                            "Regulă hard, peste profile: niciodată 3 rânduri (decizie 04.12.2026). Pune 3 doar dacă "
                            "vrei să permiți un profil cu 3 rânduri.", min=1, max=3)
    rand_superior_max_bare_rand1: bool = _p(True, "Rândurile 2 și 3 nu au mai multe bare decât rândul 1", "Rânduri",
                                            "Regulă hard: barele rândurilor interioare stau sub barele rândului 1.")
    rand_superior_diametru_max_rand1: bool = _p(True, "Rândurile 2 și 3 au Φ ≤ Φ max din rândul 1", "Rânduri")

    # --- rânduri mixte
    permite_diametre_mixte: bool = _p(True, "Se permit diametre diferite pe același rând", "Rânduri mixte",
                                      "Intrare din documente; profilele 1–4 le folosesc doar dacă e bifat.")
    mix_doar_rand1: bool = _p(True, "Rânduri mixte doar pe rândul 1", "Rânduri mixte")
    mix_max_trepte: int = _p(3, "Diferența maximă între diametre [trepte]", "Rânduri mixte",
                             "Trepte în lista diametrelor (14→20 = 3 trepte). Documentele dau ±2 (o deschidere), ±3 "
                             "(continue) și „o treaptă sau 4 mm” (pseudocod); exemplul ideal 2Φ22 + 2Φ16 cere 3 trepte, "
                             "deci implicit 3 – dar numai pentru diametre mari (vezi mai jos).", min=1, max=6)
    mix_diametru_mic: float = _p(16.0, "Diametre mici: Φ mic al rândului sub [mm]", "Rânduri mixte",
                                 "Când diametrul mic al rândului mixt e sub această valoare, diferența maximă e cea de "
                                 "mai jos: 2Φ22 + 2Φ16 e bun, 2Φ20 + 2Φ14 nu.", min=0, max=40)
    mix_trepte_diametre_mici: int = _p(2, "Diferența maximă între diametre mici [trepte]", "Rânduri mixte",
                                       min=1, max=6)
    mix_max_diferenta_mm: float = _p(0.0, "Diferența maximă între diametre [mm] (0 = fără limită)", "Rânduri mixte",
                                     min=0, max=20)
    mix_min_bare_pe_diametru: int = _p(2, "Minim bare din fiecare diametru, pe un rând mixt", "Rânduri mixte",
                                       "Regulă hard: 2Φ20 + 1Φ14 e greșit.", min=1, max=6)
    mix_simetric: bool = _p(True, "Rândul mixt trebuie să fie simetric", "Rânduri mixte",
                            "Diametrul mare la colțuri; nu se acceptă număr impar din ambele diametre.")
    mix_doar_daca_aduce_avantaj: bool = _p(True, "Rând mixt doar dacă aduce un avantaj", "Rânduri mixte",
                                           "Se păstrează doar dacă orice variantă uniformă validă are un diametru maxim mai "
                                           "mare, mai multe bare sau un rând în plus – sau dacă apropie mult raportul de 1.")
    mix_avantaj_raport: float = _p(0.10, "Avantaj minim al raportului MRd/MEd (pentru rândul mixt)", "Rânduri mixte",
                                   "Rândul mixt e acceptat și când abaterea de la 1 a raportului scade cu cel puțin atât, "
                                   "fără mai mult de o bară în plus.", min=0, max=1, pas=0.01)

    # --- geometrie
    acoperire_laterala: float = _p(25.0, "Acoperirea laterală c_lat [mm]", "Geometrie", min=10, max=100)
    spatiu_vibrare: float = _p(50.0, "Spațiul liber minim între bare [mm]", "Geometrie",
                               "Regulă hard: 5 cm pentru vibrare.", min=20, max=150)
    diametru_max_agregat: float = _p(16.0, "Diametrul maxim al agregatului d_g [mm]", "Geometrie", min=4, max=63)
    rezerva_agregat: float = _p(5.0, "Rezerva peste d_g [mm]", "Geometrie",
                                "Spațiul liber ≥ max(spațiul minim, d_g + rezerva, Φ).", min=0, max=30)

    # --- rezistență
    raport_minim: float = _p(1.0, "MRd / MEd minim", "Rezistență", "Regulă hard: MRd ≥ MEd.", min=0.5, max=2, pas=0.01)
    raport_maxim: float = _p(1.5, "MRd / MEd maxim (0 = fără limită)", "Rezistență",
                             "Limită de optimizare. Zonele guvernate de armarea minimă sau de regula de 50 % folosesc "
                             "toleranța constructivă. Reazemele cu călăreți locali pot depăși limita pentru a păstra "
                             "rândul 1 comun.", min=0, max=5, pas=0.05)
    toleranta_constructiva: float = _p(0.35, "Toleranța constructivă (peste aria minimă)", "Rezistență",
                                       "Armare constructivă: o zonă unde nicio armare nu poate respecta raportul maxim "
                                       "(moment mic: decide armarea minimă 3Φ14, ρmin sau regula de 50 %) nu mai ține cont "
                                       "de raport; acceptă variantele cu aria cel mult cu atât peste cea mai mică arie "
                                       "posibilă (0.35 = +35 %).", min=0, max=3, pas=0.05)
    procent_camp: float = _p(0.5, "As câmp > procent × max(As reazeme)", "Rezistență",
                             "Regulă hard (pasul 7.3): în câmp cel puțin 50 % din armătura maximă de pe reazemele "
                             "deschiderii.", min=0, max=1, pas=0.05)
    metoda_Mrd: str = _p("nucleu", "Momentul capabil", "Rezistență",
                         "„nucleu”: ca verificarea programului, z = d − 0.4x cu d la centrul de greutate al rândurilor "
                         "(propunerile trec sigur verificarea). „simplificat”: Σ 0.85·As·fyd·d pe rânduri, ca în pseudocod.",
                         variante=["nucleu", "simplificat"])
    coef_simplificat: float = _p(0.85, "Coeficientul brațului (metoda simplificată)", "Rezistență", min=0.5, max=1,
                                 pas=0.01)

    # --- simetrie
    simetrie_fortata: bool = _p(False, "Simetrie stânga–dreapta forțată", "Simetrie",
                                "Zonele simetrice (reazemele unei grinzi simple; la continue, oglinda față de mijloc) "
                                "primesc MEd = maximul perechii și aceeași armare.")
    toleranta_similaritate: float = _p(0.15, "Zone similare: diferența de moment admisă", "Simetrie",
                                       "Două zone simetrice cu aceeași secțiune și momente care diferă cu cel mult atât "
                                       "(0.15 = 15 %) sunt „similare”: criteriul de simetrie preferă aceeași armare.",
                                       min=0, max=1, pas=0.05)

    # --- grinzi continue
    reazem_comun: str = _p("grinda", "Armare comună pe reazemele interioare", "Grinzi continue",
                           "„grinda” urmează bifa din tabul grinzii. „da” impune continuitatea unde geometria o permite. "
                           "„nu” dimensionează fețele separat.", variante=["grinda", "da", "nu"])
    calareti_locali: bool = _p(True, "Rândul 1 continuu, călăreți locali", "Grinzi continue",
                                "Pe un reazem comun, păstrează rândul 1 identic și dimensionează barele suplimentare "
                                "pe fiecare față. Debifat: aceeași armare completă pe ambele fețe.")
    calareti_salt_maxim_mm: float = _p(4.0, "Salt maxim de diametru pentru călăreți [mm]", "Grinzi continue",
                                      "Cu călăreții locali activi, fiecare diametru suplimentar trebuie să fie cel mult atât "
                                      "de diferit de un diametru din rândul continuu. 0 cere același diametru.",
                                      min=0, max=14)
    reazem_separat_la_latimi_diferite: bool = _p(True, "Reazem separat unde lățimea se schimbă", "Grinzi continue",
                                                 "Unde două deschideri vecine au lățimi diferite, armătura de pe reazem "
                                                 "nu se continuă: fiecare parte primește armarea ei (nu se mai "
                                                 "uniformizează pe reazem). La înălțimi diferite armătura de sus se "
                                                 "continuă (contează secțiunea mai slabă), iar cea de jos e oricum "
                                                 "separată pe deschideri.")
    toleranta_latime: float = _p(1.0, "Toleranța la compararea lățimilor [mm]", "Grinzi continue", min=0, max=100)
    redistribuire_reazem_comun: bool = _p(True, "Redistribuire între fețele unui reazem comun", "Grinzi continue",
                                          "Pe un reazem interior cu armătura comună, fața cu MRd / MEd sub 1 (dar cel "
                                          "puțin pragul de mai jos) cedează deficitul ΔM = MEd − MRd feței vecine, "
                                          "dacă aceasta are surplus: ΣMRd ≥ ΣMEd pe cele două fețe. Ex.: 0.95 și 1.35 "
                                          "→ 1.00 și ≈ 1.30. Apare galben pe schiță și în raport.")
    permite_redistribuire: bool = _p(False, "Se permite redistribuirea momentelor negative între reazeme",
                                     "Grinzi continue",
                                     "Un reazem poate rămâne cu MRd / MEd ≥ pragul de mai jos (ex. 0.9) dacă deficitul lui "
                                     "(MEd − MRd) e preluat de alte reazeme ale aceleiași grinzi care au surplus (MRd − MEd): "
                                     "suma surplusurilor ≥ suma deficitelor. Doar momente negative (reazeme), niciodată "
                                     "în câmp. Verificarea pe deschidere arată deficitul ca avertizare „acoperit prin "
                                     "redistribuire”.")
    redistribuire_reazeme: str = _p("toate", "Reazemele care pot ceda moment", "Grinzi continue",
                                    "„toate”: orice reazem (inclusiv de capăt) poate rămâne sub 1; „interioare”: doar "
                                    "reazemele interioare. Surplusul îl pot prelua toate reazemele grinzii.",
                                    variante=["toate", "interioare"])
    raport_minim_redistribuire: float = _p(0.9, "MRd / MEd minim cu redistribuire", "Grinzi continue",
                                           "Pragul fețelor care cedează moment, pentru ambele redistribuiri (pe reazemul "
                                           "comun și între reazeme).", min=0.5, max=1, pas=0.01)
    max_familii: int = _p(0, "Număr maxim de familii de armare (0 = oricâte)", "Grinzi continue",
                          "Familie = o configurație de armare (ex. 3Φ20 + 2Φ16) folosită în una sau mai multe zone.",
                          min=0, max=50)
    familii_separate_pe_tip: bool = _p(True, "Familiile se numără separat pentru câmp și reazeme", "Grinzi continue")

    # --- redistribuire pe verticală (beam_calculator.redistribuire_verticala)
    redistribuire_verticala: bool = _p(False, "Permite redistribuirea pe verticală", "Redistribuire verticală",
                                       "Pentru grinzile care nu se pot arma: momentul din seism se mută parțial pe "
                                       "aceeași grindă de pe etajele vecine (aliniată pe verticală), cu suma "
                                       "momentelor păstrată. Se folosește la cerere (butonul „Redistribuire "
                                       "verticală…” al grinzii). P 100-1/2013, 5.2.3.3.2 (6)–(7); NP 007/2025, 4.1.6.")
    redistribuire_verticala_etaje: int = _p(2, "Etaje în jos și în sus", "Redistribuire verticală",
                                            "Câte etaje deasupra și dedesubt pot prelua moment. Nu are sens între etaje "
                                            "îndepărtate.", min=1, max=5)
    redistribuire_verticala_limita: float = _p(0.05, "Modificarea maximă a momentului unei grinzi",
                                               "Redistribuire verticală",
                                               "Fracțiune din momentul din calcul (0.05 = 5 %), pentru grinda care cedează "
                                               "și pentru cele care preiau; toate momentele grinzii în aceeași proporție. "
                                               "Se adună cu redistribuirea în plan (fiecare cu limita ei), în limita "
                                               "reducerii combinate. Maxim normativ 0.30.", min=0.0, max=0.30, pas=0.01)
    redistribuire_verticala_limita_cuplare: float = _p(0.20, "Limita la grinzile de cuplare",
                                                       "Redistribuire verticală",
                                                       "Grinzile de cuplare dintre pereți: P 100-1/2013, 5.2.3.3.2 (6) admite "
                                                       "20 % între elementele orizontale. Se aplică minimul dintre această "
                                                       "limită și cea generală, doar grinzilor considerate de cuplare "
                                                       "(criteriul de mai jos).", min=0.0, max=0.30, pas=0.01)
    redistribuire_verticala_cuplare: str = _p("L₀/h ≤ prag, între doi pereți", "Care grinzi sunt de cuplare",
                                              "Redistribuire verticală",
                                              "„L₀/h ≤ prag, între doi pereți”: o deschidere scurtă cu pereți la ambele "
                                              "capete (riglă de cuplare); „niciuna”: structura nu are grinzi de cuplare; "
                                              "„orice grindă pe perete”: acoperitor, orice reazem pe perete.",
                                              variante=["L₀/h ≤ prag, între doi pereți", "niciuna",
                                                        "orice grindă pe perete"])
    redistribuire_verticala_cuplare_L0_h: float = _p(3.0, "Pragul L₀/h al grinzilor de cuplare", "Redistribuire verticală",
                                                     "Lumina / înălțimea; 3 ca la avertizarea de cuplare (pasul 14).",
                                                     min=1.0, max=8.0, pas=0.5)
    redistribuire_verticala_excluse: str = _p("S*", "Etajele excluse (infrastructura)", "Redistribuire verticală",
                                              "Șabloane separate prin virgulă (ex. S*, P): sub secțiunea convențională de "
                                              "încastrare nu se redistribuie.")
    redistribuire_verticala_ordine: str = _p("proporțional", "Cum preiau grinzile vecine", "Redistribuire verticală",
                                             "„proporțional”: fiecare după rezerva ei; „etajele apropiate întâi”: întâi "
                                             "etajele ±1, apoi ±2.",
                                             variante=["proporțional", "etajele apropiate întâi"])
    redistribuire_verticala_armare_pusa_intai: bool = _p(True, "Întâi rezerva armării deja puse",
                                                         "Redistribuire verticală",
                                                         "Grinzile vecine preiau întâi cât le permite armarea pe care o au "
                                                         "(fără schimbări), abia apoi se re-armează.")
    redistribuire_verticala_toleranta_L: float = _p(0.05, "Toleranța lungimilor grinzilor aliniate [m]",
                                                    "Redistribuire verticală", min=0.0, max=0.5, pas=0.01)
    redistribuire_verticala_toleranta_pozitie: float = _p(0.10, "Toleranța poziției în plan a grinzilor aliniate [m]",
                                                          "Redistribuire verticală",
                                                          "Grinzile aliniate au aceeași etichetă ETABS și capetele în "
                                                          "aceleași puncte în plan (coordonatele salvate la import), "
                                                          "cu această toleranță.", min=0.0, max=1.0, pas=0.01)
    redistribuire_verticala_rearmare: bool = _p(True, "Re-armează automat grinzile atinse", "Redistribuire verticală",
                                                "La aplicare, propunerea rulează din nou pe grinda țintă și pe cele care "
                                                "preiau moment.")
    redistribuire_verticala_cascada: bool = _p(True, "Cascadă: vecinii deficitari cedează și ei", "Redistribuire verticală",
                                               "Când aceeași grindă nu se poate arma nici pe etajele vecine (ex. E2, E4, "
                                               "E5), cedează și ele, iar fereastra se lărgește etaj cu etaj până când "
                                               "etajele cu rezervă (ex. E6, E7, E1) acoperă suma deficitelor. Fiecare "
                                               "etaj transmite cel mult „Etaje în jos și în sus” niveluri.")
    redistribuire_verticala_cascada_max: int = _p(6, "Cascadă: fereastra maximă [etaje față de țintă]",
                                                  "Redistribuire verticală", min=1, max=15)

    # --- redistribuire în plan (beam_calculator.redistribuire_plan)
    redistribuire_plan: bool = _p(False, "Permite redistribuirea în plan", "Redistribuire în plan",
                                  "Pentru grinzile care nu se pot arma: momentul din seism se mută parțial pe grinzile "
                                  "paralele de pe același etaj (aceeași direcție, deci aceeași direcție seismică), cu "
                                  "suma momentelor păstrată (forța tăietoare de etaj pe direcție). P 100-1/2013, "
                                  "5.2.3.3.2 (6)–(7).")
    redistribuire_plan_limita: float = _p(0.05, "Modificarea maximă a momentului unei grinzi", "Redistribuire în plan",
                                          "Fracțiune din momentul din calcul (0.05 = 5 %), pentru grinda care cedează și "
                                          "pentru cele care preiau.", min=0.0, max=0.30, pas=0.01)
    redistribuire_plan_unghi: float = _p(5.0, "Toleranța de paralelism [°]", "Redistribuire în plan",
                                         min=0.0, max=20.0, pas=0.5)
    redistribuire_plan_rearmare: bool = _p(True, "Re-armează automat grinzile atinse", "Redistribuire în plan")
    redistribuire_reducere_maxima: float = _p(0.20, "Reducerea combinată maximă a unui moment de reazem",
                                              "Redistribuire în plan",
                                              "Toate redistribuirile pe aceeași secțiune (verticală, în plan, reazem → "
                                              "câmp) reduc momentul de reazem cel mult cu atât: k_vertical·k_plan·(1 − δ) "
                                              "≥ 1 − limita. 0.20 = valoarea P 100-1/2013, 5.2.3.3.2 (6) pentru "
                                              "elementele orizontale.", min=0.0, max=0.30, pas=0.01)

    # --- redistribuire reazem → câmp (beam_calculator.redistribuire_camp)
    redistribuire_camp: bool = _p(False, "Permite redistribuirea din reazeme în câmp", "Redistribuire în câmp",
                                  "Momentele negative de pe reazeme se reduc cu δ, iar câmpul preia diferența "
                                  "(diagrama coboară pe reazeme și crește în câmp; echilibrul deschiderii se păstrează). "
                                  "Folosește rezerva câmpului, de regulă mare din cauza regulii As,jos ≥ 50 % As,sus. "
                                  "La o grindă insuficientă propunerea caută δ minim (≤ limita). SR EN 1992-1-1, 5.5.")
    redistribuire_camp_limita: float = _p(0.10, "Reducerea maximă a momentului pe reazem", "Redistribuire în câmp",
                                          "Fracțiune din momentul negativ (0.10 = 10 %). Se verifică și ductilitatea: "
                                          "1 − δ ≥ 0.44 + 1.25·xu/d și ≥ 0.70 (SR EN 1992-1-1, 5.5 (4)).",
                                          min=0.0, max=0.20, pas=0.01)
    redistribuire_camp_din_start: bool = _p(False, "Aplică redistribuirea din start", "Redistribuire în câmp",
                                            "Toate reazemele pornesc cu momentul negativ redus cu procentul de mai jos, "
                                            "iar optimizarea pornește direct de aici (nu doar la grinzile insuficiente).")
    redistribuire_camp_procent_start: float = _p(0.05, "Reducerea din start", "Redistribuire în câmp",
                                                 min=0.0, max=0.20, pas=0.01)
    redistribuire_camp_suprarezistenta: float = _p(1.10, "Suprarezistența minimă în câmp", "Redistribuire în câmp",
                                                   "Când se redistribuie, câmpul se dimensionează la cel puțin acest "
                                                   "multiplu al momentului din câmp (1.10 = aport de 10 %), dar nu sub "
                                                   "momentul crescut din echilibru: M_câmp + (δ_I·|M_I| + δ_J·|M_J|)/2.",
                                                   min=1.0, max=1.5, pas=0.01)
    redistribuire_camp_pas: float = _p(0.01, "Pasul lui δ", "Redistribuire în câmp", min=0.005, max=0.05, pas=0.005)

    # --- bare înclinate
    inclinate_diametre: list = _p([12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 25.0], "Diametrele barelor înclinate [mm]",
                                  "Bare înclinate", "Barele înclinate (±45°) se propun cu etrierii, unde pasul 10 le cere "
                                  "(ζ < −0.5 și forța tăietoare mare): aria A_si,nec pe fiecare direcție.",
                                  tip="lista_numere")
    inclinate_max_bare: int = _p(6, "Număr maxim de bare înclinate pe direcție", "Bare înclinate", min=1, max=12)
    inclinate_min_bare: int = _p(2, "Număr minim de bare înclinate pe direcție", "Bare înclinate",
                                 "2 = simetric pe lățimea grinzii.", min=1, max=12)

    # --- etrieri
    propune_etrieri: bool = _p(True, "Propune și etrierii", "Etrieri",
                               "După armarea longitudinală: diametrul, pasul și ramurile, pe fiecare deschidere. MRd mai "
                               "mare înseamnă forță tăietoare de calcul mai mare, deci armarea longitudinală cu raport "
                               "mic ajută etrierii. Dacă soluția recomandată nu are etrieri posibili, se alege prima "
                               "alternativă care are.")
    etrieri_diametre: list = _p([8.0, 10.0, 12.0], "Diametrele etrierilor [mm]", "Etrieri",
                                "Implicit Φ8, Φ10 și Φ12.", tip="lista_numere")
    etrieri_seturi_max: int = _p(2, "Număr maxim de seturi suprapuse", "Etrieri",
                                 "Fiecare set are două ramuri.", min=1, max=6)
    etrieri_ordine: str = _p("seturi", "Prioritate la alegerea etrierilor", "Etrieri",
                             "„seturi”: mai puține seturi întâi. „diametru”: diametrul maxim mai mic întâi.",
                             variante=["seturi", "diametru"])
    etrieri_pasuri_reazem: list = _p([100.0, 150.0, 200.0], "Opțiuni de pas la reazem [mm]", "Etrieri",
                                     "Fiecare opțiune corespunde poziției din lista pentru câmp.", tip="lista_ordonata")
    etrieri_pasuri_camp: list = _p([150.0, 200.0, 200.0], "Opțiuni de pas în câmp [mm]", "Etrieri",
                                   "Pasul propus în câmp se verifică separat.", tip="lista_ordonata")
    etrieri_permite_rezerva: bool = _p(True, "Permite pași de rezervă", "Etrieri",
                                        "Dacă nicio pereche preferată nu trece, încearcă pași egali și mai deși.")
    etrieri_pas_treapta: float = _p(25.0, "Treapta pasului de rezervă [mm]", "Etrieri", min=5, max=100)
    etrieri_pas_minim: float = _p(75.0, "Pas minim dacă opțiunile nu ajung [mm]", "Etrieri", min=40, max=300)
    etrieri_pas_max_DCH: float = _p(150.0, "Pas maxim în zona critică, DCH [mm]", "Etrieri",
                                    "s ≤ min(h/4, această valoare, k·Φl,min). Valorile implicite (DCH: 150 mm, 7Φl; "
                                    "DCM: 200 mm, 8Φl) sunt de verificat cu P100-1, §5.3.4.1.2.", min=50, max=400)
    etrieri_k_dbL_DCH: float = _p(7.0, "k pentru k·Φl,min, DCH", "Etrieri", min=1, max=30)
    etrieri_pas_max_DCM: float = _p(200.0, "Pas maxim în zona critică, DCM [mm]", "Etrieri", min=50, max=400)
    etrieri_k_dbL_DCM: float = _p(8.0, "k pentru k·Φl,min, DCM", "Etrieri", min=1, max=30)
    etrieri_pas_max_DCL: float = _p(300.0, "Pas maxim, DCL [mm]", "Etrieri", "s ≤ min(0.75·d, această valoare).",
                                    min=50, max=600)
    etrieri_raport_dbL: float = _p(0.25, "Φ etrier ≥ raport × Φl,max", "Etrieri", min=0, max=1, pas=0.05)
    etrieri_ramuri_max_bare: bool = _p(True, "Ramuri ≤ barele din rândul 1", "Etrieri",
                                       "Fiecare ramură prinde o bară longitudinală (sus și jos).")
    etrieri_uniformi: bool = _p(False, "Aceiași etrieri pe toată grinda", "Etrieri",
                                "Perechea cea mai „grea” și pasul cel mai mic, pe toate deschiderile.")

    # --- căutare
    variante_per_zona: int = _p(15, "Variante păstrate pe zonă", "Căutare",
                                "Cele mai bune variante locale ale fiecărei zone care intră în căutarea globală.",
                                min=3, max=200)
    latime_cautare: int = _p(400, "Lățimea căutării globale (beam search)", "Căutare",
                             "Câte soluții parțiale se păstrează la fiecare pas. Mai mare = mai exact, mai lent. La o grindă "
                             "simplă valoarea implicită face căutarea exhaustivă.", min=10, max=20000)
    alternative: int = _p(5, "Alternative afișate", "Căutare", min=0, max=50)
    oprire_la_primul_profil: bool = _p(False, "Oprire la primul profil cu soluții", "Căutare",
                                       "Debifat (implicit): se compară soluțiile tuturor profilelor obișnuite (la egalitate "
                                       "câștigă profilul mai strict), ca 3Φ22 să poată bate 5Φ18. Bifat: ca în documente, "
                                       "primul profil care dă soluții oprește căutarea. Profilele de rezervă se încearcă "
                                       "oricum doar dacă cele obișnuite nu dau nimic.")
    familii_pool: bool = _p(True, "Variantele unei zone se completează cu configurațiile zonelor de același tip",
                            "Căutare", "Ajută la refolosirea acelorași familii de armare pe grinzile continue.")

    # --- criterii
    prag_bare_pe_zona: bool = _p(True, "Pragul de bare al criteriului „diametrul maxim” e pe zonă", "Criterii",
                                 "Diferența de bare admisă se înmulțește cu numărul de zone comparate (o soluție are "
                                 "3 zone la o grindă simplă, 2n + 1 la una continuă). Debifat: pragul e pe total.")

    # --- profile și ordinea criteriilor (editate separat)
    profile: list = field(default_factory=lambda: deepcopy(PROFILE_IMPLICITE))
    criterii_simpla: list = field(default_factory=lambda: deepcopy(CRITERII_SIMPLA))
    criterii_continua: list = field(default_factory=lambda: deepcopy(CRITERII_CONTINUA))

    # ------------------------------------------------------------ utilitare

    def bare_rand1_maxim(self, b: float) -> int | None:
        for b_max, n in sorted(self.bare_rand1_dupa_latime, key=lambda x: float(x[0])):
            if b <= float(b_max):
                return int(n)
        return None

    def spatiu_liber(self, diametru: float) -> float:
        return max(self.spatiu_vibrare, self.diametru_max_agregat + self.rezerva_agregat, diametru)

    def diametre_profil(self, profil: Profil) -> list[float]:
        return sorted(d for d in {float(x) for x in self.diametre}
                      if self.diametru_minim - 1e-9 <= d <= float(profil.max_diametru) + 1e-9)

    def trepte(self, d1: float, d2: float) -> int:
        lista = sorted({float(x) for x in self.diametre})
        return abs(lista.index(float(d1)) - lista.index(float(d2)))

    # ------------------------------------------------------------ JSON

    def ca_dict(self) -> dict:
        return asdict(self)

    def valideaza_pasi_etrieri(self) -> None:
        s, c = self.etrieri_pasuri_reazem, self.etrieri_pasuri_camp
        if not s or len(s) != len(c) or any(not 0 < a <= b < math.inf for a, b in zip(s, c)):
            raise ValueError("Listele de pași trebuie să aibă același număr de valori pozitive, cu pasul în câmp ≥ reazem.")

    @classmethod
    def din_dict(cls, d: dict | None) -> "Reguli":  # noqa: C901
        """Valorile cunoscute peste cele implicite (un fișier mai vechi poate să nu le aibă pe toate)."""
        r = cls()
        if not d:
            return r
        if not isinstance(d, dict):
            raise ValueError("regulile trebuie să fie un obiect JSON")
        for f in fields(cls):
            if f.name not in d:
                continue
            brut = "seturi" if f.name == "etrieri_ordine" and d[f.name] == "ramuri" else d[f.name]
            if f.name == "reazem_comun" and brut == "rand1":
                brut = "da"
            v = _verifica_tip(f, getattr(r, f.name), brut)
            if f.name == "profile":
                nume = {x.name for x in fields(Profil)}
                v = [Profil(**{k: w for k, w in p.items() if k in nume}) for p in v]
                if [p.nume for p in v] == _PROFILE_FARA_28:
                    v.append(deepcopy(PROFILE_IMPLICITE[4]))
            elif f.name.startswith("criterii_"):
                v = [Criteriu(**{k: w for k, w in c.items() if k in ("cheie", "activ", "prag", "trepte")}) for c in v]
                v = _completeaza_criterii(f.name, v)
            setattr(r, f.name, v)
        r.valideaza_pasi_etrieri()
        return r

    def salveaza(self, cale: str | Path) -> None:
        Path(cale).write_text(json.dumps({"format": "beam_calculator.reguli_armare", "versiune": 1, **self.ca_dict()},
                                         ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def incarca(cls, cale: str | Path) -> "Reguli":
        d = json.loads(Path(cale).read_text(encoding="utf-8"))
        if d.get("format") not in (None, "beam_calculator.reguli_armare"):
            raise ValueError("Fișierul nu conține reguli de armare.")
        return cls.din_dict(d)


def _verifica_tip(f, implicit, v):
    """Valoarea din fișier, de același tip cu cea implicită și în limitele câmpului; altfel ValueError
    (o valoare greșită ar strica motorul abia la propunere, departe de cauză)."""
    m = f.metadata or {}
    if isinstance(implicit, bool):
        if not isinstance(v, bool):
            raise ValueError(f"{f.name}: aștept true / false, nu {v!r}")
        return v
    if isinstance(implicit, (int, float)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"{f.name}: aștept un număr, nu {v!r}")
        if isinstance(implicit, int) and float(v) != int(v):
            raise ValueError(f"{f.name}: aștept un număr întreg, nu {v!r}")
        if ("min" in m and v < m["min"]) or ("max" in m and v > m["max"]):
            raise ValueError(f"{f.name} = {v} în afara limitelor [{m.get('min', '–')}, {m.get('max', '–')}]")
        return type(implicit)(v)
    if isinstance(implicit, str):
        if not isinstance(v, str):
            raise ValueError(f"{f.name}: aștept un text, nu {v!r}")
        if m.get("variante") and v not in m["variante"]:
            raise ValueError(f"{f.name} = {v!r}; variante: {', '.join(m['variante'])}")
        return v
    if isinstance(implicit, list):
        if not isinstance(v, list) or (f.name in ("profile",) or f.name.startswith("criterii_")) and                 not all(isinstance(x, dict) for x in v):
            raise ValueError(f"{f.name}: aștept o listă")
        if m.get("tip") in ("lista_numere", "lista_ordonata") and (
            not v or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 < x < float("inf") for x in v)
        ):
            raise ValueError(f"{f.name}: introdu cel puțin un număr pozitiv și finit.")
    return v


def campuri_editabile() -> list:
    """Câmpurile simple (fără profile / criterii), cu metadatele lor, în ordinea declarării."""
    return [f for f in fields(Reguli) if f.metadata]


def _completeaza_criterii(nume: str, lista: list) -> list:
    """O listă salvată cu ordinea implicită veche devine cea nouă; criteriile noi lipsă se adaugă la sfârșit."""
    implicita = CRITERII_CONTINUA if nume == "criterii_continua" else CRITERII_SIMPLA
    if nume == "criterii_continua" and [(c.cheie, bool(c.activ)) for c in lista] == _CRITERII_CONTINUA_V1:
        return deepcopy(CRITERII_CONTINUA)
    chei = {c.cheie for c in lista}
    return lista + [deepcopy(c) for c in implicita if c.cheie not in chei]
