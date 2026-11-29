"""Curve fits without scipy.

Linear and polynomial models are solved exactly (weighted least squares on a centred, scaled variable, with the result
carried back to the raw coefficients). All other models use Levenberg-Marquardt with Marquardt scaling, parameter bounds and
fixed parameters. Uncertainties come from the covariance at the optimum; bands use the t quantile of the fit's degrees of
freedom.

Conventions:
- `sigma="absolute"` with known uncertainties: cov = (J'WJ)^-1. Otherwise the covariance is scaled with the reduced
  chi-square (unweighted: the residual variance).
- R^2 is weighted when the fit is. RMSE = sqrt(SSE/n); `s` = sqrt(SSE/dof) is the residual standard error.
- AIC: chi^2 + 2k with known uncertainties, otherwise n ln(SSE/n) + 2(k+1).
"""
from __future__ import annotations

import math

import numpy as np
from labcalc import stats as S

from . import formula as FX
from .messages import DiagError, FormulaError, Notes

R_GAS = 8.314462618
_LN2 = math.log(2.0)


# ------------------------------------------------------------------------------ models
class Model:
    def __init__(self, name, params, fn, guess, eq, tex, symbols=None, bounds=None):
        self.name, self.params, self.fn, self.guess, self.eq, self.tex = name, list(params), fn, guess, eq, tex
        self.symbols = symbols or {}
        self.bounds = bounds or {}
        self.degree = None                 # polynomial degree of a model that is solved exactly


def _trend_starts(x, y):
    """Peak-shaped starts: baseline, height, position and half width from the data."""
    order = np.argsort(x)
    xs, ys = x[order], y[order]
    base = float(np.percentile(ys, 10))
    i = int(np.argmax(np.abs(ys - base)))
    height = float(ys[i] - base) or 1.0
    above = np.abs(ys - base) >= abs(height) / 2
    span = float(xs[-1] - xs[0]) or 1.0
    hw = float(xs[above].max() - xs[above].min()) / 2 if above.sum() > 1 else span / 10
    hw = max(hw, span / max(10 * xs.size, 1), 1e-12 * max(abs(xs[0]), abs(xs[-1]), 1.0))
    return base, height, float(xs[i]), hw


def _g_gauss(x, y):
    y0, a, xc, hw = _trend_starts(x, y)
    return [[a, xc, hw / math.sqrt(2 * _LN2), y0]]


def _g_lorentz(x, y):
    y0, a, xc, hw = _trend_starts(x, y)
    return [[a, xc, hw, y0]]


def _g_pvoigt(x, y):
    y0, a, xc, hw = _trend_starts(x, y)
    return [[a, xc, hw, 0.5, y0], [a, xc, hw, 0.1, y0], [a, xc, hw, 0.9, y0]]


def _f_gauss(x, a, xc, w, y0):
    w = w if w != 0 else 1e-300
    return y0 + a * np.exp(-0.5 * ((x - xc) / w) ** 2)


def _f_lorentz(x, a, xc, w, y0):
    w = w if w != 0 else 1e-300
    return y0 + a / (1.0 + ((x - xc) / w) ** 2)


def _f_pvoigt(x, a, xc, w, eta, y0):
    w = w if w != 0 else 1e-300
    t = ((x - xc) / w) ** 2
    return y0 + a * (eta / (1.0 + t) + (1.0 - eta) * np.exp(-_LN2 * t))


def _line(x, y):
    """Slope and intercept of a straight line; (0, mean) when x does not vary."""
    d = x - x.mean()
    q = float((d * d).sum())
    if q == 0:
        return 0.0, float(y.mean())
    b = float((d * (y - y.mean())).sum()) / q
    return b, float(y.mean()) - b * float(x.mean())


def _g_exp(x, y):
    span = float(np.ptp(y)) or abs(float(y[0])) or 1.0
    out = []
    for c in (0.0, float(y.min()) - 0.05 * span, float(y.max()) + 0.05 * span):
        d = y - c
        sign = 1.0 if (d > 0).sum() >= (d < 0).sum() else -1.0
        ok = sign * d > 0
        if ok.sum() < 2:
            continue
        k, ln_a = _line(x[ok], np.log(sign * d[ok]))
        out.append([sign * math.exp(min(ln_a, 600.0)), k, c])
    return out or [[span, 0.0, float(y.mean())]]


