"""Abbildungen für den Bericht (matplotlib, Agg). Jede Funktion nimmt das Ergebnis eines Werkzeugs (tools.py)."""
from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import labstyle  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

from . import corrcreep as CC  # noqa: E402
from . import fatigue as FT  # noqa: E402
from . import hardness as HD  # noqa: E402
from . import reliability as RL  # noqa: E402
from . import xrd as XR  # noqa: E402

COLORS =["#007b83", "#c2410c", "#4338ca", "#15803d", "#a21caf", "#b45309", "#0369a1", "#be123c"]
INK, MUTED, GRIDC = "#1f1d24", "#625d6b", "#e4e1ea"
SEL_COLOR = "#2f9e5b"          # gewählter Werkstoff (wie auf der Seite)
CLASS_COLORS = {"metall": "#0369a1", "keramik": "#b45309", "polymer": "#15803d", "elastomer": "#65a30d",
                "verbund": "#a21caf", "glas": "#0891b2", "faser": "#be123c", "naturstoff": "#854d0e",
                "schaum": "#64748b", "halbleiter": "#4338ca", "element": "#475569"}


def _de(lang):
    return lang == "de"


def _fmt(v, lang, nd=2):
    if v is None:
        return "–"
    s = f"{v:.{nd}f}"
    return s.replace(".", ",") if lang == "de" else s


def _ax(ax, xl=None, yl=None):
    if xl:
        ax.set_xlabel(xl, color=INK)
    if yl:
        ax.set_ylabel(yl, color=INK)
    ax.grid(True, color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8)


def _unit(u):
    return u.replace("^3", "³").replace("^2", "²").replace("^0.5", "^½") if u else u


def _lab(axis):
    u = _unit(axis.get("unit") or "")
    return f"{axis['label']} [{u}]" if u and u not in ("1", "") else axis["label"]


def _tag(fig, text):
    fig.text(0.995, 0.005, text, ha="right", va="bottom", fontsize=6.5, color=MUTED, style="italic")


# ----------------------------------------------------------------------------- Teile einer Abbildung (labcompose)
# show ist die Menge der eingeschalteten Teile, None = nichts gewählt (Grundbild). Was schon immer gezeichnet wurde, bleibt
# in seiner Reihenfolge und wird nur markiert (_put): das Ausblenden übernimmt labstyle, die Elementschlüssel bleiben.
# Neue Ebenen sind aus, solange sie nicht gewählt sind, und kommen dann mit labstyle.layer auf die Achsen.
def _on(show, pid: str) -> bool:
    return show is None or pid in show


def _extra(show, pid: str) -> bool:
    return show is not None and pid in show


def _put(arts, pid: str, show=None, parent: str = ""):
    """Bestehende Artists als Teil ``pid`` markieren; ohne ihren Elternteil sind sie unsichtbar."""
    labstyle.mark(arts, pid)
    if parent and show is not None and parent not in show:
        for a in arts if isinstance(arts, (list, tuple)) else [arts]:
            a.set_visible(False)
    return arts


def _rows(ax, show, rows) -> int:
    """Kennzahlen als Zeilen der Legende, nur solange sie gewählt sind: rows = [(Teil, Text)]."""
    n = 0
    for pid, text in rows:
        if text and _extra(show, pid):
            labstyle.layer(ax.plot([], [], " ", label=text), pid)
            n += 1
    return n


def _legend(ax, fontsize: float = 7, below=None, most: int = 7, **kw):
    """Legende, die keine Daten verdeckt: innen, solange sie wenige Einträge hat; mit mehr Einträgen (gewählte Teile
    und Kennzahlzeilen) unter der x-Achse, wo labstyle.legends_below sie in Spalten setzt und das Bild wachsen lässt."""
    hands = kw.get("handles")
    n = len(hands) if hands is not None else len(ax.get_legend_handles_labels()[0])
    if below is None:
        below = n > most
    if not below:
        return ax.legend(fontsize=fontsize, frameon=False, **kw)
    lg = ax.legend(fontsize=fontsize, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), borderaxespad=0,
                   **{k: v for k, v in kw.items() if k != "ncol"})
    lg._lab_below = 0                                          # so viele Spalten, wie unter die Achse passen
    lg.set_in_layout(False)                                    # tight_layout lässt die Achse ganz; das Bild wächst nach unten
    return lg


