"""Berichtswerte der Mikroskopie: alles, was Abbildungen, Legenden und Tabellen zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie die Abbildungen (measure.particles, measure.measure, grain.analyze,
phases.analyze, compare.stats); hier wird nichts auf einem zweiten Weg gerechnet. Bestehende Werte behalten Schlüssel und
Text und bekommen nur Gruppe, Symbol, Gleichung und die genaue Zahl. Gleichungen geben wieder, was der Code tut.
"""
from __future__ import annotations

import math

import numpy as np

from labbundle import distinct_names, slugify, tex_escape

from . import grain as GR
from . import phases as PH
from .measure import line_scale, sample_line, wquantile

MAX_ITEMS = 30                                   # einzelne Partikel, Auswahlen, Bilder

GROUPS = {
    "bild": ("Bild und Kalibrierung", "Image and calibration"),
    "schwelle": ("Schwelle", "Threshold"),
    "anzahl": ("Partikel: Anzahl und Fläche", "Particles: number and area"),
    "groesse": ("Partikel: Grösse", "Particles: size"),
    "form": ("Partikel: Form", "Particles: shape"),
    "grau": ("Partikel: Grauwert", "Particles: grey value"),
    "quantile": ("Partikel: Quantile", "Particles: quantiles"),
    "einzeln": ("Einzelne Partikel (erste 30)", "Individual particles (first 30)"),
    "auswahl": ("Auswahlen", "Selections"),
    "profil": ("Linienprofile", "Line profiles"),
    "korn": ("Korngrösse", "Grain size"),
    "phasen": ("Phasenanteile", "Phase fractions"),
    "vergleich": ("Vergleichsverteilung", "Comparison distribution"),
    "unsicherheit": ("Messunsicherheit", "Measurement uncertainty"),
    "gleichungen": ("Eigene Gleichungen", "Own equations"),
    "bilder": ("Bilder im Vergleich", "Images compared"),
    "serie": ("Serie der Felder", "Series of fields"),
}

_WQ = r"P_i = \frac{S_i - w_i/2}{S_n},\quad S_i = \sum_{j \le i} w_j"
_EDGE = r"w_i = \frac{|R|}{N_{\mathrm{pos},i}}"

# Schlüssel, Spalte der Partikelzeile, Stamm in der Zusammenfassung, Gruppe, Name (de, en), Symbol, Art, Definition je Partikel
_QTY = (
    ("Area", "Area", None, "groesse", "Fläche", "area", "A", "area", r"A_i = n_i\,p_x p_y"),
    ("Perim", "Perim.", "Perim", "groesse", "Umfang", "perimeter", "U", "len", ""),
    ("ECD", "ECD", "ECD", "groesse", "Äquivalentdurchmesser", "equivalent diameter", "d", "len",
     r"d_i = 2\sqrt{A_i/\pi}"),
    ("Feret", "Feret", "Feret", "groesse", "Feret-Durchmesser", "Feret diameter", "d_F", "len", ""),
    ("MinFeret", "MinFeret", "MinFeret", "groesse", "Minimaler Feret-Durchmesser", "Minimum Feret diameter",
     r"d_{F,\min}", "len", ""),
    ("Circ", "Circ.", "Circ", "form", "Zirkularität", "circularity", "C", "one",
     r"C_i = \min\left(1,\,\frac{4\pi A_i}{U_i^2}\right)"),
    ("AR", "AR", "AR", "form", "Seitenverhältnis", "aspect ratio", r"\mathrm{AR}", "one",
     r"\mathrm{AR}_i = a_i/b_i"),
    ("Solidity", "Solidity", "Solidity", "form", "Solidität", "solidity", "S", "one",
     r"S_i = \min\left(1,\,\frac{A_i}{A_{H,i}}\right)"),
    ("Grey", "Mean", "Mean", "grau", "Grauwert", "grey value", "I", "grey", ""),
)

_PER_PARTICLE = ("Area", "ECD", "Perim", "Circ", "Feret", "AR", "Solidity")


def _nd(v):
    """Nachkommastellen wie im Bericht (bundle._nd)."""
    if v is None or v == 0:
        return 1
    a = abs(v)
    return 0 if a >= 100 else 1 if a >= 10 else 2 if a >= 1 else 3


def _sig(v, digits=3):
    """Nachkommastellen für mindestens ``digits`` gültige Ziffern (kleine Werte wie Teilchendichten)."""
    if not v:
        return 1
    return int(min(max(digits - 1 - math.floor(math.log10(abs(v))), 0), 10))


def _unit(a):
    return a.calib.unit if a.calib.calibrated else "px"


class Cat:
    """Schreibt Werte und ihre Beschreibung; ein Schlüssel, den das Bundle schon hat, wird nicht noch einmal angelegt."""

    def __init__(self, b, lang: str):
        self.b, self.lang, self.de = b, lang, lang == "de"
        self.have = {v["key"] for v in b.values}

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def group(self, g: str) -> str:
        return GROUPS[g][0 if self.de else 1]

    def n(self, v, nd: int = 3) -> str:
        """Zahl für eine eingesetzte Gleichung."""
        s = f"{float(v):.{nd}f}"
        return s.replace(".", "{,}") if self.de else s

    def add(self, key, label, value, nd=2, unit="", needs=None, group="", sym="", eq="", eqn="") -> bool:
        if key in self.have or value is None:
            return False
        info = {k: v for k, v in (("group", self.group(group) if group else ""), ("sym", sym), ("eq", eq), ("eqn", eqn)) if v}
        done = self.b.add_value(key, tex_escape(label), value, nd, unit, needs=list(needs) if needs else None, **info)
        if done:
            self.have.add(key)
        return done

    def say(self, key, group="", sym="", eq="", eqn="", num=None, unit="") -> None:
        if key not in self.have:
            return
        d = {k: v for k, v in (("group", self.group(group) if group else ""), ("sym", sym), ("eq", eq), ("eqn", eqn),
                               ("unit", unit)) if v}
        if num is not None:
            d["num"] = num
        self.b.describe_values({key: d})


