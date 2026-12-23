# Motorul de propunere a armării (faza 3)

Generează armarea longitudinală (câmp, reazeme) a unei grinzi simple sau continue, după regulile din
[`reguli_armare/reguli_grinzi_o_deschidere.txt`](reguli_armare/reguli_grinzi_o_deschidere.txt) și
[`reguli_armare/reguli_grinzi_continue.txt`](reguli_armare/reguli_grinzi_continue.txt). **Toate regulile sunt
parametri** (`beam_calculator/propunere/reguli.py`): utilizatorul le schimbă din *Setări → Reguli de armare…*,
le salvează în proiect, ca implicite sau într-un fișier JSON.

Interfața: butonul **Propune armarea…** din tabul grinzii (sau *Grindă → Propune armarea…*, Ctrl+R) arată
soluția pe zone, alternativele, profilele încercate și verificarea fiecărei deschideri; **Aplică armarea** o scrie
în formulare (împreună cu etrierii propuși) și recalculează grinda.

## Module

| Modul | Rol |
|---|---|
| `reguli.py` | `Reguli` (toți parametrii, cu etichetă / grup / ajutor / limite pentru editor), `Profil`, `Criteriu`; JSON, verificat la citire (tipul și limitele fiecărui câmp: o valoare greșită dă eroare clară, nu o cădere a motorului) |
| `candidati.py` | configurațiile admise de un profil pentru o lățime: rânduri uniforme și mixte, spațiul liber dintre bare |
| `zone.py` | `Sectiune`, `Parte`, `Zona`, `Entitate`; `evalueaza(entitate, configurație)` → `Varianta` (As, MEd, MRd) |
| `criterii.py` | metricile unei soluții și comparatorul lexicografic (aceleași funcții pentru o zonă și pentru grindă) |
| `model.py` | `construieste_model(grinda, reguli) → Model`: zonele, vecinătățile, simetriile, reazemele cu rând 1 comun; bilanțul redistribuirii |
| `metrici_stare.py` | metricile unei soluții parțiale, adunate incremental (`Extindere`) sau de la zero (`metrici_complete`); dau aceleași valori |
| `cautare.py` | `Cautare(model, reguli, profil, memorie).cauta()`: variantele valide și beam search; `Memorie` = ce se refolosește între profile |
| `motor.py` | `propune(grinda, reguli) → Propunere`, `aplica(grinda, solutie)`, `verifica(grinda, solutie)` |
| `paralel.py` | `propune_multe(grinzi, reguli, procese, progres)`: mai multe grinzi deodată, pe procese |
| `etrieri.py` | etrierii propuși pe deschideri (Φ, pas, ramuri), după armarea longitudinală |

Configurațiile folosesc modelul general din `beam_calculator/armare.py`: rânduri de la margine spre interior,
fiecare rând cu una sau două grupe (prima la colțuri). Exemple: `3Ø20`, `2Ø22 + 2Ø16` (un rând mixt),
`3Ø20 / 2Ø16` (două rânduri). Formularul deschiderii are câmpul „sau pe rânduri” pentru astfel de armări.

## Algoritmul

1. **Modelul grinzii.** Pentru *n* deschideri: *n* câmpuri, 2 reazeme exterioare și *n − 1* reazeme interioare.
   Un reazem interior **comun** păstrează implicit același rând 1 pe ambele fețe. Fiecare față se verifică separat
   și primește călăreții de care are nevoie. Cu `calareti_locali=false`, reazemul comun are o singură armare
   verificată pe ambele secțiuni, cu MEd maxim și MRd minim. Un reazem **separat** are două zone independente.
   Schimbarea de **lățime** separă implicit cele două zone, iar schimbarea de **înălțime** permite continuitatea armării
   superioare. Armătura de jos se dimensionează pe fiecare deschidere. Secțiunile și momentele vin din nucleu
   (`momente_de_calcul`, acoperirile ≥ 20 mm, Øw max, e, ρmin după DC). La **simetrie forțată**, zonele în oglindă
   (reazemele grinzii simple; la grinzile continue, față de mijloc) devin o singură entitate.
2. **Profilele**, în ordine. Pentru fiecare entitate: toate configurațiile profilului, filtrate de regulile hard
   (MRd/MEd ≥ 1, ρmin, MRd/MEd ≤ 1.5 cu toleranța constructivă, rândul mixt doar dacă aduce avantaj), ordonate cu
   comparatorul local; intră în căutare primele *K* (plus configurațiile celorlalte zone de același tip, ca să se
   poată refolosi aceleași familii). Pentru fețele cu călăreți locali, continuitatea rândului 1 are prioritate față de
   raportul maxim. În câmp variantele depind de armarea aleasă pe reazeme (regula de 50 %).
