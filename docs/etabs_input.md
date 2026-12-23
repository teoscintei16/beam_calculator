# Faza 2 – furnizorul de input din ETABS

| | |
|---|---|
| **Stare** | Implementat și testat pe un ETABS simulat (`tests/etabs_simulat.py`) și pe un model real în ETABS 22.1.0 (grinda B9 / E8), 03.12.2026. |
| **Cod** | `beam_calculator/etabs/` – `conexiune.py`, `instante.py`, `citire.py`, `eforturi.py`, `combinatii.py`, `amprenta.py`, `furnizor.py`, `lanturi.py`, `__main__.py`; operațiile aplicației: `aplicatie/operatii/etabs.py` |
| **Surse** | `CSI API ETABS v1.chm` din ETABS 22 (și copia din `API ETABS/`); repo-ul `etabs-check` pentru tiparele verificate pe ETABS real (atașare, `ok()`, unități temporare, numele tabelelor). |

---

## 1. Fluxul

1. Inginerul alege grinda după **etichetă și etaj** (ex. `B12`, `Story3`).
2. `citeste_grinda(sap, eticheta, etaj, setari)` extrage din ETABS-ul deschis **doar ce variază de la o grindă la alta** (geometrie, secțiune, eforturi, DC) → `DateEtabs`, cu **sursa** fiecărei valori și cu avertizări.
3. Inginerul completează restul → `DateManuale`: **materialele** (clasa betonului, $f_{yk}$ și $f_{yd}$), armare, etrieri, acoperiri, $e$, $\gamma_{Rd}$; opțional suprascrie $L$ și DC.
4. `date_grinda(etabs, manual)` → `DateGrinda`, intrarea nucleului de calcul. Valorile manuale au prioritate.

Test rapid pe ETABS-ul deschis:

```powershell
python -m beam_calculator.etabs B12 Story3 --enve ENVE --gs GS
```

## 2. De ce apeluri directe și nu tabele

Pentru o grindă aleasă după etichetă, apelurile API directe sunt mai rapide și mai precise decât tabelele:

| | Apeluri directe (ales) | Tabele (`DatabaseTables`) |
|---|---|---|
| Eforturi | `Results.FrameForce(nume, ObjectElm)` – doar grinda cerută | „Element Forces - Beams” exportă toate grinzile din model pentru combinația aleasă; lent pe modele mari (observat și în etabs-check) |
| Proprietăți | ~12 apeluri mici pentru o grindă | fiecare tabel aduce tot modelul |
| Starea ETABS | selecția de **ieșire API**, care în ETABS 22 se adaugă și la cea de **afișare** (ambele salvate și restaurate) | schimbă selecția de **afișare** din interfață (salvată și restaurată) |
| Mai multe grinzi | `FrameForce` acceptă și un grup (`GroupElm`) sau selecția curentă (`SelectionElm`) – tot un singur apel | un apel |

Tabelele rămân utile mai târziu, la citirea în bloc a întregului model (de exemplu pentru engine-ul de armare cu continuitate), cum face `etabs-check`.

## 3. Ce se extrage

Unități API: kN, m (setate temporar, apoi restaurate); transformate în mm și N/mm².

| Intrare | Sursă ETABS | |
|---|---|---|
| nume unic | `FrameObj.GetNameFromLabel(eticheta, etaj)` | A |
| verificare „e grindă” | `FrameObj.GetDesignOrientation` = 2 | A |
| $b$, $h$ | `FrameObj.GetSection` → `PropFrame.GetTypeOAPI` = 8 (Rectangular) → `PropFrame.GetRectangle` (T2, T3) – din proprietățile secțiunii, **nu din nume** | A |
| $L$ | `FrameObj.GetPoints` + `PointObj.GetCoordCartesian` → distanța între nodurile I–J (D2) | A, suprascriere manuală |
| zone rigide | `FrameObj.GetEndLengthOffset` → lungimile la I și J (automate sau impuse); avertizare dacă există | A (info) |
| clasa betonului, $f_{yk}$, $f_{yd}$ | nu se citesc din ETABS (D6) | M |
| DC | dacă `DesignConcrete.GetCode` = „Eurocode 2-2004”: `Eurocode_2_2004.GetOverwrite(nume, 1)` → 1 DCH, 2 DCM, 3 DCL; la „Program Determined” / „Secondary” se presupune clasa aleasă (secțiunea 6), cu avertizare | A / M |
| $M_{max}$, $M_{min}$ la capete | `Results.FrameForce` pe combinația seismică (implicit `ENVE`); pe fiecare stație max/min dintre rândurile `Max`/`Min` | A |
| $V_G$ la capete | `Results.FrameForce` pe combinația gravitațională (implicit `GS`) → `V2` | A |
| $M_{max,câmp}$ | stația cea mai apropiată de $L/2$ → M3 maxim din înfășurătoarea seismică; intră în $M_{Ed,jos}$. Rândurile ETABS pe element sunt afișate pentru verificare | A |
| armare, etrieri, $c_{inf}$, $c_{sup}$, $e$, $\gamma_{Rd}$ | nu există în ETABS | M |

