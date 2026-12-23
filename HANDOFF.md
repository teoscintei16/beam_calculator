# HANDOFF – pentru cine continuă munca (om sau AI)

Stare la **22.12.2026**, ramura `feature/interfata-noua` (interfața nouă, instalatorul, momentul pe reazem la alegere).
`main` este încă la 06.12.2026. Citește întâi [README.md](README.md), apoi documentul acesta, apoi
[docs/arhitectura.md](docs/arhitectura.md) (straturile și cum adaugi ceva) și [docs/motor_armare.md](docs/motor_armare.md)
(tot ce face motorul de propunere).

---

## 1. Despre proiect, pe scurt

Un inginer structurist (utilizatorul) proiectează clădiri în cadre / pereți de beton armat în ETABS. Programul
ia grinzile din ETABS (geometrie, secțiuni, eforturi din gruparea seismică), le verifică pas cu pas după
`Algoritm_grinzi_simple.md` (specificația lui – P 100-1/2013 + SR EN 1992-1-1 / 1998-1), **propune armarea**
după regulile lui de armare (`docs/reguli_armare/*.txt`, transformate în parametri) și, unde armarea maximă admisă
nu ajunge, **redistribuie momentele** (reazem comun, reazem → câmp, în plan, pe verticală). Rezultatul: schițe de
armare și raport de calcul cu formule, pe etaje întregi (modelul de test: 437 de grinzi, 698 de deschideri, 14 etaje).

Totul e în **română**: interfața, mesajele, raportul, numele din cod (`grinda`, `deschidere`, `reazem`, `camp`,
`armare`, `etrieri`, `intrari`, `rezultat`, `reguli`, `propune`, `redistribuire`, …). Păstrează convenția.

## 2. Constrângerile utilizatorului (obligatorii)

1. **Nu propune niciodată mărirea secțiunii** (nici în cod, nici în mesaje, nici în răspunsuri). Dacă nimic nu
   ajunge, se epuizează redistribuirile și se raportează deficitul. (Decizie 04.12.2026.)
2. **Referința este P 100-1/2013**, nu versiunea nouă; citările din cod și raport sunt pe ea. **NP 007-2025 nu se
   implementează deocamdată** (22.12.2026), deși e în vigoare din 31.12.2025.
3. **Fără grinzi de cuplare** în proiectele lui: programul doar avertizează (criteriul `L₀/h ≤ 3 între doi pereți`).
4. Limitele redistribuirilor (confirmate de utilizator): **pe verticală 5 %, ±2 etaje**, aliniere după eticheta
   ETABS **și** poziția în plan; **în plan 5 %**; **reazem → câmp 10 %**; **reducerea combinată a unui moment de
   reazem ≤ 20 %**; ordinea automată **câmp → plan → verticală**. Toate sunt reguli editabile, cu acestea ca valori
   recomandate (în proiectul lui sunt active; implicit în cod unele sunt oprite – vezi `propunere/reguli.py`).
5. Niciodată 3 rânduri de armătură (regulă hard, peste profile).
6. Răspunsurile către utilizator: **în română**, concise, fără să-i expui datele personale (emailul) în comenzi /
   servicii externe.
7. **Git**: identitatea locală a depozitului rămâne cum e. Autorul commiturilor făcute de AI se dă prin variabile de mediu,
   cu adresa `noreply` de la GitHub, iar mesajul se termină cu rândul `Co-Authored-By` al modelului folosit. **Întreabă
   înainte de fiecare push** (dacă nu l-a cerut explicit); fără merge în `main` fără cerere explicită.
8. **Eforturile vin numai din combinațiile alese** (22.12.2026): momentele din combinația pentru calculul longitudinal, V_G
   din combinația pentru forța tăietoare. Nu se combină și nu se compară cu eforturi din alte combinații, nici ca atenționare.
   O comparație cu V din înfășurătoarea momentelor a fost adăugată și scoasă la cererea lui.
