# Grinzi BA – calculul și armarea grinzilor din beton armat în gruparea seismică

Program (Python) pentru verificarea și armarea grinzilor din beton armat ale unei clădiri modelate în ETABS: grinzi
simple și continue, eforturile citite direct din ETABS, verificarea secțiunilor după algoritmul din
`Algoritm_grinzi_simple.md` (P 100-1/2013, SR EN 1992-1-1, SR EN 1998-1), propunerea automată a armăturii
longitudinale și a etrierilor, redistribuirile de momente (pe reazemul comun, reazem → câmp, în plan, pe verticală),
schițele de armare și raportul de calcul cu formule.

Interfețele folosesc același nucleu, deci dau același verdict:

| Față | Pornire | Pentru |
|---|---|---|
| **Interfața nouă** | instalatorul, `Porneste interfata noua.cmd` sau `python -m beam_calculator.desktop` (`grinzi-nou`) | lucrul curent: proiect, ETABS, planul etajului, grinda editabilă pe schiță, propunerea, raportul |
| **Interfața veche** (PySide6) | `python -m beam_calculator.gui` (sau `grinzi`) | aceleași lucruri; rămâne până la confirmarea celei noi |
| **Linia de comandă** | `python -m beam_calculator <comandă>` (sau `grinzi-cli`) | scripturi, AI, rulări pe etaje întregi; `--json` pe orice comandă |
| **Biblioteca** | `from beam_calculator import calculeaza, DateGrinda, …` | calculul unei secțiuni / deschideri din cod |

---

## Instalare

**Cu instalatorul** (fără Python): `Grinzi-<versiune>.exe`, numai pentru utilizatorul curent, fără drepturi de
administrator. Cum se construiește: [docs/instalator.md](docs/instalator.md).

**Din cod:** Python ≥ 3.10 (dezvoltat pe 3.10, Windows 11).

```powershell
pip install -e ".[interfata,gui,etabs,test]"
```

- `interfata` – pywebview (interfața nouă; folosește Microsoft Edge WebView2, prezent în Windows 10 / 11);
- `gui` – PySide6 (interfața, schițele PNG / SVG, PDF-ul raportului prin QtWebEngine);
- `etabs` – comtypes, pandas, numpy (legătura COM cu ETABS și citirea geometriei);
- `test` – pytest.
  plus `matplotlib` (formulele LaTeX → SVG din raport);

ETABS (testat cu 22.1) trebuie să fie **pornit, cu modelul deschis și analizat**, pentru comenzile `etabs …` și
pentru importul din interfață. Restul programului merge fără ETABS, pe fișierele de proiect `*.grinzi`.

## Pornire rapidă

### Interfața nouă

```powershell
python -m beam_calculator.desktop
```

1. **Start:** proiect nou sau existent, apoi alegi ETABS-ul la care te conectezi. Modelul se citește, nu se modifică.
2. **Etaj → Importă etajul** (sau toate etajele). Alegi combinația pentru momente și combinația pentru forța tăietoare;
   eforturile vin numai din ele. Momentul pe reazem se ia din nod, de la fața reazemului sau ca maxim (Setări → ETABS).
3. **Grinda:** lista grinzilor cu starea fiecăreia (Ctrl+L), nume propriu (F2), armarea editată direct pe schiță.
4. **Propune armarea** pe grindă, pe etaj sau pe tot proiectul; vezi ce se schimbă înainte de aplicare. Orice pas se anulează
   cu Ctrl+Z.
5. **Raport:** previzualizare, PDF și schițele ca PDF, PNG sau SVG.

Detalii: [docs/interfata_noua.md](docs/interfata_noua.md).

### Interfața veche

```powershell
python -m beam_calculator.gui
```

1. **Conectează la ETABS** → alege etajul în schița etajului → selectează grinzile (sau detecția automată a
   grinzilor continue) → **Creează pachetele de calcul** (sau „toate grinzile etajului”).
2. Fiecare grindă se deschide într-un tab: materiale, „Ansamblu” (schița întregii grinzi + tabelul deschiderilor) și
   câte un tab pe deschidere (formular, schița armării, schița interactivă, rezultate, raport).
3. **Propune armarea…** (Ctrl+R) pe grindă sau **Propune și calculează tot** (Ctrl+Shift+R) pe tot proiectul.
4. În **Schiță interactivă**: click pe un text (armătură, etrieri, M_Rd / M_Ed) → editare pe loc; trage săgeți
   reazem → câmp (δ), reazem → reazem, sau – în vederile „Pe verticală” / „În plan” – spre reazemul altei grinzi
   (transferul momentului din seism).
