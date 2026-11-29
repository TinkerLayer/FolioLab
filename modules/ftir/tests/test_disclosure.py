"""Result disclosure (docs/RULES.md, rule 11): every value of the FTIR bundle has its equation with the numbers put in, or a
kind that says why it has none. The fixtures are the synthetic samples of the module."""
import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labbundle  # noqa: E402
from labbundle import Bundle  # noqa: E402

from ftir import bundle, quality as QA, samples, search, valuecat as VC  # noqa: E402
from ftir.analysis import run  # noqa: E402
from ftir.readers import Spectrum, load_bytes  # noqa: E402
from test_value_catalogue import state  # noqa: E402

ONLY_VALUES = {"figures": False, "tables": False, "values": True, "data": False, "citations": False, "text": False}
BANDS = [{"name": "CO", "lo": 1660, "hi": 1770}, {"name": "CH", "lo": 1410, "hi": 1490}]
RATIOS = [{"name": "CI", "num": "CO", "den": "CH"}]


def values_of(items, lang="de", request=None):
    b = bundle.build(items, dict({"items": []}, **(request or {})), lang, include=ONLY_VALUES)
    return next(i["values"] for i in b["items"] if i["kind"] == "values")


def spectrum(yunit="A", noisy=False):
    x = np.arange(600.0, 4000.0 + 1e-9, 2.0)
    a = 0.8 * np.exp(-0.5 * ((x - 1715) / 12) ** 2) + 0.3 * np.exp(-0.5 * ((x - 1450) / 10) ** 2) + 0.02
    rng = np.random.default_rng(5)
    a = a + rng.normal(0, 0.0008, len(x))
    if noisy:
        m = (x > 1950) & (x < 2300)
        a[m] += rng.normal(0, 0.02, int(m.sum()))
    y = 100 * 10 ** (-a) if yunit in ("T", "R") else a
    return Spectrum(name="synth", x=x, y=y, yunit=yunit, meta={})


def catalogue(sp, st, lang="de"):
    a = run(sp, json.loads(json.dumps(st)), lang)
    b = Bundle("ftir", "FTIR", "t", lang=lang)
    if a.unc and a.unc.get("results"):
        from ftir import uncert as UC
        UC.report(b, a.unc, lang)
    VC.add_catalogue(b, a, {}, [], None, lang)
    VC.describe_rest(b, lang, "", "", a.equations, a)
    return a, b.values


class Gaps(unittest.TestCase):
    def assertNoGaps(self, values, where=""):
        self.assertTrue(values, where)
        gaps = labbundle.disclosure_gaps(values)
        self.assertEqual(gaps, {"no_values": [], "no_equation": []}, where)
        for v in values:
            for f in ("eq", "eqn"):
                if v.get(f):
                    self.assertNotRegex(v[f], r"(?<!\\)[%$]|[\r\n]", v["key"])

    def test_single_and_comparison_in_both_languages(self):
        runs = [samples.make("pet"), samples.make("ps")]
        states = [state(raw, name) for raw, name in runs]
        for lang in ("de", "en"):
            one = values_of([(runs[0][0], runs[0][1], 0, json.loads(json.dumps(states[0])))], lang)
            self.assertNoGaps(one, lang)
            both = values_of([(r, n, 0, json.loads(json.dumps(st))) for (r, n), st in zip(runs, states)], lang)
            self.assertNoGaps(both, lang)

    def test_every_y_unit(self):
        st = {"peaks": {"params": {}}, "groups": True, "bands": BANDS, "ratios": RATIOS,
              "fits": [{"lo": 1660, "hi": 1770, "shape": "gauss", "baseline": "linear", "centers": [1715]}]}
        for unit in ("A", "T", "R"):
            for lang in ("de", "en"):
                self.assertNoGaps(catalogue(spectrum(unit), st, lang)[1], f"{unit} {lang}")

    def test_reflectance_has_no_double_subscript(self):
        _, values = catalogue(spectrum("R"), {"peaks": {"params": {}}, "bands": BANDS})
        for v in values:
            for f in ("eq", "eqn"):
                self.assertNotIn(r"A_\mathrm{R}_", v.get(f) or "", v["key"])

    def test_fit_shapes_and_zero_base(self):
        bands = [dict(BANDS[0], base="zero"), BANDS[1]]
        for shape in ("gauss", "lorentz", "pvoigt"):
            for base in ("linear", "none"):
                st = {"bands": bands, "fits": [{"lo": 1660, "hi": 1770, "shape": shape, "baseline": base, "centers": [1715]}]}
                self.assertNoGaps(catalogue(spectrum(), st)[1], f"{shape} {base}")

    def test_noisy_range(self):
        _, values = catalogue(spectrum(noisy=True), {"peaks": {"params": {}}})
        keys = {v["key"] for v in values}
        self.assertIn("noisy1-hi", keys)
        self.assertNoGaps(values)

    def test_uncertainty_methods_and_own_equations(self):
        eqs = [{"sym": "z", "label": "Index", "expr": "B1/B2 + 1"}, {"sym": "w", "label": "Zwei", "expr": "2*z"}]
        for meth in ("gum", "gauss", "worst", "mc"):
            st = {"peaks": {"params": {}}, "bands": BANDS, "ratios": RATIOS, "equations": eqs,
                  "unc": {"noise": {"parts": [{"kind": "u", "u": 0.001}]}}, "unc_noise": {"mode": "manual"},
                  "unc_method": {"method": meth}}
            raw, name = samples.make("ps")
            self.assertNoGaps(values_of([(raw, name, 0, st)]), meth)

    def test_replicates(self):
        st = {"bands": [{"name": "Band", "lo": 1500, "hi": 1800}]}
        runs = [samples.make("pet"), samples.make("mix")]
        values = values_of([(r, n, 0, json.loads(json.dumps(st))) for r, n in runs], request={"unc_replicates": True})
        self.assertTrue(any(v["key"].startswith("rep-") for v in values))
        self.assertNoGaps(values)


