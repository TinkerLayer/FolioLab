"""Electrochemical impedance spectroscopy (ticket EC-10, first part).

* ``parse`` – equivalent circuit from a string: elements R, C, L, Q (constant-phase element, two parameters Q and α),
  W (semi-infinite Warburg, σ) with a number each (R0, R1, C1, Q1, …); ``-`` joins in series, ``p(a, b, …)`` in
  parallel, nested freely: ``R0-p(R1,C1)``, ``R0-p(R1-W1,Q1)`` (Randles cell with diffusion);
* ``impedance`` – Z(ω) of a parsed circuit: Z_R = R, Z_C = 1/(jωC), Z_L = jωL, Z_Q = 1/(Q·(jω)^α),
  Z_W = σ·ω^(−1/2)·(1 − j) (Orazem & Tribollet 2008);
* ``fit`` – complex non-linear least squares, residuals (Z_model − Z)/|Z| (modulus weighting) in real and imaginary
  part, positive parameters fitted as logarithms and α through a logistic map onto (0, 1); Levenberg–Marquardt of
  ``labcalc.fitting``; standard errors from the Jacobian; start values from the spectrum when none are given;
* ``cpe_capacitance`` – effective capacitance of a CPE in parallel with a resistance,
  C = Q^(1/α)·R^((1−α)/α) (Hsu & Mansfeld 2001);
* ``exchange_current`` – i_0 = R·T/(n·F·R_ct·A) from the charge-transfer resistance (Bard & Faulkner 2001).

Units: Ω, F, H, Ω·s^(−1/2) (σ), F·s^(α−1) (Q), frequency in Hz (ω = 2πf inside).
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import chem

F = chem.FARADAY
R_GAS = 8.314462618
REFS = ["orazem2008"]
REFS_CPE = ["hsu2001"]
REFS_I0 = ["bard"]
KINDS = {"R": ("R",), "C": ("C",), "L": ("L",), "Q": ("Q", "alpha"), "W": ("sigma",)}


class EISError(ValueError):
    pass


# ----------------------------------------------------------------------------- circuit strings
def parse(s: str):
    """Tree of ("s", [...]) / ("p", [...]) / ("e", kind, name). Names must be unique."""
    src = re.sub(r"\s+", "", str(s or ""))
    if not src:
        raise EISError("Ersatzschaltbild fehlt")
    pos = 0

    def elem():
        nonlocal pos
        if src.startswith("p(", pos):
            pos += 2
            items = [series()]
            while pos < len(src) and src[pos] == ",":
                pos += 1
                items.append(series())
            if pos >= len(src) or src[pos] != ")":
                raise EISError(f"')' fehlt an Stelle {pos + 1}")
            pos += 1
            if len(items) < 2:
                raise EISError("p(…) braucht mindestens zwei Zweige")
            return ("p", items)
        m = re.compile(r"([RCLQW])(\d*)").match(src, pos)
        if not m:
            raise EISError(f"unbekanntes Element an Stelle {pos + 1}: {src[pos:pos + 6]!r} (R, C, L, Q, W, p(…))")
        pos = m.end()
        return ("e", m.group(1), m.group(1) + m.group(2))

    def series():
        nonlocal pos
        items = [elem()]
        while pos < len(src) and src[pos] == "-":
            pos += 1
            items.append(elem())
        return items[0] if len(items) == 1 else ("s", items)

    tree = series()
    if pos != len(src):
        raise EISError(f"Rest nicht verstanden: {src[pos:]!r}")
    names = [n for _, n in elements(tree)]
    if len(set(names)) != len(names):
        raise EISError("jeder Elementname nur einmal (R1, R2, …)")
    return tree


def elements(tree) -> list[tuple[str, str]]:
    if tree[0] == "e":
        return [(tree[1], tree[2])]
    return [x for t in tree[1] for x in elements(t)]


def param_names(tree) -> list[str]:
    out = []
    for kind, name in elements(tree):
        out += [name] if kind != "Q" else [name, name + "_alpha"]
    return out


def _z(tree, w, p, k):
    """Impedance of a subtree; ``k`` = index of the next parameter."""
    if tree[0] == "e":
        kind = tree[1]
        if kind == "R":
            return np.full(w.shape, p[k] + 0j), k + 1
        if kind == "C":
            return 1.0 / (1j * w * p[k]), k + 1
        if kind == "L":
            return 1j * w * p[k], k + 1
        if kind == "Q":
            return 1.0 / (p[k] * (1j * w) ** p[k + 1]), k + 2
        return p[k] * (1 - 1j) / np.sqrt(w), k + 1                 # W
    zs = []
    for t in tree[1]:
        z, k = _z(t, w, p, k)
        zs.append(z)
    if tree[0] == "s":
        return sum(zs), k
    return 1.0 / sum(1.0 / z for z in zs), k


def impedance(circuit, f, params) -> np.ndarray:
    """Z at frequencies f [Hz]; ``params`` as a list in the order of ``param_names`` or a dict by name."""
    tree = parse(circuit) if isinstance(circuit, str) else circuit
    names = param_names(tree)
    p = [float(params[n]) for n in names] if isinstance(params, dict) else [float(x) for x in params]
    if len(p) != len(names):
        raise EISError(f"{len(names)} Parameter erwartet: {', '.join(names)}")
    w = 2 * math.pi * np.asarray(f, float)
    if np.any(w <= 0):
        raise EISError("Frequenzen > 0")
    return _z(tree, w, p, 0)[0]


# ----------------------------------------------------------------------------- start values and fit
def _start(tree, f, Z):
    """Rough start values from the spectrum: high-frequency intercept for the first R, the low-frequency real part
    for the others, the frequency of the largest −Z'' for capacitances."""
    f = np.asarray(f, float)
    hi, lo = int(np.argmax(f)), int(np.argmin(f))
    R_hf = max(float(Z.real[hi]), 1e-3 * float(np.abs(Z).max()))
    R_lf = max(float(Z.real[lo]) - R_hf, 1e-3 * float(np.abs(Z).max()))
    w_pk = 2 * math.pi * float(f[int(np.argmax(-Z.imag))])
    out, first_r = [], True
    for kind, _ in elements(tree):
        if kind == "R":
            out.append(R_hf if first_r else R_lf)
            first_r = False
        elif kind == "C":
            out.append(1.0 / (w_pk * R_lf))
        elif kind == "Q":
            out += [1.0 / (w_pk * R_lf), 0.9]
        elif kind == "L":
            out.append(1e-7)
        else:
            out.append(0.1 * R_lf * math.sqrt(2 * math.pi * float(f[lo])))
    return out


def fit(circuit: str, f, Z, p0=None, fixed=None) -> dict:
    """Fit an equivalent circuit to a spectrum (f [Hz], complex Z [Ω] or (Z', Z'') pairs)."""
    from . import fitting as FT
    tree = parse(circuit)
    names = param_names(tree)
    f = np.asarray(f, float)
    Z = np.asarray(Z)
    if Z.ndim == 2:
        Z = Z[:, 0] + 1j * Z[:, 1]
    Z = Z.astype(complex)
    if len(f) != len(Z) or len(f) < len(names) + 2:
        raise EISError(f"zu wenige Frequenzen für {len(names)} Parameter")
    if np.any(f <= 0) or not np.all(np.isfinite(Z)):
        raise EISError("Frequenzen > 0 und endliche Impedanzen")
    start = list(p0) if p0 is not None else _start(tree, f, Z)
    if isinstance(p0, dict):
        start = [float(p0[n]) for n in names]
    fixed = dict(fixed or {})
    free = [n for n in names if n not in fixed]
    if not free:
        raise EISError("alle Parameter fest")
    is_a = [n.endswith("_alpha") for n in free]
    for n, x in zip(names, start):
        if not n.endswith("_alpha") and not x > 0:
            raise EISError(f"Startwert {n} > 0")

    def to_q(vals):
        return np.array([math.log(v / (1 - v)) if a else math.log(v) for v, a in zip(vals, is_a)])

    def from_q(q):
        return [1.0 / (1.0 + math.exp(-x)) if a else math.exp(x) for x, a in zip(q, is_a)]

    def full(q):
        d = dict(zip(free, from_q(q)))
        return [fixed[n] if n in fixed else d[n] for n in names]

    wt = 1.0 / np.abs(Z)
    y = np.concatenate([Z.real * wt, Z.imag * wt])

    def model(_x, q):
        zm = _z(tree, 2 * math.pi * f, full(q), 0)[0]
        return np.concatenate([zm.real * wt, zm.imag * wt])

    q0 = to_q([min(max(v, 1e-6), 1 - 1e-6) if a else v for v, a in zip([dict(zip(names, start))[n] for n in free], is_a)])
    try:
        q, cov, sse, dof, ok = FT._lm(model, q0, None, y, iters=400)
    except Exception as e:                                       # noqa: BLE001 – the fitter raises its own error type
        raise EISError(f"Anpassung: {e}") from None
    vals = full(q)
    se = {}
    if cov is not None:
        d = np.sqrt(np.clip(np.diag(cov), 0, None))
        for n, x, a, s in zip(free, from_q(q), is_a, d):
            se[n] = s * x * (1 - x) if a else s * x               # delta method back from log / logit
    zf = _z(tree, 2 * math.pi * f, vals, 0)[0]
    return {"circuit": circuit, "names": names, "params": dict(zip(names, vals)), "stderr": se,
            "fixed": sorted(fixed), "chi2": float(sse), "dof": int(dof), "chi2_red": float(sse / dof) if dof > 0 else None,
            "converged": bool(ok), "Z_fit": zf, "rel_res_max": float(np.abs((zf - Z) / np.abs(Z)).max()), "start": start}


# ----------------------------------------------------------------------------- derived quantities
def cpe_capacitance(Q: float, alpha: float, R: float) -> float:
    """Effective capacitance [F] of a CPE in parallel with R (Hsu & Mansfeld 2001)."""
    Q, alpha, R = float(Q), float(alpha), float(R)
    if not (Q > 0 and 0 < alpha <= 1 and R > 0):
        raise EISError("Q > 0, 0 < α ≤ 1, R > 0")
    return Q ** (1 / alpha) * R ** ((1 - alpha) / alpha)


def exchange_current(Rct: float, A: float = 1.0, n: float = 1, T: float = 298.15) -> dict:
    """i_0 = R·T/(n·F·R_ct) [A] and j_0 = i_0/A [A/cm² for A in cm²]."""
    Rct, A, n, T = float(Rct), float(A), float(n), float(T)
    if not (Rct > 0 and A > 0 and n > 0 and T > 0):
        raise EISError("R_ct, A, n, T > 0")
    i0 = R_GAS * T / (n * F * Rct)
    return {"i0": i0, "j0": i0 / A}
