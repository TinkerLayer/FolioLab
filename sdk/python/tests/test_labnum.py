"""labnum: Savitzky-Golay edge rules against independent references, degenerate input, moving mean, NNLS, trapezoid."""
import math
import unittest

import numpy as np

import labnum as N

try:
    from scipy.signal import savgol_filter, savgol_coeffs
except ImportError:                                           # scipy is a test-only dependency
    savgol_filter = savgol_coeffs = None


def noise(n, seed=3):
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 6, n)
    return np.sin(x) + 0.3 * rng.standard_normal(n)


def ref_mirror(y, window, order, deriv=0, dx=1.0):
    """Reference written from the definition: point reflection about the end values, then a direct local polynomial fit
    per point (no convolution coefficients)."""
    y = np.asarray(y, float)
    k = window // 2
    yp = np.concatenate([2 * y[0] - y[k:0:-1], y, 2 * y[-1] - y[-k - 1:-1][::-1]])
    out = np.empty(len(y))
    t = np.arange(-k, k + 1, dtype=float)
    for i in range(len(y)):
        seg = yp[i:i + window]
        p = np.polynomial.polynomial.Polynomial.fit(t, seg, order, domain=[-k, k], window=[-k, k])
        out[i] = p.deriv(deriv)(0.0) if deriv else p(0.0)
    return out / dx ** deriv


def ref_shrink(y, window, order):
    n, h = len(y), window // 2
    out = np.empty(n)
    for i in range(n):
        lo, hi = max(0, i - h), min(n, i + h + 1)
        t = np.arange(lo, hi) - i
        out[i] = np.polyval(np.polyfit(t, y[lo:hi], min(order, len(t) - 1)), 0.0)
    return out


class SavgolTest(unittest.TestCase):
    def test_mirror_matches_definition_value_and_derivative(self):
        y = noise(60)
        for w, p, d in ((7, 2, 0), (9, 3, 0), (11, 2, 1), (9, 3, 2)):
            got = N.savgol(y, w, p, d, dx=0.5)
            np.testing.assert_allclose(got, ref_mirror(y, w, p, d, dx=0.5), atol=1e-9, err_msg=f"{w},{p},{d}")

    @unittest.skipIf(savgol_filter is None, "scipy not installed")
    def test_interp_equals_scipy_interp(self):
        y = noise(80)
        for w, p in ((7, 2), (11, 3), (5, 2)):
            np.testing.assert_allclose(N.savgol(y, w, p, edge="interp"), savgol_filter(y, w, p, mode="interp"), atol=1e-10)
        for w, p, d in ((9, 3, 1), (9, 3, 2)):
            np.testing.assert_allclose(N.savgol(y, w, p, d, 0.1, edge="interp"),
                                       savgol_filter(y, w, p, deriv=d, delta=0.1, mode="interp"), atol=1e-8)

    @unittest.skipIf(savgol_filter is None, "scipy not installed")
    def test_interior_is_the_same_for_all_edge_rules(self):
        y = noise(70)
        a, b, c = (N.savgol(y, 9, 3, edge=e) for e in ("mirror", "interp", "shrink"))
        np.testing.assert_allclose(a[4:-4], b[4:-4], atol=1e-12)
        np.testing.assert_allclose(a[4:-4], c[4:-4], atol=1e-12)
        np.testing.assert_allclose(a[4:-4], savgol_filter(y, 9, 3)[4:-4], atol=1e-10)

    def test_edges_really_differ(self):
        y = noise(70)
        a, b = N.savgol(y, 9, 3, edge="mirror"), N.savgol(y, 9, 3, edge="interp")
        self.assertGreater(np.max(np.abs(a[:4] - b[:4])), 1e-3)           # the rules are not interchangeable

    def test_shrink_matches_definition(self):
        y = noise(40)
        np.testing.assert_allclose(N.savgol(y, 9, 2, edge="shrink"), ref_shrink(y, 9, 2), atol=1e-9)
        np.testing.assert_array_equal(N.savgol(y[:5], 9, 2, edge="shrink"), y[:5])    # shorter than the window
        with self.assertRaises(ValueError):
            N.savgol(y, 9, 2, 1, edge="shrink")

    def test_polynomials_are_reproduced_exactly(self):
        x = np.arange(30, dtype=float)
        y = 2 + 0.5 * x - 0.01 * x ** 2
        for e in ("mirror", "interp", "shrink"):
            got = N.savgol(y, 7, 2, edge=e)
            if e == "mirror":
                np.testing.assert_allclose(got[3:-3], y[3:-3], atol=1e-9)      # point reflection bends a curved end
            else:
                np.testing.assert_allclose(got, y, atol=1e-9, err_msg=e)
        np.testing.assert_allclose(N.savgol(y, 7, 2, 1, 1.0, edge="interp"), 0.5 - 0.02 * x, atol=1e-9)

    def test_degenerate_lengths(self):
        for e in ("mirror", "interp"):
            for n in (0, 1, 2):
                y = np.arange(n, dtype=float) * 3
                r = N.savgol(y, 7, 2, edge=e)
                self.assertEqual(r.shape, (n,), (e, n))
                np.testing.assert_array_equal(r, y)
            self.assertEqual(N.savgol(np.array([5.0]), 5, 2, 1, edge=e).tolist(), [0.0])
            np.testing.assert_allclose(N.savgol(np.array([1.0, 3.0]), 5, 2, 1, 2.0, edge=e), [1.0, 1.0])
            self.assertEqual(N.savgol(np.array([1.0, 2.0, 4.0]), 9, 2, edge=e).shape, (3,))   # window cut to 3

    def test_window_and_order_are_made_valid(self):
        y = noise(30)
        np.testing.assert_allclose(N.savgol(y, 6, 2), N.savgol(y, 7, 2))           # even window -> next odd
        np.testing.assert_allclose(N.savgol(y, 5, 9), N.savgol(y, 5, 4))           # order limited to window - 1
        with self.assertRaises(ValueError):
            N.savgol(y, 5, 2, edge="bogus")

    @unittest.skipIf(savgol_coeffs is None, "scipy not installed")
    def test_coefficients(self):
        for w, p, d in ((5, 2, 0), (7, 3, 1), (9, 3, 2)):
            np.testing.assert_allclose(N.sg_coeffs(w, p, d), savgol_coeffs(w, p, deriv=d, use="conv"), atol=1e-12)


