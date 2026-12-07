"""Diagramme (Spezifikation 6.3) und Grafiken fuer den grafischen Bericht.

Regeln fuer die Bilddateien: keine Erklaertexte im Bild, nur Titel, Achsenbeschriftung, Legende und
Zahlen an den Marken. Dezimalkomma, Einheiten in der Achsenbeschriftung.
Jede Funktion zeichnet auf eine uebergebene Achse, damit der Bericht sie wiederverwenden kann.
"""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Polygon, Rectangle  # noqa: E402
from matplotlib.text import Annotation  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .. import alloys as alloys_mod  # noqa: E402
from .. import peaks as peaks_mod  # noqa: E402
from ..analyse import PHASE_ORDER, PHASES, Result, fmt  # noqa: E402

PHASE_COLORS = ["#9aa0a6", "#1a73e8", "#e8710a", "#d93025", "#000000", "#cccccc", "#129eaf", "#b06000"]
MARK = {"yield": "#188038", "max": "#d93025", "break": "#202124"}
REF_COLOR = "#9334e6"
FILE_COLORS = ["#d93025", "#1a73e8", "#188038", "#e8710a", "#9334e6", "#007b83"]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.grid": True, "grid.alpha": 0.3, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "axes.unicode_minus": True, "pdf.fonttype": 42,
})


def _part(arts, pid: str):
    """Artists als Teil ``pid`` der Grafik markieren (Attribut wie labstyle.PART_ATTR): der Bericht kann den Teil dann
    mit seinen Wörtern in der Bildunterschrift, seinen Quellen und Methodensätzen weglassen (labbundle add_figure parts)."""
    todo = [arts]
    while todo:
        a = todo.pop()
        if a is None:
            continue
        if isinstance(a, (list, tuple)):
            todo.extend(a)
            continue
        try:
            a._labpart = pid
        except Exception:
            pass
    return arts


def _cf(x, _=None):
    s = f"{x:.10g}"
    if "e" in s:
        s = f"{x:.2f}"
    return s.replace(".", ",").replace("-", "−")


def _comma(ax, x=True, y=True):
    if x:
        ax.xaxis.set_major_formatter(FuncFormatter(_cf))
    if y:
        ax.yaxis.set_major_formatter(FuncFormatter(_cf))


def _ylabel(r: Result, options=None) -> str:
    return "Spannung σ [MPa]" if _y_unit(r, options) == "MPa" else "Kraft |F| [N]"


def _nd(r: Result) -> int:
    """Nachkommastellen der Marken: N auf 0,1, MPa ganzzahlig."""
    return 0 if r.mode == "Spannung" else 1


def _sym(r: Result, options=None) -> str:
    return "σ" if _y_unit(r, options) == "MPa" else "F"


def unit_choice(r: Result, options=None) -> str:
    """In welcher Einheit die Werte an den Punkten stehen: N, MPa oder beide. MPa und N zusammen brauchen A0."""
    want = (options or {}).get("einheit") or r.unit
    return want if r.a0 and want in ("N", "MPa", "beide") else r.unit


def val_text(r: Result, v, nd: int, options=None, per: str = "") -> str:
    """Ein Wert der Messgrösse in der gewählten Einheit (F = σ·A0). Die gemessene Einheit behält ihre Stellen."""
    want = unit_choice(r, options)
    own = fmt(v, nd, r.unit + per)
    if want == r.unit or v is None or not math.isfinite(float(v)):
        return own
    force = float(v) * r.a0
    digits = 1 if not force or abs(force) >= 10 else min(4, 2 - math.floor(math.log10(abs(force))))
    alt = fmt(force, digits, "N" + per)
    return alt if want == "N" else f"{own} / {alt}"


def _legend_opts(options):
    """Die Werte in der Legende: in der bevorzugten Einheit, sonst wie die Werte an den Punkten."""
    want = (options or {}).get("legende")
    return {**(options or {}), "einheit": want} if want in ("N", "MPa", "beide") else options


def _y_unit(r: Result, options=None) -> str:
    """Einheit der (linken) y-Achse. Bei «beide» bleibt links die gemessene, rechts steht N."""
    return "N" if unit_choice(r, options) == "N" else r.unit


def _y_factor(r: Result, options=None) -> float:
    """Von der gemessenen Einheit zur Einheit der y-Achse."""
    return float(r.a0) if _y_unit(r, options) != r.unit else 1.0


def _second_y(ax, r: Result, options, label: str) -> None:
    """Bei «N und MPa» rechts die Achse in N (F = σ·A0). Sie folgt Grenzen und Massstab der linken Achse."""
    if unit_choice(r, options) != "beide":
        return
    a0 = float(r.a0)
    sec = ax.secondary_yaxis("right", functions=(lambda v: v * a0, lambda v: v / a0))
    sec.set_ylabel(label)
    sec.yaxis.set_major_formatter(FuncFormatter(_cf))


def _finish_y(ax, r: Result, options=None, right: str = "Kraft |F| [N]") -> None:
    """Die fertig gezeichnete Achse in die gewählte Einheit bringen: Linien, Punkte und Grenzen, dazu die rechte Achse."""
    f = _y_factor(r, options)
    if f != 1.0:
        lo, hi = ax.get_ylim()
        for line in ax.lines:
            line.set_ydata(np.asarray(line.get_ydata(), float) * f)
        for t in ax.texts:
            if isinstance(t, Annotation) and t.xycoords == "data":
                t.xy = (t.xy[0], t.xy[1] * f)
        ax.relim()
        ax.set_ylim(lo * f, hi * f)
    _second_y(ax, r, options, right)


def _new(ax, size=(10, 5.6)):
    if ax is None:
        fig, ax = plt.subplots(figsize=size)
        return ax, True
    return ax, False


def chart_titles(r: Result) -> list[str]:
    q = "Spannung" if r.mode == "Spannung" else "Kraft"
    return [
        f"{q}s-Zeit-Verlauf nach Phasen",
        "Linearer Abschnitt: Ausgleichsgerade und Abweichung",
        f"Spannungs-Dehnungs-Feld {r.group} (idealisiert) mit Messkurve",
        "Streckgrenze und Zugfestigkeit der Kandidaten",
    ]


def _phase_label(code: int) -> str:
    return "Abfall (Einschnürung?)" if code == 3 else PHASES[code]


# --------------------------------------------------------------------------- 1 Verlauf
def chart1(r: Result, ax=None, title: bool = True):
    ax, own = _new(ax)
    t, y = r.t, r.y
    ph = r.phases[:len(t)]
    for code in PHASE_ORDER:  # der einzelne Lastabfall-Punkt gehoert zur Linie der Abfallphase
        idx = np.where(ph == code)[0]
        if not len(idx):
            continue
        lo, hi = idx[0], min(idx[-1] + 1, len(t) - 1)  # an Folgephase anschliessen
        ax.plot(t[lo:hi + 1], y[lo:hi + 1], color=PHASE_COLORS[code], lw=1.8, label=_phase_label(code))
    u, nd = r.unit, _nd(r)
    marks = []
    if r.yield_idx is not None:
        marks.append(("yield", r.yield_idx, f"Fliessbeginn ({fmt(r.config.yield_threshold * 100, 1)} %)"))
    marks.append(("max", r.imax, "Maximum"))
    if r.break_idx is not None:
        marks.append(("break", r.break_idx, "Bruch"))
    offsets = {"yield": ((8, 10), "left"), "max": ((-12, 10), "right"), "break": ((-12, -28), "right")}
    part = {"yield": "fliessbeginn", "max": "maximum", "break": "bruch"}
    # Result disclosure: the catalogue values these marks show (report_values / bundle._values)
    y_key = {"yield": "yield", "max": "Rm" if r.mode == "Spannung" else "Fmax", "break": "break"}
    t_key = {"yield": "yieldt", "max": "tmax", "break": "breakt"}
    for key, i, lab in marks:
        _part(ax.plot(t[i], y[i], "o", ms=8, color=MARK[key], zorder=5, label=f"{lab}: {fmt(y[i], nd, u)}"), part[key])
        off, ha = offsets[key]
        _part(ax.annotate(f"{fmt(y[i], nd, u)}\n{fmt(t[i], 1, 's')}", (t[i], y[i]), textcoords="offset points",
                          xytext=off, ha=ha, fontsize=9, color=MARK[key], fontweight="bold"), part[key])
        _explain(ax, f"{lab}: {fmt(y[i], nd, u)}", key=y_key[key])
        _explain(ax, fmt(y[i], nd, u), key=y_key[key])
        _explain(ax, fmt(t[i], 1, "s"), key=t_key[key])
    ax.set_xlabel("Zeit t [s]")
    ax.set_ylabel(_ylabel(r))
    if title:
        ax.set_title(chart_titles(r)[0])
    ax.set_xlim(0, t[-1] * 1.02)
    ax.set_ylim(0, y.max() * 1.15)
    ax.legend(loc="best", fontsize=8.5, ncol=2)
    _comma(ax)
    return ax.figure if own else None


# --------------------------------------------------------------------------- 2 Linearer Abschnitt
def _lin_end(r: Result) -> int:
    return min(len(r.t) - 1, (r.yield_idx or r.fit.hi) + int(3 * r.prep.rate_hz) + 20)


