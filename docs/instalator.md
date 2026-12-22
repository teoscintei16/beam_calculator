# Instalatorul

## Pentru cine folosește programul

`Grinzi-<versiune>.exe` se pornește cu dublu clic. Programul se instalează numai pentru utilizatorul curent, în
`%LOCALAPPDATA%\Programs\Grinzi`, fără drepturi de administrator și fără Python.

- **Ce adaugă:** scurtătura din meniul Start și, dacă le lași bifate, cea de pe desktop și deschiderea fișierelor
  `.grinzi` cu dublu clic.
- **Actualizare:** pornești instalatorul nou peste cel vechi. Dacă programul e deschis, instalatorul se oprește și
  versiunea veche rămâne întreagă.
- **Dezinstalare:** din lista de aplicații Windows. Proiectele și setările (`%APPDATA%\Grinzi`) rămân.
- **Cere** Windows 10 sau 11 pe 64 de biți, cu Microsoft Edge WebView2 (există deja pe sistemele la zi). Pentru
  import, ETABS trebuie să fie pornit, ca la varianta din cod.
- Instalatorul nu are semnătură digitală, așa că Windows poate afișa „Windows a protejat computerul”. Alege
  **Mai multe informații → Rulează oricum**.

Fără fereastră, pentru instalare pe mai multe calculatoare: `Grinzi-<versiune>.exe /tacut`, cu
`/folder:"C:\..."`, `/fara-desktop`, `/fara-fisiere` sau `/numai-fisiere` (fără scurtături și fără registru).
Codul de ieșire e 0 dacă a mers.

În program sunt incluse și linia de comandă, chestionarul și serverul MCP:
`Grinzi\python\python.exe -m beam_calculator …`. Interfața veche nu are toate modulele Qt de care are nevoie;
rulează din cod.

## Cum se construiește

```powershell
python -m pip install -e ".[interfata,etabs,mcp,chestionar]"
```

```powershell
python instalare/construieste.py
```

Rezultatul e în `instalare/iesire/` (circa 100 MB, un minut). Scriptul nu descarcă nimic: copiază Python-ul cu care
rulează, pachetele cerute și programul, apoi compilează părțile C# cu compilatorul din Windows. La sfârșitul
copierii pornește Python-ul copiat și încarcă tot ce folosește programul; dacă lipsește ceva, se oprește.
Pagina interfeței trebuie construită înainte (`npm run build` în `interfata/`).

| Vrei să schimbi | Fișierul |
|---|---|
| ce pachete intră | `EXTRA` și listele de sub el, în `instalare/construieste.py` |
| versiunea | `version` din `pyproject.toml` |
| fereastra instalatorului | `instalare/instalator.cs` |
| cum se copiază, se actualizează și se șterg fișierele | `instalare/fisiere.cs` |
| scurtăturile, fișierele `.grinzi`, lista de aplicații | `beam_calculator/desktop/instalare.py` |
| cum pornește `Grinzi.exe` | `instalare/lansator.cs` |
| pictograma | `instalare/grinzi.svg`, apoi `python instalare/pictograma.py` |

În folderul programului, instalatorul atinge numai `python`, `program`, `Grinzi.exe` și `Dezinstaleaza.exe`. Alte
fișiere puse acolo rămân, și la actualizare, și la dezinstalare.
