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

    def info(self, gid, sym="", eq="", eqn="") -> dict:
        out = {"group": self.group(gid)}
        for name, val in (("sym", sym), ("eq", eq), ("eqn", eqn)):
            if val:
                out[name] = val
        return out

    def add(self, key, de, en, value, nd, gid, steps, unit="", sym="", eq="", eqn="") -> bool:
        if self.has(self.k + key):
            return False
        return self.b.add_value(self.k + key, de if self.de else en, value, nd, unit, needs=steps,
                                **self.info(gid, sym, eq, eqn))

    def text(self, key, de, en, shown, gid, steps) -> None:
        full = self.k + key
        if self.has(full):
            return
        self.b.add_values([(full, de if self.de else en, tex_escape(shown), str(shown))], needs={full: steps})
        self.b.describe_values({full: self.info(gid)})

    def describe(self, key, gid, num=None, unit="", sym="", eq="", eqn="") -> None:
        d = self.info(gid, sym, eq, eqn)
        if num is not None:
            d["num"] = num
        if unit:
            d["unit"] = unit
        self.b.describe_values({self.k + key: d})


def _curve_symbol(sp) -> str:
    """Kurve, auf der Flächen und Breiten gerechnet werden: T und R werden vorher umgerechnet (peaks.AREA_BASIS)."""
    return {"T": "A", "R": r"A_\mathrm{R}"}.get(sp.yunit, "y")


def _bands(c: _Cat, a) -> None:
    peaks = a.peaks
    if not peaks:
        return
    sp = a.sp
    valley = sp.yunit in ("T", "R")
    top = max(peaks, key=lambda p: p["prom"])
    c.describe("npeaks", "banden", num=len(peaks), sym="n")
    c.describe("peak1", "banden", num=top["x"], unit=CM, sym=NU + r"_{\max}",
               eq=NU + r"_{\max} = " + NU + r"_k,\quad k = \arg\max_i P_i")
    widths = [float(p["fwhm"]) for p in peaks if _ok(p.get("fwhm"))]
    if widths:
        c.add("pk-fwhm-mean", "Mittlere Halbwertsbreite", "Mean band width (FWHM)", float(np.mean(widths)), 1, "banden", S_BANDS,
              unit=CM, sym=r"\overline{w}", eq=r"\overline{w} = \frac{1}{n}\sum_{i=1}^{n} w_i")
    eq_pos = (NU + r"_\mathrm{p} = " + NU + r"_i + \frac{y_{i-1}-y_{i+1}}{2\,(y_{i-1}-2y_i+y_{i+1})}\cdot\frac{"
              + NU + "_{i+1}-" + NU + "_{i-1}}{2}")
    eq_y = r"y_\mathrm{p} = y_i - \frac{(y_{i-1}-y_{i+1})^2}{8\,(y_{i-1}-2y_i+y_{i+1})}"
    eq_prom = (r"P = \min(y_\mathrm{l},y_\mathrm{r}) - y_i" if valley else r"P = y_i - \max(y_\mathrm{l},y_\mathrm{r})")
    ys = _curve_symbol(sp)
    prom_w = r"P_A" if valley else "P"
    eq_w = (r"w = " + NU + r"_\mathrm{r} - " + NU + r"_\mathrm{l},\quad " + ys + "(" + NU + r"_\mathrm{l,r}) = " + ys + "_i - " + prom_w + "/2")
    eq_rel = r"I_\mathrm{rel} = 100\,\frac{P}{\max_j P_j}"
    y_unit = "%" if valley else ""
    y_nd = 1 if valley else 3
    for i, p in enumerate(peaks[:MAX_ITEMS], 1):
        c.add(f"pk{i}-pos", f"Bande {i}: Lage", f"Band {i}: position", p.get("x"), 1, "liste", S_BANDS, unit=CM,
              sym=NU + r"_\mathrm{p}", eq=eq_pos)
        c.add(f"pk{i}-y", f"Bande {i}: Intensität", f"Band {i}: intensity", p.get("y"), y_nd, "liste", S_BANDS, unit=y_unit,
              sym=r"y_\mathrm{p}", eq=eq_y)
        c.add(f"pk{i}-fwhm", f"Bande {i}: Halbwertsbreite", f"Band {i}: FWHM", p.get("fwhm"), 1, "liste", S_BANDS, unit=CM,
              sym="w", eq=eq_w)
        c.add(f"pk{i}-prom", f"Bande {i}: Prominenz", f"Band {i}: prominence", p.get("prom"), max(y_nd, _dec(p.get("prom"))),
              "liste", S_BANDS, unit=y_unit, sym="P", eq=eq_prom)
        if _ok(p.get("rel")):
            c.add(f"pk{i}-rel", f"Bande {i}: relative Intensität", f"Band {i}: relative intensity", 100 * float(p["rel"]), 1,
                  "liste", S_BANDS, unit="%", sym=r"I_\mathrm{rel}", eq=eq_rel)


