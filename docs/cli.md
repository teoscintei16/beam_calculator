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
sau `titlu@etaj` când titlul se repetă pe mai multe etaje. O grindă cu nume propriu se găsește și după etichete. **Deschiderile** (`--deschidere`): `1,3`, `2-4` sau
`toate` (implicit).

## Proiect și grinzi

```
python -m beam_calculator proiect nou  P.grinzi [--seism "121.T1_ENVE SEISM"] [--grav "900.GS"] [--suprascrie]
python -m beam_calculator proiect info P.grinzi
python -m beam_calculator proiect avertizari P.grinzi [G1 …] [--etaj E3 E11] [--gravitate blocant|atentie|info]
python -m beam_calculator proiect antet P.grinzi [lucrare="Bloc P+10" beneficiar=… sef_proiect=… verificat=… …]
python -m beam_calculator proiect reazeme P.grinzi [nod|fata|maxim]
python -m beam_calculator proiect importa P.grinzi SURSA.grinzi [G1 G2@P …] [--dubluri redenumeste|sari|inlocuieste]
python -m beam_calculator proiect exporta P.grinzi [G1 …] -o NOU.grinzi [--suprascrie]
python -m beam_calculator grinda  nou     P.grinzi --titlu G1 [--etaj P] [--deschideri 3] [--L 6] [--reazeme-separate]
python -m beam_calculator grinda  arata   P.grinzi G1 [--deschidere 2]
python -m beam_calculator grinda  seteaza P.grinzi G1 [--deschidere 1-2] cheie=valoare …
python -m beam_calculator grinda  sterge  P.grinzi G1
```

**`--simulare`** – pe toate comenzile care scriu proiectul (`proiect nou | antet | reazeme | importa | exporta | pachet`,
`grinda nou | seteaza | sterge`, `calcul --salveaza`, `propune --aplica`, `armeaza`, `manual reazem | delta |
transfer`, `vertical`, `plan`, `rezolva`, `reguli seteaza`, `etabs importa | reciteste`): comanda rulează la fel,
dar **nu scrie nimic** (nici proiectul, nici `.bak`, nici schița `vertical --schita`, nici fișierul de reguli) și
arată ce s-ar schimba față de fișierul de pe disc:

```
python -m beam_calculator armeaza P.grinzi --de-la-zero --simulare
…
SIMULARE – nu s-a scris nimic. Ce s-ar schimba în P.grinzi:
  ~ B66@E1
      D1 B66: etrieri Ø8/100 (câmp 150) + Ø10/100 (câmp 150) → Ø10/100 (câmp 100)
  ~ B171@E2
      D1 B171: … bare înclinate 2Ø18 → 2Ø20; verdict NU TRECE → OK cu atenționări
  4 grinzi neschimbate
```

Grinzile apar ca adăugate (+), șterse (−), înlocuite de un lanț ETABS (⇄, cu armarea care se pierde) sau modificate
(~: geometrie, clasă, armare, etrieri, bare înclinate, eforturi, redistribuiri, verdict recalculat cu versiunea de
acum); la sfârșit, câte au rămas neschimbate. Cu `-o` spre un fișier nou, comparația e cu proiectul sursă. În JSON:
cheia `simulare`, o listă cu `{fisier, exista, comparat_cu, proiect, adaugate, sterse, inlocuite, modificate,
neschimbate}`. Comparația e în `beam_calculator/diferente.py`, aceeași cu previzualizarea din interfață.

**Verdictul** (în `proiect info`, `calcul`, `propune`, raport și interfață): **NU TRECE** (✘), **OK cu
atenționări** (⚠: toate verificările trec, dar ceva cere decizia proiectantului), **OK** (✔), sau *date incomplete*.

**`proiect avertizari`** – toate avertizările proiectului, aceeași listă ca panoul „Avertizări” din interfață
(`beam_calculator/avertizari.py`), cu verdictul recalculat (proiectul nu se schimbă); codul de ieșire 2 dacă există
blocante. Gravitatea:

