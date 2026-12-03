import unittest

import pandas as pd

from beam_calculator.etabs.continuitate.api import BeamModel
from beam_calculator.etabs.continuitate.continuity import build_all
from beam_calculator.etabs.continuitate.export import SCHEMA_VERSION, to_dict
from beam_calculator.etabs.continuitate.models import Tolerances
from beam_calculator.etabs.continuitate.selector import BeamSelector
from beam_calculator.etabs.continuitate.tables import TableCache
from beam_calculator.etabs.continuitate.util import col, sname, yes
from tests.test_continuitate_lanturi import Builder


class ExportTests(unittest.TestCase):
    def model(self):
        b = Builder()
        for x in (0.0, 5.0, 10.0):
            b.column(x, 0.0)
        b.beam((0.0, 0.0, 3.0), (5.0, 0.0, 3.0))
        b.beam((5.0, 0.0, 3.0), (10.0, 0.0, 3.0))
        beams, belts, on_wall = build_all(b.md, Tolerances())
        bm = BeamModel(b.md, beams, belts, on_wall)
        bm.select(None)
        return bm

    def test_json_structure_and_units(self):
        d = to_dict(self.model(), "m.EDB")
        self.assertEqual((d["schema_version"], d["units"], d["chains_total"]), (SCHEMA_VERSION, {"length": "m", "force": "kN"}, 1))
        c = d["chains"][0]
        self.assertEqual((len(c["spans"]), c["continuity"], round(c["length"], 3)), (2, "continuous", 10.0))
        self.assertEqual([m["label"] for m in c["members"]], ["B4", "B5"])

    def test_selector_filters_the_export(self):
        bm = self.model()
        bm.select(BeamSelector(min_length=50.0))
        d = to_dict(bm)
        self.assertEqual((d["chains_total"], d["chains_selected"], d["chains"]), (1, 0, []))


class TableCacheTests(unittest.TestCase):
    class Sess:
        def __init__(self):
            self.calls = 0
            self.model = self
            self.DatabaseTables = self

        def units(self):
            import contextlib
            return contextlib.nullcontext()

        def GetTableForDisplayArray(self, key, *a):
            self.calls += 1
            return [0, 0, ("Name", "X", "Flag"), 2, ("1", "3.5", "Yes", "2", "", "No"), 0] if key == "T" else [0, 0, (), 0, (), 1]

    def test_reads_once_and_converts_numbers(self):
        s = self.Sess()
        tc = TableCache(s)
        df = tc.table("T")
        self.assertEqual(list(df["Name"]), [1, 2])
        self.assertEqual(df["X"].iloc[0], 3.5)
        tc.table("T")
        self.assertEqual(s.calls, 1)
        self.assertTrue(tc.table("lipsa").empty)

    def test_helpers(self):
        self.assertEqual((sname(12.0), sname(" a "), yes("Yes"), yes(0), yes(1)), ("12", "a", True, False, True))
        self.assertEqual(col(pd.DataFrame(columns=["Unique Name", "X"]), "uniquename"), "Unique Name")


if __name__ == "__main__":
    unittest.main()