# ----------------------------------------------------------------------------- Bild, Schwelle
def _image(c: Cat, a) -> None:
    u = _unit(a)
    st, cal = a.proc.stack, a.calib
    if cal.calibrated and cal.square:
        c.say("px", "bild", r"p", num=cal.pw, unit=f"{u}/px")
    else:
        c.say("px", "bild", r"p_x \times p_y")
    if cal.calibrated and not cal.square:
        c.add("pxW", c.t("Pixelbreite", "Pixel width"), cal.pw, _sig(cal.pw, 4), f"{u}/px", group="bild", sym="p_x")
        c.add("pxH", c.t("Pixelhöhe", "Pixel height"), cal.ph, _sig(cal.ph, 4), f"{u}/px", group="bild", sym="p_y")
    c.say("imgW", "bild", "W", r"W = n_x\,p_x", num=st.width * cal.pw, unit=u)
    c.say("imgH", "bild", "H", r"H = n_y\,p_y", num=st.height * cal.ph, unit=u)
    c.add("imgWpx", c.t("Bildbreite in Pixeln", "Image width in pixels"), st.width, 0, "px", group="bild", sym="n_x")
    c.add("imgHpx", c.t("Bildhöhe in Pixeln", "Image height in pixels"), st.height, 0, "px", group="bild", sym="n_y")


def _threshold(c: Cat, a) -> None:
    thr = a.proc.thr
    if not thr:
        return
    need = ["schwelle"]
    c.say("thr", "schwelle", r"[T_u, T_o]")
    c.say("thrMethod", "schwelle")
    c.add("thrLo", c.t("Untere Schwelle", "Lower threshold"), thr.get("lo"), 1, needs=need, group="schwelle", sym="T_u")
    c.add("thrHi", c.t("Obere Schwelle", "Upper threshold"), thr.get("hi"), 1, needs=need, group="schwelle", sym="T_o")
    if thr.get("value") is not None:
        c.add("thrValue", c.t("Schwellenwert im Histogramm", "Threshold value in the histogram"), thr["value"], 1,
              needs=need, group="schwelle", sym="T")


# ----------------------------------------------------------------------------- Partikel
def _qty_nd(kind, v):
    return {"len": _nd(v), "area": _nd(v), "one": 3, "grey": 1}[kind]


def _sub(sym: str) -> str:
    """Symbol, das noch einen Index bekommt: d_F wird {d_F}, sonst stünde ein doppelter Index in der Gleichung."""
    return "{" + sym + "}" if "_" in sym else sym


def _mean_eq(sym: str, define: str) -> str:
    eq = r"\bar{" + sym + r"} = \frac{\sum_i w_i " + _sub(sym) + r"_i}{\sum_i w_i}"
    return eq + (r",\quad " + define if define else "")


def _sd_eq(sym: str) -> str:
    return (r"s_{" + sym + r"} = \sqrt{\frac{\sum_i w_i (" + _sub(sym) + r"_i - \bar{" + sym
            + r"})^2}{\sum_i w_i - \sum_i w_i^2 / \sum_i w_i}}")