| Gravitate | Ce intră |
|---|---|
| ✘ blocant | verificări neîndeplinite (secțiune, ρ_min, completare, etrieri pe zone, bare înclinate, ductilitate), date incomplete, deschideri necalculate |
| ⚠ atenție | pasul etrierilor peste limită (reazem: P 100-1/2013, 5.3.4.1.2, din regulile proiectului; câmp: 0.75·d), posibilă grindă de cuplare, armătura în afara regulilor programului (rânduri), acoperirea înlocuită cu minimul, clasa de ductilitate nepreluată din ETABS, consolă, secțiune / clasă de beton schimbată în deschidere, grindă compusă forțat, gol în lanț |
| i informativ | celelalte mesaje ETABS (zone rigide, bare excluse din lanț …) și ale calculului |

`--json` dă `{"numar": {"blocant", "atentie", "info"}, "avertizari": [{gravitate, sursa, text, grinda_id, grinda,
etaj, deschidere, eticheta}]}`; `deschidere` e indicele (0, 1, …) sau `null` pentru toată grinda.

Cheile pentru `grinda seteaza`:

| Unde | Chei | Exemplu |
|---|---|---|
| grindă (materiale) | `beton`, `fyk`, `fyd`, `gamma_Rd`, `c_inf`, `c_sup`, `e` (`e=implicit` = 25 mm) | `beton=C30/37 c_inf=30` |
| grindă | `titlu`, `etaj`, `armare_continua` (`da` / `nu`) | `armare_continua=nu` |
| deschidere | `b`, `h` [mm], `L` [m], `dc` (`DCL` / `DCM` / `DCH`), `eticheta` | `b=300 h=550 dc=DCM` |
| deschidere – eforturi | `I.` / `camp.` / `J.` + `M_max`, `M_min`, `V_G` [kNm, kN] | `I.M_min=-210 camp.M_max=95` |
| deschidere – armare | `jos`, `st`, `dr`, în textul obișnuit (rânduri cu „/”, grupe mixte cu „+”) | `"st=3Ø20 / 2Ø16"`, `"jos=2Ø22 + 2Ø16"`, `jos=4x20` |
| deschidere – etrieri | `etrieri` = Ø/pas_reazem/2/pas_câmp [mm]. Pasul în câmp poate fi omis. | `"etrieri=10/100/2/150; 8/100/2/150"` |
| deschidere – bare înclinate | `inclinate` = n/Ø pe direcție (`-` = fără) | `inclinate=2/20` |
| deschidere – lumina | `L0` [m] pentru pasul 8 (`auto` = L − zonele rigide la ETABS, altfel L) | `L0=4.95`, `L0=auto` |

## Calcul, propunere, raport

