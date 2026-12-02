"""Result disclosure of the tensile test (docs/RULES.md, rule 11): every value says how it was obtained.

For each value of the catalogue (report_values.py) this adds ``eqn``, the equation with the numbers put in and ending in the
result, or a ``kind`` for a number that is not calculated. The numbers come from the objects the calculation used
(``r.kv``, ``r.fit``, ``r.t``, ``r.y``, ``r.strain``); nothing here changes a value, a key, a label or a printed number.
"""
from __future__ import annotations

import math
import re

import numpy as np

from .analyse import PLATEAU_FRACTION, work_to_break
from .export import charts as C
from .peaks import RESOLUTION_FACTOR
from .report_values import MAX_ITEMS, _dec, _peak_metrics, _sig_nd, _t


def unit_tex(unit: str) -> str:
    """A unit after a number, in math: thin space, upright letters, % and exponent as LaTeX."""
    if not unit:
        return ""
    parts = []
    for p in str(unit).split("/"):
        if p == "%":
            parts.append(r"\%")
        elif p.endswith("²"):
            parts.append(rf"\mathrm{{{p[:-1]}}}^2")
        else:
            parts.append(rf"\mathrm{{{p}}}" if p else "")
    return r"\," + "/".join(parts)


class _Sheet:
    """Collects eqn, eq and kind per key and writes them once; a value that already has an eqn keeps it."""

    def __init__(self, b, lang: str):
        self.b, self.lang = b, lang
        self.vals = {v["key"]: v for v in b.values}
        self.info: dict = {}

    def n(self, v, nd: int = 2, unit: str = "") -> str:
        return _dec(v, nd, self.lang) + unit_tex(unit)

    def p(self, v, nd: int = 2, unit: str = "") -> str:
        """A number that follows an operator: in brackets when negative."""
        s = _dec(v, nd, self.lang)
        return (f"({s})" if s.startswith("-") else s) + unit_tex(unit)

    def sg(self, v, sig: int = 4, unit: str = "") -> str:
        return self.n(v, _sig_nd(v, sig), unit)

    def sp(self, v, sig: int = 4, unit: str = "") -> str:
        return self.p(v, _sig_nd(v, sig), unit)

    def eqn(self, key: str, tex: str, eq: str = "") -> None:
        v = self.vals.get(key)
        if v is None or not tex or v.get("eqn") or not (v.get("eq") or eq):
            return
        d = self.info.setdefault(key, {})
        d["eqn"] = tex
        if eq and not v.get("eq"):
            d["eq"] = eq

    def kind(self, kind: str, *keys) -> None:
        for key in keys:
            v = self.vals.get(key)
            if v is not None and not v.get("eq") and "eq" not in self.info.get(key, {}):
                self.info.setdefault(key, {})["kind"] = kind

    def flush(self) -> None:
        self.b.describe_values(self.info)


def _symbols(r):
    return (r"\sigma", "R_m") if r.mode == "Spannung" else ("F", r"F_{\max}")


def describe(b, r, lang: str) -> None:
    """eqn and kind of every value of one measurement."""
    s = _Sheet(b, lang)
    parts = [_force, _strain, _modulus, _iso, _linear, _marks, _hold, _yield_table, _reference, _work]
    if C.has_peaks(r):
        parts.append(_peaks)
    for part in parts:
        _guarded(b, part, s, r)
    s.flush()


def _guarded(b, part, *args) -> None:
    """An explanation that cannot be written must not cost the report its numbers: the value stays, a warning says so."""
    try:
        part(*args)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
        b.warn(f"result disclosure incomplete ({part.__name__.strip('_')}): {type(e).__name__}", where="disclosure")


def _work(s: _Sheet, r) -> None:
    w = work_to_break(r)
    if w is not None:
        s.eqn("Wbreak", _t(r"W_B = \frac{1}{1000}\int_0^{L_B} F\,\mathrm{d}L = \frac{@S@\,\mathrm{N\,mm}}{1000} = @w@",
                           S=s.sg(w[0] * 1000.0, 5), w=s.n(w[0], 3, "J")))


# ----------------------------------------------------------------------------- force, time, settings
def _force(s: _Sheet, r) -> None:
    kv, c, u = r.kv, r.config, r.unit
    Y, M = _symbols(r)
    nd = 0 if r.mode == "Spannung" else 1
    m, i = kv["max"], kv["max"]["idx"]
    s.eqn("Fmax", _t(r"F_{\max} = \max_i |F_i| = |F_{@i@}| = @F@", i=i, F=s.n(m["F"], 1, "N")))
    s.eqn("tmax", _t(r"t_{\max} = t_{@i@} = @t@", i=i, t=s.n(m["t"], 1, "s")))
    h = kv["hold"]
    if h.get("von") is not None:
        s.eqn("hold", _t(r"t_H = t_{@b@} - t_{@a@} = @tb@ - @ta@ = @d@", a=h["idx_von"], b=h["idx_bis"], tb=s.n(h["bis"], 1),
                         ta=s.p(h["von"], 1), d=s.n(h["dauer"], 1, "s")))
    else:
        s.eqn("hold", _t(r"t_H = @d@", d=s.n(h["dauer"], 1, "s")))
    s.kind("input", "holdthr", "thr", "L0", "v")
    res = r.prep.resolution / r.a0 if r.a0 else r.prep.resolution
    tset = c.tol_stress_mpa if r.a0 else c.tol_force_n
    if math.isfinite(res) and res > 0:
        s.eqn("tol", _t(r"\mathrm{tol} = \max(@a@,\,2\cdot @b@) = @t@", a=s.sg(tset, 3), b=s.sg(res, 3),
                        t=s.n(kv["fit"]["tol"], 2, u)))
    else:
        s.eqn("tol", _t(r"\mathrm{tol} = @t@", t=s.n(kv["fit"]["tol"], 2, u)))
    end, rate = r.prep.active_end, kv["rate_hz"]
    span = float(r.prep.t_fine[end] - r.prep.t_fine[0])
    if math.isfinite(rate) and span > 0:
        s.eqn("rate", _t(r"f_s = \frac{i_{\mathrm{end}}}{t_{i_{\mathrm{end}}} - t_{i=0}} = \frac{@n@}{@d@\,\mathrm{s}} = @f@",
                         n=end, d=s.sg(span, 5), f=s.n(rate, 1, "Hz")),
              r"f_s = \frac{i_{\mathrm{end}}}{t_{i_{\mathrm{end}}} - t_{i=0}}")
        s.eqn("dt", _t(r"\Delta t = \frac{1}{f_s} = \frac{1}{@f@} = @d@", f=s.n(rate, 1, "Hz"), d=s.n(kv["dt_s"], 3, "s")),
              r"\Delta t = 1/f_s")
    else:
        s.kind("measured", "rate", "dt")
    _area(s, r)
    y = kv.get("yield")
    if y:
        i = y["idx"]
        dev = r.fit.k * float(r.t[i]) + r.fit.q - float(r.y[i])
        lim = c.yield_threshold * m["y"]
        s.eqn("yield", _t(r"@Y@_f = @Y@_{@i@} = @v@,\quad k\,t_i + q - @Y@_i = @d@ > s_f\,@M@ = @l@", Y=Y, M=M, i=i,
                          v=s.n(y["y"], nd, u), d=s.sg(dev, 3), l=s.sg(lim, 3)))
        s.eqn("yieldF", _t(r"F_f = F_{@i@} = @v@", i=i, v=s.n(y["F"], 1, "N")))
    br = kv.get("break")
    if br:
        s.eqn("break", _t(r"@Y@_B = @Y@_{i_D - 1} = @Y@_{@i@} = @v@", Y=Y, i=br["idx"], v=s.n(br["y"], nd, u)))


