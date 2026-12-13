"""Titration of a known substance of unknown concentration: from a measured curve, or from indicator end points.

Method. The pH model is the one of the forward calculation (labcalc.acidbase, after Harris 2016): a charge balance in
concentrations. It is linear in the concentrations, so for every pH the volume of titrant that gives this pH follows in
closed form,

    V(pH) = V₀ · (c·g_s(pH) − D) / (D − c_t·g_t(pH)),    D = [H⁺] − [OH⁻],

where g is the amount of H⁺ one formula unit of the sample (s) or titrant (t) has given off at that pH (negative for a
base). V is linear in the unknown concentration c:

* measured curve: c is the weighted least-squares fit of V(pH) to all measured points. The weights carry a reading error
  of the volume and one of the pH (on the steep part a small pH error is a tiny volume error, on the flat parts a large one),
  so the whole curve counts, the jump included, without the jump dominating. Turning points are assigned to the
  equivalence step whose calculated pH is nearest and give c on their own as a check.
* indicator end points (titration stopped at the colour change): each end volume gives c directly at the end pH of the
  indicator, which corrects the indicator error (e.g. phenolphthalein stops at pH ≈ 8.2, before the second equivalence
  point of phosphoric acid at pH ≈ 9.7).
"""
from __future__ import annotations

import math
import re

from . import acidbase as AB
from . import titration_unknown as TU
from .stats import outlier_note, outliers, scatter_note, t_crit

SIG_V, SIG_PH = 0.03, 0.03                           # reading error of a volume (mL) and of a pH value
RMS_FIT = 0.15                                       # mean pH deviation above which the curve fit is not used for c


def _t(lang: str, de: str, en: str) -> str:
    return en if lang == "en" else de


def t95(df: int) -> float:
    """Two-sided 95 % Student t quantile (labcalc.stats, for every number of degrees of freedom)."""
    return t_crit(0.95, df)


def stats(xs: list[float]) -> dict:
    """Mean, s, relative s, 95 % confidence interval and the outlier tests (marked only, nothing is removed)."""
    n = len(xs)
    mean = sum(xs) / n if n else None
    s = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1)) if n > 1 else None
    return {"n": n, "mean": mean, "s": s, "min": min(xs, default=None), "max": max(xs, default=None), "s_r": (s / mean if s is not None and mean else None),
            "ci95": (t95(n - 1) * s / math.sqrt(n) if s is not None else None), "outliers": outliers(xs)}


def _mark(checks: list, st: dict, names: list, lang: str) -> None:
    for said in (outlier_note(st.get("outliers"), names, lang), scatter_note(st, lang=lang)):
        if said:
            checks.append({"level": "warn", "text": said})


def _ends_names(Vs, lang) -> list[str]:
    return [_t(lang, f"Endvolumen {k} ({TU._c(V, lang, 2)} mL)", f"End volume {k} ({TU._c(V, lang, 2)} mL)") for k, V in enumerate(Vs, 1)]


def _g(u: dict, pH: float, kw: float) -> float:
    """H⁺ given off per formula unit at this pH (from the charge balance of labcalc.acidbase)."""
    D = 10 ** -pH - 10 ** (pH - kw)
    return D - AB._balance([u], pH, kw)


def _acid_unit(pka: list[float], base: bool = False) -> dict:
    """An acid HₙA with the given pKa values (lowest first), at 1 mol/L. base: the neutral base B instead (pKa of BH⁺,
    BH₂²⁺, …), for a base titrated with an acid."""
    n = len(pka)
    steps = {n - i: float(p) for i, p in enumerate(sorted(pka))}
    h, ch, lab = (0, 0, "B") if base else (n, -n, "HnA")
    return {"text": lab, "c": 1.0, "name": "", "key": None, "strong_acid": 0.0, "strong_base": 0.0, "ions": [], "notes": [],
            "systems": [{"c": 1.0, "h": h, "steps": steps, "key": None, "label": lab, "charge_h": ch, "how": "", "src": {}}]}


class Model:
    """Sample (known substance, concentration c) in the flask, titrant c_t in the burette."""

    def __init__(self, u_s: dict, u_t: dict, c_t: float, V0: float, kw: float):
        self.u_s, self.u_t, self.c_t, self.V0, self.kw = u_s, u_t, c_t, V0, kw

    def coeff(self, pH: float):
        """V(pH) = A·c + B, or None where no amount of titrant reaches this pH."""
        D = 10 ** -pH - 10 ** (pH - self.kw)
        den = D - self.c_t * _g(self.u_t, pH, self.kw)
        if abs(den) < 1e-12:
            return None
        return self.V0 * _g(self.u_s, pH, self.kw) / den, -self.V0 * D / den

    def V(self, pH: float, c: float) -> float | None:
        ab = self.coeff(pH)
        return None if ab is None else ab[0] * c + ab[1]

    def pH_at(self, c: float):
        return TU._pair(self.u_s, c, self.u_t, self.c_t, self.V0, self.kw)

    def c_at(self, V: float, pH: float) -> float | None:
        """Concentration for which the curve passes through (V, pH)."""
        ab = self.coeff(pH)
        if ab is None or abs(ab[0]) < 1e-15:
            return None
        return (V - ab[1]) / ab[0]


