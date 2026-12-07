# Istoricul aplicației

## 0.2.0 — 2026-12-07

- `calcul --json` scrie `null` pentru rapoarte fără cerere. Toate comenzile emit JSON fără `Infinity` sau `NaN`.
- `propune --strict` verifică armarea selectată. `--toate` și `--pachet` calculează loturi cu o singură salvare. Soluțiile cu verificări picate sau cu avertizări de detaliere blochează salvarea în modul strict.
- Profilele pot selecta configurații exacte de bare pe rând. Verificarea geometriei și ordinea profilelor se aplică și acestor configurații.
- Proiectele pot păstra pachete pe niveluri, variante de schemă și proveniența eforturilor determinante. Fișierele `.grinzi` anterioare se pot deschide.
- Lungimile ax–ax și libere sunt distincte pentru importurile noi. Etrierii pot fi definiți, verificați și desenați pe zonele I, câmp și J.
- Comenzile ETABS acceptă `--pid` și `--xml`. Rezultatele păstrează combinația, obiectul, elementul și stația. CLI folosește din oficiu maximul M3 de la stațiile interioare disponibile.
- `redistribuire` compară diagrame statice semnate și raportează efectele la noduri. Opțional, compară verificările armării din proiect pe cele două stări ale diagramei.
- `raport --compact` include verificările, schemele native și numărul schițelor generate. Ieșirea identifică schițele lipsă.
- Versiunea include schimbările de pe GitHub privind redistribuirile, schița interactivă, propunerea automată a etrierilor și călăreții locali. Opțiunile de pachete și studiul pe diagrame semnate sunt disponibile alături de aceste funcții.

## 0.1.0

- Calculul grinzilor din beton armat, proiectele `.grinzi`, interfața PySide6, importul ETABS și propunerea automată a armării.