def _area(s: _Sheet, r) -> None:
    c = r.config
    if not r.a0:
        return
    a = s.n(r.a0, 4, "mm²")
    if c.a0_mm2 is not None and c.a0_mm2 > 0:
        s.kind("input", "A0")
    elif c.section == "rund":
        s.eqn("A0", _t(r"A_0 = \frac{\pi\,d^2}{4} = \frac{\pi\cdot (@d@\,\mathrm{mm})^2}{4} = @a@", d=s.sg(c.diameter_mm, 4), a=a),
              r"A_0 = \frac{\pi\,d^2}{4}")
    elif c.section == "rohr":
        s.eqn("A0", _t(r"A_0 = \frac{\pi}{4}\,(D^2 - (D - 2t)^2) = \frac{\pi}{4}\,(@D@^2 - (@D@ - 2\cdot @t@)^2)\,\mathrm{mm}^2 = @a@",
                       D=s.sg(c.outer_d_mm, 4), t=s.sg(c.wall_mm, 4), a=a),
              r"A_0 = \frac{\pi}{4}\,(D^2 - (D - 2t)^2)")
    else:
        s.eqn("A0", _t(r"A_0 = b\,h = @b@\,\mathrm{mm}\cdot @h@\,\mathrm{mm} = @a@", b=s.sg(c.width_mm, 4), h=s.sg(c.thickness_mm, 4),
                       a=a), r"A_0 = b\,h")


# ----------------------------------------------------------------------------- strain and modulus
def _strain(s: _Sheet, r) -> None:
    kv = r.kv
    if r.strain is None:
        return
    Y, M = _symbols(r)
    m_e = kv.get("E_fit")
    im = kv["max"]["idx"]
    em = float(r.strain[im])
    if kv.get("Agt_pct") is not None:
        s.eqn("Agt", _t(r"A_{gt} = 100\,\%\cdot\varepsilon_{@i@} = 100\,\%\cdot @e@ = @a@\,\%", i=im, e=s.n(em, 5),
                        a=s.n(kv["Agt_pct"], 2)))
    if kv.get("Ag_pct") is not None and m_e:
        s.eqn("Ag", _t(r"A_g = A_{gt} - 100\,\%\cdot\frac{@M@}{m_E} = @a@\,\% - 100\,\%\cdot\frac{@y@}{@m@} = @r@\,\%", M=M,
                       a=s.n(kv["Agt_pct"], 2), y=s.sg(kv["max"]["y"], 5), m=s.sg(m_e, 5), r=s.n(kv["Ag_pct"], 2)))
    br = kv.get("break")
    if br and kv.get("At_pct") is not None:
        ib = br["idx"]
        s.eqn("At", _t(r"A_t = 100\,\%\cdot\varepsilon_{@i@} = 100\,\%\cdot @e@ = @a@\,\%", i=ib, e=s.n(float(r.strain[ib]), 5),
                       a=s.n(kv["At_pct"], 2)))
        if kv.get("A_pct") is not None and m_e:
            s.eqn("A", _t(r"A = A_t - 100\,\%\cdot\frac{@Y@_B}{m_E} = @a@\,\% - 100\,\%\cdot\frac{@y@}{@m@} = @r@\,\%", Y=Y,
                          a=s.n(kv["At_pct"], 2), y=s.sg(br["y"], 5), m=s.sg(m_e, 5), r=s.n(kv["A_pct"], 2)))


def _modulus(s: _Sheet, r) -> None:
    kv = r.kv
    if r.e_schein_gpa is None:
        return
    e = s.n(r.e_schein_gpa, 1, "GPa")
    if kv.get("strain_from") == "channel" or kv.get("compliance_mm_kn"):
        lo, hi = r.fit.lo, r.fit.hi
        x, y = np.asarray(r.strain[lo:hi + 1], float), np.asarray(r.y[lo:hi + 1], float)
        sxy, sxx = float(np.sum((x - x.mean()) * (y - y.mean()))), float(np.sum((x - x.mean()) ** 2))
        s.eqn("E", _t(r"E = \frac{\sum_i (\varepsilon_i - \bar{\varepsilon})(\sigma_i - \bar{\sigma})}{\sum_i (\varepsilon_i - \bar{\varepsilon})^2}"
                      r" = \frac{@a@}{@b@}\,\mathrm{MPa} = @e@,\quad n = @n@", a=s.sg(sxy, 5), b=s.sg(sxx, 5), e=e, n=hi - lo + 1))
    else:
        s.eqn("E", _t(r"E = \frac{k\,L_0}{v} = \frac{@k@\,\mathrm{MPa/s}\cdot @L@\,\mathrm{mm}}{@v@\,\mathrm{mm/s}} = @e@",
                      k=s.sg(r.fit.k, 5), L=s.sg(r.l0, 4), v=s.sg(r.v_mm_s, 4), e=e))


