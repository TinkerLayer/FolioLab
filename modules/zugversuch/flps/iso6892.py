"""Kennwerte nach dem Muster von ISO 6892-1 (Rp, Rt, ReH/ReL, Z, Lu, n, wahre Spannung) und Statistik einer Serie.

Reine Funktionen auf Arrays (Spannung in MPa, Dehnung dimensionslos, Nullpunkt der Dehnung am Fusspunkt t0), damit jede
einzeln gegen einen bekannten Wert getestet werden kann. Es gibt keine Norm-Konformitätsaussage: die Verfahren folgen
der Beschreibung in ISO 6892-1:2019 (Quelle unten, Angaben nicht am Original geprüft).
"""
from __future__ import annotations

import math

import numpy as np

# Quellen im Format von labcite; nicht am Original geprüft, so gekennzeichnet.
SOURCES = {
    "iso6892-1": {
        "type": "standard", "authors": "ISO", "year": "2019",
        "title": "ISO 6892-1:2019 Metallic materials – Tensile testing – Part 1: Method of test at room temperature",
        "container": "International Organization for Standardization",
        "note": "Rp, Rt, ReH, ReL, Z, A (Verfahren und Begriffe); Angaben nicht am Original geprüft"},
    "iso10275": {
        "type": "standard", "authors": "ISO", "year": "",
        "title": "ISO 10275 Metallic materials – Sheet and strip – Determination of tensile strain hardening exponent",
        "container": "International Organization for Standardization",
        "note": "Verfahren für n; Ausgabejahr und Dehnungsbereich nicht am Original geprüft"},
    "iso10113": {
        "type": "standard", "authors": "ISO", "year": "",
        "title": "ISO 10113 Metallic materials – Sheet and strip – Determination of plastic strain ratio",
        "container": "International Organization for Standardization",
        "note": "Definition r = ε_b / ε_t (Breitendehnung zu Dickendehnung); Ausgabejahr und Auswertedehnung nicht am Original geprüft"},
    "grubbs1969": {
        "type": "article", "authors": "Grubbs, F. E.", "year": "1969",
        "title": "Procedures for Detecting Outlying Observations in Samples",
        "container": "Technometrics", "volume": "11", "issue": "1", "pages": "1–21",
        "note": "Ausreisserprüfung bei einem Ausreisser, zweiseitig; Angaben nicht am Original geprüft"},
}

_NOTE_EN = {
    "iso6892-1": "Rp, Rt, ReH, ReL, Z, A (procedures and terms); details not checked against the original",
    "iso10275": "Procedure for n; year of issue and strain range not checked against the original",
    "iso10113": "Definition r = ε_b / ε_t (width strain to thickness strain); year of issue and evaluation strain not checked "
                "against the original",
    "grubbs1969": "Outlier test for a single outlier, two-sided; details not checked against the original",
}


def source(key: str, lang: str = "de") -> dict:
    """SOURCES[key] with the note in the requested language (reports and the series panel must not mix languages)."""
    rec = dict(SOURCES[key])
    if lang == "en" and key in _NOTE_EN:
        rec["note"] = _NOTE_EN[key]
    return rec


# ------------------------------------------------------------------------------------------- Rp, Rt, ReH, ReL
def rp_offset(strain: np.ndarray, y: np.ndarray, e_mod: float, offset: float, stop: int) -> dict | None:
    """Rp: Spannung am ersten Schnitt der Kurve mit der Parallelen zum elastischen Teil im Abstand `offset` (Dehnung,
    z. B. 0,002). Gerade σ = E·(ε − offset); Suche bis Index `stop` (Höchstkraft), Schnittpunkt linear interpoliert.
    None, wenn die Kurve die Gerade nicht schneidet (spröde) oder E nicht positiv ist."""
    if not (e_mod and e_mod > 0) or offset <= 0:
        return None
    g = y - e_mod * (strain - offset)
    for i in range(1, min(stop, len(y) - 1) + 1):
        if strain[i] > 0 and g[i - 1] > 0 and g[i] <= 0:
            f = g[i - 1] / (g[i - 1] - g[i])
            return {"y": float(y[i - 1] + f * (y[i] - y[i - 1])), "idx": i,
                    "strain": float(strain[i - 1] + f * (strain[i] - strain[i - 1])), "offset": float(offset),
                    "E": float(e_mod)}
    return None


