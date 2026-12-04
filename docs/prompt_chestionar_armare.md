# Prompt: chestionarul care învață regulile mele de armare

> Copiază tot ce urmează după linie și dă-l AI-ului care scrie programul.

---

## Rolul tău

Ești un inginer software cu experiență în calculul structurilor din beton armat (Eurocod 2, P100-1). Construiește un
**program-chestionar** care învață, din alegerile mele, cum aleg armătura longitudinală a unei secțiuni de grindă.
Programul generează la nesfârșit situații de proiectare. Pentru fiecare îmi arată mai multe soluții de armare
**echivalente ca rezistență**, iar eu aleg soluția pe care aș pune-o în proiect. Din alegeri, programul își ajustează
un model de preferințe (scoring). Nu e machine learning greu: e un model de utilitate cu ponderi, actualizat după
fiecare răspuns. La final trebuie să-mi poată spune clar, în cuvinte și ca fișier de reguli, care e sistemul meu de
armare și cât de sigur e pe fiecare regulă.

Lucrează pe etape, cu teste la fiecare etapă. Pune întrebări doar dacă o decizie chiar îmi aparține. Altfel alege
varianta rezonabilă, notează-o în documentație și mergi mai departe.

## Context: unde se integrează

Am deja un calculator de grinzi în Python (repo `beam_calculator`) cu un motor de propunere a armării. Motorul alege
soluția după **criterii lexicografice** cu praguri, configurabile în `beam_calculator/propunere/reguli.py`, salvate ca
JSON cu `"format": "beam_calculator.reguli_armare"`. Cheile criteriilor sunt: `randuri`, `diametru_max` (cu `prag` și
`trepte`), `bare`, `randuri_mixte`, `diametre_distincte`, `bare_rand2`, `bare_rand3`, `bare_secundare`, `simetrie`,
`raport`, `arie`. Există și profile de relaxare (rânduri maxime, Ø maxim, bare pe rânduri, mix permis) și reguli
precum `bare_rand1_dupa_latime`, `mix_max_trepte` și `mix_min_bare_pe_diametru`.

- **Dacă lucrezi în acest repo:** pune programul într-un pachet nou, `beam_calculator/chestionar/`. Refolosește
  `beam_calculator/armare.py` (configurații, text „3Ø20 / 2Ø16”, arii, înălțimea utilă),
  `beam_calculator/propunere/candidati.py` (generarea rândurilor, încăperea în lățime) și
  `beam_calculator/propunere/zone.py` (`Sectiune.M_Rd`). Interfața e PySide6, ca restul aplicației. Citește întâi
  `docs/motor_armare.md` și `docs/reguli_armare/`.
- **Dacă pornești de la zero:** implementează formulele de mai jos, în Python 3.10+, cu PySide6 sau o interfață web
  locală.

Rezultatul final trebuie să poată fi **exportat în formatul de reguli al motorului**, ca să-l folosesc direct.

## Modelul de armare

**Reguli hard (le respectă orice soluție generată):** cel mult 2 rânduri; rândul 2 nu are mai multe bare decât
rândul 1; 3Φ14 e armarea minimă (cel puțin 3 bare în rândul 1, Φ ≥ 14); Φ ≤ 22 (Φ25 doar excepțional);
rânduri mixte cu 3 trepte între diametre doar de la Φ16 în sus.

- **Configurație** = listă de rânduri (1 sau 2), de la marginea întinsă spre interior. Un rând = una sau mai multe grupe
  (n, Ø). Rândurile pot fi **uniforme** („4Ø20”) sau **mixte** („2Ø22 + 2Ø18”, cu barele mari la colțuri, simetric).
  Notația textului: rândurile se despart cu „/” („3Ø20 / 2Ø16”), grupele cu „+”.
- **Diametre** disponibile (parametru): 12, 14, 16, 18, 20, 22, 25, 28, 32 mm.
- **Lățimea necesară** pentru un rând:
  `b_nec = 2·c_lat + 2·Ø_etrier + ΣØ + (n − 1)·s`, cu distanța liberă `s = max(Ø_max, d_g + 5 mm, 20 mm, s_vibrare)`.
  Toți termenii sunt parametri: `c_lat = 25`, `Ø_etrier = 8–10`, `d_g = 16`, `s_vibrare` între 0 și 50 mm.
- **Distanța verticală** între rânduri: `max(Ø, 25 mm)`, ca parametru.
- **Înălțimea utilă:** `d = h − c − Ø_etrier − y_G`, unde `y_G` e centrul de greutate al barelor, măsurat de la fața
  interioară a primului rând.
- **Momentul capabil** (bloc dreptunghiular, EC2):
  - `x = As·fyd / (0.8·b·fcd)`;
  - `MRd = As·fyd·(d − 0.4·x)`;
  - se verifică `x/d ≤ ξ_lim` (parametru, de exemplu 0.45 în zonele critice).
- **Procentele de armare:**
  - `ρmin = max(0.26·fctm/fyk, 0.0013)`, iar în zone critice DCM/DCH regula P100 `0.5·fctm/fyk`;
  - `ρmax` după P100.

  Ca parametri, pe clasa de ductilitate.

