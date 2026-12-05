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
* ``split_scan``, ``cyclic``  reverse scan of a cyclic polarisation: protection potential, hysteresis (EC-4)
* ``pren``, ``cpt_ramp`` pitting resistance equivalent number; critical pitting temperature from a ramp (EC-4)

Potentials in V, current densities in µA/cm², time in s. Potential windows of the signature library are vs SCE; a
measured scale is converted with the reference-electrode table of the same file (``to_sce``).
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "corrosion_signatures.json"
SCE_VS_SHE = 0.2412

__all__ = ["ocp_summary", "control_check", "passive_region", "breakdown", "transients", "identify", "nova_roles",
           "to_sce", "references", "electrolytes", "signatures", "FEATURES", "split_scan", "cyclic", "pren", "cpt_ramp",
           "PREN_FORMS"]

FEATURES = ("Ecorr", "passive", "ipass", "Eb", "transients", "icorr")
FEATURES_ALL = FEATURES + ("hysteresis", "pren", "tafel", "width")   # only with a cyclic scan / a composition /
# class slopes / an unknown reference electrode
TAFEL_FACTOR = 1.5           # β outside its window by up to this factor: "weak" (EC-14; slopes depend on the fit window)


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


def _width_window(s: dict):
    """E_b − E_corr window [V] that follows from a class's E_corr and E_b windows (EC-14); None without both."""
    ec, eb = s.get("Ecorr"), s.get("Eb")
    if not (isinstance(ec, list) and isinstance(eb, list)):
        return None
    return [max(0.0, eb[0] - ec[1]), eb[1] - ec[0]]


def _tafel_verdict(obs: dict, s: dict, f: float) -> str:
    """EC-14: measured Tafel slopes (``obs`` ba, bc in mV/dec, magnitudes) against the class windows ``s`` ba, bc.
    Only the slopes a class has a window for are compared (β_a only for actively corroding classes: on a passive metal
    the anodic branch is no Tafel line). Both inside → ok; any beyond the factor ``f`` → no; else weak; none → na."""
    vs = []
    for k in ("ba", "bc"):
        x = obs.get(k)
        if s.get(k) and x is not None and np.isfinite(float(x)) and float(x) > 0:
            vs.append(_cur_verdict(float(x), s[k], f))
    if not vs:
        return "na"
    return "no" if "no" in vs else ("ok" if all(x == "ok" for x in vs) else "weak")


def _expected_hysteresis(s: dict) -> str | None:
    """Loop sign a class should show in a cyclic scan (ASTM G61 reading): a pitting window → positive (pits keep
    growing on the way back), no breakdown → negative or none; active metals have no loop to compare."""
    eb = s.get("Eb")
    if s.get("passive") in ("yes", "pits") and isinstance(eb, list):
        return "positive"
    if eb == "none":
        return "negative"
    return None


# ----------------------------------------------------------------------------- own classes (EC-13)
CLASS_FORMAT = "foliolab-korrosionsklassen"


def _pair(x, name, lo=-5.0, hi=5.0, pos=False):
    if x is None:
        return None
    if not (isinstance(x, (list, tuple)) and len(x) == 2):
        raise PolarisationError(f"{name}: [von, bis] erwartet")
    a, b = float(x[0]), float(x[1])
    if not (np.isfinite(a) and np.isfinite(b)) or a > b:
        raise PolarisationError(f"{name}: von ≤ bis, endlich")
    if pos and a <= 0:
        raise PolarisationError(f"{name}: Stromdichten > 0 (µA/cm²)")
    if not pos and (a < lo or b > hi):
        raise PolarisationError(f"{name}: ausserhalb {lo} … {hi}")
    return [a, b]


