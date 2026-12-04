# Linia de comandă

| | |
|---|---|
| **Cod** | `beam_calculator/cli.py` (intrare: `python -m beam_calculator`, sau `grinzi-cli` după `pip install -e .`) |
| **Teste** | `tests/test_cli.py` (comenzile fără ETABS) |

CLI-ul face tot ce face interfața, fără ferestre: proiecte, date introduse manual, calcul, propunerea armării, raport,
regulile motorului și citirea din ETABS (grinzi simple, lanțuri, schița etajului). E gândit și pentru scripturi / AI:
orice comandă primește **`--json`** și scrie atunci un singur obiect JSON pe stdout.

**Coduri de ieșire:** `0` în regulă; `1` eroare (fișier, grindă negăsită, valoare greșită, date incomplete, ETABS);
`2` rezultat negativ (`calcul` cu verificări care nu trec, `propune` fără soluție). Cu `--json`, o eroare se scrie
ca `{"eroare": "…"}`.

**Selectarea grinzii** (argumentul `grinda`): numărul din `proiect info` (1, 2, …), id-ul, titlul (`"B28 + B48"`)
sau `titlu@etaj` când titlul se repetă pe mai multe etaje. **Deschiderile** (`--deschidere`): `1,3`, `2-4` sau
`toate` (implicit).

## Proiect și grinzi

```
python -m beam_calculator proiect nou  P.grinzi [--seism "121.T1_ENVE SEISM"] [--grav "900.GS"] [--suprascrie]
python -m beam_calculator proiect info P.grinzi
python -m beam_calculator proiect antet P.grinzi [lucrare="Bloc P+10" beneficiar=… sef_proiect=… verificat=… …]
python -m beam_calculator proiect importa P.grinzi SURSA.grinzi [G1 G2@P …] [--dubluri redenumeste|sari|inlocuieste]
python -m beam_calculator proiect exporta P.grinzi [G1 …] -o NOU.grinzi [--suprascrie]
python -m beam_calculator grinda  nou     P.grinzi --titlu G1 [--etaj P] [--deschideri 3] [--L 6] [--reazeme-separate]
python -m beam_calculator grinda  arata   P.grinzi G1 [--deschidere 2]
python -m beam_calculator grinda  seteaza P.grinzi G1 [--deschidere 1-2] cheie=valoare …
python -m beam_calculator grinda  sterge  P.grinzi G1
```

Cheile pentru `grinda seteaza`:

| Unde | Chei | Exemplu |
|---|---|---|
| grindă (materiale) | `beton`, `fyk`, `fyd`, `gamma_Rd`, `c_inf`, `c_sup`, `e` (`e=implicit` = 25 mm) | `beton=C30/37 c_inf=30` |
| grindă | `titlu`, `etaj`, `armare_continua` (`da` / `nu`) | `armare_continua=nu` |
| deschidere | `b`, `h` [mm], `L` [m], `dc` (`DCL` / `DCM` / `DCH`), `eticheta` | `b=300 h=550 dc=DCM` |
| deschidere – eforturi | `I.` / `camp.` / `J.` + `M_max`, `M_min`, `V_G` [kNm, kN] | `I.M_min=-210 camp.M_max=95` |
| deschidere – armare | `jos`, `st`, `dr`, în textul obișnuit (rânduri cu „/”, grupe mixte cu „+”) | `"st=3Ø20 / 2Ø16"`, `"jos=2Ø22 + 2Ø16"`, `jos=4x20` |
| deschidere – etrieri | `etrieri` = Ø/pas/ramuri, mai multe seturi cu „;” | `"etrieri=10/100/2; 8/150/2"` |
| deschidere – bare înclinate | `inclinate` = n/Ø pe direcție (`-` = fără) | `inclinate=2/20` |
| deschidere – lumina | `L0` [m] pentru pasul 8 (`auto` = L − zonele rigide la ETABS, altfel L) | `L0=4.95`, `L0=auto` |

## Calcul, propunere, raport

