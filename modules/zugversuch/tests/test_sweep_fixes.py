"""Fixes of the sweep: each against an independent reference value on synthetic data."""
import time
import unittest

import numpy as np

import zvsynth as Z
from flps import analyse


class FitWindow(unittest.TestCase):
    def test_long_linear_curve_is_fast_and_covers_the_line(self):
        n = 60000
        t = np.linspace(0, 600, n)
        y = 0.5 * t + np.random.default_rng(2).normal(0, 0.05, n)
        t0 = time.time()
        fit = analyse.grow_fit_window(t, y, n // 2, 1.0, 3)
        self.assertLess(time.time() - t0, 15)
        self.assertGreater(fit.n, 0.9 * n)
        self.assertAlmostEqual(fit.k, 0.5, 3)

    def test_small_curve_unchanged_by_galloping(self):
        # window rule on a bend: line to 100 s, then flatter; greedy window ends where the deviation reaches tol
        t = np.linspace(0, 200, 4001)
        y = np.where(t < 100, 2 * t, 200 + 0.5 * (t - 100))
        fit = analyse.grow_fit_window(t, y, 1000, 1.0, 3)
        self.assertAlmostEqual(fit.k, 2.0, 1)
        self.assertLess(t[fit.hi], 101)


class StrainFromChannel(unittest.TestCase):
    def test_extensometer_noise_does_not_inflate_strain(self):
        eps, sig = Z.with_break(*Z.steel(20000))
        r = Z.run(eps, sig, "noisy", noise=0.002)        # 0.002 % strain noise per sample
        self.assertAlmostEqual(r.kv["At_pct"], 25.0, delta=0.05)       # the old sum of |dL| gave 49.6
        i = int(np.argmax(sig))
        self.assertAlmostEqual(r.kv["Agt_pct"], 100 * eps[i], delta=0.05)

    def test_noise_free_unchanged(self):
        eps, sig = Z.with_break(*Z.steel(3000))
        r = Z.run(eps, sig, "clean")
        self.assertAlmostEqual(r.kv["At_pct"], 25.0, places=2)
        self.assertAlmostEqual(r.kv["E_fit"], 200000.0, delta=300)

    def test_unloading_step_does_not_count_as_extension(self):
        e1 = np.linspace(0, 0.004, 300)
        eps = np.concatenate([e1, np.linspace(0.004, 0.0035, 30), np.linspace(0.0035, 0.01, 300)])
        sig = np.minimum(Z.E * eps, 400)
        eps, sig = np.append(eps, [0.0101, 0.0102]), np.append(sig, [0.5, 0.2])
        r = Z.run(eps, sig, "cyc")
        self.assertAlmostEqual(r.kv["Agt_pct"], 100 * eps[int(np.argmax(sig))], delta=0.02)

    def test_speed_from_time_column_uses_loading_part_only(self):
        import labdataset as DSET
        from flps import dataset as ZD
        n = 400
        ext = np.concatenate([np.linspace(0, 5, n), np.full(200, 5.0)])        # 5 mm in 40 s, then hold at the end
        t = np.linspace(0, 100, n + 200)                                         # 100 s record, loading ends at 66.5 s
        force = np.concatenate([np.linspace(0, 1000, n), np.linspace(1000, 0.1, 200)])
        ds = DSET.from_columns("v", [{"key": "e", "name": "Weg", "unit": "mm", "values": ext},
                                     {"key": "t", "name": "Zeit", "unit": "s", "values": t},
                                     {"key": "F", "name": "Kraft", "unit": "N", "values": force}])
        raw, nm, c = ZD.make_raw(ds, {"load": "F", "ext": "e", "t": "t"}, {}, {"share": "s", "title": "v", "version": 1,
                                                                            "created": "2026-01-01T00:00:00"})
        self.assertAlmostEqual(c["speed_mm_min"], 5.0 / t[n - 1] * 60.0, delta=0.01)    # not 5 / 100 s


class SeriesKeys(unittest.TestCase):
    def test_same_20_char_prefix_gives_distinct_keys(self):
        import base64
        from flps import bundle
        eps, sig = Z.with_break(*Z.steel(600))
        a = Z.run(eps, sig, "Zugversuch_Alu6082_T6_01")
        b = Z.run(eps, sig * 1.1, "Zugversuch_Alu6082_T6_02")
        a.name, b.name = "Zugversuch_Alu6082_T6_01", "Zugversuch_Alu6082_T6_02"
        bd = bundle.build([a, b], {}, {"items": []}, lang="de")
        vals = base64.b64decode(bd["files"]["values.tex"]).decode()
        import re
        keys = re.findall(r"\{(zugversuch-alu6082-t[^}]*-max)\}", vals)
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(keys), 2)
        self.assertIn("zugversuch-alu6082-t-max", keys)     # first specimen keeps its old key
        v = {k: re.search(r"\{" + re.escape(k) + r"\}\{([^}]*)\}", vals).group(1) for k in keys}
        self.assertNotEqual(*v.values())


if __name__ == "__main__":
    unittest.main()
