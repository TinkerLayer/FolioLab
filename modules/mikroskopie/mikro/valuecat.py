"""Berichtswerte der Mikroskopie: alles, was Abbildungen, Legenden und Tabellen zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie die Abbildungen (measure.particles, measure.measure, grain.analyze,
phases.analyze, compare.stats); hier wird nichts auf einem zweiten Weg gerechnet. Bestehende Werte behalten Schlüssel und
Text und bekommen nur Gruppe, Symbol, Gleichung und die genaue Zahl. Gleichungen geben wieder, was der Code tut.
"""
from __future__ import annotations

import math
import re

import numpy as np

from labbundle import distinct_names, slugify, tex_escape

from . import grain as GR
from . import phases as PH
from .measure import full_mask, gray_of, line_scale, sample_line, wquantile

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

    def g(self, v, digits: int = 4) -> str:
        """Zahl mit mindestens ``digits`` gültigen Ziffern (kleine Dichten, grosse Summen)."""
        v = float(v)
        return self.n(v, _sig(v, digits)) if math.isfinite(v) else str(v)

    def p(self, v, digits: int = 4) -> str:
        """Wie g, negativ in Klammern: für Summen und Differenzen in einer Gleichung."""
        t = self.g(v, digits)
        return f"({t})" if float(v) < 0 else t

    def add(self, key, label, value, nd=2, unit="", needs=None, group="", sym="", eq="", eqn="", kind="") -> bool:
        if key in self.have or value is None:
            return False
        info = {k: v for k, v in (("group", self.group(group) if group else ""), ("sym", sym), ("eq", eq), ("eqn", eqn),
                                  ("kind", kind)) if v}
        done = self.b.add_value(key, tex_escape(label), value, nd, unit, needs=list(needs) if needs else None, **info)
        if done:
            self.have.add(key)
        return done

    def say(self, key, group="", sym="", eq="", eqn="", num=None, unit="", kind="") -> None:
        if key not in self.have:
            return
        d = {k: v for k, v in (("group", self.group(group) if group else ""), ("sym", sym), ("eq", eq), ("eqn", eqn),
                               ("unit", unit), ("kind", kind)) if v}
        if num is not None:
            d["num"] = num
        self.b.describe_values({key: d})


# ----------------------------------------------------------------------------- Bild, Schwelle
def _scale_line(a):
    """(L, N), wenn die Pixelgrösse nachweislich aus einer Linie über eine bekannte Länge stammt (wie uncertainty.scale_inputs)."""
    cal = ((a.state or {}).get("unc") or {}).get("cal") if isinstance((a.state or {}).get("unc"), dict) else None
    if not isinstance(cal, dict) or cal.get("mode") != "line":
        return None
    try:
        L, N = float(cal.get("L") or 0), float(cal.get("N") or 0)
    except (TypeError, ValueError):
        return None
    return (L, N) if L > 0 and N > 0 and abs(L / N - a.calib.pw) <= 1e-6 * a.calib.pw else None


def _image(c: Cat, a) -> None:
    u = _unit(a)
    st, cal = a.proc.stack, a.calib
    if cal.calibrated and cal.square:
        line = _scale_line(a)
        if line:
            c.say("px", "bild", r"p", r"p = \frac{L}{N}", r"p = \frac{" + c.g(line[0]) + "}{" + c.g(line[1]) + "} = " + c.g(cal.pw, 5),
                  num=cal.pw, unit=f"{u}/px")
        else:
            c.say("px", "bild", r"p", num=cal.pw, unit=f"{u}/px", kind="input")
    else:
        c.say("px", "bild", r"p_x \times p_y", kind="input")
    if cal.calibrated and not cal.square:
        c.add("pxW", c.t("Pixelbreite", "Pixel width"), cal.pw, _sig(cal.pw, 4), f"{u}/px", group="bild", sym="p_x", kind="input")
        c.add("pxH", c.t("Pixelhöhe", "Pixel height"), cal.ph, _sig(cal.ph, 4), f"{u}/px", group="bild", sym="p_y", kind="input")
    c.say("imgW", "bild", "W", r"W = n_x\,p_x", "W = " + str(st.width) + r" \cdot " + c.g(cal.pw, 5) + " = " + c.g(st.width * cal.pw),
          num=st.width * cal.pw, unit=u)
    c.say("imgH", "bild", "H", r"H = n_y\,p_y", "H = " + str(st.height) + r" \cdot " + c.g(cal.ph, 5) + " = " + c.g(st.height * cal.ph),
          num=st.height * cal.ph, unit=u)
    c.add("imgWpx", c.t("Bildbreite in Pixeln", "Image width in pixels"), st.width, 0, "px", group="bild", sym="n_x", kind="count")
    c.add("imgHpx", c.t("Bildhöhe in Pixeln", "Image height in pixels"), st.height, 0, "px", group="bild", sym="n_y", kind="count")


def _thr_eqs(c: Cat, thr: dict) -> dict:
    """Gleichungen der automatischen Schwelle, wie threshold.auto_range rechnet: T aus der Klasse k, dann die Grenzen."""
    t, b, k = thr["value"], thr["hist_bw"], thr["level"]
    eight = thr.get("bitdepth") == 8
    method = re.sub(r"[^a-z]", "", str(thr.get("method") or ""))
    out = {"T": (r"T = I_0 + (k + 1)\,b,\quad k = k_{\mathrm{" + method + r"}}(h)",
                 "T = " + c.p(thr["hist_lo"], 5) + " + (" + str(k) + r" + 1) \cdot " + c.g(b, 5) + " = " + c.g(t, 5))}
    if thr.get("dark"):
        lo_r, lo_n = "T", c.g(thr["lo"], 5)
        if eight:
            hi_r, hi_n = r"\max(I_{\max},\,255)", r"\max(" + c.g(thr["img_max"], 5) + r",\,255) = " + c.g(thr["hi"], 5)
        else:
            hi_r, hi_n = r"I_{\max}", c.g(thr["hi"], 5)
    else:
        if eight:
            lo_r, lo_n = r"\min(I_{\min},\,0)", r"\min(" + c.g(thr["img_min"], 5) + r",\,0) = " + c.g(thr["lo"], 5)
            hi_r, hi_n = "T - 1", c.g(t, 5) + " - 1 = " + c.g(thr["hi"], 5)
        else:
            lo_r, lo_n = r"I_{\min}", c.g(thr["lo"], 5)
            hi_r, hi_n = r"T - 10^{-6}\,b", c.g(t, 5) + r" - 10^{-6} \cdot " + c.g(b, 5) + " = " + c.g(thr["hi"], 5)
    out["lo"] = ("T_u = " + lo_r, "T_u = " + lo_n)
    out["hi"] = ("T_o = " + hi_r, "T_o = " + hi_n)
    out["range"] = (r"[T_u,\,T_o] = [" + lo_r + r",\," + hi_r + "]", r"[T_u,\,T_o] = [" + c.g(thr["lo"], 5) + r",\," + c.g(thr["hi"], 5) + "]")
    return out


