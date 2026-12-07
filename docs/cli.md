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

## Calcul, propunere, raport

```
python -m beam_calculator calcul  P.grinzi [G1 G2 …] [--salveaza]
python -m beam_calculator propune P.grinzi G1 [--reguli r.json] [--alternative] [--aplica [K]] [-o alt.grinzi]
python -m beam_calculator raport  P.grinzi [G1 …] -o raport.pdf|raport.html [--titlu "…"] [--fara-schite]
```

- `calcul` verifică toate deschiderile cu armarea din proiect și afișează MEd / MRd / ρ pe secțiuni, etrierii și
  mesajele nucleului; `--salveaza` scrie rezumatele în proiect (ca interfața).
- `propune` rulează motorul de propunere (docs/motor_armare.md) și arată soluția pe zone, verificarea fiecărei
  deschideri și, cu `--alternative`, alternativele. **Regulile**: `--reguli fișier` > regulile proiectului (puse din
  interfață sau cu `reguli seteaza --proiect`) > cele implicite. Regulile „implicite” ale interfeței (QSettings) nu
  se folosesc în CLI: exportă-le din interfață într-un fișier, dacă e nevoie. `--aplica` scrie soluția recomandată
  (`--aplica 2` = alternativa 2) în deschideri, recalculează grinda și salvează proiectul (sau în `-o`).
- `raport` recalculează grinzile alese și scrie raportul de calcul (pașii 1–14, formulele, schițele armării). PDF-ul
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

Combinațiile: `--seism` / `--grav`, altfel ale proiectului, altfel `ENVE` / `GS`. Barele ignorate: `--ignorate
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
`etrieri`. În câmp, verificarea folosește cea mai mare cerere calculată la capete, deoarece
nucleul de calcul nu furnizează o diagramă de tăiere la capacitate în această zonă. Modelul
de armare pe zone verifică rezistența la tăiere. Detalierea, lungimile zonelor și limitele de pas
trebuie verificate în condițiile proiectului. În `.grinzi` vechi, calculul păstrează semnificația
existentă a lui `L` până la introducerea explicită a lungimilor.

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