def _setup(sample: str, titrant: str, c_t, V0, pka, T_C, lang: str):
    c_t = TU._number(c_t, _t(lang, "Konzentration der Massslösung", "Titrant concentration"), lang, 0, 50, need=True)
    V_0 = TU._number(V0, "V₀", lang, 0, 1e6, need=True)
    kw = AB.pkw(25.0 if T_C is None else float(T_C))
    pk = TU._list(pka, "pKa", lang, -3, 17) if pka not in (None, "", []) else []
    if pk:
        try:                                                # typed pKa with an acid in the burette: the sample is a base
            t_acid = TU._is_base(AB.component(str(titrant or "").strip() or "NaOH", 1.0), kw) is False
        except AB.AcidBaseError:
            t_acid = False
        if re.match(r"H[0-9A-Z]", str(sample or "").strip()):   # written as an acid (H3PO4, HCl, H2SO4): stays an acid
            t_acid = False
        u_s = _acid_unit(pk, base=t_acid)
        label = str(sample or "").strip() or (_t(lang, "Base", "Base") if t_acid else _t(lang, "Säure", "Acid"))
    else:
        sample = str(sample or "").strip()
        if not sample:
            raise AB.AcidBaseError(_t(lang, "Probe (bekannter Stoff) fehlt", "Sample (known substance) is missing"))
        try:
            u_s = AB.component(sample, 1.0)
        except AB.AcidBaseError as e:
            raise AB.AcidBaseError(_t(lang, f"Probe: {e}", f"Sample: {e}"))
        label = sample
    if not u_s["systems"] and not u_s["strong_acid"] and not u_s["strong_base"]:
        raise AB.AcidBaseError(_t(lang, f"Für „{label}“ sind keine pKa-Werte bekannt – trage sie ein (z. B. 2,15; 7,20; 12,35).",
                                  f"No pKa values are known for “{label}” – enter them (e.g. 2.15; 7.20; 12.35)."))
    titrant = str(titrant or "").strip() or "NaOH"
    try:
        u_t = AB.component(titrant, 1.0)
    except AB.AcidBaseError as e:
        raise AB.AcidBaseError(_t(lang, f"Massslösung: {e}", f"Titrant: {e}"))
    s_base, t_base = TU._is_base(u_s, kw), TU._is_base(u_t, kw)
    if s_base is None or t_base is None or s_base == t_base:
        raise AB.AcidBaseError(_t(lang, "Probe und Massslösung müssen eine Säure und eine Base sein.",
                                  "Sample and titrant must be an acid and a base."))
    return Model(u_s, u_t, c_t, V_0, kw), label, titrant, t_base, pk


def _steps(model: Model, rising: bool) -> list[float]:
    """pKa of the steps of the sample that show as an equivalence point (not too close to the ends of the pH scale)."""
    out = []
    for y in model.u_s["systems"]:
        for j, pk in y["steps"].items():
            if (rising and j <= y["h"] and -1.5 <= pk < model.kw - 2) or (not rising and j > y["h"] and 2 < pk <= model.kw + 1.5):
                out.append(pk)
    strong = model.u_s["strong_acid"] if rising else model.u_s["strong_base"]
    return [None] * int(round(strong)) + sorted(out, reverse=not rising)


def _ep_table(model: Model, c: float, rising: bool) -> list[dict]:
    """Equivalence points k = 1, 2, … of the sample at concentration c: volume and calculated pH."""
    z_t = TU._equivalents(model.u_t, rising)
    at = model.pH_at(c)
    out = []
    for k in range(1, len(_steps(model, rising)) + 1):
        V = k * c * model.V0 / (model.c_t * z_t)
        try:
            out.append({"k": k, "V": V, "pH": at(V)})
        except AB.AcidBaseError:
            break
    return out


def fit_series(model: Model, series: list[tuple[float, float]]) -> dict:
    """Weighted least squares of V(pH) = A·c + B over the measured points."""
    pts = []
    for V, p in series:
        ab = model.coeff(p)
        if ab is not None and ab[0] > 0:
            pts.append((V, p, ab[0], ab[1]))
    if len(pts) < 3:
        return {}
    c = sum(a * (V - b) for V, _, a, b in pts) / sum(a * a for _, _, a, _ in pts)
    w = [1.0] * len(pts)
    for _ in range(4):
        w = []
        for V, p, a, b in pts:
            v1, v2 = model.V(p - 0.02, c), model.V(p + 0.02, c)
            slope = abs((v2 - v1) / 0.04) if v1 is not None and v2 is not None else 1e6
            w.append(1.0 / (SIG_V ** 2 + (slope * SIG_PH) ** 2))
        c = sum(wi * a * (V - b) for wi, (V, _, a, b) in zip(w, pts)) / sum(wi * a * a for wi, (_, _, a, _) in zip(w, pts))
    res = [V - (a * c + b) for V, _, a, b in pts]
    chi = sum(wi * r * r for wi, r in zip(w, res))
    dof = max(1, len(pts) - 1)
    u_c = math.sqrt(max(chi / dof, 1.0) / sum(wi * a * a for wi, (_, _, a, _) in zip(w, pts)))
    at = model.pH_at(c)
    dph = []
    for V, p, _, _ in pts:
        try:
            dph.append(at(V) - p)
        except AB.AcidBaseError:
            pass
    return {"c": c, "u_c": u_c, "n": len(pts), "rms_V": math.sqrt(sum(r * r for r in res) / len(res)),
            "rms_pH": math.sqrt(sum(d * d for d in dph) / len(dph)) if dph else None, "chi2_red": chi / dof,
            "resid": [[round(V, 4), round(r, 4)] for (V, _, _, _), r in zip(pts, res)]}