def rt_total(strain: np.ndarray, y: np.ndarray, target: float, stop: int) -> dict | None:
    """Rt: Spannung bei der vorgegebenen Gesamtdehnung (z. B. 0,005), erster Durchgang bis Index `stop`."""
    for i in range(1, min(stop, len(y) - 1) + 1):
        if strain[i - 1] < target <= strain[i]:
            f = (target - strain[i - 1]) / (strain[i] - strain[i - 1])
            return {"y": float(y[i - 1] + f * (y[i] - y[i - 1])), "idx": i, "strain": float(target)}
    return None


def yield_point(y: np.ndarray, start: int, stop: int, noise: float) -> dict | None:
    """Ausgeprägte Streckgrenze: ReH = höchste Spannung vor dem ersten Kraftabfall nach dem elastischen Teil, ReL =
    niedrigste Spannung danach, bis die Spannung wieder ReH erreicht (oder bis `stop`). `noise`: Rauschen in
    Spannungseinheiten; als Kraftabfall zählt mehr als max(3·noise, 1 % des Spitzenwerts). Ein anfängliches
    Einschwingen unter der Plateauhöhe wird nicht abgetrennt: ReL ist das Minimum nach ReH. None ohne ausgeprägte
    Streckgrenze."""
    hi = max(0, start)
    for i in range(hi + 1, min(stop, len(y) - 1) + 1):
        if y[i] > y[hi]:
            hi = i
            continue
        if y[hi] - y[i] > max(3.0 * noise, 0.01 * y[hi]):
            lo, j = i, i
            while j <= min(stop, len(y) - 1) and y[j] < y[hi]:
                if y[j] < y[lo]:
                    lo = j
                j += 1
            return {"ReH": float(y[hi]), "idx_h": hi, "ReL": float(y[lo]), "idx_l": lo, "idx_end": min(j, len(y) - 1)}
    return None


# ------------------------------------------------------------------------------------------- Z, Lu, wahre Kurve, n
def final_area(section: str, width=None, thickness=None, diameter=None, direct=None) -> float | None:
    """Su in mm² aus den Massen der gebrochenen Probe (direkt, rund oder rechteckig); None ohne ausreichende Angaben."""
    if direct and direct > 0:
        return float(direct)
    if section == "rund":
        return math.pi * diameter ** 2 / 4.0 if diameter and diameter > 0 else None
    if section == "rechteckig" and width and thickness and width > 0 and thickness > 0:
        return float(width * thickness)
    return None


def reduction_of_area(s0: float, su: float) -> float | None:
    """Z = (S0 − Su) / S0 · 100 in %."""
    if not (s0 and s0 > 0 and su and su > 0):
        return None
    return (s0 - su) / s0 * 100.0


def elongation_after_fracture(l0: float, lu: float) -> float | None:
    """A = (Lu − L0) / L0 · 100 in % (an der zusammengesetzten Probe gemessen)."""
    if not (l0 and l0 > 0 and lu and lu > 0):
        return None
    return (lu - l0) / l0 * 100.0


def plastic_strain_ratio(b0, l0, b1, l1=None, t0=None, t1=None) -> dict | None:
    """r-Wert (plastisches Dehnungsverhältnis) einer Flachprobe: r = ε_b / ε_t mit den wahren Dehnungen ε_b = ln(b1/b0) in
    der Breite und ε_t in der Dicke (Definition nach ISO 10113, nicht am Original geprüft).

    b0, l0, t0 vor, b1, l1, t1 nach dem Versuch (Messlänge l zwischen denselben Marken, in der Messstrecke gemessen).
    Mit gemessener Dicke t0, t1 ist ε_t = ln(t1/t0); sonst gilt Volumenkonstanz ε_l + ε_b + ε_t = 0, also
    ε_t = −(ln(l1/l0) + ε_b). Gibt None zurück, wenn Angaben fehlen oder ε_t praktisch 0 ist (r wäre nicht bestimmt)."""
    def pos(*vs):
        return all(v is not None and v > 0 and math.isfinite(v) for v in vs)
    if not pos(b0, b1):
        return None
    eb = math.log(b1 / b0)
    out = {"eps_b": eb, "b0": float(b0), "b1": float(b1)}
    if pos(t0, t1):
        et = math.log(t1 / t0)
        out.update(method="thickness", t0=float(t0), t1=float(t1))
        if pos(l0, l1):
            out["eps_l"] = math.log(l1 / l0)
    elif pos(l0, l1):
        el = math.log(l1 / l0)
        et = -(el + eb)
        out.update(method="volume", eps_l=el)
    else:
        return None
    if pos(l0, l1):
        out["elong_pct"] = (l1 / l0 - 1.0) * 100.0
    if abs(et) < 1e-6:
        return None
    out.update(eps_t=et, r=eb / et)
    return out