def _iso(s: _Sheet, r) -> None:
    kv = r.kv
    rp = kv.get("Rp02")
    if rp:
        s.eqn("Rp02", _t(r"R_p = E\,(\varepsilon^* - \varepsilon_p) = @E@\,\mathrm{MPa}\cdot(@a@ - @b@) = @y@", E=s.sg(rp["E"], 5),
                         a=s.n(rp["strain"], 5), b=s.n(rp["offset"], 5), y=s.n(rp["y"], 0, "MPa")))
    rt = kv.get("Rt05")
    if rt:
        s.eqn("Rt05", _t(r"R_t = \sigma(\varepsilon_t = @e@) = @y@", e=s.n(rt["strain"], 5), y=s.n(rt["y"], 0, "MPa")))
    yp = kv.get("ReH_ReL")
    if yp:
        s.eqn("ReH", _t(r"R_{eH} = \sigma_{@i@} = @y@", i=yp["idx_h"], y=s.n(yp["ReH"], 0, "MPa")))
        s.eqn("ReL", _t(r"R_{eL} = \sigma_{@i@} = @y@", i=yp["idx_l"], y=s.n(yp["ReL"], 0, "MPa")))
    nv = kv.get("n_value")
    if nv:
        s.eqn("nhard", _t(r"\ln\sigma_w = @n@\,\ln\varepsilon_{w,\mathrm{pl}} + \ln(@K@\,\mathrm{MPa}),\quad N = @N@,\ "
                          r"@lo@\,\% \le \varepsilon_{w,\mathrm{pl}} \le @hi@\,\%,\ R^2 = @r@ \Rightarrow n = @n@",
                          n=s.n(nv["n"], 3), K=s.sg(nv["K"], 4), N=nv["points"], lo=s.sg(nv["lo_pct"], 3), hi=s.sg(nv["hi_pct"], 3),
                          r=s.n(nv["r2"], 4)))
    tm = kv.get("true_max")
    if tm:
        i = kv["max"]["idx"]
        e = s.n(float(r.strain[i]), 5)
        s.eqn("sigt", _t(r"\sigma_w = \sigma_{@i@}\,(1 + \varepsilon_{@i@}) = @y@\cdot(1 + @e@) = @v@", i=i, y=s.sg(float(r.y[i]), 5), e=e,
                         v=s.n(tm["stress"], 0, "MPa")))
        s.eqn("epst", _t(r"\varepsilon_w = 100\,\%\cdot\ln(1 + \varepsilon_{@i@}) = 100\,\%\cdot\ln(1 + @e@) = @v@\,\%", i=i, e=e,
                         v=s.n(tm["strain"] * 100, 2)))
    if kv.get("Z_pct") is not None:
        s.eqn("Z", _t(r"Z = \frac{A_0 - A_u}{A_0}\cdot 100\,\% = \frac{@a@ - @b@}{@a@}\cdot 100\,\% = @z@\,\%", a=s.sg(r.a0, 5),
                      b=s.sg(kv["Su_mm2"], 5), z=s.n(kv["Z_pct"], 1)))
    if kv.get("A_lu_pct") is not None:
        s.eqn("Alu", _t(r"A = \frac{L_u - L_0}{L_0}\cdot 100\,\% = \frac{@a@ - @b@}{@b@}\cdot 100\,\% = @z@\,\%", a=s.sg(r.config.lu_mm, 5),
                        b=s.sg(r.l0, 5), z=s.n(kv["A_lu_pct"], 1)))
    rv = kv.get("r_value")
    if rv:
        b = rf"\ln({s.sg(rv['b1'], 4)}/{s.sg(rv['b0'], 4)})"
        if rv.get("method") == "thickness":
            s.eqn("rval", _t(r"r = \frac{\ln(b_1/b_0)}{\ln(t_1/t_0)} = \frac{@b@}{\ln(@t1@/@t0@)} = @r@", b=b, t1=s.sg(rv["t1"], 4),
                             t0=s.sg(rv["t0"], 4), r=s.n(rv["r"], 2)))
        else:
            s.eqn("rval", _t(r"r = \frac{\ln(b_1/b_0)}{-\ln(l_1/l_0) - \ln(b_1/b_0)} = \frac{@b@}{-\ln(@l1@/@l0@) - @b@} = @r@", b=b,
                             l1=s.sg(r.config.r_length_mm, 4), l0=s.sg(r.l0, 4), r=s.n(rv["r"], 2)))


# ----------------------------------------------------------------------------- linear section
def _linear(s: _Sheet, r) -> None:
    fit, u, st = r.kv["fit"], r.unit, r.mode == "Spannung"
    Y, M = _symbols(r)
    lo, hi = r.fit.lo, r.fit.hi
    x, y = np.asarray(r.t[lo:hi + 1], float), np.asarray(r.y[lo:hi + 1], float)
    tb, yb = float(x.mean()), float(y.mean())
    sxy, sxx = float(np.sum((x - tb) * (y - yb))), float(np.sum((x - tb) ** 2))
    res = y - (r.fit.k * x + r.fit.q)
    sse, sst = float(np.sum(res ** 2)), float(np.sum((y - yb) ** 2))
    s.eqn("fitk", _t(r"k = \frac{\sum_i (t_i - \bar{t})(@Y@_i - \bar{@Y@})}{\sum_i (t_i - \bar{t})^2} = \frac{@a@}{@b@} = @k@,\quad n = @n@",
                     Y=Y, a=s.sg(sxy, 5), b=s.sg(sxx, 5), k=s.n(fit["k"], 3, f"{u}/s"), n=fit["n"]))
    s.eqn("fitq", _t(r"q = \bar{@Y@} - k\,\bar{t} = @y@ - @k@\cdot @t@ = @q@", Y=Y, y=s.sg(yb, 5), k=s.p(fit["k"], 3), t=s.sp(tb, 5),
                     q=s.n(fit["q"], 2, u)))
    if st:
        s.eqn("fitkN", _t(r"k_F = k\,A_0 = @k@\cdot @a@ = @r@", k=s.n(fit["k"], 3), a=s.n(r.a0, 4), r=s.n(fit["k_N_s"], 3, "N/s")))
        s.eqn("fitqN", _t(r"q_F = q\,A_0 = @q@\cdot @a@ = @r@", q=s.p(fit["q"], 2), a=s.n(r.a0, 4), r=s.n(fit["q_N"], 2, "N")))
    s.eqn("fitR2", _t(r"R^2 = 1 - \frac{\sum_i (@Y@_i - k\,t_i - q)^2}{\sum_i (@Y@_i - \bar{@Y@})^2} = 1 - \frac{@a@}{@b@} = @r@", Y=Y,
                      a=s.sg(sse, 4), b=s.sg(sst, 5), r=s.n(fit["r2"], 5)))
    s.kind("count", "fitn")
    s.eqn("fitfrom", _t(r"t_{\mathrm{fit},1} = t_{@i@} = @t@", i=lo, t=s.n(fit["t_von"], 1, "s")), r"t_{\mathrm{fit},1} = t_{i_{\mathrm{lo}}}")
    s.eqn("fitto", _t(r"t_{\mathrm{fit},2} = t_{@i@} = @t@", i=hi, t=s.n(fit["t_bis"], 1, "s")), r"t_{\mathrm{fit},2} = t_{i_{\mathrm{hi}}}")
    # Point of largest deviation. Residuals within rounding noise of the maximum count as ties and the first one wins:
    # on an (almost) exactly linear window every residual is ~1 ulp, and a plain argmax would pick a point that depends
    # on the BLAS/LAPACK build behind polyfit (v0.8.1 hotfix: golden bundle differed between machines).
    ares = np.abs(res)
    noise = 1e-9 * max(1.0, float(np.max(np.abs(y))))
    j = int(np.flatnonzero(ares >= float(ares.max()) - noise)[0])
    s.eqn("fitdev", _t(r"d_{\max} = \max_i |@Y@_i - (k\,t_i + q)| = |@y@ - (@k@\cdot @t@ + @q@)| = @d@", Y=Y, y=s.sg(float(y[j]), 5),
                       k=s.p(fit["k"], 3), t=s.sp(float(x[j]), 5), q=s.p(fit["q"], 2), d=s.n(fit["max_dev"], 2, u)))
    t0 = s.n(r.t0, 2, "s")
    if fit["k"] > 0:
        s.eqn("t0", _t(r"t_0 = -\frac{q}{k} = -\frac{@q@}{@k@} = @t@", q=s.p(fit["q"], 2), k=s.n(fit["k"], 3), t=t0))
    else:
        s.eqn("t0", _t(r"t_0 = t_{i=0} = @t@", t=t0), r"t_0 = t_{i=0}")
    rate = r.kv["rate_hz"]
    if math.isfinite(rate):
        s.eqn("fitwin", _t(r"n_{\mathrm{w}} = \max(2,\,\mathrm{round}(f_s\,t_{\mathrm{w}})) = \max(2,\,\mathrm{round}(@f@\cdot @w@)) = @n@",
                           f=s.sg(rate, 4), w=s.sg(r.config.slope_window_s, 3), n=r.window_points),
              r"n_{\mathrm{w}} = \max(2,\,\mathrm{round}(f_s\,t_{\mathrm{w}}))")
    else:
        s.kind("input", "fitwin")
    s.eqn("thrabs", _t(r"s_{f,\mathrm{abs}} = s_f\,@M@ = @a@\cdot @b@ = @c@", M=M, a=s.sg(r.config.yield_threshold, 3),
                       b=s.sg(float(r.y[r.imax]), 5), c=s.n(r.config.yield_threshold * float(r.y[r.imax]), 2, u)))


