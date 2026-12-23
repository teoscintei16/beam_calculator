# Grinzi continue

| | |
|---|---|
| **Stare** | Implementat 03.12.2026, ramura `feature/grinzi-continue`; verificat pe modelul real (etajul P). |
| **Cod** | `beam_calculator/etabs/continuitate/` (copiat din etabs-beam-extract), `beam_calculator/etabs/lanturi.py` (legătura cu calculul), `beam_calculator/gui/schita.py`, `beam_calculator/gui/panou_lant.py` |
| **Teste** | `tests/test_continuitate_lanturi.py`, `tests/test_continuitate_export.py` (copiate), `tests/test_lanturi.py` |

## 1. Detecția

Copiată din [etabs-beam-extract](https://github.com/teoscintei16/etabs-beam-extract), commit `04e880f`. Conform convenției proiectelor, codul comun se copiază ca fiecare proiect să funcționeze separat. Ce s-a schimbat față de sursă e listat în `beam_calculator/etabs/continuitate/__init__.py`.

- Geometria se citește din tabele ETABS (`GetAllFrames` + tabele în bloc): **~1 s** pe modelul de test (2145 bare, 1297 pereți). Pereții se iau din tabelele de obiecte („Wall Object Connectivity” + „Point Object Connectivity”), nu din rețeaua de elemente finite (164 000 de elemente, ~9 s); pe modelul de test lanțurile rezultate sunt identice (520). Detecția propriu-zisă durează 0.1 s.
- Lanț = bare legate în noduri, fără articulații, sub un unghi de **cel mult ±45°** (regula de aur: peste 45° nu sunt niciodată continue; sub 45° se acceptă clădirile curbe). La un nod cu mai multe bare se leagă perechea cea mai coliniară. Continuitatea nu se întrerupe la schimbarea secțiunii.
- **Pereți**: un perete în planul grinzii mai lung de 0.80 m e reazem de tip perete, iar porțiunea de grindă de peste el e zonă rigidă, nu deschidere. Între două grinzi, un perete de cel mult **3.00 m** (reglabil în interfață, „Perete traversat ≤”) **nu rupe continuitatea**: armarea trece prin perete (de exemplu B28 + B47 „dummy40” + B48 pe P, perete de 1.80 m). Un perete mai lung desparte grinzile. Porțiunile de grindă de la capete aflate în întregime peste un perete lung rămân în afara lanțului. Pe lanțurile curbe, zonele de perete se calculează pe fiecare porțiune dreaptă (±10°).
- Reazeme: stâlp, perete, stâlp + perete, reazem, grindă (grinda care se termină pe altă grindă de înălțime mai mare / egală). Deschiderile sunt între reazeme, axă la axă; console la capete fără reazem.
- Zona rigidă din detecție: jumătate din dimensiunea stâlpului paralelă cu grinda; porțiunea peste perete.

### Corecție față de sursă

`column_half_extent` inversa axele stâlpului. În ETABS, **adâncimea T3 e pe axa locală 2** și lățimea T2 pe axa locală 3. Verificat pe modelul real: la B57 / P (stâlp ST40x120 rotit 90°) ETABS are end offset 0.20 m; sursa dădea 0.60 m, acum 0.20 m. Pe lanțul B32 + B594 + B593 / P zonele rigide din detecție coincid acum cu ETABS (0.60 m). **Aceeași corecție trebuie făcută și în etabs-beam-extract.**

## 2. Lanț manual

`lant_din_bare(ml, bare)`: barele alese de utilizator, în orice ordine, trebuie să fie grinzi legate cap la cap (sub cel mult ±45°), pe același etaj; altfel eroare cu grupurile găsite. Două grinzi despărțite de un perete se leagă automat prin bara de peste perete (grindă sau centură „dummy”), dacă peretele nu depășește limita; altfel eroare cu lungimea peretelui. Reazemele se determină față de tot modelul, ca la detecția automată. Sensul lanțului este același ca la detecție (de la x, y mic la mare), deci un lanț manual identic are același id.

### Lanț compus forțat

Cu `lant_din_bare(ml, bare, fortat=True)` (folosit de interfață și de regulile pe etichete), o alegere care nu trece verificările de mai sus **nu mai e refuzată**: barele se împart în grupuri legate (rupte la unghiuri peste limită, la pereți prea lungi sau între bare nelegate), grupurile se orientează și se ordonează pe direcția principală, apoi se pun cap la cap. Golurile dintre grupuri se păstrează în abscisele deschiderilor (`s0`). Lanțul are `forced = True`, iar avertizările încep cu „Grindă compusă forțat: {motivul}”, urmate de „Grupuri puse cap la cap: …” și „Gol de X m înainte de …”. Interfața le arată cu culoarea de atenționare în panoul de selecție și în antetul grinzii. Rămân erori: barele de pe etaje diferite și barele care nu sunt grinzi.

### Bare ignorate

`ModelLanturi.ignorate` (implicit `["dummy*"]`, editabil în interfață): șabloane `fnmatch`, fără diferență între litere mari și mici, potrivite cu **secțiunea sau eticheta** barei (`ignorata(bara)`). În modelul real, B47 și B167 pe P au secțiunea `dummy40` (823 de bare `dummy40`, 45 `dummy30`). O bară ignorată:

- rămâne în lanț ca legătură (de exemplu centura de peste un perete), deci B28 + B48 se leagă tot prin B47;
- nu e deschidere de calcul: `deschideri_de_calcul(ml, lant)` le sare pe deschiderile formate numai din bare ignorate; o deschidere mixtă folosește eticheta, secțiunea și DC ale barelor reale și primește avertizare;
- nu se poate alege în modul manual și apare punctată în schiță; lanțurile formate numai din bare ignorate nu apar;
- titlul lanțului le arată separat: `ml.titlu(lant)` → „B28 + B48 (legate prin B47)”.

`grinda_din_lant(sap, ml, lant, setari, materiale)` dă grinda de proiect (`beam_calculator.proiect.GrindaProiect`) cu toate deschiderile de calcul citite din ETABS; `reciteste_grinda` o actualizează păstrând armarea. Vezi [proiect.md](proiect.md).

### Reguli pe etichete

Etichetele se păstrează de la un etaj la altul (numele unice diferă). Un lanț stabilit pe un etaj se poate salva ca **regulă** (etichetele alese, de exemplu `B28, B48`): pe orice etaj unde există aceleași etichete și formează o grindă continuă, lanțul se compune la fel (`lant_din_etichete`, `etaje_regula`). `lanturi_etaj(ml, etaj, reguli)` dă întâi lanțurile din reguli, apoi pe cele detectate care nu le folosesc barele. Interfața salvează regulile pe fișierul modelului și în proiect; barele ignorate nu intră în reguli.

## 3. Eforturi pe deschidere

`citeste_deschidere(sap, ml, lant, index, setari)` → `DateEtabs`, ca la o grindă simplă:

- se citesc rândurile `FrameForce` ale tuturor barelor deschiderii și se mută în abscisa deschiderii (de la începutul ei, în sensul lanțului);
- o bară parcursă J → I (`reversed`) are stațiile numărate invers și **V2 cu semn opus**; M3 își păstrează semnul;
- capetele = prima și ultima stație ETABS, fața reazemului sau maximul lor, după alegerea proiectului (D3, `etabs_input.md`, 3a); câmpul = stația interioară cu $M_3$ maxim; $L$ = deschiderea axă la axă (D2);
- secțiunea și DC: de la prima bară; avertizare dacă secțiunea se schimbă în deschidere sau DC diferă;
- **zona rigidă**: se compară ETABS (`GetEndLengthOffset`) cu detecția; dacă diferă cu peste 1 cm apare avertizare. Eforturile rămân cele din stațiile ETABS.

Verificat: pentru grinzi cu o singură bară (B9 / P, B57 / P) rezultatul e identic cu `citeste_grinda`.

## 4. Schița

`ScenaEtaj(ml, etaj)`: grinzile etajului (linii cu etichete), stâlpii (dreptunghiuri cu T3 pe axa locală 2), pereții (dreptunghiuri cu grosimea lor), în metri, cu Y în sus. Folosită de fereastră și de `exporta_schita(ml, etaj, cale, lanturi, selectie, lant)` → PNG / SVG fără fereastră (e nevoie de o `QApplication`; fără ecran: `QT_QPA_PLATFORM=offscreen`). Exportul e folosit și de CLI (`etabs schita`, vezi [cli.md](cli.md)), ca să-i arate utilizatorului lanțurile.

## 5. De făcut

- Redistribuirea momentelor pe reazeme și armarea cu continuitate folosesc lanțurile (`Chain.spans`, `Chain.supports`).
- ~~CLI-ul pentru lanțuri și export al schiței~~: făcut, vezi [cli.md](cli.md) (`etabs lanturi`, `etabs schita`, `etabs importa`).
- **Corecția axelor stâlpului** trebuie dusă și în etabs-beam-extract.
