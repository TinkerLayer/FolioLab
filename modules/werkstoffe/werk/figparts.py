"""Was die Abbildungen des Berichts zeigen können (labcompose, docs/MODULES.md "Composed figures").

Jede Funktion beschreibt eine Abbildung für ein Ergebnis: ``parts`` (ankreuzbar), wo es hilft auch ``options`` und
``presets``. Ein Teil gibt es nur, wenn das Werkzeug seinen Wert berechnet hat. Was schon immer gezeichnet wurde, ist an;
neue Ebenen und Kennzahlen sind aus (``off``). Ein Teil, der an ist, trägt nur dann einen Bildunterschriftsteil, wenn
dieser Wortlaut schon vorher dastand: ohne Wahl bleibt die Bildunterschrift Zeichen für Zeichen gleich.
"""
from __future__ import annotations

import math
from collections import Counter

import labcompose

from . import charts as CH

_GROUPS = {"d": ("Daten", "Data"), "f": ("Ausgleich", "Fit"), "m": ("Marken und Grenzen", "Marks and limits"),
           "l": ("Beschriftung", "Labels"), "k": ("Kennzahlen in der Legende", "Key figures in the legend")}


class _Parts:
    """Sammelt die Teile einer Abbildung in der Sprache des Berichts."""

    def __init__(self, lang: str, step: str):
        self.de, self.step = lang == "de", step
        self.out: list[dict] = []

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def add(self, pid: str, de: str, en: str, group: str, off: bool = False, parent: str = "", hint: str = "",
            caption: str = "", cites=None, calc: bool = True):
        """``calc``: der Teil zeigt ein Ergebnis der Auswertung und braucht ihren Methodenschritt."""
        self.out.append({"id": pid, "label": self.t(de, en), "group": self.t(*_GROUPS[group]), "off": off, "parent": parent,
                         "hint": hint, "caption": caption, "cites": list(cites or []), "steps": [self.step] if calc else []})

    def key(self, pid: str, de: str, en: str, have=True):
        """Kennzahl als Zeile der Legende, aus bis gewählt; ohne Wert kein Teil."""
        if have:
            self.add(pid, de, en, "k", off=True, hint=self.t("Steht in der Legende", "Shown in the legend"))

    def ids(self) -> set:
        return {p["id"] for p in self.out}

    def spec(self, **kw) -> dict:
        return {"parts": self.out, **{k: v for k, v in kw.items() if v}}


def _preset(pid: str, label: str, on) -> dict:
    return {"id": pid, "label": label, "on": list(on)}


# ----------------------------------------------------------------------------- Punkte im Ausgleich
# ``min_left`` ist so gewählt, dass JEDE erlaubte Auswahl noch einen Ausgleich ergibt: die Bildunterschrift nennt die Wahl,
# ein stiller Rückfall auf den Ausgleich über alle Punkte wäre falsch.
def _same(v: float) -> str:
    return f"{float(v):.10g}"


def _keep_line(x) -> int:
    """Gerade: mehr Punkte als der grösste Block gleicher x-Werte (es bleiben zwei verschiedene), mindestens drei."""
    return max(3, max(Counter(_same(v) for v in x).values()) + 1)


def _keep_poly(keys, deg: int) -> int:
    """Polynom vom Grad deg: mehr Punkte als die deg grössten Blöcke gleicher Lage, mindestens deg + 2."""
    top = sorted(Counter(keys).values(), reverse=True)
    return max(deg + 2, sum(top[:deg]) + 1)


def _keep_sn(pts: list) -> int:
    """Wöhlerlinie: Auch wenn nur Brüche ausgelassen werden, bleibt ein Ausgleich durch mindestens drei Brüche."""
    ok = [q for q in pts if not q["runout"] and q["sar"] > 0 and q["N"] > 0]
    return len(pts) - len(ok) + _keep_line([q["sar"] for q in ok]) if ok else len(pts) + 1


def _most_on_line(xy: list) -> int:
    """Die grösste Zahl von Punkten auf einer Geraden der Ebene (x, y werden zuerst auf ihren Bereich skaliert)."""
    sx = (max(q[0] for q in xy) - min(q[0] for q in xy)) or 1.0
    sy = (max(q[1] for q in xy) - min(q[1] for q in xy)) or 1.0
    pts = [(q[0] / sx, q[1] / sy) for q in xy]
    best = 1
    for i, a in enumerate(pts):
        same, dirs = 1, Counter()
        for b in pts[i + 1:]:
            dx, dy = b[0] - a[0], b[1] - a[1]
            d = math.hypot(dx, dy)
            if d < 1e-9:
                same += 1
                continue
            ux, uy = dx / d, dy / d
            if ux < -1e-9 or (abs(ux) <= 1e-9 and uy < 0):
                ux, uy = -ux, -uy
            dirs[(round(ux, 6), round(uy, 6))] += 1
        best = max(best, same + max(dirs.values(), default=0))
    return best


def _keep_norton(pts: list) -> int:
    """Norton: bei einer Temperatur eine Gerade in lg σ; bei mehreren (A, n, Q) dürfen die Punkte, die bleiben, nicht
    alle auf einer Geraden in (lg σ, 1/T) liegen. Dann bleiben auch mindestens zwei Temperaturen im Ausgleich."""
    if len({round(q["T"], 6) for q in pts}) < 2:
        return _keep_line([q["s"] for q in pts])
    return max(4, _most_on_line([(math.log10(q["s"]), 1 / (q["T"] + 273.15)) for q in pts]) + 1)


def _leave_out(p: _Parts, names, keep: int, of: str, needs: str = "", word: str = "Nr.", word_en: str = "no.") -> list:
    """Die Wahl der Punkte im Ausgleich; keine, wenn sich kein Punkt auslassen lässt. Der Wortlaut steht in Klammern vor dem
    Satzende, damit die Quelle der Bildunterschrift bei ihrem Satz bleibt."""
    names = [str(v) for v in names]
    if len(names) <= keep:
        return []
    return [labcompose.points_option(
        names, p.t("Punkte im Ausgleich", "Points in the fit"),
        p.t(f" (nicht im Ausgleich: {word} {{list}})", f" (not in the fit: {word_en} {{list}})"),
        id=CH.OUT, min_left=keep, needs=needs, of=of,
        hint=p.t("Gilt für diese Abbildung. Tabellen und Kennwerte im Bericht bleiben beim Ausgleich über alle Punkte.",
                 "Applies to this figure. Tables and values in the report keep the fit through all points."))]


