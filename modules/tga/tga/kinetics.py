"""Zersetzungskinetik aus mehreren Heizraten (Empfehlungen des ICTAC Kinetics Committee 2011/2014/2023).

Umsatz α einer gewählten Stufe aus der Masse: α(T) = (m(T₀) − m(T)) / (m(T₀) − m(T₁)), nur Heizabschnitt.

Isokonversionsverfahren (Eₐ in Abhängigkeit von α, mit Vertrauensbereich aus der Regression):
- Friedman (1964): ln(dα/dt)_α = ln[A f(α)] − Eₐ/(R T_α)
- Ozawa-Flynn-Wall (Ozawa 1965; Flynn & Wall 1966; ASTM E1641): ln β = konst + ln p(x), x = Eₐ/(R T_α).
  Erste Schätzung mit Doyles Konstante 1,052 (= 0,457·ln 10); danach wie in ASTM E1641 iterativ verfeinert:
  Eₐ = −R·k / b(x), b(x) = −d ln p/dx = e^(−x)/(x² p(x)) bei x = Eₐ/(R T_c), 1/T_c = Mittel der 1/T_α (Mitte der
  Regression; die Wahl von T in der Norm wurde nicht geprüft), bis sich Eₐ um < 0,01 % ändert.
  b(x) wird aus der exakten Ableitung von p(x) mit p nach Senum & Yang berechnet, nicht aus der Tabelle der Norm
  (die Tabellenwerte der Norm wurden nicht verglichen). Ohne Iteration (Option ofw="doyle") bleibt das
  unkorrigierte OFW-Ergebnis, das für x ≈ 30 um etwa +1 % zu hoch liegt.
- Kissinger-Akahira-Sunose (1971): ln(β/T_α²) = konst − Eₐ/(R T_α)
- Starink (2003): ln(β/T_α^1,92) = konst − 1,0008 Eₐ/(R T_α)
- Vyazovkin (1997), integrales nichtlineares Verfahren (Grundform): Minimum von Σᵢ Σⱼ≠ᵢ I(E,Tᵢ)βⱼ / (I(E,Tⱼ)βᵢ) mit dem
  Temperaturintegral I(E,T) = ∫₀ᵀ exp(−E/RT') dT' für lineares Heizen, genähert nach Senum & Yang (1977). Das
  Integral läuft von 0 bis T_α, nicht schrittweise über kleine Δα (das wäre das erweiterte Verfahren, Vyazovkin 2001).
Dazu Kissinger (1957) aus den DTG-Spitzen, Coats-Redfern (1964) je Reaktionsmodell für einen Lauf, Master-Plot
y(α)/y(0,5) gegen f(α)/f(0,5), Kompensationseffekt und Lebensdauer (ASTM E1877, Toop-Beziehung; gegen den Text der
Norm nicht geprüft).
"""
from __future__ import annotations

import math

import numpy as np

from .lang import pick as _pick
from .tdist import t95 as _t95

R = 8.314462618  # J/(mol K), CODATA 2022

