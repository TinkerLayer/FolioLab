"""The figure of a document: layout, panels, layers, fits, annotations, legends, and the hit map for the page.

matplotlib settings are global to the process, so all drawing happens under `LOCK` and inside `style_context`. The size is
exact: a figure of 160 mm is 160 mm wide in every format, also with a legend below the plot.
"""
from __future__ import annotations

import io
import math
import threading

import labstyle

labstyle.use_agg()

import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import patches  # noqa: E402
from matplotlib.figure import SubFigure  # noqa: E402
from matplotlib.layout_engine import PlaceHolderLayoutEngine  # noqa: E402
from matplotlib.text import Text  # noqa: E402

from . import fits as FT  # noqa: E402
from . import layers as L  # noqa: E402
from . import tables as T  # noqa: E402
from .axes import axis_text, finish_axis, function_pair, safe_text, set_scale  # noqa: E402
from .doc import LAYERS_3D, LAYERS_POLAR, LAYERS_TERNARY, LIMITS, _axis  # noqa: E402
from .messages import DiagError, Notes  # noqa: E402
from .record import Recorder, Sym  # noqa: E402

LOCK = threading.RLock()
_MPL = tuple(int(x) for x in matplotlib.__version__.split(".")[:2])
_SAFE = (ValueError, TypeError, IndexError, KeyError, AttributeError, RuntimeError, FloatingPointError, OverflowError,
         ZeroDivisionError, np.linalg.LinAlgError)

INK, MUTED = labstyle.INK, labstyle.MUTED