def _g_power(x, y):
    ok = (x > 0) & (y > 0)
    if ok.sum() >= 2:
        n, ln_a = _line(np.log(x[ok]), np.log(y[ok]))
        return [[math.exp(min(ln_a, 600.0)), n]]
    return [[float(np.mean(y)) or 1.0, 1.0]]


def _g_log(x, y):
    ok = x > 0
    if ok.sum() >= 2:
        b, a = _line(np.log(x[ok]), y[ok])
        return [[a, b]]
    return [[float(np.mean(y)), 1.0]]


def _g_logistic(x, y):
    order = np.argsort(x)
    xs, ys = x[order], y[order]
    low, high = float(ys.min()), float(ys.max())
    span = (high - low) or 1.0
    n = max(1, xs.size // 5)
    rising = ys[-n:].mean() >= ys[:n].mean()
    mid = 0.5 * (low + high)
    i = int(np.argmin(np.abs(ys - mid)))
    width = float(xs[-1] - xs[0]) or 1.0
    in_step = (ys > low + 0.2 * span) & (ys < high - 0.2 * span)
    if in_step.sum() > 1:
        width = max(float(xs[in_step].max() - xs[in_step].min()), width / max(xs.size, 1))
    k = 2.0 * math.log(4.0) / width
    return [[low, span, k if rising else -k, float(xs[i])]]


def _g_arrhenius(x, y):
    ok = (x > 0) & (y > 0)
    if ok.sum() >= 2:
        m, ln_a = _line(1.0 / x[ok], np.log(y[ok]))
        return [[math.exp(min(ln_a, 600.0)), -m * R_GAS]]
    return [[float(np.max(y)) or 1.0, 1000.0]]


def _g_michaelis(x, y):
    vmax = float(np.max(y)) * 1.2 or 1.0
    i = int(np.argmin(np.abs(y - vmax / 2)))
    km = float(x[i]) if x[i] > 0 else (float(np.max(x)) / 2 or 1.0)
    return [[vmax, km]]


def _safe_exp(v):
    return np.exp(np.clip(v, -700.0, 700.0))


def _poly_model(degree: int) -> Model:
    names = [f"c{i}" for i in range(degree + 1)]

    def fn(x, *p):
        out = np.zeros_like(x, dtype=float)
        for c in reversed(p):
            out = out * x + c
        return out

    def guess(x, y):
        return [list(np.polyfit(x - 0.0, y, min(degree, max(1, x.size - 1)))[::-1]) + [0.0] * max(0, degree - x.size + 1)]

    terms = " + ".join(("c0" if i == 0 else f"c{i}·x" if i == 1 else f"c{i}·x^{i}") for i in range(degree + 1))
    tex = " + ".join((r"c_{0}" if i == 0 else rf"c_{{{i}}}\,x" if i == 1 else rf"c_{{{i}}}\,x^{{{i}}}") for i in range(degree + 1))
    m = Model("poly", names, fn, guess, f"y = {terms}", f"y = {tex}", {n: f"c_{{{n[1:]}}}" for n in names})
    m.degree = degree
    return m


def _linear_model() -> Model:
    def fn(x, a, b):
        return a + b * x

    def guess(x, y):
        b, a = _line(x, y)
        return [[a, b]]
    m = Model("linear", ["a", "b"], fn, guess, "y = a + b·x", r"y = a + b\,x", {"a": "a", "b": "b"})
    m.degree = 1
    return m


def _custom_model(spec: dict, notes: Notes) -> Model:
    src = (spec.get("formula") or "").strip()
    if not src:
        raise DiagError("Eigenes Modell: es fehlt die Formel.", "Own model: the formula is missing.")
    used = FX.names_in(src)
    if "x" not in used:
        raise DiagError("Eigenes Modell: die Formel muss x enthalten.", "Own model: the formula must contain x.")
    names = [p for p in spec.get("params") or [] if p in used] or sorted(used - {"x"})
    extra = sorted(used - {"x"} - set(names))
    if extra:
        names += extra
    if not names:
        raise DiagError("Eigenes Modell: keine Parameter gefunden.", "Own model: no parameters found.")
    if len(names) > 16:
        raise DiagError("Eigenes Modell: höchstens 16 Parameter.", "Own model: at most 16 parameters.")

    def fn(x, *p):
        vals = {"x": x}
        vals.update(zip(names, p))
        return FX.evaluate(src, vals, x.size)

    def guess(x, y):
        return [[1.0] * len(names)]
    if not spec.get("start"):
        notes.add("Eigenes Modell ohne Startwerte: alle Parameter starten bei 1.",
                  "Own model without start values: all parameters start at 1.", spec.get("id", ""))
    return Model("custom", names, fn, guess, f"y = {src}", "y = " + src.replace("*", r"\,"), {n: n for n in names})


def make_model(spec: dict, notes: Notes | None = None) -> Model:
    notes = notes if notes is not None else Notes()
    kind = spec.get("model")
    if kind == "linear":
        return _linear_model()
    if kind == "poly":
        return _poly_model(int(spec.get("degree") or 2))
    if kind == "exp":
        return Model("exp", ["A", "k", "c"], lambda x, a, k, c: a * _safe_exp(k * x) + c, _g_exp, "y = A·exp(k·x) + c",
                     r"y = A\,\mathrm{e}^{k x} + c", {"A": "A", "k": "k", "c": "c"})
    if kind == "power":
        def fn(x, a, n):
            with np.errstate(all="ignore"):
                return a * np.power(np.where(x > 0, x, np.nan), n)
        return Model("power", ["A", "n"], fn, _g_power, "y = A·x^n", r"y = A\,x^{n}", {"A": "A", "n": "n"})
    if kind == "log":
        def fn(x, a, b):
            with np.errstate(all="ignore"):
                return a + b * np.log(np.where(x > 0, x, np.nan))
        return Model("log", ["a", "b"], fn, _g_log, "y = a + b·ln(x)", r"y = a + b\,\ln x", {"a": "a", "b": "b"})
    if kind == "gauss":
        return Model("gauss", ["A", "xc", "w", "y0"], _f_gauss, _g_gauss, "y = y0 + A·exp(−(x−xc)²/(2·w²))",
                     r"y = y_0 + A\,\exp\!\left(-\frac{(x-x_c)^2}{2w^2}\right)",
                     {"A": "A", "xc": "x_c", "w": "w", "y0": "y_0"})
    if kind == "lorentz":
        return Model("lorentz", ["A", "xc", "w", "y0"], _f_lorentz, _g_lorentz, "y = y0 + A/(1 + ((x−xc)/w)²)",
                     r"y = y_0 + \frac{A}{1 + \left((x-x_c)/w\right)^2}", {"A": "A", "xc": "x_c", "w": "w", "y0": "y_0"})
    if kind == "pvoigt":
        return Model("pvoigt", ["A", "xc", "w", "eta", "y0"], _f_pvoigt, _g_pvoigt,
                     "y = y0 + A·(η·L + (1−η)·G), w = half width at half maximum",
                     r"y = y_0 + A\left[\eta L + (1-\eta) G\right]",
                     {"A": "A", "xc": "x_c", "w": "w", "eta": r"\eta", "y0": "y_0"}, {"eta": (0.0, 1.0)})
    if kind == "logistic":
        return Model("logistic", ["y0", "A", "k", "x0"], lambda x, y0, a, k, x0: y0 + a / (1.0 + _safe_exp(-k * (x - x0))),
                     _g_logistic, "y = y0 + A/(1 + exp(−k·(x−x0)))", r"y = y_0 + \frac{A}{1 + \mathrm{e}^{-k(x-x_0)}}",
                     {"y0": "y_0", "A": "A", "k": "k", "x0": "x_0"})
    if kind == "arrhenius":
        def fn(x, a, ea):
            with np.errstate(all="ignore"):
                return a * _safe_exp(-ea / (R_GAS * np.where(x > 0, x, np.nan)))
        return Model("arrhenius", ["A", "Ea"], fn, _g_arrhenius, "y = A·exp(−Ea/(R·T)), T = x in K, Ea in J/mol",
                     r"y = A\,\exp\!\left(-\frac{E_a}{R T}\right)", {"A": "A", "Ea": "E_a"})
    if kind == "michaelis":
        def fn(x, v, km):
            with np.errstate(all="ignore"):
                return v * x / (km + x)
        return Model("michaelis", ["Vmax", "Km"], fn, _g_michaelis, "y = Vmax·x/(Km + x)", r"y = \frac{V_{\max}\,x}{K_m + x}",
                     {"Vmax": r"V_{\max}", "Km": "K_m"})
    if kind == "custom":
        return _custom_model(spec, notes)
    raise DiagError(f"Unbekanntes Modell: {kind}", f"Unknown model: {kind}")


# ------------------------------------------------------------------------------ solver
def _jacobian(fn, x, p, free, base):
    J = np.zeros((x.size, free.size))
    for col, i in enumerate(free):
        h = 1e-6 * max(abs(p[i]), 1e-8)
        up, dn = p.copy(), p.copy()
        up[i] += h
        dn[i] -= h
        J[:, col] = (fn(x, *up) - fn(x, *dn)) / (2 * h)
    return J


def _levenberg(fn, x, y, sw, p0, free, lo, hi, maxit=400):
    """Levenberg-Marquardt on the free parameters, projected onto the bounds. Returns (p, iterations, converged)."""
    p = np.clip(p0, lo, hi)

    def residual(q):
        with np.errstate(all="ignore"):
            r = (y - fn(x, *q)) * sw
        return r

    r = residual(p)
    if not np.isfinite(r).all():
        return p, 0, False, float("inf")
    cost = float(r @ r)
    lam = 1e-3
    for it in range(1, maxit + 1):
        with np.errstate(all="ignore"):
            J = _jacobian(fn, x, p, free, None) * sw[:, None]
        if not np.isfinite(J).all():
            return p, it, False, cost
        g = J.T @ r
        active = ((p[free] <= lo[free]) & (g < 0)) | ((p[free] >= hi[free]) & (g > 0))
        keep = np.nonzero(~active)[0]
        if keep.size == 0:
            return p, it, True, cost
        Jk = J[:, keep]
        d = np.sqrt((Jk * Jk).sum(axis=0))
        d = np.where(d > 0, d, 1.0)
        improved = False
        for _ in range(40):
            A = np.vstack([Jk, np.diag(math.sqrt(lam) * d)])
            b = np.concatenate([r, np.zeros(keep.size)])
            try:
                step = np.linalg.lstsq(A, b, rcond=None)[0]
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            q = p.copy()
            q[free[keep]] = np.clip(p[free[keep]] + step, lo[free[keep]], hi[free[keep]])
            rq = residual(q)
            cq = float(rq @ rq) if np.isfinite(rq).all() else float("inf")
            if cq < cost:
                moved = np.abs(q - p) <= 1e-10 * (np.abs(p) + 1e-12)
                small = (cost - cq) <= 1e-13 * max(cost, 1e-300)
                p, r, cost = q, rq, cq
                lam = max(lam / 5, 1e-12)
                improved = True
                if small and moved.all():
                    return p, it, True, cost
                break
            lam *= 4
            if lam > 1e16:
                return p, it, True, cost
        if not improved:
            return p, it, True, cost
    return p, maxit, False, cost


def _covariance(J):
    """(J'J)^-1 by SVD of the column-scaled matrix, and whether it is well defined."""
    d = np.sqrt((J * J).sum(axis=0))
    if (d == 0).any():
        return np.full((J.shape[1], J.shape[1]), np.nan), False
    U, s, Vh = np.linalg.svd(J / d, full_matrices=False)
    if s[-1] <= 1e-11 * s[0]:
        return np.full((J.shape[1], J.shape[1]), np.nan), False
    C = (Vh.T / (s * s)) @ Vh
    return C / np.outer(d, d), True


# ------------------------------------------------------------------------------ the result
class FitResult:
    def __init__(self, spec, model, p, free, cov, stats, x, y, sigma, rows, notes_list, converged, iters, lin=None):
        self.spec, self.model, self.p, self.free, self.cov, self.stats = spec, model, p, free, cov, stats
        self.x, self.y, self.sigma, self.rows = x, y, sigma, rows
        self.notes, self.converged, self.iterations = notes_list, converged, iters
        self._lin = lin

    @property
    def id(self):
        return self.spec["id"]

    def value(self, name):
        return float(self.p[self.model.params.index(name)])

    def u(self, name):
        i = self.model.params.index(name)
        hit = np.nonzero(self.free == i)[0]
        if hit.size == 0 or self.cov is None:
            return None
        v = self.cov[hit[0], hit[0]]
        return float(math.sqrt(v)) if v == v and v >= 0 else None

    def predict(self, xs) -> np.ndarray:
        with np.errstate(all="ignore"):
            return self.model.fn(np.asarray(xs, float), *self.p)

    def residuals(self) -> np.ndarray:
        return self.y - self.predict(self.x)

    def _var_mean(self, xs):
        xs = np.asarray(xs, float)
        if self._lin is not None:
            c, s, C = self._lin
            t = (xs - c) / s
            V = np.vander(t, C.shape[0], increasing=True)
            return ((V @ C) * V).sum(axis=1)
        if self.free.size == 0 or self.cov is None or not np.isfinite(self.cov).all():
            return np.full(xs.shape, np.nan)
        with np.errstate(all="ignore"):
            J = _jacobian(self.model.fn, xs, self.p, self.free, None)
        return ((J @ self.cov) * J).sum(axis=1)

    def _var_point(self, xs):
        st = self.stats
        if self.sigma is None:
            return np.full(np.shape(xs), st["s"] ** 2 if st["s"] is not None else np.nan)
        order = np.argsort(self.x)
        sig = np.interp(xs, self.x[order], self.sigma[order])
        factor = 1.0 if self.spec.get("sigma") == "absolute" else (st["chi2_red"] or 0.0)
        return sig * sig * factor

    def bands(self, xs, level: float | None = None) -> dict:
        """{"y", "conf": (lo, hi), "pred": (lo, hi)} on `xs`. Without degrees of freedom the bands are None."""
        level = level if level is not None else self.spec.get("band", {}).get("level", 0.95)
        xs = np.asarray(xs, float)
        y = self.predict(xs)
        out = {"y": y, "conf": None, "pred": None, "t": None}
        dof = self.stats["dof"]
        if dof < 1:
            return out
        t = S.t_ppf(0.5 + level / 2, dof)
        vm = self._var_mean(xs)
        if not np.isfinite(vm).any():
            return out
        hw = t * np.sqrt(np.maximum(vm, 0.0))
        out["t"] = t
        out["conf"] = (y - hw, y + hw)
        hp = t * np.sqrt(np.maximum(vm, 0.0) + self._var_point(xs))
        out["pred"] = (y - hp, y + hp)
        return out

    def to_dict(self) -> dict:
        names = self.model.params
        cov = None
        if self.cov is not None and np.isfinite(self.cov).all():
            cov = {"params": [names[i] for i in self.free], "matrix": [[float(v) for v in row] for row in self.cov]}
        fixed = self.spec.get("fixed") or {}
        pars = []
        for i, n in enumerate(names):
            bound = bool(i not in self.free.tolist() and n not in fixed)
            pars.append({"name": n, "symbol": self.model.symbols.get(n, n), "value": _jsonable(self.p[i]), "u": _jsonable(self.u(n)),
                         "fixed": n in fixed, "at_bound": bound})
        return {"id": self.id, "layer": self.spec.get("layer", ""), "model": self.model.name, "equation": self.model.eq,
                "tex": self.model.tex, "params": pars, "stats": {k: _jsonable(v) for k, v in self.stats.items() if not k.startswith("_")},
                "cov": cov, "converged": bool(self.converged), "iterations": int(self.iterations),
                "level": self.spec.get("band", {}).get("level", 0.95), "warnings": list(self.notes)}


def _jsonable(v):
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, (int, np.integer)):
        return int(v)
    x = float(v)
    return x if math.isfinite(x) else None