9. Etrierii au numai pașii 100 / 150 / 200 mm. Pasul de 100 mm rămâne și unde regula dă 98 mm (08.12.2026).
   Toleranța pentru „jos ≥ ½ din sus pe reazem” este 0.48 (04.12.2026).
10. **Verificările din normativ nu se pot opri** din setări. Restul funcțiilor sunt module pe care utilizatorul le pornește sau
    le oprește.
11. Interfața veche (`gui/`) rămâne până când utilizatorul confirmă că cea nouă o înlocuiește.
12. Modelul ETABS real se folosește **numai în citire**: fără salvare, deblocare, analiză sau închidere; unitățile și
    selecțiile de afișare se refac după citire.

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
   aplicatie/ (operații, sesiune, istoric, setări, module) · cli.py / server_mcp.py · raport/ · desen/
                                                    ▼
        desktop/ (fereastra WebView2, puntea) ◄─► interfata/ (React + TypeScript)     gui/ (PySide6, interfața veche)
```

Straturile sunt păzite de `tests/test_arhitectura.py`: nucleul nu știe de interfață, iar interfața nu calculează nimic.

- **`intrari`** (dict, pe deschidere; implicitele în `proiect.intrari_implicite`) = tot ce se introduce: `b`, `h`,
  `L`, `L0`, `dc`, `eforturi` (pe capete I / J), `statii`, `armare` (`{"st"|"jos"|"dr": [n1, Ø1, n2, Ø2, rânduri]}`)
  și `armare_detaliu` (rânduri / grupe când nu încape în forma scurtă – citește-le cu `proiect.configuratie`),
  `etrieri` (`[[Ø, pas, nr_ramuri], …]`), `inclinate`, `surse` (ce a venit din ETABS), plus redistribuirile:
  `redistribuire_camp` (δ pe I / J), `redistribuire_reazeme` (săgeți manuale reazem → reazem),
  `redistribuire_verticala` (listă de înregistrări `{grup, tip, sens, k, …}` – tipurile `verticala`, `plan`, `man-…`).
- **Momentul pe reazem** (`eforturi_reazem.py`, `Proiect.eforturi_reazem`): din nod, de la fața reazemului sau maximul lor.
  Citirea păstrează toate trei seturile în `etabs.pe_reazem`; `aplica` pune setul ales în `intrari["eforturi"]`, deci
  alegerea se schimbă fără ETABS. Proiectele noi pornesc pe maxim, cele vechi rămân pe nod până la o recitire.
- **Numele propriu** al unei grinzi stă în `titlu`, iar etichetele din ETABS în `titlu_initial`. Potrivirea între etaje se face
  după `GrindaProiect.identitate` (etichetele), nu după nume.
- **`rezultat`** (dict) = ieșirea `calcul.calculeaza`: `ok`, `sectiuni{st,jos,dr}` cu `MEd`, `MRd`, `raport`,
  `redistribuire` (pe reazemul comun), etrieri, avertizări. Se recalculează după orice modificare
  (`redistribuire_automata._recalculeaza`, „calcul automat” în interfață).
- Momentele efective = momentele ETABS × factorii seismici `k` (verticală, plan, manual) − δ (reazem → câmp),
  apoi redistribuirea pe reazemul comun la verificare. Suma `|M_I| + |M_J|` se păstrează la transferurile seismice.

## 4. Harta modulelor (≈ 31 500 de linii Python, 10 000 TypeScript)

### Nucleu
| Modul | Rol |
|---|---|
| `calcul.py` | `calculeaza(DateGrinda)` – pașii 1–14; secțiunile st / jos / dr; etrieri; ζ; `verificari_limita` (V_Rd,max oprește grinda, x_u ≤ 0.25 d e atenționare) |
| `calcul_grinda.py` | grinda întreagă: deschiderile, reazemul comun, atenționările; singurul loc folosit de toate interfețele |
| `eforturi_reazem.py` | momentul pe reazem: din nod, de la față, maxim |
| `avertizari.py`, `diferente.py`, `pachete.py` | avertizările proiectului; comparația a două stări; înfășurători pe niveluri |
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
| `cautare.py`, `paralel.py` | căutarea rapidă a soluției; propunerea pe mai multe procese |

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

`instante.py` găsește ETABS-urile pornite, `combinatii.py` verifică înfășurătoarea aleasă, `amprenta.py` spune dacă geometria
păstrată mai e bună, `eforturi.py` citește eforturile într-o singură sesiune.

### Aplicația și interfața nouă
| Loc | Rol |
|---|---|
| `aplicatie/operatii/` | operațiile (`@operatie("domeniu.actiune")`), descoperite automat; din ele se generează `interfata/src/api/tipuri.ts` |
| `aplicatie/sesiune.py`, `lucrari.py` | proiectul deschis, anulare / refacere (`s.modifica`), lucrările lungi |
| `aplicatie/setari.py`, `module.py` | schema setărilor și catalogul modulelor; ecranul de setări se construiește din ele |
| `desktop/` | fereastra WebView2, puntea, PDF / PNG; `dezvoltare.py` e serverul local pentru lucrul la pagină |
| `desen/` | desenele ca date, aceeași geometrie pentru ecran, export și raport |
| `interfata/src/module/` | ecranele: start, etaj, grinda, raport, avertizari, setari, comparare |
| `beam_calculator/chestionar/` | chestionarul de preferințe de armare ([docs/chestionar.md](docs/chestionar.md)) |
| `instalare/` | instalatorul, fără Python și fără drepturi de administrator ([docs/instalator.md](docs/instalator.md)) |

### Interfața veche (`gui/`)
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
`raport/raport.py` (HTML → PDF prin QtWebEngine; schițele din `desen/` în interfața nouă, din `armare_schita` în cea veche și în CLI), `raport/formule.py`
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
$env:QT_QPA_PLATFORM = "offscreen"; $env:PYTHONUTF8 = "1"
python tests/acoperire_functii.py --actualizeaza --procese 6   # toată suita, în paralel, ~5 min
cd interfata; npm run verifica                                  # tipurile, regulile de cod și testele interfeței
```