# colour-blind safe palettes first
PALETTES = {"okabe-ito": list(labstyle.PALETTES["okabe-ito"]), "tol-bright": list(labstyle.PALETTES["tol-bright"]),
            "folio": list(labstyle.COLORS), "grey": list(labstyle.PALETTES["grey"]),
            "tab10": ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"]}
PALETTE_LABELS = {"okabe-ito": ("Okabe-Ito (farbenblind-sicher)", "Okabe-Ito (colour-blind safe)"),
                  "tol-bright": ("Tol Bright (farbenblind-sicher)", "Tol Bright (colour-blind safe)"),
                  "folio": ("Folio Lab", "Folio Lab"), "grey": ("Graustufen", "Greyscale"), "tab10": ("Tableau 10", "Tableau 10")}

PRESETS = {
    "report": {"label": ("Bericht", "Report"), "scale": 1.0, "frame": False, "dir": "out", "grid": False},
    "paper": {"label": ("Publikation", "Paper"), "scale": 0.9, "frame": True, "dir": "in", "grid": False},
    "slides": {"label": ("Folien", "Slides"), "scale": 1.6, "frame": False, "dir": "out", "grid": True},
    "poster": {"label": ("Poster", "Poster"), "scale": 2.2, "frame": False, "dir": "out", "grid": True},
    "minimal": {"label": ("Minimal", "Minimal"), "scale": 1.0, "frame": False, "dir": "out", "grid": False, "light": True},
}


def palette(name) -> list:
    if isinstance(name, list) and name:
        return list(name)
    return PALETTES.get(name) or PALETTES["folio"]


def style_rc(doc: dict, notes: Notes) -> dict:
    """matplotlib settings of a document: preset, font, then the (already filtered) raw settings, each one checked."""
    st = doc["figure"]["style"]
    pre = PRESETS.get(st["preset"], PRESETS["report"])
    k = pre["scale"]
    fs = st["font_pt"] * k
    fam, warn = labstyle._family(st["font"])
    if warn:
        notes.add(f"Schrift „{st['font']}“ ist nicht installiert; DejaVu Sans wird verwendet.", warn, "font")
    math_font = {"serif": "dejavuserif", "cm": "cm"}.get(st["font"], "dejavusans")
    lw = 1.3 * k
    color = MUTED if pre.get("light") else INK
    rc = {
        "font.family": fam, "font.size": fs, "mathtext.fontset": math_font, "axes.titlesize": fs * 1.05, "axes.labelsize": fs,
        "xtick.labelsize": fs * 0.92, "ytick.labelsize": fs * 0.92, "legend.fontsize": fs * 0.92, "legend.title_fontsize": fs * 0.92,
        "lines.linewidth": lw, "lines.markersize": 4.0 * k, "patch.linewidth": 0.6 * k, "axes.linewidth": 0.7 * k,
        "xtick.major.width": 0.7 * k, "ytick.major.width": 0.7 * k, "xtick.minor.width": 0.5 * k, "ytick.minor.width": 0.5 * k,
        "xtick.major.size": 3.2 * k, "ytick.major.size": 3.2 * k, "xtick.minor.size": 1.8 * k, "ytick.minor.size": 1.8 * k,
        "xtick.direction": pre["dir"], "ytick.direction": pre["dir"], "xtick.top": pre["frame"], "ytick.right": pre["frame"],
        "axes.spines.top": pre["frame"], "axes.spines.right": pre["frame"], "axes.edgecolor": color, "xtick.color": color,
        "ytick.color": color, "text.color": INK, "axes.labelcolor": INK, "axes.titleweight": "normal", "grid.color": "#e4e1ea",
        "grid.linewidth": 0.6 * k, "axes.axisbelow": True, "axes.grid": pre["grid"], "legend.frameon": False,
        "legend.handlelength": 1.8, "legend.borderaxespad": 0.4, "figure.facecolor": "white", "savefig.facecolor": "white",
        "axes.facecolor": "white", "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "path", "image.cmap": "viridis",
        "figure.constrained_layout.h_pad": 0.03, "figure.constrained_layout.w_pad": 0.03,
    }
    for key, val in (st.get("rc") or {}).items():
        probe = matplotlib.RcParams()
        try:
            probe[key] = val
            rc[key] = probe[key]
        except (KeyError, ValueError, TypeError, AttributeError, RuntimeError):
            notes.add(f"Einstellung „{key}“: Wert nicht gültig, ignoriert.", f"Setting “{key}”: invalid value, ignored.", "rc")
    return rc


class Panel:
    def __init__(self, spec: dict, kind: str):
        self.spec, self.kind = spec, kind
        self.id = spec["id"]
        self.ax = None
        self.segments: list = []
        self.broken: str | None = None        # "x" or "y"
        self.twins: dict = {}
        self.res = None
        self.secondary: dict = {}
        self.scales: dict = {}
        self.drawn: dict = {}                 # layer id -> Drawn
        self.fit_drawn: dict = {}             # fit id -> Drawn
        self.note_drawn: dict = {}            # note id -> artists
        self.legend = None
        self.layer_axes: dict = {}


class Scene:
    def __init__(self, fig, doc, tabs, rec, notes, lang):
        self.fig, self.doc, self.tabs, self.rec, self.notes, self.lang = fig, doc, tabs, rec, notes, lang
        self.panels: list = []
        self.by_id: dict = {}
        self.fits: dict = {}
        self.frames: dict = {}
        self.show = None
        self.ctx = None

    def on(self, kind: str, obj: dict) -> bool:
        """A part is drawn: at its document setting, or as the report's Customise window chose."""
        if self.show is not None:
            return f"{kind}:{obj['id']}" in self.show
        return not obj.get("hidden")

    def frame(self, layer: dict):
        lid = layer["id"]
        if lid not in self.frames:
            tab = self.tabs.get(layer["table"])
            if tab is None:
                if layer["type"] not in L.NO_TABLE:
                    self.notes.add(f"Ebene {lid}: keine Tabelle gewählt.", f"Layer {lid}: no table chosen.", lid)
                self.frames[lid] = None
            else:
                self.frames[lid] = T.frame(tab, layer, self.notes)
        return self.frames[lid]


# ------------------------------------------------------------------------------ panels
def _kind(spec: dict) -> str:
    """The panel's kind; a panel holding only 3D, polar or ternary layers gets that kind even if it was not set."""
    kind = spec["kind"]
    if kind != "cartesian":
        return kind
    types = {lr["type"] for lr in spec["layers"]}
    if types and types <= set(LAYERS_3D):
        return "3d"
    if types and types <= set(LAYERS_POLAR):
        return "polar"
    if types and types <= set(LAYERS_TERNARY):
        return "ternary"
    return kind


def _layer_fits_panel(t: str, kind: str) -> bool:
    if kind == "3d":
        return t in LAYERS_3D
    if kind == "polar":
        return t in LAYERS_POLAR or t in ("refline",)
    if kind == "ternary":
        return t in LAYERS_TERNARY
    return t not in LAYERS_3D and t not in LAYERS_POLAR and t not in LAYERS_TERNARY


def _break_of(spec: dict):
    for which in ("x", "y"):
        br = spec["axes"][which]["break"]
        if br["from"] is not None and br["to"] is not None and br["to"] > br["from"]:
            return which
    return None


def _freeze_ticks(ax) -> None:
    """The rc tick look, kept on the axes: ticks are made lazily, also when a figure is saved outside the style context."""
    rc = matplotlib.rcParams
    for which in ("x", "y"):
        if not hasattr(ax, f"{which}axis"):
            continue
        family = {"labelfontfamily": rc["font.family"]} if _MPL >= (3, 8) else {}
        ax.tick_params(axis=which, which="major", labelsize=rc[f"{which}tick.labelsize"], width=rc[f"{which}tick.major.width"],
                       length=rc[f"{which}tick.major.size"], direction=rc[f"{which}tick.direction"],
                       color=rc[f"{which}tick.color"], labelcolor=rc[f"{which}tick.labelcolor"]
                       if rc[f"{which}tick.labelcolor"] != "inherit" else rc[f"{which}tick.color"], **family)
        ax.tick_params(axis=which, which="minor", width=rc[f"{which}tick.minor.width"], length=rc[f"{which}tick.minor.size"],
                       direction=rc[f"{which}tick.direction"], color=rc[f"{which}tick.color"])


def _add(S: Scene, spec_code: str, cell, **kw):
    ax = S.rec.call(S.fig, "add_subplot", Sym(spec_code, cell), **kw)
    _freeze_ticks(ax)
    return ax


def _make_panel(S: Scene, P: Panel, gs) -> None:
    rec, spec = S.rec, P.spec
    if spec["inset"] is not None:
        parent = S.by_id.get(spec["inset"]["of"])
        if parent is None or parent.ax is None or parent.kind == "3d":
            S.notes.add(f"Panel {P.id}: Einschub ohne gültiges Hauptpanel.", f"Panel {P.id}: inset without a valid main panel.", P.id)
            parent = next((q for q in S.panels if q.ax is not None and q.kind != "3d"), None)
        if parent is not None:
            i = spec["inset"]
            kw = {"projection": "polar"} if P.kind == "polar" else {}
            P.ax =rec.call(parent.ax, "inset_axes", [i["x"], i["y"], i["w"], i["h"]], **kw)
            _freeze_ticks(P.ax)
            P.segments = [P.ax]
            return
    at = spec["at"]
    r0, r1, c0, c1 = at["row"], at["row"] + at["rowspan"], at["col"], at["col"] + at["colspan"]
    cell = gs[r0:r1, c0:c1]
    code = (rec.code(gs) + f"[{r0}:{r1}, {c0}:{c1}]") if rec.on else ""
    kw = {}
    if P.kind == "polar":
        kw["projection"] = "polar"
    elif P.kind == "3d":
        kw["projection"] = "3d"
    if P.kind == "cartesian":
        for which in ("x", "y"):
            other = spec["share"][which]
            if other and other in S.by_id and S.by_id[other].ax is not None and S.by_id[other].kind == "cartesian":
                kw[f"share{which}"] = S.by_id[other].ax
        P.broken = _break_of(spec)
        wants_res = any(f["residuals"] and S.on("fit", f) for f in spec["fits"])
        if P.broken:
            if wants_res:
                S.notes.add(f"Panel {P.id}: Residuen und gebrochene Achse zusammen nicht möglich; Residuen weggelassen.",
                            f"Panel {P.id}: residuals and a broken axis cannot be combined; residuals left out.", P.id)
            ratio = spec["axes"][P.broken]["break"]["ratio"]
            if P.broken == "y":
                sub = rec.call(Sym(code, cell), "subgridspec", 2, 1, height_ratios=[ratio, 1.0], hspace=0.06)
                top =_add(S, (rec.code(sub) + "[0, 0]") if rec.on else "", sub[0, 0], **kw)
                low = _add(S, (rec.code(sub) + "[1, 0]") if rec.on else "", sub[1, 0], sharex=top)
                P.segments = [top, low]
                rec.call(top, "tick_params", axis="x", which="both", labelbottom=False, bottom=False)
                rec.call(top, "spines.bottom.set_visible", False)
                rec.call(low, "spines.top.set_visible", False)
            else:
                sub = rec.call(Sym(code, cell), "subgridspec", 1, 2, width_ratios=[1.0, ratio], wspace=0.06)
                left =_add(S, (rec.code(sub) + "[0, 0]") if rec.on else "", sub[0, 0], **kw)
                right = _add(S, (rec.code(sub) + "[0, 1]") if rec.on else "", sub[0, 1], sharey=left)
                P.segments = [left, right]
                rec.call(right, "tick_params", axis="y", which="both", labelleft=False, left=False)
                rec.call(left, "spines.right.set_visible", False)
                rec.call(right, "spines.left.set_visible", False)
            P.ax = P.segments[0]
            return
        if wants_res:
            sub = rec.call(Sym(code, cell), "subgridspec", 2, 1, height_ratios=[3.0, 1.0], hspace=0.05)
            P.ax =_add(S, (rec.code(sub) + "[0, 0]") if rec.on else "", sub[0, 0], **kw)
            P.res = _add(S, (rec.code(sub) + "[1, 0]") if rec.on else "", sub[1, 0], sharex=P.ax)
            rec.call(P.ax, "tick_params", axis="x", which="both", labelbottom=False)
            P.segments = [P.ax]
            return
    P.ax = _add(S, code, cell, **kw)
    P.segments = [P.ax]


def _twin(S: Scene, P: Panel, on: str):
    if on in P.twins:
        return P.twins[on]
    rec = S.rec
    if on == "y2":
        t = rec.call(P.ax, "twinx")
    elif on == "x2":
        t = rec.call(P.ax, "twiny")
    else:
        x2, y2 = _twin(S, P, "x2"), _twin(S, P, "y2")
        t = rec.call(y2, "twiny")
        rec.call(t, "sharex", x2)
        rec.call(t, "xaxis.set_visible", False)
    if on == "y2":
        rec.call(t, "spines.right.set_visible", True)
    elif on == "x2":
        rec.call(t, "spines.top.set_visible", True)
    _freeze_ticks(t)
    P.twins[on] = t
    return t


def _targets(S: Scene, P: Panel, on: str) -> list:
    if P.kind != "cartesian" or on == "y":
        return list(P.segments)
    if P.broken:
        S.notes.add(f"Panel {P.id}: zweite Achse und gebrochene Achse zusammen nicht möglich.",
                    f"Panel {P.id}: a second axis and a broken axis cannot be combined.", P.id)
        return list(P.segments)
    return [_twin(S, P, on)]


# ------------------------------------------------------------------------------ layers
def _column(S: Scene, layer: dict, key: str):
    tab = S.tabs.get(layer["table"])
    c = tab.col(key) if tab and key else None
    return (c.get("name") or key, c.get("unit") or "") if c else ("", "")


def _auto_label(S: Scene, P: Panel, layer: dict) -> str:
    if layer["label"]:
        return safe_text(layer["label"])
    if len([x for x in P.spec["layers"] if x["type"] not in ("refline", "refband", "labels")]) < 2:
        return ""
    if layer["type"] == "function":
        return safe_text(layer["formula"][:40])
    name, _ = _column(S, layer, layer["y"] or layer["x"])
    return safe_text(name)


def _draw_layer(S: Scene, P: Panel, layer: dict) -> None:
    if not S.on("layer", layer):
        return
    lid, t = layer["id"], layer["type"]
    if not _layer_fits_panel(t, P.kind):
        S.notes.add(f"Ebene {lid}: {t} passt nicht in ein Panel der Art {P.kind}.",
                    f"Layer {lid}: {t} does not fit a panel of kind {P.kind}.", lid)
        return
    f = S.frame(layer)
    if f is None:
        if t not in L.NO_TABLE:
            return
        f = T.Frame({}, 0)
    targets = _targets(S, P, layer["on"])
    label = _auto_label(S, P, layer)
    start = S.ctx._i
    out = L.Drawn()
    try:
        for n, ax in enumerate(targets):
            S.ctx._i = start
            lab = label if n == 0 else ""
            if t == "function":
                d = L.d_function(S.ctx, ax, f, layer, lab, _function_range(P, ax, layer))
            else:
                d = L.DRAW[t](S.ctx, ax, f, layer, lab)
            out.artists.extend(d.artists)
            if n == 0:
                out.pairs = d.pairs
    except DiagError as e:
        S.notes.add(e.de, e.en, lid)
    except _SAFE as e:
        S.notes.add(f"Ebene {lid} nicht gezeichnet: {e}", f"Layer {lid} not drawn: {e}", lid)
    labstyle.layer(out.artists, f"layer:{lid}")
    P.drawn[lid] = out
    P.layer_axes[lid] = targets[0] if targets else P.ax


def _function_range(P: Panel, ax, layer: dict):
    spec = P.spec["axes"]["x2" if layer["on"] in ("x2", "x2y2") and P.spec["axes"]["x2"] else "x"]
    a, b = ax.get_xlim()
    if not P.drawn and not any(x["type"] not in L.LATE for x in P.spec["layers"]):
        a, b = 0.0, 10.0
    lo = spec["min"] if spec["min"] is not None else min(a, b)
    hi = spec["max"] if spec["max"] is not None else max(a, b)
    return float(lo), float(hi)


def _art_color(d) -> str:
    from matplotlib.colors import to_hex
    for a in d.artists if d else []:
        try:
            if hasattr(a, "get_color"):
                c = a.get_color()
                if not isinstance(c, str) and hasattr(c, "ndim") and c.ndim == 2:
                    c = c[0]
                return to_hex(c)
            fc = a.get_facecolor()
            if hasattr(fc, "ndim") and fc.ndim == 2 and len(fc):
                fc = fc[0]
            return to_hex(fc)
        except (ValueError, TypeError, AttributeError, IndexError):
            continue
    return INK


# ------------------------------------------------------------------------------ fits
def _draw_fit(S: Scene, P: Panel, spec: dict, layer: dict, res) -> None:
    ctx, rec = S.ctx, S.rec
    fid = spec["id"]
    color = spec["style"].get("color") or _art_color(P.drawn.get(layer["id"]))
    ax = P.layer_axes.get(layer["id"], P.ax)
    lo, hi = float(res.x.min()), float(res.x.max())
    xs = np.geomspace(lo, hi, spec["n_curve"]) if ax.get_xscale() == "log" and lo > 0 else np.linspace(lo, hi, spec["n_curve"])
    b = res.bands(xs)
    lw = spec["style"].get("lw", ctx.lw)
    arts = []
    name = {"linear": ("linear", "linear"), "poly": ("Polynom", "polynomial"), "exp": ("exponentiell", "exponential"),
            "power": ("Potenz", "power"), "log": ("logarithmisch", "logarithmic"), "gauss": ("Gauss", "Gaussian"),
            "lorentz": ("Lorentz", "Lorentzian"), "pvoigt": ("Pseudo-Voigt", "pseudo-Voigt"), "logistic": ("logistisch", "logistic"),
            "arrhenius": ("Arrhenius", "Arrhenius"), "michaelis": ("Michaelis-Menten", "Michaelis-Menten"),
            "custom": ("eigenes Modell", "own model")}[spec["model"]][1 if S.lang == "en" else 0]
    label = safe_text(spec["label"]) or f"Fit ({name})"
    if spec["band"]["pred"] and b["pred"] is not None:
        arts.append(rec.call(ax, "fill_between", xs, b["pred"][0], b["pred"][1], color=color, alpha=0.10, linewidth=0, zorder=1.5))
    if spec["band"]["conf"] and b["conf"] is not None:
        arts.append(rec.call(ax, "fill_between", xs, b["conf"][0], b["conf"][1], color=color, alpha=0.22, linewidth=0, zorder=1.6))
    line = rec.call(ax, "plot", xs, b["y"], color=color, linewidth=lw, linestyle=spec["style"].get("ls") or "--", zorder=3, label=label)
    arts.extend(line)
    drawn = L.Drawn(arts, [(line[0], label)])
    if spec["show_eq"]:
        tx, ty, ha, va = _free_corner(ax, res.x, res.y)
        drawn.result_text = rec.call(ax, "text", tx, ty, FT.result_text(res, S.lang), transform=Sym(_name(rec, ax) + ".transAxes", ax.transAxes),
                                     ha=ha, va=va, fontsize=ctx.font_pt * 0.85, color=color, zorder=7,
                                     bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.5})
        drawn.result_names = [*res.model.params, "r2"]       # the lines of `result_text`, in order
        arts.append(drawn.result_text)
    if spec["residuals"] and P.res is not None:
        arts.append(rec.call(P.res, "scatter", res.x, res.residuals(), s=(ctx.ms * 0.7) ** 2, color=color, linewidths=0))
        arts.append(rec.call(P.res, "axhline", 0.0, color=MUTED, linewidth=0.7))
    labstyle.layer(arts, f"fit:{fid}")
    P.fit_drawn[fid] = drawn