def _statistics(y, f, weights, known: bool, k: int) -> dict:
    n = y.size
    dof = n - k
    r = y - f
    sse = float(r @ r)
    if weights is not None:
        wsum = float(weights.sum())
        wbar = float((weights * y).sum()) / wsum
        chi2_all = float((weights * r * r).sum())
        tot = float((weights * (y - wbar) ** 2).sum())
    else:
        chi2_all = sse
        tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - chi2_all / tot if tot > 0 else None
    adj = 1.0 - (1.0 - r2) * (n - 1) / dof if r2 is not None and dof > 0 else None
    chi2 = chi2_all if weights is not None else None
    chi2_red = chi2 / dof if chi2 is not None and dof > 0 else None
    if known and chi2 is not None:
        aic = chi2 + 2 * k
    elif sse > 0:
        aic = n * math.log(sse / n) + 2 * (k + 1)
    else:
        aic = None
    return {"n": n, "k": k, "dof": dof, "sse": sse, "r2": r2, "r2_adj": adj, "rmse": math.sqrt(sse / n) if n else None,
            "s": math.sqrt(sse / dof) if dof > 0 else None, "chi2": chi2, "chi2_red": chi2_red, "aic": aic,
            "weighted": weights is not None, "_ss": chi2_all, "_tot": tot}      # the two sums of R², for its equation


