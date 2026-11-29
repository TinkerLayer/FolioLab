"""Korngrösse aus einem Binärbild: Linienschnittverfahren (Heyn) und Planimetrie (Jeffries).

Eingang ist ein Binärbild, in dem die Korngrenzen Vordergrund sind (``boundary="fg"``, geätzte Grenzen als dünne Linien) oder
die Körner Vordergrund sind (``boundary="bg"``, z. B. nach der Wasserscheide, Körner durch Linien getrennt).

Linienschnitt: Prüflinien (Gitter aus waagerechten und senkrechten Linien oder konzentrische Kreise) schneiden die Korngrenzen.
Jeder zusammenhängende Lauf von Grenzpixeln entlang der Linie zählt als ein Schnittpunkt P. Mit der kalibrierten Gesamtlänge L
der Linien ist P_L = P / L und die mittlere Sehnenlänge ℓ̄ = L / P. Die Regeln der Norm für Linienenden, Tangenten und
Dreifachpunkte (Zählung 1 bzw. 1,5 usw.) werden NICHT angewendet; ein Dreifachpunkt zählt einmal.

Planimetrie: Körner = zusammenhängende Gebiete des Binärbildes (Körner Vordergrund: 8er-Nachbarschaft, Grenzen Vordergrund:
4er-Nachbarschaft). Körner, die den Rand des Zählrahmens berühren, zählen halb, die übrigen ganz: N = N_innen + N_Rand / 2,
N_A = N / A (Anzahl je Fläche des Rahmens).

Die Korngrössenzahl G folgt aus den Gleichungen von ASTM E112, so wie sie das Modul Werkstoffe führt
(G = −6,6457 lg ℓ̄ − 3,298 mit ℓ̄ in mm; G = 3,321928 lg N_A − 2,954 mit N_A je mm²). Diese Konstanten wurden hier
nicht am Normtext geprüft (Quellenvermerk im Bericht).
"""
from __future__ import annotations

import math

import numpy as np

from .imageio import Calib
from .label import label
from .measure import AREA_TYPES, full_mask, roi_perimeter
from .ops import OpError

SOURCES = {
    "astm-e112": {
        "type": "standard", "authors": "ASTM International", "container": "ASTM International", "year": "2021",
        "title": "ASTM E112-13 (2021) Standard Test Methods for Determining Average Grain Size",
        "note": "Gleichungen für G wie im Modul Werkstoffe; Angaben nicht am Original geprüft / equations for G as in the Werkstoffe module; details not checked against the original"},
}

# G = a · lg(Grösse) + b
EQ_INTERCEPT = (-6.6457, -3.298)       # Grösse: mittlere Sehnenlänge in mm
EQ_PLANIMETRIC = (3.321928, -2.954)    # Grösse: Körner je mm²

DEFAULTS = {"method": "both", "boundary": "fg", "pattern": "grid", "n_lines": 5, "circles": 3, "min_px": 4}
MAX_LINES = 200


class GrainError(OpError):
    pass


def clean_settings(g: dict | None) -> dict:
    g = dict(g or {})
    out = dict(DEFAULTS)
    if g.get("method") in ("both", "intercept", "planimetric"):
        out["method"] = g["method"]
    if g.get("boundary") in ("fg", "bg"):
        out["boundary"] = g["boundary"]
    if g.get("pattern") in ("grid", "circles", "horizontal", "vertical"):
        out["pattern"] = g["pattern"]
    try:
        out["n_lines"] = int(min(max(int(g.get("n_lines", out["n_lines"])), 1), MAX_LINES))
        out["circles"] = int(min(max(int(g.get("circles", out["circles"])), 1), 10))
        out["min_px"] = int(max(int(g.get("min_px", out["min_px"])), 0))
    except (TypeError, ValueError):
        pass
    return out


def metres_per(unit: str) -> float | None:
    """Faktor Einheit -> m, None für px oder unbekannte Einheit."""
    if not unit or unit == "px":
        return None
    from .compare import CompareError, metres_per as mp
    try:
        return mp(unit)
    except CompareError:
        return None


# ----------------------------------------------------------------------------- Prüflinien
def _runs(v: np.ndarray, cyclic: bool = False) -> int:
    """Anzahl zusammenhängender True-Läufe; bei einer geschlossenen Linie (Kreis) wird Anfang und Ende verbunden."""
    v = np.asarray(v, bool)
    if v.size == 0 or not v.any():
        return 0
    if v.all():
        return 1
    d = np.diff(v.astype(np.int8))
    n = int((d == 1).sum()) + (1 if v[0] else 0)
    if cyclic and v[0] and v[-1]:
        n -= 1
    return n


def _positions(n: int, size: int) -> list[int]:
    """n gleichmässig verteilte Zeilen/Spalten in [0, size)."""
    return sorted({min(size - 1, int((i + 0.5) * size / n)) for i in range(n)})


def test_lines(B: np.ndarray, calib: Calib, pattern: str, n_lines: int, n_circles: int) -> list[dict]:
    """Schnittpunkte der Grenzmaske B mit den Prüflinien. Je Linie {kind, P, length, ...}; Länge in der Kalibriereinheit."""
    H, W = B.shape
    out: list[dict] = []
    if pattern in ("grid", "horizontal"):
        for y in _positions(n_lines, H):
            out.append({"kind": "h", "pos": y, "P": _runs(B[y, :]), "length": W * calib.pw})
    if pattern in ("grid", "vertical"):
        for x in _positions(n_lines, W):
            out.append({"kind": "v", "pos": x, "P": _runs(B[:, x]), "length": H * calib.ph})
    if pattern == "circles":
        cx, cy = W / 2.0, H / 2.0
        rmax = 0.5 * min(W, H) - 1.0
        if rmax < 3:
            raise GrainError("Das Bild ist für Prüfkreise zu klein.")
        for j in range(1, n_circles + 1):
            r = rmax * j / n_circles
            n = max(8, int(math.ceil(2 * math.pi * r)))
            t = np.arange(n) * (2 * math.pi / n)
            xs = np.clip(np.floor(cx + r * np.cos(t)).astype(int), 0, W - 1)
            ys = np.clip(np.floor(cy + r * np.sin(t)).astype(int), 0, H - 1)
            L = roi_perimeter({"type": "oval", "w": 2 * r, "h": 2 * r}, calib)
            out.append({"kind": "c", "pos": round(r, 2), "P": _runs(B[ys, xs], cyclic=True), "length": L})
    return out