def _free_corner(ax, x, y) -> tuple:
    """The corner of the plot with the fewest data points, for a block of fit results: (x, y, ha, va) in axes coordinates."""
    try:
        pts = ax.transAxes.inverted().transform(ax.transData.transform(np.column_stack([x, y])))
    except (ValueError, TypeError):
        return 0.03, 0.97, "left", "top"
    pts = pts[np.isfinite(pts).all(axis=1)]
    best, out = None, (0.03, 0.97, "left", "top")
    for cx, cy, ha, va in ((0.03, 0.97, "left", "top"), (0.97, 0.97, "right", "top"), (0.03, 0.03, "left", "bottom"),
                           (0.97, 0.03, "right", "bottom")):
        inx = pts[:, 0] < 0.5 if ha == "left" else pts[:, 0] > 0.5
        iny = pts[:, 1] > 0.6 if va == "top" else pts[:, 1] < 0.4
        n = int((inx & iny).sum())
        if best is None or n < best:
            best, out = n, (cx, cy, ha, va)
    return out


def _name(rec: Recorder, obj) -> str:
    return rec.code(obj) if rec.on else ""


def _run_fits(S: Scene, P: Panel) -> None:
    by = {x["id"]: x for x in P.spec["layers"]}
    for spec in P.spec["fits"]:
        fid = spec["id"]
        layer = by.get(spec["layer"]) or next((x for q in S.doc["panels"] for x in q["layers"] if x["id"] == spec["layer"]), None)
        if layer is None:
            S.notes.add(f"Fit {fid}: Ebene „{spec['layer']}“ fehlt.", f"Fit {fid}: layer “{spec['layer']}” is missing.", fid)
            continue
        f = S.frame(layer)
        if f is None:
            continue
        try:
            res = FT.fit(spec, f, S.notes)
        except DiagError as e:
            S.notes.add(e.de, e.en, fid)
            continue
        except _SAFE as e:
            S.notes.add(f"Fit {fid} fehlgeschlagen: {e}", f"Fit {fid} failed: {e}", fid)
            continue
        S.fits[fid] = res
        if S.on("fit", spec) and layer["id"] in by:
            try:
                _draw_fit(S, P, spec, layer, res)
            except _SAFE as e:
                S.notes.add(f"Fit {fid} nicht gezeichnet: {e}", f"Fit {fid} not drawn: {e}", fid)


