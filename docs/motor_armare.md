# Motorul de propunere a armării (faza 3)

Generează armarea longitudinală (câmp, reazeme) a unei grinzi simple sau continue, după regulile din
[`reguli_armare/reguli_grinzi_o_deschidere.txt`](reguli_armare/reguli_grinzi_o_deschidere.txt) și
[`reguli_armare/reguli_grinzi_continue.txt`](reguli_armare/reguli_grinzi_continue.txt). **Toate regulile sunt
parametri** (`beam_calculator/propunere/reguli.py`): utilizatorul le schimbă din *Setări → Reguli de armare…*,
le salvează în proiect, ca implicite sau într-un fișier JSON.

Interfața: butonul **Propune armarea…** din tabul grinzii (sau *Grindă → Propune armarea…*, Ctrl+R) arată
soluția pe zone, alternativele, profilele încercate și verificarea fiecărei deschideri; **Aplică armarea** o scrie
în formulare și recalculează grinda. Etrierii nu fac parte din propunere.

## Module

| Modul | Rol |
|---|---|
| `reguli.py` | `Reguli` (toți parametrii, cu etichetă / grup / ajutor / limite pentru editor), `Profil`, `Criteriu`; JSON |
| `candidati.py` | configurațiile admise de un profil pentru o lățime: rânduri uniforme și mixte, spațiul liber dintre bare |
| `zone.py` | `Sectiune`, `Parte`, `Zona`, `Entitate`; `evalueaza(entitate, configurație)` → `Varianta` (As, MEd, MRd) |
| `criterii.py` | metricile unei soluții și comparatorul lexicografic (aceleași funcții pentru o zonă și pentru grindă) |
| `motor.py` | `propune(grinda, reguli) → Propunere`, `aplica(grinda, solutie)`, `verifica(grinda, solutie)` |

Configurațiile folosesc modelul general din `beam_calculator/armare.py`: rânduri de la margine spre interior,
fiecare rând cu una sau două grupe (prima la colțuri). Exemple: `3Ø20`, `2Ø22 + 2Ø16` (un rând mixt),
`3Ø20 / 2Ø16` (două rânduri). Formularul deschiderii are câmpul „sau pe rânduri” pentru astfel de armări.

## Algoritmul

1. **Modelul grinzii.** Pentru *n* deschideri: *n* câmpuri, 2 reazeme exterioare și *n − 1* reazeme interioare.
   Un reazem interior e **comun** (o singură armare, MEd = maximul celor două părți, MRd = minimul, geometria
   verificată pe ambele secțiuni) sau **separat** (două zone). Secțiunile și momentele vin din nucleu
   (`momente_de_calcul`, acoperirile ≥ 20 mm, Øw max, e, ρmin după DC). La **simetrie forțată**, zonele în oglindă
   (reazemele grinzii simple; la grinzile continue, față de mijloc) devin o singură entitate.
2. **Profilele**, în ordine. Pentru fiecare entitate: toate configurațiile profilului, filtrate de regulile hard
   (MRd/MEd ≥ 1, ρmin, MRd/MEd ≤ 1.5 cu toleranța constructivă, rândul mixt doar dacă aduce avantaj), ordonate cu
   comparatorul local; intră în căutare primele *K* (plus configurațiile celorlalte zone de același tip, ca să se
   poată refolosi aceleași familii). În câmp variantele depind de armarea aleasă pe reazeme (regula de 50 %).
3. **Căutarea globală** (beam search): reazemele de la stânga la dreapta, fiecare câmp imediat după reazemele lui;
   la fiecare pas se păstrează cele mai bune *W* soluții parțiale după comparatorul global. La o grindă simplă
   căutarea e exhaustivă. La final: verificarea redistribuirii, sortarea, alternativele.
4. **Oprire** la primul profil cu soluții (ca în documente) sau, opțional, comparația soluțiilor tuturor profilelor.
   Fără soluții: „insuficient”, cu motivul pe fiecare profil (ex. „MEd = 520 kNm > cel mai mare MRd posibil = 475 kNm”).
5. **Verificarea** soluției cu nucleul de calcul (`calculeaza`) pe fiecare deschidere, inclusiv forța tăietoare
   (MRd mai mare ⇒ forță tăietoare de calcul mai mare).

Momentul capabil: implicit metoda **„nucleu”** (cea din verificarea programului: z = d − 0.4x, cu d la centrul de
greutate al rândurilor), deci orice propunere trece verificarea pe deschidere. Metoda **„simplificat”**
(Σ 0.85·As·fyd·d pe rânduri, din pseudocod) e disponibilă ca parametru.

## Regulile din documente → parametri

