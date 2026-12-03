# Grinzi continue

| | |
|---|---|
| **Stare** | Implementat 03.12.2026, ramura `feature/grinzi-continue`; verificat pe modelul real (etajul P). |
| **Cod** | `beam_calculator/etabs/continuitate/` (copiat din etabs-beam-extract), `beam_calculator/etabs/lanturi.py` (legătura cu calculul), `beam_calculator/gui/schita.py`, `beam_calculator/gui/panou_lant.py` |
| **Teste** | `tests/test_continuitate_lanturi.py`, `tests/test_continuitate_export.py` (copiate), `tests/test_lanturi.py` |

## 1. Detecția

Copiată din [etabs-beam-extract](https://github.com/teoscintei16/etabs-beam-extract), commit `04e880f`. Conform convenției proiectelor, codul comun se copiază ca fiecare proiect să funcționeze separat. Ce s-a schimbat față de sursă e listat în `beam_calculator/etabs/continuitate/__init__.py`.

- Geometria se citește din tabele ETABS (`GetAllFrames` + tabele în bloc): **~11 s** pe modelul de test (2145 bare, 1297 pereți). Detecția propriu-zisă durează 0.1 s. Interfața citește geometria o singură dată pe conexiune.
- Lanț = bare coliniare (±10°) legate în noduri, fără articulații; continuitatea nu se întrerupe la schimbarea secțiunii. Porțiunile peste pereți lungi (> 0.80 m) nu au continuitate.
- Reazeme: stâlp, perete, stâlp + perete, reazem, grindă (grinda care se termină pe altă grindă de înălțime mai mare / egală). Deschiderile sunt între reazeme, axă la axă; console la capete fără reazem.
- Zona rigidă din detecție: jumătate din dimensiunea stâlpului paralelă cu grinda; porțiunea peste perete.

### Corecție față de sursă

`column_half_extent` inversa axele stâlpului. În ETABS, **adâncimea T3 e pe axa locală 2** și lățimea T2 pe axa locală 3. Verificat pe modelul real: la B57 / P (stâlp ST40x120 rotit 90°) ETABS are end offset 0.20 m; sursa dădea 0.60 m, acum 0.20 m. Pe lanțul B32 + B594 + B593 / P zonele rigide din detecție coincid acum cu ETABS (0.60 m). **Aceeași corecție trebuie făcută și în etabs-beam-extract.**

## 2. Lanț manual

`lant_din_bare(ml, bare)`: barele alese de utilizator, în orice ordine, trebuie să fie grinzi coliniare, legate cap la cap, pe același etaj; altfel eroare cu grupurile găsite. Reazemele se determină față de tot modelul, ca la detecția automată. Sensul lanțului este același ca la detecție (de la x, y mic la mare), deci un lanț manual identic are același id.

## 3. Eforturi pe deschidere

`citeste_deschidere(sap, ml, lant, index, setari)` → `DateEtabs`, ca la o grindă simplă:

- se citesc rândurile `FrameForce` ale tuturor barelor deschiderii și se mută în abscisa deschiderii (de la începutul ei, în sensul lanțului);
- o bară parcursă J → I (`reversed`) are stațiile numărate invers și **V2 cu semn opus**; M3 își păstrează semnul;
- capetele = prima și ultima stație ETABS, câmpul = stația cea mai apropiată de $L/2$ (D3); $L$ = deschiderea axă la axă (D2);
- secțiunea și DC: de la prima bară; avertizare dacă secțiunea se schimbă în deschidere sau DC diferă;
- **zona rigidă**: se compară ETABS (`GetEndLengthOffset`) cu detecția; dacă diferă cu peste 1 cm apare avertizare. Eforturile rămân cele din stațiile ETABS.

Verificat: pentru grinzi cu o singură bară (B9 / P, B57 / P) rezultatul e identic cu `citeste_grinda`.

## 4. Schița

`ScenaEtaj(ml, etaj)`: grinzile etajului (linii cu etichete), stâlpii (dreptunghiuri cu T3 pe axa locală 2), pereții (dreptunghiuri cu grosimea lor), în metri, cu Y în sus. Folosită de fereastră și de `exporta_schita(ml, etaj, cale, lanturi, selectie, lant)` → PNG / SVG fără fereastră (e nevoie de o `QApplication`; fără ecran: `QT_QPA_PLATFORM=offscreen`). Exportul e gândit și pentru CLI-ul pentru AI, ca să-i arate utilizatorului lanțurile.

## 5. De făcut

- Redistribuirea momentelor pe reazeme și armarea cu continuitate folosesc lanțurile (`Chain.spans`, `Chain.supports`).
- CLI-ul pentru AI (ramura `feature/cli-ai`): comenzi pentru lanțuri și export al schiței.
- Citirea geometriei (~11 s) blochează interfața; se poate muta pe un fir separat dacă devine supărătoare.
