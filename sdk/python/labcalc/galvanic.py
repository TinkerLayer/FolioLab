"""Galvanic series and galvanic couples (ticket EC-5).

* ``series`` – the galvanic series in flowing seawater (``data/galvanic_series.json``), sorted from the active to the
  noble end, potentials in V vs SCE.
* ``couple`` – two materials of the series: potential difference (centre of each range and worst case), which one is
  the anode, and the verdict against the limit of the environment (harsh 0.15 V, normal 0.30 V, controlled 0.50 V).
* ``evans`` – mixed-potential coupling of two measured polarisation curves (Evans diagram): the potential where the
  anodic current of one electrode equals the cathodic current of the other, the galvanic current and the current density
  on the anode.

Mixed-potential theory (Wagner & Traud 1938): two electrically connected electrodes in one electrolyte take the
potential E_c at which the sum of their net currents is zero, A₁ j₁(E_c) + A₂ j₂(E_c) = 0. The net current density of a
measured scan is |j| with the sign of E − E_corr (anodic above E_corr), which holds outside the noise near E_corr.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "galvanic_series.json"
ENVIRONMENTS = ("harsh", "normal", "controlled")


class GalvanicError(ValueError):
    pass


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(DATA.read_text("utf-8"))


def series() -> list[dict]:
    """Rows sorted by the centre of the range, active end first; each with id, de, en, E [lo, hi] (V vs SCE), mid."""
    rows = [{**r, "mid": (r["E"][0] + r["E"][1]) / 2} for r in _data()["rows"]]
    return sorted(rows, key=lambda r: (r["mid"], r["id"]))


def info() -> dict:
    d = _data()
    return {"scale": d["scale"], "src": list(d["src"]), "limits_V": dict(d["limits_V"]), "limits_src": list(d["limits_src"]),
            "about": d["about"]}


def find(key: str) -> dict:
    k = str(key or "").strip().lower()
    for r in series():
        if k in (r["id"], r["de"].lower(), r["en"].lower()):
            return r
    raise GalvanicError(f"material {key!r} not in the galvanic series")


def couple(a: str, b: str, environment: str = "normal", area_ratio: float | None = None) -> dict:
    """Galvanic couple of two materials of the series.

    ``area_ratio``: cathode area / anode area (optional). Returns {anode, cathode (rows), dE (centre to centre, V),
    dE_max (worst case: noble end of the cathode range minus active end of the anode range), dE_min (≥ 0; 0 when the
    ranges overlap), limit, compatible (dE ≤ limit), area_ratio, large_cathode (ratio > 1: the anode current density
    rises with it), environment}."""
    if environment not in ENVIRONMENTS:
        raise GalvanicError(f"environment must be one of {', '.join(ENVIRONMENTS)}")
    ra, rb = find(a), find(b)
    an, ca = (ra, rb) if ra["mid"] <= rb["mid"] else (rb, ra)
    dE = ca["mid"] - an["mid"]
    lim = _data()["limits_V"][environment]
    out = {"anode": an, "cathode": ca, "dE": dE, "dE_max": ca["E"][1] - an["E"][0], "dE_min": max(0.0, ca["E"][0] - an["E"][1]),
           "limit": lim, "compatible": bool(dE <= lim), "environment": environment, "same": an["id"] == ca["id"]}
    if area_ratio is not None:
        ar = float(area_ratio)
        if not np.isfinite(ar) or ar <= 0:
            raise GalvanicError("area ratio must be > 0")
        out["area_ratio"] = ar
        out["large_cathode"] = bool(ar > 1.0)
    return out


def _signed(E, j):
    """Net current density from a scan: |j| with the sign of E − E_corr (E_corr at the minimum of |j|); sorted by E,
    duplicate potentials averaged."""
    E = np.asarray(E, float)
    j = np.abs(np.asarray(j, float))
    m = np.isfinite(E) & np.isfinite(j)
    E, j = E[m], j[m]
    if len(E) < 5:
        raise GalvanicError("each curve needs at least five points")
    Ec = float(E[int(np.argmin(j))])
    s = np.where(E >= Ec, j, -j)
    u, inv = np.unique(E, return_inverse=True)
    acc = np.zeros(len(u))
    np.add.at(acc, inv, s)
    cnt = np.bincount(inv)
    return u, acc / cnt, Ec


def evans(E1, j1, A1: float, E2, j2, A2: float, n: int = 2000) -> dict:
    """Couple two measured polarisation curves (current densities in any one unit, areas in one unit).

    Returns {E_couple (V), I_galv (current in density unit × area unit, positive), anode (1 or 2), j_anode, j_cathode
    (density on each electrode at E_couple), Ecorr: [E_corr,1, E_corr,2], window: [lo, hi] of the common potential range}.
    Raises GalvanicError when the curves do not overlap or the net current does not change sign in the overlap."""
    A1, A2 = float(A1), float(A2)
    if not (A1 > 0 and A2 > 0):
        raise GalvanicError("areas must be > 0")
    e1, s1, c1 = _signed(E1, j1)
    e2, s2, c2 = _signed(E2, j2)
    lo, hi = max(e1[0], e2[0]), min(e1[-1], e2[-1])
    if hi <= lo:
        raise GalvanicError("the two curves share no potential range")
    g = np.linspace(lo, hi, int(n))
    i1 = A1 * np.interp(g, e1, s1)
    i2 = A2 * np.interp(g, e2, s2)
    tot = i1 + i2
    k = np.where(np.sign(tot[:-1]) * np.sign(tot[1:]) <= 0)[0]
    if not len(k):
        raise GalvanicError("the summed current does not change sign in the common range: the couple potential lies outside it")
    # the crossing nearest to the middle of the two corrosion potentials (noise near E_corr can add spurious ones)
    mid = (c1 + c2) / 2
    k = int(k[np.argmin(np.abs(g[k] - mid))])
    t = tot[k] / (tot[k] - tot[k + 1]) if tot[k] != tot[k + 1] else 0.0
    Ecp = float(g[k] + t * (g[k + 1] - g[k]))
    I1 = float(A1 * np.interp(Ecp, e1, s1))
    I2 = float(A2 * np.interp(Ecp, e2, s2))
    anode = 1 if I1 >= I2 else 2
    Ig = abs(I1) if anode == 1 else abs(I2)
    return {"E_couple": Ecp, "I_galv": Ig, "anode": anode, "j_anode": Ig / (A1 if anode == 1 else A2),
            "j_cathode": Ig / (A2 if anode == 1 else A1), "Ecorr": [c1, c2], "window": [float(lo), float(hi)],
            "areas": [A1, A2]}


def cite_keys() -> list[str]:
    d = _data()
    return list(d["src"]) + list(d["limits_src"])