## Generarea situațiilor (la nesfârșit)

O **situație** conține: b, h, c, Ø etrier, clasa betonului, oțelul (B500C), DC, zona (reazem / câmp) și **MEd**.

1. **Contextul.** Eșantionează-l stratificat, ca să acopere tot spațiul:
   - b ∈ {200, 250, 300, 350, 400, 450, 500, 600};
   - h de la 350 la 900;
   - MEd ales între 25 % și 95 % din capacitatea maximă a secțiunii cu armătura permisă, ca să apară și cazuri
     ușoare, și cazuri grele.

   Ține evidența acoperirii pe celule (b × nivelul de solicitare × zonă) și favorizează celulele puțin vizitate.
2. **Candidații.** Enumeră exhaustiv configurațiile cu 1–2 rânduri, uniforme și mixte, care încap în b și respectă
   ρmin, ρmax și ξ_lim.
3. **Comparabilitatea** (foarte important: nu compar mere cu pere):
   - păstrează doar candidații cu `MRd/MEd ≥ 1`, apoi alege o **bandă îngustă** comună, de exemplu toți în
     [1.00; 1.10] sau cu diferența maximă între ei ≤ 0.06 (parametru);
   - dacă banda nu are destui candidați, regenerează situația; nu lărgi banda pe ascuns;
   - **afișează în mod obligatoriu** pentru fiecare soluție: As, MRd, MRd/MEd și abaterea față de cel mai mic As din
     set;
   - ocazional (de exemplu 1 din 8 întrebări, parametru) pune intenționat o **întrebare de calibrare** cu bandă
     largă. Ea măsoară cât surplus de armătură accept pentru o dispunere mai simplă. Marcheaz-o vizibil ca atare și
     tratează-o separat în model (trăsătura „surplus de As”).
4. **Alegerea setului de 3–5 soluții.**
   - Soluțiile să difere între ele în **dimensiuni de preferință**: număr de bare, Ø, rânduri, rând mixt sau nu,
     diametre distincte, umplerea rândului 1.
   - Nu pune variante aproape identice. Folosește o distanță pe trăsături și un set divers (de exemplu greedy
     max-min).
   - După primele ~30 de răspunsuri, alege seturile prin **învățare activă**: soluțiile pe care modelul actual e cel
     mai nesigur (utilități apropiate sau varianță mare a predicției), plus o parte aleatoare (explorare), ca să nu se
     blocheze.

## Ce văd și ce răspund

**Ecranul unei întrebări:**
- datele situației (b, h, c, beton, DC, zonă, MEd);
- 3–5 carduri de soluții, fiecare cu:
  - **desenul secțiunii la scară**: conturul, etrierul și barele pe rânduri, cu diametrele proporționale;
  - textul „3Ø20 / 2Ø16”;
  - As, MRd, MRd/MEd, distanța liberă minimă dintre bare și surplusul de As;
- ordinea cardurilor amestecată la fiecare întrebare.

**Răspunsurile mele:**
- aleg soluția ideală, cu clic sau tastele 1–5;
- opțional, ordonez toate soluțiile (drag & drop): un clasament dă mai multă informație decât o singură alegere;
- „sunt echivalente pentru mine”;
- „niciuna nu e acceptabilă”, cu motivul;
- **„niciodată așa”** pe o soluție: o regulă hard posibilă;
- **etichete de motiv**, opționale, prin bife: prea multe bare, bare prea groase, rând mixt, rândul 2 inutil,
  diametre prea multe, rând 1 prea plin sau prea gol, prea multă armătură, greu de executat; plus un comentariu
  liber.

**Modul „ghicește”:** înainte să afișeze alegerea mea, modelul își notează în secret predicția. După răspuns arată dacă
a ghicit. Acuratețea pe ultimele 50 de întrebări e măsura principală de „cât m-a înțeles”.

## Modelul de preferințe (scoring-ul care se ajustează)

### Trăsăturile unei soluții

Fiecare trăsătură e normalizată și are o funcție de calcul separată, ca să pot adăuga ușor altele:

- numărul total de bare și numărul de rânduri;
- barele din rândul 1 și din rândul 2;
- Ø max, Ø min și numărul de diametre distincte;
- rând mixt (da / nu, și pe ce rând);
- diferența de trepte dintre diametrele unui rând mixt și dintre rânduri;
- Ø din rândul 2 față de rândul 1 (mai mic / egal / mai mare);
- umplerea rândului 1: bare reale față de numărul maxim care încape în b și față de numărul „preferat după lățime”;
- rezerva de distanță liberă (mm peste minim);
- surplusul de As față de minimul din set și `MRd/MEd − 1`;
- masa de oțel (kg/m);
- simetria;
- barele de colț cele mai groase.

**Interacțiuni cu contextul:** aceleași trăsături înmulțite cu indicatori de context (b îngust / mediu / lat, solicitare
mică / mare, reazem / câmp), pentru că preferința pentru Ø mare poate depinde de lățime.