def _travel(s: _Sheet, r, key: str, sym: str, i: int) -> None:
    v = r.config.speed_mm_min / 60.0
    tt = float(r.t[i])
    s.eqn(key, _t(r"x_@s@ = v\,(t_@s@ - t_0) = @v@\,\mathrm{mm/s}\cdot(@t@ - @o@)\,\mathrm{s} = @x@", s=sym, v=s.sg(v, 4), t=s.sg(tt, 5),
                  o=s.sp(r.t0, 4), x=s.n(v * (tt - r.t0), 2, "mm")))


def _marks(s: _Sheet, r) -> None:
    kv, st, u = r.kv, r.mode == "Spannung", r.unit
    Y, M = _symbols(r)
    axes = C.curve_axes(r)
    y = kv.get("yield")
    if y:
        i = y["idx"]
        s.eqn("yieldt", _t(r"t_f = t_{@i@} = @t@", i=i, t=s.n(y["t"], 1, "s")))
        if "strain" in axes:
            s.eqn("yieldeps", _t(r"\varepsilon_f = 100\,\%\cdot\varepsilon_{@i@} = 100\,\%\cdot @e@ = @v@\,\%", i=i, e=s.n(float(r.strain[i]), 5),
                                 v=s.n(float(r.strain[i]) * 100.0, 2)))
        if "weg" in axes:
            _travel(s, r, "yieldx", "f", i)
    if "weg" in axes:
        i = kv["max"]["idx"]
        v = r.config.speed_mm_min / 60.0
        s.eqn("maxx", _t(r"x_{\max} = v\,(t_{\max} - t_0) = @v@\,\mathrm{mm/s}\cdot(@t@ - @o@)\,\mathrm{s} = @x@", v=s.sg(v, 4),
                         t=s.sg(float(r.t[i]), 5), o=s.sp(r.t0, 4), x=s.n(v * (float(r.t[i]) - r.t0), 2, "mm")))
    br, dr = kv.get("break"), kv.get("drop")
    if br:
        i = br["idx"]
        s.eqn("breakt", _t(r"t_B = t_{@i@} = @t@", i=i, t=s.n(br["t"], 1, "s")))
        s.eqn("breakF", _t(r"F_B = F_{@i@} = @v@", i=i, v=s.n(br["F"], 1, "N")))
        if "weg" in axes:
            _travel(s, r, "breakx", "B", i)
    if dr and br:
        m = kv["max"]
        s.eqn("dropabs", _t(r"\Delta @Y@ = @M@ - @Y@_B = @a@ - @b@ = @c@", Y=Y, M=M, a=s.sg(m["y"], 5), b=s.sp(br["y"], 5),
                            c=s.n(dr["abs"], 1, u)))
        if st:
            s.eqn("dropF", _t(r"\Delta F = F_{\max} - F_B = @a@ - @b@ = @c@", a=s.n(m["F"], 1), b=s.p(br["F"], 1), c=s.n(dr["abs_F"], 1, "N")))
        s.eqn("dropdur", _t(r"\Delta t_B = t_B - t_{\max} = @a@ - @b@ = @c@", a=s.n(br["t"], 1), b=s.p(m["t"], 1), c=s.n(dr["dauer"], 1, "s")))


