"""One axis of a panel: scale, limits, ticks, number format, grid, spine, label."""
from __future__ import annotations

import numpy as np
from matplotlib import ticker

from . import formula as FX
from .doc import check_printf
from .messages import DiagError, FormulaError, Notes
from .record import Recorder, Sym
from .tickfmt import fmt_tick

LOG_SCALES = ("log", "symlog", "logit")


def safe_text(s) -> str:
    """A label: mathtext stays when it parses, otherwise the dollar signs are shown as they are."""
    t = str(s or "")
    if "$" not in t:
        return t
    from matplotlib.mathtext import MathTextParser
    try:
        if (t.count("$") - t.count(r"\$")) % 2:
            raise ValueError
        MathTextParser("path").parse(t)
        return t
    except Exception:  # noqa: BLE001 - a typed label must never take the figure down
        return t.replace(r"\$", "$").replace("$", r"\$")


def axis_text(spec: dict, fallback: str = "", unit_fallback: str = "") -> str:
    label = spec.get("label") or (fallback if spec.get("auto_label", True) else "")
    unit = spec.get("unit") or (unit_fallback if not spec.get("label") else "")
    if unit and f"[{unit}]" not in label and label:
        label = f"{label} [{unit}]"
    elif unit and not label:
        label = f"[{unit}]"
    return safe_text(label)


# ------------------------------------------------------------------------------ scale functions
def _sqrt(v):
    v = np.asarray(v, float)
    return np.sign(v) * np.sqrt(np.abs(v))


def _unsqrt(v):
    v = np.asarray(v, float)
    return np.sign(v) * v * v


def _rec(v):
    v = np.asarray(v, float)
    with np.errstate(all="ignore"):
        return 1.0 / np.where(v == 0, np.nan, v)


def formula_fn(src: str):
    """A one-variable formula as a function on arrays (for a custom scale or a secondary axis)."""
    FX.parse(src)

    def fn(v):
        a = np.asarray(v, float)
        return FX.evaluate(src, {"x": a.ravel()}, a.size).reshape(a.shape)
    return fn


def _pair_code(forward: str, inverse: str, f, g, lo: float, hi: float) -> str:
    pf, pg = FX.to_python(forward), FX.to_python(inverse)
    if pf and pg:
        return f"(lambda x: {pf}, lambda x: {pg})"
    xs = np.linspace(lo, hi, 513)
    ys = np.asarray(f(xs), float)
    ok = np.isfinite(ys)
    xs, ys = xs[ok], ys[ok]
    if xs.size < 2:
        raise ValueError("no finite samples")
    if ys[0] > ys[-1]:
        xs, ys = xs[::-1], ys[::-1]
    a, b = ",".join(f"{v:.10g}" for v in xs), ",".join(f"{v:.10g}" for v in ys)
    return f"(lambda v: np.interp(v, [{a}], [{b}]), lambda v: np.interp(v, [{b}], [{a}]))"


def function_pair(forward: str, inverse: str, notes: Notes, where: str, lo: float = 0.0, hi: float = 1.0):
    """(f, g, source) of a formula pair, or None when the pair does not work as an axis mapping."""
    try:
        f, g = formula_fn(forward), formula_fn(inverse)
        probe = np.linspace(lo, hi, 17) if hi > lo else np.linspace(lo, lo + 1, 17)
        back = np.asarray(g(np.asarray(f(probe), float)), float)
        ok = np.isfinite(back)
        if ok.sum() < 5 or not np.allclose(back[ok], probe[ok], rtol=1e-3, atol=1e-6 * max(abs(lo), abs(hi), 1)):
            notes.add("Eigene Achsenformel: Hin- und Rückrechnung passen nicht zusammen.",
                      "Own axis formula: forward and inverse do not match.", where)
            return None
        return f, g, _pair_code(forward, inverse, f, g, lo, hi)
    except (FormulaError, ValueError) as e:
        de, en = (e.de, e.en) if isinstance(e, DiagError) else (str(e), str(e))
        notes.add(f"Eigene Achsenformel: {de}", f"Own axis formula: {en}", where)
        return None