def _solve_poly(degree, x, y, sw):
    """Exact weighted polynomial fit: (raw coefficients, covariance of the raw ones (J'WJ)^-1, (c, s, scaled covariance))."""
    c = float(x.mean())
    s = float(np.max(np.abs(x - c))) or 1.0
    t = (x - c) / s
    V = np.vander(t, degree + 1, increasing=True)
    A = V * sw[:, None]
    Q, R = np.linalg.qr(A)
    if np.min(np.abs(np.diag(R))) <= 1e-12 * np.max(np.abs(np.diag(R))):
        raise DiagError("Polynomgrad zu hoch für diese x-Werte.", "Polynomial degree too high for these x values.")
    b = np.linalg.solve(R, Q.T @ (y * sw))
    Rinv = np.linalg.inv(R)
    Cs = Rinv @ Rinv.T
    T = np.zeros((degree + 1, degree + 1))
    for j in range(degree + 1):
        for k in range(j + 1):
            T[k, j] = math.comb(j, k) * (-c) ** (j - k) / s ** j
    return T @ b, T @ Cs @ T.T, (c, s, Cs)


# ------------------------------------------------------------------------------ data of a fit
def fit_data(f, spec: dict, notes: Notes):
    """(x, y, sigma or None, rows) of the points that enter the fit."""
    y = f.get("y")
    if y is None:
        raise DiagError(f"Fit {spec['id']}: die Ebene hat keine y-Werte.", f"Fit {spec['id']}: the layer has no y values.")
    x = f.get("x")
    x = np.arange(1, f.n + 1, dtype=float) if x is None else np.asarray(x, float)
    y = np.asarray(y, float)
    rows = f.get("row")
    rows = np.arange(f.n, dtype=float) if rows is None else rows
    m = np.isfinite(x) & np.isfinite(y)
    lo, hi = (spec.get("range") or [None, None])[:2]
    if lo is not None:
        m &= x >= lo
    if hi is not None:
        m &= x <= hi
    if spec.get("omit"):
        m &= ~np.isin(rows.astype(int), np.asarray(spec["omit"], dtype=int))
    sigma = None
    mode = spec.get("weight", "auto")
    if mode == "auto" and "yerr_lo" in f.c:
        sigma = 0.5 * (np.asarray(f["yerr_lo"], float) + np.asarray(f["yerr_hi"], float))
    elif mode == "y":
        sigma = np.sqrt(np.abs(y))
    if sigma is not None:
        good = np.isfinite(sigma) & (sigma > 0)
        lost = int((m & ~good).sum())
        if lost:
            notes.add(f"Fit {spec['id']}: {lost} Punkte ohne gültige Unsicherheit ausgelassen.",
                      f"Fit {spec['id']}: {lost} points without a valid uncertainty left out.", spec["id"])
        m &= good
        sigma = sigma[m]
    return x[m], y[m], sigma, rows[m].astype(int)