def _threshold(c: Cat, a) -> None:
    thr = a.proc.thr
    if not thr:
        return
    need = ["schwelle"]
    auto = bool(thr.get("method")) and thr.get("value") is not None and thr.get("hist_bw") is not None
    q = _thr_eqs(c, thr) if auto else {}
    info = (lambda w: {"eq": q[w][0], "eqn": q[w][1]}) if auto else (lambda w: {"kind": "input"})
    c.say("thr", "schwelle", r"[T_u, T_o]", **info("range"))
    c.say("thrMethod", "schwelle", kind="input")
    c.add("thrLo", c.t("Untere Schwelle", "Lower threshold"), thr.get("lo"), 1, needs=need, group="schwelle", sym="T_u", **info("lo"))
    c.add("thrHi", c.t("Obere Schwelle", "Upper threshold"), thr.get("hi"), 1, needs=need, group="schwelle", sym="T_o", **info("hi"))
    if thr.get("value") is not None:
        c.add("thrValue", c.t("Schwellenwert im Histogramm", "Threshold value in the histogram"), thr["value"], 1,
              needs=need, group="schwelle", sym="T", **info("T"))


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


def _mean_eqn(c: Cat, sym: str, swx: float, sw: float, m: float, f: float = 1.0) -> str:
    """Mittelwert mit den Summen; f: Umrechnung in die gemeinsame Einheit mehrerer Bilder."""
    pre = "" if f == 1.0 else c.g(f, 4) + r" \cdot "
    return r"\bar{" + sym + "} = " + pre + r"\frac{" + c.g(swx, 5) + "}{" + c.g(sw, 5) + "} = " + c.g(m * f, 5 if abs(m * f) >= 1000 else 4)


def _sd_eqn(c: Cat, sym: str, x, w, m: float, sd: float, f: float = 1.0) -> str:
    sw = float(w.sum())
    pre = "" if f == 1.0 else c.g(f, 4) + r" \cdot "
    return ("s_{" + sym + "} = " + pre + r"\sqrt{\frac{" + c.g(float((w * (x - m) ** 2).sum()), 5) + "}{" + c.g(sw - float((w * w).sum()) / sw, 5)
            + "}} = " + c.g(sd * f, 4))


def _one_particle(c: Cat, key: str, i: int, r: dict, cal, sym: str, define: str) -> tuple:
    """(Gleichung, eingesetzt) eines einzelnen Partikels aus seiner Tabellenzeile."""
    ix = "_{" + str(i) + "}"
    eq = define.replace("_i", ix).replace(",i}", "," + str(i) + "}") if define else ""
    A, U = r.get("Area"), r.get("Perim.")
    if key == "Area":
        return eq, "A" + ix + " = " + str(r["Pixels"]) + r" \cdot " + c.g(cal.pw, 5) + r" \cdot " + c.g(cal.ph, 5) + " = " + c.g(A)
    if key == "ECD":
        return eq, "d" + ix + r" = 2\sqrt{" + c.g(A) + r"/\pi} = " + c.g(r["ECD"])
    if key == "Perim":
        return "U" + ix + r" = \sum_c \ell_c", "U" + ix + r" = \sum_c \ell_c = " + c.g(U)
    if key == "Circ":
        return eq, "C" + ix + r" = \min\left(1,\,\frac{4\pi \cdot " + c.g(A) + "}{" + c.g(U) + r"^2}\right) = " + c.g(r["Circ."], 3)
    if key == "Feret":
        s = _sub(sym) + ix
        return s + r" = \max_{P,Q \in H" + ix + "} |PQ|", s + r" = \max_{P,Q \in H" + ix + "} |PQ| = " + c.g(r["Feret"])
    if key == "AR":
        return eq, r"\mathrm{AR}" + ix + " = " + c.g(r["Major"]) + "/" + c.g(r["Minor"]) + " = " + c.g(r["AR"], 3)
    if key == "Solidity":
        return eq, "S" + ix + r" = \min\left(1,\,\frac{" + c.g(A) + "}{" + c.g(r["_hull"]) + r"}\right) = " + c.g(r["Solidity"], 3)
    return eq, ""


