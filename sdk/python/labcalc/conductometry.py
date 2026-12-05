"""Conductometry (ticket EC-9, first part).

* ``cell_constant`` – K_cell = κ_ref / G from a calibration solution (KCl standards, ``KCL``);
* ``molar_conductivity`` – Λ = κ / c (S·cm²/mol from κ in S/cm and c in mol/L: Λ = 1000·κ/c);
* ``lambda0`` – limiting molar conductivity of a salt or acid from the ions (Kohlrausch's law of independent
  migration), Λ° = ν₊·λ₊ + ν₋·λ₋ with the molar ionic conductivities of ``IONS`` (25 °C);
* ``kohlrausch`` – strong electrolyte: Λ = Λ° − K·√c, straight line in √c;
* ``ostwald`` – weak electrolyte: α = Λ/Λ°, K_a = c·α²/(1 − α); without Λ° the linear form
  1/Λ = 1/Λ° + c·Λ/(K_a·Λ°²) gives both;
* ``endpoint`` – conductometric titration: two straight branches, the split with the smallest total squared
  residual, the end point where they cross; optional dilution correction κ·(V₀ + V)/V₀.

Units: κ in S/cm, c in mol/L, Λ and λ in S·cm²/mol (the units of the tables).
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import chem

REFS_IONS = ["crc_ionic"]
REFS_KCL = ["astmd1125"]
REFS_LAW = ["atkins"]

# molar ionic conductivity λ° at infinite dilution, 25 °C, S·cm²/mol (= z × the equivalent value of the table)
_EQ = {   # ion: (z, equivalent conductivity λ°/z)
    "H^+": (1, 349.65), "Li^+": (1, 38.66), "Na^+": (1, 50.08), "K^+": (1, 73.48), "Rb^+": (1, 77.8), "Cs^+": (1, 77.2),
    "NH4^+": (1, 73.5), "Ag^+": (1, 61.9), "Mg^2+": (2, 53.0), "Ca^2+": (2, 59.47), "Sr^2+": (2, 59.4), "Ba^2+": (2, 63.6),
    "Cu^2+": (2, 53.6), "Zn^2+": (2, 52.8),
    "OH^-": (-1, 198.0), "F^-": (-1, 55.4), "Cl^-": (-1, 76.31), "Br^-": (-1, 78.1), "I^-": (-1, 76.8), "NO3^-": (-1, 71.42),
    "ClO4^-": (-1, 67.3), "HCO3^-": (-1, 44.5), "CH3COO^-": (-1, 40.9), "HCOO^-": (-1, 54.6), "SO4^2-": (-2, 80.0),
    "CO3^2-": (-2, 69.3),
}
IONS = {k: {"z": z, "lambda_eq": v, "lambda": abs(z) * v} for k, (z, v) in _EQ.items()}

# KCl calibration solutions at 25 °C, S/cm (values as commonly quoted after ASTM D1125)
KCL = {0.001: 147.0e-6, 0.01: 1413.0e-6, 0.1: 12.88e-3, 1.0: 111.9e-3}


class ConductometryError(ValueError):
    pass


def _arr(x, name):
    a = np.asarray(x, float)
    if a.ndim != 1 or len(a) < 2 or not np.all(np.isfinite(a)):
        raise ConductometryError(f"{name}: mindestens zwei endliche Werte")
    return a


def _line(x, y):
    """Least squares y = a + b·x with R²."""
    b, a = np.polyfit(x, y, 1)
    res = y - (a + b * x)
    ss = float(np.sum((y - y.mean()) ** 2))
    return float(a), float(b), (1.0 - float(np.sum(res ** 2)) / ss) if ss > 0 else 1.0, float(np.sum(res ** 2))


def kcl_standard(c: float) -> dict:
    """κ of a KCl calibration solution (0.001, 0.01, 0.1 or 1 mol/L, 25 °C)."""
    for k, v in KCL.items():
        if abs(float(c) - k) < 1e-9:
            return {"c": k, "kappa": v, "src": REFS_KCL}
    raise ConductometryError(f"KCl-Standard {c} mol/L nicht in der Tabelle ({', '.join(str(k) for k in KCL)})")


def cell_constant(G: float, kappa_ref: float) -> dict:
    """K_cell = κ_ref / G (1/cm from S/cm and S); R = 1/G."""
    G, k = float(G), float(kappa_ref)
    if not (G > 0 and k > 0):
        raise ConductometryError("Leitwert und κ_ref müssen > 0 sein")
    return {"K_cell": k / G, "R": 1.0 / G}


def kappa(G: float, K_cell: float) -> float:
    """κ = K_cell·G."""
    if not (float(G) >= 0 and float(K_cell) > 0):
        raise ConductometryError("G ≥ 0 und K_cell > 0")
    return float(K_cell) * float(G)


def molar_conductivity(kappa_S_cm: float, c_mol_L: float) -> float:
    """Λ = 1000·κ/c in S·cm²/mol."""
    if not float(c_mol_L) > 0:
        raise ConductometryError("c muss > 0 sein")
    return 1000.0 * float(kappa_S_cm) / float(c_mol_L)


def _ion_key(s: str) -> str:
    s = s.strip().replace("⁺", "^+").replace("⁻", "^-").replace("²", "2")
    m = re.match(r"^(.*?)(\^?)(\d?)([+-])$", s)
    if not m:
        raise ConductometryError(f"Ion {s!r}: Ladung fehlt (z. B. Na+, Ca2+, SO4^2-)")
    base, _, num, sg = m.groups()
    key = f"{base}^{num}{sg}" if num and num != "1" else f"{base}^{sg}"
    if key not in IONS:
        raise ConductometryError(f"Ion {s!r} nicht in der Tabelle")
    return key


def ion(s: str) -> dict:
    k = _ion_key(s)
    return {"ion": k, **IONS[k], "src": REFS_IONS}


def lambda0(salt: str) -> dict:
    """Λ° of a salt, acid or base from the ions of the table: ``"NaCl"``, ``"CaCl2"``, ``"CH3COOH"``, or explicit
    ions ``"Ca2+, Cl-"`` (then ν from electroneutrality)."""
    s = str(salt).strip()
    if "," in s or " " in s:
        a, b = [_ion_key(x) for x in re.split(r"[,\s]+", s) if x][:2]
        za, zb = IONS[a]["z"], IONS[b]["z"]
        if za * zb >= 0:
            raise ConductometryError("ein Kation und ein Anion angeben")
        g = math.gcd(abs(za), abs(zb))
        na, nb = abs(zb) // g, abs(za) // g
        return _l0(a, na, b, nb)
    try:
        want = {k: float(v) for k, v in chem._formula_counts(s).items()}
    except Exception as e:                                       # noqa: BLE001
        raise ConductometryError(f"Formel {s!r}: {e}") from None
    for a, ia in IONS.items():
        if ia["z"] <= 0:
            continue
        for b, ib in IONS.items():
            if ib["z"] >= 0:
                continue
            g = math.gcd(ia["z"], -ib["z"])
            na, nb = -ib["z"] // g, ia["z"] // g
            got = {}
            for f, nu in ((a, na), (b, nb)):
                for el, v in chem._formula_counts(f.split("^")[0]).items():
                    got[el] = got.get(el, 0.0) + nu * float(v)
            if got == want:
                return _l0(a, na, b, nb)
    raise ConductometryError(f"{s!r} lässt sich nicht aus den Ionen der Tabelle bilden")


def _l0(a, na, b, nb):
    L = na * IONS[a]["lambda"] + nb * IONS[b]["lambda"]
    return {"Lambda0": L, "ions": [[a, na, IONS[a]["lambda"]], [b, nb, IONS[b]["lambda"]]], "src": REFS_IONS}


def kohlrausch(c, Lam) -> dict:
    """Λ = Λ° − K·√c (strong electrolyte, small c)."""
    c, L = _arr(c, "c"), _arr(Lam, "Λ")
    if len(c) != len(L) or np.any(c <= 0):
        raise ConductometryError("c > 0 und gleich viele Werte")
    a, b, r2, _ = _line(np.sqrt(c), L)
    return {"Lambda0": a, "K": -b, "r2": r2, "n": len(c)}


def ostwald(c, Lam, Lambda0: float | None = None) -> dict:
    """Weak electrolyte. With Λ°: α and K_a per point and their mean; without: the straight line
    1/Λ = 1/Λ° + (c·Λ)/(K_a·Λ°²) gives Λ° and K_a (c in mol/L, K_a in mol/L)."""
    c, L = _arr(c, "c"), _arr(Lam, "Λ")
    if len(c) != len(L) or np.any(c <= 0) or np.any(L <= 0):
        raise ConductometryError("c, Λ > 0 und gleich viele Werte")
    if Lambda0:
        a_ = L / float(Lambda0)
        if np.any(a_ >= 1):
            raise ConductometryError("Λ ≥ Λ°: kein schwacher Elektrolyt oder Λ° zu klein")
        Ka = c * a_ ** 2 / (1 - a_)
        return {"Lambda0": float(Lambda0), "alpha": a_.tolist(), "Ka_each": Ka.tolist(), "Ka": float(Ka.mean()),
                "pKa": -math.log10(float(Ka.mean())), "fitted": False}
    a, b, r2, _ = _line(c * L, 1.0 / L)
    if not (a > 0 and b > 0):
        raise ConductometryError("Ostwald-Gerade ohne positiven Achsenabschnitt und Steigung")
    L0 = 1.0 / a
    Ka = a * a / b
    return {"Lambda0": L0, "Ka": Ka, "pKa": -math.log10(Ka), "alpha": (L / L0).tolist(), "r2": r2, "fitted": True}


def endpoint(V, k, V0: float | None = None, min_pts: int = 3) -> dict:
    """Conductometric end point: split the curve into two straight branches (each ≥ ``min_pts`` points) with the
    least total squared residual; V_eq at their crossing. ``V0`` (sample volume) applies κ·(V₀ + V)/V₀."""
    V, k = _arr(V, "V"), _arr(k, "κ")
    if len(V) != len(k):
        raise ConductometryError("gleich viele V- und κ-Werte")
    o = np.argsort(V)
    V, k = V[o], k[o]
    if V0:
        k = k * (float(V0) + V) / float(V0)
    if len(V) < 2 * min_pts:
        raise ConductometryError(f"mindestens {2 * min_pts} Punkte")
    best = None
    for s in range(min_pts, len(V) - min_pts + 1):
        a1, b1, r1, q1 = _line(V[:s], k[:s])
        a2, b2, r2, q2 = _line(V[s:], k[s:])
        if best is None or q1 + q2 < best[0]:
            best = (q1 + q2, s, a1, b1, a2, b2, r1, r2)
    _, s, a1, b1, a2, b2, r1, r2 = best
    if abs(b1 - b2) < 1e-15:
        raise ConductometryError("beide Äste parallel: kein Schnittpunkt")
    Veq = (a2 - a1) / (b1 - b2)
    return {"V_eq": float(Veq), "kappa_eq": float(a1 + b1 * Veq), "split": int(s),
            "branch1": {"a": a1, "b": b1, "r2": r1}, "branch2": {"a": a2, "b": b2, "r2": r2},
            "corrected": bool(V0), "V": V.tolist(), "kappa": k.tolist(),
            "inside": bool(V[s - 1] - 1e-12 <= Veq <= V[s] + 1e-12) or bool(V[0] <= Veq <= V[-1])}


def cite_sources(src: str) -> list[str]:
    keys = []
    if re.search(r"\bL0\s*\(", src or ""):
        keys += REFS_IONS + REFS_LAW
    if re.search(r"\bkKCl\s*\(", src or ""):
        keys += REFS_KCL
    return keys


# ----------------------------------------------------------------------------- Rechner
def calc_L0(ctx, salt):
    if not isinstance(salt, str):
        raise ConductometryError('L0("NaCl") – Formel in Anführungszeichen')
    return lambda0(salt)["Lambda0"] * 1e-4                       # S·m²/mol


def calc_kKCl(ctx, c):
    if not isinstance(c, str):
        raise ConductometryError('kKCl("0.01") – Konzentration in mol/L in Anführungszeichen')
    return kcl_standard(float(c.replace(",", ".")))["kappa"] * 100.0   # S/m


def register_calc_functions():
    from . import expr as E
    from . import units as U
    g = "Elektrochemie"
    S = U.kind_dims("conductance")
    L, N = U.kind_dims("length"), U.kind_dims("amount") if "amount" in U.KINDS else (0, 0, 0, 0, 0, 1, 0)
    lam = tuple(s + 2 * l - n for s, l, n in zip(S, L, N))
    kap = tuple(s - l for s, l in zip(S, L))
    E.register_string_function("L0", calc_L0, 1, 1, lam,
                               'L0("NaCl") – Grenzleitfähigkeit Λ° aus den Ionenleitfähigkeiten (Kohlrausch, 25 °C)', g)
    E.register_string_function("kKCl", calc_kKCl, 1, 1, kap,
                               'kKCl("0.01") – Leitfähigkeit der KCl-Kalibrierlösung (25 °C)', g)
