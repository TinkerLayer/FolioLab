"""Per-layer operations `ops`: they change what a layer draws, never the table itself.

Each step works on the layer's Frame (x, y and everything aligned with them: errors, colours, sizes, labels):
normalise, offset, scale, baseline, smooth (Savitzky-Golay), derivative, integral, sort, downsample, rolling mean and group by.
"""
from __future__ import annotations

import math

import numpy as np

import labnum

from .messages import DiagError, Notes
from .tables import Frame


def _f(v, default=0.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return x if math.isfinite(x) else default


def _ykeys(f: Frame) -> list:
    return [k for k in f.c if k == "y" or k == "y2" or k.startswith("ys:")]


def _xy(f: Frame):
    x = f.get("x")
    y = f.get("y")
    return x, y


def _normalise(f, o):
    mode = o.get("mode") or "max"
    for k in _ykeys(f):
        y = f[k].astype(float)
        good = y[np.isfinite(y)]
        if good.size == 0:
            continue
        if mode == "minmax":
            lo, hi = good.min(), good.max()
            d = hi - lo
            f.c[k] = (y - lo) / d if d else y - lo
            continue
        if mode == "area":
            x = f.get("x")
            ok = np.isfinite(y) if x is None else np.isfinite(y) & np.isfinite(x)
            a = abs(labnum.trapezoid(y[ok], None if x is None else x[ok])) if ok.sum() > 1 else 0.0
            d = a
        elif mode == "first":
            d = good[0]
        elif mode == "value":
            d = _f(o.get("value"), 1.0)
        else:
            d = np.abs(good).max()
        if d:
            f.c[k] = y / d
            for e in ("yerr_lo", "yerr_hi"):
                if k == "y" and e in f.c:
                    f.c[e] = f.c[e] / abs(d)
    return f


def _offset(f, o):
    if "x" in f.c and o.get("x") is not None:
        f.c["x"] = f["x"] + _f(o.get("x"))
    if o.get("y") is not None:
        for k in _ykeys(f):
            f.c[k] = f[k] + _f(o.get("y"))
    return f


def _scale(f, o):
    if "x" in f.c and o.get("x") is not None:
        a = _f(o.get("x"), 1.0)
        f.c["x"] = f["x"] * a
        for e in ("xerr_lo", "xerr_hi"):
            if e in f.c:
                f.c[e] = f.c[e] * abs(a)
    if o.get("y") is not None:
        a = _f(o.get("y"), 1.0)
        for k in _ykeys(f):
            f.c[k] = f[k] * a
        for e in ("yerr_lo", "yerr_hi"):
            if e in f.c:
                f.c[e] = f.c[e] * abs(a)
    return f


def _baseline(f, o):
    mode = o.get("mode") or "min"
    x = f.get("x")
    for k in _ykeys(f):
        y = f[k].astype(float)
        good = y[np.isfinite(y)]
        if good.size == 0:
            continue
        if mode == "first":
            base = good[0]
        elif mode == "mean":
            a, b = o.get("x0"), o.get("x1")
            if x is not None and a is not None and b is not None:
                lo, hi = sorted((_f(a), _f(b)))
                part = y[(x >= lo) & (x <= hi) & np.isfinite(y)]
                base = part.mean() if part.size else good.mean()
            else:
                base = good.mean()
        elif mode == "linear" and x is not None:
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() < 2:
                continue
            xs, ys = x[ok], y[ok]
            w = max(1, int(round(_f(o.get("share"), 0.05) * xs.size)))
            order = np.argsort(xs)
            xs, ys = xs[order], ys[order]
            x0, y0, x1, y1 = xs[:w].mean(), ys[:w].mean(), xs[-w:].mean(), ys[-w:].mean()
            if x1 == x0:
                continue
            base = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        else:
            base = good.min()
        f.c[k] = y - base
    return f


def _smooth(f, o):
    w = max(3, min(int(_f(o.get("window"), 7)), 4001))
    order = max(1, min(int(_f(o.get("order"), 2)), 6))
    for k in _ykeys(f):
        y = f[k].astype(float)
        ok = np.isfinite(y)
        if ok.sum() < 3:
            continue
        s = y.copy()
        s[ok] = labnum.savgol(y[ok], w, order, edge="interp")
        f.c[k] = s
    return f


def _ordered(f):
    x = f.get("x")
    if x is None:
        return f
    return f.take(np.argsort(x, kind="stable"))


def _derivative(f, o):
    if "x" not in f.c:
        raise DiagError("Ableitung braucht eine x-Spalte.", "A derivative needs an x column.")
    f = _ordered(f)
    x = f["x"]
    n = 2 if _f(o.get("n"), 1) >= 2 else 1
    for k in _ykeys(f):
        y = f[k].astype(float)
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 3:
            f.c[k] = np.full(y.shape, np.nan)
            continue
        xs, ys = x[ok], y[ok]
        keep = np.concatenate(([True], np.diff(xs) > 0))
        xs, ys = xs[keep], ys[keep]
        if xs.size < 3:
            f.c[k] = np.full(y.shape, np.nan)
            continue
        with np.errstate(all="ignore"):
            d = np.gradient(ys, xs)
            if n == 2:
                d = np.gradient(d, xs)
        f.c[k] = np.interp(x, xs, d)
    for e in ("yerr_lo", "yerr_hi"):
        f.c.pop(e, None)
    return f


def _integral(f, o):
    if "x" not in f.c:
        raise DiagError("Integral braucht eine x-Spalte.", "An integral needs an x column.")
    f = _ordered(f)
    x = f["x"]
    for k in _ykeys(f):
        y = np.nan_to_num(f[k].astype(float), nan=0.0)
        dx = np.diff(np.nan_to_num(x, nan=0.0))
        f.c[k] = np.concatenate(([0.0], np.cumsum(0.5 * (y[1:] + y[:-1]) * dx))) if y.size else y
    for e in ("yerr_lo", "yerr_hi"):
        f.c.pop(e, None)
    return f


def _sort(f, o):
    by = o.get("by") if o.get("by") in f.c else "x" if "x" in f.c else "y"
    if by not in f.c:
        return f
    idx = np.argsort(f[by], kind="stable")
    if o.get("reverse") is True:
        idx = idx[::-1]
    return f.take(idx)


def _downsample(f, o):
    target = int(_f(o.get("n"), 2000))
    target = max(10, min(target, 200_000))
    if f.n <= target:
        return f
    if (o.get("mode") or "minmax") == "every":
        return f.take(np.linspace(0, f.n - 1, target).round().astype(int))
    y = f.get("y")
    if y is None:
        return f.take(np.linspace(0, f.n - 1, target).round().astype(int))
    bins = max(1, target // 2)
    edges = np.linspace(0, f.n, bins + 1).astype(int)
    keep = set()
    yy = np.nan_to_num(y.astype(float), nan=np.nanmean(y) if np.isfinite(y).any() else 0.0)
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        seg = yy[a:b]
        keep.add(a + int(np.argmin(seg)))
        keep.add(a + int(np.argmax(seg)))
    keep.update((0, f.n - 1))
    return f.take(np.asarray(sorted(keep), dtype=int))


def _rolling(f, o):
    w = max(2, min(int(_f(o.get("window"), 5)), 10001))
    for k in _ykeys(f):
        y = f[k].astype(float)
        ok = np.isfinite(y)
        if ok.sum() < 2:
            continue
        s = y.copy()
        s[ok] = labnum.moving_mean(y[ok], w)
        f.c[k] = s
    return f


def _group(f, o):
    """Rows with the same value of `by` (default x) become one point: mean or median of y, with a spread as y error."""
    by = o.get("by") or "x"
    key = f.get("group") if by != "x" and "group" in f.c else f.get("x")
    if key is None or "y" not in f.c:
        raise DiagError("Gruppieren braucht eine Gruppenspalte und y.", "Grouping needs a group column and y.")
    stat = np.median if o.get("stat") == "median" else np.mean
    spread = o.get("spread") or "sd"
    labels, inv = np.unique(key, return_inverse=True)
    x_source = f.get("x")
    rows = {k: [] for k in ("x", "y", "yerr_lo", "yerr_hi", "row", "n")}
    for i, lab in enumerate(labels):
        m = inv == i
        y = f["y"][m].astype(float)
        y = y[np.isfinite(y)]
        if y.size == 0:
            continue
        c = stat(y)
        sd = float(np.std(y, ddof=1)) if y.size > 1 else 0.0
        lo = hi = 0.0
        if spread == "sd":
            lo = hi = sd
        elif spread == "se":
            lo = hi = sd / math.sqrt(y.size)
        elif spread == "minmax":
            lo, hi = c - y.min(), y.max() - c
        elif spread == "ci95":
            from labcalc import stats as S
            t = S.t_ppf(0.975, y.size - 1) if y.size > 1 else float("nan")
            lo = hi = (t * sd / math.sqrt(y.size)) if t == t else 0.0
        xv = float(np.nanmean(x_source[m])) if x_source is not None and by != "x" else (float(lab) if key.dtype.kind != "U" else float(i))
        rows["x"].append(xv)
        rows["y"].append(float(c))
        rows["yerr_lo"].append(lo)
        rows["yerr_hi"].append(hi)
        rows["row"].append(float(np.nonzero(m)[0][0]))
        rows["n"].append(float(y.size))
    cols = {k: np.asarray(v, float) for k, v in rows.items() if k != "n"}
    if spread == "none":
        cols.pop("yerr_lo")
        cols.pop("yerr_hi")
    out = f.with_cols(cols)
    if key.dtype.kind == "U":
        out.cats = [str(v) for v in labels]
    return out


_DISPATCH = {"normalise": _normalise, "offset": _offset, "scale": _scale, "baseline": _baseline, "smooth": _smooth,
             "derivative": _derivative, "integral": _integral, "sort": _sort, "downsample": _downsample,
             "rolling": _rolling, "group": _group}


def apply(f: Frame, ops: list, notes: Notes | None = None, where: str = "") -> Frame:
    """The Frame after all steps. A step that cannot run is left out with a warning."""
    notes = notes if notes is not None else Notes()
    for o in ops or []:
        if f.n == 0:
            break
        try:
            f = _DISPATCH[o["op"]](f, o)
        except DiagError as e:
            notes.add(f"Schritt {o['op']}: {e.de}", f"Step {o['op']}: {e.en}", where)
        except (ValueError, TypeError, IndexError, FloatingPointError, np.linalg.LinAlgError) as e:
            notes.add(f"Schritt {o['op']} übersprungen: {e}", f"Step {o['op']} skipped: {e}", where)
    return f