3. **Căutarea globală** (beam search): reazemele de la stânga la dreapta, fiecare câmp imediat după reazemele lui;
   la fiecare pas se păstrează cele mai bune *W* soluții parțiale după comparatorul global. La o grindă simplă
   căutarea e exhaustivă. La final: verificarea redistribuirii, sortarea, alternativele.
4. **Comparația profilelor** (implicit): soluțiile tuturor profilelor obișnuite se compară între ele (la egalitate
   câștigă profilul mai strict), ca 3Φ22 să poată bate 5Φ18. Profilele marcate **rezervă** (3: Φ25, apoi 4:
   Φ28 – diametrul maxim, încercările extreme) se încearcă în ordine doar dacă cele obișnuite nu dau nimic; un
   proiect salvat cu cele 4 profile implicite vechi primește automat profilul Φ28. **Niciodată 3 rânduri** (`randuri_maxim` = 2, peste profile) și
   rândul 2 nu are mai multe bare decât rândul 1 (`rand_superior_max_bare_rand1`). Opțional, ca în documente: oprire la primul profil cu soluții.
   Fără soluții: „insuficient”, cu motivul pe fiecare profil (ex. „MEd = 520 kNm > cel mai mare MRd posibil = 475 kNm”).
5. **Etrierii** (`etrieri.py`), pe fiecare soluție: vezi mai jos. Dacă soluția cea mai bună nu are etrieri posibili,
   se alege prima alternativă care are.
6. **Verificarea** soluției cu nucleul de calcul (`calculeaza`) pe fiecare deschidere, cu etrierii propuși.

Etrierii propuși pot schimba Φw, deci d: zonele se dimensionează cu Φw cel mai mare posibil (MRd, lățimea) și se
verifică la ρmin cu Φw cel mai mic (acoperitor în ambele sensuri).

### Etrierii

Pentru fiecare deschidere, cu armarea longitudinală propusă, motorul alege etrierii în ordinea cerută de proiectant
(07–08.12.2026). **Un set are mereu două ramuri**; un set suplimentar adaugă încă două. **Pașii folosiți sunt doar
cei permiși, implicit 100, 150 și 200 mm** (fără 75, 125 …), la reazem și în câmp.

1. Primul set: Φ8 la toți pașii permiși ≤ pasul maxim, de la cel mai rar; apoi Φ10; apoi Φ12. Exemplu la DCH cu
   s_max = 150: 8/150, 8/100, 10/150, 10/100, 12/150, 12/100. Cu s_max = h/4 = 137 mm rămâne doar 100.
2. Când nici Φ12/100 nu ajunge, se adaugă al doilea set, iar de la Φ8, cu pasul primului set: 12/100 + 8/100,
   12/100 + 10/100, 12/100 + 12/100. La fel pentru un al treilea set, dacă `etrieri_seturi_max` îl permite și
   rândul 1 are cel puțin 2 bare pentru fiecare ramură.
3. Dacă pasul maxim e sub 100 mm (ex. 7·Φ14 = 98 mm), se folosește tot 100 mm (decizia proiectantului: mai bine
   Φ10/100 + Φ10/100 decât Φ10/75). Propunerea scrie explicit „ATENȚIE: pasul 100 mm depășește pasul maxim din
   zona critică”; un Φl,min mai mare (Φ16 la DCH: 7·16 = 112 mm) face pasul admis.
4. În câmp: cel mai rar pas permis ≤ `etrieri_camp_factor` × reazem (implicit 2: cel puțin jumătate din Asw/s de
   la capete, DCH) și ≤ 0.75·d; dacă forța din câmp nu e preluată, următorul pas permis, până la pasul de la reazem.
   Astfel 8/100 la capete → 8/200 în câmp; 12/100 × 2 seturi → 12/200 × 2; 8/150 → 8/200.

Prima configurație care acoperă forța de calcul la ambele capete și în câmp e cea propusă. Proiectele vechi cu
seturi de 4 ramuri se citesc ca două seturi de câte două ramuri, cu același pas.

| DC | Pas maxim (implicit, de verificat cu P100-1 §5.3.4.1.2) |
|---|---|
| DCH | min(h/4, 150 mm, 7·Φl,min) |
| DCM | min(h/4, 200 mm, 8·Φl,min) |
| DCL | min(0.75·d, 300 mm) |

Numărul de seturi, diametrele, pașii permiși (`etrieri_pasi`, implicit 100, 150, 200), factorul pentru câmp și
uniformizarea se configurează în grupul „Etrieri” (în interfață și cu `reguli seteaza` în CLI). Forța tăietoare din capacitate folosește lumina $L_0$. Zonele de reazem încep la fețele reazemelor,
pe $1.5h$ la DCH și $h$ la DCM. La DCL, $h$ este lungimea folosită de aplicație pentru împărțirea pe zone.
În câmp se folosește o estimare acoperitoare din stațiile lui V_G și contribuția din capacitate. Când lipsesc
stațiile și utilizatorul definește un pas de câmp, se folosește maximumul integral de la capete.

