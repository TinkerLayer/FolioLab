"""Berichtswerte des FTIR-Moduls: was Abbildungen, Legenden, Tabellen und Ergebnisfelder zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie die Abbildungen (peaks.find, peaks.integrate, fit.fit_bands,
quality.assess, search). Bestehende Werte behalten Schlüssel und Text und bekommen nur Gruppe, Symbol, Gleichung und die
genaue Zahl. Die Gleichungen geben wieder, was der Code rechnet.
"""
from __future__ import annotations

import math
import re

import numpy as np
from labbundle import distinct_names, tex_escape

from . import peaks as PK
from . import quality as QA

MAX_ITEMS = 30                                   # einzelne Banden, Anpassungen, Bereiche
CM = "cm⁻¹"
NU = r"\tilde\nu"

GROUPS = {
    "banden": ("Banden", "Bands"),
    "liste": ("Einzelne Banden (erste 30)", "Individual bands (first 30)"),
    "flaechen": ("Bandenflächen", "Band areas"),
    "verhaeltnis": ("Bandenverhältnisse", "Band ratios"),
    "anpassung": ("Bandenanpassung", "Band fit"),
    "qualitaet": ("Signalqualität", "Signal quality"),
    "gruppen": ("Funktionelle Gruppen", "Functional groups"),
    "suche": ("Bibliothekssuche", "Library search"),
    "mischung": ("Mischungsanalyse", "Mixture analysis"),
}

S_BANDS = ["banden"]
S_AREAS = ["flaechen"]
S_FIT = ["anpassung"]
S_NOISE = ["rauschen"]
S_GROUPS = ["banden", "rauschen"]
S_SEARCH = ["suche"]
S_MIX = ["mischung"]

_R2 = r"R^2 = 1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i (y_i-\bar y)^2}"


def _ok(v) -> bool:
    try:
        return v is not None and math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _dec(v, sig: int = 3) -> int:
    """Nachkommastellen für sig geltende Ziffern (kleine Absorbanzen, Rauschen)."""
    if not _ok(v) or float(v) == 0:
        return sig
    return min(8, max(0, sig - 1 - int(math.floor(math.log10(abs(float(v)))))))


def _par(s: str) -> str:
    """Negative Zahl in einer Gleichung in Klammern."""
    return f"({s})" if s.startswith("-") else s


def _sb(sym: str, sub: str) -> str:
    """Index an ein Symbol, das schon einen Index haben kann (A_R): sonst wäre es in LaTeX ein doppelter Index."""
    return ("{" + sym + "}" if "_" in sym else sym) + "_" + sub


class _Cat:
    """Schreibt Werte eines Spektrums: Schlüssel mit Präfix, Gruppe in der Sprache des Berichts."""

    def __init__(self, b, lang: str, prefix: str, name: str):
        self.b, self.lang, self.de = b, lang, lang == "de"
        self.k = (prefix + "-") if prefix else ""
        self.head = f"{name}: " if prefix else ""        # im Vergleich: „<Spektrum>: <Gruppe>“
        self._n, self._keys = -1, set()

    def group(self, gid: str) -> str:
        return self.head + GROUPS[gid][0 if self.de else 1]

    def has(self, key: str) -> bool:
        """Gibt es den Schlüssel schon? Ein bestehender Wert gewinnt und bleibt, wie er ist."""
        if len(self.b.values) != self._n:
            self._n, self._keys = len(self.b.values), {v["key"] for v in self.b.values}
        return key in self._keys

    def n(self, v, nd: int = 3) -> str:
        """Zahl in einer Gleichung (Mathematikmodus)."""
        s = f"{float(v):.{nd}f}"
        if s.startswith("-") and not s.strip("-0."):
            s = s[1:]
        return s.replace(".", "{,}") if self.de else s

    def d(self, text: str) -> str:
        """Feste Dezimalzahl einer Gleichung im Format der Sprache."""
        return text.replace(".", "{,}") if self.de else text

    def g(self, v, sig: int = 4) -> str:
        """Zahl mit sig geltenden Ziffern; sehr kleine und sehr grosse als Zehnerpotenz."""
        v = float(v)
        if v == 0:
            return "0"
        ex = int(math.floor(math.log10(abs(v))))
        if -4 <= ex < 6:
            return self.n(v, max(0, sig - 1 - ex))
        m, e = f"{v:.{sig - 1}e}".split("e")
        return f"{self.d(m)}\\cdot 10^{{{int(e)}}}"

    def info(self, gid, sym="", eq="", eqn="", kind="") -> dict:
        out = {"group": self.group(gid)}
        for name, val in (("sym", sym), ("eq", eq), ("eqn", eqn), ("kind", kind)):
            if val:
                out[name] = val
        return out

    def add(self, key, de, en, value, nd, gid, steps, unit="", sym="", eq="", eqn="", kind="") -> bool:
        if self.has(self.k + key):
            return False
        return self.b.add_value(self.k + key, de if self.de else en, value, nd, unit, needs=steps,
                                **self.info(gid, sym, eq, eqn, kind))

    def text(self, key, de, en, shown, gid, steps, kind="") -> None:
        full = self.k + key
        if self.has(full):
            return
        self.b.add_values([(full, de if self.de else en, tex_escape(shown), str(shown))], needs={full: steps})
        self.b.describe_values({full: self.info(gid, kind=kind)})

    def describe(self, key, gid, num=None, unit="", sym="", eq="", eqn="", kind="") -> None:
        d = self.info(gid, sym, eq, eqn, kind)
        if num is not None:
            d["num"] = num
        if unit:
            d["unit"] = unit
        self.b.describe_values({self.k + key: d})


def _curve_symbol(sp) -> str:
    """Kurve, auf der Flächen und Breiten gerechnet werden: T und R werden vorher umgerechnet (peaks.AREA_BASIS)."""
    return {"T": "A", "R": r"A_\mathrm{R}"}.get(sp.yunit, "y")


