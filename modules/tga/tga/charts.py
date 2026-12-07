"""Abbildungen (matplotlib) für Export und Bericht.

Jede Abbildung des Berichts nimmt ``show`` (eingeschaltete Teile) und ``options`` (labcompose, docs/MODULES.md „Composed
figures“). Ohne Wahl zeichnet sie genau das Bisherige: was es schon gab, behält Reihenfolge und Stilschlüssel und wird
beim Ausschalten nur unsichtbar (``_old``); neue Ebenen entstehen nur, solange sie eingeschaltet sind (``labstyle.layer``).
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.figure import SubFigure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

import labstyle  # noqa: E402

COLORS = ["#b45309", "#007b83", "#4338ca", "#15803d", "#a21caf", "#c2410c", "#0369a1", "#be123c"]
INK, MUTED, GRIDC = "#1f1d24", "#625d6b", "#e4e1ea"
TG_DEFAULT = ("dtg", "stufen", "rueckstand")
KIN_METHODS = ("friedman", "ofw", "kas", "vyazovkin")
LEVEL_SUB = {"1": "₁", "2": "₂", "5": "₅", "10": "₁₀", "50": "₅₀"}


def _part(arts, pid):
    """Mark artists as one part of the figure (labstyle: what the report can switch off with its caption and sources)."""
    return labstyle.mark(arts, pid)


def _flat(arts) -> list:
    """Die einzelnen Artists einer Liste, eines Tupels oder Containers."""
    todo, out = [arts], []
    while todo:
        a = todo.pop()
        if isinstance(a, (list, tuple)):
            todo.extend(a)
        elif a is not None:
            out.append(a)
    return out


def _old(arts, pid, on=True):
    """Ein schon immer gezeichnetes Element: bleibt beim Ausschalten als leeres, unsichtbares Element in den Achsen, damit
    die Nummerierung der übrigen und damit gespeicherte Gestaltungen gelten."""
    labstyle.mark(arts, pid)
    if not on:
        for a in _flat(arts):
            a.set_visible(False)
            if isinstance(a, Line2D):
                a.set_data([], [])
    return arts


def _absent(ax, pid) -> None:
    """Ein eingeschalteter Teil, den diese Achse nicht zeigen kann: ohne sichtbares Element, so verlässt er auch Bildunterschrift
    und Quellen."""
    labstyle.layer(ax.plot([], [], color=MUTED, visible=False), pid)


def _row(ax, text, pid) -> None:
    """Kennzahl als Zeile der Legende."""
    ln, = ax.plot([], [], " ", label=text)
    ln._labrow = True
    labstyle.layer(ln, pid)


def _seen(h) -> bool:
    if hasattr(h, "get_visible"):
        return bool(h.get_visible())
    return any(c.get_visible() for c in _flat(h))


def _fit_panel(fig) -> None:
    """Feld einer Kombination: lange Beschriftungen im Diagramm bleiben im Feld und drücken die Achsen nicht zusammen."""
    if not isinstance(fig, SubFigure):
        return
    renderer = fig._get_renderer()
    room = 0.8 * fig.bbox.width
    for ax in fig.axes:
        for t in ax.texts:
            t.set_in_layout(False)
            w = t.get_window_extent(renderer).width
            if w > room:
                t.set_fontsize(max(5.0, t.get_fontsize() * room / w))
        lg = ax.get_legend()
        if lg is not None and lg._bbox_to_anchor is None:    # eine Legende unter dem Diagramm behält ihren Platz
            lg.set_in_layout(False)
            w = lg.get_window_extent(renderer).width
            if w > room:
                for t in lg.get_texts():
                    t.set_fontsize(max(5.0, t.get_fontsize() * room / w))


def _legend(ax, handles, labels, **kw) -> None:
    """Legende aus dem, was sichtbar ist; Kennzahlen stehen am Schluss."""
    pairs = [(h, s) for h, s in zip(handles, labels) if _seen(h)]
    pairs = [p for p in pairs if not getattr(p[0], "_labrow", False)] + [p for p in pairs if getattr(p[0], "_labrow", False)]
    if pairs:
        ax.legend([p[0] for p in pairs], [p[1] for p in pairs], **kw)


def _fmt(v, lang, nd=0):
    s = f"{v:.{nd}f}"
    return s.replace(".", ",") if lang == "de" else s


def _style(ax, xlab=None, ylab=None, lang="de"):
    if xlab:
        ax.set_xlabel(xlab, color=INK)
    if ylab:
        ax.set_ylabel(ylab, color=INK)
    ax.grid(True, color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top",):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8.5)
    labstyle.comma_ticks(ax, lang)                       # decimal comma in German, point in English, true minus


def xlabel(x, lang):
    return ("Temperatur [°C]" if lang == "de" else "Temperature [°C]") if x == "T" else ("Zeit [min]" if lang == "de" else "Time [min]")


def ref_tag(h: dict, lang: str = "de") -> str:
    """Kurze Herkunft einer Referenz für Legenden: „Modell, Schindler u. a. 2017“ bzw. „<Bibliothek>, Quelle“."""
    try:
        import labcite
        src = labcite.short(h.get("source") or {}, lang) if labcite.is_record(h.get("source")) else ""
    except ImportError:  # pragma: no cover
        src = ""
    if h.get("lib") == "modell" or h.get("modelled") and h.get("lib") == "modell":
        base = "Modell" if lang == "de" else "model"
    else:
        base = h.get("lib_name") or h.get("lib") or ""
    return base + (f", {src}" if src else "")


# ----------------------------------------------------------------------------- Lagen auf der gewählten Achse
def _mg_factor(r):
    """mg je % dieses Laufs (None ohne Massenbezug)."""
    mg = r.mg()
    if mg is None:
        return None
    p = r.pct()
    ok = np.isfinite(mg) & np.isfinite(p) & (np.abs(p) > 1e-9)
    return float(np.median(mg[ok] / p[ok])) if ok.any() else None


def _step_x(r, s, key, xk):
    """Extrapolierter Onset/Endset einer Stufe auf der gewählten Achse. Über der Zeit: der Zeitpunkt, zu dem die Stufe die
    Temperatur des Kennwerts erreicht; eine isotherme Stufe hat über der Temperatur keine Lage."""
    if s.get("x") == xk:
        return s.get(f"{xk}_{key}")
    v = s.get(f"T_{key}") if s.get("x") == "T" else None
    if v is None or xk != "t":
        return None
    a_, b_ = int(s["a"]), int(s["b"])
    pad = (b_ - a_) // 2 + 2
    i0, i1 = max(0, a_ - pad), min(len(r.T), b_ + pad)
    T = np.maximum.accumulate(np.nan_to_num(r.T[i0:i1], nan=-np.inf))
    if not T[0] <= v <= T[-1]:
        return None
    return float(np.interp(v, T, r.time()[i0:i1]))


def _x_text(v, xk, lang, nd=1):
    return f"{_fmt(v, lang, nd)} " + ("°C" if xk == "T" else "min")


def _signed(v, lang, nd):
    """Massenänderung mit Vorzeichen: Verlust −, Zunahme +."""
    return ("−" if v >= 0 else "+") + _fmt(abs(v), lang, nd)


def tg_stats(a, lang="de") -> dict:
    """Kennzahlen, die als Zeilen in die Legende der TG-Abbildung können: {Teil: [Zeilen]}; was fehlt, kommt nicht vor."""
    de = lang == "de"
    o = a.orig
    meta = o.meta or {}
    out = {}
    if o.m0:
        out["k.einwaage"] = [("Einwaage " if de else "Sample mass ") + f"{_fmt(o.m0, lang, 3)} mg"
                             + ((" (aus dem ersten Messwert)" if de else " (from the first reading)") if meta.get("m0_from") else "")]
    if meta.get("rate"):
        out["k.heizrate"] = [("Heizrate " if de else "Heating rate ") + f"{_fmt(float(meta['rate']), lang, 1)} K/min"]
    if meta.get("gas"):
        out["k.atmosphaere"] = [("Atmosphäre " if de else "Atmosphere ") + " → ".join(str(g) for g in (meta.get("gases") or [meta["gas"]]))]
    if a.steps:
        rows = []
        for s in a.steps:
            row = ("Stufe " if de else "Step ") + f"{s['no']}: {_signed(s['loss'], lang, 2)} %"
            if s.get("loss_mg") is not None:
                row += f" ({_signed(s['loss_mg'], lang, 3)} mg)"
            rows.append(row)
        out["k.stufen"] = rows
    res = a.st.get("residue") or {}
    if res.get("end_mg") is not None:
        out["k.rueckstand"] = [("Rückstand " if de else "Residue ") + f"{_fmt(res['end_mg'], lang, 3)} mg"]
    iso = a.st.get("iso") or []
    if iso and a.run.has_T:
        out["k.iso"] = [("Isotherm " if de else "Isothermal ") + f"{_fmt(x['T'], lang, 0)} °C, {_fmt(x['duration'], lang, 1)} min: "
                        f"{_signed(x['loss'], lang, 2)} %" for x in iso]
    return out


def iso_segments(a) -> list:
    return [s for s in a.st.get("segments") or [] if s.get("kind") == "iso"] if a.run.has_T else []


def gas_changes(a) -> list:
    """Grenzen zwischen Abschnitten mit verschiedenem Gas: [(Abschnitt danach, Gas davor, Gas danach)]."""
    segs = a.st.get("segments") or []
    return [(y, x.get("gas"), y.get("gas")) for x, y in zip(segs, segs[1:]) if x.get("gas") and y.get("gas") and x["gas"] != y["gas"]]


def _tg_layers(a, ax, ax2, on, xs, m, dtg, xk, f, is_mg, lang):
    """Die wählbaren Ebenen der TG-Abbildung; es entsteht nur, was eingeschaltet ist."""
    r = a.run
    t = r.time()
    de = lang == "de"
    top = ax.get_ylim()[1]

    def line_at(pid, key, ls):
        n = 0
        for s in a.steps:
            v = _step_x(r, s, key, xk)
            if v is not None:
                labstyle.layer(ax.axvline(v, color=MUTED, lw=0.6, ls=ls), pid)
                n += 1
        if not n:
            _absent(ax, pid)

    if "stufen.endset" in on:
        line_at("stufen.endset", "endset", ":")
    if "stufen.werte" in on:
        n = 0
        for s in a.steps:
            for key in ("onset", "endset"):
                v = _step_x(r, s, key, xk)
                if v is not None:
                    labstyle.layer(ax.annotate(_x_text(v, xk, lang), (v, top), xytext=(2, -3), textcoords="offset points", rotation=90,
                                               ha="left", va="top", fontsize=6.5, color=MUTED), "stufen.werte")
                    n += 1
        if not n:
            _absent(ax, "stufen.werte")
    if "stufen.spitze" in on:
        px, py = [], []
        for s in a.steps:
            i = int(np.argmin(np.abs(t - s["t_peak"])))
            if np.isfinite(dtg[i]):
                px.append(float(xs[i]))
                py.append(float(dtg[i]))
        if px:
            labstyle.layer(ax2.plot(px, py, "v", ms=4, color=COLORS[1], zorder=5, label="DTG-Spitzen" if de else "DTG peaks"), "stufen.spitze")
            for u, w in zip(px, py):
                labstyle.layer(ax2.annotate(_x_text(u, xk, lang), (u, w), xytext=(0, 5), textcoords="offset points", ha="center",
                                            fontsize=6.5, color=COLORS[1]), "stufen.spitze")
        else:
            _absent(ax, "stufen.spitze")
    if "stufen.mitte" in on:
        pts = [(s.get("T_mid") if xk == "T" else s.get("t_mid"), (s["m_start"] + s["m_end"]) / 2 * f) for s in a.steps]
        pts = [p for p in pts if p[0] is not None]
        if pts:
            labstyle.layer(ax.plot([p[0] for p in pts], [p[1] for p in pts], "o", ms=3.5, mfc="white", color=COLORS[0], zorder=5,
                                   label="Mittelpunkt der Stufe" if de else "Step midpoint"), "stufen.mitte")
        else:
            _absent(ax, "stufen.mitte")
    if "stufen.tangenten" in on:
        n = 0
        for s in a.steps:
            if s.get("x") != xk or not s.get("tangent"):
                continue
            x0, x1 = s[f"{xk}_start"], s[f"{xk}_end"]
            w = (x1 - x0) or 1.0
            lo, hi = x0 - 0.3 * w, x1 + 0.3 * w
            for key, c, ls in (("tangent", COLORS[2], "-"), ("base_pre", MUTED, "--"), ("base_post", MUTED, "--")):
                sl, q = s[key]
                lab = ("_" if n else "") + {"tangent": "Wendetangente" if de else "Inflection tangent",
                                             "base_pre": "Basislinien" if de else "Baselines", "base_post": "_"}[key]
                labstyle.layer(ax.plot([lo, hi], [(sl * lo + q) * f, (sl * hi + q) * f], color=c, lw=0.7, ls=ls, label=lab), "stufen.tangenten")
            n += 1
        if not n:
            _absent(ax, "stufen.tangenten")
    if "stufen.mg" in on:
        n = 0
        if not is_mg:
            for s in a.steps:
                v = s.get("loss_mg")
                xm = (s[f"{xk}_start"] + s[f"{xk}_end"]) / 2 if s.get(f"{xk}_start") is not None else None
                if v is None or xm is None:
                    continue
                labstyle.layer(ax.annotate(f"{_signed(v, lang, 3)} mg", (xm, (s["m_start"] + s["m_end"]) / 2), xytext=(6, -9),
                                           textcoords="offset points", fontsize=7, color=MUTED, va="center"), "stufen.mg")
                n += 1
        if not n:
            _absent(ax, "stufen.mg")
    for L, v in (a.st.get("loss_T") or {}).items():
        pid = f"t{L}"
        if pid not in on:
            continue
        pos = (v or {}).get("T") if xk == "T" else (v or {}).get("t")
        if pos is None or (v or {}).get("t") is None:
            _absent(ax, pid)
            continue
        y = float(np.interp(v["t"], t, m))
        labstyle.layer(ax.plot([pos], [y], "D", ms=3.5, color=INK, zorder=6), pid)
        sym = ("T" if xk == "T" else "t") + LEVEL_SUB.get(str(L), str(L))
        labstyle.layer(ax.annotate(f"{sym} = {_x_text(pos, xk, lang)}", (pos, y), xytext=(5, 4), textcoords="offset points",
                                   fontsize=7, color=INK), pid)
    if "rueckstand.bei" in on:
        at = (a.st.get("residue") or {}).get("at") or {}
        k = np.nonzero(r.T >= at["T"])[0] if at.get("T") is not None and r.has_T else []
        if len(k):
            i = int(k[0])
            val = (f"{_fmt(at['mg'], lang, 3)} mg" if is_mg and at.get("mg") is not None else f"{_fmt(at['m'], lang, 2)} %")
            labstyle.layer(ax.plot([xs[i]], [m[i]], "s", ms=4, color=COLORS[3], zorder=6), "rueckstand.bei")
            labstyle.layer(ax.annotate(f"{_fmt(at['T'], lang, 0)} °C: {val}", (xs[i], m[i]), xytext=(5, 5), textcoords="offset points",
                                       fontsize=7, color=COLORS[3]), "rueckstand.bei")
        else:
            _absent(ax, "rueckstand.bei")
    if "abschnitte.iso" in on:
        segs = iso_segments(a)
        for n, s in enumerate(segs):
            lab = ("Isotherm" if de else "Isothermal") if n == 0 else "_"
            if xk == "t":
                labstyle.layer(ax.axvspan(s["t0"], s["t1"], color=COLORS[6], alpha=0.10, lw=0, label=lab), "abschnitte.iso")
            else:
                labstyle.layer(ax.axvline(s["T0"], color=COLORS[6], lw=0.8, ls="-.", label=lab), "abschnitte.iso")
        if not segs:
            _absent(ax, "abschnitte.iso")
    if "abschnitte.gas" in on:
        ch = gas_changes(a)
        n = 0
        for s, g0, g1 in ch:
            v = s["t0"] if xk == "t" else s.get("T0")
            if v is not None:
                labstyle.layer(ax.axvline(v, color=COLORS[7], lw=0.9, ls="-", label=f"{g0} → {g1}"), "abschnitte.gas")
                n += 1
        if not n:
            _absent(ax, "abschnitte.gas")
    for pid, rows in tg_stats(a, lang).items():
        if pid in on:
            for text in rows:
                _row(ax, text, pid)


def fig_tg_dtg(a, lang="de", x="T", show_steps=True, show=None, options=None):
    """TG mit DTG. options: x = "T" | "t", y = "pct" | "mg". show: siehe labcompose."""
    opt = options or {}
    x = opt.get("x", x)
    r = a.run
    xs = r.T if x == "T" and r.has_T else r.time()
    xk = "T" if x == "T" and r.has_T else "t"
    f_mg = _mg_factor(r) if opt.get("y") == "mg" else None
    m = r.mg() if f_mg else r.pct()
    f = f_mg or 1.0
    d = a.st.get("dtg") or {}
    dtg = -(d.get("dT") if xk == "T" else d.get("dt"))
    all_ovs = [o for o in (a.state.get("overlays") or []) if o.get("tg") is not None]
    base = set(TG_DEFAULT) | {f"referenz{i}" for i in range(1, len(all_ovs) + 1)}
    on = set(base) if show is None else set(show)
    fig, ax = plt.subplots(figsize=(6.6, 3.8))
    ax.plot(xs, m, color=COLORS[0], lw=1.2, label="TG")
    _style(ax, xlabel(xk, lang), ("Masse" if lang == "de" else "Mass") + (" [mg]" if f_mg else " [%]"), lang)
    ax2 = ax.twinx()
    ok = np.isfinite(dtg)
    _old(ax2.plot(xs[ok], dtg[ok], color=COLORS[1], lw=0.9, label="DTG"), "dtg", "dtg" in on)
    ax2.set_ylabel(("DTG, −dm/dT [%/°C]" if xk == "T" else "DTG, −dm/dt [%/min]") if lang == "de" else
                   ("DTG, −dm/dT [%/°C]" if xk == "T" else "DTG, −dm/dt [%/min]"), color=COLORS[1])
    ax2.tick_params(colors=MUTED, labelsize=8.5)
    labstyle.comma_ticks(ax2, lang, x=False)
    ax2.spines["top"].set_visible(False)
    if show_steps:
        for s in a.steps:
            onset = _step_x(r, s, "onset", xk)
            if onset is not None:
                _old(ax.axvline(onset, color=MUTED, lw=0.6, ls="--"), "stufen", "stufen" in on)
            xm = (s[f"{'T' if xk == 'T' else 't'}_start"] + s[f"{'T' if xk == 'T' else 't'}_end"]) / 2 if s.get("T_start") is not None or xk == "t" else None
            if xm is not None:
                txt = f"{_signed(s['loss'], lang, 1)} %"
                if f_mg and s.get("loss_mg") is not None:
                    txt = f"{_signed(s['loss_mg'], lang, 3)} mg"
                _old(ax.annotate(txt, (xm, (s["m_start"] + s["m_end"]) / 2 * f), xytext=(6, 0),
                                 textcoords="offset points", fontsize=7.5, color=INK, va="center"), "stufen", "stufen" in on)
        res = a.st.get("residue") or {}
        if res.get("end") is not None:
            word = "Rückstand " if lang == "de" else "Residue "
            txt, yr = word + f"{_fmt(res['end'], lang, 1)} %", res["end"]
            if f_mg and res.get("end_mg") is not None:
                txt, yr = word + f"{_fmt(res['end_mg'], lang, 3)} mg", res["end_mg"]
            _old(ax.annotate(txt, (xs[-1], yr), xytext=(-4, 8), textcoords="offset points", ha="right", fontsize=7.5, color=INK),
                 "rueckstand", "rueckstand" in on)
    # eingeblendete Referenzen (eigene oder aus Bibliotheken), nur über der Temperatur und in %
    ovs = all_ovs if xk == "T" and not f_mg else []
    if ovs:
        from .library import GRID
        for i, o in enumerate(ovs):
            c = COLORS[(i + 2) % len(COLORS)]
            pid = f"referenz{i + 1}"
            tg = np.asarray(o["tg"], float)
            ok_ = np.isfinite(tg)
            _old(ax.plot(GRID[ok_], tg[ok_], color=c, lw=1.0, ls="--", label=f"{o.get('name', '')} ({ref_tag(o, lang)})"), pid, pid in on)
            if o.get("dtg") is not None:
                dd = np.asarray(o["dtg"], float)
                ok_ = np.isfinite(dd)
                _old(ax2.plot(GRID[ok_], dd[ok_], color=c, lw=0.8, ls=":"), pid, pid in on)
        ax.set_xlim(float(np.nanmin(xs)), float(np.nanmax(xs)))
    else:
        for i in range(1, len(all_ovs) + 1):
            if f"referenz{i}" in on:
                _absent(ax, f"referenz{i}")
    lo, hi = ax.get_ylim()
    ax.set_ylim(min(lo, -2 * f), max(hi, 102 * f))
    if on - base:                                        # neue Ebenen verschieben die Achsen nicht
        ax.set_xlim(ax.get_xlim())
        ax2.set_ylim(ax2.get_ylim())
        _tg_layers(a, ax, ax2, on, xs, m, dtg, xk, f, bool(f_mg), lang)
    if not any(ln.get_visible() for ln in ax2.get_lines()):
        ax2.set_visible(False)                           # keine DTG gewählt: keine leere zweite Achse
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    _legend(ax, h1 + h2, l1 + l2, fontsize=7.5, frameon=False, loc="lower left")
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def fig_dtg(a, lang="de", show=None, options=None):
    """DTG allein: zweite Tafel unter oder neben der TG-Kurve."""
    opt = options or {}
    r = a.run
    xk = "T" if opt.get("x", "T") == "T" and r.has_T else "t"
    xs = r.T if xk == "T" else r.time()
    d = a.st.get("dtg") or {}
    dtg = -(d.get("dT") if xk == "T" else d.get("dt"))
    on = {"spitzen"} if show is None else set(show)
    fig, ax = plt.subplots(figsize=(6.6, 3.2))
    ok = np.isfinite(dtg)
    ax.plot(xs[ok], dtg[ok], color=COLORS[1], lw=1.0)
    _style(ax, xlabel(xk, lang), "DTG, −dm/dT [%/°C]" if xk == "T" else "DTG, −dm/dt [%/min]", lang)
    if "spitzen" in on:
        t = r.time()
        px, py = [], []
        for s in a.steps:
            i = int(np.argmin(np.abs(t - s["t_peak"])))
            if np.isfinite(dtg[i]):
                px.append(float(xs[i]))
                py.append(float(dtg[i]))
        if px:
            ax.set_ylim(ax.get_ylim())
            labstyle.layer(ax.plot(px, py, "v", ms=4, color=INK, zorder=5), "spitzen")
            for u, w in zip(px, py):
                labstyle.layer(ax.annotate(_x_text(u, xk, lang), (u, w), xytext=(0, 5), textcoords="offset points", ha="center",
                                           fontsize=7, color=INK), "spitzen")
        else:
            _absent(ax, "spitzen")
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def fig_overlay(series, lang="de", x="T", show=None, options=None):
    """series: [{"name", "x", "m", "dtg"}]; oben TG, unten DTG. Für die wählbaren Ebenen zusätzlich "t", "dtg_t", "t5",
    "res", "peaks" (Zeiten der DTG-Spitzen). options: x = "T" | "t"."""
    want = (options or {}).get("x")
    alt = want == "t" and all(s.get("t") is not None and s.get("dtg_t") is not None for s in series)
    xk = "t" if alt else (x if want is None else "T")

    def cols(s):
        return (np.asarray(s["t"], float), np.asarray(s["dtg_t"], float)) if alt else (np.asarray(s["x"]), np.asarray(s["dtg"], float))
    ids = [s.get("part") for s in series]
    on = {p for p in ids if p} if show is None else set(show)
    shown = [not s.get("part") or s["part"] in on for s in series]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 5.0), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    for i, s in enumerate(series):
        c = COLORS[i % len(COLORS)]
        X, d = cols(s)
        _old(a1.plot(X, s["m"], color=c, lw=1.1, label=s["name"]), s.get("part"), shown[i])
        ok = np.isfinite(d)
        _old(a2.plot(X[ok], d[ok], color=c, lw=0.9), s.get("part"), shown[i])
    _style(a1, None, "Masse [%]" if lang == "de" else "Mass [%]", lang)
    _style(a2, xlabel(xk, lang), "DTG [%/°C]" if xk == "T" else "DTG [%/min]", lang)
    if on & {"t5", "spitzen", "rueckstand"}:
        a1.set_xlim(a1.get_xlim())
        a1.set_ylim(a1.get_ylim())
        a2.set_ylim(a2.get_ylim())
    for i, s in enumerate(series):
        if not shown[i] or s.get("t") is None:
            continue
        c = COLORS[i % len(COLORS)]
        X, d = cols(s)
        t, M = np.asarray(s["t"], float), np.asarray(s["m"], float)
        v = s.get("t5") or {}
        if "t5" in on and v.get("t") is not None and (alt or v.get("T") is not None):
            pos = float(v["t"]) if alt else float(v["T"])
            y = float(np.interp(v["t"], t, M))
            labstyle.layer(a1.plot([pos], [y], "D", ms=3.5, color=c, zorder=5), "t5")
            if "t5.wert" in on:
                labstyle.layer(a1.annotate(_x_text(pos, xk, lang), (pos, y), xytext=(4, 4), textcoords="offset points", fontsize=6.8, color=c), "t5.wert")
        if "spitzen" in on:
            for tp in s.get("peaks") or []:
                k = int(np.argmin(np.abs(t - tp)))
                if not np.isfinite(d[k]):
                    continue
                labstyle.layer(a2.plot([X[k]], [d[k]], "v", ms=3.5, color=c, zorder=5), "spitzen")
                if "spitzen.wert" in on:
                    labstyle.layer(a2.annotate(_x_text(float(X[k]), xk, lang), (float(X[k]), float(d[k])), xytext=(0, 4), textcoords="offset points",
                                               ha="center", fontsize=6.8, color=c), "spitzen.wert")
        if "rueckstand" in on and s.get("res") is not None:
            labstyle.layer(a1.plot([X[-1]], [s["res"]], "s", ms=3.5, color=c, zorder=5), "rueckstand")
            if "rueckstand.wert" in on:
                labstyle.layer(a1.annotate(f"{_fmt(s['res'], lang, 1)} %", (float(X[-1]), s["res"]), xytext=(-4, 5), textcoords="offset points",
                                           ha="right", fontsize=6.8, color=c), "rueckstand.wert")
    for pid in ("t5", "spitzen", "rueckstand"):
        if pid in on and not any(getattr(ln, labstyle.PART_ATTR, None) == pid for ln in [*a1.get_lines(), *a2.get_lines()]):
            _absent(a1, pid)
    _legend(a1, *a1.get_legend_handles_labels(), fontsize=7.5, frameon=False, loc="lower left")
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def fig_search(grid, q, hits, lang="de", qname="", show=None, options=None):
    hits = [h for h in hits if h.get("y") is not None][:3]
    on = {f"treffer{i}" for i in range(1, len(hits) + 1)} if show is None else set(show)
    fig, ax = plt.subplots(figsize=(6.6, 1.4 + 0.95 * (1 + len(hits))))
    v = np.isfinite(q)
    top = float(np.nanmax(q)) or 1.0
    ax.plot(grid[v], q[v] / top, color=INK, lw=1.1)
    ax.text(0.01, 0.98, qname or ("Probe" if lang == "de" else "Sample"), transform=ax.transAxes, fontsize=8, va="top", color=INK)
    off = 0.0
    rows = []
    for i, h in enumerate(hits):
        off -= 1.15
        y = np.asarray(h["y"], float)
        yt = float(np.nanmax(y)) or 1.0
        c = COLORS[(i + 1) % len(COLORS)]
        pid = f"treffer{i + 1}"
        _old(ax.plot(grid, y / yt + off, color=c, lw=1.0), pid, pid in on)
        sh = f", {h['shift']:+d} K" if h.get("shift") else ""
        _old(ax.text(grid[0], off + 0.95, f"{i + 1}. {h['name']} ({_fmt(h['hqi'], lang, 1)}{sh}) · {ref_tag(h, lang)}",
                     fontsize=7.3, color=c, va="top"), pid, pid in on)
        rows.append((h, off, c, pid in on))
    _style(ax, xlabel("T", lang), "DTG, normiert" if lang == "de" else "DTG, normalised", lang)
    ax.set_yticks([])
    if on & {"probe", "teilwerte"}:
        ax.set_ylim(ax.get_ylim())
        de = lang == "de"
        for h, y0, c, vis in rows:
            if not vis:
                continue
            if "probe" in on:
                labstyle.layer(ax.plot(grid[v], q[v] / top + y0, color=MUTED, lw=0.7, ls=":"), "probe")
            if "teilwerte" in on:
                bits = []
                if h.get("curve") is not None:
                    bits.append(("Kurve " if de else "curve ") + _fmt(h["curve"], lang, 1))
                if h.get("step") is not None:
                    bits.append(("Stufen " if de else "steps ") + _fmt(h["step"], lang, 1))
                if h.get("coverage") is not None:
                    bits.append(("Abdeckung " if de else "coverage ") + _fmt(100 * h["coverage"], lang, 0) + " %")
                if bits:
                    labstyle.layer(ax.text(grid[-1], y0 + 0.95, " · ".join(bits), fontsize=6.8, color=c, ha="right", va="top"), "teilwerte")
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def mix_stats(combo, lang="de") -> dict:
    """Kennzahlen der Mischung für die Legende: nur was die Analyse geliefert hat."""
    de = lang == "de"
    out = {}
    if combo.get("sum") is not None:
        out["k.summe"] = [("Summe der Anteile " if de else "Sum of fractions ") + f"{_fmt(100 * combo['sum'], lang, 1)} %"]
    if (combo.get("inert") or 0) > 0.005:
        out["k.inert"] = [("ohne Massenverlust (inert) " if de else "no mass loss (inert) ") + f"{_fmt(100 * combo['inert'], lang, 1)} %"]
    comps = combo.get("components") or []
    if combo.get("residue_pred") is not None and comps and all(c.get("residue") is not None for c in comps):
        out["k.rueckstand"] = [("Rückstand aus den Referenzen " if de else "Residue from the references ") + f"{_fmt(combo['residue_pred'], lang, 1)} %"]
    return out


def fig_mixture(grid, q, combo, lang="de", qname="", show=None, options=None):
    comps = combo["components"]
    on = {"anpassung", "rest"} | {f"komponente{i}" for i in range(1, len(comps) + 1)} if show is None else set(show)
    if "rest" in on:
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 4.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    else:
        fig, a1 = plt.subplots(figsize=(6.6, 3.6))
        a2 = None
    v = np.isfinite(q)
    a1.plot(grid[v], q[v], color=INK, lw=1.1, label=qname or ("Probe" if lang == "de" else "Sample"))
    fit = np.asarray(combo["fit"], float)
    _old(a1.plot(grid[v], fit[v], color=COLORS[0], lw=1.0, ls="--",
                 label=("Anpassung" if lang == "de" else "Fit") + f" ({_fmt(combo['hqi'], lang, 1)})"), "anpassung", "anpassung" in on)
    for i, c in enumerate(comps):
        y = np.asarray(c["y"], float)
        pid = f"komponente{i + 1}"
        _old(a1.fill_between(grid, 0, y, color=COLORS[(i + 1) % len(COLORS)], alpha=0.18, lw=0), pid, pid in on)
        _old(a1.plot(grid, y, color=COLORS[(i + 1) % len(COLORS)], lw=0.8,
                     label=f"{c['name']} ({_fmt(100 * c['frac'], lang)} %) · {ref_tag(c, lang)}"), pid, pid in on)
    if "werte" in on:
        a1.set_ylim(a1.get_ylim())
        for i, c in enumerate(comps):
            y = np.asarray(c["y"], float)
            if f"komponente{i + 1}" not in on or not np.isfinite(y).any():
                continue
            k = int(np.nanargmax(y))
            labstyle.layer(a1.annotate(f"{_fmt(100 * c['frac'], lang, 1)} %", (float(grid[k]), float(y[k])), xytext=(0, 4), textcoords="offset points",
                                       ha="center", fontsize=7, color=COLORS[(i + 1) % len(COLORS)]), "werte")
    for pid, rows in mix_stats(combo, lang).items():
        if pid in on:
            for text in rows:
                _row(a1, text, pid)
    _legend(a1, *a1.get_legend_handles_labels(), fontsize=7, frameon=False, loc="upper left")
    if a2 is None:
        _style(a1, xlabel("T", lang), "DTG [%/°C]", lang)
    else:
        _style(a1, None, "DTG [%/°C]", lang)
        r = np.asarray(combo["residual"], float)
        m = np.isfinite(r)
        _old(a2.plot(grid[m], r[m], color=MUTED, lw=0.8), "rest")
        _old(a2.axhline(0, color=GRIDC, lw=0.8), "rest")
        _style(a2, xlabel("T", lang), "Rest" if lang == "de" else "Residual", lang)
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def comp_values(comp) -> list:
    """Welche Werte die Zusammensetzung hat: Anteil wie bestimmt, wasserfrei, Masse."""
    rows = [r for r in comp["rows"] if r.get("pct") is not None and r["pct"] > 0]
    out = ["pct"]
    if comp.get("basis") and any(r.get("dry") is not None for r in rows):
        out.append("dry")
    if rows and all(r.get("mg") is not None for r in rows):
        out.append("mg")
    return out


def fig_composition(comp, lang="de", show=None, options=None):
    rows = [r for r in comp["rows"] if r.get("pct") is not None and r["pct"] > 0]
    on = {"werte"} if show is None else set(show)
    key = (options or {}).get("wert", "pct")
    key = key if key in comp_values(comp) else "pct"
    vals = [r.get(key) for r in rows]
    total = sum(v for v in vals if v is not None) or 1.0
    fig, ax = plt.subplots(figsize=(6.6, 1.6))
    left = 0.0
    for i, (r, v) in enumerate(zip(rows, vals)):
        if v is None:
            continue
        ax.barh(0, v, left=left, color=COLORS[i % len(COLORS)], height=0.6)
        if (v if key != "mg" else 100 * v / total) > 4:
            txt = f"{_fmt(v, lang, 2)} mg" if key == "mg" else f"{_fmt(v, lang, 1)} %"
            _old(ax.text(left + v / 2, 0, txt, ha="center", va="center", fontsize=7.5, color="white"), "werte", "werte" in on)
        left += v
    ax.set_xlim(0, left if key == "mg" else max(100, left))
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)
    labstyle.comma_ticks(ax, lang, y=False)
    de = lang == "de"
    ax.set_xlabel({"pct": "Anteil [%]" if de else "Fraction [%]", "dry": "Anteil, wasserfrei [%]" if de else "Fraction, moisture-free [%]",
                   "mg": "Masse [mg]" if de else "Mass [mg]"}[key], color=INK)
    from matplotlib.patches import Patch

    def name(r):
        if "bereiche" not in on or not r.get("from"):
            return r["name"]
        return f"{r['name']} ({r['from']} – {r['to']})" if r.get("to") else f"{r['name']} ({r['from']})"
    kept = [i for i, v in enumerate(vals) if v is not None]
    # below the axis, laid out by labstyle.legends_below (a fixed anchor ran over the tick labels: G-3, CP-1)
    labstyle.legend(ax, handles=[Patch(color=COLORS[i % len(COLORS)]) for i in kept], labels=[name(rows[i]) for i in kept],
                    below=True)
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def dc_stats(dc, lang="de") -> dict:
    de = lang == "de"
    out = {}
    if dc.get("total") is not None:
        out["k.gesamt"] = [("Fläche der DTG " if de else "Area of the DTG ") + f"{_fmt(float(dc['total']), lang, 2)} %"]
    rows = [(("HWB " if de else "HWHM ") + f"{p['name']}: {_fmt(p['hwl'], lang, 1)} / {_fmt(p['hwr'], lang, 1)} K")
            for p in dc["peaks"] if p.get("hwl") is not None and p.get("hwr") is not None]
    if rows:
        out["k.breiten"] = rows
    return out


def fig_deconv(dc, lang="de", qname="", show=None, options=None):
    x = np.asarray(dc["x"], float)
    peaks = dc["peaks"]
    on = {"summe", "rest"} | {f"spitze{i}" for i in range(1, len(peaks) + 1)} if show is None else set(show)
    if "rest" in on:
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 4.4), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    else:
        fig, a1 = plt.subplots(figsize=(6.6, 3.4))
        a2 = None
    a1.plot(x, dc["y"], color=INK, lw=1.1, label=qname or "DTG")
    _old(a1.plot(x, dc["fit"], color=COLORS[0], lw=1.0, ls="--", label=("Summe" if lang == "de" else "Sum") + f" (R² {_fmt(dc['r2'], lang, 4)})"),
         "summe", "summe" in on)
    for i, p in enumerate(peaks):
        c = COLORS[(i + 1) % len(COLORS)]
        pid = f"spitze{i + 1}"
        _old(a1.fill_between(x, 0, p["y"], color=c, alpha=0.18, lw=0), pid, pid in on)
        _old(a1.plot(x, p["y"], color=c, lw=0.8, label=f"{p['name']}: {_fmt(p['x0'], lang)} °C, {_fmt(p['area'], lang, 1)} %"), pid, pid in on)
    if "werte" in on:
        a1.set_ylim(a1.get_ylim())
        for i, p in enumerate(peaks):
            if f"spitze{i + 1}" not in on:
                continue
            y = np.asarray(p["y"], float)
            k = int(np.nanargmax(y))
            labstyle.layer(a1.annotate(f"{_fmt(p['x0'], lang, 1)} °C\n{_fmt(p['area'], lang, 1)} %", (float(x[k]), float(y[k])), xytext=(0, 4),
                                       textcoords="offset points", ha="center", fontsize=6.8, color=COLORS[(i + 1) % len(COLORS)]), "werte")
    for pid, rows in dc_stats(dc, lang).items():
        if pid in on:
            for text in rows:
                _row(a1, text, pid)
    _legend(a1, *a1.get_legend_handles_labels(), fontsize=7, frameon=False, loc="upper left")
    if a2 is None:
        _style(a1, xlabel("T", lang), "−dm/dT [%/°C]", lang)
    else:
        _style(a1, None, "−dm/dT [%/°C]", lang)
        _old(a2.plot(x, dc["residual"], color=MUTED, lw=0.8), "rest")
        _old(a2.axhline(0, color=GRIDC, lw=0.8), "rest")
        _style(a2, xlabel("T", lang), "Rest" if lang == "de" else "Residual", lang)
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def dsc_stats(dsc, lang="de") -> dict:
    de = lang == "de"
    out = {}
    pk = [p for p in dsc.get("peaks") or [] if "error" not in p]
    rows = []
    for i, p in enumerate(pk, 1):
        kind = {"endo": "endotherm" if de else "endothermic", "exo": "exotherm" if de else "exothermic"}[p["kind"]]
        val = f"Δh {_fmt(p['dH'], lang, 2)} J/g" if p.get("dH") is not None else f"{_fmt(p['area'], lang, 2)} {p['area_unit']}"
        rows.append(f"Peak {i} ({kind}): {val}")
    if rows:
        out["k.peaks"] = rows
    gs = [g for g in dsc.get("tg") or [] if "error" not in g and g.get("dcp") is not None]
    if gs:
        out["k.dcp"] = [f"Tg {i}: Δcp = {_fmt(g['dcp'], lang, 3)} J/(g·K)" for i, g in enumerate(gs, 1)]
    return out


def fig_dsc(run, dsc, lang="de", show=None, options=None):
    """Wärmestrom über T mit den ausgewerteten Peakbereichen (Basislinie, Fläche) und Glasübergängen (TGA-03)."""
    on = {"peaks", "glas"} if show is None else set(show)
    T, hf = run.T, run.extra["hf"]
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    ax.plot(T, hf, color=INK, lw=1.0)
    good = []
    for i, p in enumerate(p for p in dsc.get("peaks") or [] if "error" not in p):
        k = np.nonzero((T >= p["lo"]) & (T <= p["hi"]))[0]
        if len(k) < 2:
            continue
        x, y = T[k], hf[k]
        base = np.interp(x, [x[0], x[-1]], [y[: max(3, len(x) // 40)].mean(), y[-max(3, len(x) // 40):].mean()])
        c = COLORS[i % len(COLORS)]
        vis = "peaks" in on
        _old(ax.fill_between(x, base, y, color=c, alpha=0.25, lw=0), "peaks", vis)
        _old(ax.plot(x, base, color=c, lw=0.8, ls="--"), "peaks", vis)
        lab = (f"{_fmt(p['dH'], lang, 1)} J/g" if p.get("dH") is not None else f"{_fmt(p['area'], lang, 1)} {p['area_unit']}")
        _old(ax.annotate(f"{_fmt(p['T_peak'], lang, 1)} °C\n{lab}", (p["T_peak"], hf[k][np.argmin(np.abs(x - p['T_peak']))]),
                         fontsize=7, color=c, ha="center", va="bottom" if p["kind"] == ("exo" if dsc["sign"] == "exo_up" else "endo") else "top"),
             "peaks", vis)
        good.append((p, x, y, c))
    glass = [g for g in dsc.get("tg") or [] if "error" not in g]
    for g in glass:
        _old(ax.axvline(g["Tg_mid"], color=MUTED, lw=0.8, ls=":"), "glas", "glas" in on)
        _old(ax.annotate(f"$T_g$ {_fmt(g['Tg_mid'], lang, 1)} °C", (g["Tg_mid"], ax.get_ylim()[1]), fontsize=7, color=MUTED,
                         ha="left", va="top"), "glas", "glas" in on)
    unit = {"mW": "mW", "W/g": "W/g", "uV": "µV"}[dsc["unit"]]
    ax.annotate("exo ↑" if dsc["sign"] == "exo_up" else "endo ↑", (0.01, 0.97), xycoords="axes fraction", fontsize=7,
                color=MUTED, va="top")
    _style(ax, xlabel("T", lang), ("Wärmestrom" if lang == "de" else "Heat flow") + f" [{unit}]", lang)
    if on - {"peaks", "glas"}:
        ax.set_xlim(ax.get_xlim())
        ax.set_ylim(ax.get_ylim())
        for pid, key, mark in (("peaks.onset", "T_onset", ">"), ("peaks.endset", "T_endset", "<")):
            if pid not in on:
                continue
            n = 0
            for p, x, y, c in good:
                v = p.get(key)
                if v is None:
                    continue
                j = int(np.argmin(np.abs(x - v)))
                labstyle.layer(ax.plot([v], [y[j]], mark, ms=4, color=c, zorder=5), pid)
                labstyle.layer(ax.annotate(f"{_fmt(v, lang, 1)} °C", (v, y[j]), xytext=(0, 6), textcoords="offset points", ha="center",
                                           fontsize=6.5, color=c), pid)
                n += 1
            if not n:
                _absent(ax, pid)
        top = ax.get_ylim()[1]
        for pid, key in (("glas.onset", "T_onset"), ("glas.endset", "T_endset")):
            if pid not in on:
                continue
            n = 0
            for g in glass:
                v = g.get(key)
                if v is None:
                    continue
                labstyle.layer(ax.axvline(v, color=MUTED, lw=0.6, ls="--"), pid)
                labstyle.layer(ax.annotate(f"{_fmt(v, lang, 1)} °C", (v, top), xytext=(2, -12), textcoords="offset points", rotation=90,
                                           ha="left", va="top", fontsize=6.5, color=MUTED), pid)
                n += 1
            if not n:
                _absent(ax, pid)
        for pid, rows in dsc_stats(dsc, lang).items():
            if pid in on:
                for text in rows:
                    _row(ax, text, pid)
        _legend(ax, *ax.get_legend_handles_labels(), fontsize=7, frameon=False, loc="best")
    _fit_panel(fig)
    fig.tight_layout()
    return fig


METHOD_LABEL = {"friedman": "Friedman", "ofw": "Ozawa-Flynn-Wall", "kas": "Kissinger-Akahira-Sunose", "starink": "Starink",
                "vyazovkin": "Vyazovkin"}


def kin_stats(res, lang="de") -> dict:
    """Kennzahlen der Kinetik für die Legende."""
    de = lang == "de"
    out = {}
    kis = res.get("kissinger") or {}
    if kis.get("E"):
        out["k.kissinger"] = ["Kissinger: Eₐ = " + f"{_fmt(kis['E'], lang, 1)} kJ/mol"
                              + (f", R² = {_fmt(kis['r2'], lang, 4)}" if kis.get("r2") is not None else "")]
    if res.get("model"):
        out["k.modell"] = [("Modell (Master-Plot): " if de else "Model (master plot): ") + str(res["model"])]
    return out


def _mean_rows(res, on, lang) -> list:
    out = []
    for m in (*KIN_METHODS, "starink"):
        s = (res["iso"].get("summary") or {}).get(m)
        if m in on and s:
            out.append(f"Ø {METHOD_LABEL[m]}: {_fmt(s['mean'], lang, 1)} kJ/mol")
    return out


def fig_kinetics(res, lang="de", methods=KIN_METHODS, show=None, options=None):
    on = set(methods) | {"ci"} if show is None else set(show)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.8, 3.2))
    for i, c in enumerate(res["curves"]):
        a1.plot(c["T"], c["a"], color=COLORS[i % len(COLORS)], lw=1.0, label=f"{_fmt(c['beta'], lang, 0 if c['beta'] == int(c['beta']) else 1)} K/min")
    _style(a1, xlabel("T", lang), "Umsatz α" if lang == "de" else "Conversion α", lang)
    a1.legend(fontsize=7, frameon=False)
    hs, ls = [], []
    for i, m in enumerate(methods):
        rows = res["iso"]["methods"].get(m) or []
        if not rows:
            continue
        al = [r["alpha"] for r in rows]
        E = [r["E"] for r in rows]
        ci = [r["ci"] or 0 for r in rows]
        cont = a2.errorbar(al, E, yerr=ci if any(ci) else None, color=COLORS[(i + 1) % len(COLORS)], lw=1.0, ms=3, marker="o",
                           capsize=2, label=METHOD_LABEL[m])
        _old(cont[0], m, m in on)
        _old([cont[1], cont[2]], "ci", m in on and "ci" in on)
        hs.append(cont if "ci" in on or not any(ci) else cont[0])
        ls.append(METHOD_LABEL[m])
    _style(a2, "α", "Eₐ [kJ/mol]", lang)
    if "starink" in on and res["iso"]["methods"].get("starink"):
        rows = res["iso"]["methods"]["starink"]
        ci = [r["ci"] or 0 for r in rows]
        cont = a2.errorbar([r["alpha"] for r in rows], [r["E"] for r in rows], yerr=ci if "ci" in on and any(ci) else None,
                           color=COLORS[(len(methods) + 1) % len(COLORS)], lw=1.0, ms=3, marker="s", capsize=2, label=METHOD_LABEL["starink"])
        labstyle.layer(cont[0], "starink")
        labstyle.layer([cont[1], cont[2]], "starink")
        hs.append(cont)
        ls.append(METHOD_LABEL["starink"])
    if "k.mittel" in on:
        for text in _mean_rows(res, on, lang):
            _row(a2, text, "k.mittel")
    for pid, rows in kin_stats(res, lang).items():
        if pid in on:
            for text in rows:
                _row(a2, text, pid)
    rows_h = [(h, t) for h, t in zip(*a2.get_legend_handles_labels()) if getattr(h, "_labrow", False)]
    _legend(a2, hs + [h for h, _ in rows_h], ls + [t for _, t in rows_h], fontsize=7, frameon=False)
    _fit_panel(fig)
    fig.tight_layout()
    return fig


def fig_master(res, lang="de", show=None, options=None):
    """Master-Plot: y(α)/y(0,5) der Messung gegen f(α)/f(0,5) der Reaktionsmodelle (ICTAC 2011)."""
    from .kinetics import MODELS, MODELS_EN
    mp = res["master"]
    de = lang == "de"
    al = np.asarray(mp["alphas"], float)
    on = {"messung", "mittel", "bestes"} if show is None else set(show)
    best = mp["ranking"][0]["model"]
    names = {k: (MODELS[k][0] if de else MODELS_EN.get(k, MODELS[k][0])) for k in MODELS}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    tops = []
    if "messung" in on:
        for i, y in enumerate(mp["experimental"]):
            y = np.asarray(y, float)
            beta = res["iso"]["betas"][i] if i < len(res["iso"]["betas"]) else None
            lab = f"{_fmt(beta, lang, 0 if beta == int(beta) else 1)} K/min" if beta is not None else f"{i + 1}"
            labstyle.layer(ax.plot(al, y, color=COLORS[i % len(COLORS)], lw=0.8, marker="o", ms=2.5, label=lab), "messung")
            tops.append(np.nanmax(y))
    if "mittel" in on:
        y = np.asarray(mp["mean"], float)
        labstyle.layer(ax.plot(al, y, color=INK, lw=1.4, label="Mittel der Messung" if de else "Mean of the measurement"), "mittel")
        tops.append(np.nanmax(y))
    if "bestes" in on:
        y = np.asarray(mp["models"][best], float)
        labstyle.layer(ax.plot(al, y, color=COLORS[7], lw=1.3, ls="--", label=("Bestes Modell: " if de else "Best model: ") + f"{best} ({names[best]})"), "bestes")
        tops.append(np.nanmax(y))
    if "modelle" in on:
        for k, y in mp["models"].items():
            if k != best:
                labstyle.layer(ax.plot(al, np.asarray(y, float), color=MUTED, lw=0.5, ls=":", label="_"), "modelle")
    if not tops:
        ax.plot([], [])
    _style(ax, "α", "y(α)/y(0,5)" if de else "y(α)/y(0.5)", lang)
    if tops:
        ax.set_ylim(0, 1.15 * float(np.nanmax(tops)))
    _legend(ax, *ax.get_legend_handles_labels(), fontsize=7, frameon=False)
    _fit_panel(fig)
    fig.tight_layout()
    return fig
