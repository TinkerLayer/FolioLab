"""Fits recover known parameters and uncertainties. Reference values are analytic or from a Monte Carlo over the noise."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from labcalc import stats as S  # noqa: E402

import helpers as H  # noqa: E402
from diagramme import fits as FT  # noqa: E402
from diagramme.messages import DiagError, Notes  # noqa: E402


def run(model, x, y, u=None, **kw):
    notes = Notes()
    return FT.fit(H.fit_spec(model, **kw), H.frame_of(x, y, u), notes), notes


class Analytic(unittest.TestCase):
    def test_line_exact(self):
        x = np.arange(1.0, 11.0)
        r, _ = run("linear", x, 3 + 2 * x)
        self.assertAlmostEqual(r.value("a"), 3, places=9)
        self.assertAlmostEqual(r.value("b"), 2, places=9)
        self.assertAlmostEqual(r.stats["r2"], 1.0, places=12)

    def test_unweighted_line_against_textbook_formulas(self):
        rng = np.random.default_rng(11)
        x = np.linspace(0, 20, 25)
        y = 1.5 + 0.7 * x + rng.normal(0, 0.4, x.size)
        r, _ = run("linear", x, y)
        n = x.size
        sxx = float(((x - x.mean()) ** 2).sum())
        b = float(((x - x.mean()) * (y - y.mean())).sum()) / sxx
        a = y.mean() - b * x.mean()
        res = y - a - b * x
        s2 = float((res ** 2).sum()) / (n - 2)
        ub = math.sqrt(s2 / sxx)
        ua = math.sqrt(s2 * (1 / n + x.mean() ** 2 / sxx))
        self.assertAlmostEqual(r.value("a"), a, places=9)
        self.assertAlmostEqual(r.value("b"), b, places=9)
        self.assertAlmostEqual(r.u("a"), ua, places=9)
        self.assertAlmostEqual(r.u("b"), ub, places=9)
        self.assertAlmostEqual(r.stats["s"], math.sqrt(s2), places=9)
        self.assertAlmostEqual(r.stats["rmse"], math.sqrt(float((res ** 2).sum()) / n), places=9)
        r2 = 1 - float((res ** 2).sum()) / float(((y - y.mean()) ** 2).sum())
        self.assertAlmostEqual(r.stats["r2"], r2, places=9)
        self.assertAlmostEqual(r.stats["r2_adj"], 1 - (1 - r2) * (n - 1) / (n - 2), places=9)
        self.assertAlmostEqual(r.stats["aic"], n * math.log(float((res ** 2).sum()) / n) + 2 * 3, places=8)

    def test_weighted_line_against_closed_form(self):
        rng = np.random.default_rng(5)
        x = np.linspace(1, 10, 30)
        u = 0.1 + 0.05 * x
        y = 2 - 0.3 * x + rng.normal(0, 1, x.size) * u
        r, _ = run("linear", x, y, u)
        w = 1 / u ** 2
        Sw, Sx, Sy, Sxx, Sxy = w.sum(), (w * x).sum(), (w * y).sum(), (w * x * x).sum(), (w * x * y).sum()
        d = Sw * Sxx - Sx ** 2
        a, b = (Sxx * Sy - Sx * Sxy) / d, (Sw * Sxy - Sx * Sy) / d
        self.assertAlmostEqual(r.value("a"), a, places=9)
        self.assertAlmostEqual(r.value("b"), b, places=9)
        self.assertAlmostEqual(r.u("a"), math.sqrt(Sxx / d), places=9)            # known uncertainties: absolute covariance
        self.assertAlmostEqual(r.u("b"), math.sqrt(Sw / d), places=9)
        chi2 = float((w * (y - a - b * x) ** 2).sum())
        self.assertAlmostEqual(r.stats["chi2"], chi2, places=7)
        self.assertAlmostEqual(r.stats["chi2_red"], chi2 / (x.size - 2), places=7)
        self.assertAlmostEqual(r.stats["aic"], chi2 + 2 * 2, places=7)

    def test_relative_sigma_scales_with_reduced_chi2(self):
        rng = np.random.default_rng(6)
        x = np.linspace(1, 10, 30)
        u = np.full(x.size, 0.2)
        y = 1 + x + rng.normal(0, 0.5, x.size)
        a, _ = run("linear", x, y, u, sigma="absolute")
        b, _ = run("linear", x, y, u, sigma="relative")
        self.assertAlmostEqual(b.u("b") / a.u("b"), math.sqrt(a.stats["chi2_red"]), places=8)
        c, _ = run("linear", x, y)
        self.assertAlmostEqual(b.u("b"), c.u("b"), places=8)        # equal weights: same as unweighted

    def test_polynomial_far_from_origin(self):
        """Centring keeps a cubic exact where a raw Vandermonde matrix would lose it."""
        x = np.linspace(1000, 1010, 50)
        p = [5.0, -2.0, 0.003, 0.0001]
        y = sum(c * x ** i for i, c in enumerate(p))
        r, _ = run("poly", x, y, degree=3)
        np.testing.assert_allclose(r.predict(x), y, rtol=1e-9)
        self.assertAlmostEqual(r.value("c3"), p[3], places=7)

    def test_poly_band_matches_formula(self):
        rng = np.random.default_rng(2)
        x = np.linspace(0, 5, 20)
        y = 1 + x + rng.normal(0, 0.1, x.size)
        r, _ = run("linear", x, y)
        n = x.size
        sxx = float(((x - x.mean()) ** 2).sum())
        t = S.t_ppf(0.975, n - 2)
        s = r.stats["s"]
        x0 = np.array([0.0, 2.5, 5.0])
        b = r.bands(x0, 0.95)
        hw = t * s * np.sqrt(1 / n + (x0 - x.mean()) ** 2 / sxx)
        hp = t * s * np.sqrt(1 + 1 / n + (x0 - x.mean()) ** 2 / sxx)
        np.testing.assert_allclose(b["conf"][1] - b["y"], hw, rtol=1e-8)
        np.testing.assert_allclose(b["pred"][1] - b["y"], hp, rtol=1e-8)

    def test_nonlinear_band_agrees_with_linear_theory(self):
        """A model linear in its parameters, solved by LM (with a fixed parameter), gives the same band as the exact one."""
        rng = np.random.default_rng(4)
        x = np.linspace(1, 9, 25)
        y = 0.5 + 2 * np.log(x) + rng.normal(0, 0.05, x.size)
        r, _ = run("log", x, y)
        L = np.column_stack([np.ones(x.size), np.log(x)])
        C = np.linalg.inv(L.T @ L) * (((y - L @ np.linalg.lstsq(L, y, rcond=None)[0]) ** 2).sum() / (x.size - 2))
        self.assertAlmostEqual(r.u("a"), math.sqrt(C[0, 0]), places=6)
        self.assertAlmostEqual(r.u("b"), math.sqrt(C[1, 1]), places=6)


class Models(unittest.TestCase):
    def check(self, model, x, truth, rel=0.02, **kw):
        m = FT.make_model({"model": model, **kw})
        p = [truth[n] for n in m.params]
        y = m.fn(x, *p)
        r, _ = run(model, x, y + np.random.default_rng(3).normal(0, 1e-3 * float(np.ptp(y)), x.size), **kw)
        for n in m.params:
            # within the relative tolerance, or within four reported uncertainties for a poorly determined parameter
            tol = max(rel * max(abs(truth[n]), 1e-3), 4 * (r.u(n) or 0.0))
            self.assertLess(abs(r.value(n) - truth[n]), tol, f"{model}.{n}")
            self.assertLess(r.u(n), 0.25 * max(abs(truth[n]), 1e-3), f"{model}.{n} uncertainty")
        self.assertGreater(r.stats["r2"], 0.999)
        self.assertTrue(r.converged)
        exact, _ = run(model, x, y, **kw)                   # noise-free data: the parameters themselves
        for n in m.params:
            self.assertLess(abs(exact.value(n) - truth[n]), 1e-3 * max(abs(truth[n]), 1e-3), f"{model}.{n} exact")

    def test_exp(self):
        self.check("exp", np.linspace(0, 4, 60), {"A": 3.0, "k": -0.9, "c": 0.5})

    def test_power(self):
        self.check("power", np.linspace(1, 10, 50), {"A": 2.0, "n": 1.7})

    def test_log(self):
        self.check("log", np.linspace(1, 30, 50), {"a": 1.0, "b": 2.5})

    def test_gauss(self):
        self.check("gauss", np.linspace(-5, 15, 200), {"A": 4.0, "xc": 6.2, "w": 1.3, "y0": 0.5})

    def test_lorentz(self):
        self.check("lorentz", np.linspace(-10, 20, 300), {"A": 2.0, "xc": 3.3, "w": 0.8, "y0": -0.2})

    def test_pvoigt(self):
        self.check("pvoigt", np.linspace(-10, 20, 400), {"A": 3.0, "xc": 4.0, "w": 1.1, "eta": 0.4, "y0": 0.1}, rel=0.05)

    def test_logistic(self):
        self.check("logistic", np.linspace(0, 20, 120), {"y0": 1.0, "A": 5.0, "k": 0.9, "x0": 8.5})

    def test_falling_logistic(self):
        self.check("logistic", np.linspace(0, 20, 120), {"y0": 1.0, "A": 5.0, "k": -0.8, "x0": 11.0})

    def test_arrhenius(self):
        self.check("arrhenius", np.linspace(280, 420, 40), {"A": 2e9, "Ea": 60000.0})

    def test_michaelis(self):
        self.check("michaelis", np.linspace(0.1, 30, 60), {"Vmax": 7.0, "Km": 2.5})

    def test_custom_formula(self):
        x = np.linspace(0, 10, 100)
        y = 2.0 * np.sin(1.5 * x) + 0.3
        r, _ = run("custom", x, y, formula="amp * sin(w * x) + off", params=["amp", "w", "off"], start={"amp": 1.5, "w": 1.45, "off": 0})
        self.assertAlmostEqual(r.value("amp"), 2.0, places=5)
        self.assertAlmostEqual(r.value("w"), 1.5, places=5)
        self.assertAlmostEqual(r.value("off"), 0.3, places=5)

    def test_custom_formula_cannot_escape(self):
        for src in ("__import__('os').system('x') + x", "x.__class__", "open('f') + x", "[a for a in x][0]"):
            with self.subTest(src), self.assertRaises(DiagError):
                run("custom", [1, 2, 3], [1, 2, 3], formula=src)

    def test_uncertainty_matches_monte_carlo(self):
        """A Gaussian fit: the reported uncertainty equals the spread of the estimate over repeated noise."""
        x = np.linspace(-4, 4, 60)
        sigma = 0.03
        m = FT.make_model({"model": "gauss"})
        truth = {"A": 2.0, "xc": 0.3, "w": 0.9, "y0": 0.1}
        clean = m.fn(x, *[truth[n] for n in m.params])
        rng = np.random.default_rng(99)
        est = []
        for _ in range(300):
            est.append(run("gauss", x, clean + rng.normal(0, sigma, x.size), np.full(x.size, sigma))[0].value("xc"))
        r, _ = run("gauss", x, clean, np.full(x.size, sigma))
        self.assertAlmostEqual(float(np.mean(est)), truth["xc"], delta=2 * r.u("xc") / math.sqrt(300) + 1e-4)
        self.assertLess(abs(float(np.std(est, ddof=1)) / r.u("xc") - 1), 0.15)


class Options(unittest.TestCase):
    def test_fixed_parameter(self):
        x = np.linspace(0, 4, 40)
        y = 2 * np.exp(0.5 * x)
        r, _ = run("exp", x, y, fixed={"c": 0})
        self.assertEqual(r.value("c"), 0.0)
        self.assertIsNone(r.u("c"))
        self.assertAlmostEqual(r.value("A"), 2, places=5)
        self.assertEqual(r.stats["k"], 2)
        self.assertTrue(next(p for p in r.to_dict()["params"] if p["name"] == "c")["fixed"])

    def test_fixed_slope_in_a_line(self):
        x = np.arange(10.0)
        r, _ = run("linear", x, 1 + 2 * x, fixed={"b": 2})
        self.assertAlmostEqual(r.value("a"), 1, places=6)

    def test_bounds_hold(self):
        x = np.linspace(0, 10, 50)
        y = 3 + 2 * x
        r, notes = run("linear", x, y, bounds={"b": [0, 1.5]})
        self.assertEqual(r.value("b"), 1.5)
        self.assertTrue(any("bound" in n["en"] for n in notes.items))
        self.assertTrue(next(p for p in r.to_dict()["params"] if p["name"] == "b")["at_bound"])

    def test_swapped_bounds(self):
        with self.assertRaises(DiagError):
            run("linear", [1, 2, 3], [1, 2, 3], bounds={"a": [2, 1]})

    def test_range_and_omit(self):
        x = np.arange(20.0)
        y = 1 + 2 * x
        y[3] = 100
        y[15] = -50
        r, _ = run("linear", x, y, range=[0, 10], omit=[3])
        self.assertAlmostEqual(r.value("b"), 2, places=9)
        self.assertEqual(r.stats["n"], 10)

    def test_too_few_points(self):
        with self.assertRaises(DiagError):
            run("gauss", [1, 2], [1, 2])

    def test_no_points(self):
        with self.assertRaises(DiagError):
            run("linear", [1, 2, 3], [1, 2, 3], range=[10, 20])

    def test_exact_fit_has_no_dof(self):
        r, notes = run("linear", [1, 2], [3, 5])
        self.assertEqual(r.stats["dof"], 0)
        self.assertIsNone(r.u("a"))
        self.assertTrue(notes.items)
        self.assertIsNone(r.bands([1.5])["conf"])

    def test_constant_x_is_singular(self):
        r, notes = run("logistic", [1.0] * 8, [1, 2, 3, 4, 1, 2, 3, 4], start={"x0": 1.0})
        self.assertTrue(notes.items)
        d = r.to_dict()
        self.assertIsNone(d["cov"])

    def test_power_drops_nonpositive_x(self):
        x = np.array([-1, 0, 1, 2, 3, 4.0])
        r, notes = run("power", x, np.array([0, 0, 2, 8, 18, 32.0]))
        self.assertEqual(r.stats["n"], 4)
        self.assertTrue(notes.items)
        self.assertAlmostEqual(r.value("n"), 2, places=5)

    def test_zero_uncertainty_points_left_out(self):
        x = np.arange(10.0)
        u = np.full(10, 0.1)
        u[4] = 0
        r, notes = run("linear", x, 2 * x, u)
        self.assertEqual(r.stats["n"], 9)
        self.assertTrue(notes.items)

    def test_to_dict_is_json_ready(self):
        import json
        r, _ = run("linear", [1, 2], [3, 5])
        json.dumps(r.to_dict(), allow_nan=False)

    def test_fmt_pm(self):
        self.assertEqual(FT.fmt_pm(3.0264, 0.0231, "de"), "3,026 ± 0,023")
        self.assertEqual(FT.fmt_pm(1234.56, 12.3, "en"), "1235 ± 12")
        self.assertEqual(FT.fmt_pm(-1.5, 0.25, "en"), "−1.50 ± 0.25")
        self.assertEqual(FT.fmt_pm(2.0, None, "en"), "2")


if __name__ == "__main__":
    unittest.main()