def _curve(model: Model, c: float, V_end: float, n: int = 241) -> list:
    at = model.pH_at(c)
    out = []
    for k in range(n):
        V = V_end * k / (n - 1)
        try:
            out.append([round(V, 5), round(at(V), 4)])
        except AB.AcidBaseError:
            pass
    return out


def _series_eval(model: Model, series, rising: bool, lang: str) -> dict:
    fit = fit_series(model, series)
    if not fit:
        raise AB.AcidBaseError(_t(lang, "Die Messpunkte liegen ausserhalb dessen, was diese Probe mit dieser Massslösung erreicht. Prüfe Probe, Massslösung und Richtung.",
                                  "The measured points lie outside what this sample can reach with this titrant. Check sample, titrant and direction."))
    eps = _ep_table(model, fit["c"], rising)
    z_t = TU._equivalents(model.u_t, rising)
    turns = []
    for tp in TU.turning_points(series, rising) or []:
        pH_tp = TU._interp(series, tp["V"])
        if not eps:
            break
        e = min(eps, key=lambda x: abs(x["pH"] - pH_tp))
        c_tp = model.c_t * z_t * tp["V"] / (e["k"] * model.V0)
        # the turning point lies somewhere within the additions around it: the step there sets its uncertainty
        before = [V for V, _ in series if V <= tp["V"]]
        after = [V for V, _ in series if V > tp["V"]]
        step = (after[0] - before[-1]) if before and after else 0.0
        u_V = math.sqrt((step / math.sqrt(12)) ** 2 + SIG_V ** 2)
        turns.append({"V": tp["V"], "pH": pH_tp, "k": e["k"], "pH_calc": e["pH"], "c": c_tp, "step": step,
                      "u_V": u_V, "u_c": c_tp * u_V / tp["V"] if tp["V"] else None})
    # Equivalence volumes do not depend on the pH electrode's calibration or response; the shape of the curve does.
    # Where the calculated curve does not describe the measurement, the first turning point gives the result.
    use = {"method": "fit", "c_use": fit["c"], "u_use": fit["u_c"]}
    if turns and fit.get("rms_pH") is not None and fit["rms_pH"] > RMS_FIT:
        t = min(turns, key=lambda x: (x["k"], -x["V"]))
        use = {"method": "turn", "c_use": t["c"], "u_use": t["u_c"], "k_use": t["k"]}
    return {**fit, "eps": eps, "turns": turns, **use, "pka": measured_pka(model, series, use["c_use"], rising)}


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def measured_pka(model: Model, series, c: float, rising: bool) -> list[dict]:
    """pKa of each titrated step from the measured buffer region, with the concentration c already known.

    For every measured point in the middle of a step (15–85 % of its volume) the pKa of that step is solved so that the
    charge balance passes exactly through the point; the other pKa values stay as given. The median over the points is
    the step's pKa, their spread shows how well the curve follows one pKa. The half-equivalence pH (pH = pKa in the
    Henderson–Hasselbalch approximation) is given beside it: in dilute solution or for a strong step it differs from the
    pKa, as the acid is already partly dissociated before any titrant is added. For a base titrated with an acid, the
    pKa is that of the protonated base and pKb = pKw − pKa. Concentration constants (no activity correction)."""
    u = model.u_s
    if len(u["systems"]) != 1 or u["strong_acid"] or u["strong_base"] or not c or c <= 0:
        return []
    y = u["systems"][0]
    keys = sorted((j for j in y["steps"] if (j <= y["h"] if rising else j > y["h"])), key=lambda j: y["steps"][j], reverse=not rising)
    seen = set(_steps(model, rising))                     # a step whose pKa is too near the end of the pH scale shows no buffer
    keys = [j for j in keys if y["steps"][j] in seen]
    z_t = TU._equivalents(model.u_t, rising)
    dV = c * model.V0 / (model.c_t * z_t)                 # volume of titrant per step
    if dV <= 0:
        return []
    out = []
    for i, j in enumerate(keys):
        lit = y["steps"][j]
        lo, hi = (i + 0.15) * dV, (i + 0.85) * dV

        def V_of(pk, pH):
            sys_ = {**y, "steps": {**y["steps"], j: pk}}
            m = Model({**u, "systems": [sys_]}, model.u_t, model.c_t, model.V0, model.kw)
            return m.V(pH, c)

        used = []
        for V, pH in series:
            if not lo <= V <= hi:
                continue
            a, b = lit - 6.0, lit + 6.0
            fa, fb = V_of(a, pH), V_of(b, pH)
            if fa is None or fb is None or (fa - V) * (fb - V) > 0:
                continue
            for _ in range(60):
                mid = (a + b) / 2
                fm = V_of(mid, pH)
                if fm is None:
                    break
                if (fa - V) * (fm - V) <= 0:
                    b = mid
                else:
                    a, fa = mid, fm
            used.append([round(V, 4), round(pH, 4), round((a + b) / 2, 4)])
        Vh = (i + 0.5) * dV
        near = [V for V, _ in series if abs(V - Vh) <= 0.25 * dV]
        pH_half = TU._interp(series, Vh) if near and series[0][0] <= Vh <= series[-1][0] else None
        if not used and pH_half is None:
            continue
        pks = [p for _, _, p in used]
        row = {"step": i + 1, "lit": lit, "n": len(pks), "pKa": _median(pks) if pks else None,
               "s": stats(pks)["s"] if len(pks) > 1 else None, "pH_half": pH_half, "V_half": Vh,
               "range": [round(lo, 4), round(hi, 4)], "points": used}
        if not rising:
            row["pKb"] = model.kw - row["pKa"] if row["pKa"] is not None else None
            row["pKb_lit"] = model.kw - lit
        out.append(row)
    return out