# ----------------------------------------------------------------------------- hold time and plateau
def _hold(s: _Sheet, r) -> None:
    kv, st, u = r.kv, r.mode == "Spannung", r.unit
    Y, M = _symbols(r)
    h = kv["hold"]
    s.eqn("holdlim", _t(r"y_H = s_H\,@M@ = @a@\cdot @b@ = @c@", M=M, a=s.sg(h["schwelle"], 3), b=s.sg(kv["max"]["y"], 5),
                        c=s.n(h["grenze"], 1, u)))
    if h.get("von") is not None:
        s.eqn("holdfrom", _t(r"t_{i_0} = t_{@i@} = @t@", i=h["idx_von"], t=s.n(h["von"], 1, "s")), r"t_{i_0} = \min\{t_i : @Y@_j \ge y_H\ \forall j \in [i, i_{\max}]\}".replace("@Y@", Y))
        s.eqn("holdto", _t(r"t_{i_1} = t_{@i@} = @t@", i=h["idx_bis"], t=s.n(h["bis"], 1, "s")), r"t_{i_1} = \max\{t_i : @Y@_j \ge y_H\ \forall j \in [i_{\max}, i]\}".replace("@Y@", Y))
    s.kind("count", "holdsec")
    s.eqn("holdsum", _t(r"t_{H,\Sigma} = \sum_{j=1}^{@n@} \Delta t_j = @v@", n=h["abschnitte"], v=s.n(h["summe"], 1, "s")))
    idx = np.where(np.asarray(r.y) >= h["grenze"])[0]
    if len(idx):
        a, b = int(idx[0]), int(idx[-1])
        s.eqn("holdspan", _t(r"t_{H,\mathrm{span}} = t_{@b@} - t_{@a@} = @tb@ - @ta@ = @v@", a=a, b=b, tb=s.n(float(r.t[b]), 1),
                             ta=s.p(float(r.t[a]), 1), v=s.n(h["spanne"], 1, "s")))
    p = kv.get("plateau") or {}
    if p.get("mittel") is None:
        return
    mask = (r.t >= p["t_von"]) & (r.t <= p["t_bis"])
    n = int(mask.sum())
    sum_y = float(np.sum(r.y[mask]))
    s.eqn("plateau", _t(r"\bar{@Y@}_P = \frac{1}{n_P}\sum @Y@_i = \frac{@S@}{@n@} = @v@", Y=Y, S=s.sg(sum_y, 6), n=n, v=s.n(p["mittel"], 1, u)))
    if st and r.a0:
        s.eqn("plateauF", _t(r"\bar{F}_P = \bar{\sigma}_P\,A_0 = @a@\cdot @b@ = @c@", a=s.sg(p["mittel"], 5), b=s.n(r.a0, 4),
                             c=s.n(p["mittel"] * r.a0, 1, "N")))
    frac = s.n(PLATEAU_FRACTION, 1)
    s.eqn("plateaufrom", _t(r"t_P = t_r + @f@\,(t_{\max} - t_r) = @r@ + @f@\cdot(@m@ - @r@) = @v@", f=frac, r=s.sg(p["t_ref"], 4),
                            m=s.sg(p["t_bis"], 5), v=s.n(p["t_von"], 1, "s")))
    i = kv["max"]["idx"]
    s.eqn("plateauto", _t(r"t_{\max} = t_{@i@} = @v@", i=i, v=s.n(p["t_bis"], 1, "s")), r"t_{\max} = t_{i_{\max}}")


def _yield_table(s: _Sheet, r) -> None:
    Y, M = _symbols(r)
    u = r.unit
    ymax = r.kv["max"]["y"]
    for row in r.yield_table or []:
        i = row.get("idx")
        if i is None:
            continue
        pm = int(round(row["schwelle"] * 1000))
        dev = r.fit.k * float(r.t[i]) + r.fit.q - float(r.y[i])
        cond = _t(r"k\,t_i + q - @Y@_i = @d@ > @s@\cdot @m@ = @l@", Y=Y, d=s.sg(dev, 3), s=s.n(row["schwelle"], 3), m=s.sg(ymax, 5),
                  l=s.sg(row["schwelle"] * ymax, 3))
        s.eqn(f"yt{pm}-y", _t(r"\sigma_f = \sigma_{@i@} = @v@,\quad @c@", i=i, v=s.n(row["y"], 0, u), c=cond))
        if r.mode == "Spannung":
            s.eqn(f"yt{pm}-F", _t(r"F_f = F_{@i@} = @v@", i=i, v=s.n(row["F"], 1, "N")))
        else:
            s.eqn(f"yt{pm}-F", _t(r"F_f = F_{@i@} = @v@,\quad @c@", i=i, v=s.n(row["F"], 1, "N"), c=cond))
        s.eqn(f"yt{pm}-t", _t(r"t_f = t_{@i@} = @v@", i=i, v=s.n(row["t"], 1, "s")))


# ----------------------------------------------------------------------------- reference material
def _dev(s: _Sheet, key: str, sym: str, m, ref, nd_m: int, value) -> None:
    s.eqn(key, _t(r"@S@ = \frac{@a@ - @b@}{@b@}\cdot 100\,\% = @c@\,\%", S=sym, a=s.n(m, nd_m), b=s.n(ref, nd_m), c=s.n(value, 1)))


def _reference(s: _Sheet, r) -> None:
    ref, rc, kv = r.reference, r.ref_cmp or {}, r.kv
    if ref is None:
        return
    s.kind("literature", "refRm", "refRp", "refE", "refA")
    y = kv.get("yield")
    if ref.rp and rc.get("d_rp_pct") is not None:
        from_rp = str(rc.get("d_rp_basis") or "").startswith("Rp0,2")
        m = (kv.get("Rp02") or {}).get("y") if from_rp else (y or {}).get("y")
        if m is not None:
            _dev(s, "refdRp", r"\Delta R_p", m, ref.rp, 1, rc["d_rp_pct"])
    if ref.rp and y and r.mode == "Spannung":
        _dev(s, "refdy", r"\Delta\sigma_f", y["y"], ref.rp, 1, 100.0 * (y["y"] - ref.rp) / ref.rp)
    if r.e_schein_gpa is not None and ref.e_gpa:
        _dev(s, "refdE", r"\Delta E", r.e_schein_gpa, ref.e_gpa, 1, 100.0 * (r.e_schein_gpa - ref.e_gpa) / ref.e_gpa)
        s.eqn("refEratio", _t(r"\frac{E}{E_{\mathrm{ref}}} = \frac{@a@}{@b@} = @c@", a=s.n(r.e_schein_gpa, 1), b=s.n(ref.e_gpa, 1),
                              c=s.n(r.e_schein_gpa / ref.e_gpa, 2)), r"E/E_{\mathrm{ref}} = \frac{E}{E_{\mathrm{ref}}}")
    if rc.get("A_needed_mm2") is not None:
        s.eqn("refAneed", _t(r"A_{\mathrm{req}} = \frac{F_{\max}}{R_{m,\mathrm{ref}}} = \frac{@a@\,\mathrm{N}}{@b@\,\mathrm{MPa}} = @c@",
                             a=s.n(kv["max"]["F"], 1), b=s.n(ref.rm, 0), c=s.n(rc["A_needed_mm2"], 4, "mm²")))
        if rc.get("d_equiv_mm") is not None:
            s.eqn("refdeq", _t(r"d_{\mathrm{eq}} = \sqrt{\frac{4\,A_{\mathrm{req}}}{\pi}} = \sqrt{\frac{4\cdot @a@}{\pi}} = @c@",
                               a=s.n(rc["A_needed_mm2"], 4), c=s.n(rc["d_equiv_mm"], 2, "mm")))


