# Faza 2 – furnizorul de input din ETABS

| | |
|---|---|
| **Stare** | Implementat și testat pe un ETABS **simulat** (`tests/etabs_simulat.py`), 03.12.2026. **Netestat încă pe un model real.** |
| **Cod** | `beam_calculator/etabs/` – `conexiune.py`, `citire.py`, `furnizor.py`, `__main__.py` |
| **Surse** | `CSI API ETABS v1.chm` din ETABS 22 (și copia din `API ETABS/`); repo-ul `etabs-check` pentru tiparele verificate pe ETABS real (atașare, `ok()`, unități temporare, numele tabelelor). |

---

## 1. Fluxul

1. Inginerul alege grinda după **etichetă și etaj** (ex. `B12`, `Story3`).
2. `citeste_grinda(sap, eticheta, etaj, setari)` extrage din ETABS-ul deschis tot ce se poate → `DateEtabs`, cu **sursa** fiecărei valori și cu avertizări.
3. Inginerul completează restul → `DateManuale` (armare, etrieri, acoperiri, $e$, $\gamma_{Rd}$; opțional suprascrie $L$, DC, clasa betonului, oțelul).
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
| $b$, $h$ | `FrameObj.GetSection` → `PropFrame.GetTypeOAPI` = 8 (Rectangular) → `PropFrame.GetRectangle` (T2, T3) | A |
| $L$ | `FrameObj.GetPoints` + `PointObj.GetCoordCartesian` → distanța între nodurile I–J (D2) | A, suprascriere manuală |
| clasa betonului | material secțiune → `PropMaterial.GetMaterial` (= Concrete) → `GetOConcrete_1` → $f_{ck}$ → clasa (±0.5 N/mm²); avertizare dacă numele materialului sugerează altă clasă | A |
| $f_{yk}$ | `PropFrame.GetRebarBeam` → materialul longitudinal → `PropMaterial.GetORebar_1` → `Fy`. B500 → $f_{yd}$ = 435, ca în algoritm. Dacă lipsește: B500 + avertizare | A |
| DC | dacă `DesignConcrete.GetCode` = „Eurocode 2-2004”: `Eurocode_2_2004.GetOverwrite(nume, 1)` → 1 DCH, 2 DCM, 3 DCL; la „Program Determined” / „Secondary” se cere manual | A / M |
| $M_{max}$, $M_{min}$ la capete | `Results.FrameForce` pe combinația seismică (implicit `ENVE`); pe fiecare stație max/min dintre rândurile `Max`/`Min` | A |
| $V_G$ la capete | `Results.FrameForce` pe combinația gravitațională (implicit `GS`) → `V2` | A |
| eforturi în câmp | stația cea mai apropiată de $L/2$ (informativ; algoritmul nu le folosește încă) | A |
| acoperirea ETABS | `GetRebarBeam` → `CoverTop`/`CoverBot`, **la centrul armăturii** – doar informativ, nu e $c_{inf}$/$c_{sup}$ | A (info) |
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

## 5. De verificat pe un model real

1. **Apelurile prin comtypes**: forma exactă a listelor întoarse (`GetRectangle`, `GetRebarBeam`, `GetOverwrite`, `FrameForce`). Ordinea e luată din documentație; o eroare de index apare imediat la primul test.
2. **`SetOptionMultiValuedCombo(1)`**: metoda nu e documentată; presupunem 1 = envelopes (ca în SAP2000). De confirmat că `FrameForce` pe `ENVE` întoarce rânduri `Max`/`Min` pe fiecare stație.
3. **Prima și ultima stație** când grinda are end offsets: e 0 / L sau fața reazemului? Comanda de test afișează stațiile.
4. **Semnul** lui M3 (pozitiv = întinde fibra de jos) și sensul I → J față de „stânga / dreapta” din planuri.
5. Ce dă `GetOverwrite(nume, 1)` pe grinzile voastre (DC setat sau „Program Determined”).
6. Selecția de ieșire și unitățile ETABS rămân cum erau după citire.
7. Timpul de citire pe un model mare.