Verificări: combinațiile trebuie să existe (altfel eroare cu lista combinațiilor din model); avertizare dacă cea seismică e una singură și nu e de tip Envelope (`RespCombo.GetTypeCombo`) sau dacă cea gravitațională are mai multe valori pe stație.

## 3a. Momentul pe reazem: din nod, de la față sau maxim

Bara ETABS se termină în nod, adică în axul stâlpului sau în interiorul peretelui. Alegerea (`Proiect.eforturi_reazem`,
setarea **ETABS → Momentul pe reazem**, `proiect reazeme` în CLI) hotărăște ce intră în calcul:

| Alegerea | $M_{max}$, $M_{min}$, $V_G$ pe reazem |
|---|---|
| `nod` | valorile de la prima și ultima stație |
| `fata` | valorile de la fața reazemului (EN 1992-1-1, 5.3.2.2 (3)), interpolate între stații, în elementul dinspre deschidere |
| `maxim` | pe fiecare efort, cea mai mare dintre cele două (implicit la proiectele noi) |

- Fața reazemului este la distanța găsită de detecția reazemelor (jumătatea stâlpului, marginea peretelui).
- La fața peretelui forța tăietoare are un salt: valoarea din perete nu se folosește.
- Citirea păstrează toate trei seturile (`DateEtabs.pe_reazem`), deci alegerea se schimbă și cu ETABS închis.
- Valorile introduse manual rămân. Pachetele de niveluri urmează grinzile din care sunt făcute.
- Un proiect mai vechi rămâne pe `nod`. Ca să treacă pe altă alegere, grinzile lui trebuie recitite o dată.
- Cu `nod`, o atenționare arată reazemele unde momentul de la față e mai mare decât cel folosit.

Odată cu momentul se păstrează și forța tăietoare din aceleași combinații (`intrari["V_calcul"]`), pentru comparația cu
capacitatea etrierilor (`avertizari.taiere_din_calcul`).

## 4. Decizii (03.12.2026)

| # | Decizie |
|---|---|
| D1 | Numele combinațiilor sunt parametri (`SetariEtabs`), implicit `ENVE` și `GS`. |
| D2 | $L$ = lungimea dintre nodurile grinzii (nu lumina), cu posibilitate de suprascriere manuală. |
| D3 | Momentele și forțele tăietoare de pe reazeme se iau **din nod** (prima și ultima stație a obiectului), **de la fața reazemului** sau ca **maxim** al celor două, după alegerea din proiect (22.12.2026; până atunci, numai din nod). Câmpul e la stația interioară cu $M_3$ maxim. |
| D4 | Armarea o introduce inginerul. Un engine de armare automată, cu continuitatea grinzilor, vine ulterior. |
| D5 | Grinda se alege după etichetă + etaj. |
| D6 | Din ETABS se iau doar mărimile care variază pe grindă (geometrie, secțiune, eforturi, DC). Materialele – clasa betonului, $f_{yk}$, $f_{yd}$ – le introduce inginerul (materialele din modele sunt adesea modificate pentru analiză: „0.5*C35/45”, armătură cu $F_y$ = 435). |

## 5. Verificat pe un model real (ETABS 22.1.0, 03.12.2026)

Grinzile B9 / E8 (obiect 496, GR40X55, $L$ = 5.70 m) și B57 / P (obiect 752, GR40X55, $L$ = 7.70 m), combinațiile `124.T1_ENVE SEISM + GRAV` și `900.GS`:

| # | Punct | Rezultat |
|---|---|---|
| 1 | Forma listelor comtypes (`GetRectangle`, `GetRebarBeam`, `GetOverwrite`, `FrameForce`) | Corectă, ordinea din documentație. |
| 2 | `Get/SetOptionMultiValuedCombo` | **Întorc cod 1 (nesuportat) în ETABS 22**, dar `FrameForce` dă oricum rândurile `Max`/`Min` pentru înfășurători. Opțiunea se setează acum doar dacă versiunea o suportă. |
| 3 | Prima și ultima stație | B9 / E8: 0 și $L$ (fără zone rigide). B57 / P: zonă rigidă automată 0.20 m la J → stațiile 0…7.50 m, $L$ = 7.70 m între noduri; eforturile de la J sunt la fața reazemului. Programul afișează zonele rigide și avertizează. |
| 4 | Semnul M3, sensul V2 | M3 negativ pe reazeme (întinde fibra de sus), V2 negativ la I și pozitiv la J – aceeași convenție ca exemplul E8. |
| 5 | DC din `GetOverwrite(nume, 1)` | DCH (setat explicit). |
| 6 | Starea ETABS după citire | Unitățile (9) și selecția de ieșire (`900.GS`) rămân neschimbate. |
| 7 | Timp | 0.05 s pentru o grindă. |

Observații din model:

