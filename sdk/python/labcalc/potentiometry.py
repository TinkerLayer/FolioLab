"""Potentiometry: ion-selective electrodes and redox titrations (ticket EC-9, second part).

Ion-selective electrodes (terms after IUPAC, Buck & Lindner 1994):

* ``nernst_slope`` – ideal slope S = ln10·RT/(zF) per decade of activity (59.16/z mV at 25 °C);
* ``calibration`` – straight line E = E₀ + S·lg a through standards, slope as % of the ideal one;
* ``concentration`` – a = 10^((E − E₀)/S);
* ``standard_addition`` – one known addition: c_x = c_s·V_s/(V_x + V_s) / (10^(ΔE/S) − V_x/(V_x + V_s));
* ``gran_addition`` – several additions: (V₀ + V)·10^(E/S) is linear in V and cuts the V axis at −c_x·V₀/c_s
  (Gran 1952);
* ``gran_titration`` – titration with an ISE for the titrated ion: before the end point (V₀ + V)·10^(E/S) falls
  linearly to zero at V_eq.

Redox titrations:

* ``redox_titration`` – curve E(V) for an analyte in its reduced form titrated with an oxidant: electron balance
  n_a·c_a·V₀·f_a(E) = n_t·c_t·V·f_t(E) with the Nernst fractions of both couples (formal potentials, pH included),
  solved for E at each V; equivalence V_eq = n_a·c_a·V₀/(n_t·c_t), E_eq = (n_a·E_a + n_t·E_t)/(n_a + n_t).
  Couples with one oxidised and one reduced particle; for others (Cr₂O₇²⁻/Cr³⁺) the curve is an approximation.
* ``inflection`` – end point of a measured curve at the largest |dE/dV| (parabola through the three points around
  the maximum).
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import chem
from . import potentials as POT

F = chem.FARADAY
R = chem.R_GAS
T0 = 298.15
REFS_ISE = ["buck1994"]
REFS_GRAN = ["gran1952"]
REFS_REDOX = ["harris"]


class PotentiometryError(ValueError):
    pass


def _arr(x, name, n=2):
    a = np.asarray(x, float)
    if a.ndim != 1 or len(a) < n or not np.all(np.isfinite(a)):
        raise PotentiometryError(f"{name}: mindestens {n} endliche Werte")
    return a


def _line(x, y):
    b, a = np.polyfit(x, y, 1)
    res = y - (a + b * x)
    ss = float(np.sum((y - y.mean()) ** 2))
    return float(a), float(b), (1.0 - float(np.sum(res ** 2)) / ss) if ss > 0 else 1.0


def nernst_slope(z: int, T: float = T0) -> float:
    """S = ln10·RT/(zF) in V per decade (signed with z)."""
    z = int(z)
    if z == 0:
        raise PotentiometryError("Ladung z ≠ 0")
    return math.log(10) * R * float(T) / (z * F)


def calibration(a, E, z: int | None = None, T: float = T0) -> dict:
    """E = E₀ + S·lg a through the standards (a or c, E in V); with z the slope in % of the ideal one."""
    a, E = _arr(a, "a"), _arr(E, "E")
    if len(a) != len(E) or np.any(a <= 0):
        raise PotentiometryError("a > 0 und gleich viele Werte")
    E0, S, r2 = _line(np.log10(a), E)
    out = {"E0": E0, "S": S, "S_mV": S * 1000.0, "r2": r2, "n": len(a)}
    if z:
        Si = nernst_slope(z, T)
        out.update(S_ideal=Si, percent=100.0 * S / Si)
    return out


def concentration(E: float, E0: float, S: float) -> float:
    if not S:
        raise PotentiometryError("Steilheit S ≠ 0")
    return 10 ** ((float(E) - float(E0)) / float(S))


def standard_addition(E1: float, E2: float, S: float, Vx: float, Vs: float, cs: float) -> dict:
    """One known addition of V_s of a standard c_s to V_x of sample: E1 before, E2 after (V)."""
    Vx, Vs, cs, S = float(Vx), float(Vs), float(cs), float(S)
    if not (Vx > 0 and Vs > 0 and cs > 0) or S == 0:
        raise PotentiometryError("V_x, V_s, c_s > 0 und S ≠ 0")
    q = 10 ** ((float(E2) - float(E1)) / S) - Vx / (Vx + Vs)
    if q <= 0:
        raise PotentiometryError("Potentialänderung passt nicht zu einer Zugabe (ΔE zu klein oder falsches Vorzeichen von S)")
    return {"c_x": cs * Vs / (Vx + Vs) / q, "dE": float(E2) - float(E1)}


def gran_addition(V, E, S: float, V0: float, cs: float) -> dict:
    """Multiple standard addition: G = (V₀ + V)·10^(E/S) against V; x-intercept V_i = −c_x·V₀/c_s."""
    V, E = _arr(V, "V", 3), _arr(E, "E", 3)
    if len(V) != len(E):
        raise PotentiometryError("gleich viele V- und E-Werte")
    S, V0, cs = float(S), float(V0), float(cs)
    G = (V0 + V) * 10 ** ((E - E.max()) / S)                     # scaled to avoid overflow; the intercept is unchanged
    a, b, r2 = _line(V, G)
    if b == 0:
        raise PotentiometryError("Gran-Gerade ohne Steigung")
    Vi = -a / b
    return {"V_int": Vi, "c_x": -Vi * cs / V0, "r2": r2, "G": G.tolist()}


def gran_titration(V, E, S: float, V0: float) -> dict:
    """Points before the end point: G = (V₀ + V)·10^(E/S) falls linearly to zero at V_eq."""
    V, E = _arr(V, "V", 3), _arr(E, "E", 3)
    if len(V) != len(E):
        raise PotentiometryError("gleich viele V- und E-Werte")
    G = (float(V0) + V) * 10 ** ((E - E.max()) / float(S))
    a, b, r2 = _line(V, G)
    if b >= 0:
        raise PotentiometryError("Gran-Funktion fällt nicht: Punkte nach dem Endpunkt oder Vorzeichen von S prüfen")
    return {"V_eq": -a / b, "r2": r2, "G": G.tolist()}


def _couple(c, pH, T):
    """(formal potential, n, name, src) from a couple name of the potential table or a tuple (E, n)."""
    if isinstance(c, (tuple, list)):
        return float(c[0]), int(c[1]), f"E = {c[0]} V, n = {c[1]}", []
    r = POT.nernst(str(c), 1.0, 1.0, pH, T) if pH is not None else None
    st = POT.standard(str(c), T)
    return float(r["E"] if r else st["E0"]), int(st["n"]), st["couple"], st["src"]


def _frac(x):
    return 1.0 / (1.0 + math.exp(max(-700.0, min(700.0, x))))


def redox_titration(analyte, c_a: float, V0: float, titrant, c_t: float, V_max: float, n: int = 201,
                    pH: float | None = None, T: float = T0) -> dict:
    """Curve E(V) vs SHE; ``analyte`` and ``titrant`` are couple names (``"Fe3+/Fe2+"``, ``"Ce4+/Ce3+"``) or (E, n).
    The analyte starts in its reduced form, the titrant is the oxidised form of its couple."""
    Ea, na, nma, sa = _couple(analyte, pH, T)
    Et, nt, nmt, st = _couple(titrant, pH, T)
    c_a, V0, c_t, V_max = float(c_a), float(V0), float(c_t), float(V_max)
    if min(c_a, V0, c_t, V_max) <= 0:
        raise PotentiometryError("Konzentrationen und Volumina > 0")
    if Et <= Ea:
        raise PotentiometryError("Das Titrationsmittel muss das stärkere Oxidationsmittel sein (E_t > E_a)")
    k = F / (R * float(T))
    Veq = na * c_a * V0 / (nt * c_t)
    Vs = np.linspace(V_max / n, V_max, n)
    Es = []
    for V in Vs:
        lo, hi = Ea - 2.0, Et + 2.0
        for _ in range(100):
            E = 0.5 * (lo + hi)
            h = na * c_a * V0 * _frac(-na * k * (E - Ea)) - nt * c_t * V * _frac(nt * k * (E - Et))
            lo, hi = (lo, E) if h > 0 else (E, hi)
        Es.append(0.5 * (lo + hi))
    return {"V": Vs.tolist(), "E": Es, "V_eq": Veq, "E_eq": (na * Ea + nt * Et) / (na + nt),
            "analyte": {"couple": nma, "E": Ea, "n": na}, "titrant": {"couple": nmt, "E": Et, "n": nt},
            "src": sorted(set(sa) | set(st))}


def inflection(V, E) -> dict:
    """End point of a measured curve: largest |ΔE/ΔV| between neighbours, refined by a parabola."""
    V, E = _arr(V, "V", 4), _arr(E, "E", 4)
    o = np.argsort(V)
    V, E = V[o], E[o]
    dV = np.diff(V)
    if np.any(dV <= 0):
        raise PotentiometryError("V-Werte doppelt")
    d = np.abs(np.diff(E) / dV)
    Vm = 0.5 * (V[1:] + V[:-1])
    i = int(np.argmax(d))
    if 0 < i < len(d) - 1:
        x, y = Vm[i - 1:i + 2], d[i - 1:i + 2]
        A = np.polyfit(x, y, 2)
        Ve = float(-A[1] / (2 * A[0])) if A[0] < 0 else float(Vm[i])
        Ve = min(max(Ve, float(x[0])), float(x[2]))
    else:
        Ve = float(Vm[i])
    return {"V_eq": Ve, "E_eq": float(np.interp(Ve, V, E)), "dEdV_max": float(d[i])}


def cite_sources(src: str) -> list[str]:
    return REFS_ISE if re.search(r"\bSnernst\s*\(", src or "") else []


# ----------------------------------------------------------------------------- Rechner
def calc_Snernst(ctx, ion, T=T0):
    if not isinstance(ion, str):
        raise PotentiometryError('Snernst("Ca2+") – Ion mit Ladung in Anführungszeichen')
    m = re.search(r"(\d*)\s*([+-])\s*$", ion.replace("⁺", "+").replace("⁻", "-"))
    if not m:
        raise PotentiometryError(f"Ion {ion!r}: Ladung fehlt (Na+, Ca2+, F-)")
    z = int(m.group(1) or 1) * (1 if m.group(2) == "+" else -1)
    return nernst_slope(z, float(T))


def register_calc_functions():
    from . import expr as E
    from . import units as U
    E.register_string_function("Snernst", calc_Snernst, 1, 2, U.kind_dims("voltage"),
                               'Snernst("Ca2+", T) – ideale Steilheit einer ionenselektiven Elektrode je Dekade', "Elektrochemie")