# ----------------------------------------------------------------------------- Planimetrie
def planimetric(grains: np.ndarray, conn: int, min_px: int) -> dict:
    """Körner (Maske) zählen: innen ganz, am Rand des Rahmens halb. Gebiete kleiner als min_px Pixel zählen nicht."""
    L, n = label(grains, conn=conn)
    if n == 0:
        return {"N_in": 0, "N_int": 0, "N_small": 0, "labels": 0}
    cnt = np.bincount(L.ravel(), minlength=n + 1)
    edge = np.unique(np.concatenate([L[0, :], L[-1, :], L[:, 0], L[:, -1]]))
    edge = edge[edge > 0]
    ids = np.arange(1, n + 1)
    big = cnt[1:] >= max(min_px, 1)
    is_edge = np.zeros(n, bool)
    is_edge[edge - 1] = True
    return {"N_in": int((big & ~is_edge).sum()), "N_int": int((big & is_edge).sum()),
            "N_small": int((~big).sum()), "labels": int(n), "mean_px": float(cnt[1:][big].mean()) if big.any() else None}


# ----------------------------------------------------------------------------- Ergebnis
def grade(eq: tuple, size_mm: float | None) -> float | None:
    if size_mm is None or not size_mm > 0 or not math.isfinite(size_mm):
        return None
    return eq[0] * math.log10(size_mm) + eq[1]


def analyze(img: np.ndarray, calib: Calib, settings: dict | None, region: dict | None = None) -> dict:
    """img: 2D-Binärbild (>0 = Vordergrund). region: Flächenauswahl; es gilt ihr Begrenzungsrechteck, Pixel ausserhalb der
    Auswahl selbst zählen als Hintergrund der gewählten Phase und werden nicht gezählt (nur bei Rechtecken exakt)."""
    s = clean_settings(settings)
    fg = np.asarray(img) > 0
    if fg.ndim != 2:
        raise GrainError("Die Korngrösse braucht ein Binärbild (Graustufen).")
    if region and region.get("type") in AREA_TYPES:
        m = full_mask(region, fg.shape)
        if not m.any():
            raise GrainError("Die Auswahl liegt ausserhalb des Bildes.")
        ys, xs = np.nonzero(m)
        fg = fg[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        region_note = region.get("type")
    else:
        region_note = None
    H, W = fg.shape
    B = fg if s["boundary"] == "fg" else ~fg                 # Maske der Korngrenzen
    unit = calib.unit if calib.calibrated else "px"
    mper = metres_per(unit)
    res: dict = {"settings": s, "unit": unit, "width_px": W, "height_px": H, "region": region_note,
                 "boundary_fraction": float(B.mean() * 100.0), "boundary_px": int(B.sum())}
    if s["method"] in ("both", "intercept"):
        lines = test_lines(B, calib, s["pattern"], s["n_lines"], s["circles"])
        P = int(sum(x["P"] for x in lines))
        Ltot = float(sum(x["length"] for x in lines))
        it = {"lines": lines, "P": P, "L": Ltot, "n_lines": len(lines)}
        if P > 0:
            lbar = Ltot / P
            it.update({"lbar": lbar, "PL": P / Ltot})
            mm = lbar * mper * 1000.0 if mper else None
            it["lbar_mm"] = mm
            it["G"] = grade(EQ_INTERCEPT, mm)
        res["intercept"] = it
    if s["method"] in ("both", "planimetric"):
        grains = ~B
        pl = planimetric(grains, 8 if s["boundary"] == "bg" else 4, s["min_px"])
        N = pl["N_in"] + pl["N_int"] / 2.0
        A = W * H * calib.pw * calib.ph
        pl.update({"N": N, "A": A})
        if N > 0:
            NA = N / A
            pl["NA"] = NA
            pl["abar"] = A / N
            mm2 = NA / ((mper * 1000.0) ** 2) if mper else None       # je mm²
            pl["NA_mm2"] = mm2
            pl["G"] = grade(EQ_PLANIMETRIC, mm2)
        res["planimetric"] = pl
    return res


def series(results: list[dict]) -> dict | None:
    """Mehrere Felder: Mittelwert, Standardabweichung und 95-%-Vertrauensbereich (t·s/√n) von G je Verfahren."""
    from labcalc.stats import t_ppf
    out = {}
    for key in ("intercept", "planimetric"):
        g = [r[key]["G"] for r in results if r and r.get(key) and r[key].get("G") is not None]
        if len(g) < 2:
            continue
        a = np.asarray(g, float)
        n = len(a)
        sd = float(a.std(ddof=1))
        t = float(t_ppf(0.975, n - 1))
        half = float(t * sd / math.sqrt(n))
        mean = float(a.mean())
        out[key] = {"n": n, "G_mean": mean, "G_sd": sd, "G_ci95": half,
                    "rel_acc_pct": (half / mean * 100.0) if mean else None, "t": t, "values": [float(x) for x in g]}
    return out or None
