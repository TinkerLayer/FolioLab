"""Every layer type: one function per type that draws a Frame on an axes.

A drawing function returns `Drawn`: the artists (for the report's parts and the hit map) and the legend entries. All calls
go through the Recorder, so the standalone script gets the same figure.
"""
from __future__ import annotations

import math
from statistics import NormalDist

import matplotlib
import numpy as np
from matplotlib.collections import LineCollection

from . import formula as FX
from .axes import safe_text
from .doc import LIMITS, check_printf
from .messages import DiagError, FormulaError, Notes
from .record import Recorder
from .tables import Frame

_MPL = tuple(int(x) for x in matplotlib.__version__.split(".")[:2])


class Drawn:
    def __init__(self, artists=None, pairs=None):
        self.artists = artists or []
        self.pairs = pairs or []                   # [(handle, label)]


class Ctx:
    """What a drawing function needs: the figure, the recorder, the palette, warnings."""

    def __init__(self, fig, rec: Recorder, palette: list, notes: Notes, lang: str, base_lw: float, base_ms: float, font_pt: float):
        self.fig, self.rec, self.palette, self.notes, self.lang = fig, rec, palette, notes, lang
        self.lw, self.ms, self.font_pt = base_lw, base_ms, font_pt
        self._i = 0

    def next_color(self) -> str:
        c = self.palette[self._i % len(self.palette)]
        self._i += 1
        return c

    def color(self, layer: dict) -> str:
        return layer["style"].get("color") or self.next_color()

    def draw(self, ax, method: str, layer: dict, *a, **kw):
        """A drawing call with the layer's filtered `extra` settings. Settings the call refuses are dropped with a warning."""
        extra = layer.get("extra") or {}
        if not extra:
            return self.rec.call(ax, method, *a, **kw)
        try:
            return self.rec.call(ax, method, *a, **{**kw, **extra})
        except (TypeError, ValueError, AttributeError, KeyError) as e:
            self.notes.add(f"Ebene {layer['id']}: Zusatzeinstellungen nicht anwendbar ({e}).",
                           f"Layer {layer['id']}: extra settings cannot be applied ({e}).", layer["id"])
            return self.rec.call(ax, method, *a, **kw)

    def colorbar(self, ax, mappable, layer: dict, label: str = "") -> None:
        if layer["opts"].get("colorbar") is False:
            return
        kw = {"ax": ax}
        if label:
            kw["label"] = safe_text(label)
        try:
            self.rec.call(self.fig, "colorbar", mappable, **kw)
        except (ValueError, AttributeError, TypeError) as e:
            self.notes.add(f"Ebene {layer['id']}: Farbskala nicht gezeichnet ({e}).",
                           f"Layer {layer['id']}: colour bar not drawn ({e}).", layer["id"])