def pka_stats(runs: list[dict]) -> list[dict]:
    """Mean pKa (and pKb) per step over the runs that cover the step."""
    by: dict[int, list] = {}
    for r in runs:
        for p in r.get("pka") or []:
            if p.get("pKa") is not None:
                by.setdefault(p["step"], []).append(p)
    out = []
    for k in sorted(by):
        ps = by[k]
        row = {"step": k, "lit": ps[0]["lit"], **{f"{key}": v for key, v in stats([p["pKa"] for p in ps]).items()}}
        if "pKb" in ps[0]:
            row["pKb"] = stats([p["pKb"] for p in ps])["mean"]
        out.append(row)
    return out


def _end_pH(pH_end, indicator: str, rising: bool, lang: str):
    pe = TU._number(pH_end, _t(lang, "pH am Endpunkt", "End point pH"), lang, -3, 17)
    ind = next((x for x in AB.indicators() if x["key"] == indicator), None) if indicator else None
    if pe is None and ind:
        rr = ind["ranges"]
        one = rr[-1].get("acid_en") == "colourless"       # phenolphthalein, thymolphthalein: the colour comes and goes at the low end
        pe = rr[-1]["low"] if rising or one else rr[0]["high"]   # otherwise the change is first seen at the near end of the range
    if pe is None:
        raise AB.AcidBaseError(_t(lang, "pH am Endpunkt fehlt (Wert oder Indikator)", "End point pH is missing (value or indicator)"))
    return pe, ind


