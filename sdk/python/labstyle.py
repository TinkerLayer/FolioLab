"""Figure styles for report figures.

A *style spec* changes how a module's matplotlib figure looks without touching the module: the figure is drawn as
usual, then ``apply(fig, spec)`` adjusts size, fonts, colours, line widths, legend, axis labels, ranges, ticks, title
and grid, and can hide series. ``labbundle.Bundle`` applies the spec of a figure id when the bundle's request carries
``styles: {figure id: spec}`` (the hub sends it for a styled fork of a figure, see docs/MODULES.md).

Spec (every key optional)::

    {"preset": "elsevier-1",           # journal preset, its values are defaults for the keys below
     "width_mm": 90, "aspect": 0.7,    # figure width and height/width
     "font": "serif" | "sans", "font_size": 8,
     "line_width": 1.0,                # all data lines (series may override)
     "palette": ["#1b6ca8", ...],      # colours in series order
     "series": {"<legend label>": {"color": "#c00", "lw": 1.5, "ls": "--", "hidden": true, "label": "new name"}},
     "legend": {"show": true, "loc": "best", "frame": false},
     "title": "…" | "",                # "" removes the title
     "axes": [{"xlabel": "…", "ylabel": "…", "xlim": [0, 10], "ylim": [null, 5], "xscale": "log",
               "grid": true, "xticks": 5, "yticks": 4}],  # per axes, in order; one entry for a single plot
     "elements": {"<key>": {"hidden": true, "color": "#c00", "lw": 1, "ls": "--", "alpha": 0.5,
                            "size": 6, "bold": true, "text": "…", "label": "…"}},   # any drawn element, keys from describe()
     "colors": {"background": "#fff", "plot": "#fafafa", "axes": "#333", "ticks": "#333", "grid": "#ddd",
                "text": "#111"},
     "crop": [0.0, 0.05, 0.1, 0.0],    # cut off left, top, right, bottom (share of the figure; labbundle saves it)
     "groups": {"annotations": {"color": "#333", "size": 7, "bold": false, "hidden": false},
                "lines": {"lw": 1.2, "ls": "--", "alpha": 0.8, "color": "#000"}, ...},
     "parts": {"envelope": {"hidden": true}}}   # parts the module declared (labbundle add_figure parts=)

Groups (``GROUPS``) edit every element of a kind at once: ``axis_labels``, ``tick_labels``, ``series_names`` (legend
entries), ``annotations`` (texts and value labels in the plot), ``lines``, ``markers`` and ``areas`` (bands, bars,
shapes). An entry in ``elements`` overrides its group for that one element (``"hidden": false`` shows it although its
group is hidden).

Parts are what a figure shows in the module's own terms (the envelope, a reference curve, the field of a group, the
markers of an evaluation): the module marks the artists of a part with ``mark(artists, "envelope")`` (or labbundle
matches them by key) and declares the part with its citations, methods steps and caption fragment. ``"parts"`` hides a
whole part; it sits between groups and elements (an element's own entry still wins). ``shown_parts`` tells which parts
are still visible after ``apply``, so the caption, citations and methods text can follow what is shown.

``font`` is "serif", "sans", "cm" (Computer Modern, as LaTeX) or the name of any installed font (``font_names()``); a
font that is missing where the module runs falls back to DejaVu Sans with a note.

Element keys (``describe()["elements"]``) are per axes ``<i>.<kind><n>`` for unnamed elements in drawing order
(``0.line2``, ``1.text0``, ``0.patch1``, ``0.bars0``) and ``<i>.<kind>:<legend label>`` for named ones, with the
numbers of the label replaced by ``#`` (``0.line:Maximum: #,# N``) and ``~1``, ``~2`` for repeated labels; ``f.text<n>``
for figure texts. Named keys survive a refresh with other data; numbered ones count in drawing order, so a module that
draws a different number of helper lines on new data shifts them.

Values are checked and clipped; unknown keys are ignored, so a spec from a newer version does not break an older
module."""
from __future__ import annotations

import re

# Journal presets: column widths and font sizes from the author guidelines (rounded; check the current guide of the
# journal before submission).
PRESETS = {
    "standard": {"label": "Standard (module)", "label_en": "Standard (module)"},
    "elsevier-1": {"label": "Elsevier, 1 Spalte (90 mm)", "label_en": "Elsevier, single column (90 mm)",
                   "width_mm": 90, "font": "sans", "font_size": 7, "line_width": 1.0},
    "elsevier-2": {"label": "Elsevier, 2 Spalten (190 mm)", "label_en": "Elsevier, double column (190 mm)",
                   "width_mm": 190, "font": "sans", "font_size": 8, "line_width": 1.0},
    "springer-1": {"label": "Springer, 1 Spalte (84 mm)", "label_en": "Springer, single column (84 mm)",
                   "width_mm": 84, "font": "sans", "font_size": 8, "line_width": 1.0},
    "springer-2": {"label": "Springer, 2 Spalten (174 mm)", "label_en": "Springer, double column (174 mm)",
                   "width_mm": 174, "font": "sans", "font_size": 8, "line_width": 1.0},
    "ieee-1": {"label": "IEEE, 1 Spalte (88 mm)", "label_en": "IEEE, single column (88 mm)",
               "width_mm": 88.9, "font": "serif", "font_size": 8, "line_width": 1.0},
    "ieee-2": {"label": "IEEE, 2 Spalten (181 mm)", "label_en": "IEEE, double column (181 mm)",
               "width_mm": 181, "font": "serif", "font_size": 8, "line_width": 1.0},
    "acs-1": {"label": "ACS, 1 Spalte (82,5 mm)", "label_en": "ACS, single column (82.5 mm)",
              "width_mm": 82.5, "font": "sans", "font_size": 7, "line_width": 1.0},
    "nature-1": {"label": "Nature, 1 Spalte (89 mm)", "label_en": "Nature, single column (89 mm)",
                 "width_mm": 89, "font": "sans", "font_size": 7, "line_width": 0.8},
    "nature-2": {"label": "Nature, 2 Spalten (183 mm)", "label_en": "Nature, double column (183 mm)",
                 "width_mm": 183, "font": "sans", "font_size": 7, "line_width": 0.8},
    "thesis": {"label": "Abschlussarbeit (150 mm, 10 pt)", "label_en": "Thesis (150 mm, 10 pt)",
               "width_mm": 150, "font": "serif", "font_size": 10, "line_width": 1.2},
    "slides": {"label": "Folien (gross)", "label_en": "Slides (large)", "width_mm": 240, "aspect": 0.56,
               "font": "sans", "font_size": 14, "line_width": 2.0},
}

# colour-blind safe palettes (Okabe & Ito 2008; Tol 2021 "bright")
PALETTES = {
    "okabe-ito": ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"],
    "tol-bright": ["#4477AA", "#EE6677", "#228833", "#CCBB44", "#66CCEE", "#AA3377", "#BBBBBB"],
    "grey": ["#000000", "#555555", "#888888", "#aaaaaa"],
}

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$|^#[0-9a-fA-F]{3}$|^[a-z]{3,20}$")
_LS = {"-", "--", ":", "-.", "solid", "dashed", "dotted", "dashdot"}
_LOC = {"best", "upper right", "upper left", "lower left", "lower right", "right", "center left", "center right",
        "lower center", "upper center", "center", "outside", "below"}
_FONT = re.compile(r"^[\w .&'+,()-]{1,80}$")
_KEY = re.compile(r"^(?:\d{1,2}|f)\.[a-z]+(?:\d{1,4}|:.{1,120})$", re.S)
COLOR_KEYS = ("background", "plot", "axes", "ticks", "grid", "text")
PART_ATTR = "_labpart"             # attribute on an artist: the id of the part it belongs to
STABLE_ATTR = "_labstable"         # attribute on an artist of a part drawn on demand: its key counts within the part
_PART = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,59}$")
# groups by kind (CS-02) and what each can change
GROUPS = {
    "axis_labels": ("color", "size", "bold", "hidden"),
    "tick_labels": ("color", "size", "hidden"),
    "series_names": ("color", "size", "bold"),
    "annotations": ("color", "size", "bold", "hidden"),
    "lines": ("color", "lw", "ls", "alpha", "hidden"),
    "markers": ("color", "size", "alpha", "hidden"),
    "areas": ("color", "alpha", "hidden"),
}

_FONTS = None


def font_names() -> list:
    """Installed fonts matplotlib can embed in a PDF (TrueType), sorted; "cm" stands for Computer Modern."""
    global _FONTS
    if _FONTS is None:
        try:
            from matplotlib import font_manager as fm
            _FONTS = sorted({f.name for f in fm.fontManager.ttflist if str(f.fname).lower().endswith((".ttf", ".ttc"))},
                            key=str.lower)
        except Exception:
            _FONTS = []
    return _FONTS


def _family(name):
    """Font family list for a spec font, plus a note when it had to fall back."""
    # DejaVu ships with matplotlib, so it is always found first. No named fallbacks after it: matplotlib logs
    # "findfont: Font family … not found" for every listed font that is missing (Arial, Times New Roman on Linux).
    if name == "serif":
        return ["DejaVu Serif", "serif"], None
    if name == "sans":
        return ["DejaVu Sans", "sans-serif"], None
    if name == "cm":
        return ["cmr10", "DejaVu Serif"], None      # glyphs cmr10 lacks (minus, °) come from DejaVu
    if name in font_names():
        return [name, "DejaVu Sans"], None
    return ["DejaVu Sans"], f"Font “{name}” is not installed where the module runs; DejaVu Sans is used."