def _g(v, lang: str, nd: int = 3) -> str:
    """Zahl mit nd gültigen Stellen für Legenden: Dezimalzeichen der Sprache, echtes Minus, a·10ⁿ."""
    if v is None or not math.isfinite(float(v)):
        return "–"
    s = f"{float(v):.{nd}g}"
    if "e" in s:
        m, e = s.split("e")
        s = m + "·10" + str(int(e)).translate(str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"))
    return s.replace("-", "−").replace(".", "," if _de(lang) else ".")


def _signed(v, lang: str, nd: int = 4) -> str:
    """Summand einer Gleichung: "+ 1,2" bzw. "− 1,2"."""
    return ("+ " if v >= 0 else "− ") + _g(abs(v), lang, nd)


# ----------------------------------------------------------------------------- Punkte ausserhalb des Ausgleichs
# Die Wahl gilt für eine Abbildung (labcompose.points_option): sie rechnet mit dem Verfahren des Moduls neu, Tabellen und
# Kennwerte des Berichts bleiben beim Ausgleich über alle Punkte. Ohne Wahl läuft jede Abbildung wie zuvor.
OUT = "ohne"


def numbered(n: int) -> list[str]:
    return [str(k + 1) for k in range(n)]


def nr_names(nr: dict) -> list[str]:
    """Reflexe nach Nelson-Riley: ihre Indizes, solange diese eindeutig sind, sonst Nummern."""
    hkl = nr.get("hkl") or []
    return list(hkl) if len(hkl) == len(nr["x"]) and len(set(hkl)) == len(hkl) else numbered(len(nr["x"]))


def sn_names(pts: list) -> dict:
    """{Zeile: Nummer} in der Reihenfolge der Zeichnung: erst die Brüche, dann die Durchläufer."""
    order = [i for i, p in enumerate(pts) if not p["runout"]] + [i for i, p in enumerate(pts) if p["runout"]]
    return {i: str(k + 1) for k, i in enumerate(order)}


def norton_names(pts: list) -> dict:
    """{Zeile: Nummer} in der Reihenfolge der Zeichnung: nach Temperatur, darin nach Zeilen."""
    return {i: str(k + 1) for k, i in enumerate(sorted(range(len(pts)), key=lambda j: pts[j]["T"]))}


def _left_out(names, options, show=None, needs: str = "") -> set:
    """Die Punkte, die diese Abbildung nicht im Ausgleich hat. Ohne die Ausgleichslinie (``needs``) wirkt die Wahl nicht."""
    if needs and not _on(show, needs):
        return set()
    want = {v.strip() for v in str((options or {}).get(OUT) or "").split(",")}
    return {v for v in names if v in want}


def _hollow(ax, rows, part: str, lang: str, color: str, marker: str = "o", ms: float = 4.0, named: bool = True) -> None:
    """Punkte ausserhalb des Ausgleichs, rows = [(Name, x, y)]: hohl und mit ihrem Namen, auf den die Bildunterschrift
    verweist. Eigene Ebene des Teils, die Schlüssel der übrigen Elemente bleiben."""
    if not rows:
        return
    label = ("nicht im Ausgleich" if _de(lang) else "not in the fit") if named else "_nolegend_"
    labstyle.layer(ax.plot([r[1] for r in rows], [r[2] for r in rows], marker, color=color, mfc="none", ms=ms, zorder=5,
                           label=label), part)
    for name, x, y in rows:
        labstyle.layer(ax.annotate(str(name), (x, y), xytext=(4, 3), textcoords="offset points", fontsize=6.5, color=color), part)


def _clickable(ax, options, rows) -> None:
    """Im Bearbeitungsfenster anklickbar, rows = [(Name, x, y)] in den Datenkoordinaten der Achsen."""
    if OUT in (options or {}):
        ax._lab_points = {"option": OUT, "points": [(n, float(x), float(y)) for n, x, y in rows]}


def _gone(ax, show, part: str) -> None:
    """Ein Teil, den der neue Ausgleich nicht mehr liefern kann: unsichtbar markiert, damit auch die Bildunterschrift ihn
    nicht mehr nennt."""
    if _extra(show, part):
        labstyle.layer(ax.plot([], [], visible=False), part)


# ----------------------------------------------------------------------------- Auswahl
def _ok(p):
    return p["x"] is not None and p["y"] is not None and p["x"] > 0 and p["y"] > 0


def _corners(p):
    xs = [p["xmin"], p["xmax"]] if p.get("xmin") and p.get("xmax") else [p["x"]]
    ys = [p["ymin"], p["ymax"]] if p.get("ymin") and p.get("ymax") else [p["y"]]
    return [(p["x"], p["y"])] + [(x, y) for x in xs for y in ys if x > 0 and y > 0]


def _family_outline(ax, members, col, label, strong, show=None):
    """Umriss einer Familie: konvexe Hülle der Spannen-Ecken aller Mitglieder in log-Koordinaten, leicht gepolstert."""
    P = np.log10(np.array([c for p in members for c in _corners(p)], float))
    k = np.linspace(0, 2 * np.pi, 13)[:-1]
    P = (P[:, None, :] + 0.06 * np.stack([np.cos(k), np.sin(k)], 1)[None]).reshape(-1, 2)      # Polster 0,06 Dekaden
    P = P[np.lexsort((P[:, 1], P[:, 0]))]
    cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for q in P:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in P[::-1]:
        while len(hi) >= 2 and cr(hi[-2], hi[-1], q) <= 0:
            hi.pop()
        hi.append(q)
    H = 10 ** np.array(lo[:-1] + hi[:-1])
    ax.fill(H[:, 0], H[:, 1], color=col, alpha=0.18 if strong else 0.09, lw=0, zorder=1)
    ax.plot(np.r_[H[:, 0], H[0, 0]], np.r_[H[:, 1], H[0, 1]], color=col, lw=1.2 if strong else 0.7,
            ls="-" if strong else "--", alpha=0.85, zorder=1)
    top = H[np.argmax(H[:, 1])]
    _put(ax.annotate(label, (top[0], top[1]), xytext=(0, 2), textcoords="offset points", ha="center", va="bottom",
                     fontsize=6, color=col, style="italic", zorder=2), "familien.name", show)


def ashby_ranks_drawn(res: dict, view: dict | None = None, label_top: int = 12) -> bool:
    """Steht im Diagramm mindestens eine Rangnummer? Die Familienansicht zeigt nur einen Teil der Punkte."""
    view = view or {}
    ranked = {r["id"]: r["rank"] for r in (res.get("rank") or {}).get("ranked", [])}
    sel = next((p for p in res["points"] if p["id"] == view.get("sel")), None) if view.get("sel") else None
    groups = bool(view.get("groups"))
    fam = (sel or {}).get("familie") or view.get("fam") if groups else None
    for p in res["points"]:
        if not _ok(p) or (groups and (p["mp"] or not (p.get("familie") == fam or p is sel))):
            continue
        if (ranked.get(p["id"]) or label_top + 1) <= label_top:
            return True
    return False


def fig_ashby(res: dict, lang: str = "de", label_top: int = 12, show_mp: bool = True, view: dict | None = None,
              show=None, options=None):
    """Ashby-Diagramm wie auf der Seite: Übersicht nur Punkte; gewählter Werkstoff mit Ring und seiner Spanne;
    mit Familien (view.groups) die Familienumrisse und nur die Punkte der gewählten Familie bzw. des Werkstoffs."""
    view = view or {}
    fig, ax = plt.subplots(figsize=(6.6, 4.8))
    pts = res["points"]
    ranked = {r["id"]: r["rank"] for r in (res.get("rank") or {}).get("ranked", [])}
    sel = next((p for p in pts if p["id"] == view.get("sel")), None) if view.get("sel") else None
    groups = bool(view.get("groups"))
    fam = (sel or {}).get("familie") or view.get("fam") if groups else None
    if groups:
        fams: dict[str, list] = {}
        for p in pts:
            if not p["mp"] and p.get("familie") and _ok(p):
                fams.setdefault(p["familie"], []).append(p)
        names = res.get("families") or {}
        for f, members in fams.items():
            col = CLASS_COLORS.get(members[0]["klasse"], MUTED)
            _family_outline(ax, members, col, names.get(f, f), f == fam, show)
        # Achsen wie in der Übersicht: alle Punkte unsichtbar mitnehmen
        ax.scatter([p["x"] for p in pts if _ok(p) and not p["mp"]], [p["y"] for p in pts if _ok(p) and not p["mp"]], s=0)
    seen = set()
    for p in pts:
        if not _ok(p):
            continue
        if p["mp"] and (not show_mp or groups):
            continue
        if groups and not (p.get("familie") == fam or p is sel):
            continue
        col = CLASS_COLORS.get(p["klasse"], MUTED)
        lab = None
        key = ("mp" if p["mp"] else p["klasse"])
        if key not in seen and not groups:
            seen.add(key)
            lab = (("berechnet (DFT)" if _de(lang) else "computed (DFT)") if p["mp"]
                   else res["classes"].get(p["klasse"], p["klasse"]))
        if p is sel:
            x0, x1 = (p["xmin"], p["xmax"]) if p.get("xmin") and p.get("xmax") else (p["x"], p["x"])
            y0, y1 = (p["ymin"], p["ymax"]) if p.get("ymin") and p.get("ymax") else (p["y"], p["y"])
            _put(ax.add_patch(plt.Rectangle((x0, y0), (x1 - x0) or p["x"] * 0.02, (y1 - y0) or p["y"] * 0.02,
                                            facecolor=SEL_COLOR, alpha=0.2, edgecolor=SEL_COLOR, lw=1.2, zorder=2)),
                 "auswahl", show)
            _put(ax.scatter([p["x"]], [p["y"]], s=90, facecolors="none", edgecolors=SEL_COLOR, lw=1.8, zorder=4),
                 "auswahl", show)
            _put(ax.annotate(p["name"], (p["x"], p["y"]), xytext=(7, -10), textcoords="offset points", fontsize=7,
                             color=INK, zorder=5), "auswahl.name", show, "auswahl")
        if p["mp"]:
            _put(ax.scatter([p["x"]], [p["y"]], marker="^", facecolors="none", edgecolors=col if col != MUTED else "#334155",
                            s=22, lw=0.9, label=lab, zorder=3), "dft", show)
        else:
            ax.scatter([p["x"]], [p["y"]], s=18, color=col, edgecolors="white", lw=0.4, label=lab, zorder=3)
        r = ranked.get(p["id"])
        if r and r <= label_top:
            _put(ax.annotate(f"{r}", (p["x"], p["y"]), xytext=(3, 3), textcoords="offset points", fontsize=6.5, color=INK),
                 "rang", show)
            if _extra(show, "rang.name"):
                labstyle.layer(ax.annotate(p["name"], (p["x"], p["y"]), xytext=(3, -7), textcoords="offset points",
                                           fontsize=6, color=MUTED), "rang.name")
    own = res.get("own") or []
    for k, p in enumerate(own):
        _put(ax.scatter([p["x"]], [p["y"]], marker="D", s=30, facecolors="white", edgecolors=INK, lw=1.1, zorder=4,
                        label=(("eigene Werte" if _de(lang) else "own values") if k == 0 else None)), "eigen", show)
        r = ranked.get(p["id"])
        _put(ax.annotate(p["name"] + (f" ({r})" if r else ""), (p["x"], p["y"]), xytext=(4, -9),
                         textcoords="offset points", fontsize=6.5, color=INK), "eigen.name", show, "eigen")
    ax.set_xscale("log")
    ax.set_yscale("log")
    sl = res.get("slope")
    rk = (res.get("rank") or {}).get("ranked") or []
    if sl is not None and rk:
        best = next((p for p in list(pts) + list(own) if p["id"] == rk[0]["id"]), None)
        if best:
            x0, x1 = ax.get_xlim()
            xs = np.logspace(math.log10(x0), math.log10(x1), 20)
            for k, f in enumerate((1.0, 0.5, 0.25)):
                ys = best["y"] * f * (xs / best["x"]) ** sl
                _put(ax.plot(xs, ys, ls="--", lw=0.8, color=INK if k == 0 else MUTED, alpha=0.8 if k == 0 else 0.5),
                     "leitlinien", show)
            ax.set_xlim(x0, x1)
            _put(ax.text(0.01, 0.01, ("Linien gleicher Kennzahl, Steigung " if _de(lang) else "Lines of equal index, slope ")
                         + _fmt(sl, lang, 2), transform=ax.transAxes, fontsize=7, color=MUTED),
                 "leitlinien.text", show, "leitlinien")
    _ax(ax, _lab(res["x"]), _lab(res["y"]))
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    info = res.get("rank") or {}
    if rk:
        best_name = ("Bester Werkstoff" if _de(lang) else "Best material") + f": {rk[0]['name']} (M = {_g(rk[0]['M'], lang)})"
        count = (f"{info['n_ok']} Werkstoffe mit allen Werten, {info['n_out']} ausgeschlossen" if _de(lang) else
                 f"{info['n_ok']} materials with all values, {info['n_out']} excluded")
        _rows(ax, show, [("k.best", best_name), ("k.n", count)])
    if ax.get_legend_handles_labels()[1]:
        ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Kristall
def fig_lines(info: dict, lang: str = "de", label_min: float = 4.0, show=None, options=None):
    fig, ax = plt.subplots(figsize=(6.6, 3.2))
    pr = info.get("profile")
    if pr:
        y = np.asarray(pr["y"], float)
        _put(ax.plot(pr["x"], 100 * y / (y.max() or 1), color=COLORS[0], lw=0.9), "profil", show)
    for L in info["lines"]:
        ax.vlines(L["tth"], 0, L["Irel"], color=COLORS[1], lw=1.0)
        if L["Irel"] >= label_min:
            _put(ax.text(L["tth"], L["Irel"] + 2, L["hkl"], rotation=90, ha="center", va="bottom", fontsize=6.5, color=INK),
                 "hkl", show)
    ax.set_ylim(0, 125)
    lam = info.get("lam") or [None]
    _ax(ax, "2θ [°]", ("Intensität, relativ [%]" if _de(lang) else "Relative intensity [%]"))
    if info["lines"]:
        top = max(info["lines"], key=lambda q: q["Irel"])
        if _rows(ax, show, [("k.n", f"n = {len(info['lines'])} " + ("Reflexe" if _de(lang) else "reflections")),
                            ("k.stark", ("Stärkster Reflex " if _de(lang) else "Strongest reflection ")
                             + f"{top['hkl']}: 2θ = {_fmt(top['tth'], lang, 3)}°, d = {_fmt(top['d'], lang, 4)} Å")]):
            ax.legend(fontsize=7, frameon=False, loc="upper right")
    _tag(fig, ("berechnet, λ = " if _de(lang) else "computed, λ = ") + f"{lam[0]:.5f} Å".replace(".", "," if _de(lang) else "."))
    fig.tight_layout()
    return fig


ELCOL = {"O": "#dc2626", "C": "#334155", "N": "#2563eb", "H": "#e5e7eb", "Si": "#a16207", "Ti": "#64748b", "Fe": "#b45309",
         "Cu": "#c2410c", "Al": "#94a3b8", "Na": "#7c3aed", "Cl": "#16a34a", "Zn": "#6366f1", "Ca": "#15803d",
         "F": "#65a30d", "Mg": "#059669", "Ga": "#0e7490", "As": "#9333ea", "W": "#1e3a8a", "Ce": "#a21caf"}


def fig_cell(info: dict, lang: str = "de"):
    """Elementarzelle: Atome in [0, 1]³ (mit Randbildern) in Kartesischen Koordinaten."""
    fig = plt.figure(figsize=(4.4, 4.2))
    ax = fig.add_subplot(111, projection="3d")
    A = np.asarray(info["basis"], float)
    corners = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], float)
    for a in corners:
        for b in corners:
            if np.sum(np.abs(a - b)) == 1 and tuple(a) < tuple(b):
                P = np.array([a, b]) @ A
                ax.plot(P[:, 0], P[:, 1], P[:, 2], color=MUTED, lw=0.8)
    seen_el = {}
    for at in info.get("atoms_cell") or info["atoms"]:
        f = np.array([at["x"], at["y"], at["z"]], float) % 1.0
        imgs = [f]
        for ax_i in range(3):
            imgs += [g + np.eye(3)[ax_i] for g in list(imgs) if abs(g[ax_i]) < 1e-3]
        col = ELCOL.get(at["el"], COLORS[len(seen_el) % len(COLORS)])
        for g in imgs:
            P = g @ A
            ax.scatter([P[0]], [P[1]], [P[2]], s=70, color=col, edgecolors="black", linewidths=0.3,
                       label=at["el"] if at["el"] not in seen_el else None, depthshade=True)
            seen_el[at["el"]] = col
    ax.set_box_aspect(np.ptp(np.vstack([corners @ A]), axis=0) + 1e-9)
    ax.set_axis_off()
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    ax.view_init(elev=18, azim=-60)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Gitter
def _pow10(v: float) -> str:
    """Überhöhungsfaktor lesbar: 1e6 -> 10⁶, 250 -> 250."""
    e = math.log10(v) if v > 0 else 0
    if v >= 1e4 and abs(e - round(e)) < 1e-9:
        return "10" + str(int(round(e))).translate(str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"))
    return f"{v:.3g}" if v < 1e4 else f"{v:.2e}"


def _cell_frac(cell):
    C = np.asarray(cell["corners"], float)
    E = np.stack([C[4] - C[0], C[2] - C[0], C[1] - C[0]], 1)
    inv = np.linalg.inv(E)
    return lambda P: (np.asarray(P, float) - C[0]) @ inv.T


def fig_lattice(res: dict, lang: str = "de", cell_only: bool = False, shrink: float = 0.45):
    """Gitterausschnitt (3D) mit hervorgehobener Elementarzelle, Leerstellen und Versetzungslinie; cell_only: nur die
    Atome der Elementarzelle."""
    de = _de(lang)
    fig = plt.figure(figsize=(5.2, 4.8) if not cell_only else (4.2, 4.0))
    ax = fig.add_subplot(111, projection="3d")
    A = np.asarray(res["atoms"], float)
    P, K = A[:, :3], A[:, 3].astype(int)
    V = np.asarray(res.get("vacancies") or np.zeros((0, 3)), float).reshape(-1, 3)
    cell = res.get("cell")
    inside = np.zeros(len(P), bool)
    vin = np.zeros(len(V), bool)
    if cell:
        f = _cell_frac(cell)
        inside = np.all((f(P) > -0.08) & (f(P) < 1.08), axis=1)
        if len(V):
            vin = np.all((f(V) > -0.08) & (f(V) < 1.08), axis=1)
    if cell_only and cell:
        P, K, inside = P[inside], K[inside], inside[inside]
        V = V[vin]
    lo, hi = (P.min(0), P.max(0)) if len(P) else (np.zeros(3), np.ones(3))
    span = float(np.max(hi - lo)) or 1.0
    ppa = (fig.get_size_inches()[0] * 72 * 0.62) / span          # Punkte je Å (grob)
    kinds = res["kinds"]
    hl = bool(cell) and not cell_only
    for k, kd in enumerate(kinds):
        named = False
        for dim, sel in ((True, (K == k) & ~inside), (False, (K == k) & inside)):
            if not sel.any() or (dim and cell_only):
                continue
            s = (2 * kd["r"] * shrink * ppa * (0.8 if dim and hl else 1)) ** 2
            # Fremdatome und zweite Phase ausserhalb der Zelle kräftiger als die Matrix, damit sie sichtbar bleiben
            a_dim = 0.45 if kd["role"] in ("host", "liq") else 0.8
            ax.scatter(P[sel, 0], P[sel, 1], P[sel, 2], s=s, color=kd["color"],
                       edgecolors="#00000055" if dim and hl else "black", linewidths=0.25,
                       alpha=a_dim if dim and hl else 1.0, depthshade=not (dim and hl), label=None if named else kd["name"])
            named = True
    if len(V):
        r_h = next((kd["r"] for kd in kinds if kd["role"] in ("host", "liq")), kinds[0]["r"])
        ax.scatter(V[:, 0], V[:, 1], V[:, 2], s=(2 * r_h * shrink * ppa) ** 2, facecolors="none", edgecolors=INK,
                   linewidths=0.8, linestyle="--", label=("Leerstelle" if de else "Vacancy") +
                   (f" (×{_pow10(res['boost'])})" if res.get("boost", 1) > 1 else ""))
    if cell:
        C = np.asarray(cell["corners"], float)
        for a, b in cell["edges"]:
            ax.plot(*np.stack([C[a], C[b]], 1), color=COLORS[1], lw=1.6)
    if res.get("disl") and not cell_only:
        c = res["disl"]["core"]
        ax.plot([c[0], c[0]], [0, res["box"][1]], [c[2], c[2]], color="#b91c1c", lw=2, ls="--",
                label=("Stufenversetzung" if de else "Edge dislocation"))
    ax.set_box_aspect(np.maximum(hi - lo, 1e-6), zoom=1.3)
    ax.set_axis_off()
    ax.view_init(elev=16, azim=-58)
    fig.subplots_adjust(0, 0, 1, 1)
    lg = ax.legend(fontsize=6.5, frameon=False, loc="upper left", markerscale=0.5)
    for h in getattr(lg, "legend_handles", None) or getattr(lg, "legendHandles", []):
        h.set_alpha(1)
    tag = ["Modell" if de else "Model"]
    if res.get("boost", 1) > 1:
        tag.append((f"Leerstellen ×{_pow10(res['boost'])} überhöht" if de else f"vacancies ×{_pow10(res['boost'])} exaggerated"))
    if res.get("vib_boost", 1) > 1:
        tag.append((f"Schwingung ×{res['vib_boost']:.3g}" if de else f"vibration ×{res['vib_boost']:.3g}"))
    tag.append((f"Atome ×{shrink:g} verkleinert" if de else f"atoms scaled ×{shrink:g}"))
    _tag(fig, " · ".join(tag))
    return fig


def slice_points(res: dict, plane: str):
    """Atome einer Atomlage (hkl) durch die Mitte des Ausschnitts, projiziert in die Ebene: (Q [n×2], kinds, V, w)."""
    g, a, c = res["phase"]["gitter_id"], res["lattice"]["a"], res["lattice"]["c"]
    if g == "hdp":
        n = {"0001": [0, 0, 1], "10-10": [math.sqrt(3) / 2, .5, 0], "11-20": [.5, math.sqrt(3) / 2, 0]}.get(plane)
        sp = {"0001": (c or a) / 2, "10-10": a / (2 * math.sqrt(3)), "11-20": a / 2}.get(plane)
    else:
        n = {"100": [1, 0, 0], "110": [1, 1, 0], "111": [1, 1, 1]}.get(plane)
        sp = ({"100": a / 2, "110": a / (2 * math.sqrt(2)), "111": a / math.sqrt(3)} if g == "kfz" else
              {"100": a / 2, "110": a / math.sqrt(2), "111": a / (2 * math.sqrt(3))}).get(plane)
    if n is None:
        return None
    n = np.asarray(res["frame"], float) @ np.asarray(n, float)
    n /= np.linalg.norm(n)
    A = np.asarray(res["atoms"], float)
    P, K = A[:, :3], A[:, 3].astype(int)
    cen = np.asarray(res["box"], float) / 2
    s = (P - cen) @ n
    host = np.array([res["kinds"][k]["role"] in ("host", "liq") for k in K])
    s0 = s[host][np.argmin(np.abs(s[host]))] if host.any() else 0.0
    w = min(0.45 * sp, 0.4 + 2 * (res.get("sigma") or 0) * (res.get("vib_boost") or 1))
    up = np.array([0, 0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0, 0])
    u = np.cross(up, n)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    sel = np.abs(s - s0) < w
    Q = np.stack([(P[sel] - cen) @ u, (P[sel] - cen) @ v], 1)
    V = np.asarray(res.get("vacancies") or np.zeros((0, 3)), float).reshape(-1, 3)
    vs = np.abs((V - cen) @ n - s0) < w if len(V) else np.zeros(0, bool)
    QV = np.stack([(V[vs] - cen) @ u, (V[vs] - cen) @ v], 1) if vs.any() else np.zeros((0, 2))
    return Q, K[sel], QV, w


def fig_slice(res: dict, plane: str, lang: str = "de"):
    de = _de(lang)
    sp = slice_points(res, plane)
    if sp is None:
        return None
    Q, K, QV, w = sp
    fig, ax = plt.subplots(figsize=(4.6, 4.6))
    from matplotlib.patches import Circle
    kinds = res["kinds"]
    order = np.argsort([-kinds[k]["r"] for k in K])
    seen = set()
    for j in order:
        kd = kinds[K[j]]
        ax.add_patch(Circle(Q[j], kd["r"] * 0.92, facecolor=kd["color"], edgecolor="white", lw=0.4,
                            label=None if K[j] in seen else kd["name"]))
        seen.add(K[j])
    r_h = next((kd["r"] for kd in kinds if kd["role"] in ("host", "liq")), kinds[0]["r"])
    for j, q in enumerate(QV):
        ax.add_patch(Circle(q, r_h * 0.92, facecolor="none", edgecolor=INK, lw=0.8, ls="--",
                            label=("Leerstelle" if de else "Vacancy") if j == 0 else None))
    ext = float(np.abs(Q).max()) + 2 if len(Q) else 5
    ax.set_xlim(-ext, ext)
    ax.set_ylim(-ext, ext)
    ax.set_aspect("equal")
    ax.set_xlabel("Å", color=INK)
    ax.tick_params(colors=INK, labelsize=7)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.legend(fontsize=6.5, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    _tag(fig, (f"Atomlage ({plane}), Dicke ±{w:.2f} Å, wahre Grösse" if de else f"Atomic layer ({plane}), ±{w:.2f} Å, true size").replace(".", "," if de else "."))
    return fig


# ----------------------------------------------------------------------------- XRD
def xrd_stats(res: dict, lang: str = "de") -> dict:
    """Kennzahlen der Auswertung, die als Zeile in die Legende können: {Teil: Text}. Fehlt ein Wert, fehlt die Zeile."""
    de = _de(lang)
    out = {"k.n": f"n = {len(res.get('peaks') or [])} " + ("Reflexe" if de else "peaks"),
           "k.lam": f"λ = {_fmt(res['lam1'], lang, 5)} Å"}
    wh = res.get("wh") or {}
    if wh.get("D_nm") is not None:
        out["k.wh"] = (f"Williamson-Hall: D = {_g(wh['D_nm'], lang)} nm, ε = {_g(wh['strain'] * 100, lang)} %, "
                       f"R² = {_fmt(wh['r2'], lang, 3)}")
    cr = res.get("cubic_refined") or {}
    if cr.get("a") is not None and res.get("cubic"):
        out["k.a"] = f"a = {_fmt(cr['a'], lang, 4)} Å"
        if (cr.get("nr") or {}).get("a0") is not None:
            out["k.a0"] = f"a₀ (Nelson-Riley) = {_fmt(cr['nr']['a0'], lang, 5)} Å"
    rm = res.get("ref_match") or {}
    if rm.get("score") is not None:
        out["k.match"] = ("Übereinstimmung" if de else "Match") + f": {_fmt(rm['score'], lang, 1)} / 100"
    return out


def fig_xrd(res: dict, lang: str = "de", show_bg: bool = True, show=None, options=None):
    sticks = res.get("sticks") or []
    if show is not None and "linien" not in show:      # ohne die Linien entfällt auch ihre zweite Achse
        sticks = []
    if sticks:
        fig, (ax, ax2) = plt.subplots(2, 1, figsize=(6.8, 4.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    else:
        fig, ax = plt.subplots(figsize=(6.8, 3.6))
        ax2 = None
    c = res["curve"]
    ax.plot(c["x"], res.get("raw") or c["y"], color=COLORS[0], lw=0.7, label="Messung" if _de(lang) else "Measured")
    if show_bg and any(c["bg"]):
        _put(ax.plot(c["x"], c["bg"], color=MUTED, lw=0.7, ls="--", label="Untergrund (SNIP)" if _de(lang) else "Background (SNIP)"),
             "untergrund", show)
    pk = res.get("peaks") or []
    if pk:
        bgx = np.interp([p["tth"] for p in pk], c["x"], c["bg"])
        _put(ax.plot([p["tth"] for p in pk], [p["height"] + b for p, b in zip(pk, bgx)], "v", color=COLORS[1], ms=3.5,
                     label=("Reflexe" if _de(lang) else "Peaks")), "reflexe", show)
        hk = {q["peak"]: q["hkl"] for q in (res.get("ref_match") or {}).get("pairs", [])}
        for i, (p, b) in enumerate(zip(pk, bgx)):
            if i in hk:
                _put(ax.annotate(hk[i], (p["tth"], p["height"] + b), xytext=(0, 5), textcoords="offset points", rotation=90,
                                 ha="center", va="bottom", fontsize=6.5, color=INK), "reflexe.hkl", show, "reflexe")
            if _extra(show, "reflexe.fwhm") and p.get("fwhm"):
                half = b + p["height"] / 2
                labstyle.layer(ax.plot([p["tth"] - p["fwhm"] / 2, p["tth"] + p["fwhm"] / 2], [half, half], color=COLORS[3],
                                       lw=1.2, solid_capstyle="butt", zorder=4), "reflexe.fwhm")
            if _extra(show, "reflexe.pos"):
                labstyle.layer(ax.annotate(_fmt(p["tth"], lang, 2), (p["tth"], p["height"] + b),
                                           xytext=(7 if i in hk and _on(show, "reflexe.hkl") else 0, 5),
                                           textcoords="offset points", rotation=90, ha="center", va="bottom", fontsize=6,
                                           color=COLORS[1]), "reflexe.pos")
    _ax(ax, None if ax2 else "2θ [°]", ("Intensität [Zählungen]" if _de(lang) else "Intensity [counts]"))
    if (options or {}).get("y") == "log":
        ax.set_yscale("log", nonpositive="mask")
    _rows(ax, show, list(xrd_stats(res, lang).items()))
    ax.legend(fontsize=7, frameon=False, loc="upper right")
    if ax2 is not None:
        for k, s in enumerate(sticks):
            col = COLORS[(k + 2) % len(COLORS)]
            for L in s["lines"]:
                _put(ax2.vlines(L["tth"], k, k + 0.9 * L["I"] / 100, color=col, lw=1.0), "linien", show)
            _put(ax2.text(c["x"][0], k + 0.5, " " + (s.get("name") or s["id"]), fontsize=7, color=col, va="center"), "linien", show)
        ax2.set_yticks([])
        ax2.set_ylim(0, len(sticks))
        _ax(ax2, "2θ [°]")
        ax2.grid(False)
        _tag(fig, "Linien berechnet aus der Struktur" if _de(lang) else "Lines computed from the structure")
    fig.tight_layout()
    return fig


PEAK_VALUES = {"Irel": ("relative Intensität", "relative intensity", "%"), "fwhm": ("Halbwertsbreite", "full width at half maximum", "°"),
               "D_nm": ("Kristallitgrösse nach Scherrer", "crystallite size after Scherrer", "nm"),
               "d": ("Netzebenenabstand", "lattice spacing", "Å")}


def peak_values(res: dict) -> list[str]:
    """Kennwerte je Reflex, die diese Messung hat."""
    pk = res.get("peaks") or []
    return [k for k in PEAK_VALUES if any(p.get(k) is not None for p in pk)]


def fig_peak_values(res: dict, lang: str = "de", show=None, options=None):
    """Ein Kennwert je Reflex über 2θ (zweites Bild neben dem Diffraktogramm)."""
    have = peak_values(res)
    key = (options or {}).get("wert")
    key = key if key in have else have[0]
    pts = [p for p in res["peaks"] if p.get(key) is not None]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x, y = [p["tth"] for p in pts], [p[key] for p in pts]
    _put(ax.plot(x, y, "o", color=COLORS[1], ms=4.5), "punkte", show)
    if _extra(show, "werte"):
        for a, b in zip(x, y):
            labstyle.layer(ax.annotate(_g(b, lang), (a, b), xytext=(0, 4), textcoords="offset points", ha="center",
                                       fontsize=6.5, color=INK), "werte")
    name = PEAK_VALUES[key][0 if _de(lang) else 1]
    _ax(ax, "2θ [°]", f"{name[0].upper()}{name[1:]} [{PEAK_VALUES[key][2]}]")
    fig.tight_layout()
    return fig


def fig_wh(wh: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(4.6, 3.3))
    x, y = np.asarray(wh["x"]), np.asarray(wh["y"]) * 1e3
    names = numbered(len(x))
    out = _left_out(names, options, show, "gerade") if wh.get("tth") else set()
    inc = np.array([v not in out for v in names], bool)
    if out:
        keep = np.flatnonzero(inc)
        wh = {**wh, **XR.williamson_hall([wh["tth"][k] for k in keep], [wh["breadth"][k] for k in keep], wh["lam"], wh["K"])}
    _put(ax.plot(x[inc], y[inc], "o", color=COLORS[0], ms=4), "punkte", show)
    xs = np.linspace(0, max(x) * 1.05, 10)
    _put(ax.plot(xs, (wh["intercept"] + wh["strain"] * xs) * 1e3, color=COLORS[1], lw=1), "gerade", show)
    _ax(ax, "4 sin θ", "β cos θ [mrad]")
    _hollow(ax, [(v, x[k], y[k]) for k, v in enumerate(names) if v in out], "punkte", lang, COLORS[0])
    if _on(show, "punkte") and _on(show, "gerade"):
        _clickable(ax, options, zip(names, x, y))
    rows = [("k.gl", f"β cos θ = {_g(wh['intercept'] * 1e3, lang, 4)} {_signed(wh['strain'] * 1e3, lang)} · 4 sin θ"),
            ("k.D", f"D = {_g(wh['D_nm'], lang)} nm" if wh.get("D_nm") is not None else ""),
            ("k.eps", ("Mikrodehnung" if _de(lang) else "Microstrain") + f" ε = {_g(wh['strain'] * 100, lang)} %"),
            ("k.r2", f"R² = {_fmt(wh['r2'], lang, 4)}")]
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_nr(nr: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(4.6, 3.3))
    x, y = np.asarray(nr["x"]), np.asarray(nr["y"])
    names = nr_names(nr)
    out = _left_out(names, options) if nr.get("tth") else set()
    inc = np.array([v not in out for v in names], bool)
    if out:
        keep = np.flatnonzero(inc)
        nr = {**nr, **XR.nelson_riley_fit([nr["tth"][k] for k in keep], [nr["y"][k] for k in keep])}
    _put(ax.plot(x[inc], y[inc], "o", color=COLORS[0], ms=4), "punkte", show)
    xs = np.linspace(0, max(x) * 1.05, 10)
    ax.plot(xs, nr["a0"] + nr["slope"] * xs, color=COLORS[1], lw=1)
    _ax(ax, "cos²θ (1/sin θ + 1/θ) / 2", "a [Å]")
    ax.ticklabel_format(axis="y", useOffset=False)
    _hollow(ax, [(v, x[k], y[k]) for k, v in enumerate(names) if v in out], "punkte", lang, COLORS[0])
    if _on(show, "punkte"):
        _clickable(ax, options, zip(names, x, y))
    a0 = f"a₀ = {_fmt(nr['a0'], lang, 5)}" + (f" ± {_g(nr['s_a0'], lang, 2)}" if nr.get("s_a0") else "") + " Å"
    rows = [("k.a0", a0), ("k.gl", f"a = {_fmt(nr['a0'], lang, 5)} {_signed(nr['slope'], lang)} · f(θ)"),
            ("k.r2", f"R² = {_fmt(nr['r2'], lang, 4)}" if nr.get("r2") is not None else "")]
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Phasendiagramme
def _lever_rows(lv: dict, lang: str) -> list:
    """Feld und Phasenanteile am gewählten Punkt als Zeilen der Legende."""
    if not lv:
        return []
    shares = ", ".join(f"{ph['name']} {_fmt(100 * ph['frac'], lang, 1)} %" for ph in lv.get("phases") or [])
    return [("k.feld", (("Feld: " if _de(lang) else "Field: ") + str(lv["region"])) if lv.get("region") else ""),
            ("k.anteile", (("Anteile: " if _de(lang) else "Fractions: ") + shares) if shares else "")]


def _lever_ends(ax, lv: dict, lang: str, show) -> None:
    """Zusammensetzung und Anteil jeder Phase an den Enden der Konode."""
    if not (_extra(show, "hebel.werte") and lv and lv.get("tie")):
        return
    for k, ph in enumerate(lv.get("phases") or []):
        labstyle.layer(ax.annotate(f"{ph['name']}: {_g(ph['x'], lang)}; {_fmt(100 * ph['frac'], lang, 1)} %", (ph["x"], lv["T"]),
                                   xytext=(0, 6 if k % 2 else -11), textcoords="offset points", ha="center", fontsize=6.5,
                                   color=INK), "hebel.werte")


def fig_diagram(res: dict, lang: str = "de", show=None, options=None, alloy_x=None):
    d = res["diagram"]
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    lines = d.get("lines") or []
    for k, rg in enumerate(d["regions"]):
        P = np.asarray(rg["poly"], float)
        two = "+" in rg["label"]
        # mit eigenen Grenzlinien: Gebiete nur blass gefüllt, die Linien darüber tragen die Grenzen
        _put(ax.add_patch(Polygon(P, closed=True, facecolor=("#f1f5f9" if two else "#e0f2f1"), edgecolor=(MUTED if lines else INK),
                                  lw=(0.3 if lines else 0.8))), "felder", show)
        cx, cy = P[:, 0].mean(), P[:, 1].mean()
        _put(ax.text(cx, cy, rg["label"], ha="center", va="center", fontsize=7.5, color=INK), "felder.name", show)
    for ln in lines:
        L_ = np.asarray(ln["pts"], float)
        if len(L_) < 2:
            continue
        kind = ln.get("kind", "")
        _put(ax.plot(L_[:, 0], L_[:, 1], color=INK, lw=(1.0 if kind in ("solvus", "hilfslinie", "magnetisch") else 1.4),
                     ls=("--" if kind in ("hilfslinie", "magnetisch") else "-"), zorder=3), "grenzen", show)
    for inv in d["invariants"]:
        _put(ax.hlines(inv["T"], inv["x"][0], inv["x"][-1], color=INK, lw=1.0), "invarianten", show)
        _put(ax.text(inv["x"][-1], inv["T"], f" {inv['T']:g} °C", fontsize=6.5, va="center", color=MUTED),
             "invarianten.T", show, "invarianten")
    lv = res.get("lever")
    if lv and lv.get("tie"):
        _put(ax.plot(lv["tie"], [lv["T"]] * 2, color=COLORS[1], lw=1.6), "hebel", show)
        _put(ax.plot([lv["x"]], [lv["T"]], "o", color=COLORS[1], ms=4), "hebel", show)
    if lv or res.get("cooling"):
        x = (lv or {}).get("x")
        if x is None and res.get("cooling"):
            x = res["cooling"].get("x")
        if x is not None:
            _put(ax.axvline(x, color=COLORS[0], lw=0.8, ls=":"), "legierung", show)
    _lever_ends(ax, lv, lang, show)
    if _extra(show, "abkuehlung") and alloy_x is not None:
        for e in (res.get("cooling") or {}).get("events") or []:
            labstyle.layer(ax.plot([alloy_x], [e["T"]], "s", color=COLORS[2], ms=3.5, zorder=5), "abkuehlung")
            labstyle.layer(ax.annotate(f"{e['T']:.0f} °C: {e['to']}", (alloy_x, e["T"]), xytext=(5, 2), textcoords="offset points",
                                       fontsize=6, color=COLORS[2]), "abkuehlung")
    ax.set_xlim(*d["xlim"])
    ax.set_ylim(*d["Tlim"])
    _ax(ax, d["x_label"], "T [°C]")
    ax.grid(False)
    if _rows(ax, show, _lever_rows(lv, lang)):
        ax.legend(fontsize=7, frameon=True, framealpha=0.9, edgecolor="none", loc="upper right")
    _tag(fig, "schematisch, aus Eckpunkten der Literatur" if _de(lang) else "schematic, from literature key points")
    fig.tight_layout()
    return fig


def fig_cooling(co: dict, lang: str = "de", show=None, options=None):
    """Phasenanteile beim langsamen Abkühlen (zweites Bild neben dem Zustandsdiagramm)."""
    fig, ax = plt.subplots(figsize=(5.0, 3.6))
    for k, sr in enumerate(co["series"]):
        _put(ax.plot(sr["T"], [100 * v for v in sr["frac"]], color=COLORS[k % len(COLORS)], lw=1.3, label=sr["name"]),
             f"ph{k}", show)
    if _extra(show, "ereignisse"):
        for e in co.get("events") or []:
            labstyle.layer(ax.axvline(e["T"], color=MUTED, lw=0.7, ls=":"), "ereignisse")
    ax.set_ylim(0, 105)
    ax.invert_xaxis()                                       # die Abkühlung läuft von links nach rechts
    _ax(ax, "T [°C]", "Anteil [%]" if _de(lang) else "Fraction [%]")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_computed(res: dict, lang: str = "de", show=None, options=None):
    c, p = res["computed"], res["model"]
    fig, ax = plt.subplots(figsize=(6.0, 4.2))
    for k, (name, col) in enumerate((("liquidus", COLORS[1]), ("solidus", COLORS[0]), ("solvus", COLORS[2]))):
        pts = c["points"].get(name) or []
        if pts:
            P = np.asarray(pts, float)
            o = np.argsort(P[:, 0])
            _put(ax.plot(P[o, 0], P[o, 1], ".", ms=1.6, color=col, label=name.capitalize()), name, show)
    lv = res.get("lever")
    if lv and lv.get("tie"):
        _put(ax.plot(lv["tie"], [lv["T"]] * 2, color=INK, lw=1.4), "hebel", show)
        _put(ax.plot([lv["x"]], [lv["T"]], "o", color=INK, ms=4), "hebel", show)
    _lever_ends(ax, lv, lang, show)
    unit = c.get("unit", "wt")
    ax.set_xlim(0, 100)
    ax.set_ylim(*p["Tlim"])
    _ax(ax, f"{p['B']} [{'Ma.-%' if unit == 'wt' else 'At.-%'}]" if _de(lang) else f"{p['B']} [{'wt%' if unit == 'wt' else 'at%'}]",
        "T [°C]")
    _rows(ax, show, _lever_rows(lv, lang))
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    _tag(fig, ("berechnet: " if _de(lang) else "computed: ")
         + (("ideale Lösung" if _de(lang) else "ideal solution") if not (p.get("omega_L") or p.get("omega_S"))
            else ("reguläre Lösung" if _de(lang) else "regular solution")))
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Stahl
def fig_carb(carb: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    ax.plot(carb["x_mm"], carb["c"], color=COLORS[0], lw=1.2)
    _put(ax.axhline(carb["c_limit"], color=MUTED, lw=0.8, ls="--"), "grenze", show)
    if carb.get("depth_mm"):
        _put(ax.axvline(carb["depth_mm"], color=COLORS[1], lw=0.8, ls=":"), "tiefe", show)
        _put(ax.text(carb["depth_mm"], carb["cs"], " " + _fmt(carb["depth_mm"], lang, 2) + " mm", fontsize=7, color=COLORS[1], va="top"),
             "tiefe.wert", show, "tiefe")
    _ax(ax, ("Abstand von der Oberfläche [mm]" if _de(lang) else "Distance from surface [mm]"),
        ("C-Gehalt [Ma.-%]" if _de(lang) else "Carbon content [wt%]"))
    rows = [("k.rand", f"c_s = {_fmt(carb['cs'], lang, 2)} %, c₀ = {_fmt(carb['c0'], lang, 2)} %"),
            ("k.grenze", ("Grenzgehalt" if _de(lang) else "Limit content") + f" = {_fmt(carb['c_limit'], lang, 2)} %"),
            ("k.D", f"D = {_g(carb['D'], lang)} m²/s" if carb.get("D") else "")]
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Laminat
def fig_laminate(res: dict, lang: str = "de", show=None, options=None):
    fig, axs = plt.subplots(1, 3, figsize=(7.0, 3.6), sharey=True)
    names = ["σ₁", "σ₂", "τ₁₂"]
    for k, ax in enumerate(axs):
        for p in res["plies"]:
            z = [pt["z"] for pt in p["points"]]
            s = [pt["sig_12"][k] for pt in p["points"]]
            ax.plot(s, z, color=COLORS[0], lw=1.2)
            _put(ax.axhspan(p["z0"], p["z1"], color=("#f1f5f9" if p["k"] % 2 else "white"), lw=0), "lagen", show)
            if k == 0:
                _put(ax.text(ax.get_xlim()[0], (p["z0"] + p["z1"]) / 2, f" {p['angle']:g}°", fontsize=6, va="center", color=MUTED),
                     "winkel", show)
        _put(ax.axvline(0, color=MUTED, lw=0.6), "null", show)
        _ax(ax, names[k] + " [MPa]", "z [mm]" if k == 0 else None)
    axs[0].invert_yaxis()
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Ermüdung
def _sn_refit(res: dict, kept: list, N_target=None) -> dict:
    """Die Wöhlerlinie durch die verbliebenen Versuche, mit demselben Verfahren (Durchläufer bleiben zensiert) und über
    denselben Spannungsbereich."""
    fit = FT.basquin_fit([p["sar"] for p in kept], [p["N"] for p in kept], [p["runout"] for p in kept])
    best = fit.get("mle") or fit["lsq"]
    grid = res["line"]["sa"]
    out = {**res, "fit": fit, "line": {"sa": grid, "N": [FT.life(s, best) for s in grid]}}
    out["band"] = FT.band(fit["lsq_fit"], grid) if res.get("band") and fit["lsq_fit"].get("s") else None
    if res.get("S_at_N"):
        out["S_at_N"] = 10 ** ((math.log10(N_target) - best["A"]) / best["B"]) if N_target and best["B"] else None
    return out


def fig_sn(res: dict, lang: str = "de", show=None, options=None, N_target=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.8, 3.9))
    pts = res["points"]
    ids = sn_names(pts)
    out = _left_out(ids.values(), options)
    had_target = bool(res.get("S_at_N"))
    if out:
        res = _sn_refit(res, [p for i, p in enumerate(pts) if ids[i] not in out], N_target)
    f = [p for i, p in enumerate(pts) if not p["runout"] and ids[i] not in out]
    r = [p for i, p in enumerate(pts) if p["runout"] and ids[i] not in out]
    _put(ax.plot([p["N"] for p in f], [p["sar"] for p in f], "o", color=COLORS[0], ms=4.5, label="Bruch" if de else "Failure"),
         "bruch", show)
    if any(p["runout"] for p in pts):
        _put(ax.plot([p["N"] for p in r], [p["sar"] for p in r], ">", mfc="none", color=COLORS[0], ms=6,
                     label="Durchläufer" if de else "Run-out"), "durchlaeufer", show)
    ln = res["line"]
    ax.plot(ln["N"], ln["sa"], color=COLORS[1], lw=1.2, label="Basquin" + (" (ML)" if res["fit"].get("mle") else ""))
    if res.get("band"):
        b = res["band"]
        _put(ax.plot(b["N_lo"], b["sa"], color=COLORS[1], lw=0.7, ls="--"), "band", show)
        _put(ax.plot(b["N_hi"], b["sa"], color=COLORS[1], lw=0.7, ls="--",
                     label=("95-%-Vorhersagebereich (KQ)" if de else "95 % prediction band (LSQ)")), "band", show)
    ax.set_xscale("log")
    ax.set_yscale("log")
    _ax(ax, ("Lastwechsel N" if de else "Cycles N"),
        ("Spannungsamplitude σ_a [MPa]" if de else "Stress amplitude σa [MPa]"))
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    if _extra(show, "ziel") and res.get("S_at_N") and N_target:
        labstyle.layer(ax.plot([N_target], [res["S_at_N"]], "D", color=COLORS[2], ms=5, zorder=5,
                               label=f"σ_a (N = {_g(N_target, lang)}) = {_g(res['S_at_N'], lang)} MPa"), "ziel")
    elif had_target and N_target:
        _gone(ax, show, "ziel")
    se = res.get("haigh_Se") or (res.get("marin") or {}).get("Se")
    if _extra(show, "dauer") and se:
        labstyle.layer(ax.axhline(se, color=COLORS[3], lw=0.9, ls="-.", label=f"S_e = {_g(se, lang)} MPa"), "dauer")
    gone_f = [(ids[i], p["N"], p["sar"]) for i, p in enumerate(pts) if ids[i] in out and not p["runout"]]
    gone_r = [(ids[i], p["N"], p["sar"]) for i, p in enumerate(pts) if ids[i] in out and p["runout"]]
    _hollow(ax, gone_f, "bruch", lang, COLORS[0], ms=4.5)
    _hollow(ax, gone_r, "durchlaeufer", lang, MUTED, ">", 6, named=not gone_f)     # Durchläufer sind schon hohl: grau
    _clickable(ax, options, [(ids[i], p["N"], p["sar"]) for i, p in enumerate(pts)
                             if _on(show, "durchlaeufer" if p["runout"] else "bruch")])
    fit = res["fit"]
    best = fit.get("mle") or fit["lsq"]
    rows = [("k.basquin", f"σ_f' = {_g(best['sigma_f'], lang)} MPa, b = {_g(best['b'], lang, 4)}"
             + (" (ML)" if fit.get("mle") else "")),
            ("k.lsq", (("Kleinste Quadrate: " if de else "Least squares: ")
                       + f"σ_f' = {_g(fit['lsq']['sigma_f'], lang)} MPa, b = {_g(fit['lsq']['b'], lang, 4)}") if fit.get("mle") else ""),
            ("k.r2", f"R² = {_fmt(fit['lsq_fit']['r2'], lang, 3)}" + (" (KQ)" if de else " (LSQ)") if fit["lsq_fit"].get("r2") is not None else ""),
            ("k.n", f"{fit['n_fail']} " + ("Brüche" if de else "failures") + f", {fit['n_runout']} " + ("Durchläufer" if de else "run-outs"))]
    _rows(ax, show, rows)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_haigh(res: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(5.4, 3.7))
    for k, (m, d) in enumerate(res["haigh"].items()):
        _put(ax.plot(d["sm"], d["sa"], color=COLORS[k % len(COLORS)], lw=1.1, label=m.capitalize()), "m." + m, show)
    for p in res.get("points") or []:
        if p.get("sm"):
            _put(ax.plot([p["sm"]], [p["sa"]], "o", color=INK, ms=3.5), "punkte", show)
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    _ax(ax, ("Mittelspannung σ_m [MPa]" if _de(lang) else "Mean stress σm [MPa]"),
        ("Amplitude σ_a [MPa]" if _de(lang) else "Amplitude σa [MPa]"))
    if _extra(show, "se") and res.get("haigh_Se"):
        labstyle.layer(ax.plot([0], [res["haigh_Se"]], "D", color=COLORS[3], ms=5, clip_on=False, zorder=5,
                               label=f"S_e = {_g(res['haigh_Se'], lang)} MPa"), "se")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_rainflow(rf: dict, lang: str = "de", show=None, options=None, miner=None):
    de = _de(lang)
    cyc = rf["cycles"]
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    mean = (options or {}).get("x") == "mean"
    rng = np.array([c["mean" if mean else "range"] for c in cyc])
    cnt = np.array([c["count"] for c in cyc])
    nb = min(30, max(5, int(np.sqrt(len(rng))) + 2))
    ax.hist(rng, bins=nb, weights=cnt, color=COLORS[0], alpha=0.85)
    _ax(ax, (("Mittelwert" if de else "Mean") if mean else ("Schwingbreite" if de else "Range")), ("Zyklen" if de else "Cycles"))
    rows = [("k.n", f"{rf['n_cycles']:g} " + ("Zyklen" if de else "cycles")),
            ("k.rev", f"{rf['n_rev']} " + ("Umkehrpunkte" if de else "reversals") if rf.get("n_rev") is not None else "")]
    if miner:
        rows.append(("k.D", ("Schadenssumme" if de else "Damage sum") + f" D = {_g(miner['D'], lang, 4)}"))
        bl = miner.get("blocks_to_failure")
        rows.append(("k.bl", f"{_g(bl, lang)} " + ("Durchläufe bis zum Bruch" if de else "passes to failure") if bl and bl < 1e12 else ""))
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_miner(miner: dict, lang: str = "de", show=None, options=None):
    """Schädigung je Zyklus über der Schwingbreite (zweites Bild neben der Rainflow-Zählung)."""
    de = _de(lang)
    pts = [c for c in miner["rows"] if c.get("d") and math.isfinite(c["d"])]
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    _put(ax.plot([c["range"] for c in pts], [c["d"] for c in pts], "o", color=COLORS[1], ms=3.5), "punkte", show)
    ax.set_yscale("log")
    _ax(ax, "Schwingbreite" if de else "Range", "Schädigung je Zyklus" if de else "Damage per cycle")
    if _rows(ax, show, [("k.D", ("Schadenssumme" if de else "Damage sum") + f" D = {_g(miner['D'], lang, 4)}")]):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Weibull, Bruch
def _weibull_refit(res: dict, vals: list, show=None) -> dict:
    """Beide Geraden und was aus ihnen folgt für die verbliebenen Werte (neue Ränge). Der Bootstrap läuft nur, wenn sein
    Bereich in der Legende steht."""
    lsq, mle = RL.weibull_lsq(vals), RL.weibull_mle(vals)
    best = mle if res["method"] == "mle" else lsq
    out = {**res, "lsq": lsq, "mle": mle, "q": {P: RL.quantile(best["m"], best["sigma0"], float(P)) for P in res.get("q") or {}}}
    bo = res.get("boot")
    if bo:
        wanted = _extra(show, "k.m") or _extra(show, "k.s0")
        out["boot"] = RL.bootstrap(vals, res["method"], bo["B"], bo["seed"], bo["level"]) if wanted else None
    if res.get("size"):
        spec = res["size"].get("spec")
        out["size"] = RL.size_effect(best["sigma0"], best["m"], spec) if spec else None
    return out


def fig_weibull(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    full = res["lsq"]
    names = numbered(len(full["x"]))
    line = "ml" if res["method"] == "mle" else "lsq"
    out = _left_out(names, options, show, line)
    kept = [k for k, v in enumerate(names) if v not in out]
    if out:
        res = _weibull_refit(res, [full["x"][k] for k in kept], show)
    L = res["lsq"]
    best = res[res["method"]]
    fig, ax = plt.subplots(figsize=(5.2, 3.8))
    _put(ax.plot(L["X"], L["Y"], "o", color=COLORS[0], ms=4, label=("Messwerte (Benard-Rang)" if de else "Data (Benard rank)")),
         "punkte", show)
    xs = np.linspace(min(full["X"]) - 0.05, max(full["X"]) + 0.05, 20)
    for k, (m, s0, lab) in enumerate(((L["m"], L["sigma0"], "KQ" if de else "LSQ"),
                                      (res["mle"]["m"], res["mle"]["sigma0"], "ML"))):
        _put(ax.plot(xs, m * (xs - math.log(s0)), color=COLORS[1 + k], lw=1.0, ls="-" if k else "--",
                     label=f"{lab}: m = {_fmt(m, lang, 1)}, σ₀ = {_fmt(s0, lang, 0)}"), "ml" if k else "lsq", show)
    _ax(ax, "ln σ", "ln ln(1/(1 − F))")
    sec = ax.secondary_yaxis("right", functions=(lambda y: 100 * (1 - np.exp(-np.exp(y))),
                                                 lambda p: np.log(-np.log(1 - np.clip(p, 1e-6, 99.9999) / 100))))
    sec.set_ylabel("F [%]", color=INK)
    sec.tick_params(labelsize=7)
    if _extra(show, "quantile"):
        q = [(float(P), float(v)) for P, v in (res.get("q") or {}).items() if v and v > 0]
        qx, qy = [math.log(v) for _, v in q], [math.log(-math.log(1 - P)) for P, _ in q]
        labstyle.layer(ax.plot(qx, qy, "s", color=COLORS[3], ms=4.5, zorder=5,
                               label="Festigkeit bei P_f" if de else "Strength at P_f"), "quantile")
        if _extra(show, "quantile.wert"):
            for (P, v), a, b in zip(q, qx, qy):
                labstyle.layer(ax.annotate(f"{P * 100:g} %: {_g(v, lang)}", (a, b), xytext=(5, -3), textcoords="offset points",
                                           fontsize=6.5, color=COLORS[3]), "quantile.wert")
    # die Punkte des Ausgleichs stehen auf ihren neuen Rängen, die ausgelassenen dort, wo sie mit allen Werten standen
    gone = [(names[k], full["X"][k], full["Y"][k]) for k in range(len(names)) if names[k] in out]
    _hollow(ax, gone, "punkte", lang, COLORS[0])
    if _on(show, "punkte") and _on(show, line):
        _clickable(ax, options, [*((names[k], L["X"][j], L["Y"][j]) for j, k in enumerate(kept)), *gone])
    bo = res.get("boot") or {}
    lev = f"{round(100 * bo.get('level', 0.9))} %"
    rows = [("k.m", f"m = {_fmt(best['m'], lang, 2)}"
             + (f" ({lev}: {_fmt(bo['m_ci'][0], lang, 2)} … {_fmt(bo['m_ci'][1], lang, 2)})" if bo else "")),
            ("k.s0", f"σ₀ = {_fmt(best['sigma0'], lang, 1)}"
             + (f" ({lev}: {_fmt(bo['sigma0_ci'][0], lang, 1)} … {_fmt(bo['sigma0_ci'][1], lang, 1)})" if bo else "")),
            ("k.r2", f"R² = {_fmt(L['r2'], lang, 4)}" + (" (KQ)" if de else " (LSQ)") if L.get("r2") is not None else ""),
            ("k.n", f"n = {best['n']} " + ("Proben" if de else "specimens")),
            ("k.size", (("σ₀ beim zweiten Volumen" if de else "σ₀ at the second volume")
                        + f" = {_fmt(res['size']['sigma2'], lang, 1)}") if res.get("size") else "")]
    _rows(ax, show, rows)
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    fig.tight_layout()
    return fig


def fig_crack(cr: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    c = cr["curve"]
    ax.plot(c["sigma"], c["a_mm"], color=COLORS[0], lw=1.2)
    _put(ax.plot([cr["sigma"]], [cr["a_c_mm"]], "o", color=COLORS[1], ms=4), "punkt", show)
    ax.set_yscale("log")
    _ax(ax, "σ [MPa]", ("kritische Risslänge a_c [mm]" if de else "critical crack length a_c [mm]"))
    if _extra(show, "punkt.wert"):
        labstyle.layer(ax.annotate(f"a_c = {_fmt(cr['a_c_mm'], lang, 2)} mm", (cr["sigma"], cr["a_c_mm"]), xytext=(6, 5),
                                   textcoords="offset points", fontsize=7, color=COLORS[1]), "punkt.wert")
    rows = [("k.KIc", f"K_Ic = {_g(cr['KIc'], lang)} MPa√m"), ("k.sigma", f"σ = {_g(cr['sigma'], lang)} MPa"),
            ("k.Y", f"Y = {_g(cr['Y'], lang)}")]
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Härte
def fig_hp(hp: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(4.8, 3.3))
    x, y = np.asarray(hp["x"]), np.asarray(hp["y"])
    names = numbered(len(x))
    out = _left_out(names, options, show, "gerade") if hp.get("d_um") else set()
    inc = np.array([v not in out for v in names], bool)
    if out:
        keep = np.flatnonzero(inc)
        hp = {**hp, **HD.hall_petch([hp["d_um"][k] for k in keep], [hp["y"][k] for k in keep])}
    _put(ax.plot(x[inc], y[inc], "o", color=COLORS[0], ms=4), "punkte", show)
    xs = np.linspace(0, x.max() * 1.1, 10)
    _put(ax.plot(xs, hp["sigma0"] + hp["k"] * xs, color=COLORS[1], lw=1), "gerade", show)
    _ax(ax, "d^(−½) [m^(−½)]", ("Streckgrenze [MPa]" if _de(lang) else "Yield strength [MPa]"))
    _hollow(ax, [(v, x[k], y[k]) for k, v in enumerate(names) if v in out], "punkte", lang, COLORS[0])
    if _on(show, "punkte") and _on(show, "gerade"):
        _clickable(ax, options, zip(names, x, y))
    rows = [("k.gl", f"σ_y = {_g(hp['sigma0'], lang)} MPa {_signed(hp['k'], lang, 3)} MPa√m · d^(−½)"),
            ("k.r2", f"R² = {_fmt(hp['r2'], lang, 4)}" if hp.get("r2") is not None else ""),
            ("k.n", f"n = {hp['n']}" if hp.get("n") else "")]
    if _rows(ax, show, rows):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Korrosion, Kriechen
_REF_SHORT = {"she": "SHE", "sce": "SCE", "agcl_sat": "Ag|AgCl", "agcl_3m": "Ag|AgCl (3 M)", "agcl_35m": "Ag|AgCl (3,5 M)",
              "hgo_1m": "Hg|HgO", "mse_sat": "MSE", "cse": "CSE"}
J_UNITS = {"uA": (1.0, "µA/cm²"), "mA": (1e-3, "mA/cm²"), "A": (1e-6, "A/cm²")}


def ref_short(ref: str | None, lang: str = "de") -> str:
    s = _REF_SHORT.get(ref or "", "")
    return s if _de(lang) else s.replace("3,5", "3.5")


def _pot_scale(ref, options, lang: str):
    """Verschiebung der Potentiale und Achsenname nach der Option ``skala`` (mess | sce | she); ``{u}`` steht für die Einheit."""
    from labcalc import polarisation as PZ
    sk = (options or {}).get("skala") or "mess"
    r = PZ.references().get(ref or "")
    if sk == "mess" or r is None:
        name = ref_short(ref, lang)
        return 0.0, (f"E vs. {name} [{{u}}]" if name else "E [{u}]")
    shift = float(r["E_vs_SHE"]) - (PZ.SCE_VS_SHE if sk == "sce" else 0.0)
    return shift, ("E vs. SCE [{u}]" if sk == "sce" else "E vs. SHE [{u}]")


def bv_curve(res: dict):
    """Butler-Volmer-Kurve aus der Anpassung um E_corr (±1,5 Anpassbereiche): (E [V], j [µA/cm²]) oder None."""
    bv = res.get("bv") or {}
    if not bv or bv.get("error") or bv.get("Ecorr") is None:
        return None
    w = float(res.get("eta_fit") or 0.02) * 1.5
    E = np.linspace(bv["Ecorr"] - w, bv["Ecorr"] + w, 121)
    j = bv["icorr"] * (10 ** ((E - bv["Ecorr"]) / (bv["ba"] / 1e3)) - 10 ** (-(E - bv["Ecorr"]) / (bv["bc"] / 1e3)))
    return E, j


def fig_tafel(res: dict, lang: str = "de", show=None, options=None):
    """Polarisationskurve E über lg|i| (oder gedreht) mit Tafel-Geraden, Korrosionspunkt und, je nach Wahl, Passivbereich,
    Durchbruch, Fenstern, ausgeschlossenen Punkten, Transienten, Butler-Volmer-Kurve und Ruhepotential."""
    de = _de(lang)
    opt = options or {}
    flip = opt.get("achsen") == "lgi-E"
    jf, jlab = J_UNITS.get(opt.get("strom") or "uA", J_UNITS["uA"])
    dE, elab = _pot_scale(res.get("ref"), opt, lang)
    fig, ax = plt.subplots(figsize=(5.6, 3.9))

    def XY(x, y):
        return (y, x) if flip else (x, y)

    def P(x, y, *a, **k):
        return ax.plot(*XY(x, y), *a, **k)

    def hspan(lo, hi, **k):                                   # Potentialband
        return ax.axvspan(lo, hi, **k) if flip else ax.axhspan(lo, hi, **k)

    def hline(v, **k):                                        # Potentiallinie
        return ax.axvline(v, **k) if flip else ax.axhline(v, **k)

    def vline(v, **k):                                        # Stromdichtelinie
        return ax.axhline(v, **k) if flip else ax.axvline(v, **k)

    def ptext(Ev, text, pid, x=0.02, ha="left", dy=3):       # Beschriftung an einem Potential, am Rand der Achsen
        tr = ax.get_xaxis_transform() if flip else ax.get_yaxis_transform()
        kw = {"x": Ev, "y": x, "rotation": 90, "va": "bottom" if ha == "left" else "top", "ha": "left"} if flip \
            else {"x": x, "y": Ev, "va": "bottom", "ha": ha}
        labstyle.layer(ax.text(**kw, s=text, transform=tr, fontsize=6.5, color=INK), pid)

    E = np.asarray(res["curve"]["E"], float) + dE
    j = np.asarray(res["curve"]["j"], float)
    ok = np.abs(j) > 0
    aj = np.abs(j[ok]) * jf
    P(aj, E[ok], color=COLORS[0], lw=1.0, label=("Messung" if de else "Measured"))
    rc = res.get("refcurve")
    if rc and _on(show, "referenz"):
        rE = np.asarray(rc["curve"]["E"], float) + dE
        rj = np.abs(np.asarray(rc["curve"]["j"], float))
        rok = rj > 0
        _put(P(rj[rok] * jf, rE[rok], color=MUTED, lw=1.0, ls=(0, (4, 2)),
               label=("Referenz: " if de else "reference: ") + str(rc.get("name") or "")[:28]), "referenz", show)
    lg = np.linspace(math.log10(res["icorr"]) - 0.3, math.log10(np.abs(j[ok]).max()), 20)
    _put(P(10 ** lg * jf, res["fit_a"]["a"] + res["fit_a"]["b"] * lg + dE, ls="--", color=COLORS[1], lw=0.9,
           label=f"β_a = {_fmt(res['ba'], lang, 0)} mV/dec"), "tafel", show)
    _put(P(10 ** lg * jf, res["fit_c"]["a"] + res["fit_c"]["b"] * lg + dE, ls="--", color=COLORS[2], lw=0.9,
           label=f"β_c = {_fmt(res['bc'], lang, 0)} mV/dec"), "tafel", show)
    Ec, ic = res["Ecorr"] + dE, res["icorr"] * jf
    pas, br, fl = res.get("passive"), res.get("breakdown"), res.get("flags") or {}
    eta = res.get("eta") or [0.05, 0.15]
    E0 = float(res.get("E_corr_input", res["Ecorr"])) + dE
    if _extra(show, "fenster"):
        labstyle.layer([hspan(E0 + eta[0], E0 + eta[1], color=COLORS[1], alpha=0.10, lw=0,
                              label=(f"Tafel-Fenster η = {_g(eta[0] * 1e3, lang)} … {_g(eta[1] * 1e3, lang)} mV" if de
                                     else f"Tafel windows η = {_g(eta[0] * 1e3, lang)} … {_g(eta[1] * 1e3, lang)} mV")),
                        hspan(E0 - eta[1], E0 - eta[0], color=COLORS[2], alpha=0.10, lw=0)], "fenster")
    if _extra(show, "rp") and res.get("Rp"):
        labstyle.layer(hspan(E0 - 0.01, E0 + 0.01, color=COLORS[6], alpha=0.15, lw=0,
                             label=(f"R_p-Fenster ±10 mV: R_p = {_g(res['Rp'], lang)} Ω·cm²" if de
                                    else f"R_p window ±10 mV: R_p = {_g(res['Rp'], lang)} Ω·cm²")), "rp")
    if pas and _on(show, "passiv"):
        _put(hspan(pas["E0"] + dE, pas["E1"] + dE, color=COLORS[3], alpha=0.12, lw=0,
                   label=("passiv" if de else "passive") + f": i_pass = {_g(pas['j_pass'], lang)} µA/cm²"), "passiv", show)
        if _extra(show, "passiv.wert"):
            ptext((pas["E0"] + pas["E1"]) / 2 + dE, f"i_pass = {_g(pas['j_pass'], lang)} µA/cm²", "passiv.wert")
    if br and _on(show, "durchbruch"):
        _put(hline(br["E_b"] + dE, color=COLORS[4], lw=1.0, ls=":",
                   label=f"E_b({_g(br['level'], lang)} µA/cm²) = {_fmt(br['E_b'] + dE, lang, 3)} V"), "durchbruch", show)
        if _extra(show, "durchbruch.wert"):
            ptext(br["E_b"] + dE, f"E_b = {_fmt(br['E_b'] + dE, lang, 3)} V", "durchbruch.wert", x=0.98, ha="right")
    cy = res.get("cyclic")
    if cy and _on(show, "ruecklauf"):
        rj, rE = np.abs(np.asarray(cy["rev"]["j"], float)), np.asarray(cy["rev"]["E"], float)
        good = rj > 0
        _put(P(rj[good] * jf, rE[good] + dE, color=COLORS[7], lw=1.0, label=("Rücklauf" if de else "Reverse scan")), "ruecklauf", show)
    if cy and cy.get("E_prot") is not None and _on(show, "eprot"):
        _put(hline(cy["E_prot"] + dE, color=COLORS[7], lw=1.0, ls=(0, (6, 3)),
                   label=f"E_prot = {_fmt(cy['E_prot'] + dE, lang, 3)} V"), "eprot", show)
    if _extra(show, "jb"):
        labstyle.layer(vline(res.get("j_b", 100.0) * jf, color=COLORS[4], lw=0.8, ls="-.",
                             label=(f"Kriterium |i| = {_g(res.get('j_b', 100.0), lang)} µA/cm²" if de
                                    else f"criterion |i| = {_g(res.get('j_b', 100.0), lang)} µA/cm²")), "jb")
    curve = bv_curve(res)
    if curve is not None and _extra(show, "bv"):
        Eb_, jb_ = curve
        good = np.abs(jb_) > 0
        labstyle.layer(P(np.abs(jb_[good]) * jf, Eb_[good] + dE, color=COLORS[6], lw=1.2, label="Butler-Volmer"), "bv")
    tp = res.get("transient_pts")
    if tp and _extra(show, "transienten"):
        labstyle.layer(P(np.abs(tp["j"]) * jf, np.asarray(tp["E"]) + dE, "^", mfc="none", mec=COLORS[5], ms=5, lw=0,
                         label=(f"Stromtransienten ({len(tp['E'])})" if de else f"current transients ({len(tp['E'])})")), "transienten")
    ocp = res.get("ocp")
    if ocp and _extra(show, "ocp"):
        labstyle.layer(hline(ocp["E_end"] + dE, color=MUTED, lw=0.9, ls=(0, (1, 2)),
                             label=f"E_OCP = {_fmt((ocp['E_end'] + dE) * 1e3, lang, 1)} mV"), "ocp")
    if fl.get("n_over") and _on(show, "marken"):
        _put(P(np.abs(fl["over"]["j"]) * jf, np.asarray(fl["over"]["E"]) + dE, "x", color=INK, ms=5, mew=1.0, lw=0,
               label=("Überlast (Gerät)" if de else "overload (instrument)")), "marken", show)
    if fl.get("n_lost") and _on(show, "marken"):
        _put(P(np.abs(fl["lost"]["j"]) * jf, np.asarray(fl["lost"]["E"]) + dE, "s", mfc="none", mec=MUTED, ms=4, lw=0,
               label=("Potential nicht gehalten" if de else "potential not held")), "marken", show)
    _put(P([ic], [Ec], "o", color=INK, ms=4), "ecorr", show)
    if flip:
        ax.set_yscale("log")
        _ax(ax, elab.format(u="V"), f"|i| [{jlab}]")
    else:
        ax.set_xscale("log")
        _ax(ax, f"|i| [{jlab}]", elab.format(u="V"))
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    if _extra(show, "ecorr.wert"):
        labstyle.layer(ax.annotate(f"E_corr = {_fmt(Ec, lang, 3)} V\ni_corr = {_g(res['icorr'], lang)} µA/cm²",
                                   XY(ic, Ec), xytext=(7, 5), textcoords="offset points", fontsize=6.5, color=INK), "ecorr.wert")
    bv = res.get("bv") or {}
    ide = res.get("ident") or {}
    top = (ide.get("candidates") or [None])[0]
    n_ex = int(fl.get("n_over", 0) + fl.get("n_lost", 0))
    rows = [("k.Ecorr", f"E_corr = {_fmt(Ec, lang, 3)} V"), ("k.icorr", f"i_corr = {_g(res['icorr'], lang)} µA/cm²"),
            ("k.r2", f"R² = {_fmt(res['r2_a'], lang, 3)} (a), {_fmt(res['r2_c'], lang, 3)} (c)" if res.get("r2_a") is not None else ""),
            ("k.Rp", f"R_p = {_g(res['Rp'], lang)} Ω·cm²" if res.get("Rp") else ""),
            ("k.rate", (("Abtragsrate" if de else "Corrosion rate") + f" = {_g(res['rate']['mm_a'], lang)} mm/a") if res.get("rate") else ""),
            ("k.bv", (f"Butler-Volmer: i_corr = {_g(bv['icorr'], lang)} µA/cm², β_a = {_fmt(bv['ba'], lang, 0)}, "
                      f"β_c = {_fmt(bv['bc'], lang, 0)} mV/dec") if bv and not bv.get("error") else ""),
            ("k.passiv", (("Passivbereich" if de else "Passive range") + f" {_fmt(pas['E0'] + dE, lang, 2)} … {_fmt(pas['E1'] + dE, lang, 2)} V") if pas else ""),
            ("k.Eb", f"E_b = {_fmt(br['E_b'] + dE, lang, 3)} V" if br else
             ((f"kein Durchbruch bis {_fmt(res['E_max'] + dE, lang, 2)} V" if de else f"no breakdown up to {_fmt(res['E_max'] + dE, lang, 2)} V")
              if res.get("E_max") is not None else "")),
            ("k.trans", ((f"{res['transients']} Stromtransienten" if de else f"{res['transients']} current transients")
                         if res.get("transients") else "")),
            ("k.zyklisch", (((("Hysterese positiv" if de else "positive hysteresis") if cy["hysteresis"] == "positive"
                              else ("Hysterese negativ" if de else "negative hysteresis"))
                             + (f", E_prot = {_fmt(cy['E_prot'] + dE, lang, 3)} V" if cy.get("E_prot") is not None else ""))
                            if cy else "")),
            ("k.ocp", (f"E_OCP = {_fmt((ocp['E_end'] + dE) * 1e3, lang, 1)} mV, E_corr − E_OCP = {_fmt(ocp['dE_corr'] * 1e3, lang, 1)} mV")
             if ocp and ocp.get("dE_corr") is not None else ""),
            ("k.ident", ((("Einordnung: " if de else "Classification: ") + (top["de"] if de else top["en"]) + f" ({_g(top['score'] * 100, lang, 2)} %)")
                         if top else "")),
            ("k.n", (f"Tafel: {res.get('n_a', 0)} + {res.get('n_c', 0)} Punkte, {n_ex} ausgeschlossen" if de
                     else f"Tafel: {res.get('n_a', 0)} + {res.get('n_c', 0)} points, {n_ex} excluded"))]
    _rows(ax, show, rows)
    _legend(ax)
    fig.tight_layout()
    return fig


_SHAPE = {"ennobling": ("steigt (Deckschichtbildung)", "rises (film growth)"), "activating": ("fällt (Aktivierung)", "falls (activation)"),
          "peak": ("durchläuft ein Maximum", "passes a maximum"), "flat": ("bleibt flach", "stays flat")}


def fig_ocp(ocp: dict, lang: str = "de", show=None, options=None):
    """Ruhepotential über der Zeit mit dem Mittelungsfenster und dem Endwert; nach Wahl Driftgerade, Driftgrenze,
    Gerätewert, Extremwert und das E_corr der Polarisation."""
    de = _de(lang)
    opt = options or {}
    tmin = opt.get("zeit") == "min"
    tf = 1 / 60 if tmin else 1.0
    dE, elab = _pot_scale(ocp.get("ref"), opt, lang)
    fig, ax = plt.subplots(figsize=(5.4, 3.4))
    t = np.asarray(ocp["curve"]["t"], float) * tf
    E = (np.asarray(ocp["curve"]["E"], float) + dE) * 1e3
    ax.plot(t, E, color=COLORS[0], lw=1.0, label=("Messung" if de else "Measured"))
    t0 = float(ocp.get("t0", t[-1] / tf - ocp["window_s"])) * tf
    t1 = float(t[-1])
    Eend = (ocp["E_end"] + dE) * 1e3
    if _on(show, "fenster"):
        _put(ax.axvspan(t0, t1, color=COLORS[3], alpha=0.12, lw=0,
                        label=(f"Fenster {_g(ocp['window_s'], lang)} s" if de else f"window {_g(ocp['window_s'], lang)} s")), "fenster", show)
    if _on(show, "endwert"):
        _put(ax.axhline(Eend, color=INK, lw=0.9, ls="--", label=f"E_OCP = {_fmt(Eend, lang, 1)} mV"), "endwert", show)
        if _extra(show, "endwert.wert"):
            labstyle.layer(ax.text(0.02, Eend, f"E_OCP = {_fmt(Eend, lang, 1)} mV", transform=ax.get_yaxis_transform(),
                                   fontsize=6.5, va="bottom", ha="left", color=INK), "endwert.wert")
    tt = np.array([t0, t1])
    if _extra(show, "gerade"):
        labstyle.layer(ax.plot(tt, (ocp["fit"]["a"] + dE + ocp["fit"]["b"] * (tt - t0) / tf) * 1e3, color=COLORS[1], lw=1.0,
                               label=(f"Drift {_fmt(ocp['drift'], lang, 2)} mV/min" if de else f"drift {_fmt(ocp['drift'], lang, 2)} mV/min")), "gerade")
    lim = float(ocp.get("drift_limit") or 1.0)
    if _extra(show, "grenze"):
        slope = lim / 60.0 / tf                                   # mV je Zeiteinheit der Achse
        labstyle.layer(ax.fill_between(tt, Eend - slope * (tt - t1), Eend + slope * (tt - t1), color=COLORS[5], alpha=0.15, lw=0,
                                       label=(f"Driftgrenze ±{_g(lim, lang)} mV/min" if de else f"drift limit ±{_g(lim, lang)} mV/min")), "grenze")
    if ocp.get("E_device") is not None and _extra(show, "geraet"):
        labstyle.layer(ax.axhline((ocp["E_device"] + dE) * 1e3, color=COLORS[2], lw=0.9, ls=":",
                                  label=(f"laut Gerät {_fmt((ocp['E_device'] + dE) * 1e3, lang, 1)} mV" if de
                                         else f"per instrument {_fmt((ocp['E_device'] + dE) * 1e3, lang, 1)} mV")), "geraet")
    if ocp.get("Ecorr_pdp") is not None and _extra(show, "ecorr"):
        labstyle.layer(ax.axhline((ocp["Ecorr_pdp"] + dE) * 1e3, color=COLORS[4], lw=0.9, ls="-.",
                                  label=(f"E_corr der Polarisation {_fmt((ocp['Ecorr_pdp'] + dE) * 1e3, lang, 1)} mV" if de
                                         else f"E_corr of the scan {_fmt((ocp['Ecorr_pdp'] + dE) * 1e3, lang, 1)} mV")), "ecorr")
    if _extra(show, "extrem") and len(E):
        k = int(np.argmax(E)) if (E.max() - Eend) >= (Eend - E.min()) else int(np.argmin(E))
        word = ("Maximum" if k == int(np.argmax(E)) else "Minimum")
        tu = "min" if tmin else "s"
        labstyle.layer(ax.plot([t[k]], [E[k]], "D", color=COLORS[4], ms=5, zorder=5,
                               label=f"{word} {_fmt(E[k], lang, 1)} mV " + ("bei" if de else "at") + f" t = {_g(t[k], lang)} {tu}"), "extrem")
    _ax(ax, "t [min]" if tmin else "t [s]", elab.format(u="mV"))
    shape = _SHAPE.get(ocp.get("shape") or "flat", _SHAPE["flat"])
    rows = [("k.drift", (f"Drift = {_fmt(ocp['drift'], lang, 2)} mV/min" if de else f"drift = {_fmt(ocp['drift'], lang, 2)} mV/min")),
            ("k.n", f"n = {ocp['n']}"),
            ("k.stabil", ((f"stabil (|Drift| ≤ {_g(lim, lang)} mV/min)" if de else f"stable (|drift| ≤ {_g(lim, lang)} mV/min)") if ocp.get("stable")
                          else (f"nicht stabil (Grenze {_g(lim, lang)} mV/min)" if de else f"not stable (limit {_g(lim, lang)} mV/min)"))),
            ("k.form", ("Verlauf " if de else "record ") + (shape[0] if de else shape[1])),
            ("k.dE", f"E_corr − E_OCP = {_fmt(ocp['dE_corr'] * 1e3, lang, 1)} mV" if ocp.get("dE_corr") is not None else ""),
            ("k.dauer", (f"Dauer {_g(ocp['t_total'], lang)} s" if de else f"length {_g(ocp['t_total'], lang)} s") if ocp.get("t_total") is not None else ""),
            ("k.spanne", (f"E = {_fmt((ocp['E_min'] + dE) * 1e3, lang, 1)} … {_fmt((ocp['E_max'] + dE) * 1e3, lang, 1)} mV")
             if ocp.get("E_min") is not None else "")]
    _rows(ax, show, rows)
    _legend(ax)
    fig.tight_layout()
    return fig


def fig_cpt(cp: dict, lang: str = "de", show=None, options=None):
    """Temperaturrampe (ASTM G150): |i| über T mit dem Stromkriterium und der kritischen Lochfrasstemperatur."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    T = np.asarray(cp["curve"]["T"], float)
    j = np.abs(np.asarray(cp["curve"]["j"], float))
    ok = j > 0
    ax.plot(T[ok], j[ok], color=COLORS[0], lw=1.0, label=("Messung" if de else "Measured"))
    lv = float(cp["level"])
    if _on(show, "kriterium"):
        _put(ax.axhline(lv, color=COLORS[4], lw=0.9, ls="-.", label=(f"Kriterium |i| = {_g(lv, lang)} µA/cm²" if de
                                                                      else f"criterion |i| = {_g(lv, lang)} µA/cm²")), "kriterium", show)
    r = cp.get("result")
    if r and _on(show, "cpt"):
        _put(ax.axvline(r["CPT"], color=INK, lw=1.0, ls=":", label=f"CPT = {_fmt(r['CPT'], lang, 1)} °C"), "cpt", show)
    ax.set_yscale("log")
    _ax(ax, "T [°C]", "|i| [µA/cm²]")
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    rows = [("k.cpt", (f"CPT = {_fmt(r['CPT'], lang, 1)} °C ({_g(lv, lang)} µA/cm², {_g(cp['hold_s'], lang)} s)" if r else
                       ((f"Kriterium bis {_fmt(cp['T_range'][1], lang, 1)} °C nicht erreicht" if de
                         else f"criterion not met up to {_fmt(cp['T_range'][1], lang, 1)} °C") if cp.get("T_range") else "")))]
    _rows(ax, show, rows)
    _legend(ax)
    fig.tight_layout()
    return fig


def _e_axis(ref, lang: str) -> str:
    """Potentialachse mit der Bezugselektrode der Messung, sofern bekannt."""
    name = ref_short(ref, lang)
    return f"E vs. {name} [V]" if name else "E [V]"


def fig_couple(ev: dict, lang: str = "de", show=None, options=None, ref=None):
    """Galvanische Kopplung zweier gemessener Kurven (Evans-Diagramm): E über |I| = A·|j| beider Elektroden, das
    Kopplungspotential und der galvanische Strom."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.8))
    nm1 = "Probe" if de else "Sample"
    nm2 = ev.get("name") or ("Partner" if de else "Partner")
    for cur, col, nm in ((ev["self"], COLORS[0], nm1), (ev["partner"], COLORS[1], nm2)):
        I = np.abs(np.asarray(cur["I"], float))
        E = np.asarray(cur["E"], float)
        ok = I > 0
        ax.plot(I[ok], E[ok], color=col, lw=1.0, label=f"{nm} |I|")
    Ec, Ig = ev["E_couple"], ev["I_galv"]
    if _on(show, "ecouple"):
        _put(ax.axhline(Ec, color=INK, lw=0.9, ls=":", label=f"E_c = {_fmt(Ec, lang, 3)} V"), "ecouple", show)
    if _on(show, "igalv"):
        _put(ax.axvline(Ig, color=COLORS[4], lw=0.9, ls="-.", label=f"I_g = {_g(Ig, lang)} µA"), "igalv", show)
        _put(ax.plot([Ig], [Ec], "o", color=COLORS[4], ms=5, zorder=5)[0], "igalv", show)
    ax.set_xscale("log")
    _ax(ax, "|I| [µA]", _e_axis(ref, lang))
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    an = nm1 if ev["anode"] == 1 else nm2
    rows = [("k.anode", (f"Anode: {an}, j = {_g(ev['j_anode'], lang)} µA/cm²" if de else f"anode: {an}, j = {_g(ev['j_anode'], lang)} µA/cm²")),
            ("k.flaeche", (f"Flächen {_g(ev['areas'][0], lang)} / {_g(ev['areas'][1], lang)} cm²" if de
                           else f"areas {_g(ev['areas'][0], lang)} / {_g(ev['areas'][1], lang)} cm²"))]
    _rows(ax, show, rows)
    _legend(ax, below=True)
    fig.tight_layout()
    return fig


def fig_overlay(ov: dict, lang: str = "de", show=None, options=None, ref=None):
    """Mehrere Proben in einem Bild (EC-5): E über |i| je Kurve, E_corr jeder Kurve markiert, auf Wunsch E_b; Mittelwert
    und Streuung als Zeilen der Legende."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.6, 4.0))
    st = ov["stats"]
    for k, s in enumerate(ov["samples"]):
        col = COLORS[k % len(COLORS)]
        j = np.abs(np.asarray(s["curve"]["j"], float))
        E = np.asarray(s["curve"]["E"], float)
        ok = j > 0
        ax.plot(j[ok], E[ok], color=col, lw=1.0 if k else 1.4, label=str(s.get("label") or s.get("name") or k + 1)[:32])
        if _on(show, "ecorr"):
            _put(ax.plot([s["icorr"]], [s["Ecorr"]], "o", color=col, ms=4.5, mec=INK, mew=0.5, zorder=5)[0], "ecorr", show)
        if _extra(show, "eb") and s.get("Eb") is not None and ok.any():
            o = np.argsort(E[ok])                                  # E_b auf der eigenen Kurve (anodischer Ast)
            labstyle.layer(ax.plot([float(np.interp(s["Eb"], E[ok][o], j[ok][o]))], [s["Eb"]], "D", color=col, ms=4.5, mec=INK, mew=0.5, zorder=5), "eb")
    if _on(show, "mittel") and st["Ecorr"]["mean"] is not None:
        _put(ax.axhline(st["Ecorr"]["mean"], color=INK, lw=0.8, ls=":", label=(f"E_corr Mittel {_fmt(st['Ecorr']['mean'], lang, 3)} V" if de
                                                                              else f"E_corr mean {_fmt(st['Ecorr']['mean'], lang, 3)} V")), "mittel", show)
    ax.set_xscale("log")
    _ax(ax, "|i| [µA/cm²]", _e_axis(ref, lang))
    ax.grid(True, which="minor", color=GRIDC, lw=0.3)
    e, lg = st["Ecorr"], st["lg_icorr"]
    rows = [("k.n", (f"n = {st['n']} Kurven" if de else f"n = {st['n']} curves"))]
    if e.get("s") is not None:
        rows.append(("k.ecorr", f"E_corr = {_fmt(e['mean'], lang, 3)} ± {_fmt(e['s'], lang, 3)} V (s)"))
    if lg.get("s") is not None:
        rows.append(("k.icorr", (f"i_corr geom. Mittel {_g(st['icorr_gm'], lang)} µA/cm², Faktor {_g(st['icorr_factor'], lang)}" if de
                                 else f"i_corr geom. mean {_g(st['icorr_gm'], lang)} µA/cm², factor {_g(st['icorr_factor'], lang)}")))
    if st["Eb"].get("s") is not None:
        rows.append(("k.eb", f"E_b = {_fmt(st['Eb']['mean'], lang, 3)} ± {_fmt(st['Eb']['s'], lang, 3)} V (s, n = {st['Eb']['n']})"))
    _rows(ax, show, rows)
    _legend(ax, below=True)
    fig.tight_layout()
    return fig


def fig_series(g: dict, lang: str = "de", show=None, options=None):
    """Galvanische Reihe in Meerwasser: je Werkstoff die Spanne in V vs. SCE als Balken, das Paar hervorgehoben, das
    gemessene E_corr als senkrechte Linie."""
    from labcalc import galvanic as GV
    de = _de(lang)
    rows_ = GV.series()
    pair = {g["anode"]["id"]: COLORS[3], g["cathode"]["id"]: COLORS[1]}
    fig, ax = plt.subplots(figsize=(5.8, 6.4))
    for k, r in enumerate(rows_):
        y = len(rows_) - 1 - k
        hit = r["id"] in pair
        ax.plot(r["E"], [y, y], color=pair.get(r["id"], "#9aa3ad"), lw=6 if hit else 4,
                solid_capstyle="butt")
    ax.set_yticks(range(len(rows_)))
    ax.set_yticklabels([(r["de"] if de else r["en"]) for r in reversed(rows_)], fontsize=6.5)
    if _on(show, "paar"):
        _put(ax.plot([], [], color=COLORS[3], lw=6, label=("Anode: " if de else "anode: ") + (g["anode"]["de"] if de else g["anode"]["en"]))[0], "paar", show)
        _put(ax.plot([], [], color=COLORS[1], lw=6, label=("Kathode: " if de else "cathode: ") + (g["cathode"]["de"] if de else g["cathode"]["en"]))[0], "paar", show)
    if g.get("Ecorr_sce") is not None and _on(show, "ecorr"):
        _put(ax.axvline(g["Ecorr_sce"], color=INK, lw=1.0, ls=":", label=f"E_corr ({'gemessen' if de else 'measured'}) = {_fmt(g['Ecorr_sce'], lang, 3)} V"), "ecorr", show)
    _ax(ax, "E vs. SCE [V]", "")
    env = {"harsh": ("rauh", "harsh"), "normal": ("normal", "normal"), "controlled": ("klimatisiert", "controlled")}[g["environment"]]
    rows = [("k.dE", f"ΔE = {_fmt(g['dE'], lang, 2)} V ({_fmt(g['dE_min'], lang, 2)} … {_fmt(g['dE_max'], lang, 2)} V)"),
            ("k.grenze", (f"Grenze {env[0]} {_fmt(g['limit'], lang, 2)} V: {'verträglich' if g['compatible'] else 'nicht verträglich'}" if de
                          else f"limit {env[1]} {_fmt(g['limit'], lang, 2)} V: {'compatible' if g['compatible'] else 'not compatible'}"))]
    _rows(ax, show, rows)
    _legend(ax, below=True)
    fig.tight_layout()
    return fig


PB_FILL = {"metal": "#c9d6e3", "aq": "#f2cfc7", "solid": "#cfe5cf"}


def fig_pourbaix(pb: dict, lang: str = "de", show=None, options=None):
    """Potential-pH-Diagramm: Felder je Spezies (Immunität blau, Korrosion rot, Passivierung grün), Wasserlinien, das
    gemessene E_corr beim angegebenen pH. Kleine Felder ohne Namen; die Legende steht unter dem Diagramm."""
    from matplotlib.patches import Polygon
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    x0, x1 = pb["pH"]
    y0, y1 = pb["E"]
    KN = {"metal": ("Immunität", "immunity"), "aq": ("Korrosion", "corrosion"), "solid": ("Passivierung", "passivation")}
    seen = set()
    for r in pb["regions"]:
        lab = KN[r["kind"]][0 if de else 1] if r["kind"] not in seen else None
        seen.add(r["kind"])
        ax.add_patch(Polygon(r["poly"], closed=True, facecolor=PB_FILL[r["kind"]], edgecolor=INK, lw=0.7, label=lab))
        if _on(show, "namen") and not r["small"]:
            _put(ax.text(*r["label_at"], r["label"], ha="center", va="center", fontsize=8, color=INK, clip_on=True), "namen", show)
    if _on(show, "wasser"):
        xs = np.array([x0, x1])
        for k, (a, b) in enumerate((pb["water"]["H2"], pb["water"]["O2"])):
            _put(ax.plot(xs, a + b * xs, color=COLORS[0], lw=0.9, ls="--",
                         label=("Wasserlinien H₂ / O₂" if de else "water lines H₂ / O₂") if k == 0 else None)[0], "wasser", show)
    p = pb["point"]
    if _on(show, "punkt"):
        _put(ax.plot([p["pH"]], [p["E"]], "o", color=COLORS[4], ms=6, mec=INK, mew=0.6, zorder=6,
                     label=f"E_corr = {_fmt(p['E'], lang, 3)} V vs. SHE, pH {_fmt(p['pH'], lang, 1)}")[0], "punkt", show)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    _ax(ax, "pH", "E vs. SHE [V]")
    small = [r["label"] for r in pb["regions"] if r["small"]]
    reg = {"immunity": ("Immunität", "immunity"), "corrosion": ("Korrosion", "corrosion"),
           "passivation": ("Passivierung möglich", "passivation possible")}[p["region"]]
    rows = [("k.feld", (f"Feld {p['label']}: {reg[0]}" if de else f"field {p['label']}: {reg[1]}")),
            ("k.aktiv", (f"gelöst: a = {_g(pb['a'], lang)}" if de else f"dissolved: a = {_g(pb['a'], lang)}")
             + ((", schmale Felder: " if de else ", narrow fields: ") + ", ".join(small) if small else ""))]
    _rows(ax, show, rows)
    _legend(ax, below=True)
    fig.tight_layout()
    return fig


def fig_signatures(res: dict, lang: str = "de", show=None, options=None):
    """Einordnung des Metalls: je Klasse die Fenster der Signaturtabelle als Balken (oben E_corr bzw. i_corr, unten
    schraffiert E_b bzw. i_pass), eingefärbt nach dem Urteil, und die gemessenen Werte als senkrechte Linien."""
    from matplotlib.patches import Patch
    de = _de(lang)
    opt = options or {}
    ide = res["ident"]
    cands = ide.get("candidates") or []
    obs = ide.get("observed") or {}
    mode = opt.get("merkmal") or ("E" if ide.get("scale_known") else "i")
    if mode == "E" and not ide.get("scale_known"):
        mode = "i"
    n = len(cands)
    fig, ax = plt.subplots(figsize=(5.6, 0.36 * n + 1.9))
    VC = {"ok": COLORS[3], "weak": COLORS[5], "no": MUTED, "na": GRIDC}
    k1, k2 = ("Ecorr", "Eb") if mode == "E" else ("icorr", "ipass")
    ys, labels = [], []
    for k, c in enumerate(cands):
        y = n - 1 - k
        ys.append(y)
        short = (c.get("short") or [c["de"], c["en"]])[0 if de else 1]
        labels.append(f"{short}  {_g(c['score'] * 100, lang, 2)} %" if _extra(show, "wert") else short)
        w, v = c.get("windows") or {}, c["verdicts"]
        w1, w2 = w.get(k1), w.get(k2)
        if isinstance(w1, list):
            _put(list(ax.barh(y + 0.19, w1[1] - w1[0], left=w1[0], height=0.34, color=VC[v[k1]], alpha=0.85, lw=0)), "fenster", show)
        if isinstance(w2, list):
            _put(list(ax.barh(y - 0.19, w2[1] - w2[0], left=w2[0], height=0.34, color=VC[v[k2]], alpha=0.85, lw=0,
                              hatch="////", edgecolor="white")), "fenster", show)
        elif mode == "E" and w2 == "none":
            _put(ax.text(0.99, y - 0.19, "kein Durchbruch" if de else "no breakdown", transform=ax.get_yaxis_transform(),
                         fontsize=6, color=MUTED, ha="right", va="center"), "fenster", show)
    if mode == "E":
        vals = [("E_corr", obs.get("Ecorr_sce"), "-", 3, "V"), ("E_b", obs.get("Eb_sce"), ":", 3, "V")]
    else:
        vals = [("i_corr", obs.get("icorr"), "-", None, "µA/cm²"), ("i_pass", obs.get("ipass"), ":", None, "µA/cm²")]
    for name, x, ls, nd, u in vals:
        if x is not None and math.isfinite(float(x)) and (mode == "E" or x > 0):
            _put(ax.axvline(x, color=INK, lw=1.1, ls=ls, label=f"{name} = {_fmt(x, lang, nd) if nd is not None else _g(x, lang)} {u}"),
                 "beobachtet", show)
    if mode == "E" and _extra(show, "transpassiv"):
        labstyle.layer(ax.axvline(1.0, color=COLORS[4], lw=0.8, ls="-.",
                                  label=("transpassiv oberhalb +1 V" if de else "transpassive above +1 V")), "transpassiv")
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, fontsize=7)
    ax.set_ylim(-0.7, n - 0.3)
    if mode == "i":
        ax.set_xscale("log")
    _ax(ax, "E vs. SCE [V]" if mode == "E" else "|i| [µA/cm²]", None)
    ax.grid(False, axis="y")
    hands = [Patch(color=VC["ok"], label=("im Fenster" if de else "inside the window")),
             Patch(color=VC["weak"], label=("am Rand" if de else "at the edge")),
             Patch(color=VC["no"], label=("ausserhalb" if de else "outside")),
             Patch(facecolor="#ffffff", edgecolor=MUTED, hatch="////",
                   label=(("unterer Balken: E_b" if mode == "E" else "unterer Balken: i_pass") if de
                          else ("lower bar: E_b" if mode == "E" else "lower bar: i_pass")))]
    top = cands[0] if cands else None
    rows = [("k.top", ((("Beste Klasse: " if de else "Best class: ") + (top["de"] if de else top["en"]) + f" ({_g(top['score'] * 100, lang, 2)} %)")
                       if top else "")),
            ("k.n", (f"{n} Klassen, {ide.get('electrolyte', '')}" if de else f"{n} classes, {ide.get('electrolyte', '')}"))]
    _rows(ax, show, rows)
    h, lab = ax.get_legend_handles_labels()
    _legend(ax, fontsize=6.5, below=True, handles=hands + h)        # die Balken füllen die Breite: immer unter der Achse
    fig.tight_layout()
    return fig


def fig_lmp(lmp: dict, lang: str = "de", show=None, options=None, predict=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.5))
    P, sig = np.asarray(lmp["P"]), 10 ** np.asarray(lmp["lg_sigma"])
    names = numbered(len(P))
    data = lmp.get("rows")
    out = _left_out(names, options, show, "kurve") if data else set()
    inc = np.array([v not in out for v in names], bool)
    lost = False
    if out:
        keep = np.flatnonzero(inc)
        new = CC.lmp_fit([data["s"][k] for k in keep], [data["T"][k] for k in keep], [data["t"][k] for k in keep],
                         None if lmp["C_fitted"] else lmp["C"], lmp["deg"])
        lmp = {**new, "curve": CC.lmp_curve(new)}
        P = (np.asarray(data["T"]) + 273.15) * (new["C"] + np.log10(data["t"]))      # mit angepasstem C wandern alle Punkte
        if predict and predict.get("t_h"):
            again = CC.lmp_predict(new, predict["s"], predict["T"]) if predict.get("T") is not None else {}
            lost = not again.get("t_h")
            predict = None if lost else {**predict, **again}
    _put(ax.plot(P[inc], sig[inc], "o", color=COLORS[0], ms=4), "punkte", show)
    _put(ax.plot(lmp["curve"]["P"], lmp["curve"]["sigma"], color=COLORS[1], lw=1.1), "kurve", show)
    ax.set_yscale("log")
    _ax(ax, f"P = T (C + lg t_r), C = {_fmt(lmp['C'], lang, 1)}", "σ [MPa]")
    if _extra(show, "vorhersage") and predict and predict.get("t_h"):
        labstyle.layer(ax.plot([predict["P"]], [predict["s"]], "D", color=COLORS[2], ms=5, zorder=5,
                               label=("Vorhersage" if de else "Prediction") + f": t_r = {_g(predict['t_h'], lang)} h"), "vorhersage")
    elif lost:
        _gone(ax, show, "vorhersage")
    _hollow(ax, [(v, P[k], sig[k]) for k, v in enumerate(names) if v in out], "punkte", lang, COLORS[0])
    if _on(show, "punkte") and _on(show, "kurve"):
        _clickable(ax, options, zip(names, P, sig))
    terms = []
    deg = len(lmp["coef"]) - 1
    for k, c in enumerate(lmp["coef"]):
        pw = deg - k
        var = "" if pw == 0 else (" · p" if pw == 1 else f" · p^{pw}")
        terms.append((_g(c, lang, 4) if k == 0 else _signed(c, lang)) + var)
    rows = [("k.gl", "lg σ = " + " ".join(terms) + " (p = P/1000)"), ("k.C", ("C angepasst" if de else "C fitted") + f" = {_fmt(lmp['C'], lang, 2)}"
                                                                      if lmp.get("C_fitted") else f"C = {_fmt(lmp['C'], lang, 2)}"),
            ("k.r2", f"R² = {_fmt(lmp['r2'], lang, 4)}" if lmp.get("r2") is not None else ""),
            ("k.n", f"n = {lmp['n']}" if lmp.get("n") else "")]
    if _rows(ax, show, rows) or _extra(show, "vorhersage") and predict and predict.get("t_h"):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def fig_norton(nt: dict, lang: str = "de", show=None, options=None):
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    pts = nt["points"]
    ids = norton_names(pts)
    out = _left_out(ids.values(), options, show, "gerade")
    if out:
        kept = [p for i, p in enumerate(pts) if ids[i] not in out]
        nt = {**CC.norton_fit([p["rate"] for p in kept], [p["s"] for p in kept], [p["T"] for p in kept]), "points": pts}
    Ts = sorted({p["T"] for p in pts})
    gone = []
    for k, T in enumerate(Ts):
        P = [p for p in pts if p["T"] == T]
        s = np.array([p["s"] for p in P])
        here = [p for i, p in enumerate(pts) if p["T"] == T and ids[i] not in out]
        _put(ax.plot([p["s"] for p in here], [p["rate"] for p in here], "o", color=COLORS[k % len(COLORS)], ms=4,
                     label=f"{T:g} °C"), "punkte", show)
        ss = np.linspace(s.min() * 0.9, s.max() * 1.1, 10)
        Q = (nt.get("Q_kJ") or 0) * 1e3
        lg = nt["lgA"] + nt["n"] * np.log10(ss) - (Q / (8.314462618 * (T + 273.15) * math.log(10)) if Q else 0)
        _put(ax.plot(ss, 10 ** lg, color=COLORS[k % len(COLORS)], lw=0.9), "gerade", show)
        gone.append(([(ids[i], p["s"], p["rate"]) for i, p in enumerate(pts) if p["T"] == T and ids[i] in out],
                     COLORS[k % len(COLORS)]))
    ax.set_xscale("log")
    ax.set_yscale("log")
    _ax(ax, "σ [MPa]", ("Kriechrate ε̇ [1/h]" if _de(lang) else "Creep rate ε̇ [1/h]"))
    named = True
    for group, color in gone:
        _hollow(ax, group, "punkte", lang, color, named=named)
        named = named and not group
    if _on(show, "punkte") and _on(show, "gerade"):
        _clickable(ax, options, [(ids[i], p["s"], p["rate"]) for i, p in enumerate(pts)])
    rows = [("k.n", f"n = {_fmt(nt['n'], lang, 2)}"),
            ("k.Q", f"Q = {_g(nt['Q_kJ'], lang)} kJ/mol" if nt.get("Q_kJ") is not None else ""),
            ("k.lgA", f"lg A = {_g(nt['lgA'], lang, 4)}"),
            ("k.r2", f"R² = {_fmt(nt['r2'], lang, 4)}" if nt.get("r2") is not None else "")]
    _rows(ax, show, rows)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- Elektrochemie (EC-10)
def _iscale(vals):
    """Faktor und Einheit für Ströme, so dass die grössten Werte zwischen 1 und 1000 liegen."""
    m = max((abs(float(v)) for v in vals if v is not None and math.isfinite(float(v))), default=0.0)
    for f, u in ((1.0, "A"), (1e3, "mA"), (1e6, "µA"), (1e9, "nA")):
        if m * f >= 1:
            return f, u
    return 1e9, "nA"


def _done(fig):
    """Layout, dann die Legenden unter die Achse: so auch im Bild, das der Bericht ohne Wahl speichert."""
    fig.tight_layout()
    labstyle.legends_below(fig)
    return fig


def _room(ax, top=0.0, bottom=0.0):
    """Platz für Beschriftungen an den Kennwerten innerhalb der Achse."""
    y0, y1 = ax.get_ylim()
    h = y1 - y0
    ax.set_ylim(y0 - bottom * h, y1 + top * h)


def _mark(ax, x, y, text, color, pid, show=None, below=None):
    """Kennwert an seinem Punkt: Raute und Beschriftung. Die Beschriftung zeigt zur Mitte der Achse hin, damit sie im Bild
    bleibt; ``below`` setzt sie unter den Punkt."""
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    right = (x - x0) / ((x1 - x0) or 1) > 0.55
    low = below if below is not None else (y - y0) / ((y1 - y0) or 1) > 0.6
    arts = ax.plot([x], [y], "D", color=color, ms=4.5, zorder=6)
    arts.append(ax.annotate(text, (x, y), xytext=(-7 if right else 7, -9 if low else 7), textcoords="offset points",
                            fontsize=7, color=color, ha="right" if right else "left", va="top" if low else "bottom", zorder=7,
                            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85)))
    return _put(arts, pid, show)


def fig_cv(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    E, I = np.asarray(res["curve"]["E"], float), np.asarray(res["curve"]["I"], float)
    f, u = _iscale(I)
    _put(ax.plot(E, I * f, color=COLORS[0], lw=1.0, label=("Zyklus " if de else "Cycle ") + str(res["cycle"]) if res.get("cycle") else
                 ("Messung" if de else "Measurement")), "kurve", show)
    _ax(ax, "E [V]", f"I [{u}]")
    pk = res.get("peaks") or {}
    _room(ax, 0.22, 0.22)
    for side, col, name, below in (("anodic", COLORS[1], "E_pa", False), ("cathodic", COLORS[2], "E_pc", True)):
        p = pk.get(side)
        if not p:
            continue
        b, a = p["baseline"]
        if _extra(show, "basis"):
            lo, hi = (min(E), p["E"]) if side == "anodic" else (p["E"], max(E))
            xs = np.linspace(lo, hi, 20)
            labstyle.layer(ax.plot(xs, (a + b * xs) * f, "--", color=col, lw=0.8, label=("Grundlinie " if de else "Baseline ") + name), "basis")
            labstyle.layer(ax.plot([p["E"], p["E"]], [(a + b * p["E"]) * f, p["i"] * f], ":", color=col, lw=0.9), "basis")
        _mark(ax, p["E"], p["i"] * f, f"{name} = {_fmt(p['E'], lang, 3)} V\ni_p = {_g(p['ip'] * f, lang)} {u}", col, "peaks", show, below=below)
    rows = [("k.dEp", f"ΔE_p = {_fmt(pk['dEp'] * 1e3, lang, 0)} mV" if pk.get("dEp") is not None else ""),
            ("k.Ehalf", f"E½ = {_fmt(pk['E_half'], lang, 3)} V" if pk.get("E_half") is not None else ""),
            ("k.ratio", f"|i_pc/i_pa| = {_fmt(pk['ratio'], lang, 2)}" if pk.get("ratio") is not None else ""),
            ("k.v", f"v = {_g(res['v'] * 1e3, lang)} mV/s" if res.get("v") else "")]
    _rows(ax, show, rows)
    _legend(ax, below=True)
    return _done(fig)


def fig_rs(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    rs = res["rs"]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x = np.sqrt(np.asarray(rs["v"], float))
    y = np.asarray(rs["ip"], float) * 1e6
    _put(ax.plot(x, y, "o", color=COLORS[0], ms=4.5, label="i_p" + (" (Eingabe)" if de else " (input)")), "punkte", show)
    xs = np.linspace(0, x.max() * 1.08, 20)
    _put(ax.plot(xs, (rs["intercept"] + rs["slope"] * xs) * 1e6, color=COLORS[1], lw=1.0,
                 label=("Gerade, D = " if de else "Line, D = ") + _g(rs["D"], lang) + " cm²/s"), "gerade", show)
    ax.set_xlim(left=0)
    _ax(ax, r"$\sqrt{v}$ [(V/s)$^{1/2}$]", r"$i_p$ [µA]")
    _rows(ax, show, [("k.r2", f"R² = {_fmt(rs['r2'], lang, 4)}" if rs.get("r2") is not None else ""),
                     ("k.s", ("Steigung = " if de else "Slope = ") + _g(rs["slope"] * 1e6, lang) + " µA/(V/s)^½")])
    _legend(ax, below=True)
    return _done(fig)


def _eis_fine(res: dict):
    """Modell auf einem feinen Frequenzraster für die Linie (die Punkte der Messung bleiben die Punkte)."""
    from labcalc import eis as EI
    f = np.asarray(res["data"]["f"], float)
    ff = np.logspace(np.log10(f.min()), np.log10(f.max()), 240)[::-1]
    return ff, EI.impedance(res["circuit"], ff, res["params"])


def fig_nyquist(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 4.0))
    d = res["data"]
    zr, zi = np.asarray(d["Zre"], float), -np.asarray(d["Zim"], float)
    ff, Zf = _eis_fine(res)
    _put(ax.plot(zr, zi, "o", color=COLORS[0], ms=3.5, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(ax.plot(Zf.real, -Zf.imag, color=COLORS[1], lw=1.1, label=("Modell " if de else "Model ") + res["circuit"]), "modell", show)
    ax.set_aspect("equal", adjustable="datalim")
    _ax(ax, "Z' [Ω]", "−Z'' [Ω]")
    from labcalc import eis as EI
    for k, dv in enumerate(res.get("derived") or []):
        z = EI.impedance(res["circuit"], [dv["f_peak"]], res["params"])[0]
        _mark(ax, z.real, -z.imag, f"f = {_g(dv['f_peak'], lang)} Hz\nR = {_g(dv['Rct'], lang)} Ω", COLORS[2 + k % 4], "scheitel", show,
              below=False)
    rows = [(f"k.{n}", f"{n} = {_g(res['params'][n], lang)}") for n in res["names"]]
    rows.append(("k.chi", f"χ²_red = {_g(res['chi2_red'], lang)}" if res.get("chi2_red") is not None else ""))
    _rows(ax, show, rows)
    _legend(ax, below=True)
    return _done(fig)


def fig_bode(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(5.0, 4.4), sharex=True)
    d = res["data"]
    f = np.asarray(d["f"], float)
    Z = np.asarray(d["Zre"], float) + 1j * np.asarray(d["Zim"], float)
    ff, Zf = _eis_fine(res)
    _put(a1.plot(f, np.abs(Z), "o", color=COLORS[0], ms=3.5, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(a1.plot(ff, np.abs(Zf), color=COLORS[1], lw=1.1, label=("Modell " if de else "Model ") + res["circuit"]), "modell", show)
    _put(a2.plot(f, -np.degrees(np.angle(Z)), "o", color=COLORS[0], ms=3.5, mfc="none"), "punkte", show)
    _put(a2.plot(ff, -np.degrees(np.angle(Zf)), color=COLORS[1], lw=1.1), "modell", show)
    for ax in (a1, a2):
        ax.set_xscale("log")
    a1.set_yscale("log")
    from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
    a1.yaxis.set_major_locator(LogLocator(subs=(1.0, 2.0, 5.0)))
    a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: _g(v, lang, 2)))
    a1.yaxis.set_minor_formatter(NullFormatter())
    _ax(a1, None, "|Z| [Ω]")
    a2.set_ylim(top=a2.get_ylim()[1] * 1.22)
    _ax(a2, "f [Hz]", "−φ [°]")
    for k, dv in enumerate(res.get("derived") or []):
        if _on(show, "scheitel"):
            _put(a2.axvline(dv["f_peak"], color=COLORS[2 + k % 4], lw=0.8, ls="--"), "scheitel", show)
            _put(a2.annotate(f"{_g(dv['f_peak'], lang)} Hz", (dv["f_peak"], a2.get_ylim()[1]), xytext=(3, -3), textcoords="offset points",
                             fontsize=7, color=COLORS[2 + k % 4], ha="left", va="top"), "scheitel", show)
    _legend(a1, below=True)
    return _done(fig)


def fig_zyklen(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    rows = res["cycles"]
    spec = bool(res.get("mass"))
    key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(5.2, 4.4), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    k = np.array([r["cycle"] for r in rows], float)
    qd = np.array([r[key + "_dis"] for r in rows], float)
    qc = np.array([r[key + "_ch"] for r in rows], float)
    _put(a1.plot(k, qc, "s", color=COLORS[2], ms=3.5, mfc="none", label="Laden" if de else "Charge"), "laden", show)
    _put(a1.plot(k, qd, "o", color=COLORS[0], ms=4, label="Entladen" if de else "Discharge"), "entladen", show)
    fd = res.get("fade")
    if fd and qd[0] > 0:
        scale = qd[0] / rows[0]["Q_dis"] if rows[0]["Q_dis"] else 1.0
        _put(a1.plot(k, (fd["intercept"] + fd["slope"] * k) * scale, "--", color=COLORS[1], lw=0.9,
                     label=("Gerade: " if de else "Line: ") + _g(fd["loss_pct_per_cycle"], lang) + (" %/Zyklus" if de else " %/cycle")), "gerade", show)
        lim = fd["limit"] * qd[0]
        eol = ""
        if fd.get("cycle_at_limit") is not None:
            eol = (" bei Zyklus " if de else " at cycle ") + _fmt(fd["cycle_at_limit"], lang, 0) + (
                (" (extrapoliert)" if de else " (extrapolated)") if fd.get("extrapolated") else "")
        label = f"{_fmt(fd['limit'] * 100, lang, 0)} %" + eol
        if np.nanmin(qd) <= 1.1 * lim:                           # nahe an den Daten: als Linie
            _put(a1.axhline(lim, color=MUTED, lw=0.8, ls=":", label=label), "grenze", show)
        else:                                                    # weit darunter: die Linie würde die Daten zusammendrücken
            _put(a1.plot([], [], " ", label=label), "grenze", show)
    _ax(a1, None, f"{key} [{unit}]")
    ce = np.array([(r["CE"] or np.nan) * 100 for r in rows], float)
    _put(a2.plot(k, ce, "o-", color=COLORS[3], ms=3.5, lw=0.8, label="CE"), "ce", show)
    if any(r.get("EE") for r in rows):
        _put(a2.plot(k, [(r.get("EE") or np.nan) * 100 for r in rows], "^-", color=COLORS[4], ms=3.5, lw=0.8, label="EE"), "ee", show)
    _ax(a2, "Zyklus" if de else "Cycle", ("Effizienz [%]" if de else "Efficiency [%]"))
    from matplotlib.ticker import MaxNLocator
    a2.xaxis.set_major_locator(MaxNLocator(integer=True))
    _legend(a1, below=True)
    _legend(a2, below=True)
    return _done(fig)


def fig_dqdv(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    dq = res["dqdv"]
    for kind, col, sign, name in (("charge", COLORS[1], 1, "Laden" if de else "Charge"),
                                  ("discharge", COLORS[0], -1, "Entladen (negativ)" if de else "Discharge (negative)")):
        d = dq.get(kind)
        if not d:
            continue
        _put(ax.plot(d["U"], sign * np.asarray(d["dQdV"], float), color=col, lw=1.0, label=name), "kurven", show)
    ax.axhline(0, color=MUTED, lw=0.6)
    _ax(ax, "U [V]", "dQ/dU [mAh/V]")
    _room(ax, 0.15, 0.15)
    for kind, col, sign in (("charge", COLORS[1], 1), ("discharge", COLORS[0], -1)):
        for p in (dq.get(kind) or {}).get("peaks", [])[:4]:
            _mark(ax, p["U"], sign * p["dQdV"], f"{_fmt(p['U'], lang, 3)} V", col, "peaks", show, below=sign < 0)
    _legend(ax, below=True)
    return _done(fig)


def fig_cottrell(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x, y = np.asarray(res["fitpts"]["x"], float), np.asarray(res["fitpts"]["y"], float)
    f, u = _iscale(y)
    _put(ax.plot(x, y * f, "o", color=COLORS[0], ms=3, mfc="none", label="|I| " + ("im Zeitfenster" if de else "in the time window")), "punkte", show)
    ct = res.get("cottrell")
    if ct:
        xs = np.linspace(0, x.max() * 1.05, 20)
        _put(ax.plot(xs, (ct["intercept"] + ct["slope"] * xs) * f, color=COLORS[1], lw=1.0,
                     label=("Gerade, D = " if de else "Line, D = ") + _g(ct["D"], lang) + " cm²/s"), "gerade", show)
        _rows(ax, show, [("k.r2", f"R² = {_fmt(ct['r2'], lang, 4)}" if ct.get("r2") is not None else "")])
    ax.set_xlim(left=0)
    _ax(ax, r"$t^{-1/2}$ [s$^{-1/2}$]", f"|I| [{u}]")
    _legend(ax, below=True)
    return _done(fig)


def fig_polar(res: dict, lang: str = "de", show=None, options=None):
    """Polarisationskurve U über i mit der angepassten Kurve und der Spannung bei der Bezugsstromdichte."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    c = res["curve"]
    i, U = np.asarray(c["i"], float), np.asarray(c["U"], float)
    _put(ax.plot(i, U, "o", color=COLORS[0], ms=3, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(ax.plot(i, np.asarray(c["U_fit"], float), color=COLORS[1], lw=1.2,
                 label=("Anpassung nach Kim et al." if de else "Fit after Kim et al.") if res["device"] == "fuelcell"
                 else ("Anpassung Tafel + Widerstand" if de else "Fit Tafel + resistance")), "modell", show)
    w = res["water"]
    for k, v, ls in (("rev", w["E_rev"], "--"), ("tn", w["E_tn"], ":")):
        if _extra(show, "k." + k):
            labstyle.layer(ax.axhline(v, color=COLORS[3], lw=0.8, ls=ls,
                                      label=(f"E_rev = {_fmt(v, lang, 3)} V" if k == "rev" else f"E_tn = {_fmt(v, lang, 3)} V")), "k." + k)
    _ax(ax, "i [A/cm²]", "U [V]")
    _room(ax, 0.12, 0.12)
    below = True                                                   # unter der Kurve ist Platz: fällt (Zelle) oder steigt konkav (Elektrolyse)
    _mark(ax, res["i_at"], res["U_at"], f"U = {_fmt(res['U_at'], lang, 3)} V\ni = {_g(res['i_at'], lang)} A/cm²", COLORS[2], "bezug", show, below=below)
    f = res["fit"]
    rows = [("k.b", f"b = {_fmt(f['b'] * 1e3, lang, 1)} mV/dec"), ("k.R", f"R = {_g(f['R'], lang)} Ω·cm²"),
            ("k.eff", (f"η_HHV = {_fmt(100 * res['eff']['hhv'], lang, 1)} %"))]
    _rows(ax, show, rows)
    ax.set_xlim(left=0)
    _legend(ax, below=True)
    return _done(fig)


def fig_power(res: dict, lang: str = "de", show=None, options=None):
    """Leistungsdichte P = U·i über i mit dem Maximum."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    c = res["curve"]
    i, P = np.asarray(c["i"], float), np.asarray(c["P"], float)
    _put(ax.plot(i, P, "o-", color=COLORS[0], ms=2.5, lw=0.9, mfc="none", label="P = U·i"), "kurve", show)
    _ax(ax, "i [A/cm²]", "P [W/cm²]")
    _room(ax, 0.22, 0.0)
    pw = res["power"]
    _mark(ax, pw["i_Pmax"], pw["P_max"], f"P_max = {_fmt(pw['P_max'], lang, 3)} W/cm²\ni = {_g(pw['i_Pmax'], lang)} A/cm²", COLORS[2], "pmax", show, below=False)   # über dem Maximum liegt keine Kurve
    _rows(ax, show, [("k.u", f"U(P_max) = {_fmt(pw['U_Pmax'], lang, 3)} V")])
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    _legend(ax, below=True)
    return _done(fig)


def close(fig):
    plt.close(fig)


# ----------------------------------------------------------------------------- Struktur (Szenen, Skizzen, Wärmebehandlung)
def _scene_proj(sc: dict, rx: float = -0.3, ry: float = 0.55):
    """Projektion wie auf der Seite: x rechts, z oben, y in die Tiefe. Gibt (Q[n, 3], Mittelpunkt) zurück."""
    A = np.asarray(sc.get("atoms") or np.zeros((0, 4)), float).reshape(-1, 4)
    cen = np.asarray(sc.get("center") or (A[:, :3].mean(0) if len(A) else [0, 0, 0]), float)

    def P(X):
        X = np.asarray(X, float).reshape(-1, 3)
        x, y, z = X[:, 0] - cen[0], X[:, 2] - cen[2], X[:, 1] - cen[1]
        cx, sx, cy, sy = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry)
        x1, z1 = cy * x + sy * z, -sy * x + cy * z
        return np.stack([x1, cx * y - sx * z1, sx * y + cx * z1], 1)
    return A, P


def _mix(c: str, w: str, f: float) -> str:
    try:
        a = [int(c[k:k + 2], 16) for k in (1, 3, 5)]
        b = [int(w[k:k + 2], 16) for k in (1, 3, 5)]
    except (ValueError, TypeError, IndexError):
        return c
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(a, b))


def draw_scene(ax, sc: dict, lang: str = "de", legend: bool = True, rx: float = -0.3, ry: float = 0.55):
    """Atome, Bindungen, Polyeder und Zelle einer Szene (struktur bzw. gitter) in 2D-Achsen, nach Tiefe sortiert."""
    from matplotlib.patches import Circle
    de = _de(lang)
    A, P = _scene_proj(sc, rx, ry)
    kinds = sc.get("kinds") or []
    shrink = 0.45 if sc.get("frame") else 1.0
    Q = P(A[:, :3]) if len(A) else np.zeros((0, 3))
    K = A[:, 3].astype(int) if len(A) else np.zeros(0, int)
    dz = max(1.0, float(np.abs(Q[:, 2]).max()) if len(Q) else 1.0)
    items = [(Q[n, 2], 0, n) for n in range(len(Q))]
    for i, j in sc.get("bonds") or []:
        items.append(((Q[i, 2] + Q[j, 2]) / 2 - 0.4, 1, (i, j)))
    for pz in sc.get("polys") or []:
        for f in pz.get("faces") or []:
            idx = [pz["v"][k] for k in f]
            items.append((float(Q[idx, 2].mean()) - 0.2, 2, (idx, pz.get("color", MUTED))))
    vac = np.asarray(sc.get("vacancies") or np.zeros((0, 3)), float).reshape(-1, 3)
    QV = P(vac) if len(vac) else np.zeros((0, 3))
    for n in range(len(QV)):
        items.append((QV[n, 2], 3, n))
    items.sort(key=lambda x: x[0])
    span = float(np.ptp(Q[:, :2], 0).max()) if len(Q) > 1 else 4.0
    bw = max(0.6, min(2.6, 70.0 / max(span, 1)))
    shade = len(Q) < 1500
    host_r = next((k["r"] for k in kinds if k.get("role") == "host"), kinds[0]["r"] if kinds else 1.0)
    for z, (_, typ, d) in enumerate(items):
        zo = 2 + z * 1e-3
        if typ == 2:
            idx, col = d
            ax.add_patch(Polygon(Q[idx, :2], closed=True, facecolor=col, edgecolor=col, alpha=0.2, lw=0.5, zorder=zo))
        elif typ == 1:
            i, j = d
            m = (Q[i, :2] + Q[j, :2]) / 2
            for a, b, k in ((Q[i, :2], m, kinds[K[i]]), (m, Q[j, :2], kinds[K[j]])):
                ax.plot([a[0], b[0]], [a[1], b[1]], color=_mix(k["color"], "#7a7a7a", 0.45), lw=bw, solid_capstyle="round",
                        alpha=0.4 if k.get("role") == "out" else 0.95, zorder=zo)
        elif typ == 3:
            ax.add_patch(Circle(QV[d, :2], host_r * shrink, facecolor="none", edgecolor=INK, lw=0.7, ls="--", zorder=zo))
        else:
            k = kinds[K[d]]
            r = k["r"] * shrink * (0.88 + 0.12 * Q[d, 2] / dz)
            out, occ = k.get("role") == "out", k.get("role") == "occ"
            ax.add_patch(Circle(Q[d, :2], r, facecolor=k["color"], edgecolor=INK if occ else _mix(k["color"], "#000000", 0.45),
                                lw=0.35, ls="--" if occ else "-", alpha=0.4 if out else 0.8 if occ else 1, zorder=zo))
            if shade and not out:
                ax.add_patch(Circle(Q[d, :2] + np.array([-0.3, 0.3]) * r, 0.38 * r, facecolor="white", edgecolor="none",
                                    alpha=0.35, zorder=zo + 1e-4))
    cell = sc.get("cell")
    if cell:
        C = P(cell["corners"])
        for a, b in cell["edges"]:
            ax.plot(*np.stack([C[a, :2], C[b, :2]], 1), color=COLORS[1], lw=1.3, zorder=50)
    for lb in sc.get("labels") or []:
        q = P([lb["p"]])[0]
        ax.text(q[0], q[1], lb["text"], ha="center", va="center", fontsize=7, color=INK, zorder=51,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    pts = [Q[:, :2]] + ([P(cell["corners"])[:, :2]] if cell else [])
    allp = np.concatenate(pts) if len(Q) or cell else np.zeros((1, 2))
    pad = 1.0 + (max(k["r"] for k in kinds) * shrink if kinds else 0)
    ax.set_xlim(allp[:, 0].min() - pad, allp[:, 0].max() + pad)
    ax.set_ylim(allp[:, 1].min() - pad, allp[:, 1].max() + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    if legend:
        from matplotlib.lines import Line2D
        cnt: dict = {}
        for k in K:
            nm = kinds[k]["name"]
            cnt.setdefault(nm, [kinds[k]["color"], 0])[1] += 1
        h = [Line2D([], [], ls="", marker="o", ms=6, mfc=c, mec=_mix(c, "#000000", 0.45), mew=0.4, label=f"{nm} · {n}")
             for nm, (c, n) in cnt.items()]
        if len(vac):
            h.append(Line2D([], [], ls="", marker="o", ms=6, mfc="none", mec=INK, label=("Leerstelle" if de else "Vacancy")))
        if sc.get("polys"):
            h.append(Line2D([], [], ls="", marker="^", ms=6, mfc=MUTED, alpha=0.4, mec=MUTED,
                            label=("Koordinationspolyeder" if de else "Coordination polyhedra")))
        if cell:
            h.append(Line2D([], [], color=COLORS[1], lw=1.3, label=("Elementarzelle" if de else "Unit cell")))
        ax.legend(handles=h[:14], fontsize=6.5, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))


def draw_sketch(ax, sk: dict, lang: str = "de", legend: bool = True, lw_scale: float = 0.5):
    """Gefügeskizze im Einheitsquadrat (Elemente wie auf der Seite)."""
    from matplotlib.collections import LineCollection, PatchCollection
    from matplotlib.patches import Circle, Patch, Rectangle

    def clip_patch(poly):
        cp = Polygon(np.asarray(poly, float), closed=True, transform=ax.transData)
        return cp

    def draw(it, clip=None):
        arts = []
        sw = float(it.get("sw", 1)) * lw_scale
        op = it.get("op")
        t = it.get("t")
        if t == "poly":
            st = it.get("stroke")
            arts.append(ax.add_patch(Polygon(np.asarray(it["p"], float), closed=True, facecolor=it.get("fill") or "none",
                                             edgecolor=st if st and st != "none" else "none", lw=sw, alpha=op, joinstyle="round")))
        elif t == "circle":
            arts.append(ax.add_patch(Circle(it["c"], it["r"], facecolor=it.get("fill") or "none",
                                            edgecolor=it.get("stroke") or "none", lw=sw, alpha=op)))
        elif t in ("line", "pline"):
            p = np.asarray(it["p"], float)
            arts += ax.plot(p[:, 0], p[:, 1], color=it.get("stroke") or INK, lw=sw, alpha=op, solid_capstyle="round")
        elif t == "dots":
            p = np.asarray(it["p"], float)
            arts.append(ax.add_collection(PatchCollection([Circle(q[:2], it["r"]) for q in p], facecolor=it.get("fill"),
                                                          edgecolor="none", alpha=op)))
        elif t == "dashes":
            h = it["len"] / 2
            segs = [[(q[0] - math.cos(q[2]) * h, q[1] - math.sin(q[2]) * h), (q[0] + math.cos(q[2]) * h, q[1] + math.sin(q[2]) * h)]
                    for q in it["p"]]
            arts.append(ax.add_collection(LineCollection(segs, colors=it.get("stroke"), linewidths=sw, alpha=op, capstyle="round")))
        elif t == "hatch":
            from . import struktur as SK
            lc = ax.add_collection(LineCollection(SK.hatch_lines(it), colors=it.get("stroke"), linewidths=sw, alpha=op))
            lc.set_clip_path(clip_patch(it["poly"]))
            arts.append(lc)
            if clip is not None:
                pass                                  # Schraffur ist schon auf das Korn begrenzt
            return arts
        elif t == "clip":
            cp = clip_patch(it["poly"])
            for x in it.get("items") or []:
                for a in draw(x):
                    a.set_clip_path(cp)
            return arts
        elif t == "text":
            arts.append(ax.text(it["p"][0], it["p"][1], it.get("text", ""), ha="center", va="center", fontsize=7,
                                color=it.get("fill") or INK))
        if clip is not None:
            for a in arts:
                a.set_clip_path(clip)
        return arts

    ax.add_patch(Rectangle((0, 0), 1, 1, facecolor="white", edgecolor="none", zorder=0))
    for it in sk.get("items") or []:
        draw(it)
    ax.add_patch(Rectangle((0, 0), 1, 1, facecolor="none", edgecolor=MUTED, lw=0.8, zorder=60, clip_on=False))
    sc = sk.get("scale")
    if sc:
        ax.add_patch(Rectangle((0.02, 0.02), max(sc["len"], 0.1) + 0.04, 0.085, facecolor="white", alpha=0.85, edgecolor="none", zorder=61))
        ax.plot([0.04, 0.04 + sc["len"]], [0.04, 0.04], color=INK, lw=2.2, zorder=62, solid_capstyle="butt")
        ax.text(0.04, 0.06, sc["label"], fontsize=6.5, color=INK, va="bottom", zorder=62)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.set_axis_off()
    if legend and sk.get("legend"):
        h = [Patch(facecolor=e["color"], edgecolor=MUTED, lw=0.4, label=e["label"]) for e in sk["legend"] if e.get("label")]
        ax.legend(handles=h, fontsize=6.5, frameon=False, loc="upper left", bbox_to_anchor=(1.02, 1.0))


def _panel_tag(p: dict, de: bool) -> str:
    if p.get("kind") == "sketch":
        return "Skizze, schematisch, nicht massstäblich" if de else "Sketch, schematic, not to scale"
    if p.get("phase"):
        return "Elementarzelle aus Strukturdaten" if de else "Unit cell from structure data"
    return "Modell" if de else "Model"


def fig_panel(p: dict, lang: str = "de", note: str = ""):
    """Eine Ansicht des Werkzeugs struktur als Abbildung."""
    de = _de(lang)
    if p.get("kind") == "sketch":
        fig, ax = plt.subplots(figsize=(6.0, 3.9))
        fig.subplots_adjust(left=0.02, right=0.6, top=0.97, bottom=0.05)
        draw_sketch(ax, p["sketch"], lang)
    else:
        fig, ax = plt.subplots(figsize=(6.0, 4.4))
        fig.subplots_adjust(left=0.01, right=0.66, top=0.98, bottom=0.04)
        draw_scene(ax, p["scene"], lang)
    _tag(fig, _panel_tag(p, de) + (f" · {note}" if note else ""))
    return fig


def fig_temper_path(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(6.2, 3.0))
    prof = np.asarray(res["profile"], float)
    ax.plot(prof[:, 0], prof[:, 1], color=COLORS[0], lw=1.6)
    keys = [f for f in res["frames"] if not f.get("inter")]            # Zwischenbilder nur als kleine Punkte
    for f in res["frames"]:
        if f.get("inter"):
            _put(ax.plot(f["t"], f["T"], ".", color=COLORS[1], ms=2.5, alpha=0.6, zorder=4), "zwischen", show)
    for n, f in enumerate(keys):
        _put(ax.plot(f["t"], f["T"], "o", color=COLORS[1], ms=5, zorder=5), "bilder", show)
        _put(ax.annotate(str(n + 1), (f["t"], f["T"]), textcoords="offset points", xytext=(4, 5), fontsize=7, color=INK),
             "bilder.nr", show, "bilder")
        if _extra(show, "bilder.name") and f.get("label"):
            labstyle.layer(ax.annotate(str(f["label"]), (f["t"], f["T"]), textcoords="offset points", xytext=(4, -9),
                                       fontsize=6, color=MUTED), "bilder.name")
        if _extra(show, "bilder.T") and f.get("T") is not None:
            labstyle.layer(ax.annotate(f"{f['T']:.0f} °C", (f["t"], f["T"]), textcoords="offset points", xytext=(-4, 5),
                                       ha="right", fontsize=6, color=COLORS[1]), "bilder.T")
    _ax(ax, "t [h]", "T [°C]")
    fig.tight_layout()
    _tag(fig, "Heiz- und Abkühlzeiten angenommen" if de else "heating and cooling times assumed")
    return fig


def fig_temper_frames(res: dict, lang: str = "de", view: str = ""):
    """Kleine Vielfache: je Bild der Wärmebehandlung dieselbe Ansicht (gewählte, sonst die erste)."""
    de = _de(lang)
    fr = [f for f in res["frames"] if not f.get("inter")]               # im Bericht nur die Schlüsselbilder
    n = len(fr)
    cols = min(4, n)
    rows = int(math.ceil(n / cols))
    fig, axs = plt.subplots(rows, cols, figsize=(1.75 * cols, 2.2 * rows), squeeze=False)
    sub = None
    for k, f in enumerate(fr):
        ax = axs[k // cols][k % cols]
        ps = f.get("panels") or []
        p = next((q for q in ps if q["id"] == view), None) or next((q for q in ps if q.get("kind") == sub), None) or (ps[0] if ps else None)
        if p is None:
            ax.set_axis_off()
            continue
        sub = sub or p.get("kind")
        if p.get("kind") == "sketch":
            draw_sketch(ax, p["sketch"], lang, legend=False, lw_scale=0.25)
        else:
            draw_scene(ax, p["scene"], lang, legend=False)
        ax.set_title(f"{k + 1}. {f['label']}" + (f"\n{f['T']:.0f} °C" if f.get("T") is not None else ""), fontsize=6.5, color=INK)
    for k in range(n, rows * cols):
        axs[k // cols][k % cols].set_axis_off()
    fig.tight_layout(pad=0.4)
    _tag(fig, "Modell bzw. Skizze, schematisch" if de else "model or sketch, schematic")
    return fig
