"""Stratul aplicației: ce poate face programul, independent de fereastră.

Interfața cheamă numai operațiile din `operatii/` (prin `registru.apeleaza`), iar operațiile cheamă nucleul
(`calcul`, `propunere`, `redistribuire*`, `proiect`) și `etabs/`. Nimic de aici nu importă Qt sau webview.
Vezi docs/arhitectura.md.
"""