def out_words(spec: dict) -> str:
    """Die Stelle für die ausgelassenen Punkte in der Bildunterschrift; leer, wenn die Abbildung die Wahl nicht hat."""
    o = next((x for x in spec.get("options") or [] if x.get("kind") == "points"), None)
    if not o:
        return ""
    word = "{opt:" + o["id"] + "}"
    return "{?" + o["needs"] + "|" + word + "}" if o.get("needs") else word


# ----------------------------------------------------------------------------- Auswahl, Kristall
def ashby(res: dict, view: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    view = view or {}
    pts = res["points"]
    groups = bool(view.get("groups"))
    sel = next((q for q in pts if q["id"] == view.get("sel")), None) if view.get("sel") else None
    rk = (res.get("rank") or {}).get("ranked") or []
    numbers = CH.ashby_ranks_drawn(res, view)
    if groups:
        p.add("familien.name", "Namen der Familien", "Family names", "l", calc=False)
    if any(q["mp"] and CH._ok(q) for q in pts) and not groups:
        p.add("dft", "Berechnete Werte (DFT)", "Computed values (DFT)", "d", cites=["jain2013"], calc=False,
              hint=p.t("Dreiecke: Materials Project", "Triangles: Materials Project"))
    if res.get("own"):
        p.add("eigen", "Eigene Werte", "Own values", "d", calc=False)
        p.add("eigen.name", "Namen", "Names", "d", parent="eigen", calc=False)
    if sel:
        p.add("auswahl", "Gewählter Werkstoff mit Spanne", "Selected material with range", "m", calc=False)
        p.add("auswahl.name", "Name", "Name", "m", parent="auswahl", calc=False)
    if numbers:
        p.add("rang", "Rangnummern", "Rank numbers", "l")
        p.add("rang.name", "Namen der Bestplatzierten", "Names of the top ranks", "l", off=True, parent="rang",
              hint=p.t("Neben den Rangnummern", "Next to the rank numbers"))
    if res.get("slope") is not None and rk:
        p.add("leitlinien", "Linien gleicher Kennzahl", "Lines of equal index", "m")
        p.add("leitlinien.text", "Angabe der Steigung", "Slope note", "m", parent="leitlinien")
    if rk:
        p.key("k.best", "Bester Werkstoff", "Best material")
        p.key("k.n", "Zahl der bewerteten Werkstoffe", "Number of rated materials")
    presets = []
    if numbers:
        presets = [_preset("rang", p.t("Rangfolge mit Namen", "Ranking with names"),
                           p.ids() - {"k.n"}),
                   _preset("punkte", p.t("Nur die Punkte", "Points only"), p.ids() & {"dft", "eigen", "eigen.name", "auswahl", "auswahl.name"})]
    return p.spec(presets=presets, name=p.t("Ashby-Diagramm", "Ashby chart"))


def lines(info: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    if info.get("profile"):
        p.add("profil", "Berechnetes Profil", "Computed profile", "d")
    if any(x["Irel"] >= 4.0 for x in info["lines"]):
        p.add("hkl", "Millersche Indizes", "Miller indices", "l", calc=False)
    p.key("k.n", "Zahl der Reflexe", "Number of reflections", bool(info["lines"]))
    p.key("k.stark", "Stärkster Reflex", "Strongest reflection", bool(info["lines"]))
    return p.spec(name=p.t("Pulverdiagramm", "Powder pattern"))


# ----------------------------------------------------------------------------- XRD
def xrd(res: dict, lang: str, step: str, line_cites=None) -> dict:
    p = _Parts(lang, step)
    has_bg, pk = any(res["curve"]["bg"]), res.get("peaks") or []
    both = p.t("Untergrund und gefundenen Reflexen", "background and detected peaks")
    if has_bg:
        p.add("untergrund", "Untergrund", "Background", "d",
              caption=p.t("Untergrund", "background") if pk else both)
    if pk:
        p.add("reflexe", "Gefundene Reflexe", "Detected peaks", "d",
              caption=p.t("gefundenen Reflexen", "detected peaks") if has_bg else both)
        if (res.get("ref_match") or {}).get("pairs"):
            p.add("reflexe.hkl", "Indizes (hkl)", "Indices (hkl)", "l", parent="reflexe")
        p.add("reflexe.pos", "Lage 2θ", "Position 2θ", "l", off=True, parent="reflexe")
        if any(q.get("fwhm") for q in pk):
            p.add("reflexe.fwhm", "Halbwertsbreite", "Peak width (FWHM)", "m", off=True, parent="reflexe",
                  hint=p.t("Waagrechter Strich auf halber Höhe", "Horizontal bar at half height"))
    if res.get("sticks"):
        p.add("linien", "Linien der Vergleichsphasen", "Lines of the reference phases", "d",
              parent="reflexe" if pk else "untergrund" if has_bg else "", cites=line_cites, calc=False,
              hint=p.t("Eigene Achse unter dem Diffraktogramm", "Own axis below the pattern"))
    stats = CH.xrd_stats(res, lang)
    p.key("k.n", "Zahl der Reflexe", "Number of peaks", bool(pk))
    p.key("k.lam", "Wellenlänge", "Wavelength")
    p.key("k.wh", "Williamson-Hall", "Williamson-Hall", "k.wh" in stats)
    p.key("k.a", "Gitterparameter", "Lattice parameter", "k.a" in stats)
    p.key("k.a0", "Gitterparameter (Nelson-Riley)", "Lattice parameter (Nelson-Riley)", "k.a0" in stats)
    p.key("k.match", "Übereinstimmung mit der Phase", "Match with the phase", "k.match" in stats)
    options = [{"id": "y", "label": p.t("y-Achse", "y axis"), "default": "lin",
                "choices": [["lin", p.t("linear", "linear")], ["log", p.t("logarithmisch", "logarithmic")]]}]
    base = p.ids() & {"untergrund", "reflexe", "reflexe.hkl", "linien"}
    presets = [_preset("kurve", p.t("Nur die Messkurve", "Measured curve only"), []),
               _preset("reflexe", p.t("Reflexe im Detail", "Peaks in detail"),
                       base | (p.ids() & {"reflexe.pos", "reflexe.fwhm", "k.n", "k.lam"})),
               _preset("auswertung", p.t("Mit Kennzahlen", "With key figures"),
                       base | (p.ids() & {"k.n", "k.wh", "k.a", "k.a0", "k.match"}))]
    return p.spec(options=options, presets=presets, name=p.t("Diffraktogramm", "Diffraction pattern"))


def peak_panel(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Reflexe", "Peaks", "d")
    p.add("werte", "Zahlenwerte", "Values", "l", off=True, parent="punkte")
    have = CH.peak_values(res)
    i = 0 if p.de else 1
    words = {k: CH.PEAK_VALUES[k][i] for k in have}
    return p.spec(options=[{"id": "wert", "label": p.t("Kennwert", "Value"), "default": have[0],
                            "choices": [[k, words[k]] for k in have], "words": words}])


def wh(data: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Reflexe", "Peaks", "d")
    p.add("gerade", "Ausgleichsgerade", "Fit line", "f")
    p.key("k.gl", "Gleichung der Geraden", "Equation of the line")
    p.key("k.D", "Kristallitgrösse D", "Crystallite size D", data.get("D_nm") is not None)
    p.key("k.eps", "Mikrodehnung ε", "Microstrain ε")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²")
    options = _leave_out(p, CH.numbered(len(data["x"])), _keep_line(data["tth"]), f"{step}-wh", "gerade") if data.get("tth") else []
    return p.spec(options=options, presets=[_preset("werte", p.t("Mit Kennzahlen", "With key figures"), p.ids())],
                  name=p.t("Williamson-Hall", "Williamson-Hall"))


def nr(data: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Gitterparameter je Reflex", "Lattice parameter per peak", "d")
    p.key("k.a0", "Extrapoliertes a₀", "Extrapolated a₀")
    p.key("k.gl", "Gleichung der Geraden", "Equation of the line")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", data.get("r2") is not None)
    names = CH.nr_names(data)
    word = "hkl" if names == list(data.get("hkl") or []) else "Nr."
    options = _leave_out(p, names, _keep_line(data["tth"]), f"{step}-nr", word=word,
                         word_en="hkl" if word == "hkl" else "no.") if data.get("tth") else []
    return p.spec(options=options, name=p.t("Nelson-Riley", "Nelson-Riley"))


# ----------------------------------------------------------------------------- Phasendiagramme
def _lever_parts(p: _Parts, lv: dict | None) -> None:
    if lv and lv.get("tie"):
        p.add("hebel", "Konode und Punkt", "Tie line and point", "m")
        if lv.get("phases"):
            p.add("hebel.werte", "Zusammensetzung und Anteil", "Composition and fraction", "l", off=True, parent="hebel",
                  caption=p.t("den Phasenanteilen an den Enden der Konode", "the phase fractions at the ends of the tie line"))
    if lv:
        p.key("k.feld", "Feld am Punkt", "Field at the point", bool(lv.get("region")))
        p.key("k.anteile", "Phasenanteile", "Phase fractions", bool(lv.get("phases")))


def diagram(res: dict, lang: str, step: str, alloy_x=None) -> dict:
    p = _Parts(lang, step)
    d, lv = res["diagram"], res.get("lever")
    p.add("felder", "Phasenfelder (Fläche)", "Phase fields (area)", "d", calc=False)
    p.add("felder.name", "Namen der Felder", "Field names", "l", calc=False)
    if any(len(x.get("pts") or []) >= 2 for x in d.get("lines") or []):
        p.add("grenzen", "Phasengrenzen", "Phase boundaries", "d", calc=False)
    if d.get("invariants"):
        p.add("invarianten", "Invariante Linien", "Invariant lines", "m", calc=False)
        p.add("invarianten.T", "Temperaturen", "Temperatures", "l", parent="invarianten", calc=False)
    _lever_parts(p, lv)
    if lv and lv.get("x") is not None:
        p.add("legierung", "Lage der Legierung", "Alloy composition", "m")
    if alloy_x is not None and (res.get("cooling") or {}).get("events"):
        p.add("abkuehlung", "Phasenwechsel beim Abkühlen", "Phase changes on cooling", "m", off=True,
              caption=p.t("den Phasenwechseln beim langsamen Abkühlen", "the phase changes on slow cooling"),
              hint=p.t("Temperatur und neues Feld auf der Legierungslinie", "Temperature and new field on the alloy line"))
    return p.spec(name=p.t("Zustandsdiagramm", "Phase diagram"))


def computed(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    pts = res["computed"]["points"]
    for name, de, en in (("liquidus", "Liquidus", "Liquidus"), ("solidus", "Solidus", "Solidus"), ("solvus", "Solvus", "Solvus")):
        if pts.get(name):
            p.add(name, de, en, "d")
    _lever_parts(p, res.get("lever"))
    return p.spec(name=p.t("Berechnetes Zustandsdiagramm", "Computed phase diagram"))


def cooling_panel(co: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    for k, sr in enumerate(co["series"]):
        p.add(f"ph{k}", str(sr["name"]), str(sr["name"]), "d")
    if co.get("events"):
        p.add("ereignisse", "Temperaturen der Phasenwechsel", "Temperatures of the phase changes", "m", off=True,
              caption=p.t("den Temperaturen der Phasenwechsel", "the temperatures of the phase changes"))
    return p.spec()


# ----------------------------------------------------------------------------- Stahl, Laminat
def carb(cb: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("grenze", "Grenzgehalt", "Limit content", "m")
    if cb.get("depth_mm"):
        p.add("tiefe", "Einsatzhärtungstiefe", "Case depth", "m")
        p.add("tiefe.wert", "Wert", "Value", "l", parent="tiefe")
    p.key("k.rand", "Rand- und Kerngehalt", "Surface and core content")
    p.key("k.grenze", "Grenzgehalt", "Limit content")
    p.key("k.D", "Diffusionskoeffizient D", "Diffusion coefficient D", bool(cb.get("D")))
    return p.spec(name=p.t("Kohlenstoffprofil", "Carbon profile"))


def laminate(lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("lagen", "Lagen (Streifen)", "Plies (bands)", "d", calc=False)
    p.add("winkel", "Lagenwinkel", "Ply angles", "l", calc=False)
    p.add("null", "Nulllinie", "Zero line", "m", calc=False)
    return p.spec(name=p.t("Spannungen über die Dicke", "Stresses through the thickness"))


# ----------------------------------------------------------------------------- Ermüdung
def sn(res: dict, lang: str, step: str, n_target=None) -> dict:
    p = _Parts(lang, step)
    fit = res["fit"]
    p.add("bruch", "Brüche", "Failures", "d", calc=False)
    if any(q["runout"] for q in res["points"]):
        p.add("durchlaeufer", "Durchläufer", "Run-outs", "d", calc=False)
    if res.get("band"):
        p.add("band", "95-%-Vorhersagebereich", "95 % prediction band", "f")
    if res.get("S_at_N") and n_target:
        p.add("ziel", "Festigkeit bei Ziel-Lastwechseln", "Strength at the target life", "m", off=True,
              caption=p.t("dem Wert bei der Ziel-Lastwechselzahl", "the value at the target life"))
    if res.get("haigh_Se") or (res.get("marin") or {}).get("Se"):
        p.add("dauer", "Dauerfestigkeit S_e", "Endurance limit S_e", "m", off=True,
              caption=p.t("der Dauerfestigkeit als Linie", "the endurance limit as a line"))
    p.key("k.basquin", "Basquin-Parameter", "Basquin parameters")
    p.key("k.lsq", "Parameter nach kleinsten Quadraten", "Least-squares parameters", bool(fit.get("mle")))
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", fit["lsq_fit"].get("r2") is not None)
    p.key("k.n", "Zahl der Versuche", "Number of tests")
    options = _leave_out(p, CH.numbered(len(res["points"])), _keep_sn(res["points"]), f"{step}-woehler")
    return p.spec(options=options, presets=[_preset("werte", p.t("Mit Kennzahlen", "With key figures"),
                                   p.ids() & {"bruch", "durchlaeufer", "band", "k.basquin", "k.r2", "k.n"}),
                           _preset("punkte", p.t("Nur die Versuche", "Tests only"), p.ids() & {"bruch", "durchlaeufer"})],
                  name=p.t("Wöhlerlinie", "S-N curve"))


_HAIGH = {"goodman": ("Goodman", "Goodman"), "gerber": ("Gerber", "Gerber"), "soderberg": ("Soderberg", "Soderberg"),
          "yield": ("Fliessgrenze", "Yield limit"), "swt": ("Smith-Watson-Topper", "Smith-Watson-Topper")}


def haigh(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    for m in res["haigh"]:
        de, en = _HAIGH.get(m, (m, m))
        p.add("m." + m, de, en, "f")
    if any(q.get("sm") for q in res.get("points") or []):
        p.add("punkte", "Versuche", "Tests", "d", calc=False)
    p.add("se", "Dauerfestigkeit S_e", "Endurance limit S_e", "m", off=True,
          hint=p.t("Punkt auf der Achse, Wert in der Legende", "Point on the axis, value in the legend"))
    return p.spec(name=p.t("Haigh-Diagramm", "Haigh diagram"))


def rainflow(rf: dict, miner: dict | None, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.key("k.n", "Zahl der Zyklen", "Number of cycles")
    p.key("k.rev", "Umkehrpunkte", "Reversals", rf.get("n_rev") is not None)
    if miner:
        p.key("k.D", "Schadenssumme D", "Damage sum D")
        bl = miner.get("blocks_to_failure")
        p.key("k.bl", "Durchläufe bis zum Bruch", "Passes to failure", bool(bl and bl < 1e12))
    options = [{"id": "x", "label": p.t("x-Achse", "x axis"), "default": "range",
                "choices": [["range", p.t("Schwingbreite", "Range")], ["mean", p.t("Mittelwert", "Mean")]]}]
    return p.spec(options=options, name=p.t("Rainflow-Zählung", "Rainflow count"))


def miner_panel(lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Zyklen", "Cycles", "d")
    p.key("k.D", "Schadenssumme D", "Damage sum D")
    return p.spec()


# ----------------------------------------------------------------------------- Weibull, Bruch, Härte
def weibull(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messwerte", "Data", "d", calc=False)
    p.add("lsq", "Gerade (kleinste Quadrate)", "Line (least squares)", "f")
    p.add("ml", "Gerade (Maximum Likelihood)", "Line (maximum likelihood)", "f")
    if res.get("q"):
        p.add("quantile", "Festigkeit bei P_f", "Strength at P_f", "m", off=True,
              caption=p.t("den Festigkeiten bei 1, 5, 10 und 50 % Ausfallwahrscheinlichkeit",
                          "the strengths at 1, 5, 10 and 50 % failure probability"))
        p.add("quantile.wert", "Zahlenwerte", "Values", "l", off=True, parent="quantile")
    p.key("k.m", "Weibull-Modul m", "Weibull modulus m")
    p.key("k.s0", "Skalenparameter σ₀", "Scale parameter σ₀")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["lsq"].get("r2") is not None)
    p.key("k.n", "Zahl der Proben", "Number of specimens")
    p.key("k.size", "σ₀ beim zweiten Volumen", "σ₀ at the second volume", bool(res.get("size")))
    best = "ml" if res.get("method") == "mle" else "lsq"
    presets = [_preset("werte", p.t("Mit Kennzahlen", "With key figures"), ["punkte", best, "k.m", "k.s0", "k.n"]),
               _preset("quantile", p.t("Mit Festigkeiten bei P_f", "With strengths at P_f"),
                       ["punkte", best, "quantile", "quantile.wert"])]
    vals = res["lsq"]["x"]
    options = _leave_out(p, CH.numbered(len(vals)), _keep_line(vals), f"{step}-weibull", best)
    return p.spec(options=options, presets=presets, name=p.t("Weibull-Diagramm", "Weibull plot"))


def crack(lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkt", "Betriebspunkt", "Operating point", "m")
    p.add("punkt.wert", "Wert von a_c", "Value of a_c", "l", off=True, parent="punkt")
    p.key("k.KIc", "Bruchzähigkeit K_Ic", "Fracture toughness K_Ic")
    p.key("k.sigma", "Spannung σ", "Stress σ")
    p.key("k.Y", "Geometriefaktor Y", "Geometry factor Y")
    return p.spec(name=p.t("Kritische Risslänge", "Critical crack length"))


def hp(data: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messwerte", "Data", "d", calc=False)
    p.add("gerade", "Ausgleichsgerade", "Fit line", "f")
    p.key("k.gl", "Gleichung der Geraden", "Equation of the line")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", data.get("r2") is not None)
    p.key("k.n", "Zahl der Punkte", "Number of points", bool(data.get("n")))
    options = _leave_out(p, CH.numbered(len(data["x"])), _keep_line(data["d_um"]), f"{step}-hallpetch", "gerade") if data.get("d_um") else []
    return p.spec(options=options, presets=[_preset("werte", p.t("Mit Kennzahlen", "With key figures"), p.ids())],
                  name=p.t("Hall-Petch", "Hall-Petch"))


# ----------------------------------------------------------------------------- Korrosion, Kriechen
def _scale_option(p: _Parts, ref) -> list:
    """Potentialskala: wie gemessen, vs. SCE, vs. SHE; nur mit bekannter Bezugselektrode."""
    from labcalc import polarisation as PZ
    if not ref or ref not in PZ.references():
        return []
    short = CH.ref_short(ref, "de" if p.de else "en")
    return [{"id": "skala", "label": p.t("Potentialskala", "Potential scale"), "default": "mess",
             "choices": [["mess", p.t(f"wie gemessen (vs. {short})", f"as measured (vs. {short})")], ["sce", "vs. SCE"], ["she", "vs. SHE"]]}]


def tafel(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    bv = res.get("bv") or {}
    has_bv = bool(bv) and not bv.get("error")
    p.add("tafel", "Tafel-Geraden", "Tafel lines", "f", caption=p.t("Tafel-Geraden", "Tafel lines"))
    p.add("fenster", "Tafel-Fenster (η-Bereiche)", "Tafel windows (η ranges)", "f", off=True, parent="tafel",
          caption=p.t("den Tafel-Fenstern", "the Tafel windows"), hint=p.t("Bänder der Punkte, die in die Geraden eingehen", "Bands of the points that enter the lines"))
    if has_bv:
        p.add("bv", "Butler-Volmer-Kurve", "Butler-Volmer curve", "f", off=True, caption=p.t("der Butler-Volmer-Kurve", "the Butler-Volmer curve"),
              cites=["bard"])
    p.add("ecorr", "Korrosionspunkt", "Corrosion point", "m")
    p.add("ecorr.wert", "Werte am Punkt", "Values at the point", "l", off=True, parent="ecorr")
    if res.get("Rp"):
        p.add("rp", "R_p-Fenster (±10 mV)", "R_p window (±10 mV)", "m", off=True, caption=p.t("dem R_p-Fenster", "the R_p window"), cites=["astmg59"])
    if res.get("passive"):
        p.add("passiv", "Passivbereich", "Passive range", "m", caption=p.t("dem Passivbereich", "the passive range"), cites=["astmg5"])
        p.add("passiv.wert", "i_pass am Band", "i_pass at the band", "l", off=True, parent="passiv")
        p.key("k.passiv", "Grenzen des Passivbereichs", "Limits of the passive range")
    if res.get("breakdown"):
        p.add("durchbruch", "Durchbruchpotential", "Breakdown potential", "m", caption=p.t("dem Durchbruchpotential", "the breakdown potential"),
              cites=["astmg61"])
        p.add("durchbruch.wert", "Wert an der Linie", "Value at the line", "l", off=True, parent="durchbruch")
    cy = res.get("cyclic")
    if cy:
        p.add("ruecklauf", "Rücklauf", "Reverse scan", "d", caption=p.t("dem Rücklauf", "the reverse scan"), cites=["astmg61"])
        if cy.get("E_prot") is not None:
            p.add("eprot", "Schutzpotential E_prot", "Protection potential E_prot", "m", caption=p.t("dem Schutzpotential", "the protection potential"),
                  cites=["astmg61"])
        p.key("k.zyklisch", "Hysterese und Schutzpotential", "Hysteresis and protection potential")
    p.add("jb", "Durchbruchkriterium |i|", "Breakdown criterion |i|", "m", off=True, caption=p.t("dem Durchbruchkriterium", "the breakdown criterion"),
          hint=p.t("Senkrechte Linie bei der gewählten Stromdichte", "Vertical line at the chosen current density"))
    if res.get("transient_pts"):
        p.add("transienten", "Stromtransienten", "Current transients", "m", off=True, caption=p.t("den Stromtransienten", "the current transients"),
              cites=["szklarska1986"], hint=p.t("Dreiecke an den Spitzen vor dem Abfall", "Triangles at the peaks before the drop"))
    if res.get("refcurve"):
        p.add("referenz", "Referenzkurve", "Reference curve", "d", caption=p.t("der Referenzkurve", "the reference curve"))
    if res.get("ocp"):
        p.add("ocp", "Ruhepotential E_OCP", "Open-circuit potential E_OCP", "m", off=True, caption=p.t("dem Ruhepotential", "the open-circuit potential"),
              cites=["astmg59"])
    fl = res.get("flags") or {}
    if fl.get("n_over") or fl.get("n_lost"):
        p.add("marken", "Ausgeschlossene Punkte", "Excluded points", "m", caption=p.t("den ausgeschlossenen Punkten", "the excluded points"))
    p.key("k.Ecorr", "Korrosionspotential E_corr", "Corrosion potential E_corr")
    p.key("k.icorr", "Korrosionsstromdichte i_corr", "Corrosion current density i_corr")
    p.key("k.r2", "R² der Tafel-Geraden", "R² of the Tafel lines", res.get("r2_a") is not None)
    p.key("k.Rp", "Polarisationswiderstand R_p", "Polarisation resistance R_p", bool(res.get("Rp")))
    p.key("k.rate", "Abtragsrate", "Corrosion rate", bool(res.get("rate")))
    p.key("k.bv", "Butler-Volmer-Anpassung", "Butler-Volmer fit", has_bv)
    p.key("k.Eb", "Durchbruchpotential E_b", "Breakdown potential E_b", bool(res.get("breakdown")) or res.get("E_max") is not None)
    p.key("k.trans", "Zahl der Stromtransienten", "Number of current transients", bool(res.get("transients")))
    p.key("k.ocp", "Ruhepotential und Abstand zu E_corr", "Open-circuit potential and distance to E_corr", bool(res.get("ocp")))
    p.key("k.ident", "Beste Metallklasse", "Best metal class", bool((res.get("ident") or {}).get("candidates")))
    p.key("k.n", "Punkte im Ausgleich und ausgeschlossene", "Points in the fit and excluded ones")
    options = [{"id": "achsen", "label": p.t("Achsen", "Axes"), "default": "E-lgi",
                "choices": [["E-lgi", p.t("E über lg|i|", "E over lg|i|")], ["lgi-E", p.t("lg|i| über E", "lg|i| over E")]]},
               {"id": "strom", "label": p.t("Stromdichte", "Current density"), "default": "uA",
                "choices": [["uA", "µA/cm²"], ["mA", "mA/cm²"], ["A", "A/cm²"]]}] + _scale_option(p, res.get("ref"))
    ids = p.ids()
    presets = [_preset("kurve", p.t("Nur die Messkurve", "Measured curve only"), []),
               _preset("werte", p.t("Mit Kennzahlen", "With key figures"),
                       ids & {"tafel", "ecorr", "passiv", "durchbruch", "marken", "k.Ecorr", "k.icorr", "k.Rp", "k.rate", "k.passiv", "k.Eb"}),
               _preset("passiv", p.t("Passivbereich und Durchbruch", "Passive range and breakdown"),
                       ids & {"tafel", "ecorr", "passiv", "passiv.wert", "durchbruch", "durchbruch.wert", "jb", "transienten", "k.passiv", "k.Eb", "k.trans",
                              "ruecklauf", "eprot", "k.zyklisch"}),
               _preset("pruefung", p.t("Prüfung der Messung", "Check of the measurement"),
                       ids & {"tafel", "fenster", "rp", "ecorr", "marken", "ocp", "transienten", "k.n", "k.ocp", "k.r2"})]
    return p.spec(options=options, presets=presets, name=p.t("Polarisationskurve", "Polarisation curve"))


def ocp(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("fenster", "Mittelungsfenster", "Averaging window", "m", caption=p.t("dem Mittelungsfenster", "the averaging window"))
    p.add("endwert", "Endwert", "Final value", "m", caption=p.t("dem Endwert", "the final value"))
    p.add("endwert.wert", "Wert an der Linie", "Value at the line", "l", off=True, parent="endwert")
    p.add("gerade", "Driftgerade", "Drift line", "f", off=True, caption=p.t("der Driftgeraden", "the drift line"))
    p.add("grenze", "Driftgrenze als Keil", "Drift limit as a wedge", "m", off=True, caption=p.t("der Driftgrenze", "the drift limit"),
          hint=p.t("Band der Steigungen ±Grenze durch den Endwert", "Band of slopes ±limit through the final value"))
    if res.get("E_device") is not None:
        p.add("geraet", "Endwert laut Gerät", "Final value per instrument", "m", off=True, caption=p.t("dem Gerätewert", "the instrument's value"))
    if res.get("Ecorr_pdp") is not None:
        p.add("ecorr", "E_corr der Polarisation", "E_corr of the scan", "m", off=True, caption=p.t("dem E_corr der Polarisation", "the E_corr of the scan"))
    p.add("extrem", "Extremwert", "Extreme value", "m", off=True, caption=p.t("dem Extremwert", "the extreme value"),
          hint=p.t("Maximum oder Minimum, je nachdem, was weiter vom Endwert liegt", "Maximum or minimum, whichever lies further from the final value"))
    p.key("k.drift", "Drift", "Drift")
    p.key("k.n", "Punkte im Fenster", "Points in the window")
    p.key("k.stabil", "Stabilität gegen die Grenze", "Stability against the limit")
    p.key("k.form", "Form des Verlaufs", "Shape of the record")
    p.key("k.dE", "Abstand E_corr − E_OCP", "Distance E_corr − E_OCP", res.get("dE_corr") is not None)
    p.key("k.dauer", "Dauer der Aufzeichnung", "Length of the record", res.get("t_total") is not None)
    p.key("k.spanne", "Spanne E_min … E_max", "Span E_min … E_max", res.get("E_min") is not None)
    options = [{"id": "zeit", "label": p.t("Zeitachse", "Time axis"), "default": "s",
                "choices": [["s", "s"], ["min", "min"]]}] + _scale_option(p, res.get("ref"))
    ids = p.ids()
    presets = [_preset("kurve", p.t("Nur die Messkurve", "Measured curve only"), []),
               _preset("werte", p.t("Mit Drift", "With drift"), ids & {"fenster", "endwert", "gerade", "k.drift", "k.n", "k.stabil"}),
               _preset("pruefung", p.t("Prüfung vor der Polarisation", "Check before the scan"),
                       ids & {"fenster", "endwert", "gerade", "grenze", "geraet", "ecorr", "extrem", "k.drift", "k.stabil", "k.form", "k.dE"})]
    return p.spec(options=options, presets=presets, name=p.t("Ruhepotential", "Open-circuit potential"))


def cpt(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("kriterium", "Stromkriterium", "Current criterion", "m", caption=p.t("dem Stromkriterium", "the current criterion"), cites=["astmg150"])
    if res.get("result"):
        p.add("cpt", "Kritische Lochfrasstemperatur", "Critical pitting temperature", "m", caption=p.t("der CPT", "the CPT"), cites=["astmg150"])
    p.key("k.cpt", "CPT und Kriterium", "CPT and criterion")
    return p.spec(presets=[_preset("werte", p.t("Mit CPT", "With CPT"), p.ids())], name=p.t("Temperaturrampe", "Temperature ramp"))


def couple(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("ecouple", "Kopplungspotential", "Couple potential", "m", caption=p.t("dem Kopplungspotential", "the couple potential"), cites=["wagner1938"])
    p.add("igalv", "Galvanischer Strom", "Galvanic current", "m", caption=p.t("dem galvanischen Strom", "the galvanic current"), cites=["wagner1938"])
    p.key("k.anode", "Anode und ihre Stromdichte", "Anode and its current density")
    p.key("k.flaeche", "Flächen der Elektroden", "Areas of the electrodes")
    return p.spec(presets=[_preset("werte", p.t("Mit Kennwerten", "With values"), p.ids())], name=p.t("Galvanische Kopplung", "Galvanic couple"))


def overlay(res: dict, lang: str, step: str) -> dict:
    """Mehrere Proben in einem Bild (EC-5)."""
    st = res["stats"]
    p = _Parts(lang, step)
    p.add("ecorr", "E_corr jeder Kurve", "E_corr of each curve", "m", caption=p.t("E_corr jeder Kurve", "the E_corr of each curve"))
    p.add("mittel", "Mittleres E_corr", "Mean E_corr", "m", caption=p.t("dem mittleren E_corr", "the mean E_corr"))
    if st["Eb"]["n"]:
        p.add("eb", "E_b jeder Kurve", "E_b of each curve", "m", off=True, caption=p.t("E_b jeder Kurve", "the E_b of each curve"))
    p.key("k.n", "Zahl der Kurven", "Number of curves")
    p.key("k.ecorr", "E_corr: Mittelwert ± s", "E_corr: mean ± s", st["Ecorr"].get("s") is not None)
    p.key("k.icorr", "i_corr: geometrisches Mittel und Streufaktor", "i_corr: geometric mean and scatter factor", st["lg_icorr"].get("s") is not None)
    p.key("k.eb", "E_b: Mittelwert ± s", "E_b: mean ± s", st["Eb"].get("s") is not None)
    return p.spec(presets=[_preset("werte", p.t("Mit Kennwerten", "With values"), p.ids())], name=p.t("Mehrere Proben", "Several samples"))


def series(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("paar", "Paar in der Reihe", "Couple in the series", "m", caption=p.t("dem Paar", "the couple"), cites=["calder1995", "astmg82"])
    if res.get("Ecorr_sce") is not None:
        p.add("ecorr", "Gemessenes E_corr", "Measured E_corr", "m", caption=p.t("dem gemessenen E_corr", "the measured E_corr"))
    p.key("k.dE", "Potentialdifferenz", "Potential difference")
    p.key("k.grenze", "Grenze der Umgebung", "Limit of the environment")
    return p.spec(presets=[_preset("werte", p.t("Mit Grenze", "With limit"), p.ids())], name=p.t("Galvanische Reihe", "Galvanic series"))


def pourbaix(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("namen", "Namen der Felder", "Names of the fields", "l", caption=p.t("den Namen der Felder", "the names of the fields"))
    p.add("wasser", "Wasserlinien", "Water lines", "m", caption=p.t("den Wasserlinien", "the water lines"))
    p.add("punkt", "Gemessenes E_corr", "Measured E_corr", "m", caption=p.t("dem gemessenen E_corr", "the measured E_corr"))
    p.key("k.feld", "Feld des Messpunkts", "Field of the measured point")
    p.key("k.aktiv", "Aktivität und schmale Felder", "Activity and narrow fields")
    return p.spec(presets=[_preset("werte", p.t("Mit Messpunkt", "With measured point"), p.ids())], name=p.t("Potential-pH-Diagramm", "Potential–pH diagram"))


def signatures(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    ide = res.get("ident") or {}
    p.add("fenster", "Fenster der Klassen", "Windows of the classes", "d", cites=sorted({k for c in (ide.get("candidates") or [])[:3] for k in c.get("src", [])}))
    p.add("beobachtet", "Gemessene Werte", "Measured values", "m", caption=p.t("den gemessenen Werten", "the measured values"))
    p.add("wert", "Wert je Klasse", "Score per class", "l", off=True, hint=p.t("In der Achsenbeschriftung", "In the axis label"),
          caption=p.t("dem Wert je Klasse", "the score per class"))
    if ide.get("scale_known"):
        p.add("transpassiv", "Transpassive Grenze (+1 V vs. SCE)", "Transpassive limit (+1 V vs SCE)", "m", off=True,
              caption=p.t("der transpassiven Grenze", "the transpassive limit"))
    p.key("k.top", "Beste Klasse", "Best class")
    p.key("k.n", "Zahl der Klassen", "Number of classes")
    words = {"E": p.t("E_corr und E_b", "E_corr and E_b"), "i": p.t("i_corr und i_pass", "i_corr and i_pass")}
    options = [{"id": "merkmal", "label": p.t("Merkmal", "Feature"), "default": "E", "words": words,
                "choices": [["E", words["E"] + " (vs. SCE)"], ["i", words["i"]]]}] if ide.get("scale_known") else []
    return p.spec(options=options, presets=[_preset("werte", p.t("Mit Werten", "With scores"), p.ids())],
                  name=p.t("Einordnung des Metalls", "Classification of the metal"))


def lmp(data: dict, predict: dict | None, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Versuche", "Tests", "d", calc=False)
    p.add("kurve", "Ausgleichskurve", "Fitted curve", "f")
    if predict and predict.get("t_h"):
        p.add("vorhersage", "Vorhersage", "Prediction", "m", off=True,
              caption=p.t("der vorhergesagten Bruchzeit", "the predicted rupture time"))
    p.key("k.gl", "Gleichung der Kurve", "Equation of the curve")
    p.key("k.C", "Konstante C", "Constant C")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", data.get("r2") is not None)
    p.key("k.n", "Zahl der Versuche", "Number of tests", bool(data.get("n")))
    rows = data.get("rows")
    options = _leave_out(p, CH.numbered(len(data["P"])), _keep_poly(list(zip(map(_same, rows["T"]), map(_same, rows["t"]))), data["deg"]),
                         f"{step}-lmp", "kurve") if rows else []
    return p.spec(options=options, name=p.t("Larson-Miller", "Larson-Miller"))


def norton(data: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Versuche", "Tests", "d", calc=False)
    p.add("gerade", "Ausgleichsgeraden", "Fit lines", "f")
    p.key("k.n", "Spannungsexponent n", "Stress exponent n")
    p.key("k.Q", "Aktivierungsenergie Q", "Activation energy Q", data.get("Q_kJ") is not None)
    p.key("k.lgA", "Konstante lg A", "Constant lg A")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", data.get("r2") is not None)
    pts = data["points"]
    options = _leave_out(p, CH.numbered(len(pts)), _keep_norton(pts), f"{step}-norton", "gerade")
    return p.spec(options=options, name=p.t("Norton", "Norton"))


# ----------------------------------------------------------------------------- Elektrochemie (EC-10)
def cv(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    pk = res.get("peaks") or {}
    p.add("kurve", "Messkurve", "Measured curve", "d", calc=False)
    if pk.get("anodic") or pk.get("cathodic"):
        p.add("peaks", "Peaks mit Lage und Höhe", "Peaks with position and height", "m")
        p.add("basis", "Grundlinien der Peakströme", "Baselines of the peak currents", "m", off=True,
              caption=p.t(" mit den Grundlinien der Peakströme", " with the baselines of the peak currents"))
    p.key("k.dEp", "Peakabstand ΔE_p", "Peak separation ΔE_p", pk.get("dEp") is not None)
    p.key("k.Ehalf", "Halbstufenpotential E½", "Half-wave potential E½", pk.get("E_half") is not None)
    p.key("k.ratio", "Verhältnis der Peakströme", "Ratio of the peak currents", pk.get("ratio") is not None)
    p.key("k.v", "Vorschubgeschwindigkeit", "Scan rate", bool(res.get("v")))
    return p.spec(name=p.t("Zyklovoltammogramm", "Cyclic voltammogram"))


def rs(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Peakströme", "Peak currents", "d", calc=False)
    p.add("gerade", "Ausgleichsgerade mit D", "Fit line with D", "f")
    p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["rs"].get("r2") is not None)
    p.key("k.s", "Steigung", "Slope")
    return p.spec(name="Randles–Ševčík")


def eis(res: dict, lang: str, step: str, bode: bool = False) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messpunkte", "Measured points", "d", calc=False)
    p.add("modell", "Angepasstes Ersatzschaltbild", "Fitted equivalent circuit", "f")
    if res.get("derived"):
        p.add("scheitel", "Scheitelfrequenz je RC-Glied", "Apex frequency of each RC element", "m")
    if not bode:
        for n in res["names"]:
            p.key(f"k.{n}", f"Parameter {n}", f"Parameter {n}")
        p.key("k.chi", "χ² je Freiheitsgrad", "χ² per degree of freedom", res.get("chi2_red") is not None)
    return p.spec(name="Bode" if bode else "Nyquist")


def zyklen(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("entladen", "Entladekapazität", "Discharge capacity", "d")
    p.add("laden", "Ladekapazität", "Charge capacity", "d")
    if res.get("fade"):
        p.add("gerade", "Ausgleichsgerade des Kapazitätsverlusts", "Fit line of the capacity loss", "f")
        p.add("grenze", "Grenze des Lebensendes", "End-of-life limit", "m")
    p.add("ce", "Coulomb-Effizienz", "Coulombic efficiency", "d")
    if any(r.get("EE") for r in res["cycles"]):
        p.add("ee", "Energieeffizienz", "Energy efficiency", "d")
    return p.spec(name=p.t("Kapazität je Zyklus", "Capacity per cycle"))


def dqdv(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("kurven", "dQ/dU beim Laden und Entladen", "dQ/dU on charge and discharge", "d")
    if any((res["dqdv"].get(k) or {}).get("peaks") for k in ("charge", "discharge")):
        p.add("peaks", "Peaks mit Spannung", "Peaks with voltage", "m")
    return p.spec(name="dQ/dV")


def cottrell(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Strom im Zeitfenster", "Current in the time window", "d", calc=False)
    if res.get("cottrell"):
        p.add("gerade", "Ausgleichsgerade mit D", "Fit line with D", "f")
        p.key("k.r2", "Bestimmtheitsmass R²", "R²", res["cottrell"].get("r2") is not None)
    return p.spec(name="Cottrell")


def polar(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("punkte", "Messpunkte", "Measured points", "d", calc=False)
    p.add("modell", "Angepasste Kurve", "Fitted curve", "f")
    p.add("bezug", "Spannung bei der Bezugsstromdichte", "Voltage at the reference current density", "m")
    p.key("k.rev", "Reversible Zellspannung", "Reversible cell voltage", True)
    p.key("k.tn", "Thermoneutrale Spannung", "Thermoneutral voltage", True)
    p.key("k.b", "Tafel-Steigung b", "Tafel slope b", True)
    p.key("k.R", "Flächenwiderstand R", "Area-specific resistance R", True)
    p.key("k.eff", "Spannungswirkungsgrad", "Voltage efficiency", True)
    return p.spec(name=p.t("Polarisationskurve", "Polarisation curve"))


def power(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    p.add("kurve", "Leistungsdichte", "Power density", "d")
    p.add("pmax", "Maximum", "Maximum", "m")
    p.key("k.u", "Spannung beim Maximum", "Voltage at the maximum", True)
    return p.spec(name=p.t("Leistungsdichte", "Power density"))


# ----------------------------------------------------------------------------- Wärmebehandlung
def temper(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    keys = [f for f in res["frames"] if not f.get("inter")]
    if keys:
        p.add("bilder", "Zeitpunkte der Bilder", "Times of the frames", "m", calc=False)
        p.add("bilder.nr", "Nummern", "Numbers", "l", parent="bilder", calc=False)
        p.add("bilder.name", "Namen der Zustände", "Names of the states", "l", off=True, parent="bilder", calc=False)
        p.add("bilder.T", "Temperaturen", "Temperatures", "l", off=True, parent="bilder", calc=False)
    if len(keys) != len(res["frames"]):
        p.add("zwischen", "Zwischenbilder", "Intermediate frames", "m", calc=False)
    return p.spec(name=p.t("Temperaturverlauf", "Temperature path"))