def validate_class(c: dict) -> dict:
    """An own class in the format of the signature table, checked and normalised. Fields: ``id``, ``de`` (name),
    ``en`` (optional), ``metal`` (optional), ``source`` (free text, required: where the windows come from) and one
    block per electrolyte (``chloride``, ``sulfate``, ``alkaline``, … as in the bundled table) with ``Ecorr`` [V vs
    SCE], ``passive`` (yes / no / pits), ``ipass`` [µA/cm²] or null, ``Eb`` [V vs SCE], ``"none"`` or null,
    ``transients`` (typical / rare / no), ``icorr`` [µA/cm²], optional ``ba`` / ``bc`` [mV/dec]; optional ``pren``
    {"N16": [lo, hi]}."""
    if not isinstance(c, dict):
        raise PolarisationError("Klasse: Objekt erwartet")
    cid = re.sub(r"[^a-z0-9_]+", "_", str(c.get("id") or c.get("de") or "").strip().lower()).strip("_")[:40]
    name = str(c.get("de") or "").strip()[:80]
    src = str(c.get("source") or "").strip()[:300]
    if not cid or not name:
        raise PolarisationError("Klasse: id und Name (de) nötig")
    if not src:
        raise PolarisationError(f"Klasse {name}: Quelle der Fenster fehlt")
    els = [e for e in signatures()["electrolytes"] if e != "other"]
    out = {"id": "user_" + cid, "de": name, "en": str(c.get("en") or name).strip()[:80], "metal": c.get("metal") or None,
           "source": src, "user": True, "short": [name[:24], str(c.get("en") or name).strip()[:24]]}
    n = 0
    for e in els:
        s = c.get(e)
        if s is None:
            continue
        if not isinstance(s, dict):
            raise PolarisationError(f"{name}, {e}: Objekt erwartet")
        p = s.get("passive", "no")
        if p not in ("yes", "no", "pits"):
            raise PolarisationError(f"{name}, {e}: passive = yes, no oder pits")
        tr = s.get("transients", "no")
        if tr not in ("typical", "rare", "no"):
            raise PolarisationError(f"{name}, {e}: transients = typical, rare oder no")
        eb = s.get("Eb")
        out[e] = {"Ecorr": _pair(s.get("Ecorr"), f"{name} E_corr"), "passive": p,
                  "ipass": _pair(s.get("ipass"), f"{name} i_pass", pos=True),
                  "Eb": "none" if eb == "none" else _pair(eb, f"{name} E_b"), "transients": tr,
                  "icorr": _pair(s.get("icorr"), f"{name} i_corr", pos=True)}
        for k in ("ba", "bc"):                                   # optional Tafel-slope windows [mV/dec] (EC-14)
            if s.get(k) is not None:
                out[e][k] = _pair(s.get(k), f"{name} β_{k[1]}", pos=True)
        n += 1
    if not n:
        raise PolarisationError(f"Klasse {name}: kein Elektrolyt mit Fenstern ({', '.join(els)})")
    if c.get("pren"):
        out["pren"] = {"N16": _pair((c["pren"] or {}).get("N16"), f"{name} PREN", 0, 100)}
    return out


_LIBRARY: list[dict] = []


def set_library_classes(rows) -> None:
    """Own classes from the library (``labentry.corrclass_rows``); a module sets them when its library changes."""
    _LIBRARY[:] = [{**c, "id": str(c["id"]).removeprefix("user_")} for c in rows or []]   # identify adds it again


def library_classes() -> list[dict]:
    return [dict(c) for c in _LIBRARY]


def export_classes(classes) -> str:
    """JSON for sharing a bank of own classes between labs."""
    rows = []
    for c in classes or []:
        v = validate_class(c)
        rows.append({k: x for k, x in {**v, "id": v["id"].removeprefix("user_")}.items() if k not in ("user", "short")})
    return json.dumps({"format": CLASS_FORMAT, "version": 1, "classes": rows}, ensure_ascii=False, indent=1)


def import_classes(text: str) -> list[dict]:
    """Own classes from an exported JSON text (or a bare list), each checked; duplicate ids → error."""
    try:
        d = json.loads(text)
    except (TypeError, ValueError) as e:
        raise PolarisationError(f"keine gültige JSON-Datei: {e}") from None
    rows = d.get("classes") if isinstance(d, dict) else d
    if isinstance(d, dict) and d.get("format") not in (None, CLASS_FORMAT):
        raise PolarisationError("Format ist keine Klassentabelle von Folio Lab")
    if not isinstance(rows, list):
        raise PolarisationError("Liste der Klassen fehlt")
    out = [validate_class(c) for c in rows]
    ids = [c["id"] for c in out]
    if len(set(ids)) != len(ids):
        raise PolarisationError("doppelte id in den Klassen")
    return out