# ------------------------------------------------------------------------------ small helpers
def _opt_f(o: dict, k: str, default=None, lo=None, hi=None):
    v = o.get(k, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        return default
    v = float(v)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _x(f: Frame) -> np.ndarray:
    x = f.get("x")
    return np.arange(1, f.n + 1, dtype=float) if x is None else x


def _need(f: Frame, layer: dict, *roles) -> bool:
    missing = [r for r in roles if f.get(r) is None]
    if missing or f.n == 0:
        if missing:
            names = ", ".join(missing)
            raise DiagError(f"Ebene {layer['id']} ({layer['type']}): es fehlt {names}.",
                            f"Layer {layer['id']} ({layer['type']}): {names} is missing.")
        return False
    return True


def _line_kw(ctx: Ctx, layer: dict, color, label=None) -> dict:
    st = layer["style"]
    kw = {"color": color, "linewidth": st.get("lw", ctx.lw), "linestyle": st.get("ls") or "-"}
    if st.get("marker") and st["marker"] != "none":
        kw["marker"] = st["marker"]
        kw["markersize"] = st.get("ms", ctx.ms)
        if st.get("facecolor"):
            kw["markerfacecolor"] = st["facecolor"]
        if st.get("edgecolor"):
            kw["markeredgecolor"] = st["edgecolor"]
        if "mew" in st:
            kw["markeredgewidth"] = st["mew"]
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    return kw


def _fill_kw(ctx: Ctx, layer: dict, color, default_alpha=None, label=None) -> dict:
    st = layer["style"]
    kw = {"facecolor": st.get("facecolor") or color}
    alpha = st.get("alpha", default_alpha)
    if alpha is not None:
        kw["alpha"] = alpha
    kw["edgecolor"] = st.get("edgecolor") or "none"
    if st.get("edgecolor"):
        kw["linewidth"] = st.get("lw", ctx.lw * 0.6)
    if st.get("hatch"):
        kw["hatch"] = st["hatch"]
        if not st.get("edgecolor"):
            kw["edgecolor"] = color
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    return kw


def _scatter_kw(ctx: Ctx, layer: dict, f: Frame, color, label=None, sizes=None, colors=None) -> dict:
    st = layer["style"]
    kw = {"marker": st.get("marker") if st.get("marker") not in (None, "", "none") else "o"}
    kw["s"] = sizes if sizes is not None else st.get("ms", ctx.ms) ** 2
    if colors is not None:
        kw["c"] = colors
        kw["cmap"] = st.get("cmap") or "viridis"
        if "vmin" in st:
            kw["vmin"] = st["vmin"]
        if "vmax" in st:
            kw["vmax"] = st["vmax"]
    else:
        kw["color"] = st.get("facecolor") or color
    if st.get("edgecolor"):
        kw["edgecolors"] = st["edgecolor"]
        kw["linewidths"] = st.get("mew", 0.5)
    elif kw["marker"] not in ("+", "x", "1", "2", "3", "4", "|", "_"):
        kw["linewidths"] = 0
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    return kw


def _sizes(f: Frame, layer: dict, ctx: Ctx):
    s = f.get("size_by")
    if s is None:
        return None
    o = layer["opts"]
    lo, hi = _opt_f(o, "size_min", 12.0, 0.5, 2000), _opt_f(o, "size_max", 220.0, 1, 4000)
    v = np.asarray(s, float)
    good = v[np.isfinite(v)]
    if good.size == 0:
        return np.full(v.shape, lo)
    a, b = good.min(), good.max()
    t = np.zeros(v.shape) if b == a else (np.nan_to_num(v, nan=a) - a) / (b - a)
    return lo + t * (hi - lo)


def errorbars(ctx: Ctx, ax, f: Frame, layer: dict, color, horizontal: bool = False, x=None, y=None) -> list:
    has_y, has_x = "yerr_lo" in f.c, "xerr_lo" in f.c
    if not (has_y or has_x) or f.n == 0:
        return []
    st = layer["style"]
    xs = _x(f) if x is None else x
    ys = f.get("y") if y is None else y
    if ys is None:
        return []
    xe = [f["xerr_lo"], f["xerr_hi"]] if has_x else None
    ye = [f["yerr_lo"], f["yerr_hi"]] if has_y else None
    if horizontal:
        xs, ys, xe, ye = ys, xs, ye, xe
    kw = {"fmt": "none", "ecolor": st.get("ecolor") or color, "elinewidth": st.get("elw", ctx.lw * 0.7),
          "capsize": st.get("capsize", 2.0)}
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    out = ctx.rec.call(ax, "errorbar", xs, ys, yerr=ye, xerr=xe, **kw)
    return list(out.lines[1]) + list(out.lines[2])


def _cat_ticks(ctx: Ctx, ax, cats, axis: str = "x") -> None:
    if not cats or len(cats) > 200:
        return
    ctx.rec.call(ax, f"set_{axis}ticks", list(range(len(cats))))
    ctx.rec.call(ax, f"set_{axis}ticklabels", [safe_text(c) for c in cats])
    ax._diag_named = set(getattr(ax, "_diag_named", ())) | {axis}


# ------------------------------------------------------------------------------ KDE and grids (numpy only)
def kde(v: np.ndarray, grid: np.ndarray, bw=None) -> np.ndarray:
    """Gaussian kernel density. Bandwidth: Silverman's rule of thumb unless given. Many points are binned first."""
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    n = v.size
    if n < 2:
        return np.zeros_like(grid)
    s = float(np.std(v, ddof=1))
    q75, q25 = np.percentile(v, [75, 25])
    spread = min(s, (q75 - q25) / 1.34) or s or 1.0
    h = float(bw) if bw else 0.9 * spread * n ** (-0.2)
    h = h if h > 0 else 1.0
    if n > 4000:
        counts, edges = np.histogram(v, bins=4096)
        pts, w = 0.5 * (edges[1:] + edges[:-1]), counts / n
    else:
        pts, w = v, np.full(n, 1.0 / n)
    out = np.zeros_like(grid, dtype=float)
    for i in range(0, len(pts), 512):
        d = (grid[:, None] - pts[i:i + 512]) / h
        out += (np.exp(-0.5 * d * d) * w[i:i + 512]).sum(axis=1)
    return out / (h * math.sqrt(2 * math.pi))


def grid_xyz(f: Frame, layer: dict, zkey: str = "z"):
    """(X, Y, Z) on a regular grid, from a long table (x, y, z) or a matrix (`ys` columns, one row per y)."""
    o = layer["opts"]
    if f.series:
        Z = np.column_stack([f["ys:" + k] for k, _, _ in f.series])
        ny, nx = Z.shape
        if nx * ny > LIMITS["grid_points"]:
            raise DiagError(f"Raster zu gross ({nx} × {ny}).", f"Grid too large ({nx} × {ny}).")
        x0, x1 = _opt_f(o, "x0", 0.0), _opt_f(o, "x1", nx - 1.0)
        X = np.linspace(x0, x1, nx)
        Y = f["y"] if "y" in f.c and f["y"].size == ny else np.arange(ny, dtype=float)
        if Y.size > 1 and Y[0] > Y[-1]:
            Y, Z = Y[::-1], Z[::-1]
        return X, Y, Z
    x, y, z = f.get("x"), f.get("y"), f.get(zkey)
    if x is None or y is None or z is None:
        raise DiagError(f"Ebene {layer['id']}: x, y und z (oder eine Matrix) nötig.",
                        f"Layer {layer['id']}: x, y and z (or a matrix) are needed.")
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    x, y, z = x[ok], y[ok], z[ok]
    if x.size < 3:
        raise DiagError(f"Ebene {layer['id']}: zu wenige Punkte für ein Raster.",
                        f"Layer {layer['id']}: too few points for a grid.")
    ux, ix = np.unique(x, return_inverse=True)
    uy, iy = np.unique(y, return_inverse=True)
    if ux.size * uy.size > LIMITS["grid_points"]:
        raise DiagError(f"Raster zu gross ({ux.size} × {uy.size}).", f"Grid too large ({ux.size} × {uy.size}).")
    if x.size >= ux.size * uy.size and ux.size > 1 and uy.size > 1:
        sums, counts = np.zeros((uy.size, ux.size)), np.zeros((uy.size, ux.size))
        np.add.at(sums, (iy, ix), z)
        np.add.at(counts, (iy, ix), 1)
        if (counts > 0).all():
            return ux, uy, sums / counts
    import matplotlib.tri as mtri
    nx, ny = int(_opt_f(o, "nx", 120, 8, 500)), int(_opt_f(o, "ny", 120, 8, 500))
    X = np.linspace(x.min(), x.max(), nx)
    Y = np.linspace(y.min(), y.max(), ny)
    GX, GY = np.meshgrid(X, Y)
    try:
        Z = mtri.LinearTriInterpolator(mtri.Triangulation(x, y), z)(GX, GY)
    except (RuntimeError, ValueError):
        raise DiagError(f"Ebene {layer['id']}: Punkte lassen sich nicht zu einem Raster verbinden.",
                        f"Layer {layer['id']}: the points cannot be joined to a grid.") from None
    return X, Y, np.ma.filled(Z, np.nan)


def _groups(f: Frame, layer: dict):
    """(names, [values]) for box, violin and strip: the `ys` columns, or y split by a category column."""
    if f.series:
        names = [name for _, name, _ in f.series]
        vals = [f["ys:" + k] for k, _, _ in f.series]
    elif f.cats and "y" in f.c:
        names = list(f.cats)
        vals = [f["y"][f["x"] == i] for i in range(len(names))]
    elif "y" in f.c:
        names = [layer.get("label") or ""]
        vals = [f["y"]]
    else:
        raise DiagError(f"Ebene {layer['id']}: es fehlen Werte (y oder mehrere Spalten).",
                        f"Layer {layer['id']}: values are missing (y or several columns).")
    vals = [np.asarray(v, float)[np.isfinite(v)] for v in vals]
    return names, vals


# ------------------------------------------------------------------------------ lines and points
def d_line(ctx, ax, f, layer, label):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    x, y = _x(f), f["y"]
    if f.get("color_by") is not None and x.size > 1:
        st = layer["style"]
        pts = np.column_stack([x, y])
        segs = np.stack([pts[:-1], pts[1:]], axis=1)
        c = f["color_by"]
        kw = {"cmap": st.get("cmap") or "viridis", "linewidths": st.get("lw", ctx.lw), "array": 0.5 * (c[:-1] + c[1:])}
        if "alpha" in st:
            kw["alpha"] = st["alpha"]
        if "zorder" in st:
            kw["zorder"] = st["zorder"]
        lc = ctx.rec.new("LineCollection", LineCollection, segs, **kw)
        ctx.rec.call(ax, "add_collection", lc)
        ctx.rec.call(ax, "autoscale_view")
        if label:
            lc.set_label(label)
        ctx.colorbar(ax, lc, layer)
        return Drawn([lc], [(lc, label)] if label else [])
    lines = ctx.draw(ax, "plot", layer, x, y, **_line_kw(ctx, layer, color, label))
    arts = list(lines) + errorbars(ctx, ax, f, layer, color)
    return Drawn(arts, [(lines[0], label)] if label else [])


def d_scatter(ctx, ax, f, layer, label):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    cs = f.get("color_by")
    pc = ctx.draw(ax, "scatter", layer, _x(f), f["y"], **_scatter_kw(ctx, layer, f, color, label, _sizes(f, layer, ctx), cs))
    if cs is not None:
        ctx.colorbar(ax, pc, layer)
    arts = [pc] + errorbars(ctx, ax, f, layer, color)
    return Drawn(arts, [(pc, label)] if label else [])


def d_bubble(ctx, ax, f, layer, label):
    if f.get("size_by") is None:
        raise DiagError(f"Ebene {layer['id']}: Blasen brauchen eine Grössenspalte.",
                        f"Layer {layer['id']}: bubbles need a size column.")
    if "alpha" not in layer["style"]:
        layer = {**layer, "style": {**layer["style"], "alpha": 0.6}}
    return d_scatter(ctx, ax, f, layer, label)


def d_cmap_scatter(ctx, ax, f, layer, label):
    if f.get("color_by") is None:
        raise DiagError(f"Ebene {layer['id']}: es fehlt die Farbspalte.", f"Layer {layer['id']}: the colour column is missing.")
    return d_scatter(ctx, ax, f, layer, label)


def d_step(ctx, ax, f, layer, label):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    where = layer["opts"].get("where") if layer["opts"].get("where") in ("pre", "post", "mid") else "mid"
    lines = ctx.draw(ax, "step", layer, _x(f), f["y"], where=where, **_line_kw(ctx, layer, color, label))
    arts = list(lines) + errorbars(ctx, ax, f, layer, color)
    return Drawn(arts, [(lines[0], label)] if label else [])


def d_stem(ctx, ax, f, layer, label):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    st = layer["style"]
    x, y = _x(f), f["y"]
    base = _opt_f(layer["opts"], "base", 0.0)
    kw = {"colors": color, "linewidths": st.get("lw", ctx.lw)}
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    v = ctx.rec.call(ax, "vlines", x, base, y, **kw)
    mk = {"linestyle": "none", "marker": st.get("marker") if st.get("marker") not in (None, "", "none") else "o",
          "markersize": st.get("ms", ctx.ms), "color": color}
    if "alpha" in st:
        mk["alpha"] = st["alpha"]
    if "zorder" in st:
        mk["zorder"] = st["zorder"]
    if label:
        mk["label"] = label
    pts = ctx.draw(ax, "plot", layer, x, y, **mk)
    b = ctx.rec.call(ax, "axhline", base, color=color, linewidth=st.get("lw", ctx.lw) * 0.6)
    arts = [v, b] + list(pts) + errorbars(ctx, ax, f, layer, color)
    return Drawn(arts, [(pts[0], label)] if label else [])


def d_area(ctx, ax, f, layer, label):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    base = _opt_f(layer["opts"], "base", 0.0)
    pc = ctx.draw(ax, "fill_between", layer, _x(f), base, f["y"], **_fill_kw(ctx, layer, color, 0.45, label))
    return Drawn([pc], [(pc, label)] if label else [])


def d_band(ctx, ax, f, layer, label):
    if not _need(f, layer, "y", "y2"):
        return Drawn()
    color = ctx.color(layer)
    pc = ctx.draw(ax, "fill_between", layer, _x(f), f["y"], f["y2"], **_fill_kw(ctx, layer, color, 0.3, label))
    return Drawn([pc], [(pc, label)] if label else [])


def _bar_width(x, o) -> float:
    w = _opt_f(o, "width")
    if w:
        return w
    u = np.unique(x[np.isfinite(x)])
    return 0.8 * float(np.min(np.diff(u))) if u.size > 1 else 0.8


def d_bar(ctx, ax, f, layer, label, horizontal=False):
    if not _need(f, layer, "y"):
        return Drawn()
    color = ctx.color(layer)
    st = layer["style"]
    x, y = _x(f), f["y"]
    kw = {"color": st.get("facecolor") or color}
    if st.get("edgecolor"):
        kw["edgecolor"] = st["edgecolor"]
        kw["linewidth"] = st.get("lw", ctx.lw * 0.6)
    if st.get("hatch"):
        kw["hatch"] = st["hatch"]
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    w = _bar_width(x, layer["opts"])
    bars = ctx.draw(ax, "barh" if horizontal else "bar", layer, x, y, w, **kw)
    arts = list(bars) + errorbars(ctx, ax, f, layer, st.get("ecolor") or "#333333", horizontal, x, y)
    _cat_ticks(ctx, ax, f.cats, "y" if horizontal else "x")
    return Drawn(arts, [(bars, label)] if label else [])


def d_barh(ctx, ax, f, layer, label):
    return d_bar(ctx, ax, f, layer, label, True)


def _series_or_y(f: Frame, layer: dict, label: str):
    if f.series:
        return [(name + (f" [{unit}]" if unit else ""), f["ys:" + k]) for k, name, unit in f.series]
    if "y" in f.c:
        return [(label, f["y"])]
    raise DiagError(f"Ebene {layer['id']}: es fehlen Werte (y oder mehrere Spalten).",
                    f"Layer {layer['id']}: values are missing (y or several columns).")


def d_bar_stacked(ctx, ax, f, layer, label):
    series = _series_or_y(f, layer, label)
    x = _x(f)
    w = _bar_width(x, layer["opts"])
    st = layer["style"]
    bottom = np.zeros(x.size)
    arts, pairs = [], []
    for name, y in series:
        color = ctx.next_color() if not (len(series) == 1 and st.get("color")) else st["color"]
        y = np.nan_to_num(y, nan=0.0)
        kw = {"bottom": bottom.copy(), "color": color, "label": name or None}
        if st.get("edgecolor"):
            kw["edgecolor"] = st["edgecolor"]
        if "alpha" in st:
            kw["alpha"] = st["alpha"]
        if "zorder" in st:
            kw["zorder"] = st["zorder"]
        bars = ctx.draw(ax, "bar", layer, x, y, w, **{k: v for k, v in kw.items() if v is not None})
        bottom = bottom + y
        arts.extend(list(bars))
        if name:
            pairs.append((bars, name))
    _cat_ticks(ctx, ax, f.cats)
    return Drawn(arts, pairs)


def d_area_stacked(ctx, ax, f, layer, label):
    series = _series_or_y(f, layer, label)
    x = _x(f)
    order = np.argsort(x, kind="stable")
    st = layer["style"]
    ys = [np.nan_to_num(y[order], nan=0.0) for _, y in series]
    colors = [ctx.next_color() for _ in series]
    kw = {"colors": colors, "alpha": st.get("alpha", 0.75)}
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    polys = ctx.draw(ax, "stackplot", layer, x[order], *ys, labels=[n or "_nolegend_" for n, _ in series], **kw)
    pairs = [(p, n) for p, (n, _) in zip(polys, series) if n]
    return Drawn(list(polys), pairs)


# ------------------------------------------------------------------------------ distributions
def _values(f: Frame, layer: dict) -> np.ndarray:
    v = f.get("y") if f.get("y") is not None else f.get("x")
    if v is None:
        raise DiagError(f"Ebene {layer['id']}: es fehlt eine Wertespalte.", f"Layer {layer['id']}: a value column is missing.")
    return np.asarray(v, float)[np.isfinite(v)]


def d_hist(ctx, ax, f, layer, label):
    v = _values(f, layer)
    if v.size == 0:
        return Drawn()
    color = ctx.color(layer)
    o, st = layer["opts"], layer["style"]
    bins = o.get("bins", "auto")
    if isinstance(bins, (int, float)) and not isinstance(bins, bool):
        bins = max(1, min(int(bins), 2000))
    elif isinstance(bins, list):
        bins = sorted(float(b) for b in bins if isinstance(b, (int, float)))[:2001] or "auto"
    elif bins not in ("auto", "fd", "sturges", "sqrt", "scott", "doane", "rice"):
        bins = "auto"
    if isinstance(bins, str) and np.ptp(v) == 0:
        bins = 10
    if isinstance(bins, str) and len(np.histogram_bin_edges(v, bins)) > 2001:
        bins = 2000
    htype = o.get("histtype") if o.get("histtype") in ("bar", "step", "stepfilled") else "bar"
    kw = {"bins": bins, "density": o.get("density") is True, "cumulative": o.get("cumulative") is True, "histtype": htype,
          "orientation": "horizontal" if o.get("horizontal") is True else "vertical", "color": st.get("facecolor") or color,
          "alpha": st.get("alpha", 0.75)}
    if st.get("edgecolor"):
        kw["edgecolor"] = st["edgecolor"]
    if htype == "step":
        kw["linewidth"] = st.get("lw", ctx.lw)
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    _, _, patches = ctx.draw(ax, "hist", layer, v, **kw)
    arts = list(patches)
    handle = patches if hasattr(patches, "patches") else (patches[0] if len(patches) else None)
    return Drawn(arts, [(handle, label)] if label and handle is not None else [])


def d_ecdf(ctx, ax, f, layer, label):
    v = np.sort(_values(f, layer))
    if v.size == 0:
        return Drawn()
    color = ctx.color(layer)
    y = np.arange(1, v.size + 1) / v.size
    x = np.concatenate(([v[0]], v))
    y = np.concatenate(([0.0], y))
    kw = {k: val for k, val in _line_kw(ctx, layer, color, label).items() if k not in ("marker", "markersize")}
    lines = ctx.draw(ax, "step", layer, x, y, where="post", **kw)
    return Drawn(list(lines), [(lines[0], label)] if label else [])


def d_kde(ctx, ax, f, layer, label):
    v = _values(f, layer)
    if v.size < 2:
        raise DiagError(f"Ebene {layer['id']}: Dichte braucht mindestens zwei Werte.",
                        f"Layer {layer['id']}: a density needs at least two values.")
    color = ctx.color(layer)
    o = layer["opts"]
    span = float(np.ptp(v)) or abs(float(v[0])) or 1.0
    pad = _opt_f(o, "pad", 0.1, 0.0, 2.0) * span
    grid = np.linspace(v.min() - pad, v.max() + pad, int(_opt_f(o, "n", 400, 32, 4000)))
    d = kde(v, grid, _opt_f(o, "bw", None, 1e-300))
    kw = {k: val for k, val in _line_kw(ctx, layer, color, label).items() if k not in ("marker", "markersize")}
    lines = ctx.draw(ax, "plot", layer, grid, d, **kw)
    arts = list(lines)
    if o.get("fill") is not False:
        arts.append(ctx.rec.call(ax, "fill_between", grid, 0.0, d, color=color, alpha=layer["style"].get("alpha", 0.2),
                                 linewidth=0))
    return Drawn(arts, [(lines[0], label)] if label else [])


def _orient(horizontal: bool) -> dict:
    if _MPL >= (3, 10):
        return {"orientation": "horizontal" if horizontal else "vertical"}
    return {"vert": not horizontal}


def d_box(ctx, ax, f, layer, label):
    names, vals = _groups(f, layer)
    keep = [i for i, v in enumerate(vals) if v.size]
    if not keep:
        return Drawn()
    vals = [vals[i] for i in keep]
    names = [names[i] for i in keep]
    color = ctx.color(layer)
    st, o = layer["style"], layer["opts"]
    horizontal = o.get("horizontal") is True
    pos = list(range(len(vals)))
    alpha = st.get("alpha", 0.55)
    kw = dict(positions=pos, widths=_opt_f(o, "width", 0.6, 0.05, 2.0), patch_artist=True,
              showfliers=o.get("fliers") is not False, showmeans=o.get("means") is True,
              boxprops={"facecolor": matplotlib.colors.to_rgba(st.get("facecolor") or color, alpha), "edgecolor": color,
                        "linewidth": st.get("lw", ctx.lw * 0.8)},
              medianprops={"color": st.get("edgecolor") or "#1f1d24", "linewidth": st.get("lw", ctx.lw)},
              whiskerprops={"color": color, "linewidth": st.get("lw", ctx.lw * 0.8)},
              capprops={"color": color, "linewidth": st.get("lw", ctx.lw * 0.8)},
              flierprops={"marker": "o", "markersize": st.get("ms", ctx.ms) * 0.7, "markerfacecolor": color,
                          "markeredgecolor": "none", "alpha": 0.7},
              **_orient(horizontal))
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    out = ctx.draw(ax, "boxplot", layer, vals, **kw)
    if any(names):
        _cat_ticks(ctx, ax, names, "y" if horizontal else "x")
    arts = [a for k in ("boxes", "medians", "whiskers", "caps", "fliers", "means") for a in out.get(k, [])]
    handle = out["boxes"][0]
    if label:
        handle.set_label(label)
    return Drawn(arts, [(handle, label)] if label else [])


def d_violin(ctx, ax, f, layer, label):
    names, vals = _groups(f, layer)
    keep = [i for i, v in enumerate(vals) if v.size > 1]
    if not keep:
        return Drawn()
    vals = [vals[i] for i in keep]
    names = [names[i] for i in keep]
    color = ctx.color(layer)
    st, o = layer["style"], layer["opts"]
    horizontal = o.get("horizontal") is True
    width = _opt_f(o, "width", 0.8, 0.05, 2.0)
    arts, handle = [], None
    for i, v in enumerate(vals):
        span = float(np.ptp(v)) or abs(float(v[0])) or 1.0
        g = np.linspace(v.min() - 0.05 * span, v.max() + 0.05 * span, 200)
        d = kde(v, g, _opt_f(o, "bw", None, 1e-300))
        d = d / d.max() * width / 2 if d.max() > 0 else d
        method = "fill_between" if horizontal else "fill_betweenx"
        kw = {"facecolor": st.get("facecolor") or color, "alpha": st.get("alpha", 0.5), "edgecolor": color,
              "linewidth": st.get("lw", ctx.lw * 0.7)}
        if "zorder" in st:
            kw["zorder"] = st["zorder"]
        if label and i == 0:
            kw["label"] = label
        pc = ctx.draw(ax, method, layer, g, i - d, i + d, **kw)
        arts.append(pc)
        handle = handle or pc
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        if horizontal:
            arts.append(ctx.rec.call(ax, "vlines", med, i - width / 4, i + width / 4, colors="#1f1d24", linewidth=ctx.lw))
            arts.append(ctx.rec.call(ax, "hlines", i, q1, q3, colors="#1f1d24", linewidth=ctx.lw * 1.6))
        else:
            arts.append(ctx.rec.call(ax, "hlines", med, i - width / 4, i + width / 4, colors="#1f1d24", linewidth=ctx.lw))
            arts.append(ctx.rec.call(ax, "vlines", i, q1, q3, colors="#1f1d24", linewidth=ctx.lw * 1.6))
    if any(names):
        _cat_ticks(ctx, ax, names, "y" if horizontal else "x")
    return Drawn(arts, [(handle, label)] if label and handle is not None else [])


def d_strip(ctx, ax, f, layer, label):
    names, vals = _groups(f, layer)
    if not any(v.size for v in vals):
        return Drawn()
    color = ctx.color(layer)
    st, o = layer["style"], layer["opts"]
    horizontal = o.get("horizontal") is True
    jitter = _opt_f(o, "jitter", 0.18, 0.0, 0.5)
    rng = np.random.default_rng(7)                 # the same picture at every redraw
    arts, handle = [], None
    for i, v in enumerate(vals):
        if not v.size:
            continue
        off = i + rng.uniform(-jitter, jitter, v.size)
        kw = _scatter_kw(ctx, layer, f, color, label if handle is None else None)
        pc = ctx.draw(ax, "scatter", layer, *((v, off) if horizontal else (off, v)), **kw)
        arts.append(pc)
        handle = handle or pc
    if any(names):
        _cat_ticks(ctx, ax, names, "y" if horizontal else "x")
    return Drawn(arts, [(handle, label)] if label and handle is not None else [])


def d_qq(ctx, ax, f, layer, label):
    v = np.sort(_values(f, layer))
    if v.size < 3:
        raise DiagError(f"Ebene {layer['id']}: QQ-Diagramm braucht mindestens drei Werte.",
                        f"Layer {layer['id']}: a QQ plot needs at least three values.")
    if v.size > 5000:
        v = v[np.linspace(0, v.size - 1, 5000).round().astype(int)]
    n = v.size
    nd = NormalDist()
    q = np.asarray([nd.inv_cdf((i - 0.375) / (n + 0.25)) for i in range(1, n + 1)])     # Blom plotting positions
    color = ctx.color(layer)
    pc = ctx.draw(ax, "scatter", layer, q, v, **_scatter_kw(ctx, layer, f, color, label))
    q1, q3 = np.percentile(v, [25, 75])
    t1, t3 = nd.inv_cdf(0.25), nd.inv_cdf(0.75)
    slope = (q3 - q1) / (t3 - t1)
    line = ctx.rec.call(ax, "plot", [q[0], q[-1]], [q1 + slope * (q[0] - t1), q1 + slope * (q[-1] - t1)],
                        color="#625d6b", linewidth=ctx.lw * 0.8, linestyle="--")
    return Drawn([pc] + list(line), [(pc, label)] if label else [])


# ------------------------------------------------------------------------------ fields
def _cmap(layer: dict) -> str:
    return layer["style"].get("cmap") or "viridis"


def _vlim(layer: dict) -> dict:
    return {k: layer["style"][k] for k in ("vmin", "vmax") if k in layer["style"]}


def d_hexbin(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y"):
        return Drawn()
    o = layer["opts"]
    ok = np.isfinite(f["x"]) & np.isfinite(f["y"])
    kw = {"gridsize": int(_opt_f(o, "gridsize", 40, 4, 300)), "cmap": _cmap(layer), "mincnt": 1, **_vlim(layer)}
    if f.get("z") is not None:
        kw["C"] = f["z"][ok]
    pc = ctx.draw(ax, "hexbin", layer, f["x"][ok], f["y"][ok], **kw)
    ctx.colorbar(ax, pc, layer, "n" if f.get("z") is None else "")
    return Drawn([pc])


def d_hist2d(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y"):
        return Drawn()
    o = layer["opts"]
    ok = np.isfinite(f["x"]) & np.isfinite(f["y"])
    bins = int(_opt_f(o, "bins", 40, 2, 500))
    _, _, _, im = ctx.draw(ax, "hist2d", layer, f["x"][ok], f["y"][ok], bins=bins, cmap=_cmap(layer), cmin=1, **_vlim(layer))
    ctx.colorbar(ax, im, layer, "n")
    return Drawn([im])


def d_heatmap(ctx, ax, f, layer, label):
    X, Y, Z = grid_xyz(f, layer)
    mesh = ctx.draw(ax, "pcolormesh", layer, X, Y, Z, shading="nearest", cmap=_cmap(layer), **_vlim(layer))
    ctx.colorbar(ax, mesh, layer, layer.get("label") or "")
    if f.series and layer["opts"].get("x0") is None and len(f.series) <= 40:
        ctx.rec.call(ax, "set_xticks", list(range(len(f.series))))
        ctx.rec.call(ax, "set_xticklabels", [safe_text(n) for _, n, _ in f.series], rotation=45, ha="right")
        ax._diag_named = set(getattr(ax, "_diag_named", ())) | {"x"}
    return Drawn([mesh])


def _levels(layer: dict):
    lv = layer["opts"].get("levels", 10)
    if isinstance(lv, list):
        vals = sorted({float(v) for v in lv if isinstance(v, (int, float)) and not isinstance(v, bool)})
        return vals[:200] if len(vals) >= 2 else 10
    if isinstance(lv, (int, float)) and not isinstance(lv, bool):
        return max(2, min(int(lv), 200))
    return 10


def d_contour(ctx, ax, f, layer, label):
    X, Y, Z = grid_xyz(f, layer)
    kw = {"levels": _levels(layer), "linewidths": layer["style"].get("lw", ctx.lw * 0.8), **_vlim(layer)}
    if layer["style"].get("color"):
        kw["colors"] = layer["style"]["color"]
    else:
        kw["cmap"] = _cmap(layer)
    cs = ctx.draw(ax, "contour", layer, X, Y, Z, **kw)
    if layer["opts"].get("clabel") is not False:
        ctx.rec.call(ax, "clabel", cs, inline=True, fontsize=max(4.0, ctx.font_pt - 2))
    return Drawn([cs])


def d_contourf(ctx, ax, f, layer, label):
    X, Y, Z = grid_xyz(f, layer)
    cs = ctx.draw(ax, "contourf", layer, X, Y, Z, levels=_levels(layer), cmap=_cmap(layer), **_vlim(layer))
    ctx.colorbar(ax, cs, layer, layer.get("label") or "")
    return Drawn([cs])


def d_quiver(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y", "u", "v"):
        return Drawn()
    color = ctx.color(layer)
    o = layer["opts"]
    kw = {"angles": "xy", "scale_units": "xy", "scale": _opt_f(o, "scale", 1.0, 1e-12)}
    if f.get("color_by") is not None:
        pc = ctx.draw(ax, "quiver", layer, f["x"], f["y"], f["u"], f["v"], f["color_by"], cmap=_cmap(layer), **kw)
        ctx.colorbar(ax, pc, layer)
    else:
        pc = ctx.draw(ax, "quiver", layer, f["x"], f["y"], f["u"], f["v"], color=color, **kw)
    if label:
        pc.set_label(label)
    return Drawn([pc], [(pc, label)] if label else [])


def d_stream(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y", "u", "v"):
        return Drawn()
    Xu, Yu, U = grid_xyz(f, layer, "u")
    Xv, Yv, V = grid_xyz(f, layer, "v")
    if Xu.size != Xv.size or Yu.size != Yv.size:
        raise DiagError(f"Ebene {layer['id']}: u und v liegen nicht auf demselben Raster.",
                        f"Layer {layer['id']}: u and v are not on the same grid.")
    for arr in (Xu, Yu):
        d = np.diff(arr)
        if arr.size < 2 or not np.allclose(d, d[0], rtol=1e-3):
            raise DiagError(f"Ebene {layer['id']}: Stromlinien brauchen ein gleichmässiges Raster.",
                            f"Layer {layer['id']}: streamlines need a regular grid.")
    color = ctx.color(layer)
    sp = ctx.draw(ax, "streamplot", layer, Xu, Yu, np.nan_to_num(U), np.nan_to_num(V), color=color,
                  density=_opt_f(layer["opts"], "density", 1.0, 0.1, 6.0), linewidth=layer["style"].get("lw", ctx.lw * 0.8))
    return Drawn([sp.lines, sp.arrows])


def d_waterfall(ctx, ax, f, layer, label):
    series = _series_or_y(f, layer, label)
    x = _x(f)
    o = layer["opts"]
    span = max((float(np.nanmax(y) - np.nanmin(y)) for _, y in series if np.isfinite(y).any()), default=1.0) or 1.0
    step = _opt_f(o, "offset", 0.6 * span)
    dx = _opt_f(o, "dx", 0.0)
    arts, pairs = [], []
    for i, (name, y) in enumerate(series):
        color = ctx.next_color()
        kw = {k: v for k, v in _line_kw(ctx, {**layer, "style": {k: v for k, v in layer["style"].items() if k != "color"}}, color,
                                        name or None).items()}
        lines = ctx.draw(ax, "plot", layer, x + i * dx, y + i * step, **kw)
        arts.extend(lines)
        if name:
            pairs.append((lines[0], name))
    return Drawn(arts, pairs)


# ------------------------------------------------------------------------------ 3D, polar, ternary, pie
def _is3d(ax) -> bool:
    return getattr(ax, "name", "") == "3d"


def d_surface(ctx, ax, f, layer, label):
    X, Y, Z = grid_xyz(f, layer)
    GX, GY = np.meshgrid(X, Y)
    kw = {"cmap": _cmap(layer), "linewidth": 0, "antialiased": True, **_vlim(layer)}
    if "alpha" in layer["style"]:
        kw["alpha"] = layer["style"]["alpha"]
    s = ctx.draw(ax, "plot_surface", layer, GX, GY, np.ma.masked_invalid(Z), **kw)
    ctx.colorbar(ax, s, layer)
    return Drawn([s])


def d_wireframe(ctx, ax, f, layer, label):
    X, Y, Z = grid_xyz(f, layer)
    GX, GY = np.meshgrid(X, Y)
    color = ctx.color(layer)
    step = max(1, max(GX.shape) // int(_opt_f(layer["opts"], "lines", 30, 2, 200)))
    w = ctx.draw(ax, "plot_wireframe", layer, GX, GY, np.nan_to_num(Z), rstride=step, cstride=step, color=color,
                 linewidth=layer["style"].get("lw", ctx.lw * 0.6), label=label or None)
    return Drawn([w], [(w, label)] if label else [])


def d_scatter3d(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y", "z"):
        return Drawn()
    color = ctx.color(layer)
    st = layer["style"]
    kw = {"s": _sizes(f, layer, ctx) if f.get("size_by") is not None else st.get("ms", ctx.ms) ** 2,
          "marker": st.get("marker") if st.get("marker") not in (None, "", "none") else "o"}
    if f.get("color_by") is not None:
        kw.update(c=f["color_by"], cmap=_cmap(layer))
    else:
        kw["color"] = color
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if label:
        kw["label"] = label
    pc = ctx.draw(ax, "scatter", layer, f["x"], f["y"], f["z"], **kw)
    if f.get("color_by") is not None:
        ctx.colorbar(ax, pc, layer)
    return Drawn([pc], [(pc, label)] if label else [])


def _theta(f: Frame, layer: dict) -> np.ndarray:
    th = f["x"]
    return np.radians(th) if layer["opts"].get("degrees") is not False else th


def d_polar_line(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y"):
        return Drawn()
    color = ctx.color(layer)
    lines = ctx.draw(ax, "plot", layer, _theta(f, layer), f["y"], **_line_kw(ctx, layer, color, label))
    return Drawn(list(lines), [(lines[0], label)] if label else [])


def d_polar_scatter(ctx, ax, f, layer, label):
    if not _need(f, layer, "x", "y"):
        return Drawn()
    color = ctx.color(layer)
    pc = ctx.draw(ax, "scatter", layer, _theta(f, layer), f["y"], **_scatter_kw(ctx, layer, f, color, label, _sizes(f, layer, ctx),
                                                                               f.get("color_by")))
    return Drawn([pc], [(pc, label)] if label else [])


def ternary_xy(a, b, c):
    """Fractions (a, b, c), each scaled by their sum, as plot coordinates: a at the lower left, b at the lower right, c on top."""
    a, b, c = np.asarray(a, float), np.asarray(b, float), np.asarray(c, float)
    s = a + b + c
    with np.errstate(all="ignore"):
        fb, fc = b / s, c / s
    return fb + fc / 2, fc * math.sqrt(3) / 2


def _ternary(f, layer):
    if f.get("x") is None or f.get("y") is None or f.get("z") is None:
        raise DiagError(f"Ebene {layer['id']}: Dreiecksdiagramm braucht drei Spalten (x, y, z).",
                        f"Layer {layer['id']}: a ternary plot needs three columns (x, y, z).")
    return ternary_xy(f["x"], f["y"], f["z"])


def d_ternary_line(ctx, ax, f, layer, label):
    X, Y = _ternary(f, layer)
    color = ctx.color(layer)
    lines = ctx.draw(ax, "plot", layer, X, Y, **_line_kw(ctx, layer, color, label))
    return Drawn(list(lines), [(lines[0], label)] if label else [])


def d_ternary_scatter(ctx, ax, f, layer, label):
    X, Y = _ternary(f, layer)
    color = ctx.color(layer)
    pc = ctx.draw(ax, "scatter", layer, X, Y, **_scatter_kw(ctx, layer, f, color, label, _sizes(f, layer, ctx), f.get("color_by")))
    if f.get("color_by") is not None:
        ctx.colorbar(ax, pc, layer)
    return Drawn([pc], [(pc, label)] if label else [])


def d_pie(ctx, ax, f, layer, label):
    v = f.get("y")
    if v is None:
        raise DiagError(f"Ebene {layer['id']}: Kreisdiagramm braucht eine Wertespalte (y).",
                        f"Layer {layer['id']}: a pie chart needs a value column (y).")
    ok = np.isfinite(v) & (v > 0)
    if not ok.any():
        raise DiagError(f"Ebene {layer['id']}: keine positiven Werte.", f"Layer {layer['id']}: no positive values.")
    names = None
    if "labels" in f.c:
        names = [safe_text(s) for s in f["labels"][ok].tolist()]
    elif "x_text" in f.c:
        names = [safe_text(s) for s in f["x_text"][ok].tolist()]
    n = int(ok.sum())
    colors = [ctx.next_color() for _ in range(n)]
    o = layer["opts"]
    kw = {"colors": colors, "startangle": _opt_f(o, "start", 90.0), "wedgeprops": {"linewidth": 0.6, "edgecolor": "white"}}
    if names:
        kw["labels"] = names
    if isinstance(o.get("autopct"), str) and o["autopct"]:
        try:
            kw["autopct"] = check_printf(o["autopct"])
        except DiagError as e:
            ctx.notes.add(e.de, e.en, layer["id"])
    res = ctx.draw(ax, "pie", layer, v[ok], **kw)
    wedges = res[0]
    return Drawn(list(wedges), [])


# ------------------------------------------------------------------------------ function and references
def d_function(ctx, ax, f, layer, label, xlim=None):
    src = layer.get("formula") or ""
    if not src.strip():
        raise DiagError(f"Ebene {layer['id']}: es fehlt die Formel.", f"Layer {layer['id']}: the formula is missing.")
    o = layer["opts"]
    a, b = xlim or (0.0, 1.0)
    lo = _opt_f(o, "xmin", a)
    hi = _opt_f(o, "xmax", b)
    n = int(_opt_f(o, "n", 500, 8, 20000))
    if lo == hi:
        hi = lo + 1.0
    if ax.get_xscale() == "log" and lo > 0 and hi > 0:
        xs = np.geomspace(lo, hi, n)
    else:
        xs = np.linspace(lo, hi, n)
    try:
        ys = FX.evaluate(src, {"x": xs}, n)
    except FormulaError as e:
        raise DiagError(f"Ebene {layer['id']}: {e.de}", f"Layer {layer['id']}: {e.en}") from None
    color = ctx.color(layer)
    lines = ctx.draw(ax, "plot", layer, xs, ys, **_line_kw(ctx, layer, color, label))
    return Drawn(list(lines), [(lines[0], label)] if label else [])


def d_refline(ctx, ax, f, layer, label):
    o, st = layer["opts"], layer["style"]
    v = _opt_f(o, "value")
    if v is None:
        raise DiagError(f"Ebene {layer['id']}: es fehlt der Wert der Referenzlinie.",
                        f"Layer {layer['id']}: the value of the reference line is missing.")
    color = st.get("color") or "#625d6b"
    kw = {"color": color, "linewidth": st.get("lw", ctx.lw * 0.8), "linestyle": st.get("ls") or "--"}
    if "alpha" in st:
        kw["alpha"] = st["alpha"]
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    ln = ctx.draw(ax, "axvline" if o.get("axis") == "x" else "axhline", layer, v, **kw)
    return Drawn([ln], [(ln, label)] if label else [])


def d_refband(ctx, ax, f, layer, label):
    o, st = layer["opts"], layer["style"]
    a, b = _opt_f(o, "from"), _opt_f(o, "to")
    if a is None or b is None:
        raise DiagError(f"Ebene {layer['id']}: das Referenzband braucht zwei Grenzen.",
                        f"Layer {layer['id']}: the reference band needs two limits.")
    color = st.get("color") or "#625d6b"
    kw = {"facecolor": st.get("facecolor") or color, "alpha": st.get("alpha", 0.15), "edgecolor": "none"}
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    if label:
        kw["label"] = label
    p = ctx.draw(ax, "axvspan" if o.get("axis") == "x" else "axhspan", layer, a, b, **kw)
    return Drawn([p], [(p, label)] if label else [])


def d_labels(ctx, ax, f, layer, label):
    if not _need(f, layer, "y", "labels"):
        return Drawn()
    o, st = layer["opts"], layer["style"]
    x, y, txt = _x(f), f["y"], f["labels"]
    cap = 2000
    if f.n > cap:
        ctx.notes.add(f"Ebene {layer['id']}: nur die ersten {cap} Beschriftungen.",
                      f"Layer {layer['id']}: only the first {cap} labels.", layer["id"])
    dx, dy = _opt_f(o, "dx", 0.0), _opt_f(o, "dy", 3.0)
    ha = o.get("ha") if o.get("ha") in ("left", "center", "right") else "center"
    va = o.get("va") if o.get("va") in ("top", "center", "bottom") else "bottom"
    kw = {"xytext": (dx, dy), "textcoords": "offset points", "ha": ha, "va": va, "fontsize": st.get("size", ctx.font_pt - 1),
          "color": st.get("color") or "#1f1d24"}
    if "zorder" in st:
        kw["zorder"] = st["zorder"]
    arts = []
    for i in range(min(f.n, cap)):
        if not (np.isfinite(x[i]) and np.isfinite(y[i])):
            continue
        arts.append(ctx.rec.call(ax, "annotate", safe_text(str(txt[i])[:80]), (float(x[i]), float(y[i])), **kw))
    return Drawn(arts)


DRAW = {"line": d_line, "scatter": d_scatter, "step": d_step, "stem": d_stem, "area": d_area, "band": d_band, "bar": d_bar,
        "barh": d_barh, "bar_stacked": d_bar_stacked, "area_stacked": d_area_stacked, "hist": d_hist, "ecdf": d_ecdf,
        "kde": d_kde, "box": d_box, "violin": d_violin, "strip": d_strip, "qq": d_qq, "bubble": d_bubble,
        "cmap_scatter": d_cmap_scatter, "hexbin": d_hexbin, "hist2d": d_hist2d, "heatmap": d_heatmap, "contour": d_contour,
        "contourf": d_contourf, "quiver": d_quiver, "stream": d_stream, "waterfall": d_waterfall, "surface": d_surface,
        "wireframe": d_wireframe, "scatter3d": d_scatter3d, "polar_line": d_polar_line, "polar_scatter": d_polar_scatter,
        "ternary_line": d_ternary_line, "ternary_scatter": d_ternary_scatter, "pie": d_pie, "function": d_function,
        "refline": d_refline, "refband": d_refband, "labels": d_labels}

# drawn after the data layers: they need the data's range
LATE = ("function", "refline", "refband")
NO_TABLE = ("function", "refline", "refband")