def set_scale(rec: Recorder, ax, which: str, spec: dict, notes: Notes, where: str) -> str:
    kind = spec["scale"]
    if kind == "linear":
        return kind
    setter = f"set_{which}scale"
    o = spec["scale_opts"]
    try:
        if kind == "log":
            rec.call(ax, setter, "log", base=o["base"])
        elif kind == "symlog":
            rec.call(ax, setter, "symlog", linthresh=o["linthresh"], base=o["base"])
        elif kind == "logit":
            rec.call(ax, setter, "logit")
        elif kind == "sqrt":
            code = "(lambda v: np.sign(v) * np.sqrt(np.abs(v)), lambda v: np.sign(v) * v * v)"
            rec.call(ax, setter, "function", functions=Sym(code, (_sqrt, _unsqrt)))
        elif kind == "reciprocal":
            code = "(lambda v: 1.0 / np.where(v == 0, np.nan, v), lambda v: 1.0 / np.where(v == 0, np.nan, v))"
            rec.call(ax, setter, "function", functions=Sym(code, (_rec, _rec)))
        elif kind == "custom":
            lo, hi = sorted(getattr(ax, f"get_{which}lim")())
            pair = function_pair(o["forward"], o["inverse"], notes, where, float(lo), float(hi))
            if pair is None:
                return "linear"
            rec.call(ax, setter, "function", functions=Sym(pair[2], (pair[0], pair[1])))
    except ValueError as e:
        notes.add(f"Skala {kind} nicht anwendbar: {e}", f"Scale {kind} cannot be applied: {e}", where)
        rec.call(ax, setter, "linear")
        return "linear"
    return kind


# ------------------------------------------------------------------------------ ticks
def _formatter(t: dict, lang: str):
    comma = lang == "de"
    mode = t["format"]
    if mode == "auto":
        return None
    nd = t["decimals"]
    pattern = check_printf(t["pattern"]) if mode == "printf" else ""
    if mode == "printf" and not pattern:
        return None

    def fn(v, _pos=None):
        return fmt_tick(v, mode, nd, pattern, comma)
    code = f"FuncFormatter(lambda v, _p=None: fmt_tick(v, {mode!r}, {nd}, {pattern!r}, {comma!r}))"
    return Sym(code, ticker.FuncFormatter(fn))


def _auto_comma(v, _pos=None):
    import labstyle
    return labstyle._tick_text(v, "de")


def configure_ticks(rec: Recorder, ax, which: str, spec: dict, scale: str, lang: str, notes: Notes, where: str) -> None:
    t = spec["ticks"]
    axis = f"{which}axis"
    if t["values"]:
        labels = [safe_text(s) for s in t["labels"]] if len(t["labels"]) == len(t["values"]) else None
        if labels:
            rec.call(ax, f"set_{which}ticks", t["values"], labels)
        else:
            rec.call(ax, f"set_{which}ticks", t["values"])
    elif t["step"] and scale not in LOG_SCALES:
        lo, hi = getattr(ax, f"get_{which}lim")()
        if abs(hi - lo) / t["step"] > 400:
            notes.add("Tick-Abstand zu klein für diesen Bereich: automatisch gesetzt.",
                      "Tick step too small for this range: set automatically.", where)
        else:
            rec.call(ax, f"{axis}.set_major_locator", Sym(f"MultipleLocator({t['step']!r})", ticker.MultipleLocator(t["step"])))
    elif t["count"]:
        if scale in LOG_SCALES:
            rec.call(ax, f"{axis}.set_major_locator",
                     Sym(f"LogLocator(numticks={t['count'] + 1})", ticker.LogLocator(numticks=t["count"] + 1)))
        else:
            rec.call(ax, f"{axis}.set_major_locator",
                     Sym(f"MaxNLocator(nbins={t['count']})", ticker.MaxNLocator(nbins=t["count"])))
    if t["minor"]:
        if scale == "linear":
            n = t["minor"] + 1
            rec.call(ax, f"{axis}.set_minor_locator", Sym(f"AutoMinorLocator({n})", ticker.AutoMinorLocator(n)))
        elif scale in ("log", "symlog"):
            rec.call(ax, "minorticks_on")
    named = which in getattr(ax, "_diag_named", ())      # category names stay
    if not named and (not t["values"] or len(t["labels"]) != len(t["values"])):
        try:
            fmt = _formatter(t, lang)
        except DiagError as e:
            notes.add(e.de, e.en, where)
            fmt = None
        if fmt is not None:
            rec.call(ax, f"{axis}.set_major_formatter", fmt)
        elif lang == "de" and scale in ("linear", "sqrt", "reciprocal", "custom"):
            code = "FuncFormatter(lambda v, _p=None: ('%g' % v).replace('.', ',').replace('-', '\\u2212'))"
            rec.call(ax, f"{axis}.set_major_formatter", Sym(code, ticker.FuncFormatter(_auto_comma)))
    kw = {}
    if t["direction"]:
        kw["direction"] = t["direction"]
    if t["rotation"]:
        kw["labelrotation"] = t["rotation"]
    if kw:
        rec.call(ax, "tick_params", axis=which, **kw)


