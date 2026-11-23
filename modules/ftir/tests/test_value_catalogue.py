"""Report values of the FTIR module: what figures and tables show is also a value, grouped and with its equation."""
import json
import math
import re
import sys
import types
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from labbundle import Bundle  # noqa: E402

from ftir import analysis as AN  # noqa: E402
from ftir import bundle, process, quality as QA, samples, search, valuecat as VC  # noqa: E402
from ftir import library as LB  # noqa: E402
from ftir.readers import load_bytes  # noqa: E402


def state(raw, name):
    sp = load_bytes(raw, name)[0]
    pipe = [{"op": "to_abs"}] if sp.yunit == "T" else []
    s = process.apply(sp, pipe).spectrum
    q = LB.prep(s.x, s.y, s.yunit)
    r = search.search(q, [LB.model_library()], "corr", exclude=search.DEFAULT_EXCLUDE, n=5)
    hits = [dict({k: h[k] for k in ("rank", "name", "lib_name", "hqi", "category", "cas", "coverage")},
                 **({"y": h["y"].tolist()} if i < 3 else {})) for i, h in enumerate(r["hits"])]
    qq = [None if not np.isfinite(v) else float(v) for v in q]
    return {"pipeline": pipe, "peaks": {"params": {}}, "groups": True,
            "bands": [{"name": "C=O", "lo": 1650, "hi": 1780}, {"name": "Ring", "lo": 700, "hi": 745}],
            "ratios": [{"name": "C=O/Ring", "num": "C=O", "den": "Ring"}],
            "fits": [{"lo": 1660, "hi": 1780, "shape": "gauss", "baseline": "linear", "centers": [1715]}],
            "equations": [{"sym": "z", "label": "Sechs", "expr": "2*3"}],
            "search": {"algo": "corr", "hits": hits, "query": qq},
            "mixture": {"components": [{"name": hits[0]["name"], "lib_name": "m", "frac": 0.7, "y": hits[0]["y"]},
                                       {"name": hits[1]["name"], "lib_name": "m", "frac": 0.3, "y": hits[1]["y"]}],
                        "fit": hits[0]["y"], "residual": [0.0] * len(q), "query": qq, "hqi": 97.0}}


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = samples.make("pet")
        cls.st = state(cls.raw, cls.name)
        b = bundle.build([(cls.raw, cls.name, 0, json.loads(json.dumps(cls.st)))],
                         {"items": [{"name": cls.name, "idx": 0, "state": cls.st}]}, "de")
        cls.values = next(i["values"] for i in b["items"] if i["kind"] == "values")
        cls.by = {v["key"]: v for v in cls.values}
        cls.a = AN.run(load_bytes(cls.raw, cls.name)[0], json.loads(json.dumps(cls.st)))

    def num(self, key):
        return self.by[key]["num"]

    def test_figure_numbers_are_values(self):
        a = self.a
        self.assertEqual(self.num("npeaks"), len(a.peaks))
        for i, p in enumerate(a.peaks[:30], 1):
            self.assertAlmostEqual(self.num(f"pk{i}-pos"), p["x"], places=6)
            self.assertAlmostEqual(self.num(f"pk{i}-fwhm"), p["fwhm"], places=6)
            self.assertAlmostEqual(self.num(f"pk{i}-rel"), 100 * p["rel"], places=6)
        for i, r in enumerate(a.bands, 1):
            self.assertAlmostEqual(self.num(f"band{i}"), r["area"], places=6)
            self.assertAlmostEqual(self.num(f"band{i}-height"), r["height"], places=6)
        q = QA.assess(a.sp.x, a.sp.y, a.sp.yunit)
        if q.get("snr") is not None:
            self.assertAlmostEqual(self.num("snr"), q["snr"], places=6)
        fit = a.fits[0]
        self.assertAlmostEqual(self.num("fit1-r2"), fit["r2"], places=9)
        self.assertAlmostEqual(self.num("fit1-c1"), fit["bands"][0]["center"], places=6)
        self.assertAlmostEqual(self.num("mix1"), 70.0, places=6)
        self.assertIn("hit2", self.by)
        self.assertIn("hqi2", self.by)

    def test_every_value_has_a_group_and_a_clean_key(self):
        for v in self.values:
            self.assertTrue(v.get("group"), v["key"])
            self.assertRegex(v["key"], r"^[A-Za-z0-9-]+$")
            self.assertFalse(v["key"].endswith(("-eq", "-eqn")), v["key"])
        self.assertEqual(len(self.by), len(self.values))

    def test_calculated_values_have_equations(self):
        for key in ("peak1", "pk1-pos", "pk1-fwhm", "pk1-prom", "pk1-rel", "band1", "band1-height", "ratio1", "fit1-a1", "fit1-w1",
                    "fit1-r2", "fit1-rmse", "hqi1", "mixhqi", "mix1", "eq-z"):
            self.assertTrue(self.by[key].get("eq"), key)
        for v in self.values:
            for f in ("eq", "eqn"):
                if v.get(f):
                    self.assertNotRegex(v[f], r"(?<!\\)[%$]|\n", v["key"])

    def test_ratio_equation_matches(self):
        self.assertAlmostEqual(self.num("ratio1"), self.num("band1") / self.num("band2"), places=9)
        self.assertEqual(self.by["ratio1"]["eq"], "R_{1} = F_{1}/F_{2}")
        self.assertIn(r"{,}", self.by["ratio1"]["eqn"])

    def test_fit_area_equation_matches(self):
        h, w, area = self.num("fit1-h1"), self.num("fit1-w1"), self.num("fit1-a1")
        self.assertAlmostEqual(area, h * w * math.sqrt(math.pi / (4 * math.log(2))), places=6)

    def test_relative_intensity_equation_matches(self):
        prom = [self.num(f"pk{i}-prom") for i in range(1, min(len(self.a.peaks), 30) + 1)]
        top = max(p["prom"] for p in self.a.peaks)
        for i, p in enumerate(prom, 1):
            self.assertAlmostEqual(self.num(f"pk{i}-rel"), 100 * p / top, places=6)

    def test_at_most_thirty_items(self):
        x = np.linspace(4000, 400, 200)
        rows = [{"name": f"B{i}", "lo": 500.0, "hi": 600.0, "area": 1.0 + i, "height": 0.5, "pos": 550.0} for i in range(1, 36)]
        a = types.SimpleNamespace(bands=rows, sp=types.SimpleNamespace(yunit="A", x=x), state={"bands": [{} for _ in rows]})
        b = Bundle("ftir", "FTIR", "t", lang="en")
        b.add_values([(f"band{i}", f"B{i}", "1", "1") for i in range(1, 36)])
        VC._regions(VC._Cat(b, "en", "", "s"), a)
        keys = {v["key"] for v in b.values}
        self.assertIn("band30-height", keys)
        self.assertNotIn("band31-height", keys)
        self.assertTrue(all(v.get("eq") for v in b.values if re.fullmatch(r"band\d+", v["key"])))