def _particles(c: Cat, a) -> None:
    s, rows = a.part["summary"], a.part["rows"]
    u = _unit(a)
    ua = u + "²"
    need = ["partikel"]
    c.say("n", "anzahl", "N", num=s["Count"], kind="count")
    c.say("areaFrac", "anzahl", "f_A", r"f_A = 100\,\% \cdot \frac{A_P}{A_R}",
          r"f_A = 100\,\% \cdot \frac{" + c.n(s.get("ForegroundArea") or 0) + "}{" + c.n(s["RegionArea"]) + "} = "
          + c.n(s["AreaFraction"], 2) + r"\,\%", num=s["AreaFraction"], unit="%")
    if s.get("CountCorrected") is not None:
        c.say("nCorr", "anzahl", "N_c", r"N_c = \sum_i w_i,\quad " + _EDGE,
              r"N_c = \sum_{i=1}^{" + str(len(rows)) + "} w_i = " + c.g(s["CountCorrected"]), num=s.get("CountCorrected"))
    ra = s.get("RegionArea")
    c.add("regionArea", c.t("Ausgewertete Fläche", "Analysed area"), ra, _nd(ra), ua, needs=need, group="anzahl", sym="A_R",
          eq=r"A_R = n_R\,p_x p_y",
          eqn="A_R = " + str(a.part.get("region_px")) + r" \cdot " + c.g(a.calib.pw, 5) + r" \cdot " + c.g(a.calib.ph, 5) + " = " + c.g(ra))
    fg = s.get("ForegroundArea")
    c.add("fgArea", c.t("Fläche aller Partikel (mit Rand)", "Area of all particles (with border)"), fg, _nd(fg), ua, needs=need,
          group="anzahl", sym="A_P", eq=r"A_P = \sum_k A_k",
          eqn=r"A_P = \sum_{k=1}^{" + str(len(a.part.get("fg_areas") or [])) + "} A_k = " + c.g(fg or 0))
    ta = s.get("TotalArea")
    c.add("totalArea", c.t("Fläche der vermessenen Partikel", "Area of the measured particles"), ta, _nd(ta), ua, needs=need,
          group="anzahl", sym=r"A_{\mathrm{mess}}", eq=r"A_{\mathrm{mess}} = \sum_i A_i",
          eqn=r"A_{\mathrm{mess}} = \sum_{i=1}^{" + str(len(rows)) + "} A_i = " + c.g(ta or 0))
    dens = s.get("Density")
    c.add("density", c.t("Teilchendichte", "Particle density"), dens, _sig(dens), f"1/{ua}", needs=need, group="anzahl",
          sym="N_A", eq=r"N_A = \frac{\sum_i w_i}{A_R}",
          eqn=r"N_A = \frac{" + c.g(s.get("CountCorrected") or 0) + "}{" + c.g(ra or 0) + "} = " + c.g(dens or 0))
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
        sw = float(w.sum())
        m_eqn = _mean_eqn(c, sym, float((w * x).sum()), sw, m)
        s_eqn = _sd_eqn(c, sym, x, w, m, sd) if sd is not None else ""
        c.say(mk, grp, r"\bar{" + sym + "}", _mean_eq(sym, define), m_eqn, num=m, unit=unit)
        c.add(mk, f"{name}: " + c.t("Mittelwert", "mean"), m, nd, unit, needs=need, group=grp, sym=r"\bar{" + sym + "}",
              eq=_mean_eq(sym, define), eqn=m_eqn)
        c.say(sk, grp, "s_{" + sym + "}", _sd_eq(sym), s_eqn, num=sd, unit=unit)
        c.add(sk, f"{name}: " + c.t("Standardabweichung", "standard deviation"), sd, nd, unit, needs=need, group=grp,
              sym="s_{" + sym + "}", eq=_sd_eq(sym), eqn=s_eqn)
        med = wquantile(x, w, (0.5,))[0]
        c.add("median" + key, f"{name}: Median", med, nd, unit, needs=need, group=grp, sym=r"\tilde{" + sym + "}",
              eq=r"\tilde{" + sym + r"} = " + sym + r"(P = " + c.n(0.5, 1) + r"),\quad " + _WQ,
              eqn=r"\tilde{" + sym + r"} = " + sym + r"(P = " + c.n(0.5, 1) + r";\ n = " + str(x.size) + r",\ S_n = " + c.g(sw, 5) + ") = " + c.g(med))
        c.add("min" + key, f"{name}: Minimum", float(x.min()), nd, unit, needs=need, group=grp, sym=_sub(sym) + r"_{\min}",
              eq=_sub(sym) + r"_{\min} = \min_i " + _sub(sym) + "_i",
              eqn=_sub(sym) + r"_{\min} = \min_{i \le " + str(x.size) + "} " + _sub(sym) + "_i = " + c.g(float(x.min())))
        c.add("max" + key, f"{name}: Maximum", float(x.max()), nd, unit, needs=need, group=grp, sym=_sub(sym) + r"_{\max}",
              eq=_sub(sym) + r"_{\max} = \max_i " + _sub(sym) + "_i",
              eqn=_sub(sym) + r"_{\max} = \max_{i \le " + str(x.size) + "} " + _sub(sym) + "_i = " + c.g(float(x.max())))
        if m and sd is not None:
            cv = sd / m * 100.0
            c.add("cv" + key, f"{name}: " + c.t("Variationskoeffizient", "coefficient of variation"), cv, 1, "%", needs=need,
                  group=grp, sym=r"\mathrm{CV}_{" + sym + "}",
                  eq=r"\mathrm{CV}_{" + sym + r"} = 100\,\% \cdot \frac{s_{" + sym + r"}}{\bar{" + sym + "}}",
                  eqn=r"\mathrm{CV}_{" + sym + r"} = 100\,\% \cdot \frac{" + c.n(sd, _sig(sd)) + "}{" + c.n(m, _sig(m)) + "} = "
                  + c.n(cv, 1) + r"\,\%")
    _quantiles(c, s, u, rows)
    for i, r in enumerate(rows[:MAX_ITEMS], 1):
        for key, col, _stem, _grp, de, en, sym, kind, define in _QTY:
            if key not in _PER_PARTICLE or r.get(col) is None:
                continue
            name = c.t(de, en)
            label = c.t(f"Partikel {i}: ", f"Particle {i}: ") + name
            eq, eqn = _one_particle(c, key, i, r, a.calib, sym, define)
            c.add(f"p{i}{key}", label, r[col], _qty_nd(kind, r[col]), {"len": u, "area": ua}.get(kind, ""), needs=need,
                  group="einzeln", sym=_sub(sym) + "_{" + str(i) + "}", eq=eq, eqn=eqn)


