# Algoritm de calcul – grinzi simple din beton armat (gruparea seismică)

| | |
|---|---|
| **Versiune** | 1.1 – 03.12.2026 (din dosarul de lucru v2.3; termenii explicați la fiecare formulă) |
| **Origine** | Logica foii `B4` din `Calcul_grinzi.xlsx`, corectată și completată cu deciziile de proiectare din 03.12.2026 |
| **Domeniu** | Grinzi simple (necuplate), dimensionate la capete pentru eforturile din gruparea seismică, cu forța tăietoare din capacitate |
| **Stare normativă** | Armarea minimă după EN 1998-1 / EN 1992-1-1; avertizarea „grindă de cuplare” după CR 2-1-1.1/2022. **Verificat cu P100-1 de utilizator (04.12.2026).** |
| **Unități** | mm, N/mm², kN, kNm, m (doar pentru $L$). Separator zecimal „.” |

---

## 1. Domeniu și ipoteze

1. Se verifică **trei secțiuni** ale grinzii:
   - **jos** – armarea inferioară, moment pozitiv; o singură armare pentru ambele capete;
   - **st** – armarea superioară la capătul stâng, moment negativ;
   - **dr** – armarea superioară la capătul drept, moment negativ.
2. Secțiune dreptunghiulară $b \times h$, simplu armată la încovoiere. Armătura comprimată se neglijează.
3. Bloc rectangular de compresiuni cu $\lambda = 0.8$ și $\eta = 1.0$.
4. Cel mult **2 rânduri** de bare longitudinale pe secțiune.
5. Forța tăietoare de proiectare se obține **din capacitate**, din momentele capabile de la capete, plus forța tăietoare gravitațională.
6. Etrierii lucrează cu $\cot\theta = 1$ ($\theta = 45°$) și $z = 0.9\,d$.
7. Armarea necesară $A_{s,nec}$ este **orientativă**: e calculată cu brațul de pârghie $d$. Verificarea propriu-zisă se face prin $M_{Rd} \ge M_{Ed}$.

**În afara algoritmului:** verificarea în câmp; $V_{Rd,max}$ (compresiunea bielelor); $\rho_{max}$; lungimea zonelor critice și regulile de detaliere ale etrierilor; grinzile de cuplare propriu-zise (doar avertizare).

---

## 2. Date de intrare

### 2.1 Eforturi din calculul structural (ETABS)

Inginerul le extrage din modelul de calcul.

| Simbol | Descriere | Combinație | Unitate |
|---|---|---|---|
| $M_{max,0}$, $M_{max,L}$ | moment $M_3$ **maxim** la capătul stâng / drept | înfășurătoarea seismică (ENVE) | kNm |
| $M_{min,0}$, $M_{min,L}$ | moment $M_3$ **minim** la capătul stâng / drept | înfășurătoarea seismică (ENVE) | kNm |
| $M_{max,câmp}$ | moment $M_3$ **maxim** în câmp (stația cea mai apropiată de $L/2$) | înfășurătoarea seismică (ENVE) | kNm |
| $V_G(0)$, $V_G(L)$ | forța tăietoare $V_2$ la capete | gravitațională din gruparea seismică (GS) | kN |

Valorile „la capăt” sunt cele din nod, de la fața reazemului sau maximul lor, după alegerea din proiect (`docs/etabs_input.md`, 3a).

### 2.2 Geometrie și materiale

| Simbol | Descriere | Unitate | Implicit / observații |
|---|---|---|---|
| $b$, $h$ | lățimea și înălțimea secțiunii | mm | — |
| $L$ | lungimea grinzii (pentru $V_M$ și criteriul $l_{cl}/h$) | m | introdusă de utilizator; poate fi preluată din ETABS |
| clasa betonului | → $f_{ck}$, $f_{ctm}$, $f_{ctk,0.05}$ | — | din tabelul claselor de beton |
| $f_{cd}$ | $f_{ck}/\gamma_c$ | N/mm² | $\gamma_c = 1.5$, $\alpha_{cc} = 1.0$ (ca în fișierul sursă) |
| $f_{ctd}$ | $f_{ctk,0.05}/\gamma_c$ | N/mm² | $\alpha_{ct} = 1.0$ |
| $f_{yk}$ | limita de curgere caracteristică a oțelului | N/mm² | 500 (B500, ca în fișierul sursă) |
| $f_{yd}$ | $f_{yk}/\gamma_s$ | N/mm² | 435 ($\gamma_s = 1.15$) |
| DC | clasa de ductilitate: DCL / DCM / DCH | — | — |
| $\gamma_{Rd}$ | factor de suprarezistență pentru forța tăietoare din capacitate | — | **introdus de utilizator** (fișierul sursă: 1.2) |

### 2.3 Armare