def _peak_eqns(c: _Cat, a, p: dict, top_prom: float, y_nd: int, prom_nd: int) -> dict:
    """Die Gleichungen einer Bande mit ihren Zahlen. Die Stützpunkte kommen aus peaks.find (a.peak_trace); eine Breite wird
    nur eingesetzt, wenn peaks._shape damit genau den gespeicherten Wert ergibt."""
    sp = a.sp
    valley = sp.yunit in ("T", "R")
    res_x, res_y = c.n(p["x"], 1), c.n(p["y"], y_nd)
    out = {"pos": NU + r"_\mathrm{p} = " + res_x, "y": r"y_\mathrm{p} = " + res_y, "prom": "P = " + c.n(p["prom"], prom_nd)}
    if _ok(p.get("fwhm")):
        out["fwhm"] = "w = " + c.n(p["fwhm"], 1)
    if _ok(p.get("rel")) and top_prom:
        out["rel"] = (r"I_\mathrm{rel} = 100\cdot\frac{" + c.g(p["prom"]) + "}{" + c.g(top_prom) + "} = "
                      + c.n(100 * float(p["rel"]), 1))
    tr = (getattr(a, "peak_trace", None) or {}).get(p["x"])
    if tr is None:
        return out
    i, li, ri = tr
    x, y = np.asarray(sp.x, float), np.asarray(sp.y, float)
    sign = -1.0 if valley else 1.0
    out["pos"] = NU + r"_\mathrm{p} = " + NU + "_i = " + res_x           # ohne Parabel: der Messpunkt selbst
    out["y"] = r"y_\mathrm{p} = y_i = " + res_y
    if 0 < i < len(x) - 1:
        y0, y1, y2 = float(y[i - 1]), float(y[i]), float(y[i + 1])
        den = y0 - 2 * y1 + y2
        if sign * den < 0 and abs(0.5 * (y0 - y2) / den) <= 1:           # wie peaks._shape
            nd = max(_dec(y1, 4), _dec(y0 - y2, 3), _dec(den, 3))
            s0, s1, s2 = c.n(y0, nd), c.n(y1, nd), c.n(y2, nd)
            d_txt = f"{s0}-{_par(s2)}"
            den_txt = f"2\\,({s0}-2\\cdot {_par(s1)}+{_par(s2)})"
            out["pos"] = (NU + r"_\mathrm{p} = " + c.n(x[i], 2) + r" + \frac{" + d_txt + "}{" + den_txt + r"}\cdot\frac{"
                          + c.n(x[i + 1], 2) + "-" + c.n(x[i - 1], 2) + "}{2} = " + res_x)
            out["y"] = (r"y_\mathrm{p} = " + s1 + r" - \frac{(" + d_txt + ")^2}{" + f"8\\,({s0}-2\\cdot {_par(s1)}+{_par(s2)})"
                        + "} = " + res_y)
    yl, yi, yr = c.n(y[li], prom_nd), c.n(y[i], prom_nd), c.n(y[ri], prom_nd)
    if valley:
        out["prom"] = rf"P = \min({yl},\,{yr}) - {_par(yi)} = " + c.n(p["prom"], prom_nd)
    else:
        out["prom"] = rf"P = {yi} - \max({yl},\,{yr}) = " + c.n(p["prom"], prom_nd)
    if _ok(p.get("fwhm")):
        ya = PK._absorb(y, sp.yunit)
        curve = ya if ya is not None else y
        prom_c = float(curve[i] - max(curve[li], curve[ri])) if valley else float(p["prom"])
        sh = PK._shape(x, curve, i, li, ri, prom_c)
        if abs(sh["fwhm"] - float(p["fwhm"])) <= 1e-9:
            ys = _curve_symbol(sp)
            nd = max(3, _dec(prom_c, 3))
            out["fwhm"] = (ys + "(" + NU + r"_\mathrm{l,r}) = " + c.n(curve[i], nd) + " - " + _par(c.n(prom_c, nd)) + "/2 = "
                           + c.n(sh["level"], nd) + r":\quad w = " + c.n(sh["xr"], 2) + " - " + c.n(sh["xl"], 2) + " = "
                           + c.n(p["fwhm"], 1))
    return out


def _bands(c: _Cat, a) -> None:
    peaks = a.peaks
    if not peaks:
        return
    sp = a.sp
    valley = sp.yunit in ("T", "R")
    top = max(peaks, key=lambda p: p["prom"])
    k_top = next(i for i, p in enumerate(peaks, 1) if p is top)
    c.describe("npeaks", "banden", num=len(peaks), sym="n", kind="count")
    c.describe("peak1", "banden", num=top["x"], unit=CM, sym=NU + r"_{\max}",
               eq=NU + r"_{\max} = " + NU + r"_k,\quad k = \arg\max_i P_i",
               eqn=f"P_{{{k_top}}} = \\max_i P_i = {c.g(top['prom'])},\\quad {NU}_{{\\max}} = {NU}_{{{k_top}}} = {c.n(top['x'], 0)}")
    widths = [float(p["fwhm"]) for p in peaks if _ok(p.get("fwhm"))]
    if widths:
        c.add("pk-fwhm-mean", "Mittlere Halbwertsbreite", "Mean band width (FWHM)", float(np.mean(widths)), 1, "banden", S_BANDS,
              unit=CM, sym=r"\overline{w}", eq=r"\overline{w} = \frac{1}{n}\sum_{i=1}^{n} w_i",
              eqn=r"\overline{w} = \frac{" + c.n(sum(widths), 1) + "}{" + str(len(widths)) + "} = " + c.n(np.mean(widths), 1))
    eq_pos = (NU + r"_\mathrm{p} = " + NU + r"_i + \frac{y_{i-1}-y_{i+1}}{2\,(y_{i-1}-2y_i+y_{i+1})}\cdot\frac{"
              + NU + "_{i+1}-" + NU + "_{i-1}}{2}")
    eq_y = r"y_\mathrm{p} = y_i - \frac{(y_{i-1}-y_{i+1})^2}{8\,(y_{i-1}-2y_i+y_{i+1})}"
    eq_prom = (r"P = \min(y_\mathrm{l},y_\mathrm{r}) - y_i" if valley else r"P = y_i - \max(y_\mathrm{l},y_\mathrm{r})")
    ys = _curve_symbol(sp)
    prom_w = r"P_A" if valley else "P"
    eq_w = (r"w = " + NU + r"_\mathrm{r} - " + NU + r"_\mathrm{l},\quad " + ys + "(" + NU + r"_\mathrm{l,r}) = " + _sb(ys, "i") + " - " + prom_w + "/2")
    eq_rel = r"I_\mathrm{rel} = 100\,\frac{P}{\max_j P_j}"
    y_unit = "%" if valley else ""
    y_nd = 1 if valley else 3
    top_prom = max(p["prom"] for p in peaks)
    for i, p in enumerate(peaks[:MAX_ITEMS], 1):
        prom_nd = max(y_nd, _dec(p.get("prom")))
        en = _peak_eqns(c, a, p, top_prom, y_nd, prom_nd)
        c.add(f"pk{i}-pos", f"Bande {i}: Lage", f"Band {i}: position", p.get("x"), 1, "liste", S_BANDS, unit=CM,
              sym=NU + r"_\mathrm{p}", eq=eq_pos, eqn=en["pos"])
        c.add(f"pk{i}-y", f"Bande {i}: Intensität", f"Band {i}: intensity", p.get("y"), y_nd, "liste", S_BANDS, unit=y_unit,
              sym=r"y_\mathrm{p}", eq=eq_y, eqn=en["y"])
        c.add(f"pk{i}-fwhm", f"Bande {i}: Halbwertsbreite", f"Band {i}: FWHM", p.get("fwhm"), 1, "liste", S_BANDS, unit=CM,
              sym="w", eq=eq_w, eqn=en.get("fwhm", ""))
        c.add(f"pk{i}-prom", f"Bande {i}: Prominenz", f"Band {i}: prominence", p.get("prom"), prom_nd,
              "liste", S_BANDS, unit=y_unit, sym="P", eq=eq_prom, eqn=en["prom"])
        if _ok(p.get("rel")):
            c.add(f"pk{i}-rel", f"Bande {i}: relative Intensität", f"Band {i}: relative intensity", 100 * float(p["rel"]), 1,
                  "liste", S_BANDS, unit="%", sym=r"I_\mathrm{rel}", eq=eq_rel, eqn=en.get("rel", ""))


