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
Nu sunt copiate: `checker.py`, `cli.py`, `server/`.

Legătura cu calculul grinzilor: `beam_calculator.etabs.lanturi`.
"""
