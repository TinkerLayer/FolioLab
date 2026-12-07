"""Mass-loss coupons and cathodic protection (EC-6).

- ``mass_loss_rate(W, A, t, D)``: ASTM G1 (§8.1) corrosion rate CR = K·W/(A·T·D) with W in g, A in cm², T in h,
  D in g/cm³, in every unit of §8.1.2. For the mass-flux units K contains D, so D cancels. g/(m²·d) is derived
  from g/(m²·h) (× 24).
- ``cleaning_cycles(n, W)``: repeated cleaning (G1 §7.1.2): mass loss against the number of equal cleaning cycles
  gives two lines AB (corrosion product removal) and BC (base metal attack); the mass loss due to corrosion lies
  at about point B, the intersection. The breakpoint is chosen by least squares.
- ``replicates(values)``: mean, standard deviation and relative standard deviation of replicate coupons.
- ``cp_design(...)``: DNV-RP-B401 (2010) current demand I_c = A·i_c·f_c (§7.4.1) and net anode mass
  M_a = I_cm·t_f·8760/(u·ε) (§7.7.1) with the default current densities (Tables 10-1/10-2), coating breakdown
  factors f_c = a + b·t (Table 10-4, §6.4.4–6.4.5), anode capacities (Table 10-6) and utilisation factors
  (Table 10-8).
"""
from __future__ import annotations

import math

import numpy as np

__all__ = ["CorrosionError", "G1_K", "mass_loss_rate", "cleaning_cycles", "replicates", "CP_CURRENT", "CP_COATING",
           "CP_ANODES", "CP_UTILISATION", "coating_factors", "cp_design", "cite_sources", "register_calc_functions",
           "G102_K1", "VALENCE", "equivalent_weight", "g102_rate"]

REFS_G1 = ["astmg1"]
REFS_CP = ["dnvrpb401"]
REFS_G102 = ["astmg102"]


class CorrosionError(ValueError):
    pass


# ---------------------------------------------------------------- ASTM G102: rate from the corrosion current density
# One implementation for Werkstoffe (Tafel), Elektrochemie and Rechner (IN-5). K₁ = 3.27·10⁻³ mm·g/(µA·cm·a) is
# G102 (Faraday's law with the year and unit factors, rounded as given in the standard; the section was not seen).
G102_K1 = 3.27e-3
VALENCE = {"Fe": 2, "Al": 3, "Cu": 2, "Zn": 2, "Ni": 2, "Mg": 2, "Ti": 4, "Cr": 3, "Sn": 2, "Pb": 2, "Ag": 1, "Co": 2}


def equivalent_weight(el: str) -> dict:
    """EW = M/n of a pure metal (standard atomic weight, usual valence) and its density from the materials database."""
    from . import chem
    from . import materials as Mt
    if el not in VALENCE:
        raise CorrosionError(f"Für {el} ist keine Wertigkeit hinterlegt")
    M = chem.element_weight(el)[0]
    try:
        rho = Mt.get(el, "rho") / 1000
    except Mt.MatError:
        rho = None
    return {"el": el, "M": M, "n": VALENCE[el], "EW": M / VALENCE[el], "rho": rho}


def g102_rate(icorr_uA_cm2: float, EW: float, rho: float) -> dict:
    """Penetration rate CR = K₁·i_corr·EW/ρ (ASTM G102) in mm/a, mpy and µm/a; i_corr in µA/cm², ρ in g/cm³."""
    i, ew, r = float(icorr_uA_cm2), float(EW), float(rho)
    if r <= 0 or ew <= 0 or i < 0:
        raise CorrosionError("i_corr nicht negativ, EW und ρ positiv")
    cr = G102_K1 * i * ew / r
    return {"mm_a": cr, "mpy": cr / 0.0254, "um_a": cr * 1e3, "refs": REFS_G102}


# ASTM G1-90 §8.1.2: unit → (K, K contains the density D)
G1_K = {
    "mpy": (3.45e6, False), "in/y": (3.45e3, False), "in/month": (2.87e2, False), "mm/y": (8.76e4, False),
    "um/y": (8.76e7, False), "pm/s": (2.78e6, False),
    "g/(m2·h)": (1.00e4, True), "mdd": (2.40e6, True), "ug/(m2·s)": (2.78e6, True),
    "g/(m2·d)": (2.40e5, True),                       # abgeleitet: 24 × g/(m²·h)
}
_ALIAS = {"mm/a": "mm/y", "µm/y": "um/y", "µm/a": "um/y", "um/a": "um/y", "g/m2h": "g/(m2·h)", "g/(m2*h)": "g/(m2·h)",
          "g/(m2h)": "g/(m2·h)", "g/m2d": "g/(m2·d)", "g/(m2*d)": "g/(m2·d)", "g/(m2d)": "g/(m2·d)", "mg/(dm2·d)": "mdd",
          "µg/(m2·s)": "ug/(m2·s)", "ipy": "in/y", "mils/y": "mpy"}


def _unit(u: str) -> str:
    u = str(u or "").strip().replace("²", "2")
    u = _ALIAS.get(u, u)
    if u not in G1_K:
        raise CorrosionError(f"Einheit {u} unbekannt; möglich: {', '.join(G1_K)}")
    return u