def endpoints_unknown(titrant: str, c_t, V0, ends, pH_end=None, indicator: str = "", T_C: float = 25.0, lang: str = "de",
                      limit: int = 12, Va=None) -> dict:
    """Unknown sample, titrated to the colour change of an indicator (end volumes only).

    The equivalents of titrant used, n = c_t·V, need no assumption about the sample. Substances that fit are those whose
    calculated curve passes the end pH at the measured volume when the end point is the equivalence point of one of
    their steps k (c = n/(k·V₀)): only then does the indicator give a sharp end point for them. With the closed form
    V(pH) this is one evaluation per substance and step. A ranked list of what is consistent, never an identification."""
    c_t = TU._number(c_t, _t(lang, "Konzentration der Massslösung", "Titrant concentration"), lang, 0, 50, need=True)
    V_0 = TU._number(V0, "V₀", lang, 0, 1e6, need=True)
    kw = AB.pkw(25.0 if T_C is None else float(T_C))
    titrant = str(titrant or "").strip() or "HCl"
    try:
        u_t = AB.component(titrant, 1.0)
    except AB.AcidBaseError as e:
        raise AB.AcidBaseError(_t(lang, f"Massslösung: {e}", f"Titrant: {e}"))
    t_base = TU._is_base(u_t, kw)
    if t_base is None:
        raise AB.AcidBaseError(_t(lang, f"„{titrant}“ wirkt in Wasser weder als Säure noch als Base", f"“{titrant}” acts neither as an acid nor as a base in water"))
    rising = t_base                                          # base in the burette: the pH rises
    Vs = TU._list(ends, _t(lang, "Endvolumen", "End volume"), lang, 0, 1e6)
    if not Vs:
        raise AB.AcidBaseError(_t(lang, "Endvolumen fehlen", "End volumes are missing"))
    pe, ind = _end_pH(pH_end, indicator, rising, lang)
    z_t = TU._equivalents(u_t, t_base)
    ns = [c_t * z_t * V for V in Vs]                          # mmol of equivalents
    cs = [n / V_0 for n in ns]
    V_m = sum(Vs) / len(Vs)
    n_m = c_t * z_t * V_m
    rows = []
    for cand in TU._candidates(t_base, kw):                   # a base in the burette titrates an unknown acid
        for k in range(1, cand["steps"] + 1):
            m = Model(cand["unit"], u_t, c_t, V_0, kw)
            c_x = n_m / (k * V_0)
            Vp = m.V(pe, c_x)
            if Vp is None or Vp <= 0:
                continue
            dev = (Vp - V_m) / V_m                            # where this substance would reach the end pH
            if abs(dev) > 0.05:
                continue
            lo, hi = m.V(pe - 0.5, c_x), m.V(pe + 0.5, c_x)   # how sharp the colour change is: volume over ±0.5 pH
            sharp = abs(hi - lo) / V_m if lo is not None and hi is not None else 1.0
            score = math.sqrt(dev ** 2 + (0.25 * sharp) ** 2)
            rows.append({"id": cand["id"], "key": cand.get("key"), "name": cand["en"] if lang == "en" else cand["de"],
                         "formula": TU._pretty_formula(cand["formula"]), "form": TU._form(cand, lang), "strong": bool(cand.get("strong")),
                         "pKa": [round(x, 3) for x in cand["pk"]], "k": k, "c": c_x, "dev": dev, "sharp": sharp, "score": score,
                         **({} if t_base else {"pKb": [round(kw - x, 3) for x in cand["pk"]]}),     # a base: pKb = pKw − pKa(BH⁺)
                         "_unit": cand["unit"], "_shape": [Vp, lo, hi]})
            break                                             # the first step that fits is the one the indicator shows
    rows.sort(key=lambda r: (not r["strong"], r["score"]))
    groups = []                                               # substances whose curves coincide near the end pH form one row:
    for r in rows:                                            # the measurement cannot tell them apart
        g = next((g for g in groups if all(a is not None and b is not None and abs(a - b) <= 0.015 * V_m
                                           for a, b in zip(r["_shape"], g["_shape"]))), None)
        if g is None:
            r["alike"] = []
            groups.append(r)
        else:
            g["alike"].append(f"{r['name']} ({r['formula']}{', ' + r['form'] if r['form'] else ''})")
    rows = sorted(groups, key=lambda r: r["score"])[:max(1, int(limit))]
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["rating"] = "good" if r["score"] <= 0.02 else "possible" if r["score"] <= 0.05 else "weak"
    V_end = max(Vs) * 1.6
    pts, eqs = [], []
    if rows:
        top = rows[0]
        m = Model(top["_unit"], u_t, c_t, V_0, kw)
        pts = _curve(m, top["c"], V_end)
        eqs = [{"V": e["V"], "pH": e["pH"], "measured": None, "indicators": []} for e in _ep_table(m, top["c"], rising)]
        for r in rows[:6]:
            r["curve"] = _curve(Model(r["_unit"], u_t, c_t, V_0, kw), r["c"], V_end, 121)
    for r in rows:
        r.pop("_unit", None)
        r.pop("_shape", None)
    st, st_n = stats(cs), stats(ns)
    checks, notes = [], []
    _mark(checks, st, _ends_names(Vs, lang), lang)
    if st["s_r"] is not None and st["s_r"] > 0.05:
        checks.append({"level": "warn", "text": _t(lang, f"Die Endvolumen streuen stark (s_r = {TU._c(st['s_r'] * 100, lang, 1)} %). Prüfe Ausreisser (Umschlag zu spät gesehen, Luftblase in der Bürette).",
                                                   f"The end volumes scatter widely (s_r = {TU._c(st['s_r'] * 100, lang, 1)} %). Check for outliers (colour change seen late, air bubble in the burette).")})
    notes.append(_t(lang, f"Stoffmenge der Äquivalente n = c·V der Massslösung, unabhängig von der Probe. c_eq = n/V₀. Für einen Stoff mit k Stufen bis zum Endpunkt ist c = c_eq/k.",
                    f"Amount of equivalents n = c·V of the titrant, independent of the sample. c_eq = n/V₀. For a substance with k steps up to the end point, c = c_eq/k."))
    if not rows:
        notes.append(_t(lang, "Kein Stoff der Sammlung erreicht den End-pH bei diesem Volumen.", "No substance in the collection reaches the end pH at this volume."))
    known = {"sample": _t(lang, "Unbekannte Probe", "Unknown sample"), "unknown": True, "titrant": titrant, "c_t": c_t, "V0": V_0,
             "rising": rising, "pKa": [], "pKa_typed": False, "checks": checks, "notes": notes, "c": st["mean"],
             "n_sample": n_m,
             "ends": {"V": Vs, "pH_end": pe, "indicator": ind["key"] if ind else (indicator or ""),
                      "indicator_name": (ind.get("en") if lang == "en" else ind.get("de")) if ind else "",
                      "c": cs, "stats": st, "n": ns, "n_stats": st_n, "k": None, "V_eq": None, "pH_eq": None,
                      "c_naive": [], "c_naive_mean": None, "frac": None, "c_pm02": None},
             "candidates": rows,
             "caveat": _t(lang, "Stoffe, deren berechnete Kurve den End-pH beim gemessenen Volumen erreicht (scharfer Umschlag an einem Äquivalenzpunkt). Ein einzelner End-pH kann Stoffe nicht unterscheiden; Kandidaten, keine Identifikation.",
                          "Substances whose calculated curve reaches the end pH at the measured volume (a sharp colour change at an equivalence point). A single end pH cannot tell substances apart; candidates, not an identification.")}
    V_a = TU._number(Va, _t(lang, "Pipettiertes Probevolumen", "Pipetted sample volume"), lang, 0, 1e6)
    if V_a is not None and V_a <= V_0:
        known["Va"], known["dilution"], known["c_orig"] = V_a, V_0 / V_a, st["mean"] * V_0 / V_a
    return {"mode": "known", "titrant": titrant, "T_C": 25.0 if T_C is None else float(T_C), "pKw": kw, "V0": V_0, "c_t": c_t,
            "refs": list(AB.REFS), "indicator_refs": ["harris"], "known": known,
            "points": pts or [[0.0, 7.0], [V_end, 7.0]], "equivalence": eqs, "notes": notes}


