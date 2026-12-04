# Planul următor: redistribuirile (decizie 04.12.2026)

Mărirea secțiunii este **respinsă** ca soluție: programul nu o propune; caută întâi toate redistribuirile de mai jos.

## Limitele implicite noi

| Redistribuire | Limită implicită | Observații |
|---|---|---|
| În elevație (pe verticală) | **5 %**, ±2 etaje | cascada rămâne opțiune |
| În plan (grinzi paralele de pe același etaj) | **5 %** | nou |
| Reazem → câmp (moment negativ → pozitiv) | **10 %** | există (`redistribuire_camp_limita`) |

## Stare (implementat 04.12.2026)

Toate punctele de mai jos sunt implementate: alinierea strictă (poziția în plan salvată la import), modulul în plan,
ordinea automată (`rezolva`, butonul „Alte redistribuiri → Automat”), limita combinată (decizie:
`redistribuire_reducere_maxima` = 20 %, modificabilă în reguli), δ pe reazemul comun corectat, fără mesaje de mărire
a secțiunii; în plus redistribuirea aleasă manual în tabul „Schiță interactivă” (săgeți trase pe schiță). Detalii: motor_armare.md.

## De făcut (planul inițial)

1. **Elevație – aliniere strictă**: aceeași etichetă ETABS (label) la etaje diferite **și aceeași poziție în plan**
   (coordonatele capetelor din ETABS, cu toleranță). Azi se compară doar titlul și lungimile; trebuie salvate
   coordonatele la import (`etabs importa` / `reciteste`) și verificate în `redistribuire_verticala.aliniate`.
   Limita implicită: `redistribuire_verticala_limita` = 0.05.
2. **Redistribuire în plan** (modul nou, opțiune oprită implicit, reguli proprii):
   - donatori = grinzile de pe **același etaj**, **paralele** (aceeași direcție, toleranță unghiulară), care
     acționează pe aceeași direcție seismică;
   - limita **5 %** pe grindă; suma momentelor (forța tăietoare de etaj pe direcție) se păstrează;
   - același tipar ca la verticală: analiză, dialog, aplică / anulează, re-armare, schiță în plan, CLI, raport.
3. **Ordinea încercărilor** la o grindă insuficientă: reazeme ale grinzii → reazem → câmp (10 %) → în plan (5 %) →
   în elevație (5 %, ±2), combinate; mesaj clar dacă tot nu ajunge (fără propunerea de mărire a secțiunii).
4. De verificat: limitarea sumei reducerilor combinate pe aceeași secțiune (de decis cu utilizatorul).
5. Rerulare pe proiectul real și raportul E3; B77 + B126 la E4–E6 sunt cazul de test. (Făcut: `verificare_E3_E11/`,
   local – 324 / 324 grinzi verificate; vezi HANDOFF.md.)
