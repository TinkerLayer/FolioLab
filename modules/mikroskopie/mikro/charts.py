"""Abbildungen fuer Bericht und Export (matplotlib): Bild mit Massstab, Partikel-Overlay, Histogramm,
Groessenverteilung, Form gegen Groesse, Linienprofil, Vergleich mehrerer Bilder."""
from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from labstyle import comma_ticks as _comma_ticks  # noqa: E402
from labstyle import layer as _layer  # noqa: E402
from labstyle import mark as _mark  # noqa: E402
from matplotlib import colormaps  # noqa: E402
from matplotlib.figure import SubFigure  # noqa: E402
from matplotlib.patches import Ellipse, Polygon, Rectangle  # noqa: E402

LUTS = {
    "grays": "Graustufen", "inverted": "Graustufen invertiert", "inferno": "Glut (inferno)", "magma": "Magma",
    "viridis": "Viridis", "turbo": "Spektrum (turbo)", "red": "Rot", "green": "Grün", "blue": "Blau",
    "magenta": "Magenta", "cyan": "Cyan", "yellow": "Gelb",
}
_SOLID = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1), "magenta": (1, 0, 1), "cyan": (0, 1, 1),
          "yellow": (1, 1, 0)}


def lut_table(name: str) -> np.ndarray:
    """256×3 uint8."""
    x = np.linspace(0, 1, 256)
    if name == "grays" or name not in LUTS:
        t = np.stack([x, x, x], 1)
    elif name == "inverted":
        t = np.stack([1 - x, 1 - x, 1 - x], 1)
    elif name in _SOLID:
        t = np.outer(x, _SOLID[name])
    else:
        t = colormaps[name](x)[:, :3]
    return np.round(t * 255).astype(np.uint8)


def all_luts() -> dict:
    return {k: {"label": v, "table": lut_table(k).tolist()} for k, v in LUTS.items()}


