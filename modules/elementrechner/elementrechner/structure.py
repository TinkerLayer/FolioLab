"""Strukturbild als Vektorgrafik (ER-402).

Gezeichnet wird aus den 2D-Koordinaten des Molfiles (V2000), das der Editor (OpenChemLib JS) liefert – mit
matplotlib, ohne Zusatzpaket. Kohlenstoff ohne Ladung bleibt unbeschriftet (Skelettformel); Heteroatome, geladene
Atome und isolierte Atome bekommen ihr Symbol mit implizitem Wasserstoff und Ladung. Keil- und Strichbindungen
werden als Keil bzw. gestrichelt gezeichnet.

Lewis-Formel (``draw_lewis``): dieselben Koordinaten, jedes Atom mit Symbol, freie Elektronenpaare als Punkte oder
Striche, ungepaarte Elektronen als Punkt, Ionen in eckigen Klammern mit der Gesamtladung oder mit Formalladungen.
Gezählt wird in labcalc.lewis. Designer und Bericht zeigen dieselbe Zeichnung.
"""
from __future__ import annotations

import base64
import io
import math

import labstyle
from labcalc import lewis as LW

# übliche Wertigkeiten ohne Ladung; mit Ladung: N⁺ 4, O⁻ 1 usw. (isoelektronisch)
VALENCE = {"C": 4, "N": 3, "O": 2, "S": 2, "P": 3, "B": 3, "F": 1, "Cl": 1, "Br": 1, "I": 1, "Si": 4, "Se": 2, "H": 1}
_OLD_CHG = {1: 3, 2: 2, 3: 1, 4: 0, 5: -1, 6: -2, 7: -3}


# Farben der Symbole (Strukturbild und Lewis-Formel), dunkel genug für weisses Papier; alle anderen Elemente schwarz
ELEMENT_COLOR = {"O": "#c0392b", "N": "#1f4fbf", "S": "#a07800", "Cl": "#1d8a3a", "F": "#1d8a3a", "Br": "#8b3a1d", "P": "#c06000",
                 "I": "#7d2a94"}


class MolfileError(ValueError):
    pass


