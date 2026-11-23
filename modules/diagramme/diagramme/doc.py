"""The plot document (`diagramme/1`): defaults, limits and the filter for raw settings.

A document may come from someone else, so everything in it is data. `normalise` returns a complete, clean copy: unknown
keys are dropped, missing keys take their defaults, numbers are clipped to the limits, raw settings (`rc`, `extra`) pass
the filter below. Opening an old or partial document therefore never fails. Nothing here runs code.
"""
from __future__ import annotations

import copy
import math
import re

from .messages import DiagError, Notes

SCHEMA = "diagramme/1"

LIMITS = {
    "tables": 40, "columns": 200, "rows": 200_000, "cells": 2_000_000, "panels": 36, "layers": 60, "layers_total": 240,
    "fits": 12, "notes": 120, "ops": 24, "grid": 12, "formula": 500, "text": 600, "grid_points": 250_000,
    "script": 200_000, "width_mm": (20.0, 1200.0), "height_mm": (20.0, 1200.0), "dpi": (50, 1200), "pixels": 60_000_000,
    "extra_list": 32, "extra_text": 200,
}

PANEL_KINDS = ("cartesian", "polar", "ternary", "3d")

LAYER_TYPES = (
    "line", "scatter", "step", "stem", "area", "band", "bar", "barh", "bar_stacked", "area_stacked", "hist", "ecdf",
    "kde", "box", "violin", "strip", "qq", "bubble", "cmap_scatter", "hexbin", "hist2d", "heatmap", "contour", "contourf",
    "quiver", "stream", "waterfall", "surface", "wireframe", "scatter3d", "polar_line", "polar_scatter", "ternary_line",
    "ternary_scatter", "pie", "function", "refline", "refband", "labels",
)
LAYERS_3D = ("surface", "wireframe", "scatter3d")
LAYERS_POLAR = ("polar_line", "polar_scatter")
LAYERS_TERNARY = ("ternary_line", "ternary_scatter")

OPS = ("normalise", "offset", "scale", "baseline", "smooth", "derivative", "integral", "sort", "downsample", "rolling",
       "group")
SCALES = ("linear", "log", "symlog", "logit", "sqrt", "reciprocal", "custom")
TICK_FORMATS = ("auto", "fixed", "scientific", "engineering", "percent", "printf")
NOTE_KINDS = ("text", "arrow", "line", "rect", "ellipse", "bracket", "value")
NOTE_COORDS = ("data", "axes", "figure")
LEGEND_LOCS = ("best", "upper right", "upper left", "lower left", "lower right", "right", "center left", "center right",
               "lower center", "upper center", "center", "below", "outside right", "outside top", "none")
SCRIPT_MODES = ("off", "after", "only")
FIT_MODELS = ("linear", "poly", "exp", "power", "log", "gauss", "lorentz", "pvoigt", "logistic", "arrhenius", "michaelis",
              "custom")
MARKERS = ("", "none", "o", "s", "^", "v", "<", ">", "D", "d", "p", "h", "H", "*", "+", "x", "X", ".", ",", "1", "2", "3", "4",
           "|", "_", "P", "8")
LINESTYLES = ("-", "--", ":", "-.", "none", "solid", "dashed", "dotted", "dashdot", "")

_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
_XKEY = re.compile(r"^[a-z_][a-z0-9_]{0,40}$")
_HATCH = re.compile(r"^[/\\|\-+xoO.*]{1,8}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")

# ------------------------------------------------------------------------------ raw settings
#  Only these groups of rcParams can be set. Whatever names a program, a path, a hook or code is refused even inside them.
RC_GROUPS = ("font.", "mathtext.", "axes.", "axes3d.", "xaxis.", "yaxis.", "xtick.", "ytick.", "grid.", "legend.", "lines.",
             "markers.", "patch.", "hatch.", "boxplot.", "errorbar.", "hist.", "scatter.", "image.", "contour.", "pcolor.",
             "pcolormesh.", "polaraxes.", "text.", "figure.", "savefig.", "date.", "svg.", "pdf.", "ps.")