def true_curve(strain: np.ndarray, y: np.ndarray, stop: int) -> tuple[np.ndarray, np.ndarray]:
    """Wahre Spannung σ(1 + ε) und wahre Dehnung ln(1 + ε) bis Index `stop` (nur bis zur gleichmässigen Dehnung gültig:
    ab der Einschnürung ist der Querschnitt nicht mehr gleichmässig)."""
    e = np.asarray(strain[:stop + 1], dtype=float)
    s = np.asarray(y[:stop + 1], dtype=float)
    ok = e > -0.999
    return np.where(ok, s * (1.0 + e), np.nan), np.where(ok, np.log1p(np.where(ok, e, 0.0)), np.nan)


def n_value(strain: np.ndarray, y: np.ndarray, e_mod: float, stop: int, lo_pct: float, hi_pct: float) -> dict | None:
    """Verfestigungsexponent n: Steigung von ln σ_wahr über ln ε_wahr,plastisch (ε_pl = ε_wahr − σ_wahr/E) im Bereich
    lo_pct ≤ ε_pl ≤ hi_pct (in %), nur bis `stop` (Höchstkraft). Gerade durch Kleinstquadrate; mindestens 5 Punkte."""
    if not (e_mod and e_mod > 0) or hi_pct <= lo_pct:
        return None
    s, e = true_curve(strain, y, stop)
    ep = e - s / e_mod
    m = np.isfinite(ep) & np.isfinite(s) & (s > 0) & (ep * 100.0 >= lo_pct) & (ep * 100.0 <= hi_pct) & (ep > 0)
    if int(m.sum()) < 5:
        return None
    x, v = np.log(ep[m]), np.log(s[m])
    if np.ptp(x) <= 0:
        return None
    n, c = np.polyfit(x, v, 1)
    res = v - (n * x + c)
    ss = float(np.sum((v - v.mean()) ** 2))
    return {"n": float(n), "K": float(math.exp(c)), "r2": 1.0 - float(np.sum(res ** 2)) / ss if ss > 0 else 1.0,
            "points": int(m.sum()), "lo_pct": float(lo_pct), "hi_pct": float(hi_pct)}


# ------------------------------------------------------------------------------------------- Serie
def grubbs(vals: list[float], alpha: float = 0.05) -> int | None:
    """Grubbs-Test auf einen Ausreisser (zweiseitig): Index des auffälligsten Werts, wenn G über dem kritischen Wert
    liegt, sonst None. Mindestens 3 Werte; bei Streuung 0 kein Ergebnis. Nur Markierung, nie ein Ausschluss."""
    n = len(vals)
    if n < 3:
        return None
    a = np.asarray(vals, dtype=float)
    sd = float(np.std(a, ddof=1))
    if sd <= 0:
        return None
    dev = np.abs(a - a.mean())
    i = int(np.argmax(dev))
    g = float(dev[i] / sd)
    from labcalc.stats import t_ppf
    t = t_ppf(1.0 - alpha / (2.0 * n), n - 2)
    gcrit = (n - 1) / math.sqrt(n) * math.sqrt(t * t / (n - 2 + t * t))
    return i if g > gcrit else None


def stats(vals: list[float], p: float = 0.95) -> dict:
    """n, Mittelwert, Standardabweichung s (n − 1), Variationskoeffizient in %, Min, Max, Vertrauensbereich des
    Mittelwerts (Student-t, zweiseitig p)."""
    a = np.asarray([v for v in vals if v is not None and math.isfinite(v)], dtype=float)
    n = len(a)
    out = {"n": n, "mean": None, "s": None, "cv": None, "min": None, "max": None, "ci": None, "p": p}
    if not n:
        return out
    out.update(mean=float(a.mean()), min=float(a.min()), max=float(a.max()))
    if n >= 2:
        s = float(np.std(a, ddof=1))
        out["s"] = s
        out["cv"] = s / abs(out["mean"]) * 100.0 if out["mean"] else None
        from labcalc.stats import t_crit
        out["ci"] = float(t_crit(p, n - 1) * s / math.sqrt(n))
    return out