def _quantiles(c: Cat, s: dict, u: str, rows: list) -> None:
    ecd = np.array([r["ECD"] for r in rows], dtype=float)         # dieselben Reihen wie measure.particles
    wts = np.array([r["Weight"] for r in rows], dtype=float)
    for pre, sym, weight, tag in (("D", "D", "w_i", "Q0"), ("Dv", "D_v", r"w_i d_i^3", "Q3")):
        sn = float((wts if pre == "D" else wts * ecd ** 3).sum())
        for q in (10, 50, 90):
            key = f"{pre}{q}"
            sy = (r"D_{v" if pre == "Dv" else r"D_{") + str(q) + "}"
            val = s.get(key)
            c.say(key, "quantile", sy, sy + r":\ P = " + c.n(q / 100, 2) + r",\quad P_i = \frac{S_i - g_i/2}{S_n},\quad g_i = "
                  + weight, (sy + r" = D(P = " + c.n(q / 100, 2) + r";\ n = " + str(ecd.size) + r",\ S_n = " + c.g(sn, 5) + ") = " + c.g(val))
                  if val is not None else "", num=val, unit=u)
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
          needs=need, group="korn", sym=r"f_{\mathrm{KG}}", eq=r"f_{\mathrm{KG}} = 100\,\% \cdot \frac{n_{\mathrm{KG}}}{n}",
          eqn=r"f_{\mathrm{KG}} = 100\,\% \cdot \frac{" + str(g.get("boundary_px")) + "}{" + str(g["width_px"] * g["height_px"]) + "} = "
          + c.n(g.get("boundary_fraction") or 0, 2) + r"\,\%")
    ai, bi = GR.EQ_INTERCEPT
    ap, bp = GR.EQ_PLANIMETRIC
    if it:
        nl = it.get("n_lines")
        c.say("grainP", "korn", "P", r"P = \sum_j P_j", r"P = \sum_{j=1}^{" + str(nl) + "} P_j = " + str(it["P"]), num=it["P"])
        c.say("grainL", "korn", "L", r"L = \sum_j L_j", r"L = \sum_{j=1}^{" + str(nl) + "} L_j = " + c.g(it["L"], 5), num=it["L"], unit=u)
        c.add("grainLines", c.t("Zahl der Prüflinien", "Number of test lines"), it.get("n_lines"), 0, needs=need, group="korn",
              sym="n_L", kind="count")
        if it.get("lbar") is not None:
            c.say("grainLbar", "korn", r"\bar\ell", r"\bar\ell = \frac{L}{P}",
                  r"\bar\ell = \frac{" + c.n(it["L"]) + "}{" + str(it["P"]) + "} = " + c.n(it["lbar"]), num=it["lbar"], unit=u)
            c.add("grainPL", c.t("Schnittpunkte je Länge", "Intercepts per length"), it.get("PL"), _sig(it.get("PL")), f"1/{u}",
                  needs=need, group="korn", sym="P_L", eq=r"P_L = \frac{P}{L}",
                  eqn=r"P_L = \frac{" + str(it["P"]) + "}{" + c.g(it["L"], 5) + "} = " + c.g(it.get("PL")))
            if it.get("lbar_mm") is not None:                # nur mit einer Längeneinheit (grain.metres_per)
                fmm = GR.metres_per(g["unit"]) * 1000.0
                c.add("grainLbarMm", c.t("Mittlere Sehnenlänge in mm", "Mean lineal intercept in mm"), it.get("lbar_mm"),
                      _sig(it.get("lbar_mm"), 4), "mm", needs=need, group="korn", sym=r"\bar\ell_{\mathrm{mm}}",
                      eq=r"\bar\ell_{\mathrm{mm}} = \bar\ell\,f_{\mathrm{mm}}",
                      eqn=r"\bar\ell_{\mathrm{mm}} = " + c.g(it["lbar"]) + r" \cdot " + c.g(fmm, 4) + " = " + c.g(it["lbar_mm"]))
        if it.get("G") is not None:
            c.say("grainG", "korn", "G", "G = " + c.n(ai, 4) + r"\,\lg(\bar\ell/\mathrm{mm}) " + _signed(c, bi, 3),
                  "G = " + c.n(ai, 4) + r"\,\lg(" + c.n(it["lbar_mm"], _sig(it["lbar_mm"], 4)) + ") " + _signed(c, bi, 3) + " = "
                  + c.n(it["G"], 2), num=it["G"])
    if pl:
        c.say("grainN", "korn", "N", r"N = N_{\mathrm{innen}} + \frac{N_{\mathrm{Rand}}}{2}",
              r"N = " + str(pl["N_in"]) + " + " + str(pl["N_int"]) + "/2 = " + c.n(pl["N"], 1), num=pl["N"])
        c.add("grainNin", c.t("Körner innen", "Grains inside"), pl.get("N_in"), 0, needs=need, group="korn",
              sym=r"N_{\mathrm{innen}}", kind="count")
        c.add("grainNint", c.t("Körner am Rand", "Grains intercepted"), pl.get("N_int"), 0, needs=need, group="korn",
              sym=r"N_{\mathrm{Rand}}", kind="count")
        c.add("grainA", c.t("Fläche des Zählrahmens", "Area of the counting frame"), pl.get("A"), _nd(pl.get("A")), u + "²",
              needs=need, group="korn", sym="A", eq=r"A = n_x n_y\,p_x p_y",
              eqn="A = " + str(g["width_px"]) + r" \cdot " + str(g["height_px"]) + r" \cdot " + c.g(a.calib.pw, 5) + r" \cdot "
              + c.g(a.calib.ph, 5) + " = " + c.g(pl.get("A")))
        if pl.get("NA") is not None:
            if pl.get("NA_mm2") is not None:
                fmm = GR.metres_per(g["unit"]) * 1000.0      # wie grain.analyze: N_A je mm²
                c.say("grainNA", "korn", "N_A", r"N_A = \frac{N}{A}",
                      r"N_A = \frac{" + c.g(pl["N"]) + "}{" + c.g(pl["A"]) + r" \cdot (" + c.g(fmm, 4) + ")^2} = " + c.g(pl["NA_mm2"]),
                      num=pl["NA_mm2"], unit="1/mm²")
            else:
                c.say("grainNA", "korn", "N_A", r"N_A = \frac{N}{A}",
                      r"N_A = \frac{" + c.g(pl["N"]) + "}{" + c.g(pl["A"]) + "} = " + c.g(pl["NA"]), num=pl["NA"], unit="1/px²")
            c.add("grainAbar", c.t("Mittlere Kornfläche", "Mean grain area"), pl.get("abar"), _sig(pl.get("abar")), u + "²", needs=need,
                  group="korn", sym=r"\bar{A}", eq=r"\bar{A} = \frac{A}{N}",
                  eqn=r"\bar{A} = \frac{" + c.g(pl["A"]) + "}{" + c.g(pl["N"]) + "} = " + c.g(pl.get("abar")))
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
          sym="n", kind="count")
    if ph.get("grid_points"):
        c.add("phaseGridPoints", c.t("Rasterpunkte", "Grid points"), ph["grid_points"], 0, needs=need, group="phasen", sym="P", kind="count")
    for i, r in enumerate(ph["rows"][:MAX_ITEMS], 1):
        nm = r["name"]
        sym = "f_{" + str(i) + "}"
        c.say(f"phase{i}Frac", "phasen", sym, sym + r" = 100\,\% \cdot \frac{n_{" + str(i) + "}}{n}",
              sym + r" = 100\,\% \cdot \frac{" + str(r["pixels"]) + "}{" + str(n_px) + "} = " + c.n(r["fraction"], 2) + r"\,\%",
              num=r["fraction"], unit="%")
        c.add(f"phase{i}Lo", f"{nm}: " + c.t("untere Grauwertgrenze", "lower grey-value limit"), r["lo"], 1, needs=need, group="phasen",
              sym="I_{u," + str(i) + "}", kind="input")
        c.add(f"phase{i}Hi", f"{nm}: " + c.t("obere Grauwertgrenze", "upper grey-value limit"), r["hi"], 1, needs=need, group="phasen",
              sym="I_{o," + str(i) + "}", kind="input")
        c.add(f"phase{i}Pixels", f"{nm}: Pixel", r["pixels"], 0, needs=need, group="phasen", sym="n_{" + str(i) + "}", kind="count")
        p = r.get("points")
        if p:
            _point_values(c, f"phase{i}", nm, str(i), p, ph["grid_points"], need)
    rest = ph["rest"]
    c.say("phaseRest", "phasen", r"f_R", r"f_R = 100\,\% \cdot \frac{n_R}{n}",
          r"f_R = 100\,\% \cdot \frac{" + str(rest["pixels"]) + "}{" + str(n_px) + "} = " + c.n(rest["fraction"], 2) + r"\,\%",
          num=rest["fraction"], unit="%")
    c.add("phaseRestPixels", c.t("Rest: Pixel", "Rest: pixels"), rest["pixels"], 0, needs=need, group="phasen", sym="n_R", kind="count")
    if rest.get("points"):
        _point_values(c, "phaseRest", "Rest", "R", rest["points"], ph["grid_points"], need, frac_key="phaseRestPoints")


def _point_values(c: Cat, stem: str, name: str, idx: str, p: dict, total: int, need: list, frac_key: str = "") -> None:
    sym = "P_{P," + idx + "}"
    eq = sym + r" = 100\,\% \cdot \frac{P_{" + idx + "}}{P}"
    eqn = sym + r" = 100\,\% \cdot \frac{" + str(p["count"]) + "}{" + str(total) + "} = " + c.n(p["fraction"], 1) + r"\,\%"
    key = frac_key or f"{stem}Points"
    pv = p["count"] / total                              # wie phases.analyze
    c.say(key, "phasen", sym, eq, eqn, num=p["fraction"], unit="%")
    c.add(key, f"{name}: " + c.t("Punktanteil", "point fraction"), p["fraction"], 1, "%", needs=need, group="phasen", sym=sym, eq=eq, eqn=eqn)
    c.add(f"{stem}PointCount", f"{name}: " + c.t("Treffer im Raster", "grid hits"), p["count"], 0, needs=need, group="phasen",
          sym="P_{" + idx + "}", kind="count")
    c.add(f"{stem}PointSE", f"{name}: " + c.t("Standardfehler des Punktanteils", "standard error of the point fraction"), p["se"], 1, "%",
          needs=need, group="phasen", sym=r"\sigma_{P," + idx + "}",
          eq=r"\sigma_{P," + idx + r"} = 100\,\% \cdot \sqrt{\frac{p(1-p)}{P}},\quad p = \frac{P_{" + idx + "}}{P}",
          eqn=r"\sigma_{P," + idx + r"} = 100\,\% \cdot \sqrt{\frac{" + c.g(pv) + r" \cdot (1 - " + c.g(pv) + ")}{" + str(total) + r"}} = "
          + c.n(p["se"], 1) + r"\,\%")