_RC_REFUSED = re.compile(
    r"^(animation\..*|.*\.path|.*path\..*|path\..*|savefig\.directory|text\.usetex|text\.latex\..*|pgf\..*|ps\.usedistiller"
    r"|figure\.hooks|axes\.prop_cycle|.*prop_cycle.*|backend.*|interactive|toolbar|webagg\..*|tk\..*|macosx\..*|keymap\..*"
    r"|figure\.dpi|figure\.figsize|savefig\.dpi|savefig\.format|savefig\.bbox|image\.lut)$")
EXTRA_REFUSED = frozenset(("transform", "path_effects", "picker", "url", "clip_path", "agg_filter", "figure", "axes", "data",
                           "clip_box", "gid", "sketch_params", "snap", "in_layout", "contains"))
_EXTRA_BAD_WORD = re.compile(r"transform|callback|func|formatter|locator|hook|handler|path_effect")


def _plain(v, limit_list: int | None = None):
    """A number, short text, boolean or short list of these, or `...` (refused)."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v if math.isfinite(float(v)) else ...
    if isinstance(v, str):
        return v if len(v) <= LIMITS["extra_text"] else ...
    if isinstance(v, (list, tuple)) and limit_list is None:
        if len(v) > LIMITS["extra_list"]:
            return ...
        out = [_plain(x, 1) for x in v]
        return ... if any(x is ... for x in out) else out
    return ...


def rc_refused(key: str) -> bool:
    k = str(key)
    return bool(_RC_REFUSED.match(k)) or not k.startswith(RC_GROUPS) or not re.fullmatch(r"[A-Za-z0-9_.]{1,60}", k)


def filter_rc(raw, notes: Notes | None = None) -> dict:
    """Raw matplotlib settings that may be applied: known groups, plain values. Everything else is refused and named."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, v in list(raw.items())[:200]:
        val = _plain(v)
        if rc_refused(k) or val is ...:
            if notes is not None:
                notes.add(f"Einstellung „{str(k)[:60]}“ abgelehnt (nicht erlaubt).",
                          f"Setting “{str(k)[:60]}” refused (not allowed).", "rc")
            continue
        out[str(k)] = val
    return out


def extra_refused(key: str) -> bool:
    k = str(key)
    return k in EXTRA_REFUSED or not _XKEY.match(k) or bool(_EXTRA_BAD_WORD.search(k))