class MovingMeanTest(unittest.TestCase):
    def test_values(self):
        y = np.array([1.0, 2, 3, 4, 5])
        np.testing.assert_allclose(N.moving_mean(y, 3), [4 / 3, 2, 3, 4, 14 / 3])      # ends repeat 1 and 5
        np.testing.assert_allclose(N.moving_mean(y, 1), y)
        np.testing.assert_allclose(N.moving_mean(y, 4), N.moving_mean(y, 5))
        self.assertEqual(len(N.moving_mean([], 3)), 0)


class NnlsTest(unittest.TestCase):
    def test_exact_mixture(self):
        rng = np.random.default_rng(1)
        A = rng.random((50, 4))
        w_true = np.array([0.0, 2.0, 0.0, 0.5])
        y = A @ w_true
        w, gain = N.nnls_small(A.T @ A, A.T @ y)
        np.testing.assert_allclose(w, w_true, atol=1e-9)
        self.assertAlmostEqual(gain, float(y @ y), places=8)

    def test_nothing_positive(self):
        w, gain = N.nnls_small(np.eye(3), np.array([-1.0, -2.0, -3.0]))
        self.assertEqual((w.tolist(), gain), ([0.0, 0.0, 0.0], 0.0))


class TrapezoidTest(unittest.TestCase):
    def test_values(self):
        x = np.linspace(0, 2, 201)
        self.assertAlmostEqual(N.trapezoid(x ** 2, x), 8 / 3, places=3)
        self.assertAlmostEqual(N.trapezoid([1, 1, 1, 1]), 3.0)
        self.assertAlmostEqual(N.trapezoid([0, 2], [0, 4]), 4.0)
        self.assertIsInstance(N.trapezoid([1.0, 2.0]), float)


if __name__ == "__main__":
    unittest.main()
