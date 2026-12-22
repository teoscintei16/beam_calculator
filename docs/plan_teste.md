# Plan de testare pentru Calcul de grinzi

Cele patru proiecte din [tests/proiecte](../tests/proiecte) folosesc date fictive și se deschid din
aplicație sau din CLI. Creează copii pentru editare. Valorile sunt etaloane de test, fără utilizare
într-un proiect de execuție.

| Proiect | Ce poți verifica |
|---|---|
| [grinda_simpla.grinzi](../tests/proiecte/grinda_simpla.grinzi) | Secțiune 400 × 600 mm, 5.400 m ax–ax, 4.900 m lumină, trei zone de etrieri și capete cu armare transversală diferită. |
| [grinda_continua.grinzi](../tests/proiecte/grinda_continua.grinzi) | Două deschideri, rând exterior comun la reazemul interior și călăreți diferiți pe cele două fețe. |
| [pachet_niveluri.grinzi](../tests/proiecte/pachet_niveluri.grinzi) | P și E1 au aceeași schemă; E2 are o deschidere suplimentară. La I, E1 controlează momentul negativ, iar P controlează tăierea. |
| [proiect_vechi.grinzi](../tests/proiecte/proiect_vechi.grinzi) | Migrare din cheile istorice `L_ax` și `L_liber`, completarea oțelului și echivalarea unui set de patru ramuri cu două seturi de câte două. |

## Rulare

Testele noi pe proiecte fictive și pe erorile COM se pot rula fără ETABS.

```powershell
python -m pytest -q tests/test_proiecte_exemplu.py tests/test_etabs_conectare.py
```

Testele de integrare live citesc modelul analizat și salvează copii `.grinzi` în directorul temporar
al pytest. Folosesc comenzile CLI fără `--xml`. Eșuează la seturile de date sau conexiunile
indisponibile când sunt cerute explicit. Când nu sunt cerute, rămân omise în suita locală obișnuită.

```powershell
python -m pytest -q -m etabs_live --etabs-live --etabs-caz "P:B277" --etabs-seism "906.ENVE TOT" --etabs-grav "900.GS"
```

Poți repeta `--etabs-caz` pentru alte bare. Pentru o grindă continuă scrii
`--etabs-caz "ETAJ:BARĂ1,BARĂ2"`, cu etichetele din model. Folosești `--etabs-pid` dacă ai mai multe
instanțe ETABS. O rulare cu un singur caz durează mai mult decât testele locale deoarece CLI
recitește geometria modelului pentru operațiile de import și desen.

## Instantanee ETABS din proiectul real

Testele de import pot rula pe date reale fără ETABS și fără XML. [tests/captura_etabs.py](../tests/captura_etabs.py)
rulează, cu ETABS deschis, comenzile CLI de citire (`model`, `lanturi`, `schita`, `importa`, `grinda`, `reciteste`)
printr-un înregistrator ([tests/etabs_inregistrare.py](../tests/etabs_inregistrare.py)) care notează fiecare apel COM
și răspunsul lui. Separat, citește direct prin COM un etalon: barele etajelor, secțiunile, offseturile și eforturile
brute pe stații, plus stâlpii (cu axele locale) și pereții (colțuri, grosime). Valorile așteptate se calculează din etalon în
[tests/etalon_independent.py](../tests/etalon_independent.py), fără codul programului.

```powershell
python tests/captura_etabs.py --nume P-E2 --seism "906.ENVE TOT" --grav "900.GS" --etaj P --etaj E1 --etaj E2 --caz P:B277,B276,B271 --caz E1:B66 --caz E2:B171 --caz P:B186 --caz E1:B86 --caz E2:B288,B279,B278
```

Rezultatul ajunge în `tests/date_etabs_locale/`, ignorat de Git: datele vin dintr-un proiect real. Fără acest folder,
testele de mai jos se omit. Dacă programul ajunge să ceară alte apeluri COM decât la captură, reluarea se oprește cu
`ApelNeinregistrat`; atunci refaci captura.

| Fișier | Ce verifică |
|---|---|
| [test_etabs_instantanee.py](../tests/test_etabs_instantanee.py) | fără ETABS: comenzile capturate se reiau; importul etajelor complete și al lanțurilor concordă cu etalonul (M la capete, M maxim, \|V_G\|, b, h, L, lumina); fiecare grindă reală apare o singură dată; unitățile și selecția de ieșire rămân neschimbate după fiecare comandă, pornind din kip-in sau N-mm; programul face doar citiri; importul nu depinde de unitățile din ETABS; salvare / reîncărcare / `.bak`; recitirea păstrează armarea; pachetul ia extremele nivelurilor |
| [test_etabs_live_instantanee.py](../tests/test_etabs_live_instantanee.py) | cu `--etabs-live`: modelul deschis e încă cel din instantaneu (geometrie și eforturi); importul live concordă cu cititorul independent; importul live e identic cu reluarea; ETABS rămâne neatins (unități, selecție, blocare, fișier, combinații, numărul de bare); unitățile din ETABS nu contează; proiect live salvat, reîncărcat și recitit |

