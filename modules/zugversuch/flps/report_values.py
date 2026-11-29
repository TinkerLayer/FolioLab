"""Report values of the tensile test: every number the graphs, tables and result panels show, in groups and with the
equation it is calculated from.

The numbers come from the result objects the graphs and tables use (``r.kv``, ``r.kv["peaks"]``, ``iso6892.series_stats``);
nothing is evaluated a second way. Means over the load peaks are those of ``charts.curve_stats`` and
``charts.peak_values_chart`` (mean of the peaks that have the value). Existing keys and their printed text are left alone:
they are only described here. A quantity without a calculation (a setting, a measured dimension) has no equation.
"""
from __future__ import annotations

import math

import numpy as np
from labbundle import distinct_names, num

from . import iso6892
from .analyse import PLATEAU_FRACTION, work_to_break
from .export import charts as C
from .peaks import RESOLUTION_FACTOR, STIFF_BAND

MAX_ITEMS = 30                    # individual load peaks offered as values

_G = {
    "force": ("Kraft und Festigkeit", "Force and strength"),
    "yield": ("Fliessbeginn", "Yield onset"),
    "break": ("Bruch und Abfall", "Fracture and drop"),
    "strain": ("Dehnung und Einschnürung", "Strain and necking"),
    "proof": ("Dehngrenzen und Verfestigung", "Proof strength and hardening"),
    "linear": ("Linearer Abschnitt", "Linear section"),
    "hold": ("Haltezeit und Plateau", "Hold time and plateau"),
    "test": ("Probe und Prüfung", "Specimen and test"),
    "ref": ("Referenzwerkstoff", "Reference material"),
    "pk": ("Lastspitzen: Übersicht", "Load peaks: overview"),
    "pkm": ("Lastspitzen: Mittelwerte", "Load peaks: means"),
    "pkx": ("Lastspitzen: kleinste und grösste Werte", "Load peaks: smallest and largest"),
    "pkf": ("Lastspitzen: Ausgleich", "Load peaks: fit"),
}

_R2 = r"R^2 = 1 - \frac{\sum_i (y_i - \hat{y}_i)^2}{\sum_i (y_i - \bar{y})^2}"
_MODEL_EQ = {"line": r"y = a + b\,x", "exp": r"y = a\,\mathrm{e}^{b x}"}


def _t(tpl: str, **kw) -> str:
    """Fill the @name@ places of an equation (LaTeX braces make f-strings unreadable here)."""
    for k, v in kw.items():
        tpl = tpl.replace(f"@{k}@", str(v))
    return tpl


def _dec(v, nd: int, lang: str) -> str:
    """A number inside math: decimal comma in German, as {,} so that it takes no space."""
    s = f"{float(v):.{nd}f}"
    if s.startswith("-") and not s.strip("-0."):
        s = s[1:]
    return s.replace(".", "{,}") if lang == "de" else s


def _sig_nd(v, sig: int) -> int:
    """Decimal places for ``sig`` significant digits of v."""
    if v is None or not v or not math.isfinite(float(v)):
        return 2
    return max(0, min(8, sig - 1 - int(math.floor(math.log10(abs(float(v)))))))


class _Adder:
    """add_value with a German and an English label; a key that is taken is left alone."""

    def __init__(self, b, lang: str):
        self.b, self.lang, self.de = b, lang, lang == "de"
        self.have = {v["key"] for v in b.values}

    def g(self, key: str) -> str:
        return _G[key][0 if self.de else 1]

    def add(self, key: str, de: str, en: str, value, nd: int = 1, unit: str = "", group: str = "", sym: str = "",
            eq: str = "", eqn: str = "", needs=None) -> bool:
        if key in self.have or value is None:
            return False
        done = self.b.add_value(key, de if self.de else en, value, nd=nd, unit=unit, needs=needs, group=group, sym=sym,
                                eq=eq, eqn=eqn)
        if done:
            self.have.add(key)
        return done


