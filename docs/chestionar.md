# Chestionarul preferințelor de armare

Program local Python 3.10+ / PySide6, integrat în ramura care conține motorul de propunere.
Învață alegeri pe **secțiuni**, nu dimensionează automat un proiect. Nu modifică regulile proiectului
deschis; acestea se importă explicit după export.

## Pornire

```powershell
python -m pip install -e ".[chestionar,test]"
python -m beam_calculator.chestionar
```

Pe Windows se poate deschide și `Porneste chestionarul.cmd`. În calculator:
**Setări → Chestionarul preferințelor de armare…**. Nu este necesar ETABS.

Jurnal implicit: `~/.beam_calculator/chestionar.sqlite`. Pentru sesiuni independente:

```powershell
python -m beam_calculator.chestionar --jurnal sesiunea_mea.sqlite --seed 42
python -m beam_calculator.chestionar --jurnal alta_sesiune.sqlite --config parametri.json
python -m beam_calculator.chestionar --jurnal sesiunea_mea.sqlite --export exportul_meu
```

Tabul **Parametri și domeniu** permite editarea parametrilor JSON și crearea unei sesiuni noi.
Fișierul existent nu este suprascris. Parametrii unei sesiuni începute rămân fixați pentru reproductibilitate.
Un jurnal poate fi deschis de un singur proces; închide interfața înainte de exportul CLI.

## Utilizare

1. Selectează un card, eventual bifează motive și „niciodată așa”, apoi trimite alegerea.
   Tastele 1–5 trimit direct cardul respectiv; nu acționează în câmpul de comentariu.
2. Opțional, ordonează lista prin drag & drop și trimite clasamentul complet.
3. „Echivalente” apropie utilitățile; „niciuna” cere un motiv și coboară acceptabilitatea tuturor variantelor.
4. Predicția ambelor modele este scrisă în jurnal **înainte** de răspuns. Modul „ghicește” o dezvăluie după trimitere.
5. „Sistemul tău” arată acuratețea, intervalele ponderilor, ordinea lexicografică și acoperirea.
   În istoric, dublu clic revizuiește alegerea, păstrând răspunsul original.

![Interfața chestionarului](chestionar_validare/interfata.png)

## Etapa 1 — secțiune și candidați

`sectiune.py` reutilizează `armare.py`, enumeratorul din `propunere/candidati.py` și `Sectiune.M_Rd`.
Se enumeră exhaustiv configurațiile **profilului afișat**, inclusiv rândurile mixte interioare.
Implicit: diametre 12…32 mm, maximum 3 rânduri, maximum 6/4/4 bare, maximum 3 trepte pe un rând mixt.
Profilul poate fi schimbat explicit; nu există trunchiere ascunsă a candidaților rezistenți.
Motorul existent limitează enumerarea la maximum 12 bare pe rând; validarea parametrilor respectă această limită.
Un buget explicit (`max_configuratii`, implicit 1.000.000) refuză înainte de enumerare profilele care ar depăși
resursele admise. Se afișează eroare și numărul estimat, fără trunchiere sau lărgirea benzii.

Lățimea necesară include acoperirea laterală, etrierul, diametrele și spațiul liber
`max(Ømax, dg+5, 20, s_vibrare)`. Desenul folosește aceleași diametre și spații reale, cu aceeași scară pe ambele axe.
Centrele barelor dintr-un rând sunt aliniate, ca în nucleul existent. Distanța verticală liberă comună
este `max(vertical, Ømax_configurație)`: alegere conservatoare, compatibilă cu API-ul nucleului.

`d` se calculează la centrul de greutate al tuturor ariilor. MRd folosește blocul dreptunghiular din prompt,
cu fyd = 500/1,15; betoanele sunt cele din `materiale.py`. Verificările suplimentare sunt încăperea pe înălțime,
ρmin, ρmax și x/d. Armăturile inferioare se desenează în câmp, cele superioare pe reazem.

### Limitele P100 și ipotezele explicite