def chart2_fit(r: Result, ax, title: str | None = None, full: bool = False, options=None):
    t, y, u = r.t, r.y, r.unit
    end = len(t) - 1 if full else _lin_end(r)
    sl = slice(0, end + 1)
    ax.axvspan(t[r.fit.lo], t[r.fit.hi], color=PHASE_COLORS[1], alpha=0.10,
               label=f"Fitfenster {fmt(t[r.fit.lo], 1)} bis {fmt(t[r.fit.hi], 1, 's')}, n = {r.fit.n}")
    ax.plot(t[sl], y[sl], ".", ms=3.5, color="#3c78b4", label="Messpunkte")
    tt = np.array([r.t0, t[end]])
    ax.plot(tt, r.fit.k * tt + r.fit.q, "--", color="#c5221f", lw=1.4,
            label=f"Gerade aus dem Fitfenster, {_sym(r, options)} = {fmt(r.fit.k * _y_factor(r, options), 3)}·t "
                  f"{'−' if r.fit.q < 0 else '+'} {fmt(abs(r.fit.q) * _y_factor(r, options), 2)}")
    if r.yield_idx is not None:
        i = r.yield_idx
        ax.plot(t[i], y[i], "o", ms=8, color=MARK["yield"], zorder=5)
        ax.annotate(val_text(r, y[i], _nd(r), options), (t[i], y[i]), textcoords="offset points", xytext=(8, -14),
                    fontsize=9, color=MARK["yield"], fontweight="bold")
    ax.set_ylabel(_ylabel(r, options))
    ax.set_xlabel("Zeit t [s]")
    ax.set_xlim(0, t[end] * 1.02)
    ax.set_ylim(0, y[sl].max() * (1.6 if full else 1.15))
    if title:
        ax.set_title(title)
    ax.legend(loc="upper left", fontsize=8.5)
    _comma(ax)
    _finish_y(ax, r, options)


def chart2_dev(r: Result, ax, title: str | None = None):
    t, y, u = r.t, r.y, r.unit
    end = _lin_end(r)
    dev = r.fit.k * t + r.fit.q - y
    thr = r.config.yield_threshold * r.y[r.imax]
    start = max(0, r.fit.lo - int(1.5 * r.prep.rate_hz))
    sl = slice(start, end + 1)
    ax.axvspan(t[r.fit.lo], t[r.fit.hi], color=PHASE_COLORS[1], alpha=0.10)
    ax.axhline(0, color="#5f6368", lw=0.8)
    if (r.kv.get("ep") or {}).get("on", True):         # ohne Einteilung elastisch/plastisch keine Fliessschwelle
        ax.axhline(thr, color="#9aa0a6", ls="--", lw=1.0)
        ax.annotate(f"Schwelle {fmt(r.config.yield_threshold * 100, 1)} % von {'Rm' if r.mode == 'Spannung' else 'Fmax'}",
                    (t[start], thr), textcoords="offset points", xytext=(4, 4), fontsize=8.5, color="#5f6368")
    ax.plot(t[sl], dev[sl], "-", color="#7b1fa2", lw=1.6)
    if r.yield_idx is not None:
        i = r.yield_idx
        ax.plot(t[i], dev[i], "v", ms=9, color="#7b1fa2", zorder=5)
        ax.annotate(fmt(t[i], 1, "s"), (t[i], dev[i]), textcoords="offset points", xytext=(10, -4),
                    fontsize=9.5, color="#7b1fa2", fontweight="bold")
    ax.set_xlabel("Zeit t [s]")
    ax.set_ylabel(f"Abweichung [{u}]")
    lim = max(thr * 3.5, abs(r.fit.max_dev) * 3)
    ax.set_ylim(-max(r.fit.max_dev * 2.5, thr * 0.4), lim)
    ax.set_xlim(t[start], t[end])
    if title:
        ax.set_title(title)
    _comma(ax)


def chart2(r: Result):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 7.2), gridspec_kw={"height_ratios": [3, 2]})
    chart2_fit(r, a1, chart_titles(r)[1])
    chart2_dev(r, a2)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- 3 Werkstofffeld
def measured_strain_curve(r: Result):
    """Messkurve fuer das Spannungs-Dehnungs-Diagramm mit Fusspunktkorrektur (4.3)."""
    m = r.strain >= 0
    m[:r.fit.lo] = False
    end = (r.break_idx if r.break_idx is not None else len(r.t) - 1) + 1
    m[end:] = False
    return np.concatenate([[0.0], r.strain[m] * 100]), np.concatenate([[0.0], r.y[m]])


NUMBER_MAX = 30   # mehr Vergleichskurven: keine Nummern an den Kurven (unlesbar), Schlüssel und Quellen bleiben


def field_members(r: Result) -> list:
    """Werkstoffe des Spannungs-Dehnungs-Felds in der Reihenfolge ihrer Kurvennummern (nach Rm, dann Name).
    Diagramm, Schlüssel, Quellentabelle und Literaturangaben verwenden dieselbe Nummerierung."""
    base = sorted(r.alloys or [], key=lambda a: (a.rm, a.name))
    names = {a.name for a in base}
    # zusätzlich eingeblendete Werkstoffe (andere Gruppen, eigene) hinten anhängen, gleiche Nummerierung
    return base + [a for a in (getattr(r, "extras", None) or []) if a.name not in names]


EXTRA_COLORS = ["#188038", "#e37400", "#a142f4", "#12b5cb", "#c5221f", "#795548", "#f538a0", "#5f6368"]


def curve_kind(a) -> str:
    return "Kurve aus Quelle" if getattr(a, "curve", None) else "idealisiert"


def _a_end(a) -> float:
    """Letzte Dehnung der Kurve eines Werkstoffs in % (eigene Kurve: letzter Punkt, sonst A)."""
    c = getattr(a, "curve", None)
    return max(a.a_pct, c[-1][0]) if c else a.a_pct


def short_name(name: str) -> str:
    return name.replace("EN AW-", "")


def key_layout(n: int, where: str) -> tuple[int, float]:
    """(Spalten, Schriftgrösse) des Werkstoffschlüssels."""
    if where == "below":
        return (2 if n <= 8 else 3 if n <= 30 else 4), (7.0 if n <= 30 else 6.0)
    return (1 if n <= 24 else 2 if n <= 48 else 3), (6.5 if n <= 30 else 5.5)


def key_height_in(n: int) -> float:
    """Zusätzliche Bildhöhe in Zoll, die der Schlüssel unter dem Diagramm braucht."""
    ncol, fs = key_layout(n, "below")
    return 0.35 + -(-n // ncol) * fs * 1.45 / 72


def _curve_numbers(ax, ends, n_group: int | None = None):
    """Kurvennummern am Ende jeder Vergleichskurve; überlappende Nummern werden nach oben versetzt
    und mit einer feinen Linie an ihr Kurvenende gebunden. Nummern bis n_group gehören zum Feld, die übrigen zu den
    zusätzlich eingeblendeten Werkstoffen (Teile der Grafik)."""
    s = ax.figure.dpi / 72.0          # Pixel je Punkt
    by = {nr: (x, y) for nr, x, y in ends}
    pts = sorted(((nr, *ax.transData.transform(by[nr])) for nr in by), key=lambda p: (p[2], p[1]))
    placed = []
    for nr, xd, yd in pts:
        y = yd
        for _ in range(len(pts)):              # so viele Stufen wie Nummern: keine Nummer liegt auf einer anderen (G-4)
            if not any(abs(xd - px) < 13 * s and abs(y - py) < 9 * s for px, py in placed):
                break
            y += 9 * s
        placed.append((xd, y))
        dy = (y - yd) / s
        t = ax.annotate(str(nr), by[nr], xytext=(2.5, dy), textcoords="offset points", fontsize=6, color="#3c4043",
                        ha="left", va="center", zorder=4, gid="keep",
                        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.75),
                        arrowprops=dict(arrowstyle="-", color="#9aa0a6", lw=0.4, shrinkA=0, shrinkB=0) if dy > 0.5 else None)
        if n_group is not None:
            _part(t, "feld" if nr <= n_group else "zusatz")


def _field_key(ax, members, where: str):
    """Schlüssel Kurvennummer -> Werkstoff als eigene Legende (ax.legend bleibt für die Kurvenarten frei)."""
    from matplotlib.legend import Legend
    from matplotlib.lines import Line2D
    from matplotlib.transforms import offset_copy
    n = len(members)
    ncol, fs = key_layout(n, where)
    handles = [Line2D([], [], ls="none") for _ in members]
    labels = [f"{i}  {short_name(a.name)}" for i, a in enumerate(members, 1)]
    title = "Werkstoffe im Feld (Kurvennummer)" if n <= NUMBER_MAX else "Werkstoffe im Feld"
    kw = dict(handlelength=0, handletextpad=0, ncol=ncol, fontsize=fs, columnspacing=1.4, labelspacing=0.25,
              title=title, title_fontsize=fs + 0.5, alignment="left", frameon=False)
    if where == "below":           # fester Abstand unter der Achse (Teilstriche und Achsenbeschriftung)
        below = offset_copy(ax.transAxes, fig=ax.figure, y=-32, units="points")
        key = Legend(ax, handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.0), bbox_transform=below, **kw)
    else:
        key = Legend(ax, handles, labels, loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0, **kw)
    for t in key.get_texts():
        t.set_gid("keep")          # Werkstoffnamen nicht übersetzen
    ax.add_artist(key)
    key.set_clip_on(False)         # add_artist schneidet sonst an der Achsenfläche ab
    return key