def _particles(c: Cat, a) -> None:
    s, rows = a.part["summary"], a.part["rows"]
    u = _unit(a)
    ua = u + "²"
    need = ["partikel"]
    c.say("n", "anzahl", "N", num=s["Count"])
    c.say("areaFrac", "anzahl", "f_A", r"f_A = 100\,\% \cdot \frac{A_P}{A_R}",
          r"f_A = 100\,\% \cdot \frac{" + c.n(s.get("ForegroundArea") or 0) + "}{" + c.n(s["RegionArea"]) + "} = "
          + c.n(s["AreaFraction"], 2) + r"\,\%", num=s["AreaFraction"], unit="%")
    c.say("nCorr", "anzahl", "N_c", r"N_c = \sum_i w_i,\quad " + _EDGE, num=s.get("CountCorrected"))
    ra = s.get("RegionArea")
    c.add("regionArea", c.t("Ausgewertete Fläche", "Analysed area"), ra, _nd(ra), ua, needs=need, group="anzahl", sym="A_R",
          eq=r"A_R = n_R\,p_x p_y")
    fg = s.get("ForegroundArea")
    c.add("fgArea", c.t("Fläche aller Partikel (mit Rand)", "Area of all particles (with border)"), fg, _nd(fg), ua, needs=need,
          group="anzahl", sym="A_P", eq=r"A_P = \sum_k A_k")
    ta = s.get("TotalArea")
    c.add("totalArea", c.t("Fläche der vermessenen Partikel", "Area of the measured particles"), ta, _nd(ta), ua, needs=need,
          group="anzahl", sym=r"A_{\mathrm{mess}}", eq=r"A_{\mathrm{mess}} = \sum_i A_i")
    dens = s.get("Density")
    c.add("density", c.t("Teilchendichte", "Particle density"), dens, _sig(dens), f"1/{ua}", needs=need, group="anzahl",
          sym="N_A", eq=r"N_A = \frac{\sum_i w_i}{A_R}")
    if not rows:
        return
    for key, col, stem, grp, de, en, sym, kind, define in _QTY:
        sel = [(r[col], r["Weight"]) for r in rows if r.get(col) is not None]
        if not sel:
            continue
        x = np.array([v for v, _ in sel], dtype=float)
        w = np.array([g for _, g in sel], dtype=float)
        m = s.get("AverageSize") if key == "Area" else s.get("Mean" + stem)
        sd = s.get("SDSize") if key == "Area" else s.get("SD" + stem)
        unit = {"len": u, "area": ua}.get(kind, "")
        nd = _qty_nd(kind, m)
        name = c.t(de, en)
        name = name[0].upper() + name[1:]
        mk, sk = "mean" + key, "sd" + key
        c.say(mk, grp, r"\bar{" + sym + "}", _mean_eq(sym, define), num=m, unit=unit)
        c.add(mk, f"{name}: " + c.t("Mittelwert", "mean"), m, nd, unit, needs=need, group=grp, sym=r"\bar{" + sym + "}",
              eq=_mean_eq(sym, define))
        c.say(sk, grp, "s_{" + sym + "}", _sd_eq(sym), num=sd, unit=unit)
        c.add(sk, f"{name}: " + c.t("Standardabweichung", "standard deviation"), sd, nd, unit, needs=need, group=grp,
              sym="s_{" + sym + "}", eq=_sd_eq(sym))
        med = wquantile(x, w, (0.5,))[0]
        c.add("median" + key, f"{name}: Median", med, nd, unit, needs=need, group=grp, sym=r"\tilde{" + sym + "}",
              eq=r"\tilde{" + sym + r"} = " + sym + r"(P = " + c.n(0.5, 1) + r"),\quad " + _WQ)
        c.add("min" + key, f"{name}: Minimum", float(x.min()), nd, unit, needs=need, group=grp, sym=_sub(sym) + r"_{\min}",
              eq=_sub(sym) + r"_{\min} = \min_i " + _sub(sym) + "_i")
        c.add("max" + key, f"{name}: Maximum", float(x.max()), nd, unit, needs=need, group=grp, sym=_sub(sym) + r"_{\max}",
              eq=_sub(sym) + r"_{\max} = \max_i " + _sub(sym) + "_i")
        if m and sd is not None:
            cv = sd / m * 100.0
            c.add("cv" + key, f"{name}: " + c.t("Variationskoeffizient", "coefficient of variation"), cv, 1, "%", needs=need,
                  group=grp, sym=r"\mathrm{CV}_{" + sym + "}",
                  eq=r"\mathrm{CV}_{" + sym + r"} = 100\,\% \cdot \frac{s_{" + sym + r"}}{\bar{" + sym + "}}",
                  eqn=r"\mathrm{CV}_{" + sym + r"} = 100\,\% \cdot \frac{" + c.n(sd, _sig(sd)) + "}{" + c.n(m, _sig(m)) + "} = "
                  + c.n(cv, 1) + r"\,\%")
    _quantiles(c, s, u)
    for i, r in enumerate(rows[:MAX_ITEMS], 1):
        for key, col, _stem, _grp, de, en, sym, kind, define in _QTY:
            if key not in _PER_PARTICLE or r.get(col) is None:
                continue
            name = c.t(de, en)
            label = c.t(f"Partikel {i}: ", f"Particle {i}: ") + name
            c.add(f"p{i}{key}", label, r[col], _qty_nd(kind, r[col]), {"len": u, "area": ua}.get(kind, ""), needs=need,
                  group="einzeln", sym=_sub(sym) + "_{" + str(i) + "}",
                  eq=define.replace("_i", "_{" + str(i) + "}").replace(",i}", "," + str(i) + "}") if define else "")


def _quantiles(c: Cat, s: dict, u: str) -> None:
    for pre, sym, weight, tag in (("D", "D", "w_i", "Q0"), ("Dv", "D_v", r"w_i d_i^3", "Q3")):
        for q in (10, 50, 90):
            key = f"{pre}{q}"
            sy = (r"D_{v" if pre == "Dv" else r"D_{") + str(q) + "}"
            c.say(key, "quantile", sy, sy + r":\ P = " + c.n(q / 100, 2) + r",\quad P_i = \frac{S_i - g_i/2}{S_n},\quad g_i = "
                  + weight, num=s.get(key), unit=u)
        lo, mid, hi = s.get(pre + "10"), s.get(pre + "50"), s.get(pre + "90")
        if lo is not None and mid and hi is not None:
            v = (hi - lo) / mid
            sy10, sy50, sy90 = ((r"D_{v10}", r"D_{v50}", r"D_{v90}") if pre == "Dv" else (r"D_{10}", r"D_{50}", r"D_{90}"))
            c.add("span" + pre, c.t(f"Relative Breite der Verteilung ({tag})", f"Relative width of the distribution ({tag})"), v, 3,
                  needs=["partikel", "quantile"], group="quantile", sym=r"\mathrm{span}_{" + tag + "}",
                  eq=r"\mathrm{span} = \frac{" + sy90 + " - " + sy10 + "}{" + sy50 + "}",
                  eqn=r"\mathrm{span} = \frac{" + c.n(hi) + " - " + c.n(lo) + "}{" + c.n(mid) + "} = " + c.n(v))