**Barele înclinate.** La capătul unde pasul 10 le cere (ζ < −0.5 și forța tăietoare mare), etrierii preiau jumătate
din forța acelui capăt, iar barele înclinate (±45°) restul. Se propun cele
mai puține bare pe direcție între `inclinate_min_bare` (2, simetric pe lățime) și `inclinate_max_bare` (6), apoi
cel mai mic diametru din `inclinate_diametre` (Φ12 … Φ25) cu n·πΦ²/4 ≥ A_si,nec. Dacă nici 6Φ25 nu ajung,
etrierii deschiderii sunt marcați „nu ajung”, cu deficitul raportat. Barele înclinate se scriu în deschidere
(`intrari["inclinate"]`), apar pe schiță și se verifică în calcul (pasul 13: A_si ≥ A_si,nec).

### Redistribuirea

Doar momente negative (reazeme), niciodată în câmp. Un reazem poate rămâne cu MRd/MEd ≥ 0.9 dacă deficitul lui
(MEd − MRd) e preluat de alte reazeme ale aceleiași grinzi care au surplus: Σ surplusuri ≥ Σ deficite. Implicit orice
reazem poate ceda (`redistribuire_reazeme` = „toate”; sau doar cele interioare); oricare reazem poate prelua.
Bilanțul se verifică în căutare imediat după ultimul reazem, deci soluțiile fără acoperire nu ocupă locurile din
beam search. Propunerea arată cine cedează și cine preia; verificarea pe deschidere arată deficitul ca avertizare
„acoperit prin redistribuire”.

**Pe reazemul cu armarea complet comună**, regula `redistribuire_reazem_comun` permite feței cu
MRd/MEd < 1 (dar ≥ `raport_minim_redistribuire`) să cedeze deficitul
ΔM = MEd,c − MRd,c feței vecine, dacă aceasta are surplus: ΔM ≤ MRd,p − MEd,p. Fața care cedează ajunge la 1.00,
cea care preia rămâne cu (MRd,p − ΔM)/MEd,p – suprarezistența finală. Exemplu (momente egale): 0.95 și 1.35 → 1.00
și 1.30. În căutare, zona reazemului comun cu o față slabă are raportul ΣMRd/ΣMEd (sau raportul feței slabe, dacă e
sub prag), pe fiecare zonă în parte (cu simetria forțată, reazemele-oglindă nu se adună). Aceeași regulă o aplică
calculul din tabul grinzii, CLI-ul (`calcul`, `raport`) și raportul; pe schiță și în raport apare cu galben,
„0.95 → 1.00 ⇄” / „1.35 → 1.30 ⇄”, cu o săgeată de la fața care preia la cea care cedează și ΔM deasupra.

**Între reazeme oarecare ale grinzii, ales** (săgeata trasă în „Schiță interactivă”; `intrari["redistribuire_reazeme"]`
= [{"fata": "st" / "dr", "spre": [deschiderea, fața]}] pe deschiderea care cedează): aceeași regulă (prag
`raport_minim_redistribuire`, surplusul feței care preia, din care se scade ce a preluat deja), indiferent de opțiunea
reazemului comun; o față cedează spre un singur reazem. Fără deficit, săgeata rămâne dar nu transferă nimic.

### Criteriile grinzilor continue (ordinea implicită, decizie 04.12.2026)

Întâi **aceeași armare de bază (rândul 1)** pe toată grinda (`familii_rand1`, apoi `tranzitii_rand1` – schimbările
consecutive doar ale rândului 1), iar bara suplimentară (rândul 2) **doar pe reazemul care o cere**. Urmează
rândurile, diametrul maxim, numărul de bare, rândurile mixte, diametrele distincte, barele din rândurile 2 / 3,
abia apoi `familii` și `tranzitii` (configurațiile complete), simetria, raportul și aria. Cu „familii” pe primul
loc, un reazem puțin solicitat primea armarea completă a vecinului (ex. 5Φ25 / 2Φ25 la MRd/MEd = 1.47), iar
regula de 50 % urca și câmpul. Familiile comune lasă oricum suprarezistențe (ex. câmpuri cu MRd/MEd ≈ 2): sunt
acoperitoare și sunt vizibile în tabelul propunerii. O listă de criterii salvată cu ordinea implicită veche se
înlocuiește automat cu cea nouă; criteriile noi lipsă se adaugă la sfârșit.

### Redistribuirea pe verticală (modulul `redistribuire_verticala.py`)