def _regions(c: _Cat, a) -> None:
    if not a.bands:
        return
    ys = _curve_symbol(a.sp)
    specs = a.state.get("bands") or []
    for i, r in enumerate(a.bands, 1):
        spec = specs[i - 1] if i <= len(specs) and isinstance(specs[i - 1], dict) else {}
        linear = spec.get("base", "linear") == "linear"
        d = f"({ys}-{ys}_\\mathrm{{b}})" if linear else ys
        base = ((r",\quad " + ys + r"_\mathrm{b} = " + ys + "_1 + \\frac{" + ys + "_2-" + ys + "_1}{" + NU + "_2-" + NU + "_1}\\,("
                 + NU + "-" + NU + "_1)") if linear else "")
        eq_a = r"F = \int_{" + NU + "_1}^{" + NU + "_2} " + d + r"\,\mathrm{d}" + NU + base
        eq_h = "H = \\max_{" + NU + "} " + d + base
        eq_p = NU + r"_H = \arg\max_{" + NU + "} " + d + base
        c.describe(f"band{i}", "flaechen", num=r.get("area"), sym="F", eq=eq_a)
        if i > MAX_ITEMS:
            continue
        name = " ".join(str(r.get("name", "")).split())
        name_t = tex_escape(name)
        if r.get("area") is None:
            continue
        c.add(f"band{i}-height", f"{name_t}: Höhe", f"{name_t}: height", r.get("height"), 3, "flaechen", S_AREAS, sym="H", eq=eq_h)
        c.add(f"band{i}-pos", f"{name_t}: Lage des Maximums", f"{name_t}: position of the maximum", r.get("pos"), 1, "flaechen",
              S_AREAS, unit=CM, sym=NU + "_H", eq=eq_p)
        c.add(f"band{i}-lo", f"{name_t}: untere Grenze", f"{name_t}: lower limit", r.get("lo"), 0, "flaechen", S_AREAS, unit=CM,
              sym=NU + "_1")
        c.add(f"band{i}-hi", f"{name_t}: obere Grenze", f"{name_t}: upper limit", r.get("hi"), 0, "flaechen", S_AREAS, unit=CM,
              sym=NU + "_2")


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