def mass_loss_rate(W_g: float, A_cm2: float, t_h: float, D_gcm3: float | None = None) -> dict:
    """Corrosion rate from mass loss W (g), exposed area A (cm²), time T (h) and density D (g/cm³) in all G1 units."""
    W, A, T = float(W_g), float(A_cm2), float(t_h)
    if A <= 0 or T <= 0 or W < 0:
        raise CorrosionError("Fläche und Zeit positiv, Massenverlust nicht negativ")
    rates = {}
    for u, (K, has_D) in G1_K.items():
        if has_D:
            rates[u] = K * W / (A * T)
        elif D_gcm3:
            rates[u] = K * W / (A * T * float(D_gcm3))
    return {"rates": rates, "W": W, "A": A, "T": T, "D": float(D_gcm3) if D_gcm3 else None, "refs": REFS_G1}


def _line(x, y):
    b, a = np.polyfit(x, y, 1)
    return float(a), float(b), float(np.sum((y - (a + b * x)) ** 2))


def cleaning_cycles(n, W) -> dict:
    """Point B of the repeated-cleaning plot (G1 §7.1.2): two least-squares lines (≥2 points each) and their
    intersection. Returns {W_B, n_B, AB, BC (a, b), split} or raises with fewer than 4 points."""
    x, y = np.asarray(n, float), np.asarray(W, float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    o = np.argsort(x)
    x, y = x[o], y[o]
    if len(x) < 4:
        raise CorrosionError("mindestens vier Reinigungsschritte")
    best = None
    for k in range(2, len(x) - 1):
        l1, l2 = _line(x[:k], y[:k]), _line(x[k:], y[k:])
        sse = l1[2] + l2[2]
        if best is None or sse < best[0] - 1e-15:
            best = (sse, k, l1, l2)
    _, k, (a1, b1, _), (a2, b2, _) = best
    if abs(b1 - b2) < 1e-15:
        raise CorrosionError("beide Geraden parallel: kein Knickpunkt B")
    nB = (a2 - a1) / (b1 - b2)
    return {"W_B": a1 + b1 * nB, "n_B": nB, "AB": {"a": a1, "b": b1}, "BC": {"a": a2, "b": b2}, "split": int(k),
            "W_0": a2, "refs": REFS_G1}


def replicates(values) -> dict:
    v = np.asarray([float(x) for x in values if x is not None and math.isfinite(float(x))])
    if len(v) == 0:
        raise CorrosionError("keine Werte")
    s = float(v.std(ddof=1)) if len(v) > 1 else None
    mean = float(v.mean())
    return {"n": int(len(v)), "mean": mean, "s": s, "rsd": (s / mean if s is not None and mean else None),
            "min": float(v.min()), "max": float(v.max())}


# ----------------------------------------------------------------------------- DNV-RP-B401 (2010)
# depth band → climate → (initial, final, mean) design current density for bare steel in A/m² (Tables 10-1, 10-2)
CP_CURRENT = {
    "0-30":    {"tropical": (0.150, 0.100, 0.070), "subtropical": (0.170, 0.110, 0.080), "temperate": (0.200, 0.130, 0.100), "arctic": (0.250, 0.170, 0.120)},
    "30-100":  {"tropical": (0.120, 0.080, 0.060), "subtropical": (0.140, 0.090, 0.070), "temperate": (0.170, 0.110, 0.080), "arctic": (0.200, 0.130, 0.100)},
    "100-300": {"tropical": (0.140, 0.090, 0.070), "subtropical": (0.160, 0.110, 0.080), "temperate": (0.190, 0.140, 0.090), "arctic": (0.220, 0.170, 0.110)},
    ">300":    {"tropical": (0.180, 0.130, 0.090), "subtropical": (0.200, 0.150, 0.100), "temperate": (0.220, 0.170, 0.110), "arctic": (0.220, 0.170, 0.110)},
}
CLIMATES = {"tropical": ">20 °C", "subtropical": "12–20 °C", "temperate": "7–12 °C", "arctic": "<7 °C"}
# coating category → (a, b for 0–30 m, b for >30 m), Table 10-4
CP_COATING = {"I": (0.10, 0.10, 0.05), "II": (0.05, 0.025, 0.015), "III": (0.02, 0.012, 0.008)}
# anode → (electrochemical capacity ε in Ah/kg, closed-circuit potential in V vs Ag/AgCl/seawater), Table 10-6
CP_ANODES = {"al_sw": (2000.0, -1.05), "al_sed": (1500.0, -0.95), "zn_sw": (780.0, -1.00), "zn_sed": (700.0, -0.95)}
# anode type → utilisation factor u, Table 10-8
CP_UTILISATION = {"long_standoff": 0.90, "short_standoff": 0.85, "long_flush": 0.85, "short_flush": 0.80, "bracelet": 0.80}


def coating_factors(category: str | None, t_f: float, depth: str = "0-30") -> dict:
    """Coating breakdown factors: initial f_ci = a, mean f_cm = a + b·t_f/2, final f_cf = a + b·t_f (each ≤ 1).
    Bare steel (category None): 1."""
    if not category:
        return {"fci": 1.0, "fcm": 1.0, "fcf": 1.0, "a": None, "b": None}
    if category not in CP_COATING:
        raise CorrosionError(f"Beschichtungskategorie {category} unbekannt (I, II, III)")
    a, b_sh, b_dp = CP_COATING[category]
    b = b_sh if depth == "0-30" else b_dp
    return {"fci": min(a, 1.0), "fcm": min(a + b * t_f / 2, 1.0), "fcf": min(a + b * t_f, 1.0), "a": a, "b": b}


def cp_design(area_m2: float, t_f: float, depth: str = "0-30", climate: str = "temperate", coating: str | None = None,
              anode: str = "al_sw", anode_type: str = "long_standoff") -> dict:
    """Current demand (initial, mean, final) and net anode mass for one protected area."""
    if depth not in CP_CURRENT:
        raise CorrosionError(f"Tiefenbereich {depth} unbekannt ({', '.join(CP_CURRENT)})")
    if climate not in CLIMATES:
        raise CorrosionError(f"Klima {climate} unbekannt ({', '.join(CLIMATES)})")
    if anode not in CP_ANODES or anode_type not in CP_UTILISATION:
        raise CorrosionError("Anodenwerkstoff oder Anodenform unbekannt")
    A, tf = float(area_m2), float(t_f)
    if A <= 0 or tf <= 0:
        raise CorrosionError("Fläche und Lebensdauer positiv")
    ii, if_, im = CP_CURRENT[depth][climate]
    fc = coating_factors(coating, tf, depth)
    Ici, Icm, Icf = A * ii * fc["fci"], A * im * fc["fcm"], A * if_ * fc["fcf"]
    eps, Ecc = CP_ANODES[anode]
    u = CP_UTILISATION[anode_type]
    M = Icm * tf * 8760 / (u * eps)
    return {"I_ci": Ici, "I_cm": Icm, "I_cf": Icf, "i": {"initial": ii, "final": if_, "mean": im}, "f_c": fc,
            "M_a": M, "eps": eps, "E_cc": Ecc, "u": u, "A": A, "t_f": tf, "depth": depth, "climate": climate,
            "coating": coating, "anode": anode, "anode_type": anode_type, "refs": REFS_CP}


# ----------------------------------------------------------------------------- Rechner
def cite_sources(src: str) -> list[str]:
    """Source keys behind the coupon and CP functions used in a formula line (Rechner report)."""
    import re
    keys = []
    if re.search(r"\bCRml\s*\(", src or ""):
        keys += REFS_G1
    if re.search(r"\b(icp|Mcp)\s*\(", src or ""):
        keys += REFS_CP
    return keys


def _s(x, fn):
    if not isinstance(x, str):
        raise CorrosionError(f'{fn}("…") – Text in Anführungszeichen')
    return x


def calc_CRml(ctx, unit, W, A, t, rho=None):
    """SI in: W kg, A m², t s, rho kg/m³; result: number in the named G1 unit."""
    u = _unit(_s(unit, "CRml"))
    K, has_D = G1_K[u]
    Wg, Acm, th = float(W) * 1e3, float(A) * 1e4, float(t) / 3600.0
    if has_D:
        return K * Wg / (Acm * th)
    if rho is None:
        raise CorrosionError("CRml: Dichte angeben")
    return K * Wg / (Acm * th * float(rho) / 1e3)


def calc_icp(ctx, climate, depth="0-30", which="mean"):
    d = CP_CURRENT.get(_s(depth, "icp")) if isinstance(depth, str) else None
    if d is None or climate not in d:
        raise CorrosionError('icp("temperate", "0-30", "mean") – Klima, Tiefe, initial/mean/final')
    k = {"initial": 0, "final": 1, "mean": 2}.get(_s(which, "icp"))
    if k is None:
        raise CorrosionError("icp: initial, mean oder final")
    return d[climate][k]


def calc_Mcp(ctx, anode, I, t, u=0.90):
    a = CP_ANODES.get(_s(anode, "Mcp"))
    if a is None:
        raise CorrosionError(f"Mcp: Anode {anode} unbekannt ({', '.join(CP_ANODES)})")
    return float(I) * float(t) / 3600.0 / (float(u) * a[0])


def register_calc_functions():
    from . import expr as E
    from . import units as U
    g = "Elektrochemie"
    E.register_string_function("CRml", calc_CRml, 4, 5, U.D0,
                               'CRml("mm/y", W, A, t, ρ) – Abtragsrate aus dem Massenverlust (ASTM G1), Zahl in der genannten Einheit', g)
    E.register_string_function("icp", calc_icp, 1, 3, U.kind_dims("current_density"),
                               'icp("temperate", "0-30", "mean") – Schutzstromdichte für blanken Stahl (DNV-RP-B401)', g)
    E.register_string_function("Mcp", calc_Mcp, 3, 4, U.kind_dims("mass"),
                               'Mcp("al_sw", I_cm, t_f, u) – Netto-Anodenmasse M = I·t/(u·ε) (DNV-RP-B401)', g)