# ----------------------------------------------------------------------------- Korngrösse, Phasen
def _grain(c: Cat, a) -> None:
    g = a.grain
    u = _unit(a)
    need = ["korngroesse"]
    it, pl = g.get("intercept"), g.get("planimetric")
    c.add("grainBoundary", c.t("Anteil der Korngrenzenpixel", "Fraction of boundary pixels"), g.get("boundary_fraction"), 2, "%",
          needs=need, group="korn", sym=r"f_{\mathrm{KG}}", eq=r"f_{\mathrm{KG}} = 100\,\% \cdot \frac{n_{\mathrm{KG}}}{n}")
    ai, bi = GR.EQ_INTERCEPT
    ap, bp = GR.EQ_PLANIMETRIC
    if it:
        c.say("grainP", "korn", "P", r"P = \sum_j P_j", num=it["P"])
        c.say("grainL", "korn", "L", r"L = \sum_j L_j", num=it["L"], unit=u)
        c.add("grainLines", c.t("Zahl der Prüflinien", "Number of test lines"), it.get("n_lines"), 0, needs=need, group="korn",
              sym="n_L")
        if it.get("lbar") is not None:
            c.say("grainLbar", "korn", r"\bar\ell", r"\bar\ell = \frac{L}{P}",
                  r"\bar\ell = \frac{" + c.n(it["L"]) + "}{" + str(it["P"]) + "} = " + c.n(it["lbar"]), num=it["lbar"], unit=u)
            c.add("grainPL", c.t("Schnittpunkte je Länge", "Intercepts per length"), it.get("PL"), _sig(it.get("PL")), f"1/{u}",
                  needs=need, group="korn", sym="P_L", eq=r"P_L = \frac{P}{L}")
            c.add("grainLbarMm", c.t("Mittlere Sehnenlänge in mm", "Mean lineal intercept in mm"), it.get("lbar_mm"),
                  _sig(it.get("lbar_mm"), 4), "mm", needs=need, group="korn", sym=r"\bar\ell_{\mathrm{mm}}")
        if it.get("G") is not None:
            c.say("grainG", "korn", "G", "G = " + c.n(ai, 4) + r"\,\lg(\bar\ell/\mathrm{mm}) " + _signed(c, bi, 3),
                  "G = " + c.n(ai, 4) + r"\,\lg(" + c.n(it["lbar_mm"], _sig(it["lbar_mm"], 4)) + ") " + _signed(c, bi, 3) + " = "
                  + c.n(it["G"], 2), num=it["G"])
    if pl:
        c.say("grainN", "korn", "N", r"N = N_{\mathrm{innen}} + \frac{N_{\mathrm{Rand}}}{2}",
              r"N = " + str(pl["N_in"]) + " + " + str(pl["N_int"]) + "/2 = " + c.n(pl["N"], 1), num=pl["N"])
        c.add("grainNin", c.t("Körner innen", "Grains inside"), pl.get("N_in"), 0, needs=need, group="korn",
              sym=r"N_{\mathrm{innen}}")
        c.add("grainNint", c.t("Körner am Rand", "Grains intercepted"), pl.get("N_int"), 0, needs=need, group="korn",
              sym=r"N_{\mathrm{Rand}}")
        c.add("grainA", c.t("Fläche des Zählrahmens", "Area of the counting frame"), pl.get("A"), _nd(pl.get("A")), u + "²",
              needs=need, group="korn", sym="A", eq=r"A = n_x n_y\,p_x p_y")
        if pl.get("NA") is not None:
            if pl.get("NA_mm2") is not None:
                c.say("grainNA", "korn", "N_A", r"N_A = \frac{N}{A}", num=pl["NA_mm2"], unit="1/mm²")
            else:
                c.say("grainNA", "korn", "N_A", r"N_A = \frac{N}{A}", num=pl["NA"], unit="1/px²")
            c.add("grainAbar", c.t("Mittlere Kornfläche", "Mean grain area"), pl.get("abar"), _sig(pl.get("abar")), u + "²", needs=need,
                  group="korn", sym=r"\bar{A}", eq=r"\bar{A} = \frac{A}{N}")
        if pl.get("G") is not None:
            c.say("grainGpl", "korn", r"G_{\mathrm{pl}}",
                  r"G_{\mathrm{pl}} = " + c.n(ap, 6) + r"\,\lg(N_A\cdot\mathrm{mm}^2) " + _signed(c, bp, 3),
                  r"G_{\mathrm{pl}} = " + c.n(ap, 6) + r"\,\lg(" + c.n(pl["NA_mm2"], _sig(pl["NA_mm2"], 4)) + ") " + _signed(c, bp, 3)
                  + " = " + c.n(pl["G"], 2), num=pl["G"])


def _signed(c: Cat, v: float, nd: int) -> str:
    return ("- " if v < 0 else "+ ") + c.n(abs(v), nd)


def _phases(c: Cat, a) -> None:
    ph = a.phases
    need = ["phasen"]
    n_px = ph["pixels"]
    c.add("phasePixels", c.t("Pixel der ausgewerteten Fläche", "Pixels of the analysed area"), n_px, 0, needs=need, group="phasen",
          sym="n")
    if ph.get("grid_points"):
        c.add("phaseGridPoints", c.t("Rasterpunkte", "Grid points"), ph["grid_points"], 0, needs=need, group="phasen", sym="P")
    for i, r in enumerate(ph["rows"][:MAX_ITEMS], 1):
        nm = r["name"]
        sym = "f_{" + str(i) + "}"
        c.say(f"phase{i}Frac", "phasen", sym, sym + r" = 100\,\% \cdot \frac{n_{" + str(i) + "}}{n}",
              sym + r" = 100\,\% \cdot \frac{" + str(r["pixels"]) + "}{" + str(n_px) + "} = " + c.n(r["fraction"], 2) + r"\,\%",
              num=r["fraction"], unit="%")
        c.add(f"phase{i}Lo", f"{nm}: " + c.t("untere Grauwertgrenze", "lower grey-value limit"), r["lo"], 1, needs=need, group="phasen",
              sym="I_{u," + str(i) + "}")
        c.add(f"phase{i}Hi", f"{nm}: " + c.t("obere Grauwertgrenze", "upper grey-value limit"), r["hi"], 1, needs=need, group="phasen",
              sym="I_{o," + str(i) + "}")
        c.add(f"phase{i}Pixels", f"{nm}: Pixel", r["pixels"], 0, needs=need, group="phasen", sym="n_{" + str(i) + "}")
        p = r.get("points")
        if p:
            _point_values(c, f"phase{i}", nm, str(i), p, ph["grid_points"], need)
    rest = ph["rest"]
    c.say("phaseRest", "phasen", r"f_R", r"f_R = 100\,\% \cdot \frac{n_R}{n}",
          r"f_R = 100\,\% \cdot \frac{" + str(rest["pixels"]) + "}{" + str(n_px) + "} = " + c.n(rest["fraction"], 2) + r"\,\%",
          num=rest["fraction"], unit="%")
    c.add("phaseRestPixels", c.t("Rest: Pixel", "Rest: pixels"), rest["pixels"], 0, needs=need, group="phasen", sym="n_R")
    if rest.get("points"):
        _point_values(c, "phaseRest", "Rest", "R", rest["points"], ph["grid_points"], need, frac_key="phaseRestPoints")