def parse_molfile(text: str) -> dict:
    """V2000-Molfile -> {atoms: [{el, x, y, charge, iso}], bonds: [{a, b, order, stereo}]}."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    idx = next((i for i, ln in enumerate(lines) if "V2000" in ln), None)
    if idx is None:
        raise MolfileError("Kein Molfile (V2000) – Strukturbild nicht möglich")
    cl = lines[idx]
    try:
        na, nb = int(cl[0:3]), int(cl[3:6])
    except ValueError as e:
        raise MolfileError("Molfile: Zählzeile unlesbar") from e
    atoms, bonds = [], []
    for ln in lines[idx + 1: idx + 1 + na]:
        try:
            x, y = float(ln[0:10]), float(ln[10:20])
        except ValueError as e:
            raise MolfileError("Molfile: Atomzeile unlesbar") from e
        el = ln[31:34].strip()
        chg = int(ln[36:39]) if len(ln) >= 39 and ln[36:39].strip() else 0
        atoms.append({"el": el, "x": x, "y": y, "charge": _OLD_CHG.get(chg, 0), "iso": None})
    for ln in lines[idx + 1 + na: idx + 1 + na + nb]:
        try:
            a, b, o = int(ln[0:3]), int(ln[3:6]), int(ln[6:9])
        except ValueError as e:
            raise MolfileError("Molfile: Bindungszeile unlesbar") from e
        st = int(ln[9:12]) if len(ln) >= 12 and ln[9:12].strip() else 0
        bonds.append({"a": a - 1, "b": b - 1, "order": o, "stereo": st})
    for ln in lines[idx + 1 + na + nb:]:
        if ln.startswith("M  END"):
            break
        if ln.startswith("M  CHG") or ln.startswith("M  ISO"):
            f = ln[6:].split()
            n = int(f[0])
            for k in range(n):
                ai, v = int(f[1 + 2 * k]) - 1, int(f[2 + 2 * k])
                atoms[ai]["charge" if ln.startswith("M  CHG") else "iso"] = v
    if not atoms:
        raise MolfileError("Molfile ohne Atome")
    return {"atoms": atoms, "bonds": bonds}


def implicit_h(mol: dict, i: int) -> int:
    a = mol["atoms"][i]
    v = VALENCE.get(a["el"])
    if v is None:
        return 0
    q = a["charge"]
    if a["el"] in ("N", "P", "O", "S", "Se"):
        v += q                                   # N⁺ 4, O⁺ 3, O⁻ 1, N⁻ 2
    elif a["el"] == "B":
        v -= q                                   # Borat 4
    elif a["el"] in ("C", "Si"):
        v -= abs(q)                              # Carbokation/-anion 3
    else:
        v -= abs(q)
    used = sum(min(b["order"], 3) if b["order"] in (1, 2, 3) else 1.5
               for b in mol["bonds"] if i in (b["a"], b["b"]))
    return max(0, int(round(v - used)))


def label(mol: dict, i: int) -> str | None:
    """Beschriftung eines Atoms (matplotlib-mathtext) oder None (Skelett-C)."""
    a = mol["atoms"][i]
    deg = sum(1 for b in mol["bonds"] if i in (b["a"], b["b"]))
    if a["el"] == "C" and not a["charge"] and deg and not a["iso"]:
        return None
    h = implicit_h(mol, i)
    s = a["el"]
    if a["iso"]:
        s = f"$^{{{a['iso']}}}$" + s
    if h:
        s += "H" + (f"$_{{{h}}}$" if h > 1 else "")
    q = a["charge"]
    if q:
        s += "$^{" + (str(abs(q)) if abs(q) > 1 else "") + ("+" if q > 0 else "-") + "}$"
    return s.replace("$$", "")


def draw(molfile: str, ax=None, scale_in: float = 0.45):
    """Strukturbild zeichnen; gibt die Figur zurück (Vektor, wenn als PDF gespeichert)."""
    labstyle.use_agg()
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon

    mol = parse_molfile(molfile)
    A = mol["atoms"]
    xs, ys = [a["x"] for a in A], [a["y"] for a in A]
    lens = [math.dist((A[b["a"]]["x"], A[b["a"]]["y"]), (A[b["b"]]["x"], A[b["b"]]["y"])) for b in mol["bonds"]]
    L = sorted(lens)[len(lens) // 2] if lens else 1.0
    w = (max(xs) - min(xs)) / L + 1.2
    h = (max(ys) - min(ys)) / L + 1.2
    fig = None
    if ax is None:
        fig, ax = plt.subplots(figsize=(min(6.0, max(1.2, w * scale_in)), min(5.0, max(1.0, h * scale_in))))
    labels = [label(mol, i) for i in range(len(A))]
    lw = 1.3
    for b in mol["bonds"]:
        p, q = A[b["a"]], A[b["b"]]
        x1, y1, x2, y2 = p["x"], p["y"], q["x"], q["y"]
        dx, dy = x2 - x1, y2 - y1
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        s1 = 0.28 * L if labels[b["a"]] else 0.0           # Platz für die Beschriftung
        s2 = 0.28 * L if labels[b["b"]] else 0.0
        x1, y1, x2, y2 = x1 + ux * s1, y1 + uy * s1, x2 - ux * s2, y2 - uy * s2
        nx, ny = -uy, ux
        if b["stereo"] == 1:                                # Keil (nach vorn)
            wd = 0.09 * L
            ax.add_patch(Polygon([(x1, y1), (x2 + nx * wd, y2 + ny * wd), (x2 - nx * wd, y2 - ny * wd)],
                                 closed=True, color="black", lw=0))
            continue
        if b["stereo"] == 6:                                # Strichkeil (nach hinten)
            for k in range(1, 7):
                t = k / 6
                wd = 0.09 * L * t
                cx, cy = x1 + dx * t * (1 - (s1 + s2) / d), y1 + dy * t * (1 - (s1 + s2) / d)
                ax.plot([cx + nx * wd, cx - nx * wd], [cy + ny * wd, cy - ny * wd], color="black", lw=0.9)
            continue
        offs = {1: [0.0], 2: [-0.07, 0.07], 3: [-0.11, 0.0, 0.11]}.get(b["order"], [-0.07, 0.07])
        for k, o in enumerate(offs):
            ls = "--" if b["order"] == 4 and k == 1 else "-"
            ax.plot([x1 + nx * o * L, x2 + nx * o * L], [y1 + ny * o * L, y2 + ny * o * L], color="black", lw=lw,
                    ls=ls, solid_capstyle="round")
    for a, lab in zip(A, labels):
        if lab:
            col = ELEMENT_COLOR.get(a["el"], "black")
            ax.text(a["x"], a["y"], lab, ha="center", va="center", fontsize=11, color=col)
    ax.set_aspect("equal")
    ax.set_xlim(min(xs) - 0.6 * L, max(xs) + 0.6 * L)
    ax.set_ylim(min(ys) - 0.6 * L, max(ys) + 0.6 * L)
    ax.axis("off")
    return fig if fig is not None else ax.figure


# ----------------------------------------------------------------------------- Lewis-Formel
LEWIS_OPTIONS = {"pairs": ("dots", "bars", "none"), "charge": ("bracket", "atoms", "both"), "h": ("atoms", "symbol"),
                 "color": ("black", "element")}


def lewis_options(o) -> dict:
    """Wahl des Nutzers; Unbekanntes fällt auf den ersten Wert (Punkte, Klammer, H-Atome einzeln, schwarz) zurück."""
    o = o if isinstance(o, dict) else {}
    return {k: (o.get(k) if o.get(k) in v else v[0]) for k, v in LEWIS_OPTIONS.items()}


def lewis_count(molfile: str, h=None) -> dict:
    """Molfile und H-Zahlen je Atom (vom Editor; sonst aus den üblichen Wertigkeiten) -> Elektronenzählung mit "mol", "h"."""
    mol = parse_molfile(molfile)
    n = len(mol["atoms"])
    if not (isinstance(h, list) and len(h) == n and all(isinstance(x, int) and 0 <= x <= 8 for x in h)):
        h = [implicit_h(mol, i) for i in range(n)]
    return {**LW.count(mol["atoms"], mol["bonds"], h), "mol": mol, "h": h}


def _gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _spread(occ: list[float], k: int, only_pairs: bool) -> list[float]:
    """k Richtungen (Grad) in den Lücken zwischen den besetzten Richtungen, je Lücke gleichmässig verteilt."""
    if k <= 0:
        return []
    if not occ:
        return [(90 + i * 360 / k) % 360 for i in range(k)]
    occ = sorted(a % 360 for a in occ)
    gaps = [[a, (occ[(i + 1) % len(occ)] - a) % 360 or 360, 0] for i, a in enumerate(occ)]
    for _ in range(k):                                     # jede Richtung in die Lücke, in der am meisten Platz bleibt
        best = max(gaps, key=lambda g: (round(g[1] / (g[2] + 2), 3), -round(math.sin(math.radians(g[0] + g[1] / 2)), 3)))
        best[2] += 1
    out = []
    for a, w, m in gaps:
        if w == 360 and m == 2 and only_pairs:             # endständig, zwei Paare: beidseits der Bindung
            out += [(a + 90) % 360, (a + 270) % 360]
        else:
            out += [(a + w * (j + 1) / (m + 1)) % 360 for j in range(m)]
    return out


def _edge(text: str, angle: float, pad: float) -> float:
    """Abstand vom Mittelpunkt des Symbols bis knapp ausserhalb des Textes (Bindungslängen)."""
    a, b = pad + 0.075 * (len(text) - 1), pad
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return 1 / math.hypot(c / a, s / b)


def _charge_text(q: int) -> str:
    return (str(abs(q)) if abs(q) > 1 else "") + ("+" if q > 0 else "\u2212")


def lewis_layout(cnt: dict, opt: dict) -> dict:
    """Lage aller Teile in Bindungslängen: Symbole, H-Atome, Bindungen, Elektronen, Klammern, Ladungen."""
    mol, hs = cnt["mol"], cnt["h"]
    A, B = mol["atoms"], mol["bonds"]
    lens = sorted(math.dist((A[b["a"]]["x"], A[b["a"]]["y"]), (A[b["b"]]["x"], A[b["b"]]["y"])) for b in B)
    L = (lens[len(lens) // 2] if lens else 1.0) or 1.0
    P = [(a["x"] / L, a["y"] / L) for a in A]
    nb: list[list[int]] = [[] for _ in A]
    for b in B:
        nb[b["a"]].append(b["b"])
        nb[b["b"]].append(b["a"])
    occ = [[math.degrees(math.atan2(P[j][1] - y, P[j][0] - x)) % 360 for j in nb[i]] for i, (x, y) in enumerate(P)]
    frag = list(range(len(A)))                              # zusammenhängende Teile: je Ion eine Klammer
    for b in B:
        x, y = frag[b["a"]], frag[b["b"]]
        if x != y:
            frag = [x if f == y else f for f in frag]
    texts, hyd, electrons, taken = [], [], [], [list(o) for o in occ]
    free: list[list[float]] = [[] for _ in A]
    placed = list(P)
    for i, (x, y) in enumerate(P):
        e, k = cnt["atoms"][i], int(hs[i])
        n_e = e["pairs"] + e["single"]
        texts.append({"atom": i, "x": x, "y": y, "t": A[i]["el"], "iso": A[i]["iso"]})
        slots = _spread(occ[i], k + n_e, k == 0)
        own: list[float] = []
        if k and opt["h"] == "atoms":
            rest, ref = list(slots), list(occ[i])
            for _ in range(k):
                a = max(rest, key=lambda s: min([_gap(s, r) for r in ref] or [-_gap(s, 180)]))
                rest.remove(a)
                ref.append(a)
                own.append(a)
            pts = [(x + 0.82 * math.cos(math.radians(a)), y + 0.82 * math.sin(math.radians(a))) for a in own]
            if any(math.dist(p, q) < 0.5 for p in pts for j, q in enumerate(placed) if j != i):
                own = []                                    # zu eng: H ans Symbol schreiben
            else:
                for a, p in zip(own, pts):
                    hyd.append({"atom": i, "x": p[0], "y": p[1], "angle": a})
                    placed.append(p)
                free[i] = rest
                taken[i] += own
        if k and not own:                                   # „H₂“ neben dem Symbol, auf der freiesten Seite
            side = max((0, 180, 270, 90), key=lambda s: (round(min([_gap(s, r) for r in occ[i]] or [180])), -(s in (90, 270))))
            c, s = round(math.cos(math.radians(side))), round(math.sin(math.radians(side)))
            w = 0.21 + (0.1 if k > 1 else 0)
            texts.append({"atom": i, "x": x + c * (0.02 + 0.105 * len(A[i]["el"]) + w / 2), "y": y + s * 0.33,
                          "t": "H", "sub": k if k > 1 else None, "iso": None})
            taken[i].append(side)
            free[i] = _spread(taken[i], n_e, True)
        elif not k:
            free[i] = slots
        if opt["pairs"] != "none":
            for m, a in enumerate(sorted(free[i])[:n_e]):
                electrons.append({"atom": i, "x": x, "y": y, "angle": a, "n": 2 if m < e["pairs"] else 1, "t": A[i]["el"]})
            taken[i] += free[i]
    brackets, charges = [], []
    for f in sorted(set(frag)):
        at = [i for i in range(len(A)) if frag[i] == f]
        q = sum(A[i]["charge"] for i in at)
        formal = [i for i in at if A[i]["charge"]]
        single = len(at) == 1 and not hs[at[0]] and not any(e["atom"] == at[0] for e in electrons)
        bracket = bool(q) and opt["charge"] != "atoms" and not single
        if formal and (not bracket or opt["charge"] == "both"):   # ohne Gesamtladung (Zwitterion) immer an den Atomen
            for i in formal:
                a = max((45, 135, 315, 225, 22, 67, 0, 90, 180, 270), key=lambda s: round(min([_gap(s, r) for r in taken[i]] or [180])))
                near = any(e["atom"] == i for e in electrons)      # ausserhalb der Elektronen, sonst dicht am Symbol
                r = _edge(A[i]["el"], a, 0.42 if near else 0.27)
                charges.append({"x": P[i][0] + r * math.cos(math.radians(a)), "y": P[i][1] + r * math.sin(math.radians(a)),
                                "t": _charge_text(A[i]["charge"]), "atom": i})
        if bracket:
            pts = [P[i] for i in at] + [(h["x"], h["y"]) for h in hyd if h["atom"] in at] + \
                  [(t["x"], t["y"]) for t in texts if t["atom"] in at]
            ext = [(p, 0.44) for p in pts] + [((c["x"], c["y"]), 0.2) for c in charges if c["atom"] in at]
            x0, x1 = min(p[0] - m for p, m in ext), max(p[0] + m for p, m in ext)
            y0, y1 = min(p[1] - m for p, m in ext), max(p[1] + m for p, m in ext)
            brackets.append({"box": (x0, y0, x1, y1), "t": _charge_text(q)})
    return {"P": P, "texts": texts, "hyd": hyd, "electrons": electrons, "brackets": brackets, "charges": charges}


def draw_lewis(molfile: str, h=None, options=None, show=None, scale_in: float = 0.62):
    """Lewis-Formel als Figur (Vektor). show (Teile des Berichts): ohne "freie-paare" fehlen die Elektronen."""
    labstyle.use_agg()
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    opt = lewis_options(options)
    cnt = lewis_count(molfile, h)
    g = lewis_layout(cnt, opt)
    mol, P, hs = cnt["mol"], g["P"], cnt["h"]
    xs = [t["x"] for t in g["texts"]] + [t["x"] for t in g["hyd"]]
    ys = [t["y"] for t in g["texts"]] + [t["y"] for t in g["hyd"]]
    x0, x1, y0, y1 = min(xs) - 0.5, max(xs) + 0.5, min(ys) - 0.5, max(ys) + 0.5
    for b in g["brackets"]:
        x0, y0, x1, y1 = min(x0, b["box"][0] - 0.1), min(y0, b["box"][1] - 0.1), max(x1, b["box"][2] + 0.45), max(y1, b["box"][3] + 0.15)
    f = min(1.0, 6.2 / ((x1 - x0) * scale_in), 7.0 / ((y1 - y0) * scale_in))    # grosse Moleküle: alles gemeinsam kleiner
    fig = Figure(figsize=((x1 - x0) * scale_in * f, (y1 - y0) * scale_in * f))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    fs, lw, ink = 12.5 * f, 1.25 * max(f, 0.5), "black"

    def of(i):                                  # Symbol, freie Elektronen und Formalladung eines Atoms; Bindungen und Klammern schwarz
        return ELEMENT_COLOR.get(mol["atoms"][i]["el"], ink) if opt["color"] == "element" else ink

    def line(p, q, pad1, pad2, t1, t2, order):
        d = math.dist(p, q) or 1.0
        ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
        a = math.degrees(math.atan2(uy, ux))
        s1, s2 = _edge(t1, a, pad1), _edge(t2, a + 180, pad2)
        if s1 + s2 > 0.9 * d:
            s1 = s2 = 0.0
        for o in {1: [0.0], 2: [-0.05, 0.05], 3: [-0.085, 0.0, 0.085]}[order]:
            ax.plot([p[0] + ux * s1 - uy * o, q[0] - ux * s2 - uy * o], [p[1] + uy * s1 + ux * o, q[1] - uy * s2 + ux * o],
                    color=ink, lw=lw, solid_capstyle="butt")
    for b in mol["bonds"]:
        line(P[b["a"]], P[b["b"]], 0.2, 0.2, mol["atoms"][b["a"]]["el"], mol["atoms"][b["b"]]["el"], b["order"])
    for t in g["hyd"]:
        line(P[t["atom"]], (t["x"], t["y"]), 0.2, 0.18, mol["atoms"][t["atom"]]["el"], "H", 1)
        ax.text(t["x"], t["y"], "H", ha="center", va="center_baseline", fontsize=fs, color=ink)
    for t in g["texts"]:
        s = (f"$^{{{t['iso']}}}$" if t["iso"] else "") + t["t"] + (f"$_{{{t['sub']}}}$" if t.get("sub") else "")
        ax.text(t["x"], t["y"], s, ha="center", va="center_baseline", fontsize=fs, color=ink if t["t"] == "H" else of(t["atom"]))
    arts = []
    for e in g["electrons"] if show is None or "freie-paare" in show else []:
        a = math.radians(e["angle"])
        r = _edge(e["t"], e["angle"], 0.26)
        cx, cy, tx, ty = e["x"] + r * math.cos(a), e["y"] + r * math.sin(a), -math.sin(a), math.cos(a)
        if e["n"] == 2 and opt["pairs"] == "bars":
            arts += ax.plot([cx - 0.12 * tx, cx + 0.12 * tx], [cy - 0.12 * ty, cy + 0.12 * ty], color=of(e["atom"]), lw=1.15 * lw, solid_capstyle="butt")
        else:
            for o in ((-0.058, 0.058) if e["n"] == 2 else (0.0,)):
                arts += ax.plot([cx + o * tx], [cy + o * ty], ls="", marker="o", ms=2.5 * f, color=of(e["atom"]), mew=0)
    labstyle.mark(arts, "freie-paare")
    for b in g["brackets"]:
        bx0, by0, bx1, by1 = b["box"]
        for x, s in ((bx0, 1), (bx1, -1)):
            ax.plot([x + 0.13 * s, x, x, x + 0.13 * s], [by1, by1, by0, by0], color=ink, lw=lw, solid_joinstyle="miter", solid_capstyle="butt")
        ax.text(bx1 + 0.07, by1, b["t"], ha="left", va="center", fontsize=0.85 * fs, color=ink)
    for c in g["charges"]:
        ax.text(c["x"], c["y"], c["t"], ha="center", va="center", fontsize=0.8 * fs, color=of(c["atom"]))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig


def lewis_info(cnt: dict) -> dict:
    """Zählung ohne die Zeichnung (für Seite, Bericht und Werte)."""
    return {k: cnt[k] for k in ("valence", "bonding_pairs", "lone_pairs", "unpaired", "charge", "over", "under", "undrawn", "terms")}


def lewis_response(molfile: str, h, options, fmt: str = "svg") -> dict:
    """Antwort für den Designer: Zählung und die Zeichnung als Base64 (svg, png mit 600 dpi, pdf)."""
    if len(molfile) > 200000:
        raise ValueError("Struktur zu gross")
    fmt = fmt if fmt in ("svg", "png", "pdf") else "svg"
    cnt = lewis_count(molfile, h)
    if len(cnt["mol"]["atoms"]) > 250:
        raise ValueError("Lewis-Formel nur bis 250 Atome")
    fig = draw_lewis(molfile, cnt["h"], options)
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=600, facecolor="white")
    return {"info": lewis_info(cnt), "options": lewis_options(options), "format": fmt,
            "width_in": fig.get_figwidth(), "data": base64.b64encode(buf.getvalue()).decode("ascii")}
