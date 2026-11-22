"""Band fitting: overlapping bands as a sum of Gauss, Lorentz or pseudo-Voigt profiles on a linear baseline.

Used where a carbonyl, amide I or similar region holds bands that overlap too much for a peak list. The fit runs on the
absorbance (transmittance and reflectance are converted first, as for band areas), by the Levenberg-Marquardt method
(Marquardt 1963) with a forward-difference Jacobian and box limits on the parameters, in NumPy only.

Profiles, all normalised to height 1 at the centre c with full width at half maximum w:
  Gauss    exp(-4 ln2 ((x - c)/w)^2)                       area  h w sqrt(pi / (4 ln2))
  Lorentz  1 / (1 + 4 ((x - c)/w)^2)                       area  h w pi / 2
  pseudo-Voigt  eta * Lorentz + (1 - eta) * Gauss          area  eta * A_L + (1 - eta) * A_G   (a numerical mixture,
           not the exact Voigt convolution)
Parameters per band: height h, centre c, width w (and the mixing eta for pseudo-Voigt). Standard uncertainties come from the
covariance s^2 (J^T J)^-1 at the optimum (s^2 = residual sum of squares / degrees of freedom); they describe the scatter of
the data around the model, not the choice of model, and are large for strongly correlated (heavily overlapping) bands.
"""
from __future__ import annotations

import math

import numpy as np

from . import peaks as PK
from .process import to_absorbance

SHAPES = ("gauss", "lorentz", "pvoigt")
_G = math.sqrt(math.pi / (4 * math.log(2)))
MAX_BANDS = 8


class FitError(ValueError):
    pass


def profile(shape: str, x, c: float, w: float, eta: float = 0.5):
    x = np.asarray(x, float)
    z = (x - c) / w
    g = np.exp(-4 * math.log(2) * z * z)
    lo = 1.0 / (1.0 + 4 * z * z)
    if shape == "gauss":
        return g
    if shape == "lorentz":
        return lo
    return eta * lo + (1 - eta) * g


def area_of(shape: str, h: float, w: float, eta: float = 0.5) -> float:
    ag, al = h * w * _G, h * w * math.pi / 2
    return ag if shape == "gauss" else al if shape == "lorentz" else eta * al + (1 - eta) * ag


def _unpack(p, nb, shape, baseline):
    k = 4 if shape == "pvoigt" else 3
    bands = [p[i * k:(i + 1) * k] for i in range(nb)]
    base = p[nb * k:] if baseline == "linear" else []
    return bands, base


def _model(p, x, nb, shape, baseline, xm):
    bands, base = _unpack(p, nb, shape, baseline)
    y = np.zeros_like(x)
    for b in bands:
        y += b[0] * profile(shape, x, b[1], b[2], b[3] if shape == "pvoigt" else 0.5)
    if baseline == "linear":
        y += base[0] + base[1] * (x - xm)
    return y


