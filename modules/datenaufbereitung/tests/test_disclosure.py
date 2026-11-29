"""Result disclosure (docs/RULES.md, rule 11): every value of a dataset's bundle has its equation with the numbers put in, or
says what kind of number it is."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402

import labbundle  # noqa: E402
import labdataset as DS  # noqa: E402
from daten import bundle as B  # noqa: E402

PROV = {"files": [{"name": "probe.csv", "sha256": "0" * 64}], "recipe": [], "module_version": "test"}


def dataset(**header):
    return DS.from_columns("Probe", [
        {"key": "t", "name": "Zeit", "unit": "s", "role": "x", "values": np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])},
        {"key": "y", "name": "Kraft", "unit": "N", "role": "y", "u": "uy", "values": np.array([10.0, 9.0, 8.5, 7.0, 6.5, 5.0])},
        {"key": "uy", "name": "u(Kraft)", "unit": "N", "role": "uncertainty", "u_type": "u",
         "values": np.array([0.1, 0.1, 0.2, 0.2, 0.1, 0.1])},
        {"key": "f", "name": "Spannung", "unit": "MPa", "role": "y", "note": "= y/A_0", "values": np.array([5.0, 4.5, 4.25, 3.5, 3.25, 2.5])},
        {"key": "note", "name": "Notiz", "dtype": "text", "values": ["a", "b", "", "d", "e", "f"]}], **header)


def values(b):
    return {v["key"]: v for v in next(i["values"] for i in b["items"] if i.get("kind") == "values")}


class Disclosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        flags = [{"row": 5, "col": "y", "code": "excluded", "excluded": True, "reason": "test"},
                 {"row": 1, "col": "y", "code": "outlier", "reason": "test"}]
        cls.ds = dataset(flags=flags, provenance=PROV)
        cls.v = {lang: values(B.build(cls.ds, {"share": "s", "version": 3}, {"lang": lang})) for lang in ("de", "en")}

    def test_no_gaps(self):
        for lang, v in self.v.items():
            gaps = labbundle.disclosure_gaps(list(v.values()))
            self.assertEqual(gaps, {"no_values": [], "no_equation": []}, lang)

    def test_no_gaps_without_provenance(self):
        v = values(B.build(dataset(), {"share": "s", "version": 1}, {"lang": "de"}))
        self.assertEqual(labbundle.disclosure_gaps(list(v.values())), {"no_values": [], "no_equation": []})
        self.assertNotEqual(v["sp-y-first"].get("kind"), "measured")     # nothing says it was read: not called a measurement
        self.assertIn("y_{j=1}", v["sp-y-first"]["eqn"])

    def test_equations_are_one_line(self):
        for v in self.v.values():
            for x in v.values():
                for field in ("eq", "eqn"):
                    t = x.get(field)
                    if t:
                        self.assertNotIn("$", t, x["key"])
                        self.assertNotIn("\n", t, x["key"])
                        self.assertEqual(t.count("{") - t.count(r"\{"), t.count("}") - t.count(r"\}"), x["key"])

    def test_numbers_put_in(self):
        de, en = self.v["de"], self.v["en"]
        # five rows used: 10 + 9 + 8.5 + 7 + 6.5 = 41
        self.assertIn(r"\frac{41}{5}", de["sp-y-mean"]["eqn"])
        self.assertTrue(de["sp-y-mean"]["eqn"].endswith("= 8{,}2"), de["sp-y-mean"]["eqn"])
        self.assertTrue(en["sp-y-mean"]["eqn"].endswith("= 8.2"), en["sp-y-mean"]["eqn"])
        ss = float(((np.array([10.0, 9.0, 8.5, 7.0, 6.5]) - 8.2) ** 2).sum())
        self.assertIn(r"\frac{" + f"{ss:.4g}" + "}{4}", en["sp-y-s"]["eqn"])
        self.assertIn(r"\min(y_1, \dots, y_{5}) = 6{,}5", de["sp-y-min"]["eqn"])
        self.assertIn(r"\mathrm{median}(u_1, \dots, u_{5})", en["sp-y-uMed"]["eqn"])

    def test_kinds(self):
        v = self.v["de"]
        for k in ("zeilen", "verwendet", "version", "spalten", "zahlspalten", "markierungen", "sp-y-n", "sp-note-n", "sp-y-uN",
                  "sp-y-ausreisser"):
            self.assertEqual(v[k].get("kind"), "count", k)
        self.assertEqual(v["sp-y-first"].get("kind"), "measured")
        self.assertEqual(v["sp-y-last"].get("kind"), "measured")

    def test_cell_of_a_formula_column_is_calculated(self):
        v = self.v["en"]["sp-f-first"]
        self.assertNotIn("kind", v)
        self.assertIn(r"\mathrm{y/A\_0}", v["eq"])
        self.assertTrue(v["eqn"].endswith("= 5"), v["eqn"])

    def test_numbers_did_not_change(self):
        v = self.v["de"]
        self.assertEqual(v["zeilen"]["text"], "6")
        self.assertEqual(v["ausgeschlossen"]["text"], "1")
        self.assertAlmostEqual(v["sp-y-mean"]["num"], 8.2)


if __name__ == "__main__":
    unittest.main()
