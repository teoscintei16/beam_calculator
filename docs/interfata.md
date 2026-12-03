# Interfața grafică (PySide6)

| | |
|---|---|
| **Pornire** | `python -m beam_calculator.gui` |
| **Cod** | `beam_calculator/gui/` – `fereastra.py` (fereastra și legătura cu ETABS), `formular.py` (datele de intrare), `rezultate.py` (sumarul HTML), `widgeturi.py` (câmpuri comune) |
| **Teste** | `tests/test_gui.py`, fără ecran (`QT_QPA_PLATFORM=offscreen`), pe ETABS-ul simulat |

## Fluxul

1. **Conectează la ETABS** – se atașează la instanța deschisă și citește etajele și combinațiile. Lista „Înfășurătoare seismică” conține toate combinațiile modelului; implicit e aleasă o înfășurătoare care conține „SEISM”. Tot la conectare se citește geometria (~1 s) și se pregătesc schițele tuturor etajelor.
2. Alegi **etajul**; lista **grinzilor** se completează cu obiectele de pe etaj care sunt grinzi (sortate natural: B2, B10, …). Eticheta se poate și scrie.
3. **Citește grinda** – completează geometria, DC și eforturile. Valorile din ETABS au **fundal albastru**, iar sursa apare în tooltip. Dacă modifici o valoare, marcajul dispare: valoarea devine manuală. Sub tabel apar rândurile ETABS din stația de câmp și avertizările (zone rigide etc.).
4. Introduci **materialele** (clasa betonului, $f_{yk}$, $f_{yd}$), $\gamma_{Rd}$, acoperirile, $e$, **armarea** și **etrierii** (seturi suprapuse, „+ set” / „− set”).
5. **Calculează** (F5) – în dreapta apare sumarul: încovoiere, forță tăietoare, etrieri, grindă de cuplare, mesaje. Erorile de date apar ca listă.

Fără ETABS, toate câmpurile se pot completa manual.

## Grindă continuă (schița etajului)

Tabul din dreapta „Grindă continuă” – detalii în [grinzi_continue.md](grinzi_continue.md):

1. Schițele tuturor etajelor sunt pregătite la conectare; **Etaj** (sau săgețile, PgUp / PgDn) schimbă etajul instantaneu și e sincronizat cu etajul din formular. Grinzi cu etichete, stâlpi, pereți. Cursorul e cel obișnuit: clic pe (sau lângă) o grindă o alege; tragerea pe spațiul gol sau cu butonul din mijloc deplasează desenul; rotița = zoom. **Recitește geometria** după modificări în model.
2. **Selecție manuală** – clic pe grinzile care formează grinda continuă (clic din nou o scoate). Programul verifică dacă sunt legate cap la cap (sub cel mult ±45°) și găsește reazemele. Grinzile despărțite de un perete (de exemplu B28 și B48 pe P) se leagă prin bara de peste perete, dacă peretele nu e mai lung decât **Perete traversat ≤** (implicit 3.00 m).
3. **Detectare automată** – lanțurile continue apar colorate; clic pe o grindă alege tot lanțul ei. Trecând înapoi pe manual, selecția pornește din lanțul detectat (se poate corecta).
4. **Aplică pe toate etajele** – salvează lanțul ales ca regulă pe etichete: pe orice etaj cu aceleași etichete se formează aceeași grindă continuă. La schimbarea etajului, lanțul ales rămâne ales (după etichete), dacă există și acolo. Lanțurile din reguli apar colorate și mai groase; **Șterge regula** o scoate. Regulile se salvează pe fișierul modelului.
5. Tabelul arată deschiderile, cu reazemele și zonele rigide; **Citește deschiderea selectată în formular** (sau dublu clic) aduce deschiderea în formular, apoi **Calculează**.
6. **Exportă schița…** – PNG sau SVG, cu selecția curentă.

![Schița etajului P](grinda_continua_P.png)

## Ce se păstrează între sesiuni

Prin `QSettings` (în registrul Windows, `beam_calculator/Grinzi`): combinațiile alese, clasa betonului, $f_{yk}$, $f_{yd}$, $\gamma_{Rd}$, acoperirile, $e$, limita peretelui traversat, regulile de grinzi continue (pe fișierul modelului) și poziția ferestrei.

Implicit, la prima conectare: înfășurătoarea care conține „SEISM” și combinația simplă care conține „GS”.

## Observații

- Numerele folosesc punctul zecimal, ca ETABS.
- Culorile se adaptează la tema Windows (deschisă / închisă).
- Sumarul din dreapta e provizoriu; raportul complet este faza 3 (prelucrătorul de ieșire).
