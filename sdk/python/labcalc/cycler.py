"""Battery cycler data (ticket EC-10, first part): capacities per cycle, efficiencies, fade and dQ/dV.

* ``segments`` – splits a record (t, I) into charge, discharge and rest by the sign of the current (``charge_positive``
  sets the convention; |I| below ``rest_tol`` × max |I| counts as rest);
* ``cycle_stats`` – per cycle the charge and discharge capacity Q = ∫|I|dt (trapezoid, mAh), energies ∫|U·I|dt (Wh),
  coulombic efficiency CE = Q_dis/Q_ch, energy efficiency EE = E_dis/E_ch, mean discharge voltage E_dis/Q_dis.
  Without a cycle column a new cycle begins with every charge that follows a discharge (or, with
  ``first="discharge"``, every discharge that follows a charge);
* ``fade`` – retention Q_dis,k/Q_dis,1, a straight line through Q_dis over the cycle number (capacity loss per
  cycle and in % of the first cycle) and the first cycle below a retention limit (default 80 %), measured or, if
  not reached, extrapolated along the line;
* ``dqdv`` – incremental capacity of one half-cycle: Q interpolated onto an even voltage grid (step ``dU``), central
  differences, optional moving average over ``smooth`` points (edges padded); peaks above ``peak_frac`` of the
  largest value that fall by at least 5 % of it on both sides within ±50 mV.

Units in: t in s, I in A, U in V. Out: mAh, Wh, mAh/V.
"""
from __future__ import annotations

import numpy as np


class CyclerError(ValueError):
    pass


def _arrays(t, I, U=None):
    t, I = np.asarray(t, float), np.asarray(I, float)
    if t.ndim != 1 or len(t) != len(I) or len(t) < 3:
        raise CyclerError("t und I gleich lang, mindestens 3 Punkte")
    if np.any(np.diff(t) < 0):
        raise CyclerError("Zeit muss aufsteigen")
    if U is not None:
        U = np.asarray(U, float)
        if len(U) != len(t):
            raise CyclerError("U so lang wie t")
    return t, I, U


def segments(t, I, charge_positive=True, rest_tol=0.01) -> list[dict]:
    """Runs of equal state: [{"kind": "charge"|"discharge"|"rest", "i0", "i1"}] (index range, inclusive)."""
    t, I, _ = _arrays(t, I)
    s = I if charge_positive else -I
    lim = rest_tol * float(np.abs(I).max() or 1.0)
    st = np.where(s > lim, 1, np.where(s < -lim, -1, 0))
    out, k0 = [], 0
    for k in range(1, len(st) + 1):
        if k == len(st) or st[k] != st[k0]:
            out.append({"kind": {1: "charge", -1: "discharge", 0: "rest"}[int(st[k0])], "i0": k0, "i1": k - 1})
            k0 = k
    return out


def _integrate(t, y, i0, i1):
    """Trapezoid over the closed index range, including the interval into the next point of the record."""
    j1 = min(i1 + 1, len(t) - 1)
    tt, yy = t[i0:j1 + 1], y[i0:j1 + 1].copy()
    if j1 > i1:
        yy[-1] = yy[-2]                                          # hold the last value of the run until the next sample
    return float(np.sum((yy[1:] + yy[:-1]) / 2 * np.diff(tt)))