```powershell
python -m pytest -q tests/test_etabs_instantanee.py
python -m pytest -q tests/test_etabs_live_instantanee.py --etabs-live --etabs-pid 26720
```

Lumina: când grinda intră într-un perete fără offset în ETABS, eforturile sunt la ax, iar lumina de calcul e la fața
reazemului (de ex. B86: stații pe 6.35 m, lumina 6.15 m). Etalonul acceptă o lumină mai mică decât distanța dintre
stații cu cel mult două jumătăți de reazem.

## Calcul și propunere, verificate cu valori scrise separat

| Fișier | Ce verifică |
|---|---|
| [test_etalon_manual.py](../tests/test_etalon_manual.py) | pașii 1–14 pe o grindă fictivă 400 × 650 de tipul P–E2, cu valorile așteptate scrise ca formule (d, MRd, V din capacitate, ζ, V_Rd,s, bare înclinate, cuplare); pasul 9 după statică (corectat 07.12.2026); opțiunea `forta_taietoare = maxima` (V_max la ambele capete, barele înclinate la ambele capete) și refuzul unei variante necunoscute |
| [test_verdict_inclinate.py](../tests/test_verdict_inclinate.py) | o deschidere fără barele înclinate necesare e neverificată în nucleu, CLI (cod 2), raport (complet și compact) și interfață; barele puse rezolvă verdictul; `calcul --salveaza` înlocuiește un verdict vechi; `proiect info` recalculează (verdictul vechi nu mai apare) fără să rescrie fișierul |
| [test_continuitate_pachete_reale.py](../tests/test_continuitate_pachete_reale.py) | pe P, E1, E2: lanțurile programului coincid cu reconstrucția din geometrie (bare, stâlpi cu axele locale, pereți cu grosimea) la pragurile 0.40 / 0.41 / 1 / 2.2 / 2.31 / 3.8 / 3.81 m; joncțiunile peste pereții perpendiculari de 0.40 m sunt continue, cele peste pereții lungi (punți dummy de 2.2–3.8 m) se separă, stâlpii păstrează continuitatea și cu 1.20 m pe axă; `etabs lanturi` = importul = geometria; pachetul acoperă fiecare sursă o dată, aceeași poziție în plan, înfășurătoarea și nivelul de proveniență din etalon; un nivel cu altă schemă (adus cu `proiect importa`) dă variante; zona de reazem și lumina din calcul = amprentele stâlpilor și pereților din etalon (și la pereții perpendiculari, până la față); importul complet înlocuiește o bară importată separat |
| [test_reguli_propunere.py](../tests/test_reguli_propunere.py) | `armeaza` pe deschiderile din instantanee, cu regulile implicite și cu preferințele proiectantului (acoperire laterală 30 mm, minim 4 bare în rândul 1, fără pași de rezervă): rânduri, diametre, încadrarea în lățime, regula de 50 %, etrieri (seturi de 2 ramuri, Øw, pași doar 100 / 150 / 200 mm ≤ min(h/4, 150, 7Φl), sub 100 tot 100 cu avertisment), bare înclinate; pasul din câmp salvat, folosit de calcul și afișat în raport; etrierii declarați pe zone din CLI; limitele de pas în verdict rămân xfail prin decizia proiectantului (07.12.2026: pașii vin din motor, verdictul nu-i verifică) |
| [test_etrieri_algoritm.py](../tests/test_etrieri_algoritm.py) | ordinea etrierilor cerută de proiectant (Φ8 la toți pașii permiși 100 / 150 / 200, Φ10, Φ12, apoi al doilea set de la Φ8 cu pasul primului; 100 mm cu avertisment când pasul maxim e sub 100), pașii la reazem și în câmp scriși de mână; un oracol independent (capacitatea 2·πØ²/4/s·0.9d·fywd) pe o serie de forțe crescătoare; câmpul la jumătate din capete; pașii permiși setați din CLI (`reguli seteaza`) și din editorul de reguli; CLI `propune --aplica` și proiectele vechi cu 4 ramuri (citite ca 2 × 2) |
| [test_import_inlocuire.py](../tests/test_import_inlocuire.py) | lanțul complet înlocuiește grinda importată separat (CLI și interfață), cu avertismentul despre armarea suprascrisă; conflictele (bare în afara lanțului, sursă de pachet) sar lanțul; `--dubluri`; al doilea import nu schimbă nimic |