def _band_nums(a, r: dict, linear: bool) -> dict | None:
    """Die Stützwerte eines Bereichs wie in peaks.integrate; None, wenn sie dessen Höhe und Lage nicht genau ergeben."""
    y = getattr(a.sp, "y", None)
    if y is None or not _ok(r.get("height")) or not _ok(r.get("pos")):
        return None
    x = np.asarray(a.sp.x, float)
    m = (x >= r["lo"]) & (x <= r["hi"])
    if m.sum() < 3:
        return None
    ya = PK._absorb(y, a.sp.yunit)
    ys, xs = (ya if ya is not None else np.asarray(y, float))[m], x[m]
    base = np.interp(xs, [xs[0], xs[-1]], [ys[0], ys[-1]]) if linear else np.zeros_like(xs)
    d = ys - base
    k = int(np.argmax(d))
    if abs(float(d[k]) - float(r["height"])) > 1e-9 or abs(float(xs[k]) - float(r["pos"])) > 1e-9:
        return None
    return {"n": int(m.sum()), "x1": float(xs[0]), "x2": float(xs[-1]), "y1": float(ys[0]), "y2": float(ys[-1]),
            "yh": float(ys[k]), "bh": float(base[k])}


def _regions(c: _Cat, a) -> None:
    if not a.bands:
        return
    ys = _curve_symbol(a.sp)
    y1, y2, yb = _sb(ys, "1"), _sb(ys, "2"), _sb(ys, r"\mathrm{b}")
    specs = a.state.get("bands") or []
    for i, r in enumerate(a.bands, 1):
        spec = specs[i - 1] if i <= len(specs) and isinstance(specs[i - 1], dict) else {}
        linear = spec.get("base", "linear") == "linear"
        d = f"({ys}-{yb})" if linear else ys
        base = ((r",\quad " + yb + " = " + y1 + " + \\frac{" + y2 + "-" + y1 + "}{" + NU + "_2-" + NU + "_1}\\,("
                 + NU + "-" + NU + "_1)") if linear else "")
        eq_a = r"F = \int_{" + NU + "_1}^{" + NU + "_2} " + d + r"\,\mathrm{d}" + NU + base
        eq_h = "H = \\max_{" + NU + "} " + d + base
        eq_p = NU + r"_H = \arg\max_{" + NU + "} " + d + base
        nums = _band_nums(a, r, linear) if r.get("area") is not None else None
        eqn_a = eqn_h = eqn_p = ""
        if _ok(r.get("area")):
            eqn_a = "F = " + c.n(r["area"], 3)
        if _ok(r.get("height")):
            eqn_h = "H = " + c.n(r["height"], 3)
        if _ok(r.get("pos")):
            eqn_p = NU + "_H = " + c.n(r["pos"], 1)
        if nums:
            nd = max(3, _dec(nums["yh"], 4))
            ends = (f"{y1} = {c.n(nums['y1'], nd)},\\ {y2} = {c.n(nums['y2'], nd)},\\ " if linear else "") + f"n = {nums['n']}:\\quad "
            eqn_a = (ends + r"F = \int_{" + c.n(nums["x1"], 1) + "}^{" + c.n(nums["x2"], 1) + "} " + d + r"\,\mathrm{d}" + NU
                     + " = " + c.n(r["area"], 3))
            if linear:
                eqn_h = "H = " + c.n(nums["yh"], nd) + " - " + _par(c.n(nums["bh"], nd)) + " = " + c.n(r["height"], 3)
            else:
                eqn_h = "H = " + ys + "(" + NU + "_H) = " + c.n(r["height"], 3)
            eqn_p = "H = " + c.n(r["height"], 3) + r":\quad " + NU + "_H = " + c.n(r["pos"], 1)
        c.describe(f"band{i}", "flaechen", num=r.get("area"), sym="F", eq=eq_a, eqn=eqn_a)
        if i > MAX_ITEMS:
            continue
        name = " ".join(str(r.get("name", "")).split())
        name_t = tex_escape(name)
        if r.get("area") is None:
            continue
        c.add(f"band{i}-height", f"{name_t}: Höhe", f"{name_t}: height", r.get("height"), 3, "flaechen", S_AREAS, sym="H", eq=eq_h,
              eqn=eqn_h)
        c.add(f"band{i}-pos", f"{name_t}: Lage des Maximums", f"{name_t}: position of the maximum", r.get("pos"), 1, "flaechen",
              S_AREAS, unit=CM, sym=NU + "_H", eq=eq_p, eqn=eqn_p)
        c.add(f"band{i}-lo", f"{name_t}: untere Grenze", f"{name_t}: lower limit", r.get("lo"), 0, "flaechen", S_AREAS, unit=CM,
              sym=NU + "_1", kind="input")
        c.add(f"band{i}-hi", f"{name_t}: obere Grenze", f"{name_t}: upper limit", r.get("hi"), 0, "flaechen", S_AREAS, unit=CM,
              sym=NU + "_2", kind="input")


