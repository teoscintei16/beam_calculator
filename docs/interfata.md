# Interfața grafică (PySide6)

| | |
|---|---|
| **Pornire** | `python -m beam_calculator.gui` |
| **Cod** | `beam_calculator/gui/` – vezi [Module](#module) |
| **Teste** | `tests/test_gui.py`, fără ecran (`QT_QPA_PLATFORM=offscreen`), pe ETABS-ul și geometria simulate |

![Grinda continuă B28 + B48, tema deschisă](interfata_grinda.png)

## Fereastra

- **Bara de sus**: Nou / Deschide / Salvează proiectul; **Conectează la ETABS**, modelul deschis, combinația pentru M (**M din**) și pentru V_G (**V_G din**); ambele liste conțin toate combinațiile modelului. În dreapta, **Temă**.
- **Stânga – Proiect**: grinzile proiectului și deschiderile lor, cu starea verificărilor (○ necalculată, ✔ OK, ⚠ OK cu atenționări, ✘ neîndeplinită). Clic pe o grindă sau o deschidere deschide tabul ei.
- **Jos – Avertizări** (Vizualizare → Avertizări, Ctrl+Shift+A): toate avertizările proiectului într-o listă, pe gravitate (✘ blocant, ⚠ atenție, i informativ), cu grinda, deschiderea, sursa și textul; filtre după gravitate și etaj; dublu-clic deschide tabul grinzii pe deschiderea avertizării (sau pe „Ansamblu”). Titlul panoului arată numărul fiecărei gravități. Lista e aceeași cu `proiect avertizari` din CLI; gravitățile sunt descrise în [cli.md](cli.md).
- **Centru – taburi**:
  - **Schița etajului** (fix): alegerea grinzilor simple sau continue, detalii în [grinzi_continue.md](grinzi_continue.md);
  - câte un tab pentru fiecare **grindă** deschisă (se închide cu × sau Ctrl+W; grinda rămâne în proiect).

## Previzualizarea înainte de suprascriere

Înainte ca programul să înlocuiască ceva deja introdus, arată ce se schimbă (aceeași comparație ca `--simulare`
din CLI: grinzi adăugate / șterse / înlocuite, armare, etrieri, bare înclinate, eforturi, redistribuiri, verdict
recalculat) și aplică doar la „Aplică”; „Închide” lasă proiectul neschimbat:

- o grindă citită din schiță care cuprinde grinzi importate separat („Înlocuiește”; armarea lor se pierde);
- **Creează pachetele de calcul**, când unele lanțuri ar înlocui grinzi importate separat: „Înlocuiește” sau
  „Creează doar grinzile fără înlocuiri” (lista arată armarea care s-ar pierde);
- **Propune armarea** (Ctrl+R): după alegerea soluției, ce se schimbă față de armarea grinzii;
- **Propune și calculează tot** (Ctrl+Shift+R): propunerea se calculează pe o copie a proiectului; previzualizarea
  arată verdictul fiecărei grinzi și schimbările, apoi „Aplică” le preia;
- **Importă grinzi din alt proiect**, când grinzi cu același nume se înlocuiesc.

## Fluxul

1. **Conectează la ETABS** – combinațiile se completează (implicit înfășurătoarea care conține „SEISM” și combinația simplă care conține „GS”; dacă nu există o înfășurătoare seismică, lista tuturor combinațiilor seismice „A; B; …”, cu înfășurătoarea făcută în program – câmpul seismic se poate și edita), geometria se citește (~1.5 s) și se pregătesc schițele tuturor etajelor.
2. În **Schița etajului** alegi grinda: clic pe grinzile care o formează (manual) sau pe un lanț detectat (automat); **Caută eticheta** + Enter o găsește pe etajul curent.
3. **Deschide grinda →** – se citesc din ETABS toate deschiderile de calcul ale lanțului (geometrie, DC, eforturi) și se deschide tabul grinzii. Dacă grinda e deja în proiect, se trece la tabul ei.
4. În tabul grinzii:
   - antetul: titlul („B28 + B48”), numărul de deschideri, lungimea, barele lanțului, avertizările; **Recitește din ETABS** (eforturile și geometria se actualizează, armarea rămâne), **Exportă schița…**, **Calculează toate deschiderile**;
   - **Materiale și parametri**, comuni deschiderilor: beton, $f_{yk}$, $f_{yd}$, $\gamma_{Rd}$, acoperiri, $e$; bifa **armătura de pe reazemele interioare e comună** copiază armătura „dr” a unei deschideri în „st” a următoarei (și invers);
   - **Ansamblu**: desenul armării întregii grinzi (deschiderile la abscisa lor, pereții traversați vizibili, barele de sus continue peste reazemele interioare) și tabelul cu rapoartele $M_{Rd}/M_{Ed}$, $V_{Rd,s}/V_{etr}$ pe deschideri;
   - **D1 · B28**, **D2 · B48**, … – un sub-tab pe deschidere: formularul (geometrie, eforturi pe I / câmp / J cu stațiile, armare, etrieri, bare înclinate) și, în dreapta, **Schița armării** și **Rezultate**. **Calculează deschiderea (F5)**. Câmpul **L₀** = lumina pentru forța tăietoare din capacitate (0 = automat: L minus zonele rigide ale reazemelor la grinzile din ETABS); sub el apare lumina folosită. **Bare înclinate**: n pe direcție (0 = fără) și Φ; propunerea le completează unde pasul 10 le cere.
5. Valorile citite din ETABS au fundal albastru și sursa în tooltip; dacă modifici o valoare, marcajul dispare. Orice modificare invalidează rezultatul deschiderii (simbolul revine la ○).
6. **Salvează** (Ctrl+S) – proiectul într-un fișier `*.grinzi`, vezi [proiect.md](proiect.md). Versiunea anterioară
   rămâne în `*.grinzi.bak`; dacă un proiect nu se poate citi, mesajul spune că există copia.

**Fișier → Proiecte recente**: ultimele 8 proiecte deschise sau salvate; un fișier care nu mai există se scoate din
listă când îl alegi.

**Fișier → Importă grinzi din alt proiect…** (Ctrl+I): alegi proiectul și bifezi grinzile; se copiază cu materialele,
eforturile, armarea, etrierii și avertizările lor, cu id-uri noi, iar rezultatele se recalculează. O grindă care
există deja (același lanț ETABS + etaj, sau același titlu + etaj la cele manuale) se adaugă ca copie redenumită
„B28 (2)” (dezlegată de lanț: nu se mai recitește din ETABS), se sare sau o înlocuiește pe cea existentă. Avertizare
dacă proiectul sursă e pe alt model ETABS sau pe alte combinații.

**Fișier → Exportă grinzi ca proiect nou…**: grinzile bifate (implicit cea curentă) într-un `*.grinzi` nou, cu
modelul, combinațiile, regulile de armare și datele pentru raport ale proiectului deschis.

Fără ETABS: **Grindă → Grindă nouă, introdusă manual…** (Ctrl+M) – titlu, etaj, număr de deschideri, lungime.

## Schița armării

![Deschiderea 1 a grinzii B28 + B48](armare_B28_D1.png)

- elevația deschiderii: reazemele (stâlp, perete, grindă; asimetrice – spre deschidere și dincolo de nod), betonul, barele de jos ancorate în reazeme, barele de pe reazeme pe $L_0/3$ în deschidere, etrierii la pasul introdus;
- secțiunile 1-1, 2-2, 3-3 la scara 2, cu barele pe rânduri și rezultatul verificării pe fiecare secțiune;
- **$M_{Rd}/M_{Ed}$ lângă armătură**, din ultimul calcul (verde ✔ / roșu ✘): în elevația deschiderii deasupra
  etichetelor „st” / „dr” și sub „jos”; în ansamblu, deasupra fiecărui reazem și sub fiecare câmp. Pe un reazem
  comun a două deschideri apar ambele valori, „D1: 1.05 ✔ | D2: 0.98 ✘” (stânga | dreapta), pe reazemele separate
  fiecare lângă armătura ei. O deschidere necalculată sau modificată după calcul nu are raport;
- **redistribuirea pe reazemul comun** (galben): fața cu raport sub 1 (dar ≥ pragul din reguli, 0.9) acoperită de
  fața vecină apare „D2: 0.95 → 1.00 ⇄”, vecina „D1: 1.35 → 1.30 ⇄”, cu o săgeată de la fața care preia la cea care
  cedează și „ΔM = … kNm” deasupra; legenda o explică. În elevația deschiderii apare rândul „redistribuire pe
  reazemul comun: cedează / preia ΔM”, în panoul de rezultate starea galbenă „✔ Verificările sunt îndeplinite cu
  redistribuirea momentului pe reazemul comun”, iar în tabelul ansamblului „0.95 → 1.00 ⇄”. Se recalculează la
  fiecare calcul sau modificare a unei deschideri vecine; se dezactivează din reguli („Redistribuire între fețele
  unui reazem comun”);
- etichetele de deasupra grinzii (armare, rapoarte, săgeți, numele deschiderilor) urcă până nu se mai suprapun,
  deci rămân lizibile și pe deschiderile scurte;
- rapoartele se rotunjesc **în jos** peste tot (schiță, tabel, raport, CLI): 0.998 apare 0.99, nu „1.00 ✘”;
- cote: lumina desenată $L_0$ și $L$ ax la ax;
- **Exportă schița…** (Ctrl+E): PDF (A3 landscape, 300 dpi), PNG sau SVG, pe fundal alb indiferent de temă. Exportă ansamblul sau deschiderea afișată.

Lungimile barelor sunt schematice; ancorarea, înnădirile și zonele critice nu sunt calculate (vor veni cu motorul de armare automată).

![Ansamblul B28 + B48](armare_B28_B48.png)

## Tema

**Vizualizare → Temă**: Automată (ca Windows), Deschisă, Închisă; Ctrl+T comută între deschisă și închisă. Se aplică întregii ferestre, schițelor etajelor și desenelor armării.

![Tema închisă](interfata_inchisa.png)

## Bare ignorate

**Setări → Bare ignorate (dummy)…**: șabloane (ex. `dummy*`, `*rigid*`) potrivite cu secțiunea sau eticheta barei și lista secțiunilor grinzilor din model, de bifat. Barele ignorate nu se calculează și nu se pot alege, dar rămân legături în lanț (centurile de peste pereți). În schiță apar punctate. Implicit: `dummy*`.

## Lucrul curent (decizie 04.12.2026)

- **Creează pachetele de calcul** (schița etajului, lângă „Detectare automată”): citește din ETABS toate grinzile
  detectate – continue și simple – ale etajului curent sau ale tuturor etajelor și le pune în lista proiectului din
  stânga, câte o grindă de calcul (fără să deschidă taburi). Grinzile deja în proiect se sar.
- **DCH implicit**: o deschidere nouă și o grindă fără DC în ETABS pornesc cu DCH (marcat ca introdus, nu citit);
  „—” rămâne alegerea explicită „fără DC” (calculul cere atunci DC).
- **Calcul automat** (bifa din antetul grinzii, implicit activă): deschiderea modificată se recalculează la ~0.8 s
  după ultima modificare – fără F5. F5 / „Calculează toate deschiderile” rămân.
- **Rotița mouse-ului** nu mai schimbă valorile câmpurilor numerice și ale listelor; derulează formularul.
- **Raport** – tab lângă „Schița armării” și „Rezultate”, pe fiecare deschidere (doar deschiderea) și în Ansamblu
  (toată grinda); se regenerează după fiecare calcul; „Exportă raportul…” (PDF / HTML), „Deschide în browser”.
- **Click dreapta** pe un tab de deschidere, pe schiță, pe rândul din tabelul Ansamblu sau pe o grindă / deschidere
  din lista proiectului: exportă schița sau raportul, pentru toată grinda sau doar pentru deschidere.
- **Schiță interactivă** – tab lângă schiță / rezultate / raport, pe o deschidere și pe toată grinda (Ansamblu).
  E aceeași schiță a armării (schița clasică rămâne neschimbată), pe care se lucrează direct. Țintele sunt **doar
  textele** (armătura, M_Rd / M_Ed, etrierii, barele înclinate) și săgețile, nu barele desenate:
  - **click pe o armătură** → editorul ei: rândurile (cel mult 2, **+ rând** / **− rând**) și grupele de pe rând
    (combinații, **+ grupă**, cel mult 3: n × Ø), sau textul scris direct („2Ø25 + 2Ø20 / 2Ø20”); pe un reazem comun
    se schimbă ambele fețe;
  - **click pe etrieri / barele înclinate** (în Ansamblu, eticheta „etrieri …” sub fiecare câmp) → rândurile de etrieri
    (Ø, pas la reazeme, pas în câmp; **+ set de etrieri** adaugă două ramuri), barele înclinate (n × Ø, 0 = fără),
    pasul maxim din DC și **Propune** (motorul);
  - **click pe M_Rd / M_Ed** → valorile secțiunii; pe un reazem și δ reazem → câmp (cu δ necesar și limita);
  - modificările se aplică **pe loc, fără Enter** (la ~0.25 s după ultima schimbare): deschiderile atinse se
    recalculează cu calculul clasic, schița și valorile din fereastra mică se actualizează, fereastra rămâne deschisă;
  - **trage o săgeată** din M_Rd / M_Ed (sau armătura) unui reazem:
    - spre câmpul deschiderii → δ reazem → câmp;
    - spre **alt reazem al grinzii** → reazemul cedează deficitul (ΔM) reazemului cu surplus, ca pe reazemul comun
      (prag MRd / MEd ≥ 0.9, surplus suficient); fețele aceluiași reazem interior se redistribuie automat;
    - în vederea **Pe verticală** (aceeași grindă – în tabul unei deschideri doar acea deschidere – pe ±2 etaje) sau
      **În plan** (grinda și grinzile paralele de pe etaj) spre reazemul altei grinzi → transferul momentului din seism
      (de unde → unde; cât, în dialog, cu limitele din reguli). Deschide taburile grinzilor participante înainte
      de transfer;
  - săgețile existente se desenează (δ, reazem → reazem cu ΔM, transferuri, „seism × k” lângă reazeme); click sau
    click dreapta pe o săgeată → anulare;
  - verificările complete rămân în „Rezultate” și în raport.
- **Propune și calculează tot** (bara de sus, *Grindă*, Ctrl+Shift+R) pornește de la eforturile brute și verifică
  armarea tuturor grinzilor, pe o copie a proiectului. Previzualizarea arată verdictul fiecărei grinzi și ce se schimbă
  (armarea înlocuită, redistribuirile salvate eliminate); „Aplică” preia rezultatul.
  Redistribuirile se pot cere ulterior din tabul grinzii.

## Propunerea de armare și raportul

**Propune armarea…** (tabul grinzii, Ctrl+R) rulează motorul de propunere pe grindă: tabelul zonelor (MEd, armarea
propusă, As, MRd, MRd/MEd, armarea actuală), alternativele, profilele încercate și verificarea fiecărei deschideri.
**Aplică armarea** o scrie în formulare și recalculează. **Setări → Reguli de armare…** editează toți parametrii
motorului (diametre, rânduri, rânduri mixte, geometrie, rezistență, simetrie, grinzi continue, căutare, profile,
ordinea criteriilor); regulile se salvează în proiect, opțional ca implicite, sau în JSON. Vezi
[motor_armare.md](motor_armare.md).

**Redistribuire verticală…** (tabul grinzii; meniul Grindă; în dialogul propunerii, când secțiunea e
insuficientă): caută aceeași grindă pe etajele vecine din proiect și arată, pe fiecare deschidere și sens seismic,
cine cedează și cine preia moment (S, MRd/MEd cu armarea pusă și maxim, factorul înainte / propus), motivul când nu se
poate și avertizările (DC, infrastructură, grinzi de cuplare). **Aplică redistribuirea** scrie transferurile,
re-armează și recalculează toate grinzile atinse (și cele fără tab deschis); **Anulează transferurile** le șterge.
Opțiunea e implicit oprită: la primul clic programul întreabă dacă o activează; parametrii sunt în *Setări → Reguli
de armare → Redistribuire verticală* (vezi [motor_armare.md](motor_armare.md)). Cu **cascada** (implicit), etajele
vecine deficitare cedează și ele, iar fereastra se lărgește până când alte etaje preiau; tabul **Elevație** arată
grinda pe toate etajele ferestrei, cu factorii și momentele cedate / preluate.

**Redistribuire în câmp** (dialogul propunerii, când secțiunea e insuficientă): rulează propunerea din nou cu
momentele negative de pe reazeme reduse (δ minim, cel mult limita din reguli) și câmpul crescut; la aplicare,
opțiunea se activează pentru proiect. Tabul **Diagrama Dn** arată momentele înainte / după. Cu *Reguli → Redistribuire
în câmp → Aplică redistribuirea din start*, toate reazemele pornesc reduse (implicit 5 %, câmpul ≥ 1.10 × M câmp).

**Alte redistribuiri ▾** (antetul grinzii; meniul Grindă): **Automat** – ordinea reazem → câmp (≤ 10 %) → în plan
(≤ 5 %) → pe verticală (≤ 5 %, ±2 etaje), combinate; se aplică doar dacă se găsește o armare, altfel totul se
anulează și se raportează deficitul (fără propunerea de mărire a secțiunii). Butonul **Redistribuiri automate…**
apare și în dialogul propunerii când secțiunea e insuficientă. **În plan** – analiza cu grinzile paralele de pe
etaj, cu Aplică / Anulează transferurile.

**Fișier → Raport de calcul** (Ctrl+P grinda curentă, Ctrl+Shift+P tot proiectul): pașii 1–14 cu formule formatate
matematic, valorile înlocuite, verificările și schița armării; export PDF sau HTML.

Un lanț ales manual care nu formează o grindă continuă (unghi prea mare, perete prea lung, bare nelegate) se compune
**forțat**: grupurile se pun cap la cap, iar motivul apare cu culoarea de atenționare (vezi
[grinzi_continue.md](grinzi_continue.md)).

*Setări → Date pentru raport…*: lucrarea, beneficiarul, proiectantul, faza, persoanele din cartuș (șef proiect,
proiectat, verificat) și data. Se salvează în proiect; bifa „Folosește și ca implicite” le pune la proiectele noi.

Aceleași operații, fără interfață: [cli.md](cli.md) (`propune`, `raport`, `reguli`).

## Scurtături

| | |
|---|---|
| Ctrl+N / Ctrl+O / Ctrl+S / Ctrl+Shift+S | proiect nou / deschide / salvează / salvează ca |
| Ctrl+I | importă grinzi din alt proiect |
| Ctrl+M | grindă nouă introdusă manual |
| F5 / Shift+F5 | calculează deschiderea afișată (sau toată grinda, din Ansamblu) / toate grinzile |
| Ctrl+E | exportă schița |
| Ctrl+R | propune armarea grinzii curente |
| Ctrl+Shift+R | propune armarea și calculează toate grinzile |
| Ctrl+P / Ctrl+Shift+P | raportul de calcul: grinda curentă / tot proiectul |
| Ctrl+W | închide tabul grinzii |
| Ctrl+T | comută tema |
| Ctrl+Shift+A | arată / ascunde panoul „Avertizări” |
| PgUp / PgDn | etajul următor / anterior în schița etajului |

## Ce se păstrează între sesiuni

În proiect: tot ce ține de grinzi (vezi [proiect.md](proiect.md)), plus combinațiile, barele ignorate, limita peretelui și regulile de lanț.

Prin `QSettings` (registrul Windows, `beam_calculator/Grinzi`): tema, combinațiile alese, barele ignorate implicite, materialele ultimei grinzi (implicite pentru grinzile noi), limita peretelui traversat, regulile de grinzi continue pe fișierul modelului, regulile de armare și datele pentru raport implicite, proiectele recente, ultimul director de proiect și poziția ferestrei.

Materialele implicite se iau automat din grinda afișată la salvare și la închidere; **Setări → Materialele grinzii
curente devin implicite** le fixează explicit.

**Setări → Exportă / Importă / Resetează setările programului…** (`gui/setari_program.py`): un fișier JSON
(`"format": "beam_calculator.setari"`) cu tot ce e mai sus, fără poziția ferestrei, directorul și proiectele recente
(țin de calculator). La import fiecare valoare se verifică (regulile de armare cu tipul și limitele lor, clasa
betonului, tema); cele greșite se sar și se listează. Regulile de lanț sunt pe calea fișierului modelului, deci
folosesc doar pe un calculator unde modelul e în același loc. Tema se aplică imediat; regulile, materialele și antetul
se aplică proiectelor și grinzilor noi (proiectul deschis își păstrează valorile). Resetarea cere confirmare și nu
atinge proiectele salvate.

## Module

| Fișier | Conținut |
|---|---|
| `fereastra.py` | fereastra principală: bara de sus, lista proiectului, taburile, meniurile, legătura cu ETABS, salvarea |
| `panou_lant.py`, `schita.py` | schița etajului și alegerea lanțului |
| `tab_grinda.py` | tabul unei grinzi: antet, materiale, Ansamblu, sub-taburile deschiderilor |
| `panou_deschidere.py` | formularul unei deschideri și panoul materialelor |
| `armare_schita.py` | desenele armării (deschidere, ansamblu), vederea cu zoom și exportul PNG / SVG / PDF |
| `rezultate.py` | sumarul HTML al calculului |
| `panou_avertizari.py` | panoul „Avertizări” (lista din `beam_calculator/avertizari.py`, filtre, salt la deschidere) |
| `dialoguri.py` | barele ignorate, grinda manuală |
| `dialog_import.py` | alegerea grinzilor de importat / exportat |
| `setari_program.py` | exportul, importul și resetarea setărilor (QSettings), proiectele recente |
| `dialog_propunere.py`, `dialog_reguli.py` | propunerea de armare și editorul regulilor (construit din metadatele `Reguli`) |
| `dialog_raport.py` | raportul de calcul (QtWebEngine), exportul PDF / HTML |
| `tema.py` | temele deschisă / închisă (paletă, foaie de stil, culorile desenelor) |
| `widgeturi.py` | câmpuri comune, marcajul ETABS, filtrul rotiței (`blocheaza_rotita`) |
| `schita_interactiva.py` | tabul „Schiță interactivă” (schița armării editabilă pe loc: armătură pe rânduri / grupe, etrieri, săgeți δ, reazem → reazem, pe verticală și în plan) |
| `vedere_raport.py` | tabul „Raport” (raportul grinzii / deschiderii, export PDF / HTML) |
| `dialog_text.py` | dialogul cu text și acțiuni (redistribuirea în plan, ordinea automată) |

Datele grinzilor sunt în `beam_calculator/proiect.py`, independent de interfață.

## Observații

- Numerele folosesc punctul zecimal, ca ETABS.
- Sumarul din tabul Rezultate e cel rapid; raportul complet, cu formule, e în Fișier → Raport de calcul.