| Simbol | Descriere | Unitate | Implicit / observații |
|---|---|---|---|
| $n_{1,k}\,Ø_{1,k} + n_{2,k}\,Ø_{2,k}$ | armarea longitudinală a secțiunii $k \in \{jos, st, dr\}$ (2 grupe de bare) | buc, mm | — |
| $n_{rânduri,k}$ | 1 sau 2 rânduri. La 2 rânduri: grupa 1 = rândul **exterior**, grupa 2 = rândul **interior** | — | 1 |
| $c_{inf}$ | acoperirea la partea inferioară (secțiunea **jos**) | mm | **implicit și minim 20** |
| $c_{sup}$ | acoperirea la partea superioară (secțiunile **st**, **dr**) | mm | **implicit și minim 20** |
| $e$ | distanța liberă verticală între cele 2 rânduri | mm | **implicit 25 – se afișează „(implicit)”**; utilizatorul o poate suprascrie |
| seturi de etrieri $j = 1 \dots m$: $Ø_{w,j}$, $s_j$, $n_{r,j}$ | diametru, pas, număr de ramuri; pot fi 2 sau mai multe seturi, fiecare cu pasul lui | mm, mm, buc | — |

---

## 3. Algoritm pas cu pas

### Pasul 1 – Momente de calcul

$$M_{Ed,jos} = \max\left(\left|M_{max,0}\right|,\ \left|M_{max,L}\right|,\ \left|M_{max,câmp}\right|\right), \qquad M_{Ed,st} = \left|M_{min,0}\right|, \qquad M_{Ed,dr} = \left|M_{min,L}\right|$$

unde:

- $M_{Ed,jos}$ – momentul de calcul pentru armarea inferioară (secțiunea **jos**), kNm;
- $M_{Ed,st}$, $M_{Ed,dr}$ – momentele de calcul pentru armarea superioară la capătul stâng / drept, kNm;
- $M_{max,0}$, $M_{max,L}$ – momentul $M_3$ maxim din înfășurătoarea seismică (ENVE) la capătul stâng (stația 0) / drept (stația $L$), kNm;
- $M_{min,0}$, $M_{min,L}$ – momentul $M_3$ minim din înfășurătoarea seismică (ENVE) la capătul stâng / drept, kNm;
- $M_{max,câmp}$ – momentul $M_3$ maxim din înfășurătoarea seismică (ENVE) în câmp, kNm.

Armarea inferioară se verifică la cel mai mare moment pozitiv de pe grindă: la grinzile guvernate de încărcările gravitaționale acesta este în câmp, la cele guvernate de diagrama seismică poate fi pe reazem. *(Completare 03.12.2026: inițial $M_{Ed,jos}$ lua doar capetele.)*

**Redistribuirea pe verticală** (opțională, NP 007/2025, 4.1.6; modulul `redistribuire_verticala.py`): dacă grinda are transferuri cu grinzile aliniate de pe etajele vecine, momentele de capăt se înmulțesc înainte de pasul 1 cu factorii sensului lor: $M_{max,0}$ și $M_{min,L}$ cu $k_J$ (sensul cu moment negativ la dreapta), $M_{min,0}$ și $M_{max,L}$ cu $k_I$ (sensul cu moment negativ la stânga), $1 - p \le k \le 1 + p$, cu $p$ limita din reguli (implicit 10 %, cel mult 30 %). Momentul din câmp rămâne neschimbat. Calculul semnalează factorii într-un mesaj, iar raportul într-o notă la pasul 1.

### Pasul 2 – Înălțimea utilă

Acoperirea depinde de fața întinsă:

$$c_{jos} = \max(c_{inf},\ 20), \qquad c_{st} = c_{dr} = \max(c_{sup},\ 20), \qquad Ø_{w,max} = \max_j Ø_{w,j}$$

unde:

- $c_{jos}$, $c_{st}$, $c_{dr}$ – acoperirea de calcul a secțiunii jos / stânga / dreapta, mm;
- $c_{inf}$ – acoperirea introdusă pentru partea inferioară a grinzii, mm (implicit și minim 20);
- $c_{sup}$ – acoperirea introdusă pentru partea superioară a grinzii, mm (implicit și minim 20);
- 20 – acoperirea minimă admisă de algoritm, mm;
- $Ø_{w,max}$ – diametrul maxim al etrierilor, dintre toate seturile, mm;
- $Ø_{w,j}$ – diametrul etrierilor din setul $j$, mm.

**Un rând de bare:**

$$d_k = h - c_k - Ø_{w,max} - \frac{\max(Ø_{1,k},\ Ø_{2,k})}{2}$$

unde:

- $d_k$ – înălțimea utilă a secțiunii $k$ ($k$ = jos, st, dr), mm;
- $h$ – înălțimea secțiunii grinzii, mm;
- $c_k$ – acoperirea de calcul a secțiunii $k$ (de mai sus), mm;
- $Ø_{w,max}$ – diametrul maxim al etrierilor, mm;
- $Ø_{1,k}$, $Ø_{2,k}$ – diametrele barelor longitudinale din grupele 1 și 2 ale secțiunii $k$, mm.