def _ratios(c: _Cat, a) -> None:
    index = {r["name"]: i for i, r in enumerate(a.bands, 1)}        # wie analysis.run: der letzte Bereich dieses Namens
    for i, r in enumerate(a.ratios, 1):
        if r.get("value") is None:
            continue
        n, d = index.get(r.get("num")), index.get(r.get("den"))
        if n is None or d is None:
            c.describe(f"ratio{i}", "verhaeltnis", num=r["value"], sym=f"R_{{{i}}}")
            continue
        field, sym = ("area", "F") if r.get("kind", "area") == "area" else ("height", "H")
        nv, dv = a.bands[n - 1].get(field), a.bands[d - 1].get(field)
        eq = f"R_{{{i}}} = {sym}_{{{n}}}/{sym}_{{{d}}}"
        eqn = ""
        if _ok(nv) and _ok(dv):
            nd = max(_dec(nv, 4), _dec(dv, 4))
            eqn = f"R_{{{i}}} = {c.n(nv, nd)}/{c.n(dv, nd)} = {c.n(r['value'], 3)}"
        c.describe(f"ratio{i}", "verhaeltnis", num=r["value"], sym=f"R_{{{i}}}", eq=eq, eqn=eqn)


def _model_eq(shape: str, baseline: str) -> str:
    z = r"z_j = (" + NU + r"-c_j)/w_j"
    tail = (r" + b_0 + b_1(" + NU + r"-\overline{" + NU + r"})") if baseline == "linear" else ""
    if shape == "gauss":
        body = r"\sum_j h_j\exp(-4\ln 2\,z_j^2)"
    elif shape == "lorentz":
        body = r"\sum_j \frac{h_j}{1+4z_j^2}"
    else:
        body = r"\sum_j h_j\Bigl[\frac{\eta_j}{1+4z_j^2} + (1-\eta_j)\exp(-4\ln 2\,z_j^2)\Bigr]"
    return "y = " + body + tail + r",\quad " + z


def _area_eq(c: _Cat, shape: str, bd: dict) -> tuple[str, str]:
    h, w, area = bd["height"], bd["fwhm"], bd["area"]
    hs, ws, ar = c.n(h, _dec(h, 4)), c.n(w, 2), c.n(area, _dec(area, 4))
    root = r"\sqrt{\pi/(4\ln 2)}"
    if shape == "gauss":
        return r"F = h\,w" + root, f"F = {hs}\\cdot {ws}\\cdot {root} = {ar}"
    if shape == "lorentz":
        return r"F = h\,w\,\pi/2", f"F = {hs}\\cdot {ws}\\cdot \\pi/2 = {ar}"
    eq = r"F = \eta\,h\,w\,\pi/2 + (1-\eta)\,h\,w" + root
    if not _ok(bd.get("eta")):
        return eq, ""
    e = c.n(bd["eta"], 3)
    return eq, f"F = {e}\\cdot {hs}\\cdot {ws}\\cdot \\pi/2 + (1-{e})\\cdot {hs}\\cdot {ws}\\cdot {root} = {ar}"


def _fit_term(c: _Cat, shape: str, bd: dict) -> str:
    """Der Beitrag einer Bande zum Modell mit ihren angepassten Zahlen."""
    h, ct, w = c.g(bd["height"], 4), c.n(bd["center"], 2), c.n(bd["fwhm"], 2)
    z = f"(({NU}-{ct})/{w})^2"
    if shape == "gauss":
        return f"{h}\\exp(-4\\ln 2\\,{z})"
    if shape == "lorentz":
        return f"\\frac{{{h}}}{{1+4{z}}}"
    e = c.n(bd["eta"], 3) if _ok(bd.get("eta")) else r"\eta"
    return f"{h}\\Bigl[\\frac{{{e}}}{{1+4{z}}} + (1-{e})\\exp(-4\\ln 2\\,{z})\\Bigr]"


def _fit_ssr(fr: dict) -> tuple[float, float]:
    """Summe der Fehlerquadrate und Gesamtsumme aus den Kurven der Anpassung (wie fit.fit_bands)."""
    y, f = np.asarray(fr["y"], float), np.asarray(fr["fit"], float)
    return float(np.sum((y - f) ** 2)), float(np.sum((y - np.mean(y)) ** 2)) or 1.0