def _num(v, lo, hi, default=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if x != x:
        return default
    return min(hi, max(lo, x))


def _txt(v, n=200):
    return None if v is None else str(v)[:n]


def _clean_part_choice(prt) -> dict:
    """{part id: {"hidden": bool}}: true switches a part off, false switches on one the module leaves off."""
    if not isinstance(prt, dict):
        return {}
    return {str(k): {"hidden": d["hidden"]} for k, d in list(prt.items())[:120]
            if isinstance(d, dict) and isinstance(d.get("hidden"), bool) and _PART.match(str(k))}


def _clean_option_choice(opts) -> dict:
    """{option id: value} of a figure's options (labcompose); the module checks the value against its choices."""
    if not isinstance(opts, dict):
        return {}
    return {str(k): str(v)[:600] for k, v in list(opts.items())[:20]   # long enough for a list of points left out
            if _PART.match(str(k)) and isinstance(v, (str, int, float)) and not isinstance(v, bool)}


def clean(spec) -> dict:
    """A spec reduced to known keys with checked values (what is stored and applied)."""
    if not isinstance(spec, dict):
        return {}
    out = {}
    p = spec.get("preset")
    if isinstance(p, str) and p in PRESETS:
        out["preset"] = p
    for k, lo, hi in (("width_mm", 30, 400), ("aspect", 0.2, 2.5), ("font_size", 4, 30), ("line_width", 0.1, 8)):
        v = _num(spec.get(k), lo, hi)
        if v is not None:
            out[k] = v
    if isinstance(spec.get("font"), str) and _FONT.match(spec["font"]):
        out["font"] = spec["font"]
    pal = spec.get("palette")
    if isinstance(pal, str) and pal in PALETTES:
        out["palette"] = pal
    elif isinstance(pal, list):
        cols = [c for c in pal[:20] if isinstance(c, str) and _COLOR.match(c)]
        if cols:
            out["palette"] = cols
    ser = spec.get("series")
    if isinstance(ser, dict):
        s2 = {}
        for name, d in list(ser.items())[:60]:
            if not isinstance(d, dict):
                continue
            e = {}
            if isinstance(d.get("color"), str) and _COLOR.match(d["color"]):
                e["color"] = d["color"]
            lw = _num(d.get("lw"), 0.1, 8)
            if lw is not None:
                e["lw"] = lw
            if d.get("ls") in _LS:
                e["ls"] = d["ls"]
            if d.get("hidden"):
                e["hidden"] = True
            if d.get("label") is not None:
                e["label"] = _txt(d["label"], 120)
            if e:
                s2[str(name)[:120]] = e
        if s2:
            out["series"] = s2
    lg = spec.get("legend")
    if isinstance(lg, dict):
        e = {}
        if "show" in lg:
            e["show"] = bool(lg["show"])
        if lg.get("loc") in _LOC:
            e["loc"] = lg["loc"]
        if "frame" in lg:
            e["frame"] = bool(lg["frame"])
        nc = _num(lg.get("ncol"), 1, 6)
        if nc is not None:
            e["ncol"] = int(nc)
        if isinstance(lg.get("at"), dict):           # dragged by hand: per axes the top left corner, in axes shares,
            at = {}                                  # or "below" when it was dropped under the x axis
            for k, v in list(lg["at"].items())[:12]:
                if str(k).isdigit() and v == "below":
                    at[str(int(k))] = "below"
                elif str(k).isdigit() and isinstance(v, (list, tuple)) and len(v) == 2:
                    x, y = _num(v[0], -1.5, 2.5), _num(v[1], -1.5, 2.5)
                    if x is not None and y is not None:
                        at[str(int(k))] = [round(x, 4), round(y, 4)]
            if at:
                e["at"] = at
        if e:
            out["legend"] = e
    if spec.get("title") is not None:
        out["title"] = _txt(spec["title"], 200)
    axs = spec.get("axes")
    if isinstance(axs, list):
        a2 = []
        for d in axs[:12]:
            e = {}
            if isinstance(d, dict):
                for k in ("xlabel", "ylabel"):
                    if d.get(k) is not None:
                        e[k] = _txt(d[k], 160)
                for k in ("xlim", "ylim"):
                    v = d.get(k)
                    if isinstance(v, list) and len(v) == 2:
                        lim = [_num(v[0], -1e300, 1e300), _num(v[1], -1e300, 1e300)]
                        if any(x is not None for x in lim):
                            e[k] = lim
                for k in ("xscale", "yscale"):
                    if d.get(k) in ("linear", "log"):
                        e[k] = d[k]
                if "grid" in d:
                    e["grid"] = bool(d["grid"])
                for k in ("xticks", "yticks"):
                    v = _num(d.get(k), 2, 20)
                    if v is not None:
                        e[k] = int(v)
            a2.append(e)
        if any(a2):
            out["axes"] = a2
    els = spec.get("elements")
    if isinstance(els, dict):
        e2 = {}
        for key, d in list(els.items())[:400]:
            if not isinstance(d, dict) or not isinstance(key, str) or not _KEY.match(key):
                continue
            e = {}
            if isinstance(d.get("color"), str) and _COLOR.match(d["color"]):
                e["color"] = d["color"]
            for k, lo, hi in (("lw", 0, 8), ("alpha", 0, 1), ("size", 1, 40)):
                v = _num(d.get(k), lo, hi)
                if v is not None:
                    e[k] = v
            if d.get("ls") in _LS:
                e["ls"] = d["ls"]
            if d.get("hidden"):
                e["hidden"] = True
            elif d.get("hidden") is False:
                e["hidden"] = False         # shown although its group is hidden
            if isinstance(d.get("bold"), bool):
                e["bold"] = d["bold"]
            for k, n in (("text", 300), ("label", 120)):
                if d.get(k) is not None:
                    e[k] = _txt(d[k], n)
            if e:
                e2[key] = e
        if e2:
            out["elements"] = e2
    grp = spec.get("groups")
    if isinstance(grp, dict):
        g2 = {}
        for name, props in GROUPS.items():
            d = grp.get(name)
            if not isinstance(d, dict):
                continue
            e = {}
            if "color" in props and isinstance(d.get("color"), str) and _COLOR.match(d["color"]):
                e["color"] = d["color"]
            for k, lo, hi in (("lw", 0, 8), ("alpha", 0, 1), ("size", 1, 40)):
                if k in props:
                    v = _num(d.get(k), lo, hi)
                    if v is not None:
                        e[k] = v
            if "ls" in props and d.get("ls") in _LS:
                e["ls"] = d["ls"]
            if "bold" in props and "bold" in d:
                e["bold"] = bool(d["bold"])
            if "hidden" in props and d.get("hidden"):
                e["hidden"] = True
            if e:
                g2[name] = e
        if g2:
            out["groups"] = g2
    p2 = _clean_part_choice(spec.get("parts"))
    if p2:
        out["parts"] = p2
    opts = _clean_option_choice(spec.get("options"))
    if opts:
        out["options"] = opts
    if isinstance(spec.get("spread"), bool):
        out["spread"] = spec["spread"]
    cb = spec.get("combine")
    if isinstance(cb, dict) and isinstance(cb.get("figure"), str) and _PART.match(cb["figure"]):
        e = {"figure": cb["figure"], "layout": "stack" if cb.get("layout") == "stack" else "side"}
        ratio = _num(cb.get("ratio"), 0.25, 4)
        if ratio is not None:
            e["ratio"] = ratio
        if "letters" in cb:
            e["letters"] = bool(cb["letters"])
        p3 = _clean_part_choice(cb.get("parts"))
        if p3:
            e["parts"] = p3
        o3 = _clean_option_choice(cb.get("options"))
        if o3:
            e["options"] = o3
        out["combine"] = e
    if isinstance(spec.get("overlays"), list):       # reference curves (laboverlay)
        import laboverlay
        curves = laboverlay.clean(spec["overlays"])
        if curves:
            out["overlays"] = curves
    cols = spec.get("colors")
    if isinstance(cols, dict):
        c2 = {k: cols[k] for k in COLOR_KEYS if isinstance(cols.get(k), str) and _COLOR.match(cols[k])}
        if c2:
            out["colors"] = c2
    crop = spec.get("crop")
    if isinstance(crop, list) and len(crop) == 4:
        c = [_num(v, 0, 0.45, 0.0) for v in crop]
        if any(c):
            out["crop"] = [round(v, 4) for v in c]
    return out


def resolved(spec) -> dict:
    """Spec with the preset's values as defaults."""
    s = clean(spec)
    base = {k: v for k, v in PRESETS.get(s.get("preset") or "", {}).items() if not k.startswith("label")}
    return {**base, **s}


def _data_artists(ax):
    """Lines and collections of an axes that carry data (with their legend label)."""
    out = []
    for ln in ax.get_lines():
        out.append(ln)
    for c in ax.collections:
        out.append(c)
    return out


def _plain(s, n=80):
    s = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", str(s or ""))
    s = re.sub(r"[{}$\\]", "", s).replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] + ("…" if len(s) > n else "")


def _hex(c):
    from matplotlib.colors import to_hex
    try:
        import numpy as np
        a = np.asarray(c, dtype=object if isinstance(c, str) else float)
        if a.ndim == 2:
            if not len(a):
                return None
            c = a[0]
        return to_hex(c)
    except Exception:
        try:
            return to_hex(c)
        except Exception:
            return None


def _line_text(ln):
    import numpy as np
    try:
        x = np.asarray(ln.get_xdata(), dtype=float)
        y = np.asarray(ln.get_ydata(), dtype=float)
    except Exception:
        return "line"
    fmt = lambda v: f"{v:.4g}"
    if len(x) == 2 and len(y) == 2:
        if y[0] == y[1] and x[0] != x[1]:
            return f"horizontal line at {fmt(y[0])}"
        if x[0] == x[1] and y[0] != y[1]:
            return f"vertical line at {fmt(x[0])}"
    ls = ln.get_linestyle()
    if ls in ("None", "", " ", "none") and ln.get_marker() not in (None, "None", "", " ", "none"):
        return f"markers ({len(x)} points)"
    return f"line ({len(x)} points)"


def _line_group(ln):
    """A Line2D drawn as markers only belongs to the markers group, any other to the lines group."""
    ls = ln.get_linestyle()
    if ls in ("None", "", " ", "none") and ln.get_marker() not in (None, "None", "", " ", "none"):
        return "markers"
    return "lines"


def _coll_kind(c):
    n = type(c).__name__
    if n == "PathCollection":
        return "markers"
    if n in ("LineCollection",):
        return "lines"
    if "Poly" in n or "FillBetween" in n:
        return "area"
    return "collection"


_NUM = re.compile(r"[-−]?\d+(?:[.,]\d+)*")


def _nkey(i, kind, lab, seen):
    """Key of a named element: its legend label with the numbers taken out (a label like "Maximum: 100,0 N" keeps
    its key when new data change the value); equal labels are told apart by their order."""
    base = f"{i}.{kind}:{_NUM.sub('#', lab).strip()[:110]}"
    k = seen.get(base, 0)
    seen[base] = k + 1
    return base if k == 0 else f"{base}~{k}"


def inventory(fig) -> list:
    """Every drawn element of a figure: [{key, ax, kind, text, named, artists}] in a stable order (see the module
    docstring for the keys). Axes titles, labels, ticks and legends are styled by their own spec keys."""
    from matplotlib.container import BarContainer
    out = []
    for i, ax in enumerate(fig.axes):
        if not ax.get_visible():
            continue
        in_bars = set()
        seen = {}
        layered = {}
        nb = 0
        for c in ax.containers:
            if isinstance(c, BarContainer):
                ps = list(c.patches)
                in_bars.update(id(p) for p in ps)
                lab = c.get_label() or ""
                named = bool(lab) and not lab.startswith("_")
                key = _nkey(i, "bars", lab, seen) if named else f"{i}.bars{nb}"
                if not named:
                    nb += 1
                out.append({"key": key, "ax": i, "kind": "bars", "named": named, "group": "areas",
                            "raw": lab if named else None,
                            "text": lab if named else f"bars ({len(ps)})", "artists": ps, "container": c})
        n = 0
        for ln in ax.get_lines():
            lab = ln.get_label() or ""
            named = bool(lab) and not lab.startswith("_")
            key = _nkey(i, "line", lab, seen) if named else _stable_key(i, ln, "line", layered)
            if not key:
                key = f"{i}.line{n}"
                n += 1
            out.append({"key": key, "ax": i, "kind": "line", "named": named, "text": lab if named else _line_text(ln),
                        "group": _line_group(ln), "raw": lab if named else None, "artists": [ln]})
        n = 0
        for c in ax.collections:
            lab = c.get_label() or ""
            named = bool(lab) and not lab.startswith("_")
            kind = _coll_kind(c)
            key = _nkey(i, "coll", lab, seen) if named else _stable_key(i, c, "coll", layered)
            if not key:
                key = f"{i}.coll{n}"
                n += 1
            try:
                cnt = len(c.get_offsets()) if kind == "markers" else len(c.get_paths())
            except Exception:
                cnt = 0
            out.append({"key": key, "ax": i, "kind": kind, "named": named, "raw": lab if named else None,
                        "group": "markers" if kind == "markers" else "lines" if kind == "lines" else "areas",
                        "text": lab if named else f"{kind} ({cnt})", "artists": [c]})
        n = 0
        for p in ax.patches:
            if id(p) in in_bars:
                continue
            if n >= 80:
                break
            lab = p.get_label() or ""
            named = bool(lab) and not lab.startswith("_")
            key = _nkey(i, "patch", lab, seen) if named else _stable_key(i, p, "patch", layered)
            if not key:
                key = f"{i}.patch{n}"
                n += 1
            out.append({"key": key, "ax": i, "kind": "area", "named": named, "group": "areas", "raw": lab if named else None,
                        "text": lab if named else ("shaded band" if type(p).__name__ in ("Rectangle", "Polygon") else "shape"),
                        "artists": [p]})
        n = 0
        for t in ax.texts[:120]:
            key = _stable_key(i, t, "text", layered)
            if not key:
                key = f"{i}.text{n}"
                n += 1
            out.append({"key": key, "ax": i, "kind": "label" if hasattr(t, "arrow_patch") or type(t).__name__ == "Annotation" else "text",
                        "named": False, "group": "annotations", "raw": t.get_text(),
                        "text": _plain(t.get_text()) or "(empty text)", "artists": [t]})
    sup = getattr(fig, "_suptitle", None)
    for n, t in enumerate([t for t in fig.texts if t is not sup][:40]):
        out.append({"key": f"f.text{n}", "ax": None, "kind": "text", "named": False, "group": "annotations",
                    "raw": t.get_text(), "text": _plain(t.get_text()) or "(empty text)", "artists": [t]})
    for it in out:
        it["part"] = _part_of([it.get("container")] + list(it["artists"]))
    return out