### Învățarea

- **Model principal:** utilitatea `U(s) = w · f(s)`. Probabilitatea de alegere e de tip **logit multinomial**
  (Bradley–Terry / Plackett–Luce pentru clasamente). Actualizarea e online după fiecare răspuns, cu regularizare L2
  și pas de învățare descrescător.
- **Incertitudinea:** păstrează o aproximare bayesiană (Laplace) a distribuției ponderilor, ca să ai încrederea pe
  fiecare pondere și să poți face învățarea activă.
- **„Echivalente”** = constrângere de utilități apropiate. **„Niciuna acceptabilă”** = toate sub un prag, cu motivul
  ca indiciu.
- **Reguli hard:** când apar câteva „niciodată așa” sau alegeri care exclud constant un tipar (de exemplu „rând mixt pe
  rândul 2”), programul **propune o regulă hard** („Nu folosești niciodată rânduri mixte pe rândul 2. Confirmi?”).
  Regulile confirmate devin filtre la generare. Cele respinse se notează, ca să nu mai fie propuse.
- **Modelul lexicografic paralel:** pentru că motorul meu folosește criterii lexicografice cu praguri, caută și cea
  mai bună **ordine lexicografică** dintre cheile motorului, cu `prag` / `trepte` pentru `diametru_max`, care explică
  alegerile. Folosește căutare greedy sau beam, evaluată prin acuratețea predicției.
  - Raportează **ambele modele** și acuratețea fiecăruia.
  - Spune-mi sincer dacă alegerile mele nu sunt lexicografice (de exemplu sunt compromisuri), adică dacă modelul liniar
    le prezice semnificativ mai bine.
- **Consistența:** repetă din când în când o întrebare deja pusă (cu ordinea schimbată), ca să estimezi zgomotul
  răspunsurilor mele. Semnalează contradicțiile și lasă-mă să le revizuiesc.
- **Reantrenarea de la zero:** toate răspunsurile se păstrează brut (situația, soluțiile, sămânța aleatoare,
  răspunsul, timpul de răspuns). Modelul se poate reconstrui oricând din jurnal, inclusiv după ce adaug trăsături
  noi.

## Ce îmi arată despre mine

**Un panou „Sistemul tău de armare”:**
- ponderile, cu intervalele de încredere, traduse în propoziții: „Preferi mai puține bare chiar cu un diametru mai mare,
  până la o treaptă de Ø (încredere mare)”, „Accepți până la ~8 % surplus de As pentru o dispunere pe un singur rând”;
- regulile hard confirmate;
- ordinea lexicografică găsită, cu praguri;
- curba de acuratețe în timp;
- harta de acoperire a contextelor: unde mai trebuie întrebări;
- situațiile în care modelul greșește cel mai des.

**Exportul:**
1. JSON-ul de reguli al motorului (`beam_calculator.reguli_armare`): ordinea și pragurile criteriilor, profilele,
   regulile hard (`mix_doar_rand1`, `mix_max_trepte`, `bare_rand1_dupa_latime` etc.);
2. JSON-ul cu modelul liniar (ponderile și trăsăturile), pentru un eventual scoring liniar în motor;
3. un raport text sau HTML cu „regulile mele”, în română.

Jurnalul se salvează automat după fiecare răspuns (JSON sau SQLite), fără să pierd nimic la închidere.

## Validarea (obligatorie)

- Teste unitare pentru: încăperea în lățime, d, MRd, ρ și generarea candidaților (inclusiv rândurile mixte).
- **Inginer virtual:** un simulator de răspunsuri cu ponderi cunoscute, sau cu o ordine lexicografică cunoscută, plus
  zgomot. Arată, cu test automat, că modelul recuperează preferințele în N întrebări. Arată și că învățarea activă
  ajunge la aceeași acuratețe cu mai puține întrebări decât alegerea aleatoare. Pune graficele în documentație.
- Test că toate soluțiile unui set respectă banda MRd/MEd și au aceleași date de situație.
- Rulări reproductibile cu sămânță fixă.

## Etape

1. Calculul secțiunii și generatorul de candidați, cu teste.
2. Generatorul de situații și de seturi comparabile, cu teste.
3. Interfața întrebării: desenul la scară, alegerea, clasamentul, etichetele, jurnalul.
4. Modelul liniar și actualizarea online, modul „ghicește” și inginerul virtual.
5. Incertitudinea, învățarea activă, regulile hard propuse și consistența.
6. Modelul lexicografic, panoul „Sistemul tău” și exporturile.
7. (Ulterior) **Extinderea pentru grinzi continue:** întrebări pe toată grinda, cu familii de armare, tranziții între
   reazeme și câmpuri, reazem comun și regula de 50 % din câmp. Arhitectura trebuie să permită asta de la început
   (trăsături la nivel de soluție, nu doar de secțiune).

La fiecare etapă: cod, teste care trec, o scurtă documentație (`docs/chestionar.md`) și ce rămâne deschis.