def chart3(r: Result, ax=None, title: bool = True, key: str = "right"):
    """Spannungs-Dehnungs-Feld. key: "right" (neben dem Diagramm), "below" (darunter) oder "" (kein Schlüssel).
    Jede Vergleichskurve trägt ihre Nummer aus field_members()."""
    if r.mode != "Spannung" or r.strain is None:
        return None
    ax, own = _new(ax)
    members = field_members(r)
    group = sorted(r.alloys or [], key=lambda a: (a.rm, a.name))   # Hüllkurve nur aus der Vergleichsgruppe
    extras = members[len(group):]
    x, yy = measured_strain_curve(r)
    eps_max = max(_a_end(a) for a in members) / 100.0
    eps, up, lo, curves = alloys_mod.envelope(group or members, eps_max=eps_max)
    ends = []
    for nr, c in enumerate(curves if group else [], 1):
        _part(ax.plot(eps * 100, c, "-", color="#9aa0a6", lw=0.6, alpha=0.8), "feld")
        ok = np.where(np.isfinite(c))[0]
        if len(ok):
            ends.append((nr, eps[ok[-1]] * 100, c[ok[-1]]))
    kind = "Kurven aus Quellen" if group and all(getattr(a, "curve", None) for a in group) else "idealisiert, zur Orientierung"
    _part(ax.fill_between(eps * 100, lo, up, color="#1a73e8", alpha=0.12, lw=0, label=f"Feld {r.group} ({kind})"), "feld")
    _part(ax.plot(eps * 100, up, "-", color="#1a73e8", lw=1.4, label="obere Grenze"), "feld")
    _part(ax.plot(eps * 100, lo, "--", color="#1a73e8", lw=1.4, label="untere Grenze"), "feld")
    ymax_x = 0.0
    for j, a in enumerate(extras):
        nr = len(group) + j + 1
        c = alloys_mod.ideal_curve(a, eps)
        _part(ax.plot(eps * 100, c, "-", color=EXTRA_COLORS[j % len(EXTRA_COLORS)], lw=1.5,
                      label=f"{nr} {short_name(a.name)} ({curve_kind(a)})", gid="keep"), "zusatz")
        ok = np.where(np.isfinite(c))[0]
        if len(ok):
            ends.append((nr, eps[ok[-1]] * 100, c[ok[-1]]))
            ymax_x = max(ymax_x, float(np.nanmax(c)))
    if r.reference is not None:
        ref = r.reference
        e2 = np.linspace(0, _a_end(ref) / 100.0, 800)
        _part(ax.plot(e2 * 100, alloys_mod.ideal_curve(ref, e2), "-", color=REF_COLOR, lw=2.2,
                      label=f"Referenz {ref.name} ({curve_kind(ref)})"), "referenz")
    ax.plot(x, yy, "-", color="#d93025", lw=2.2, label=r.name)
    ax.plot(r.strain[r.imax] * 100, r.y[r.imax], "o", color=MARK["max"], ms=7)
    ax.annotate(fmt(r.y[r.imax], 0, "MPa"), (r.strain[r.imax] * 100, r.y[r.imax]),
                textcoords="offset points", xytext=(6, 6), fontsize=9, color=MARK["max"], fontweight="bold")
    ax.set_xlabel("Dehnung ε [%] (scheinbar)" if r.config.displacement_source != "probe" else "Dehnung ε [%]")
    ax.set_ylabel("Spannung σ [MPa]")
    if title:
        ax.set_title(chart_titles(r)[2])
    ref_a = _a_end(r.reference) if r.reference is not None else 0
    ax.set_xlim(0, max(eps.max() * 100, x.max(), ref_a) * 1.03)
    ymax = max(np.nanmax(up), yy.max(), r.reference.rm if r.reference is not None else 0, ymax_x)
    ax.set_ylim(0, ymax * 1.1)
    if own:
        ax.figure.tight_layout()
    if ends and len(members) <= NUMBER_MAX:
        _curve_numbers(ax, ends, len(group))
    if key and members:
        _part(_field_key(ax, members, key), "feld" if group else "zusatz")
    # oben rechts (hohe Festigkeit bei hoher Dehnung) ist das Feld praktisch immer leer: dort verdeckt die
    # Legende weder Kurven noch Kurvennummern
    ax.legend(loc="upper right", fontsize=8.5)
    _comma(ax)
    return ax.figure if own else None


# --------------------------------------------------------------------------- 4 Kandidaten
def chart4(r: Result, ax=None, title: bool = True, top: int = 6):
    if r.mode != "Spannung" or not r.comparison:
        return None
    ax, own = _new(ax)
    rows = list(r.comparison["rows"][:top])
    if r.reference is not None and all(row["name"] != r.reference.name for row in rows):
        rows.append({"name": r.reference.name, "Rp": r.reference.rp, "Rm": r.reference.rm})
    names = ["Messung"] + [row["name"].replace("EN AW-", "") for row in rows]
    y_meas = r.kv["yield"]["y"] if r.kv.get("yield") else 0.0
    rp = [y_meas] + [row["Rp"] or 0 for row in rows]
    rm = [r.kv["Rm"]] + [row["Rm"] for row in rows]
    is_ref = [False] + [r.reference is not None and row["name"] == r.reference.name for row in rows]
    x = np.arange(len(names))
    w = 0.38
    c_rp = ["#e8710a"] + ["#c39bf0" if ref else "#fbbc04" for ref in is_ref[1:]]
    c_rm = ["#d93025"] + [REF_COLOR if ref else "#1a73e8" for ref in is_ref[1:]]
    edge = ["#202124"] + ["none"] * len(rows)
    b1 = ax.bar(x - w / 2, rp, w, color=c_rp, edgecolor=edge, lw=1.2)
    b2 = ax.bar(x + w / 2, rm, w, color=c_rm, edgecolor=edge, lw=1.2)
    for bars, vals in ((b1, rp), (b2, rm)):
        for b, v in zip(bars, vals):
            if v:
                ax.annotate(fmt(v, 0), (b.get_x() + b.get_width() / 2, b.get_height()),
                            textcoords="offset points", xytext=(0, 2), ha="center", fontsize=8)
    lab_rp = f"Fliessbeginn {fmt(r.config.yield_threshold * 100, 1)} % (Messung) / Rp0,2 bzw. Streckspannung"
    handles = [Patch(color="#fbbc04", label=lab_rp), Patch(color="#1a73e8", label="Rm"),
               Patch(facecolor="#d93025", edgecolor="#202124", label="Messung")]
    if r.reference is not None:
        handles.append(Patch(color=REF_COLOR, label="Referenzwerkstoff"))
    ax.legend(handles=handles, loc="upper left", fontsize=7.5, ncol=2, framealpha=0.95)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=25, ha="right", rotation_mode="anchor", fontsize=8)
    ax.get_xticklabels()[0].set_fontweight("bold")
    ax.set_ylabel("Spannung [MPa]")
    if title:
        ax.set_title(chart_titles(r)[3])
    ax.set_ylim(0, max(rm) * 1.55)
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(FuncFormatter(_cf))
    if own:
        ax.figure.tight_layout()
    return ax.figure if own else None


# --------------------------------------------------------------------------- Berichtsgrafiken
def rm_strip(r: Result, ax, max_rows: int = 14):
    """Rm-Spannen der Vergleichsgruppe als Balken, gemessene Zugfestigkeit als senkrechte Linie."""
    rm = r.kv.get("Rm")
    rows = r.comparison["rows"] if r.comparison else []
    rows = sorted(rows[:max_rows], key=lambda row: row["Rm"])
    if r.reference is not None and all(row["name"] != r.reference.name for row in rows):
        ref = r.reference
        rows.append({"name": ref.name, "Rm": ref.rm, "Rm_min": ref.rm_min, "Rm_max": ref.rm_max, "status": "Referenz"})
    colors = {"Kandidat": "#188038", "zurückgestuft (Verfestigungsverhältnis)": "#e8710a",
              "unwahrscheinlich": "#9aa0a6", "ausgeschlossen": "#dadce0", "Referenz": REF_COLOR}
    for i, row in enumerate(rows):
        lo = row.get("Rm_min") if row.get("Rm_min") is not None else row["Rm"]
        hi = row.get("Rm_max") if row.get("Rm_max") is not None else row["Rm"]
        c = REF_COLOR if (r.reference is not None and row["name"] == r.reference.name) else colors.get(row.get("status"), "#9aa0a6")
        if hi > lo:
            ax.barh(i, hi - lo, left=lo, height=0.5, color=c, alpha=0.55)
        ax.plot(row["Rm"], i, "o", color=c, ms=6)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([row["name"].replace("EN AW-", "") for row in rows], fontsize=8)
    if rm:
        ax.axvline(rm, color="#d93025", lw=2)
        ax.annotate(f"Messung {fmt(rm, 0, 'MPa')}", (rm, len(rows) - 0.4), textcoords="offset points",
                    xytext=(4, 0), fontsize=8.5, color="#d93025", fontweight="bold")
    ax.set_xlabel("Zugfestigkeit Rm [MPa]")
    ax.grid(axis="y", visible=False)
    ax.set_ylim(-0.6, len(rows) - 0.2)
    handles = [Patch(color=colors[k], label=k.split(" (")[0]) for k in ("Kandidat", "zurückgestuft (Verfestigungsverhältnis)", "unwahrscheinlich")]
    if r.reference is not None:
        handles.append(Patch(color=REF_COLOR, label="Referenz"))
    ax.legend(handles=handles, loc="lower right", fontsize=7.5)
    ax.xaxis.set_major_formatter(FuncFormatter(_cf))