- 1268 de teste Python și 112 ale interfeței. `python -m pytest -q` merge și el, dar rulează totul pe un singur proces.
- `acoperire_functii.py` actualizează și `tests/functii_publice.json`: o funcție publică nouă trebuie atinsă de un test.
- ETABS e simulat (`tests/etabs_simulat.py`) sau reluat din instantanee; interfața veche rulează offscreen
  (`conftest.py` distruge ferestrele rămase după fiecare test).
- După schimbarea unei operații: `python -m beam_calculator.aplicatie.tipuri`. După schimbarea paginii: `npm run build`
  în `interfata/` (pagina construită se comite).
- `tests/scenarii.py` – setul de situații tipice pentru motor (grinzi simple, continue, reazeme comune, deficite).
- Testele de regresie importante: `test_redistribuire_plan.py` (ținta re-armată: capacitatea din profile, nu din
  armarea pusă), `test_cli.py` (`armeaza`, `schita`, `manual …`), `test_gui_propunere.py` (`StareGrinda`).
- Regula: orice schimbare de motor → test nou + rularea suitei întregi.

## 6. Verificarea pe proiectul real (cum se face)

Folderele `verificare_*/` sunt **ignorate de git** (rapoarte și schițe mari). Cu ETABS deschis pe model:

```powershell
python -m beam_calculator proiect nou verificare_X/proiect.grinzi
python -m beam_calculator etabs importa verificare_X/proiect.grinzi E3 --toate
python -m beam_calculator armeaza verificare_X/proiect.grinzi --de-la-zero --jurnal --json > verificare_X/armeaza.json
python -m beam_calculator schita verificare_X/proiect.grinzi --etaj E3 -o verificare_X/schite --vederi auto deschideri
python -m beam_calculator raport verificare_X/proiect.grinzi --etaj E3 -o verificare_X/raport_E3.pdf
```

Redistribuirile pe verticală au nevoie de etajele vecine (±2) importate.