# Reaktionsmodelle: f(α), g(α) (ICTAC 2011, Tabelle 1)
MODELS = {
    "F1": ("Reaktion 1. Ordnung", lambda a: 1 - a, lambda a: -np.log(1 - a)),
    "F2": ("Reaktion 2. Ordnung", lambda a: (1 - a) ** 2, lambda a: 1 / (1 - a) - 1),
    "F3": ("Reaktion 3. Ordnung", lambda a: (1 - a) ** 3, lambda a: ((1 - a) ** -2 - 1) / 2),
    "R2": ("Kontrahierende Fläche", lambda a: 2 * (1 - a) ** 0.5, lambda a: 1 - (1 - a) ** 0.5),
    "R3": ("Kontrahierendes Volumen", lambda a: 3 * (1 - a) ** (2 / 3), lambda a: 1 - (1 - a) ** (1 / 3)),
    "A2": ("Avrami-Erofeev n = 2", lambda a: 2 * (1 - a) * (-np.log(1 - a)) ** 0.5, lambda a: (-np.log(1 - a)) ** 0.5),
    "A3": ("Avrami-Erofeev n = 3", lambda a: 3 * (1 - a) * (-np.log(1 - a)) ** (2 / 3), lambda a: (-np.log(1 - a)) ** (1 / 3)),
    "A4": ("Avrami-Erofeev n = 4", lambda a: 4 * (1 - a) * (-np.log(1 - a)) ** 0.75, lambda a: (-np.log(1 - a)) ** 0.25),
    "D1": ("Eindimensionale Diffusion", lambda a: 1 / (2 * a), lambda a: a ** 2),
    "D2": ("Zweidimensionale Diffusion", lambda a: 1 / (-np.log(1 - a)), lambda a: (1 - a) * np.log(1 - a) + a),
    "D3": ("Dreidimensionale Diffusion (Jander)", lambda a: 3 * (1 - a) ** (2 / 3) / (2 * (1 - (1 - a) ** (1 / 3))),
           lambda a: (1 - (1 - a) ** (1 / 3)) ** 2),
    "D4": ("Ginstling-Brounshtein", lambda a: 3 / (2 * ((1 - a) ** (-1 / 3) - 1)), lambda a: 1 - 2 * a / 3 - (1 - a) ** (2 / 3)),
    "P2": ("Potenzgesetz n = 1/2", lambda a: 2 * a ** 0.5, lambda a: a ** 0.5),
    "P3": ("Potenzgesetz n = 1/3", lambda a: 3 * a ** (2 / 3), lambda a: a ** (1 / 3)),
}
MODELS_EN = {'F1': 'First-order reaction', 'F2': 'Second-order reaction', 'F3': 'Third-order reaction', 'R2': 'Contracting area', 'R3': 'Contracting volume', 'A2': 'Avrami-Erofeev n = 2', 'A3': 'Avrami-Erofeev n = 3', 'A4': 'Avrami-Erofeev n = 4', 'D1': 'One-dimensional diffusion', 'D2': 'Two-dimensional diffusion', 'D3': 'Three-dimensional diffusion (Jander)', 'D4': 'Ginstling-Brounshtein', 'P2': 'Power law n = 1/2', 'P3': 'Power law n = 1/3'}
ALPHAS = np.round(np.arange(0.05, 0.951, 0.05), 3)
DOYLE = 1.052          # Doyle-Näherung: d ln p/dx ≈ −1,052 (log₁₀: 0,4567), ASTM E1641 erste Iteration (b = 0,457)


class KinError(ValueError):
    pass


