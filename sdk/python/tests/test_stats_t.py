"""labcalc.stats: argument checks and t_crit against published values."""
import math
import unittest

from labcalc import stats as S


class TPpfTest(unittest.TestCase):
    def test_table_values(self):
        # two-sided 95 %: Student's t table
        for df, want in ((1, 12.7062047), (2, 4.3026527), (5, 2.5705818), (10, 2.2281389), (30, 2.0422725),
                         (120, 1.9799304)):
            self.assertAlmostEqual(S.t_crit(0.95, df), want, places=6, msg=f"df={df}")
            self.assertAlmostEqual(S.t_ppf(0.975, df), want, places=6)
        self.assertAlmostEqual(S.t_ppf(0.5, 7), 0.0, places=6)      # the median; the cdf is exact to about 1e-9
        self.assertAlmostEqual(S.t_ppf(0.025, 10), -2.2281389, places=6)

    def test_df_one_is_cauchy_also_far_in_the_tail(self):
        # quantile of the Cauchy distribution: tan(pi (p - 1/2)); the old search cut it at 1000
        for p in (0.9, 0.999, 0.9999, 0.999999):
            self.assertAlmostEqual(S.t_ppf(p, 1) / math.tan(math.pi * (p - 0.5)), 1.0, places=7, msg=p)

    def test_infinite_df_is_normal(self):
        self.assertAlmostEqual(S.t_ppf(0.975, math.inf), 1.959963985, places=8)
        self.assertAlmostEqual(S.t_crit(0.9973, math.inf), 3.0, places=2)

    def test_bad_arguments_give_nan(self):
        for p, df in ((0, 5), (1, 5), (-0.1, 5), (1.5, 5), (math.nan, 5), (0.9, 0), (0.9, -2), (0.9, math.nan), ("x", 5),
                      (None, 5), (0.9, None)):
            self.assertTrue(math.isnan(S.t_ppf(p, df)), (p, df))
        for p in (0, 1, 2, -1, math.nan, None):
            self.assertTrue(math.isnan(S.t_crit(p, 5)), p)

    def test_unchanged_in_normal_range(self):
        # same value to 1e-9 as the plain bisection this replaced
        def old(p, df):
            lo, hi = -1e3, 1e3
            for _ in range(200):
                mid = (lo + hi) / 2
                if S.t_cdf(mid, df) < p:
                    lo = mid
                else:
                    hi = mid
                if hi - lo < 1e-12:
                    break
            return (lo + hi) / 2
        for p in (0.8, 0.9, 0.95, 0.975, 0.995, 0.5005):
            for df in (1, 2, 3.7, 10, 50, 1000):
                self.assertEqual(S.t_ppf(p, df), old(p, df), (p, df))


if __name__ == "__main__":
    unittest.main()
