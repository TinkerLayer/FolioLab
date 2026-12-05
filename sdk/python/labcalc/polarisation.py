"""Open-circuit potential and potentiodynamic polarisation: evaluation beyond the Tafel fit, and a ranked consistency
list of metal classes (EC-1, EC-2 in docs/ELECTROCHEMISTRY.md).

Everything here is reader independent: arrays in, dicts out. The Tafel fit itself lives in the Werkstoffe module
(``werk.corrcreep.tafel``); this module adds what a corrosion lab reads from the same two files:

* ``ocp_summary``       final value (mean of the last window), drift, stability flag, shape of E(t)
* ``control_check``     points where the potentiostat did not hold the applied potential (iR, compliance)
* ``passive_region``    plateau of lg|j| after E_corr (passive range and i_pass)
* ``breakdown``         potential where |j| first exceeds a current-density criterion (E_b)
* ``transients``        current drops between steps while E rises (metastable pitting)
* ``identify``          ranked list of metal classes from ``data/corrosion_signatures.json``
* ``nova_roles``        column roles of a Metrohm Autolab NOVA export by column name

Potentials in V, current densities in µA/cm², time in s. Potential windows of the signature library are vs SCE; a
measured scale is converted with the reference-electrode table of the same file (``to_sce``).
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "corrosion_signatures.json"
SCE_VS_SHE = 0.2412

__all__ = ["ocp_summary", "control_check", "passive_region", "breakdown", "transients", "identify", "nova_roles",
           "to_sce", "references", "electrolytes", "signatures", "FEATURES"]

FEATURES = ("Ecorr", "passive", "ipass", "Eb", "transients", "icorr")


class PolarisationError(ValueError):
    pass


@lru_cache(maxsize=1)
def signatures() -> dict:
    return json.loads(DATA.read_text("utf-8"))


def references() -> dict:
    """Reference electrodes: id → {de, en, E_vs_SHE, src}."""
    return signatures()["references"]


def electrolytes() -> dict:
    return signatures()["electrolytes"]


def to_sce(E, ref: str | None):
    """Potential(s) measured against reference ``ref`` (id of the table) on the SCE scale; None if ``ref`` is unknown."""
    r = references().get(ref or "")
    if r is None:
        return None
    return np.asarray(E, float) + (float(r["E_vs_SHE"]) - SCE_VS_SHE)


# ----------------------------------------------------------------------------- OCP
def ocp_summary(t, E, window_s: float = 60.0, drift_limit: float = 1.0) -> dict:
    """Final OCP as the mean over the last ``window_s`` seconds (or the last third of a short record), drift in mV/min
    from a straight line over the same window, stability against ``drift_limit`` (mV/min), shape of the record.

    Returns E_end [V], drift [mV/min], n (points in the window), window_s (as used), t_total [s], E_start, E_min, E_max,
    stable (bool), shape ('ennobling' | 'activating' | 'peak' | 'flat'), fit {a, b} of E = a + b·t over the window.
    """
    t = np.asarray(t, float)
    E = np.asarray(E, float)
    ok = np.isfinite(t) & np.isfinite(E)
    t, E = t[ok], E[ok]
    if len(t) < 5:
        raise PolarisationError("OCP record has fewer than 5 points")
    o = np.argsort(t)
    t, E = t[o], E[o]
    total = float(t[-1] - t[0])
    w = float(window_s)
    if total < 1.5 * w:                                          # short record: last third
        w = total / 3.0
    sel = t >= t[-1] - w
    if sel.sum() < 3:
        sel = np.zeros(len(t), bool)
        sel[-3:] = True
    tw, Ew = t[sel], E[sel]
    b, a = np.polyfit(tw - tw[0], Ew, 1)                          # V/s
    drift = float(b) * 1e3 * 60.0
    E_end = float(Ew.mean())
    n0 = max(3, len(t) // 10)
    E_start = float(E[:n0].mean())
    k = int(np.argmax(E))
    inner = n0 <= k < len(t) - n0
    if inner and E[k] - max(E_start, E_end) > 0.001:
        shape = "peak"
    elif E_end - E_start > 0.001:
        shape = "ennobling"
    elif E_end - E_start < -0.001:
        shape = "activating"
    else:
        shape = "flat"
    return {"E_end": E_end, "drift": drift, "n": int(sel.sum()), "window_s": w, "t_total": total,
            "E_start": E_start, "E_min": float(E.min()), "E_max": float(E.max()),
            "stable": abs(drift) <= float(drift_limit), "drift_limit": float(drift_limit), "shape": shape,
            "fit": {"a": float(a), "b": float(b)}, "t0": float(tw[0])}


# ----------------------------------------------------------------------------- PDP
def control_check(E_applied, E_we, tol_V: float = 0.05) -> np.ndarray:
    """True where the working-electrode potential deviates from the applied potential by more than ``tol_V``: the
    potentiostat did not hold the potential (iR drop, current compliance). Such points belong in no fit."""
    Ea = np.asarray(E_applied, float)
    Ew = np.asarray(E_we, float)
    with np.errstate(invalid="ignore"):
        return np.isfinite(Ea) & np.isfinite(Ew) & (np.abs(Ea - Ew) > float(tol_V))


def passive_region(E, j, Ecorr: float, ok=None, slope_max: float = 0.5, min_width: float = 0.2, j_max: float = 1000.0,
                   start: float = 0.1) -> dict | None:
    """Longest stretch above E_corr + ``start`` where |d lg j / dE| < ``slope_max`` dec/V, at least ``min_width`` V wide
    and below ``j_max`` µA/cm² (a plateau at hundreds of mA/cm² is a current limit, not passivity).

    Returns {E0, E1, width, j_pass (median µA/cm²), j_min, j_max, n} or None.
    """
    E = np.asarray(E, float)
    j = np.asarray(j, float)
    m = np.isfinite(E) & np.isfinite(j) & (E > Ecorr + start) & (j > 0) & (j < j_max)
    if ok is not None:
        m &= np.asarray(ok, bool)
    idx = np.where(m)[0]
    if len(idx) < 6:
        return None
    Es, lj = E[idx], np.log10(j[idx])
    o = np.argsort(Es)
    Es, lj, idx = Es[o], lj[o], idx[o]
    if np.ptp(Es) <= 0:
        return None
    slope = np.gradient(lj, Es)
    flat = np.abs(slope) < slope_max
    best = None
    i = 0
    while i < len(flat):
        if not flat[i]:
            i += 1
            continue
        k = i
        while k + 1 < len(flat) and flat[k + 1]:
            k += 1
        if Es[k] - Es[i] >= min_width and (best is None or Es[k] - Es[i] > Es[best[1]] - Es[best[0]]):
            best = (i, k)
        i = k + 1
    if best is None:
        return None
    a, b = best
    jp = 10 ** lj[a:b + 1]
    return {"E0": float(Es[a]), "E1": float(Es[b]), "width": float(Es[b] - Es[a]), "j_pass": float(np.median(jp)),
            "j_min": float(jp.min()), "j_max": float(jp.max()), "n": int(b - a + 1)}


def breakdown(E, j, Ecorr: float, level: float = 100.0, ok=None, hold: int = 3, E_from: float | None = None) -> dict | None:
    """First potential above ``E_from`` (default E_corr; with a passive range: its start, so that the active peak before
    the passivation does not count) where |j| exceeds ``level`` µA/cm² and stays above it for ``hold`` points;
    interpolated in lg j between the last point below and the first above. Returns {E_b, level, j_before, j_after}."""
    E = np.asarray(E, float)
    j = np.abs(np.asarray(j, float))
    m = np.isfinite(E) & np.isfinite(j) & (E > (Ecorr if E_from is None else E_from))
    if ok is not None:
        m &= np.asarray(ok, bool)
    idx = np.where(m)[0]
    if len(idx) < hold + 1:
        return None
    Es, js = E[idx], j[idx]
    o = np.argsort(Es)
    Es, js = Es[o], js[o]
    for i in range(1, len(Es) - hold + 1):
        if js[i - 1] <= level and np.all(js[i:i + hold] > level):
            lo, hi = max(js[i - 1], 1e-9), js[i]
            Eb = float(np.interp(math.log10(level), [math.log10(lo), math.log10(hi)], [Es[i - 1], Es[i]])) if hi > lo else float(Es[i])
            return {"E_b": Eb, "level": float(level), "j_before": float(js[i - 1]), "j_after": float(js[i]),
                    "E_before": float(Es[i - 1]), "E_after": float(Es[i])}
    return None


def transient_points(E, j, lo: float, hi: float, factor: float = 2.0) -> np.ndarray:
    """Mask of the points that end a current transient: between ``lo`` and ``hi`` (V), |j| falls by more than
    ``factor`` from the previous point while the potential still rises (metastable pit that repassivated). The
    marked point is the one after the drop; the peak before it is the transient itself."""
    E = np.asarray(E, float)
    j = np.abs(np.asarray(j, float))
    m = np.zeros(len(E), bool)
    for i in range(1, len(E)):
        if lo < E[i] < hi and E[i] > E[i - 1] and j[i] > 0 and j[i - 1] > factor * j[i]:
            m[i - 1] = True
    return m


def transients(E, j, lo: float, hi: float, factor: float = 2.0) -> int:
    """Number of current transients between ``lo`` and ``hi`` (V); see ``transient_points``."""
    return int(transient_points(E, j, lo, hi, factor).sum())


# ----------------------------------------------------------------------------- identification
def _range_verdict(x, lo, hi, tol_add=0.0, tol_mul=1.0):
    if x is None or not np.isfinite(x):
        return "na"
    if lo <= x <= hi:
        return "ok"
    if (lo - tol_add) / tol_mul <= x <= (hi + tol_add) * tol_mul if tol_mul != 1.0 else (lo - tol_add) <= x <= (hi + tol_add):
        return "weak"
    return "no"


def _cur_verdict(x, rng, f):
    if x is None or rng is None or not np.isfinite(x) or x <= 0:
        return "na"
    lo, hi = rng
    if lo <= x <= hi:
        return "ok"
    if lo / f <= x <= hi * f:
        return "weak"
    return "no"


def _pot_verdict(x, rng, tol):
    if x is None or rng is None or not np.isfinite(x):
        return "na"
    lo, hi = rng
    if lo <= x <= hi:
        return "ok"
    if lo - tol <= x <= hi + tol:
        return "weak"
    return "no"


_W = {"ok": 1.0, "weak": 0.5, "no": 0.0}


def identify(obs: dict, electrolyte: str = "chloride", ref: str | None = None, E_max: float | None = None) -> dict:
    """Ranked consistency list of the signature classes.

    ``obs``: Ecorr [V, measured scale], passive (bool), ipass [µA/cm²] or None, Eb [V, measured scale] or None,
    transients (int), icorr [µA/cm²]. ``ref``: id of the reference electrode (converts to SCE); None → potential
    windows are not scored. ``E_max``: last potential of the scan (a breakdown that was never reached counts only up
    to there).

    Returns {electrolyte, scale_known, transpassive (bool: E_b lies above the transpassive limit), features used,
    candidates: [{id, de, en, metal, score, n, verdicts: {feature: ok|weak|no|na}, src}], note}.
    """
    sig = signatures()
    tol = sig["tolerance"]
    el = electrolyte if electrolyte in sig["electrolytes"] and electrolyte != "other" else None
    shift = to_sce(0.0, ref)
    scale = shift is not None
    Ec = float(obs["Ecorr"]) + float(shift) if scale and obs.get("Ecorr") is not None else None
    Eb_raw = obs.get("Eb")
    Eb = float(Eb_raw) + float(shift) if scale and Eb_raw is not None else None
    Emax_sce = float(E_max) + float(shift) if scale and E_max is not None else None
    transpassive = bool(Eb is not None and Eb > tol["transpassive_V_SCE"])
    has_break = Eb_raw is not None and not transpassive
    # the scan may have stopped before a breakdown could show: then "no breakdown" says little
    scan_short = scale and Emax_sce is not None and Emax_sce < 0.6 and not has_break
    ipass = obs.get("ipass")
    passive = bool(obs.get("passive"))
    ntr = int(obs.get("transients") or 0)
    icorr = obs.get("icorr")
    out = []
    for c in sig["classes"]:
        s = c.get(el) if el else None
        if s is None:
            continue
        v = {}
        v["Ecorr"] = _pot_verdict(Ec, s.get("Ecorr"), tol["E_V"]) if scale else "na"
        exp_p = s["passive"]
        if exp_p == "yes":
            v["passive"] = "ok" if passive else "no"
        elif exp_p == "no":
            v["passive"] = "no" if passive else ("weak" if has_break else "ok")
        else:                                                    # pits at E_corr: no window, breakdown right away
            v["passive"] = "no" if passive else ("ok" if has_break else "weak")
        v["ipass"] = _cur_verdict(ipass, s.get("ipass"), tol["j_factor"]) if s.get("ipass") and passive else ("na" if not s.get("ipass") else "no")
        eb = s.get("Eb")
        if eb is None:                                           # active metal: no E_b defined
            v["Eb"] = "na"
        elif eb == "none":
            v["Eb"] = "weak" if scan_short else ("ok" if not has_break else "no")
        else:
            if not has_break:
                v["Eb"] = "weak" if scan_short or not scale else "no"
            else:
                v["Eb"] = _pot_verdict(Eb, eb, tol["E_V"]) if scale else "ok"
        tr = s.get("transients", "no")
        if tr == "typical":
            v["transients"] = "ok" if ntr >= 2 else "weak"
        elif tr == "rare":
            v["transients"] = "ok" if ntr <= 1 else "weak"
        else:
            v["transients"] = "ok" if ntr == 0 else ("weak" if ntr == 1 else "no")
        v["icorr"] = _cur_verdict(icorr, s.get("icorr"), tol["j_factor"])
        used = [k for k, x in v.items() if x != "na"]
        score = sum(_W[v[k]] for k in used) / len(used) if used else 0.0
        out.append({"id": c["id"], "de": c["de"], "en": c["en"], "short": list(c.get("short") or [c["de"], c["en"]]),
                    "metal": c.get("metal"), "score": round(score, 3),
                    "n": len(used), "n_ok": sum(1 for k in used if v[k] == "ok"), "n_weak": sum(1 for k in used if v[k] == "weak"),
                    "verdicts": v, "windows": {k: s.get(k) for k in ("Ecorr", "passive", "ipass", "Eb", "transients", "icorr")},
                    "src": list(c.get("src") or [])})
    out.sort(key=lambda r: (-r["score"], -r["n_ok"], r["id"]))
    note = ""
    if not out:
        note = "no signature rows for this electrolyte"
    elif len(out) > 1 and out[0]["score"] - out[1]["score"] < 0.15:
        note = "ambiguous"
    elif out[0]["score"] < 0.6:
        note = "weak"
    return {"electrolyte": electrolyte, "scale_known": scale, "ref": ref, "transpassive": transpassive, "scan_short": bool(scan_short),
            "features": list(FEATURES), "candidates": out, "note": note,
            # True: compared with the printed sources; "accessible": compared with accessible sources only; False: not checked
            "checked": sig.get("checked") or False, "check": dict(sig.get("check") or {}),
            "observed": {"Ecorr_sce": Ec, "Eb_sce": Eb, "passive": passive, "ipass": ipass, "transients": ntr, "icorr": icorr}}


# ----------------------------------------------------------------------------- NOVA export
_NOVA = (("E", "WE(1).Potential"), ("I", "WE(1).Current"), ("Eappl", "Potential applied"), ("over", "Overload"),
         ("t", "Time"), ("ocp", "OCP value"), ("dEdt", "dWE(1).Potential/dt"), ("tcorr", "Corrected time"))


def nova_roles(names) -> dict:
    """Column roles of a Metrohm Autolab NOVA export from the column names (as the table reader gives them, unit
    stripped): {role: index}. ``kind`` is 'nova_pdp' (potential and current), 'nova_ocp' (time and potential, no
    current) or '' when the names do not match."""
    roles = {}
    low = [str(n or "").strip().lower() for n in names]
    for role, name in _NOVA:
        key = name.lower()
        for k, n in enumerate(low):
            if n == key or n.startswith(key + " ") or n.startswith(key + "("):
                roles.setdefault(role, k)
                break
    if "E" in roles and "I" in roles:
        roles["kind"] = "nova_pdp"
    elif "E" in roles and "t" in roles:
        roles["kind"] = "nova_ocp"
    else:
        roles["kind"] = ""
    return roles