# ----------------------------------------------------------------------------- Vergleichsverteilung
def _compare(c: Cat, a, ov: dict) -> None:
    u = _unit(a)
    si, sd = ov["s_img"], ov["s_ds"]
    cn = ov["cmp"].get("name") or ""
    need = ["partikel", "quantile"]
    c.say("cmpN", "vergleich", r"n_V", num=sd["n"], kind="count")
    dv = np.asarray(ov["vals"], dtype=float)
    dv = dv[np.isfinite(dv)]                             # wie compare.stats (Gewicht 1 je Wert)
    for k in ("D10", "D50", "D90", "Dv10", "Dv50", "Dv90"):
        q3 = k.startswith("Dv")
        sy = (r"D_{v" + k[2:] if q3 else r"D_{" + k[1:]) + r",V}"
        pq = c.n(int(k[-2:]) / 100, 2)
        sn = float((dv ** 3).sum()) if q3 else float(dv.size)
        val = sd.get(k)
        c.say(f"cmp{k}", "vergleich", sy, sy + r":\ P = " + pq + r",\quad P_j = \frac{S_j - g_j/2}{S_n},\quad g_j = " + ("d_j^3" if q3 else "1"),
              (sy + r" = D(P = " + pq + r";\ n = " + str(dv.size) + r",\ S_n = " + c.g(sn, 5) + ") = " + c.g(val)) if val is not None else "",
              num=val, unit=u)
    nd = _nd(sd.get("D50"))
    c.add("cmpMean", f"{cn}: " + c.t("Mittelwert (Q0)", "mean (Q0)"), sd.get("mean"), nd, u, needs=need, group="vergleich",
          sym=r"\bar{d}_V", eq=r"\bar{d}_V = \frac{1}{n_V}\sum_j d_j",
          eqn=(r"\bar{d}_V = \frac{" + c.g(float(dv.sum()), 5) + "}{" + str(dv.size) + "} = " + c.g(sd["mean"])) if sd.get("mean") is not None else "")
    c.add("cmpSD", f"{cn}: " + c.t("Standardabweichung (Q0)", "standard deviation (Q0)"), sd.get("sd"), nd, u, needs=need,
          group="vergleich", sym="s_V", eq=r"s_V = \sqrt{\frac{\sum_j (d_j - \bar{d}_V)^2}{n_V - 1}}",
          eqn=(r"s_V = \sqrt{\frac{" + c.g(float(((dv - sd["mean"]) ** 2).sum()), 5) + "}{" + str(dv.size - 1) + "}} = " + c.g(sd["sd"]))
          if sd.get("sd") is not None else "")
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


def _roi_mask(a, roi):
    """Maske einer Flächenauswahl, wie analysis.run sie misst (None: ganzes Bild)."""
    return full_mask(roi if roi and roi.get("type") not in (None, "image") else None, a.intensity.shape[:2])


def _roi_values(a, roi, line: bool):
    """Die Grauwerte, aus denen measure.measure die Kennwerte der Auswahl gerechnet hat."""
    if line:
        return sample_line(a.intensity, float(roi["x1"]), float(roi["y1"]), float(roi["x2"]), float(roi["y2"]),
                           int(roi.get("width") or 1))[1].astype(np.float64)
    return gray_of(a.intensity)[_roi_mask(a, roi)].astype(np.float64)


def _mode_eq(c: Cat, v, mode: float) -> tuple:
    """measure._mode: ganzzahlige Grauwerte der häufigste Wert, sonst die Mitte der häufigsten von 256 Klassen."""
    if np.array_equal(v, np.round(v)):
        return r"I_{\mathrm{mod}} = \arg\max_I\,h(I)", r"I_{\mathrm{mod}} = \arg\max_I\,h(I) = " + c.g(mode, 5)
    lo, hi = float(v.min()), float(v.max())
    if hi <= lo:
        return r"I_{\mathrm{mod}} = I_{\min}", r"I_{\mathrm{mod}} = " + c.g(lo, 5)
    bw = (hi - lo) / 256.0
    k = int(round((mode - lo) / bw - 0.5))
    return (r"I_{\mathrm{mod}} = I_{\min} + (k + \tfrac{1}{2})\,b,\quad b = \frac{I_{\max} - I_{\min}}{256},\quad k = \arg\max_k h_k",
            r"I_{\mathrm{mod}} = " + c.p(lo, 5) + " + (" + str(k) + r" + \tfrac{1}{2}) \cdot " + c.g(bw, 4) + " = " + c.g(mode, 5))


def _roi_perim(c: Cat, a, roi, per: float) -> tuple:
    """Umfang nach measure.roi_perimeter bzw. des ganzen Bilds."""
    pw, ph = a.calib.pw, a.calib.ph
    t = (roi or {}).get("type")
    if t in (None, "image"):
        H, W = a.intensity.shape[:2]
        return r"U = 2\,(n_x p_x + n_y p_y)", "U = 2 (" + str(W) + r" \cdot " + c.g(pw, 5) + " + " + str(H) + r" \cdot " + c.g(ph, 5) + ") = " + c.g(per)
    if t == "rect":
        return r"U = 2\,(w\,p_x + h\,p_y)", ("U = 2 (" + c.g(abs(roi["w"])) + r" \cdot " + c.g(pw, 5) + " + " + c.g(abs(roi["h"])) + r" \cdot "
                                             + c.g(ph, 5) + ") = " + c.g(per))
    if t == "oval":
        ra, rb = abs(roi["w"]) * pw / 2, abs(roi["h"]) * ph / 2
        return (r"U = \pi (a + b) \left(1 + \frac{3q}{10 + \sqrt{4 - 3q}}\right),\quad q = \frac{(a - b)^2}{(a + b)^2}",
                r"U(a = " + c.g(ra) + r",\ b = " + c.g(rb) + ") = " + c.g(per))
    n = len(roi.get("pts") or [])
    return r"U = \sum_k \sqrt{(\Delta x_k\,p_x)^2 + (\Delta y_k\,p_y)^2}", r"U = \sum_{k=1}^{" + str(n) + r"} \ell_k = " + c.g(per)