# ------------------------------------------------------------------------------ annotations
def _transform(S: Scene, ax, coords: str):
    rec = S.rec
    if coords == "axes":
        return Sym(_name(rec, ax) + ".transAxes", ax.transAxes)
    if coords == "figure":
        return Sym("fig.transFigure", S.fig.transFigure if not isinstance(S.fig, SubFigure) else S.fig.transSubfigure)
    return Sym(_name(rec, ax) + ".transData", ax.transData)


def _note_value(n: dict, lang: str) -> str:
    text = n["text"]
    v = n["value"]
    if v is None:
        return text
    s = f"{v:.{n['digits']}g}" if abs(v) >= 1e6 or (v != 0 and abs(v) < 1e-3) else f"{v:.{n['digits']}f}"
    if lang == "de":
        s = s.replace(".", ",")
    s = s.replace("-", "−")
    out = f"{s} {n['unit']}".strip()
    return f"{text} {out}".strip() if text else out


def _draw_note(S: Scene, P: Panel, n: dict) -> None:
    if not S.on("note", n):
        return
    rec = S.rec
    if P.kind == "3d":
        S.notes.add(f"Anmerkung {n['id']}: in 3D-Panels nicht verfügbar.", f"Annotation {n['id']}: not available in 3D panels.", n["id"])
        return
    ax = _targets(S, P, n["on"])[0]
    st = n["style"]
    color = st.get("color") or INK
    tr = _transform(S, ax, n["coords"])
    x, y, x2, y2 = n["x"], n["y"], n["x2"], n["y2"]
    kind = n["kind"]
    size = st.get("size", S.ctx.font_pt)
    font = {"fontsize": size, "color": color}
    if st.get("bold"):
        font["fontweight"] = "bold"
    if st.get("italic"):
        font["fontstyle"] = "italic"
    line = {"color": color, "linewidth": st.get("lw", S.ctx.lw * 0.8)}
    if st.get("ls"):
        line["linestyle"] = st["ls"]
    if "alpha" in st:
        line["alpha"] = st["alpha"]
    z = st.get("zorder", 6)
    arts = []
    need2 = kind in ("arrow", "line", "rect", "ellipse", "bracket")
    if need2 and (x2 is None or y2 is None):
        S.notes.add(f"Anmerkung {n['id']}: es fehlt der zweite Punkt.", f"Annotation {n['id']}: the second point is missing.", n["id"])
        return
    extra = n.get("extra") or {}
    try:
        if kind in ("text", "value"):
            arts.append(rec.call(ax, "text", x, y, safe_text(_note_value(n, S.lang)), transform=tr, ha=n["ha"], va=n["va"],
                                 rotation=n["rotation"], zorder=z, **font, **extra))
        elif kind == "arrow":
            props = {"arrowstyle": "->", "color": color, "lw": line["linewidth"]}
            arts.append(rec.call(ax, "annotate", safe_text(n["text"]), xy=(x2, y2), xytext=(x, y), xycoords=tr, textcoords=tr,
                                 arrowprops=props, ha=n["ha"], va=n["va"], zorder=z, annotation_clip=False, **font))
        elif kind == "line":
            arts.extend(rec.call(ax, "plot", [x, x2], [y, y2], transform=tr, zorder=z, scalex=False, scaley=False, **line))
        elif kind in ("rect", "ellipse"):
            kw = {"transform": tr, "edgecolor": st.get("edgecolor") or color, "linewidth": line["linewidth"], "zorder": z,
                  "facecolor": st.get("facecolor") or "none"}
            if "alpha" in st:
                kw["alpha"] = st["alpha"]
            if st.get("ls"):
                kw["linestyle"] = st["ls"]
            x0, y0 = min(x, x2), min(y, y2)
            w, h = abs(x2 - x), abs(y2 - y)
            if kind == "rect":
                shape = rec.new("Rectangle", patches.Rectangle, (x0, y0), w, h, **kw)
            else:
                shape = rec.new("Ellipse", patches.Ellipse, (x0 + w / 2, y0 + h / 2), w, h, **kw)
            arts.append(rec.call(ax, "add_patch", shape))
        elif kind == "bracket":
            props = {"arrowstyle": "|-|,widthA=0.3,widthB=0.3", "color": color, "lw": line["linewidth"], "shrinkA": 0, "shrinkB": 0}
            arts.append(rec.call(ax, "annotate", "", xy=(x2, y2), xytext=(x, y), xycoords=tr, textcoords=tr, arrowprops=props,
                                 zorder=z, annotation_clip=False))
            if n["text"]:
                arts.append(rec.call(ax, "annotate", safe_text(n["text"]), xy=((x + x2) / 2, (y + y2) / 2), xycoords=tr,
                                     xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", zorder=z,
                                     annotation_clip=False, **font))
    except DiagError as e:
        S.notes.add(e.de, e.en, n["id"])
    except _SAFE as e:
        S.notes.add(f"Anmerkung {n['id']} nicht gezeichnet: {e}", f"Annotation {n['id']} not drawn: {e}", n["id"])
    labstyle.layer(arts, f"note:{n['id']}")
    P.note_drawn[n["id"]] = arts


# ------------------------------------------------------------------------------ axes of a panel
def _first_layer(P: Panel, ons) -> dict | None:
    for lr in P.spec["layers"]:
        if lr["on"] in ons and lr["type"] not in ("refline", "refband", "labels", "function"):
            return lr
    return None


def _auto_axis_names(S: Scene, P: Panel, which: str, ons) -> tuple:
    """(label, unit) of an axis from the layer drawn on it."""
    lr = _first_layer(P, ons)
    if lr is None:
        return "", ""
    t = lr["type"]
    en = S.lang == "en"
    if t in ("hist", "ecdf", "kde"):
        horizontal = lr["opts"].get("horizontal") is True and t == "hist"
        value_axis = "y" if horizontal else "x"
        if which == value_axis:
            return _column(S, lr, lr["y"] or lr["x"])
        word = {"hist": ("Häufigkeit", "Density") if lr["opts"].get("density") is True else ("Anzahl", "Count"),
                "ecdf": ("Kumulierter Anteil", "Cumulative fraction"), "kde": ("Dichte", "Density")}[t]
        return word[1 if en else 0], ""
    if t == "qq":
        if which == "x":
            return ("Theoretische Quantile", "") if not en else ("Theoretical quantiles", "")
        return _column(S, lr, lr["y"] or lr["x"])
    if t == "barh":
        return _column(S, lr, lr["y"] if which == "x" else lr["x"])
    if t in ("box", "violin", "strip") and lr["opts"].get("horizontal") is True:
        return _column(S, lr, lr["y"]) if which == "x" else ("", "")
    if which == "x":
        return _column(S, lr, lr["x"]) if lr["x"] else ("", "")
    if lr["y"]:
        return _column(S, lr, lr["y"])
    if len(lr["ys"]) == 1:
        return _column(S, lr, lr["ys"][0])
    return "", ""


