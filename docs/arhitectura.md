# Arhitectura programului

Scopul ei: o funcționalitate nouă se adaugă în locuri puține și previzibile, iar o parte se poate rescrie fără să
le atingă pe celelalte.

## Straturile

```
instalare/  instalatorul (docs/instalator.md); nu face parte din program
interfata/  (React + TypeScript)      ce se vede; nu calculează nimic
     │  apel("etaj.plan", {...})   ↑ evenimente
desktop/    fereastra WebView2 și puntea (un singur punct de trecere)
     │
aplicatie/  operațiile, sesiunea, istoricul, lucrările, setările, modulele
     │
nucleul     calcul, eforturi_reazem, propunere/, redistribuire*, proiect, avertizari, diferente, desen/, raport/
etabs/      citirea din ETABS
```

Un strat folosește numai straturile de sub el. `tests/test_arhitectura.py` oprește suita dacă regula e încălcată:
nucleul, `etabs/` și `aplicatie/` nu importă Qt, webview, `gui/` sau linia de comandă; nucleul nu importă
`aplicatie/` ori `desktop/`. Calculul unei grinzi întregi e într-un singur loc, `calcul_grinda.py`: CLI-ul, serverul MCP,
raportul și ambele interfețe dau același verdict.
CLI-ul (`cli.py`) și serverul MCP rămân deasupra nucleului, alături de `aplicatie/`. `gui/` este interfața veche
(PySide6), păstrată până când cea nouă face tot ce face ea.

## Cum adaugi ceva

| Vrei | Faci |
|---|---|
| o acțiune nouă | o funcție `@operatie("domeniu.actiune")` într-un fișier din `aplicatie/operatii/` (se descoperă singur), apoi `python -m beam_calculator.aplicatie.tipuri` |
| un ecran nou | un folder `interfata/src/module/<nume>/` cu `modul.tsx` (se descoperă singur) |
| o setare | un rând în `aplicatie/setari.py: SCHEMA`; ecranul de setări se construiește din schemă |
| un modul oprit / pornit de utilizator | un rând în `aplicatie/module.py: CATALOG` și `modul="cheie"` la operații și ecran |
| o regulă de armare | un câmp în `propunere/reguli.py: Reguli`, cu metadatele lui |
| alt fel de a desena | un strat nou în `desen/`; ecranul, exportul și raportul primesc aceeași geometrie |

## Contractul operațiilor

```python
@operatie("etaj.plan")
def plan(s: Sesiune, etaj: str = "") -> PlanEtaj:
    """Prima linie devine comentariul din tipuri.ts."""
```

- Rezultatele sunt `TypedDict` cu nume unice în tot programul; `tipuri.ts` se generează din ele.
- Proiectul se schimbă **numai** prin `with s.modifica("Armare B28", grinzi=[id]) as p:`; de acolo vin anularea,
  marcajul „nesalvat” și evenimentul `proiect`.
- Situațiile prevăzute se ridică cu `EroareAplicatie(mesaj, cod)`; mesajul ajunge la utilizator, deci spune ce s-a
  întâmplat și ce poate face.
- Lucrările lungi au `lucrare=True`: primesc `lucrare.progres(k, n, text)`, lucrează pe o copie (`deepcopy`) și aplică
  la sfârșit, numai dacă `s.revizie` e aceeași ca la pornire (crește la fiecare schimbare de conținut, nu la
  salvare). Oprirea lasă proiectul neschimbat.
- ETABS se atinge numai pe firul lui: `s.etabs.ruleaza(lambda m: f(m.sap, m.geometrie))`.
- Ce ține de fereastră se cere prin porturi: `s.dialoguri` (alegerea fișierelor) și `s.tipar` (PDF). Operațiile nu
  știu cine le împlinește; fără fereastră dau un mesaj, iar în teste se înlocuiesc cu obiecte simple.

## Contractul interfeței

```ts
// src/module/<nume>/modul.tsx
export default definesteModul({
  cheie: 'etaj', titlu: 'Etaj', pictograma: Building2, ordine: 20,
  modul: undefined,            // cheia din CATALOG care îl pornește / oprește
  Ecran: EcranEtaj,            // primește parametrii navigării
  comenzi: (ctx) => [...],     // intră în paleta Ctrl+K
});
```

- `src/api/`: `apeleaza(nume, date)`, `useOperatie(nume, date)` (citire, cu memorie), `useActiune(nume)` (modificare),
  `useLucrare(nume)` (progres și oprire). Numele, parametrii și rezultatele sunt verificate de TypeScript.
- `src/comune/`: componente (`ui/`), animații (`miscare.ts`), desen (`desen/`), zoom și deplasare (`vedere.ts`),
  navigare (`navigare.ts`), mesaje (`notificari.ts`), confirmări (`confirmare.ts`), formatare. Un modul nu importă din
  alt modul: ce folosesc două module se mută în `comune/`. Trecerea la alt ecran: `mergiLa('grinda', { id })`.
- `src/aplicatie/`: cadrul ferestrei (bara de titlu, paleta, lucrările, notificările). Modulele nu importă din el.
  `Plasa` prinde erorile de afișare: un ecran stricat arată mesajul și butoanele de ieșire, nu o fereastră goală.
- Fiecare modul are lângă el CSS-ul și testele lui; `src/teste/punteSimulata.tsx` răspunde în locul programului.
- `src/stil/jetoane.css`: singurul loc pentru culori, spații, text și durate. Paleta e cea Mira, grafit neutru;
  culoarea apare numai în desene (`--desen-armare`, `--desen-etrieri`), iar stările se disting și prin simbol.
- Animațiile vin din `miscare.ts`, care respectă setarea „Animații” și `prefers-reduced-motion`.

## Lucrul la interfață

```powershell
python -m beam_calculator.desktop.dezvoltare proiect.grinzi   # programul, pe 127.0.0.1:5199
cd interfata; npm install; npm run dev                         # pagina, pe http://localhost:5173, cu reîncărcare
```

`npm run verifica` rulează tipurile, regulile de cod și testele; `npm run build` scrie pagina în
`beam_calculator/desktop/pagina/index.html`, un singur fișier, care se comite: cine folosește programul nu are nevoie
de Node.js.

## Fișierele mari

Un fișier are un singur rol. Peste ~400 de linii se împarte pe roluri, nu pe lungime.