def _lm(f, p0, lo, hi, y, maxit=200):
    """Levenberg-Marquardt with box limits (parameters are clipped); returns (p, J, ssr, iterations, converged)."""
    p = np.clip(np.asarray(p0, float), lo, hi)

    def jac(p, r0):
        J = np.empty((len(y), len(p)))
        for i in range(len(p)):
            d = 1e-6 * max(abs(p[i]), 1e-3)
            q = p.copy()
            q[i] = p[i] + d if p[i] + d <= hi[i] else p[i] - d
            J[:, i] = (f(q) - f(p)) / (q[i] - p[i])
        return J
    r = y - f(p)
    ssr = float(r @ r)
    lam, conv, it = 1e-3, False, 0
    for it in range(1, maxit + 1):
        J = jac(p, r)
        A, g = J.T @ J, J.T @ r
        improved = False
        for _ in range(30):
            try:
                step = np.linalg.solve(A + lam * np.diag(np.maximum(np.diag(A), 1e-12)), g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            q = np.clip(p + step, lo, hi)
            rq = y - f(q)
            sq = float(rq @ rq)
            if sq < ssr:
                done = abs(ssr - sq) <= 1e-12 * max(ssr, 1e-30) + 1e-30
                p, r, ssr = q, rq, sq
                lam = max(lam / 5, 1e-12)
                improved = True
                if done:
                    conv = True
                break
            lam *= 5
        if conv or not improved:
            conv = conv or not improved                   # no further decrease possible: at the optimum
            break
    return p, jac(p, r), ssr, it, conv


def fit_bands(x, y, yunit: str, lo: float, hi: float, centers=None, shape: str = "gauss", baseline: str = "linear",
              n_auto: int = 3) -> dict:
    """Fit bands in [lo, hi] cm-1. centers: start positions (omitted: the strongest peaks of the range). Returns the
    parameters with standard uncertainties, areas, the fitted curves on the data points and fit statistics."""
    if shape not in SHAPES:
        raise FitError(f"Unbekannte Bandenform „{shape}“")
    if baseline not in ("linear", "none"):
        raise FitError(f"Unbekannte Basis „{baseline}“")
    lo, hi = sorted((float(lo), float(hi)))
    x = np.asarray(x, float)
    ya = to_absorbance(np.asarray(y, float), yunit) if yunit in ("T", "R") else np.asarray(y, float)
    m = (x >= lo) & (x <= hi)
    xs, ys = x[m], ya[m]
    if len(xs) < 12:
        raise FitError("Im Bereich liegen zu wenige Messpunkte für eine Anpassung (mindestens 12)")
    step = float(np.median(np.diff(xs)))
    base0 = np.interp(xs, [xs[0], xs[-1]], [ys[0], ys[-1]]) if baseline == "linear" else np.zeros_like(xs)
    if centers:
        cs = [float(c) for c in centers if lo <= float(c) <= hi]
    else:
        pk = PK.find(xs, ys, "A", {"prominence": 3.0, "distance": 4.0, "snr": 0.0, "max": n_auto})
        cs = sorted((p["x"] for p in sorted(pk, key=lambda p: -p["prom"])[:n_auto]))
    if not cs:
        raise FitError("Keine Bande im Bereich gefunden; Startpositionen angeben")
    if len(cs) > MAX_BANDS:
        raise FitError(f"Höchstens {MAX_BANDS} Banden je Anpassung")
    nb = len(cs)
    k = 4 if shape == "pvoigt" else 3
    xm = float(np.mean(xs))
    gaps = np.diff(sorted(cs))                           # start width from the spacing of the bands: wide starts merge neighbours into one
    w0 = float(np.clip(0.8 * gaps.min(), 4 * step, (hi - lo) / 3)) if len(gaps) else max(4 * step, (hi - lo) / 6)
    p0, plo, phi = [], [], []
    for c in cs:
        h0 = max(float(np.interp(c, xs, ys - base0)), 1e-6)
        p0 += [h0, c, w0] + ([0.5] if shape == "pvoigt" else [])
        plo += [0.0, lo, 1.5 * step] + ([0.0] if shape == "pvoigt" else [])
        phi += [10 * (float(np.ptp(ys)) + 1e-9), hi, hi - lo] + ([1.0] if shape == "pvoigt" else [])
    if baseline == "linear":
        p0 += [float(np.mean(base0)), float(base0[-1] - base0[0]) / max(xs[-1] - xs[0], 1e-9)]
        span = float(np.ptp(ys)) + 1e-9
        plo += [-10 * span - abs(p0[-2]), -10 * span / max(hi - lo, 1e-9)]
        phi += [10 * span + abs(p0[-2]), 10 * span / max(hi - lo, 1e-9)]
    f = lambda p: _model(p, xs, nb, shape, baseline, xm)  # noqa: E731
    p, J, ssr, it, conv = _lm(f, p0, np.array(plo), np.array(phi), ys)
    n, npar = len(xs), len(p)
    dof = max(n - npar, 1)
    s2 = ssr / dof
    try:
        cov = s2 * np.linalg.inv(J.T @ J)
        sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    except np.linalg.LinAlgError:
        cov, sd = None, np.full(npar, np.nan)
    bands, base = _unpack(p, nb, shape, baseline)
    comps = []
    for i, b in enumerate(bands):
        h, c, w = b[0], b[1], b[2]
        eta = b[3] if shape == "pvoigt" else None
        ia = slice(i * k, (i + 1) * k)
        u_area = float("nan")
        if cov is not None:                              # area as a function of (h, w, eta): first-order propagation
            def ar(q):
                return area_of(shape, q[0], q[2], q[3] if shape == "pvoigt" else 0.5)
            q0 = np.array(p[ia], float)
            gr = np.zeros(k)
            for j in range(k):
                d = 1e-6 * max(abs(q0[j]), 1e-3)
                q1 = q0.copy()
                q1[j] += d
                gr[j] = (ar(q1) - ar(q0)) / d
            u_area = float(math.sqrt(max(gr @ cov[ia, ia] @ gr, 0.0)))
        comps.append({"center": float(c), "height": float(h), "fwhm": float(w), "eta": None if eta is None else float(eta),
                      "area": float(area_of(shape, h, w, eta if eta is not None else 0.5)),
                      "u_center": float(sd[i * k + 1]), "u_height": float(sd[i * k]), "u_fwhm": float(sd[i * k + 2]),
                      "u_eta": None if eta is None else float(sd[i * k + 3]), "u_area": u_area,
                      "at_limit": bool(any(abs(p[i * k + j] - plo[i * k + j]) < 1e-9 or abs(p[i * k + j] - phi[i * k + j]) < 1e-9
                                           for j in range(k)))})
    fit = f(p)
    base_curve = (base[0] + base[1] * (xs - xm)) if baseline == "linear" else np.zeros_like(xs)
    curves = [(b[0] * profile(shape, xs, b[1], b[2], b[3] if shape == "pvoigt" else 0.5) + base_curve) for b in bands]
    sst = float(np.sum((ys - np.mean(ys)) ** 2)) or 1.0
    return {"shape": shape, "baseline": baseline, "lo": lo, "hi": hi, "n": int(n), "dof": int(dof), "iterations": int(it),
            "converged": bool(conv), "rmse": float(math.sqrt(ssr / n)), "r2": float(1 - ssr / sst), "basis": PK.AREA_BASIS.get(yunit, yunit),
            "bands": comps, "x": xs, "y": ys, "fit": fit, "components": curves, "baseline_curve": base_curve,
            "baseline_params": [float(b) for b in base]}