Pentru cazurile extreme: grinda nu se poate arma (propunerea dă „insuficient”) și nici redistribuirea pe reazeme
nu ajunge. Este o **opțiune a regulilor, implicit dezactivată** (`redistribuire_verticala`); se folosește la cerere:
butonul **Redistribuire verticală…** din tabul grinzii (sau meniul Grindă, sau butonul din dialogul propunerii
când secțiunea e insuficientă). Dacă opțiunea e oprită, butonul întreabă dacă o activează pentru proiect.

**Baza normativă.** P 100-1/2013 (în vigoare), 5.2.3.3.3 (6): la structurile cu pereți, eforturile din seism
se pot redistribui între elementele verticale în limita a 30 % și între elementele orizontale (grinzile de cuplare)
în limita a 20 %; suma eforturilor nu scade sub cea din calcul. NP 007-2025, 4.1.6 (cadre; în vigoare din 31.12.2025,
cu excepțiile din Ordinul 880/2025, art. 2, pentru proiectele începute înainte): între grinzile din aceeași elevație aliniate pe verticală, cel mult 30 %, toate momentele
grinzii în aceeași proporție, echilibrul și momentul de răsturnare păstrate, doar DCH / DCM, doar partea din seism,
doar deasupra secțiunii convenționale de încastrare, cu rigiditățile fisurate în model. **Fizic**: în mecanismul de
grindă forța laterală capabilă depinde de suma momentelor capabile ale grinzilor, nu de repartiția lor pe etaje;
suma forțelor tăietoare din grinzi (deci forța axială din stâlpi / pereți) se păstrează dacă suma momentelor de capăt
se păstrează. Stâlpii și pereții de la nodurile modificate se dimensionează cu MRd-urile efective ale grinzilor.

Algoritmul, pe fiecare deschidere și sens seismic (sensul „J” = moment negativ la J și pozitiv la I; „I” invers):

1. grinzile aliniate = același titlu (aceleași etichete ETABS), aceleași deschideri (număr, lungimi ± toleranța),
   pe cel mult N etaje în jos și în sus; ordinea etajelor e cea din ETABS (`Proiect.etaje`, salvată la import),
   altfel dedusă din nume (P = 0, E3 = 3, S1 = −1); etajele excluse (infrastructura) nu participă;
2. S = |M_I| + |M_J| al sensului (componenta gravitațională se anulează în sumă: S măsoară partea din seism);
3. ținta coboară exact la capacitatea maximă: k = MRd,max / MEd (cea mai mare armare din profile care încape și
   respectă ρmin), rotunjit în jos; dacă reducerea depășește limita, nu se poate;
4. donatorii (grinzile cu rezervă) preiau ΔS = (1 − k)·S, fiecare cu k ≤ 1 + limita: întâi cu armarea pusă (fără
   schimbări), apoi până la MRd,max (se re-armează); proporțional cu rezerva sau întâi etajele cele mai apropiate
   de o grindă care cedează; Σ (k − 1)·S = 0;
   - **cascada** (implicit activă): dacă aceeași grindă e deficitară și pe etajele vecine (ex. E2, E4, E5), cedează
     și ele până la MRd,max propriu, iar fereastra se lărgește etaj cu etaj (±N, ±N+1, … până la `cascada_max`)
     până când rezerva etajelor cu capacitate (ex. E6, E7, E1) acoperă suma deficitelor – „E5 dă la E6 sau E7”.
     Echilibrul se păstrează pe toată fereastra; pe lanț fiecare etaj transmite cel mult N niveluri, deci un gol
     mai mare de N etaje (grinda lipsește din proiect) oprește lanțul. Un vecin deficitar peste limită nu cedează
     (deficitul lui se raportează), dar fereastra trece de el;
5. „Aplică” scrie transferurile în `intrari["redistribuire_verticala"]` ale grinzilor implicate, le re-armează
   (propunerea, opțional) și le recalculează; calculul aplică factorii (mesaj la rezultate, notă în raport la pasul
   1). „Anulează transferurile” le șterge – și dintr-o grindă care a cedat în cascada altei ținte (se anulează
   toată cascada). O analiză nouă a aceleiași ținte le înlocuiește pe cele vechi;
6. schița: **elevația** (tabul „Elevație” al dialogului, raportul grinzii, `vertical --schita`, `diagrama`) – un
   rând pe etaj, factorul pe fiecare deschidere și sens și momentul cedat / preluat (roșu / verde).

Parametrii (Setări → Reguli de armare → **Redistribuire verticală**):