**Două rânduri de bare**, cu $d$ la centrul de greutate al armăturii întinse:

$$y_1 = c_k + Ø_{w,max} + \frac{Ø_1}{2}, \qquad y_2 = c_k + Ø_{w,max} + Ø_1 + e + \frac{Ø_2}{2}$$

$$d_k = h - \frac{A_1 y_1 + A_2 y_2}{A_1 + A_2}, \qquad A_i = n_i \frac{\pi Ø_i^2}{4}$$

unde:

- $y_1$, $y_2$ – distanța de la fața întinsă a secțiunii la axa barelor din rândul exterior (1) / interior (2), mm;
- $c_k$ – acoperirea de calcul a secțiunii $k$, mm;
- $Ø_{w,max}$ – diametrul maxim al etrierilor, mm;
- $Ø_1$, $Ø_2$ – diametrul barelor din rândul exterior (grupa 1) / interior (grupa 2), mm;
- $e$ – distanța liberă verticală dintre cele două rânduri, mm (implicit 25, semnalat);
- $d_k$ – înălțimea utilă a secțiunii $k$, mm;
- $h$ – înălțimea secțiunii grinzii, mm;
- $A_1$, $A_2$ – aria barelor din rândul 1 / 2, mm²;
- $n_i$ – numărul de bare din rândul $i$;
- $\pi$ – constanta 3.14159….

Pentru forța tăietoare se folosește înălțimea utilă minimă:

$$d_{min} = \min(d_{jos},\ d_{st},\ d_{dr})$$

unde:

- $d_{min}$ – înălțimea utilă minimă a grinzii, mm;
- $d_{jos}$, $d_{st}$, $d_{dr}$ – înălțimile utile ale secțiunilor jos / stânga / dreapta, mm.

### Pasul 3 – Coeficientul minim de armare

| Clasa de ductilitate | $\rho_{min}$ | Sursă |
|---|---|---|
| DCM, DCH | $0.5\,\dfrac{f_{ctm}}{f_{yk}}$ | EN 1998-1, 5.4.3.1.2(5)P, ec. (5.12) |
| DCL | $\max\left(0.26\,\dfrac{f_{ctm}}{f_{yk}},\ 0.0013\right)$ | EN 1992-1-1, 9.2.1.1(1), ec. (9.1N) |

unde:

- $\rho_{min}$ – coeficientul minim de armare longitudinală întinsă (adimensional, raportat la $b\,d$);
- $f_{ctm}$ – rezistența medie la întindere a betonului, N/mm²;
- $f_{yk}$ – limita de curgere caracteristică a oțelului, N/mm²;
- 0.0013 – valoarea minimă absolută a coeficientului de armare pentru DCL.

### Pasul 4 – Armarea necesară (orientativă)

$$A_{s,nec,k} = \max\left(\frac{M_{Ed,k}\cdot 10^6}{f_{yd}\,d_k},\ \ \rho_{min}\,b\,d_k\right) \quad (\text{mm}^2)$$

unde:

- $A_{s,nec,k}$ – aria de armătură necesară în secțiunea $k$ (orientativă), mm²;
- $M_{Ed,k}$ – momentul de calcul al secțiunii $k$ (pasul 1), kNm; $10^6$ transformă kNm în Nmm;
- $f_{yd}$ – limita de curgere de calcul a oțelului, N/mm²;
- $d_k$ – înălțimea utilă a secțiunii $k$, mm;
- $\rho_{min}$ – coeficientul minim de armare (pasul 3);
- $b$ – lățimea secțiunii grinzii, mm.

### Pasul 5 – Armarea efectivă

$$A_{s,k} = n_{1,k}\frac{\pi Ø_{1,k}^2}{4} + n_{2,k}\frac{\pi Ø_{2,k}^2}{4} \quad (\text{mm}^2)$$

unde:

- $A_{s,k}$ – aria armăturii longitudinale efective (întinse) din secțiunea $k$, mm²;
- $n_{1,k}$, $n_{2,k}$ – numărul de bare din grupa 1 / 2 a secțiunii $k$;
- $Ø_{1,k}$, $Ø_{2,k}$ – diametrul barelor din grupa 1 / 2 a secțiunii $k$, mm;
- $\pi$ – constanta 3.14159….

### Pasul 6 – Momentul capabil

$$x_k = \frac{A_{s,k}\,f_{yd}}{\lambda\,\eta\,b\,f_{cd}}, \qquad z_k = d_k - \frac{\lambda\,x_k}{2}, \qquad M_{Rd,k} = A_{s,k}\,f_{yd}\,z_k\cdot 10^{-6} \quad (\text{kNm})$$

unde:

- $x_k$ – înălțimea zonei comprimate (axa neutră) în secțiunea $k$, mm;
- $A_{s,k}$ – aria armăturii longitudinale efective din secțiunea $k$, mm²;
- $f_{yd}$ – limita de curgere de calcul a oțelului, N/mm²;
- $\lambda$ = 0.8 – factorul care definește înălțimea blocului rectangular de compresiuni;
- $\eta$ = 1.0 – factorul care definește rezistența efectivă a betonului în blocul rectangular;
- $b$ – lățimea secțiunii grinzii, mm;
- $f_{cd}$ – rezistența de calcul la compresiune a betonului, N/mm²;
- $z_k$ – brațul de pârghie al forțelor interioare în secțiunea $k$, mm;
- $d_k$ – înălțimea utilă a secțiunii $k$, mm;
- $M_{Rd,k}$ – momentul capabil al secțiunii $k$, kNm; $10^{-6}$ transformă Nmm în kNm.

### Pasul 7 – Verificări la încovoiere

| # | Verificare | Rezultat |
|---|---|---|
| 7.1 | $M_{Rd,k} \ge M_{Ed,k}$, pentru fiecare secțiune | OK / NU |
| 7.2 | $\rho_k = \dfrac{A_{s,k}}{b\,d_k} \ge \rho_{min}$, pentru fiecare secțiune | OK / NU |
| 7.3 | $A_{s,jos} \ge (0.5 - 0.02)\,\max(A_{s,st},\ A_{s,dr})$ | OK / „completare” |

unde:

- $M_{Rd,k}$ – momentul capabil al secțiunii $k$ (pasul 6), kNm;
- $M_{Ed,k}$ – momentul de calcul al secțiunii $k$ (pasul 1), kNm;
- $\rho_k$ – coeficientul de armare efectiv al secțiunii $k$ (adimensional);
- $A_{s,k}$ – aria armăturii efective din secțiunea $k$, mm²;
- $b$ – lățimea secțiunii grinzii, mm;
- $d_k$ – înălțimea utilă a secțiunii $k$, mm;
- $\rho_{min}$ – coeficientul minim de armare (pasul 3);
- $A_{s,jos}$ – aria armăturii inferioare, mm²;
- $A_{s,st}$, $A_{s,dr}$ – aria armăturii superioare la capătul stâng / drept, mm²;
- 0.5 – armătura de jos trebuie să fie cel puțin jumătate din cea mai mare armătură de sus de pe reazeme; 0.02 – toleranța admisă (decizie 04.12.2026: 0.48 e încă acceptat).

### Pasul 8 – Forțe tăietoare din capacitate

$$V_{M,dr} = \gamma_{Rd}\,\frac{M_{Rd,dr} + M_{Rd,jos}}{L_0}, \qquad V_{M,st} = \gamma_{Rd}\,\frac{M_{Rd,st} + M_{Rd,jos}}{L_0} \quad (\text{kN})$$

unde:

- $V_{M,dr}$ – forța tăietoare din capacitate pentru sensul în care se plastifică armătura superioară din dreapta și cea inferioară, kN;
- $V_{M,st}$ – forța tăietoare din capacitate pentru sensul în care se plastifică armătura superioară din stânga și cea inferioară, kN;
- $\gamma_{Rd}$ – factorul de suprarezistență (introdus de utilizator);
- $M_{Rd,dr}$, $M_{Rd,st}$ – momentele capabile la capătul drept / stâng (armătura superioară), kNm;
- $M_{Rd,jos}$ – momentul capabil al armăturii inferioare, kNm;
- $L_0$ – lumina grinzii (distanța liberă între fețele reazemelor, P100-1: $l_{cl}$), m. Implicit: la grinzile citite din ETABS $L_0 = L - z_{st} - z_{dr}$ (zonele rigide ale reazemelor: jumătatea stâlpului, porțiunea de perete), altfel $L_0 = L$; se poate impune în formular (decizie 04.12.2026; inițial se folosea $L$ ax la ax). La un perete traversat de grindă (perpendicular sau oblic) porțiunea e până la fața peretelui: $t / (2 \sin\alpha)$ pentru nodul pe axul peretelui, $\alpha$ = unghiul dintre grindă și perete (decizie 07.12.2026; înainte, la pereții perpendiculari lumina mergea până la axul peretelui).

### Pasul 9 – Forțe tăietoare la capete, pentru cele două sensuri ale acțiunii seismice

| | Capăt A (stânga) | Capăt B (dreapta) |
|---|---|---|
| Sens 1 | $V_{A,1} = \left|V_G(0)\right| + V_{M,st}$ | $V_{B,1} = -\left(\left|V_G(L)\right| - V_{M,st}\right)$ |
| Sens 2 | $V_{A,2} = \left|V_G(0)\right| - V_{M,dr}$ | $V_{B,2} = -\left(\left|V_G(L)\right| + V_{M,dr}\right)$ |

În sensul 1 se plastifică armătura de sus la A și cea de jos la B, iar în sensul 2 armătura de sus la B și cea de jos la A (statică, $V = dM/dx$): forța maximă la un capăt vine din momentul capabil de sus **al aceluiași capăt**.