def _apply_scales(S: Scene, P: Panel) -> None:
    if P.kind != "cartesian":
        return
    ax_spec = P.spec["axes"]
    where = P.id
    for which in ("x", "y"):
        for seg in P.segments:
            P.scales[which] = set_scale(S.rec, seg, which, ax_spec[which], S.notes, where)
    if "y2" in P.twins:
        P.scales["y2"] = set_scale(S.rec, P.twins["y2"], "y", ax_spec["y2"] or _axis({}), S.notes, where)
    if "x2" in P.twins:
        P.scales["x2"] = set_scale(S.rec, P.twins["x2"], "x", ax_spec["x2"] or _axis({}), S.notes, where)


def _break_marks(S: Scene, P: Panel) -> None:
    rec = S.rec
    kw = {"color": INK, "linewidth": matplotlib.rcParams["axes.linewidth"], "clip_on": False, "zorder": 10}
    d = 0.012
    a, b = P.segments
    if P.broken == "y":
        ratio = P.spec["axes"]["y"]["break"]["ratio"]
        for sx in (0.0, 1.0):
            rec.call(a, "plot", [sx - d, sx + d], [-d / ratio, d / ratio], transform=Sym(_name(rec, a) + ".transAxes", a.transAxes), **kw)
            rec.call(b, "plot", [sx - d, sx + d], [1 - d, 1 + d], transform=Sym(_name(rec, b) + ".transAxes", b.transAxes), **kw)
    else:
        ratio = P.spec["axes"]["x"]["break"]["ratio"]
        for sy in (0.0, 1.0):
            rec.call(a, "plot", [1 - d, 1 + d], [sy - d, sy + d], transform=Sym(_name(rec, a) + ".transAxes", a.transAxes), **kw)
            rec.call(b, "plot", [-d / ratio, d / ratio], [sy - d, sy + d], transform=Sym(_name(rec, b) + ".transAxes", b.transAxes), **kw)


def _finish_broken(S: Scene, P: Panel) -> None:
    ax_spec = P.spec["axes"]
    which = P.broken
    other = "x" if which == "y" else "y"
    spec = ax_spec[which]
    br = spec["break"]
    first, second = P.segments
    auto = getattr(first, f"get_{which}lim")()
    lo = spec["min"] if spec["min"] is not None else min(auto)
    hi = spec["max"] if spec["max"] is not None else max(auto)
    if not lo < br["from"] < br["to"] < hi:
        S.notes.add(f"Panel {P.id}: der Bruch liegt ausserhalb des Achsenbereichs.",
                    f"Panel {P.id}: the break lies outside the axis range.", P.id)
    low_part = {**spec, "min": lo, "max": br["from"]}
    high_part = {**spec, "min": br["to"], "max": hi}
    # y: the upper panel comes first; x: the left panel comes first
    parts = [(first, high_part), (second, low_part)] if which == "y" else [(first, low_part), (second, high_part)]
    name, unit = _auto_axis_names(S, P, which, ("y", "y2", "x2", "x2y2"))
    oname, ounit = _auto_axis_names(S, P, other, ("y", "y2", "x2", "x2y2"))
    scale = P.scales.get(which, "linear")
    oscale = P.scales.get(other, "linear")
    for n, (seg, part) in enumerate(parts):
        finish_axis(S.rec, seg, which, part, scale, S.lang, S.notes, P.id, label=False)
        finish_axis(S.rec, seg, other, ax_spec[other], oscale, S.lang, S.notes, P.id, oname, ounit,
                    label=(which == "y" and n == 1) or (which == "x" and n == 0))
    text = axis_text(spec, name, unit)
    if text:
        ratio = br["ratio"]
        if which == "y":
            S.rec.call(second, "set_ylabel", text, y=(1 + ratio) / 2)
        else:
            S.rec.call(first, "set_xlabel", text, x=(1 + ratio) / 2)
    _break_marks(S, P)


def _secondary(S: Scene, P: Panel, which: str) -> None:
    spec = P.spec["axes"][which]["secondary"]
    if not spec["forward"] or not spec["inverse"]:
        return
    ax = P.ax
    lo, hi = sorted(getattr(ax, f"get_{which}lim")())
    pair = function_pair(spec["forward"], spec["inverse"], S.notes, P.id, float(lo), float(hi))
    if pair is None:
        return
    method = "secondary_xaxis" if which == "x" else "secondary_yaxis"
    try:
        sec = S.rec.call(ax, method, "top" if which == "x" else "right", functions=Sym(pair[2], (pair[0], pair[1])))
    except _SAFE as e:
        S.notes.add(f"Zweitachse nicht gezeichnet: {e}", f"Secondary axis not drawn: {e}", P.id)
        return
    P.secondary[which] = sec
    other = P.spec["axes"][which + "2"]
    text = axis_text(other, "", "") if other else ""
    if text:
        S.rec.call(sec, f"set_{which}label", text)
    if S.lang == "de":
        from matplotlib.ticker import FuncFormatter
        code = "FuncFormatter(lambda v, _p=None: ('%g' % v).replace('.', ',').replace('-', '\\u2212'))"
        S.rec.call(sec, f"{which}axis.set_major_formatter", Sym(code, FuncFormatter(lambda v, _p=None: labstyle._tick_text(v, "de"))))


def _finish_cartesian(S: Scene, P: Panel) -> None:
    ax_spec = P.spec["axes"]
    if P.broken:
        _finish_broken(S, P)
        return
    ax = P.ax
    for which in ("x", "y"):
        name, unit = _auto_axis_names(S, P, which, ("y",) if which == "y" else ("y", "y2"))
        show_label = not (which == "x" and P.res is not None)
        finish_axis(S.rec, ax, which, ax_spec[which], P.scales.get(which, "linear"), S.lang, S.notes, P.id, name, unit,
                    label=show_label)
    if P.res is not None:
        name, unit = _auto_axis_names(S, P, "x", ("y", "y2"))
        rspec = {**ax_spec["x"], "min": None, "max": None}
        finish_axis(S.rec, P.res, "x", rspec, P.scales.get("x", "linear"), S.lang, S.notes, P.id, name, unit)
        S.rec.call(P.res, "set_ylabel", "Residuen" if S.lang == "de" else "Residuals")
    if "y2" in P.twins:
        spec = ax_spec["y2"] or _axis({})
        name, unit = _auto_axis_names(S, P, "y", ("y2", "x2y2"))
        finish_axis(S.rec, P.twins["y2"], "y", spec, P.scales.get("y2", "linear"), S.lang, S.notes, P.id, name, unit, second=True)
    if "x2" in P.twins:
        spec = ax_spec["x2"] or _axis({})
        name, unit = _auto_axis_names(S, P, "x", ("x2", "x2y2"))
        finish_axis(S.rec, P.twins["x2"], "x", spec, P.scales.get("x2", "linear"), S.lang, S.notes, P.id, name, unit, second=True)
    for which in ("x", "y"):
        _secondary(S, P, which)


def _finish_polar(S: Scene, P: Panel) -> None:
    spec = P.spec["axes"]["y"]
    if spec["min"] is not None or spec["max"] is not None:
        S.rec.call(P.ax, "set_ylim", spec["min"], spec["max"])
    if spec["label"]:
        S.rec.call(P.ax, "set_ylabel", safe_text(spec["label"]))


def _finish_3d(S: Scene, P: Panel) -> None:
    ax, specs = P.ax, P.spec["axes"]
    S.rec.call(ax, "view_init", elev=P.spec["view"]["elev"], azim=P.spec["view"]["azim"])
    lr = _first_layer(P, ("y", "y2", "x2", "x2y2"))
    for which in ("x", "y", "z"):
        spec = specs[which] or _axis({})
        if spec["min"] is not None or spec["max"] is not None:
            S.rec.call(ax, f"set_{which}lim", spec["min"], spec["max"])
        name, unit = _column(S, lr, lr[which]) if lr is not None and lr.get(which) else ("", "")
        text = axis_text(spec, name, unit)
        if text:
            S.rec.call(ax, f"set_{which}label", text)