def _fits(c: _Cat, a) -> None:
    fits = [fr for fr in a.fits if "error" not in fr]
    u_eq = r"u(p_k) = \sqrt{\bigl[s^2 (J^\mathsf{T} J)^{-1}\bigr]_{kk}},\quad s^2 = \frac{\sum_i (y_i-\hat y_i)^2}{\nu}"
    u_a = r"u(F) = \sqrt{\nabla F^\mathsf{T}\,C\,\nabla F}"
    for i, fr in enumerate(fits, 1):
        model = _model_eq(fr["shape"], fr.get("baseline", "linear"))
        ordered = sorted(fr["bands"], key=lambda q: -q["center"])
        par = lambda j, bd, sym, v, nd: (f"y_{{{j}}} = {_fit_term(c, fr['shape'], bd)},\\quad {sym} = {c.n(v, nd)}"  # noqa: E731
                                         if _ok(v) else "")
        for j, bd in enumerate(ordered, 1):
            eq_a, eqn_a = _area_eq(c, fr["shape"], bd)
            c.describe(f"fit{i}-c{j}", "anpassung", num=bd["center"], unit=CM, sym="c", eq=model, eqn=par(j, bd, "c", bd["center"], 1))
            c.describe(f"fit{i}-a{j}", "anpassung", num=bd["area"], sym="F", eq=eq_a, eqn=eqn_a)
        if i > MAX_ITEMS:
            continue
        ssr, sst = _fit_ssr(fr)
        n, dof = fr.get("n"), fr.get("dof")
        npar = len(fr["bands"]) * (4 if fr["shape"] == "pvoigt" else 3) + (2 if fr.get("baseline", "linear") == "linear" else 0)
        rmse_nd = max(4, _dec(fr.get("rmse")))
        s2 = ssr / dof if dof else None
        s2_t = (r"s^2 = \frac{" + c.g(ssr) + "}{" + str(dof) + "} = " + c.g(s2) + r":\quad ") if s2 is not None else ""
        un = lambda sym, v, nd: (s2_t + f"u({sym}) = " + r"\sqrt{s^2\,\bigl[(J^\mathsf{T} J)^{-1}\bigr]_{kk}} = " + c.n(v, nd)  # noqa: E731
                                 if _ok(v) else "")
        c.add(f"fit{i}-r2", f"Anpassung {i}: R²", f"Fit {i}: R²", fr.get("r2"), 5, "anpassung", S_FIT, sym="R^2", eq=_R2,
              eqn=r"R^2 = 1 - \frac{" + c.g(ssr) + "}{" + c.g(sst) + "} = " + c.n(fr["r2"], 5) if _ok(fr.get("r2")) else "")
        c.add(f"fit{i}-rmse", f"Anpassung {i}: Standardabweichung des Rests", f"Fit {i}: standard deviation of the residual",
              fr.get("rmse"), rmse_nd, "anpassung", S_FIT, sym="s_r",
              eq=r"s_r = \sqrt{\frac{1}{n}\sum_i (y_i-\hat y_i)^2}",
              eqn=r"s_r = \sqrt{\frac{" + c.g(ssr) + "}{" + str(n) + "}} = " + c.n(fr["rmse"], rmse_nd) if _ok(fr.get("rmse")) else "")
        c.add(f"fit{i}-dof", f"Anpassung {i}: Freiheitsgrade", f"Fit {i}: degrees of freedom", fr.get("dof"), 0, "anpassung", S_FIT,
              sym=r"\nu", eq=r"\nu = \max(n-p,\,1)", eqn=rf"\nu = \max({n}-{npar},\,1) = {dof}")
        for j, bd in enumerate(ordered, 1):
            tag = f"{i}.{j}"
            uh_nd, ua_nd = max(3, _dec(bd.get("u_height"), 2)), max(3, _dec(bd.get("u_area"), 2))
            inputs = [f"u(h) = {c.g(bd['u_height'], 3)}"] if _ok(bd.get("u_height")) else []
            if _ok(bd.get("u_fwhm")):
                inputs.append(f"u(w) = {c.g(bd['u_fwhm'], 3)}")
            if _ok(bd.get("u_eta")):
                inputs.append(f"u(\\eta) = {c.g(bd['u_eta'], 3)}")
            eqn_ua = ((r",\ ".join(inputs) + r":\quad " if inputs else "") + r"u(F) = \sqrt{\nabla F^\mathsf{T}\,C\,\nabla F} = "
                      + c.n(bd["u_area"], ua_nd)) if _ok(bd.get("u_area")) else ""
            c.add(f"fit{i}-w{j}", f"Halbwertsbreite der Bande {tag}", f"FWHM of band {tag}", bd.get("fwhm"), 1, "anpassung", S_FIT,
                  unit=CM, sym="w", eq=model, eqn=par(j, bd, "w", bd.get("fwhm"), 1))
            c.add(f"fit{i}-h{j}", f"Höhe der Bande {tag}", f"Height of band {tag}", bd.get("height"), 3, "anpassung", S_FIT,
                  sym="h", eq=model, eqn=par(j, bd, "h", bd.get("height"), 3))
            c.add(f"fit{i}-eta{j}", f"Lorentz-Anteil der Bande {tag}", f"Lorentz share of band {tag}", bd.get("eta"), 3, "anpassung",
                  S_FIT, sym=r"\eta", eq=model, eqn=par(j, bd, r"\eta", bd.get("eta"), 3))
            c.add(f"fit{i}-uc{j}", f"u(Lage) der Bande {tag}", f"u(position) of band {tag}", bd.get("u_center"), 2, "anpassung",
                  S_FIT, unit=CM, sym="u(c)", eq=u_eq, eqn=un("c", bd.get("u_center"), 2))
            c.add(f"fit{i}-uw{j}", f"u(Halbwertsbreite) der Bande {tag}", f"u(FWHM) of band {tag}", bd.get("u_fwhm"), 2, "anpassung",
                  S_FIT, unit=CM, sym="u(w)", eq=u_eq, eqn=un("w", bd.get("u_fwhm"), 2))
            c.add(f"fit{i}-uh{j}", f"u(Höhe) der Bande {tag}", f"u(height) of band {tag}", bd.get("u_height"),
                  uh_nd, "anpassung", S_FIT, sym="u(h)", eq=u_eq, eqn=un("h", bd.get("u_height"), uh_nd))
            c.add(f"fit{i}-ua{j}", f"u(Fläche) der Bande {tag}", f"u(area) of band {tag}", bd.get("u_area"),
                  ua_nd, "anpassung", S_FIT, sym="u(F)", eq=u_a, eqn=eqn_ua)


