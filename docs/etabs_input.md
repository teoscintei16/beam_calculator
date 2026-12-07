# Faza 2 – furnizorul de input din ETABS

| | |
|---|---|
| **Stare** | Implementat și testat pe un ETABS simulat (`tests/etabs_simulat.py`) și pe un model real în ETABS 22.1.0 (grinda B9 / E8), 03.12.2026. |
| **Cod** | `beam_calculator/etabs/` – `conexiune.py`, `citire.py`, `furnizor.py`, `__main__.py` |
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
| Starea ETABS | selecția de **ieșire API** (salvată și restaurată) | schimbă selecția de **afișare** din interfață (salvată și restaurată) |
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
| DC | dacă `DesignConcrete.GetCode` = „Eurocode 2-2004”: `Eurocode_2_2004.GetOverwrite(nume, 1)` → 1 DCH, 2 DCM, 3 DCL; la „Program Determined” / „Secondary” se cere manual | A / M |
| $M_{max}$, $M_{min}$ la capete | `Results.FrameForce` pe combinația seismică (implicit `ENVE`); pe fiecare stație max/min dintre rândurile `Max`/`Min` | A |
| $V_G$ la capete | `Results.FrameForce` pe combinația gravitațională (implicit `GS`) → `V2` | A |
| $M_{max,câmp}$ | stația cea mai apropiată de $L/2$ → M3 maxim din înfășurătoarea seismică; intră în $M_{Ed,jos}$. Rândurile ETABS pe element sunt afișate pentru verificare | A |
| armare, etrieri, $c_{inf}$, $c_{sup}$, $e$, $\gamma_{Rd}$ | nu există în ETABS | M |

Verificări: combinațiile trebuie să existe (altfel eroare cu lista combinațiilor din model); avertizare dacă cea seismică nu e de tip Envelope (`RespCombo.GetTypeCombo`) sau dacă cea gravitațională are mai multe valori pe stație.

## 4. Decizii (03.12.2026)

| # | Decizie |
|---|---|
| D1 | Numele combinațiilor sunt parametri (`SetariEtabs`), implicit `ENVE` și `GS`. |
| D2 | $L$ = lungimea dintre nodurile grinzii (nu lumina), cu posibilitate de suprascriere manuală. |
| D3 | Momentele și forțele tăietoare se iau la **prima și ultima stație** a obiectului; câmpul la stația cea mai apropiată de mijloc. |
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

Rămase de verificat: o grindă cu DC „Program Determined”, timpul pe mai multe grinzi.