```
python -m beam_calculator calcul  P.grinzi [G1 G2 …] [--etaj E3 E11] [--salveaza | --fara-redistribuiri]
python -m beam_calculator propune P.grinzi G1 [--reguli r.json] [--alternative] [--aplica [K]] [-o alt.grinzi]
python -m beam_calculator armeaza P.grinzi [G1 …] [--etaj E3 E11] [--de-la-zero]
                                  [--cu-redistribuiri [--fara camp plan verticala] | --fara-redistribuiri]
                                  [--jurnal] [--progres] [-o alt.grinzi]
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

- `armeaza` propune și verifică armarea pe eforturile brute, inclusiv pe fețele unui reazem comun. Raportul JSON
  include verificările pe deschidere. Cu `--cu-redistribuiri` motorul încearcă redistribuirile automate pe grinzile
  insuficiente. `--fara camp`, `--fara plan` și `--fara verticala` exclud pași din modul automat.
  Dacă selecția are transferuri salvate, `--de-la-zero -o alt.grinzi` creează un proiect de verificare curat și
  elimină și înregistrările pereche din copia proiectului. Codul 0 indică toate grinzile verificate, 2 indică
  verificări neîndeplinite. `--progres` scrie pe stderr, inclusiv cu `--json`.
- `calcul --fara-redistribuiri` verifică armarea existentă pe eforturile brute în memorie. Poate fi folosit
  după `armeaza` pentru a reproduce modul de verificare fără redistribuiri.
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
  (P 100-1/2013, 5.2.3.3.3 (6); NP 007/2025, 4.1.6; docs/motor_armare.md): grinzile aliniate de pe etajele vecine,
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
  (sau în `-o`). `reazeme_rand1_comun` din soluția JSON enumeră reazemele care au rândul 1 comun și călăreții locali.
  Valoarea `1` indică reazemul dintre deschiderile 1 și 2. Pentru a dezactiva opțiunea implicită, folosește
  `reguli seteaza --proiect P.grinzi calareti_locali=false`.
- `proiect antet` arată sau setează datele lucrării din antetul și cartușul raportului (lucrare, amplasament,
  beneficiar, proiectant, nr_proiect, faza, sef_proiect, proiectat, verificat, data; `cheie=` șterge).
- `proiect reazeme` arată sau schimbă secțiunea din care se iau M și V_G pe reazeme (`etabs_input.md`, 3a) și recalculează
  grinzile atinse, fără ETABS. La import și la recitire, aceeași alegere se dă cu `--moment-reazem`.
- `grinda seteaza P.grinzi 3 titlu="Grinda Ax 5"` dă un nume propriu; `titlu=` revine la etichetele din ETABS.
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
- `reciteste` actualizează geometria, DC și eforturile din ETABS, păstrează armarea și recalculează grinzile.
  Dacă alegi combinații noi sau alt `--moment-reazem`, comanda recitește toate grinzile ETABS și elimină transferurile afectate.

Combinațiile se aleg explicit după `etabs model --json`, care listează tipurile, componentele și factorii
combinațiilor. Transmite cu `--seism` un nume ETABS sau o listă „A; B” pentru M și un singur nume cu `--grav` pentru V_G,
sau salvează selecția în proiect. Dacă ai nevoie de o anvelopă, alege combinația de tip Envelope definită în ETABS.
Aplicația citește exclusiv cele două combinații alese, iar pentru maximul de câmp caută în stațiile interioare
raportate de ETABS pentru M. Folosește `--ignorate "dummy*" …` pentru barele ignorate și
`--perete-max` pentru lungimea maximă [m] parcursă peste perete cu armare continuă. Valoarea 0 dezactivează
traversarea. Peste prag, fiecare parte se calculează separat, inclusiv într-un lanț compus cu `--fortat`.
Cu `--doar-stalpi-pereti --perete-max 1`, continuitatea dintre deschideri este permisă la stâlpi sau la pereți
cu traversarea strict sub 1 m. Barele excluse pot lega două grinzi reale doar peste o zonă de perete shell
confirmată pe toată porțiunea și în limita de traversare. Ele nu devin grinzi de calcul sau reazeme.
În lipsa opțiunilor se folosesc setările proiectului.

## Exemplu (AI / script)

```
python -m beam_calculator etabs model --json
python -m beam_calculator proiect nou  turn.grinzi --seism "<combinație seismică>" --grav "<combinație gravitațională>" --json
python -m beam_calculator etabs lanturi P --json
python -m beam_calculator etabs importa turn.grinzi P B28 B48 --json
python -m beam_calculator grinda seteaza turn.grinzi "B28 + B48" beton=C30/37 "etrieri=10/100/2"
python -m beam_calculator armeaza turn.grinzi "B28 + B48" -o turn_armat.grinzi --json
python -m beam_calculator calcul turn_armat.grinzi "B28 + B48" --fara-redistribuiri --json
python -m beam_calculator raport turn_armat.grinzi -o raport.pdf
```
# Flux CLI pentru pachete și verificări

```powershell
grinzi-cli etabs model --pid 1234 --json
grinzi-cli etabs importa proiect.grinzi E1 B21 --xml tabele.xml --seism "906.ENVE TOT" --grav "900.GS"
grinzi-cli proiect pachet proiect.grinzi P-E2 P E1 E2
grinzi-cli propune proiect.grinzi --pachet P-E2 --strict --aplica -o verificat.grinzi --json
grinzi-cli raport verificat.grinzi --pachet P-E2 --compact -o P-E2.html --json
```

PID-ul este al procesului ETABS din sesiunea curentă. Pentru XML exportă tabelele `Program Control`,
`Story Definitions`, conectivitatea punctelor, grinzilor, stâlpilor și pereților, proprietățile și atribuirea
secțiunilor, offseturile de capăt, combinațiile și `Element Forces - Beams`. Include tabelele pentru
articulații, axe locale, inserții și reazeme dacă modelul folosește acele atribuiri. Sunt acceptate N sau kN
și mm sau m. Pentru un etaj se păstrează în memorie numai eforturile combinațiilor cerute pe acel etaj.
Tipul de cadru EC2 trebuie introdus manual la importul XML. Folosește `--camp mijloc` pentru selecția
stației apropiate de mijloc. Câmpul implicit al CLI folosește cel mai mare M3 dintre stațiile interioare disponibile.

`proiect pachet` păstrează sursele din fiecare etaj. Implicit, grinzile se identifică prin primul
tronson sau prin titlu la grinzile manuale. Setează `familie=...` pe grinzile sursă dacă identificatorul
comun trebuie dat explicit. Schimbările de schemă produc variante. Secțiunile, geometria,
materialele și configurația de etrieri trebuie să coincidă în cadrul unei variante. Pachetul se regenerează
cu `--inlocuieste` după schimbarea grinzilor sursă. `grinda arata --json` expune proveniența detaliată.

`propune --aplica K` verifică varianta K. Modul `--strict` tratează cerințele de detaliere pentru
armături înclinate și posibilele grinzi de cuplare ca blocaje la salvare. Codul 1 indică date sau comenzi
invalide. Codul 2 indică o propunere insuficientă ori o verificare respinsă. Un lot se salvează
numai când toate propunerile din selecție au codul 0.

Într-un profil JSON, `"modele_randuri": [[4, 2], [3, 3]]` permite aceste două configurații,
supuse limitelor de diametru și spațiere ale profilului. Permite, de exemplu, `max_bare_rand2: 3`
pentru 3+3. Configurează profilele pe ordinea în care trebuie încercate.

```powershell
grinzi-cli grinda seteaza proiect.grinzi B21@E1 L_ax=5.400 L_liber=5.000 zona.I=1.0 zona.J=1.0 "etrieri.I=8/100/2; 8/100/2" etrieri.camp=8/150/2 etrieri.J=8/100/2
```

Lungimile sunt în m și pașii etrierilor în mm. Zonele fără set explicit folosesc seturile din
`etrieri`. În câmp, calculul folosește maxima diagramei gravitaționale pe zona de câmp, când aceasta
există, și cererea maximă calculată la capete în lipsa ei. Propunerea automată păstrează seturile
declarate pe zone. Lungimile zonelor și detalierea se verifică în condițiile proiectului.
`L_ax` și `L_liber` sunt echivalente cu câmpurile `L` și `L0` din proiect.

## Studiu de redistribuire

```powershell
grinzi-cli redistribuire diagrame.json --procent 10 --proiect proiect.grinzi --grinda B21@E1 -o studiu.json
```

```json
{
  "semn_dM_dx": -1,
  "cazuri": [{
    "id": "Caz static 1",
    "tip": "static_liniar",
    "deschideri": [{
      "id": "1",
      "nod_I": "N1",
      "nod_J": "N2",
      "redistribuie_I": true,
      "statii": [
        {"x": 0.0, "M": -120, "V": -80},
        {"x": 2.5, "M": 60, "V": 0},
        {"x": 5.0, "M": -90, "V": 75}
      ]
    }]
  }]
}
```

Introdu fiecare caz static semnat separat, cu aceleași deschideri pentru verificarea pe proiect.
`x` este în m, `M` în kNm și `V` în kN. `semn_dM_dx` declară convenția datelor
(`V = dM/dx` pentru 1 și `V = -dM/dx` pentru −1). Numai capetele selectate explicit și cu
moment negativ primesc o corecție. Verificarea opțională introduce momentele din diagrame
într-o copie din memorie a grinzii și păstrează `V_G` din proiect pentru calculul la capacitate.
Corecțiile la noduri sunt disponibile pentru analiza ansamblului.