*(Corectură 07.12.2026: inițial sensul 1 folosea $V_{M,dr}$ și sensul 2 $V_{M,st}$, adică la capătul A momentul capabil de sus al capătului B – neacoperitor la capătul armat mai puternic sus.)*

**Opțiunea „forța tăietoare maximă la ambele capete”** (materialele grinzii, `forta_taietoare = maxima`; implicit `capete`): după pașii 9–10, ambele capete se dimensionează cu $V_{max}$ (pasul 11), iar dacă un capăt cere armături înclinate, se pun la amândouă – armare transversală identică la capete.

unde:

- $V_{A,1}$, $V_{A,2}$ – forța tăietoare la capătul A (stânga), în sensul 1 / 2 al acțiunii seismice, kN;
- $V_{B,1}$, $V_{B,2}$ – forța tăietoare la capătul B (dreapta), în sensul 1 / 2, kN;
- $V_G(0)$, $V_G(L)$ – forța tăietoare $V_2$ din combinația gravitațională a grupării seismice (GS) la capătul stâng / drept, kN;
- $V_{M,dr}$, $V_{M,st}$ – forțele tăietoare din capacitate (pasul 8), kN.

Semnele sunt alese astfel încât rapoartele $\zeta$ de la pasul 10 să fie negative când forța tăietoare își schimbă sensul.

### Pasul 10 – Necesitatea armăturilor înclinate

$$\zeta_i = \frac{V_{Ed,min,i}}{V_{Ed,max,i}}, \qquad V_{Ed,max,i} = \text{forța cu valoarea absolută mai mare dintre } V_{i,1},\ V_{i,2}, \qquad V_{Ed,min,i} = \text{cealaltă}$$

unde:

- $\zeta_A$, $\zeta_B$ – raportul **algebric** dintre forța tăietoare minimă și cea maximă în secțiunea de capăt A / B, pentru cele două sensuri ale acțiunii seismice (P 100-1/2013, 5.3.4.1.1 (5), rel. 5.17); $-1 \le \zeta \le 1$, negativ când forța tăietoare își schimbă semnul;
- $V_{A,1}$, $V_{A,2}$, $V_{B,1}$, $V_{B,2}$ – forțele tăietoare la capete (pasul 9), kN.

*(Corectură 04.12.2026: inițial $\zeta_A = V_{A,2}/V_{A,1}$ și $\zeta_B = V_{B,1}/V_{B,2}$ în ordine fixă, ceea ce putea da $\zeta < -1$ – ex. −1.17 în loc de −0.855 –, acoperitor dar diferit de definiție.)*

La capătul $i \in \{A, B\}$ sunt necesare armături înclinate dacă:

$$\zeta_i < -0.5 \quad \text{și} \quad \max\left(\left|V_{i,1}\right|,\ \left|V_{i,2}\right|\right) > (2 + \zeta_i)\,b\,d_{min}\,f_{ctd}\cdot 10^{-3}$$

unde:

- $\zeta_i$ – raportul $\zeta$ la capătul $i$;
- $V_{i,1}$, $V_{i,2}$ – forțele tăietoare la capătul $i$, în cele două sensuri, kN;
- $b$ – lățimea secțiunii grinzii, mm;
- $d_{min}$ – înălțimea utilă minimă a grinzii (pasul 2), mm;
- $f_{ctd}$ – rezistența de calcul la întindere a betonului, N/mm²; $10^{-3}$ transformă N în kN.

### Pasul 11 – Forța tăietoare pentru etrieri

$$V_{max} = \max\left(\left|V_{A,1}\right|,\ \left|V_{B,1}\right|,\ \left|V_{A,2}\right|,\ \left|V_{B,2}\right|\right)$$

- fără armături înclinate: $V_{etr} = V_{max}$
- cu armături înclinate: $V_{etr} = V_{max}/2$

unde:

- $V_{max}$ – forța tăietoare maximă în valoare absolută, de la ambele capete și pentru ambele sensuri, kN;
- $V_{A,1}$, $V_{B,1}$, $V_{A,2}$, $V_{B,2}$ – forțele tăietoare la capete (pasul 9), kN;
- $V_{etr}$ – forța tăietoare preluată de etrieri, kN.

### Pasul 12 – Verificarea etrierilor

Capacitatea, cu toate seturile de etrieri, fiecare cu pasul lui:

$$V_{Rd,s} = \sum_{j=1}^{m} \frac{n_{r,j}\,\pi Ø_{w,j}^2/4}{s_j}\cdot 0.9\,d_{min}\,f_{yd}\cdot 10^{-3} \ \ \ge\ V_{etr} \quad (\text{kN})$$

unde:

- $V_{Rd,s}$ – forța tăietoare capabilă a etrierilor, kN;
- $m$ – numărul de seturi de etrieri;
- $n_{r,j}$ – numărul de ramuri ale setului $j$;
- $Ø_{w,j}$ – diametrul etrierilor din setul $j$, mm;
- $s_j$ – pasul etrierilor din setul $j$, mm;
- $0.9\,d_{min}$ – brațul de pârghie $z$ al forțelor interioare, mm;
- $d_{min}$ – înălțimea utilă minimă a grinzii, mm;
- $f_{yd}$ – limita de curgere de calcul a oțelului etrierilor, N/mm²; $10^{-3}$ transformă N în kN;
- $V_{etr}$ – forța tăietoare preluată de etrieri (pasul 11), kN;
- unghiul bielelor comprimate $\theta$ = 45° ($\cot\theta = 1$).

Aria necesară (orientativă), pentru toate ramurile:

$$\left(\frac{A_{sw}}{s}\right)_{nec} = \frac{V_{etr}\cdot 10^{5}}{0.9\,d_{min}\,f_{yd}} \quad (\text{mm}^2 / 100\ \text{mm})$$

unde:

- $(A_{sw}/s)_{nec}$ – aria necesară a tuturor ramurilor de etrieri pe 100 mm lungime de grindă, mm²/100 mm;
- $V_{etr}$ – forța tăietoare preluată de etrieri, kN; $10^5$ = $10^3$ (kN → N) × 100 (pe 100 mm);
- $d_{min}$ – înălțimea utilă minimă a grinzii, mm;
- $f_{yd}$ – limita de curgere de calcul a oțelului etrierilor, N/mm².

**Alte limite** (`calcul.verificari_limita`, `avertizari.taiere_din_calcul`):

- $V_{max} \le V_{Rd,max} = 0.5\,b\,(0.9\,d_{min})\,\nu_1 f_{cd}$, cu $\nu_1 = 0.6\,(1 - f_{ck}/250)$ și $\theta = 45°$ (SR EN 1992-1-1, 6.2.3 (3)). Nerespectarea oprește grinda.
- $x_u \le 0.25\,d$ la capete, pe ambele sensuri, cu armătura comprimată (P 100-1/2013, 5.3.4.1.2 (5)), la DCH și DCM. Atenționare.
- $V_{Rd,s} \ge V$ din calculul structural și $V_{Rd,s} \ge \gamma_{Rd} V$ pentru combinația seismică (P 100-1/2013, 5.3.3.2 (2)); la capătul cu bare înclinate, jumătate. Atenționare.

### Pasul 13 – Armături înclinate (doar dacă pasul 10 le cere)

$$A_{si,nec} = \frac{\tfrac{1}{2}V_{max}\cdot 10^3}{2\,f_{yd}\,\sin 45°} \quad (\text{mm}^2)$$

unde:

- $A_{si,nec}$ – aria necesară a armăturilor înclinate, pe fiecare direcție, mm²;
- $V_{max}$ – forța tăietoare maximă (pasul 11), kN; jumătate din ea este preluată de armăturile înclinate; $10^3$ transformă kN în N;
- $f_{yd}$ – limita de curgere de calcul a oțelului, N/mm²;
- 45° – unghiul armăturilor înclinate față de axa grinzii;
- 2 – armăturile înclinate sunt dispuse pe două direcții.

### Pasul 14 – Avertizare „posibilă grindă de cuplare”

Este un semnal, nu o verificare care pică. **Avertizarea apare doar din condiția 1 (geometrică – grinzi scurte)**; condiția 2 se calculează și se afișează informativ (decizie 04.12.2026: forțele mari se rezolvă cu armăturile înclinate / în X, pașii 10 și 13).

**Condiția 1 – dimensiuni** (definiția grinzii de cuplare, CR 2-1-1.1/2022, 1.3):

$$\frac{L}{h} \le 3.0$$

unde:

- $L_0$ – lumina grinzii, mm (aceeași valoare ca la pasul 8, transformată în mm); relația se scrie $L_0 / h \le 3.0$;
- $h$ – înălțimea secțiunii grinzii, mm.

**Condiția 2 – eforturi** (forța tăietoare depășește capacitatea la compresiune diagonală a unei grinzi de cuplare armate ortogonal, CR 2-1-1.1/2022, rel. (5.15), (5.16)):

$$\max(V_{A,1},\ V_{B,1},\ V_{A,2},\ V_{B,2}) > k\,b\,d_{min}\,f_{ctd}\cdot 10^{-3}$$

unde:

- $V_{A,1}$, $V_{B,1}$, $V_{A,2}$, $V_{B,2}$ – forțele tăietoare la capete (pasul 9), kN;
- $k$ – coeficient: 1.0 pentru DCH, 1.5 pentru DCM;
- $b$ – lățimea secțiunii grinzii, mm;
- $d_{min}$ – înălțimea utilă minimă a grinzii, mm;
- $f_{ctd}$ – rezistența de calcul la întindere a betonului, N/mm²; $10^{-3}$ transformă N în kN.

---