# ----------------------------------------------------------------------------- what the existing keys are
def _quantities(r, lang: str) -> dict:
    """{key: group, sym, eq, eqn, num, unit} of the values of one measurement that already had a key."""
    de = lang == "de"
    kv, st, u = r.kv, r.mode == "Spannung", r.unit
    Y, M = (r"\sigma", "R_m") if st else ("F", r"F_{\max}")
    nd = 0 if st else 1

    def G(k):
        return _G[k][0 if de else 1]

    def q(tpl, **kw):
        return _t(tpl, Y=Y, M=M, **kw)

    def d(v, digits=nd):
        return _dec(v, digits, lang)

    m = kv["max"]
    out = {
        "Fmax": {"group": G("force"), "sym": r"F_{\max}", "eq": r"F_{\max} = \max_i |F_i|", "num": m["F"], "unit": "N"},
        "tmax": {"group": G("force"), "sym": r"t_{\max}", "eq": q(r"t_{\max} = t_{i_{\max}},\quad i_{\max} = \arg\max_i @Y@_i"),
                 "num": m["t"], "unit": "s"},
        "hold": {"group": G("hold"), "sym": "t_H",
                 "eq": q(r"t_H = t_{i_1} - t_{i_0},\quad @Y@_i \ge s_H\,@M@\ \ \forall i \in [i_0, i_1] \ni i_{\max}"),
                 "num": kv["hold"]["dauer"], "unit": "s"},
        "holdthr": {"group": G("hold"), "sym": "s_H", "num": kv["hold"]["schwelle"] * 100, "unit": "%"},
        "tol": {"group": G("linear"), "sym": r"\mathrm{tol}",
                "eq": r"\mathrm{tol} = \max(\mathrm{tol}_{\mathrm{set}},\,2\,\delta_{\mathrm{res}})",
                "num": kv["fit"]["tol"], "unit": u},
        "rate": {"group": G("test"), "sym": "f_s", "num": kv["rate_hz"], "unit": "Hz"},
        "thr": {"group": G("yield"), "sym": "s_f", "num": r.config.yield_threshold * 100, "unit": "%"},
    }
    if st:
        out["Rm"] = {"group": G("force"), "sym": "R_m", "eq": r"R_m = F_{\max}/A_0", "num": kv["Rm"], "unit": "MPa",
                     "eqn": _t(r"R_m = \frac{@F@\,\mathrm{N}}{@A@\,\mathrm{mm}^2} = @R@\,\mathrm{MPa}", F=d(m["F"], 1),
                               A=d(r.a0, 4), R=d(kv["Rm"], 0))}
    y = kv.get("yield")
    if y:
        out["yield"] = {"group": G("yield"), "sym": q("@Y@_f"), "num": y["y"], "unit": u,
                        "eq": q(r"@Y@_f = @Y@_{i_f},\quad i_f = \min\{i > i_{\mathrm{fit}} : k\,t_i + q - @Y@_i > s_f\,@M@\}")}
        out["yieldF"] = {"group": G("yield"), "sym": "F_f", "eq": r"F_f = F_{i_f}", "num": y["F"], "unit": "N"}
    if kv.get("ratio") is not None and y:
        out["ratio"] = {"group": G("yield"), "sym": "V", "eq": q(r"V = @M@/@Y@_f"), "num": kv["ratio"],
                        "eqn": _t(r"V = \frac{@a@}{@b@} = @c@", a=d(m["y"]), b=d(y["y"]), c=d(kv["ratio"], 2))}
    br = kv.get("break")
    if br:
        out["break"] = {"group": G("break"), "sym": q("@Y@_B"), "num": br["y"], "unit": u,
                        "eq": q(r"@Y@_B = @Y@_{i_B},\quad i_B = i_D - 1")}
    dr = kv.get("drop")
    if dr and br:
        out["drop"] = {"group": G("break"), "sym": "D", "num": dr["pct"], "unit": "%",
                       "eq": q(r"D = \frac{@M@ - @Y@_B}{@M@}\cdot 100\,\%"),
                       "eqn": _t(r"D = \frac{@a@ - @b@}{@a@}\cdot 100\,\% = @c@\,\%", a=d(m["y"]), b=d(br["y"]),
                                 c=d(dr["pct"], 1))}
    strain = {"Agt": ("Agt_pct", "A_{gt}", r"A_{gt} = 100\,\%\cdot\varepsilon_{i_{\max}}"),
              "Ag": ("Ag_pct", "A_g", q(r"A_g = A_{gt} - 100\,\%\cdot @M@/m_E")),
              "At": ("At_pct", "A_t", r"A_t = 100\,\%\cdot\varepsilon_{i_B}"),
              "A": ("A_pct", "A", q(r"A = A_t - 100\,\%\cdot @Y@_B/m_E"))}
    for key, (kk, sym, eq) in strain.items():
        if kv.get(kk) is not None:
            out[key] = {"group": G("strain"), "sym": sym, "eq": eq, "num": kv[kk], "unit": "%"}
    if r.e_schein_gpa is not None:
        slope = kv.get("strain_from") == "channel" or kv.get("compliance_mm_kn")
        out["E"] = {"group": G("linear"), "sym": "E", "num": r.e_schein_gpa, "unit": "GPa",
                    "eq": (r"E = \left.\frac{\mathrm{d}\sigma}{\mathrm{d}\varepsilon}\right|_{\mathrm{Fit}}" if slope
                           else r"E = \frac{k\,L_0}{v}")}
    out.update(_iso_quantities(r, lang))
    if r.a0:
        out["A0"] = {"group": G("test"), "sym": "A_0", "num": r.a0, "unit": "mm²"}
    if r.l0:
        out["L0"] = {"group": G("test"), "sym": "L_0", "num": r.l0, "unit": "mm"}
    if r.config.speed_mm_min:
        out["v"] = {"group": G("test"), "sym": "v", "num": r.config.speed_mm_min, "unit": "mm/min"}
    if r.reference is not None:
        out["refRm"] = {"group": G("ref"), "sym": r"R_{m,\mathrm{ref}}", "num": r.reference.rm, "unit": "MPa"}
        rc = r.ref_cmp or {}
        if rc.get("d_rm_pct") is not None:
            out["refdRm"] = {"group": G("ref"), "sym": r"\Delta R_m", "num": rc["d_rm_pct"], "unit": "%",
                             "eq": r"\Delta R_m = \frac{R_m - R_{m,\mathrm{ref}}}{R_{m,\mathrm{ref}}}\cdot 100\,\%",
                             "eqn": _t(r"\Delta R_m = \frac{@a@ - @b@}{@b@}\cdot 100\,\% = @c@\,\%", a=d(m["y"]),
                                       b=d(r.reference.rm, 0), c=d(rc["d_rm_pct"], 1))}
    if C.has_peaks(r):
        out.update(_peak_quantities(r, lang))
    return out


def _iso_quantities(r, lang: str) -> dict:
    kv = r.kv

    def G(k):
        return _G[k][0 if lang == "de" else 1]
    out = {}
    if kv.get("Rp02"):
        out["Rp02"] = {"group": G("proof"), "sym": "R_p", "num": kv["Rp02"]["y"], "unit": "MPa",
                       "eq": r"R_p = \sigma(\varepsilon^*),\quad \sigma(\varepsilon^*) = E\,(\varepsilon^* - \varepsilon_p)"}
    if kv.get("Rt05"):
        out["Rt05"] = {"group": G("proof"), "sym": "R_t", "eq": r"R_t = \sigma(\varepsilon_t)", "num": kv["Rt05"]["y"],
                       "unit": "MPa"}
    if kv.get("ReH_ReL"):
        out["ReH"] = {"group": G("proof"), "sym": "R_{eH}", "num": kv["ReH_ReL"]["ReH"], "unit": "MPa",
                      "eq": r"R_{eH} = \max_{i_{\mathrm{fit}} \le i < i_D} \sigma_i"}
        out["ReL"] = {"group": G("proof"), "sym": "R_{eL}", "num": kv["ReH_ReL"]["ReL"], "unit": "MPa",
                      "eq": r"R_{eL} = \min_{i_D \le i < i_E} \sigma_i"}
    if kv.get("n_value"):
        out["nhard"] = {"group": G("proof"), "sym": "n", "num": kv["n_value"]["n"],
                        "eq": r"\ln\sigma_w = n\,\ln\varepsilon_{w,\mathrm{pl}} + \ln K,\quad "
                              r"\varepsilon_{w,\mathrm{pl}} = \varepsilon_w - \sigma_w/E"}
    if kv.get("true_max"):
        out["sigt"] = {"group": G("proof"), "sym": r"\sigma_w", "num": kv["true_max"]["stress"], "unit": "MPa",
                       "eq": r"\sigma_w = \sigma_{i_{\max}}\,(1 + \varepsilon_{i_{\max}})"}
        out["epst"] = {"group": G("proof"), "sym": r"\varepsilon_w", "num": kv["true_max"]["strain"] * 100, "unit": "%",
                       "eq": r"\varepsilon_w = 100\,\%\cdot\ln(1 + \varepsilon_{i_{\max}})"}
    if kv.get("Z_pct") is not None:
        out["Z"] = {"group": G("strain"), "sym": "Z", "eq": r"Z = \frac{A_0 - A_u}{A_0}\cdot 100\,\%", "num": kv["Z_pct"],
                    "unit": "%"}
    if kv.get("A_lu_pct") is not None:
        out["Alu"] = {"group": G("strain"), "sym": "A", "eq": r"A = \frac{L_u - L_0}{L_0}\cdot 100\,\%",
                      "num": kv["A_lu_pct"], "unit": "%"}
    rv = kv.get("r_value")
    if rv:
        eq = (r"r = \frac{\ln(b_1/b_0)}{\ln(t_1/t_0)}" if rv.get("method") == "thickness"
              else r"r = \frac{\ln(b_1/b_0)}{-\ln(l_1/l_0) - \ln(b_1/b_0)}")
        out["rval"] = {"group": G("strain"), "sym": "r", "eq": eq, "num": rv["r"]}
    return out