def compare_reference(sample: dict, ref: dict) -> dict:
    """Distance of a new scan from a stored reference curve: ΔE_corr and ΔE_b in V (sample − reference, same scale),
    i_corr ratio in decades; ``similar`` when |ΔE_corr| ≤ 0.05 V, |Δlg i_corr| ≤ 0.5 and, where both have one,
    |ΔE_b| ≤ 0.1 V."""
    d = {}
    if sample.get("Ecorr") is not None and ref.get("Ecorr") is not None:
        d["dEcorr"] = float(sample["Ecorr"]) - float(ref["Ecorr"])
    if (sample.get("icorr") or 0) > 0 and (ref.get("icorr") or 0) > 0:
        d["dlg_icorr"] = math.log10(float(sample["icorr"]) / float(ref["icorr"]))
    if sample.get("Eb") is not None and ref.get("Eb") is not None:
        d["dEb"] = float(sample["Eb"]) - float(ref["Eb"])
    d["Eb_only_one"] = (sample.get("Eb") is None) != (ref.get("Eb") is None)
    d["similar"] = bool(abs(d.get("dEcorr", 0)) <= 0.05 and abs(d.get("dlg_icorr", 0)) <= 0.5
                        and abs(d.get("dEb", 0)) <= 0.1 and not d["Eb_only_one"] and "dEcorr" in d)
    return d