def _part_of(arts):
    for a in arts:
        p = getattr(a, PART_ATTR, None) if a is not None else None
        if p:
            return p
    return None


def _stable_key(i, art, kind, counts):
    """Key of an unnamed artist drawn with ``layer``: it counts within its part, so switching another part on or off
    does not move it to another element's key. Other artists keep the plain running number (None here)."""
    part = getattr(art, PART_ATTR, None)
    if not part or not getattr(art, STABLE_ATTR, False):
        return None
    base = f"{part}:{kind}"
    k = counts.get(base, 0)
    counts[base] = k + 1
    return f"{i}.layer:{base}{k}"


def layer(artists, part: str):
    """``mark`` for a part that can be switched on and off at drawing time (labcompose): the artists keep their style
    keys whatever else is drawn."""
    from matplotlib.container import Container
    mark(artists, part)
    todo = [artists]
    while todo:
        a = todo.pop()
        if a is None:
            continue
        if isinstance(a, (list, tuple)) or isinstance(a, Container):
            todo.extend(list(a))
            continue
        try:
            setattr(a, STABLE_ATTR, True)
        except Exception:
            pass
    return artists


def mark(artists, part: str):
    """Mark artists (one, a list, what ax.plot returns, a BarContainer or the result of fill_between) as belonging to
    part ``part`` of the figure. Returns what it was given, so it can wrap a drawing call:
    ``mark(ax.plot(x, y, label="Hüllkurve"), "envelope")``. An empty ``part`` marks nothing (the module's `_part`
    helpers did the same), so a drawing call can pass an optional part id straight through."""
    from matplotlib.container import Container
    if not part:
        return artists
    todo = [artists]
    while todo:
        a = todo.pop()
        if a is None:
            continue
        if isinstance(a, (list, tuple)) or isinstance(a, Container):
            if isinstance(a, Container):
                setattr(a, PART_ATTR, part)
            todo.extend(list(a))
            continue
        try:
            setattr(a, PART_ATTR, part)
        except Exception:
            pass
    return artists


# ----------------------------------------------------------------------------- shared look of module figures
INK, MUTED, GRID = "#1f1d24", "#625d6b", "#e4e1ea"
COLORS = ["#007b83", "#c2410c", "#4338ca", "#15803d", "#a21caf", "#b45309", "#0369a1", "#be123c"]


# Helpers of the report figures with parts (lifted from Werkstoffe in 0.9.14, shared with Elektrochemie). ``show`` is the
# set of parts switched on, None = nothing chosen (the base figure). What was always drawn keeps its order and is only
# marked (``put``); new layers are off until chosen and then go onto the axes with ``layer``.
def fixed(v, lang, nd=2) -> str:
    """Number with nd decimals and the decimal mark of the language; None gives a dash."""
    if v is None:
        return "–"
    s = f"{v:.{nd}f}"
    return s.replace(".", ",") if lang == "de" else s


def sig(v, lang: str, nd: int = 3) -> str:
    """Number with nd significant digits for legends: decimal mark of the language, true minus, a·10ⁿ."""
    import math
    if v is None or not math.isfinite(float(v)):
        return "–"
    s = f"{float(v):.{nd}g}"
    if "e" in s:
        m, e = s.split("e")
        s = m + "·10" + str(int(e)).translate(str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"))
    return s.replace("-", "−").replace(".", "," if lang == "de" else ".")


def axes(ax, xl=None, yl=None) -> None:
    """Axis labels, light grid behind the data, no top and right spine."""
    if xl:
        ax.set_xlabel(xl, color=INK)
    if yl:
        ax.set_ylabel(yl, color=INK)
    ax.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8)


def part_on(show, pid: str) -> bool:
    """A part that was always drawn: on unless a choice leaves it out."""
    return show is None or pid in show


def part_extra(show, pid: str) -> bool:
    """A part drawn on demand: only when chosen."""
    return show is not None and pid in show


def put(arts, pid: str, show=None, parent: str = ""):
    """Mark existing artists as part ``pid``; without their parent part they are invisible."""
    mark(arts, pid)
    if parent and show is not None and parent not in show:
        for a in arts if isinstance(arts, (list, tuple)) else [arts]:
            a.set_visible(False)
    return arts


def key_rows(ax, show, rows) -> int:
    """Key figures as legend rows, only while chosen: rows = [(part, text)]."""
    n = 0
    for pid, text in rows:
        if text and part_extra(show, pid):
            layer(ax.plot([], [], " ", label=text), pid)
            n += 1
    return n


def legend(ax, fontsize: float = 7, below=None, most: int = 7, **kw):
    """Legend that covers no data: inside while it has few entries; with more entries (chosen parts and key-figure rows)
    below the x axis, where legends_below sets it in columns and lets the figure grow."""
    hands = kw.get("handles")
    n = len(hands) if hands is not None else len(ax.get_legend_handles_labels()[0])
    if below is None:
        below = n > most
    if not below:
        return ax.legend(fontsize=fontsize, frameon=False, **kw)
    lg = ax.legend(fontsize=fontsize, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), borderaxespad=0,
                   **{k: v for k, v in kw.items() if k != "ncol"})
    lg._lab_below = 0                                          # as many columns as fit under the axis
    lg.set_in_layout(False)                                    # tight_layout keeps the axis whole; the figure grows downwards
    return lg


def use_agg() -> None:
    """Select matplotlib's non-interactive Agg backend (modules run headless). Safe to call any number of times, before
    or after pyplot was imported; replaces the `matplotlib.use("Agg")` lines at the top of every chart module."""
    import matplotlib
    try:
        if matplotlib.get_backend().lower() != "agg":
            matplotlib.use("Agg")
    except Exception:                                    # noqa: BLE001 - an unusable backend name must not stop a report
        pass
    guard_mathtext()


_MT_LOCK = None


def guard_mathtext() -> None:
    """One mathtext parse at a time in this process. The module servers answer requests in threads, and a page asks for
    several figures at once (a send, the live views of its plots); matplotlib's mathtext parser (pyparsing with a shared
    packrat cache, built lazily on first use) is not made for that, and a label such as ``$V$(NaOH) in mL`` was seen to
    fail with a ParseException when two figures were drawn together right after a module started. The parser is built
    here once and every parse holds a process-wide lock; cached parses stay cheap. Safe to call any number of times."""
    global _MT_LOCK
    try:
        import threading

        from matplotlib import mathtext
    except Exception:                                    # noqa: BLE001 - without matplotlib there is nothing to guard
        return
    P = mathtext.MathTextParser
    if getattr(P.parse, "_lab_guarded", False):
        return
    if _MT_LOCK is None:
        _MT_LOCK = threading.RLock()
    lock, orig = _MT_LOCK, P.parse

    def parse(self, *args, **kwargs):
        with lock:
            return orig(self, *args, **kwargs)
    parse._lab_guarded = True
    parse.__doc__ = orig.__doc__
    with lock:
        P.parse = parse
        try:                                             # build the shared grammar now, in one thread
            from matplotlib.font_manager import FontProperties
            mathtext.MathTextParser("agg").parse("$x$", 72, FontProperties())
        except Exception:                                # noqa: BLE001 - a warm-up failure only skips the warm-up
            pass


def theme(ax, *, lang: str = "de", grid: bool = True, label_size: float = 8.5) -> None:
    """The standard look of a module's axes: light grid below the data, no top and right spine, muted tick labels,
    ink-coloured axis labels. `lang` is taken for symmetry with `comma_ticks`; call that one when the German decimal
    comma is wanted on the tick labels. Does not set labels or limits."""
    if grid:
        ax.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=label_size)
    ax.xaxis.label.set_color(INK)
    ax.yaxis.label.set_color(INK)


def _tick_text(x: float, lang: str) -> str:
    if x == 0:
        return "0"
    s = f"{x:.10g}"
    if "e" in s:                                          # 1e+06, 1e-05: mathtext power of ten, never a rounded 0.00
        m, e = s.split("e")
        s = f"${m}\\cdot 10^{{{int(e)}}}$" if m not in ("1", "-1") else f"${'-' if m == '-1' else ''}10^{{{int(e)}}}$"
        return s.replace(".", "{,}") if lang == "de" else s
    if lang == "de":
        s = s.replace(".", ",")
    return s.replace("-", "−")


def comma_ticks(ax, lang: str = "de", *, x: bool = True, y: bool = True) -> None:
    """Tick labels with the decimal mark of the language and a true minus sign (`−1,5`; English: `−1.5`). Large and
    small values become powers of ten in mathtext instead of `1e+06`."""
    from matplotlib.ticker import FuncFormatter
    fmt = FuncFormatter(lambda v, _pos=None: _tick_text(v, lang))
    if x:
        ax.xaxis.set_major_formatter(fmt)
    if y:
        ax.yaxis.set_major_formatter(fmt)


def part_artists(fig, items=None) -> dict:
    """{part id: [artists]} of the marked artists of a figure (from the inventory)."""
    out = {}
    for it in (items if items is not None else inventory(fig)):
        if it.get("part"):
            out.setdefault(it["part"], []).extend(it["artists"])
    return out


def shown_parts(fig, parts, items=None, spec=None) -> dict:
    """{part id: visible?} for the declared part ids: a part is shown while any of its artists is visible; a part
    hidden in ``spec["parts"]`` is not shown; a part without marked artists counts as shown (nothing to tell)."""
    arts = part_artists(fig, items)
    hid = {k for k, d in ((spec or {}).get("parts") or {}).items() if d.get("hidden")}
    out = {}
    for p in parts:
        if p in hid:
            out[p] = False
        elif arts.get(p):
            out[p] = any(a.get_visible() for a in arts[p])
        else:
            out[p] = True
    return out


def _color_of(art):
    for g in ("get_color", "get_facecolor", "get_edgecolor"):
        if hasattr(art, g):
            c = _hex(getattr(art, g)())
            if c:
                return c
    return None


def _set_color(art, c):
    import matplotlib.text as mtext
    if isinstance(art, mtext.Text):
        art.set_color(c)
        ap = getattr(art, "arrow_patch", None)
        if ap is not None:
            ap.set_color(c)
        return
    if type(art).__name__ == "Line2D":
        art.set_color(c)
        if str(art.get_markerfacecolor()).lower() != "none":
            art.set_markerfacecolor(c)
        art.set_markeredgecolor(c)
        return
    if hasattr(art, "get_fill") and not art.get_fill():
        art.set_edgecolor(c)          # an outline only
        return
    if hasattr(art, "set_facecolor"):
        import numpy as np
        from matplotlib.colors import to_rgba_array
        try:
            ec = to_rgba_array(art.get_edgecolor())
            edged = bool(len(ec)) and float(ec[0][3]) > 0
        except Exception:
            edged = False
        art.set_facecolor(c)
        if edged:
            art.set_edgecolor(c)
        return
    art.set_color(c)