[P100-1/2013, textul publicat, pp. 101–102 și 109](https://www.migs.ro/wp-content/uploads/2024/04/normativ-P100-12013.pdf#page=99)
prevede limita x/d = 0,25 în zonele critice, inclusiv prin trimitere pentru DCM.
De aceea `xi_critic` este implicit 0,25 pentru DCM/DCH, iar `xi_lim` general rămâne 0,45.
Pentru modelul simplu armat, limita echivalentă este
`ρmax_efectiv = min(ρmax_configurat_DC, 0,8 · ξ_lim · fcd/fyd)`.
Plafoanele ρ configurate sunt limite suplimentare de explorare, nu constante normative universale.
Minimul 0,5 fctm/fyk se aplică DCM/DCH pe deschidere; DCL folosește max(0,26 fctm/fyk, 0,0013).
Diametrul minim implicit este 14 mm pentru DCM/DCH și 12 mm pentru DCL.

Calculul privește o singură față întinsă și nu creditează armătura comprimată.
Nu verifică cerințele complete de armare bilaterală, ancorare, confinare, forță tăietoare sau noduri.
Referința normativă a implementării este ediția 2013, conform repo-ului; nu declară conformitate cu orice ediție ulterioară.

Teste: formule independente pentru lățime/d/MRd/ρ, rânduri mixte pe ambele rânduri,
respingere la geometrie imposibilă, ρmin, limita critică și diametrul minim.

## Etapa 2 — întrebări comparabile

`intrebari.py` eșantionează 48 de celule: 8 lățimi × 3 niveluri × 2 zone.
Probabilitatea de vizitare este proporțională cu `1/(1+vizite)^2`. Înălțimile sunt 350…900 mm în pași de 50;
se variază betonul, acoperirea și etrierul. MEd este 25…95% din cel mai mare MRd admis al contextului.

O întrebare obișnuită are toate rapoartele în [1,00; 1,10], **și** dispersia ≤0,06.
Lipsa variantelor produce un context nou, fără lărgirea benzii. După 80 de încercări nereușite se afișează
o eroare explicită, nu o întrebare invalidă. La fiecare 8 întrebări se folosește banda de calibrare [1,00; 1,50].
Cardurile arată As, MRd, raportul, surplusul față de As minim **din cardurile afișate** și spațiul liber.

După enumerare și filtrare, cel mult 160 de candidați intră în selecția diversă greedy max–min.
Se cer distanțe de cel puțin 0,08 în spațiul normalizat al dispunerii; costul cantității nu intră în distanță.
Selecția finală are 3–5 carduri, amestecate reproductibil. Testele verifică banda, unicitatea și reevaluarea
tuturor cardurilor în exact același context.

## Etapa 3 — interfață și jurnal

`gui.py`: patru taburi, desene QPainter, carduri, taste, clasament prin drag & drop, motive, comentariu,
marcaje „niciodată”, istoric și revizuire. Enumerarea se execută într-un QThread; nu blochează interfața.
`jurnal.py`: SQLite WAL, synchronous FULL, tranzacție la fiecare eveniment, blocare interproces.
Sunt salvate contextul, configurațiile, sămânța, parametrii, ordinea afișată, predicțiile, răspunsul, motivele,
comentariul și timpul activ de răspuns în secunde. La redeschidere, întrebarea neterminată este recuperată.
Reviziile sunt evenimente suplimentare; nu șterg răspunsul original.

Teste Qt fără ecran: randare, alegere prin tastă, clasament reordonat, redeschidere și persistență.
Timpul de răspuns după redeschidere măsoară intervalul activ de la redeschidere, nu timpul cât aplicația a fost închisă.

## Etapa 4 — model liniar și inginer virtual

`trasaturi.py` oferă funcții separate înregistrate prin decorator: bare, rânduri, distribuție pe rânduri,
diametre, mix, trepte, relația rândului 2 cu primul, umplere, abatere de la tabelul de referință, rezervă,
surplusuri, masă, simetrie și colțuri. Contextul are indicatori de lățime, solicitare și zonă.
Interacțiunile sunt scalate cu 1/3 pentru o regularizare efectivă mai puternică. Toate scalările sunt fixe și exportate.
La rândurile mixte, capacitatea de umplere folosește diametrul mediu al rândului și distanța minimă dată de Ømax.

`model.py`: logit multinomial / Plackett–Luce, SGD cu pas descrescător și regularizare L2.
Surplusul As, surplusul MRd și masa sunt activate **numai la calibrare**, inclusiv interacțiunile lor.
„Echivalente” penalizează dispersia utilităților. „Niciuna” folosește un prag logistic de acceptabilitate.
La „niciuna”, etichetele de motiv dau corecții slabe pe trăsăturile corespunzătoare; nu devin filtre hard.
Comentariile sunt păstrate pentru interpretare/revizie și nu sunt transformate automat în reguli.

`simulator.py` folosește 100 de întrebări de armare pentru antrenare și alte 60 pentru test, 5 rulări,
zgomot de 5%, sămânță 19. Pool-ul de antrenare este reutilizat până la 600 de răspunsuri, identic între strategii.
Un test separat recuperează direcția unui vector de utilitate cunoscut pe date logit cu zgomot probabilistic,
cu cosinus >0,98 și acuratețe >92% pe 1000 de seturi noi.

## Etapa 5 — incertitudine, selecție activă și consistență

Precizia diagonală acumulează curbura likelihood-ului plus priorul L2. Intervalele `w ± 1,96/sqrt(precizie)`
sunt o aproximație Laplace diagonală, **nu** un posterior complet: corelațiile dintre trăsături sunt ignorate.
Simetria și colțurile groase sunt impuse de generator și nu pot fi identificate ca preferințe din acest profil.
Ponderile singure nu identifică perfect compromisurile atunci când trăsăturile sunt corelate.

După 30 de răspunsuri, se compară 12 seturi diverse prin incertitudinea diferenței de utilitate dintre primele
două soluții, penalizată de marja lor: `var(U1-U2)/(1+(U1-U2)^2)`. 25% rămâne explorare aleatoare.

După 3 marcaje „niciodată” sau 12 alegeri de evitare fără acceptări ale tiparului, programul propune o regulă.
Tiparele disponibile: mix doar în primul rând, fără mix, maximum două rânduri, maximum Ø25, limita treptelor
unui rând mixt, maximum de bare în primul rând pe intervale de lățime. **Doar confirmarea aplică filtrul.**
Respingerea se păstrează; anularea amână propunerea. Dovezile din marcaje rămân sugestii, nu certitudini.

La fiecare 13 întrebări se repetă o întrebare admisă de filtrele curente, cu cardurile reordonate.
Consistența se compară prin configurație, nu prin indexul cardului. Contradicțiile sunt marcate în istoric.
Reconstrucția recalculează trăsăturile din soluțiile brute și aplică ultima revizie a fiecărui răspuns.

## Etapa 6 — model lexicografic, raport și export

`lexicografic.py` folosește exact `metrici` și `compara` din motor. Beam search (lățime 5) caută ordinea tuturor
celor 11 criterii și praguri Ømax: prag de bare 0/1/2/3/6, trepte 1/2/3. Se optimizează concordanța perechilor;
clasamentele furnizează toate perechile. Reajustarea se face la fiecare 10 răspunsuri, iar predicțiile afișate
sunt cele înregistrate înainte de răspuns. Egalitățile lexicografice au o ordine canonică, independentă de carduri.
Comparatorul cu praguri poate avea cicluri; se păstrează semantica de sortare a motorului, fără a pretinde ordine unică.

Acuratețea principală folosește ultimele 50 de alegeri independente; repetițiile și răspunsurile revizuite sunt
excluse. Calibrarea este raportată și separat. Diferența între modele folosește testul McNemar exact bilateral
(p<0,05, minimum 30 de observații); nu se declară non-lexicografic doar din acuratețea de antrenare.

Exporturi:

* `reguli_armare.json`: formatul real `beam_calculator.reguli_armare`, verificat prin `Reguli.incarca`;
  ordinea și pragurile învățate pentru grinzi simple, profilul configurat, filtrele hard confirmate.
* `model_liniar.json`: ponderi, ordine trăsături, scalări, precizie, intervale și versiune.
* `regulile_mele.txt`: explicații în română, performanță, dovezi, acoperire și contexte cu erori.
* `parametri_chestionar.json` și `note_export.txt`: configurație și limitele transferului către motor.

Profilele de relaxare și tabelul de referință nu sunt prezentate ca „învățate” fără dovezi.
Exportul folosește un profil explicit de explorare; un prag de bare pe lățime confirmat activează tabelul doar
cu limitele confirmate, iar celelalte intervale păstrează plafonul explorat. Pentru minimum de diametru,
motorul nu are setări pe DC, deci exportul folosește conservator maximul limitelor. ξ/ρ nu sunt chei ale
motorului existent; rămân în fișierul de parametri al chestionarului. Criteriile pentru grinzi continue nu sunt învățate aici.

## Validare reproductibilă

```powershell
python -m pytest -q
python -m beam_calculator.chestionar.simulator
```

Rezultatele brute: [rezultate.json](chestionar_validare/rezultate.json).

![Învățare activă versus aleatoare](chestionar_validare/invatare.png)

În benchmark-ul inclus, media atinge 75% la 160 de răspunsuri cu selecție activă și 180 cu selecție aleatoare.
La 600 de răspunsuri: 81% activ versus 77% aleator. Ordinea lexicografică reproduce 93,3% din alegerile
inginerului lexicografic pe setul separat de test. Sunt rezultate ale acestui benchmark, nu garanții pentru
orice utilizator; curbele au fluctuații și diferențele mici nu sunt prezentate ca semnificative statistic.

## Ce rămâne deschis

Etapele 1–6 au cod, teste și interfață. Aproximația diagonală, căutarea lexicografică euristică și profilul limitat
definesc domeniul versiunii curente. Limitele de proiectare și profilele nu sunt deduse automat din preferințe.

Etapa 7 este ulterioară: întrebări pe grinzi continue, familii, tranziții, reazeme comune și regula de 50%.
Modelul matematic primește matrici de trăsături și nu depinde de secțiune; extinderea adaugă un tip de soluție
la nivel de grindă, extractorii și generatorul corespunzător, fără schimbarea algoritmului de învățare.
Jurnalul trebuie versionat la introducerea acestui tip; datele brute existente pot fi reconstruite în continuare.
