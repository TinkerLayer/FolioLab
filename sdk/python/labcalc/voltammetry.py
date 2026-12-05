"""Voltammetry and chronoamperometry (ticket EC-10, first part), after Bard & Faulkner (2001).

* ``randles_sevcik`` – reversible peak current i_p = 0.4463·n·F·A·C·√(n·F·v·D/(R·T));
* ``diffusion_from_scan_rates`` – D from the slope of i_p against √v (straight line, with or without intercept);
* ``cottrell`` – current after a potential step i = n·F·A·C·√(D/(π·t)); ``diffusion_from_cottrell``
  fits i against t^(−1/2);
* ``levich`` – limiting current at a rotating disk i_L = 0.620·n·F·A·D^(2/3)·ω^(1/2)·ν^(−1/6)·C;
  ``diffusion_from_levich`` fits i_L against ω^(1/2);
* ``koutecky_levich`` – 1/i = 1/i_k + 1/(B·ω^(1/2)): kinetic current i_k and B from the straight line;
* ``cv_peaks`` – anodic and cathodic peak of a cyclic voltammogram against a straight baseline fitted to the foot of
  each branch: E_pa, E_pc, ΔE_p, E_1/2 = (E_pa + E_pc)/2, i_pa, i_pc, |i_pc/i_pa|; a reversible n-electron couple
  has ΔE_p ≈ 2.218·R·T/(n·F) (57 mV / n at 25 °C); the baselines are straight
  extrapolations of each branch's foot, an estimate rather than Nicholson's correction of the reverse peak.

Units: A in cm², D in cm²/s, C in mol/L (converted to mol/cm³ inside), v in V/s, t in s, ω in rad/s, ν in cm²/s,
currents in A, T in K.
"""
from __future__ import annotations

import math

import numpy as np

from . import chem

F = chem.FARADAY
R = 8.314462618                                                # J/(mol·K), CODATA 2018 exact
REFS = ["bard"]


class VoltammetryError(ValueError):
    pass


def _pos(x, name):
    x = float(x)
    if not (x > 0) or not math.isfinite(x):
        raise VoltammetryError(f"{name} muss > 0 sein")
    return x


def _c(C_molL):
    return _pos(C_molL, "C") / 1000.0                          # mol/L → mol/cm³


def randles_sevcik(n, A, D, C, v, T=298.15) -> float:
    """Peak current [A] of a reversible couple in linear-sweep or cyclic voltammetry."""
    n, A, D, v, T = _pos(n, "n"), _pos(A, "A"), _pos(D, "D"), _pos(v, "v"), _pos(T, "T")
    return 0.4463 * n * F * A * _c(C) * math.sqrt(n * F * v * D / (R * T))


def _line(x, y, origin):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) != len(y) or len(x) < (2 if origin else 3):
        raise VoltammetryError("zu wenige Punkte für die Gerade")
    if origin:
        b = float(x @ y / (x @ x))
        a = 0.0
        res = y - b * x
        ss = float(((y - y.mean()) ** 2).sum())
    else:
        b, a = np.polyfit(x, y, 1)
        b, a = float(b), float(a)
        res = y - (a + b * x)
        ss = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float(res @ res) / ss if ss > 0 else 1.0
    dof = len(x) - (1 if origin else 2)
    s2 = float(res @ res) / dof if dof > 0 else 0.0
    sb = math.sqrt(s2 / float(x @ x)) if origin else (math.sqrt(s2 / float(((x - x.mean()) ** 2).sum())) if dof > 0 else 0.0)
    return {"slope": b, "intercept": a, "r2": r2, "s_slope": sb, "n": len(x)}


def diffusion_from_scan_rates(v, ip, n, A, C, T=298.15, origin=True) -> dict:
    """D from peak currents at several scan rates: slope s of i_p against √v, D = (s/(0.4463·n·F·A·C))²·R·T/(n·F)."""
    v = np.asarray(v, float)
    if np.any(v <= 0):
        raise VoltammetryError("Vorschubgeschwindigkeiten > 0")
    n, A, T = _pos(n, "n"), _pos(A, "A"), _pos(T, "T")
    fit = _line(np.sqrt(v), np.abs(np.asarray(ip, float)), origin)
    k = 0.4463 * n * F * A * _c(C)
    D = (fit["slope"] / k) ** 2 * R * T / (n * F)
    return {**fit, "D": D, "s_D": 2 * D * fit["s_slope"] / abs(fit["slope"]) if fit["slope"] else None, "x": "sqrt(v)"}


def cottrell(n, A, D, C, t) -> np.ndarray | float:
    """Diffusion-limited current [A] at time t [s] after a potential step to the plateau."""
    n, A, D = _pos(n, "n"), _pos(A, "A"), _pos(D, "D")
    t = np.asarray(t, float)
    if np.any(t <= 0):
        raise VoltammetryError("t > 0")
    i = n * F * A * _c(C) * np.sqrt(D / (math.pi * t))
    return float(i) if i.ndim == 0 else i