def _point_values(c: Cat, stem: str, name: str, idx: str, p: dict, total: int, need: list, frac_key: str = "") -> None:
    sym = "P_{P," + idx + "}"
    eq = sym + r" = 100\,\% \cdot \frac{P_{" + idx + "}}{P}"
    eqn = sym + r" = 100\,\% \cdot \frac{" + str(p["count"]) + "}{" + str(total) + "} = " + c.n(p["fraction"], 1) + r"\,\%"
    key = frac_key or f"{stem}Points"
    c.say(key, "phasen", sym, eq, eqn, num=p["fraction"], unit="%")
    c.add(key, f"{name}: " + c.t("Punktanteil", "point fraction"), p["fraction"], 1, "%", needs=need, group="phasen", sym=sym, eq=eq, eqn=eqn)
    c.add(f"{stem}PointCount", f"{name}: " + c.t("Treffer im Raster", "grid hits"), p["count"], 0, needs=need, group="phasen",
          sym="P_{" + idx + "}")
    c.add(f"{stem}PointSE", f"{name}: " + c.t("Standardfehler des Punktanteils", "standard error of the point fraction"), p["se"], 1, "%",
          needs=need, group="phasen", sym=r"\sigma_{P," + idx + "}",
          eq=r"\sigma_{P," + idx + r"} = 100\,\% \cdot \sqrt{\frac{p(1-p)}{P}},\quad p = \frac{P_{" + idx + "}}{P}")


# ----------------------------------------------------------------------------- Vergleichsverteilung
def _compare(c: Cat, a, ov: dict) -> None:
    u = _unit(a)
    si, sd = ov["s_img"], ov["s_ds"]
    cn = ov["cmp"].get("name") or ""
    need = ["partikel", "quantile"]
    c.say("cmpN", "vergleich", r"n_V", num=sd["n"])
    for k in ("D10", "D50", "D90", "Dv10", "Dv50", "Dv90"):
        sy = (r"D_{v" + k[2:] if k.startswith("Dv") else r"D_{" + k[1:]) + r",V}"
        c.say(f"cmp{k}", "vergleich", sy, num=sd.get(k), unit=u)
    nd = _nd(sd.get("D50"))
    c.add("cmpMean", f"{cn}: " + c.t("Mittelwert (Q0)", "mean (Q0)"), sd.get("mean"), nd, u, needs=need, group="vergleich",
          sym=r"\bar{d}_V", eq=r"\bar{d}_V = \frac{1}{n_V}\sum_j d_j")
    c.add("cmpSD", f"{cn}: " + c.t("Standardabweichung (Q0)", "standard deviation (Q0)"), sd.get("sd"), nd, u, needs=need,
          group="vergleich", sym="s_V", eq=r"s_V = \sqrt{\frac{\sum_j (d_j - \bar{d}_V)^2}{n_V - 1}}")
    p50, c50 = si.get("D50"), sd.get("D50")
    if p50 is None or not c50:
        return
    r = p50 / c50
    c.say("cmpRatio", "vergleich", r"D_{50,P}/D_{50,V}", r"r = \frac{D_{50,P}}{D_{50,V}}",
          r"r = \frac{" + c.n(p50) + "}{" + c.n(c50) + "} = " + c.n(r, 2), num=r)
    dlt = p50 - c50
    c.add("cmpDeltaD50", c.t("D50 (Q0): Differenz Partikel - Vergleich", "D50 (Q0): difference particles - comparison"), dlt, nd, u,
          needs=need, group="vergleich", sym=r"\Delta D_{50}", eq=r"\Delta D_{50} = D_{50,P} - D_{50,V}",
          eqn=r"\Delta D_{50} = " + c.n(p50) + " - " + c.n(c50) + " = " + c.n(dlt))
    pct = dlt / c50 * 100.0
    c.add("cmpPctD50", c.t("D50 (Q0): Abweichung vom Vergleich", "D50 (Q0): deviation from the comparison"), pct, 1, "%", needs=need,
          group="vergleich", sym=r"\delta D_{50}", eq=r"\delta D_{50} = 100\,\% \cdot \frac{D_{50,P} - D_{50,V}}{D_{50,V}}",
          eqn=r"\delta D_{50} = 100\,\% \cdot \frac{" + c.n(p50) + " - " + c.n(c50) + "}{" + c.n(c50) + "} = " + c.n(pct, 1) + r"\,\%")


# ----------------------------------------------------------------------------- Auswahlen und Linienprofile
_I_MEAN = r"\bar{I} = \frac{1}{n}\sum_j I_j"
_I_SD = r"s_I = \sqrt{\frac{1}{n-1}\sum_j (I_j - \bar{I})^2}"