```
python -m beam_calculator calcul  P.grinzi [G1 G2 …] [--etaj E3 E11] [--salveaza]
python -m beam_calculator propune P.grinzi G1 [--reguli r.json] [--alternative] [--aplica [K]] [-o alt.grinzi]
python -m beam_calculator armeaza P.grinzi [G1 …] [--etaj E3 E11] [--de-la-zero] [--fara camp plan verticala]
                                  [--fara-redistribuiri] [--jurnal] [--progres] [-o alt.grinzi]
python -m beam_calculator raport  P.grinzi [G1 …] [--etaj E3] -o raport.pdf|raport.html [--titlu "…"] [--fara-schite]
python -m beam_calculator schita  P.grinzi [G1 …] [--etaj E3 E11] -o schite [--format png|svg|pdf]
                                  [--vederi auto grinda verticala plan deschideri] [--tema deschisa|inchisa]
python -m beam_calculator manual arata    P.grinzi B77@E5
python -m beam_calculator manual reazem   P.grinzi B77@E5 D1:st D2:dr | D1:st --sterge
python -m beam_calculator manual delta    P.grinzi B77@E5 D1:dr 8          (0 = elimină)
python -m beam_calculator manual transfer P.grinzi B77@E5 D1:st [--spre B77@E6 D1:st …] [--reducere 0.03]
                                          [--lista] | --anuleaza
python -m beam_calculator vertical P.grinzi B37@E3 [--etaje 2] [--limita 0.2] [--permite] [--aplica | --anuleaza]
                                   [--fara-cascada] [--cascada-max 8] [--schita elevatie.svg]
python -m beam_calculator diagrama P.grinzi B37@E3 -o schite/B37
python -m beam_calculator plan     P.grinzi B37@E3 [--limita 0.05] [--permite] [--aplica | --anuleaza]
python -m beam_calculator rezolva  P.grinzi B37@E3 [--fara camp plan verticala] [-o alt.grinzi]
```

- `armeaza` – ca butonul **Propune și calculează tot**: propunerea pe grinzile alese (implicit toate; `--etaj`
  filtrează), calculul proiectului, apoi – pe cele insuficiente – redistribuirile automate în ordine (`rezolva`; doar
  dacă ajung), calculul final al tuturor grinzilor; salvează. Întâi toate propunerile, apoi redistribuirile: donorii
  au deja armarea propusă. `--de-la-zero` șterge întâi redistribuirile grinzilor alese (δ, săgețile reazem → reazem,
  transferurile din seism în care sunt implicate). Cod 0 = toate verificate, 2 = au rămas grinzi cu probleme.
- `schita` – schița armării exact ca în tabul „Schiță interactivă”: armătura, M_Rd / M_Ed, etrierii, redistribuirea
  pe reazemul comun, δ reazem → câmp, „seism × k”, săgețile reazem → reazem cu ΔM; cu `--vederi auto` (implicit), și
  vederile „Pe verticală” / „În plan” cu transferurile din seism, unde grinda le are; `deschideri` – câte o schiță
  pe deschidere. Un subdirector pe etaj, fișierele `<nr>_<titlu>[_verticala|_plan|_D<n>].png`.
- `manual` – redistribuirile alese, ca săgețile trase în „Schiță interactivă” (salvează și recalculează):
  - `reazem` – reazemul care cedează își trece deficitul la alt reazem al grinzii (prag MRd/MEd ≥ 0.9, surplusul
    celui care preia; fețele aceluiași reazem interior sunt automate); `--sterge`;
  - `delta` – δ reazem → câmp pe un reazem (fracțiune sau procente, în limita din reguli);
  - `transfer` – momentul din seism al unui reazem trece la reazemele grinzilor aliniate pe verticală sau paralele
    în plan (`--spre GRINDA REAZEM`, repetabil; `--reducere`, implicit cât e nevoie); fără `--spre`, candidații;
    `--anuleaza` șterge transferurile alese ale grinzii;
  - `arata` – toate redistribuirile grinzii.