# ----------------------------------------------------------------------------- load peaks
def _peaks(s: _Sheet, r) -> None:
    pk, st, u = r.kv["peaks"], r.mode == "Spannung", r.unit
    de = s.lang == "de"
    Y, M = _symbols(r)
    P, V = ("S", "T") if de else ("P", "V")
    pts = pk["list"]
    s.kind("count", "npk", "pkn")
    s.kind("input", "pkthr")
    s.eqn("pkdelta", _t(r"\Delta = \max(a_\Delta\,@M@,\ @f@\,\delta_{\mathrm{res}}) = \max(@a@\cdot @m@,\ @f@\cdot @d@) = @r@", M=M,
                        f=_dec(RESOLUTION_FACTOR, 0, s.lang), a=s.sg(pk["frac"], 3), m=s.sg(pk["ymax"], 5), d=s.sg(pk["resolution"], 3),
                        r=s.sg(pk["delta"], 4, u)))
    if st:
        s.eqn("pkdeltaF", _t(r"\Delta_F = \Delta\,A_0 = @a@\cdot @b@ = @c@", a=s.sg(pk["delta"], 4), b=s.n(r.a0, 4), c=s.n(pk["delta_F"], 2, "N")))
    for e, stem in ((pts[0], "first"), (pts[-1], "last")):
        idx = "1" if stem == "first" else "n"
        s.kind("measured", f"pkF{stem}", f"pkt{stem}")
        if st:
            sym = rf"\sigma_{{{P},{idx}}}"
            eq = rf"{sym} = F_{{{P},{idx}}}/A_0"
            s.eqn(f"pky{stem}", _t(r"@e@ = \frac{@F@}{@A@} = @v@", e=sym, F=s.n(e["F"], 1, "N"), A=s.n(r.a0, 4, "mm²"), v=s.n(e["y"], 1, u)), eq)
    for kk, stem, _noun, _end, _en, nd, unit, sym, _defn in _peak_metrics(r, de):
        have = [e for e in pts if e.get(kk) is not None]
        if not have:
            continue
        lo, hi = min(have, key=lambda e: e[kk]), max(have, key=lambda e: e[kk])
        s.eqn(f"pk{stem}min", _t(r"@s@_{\min} = \min_i @s@_i = @s@_{@n@} = @v@", s=sym, n=lo["nr"], v=s.n(lo[kk], nd, unit)))
        s.eqn(f"pk{stem}max", _t(r"@s@_{\max} = \max_i @s@_i = @s@_{@n@} = @v@", s=sym, n=hi["nr"], v=s.n(hi[kk], nd, unit)))
    work = [e["W_J"] for e in pts if e.get("W_J") is not None]
    if work:
        s.eqn("pkWsum", _t(r"W_\Sigma = \sum_{i=1}^{@n@} W_i = @v@", n=len(work), v=s.n(float(np.sum(work)), 3, "J")))
    _peak_fit(s, r)
    x_on = pk["x_kind"] != "time"
    ndrop = 2 if pk["delta"] < 1 else 1
    for e in pts[:MAX_ITEMS]:
        n = e["nr"]
        key = f"pk{n}-"
        s.kind("measured", key + "F", key + "Fv", key + "t", key + "tv")
        if st:
            for suffix, sub, fk, yk in (("y", P, "F", "y"), ("yv", V, "valley_F", "valley_y")):
                sym = rf"\sigma_{{{sub},{n}}}"
                eq = rf"{sym} = F_{{{sub},{n}}}/A_0"
                s.eqn(key + suffix, _t(r"@e@ = \frac{@F@}{@A@} = @v@", e=sym, F=s.n(e[fk], 1, "N"), A=s.n(r.a0, 4, "mm²"), v=s.n(e[yk], 1, u)), eq)
        if x_on:
            v = r.config.speed_mm_min / 60.0
            if pk["x_kind"] == "strain":
                s.eqn(key + "x", _t(r"x_{@n@} = 100\,\%\cdot\frac{v\,(t_{@P@,@n@} - t_0)}{L_0} = 100\,\%\cdot\frac{@v@\cdot(@t@ - @o@)}{@L@} = @x@", n=n, P=P,
                                    v=s.sg(v, 4), t=s.sg(e["t"], 5), o=s.sp(pk["x_origin"], 4), L=s.sg(r.l0, 4), x=s.n(e["x"], 2, pk["x_unit"])))
            else:
                s.eqn(key + "x", _t(r"x_{@n@} = v\,(t_{@P@,@n@} - t_0) = @v@\cdot(@t@ - @o@) = @x@", n=n, P=P, v=s.sg(v, 4), t=s.sg(e["t"], 5),
                                    o=s.sp(pk["x_origin"], 4), x=s.n(e["x"], 2, pk["x_unit"])))
        if st:
            s.eqn(key + "dropF", _t(r"\Delta F_{@n@} = F_{@P@,@n@} - F_{@V@,@n@} = @a@ - @b@ = @c@", n=n, P=P, V=V, a=s.n(e["F"], 1), b=s.p(e["valley_F"], 1),
                                    c=s.n(e["drop_F"], 1, "N")))
        s.eqn(key + "dur", _t(r"\tau_{@n@} = t_{@V@,@n@} - t_{@P@,@n@} = @a@ - @b@ = @c@", n=n, P=P, V=V, a=s.n(e["valley_t"], 1), b=s.p(e["t"], 1),
                              c=s.n(e["dauer"], 1, "s")))
        if e.get("ratio") is not None:
            prev = pts[n - 2]
            s.eqn(key + "ratio", _t(r"\rho_{@n@} = \frac{F_{@P@,@n@}}{F_{@P@,@p@}} = \frac{@a@}{@b@} = @c@", n=n, p=n - 1, P=P, a=s.n(e["F"], 1),
                                    b=s.n(prev["F"], 1), c=s.n(e["ratio"], 3)))
            s.eqn(key + "decl", _t(r"D_{@p@,@n@} = \frac{F_{@P@,@p@} - F_{@P@,@n@}}{F_{@P@,@p@}}\cdot 100\,\% = \frac{@b@ - @a@}{@b@}\cdot 100\,\% = @c@\,\%",
                                   n=n, p=n - 1, P=P, a=s.n(e["F"], 1), b=s.n(prev["F"], 1), c=s.n((1.0 - e["ratio"]) * 100.0, 1)))
        if e.get("k_N_s") is not None:
            s.eqn(key + "k", _t(r"k_{@n@} = \left.\frac{\mathrm{d}F}{\mathrm{d}t}\right|_{\mathrm{LSQ}} = @k@,\quad n_{\mathrm{Fit}} = @m@", n=n, k=s.n(e["k_N_s"], 3, "N/s"),
                                m=e["k_points"]))
        if e.get("k_N_mm") is not None:
            s.eqn(key + "kmm", _t(r"k_{L,@n@} = \frac{k_{@n@}}{v} = \frac{@k@\,\mathrm{N/s}}{@v@\,\mathrm{mm/s}} = @r@", n=n, k=s.n(e["k_N_s"], 3),
                                  v=s.sg(r.config.speed_mm_min / 60.0, 4), r=s.n(e["k_N_mm"], 2, "N/mm")))
        if e.get("W_J") is not None:
            s.eqn(key + "W", _t(r"W_{@n@} = \frac{1}{1000}\int_{L_{@V@,@p@}}^{L_{@V@,@n@}} F\,\mathrm{d}L = \frac{@S@\,\mathrm{N\,mm}}{1000} = @w@", n=n, p=n - 1, V=V,
                                S=s.sg(e["W_J"] * 1000.0, 5), w=s.n(e["W_J"], 4, "J")))


