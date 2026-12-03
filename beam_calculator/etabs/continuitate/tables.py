"""Cititorul de tabele ETABS (in kN, m), cu cache: o singura citire pe tabel. Folosit de cititorul rapid al modelului."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .connection import EtabsSession


class TableCache:
    def __init__(self, session: EtabsSession):
        self.session = session
        self._tables: dict[str, pd.DataFrame] = {}
        self.cache: dict = {}                    # cache pentru elemente derivate (arii, pereti)

    def table(self, key: str) -> pd.DataFrame:
        """Tabela ETABS ca DataFrame (coloane numerice convertite); goala daca tabela nu exista sau nu are date."""
        if key not in self._tables:
            self._tables[key] = self._fetch(key)
        return self._tables[key]

    def _fetch(self, key: str) -> pd.DataFrame:
        with self.session.units():
            r = self.session.model.DatabaseTables.GetTableForDisplayArray(key, [""], "All", 0, [], 0, [])
        if r[-1] != 0 or not r[3]:
            return pd.DataFrame()
        fields, n, data = list(r[2]), r[3], r[4]
        df = pd.DataFrame(np.array(data, dtype=object).reshape(n, len(fields)), columns=fields)
        for c in df.columns:
            s = df[c].replace("", np.nan)
            conv = pd.to_numeric(s, errors="coerce")
            df[c] = conv if conv.notna().sum() == s.notna().sum() else df[c].where(df[c].notna(), "")
        return df