def _fits(c: _Cat, a) -> None:
    fits = [fr for fr in a.fits if "error" not in fr]
    u_eq = r"u(p_k) = \sqrt{\bigl[s^2 (J^\mathsf{T} J)^{-1}\bigr]_{kk}},\quad s^2 = \frac{\sum_i (y_i-\hat y_i)^2}{\nu}"
    u_a = r"u(F) = \sqrt{\nabla F^\mathsf{T}\,C\,\nabla F}"
    for i, fr in enumerate(fits, 1):
        model = _model_eq(fr["shape"], fr.get("baseline", "linear"))
        ordered = sorted(fr["bands"], key=lambda q: -q["center"])
        for j, bd in enumerate(ordered, 1):
            eq_a, eqn_a = _area_eq(c, fr["shape"], bd)
            c.describe(f"fit{i}-c{j}", "anpassung", num=bd["center"], unit=CM, sym="c", eq=model)
            c.describe(f"fit{i}-a{j}", "anpassung", num=bd["area"], sym="F", eq=eq_a, eqn=eqn_a)
        if i > MAX_ITEMS:
            continue
        c.add(f"fit{i}-r2", f"Anpassung {i}: R²", f"Fit {i}: R²", fr.get("r2"), 5, "anpassung", S_FIT, sym="R^2", eq=_R2)
        c.add(f"fit{i}-rmse", f"Anpassung {i}: Standardabweichung des Rests", f"Fit {i}: standard deviation of the residual",
              fr.get("rmse"), max(4, _dec(fr.get("rmse"))), "anpassung", S_FIT, sym="s_r",
              eq=r"s_r = \sqrt{\frac{1}{n}\sum_i (y_i-\hat y_i)^2}")
        c.add(f"fit{i}-dof", f"Anpassung {i}: Freiheitsgrade", f"Fit {i}: degrees of freedom", fr.get("dof"), 0, "anpassung", S_FIT,
              sym=r"\nu", eq=r"\nu = \max(n-p,\,1)")
        for j, bd in enumerate(ordered, 1):
            tag = f"{i}.{j}"
            c.add(f"fit{i}-w{j}", f"Halbwertsbreite der Bande {tag}", f"FWHM of band {tag}", bd.get("fwhm"), 1, "anpassung", S_FIT,
                  unit=CM, sym="w", eq=model)
            c.add(f"fit{i}-h{j}", f"Höhe der Bande {tag}", f"Height of band {tag}", bd.get("height"), 3, "anpassung", S_FIT,
                  sym="h", eq=model)
            c.add(f"fit{i}-eta{j}", f"Lorentz-Anteil der Bande {tag}", f"Lorentz share of band {tag}", bd.get("eta"), 3, "anpassung",
                  S_FIT, sym=r"\eta", eq=model)
            c.add(f"fit{i}-uc{j}", f"u(Lage) der Bande {tag}", f"u(position) of band {tag}", bd.get("u_center"), 2, "anpassung",
                  S_FIT, unit=CM, sym="u(c)", eq=u_eq)
            c.add(f"fit{i}-uw{j}", f"u(Halbwertsbreite) der Bande {tag}", f"u(FWHM) of band {tag}", bd.get("u_fwhm"), 2, "anpassung",
                  S_FIT, unit=CM, sym="u(w)", eq=u_eq)
            c.add(f"fit{i}-uh{j}", f"u(Höhe) der Bande {tag}", f"u(height) of band {tag}", bd.get("u_height"),
                  max(3, _dec(bd.get("u_height"), 2)), "anpassung", S_FIT, sym="u(h)", eq=u_eq)
            c.add(f"fit{i}-ua{j}", f"u(Fläche) der Bande {tag}", f"u(area) of band {tag}", bd.get("u_area"),
                  max(3, _dec(bd.get("u_area"), 2)), "anpassung", S_FIT, sym="u(F)", eq=u_a)


def _quality(c: _Cat, a) -> None:
    sp = a.sp
    q = QA.assess(sp.x, sp.y, sp.yunit)                  # dieselbe Bewertung wie die Legende der Abbildung
    if q.get("snr") is not None:
        eqn = ""
        if _ok(q.get("signal")) and _ok(q.get("sigma")):
            eqn = f"S/N = {c.n(q['signal'], _dec(q['signal'], 4))}/{c.n(q['sigma'], _dec(q['sigma'], 4))} = {c.n(q['snr'], 1)}"
        c.add("snr", "Signal-Rausch-Verhältnis", "Signal-to-noise ratio", q["snr"], 1, "qualitaet", S_NOISE, sym="S/N",
              eq=r"S/N = S_{\max}/\sigma_0", eqn=eqn)
        curve = r"-\bar y" if sp.yunit in ("T", "R") else r"\bar y"          # bei T und R auf -y, wie quality.assess
        c.add("signal", "Signal (stärkste Bande)", "Signal (strongest band)", q.get("signal"), _dec(q.get("signal"), 4), "qualitaet",
              S_NOISE, sym=r"S_{\max}", eq=r"S_{\max} = \max(" + curve + r" - y_\mathrm{b})")
        c.add("noise", "Rauschen", "Noise", q.get("sigma"), _dec(q.get("sigma"), 3), "qualitaet", S_NOISE, sym=r"\sigma_0",
              eq=c.d(r"\sigma_0 = 1.4826\,\operatorname{median}|r|/\sqrt{1-h_0},\quad h_0 = 7/21"))
    for i, (hi, lo) in enumerate((q.get("noisy") or [])[:MAX_ITEMS], 1):
        c.add(f"noisy{i}-hi", f"Verrauschter Bereich {i}: obere Grenze", f"Noisy range {i}: upper limit", hi, 0, "qualitaet", S_NOISE,
              unit=CM)
        c.add(f"noisy{i}-lo", f"Verrauschter Bereich {i}: untere Grenze", f"Noisy range {i}: lower limit", lo, 0, "qualitaet", S_NOISE,
              unit=CM)