| Regula | Parametru (valoare implicită) |
|---|---|
| MRd/MEd ≥ 1 | `raport_minim` (1.0) |
| MRd/MEd ≤ 1.5 | `raport_maxim` (1.5); 0 = fără limită |
| ρmin = 0.5·fctm/fyk | din nucleu, după DC (DCL: max(0.26·fctm/fyk, 0.0013)) |
| câmp ≥ 50 % din max(reazeme) | `procent_camp` (0.5), strict „>”, ca pasul 7.3 |
| spațiu de 5 cm pentru vibrare | `spatiu_vibrare` (50), `diametru_max_agregat` (16) + `rezerva_agregat` (5), `acoperire_laterala` (25) |
| min 2 bare în rândul 1 | `min_bare_rand1` (2) |
| Φ ≥ 14 | `diametru_minim` (14), `diametre` (14…28) |
| max 2 diametre pe rând, min 2 bare din fiecare | rândul mixt are exact 2 grupe; `mix_min_bare_pe_diametru` (2) |
| pasul maxim între diametre pe un rând | `mix_max_trepte` (3), `mix_max_diferenta_mm` (0 = fără) |
| configurație simetrică | `mix_simetric` (nu se acceptă număr impar din ambele diametre); diametrul mare la colțuri |
| rând mixt doar dacă aduce avantaj | `mix_doar_daca_aduce_avantaj`, `mix_avantaj_raport` (0.10) |
| „preferabil max 3 sau 4 bare în rândul 1, după lățime” | `bare_rand1_dupa_latime` ([250→3, 350→4, 500→5, ∞→6]) și „auto” în profile |
| rândul 2: 1–2 bare („mic”) | `min_bare_rand_superior` (2), `max_bare_rand2/3` în profile |
| simetrie forțată, Med = max | `simetrie_fortata` |
| se permit diametre diferite pe rând | `permite_diametre_mixte` |
| armare comună pe reazemul interior | `reazem_comun` („grinda” = bifa din tabul grinzii, „da”, „nu”) |
| redistribuire ≥ 0.9, doar pe reazeme interioare, ΣMRd/ΣMEd ≥ 1, alt reazem cu surplus | `permite_redistribuire` (nu), `raport_minim_redistribuire` (0.9) |
| număr maxim de familii | `max_familii` (0 = oricâte), `familii_separate_pe_tip` |
| zone similare | `toleranta_similaritate` (15 %) |
| profilele 0–4 | tabelul `profile` (editabil: se pot adăuga, șterge, reordona) |
| ordinea de comparare | `criterii_simpla`, `criterii_continua` (reordonabile, dezactivabile, cu praguri) |

## Contradicții din documente și cum sunt rezolvate

| Unde | Ce spun documentele | Implicit | Parametru |
|---|---|---|---|
| Profilul 0 | textul: max **Φ18**; pseudocodul: max **Φ25** | Φ18 (textul e mai explicit) | `profile[0].max_diametru` |
| Pasul între diametre | ±2 diametre (o deschidere), ±3 (continue), „o treaptă sau 4 mm” (pseudocod) | **3 trepte**: exemplul ideal 2Φ22 + 2Φ16 are 3 trepte | `mix_max_trepte`, `mix_max_diferenta_mm` |
| Bare în rândul 2 | „mic” = 1–2 bare | min **2** (sub barele de colț) | `min_bare_rand_superior` |
| MRd/MEd ≤ 1.5 | regulă hard, dar o zonă cu moment mic e guvernată de ρmin sau de regula de 50 % și nu o poate respecta | **toleranța constructivă**: dacă cea mai mică arie posibilă depășește deja 1.5, se acceptă ariile cu cel mult +35 % peste ea | `toleranta_constructiva` |
| Comparatorul: diametrul maxim | „diametru maxim mai mic dacă diferența de bare ≤ 1” contrazice exemplele „2Φ18 în loc de 3Φ16”, „2Φ16 în loc de 3Φ14” | criteriul se aplică doar dacă diametrele diferă cu **≥ 2 trepte**: reproduce toate exemplele (2Φ18 > 3Φ16, 3Φ14 > 2Φ18, 3Φ20 > 2Φ25, 2Φ16 > 3Φ14, 2Φ20 > 4Φ14) | `Criteriu.prag`, `Criteriu.trepte` |
| Pragul de bare la nivel de grindă | diferența de bare se compară pe total | pragul se înmulțește cu numărul de zone (altfel un singur criteriu „pe total” nu mai deosebește nimic la 3 sau 2n + 1 zone) | `prag_bare_pe_zona` |
| Momentul capabil | text: z = d − 0.4x; pseudocod: 0.85·As·fyd·d pe rânduri | **„nucleu”**, ca verificarea programului | `metoda_Mrd`, `coef_simplificat` |
| Regula de 50 % | pseudocod „≥”, algoritmul de verificare (7.3) „>” | **strict >**, ca verificarea | — |

Testele `tests/test_propunere.py` verifică exemplele de alegeri din documente, regulile hard pe soluții, profilele,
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
Timp: o deschidere ~0.01 s, 5 deschideri ~0.4–1 s pe profil; cu toate profilele comparate, până la ~5 s.

Motorul se poate rula și din linia de comandă: `python -m beam_calculator propune …` ([cli.md](cli.md)).

## Raportul de calcul

*Fișier → Raport de calcul – grinda curentă…* (Ctrl+P) sau *– tot proiectul…* (Ctrl+Shift+P) generează un document
HTML cu pașii 1–14 pentru fiecare deschidere: formula simbolică, valorile înlocuite și rezultatul, tabelele de
verificare și schița armării. Se poate exporta în **PDF** (A4) sau HTML.

Formulele sunt scrise în sintaxă LaTeX și transformate în SVG cu `matplotlib.mathtext`
(`beam_calculator/raport/formule.py`): nu cere LaTeX instalat și nici internet, iar glifele sunt trasee, deci
PDF-ul arată la fel pe orice calculator. Afișarea și PDF-ul folosesc QtWebEngine (Chromium, inclus în PySide6).