# (Schlüssel, deutsches Label, englisches Label, Einheit, Stellen)
PROPS = [
    ("Rm", "Zugfestigkeit Rm", "Tensile strength Rm", "MPa", 0),
    ("Rp02", "Dehngrenze Rp", "Proof strength Rp", "MPa", 0),
    ("Rt05", "Rt (Gesamtdehnung)", "Rt (total strain)", "MPa", 0),
    ("ReH", "Obere Streckgrenze ReH", "Upper yield strength ReH", "MPa", 0),
    ("ReL", "Untere Streckgrenze ReL", "Lower yield strength ReL", "MPa", 0),
    ("sy", "Fliessbeginn (Schwelle)", "Yield onset (threshold)", "MPa", 0),
    ("E", "E-Modul", "Young's modulus", "GPa", 1),
    ("Fmax", "Höchstkraft Fmax", "Maximum force Fmax", "N", 0),
    ("Agt", "Gesamtdehnung bei Fmax Agt", "Total strain at Fmax Agt", "%", 2),
    ("Ag", "Gleichmassdehnung Ag", "Uniform elongation Ag", "%", 2),
    ("At", "Gesamtdehnung beim Bruch At", "Total strain at fracture At", "%", 2),
    ("A", "Bruchdehnung A", "Elongation after fracture A", "%", 2),
    ("Z", "Brucheinschnürung Z", "Reduction of area Z", "%", 1),
    ("n", "Verfestigungsexponent n", "Strain hardening exponent n", "", 3),
    ("r", "r-Wert (plastisches Dehnungsverhältnis)", "r value (plastic strain ratio)", "", 3),
]


def property_value(r, key: str):
    """Wert einer Kennzahl aus einer Auswertung (Result) oder None."""
    kv = r.kv
    if key == "Rm":
        return kv.get("Rm")
    if key == "Fmax":
        return kv["max"]["F"]
    if key == "E":
        return r.e_schein_gpa
    if key == "sy":
        return (kv.get("yield") or {}).get("y") if r.a0 else None
    if key == "Rp02":
        return (kv.get("Rp02") or {}).get("y")
    if key == "Rt05":
        return (kv.get("Rt05") or {}).get("y")
    if key in ("ReH", "ReL"):
        return (kv.get("ReH_ReL") or {}).get(key)
    if key == "Z":
        return kv.get("Z_pct")
    if key == "n":
        return (kv.get("n_value") or {}).get("n")
    if key == "r":
        return (kv.get("r_value") or {}).get("r")
    return kv.get({"Agt": "Agt_pct", "Ag": "Ag_pct", "At": "At_pct", "A": "A_pct"}.get(key, key))


def series_stats(results: list, exclude: set | None = None, alpha: float = 0.05, lang: str = "de") -> dict:
    """Kennwerte einer Serie: je Kennzahl die Einzelwerte, Statistik der nicht ausgeschlossenen Proben und die
    Ausreissermarkierung (Grubbs). `exclude`: Positionen (0-basiert) von Proben, die nicht eingehen. Ausgeschlossene
    Proben bleiben mit ihren Werten in `values`."""
    exclude = set(exclude or ())
    names = [r.name for r in results]
    rows = []
    for key, de, en, unit, nd in PROPS:
        vals = [property_value(r, key) for r in results]
        if sum(v is not None for v in vals) == 0:
            continue
        used = [(i, float(v)) for i, v in enumerate(vals) if v is not None and i not in exclude]
        st = stats([v for _, v in used])
        out_i = grubbs([v for _, v in used], alpha)
        rows.append({"key": key, "label": de if lang == "de" else en, "unit": unit, "digits": nd,
                     "values": [None if v is None else float(v) for v in vals], **st,
                     "outlier": used[out_i][0] if out_i is not None else None})
    return {"names": names, "excluded": sorted(exclude), "alpha": alpha, "rows": rows,
            "n_used": len([i for i in range(len(results)) if i not in exclude])}