class Numbers(unittest.TestCase):
    """The numbers in eqn are the ones the calculation used."""

    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = samples.make("pet")
        cls.st = state(cls.raw, cls.name)
        b = bundle.build([(cls.raw, cls.name, 0, json.loads(json.dumps(cls.st)))],
                         {"items": [{"name": cls.name, "idx": 0, "state": cls.st}]}, "de", include=ONLY_VALUES)
        cls.by = {v["key"]: v for v in next(i["values"] for i in b["items"] if i["kind"] == "values")}
        cls.a = run(load_bytes(cls.raw, cls.name)[0], json.loads(json.dumps(cls.st)))
        cls.c = VC._Cat(Bundle("ftir", "FTIR", "t", lang="de"), "de", "", "")

    def test_peak_prominence_and_share(self):
        p = self.a.peaks[0]
        top = max(q["prom"] for q in self.a.peaks)
        eqn = self.by["pk1-rel"]["eqn"]
        self.assertIn(self.c.g(p["prom"]), eqn)
        self.assertIn(self.c.g(top), eqn)
        self.assertTrue(eqn.endswith(self.c.n(100 * p["rel"], 1)), eqn)

    def test_peak_position_uses_its_three_points(self):
        p = self.a.peaks[0]
        i = self.a.peak_trace[p["x"]][0]
        sp = self.a.sp
        y0, y1, y2 = float(sp.y[i - 1]), float(sp.y[i]), float(sp.y[i + 1])
        got = float(sp.x[i]) + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) * (float(sp.x[i + 1]) - float(sp.x[i - 1])) / 2
        self.assertAlmostEqual(got, p["x"], places=9)
        eqn = self.by["pk1-pos"]["eqn"]
        self.assertIn(self.c.n(sp.x[i], 2), eqn)
        self.assertTrue(eqn.endswith(self.c.n(p["x"], 1)), eqn)

    def test_width_ends_in_its_limits(self):
        eqn = self.by["pk1-fwhm"]["eqn"]
        m = re.search(r"w = ([\d{},]+) - ([\d{},]+) = ([\d{},]+)$", eqn)
        self.assertIsNotNone(m, eqn)
        hi, lo, w = (float(t.replace("{,}", ".")) for t in m.groups())
        self.assertAlmostEqual(hi - lo, w, delta=0.11)
        self.assertAlmostEqual(w, self.a.peaks[0]["fwhm"], delta=0.051)

    def test_band_area_and_height(self):
        r = self.a.bands[0]
        self.assertTrue(self.by["band1"]["eqn"].endswith(self.c.n(r["area"], 3)))
        m = re.fullmatch(r"H = (-?[\d{},]+) - \(?(-?[\d{},]+)\)? = ([\d{},]+)", self.by["band1-height"]["eqn"])
        self.assertIsNotNone(m, self.by["band1-height"]["eqn"])
        top, base, h = (float(t.replace("{,}", ".")) for t in m.groups())
        self.assertAlmostEqual(top - base, r["height"], delta=0.002)
        self.assertAlmostEqual(h, r["height"], delta=0.0006)

    def test_fit_statistics(self):
        fr = self.a.fits[0]
        ssr = float(np.sum((fr["y"] - fr["fit"]) ** 2))
        self.assertAlmostEqual(math.sqrt(ssr / fr["n"]), fr["rmse"], places=12)
        self.assertIn(self.c.g(ssr), self.by["fit1-r2"]["eqn"])
        self.assertIn(f"\\max({fr['n']}-5,\\,1) = {fr['dof']}", self.by["fit1-dof"]["eqn"])

    def test_noise_uses_the_median_of_the_residual(self):
        t = {}
        q = QA.assess(self.a.sp.x, self.a.sp.y, self.a.sp.yunit, trace=t)
        self.assertAlmostEqual(1.4826 * t["median_r"] / math.sqrt(1 - 7 / 21), q["sigma"], places=12)
        self.assertIn(self.c.g(t["median_r"]), self.by["noise"]["eqn"])

    def test_trace_changes_nothing(self):
        sp = self.a.sp
        self.assertEqual({k: v for k, v in QA.assess(sp.x, sp.y, sp.yunit).items()},
                         {k: v for k, v in QA.assess(sp.x, sp.y, sp.yunit, trace={}).items()})

    def test_hqi_puts_in_r_only_when_it_reproduces_the_score(self):
        raw, name = samples.make("ps")
        st = state(raw, name)
        q = VC._vec(st["search"]["query"])
        mask = search.region_mask(None, search.DEFAULT_EXCLUDE)
        c = VC._Cat(Bundle("ftir", "FTIR", "t", lang="en"), "en", "", "")
        h = st["search"]["hits"][0]
        eqn = VC._hqi_eqn(c, "corr", h, q, mask)
        self.assertNotIn("max(r", eqn)
        self.assertTrue(eqn.endswith(c.n(h["hqi"], 1)), eqn)
        wrong = dict(h, hqi=h["hqi"] / 2)
        self.assertIn(r"\max(r,0)^2", VC._hqi_eqn(c, "corr", wrong, q, mask))


if __name__ == "__main__":
    unittest.main()
