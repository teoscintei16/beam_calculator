"""Detecția grinzilor continue, copiată din etabs-beam-extract.

Sursa: https://github.com/teoscintei16/etabs-beam-extract, commit 04e880f (03.12.2026).
Convenția proiectelor: codul comun se copiază în fiecare proiect, ca să funcționeze separat.
Modulele sunt copiate neschimbate, cu excepția:
- `connection.py` – înlocuit cu un adaptor peste `beam_calculator.etabs.conexiune`;
- `api.py` – fără `check_model` (verificatorul modelului nu e copiat);
- `continuity.column_half_extent` – **corectat**: în ETABS adâncimea T3 e pe axa locală 2 și
  lățimea T2 pe axa locală 3 (sursa le inversa). Verificat pe modelul real: B57 / P, stâlp ST40x120
  rotit 90°, ETABS dă end offset 0.20 m; sursa dădea 0.60 m, acum 0.20 m. Testele copiate au fost
  actualizate la fel. De corectat și în etabs-beam-extract.
- `elements.build_walls` – vârfurile pereților din tabelele de obiecte („Wall Object Connectivity” +
  „Point Object Connectivity”, ~0.3 s) în loc de rețeaua de elemente finite (~9 s); rețeaua rămâne
  rezervă dacă tabelele lipsesc. Pe modelul real: aceleași 520 de lanțuri.
- `Tolerances.wall_max_cross` (nou; implicit 0.80 = comportamentul sursei) – un perete între două
  porțiuni de grindă, cel mult atât de lung, nu rupe lanțul (armarea trece prin perete);
  `_make_spans` nu face deschideri din porțiunile aflate în întregime peste un perete.
- `Tolerances.straight_deg` (nou) – zonele de perete se calculează pe porțiunile drepte ale lanțului,
  nu pe coarda lui (lanțuri curbe, la `angle_deg` mare).
  `beam_calculator.etabs.lanturi.toleranta()` folosește angle_deg = 45 și wall_max_cross = 3.0 m.
Nu sunt copiate: `checker.py`, `cli.py`, `server/`.

Legătura cu calculul grinzilor: `beam_calculator.etabs.lanturi`.
"""