def _ternary_frame(S: Scene, P: Panel) -> None:
    rec, ax = S.rec, P.ax
    h = math.sqrt(3) / 2
    rec.call(ax, "plot", [0, 1, 0.5, 0], [0, 0, h, 0], color=INK, linewidth=matplotlib.rcParams["axes.linewidth"], clip_on=False, zorder=2.5)
    grid = {"color": "#d6d2dd", "linewidth": 0.5, "zorder": 0.5}
    for t in (0.2, 0.4, 0.6, 0.8):
        rec.call(ax, "plot", [t / 2, 1 - t / 2], [t * h, t * h], **grid)
        rec.call(ax, "plot", [t, t / 2 + 0.5], [0, (1 - t) * h], **grid)
        rec.call(ax, "plot", [1 - t, (1 - t) / 2], [0, (1 - t) * h], **grid)
    rec.call(ax, "set_aspect", "equal")
    rec.call(ax, "set_xlim", -0.1, 1.1)
    rec.call(ax, "set_ylim", -0.1, h + 0.1)
    rec.call(ax, "axis", "off")


def _finish_ternary(S: Scene, P: Panel) -> None:
    rec, ax = S.rec, P.ax
    specs = P.spec["axes"]
    lr = _first_layer(P, ("y", "y2", "x2", "x2y2"))
    names = []
    for which in ("x", "y", "z"):
        spec = specs[which] or _axis({})
        name, unit = _column(S, lr, lr[which]) if lr is not None and lr.get(which) else ("", "")
        names.append(axis_text(spec, name, unit))
    h = math.sqrt(3) / 2
    kw = {"fontsize": S.ctx.font_pt, "color": INK, "clip_on": False}
    if names[0]:
        rec.call(ax, "text", 0.0, -0.04, names[0], ha="center", va="top", **kw)
    if names[1]:
        rec.call(ax, "text", 1.0, -0.04, names[1], ha="center", va="top", **kw)
    if names[2]:
        rec.call(ax, "text", 0.5, h + 0.03, names[2], ha="center", va="bottom", **kw)


# ------------------------------------------------------------------------------ legends
def _draw_legend(S: Scene, P: Panel) -> None:
    lg = P.spec["legend"]
    if not lg["show"] or lg["loc"] == "none":
        return
    pairs = []
    for lr in P.spec["layers"]:
        d = P.drawn.get(lr["id"])
        if d:
            pairs.extend((h, lab) for h, lab in d.pairs if lab)
    for ft in P.spec["fits"]:
        d = P.fit_drawn.get(ft["id"])
        if d:
            pairs.extend((h, lab) for h, lab in d.pairs if lab)
    if not pairs:
        return
    ax = P.ax
    loc = lg["loc"]
    kw = {"frameon": lg["frame"], "ncol": max(lg["ncol"], 1)}
    if lg["size"]:
        kw["fontsize"] = lg["size"]
    if lg["title"]:
        kw["title"] = safe_text(lg["title"])
    below, side = False, None
    if loc == "below" and P.res is not None:       # under the residual plot, the lowest of this panel's plots
        ax = P.res
        kw.update(loc="upper center", bbox_to_anchor=(0.5, -0.6), ncol=lg["ncol"] or min(len(pairs), 4))
    elif loc == "below":
        below = True
        kw["loc"] = "upper center"
    elif loc == "outside right":
        kw.update(loc="center left", bbox_to_anchor=(1.01, 0.5), borderaxespad=0)
        side = "right"
    elif loc == "outside top":
        kw.update(loc="lower center", bbox_to_anchor=(0.5, 1.01), borderaxespad=0)
        side = "top"
    elif loc == "best" and sum(_n_points(h) for h, _ in pairs) > 4000:
        kw["loc"] = "upper right"
    else:
        kw["loc"] = loc
    handles, labels = [h for h, _ in pairs], [lab for _, lab in pairs]
    extra = lg.get("extra") or {}
    try:
        out = S.rec.call(ax, "legend", handles, labels, **{**kw, **extra})
    except _SAFE as e:
        S.notes.add(f"Legende: Zusatzeinstellungen nicht anwendbar ({e}).", f"Legend: extra settings cannot be applied ({e}).", P.id)
        out = S.rec.call(ax, "legend", handles, labels, **kw)
    if below:
        out._lab_below = lg["ncol"] or 0
    elif loc == "below":
        out._diag_below = True
    out._diag_out = side
    P.legend = out


def _n_points(h) -> int:
    try:
        if hasattr(h, "get_xdata"):
            return len(h.get_xdata())
        if hasattr(h, "get_offsets"):
            return len(h.get_offsets())
    except (TypeError, ValueError):
        return 0
    return 0


def _settle_outside(S: Scene) -> None:
    """Legends beside or above the plot start past everything on that side: a second axis, a secondary axis, the title."""
    fig = S.fig
    items = [P.legend for P in S.panels if P.legend is not None and getattr(P.legend, "_diag_out", None)]
    if not items or isinstance(fig, SubFigure):
        return
    gap = 4 * fig.dpi / 72
    for _ in range(3):
        fig.draw_without_rendering()
        rend = fig._get_renderer()
        moved = False
        for lg in items:
            ax = lg.axes
            lg.set_in_layout(False)
            boxes = [b for b in (m.get_tightbbox(rend) for m in ax._twinned_axes.get_siblings(ax) if m.get_visible()) if b is not None]
            lg.set_in_layout(True)
            inv = ax.transAxes.inverted()
            if lg._diag_out == "right":
                want = (float(inv.transform((max(b.x1 for b in boxes) + gap, 0))[0]), 0.5)
            else:
                want = (0.5, float(inv.transform((0, max(b.y1 for b in boxes) + gap))[1]))
            old = lg.get_bbox_to_anchor().transformed(inv)
            now = (old.x0, old.y0)
            if abs(now[0] - want[0]) + abs(now[1] - want[1]) > 0.004:
                lg.set_bbox_to_anchor(want, ax.transAxes)
                moved = True
        if not moved:
            break


def _settle_below(S: Scene) -> None:
    """Legends below the plot inside the exact figure size: the plots give way by what the legend needs."""
    fig = S.fig
    if isinstance(fig, SubFigure):
        return
    wanted = [ax for ax in fig.axes if labstyle._is_below(ax.get_legend())]
    own = [ax for ax in fig.axes if getattr(ax.get_legend(), "_diag_below", False)]
    if not wanted and not own:
        return
    for ax in own:
        ax.get_legend().set_in_layout(False)
    if wanted:
        labstyle.legends_below(fig)
    else:
        fig.draw_without_rendering()
        fig.set_layout_engine("none")
    pad = 3 * fig.dpi / 72
    try:
        for _ in range(5):
            for ax in own:
                ax.get_legend().set_in_layout(False)
            fig.draw_without_rendering()
            rend = fig._get_renderer()
            for ax in own:                         # directly under this plot's tick labels and axis label
                y = ax.transAxes.inverted().transform((0, ax.get_tightbbox(rend).y0 - 3 * fig.dpi / 72))[1]
                ax.get_legend().set_bbox_to_anchor((0.5, float(y)), ax.transAxes)
            fig.draw_without_rendering()
            boxes = [b for b in (ax.get_tightbbox(rend) for ax in fig.axes if ax.get_visible()) if b is not None]
            legends = [ax.get_legend().get_window_extent(rend) for ax in own + wanted]
            low = min(b.y0 for b in boxes + legends)
            if low >= pad:
                return
            # the content keeps its top edge; everything below it moves up by what the legend needs
            top = min(max(b.y1 for b in boxes) / fig.bbox.height, 1.0)
            frac = min((pad - low + 1) / fig.bbox.height, 0.6 * top)
            k = (top - frac) / top
            for ax in fig.axes:
                if ax.get_axes_locator() is not None:
                    continue
                p = ax.get_position(original=True)
                ax.set_position([p.x0, frac + p.y0 * k, p.width, p.height * k])
            if wanted:
                labstyle.legends_below(fig)
    finally:
        for ax in own:                             # counted when the report cuts the figure to its content
            ax.get_legend().set_in_layout(True)