def _rois(c: Cat, a) -> None:
    u = _unit(a)
    rois = a.state.get("rois") or []
    for i, m in enumerate(a.measurements, 1):
        if m.get("Type") == "point" or m.get("Mean") is None:
            continue
        line = m.get("Type") == "line"
        grp = "profil" if line else "auswahl"
        lab = f"{m['Label']}: "
        c.say(f"roi{i}Mean", grp, r"\bar{I}", _I_MEAN, num=m["Mean"])
        if m.get("Area") is not None:
            c.say(f"roi{i}Area", grp, "A", r"A = n\,p_x p_y", num=m["Area"], unit=u + "²")
        if m.get("Length") is not None:
            c.say(f"roi{i}Length", grp, "L", r"L = \sqrt{(\Delta x\,p_x)^2 + (\Delta y\,p_y)^2}", num=m["Length"], unit=u)
        if m.get("AreaFraction") is not None:
            c.say(f"roi{i}AreaFrac", grp, "f", r"f = 100\,\% \cdot \frac{n_{\mathrm{VG}}}{n}", num=m["AreaFraction"], unit="%")
        if i > MAX_ITEMS:
            continue
        c.add(f"roi{i}SD", lab + c.t("Standardabweichung", "standard deviation"), m.get("StdDev"), 1, group=grp, sym="s_I", eq=_I_SD)
        c.add(f"roi{i}Median", lab + "Median", m.get("Median"), 1, group=grp, sym=r"\tilde{I}", eq=r"\tilde{I} = \mathrm{median}_j\,I_j")
        c.add(f"roi{i}Mode", lab + c.t("Modus", "mode"), m.get("Mode"), 1, group=grp, sym=r"I_{\mathrm{mod}}")
        c.add(f"roi{i}Min", lab + "Minimum", m.get("Min"), 1, group=grp, sym=r"I_{\min}", eq=r"I_{\min} = \min_j I_j")
        c.add(f"roi{i}Max", lab + "Maximum", m.get("Max"), 1, group=grp, sym=r"I_{\max}", eq=r"I_{\max} = \max_j I_j")
        if m.get("Min") is not None and m.get("Max") is not None:
            c.add(f"roi{i}Range", lab + c.t("Spannweite", "range"), m["Max"] - m["Min"], 1, group=grp, sym=r"R_I",
                  eq=r"R_I = I_{\max} - I_{\min}", eqn=r"R_I = " + c.n(m["Max"], 1) + " - " + c.n(m["Min"], 1) + " = "
                  + c.n(m["Max"] - m["Min"], 1))
        if line:
            c.add(f"roi{i}Angle", lab + c.t("Winkel", "angle"), m.get("Angle"), 1, "°", group=grp, sym=r"\alpha",
                  eq=r"\alpha = \operatorname{atan2}(-\Delta y,\,\Delta x)")
            if i - 1 < len(rois) and rois[i - 1].get("type") == "line":
                _profile(c, a, i, rois[i - 1], m, lab, u)
        else:
            c.add(f"roi{i}Pixels", lab + "Pixel", m.get("Pixels"), 0, group=grp, sym="n")
            c.add(f"roi{i}Perim", lab + c.t("Umfang", "perimeter"), m.get("Perim."), _nd(m.get("Perim.")), u, group=grp, sym="U")
            c.add(f"roi{i}Circ", lab + c.t("Zirkularität", "circularity"), m.get("Circ."), 3, group=grp, sym="C",
                  eq=r"C = \min\left(1,\,\frac{4\pi A}{U^2}\right)")
            c.add(f"roi{i}IntDen", lab + c.t("Integrierte Dichte", "integrated density"), m.get("IntDen"), 1, group=grp,
                  sym=r"\mathrm{IntDen}", eq=r"\mathrm{IntDen} = A\,\bar{I}")


def _profile(c: Cat, a, i: int, r: dict, m: dict, lab: str, u: str) -> None:
    """Differenzen entlang des Linienprofils: dieselben Abtastwerte wie die Abbildung (sample_line)."""
    d, v = sample_line(a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], int(r.get("width") or 1))
    if v.size < 2:
        return
    d = d * line_scale(a.calib, r["x2"] - r["x1"], r["y2"] - r["y1"])
    first, last = float(v[0]), float(v[-1])
    n = int(v.size)
    grp = "profil"
    c.add(f"roi{i}Points", lab + c.t("Punkte des Profils", "points of the profile"), n, 0, group=grp, sym="N")
    c.add(f"roi{i}Start", lab + c.t("Grauwert am Anfang", "grey value at the start"), first, 1, group=grp, sym="I_1")
    c.add(f"roi{i}End", lab + c.t("Grauwert am Ende", "grey value at the end"), last, 1, group=grp, sym="I_N")
    delta = last - first
    c.add(f"roi{i}Delta", lab + c.t("Differenz Ende - Anfang", "difference end - start"), delta, 1, group=grp, sym=r"\Delta I",
          eq=r"\Delta I = I_N - I_1", eqn=r"\Delta I = " + c.n(last, 1) + " - " + c.n(first, 1) + " = " + c.n(delta, 1))
    if first != 0:
        pct = delta / first * 100.0
        c.add(f"roi{i}DeltaPct", lab + c.t("Änderung Anfang bis Ende", "change from start to end"), pct, 1, "%", group=grp,
              sym=r"\delta I", eq=r"\delta I = 100\,\% \cdot \frac{I_N - I_1}{I_1}",
              eqn=r"\delta I = 100\,\% \cdot \frac{" + c.n(last, 1) + " - " + c.n(first, 1) + "}{" + c.n(first, 1) + "} = " + c.n(pct, 1) + r"\,\%")
    step = float(np.diff(v).mean())
    c.add(f"roi{i}MeanStep", lab + c.t("Mittlere Differenz je Schritt", "mean difference per step"), step, 3, group=grp,
          sym=r"\overline{\Delta I}", eq=r"\overline{\Delta I} = \frac{1}{N-1}\sum_{j=1}^{N-1}(I_{j+1} - I_j) = \frac{I_N - I_1}{N-1}",
          eqn=r"\overline{\Delta I} = \frac{" + c.n(delta, 1) + "}{" + str(n - 1) + "} = " + c.n(step, 3))
    if np.all(v[:-1] != 0):
        rel = float((np.diff(v) / v[:-1]).mean() * 100.0)
        c.add(f"roi{i}MeanStepPct", lab + c.t("Mittlere prozentuale Änderung je Schritt", "mean percent change per step"), rel, 3, "%",
              group=grp, sym=r"\overline{\delta I}",
              eq=r"\overline{\delta I} = \frac{100\,\%}{N-1}\sum_{j=1}^{N-1}\frac{I_{j+1} - I_j}{I_j}")
    length = float(d[-1])
    if length > 0:
        slope = delta / length
        c.add(f"roi{i}Slope", lab + c.t("Mittlere Steigung", "mean slope"), slope, _sig(slope), f"1/{u}", group=grp, sym="m_I",
              eq=r"m_I = \frac{I_N - I_1}{L}", eqn="m_I = \\frac{" + c.n(delta, 1) + "}{" + c.n(length) + "} = " + c.n(slope, _sig(slope)))