## Schițe, raport, CLI și interfață pe proiectul real

| Fișier | Ce verifică |
|---|---|
| [test_schite_cote.py](../tests/test_schite_cote.py) | cotele schițelor pe P, E1, E2 și pe pachet: „L = … (axă la axă)” din coordonatele ETABS, „L₀ = … (lumina desenată)” = lumina din calcul, elevația betonului desenată pe lumină, reazemele interioare + exterioare = L − L₀, lățimea stâlpilor desenați = amprenta ETABS pe axa grinzii, pozițiile deschiderilor pe lanț și L total |
| [test_raport_proiect.py](../tests/test_raport_proiect.py) | raportul HTML (complet și compact) pe proiectul armat cu preferințele proiectantului: fiecare deschidere are bloc, M_Ed / M_Rd, L0, armarea, etrierii, tabelul pe zone (V_etr, V_Rd,s), barele înclinate (A_si), concluzia și rândul din rezumat = proiectul salvat = `calcul --json` |
| [test_cli_matrice.py](../tests/test_cli_matrice.py) | fiecare comandă CLI (enumerată din parser: o comandă nouă fără rând în matrice oprește testul) cu `--json`: fișier lipsă, fișier care nu e proiect (text, listă, format, grinzi), grindă inexistentă, etaj inexistent, pachet cu nivel inexistent, ETABS închis (0x800401E3) → cod 1, JSON `{"eroare": …}` în română, fișierul neatins și fără `.bak`; mesajele pentru JSON corupt, fișier care nu e UTF-8 și fișier de reguli sau de diagrame greșit sunt în română (nu textul intern Python) |
| [test_gui_cli_echivalenta.py](../tests/test_gui_cli_echivalenta.py) | același proiect real, cu regulile implicite și cu ale proiectantului: „Propune și calculează tot” din interfață (fără afișare) = `armeaza` din CLI (armare, etrieri, zone, bare înclinate identice; rezultate identice); verdictul afișat în taburi și în stări = `calcul`; deschiderea și salvarea din interfață, fără modificări, păstrează eforturile ETABS și materialele cu precizia lor (formularul arată 2 zecimale), iar o valoare schimbată în formular se salvează |
| [test_schita_editare_reala.py](../tests/test_schita_editare_reala.py) | editarea din schița interactivă pe grinzile reale: armătura schimbată pe fiecare față a fiecărui reazem interior ajunge în `intrari`, trece pe fața vecină (rândul 1 sau tot), se recalculează cu aria nouă, apare pe schiță și dă același rezultat ca `calcul` din CLI; pasul etrierilor schimbat dă V_Rd,s ∝ Σ Asw/s, iar „Propune (motor)” readuce etrierii lui `armeaza`; revenirea din editoare reface exact intrările și rezultatul (programul nu are „Anulează”); `grinda seteaza` din CLI schimbă, ca schița, și fața vecină a reazemului comun (aceeași funcție, `proiect.seteaza_armare_fata`), deci aceleași editări dau aceeași armare pe toate fețele |
| [test_avertizari.py](../tests/test_avertizari.py) | avertizările centralizate (`beam_calculator/avertizari.py`): gravitățile blocant / atenție / informativ și sursele lor (pasul etrierilor la reazem și în câmp, cu regulile proiectului, cuplare, rânduri de armătură, ETABS, lanț), verdictul „OK cu atenționări” în `proiect info`, `calcul`, raport (concluzie și rezumat) și interfață (lista proiectului, taburi, tabel, sumarul rezultatelor); `proiect avertizari` (filtre, cod 2 cu blocante, proiectul neschimbat); panoul „Avertizări” = lista din CLI, filtrele și saltul la deschidere; 32 de mutații, toate prinse |
| [test_simulare.py](../tests/test_simulare.py) | previzualizarea înainte de suprascriere: `--simulare` e exact pe comenzile care scriu proiectul; fișierul rămâne identic, fără `.bak`, fără schiță sau fișier de reguli; grinzi adăugate / șterse / înlocuite / modificate, verdictul recalculat, fișier nou comparat cu sursa, codul și erorile neschimbate; comparația (`diferente.py`) pe toate câmpurile deschiderii și ale grinzii, potrivirea după id și după lanț + etaj, înlocuirea doar pe același etaj; în interfață: „Propune și calculează tot” pe copie (Închide → nimic, Aplică → preia în tabelele deschise), aceleași schimbări ca `armeaza --simulare`, dialogul previzualizării, înlocuirea din ETABS, importul cu înlocuire, pachetele; 29 de mutații, toate prinse |
| [test_server_mcp.py](../tests/test_server_mcp.py) | serverul MCP: câte o unealtă pentru fiecare comandă CLI (din parser), toate în [mcp.md](mcp.md); schemele valide (tipuri, enum, liste, obligatorii, fără argumente în plus), adnotările (citește / scrie / ETABS), `simulare` exact pe comenzile care scriu; argumentele CLI echivalente (liste, comutatoare, `--cascada` / `--fara-cascada`, `--aplica`, `--spre`) și refuzurile; rezultatul fiecărei unelte = JSON-ul și codul CLI; protocolul cap-coadă cu clientul MCP oficial (inițializare, listă, ping, apeluri, erori, simulare fără scriere); 26 din 27 de mutații prinse (una echivalentă) |
| [test_regula_functii_noi.py](../tests/test_regula_functii_noi.py) | orice funcție publică nouă trebuie să fie în registrul [functii_publice.json](../tests/functii_publice.json); registrul îl actualizează numai [acoperire_functii.py](../tests/acoperire_functii.py), care rulează toate testele cu `sys.settrace`, în 4 procese, scrie [acoperire_functii.md](acoperire_functii.md) și refuză funcțiile noi (sau pierdute) neatinse de teste |