| Regulă | Implicit | Ce face |
|---|---|---|
| `redistribuire_verticala` | nu | activează analiza (butonul întreabă dacă e oprită) |
| `redistribuire_verticala_etaje` | 2 | câte etaje în jos și în sus (1–5) |
| `redistribuire_verticala_limita` | 0.05 | modificarea maximă a momentului unei grinzi, față de factorul din plan (cel mult 0.30) |
| `redistribuire_verticala_toleranta_pozitie` | 0.10 m | capetele grinzilor aliniate în plan |
| `redistribuire_verticala_limita_cuplare` | 0.20 | limita grinzilor de cuplare (P 100-1/2013: 20 %) |
| `redistribuire_verticala_cuplare` | L₀/h ≤ prag, între doi pereți | care grinzi sunt de cuplare: o deschidere scurtă cu pereți la ambele capete; „niciuna”; „orice grindă pe perete” (acoperitor) |
| `redistribuire_verticala_cuplare_L0_h` | 3.0 | pragul L₀/h (ca la avertizarea de cuplare, pasul 14) |
| `redistribuire_verticala_excluse` | „S*” | etajele excluse (șabloane, ex. „S*, P”) |
| `redistribuire_verticala_ordine` | proporțional | sau „etajele apropiate întâi” |
| `redistribuire_verticala_armare_pusa_intai` | da | întâi rezerva armării existente, apoi re-armare |
| `redistribuire_verticala_toleranta_L` | 0.05 m | toleranța lungimilor grinzilor aliniate |
| `redistribuire_verticala_rearmare` | da | la aplicare, propunerea rulează din nou pe grinzile atinse |
| `redistribuire_verticala_cascada` | da | vecinii deficitari cedează și ei, fereastra se lărgește |
| `redistribuire_verticala_cascada_max` | 6 | fereastra maximă a cascadei, în etaje față de țintă |

CLI: `vertical P.grinzi B37@E3 [--aplica | --anuleaza] [--etaje N] [--limita 0.2] [--permite] [--fara-cascada]
[--cascada-max 8] [--schita elevatie.svg]` (docs/cli.md).
Exemplu real (B37, E1–E5, 400 × 650, MRd,max = 811 kNm cu 5Φ25 / 3Φ25): toate etajele au MEd = 803 … 948 kNm pe
sensul „J”, rezerva totală e 16 kNm față de un deficit de 194 kNm la E3 – redistribuirea nu ajunge, iar
programul raportează deficitul rămas, fără să schimbe grinda.

### Redistribuirea reazem → câmp (modulul `redistribuire_camp.py`)

Opțiune a regulilor, **implicit oprită** (grupul „Redistribuire în câmp”). Momentul negativ de pe reazem se reduce
cu δ, iar câmpul preia diferența: cu aceleași încărcări, reducerea |M_I| cu δ_I·|M_I| ridică diagrama cu
δ_I·|M_I|·(1 − x/L), deci la mijloc cu δ_I·|M_I| / 2 (analog la J). Folosește rezerva câmpului, de regulă mare din
cauza regulii As,jos ≥ 50 % As,sus. Calculul folosește:

- M_min,0 × (1 − δ_I), M_min,L × (1 − δ_J) (doar momentele negative; cele pozitive de pe reazeme rămân);
- M_câmp + max((δ_I·|M_min,0| + δ_J·|M_min,L|) / 2, (s − 1)·|M_câmp|), cu s = suprarezistența minimă în câmp
  (implicit 1.10 – „aport de 10 %”); suma de la ambele capete e acoperitoare (pe un sens seismic un singur capăt
  e negativ);
- ductilitatea, SR EN 1992-1-1, 5.5 (4), oțel B / C: 1 − δ ≥ 0.44 + 1.25·xu/d (fck ≤ 50) și ≥ 0.70, cu xu din
  armătura de sus minus cea de jos (comprimată, presupusă curgând); dacă nu trece, verificarea deschiderii pică.

Două moduri: **la cerere** – grinda e insuficientă, propunerea calculează δ minim pe fiecare reazem deficitar
(MEd > MRd,max), rotunjit în sus la pas, cel mult limita (implicit 10 %), apoi caută din nou; **din start** – toate
reazemele pornesc cu δ = procentul de start (implicit 5 %) și optimizarea pleacă direct de aici. Pe un reazem
interior ambele fețe primesc același δ. Soluția poartă δ (`Solutie.redistribuire_camp`); „Aplică” îl scrie în
`intrari["redistribuire_camp"]`; o propunere nouă pornește mereu de la momentele din calcul. Schița: diagrama
înainte / după (tabul „Diagrama” al dialogului de propunere, raportul deschiderii, comanda `diagrama`).

| Regulă | Implicit | Ce face |
|---|---|---|
| `redistribuire_camp` | nu | activează redistribuirea (butonul „Redistribuire în câmp” al dialogului o activează la cerere) |
| `redistribuire_camp_limita` | 0.10 | δ maxim pe reazem (cel mult 0.20; și reducerea combinată) |
| `redistribuire_camp_din_start` | nu | toate reazemele pornesc reduse |
| `redistribuire_camp_procent_start` | 0.05 | δ din start |
| `redistribuire_camp_suprarezistenta` | 1.10 | câmpul ≥ s × M_câmp |
| `redistribuire_camp_pas` | 0.01 | pasul lui δ |