# ----------------------------------------------------------------------------- Einstieg
def single(b, a, lang: str, ov: dict | None = None) -> None:
    """Ein Bild: Gruppen und Gleichungen der vorhandenen Werte, dazu alle weiteren Zahlen der Abbildungen und Tabellen."""
    c = Cat(b, lang)
    _image(c, a)
    _threshold(c, a)
    if a.part:
        _particles(c, a)
    if a.grain:
        _grain(c, a)
    if a.phases:
        _phases(c, a)
    if ov:
        _compare(c, a, ov)
    _rois(c, a)


def tag_extra(b, lang: str, eqs=None, eq_keys=None) -> None:
    """Werte der Messunsicherheit und der eigenen Gleichungen in ihre Gruppen; eigene Gleichungen mit ihrer Formel."""
    c = Cat(b, lang)
    for key in [v["key"] for v in b.values if not v.get("group")]:      # ein Bild kann „eq-...“ heissen: dessen Werte haben schon eine Gruppe
        if key.startswith("unc-") or key.startswith("serie-"):
            c.say(key, "unsicherheit")
        elif key.startswith("eq-"):
            c.say(key, "gleichungen")
    ok = [r for r in eqs or [] if r.get("value") is not None]
    for r, key in zip(ok, eq_keys or []):
        c.say(key, "gleichungen", eq=r.get("tex") or "", num=r.get("value"), unit=r.get("unit") or "")


def multi(b, analyses: list, fac: dict, u: str, lang: str, uniq, item_values) -> None:
    """Mehrere Bilder: der ganze Wertekatalog je Bild, Differenz zum ersten Bild, gemeinsame Einheit und Serie der Felder."""
    c = Cat(b, lang)
    seen: set = set()
    with_p = [a for a in analyses if a.part]
    keys = {id(a): uniq(seen, slugify(a.name, 24)) for a in with_p}          # dieselben Schlüssel wie bundle._multi
    for a in analyses:
        if id(a) not in keys:
            keys[id(a)] = uniq(seen, slugify(a.name, 24))
    first = with_p[0] if with_p else None
    for a in with_p[:MAX_ITEMS]:
        _multi_particles(c, a, keys[id(a)], fac[id(a)], u, first if a is not first else None, fac)
    for a in [x for x in analyses if x.grain][:MAX_ITEMS]:
        _multi_grain(c, a, keys[id(a)], fac[id(a)], u)
    names = distinct_names([a.name for a in analyses])
    for a, name in list(zip(analyses, names))[:MAX_ITEMS]:
        _merge_item(c, item_values(a), keys[id(a)], name)
    _series(c, analyses)


def _merge_item(c: Cat, vals: list, k: str, name: str) -> None:
    """Der Katalog eines Bilds als ``<Bild>-<Schlüssel>`` in der Gruppe ``<Bild>: <Gruppe>``. Ein vorhandener Wert bleibt, wie er
    ist, und bekommt nur Gruppe, Symbol und Gleichung; die eingesetzte Gleichung nur, wenn er dieselbe Zahl zeigt."""
    by_key = {v["key"]: v for v in c.b.values}
    rows, info = [], {}
    for v in vals:
        key = f"{k}-{v['key']}"
        if key.endswith(("-eq", "-eqn")):
            continue
        d = {"group": f"{name}: {v['group']}" if v.get("group") else name}
        d.update({f: v[f] for f in ("sym", "eq") if v.get(f)})
        old = by_key.get(key)
        if old is not None:
            if v.get("eqn") and old.get("num") is not None and old["num"] == v.get("num"):
                d["eqn"] = v["eqn"]
        elif key not in c.have:
            rows.append((key, tex_escape(name) + ": " + v["label"], v["latex"], v.get("text", "")))
            d.update({f: v[f] for f in ("eqn", "unit") if v.get(f)})
            if v.get("num") is not None:
                d["num"] = v["num"]
            c.have.add(key)
        else:
            continue
        info[key] = d
    c.b.add_values(rows)
    c.b.describe_values(info)


def _multi_particles(c: Cat, a, k: str, f: float, u: str, ref, fac: dict) -> None:
    s = a.part["summary"]
    nm = a.name
    sc = lambda v: None if v is None else v * f          # noqa: E731
    c.say(f"{k}-n", "bilder", "N", num=s["Count"])
    c.say(f"{k}-areaFrac", "bilder", "f_A", r"f_A = 100\,\% \cdot \frac{A_P}{A_R}", num=s["AreaFraction"], unit="%")
    c.say(f"{k}-D50", "bilder", "D_{50}", num=sc(s.get("D50")), unit=u)
    nd = _nd(sc(s.get("MeanECD")))
    if abs(f - 1.0) > 1e-12:                             # der Katalog des Bilds steht in dessen Einheit, der Vergleich in der gemeinsamen
        c.add(f"{k}-vgl-meanECD", f"{nm}: " + c.t(f"mittlerer ECD in {u}", f"mean ECD in {u}"), sc(s.get("MeanECD")), nd, u, group="bilder",
              sym=r"\bar{d}", eq=_mean_eq("d", r"d_i = 2\sqrt{A_i/\pi}"))
        c.add(f"{k}-vgl-sdECD", f"{nm}: " + c.t(f"Std.-Abw. ECD in {u}", f"SD of ECD in {u}"), sc(s.get("SDECD")), nd, u, group="bilder",
              sym="s_d", eq=_sd_eq("d"))
        for q in ("D10", "D90", "Dv10", "Dv50", "Dv90"):
            c.add(f"{k}-vgl-{q}", f"{nm}: {q} in {u}", sc(s.get(q)), nd, u, group="bilder",
                  sym=("D_{v" + q[2:] if q.startswith("Dv") else "D_{" + q[1:]) + "}")
    if ref is None:
        return
    r0 = ref.part["summary"]
    base = ref.name
    d0, d1 = None if r0.get("D50") is None else r0["D50"] * fac[id(ref)], sc(s.get("D50"))
    if d0 is not None and d1 is not None:
        c.add(f"{k}-D50-delta", f"{nm}: " + c.t(f"D50, Differenz zu {base}", f"D50, difference to {base}"), d1 - d0, nd, u, group="bilder",
              sym=r"\Delta D_{50}", eq=r"\Delta D_{50} = D_{50} - D_{50,1}",
              eqn=r"\Delta D_{50} = " + c.n(d1) + " - " + c.n(d0) + " = " + c.n(d1 - d0))
        if d0:
            c.add(f"{k}-D50-pct", f"{nm}: " + c.t(f"D50, Änderung gegen {base}", f"D50, change against {base}"), (d1 - d0) / d0 * 100.0, 1, "%",
                  group="bilder", sym=r"\delta D_{50}", eq=r"\delta D_{50} = 100\,\% \cdot \frac{D_{50} - D_{50,1}}{D_{50,1}}",
                  eqn=r"\delta D_{50} = 100\,\% \cdot \frac{" + c.n(d1) + " - " + c.n(d0) + "}{" + c.n(d0) + "} = "
                  + c.n((d1 - d0) / d0 * 100.0, 1) + r"\,\%")
    f0, f1 = r0.get("AreaFraction"), s.get("AreaFraction")
    if f0 is not None and f1 is not None:
        c.add(f"{k}-areaFrac-delta", f"{nm}: " + c.t(f"Flächenanteil, Differenz zu {base}", f"area fraction, difference to {base}"), f1 - f0, 2,
              c.t("Prozentpunkte", "percentage points"), group="bilder", sym=r"\Delta f_A", eq=r"\Delta f_A = f_A - f_{A,1}",
              eqn=r"\Delta f_A = " + c.n(f1, 2) + " - " + c.n(f0, 2) + " = " + c.n(f1 - f0, 2))
        if f0:
            c.add(f"{k}-areaFrac-pct", f"{nm}: " + c.t(f"Flächenanteil, Änderung gegen {base}", f"area fraction, change against {base}"),
                  (f1 - f0) / f0 * 100.0, 1, "%", group="bilder", sym=r"\delta f_A",
                  eq=r"\delta f_A = 100\,\% \cdot \frac{f_A - f_{A,1}}{f_{A,1}}")