def _groups(c: _Cat, a) -> None:
    rows = [x for x in (a.groups or {}).get("classes") or [] if x.get("verdict") != "unwahrscheinlich"]   # wie die Tabelle
    for i, x in enumerate(rows[:MAX_ITEMS], 1):
        name = tex_escape(" ".join(str(x.get("name", "")).split()))
        c.add(f"grp{i}-found", f"{name}: gefundene Banden", f"{name}: bands found", x.get("found"), 0, "gruppen", S_GROUPS)
        c.add(f"grp{i}-needed", f"{name}: geforderte Banden", f"{name}: bands required", x.get("needed"), 0, "gruppen", S_GROUPS)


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


def _search(c: _Cat, s: dict, hits: list) -> None:
    if not hits:
        return
    algo = (s or {}).get("algo", "corr")
    eq = _hqi_eq(algo)
    c.describe("hit1", "suche")
    c.describe("hqi1", "suche", num=hits[0].get("hqi"), sym=r"\mathrm{HQI}", eq=eq)
    for i, h in enumerate(hits[:10], 1):                 # die Zeilen der Treffertabelle
        if i > 1:
            c.text(f"hit{i}", f"Treffer {i}", f"Hit {i}", h.get("name", ""), "suche", S_SEARCH)
            c.add(f"hqi{i}", f"HQI Treffer {i}", f"HQI of hit {i}", h.get("hqi"), 1, "suche", S_SEARCH, sym=r"\mathrm{HQI}", eq=eq)
        if _ok(h.get("coverage")) and algo != "peaks":   # die Bandensuche führt keine Abdeckung
            c.add(f"cov{i}", f"Abdeckung Treffer {i}", f"Coverage of hit {i}", 100 * float(h["coverage"]), 1, "suche", S_SEARCH,
                  unit="%", sym="c", eq=r"c = 100\,\min(1,\,n_{q\cap l}/n_q)")


def _mixture(c: _Cat, mix: dict | None) -> None:
    if not mix:
        return
    c.describe("mixhqi", "mischung", num=mix.get("hqi"), sym=r"\mathrm{HQI}",
               eq=r"\mathrm{HQI} = 100\,R^2,\quad " + _R2)
    eq = r"f_j = 100\,\frac{w_j\sum_i \max(X_{ji},0)}{\sum_k w_k\sum_i \max(X_{ki},0)}"
    for i, x in enumerate((mix.get("components") or [])[:MAX_ITEMS], 1):
        if not _ok(x.get("frac")):
            continue
        name = tex_escape(" ".join(str(x.get("name", "")).split()))
        c.add(f"mix{i}", f"Flächenanteil {name}", f"Area share {name}", 100 * float(x["frac"]), 1, "mischung", S_MIX, unit="%",
              sym="f_j", eq=eq)


def run_name(a) -> str:
    """Name des Spektrums in den Wertegruppen eines Vergleichs."""
    return getattr(a, "value_run", None) or " ".join(str(a.name).split())


def name_runs(analyses) -> None:
    """Gleich benannte Spektren eines Vergleichs bekommen ihre Nummer, damit ihre Gruppen getrennt bleiben."""
    for a, n in zip(analyses, distinct_names([a.name for a in analyses])):
        a.value_run = n


def describe_rest(b, lang: str, prefix: str = "", name: str = "", equations=()) -> None:
    """Gruppe für die Werte, die andere Teile schreiben: eigene Gleichungen (mit ihrer Formel) und Messunsicherheit."""
    from labcalc import formulas as F
    k = (prefix + "-") if prefix else ""
    head = f"{name}: " if prefix else ""
    i = 0 if lang == "de" else 1
    own = {f"{k}eq-{F._key(r['sym'])}": r.get("tex") or "" for r in equations or [] if r.get("value") is not None}
    info = {}
    for v in b.values:
        key = v["key"]
        if v.get("group") or not key.startswith(k):
            continue
        if key in own:
            d = {"group": head + ("Eigene Gleichungen", "Own equations")[i]}
            if own[key] and not re.search(r"(?<!\\)[%$]|[\r\n]", own[key]):
                d["eq"] = own[key]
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