def _quality(c: _Cat, a) -> None:
    sp = a.sp
    t = {}
    q = QA.assess(sp.x, sp.y, sp.yunit, trace=t)         # dieselbe Bewertung wie die Legende der Abbildung
    sigma = q.get("sigma")
    if q.get("snr") is not None:
        eqn = ""
        if _ok(q.get("signal")) and _ok(q.get("sigma")):
            eqn = f"S/N = {c.n(q['signal'], _dec(q['signal'], 4))}/{c.n(q['sigma'], _dec(q['sigma'], 4))} = {c.n(q['snr'], 1)}"
        c.add("snr", "Signal-Rausch-Verhältnis", "Signal-to-noise ratio", q["snr"], 1, "qualitaet", S_NOISE, sym="S/N",
              eq=r"S/N = S_{\max}/\sigma_0", eqn=eqn)
        curve = r"-\bar y" if sp.yunit in ("T", "R") else r"\bar y"          # bei T und R auf -y, wie quality.assess
        sig_nd = _dec(q.get("signal"), 4)
        eqn_s = r"S_{\max} = " + c.n(q["signal"], sig_nd) if _ok(q.get("signal")) else ""
        if eqn_s and "signal_x" in t:
            eqn_s = (NU + " = " + c.n(t["signal_x"], 1) + r":\quad S_{\max} = " + c.n(t["signal_y"], sig_nd) + " - "
                     + _par(c.n(t["signal_base"], sig_nd)) + " = " + c.n(q["signal"], sig_nd))
        c.add("signal", "Signal (stärkste Bande)", "Signal (strongest band)", q.get("signal"), sig_nd, "qualitaet",
              S_NOISE, sym=r"S_{\max}", eq=r"S_{\max} = \max(" + curve + r" - y_\mathrm{b})", eqn=eqn_s)
        noise_nd = _dec(sigma, 3)
        if "median_r" in t:
            eq_n = c.d(r"\sigma_0 = 1.4826\,\operatorname{median}|r|/\sqrt{1-h_0},\quad h_0 = 7/21")
            eqn_n = (r"\sigma_0 = " + c.d("1.4826") + r"\cdot " + c.g(t["median_r"]) + r"/\sqrt{1-7/21} = " + c.n(sigma, noise_nd))
        else:                                            # zu wenige ruhige Punkte: es bleibt die Vorstufe (quality.assess)
            eq_n = r"\sigma_0 = P_{25}(s_\mathrm{lok})"
            eqn_n = r"\sigma_0 = P_{25}(s_\mathrm{lok}) = " + c.n(sigma, noise_nd)
        c.add("noise", "Rauschen", "Noise", sigma, noise_nd, "qualitaet", S_NOISE, sym=r"\sigma_0", eq=eq_n, eqn=eqn_n)
    # Grenzen eines verrauschten Bereichs N: lokales Rauschen s, Spannweite R der geglätteten Kurve (quality.assess)
    cond = (r"N = \{" + NU + r": s>2\sigma_0,\ R<8s\},\quad \max_N s>" + c.d("3.5") + r"\,\sigma_0")
    lim = (r"2\sigma_0 = " + c.g(2 * float(sigma or 0), 3) + r",\ " + c.d("3.5") + r"\,\sigma_0 = "
           + c.g(QA.NOISY_FACTOR * float(sigma or 0), 3) + r":\quad ")
    for i, (hi, lo) in enumerate((q.get("noisy") or [])[:MAX_ITEMS], 1):
        c.add(f"noisy{i}-hi", f"Verrauschter Bereich {i}: obere Grenze", f"Noisy range {i}: upper limit", hi, 0, "qualitaet", S_NOISE,
              unit=CM, eq=NU + r"_\mathrm{hi} = \max N,\quad " + cond, eqn=lim + NU + r"_\mathrm{hi} = " + c.n(hi, 0))
        c.add(f"noisy{i}-lo", f"Verrauschter Bereich {i}: untere Grenze", f"Noisy range {i}: lower limit", lo, 0, "qualitaet", S_NOISE,
              unit=CM, eq=NU + r"_\mathrm{lo} = \min N,\quad " + cond, eqn=lim + NU + r"_\mathrm{lo} = " + c.n(lo, 0))


def _groups(c: _Cat, a) -> None:
    rows = [x for x in (a.groups or {}).get("classes") or [] if x.get("verdict") != "unwahrscheinlich"]   # wie die Tabelle
    for i, x in enumerate(rows[:MAX_ITEMS], 1):
        name = tex_escape(" ".join(str(x.get("name", "")).split()))
        c.add(f"grp{i}-found", f"{name}: gefundene Banden", f"{name}: bands found", x.get("found"), 0, "gruppen", S_GROUPS,
              kind="count")
        c.add(f"grp{i}-needed", f"{name}: geforderte Banden", f"{name}: bands required", x.get("needed"), 0, "gruppen", S_GROUPS,
              kind="count")


def _hqi_eq(algo: str) -> str:
    """Trefferwert wie search._scores; c ist die Abdeckung in %, q und l sind Probe und Referenz (bei d... ihre 1. Ableitung)."""
    pen = r"\min(1,\,c/90)"
    prime = "'" if algo in ("dcorr", "deuclid") else ""
    q, l = "q" + prime, "l" + prime
    if algo in ("corr", "dcorr"):
        return r"\mathrm{HQI} = 100\,\max(r,0)^2\," + pen + rf",\quad r = \operatorname{{corr}}({q},{l})"
    if algo in ("euclid", "deuclid"):
        cos = rf"\frac{{\sum_i {q}_i {l}_i}}{{\sqrt{{\sum_i {q}_i^2\,\sum_i {l}_i^2}}}}"
        return r"\mathrm{HQI} = 100\,\max(\cos\theta,0)\," + pen + r",\quad \cos\theta = " + cos
    if algo == "peaks":
        return (r"\mathrm{HQI} = 100\sqrt{a\,b},\quad a = \frac{\sum_{q\in M} I_q}{\sum_q I_q},"
                r"\quad b = \frac{\sum_{l\in M} I_l}{\sum_l I_l}")
    return ""


def _vec(v) -> np.ndarray | None:
    """Gespeicherte Kurve als Zahlen (None wird NaN)."""
    if v is None:
        return None
    return np.asarray([np.nan if t is None else t for t in v], dtype=float)


def _hqi_eqn(c: _Cat, algo: str, h: dict, q, mask) -> str:
    """HQI mit Zahlen. r bzw. cos θ wird aus der gespeicherten Überlagerung nur eingesetzt, wenn es den gespeicherten HQI
    wiedergibt (die Überlagerung ist die skalierte Referenz; r und cos θ hängen von der Skalierung nicht ab)."""
    res = c.n(h.get("hqi"), 1)
    if algo == "peaks":
        return r"\mathrm{HQI} = 100\sqrt{a\,b} = " + res
    cov = float(h["coverage"]) if _ok(h.get("coverage")) else None
    is_corr = algo in ("corr", "dcorr")
    val = None
    y = _vec(h.get("y")) if algo in ("corr", "euclid") else None
    if y is not None and q is not None and mask is not None and y.shape == q.shape == mask.shape:
        wq = np.isfinite(q) & mask
        m = wq & np.isfinite(y)
        if m.sum() >= 10:
            if is_corr:
                dq, dy = q[m] - q[m].mean(), y[m] - y[m].mean()
                den = float(np.sqrt((dq @ dq) * (dy @ dy)))
                v = float(dq @ dy) / den if den else None
            else:
                den = float(np.sqrt((q[m] @ q[m]) * (y[m] @ y[m])))
                v = float(q[m] @ y[m]) / den if den else None
            frac = float(m.sum()) / float(wq.sum())
            if v is not None and v > 0:
                check = 100 * min(v, 1.0) ** (2 if is_corr else 1) * min(1.0, frac / 0.9)
                if abs(check - float(h["hqi"])) <= 0.02:
                    val = v
                    cov = cov if cov is not None else min(1.0, frac)
    pen = r"\min(1,\," + (c.n(100 * cov, 1) if cov is not None else "c") + "/90)"
    if val is not None:
        return (r"\mathrm{HQI} = 100\cdot " + c.n(val, 4) + ("^2" if is_corr else "") + r"\cdot " + pen + " = " + res)
    core = r"\max(r,0)^2" if is_corr else r"\max(\cos\theta,0)"
    return r"\mathrm{HQI} = 100\," + core + r"\," + pen + " = " + res