Momentul capabil: implicit metoda **„nucleu”** (cea din verificarea programului: z = d − 0.4x, cu d la centrul de
greutate al rândurilor), deci orice propunere trece verificarea pe deschidere. Metoda **„simplificat”**
(Σ 0.85·As·fyd·d pe rânduri, din pseudocod) e disponibilă ca parametru.

### Redistribuirea în plan (modulul `redistribuire_plan.py`)

Opțiune a regulilor, implicit oprită (grupul „Redistribuire în plan”). Ca pe verticală, dar donatorii sunt grinzile
**paralele de pe același etaj** (aceeași direcție, deci aceeași direcție seismică): direcțiile capetelor salvate la
import (`GrindaProiect.pozitie`) la cel mult `redistribuire_plan_unghi` (5°). O grindă orientată invers participă cu
sensul seismic opus. Fiecare deschidere paralelă e un donator; suma S = |M_I| + |M_J| se păstrează. Înregistrările se
scriu în aceeași listă (`intrari["redistribuire_verticala"]`) cu `"tip": "plan"` și grupul `plan-<id>:<j>:<sens>`.

| Regulă | Implicit | Ce face |
|---|---|---|
| `redistribuire_plan` | nu | activează redistribuirea în plan |
| `redistribuire_plan_limita` | 0.05 | modificarea maximă a unei grinzi, față de factorul celorlalte redistribuiri |
| `redistribuire_plan_unghi` | 5° | toleranța de paralelism |
| `redistribuire_plan_rearmare` | da | re-armează grinzile atinse |
| `redistribuire_reducere_maxima` | 0.20 | reducerea combinată a unui moment de reazem: k_vert·k_plan·(1 − δ) ≥ 0.80 |

### Limitele combinate și ordinea automată (decizie 04.12.2026)

- **pe tip**: verticala (5 %, ±2 etaje) și planul (5 %) au fiecare limita lor, măsurată față de factorul lăsat de
  celălalt tip (se adună: 5 % + 5 %); δ reazem → câmp are limita lui (10 %);
- **combinat**: toate reduc un moment de reazem cel mult cu `redistribuire_reducere_maxima` (20 % – valoarea
  P 100-1/2013, 5.2.3.3.3 (6) pentru elementele orizontale): factorul minim al unei grinzi care cedează este
  max(bază − limită, 0.80 / (1 − δ)), iar δ maxim pe o față este min(limita, 1 − 0.80 / k);
- **δ pe reazemul comun**: δ necesar ține cont de redistribuirea între fețele reazemului comun (fața cu MRd / MEd ≥
  prag acoperită de surplusul feței vecine nu cere δ);
- **alinierea verticală**: aceeași etichetă ETABS **și** aceleași capete în plan (± 0.10 m,
  `redistribuire_verticala_toleranta_pozitie`); proiectele fără coordonate se compară ca înainte, cu avertizare;
- **ordinea automată** (`redistribuire_automata.py`, butonul „Alte redistribuiri → Automat”, comanda `rezolva`):
  reazemele grinzii (reazemul comun, în propunere) → reazem → câmp (δ minim, parțial dacă depășește limita) → în plan
  (parțial: ținta cedează cât permit limita și rezerva) → pe verticală (cu cascada). După fiecare pas se încearcă
  propunerea; la primul succes armarea se aplică. Dacă nu ajunge, toate modificările se anulează și se raportează
  deficitul – **mărirea secțiunii nu se propune** (decizie respinsă);
- **manual** (`redistribuire_manuala.py`, săgețile din tabul „Schiță interactivă”): utilizatorul alege ținta, reducerea și
  grinzile care preiau (verticală și / sau plan); grupul `man-<id>:<j>:<sens>`, tipul fiecărui donator, reducerea
  țintei împărțită pe tipuri.

## Regulile din documente → parametri

