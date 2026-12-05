"""Polarisation curve of a hydrogen fuel cell or water electrolyser (EC-10).

- ``water_voltages(T)``: reversible cell voltage E_rev = −Δ_rG/(2F) and thermoneutral voltage E_tn = −Δ_rH/(2F) of
  H₂ + ½ O₂ → H₂O(l), from the CODATA key values in ``thermo.json`` (Cox et al. 1989). Away from 25 °C, Δ_rH and Δ_rS
  are taken as constant (Δ_rG = Δ_rH − TΔ_rS): an approximation for liquid water up to about 100 °C.
- ``fit_fuelcell(i, U)``: empirical equation of Kim et al. (1995), U = E₀ − b·lg i − R·i − m·exp(n·i), with i in A/cm²
  (b ≥ 0, R ≥ 0, m ≥ 0, n > 0). For fixed n the model is linear in E₀, b, R, m (variable projection): linear least
  squares at each n, n by a log grid and golden-section refinement; terms that would come out negative are dropped
  (set to zero) and the subset refitted.
- ``fit_electrolyser(i, U)``: U = E₀ + b·lg i + R·i (activation and ohmic losses), linear least squares.
- ``power(i, U)``: power density P = U·i and its maximum on the measured points.
- Apparent exchange current density from the fitted intercept: lg i₀ = ±(E₀ − E_rev)/b. Valid only if the Tafel term
  describes the activation loss; with a large mass-transport term or crossover it is a fit parameter, not a property.
- Voltage efficiency: fuel cell U/E_tn (higher heating value) or U/E_rev; electrolyser E_tn/U or E_rev/U.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import chem

F = chem.FARADAY
REFS = ["kim1995", "larminie2003"]
REFS_THERMO = ["cox1989"]


class PolCurveError(ValueError):
    pass


@lru_cache(maxsize=1)
def _codata():
    d = json.loads((Path(__file__).parent / "data" / "thermo.json").read_text("utf-8"))
    out = {}
    for s in d["species"]:
        if s.get("src") == "codata" and (s["f"], s["ph"]) in (("H2O", "l"), ("H2", "g"), ("O2", "g")):
            out[(s["f"], s["ph"])] = s
    if len(out) != 3:
        raise PolCurveError("CODATA-Werte für H2O(l), H2, O2 fehlen")
    return out


def water_voltages(T: float = 298.15) -> dict:
    """E_rev and E_tn (V) of H2 + 1/2 O2 -> H2O(l) at T (K), with Δ_rH and Δ_rS at 298.15 K."""
    c = _codata()
    w, h, o = c[("H2O", "l")], c[("H2", "g")], c[("O2", "g")]
    dH = w["H"] * 1000.0                                           # J/mol (Δ_fH of the elements is zero)
    dS = w["S"] - h["S"] - 0.5 * o["S"]                            # J/(mol·K)
    T = float(T)
    if not 273.15 <= T <= 373.15:
        raise PolCurveError("T zwischen 0 und 100 °C (flüssiges Wasser)")
    dG = dH - T * dS
    return {"E_rev": -dG / (2 * F), "E_tn": -dH / (2 * F), "dH": dH, "dS": dS, "dG": dG, "T": T,
            "S": {"H2O": w["S"], "H2": h["S"], "O2": o["S"]}, "refs": REFS_THERMO}


def _clean(i, U):
    i, U = np.asarray(i, float), np.asarray(U, float)
    m = np.isfinite(i) & np.isfinite(U) & (i > 0) & (U > 0)
    i, U = i[m], U[m]
    o = np.argsort(i)
    return i[o], U[o]


def _lsq(A, y):
    p, *_ = np.linalg.lstsq(A, y, rcond=None)
    r = y - A @ p
    return p, float(r @ r)


def _fc_at(i, U, n, use_m=True):
    """Best non-negative fit for fixed n: columns 1, −lg i, −i, −exp(n i); dropped terms are zero."""
    cols = [np.ones_like(i), -np.log10(i), -i, -np.exp(n * i)]
    best = None
    for keep in ((1, 2, 3), (1, 2), (1, 3), (2, 3), (1,), (2,), (3,), ()):
        if not use_m and 3 in keep:
            continue
        idx = [0] + list(keep)
        p, sse = _lsq(np.column_stack([cols[k] for k in idx]), U)
        full = np.zeros(4)
        full[idx] = p
        if np.all(full[1:] >= -1e-12) and (best is None or sse < best[1] - 1e-15):
            best = (np.maximum(full, [-np.inf, 0, 0, 0]), sse)
    return best


def fit_fuelcell(i, U) -> dict:
    """Kim et al. (1995): U = E0 − b lg i − R i − m exp(n i); i in A/cm², U in V."""
    i, U = _clean(i, U)
    if len(i) < 6:
        raise PolCurveError("mindestens sechs Punkte mit i > 0")
    span = float(i.max())
    grid = np.geomspace(0.05 / span, 60 / span, 160)
    res = [(n, *_fc_at(i, U, n)) for n in grid]
    k = int(np.argmin([r[2] for r in res]))
    lo, hi = grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]
    g = (math.sqrt(5) - 1) / 2
    a, b = math.log(lo), math.log(hi)
    for _ in range(60):                                            # golden section in ln n
        c1, c2 = b - g * (b - a), a + g * (b - a)
        if _fc_at(i, U, math.exp(c1))[1] < _fc_at(i, U, math.exp(c2))[1]:
            b = c2
        else:
            a = c1
    n = math.exp((a + b) / 2)
    p, sse = _fc_at(i, U, n)
    if sse > res[k][2]:
        n, p, sse = res[k][0], res[k][1], res[k][2]
    E0, bb, R, m = (float(x) for x in p)
    if m * math.exp(n * span) <= 1e-9:                            # the term adds nothing over the measured range
        m, n = 0.0, None
        p, sse = _fc_at(i, U, 1.0, use_m=False)                    # refit without it
        E0, bb, R = (float(x) for x in p[:3])
    else:
        n = float(n)
    fit = E0 - bb * np.log10(i) - R * i - (m * np.exp(n * i) if n else 0)
    npar = 1 + (bb > 0) + (R > 0) + (2 if m > 0 else 0)            # E0, b, R, and m with n
    return {"model": "fuelcell", "E0": E0, "b": bb, "R": R, "m": m, "n": n, "sse": sse,
            "rmse": math.sqrt(sse / len(i)), "r2": 1 - sse / float(((U - U.mean()) ** 2).sum()), "n_points": int(len(i)),
            "n_params": int(npar), "i": i.tolist(), "U": U.tolist(), "U_fit": fit.tolist(), "refs": REFS}


def fit_electrolyser(i, U) -> dict:
    """U = E0 + b lg i + R i; i in A/cm², U in V."""
    i, U = _clean(i, U)
    if len(i) < 4:
        raise PolCurveError("mindestens vier Punkte mit i > 0")
    p, sse = _lsq(np.column_stack([np.ones_like(i), np.log10(i), i]), U)
    E0, b, R = (float(x) for x in p)
    if b < 0 or R < 0:
        raise PolCurveError("Tafel-Steigung oder Widerstand negativ: keine Elektrolysekurve oder zu wenige Punkte")
    fit = E0 + b * np.log10(i) + R * i
    return {"model": "electrolyser", "E0": E0, "b": b, "R": R, "sse": sse, "rmse": math.sqrt(sse / len(i)),
            "r2": 1 - sse / float(((U - U.mean()) ** 2).sum()), "n_points": int(len(i)), "n_params": 3,
            "i": i.tolist(), "U": U.tolist(), "U_fit": fit.tolist(), "refs": REFS}


def exchange_current(fit: dict, E_rev: float) -> float | None:
    """Apparent i0 (A/cm²) from the intercept: fuel cell lg i0 = (E0 − E_rev)/b, electrolyser lg i0 = (E_rev − E0)/b."""
    b = fit.get("b") or 0
    if b <= 0:
        return None
    s = 1 if fit["model"] == "fuelcell" else -1
    return 10 ** (s * (fit["E0"] - E_rev) / b)


def power(i, U) -> dict:
    """P = U·i (W/cm² for A/cm²) and its maximum on the measured points."""
    i, U = _clean(i, U)
    if len(i) == 0:
        raise PolCurveError("keine Punkte mit i > 0")
    P = U * i
    k = int(np.argmax(P))
    return {"P": P.tolist(), "P_max": float(P[k]), "i_Pmax": float(i[k]), "U_Pmax": float(U[k]),
            "at_end": bool(k == len(i) - 1)}


def at_current(i, U, i_at: float) -> float | None:
    """Voltage at a given current density by linear interpolation on the measured points (None outside)."""
    i, U = _clean(i, U)
    if len(i) < 2 or not (i[0] <= i_at <= i[-1]):
        return None
    return float(np.interp(i_at, i, U))