def _rois(c: Cat, a) -> None:
    u = _unit(a)
    rois = a.state.get("rois") or []
    pw, ph = a.calib.pw, a.calib.ph
    for i, m in enumerate(a.measurements, 1):
        if m.get("Type") == "point" or m.get("Mean") is None:
            continue
        line = m.get("Type") == "line"
        grp = "profil" if line else "auswahl"
        lab = f"{m['Label']}: "
        roi = rois[i - 1] if i - 1 < len(rois) else None
        v = _roi_values(a, roi, line)
        nv = int(v.size)
        c.say(f"roi{i}Mean", grp, r"\bar{I}", _I_MEAN, r"\bar{I} = \frac{" + c.g(float(v.sum()), 5) + "}{" + str(nv) + "} = " + c.g(m["Mean"]),
              num=m["Mean"])
        if m.get("Area") is not None:
            c.say(f"roi{i}Area", grp, "A", r"A = n\,p_x p_y",
                  "A = " + str(m.get("Pixels")) + r" \cdot " + c.g(pw, 5) + r" \cdot " + c.g(ph, 5) + " = " + c.g(m["Area"]),
                  num=m["Area"], unit=u + "²")
        if m.get("Length") is not None:
            dx, dy = float(roi["x2"]) - float(roi["x1"]), float(roi["y2"]) - float(roi["y1"])
            c.say(f"roi{i}Length", grp, "L", r"L = \sqrt{(\Delta x\,p_x)^2 + (\Delta y\,p_y)^2}",
                  r"L = \sqrt{(" + c.g(dx) + r" \cdot " + c.g(pw, 5) + ")^2 + (" + c.g(dy) + r" \cdot " + c.g(ph, 5) + ")^2} = " + c.g(m["Length"]),
                  num=m["Length"], unit=u)
        if m.get("AreaFraction") is not None:
            mask = _roi_mask(a, roi)
            c.say(f"roi{i}AreaFrac", grp, "f", r"f = 100\,\% \cdot \frac{n_{\mathrm{VG}}}{n}",
                  r"f = 100\,\% \cdot \frac{" + str(int((a.img[mask] > 0).sum())) + "}{" + str(int(mask.sum())) + "} = " + c.n(m["AreaFraction"], 2) + r"\,\%",
                  num=m["AreaFraction"], unit="%")
        if i > MAX_ITEMS:
            continue
        sd_n = (r"s_I = \sqrt{\frac{" + c.g(float(((v - m["Mean"]) ** 2).sum()), 5) + "}{" + str(nv - 1) + "}} = " + c.g(m["StdDev"])) if nv > 1 else "s_I = 0"
        c.add(f"roi{i}SD", lab + c.t("Standardabweichung", "standard deviation"), m.get("StdDev"), 1, group=grp, sym="s_I", eq=_I_SD, eqn=sd_n)
        c.add(f"roi{i}Median", lab + "Median", m.get("Median"), 1, group=grp, sym=r"\tilde{I}", eq=r"\tilde{I} = \mathrm{median}_j\,I_j",
              eqn=r"\tilde{I} = \mathrm{median}_{j \le " + str(nv) + r"}\,I_j = " + c.g(m["Median"]))
        mo_eq, mo_eqn = _mode_eq(c, v, m["Mode"])
        c.add(f"roi{i}Mode", lab + c.t("Modus", "mode"), m.get("Mode"), 1, group=grp, sym=r"I_{\mathrm{mod}}", eq=mo_eq, eqn=mo_eqn)
        c.add(f"roi{i}Min", lab + "Minimum", m.get("Min"), 1, group=grp, sym=r"I_{\min}", eq=r"I_{\min} = \min_j I_j",
              eqn=r"I_{\min} = \min_{j \le " + str(nv) + "} I_j = " + c.g(m["Min"]))
        c.add(f"roi{i}Max", lab + "Maximum", m.get("Max"), 1, group=grp, sym=r"I_{\max}", eq=r"I_{\max} = \max_j I_j",
              eqn=r"I_{\max} = \max_{j \le " + str(nv) + "} I_j = " + c.g(m["Max"]))
        if m.get("Min") is not None and m.get("Max") is not None:
            c.add(f"roi{i}Range", lab + c.t("Spannweite", "range"), m["Max"] - m["Min"], 1, group=grp, sym=r"R_I",
                  eq=r"R_I = I_{\max} - I_{\min}", eqn=r"R_I = " + c.n(m["Max"], 1) + " - " + c.n(m["Min"], 1) + " = "
                  + c.n(m["Max"] - m["Min"], 1))
        if line:
            ddx, ddy = float(roi["x2"]) - float(roi["x1"]), float(roi["y2"]) - float(roi["y1"])
            c.add(f"roi{i}Angle", lab + c.t("Winkel", "angle"), m.get("Angle"), 1, "°", group=grp, sym=r"\alpha",
                  eq=r"\alpha = \operatorname{atan2}(-\Delta y,\,\Delta x)",
                  eqn=r"\alpha = \frac{180}{\pi}\,\operatorname{atan2}(" + c.g(-ddy + 0.0) + r",\," + c.g(ddx) + ") = " + c.g(m["Angle"]))
            if i - 1 < len(rois) and rois[i - 1].get("type") == "line":
                _profile(c, a, i, rois[i - 1], m, lab, u)
        else:
            c.add(f"roi{i}Pixels", lab + "Pixel", m.get("Pixels"), 0, group=grp, sym="n", kind="count")
            per = m.get("Perim.")
            pe, pn = _roi_perim(c, a, roi, per) if per is not None else ("", "")
            c.add(f"roi{i}Perim", lab + c.t("Umfang", "perimeter"), per, _nd(per), u, group=grp, sym="U", eq=pe, eqn=pn)
            cc = m.get("Circ.")
            c.add(f"roi{i}Circ", lab + c.t("Zirkularität", "circularity"), cc, 3, group=grp, sym="C",
                  eq=r"C = \min\left(1,\,\frac{4\pi A}{U^2}\right)",
                  eqn=(r"C = \min\left(1,\,\frac{4\pi \cdot " + c.g(m["Area"]) + "}{" + c.g(per) + r"^2}\right) = " + c.g(cc, 3)) if cc is not None else "")
            idn = m.get("IntDen")
            c.add(f"roi{i}IntDen", lab + c.t("Integrierte Dichte", "integrated density"), idn, 1, group=grp,
                  sym=r"\mathrm{IntDen}", eq=r"\mathrm{IntDen} = A\,\bar{I}",
                  eqn=(r"\mathrm{IntDen} = " + c.g(m["Area"]) + r" \cdot " + c.g(m["Mean"]) + " = " + c.g(idn)) if idn is not None else "")


def _profile(c: Cat, a, i: int, r: dict, m: dict, lab: str, u: str) -> None:
    """Differenzen entlang des Linienprofils: dieselben Abtastwerte wie die Abbildung (sample_line)."""
    d, v = sample_line(a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], int(r.get("width") or 1))
    if v.size < 2:
        return
    d = d * line_scale(a.calib, r["x2"] - r["x1"], r["y2"] - r["y1"])
    first, last = float(v[0]), float(v[-1])
    n = int(v.size)
    grp = "profil"
    c.add(f"roi{i}Points", lab + c.t("Punkte des Profils", "points of the profile"), n, 0, group=grp, sym="N", kind="count")
    c.add(f"roi{i}Start", lab + c.t("Grauwert am Anfang", "grey value at the start"), first, 1, group=grp, sym="I_1", kind="measured")
    c.add(f"roi{i}End", lab + c.t("Grauwert am Ende", "grey value at the end"), last, 1, group=grp, sym="I_N", kind="measured")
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
        ratios = np.diff(v) / v[:-1]
        rel = float(ratios.mean() * 100.0)
        c.add(f"roi{i}MeanStepPct", lab + c.t("Mittlere prozentuale Änderung je Schritt", "mean percent change per step"), rel, 3, "%",
              group=grp, sym=r"\overline{\delta I}",
              eq=r"\overline{\delta I} = \frac{100\,\%}{N-1}\sum_{j=1}^{N-1}\frac{I_{j+1} - I_j}{I_j}",
              eqn=r"\overline{\delta I} = \frac{100\,\%}{" + str(n - 1) + r"} \cdot " + c.p(float(ratios.sum()), 4) + " = " + c.g(rel) + r"\,\%")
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