| Regula | Parametru (valoare implicită) |
|---|---|
| MRd/MEd ≥ 1 | `raport_minim` (1.0) |
| MRd/MEd ≤ 1.5 | `raport_maxim` (1.5); 0 = fără limită. Reazemele cu călăreți locali pot depăși limita pentru a păstra rândul 1 comun. |
| ρmin = 0.5·fctm/fyk | din nucleu, după DC (DCL: max(0.26·fctm/fyk, 0.0013)) |
| câmp ≥ 50 % din max(reazeme) | `procent_camp` (0.5), strict „>”, ca pasul 7.3 |
| spațiu de 5 cm pentru vibrare | `spatiu_vibrare` (50), `diametru_max_agregat` (16) + `rezerva_agregat` (5), `acoperire_laterala` (25) |
| min 2 bare în rândul 1; **3Φ14 e armarea minimă absolută** (decizie 04.12.2026) | `min_bare_rand1` (**3**) |
| Φ ≥ 14 | `diametru_minim` (14), `diametre` (14…28) |
| max 2 diametre pe rând, min 2 bare din fiecare | rândul mixt are exact 2 grupe; `mix_min_bare_pe_diametru` (2) |
| pasul maxim între diametre pe un rând | `mix_max_trepte` (3), dar sub Φ16 cel mult `mix_trepte_diametre_mici` (2): 2Φ22 + 2Φ16 da, 2Φ20 + 2Φ14 nu (`mix_diametru_mic` = 16); `mix_max_diferenta_mm` (0 = fără) |
| configurație simetrică | `mix_simetric` (nu se acceptă număr impar din ambele diametre); diametrul mare la colțuri |
| rând mixt doar dacă aduce avantaj | `mix_doar_daca_aduce_avantaj`, `mix_avantaj_raport` (0.10) |
| „preferabil max 3 sau 4 bare în rândul 1, după lățime” | `bare_rand1_dupa_latime` ([250→3, 350→4, 500→5, ∞→6]) și „auto” în profile |
| rândul 2: 1–2 bare („mic”) | `min_bare_rand_superior` (2), `max_bare_rand2/3` în profile |
| simetrie forțată, Med = max | `simetrie_fortata` |
| se permit diametre diferite pe rând | `permite_diametre_mixte` |
| armare comună pe reazemul interior | `reazem_comun` („grinda” = bifa din tabul grinzii, „da”, „nu”) |
| călăreți locali pe fețele reazemului | `calareti_locali` este activ implicit. Motorul impune același rând 1 și verifică rândurile suplimentare pe fiecare față. Cu opțiunea oprită, ambele fețe primesc aceeași armare completă. `calareti_salt_maxim_mm` limitează diferența de diametru (implicit 4 mm). |
| redistribuire ≥ 0.9, doar momente negative, deficitul preluat de alte reazeme | `permite_redistribuire` (nu), `raport_minim_redistribuire` (0.9), `redistribuire_reazeme` („toate”) |
| pe reazemul comun, fața slabă (≥ 0.9) e acoperită de fața vecină (decizie 04.12.2026) | `redistribuire_reazem_comun` (da), același prag `raport_minim_redistribuire` |
| reazem separat la schimbarea lățimii | `reazem_separat_la_latimi_diferite` (da), `toleranta_latime` (1 mm) |
| etrieri | grupul „Etrieri”: `propune_etrieri`, `etrieri_diametre`, `etrieri_seturi_max`, `etrieri_pasi`, `etrieri_camp_factor`, `etrieri_uniformi` |
| număr maxim de familii | `max_familii` (0 = oricâte), `familii_separate_pe_tip` |
| zone similare | `toleranta_similaritate` (15 %) |
| profilele 0–4 | tabelul `profile` (editabil: se pot adăuga, șterge, reordona, marca „rezervă”) |
| ordinea de comparare | `criterii_simpla`, `criterii_continua` (reordonabile, dezactivabile, cu praguri) |

## Contradicții din documente și cum sunt rezolvate

| Unde | Ce spun documentele | Implicit | Parametru |
|---|---|---|---|
| Profilul 0 | textul: max **Φ18**; pseudocodul: max **Φ25** | **Φ20**; restul profilelor Φ22, Φ25 doar în profilul de rezervă (decizie 04.12.2026) | `profile[k].max_diametru` |
| Oprirea la primul profil | documentele opresc la primul profil cu soluții | **comparație** între profilele obișnuite (decizie 04.12.2026) | `oprire_la_primul_profil`, `Profil.rezerva` |
| Pasul între diametre | ±2 diametre (o deschidere), ±3 (continue), „o treaptă sau 4 mm” (pseudocod) | **3 trepte**: exemplul ideal 2Φ22 + 2Φ16 are 3 trepte | `mix_max_trepte`, `mix_max_diferenta_mm` |
| Bare în rândul 2 | „mic” = 1–2 bare | min **2** (sub barele de colț); 1 doar la cerere | `min_bare_rand_superior` |
| MRd/MEd ≤ 1.5 | regulă hard, dar o zonă cu moment mic e guvernată de 3Φ14, ρmin sau regula de 50 % și nu o poate respecta | **armare constructivă**: raportul nu mai contează; dacă cea mai mică arie posibilă depășește deja 1.5, se acceptă ariile cu cel mult +35 % peste ea | `toleranta_constructiva` |
| Comparatorul: diametrul maxim | „diametru maxim mai mic dacă diferența de bare ≤ 1” contrazice exemplele „2Φ18 în loc de 3Φ16”, „2Φ16 în loc de 3Φ14” | criteriul se aplică doar dacă diametrele diferă cu **≥ 2 trepte**: reproduce toate exemplele (2Φ18 > 3Φ16, 3Φ14 > 2Φ18, 3Φ20 > 2Φ25, 2Φ16 > 3Φ14, 2Φ20 > 4Φ14); cu o diferență de bare mai mare decide numărul de bare (3Φ22 > 5Φ18) | `Criteriu.prag`, `Criteriu.trepte` |
| Pragul de bare la nivel de grindă | diferența de bare se compară pe total | pragul se înmulțește cu numărul de zone (altfel un singur criteriu „pe total” nu mai deosebește nimic la 3 sau 2n + 1 zone) | `prag_bare_pe_zona` |
| Momentul capabil | text: z = d − 0.4x; pseudocod: 0.85·As·fyd·d pe rânduri | **„nucleu”**, ca verificarea programului | `metoda_Mrd`, `coef_simplificat` |
| Regula de 50 % | pseudocod „≥”, algoritmul de verificare (7.3) „>” | **strict >**, ca verificarea | — |

