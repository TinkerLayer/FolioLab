"""Several titration runs in one evaluation.

- replicates(): further measured runs of the same unknown sample. Each run is evaluated like the first one
  (labcalc.titration_unknown.analyse, without the substance comparison) and the key values are summarised as
  mean, standard deviation s (n − 1), relative s and the 95 % confidence interval of the mean, t·s/√n.
- compare_curves(): further calculated curves (other analytes, concentrations or titrants) beside the main one.
- versus_calculated(): measured runs against the calculated curve of a known solution: the pH deviation at the measured
  volumes and the shift of each measured turning point against the calculated equivalence point.

Pure Python; the numbers come from labcalc.acidbase, labcalc.titration_unknown and labcalc.stats."""
from __future__ import annotations

import math

from . import acidbase as AB
from . import titration_unknown as TU
from .stats import t_crit

MAX_RUNS = 12          # runs in one plot, the first one included
MAX_CURVES = 6         # calculated comparison curves beside the main curve
MATCH = 0.25           # a turning point belongs to a reference one when it lies within ±25 % of its volume
JUMP = 0.04            # points within ±4 % of an equivalence volume are left out of the pH deviation (the steep part)
REFS = ["harris"]      # mean, s and t·s/√n: Harris, Quantitative Chemical Analysis, statistics chapter


def _t(lang: str, de: str, en: str) -> str:
    return en if lang == "en" else de


def _c(x: float, lang: str, nd: int = 2) -> str:
    s = f"{x:.{nd}f}"
    return s if lang == "en" else s.replace(".", ",")


def summary(values) -> dict | None:
    """Mean, s (n − 1), relative s in %, half width of the 95 % confidence interval t(0.95, n − 1)·s/√n, min and max of the
    finite values. None without any value; s, rsd and ci are None below two values."""
    xs = []
    for v in values or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f):
            xs.append(f)
    n = len(xs)
    if not n:
        return None
    mean = sum(xs) / n
    out = {"n": n, "mean": mean, "s": None, "rsd": None, "ci": None, "t": None, "min": min(xs), "max": max(xs)}
    if n >= 2:
        s = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1))
        t = t_crit(0.95, n - 1)
        out.update(s=s, t=t, ci=t * s / math.sqrt(n), rsd=(100 * s / abs(mean)) if mean else None)
    return out


def _match(ref: list[float], found: list[float]) -> list[float | None]:
    """For each reference volume the nearest found volume within ±MATCH of it, each found volume used once."""
    out, used = [], set()
    for V in ref:
        best = None
        for j, W in enumerate(found):
            if j in used or abs(W - V) > MATCH * V:
                continue
            if best is None or abs(W - V) < abs(found[best] - V):
                best = j
        if best is None:
            out.append(None)
        else:
            used.add(best)
            out.append(found[best])
    return out


def _run_row(name: str, res: dict, main: bool) -> dict:
    u = res["unknown"]
    return {"name": name, "main": main, "V_turn": list(u["V_turn"]), "n_eq": u["n_eq"],
            "c_eq": u["c_eq"], "pKa_fit": list(u["pKa_fit"]), "fit_rms": u["fit_rms"], "turn_auto": u["turn_auto"],
            "series": u.get("series"), "series_n": u.get("series_n", 0), "error": None, "matched": True}