def yield_bars(r: Result, ax):
    """Fliessbeginn je Schwelle: zeigt, wie stark die gesetzte Schwelle das Ergebnis verschiebt."""
    rows = [row for row in r.yield_table if row["y"] is not None]
    labels = [f"{fmt(row['schwelle'] * 100, 1)} %" for row in rows]
    vals = [row["y"] for row in rows]
    cols = [MARK["yield"] if abs(row["schwelle"] - r.config.yield_threshold) < 1e-12 else "#a8dab5" for row in rows]
    bars = ax.bar(labels, vals, color=cols, width=0.6)
    for b, v in zip(bars, vals):
        ax.annotate(fmt(v, _nd(r)), (b.get_x() + b.get_width() / 2, v), textcoords="offset points",
                    xytext=(0, 2), ha="center", fontsize=8.5, fontweight="bold")
    ax.axhline(r.y[r.imax], color=MARK["max"], ls="--", lw=1)
    ax.annotate(f"Maximum {fmt(r.y[r.imax], _nd(r), r.unit)}", (0, r.y[r.imax]), xycoords=("axes fraction", "data"),
                textcoords="offset points", xytext=(2, 3), fontsize=8, color=MARK["max"])
    ax.set_ylabel(f"Fliessbeginn [{r.unit}]")
    ax.set_xlabel(f"Schwelle in % von {'Rm' if r.mode == 'Spannung' else 'Fmax'}")
    ax.set_ylim(0, r.y[r.imax] * 1.15)
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(FuncFormatter(_cf))


def phase_timeline(r: Result, ax):
    """Phasen als waagrechter Zeitbalken."""
    t = r.t
    for b in r.phase_bounds():
        code = PHASES.index(b["phase"]) if b["phase"] in PHASES else 5
        if code in (4, 5):
            continue
        t0, t1 = t[b["von"]], t[min(b["bis"] + 1, len(t) - 1)]
        ax.barh(0, t1 - t0, left=t0, height=0.6, color=PHASE_COLORS[code])
        if t1 - t0 > t[-1] * 0.07:
            ax.text((t0 + t1) / 2, 0, f"{_phase_label(code)}\n{fmt(t1 - t0, 1, 's')}", ha="center", va="center",
                    fontsize=7.5, color="white", fontweight="bold")
    ax.set_xlim(0, t[-1])
    ax.set_yticks([])
    ax.set_xlabel("Zeit t [s]")
    ax.grid(False)
    for s in ("left", "top", "right"):
        ax.spines[s].set_visible(False)
    ax.xaxis.set_major_formatter(FuncFormatter(_cf))


def sketch_known(r: Result) -> bool:
    """False when the geometry needed for the sketch is not known (free geometry without width or diameter): the report
    leaves the figure out instead of printing a placeholder."""
    c = r.config
    if c.section in ("rund", "rohr"):
        return bool(c.diameter_mm if c.section == "rund" else c.outer_d_mm)
    return bool(c.width_mm)


def specimen_sketch(r: Result, ax):
    """Massstaebliche Skizze der Probe mit Bemassung (Normprobe) bzw. Querschnitt (manuell)."""
    from ..analyse import SHAPES
    c = r.config
    sh = SHAPES.get(c.shape, {}) if c.specimen_mode == "norm" else {}
    ax.set_aspect("equal")
    ax.axis("off")
    col, edge = "#e8f0fe", "#1a73e8"
    if c.section in ("rund", "rohr"):
        d = c.diameter_mm if c.section == "rund" else c.outer_d_mm
        if not d:
            ax.text(0.5, 0.5, "Durchmesser fehlt", ha="center", va="center", transform=ax.transAxes, color="#5f6368")
            return
        L0 = r.l0 or 5 * d
        l1 = sh.get("l1") or L0 * 1.2
        D2 = sh.get("b2") or d * 1.6
        l3 = sh.get("l3") or l1 + 4 * d
        grip = (l3 - l1) / 2
        pts = [(0, -D2 / 2), (grip * 0.8, -D2 / 2), (grip, -d / 2), (grip + l1, -d / 2), (l3 - grip * 0.8, -D2 / 2),
               (l3, -D2 / 2), (l3, D2 / 2), (l3 - grip * 0.8, D2 / 2), (grip + l1, d / 2), (grip, d / 2),
               (grip * 0.8, D2 / 2), (0, D2 / 2)]
        ax.add_patch(Polygon(pts, closed=True, fc=col, ec=edge, lw=1.5))
        ax.plot([0, l3], [0, 0], "-.", color="#9aa0a6", lw=0.7)
        mid = l3 / 2
        _dim(ax, mid - L0 / 2, mid + L0 / 2, -D2 / 2 - D2 * 0.35, f"L₀ = {fmt(L0, 1)}")
        _vdim(ax, mid, -d / 2, d / 2, f"{'d' if c.section == 'rund' else 'D'} = {fmt(d, 2)}")
        if c.section == "rohr" and c.wall_mm:
            inner = d - 2 * c.wall_mm
            ax.add_patch(Rectangle((grip, -inner / 2), l1, inner, fc="white", ec=edge, lw=0.8, ls="--"))
        ax.set_xlim(-l3 * 0.05, l3 * 1.05)
        ax.set_ylim(-D2 * 1.1, D2 * 0.9)
        return
    b = c.width_mm
    if not b:
        ax.text(0.5, 0.5, "b = ?", ha="center", va="center", transform=ax.transAxes, color="#5f6368")
        return
    L0 = r.l0 or b * 5
    l1 = sh.get("l1")
    b2 = sh.get("b2")
    l3 = sh.get("l3") or max(L0 * 1.5, L0 + 4 * b)
    if l1 and b2 and b2 > b:  # Schulterstab
        rr = sh.get("r") or (b2 - b)
        trans = min((l3 - l1) / 2 * 0.55, max(rr * 0.6, (b2 - b)))
        g0 = (l3 - l1) / 2 - trans
        xs = np.linspace(0, 1, 20)
        curve = (1 - np.cos(np.pi * xs)) / 2
        top = [(0, b2 / 2), (g0, b2 / 2)] + [(g0 + trans * u, b2 / 2 - (b2 - b) / 2 * v) for u, v in zip(xs, curve)]
        top += [(l3 - g0 - trans + trans * u, b / 2 + (b2 - b) / 2 * v) for u, v in zip(xs, curve)] + [(l3, b2 / 2)]
        pts = top + [(x, -y) for x, y in reversed(top)]
        H = b2
    else:  # Streifen
        pts = [(0, -b / 2), (l3, -b / 2), (l3, b / 2), (0, b / 2)]
        H = b
        l1 = None
    ax.add_patch(Polygon(pts, closed=True, fc=col, ec=edge, lw=1.5))
    mid = l3 / 2
    ax.plot([mid - L0 / 2] * 2, [-b / 2, b / 2], color="#d93025", lw=1)
    ax.plot([mid + L0 / 2] * 2, [-b / 2, b / 2], color="#d93025", lw=1)
    _dim(ax, mid - L0 / 2, mid + L0 / 2, -H / 2 - H * 0.35, f"L₀ = {fmt(L0, 1)}", color="#d93025")
    _dim(ax, 0, l3, H / 2 + H * 0.35, f"l₃ = {fmt(l3, 0)}" + (" (schem.)" if not sh.get("l3") else ""))
    _vdim(ax, mid + L0 / 2 + l3 * 0.04, -b / 2, b / 2, f"b = {fmt(b, 2)}")
    if b2 and b2 > b:
        _vdim(ax, l3 * 0.03, -b2 / 2, b2 / 2, f"{fmt(b2, 1)}", left=True)
    ax.set_xlim(-l3 * (0.16 if (b2 and b2 > b) else 0.05), l3 * 1.12)
    ax.set_ylim(-H * 1.2, H * 1.2)
    if c.thickness_mm:
        ax.text(l3 * 1.0, -H * 1.05, f"Dicke {fmt(c.thickness_mm, 2, 'mm')}", ha="right", fontsize=8, color="#3c4043")


def _dim(ax, x0, x1, y, text, color="#3c4043"):
    ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", color=color, lw=0.9))
    ax.text((x0 + x1) / 2, y, text, ha="center", va="bottom", fontsize=8, color=color,
            bbox=dict(fc="white", ec="none", pad=0.5))


def _vdim(ax, x, y0, y1, text, left=False):
    ax.annotate("", (x, y0), (x, y1), arrowprops=dict(arrowstyle="<->", color="#3c4043", lw=0.9))
    ax.annotate(text, (x, (y0 + y1) / 2), xytext=(-4 if left else 4, 0), textcoords="offset points",
                ha="right" if left else "left", va="center", fontsize=8, color="#3c4043")


def kpi_tile(ax, label: str, value: str, sub: str = "", color: str = "#1a73e8", tag: str = ""):
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.02, 0.04), 0.96, 0.92, boxstyle="round,pad=0,rounding_size=0.06",
                                transform=ax.transAxes, fc="#f8f9fa", ec="#dadce0", lw=0.8))
    ax.add_patch(Rectangle((0.02, 0.04), 0.035, 0.92, transform=ax.transAxes, fc=color, ec="none"))
    ax.text(0.1, 0.76, label, transform=ax.transAxes, fontsize=8, color="#5f6368", va="center")
    ax.text(0.1, 0.44, value, transform=ax.transAxes, fontsize=15, fontweight="bold", color="#202124", va="center")
    if sub:
        ax.text(0.1, 0.16, sub, transform=ax.transAxes, fontsize=7.5, color="#5f6368", va="center")
    if tag:
        ax.text(0.95, 0.76, tag, transform=ax.transAxes, fontsize=7, color="#8a4b00", ha="right", va="center",
                bbox=dict(boxstyle="round,pad=0.25", fc="#fff4e0", ec="none"))