# ------------------------------------------------------------------------------ the fit
def fit(spec: dict, f, notes: Notes | None = None) -> FitResult:
    """Fit `spec` to the rows of the layer's Frame `f`."""
    notes = notes if notes is not None else Notes()
    model = make_model(spec, notes)
    x, y, sigma, rows = fit_data(f, spec, notes)
    return fit_arrays(spec, model, x, y, sigma, rows, notes)


def fit_arrays(spec, model, x, y, sigma, rows, notes: Notes) -> FitResult:
    names = model.params
    fixed = spec.get("fixed") or {}
    bounds = {**model.bounds, **(spec.get("bounds") or {})}
    known = names and [n for n in fixed if n not in names]
    if known:
        notes.add(f"Fit {spec['id']}: unbekannte feste Parameter ignoriert: {', '.join(known)}.",
                  f"Fit {spec['id']}: unknown fixed parameters ignored: {', '.join(known)}.", spec["id"])
    free = np.asarray([i for i, n in enumerate(names) if n not in fixed], dtype=int)
    if x.size == 0:
        raise DiagError(f"Fit {spec['id']}: keine Punkte im Fitbereich.", f"Fit {spec['id']}: no points in the fit range.")
    if x.size < free.size:
        raise DiagError(f"Fit {spec['id']}: {x.size} Punkte für {free.size} freie Parameter sind zu wenig.",
                        f"Fit {spec['id']}: {x.size} points are too few for {free.size} free parameters.")
    if model.name in ("power", "log", "arrhenius") and (x <= 0).any():
        keep = x > 0
        notes.add(f"Fit {spec['id']}: Punkte mit x ≤ 0 ausgelassen.", f"Fit {spec['id']}: points with x ≤ 0 left out.", spec["id"])
        x, y, rows = x[keep], y[keep], rows[keep]
        sigma = None if sigma is None else sigma[keep]
        if x.size < free.size:
            raise DiagError(f"Fit {spec['id']}: zu wenige Punkte mit x > 0.", f"Fit {spec['id']}: too few points with x > 0.")
    weights = None if sigma is None else 1.0 / (sigma * sigma)
    sw = np.ones(x.size) if sigma is None else 1.0 / sigma
    lo = np.full(len(names), -np.inf)
    hi = np.full(len(names), np.inf)
    for n, (a, b) in bounds.items():
        if n in names:
            i = names.index(n)
            lo[i] = -np.inf if a is None else float(a)
            hi[i] = np.inf if b is None else float(b)
            if lo[i] > hi[i]:
                raise DiagError(f"Fit {spec['id']}: Grenzen von {n} vertauscht.", f"Fit {spec['id']}: bounds of {n} are swapped.")
    plain = model.degree is not None and not fixed and not np.isfinite(lo).any() and not np.isfinite(hi).any()
    lin, iters, converged = None, 1, True
    msgs: list = []
    if plain:
        p, _c, lin = _solve_poly(model.degree, x, y, sw)
        p = np.asarray(p, float)
    else:
        starts = []
        try:
            guessed = model.guess(x, y)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError):
            guessed = [[1.0] * len(names)]
        for g in guessed:
            s = np.asarray(g, float)
            s = np.where(np.isfinite(s), s, 1.0)
            for i, n in enumerate(names):
                if n in (spec.get("start") or {}):
                    s[i] = float(spec["start"][n])
                if n in fixed:
                    s[i] = float(fixed[n])
            starts.append(s)
        best = None
        if free.size == 0:
            best = (starts[0], 0, True, float(((y - model.fn(x, *starts[0])) ** 2 * sw * sw).sum()))
        else:
            try:
                for s0 in starts:
                    res = _levenberg(model.fn, x, y, sw, s0, free, lo, hi)
                    if best is None or res[3] < best[3]:
                        best = res
            except FormulaError as e:
                raise DiagError(f"Fit {spec['id']}: {e.de}", f"Fit {spec['id']}: {e.en}") from None
        p, iters, converged, cost = best
        if not math.isfinite(cost):
            raise DiagError(f"Fit {spec['id']}: das Modell ergibt mit diesen Startwerten keine Zahlen.",
                            f"Fit {spec['id']}: the model gives no numbers with these start values.")
        if not converged:
            notes.add(f"Fit {spec['id']}: nicht konvergiert; Werte mit Vorsicht verwenden.",
                      f"Fit {spec['id']}: did not converge; use the values with care.", spec["id"])
            msgs.append("not_converged")
    with np.errstate(all="ignore"):
        yfit = model.fn(x, *p)
    k_all = int(free.size)
    # parameters that ended on a bound are held there for the covariance
    at = np.asarray([not (lo[i] < p[i] < hi[i]) for i in free], dtype=bool) if free.size else np.zeros(0, bool)
    cov_free = free[~at] if free.size else free
    if at.any():
        pn = ", ".join(names[i] for i in free[at])
        notes.add(f"Fit {spec['id']}: {pn} liegt an der Grenze; ohne Unsicherheit.",
                  f"Fit {spec['id']}: {pn} is at its bound; no uncertainty.", spec["id"])
        msgs.append("at_bound")
    stats = _statistics(y, yfit, weights, sigma is not None and spec.get("sigma") == "absolute", k_all)
    cov = None
    if lin is not None:
        cov = _c
        if not (sigma is not None and spec.get("sigma") == "absolute"):
            factor = _scale_factor(stats)
            cov = cov * factor
            lin = (lin[0], lin[1], lin[2] * factor)
    elif cov_free.size:
        with np.errstate(all="ignore"):
            J = _jacobian(model.fn, x, p, cov_free, None) * sw[:, None]
        if np.isfinite(J).all():
            C, ok = _covariance(J)
            if not ok:
                notes.add(f"Fit {spec['id']}: Parameter sind nicht unabhängig bestimmbar; Unsicherheiten fehlen.",
                          f"Fit {spec['id']}: parameters cannot be determined independently; no uncertainties.", spec["id"])
                msgs.append("singular")
            elif not (sigma is not None and spec.get("sigma") == "absolute"):
                C = C * _scale_factor(stats)
            cov = C
    if stats["dof"] <= 0:
        notes.add(f"Fit {spec['id']}: keine Freiheitsgrade; Unsicherheiten und Bänder fehlen.",
                  f"Fit {spec['id']}: no degrees of freedom; no uncertainties or bands.", spec["id"])
        cov = None
        lin = None
    result = FitResult(spec, model, np.asarray(p, float), cov_free if lin is None else free, cov, stats, x, y, sigma, rows, msgs,
                       converged, iters, lin)
    return result