def _own_eqn(r: dict, known: dict, lang: str) -> str:
    """Eigene Gleichung mit den eingesetzten Zahlen (Darstellung von labcalc.render); leer, wenn sie sich nicht lesen lässt."""
    from labcalc import expr as E
    from labcalc import render as R
    try:
        node = E.parse(r["expr"], E.Ctx().callables())
        subs = {}
        for name in R.names_in(node):
            if name in known:
                v = float(known[name])
                subs[name] = (R.num_tex(v, lang, 5), "", R.P_ATOM if v >= 0 else R.P_NEG)
        return R.sym_tex(r["sym"]) + " = " + R.render(node, subs, lang)[0] + " = " + r["tex_value"]
    except Exception:  # noqa: BLE001 - eine Anzeigehilfe darf den Bericht nie aufhalten
        return ""


def tag_extra(b, lang: str, eqs=None, eq_keys=None, variables=None) -> None:
    """Werte der Messunsicherheit und der eigenen Gleichungen in ihre Gruppen; eigene Gleichungen mit ihrer Formel."""
    c = Cat(b, lang)
    for key in [v["key"] for v in b.values if not v.get("group")]:      # ein Bild kann „eq-...“ heissen: dessen Werte haben schon eine Gruppe
        if key.startswith("unc-") or key.startswith("serie-"):
            c.say(key, "unsicherheit")
        elif key.startswith("eq-"):
            c.say(key, "gleichungen")
    ok = [r for r in eqs or [] if r.get("value") is not None]
    known = {k: (x.get("value") if isinstance(x, dict) else x) for k, x in (variables or {}).items()}
    known = {k: x for k, x in known.items() if isinstance(x, (int, float))}
    for r, key in zip(ok, eq_keys or []):
        c.say(key, "gleichungen", eq=r.get("tex") or "", eqn=_own_eqn(r, known, lang), num=r.get("value"), unit=r.get("unit") or "")
        known[r["sym"]] = r["value"]                     # spätere Gleichungen rechnen mit diesem Wert
    if ok:
        tag_unc(b, lang, [r["unc"] for r in ok if isinstance(r.get("unc"), dict)], "")


def tag_unc(b, lang: str, results, prefix: str = "") -> None:
    """Die Werte <Name>-pm, -U, -u eines Unsicherheitsergebnisses (labcalc.uncertainty): Gleichung des Verfahrens und seine Zahlen."""
    c = Cat(b, lang)
    for r in results or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", f"{prefix}{r.get('name') or 'y'}").strip("-") or "y"     # wie labcalc.uncertainty.to_report
        m, y = r.get("method"), r["value"]
        if m in ("gum", "gauss"):
            cu = [float(x.get("cu") or 0) for x in r.get("budget") or []]
            root = (r"\sqrt{" + " + ".join("(" + c.g(v, 3) + ")^2" for v in cu) + "}") if 0 < len(cu) <= 6 else r"\sqrt{\sum_i (c_i\,u_i)^2}"
            c.say(f"{key}-u", eq=r"u_c = \sqrt{\sum_i (c_i\,u_i)^2}", eqn="u_c = " + root + " = " + c.g(r["u"], 3))
            if m == "gum":
                c.say(f"{key}-U", eq=r"U = k\,u_c", eqn="U = " + c.g(r["k"], 3) + r" \cdot " + c.g(r["u"], 3) + " = " + c.g(r["U"], 3))
                c.say(f"{key}-pm", eq=r"Y = y \pm k\,u_c", eqn="Y = " + c.g(y, 5) + r" \pm " + c.g(r["k"], 3) + r" \cdot " + c.g(r["u"], 3))
            else:
                c.say(f"{key}-U", eq=r"U = u_c", eqn="U = " + c.g(r["U"], 3))
                c.say(f"{key}-pm", eq=r"Y = y \pm u_c", eqn="Y = " + c.g(y, 5) + r" \pm " + c.g(r["u"], 3))
        elif m == "mc":
            mm = r.get("M")
            c.say(f"{key}-u", eq=r"u = \sqrt{\frac{1}{M-1}\sum_r (y_r - \bar{y})^2}",
                  eqn=r"u = s(y_r;\ M = " + str(mm) + ") = " + c.g(r["u"], 3))
            c.say(f"{key}-pm", eq=r"\bar{y} = \frac{1}{M}\sum_r y_r,\quad Y \in [y_{\mathrm{lo}};\,y_{\mathrm{hi}}]",
                  eqn=r"\bar{y} = " + c.g(y, 5) + r",\quad Y \in [" + c.g(r["lo"], 5) + r";\," + c.g(r["hi"], 5) + r"],\quad M = " + str(mm))
        elif m == "worst":
            c.say(f"{key}-pm", eq=r"y_{\min} \le Y \le y_{\max}", eqn=c.g(r["lo"], 5) + r" \le Y \le " + c.g(r["hi"], 5))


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
        d.update({f: v[f] for f in ("sym", "eq", "kind") if v.get(f)})
        old = by_key.get(key)
        if old is not None:
            if old.get("num") is not None and old["num"] == v.get("num"):
                if v.get("eqn"):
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
    c.say(f"{k}-n", "bilder", "N", num=s["Count"], kind="count")
    c.say(f"{k}-areaFrac", "bilder", "f_A", r"f_A = 100\,\% \cdot \frac{A_P}{A_R}",
          r"f_A = 100\,\% \cdot \frac{" + c.n(s.get("ForegroundArea") or 0) + "}{" + c.n(s["RegionArea"]) + "} = "
          + c.n(s["AreaFraction"], 2) + r"\,\%", num=s["AreaFraction"], unit="%")
    c.say(f"{k}-D50", "bilder", "D_{50}", num=sc(s.get("D50")), unit=u)
    if abs(f - 1.0) > 1e-12 and s.get("D50") is not None:   # umgerechnet: die Gleichung sagt, womit
        c.say(f"{k}-D50",
              eqn="D_{50} = " + c.g(f, 4) + r" \cdot " + c.g(s["D50"]) + " = " + c.g(sc(s["D50"])))
    nd = _nd(sc(s.get("MeanECD")))
    if abs(f - 1.0) > 1e-12:                             # der Katalog des Bilds steht in dessen Einheit, der Vergleich in der gemeinsamen
        rows = a.part["rows"]
        x = np.array([r["ECD"] for r in rows], dtype=float)
        w = np.array([r["Weight"] for r in rows], dtype=float)
        c.add(f"{k}-vgl-meanECD", f"{nm}: " + c.t(f"mittlerer ECD in {u}", f"mean ECD in {u}"), sc(s.get("MeanECD")), nd, u, group="bilder",
              sym=r"\bar{d}", eq=_mean_eq("d", r"d_i = 2\sqrt{A_i/\pi}"),
              eqn=_mean_eqn(c, "d", float((w * x).sum()), float(w.sum()), s["MeanECD"], f) if s.get("MeanECD") is not None else "")
        c.add(f"{k}-vgl-sdECD", f"{nm}: " + c.t(f"Std.-Abw. ECD in {u}", f"SD of ECD in {u}"), sc(s.get("SDECD")), nd, u, group="bilder",
              sym="s_d", eq=_sd_eq("d"), eqn=_sd_eqn(c, "d", x, w, s["MeanECD"], s["SDECD"], f) if s.get("SDECD") is not None else "")
        for q in ("D10", "D90", "Dv10", "Dv50", "Dv90"):
            qs = ("D_{v" + q[2:] if q.startswith("Dv") else "D_{" + q[1:])
            c.add(f"{k}-vgl-{q}", f"{nm}: {q} in {u}", sc(s.get(q)), nd, u, group="bilder", sym=qs + "}",
                  eq=qs + r"} = f\," + qs + r",\mathrm{Bild}}",
                  eqn=(qs + "} = " + c.g(f, 4) + r" \cdot " + c.g(s[q]) + " = " + c.g(sc(s[q]))) if s.get(q) is not None else "")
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
                  eq=r"\delta f_A = 100\,\% \cdot \frac{f_A - f_{A,1}}{f_{A,1}}",
                  eqn=r"\delta f_A = 100\,\% \cdot \frac{" + c.n(f1, 2) + " - " + c.n(f0, 2) + "}{" + c.n(f0, 2) + "} = "
                  + c.n((f1 - f0) / f0 * 100.0, 1) + r"\,\%")