5. **Raport de calcul** (Ctrl+P / Ctrl+Shift+P) – HTML / PDF cu formulele pașilor 1–14 și schițele.

Detalii: [docs/interfata.md](docs/interfata.md).

### Linia de comandă (exemplu complet, pe un etaj)

```powershell
python -m beam_calculator etabs model --json
python -m beam_calculator proiect nou P.grinzi --seism "<combinație M>" --grav "<combinație V_G>" --json
python -m beam_calculator etabs importa P.grinzi E3 --toate --json
python -m beam_calculator armeaza P.grinzi --etaj E3 -o E3_armat.grinzi --json
python -m beam_calculator schita E3_armat.grinzi --etaj E3 -o schite
python -m beam_calculator raport E3_armat.grinzi --etaj E3 -o raport_E3.pdf
```

Selectează combinațiile din inventarul ETABS. Armarea se verifică întâi fără redistribuiri.
`armeaza --cu-redistribuiri` activează etapa de redistribuire. Toate comenzile sunt în [docs/cli.md](docs/cli.md).
Aceleași comenzi, ca unelte MCP pentru un asistent AI: [docs/mcp.md](docs/mcp.md).

## Ce face

### Verificarea (nucleul, `calcul.py`)
Pașii 1–14 din `Algoritm_grinzi_simple.md`: momentele de calcul din înfășurătoarea seismică, înălțimea utilă,
M_Rd pe cele trei secțiuni (reazem stânga, câmp, reazem dreapta) cu bloc rectangular, ρ_min, forța tăietoare din
capacitate (γ_Rd), etrierii (cot θ = 1), necesitatea barelor înclinate (ζ, P 100-1/2013 5.3.4.1.1), armătura
de completare în câmp (7.3), limita V_Rd,max, avertizările „grindă de cuplare” și x_u ≤ 0.25 d. Armătura comprimată se
neglijează la M_Rd. Algoritmul față de normative și de un calcul independent: [docs/audit_calcul.md](docs/audit_calcul.md).

### Grinzile continue (`etabs/continuitate`, `etabs/lanturi.py`)
Detecția lanțurilor de grinzi din ETABS (reazeme = stâlpi / pereți, pereți traversați, regula de 45°, bare
ignorate „dummy”, reguli pe etichete), eforturile pe fiecare deschidere, poziția în plan a capetelor (pentru
redistribuirile în plan / pe verticală). Detalii: [docs/grinzi_continue.md](docs/grinzi_continue.md),
[docs/etabs_input.md](docs/etabs_input.md).

### Propunerea armării (`propunere/`)
Motorul generează configurațiile admise de **profile** (strict → relaxat → Φ28), le evaluează pe zone (câmpuri,
reazeme, reazeme comune ale grinzilor continue) și alege după criterii lexicografice (siguranță, uniformitate,
continuitate, consum). Toate regulile sunt parametri editabili (Setări → Reguli de armare; `reguli …` în CLI).
Etrierii se propun după armarea longitudinală, în seturi de câte două ramuri. Motorul verifică separat
reazemul stâng, reazemul drept și câmpul, cu bare înclinate la capetele unde verificarea le cere.
Detalii: [docs/motor_armare.md](docs/motor_armare.md).

### Redistribuirile
| Tip | Modul | Limită implicită |
|---|---|---|
| pe reazemul comun (fața slabă cedează vecinei cu surplus) | `redistribuire.py` | prag MRd/MEd ≥ 0.90 |
| între reazeme oarecare ale grinzii (ales cu săgeata) | `redistribuire.py` | prag 0.90, surplusul celui care preia |
| reazem → câmp (δ) | `redistribuire_camp.py` | 10 % |
| în plan (grinzile paralele de pe etaj) | `redistribuire_plan.py` | 5 % |
| pe verticală (aceeași grindă, ±2 etaje, aceeași poziție în plan) | `redistribuire_verticala.py` | 5 %, cascadă |
| transferuri din seism alese manual | `redistribuire_manuala.py` | limitele de mai sus |
| ordinea automată (câmp → plan → verticală) | `redistribuire_automata.py` | reducere combinată ≤ 20 % |

**Mărirea secțiunii nu se propune niciodată**: dacă nici redistribuirile nu ajung, se raportează deficitul.
Plan și decizii: [docs/plan_redistribuire.md](docs/plan_redistribuire.md).

### Schițe și raport
- schița armării (elevație + secțiuni 1-1 / 2-2 / 3-3) și ansamblul grinzii continue (`gui/armare_schita.py`);
- schița interactivă cu toate redistribuirile (`gui/schita_interactiva.py`, clasa `DesenSchita` – folosită și de
  `schita` din CLI);
