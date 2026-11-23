"""Report values of the TGA module: what figures and tables show is also a value, grouped and with its equation."""
import copy
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from tga import bundle as B  # noqa: E402
from tga import readers as RD  # noqa: E402
from tga import synth as SY  # noqa: E402
from tga.analysis import run as analyse  # noqa: E402

STATE = {"calib": True, "reactions": [{"step": 1, "key": "oxalat1"}], "steps": {"opts": {"residue_T": 500}},
         "composition": {"preset": "free", "params": {"bounds": [300.0, 600.0]}},
         "deconv": {"lo": 120, "hi": 260, "peaks": [{"name": "A", "x0": 180, "hwl": 20, "hwr": 15}]},
         "equations": [{"sym": "z", "label": "Sechs", "expr": "2*3"}]}


def values(b):
    return next(i["values"] for i in b["items"] if i["kind"] == "values")


class Single(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = SY.make("oxalat")[0]
        b = B.build([(cls.raw, cls.name, None, copy.deepcopy(STATE))], {"items": [{"name": cls.name}]}, lang="de")
        cls.values = values(b)
        cls.by = {v["key"]: v for v in cls.values}
        cls.a = analyse(RD.load_bytes(cls.raw, cls.name)[0], copy.deepcopy(STATE))

    def num(self, key):
        return self.by[key]["num"]

    def test_figure_numbers_are_values(self):
        a = self.a
        self.assertAlmostEqual(self.num("m0"), a.orig.m0, places=6)
        self.assertAlmostEqual(self.num("rate"), float(a.orig.meta["rate"]), places=6)
        self.assertEqual(self.num("steps-n"), len(a.steps))
        for s in a.steps:
            i = s["no"]
            self.assertAlmostEqual(self.num(f"step{i}-loss"), s["loss"], places=6)
            self.assertAlmostEqual(self.num(f"step{i}-lossmg"), s["loss_mg"], places=6)
            self.assertAlmostEqual(self.num(f"step{i}-peak"), s["T_peak"], places=6)
            self.assertAlmostEqual(self.num(f"step{i}-mid"), s["T_mid"], places=6)
        res = a.st["residue"]
        self.assertAlmostEqual(self.num("residue"), res["end"], places=6)
        self.assertAlmostEqual(self.num("residue-mg"), res["end_mg"], places=6)
        self.assertAlmostEqual(self.num("residue-at"), res["at"]["m"], places=6)
        self.assertAlmostEqual(self.num("t5-time"), a.st["loss_T"]["5"]["t"], places=6)
        self.assertAlmostEqual(self.num("dc-r2"), a.deconv["r2"], places=6)
        self.assertAlmostEqual(self.num("dc1-x0"), a.deconv["peaks"][0]["x0"], places=6)

    def test_every_value_has_a_group_and_a_clean_key(self):
        for v in self.values:
            self.assertTrue(v.get("group"), v["key"])
            self.assertRegex(v["key"], r"^[A-Za-z0-9-]+$")
            self.assertFalse(v["key"].endswith(("-eq", "-eqn")), v["key"])
        self.assertEqual(len(self.by), len(self.values))

    def test_calculated_values_have_equations(self):
        for key in ("step1-loss", "step1-rel", "step1-onset", "step1-peak", "step1-endset", "step1-mid", "t5", "residue", "steps-total",
                    "steps-mean", "steps-relmean", "comp1", "content1", "content1-theory", "cal1-delta", "dc1-area", "eq-z"):
            self.assertTrue(self.by[key].get("eq"), key)
        for v in self.values:
            for f in ("eq", "eqn"):
                if v.get(f):
                    self.assertNotRegex(v[f], r"(?<!\\)[%$]|\n", v["key"])

    def test_decline_between_two_points(self):
        for s in self.a.steps:
            i = s["no"]
            ma, mb = self.num(f"step{i}-mstart"), self.num(f"step{i}-mend")
            self.assertAlmostEqual(self.num(f"step{i}-loss"), ma - mb, places=9)
            self.assertAlmostEqual(self.num(f"step{i}-rel"), 100 * (ma - mb) / ma, places=9)

    def test_averages_over_the_steps(self):
        loss = [self.num(f"step{s['no']}-loss") for s in self.a.steps]
        rel = [self.num(f"step{s['no']}-rel") for s in self.a.steps]
        self.assertAlmostEqual(self.num("steps-total"), sum(loss), places=9)
        self.assertAlmostEqual(self.num("steps-mean"), float(np.mean(loss)), places=9)
        self.assertAlmostEqual(self.num("steps-relmean"), float(np.mean(rel)), places=9)

    def test_stoichiometry_and_calibration_equations(self):
        self.assertAlmostEqual(self.num("content1"), 100 * self.num("step1-loss") / self.num("content1-theory"), places=6)
        self.assertAlmostEqual(self.num("cal1-delta"), self.num("cal1-measured") - self.num("cal1-theory"), places=9)

    def test_composition_equation_matches(self):
        row = self.a.comp["rows"][0]
        read = self.a.comp["_read"]
        self.assertAlmostEqual(self.num("comp1"), read[row["_terms"]["plus"]]["pct"] - read[row["_terms"]["minus"]]["pct"], places=9)
        self.assertEqual(self.by["comp1"]["eq"], r"w = m_\mathrm{S} - m_{\mathrm{B1}}")


class Series(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        items = [(d, n, None, {}) for d, n in SY.make("kinetik")]
        req = {"items": [{"name": n} for _, n, _, _ in items], "kinetics": {"T_lo": 300, "T_hi": 600}, "unc_replicates": True}
        cls.values = values(B.build(items, req, lang="en"))
        cls.by = {v["key"]: v for v in cls.values}

    def test_kinetics_values(self):
        for key in ("ea-friedman", "ea-friedman-sd", "ea-friedman-a50", "ea-friedman-a50-ci", "ea-friedman-a50-r2", "ea-kas-a50", "ea-kissinger",
                    "ea-kissinger-lna", "ea-kissinger-r2", "cr-F1-E", "cr-F1-lna", "cr-F1-r2", "lna-a50", "master-F1-rms", "kin-beta1", "life1-h"):
            self.assertIn(key, self.by)
            if key != "kin-beta1":
                self.assertTrue(self.by[key].get("eq"), key)
        self.assertAlmostEqual(self.by["ea-friedman"]["num"], 180.0, delta=10.0)
        self.assertLessEqual(self.by["ea-friedman-min"]["num"], self.by["ea-friedman"]["num"])
        self.assertGreaterEqual(self.by["ea-friedman-max"]["num"], self.by["ea-friedman"]["num"])

    def test_replicate_mean_and_deviation(self):
        t5 = [v["num"] for k, v in self.by.items() if k.endswith("-t5") and not k.startswith(("mean-", "sd-", "rep-"))]
        self.assertEqual(len(t5), 4)
        self.assertAlmostEqual(self.by["mean-t5"]["num"], float(np.mean(t5)), places=6)
        self.assertAlmostEqual(self.by["sd-t5"]["num"], float(np.std(t5, ddof=1)), places=6)

    def test_every_value_has_a_group(self):
        for v in self.values:
            self.assertTrue(v.get("group"), v["key"])


class Comparison(unittest.TestCase):
    """A comparison bundle offers each run's whole catalogue, with that run's own numbers."""

    @classmethod
    def setUpClass(cls):
        cls.runs = [SY.make("oxalat")[0], SY.make("elastomer")[0]]
        cls.states = [{"reactions": [{"step": 1, "key": "oxalat1"}], "steps": {"opts": {"residue_T": 500}},
                       "equations": [{"sym": "z", "label": "Sechs", "expr": "2*3"}]},
                      {"composition": {"preset": "e1131"}, "steps": {"opts": {"residue_T": 500}}}]
        cls.single = [values(B.build([(raw, name, None, copy.deepcopy(st))], {"items": [{"name": name}]}, lang="de"))
                      for (raw, name), st in zip(cls.runs, cls.states)]
        items = [(raw, name, None, copy.deepcopy(st)) for (raw, name), st in zip(cls.runs, cls.states)]
        cls.values = values(B.build(items, {"items": [{"name": n} for _, n in cls.runs]}, lang="de"))
        cls.by = {v["key"]: v for v in cls.values}
        cls.names = [RD.load_bytes(raw, name)[0].name for raw, name in cls.runs]

    def test_each_run_has_its_whole_catalogue(self):
        for i, (one, name) in enumerate(zip(self.single, self.names), 1):
            for v in one:
                w = self.by.get(f"p{i}-{v['key']}")
                self.assertIsNotNone(w, f"p{i}-{v['key']}")
                self.assertEqual(w["text"], v["text"], v["key"])
                self.assertEqual(w.get("eq"), v.get("eq"), v["key"])
                self.assertEqual(w.get("eqn"), v.get("eqn"), v["key"])
                self.assertEqual(w.get("num"), v.get("num"), v["key"])
                self.assertEqual(w["group"], f"{name}: {v['group']}", v["key"])

    def test_runs_keep_their_own_numbers(self):
        for key in ("m0", "rate", "step1-loss", "step1-rel", "residue"):
            self.assertNotEqual(self.by[f"p1-{key}"]["num"], self.by[f"p2-{key}"]["num"], key)
        self.assertNotEqual(self.by["p1-step1-rel"]["eqn"], self.by["p2-step1-rel"]["eqn"])
        self.assertIn("p1-content1", self.by)
        self.assertNotIn("p2-content1", self.by)
        self.assertIn("p2-comp1", self.by)
        self.assertNotIn("p1-comp1", self.by)

    def test_same_name_keeps_groups_apart(self):
        raw, name = self.runs[0]
        b = B.build([(raw, name, None, {}), (raw, name, None, {})], {"items": [{"name": name}, {"name": name}]}, lang="en")
        by = {v["key"]: v for v in values(b)}
        self.assertNotEqual(by["p1-step1-rel"]["group"], by["p2-step1-rel"]["group"])

    def test_existing_key_wins(self):
        from labbundle import Bundle
        from tga import valuecat as VC
        b = Bundle("tga", "TGA", "t", lang="en")
        b.add_values([("p1-m0", "old", "1", "1")])
        c = VC._Cat(b, "en", "p1", "s")
        self.assertFalse(c.add("m0", "neu", "new", 2.0, 3, "mess"))
        self.assertEqual([(v["label"], v["text"]) for v in b.values], [("old", "1")])


if __name__ == "__main__":
    unittest.main()