def _multi_grain(c: Cat, a, k: str, f: float, u: str) -> None:
    """Die Sehnenlänge in der gemeinsamen Einheit; alles andere zur Korngrösse steht im Katalog des Bilds."""
    it = a.grain.get("intercept") or {}
    if it.get("lbar") and abs(f - 1.0) > 1e-12:
        lb = it["lbar"] * f
        c.add(f"{k}-vgl-grainLbar", f"{a.name}: " + c.t(f"mittlere Sehnenlänge in {u}", f"mean lineal intercept in {u}"), lb, _nd(lb), u,
              group="bilder", sym=r"\bar\ell", eq=r"\bar\ell = \frac{L}{P}")


_CI = r"\Delta = t_{0.975,\,n-1}\,\frac{s}{\sqrt{n}}"
_SMEAN = r"\bar{x} = \frac{1}{n}\sum_j x_j"
_SSD = r"s = \sqrt{\frac{1}{n-1}\sum_j (x_j - \bar{x})^2}"


def _series(c: Cat, analyses: list) -> None:
    """Mittelwert, Standardabweichung und 95-%-Bereich über die Felder: dieselben Reihen wie die Tabellen des Berichts."""
    gr = [a for a in analyses if a.grain]
    ser = GR.series([a.grain for a in gr]) if gr else None
    for mk, tag, de, en in (("intercept", "G", "G (Linienschnitt)", "G (intercept)"), ("planimetric", "Gpl", "G (Planimetrie)", "G (planimetric)")):
        s = (ser or {}).get(mk)
        if not s:
            continue
        name = c.t(de, en)
        c.add(f"felder-grain{tag}-n", name + c.t(": Felder", ": fields"), s["n"], 0, group="serie", sym="n")
        c.add(f"felder-grain{tag}-mean", name + c.t(": Mittelwert", ": mean"), s["G_mean"], 2, group="serie", sym=r"\bar{G}", eq=_SMEAN)
        c.add(f"felder-grain{tag}-sd", name + c.t(": Standardabweichung", ": standard deviation"), s["G_sd"], 2, group="serie", sym="s_G", eq=_SSD)
        c.add(f"felder-grain{tag}-ci", name + c.t(": 95-%-Bereich", ": 95 % interval"), s["G_ci95"], 2, group="serie", sym=r"\Delta_G", eq=_CI)
        c.add(f"felder-grain{tag}-relacc", name + c.t(": relative Genauigkeit", ": relative accuracy"), s.get("rel_acc_pct"), 1, "%", group="serie",
              sym=r"\%\mathrm{RA}", eq=r"\%\mathrm{RA} = 100\,\% \cdot \frac{\Delta}{\bar{x}}")
    ph = [a for a in analyses if a.phases]
    if not ph:
        return
    names = [r["name"] for r in ph[0].phases["rows"]]
    same = [a for a in ph if [r["name"] for r in a.phases["rows"]] == names]
    pser = PH.series([a.phases for a in same])
    for i, x in enumerate((pser or {}).get("rows", [])[:MAX_ITEMS], 1):
        nm = x["name"]
        c.add(f"felder-phase{i}-n", f"{nm}: " + c.t("Felder", "fields"), x["n"], 0, group="serie", sym="n")
        c.add(f"felder-phase{i}-mean", f"{nm}: " + c.t("mittlerer Flächenanteil", "mean area fraction"), x["mean"], 2, "%", group="serie",
              sym=r"\bar{f}", eq=_SMEAN)
        c.add(f"felder-phase{i}-sd", f"{nm}: " + c.t("Standardabweichung", "standard deviation"), x["sd"], 2, "%", group="serie", sym="s_f", eq=_SSD)
        c.add(f"felder-phase{i}-ci", f"{nm}: " + c.t("95-%-Bereich", "95 % interval"), x["ci95"], 2, "%", group="serie", sym=r"\Delta_f", eq=_CI)