# --------------------------------------------------------------------------- Vergleich mehrerer Messungen
def overlay_time(results: list[Result], ax, options=None):
    for i, r in enumerate(results):
        c = FILE_COLORS[i % len(FILE_COLORS)]
        f = _y_factor(r, options)                  # jede Messung mit ihrem eigenen Querschnitt
        ax.plot(r.t, r.y * f, "-", color=c, lw=1.8, label=r.name)
        ax.plot(r.t[r.imax], r.y[r.imax] * f, "o", color=c, ms=7)
        ax.annotate(val_text(r, r.y[r.imax], _nd(r), options), (r.t[r.imax], r.y[r.imax] * f), textcoords="offset points",
                    xytext=(-6, 8), ha="right", fontsize=8.5, color=c, fontweight="bold")
    r0 = results[0]
    ax.set_xlabel("Zeit t [s]")
    ax.set_ylabel(_ylabel(r0, options))
    ax.set_ylim(0, max(r.y.max() * _y_factor(r, options) for r in results) * 1.15)
    ax.set_xlim(0, max(r.t[-1] for r in results) * 1.02)
    ax.legend(loc="lower right", fontsize=8.5)
    _comma(ax)
    if len({r.a0 for r in results}) == 1:          # eine rechte Achse gilt nur für einen gemeinsamen Querschnitt
        _second_y(ax, r0, options, "Kraft |F| [N]")


def overlay_strain(results: list[Result], ax):
    for i, r in enumerate(results):
        if r.strain is None or r.mode != "Spannung":
            continue
        x, y = measured_strain_curve(r)
        ax.plot(x, y, "-", color=FILE_COLORS[i % len(FILE_COLORS)], lw=1.8, label=r.name)
    ax.set_xlabel("Dehnung ε [%] (scheinbar)")
    ax.set_ylabel("Spannung σ [MPa]")
    ax.set_ylim(bottom=0)
    ax.set_xlim(left=0)
    ax.legend(loc="lower right", fontsize=8.5)
    _comma(ax)


def grouped_kpis(results: list[Result], ax):
    keys = [("Fliessbeginn", lambda r: r.kv["yield"]["y"] if r.kv["yield"] else None),
            ("Maximum", lambda r: r.y[r.imax]),
            ("vor Bruch", lambda r: r.kv["break"]["y"] if r.kv["break"] else None),
            ("Plateau", lambda r: r.kv["plateau"]["mittel"])]
    n = len(results)
    w = 0.8 / n
    x = np.arange(len(keys))
    for i, r in enumerate(results):
        vals = [fn(r) or 0 for _, fn in keys]
        bars = ax.bar(x - 0.4 + w / 2 + i * w, vals, w, color=FILE_COLORS[i % len(FILE_COLORS)], label=r.name)
        for b, v in zip(bars, vals):
            if v:
                ax.annotate(fmt(v, _nd(r)), (b.get_x() + b.get_width() / 2, v), textcoords="offset points",
                            xytext=(0, 2), ha="center", fontsize=7.5)
    ax.set_xticks(x)
    ax.set_xticklabels([k for k, _ in keys], fontsize=8)
    ax.set_ylabel(_ylabel(results[0]))
    ax.grid(axis="x", visible=False)
    top = max(r.y[r.imax] for r in results)
    ncol = 1 if any(len(r.name) > 16 for r in results) else 2
    ax.set_ylim(0, top * (1.2 + 0.1 * -(-n // ncol)))
    ax.legend(loc="upper left", fontsize=7.5, ncol=ncol, framealpha=0.95)
    ax.yaxis.set_major_formatter(FuncFormatter(_cf))


# --------------------------------------------------------------------------- 5 Lastspitzen (fortschreitendes Versagen)
PEAK_COLOR = "#7b1fa2"
FIT_COLORS = {"line": "#1a73e8", "exp": "#e8710a"}
FIT_NAMES = {"de": {"line": "Gerade y = a + b·x", "exp": "Exponentialfunktion y = a·exp(b·x)"},
             "en": {"line": "Line y = a + b·x", "exp": "Exponential y = a·exp(b·x)"}}


def has_peaks(r: Result) -> bool:
    pk = r.kv.get("peaks")
    return bool(pk and pk.get("progressive"))


def peak_x_label(pk: dict, lang: str = "de") -> str:
    lab = pk["x_label_en"] if lang == "en" else pk["x_label"]
    app = (" (apparent)" if lang == "en" else " (scheinbar)") if pk.get("x_apparent") else ""
    return f"{lab} [{pk['x_unit']}]{app}"


def peaks_curve(r: Result, ax, lang: str = "de"):
    """Verlauf mit nummerierten Lastspitzen, ihren Tälern und der besseren Ausgleichskurve der Spitzenlasten."""
    pk = r.kv["peaks"]
    en = lang == "en"
    ax.plot(r.t, r.y, "-", color="#5f6368", lw=1.1, label="Measured curve" if en else "Messkurve")
    pts = pk["list"]
    _part(ax.plot([e["t"] for e in pts], [e["y"] for e in pts], "o", ms=5, color=PEAK_COLOR, zorder=5,
                  label=(f"Load peaks (drop ≥ {fmt(pk['delta'], 2, r.unit)} after each)" if en else
                         f"Lastspitzen (je Abfall ≥ {fmt(pk['delta'], 2, r.unit)} danach)")), "spitzen")
    _part(ax.plot([e["valley_t"] for e in pts], [e["valley_y"] for e in pts], "v", ms=4, color="#9aa0a6", zorder=4,
                  label="Valleys" if en else "Täler"), "taeler")
    for e in pts:
        _part(ax.annotate(str(e["nr"]), (e["t"], e["y"]), textcoords="offset points", xytext=(0, 5), ha="center",
                          fontsize=7, color=PEAK_COLOR, fontweight="bold"), "spitzen")
    fit = pk.get("fit") or {}
    best, cv = fit.get("best"), fit.get("curve") or {}
    if best and best in cv:
        _part(ax.plot(cv["t"], cv[best], "--", color=FIT_COLORS[best], lw=1.6,
                      label=("Envelope: " if en else "Hüllkurve: ") + FIT_NAMES[lang if lang in FIT_NAMES else "de"][best]),
              "huellkurve")
    ax.set_xlabel("Time t [s]" if en else "Zeit t [s]")
    ax.set_ylabel(("Stress σ [MPa]" if r.mode == "Spannung" else "Force |F| [N]") if en else _ylabel(r))
    ax.set_xlim(0, r.t[-1] * 1.02)
    ax.set_ylim(0, r.y.max() * 1.15)
    ax.legend(loc="best", fontsize=8, framealpha=0.9, frameon=True, edgecolor="none")
    _comma(ax)


def _explain(ax, text: str, **info):
    """labstyle.explain, when the SDK is on the path (the module also runs without it)."""
    try:
        from labstyle import explain
    except ImportError:
        return
    explain(ax, text, **info)


def _tex(v: float, nd: int, en: bool = False) -> str:
    s = f"{v:.{nd}f}"
    return s if en else s.replace(".", "{,}")


def _r2_explain(d: dict, name: str, en: bool) -> dict:
    """The R² of a fit drawn in the chart. It is calculated from the points the chart uses, so with points left out it
    differs from the catalogue value of the whole series."""
    r2, sse, n = d.get("r2"), d.get("sse"), d.get("n")
    eq = r"R^2 = 1 - \frac{\sum_j (y_j - \hat{y}_j)^2}{\sum_j (y_j - \bar{y})^2}"
    if r2 is None or sse is None or not math.isfinite(sse) or r2 >= 1:
        eqn = rf"R^2 = {_tex(r2, 4, en)},\quad n = {n}" if r2 is not None else ""
    else:
        eqn = rf"R^2 = 1 - \frac{{{_tex(sse, 4, en)}}}{{{_tex(sse / (1 - r2), 4, en)}}} = {_tex(r2, 4, en)},\quad n = {n}"
    label = f"{name}: R²" + (" of the plotted peaks" if en else " der gezeichneten Spitzen")
    return {"eq": eq, "eqn": eqn, "label": label}


def peaks_fit_chart(r: Result, ax, lang: str = "de"):
    """Spitzenlast über der Verlängerung bei der Spitze mit beiden Ausgleichskurven; die bessere kräftig."""
    pk = r.kv["peaks"]
    en = lang == "en"
    names = FIT_NAMES[lang if lang in FIT_NAMES else "de"]
    fit = pk.get("fit") or {}
    cv = fit.get("curve") or {}
    for m in ("line", "exp"):
        d = fit.get(m)
        if not (d and d.get("ok") and m in cv):
            continue
        b = fit.get("best") == m
        lab = f"{names[m]}, R² = {fmt(d['r2'], 4)}" + ((" (better)" if en else " (besser)") if b else "")
        _explain(ax, lab, **_r2_explain(d, names[m], en))
        ax.plot(cv["x"], cv[m], "-" if b else "--", color=FIT_COLORS[m], lw=2.2 if b else 1.2, label=lab,
                zorder=4 if b else 3)
    inc = [e for e in pk["list"] if not e.get("excluded")]
    exc = [e for e in pk["list"] if e.get("excluded")]
    ax.plot([e["x"] for e in inc], [e["y"] for e in inc], "o", ms=6, color=PEAK_COLOR, zorder=5,
            label="Peak loads" if en else "Spitzenlasten")
    if exc:
        ax.plot([e["x"] for e in exc], [e["y"] for e in exc], "o", ms=6, mfc="none", color=PEAK_COLOR, zorder=5,
                label="excluded from the fit" if en else "nicht im Ausgleich")
    for e in pk["list"]:
        ax.annotate(str(e["nr"]), (e["x"], e["y"]), textcoords="offset points", xytext=(5, 3), fontsize=7,
                    color=PEAK_COLOR)
    ax.set_xlabel(peak_x_label(pk, lang))
    sym = "σ" if r.mode == "Spannung" else "|F|"
    ax.set_ylabel((f"Peak load {sym} [{r.unit}]") if en else f"Spitzenlast {sym} [{r.unit}]")
    ax.set_ylim(0, max(e["y"] for e in pk["list"]) * 1.2)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=7.5)
    _comma(ax)


def chart5(r: Result, ax=None, title: bool = True):
    """Bilddatei: Lastspitzen (oben Verlauf, unten Spitzenlasten mit Ausgleich); None ohne fortschreitendes Versagen."""
    if not has_peaks(r):
        return None
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 8.4), gridspec_kw={"height_ratios": [3, 2.4]})
    peaks_curve(r, a1)
    peaks_fit_chart(r, a2)
    if title:
        a1.set_title("Lastspitzen (fortschreitendes Versagen)")
    fig.tight_layout()
    try:
        from labstyle import spread_labels
        spread_labels(fig)                  # Nummern dicht liegender Spitzen auseinander
    except ImportError:                     # Bilddateien ohne SDK: Nummern bleiben, wo sie sind
        pass
    return fig