def _scale_factor(stats: dict) -> float:
    """The variance factor for a fit whose uncertainties are unknown or only relative."""
    if stats["dof"] <= 0:
        return float("nan")
    if stats["chi2_red"] is not None:
        return stats["chi2_red"]
    return stats["sse"] / stats["dof"]


# ------------------------------------------------------------------------------ text of a result
def fmt_pm(v, u, lang: str = "de") -> str:
    """`value ± uncertainty` rounded to two significant digits of the uncertainty."""
    if v is None:
        return "n/a"
    if u is None or not u > 0 or not math.isfinite(u):
        s = f"{v:.5g}"
    else:
        e = int(math.floor(math.log10(u)))
        nd = 1 - e
        if -4 <= e < 6 and abs(v) < 1e7:
            d = max(nd, 0)
            s = f"{round(v, nd):.{d}f} ± {round(u, nd):.{d}f}"
        else:
            p = int(math.floor(math.log10(abs(v)))) if v else e
            digits = max(p - e + 1, 1)
            s = f"({v / 10.0 ** p:.{digits}f} ± {u / 10.0 ** p:.{digits}f})e{p}"
    if lang == "de":
        s = s.replace(".", ",")
    return s.replace("-", "−")


def result_text(res: FitResult, lang: str = "de") -> str:
    """Parameters and R² as a short text block for the figure."""
    lines = []
    for n in res.model.params:
        val, u = res.value(n), res.u(n)
        sym = res.model.symbols.get(n, n)
        lines.append(f"${sym}$ = {fmt_pm(val, u, lang)}")
    if res.stats.get("r2") is not None:
        r2 = f"{res.stats['r2']:.4f}"
        lines.append("$R^2$ = " + (r2.replace(".", ",") if lang == "de" else r2))
    return "\n".join(lines)