- **Obiectul e împărțit în elemente** acolo unde reazemă grinzile secundare. În acele stații `FrameForce` dă două rânduri (capătul elementului din stânga și începutul celui din dreapta), cu V2 diferit din cauza forței concentrate. Capetele 0 și $L$ au un singur rând; în câmp se ia V2 maxim în valoare absolută, fără avertizare.
- Materialele modelului sunt adaptate analizei („0.5*C35/45”, armătură „Rebar (calcul sectional)” cu $F_y$ = 435 = $f_{yd}$) – de aici decizia D6.
- **Câmpul**: la B57 momentul din câmp (165.9 kNm) e mult mai mare decât $M_{max}$ la capete (−67.4 / −54.7 kNm). Algoritmul a fost completat: $M_{Ed,jos} = \max(|M_{max,0}|, |M_{max,L}|, |M_{max,câmp}|)$; la B9 / E8 guvernează în continuare reazemul (302.2 kNm față de 101.4 în câmp).
- Numele combinațiilor conțin spații și prefixe numerice (`904.ENVE GRAV`), deci se dau între ghilimele în linia de comandă. `904.ENVE GRAV` e înfășurătoarea gravitațională; pentru $M_{max}$/$M_{min}$ la capete trebuie înfășurătoarea seismică. Dacă modelul nu are una doar din seism (ex. „BIG ENVE” cuprinde și combinațiile gravitaționale), se dă lista combinațiilor seismice separate prin „;” și înfășurătoarea se face în program (max / min pe fiecare stație, din toate combinațiile listate).

Rămasă de verificat: o grindă cu DC „Program Determined”.

## 6. Citirea mai multor grinzi

**Instanțele** (`instante.py`): procesele `ETABS.exe` cu PID, versiune, titlul ferestrei și numele modelului din titlu,
prin Win32, fără COM. Titlul nu conține folderul și de obicei nici extensia; calea completă se știe după conectare
(`GetModelFilename`). Conectarea pe PID trece prin `cHelper.GetObjectProcess`; un proces închis dă o eroare clară.

**Eforturile** (`eforturi.py`): `CititorEforturi` este o sesiune (`with`). Salvează o dată unitățile, selecția de ieșire
și selecția de afișare, selectează fiecare combinație o singură dată, ține rezultatele în memorie și restaurează totul
la sfârșit, inclusiv la eroare sau la oprire. `preincarca(bare, combinații, progres)` citește dinainte tot ce trebuie.
`grinda_din_lant`, `citeste_deschidere`, `reciteste_grinda` și `citeste_grinda` primesc opțional sesiunea; fără ea își
deschid una proprie. Selecția de afișare: ETABS 22 completează lista cu nume goale și întoarce cod 1 când nu e nimic
selectat, deci se păstrează numele nevide, iar codul se ignoră.

Din aceleași citiri rămâne în `etabs["infasuratoare_M"]` înfășurătoarea momentelor din combinația seismică, ca
(x relativ 0…1, M_max, M_min) pe toată deschiderea, la import și la recitire. Servește numai la desenul diagramelor;
calculul folosește în continuare cele trei secțiuni. Proiectele mai vechi nu o au până la recitire.

**Combinațiile** (`combinatii.py`): `seismice_lipsa` întoarce combinațiile seismice ale modelului pe care selecția nu le
cuprinde; înfășurătorile se desfac recursiv, iar o componentă cu alt factor decât 1 nu contează ca acoperită. Pentru M
se poate da o listă „A; B; C”: programul ia maximul și minimul pe fiecare stație din toate. Pentru V_G rămâne o
singură combinație. Pe modelul real, `906.ENVE TOT` nu cuprinde combinațiile 25, 40, 41 și 56 (seism 100 % + 30 %).

**Clasa de ductilitate**: barele „Secondary”, „Program Determined” sau fără clasă primesc clasa din
`SetariEtabs.ductilitate_implicita` (DCH dacă nu se alege). Presupusă de program, deschiderea are atenționarea „S-a presupus DCH: verific-o”; aleasă la citire
sau păstrată din proiect, are numai o notă informativă.
Valoarea presupusă rămâne în `etabs["ductilitate_presupusa"]`. La recitire, clasa introdusă de utilizator se păstrează.

**Amprenta modelului** (`amprenta.py`): cale, dimensiune și data fișierului, starea analizei, numărul de puncte, bare și
plăci, lista combinațiilor și toate barele (secțiune, etaj, noduri, coordonate). Cât timp nu se schimbă, geometria
citită se refolosește. **Nu detectează**, dacă modelul nu a fost salvat după modificare:

- dimensiunile unei secțiuni schimbate sub același nume;
- plăci sau pereți mutați ori cu altă proprietate, dacă numărul lor rămâne același;
- componența sau factorii unei combinații, dacă numele rămân aceleași;
- clasa de ductilitate și zonele rigide – acestea se citesc oricum la fiecare import.

Eforturile nu se păstrează între două importuri, deci sunt mereu cele din model. „Păstrează geometria citită” se poate
opri din Setări.

**Timpi** (model real, 2154 de bare, etajul E3, 34 de grinzi / 46 de bare, două combinații): citirea grinzilor 5.8 s
înainte, 3.0 s acum, din care eforturile 1.5 s; amprenta 0.1 s; prima conectare ~4 s, reconectarea la același model 0.05 s.