# --------------------------------------------------------------------------- Diagramme nach Wahl (Bericht: Anpassen)
# Jede Ebene ist ein Teil der Abbildung (labcompose): gezeichnet wird immer alles, sichtbar ist, was eingeschaltet ist.
# So behalten die Elemente ihre Schlüssel, und eine gespeicherte Gestaltung bleibt beim Umschalten erhalten.
CURVE_DEFAULT = {
    "verlauf": {"phasen", "fliessbeginn", "fliessbeginn.wert", "maximum", "maximum.wert", "bruch", "bruch.wert"},
    "lastspitzen": {"kurve", "spitzen", "spitzen.nr", "taeler", "huellkurve"},
}
FIT_DEFAULT = {"punkte", "punkte.nr", "ausgeschlossen", "gerade", "exp"}
PEAK_METRICS = {
    "drop_y": ("Abfall Spitze zum Tal", "Drop from peak to valley"), "drop_pct": ("Abfall in Prozent", "Drop in percent"),
    "dauer": ("Dauer des Abfalls", "Duration of the drop"), "ratio": ("Verhältnis zur vorigen Spitze", "Ratio to the previous peak"),
    "k_N_s": ("Anstieg vor der Spitze", "Rise before the peak"), "W_J": ("Arbeit bis zur Spitze", "Work up to the peak"),
}


def _put(arts, pid: str, on: bool, stable: bool = True):
    """Artists als Ebene ``pid`` markieren. Eine ausgeschaltete Ebene verschwindet ganz, damit sie weder die Achsen noch
    die Platzwahl der Legende beeinflusst. stable=False: Teil aus älteren Fassungen, dessen Elementschlüssel in
    gespeicherten Varianten stehen können; er bleibt als leeres, unsichtbares Element und hält so die Nummerierung."""
    _part(arts, pid)
    todo = [arts]
    while todo:
        a = todo.pop()
        if isinstance(a, (list, tuple)):
            todo.extend(a)
        elif a is not None:
            if stable:
                a._labstable = True
            if on:
                continue
            if stable:
                a.remove()
            else:
                a.set_visible(False)
                if isinstance(a, Line2D):
                    a.set_data([], [])
    return arts


def _shown_legend(ax, **kw):
    """Legende nur aus dem, was sichtbar ist."""
    pairs = [(h, l) for h, l in zip(*ax.get_legend_handles_labels()) if h.get_visible()]
    if pairs:
        ax.legend([p[0] for p in pairs], [p[1] for p in pairs], **kw)


def curve_axes(r: Result) -> list[str]:
    """Welche x-Achsen diese Messung erlaubt."""
    out = ["t"]
    if r.strain is not None and len(r.strain) == len(r.t):
        out.append("strain")
    if r.config.speed_mm_min:
        out.append("weg")
    return out


def _curve_x(r: Result, which: str, lang: str):
    """(x je Messpunkt, Achsenbeschriftung, Einheit, Nachkommastellen)."""
    if which == "strain" and "strain" in curve_axes(r):
        app = "" if r.config.displacement_source == "probe" else " (scheinbar)"
        return np.asarray(r.strain, float) * 100.0, f"Dehnung ε [%]{app}", "%", 2
    if which == "weg" and r.config.speed_mm_min:
        lab = "Crosshead travel v·(t − t₀) [mm]" if lang == "en" else "Traversenweg v·(t − t₀) [mm]"
        return (r.config.speed_mm_min / 60.0) * (r.t - r.t0), lab, "mm", 2
    return r.t, "Zeit t [s]", "s", 1


def fit_points(r: Result, options=None) -> tuple[dict, set]:
    """Der Ausgleich der Lastspitzen für eine Abbildung und die Nummern, die nicht in ihm sind. Sind in der Abbildung
    andere Punkte ausgelassen als im Modul, wird er ohne sie neu gerechnet."""
    pk = r.kv["peaks"]
    fit = pk.get("fit") or {}
    now = {int(e) for e in fit.get("excluded") or []}
    want = (options or {}).get("ohne")
    if want is None:
        return fit, now
    out = {int(v) for v in str(want).split(",") if v.strip().isdigit()}
    if out == now:
        return fit, now
    new = peaks_mod.fit_peaks([e["x"] for e in pk["list"]], [e["y"] for e in pk["list"]], pk["unit"], pk["x_unit"], sorted(out))
    cv = new.get("curve")
    if cv:
        cv["t"] = [pk["x_origin"] + xx / pk["x_factor"] for xx in cv["x"]]
    return new, set(new["excluded"])


def curve_stats(r: Result, lang: str = "de", options=None, peak_fit=None) -> dict:
    """Kennzahlen, die als Zeile in die Legende können: {Teil: Text}. ``peak_fit``: der Ausgleich dieser Abbildung."""
    en = lang == "en"
    nd = _nd(r)
    shown = _legend_opts(options)                # die Zeilen stehen in der Legende
    out = {"k.max": f"{'Rm' if r.mode == 'Spannung' else 'Fmax'} = {val_text(r, float(r.y[r.imax]), nd, shown)}"}
    lf = r.kv.get("fit") or {}
    if lf.get("k") is not None:
        out["k.linear"] = (f"{'Slope' if en else 'Steigung'} k = {val_text(r, lf['k'], 3, shown, '/s')}"
                           + (f", R² = {fmt(lf['r2'], 4)}" if lf.get("r2") is not None else ""))
    if not has_peaks(r):
        return out
    pk = r.kv["peaks"]
    pts = pk["list"]

    def mean(key):
        v = [e[key] for e in pts if e.get(key) is not None]
        return float(np.mean(v)) if v else None
    out["k.n"] = f"n = {pk['n']} " + ("load peaks" if en else "Lastspitzen")
    ndrop = 2 if pk["delta"] < 1 else 1
    if mean("drop_y") is not None:
        pct_txt = f" ({fmt(mean('drop_pct'), 1, '%')})" if mean("drop_pct") is not None else ""
        out["k.abfall"] = f"Ø {'drop peak to valley' if en else 'Abfall Spitze zum Tal'}: {val_text(r, mean('drop_y'), ndrop, shown)}{pct_txt}"
    out["k.delta"] = f"{'Minimum drop' if en else 'Mindestabfall'} Δ = {val_text(r, pk['delta'], ndrop, shown)}"
    if mean("dauer") is not None:
        out["k.dauer"] = f"Ø {'duration of the drop' if en else 'Dauer des Abfalls'}: {fmt(mean('dauer'), 1, 's')}"
    if mean("ratio") is not None:
        out["k.ratio"] = f"Ø Fᵢ/Fᵢ₋₁ = {fmt(mean('ratio'), 3)}"
    if mean("k_N_s") is not None:
        out["k.anstieg"] = f"Ø {'rise before the peak' if en else 'Anstieg vor der Spitze'}: {fmt(mean('k_N_s'), 3, 'N/s')}"
    work = [e["W_J"] for e in pts if e.get("W_J") is not None]
    if work:
        out["k.arbeit"] = f"Σ W = {fmt(float(np.sum(work)), 3, 'J')}"
    fit = peak_fit if peak_fit is not None else (pk.get("fit") or {})
    for m in ("line", "exp"):
        d = fit.get(m) or {}
        if d.get("ok"):
            f = _y_factor(r, options)              # die Gleichung gilt in der Einheit der Achse
            eq = (f"y = {fmt(d['a'] * f, 3)} {'−' if d['b'] < 0 else '+'} {fmt(abs(d['b']) * f, 4)}·x" if m == "line"
                  else f"y = {fmt(d['a'] * f, 3)}·exp({fmt(d['b'], 4)}·x)")
            name = FIT_NAMES["en" if en else "de"][m].split(" y")[0]
            out[f"k.gl.{m}"] = f"{name}: {eq}, R² = {fmt(d['r2'], 4)}"
    return out


