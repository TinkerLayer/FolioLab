"""Numerics that several modules carried as copies: Savitzky-Golay smoothing, moving mean, small non-negative least
squares, trapezoid integration.

The copies in FTIR, TGA, Datenaufbereitung and the XRD tools of Werkstoffe agree in the interior of a series and differ
only at its first and last points. The edge rule is therefore an explicit argument and every module keeps its own:

    edge="mirror"   point reflection about the end value (FTIR, TGA): y[-i] = 2 y[0] - y[i]; any derivative
    edge="interp"   polynomial fitted to the first / last window, evaluated there (Datenaufbereitung; scipy "interp")
    edge="shrink"   shorter, centred windows at the edges (XRD smoothing)

Interior points are identical for all three. Do not change the edge rule of a module without saying so in its report text:
the first and last points of a smoothed curve change.

References: Savitzky, A.; Golay, M. J. E.: Smoothing and Differentiation of Data by Simplified Least Squares
Procedures, Anal. Chem. 36 (1964) 1627-1639, doi:10.1021/ac60214a047 (sources.REFS["savitzky1964"]).
"""
from __future__ import annotations

import math
from itertools import combinations

import numpy as np

__all__ = ["sg_coeffs", "savgol", "moving_mean", "nnls_small", "trapezoid", "EDGES"]

EDGES = ("mirror", "interp", "shrink")


def sg_coeffs(window: int, order: int, deriv: int = 0) -> np.ndarray:
    """Savitzky-Golay convolution coefficients (for `np.convolve(y, c, "valid")`) for an odd `window` (at least 3), the
    polynomial `order` (limited to window - 1) and the derivative order `deriv`; derivatives are per sample, divide by
    dx ** deriv."""
    window = max(3, int(window) | 1)
    order = min(int(order), window - 1)
    k = window // 2
    A = np.vander(np.arange(-k, k + 1, dtype=float), order + 1, increasing=True)
    c = np.linalg.pinv(A)[deriv] * math.factorial(deriv)
    return c[::-1]


def savgol(y, window: int, order: int, deriv: int = 0, dx: float = 1.0, *, edge: str = "mirror") -> np.ndarray:
    """Savitzky-Golay smoothing (deriv=0) or derivative of `y` with a window of `window` points (made odd, at least 3,
    cut to the length of `y`) and polynomial `order`. dx is the sample spacing for derivatives.

    edge: see the module text; "mirror" is the default (FTIR, TGA), "interp" and "shrink" reproduce Datenaufbereitung
    and the XRD smoothing. "shrink" supports deriv=0 only.

    Degenerate input never gives wrong numbers: fewer than 3 points (after cutting the window) return the input
    (deriv=0) or `np.gradient` (deriv=1; zeros for 1 point); the length of the result is always len(y)."""
    if edge not in EDGES:
        raise ValueError(f"edge must be one of {EDGES}")
    y = np.asarray(y, dtype=float)
    n = len(y)
    deriv = int(deriv)
    if deriv < 0:
        raise ValueError("deriv must be 0 or more")
    if edge == "shrink":
        if deriv:
            raise ValueError("edge='shrink' supports deriv=0 only")
        return _savgol_shrink(y, window, order)
    window = max(3, int(window) | 1)
    if window > n:
        window = n if n % 2 else n - 1
    if window < 3 or n < 3:
        if deriv == 0:
            return y.copy()
        if deriv == 1 and n >= 2:
            return np.gradient(y) / dx
        return np.zeros(n)
    order = min(int(order), window - 1)
    k = window // 2
    c = sg_coeffs(window, order, deriv)
    if edge == "mirror":
        yp = np.concatenate([2 * y[0] - y[k:0:-1], y, 2 * y[-1] - y[-2:-k - 2:-1]])
        out = np.convolve(yp, c, mode="valid")
    else:                                                    # "interp"
        out = np.empty(n)
        out[k:n - k] = np.convolve(y, c, mode="valid")
        xs = np.arange(window, dtype=float)
        for sl, src, at in ((slice(0, k), y[:window], xs[:k]), (slice(n - k, n), y[n - window:], xs[window - k:])):
            poly = np.polyfit(xs, src, order)
            if deriv:
                poly = np.polyder(poly, deriv)
            out[sl] = np.polyval(poly, at)
    return out / (dx ** deriv) if deriv else out


def _savgol_shrink(y: np.ndarray, window: int, order: int) -> np.ndarray:
    n = len(y)
    window = int(window) | 1
    if window < order + 2 or n < window:
        return y.copy()
    h = window // 2
    k = np.arange(-h, h + 1)
    A = np.vander(k, order + 1, increasing=True)
    coef = np.linalg.pinv(A)[0]
    out = np.convolve(y, coef[::-1], mode="same")
    for i in list(range(h)) + list(range(n - h, n)):
        lo, hi = max(0, i - h), min(n, i + h + 1)
        kk = np.arange(lo, hi) - i
        Ai = np.vander(kk, min(order + 1, len(kk)), increasing=True)
        out[i] = (np.linalg.pinv(Ai)[0] @ y[lo:hi])
    return out


def moving_mean(y, window: int) -> np.ndarray:
    """Moving mean over `window` points (made odd); the ends are extended with the end values. Same length as `y`."""
    y = np.asarray(y, dtype=float)
    if len(y) == 0:
        return y.copy()
    window = max(1, int(window) | 1)
    k = window // 2
    yp = np.concatenate([np.full(k, y[0]), y, np.full(k, y[-1])])
    return np.convolve(yp, np.ones(window) / window, mode="valid")


def nnls_small(G: np.ndarray, b: np.ndarray):
    """Non-negative least squares for a few unknowns by trying every subset: maximises `2 w.b - w.G.w` over `w >= 0`
    (G is the Gram matrix, b the correlation vector). Returns `(weights, gain)`; exact, but exponential in len(b), use
    it for at most about 10 unknowns (library mixture search)."""
    k = len(b)
    best_w, best_gain = np.zeros(k), 0.0
    for r in range(1, k + 1):
        for S in combinations(range(k), r):
            S = list(S)
            try:
                w = np.linalg.solve(G[np.ix_(S, S)], b[S])
            except np.linalg.LinAlgError:
                continue
            if np.any(w <= 0):
                continue
            gain = float(2 * w @ b[S] - w @ G[np.ix_(S, S)] @ w)
            if gain > best_gain:
                best_gain, best_w = gain, np.zeros(k)
                best_w[S] = w
    return best_w, best_gain


_TRAPZ = getattr(np, "trapezoid", None) or getattr(np, "trapz")


def trapezoid(y, x=None) -> float:
    """Trapezoid integral of `y` over `x` (or unit spacing). Works on NumPy 1 (`trapz`) and 2 (`trapezoid`)."""
    return float(_TRAPZ(np.asarray(y, dtype=float), None if x is None else np.asarray(x, dtype=float)))
