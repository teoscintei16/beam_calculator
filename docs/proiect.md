# Fișierul proiectului (`*.grinzi`)

Cod: `beam_calculator/proiect.py` (independent de interfață, folosit și de teste și de CLI, vezi [cli.md](cli.md)).

Un proiect conține grinzile lucrate, simple sau continue, cu toate datele de intrare. E un fișier JSON (UTF-8), scris atomic: întâi `nume.grinzi.tmp`, apoi redenumit, deci o salvare întreruptă nu strică fișierul vechi.

## Structura

```text
Proiect
├─ format = "beam_calculator.proiect", versiune = 1
├─ model_etabs                  fișierul ETABS pe care s-a lucrat (avertizare dacă e deschis altul)
├─ combinatie_seismica          combinația pentru M max / M min
├─ combinatie_gravitationala    combinația pentru V_G
├─ ignorate                     șabloanele barelor ignorate, ex. ["dummy*"]
├─ perete_max                   limita peretelui traversat [m]
├─ reguli                       reguli de lanț pe etichete, ex. [["B28", "B48"]]
├─ note
├─ reguli_armare                regulile motorului de propunere (gol = implicite), vezi motor_armare.md
├─ antet                        datele lucrării pentru raport: lucrare, beneficiar, proiectant, cartușul …
└─ grinzi[]  GrindaProiect
   ├─ id, titlu ("B28 + B48"), etaj, sursa ("etabs" | "manual")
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
      │  ├─ armare {jos, st, dr}: [n1, Ø1, n2, Ø2, rânduri]
      │  ├─ etrieri: [[Ø, pas, ramuri], …]
      │  └─ surse: câmpurile citite din ETABS → sursa (marcajul albastru)
      ├─ reazem_st, reazem_dr: {tip, zona, dincolo} [m] (pentru desen)
      ├─ s0                        abscisa deschiderii pe lanț [m] (pentru ansamblu)
      ├─ etabs                     ce s-a citit din ETABS: stații, rânduri, avertizări
      └─ rezultat                  rezumatul ultimului calcul (ok, rapoarte, V_Rd,s, mesaje) sau null
```

## Reguli

- **Rezultatele se recalculează** la deschiderea proiectului, pentru deschiderile care aveau rezultat: calculul e determinist, deci rezultatul e același; `rezultat` din fișier e doar pentru citire directă (sau alte programe).
- La citirea unui fișier, câmpurile lipsă primesc valorile implicite, iar câmpurile necunoscute sunt ignorate; o versiune mai nouă decât cea suportată e refuzată cu mesaj.
- **Recitește din ETABS** recompune lanțul din etichete (numele unice se pot schimba între versiunile modelului) și actualizează geometria, DC, eforturile și reazemele; armarea și etrierii rămân. Dacă numărul de deschideri s-a schimbat, recitirea e refuzată: grinda se deschide din nou din schiță.