def _peak_quantities(r, lang: str) -> dict:
    pk = r.kv["peaks"]
    M = "R_m" if r.mode == "Spannung" else r"F_{\max}"

    def G(k):
        return _G[k][0 if lang == "de" else 1]
    out = {"npk": {"group": G("pk"), "sym": "n", "num": pk["n"]},
           "pkthr": {"group": G("pk"), "sym": "a_\\Delta", "num": pk["frac"] * 100, "unit": "%"},
           "pkdelta": {"group": G("pk"), "sym": r"\Delta", "num": pk["delta"], "unit": r.unit,
                       "eq": _t(r"\Delta = \max(a_\Delta\,@M@,\ @f@\,\delta_{\mathrm{res}})", M=M,
                                f=_dec(RESOLUTION_FACTOR, 0, lang))}}
    fit = pk.get("fit") or {}
    if fit.get("reason"):
        return out
    out["pkn"] = {"group": G("pkf"), "sym": r"n_{\mathrm{fit}}", "num": fit["n"]}
    if fit.get("best"):
        out["pkbest"] = {"group": G("pkf")}
    for m, tag in (("line", "L"), ("exp", "E")):
        d = fit.get(m)
        if not (d and d.get("ok")):
            continue
        for p in ("a", "b"):
            out[f"pk{tag}{p}"] = {"group": G("pkf"), "sym": f"{p}_{tag}", "eq": _MODEL_EQ[m], "num": d[p],
                                  "unit": d[p + "_unit"] or ""}
        out[f"pk{tag}R2"] = {"group": G("pkf"), "sym": f"R^2_{tag}", "eq": _R2, "num": d["r2"]}
    return out


# ----------------------------------------------------------------------------- new values of one measurement
def add_single(b, r, lang: str) -> None:
    """Describe the values of one measurement and add everything else the graphs, tables and panels can show."""
    b.describe_values(_quantities(r, lang))
    a = _Adder(b, lang)
    _add_linear(a, r)
    _add_marks(a, r)
    _add_hold(a, r)
    _add_yield_table(a, r)
    _add_reference(a, r)
    w = work_to_break(r)
    if w is not None:
        a.add("Wbreak", "Arbeit bis zum Bruch", "Work to fracture", w[0], 3, "J", a.g("break"), "W_B",
              r"W_B = \frac{1}{1000}\int_0^{L_B} F\,\mathrm{d}L")
    if C.has_peaks(r):
        _add_peaks(a, r)
    from . import disclosure
    disclosure.describe(b, r, lang)              # the equations with the numbers put in; what is not calculated says so


def _add_linear(a: _Adder, r) -> None:
    fit, st, u = r.kv["fit"], r.mode == "Spannung", r.unit
    Y = r"\sigma" if st else "F"
    G, need = a.g("linear"), ["linear"]
    a.add("fitk", "Steigung $k$ des linearen Abschnitts", "Slope $k$ of the linear section", fit["k"], 3, f"{u}/s", G, "k",
          _t(r"k = \frac{\sum_i (t_i - \bar{t})(@Y@_i - \bar{@Y@})}{\sum_i (t_i - \bar{t})^2}", Y=Y), needs=need)
    a.add("fitq", "Achsenabschnitt $q$ der Ausgleichsgeraden", "Intercept $q$ of the regression line", fit["q"], 2, u, G, "q",
          _t(r"q = \bar{@Y@} - k\,\bar{t}", Y=Y), needs=need)
    if st:
        a.add("fitkN", "Steigung des linearen Abschnitts in Kraft", "Slope of the linear section in force", fit["k_N_s"], 3,
              "N/s", G, "k_F", r"k_F = k\,A_0", needs=need)
        a.add("fitqN", "Achsenabschnitt der Geraden in Kraft", "Intercept of the line in force", fit["q_N"], 2, "N", G, "q_F",
              r"q_F = q\,A_0", needs=need)
    a.add("fitR2", "Bestimmtheitsmass $R^2$ des linearen Abschnitts", "$R^2$ of the linear section", fit["r2"], 5, "", G, "R^2",
          _t(r"R^2 = 1 - \frac{\sum_i (@Y@_i - k\,t_i - q)^2}{\sum_i (@Y@_i - \bar{@Y@})^2}", Y=Y), needs=need)
    a.add("fitn", "Messpunkte im Fitfenster", "Data points in the fit window", fit["n"], 0, "", G, r"n_{\mathrm{fit}}", needs=need)
    a.add("fitfrom", "Fitfenster von", "Fit window from", fit["t_von"], 1, "s", G, r"t_{\mathrm{fit},1}", needs=need)
    a.add("fitto", "Fitfenster bis", "Fit window to", fit["t_bis"], 1, "s", G, r"t_{\mathrm{fit},2}", needs=need)
    a.add("fitdev", "Grösste Abweichung im Fitfenster", "Largest deviation in the fit window", fit["max_dev"], 2, u, G,
          r"d_{\max}", _t(r"d_{\max} = \max_i |@Y@_i - (k\,t_i + q)|", Y=Y), needs=need)
    a.add("t0", "Fusspunkt $t_0$", "Foot point $t_0$", r.t0, 2, "s", G, "t_0", r"t_0 = -q/k" if fit["k"] > 0 else "", needs=need)
    a.add("fitwin", "Fenster der Steigung", "Slope window", r.window_points, 0, "", G, r"n_{\mathrm{w}}", needs=need)
    if (r.kv.get("ep") or {}).get("on", True):
        M = "R_m" if st else r"F_{\max}"
        a.add("thrabs", "Schwelle Fliessbeginn absolut", "Yield-onset threshold, absolute",
              r.config.yield_threshold * float(r.y[r.imax]), 2, u, a.g("yield"), r"s_{f,\mathrm{abs}}",
              _t(r"s_{f,\mathrm{abs}} = s_f\,@M@", M=M), needs=need)
    a.add("dt", "Abtastintervall", "Time between samples", r.kv.get("dt_s"), 3, "s", a.g("test"), r"\Delta t")


