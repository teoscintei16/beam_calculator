# Istoricul aplicației

## În lucru — interfața nouă

- Interfață nouă (`Porneste interfata noua.cmd` sau `grinzi-nou`): planul etajului ca ecran principal, grinda editabilă direct pe schiță, propunerea comparată pe schiță, avertizările grupate, raportul previzualizat. Interfața PySide6 rămâne, cu `--clasic`.
- Module care se pornesc și se opresc din Setări, cu profilurile Simplu, Complet și Personalizat. Verificările din normativ nu se pot opri.
- La deschidere, rezultatele salvate se refac cu verificările de acum. Interfața nouă spune câte grinzi au ieșit mai slab decât la salvare.
- Raportul arătat în liste și pe plan este cel mai mic dintre moment, tăiere și barele înclinate, cu verificarea din care vine.
- Motorul de propunere dă aceleași rezultate de circa zece ori mai repede (28 de grinzi: 54 s → 5 s).
- ETABS: se poate alege instanța când sunt mai multe deschise; combinațiile seismice care lipsesc din înfășurătoare sunt semnalate și se pot adăuga; clasa de ductilitate a cadrelor „Secondary” se alege la import, iar cea aleasă nu mai apare ca atenționare; selecția de afișare a tabelelor se restaurează după citire.
- Formulele raportului se pot scrie ca MathML; raportul din interfața nouă se deschide imediat. Semnul „≥” din nota de redistribuire în câmp apărea ca LaTeX brut.
- Serverul MCP cere pachetul `mcp` 1.x (`mcp>=1.10,<2`): versiunea 2 a schimbat interfața și serverul nu mai pornea.
- Diagramele de eforturi M și V stau sub grindă, la aceeași scară cu capacitatea, cu valorile la cursor (**Armare / Eforturi**). Forma vine din stațiile ETABS, salvate acum în proiect.
- Redistribuirile în plan și pe verticală se văd pe desen, înainte și după aplicare: cine cedează, cine preia și cât. Căutarea automată se poate opri.
- Schițele se exportă ca PDF, PNG sau SVG, pentru o grindă, un etaj sau tot proiectul.
- Importul din ETABS poate lua toate etajele deodată (437 de grinzi din 14 etaje în 28 s). O singură grindă se poate reciti din ecranul ei.
- Fereastra se deschide unde a fost închisă (se poate opri din Setări).
- Instalator fără Python și fără drepturi de administrator (`instalare/construieste.py`, `docs/instalator.md`): meniul Start, fișierele `.grinzi` și dezinstalarea din Windows. Un proiect deschis cu dublu clic apare direct la etaj.
- ETABS: momentul pe reazem se ia din nod, de la fața reazemului sau ca maxim al lor (Setări, `--moment-reazem`, `proiect reazeme`). Se schimbă și cu ETABS închis. Proiectele mai vechi rămân pe „din nod” și cer o recitire ca să se poată schimba.
- Eforturile vin numai din combinațiile alese: momentele din cea pentru calculul longitudinal, V_G din cea pentru forța tăietoare.
- Lista grinzilor în ecranul Grinda: căutare, filtre după stare, grinzile deschise. Săgețile merg în ordinea ei, pe etaje de sus în jos.
- Nume proprii pentru grinzi, pe un etaj sau pe toate. Potrivirea între etaje se face tot după etichete.
- Verificări noi: V_Rd,max (oprește grinda) și x_u ≤ 0.25 d (atenționare). Comparația cu normativele este în `docs/audit_calcul.md`.
- Articolul redistribuirii citat în raport și în documentație era greșit: P 100-1/2013, 5.2.3.3.3 (6), nu 5.2.3.3.2.
- `etabs importa --regula` putea salva regula cu barele altui lanț, când se importau mai multe deodată.
- Cod: straturi cu reguli verificate de teste (`docs/arhitectura.md`), operații descoperite automat și tipuri TypeScript generate.

## 0.2.0 — 2026-12-07

- `calcul --json` scrie `null` pentru rapoarte fără cerere. Toate comenzile emit JSON fără `Infinity` sau `NaN`.
- `propune --strict` verifică armarea selectată. `--toate` și `--pachet` calculează loturi cu o singură salvare. Soluțiile cu verificări picate sau cu avertizări de detaliere blochează salvarea în modul strict.
- Profilele pot selecta configurații exacte de bare pe rând. Verificarea geometriei și ordinea profilelor se aplică și acestor configurații.
- Proiectele pot păstra pachete pe niveluri, variante de schemă și proveniența eforturilor determinante. Fișierele `.grinzi` anterioare se pot deschide.
- Lungimile ax–ax și libere sunt distincte pentru importurile noi. Etrierii pot fi definiți, verificați și desenați pe zonele I, câmp și J.
- Comenzile ETABS acceptă `--pid` și `--xml`. Rezultatele păstrează combinația, obiectul, elementul și stația. CLI folosește din oficiu maximul M3 de la stațiile interioare disponibile.
- `redistribuire` compară diagrame statice semnate și raportează efectele la noduri. Opțional, compară verificările armării din proiect pe cele două stări ale diagramei.
- `raport --compact` include verificările, schemele native și numărul schițelor generate. Ieșirea identifică schițele lipsă.
- Versiunea include schimbările de pe GitHub privind redistribuirile, schița interactivă, propunerea automată a etrierilor și călăreții locali. Opțiunile de pachete și studiul pe diagrame semnate sunt disponibile alături de aceste funcții.

## 0.1.0

- Calculul grinzilor din beton armat, proiectele `.grinzi`, interfața PySide6, importul ETABS și propunerea automată a armării.