## 4. Rezultate (ieșiri)

| Ieșire | Pe secțiune / grindă |
|---|---|
| $d_k$, $A_{s,nec,k}$, $A_{s,k}$, $M_{Rd,k}$, $M_{Rd,k}/M_{Ed,k}$, $\rho_k$ | pe fiecare secțiune |
| Verificările 7.1, 7.2, 7.3 | OK / NU |
| $V_{M,dr}$, $V_{M,st}$, $V_{A,1}$ … $V_{B,2}$, $\zeta_A$, $\zeta_B$ | pe grindă |
| Necesitate armături înclinate, $A_{si,nec}$ | pe grindă |
| $V_{etr}$, $V_{Rd,s}$, $V_{Rd,s}/V_{etr}$, $(A_{sw}/s)_{nec}$ | pe grindă |
| Avertizarea „posibilă grindă de cuplare” | pe grindă |
| Mesaj „e = 25 mm (implicit)” | când $e$ nu a fost introdus |

---

## 5. Pseudocod

```text
INPUT  M_pos0, M_posL, M_neg0, M_negL, M_posC [kNm] (ENVE; C = câmp) ; VG0, VGL [kN] (GS) ; L [m]
       b, h [mm] ; fcd, fctd, fctm, fyd, fyk [N/mm2]
       DC ∈ {DCL, DCM, DCH} ; gRd
       armare[k] = (n1, Ø1, n2, Ø2, n_randuri)  pentru k ∈ {jos, st, dr}
       etrieri   = [(Øw_j, s_j, nr_j), ...]
       c_inf, c_sup (implicit 20, minim 20) ; e (implicit 25, SEMNALAT)
CONST  lambda = 0.8 ; eta = 1.0

rho_min = 0.5*fctm/fyk                  dacă DC ∈ {DCM, DCH}
        = max(0.26*fctm/fyk, 0.0013)    dacă DC = DCL
Øw_max  = max(Øw_j)
MEd     = {jos: max(|M_pos0|, |M_posL|, |M_posC|), st: |M_neg0|, dr: |M_negL|}

FOR k IN {jos, st, dr}:
    c   = max(c_inf if k == jos else c_sup, 20)
    A1  = n1*pi*Ø1²/4 ;  A2 = n2*pi*Ø2²/4 ;  As[k] = A1 + A2
    IF n_randuri == 1 OR n2 == 0:
        d[k] = h - c - Øw_max - max(Ø1, Ø2)/2
    ELSE:
        y1 = c + Øw_max + Ø1/2
        y2 = c + Øw_max + Ø1 + e + Ø2/2
        d[k] = h - (A1*y1 + A2*y2)/(A1 + A2)
    As_nec[k] = max(MEd[k]*1e6/(fyd*d[k]), rho_min*b*d[k])  # orientativ
    x       = As[k]*fyd/(lambda*eta*b*fcd)
    MRd[k]  = As[k]*fyd*(d[k] - lambda*x/2)/1e6
    CHECK MRd[k] >= MEd[k]
    CHECK As[k]/(b*d[k]) >= rho_min
CHECK As[jos] >= (0.5 - 0.02)*max(As[st], As[dr])
d_min = min(d[jos], d[st], d[dr])

VM_dr = gRd*(MRd[dr] + MRd[jos])/L0     # L0 = lumina
VM_st = gRd*(MRd[st] + MRd[jos])/L0
VA1 =  |VG0| + VM_st ;   VB1 = -(|VGL| - VM_st)     # sus la A + jos la B (statică, corectură 07.12.2026)
VA2 =  |VG0| - VM_dr ;   VB2 = -(|VGL| + VM_dr)     # sus la B + jos la A
zeta(V1, V2) = mic/mare, cu mare = forța cu |V| mai mare, mic = cealaltă     # P100-1/2013 rel. 5.17
zA = zeta(VA1, VA2) ;  zB = zeta(VB1, VB2)
inclA = zA < -0.5 AND max(|VA1|,|VA2|) > (2+zA)*b*d_min*fctd/1e3
inclB = zB < -0.5 AND max(|VB1|,|VB2|) > (2+zB)*b*d_min*fctd/1e3
Vmax = max(|VA1|, |VB1|, |VA2|, |VB2|)
Vetr = Vmax/2 if (inclA OR inclB) else Vmax
VRds = SUM_j(nr_j*pi*Øw_j²/4/s_j) * 0.9*d_min*fyd/1e3
CHECK VRds >= Vetr
Asw_s_nec = Vetr*1e5/(0.9*d_min*fyd)    # mm2/100 mm (orientativ)
IF inclA OR inclB:  Asi_nec = (Vmax/2)*1e3/(2*fyd*sin(45°))
k_cpl = 1.0 if DC == DCH else 1.5
INFO max(VA1,VB1,VA2,VB2) > k_cpl*b*d_min*fctd/1e3      # condiția 2, doar informativ
IF L0*1000/h <= 3.0:
    AVERTIZARE "posibilă grindă de cuplare"
IF e nu a fost introdus: MESAJ "e = 25 mm (implicit)"
```

