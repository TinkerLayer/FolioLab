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
def tafel(res: dict, lang: str, step: str) -> dict:
    p = _Parts(lang, step)
    bv = res.get("bv") or {}
    p.add("tafel", "Tafel-Geraden", "Tafel lines", "f")
    p.add("ecorr", "Korrosionspunkt", "Corrosion point", "m")
    p.add("ecorr.wert", "Werte am Punkt", "Values at the point", "l", off=True, parent="ecorr")
    p.key("k.Ecorr", "Korrosionspotential E_corr", "Corrosion potential E_corr")
    p.key("k.icorr", "Korrosionsstromdichte i_corr", "Corrosion current density i_corr")
    p.key("k.r2", "R² der Tafel-Geraden", "R² of the Tafel lines", res.get("r2_a") is not None)
    p.key("k.Rp", "Polarisationswiderstand R_p", "Polarisation resistance R_p", bool(res.get("Rp")))
    p.key("k.rate", "Abtragsrate", "Corrosion rate", bool(res.get("rate")))
    p.key("k.bv", "Butler-Volmer-Anpassung", "Butler-Volmer fit", bool(bv) and not bv.get("error"))
    return p.spec(presets=[_preset("werte", p.t("Mit Kennzahlen", "With key figures"),
                                   p.ids() & {"tafel", "ecorr", "k.Ecorr", "k.icorr", "k.Rp", "k.rate"})],
                  name=p.t("Polarisationskurve", "Polarisation curve"))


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