def replicates(main: dict, runs: list, *, known, c, V0, role: str = "titrant", T_C: float = 25.0, lang: str = "de") -> dict:
    """main: the result of titration_unknown.analyse for the first run; runs: [{"name", "points"}] for the further runs.
    Every run is evaluated with the same known solution, concentration, V₀ and role; its turning points are taken from its
    own curve and matched to those of the first run. Returns the rows per run and the statistics per turning point."""
    u0 = main["unknown"]
    rows = [_run_row(u0.get("series_name") or _t(lang, "Lauf 1", "Run 1"), main, True)]
    notes = []
    ref = list(u0["V_turn"])
    for k, run in enumerate((runs or [])[:MAX_RUNS - 1], 2):
        run = run or {}
        name = str(run.get("name") or "").strip()[:120] or _t(lang, f"Lauf {k}", f"Run {k}")
        try:
            res = TU.analyse(known, c, V0, None, role=role, T_C=T_C, lang=lang, points=run.get("points"),
                             series_name=name, candidates=False)
            got = list(res["unknown"]["V_turn"])
            pick = _match(ref, got)
            if pick != got and all(v is not None for v in pick):
                # the run shows extra or fewer steps: evaluate it at the turning points that belong to those of run 1
                res = TU.analyse(known, c, V0, ";".join(f"{v:.6g}" for v in pick), role=role, T_C=T_C, lang=lang,
                                 points=run.get("points"), series_name=name, candidates=False)
            row = _run_row(name, res, False)
            if any(v is None for v in pick):
                row["matched"] = False
                row["V_turn"] = pick
                notes.append(_t(lang, f"{name}: nicht jeder Wendepunkt von {rows[0]['name']} findet sich in diesem Lauf; "
                                      "Stoffmenge, Konzentration und pKa dieses Laufs gehen nicht in die Statistik ein.",
                                f"{name}: not every turning point of {rows[0]['name']} is found in this run; its amount, "
                                "concentration and pKa are left out of the statistics."))
            rows.append(row)
        except AB.AcidBaseError as e:
            rows.append({"name": name, "main": False, "error": str(e), "V_turn": [None] * len(ref),
                         "n_eq": None, "c_eq": None, "pKa_fit": [], "fit_rms": None, "turn_auto": True, "series": None,
                         "series_n": 0, "matched": False})
            notes.append(f"{name}: {e}")
    if len(runs or []) > MAX_RUNS - 1:
        notes.append(_t(lang, f"Nur die ersten {MAX_RUNS} Läufe werden ausgewertet.", f"Only the first {MAX_RUNS} runs are evaluated."))
    ok = [r for r in rows if not r["error"]]
    whole = [r for r in ok if r["matched"]]
    steps = len(ref)
    stats = {
        # no statistics of the pH at the turning points: read off the steep part, it says nothing about the run
        "V": [summary(r["V_turn"][i] for r in ok) for i in range(steps)],
        "n_eq": summary(r["n_eq"] for r in whole),
        "c_eq": summary(r["c_eq"] for r in whole),
        "pKa": [summary(r["pKa_fit"][i] for r in whole if i < len(r["pKa_fit"])) for i in range(len(u0["pKa_fit"]))],
    }
    if len(ok) < 2:
        notes.append(_t(lang, "Für Standardabweichung und Vertrauensbereich braucht es mindestens zwei auswertbare Läufe.",
                        "Standard deviation and confidence interval need at least two usable runs."))
    return {"runs": rows, "stats": stats, "steps": steps, "n_ok": len(ok), "notes": notes, "refs": REFS}


def compare_curves(curves: list, *, V0_default: float = 25.0, c_default: float = 0.1, Vmax: float = 50.0, T_C: float = 25.0,
                   lang: str = "de") -> list[dict]:
    """curves: [{"analyte", "titrant", "c", "V0", "label"}]. Each one is calculated with labcalc.acidbase.titration over the
    same volume range; an entry that cannot be calculated carries its error instead of points."""
    out = []
    for k, cv in enumerate((curves or [])[:MAX_CURVES], 2):
        cv = cv or {}
        analyte, titrant = str(cv.get("analyte") or "").strip(), str(cv.get("titrant") or "").strip()
        label = str(cv.get("label") or "").strip()[:80] or (f"{analyte} / {titrant}" if analyte and titrant else _t(lang, f"Kurve {k}", f"Curve {k}"))
        row = {"label": label, "analyte": analyte, "titrant": titrant, "points": None, "equivalence": [], "error": None}
        try:
            if not analyte or not titrant:
                raise AB.AcidBaseError(_t(lang, "Analyt und Titrant angeben", "Give analyte and titrant"))
            V0 = float(cv.get("V0") or V0_default)
            c = float(cv.get("c") or c_default)
            if not (V0 > 0 and c > 0):
                raise AB.AcidBaseError(_t(lang, "V₀ und c müssen grösser als null sein", "V₀ and c must be greater than zero"))
            r = AB.titration(analyte, V0, titrant, c, float(Vmax), T_C=T_C)
            row.update(V0=V0, c_t=c, points=r["points"], equivalence=[{"V": e["V"], "pH": e["pH"]} for e in r["equivalence"]],
                       notes=r.get("notes") or [])
        except (AB.AcidBaseError, ValueError, TypeError, ZeroDivisionError) as e:
            row["error"] = str(e)
        out.append(row)
    return out


