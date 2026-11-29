"""Several titration runs in one evaluation (labcalc.titration_runs): replicate runs of an unknown sample, calculated
comparison curves and measured runs against the calculated curve. The series are synthetic (test_titration_unknown.series)."""
import base64
import copy
import math
import os
import unittest

import labbundle
from labcalc import acidbase as AB, titration_runs as TR, titration_unknown as TU
from labcalc.stats import t_crit

from elementrechner import analysis as AN, bundle as B
from test_titration_unknown import series


def runs(*factors):
    """Acetic acid titrated with NaOH whose true concentration is 0.1·f: the turning point moves to 25/f mL."""
    return [series("0,1 M acetic acid", "NaOH", 0.1 * f, 45, 60, noise=0.02, seed=k) for k, f in enumerate(factors, 1)]


class Summary(unittest.TestCase):
    def test_values(self):
        s = TR.summary([1, 2, 3, None, "x", float("nan")])
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["mean"], 2.0)
        self.assertAlmostEqual(s["s"], 1.0)
        self.assertAlmostEqual(s["rsd"], 50.0)
        self.assertAlmostEqual(s["ci"], t_crit(0.95, 2) / math.sqrt(3))
        self.assertAlmostEqual(s["t"], 4.3027, places=3)        # Student t, 95 %, two-sided, 2 degrees of freedom

    def test_one_and_none(self):
        self.assertIsNone(TR.summary([]))
        one = TR.summary([5.0])
        self.assertEqual((one["n"], one["mean"], one["s"], one["ci"]), (1, 5.0, None, None))


class Replicates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a, b, c = runs(1.0, 1.04, 0.96)
        cls.state = {"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "points": a, "series_name": "L1",
                     "runs": [{"name": "L2", "points": b}, {"name": "L3", "points": c}, {"name": "kaputt", "points": [[0, 3], [1, 4]]}]}
        cls.res = AN.titration_call(copy.deepcopy(cls.state), "de")

    def test_each_run_is_evaluated(self):
        rep = self.res["replicates"]
        self.assertEqual([r["name"] for r in rep["runs"]], ["L1", "L2", "L3", "kaputt"])
        V = [r["V_turn"][0] for r in rep["runs"][:3]]
        for got, want in zip(V, (25.0, 25 / 1.04, 25 / 0.96)):
            self.assertAlmostEqual(got, want, delta=0.03 * want)
        self.assertTrue(rep["runs"][3]["error"])
        self.assertEqual(rep["n_ok"], 3)
        self.assertIn("kaputt", " ".join(rep["notes"]))

    def test_statistics(self):
        rep = self.res["replicates"]
        c = [r["c_eq"] for r in rep["runs"][:3]]
        st = rep["stats"]["c_eq"]
        self.assertEqual(st["n"], 3)
        self.assertAlmostEqual(st["mean"], sum(c) / 3)
        self.assertAlmostEqual(st["s"], math.sqrt(sum((x - st["mean"]) ** 2 for x in c) / 2))
        self.assertAlmostEqual(st["ci"], t_crit(0.95, 2) * st["s"] / math.sqrt(3))
        self.assertEqual(rep["stats"]["V"][0]["n"], 3)
        self.assertNotIn("pH", rep["stats"])                        # read off the steep part: no statistic of it

    def test_candidates_only_from_the_first_run(self):
        self.assertTrue(self.res["unknown"]["candidates"])
        r = TU.analyse("NaOH", 0.1, 25, None, points=self.state["runs"][0]["points"], candidates=False)
        self.assertEqual(r["unknown"]["candidates"], [])
        self.assertEqual(r["unknown"]["message"], "")

    def test_old_state_has_no_replicates(self):
        st = {k: v for k, v in self.state.items() if k != "runs"}
        self.assertNotIn("replicates", AN.titration_call(st, "de"))

    def test_turning_points_are_matched(self):
        self.assertEqual(TR._match([10.0, 20.0], [19.5, 30.0, 10.4]), [10.4, 19.5])
        self.assertEqual(TR._match([10.0], [14.0]), [None])            # more than 25 % away


class KnownSolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exact = [[p[0], p[1]] for p in AB.titration("0,1 M CH3COOH", 25, "NaOH", 0.1, 50)["points"]]
        cls.state = {"analyte": "0,1 M CH3COOH", "V0": 25, "titrant": "NaOH", "c": 0.1, "Vmax": 50,
                     "compare": [{"analyte": "0,1 M HCl", "titrant": "NaOH"}, {"analyte": "0,05 M CH3COOH", "titrant": "NaOH", "label": "halb"},
                                 {"analyte": "", "titrant": ""}],
                     "measured": [{"name": "exakt", "points": exact}, {"name": "verschoben", "points": runs(1.04)[0]},
                                  {"name": "zu kurz", "points": [[1, 3]]}]}
        cls.res = AN.titration_call(copy.deepcopy(cls.state), "de")

    def test_comparison_curves(self):
        cmp_ = self.res["compare"]
        self.assertAlmostEqual(cmp_[0]["equivalence"][0]["V"], 25.0, delta=0.05)
        self.assertAlmostEqual(cmp_[1]["equivalence"][0]["V"], 12.5, delta=0.05)
        self.assertEqual(cmp_[1]["label"], "halb")
        self.assertTrue(cmp_[2]["error"])
        self.assertIsNone(cmp_[2]["points"])

    def test_measured_against_calculated(self):
        m = self.res["measured"]
        same, moved, short = m["runs"]
        self.assertLess(same["rms"], 1e-3)
        self.assertAlmostEqual(same["turns"][0]["dV"], 0.0, delta=0.4)            # the grid of the calculated curve
        self.assertAlmostEqual(moved["turns"][0]["V_meas"], 25 / 1.04, delta=0.5)
        self.assertLess(moved["turns"][0]["dV_pct"], -2)
        self.assertGreater(moved["rms"], same["rms"])
        self.assertTrue(short["error"])
        self.assertEqual(m["eqV"], [e["V"] for e in self.res["equivalence"]])

    def test_steep_part_is_left_out(self):
        """Around the calculated equivalence point and around the shifted run's own turning point."""
        r = self.res["measured"]["runs"][1]
        E, W = self.res["equivalence"][0]["V"], r["turns"][0]["V_meas"]
        self.assertEqual(r["steep"], [E, W])
        self.assertGreater(r["rms_all"], r["rms"])
        self.assertEqual(r["n"], sum(1 for V, _d in r["dev"] if abs(V - E) > TR.JUMP * E and abs(V - W) > TR.JUMP * W))
        self.assertLess(abs(r["max"]), 0.5 * max(abs(d) for _V, d in r["dev"]))     # the run's own jump no longer dominates

    def test_old_state_unchanged(self):
        st = {k: v for k, v in self.state.items() if k not in ("compare", "measured")}
        out = AN.titration_call(st, "de")
        self.assertEqual(out, AB.titration("0,1 M CH3COOH", 25, "NaOH", 0.1, 50))


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._strict = os.environ.get("FOLIO_STRICT_IDS")
        os.environ["FOLIO_STRICT_IDS"] = "1"
        a, b, c = runs(1.0, 1.04, 0.96)
        cls.states = {
            "rep": {"titration": {"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "points": a, "series_name": "L1",
                                  "runs": [{"name": "L2", "points": b}, {"name": "L3", "points": c}]}},
            "known": {"titration": {"analyte": "0,1 M CH3COOH", "V0": 25, "titrant": "NaOH", "c": 0.1, "Vmax": 50,
                                    "compare": [{"analyte": "0,1 M HCl", "titrant": "NaOH", "label": "HCl $1"}],
                                    "measured": [{"name": "M1", "points": a}, {"name": "M2", "points": b}]}},
        }
        cls.built = {(n, lang): B.build({"state": copy.deepcopy(st)}, lang) for n, st in cls.states.items() for lang in ("de", "en")}

    @classmethod
    def tearDownClass(cls):
        if cls._strict is None:
            os.environ.pop("FOLIO_STRICT_IDS", None)
        else:
            os.environ["FOLIO_STRICT_IDS"] = cls._strict

    def items(self, name, lang="de"):
        return {i.get("id"): i for i in self.built[(name, lang)]["items"]}

    def values(self, name, lang="de"):
        return next(i["values"] for i in self.built[(name, lang)]["items"] if i.get("kind") == "values")

    def test_items(self):
        rep = self.items("rep")
        for k in ("titration", "titration-laeufe", "titration-lauf2", "titration-lauf3"):
            self.assertIn(k, rep)
        known = self.items("known")
        for k in ("titration", "titration-vergleich", "titration-messung", "titration-abweichung", "titration-messung1"):
            self.assertIn(k, known)

    def test_figure_parts_per_run(self):
        def parts(name, fid):
            d = self.built[(name, "de")]
            fig = next(i for i in d["items"] if i.get("id") == fid and i.get("kind") == "figure")
            return [p["id"] for p in (fig.get("parts") or [])]
        self.assertTrue({"lauf.2", "lauf.3"} <= set(parts("rep", "titration")))
        self.assertTrue({"vergleich.1", "messung.1", "messung.2"} <= set(parts("known", "titration")))
        self.assertTrue({"sprung", "messung.1", "messung.2"} <= set(parts("known", "titration-abweichung")))

    def test_every_value_is_disclosed(self):
        for (name, lang) in self.built:
            with self.subTest(state=name, lang=lang):
                vals = self.values(name, lang)
                gaps = labbundle.disclosure_gaps(vals)
                self.assertEqual(gaps, {"no_values": [], "no_equation": []})
        keys = {v["key"] for v in self.values("rep")}
        for k in ("ti-r1-V1", "ti-r2-c", "ti-r3-pka1", "ti-r-V1-mittel", "ti-r-V1-s", "ti-r-V1-rsd", "ti-r-V1-ki", "ti-r-c-ki"):
            self.assertIn(k, keys)
        keys = {v["key"] for v in self.values("known")}
        for k in ("ti-v1-eq1-V", "ti-m1-rms", "ti-m2-dV1", "ti-m2-dVp1", "ti-m-V1-mittel"):
            self.assertIn(k, keys)

    def test_confidence_interval_value(self):
        v = {x["key"]: x for x in self.values("rep")}
        st = AN.titration_call(copy.deepcopy(self.states["rep"]["titration"]), "de")["replicates"]["stats"]["c_eq"]
        self.assertAlmostEqual(v["ti-r-c-ki"]["num"], st["ci"], places=9)
        self.assertIn("t_{0{,}95", v["ti-r-c-ki"]["eq"])
        self.assertIn("t_{0.95", {x["key"]: x for x in self.values("rep", "en")}["ti-r-c-ki"]["eq"])

    def text(self, name, lang="de"):
        return base64.b64decode(self.built[(name, lang)]["files"]["text-titration.tex"]).decode("utf-8")

    def test_methods_text(self):
        t = self.text("rep")
        self.assertIn("Ausgewertet wurden 3 Läufe", t)
        self.assertIn(r"\pm", t)
        self.assertIn("Compared with the calculated curve", self.text("known", "en"))
        self.assertIn("Zum Vergleich ebenso berechnet: HCl \\$1", self.text("known"))


if __name__ == "__main__":
    unittest.main()