def identify(obs: dict, electrolyte: str = "chloride", ref: str | None = None, E_max: float | None = None,
             weights: dict | None = None, user_classes=None) -> dict:
    """Ranked consistency list of the signature classes.

    ``obs``: Ecorr [V, measured scale], passive (bool), ipass [µA/cm²] or None, Eb [V, measured scale] or None,
    transients (int), icorr [µA/cm²]; optional ``hysteresis`` ("positive"/"negative" from ``cyclic``), ``pren``
    (number, 16 N form, from a typed composition) and ``ba``, ``bc`` (Tafel slopes, mV/dec; scored as "tafel" against
    the classes that have slope windows). ``ref``: id of the reference electrode (converts to SCE); None →
    potential windows are not scored. ``E_max``: last potential of the scan (a breakdown that was never reached counts
    only up to there). ``weights``: {feature: weight ≥ 0}, default 1 each; 0 leaves a feature out.
    ``user_classes``: own classes (``validate_class``) ranked after the same rules; they carry ``user`` and
    ``source`` and no bibliography keys.

    Returns {electrolyte, scale_known, transpassive (bool: E_b lies above the transpassive limit), features used,
    candidates: [{id, de, en, metal, score, n, verdicts: {feature: ok|weak|no|na}, src}], note,
    verdict: clear | unsure (two classes within 0.15) | weak (best below 0.6) | none}.
    """
    w = {f: 1.0 for f in FEATURES_ALL}
    for k, x in (weights or {}).items():
        if k not in w:
            raise PolarisationError(f"unknown feature {k}")
        if x is None or not np.isfinite(float(x)) or float(x) < 0:
            raise PolarisationError(f"weight of {k} must be ≥ 0")
        w[k] = float(x)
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
    hyst = obs.get("hysteresis") if obs.get("hysteresis") in ("positive", "negative") else None
    pren_obs = float(obs["pren"]) if obs.get("pren") is not None and np.isfinite(float(obs["pren"])) else None
    # passive-range width E_b − E_corr: independent of the reference electrode, so scored only when the scale is unknown
    # (with a known scale E_corr and E_b are scored themselves and the width would count them twice)
    width_obs = (float(Eb_raw) - float(obs["Ecorr"])) if Eb_raw is not None and obs.get("Ecorr") is not None else None
    out = []
    own = [validate_class(c) for c in (user_classes or [])]
    for c in list(sig["classes"]) + own:
        s = c.get(el) if el else None
        if s is None:
            continue
        v = {}
        v["Ecorr"] = _pot_verdict(Ec, s.get("Ecorr"), tol["E_V"]) if scale else "na"
        exp_p = s.get("passive")
        if exp_p is None:                                        # not reported for this set: not scored (EC-12)
            v["passive"] = "na"
        elif exp_p == "yes":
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
        if tr is None:                                           # no source reports them for this set: not scored (EC-12)
            v["transients"] = "na"
        elif tr == "typical":
            v["transients"] = "ok" if ntr >= 2 else "weak"
        elif tr == "rare":
            v["transients"] = "ok" if ntr <= 1 else "weak"
        else:
            v["transients"] = "ok" if ntr == 0 else ("weak" if ntr == 1 else "no")
        v["icorr"] = _cur_verdict(icorr, s.get("icorr"), tol["j_factor"])
        exp_h = _expected_hysteresis(s)
        v["hysteresis"] = "na" if hyst is None or exp_h is None else ("ok" if hyst == exp_h else "no")
        pw = (c.get("pren") or {}).get("N16")
        v["pren"] = _pot_verdict(pren_obs, pw, tol.get("pren", 3.0)) if pren_obs is not None and pw else "na"
        v["tafel"] = _tafel_verdict(obs, s, tol.get("tafel_factor", TAFEL_FACTOR))
        wwin = _width_window(s)
        v["width"] = _pot_verdict(width_obs, wwin, tol["E_V"]) if wwin and not scale and width_obs is not None else "na"
        used = [k for k, x in v.items() if x != "na" and w[k] > 0]
        wsum = sum(w[k] for k in used)
        score = sum(w[k] * _W[v[k]] for k in used) / wsum if wsum else 0.0
        out.append({"id": c["id"], "de": c["de"], "en": c["en"], "short": list(c.get("short") or [c["de"], c["en"]]),
                    "metal": c.get("metal"), "score": round(score, 3),
                    "n": len(used), "n_ok": sum(1 for k in used if v[k] == "ok"), "n_weak": sum(1 for k in used if v[k] == "weak"),
                    "verdicts": v, "windows": {**{k: s.get(k) for k in FEATURES}, "hysteresis": exp_h, "pren": pw,
                                               "tafel": {k: s[k] for k in ("ba", "bc") if s.get(k)} or None,
                                               "width": wwin},
                    "src": list(c.get("src") or []) + [k for k in (c.get("pren") or {}).get("src", []) if v["pren"] != "na"],
                    **({"user": True, "source": c["source"]} if c.get("user") else {})})
    out.sort(key=lambda r: (-r["score"], -r["n_ok"], r["id"]))
    note = ""
    if not out:
        note = "no signature rows for this electrolyte"
    elif len(out) > 1 and out[0]["score"] - out[1]["score"] < 0.15:
        note = "ambiguous"
    elif out[0]["score"] < 0.6:
        note = "weak"
    verdict = {"": "clear", "ambiguous": "unsure", "weak": "weak"}.get(note, "none")
    return {"electrolyte": electrolyte, "scale_known": scale, "ref": ref, "transpassive": transpassive, "scan_short": bool(scan_short),
            "features": [f for f in FEATURES_ALL if f in FEATURES or any(c["verdicts"][f] != "na" for c in out)],
            "weights": w, "candidates": out, "note": note, "verdict": verdict,
            # True: compared with the printed sources; "accessible": compared with accessible sources only; False: not checked
            "checked": sig.get("checked") or False, "check": dict(sig.get("check") or {}),
            "observed": {"Ecorr_sce": Ec, "Eb_sce": Eb, "passive": passive, "ipass": ipass, "transients": ntr, "icorr": icorr}}


# ----------------------------------------------------------------------------- cyclic polarisation (EC-4)
def split_scan(E, min_return: float = 0.05) -> dict:
    """Forward and reverse branch of a potentiodynamic record. The vertex is the highest potential; points after it
    form the reverse branch when the potential falls by at least ``min_return`` V below the vertex and rose by as
    much before it (a scan that only runs downwards has no reverse branch). Returns {vertex, E_vertex, fwd (indices
    up to the vertex), rev (indices from the vertex on, empty without a reverse scan)}."""
    E = np.asarray(E, float)
    fin = np.isfinite(E)
    if fin.sum() < 2:
        raise PolarisationError("too few potentials")
    k = int(np.nanargmax(np.where(fin, E, -np.inf)))
    tail = E[k:][np.isfinite(E[k:])]
    head = E[:k + 1][np.isfinite(E[:k + 1])]
    rises = len(head) > 1 and float(E[k] - head.min()) >= float(min_return)
    falls = len(tail) > 1 and float(E[k] - tail.min()) >= float(min_return)
    if not (rises and falls):                                      # one-way scan (up or down): everything is forward
        return {"vertex": k, "E_vertex": float(E[k]), "fwd": np.arange(0, len(E)), "rev": np.array([], int)}
    return {"vertex": k, "E_vertex": float(E[k]), "fwd": np.arange(0, k + 1), "rev": np.arange(k, len(E))}