def diffusion_from_cottrell(t, i, n, A, C, origin=True) -> dict:
    """D from a chronoamperogram: slope s of i against t^(−1/2), D = π·(s/(n·F·A·C))²."""
    t = np.asarray(t, float)
    if np.any(t <= 0):
        raise VoltammetryError("t > 0")
    n, A = _pos(n, "n"), _pos(A, "A")
    fit = _line(t ** -0.5, np.abs(np.asarray(i, float)), origin)
    D = math.pi * (fit["slope"] / (n * F * A * _c(C))) ** 2
    return {**fit, "D": D, "x": "t^-1/2"}


def levich(n, A, D, C, omega, nu=0.01) -> np.ndarray | float:
    """Limiting current [A] at a rotating disk electrode; ω in rad/s (ω = 2π·rpm/60), ν kinematic viscosity."""
    n, A, D, nu = _pos(n, "n"), _pos(A, "A"), _pos(D, "D"), _pos(nu, "ν")
    w = np.asarray(omega, float)
    if np.any(w <= 0):
        raise VoltammetryError("ω > 0")
    i = 0.620 * n * F * A * D ** (2 / 3) * np.sqrt(w) * nu ** (-1 / 6) * _c(C)
    return float(i) if i.ndim == 0 else i


def rpm_to_omega(rpm):
    return 2 * math.pi * np.asarray(rpm, float) / 60.0


def diffusion_from_levich(omega, iL, n, A, C, nu=0.01, origin=True) -> dict:
    """D from limiting currents at several rotation rates: slope s of i_L against ω^(1/2),
    D = (s/(0.620·n·F·A·ν^(−1/6)·C))^(3/2)."""
    w = np.asarray(omega, float)
    if np.any(w <= 0):
        raise VoltammetryError("ω > 0")
    n, A, nu = _pos(n, "n"), _pos(A, "A"), _pos(nu, "ν")
    fit = _line(np.sqrt(w), np.abs(np.asarray(iL, float)), origin)
    D = (fit["slope"] / (0.620 * n * F * A * nu ** (-1 / 6) * _c(C))) ** 1.5
    return {**fit, "D": D, "x": "sqrt(omega)"}


def koutecky_levich(omega, i) -> dict:
    """Straight line 1/i = 1/i_k + (1/B)·ω^(−1/2): kinetic current i_k (from the intercept) and the Levich factor B."""
    w = np.asarray(omega, float)
    i = np.abs(np.asarray(i, float))
    if np.any(w <= 0) or np.any(i <= 0):
        raise VoltammetryError("ω > 0 und i ≠ 0")
    fit = _line(w ** -0.5, 1.0 / i, False)
    if fit["intercept"] <= 0:
        raise VoltammetryError("Achsenabschnitt ≤ 0: kein kinetischer Anteil messbar (rein diffusionsbegrenzt)")
    return {**fit, "i_k": 1.0 / fit["intercept"], "B": 1.0 / fit["slope"]}


def _branch_peak(E, i, sign, foot):
    """Peak of one branch (sign +1 anodic: maximum of i − baseline; −1 cathodic: minimum) above a straight baseline
    through the first ``foot`` fraction of the branch."""
    m = max(3, int(len(E) * foot))
    b, a = np.polyfit(E[:m], i[:m], 1)
    d = (i - (a + b * E)) * sign
    k = int(np.argmax(d))
    if k < m or d[k] <= 0:
        return None
    return {"E": float(E[k]), "i": float(i[k]), "ip": float(d[k] * sign), "baseline": [float(b), float(a)], "k": k}


def cv_peaks(E, i, foot=0.15, n=1, T=298.15) -> dict:
    """Peaks of one cycle of a cyclic voltammogram. The vertex is the extreme potential; the branch that runs to
    more positive potentials carries the anodic peak."""
    E, i = np.asarray(E, float), np.asarray(i, float)
    if len(E) != len(i) or len(E) < 20:
        raise VoltammetryError("mindestens 20 Punkte je Zyklus")
    up = E[1] > E[0] if E[1] != E[0] else E[len(E) // 4] > E[0]
    kv = int(np.argmax(E) if up else np.argmin(E))
    if kv < 5 or kv > len(E) - 5:
        raise VoltammetryError("kein Umkehrpunkt im Zyklus")
    fwd, rev = slice(0, kv + 1), slice(kv + 1, len(E))           # the vertex point belongs to the forward sweep
    an = _branch_peak(E[fwd], i[fwd], 1, foot) if up else _branch_peak(E[rev], i[rev], 1, foot)
    ca = _branch_peak(E[rev], i[rev], -1, foot) if up else _branch_peak(E[fwd], i[fwd], -1, foot)
    out = {"vertex": float(E[kv]), "anodic": an, "cathodic": ca, "direction": "anodic first" if up else "cathodic first"}
    if an and ca:
        dE = an["E"] - ca["E"]
        out.update(Epa=an["E"], Epc=ca["E"], dEp=dE, E_half=(an["E"] + ca["E"]) / 2, ipa=an["ip"], ipc=ca["ip"],
                   ratio=abs(ca["ip"] / an["ip"]) if an["ip"] else None,
                   dEp_rev=2.218 * R * _pos(T, "T") / (_pos(n, "n") * F))
        out["reversible"] = bool(abs(dE) <= 1.25 * out["dEp_rev"] and out["ratio"] is not None and 0.8 <= out["ratio"] <= 1.25)
    return out
