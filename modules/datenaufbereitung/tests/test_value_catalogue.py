"""Report values of a dataset: what the key rows and the column table show is a value, with a group and its equation."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402

import labdataset as DS  # noqa: E402
from daten import bundle as B  # noqa: E402


def dataset():
    t = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    y = [10.0, 9.0, 8.5, 7.0, 6.5, 5.0]
    return DS.from_columns("Probe", [{"key": "t", "name": "Zeit", "unit": "s", "role": "x", "values": np.array(t)},
                                     {"key": "y", "name": "Kraft", "unit": "N", "role": "y", "values": np.array(y)},
                                     {"key": "note", "name": "Notiz", "dtype": "text", "values": ["a", "b", "", "d", "e", "f"]}])


def values(b):
    return {v["key"]: v for v in next(i["values"] for i in b["items"] if i.get("kind") == "values")}


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = dataset()
        cls.b = {lang: B.build(cls.ds, {"share": "s", "version": 1}, {"lang": lang}) for lang in ("de", "en")}
        cls.v = values(cls.b["de"])

    def test_existing_values_keep_their_text(self):
        self.assertEqual(self.v["zeilen"]["text"], "6")
        self.assertEqual(self.v["verwendet"]["text"], "6")
        self.assertEqual(self.v["ausgeschlossen"]["text"], "0")
        self.assertEqual(self.v["version"]["text"], "1")

    def test_key_rows_are_values(self):
        c = next(x for x in self.ds.columns if x["key"] == "y")
        st = B.col_stats(self.ds, c)
        for name, f in (("n", "n"), ("mean", "mean"), ("s", "s"), ("min", "min"), ("max", "max")):
            self.assertAlmostEqual(self.v[f"sp-y-{name}"]["num"], st[f], places=12, msg=name)
        self.assertEqual(self.v["sp-note-n"]["num"], 5)

    def test_everything_has_a_group_and_clean_keys(self):
        for lang in ("de", "en"):
            vals = next(i["values"] for i in self.b[lang]["items"] if i.get("kind") == "values")
            keys = [v["key"] for v in vals]
            self.assertEqual(len(keys), len(set(keys)))
            for v in vals:
                self.assertRegex(v["key"], r"^[A-Za-z0-9-]+$")
                self.assertFalse(v["key"].endswith(("-eq", "-eqn")), v["key"])
                self.assertTrue(v.get("group"), v["key"])

    def test_calculated_values_have_one_line_equations(self):
        for k in ("mean", "s", "range", "cv", "delta", "pct", "mdelta", "mpct"):
            self.assertTrue(self.v[f"sp-y-{k}"].get("eq"), k)
        for lang in ("de", "en"):
            for v in values(self.b[lang]).values():
                for field in ("eq", "eqn"):
                    t = v.get(field)
                    if t:
                        self.assertNotIn("$", t)
                        self.assertNotIn("\n", t)
                        self.assertIsNone(re.search(r"(?<!\\)%", t), v["key"])
                        self.assertEqual(t.count("{"), t.count("}"), v["key"])

    def test_differences_between_points(self):
        y = np.array([10.0, 9.0, 8.5, 7.0, 6.5, 5.0])
        self.assertAlmostEqual(self.v["sp-y-delta"]["num"], -5.0)
        self.assertAlmostEqual(self.v["sp-y-pct"]["num"], -50.0)
        self.assertAlmostEqual(self.v["sp-y-mdelta"]["num"], -1.0)
        self.assertAlmostEqual(self.v["sp-y-mpct"]["num"], float((np.diff(y) / y[:-1]).mean() * 100))

    def test_excluded_rows_do_not_count(self):
        ds = dataset()
        ds.header["flags"] = [{"row": 5, "col": "y", "code": "manual", "excluded": True, "reason": "test"}]
        v = values(B.build(ds, {"share": "s", "version": 2}, {"lang": "en"}))
        self.assertEqual(v["ausgeschlossen"]["text"], "1")
        self.assertEqual(v["sp-y-n"]["num"], 5)
        self.assertAlmostEqual(v["sp-y-last"]["num"], 6.5)
        self.assertAlmostEqual(v["sp-y-delta"]["num"], -3.5)

    def test_at_most_30_columns(self):
        n = 35
        ds = DS.from_columns("Breit", [{"key": f"c{i}", "name": f"C{i}", "role": "x" if i == 0 else "y",
                                        "values": np.array([1.0, 2.0, 3.0])} for i in range(n)])
        v = values(B.build(ds, {"share": "s", "version": 1}, {"lang": "de"}))
        self.assertIn("sp-c29-mean", v)
        self.assertNotIn("sp-c30-mean", v)

    def test_two_datasets_and_columns_keep_their_own_numbers(self):
        """A bundle holds one dataset (server.bundle_route), so its items are the columns, each with its own catalogue."""
        other = DS.from_columns("Andere", [{"key": "t", "name": "Zeit", "unit": "s", "role": "x", "values": np.array([0.0, 2.0, 4.0])},
                                           {"key": "y", "name": "Weg", "unit": "mm", "role": "y", "values": np.array([1.0, 3.0, 9.0])}])
        v2 = values(B.build(other, {"share": "o", "version": 1}, {"lang": "de"}))
        self.assertAlmostEqual(v2["sp-y-delta"]["num"], 8.0)
        self.assertAlmostEqual(v2["sp-y-pct"]["num"], 800.0)
        self.assertEqual(v2["sp-y-mean"]["group"], "Spalte Weg")
        self.assertAlmostEqual(self.v["sp-y-delta"]["num"], -5.0)
        self.assertEqual(self.v["sp-y-mean"]["group"], "Spalte Kraft")
        self.assertEqual(self.v["sp-t-mean"]["group"], "Spalte Zeit")
        self.assertNotEqual(self.v["sp-t-mean"]["num"], self.v["sp-y-mean"]["num"])
        self.assertNotEqual(self.v["sp-t-delta"].get("eqn"), self.v["sp-y-delta"].get("eqn"))


if __name__ == "__main__":
    unittest.main()