def cyclic(E, j, ok=None, Ecorr: float | None = None, Eb: float | None = None, min_return: float = 0.05) -> dict | None:
    """Reverse scan of a cyclic polarisation curve (ASTM G61): protection (repassivation) potential where the
    reverse branch meets the forward branch again, sign and area of the hysteresis loop, second corrosion potential.

    The reverse branch is compared with the forward branch at equal potential in lg|j|. ``positive`` hysteresis: the
    reverse current is higher than the forward current (pits grew and keep dissolving); E_prot is the first potential
    on the way down where it falls back to the forward current. ``negative``: the reverse current is lower from the
    vertex on (the surface repassivated at once; no protection potential). Areas: ∫ (lg|j_rev| − lg|j_fwd|) dE in
    decade·V and ∫ (|j_rev| − |j_fwd|) dE in µA·V/cm², over the loop down to E_prot (or the end of the overlap).
    ``E_prot > E_corr`` reads as: established pits repassivate at the open-circuit potential.

    Returns None without a reverse branch.
    """
    E = np.asarray(E, float)
    j = np.asarray(j, float)
    sp = split_scan(E, min_return)
    if not len(sp["rev"]):
        return None
    good = np.isfinite(E) & np.isfinite(j) & (j != 0)
    if ok is not None:
        good &= np.asarray(ok, bool)
    f = sp["fwd"][good[sp["fwd"]]]
    r = sp["rev"][good[sp["rev"]]]
    if len(f) < 5 or len(r) < 5:
        return None
    o = np.argsort(E[f])
    Ef, lf = E[f][o], np.log10(np.abs(j[f][o]))
    Er, jr = E[r], j[r]
    lr = np.log10(np.abs(jr))
    inside = (Er >= Ef[0]) & (Er <= Ef[-1])
    d = np.where(inside, lr - np.interp(Er, Ef, lf), np.nan)
    first = next((k for k in range(len(d)) if np.isfinite(d[k]) and abs(Er[k] - sp["E_vertex"]) > 1e-9), None)
    sign = None
    E_prot = None
    stop = None
    if first is not None:
        # near the vertex both branches touch; the sign is read where the potential has fallen by 2 % of the sweep
        span = sp["E_vertex"] - float(np.nanmin(Er))
        look = [k for k in range(len(d)) if np.isfinite(d[k]) and sp["E_vertex"] - Er[k] >= 0.02 * span]
        ref = float(np.nanmedian(d[look[:5]])) if look else float(d[first])
        sign = "positive" if ref > 0 else "negative"
        if sign == "positive":
            for k in range(first + 1, len(d)):
                if np.isfinite(d[k]) and np.isfinite(d[k - 1]) and d[k - 1] > 0 >= d[k]:
                    E_prot = float(np.interp(0.0, [d[k], d[k - 1]], [Er[k], Er[k - 1]]))
                    stop = k
                    break
    seg = slice(0, stop if stop is not None else len(d))
    dd, Es = d[seg], Er[seg]
    m = np.isfinite(dd)
    trap = getattr(np, "trapezoid", None) or np.trapz              # numpy < 2.0 has only trapz
    area_dec = float(trap(dd[m], -Es[m])) if m.sum() >= 2 else None
    jf_at = 10 ** np.interp(Es[m], Ef, lf)
    area_cur = float(trap(np.abs(jr[seg][m]) - jf_at, -Es[m])) if m.sum() >= 2 else None
    E_rcorr = None
    sgn = np.sign(jr)
    for k in range(1, len(jr)):                                  # second corrosion potential on the way down
        if sgn[k - 1] > 0 and sgn[k] < 0:
            E_rcorr = float(np.interp(0.0, [jr[k], jr[k - 1]], [Er[k], Er[k - 1]]))
            break
    out = {"E_vertex": sp["E_vertex"], "j_vertex": float(abs(j[sp["vertex"]])), "n_rev": int(len(r)), "hysteresis": sign,
           "E_prot": E_prot, "area_decV": area_dec, "area_uAV": area_cur, "E_rcorr": E_rcorr,
           "rev": {"E": Er.tolist(), "j": np.abs(jr).tolist()}, "vertex": sp["vertex"]}
    if E_prot is not None and Ecorr is not None:
        out["E_prot_minus_Ecorr"] = E_prot - float(Ecorr)
        out["repassivates"] = bool(E_prot > float(Ecorr))
    if E_prot is not None and Eb is not None:
        out["Eb_minus_E_prot"] = float(Eb) - E_prot
    return out