def _add_marks(a: _Adder, r) -> None:
    """The marks of the curve: where yield onset, maximum and break lie on each x axis the graph offers."""
    kv, st, u = r.kv, r.mode == "Spannung", r.unit
    Y = r"\sigma" if st else "F"
    axes = C.curve_axes(r)
    app_de = "" if r.config.displacement_source == "probe" else " (scheinbar)"
    app_en = "" if r.config.displacement_source == "probe" else " (apparent)"

    def eps(i):
        return float(r.strain[i]) * 100.0

    def travel(i):
        return (r.config.speed_mm_min / 60.0) * (float(r.t[i]) - r.t0)
    trav_eq = r"x_@s@ = v\,(t_@s@ - t_0)"
    y = kv.get("yield")
    if y:
        G, need = a.g("yield"), ["linear"]
        a.add("yieldt", "Zeit bei Fliessbeginn", "Time at yield onset", y["t"], 1, "s", G, "t_f", r"t_f = t_{i_f}", needs=need)
        if "strain" in axes:
            a.add("yieldeps", "Dehnung bei Fliessbeginn" + app_de, "Strain at yield onset" + app_en, eps(y["idx"]), 2, "%", G,
                  r"\varepsilon_f", r"\varepsilon_f = 100\,\%\cdot\varepsilon_{i_f}", needs=need)
        if "weg" in axes:
            a.add("yieldx", "Traversenweg bei Fliessbeginn", "Crosshead travel at yield onset", travel(y["idx"]), 2, "mm", G,
                  "x_f", _t(trav_eq, s="f"), needs=need)
    if "weg" in axes:
        a.add("maxx", "Traversenweg beim Maximum", "Crosshead travel at the maximum", travel(kv["max"]["idx"]), 2, "mm",
              a.g("force"), r"x_{\max}", r"x_{\max} = v\,(t_{\max} - t_0)", needs=["linear"])
    br, dr = kv.get("break"), kv.get("drop")
    if br:
        G = a.g("break")
        a.add("breakt", "Zeit vor dem Bruch", "Time before break", br["t"], 1, "s", G, "t_B", r"t_B = t_{i_B}")
        if st:
            a.add("breakF", "Kraft vor dem Bruch", "Force before break", br["F"], 1, "N", G, "F_B", r"F_B = F_{i_B}")
        if "weg" in axes:
            a.add("breakx", "Traversenweg vor dem Bruch", "Crosshead travel before break", travel(br["idx"]), 2, "mm", G, "x_B",
                  _t(trav_eq, s="B"), needs=["linear"])
    if dr:
        G = a.g("break")
        M = "R_m" if st else r"F_{\max}"
        a.add("dropabs", "Abfall Maximum bis Bruch, absolut", "Drop maximum to break, absolute", dr["abs"], 1, u, G, r"\Delta " + Y,
              _t(r"\Delta @Y@ = @M@ - @Y@_B", Y=Y, M=M))
        if st:
            a.add("dropF", "Abfall Maximum bis Bruch in Kraft", "Drop maximum to break in force", dr["abs_F"], 1, "N", G, r"\Delta F",
                  r"\Delta F = F_{\max} - F_B")
        a.add("dropdur", "Dauer Maximum bis Bruch", "Duration maximum to break", dr["dauer"], 1, "s", G, r"\Delta t_B",
              r"\Delta t_B = t_B - t_{\max}")


def _add_hold(a: _Adder, r) -> None:
    kv, st, u = r.kv, r.mode == "Spannung", r.unit
    h = kv["hold"]
    G, need = a.g("hold"), ["haltezeit"]
    Y, M = (r"\sigma", "R_m") if st else ("F", r"F_{\max}")
    a.add("holdlim", "Haltegrenze", "Hold limit", h["grenze"], 1, u, G, r"y_H", _t(r"y_H = s_H\,@M@", M=M), needs=need)
    a.add("holdfrom", "Haltezeit von", "Hold time from", h.get("von"), 1, "s", G, "t_{i_0}", needs=need)
    a.add("holdto", "Haltezeit bis", "Hold time to", h.get("bis"), 1, "s", G, "t_{i_1}", needs=need)
    a.add("holdsec", "Abschnitte über der Halteschwelle", "Sections above the hold threshold", h["abschnitte"], 0, "", G,
          r"n_H", needs=need)
    a.add("holdsum", "Summe der Abschnitte über der Schwelle", "Sum of the sections above the threshold", h["summe"], 1, "s",
          G, r"t_{H,\Sigma}", r"t_{H,\Sigma} = \sum_j (t_{\mathrm{Ende},j} - t_{\mathrm{Start},j})" if a.de else
          r"t_{H,\Sigma} = \sum_j (t_{\mathrm{end},j} - t_{\mathrm{start},j})", needs=need)
    a.add("holdspan", "Spanne über der Schwelle", "Span above the threshold", h["spanne"], 1, "s", G, r"t_{H,\mathrm{span}}",
          _t(r"t_{H,\mathrm{span}} = \max_{@Y@_i \ge y_H} t_i - \min_{@Y@_i \ge y_H} t_i", Y=Y), needs=need)
    p = kv.get("plateau") or {}
    if p.get("mittel") is None:
        return
    need = ["linear"]
    frac = _dec(PLATEAU_FRACTION, 1, a.lang)
    eq = _t(r"\bar{@Y@}_P = \frac{1}{n_P}\sum_{t_P \le t_i \le t_{\max}} @Y@_i,\quad t_P = t_r + @f@\,(t_{\max} - t_r),\ "
            r"t_r = \max(t_0, 0)", Y=Y, f=frac)
    a.add("plateau", "Plateau (Mittel)", "Plateau (mean)", p["mittel"], 1, u, G, _t(r"\bar{@Y@}_P", Y=Y), eq, needs=need)
    if st and r.a0:
        a.add("plateauF", "Plateau (Mittel) in Kraft", "Plateau (mean) in force", p["mittel"] * r.a0, 1, "N", G, r"\bar{F}_P",
              r"\bar{F}_P = \bar{\sigma}_P\,A_0", needs=need)
    a.add("plateaufrom", "Plateau von", "Plateau from", p["t_von"], 1, "s", G, "t_P",
          _t(r"t_P = t_r + @f@\,(t_{\max} - t_r),\quad t_r = \max(t_0, 0)", f=frac), needs=need)
    a.add("plateauto", "Plateau bis", "Plateau to", p["t_bis"], 1, "s", G, r"t_{\max}", needs=need)


def _add_yield_table(a: _Adder, r) -> None:
    """The panel 'yield onset at ... %': the same search with the fixed thresholds."""
    st, u = r.mode == "Spannung", r.unit
    Y, M = (r"\sigma", "R_m") if st else ("F", r"F_{\max}")
    G, need = a.g("yield"), ["linear"]
    for row in r.yield_table or []:
        if row.get("idx") is None:
            continue
        pm = int(round(row["schwelle"] * 1000))
        pc = num(row["schwelle"] * 100, 1, a.lang)
        s = _dec(row["schwelle"], 3, a.lang)
        head = (f"Fliessbeginn bei {pc}\\,\\%", f"Yield onset at {pc}\\,\\%")
        eq = _t(r"@Y@_f = @Y@_{i_f},\quad i_f = \min\{i > i_{\mathrm{fit}} : k\,t_i + q - @Y@_i > @s@\,@M@\}", Y=Y, M=M, s=s)
        if st:
            a.add(f"yt{pm}-y", head[0] + ": Spannung", head[1] + ": stress", row["y"], 0, u, G, r"\sigma_f", eq, needs=need)
        a.add(f"yt{pm}-F", head[0] + ": Kraft", head[1] + ": force", row["F"], 1, "N", G, "F_f",
              eq if not st else r"F_f = F_{i_f}", needs=need)
        a.add(f"yt{pm}-t", head[0] + ": Zeit", head[1] + ": time", row["t"], 1, "s", G, "t_f", r"t_f = t_{i_f}", needs=need)