Testele `tests/test_propunere_cautare.py` compară căutarea rapidă cu calculul de la zero. `tests/test_propunere.py` verifică exemplele de alegeri din documente, regulile hard pe soluții, profilele,
simetria, reazemele comune și separate, secțiunile diferite, redistribuirea, numărul de familii și JSON-ul regulilor.

### Setul de situații (`tests/scenarii.py`)

Peste 50 de situații alese (o deschidere și până la 8; momente zero, doar câmp, doar reazeme, foarte mari, momente
pozitive pe reazeme; b 200–800, h 300–1000; DCL / DCM / DCH; betoane C20–C50; acoperiri și etrieri diferiți; date
lipsă; reazeme comune și separate; simetrie forțată, redistribuire, familii, metoda simplificată, liste de diametre și
profile neobișnuite, criterii dezactivate) și oricâte aleatoare. Pentru fiecare se verifică: nicio excepție; grinda
nu e modificată de propunere; starea așteptată (ok / insuficient / date); regulile hard pe soluție și pe alternative
(rânduri, diametre, bare pe rând, încăperea în lățime, rânduri mixte, ρmin, MRd/MEd, regula de 50 %, familii,
simetrie, reazem comun); alternative distincte; verificarea nucleului trece la încovoiere (fără redistribuire);
aplicarea și JSON-ul proiectului; raportul fără formule căzute. `tests/test_scenarii.py` rulează situațiile fixe și
25 aleatoare; rularea completă: `python -m tests.scenarii --aleator 300` (cu raport) sau `--fara-raport`.

Probleme găsite și corectate: alternativele se repetau când `oprire_la_primul_profil` e oprit (aceeași armare din mai
multe profile); o deschidere cu `L = 0` (sau alte date pe care nucleul le refuză) primea o propunere — acum motorul
validează datele ca nucleul (fără armătură) și dă starea „date”. Observație: cu `procent_camp` sub 0.5, verificarea
finală semnalează în continuare regula de 50 % (7.3), fiindcă e cerință de cod, nu doar regulă a motorului.

### Viteza

Toate profilele comparate, o grindă de 3 deschideri: ~1.4 s (înainte ~5 s). 28 de grinzi (etajul P al modelului real):
16 s pe un proces și ~4 s pe 4–6 procese (înainte, 52 s). Măsurat pe 8 nuclee, cu alte programe pornite.

- Comparatorul are praguri și **nu e tranzitiv**: ordinea soluțiilor depinde de succesiunea comparațiilor. Sortările
  din `cautare.py` se fac numai cu `cmp_to_key`, pornind de la aceeași listă; o cheie de sortare obișnuită sau altă
  ordine inițială ar schimba rezultatele.
- `propune_multe` folosește cel mult *nuclee − 2* procese (0 = automat), numai de la 4 grinzi în sus. Grinzile sunt
  independente, deci rezultatul nu depinde de numărul de procese. Dacă procesele nu pornesc, se calculează pe rând.
- În „Propune și calculează tot” se împart pe procese numai propunerile; redistribuirile automate leagă grinzile
  între ele și rămân pe rând.

Motorul se poate rula și din linia de comandă: `python -m beam_calculator propune …` ([cli.md](cli.md)).

## Raportul de calcul

*Fișier → Raport de calcul – grinda curentă…* (Ctrl+P) sau *– tot proiectul…* (Ctrl+Shift+P) generează un document
HTML cu pașii 1–14 pentru fiecare deschidere: formula simbolică, valorile înlocuite și rezultatul, tabelele de
verificare și schița armării. Se poate exporta în **PDF** (A4) sau HTML.

Formulele sunt scrise în sintaxă LaTeX și transformate în SVG cu `matplotlib.mathtext`
(`beam_calculator/raport/formule.py`): nu cere LaTeX instalat și nici internet, iar glifele sunt trasee, deci
PDF-ul arată la fel pe orice calculator. Afișarea și PDF-ul folosesc QtWebEngine (Chromium, inclus în PySide6).
