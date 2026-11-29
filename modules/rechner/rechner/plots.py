"""Diagramme: Funktionen abtasten, Kurven untersuchen, Messdaten anpassen, Bild fuer den Bericht."""
from __future__ import annotations

import math

import numpy as np

from . import expr as E
from . import fitpoints as FP

FIT_MODELS = {
    "lin": ("Gerade", "Line"), "poly2": ("Polynom 2. Grades", "Quadratic"), "poly3": ("Polynom 3. Grades", "Cubic"),
    "exp": ("Exponentialfunktion", "Exponential"), "pow": ("Potenzfunktion", "Power law"),
    "log": ("Logarithmus", "Logarithmic"), "prop": ("Ursprungsgerade", "Proportional"),
}
COLORS = ["#00796b", "#c62828", "#1565c0", "#ef6c00", "#6a1b9a", "#2e7d32", "#ad1457", "#4e342e"]


# ----------------------------------------------------------------------------- Kontext
def make_ctx(req: dict) -> E.Ctx:
    """Rechenkontext aus einer Anfrage: Variablen und Funktionen der Konsole, Groessen des Arbeitsblatts."""
    names, dims = {}, {}
    from . import units as U
    for sym, q in (req.get("quantities") or {}).items():
        try:
            names[sym] = float(q["si"]) if isinstance(q, dict) else float(q)
            if isinstance(q, dict) and q.get("kind") in U.KINDS:
                dims[sym] = U.ensure_kind(q["kind"]).dims
        except (TypeError, ValueError, KeyError):
            pass
    for k, v in (req.get("vars") or {}).items():
        try:
            names[k] = E.from_json(v)
            dims.pop(k, None)
        except (TypeError, ValueError):
            pass
    for k, d in (req.get("vdims") or {}).items():          # Einheit von Zeilenvariablen (u = F/A → Pa)
        try:
            if k in names and d and len(d) == 7:
                dims[k] = tuple(float(x) for x in d)
        except (TypeError, ValueError):
            pass
    ctx = E.Ctx(names=names, angle=req.get("angle", "rad"), complex_ok=bool(req.get("complex")), dims=dims)
    # Temperatur oder Temperaturdifferenz? (für „-> °C“): Grössenart der Grössen, Zeilenvariablen aus Differenzen
    ctx.kinds = {sym: q.get("kind") for sym, q in (req.get("quantities") or {}).items()
                 if isinstance(q, dict) and sym in names and sym not in (req.get("vars") or {})}
    ctx.tdiff = {str(k) for k in (req.get("vtdiff") or []) if k in names}
    # DP-11: Teile mit eigener Einheit (fit = linreg(eps, sigma) -> fit[1] in Pa, fit[2] in Pa)
    ctx.pdims = {}
    for k, ps in (req.get("vpdims") or {}).items():
        try:
            if k in names and isinstance(ps, list) and ps and all(len(d) == 7 for d in ps):
                ctx.pdims[k] = [tuple(float(x) for x in d) for d in ps]
        except (TypeError, ValueError):
            pass
    funcs = req.get("funcs") or {}
    callables = ctx.callables() | frozenset(funcs)
    for k, f in funcs.items():
        try:
            ctx.funcs[k] = (list(f["args"]), E.parse(f["body"], callables))
        except (E.CalcError, KeyError, TypeError):
            pass
    return ctx


def fn_of(spec_expr: str, var: str, ctx: E.Ctx):
    node = E.parse(spec_expr, ctx.callables())

    def f(x):
        with np.errstate(all="ignore"):
            return E.evaluate(node, ctx, {var: x})
    return f