def render(img: np.ndarray, kind: str, display: dict | None) -> np.ndarray:
    """2D-Graustufen (mit Anzeigebereich und LUT) oder RGB -> H×W×3 uint8."""
    display = display or {}
    if kind == "rgb":
        lo, hi = float(display.get("min", 0)), float(display.get("max", 255))
        if hi <= lo:
            hi = lo + 1
        return np.clip((img.astype(np.float32) - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
    v = img.astype(np.float32)
    lo = float(display["min"]) if display.get("min") is not None else float(np.nanmin(v))
    hi = float(display["max"]) if display.get("max") is not None else float(np.nanmax(v))
    if hi <= lo:
        hi = lo + 1
    idx = np.clip((v - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
    return lut_table(display.get("lut", "grays"))[idx]


def nice_length(total: float) -> float:
    """Runde Laenge fuer den Massstabsbalken (etwa ein Fuenftel der Bildbreite)."""
    target = total / 5
    if target <= 0:
        return 1
    e = 10 ** math.floor(math.log10(target))
    for f in (5, 2, 1):
        if f * e <= target:
            return f * e
    return e


def _fmt(v, lang):
    s = f"{v:g}"
    return s.replace(".", ",") if lang == "de" else s


# Massstabsbalken: gleiche Einstellungen und gleiche Lageberechnung wie in der Seite (index.html, sbGeom).
# thick und font in Prozent der kürzeren Bildseite, len in der Einheit der Kalibrierung (None = automatisch).
SCALEBAR_DEFAULT = {"len": None, "pos": "br", "color": "white", "thick": 1.2, "font": 3.0, "label": True, "box": False}


def scalebar_opts(v):
    """state["scalebar"] -> Einstellungen oder None (kein Balken).

    False: kein Balken; True/None: Vorgabe; dict: Einstellungen (fehlende Schlüssel aus der Vorgabe, show=False aus).
    """
    if v is False:
        return None
    o = dict(SCALEBAR_DEFAULT)
    if isinstance(v, dict):
        if v.get("show") is False:
            return None
        o.update({k: v[k] for k in SCALEBAR_DEFAULT if v.get(k) is not None})

    def num(x, lo, hi, d):
        try:
            x = float(x)
        except (TypeError, ValueError):
            return d
        return min(hi, max(lo, x)) if math.isfinite(x) else d

    try:
        ln = float(o["len"]) if o["len"] not in (None, "") else None
    except (TypeError, ValueError):
        ln = None
    o["len"] = ln if ln is not None and math.isfinite(ln) and ln > 0 else None
    o["pos"] = o["pos"] if o["pos"] in ("br", "bl", "tr", "tl") else "br"
    o["color"] = "black" if o["color"] == "black" else "white"
    o["thick"] = num(o["thick"], 0.2, 10, SCALEBAR_DEFAULT["thick"])
    o["font"] = num(o["font"], 0.5, 15, SCALEBAR_DEFAULT["font"])
    o["label"] = bool(o["label"])
    o["box"] = bool(o["box"])
    return o


def scalebar_geom(W, H, calib, opts, lang="de", text_w=None):
    """Lage des Balkens in Bildpixeln: Balken, Beschriftung (Mitte) und Kasten."""
    base = min(W, H)
    L = opts["len"] or nice_length(W * calib.pw)
    px = L / calib.pw
    bh = max(1.0, base * opts["thick"] / 100)
    fpx = base * opts["font"] / 100
    m = base * 0.04
    text = f"{_fmt(L, lang)} {calib.unit}"
    th = fpx * 1.15 if opts["label"] else 0.0
    gap = fpx * 0.25 if opts["label"] else 0.0
    tw = (text_w if text_w is not None else 0.62 * fpx * len(text)) if opts["label"] else 0.0
    bw = max(px, tw)
    blk = th + gap + bh
    pad = fpx * 0.35 if opts["box"] else 0.0
    x0 = W - m - pad - bw if opts["pos"][1] == "r" else m + pad
    y0 = H - m - pad - blk if opts["pos"][0] == "b" else m + pad
    return {"L": L, "px": px, "text": text, "font_px": fpx,
            "bar": (x0 + (bw - px) / 2, y0 + th + gap, px, bh),
            "text_xy": (x0 + bw / 2, y0 + th / 2),
            "box": (x0 - pad, y0 - pad, bw + 2 * pad, blk + 2 * pad)}


def draw_scalebar(ax, W, H, calib, opts, lang="de", width_in=6.4):
    g = scalebar_geom(W, H, calib, opts, lang)
    fg, bg = ("black", "white") if opts["color"] == "black" else ("white", "black")
    if opts["box"]:
        x, y, w, h = g["box"]
        ax.add_patch(Rectangle((x, y), w, h, facecolor=bg, edgecolor="none", alpha=0.65))
    x, y, w, h = g["bar"]
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fg, edgecolor="none" if opts["box"] else bg,
                           lw=0 if opts["box"] else 0.6))
    if opts["label"]:
        pt = g["font_px"] * width_in * 72 / W          # Bildpixel -> Punkt
        kw = {} if opts["box"] else {"path_effects": [pe.withStroke(linewidth=max(1.5, pt * 0.2), foreground=bg)]}
        ax.text(*g["text_xy"], g["text"], color=fg, ha="center", va="center", fontsize=pt, fontweight="bold", **kw)
    return g


def _on(show, pid) -> bool:
    """Ein Teil, der erst auf Wunsch gezeichnet wird: ohne Auswahl (show=None) bleibt er weg."""
    return show is not None and pid in show


def _legend_rows(ax, rows, show) -> None:
    """Kennzahlen als Zeilen der Legende: [(Teil, Text)], nur die gewählten."""
    for pid, text in rows or ():
        if _on(show, pid):
            _layer(ax.plot([], [], " ", label=text), pid)


def _draw_test_lines(ax, grid) -> list:
    """Prüflinien der Korngrösse (grain.test_lines) in Bildkoordinaten; grid: {lines, box (x0, y0, Breite, Höhe)}."""
    x0, y0, w, h = grid["box"]
    kw = {"color": "#00e676", "lw": 0.8, "alpha": 0.9}
    arts = []
    for ln in grid["lines"]:
        if ln["kind"] == "h":
            arts += ax.plot([x0, x0 + w], [y0 + ln["pos"] + 0.5] * 2, **kw)
        elif ln["kind"] == "v":
            arts += ax.plot([x0 + ln["pos"] + 0.5] * 2, [y0, y0 + h], **kw)
        else:
            d = 2 * float(ln["pos"])
            arts.append(ax.add_patch(Ellipse((x0 + w / 2, y0 + h / 2), d, d, fill=False, ec=kw["color"], lw=kw["lw"],
                                             alpha=kw["alpha"])))
    return arts


def fig_image(rgb: np.ndarray, calib, lang="de", overlay: np.ndarray | None = None, rois=None, scalebar=True,
              labels=None, width_in=6.4, show=None, extra=None):
    """Bild als Abbildung; scalebar: False, True oder Einstellungen (siehe scalebar_opts).

    overlay, rois, labels und der Balken sind die Teile umrisse, auswahl, nummern, massstab: gezeichnet und markiert,
    ausblenden macht die Stilangabe. extra: {umrisse, auswahl, nummern, pruefraster} für Teile, die diese Abbildung erst
    auf Wunsch zeigt (show)."""
    H, W = rgb.shape[:2]
    h_in = width_in * H / W
    fig = plt.figure(figsize=(width_in, h_in))
    if isinstance(fig, SubFigure):                       # Feld einer Kombination: Platz für den Buchstaben darüber
        w, h = fig.get_size_inches()
        width_in = min(w, h * W / H)
        ax = fig.add_subplot(111)
    else:
        ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(rgb, interpolation="nearest", extent=(0, W, H, 0))
    if overlay is not None:
        _mark(ax.imshow(overlay, interpolation="nearest", extent=(0, W, H, 0)), "umrisse")
    for r in rois or []:
        before = set(ax.get_children())
        _draw_roi(ax, r)
        _mark([a for a in ax.get_children() if a not in before], "auswahl")
    fs = max(5, min(9, 900 / max(W, H) * 6))
    if labels:
        for i, (x, y) in enumerate(labels, 1):
            _mark(ax.text(x, y, str(i), color="#ffeb3b", fontsize=fs, ha="center", va="center", fontweight="bold"), "nummern")
    opts = scalebar_opts(scalebar)
    if opts and calib.calibrated:
        before = set(ax.get_children())
        draw_scalebar(ax, W, H, calib, opts, lang, width_in)
        _mark([a for a in ax.get_children() if a not in before], "massstab")
    extra = extra or {}
    if _on(show, "umrisse") and extra.get("umrisse") is not None:
        _layer(ax.imshow(extra["umrisse"], interpolation="nearest", extent=(0, W, H, 0)), "umrisse")
    if _on(show, "auswahl"):
        for r in extra.get("auswahl") or []:
            before = set(ax.get_children())
            _draw_roi(ax, r)
            _layer([a for a in ax.get_children() if a not in before], "auswahl")
    if _on(show, "nummern"):
        for i, (x, y) in enumerate(extra.get("nummern") or [], 1):
            _layer(ax.text(x, y, str(i), color="#ffeb3b", fontsize=fs, ha="center", va="center", fontweight="bold"), "nummern")
    if _on(show, "pruefraster") and extra.get("pruefraster"):
        _layer(_draw_test_lines(ax, extra["pruefraster"]), "pruefraster")
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    return fig


def _draw_roi(ax, r, color="#ffeb3b"):
    t = r.get("type")
    kw = dict(fill=False, ec=color, lw=1.2)
    if t == "rect":
        ax.add_patch(Rectangle((r["x"], r["y"]), r["w"], r["h"], **kw))
    elif t == "oval":
        ax.add_patch(Ellipse((r["x"] + r["w"] / 2, r["y"] + r["h"] / 2), abs(r["w"]), abs(r["h"]), **kw))
    elif t in ("polygon", "freehand", "traced"):
        ax.add_patch(Polygon(np.asarray(r["pts"]), closed=True, **kw))
    elif t == "line":
        ax.plot([r["x1"], r["x2"]], [r["y1"], r["y2"]], color=color, lw=1.4)
    elif t == "point":
        p = np.asarray(r.get("pts") or [])
        if len(p):
            ax.plot(p[:, 0], p[:, 1], "+", color=color, ms=8, mew=1.6)
    name = r.get("name")
    if name and t != "point":
        x = r.get("x", r.get("x1", (r.get("pts") or [[0, 0]])[0][0]))
        y = r.get("y", r.get("y1", (r.get("pts") or [[0, 0]])[0][1]))
        ax.text(x, y, " " + name, color=color, fontsize=7, va="bottom",
                path_effects=[pe.withStroke(linewidth=2, foreground="black")])


def _style(ax, lang="de"):
    ax.grid(True, alpha=0.3)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    _comma_ticks(ax, lang)                               # decimal comma in German, point in English, true minus


PHASE_COLORS = ("#1a73e8", "#188038", "#e37400", "#9334e6", "#007b83", "#c5221f", "#795548", "#5f6368")


def fig_hist(values: np.ndarray, lang="de", thr: dict | None = None, unit_label=None, show=None, options=None,
             phases=None, rows=None):
    """Grauwerthistogramm. phases: Zeilen von phases.analyze (Teil phasen); rows: Kennzahlen für die Legende;
    options["y"]: "log" (Vorgabe) oder "lin"."""
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    v = values[np.isfinite(values)].ravel()
    _mark(ax.hist(v, bins=256, color="#5f6368", histtype="stepfilled", alpha=0.85)[2], "verteilung")
    if thr and thr.get("lo") is not None:
        _mark(ax.axvspan(thr["lo"], thr["hi"], color="#d93025", alpha=0.15,
                         label=("Schwellenbereich" if lang == "de" else "Threshold range")), "schwelle")
        _mark(ax.axvline(thr["value"] if thr.get("value") is not None else thr["lo"], color="#d93025", lw=1.2), "schwelle")
    if _on(show, "phasen"):
        for i, p in enumerate(phases or []):
            _layer(ax.axvspan(p["lo"], p["hi"], color=PHASE_COLORS[i % len(PHASE_COLORS)], alpha=0.2, lw=0,
                              label=f"{p['name']}: {_fmt(round(p['fraction'], 2), lang)} %"), "phasen")
    _legend_rows(ax, rows, show)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(frameon=False, fontsize=8)
    ax.set_xlabel(unit_label or ("Grauwert" if lang == "de" else "Grey value"))
    ax.set_ylabel("Pixel" if lang == "de" else "Pixels")
    if (options or {}).get("y") != "lin":
        ax.set_yscale("log")
    _style(ax, lang)
    fig.tight_layout()
    return fig


def _weights(rows):
    return np.array([float(r.get("Weight", 1.0) or 1.0) for r in rows], dtype=float)


def _sum_axis(ax, lang, label):
    """Zweite y-Achse für eine Summenkurve (0 bis 100 %); entsteht nur, wenn die Kurve gewählt ist."""
    tw = ax.twinx()
    tw.set_ylim(0, 102)
    tw.set_ylabel(label)
    tw.grid(False)
    tw.spines["top"].set_visible(False)
    _comma_ticks(tw, lang)
    return tw


def _cum(v, w):
    o = np.argsort(v, kind="stable")
    return v[o], np.cumsum(w[o]) / w.sum() * 100


def _legend_place(with_sum: bool, fig) -> dict:
    """Mit Summenkurve steht die eine Legende über dem Diagramm: die zweite Achse läge sonst über ihr. In einem Feld
    einer Kombination etwas höher, damit sie den Buchstaben (a)/(b) frei lässt."""
    if not with_sum:
        return {}
    return {"loc": "lower right", "bbox_to_anchor": (1.0, 1.08 if isinstance(fig, SubFigure) else 1.02), "ncols": 2}


def fig_sizes(rows: list[dict], unit: str, lang="de", key="ECD", show=None, options=None, stats=None, legend_rows=None):
    """Anzahlverteilung (Q0). Mit Randkorrektur zaehlt jedes Partikel mit seinem Gewicht (Miles-Lantuéjoul).

    options["gewicht"] = "q3": dieselben Partikel nach Volumen (w·d³) mit Dv10/Dv50/Dv90. stats: Zusammenfassung der
    Partikelanalyse; die wählbaren Linien zeigen nur deren Werte."""
    from .measure import wquantile
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    v = np.array([r[key] for r in rows], dtype=float)
    w = _weights(rows)
    corr = bool(v.size) and not np.allclose(w, 1.0)
    s = (stats or {}) if key == "ECD" else {}
    vol = (options or {}).get("gewicht") == "q3" and s.get("Dv50") is not None
    de = lang == "de"
    wv = w * v ** 3 if vol else w
    if v.size:
        bins = max(5, min(40, int(math.sqrt(v.size)) * 2))
        if vol:
            bars = ax.hist(v, bins=bins, weights=wv * 100.0 / wv.sum(), color="#1a73e8", alpha=0.85, edgecolor="white")
        else:
            bars = ax.hist(v, bins=bins, weights=w, color="#1a73e8", alpha=0.85, edgecolor="white")
        _mark(bars[2], "balken")
        if vol:
            _mark(ax.axvline(s["Dv50"], color="#d93025", lw=1.4, ls="--",
                             label=f"Dv50 (Q3) = {_fmt(round(s['Dv50'], 3), lang)} {unit}"), "d50")
        else:
            d50 = wquantile(v, w, (0.5,))[0]
            _mark(ax.axvline(d50, color="#d93025", lw=1.4, ls="--", label=f"D50 (Q0) = {_fmt(round(d50, 3), lang)} {unit}"), "d50")
        if _on(show, "quantile"):
            for k, tag in ((("Dv10", "Q3"), ("Dv90", "Q3")) if vol else (("D10", "Q0"), ("D90", "Q0"))):
                if s.get(k) is not None:
                    _layer(ax.axvline(s[k], color="#d93025", lw=1.1, ls=":",
                                      label=f"{k} ({tag}) = {_fmt(round(s[k], 3), lang)} {unit}"), "quantile")
        if _on(show, "mittel") and s.get("MeanECD") is not None:
            m = s["MeanECD"]
            _layer(ax.axvline(m, color="#188038", lw=1.3, ls="-.",
                              label=f"{'Mittelwert' if de else 'Mean'} (Q0) = {_fmt(round(m, 3), lang)} {unit}"), "mittel")
            if _on(show, "streuung") and s.get("SDECD") is not None:
                sd = s["SDECD"]
                _layer(ax.axvspan(m - sd, m + sd, color="#188038", alpha=0.12, lw=0,
                                  label=f"± {'Std.-Abw.' if de else 'SD'} = {_fmt(round(sd, 3), lang)} {unit}"), "streuung")
        with_sum = _on(show, "summe")
        if with_sum:                                     # Eintrag in der Legende der Hauptachse
            _layer(ax.plot([], [], color="#202124", lw=1.2, label="Summenkurve" if de else "Cumulative curve"), "summe")
        _legend_rows(ax, legend_rows, show)
        ax.legend(frameon=False, fontsize=8, **_legend_place(with_sum, fig))
        if with_sum:
            tw = _sum_axis(ax, lang, ("Summenhäufigkeit " if de else "Cumulative frequency ") + ("Q3" if vol else "Q0") + " [%]")
            x, y = _cum(v, wv)
            _layer(tw.step(x, y, where="post", color="#202124", lw=1.2), "summe")
    lab = {"ECD": ("Äquivalentdurchmesser", "Equivalent circle diameter"), "Feret": ("Feret-Durchmesser", "Feret diameter")}
    ax.set_xlabel(f"{lab.get(key, (key, key))[0 if lang == 'de' else 1]} [{unit}]")
    ylab = ("Volumenanteil [%]" if de else "Volume fraction [%]") if vol else ("Anzahl" if de else "Count")
    if corr:
        ylab += " (randkorrigiert)" if de else " (edge-corrected)"
    ax.set_ylabel(ylab)
    _style(ax, lang)
    fig.tight_layout()
    return fig


def fig_cumulative(rows: list[dict], unit: str, lang="de", show=None, stats=None):
    """Summenkurven des Äquivalentdurchmessers nach Anzahl (Q0) und Volumen (Q3) mit den D-Werten der Analyse."""
    de = lang == "de"
    show = {"q0", "q0.d"} if show is None else set(show)
    s = stats or {}
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    v = np.array([r["ECD"] for r in rows], dtype=float)
    w = _weights(rows)
    for pid, wt, col, name, keys in (("q0", w, "#1a73e8", "Anzahl (Q0)" if de else "Number (Q0)", ("D10", "D50", "D90")),
                                     ("q3", w * v ** 3, "#e37400", "Volumen (Q3)" if de else "Volume (Q3)", ("Dv10", "Dv50", "Dv90"))):
        if pid not in show or not v.size:
            continue
        x, y = _cum(v, wt)
        _layer(ax.step(x, y, where="post", color=col, lw=1.5, label=name), pid)
        if pid + ".d" in show:
            for q, k in zip((10, 50, 90), keys):
                if s.get(k) is None:
                    continue
                _layer(ax.plot([s[k]], [q], "o", ms=4.5, color=col), pid + ".d")
                # Q3 liegt rechts von Q0: Q0 links oberhalb der steigenden Kurve (D10 rechts, sonst am Achsenrand), Q3 rechts darunter
                left = pid == "q0" and q > 10
                _layer(ax.annotate(f"{k} = {_fmt(round(s[k], 3), lang)}", (s[k], q), textcoords="offset points",
                                   xytext=(-6, 3) if left else (6, -9), ha="right" if left else "left",
                                   fontsize=7, color=col), pid + ".d")
    ax.set_xlabel(("Äquivalentdurchmesser" if de else "Equivalent circle diameter") + f" [{unit}]")
    ax.set_ylabel(("Summenhäufigkeit" if de else "Cumulative frequency") + " [%]")
    ax.set_ylim(0, 102)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style(ax, lang)
    fig.tight_layout()
    return fig


def overlay_bins(a: np.ndarray, b: np.ndarray, n: int | None = None) -> np.ndarray:
    """Gemeinsame Klassen für zwei Verteilungen (Bereich beider, Anzahl nach der kleineren Stichprobe)."""
    v = np.concatenate([a, b])
    lo, hi = float(np.min(v)), float(np.max(v))
    if hi <= lo:
        hi = lo + 1.0
    n = n or max(6, min(40, int(math.sqrt(min(a.size, b.size))) * 2))
    return np.linspace(lo, hi, n + 1)


def fig_sizes_overlay(ecd, other, unit: str, lang="de", names=("Partikel", "Datensatz"), weights=None, show=None,
                      stats=None, legend_rows=None):
    """I-04: Grössenverteilung der Partikel mit einer Vergleichsverteilung aus einem Datensatz (relative Häufigkeit,
    gemeinsame Klassen, beide anzahlgewichtet Q0; Partikel mit den Gewichten der Randkorrektur) und den D50 beider.
    stats: (Kennwerte der Partikel, der Vergleichsverteilung) aus compare.stats für die wählbaren Linien."""
    from .measure import wquantile
    a = np.asarray(ecd, dtype=float)
    b = np.asarray(other, dtype=float)
    wa = np.ones_like(a) if weights is None else np.asarray(weights, dtype=float)
    de = lang == "de"
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    if a.size and b.size:
        edges = overlay_bins(a, b)
        for pid, v, wv, col, name, kw in ((None, a, wa, "#1a73e8", names[0], {"alpha": 0.55, "edgecolor": "white"}),
                                          ("vergleich", b, np.ones_like(b), "#e37400", names[1], {"histtype": "step", "lw": 1.8})):
            bars = ax.hist(v, bins=edges, weights=wv * 100.0 / wv.sum(), color=col, label=f"{name} (n = {v.size})", **kw)[2]
            _mark(list(bars), pid)
            d50 = wquantile(v, wv, (0.5,))[0]
            _mark(ax.axvline(d50, color=col, lw=1.3, ls="--", label=f"D50 (Q0) = {_fmt(round(d50, 3), lang)} {unit}"), pid)
        si, sd = stats if stats else ({}, {})
        for prefix, st, col, name in (("", si, "#1a73e8", names[0]), ("vergleich.", sd, "#e37400", names[1])):
            if _on(show, prefix + "quantile"):
                for k in ("D10", "D90"):
                    if st.get(k) is not None:
                        _layer(ax.axvline(st[k], color=col, lw=1.0, ls=":",
                                          label=f"{name}: {k} = {_fmt(round(st[k], 3), lang)} {unit}"), prefix + "quantile")
            if _on(show, prefix + "mittel") and st.get("mean") is not None:
                txt = f"{name}: {'Mittelwert' if de else 'mean'} = {_fmt(round(st['mean'], 3), lang)}"
                if st.get("sd") is not None:
                    txt += f" ± {_fmt(round(st['sd'], 3), lang)}"
                _layer(ax.axvline(st["mean"], color=col, lw=1.1, ls="-.", label=f"{txt} {unit}"), prefix + "mittel")
        with_sum = _on(show, "summe")
        curves = [(a, wa, "#1a73e8", names[0])]
        if with_sum and _on(show, "vergleich"):
            curves.append((b, np.ones_like(b), "#e37400", names[1]))
        if with_sum:                                     # Einträge in der Legende der Hauptachse
            word = "Summenkurve" if de else "Cumulative curve"
            for _v, _w, col, name in curves:
                _layer(ax.plot([], [], color=col, lw=1.1, label=f"{word} {name} (Q0)"), "summe")
        _legend_rows(ax, legend_rows, show)
        ax.legend(frameon=False, fontsize=8, **_legend_place(with_sum, fig))
        if with_sum:
            tw = _sum_axis(ax, lang, ("Summenhäufigkeit Q0" if de else "Cumulative frequency Q0") + " [%]")
            for cv, cw, col, _name in curves:
                x, y = _cum(cv, cw)
                _layer(tw.step(x, y, where="post", color=col, lw=1.1), "summe")
    ax.set_xlabel(("Äquivalentdurchmesser / Länge" if lang == "de" else "Equivalent diameter / length") + f" [{unit}]")
    ax.set_ylabel(("Relative Häufigkeit (Anzahl)" if lang == "de" else "Relative frequency (number)") + " [%]")
    _style(ax, lang)
    fig.tight_layout()
    return fig


SHAPE_KEYS = {"Circ.": ("Circ", "Zirkularität", "Circularity"), "AR": ("AR", "Seitenverhältnis", "Aspect ratio"),
              "Solidity": ("Solidity", "Solidität", "Solidity")}


def fig_shape(rows: list[dict], unit: str, lang="de", show=None, options=None, stats=None, legend_rows=None):
    """Formkennwert gegen Äquivalentdurchmesser; options["y"]: Circ. (Vorgabe), AR oder Solidity."""
    de = lang == "de"
    yk = (options or {}).get("y", "Circ.")
    yk = yk if yk in SHAPE_KEYS else "Circ."
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    x = np.array([r["ECD"] for r in rows], dtype=float)
    y = np.array([r[yk] for r in rows], dtype=float)
    _mark(ax.scatter(x, y, s=14, color="#9334e6", alpha=0.75, edgecolors="none"), "punkte")
    if yk != "AR":
        ax.set_ylim(0, 1.05)
    s = stats or {}
    name = SHAPE_KEYS[yk][1 if de else 2]
    m, sd = s.get("Mean" + SHAPE_KEYS[yk][0]), s.get("SD" + SHAPE_KEYS[yk][0])
    if _on(show, "mittel.y") and m is not None:
        _layer(ax.axhline(m, color="#202124", lw=1.2, ls="--",
                          label=f"{'Mittelwert' if de else 'Mean'} {name} = {_fmt(round(m, 3), lang)}"), "mittel.y")
        if _on(show, "streuung.y") and sd is not None:
            _layer(ax.axhspan(m - sd, m + sd, color="#202124", alpha=0.08, lw=0,
                              label=f"± {'Std.-Abw.' if de else 'SD'} = {_fmt(round(sd, 3), lang)}"), "streuung.y")
    if _on(show, "mittel.x") and s.get("MeanECD") is not None:
        _layer(ax.axvline(s["MeanECD"], color="#188038", lw=1.2, ls="-.",
                          label=f"{'Mittlerer ECD' if de else 'Mean ECD'} = {_fmt(round(s['MeanECD'], 3), lang)} {unit}"), "mittel.x")
    if _on(show, "d50") and s.get("D50") is not None:
        _layer(ax.axvline(s["D50"], color="#d93025", lw=1.2, ls="--",
                          label=f"D50 (Q0) = {_fmt(round(s['D50'], 3), lang)} {unit}"), "d50")
    _legend_rows(ax, legend_rows, show)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(frameon=False, fontsize=8)
    ax.set_xlabel(("Äquivalentdurchmesser" if lang == "de" else "Equivalent circle diameter") + f" [{unit}]")
    ax.set_ylabel(name)
    _style(ax, lang)
    fig.tight_layout()
    return fig


def fig_profile(dist: np.ndarray, vals: np.ndarray, unit: str, lang="de", show=None, stats=None, thr=None, legend_rows=None):
    """Linienprofil. stats: Messwerte derselben Linie (measure.measure); thr: Schwelle für die wählbaren Grenzen."""
    de = lang == "de"
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    _mark(ax.plot(dist, vals, color="#1a73e8", lw=1.3), "kurve")
    s = stats or {}
    gv = lambda x: _fmt(round(x, 1), lang)               # noqa: E731
    if _on(show, "mittel") and s.get("Mean") is not None:
        _layer(ax.axhline(s["Mean"], color="#202124", lw=1.2, ls="--",
                          label=f"{'Mittelwert' if de else 'Mean'} = {gv(s['Mean'])}"), "mittel")
        if _on(show, "streuung") and s.get("StdDev") is not None:
            _layer(ax.axhspan(s["Mean"] - s["StdDev"], s["Mean"] + s["StdDev"], color="#202124", alpha=0.08, lw=0,
                              label=f"± {'Std.-Abw.' if de else 'SD'} = {gv(s['StdDev'])}"), "streuung")
    if _on(show, "median") and s.get("Median") is not None:
        _layer(ax.axhline(s["Median"], color="#188038", lw=1.1, ls="-.", label=f"Median = {gv(s['Median'])}"), "median")
    if _on(show, "minmax") and s.get("Min") is not None and s.get("Max") is not None:
        _layer(ax.axhline(s["Min"], color="#5f6368", lw=0.9, ls=":", label=f"Min = {gv(s['Min'])}"), "minmax")
        _layer(ax.axhline(s["Max"], color="#5f6368", lw=0.9, ls=":", label=f"Max = {gv(s['Max'])}"), "minmax")
    if _on(show, "schwelle") and thr and thr.get("lo") is not None:
        _layer(ax.axhspan(thr["lo"], thr["hi"], color="#d93025", alpha=0.1, lw=0,
                          label=f"{'Schwellenbereich' if de else 'Threshold range'}: {gv(thr['lo'])}–{gv(thr['hi'])}"), "schwelle")
    _legend_rows(ax, legend_rows, show)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(frameon=False, fontsize=8)
    ax.set_xlabel(("Abstand" if lang == "de" else "Distance") + f" [{unit}]")
    ax.set_ylabel("Grauwert" if lang == "de" else "Grey value")
    _style(ax, lang)
    fig.tight_layout()
    return fig


def fig_compare(series: list, unit: str, lang="de", show=None, options=None, marks=None):
    """Summenverteilung Q0 des Aequivalentdurchmessers je Bild; series: (Name, Werte) oder (Name, Werte, Gewichte).
    marks: je Bild {D10, D50, D90} aus der Partikelanalyse, in der Einheit des Vergleichs; options["x"]: "lin" oder "log"."""
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    colors = ["#1a73e8", "#d93025", "#188038", "#9334e6", "#e37400", "#007b83"]
    for i, s in enumerate(series):
        name, v = s[0], np.asarray(s[1], dtype=float)
        w = np.ones_like(v) if len(s) < 3 or s[2] is None else np.asarray(s[2], dtype=float)
        o = np.argsort(v, kind="stable")
        v, w = v[o], w[o]
        if v.size:
            _mark(ax.step(v, np.cumsum(w) / w.sum() * 100, where="post", color=colors[i % len(colors)],
                          lw=1.5, label=f"{name} (n = {v.size})"), "kurven")
    for i, mk in enumerate(marks or []):
        col = colors[i % len(colors)]
        if _on(show, "d50") and (mk or {}).get("D50") is not None:
            _layer(ax.plot([mk["D50"]], [50], "o", ms=5, color=col, zorder=5), "d50")
            if _on(show, "d50.wert"):
                _layer(ax.annotate(_fmt(round(mk["D50"], 3), lang), (mk["D50"], 50), textcoords="offset points", xytext=(5, -9),
                                   fontsize=7, color=col), "d50.wert")
        if _on(show, "quantile"):
            for k, q, sym in (("D10", 10, "v"), ("D90", 90, "^")):
                if (mk or {}).get(k) is not None:
                    _layer(ax.plot([mk[k]], [q], sym, ms=5, color=col, zorder=5), "quantile")
    if (options or {}).get("x") == "log":
        ax.set_xscale("log")
    ax.set_xlabel(("Äquivalentdurchmesser" if lang == "de" else "Equivalent circle diameter") + f" [{unit}]")
    ax.set_ylabel(("Summenhäufigkeit Q0" if lang == "de" else "Cumulative frequency Q0") + " [%]")
    ax.set_ylim(0, 102)
    ax.legend(frameon=False, fontsize=8)
    _style(ax, lang)
    fig.tight_layout()
    return fig