def configure_grid(rec: Recorder, ax, which: str, spec: dict) -> None:
    g = spec["grid"]
    kw = {}
    if g["color"]:
        kw["color"] = g["color"]
    if g["lw"] is not None:
        kw["linewidth"] = g["lw"]
    if g["ls"]:
        kw["linestyle"] = g["ls"]
    if g["alpha"] is not None:
        kw["alpha"] = g["alpha"]
    if g["major"]:
        rec.call(ax, "grid", True, which="major", axis=which, **kw)
    if g["minor"]:
        rec.call(ax, "minorticks_on")
        rec.call(ax, "grid", True, which="minor", axis=which, **{**kw, "alpha": g["alpha"] if g["alpha"] is not None else 0.4})


def configure_spine(rec: Recorder, ax, which: str, spec: dict, second: bool = False) -> None:
    sides = {("x", False): "bottom", ("x", True): "top", ("y", False): "left", ("y", True): "right"}
    side = sides[(which, second)]
    if side not in ax.spines:
        return
    s = spec["spine"]
    if not s["visible"]:
        rec.call(ax, f"spines.{side}.set_visible", False)
    pos = s["position"]
    if pos == "zero":
        rec.call(ax, f"spines.{side}.set_position", ("data", 0.0))
    elif pos == "center":
        rec.call(ax, f"spines.{side}.set_position", ("axes", 0.5))
    elif isinstance(pos, dict) and pos:
        k = next(iter(pos))
        rec.call(ax, f"spines.{side}.set_position", (k, float(pos[k])))


def set_limits(rec: Recorder, ax, which: str, spec: dict, scale: str, notes: Notes, where: str) -> None:
    lo, hi = spec["min"], spec["max"]
    if scale == "log" or scale == "logit":
        if lo is not None and lo <= 0:
            notes.add("Log-Achse: untere Grenze muss positiv sein.", "Log axis: the lower limit must be positive.", where)
            lo = None
        if hi is not None and hi <= 0:
            notes.add("Log-Achse: obere Grenze muss positiv sein.", "Log axis: the upper limit must be positive.", where)
            hi = None
    if scale == "logit":
        for v, name in ((lo, "lo"), (hi, "hi")):
            if v is not None and not 0 < v < 1:
                notes.add("Logit-Achse: Grenzen zwischen 0 und 1.", "Logit axis: limits between 0 and 1.", where)
                if name == "lo":
                    lo = None
                else:
                    hi = None
    if lo is not None and hi is not None and lo == hi:
        notes.add("Achse: untere und obere Grenze sind gleich.", "Axis: the lower and upper limit are equal.", where)
        lo, hi = None, None
    setter = f"set_{which}lim"
    if lo is not None or hi is not None:
        rec.call(ax, setter, lo, hi)
    if spec["reverse"]:
        now = getattr(ax, f"get_{which}lim")()
        if now[0] < now[1]:
            rec.call(ax, setter, now[1], now[0])


def apply_axis(rec: Recorder, ax, which: str, spec: dict, lang: str, notes: Notes, where: str, fallback: str = "",
               unit: str = "", second: bool = False, label: bool = True) -> str:
    """Scale, limits, ticks, grid, spine and label of one axis. Returns the scale in use."""
    scale = set_scale(rec, ax, which, spec, notes, where)
    return finish_axis(rec, ax, which, spec, scale, lang, notes, where, fallback, unit, second, label)


def finish_axis(rec: Recorder, ax, which: str, spec: dict, scale: str, lang: str, notes: Notes, where: str, fallback: str = "",
                unit: str = "", second: bool = False, label: bool = True) -> str:
    """Everything after the scale: limits, ticks, grid, spine and label."""
    set_limits(rec, ax, which, spec, scale, notes, where)
    configure_ticks(rec, ax, which, spec, scale, lang, notes, where)
    configure_grid(rec, ax, which, spec)
    if which in ("x", "y"):
        configure_spine(rec, ax, which, spec, second)
    if label:
        text = axis_text(spec, fallback, unit)
        if text:
            rec.call(ax, f"set_{which}label", text)
    if not spec["visible"]:
        rec.call(ax, f"{which}axis.set_visible", False)
    return scale
