# HANDOFF – pentru cine continuă munca (om sau AI)

Stare la **04.12.2026**, ramura `main` (ultimul commit de cod: `2732210`). Citește întâi
[README.md](README.md), apoi documentul acesta, apoi [docs/motor_armare.md](docs/motor_armare.md) – acolo e
descris în detaliu tot ce face motorul.

---

## 1. Despre proiect, pe scurt

Un inginer structurist (utilizatorul) proiectează clădiri în cadre / pereți de beton armat în ETABS. Programul
ia grinzile din ETABS (geometrie, secțiuni, eforturi din gruparea seismică), le verifică pas cu pas după
`Algoritm_grinzi_simple.md` (specificația lui – P 100-1/2013 + SR EN 1992-1-1 / 1998-1), **propune armarea**
după regulile lui de armare (`docs/reguli_armare/*.txt`, transformate în parametri) și, unde armarea maximă admisă
nu ajunge, **redistribuie momentele** (reazem comun, reazem → câmp, în plan, pe verticală). Rezultatul: schițe de
armare și raport de calcul cu formule, pe etaje întregi (proiectul de test: ~320 grinzi, P–E11).

Totul e în **română**: interfața, mesajele, raportul, numele din cod (`grinda`, `deschidere`, `reazem`, `camp`,
`armare`, `etrieri`, `intrari`, `rezultat`, `reguli`, `propune`, `redistribuire`, …). Păstrează convenția.

## 2. Constrângerile utilizatorului (obligatorii)

1. **Nu propune niciodată mărirea secțiunii** (nici în cod, nici în mesaje, nici în răspunsuri). Dacă nimic nu
   ajunge, se epuizează redistribuirile și se raportează deficitul. (Decizie 04.12.2026.)
2. **P 100-1/2013 este în vigoare** (nu versiunea nouă). Citările din cod / raport sunt pe P 100-1/2013.
3. **Fără grinzi de cuplare** în proiectele lui: programul doar avertizează (criteriul `L₀/h ≤ 3 între doi pereți`).
4. Limitele redistribuirilor (confirmate de utilizator): **pe verticală 5 %, ±2 etaje**, aliniere după eticheta
   ETABS **și** poziția în plan; **în plan 5 %**; **reazem → câmp 10 %**; **reducerea combinată a unui moment de
   reazem ≤ 20 %**; ordinea automată **câmp → plan → verticală**. Toate sunt reguli editabile, cu acestea ca valori
   recomandate (în proiectul lui sunt active; implicit în cod unele sunt oprite – vezi `propunere/reguli.py`).
5. Niciodată 3 rânduri de armătură (regulă hard, peste profile).
6. Răspunsurile către utilizator: **în română**, concise, fără să-i expui datele personale (emailul) în comenzi /
   servicii externe.
7. **Git**: identitatea locală a depozitului rămâne cum e; commit-urile se termină cu
   `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; **întreabă înainte de fiecare push** (dacă nu l-a
   cerut explicit); fără merge în `main` fără cerere explicită.

## 3. Arhitectura și fluxul datelor

```
ETABS (COM) ──► etabs/conexiune.py ─► etabs/citire.py (tabele) ─► etabs/continuitate/ (lanțuri = grinzi continue)
                                                    │
                                                    ▼
                                    etabs/furnizor.py → DateGrinda pe deschideri (+ pozitie în plan)
                                                    │
                     proiect.py: Proiect ─ GrindaProiect ─ DeschidereProiect{intrari, rezultat}   (*.grinzi, JSON)
                                                    │
         ┌──────────────────────────────────────────┼──────────────────────────────────────┐
         ▼                                          ▼                                      ▼
 propunere/motor.py (armare + etrieri)     calcul.py (pașii 1–14)              redistribuire*.py (modifică
 după propunere/reguli.py (profile)        → rezultat pe st / jos / dr          momentele de calcul: δ, factori k)
         └────────────── redistribuire_automata.rezolva / armeaza_tot (ordinea: câmp → plan → verticală) ──┘
                                                    │
                  gui/ (PySide6: fereastra, tab_grinda, schita_interactiva, armare_schita) · cli.py · raport/