def filter_extra(raw, notes: Notes | None = None) -> dict:
    """Raw keyword arguments of a drawing call: plain values, and no key that takes an object or calls code."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, v in list(raw.items())[:60]:
        val = _plain(v)
        if extra_refused(k) or val is ...:
            if notes is not None:
                notes.add(f"Zusatzeinstellung „{str(k)[:60]}“ abgelehnt (nicht erlaubt).",
                          f"Extra setting “{str(k)[:60]}” refused (not allowed).", "extra")
            continue
        out[str(k)] = val
    return out


_PRINTF = re.compile(r"%(?P<flags>[-+ 0#]{0,4})(?P<width>\d{0,2})(?:\.(?P<prec>\d{1,2}))?(?P<conv>[eEfFgGd])")


def check_printf(pattern) -> str:
    """A tick format: text with exactly one conversion (e, E, f, F, g, G, d), `%%` for a percent sign. Never str.format."""
    s = str(pattern or "")
    bad = DiagError(f"Zahlenformat „{s[:40]}“ ungültig: genau ein Platzhalter wie %.2f, %g oder %d.",
                    f"Number format “{s[:40]}” is invalid: exactly one placeholder such as %.2f, %g or %d.")
    if not s or len(s) > 40 or any(ord(c) < 32 for c in s):
        raise bad
    rest, count, i = "", 0, 0
    while i < len(s):
        if s[i] != "%":
            rest += s[i]
            i += 1
            continue
        if s[i:i + 2] == "%%":
            i += 2
            continue
        m = _PRINTF.match(s, i)
        if not m:
            raise bad
        count += 1
        i = m.end()
    if count != 1:
        raise bad
    try:
        s % 1.5
    except (TypeError, ValueError, OverflowError):
        raise bad from None
    return s


# ------------------------------------------------------------------------------ small cleaners
def _txt(v, n: int | None = None) -> str:
    if v is None or isinstance(v, (dict, list)):
        return ""
    return str(v)[:n or LIMITS["text"]]


def _num(v, default=None, lo=None, hi=None):
    if v is None or isinstance(v, bool) or isinstance(v, (dict, list)):
        return default
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(x):
        return default
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def _int(v, default=0, lo=None, hi=None) -> int:
    x = _num(v, None)
    if x is None:
        return default
    x = int(x)
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def _bool(v, default=False) -> bool:
    return v if isinstance(v, bool) else default


def _opt(v, allowed, default):
    return v if isinstance(v, str) and v in allowed else default


def _key(v) -> str:
    s = str(v) if v not in (None, "") and not isinstance(v, (dict, list)) else ""
    return s if _KEY.match(s) else ""


def _fresh_id(raw, prefix: str, seen: set) -> str:
    s = str(raw) if raw not in (None, "") and not isinstance(raw, (dict, list)) else ""
    if not _ID.match(s) or s in seen:
        i = len(seen) + 1
        while f"{prefix}{i}" in seen:
            i += 1
        s = f"{prefix}{i}"
    seen.add(s)
    return s


def _dicts(v, limit: int) -> list:
    return [x for x in v[:limit] if isinstance(x, dict)] if isinstance(v, list) else []


def _is_color(v) -> bool:
    if not isinstance(v, str) or not v or len(v) > 40:
        return False
    from matplotlib.colors import is_color_like
    return bool(is_color_like(v))


def _cmap_names() -> set:
    import matplotlib
    return set(matplotlib.colormaps)


# ------------------------------------------------------------------------------ objects
STYLE_NUM = {"lw": (0, 20), "ms": (0, 60), "alpha": (0, 1), "zorder": (-100, 1000), "capsize": (0, 30), "elw": (0, 20),
             "mew": (0, 10), "size": (2, 72), "vmin": (None, None), "vmax": (None, None)}
STYLE_COLOR = ("color", "facecolor", "edgecolor", "ecolor")


def clean_style(raw) -> dict:
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, (lo, hi) in STYLE_NUM.items():
        x = _num(raw.get(k), None, lo, hi)
        if x is not None:
            out[k] = x
    for k in STYLE_COLOR:
        if _is_color(raw.get(k)):
            out[k] = raw[k]
    if raw.get("marker") in MARKERS:
        out["marker"] = raw["marker"]
    if raw.get("ls") in LINESTYLES:
        out["ls"] = raw["ls"]
    if isinstance(raw.get("cmap"), str) and raw["cmap"] in _cmap_names():
        out["cmap"] = raw["cmap"]
    if isinstance(raw.get("hatch"), str) and _HATCH.match(raw["hatch"]):
        out["hatch"] = raw["hatch"]
    for k in ("bold", "italic", "fill"):
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    return out


def clean_opts(raw) -> dict:
    """Settings of a layer type (bins, levels, ...): plain values under plain keys."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, v in list(raw.items())[:40]:
        val = _plain(v)
        if val is not ... and _XKEY.match(str(k)):
            out[str(k)] = val
    return out