---

## 6. Exemplu numeric de referință (test pentru implementări)

Este grinda **E8** din `Calcul_grinzi.xlsx`, foaia `B4`.

**Date de intrare:**

- Momente: $M_{max,0}$ = 321.44, $M_{max,L}$ = 462.50, $M_{min,0}$ = −568.27, $M_{min,L}$ = −421.88 kNm. Fișierul sursă nu dă $M_{max,câmp}$; în teste e 0 (orice valoare ≤ 462.50 dă aceleași rezultate).
- Forțe tăietoare gravitaționale: $V_G(0)$ = −100.51, $V_G(L)$ = 33.34 kN.
- Geometrie: $L$ = 4.95 m; $b \times h$ = 400 × 650 mm.
- Materiale: C35/45 ($f_{cd}$ = 23.33, $f_{ctd}$ = 1.467, $f_{ctm}$ = 3.2 N/mm²), $f_{yd}$ = 435, $f_{yk}$ = 500.
- $\gamma_{Rd}$ = 1.2; $c_{inf} = c_{sup}$ = 25 mm; un rând de bare.
- Armare: jos 4Ø20+2Ø20, st 4Ø25+2Ø16, dr 4Ø25.
- Etrieri: setul 1 Ø8/100 și setul 2 Ø8/150, câte 2 ramuri.
- DC = DCH – **ipoteză doar pentru exemplu** (fișierul sursă nu precizează clasa).

| Mărime | jos | st | dr |
|---|---|---|---|
| $d$ [mm] | 607.0 | 604.5 | 604.5 |
| $A_s$ [mm²] | 1885.0 | 2365.6 | 1963.5 |
| $A_{s,nec}$ [mm²] (orientativ) | 1751.6 | 2161.1 | 1604.4 |
| $x$ [mm] | 109.8 | 137.8 | 114.4 |
| $M_{Rd}$ [kNm] | 461.7 | 565.3 | 477.2 |
| $M_{Ed}$ [kNm] | 462.5 | 568.3 | 421.9 |
| 7.1 $M_{Rd} \ge M_{Ed}$ | **NU** (0.998) | **NU** (0.995) | OK (1.131) |
| $\rho$ [%] vs $\rho_{min}$ = 0.32 % | 0.776 – OK | 0.978 – OK | 0.812 – OK |

- 7.3: $A_{s,jos}$ = 1885.0 > 0.5 · 2365.6 = 1182.8 → **OK**.
- $d_{min}$ = 604.5 mm; $V_{M,dr}$ = 227.6 kN; $V_{M,st}$ = 249.0 kN.
- Forțe la capete (pasul 9 din statică, corectura din 07.12.2026): $V_{A,1}$ = 100.5 + 249.0 = 349.5, $V_{B,1}$ = −(33.3 − 249.0) = 215.6, $V_{A,2}$ = 100.5 − 227.6 = −127.1, $V_{B,2}$ = −(33.3 + 227.6) = −261.0 kN. *(Înainte de corectură: 328.1, 194.3, −148.5, −282.3.)*
- $\zeta_A$ = −0.364 (nu e < −0.5).
- $\zeta_B$ = −0.826, dar $\max|V_B|$ = 261.0 < (2 − 0.826) · 400 · 604.5 · 1.467 / 1000 = 416.2 kN → **fără armături înclinate**.
- $V_{etr} = V_{max}$ = 349.5 kN; $V_{Rd,s}$ = 396.5 kN → raport 1.135 → **OK**.
- $(A_{sw}/s)_{nec}$ = 147.7 mm²/100 mm.
- Avertizare: $L/h$ = 7.6 > 3, iar $\max V$ = 349.5 < $b\,d_{min}\,f_{ctd}$ = 354.6 kN → **fără avertizare**.

---

## 7. Surse

- **EN 1998-1:2004**, 5.4.3.1.2(5)P, ec. (5.12) – armarea minimă a grinzilor în DCM/DCH. Text consultat din surse secundare; de confirmat pe SR EN 1998-1 și anexa națională.
- **EN 1992-1-1:2004**, 9.2.1.1(1), ec. (9.1N) – armarea minimă în DCL. De confirmat pe SR EN 1992-1-1 și anexa națională.
- **CR 2-1-1.1/2022**, 1.3 (definiția grinzii de cuplare), rel. (5.15), (5.16). Din conversia transmisă de utilizator (marcată „verificat_ai”, fără verificare umană).
- **`Calcul_grinzi.xlsx`, foaia `B4`** – logica de calcul inițială. Restul pașilor (capacitatea, forța tăietoare din capacitate, criteriul $\zeta$, etrierii) reproduc fișierul sursă, cu corecțiile hotărâte. Verificați cu P100-1 de utilizator (04.12.2026).