- `plan` – redistribuirea în plan (grinzile paralele de pe etaj, docs/motor_armare.md); ca `vertical`.
- `rezolva` – toate redistribuirile, în ordine (reazem → câmp, în plan, pe verticală), combinate; salvează doar dacă
  se găsește o armare (cod 0), altfel nu modifică proiectul (cod 2) și arată jurnalul.

- `vertical` – redistribuirea pe verticală a momentelor din seism pentru o grindă care nu se poate arma
  (P 100-1/2013, 5.2.3.3.2; NP 007/2025, 4.1.6; docs/motor_armare.md): grinzile aliniate de pe etajele vecine,
  factorul țintei, donatorii și motivul când nu se poate. Parametrii vin din regulile proiectului (grupul
  „Redistribuire verticală”); opțiunea e **implicit dezactivată** – activeaz-o cu
  `reguli seteaza --proiect P.grinzi redistribuire_verticala=true` sau rulează o dată cu `--permite`. `--etaje` și
  `--limita` suprascriu regulile doar pentru comandă (limita e plafonată la 0.30). Codul de ieșire 2 = nu se poate.
  `--aplica` scrie transferurile, re-armează grinzile atinse (dacă regula o cere), recalculează și salvează;
  `--anuleaza` șterge transferurile țintei (și cascada în care grinda a cedat). Cascada (vecinii deficitari cedează
  și ei, fereastra se lărgește până la `--cascada-max` etaje) e implicit activă; `--fara-cascada` o oprește.
  `--schita` scrie elevația analizei (SVG). Grinzile vecine trebuie să fie în proiect
  (`etabs importa P.grinzi E2 B37`); importul din ETABS salvează și ordinea etajelor.

- `diagrama` – schițele redistribuirilor aplicate unei grinzi, ca SVG: `<prefix>_elevatie.svg` (pe verticală) și
  `<prefix>_D<n>_camp.svg` (reazem → câmp, pe fiecare deschidere cu δ). Redistribuirea în câmp se activează din
  reguli (`reguli seteaza --proiect P.grinzi redistribuire_camp=true`, opțional `redistribuire_camp_din_start=true`)
  și o folosește `propune`.

- `calcul` verifică toate deschiderile cu armarea din proiect și afișează MEd / MRd / ρ pe secțiuni, etrierii și
  mesajele nucleului; `--salveaza` scrie rezumatele în proiect (ca interfața). Redistribuirea pe reazemul comun
  (pragul și activarea din regulile proiectului) apare ca „0.95 → 1.00 ⇄” și ca mesaj pe ambele deschideri; în JSON,
  secțiunea are cheia `redistribuire` (`rol`, `cu`, `deficit`, `ok`, `raport_final`, `motiv`).
- `propune` rulează motorul de propunere (docs/motor_armare.md) și arată soluția pe zone, etrierii propuși,
  verificarea fiecărei deschideri și, cu `--alternative`, alternativele. **Regulile**: `--reguli fișier` > regulile proiectului (puse din
  interfață sau cu `reguli seteaza --proiect`) > cele implicite. Regulile „implicite” ale interfeței (QSettings) nu
  se folosesc în CLI: exportă-le din interfață într-un fișier, dacă e nevoie. `--aplica` scrie soluția recomandată
  (`--aplica 2` = alternativa 2) în deschideri, cu etrierii propuși, recalculează grinda și salvează proiectul
  (sau în `-o`).
- `proiect antet` arată sau setează datele lucrării din antetul și cartușul raportului (lucrare, amplasament,
  beneficiar, proiectant, nr_proiect, faza, sef_proiect, proiectat, verificat, data; `cheie=` șterge).
- `raport` recalculează grinzile alese și scrie raportul de calcul (pașii 1–14, formulele, schițele armării; la
  grinzile continue, secțiunea „Redistribuirea momentelor pe reazemele comune” cu bilanțul ΔM). PDF-ul
  se tipărește cu QtWebEngine fără fereastră (`QT_QPA_PLATFORM=offscreen` e pus automat); fără QtWebEngine, doar HTML.

## Regulile motorului