def cycle_stats(t, I, U=None, cycle=None, charge_positive=True, rest_tol=0.01, first="charge") -> dict:
    t, I, U = _arrays(t, I, U)
    segs = segments(t, I, charge_positive, rest_tol)
    if cycle is not None:
        cyc = np.asarray(cycle)
        if len(cyc) != len(t):
            raise CyclerError("Zyklusspalte so lang wie t")
        for s in segs:
            s["cycle"] = int(cyc[s["i0"]])
    else:
        opener = "charge" if first == "charge" else "discharge"
        closer = "discharge" if opener == "charge" else "charge"
        n, seen_closer = 1, False
        for s in segs:
            if s["kind"] == opener and seen_closer:
                n, seen_closer = n + 1, False
            if s["kind"] == closer:
                seen_closer = True
            s["cycle"] = n
    rows = {}
    for s in segs:
        if s["kind"] == "rest":
            continue
        r = rows.setdefault(s["cycle"], {"cycle": s["cycle"], "Q_ch": 0.0, "Q_dis": 0.0, "E_ch": 0.0, "E_dis": 0.0})
        q = _integrate(t, np.abs(I), s["i0"], s["i1"]) / 3.6             # A·s → mAh
        e = _integrate(t, np.abs(I * U), s["i0"], s["i1"]) / 3600.0 if U is not None else None
        key = "ch" if s["kind"] == "charge" else "dis"
        r["Q_" + key] += q
        if e is not None:
            r["E_" + key] += e
    out = []
    for c in sorted(rows):
        r = rows[c]
        r["CE"] = r["Q_dis"] / r["Q_ch"] if r["Q_ch"] > 0 else None
        if U is not None:
            r["EE"] = r["E_dis"] / r["E_ch"] if r["E_ch"] > 0 else None
            r["U_dis"] = r["E_dis"] * 1000.0 / r["Q_dis"] if r["Q_dis"] > 0 else None
        else:
            for k in ("E_ch", "E_dis"):
                r[k] = None
        out.append(r)
    if not out:
        raise CyclerError("weder Laden noch Entladen gefunden")
    return {"cycles": out, "segments": segs, "n": len(out)}


def fade(Q_dis, limit=0.8, cycles=None) -> dict:
    """Retention and capacity fade from the discharge capacities of consecutive cycles."""
    q = np.asarray(Q_dis, float)
    if len(q) < 2 or not q[0] > 0:
        raise CyclerError("mindestens zwei Zyklen, erste Kapazität > 0")
    k = np.asarray(cycles, float) if cycles is not None else np.arange(1, len(q) + 1, dtype=float)
    ret = q / q[0]
    b, a = np.polyfit(k, q, 1)
    below = np.nonzero(ret < limit)[0]
    out = {"retention": ret.tolist(), "slope": float(b), "intercept": float(a), "loss_pct_per_cycle": float(-b / q[0] * 100),
           "retention_last": float(ret[-1]), "limit": limit}
    if len(below):
        out.update(cycle_at_limit=float(k[below[0]]), extrapolated=False)
    elif b < 0:
        out.update(cycle_at_limit=float((limit * q[0] - a) / b), extrapolated=True)
    else:
        out.update(cycle_at_limit=None, extrapolated=None)
    return out


def dqdv(U, Q, dU=0.005, smooth=5, peak_frac=0.1) -> dict:
    """Incremental capacity dQ/dV of one half-cycle (U and accumulated Q in mAh along it)."""
    U, Q = np.asarray(U, float), np.asarray(Q, float)
    if len(U) != len(Q) or len(U) < 5:
        raise CyclerError("U und Q gleich lang, mindestens 5 Punkte")
    if not dU > 0:
        raise CyclerError("dU > 0")
    o = np.argsort(U, kind="stable")
    Us, Qs = U[o], Q[o]
    Uu, idx = np.unique(Us, return_index=True)
    Qu = np.array([Qs[i0:i1].mean() for i0, i1 in zip(idx, list(idx[1:]) + [len(Us)])])
    if len(Uu) < 5 or Uu[-1] - Uu[0] < 4 * dU:
        raise CyclerError("Spannungsbereich zu klein für dieses dU")
    g = np.arange(Uu[0], Uu[-1] + dU / 2, dU)
    Qg = np.interp(g, Uu, Qu)
    d = np.gradient(Qg, g)
    if smooth and smooth > 1:
        w = int(smooth) | 1                                      # odd window, edges padded with their own value
        d = np.convolve(np.pad(d, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
    if np.median(d) < 0:
        d = -d                                                   # discharge: Q grows while U falls
    m = float(np.abs(d).max()) if len(d) else 0.0
    w = max(3, int(round(0.05 / dU)))                            # prominence window ±50 mV
    pk = []
    for k in range(1, len(d) - 1):
        if not (d[k] >= d[k - 1] and d[k] > d[k + 1] and d[k] >= peak_frac * m):
            continue
        lo = max(d[max(0, k - w):k].min(), d[k + 1:k + 1 + w].min())   # the higher base: it must fall on both sides
        if d[k] - lo >= 0.05 * m:                                # a peak, not a step or a flat stretch
            pk.append(k)
    return {"U": g.tolist(), "dQdV": d.tolist(), "peaks": [{"U": float(g[k]), "dQdV": float(d[k])} for k in pk]}