def _search(c: _Cat, s: dict, hits: list) -> None:
    if not hits:
        return
    from . import search as SR
    s = s or {}
    algo = s.get("algo", "corr")
    eq = _hqi_eq(algo)
    q = _vec(s.get("query"))
    mask = SR.region_mask(s.get("include"), s.get("exclude")) if q is not None and len(q) == len(SR.GRID) else None
    c.describe("hit1", "suche", kind="literature")
    c.describe("hqi1", "suche", num=hits[0].get("hqi"), sym=r"\mathrm{HQI}", eq=eq, eqn=_hqi_eqn(c, algo, hits[0], q, mask))
    for i, h in enumerate(hits[:10], 1):                 # die Zeilen der Treffertabelle
        if i > 1:
            c.text(f"hit{i}", f"Treffer {i}", f"Hit {i}", h.get("name", ""), "suche", S_SEARCH, kind="literature")
            c.add(f"hqi{i}", f"HQI Treffer {i}", f"HQI of hit {i}", h.get("hqi"), 1, "suche", S_SEARCH, sym=r"\mathrm{HQI}", eq=eq,
                  eqn=_hqi_eqn(c, algo, h, q, mask))
        if _ok(h.get("coverage")) and algo != "peaks":   # die Bandensuche führt keine Abdeckung
            c.add(f"cov{i}", f"Abdeckung Treffer {i}", f"Coverage of hit {i}", 100 * float(h["coverage"]), 1, "suche", S_SEARCH,
                  unit="%", sym="c", eq=r"c = 100\,\min(1,\,n_{q\cap l}/n_q)",
                  eqn=r"c = 100\cdot " + c.n(h["coverage"], 3) + " = " + c.n(100 * float(h["coverage"]), 1))


def _mix_hqi_eqn(c: _Cat, mix: dict) -> str:
    """HQI der Mischung: Summen aus Rest und Probe, wenn sie den gespeicherten Wert wiedergeben, sonst R² selbst."""
    hqi = float(mix["hqi"])
    res = c.n(hqi, 1)
    q, r = _vec(mix.get("query")), _vec(mix.get("residual"))
    if q is not None and r is not None and q.shape == r.shape:
        m = np.isfinite(q) & np.isfinite(r)
        if m.sum() >= 20:
            ssr, sst = float(r[m] @ r[m]), float(np.sum((q[m] - q[m].mean()) ** 2))
            if sst > 0 and abs(100 * (1 - ssr / sst) - hqi) <= 0.02:
                return r"\mathrm{HQI} = 100\,\Bigl(1 - \frac{" + c.g(ssr) + "}{" + c.g(sst) + r"}\Bigr) = " + res
    return r"\mathrm{HQI} = 100\cdot " + c.n(hqi / 100, 4) + " = " + res


def _mixture(c: _Cat, mix: dict | None) -> None:
    if not mix:
        return
    c.describe("mixhqi", "mischung", num=mix.get("hqi"), sym=r"\mathrm{HQI}",
               eq=r"\mathrm{HQI} = 100\,R^2,\quad " + _R2, eqn=_mix_hqi_eqn(c, mix) if _ok(mix.get("hqi")) else "")
    eq = r"f_j = 100\,\frac{w_j\sum_i \max(X_{ji},0)}{\sum_k w_k\sum_i \max(X_{ki},0)}"
    for i, x in enumerate((mix.get("components") or [])[:MAX_ITEMS], 1):
        if not _ok(x.get("frac")):
            continue
        name = tex_escape(" ".join(str(x.get("name", "")).split()))
        c.add(f"mix{i}", f"Flächenanteil {name}", f"Area share {name}", 100 * float(x["frac"]), 1, "mischung", S_MIX, unit="%",
              sym="f_j", eq=eq, eqn=f"f_{{{i}}} = 100\\cdot {c.n(x['frac'], 4)} = {c.n(100 * float(x['frac']), 1)}")


def run_name(a) -> str:
    """Name des Spektrums in den Wertegruppen eines Vergleichs."""
    return getattr(a, "value_run", None) or " ".join(str(a.name).split())


def name_runs(analyses) -> None:
    """Gleich benannte Spektren eines Vergleichs bekommen ihre Nummer, damit ihre Gruppen getrennt bleiben."""
    for a, n in zip(analyses, distinct_names([a.name for a in analyses])):
        a.value_run = n


def _own_eqns(k: str, equations, variables, lang: str) -> dict:
    """Eigene Gleichungen mit den Zahlen, die sie benutzt haben: Variablen und frühere Gleichungen eingesetzt. Funktionen
    wie area(1650, 1780) bleiben mit ihren Argumenten stehen."""
    from labcalc import expr as E
    from labcalc import formulas as F
    from labcalc import render as R

    from .uncert import FUNCS

    def sub(v):
        return R.num_tex(v, lang, 4), R.num_html(v, lang, 4), (R.P_ATOM if v >= 0 else R.P_NEG)
    subs = {}
    for n, v in (variables or {}).items():
        val = v.get("value") if isinstance(v, dict) else v
        if _ok(val):
            subs[n] = sub(float(val))
    callables = E.Ctx().callables() | frozenset(FUNCS)
    out = {}
    for r in equations or []:
        if r.get("value") is None:
            continue
        try:
            body = R.to_tex(E.parse(r["expr"], callables), subs, lang)
        except (E.CalcError, SyntaxError, ValueError, KeyError, TypeError):
            body = ""
        tail = r.get("tex_value") or R.num_tex(r["value"], lang, r.get("digits") or 4)
        out[f"{k}eq-{F._key(r['sym'])}"] = f"{R.sym_tex(r['sym'])} = {body} = {tail}" if body else f"{R.sym_tex(r['sym'])} = {tail}"
        subs[r["sym"]] = sub(float(r["value"]))
    return out