def curve_figure(r: Result, ax, lang: str = "de", show=None, options=None, base: str = "verlauf"):
    """Verlauf mit allen Ebenen; ``base`` ist die Abbildung, deren Grundeinstellung gilt."""
    en = lang == "en"
    show = set(CURVE_DEFAULT[base] if show is None else show)
    which = (options or {}).get("x", "t")
    X, xlabel, xunit, xnd = _curve_x(r, which, lang)
    t, y = r.t, r.y
    at = lambda tt: np.interp(tt, t, X)          # noqa: E731
    nd = _nd(r)
    uv = lambda v, digits=nd: val_text(r, v, digits, options)      # noqa: E731
    lv = lambda v, digits=nd: val_text(r, v, digits, _legend_opts(options))    # noqa: E731  (Werte in der Legende)
    ph = r.phases[:len(t)]
    peak_fit, left_out = fit_points(r, options) if has_peaks(r) else ({}, set())

    def on(p):
        return p in show

    # Messkurve und Phasen
    _put(ax.plot(X, y, "-", color="#5f6368", lw=1.1, label="Measured curve" if en else "Messkurve"), "kurve", on("kurve"),
         base != "lastspitzen")
    for code in PHASE_ORDER:
        idx = np.where(ph == code)[0]
        if not len(idx):
            continue
        lo, hi = idx[0], min(idx[-1] + 1, len(t) - 1)
        _put(ax.plot(X[lo:hi + 1], y[lo:hi + 1], color=PHASE_COLORS[code], lw=1.8, label=_phase_label(code)), "phasen",
             on("phasen"), base != "verlauf")
        _put(ax.axvspan(X[lo], X[hi], color=PHASE_COLORS[code], alpha=0.10, lw=0), "phasenband", on("phasenband"))
        _put(ax.plot([], [], "s", ms=7, color=PHASE_COLORS[code], alpha=0.35, label=f"{_phase_label(code)} ({'area' if en else 'Bereich'})"),
             "phasenband", on("phasenband") and not on("phasen"))

    # linearer Abschnitt
    lf = r.fit
    _put(ax.axvspan(X[lf.lo], X[lf.hi], color=PHASE_COLORS[1], alpha=0.14, lw=0,
                    label=f"{'Fit window' if en else 'Fitfenster'}, n = {lf.n}"), "fitfenster", on("fitfenster"))
    top = float(y.max()) * 1.08
    t_end = min(float(t[-1]), (top - lf.q) / lf.k) if lf.k > 0 else float(t[-1])
    tt = np.array([max(r.t0, float(t[0])), t_end])
    _put(ax.plot(at(tt), lf.k * tt + lf.q, "--", color="#c5221f", lw=1.4,
                 label=f"{'Line from the fit window' if en else 'Ausgleichsgerade'}, {_sym(r, options)} = "
                       f"{fmt(lf.k * _y_factor(r, options), 3)}·t "
                       f"{'−' if lf.q < 0 else '+'} {fmt(abs(lf.q) * _y_factor(r, options), 2)}"), "ausgleich", on("ausgleich"))
    if not on("kurve") and not on("phasen") and not on("phasenband"):
        ax.plot([], [])                          # nichts von der Kurve gewählt: leere Achsen bleiben gültig

    # Lastspitzen
    if has_peaks(r):
        pk = r.kv["peaks"]
        pts = pk["list"]
        px = [float(X[e["idx"]]) for e in pts]
        py = [e["y"] for e in pts]
        vx = [float(at(e["valley_t"])) for e in pts]
        vy = [e["valley_y"] for e in pts]
        _put(ax.plot(px, py, "o", ms=5, color=PEAK_COLOR, zorder=5,
                     label=(f"Load peaks (drop ≥ {lv(pk['delta'], 2)} after each)" if en else
                            f"Lastspitzen (je Abfall ≥ {lv(pk['delta'], 2)} danach)")), "spitzen", on("spitzen"),
             base != "lastspitzen")
        _put(ax.plot(vx, vy, "v", ms=4, color="#9aa0a6", zorder=4, label="Valleys" if en else "Täler"), "taeler",
             on("taeler"), base != "lastspitzen")
        for e, x_, y_ in zip(pts, px, py):
            _put(ax.annotate(str(e["nr"]), (x_, y_), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=7,
                             color=PEAK_COLOR, fontweight="bold"), "spitzen.nr", on("spitzen") and on("spitzen.nr"),
                 base != "lastspitzen")
            _put(ax.annotate(uv(y_), (x_, y_), textcoords="offset points", xytext=(0, 13 if on("spitzen.nr") else 5), ha="center",
                             fontsize=6.5, color=PEAK_COLOR), "spitzen.wert",
                 on("spitzen") and on("spitzen.wert") and not (e["idx"] == r.imax and on("maximum") and on("maximum.wert")))
        segx, segy = [], []
        for a, b, c, d in zip(px, py, vx, vy):
            segx += [a, c, np.nan]
            segy += [b, d, np.nan]
        _put(ax.plot(segx, segy, "-", color=PEAK_COLOR, lw=0.9, alpha=0.7, zorder=3,
                     label="Drop from peak to valley" if en else "Abfall Spitze zum Tal"), "abfaelle", on("abfaelle"))
        best, cv = peak_fit.get("best"), peak_fit.get("curve") or {}
        names = FIT_NAMES["en" if en else "de"]
        if best and best in cv:
            cx = at(np.asarray(cv["t"], float))
            _put(ax.plot(cx, cv[best], "--", color=FIT_COLORS[best], lw=1.6,
                         label=("Envelope: " if en else "Hüllkurve: ") + names[best]), "huellkurve", on("huellkurve"),
                 base != "lastspitzen")
            other = "exp" if best == "line" else "line"
            if other in cv:
                _put(ax.plot(cx, cv[other], ":", color=FIT_COLORS[other], lw=1.3,
                             label=("Other model: " if en else "Anderes Modell: ") + names[other]), "huelle2", on("huelle2"))

    # Marken
    marks = []
    if r.yield_idx is not None:
        marks.append(("yield", "fliessbeginn", r.yield_idx, f"Fliessbeginn ({fmt(r.config.yield_threshold * 100, 1)} %)"))
    marks.append(("max", "maximum", r.imax, "Maximum"))
    if r.break_idx is not None:
        marks.append(("break", "bruch", r.break_idx, "Bruch"))
    offsets = {"yield": ((8, 10), "left"), "max": ((-12, 10), "right"), "break": ((-12, -28), "right")}
    legacy = base != "verlauf"
    # Result disclosure: which catalogue value (report_values / bundle._values) a mark shows, in the unit it is shown in
    st = r.mode == "Spannung"
    y_keys = {"MPa": {"yield": "yield", "max": "Rm", "break": "break"}, "N": {"yield": "yieldF", "max": "Fmax", "break": "breakF"}}
    x_keys = {"s": {"yield": "yieldt", "max": "tmax", "break": "breakt"}, "mm": {"yield": "yieldx", "max": "maxx", "break": "breakx"},
              "%": {"yield": "yieldeps"}}

    def y_key(mark, opts):
        want = unit_choice(r, opts)
        if not st:
            return {"yield": "yield", "max": "Fmax", "break": "break"}[mark]
        return y_keys.get(want, {}).get(mark)              # "beide": two numbers in one text, the window matches instead
    for key, part, i, lab in marks:
        _put(ax.plot(X[i], y[i], "o", ms=8, color=MARK[key], zorder=6, label=f"{lab}: {lv(y[i])}"), part, on(part), legacy)
        off, ha = offsets[key]
        _put(ax.annotate(f"{uv(y[i])}\n{fmt(float(X[i]), xnd, xunit)}", (X[i], y[i]), textcoords="offset points",
                         xytext=off, ha=ha, fontsize=9, color=MARK[key], fontweight="bold"),
             part + ".wert", on(part) and on(part + ".wert"), legacy)
        _explain(ax, f"{lab}: {lv(y[i])}", key=y_key(key, _legend_opts(options)))
        _explain(ax, uv(y[i]), key=y_key(key, options))
        _explain(ax, fmt(float(X[i]), xnd, xunit), key=x_keys.get(xunit, {}).get(key))
    ymax = float(y[r.imax])
    _put(ax.axhline(ymax, color=MARK["max"], ls=":", lw=0.9,
                    label=f"{'Rm' if r.mode == 'Spannung' else 'Fmax'}: {lv(ymax)}"), "linie.max", on("linie.max"))
    _explain(ax, f"{'Rm' if st else 'Fmax'}: {lv(ymax)}", key=y_key("max", _legend_opts(options)))
    plateau = (r.kv.get("plateau") or {}).get("mittel")
    if plateau:
        _put(ax.axhline(plateau, color="#5f6368", ls="-.", lw=0.9,
                        label=f"{'Plateau (mean)' if en else 'Plateau (Mittel)'}: {lv(plateau)}"), "linie.plateau",
             on("linie.plateau"))

    # Kennzahlen als Zeilen der Legende
    for part, text in curve_stats(r, lang, options, peak_fit if has_peaks(r) else None).items():
        _put(ax.plot([], [], " ", label=text), part, on(part))

    # Spitzen, die nicht in der gezeigten Hüllkurve sind: hohl (zuletzt gezeichnet, die Schlüssel der Linien davor bleiben)
    with_envelope = has_peaks(r) and on("spitzen") and on("huellkurve") and bool(peak_fit.get("best"))
    if with_envelope:
        out = [e for e in r.kv["peaks"]["list"] if e["nr"] in left_out]
        if out:
            ax.plot([float(X[e["idx"]]) for e in out], [e["y"] for e in out], "o", ms=5, mfc="white", mec=PEAK_COLOR, zorder=5.5)

    ax.set_xlabel(xlabel)
    ax.set_ylabel(("Stress σ [MPa]" if _y_unit(r, options) == "MPa" else "Force |F| [N]") if en else _ylabel(r, options))
    ax.set_xlim(0, float(np.nanmax(X)) * 1.02)
    ax.set_ylim(0, float(y.max()) * 1.15)
    if base == "verlauf":
        _shown_legend(ax, loc="best", fontsize=8.5, ncol=2)
    else:
        _shown_legend(ax, loc="best", fontsize=8, framealpha=0.9, frameon=True, edgecolor="none")
    _comma(ax)
    _finish_y(ax, r, options, "Force |F| [N]" if en else "Kraft |F| [N]")
    if with_envelope:                            # in der Vorschau anklickbar
        f = _y_factor(r, options)
        ax._lab_points = {"option": "ohne", "points": [(e["nr"], float(X[e["idx"]]), e["y"] * f) for e in r.kv["peaks"]["list"]]}


