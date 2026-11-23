"""Abbildungen (matplotlib) für Export und Bericht. Wellenzahlachse wie üblich fallend (links hohe Wellenzahlen)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import labstyle  # noqa: E402

from .readers import ylabel  # noqa: E402

COLORS = ["#007b83", "#c2410c", "#4338ca", "#15803d", "#a21caf", "#b45309", "#0369a1", "#be123c"]
INK, MUTED, GRIDC = "#1f1d24", "#625d6b", "#e4e1ea"


def _style(ax, lang, yunit=None, ylab=None):
    ax.set_xlabel("Wellenzahl [cm⁻¹]" if lang == "de" else "Wavenumber [cm⁻¹]", color=INK)
    if ylab or yunit:
        ax.set_ylabel(ylab or ylabel(yunit, lang), color=INK)
    ax.grid(True, color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8.5)
    labstyle.comma_ticks(ax, lang)                       # decimal comma in German, point in English, true minus


def _part(arts, pid):
    """Mark artists as one part of the figure (labstyle: what the report can switch off with its caption and sources)."""
    if pid:
        for a in arts if isinstance(arts, (list, tuple)) else [arts]:
            a._labpart = pid
    return arts


def _fmt(v, lang, nd=0):
    s = f"{v:.{nd}f}"
    return s.replace(".", ",") if lang == "de" else s


def _on(show, pid):
    """A layer added for composing is drawn only while chosen; without a choice (show=None) the figure is as it was.
    Parts that were always drawn stay in the axes (labstyle hides them), so their style keys and limits hold."""
    return show is not None and pid in show


def _txt(s):
    """Plain text for matplotlib: a dollar sign in a name is no formula."""
    return str(s).replace("$", r"\$")


def _rows(ax, rows, show):
    """Key figures as legend rows: {part: [texts]}. Returns True when a row was drawn."""
    drawn = False
    for pid, texts in (rows or {}).items():
        if _on(show, pid):
            for t in texts:
                labstyle.layer(ax.plot([], [], " ", label=_txt(t)), pid)
                drawn = True
    return drawn


def _spans(ax, ranges, pid, label, **kw):
    """Shaded ranges [[high, low], ...] as one layer with one legend entry."""
    for k, (hi, lo) in enumerate(ranges or []):
        labstyle.layer(ax.axvspan(min(lo, hi), max(lo, hi), **({"label": label} if k == 0 else {}), **kw), pid)


def _vlines(ax, xs, pid, label, **kw):
    """Vertical lines at wavenumbers as one layer with one legend entry."""
    for k, v in enumerate(xs or []):
        labstyle.layer(ax.axvline(v, **({"label": label} if k == 0 and label else {}), **kw), pid)


def _band_notes(ax, peaks, labelled, valley, show, lang):
    """What can stand at a labelled band, in lanes beyond its wavenumber: number of the table, FWHM, assignment."""
    wanted = [k for k in ("banden.nr", "banden.fwhm", "banden.zuordnung") if _on(show, k)]
    if not wanted or not labelled:
        return
    number = {id(p): i for i, p in enumerate(peaks, 1)}
    sign, va = (-1, "top") if valley else (1, "bottom")
    base = 29 if _on(show, "banden") else 9
    rend = ax.figure.canvas.get_renderer()               # Agg, set at the top of this file
    pt = ax.figure.dpi / 72.0
    stacks = []
    for p in labelled:
        at, made = base, []
        for k in wanted:
            if k == "banden.nr":
                text, rot, size = str(number[id(p)]), 0, 6.5
            elif k == "banden.fwhm":
                w = p.get("fwhm")
                if w is None or not np.isfinite(w):
                    continue
                text, rot, size = "FWHM " + _fmt(w, lang), 90, 6
            else:                                        # short form; the table of bands has the full wording
                text = _txt((p.get("assign") or [""])[0].split(" (")[0])
                if not text:
                    continue
                rot, size = 90, 5.6
            t = labstyle.layer(ax.annotate(text, (p["x"], p["y"]), xytext=(0, sign * at), textcoords="offset points",
                                           rotation=rot, ha="center", va=va, fontsize=size,
                                           color=MUTED if k != "banden.nr" else INK), k)
            made.append(t)
            at += t.get_window_extent(rend).height / pt + 3  # the next lane starts after this text
        stacks.append((p, made))
    # room for the longest stack inside the axes, measured on the drawn texts
    height = max(ax.get_window_extent(rend).height, 1.0)
    lo, hi = ax.get_ylim()
    new_lo, new_hi = lo, hi
    for p, made in stacks:
        if not made:
            continue
        py = ax.transData.transform((p["x"], p["y"]))[1]
        boxes = [t.get_window_extent(rend) for t in made]
        reach = py - min(b.y0 for b in boxes) if valley else max(b.y1 for b in boxes) - py
        f = min(reach / height + 0.04, 0.8)
        if valley:
            new_lo = min(new_lo, hi - (hi - p["y"]) / (1 - f))
        else:
            new_hi = max(new_hi, lo + (p["y"] - lo) / (1 - f))
    ax.set_ylim(new_lo, new_hi)
    if valley and new_lo < 0:                            # the room below is for labels: no negative % on the axis
        ax.set_yticks([t for t in ax.get_yticks() if 0 <= t <= new_hi])
        ax.set_ylim(new_lo, new_hi)


def _spectrum_layers(ax, series, offs, peaks, labelled, yunit, lang, show, extra):
    """The layers of a spectrum that are off until chosen. Returns True when one of them needs a legend."""
    if show is None:
        return False
    de = lang == "de"
    valley = yunit in ("T", "R")
    before = len(ax.get_legend_handles_labels()[1])
    if peaks and _on(show, "banden.punkte"):
        labstyle.layer(ax.plot([p["x"] for p in peaks], [p["y"] for p in peaks], ls="", marker="o", ms=2.8, color=COLORS[1],
                               zorder=5), "banden.punkte")
    _band_notes(ax, peaks or [], labelled, valley, show, lang)
    for i, s in enumerate(series):                       # comparison: the bands of each sample on its curve
        pid = f"{s.get('part')}.banden"
        if s.get("bands") and _on(show, pid):
            labstyle.layer(ax.plot([p["x"] for p in s["bands"]], [p["y"] + offs[i] for p in s["bands"]], ls="", marker="o",
                                   ms=2.4, color=COLORS[i % len(COLORS)], zorder=5), pid)
    if _on(show, "flaechen.lage"):
        _vlines(ax, extra.get("positions"), "flaechen.lage", "Lage des Maximums" if de else "Position of the maximum",
                color=COLORS[0], lw=0.8, ls=":")
    if _on(show, "qa.rauschen"):
        _spans(ax, extra.get("noisy"), "qa.rauschen", "Verrauschter Bereich" if de else "Noisy range", facecolor="none",
               edgecolor=MUTED, hatch="////", lw=0, alpha=0.4)
    if _on(show, "gruppen.fehlend"):
        _spans(ax, extra.get("absent"), "gruppen.fehlend", "Ohne Schlüsselbande" if de else "No key band", color="#b45309",
               alpha=0.07, lw=0)
    _rows(ax, extra.get("rows"), show)
    return len(ax.get_legend_handles_labels()[1]) > before


def fig_spectra(series, yunit, lang="de", peaks=None, regions=None, stacked=False, xlim=None, label_peaks=25,
                show=None, options=None, extra=None):
    """series: [{"name", "x", "y"}]; peaks: Peaks der ersten Kurve; regions: [(von, bis, Text)] schattiert.

    show, options: what is chosen (labcompose); extra: computed values the layers draw (noisy, absent, positions, rows)."""
    if (options or {}).get("anordnung") == "overlay":
        stacked = False
    fig, ax = plt.subplots(figsize=(6.6, 3.6 if len(series) < 4 or not stacked else 1.2 + 0.7 * len(series)))
    off = 0.0
    step = 0.0
    offs = []
    if stacked and len(series) > 1:
        step = 1.1 * max(float(np.ptp(s["y"])) for s in series)
    for i, s in enumerate(series):
        col = COLORS[i % len(COLORS)]
        _part(ax.plot(s["x"], np.asarray(s["y"]) + off, color=col, lw=1.0, label=s["name"]), s.get("part"))
        offs.append(off)
        if stacked:
            off -= step
    for lo, hi, txt in regions or []:
        _part(ax.axvspan(min(lo, hi), max(lo, hi), color="#007b83", alpha=0.08, lw=0), "flaechen")
        if txt:
            _part(ax.text((lo + hi) / 2, 1.0, txt, transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=7,
                          color=MUTED), "flaechen")
    labelled = []
    if peaks and series:
        valley = yunit in ("T", "R")
        top = sorted(peaks, key=lambda p: -p.get("prom", 0))
        yr = float(np.ptp(series[0]["y"])) or 1.0
        lo_x, hi_x = (min(xlim), max(xlim)) if xlim else (float(np.min(series[0]["x"])), float(np.max(series[0]["x"])))
        min_dx = 0.02 * (hi_x - lo_x)          # Beschriftungen dürfen sich nicht überlappen
        placed = []
        for p in top:
            if len(placed) >= label_peaks or not (lo_x <= p["x"] <= hi_x):
                continue
            if any(abs(p["x"] - q) < min_dx for q in placed):
                continue
            placed.append(p["x"])
            labelled.append(p)
            y0 = p["y"]
            _part(ax.annotate(_fmt(p["x"], lang), (p["x"], y0), xytext=(0, -9 if valley else 9), textcoords="offset points",
                              rotation=90, ha="center", va="top" if valley else "bottom", fontsize=6.5, color=INK), "banden")
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo - (0.12 * yr if valley else 0), hi + (0 if valley else 0.12 * yr))
    if xlim:
        ax.set_xlim(max(xlim), min(xlim))
    else:
        xs = np.concatenate([np.asarray(s["x"]) for s in series])
        ax.set_xlim(float(xs.max()), float(xs.min()))
    _style(ax, lang, yunit)
    if stacked:
        ax.set_yticks([])
    layered = _spectrum_layers(ax, series, offs, peaks, labelled, yunit, lang, show, extra or {})
    if len(series) > 1 or layered:
        ax.legend(fontsize=7.5, frameon=False, loc="best")
    fig.tight_layout()
    return fig


def _pm(v, u, nd, lang):
    """Value with its standard uncertainty, as in the table of the fit."""
    ok = u is not None and np.isfinite(u) and u > 0
    return _fmt(v, lang, nd) + (" ± " + _fmt(u, lang, nd) if ok else "")


def fit_rows(res: dict, lang="de") -> dict:
    """Key figures of a band fit that can stand in the legend: {part: [texts]}, only what this fit has."""
    de = lang == "de"
    out = {}
    if res.get("r2") is not None:
        out["k.r2"] = [f"R² = {_fmt(res['r2'], lang, 5)}"]
    if res.get("rmse") is not None:
        out["k.rmse"] = [("Standardabweichung des Rests" if de else "Standard deviation of the residual") + f" = {_fmt(res['rmse'], lang, 4)}"]
    bands = sorted(res.get("bands") or [], key=lambda b: -b["center"])
    if bands:
        out["k.banden"] = [f"{j}: {_pm(b['center'], b.get('u_center'), 1, lang)} cm⁻¹, FWHM {_pm(b['fwhm'], b.get('u_fwhm'), 1, lang)}, "
                           f"{'Fläche' if de else 'area'} {_pm(b['area'], b.get('u_area'), 2, lang)}" for j, b in enumerate(bands, 1)]
    return out


def _fit_layers(ax, res, lang, show, options):
    """The layers of a band fit that are off until chosen: baseline, band centres with a label, key figures."""
    if show is None:
        return
    de = lang == "de"
    x, fit = np.asarray(res["x"], float), np.asarray(res["fit"], float)
    if _on(show, "basis") and res.get("baseline") == "linear" and res.get("baseline_curve") is not None:
        labstyle.layer(ax.plot(x, res["baseline_curve"], color=MUTED, lw=0.9, ls=":", label="Basislinie" if de else "Baseline"), "basis")
    bands = res.get("bands") or []
    if _on(show, "zentren"):
        for i, b in enumerate(bands):
            labstyle.layer(ax.axvline(b["center"], color=COLORS[i % len(COLORS)], lw=0.7, ls=":"), "zentren")
    if _on(show, "zentren") and _on(show, "zentren.text") and bands:
        which = (options or {}).get("wert", "nr")
        order = np.argsort(x)
        nr = {id(b): j for j, b in enumerate(sorted(bands, key=lambda b: -b["center"]), 1)}
        for i, b in enumerate(bands):
            text = {"nr": str(nr[id(b)]), "lage": _fmt(b["center"], lang, 1), "fwhm": "FWHM " + _fmt(b["fwhm"], lang, 1),
                    "flaeche": ("Fläche " if de else "Area ") + _fmt(b["area"], lang, 2)}.get(which, str(nr[id(b)]))
            at = float(np.interp(b["center"], x[order], fit[order]))
            labstyle.layer(ax.annotate(text, (b["center"], at), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=7,
                                       color=COLORS[i % len(COLORS)]), "zentren.text")
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + 0.08 * (hi - lo))
    _rows(ax, fit_rows(res, lang), show)


def fig_fit(res: dict, lang="de", name="", show=None, options=None):
    """Band fit: data and sum of the bands above, the single bands with the baseline, the residual below."""
    x, y, fit = res["x"], res["y"], res["fit"]
    fig, (ax, ar) = plt.subplots(2, 1, figsize=(6.6, 4.2), sharex=True, gridspec_kw={"height_ratios": [3, 1], "hspace": 0.08})
    _part(ax.plot(x, y, color=INK, lw=1.0, label="Messung" if lang == "de" else "Data"), "daten")
    _part(ax.plot(x, fit, color="#c2410c", lw=1.2, ls="--", label="Anpassung" if lang == "de" else "Fit"), "summe")
    for i, cv in enumerate(res["components"]):
        _part(ax.plot(x, cv, color=COLORS[i % len(COLORS)], lw=0.9), "banden")
    ar.plot(x, y - fit, color=MUTED, lw=0.8)
    ar.axhline(0, color=GRIDC, lw=0.6)
    ax.set_xlim(float(x.max()), float(x.min()))
    _style(ax, lang, ylab=ylabel(res.get("basis", "A"), lang))
    ax.set_xlabel("")
    ar.set_ylabel("Rest" if lang == "de" else "Residual", color=INK, fontsize=8)
    ar.set_xlabel("Wellenzahl [cm⁻¹]" if lang == "de" else "Wavenumber [cm⁻¹]", color=INK)
    ar.grid(True, color=GRIDC, lw=0.6)
    ar.tick_params(colors=MUTED, labelsize=8)
    labstyle.comma_ticks(ar, lang)
    for s in ("top", "right"):
        ar.spines[s].set_visible(False)
    _fit_layers(ax, res, lang, show, options)
    ax.legend(fontsize=7.5, frameon=False, loc="best")
    return fig


def ref_tag(h: dict, lang: str = "de") -> str:
    """Kurze Herkunft einer Referenz für Beschriftungen: „Open Specy/RRUFF“, „Modell“, Name der eigenen Bibliothek."""
    lib = h.get("lib") or ""
    if str(lib).startswith("openspecy"):
        src = (h.get("source") or "").split(":", 1)[0].strip()
        return "Open Specy" + (f"/{src}" if src else "")
    if lib == "modell":
        return "Modell" if lang == "de" else "model"
    return h.get("lib_name") or lib


def more_hits(hits, lang="de") -> list:
    """Hits of the table (the first ten) that have no curve in the search figure, as legend rows."""
    drawn = {id(h) for h in [h for h in hits if h.get("y") is not None][:3]}
    return [f"{h.get('rank', i + 1)}. {h['name']} (HQI {_fmt(h['hqi'], lang, 1)}) · {ref_tag(h, lang)}"
            for i, h in enumerate(hits[:10]) if id(h) not in drawn]


def _ref_layers(ax, lang, show, extra):
    """Layers over a search or mixture plot: the bands of the sample, the noisy ranges, key figures. True: needs a legend."""
    if show is None or not extra:
        return False
    de = lang == "de"
    before = len(ax.get_legend_handles_labels()[1])
    if _on(show, "probe.banden"):
        _vlines(ax, extra.get("bands"), "probe.banden", "Banden der Probe" if de else "Bands of the sample", color=MUTED, lw=0.5, ls=":")
    if _on(show, "qa.rauschen"):
        _spans(ax, extra.get("noisy"), "qa.rauschen", "Verrauschter Bereich" if de else "Noisy range", facecolor="none",
               edgecolor=MUTED, hatch="////", lw=0, alpha=0.4)
    _rows(ax, extra.get("rows"), show)
    return len(ax.get_legend_handles_labels()[1]) > before


def fig_search(x, q, hits, lang="de", qname="", show=None, options=None, extra=None):
    """Suchspektrum oben, darunter die besten Treffer (je auf gleiche Höhe skaliert)."""
    hits = [h for h in hits if h.get("y") is not None][:3]
    n = 1 + len(hits)
    fig, ax = plt.subplots(figsize=(6.6, 1.3 + 0.95 * n))
    v = np.isfinite(q)
    ax.plot(x[v], q[v], color=INK, lw=1.0)
    ax.text(0.01, 0.98, qname or ("Probe" if lang == "de" else "Sample"), transform=ax.transAxes, fontsize=8, va="top", color=INK)
    off = 0.0
    for i, h in enumerate(hits):
        off -= 1.15
        y = np.asarray(h["y"], float)
        m = np.isfinite(y)
        _part(ax.plot(x[m], y[m] + off, color=COLORS[(i + 1) % len(COLORS)], lw=1.0), f"treffer{i + 1}")
        _part(ax.text(float(x[v].max()), off + 0.92, f"{i + 1}. {h['name']} (HQI {_fmt(h['hqi'], lang, 1)}) · {ref_tag(h, lang)}",
                      fontsize=7.5, color=COLORS[(i + 1) % len(COLORS)], ha="left", va="top"), f"treffer{i + 1}")
    ax.set_xlim(float(x[v].max()), float(x[v].min()))
    _style(ax, lang, ylab="Absorbanz, normiert" if lang == "de" else "Absorbance, normalised")
    ax.set_yticks([])
    if _ref_layers(ax, lang, show, extra):               # below the axes: the names of the hits fill the plot
        ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    fig.tight_layout()
    return fig


def fig_shares(components, lang="de", show=None, options=None):
    """Companion of the mixture figure: the area share of each component as bars."""
    de = lang == "de"
    show = {"balken"} if show is None else set(show)
    fig, ax = plt.subplots(figsize=(4.6, 3.4))
    pos = list(range(len(components)))
    vals = [100 * float(c["frac"]) for c in components]
    if "balken" in show:
        labstyle.layer(ax.bar(pos, vals, width=0.65, color=[COLORS[(i + 2) % len(COLORS)] for i in pos], alpha=0.8), "balken")
    if "werte" in show:
        for i, v in zip(pos, vals):
            labstyle.layer(ax.annotate(f"{_fmt(v, lang)} %", (i, v), xytext=(0, 3), textcoords="offset points", ha="center",
                                       fontsize=7.5, color=INK), "werte")
    ax.set_ylabel("Flächenanteil [%]" if de else "Area share [%]", color=INK)
    ax.set_ylim(0, max(vals + [1.0]) * 1.15)
    ax.grid(True, axis="y", color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)
    labstyle.comma_ticks(ax, lang)
    ax.set_xticks(pos)                                   # after comma_ticks, which would turn the names into numbers
    ax.set_xticklabels([_txt(c["name"]) for c in components], rotation=25, ha="right", fontsize=7.5)
    fig.tight_layout()
    return fig


def fig_band_values(bands, lang="de", show=None, options=None):
    """Companion of the spectrum: area or height of each band region as bars (values of the table of band areas)."""
    de = lang == "de"
    show = {"balken"} if show is None else set(show)
    key = (options or {}).get("wert", "area")
    key = key if key in ("area", "height") else "area"
    pts = [r for r in bands if r.get(key) is not None and np.isfinite(r[key])]
    fig, ax = plt.subplots(figsize=(4.6, 3.4))
    pos = list(range(len(pts)))
    vals = [float(r[key]) for r in pts]
    if "balken" in show:
        labstyle.layer(ax.bar(pos, vals, width=0.65, color=COLORS[0], alpha=0.8), "balken")
    if "werte" in show:
        for i, v in zip(pos, vals):
            labstyle.layer(ax.annotate(_fmt(v, lang, 3), (i, v), xytext=(0, 3), textcoords="offset points", ha="center",
                                       fontsize=7.5, color=INK), "werte")
    word = {"area": "Bandenfläche" if de else "Band area", "height": "Höhe" if de else "Height"}[key]
    basis = pts[0].get("basis") if pts else None
    ax.set_ylabel(f"{word} ({ylabel(basis, lang)})" if basis else word, color=INK)
    if vals:
        lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
        ax.set_ylim(lo * 1.15, (hi * 1.15) or 1.0)
    ax.grid(True, axis="y", color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)
    labstyle.comma_ticks(ax, lang)
    ax.set_xticks(pos)                                   # after comma_ticks, which would turn the names into numbers
    ax.set_xticklabels([_txt(r["name"]) for r in pts], rotation=25, ha="right", fontsize=7.5)
    fig.tight_layout()
    return fig


def fig_mixture(x, q, combo, lang="de", qname="", show=None, options=None, extra=None):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 4.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    v = np.isfinite(q)
    a1.plot(x[v], q[v], color=INK, lw=1.1, label=qname or ("Probe" if lang == "de" else "Sample"))
    fit = np.asarray(combo["fit"], float)
    a1.plot(x[v], fit[v], color=COLORS[1], lw=1.0, ls="--",
            label=("Anpassung" if lang == "de" else "Fit") + f" (HQI {_fmt(combo['hqi'], lang, 1)})")
    for i, c in enumerate(combo["components"]):
        y = np.asarray(c["y"], float)
        m = np.isfinite(y)
        _part(a1.fill_between(x[m], 0, y[m], color=COLORS[(i + 2) % len(COLORS)], alpha=0.18, lw=0), f"komponente{i + 1}")
        _part(a1.plot(x[m], y[m], color=COLORS[(i + 2) % len(COLORS)], lw=0.8,
                      label=f"{c['name']} ({_fmt(100 * c['frac'], lang)} % {'Fläche' if lang == 'de' else 'area'}) · {ref_tag(c, lang)}"),
              f"komponente{i + 1}")
    _ref_layers(a1, lang, show, extra)
    a1.legend(fontsize=7, frameon=False, loc="upper left")
    _style(a1, lang, ylab="Absorbanz, normiert" if lang == "de" else "Absorbance, normalised")
    a1.set_xlabel("")
    r = np.asarray(combo["residual"], float)
    m = np.isfinite(r)
    a2.plot(x[m], r[m], color=MUTED, lw=0.8)
    a2.axhline(0, color=GRIDC, lw=0.8)
    _style(a2, lang, ylab="Rest" if lang == "de" else "Residual")
    a2.set_xlim(float(x[v].max()), float(x[v].min()))
    fig.tight_layout()
    return fig