def _peak_fit(s: _Sheet, r) -> None:
    pk, st = r.kv["peaks"], r.mode == "Spannung"
    fit = pk.get("fit") or {}
    if fit.get("reason"):
        return
    used = [e for e in pk["list"] if not e.get("excluded")]
    ys = np.asarray([e["y"] for e in used], float)
    sst = float(np.sum((ys - ys.mean()) ** 2)) if len(ys) else 0.0
    q = _dec(0.975, 3, s.lang)
    sse_txt = []
    for m, tag in (("line", "L"), ("exp", "E")):
        d = fit.get(m)
        if not (d and d.get("ok")):
            continue
        a, b = s.sg(d["a"], 4), s.sp(d["b"], 4)
        model = rf"y = {a} + {b}\,x" if m == "line" else rf"y = {a}\,\mathrm{{e}}^{{{b} x}}"
        for p in ("a", "b"):
            unit = d[p + "_unit"] or ""
            s.eqn(f"pk{tag}{p}", _t(r"@m@,\ n = @n@ \Rightarrow @p@ = @v@", m=model, n=d["n"], p=p, v=s.sg(d[p], 4, unit)))
            u = d[p + "_u"]
            if u is None:                                # no uncertainty from the fit: these values do not exist either
                continue
            nd = _sig_nd(u, 2)
            s.eqn(f"pk{tag}{p}u", _t(r"u(@p@) = \sqrt{C_{@p@@p@}} = \sqrt{@c@} = @v@", p=p, c=s.sg(float(u) ** 2, 3), v=s.n(u, nd, unit)))
            if d.get("t95") is not None and d.get(p + "_ci") is not None:
                s.eqn(f"pk{tag}{p}ci", _t(r"U_{95}(@p@) = t_{@q@,\,n-2}\,u(@p@) = @t@\cdot @u@ = @v@", p=p, q=q, t=s.n(d["t95"], 3),
                                          u=s.n(u, nd), v=s.n(d[p + "_ci"], nd, unit)))
        s.eqn(f"pk{tag}R2", _t(r"R^2 = 1 - \frac{\sum_i (y_i - \hat{y}_i)^2}{\sum_i (y_i - \bar{y})^2} = 1 - \frac{@a@}{@b@} = @c@", a=s.sg(d["sse"], 4),
                               b=s.sg(sst, 5), c=s.n(d["r2"], 4)))
        s.eqn(f"pk{tag}SSE", _t(r"\mathrm{SSE} = \sum_{i=1}^{@n@} (y_i - \hat{y}_i)^2 = @v@", n=d["n"], v=s.n(d["sse"], _sig_nd(d["sse"], 4), f"{r.unit}²")))
        if d.get("dof") is not None:
            s.eqn(f"pk{tag}dof", _t(r"\nu = n - 2 = @n@ - 2 = @v@", n=d["n"], v=d["dof"]))
            if d.get("t95") is not None:
                s.eqn(f"pk{tag}t", _t(r"t_{@q@,\,\nu} = Q_t(@q@;\,\nu = @v@) = @t@", q=q, v=d["dof"], t=s.n(d["t95"], 3)),
                      _t(r"t_{@q@,\,\nu} = Q_t(@q@;\,\nu)", q=q))
        if st and r.a0:
            aF = d["a"] * r.a0
            s.eqn(f"pk{tag}aF", _t(r"a_{@t@,F} = a_@t@\,A_0 = @a@\cdot @A@ = @v@", t=tag, a=s.sp(d["a"], 4), A=s.n(r.a0, 4), v=s.n(aF, _sig_nd(aF, 4), "N")))
            if m == "line":
                bF = d["b"] * r.a0
                s.eqn(f"pk{tag}bF", _t(r"b_{@t@,F} = b_@t@\,A_0 = @b@\cdot @A@ = @v@", t=tag, b=s.sp(d["b"], 4), A=s.n(r.a0, 4),
                                       v=s.n(bF, _sig_nd(bF, 4), f"N/{d.get('x_unit') or pk['x_unit']}")))
        sse_txt.append(_t(r"\mathrm{SSE}_@t@ = @v@", t=tag, v=s.sg(d["sse"], 4)))
    if fit.get("best") and sse_txt:
        name = {"line": ("Gerade", "line"), "exp": ("Exponentialfunktion", "exponential")}[fit["best"]][0 if s.lang == "de" else 1]
        s.eqn("pkbest", ",\\ ".join(sse_txt) + rf" \Rightarrow \mathrm{{{name}}}", r"\mathrm{Modell} = \arg\min_m \mathrm{SSE}_m" if s.lang == "de"
              else r"\mathrm{model} = \arg\min_m \mathrm{SSE}_m")