Acoperirea pe funcții (după ce adaugi o funcție publică și testul ei):

```powershell
python -X utf8 tests/acoperire_functii.py --actualizeaza
```

## Matrice de cazuri

**Nou** indică un test adăugat pe această ramură. **Existent** înseamnă că suita are deja un test
pe care extinderea îl poate folosi. **Live** cere ETABS deschis. **Propus** marchează un test de adăugat
când ai un model sau un etalon potrivit. În testele de detaliere se compară valorile calculate,
datele salvate și schița pentru același caz.

| Nr. | Caz | Rezultat așteptat | Stare |
|---|---|---|---|
| 1 | Proiect nou din CLI și redeschidere | Format, versiune și metadate stabile. | Existent |
| 2 | Salvează și reîncarcă toate exemplele | Eforturile, schemele, setările și ID-urile sunt identice după normalizarea formatului. | Nou |
| 3 | Salvare într-un fișier blocat | Fișierul vechi rămâne lizibil; fișierul temporar este eliminat. | Nou |
| 4 | Șterge o grindă într-o copie | Proiectul salvat are lista actualizată; backupul păstrează grinda. | Nou |
| 5 | Schimbă două câmpuri, dintre care al doilea e invalid | CLI raportează cheia greșită și nu salvează nici prima schimbare. | Nou |
| 6 | Deschide un proiect vechi | Aliasurile de lungime și seturile de etrieri sunt convertite cu păstrarea datelor de calcul. | Nou |
| 7 | Proiect deteriorat sau versiune necunoscută | Mesaj clar; fișierul este disponibil pentru diagnostic. | Existent |
| 8 | Importă același titlu pe niveluri diferite | Selecția cu `titlu@etaj` este unică; politica pentru dubluri este respectată. | Existent |
| 9 | Conectare ETABS cu PID selectat | Se folosește instanța cerută și un PID invalid oferă o eroare JSON. | Nou + live |
| 10 | COM indisponibil sau dependență lipsă | Cod 1; HRESULT sau indicația de instalare apar în JSON. | Nou |
| 11 | Citește modelul ETABS deschis | Calea, nivelurile și combinațiile coincid cu valorile citite prin API. | Live |
| 12 | Citește M3 și V2 live pe o grindă simplă | Combinația, obiectul, elementul și stația sunt verificabile în rândurile originale. | Live |
| 13 | Schimbă unitățile ETABS și încearcă o citire | Dimensiunile sunt în mm/m, eforturile în kN/kNm, iar setările ETABS se restaurează. | Nou pentru eroare + live |
| 14 | Excepție în timpul selecției rezultatelor | Unitățile, selecția de cazuri și combinații, opțiunea de ieșire se restaurează. | Nou + live |
| 15 | Importă o grindă simplă și una continuă | Fiecare caz creează un proiect de test cu ID și deschideri verificabile după reîncărcare. | Live |
| 16 | Repetă importul și recitește după editarea armării | La importul repetat grinda e sărită; recitirea păstrează barele și etrierii introduși local. | Live |
| 17 | Analiză ETABS lipsă sau combinație indisponibilă | Mesaj explicit și proiectul de calcul rămâne la starea anterioară. | Existent cu dublură; live propus |
| 18 | Secțiune incompatibilă | Importul indică obiectul care nu poate fi calculat. | Existent cu dublură; live propus |
| 19 | Perete traversat de 0.990 m și de 1.000 m | Cu prag strict 1.000 m, primul caz este continuu și al doilea se separă. | Nou în CLI |
| 20 | Bară orientată J→I în lanț | Stațiile și semnul lui V2 se transformă coerent; M3 rămâne consecvent. | Existent |
| 21 | Stații coincidente la o grindă secundară | Se păstrează ambele rânduri și se verifică selecția extremelor. | Existent |
| 22 | Maxim de câmp departe de L/2 | În modul maxim se alege extrema interioară, cu obiect și stație. | Existent |
| 23 | Schița unui etaj și evidențierea lanțului | SVG valid care corespunde nivelului ales și lanțului selectat. | Nou în CLI + live |
| 24 | Calcul analitic pe o deschidere | MRd și contribuția din capacitate la VEd se potrivesc cu referințe calculate independent în test. | Nou |
| 25 | Etrieri pe I, câmp și J | Lungimile zonelor închid lumina; un set în plus crește capacitatea numai unde este montat. | Nou |
| 26 | Limită de pas și configurație cu set suplimentar | Sunt încercate seturile și pașii enumerați în regulile proiectului; starea rămâne explicită când nicio variantă nu trece. | Existent |
| 27 | Capacitate exact la limită | Diferența dintre raportul brut și rotunjirea din raport este verificabilă. | Existent; prag ±ε propus |
| 28 | Rând exterior comun și călăreți diferiți | Barele comune rămân aceleași la salvare, iar aria fiecărei fețe se recalculează din barele ei locale. | Nou |
| 29 | Schimbă schema în interiorul pachetului | Se obțin două variante; fiecare efort indică nivelul determinant. | Nou |
| 30 | Exportă și importă o variantă de pachet | Definiția nivelurilor este transportată; ID-urile surselor copiate sunt actualizate. | Nou |
| 31 | Importează un pachet omonim cu alte niveluri | Conflict explicit și proiectul destinație rămâne la versiunea inițială. | Nou |
| 32 | Propune și aplică alternativa K, cu toate alternativele afișate | Armarea salvată și verificările aparțin alternativei selectate. | Nou |
| 33 | Într-un lot o grindă nu trece | Fișierul rămâne la ultima versiune completă; CLI indică grinda și cauza. | Existent |
| 34 | Redistribuire semnată cu două deschideri | Corecția momentului, ΔV și bilanțul pe noduri au rezultatele etalon. | Existent pentru o deschidere; două propus |
| 35 | Anulează un transfer vertical sau în plan | Diagramele și starea grinzilor participante revin la valorile anterioare. | Existent |
| 36 | Schiță de grindă în SVG, PNG și PDF | Formatul fișierului corespunde extensiei și exportul se face pe grinda cerută. | Nou |
| 37 | Raport compact și raport detaliat | Aceleași date de verificare și același număr de schițe; formulele apar în raportul detaliat. | Nou |
| 38 | Raport cu o schiță lipsă | JSON indică exact deschiderea afectată; celelalte schițe sunt în fișier. | Nou |
| 39 | Deschide fișierul de test în GUI, editează și deschide din nou | Rândurile, pașii etrierilor și câmpurile se păstrează. | Existent; caz cu zone explicite propus |
| 40 | Închide și reia chestionarul | Preferințele, clasamentul și istoricul păstrează aceeași stare după redeschidere. | Existent |
| 41 | Raport PDF prin QtWebEngine | PDF valid cu formule, schițe și întreruperi de pagină. | Propus pentru sesiunea desktop; testul izolat a înregistrat ieșirea `0x80000003` în mediul de execuție curent |

## Ordinea următoare

1. Rulează matricea live pe B277 și pe cel puțin un lanț continuu din același model.
2. Păstrează într-un director local ignorat de Git un etalon verificat unde diferența dintre lumină
   și lungimea ax–ax este relevantă, un lanț cu perete scurt și un exemplu cu stații duplicate.
3. Pentru fiecare intrare publică, cere un test de succes, unul de refuz și o verificare a efectelor
   secundare. Numărul de comenzi executate confirmă traseul prin CLI; contractul fiecărei comenzi
   se verifică prin aserțiunile din teste.
4. Adaugă cazurile deschise din matrice după ce sunt disponibile valorile de referință.