PREN_FORMS = {
    "N16": {"de": "PREN = Cr + 3,3 Mo + 16 N", "en": "PREN = Cr + 3.3 Mo + 16 N", "Cr": 1.0, "Mo": 3.3, "N": 16.0, "W": 0.0},
    "N30": {"de": "PREN = Cr + 3,3 Mo + 30 N", "en": "PREN = Cr + 3.3 Mo + 30 N", "Cr": 1.0, "Mo": 3.3, "N": 30.0, "W": 0.0},
    "W": {"de": "PREW = Cr + 3,3 (Mo + 0,5 W) + 16 N", "en": "PREW = Cr + 3.3 (Mo + 0.5 W) + 16 N", "Cr": 1.0, "Mo": 3.3, "N": 16.0, "W": 1.65},
}


def pren(Cr: float, Mo: float = 0.0, N: float = 0.0, W: float = 0.0, form: str = "N16") -> dict:
    """Pitting resistance equivalent number from the composition in mass-%. ``form``: N16 (the common form), N30 (often
    used for austenitic grades) or W (tungsten-bearing duplex grades)."""
    if form not in PREN_FORMS:
        raise PolarisationError(f"unknown PREN form {form}")
    c = {"Cr": float(Cr or 0), "Mo": float(Mo or 0), "N": float(N or 0), "W": float(W or 0)}
    if any(v < 0 or v > 100 for v in c.values()):
        raise PolarisationError("composition in mass-% between 0 and 100")
    k = PREN_FORMS[form]
    return {"PREN": sum(k[e] * c[e] for e in c), "form": form, "composition": c, "de": k["de"], "en": k["en"]}


def cpt_ramp(t, T, j, level: float = 100.0, hold_s: float = 60.0) -> dict | None:
    """Critical pitting temperature from a potentiostatic temperature ramp (ASTM G150): the temperature at which the
    current density first exceeds ``level`` µA/cm² and stays above it for ``hold_s`` seconds. Returns {CPT, t, level,
    hold_s, T_max} or None when the criterion is never met."""
    t, T, j = (np.asarray(x, float) for x in (t, T, j))
    m = np.isfinite(t) & np.isfinite(T) & np.isfinite(j)
    t, T, j = t[m], T[m], np.abs(j[m])
    if len(t) < 3:
        raise PolarisationError("too few points in the temperature ramp")
    o = np.argsort(t)
    t, T, j = t[o], T[o], j[o]
    above = j > level
    k = 0
    while k < len(t):
        if not above[k]:
            k += 1
            continue
        e = k
        while e + 1 < len(t) and above[e + 1]:
            e += 1
        if t[e] - t[k] >= hold_s or (e == len(t) - 1 and t[e] - t[k] >= hold_s):
            if k > 0 and j[k] > j[k - 1] > 0:
                Tc = float(np.interp(math.log10(level), [math.log10(max(j[k - 1], 1e-12)), math.log10(j[k])], [T[k - 1], T[k]]))
            else:
                Tc = float(T[k])
            return {"CPT": Tc, "t": float(t[k]), "level": float(level), "hold_s": float(hold_s), "T_max": float(T.max())}
        k = e + 1
    return None


# ----------------------------------------------------------------------------- NOVA export
_NOVA =(("E", "WE(1).Potential"), ("I", "WE(1).Current"), ("Eappl", "Potential applied"), ("over", "Overload"),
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