class Comparison(unittest.TestCase):
    """A comparison bundle offers each spectrum's whole catalogue, with that spectrum's own numbers."""

    @classmethod
    def setUpClass(cls):
        cls.runs = [samples.make("pet"), samples.make("ps")]
        cls.states = [state(raw, name) for raw, name in cls.runs]
        cls.single = []
        for (raw, name), st in zip(cls.runs, cls.states):
            b = bundle.build([(raw, name, 0, json.loads(json.dumps(st)))], {"items": [{"name": name, "idx": 0}]}, "de")
            cls.single.append(next(i["values"] for i in b["items"] if i["kind"] == "values"))
        items = [(raw, name, 0, json.loads(json.dumps(st))) for (raw, name), st in zip(cls.runs, cls.states)]
        b = bundle.build(items, {"items": [{"name": n, "idx": 0} for _, n in cls.runs]}, "de")
        cls.values = next(i["values"] for i in b["items"] if i["kind"] == "values")
        cls.by = {v["key"]: v for v in cls.values}
        cls.names = [load_bytes(raw, name)[0].name for raw, name in cls.runs]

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
        for key in ("npeaks", "band1", "pk1-pos"):
            self.assertNotEqual(self.by[f"p1-{key}"]["num"], self.by[f"p2-{key}"]["num"], key)
        self.assertNotEqual(self.by["p1-ratio1"]["eqn"], self.by["p2-ratio1"]["eqn"])

    def test_same_name_keeps_groups_apart(self):
        raw, name = self.runs[0]
        st = self.states[0]
        b = bundle.build([(raw, name, 0, json.loads(json.dumps(st))), (raw, name, 0, json.loads(json.dumps(st)))],
                         {"items": [{"name": name, "idx": 0}, {"name": name, "idx": 0}]}, "en")
        by = {v["key"]: v for v in next(i["values"] for i in b["items"] if i["kind"] == "values")}
        self.assertNotEqual(by["p1-pk1-pos"]["group"], by["p2-pk1-pos"]["group"])

    def test_existing_key_wins(self):
        b = Bundle("ftir", "FTIR", "t", lang="en")
        b.add_values([("p1-snr", "old", "1", "1")])
        c = VC._Cat(b, "en", "p1", "s")
        self.assertFalse(c.add("snr", "neu", "new", 2.0, 1, "qualitaet", VC.S_NOISE))
        self.assertEqual([(v["label"], v["text"]) for v in b.values], [("old", "1")])


if __name__ == "__main__":
    unittest.main()