def _add_reference(a: _Adder, r) -> None:
    ref, rc = r.reference, r.ref_cmp or {}
    if ref is None:
        return
    kv = r.kv
    G = a.g("ref")
    dev = r"\frac{@m@ - @s@}{@s@}\cdot 100\,\%"
    if ref.rp:
        a.add("refRp", "$R_p$ Referenz", "Reference $R_p$", ref.rp, 0, "MPa", G, r"R_{p,\mathrm{ref}}", needs=["referenz"])
        d_rp = rc.get("d_rp_pct")
        from_rp = str(rc.get("d_rp_basis") or "").startswith("Rp0,2")
        if d_rp is not None:
            ms = r"R_{p0,2}" if from_rp else r"\sigma_f"
            a.add("refdRp", "Abweichung Rp0,2 von der Referenz" if from_rp else "Abweichung Fliessbeginn von der Referenz $R_p$",
                  "Deviation of Rp0.2 from the reference" if from_rp else "Deviation of yield onset from the reference $R_p$",
                  d_rp, 1, "%", G, r"\Delta R_p",
                  r"\Delta R_p = " + _t(dev, m=ms, s=r"R_{p,\mathrm{ref}}"), needs=["referenz", "linear"])
        y = kv.get("yield")
        if from_rp and y and r.mode == "Spannung":      # the report table compares the yield onset in any case
            a.add("refdy", "Abweichung Fliessbeginn von der Referenz $R_p$", "Deviation of yield onset from the reference $R_p$",
                  100.0 * (y["y"] - ref.rp) / ref.rp, 1, "%", G, r"\Delta\sigma_f",
                  r"\Delta\sigma_f = " + _t(dev, m=r"\sigma_f", s=r"R_{p,\mathrm{ref}}"), needs=["referenz", "linear"])
    a.add("refE", "$E$ Referenz", "Reference $E$", ref.e_gpa, 1, "GPa", G, r"E_{\mathrm{ref}}", needs=["referenz"])
    if r.e_schein_gpa is not None and ref.e_gpa:
        a.add("refdE", "Abweichung $E$ von der Referenz", "Deviation of $E$ from the reference",
              100.0 * (r.e_schein_gpa - ref.e_gpa) / ref.e_gpa, 1, "%", G, r"\Delta E",
              r"\Delta E = " + _t(dev, m="E", s=r"E_{\mathrm{ref}}"), needs=["referenz", "linear", "modul"])
        a.add("refEratio", "Verhältnis $E$ zur Referenz", "Ratio of $E$ to the reference", r.e_schein_gpa / ref.e_gpa, 2, "", G,
              r"E/E_{\mathrm{ref}}", needs=["referenz", "linear", "modul"])
    a.add("refA", "Bruchdehnung $A$ Referenz", "Reference elongation after fracture $A$", ref.a_pct, 0, "%", G,
          r"A_{\mathrm{ref}}", needs=["referenz"])
    if rc.get("A_needed_mm2") is not None:              # measurement in force: the area at which Fmax would equal Rm
        a.add("refAneed", "Nötige Fläche für $R_m$ der Referenz", "Area required for the reference $R_m$", rc["A_needed_mm2"], 4,
              "mm²", G, r"A_{\mathrm{req}}", r"A_{\mathrm{req}} = F_{\max}/R_{m,\mathrm{ref}}", needs=["referenz"])
        a.add("refdeq", "Durchmesser gleicher Fläche", "Diameter of the same area", rc.get("d_equiv_mm"), 2, "mm", G,
              r"d_{\mathrm{eq}}", r"d_{\mathrm{eq}} = \sqrt{4\,A_{\mathrm{req}}/\pi}", needs=["referenz"])


# ----------------------------------------------------------------------------- load peaks
def _peak_metrics(r, de: bool) -> list:
    """(result key, key stem, noun, ending of the German adjective, noun in English, digits, unit, symbol, definition).
    The digits and the means are those of charts.curve_stats and charts.peak_values_chart."""
    pk, st = r.kv["peaks"], r.mode == "Spannung"
    Y = r"\sigma" if st else "F"
    P, V = ("S", "T") if de else ("P", "V")
    lo, hi = (_dec(STIFF_BAND[0], 1, "de" if de else "en"), _dec(STIFF_BAND[1], 1, "de" if de else "en"))
    ndrop = 2 if pk["delta"] < 1 else 1
    k_def = _t(r"\left.\frac{\mathrm{d}F}{\mathrm{d}t}\right|_{\mathrm{LSQ}},\ @lo@ \le \frac{F_j - F_{r,i}}{F_{@P@,i} - F_{r,i}} \le @hi@",
               lo=lo, hi=hi, P=P)
    out = [("drop_y", "drop", "Abfall Spitze zum Tal", "r", "drop from peak to valley", ndrop, r.unit, r"\Delta " + Y,
            f"{Y}_{{{P},i}} - {Y}_{{{V},i}}")]
    if st:
        out.append(("drop_F", "dropF", "Abfall Spitze zum Tal in Kraft", "r", "drop from peak to valley in force", 1, "N",
                    r"\Delta F", f"F_{{{P},i}} - F_{{{V},i}}"))
    out += [("drop_pct", "pct", "Abfall in Prozent", "r", "percent decline", 1, "%", "D",
             r"\frac{F_{" + P + r",i} - F_{" + V + r",i}}{F_{" + P + r",i}}\cdot 100\,\%"),
            ("dauer", "dur", "Dauer des Abfalls", "", "duration of the drop", 1, "s", r"\tau", f"t_{{{V},i}} - t_{{{P},i}}"),
            ("ratio", "ratio", "Verhältnis zur vorigen Spitze", "s", "ratio to the previous peak", 3, "", r"\rho",
             f"F_{{{P},i}}/F_{{{P},i-1}}"),
            ("k_N_s", "rise", "Anstieg vor der Spitze", "r", "rise before the peak", 3, "N/s", "k", k_def),
            ("W_J", "W", "Arbeit je Abschnitt", "", "work per section", 4, "J", "W",
             r"\frac{1}{1000}\int_{L_{" + V + r",i-1}}^{L_{" + V + r",i}} F\,\mathrm{d}L")]
    return out


