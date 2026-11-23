"""Report values of the Mikroskopie module: what the key rows show is a value, with a group and its equation."""
import copy
import io
import math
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
from labbundle import slugify  # noqa: E402

from mikro import bundle  # noqa: E402
from mikro.analysis import run  # noqa: E402
from mikro.imageio import load_bytes, sample_image  # noqa: E402
from mikro.measure import sample_line  # noqa: E402

PIPE = [{"op": "background", "radius": 30}, {"op": "gauss", "sigma": 1.5},
        {"op": "threshold", "method": "otsu", "dark": True}, {"op": "fill"}]
STATE = {"pipeline": PIPE, "particles": {"size_min": 2}, "grain": {"boundary": "bg"},
         "phases": {"classes": [{"name": "A", "lo": 0, "hi": 200}, {"name": "B", "lo": 201, "hi": 70000}],
                    "grid": {"rows": 10, "cols": 10}},
         "rois": [{"type": "rect", "x": 50, "y": 60, "w": 200, "h": 150, "name": "Feld A"},
                  {"type": "line", "x1": 100, "y1": 300, "x2": 600, "y2": 320, "name": "L1"}]}


def values(b):
    return {v["key"]: v for v in next(i["values"] for i in b["items"] if i.get("kind") == "values")}


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = sample_image()
        cls.st = load_bytes(cls.raw, cls.name)
        cls.b = {lang: bundle.build([(cls.st, cls.raw, copy.deepcopy(STATE))], {"items": []}, lang) for lang in ("de", "en")}
        cls.v = values(cls.b["de"])
        cls.a = run(cls.st, copy.deepcopy(STATE), "de")

    def test_key_rows_are_values(self):
        s = self.a.part["summary"]
        for key, want in (("n", s["Count"]), ("areaFrac", s["AreaFraction"]), ("meanECD", s["MeanECD"]), ("sdECD", s["SDECD"]),
                          ("D10", s["D10"]), ("D50", s["D50"]), ("D90", s["D90"]), ("Dv50", s["Dv50"]),
                          ("meanCirc", s["MeanCirc"]), ("sdCirc", s["SDCirc"]), ("meanAR", s["MeanAR"]),
                          ("meanSolidity", s["MeanSolidity"]), ("regionArea", s["RegionArea"])):
            self.assertAlmostEqual(self.v[key]["num"], want, places=9, msg=key)
        m = self.a.measurements[1]
        for key, f in (("roi2Length", "Length"), ("roi2Mean", "Mean"), ("roi2SD", "StdDev"), ("roi2Median", "Median"),
                       ("roi2Min", "Min"), ("roi2Max", "Max")):
            self.assertAlmostEqual(self.v[key]["num"], m[f], places=6, msg=key)

    def test_everything_has_a_group_and_clean_keys(self):
        for lang in ("de", "en"):
            vals = next(i["values"] for i in self.b[lang]["items"] if i.get("kind") == "values")
            keys = [v["key"] for v in vals]
            self.assertEqual(len(keys), len(set(keys)))
            for v in vals:
                self.assertRegex(v["key"], r"^[A-Za-z0-9-]+$")
                self.assertFalse(v["key"].endswith(("-eq", "-eqn")), v["key"])
                self.assertTrue(v.get("group"), v["key"])

    def test_equations_are_one_line_of_math(self):
        for lang in ("de", "en"):
            for v in values(self.b[lang]).values():
                for field in ("eq", "eqn"):
                    t = v.get(field)
                    if not t:
                        continue
                    self.assertNotIn("$", t, v["key"])
                    self.assertNotIn("\n", t, v["key"])
                    self.assertIsNone(re.search(r"(?<!\\)%", t), v["key"])
                    self.assertEqual(t.count("{") - t.count("\\{"), t.count("}") - t.count("\\}"), v["key"])
                    self.assertIsNone(re.search(r"_[A-Za-z]_", t), v["key"])

    def test_calculated_values_have_equations(self):
        for key in ("areaFrac", "meanECD", "sdECD", "D50", "cvECD", "density", "grainLbar", "grainG", "grainN", "grainGpl",
                    "phase1Frac", "phaseRest", "roi2Delta", "roi2DeltaPct", "roi2MeanStep", "roi2Slope", "spanD"):
            self.assertTrue(self.v[key].get("eq"), key)

    def test_area_fraction_equation(self):
        s = self.a.part["summary"]
        self.assertAlmostEqual(self.v["areaFrac"]["num"], 100 * self.v["fgArea"]["num"] / self.v["regionArea"]["num"], places=9)
        self.assertAlmostEqual(self.v["cvECD"]["num"], s["SDECD"] / s["MeanECD"] * 100, places=9)

    def test_grain_equations(self):
        it = self.a.grain["intercept"]
        self.assertAlmostEqual(self.v["grainLbar"]["num"], self.v["grainL"]["num"] / self.v["grainP"]["num"], places=9)
        self.assertAlmostEqual(self.v["grainG"]["num"], -6.6457 * math.log10(it["lbar_mm"]) - 3.298, places=9)

    def test_profile_differences(self):
        r = STATE["rois"][1]
        _d, y = sample_line(self.a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], 1)
        first, last = float(y[0]), float(y[-1])
        self.assertAlmostEqual(self.v["roi2Delta"]["num"], last - first, places=6)
        self.assertAlmostEqual(self.v["roi2DeltaPct"]["num"], (last - first) / first * 100, places=6)
        self.assertAlmostEqual(self.v["roi2MeanStep"]["num"], (last - first) / (y.size - 1), places=6)
        self.assertAlmostEqual(self.v["roi2MeanStepPct"]["num"], float((np.diff(y) / y[:-1]).mean() * 100), places=6)

    def test_individual_particles_stop_at_30(self):
        rows = self.a.part["rows"]
        self.assertGreater(len(rows), 30)
        self.assertIn("p30ECD", self.v)
        self.assertNotIn("p31ECD", self.v)
        self.assertAlmostEqual(self.v["p1ECD"]["num"], rows[0]["ECD"], places=9)

    def test_needs_follow_the_siblings(self):
        self.assertEqual(self.v["meanPerim"]["needs"], self.v["meanECD"]["needs"])
        self.assertEqual(self.v["grainPL"]["needs"], self.v["grainP"]["needs"])
        self.assertEqual(self.v["phase1Pixels"]["needs"], self.v["phase1Frac"]["needs"])

    def test_two_images_compare_with_the_first(self):
        st2 = load_bytes(self.raw, "zweites.tif")
        b = bundle.build([(self.st, self.raw, copy.deepcopy(STATE)), (st2, self.raw, copy.deepcopy(STATE))], {"items": []}, "en")
        v = values(b)
        k = next(x[:-len("-D50-delta")] for x in v if x.endswith("-D50-delta"))
        self.assertAlmostEqual(v[f"{k}-D50-delta"]["num"], 0.0, places=9)        # same image twice
        self.assertAlmostEqual(v[f"{k}-D50-pct"]["num"], 0.0, places=9)
        self.assertIn("felder-grainG-mean", v)
        self.assertTrue(all(x.get("group") for x in v.values()))

    def test_two_different_images_each_offer_their_catalogue(self):
        from PIL import Image
        im = Image.open(io.BytesIO(self.raw))
        w, h = im.size
        buf = io.BytesIO()
        im.crop((0, 0, w // 2, h // 2)).save(buf, format="PNG")
        raw2 = buf.getvalue()
        st2 = load_bytes(raw2, "ausschnitt.png")
        s1, s2 = copy.deepcopy(STATE), copy.deepcopy(STATE)
        s2["particles"] = {"size_min": 40}
        s2["rois"] = [{"type": "line", "x1": 10, "y1": 20, "x2": 200, "y2": 120, "name": "L2"}]
        s2["calib"] = {"pw": 400.0, "ph": 400.0, "unit": "nm"}       # eigene Einheit: der Vergleich rechnet in die des ersten Bilds um
        for lang in ("de", "en"):
            b = bundle.build([(self.st, self.raw, copy.deepcopy(s1)), (st2, raw2, copy.deepcopy(s2))], {"items": []}, lang)
            v = values(b)
            names = [self.st.name, "ausschnitt.png"]
            keys = [slugify(n, 24) for n in names]
            for k, name, st, state in zip(keys, names, (self.st, st2), (s1, s2)):
                a = run(st, copy.deepcopy(state), lang)
                s = a.part["summary"]
                for key, want in (("n", s["Count"]), ("areaFrac", s["AreaFraction"]), ("meanECD", s["MeanECD"]), ("sdECD", s["SDECD"]),
                                  ("D90", s["D90"]), ("meanCirc", s["MeanCirc"]), ("regionArea", s["RegionArea"])):
                    self.assertAlmostEqual(v[f"{k}-{key}"]["num"], want, places=9, msg=f"{k} {key}")
                if st is st2:                                        # bestehender Schlüssel bleibt in der Bezugseinheit
                    self.assertAlmostEqual(v[f"{k}-D50"]["num"], s["D50"] / 1000.0, places=9)
                    self.assertEqual(v[f"{k}-D50"]["unit"], self.st.calib.unit)
                    self.assertAlmostEqual(v[f"{k}-vgl-meanECD"]["num"], s["MeanECD"] / 1000.0, places=9)
                    self.assertEqual(v[f"{k}-meanECD"]["unit"], "nm")
                self.assertAlmostEqual(v[f"{k}-areaFrac"]["num"], 100 * v[f"{k}-fgArea"]["num"] / v[f"{k}-regionArea"]["num"], places=9)
                self.assertTrue(v[f"{k}-meanECD"].get("eq"))
                self.assertTrue(v[f"{k}-meanECD"]["group"].startswith(name + ": "))
                self.assertTrue(v[f"{k}-n"]["group"].startswith(name + ": "))
            self.assertNotEqual(v[f"{keys[0]}-meanECD"]["num"], v[f"{keys[1]}-meanECD"]["num"])
            self.assertNotEqual(v[f"{keys[0]}-cvECD"]["eqn"], v[f"{keys[1]}-cvECD"]["eqn"])
            self.assertIn(f"{keys[1]}-D50-delta", v)
            self.assertIn(f"{keys[0]}-roi2Delta", v)
            self.assertIn(f"{keys[1]}-roi1Delta", v)
            self.assertEqual(len(v), len(next(i["values"] for i in b["items"] if i.get("kind") == "values")))
            for x in v.values():
                self.assertRegex(x["key"], r"^[A-Za-z0-9-]+$")
                self.assertFalse(x["key"].endswith(("-eq", "-eqn")), x["key"])
                self.assertTrue(x.get("group"), x["key"])


if __name__ == "__main__":
    unittest.main()
