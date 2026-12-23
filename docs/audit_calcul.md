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
| Redistribuirea: 20 % între grinzi, 30 % între elementele verticale (5.2.3.3.3 (6)) | limite mai mici | – |
| Grindă de cuplare (CR 2-1-1.1, 1.3) | numai avertizare, L₀/h ≤ 3 | – |

## Forța tăietoare

Decizia utilizatorului (22.12.2026): momentele se iau numai din combinația aleasă pentru calculul longitudinal, iar V_G numai
din combinația aleasă pentru forța tăietoare. V de proiectare este cel din capacitate, calculat cu V_G. Forța tăietoare din alte
combinații nu se citește și nu se compară cu etrierii, deci nici minimul γ_Rd · V din P 100-1/2013, 5.3.3.2 (2).

## Ce ar schimba NP 007

| Regula | P 100-1/2013, în program | NP 007 |
|---|---|---|
| γ_Rd la DCH | 1.2 | 1.35 (fragment din textul final) |
| Pasul etrierilor la DCH | 7 d_bL | 6 d_bL (fragment din textul final): 138 de deschideri din 698 ar depăși |
| V_Rd,max | formula din EN 1992-1-1 | 0.75 b d √f_cd (proiect): raport maxim 1.08 pe model |
| Barele înclinate | preiau jumătate din V | preiau toată forța (proiect) |

Decizia utilizatorului (22.12.2026): NP 007 nu se implementează deocamdată; referința rămâne P 100-1/2013. Valorile de mai
sus sunt de confirmat cu textul publicat înainte de o eventuală schimbare.