Ultima verificare (22.12.2026, tot modelul, 437 de grinzi, cu armarea existentă):

| Momentul pe reazem | Nu trec | După propunerea de armare |
|---|---|---|
| din nod | 13 | 13 |
| de la față | 39 | 13 |
| maxim | 38 | 13 |

Cele 13: B130 + B71 (E3–E6, E8), B77 + B126 (E4–E6), B127 + B134 (E5, E6), B270 + B253 + B251 (E4–E6). La fiecare rămâne
**o deschidere scurtă** (lumina 2.80 – 2.85 m), unde V din capacitate, 474 – 669 kN, depășește cel mai puternic etrier
permis de reguli: Φ12/100 cu 2 ramuri. Redistribuirile nu le rezolvă. Sunt cazul de test pentru forța tăietoare.

Algoritmul comparat cu normativele și cu un calcul independent: [docs/audit_calcul.md](docs/audit_calcul.md).

## 7. Convenții de lucru folosite până acum

- Modificările repetate se fac prin scripturi Python cu înlocuiri exacte (`assert s.count(vechi) == 1`); restul, direct.
- `PYTHONIOENCODING=utf-8` la orice rulare care tipărește text românesc (altfel `UnicodeEncodeError` în consola
  Windows).
- Mesajele de commit: titlu scurt, în română, corp opțional, rândul `Co-Authored-By`.
- Documentația se actualizează odată cu codul (`docs/*.md`), în română.
- Deciziile de calcul i se explică utilizatorului scurt, pe un exemplu cu cifre din modelul lui, fără jargon.
- Unitățile în cod: mm, N/mm², kN, kNm; lungimile grinzilor în m.

## 8. Probleme cunoscute și ce urmează

**Cunoscute (minore):**
- Interfața veche: săgeata lungă reazem → reazem poate traversa eticheta ΔM a altui reazem; vederea „În plan” devine
  aglomerată când un etaj are multe transferuri.
- M_Rd neglijează armătura comprimată: acoperitor la încovoiere, dar V din capacitate iese în medie cu 1.4 % mai mic (cel mult 8.9 %).
- CR 2-1-1.1/2022 nu a putut fi consultat; criteriul grinzii de cuplare e cel transmis de utilizator.
- Ținta din ordinea automată își ia capacitatea din profile (`rearmata=True`); în general, MRd din calcul și MRd
  estimat de motor pot diferi puțin (d efectiv, rotunjiri) – la diferențe mici apar re-încercări.
- Importul din ETABS cere ETABS pornit cu modelul analizat; fără el comenzile `etabs …` dau eroare (cod 1).

**Idei pentru pașii următori (de confirmat cu utilizatorul înainte):**
1. Cele 13 grinzi cu deschideri scurte: ce etrieri acceptă acolo (4 ramuri, alt diametru) sau dacă le armează manual.
2. Confirmarea că interfața nouă o înlocuiește pe cea veche, apoi scoaterea lui `gui/` și aducerea în `main`.
3. Plan de armare pe etaj (toate grinzile pe planul etajului, cu armarea în text).
4. Extragerea cantităților de armătură (kg pe grindă / etaj).

## 9. Starea git

- `origin` = `github.com/teoscintei16/beam_calculator`. `main` este la 06.12.2026; tot ce e mai nou stă pe
  `feature/interfata-noua`, pornită din `test/fluxuri-etabs-live`.
- Ramurile `backup/…` păstrează variante mai vechi ale lui `main`.
- Utilizatorul folosește doar push / pull: lucrul nou pe o ramură `feature/…`, apoi adus în `main` doar la cererea lui.
- Ignorate: `API ETABS/` (documentația API, licențiată, locală), `verificare_*/`, `instalare/iesire/`, `interfata/node_modules/`,
  `*.bak`, cache-uri.
- `Algoritm grinzi simple.docx` e originalul utilizatorului; `Algoritm_grinzi_simple.md` e versiunea folosită în cod
  și în raport.