def _style_art(art, d, mtext):
    """One artist with the props of an element or group entry (color, lw, ls, alpha, size, bold, text, hidden)."""
    is_text = isinstance(art, mtext.Text)
    if d.get("color"):
        try:
            _set_color(art, d["color"])
        except Exception:
            pass
    if "lw" in d and hasattr(art, "set_linewidth") and not is_text:
        art.set_linewidth(d["lw"])
    if d.get("ls") and hasattr(art, "set_linestyle") and not is_text:
        try:
            art.set_linestyle(d["ls"])
        except Exception:
            pass
    if "alpha" in d:
        art.set_alpha(d["alpha"])
    if "size" in d:
        if is_text:
            art.set_fontsize(d["size"])
        elif hasattr(art, "set_markersize"):
            art.set_markersize(d["size"])
        elif hasattr(art, "set_sizes"):
            art.set_sizes([d["size"] ** 2])
    if is_text and "bold" in d:
        art.set_fontweight("bold" if d["bold"] else "normal")
    if is_text and d.get("text") is not None:
        art.set_text(d["text"])
    if d.get("hidden"):
        art.set_visible(False)


def _style_texts(texts, d, mtext):
    for t in texts:
        if t is not None:
            _style_art(t, {k: v for k, v in d.items() if k != "text"}, mtext)


def _plotted(ax) -> list:
    return [*ax.lines, *ax.collections, *ax.patches]


def _extent(a, ax) -> tuple:
    """Data range of a plotted artist as ``((x0, x1) or None, (y0, y1) or None)``. A coordinate that is not in data
    units (the height of a vertical line, the width of a band) has no range."""
    import numpy as np
    from matplotlib.collections import Collection
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    try:
        if isinstance(a, Line2D):
            xy, tr = np.asarray(a.get_xydata(), float), a.get_transform()
        elif isinstance(a, Collection):
            tr = a.get_offset_transform()
            off = np.ma.filled(np.ma.asarray(a.get_offsets(), float), np.nan)
            if len(off) and any(tr.contains_branch_seperately(ax.transData)):
                xy = off
            else:                                    # filled areas and line collections have their data in the paths
                tr = a.get_transform()
                verts = [p.vertices for p in a.get_paths() if len(p.vertices)]
                if not verts:
                    return None, None
                xy = np.vstack(verts)
        elif isinstance(a, Patch):
            xy, tr = a.get_path().transformed(a.get_patch_transform()).vertices, a.get_data_transform()
        else:
            return None, None
        in_data = tr.contains_branch_seperately(ax.transData)
    except (AttributeError, TypeError, ValueError):
        return None, None
    out = []
    for k in (0, 1):
        v = xy[:, k][np.isfinite(xy[:, k])] if in_data[k] else xy[:0, k]
        out.append((float(v.min()), float(v.max())) if v.size else None)
    return tuple(out)


def _refit(fig, shown_before: set) -> None:
    """After hiding parts of a figure: an axis that only reached so far for what is now hidden closes in on what is
    still shown. A limit at zero stays, and so does a limit the visible data reach anyway."""
    import numpy as np
    gone = {id(a) for ax in fig.axes for a in _plotted(ax) if id(a) in shown_before and not a.get_visible()}
    if not gone:
        return
    for ax in fig.axes:
        for dim, (get, put, scale, shared) in enumerate(((ax.get_xlim, ax.set_xlim, ax.get_xscale(), ax.get_shared_x_axes()),
                                                         (ax.get_ylim, ax.set_ylim, ax.get_yscale(), ax.get_shared_y_axes()))):
            if scale not in ("linear", "log"):
                continue
            log = scale == "log"
            conv = (lambda v: float(np.log10(max(v, 1e-300)))) if log else float
            vis, hid = [], []
            for sib in shared.get_siblings(ax):
                for a in _plotted(sib):
                    e = _extent(a, sib)[dim]
                    if e is None or (log and e[1] <= 0):
                        continue
                    if id(a) in gone:
                        hid.append((conv(e[0]), conv(e[1])))
                    elif a.get_visible():
                        vis.append((conv(e[0]), conv(e[1])))
            if not hid or not vis:
                continue
            l0, l1 = get()
            lo, hi = conv(min(l0, l1)), conv(max(l0, l1))
            span = hi - lo
            if not span > 0:
                continue
            v0, v1 = min(x[0] for x in vis), max(x[1] for x in vis)
            pad = 0.08 * ((v1 - v0) or span)
            new_lo, new_hi = lo, hi
            if min(x[0] for x in hid) < v0 and v0 - lo > 0.15 * span and (log or lo != 0):
                new_lo = max(lo, v0 - pad)
            if max(x[1] for x in hid) > v1 and hi - v1 > 0.15 * span and (log or hi != 0):
                new_hi = min(hi, v1 + pad)
            if (new_lo, new_hi) == (lo, hi):
                continue
            a, b = (10 ** new_lo, 10 ** new_hi) if log else (new_lo, new_hi)
            if log:                                  # exactly the old limit where it did not move
                a, b = (min(l0, l1) if new_lo == lo else a), (max(l0, l1) if new_hi == hi else b)
            put(b, a) if l0 > l1 else put(a, b)
            leg = ax.get_legend()                    # the curve now fills the axes: the key finds a free corner again
            if leg is not None and hasattr(leg, "set_loc"):
                leg.set_loc("best")