def _add_peaks(a: _Adder, r) -> None:
    pk, st, u = r.kv["peaks"], r.mode == "Spannung", r.unit
    pts = pk["list"]
    de, lang = a.de, a.lang
    Y = r"\sigma" if st else "F"
    P, V = ("S", "T") if de else ("P", "V")
    base = ["lastspitzen"]
    if st:
        a.add("pkdeltaF", "Mindestabfall Delta in Kraft", "Minimum drop Delta in force", pk["delta_F"], 2, "N", a.g("pk"),
              r"\Delta_F", r"\Delta_F = \Delta\,A_0", needs=base)
    # first and last peak, decline between them
    first, last = pts[0], pts[-1]
    G = a.g("pk")
    for e, stem, de_w, en_w in ((first, "first", "Erste", "First"), (last, "last", "Letzte", "Last")):
        idx = "1" if stem == "first" else "n"
        a.add(f"pkF{stem}", f"{de_w} Spitzenkraft", f"{en_w} peak force", e["F"], 1, "N", G, f"F_{{{P},{idx}}}", needs=base)
        if st:
            a.add(f"pky{stem}", f"{de_w} Spitzenspannung", f"{en_w} peak stress", e["y"], 1, u, G, rf"\sigma_{{{P},{idx}}}", needs=base)
        a.add(f"pkt{stem}", f"Zeit der {de_w.lower()}n Spitze", f"Time of the {en_w.lower()} peak", e["t"], 1, "s", G,
              f"t_{{{P},{idx}}}", needs=base)
    if first["F"] > 0:
        decl = (first["F"] - last["F"]) / first["F"] * 100.0
        a.add("pkdecl", "Rückgang erste zu letzter Spitze", "Decline first to last peak", decl, 1, "%", G, r"D_{1,n}",
              _t(r"D_{1,n} = \frac{F_{@P@,1} - F_{@P@,n}}{F_{@P@,1}}\cdot 100\,\%", P=P),
              _t(r"D_{1,n} = \frac{@a@ - @b@}{@a@}\cdot 100\,\% = @c@\,\%", a=_dec(first["F"], 1, lang), b=_dec(last["F"], 1, lang),
                 c=_dec(decl, 1, lang)), needs=base)
    # mean, smallest and largest of every value per peak
    metrics = _peak_metrics(r, de)
    for kk, stem, noun, end, noun_en, nd, unit, sym, defn in metrics:
        v = [e[kk] for e in pts if e.get(kk) is not None]
        if not v:
            continue
        si = f"{sym}_i"
        bar = rf"\overline{{{sym}}}"
        n = len(v)
        mean = float(np.mean(v))
        if stem == "ratio":                      # the first peak has no previous one
            head = r"\frac{1}{n-1}\sum_{i=2}^{n}"
        elif n == len(pts):
            head = r"\frac{1}{n}\sum_{i=1}^{n}"
        else:                                    # only the m peaks that have this value
            head = r"\frac{1}{m}\sum_{i}"
        a.add(f"pk{stem}m", f"Mittlere{end} {noun}", f"Mean {noun_en}", mean, nd, unit, a.g("pkm"), bar,
              _t(r"@b@ = @h@ @s@,\quad @s@ = @d@", b=bar, h=head, s=si, d=defn),
              _t(r"@b@ = \frac{1}{@n@}\sum_{i} @s@ = @m@", b=bar, n=n, s=si, m=_dec(mean, nd, lang)), needs=base)
        a.add(f"pk{stem}min", f"Kleinste{end} {noun}", f"Smallest {noun_en}", float(np.min(v)), nd, unit, a.g("pkx"),
              rf"{sym}_{{\min}}", _t(r"@s@_{\min} = \min_i @x@,\quad @x@ = @d@", s=sym, x=si, d=defn), needs=base)
        a.add(f"pk{stem}max", f"Grösste{end} {noun}", f"Largest {noun_en}", float(np.max(v)), nd, unit, a.g("pkx"),
              rf"{sym}_{{\max}}", _t(r"@s@_{\max} = \max_i @x@,\quad @x@ = @d@", s=sym, x=si, d=defn), needs=base)
    work = [e["W_J"] for e in pts if e.get("W_J") is not None]
    if work:
        total = float(np.sum(work))
        a.add("pkWsum", "Summe der Arbeit", "Total work", total, 3, "J", a.g("pkm"), r"W_\Sigma", r"W_\Sigma = \sum_i W_i",
              needs=base)
    _add_fit_details(a, r)
    # the individual peaks
    x_on = pk["x_kind"] != "time"
    ndrop = 2 if pk["delta"] < 1 else 1
    rise_def = next(m[8] for m in metrics if m[0] == "k_N_s")
    for e in pts[:MAX_ITEMS]:
        nr = e["nr"]
        G = f"Lastspitze {nr}" if de else f"Load peak {nr}"

        def put(suffix, word_de, word_en, value, digits, unit, sym, eq="", eqn=""):
            a.add(f"pk{nr}-{suffix}", f"Lastspitze {nr}: {word_de}", f"Load peak {nr}: {word_en}", value, digits, unit, G, sym,
                  eq, eqn, needs=base)
        put("F", "Spitzenkraft", "peak force", e["F"], 1, "N", f"F_{{{P},{nr}}}")
        put("Fv", "Talkraft", "valley force", e["valley_F"], 1, "N", f"F_{{{V},{nr}}}")
        if st:
            put("y", "Spitzenspannung", "peak stress", e["y"], 1, u, rf"\sigma_{{{P},{nr}}}")
            put("yv", "Talspannung", "valley stress", e["valley_y"], 1, u, rf"\sigma_{{{V},{nr}}}")
        put("t", "Zeit der Spitze", "time of the peak", e["t"], 1, "s", f"t_{{{P},{nr}}}")
        put("tv", "Zeit des Tals", "time of the valley", e["valley_t"], 1, "s", f"t_{{{V},{nr}}}")
        if x_on:
            strain_x = pk["x_kind"] == "strain"
            app_de, app_en = (" (scheinbar)", " (apparent)") if pk.get("x_apparent") else ("", "")
            put("x", ("Dehnung bei der Spitze" if strain_x else "Traversenweg bei der Spitze") + app_de,
                ("strain at the peak" if strain_x else "crosshead travel at the peak") + app_en, e["x"], 2, pk["x_unit"],
                f"x_{{{nr}}}", _t(r"x_{@n@} = 100\,\%\cdot v\,(t_{@P@,@n@} - t_0)/L_0" if strain_x else
                                  r"x_{@n@} = v\,(t_{@P@,@n@} - t_0)", n=nr, P=P))
        put("drop", "Abfall Spitze zum Tal", "drop from peak to valley", e["drop_y"], ndrop, u, rf"\Delta {Y}_{{{nr}}}",
            rf"\Delta {Y}_{{{nr}}} = {Y}_{{{P},{nr}}} - {Y}_{{{V},{nr}}}",
            _t(r"\Delta @Y@_{@n@} = @a@ - @b@ = @c@", Y=Y, n=nr, a=_dec(e["y"], ndrop, lang), b=_dec(e["valley_y"], ndrop, lang),
               c=_dec(e["drop_y"], ndrop, lang)))
        if st:
            put("dropF", "Abfall in Kraft", "drop in force", e["drop_F"], 1, "N", rf"\Delta F_{{{nr}}}",
                rf"\Delta F_{{{nr}}} = F_{{{P},{nr}}} - F_{{{V},{nr}}}")
        if e.get("drop_pct") is not None:
            put("pct", "Abfall in Prozent", "percent decline", e["drop_pct"], 1, "%", f"D_{{{nr}}}",
                _t(r"D_{@n@} = \frac{F_{@P@,@n@} - F_{@V@,@n@}}{F_{@P@,@n@}}\cdot 100\,\%", n=nr, P=P, V=V),
                _t(r"D_{@n@} = \frac{@a@ - @b@}{@a@}\cdot 100\,\% = @c@\,\%", n=nr, a=_dec(e["F"], 1, lang),
                   b=_dec(e["valley_F"], 1, lang), c=_dec(e["drop_pct"], 1, lang)))
        put("dur", "Dauer des Abfalls", "duration of the drop", e["dauer"], 1, "s", rf"\tau_{{{nr}}}",
            rf"\tau_{{{nr}}} = t_{{{V},{nr}}} - t_{{{P},{nr}}}")
        if e.get("ratio") is not None:
            prev = nr - 1
            put("ratio", "Verhältnis zur vorigen Spitze", "ratio to the previous peak", e["ratio"], 3, "", rf"\rho_{{{nr}}}",
                rf"\rho_{{{nr}}} = F_{{{P},{nr}}}/F_{{{P},{prev}}}")
            put("decl", "Rückgang zur vorigen Spitze", "decline from the previous peak", (1.0 - e["ratio"]) * 100.0, 1, "%",
                f"D_{{{prev},{nr}}}",
                _t(r"D_{@p@,@n@} = \frac{F_{@P@,@p@} - F_{@P@,@n@}}{F_{@P@,@p@}}\cdot 100\,\%", p=prev, n=nr, P=P))
        if e.get("k_N_s") is not None:
            put("k", "Anstieg vor der Spitze", "rise before the peak", e["k_N_s"], 3, "N/s", f"k_{{{nr}}}",
                f"k_{{{nr}}} = " + rise_def.replace(",i}", f",{nr}}}"))
        if e.get("k_N_mm") is not None:
            put("kmm", "Steifigkeit des Wiederanstiegs", "stiffness of the reloading", e["k_N_mm"], 2, "N/mm", rf"k_{{L,{nr}}}",
                rf"k_{{L,{nr}}} = k_{{{nr}}}/v")
        if e.get("W_J") is not None:
            put("W", "Arbeit im Abschnitt", "work in the section", e["W_J"], 4, "J", f"W_{{{nr}}}",
                _t(r"W_{@n@} = \frac{1}{1000}\int_{L_{@V@,@p@}}^{L_{@V@,@n@}} F\,\mathrm{d}L", n=nr, p=nr - 1, V=V))