def _multi_grain(c: Cat, a, k: str, f: float, u: str) -> None:
    """Die Sehnenlänge in der gemeinsamen Einheit; alles andere zur Korngrösse steht im Katalog des Bilds."""
    it = a.grain.get("intercept") or {}
    if it.get("lbar") and abs(f - 1.0) > 1e-12:
        lb = it["lbar"] * f
        c.add(f"{k}-vgl-grainLbar", f"{a.name}: " + c.t(f"mittlere Sehnenlänge in {u}", f"mean lineal intercept in {u}"), lb, _nd(lb), u,
              group="bilder", sym=r"\bar\ell", eq=r"\bar\ell = \frac{L}{P}",
              eqn=r"\bar\ell = " + c.g(f, 4) + r" \cdot \frac{" + c.g(it["L"], 5) + "}{" + str(it["P"]) + "} = " + c.g(lb))


_CI = r"\Delta = t_{0.975,\,n-1}\,\frac{s}{\sqrt{n}}"
_SMEAN = r"\bar{x} = \frac{1}{n}\sum_j x_j"
_SSD = r"s = \sqrt{\frac{1}{n-1}\sum_j (x_j - \bar{x})^2}"


def _series_eqs(c: Cat, vals: list, mean: float, sd: float, t: float, half: float) -> dict:
    """Eingesetzte Gleichungen von Mittelwert, Standardabweichung und 95-%-Bereich über die Felder."""
    n = len(vals)
    x = np.asarray(vals, dtype=float)
    top = " + ".join(c.p(v, 4) for v in vals) if n <= 6 else c.g(float(x.sum()), 5)
    return {"mean": r"\bar{x} = \frac{" + top + "}{" + str(n) + "} = " + c.g(mean),
            "sd": r"s = \sqrt{\frac{" + c.g(float(((x - mean) ** 2).sum()), 4) + "}{" + str(n - 1) + "}} = " + c.g(sd),
            "ci": r"\Delta = " + c.g(t, 4) + r" \cdot \frac{" + c.g(sd) + r"}{\sqrt{" + str(n) + "}} = " + c.g(half)}


def _series(c: Cat, analyses: list) -> None:
    """Mittelwert, Standardabweichung und 95-%-Bereich über die Felder: dieselben Reihen wie die Tabellen des Berichts."""
    gr = [a for a in analyses if a.grain]
    ser = GR.series([a.grain for a in gr]) if gr else None
    for mk, tag, de, en in (("intercept", "G", "G (Linienschnitt)", "G (intercept)"), ("planimetric", "Gpl", "G (Planimetrie)", "G (planimetric)")):
        s = (ser or {}).get(mk)
        if not s:
            continue
        name = c.t(de, en)
        q = _series_eqs(c, s["values"], s["G_mean"], s["G_sd"], s["t"], s["G_ci95"])
        c.add(f"felder-grain{tag}-n", name + c.t(": Felder", ": fields"), s["n"], 0, group="serie", sym="n", kind="count")
        c.add(f"felder-grain{tag}-mean", name + c.t(": Mittelwert", ": mean"), s["G_mean"], 2, group="serie", sym=r"\bar{G}", eq=_SMEAN, eqn=q["mean"])
        c.add(f"felder-grain{tag}-sd", name + c.t(": Standardabweichung", ": standard deviation"), s["G_sd"], 2, group="serie", sym="s_G", eq=_SSD, eqn=q["sd"])
        c.add(f"felder-grain{tag}-ci", name + c.t(": 95-%-Bereich", ": 95 % interval"), s["G_ci95"], 2, group="serie", sym=r"\Delta_G", eq=_CI, eqn=q["ci"])
        ra = s.get("rel_acc_pct")
        c.add(f"felder-grain{tag}-relacc", name + c.t(": relative Genauigkeit", ": relative accuracy"), ra, 1, "%", group="serie",
              sym=r"\%\mathrm{RA}", eq=r"\%\mathrm{RA} = 100\,\% \cdot \frac{\Delta}{\bar{x}}",
              eqn=(r"\%\mathrm{RA} = 100\,\% \cdot \frac{" + c.g(s["G_ci95"]) + "}{" + c.p(s["G_mean"]) + "} = " + c.n(ra, 1) + r"\,\%") if ra is not None else "")
    ph = [a for a in analyses if a.phases]
    if not ph:
        return
    names = [r["name"] for r in ph[0].phases["rows"]]
    same = [a for a in ph if [r["name"] for r in a.phases["rows"]] == names]
    pser = PH.series([a.phases for a in same])
    for i, x in enumerate((pser or {}).get("rows", [])[:MAX_ITEMS], 1):
        nm = x["name"]
        q = _series_eqs(c, x["values"], x["mean"], x["sd"], x["t"], x["ci95"])
        c.add(f"felder-phase{i}-n", f"{nm}: " + c.t("Felder", "fields"), x["n"], 0, group="serie", sym="n", kind="count")
        c.add(f"felder-phase{i}-mean", f"{nm}: " + c.t("mittlerer Flächenanteil", "mean area fraction"), x["mean"], 2, "%", group="serie",
              sym=r"\bar{f}", eq=_SMEAN, eqn=q["mean"])
        c.add(f"felder-phase{i}-sd", f"{nm}: " + c.t("Standardabweichung", "standard deviation"), x["sd"], 2, "%", group="serie", sym="s_f", eq=_SSD, eqn=q["sd"])
        c.add(f"felder-phase{i}-ci", f"{nm}: " + c.t("95-%-Bereich", "95 % interval"), x["ci95"], 2, "%", group="serie", sym=r"\Delta_f", eq=_CI, eqn=q["ci"])
