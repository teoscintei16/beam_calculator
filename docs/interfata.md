# Interfața grafică (PySide6)

| | |
|---|---|
| **Pornire** | `python -m beam_calculator.gui` |
| **Cod** | `beam_calculator/gui/` – `fereastra.py` (fereastra și legătura cu ETABS), `formular.py` (datele de intrare), `rezultate.py` (sumarul HTML), `widgeturi.py` (câmpuri comune) |
| **Teste** | `tests/test_gui.py`, fără ecran (`QT_QPA_PLATFORM=offscreen`), pe ETABS-ul simulat |

## Fluxul

1. **Conectează la ETABS** – se atașează la instanța deschisă și citește etajele și combinațiile. Lista „Înfășurătoare seismică” conține doar combinațiile de tip Envelope.
2. Alegi **etajul**; lista **grinzilor** se completează cu obiectele de pe etaj care sunt grinzi (sortate natural: B2, B10, …). Eticheta se poate și scrie.
3. **Citește grinda** – completează geometria, DC și eforturile. Valorile din ETABS au **fundal albastru**, iar sursa apare în tooltip. Dacă modifici o valoare, marcajul dispare: valoarea devine manuală. Sub tabel apar rândurile ETABS din stația de câmp și avertizările (zone rigide etc.).
4. Introduci **materialele** (clasa betonului, $f_{yk}$, $f_{yd}$), $\gamma_{Rd}$, acoperirile, $e$, **armarea** și **etrierii** (seturi suprapuse, „+ set” / „− set”).
5. **Calculează** (F5) – în dreapta apare sumarul: încovoiere, forță tăietoare, etrieri, grindă de cuplare, mesaje. Erorile de date apar ca listă.

Fără ETABS, toate câmpurile se pot completa manual.

## Grindă continuă (schița etajului)

Tabul din dreapta „Grindă continuă” – detalii în [grinzi_continue.md](grinzi_continue.md):

1. **Încarcă schița etajului** – citește geometria modelului (o dată pe conexiune, ~11 s pe modelul de test) și desenează etajul ales: grinzi cu etichete, stâlpi, pereți. Rotița = zoom, tragerea = deplasare.
2. **Selecție manuală** – clic pe grinzile care formează grinda continuă (clic din nou o scoate). Programul verifică dacă sunt coliniare și legate cap la cap și găsește reazemele.
3. **Detectare automată** – lanțurile continue apar colorate; clic pe o grindă alege tot lanțul ei. Trecând înapoi pe manual, selecția pornește din lanțul detectat (se poate corecta).
4. Tabelul arată deschiderile, cu reazemele și zonele rigide; **Citește deschiderea selectată în formular** (sau dublu clic) aduce deschiderea în formular, apoi **Calculează**.
5. **Exportă schița…** – PNG sau SVG, cu selecția curentă.

![Schița etajului P](grinda_continua_P.png)

## Ce se păstrează între sesiuni

Prin `QSettings` (în registrul Windows, `beam_calculator/Grinzi`): combinațiile alese, clasa betonului, $f_{yk}$, $f_{yd}$, $\gamma_{Rd}$, acoperirile, $e$ și poziția ferestrei.

Implicit, la prima conectare: înfășurătoarea care conține „SEISM” și combinația simplă care conține „GS”.

## Observații

- Numerele folosesc punctul zecimal, ca ETABS.
- Culorile se adaptează la tema Windows (deschisă / închisă).
- Sumarul din dreapta e provizoriu; raportul complet este faza 3 (prelucrătorul de ieșire).
