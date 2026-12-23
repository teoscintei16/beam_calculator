# Fișierul proiectului (`*.grinzi`)

Cod: `beam_calculator/proiect.py` (independent de interfață, folosit și de teste și de CLI, vezi [cli.md](cli.md)).

Un proiect conține grinzile lucrate, simple sau continue, cu toate datele de intrare. E un fișier JSON (UTF-8), scris atomic: întâi `nume.grinzi.tmp`, apoi redenumit, deci o salvare întreruptă nu strică fișierul vechi. Înainte de înlocuire, versiunea anterioară se copiază în `nume.grinzi.bak`.

## Structura

```text
Proiect
├─ format = "beam_calculator.proiect", versiune = 1
├─ model_etabs                  fișierul ETABS pe care s-a lucrat (avertizare dacă e deschis altul)
├─ combinatie_seismica          combinația pentru M max / M min
├─ combinatie_gravitationala    combinația pentru V_G
├─ ignorate                     șabloanele barelor ignorate, ex. ["dummy*"]
├─ eforturi_reazem              „nod” | „fata” | „maxim” (etabs_input.md, 3a); lipsește = „nod”
├─ perete_max                   limita peretelui traversat [m]
├─ reguli                       reguli de lanț pe etichete, ex. [["B28", "B48"]]
├─ note
├─ reguli_armare                regulile motorului de propunere (gol = implicite), vezi motor_armare.md
├─ etaje                        etajele modelului ETABS, de sus în jos (redistribuirea pe verticală)
├─ antet                        datele lucrării pentru raport: lucrare, beneficiar, proiectant, cartușul …
└─ grinzi[]  GrindaProiect
   ├─ id, titlu ("B28 + B48" sau numele dat de utilizator), etaj, sursa ("etabs" | "manual")
   ├─ titlu_initial              etichetele, când grinda are nume propriu; altfel gol
   ├─ lant_id (numele unice ETABS), membri (etichetele, inclusiv barele ignorate)
   ├─ materiale  {beton, fyk, fyd, gamma_Rd, c_inf, c_sup, e}
   ├─ armare_continua            armătura de pe reazemele interioare e comună
   ├─ avertizari                 ale lanțului (pereți traversați etc.)
   └─ deschideri[]  DeschidereProiect
      ├─ index (1, 2, …), eticheta, nume
      ├─ intrari
      │  ├─ b, h [mm], L [m], dc ("DCH" | "DCM" | "")
      │  ├─ eforturi {I, camp, J} × {M_max, M_min, V_G} [kNm, kN]
      │  ├─ statii {I, camp, J} [m]
      │  ├─ V_calcul {I, J} × {V, V_seism} [kN] sau null – forța tăietoare din combinațiile momentului
      │  ├─ armare {jos, st, dr}: [n1, Ø1, n2, Ø2, rânduri]
      │  ├─ etrieri: [[Ø, pas, ramuri], …]
      │  ├─ inclinate: [n pe direcție, Ø] sau null – barele înclinate (±45°)
      │  ├─ L0: lumina impusă [m] sau null (automat: L − zonele rigide la ETABS, altfel L)
      │  ├─ redistribuire_verticala: [{grup, sens ("J" | "I"), dk, rol, tinta, grinda}, …] sau null –
      │  │    transferurile cu grinzile aliniate de pe alte etaje; factorul sensului = 1 + Σ dk
      │  └─ surse: câmpurile citite din ETABS → sursa (marcajul albastru)
      ├─ reazem_st, reazem_dr: {tip, zona, dincolo} [m] (pentru desen)
      ├─ s0                        abscisa deschiderii pe lanț [m] (pentru ansamblu)
      ├─ etabs                     ce s-a citit din ETABS: stații, rânduri, avertizări
      └─ rezultat                  rezumatul ultimului calcul (ok, rapoarte, V_Rd,s, mesaje) sau null;
                                   sectiuni.st/dr.redistribuire = {rol, cu, deficit, ok, raport_final, motiv}
                                   pe un reazem comun cu redistribuire (ok-ul deschiderii o include)
```

## Reguli

- **Rezultatele se recalculează** la deschiderea proiectului, pentru deschiderile care aveau rezultat: calculul e determinist, deci rezultatul e același; `rezultat` din fișier e doar pentru citire directă (sau alte programe).
- La citirea unui fișier, câmpurile lipsă primesc valorile implicite (și materialele unei grinzi), iar câmpurile necunoscute sunt ignorate; o versiune mai nouă decât cea suportată e refuzată cu mesaj. Un fișier cu structură neașteptată (editat de mână, trunchiat) dă „Proiectul e deteriorat…”, nu o eroare internă; id-urile de grindă duble primesc id-uri noi.
- Regulile de armare ale proiectului se verifică la citire (tip și limite pe fiecare câmp); dacă nu sunt valide, interfața folosește regulile implicite și spune asta în bara de stare, iar CLI-ul se oprește cu mesaj.
- **Import / export de grinzi** (`importa_grinzi`, `proiect_cu_grinzi`, folosite de interfață și de CLI): copiile au id-uri noi; o grindă care există deja (`cheie_grinda`: lanț + etaj, sau titlu + etaj) se redenumește „… (2)” și se dezleagă de lanț, se sare sau se înlocuiește. Un proiect gol preia modelul ETABS al grinzilor importate.
- **Armătura introdusă** (manual, din ETABS, dintr-un proiect vechi) se verifică față de regulile hard ale programului (`abateri_reguli`): cel mult 2 rânduri, rândul 2 fără mai multe bare decât rândul 1. Abaterile apar ca avertizări în Rezultate și în `calculeaza` din CLI; calculul rămâne valid.
- **Numele propriu** (`redenumeste`) înlocuiește `titlu`; etichetele rămân în `titlu_initial`. După ele se recunoaște aceeași grindă pe alt etaj (`GrindaProiect.identitate`), deci redistribuirea pe verticală nu depinde de nume. Un nume nu se poate repeta pe același etaj.
- **Recitește din ETABS** recompune lanțul din etichete (numele unice se pot schimba între versiunile modelului) și actualizează geometria, DC, eforturile și reazemele; armarea și etrierii rămân. Dacă numărul de deschideri s-a schimbat, recitirea e refuzată: grinda se deschide din nou din schiță.