def _u_eqs(c: _Cat, r: dict, loc) -> tuple[str, str]:
    """Standardunsicherheit eines Ergebnisses von labcalc.uncertainty: Gleichung und Zahlen."""
    from labcalc import uncertainty as UN
    u = float(r["u"])
    shown = loc(UN.round_pm(r["value"], u)[1])
    if r["method"] == "mc":
        return r"u = \sqrt{\frac{1}{M-1}\sum_r (y_r-\bar y)^2}", f"M = {r.get('M')}:\\quad u = {shown}"
    cu = [float(x.get("cu") or 0) for x in r.get("budget") or []]
    cu = [v for v in cu if v > 0]
    if cu and abs(math.sqrt(sum(v * v for v in cu)) - u) <= 1e-9 * max(u, 1e-300):
        terms = " + ".join(f"({c.g(v, 3)})^2" for v in cu[:4]) + (r" + \ldots" if len(cu) > 4 else "")
        return r"u = \sqrt{\sum_i (c_i u_i)^2}", f"u = \\sqrt{{{terms}}} = {shown}"
    return r"u = \sqrt{\sum_{i,j} c_i u_i\,r_{ij}\,c_j u_j}", f"u^2 = {c.g(u * u, 3)}:\\quad u = {shown}"


def describe_unc(b, lang: str, results: list) -> None:
    """Gleichungen der Werte <name>-pm, -u und -U, die labcalc.uncertainty.to_report schreibt. results: dessen Ergebnisse,
    name mit Präfix. Gerundet wird wie dort, damit die Gleichung mit dem gedruckten Wert endet."""
    from labcalc import uncertainty as UN
    c = _Cat(b, lang, "", "")
    loc = (lambda s: s.replace(".", "{,}")) if lang == "de" else (lambda s: s)
    info = {}
    for r in results or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", str(r.get("name") or "y")).strip("-") or "y"
        m = r["method"]
        if m in ("gum", "gauss"):
            ys, us, _ = UN.round_pm(r["value"], r["U"])
            step = f"U = {c.n(r['k'], 2)}\\cdot {c.g(r['u'])} = {loc(us)}"
            info[f"{key}-pm"] = {"eq": r"Y = y \pm U,\quad U = k\,u", "eqn": f"{step}:\\quad Y = {loc(ys)} \\pm {loc(us)}"}
            info[f"{key}-U"] = {"eq": r"U = k\,u", "eqn": step}
        else:
            Um = max(r.get("U_minus") or 0, r.get("U_plus") or 0)
            ys, _, d = UN.round_pm(r["value"], Um or 1e-12)
            dm = max(d, 0)
            lo, hi = loc(f"{r['lo']:.{dm}f}"), loc(f"{r['hi']:.{dm}f}")
            band = f"Y = {loc(ys)}\\;[{lo};\\,{hi}]"
            if m == "mc":
                info[f"{key}-pm"] = {"eq": r"Y = \bar y\;[Q_{(1-p)/2};\,Q_{(1+p)/2}]",
                                     "eqn": f"M = {r.get('M')},\\ p = {c.n(r['p'], 2)}:\\quad {band}"}
            elif "linear_bound" in (r.get("notes") or []):
                info[f"{key}-pm"] = {"eq": r"Y = y\;[y-\sum_i |c_i|\,a_i;\,y+\sum_i |c_i|\,a_i]",
                                     "eqn": rf"\sum_i |c_i|\,a_i = {c.g(r.get('linear') or 0)}:\quad {band}"}
            else:
                info[f"{key}-pm"] = {"eq": r"Y = y\;[\min f;\,\max f],\quad x_i \in [x_i-a_i;\,x_i+a_i]", "eqn": band}
        if r.get("u") is not None:
            eq, eqn = _u_eqs(c, r, loc)
            info[f"{key}-u"] = {"eq": eq, "eqn": eqn}
    b.describe_values(info)


def describe_rest(b, lang: str, prefix: str = "", name: str = "", equations=(), a=None) -> None:
    """Gruppe für die Werte, die andere Teile schreiben: eigene Gleichungen (mit ihrer Formel) und Messunsicherheit."""
    from labcalc import formulas as F
    k = (prefix + "-") if prefix else ""
    head = f"{name}: " if prefix else ""
    i = 0 if lang == "de" else 1
    own = {f"{k}eq-{F._key(r['sym'])}": r.get("tex") or "" for r in equations or [] if r.get("value") is not None}
    own_n = _own_eqns(k, equations, getattr(a, "variables", None), lang) if own else {}
    if a is not None:
        describe_unc(b, lang, [dict(r["res"], name=k + r["id"]) for r in ((a.unc or {}).get("results") or [])]
                     + [dict(r["unc"], name=f"{k}eq-{F._key(r['sym'])}") for r in equations or []
                        if r.get("value") is not None and isinstance(r.get("unc"), dict)])
    info = {}
    for v in b.values:
        key = v["key"]
        if v.get("group") or not key.startswith(k):
            continue
        if key in own:
            d = {"group": head + ("Eigene Gleichungen", "Own equations")[i]}
            if own[key] and not re.search(r"(?<!\\)[%$]|[\r\n]", own[key]):
                d["eq"] = own[key]
                if own_n.get(key) and not re.search(r"(?<!\\)[%$]|[\r\n]", own_n[key]):
                    d["eqn"] = own_n[key]
        elif key.endswith(("-pm", "-U", "-u")):
            d = {"group": head + ("Messunsicherheit", "Measurement uncertainty")[i]}
            if key.endswith("-U"):                       # nur GUM und Fehlerfortpflanzung schreiben -U (labcalc.uncertainty)
                d["eq"] = r"U = k\,u"
        else:
            d = {"group": head + ("Weitere Werte", "Other values")[i]}
        info[key] = d
    b.describe_values(info)


def add_catalogue(b, a, s: dict, hits: list, mix: dict | None, lang: str, prefix: str = "") -> None:
    """Neue Werte eines Spektrums anlegen und die bestehenden beschreiben."""
    c = _Cat(b, lang, prefix, run_name(a))
    _bands(c, a)
    _regions(c, a)
    _ratios(c, a)
    _fits(c, a)
    _quality(c, a)
    _groups(c, a)
    _search(c, s, hits)
    _mixture(c, mix)