def versus_calculated(calc: dict, runs: list, *, lang: str = "de") -> dict:
    """calc: the result of labcalc.acidbase.titration; runs: [{"name", "points"}] measured on the same system.
    Per run: pH deviation (measured − calculated) at the measured volumes inside the calculated range, its mean (bias),
    root mean square and largest absolute value, and the measured turning points against the calculated equivalence
    points. The steep parts are left out of the pH statistics, where a tiny volume error is a large pH error: ±4 % around
    each calculated equivalence volume and around each turning point of the measurement ("steep")."""
    curve = [(float(V), float(p)) for V, p in calc["points"]]
    Vmax = curve[-1][0]
    eqV = [e["V"] for e in calc.get("equivalence") or []]
    rising = curve[-1][1] >= curve[0][1]
    rows, notes = [], []
    for k, run in enumerate((runs or [])[:MAX_RUNS], 1):
        run = run or {}
        name = str(run.get("name") or "").strip()[:120] or _t(lang, f"Messung {k}", f"Measurement {k}")
        row = {"name": name, "error": None, "series": None, "dev": [], "n": 0, "bias": None, "rms": None, "max": None,
               "rms_all": None, "turns": [], "outside": 0}
        try:
            series = TU.clean_series(run.get("points"), lang)
        except AB.AcidBaseError as e:
            row["error"] = str(e)
            rows.append(row)
            notes.append(f"{name}: {e}")
            continue
        row["series"] = [[round(a, 4), round(b, 4)] for a, b in TU._thin(series, 400)]
        found = [x["V"] for x in TU.turning_points(series, rising)]
        matched = _match(eqV, found)
        # steep both where the calculation jumps and where this measurement jumps (a shifted run jumps elsewhere)
        steep = eqV + [W for W in matched if W is not None]
        row["steep"] = steep
        dev, steady = [], []
        for V, p in series:
            if V > Vmax + 1e-9:
                row["outside"] += 1
                continue
            d = p - TU._interp(curve, V)
            dev.append([round(V, 4), round(d, 4)])
            if all(abs(V - e) > JUMP * e for e in steep):
                steady.append(d)
        row["dev"] = dev
        if dev:
            row["rms_all"] = math.sqrt(sum(d * d for _V, d in dev) / len(dev))
        if steady:
            row.update(n=len(steady), bias=sum(steady) / len(steady), rms=math.sqrt(sum(d * d for d in steady) / len(steady)),
                       max=max(steady, key=abs))
        for i, (E, W) in enumerate(zip(eqV, matched), 1):
            row["turns"].append({"k": i, "V_calc": E, "V_meas": W, "dV": None if W is None else W - E,
                                 "dV_pct": None if W is None or not E else 100 * (W - E) / E})
        if row["outside"]:
            notes.append(_t(lang, f"{name}: {row['outside']} Punkte liegen hinter V_max = {_c(Vmax, lang, 1)} mL der Rechnung und bleiben unverglichen.",
                            f"{name}: {row['outside']} points lie beyond V_max = {_c(Vmax, lang, 1)} mL of the calculation and are not compared."))
        if eqV and any(t["V_meas"] is None for t in row["turns"]):
            notes.append(_t(lang, f"{name}: nicht zu jedem berechneten Äquivalenzpunkt gibt es einen Wendepunkt in der Messung.",
                            f"{name}: not every calculated equivalence point has a turning point in the measurement."))
        rows.append(row)
    ok = [r for r in rows if not r["error"]]
    stats = {"V": [summary(r["turns"][i]["V_meas"] for r in ok if i < len(r["turns"])) for i in range(len(eqV))],
             "rms": summary(r["rms"] for r in ok)}
    return {"runs": rows, "stats": stats, "eqV": eqV, "notes": notes, "refs": REFS}
