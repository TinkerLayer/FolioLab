"""Pourbaix (potential–pH) diagrams of metal–water systems at 25 °C (ticket EC-7).

Data: ΔfG° of the species from ``data/thermo.json`` (CODATA key values where given, otherwise the NBS tables,
Wagman et al. 1982), the classic species sets of Pourbaix's atlas (1974) per metal.

Method: every species M_k H_h O_o^z is formed from the metal by
``k M + o H₂O → M_k H_h O_o^z + (2o − h) H⁺ + n e⁻`` with ``n = z + 2o − h``. Per metal atom its Gibbs energy relative
to the metal is linear in pH and E (vs SHE):

    g(pH, E) = [ΔfG° − o·ΔfG°(H₂O) + RT ln a − (2o − h)·RT ln10·pH − n·F·E] / k

with a = activity of a dissolved species (default 10⁻⁶, Pourbaix's convention for "corrosion"), 1 for solids. The
predominant species at (pH, E) has the lowest g. Each region is the intersection of half-planes g_i ≤ g_j, a convex
polygon, computed exactly by clipping the window. Reading: the metal itself → immunity, a dissolved species →
corrosion, a solid oxide or hydroxide → passivation (possible, not certain: whether the film protects is not
thermodynamics).

Water: H₂ line E = −s·pH and O₂ line E = −ΔfG°(H₂O)/(2F) − s·pH, s = RT ln10/F.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from . import chem

F = chem.FARADAY
R = chem.R_GAS
T0 = 298.15
DATA = Path(__file__).resolve().parent / "data" / "thermo.json"
REFS = ["pourbaix1974", "cox1989", "wagman1982"]

# the species sets of the atlas (simplified: oxides/hydroxides as Pourbaix drew them, where thermo.json has ΔfG°)
SYSTEMS = {
    "Fe": [("Fe", "cr"), ("Fe^2+", "aq"), ("Fe^3+", "aq"), ("HFeO2^-", "aq"), ("Fe3O4", "cr"), ("Fe2O3", "cr")],
    "Cu": [("Cu", "cr"), ("Cu^+", "aq"), ("Cu^2+", "aq"), ("HCuO2^-", "aq"), ("CuO2^2-", "aq"), ("Cu2O", "cr"), ("CuO", "cr")],
    "Zn": [("Zn", "cr"), ("Zn^2+", "aq"), ("HZnO2^-", "aq"), ("ZnO2^2-", "aq"), ("ZnO", "cr")],
    "Ni": [("Ni", "cr"), ("Ni^2+", "aq"), ("Ni(OH)2", "cr")],
    "Al": [("Al", "cr"), ("Al^3+", "aq"), ("AlO2^-", "aq"), ("Al2O3", "cr")],
}


class PourbaixError(ValueError):
    pass


@lru_cache(maxsize=1)
def _thermo() -> dict:
    """(formula, phase) → (ΔfG° kJ/mol, source); CODATA preferred over NBS."""
    d = json.loads(DATA.read_text("utf-8"))
    out = {}
    for x in d["species"]:
        if x.get("G") is None:
            continue
        k = (x["f"], x.get("ph"))
        if k not in out or (x.get("src") == "codata" and out[k][1] != "codata"):
            out[k] = (float(x["G"]), x.get("src"))
    return out


def _parse(f: str):
    m = re.match(r"^(.*?)(?:\^(\d*)([+-]))?$", f)
    base, num, sign = m.group(1), m.group(2), m.group(3)
    z = (int(num) if num else 1) * (1 if sign == "+" else -1) if sign else 0
    c = chem._formula_counts(base)
    return base, z, {k: float(v) for k, v in c.items()}


def species(metal: str, a: float = 1e-6, T: float = T0) -> list[dict]:
    """Species of the system with their linear coefficients g = c − p·pH − q·E (J per mol of metal atoms)."""
    if metal not in SYSTEMS:
        raise PourbaixError(f"System {metal} nicht vorhanden; vorhanden: {', '.join(SYSTEMS)}")
    a = float(a)
    if not (0 < a <= 1):
        raise PourbaixError("Aktivität zwischen 0 und 1")
    th = _thermo()
    Gw = th[("H2O", "l")][0] * 1000.0
    out = []
    for f, ph in SYSTEMS[metal]:
        if (f, ph) not in th:
            raise PourbaixError(f"ΔfG° von {f}({ph}) fehlt in thermo.json")
        G, src = th[(f, ph)]
        base, z, cnt = _parse(f)
        k, h, o = cnt.get(metal, 0.0), cnt.get("H", 0.0), cnt.get("O", 0.0)
        if k <= 0 or set(cnt) - {metal, "H", "O"}:
            raise PourbaixError(f"{f}: keine Spezies des Systems {metal}")
        n = z + 2 * o - h
        lna = math.log(a) if ph == "aq" else 0.0
        c = (G * 1000.0 - o * Gw + R * T * lna) / k
        out.append({"f": f, "ph": ph, "k": k, "h": h, "o": o, "z": z, "n": n, "G": G, "src": src,
                    "c": c, "p": (2 * o - h) * R * T * math.log(10) / k, "q": n * F / k,
                    "kind": "metal" if (f == metal and ph == "cr") else ("aq" if ph == "aq" else "solid")})
    return out


REGION = {"metal": "immunity", "aq": "corrosion", "solid": "passivation"}


def _clip(poly, A, B, C):
    """Keep the part of a polygon where A + B·pH + C·E ≤ 0 (Sutherland–Hodgman)."""
    out = []
    n = len(poly)
    for i in range(n):
        P, Q = poly[i], poly[(i + 1) % n]
        fp, fq = A + B * P[0] + C * P[1], A + B * Q[0] + C * Q[1]
        if fp <= 0:
            out.append(P)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            out.append((P[0] + t * (Q[0] - P[0]), P[1] + t * (Q[1] - P[1])))
    return out


_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def pretty(f: str) -> str:
    """Formula for display: Fe2O3 → Fe₂O₃, Fe^2+ → Fe²⁺, HFeO2^- → HFeO₂⁻."""
    base, _, ch = f.partition("^")
    return re.sub(r"(?<=[A-Za-z)])(\d+)", lambda m: m.group(1).translate(_SUB), base) + ch.translate(_SUP)


def _centre(poly):
    return (sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly))


def _inside(poly, x, y) -> bool:
    """Point in a convex polygon (either orientation)."""
    sg = 0
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        c = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        if abs(c) < 1e-12:
            continue
        if sg == 0:
            sg = 1 if c > 0 else -1
        elif (c > 0) != (sg > 0):
            return False
    return True


def _label_point(poly, nchar: int, pH, E):
    """Where a label of ``nchar`` characters fits inside the field: the box (about 0.016 of the pH span per character
    plus a margin, 0.035 of the E span high, i.e. 8 pt text in the report and 12 px on the page) must lie inside the
    polygon; the fitting point nearest the centre, or None (the field is then too narrow for a name and is listed below
    the figure)."""
    hw = (0.016 * nchar + 0.02) * (pH[1] - pH[0]) / 2
    hh = 0.035 * (E[1] - E[0]) / 2
    fits = lambda x, y: all(_inside(poly, x + dx, y + dy) for dx in (-hw, hw) for dy in (-hh, hh))   # noqa: E731
    cx, cy = _centre(poly)
    if fits(cx, cy):
        return (cx, cy)
    x0, x1 = min(x for x, _ in poly), max(x for x, _ in poly)
    y0, y1 = min(y for _, y in poly), max(y for _, y in poly)
    best = None
    for i in range(1, 24):
        for j in range(1, 24):
            x, y = x0 + (x1 - x0) * i / 24, y0 + (y1 - y0) * j / 24
            if fits(x, y):
                d = ((x - cx) / (pH[1] - pH[0])) ** 2 + ((y - cy) / (E[1] - E[0])) ** 2
                if best is None or d < best[0]:
                    best = (d, x, y)
    return (best[1], best[2]) if best else None


def _area(poly):
    return 0.5 * abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))))


def diagram(metal: str, a: float = 1e-6, pH=(-2.0, 16.0), E=(-2.0, 2.2), T: float = T0) -> dict:
    """Regions of the diagram as convex polygons in (pH, E vs SHE), water lines and the species list."""
    sp = species(metal, a, T)
    box = [(pH[0], E[0]), (pH[1], E[0]), (pH[1], E[1]), (pH[0], E[1])]
    regions = []
    for i, s in enumerate(sp):
        poly = box
        for j, t in enumerate(sp):
            if i == j or not poly:
                continue
            # g_i − g_j ≤ 0  ⇔  (c_i − c_j) − (p_i − p_j)·pH − (q_i − q_j)·E ≤ 0
            poly = _clip(poly, s["c"] - t["c"], -(s["p"] - t["p"]), -(s["q"] - t["q"]))
        if len(poly) >= 3 and _area(poly) > 1e-9:
            lab = pretty(s["f"])
            at = _label_point(poly, len(lab), pH, E)
            regions.append({"f": s["f"], "label": lab, "ph": s["ph"], "kind": s["kind"], "region": REGION[s["kind"]],
                            "poly": [list(p) for p in poly], "label_at": list(at or _centre(poly)), "small": at is None})
    s_ = R * T * math.log(10) / F
    E_O2 = -_thermo()[("H2O", "l")][0] * 1000.0 / (2 * F)
    return {"metal": metal, "a": a, "T": T, "pH": list(pH), "E": list(E), "regions": regions,
            "water": {"H2": [0.0, -s_], "O2": [E_O2, -s_]}, "species": [{k: v for k, v in x.items() if k in ("f", "ph", "kind", "G", "src")} for x in sp],
            "src": sorted({x["src"] for x in sp})}


def stable(metal: str, E: float, pH: float, a: float = 1e-6, T: float = T0) -> dict:
    """Predominant species at (pH, E vs SHE) and the reading immunity / corrosion / passivation; whether the point
    lies between the water lines."""
    sp = species(metal, a, T)
    g = [s["c"] - s["p"] * float(pH) - s["q"] * float(E) for s in sp]
    i = min(range(len(sp)), key=lambda k: g[k])
    s_ = R * T * math.log(10) / F
    E_O2 = -_thermo()[("H2O", "l")][0] * 1000.0 / (2 * F)
    return {"f": sp[i]["f"], "ph": sp[i]["ph"], "kind": sp[i]["kind"], "region": REGION[sp[i]["kind"]], "E": float(E), "pH": float(pH),
            "in_water": bool(-s_ * pH <= E <= E_O2 - s_ * pH), "margin_kJ": sorted(g)[1] / 1000.0 - g[i] / 1000.0}


def boundary(metal: str, f1: str, f2: str, a: float = 1e-6, T: float = T0) -> dict:
    """Line between two species of the system: E = E0 + slope·pH, or a vertical line pH = const (acid–base pair)."""
    sp = {s["f"]: s for s in species(metal, a, T)}
    try:
        s, t = sp[f1], sp[f2]
    except KeyError as e:
        raise PourbaixError(f"Spezies {e.args[0]} nicht im System {metal}") from None
    dc, dp, dq = s["c"] - t["c"], s["p"] - t["p"], s["q"] - t["q"]
    if abs(dq) < 1e-9:
        if abs(dp) < 1e-12:
            raise PourbaixError("keine Grenze zwischen diesen Spezies")
        return {"vertical": True, "pH": dc / dp}
    return {"vertical": False, "E0": dc / dq, "slope": -dp / dq}