def conversion(run, T_lo: float, T_hi: float, lang: str = "de") -> dict:
    """α(T), α(t), dα/dt eines Laufs zwischen T_lo und T_hi (erster Heizabschnitt)."""
    from .process import savgol
    T = np.asarray(run.T, float)
    t = run.time()
    m = run.pct()
    keep = T >= np.maximum.accumulate(np.nan_to_num(T, nan=-1e9)) - 1e-9
    T, t, m = T[keep], t[keep], m[keep]
    sel = (T >= T_lo) & (T <= T_hi)
    if sel.sum() < 20:
        raise KinError(f"{run.name}: Bereich {T_lo:g}–{T_hi:g} °C enthält kaum Messpunkte")
    T, t, m = T[sel], t[sel], m[sel]
    m0, m1 = float(np.median(m[:3])), float(np.median(m[-3:]))
    if m0 - m1 < 0.5:
        raise KinError(f"{run.name}: im Bereich kaum Massenverlust ({m0 - m1:.2f} %)")
    a = np.clip((m0 - m) / (m0 - m1), 0, 1)
    a = np.maximum.accumulate(savgol(a, max(5, (len(a) // 60) | 1), 2))   # leicht glätten, monoton
    w = max(5, (len(a) // 40) | 1)
    dadi = savgol(a, w, 2, 1)
    dti = savgol(t, w, 1, 1)
    dadt = dadi / np.where(np.abs(dti) < 1e-12, np.nan, dti)
    # Heizrate aus den Daten im ausgewerteten Bereich (Median von dT/dt). Die Rate aus der Kopfzeile ist nur ein Hinweis:
    # in Methoden mit mehreren Rampen ist es oft die einer anderen Rampe. Weicht sie um mehr als 3 % ab, gilt die gemessene.
    dt_ = np.diff(t)
    ok = dt_ > 1e-12
    measured = float(np.median((np.diff(T)[ok] / dt_[ok]))) if ok.sum() >= 5 else None
    header = run.meta.get("rate")
    warn = []
    if measured is not None and measured > 0:
        if header and abs(measured - float(header)) <= 0.03 * float(header):
            beta = float(header)
        else:
            beta = measured
            if header:
                warn.append(_pick(lang, f"{run.name}: Heizrate im Kopf der Datei ({float(header):g} K/min) weicht von der im Bereich "
                                  f"gemessenen ({measured:.3g} K/min) ab; die gemessene wird verwendet.",
                                  f"{run.name}: the heating rate in the file header ({float(header):g} K/min) differs from the one "
                                  f"measured in the range ({measured:.3g} K/min); the measured one is used."))
    elif header:
        beta = float(header)
    else:
        raise KinError(f"{run.name}: Heizrate nicht bestimmbar")
    return {"T": T + 273.15, "t": t, "a": a, "dadt": dadt / 60.0, "beta": float(beta), "loss": m0 - m1,
            "name": run.name, "m0": run.m0, "warn": warn}


REPLICATE_TOL = 0.03       # Läufe, deren Heizraten sich um weniger als 3 % unterscheiden, gelten als Wiederholungen


def merge_replicates(convs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Wiederholungsläufe derselben Heizrate zu einer Kurve zusammenfassen (Mittel von T, t und dα/dt bei gleichem α).

    Gibt (Kurven je Heizrate, Angaben je Gruppe) zurück. Die Streuung der Temperatur bei gleichem α (Standardabweichung,
    gemittelt über α = 0,1–0,9) wird mitgegeben. Gruppen mit einem Lauf bleiben unverändert."""
    order = sorted(convs, key=lambda c: c["beta"])
    groups: list[list[dict]] = []
    for c in order:
        if groups and abs(c["beta"] - groups[-1][0]["beta"]) <= REPLICATE_TOL * groups[-1][0]["beta"]:
            groups[-1].append(c)
        else:
            groups.append([c])
    merged, info = [], []
    for g in groups:
        if len(g) == 1:
            merged.append(g[0])
            info.append({"beta": g[0]["beta"], "n": 1, "names": [g[0]["name"]], "T_sd": None})
            continue
        lo = max(float(np.min(c["a"])) for c in g)
        hi = min(float(np.max(c["a"])) for c in g)
        if hi - lo < 0.5:
            raise KinError("Wiederholungsläufe bei " + f"{g[0]['beta']:g} K/min decken den Umsatz nicht gemeinsam ab; Stufengrenzen prüfen.")
        grid = np.linspace(lo, hi, 400)
        Ts, ts, rs = [], [], []
        for c in g:
            a_u, k = np.unique(c["a"], return_index=True)
            Ts.append(np.interp(grid, a_u, c["T"][k]))
            ts.append(np.interp(grid, a_u, c["t"][k]))
            rs.append(np.interp(grid, a_u, c["dadt"][k]))
        Ts = np.array(Ts)
        sel = (grid >= 0.1) & (grid <= 0.9)
        sd = float(np.mean(np.std(Ts[:, sel], axis=0, ddof=1))) if sel.any() else None
        ms = [c["m0"] for c in g if c.get("m0")]
        merged.append({"T": Ts.mean(axis=0), "t": np.mean(ts, axis=0), "a": grid, "dadt": np.mean(rs, axis=0),
                       "beta": float(np.mean([c["beta"] for c in g])), "loss": float(np.mean([c["loss"] for c in g])),
                       "name": f"{len(g)} × {g[0]['beta']:g} K/min", "m0": float(np.mean(ms)) if len(ms) == len(g) else None,
                       "warn": [w for c in g for w in c.get("warn", [])], "n": len(g),
                       "loss_all": [c["loss"] for c in g]})
        info.append({"beta": merged[-1]["beta"], "n": len(g), "names": [c["name"] for c in g], "T_sd": sd})
    return merged, info


def at_alpha(c: dict, alphas=ALPHAS) -> dict:
    a = c["a"]
    idx = np.searchsorted(a, alphas)
    ok = (idx > 0) & (idx < len(a))
    T = np.full(len(alphas), np.nan)
    r = np.full(len(alphas), np.nan)
    for k in np.nonzero(ok)[0]:
        j = idx[k]
        f = (alphas[k] - a[j - 1]) / ((a[j] - a[j - 1]) or 1e-12)
        T[k] = c["T"][j - 1] + f * (c["T"][j] - c["T"][j - 1])
        r[k] = c["dadt"][j - 1] + f * (c["dadt"][j] - c["dadt"][j - 1])
    return {"T": T, "dadt": r}


def _reg(x, y):
    """Lineare Regression mit Standardfehler der Steigung."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 2:
        return None
    A = np.vstack([x, np.ones(n)]).T
    (k, d), *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - (k * x + d)
    sxx = float(np.sum((x - x.mean()) ** 2)) or 1e-30
    ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1e-30
    r2 = 1 - float(res @ res) / ss_tot
    se = math.sqrt(float(res @ res) / (n - 2) / sxx) if n > 2 else float("nan")
    return {"k": float(k), "d": float(d), "se": se, "r2": r2, "n": n, "ss_res": float(res @ res), "ss_tot": ss_tot}


def _sy_q(x):
    # Senum & Yang (1977), 4. Grad: Zähler x³ + 18x² + 86x + 96 (bis 0.12.0 stand hier fälschlich 88x; damit war p(x)
    # bei x = 30 um 0,13 % zu gross statt < 1e-8; geprüft gegen p(x) = E₂(x)/x in tests/test_known_answers.py).
    return (x ** 3 + 18 * x ** 2 + 86 * x + 96) / (x ** 4 + 20 * x ** 3 + 120 * x ** 2 + 240 * x + 120)


def senum_yang(x):
    """p(x) = ∫ₓ^∞ e^(−u)/u² du nach Senum & Yang (1977), 4. Ordnung."""
    x = np.asarray(x, float)
    return np.exp(-x) / x * _sy_q(x)


def ofw_b(x: float) -> float:
    """b(x) = −d ln p/dx = e^(−x)/(x² p(x)) (exakt, da dp/dx = −e^(−x)/x²), p nach Senum & Yang.

    Entspricht dem in ASTM E1641 tabellierten Faktor b (dort für log₁₀: b/ln 10); Doyles Konstante 1,052 ist der
    Wert für x ≈ 37."""
    return 1.0 / (x * float(_sy_q(x)))


def ofw_energy(T: np.ndarray, betas: np.ndarray, iterate: bool = True) -> dict | None:
    """Ozawa-Flynn-Wall: Regression ln β gegen 1/T_α; Eₐ mit Doyle-Faktor, dann (iterate) iterativ verfeinert
    wie in ASTM E1641 mit b(x) bei 1/T_c = Mittel der 1/T_α (Mitte der Regression)."""
    o = _reg(1 / np.asarray(T, float), np.log(np.asarray(betas, float)))
    if not o:
        return None
    b = DOYLE
    E = -o["k"] * R / b
    it = 0
    if iterate and E > 0:
        ok = np.isfinite(T)
        Tc = 1.0 / float(np.mean(1.0 / np.asarray(T, float)[ok]))
        for it in range(1, 51):
            b = ofw_b(E / (R * Tc))
            E_new = -o["k"] * R / b
            done = abs(E_new - E) <= 1e-4 * abs(E)
            E = E_new
            if done:
                break
    return {"E": E, "se": o["se"] * R / b, "r2": o["r2"], "d": o["d"], "b": b, "iterations": it, "k": o["k"], "n": o["n"],
            "ss_res": o["ss_res"], "ss_tot": o["ss_tot"]}


def _I(E, T):
    """Temperaturintegral ∫₀ᵀ exp(−E/RT') dT' ≈ (E/R)·p(x), x = E/RT."""
    x = E / (R * T)
    return E / R * senum_yang(x)


def _vyazovkin(Ts: np.ndarray, betas: np.ndarray, E0: float) -> float | None:
    ok = np.isfinite(Ts)
    if ok.sum() < 3:
        return None
    Ts, b = Ts[ok], betas[ok]

    def phi(E):
        I = _I(E, Ts)
        M = np.outer(I, b) / np.outer(b, I)
        return float(np.sum(M) - len(Ts))

    lo, hi = max(5e3, 0.3 * E0), min(1.5e6, 2.5 * E0)
    g = (math.sqrt(5) - 1) / 2
    a, c = lo, hi
    x1, x2 = c - g * (c - a), a + g * (c - a)
    f1, f2 = phi(x1), phi(x2)
    for _ in range(80):
        if f1 < f2:
            c, x2, f2 = x2, x1, f1
            x1 = c - g * (c - a)
            f1 = phi(x1)
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + g * (c - a)
            f2 = phi(x2)
        if c - a < 1.0:
            break
    return (a + c) / 2


def isoconversional(convs: list[dict], alphas=ALPHAS, ofw: str = "e1641", lang: str = "de") -> dict:
    """ofw: "e1641" (Vorgabe, iterativ verfeinert) oder "doyle" (konstanter Faktor 1,052, unkorrigiert)."""
    if len(convs) < 3:
        raise KinError("Für Isokonversionsverfahren mindestens drei Läufe mit verschiedenen Heizraten laden (ICTAC 2011).")
    betas = np.array([c["beta"] for c in convs])
    if len(set(np.round(betas, 2))) < len(betas):
        raise KinError("Zwei Läufe haben dieselbe Heizrate; für die Kinetik verschiedene Heizraten verwenden.")
    pts = [at_alpha(c, alphas) for c in convs]
    TT = np.array([p["T"] for p in pts])          # Läufe × α
    RR = np.array([p["dadt"] for p in pts])
    out = {m: [] for m in ("friedman", "ofw", "kas", "starink", "vyazovkin")}
    dof = len(convs) - 2
    t95 = _t95(dof)
    for k, al in enumerate(alphas):
        T = TT[:, k]
        x = 1 / T
        rows = {}
        f = _reg(x, np.log(RR[:, k]))
        fits = {}                                  # die Zahlen der Regression für die Gleichung mit eingesetzten Werten
        if f:
            rows["friedman"] = (-f["k"] * R, f["se"] * R, f["r2"], f["d"])
            fits["friedman"] = f
        o = ofw_energy(T, betas, iterate=(ofw != "doyle"))
        if o:
            rows["ofw"] = (o["E"], o["se"], o["r2"], o["d"], o["b"])
            fits["ofw"] = o
        ka = _reg(x, np.log(betas / T ** 2))
        if ka:
            rows["kas"] = (-ka["k"] * R, ka["se"] * R, ka["r2"], ka["d"])
            fits["kas"] = ka
        st = _reg(x, np.log(betas / T ** 1.92))
        if st:
            rows["starink"] = (-st["k"] * R / 1.0008, st["se"] * R / 1.0008, st["r2"], st["d"])
            fits["starink"] = st
        for mname, v in rows.items():
            out[mname].append({"alpha": float(al), "E": v[0] / 1000, "ci": t95 * v[1] / 1000 if math.isfinite(v[1]) else None,
                               "r2": v[2], "intercept": v[3], "T": [float(x_) for x_ in T], "slope": fits[mname]["k"],
                               "n": fits[mname]["n"], "ss_res": fits[mname]["ss_res"], "ss_tot": fits[mname]["ss_tot"],
                               "se": v[1] / 1000 if math.isfinite(v[1]) else None})
            if mname == "ofw":
                out[mname][-1]["b"] = v[4]
        E0 = rows.get("kas", (150e3,))[0]
        Ev = _vyazovkin(T, betas, max(10e3, E0))
        if Ev:
            out["vyazovkin"].append({"alpha": float(al), "E": Ev / 1000, "ci": None, "r2": None, "T": [float(x_) for x_ in T]})
    summary = {}
    for mname, rows in out.items():
        Es = np.array([r["E"] for r in rows if 0.1 <= r["alpha"] <= 0.9 and math.isfinite(r["E"])])
        if len(Es):
            summary[mname] = {"mean": float(Es.mean()), "sd": float(Es.std(ddof=1)) if len(Es) > 1 else 0.0,
                              "min": float(Es.min()), "max": float(Es.max())}
    return {"alphas": [float(a) for a in alphas], "methods": out, "summary": summary, "betas": betas.tolist(),
            "warnings": checks(convs, summary, lang), "ofw": "doyle" if ofw == "doyle" else "e1641", "t95": t95, "dof": dof}


def checks(convs: list[dict], summary: dict, lang: str = "de") -> list[str]:
    w = []
    b = sorted(c["beta"] for c in convs)
    if len(b) < 3:
        w.append(_pick(lang, "Weniger als drei Heizraten (ICTAC 2011 empfiehlt drei bis fünf).", "Fewer than three heating rates (ICTAC 2011 recommends three to five)."))
    if b and b[-1] / max(b[0], 1e-9) < 3:
        w.append(_pick(lang, f"Heizraten liegen eng beieinander ({b[0]:g}–{b[-1]:g} K/min); ein breiterer Bereich macht Eₐ belastbarer (ICTAC 2014).",
                       f"The heating rates are close together ({b[0]:g}–{b[-1]:g} K/min); a wider range makes Eₐ more reliable (ICTAC 2014)."))
    ms = [c.get("m0") for c in convs if c.get("m0")]
    if len(ms) >= 2 and max(ms) / min(ms) > 2:
        w.append(_pick(lang, "Probenmassen unterscheiden sich um mehr als den Faktor 2; ICTAC 2014 empfiehlt gleiche, kleine Massen.", "Sample masses differ by more than a factor of 2; ICTAC 2014 recommends equal, small masses."))
    losses = [c["loss"] for c in convs]
    if max(losses) - min(losses) > 0.1 * max(losses):
        w.append(_pick(lang, "Der Massenverlust der Stufe unterscheidet sich zwischen den Läufen um mehr als 10 %; Stufengrenzen prüfen.", "The mass loss of the step differs by more than 10 % between the runs; check the step limits."))
    s = summary.get("friedman") or summary.get("kas")
    if s and s["mean"] > 0 and (s["max"] - s["min"]) > 0.2 * s["mean"]:
        w.append(_pick(lang, "Eₐ ändert sich mit dem Umsatz um mehr als 20 % des Mittels: wahrscheinlich mehrstufiger Vorgang; ein einzelnes Eₐ "
                       "(Kissinger, Coats-Redfern) ist dann nicht aussagekräftig (ICTAC 2011, 2020).",
                       "Eₐ changes with conversion by more than 20 % of the mean: probably a multi-step process; a single Eₐ "
                       "(Kissinger, Coats-Redfern) is then not meaningful (ICTAC 2011, 2020)."))
    return w


def kissinger(convs: list[dict]) -> dict:
    """Kissinger aus der Temperatur der grössten Umsatzrate; A für eine Reaktion 1. Ordnung."""
    if len(convs) < 3:
        raise KinError("Kissinger braucht mindestens drei Heizraten.")
    b = np.array([c["beta"] for c in convs])
    Tp = np.array([c["T"][int(np.nanargmax(c["dadt"]))] for c in convs])
    r = _reg(1 / Tp, np.log(b / Tp ** 2))
    E = -r["k"] * R
    A = E / R * math.exp(r["d"])            # ln(β/Tp²) = ln(A R/E) − E/(R Tp), β in K/min -> A in 1/min
    return {"E": E / 1000, "ci": _t95(len(b) - 2) * r["se"] * R / 1000 if math.isfinite(r["se"]) else None,
            "A": A / 60.0, "lnA": math.log(A / 60.0), "r2": r["r2"], "Tp": (Tp - 273.15).tolist(), "betas": b.tolist(),
            "slope": r["k"], "d": r["d"], "se": r["se"], "t95": _t95(len(b) - 2), "n": r["n"], "ss_res": r["ss_res"], "ss_tot": r["ss_tot"]}


def coats_redfern(c: dict, a_lo: float = 0.1, a_hi: float = 0.9) -> list[dict]:
    a = c["a"]
    sel = (a >= a_lo) & (a <= a_hi)
    T = c["T"][sel]
    al = a[sel]
    out = []
    for key, (label, _f, g) in MODELS.items():
        with np.errstate(all="ignore"):
            y = np.log(g(al) / T ** 2)
        r = _reg(1 / T, y)
        if not r or not math.isfinite(r["k"]):
            continue
        E = -r["k"] * R
        if E <= 0:
            continue
        A = c["beta"] * E / R * math.exp(r["d"])          # 1/min
        out.append({"model": key, "label": label, "E": E / 1000, "lnA": math.log(A / 60.0), "r2": r["r2"], "slope": r["k"], "d": r["d"],
                    "n": r["n"], "ss_res": r["ss_res"], "ss_tot": r["ss_tot"]})
    out.sort(key=lambda x: -x["r2"])
    return out


def master_plot(convs: list[dict], E_kJ: float, alphas=np.round(np.arange(0.1, 0.91, 0.05), 3)) -> dict:
    """y(α) = (dα/dt)·exp(E/RT), normiert bei α = 0,5, gegen f(α)/f(0,5) der Modelle (ICTAC 2011)."""
    E = E_kJ * 1000
    exp_curves = []
    for c in convs:
        p = at_alpha(c, alphas)
        y = p["dadt"] * np.exp(E / (R * p["T"]))
        i5 = int(np.argmin(np.abs(alphas - 0.5)))
        exp_curves.append((y / y[i5]).tolist())
    mean = np.nanmean(np.array(exp_curves, float), axis=0)
    ranks = []
    theo = {}
    for key, (label, f, _g) in MODELS.items():
        with np.errstate(all="ignore"):
            th = f(alphas) / f(np.array([0.5]))[0]
        theo[key] = th.tolist()
        rms = float(np.sqrt(np.nanmean((th - mean) ** 2)))
        ranks.append({"model": key, "label": label, "rms": rms})
    ranks.sort(key=lambda r: r["rms"])
    return {"alphas": alphas.tolist(), "experimental": exp_curves, "mean": mean.tolist(), "models": theo, "ranking": ranks}


def preexp(iso: dict, convs: list[dict], model: str = "F1", method: str = "friedman") -> list[dict]:
    """A(α) aus dem Achsenabschnitt der Friedman-Geraden: ln[A f(α)] = Achsenabschnitt."""
    f = MODELS[model][1]
    out = []
    for r in iso["methods"].get(method, []):
        if r.get("intercept") is None:
            continue
        with np.errstate(all="ignore"):
            fa = float(f(np.array([r["alpha"]]))[0])
        if fa > 0 and math.isfinite(fa):
            out.append({"alpha": r["alpha"], "lnA": r["intercept"] - math.log(fa), "intercept": r["intercept"], "ln_f": math.log(fa)})
    return out


def compensation(cr: list[dict]) -> dict | None:
    """Kompensationseffekt ln A = a·E + b über die Coats-Redfern-Modelle (ICTAC 2011)."""
    pts = [(r["E"], r["lnA"]) for r in cr if math.isfinite(r["lnA"])]
    if len(pts) < 3:
        return None
    r = _reg([p[0] for p in pts], [p[1] for p in pts])
    return {"a": r["k"], "b": r["d"], "r2": r["r2"], "n": r["n"], "ss_res": r["ss_res"], "ss_tot": r["ss_tot"]}


def lifetime(E_kJ: float, lnA: float, alpha_f: float = 0.05, model: str = "F1", T_use=None, t_target_h: float | None = None) -> dict:
    """Modellabhängige Arrhenius-Extrapolation: t_f = g(α_f)/k(T), k = A·exp(−E/RT) mit A aus den Friedman-
    Achsenabschnitten und dem gewählten Modell (Option lifetime="model"); Temperaturindex für eine Ziel-Lebensdauer."""
    g = MODELS[model][2]
    ga = float(g(np.array([alpha_f]))[0])
    E = E_kJ * 1000
    A = math.exp(lnA)                    # 1/s
    rows = []
    for Tc in T_use or [50, 100, 150, 200]:
        k = A * math.exp(-E / (R * (Tc + 273.15)))
        rows.append({"T": float(Tc), "t_h": ga / k / 3600.0})
    out = {"alpha_f": alpha_f, "model": model, "rows": rows, "method": "model", "g_f": ga}
    if t_target_h:
        k = ga / (t_target_h * 3600.0)
        out["T_index"] = E / (R * (math.log(A) - math.log(k))) - 273.15
        out["t_target_h"] = t_target_h
    return out


def lifetime_toop(convs: list[dict], alpha_f: float = 0.05, T_use=None, t_target_h: float | None = None) -> dict | None:
    """Lebensdauer ohne Reaktionsmodell aus Eₐ und der Temperatur T_c, bei der der Versagensumsatz α_f im
    dynamischen Lauf (Heizrate β) erreicht wird (Toop-Beziehung, Grundlage von ASTM E1877):

        t_f(T) = (Eₐ/(R β)) · p(Eₐ/(R T_c)) · exp(Eₐ/(R T))

    (aus g(α_f) = (A Eₐ/(R β)) p(x_c) und t_f = g(α_f)/(A e^(−Eₐ/RT)); gilt für jedes Modell). Eₐ = OFW-Wert bei α_f,
    iterativ verfeinert (ASTM E1641). ln[(Eₐ/Rβ)·p(x_c)] wird für jeden Lauf berechnet und gemittelt (für
    widerspruchsfreie Daten sind alle gleich). Gegen den Text von ASTM E1877 nicht geprüft."""
    af = np.array([float(alpha_f)])
    T = np.array([at_alpha(c, af)["T"][0] for c in convs])
    b = np.array([c["beta"] for c in convs])
    ok = np.isfinite(T)
    if ok.sum() < 3:
        return None
    o = ofw_energy(T[ok], b[ok], iterate=True)
    if not o or o["E"] <= 0:
        return None
    E = o["E"]
    lnC = np.log(E / (R * b[ok]) * senum_yang(E / (R * T[ok])))      # ln(min), β in K/min
    lc = float(np.mean(lnC))
    rows = []
    for Tu in T_use or [50, 100, 150, 200]:
        rows.append({"T": float(Tu), "t_h": math.exp(lc + E / (R * (Tu + 273.15))) / 60.0})
    out = {"alpha_f": float(alpha_f), "method": "toop", "rows": rows, "E": E / 1000, "lnC_min": lc,
           "lnC_spread": float(np.ptp(lnC)), "Tc": [float(x) - 273.15 for x in T[ok]], "betas": b[ok].tolist(),
           "model": None, "checked_against_standard": False, "b": o["b"], "slope": o["k"]}
    if t_target_h:
        out["T_index"] = E / (R * (math.log(t_target_h * 60.0) - lc)) - 273.15
        out["t_target_h"] = t_target_h
    return out


def run_all(runs, T_lo: float, T_hi: float, opts: dict | None = None, lang: str = "de") -> dict:
    o = opts or {}
    all_convs = [conversion(r, T_lo, T_hi, lang) for r in runs]
    all_convs.sort(key=lambda c: c["beta"])
    res = {"range": [T_lo, T_hi], "runs": [{"name": c["name"], "beta": c["beta"], "loss": c["loss"]} for c in all_convs],
           "curves": [{"name": c["name"], "beta": c["beta"], "T": (c["T"] - 273.15)[::max(1, len(c["T"]) // 400)].tolist(),
                       "a": c["a"][::max(1, len(c["a"]) // 400)].tolist()} for c in all_convs]}
    convs, rep = merge_replicates(all_convs)           # Wiederholungen derselben Heizrate zu einer Kurve
    if any(g["n"] > 1 for g in rep):
        res["replicates"] = rep
    iso = isoconversional(convs, ofw=o.get("ofw") or "e1641", lang=lang)
    iso["warnings"] = [w for c in all_convs for w in c.get("warn", [])] + iso["warnings"]
    res["iso"] = iso
    try:
        res["kissinger"] = kissinger(convs)
    except (KinError, ValueError, ZeroDivisionError) as e:
        res["kissinger"] = {"error": str(e)}
    mid = convs[len(convs) // 2]
    res["coats_redfern"] = {"run": mid["name"], "beta": mid["beta"], "models": coats_redfern(mid)}
    res["compensation"] = compensation(res["coats_redfern"]["models"])
    Eref = iso["summary"].get("friedman", iso["summary"].get("kas", {})).get("mean")
    if Eref:
        res["master"] = master_plot(convs, Eref)
        best = res["master"]["ranking"][0]["model"]
        res["model"] = o.get("model") or best
        A = preexp(iso, convs, res["model"])
        res["lnA"] = A
        lnA_mid = float(np.median([x["lnA"] for x in A])) if A else None
        if o.get("lifetime") == "model":
            if lnA_mid is not None:
                res["lifetime"] = lifetime(Eref, lnA_mid, float(o.get("alpha_f", 0.05)), res["model"],
                                           o.get("T_use"), o.get("t_target_h"))
                res["lifetime"]["E"] = Eref
                res["lifetime"]["lnA"] = lnA_mid
    if o.get("lifetime", "toop") == "toop":
        lt = lifetime_toop(convs, float(o.get("alpha_f", 0.05)), o.get("T_use"), o.get("t_target_h"))
        if lt:
            res["lifetime"] = lt
    return res