# ------------------------------------------------------------------------------ building
def build(doc: dict, tabs: dict, lang: str = "de", notes: Notes | None = None, rec: Recorder | None = None, show=None,
          dpi: int | None = None) -> Scene:
    """Draw the document. Must run inside `style_context(doc, ...)`."""
    notes = notes if notes is not None else Notes()
    rec = rec if rec is not None else Recorder(False)
    fg = doc["figure"]
    w, h = fg["width_mm"] / 25.4, fg["height_mm"] / 25.4
    pix = dpi or min(fg["dpi"], 220)
    fig = plt.figure(figsize=(w, h), dpi=pix, layout="constrained")
    if rec.on:
        rec.bind(fig, "fig", f"plt.figure(figsize=({w:.5f}, {h:.5f}), dpi={fg['dpi']}, layout='constrained')")
    S = Scene(fig, doc, tabs, rec, notes, lang)
    S.show = set(show) if show is not None else None
    st = fg["style"]
    rc = matplotlib.rcParams
    S.ctx = L.Ctx(fig, rec, palette(st["palette"]), notes, lang, rc["lines.linewidth"], rc["lines.markersize"], float(rc["font.size"]))
    grid = fg["grid"]
    gkw = {"width_ratios": grid["width_ratios"], "height_ratios": grid["height_ratios"]}
    if grid["wspace"] is not None:
        gkw["wspace"] = grid["wspace"]
    if grid["hspace"] is not None:
        gkw["hspace"] = grid["hspace"]
    gs = rec.call(fig, "add_gridspec", grid["rows"], grid["cols"], **gkw)
    S.panels = [Panel(p, _kind(p)) for p in doc["panels"]]
    S.by_id = {P.id: P for P in S.panels}
    # main panels first, in an order that serves shared axes; insets after them
    order = sorted(S.panels, key=lambda P: (P.spec["inset"] is not None, bool(P.spec["share"]["x"] or P.spec["share"]["y"])))
    for P in order:
        _make_panel(S, P, gs)
    letters = iter("abcdefghijklmnopqrstuvwxyzABCDEFGHIJ")
    for P in S.panels:
        if P.ax is None:
            continue
        top = P.segments[0]
        if P.spec["title"]:
            rec.call(top, "set_title", safe_text(P.spec["title"]))
        if fg["letters"] and P.spec["inset"] is None:
            rec.call(top, "set_title", f"({next(letters)})", loc="left", fontweight="bold")
        if P.kind == "ternary":
            _ternary_frame(S, P)
    for P in S.panels:
        if P.ax is None:
            continue
        spec = P.spec
        for lr in [x for x in spec["layers"] if x["type"] not in L.LATE]:
            _draw_layer(S, P, lr)
        _apply_scales(S, P)
        for lr in [x for x in spec["layers"] if x["type"] in L.LATE]:
            _draw_layer(S, P, lr)
        _run_fits(S, P)
        for n in spec["notes"]:
            _draw_note(S, P, n)
        if P.kind == "cartesian":
            _finish_cartesian(S, P)
            if spec["aspect"] == "equal":
                rec.call(P.ax, "set_aspect", "equal", adjustable="datalim")
        elif P.kind == "polar":
            _finish_polar(S, P)
        elif P.kind == "3d":
            _finish_3d(S, P)
        elif P.kind == "ternary":
            _finish_ternary(S, P)
        _draw_legend(S, P)
    if not isinstance(fig, SubFigure):
        fig.draw_without_rendering()
        _settle_outside(S)
        _settle_below(S)
    return S


class style_context:
    """The figure lock plus the document's matplotlib settings."""

    def __init__(self, doc: dict, notes: Notes):
        self.rc = style_rc(doc, notes)

    def __enter__(self):
        LOCK.acquire()
        self._ctx = matplotlib.rc_context(self.rc)
        try:
            self._ctx.__enter__()
        except BaseException:
            LOCK.release()
            raise
        return self.rc

    def __exit__(self, *exc):
        try:
            return self._ctx.__exit__(*exc)
        finally:
            LOCK.release()


def checked_dpi(doc: dict, dpi, notes: Notes) -> int:
    """A dpi that stays inside the pixel limit."""
    fg = doc["figure"]
    a, b = LIMITS["dpi"]
    want = int(min(max(int(dpi or fg["dpi"]), a), b))
    w, h = fg["width_mm"] / 25.4, fg["height_mm"] / 25.4
    most = math.sqrt(LIMITS["pixels"] / (w * h))
    if want > most:
        cut = max(a, int(most))
        notes.add(f"Auflösung auf {cut} dpi begrenzt (zu viele Pixel).", f"Resolution limited to {cut} dpi (too many pixels).", "dpi")
        return cut
    return want


def geometry(fig) -> list:
    """Where the axes are and what they show: compared before and after a script to know if the hit map still holds."""
    fig.draw_without_rendering()
    return [[*ax.get_position().bounds, *ax.get_xlim(), *ax.get_ylim()] for ax in fig.axes]


def keep_inside(fig) -> None:
    """A figure with a frozen layout (legend below) cannot make room for what a script adds, such as a title: the axes give way."""
    engine = fig.get_layout_engine()                # a frozen layout keeps a placeholder engine
    if isinstance(fig, SubFigure) or (engine is not None and not isinstance(engine, PlaceHolderLayoutEngine)):
        return
    W, H = fig.bbox.width, fig.bbox.height
    pad = 2 * fig.dpi / 72
    for _ in range(4):
        fig.draw_without_rendering()
        rend = fig._get_renderer()
        boxes = [b for b in (ax.get_tightbbox(rend) for ax in fig.axes if ax.get_visible()) if b is not None]
        if not boxes:
            return
        left = max(0.0, pad - min(b.x0 for b in boxes)) / W
        right = max(0.0, max(b.x1 for b in boxes) - (W - pad)) / W
        low = max(0.0, pad - min(b.y0 for b in boxes)) / H
        top = max(0.0, max(b.y1 for b in boxes) - (H - pad)) / H
        if max(left, right, low, top) * max(W, H) < 0.5:
            return
        kx, ky = max(0.4, 1 - left - right), max(0.4, 1 - low - top)
        for ax in fig.axes:
            if ax.get_axes_locator() is None:
                p = ax.get_position(original=True)
                ax.set_position([left + p.x0 * kx, low + p.y0 * ky, p.width * kx, p.height * ky])


def save(fig, fmt: str, dpi: int) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi)
    return buf.getvalue()


# ------------------------------------------------------------------------------ hit map
def _px(bb, H: float) -> list:
    return [round(float(bb.x0), 1), round(float(H - bb.y1), 1), round(float(bb.x1), 1), round(float(H - bb.y0), 1)]


def _axis_info(ax, which: str) -> dict:
    lim = [float(v) for v in getattr(ax, f"get_{which}lim")()]
    scale = getattr(ax, f"get_{which}scale")()
    out = {"lim": lim, "scale": scale}
    if scale != "linear":
        try:
            tr = getattr(ax, f"{which}axis").get_transform()
            a, b = tr.transform(np.asarray(lim))
            ts = np.linspace(0.0, 1.0, 65)
            vals = tr.inverted().transform(a + ts * (b - a))
            out["map"] = [[round(float(t), 5), float(v)] for t, v in zip(ts, vals) if np.isfinite(v)]
        except (ValueError, TypeError, AttributeError):
            pass
    return out