def analyse_known(sample: str, titrant: str, c_t, V0, points=None, runs=None, ends=None, pH_end=None, indicator: str = "",
                  pka=None, T_C: float = 25.0, lang: str = "de", series_name: str = "", Va=None) -> dict:
    """Known sample, known titrant, unknown concentration of the sample.

    points: a measured curve [[V mL, pH], …] (runs: further curves [{"name", "points"}] of the same sample).
    ends: end volumes (mL) of titrations stopped at the colour change of an indicator; the end pH is pH_end, or the
    start of the colour change of `indicator` (its key in labcalc's indicator table). pka: the sample's pKa values
    when the substance collection has none. V0 is the volume in the flask at the start; Va, when the sample was
    pipetted and diluted with water, its volume (the result then also gives the concentration before dilution).
    An empty sample with end volumes: unknown sample (endpoints_unknown)."""
    if not str(sample or "").strip() and pka in (None, "", []) and ends not in (None, "", []) and not points:
        return endpoints_unknown(titrant, c_t, V0, ends, pH_end, indicator, T_C, lang, Va=Va)
    model, label, titrant, rising, pk = _setup(sample, titrant, c_t, V0, pka, T_C, lang)
    checks, notes = [], []
    out = {"mode": "known", "titrant": titrant, "T_C": 25.0 if T_C is None else float(T_C), "pKw": model.kw,
           "V0": model.V0, "c_t": model.c_t, "refs": list(AB.REFS), "indicator_refs": ["harris"]}
    pk_used = sorted(pk) if pk else sorted(p for y in model.u_s["systems"] for p in y["steps"].values())
    known = {"sample": label, "titrant": titrant, "c_t": model.c_t, "V0": model.V0, "rising": rising,
             "pKa": [round(x, 3) for x in pk_used], "pKa_typed": bool(pk), "checks": checks, "notes": notes}
    out["known"] = known
    V_end = 0.0
    if points:
        series = TU.clean_series(points, lang)
        if (series[-1][1] > series[0][1]) != rising:
            checks.append({"level": "err", "text": _t(lang, "Die Messreihe läuft in die falsche Richtung für diese Massslösung.",
                                                      "The measured series runs the wrong way for this titrant.")})
        ev = _series_eval(model, series, rising, lang)
        known["fit"] = {k: ev[k] for k in ("c", "u_c", "n", "rms_V", "rms_pH", "chi2_red", "resid")}
        known["eps"], known["turns"] = ev["eps"], ev["turns"]
        known["series"] = [[round(a, 4), round(b, 4)] for a, b in TU._thin(series, 400)]
        known["series_name"] = str(series_name or "")[:120]
        ks = [t["k"] for t in ev["turns"]]
        if len(ks) != len(set(ks)):
            checks.append({"level": "warn", "text": _t(lang, "Zwei Wendepunkte gehören zum selben Äquivalenzpunkt; einer davon ist vermutlich ein Messfehler.",
                                                       "Two turning points belong to the same equivalence point; one of them is probably a measurement artefact.")})
        if len(ev["turns"]) >= 2:
            a, b = ev["turns"][0], ev["turns"][-1]
            if a["k"] != b["k"]:
                ratio, want = b["V"] / a["V"], b["k"] / a["k"]
                if abs(ratio / want - 1) > 0.1:
                    checks.append({"level": "warn", "text": _t(lang, f"Die Wendepunkte stehen im Verhältnis {TU._c(ratio, lang, 2)} statt {TU._c(want, lang, 0)} : 1. Mögliche Gründe: CO₂ in der Natronlauge, eine zweite Säure in der Probe, ein falsch kalibriertes pH-Meter oder zu grobe Schritte am Sprung (ein schwacher zweiter Sprung in verdünnter Lösung ist schwer zu treffen).",
                                                               f"The turning points are in a ratio of {TU._c(ratio, lang, 2)} instead of {TU._c(want, lang, 0)} : 1. Possible reasons: CO₂ in the sodium hydroxide, a second acid in the sample, a badly calibrated pH meter, or steps too coarse at the jump (a weak second jump in a dilute solution is hard to hit).")})
        if ev["rms_pH"] is not None and ev["rms_pH"] > 0.3:
            checks.append({"level": "warn", "text": _t(lang, f"Die berechnete Kurve weicht im Mittel um {TU._c(ev['rms_pH'], lang, 2)} pH von den Messwerten ab. Mögliche Gründe: die Probe enthält nicht nur diesen Stoff, das pH-Meter war nicht kalibriert, oder die Elektrode sprach langsam an (der Sprung ist breiter als berechnet).",
                                                       f"The calculated curve deviates from the measured values by {TU._c(ev['rms_pH'], lang, 2)} pH on average. Possible reasons: the sample contains more than this substance, the pH meter was not calibrated, or the electrode responded slowly (the jump is broader than calculated).")})
        V_end = series[-1][0]
        c_main = ev["c_use"]
        known["method"], known["u_c"], known["k_use"] = ev["method"], ev["u_use"], ev.get("k_use")
        known["pka_meas"] = ev["pka"]
        reps = []
        for i, r in enumerate([{"name": series_name, "points": points}] + list(runs or [])):
            try:
                s = TU.clean_series(r.get("points") if isinstance(r, dict) else r, lang)
                e = ev if i == 0 else _series_eval(model, s, rising, lang)
                reps.append({"name": str((r.get("name") if isinstance(r, dict) else "") or f"#{i + 1}")[:80], "c": e["c_use"], "u_c": e["u_use"],
                             "method": e["method"], "k_use": e.get("k_use"), "c_fit": e["c"], "u_fit": e["u_c"],
                             "rms_pH": e["rms_pH"], "turns": e["turns"], "pka": e["pka"],
                             **({"series": [[round(a, 4), round(b, 4)] for a, b in TU._thin(s, 300)]} if i else {})})
                V_end = max(V_end, s[-1][0])
            except AB.AcidBaseError as err:
                reps.append({"name": str((r.get("name") if isinstance(r, dict) else "") or f"#{i + 1}")[:80], "error": str(err)})
        if len(reps) > 1:
            known["runs"] = reps
            ok = [r for r in reps if "c" in r]
            known["runs_stats"] = stats([r["c"] for r in ok])
            _mark(checks, known["runs_stats"], [r["name"] for r in ok], lang)
            known["pka_stats"] = pka_stats(ok)
            c_main = known["runs_stats"]["mean"]
            if len({(r["method"], r.get("k_use")) for r in ok}) > 1:
                checks.append({"level": "warn", "text": _t(lang, "Die Reihen sind nicht auf dieselbe Weise ausgewertet (Anpassung oder Wendepunkt, verschiedene Äquivalenzpunkte); der Mittelwert vermischt sie.",
                                                           "The runs are not evaluated the same way (fit or turning point, different equivalence points); the mean mixes them.")})
        pst = known.get("pka_stats") or [{"step": p["step"], "lit": p["lit"], "mean": p["pKa"]} for p in ev["pka"] if p.get("pKa") is not None]
        off = [p for p in pst if p.get("mean") is not None and abs(p["mean"] - p["lit"]) > 0.5]
        if off:
            lst = ", ".join(f"pKa{p['step']} {TU._c(p['mean'], lang, 2)} ({TU._c(p['lit'], lang, 2)})" for p in off)
            checks.append({"level": "warn", "text": _t(lang, f"Gemessene pKa weichen um mehr als 0,5 von der Literatur ab (in Klammern): {lst}. Das spricht eher für die pH-Messung (Kalibrierung, Ansprechzeit) als für den Stoff; die Äquivalenzvolumen und damit c sind davon nicht betroffen.",
                                                       f"Measured pKa values differ from the literature (in brackets) by more than 0.5: {lst}. This points to the pH measurement (calibration, response time) rather than to the substance; the equivalence volumes, and so c, are not affected.")})
        if any(r.get("method") == "turn" for r in reps):
            notes.append(_t(lang, f"Wo die berechnete Kurve die Messung nicht beschreibt (mittlere Abweichung über {TU._c(RMS_FIT, lang, 2)} pH), gibt der Wendepunkt am ersten gemessenen Äquivalenzpunkt c: das Äquivalenzvolumen hängt nicht von der Kalibrierung und dem Ansprechen der pH-Elektrode ab, die Kurvenform schon. Unsicherheit aus der Schrittweite am Wendepunkt (Schritt/√12) und dem Ablesefehler 0,03 mL.",
                            f"Where the calculated curve does not describe the measurement (mean deviation above {TU._c(RMS_FIT, lang, 2)} pH), the turning point at the first measured equivalence point gives c: the equivalence volume does not depend on the calibration and response of the pH electrode, the shape of the curve does. Uncertainty from the step at the turning point (step/√12) and the reading error 0.03 mL."))
        known["c"] = c_main
    if ends not in (None, "", []):
        Vs = [v for v in TU._list(ends, _t(lang, "Endvolumen", "End volume"), lang, 0, 1e6)]
        if not Vs:
            raise AB.AcidBaseError(_t(lang, "Endvolumen fehlen", "End volumes are missing"))
        pe, ind = _end_pH(pH_end, indicator, rising, lang)
        cs = [model.c_at(V, pe) for V in Vs]
        if any(c is None or c <= 0 for c in cs):
            raise AB.AcidBaseError(_t(lang, f"Bei pH {TU._c(pe, lang, 2)} ist mit dieser Probe kein Endpunkt möglich.",
                                      f"No end point is possible at pH {TU._c(pe, lang, 2)} with this sample."))
        st = stats(cs)
        _mark(checks, st, _ends_names(Vs, lang), lang)
        eps = _ep_table(model, st["mean"], rising)
        near = min(eps, key=lambda x: abs(x["pH"] - pe)) if eps else None
        z_t = TU._equivalents(model.u_t, rising)
        naive = [model.c_t * z_t * V / (near["k"] * model.V0) for V in Vs] if near else []
        lo, hi = model.c_at(sum(Vs) / len(Vs), pe - 0.2), model.c_at(sum(Vs) / len(Vs), pe + 0.2)
        # the fraction of the step titrated at the end pH (1 = exactly at the equivalence point)
        frac = (sum(Vs) / len(Vs)) / near["V"] if near else None
        known["ends"] = {"V": Vs, "pH_end": pe, "indicator": ind["key"] if ind else (indicator or ""),
                         "indicator_name": (ind.get("en") if lang == "en" else ind.get("de")) if ind else "",
                         "c": cs, "stats": st, "k": near["k"] if near else None, "V_eq": near["V"] if near else None,
                         "pH_eq": near["pH"] if near else None, "c_naive": naive,
                         "c_naive_mean": (sum(naive) / len(naive)) if naive else None, "frac": frac,
                         "c_pm02": [lo, hi]}
        if near and abs(near["pH"] - pe) > 0.5:
            notes.append(_t(lang, f"Der Indikator schlägt bei pH {TU._c(pe, lang, 2)} um, der {near['k']}. Äquivalenzpunkt liegt bei pH {TU._c(near['pH'], lang, 2)}. Bis zum Umschlag sind {frac * 100:.0f} % der Stufe titriert; die Konzentration ist darauf korrigiert. Ohne Korrektur (Endvolumen = Äquivalenzvolumen) wäre sie {abs(st['mean'] / (sum(naive) / len(naive)) - 1) * 100:.0f} % {'zu klein' if (sum(naive) / len(naive)) < st['mean'] else 'zu gross'}.",
                            f"The indicator changes at pH {TU._c(pe, lang, 2)}, equivalence point {near['k']} lies at pH {TU._c(near['pH'], lang, 2)}. Up to the colour change {frac * 100:.0f} % of the step is titrated; the concentration is corrected for this. Without the correction (end volume = equivalence volume) it would be {abs(st['mean'] / (sum(naive) / len(naive)) - 1) * 100:.0f} % too {'low' if (sum(naive) / len(naive)) < st['mean'] else 'high'}."))
        if st["s_r"] is not None and st["s_r"] > 0.05:
            checks.append({"level": "warn", "text": _t(lang, f"Die Endvolumen streuen stark (s_r = {TU._c(st['s_r'] * 100, lang, 1)} %). Prüfe Ausreisser (Umschlag zu spät gesehen, Luftblase in der Bürette).",
                                                       f"The end volumes scatter widely (s_r = {TU._c(st['s_r'] * 100, lang, 1)} %). Check for outliers (colour change seen late, air bubble in the burette).")})
        if "c" not in known:
            known["c"] = st["mean"]
        V_end = max(V_end, max(Vs) * 1.6, (near["V"] * 1.3) if near else 0.0)
    if "c" not in known:
        raise AB.AcidBaseError(_t(lang, "Es fehlt eine Messreihe oder Endvolumen.", "A measured series or end volumes are missing."))
    if pk:
        notes.append(_t(lang, "Mit den eingegebenen pKa-Werten gerechnet.", "Calculated with the pKa values entered."))
    known["n_sample"] = known["c"] * model.V0                     # mmol in the flask
    V_a = TU._number(Va, _t(lang, "Pipettiertes Probevolumen", "Pipetted sample volume"), lang, 0, 1e6)
    if V_a is not None:                                           # the sample was diluted with water in the flask
        if V_a > model.V0 + 1e-9:
            raise AB.AcidBaseError(_t(lang, "Das pipettierte Probevolumen ist grösser als V₀ (Volumen im Gefäss zu Beginn).",
                                      "The pipetted sample volume is larger than V₀ (volume in the flask at the start)."))
        known["Va"], known["dilution"] = V_a, model.V0 / V_a
        known["c_orig"] = known["c"] * model.V0 / V_a
    out["points"] = _curve(model, known["c"], V_end or 1.0)
    out["equivalence"] = [{"V": e["V"], "pH": e["pH"], "measured": None,
                           "indicators": AB._indicator_fit(model.pH_at(known["c"]), e["V"], 0.0, V_end or e["V"] * 2)}
                          for e in _ep_table(model, known["c"], rising)]
    out["notes"] = notes + list(model.u_s.get("notes") or [])
    return out
