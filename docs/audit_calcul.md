# Algoritmul față de normative

Verificare făcută la 22.12.2026 pe un model real cu 437 de grinzi și 698 de deschideri: un calcul scris separat, fără
codul programului, și compararea regulilor cu textul normativelor. Pașii calculului: `Algoritm_grinzi_simple.md`.

## Ce s-a consultat

| Normativ | Text folosit |
|---|---|
| P 100-1/2013 | capitolul 5 integral și modificările din Ordinul 2956/2019 |
| NP 007-2025 | proiectul din martie 2024 integral; din textul final, numai ordinul și fragmente |
| CR 2-1-1.1/2022 | textul nu a putut fi consultat; criteriile din program rămân cele transmise de utilizator |
| SR EN 1992-1-1 | articolele citate, din cunoaștere; de confirmat cu textul și anexa națională |

P 100-1/2025 e publicat (Ordinul 1539/2026), cu 24 de luni de tranziție; referința programului rămâne P 100-1/2013.
NP 007-2025 a intrat în vigoare la 31.12.2025, cu excepții pentru proiectele începute înainte (Ordinul 880/2025, art. 2).

## Calculul independent

| Mărimea | Rezultat |
|---|---|
| d, M_Rd, V din capacitate, V_Rd,s, decizia barelor înclinate | 0 diferențe |
| M_Rd exact (secțiuni plane) / M_Rd din program | 0.997 – 1.101, în medie 1.018 |
| Efectul asupra V_Ed | în medie +1.4 %, cel mult +8.9 % |

Programul neglijează aportul armăturii comprimate. Pentru încovoiere e acoperitor; pentru V din capacitate, nu.

## Regulile din normative

| Regula | În program | Pe model |
|---|---|---|
| γ_Rd = 1.2 la DCH (P 100-1/2013, rel. 5.9) | la fel; se poate schimba | – |
| ζ și barele înclinate, care preiau jumătate din V (P 100-1/2013, 5.3.4.1.1) | la fel | – |
| ρ ≥ 0.5 f_ctm / f_yk; jos ≥ ½ din sus pe reazem | la fel (0.48 pentru ½ e decizia utilizatorului) | îndeplinit |
| s ≤ min(h/4; 150; 8 d_bL) la DCH, cu Ordinul 2956/2019 | min(h/4; 150; 7 d_bL), mai strict | îndeplinit |
| x_u ≤ 0.25 d, cu armătura comprimată (5.3.4.1.2 (5)) | **adăugat**, atenționare | cel mult 0.19 |
| V ≤ V_Rd,max (EN 1992-1-1, 6.2.3 (3)) | **adăugat**, oprește grinda | cel mult 0.76 |
| V de proiectare ≥ γ_Rd · V din combinația seismică (5.3.3.2 (2)) | **adăugat**, atenționare | vezi mai jos |
| Redistribuirea: 20 % între grinzi, 30 % între elementele verticale (5.2.3.3.3 (6)) | limite mai mici | – |
| Grindă de cuplare (CR 2-1-1.1, 1.3) | numai avertizare, L₀/h ≤ 3 | – |

## Forța tăietoare din calculul structural

Metoda capacității poate da mai puțin decât calculul structural, la grinzile scurte dintre pereți. P 100-1/2013 cere atunci
valoarea din calcul, înmulțită cu γ_Rd. Pe model, cu combinațiile citite separat, etrierii nu ajung la **64 de capete, pe 29 de
grinzi**; la 41 dintre capete, pe 21 de grinzi, nu ajung nici fără γ_Rd. Din cele 21:

- 13 nu trec nici fără această regulă, cu armarea actuală. La ele propunerea rezolvă momentul, iar forța tăietoare mai cere
  bare înclinate, pe care nu le propune.
- 8 trec azi verdictul: B56, B57, B66 și B67 de la P și E1. Aici determină 1.35 G + 1.5 Q, cu 322 – 334 kN față de
  V_Rd,s = 310 kN (4 – 8 % peste). La încărcări uniform distribuite, SR EN 1992-1-1, 6.2.1 (8) permite verificarea la
  distanța d de la fața reazemului, unde forța e mai mică; programul nu face această reducere.

Citirea obișnuită are numai înfășurătoarea, care amestecă seismul cu 1.35 G + 1.5 Q. Atenționarea spune deci „dacă V vine din
combinația seismică” acolo unde depășirea apare numai cu γ_Rd (88 de capete pe model, dintre care 23 confirmate).

Regula nu blochează verdictul și nu intră în propunerea etrierilor. Este o decizie a utilizatorului.

## Ce ar schimba NP 007

| Regula | P 100-1/2013, în program | NP 007 |
|---|---|---|
| γ_Rd la DCH | 1.2 | 1.35 (fragment din textul final) |
| Pasul etrierilor la DCH | 7 d_bL | 6 d_bL (fragment din textul final): 138 de deschideri din 698 ar depăși |
| V_Rd,max | formula din EN 1992-1-1 | 0.75 b d √f_cd (proiect): raport maxim 1.08 pe model |
| Barele înclinate | preiau jumătate din V | preiau toată forța (proiect) |

Decizia utilizatorului (22.12.2026): NP 007 nu se implementează deocamdată; referința rămâne P 100-1/2013. Valorile de mai
sus sunt de confirmat cu textul publicat înainte de o eventuală schimbare.