def _err_axis(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    kind = _opt(raw.get("kind"), ("none", "const", "col", "asym", "u"), "none")
    out = {"kind": kind}
    if kind == "const":
        out["value"] = _num(raw.get("value"), 0.0, 0.0)
        out["relative"] = _bool(raw.get("relative"))
    elif kind == "col":
        out["col"] = _key(raw.get("col"))
    elif kind == "asym":
        out["minus"] = _key(raw.get("minus"))
        out["plus"] = _key(raw.get("plus"))
    return out


def _ops(raw, notes: Notes) -> list:
    out = []
    for o in _dicts(raw, LIMITS["ops"] + 1):
        if o.get("op") not in OPS:
            notes.add(f"Unbekannter Schritt „{_txt(o.get('op'), 30)}“ übersprungen.",
                      f"Unknown step “{_txt(o.get('op'), 30)}” skipped.", "ops")
            continue
        c = clean_opts(o)
        c["op"] = o["op"]
        out.append(c)
    if len(out) > LIMITS["ops"]:
        notes.add(f"Höchstens {LIMITS['ops']} Schritte je Ebene.", f"At most {LIMITS['ops']} steps per layer.", "ops")
        out = out[:LIMITS["ops"]]
    return out


def _layer(raw, seen: set, tables: dict, notes: Notes) -> dict | None:
    t = raw.get("type")
    if t not in LAYER_TYPES:
        notes.add(f"Unbekannte Diagrammart „{_txt(t, 30)}“ übersprungen.", f"Unknown plot type “{_txt(t, 30)}” skipped.",
                  "layer")
        return None
    on = raw.get("on")
    out = {
        "id": _fresh_id(raw.get("id"), "l", seen), "type": t, "table": _txt(raw.get("table"), 32),
        "x": _key(raw.get("x")), "y": _key(raw.get("y")), "y2": _key(raw.get("y2")), "z": _key(raw.get("z")),
        "u": _key(raw.get("u")), "v": _key(raw.get("v")), "ys": [k for k in map(_key, raw.get("ys") or []) if k][:60]
        if isinstance(raw.get("ys"), list) else [],
        "labels": _key(raw.get("labels")), "color_by": _key(raw.get("color_by")), "size_by": _key(raw.get("size_by")),
        "on": on if on in ("y", "y2", "x2", "x2y2") else "y",
        "where": _txt(raw.get("where"), LIMITS["formula"]), "formula": _txt(raw.get("formula"), LIMITS["formula"]),
        "ops": _ops(raw.get("ops"), notes),
        "err": {"x": _err_axis((raw.get("err") or {}).get("x") if isinstance(raw.get("err"), dict) else None),
                "y": _err_axis((raw.get("err") or {}).get("y") if isinstance(raw.get("err"), dict) else None)},
        "style": clean_style(raw.get("style")), "opts": clean_opts(raw.get("opts")),
        "label": _txt(raw.get("label"), 200), "hidden": _bool(raw.get("hidden")),
        "extra": filter_extra(raw.get("extra"), notes),
    }
    if out["table"] and out["table"] not in tables:
        notes.add(f"Ebene {out['id']}: Tabelle „{out['table']}“ fehlt.", f"Layer {out['id']}: table “{out['table']}” is missing.",
                  out["id"])
    return out


def _fit(raw, seen: set, notes: Notes) -> dict | None:
    if raw.get("model") not in FIT_MODELS:
        notes.add(f"Unbekanntes Modell „{_txt(raw.get('model'), 30)}“ übersprungen.",
                  f"Unknown model “{_txt(raw.get('model'), 30)}” skipped.", "fit")
        return None

    def named(v, lo=None):
        out = {}
        if isinstance(v, dict):
            for k, x in list(v.items())[:24]:
                n = _num(x)
                if _KEY.match(str(k)) and n is not None:
                    out[str(k)] = n
        return out

    bounds = {}
    if isinstance(raw.get("bounds"), dict):
        for k, v in list(raw["bounds"].items())[:24]:
            if _KEY.match(str(k)) and isinstance(v, (list, tuple)) and len(v) == 2:
                bounds[str(k)] = [_num(v[0]), _num(v[1])]
    rng = raw.get("range") if isinstance(raw.get("range"), (list, tuple)) and len(raw.get("range")) == 2 else [None, None]
    band = raw.get("band") if isinstance(raw.get("band"), dict) else {}
    pars = raw.get("params") if isinstance(raw.get("params"), list) else []
    return {
        "id": _fresh_id(raw.get("id"), "f", seen), "layer": _txt(raw.get("layer"), 32), "model": raw["model"],
        "degree": _int(raw.get("degree"), 2, 1, 9), "formula": _txt(raw.get("formula"), LIMITS["formula"]),
        "params": [str(p) for p in pars[:16] if _KEY.match(str(p))],
        "start": named(raw.get("start")), "fixed": named(raw.get("fixed")), "bounds": bounds,
        "range": [_num(rng[0]), _num(rng[1])],
        "omit": sorted({_int(i, -1, 0) for i in (raw.get("omit") or [])[:20000]} - {-1}) if isinstance(raw.get("omit"), list) else [],
        "weight": _opt(raw.get("weight"), ("auto", "none", "y"), "auto"),
        "sigma": _opt(raw.get("sigma"), ("absolute", "relative"), "absolute"),
        "band": {"conf": _bool(band.get("conf"), True), "pred": _bool(band.get("pred")),
                 "level": _num(band.get("level"), 0.95, 0.5, 0.999)},
        "residuals": _bool(raw.get("residuals")), "style": clean_style(raw.get("style")),
        "label": _txt(raw.get("label"), 200), "hidden": _bool(raw.get("hidden")),
        "show_eq": _bool(raw.get("show_eq")), "n_curve": _int(raw.get("n_curve"), 400, 20, 4000),
    }


def _note(raw, seen: set) -> dict | None:
    k = raw.get("kind")
    if k not in NOTE_KINDS:
        return None
    return {"id": _fresh_id(raw.get("id"), "n", seen), "kind": k, "coords": _opt(raw.get("coords"), NOTE_COORDS, "data"),
            "x": _num(raw.get("x"), 0.0), "y": _num(raw.get("y"), 0.0), "x2": _num(raw.get("x2")), "y2": _num(raw.get("y2")),
            "text": _txt(raw.get("text"), LIMITS["text"]), "value": _num(raw.get("value")), "unit": _txt(raw.get("unit"), 30),
            "digits": _int(raw.get("digits"), 3, 0, 12), "style": clean_style(raw.get("style")),
            "ha": _opt(raw.get("ha"), ("left", "center", "right"), "left"),
            "va": _opt(raw.get("va"), ("top", "center", "bottom", "baseline"), "center"),
            "rotation": _num(raw.get("rotation"), 0.0, -360, 360), "hidden": _bool(raw.get("hidden")),
            "on": raw.get("on") if raw.get("on") in ("y", "y2", "x2", "x2y2") else "y",
            "extra": filter_extra(raw.get("extra"))}


def _axis(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    t = raw.get("ticks") if isinstance(raw.get("ticks"), dict) else {}
    g = raw.get("grid") if isinstance(raw.get("grid"), dict) else {"major": raw.get("grid")}
    s = raw.get("spine") if isinstance(raw.get("spine"), dict) else {}
    so = raw.get("scale_opts") if isinstance(raw.get("scale_opts"), dict) else {}
    br = raw.get("break") if isinstance(raw.get("break"), dict) else {}
    sec = raw.get("secondary") if isinstance(raw.get("secondary"), dict) else {}
    vals = t.get("values") if isinstance(t.get("values"), list) else []
    labs = t.get("labels") if isinstance(t.get("labels"), list) else []
    fmt = _opt(t.get("format"), TICK_FORMATS, "auto")
    pattern = _txt(t.get("pattern"), 40)
    if fmt == "printf":
        try:
            check_printf(pattern)
        except DiagError:
            fmt, pattern = "auto", ""
    pos = s.get("position")
    if isinstance(pos, dict):
        pos = {k: _num(pos.get(k)) for k in ("data", "axes", "outward") if _num(pos.get(k)) is not None}
    elif pos not in ("zero", "center", None):
        pos = None
    return {
        "label": _txt(raw.get("label"), 200), "unit": _txt(raw.get("unit"), 40), "auto_label": _bool(raw.get("auto_label"), True),
        "min": _num(raw.get("min")), "max": _num(raw.get("max")), "reverse": _bool(raw.get("reverse")),
        "scale": _opt(raw.get("scale"), SCALES, "linear"),
        "scale_opts": {"base": _num(so.get("base"), 10.0, 1.01, 1000.0), "linthresh": _num(so.get("linthresh"), 1.0, 1e-300),
                       "forward": _txt(so.get("forward"), LIMITS["formula"]), "inverse": _txt(so.get("inverse"), LIMITS["formula"])},
        "ticks": {"step": _num(t.get("step"), None, 0.0), "count": _int(t.get("count"), 0, 0, 40), "minor": _int(t.get("minor"), 0, 0, 20),
                  "format": fmt, "decimals": _int(t.get("decimals"), 2, 0, 12), "pattern": pattern,
                  "values": [x for x in (_num(v) for v in vals[:200]) if x is not None],
                  "labels": [_txt(v, 60) for v in labs[:200]], "rotation": _num(t.get("rotation"), 0.0, -180, 180),
                  "direction": _opt(t.get("direction"), ("in", "out", "inout"), "")},
        "grid": {"major": _bool(g.get("major")), "minor": _bool(g.get("minor")), "color": g.get("color") if _is_color(g.get("color")) else "",
                 "lw": _num(g.get("lw"), None, 0, 10), "ls": g.get("ls") if g.get("ls") in LINESTYLES else "",
                 "alpha": _num(g.get("alpha"), None, 0, 1)},
        "spine": {"visible": _bool(s.get("visible"), True), "position": pos},
        "break": {"from": _num(br.get("from")), "to": _num(br.get("to")), "ratio": _num(br.get("ratio"), 1.0, 0.1, 10.0)},
        "secondary": {"forward": _txt(sec.get("forward"), LIMITS["formula"]), "inverse": _txt(sec.get("inverse"), LIMITS["formula"])},
        "visible": _bool(raw.get("visible"), True),
    }


def _panel(raw, ids: dict, tables: dict, grid: dict, notes: Notes, count: list) -> dict:
    at = raw.get("at") if isinstance(raw.get("at"), dict) else {}
    r = _int(at.get("row"), 0, 0, grid["rows"] - 1)
    c = _int(at.get("col"), 0, 0, grid["cols"] - 1)
    ins = raw.get("inset") if isinstance(raw.get("inset"), dict) else None
    axes = raw.get("axes") if isinstance(raw.get("axes"), dict) else {}
    lg = raw.get("legend") if isinstance(raw.get("legend"), dict) else {}
    sh = raw.get("share") if isinstance(raw.get("share"), dict) else {}
    view = raw.get("view") if isinstance(raw.get("view"), dict) else {}
    layers = []
    for lr in _dicts(raw.get("layers"), LIMITS["layers"]):
        if count[0] >= LIMITS["layers_total"]:
            notes.add(f"Höchstens {LIMITS['layers_total']} Ebenen je Abbildung.",
                      f"At most {LIMITS['layers_total']} layers per figure.", "layer")
            break
        one = _layer(lr, ids["l"], tables, notes)
        if one:
            layers.append(one)
            count[0] += 1
    return {
        "id": _fresh_id(raw.get("id"), "p", ids["p"]), "kind": _opt(raw.get("kind"), PANEL_KINDS, "cartesian"),
        "at": {"row": r, "col": c, "rowspan": _int(at.get("rowspan"), 1, 1, grid["rows"] - r),
               "colspan": _int(at.get("colspan"), 1, 1, grid["cols"] - c)},
        "inset": None if ins is None else {"of": _txt(ins.get("of"), 32), "x": _num(ins.get("x"), 0.58, -0.5, 1.5),
                                           "y": _num(ins.get("y"), 0.58, -0.5, 1.5), "w": _num(ins.get("w"), 0.36, 0.05, 1.0),
                                           "h": _num(ins.get("h"), 0.36, 0.05, 1.0)},
        "title": _txt(raw.get("title"), 200),
        "axes": {"x": _axis(axes.get("x")), "y": _axis(axes.get("y")),
                 "x2": None if not isinstance(axes.get("x2"), dict) else _axis(axes["x2"]),
                 "y2": None if not isinstance(axes.get("y2"), dict) else _axis(axes["y2"]),
                 "z": None if not isinstance(axes.get("z"), dict) else _axis(axes["z"])},
        "layers": layers,
        "fits": [f for f in (_fit(x, ids["f"], notes) for x in _dicts(raw.get("fits"), LIMITS["fits"])) if f],
        "notes": [n for n in (_note(x, ids["n"]) for x in _dicts(raw.get("notes"), LIMITS["notes"])) if n],
        "legend": {"show": _bool(lg.get("show"), True), "loc": _opt(lg.get("loc"), LEGEND_LOCS, "best"),
                   "ncol": _int(lg.get("ncol"), 1, 0, 12), "title": _txt(lg.get("title"), 120),
                   "frame": _bool(lg.get("frame"), False), "size": _num(lg.get("size"), None, 4, 40),
                   "extra": filter_extra(lg.get("extra"), notes)},
        "share": {"x": _txt(sh.get("x"), 32), "y": _txt(sh.get("y"), 32)},
        "view": {"elev": _num(view.get("elev"), 25.0, -90, 90), "azim": _num(view.get("azim"), -60.0, -360, 360)},
        "aspect": _opt(raw.get("aspect"), ("auto", "equal"), "auto"),
    }


def _column(raw, seen: set, keep_values: bool, row_cap: int, notes: Notes) -> dict | None:
    k = _key(raw.get("key"))
    if not k or k in seen:
        return None
    seen.add(k)
    dtype = "text" if raw.get("dtype") == "text" else "number"
    c = {"key": k, "name": _txt(raw.get("name"), 120) or k, "unit": _txt(raw.get("unit"), 40), "dtype": dtype,
         "u": _key(raw.get("u")) or None, "formula": _txt(raw.get("formula"), LIMITS["formula"]) or None}
    if keep_values and isinstance(raw.get("values"), list):
        vals = raw["values"]
        if len(vals) > row_cap:
            notes.add(f"Spalte {k}: auf {row_cap} Zeilen gekürzt.", f"Column {k}: cut to {row_cap} rows.", "table")
            vals = vals[:row_cap]
        if dtype == "number":
            c["values"] = [None if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(float(v))
                           else v for v in vals]
        else:
            c["values"] = ["" if v is None else str(v)[:200] for v in vals]
    return c


def _source(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    t = _opt(raw.get("type"), ("inline", "dataset", "module"), "inline")
    out = {"type": t}
    if t == "dataset":
        out.update(dataset=_txt(raw.get("dataset"), 40), mode=_opt(raw.get("mode"), ("live", "pin"), "live"),
                   version=_int(raw.get("version"), 0, 0) or None)
    elif t == "module":
        out.update(module=_txt(raw.get("module"), 40), env=_txt(raw.get("env"), 60), piece=_txt(raw.get("piece"), 120))
    return out


def _table(raw, seen: set, notes: Notes, cells: list) -> dict:
    src = _source(raw.get("source"))
    keep = src["type"] != "dataset"
    ckeys: set = set()
    cols = []
    for c in _dicts(raw.get("columns"), LIMITS["columns"]):
        col = _column(c, ckeys, keep, LIMITS["rows"], notes)
        if col is None:
            continue
        n = len(col.get("values") or [])
        if cells[0] + n > LIMITS["cells"]:
            notes.add(f"Zu viele Zellen: höchstens {LIMITS['cells']} je Dokument.",
                      f"Too many cells: at most {LIMITS['cells']} per document.", "table")
            col.pop("values", None)
        else:
            cells[0] += n
        cols.append(col)
    derived = []
    for d in _dicts(raw.get("derived"), LIMITS["columns"]):
        k = _key(d.get("key"))
        if not k or k in ckeys:
            continue
        ckeys.add(k)
        derived.append({"key": k, "name": _txt(d.get("name"), 120) or k, "unit": _txt(d.get("unit"), 40),
                        "formula": _txt(d.get("formula"), LIMITS["formula"])})
    return {"id": _fresh_id(raw.get("id"), "t", seen), "name": _txt(raw.get("name"), 160), "source": src, "columns": cols,
            "derived": derived}


def _figure(raw, notes: Notes) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    g = raw.get("grid") if isinstance(raw.get("grid"), dict) else {}
    st = raw.get("style") if isinstance(raw.get("style"), dict) else {}
    rows, cols = _int(g.get("rows"), 1, 1, LIMITS["grid"]), _int(g.get("cols"), 1, 1, LIMITS["grid"])

    def ratios(v, n):
        vals = [_num(x, 1.0, 0.05, 50.0) for x in v][:n] if isinstance(v, list) else []
        return vals + [1.0] * (n - len(vals))

    pal = st.get("palette")
    if isinstance(pal, list):
        pal = [c for c in pal[:24] if _is_color(c)] or "folio"
    elif not isinstance(pal, str) or not re.fullmatch(r"[a-z0-9-]{1,30}", pal):
        pal = "folio"
    font = st.get("font") if isinstance(st.get("font"), str) and re.fullmatch(r"[\w .&'+,()-]{1,80}", st["font"]) else "serif"
    return {
        "width_mm": _num(raw.get("width_mm"), 160.0, *LIMITS["width_mm"]),
        "height_mm": _num(raw.get("height_mm"), 100.0, *LIMITS["height_mm"]),
        "dpi": _int(raw.get("dpi"), 300, *LIMITS["dpi"]),
        "grid": {"rows": rows, "cols": cols, "width_ratios": ratios(g.get("width_ratios"), cols),
                 "height_ratios": ratios(g.get("height_ratios"), rows), "wspace": _num(g.get("wspace"), None, 0.0, 2.0),
                 "hspace": _num(g.get("hspace"), None, 0.0, 2.0)},
        "letters": _bool(raw.get("letters")),
        "style": {"preset": _txt(st.get("preset"), 30) or "report", "font": font, "font_pt": _num(st.get("font_pt"), 9.0, 4.0, 40.0),
                  "palette": pal, "rc": filter_rc(st.get("rc"), notes)},
    }


def normalise(raw, notes: Notes | None = None) -> dict:
    """A complete, clean copy of a document. Raises only for what is not a document at all."""
    notes = notes if notes is not None else Notes()
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise DiagError("Das Dokument muss ein JSON-Objekt sein.", "The document must be a JSON object.")
    schema = raw.get("schema")
    if isinstance(schema, str) and schema.startswith("diagramme/") and schema != SCHEMA:
        notes.add(f"Dokument aus einer anderen Version ({schema[:30]}); unbekannte Teile werden ignoriert.",
                  f"Document from another version ({schema[:30]}); unknown parts are ignored.", "schema")
    cells = [0]
    seen: set = set()
    tables = [_table(t, seen, notes, cells) for t in _dicts(raw.get("tables"), LIMITS["tables"])]
    tmap = {t["id"]: t for t in tables}
    fig = _figure(raw.get("figure"), notes)
    ids = {"p": set(), "l": set(), "f": set(), "n": set()}
    count = [0]
    panels = [_panel(p, ids, tmap, fig["grid"], notes, count) for p in _dicts(raw.get("panels"), LIMITS["panels"])]
    if not panels:
        panels = [_panel({}, ids, tmap, fig["grid"], notes, count)]
    sc = raw.get("script") if isinstance(raw.get("script"), dict) else {}
    code = sc.get("code") if isinstance(sc.get("code"), str) else ""
    mode = _opt(sc.get("mode"), SCRIPT_MODES, "off")
    if len(code) > LIMITS["script"]:
        notes.add(f"Skript länger als {LIMITS['script']} Zeichen: abgeschaltet.",
                  f"Script longer than {LIMITS['script']} characters: switched off.", "script")
        code, mode = "", "off"
    return {"schema": SCHEMA, "title": _txt(raw.get("title"), 160), "tables": tables, "figure": fig, "panels": panels,
            "script": {"mode": mode, "code": code}}


def strip_data(doc: dict) -> dict:
    """The template: the document without any table values and without its script."""
    d = copy.deepcopy(doc)
    for t in d["tables"]:
        for c in t["columns"]:
            c.pop("values", None)
        if t["source"].get("type") == "module":
            t["source"] = {"type": "inline"}
    d["script"] = {"mode": "off", "code": ""}
    return d


def find_layer(doc: dict, layer_id: str):
    for p in doc["panels"]:
        for lr in p["layers"]:
            if lr["id"] == layer_id:
                return p, lr
    return None, None