```

- **`intrari`** (dict, pe deschidere; implicitele în `proiect.intrari_implicite`) = tot ce se introduce: `b`, `h`,
  `L`, `L0`, `dc`, `eforturi` (pe capete I / J), `statii`, `armare` (`{"st"|"jos"|"dr": [n1, Ø1, n2, Ø2, rânduri]}`)
  și `armare_detaliu` (rânduri / grupe când nu încape în forma scurtă – citește-le cu `proiect.configuratie`),
  `etrieri` (`[[Ø, pas, nr_ramuri], …]`), `inclinate`, `surse` (ce a venit din ETABS), plus redistribuirile:
  `redistribuire_camp` (δ pe I / J), `redistribuire_reazeme` (săgeți manuale reazem → reazem),
  `redistribuire_verticala` (listă de înregistrări `{grup, tip, sens, k, …}` – tipurile `verticala`, `plan`, `man-…`).
- **`rezultat`** (dict) = ieșirea `calcul.calculeaza`: `ok`, `sectiuni{st,jos,dr}` cu `MEd`, `MRd`, `raport`,
  `redistribuire` (pe reazemul comun), etrieri, avertizări. Se recalculează după orice modificare
  (`redistribuire_automata._recalculeaza`, „calcul automat” în interfață).
- Momentele efective = momentele ETABS × factorii seismici `k` (verticală, plan, manual) − δ (reazem → câmp),
  apoi redistribuirea pe reazemul comun la verificare. Suma `|M_I| + |M_J|` se păstrează la transferurile seismice.

## 4. Harta modulelor (≈ 16 000 de linii)

### Nucleu
| Modul | Rol |
|---|---|
| `calcul.py` | `calculeaza(DateGrinda)` – pașii 1–14; secțiunile st / jos / dr; etrieri; ζ; avertizări |
| `date_intrare.py` | `DateGrinda`, `Eforturi`, `ArmareSectiune`, `SetEtrieri`, `valideaza` (conversia din `intrari`: `proiect.date_deschidere`) |
| `materiale.py` | betoane / oțeluri (fcd, fyd, εcu…), clase de ductilitate |
| `armare.py` | configurațiile de bare (rânduri, grupe, Ø), arii, `text()` („3Ø20+2Ø16”), d efectiv |
| `formatare.py` | numere / unități în text |
| `proiect.py` | `Proiect`, `GrindaProiect` (`titlu`, `etaj`, `pozitie`, `deschideri`), `DeschidereProiect`, încărcare / salvare `.bak`, `configuratie()`, `date_deschidere()` |

### Propunere (`propunere/`)
| Modul | Rol |
|---|---|
| `reguli.py` | `Reguli` – toți parametrii (cu `_p(implicit, etichetă, grup, …)` → dialogul de reguli e generat), `PROFILE_IMPLICITE` |
| `candidati.py` | generează configurațiile admise de un profil |
| `zone.py` | zonele (câmpuri, reazeme, reazeme comune) și cerințele lor |
| `criterii.py` | ordonarea lexicografică a soluțiilor |
| `motor.py` | `propune(g, reguli)` – profilele strict → relaxat → Φ28; alternative |
| `etrieri.py` | etrierii după armarea longitudinală (DC, zone critice, bare înclinate) |

### Redistribuiri
| Modul | Rol |
|---|---|
| `redistribuire.py` | pe reazemul comun (fața cu MRd/MEd ≥ prag cedează surplusul vecinei) + săgețile manuale reazem → reazem (`CHEIE_MANUAL`) |
| `redistribuire_camp.py` | δ reazem → câmp: `necesar`, `seteaza`, `seteaza_fata` (oglindește pe fața vecină la armare continuă), `limita_fata`, ductilitatea (`delta_minim_ductilitate`) |
| `redistribuire_verticala.py` | aliniere (`aliniate`, `stiva`), `Membru` / `AnalizaSens`, echilibrare, cascadă, `aplica_si_rearmeaza`; și infrastructura comună folosită de plan și manual |
| `redistribuire_plan.py` | grinzile paralele de pe etaj (`paralele`, toleranță unghiulară), refolosește echilibrarea din verticală |
| `redistribuire_manuala.py` | transferurile din seism alese de utilizator (grupuri `man-…`) |
| `redistribuire_automata.py` | `rezolva(pr, g)` – încearcă pașii în ordine, cu instantaneu și revenire dacă nu ajunge; `armeaza_tot` → `StareGrinda` pe fiecare grindă |
| `schite_redistribuire.py` | schițele SVG ale redistribuirilor pe verticală / în plan (raport) |

### ETABS (`etabs/`)
`conexiune.py` (COM, atașare la ETABS deschis), `citire.py` (tabele, combinații, înfășurători), `furnizor.py`
(grinda → `DateGrinda` pe deschideri, poziția capetelor), `lanturi.py` + `continuitate/` (detecția grinzilor
continue: stâlpi / pereți ca reazeme, pereți traversați, regula de 45°, bare „dummy” ignorate, reguli pe etichete).

### Interfață (`gui/`)
| Modul | Rol |
|---|---|
| `fereastra.py` | fereastra principală, meniuri, bara de unelte, proiectul, „Propune și calculează tot” (`propune_si_calculeaza_tot`) |
| `tab_grinda.py` | tabul unei grinzi: materiale, Ansamblu, taburile deschiderilor, calcul automat |
| `panou_deschidere.py`, `panou_lant.py` | formularul deschiderii, panoul lanțului |
| `armare_schita.py` | schița clasică (elevație + secțiuni) și ansamblul – folosită și în raport |
| `schita_interactiva.py` | `DesenSchita` (desenul, fără widget – și pentru CLI) + `SchitaInteractiva` (widget: editoare pe loc, săgeți, moduri `grinda` / `verticala` / `plan`) |
| `dialog_*.py` | propunere, reguli (generat din `Reguli`), import ETABS, verticală / plan, raport, antet, text |
| `schita.py` | schița etajului (selecția grinzilor din ETABS) |
| `rezultate.py`, `vedere_raport.py` | tabelele de rezultate, raportul în tab |
| `tema.py`, `setari_program.py`, `widgeturi.py`, `dialoguri.py` | teme, setări, componente comune |

### Raport (`raport/`) și CLI
`raport/raport.py` (HTML → PDF prin QtWebEngine; schițele = cele clasice din `armare_schita`), `raport/formule.py`
(formulele LaTeX → SVG cu matplotlib). `cli.py` – toate comenzile; vezi [docs/cli.md](docs/cli.md).

### Schița interactivă – detalii de implementare
- Elementele scenei au date: `MARCAJ = 0` → `(rol, i, cheie)`, `GRINDA = 1` → id grindă, `TINTA = 98` → părți
  clicabile ale săgeților. Hit-testul se face doar pe texte (`VedereInteractiva`).
- Editoarele (`EditorArmare` – rânduri / grupe, max 3 grupe; `EditorEtrieri`; `EditorDelta`) derivă din
  `_EditorLive`: aplică după 250 ms de la ultima modificare și la închidere (nu mai există „Enter”).
- Coliziunile etichetelor: `_acopera` + mutarea în dreapta ultimei linii; curbura săgeților lungi limitată
  (`min(0.25, 5·h/dist)`).
- În CLI (`schita`) se folosește `DesenSchita` cu `QT_QPA_PLATFORM=offscreen`; `_qt_aplicatie` setează
  `QT_QPA_FONTDIR` la fonturile Windows – altfel PNG-urile ies fără text.

## 5. Teste

```powershell
$env:QT_QPA_PLATFORM = "offscreen"; $env:PYTHONIOENCODING = "utf-8"; python -m pytest -q
```

- 344 de teste, ~1 min. ETABS e simulat (`tests/etabs_simulat.py`); interfața rulează offscreen
  (`conftest.py` distruge ferestrele rămase după fiecare test).
- `tests/scenarii.py` – setul de situații tipice pentru motor (grinzi simple, continue, reazeme comune, deficite).
- Testele de regresie importante: `test_redistribuire_plan.py` (ținta re-armată: capacitatea din profile, nu din
  armarea pusă), `test_cli.py` (`armeaza`, `schita`, `manual …`), `test_gui_propunere.py` (`StareGrinda`).
- Regula: orice schimbare de motor → test nou + rularea suitei întregi.

## 6. Verificarea pe proiectul real (cum se face)

Folderele `verificare_*/` sunt **ignorate de git** (rapoarte și schițe mari). Ultima: `verificare_E3_E11/` (local,
~200 MB; are `README.md` și `comparatie.md`). Cu ETABS deschis pe model:

```powershell
python -m beam_calculator proiect nou verificare_X/proiect.grinzi
python -m beam_calculator etabs importa verificare_X/proiect.grinzi E3 --toate
python -m beam_calculator armeaza verificare_X/proiect.grinzi --de-la-zero --jurnal --json > verificare_X/armeaza.json
python -m beam_calculator schita verificare_X/proiect.grinzi --etaj E3 -o verificare_X/schite --vederi auto deschideri
python -m beam_calculator raport verificare_X/proiect.grinzi --etaj E3 -o verificare_X/raport_E3.pdf
```

Redistribuirile pe verticală au nevoie de etajele vecine (±2) importate. Ultimul rezultat (04.12.2026, P–E11, 324
grinzi): **324 / 324 verificate** (321 din propunere, 3 cu redistribuiri: B77 + B126 pe E4–E6, câmp 10 % + în
plan). E3 identic cu testul anterior. B77 + B126 E4–E6 sunt cazul de test pentru redistribuiri.

## 7. Convenții de lucru folosite până acum

- Modificările mari s-au făcut prin scripturi de patch Python (înlocuiri exacte, cu `assert s.count(old) == 1`),
  rulate din rădăcina depozitului; editările mici – direct.
- `PYTHONIOENCODING=utf-8` la orice rulare care tipărește text românesc (altfel `UnicodeEncodeError` în consola
  Windows).
- Mesajele de commit: titlu scurt, fără diacritice în titlu (istoric), corp opțional, trailer-ul Co-Authored-By.
- Documentația se actualizează odată cu codul (`docs/*.md`), în română.
- Unitățile în cod: mm, N/mm², kN, kNm; lungimile grinzilor în m.

## 8. Probleme cunoscute și ce urmează

**Cunoscute (minore):**
- Săgeata lungă reazem → reazem din schița interactivă poate traversa eticheta ΔM a altui reazem.
- Vederea „În plan” devine aglomerată când un etaj are multe transferuri.
- Raportul folosește schița clasică (`armare_schita`), nu schița interactivă cu suprapunerile redistribuirilor
  (săgeți δ, „seism × k”); ar fi util ca raportul să includă și `DesenSchita`.
- Ținta din ordinea automată își ia capacitatea din profile (`rearmata=True`); în general, MRd din calcul și MRd
  estimat de motor pot diferi puțin (d efectiv, rotunjiri) – la diferențe mici apar re-încercări.
- Importul din ETABS cere ETABS pornit cu modelul analizat; fără el comenzile `etabs …` dau eroare (cod 1).

**Idei pentru pașii următori (de confirmat cu utilizatorul înainte):**
1. Schița interactivă în raportul de calcul (cu redistribuirile).
2. Rulare pe tot modelul (S2–E11) și raport pe etaje, cu sumarul redistribuirilor.
3. Plan de armare pe etaj (toate grinzile pe planul etajului, cu armarea în text).
4. Extragerea cantităților de armătură (kg pe grindă / etaj).
5. Chestionarul de preferințe de armare (`origin/feature/chestionar`, 2 commit-uri pornite din `ecce0fa`, neintegrate):
   de văzut cu utilizatorul dacă se mai aduce peste motorul actual.

## 9. Starea git

- `origin` = `github.com/teoscintei16/beam_calculator`. **`main` conține tot** (adus la zi pe 04.12.2026, fast-forward
  din `feature/propunere-armare`, care a rămas identică).
- `backup/main-vechi` (`e19f7d4`) = `main` de dinainte (doar interfața inițială), păstrat ca backup.
- Utilizatorul folosește doar push / pull: lucrul nou pe o ramură `feature/…`, apoi adus în `main` doar la cererea lui.
- Ramurile vechi deja integrate (`feature/grinzi-continue`, `feature/interfata-taburi`) au fost șterse local.
- Ignorate: `API ETABS/` (documentația API, licențiată, locală), `verificare_*/`, `*.bak`, cache-uri.
- `Algoritm grinzi simple.docx` e originalul utilizatorului; `Algoritm_grinzi_simple.md` e versiunea folosită în cod
  și în raport.