- raportul de calcul HTML / PDF cu formule (`raport/`), pe grinzi și deschideri.

## Fișierul de proiect

`*.grinzi` = JSON: grinzile (deschideri cu `intrari` – geometrie, eforturi, armare, etrieri, redistribuiri – și
`rezultat`), regulile de armare, combinațiile ETABS, etajele, regulile de lanț, antetul raportului. La salvare se
păstrează o copie `*.bak`. Structura: [docs/proiect.md](docs/proiect.md).

## Structura depozitului

```
beam_calculator/
  calcul.py, date_intrare.py, materiale.py, armare.py, formatare.py   nucleul de calcul
  proiect.py, eforturi_reazem.py                                      fișierul de proiect; momentul pe reazem
  redistribuire*.py, schite_redistribuire.py                          redistribuirile
  propunere/   motor.py, reguli.py, zone.py, candidati.py, criterii.py, etrieri.py
  raport/      raport.py, formule.py
  etabs/       conexiune.py, citire.py, furnizor.py, lanturi.py, continuitate/ (detecția grinzilor continue)
  aplicatie/   operațiile, sesiunea, setările și modulele (fără fereastră)
  desen/       desenele ca date, pentru ecran, export și raport
  desktop/     fereastra WebView2 și pagina construită
  gui/         interfața veche (PySide6)
  cli.py, server_mcp.py                                               linia de comandă și serverul MCP
interfata/    sursele paginii (React + TypeScript)
instalare/    instalatorul
tests/        pytest: nucleu, propunere, redistribuiri, ETABS simulat, CLI, interfață (offscreen)
docs/         documentația pe module + regulile de armare (txt)
Algoritm_grinzi_simple.md / .docx                                     algoritmul de calcul (specificația)
HANDOFF.md                                                            starea proiectului, pentru continuarea muncii
```

## Teste

```powershell
$env:QT_QPA_PLATFORM = "offscreen"; $env:PYTHONUTF8 = "1"
python tests/acoperire_functii.py --procese 6
cd interfata; npm run verifica
```

1268 de teste Python (≈ 5 min) și 112 ale interfeței, fără ETABS (e simulat în `tests/etabs_simulat.py`). Setul de situații pentru motor:
`tests/scenarii.py`.

## Documentație

| Fișier | Conținut |
|---|---|
| [Algoritm_grinzi_simple.md](Algoritm_grinzi_simple.md) | algoritmul de verificare, pașii 1–14, cu formulele |
| [docs/interfata_noua.md](docs/interfata_noua.md) | interfața nouă: ecranele, setările și modulele, scurtăturile |
| [docs/arhitectura.md](docs/arhitectura.md) | cum e împărțit codul și cum se adaugă o funcție, un ecran sau o setare |
| [docs/interfata.md](docs/interfata.md) | interfața grafică veche, fluxul, schița interactivă, scurtături |
| [docs/instalator.md](docs/instalator.md) | cum se construiește și ce face instalatorul |
| [docs/cli.md](docs/cli.md) | toate comenzile CLI |
| [docs/mcp.md](docs/mcp.md) | serverul MCP: comenzile CLI ca unelte pentru un asistent AI (Claude Code / Desktop) |
| [docs/motor_armare.md](docs/motor_armare.md) | motorul de propunere, etrierii, toate redistribuirile, regulile |
| [docs/plan_redistribuire.md](docs/plan_redistribuire.md) | deciziile pentru redistribuiri (04.12.2026) |
| [docs/grinzi_continue.md](docs/grinzi_continue.md) | detecția grinzilor continue |
| [docs/audit_calcul.md](docs/audit_calcul.md) | algoritmul față de P 100-1, NP 007, CR 2 și un calcul independent |
| [docs/etabs_input.md](docs/etabs_input.md) | ce și cum se citește din ETABS |
| [docs/proiect.md](docs/proiect.md) | fișierul `*.grinzi` |
| [docs/chestionar.md](docs/chestionar.md) | chestionarul de preferințe de armare |
| [docs/plan_teste.md](docs/plan_teste.md) | proiectele de probă și testele cu ETABS |
| [docs/reguli_armare/](docs/reguli_armare) | regulile de armare ale proiectantului (sursa motorului) |
| [HANDOFF.md](HANDOFF.md) | starea curentă, deciziile, capcanele, ce urmează |

## Normativ

P 100-1/2013 (referința), SR EN 1992-1-1, SR EN 1998-1, CR 2-1-1.1 (grinzi de cuplare – doar avertizare), NP 007 (numai
ca referință la redistribuirea pe verticală; NP 007-2025 nu e implementat). Unitățile: mm, N/mm², kN, kNm, m pentru lungimi.