def peaks_fit_figure(r: Result, ax, lang: str = "de", show=None, options=None):
    """Spitzenlast über der Verlängerung bei der Spitze; jede Ausgleichsfunktion und jede Zahl einzeln wählbar."""
    pk = r.kv["peaks"]
    en = lang == "en"
    show = set(FIT_DEFAULT if show is None else show)
    names = FIT_NAMES["en" if en else "de"]
    fit, left_out = fit_points(r, options)
    cv = fit.get("curve") or {}
    # die Hohlpunkte sind ein eigener Teil nur, wenn schon das Modul Spitzen auslässt; sonst immer zu sehen
    out_on = "ausgeschlossen" in show or not any(e.get("excluded") for e in pk["list"])
    part = {"line": "gerade", "exp": "exp"}
    for m in ("line", "exp"):
        d = fit.get(m)
        if not (d and d.get("ok") and m in cv):
            continue
        b = fit.get("best") == m
        lab = f"{names[m]}, R² = {fmt(d['r2'], 4)}" + ((" (better)" if en else " (besser)") if b else "")
        _explain(ax, lab, **_r2_explain(d, names[m], en))
        _put(ax.plot(cv["x"], cv[m], "-" if b else "--", color=FIT_COLORS[m], lw=2.2 if b else 1.2, label=lab,
                     zorder=4 if b else 3), part[m], part[m] in show)
    inc = [e for e in pk["list"] if e["nr"] not in left_out]
    exc = [e for e in pk["list"] if e["nr"] in left_out]
    _put(ax.plot([e["x"] for e in inc], [e["y"] for e in inc], "o", ms=6, color=PEAK_COLOR, zorder=5,
                 label="Peak loads" if en else "Spitzenlasten"), "punkte", "punkte" in show)
    if exc:
        _put(ax.plot([e["x"] for e in exc], [e["y"] for e in exc], "o", ms=6, mfc="none", color=PEAK_COLOR, zorder=5,
                     label="excluded from the fit" if en else "nicht im Ausgleich"), "ausgeschlossen", out_on)
    for e in pk["list"]:
        here = out_on if e["nr"] in left_out else "punkte" in show
        _put(ax.annotate(str(e["nr"]), (e["x"], e["y"]), textcoords="offset points", xytext=(5, 3), fontsize=7,
                         color=PEAK_COLOR), "punkte.nr", "punkte.nr" in show and here)
        _put(ax.annotate(val_text(r, e["y"], _nd(r), options), (e["x"], e["y"]), textcoords="offset points", xytext=(5, -9),
                         fontsize=6.5, color=PEAK_COLOR), "punkte.wert", "punkte.wert" in show and here)
    stats = curve_stats(r, lang, options, fit)
    for pid in ("k.n", "k.abfall", "k.delta", "k.ratio", "k.gl.line", "k.gl.exp"):
        if pid in stats:
            _put(ax.plot([], [], " ", label=stats[pid]), pid, pid in show)
    ax.set_xlabel(peak_x_label(pk, lang))
    unit = _y_unit(r, options)
    sym = "σ" if unit == "MPa" else "|F|"
    ax.set_ylabel((f"Peak load {sym} [{unit}]") if en else f"Spitzenlast {sym} [{unit}]")
    ax.set_ylim(0, max(e["y"] for e in pk["list"]) * 1.2)
    _shown_legend(ax, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=7.5)
    _comma(ax)
    _finish_y(ax, r, options, "Peak load |F| [N]" if en else "Spitzenlast |F| [N]")
    f = _y_factor(r, options)                    # in der Vorschau anklickbar
    ax._lab_points = {"option": "ohne", "points": [(e["nr"], e["x"], e["y"] * f) for e in pk["list"]]}


def peak_metrics(r: Result) -> list[str]:
    """Kennwerte je Spitze, die diese Messung hat."""
    pts = r.kv["peaks"]["list"]
    return [k for k in PEAK_METRICS if any(e.get(k) is not None for e in pts)]


def peak_values_chart(r: Result, ax, lang: str = "de", show=None, options=None):
    """Ein Kennwert je Lastspitze als Balken, mit Mittelwert."""
    en = lang == "en"
    show = {"balken", "mittel"} if show is None else set(show)
    have = peak_metrics(r)
    key = (options or {}).get("wert")
    key = key if key in have else have[0]
    unit = {"drop_y": r.unit, "drop_pct": "%", "dauer": "s", "ratio": "", "k_N_s": "N/s", "W_J": "J"}[key]
    nd = {"drop_y": 2, "drop_pct": 1, "dauer": 1, "ratio": 3, "k_N_s": 3, "W_J": 4}[key]
    pts = [e for e in r.kv["peaks"]["list"] if e.get(key) is not None]
    x = [e["nr"] for e in pts]
    v = [e[key] for e in pts]
    load = key == "drop_y"                       # nur der Abfall ist eine Last und folgt der gewählten Einheit
    changed = load and unit_choice(r, options) != r.unit
    f = _y_factor(r, options) if load else 1.0
    _put(ax.bar(x, [b * f for b in v], color=PEAK_COLOR, alpha=0.75, width=0.7), "balken", "balken" in show)
    m = float(np.mean(v))
    shown = _legend_opts(options)
    mean_text = val_text(r, m, nd, shown) if load and unit_choice(r, shown) != r.unit else fmt(m, nd, unit)
    _put(ax.axhline(m * f, color="#202124", ls="--", lw=1.1, label=f"{'Mean' if en else 'Mittelwert'}: {mean_text}"), "mittel",
         "mittel" in show)
    for a, b in zip(x, v):
        _put(ax.annotate(val_text(r, b, nd, options) if changed else fmt(b, nd), (a, b * f), textcoords="offset points", xytext=(0, 2),
                         ha="center", fontsize=6.5), "werte", "werte" in show)
    ax.set_xlabel("Load peak no." if en else "Lastspitze Nr.")
    name = PEAK_METRICS[key][1 if en else 0]
    y_unit = _y_unit(r, options) if load else unit
    ax.set_ylabel(f"{name} [{y_unit}]" if y_unit else name)
    ax.set_xticks(x)
    ax.tick_params(axis="x", labelsize=7)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(min(0, min(v) * f * 1.15), max(v) * f * 1.18 if max(v) > 0 else 1)
    _shown_legend(ax, loc="best", fontsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(_cf))
    if load:
        _second_y(ax, r, options, f"{name} [N]")


# --------------------------------------------------------------------------- Bilddateien
def build_figures(r: Result) -> list[tuple[int, str, object]]:
    titles = chart_titles(r) + ["Lastspitzen (fortschreitendes Versagen)"]
    figs = []
    for nr, fn in enumerate((chart1, chart2, chart3, chart4, chart5), start=1):
        fig = fn(r)
        if fig is not None:
            fig.tight_layout()
            figs.append((nr, titles[nr - 1], fig))
    return figs


def tidy(fig, page: bool = False) -> None:
    """Before an export is saved (G-3, G-4; CP-1): a legend over the data goes below the axis, value labels stay inside
    the plot and apart. ``page``: a fixed report page, where a legend below could run into the next plot, so a legend
    over data only looks for the best free spot. Without the SDK (labstyle) the figure stays as drawn."""
    try:
        import labstyle
    except ImportError:
        return
    if page:
        hit = {f["axes"] for f in labstyle.layout_faults(fig) if f["kind"] == "legend-over-data"}
        for i in hit:
            lg = fig.axes[i].get_legend()
            if lg is not None:
                lg.set_loc("best")
    else:
        labstyle.clear_legends(fig)
        labstyle.legends_below(fig)
    labstyle.fit_texts(fig)


def write_pngs(r: Result, folder: Path, dpi: int = 160) -> list[Path]:
    out = []
    for nr, title, fig in build_figures(r):
        p = folder / f"{r.name}_Diagramm_{nr}.png"
        tidy(fig)
        fig.savefig(p, dpi=dpi, bbox_inches="tight", pad_inches=0.15)  # Werkstoffschlüssel neben dem Diagramm
        plt.close(fig)
        out.append(p)
    return out