def _add_fit_details(a: _Adder, r) -> None:
    """The columns of the fit table: standard uncertainty, 95 % interval, SSE, degrees of freedom, t quantile."""
    pk, st = r.kv["peaks"], r.mode == "Spannung"
    fit = pk.get("fit") or {}
    if fit.get("reason"):
        return
    G, need = a.g("pkf"), ["lastspitzen", "ausgleich"]
    q975 = _dec(0.975, 3, a.lang)
    for m, tag in (("line", "L"), ("exp", "E")):
        d = fit.get(m)
        if not (d and d.get("ok")):
            continue
        name_de, name_en = ("Gerade", "Line") if m == "line" else ("Exponentialfunktion", "Exponential")
        for p in ("a", "b"):
            unit = d[p + "_unit"] or ""
            nd = _sig_nd(d[p + "_u"], 2)
            a.add(f"pk{tag}{p}u", f"{name_de}: Standardunsicherheit von {p}", f"{name_en}: standard uncertainty of {p}", d[p + "_u"],
                  nd, unit, G, f"u({p}_{tag})", _t(r"u(@p@) = \sqrt{C_{@p@@p@}}", p=p), needs=need)
            a.add(f"pk{tag}{p}ci", f"{name_de}: 95-Prozent-Bereich von {p}", f"{name_en}: 95 percent range of {p}", d[p + "_ci"],
                  nd, unit, G, f"U_{{95}}({p}_{tag})", _t(r"U_{95}(@p@) = t_{@q@,\,n-2}\,u(@p@)", p=p, q=q975), needs=need)
        sse_unit = f"{r.unit}²"
        a.add(f"pk{tag}SSE", f"{name_de}: Summe der Fehlerquadrate", f"{name_en}: sum of squared residuals", d.get("sse"),
              _sig_nd(d.get("sse"), 4), sse_unit, G, rf"\mathrm{{SSE}}_{tag}", r"\mathrm{SSE} = \sum_i (y_i - \hat{y}_i)^2", needs=need)
        a.add(f"pk{tag}dof", f"{name_de}: Freiheitsgrade", f"{name_en}: degrees of freedom", d.get("dof"), 0, "", G, r"\nu",
              r"\nu = n - 2", needs=need)
        a.add(f"pk{tag}t", f"{name_de}: Student-t-Quantil", f"{name_en}: Student t quantile", d.get("t95"), 3, "", G,
              _t(r"t_{@q@,\,n-2}", q=q975), needs=need)
        if st and r.a0:                                  # the key row of the graph can show the equation in N
            a.add(f"pk{tag}aF", f"{name_de}: a in Kraft", f"{name_en}: a in force", d["a"] * r.a0, _sig_nd(d["a"] * r.a0, 4), "N", G,
                  f"a_{{{tag},F}}", _t(r"a_{@t@,F} = a_@t@\,A_0", t=tag), needs=need)
            if m == "line":
                a.add(f"pk{tag}bF", f"{name_de}: b in Kraft", f"{name_en}: b in force", d["b"] * r.a0, _sig_nd(d["b"] * r.a0, 4),
                      f"N/{d.get('x_unit') or pk['x_unit']}", G, f"b_{{{tag},F}}", _t(r"b_{@t@,F} = b_@t@\,A_0", t=tag), needs=need)


# ----------------------------------------------------------------------------- values added by the SDK helpers
def group_since(b, start: int, de: str, en: str, lang: str) -> None:
    """A heading for the values added since position ``start`` that have none yet (uncertainty, own equations)."""
    name = de if lang == "de" else en
    b.describe_values({v["key"]: {"group": name} for v in b.values[start:] if not v.get("group")})