```
python -m beam_calculator reguli arata   [--fisier r.json | --proiect P.grinzi] [--grup Rânduri] [--ajutor]
python -m beam_calculator reguli export  -o r.json [--fisier … | --proiect …]
python -m beam_calculator reguli seteaza (--fisier r.json | --proiect P.grinzi) cheie=valoare …
```

Numele cheilor sunt cele din `reguli arata` (câmpurile din `beam_calculator/propunere/reguli.py`). Valorile se
citesc ca JSON, apoi ca text: `raport_maxim=1.3`, `simetrie_fortata=da`, `metoda_Mrd=simplificat`,
`"diametre=[14,16,20,25]"`, `'profile=[{"nume":"unic","max_randuri":2,"max_diametru":25}]'`,
`'criterii_simpla=[{"cheie":"bare"},{"cheie":"arie"}]'`. Un fișier `--fisier` care nu există se creează din regulile
implicite.

## ETABS (instanța deschisă)

```
python -m beam_calculator etabs model
python -m beam_calculator etabs grinda    B9 P [--seism …] [--grav …]
python -m beam_calculator etabs lanturi   P|toate [--proiect P.grinzi] [--toate]
python -m beam_calculator etabs schita    P -o etaj.png|.svg [--lant B28 B48 [--fortat]] [--latime 1800]
python -m beam_calculator etabs importa   P.grinzi P B28 B48 [--fortat] [--regula] | --toate [--dubluri]
python -m beam_calculator etabs reciteste P.grinzi [G1 …]
```

- `model`: fișierul, etajele, înfășurătorile și combinațiile.
- `grinda`: ce se extrage pentru o grindă simplă (aceeași ieșire ca vechiul `python -m beam_calculator.etabs`,
  păstrat pentru compatibilitate; cu `--json`, toate datele `DateEtabs`).
- `lanturi`: grinzile continue ale etajului (cu `--toate` și cele cu o deschidere): deschiderile, reazemele, barele
  ignorate și avertizările. Cu `--proiect`, se aplică regulile de lanț și barele ignorate ale proiectului.
- `schita`: schița etajului cu lanțurile colorate și, opțional, un lanț evidențiat (pentru a i-l arăta utilizatorului).
- `importa`: adaugă în proiect grinda formată din etichetele date (în orice ordine; **`--fortat`** o compune și când
  barele nu sunt continue, cu avertizările „Grindă compusă forțat”) sau toate lanțurile etajului (`--toate`; cele
  deja în proiect se sar). Grinzile se calculează cu armarea implicită; `--regula` salvează alegerea ca regulă de lanț.
- `reciteste`: geometria, DC și eforturile din ETABS pentru grinzile din proiect; armarea și etrierii rămân.

Combinațiile: `--seism` / `--grav`, altfel ale proiectului, altfel `ENVE` / `GS`. `--seism` poate fi și o listă de
combinații simple separate prin „;” (ex. `--seism "1.T1_XPP; 2.T1_XPN; …"`): toate se selectează pentru ieșire și
înfășurătoarea (max / min pe fiecare stație) se face în program – pentru modelele fără o înfășurătoare doar din
seism. `etabs model` afișează lista combinațiilor seismice detectate (cu un caz de tip spectru de răspuns sau o
încărcare de tip Quake), gata de copiat. Barele ignorate: `--ignorate
"dummy*" …`, altfel ale proiectului, altfel `dummy*`; peretele traversat maxim: `--perete-max`, altfel al proiectului.

## Exemplu (AI / script)

```
python -m beam_calculator proiect nou  turn.grinzi --seism "121.T1_ENVE SEISM" --grav "900.GS"
python -m beam_calculator etabs lanturi P --json
python -m beam_calculator etabs importa turn.grinzi P B28 B48 --json
python -m beam_calculator grinda seteaza turn.grinzi "B28 + B48" beton=C30/37 "etrieri=10/100/2"
python -m beam_calculator propune turn.grinzi "B28 + B48" --aplica --json
python -m beam_calculator raport  turn.grinzi -o raport.pdf
```
