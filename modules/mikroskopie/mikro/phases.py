"""Phasenanteile eines Graustufenbildes: Flächenanteile je Grauwertbereich und Punktzählung mit regelmässigem Raster.

Phasen sind Grauwertbereiche [lo, hi] (inklusive) des Bildes vor einer Schwelle. Die Reihenfolge der Liste entscheidet bei
Überlappung (die erste passende Phase gilt); Pixel in keinem Bereich zählen als „Rest“. Die Anteile (inklusive Rest)
ergeben 100 %.

Punktzählung: Ein Raster aus ``rows`` × ``cols`` Punkten (Mitten gleich grosser Zellen) über dem Bild bzw. dem
Begrenzungsrechteck der Auswahl; nur Punkte innerhalb der Auswahl zählen. Jeder Punkt gehört zur Phase seines Pixels.
Anteil P_P = Treffer / alle Punkte; als Streuung wird der binomische Standardfehler √(p (1 − p) / P) angegeben (Punkte als
unabhängig gedacht; benachbarte Punkte sind es im Bild nicht ganz). Der Vertrauensbereich über mehrere Felder nach ASTM E562
(t·s/√n) steht in der Serienauswertung des Berichts.
"""
from __future__ import annotations

import math

import numpy as np

from .measure import AREA_TYPES, full_mask, gray_of
from .ops import OpError

MAX_PHASES = 8
MAX_POINTS = 100000


class PhaseError(OpError):
    pass


def clean_settings(p: dict | None) -> dict:
    p = dict(p or {})
    classes = []
    for i, c in enumerate((p.get("classes") or [])[:MAX_PHASES], 1):
        try:
            lo, hi = float(c["lo"]), float(c["hi"])
        except (KeyError, TypeError, ValueError):
            raise PhaseError(f"Phase {i}: untere und obere Grenze müssen Zahlen sein.") from None
        if not (math.isfinite(lo) and math.isfinite(hi)) or hi < lo:
            raise PhaseError(f"Phase {i}: die obere Grenze liegt unter der unteren.")
        classes.append({"name": str(c.get("name") or f"Phase {i}")[:60], "lo": lo, "hi": hi})
    if not classes:
        raise PhaseError("Keine Phase definiert.")
    grid = p.get("grid")
    if grid:
        try:
            r, c = int(grid.get("rows")), int(grid.get("cols"))
        except (TypeError, ValueError, AttributeError):
            raise PhaseError("Raster: Zeilen und Spalten müssen ganze Zahlen sein.") from None
        if r < 1 or c < 1 or r * c > MAX_POINTS:
            raise PhaseError(f"Raster: 1 bis {MAX_POINTS} Punkte.")
        grid = {"rows": r, "cols": c}
    return {"classes": classes, "grid": grid or None}


def assign(v: np.ndarray, classes: list) -> np.ndarray:
    """Phasenindex je Wert (0 .. k-1), k = Rest. Erste passende Phase gilt."""
    out = np.full(v.shape, len(classes), dtype=np.int16)
    for i in range(len(classes) - 1, -1, -1):
        c = classes[i]
        out[(v >= c["lo"]) & (v <= c["hi"])] = i
    return out


def analyze(img: np.ndarray, settings: dict | None, region: dict | None = None) -> dict:
    s = clean_settings(settings)
    g = gray_of(img)
    H, W = g.shape
    if region and region.get("type") in AREA_TYPES:
        m = full_mask(region, g.shape)
    else:
        m = np.ones(g.shape, bool)
    if not m.any():
        raise PhaseError("Die Auswahl liegt ausserhalb des Bildes.")
    cl = s["classes"]
    k = len(cl)
    idx = assign(g, cl)
    n_px = int(m.sum())
    counts = np.bincount(idx[m].ravel(), minlength=k + 1)
    rows = [{"name": c["name"], "lo": c["lo"], "hi": c["hi"], "pixels": int(counts[i]),
             "fraction": float(counts[i] / n_px * 100.0)} for i, c in enumerate(cl)]
    rest = {"name": None, "pixels": int(counts[k]), "fraction": float(counts[k] / n_px * 100.0)}
    out = {"settings": s, "rows": rows, "rest": rest, "pixels": n_px}
    if s["grid"]:
        ys, xs = np.nonzero(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        gr, gc = s["grid"]["rows"], s["grid"]["cols"]
        py = np.minimum(y1 - 1, (y0 + (np.arange(gr) + 0.5) * (y1 - y0) / gr).astype(int))
        px = np.minimum(x1 - 1, (x0 + (np.arange(gc) + 0.5) * (x1 - x0) / gc).astype(int))
        PY, PX = np.meshgrid(py, px, indexing="ij")
        inside = m[PY, PX]
        P = int(inside.sum())
        if P == 0:
            raise PhaseError("Kein Rasterpunkt liegt in der Auswahl.")
        pc = np.bincount(idx[PY, PX][inside].ravel(), minlength=k + 1)
        pts = []
        for i in range(k + 1):
            p = pc[i] / P
            pts.append({"count": int(pc[i]), "fraction": float(p * 100.0),
                        "se": float(math.sqrt(p * (1 - p) / P) * 100.0)})
        for i, r in enumerate(rows):
            r["points"] = pts[i]
        rest["points"] = pts[k]
        out["grid_points"] = P
        out["grid"] = s["grid"]
    return out


def series(results: list[dict]) -> dict | None:
    """Mehrere Felder: Mittelwert, Standardabweichung und 95-%-Vertrauensbereich (t·s/√n) je Phase (Flächenanteil)."""
    from labcalc.stats import t_ppf
    res = [r for r in results if r]
    if len(res) < 2:
        return None
    names = [r["name"] for r in res[0]["rows"]]
    out = []
    for i, nm in enumerate(names):
        vals = [r["rows"][i]["fraction"] for r in res if len(r["rows"]) > i and r["rows"][i]["name"] == nm]
        if len(vals) < 2:
            continue
        a = np.asarray(vals, float)
        n = len(a)
        sd = float(a.std(ddof=1))
        t = float(t_ppf(0.975, n - 1))
        out.append({"name": nm, "n": n, "mean": float(a.mean()), "sd": sd,
                    "ci95": float(t * sd / math.sqrt(n)), "t": t, "values": [float(x) for x in vals]})
    return {"rows": out} if out else None
