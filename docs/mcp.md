# Serverul MCP

Programul poate fi folosit de un asistent AI (Claude Code, Claude Desktop sau alt client MCP) prin serverul MCP
`grinzi`. Uneltele sunt **comenzile CLI**, generate din parserul CLI (`beam_calculator/mcp_unelte.py`): aceleași
argumente, același cod, același rezultat JSON. O comandă nouă în CLI apare singură și în MCP; testele verifică
echivalența (`tests/test_server_mcp.py`).

## Pornire

```powershell
python -X utf8 -m beam_calculator.server_mcp
```

Serverul comunică prin stdin / stdout (protocolul MCP, cu SDK-ul oficial `mcp`, instalat cu `pip install "mcp<2"`).
Nu se pornește de mână: îl pornește clientul, după configurarea de mai jos.

**Important:** pe calculator mai există o copie veche instalată a programului (`beam_calculator` 0.1.0). Ca
serverul să folosească versiunea din acest folder, configurarea pune `PYTHONPATH` pe folderul programului
(cel care conține `beam_calculator`, `docs`, `tests`).

### Claude Code

```powershell
claude mcp add grinzi -e PYTHONPATH="C:\…\Calcul de grinzi\beam_calculator" -- python -X utf8 -m beam_calculator.server_mcp
```

### Claude Desktop

În `claude_desktop_config.json` (Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "grinzi": {
      "command": "python",
      "args": ["-X", "utf8", "-m", "beam_calculator.server_mcp"],
      "env": {"PYTHONPATH": "C:\\…\\Calcul de grinzi\\beam_calculator"}
    }
  }
}
```

## Rezultatul unei unelte

JSON-ul comenzii CLI (`… --json`), plus `cod_iesire`: 0 OK, 1 eroare (mesajul în `eroare`; rezultatul e marcat ca
eroare), 2 verificări neîndeplinite sau avertizări blocante (nu e eroare: rezultatul e complet). Argumentele
necunoscute sau de alt tip se refuză înainte de rulare.

Argumentele au numele din CLI, cu `_` în loc de `-` (`--fara-redistribuiri` → `fara_redistribuiri`); opțiunile cu
mai multe valori sunt liste (`etaj: ["E3", "E4"]`), comutatoarele sunt `true` / `false`. `--cascada` /
`--fara-cascada` sunt un singur argument, `cascada` (true / false / lipsă = din reguli); `--spre` repetat e o listă de
perechi; `--aplica` acceptă `true` (soluția recomandată) sau numărul alternativei.

## Siguranța

- Uneltele care scriu proiectul au argumentul `simulare`: cu `simulare=true` nu scriu nimic și întorc ce s-ar
  schimba (cheia `simulare`, ca `--simulare` din CLI). Instrucțiunile serverului cer asistentului să simuleze
  întâi și să scrie doar după acordul utilizatorului.
- Adnotările MCP spun clientului ce face fiecare unealtă: `readOnlyHint` (doar citește), `destructiveHint`
  (scrie), `openWorldHint` (vorbește cu ETABS).
- Comenzile rulează una câte una (CLI-ul nu e făcut pentru apeluri simultane).

## Uneltele

| Unealta | Ce face cu fișierele | Descriere |
|---|---|---|
| `proiect_nou` | scrie proiectul (simulare) | proiect nou, gol |
| `proiect_info` | citește | datele proiectului și lista grinzilor, cu verdictul |
| `proiect_avertizari` | citește | toate avertizările (blocante, atenționări, informative), ca panoul din interfață; cod 2 dacă există blocante |
| `proiect_pachet` | scrie proiectul (simulare) | creează un pachet din grinzile nivelurilor selectate |
| `proiect_antet` | scrie proiectul (simulare) | datele lucrării pentru raport |
| `proiect_reazeme` | scrie proiectul (simulare) | momentul pe reazem: din nod, de la față sau maximul lor |
| `proiect_importa` | scrie proiectul (simulare) | copiază grinzi din alt proiect |
| `proiect_exporta` | scrie proiectul (simulare) | salvează grinzi într-un proiect nou, cu aceleași setări |
| `grinda_nou` | scrie proiectul (simulare) | grindă introdusă manual |
| `grinda_arata` | citește | datele unei grinzi |
| `grinda_seteaza` | scrie proiectul (simulare) | schimbă date: cheie=valoare (vezi [cli.md](cli.md)) |
| `grinda_sterge` | scrie proiectul (simulare) | scoate grinda din proiect |
| `calcul` | scrie proiectul (simulare) | verifică grinzile cu armarea din proiect (scrie doar cu `salveaza`) |
| `propune` | scrie proiectul (simulare) | propunerea automată a armării (scrie doar cu `aplica`) |
| `redistribuire` | scrie fișierul de ieșire | studiul redistribuirii pe diagrame statice semnate |
| `armeaza` | scrie proiectul (simulare) | propune și verifică armarea; salvează proiectul |
| `manual_arata` | citește | redistribuirile unei grinzi |
| `manual_reazem` | scrie proiectul (simulare) | reazem → reazem pe aceeași grindă |
| `manual_delta` | scrie proiectul (simulare) | δ reazem → câmp |
| `manual_transfer` | scrie proiectul (simulare) | transferul momentului din seism la alte grinzi |
| `schita` | scrie fișierul de ieșire | schița armării |
| `vertical` | scrie proiectul (simulare) | redistribuirea pe verticală (NP 007/2025, 4.1.6) |
| `plan` | scrie proiectul (simulare) | redistribuirea în plan |
| `rezolva` | scrie proiectul (simulare) | redistribuirile în ordine pentru o grindă care nu se poate arma |
| `diagrama` | scrie fișierul de ieșire | schițele redistribuirilor (SVG) |
| `raport` | scrie fișierul de ieșire | raportul de calcul (HTML sau PDF) |
| `reguli_arata` | citește | regulile de armare |
| `reguli_export` | scrie fișierul de ieșire | regulile într-un fișier JSON |
| `reguli_seteaza` | scrie proiectul (simulare) | schimbă reguli (în proiect sau într-un fișier de reguli) |
| `etabs_model` | citește | modelul ETABS deschis: etaje și combinații |
| `etabs_grinda` | citește | ce se extrage pentru o grindă simplă |
| `etabs_lanturi` | citește | grinzile continue de pe un etaj |
| `etabs_schita` | scrie fișierul de ieșire | schița etajului (PNG / SVG) |
| `etabs_importa` | scrie proiectul (simulare) | adaugă în proiect grinzi din ETABS |
| `etabs_reciteste` | scrie proiectul (simulare) | recitește din ETABS grinzile proiectului |

Descrierea completă a fiecărui argument e în schema uneltei (aceeași cu `python -m beam_calculator … -h`).