def eval_vec(f, X):
    try:
        Y = np.asarray(f(X))
        if np.iscomplexobj(Y):
            Y = np.where(np.abs(Y.imag) < 1e-12 * np.maximum(1, np.abs(Y.real)), Y.real, np.nan)
        Y = np.asarray(Y, dtype=float)
        if Y.shape == X.shape:
            return Y
        if Y.ndim == 0:
            return np.full(X.shape, float(Y))
    except (E.CalcError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        pass
    out = np.empty(X.shape)
    for i, x in enumerate(X):
        try:
            y = complex(np.asarray(f(float(x))))
            out[i] = y.real if abs(y.imag) < 1e-12 * max(1, abs(y.real)) else np.nan
        except (E.CalcError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            out[i] = np.nan
    return out


def _breaks(X, Y, yspan):
    """Spruenge an Polstellen auftrennen (None in der Liste = Linie absetzen)."""
    Y = Y.copy()
    if yspan and len(Y) > 2:
        d = np.abs(np.diff(Y))
        jump = (d > 2.5 * yspan) & (np.sign(Y[:-1]) != np.sign(Y[1:]))
        Y[1:][jump] = np.nan
    return [E._jnum(x) for x in X], [E._jnum(y) for y in Y]


# ----------------------------------------------------------------------------- Abtasten
def sample(spec: dict, ctx: E.Ctx, view: dict, n=900) -> dict:
    kind = spec.get("kind", "fx")
    x0, x1 = float(view.get("xmin", -10)), float(view.get("xmax", 10))
    yspan = abs(float(view.get("ymax", 10)) - float(view.get("ymin", -10)))
    if kind == "fx":
        f = fn_of(spec["expr"], "x", ctx)
        X = np.linspace(x0, x1, n)
        Y = eval_vec(f, X)
        xs, ys = _breaks(X, Y, yspan)
        return {"x": xs, "y": ys}
    if kind in ("param", "polar"):
        t0 = float(_num(spec.get("tmin", 0), ctx))
        t1 = float(_num(spec.get("tmax", 2 * math.pi), ctx))
        T = np.linspace(t0, t1, max(n, 1200))
        if kind == "param":
            X = eval_vec(fn_of(spec["x"], "t", ctx), T)
            Y = eval_vec(fn_of(spec["y"], "t", ctx), T)
        else:
            Rr = eval_vec(fn_of(spec["r"], "theta", ctx), T)
            th = T * ctx.aconv
            X, Y = Rr * np.cos(th), Rr * np.sin(th)
        return {"x": [E._jnum(v) for v in X], "y": [E._jnum(v) for v in Y]}
    if kind == "data":
        d = spec.get("data") or {}
        xs = [_f(v) for v in d.get("x", [])]
        ys = [_f(v) for v in d.get("y", [])]
        out = {"x": xs, "y": ys, "points": True}
        if spec.get("fit") and spec["fit"] != "none":
            try:
                fr = fit(xs, ys, spec["fit"])
                X = np.linspace(x0, x1, n)
                Y = eval_vec(fn_of(fr["expr"], "x", ctx), X)
                out["fit"] = fr
                out["fx"], out["fy"] = _breaks(X, Y, yspan)
            except E.CalcError as e:
                out["fit_error"] = str(e)
        return out
    raise E.CalcError(f"Unbekannte Kurvenart {kind}")


def _f(v):
    try:
        f = float(str(v).replace(",", "."))
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _num(v, ctx):
    if isinstance(v, (int, float)):
        return float(v)
    return float(np.real(E.evaluate(E.parse(str(v), ctx.callables()), ctx)))


# ----------------------------------------------------------------------------- Untersuchen
def _scan(f, a, b, n=4000):
    X = np.linspace(a, b, n)
    return X, eval_vec(f, X)


def roots_in(f, a, b):
    X, Y = _scan(f, a, b)
    out = []
    for i in range(len(X) - 1):
        ya, yb = Y[i], Y[i + 1]
        if not (np.isfinite(ya) and np.isfinite(yb)):
            continue
        if ya == 0:
            out.append(X[i])
        elif ya * yb < 0:
            r = E.bisect(lambda t: float(eval_vec(f, np.array([t]))[0]), X[i], X[i + 1], ya, yb)
            fr = abs(float(eval_vec(f, np.array([r]))[0]))
            local = max(abs(ya), abs(yb))
            if fr <= 1e-6 * max(1.0, local) or fr < local * 1e-3:
                out.append(r)
    res = []
    for r in out:
        if not res or abs(r - res[-1]) > 1e-9 * max(1, abs(r)):
            res.append(float(r))
    return res


def extrema_in(f, a, b):
    X, Y = _scan(f, a, b)
    out = []
    for i in range(1, len(X) - 1):
        y0, y1, y2 = Y[i - 1], Y[i], Y[i + 1]
        if not (np.isfinite(y0) and np.isfinite(y1) and np.isfinite(y2)):
            continue
        if (y1 > y0 and y1 >= y2) or (y1 < y0 and y1 <= y2):
            kind = "max" if y1 > y0 else "min"
            lo, hi = X[i - 1], X[i + 1]
            g = (lambda t: -float(eval_vec(f, np.array([t]))[0])) if kind == "max" else (lambda t: float(eval_vec(f, np.array([t]))[0]))
            gr = (math.sqrt(5) - 1) / 2
            c, d = hi - gr * (hi - lo), lo + gr * (hi - lo)
            for _ in range(80):
                if g(c) < g(d):
                    hi = d
                else:
                    lo = c
                c, d = hi - gr * (hi - lo), lo + gr * (hi - lo)
            xm = (lo + hi) / 2
            out.append({"x": float(xm), "y": float(eval_vec(f, np.array([xm]))[0]), "type": kind})
    return out


def analyze(req: dict, ctx: E.Ctx) -> dict:
    what = req.get("what")
    spec = req.get("fn") or {}
    if spec.get("kind", "fx") != "fx":
        raise E.CalcError("Untersuchen geht nur mit Funktionen y = f(x)")
    f = fn_of(spec["expr"], "x", ctx)
    a, b = float(req.get("a", -10)), float(req.get("b", 10))
    if a > b:
        a, b = b, a
    if what == "roots":
        return {"points": [{"x": r, "y": 0.0} for r in roots_in(f, a, b)]}
    if what == "extrema":
        return {"points": extrema_in(f, a, b)}
    if what == "intersect":
        s2 = req.get("fn2") or {}
        if s2.get("kind", "fx") != "fx":
            raise E.CalcError("Schnittpunkte nur zwischen zwei Funktionen y = f(x)")
        g = fn_of(s2["expr"], "x", ctx)
        h = lambda x: np.asarray(f(x), dtype=float) - np.asarray(g(x), dtype=float)   # noqa: E731
        return {"points": [{"x": r, "y": float(eval_vec(f, np.array([r]))[0])} for r in roots_in(h, a, b)]}
    if what == "integral":
        v = E.quad(lambda x: eval_vec(f, np.atleast_1d(np.asarray(x, dtype=float))).reshape(np.shape(x)), a, b)
        return {"value": v, "a": a, "b": b}
    if what == "value":
        x = float(req.get("x", 0))
        y = float(eval_vec(f, np.array([x]))[0])
        d = float(E.deriv_at(lambda t: eval_vec(f, np.atleast_1d(np.asarray(t, dtype=float)))[0], x))
        return {"x": x, "y": y, "dy": d}
    raise E.CalcError("Unbekannte Untersuchung")


# ----------------------------------------------------------------------------- Anpassen
def fit(xs, ys, model: str) -> dict:
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pts) < 2:
        raise E.CalcError("Mindestens zwei Wertepaare nötig")
    x = np.array([p[0] for p in pts], dtype=float)
    y = np.array([p[1] for p in pts], dtype=float)
    if model == "lin":
        k, d = np.polyfit(x, y, 1)
        yh, params = k * x + d, {"k": k, "d": d}
        ex, tex = f"{_g(k)}*x + ({_g(d)})", f"y = {_t(k)}\\,x {_sgn(d)}"
    elif model == "prop":
        k = float(np.sum(x * y) / np.sum(x * x))
        yh, params = k * x, {"k": k}
        ex, tex = f"{_g(k)}*x", f"y = {_t(k)}\\,x"
    elif model in ("poly2", "poly3"):
        n = 2 if model == "poly2" else 3
        if len(pts) <= n:
            raise E.CalcError(f"Für Grad {n} mindestens {n + 1} Wertepaare")
        p = np.polyfit(x, y, n)
        yh = np.polyval(p, x)
        params = {f"a{n - i}": c for i, c in enumerate(p)}
        ex = " + ".join(f"({_g(c)})*x^{n - i}" if n - i > 1 else (f"({_g(c)})*x" if n - i == 1 else f"({_g(c)})") for i, c in enumerate(p))
        tex = "y = " + " ".join((_t(c) if i == 0 else _sgn(c)) + (f"\\,x^{{{n - i}}}" if n - i > 1 else ("\\,x" if n - i == 1 else ""))
                                for i, c in enumerate(p))
    elif model == "exp":
        if np.any(y <= 0):
            raise E.CalcError("Exponentialanpassung braucht y > 0")
        b, lna = np.polyfit(x, np.log(y), 1)
        a = math.exp(lna)
        yh, params = a * np.exp(b * x), {"a": a, "b": b}
        ex, tex = f"{_g(a)}*exp({_g(b)}*x)", f"y = {_t(a)}\\,\\mathrm{{e}}^{{{_t(b)}\\,x}}"
    elif model == "pow":
        if np.any(y <= 0) or np.any(x <= 0):
            raise E.CalcError("Potenzanpassung braucht x > 0 und y > 0")
        b, lna = np.polyfit(np.log(x), np.log(y), 1)
        a = math.exp(lna)
        yh, params = a * x ** b, {"a": a, "b": b}
        ex, tex = f"{_g(a)}*x^({_g(b)})", f"y = {_t(a)}\\,x^{{{_t(b)}}}"
    elif model == "log":
        if np.any(x <= 0):
            raise E.CalcError("Logarithmische Anpassung braucht x > 0")
        b, a = np.polyfit(np.log(x), y, 1)
        yh, params = a + b * np.log(x), {"a": a, "b": b}
        ex, tex = f"({_g(a)}) + ({_g(b)})*ln(x)", f"y = {_t(a)} {_sgn(b)}\\,\\ln x"
    else:
        raise E.CalcError("Unbekanntes Modell")
    ss = float(np.sum((y - y.mean()) ** 2))
    sse = float(np.sum((y - yh) ** 2))
    r2 = 1 - sse / ss if ss > 0 else 1.0
    return {"model": model, "name": FIT_MODELS[model][0], "params": {k: float(v) for k, v in params.items()},
            "r2": r2, "expr": ex, "tex": tex, "n": len(pts), "sse": sse, "sst": ss}


def _g(v):
    return f"{float(v):.10g}"


def _t(v):
    from . import render as R
    return R.num_tex(float(v), "de", 5)


def _sgn(v):
    from . import render as R
    v = float(v)
    return ("+ " if v >= 0 else "- ") + R.num_tex(abs(v), "de", 5)


# ----------------------------------------------------------------------------- Teile eines Bildes (labcompose)
POI_INK = "#263238"
POI_STYLE = (("root", "poi.null", "o", ("Nullstellen", "Roots")),               # Art, Teil, Marker, Legende
             ("max", "poi.max", "^", ("Hochpunkte", "Local maxima")),
             ("min", "poi.min", "v", ("Tiefpunkte", "Local minima")),
             ("yint", "poi.yachse", "s", ("Schnitt mit der y-Achse", "y-axis intercept")),
             ("int", "poi.schnitt", "D", ("Schnittpunkte der Kurven", "Curve intersections")))


def item(part, name, x, y, fmt, **kw) -> dict:
    """Eine gezeichnete Reihe: Teil, Name in der Auswahl, Daten, Linienart und Stil."""
    return {"part": part, "name": str(name or ""), "x": x, "y": y, "fmt": fmt, "kw": kw}


def curve_items(curves) -> list:
    return [item(f"kurve.{j}", c.get("desc") or c.get("label"), _nan(c["x"]), _nan(c["y"]), "-", lw=1.6,
                 color=c.get("color") or "#37474f", label=c.get("label")) for j, c in enumerate(curves or [], 1)]


def keep(arts, pid: str, on: bool):
    """Element, das schon immer im Bild stand, als Teil ``pid``. Ausgeschaltet bleibt es als leeres, unsichtbares
    Element stehen und hält so die Nummerierung der Stilschlüssel in gespeicherten Varianten."""
    import labstyle
    labstyle.mark(arts, pid)
    if not on:
        for a in arts if isinstance(arts, (list, tuple)) else [arts]:
            a.set_visible(False)
    return arts


def draw_items(ax, items, on) -> None:
    """Die Reihen in ihrer Reihenfolge; eine ausgeschaltete ohne Daten, damit sie die Achsen nicht mitbestimmt."""
    for it in items:
        vis = on(it["part"])
        if "segs" in it:
            from matplotlib.collections import LineCollection
            keep(ax.add_collection(LineCollection(it["segs"] if vis else [], **it["kw"])), it["part"], vis)
        else:
            keep(ax.plot(it["x"] if vis else [], it["y"] if vis else [], it["fmt"], **it["kw"]), it["part"], vis)


def zero_lines(ax, on) -> None:
    vis = on("achsen")
    keep(ax.axhline(0, color="#90a4ae", lw=0.8, zorder=0), "achsen", vis)
    keep(ax.axvline(0, color="#90a4ae", lw=0.8, zorder=0), "achsen", vis)


def grid(ax, on) -> None:
    if on("gitter"):
        ax.grid(True, color="#e0e0e0", lw=0.6)
    else:
        ax.grid(False)


def shown_legend(ax, **kw) -> None:
    """Legende aus dem, was sichtbar ist."""
    pairs = [(h, l) for h, l in zip(*ax.get_legend_handles_labels()) if h.get_visible()]
    if pairs:
        ax.legend([p[0] for p in pairs], [p[1] for p in pairs], **kw)


def num_text(v, lang="de", digits=5) -> str:
    s = E.fmt_num(v, digits)
    return s.replace(".", ",") if lang == "de" else s


def pm_text(v, u, lang="de") -> str:
    """Wert ± Standardunsicherheit: die Unsicherheit auf zwei gültige Ziffern, der Wert auf dieselbe Stelle."""
    if u is None or not u > 0 or not math.isfinite(u) or not math.isfinite(v):
        return num_text(v, lang)
    last = math.floor(math.log10(u)) - 1
    if abs(v) >= 1e5 or abs(v) < 1e-3:                  # wie im Bericht (bundle._pm_tex): gemeinsame Zehnerpotenz
        ev = max(math.floor(math.log10(abs(v))) if v != 0 else last, last + 1)
        d = max(0, ev - last)
        s = f"({v / 10.0 ** ev:.{d}f} ± {u / 10.0 ** ev:.{d}f})·10^{ev}"
    else:
        if last > 0:
            v, u = round(v, -last), round(u, -last)
        d = max(0, -last)
        s = f"{v:.{d}f} ± {u:.{d}f}"
    return s.replace(".", ",") if lang == "de" else s


def _coord(v, lang) -> str:
    s = f"{v:.4g}".replace("-", "−")
    return s.replace(".", ",") if lang == "de" else s


def draw_layers(ax, show, points, stats, lang) -> None:
    """Was nur auf Wunsch im Bild steht: besondere Punkte je Art, ihre Werte, Kennzahlen als Zeilen der Legende. Ein
    Punkt gehört zu seinen Kurven und fällt mit ihnen weg; bleibt von einer Art nichts, verlässt sie auch die Legende
    und die Bildunterschrift (unsichtbares, markiertes Element)."""
    import labstyle
    show = show or ()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    tx, ty = abs(x1 - x0) * 1e-4 or 1e-12, abs(y1 - y0) * 1e-4 or 1e-12
    labelled = set()                                     # ein Punkt zweier Arten (Nullstelle und Schnittpunkt): eine Zahl
    for kind, pid, marker, names in POI_STYLE:
        if pid not in show:
            continue
        seen, xs, ys = set(), [], []
        for p in points or ():
            if p["kind"] != kind or not all(q in show for q in p["of"]):
                continue
            key = (round(p["x"] / tx), round(p["y"] / ty))     # gemeinsamer Punkt zweier Kurven: einmal zeichnen
            if key not in seen:
                seen.add(key)
                xs.append(p["x"])
                ys.append(p["y"])
        line = labstyle.layer(ax.plot(xs, ys, linestyle="none", marker=marker, ms=6, mfc="white", mec=POI_INK, mew=1.2,
                                      zorder=6, label=names[0 if lang == "de" else 1]), pid)
        if not xs:
            line[0].set_visible(False)
        elif pid + ".wert" in show:
            sep = " | " if lang == "de" else ", "
            for x, y in zip(xs, ys):
                key = (round(x / tx), round(y / ty))
                if key in labelled:
                    continue
                labelled.add(key)
                labstyle.layer(ax.annotate(f"({_coord(x, lang)}{sep}{_coord(y, lang)})", (x, y), textcoords="offset points",
                                           xytext=(0, 7), ha="center", fontsize=7.5, color=POI_INK, zorder=7), pid + ".wert")
    for st in stats or ():
        if st["id"] in show:
            labstyle.layer(ax.plot([], [], " ", label=st["text"]), st["id"])


# ----------------------------------------------------------------------------- Bild fuer den Bericht
def plan(plot: dict, ctx: E.Ctx, lang="de"):
    """Was das Bild zeigt: (Reihen, {Teil: Funktion y = f(x)}, Kennzahlen der Anpassungen)."""
    view = plot.get("view") or {}
    dec = "," if lang == "de" else "."
    items, fns, stats = [], {}, []
    for i, spec in enumerate(plot.get("functions", [])):
        if spec.get("visible") is False or spec.get("kind") == "curve":     # Formelkurven kommen über curves
            continue
        col = spec.get("color") or COLORS[i % len(COLORS)]
        label = spec.get("label") or _label(spec)
        try:
            s = sample(spec, ctx, view, 1200)
        except E.CalcError:
            continue
        pid = f"f.{i}"
        if s.get("points"):
            items.append(item(pid, label, list(s["x"]), list(s["y"]), "o", ms=4, color=col, label=label))
            if s.get("fx"):
                fr = s["fit"]
                name = fr["name"] if lang == "de" else FIT_MODELS[fr["model"]][1]
                items.append({**item(f"{pid}.fit", f"{name}: {label}", _nan(s["fx"]), _nan(s["fy"]), "-", lw=1.4, color=col,
                                     alpha=0.8, label=f"{name} (R² = {fr['r2']:.4f})".replace(".", dec)),
                              "nparams": len(fr["params"])})
                bits = [f"{k} = {num_text(v, lang)}" for k, v in fr["params"].items()] + [f"n = {fr['n']}"]
                stats.append({"id": f"k.{pid}.fit", "parent": f"{pid}.fit", "text": "; ".join(bits),
                              "label": (f"Parameter: {label}" if lang == "de" else f"Parameters: {label}")})
        else:
            items.append(item(pid, label, _nan(s["x"]), _nan(s["y"]), "-", lw=1.6, color=col, label=label))
            if spec.get("kind", "fx") == "fx":
                fns[pid] = fn_of(spec["expr"], "x", ctx)
    return items, fns, stats


def has_axes(plot: dict, curves) -> bool:
    """Gleiche Ansicht wie im Rechner; nur reine Formelkurven skalieren selbst."""
    has_fn = any(spec.get("visible") is not False and spec.get("kind") != "curve" for spec in plot.get("functions", []))
    return bool(has_fn or not curves)


def fit_choices(plot: dict, items: list, fig: str) -> list:
    """Die Anpassungen an Messdaten, aus denen die Abbildung ``fig`` einzelne Punkte auslassen kann (fitpoints)."""
    parts = {it["part"]: it for it in items}
    found = []
    for i, spec in enumerate(plot.get("functions", [])):
        it = parts.get(f"f.{i}.fit")
        if it is None:
            continue
        d = spec.get("data") or {}
        pts = [(k, _f(x), _f(y)) for k, (x, y) in enumerate(zip(d.get("x", []), d.get("y", [])))]
        pts = [p for p in pts if p[1] is not None and p[2] is not None]
        found.append({"key": i, "part": it["part"], "data": f"f.{i}", "color": it["kw"].get("color"),
                      "name": spec.get("label") or _label(spec), "nparams": it["nparams"],
                      "rows": [p[0] for p in pts], "x": [p[1] for p in pts], "y": [p[2] for p in pts]})
    return FP.choose(found, fig)


def _refitted(plot: dict, ctx: E.Ctx, lang: str, items: list, picked: list):
    """(Reihen, Kennzahlen) mit den Anpassungen ohne die ausgelassenen Punkte: dieselbe Rechnung über ``plan``."""
    rows = list(plot.get("functions", []))
    for f, gone in picked:
        d = rows[f["key"]].get("data") or {}
        rows[f["key"]] = {**rows[f["key"]], "data": {a: [None if k + 1 in gone else v for k, v in enumerate(d.get(a, []))]
                                                     for a in "xy"}}
    new, _fns, stats = plan({**plot, "functions": rows}, ctx, lang)
    by_part = {it["part"]: it for it in new}
    failed = {f["part"] for f, _gone in picked
              if not any(math.isfinite(v) for v in by_part.get(f["part"], {}).get("y", []))}
    return ([FP.blank(it, lang) if it["part"] in failed else by_part.get(it["part"], it) for it in items],
            [s for s in stats if s.get("parent") not in failed])


def figure(plot: dict, ctx: E.Ctx, lang="de", curves=None, show=None, items=None, points=None, stats=None, fits=None,
           options=None):
    """Matplotlib-Bild eines Diagramms (gleiche Angaben wie in der Oberflaeche). ``show``: Teile, die an sind (None: wie
    immer); ``items``, ``points``, ``stats`` aus ``plan`` und ``graph.report_points``, damit nichts neu gerechnet wird.
    ``fits`` aus ``fit_choices``, ``options`` die Wahl der Abbildung: welche Punkte nicht in der Anpassung sind."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    view = plot.get("view") or {}
    on = (lambda p: True) if show is None else (lambda p: p in show)
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    x0, x1 = float(view.get("xmin", -10)), float(view.get("xmax", 10))
    y0, y1 = float(view.get("ymin", -10)), float(view.get("ymax", 10))
    items = plan(plot, ctx, lang)[0] if items is None else items
    picked = FP.chosen(fits, options)
    if picked:
        items, stats = _refitted(plot, ctx, lang, items, picked)
    draw_items(ax, [*items, *curve_items(curves)], on)
    if has_axes(plot, curves):
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        zero_lines(ax, on)
    grid(ax, on)
    ax.set_xlabel(plot.get("xlabel") or "x")
    ax.set_ylabel(plot.get("ylabel") or "y")
    if lang == "de":
        from matplotlib.ticker import FuncFormatter
        fmt = FuncFormatter(lambda v, _p: f"{v:g}".replace(".", ","))
        ax.xaxis.set_major_formatter(fmt)
        ax.yaxis.set_major_formatter(fmt)
    draw_layers(ax, show, points, stats, lang)
    FP.draw_out(ax, picked, on, lang)
    shown_legend(ax, frameon=False, fontsize=8)
    fig.tight_layout()
    FP.clickable(ax, fits, on)
    return fig


def _nan(v):
    return [math.nan if x is None else x for x in v]


def _label(spec):
    k = spec.get("kind", "fx")
    if k == "fx":
        return f"y = {spec.get('expr', '')}"
    if k == "param":
        return f"({spec.get('x', '')}, {spec.get('y', '')})"
    if k == "polar":
        return f"r = {spec.get('r', '')}"
    return spec.get("name") or "Messdaten"