def _artist_points(a, H: float, cap: int):
    try:
        if hasattr(a, "get_xydata"):
            xy = np.asarray(a.get_xydata(), float)
            tr = a.get_transform()
        elif hasattr(a, "get_offsets") and hasattr(a, "get_offset_transform"):
            xy = np.asarray(a.get_offsets(), float)
            tr = a.get_offset_transform()
        else:
            return None
        if xy.ndim != 2 or not len(xy):
            return None
        if len(xy) > cap:
            xy = xy[np.linspace(0, len(xy) - 1, cap).round().astype(int)]
        px = tr.transform(xy)
        px = px[np.isfinite(px).all(axis=1)]
        return [[round(float(x), 1), round(float(H - y), 1)] for x, y in px]
    except (ValueError, TypeError, AttributeError, RuntimeError):
        return None


def _flat(arts):
    out, todo = [], list(arts or [])
    while todo:
        a = todo.pop(0)
        if a is None:
            continue
        if isinstance(a, (list, tuple)):
            todo = list(a) + todo
        elif hasattr(a, "patches") and not hasattr(a, "get_window_extent"):
            todo = list(a.patches) + todo
        else:
            out.append(a)
    return out


def _item_hit(arts, rend, H, ax_box, points: bool) -> dict:
    from matplotlib.transforms import Bbox
    boxes, pts = [], []
    for a in _flat(arts)[:400]:
        try:
            bb = a.get_window_extent(rend)
            if bb is not None and np.isfinite(bb.extents).all() and bb.width + bb.height > 0:
                boxes.append(bb)
        except (ValueError, TypeError, AttributeError, RuntimeError, NotImplementedError):
            pass
        if points and len(pts) < 600:
            p = _artist_points(a, H, 300)
            if p:
                pts.extend(p[:600 - len(pts)])
    out = {}
    if boxes:
        u = Bbox.union(boxes)
        if ax_box is not None:
            x0, y0, x1, y1 = max(u.x0, ax_box.x0), max(u.y0, ax_box.y0), min(u.x1, ax_box.x1), min(u.y1, ax_box.y1)
            u = Bbox.from_extents(x0, y0, x1, y1) if x1 > x0 and y1 > y0 else u
        out["box"] = _px(u, H)
    if pts:
        out["pts"] = pts
    return out


def _panel_axes(P: Panel, ax) -> dict:
    out = {"x": _axis_info(ax, "x"), "y": _axis_info(ax, "y")}
    if P.ax is ax:
        if "y2" in P.twins:
            out["y2"] = _axis_info(P.twins["y2"], "y")
        if "x2" in P.twins:
            out["x2"] = _axis_info(P.twins["x2"], "x")
    return out


def _result_spots(d, fig, rend, H: float) -> list:
    """Where the numbers of a fit's result block stand, in image pixels, so the page can explain them (result disclosure):
    [{name, part: "value" | "u", text, box}]. A block that cannot be measured gives none."""
    a = getattr(d, "result_text", None)
    if a is None or not a.get_visible():
        return []

    def width(s: str) -> float:
        t = Text(0, 0, s, fontproperties=a.get_fontproperties())
        t.set_figure(fig)
        return float(t.get_window_extent(rend).width)

    def before(s: str) -> float:                    # what stands before a number, with its trailing space
        return max(width(s + "x") - width("x"), 0.0) if s else 0.0

    out = []
    try:
        box = a.get_window_extent(rend)
        lines = a.get_text().split("\n")
        step = box.height / max(len(lines), 1)
        for i, (line, name) in enumerate(zip(lines, d.result_names)):
            at = line.find("$ = ")
            if at < 0:
                continue
            head, rest = line[:at + 4], line[at + 4:]
            full = width(line)
            x0 = box.x0 if a.get_ha() == "left" else box.x1 - full if a.get_ha() == "right" else (box.x0 + box.x1 - full) / 2
            top, bottom = H - (box.y1 - i * step), H - (box.y1 - (i + 1) * step)
            value, _, unc = rest.partition(" ± ")
            for part, seg, lead in (("value", value, head), ("u", unc, head + value + " ± ")):
                if not seg:
                    continue
                left = x0 + before(lead)
                out.append({"name": name, "part": part, "text": seg.strip("()").split(")")[0],
                            "box": [round(left, 1), round(top, 1), round(left + width(seg), 1), round(bottom, 1)]})
    except (ValueError, TypeError, AttributeError, RuntimeError):
        return []
    return out


def hitmap(S: Scene) -> dict:
    """Where everything is, in pixels of the image from its top left corner, for selecting objects and reading coordinates."""
    fig = S.fig
    fig.draw_without_rendering()
    rend = fig._get_renderer()
    H = float(fig.bbox.height)
    out = {"image": {"width": int(round(fig.bbox.width)), "height": int(round(H)), "dpi": float(fig.dpi)}, "panels": []}
    for P in S.panels:
        if P.ax is None:
            continue
        box = P.ax.get_window_extent(rend)
        rec = {"id": P.id, "kind": P.kind, "box": _px(box, H), "layers": [], "fits": [], "notes": [], "legend": None, "segments": []}
        if P.kind == "cartesian":
            rec["axes"] = _panel_axes(P, P.ax)
            if P.broken:
                for seg in P.segments:
                    rec["segments"].append({"box": _px(seg.get_window_extent(rend), H), "axes": _panel_axes(P, seg)})
                u = P.segments[0].get_window_extent(rend).union([s.get_window_extent(rend) for s in P.segments])
                rec["box"] = _px(u, H)
            if P.res is not None:
                rec["residuals"] = {"box": _px(P.res.get_window_extent(rend), H), "axes": {"x": _axis_info(P.res, "x"), "y": _axis_info(P.res, "y")}}
        elif P.kind == "polar":
            rec["axes"] = {"theta": {"lim": [float(v) for v in P.ax.get_xlim()]}, "r": {"lim": [float(v) for v in P.ax.get_ylim()],
                                                                                      "scale": P.ax.get_yscale()}}
        else:
            rec["axes"] = {}
        for lr in P.spec["layers"]:
            d = P.drawn.get(lr["id"])
            if d is None:
                continue
            it = {"id": lr["id"], "type": lr["type"], "on": lr["on"]}
            if P.kind != "3d":
                it.update(_item_hit(d.artists, rend, H, box if not P.broken else None, True))
            rec["layers"].append(it)
        for ft in P.spec["fits"]:
            d = P.fit_drawn.get(ft["id"])
            if d is not None:
                rec["fits"].append({"id": ft["id"], "layer": ft["layer"], **_item_hit(d.artists, rend, H, box, True),
                                    "result": _result_spots(d, fig, rend, H)})
        for nt in P.spec["notes"]:
            arts = P.note_drawn.get(nt["id"])
            if arts is not None:
                rec["notes"].append({"id": nt["id"], "kind": nt["kind"], **_item_hit(arts, rend, H, None, False)})
        if P.legend is not None:
            try:
                rec["legend"] = {"box": _px(P.legend.get_window_extent(rend), H)}
            except (ValueError, AttributeError, RuntimeError):
                pass
        out["panels"].append(rec)
    return out


# ------------------------------------------------------------------------------ the whole way
def render(doc: dict, loader=None, lang: str = "de", fmt: str = "png", dpi=None, notes: Notes | None = None, hit: bool = True,
           tabs: dict | None = None) -> dict:
    """{image bytes, hitmap, fits, notes} of a normalised document."""
    notes = notes if notes is not None else Notes()
    tabs = tabs if tabs is not None else T.resolve(doc, loader, notes)
    pix = checked_dpi(doc, dpi, notes)
    with style_context(doc, notes):
        S = build(doc, tabs, lang, notes, dpi=pix)
        try:
            out = {"image": save(S.fig, fmt, pix), "hitmap": hitmap(S) if hit else None,
                   "fits": {k: r.to_dict() for k, r in S.fits.items()}}
        finally:
            plt.close(S.fig)
    out["notes"] = notes
    return out