def apply(fig, spec, lang: str = "de") -> dict:
    """Apply a style spec to a matplotlib figure in place. Returns the resolved spec that was applied (with
    ``notes`` when something could not be done as asked, e.g. a missing font, and ``overlays_drawn`` for the reference
    curves that are on; ``lang`` is the language of their legend entries)."""
    s = resolved(spec)
    if not s:
        return s
    import matplotlib.text as mtext
    from matplotlib.ticker import MaxNLocator
    notes = []
    items = inventory(fig) if (s.get("elements") or s.get("groups") or s.get("parts")) else []   # keys as drawn
    shown_before = {id(a) for ax in fig.axes for a in _plotted(ax) if a.get_visible()}

    # size
    w0, h0 = fig.get_size_inches()
    if "width_mm" in s or "aspect" in s:
        w = s.get("width_mm", w0 * 25.4) / 25.4
        asp = s.get("aspect", h0 / w0 if w0 else 0.7)
        fig.set_size_inches(w, w * asp)
    # fonts: keep the hierarchy (titles > labels > ticks/legend) around the chosen size
    fam = None
    if s.get("font"):
        fam, note = _family(s["font"])
        if note:
            notes.append(note)
    fs = s.get("font_size")
    if fam or fs:
        titles = set()
        for ax in fig.axes:
            titles.update({id(ax.title), id(getattr(ax, "_left_title", None)), id(getattr(ax, "_right_title", None))})
        if getattr(fig, "_suptitle", None) is not None:
            titles.add(id(fig._suptitle))
        labels = set()
        for ax in fig.axes:
            labels.update({id(ax.xaxis.label), id(ax.yaxis.label)})
        for t in fig.findobj(mtext.Text):
            if fam:
                t.set_fontfamily(fam)
                if s.get("font") == "cm":
                    t.set_math_fontfamily("cm")
            if fs:
                t.set_fontsize(fs + 1 if id(t) in titles else (fs if id(t) in labels else max(4.0, fs - 1)))
        if fam:
            for ax in fig.axes:
                try:
                    ax.tick_params(labelfontfamily=fam[0])
                except (TypeError, ValueError):
                    pass
    # series
    pal = s.get("palette")
    if isinstance(pal, str):
        pal = PALETTES.get(pal)
    series = s.get("series") or {}
    lw = s.get("line_width")
    relabel = False
    for ax in fig.axes:
        k = 0
        for art in _data_artists(ax):
            lab = art.get_label() or ""
            named = bool(lab) and not lab.startswith("_")
            d = series.get(lab, {}) if named else {}
            is_line = hasattr(art, "set_linewidth") and hasattr(art, "get_xdata")
            if lw and is_line and art.get_linewidth() > 0:
                art.set_linewidth(lw)
            if pal and named:
                try:
                    art.set_color(pal[k % len(pal)])
                except Exception:
                    pass
                k += 1
            if d.get("color"):
                try:
                    art.set_color(d["color"])
                except Exception:
                    pass
            if d.get("lw") and hasattr(art, "set_linewidth"):
                art.set_linewidth(d["lw"])
            if d.get("ls") and hasattr(art, "set_linestyle"):
                art.set_linestyle(d["ls"])
            if d.get("hidden"):
                art.set_visible(False)
                art.set_label("_hidden_" + lab)
                relabel = True
            elif d.get("label") is not None:
                art.set_label(d["label"])
                relabel = True
    # groups by kind, then single elements: an element's own entry overrides its group
    els = s.get("elements") or {}
    grp = s.get("groups") or {}
    prt = s.get("parts") or {}
    for it in items:
        g = grp.get(it.get("group")) or {}
        p = prt.get(it.get("part")) or {}
        d = els.get(it["key"]) or {}
        if not (g or p or d):
            continue
        for art in it["artists"]:
            _style_art(art, {**g, **p, **d}, mtext)
        hidden = d.get("hidden", p.get("hidden", g.get("hidden")))
        if it["named"] and (hidden or d.get("label") is not None):
            tgt = [it["container"]] if it.get("container") is not None else it["artists"]
            for a in tgt:
                a.set_label(("_hidden_" + a.get_label()) if hidden else d["label"])
            relabel = True
    # a hidden part also takes its artists outside the element list along (a key drawn as its own legend, …)
    if prt:
        listed = {id(a) for it in items for a in it["artists"]}
        for ax in fig.axes:
            for a in ax.get_children():
                if id(a) not in listed and (prt.get(getattr(a, PART_ATTR, None)) or {}).get("hidden"):
                    a.set_visible(False)
    _refit(fig, shown_before)                    # before the axes below, so limits set by hand still win
    # reference curves: on top of what the module drew, after its range is settled, and listed in the legend
    drawn, ref_axes = [], set()
    if s.get("overlays"):
        import laboverlay
        drawn, ref_notes = laboverlay.draw(fig, s["overlays"], lang)
        notes.extend(ref_notes)
        ref_axes = {d["ax"] for d in drawn}
        relabel = relabel or bool(drawn)
    # colours of the frame
    cols = s.get("colors") or {}
    if cols.get("background"):
        fig.patch.set_facecolor(cols["background"])
    for ax in fig.axes:
        if cols.get("plot"):
            ax.set_facecolor(cols["plot"])
        if cols.get("axes"):
            for sp in ax.spines.values():
                sp.set_edgecolor(cols["axes"])
        if cols.get("ticks"):
            ax.tick_params(which="both", colors=cols["ticks"])
        if cols.get("grid"):
            ax.tick_params(which="both", grid_color=cols["grid"])
        if cols.get("text"):
            for t in (ax.title, getattr(ax, "_left_title", None), getattr(ax, "_right_title", None), ax.xaxis.label, ax.yaxis.label):
                if t is not None:
                    t.set_color(cols["text"])
            ax.tick_params(which="both", labelcolor=cols["text"])
    if cols.get("text") and getattr(fig, "_suptitle", None) is not None:
        fig._suptitle.set_color(cols["text"])
    # legend
    lg = s.get("legend") or {}
    for ax_i, ax in enumerate(fig.axes):
        old = ax.get_legend()
        has_ref = ax_i in ref_axes                   # a reference curve needs a legend entry, also on a plot without one
        want = lg.get("show", old is not None or has_ref)
        if not want:
            if old is not None:
                old.remove()
            continue
        if old is None and not lg.get("show") and not has_ref:
            continue
        if old is not None and not relabel and not lg and not (pal or series or els or grp or cols.get("text")):
            continue
        pairs = _legend_pairs(ax, old)
        h, l_ = [p[0] for p in pairs], [p[1] for p in pairs]
        if not h:
            if old is not None:
                old.remove()
            continue
        kw = {}
        loc = lg.get("loc")
        at = (lg.get("at") or {}).get(str(ax_i))
        below = at == "below" or (loc == "below" and not at)
        ncol = lg.get("ncol") or (getattr(old, "_ncols", 1) if old is not None else 1)
        if ncol > 1:
            kw["ncols"] = ncol
        if below:                                    # legends_below places it when the plot's place is settled
            kw.update(loc="upper center", bbox_to_anchor=(0.5, -0.2), borderaxespad=0)
        elif at:
            kw.update(loc="upper left", bbox_to_anchor=(at[0], at[1]), borderaxespad=0)
        elif loc == "outside":
            kw.update(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
        elif loc:
            kw["loc"] = loc
        elif old is not None:
            kw["loc"] = old._loc
            bb = old.get_bbox_to_anchor()
            if old._bbox_to_anchor is not None:
                kw["bbox_to_anchor"] = bb.transformed(ax.transAxes.inverted()).bounds[:2]
        frame = lg.get("frame", old.get_frame_on() if old is not None else True)
        size = max(4.0, (fs or 9) - 1) if fs else (old.get_texts()[0].get_fontsize() if old is not None and old.get_texts() else None)
        new = ax.legend(h, l_, frameon=frame, **({"fontsize": size} if size else {}), **kw)
        if below:
            new._lab_below = int(lg.get("ncol") or 0)  # most columns it may use; 0: as many as fit
        for t in new.get_texts():
            if fam:
                t.set_fontfamily(fam)
            if cols.get("text"):
                t.set_color(cols["text"])
        if cols.get("background") or cols.get("plot"):
            new.get_frame().set_facecolor(cols.get("plot") or cols["background"])
    # title
    if "title" in s:
        if getattr(fig, "_suptitle", None) is not None:
            fig._suptitle.set_text(s["title"])
        elif fig.axes:
            fig.axes[0].set_title(s["title"])
    # axes
    for i, d in enumerate(s.get("axes") or []):
        if i >= len(fig.axes) or not d:
            continue
        ax = fig.axes[i]
        if "xlabel" in d:
            ax.set_xlabel(d["xlabel"])
        if "ylabel" in d:
            ax.set_ylabel(d["ylabel"])
        if "xscale" in d:
            ax.set_xscale(d["xscale"])
        if "yscale" in d:
            ax.set_yscale(d["yscale"])
        if "xlim" in d:
            lo, hi = ax.get_xlim()
            ax.set_xlim(d["xlim"][0] if d["xlim"][0] is not None else lo, d["xlim"][1] if d["xlim"][1] is not None else hi)
        if "ylim" in d:
            lo, hi = ax.get_ylim()
            ax.set_ylim(d["ylim"][0] if d["ylim"][0] is not None else lo, d["ylim"][1] if d["ylim"][1] is not None else hi)
        if "grid" in d:
            ax.grid(d["grid"])
        if "xticks" in d:
            ax.xaxis.set_major_locator(MaxNLocator(d["xticks"]))
        if "yticks" in d:
            ax.yaxis.set_major_locator(MaxNLocator(d["yticks"]))
        if fs:
            ax.tick_params(labelsize=max(4.0, fs - 1))
        if fam:
            for t in ax.get_xticklabels() + ax.get_yticklabels():
                t.set_fontfamily(fam)
    # groups of texts that are not drawn elements (CS-02): axis labels, tick labels, legend entries
    if grp.get("axis_labels"):
        for ax in fig.axes:
            _style_texts((ax.xaxis.label, ax.yaxis.label), grp["axis_labels"], mtext)
    tl = grp.get("tick_labels") or {}
    if tl:
        for ax in fig.axes:
            kw = {}
            if tl.get("color"):
                kw["labelcolor"] = tl["color"]
            if "size" in tl:
                kw["labelsize"] = tl["size"]
            if tl.get("hidden"):
                kw.update(labelbottom=False, labeltop=False, labelleft=False, labelright=False)
            if kw:
                ax.tick_params(which="both", **kw)
    if grp.get("series_names"):
        legends = [ax.get_legend() for ax in fig.axes] + list(getattr(fig, "legends", []))
        for lgd in legends:
            if lgd is not None:
                _style_texts(lgd.get_texts(), grp["series_names"], mtext)
    _style_second_axes(fig, fam, fs, cols, grp, mtext)
    if notes:
        s["notes"] = notes
    s.pop("overlays", None)                      # the data stays in the request, not in every description of the figure
    if drawn:
        s["overlays_drawn"] = drawn
    return s


def _style_second_axes(fig, fam, fs, cols: dict, grp: dict, mtext) -> None:
    """A second axis (secondary_yaxis, e.g. N beside MPa) is not in fig.axes: it takes the settings of the frame."""
    tl = grp.get("tick_labels") or {}
    for ch in (c for ax in fig.axes for c in ax.child_axes):
        label = ch.yaxis.label
        if fs:
            label.set_fontsize(fs)
            ch.tick_params(labelsize=max(4.0, fs - 1))
        if fam:
            try:
                ch.tick_params(labelfontfamily=fam[0])
            except (TypeError, ValueError):
                pass
        if cols.get("axes"):
            for sp in ch.spines.values():
                sp.set_edgecolor(cols["axes"])
        if cols.get("ticks"):
            ch.tick_params(which="both", colors=cols["ticks"])
        if cols.get("text"):
            label.set_color(cols["text"])
            ch.tick_params(which="both", labelcolor=cols["text"])
        if grp.get("axis_labels"):
            _style_texts((label,), grp["axis_labels"], mtext)
        kw = {k: v for k, v in (("labelcolor", tl.get("color")), ("labelsize", tl.get("size"))) if v}
        if tl.get("hidden"):
            kw.update(labelleft=False, labelright=False)
        if kw:
            ch.tick_params(which="both", **kw)


def _legend_pairs(ax, old=None) -> list:
    """(handle, label) of a legend's visible entries. A legend that also listed the curves of a twin axes (twinx) keeps
    them, in the order it had."""
    own = list(zip(*ax.get_legend_handles_labels()))
    names = [t.get_text() for t in old.get_texts()] if old is not None else []
    if len(names) > len(own):
        have = {l for _, l in own}
        where = tuple(round(v, 4) for v in ax.get_position().bounds)
        for other in ax.figure.axes:
            if other is ax or tuple(round(v, 4) for v in other.get_position().bounds) != where:
                continue
            if not (ax.get_shared_x_axes().joined(ax, other) or ax.get_shared_y_axes().joined(ax, other)):
                continue
            for h, l in zip(*other.get_legend_handles_labels()):
                if l not in have:
                    own.append((h, l))
                    have.add(l)
        rank = {n: i for i, n in enumerate(names)}
        own.sort(key=lambda p: rank.get(p[1], len(rank)))
    return [(h, l) for h, l in own if _handle_visible(h)]


def _layout_pairs(ax, old) -> list:
    """The entries of a legend that is only laid out anew (columns, size, place): those of _legend_pairs, plus entries
    whose handle is no artist of the figure (key-figure rows, proxies), in the legend's order. Layout drops nothing."""
    pairs = _legend_pairs(ax, old)
    names = [t.get_text() for t in old.get_texts()]
    known = set()
    for a in ax.figure.axes:
        known.update(a.get_legend_handles_labels()[1])
    hands = list(getattr(old, "legend_handles", None) or getattr(old, "legendHandles", None) or [])
    have = {l for _, l in pairs}
    extra = [(h, n) for h, n in zip(hands, names) if n not in known and n not in have and h is not None]
    if not extra:
        return pairs
    rank = {n: i for i, n in enumerate(names)}
    return sorted(pairs + extra, key=lambda p: rank.get(p[1], len(rank)))


def clear_legends(fig) -> int:
    """G-3 for every figure: a legend inside a plot that lies over drawn data goes below the x axis (legends_below then
    sets it in columns and lets the image grow). Legends in an empty corner stay. Returns how many moved."""
    fig.draw_without_rendering()
    rend = fig._get_renderer()
    px = fig.dpi / 72.0
    moved = 0
    for ax in fig.axes:
        lg = ax.get_legend()
        if lg is None or not lg.get_visible() or not lg.get_texts() or _is_below(lg):
            continue
        b = lg.get_window_extent(rend)
        pts = _drawn_points(ax, rend, px)
        if not len(pts) or not ((pts[:, 0] > b.x0 + px) & (pts[:, 0] < b.x1 - px)
                                & (pts[:, 1] > b.y0 + px) & (pts[:, 1] < b.y1 - px)).any():
            continue
        new = _rebuild_legend(ax, lg, 1, float(lg.get_texts()[0].get_fontsize()), below=True)
        new._lab_below = 0
        new.set_in_layout(False)
        moved += 1
    return moved


def fit_texts(fig, spread=True, min_scale: float = 0.75) -> int:
    """G-4 for every figure: a label placed inside a plot that runs over the plot frame is moved back inside (a label
    wider than the plot first gets a smaller font, down to ``min_scale``); where labels with an offset overlap each other,
    ``spread_labels`` moves them apart (``spread=False``: not; a list of axes: only on those). Labels placed outside the
    plot on purpose stay. Returns how many labels changed."""
    from matplotlib.text import Annotation
    fig.draw_without_rendering()
    rend = fig._get_renderer()
    px = fig.dpi / 72.0
    pad = 1.5 * px
    changed = 0

    def shift(t, dx, dy) -> bool:
        if isinstance(t, Annotation):
            coords = t.get_anncoords() if isinstance(t.get_anncoords(), str) else ""
            if coords in ("offset points", "offset pixels"):
                f = px if coords == "offset points" else 1.0
                ox, oy = t.xyann
                t.xyann = (ox + dx / f, oy + dy / f)
                return True
            try:                                  # text placed in data or axes coordinates
                tr = t._get_xy_transform(rend, t.anncoords)
                x, y = tr.transform(t.xyann)
                t.xyann = tuple(tr.inverted().transform((x + dx, y + dy)))
                return True
            except Exception:
                return False
        tr = t.get_transform()
        x, y = tr.transform(t.get_position())
        t.set_position(tuple(tr.inverted().transform((x + dx, y + dy))))
        return True

    for ax in fig.axes:
        if not ax.get_visible() or not ax.axison:
            continue
        fr = ax.get_window_extent(rend)
        for t in ax.texts:
            if not t.get_visible() or not t.get_text().strip():
                continue
            b = t.get_window_extent(rend)
            if b.width < 0.5 or not fr.contains(*_home(t, b)):
                continue
            room = fr.width - 2 * pad
            if b.width > room and room > 0:
                size = float(t.get_fontsize())
                t.set_fontsize(max(size * min_scale, size * room / b.width))
                b = t.get_window_extent(rend)
            dx = (max(0.0, fr.x0 + pad - b.x0) - max(0.0, b.x1 - (fr.x1 - pad))) if b.width <= room else 0.0
            dy = (max(0.0, fr.y0 + pad - b.y0) - max(0.0, b.y1 - (fr.y1 - pad))) if b.height <= fr.height - 2 * pad else 0.0
            if (abs(dx) > 0.5 or abs(dy) > 0.5) and shift(t, dx, dy):
                changed += 1
        if not spread or (isinstance(spread, (list, tuple, set)) and ax not in spread):
            continue
        anns = [t for t in ax.texts if isinstance(t, Annotation) and t.get_visible() and t.get_text().strip()
                and t.get_anncoords() == "offset points" and getattr(t, "arrow_patch", None) is None]
        if len(anns) >= 2:
            fig.draw_without_rendering()
            bx = [_text_box(t, rend) for t in anns]
            if any(min(a.x1, c.x1) - max(a.x0, c.x0) > 2 and min(a.y1, c.y1) - max(a.y0, c.y0) > 2
                   for i, a in enumerate(bx) for c in bx[i + 1:]):
                changed += spread_labels(fig, [ax])
        changed += _unstack(ax, rend, px)
    return changed


def _text_box(t, rend):
    """The box of a text's letters (pixels); for an annotation without its leader line."""
    from matplotlib.text import Text
    return Text.get_window_extent(t, rend)


def _unstack(ax, rend, px: float) -> int:
    """Labels with an offset that still lie on each other (also those with a leader line, which spread_labels leaves
    alone, e.g. curve numbers stacked before the figure was resized): the upper one goes up until they are clear."""
    from matplotlib.text import Annotation
    anns = [t for t in ax.texts if isinstance(t, Annotation) and t.get_visible() and t.get_text().strip()
            and t.get_anncoords() == "offset points"]
    if len(anns) < 2:
        return 0
    moved = set()
    for _ in range(len(anns) ** 2):                   # one pair per pass; a stack may need every pair
        bx = sorted(((_text_box(t, rend), t) for t in anns), key=lambda p: (p[0].y0, p[0].x0))
        hit = False
        for i, (a, _ta) in enumerate(bx):
            for c, tc in bx[i + 1:]:
                if min(a.x1, c.x1) - max(a.x0, c.x0) > 2 and min(a.y1, c.y1) - max(a.y0, c.y0) > 2:
                    ox, oy = tc.xyann
                    tc.xyann = (ox, oy + (a.y1 - c.y0 + 1.5 * px) / px)
                    moved.add(id(tc))
                    hit = True
                    break
            if hit:
                break
        if not hit:
            break
    return len(moved)


def _handle_visible(a) -> bool:
    """A legend entry stays while its artist is drawn (for a container: any of its artists)."""
    if hasattr(a, "get_visible"):
        return bool(a.get_visible())
    try:
        kids = [c for c in a.get_children() if c is not None]
    except Exception:
        return True
    return not kids or any(c.get_visible() for c in kids if hasattr(c, "get_visible"))


def _is_below(lg) -> bool:
    return lg is not None and lg.get_visible() and bool(lg.get_texts()) and getattr(lg, "_lab_below", None) is not None


def _fit_below(ax, lg, room: float, rend):
    """A legend below the plot: as many columns as fit ``room`` (pixels). Up to 1 pt smaller when that saves a row."""
    n = len(lg.get_texts())
    cap = min(n, lg._lab_below or 6)
    size = float(lg.get_texts()[0].get_fontsize())
    best = None
    for s in (size, size - 0.5, size - 1.0):
        if s < 6.0:
            break
        for ncol in range(cap, 0, -1):
            lg = _rebuild_legend(ax, lg, ncol, s)
            if lg.get_window_extent(rend).width <= room:
                rows = -(-n // ncol)
                if best is None or rows < best[0]:
                    best = (rows, ncol, s)
                break
        if best and best[1] == cap:
            break
    _, ncol, s = best or (n, 1, max(6.0, size - 1.0))
    return _rebuild_legend(ax, lg, ncol, s)


def _push_under(fig, ax, mates, floor: float, rend) -> None:
    """Move whatever lies under this plot (the next panel or row) down until it starts below ``floor`` (pixels)."""
    from matplotlib.transforms import Bbox
    if fig.subfigs:
        home = next((s for s in fig.subfigs if ax in s.axes), None)
        if home is None:
            return
        for sub in fig.subfigs:
            if sub is home or sub.bbox.y1 > home.bbox.y0 + 2:
                continue
            over = sub.bbox.y1 - floor
            if over > 0:
                x0, y0, x1, y1 = sub.bbox_relative.extents
                d = over / fig.bbox.height
                sub.bbox_relative.set(Bbox.from_extents(x0, y0 - d, x1, y1 - d))
        return
    plot = ax.get_window_extent(rend)
    under = [o for o in fig.axes if o not in mates and o.get_visible() and o.get_window_extent(rend).y1 <= plot.y0 + 1
             and o.get_window_extent(rend).x0 < plot.x1 and o.get_window_extent(rend).x1 > plot.x0]
    if not under:
        return
    over = max(o.get_tightbbox(rend).y1 for o in under) - floor
    if over <= 0:
        return
    d = over / fig.bbox.height
    now = [(o, o.get_position(original=True).frozen()) for o in under]  # twins share a position: read all first
    for o, p in now:
        o.set_position(Bbox.from_bounds(p.x0, p.y0 - d, p.width, p.height))


def legends_below(fig) -> None:
    """Legends placed below their plot. The plot keeps the place it has without a legend, the legend wraps to the width
    of the plot with its axis labels and sits under the x label, and what lies under the plot moves down. The saved
    region grows by the legend's height; nothing is squeezed."""
    from matplotlib.transforms import Bbox
    todo = [ax for ax in fig.axes if _is_below(ax.get_legend())]
    if not todo:
        return
    for ax in todo:
        ax.get_legend().set_in_layout(False)
    fig.draw_without_rendering()                     # the layout settles as if these legends were not there
    if fig.get_layout_engine() is not None:
        fig.set_layout_engine("none")                # and stays that way when saving
    rend = fig._get_renderer()
    gap = 6 * fig.dpi / 72
    lowest = {}                                      # twin axes share the place under the plot: one legend under the other
    todo.sort(key=lambda a: -a.get_window_extent(rend).y1)
    for ax in todo:
        fig.draw_without_rendering()
        mates = list(ax._twinned_axes.get_siblings(ax))
        box = Bbox.union([b for b in (m.get_tightbbox(rend) for m in mates if m.get_visible()) if b is not None])
        # text runs a little wider at the dpi of the saved image than at the figure's: keep it inside the image
        lg = _fit_below(ax, ax.get_legend(), box.width * 0.95, rend)
        lg.set_in_layout(False)
        w = lg.get_window_extent(rend).width
        plot = ax.get_window_extent(rend)
        mid = (plot.x0 + plot.x1) / 2
        mid = min(max(mid, box.x0 + w / 2), box.x1 - w / 2) if w <= box.width else (box.x0 + box.x1) / 2
        key = min(id(m) for m in mates)
        top = min(box.y0, lowest.get(key, box.y0)) - gap
        x, y = ax.transAxes.inverted().transform((mid, top))
        lg.set_bbox_to_anchor((float(x), float(y)), ax.transAxes)
        lowest[key] = lg.get_window_extent(rend).y0
        _push_under(fig, ax, mates, lowest[key] - gap, rend)
    for ax in todo:
        ax.get_legend().set_in_layout(True)


def tag_legends(fig) -> dict:
    """SVG ids of the legends as they are now ({"@legend<i>": ["cleg<i>"]}), so the editing window can drag them."""
    out = {}
    for i, ax in enumerate(fig.axes):
        lgd = ax.get_legend()
        if lgd is not None and lgd.get_visible():
            lgd.set_gid(f"cleg{i}")
            out[f"@legend{i}"] = [f"cleg{i}"]
    return out


def legend_boxes(fig, bb) -> dict:
    """Per axes with a legend where it sits in an image saved with region ``bb`` (shares from top left)."""
    out = {}
    fig.draw_without_rendering()
    r = fig._get_renderer()
    for i, ax in enumerate(fig.axes):
        lgd = ax.get_legend()
        if lgd is None or not lgd.get_visible():
            continue
        e = lgd.get_window_extent(r)
        d = fig.dpi
        out[str(i)] = [round((e.x0 / d - bb.x0) / bb.width, 5), round((bb.y1 - e.y1 / d) / bb.height, 5),
                       round((e.x1 / d - bb.x0) / bb.width, 5), round((bb.y1 - e.y0 / d) / bb.height, 5)]
    return out


def fit_legends(fig) -> None:
    """In a figure of panels: a legend beside the plot, or a long one inside it, that would leave the axes too little of
    the panel goes below it (``legends_below`` places those). One that stays in the plot but is wider than its panel
    uses fewer columns, then a smaller font."""
    for ax in fig.axes:                              # before any layout: such a legend would collapse the axes
        lg = ax.get_legend()
        if lg is None or not lg.get_visible() or not lg.get_texts() or _is_below(lg):
            continue
        beside = False
        if lg._bbox_to_anchor is not None:
            b = lg.get_bbox_to_anchor().transformed(ax.transAxes.inverted())
            if lg._loc == 9 and b.y0 < 0:            # the module drew it below the plot
                lg._lab_below = 0
                continue
            beside = b.x0 >= 0.99
        if lg.get_window_extent(fig._get_renderer()).width > ax.figure.bbox.width * (0.45 if beside else 0.6):
            _rebuild_legend(ax, lg, 1, float(lg.get_texts()[0].get_fontsize()), below=True)._lab_below = 0
    fig.draw_without_rendering()
    for ax in fig.axes:
        lg = ax.get_legend()
        if lg is None or not lg.get_visible() or not lg.get_texts() or _is_below(lg):
            continue
        room = ax.figure.bbox.width * 0.97
        ncol = int(getattr(lg, "_ncols", 1) or 1)
        size = float(lg.get_texts()[0].get_fontsize())
        for _ in range(12):
            if lg.get_window_extent(fig._get_renderer()).width <= room or (ncol == 1 and size <= 6.0):
                break
            if ncol > 1:
                ncol -= 1
            else:
                size = max(6.0, size * 0.9)
            lg = _rebuild_legend(ax, lg, ncol, size)
            fig.draw_without_rendering()


def _rebuild_legend(ax, old, ncol: int, size: float, below: bool = False):
    """The same legend with another number of columns or font size, or moved below the plot."""
    looks = [(t.get_color(), t.get_fontweight(), t.get_fontfamily()) for t in old.get_texts()]
    pairs = _layout_pairs(ax, old)
    kw = {"loc": old._loc, "frameon": old.get_frame_on(), "fontsize": size, "borderaxespad": old.borderaxespad}
    if below:
        kw.update(loc="upper center", bbox_to_anchor=(0.5, -0.2), borderaxespad=0)
    elif old._bbox_to_anchor is not None:
        kw["bbox_to_anchor"] = old.get_bbox_to_anchor().transformed(ax.transAxes.inverted()).bounds[:2]
    if ncol > 1:
        kw["ncols"] = ncol
    face = old.get_frame().get_facecolor()
    new = ax.legend([p[0] for p in pairs], [p[1] for p in pairs], **kw)
    if getattr(old, "_lab_below", None) is not None:
        new._lab_below = old._lab_below
    new.get_frame().set_facecolor(face)
    for t, (color, weight, family) in zip(new.get_texts(), looks):
        t.set_color(color)
        t.set_fontweight(weight)
        t.set_fontfamily(family)
    return new


def _line_samples(ax, px: float):
    """Points every 3 px along the lines drawn in an axes (pixels); a gap in a line stays a gap."""
    import numpy as np
    out = []
    for ln in ax.get_lines():
        if not ln.get_visible() or ln.get_linestyle() in ("None", "none", " ", ""):
            continue
        xy = np.asarray(ln.get_xydata(), float)
        if len(xy) < 2:
            continue
        p = ln.get_transform().transform(xy)
        good = np.isfinite(p).all(axis=1)
        keep = good[:-1] & good[1:]
        a, b = p[:-1][keep], p[1:][keep]
        if not len(a):
            continue
        n = np.clip(np.ceil(np.hypot(*(b - a).T) / (3 * px)).astype(int), 1, 400)
        each = np.repeat(np.arange(len(a)), n)
        frac = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(n, n)
        out.append(a[each] + (b[each] - a[each]) * frac[:, None])
    if not out:
        return np.empty((0, 2))
    s = np.concatenate(out)
    return s[:: max(1, len(s) // 20000)]


def spread_labels(fig, axes=None) -> int:
    """Move number labels (annotations with an offset) apart where they overlap each other, their points, the drawn
    lines or the legend; a label that had to go further gets a thin line to its point. ``axes``: only these (default
    all). Returns how many moved."""
    import math

    import numpy as np
    from matplotlib.text import Annotation
    fig.draw_without_rendering()
    rend = fig._get_renderer()
    px = fig.dpi / 72.0
    moved = 0

    def hit(a, b, pad=0.0):
        w = min(a[2], b[2]) - max(a[0], b[0]) + pad
        h = min(a[3], b[3]) - max(a[1], b[1]) + pad
        return w * h if w > 0 and h > 0 else 0.0

    for ax in (fig.axes if axes is None else axes):
        anns = [t for t in ax.texts if isinstance(t, Annotation) and t.get_visible() and t.get_text().strip()
                and t.get_anncoords() == "offset points" and getattr(t, "arrow_patch", None) is None]
        if len(anns) < 2:
            continue
        lg = ax.get_legend()
        lbox = None
        if lg is not None and lg.get_visible():
            e = lg.get_window_extent(rend)
            lbox = (e.x0, e.y0, e.x1, e.y1)
        frame_ = ax.get_window_extent(rend)
        pts = [tuple(ax.transData.transform(t.xy)) for t in anns]
        marks = [(x - 3 * px, y - 3 * px, x + 3 * px, y + 3 * px) for x, y in pts]
        trace = _line_samples(ax, px)
        placed = []
        for i in sorted(range(len(anns)), key=lambda k: pts[k][0]):
            t = anns[i]
            b = t.get_window_extent(rend)
            w, h = b.width, b.height
            cx0, cy0 = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
            x, y = pts[i]
            options = [(cx0, cy0, 0.0)]                  # where the module put it first
            base = math.hypot(w, h) / 2 + 3 * px
            for ring, r_ in enumerate((base, base + 5 * px, base + 11 * px, base + 18 * px)):
                for k in range(12):
                    ang = math.radians(90 - 30 * k)
                    options.append((x + r_ * math.cos(ang), y + r_ * math.sin(ang), (ring + 1) + k * 0.01))
            best, score = None, None
            for cx, cy, cost in options:
                box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                s = cost
                s += sum(hit(box, p, 1.0) for p in placed) * 4
                s += sum(hit(box, m) for j, m in enumerate(marks) if j != i) * 2
                if len(trace):
                    s += 6 * int(np.count_nonzero((trace[:, 0] > box[0]) & (trace[:, 0] < box[2])
                                                  & (trace[:, 1] > box[1]) & (trace[:, 1] < box[3])))
                if lbox:
                    s += hit(box, lbox) * 4
                over = max(0, frame_.x0 - box[0]) + max(0, box[2] - frame_.x1) + max(0, frame_.y0 - box[1]) \
                    + max(0, box[3] - frame_.y1)
                s += over * h
                if score is None or s < score - 1e-9:
                    best, score = (cx, cy, box), s
                if s == 0:
                    break
            cx, cy, box = best
            placed.append(box)
            if abs(cx - cx0) < 0.5 and abs(cy - cy0) < 0.5:
                continue
            ox, oy = t.xyann
            t.xyann = (ox + (cx - cx0) / px, oy + (cy - cy0) / px)
            moved += 1
            if math.hypot(cx - x, cy - y) > math.hypot(w, h) / 2 + 7 * px:
                ax.annotate("", xy=t.xy, xytext=((cx - x) / px, (cy - y) / px), textcoords="offset points",
                            arrowprops={"arrowstyle": "-", "lw": 0.4, "color": t.get_color(), "shrinkA": 0, "shrinkB": 2},
                            zorder=t.get_zorder() - 0.1)
    return moved


def _drawn_points(ax, rend, px: float):
    """Pixel positions of what an axes draws as data: points along its lines, its markers and scatter points, only
    those inside the plot (what lies outside is not drawn)."""
    import numpy as np
    parts = [_line_samples(ax, px)]
    for ln in ax.get_lines():
        if ln.get_visible() and ln.get_marker() not in (None, "None", "none", "", " "):
            xy = np.asarray(ln.get_xydata(), float)
            if len(xy):
                parts.append(ln.get_transform().transform(xy))
    for c in ax.collections:
        if not c.get_visible():
            continue
        try:
            off = np.asarray(c.get_offsets(), float)
        except Exception:
            continue
        if off.ndim == 2 and len(off) and off.shape[1] == 2:
            parts.append(c.get_offset_transform().transform(off))
    pts = np.concatenate([p for p in parts if len(p)]) if any(len(p) for p in parts) else np.empty((0, 2))
    pts = pts[np.isfinite(pts).all(axis=1)]
    b = ax.get_window_extent(rend)
    return pts[(pts[:, 0] >= b.x0) & (pts[:, 0] <= b.x1) & (pts[:, 1] >= b.y0) & (pts[:, 1] <= b.y1)]


def _drawn_ticklabels(axis):
    """The tick labels an axis draws: visible, with text, at a tick inside the view."""
    if not axis.get_visible():                       # e.g. the shared x axis of a twin
        return []
    lo, hi = sorted(axis.get_view_interval())
    eps = (hi - lo) * 1e-9
    out = []
    for loc, lab in zip(axis.get_majorticklocs(), axis.get_majorticklabels()):
        if lo - eps <= loc <= hi + eps and lab.get_visible() and lab.get_text().strip():
            out.append(lab)
    return out


def _home(t, box):
    """Where a text belongs (pixels): for an annotation of a data point that point, else ``_anchor``. A label whose
    point lies inside the plot belongs inside it, wherever its offset put the text."""
    from matplotlib.text import Annotation
    if isinstance(t, Annotation) and t.xycoords == "data" and t.axes is not None:
        try:
            x, y = t.axes.transData.transform(t.xy)
            if x == x and y == y:
                return float(x), float(y)
        except Exception:
            pass
    return _anchor(t, box)


def _anchor(t, box):
    """Where a text is placed (pixels): the point its position names; the middle of its box if that fails."""
    try:
        x, y = t.get_transform().transform(t.get_unitless_position())
        if x == x and y == y:
            return float(x), float(y)
    except Exception:
        pass
    return (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2


def layout_faults(fig, min_px: float = 2.0) -> list:
    """What breaks G-3 and G-4 of docs/COMPLETENESS.md in a drawn figure, measured, not reviewed:

    - ``legend-over-data``: a legend inside a plot with drawn data points under it;
    - ``text-over-text``: two texts (annotations, tick labels, axis labels, titles, legends) that overlap;
    - ``text-over-frame``: a text that sits in a plot but runs over its frame;
    - ``text-cut``: a text cut off by its clip box.

    Each fault is {"kind", "axes", "text", "other"} (texts shortened); empty when the layout is clean. Overlaps under
    ``min_px`` pixels in either direction are ignored."""
    import math

    from matplotlib.legend import Legend
    from matplotlib.text import Text
    fig.draw_without_rendering()
    rend = fig._get_renderer()
    px = fig.dpi / 72.0
    out = []

    def short(a):
        if isinstance(a, Legend):
            return "legend: " + ", ".join(t.get_text() for t in a.get_texts())[:50]
        return (a.get_text() if hasattr(a, "get_text") else type(a).__name__).replace("\n", " ")[:50]

    def ext(a):
        try:
            e = _text_box(a, rend) if isinstance(a, Text) else a.get_window_extent(rend)
        except Exception:
            return None
        return e if e.width > 0.5 and e.height > 0.5 else None

    def over(a, b):
        return (min(a.x1, b.x1) - max(a.x0, b.x0) > min_px) and (min(a.y1, b.y1) - max(a.y0, b.y0) > min_px)

    texts = []                                       # (artist, box, axes index, group)
    for i, ax in enumerate(fig.axes):
        if not ax.get_visible():
            continue
        frame_ = ax.get_window_extent(rend)
        lg = ax.get_legend()
        if lg is not None and lg.get_visible() and lg.get_texts():
            lb = ext(lg)
            if lb is not None:
                texts.append((lg, lb, i, "legend"))
                if not _is_below(lg):
                    pts = _drawn_points(ax, rend, px)
                    n = int(((pts[:, 0] > lb.x0 + px) & (pts[:, 0] < lb.x1 - px)
                             & (pts[:, 1] > lb.y0 + px) & (pts[:, 1] < lb.y1 - px)).sum()) if len(pts) else 0
                    if n:
                        out.append({"kind": "legend-over-data", "axes": i, "text": short(lg), "other": f"{n} points"})
        for t in ax.texts:
            if not t.get_visible() or not t.get_text().strip():
                continue
            b = ext(t)
            if b is None:
                continue
            texts.append((t, b, i, "text"))
            cb = t.get_clip_box() if t.get_clip_on() else None
            if cb is not None and (b.x0 < cb.x0 - min_px or b.x1 > cb.x1 + min_px
                                   or b.y0 < cb.y0 - min_px or b.y1 > cb.y1 + min_px):
                out.append({"kind": "text-cut", "axes": i, "text": short(t), "other": "clip box"})
            elif ax.axison and frame_.contains(*_home(t, b)) and (
                    b.x0 < frame_.x0 - min_px or b.x1 > frame_.x1 + min_px
                    or b.y0 < frame_.y0 - min_px or b.y1 > frame_.y1 + min_px):
                out.append({"kind": "text-over-frame", "axes": i, "text": short(t), "other": "frame"})
        if ax.axison:
            for axis, g in ((ax.xaxis, "xtick"), (ax.yaxis, "ytick")):
                for lab in _drawn_ticklabels(axis):
                    b = ext(lab)
                    if b is not None:
                        texts.append((lab, b, i, g))
                if axis.get_visible() and axis.label.get_visible() and axis.label.get_text().strip():
                    b = ext(axis.label)
                    if b is not None:
                        texts.append((axis.label, b, i, g + "-label"))
        for ttl in (ax.title, ax._left_title, ax._right_title):
            if ttl.get_visible() and ttl.get_text().strip():
                b = ext(ttl)
                if b is not None:
                    texts.append((ttl, b, i, "title"))
    for lg in fig.legends:
        b = ext(lg) if lg.get_visible() else None
        if b is not None:
            texts.append((lg, b, -1, "legend"))
    for t in fig.texts:
        b = ext(t) if t.get_visible() and t.get_text().strip() else None
        if b is not None:
            texts.append((t, b, -1, "text"))
    def slanted_clear(a, ba, c, bc):
        """Two slanted tick labels of one axis: their upright boxes overlap, the text does not when the labels lie
        further apart across their direction than a line of text is high."""
        ra, rc = a.get_rotation() % 180, c.get_rotation() % 180
        if not (ra % 90) or abs(ra - rc) > 1e-6:
            return False
        th = math.radians(ra)
        (xa, ya), (xc, yc) = _anchor(a, ba), _anchor(c, bc)
        gap = abs(-(xa - xc) * math.sin(th) + (ya - yc) * math.cos(th))
        return gap >= 0.9 * max(float(a.get_fontsize()), float(c.get_fontsize())) * px

    for j in range(len(texts)):
        a, ba, ia, ga = texts[j]
        for k in range(j + 1, len(texts)):
            c, bc, ic, gc = texts[k]
            if ga == gc and ia == ic and ga in ("xtick", "ytick") and slanted_clear(a, ba, c, bc):
                continue
            if over(ba, bc):
                out.append({"kind": "text-over-text", "axes": ia, "text": short(a), "other": short(c)})
    return out


def frame(fig, crop=None):
    """The region a styled figure is saved with (inches): the tight box with matplotlib's usual padding, cut by
    ``crop`` [left, top, right, bottom] as shares of that box. PDF and PNG use the same region."""
    import matplotlib
    from matplotlib.transforms import Bbox
    fig.draw_without_rendering()
    bb = fig.get_tightbbox().padded(matplotlib.rcParams.get("savefig.pad_inches", 0.1) or 0.0)
    if crop:
        l, t, r, b = crop
        w, h = bb.width, bb.height
        bb = Bbox.from_extents(bb.x0 + l * w, bb.y0 + b * h, bb.x1 - r * w, bb.y1 - t * h)
    return bb


def boxes(fig, bb) -> list:
    """Per axes where it sits in an image saved with region ``bb`` (shares of the image, from top left:
    [x0, y0, x1, y1]) with its current limits and scales; the editing window maps a dragged box to data with it."""
    out = []
    for ax in fig.axes:
        if not ax.get_visible() or not ax.axison:
            out.append(None)
            continue
        e = ax.get_window_extent()
        dpi = fig.dpi
        x0, x1 = e.x0 / dpi, e.x1 / dpi
        y0, y1 = e.y0 / dpi, e.y1 / dpi
        f = lambda v: round(float(v), 5)
        out.append({"box": [f((x0 - bb.x0) / bb.width), f((bb.y1 - y1) / bb.height), f((x1 - bb.x0) / bb.width),
                            f((bb.y1 - y0) / bb.height)],
                    "xlim": [float(v) for v in ax.get_xlim()], "ylim": [float(v) for v in ax.get_ylim()],
                    "xscale": ax.get_xscale(), "yscale": ax.get_yscale()})
    return out


def live_info(fig, bb, max_points: int = 1200, max_series: int = 14) -> dict:
    """What a module's plot needs to stay interactive on a drawn figure: per axes its place, limits, labels and units; the
    drawn curves (thinned) for the readout under the cursor; where the legends are."""
    import numpy as np
    import laboverlay
    axes = boxes(fig, bb)
    series = []
    for i, ax in enumerate(fig.axes):
        if axes[i] is None and ax.get_visible():     # an image without a frame is still a surface to work on
            e, d = ax.get_window_extent(), fig.dpi
            axes[i] = {"box": [round(float((e.x0 / d - bb.x0) / bb.width), 5), round(float((bb.y1 - e.y1 / d) / bb.height), 5),
                               round(float((e.x1 / d - bb.x0) / bb.width), 5), round(float((bb.y1 - e.y0 / d) / bb.height), 5)],
                       "xlim": [float(v) for v in ax.get_xlim()], "ylim": [float(v) for v in ax.get_ylim()],
                       "xscale": ax.get_xscale(), "yscale": ax.get_yscale()}
        if axes[i] is None:
            continue
        axes[i].update({"xlabel": _plain(ax.get_xlabel(), 120), "ylabel": _plain(ax.get_ylabel(), 120),
                        "xunit": laboverlay.axis_unit(laboverlay._label_of(fig, ax, "x")),
                        "yunit": laboverlay.axis_unit(ax.get_ylabel())})
        found = [(ln.get_label() or "", ln.get_color(), ln.get_xydata()) for ln in ax.get_lines()
                 if ln.get_visible() and ln.get_transform().contains_branch(ax.transData)]
        for c in ax.collections:
            if not c.get_visible() or not hasattr(c, "get_offsets") or not c.get_offset_transform().contains_branch(ax.transData):
                continue
            pts = np.asarray(c.get_offsets(), float)
            if pts.ndim == 2 and len(pts) and pts.shape[1] == 2:
                fc = c.get_facecolor()
                found.append((c.get_label() or "", tuple(fc[0]) if len(fc) else "#333333", pts))
        for label, color, xy in found:
            named = bool(label) and not label.startswith("_")
            xy = np.asarray(xy, float)
            if xy.ndim != 2 or len(xy) < (1 if named else 8) or len(series) >= max_series:
                continue
            xy = xy[np.isfinite(xy).all(axis=1)]
            if not len(xy):
                continue
            if len(xy) > max_points:
                xs, ys = laboverlay.thin(xy[:, 0].tolist(), xy[:, 1].tolist(), max_points)
            else:
                xs, ys = xy[:, 0].tolist(), xy[:, 1].tolist()
            try:
                import matplotlib.colors as mc
                hexc = mc.to_hex(color)
            except ValueError:
                hexc = "#333333"
            series.append({"ax": i, "label": _plain(label, 60) if named else "", "color": hexc,
                           "x": [float(f"{v:.7g}") for v in xs], "y": [float(f"{v:.7g}") for v in ys]})
    return {"axes": axes, "series": series, "legends": legend_boxes(fig, bb), "texts": value_texts(fig, bb)}


_EXPLAIN_FIELDS = ("key", "eq", "eqn", "label", "kind")


def explain(owner, text: str, **info) -> None:
    """Says which value a label or legend entry of a chart shows, so that its result disclosure needs no guessing:
    ``key`` (a value of the module's catalogue) or ``eq``/``eqn``/``label`` (a number the chart calculated itself).
    ``owner`` is the figure or one of its axes; ``text`` is the label text, or one line of a multi-line label."""
    fig = getattr(owner, "figure", owner)
    fig = getattr(fig, "figure", fig)                         # a subfigure: its root figure
    book = fig.__dict__.setdefault("_lab_explain", {})
    new = {k: v for k, v in info.items() if k in _EXPLAIN_FIELDS and v not in (None, "")}
    book[text] = new if book.get(text, new) == new else {}    # the same text for two values: the window matches instead


def value_texts(fig, bb, limit: int = 80) -> list:
    """Labels and legend entries that hold a number, where they sit in an image saved with region ``bb`` (shares from top
    left), so that the number can open its result disclosure. Axis ticks are a scale, not results, and are left out.
    A label of several lines gives one box per line; what ``explain`` registered for a text goes with its box."""
    book = getattr(fig, "_lab_explain", None) or {}
    out = []
    legends = list(getattr(fig, "legends", []) or [])
    for i, ax in enumerate(fig.axes):
        if not ax.get_visible():
            continue
        items = list(ax.texts)
        if ax.get_legend() is not None:
            items += list(ax.get_legend().get_texts())
        out.extend((i, t) for t in items)
    out.extend((0, t) for lg in legends for t in lg.get_texts())
    boxes_ = []
    for i, t in out:
        if not t.get_visible() or len(boxes_) >= limit:
            continue
        raw = t.get_text()
        if not any(c.isdigit() for c in raw):
            continue
        try:
            e = t.get_window_extent()
        except (RuntimeError, ValueError):
            continue
        d = fig.dpi
        x0, x1 = (e.x0 / d - bb.x0) / bb.width, (e.x1 / d - bb.x0) / bb.width
        top, bottom = (bb.y1 - e.y1 / d) / bb.height, (bb.y1 - e.y0 / d) / bb.height
        lines = raw.split("\n")
        h = (bottom - top) / len(lines)
        for j, line in enumerate(lines):
            text = _plain(line, 140)
            if not any(c.isdigit() for c in text) or len(boxes_) >= limit:
                continue
            box = {"ax": i, "text": text, "box": [round(float(x0), 5), round(float(top + j * h), 5), round(float(x1), 5), round(float(top + (j + 1) * h), 5)]}
            box.update(book.get(line) or book.get(raw) or {})
            boxes_.append(box)
    return boxes_


def point_boxes(fig, bb) -> list:
    """The points that can be left out of a fit (``ax._lab_points``, see labcompose.points_option) where they sit in an
    image saved with region ``bb`` (shares from top left). ``panel``: 1 for the second panel of a combination."""
    second = set(fig.subfigs[1].axes) if len(fig.subfigs) > 1 else set()
    out = []
    for ax in fig.axes:
        sets = getattr(ax, "_lab_points", None) or []        # one dict, or a list when a plot has several fits
        for d in [sets] if isinstance(sets, dict) else sets:
            for pid, x, y in d["points"]:
                px, py = ax.transData.transform((x, y))
                if not ax.bbox.contains(px, py):             # zoomed out of view
                    continue
                out.append({"option": d["option"], "id": str(pid), "panel": 1 if ax in second else 0,
                            "x": round((px / fig.dpi - bb.x0) / bb.width, 5), "y": round((bb.y1 - py / fig.dpi) / bb.height, 5)})
    return out


def tag(fig, items=None) -> dict:
    """SVG ids for the editing window's instant preview (CS-01): every drawn element gets ``cel<n>`` (``cel<n>-<k>``
    when it has several artists, e.g. bars) and the axis labels ``cax<i>x``/``cax<i>y``. Call before ``apply`` so the
    keys are those of the figure as drawn. Returns {element key: [ids]} plus "@xlabel<i>"/"@ylabel<i>"."""
    out = {}
    for n, it in enumerate(items if items is not None else inventory(fig)):
        arts = it["artists"]
        ids = [f"cel{n}"] if len(arts) == 1 else [f"cel{n}-{k}" for k in range(min(len(arts), 200))]
        for a, gid in zip(arts, ids):
            a.set_gid(gid)
        out[it["key"]] = ids
    for i, ax in enumerate(fig.axes):
        ax.xaxis.label.set_gid(f"cax{i}x")
        ax.yaxis.label.set_gid(f"cax{i}y")
        out[f"@xlabel{i}"] = [f"cax{i}x"]
        out[f"@ylabel{i}"] = [f"cax{i}y"]
    return out


def describe(fig) -> dict:
    """What the editing window offers for a figure: size, per axes the labels, limits and scales, the named series
    with their colours, every drawn element (``elements``), whether there is a legend and a title, and the fonts."""
    w, h = fig.get_size_inches()
    axes, series = [], []
    seen = set()
    for ax in fig.axes:
        if not ax.get_visible() or not ax.axison:
            axes.append({})
            continue
        axes.append({"xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(), "xlim": [round(float(v), 6) for v in ax.get_xlim()],
                     "ylim": [round(float(v), 6) for v in ax.get_ylim()], "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
                     "legend": ax.get_legend() is not None, "grid": any(l.get_visible() for l in ax.get_xgridlines() + ax.get_ygridlines())})
        for art in _data_artists(ax):
            lab = art.get_label() or ""
            if lab.startswith("_") or lab in seen:
                continue
            seen.add(lab)
            series.append({"label": lab, "color": _color_of(art)})
    elements = []
    counts = {g: 0 for g in GROUPS}
    for it in inventory(fig):
        a = it["artists"][0] if it["artists"] else None
        e = {"key": it["key"], "ax": it["ax"], "kind": it["kind"], "text": it["text"], "named": it["named"],
             "group": it.get("group"), "color": _color_of(a) if a is not None else None,
             "visible": bool(a.get_visible()) if a is not None else True}
        if it.get("raw") is not None:
            e["raw"] = str(it["raw"])[:1000]        # the full text, for find and replace (CS-04)
        if it.get("part"):
            e["part"] = it["part"]
        elements.append(e)
        if it.get("group") in counts:
            counts[it["group"]] += 1
    for ax in fig.axes:
        if ax.get_visible() and ax.axison:
            counts["axis_labels"] += sum(1 for t in (ax.xaxis.label, ax.yaxis.label) if t.get_text())
            counts["tick_labels"] += 1
            lgd = ax.get_legend()
            if lgd is not None:
                counts["series_names"] += len(lgd.get_texts())
    title = fig._suptitle.get_text() if getattr(fig, "_suptitle", None) is not None else (fig.axes[0].get_title() if fig.axes else "")
    ax0 = next((a for a in fig.axes if a.get_visible() and a.axison), None)
    frame_cols = {}
    try:
        frame_cols = {"background": _hex(fig.patch.get_facecolor())}
        if ax0 is not None:
            frame_cols.update(plot=_hex(ax0.get_facecolor()), axes=_hex(next(iter(ax0.spines.values())).get_edgecolor()),
                              text=_hex(ax0.xaxis.label.get_color()),
                              ticks=_hex(ax0.xaxis.get_major_ticks()[0].tick1line.get_color()) if ax0.xaxis.get_major_ticks() else None,
                              grid=_hex(ax0.xaxis.get_major_ticks()[0].gridline.get_color()) if ax0.xaxis.get_major_ticks() else None)
    except Exception:
        pass
    return {"width_mm": round(float(w) * 25.4, 1), "aspect": round(float(h / w), 3) if w else 0.7, "axes": axes, "series": series,
            "elements": elements, "groups": counts, "colors": frame_cols, "title": title, "fonts": font_names()}