def describe_uncertainty(b, results, lang: str, prefix: str = "") -> None:
    """The values <name>-pm, -U and -u of the measurement uncertainty: equation and numbers."""
    from . import disclosure
    disclosure.describe_unc(b, list(results), lang, prefix)


def describe_equations(b, results: list, start: int, lang: str, variables: dict | None = None) -> None:
    """Own equations of the user: their formula as written, in the group of own equations."""
    from labcalc import formulas as Fm

    from . import disclosure
    b.describe_values({f"eq-{Fm._key(x['sym'])}": {"eq": x.get("tex"), "num": x.get("value"), "unit": x.get("unit") or ""}
                       for x in results if x.get("value") is not None})
    disclosure.describe_equations(b, results, variables or {}, lang)
    group_since(b, start, "Eigene Gleichungen", "Own equations", lang)


# ----------------------------------------------------------------------------- several measurements
def add_series(b, results: list, keys: list, rows: list, lang: str) -> None:
    """Describe the per-specimen and series values, and add what the comparison table and graph show besides them."""
    de = lang == "de"
    a = _Adder(b, lang)
    info = {}
    for r, k in zip(results, keys):
        grp = f"Probe {r.name}" if de else f"Specimen {r.name}"
        st, u = r.mode == "Spannung", r.unit
        nd = 0 if st else 1
        qs = _quantities(r, lang)
        info[f"{k}-max"] = {**qs["Rm" if st else "Fmax"], "group": grp, "num": r.kv["max"]["y"], "unit": u}
        if r.kv["yield"]:
            info[f"{k}-yield"] = {**qs["yield"], "group": grp}
        if r.a0:
            info[f"{k}-A0"] = {**qs["A0"], "group": grp}
        for key, _de, _en, unit, _dg in iso6892.PROPS:
            if key in ("Rm", "sy", "Fmax"):
                continue
            v = iso6892.property_value(r, key)
            if v is not None:
                src = qs.get({"n": "nhard", "r": "rval"}.get(key, key)) or {}
                info[f"{k}-{key}"] = {**src, "group": grp, "num": v, "unit": unit}
        br, dr = r.kv.get("break"), r.kv.get("drop")
        if br:
            a.add(f"{k}-break", f"{r.name} vor dem Bruch", f"{r.name} before break", br["y"], nd, u, grp,
                  qs["break"]["sym"], qs["break"]["eq"])
        if dr and br:
            a.add(f"{k}-drop", f"{r.name} Abfall", f"{r.name} drop", dr["pct"], 1, "%", grp, "D", qs["drop"]["eq"], qs["drop"]["eqn"])
        pl = (r.kv.get("plateau") or {}).get("mittel")
        if pl:
            Y = r"\sigma" if st else "F"
            a.add(f"{k}-plateau", f"{r.name} Plateau", f"{r.name} plateau", pl, nd, u, grp, _t(r"\bar{@Y@}_P", Y=Y),
                  _t(r"\bar{@Y@}_P = \frac{1}{n_P}\sum_{t_P \le t_i \le t_{\max}} @Y@_i", Y=Y))
    b.describe_values(info)
    need = ["serie"]
    q975 = _dec(0.975, 3, lang)
    for x in rows:
        kk, nd, unit = f"serie-{x['key']}", x["digits"], x["unit"]
        grp = ("Serie: " if de else "Series: ") + x["label"]
        b.describe_values({
            f"{kk}-n": {"group": grp, "sym": "n", "num": x["n"]},
            f"{kk}-mean": {"group": grp, "sym": r"\bar{x}", "eq": r"\bar{x} = \frac{1}{n}\sum_{j=1}^{n} x_j", "num": x["mean"],
                           "unit": unit},
            f"{kk}-s": {"group": grp, "sym": "s", "eq": r"s = \sqrt{\frac{1}{n-1}\sum_{j=1}^{n} (x_j - \bar{x})^2}",
                        "num": x["s"], "unit": unit},
            f"{kk}-cv": {"group": grp, "sym": r"\mathrm{CV}", "eq": r"\mathrm{CV} = \frac{s}{|\bar{x}|}\cdot 100\,\%", "num": x["cv"],
                         "unit": "%"},
        })
        a.add(f"{kk}-vmin", f"{x['label']} min", f"{x['label']} min", x["min"], nd, unit, grp, r"x_{\min}",
              r"x_{\min} = \min_j x_j", needs=need)
        a.add(f"{kk}-vmax", f"{x['label']} max", f"{x['label']} max", x["max"], nd, unit, grp, r"x_{\max}",
              r"x_{\max} = \max_j x_j", needs=need)
        a.add(f"{kk}-ci", f"{x['label']} 95-Prozent-Bereich", f"{x['label']} 95 percent range", x.get("ci"), nd + 1, unit, grp,
              r"U_{95}", _t(r"U_{95} = t_{@q@,\,n-1}\,\frac{s}{\sqrt{n}}", q=q975), needs=need)
    from . import disclosure
    disclosure.describe_series(b, rows, lang)


def add_catalogues(b, results: list, keys: list, catalogues: list) -> None:
    """Each measurement's whole value list in a comparison bundle, as ``<specimen key>-<key>`` under
    ``<name>: <group>``. A key that is already there stays as it is.

    The methods steps are left out on purpose: a value that names a step makes the hub drop that step whenever the value
    is not chosen, and the comparison's methods text would lose general steps such as the linear section."""
    have = {v["key"] for v in b.values}
    by_key = {v["key"]: v for v in b.values}
    for name, k, values in zip(distinct_names([r.name for r in results]), keys, catalogues):
        own = {v["key"]: v for v in values}
        # the specimen values of add_series under their own short keys: their numbers come from this measurement's list
        for short, full in (("max", "Rm" if "Rm" in own else "Fmax"), ("n", "nhard"), ("r", "rval")):
            there, src = by_key.get(f"{k}-{short}"), own.get(full)
            if there is not None and src is not None and not there.get("eqn"):
                b.describe_values({there["key"]: {f: src[f] for f in ("eq", "eqn", "kind") if f in src}})
        for v in values:
            key = f"{k}-{v['key']}"
            if key.endswith(("-eq", "-eqn")):
                continue
            if key in have:                              # already there: only what explains it is added
                if key in by_key and not by_key[key].get("eqn"):
                    b.describe_values({key: {f: v[f] for f in ("eq", "eqn", "kind") if f in v}})
                continue
            have.add(key)
            b.add_values([(key, f"{name}: {v['label']}", v["latex"], v.get("text", ""))])
            group = f"{name}: {v['group']}" if v.get("group") else name
            b.describe_values({key: {"group": group, **{f: v[f] for f in ("sym", "eq", "eqn", "kind", "num", "unit") if f in v}}})