# ----------------------------------------------------------------------------- series, uncertainty, own equations
def describe_series(b, rows: list, lang: str) -> None:
    """The series statistics of the comparison report."""
    from labcalc.stats import t_crit
    s = _Sheet(b, lang)
    q975 = _dec(0.975, 3, lang)
    for x in rows:
        kk, nd, unit, n = f"serie-{x['key']}", x["digits"], x["unit"], x["n"]
        s.kind("count", f"{kk}-n")
        if x.get("mean") is None:
            continue
        s.eqn(f"{kk}-mean", _t(r"\bar{x} = \frac{1}{n}\sum_{j=1}^{n} x_j = \frac{@S@}{@n@} = @m@", S=s.sg(x["mean"] * n, 6), n=n, m=s.n(x["mean"], nd, unit)))
        if x.get("s") is not None:
            s.eqn(f"{kk}-s", _t(r"s = \sqrt{\frac{1}{n-1}\sum_{j=1}^{n} (x_j - \bar{x})^2} = \sqrt{\frac{@a@}{@n@}} = @v@", a=s.sg(x["s"] ** 2 * (n - 1), 4), n=n - 1,
                                v=s.n(x["s"], nd + 1, unit)))
        if x.get("cv") is not None:
            s.eqn(f"{kk}-cv", _t(r"\mathrm{CV} = \frac{s}{|\bar{x}|}\cdot 100\,\% = \frac{@a@}{@b@}\cdot 100\,\% = @c@\,\%", a=s.n(x["s"], nd + 1),
                                 b=s.n(abs(x["mean"]), nd), c=s.n(x["cv"], 1)))
        s.eqn(f"{kk}-vmin", _t(r"x_{\min} = \min_j x_j = @v@", v=s.n(x["min"], nd, unit)))
        s.eqn(f"{kk}-vmax", _t(r"x_{\max} = \max_j x_j = @v@", v=s.n(x["max"], nd, unit)))
        if x.get("ci") is not None and n >= 2:
            s.eqn(f"{kk}-ci", _t(r"U_{95} = t_{@q@,\,n-1}\,\frac{s}{\sqrt{n}} = @t@\cdot\frac{@s@}{\sqrt{@n@}} = @v@", q=q975, t=s.n(t_crit(0.95, n - 1), 3),
                                 s=s.n(x["s"], nd + 1), n=n, v=s.n(x["ci"], nd + 1, unit)))
    s.flush()


def describe_unc(b, results, lang: str, prefix: str = "") -> None:
    """The values <name>-pm, -U and -u that labcalc.uncertainty.to_report wrote for these results."""
    from labcalc import uncertainty as UN
    s = _Sheet(b, lang)

    def loc(t) -> str:
        return str(t).replace(".", "{,}") if lang == "de" else str(t)
    for x in results or []:
        if not x or x.get("error") or x.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", f"{prefix}{x.get('name') or 'y'}").strip("-") or "y"
        unit, m = x.get("unit") or "", x["method"]
        ut = unit_tex(unit)
        if x.get("u") is not None:
            cu = [float(row["cu"]) for row in x.get("budget") or [] if row.get("cu") is not None]
            us = loc(UN.round_pm(x["value"], x["u"])[1])
            if m in ("gum", "gauss", "worst") and 0 < len(cu) <= 6 and math.isclose(math.sqrt(sum(c * c for c in cu)), x["u"], rel_tol=0.01):
                inner = " + ".join(s.sg(c, 3) + "^2" for c in cu)
                s.eqn(f"{key}-u", _t(r"u_c = \sqrt{\sum_i (c_i\,u_i)^2} = \sqrt{@i@} = @v@", i=inner, v=us + ut), r"u_c = \sqrt{\sum_i (c_i\,u_i)^2}")
            elif m == "mc":
                s.eqn(f"{key}-u", _t(r"u = s(y^{(r)}) = @v@", v=us + ut), r"u = s(y^{(r)})")
            else:
                s.eqn(f"{key}-u", _t(r"u_c = \sqrt{\sum_i (c_i\,u_i)^2} = @v@", v=us + ut), r"u_c = \sqrt{\sum_i (c_i\,u_i)^2}")
        if m in ("gum", "gauss"):
            ys, Us, _ = UN.round_pm(x["value"], x["U"])
            k = s.sg(x["k"], 3)
            uu = s.sg(x["u"], 3)
            s.eqn(f"{key}-pm", _t(r"y = \hat{y} \pm k\,u_c = @y@ \pm @k@\cdot @u@ = @y@ \pm @U@@ut@", y=loc(ys), k=k, u=uu, U=loc(Us), ut=ut),
                  r"y = \hat{y} \pm U,\quad U = k\,u_c")
            s.eqn(f"{key}-U", _t(r"U = k\,u_c = @k@\cdot @u@ = @U@@ut@", k=k, u=uu, U=loc(Us), ut=ut), r"U = k\,u_c")
        else:
            lo, hi = s.sg(x["lo"], 4), s.sg(x["hi"], 4)
            if m == "mc":
                p = s.n(100.0 * (x.get("p") or 0.95), 0)
                s.eqn(f"{key}-pm", _t(r"y \in [Q_{\mathrm{lo}};\,Q_{\mathrm{hi}}] = [@a@;\,@b@]@ut@\ (@p@\,\%)", a=lo, b=hi, ut=ut, p=p),
                      r"y \in [Q_{\mathrm{lo}};\,Q_{\mathrm{hi}}]")
            else:
                s.eqn(f"{key}-pm", _t(r"y \in [y_{\min};\,y_{\max}] = [@a@;\,@b@]@ut@", a=lo, b=hi, ut=ut), r"y \in [y_{\min};\,y_{\max}]")
    s.flush()


def describe_equations(b, results: list, variables: dict, lang: str) -> None:
    """Own equations: the formula as written, its result and the numbers of the names it uses."""
    from labcalc import formulas as Fm
    s = _Sheet(b, lang)
    known = {}
    for name, v in (variables or {}).items():
        val = v.get("value") if isinstance(v, dict) else v
        if isinstance(val, (int, float)) and math.isfinite(float(val)):
            known[name] = float(val)
    for x in results or []:
        if x.get("value") is None or not x.get("tex"):
            continue
        used = [t for t in dict.fromkeys(Fm._TOKEN.findall(x.get("expr") or "")) if t in known]
        given = r",\ ".join(f"{Fm.R.sym_tex(t)} = {s.sg(known[t], 4)}" for t in used[:6])
        tex = f"{x['tex']} = {x.get('tex_value') or s.sg(x['value'], 4)}"
        s.eqn(f"eq-{Fm._key(x['sym'])}", tex + (rf",\quad {given}" if given else ""))
        known[x["sym"]] = float(x["value"])
    s.flush()
    describe_unc(b, [dict(x["unc"], name=f"eq-{Fm._key(x['sym'])}") for x in results or [] if isinstance(x.get("unc"), dict)], lang)
