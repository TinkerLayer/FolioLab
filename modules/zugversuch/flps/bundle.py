"""Ergebnisse als Folio-Lab-Bundle fuer den Berichtseditor.

Eine Messung: Verlauf, linearer Abschnitt, Abweichung, Spannungs-Dehnungs-Feld und Kandidaten
als Vektorgrafik, Kennwerttabelle, Referenzvergleich, Werte als \\labval-Makros, Messdaten als
CSV, Zitate (Norm der Probe, Quelle der Werkstoffwerte, Rohdaten) und Text fuer Methodik und
Ergebnisse. Mehrere Messungen: Ueberlagerungen, Kennwerte nebeneinander und Vergleichstabelle.
Sprache der Beschriftungen: Deutsch oder Englisch.
"""
from __future__ import annotations

import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.text import Text  # noqa: E402
from matplotlib.ticker import FuncFormatter, ScalarFormatter  # noqa: E402

try:
    from labbundle import Bundle, booktabs, cite, num, slugify, split_sentences, tex_escape  # noqa: E402
except ImportError:  # Modul ausserhalb des Hubs gestartet: SDK aus dem Suite-Ordner holen
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk" / "python"))
    from labbundle import Bundle, booktabs, cite, num, slugify, split_sentences, tex_escape  # noqa: E402
import labcompose  # noqa: E402  (the SDK folder is on the path by now)

from . import alloys as alloys_mod  # noqa: E402
from . import peaks as peaks_mod  # noqa: E402
from . import report_values as RV  # noqa: E402
from .analyse import PHASES, Result, specimen_label  # noqa: E402
from .export import charts as C  # noqa: E402

FIG = (6.4, 3.6)
RO_KEY = "ramberg-osgood-1943"   # Modell der idealisierten Werkstoffkurven (flps/alloys.py, curve_model)

# Normen der Probenformen -> Literaturangabe. Ausgabejahr nur, wo es sicher ist; ohne Jahr steht im Literatureintrag
# "Ausgabe prüfen". Die Masse von data/specimens.json für ISO 527-2 folgen der Ausgabe 2012 (Feld "ausgabe" dort).
NORMS = {
    "ISO 527-2": ("iso527-2", "ISO 527-2", "Plastics -- Determination of tensile properties -- Part 2: Test conditions for moulding and extrusion plastics", "2012"),
    "ISO 527-3": ("iso527-3", "ISO 527-3", "Plastics -- Determination of tensile properties -- Part 3: Test conditions for films and sheets", "2018"),
    "ISO 6892-1": ("iso6892-1", "ISO 6892-1", "Metallic materials -- Tensile testing -- Part 1: Method of test at room temperature", "2019"),
    "ISO 37": ("iso37", "ISO 37", "Rubber, vulcanized or thermoplastic -- Determination of tensile stress-strain properties", "2017"),
    "DIN 53504": ("din53504", "DIN 53504", "Prüfung von Kautschuk und Elastomeren -- Bestimmung von Reißfestigkeit, Zugfestigkeit, Reißdehnung und Spannungswerten im Zugversuch", ""),
    "ASTM D638": ("astm-d638", "ASTM D638", "Standard Test Method for Tensile Properties of Plastics", ""),
    "ASTM D882": ("astm-d882", "ASTM D882", "Standard Test Method for Tensile Properties of Thin Plastic Sheeting", ""),
    "ASTM D412": ("astm-d412", "ASTM D412", "Standard Test Methods for Vulcanized Rubber and Thermoplastic Elastomers -- Tension", ""),
    "ASTM E8": ("astm-e8", "ASTM E8/E8M", "Standard Test Methods for Tension Testing of Metallic Materials", ""),
    "DIN 50125": ("din50125", "DIN 50125", "Prüfung metallischer Werkstoffe -- Zugproben", ""),
    "ISO 1924-2": ("iso1924-2", "ISO 1924-2", "Paper and board -- Determination of tensile properties -- Part 2: Constant rate of elongation method (20 mm/min)", "2008"),
    "ISO 1924-3": ("iso1924-3", "ISO 1924-3", "Paper and board -- Determination of tensile properties -- Part 3: Constant rate of elongation method (100 mm/min)", "2005"),
    "ISO 13934-1": ("iso13934-1", "ISO 13934-1", "Textiles -- Tensile properties of fabrics -- Part 1: Determination of maximum force and elongation at maximum force using the strip method", "2013"),
}

# ----------------------------------------------------------------------------- Sprache
T = {
    "de": {
        "title1": "Zugversuch {n}", "titleN": "Zugversuche {n}",
        "fig_curve": "{q}-{{opt:x}}-Verlauf der Messung {n}{{?phasen| nach Phasen}}{{parts}}.",
        "fig_fit": "Messpunkte der Messung {n} gegen die verlängerte Ausgleichsgerade des linearen Abschnitts.",
        "fig_dev": "Abweichung der Messpunkte von der Ausgleichsgeraden mit der Schwelle des Fliessbeginns ({thr}\\,\\% von {ref}).",
        "fig_field": "Gemessene Spannungs-Dehnungs-Kurve{{parts}}. Dehnung aus dem {src}.",
        "fig_field_note": "Die Werkstoffkurven sind idealisiert und dienen nur der Orientierung.",
        "fig_cand": "Fliessbeginn und Zugfestigkeit der Messung im Vergleich mit den nächstliegenden Werkstoffen der Gruppe {g}.",
        "fig_field_key": " Die Zahlen an den Kurvenenden bezeichnen die Werkstoffe im Schlüssel; Kennwerte aus den angegebenen Quellen.",
        "tab_src": "Werkstoffe des Spannungs-Dehnungs-Felds {g} mit den Kennwerten, aus denen ihre Kurven idealisiert sind (Nummern wie im Diagramm){cont}.",
        "cont": ", Fortsetzung",
        "h_src": ["Nr.", "Werkstoff", "$R_{p0,2}$ [MPa]", "$R_m$ [MPa]", "$A$ [\\%]", "$E$ [GPa]", "Quelle"],
        "mat_title": "Werkstoffkennwerte {n}",
        "fig_sketch": "Probengeometrie: {s}.",
        "fig_ov_time": "Überlagerter Verlauf der Messungen {n}.",
        "fig_ov_strain": "Überlagerte Spannungs-Dehnungs-Kurven der Messungen {n}.",
        "fig_kpis": "Kennwerte der Messungen {n} im Vergleich.",
        "tab_kv": "Kennwerte der Messung {n}.", "tab_ref": "Messung {n} im Vergleich mit dem Referenzwerkstoff {r} (Sollwerte, nicht gemessen). Abweichung = (Messung $-$ Referenz)/Referenz. Der Fliessbeginn ist eine Abweichungsschwelle, keine $R_{{p0,2}}$; seine Abweichung von der Referenz dient nur der Orientierung.",
        "tab_cmp": "Kennwerte der Messungen im Vergleich.",
        "col_q": "Kennwert", "col_v": "Wert", "col_meas": "gemessen", "col_ref": "Referenz", "col_dev": "Abweichung",
        "col_name": "Messung",
        "data": "Messdaten der Messung {n}: Zeit, Kraft{more}.",
        # Datenteile hinter den Abbildungen (IN-9): die Punkte, die die Abbildung zeichnet
        "q_st": "Spannung", "q_f": "Kraft",
        "data_fit": "Linearer Abschnitt der Messung {n}: Zeit, {q}, verlängerte Ausgleichsgerade, Fitfenster.",
        "data_dev": "Abweichung der Messpunkte der Messung {n} von der Ausgleichsgeraden: Zeit, Abweichung{thr}.",
        "data_dev_thr": ", Schwelle des Fliessbeginns",
        "data_field": "Spannungs-Dehnungs-Feld {g} mit der Messung {n}: Dehnung, Spannung, Kurve (Messung, Grenzen, Werkstoffe{ref}).",
        "data_field_ref": ", Referenz",
        "data_cand": ("Fliessbeginn und Zugfestigkeit der Messung {n} und der nächstliegenden Werkstoffe der Gruppe {g}: "
                      "Nummer, Fliessbeginn bzw. Rp0,2, Rm, Werkstoff, Rolle."),
        "data_peaks": "Lastspitzen der Messung {n}: Nummer, Zeit und {q} von Spitze und Tal, Kennwerte je Spitze{env}.",
        "data_peaks_env": ", Hüllkurve",
        "data_pkfit": "Spitzenlasten der Messung {n} mit den Ausgleichskurven: Nummer, {x}, Spitzenlast, Ausgleichskurven, im Ausgleich.",
        "data_ov_time": "Überlagerter Verlauf der Messungen {n}: Zeit, {q}, Messung.",
        "data_ov_strain": "Überlagerte Spannungs-Dehnungs-Kurven der Messungen {n}: Dehnung, Spannung, Messung.",
        "data_kpis": "Kennwerte der Messungen {n}: Nummer, Fliessbeginn, Maximum, vor dem Bruch, Plateau, Messung.",
        "rows": {"a0": "Querschnitt $A_0$", "l0": "Messlänge $L_0$", "v": "Prüfgeschwindigkeit", "yield": "Fliessbeginn ({thr}\\,\\%)",
                 "max_s": "Zugfestigkeit $R_m$", "max_f": "Maximalkraft $F_\\mathrm{{max}}$", "brk": "vor dem Bruch",
                 "drop": "Abfall Maximum bis Bruch", "hold": "Haltezeit über {h}\\,\\%", "ratio": "Verhältnis Maximum/Fliessbeginn",
                 "e": "Elastizitätsmodul (scheinbar)", "k": "Steigung linearer Abschnitt", "r2": "Bestimmtheitsmaß $R^2$",
                 "rate": "Abtastrate", "fmax": "Maximalkraft",
                 "agt": "Gesamtdehnung bei Höchstkraft $A_{gt}$", "ag": "Plastische Dehnung bei Höchstkraft $A_g$",
                 "at": "Gesamtdehnung beim Bruch $A_t$", "a": "Bruchdehnung $A$ ($A_t$ ohne elastischen Anteil)",
                 "app": " (scheinbar)", "yield_ref": "Fliessbeginn ({thr}\\,\\%) / $R_{{p0,2}}$ (nicht gleichartig)"},
        "methods_t": "Methodik", "results_t": "Ergebnisse",
        "src_trav": "Traversenweg (scheinbar)", "src_probe": "Weg an der Probe",
        "phase": {"Setzen": "Setzen", "elastisch": "elastisch", "plastisch": "plastisch", "Abfall": "Abfall",
                  "Anstieg": "Anstieg", "Lastspitzen": "Lastspitzen"},
        "fig_curve_np": "{q}-{{opt:x}}-Verlauf der Messung {n}{{?phasen| nach Phasen (ohne Einteilung elastisch/plastisch)}}{{parts}}.",
        "fig_dev_np": "Abweichung der Messpunkte von der Ausgleichsgeraden.",
    },
    "en": {
        "title1": "Tensile test {n}", "titleN": "Tensile tests {n}",
        "fig_curve": "{q}--{{opt:x}} curve of measurement {n}{{?phasen| by phase}}{{parts}}.",
        "fig_fit": "Data points of measurement {n} against the extended regression line of the linear section.",
        "fig_dev": "Deviation of the data points from the regression line, with the yield-onset threshold ({thr}\\,\\% of {ref}).",
        "fig_field": "Measured stress--strain curve{{parts}}. Strain from the {src}.",
        "fig_field_note": "The material curves are idealised, for orientation only.",
        "fig_cand": "Yield onset and tensile strength of the measurement compared with the closest materials of the group {g}.",
        "fig_field_key": " Numbers at the curve ends identify the materials in the key; property values from the sources given.",
        "tab_src": "Materials of the stress--strain field {g} with the property values their curves are idealised from (numbers as in the figure){cont}.",
        "cont": ", continued",
        "h_src": ["No.", "Material", "$R_{p0.2}$ [MPa]", "$R_m$ [MPa]", "$A$ [\\%]", "$E$ [GPa]", "Source"],
        "mat_title": "Material properties of {n}",
        "fig_sketch": "Specimen geometry: {s}.",
        "fig_ov_time": "Overlaid curves of the measurements {n}.",
        "fig_ov_strain": "Overlaid stress--strain curves of the measurements {n}.",
        "fig_kpis": "Key values of the measurements {n} compared.",
        "tab_kv": "Key values of measurement {n}.", "tab_ref": "Measurement {n} compared with the reference material {r} (nominal values, not measured). Deviation = (measurement $-$ reference)/reference. The yield onset is a deviation threshold, not $R_{{p0.2}}$; its deviation from the reference is for orientation only.",
        "tab_cmp": "Key values of the measurements compared.",
        "col_q": "Quantity", "col_v": "Value", "col_meas": "measured", "col_ref": "reference", "col_dev": "deviation",
        "col_name": "Measurement",
        "data": "Measured data of {n}: time, force{more}.",
        "q_st": "stress", "q_f": "force",
        "data_fit": "Linear section of {n}: time, {q}, extended regression line, fit window.",
        "data_dev": "Deviation of the data points of {n} from the regression line: time, deviation{thr}.",
        "data_dev_thr": ", yield-onset threshold",
        "data_field": "Stress-strain field {g} with {n}: strain, stress, curve (measurement, bounds, materials{ref}).",
        "data_field_ref": ", reference",
        "data_cand": ("Yield onset and tensile strength of {n} and the closest materials of the group {g}: "
                      "number, yield onset or Rp0.2, Rm, material, role."),
        "data_peaks": "Load peaks of {n}: number, time and {q} of peak and valley, values per peak{env}.",
        "data_peaks_env": ", envelope",
        "data_pkfit": "Peak loads of {n} with the fitted curves: number, {x}, peak load, fitted curves, in the fit.",
        "data_ov_time": "Overlaid curves of the measurements {n}: time, {q}, measurement.",
        "data_ov_strain": "Overlaid stress-strain curves of the measurements {n}: strain, stress, measurement.",
        "data_kpis": "Key values of the measurements {n}: number, yield onset, maximum, before break, plateau, measurement.",
        "rows": {"a0": "Cross-section $A_0$", "l0": "Gauge length $L_0$", "v": "Test speed", "yield": "Yield onset ({thr}\\,\\%)",
                 "max_s": "Tensile strength $R_m$", "max_f": "Maximum force $F_\\mathrm{{max}}$", "brk": "Before break",
                 "drop": "Drop maximum to break", "hold": "Hold time above {h}\\,\\%", "ratio": "Ratio maximum/yield onset",
                 "e": "Elastic modulus (apparent)", "k": "Slope of linear section", "r2": "Coefficient of determination $R^2$",
                 "rate": "Sampling rate", "fmax": "Maximum force",
                 "agt": "Total extension at maximum force $A_{gt}$", "ag": "Plastic extension at maximum force $A_g$",
                 "at": "Total extension at fracture $A_t$", "a": "Percentage elongation after fracture $A$ ($A_t$ minus elastic part)",
                 "app": " (apparent)", "yield_ref": "Yield onset ({thr}\\,\\%) / $R_{{p0.2}}$ (not like with like)"},
        "methods_t": "Methods", "results_t": "Results",
        "src_trav": "crosshead displacement (apparent)", "src_probe": "displacement measured on the specimen",
        "phase": {"Setzen": "settling", "elastisch": "elastic", "plastisch": "plastic", "Abfall": "drop",
                  "Anstieg": "rise", "Lastspitzen": "load peaks"},
        "fig_curve_np": "{q}--{{opt:x}} curve of measurement {n}{{?phasen| by phase (not divided into elastic and plastic)}}{{parts}}.",
        "fig_dev_np": "Deviation of the data points from the regression line.",
    },
}

# Beschriftungen der Diagramme, Deutsch -> Englisch (laengere zuerst).
_EN = [
    ("Werkstoffe im Feld (Kurvennummer)", "Materials in the field (curve number)"),
    ("Dehnung ε [%] (scheinbar)", "Strain ε [%] (apparent)"), ("Dehnung ε [%]", "Strain ε [%]"),
    ("Spannung σ [MPa]", "Stress σ [MPa]"), ("Spannung [MPa]", "Stress [MPa]"), ("Kraft |F| [N]", "Force |F| [N]"),
    ("Zeit t [s]", "Time t [s]"), ("Abfall (Einschnürung?)", "Drop (necking?)"), ("Abweichung", "Deviation"),
    ("Gerade aus dem Fitfenster", "Line from fit window"), ("Fitfenster", "Fit window"), ("Messpunkte", "Data points"),
    ("Rp0,2 bzw. Streckspannung", "Rp0.2 or yield stress"), ("(Messung)", "(measurement)"), ("Referenzwerkstoff", "Reference material"),
    ("Referenz", "Reference"), ("(Kurven aus Quellen)", "(curves from sources)"),
    ("(Kurve aus Quelle)", "(curve from source)"), ("(idealisiert, zur Orientierung)", "(idealised, for orientation)"),
    ("(idealisiert)", "(idealised)"), ("obere Grenze", "upper bound"),
    ("untere Grenze", "lower bound"), ("Fliessbeginn", "Yield onset"), ("Zugfestigkeit", "Tensile strength"),
    ("zurückgestuft", "downgraded"), ("unwahrscheinlich", "unlikely"), ("Kandidat", "Candidate"),
    ("Schwelle", "Threshold"), ("vor Bruch", "before break"), ("Bruch", "Break"), ("Setzen", "Settling"), ("Lastspitzen", "Load peaks"), ("Anstieg", "Rise"),
    ("elastisch", "elastic"), ("plastisch", "plastic"), ("Dicke", "Thickness"), ("Kennwerte", "Key values"),
    ("Edelstahl", "Stainless steel"), ("Gusseisen", "Cast iron"), ("Stahl", "Steel"), ("Kupfer", "Copper"),
    ("Titan", "Titanium"), ("Kunststoff verstärkt", "Reinforced plastics"), ("Kunststoff", "Plastics"),
    ("Folie", "Film"), ("Papier", "Paper"), ("Holz", "Wood"), ("Faserverbund", "Fibre composite"),
    ("alle Metalle", "all metals"), ("alle Werkstoffe", "all materials"), ("Feld ", "Field "),
    (" bis ", " to "), (" von ", " of "),
]


def _translate(fig, lang: str, keep: set[str]):
    """Beschriftungen einer fertigen Figur auf Englisch umstellen, Dezimalkomma -> Punkt."""
    if lang != "en":
        return
    def tr(s: str) -> str:
        if not s or s in keep:
            return s
        out = s
        for de, en in _EN:
            if de in out and not any(de in k for k in keep if k in out):
                out = out.replace(de, en)
        out = re.sub(r"^Messung(?=$| \d)", "Measurement", out)
        return re.sub(r"(\d),(\d)", r"\1.\2", out)

    for ax in [*fig.axes, *(c for a in fig.axes for c in a.child_axes)]:    # auch die rechte Achse in N
        for axis in (ax.xaxis, ax.yaxis):
            fmt_ = axis.get_major_formatter()
            if isinstance(fmt_, FuncFormatter) and getattr(fmt_, "func", None) is C._cf:
                f = ScalarFormatter()
                f.set_useOffset(False)
                axis.set_major_formatter(f)
            elif hasattr(fmt_, "seq"):  # feste Beschriftungen (Kategorien), aeltere matplotlib
                fmt_.seq = [tr(s) for s in fmt_.seq]
            elif isinstance(fmt_, FuncFormatter):  # feste Beschriftungen ab matplotlib 3.10
                axis.set_major_formatter(FuncFormatter(lambda x, pos, _f=fmt_.func: tr(_f(x, pos))))
    for t in fig.findobj(Text):
        if t.get_gid() == "keep":      # Werkstoffnamen und Kurvennummern bleiben, wie sie sind
            continue
        s = t.get_text()
        out = tr(s)
        if out != s:
            t.set_text(out)


def _fig(draw, lang, keep, size=FIG):
    """A function that draws the figure: labbundle calls it only when the figure is written, so the preview of one
    figure in the hub's editing window does not draw the others."""
    def make():
        fig, ax = plt.subplots(figsize=size)
        draw(ax)
        ax.set_title("")
        _translate(fig, lang, keep)
        fig.tight_layout()
        return fig
    return make


def _layers(draw, lang, keep, size=FIG):
    """As _fig for a figure with parts to choose from: ``draw(ax, show, options)`` (labcompose)."""
    def make(show=None, options=None):
        fig, ax = plt.subplots(figsize=size)
        draw(ax, show, options)
        ax.set_title("")
        _translate(fig, lang, keep)
        fig.tight_layout()
        return fig
    return make


def _curve_options(r: Result, lang: str) -> list:
    de = lang == "de"
    names = {"t": "Zeit" if de else "time", "strain": "Dehnung" if de else "strain",
             "weg": "Traversenweg" if de else "crosshead travel"}
    return [{"id": "x", "label": "x-Achse" if de else "x axis", "default": "t",
             "choices": [[k, names[k]] for k in C.curve_axes(r)], "words": {"strain": "Dehnungs"} if de else {}},
            *_unit_option(r, lang, legend=True), *_leave_out(r, lang, "huellkurve")]


def _leave_out(r: Result, lang: str, needs: str = "") -> list:
    """Single load peaks left out of the fit, for this figure. Starts with those the module already leaves out."""
    pk = r.kv.get("peaks") or {}
    if not C.has_peaks(r) or not (pk.get("fit") or {}).get("best") or len(pk["list"]) <= peaks_mod.MIN_FIT:
        return []
    de = lang == "de"
    return [labcompose.points_option(
        [e["nr"] for e in pk["list"]], "Punkte im Ausgleich" if de else "Points in the fit",
        " Nicht im Ausgleich: Nr. {list}." if de else " Not in the fit: no. {list}.",
        default=(pk.get("fit") or {}).get("excluded") or (), min_left=peaks_mod.MIN_FIT, needs=needs, of=r.name,
        hint=("Gilt für diese Abbildung. Tabellen und Kennwerte im Bericht ändern sich erst, wenn die Punkte im Modul "
              "Zugversuch abgewählt werden." if de else
              "Applies to this figure. Tables and values in the report change only when the points are deselected in "
              "the Zugversuch module."))]


def _out_words(r: Result, needs: str = "huellkurve") -> str:
    """Caption words for the peaks that are not in the fit, while the fit is shown (``needs``: its part)."""
    if not _leave_out(r, "de"):
        return ""
    return "{?" + needs + "|{opt:ohne}}" if needs else "{opt:ohne}"


def _unit_option(results, lang: str, legend: bool = False) -> list:
    """N, MPa or both for the y axis and the values at the points. With both, MPa is on the left and N on the right. The
    default is the measured unit, so nothing changes until chosen. words: the quantity in the caption ("Kraft-Zeit-Verlauf");
    scale: what the window multiplies a typed y range by, so it stays on the same part of the curve. ``legend``: the figure
    has values in its legend, so it also offers the unit preferred there (the window remembers that choice)."""
    de = lang == "de"
    rs = results if isinstance(results, (list, tuple)) else [results]
    label = "Einheit" if de else "Unit"
    words = {"N": "Kraft" if de else "Force", "MPa": "Spannungs" if de else "Stress",
             "beide": "Spannungs-/Kraft" if de else "Stress/force"}
    if not all(r.a0 for r in rs):
        return [{"id": "einheit", "label": label, "default": "N", "choices": [["N", "N"]], "words": words,
                 "note": ("Für MPa fehlt der Querschnitt A₀ der Probe (im Modul Zugversuch eintragen)." if de else
                          "MPa needs the specimen's cross-section A₀ (enter it in the Zugversuch module).")}]
    out = {"id": "einheit", "label": label, "default": "MPa", "words": words,
           "choices": [["N", "N"], ["MPa", "MPa"], ["beide", "N und MPa" if de else "N and MPa"]]}
    if len({r.a0 for r in rs}) == 1:              # a series with different cross-sections has no single factor
        out["scale"] = {"N": float(rs[0].a0), "MPa": 1.0, "beide": 1.0}
    if not legend:
        return [out]
    return [out, {"id": "legende", "label": "Einheit in der Legende" if de else "Unit in the legend", "default": "auto",
                  "remember": True, "choices": [["auto", "wie die Einheit" if de else "same as the unit"], ["N", "N"],
                                                ["MPa", "MPa"], ["beide", "N und MPa" if de else "N and MPa"]]}]


def _stat_parts(r: Result, lang: str, keys=None) -> list:
    """Key figures that can stand in the legend, as parts that are off until chosen."""
    de = lang == "de"
    g = "Kennzahlen in der Legende" if de else "Key figures in the legend"
    names = {"k.max": ("Höchstwert", "Maximum value"), "k.linear": ("Steigung und R² des linearen Abschnitts", "Slope and R² of the linear section"),
             "k.n": ("Anzahl Lastspitzen", "Number of load peaks"), "k.abfall": ("Mittlerer Abfall Spitze zum Tal", "Mean drop from peak to valley"),
             "k.delta": ("Mindestabfall Δ", "Minimum drop Δ"), "k.dauer": ("Mittlere Dauer des Abfalls", "Mean duration of the drop"),
             "k.ratio": ("Mittleres Verhältnis aufeinanderfolgender Spitzen", "Mean ratio of consecutive peaks"),
             "k.anstieg": ("Mittlerer Anstieg vor der Spitze", "Mean rise before the peak"), "k.arbeit": ("Summe der Arbeit", "Total work"),
             "k.gl.line": ("Gleichung der Geraden", "Equation of the line"), "k.gl.exp": ("Gleichung der Exponentialfunktion", "Equation of the exponential")}
    need = {"k.linear": ["linear"], "k.gl.line": ["lastspitzen", "ausgleich"], "k.gl.exp": ["lastspitzen", "ausgleich"], "k.max": []}
    have = C.curve_stats(r, lang)
    return [{"id": k, "label": names[k][0 if de else 1], "group": g, "off": True, "steps": need.get(k, ["lastspitzen"])}
            for k in names if k in have and (keys is None or k in keys)]


def _curve_parts(r: Result, lang: str, base: str, marks_txt: dict) -> list:
    """Everything the measured-curve figures can show. ``base``: the figure whose default it is."""
    de = lang == "de"
    on = C.CURVE_DEFAULT[base]
    G = {"c": "Messkurve" if de else "Measured curve", "l": "Linearer Abschnitt" if de else "Linear section",
         "p": "Lastspitzen" if de else "Load peaks", "m": "Marken und Linien" if de else "Marks and lines"}

    def part(pid, label, group, caption="", steps=(), parent="", hint=""):
        return {"id": pid, "label": label, "group": G[group], "off": pid not in on, "caption": caption,
                "steps": list(steps), "parent": parent, "hint": hint}
    out = [part("phasen", "Phasen farbig" if de else "Phases in colour", "c",
                "" if base == "verlauf" else ("den farbig markierten Phasen" if de else "the phases in colour")),
           part("kurve", "Kurve einfarbig" if de else "Curve in one colour", "c"),
           part("phasenband", "Phasen als Hintergrund" if de else "Phases as background", "c",
                "den Phasen als farbigem Hintergrund" if de else "the phases as coloured background",
                hint="Zeigt, welcher Bereich zu welcher Phase gehört" if de else "Shows which area belongs to which phase"),
           part("ausgleich", "Ausgleichsgerade" if de else "Regression line", "l",
                "der Ausgleichsgeraden des linearen Abschnitts" if de else "the regression line of the linear section", ["linear"]),
           part("fitfenster", "Fitfenster" if de else "Fit window", "l",
                "dem Fitfenster der Geraden" if de else "the fit window of the line", ["linear"])]
    if C.has_peaks(r):
        pk = r.kv["peaks"]
        nd = _nd_sig(None, pk["delta"], sig_v=3)
        d = num(pk["delta"], nd, lang, r.unit)
        fit = pk.get("fit") or {}
        best = fit.get("best")
        out += [part("spitzen", "Lastspitzen" if de else "Load peaks", "p",
                     (f"{pk['n']} nummerierten Lastspitzen (je mit einem Lastabfall von mindestens {d} danach)" if de else
                      f"{pk['n']} numbered load peaks (each followed by a load drop of at least {d})"), ["lastspitzen"]),
                part("spitzen.nr", "Nummern" if de else "Numbers", "p", parent="spitzen"),
                part("spitzen.wert", "Werte" if de else "Values", "p", parent="spitzen"),
                part("taeler", "Täler" if de else "Valleys", "p", "den Tälern dazwischen" if de else "the valleys between them", ["lastspitzen"]),
                part("abfaelle", "Abfall Spitze zum Tal" if de else "Drop from peak to valley", "p",
                     "den Lastabfällen von jeder Spitze zu ihrem Tal" if de else "the load drop from each peak to its valley", ["lastspitzen"])]
        if best:
            dat = {"line": "Geraden", "exp": "Exponentialfunktion"}[best]
            out.append(part("huellkurve", "Hüllkurve (besseres Modell)" if de else "Envelope (better model)", "p",
                            (f"der besser passenden {dat} der Spitzenlasten als Hüllkurve" if de else
                             f"the better-fitting {_MODEL['en'][best]} of the peak loads as envelope"), ["lastspitzen", "ausgleich"]))
            other = "exp" if best == "line" else "line"
            if other in (fit.get("curve") or {}):
                out.append(part("huelle2", "Anderes Modell der Hüllkurve" if de else "Other envelope model", "p",
                                (f"der {_MODEL['de'][other]} als zweitem Modell" if de else
                                 f"the {_MODEL['en'][other]} as second model"), ["lastspitzen", "ausgleich"]))
    for pid, label in (("fliessbeginn", "Fliessbeginn" if de else "Yield onset"), ("maximum", "Maximum", ),
                       ("bruch", "Bruch" if de else "Break")):
        if pid in marks_txt:
            out.append(part(pid, label, "m", marks_txt[pid], ["linear"] if pid == "fliessbeginn" else []))
            out.append(part(pid + ".wert", "Wert anzeigen" if de else "Show value", "m", parent=pid))
    out.append(part("linie.max", "Höchstwert als Linie" if de else "Maximum as a line", "m",
                    "dem Höchstwert als Linie" if de else "the maximum as a line"))
    if (r.kv.get("plateau") or {}).get("mittel"):
        out.append(part("linie.plateau", "Plateau als Linie" if de else "Plateau as a line", "m",
                        "dem mittleren Plateau" if de else "the mean plateau"))
    return out + _stat_parts(r, lang)


def _curve_presets(r: Result, lang: str, parts: list) -> list:
    de = lang == "de"
    have = {p["id"] for p in parts}
    marks = [p for p in ("maximum", "maximum.wert", "fliessbeginn", "fliessbeginn.wert", "bruch", "bruch.wert") if p in have]
    out = [{"id": "seite", "label": "Wie auf der Modulseite" if de else "As on the module page",
            "on": ["phasen", "spitzen", "spitzen.nr", "huellkurve", *marks]}]
    if C.has_peaks(r):
        out.append({"id": "spitzen", "label": "Lastspitzen im Detail" if de else "Load peaks in detail",
                    "on": ["kurve", "spitzen", "spitzen.nr", "taeler", "abfaelle", "huellkurve", "k.n", "k.abfall"]})
    out.append({"id": "linear", "label": "Linearer Abschnitt" if de else "Linear section",
                "on": ["kurve", "ausgleich", "fitfenster", "k.linear", *[m for m in marks if m.startswith("fliess")]]})
    out.append({"id": "schlicht", "label": "Nur die Kurve" if de else "Curve only", "on": ["kurve"]})
    return out


def _norm(r: Result):
    from .analyse import SHAPES
    sh = SHAPES.get(r.config.shape, {}) if r.config.specimen_mode == "norm" else {}
    return NORMS.get(sh.get("norm") or "")


def _cite_cmd(keys):
    return r"\cite{" + ",".join(keys) + "}" if keys else ""


def _safe_url(u: str) -> bool:
    """URL fields go into the .bib unescaped; only plain http(s) links without braces or spaces."""
    return bool(u) and u.startswith(("http://", "https://")) and not any(c in u for c in "{}\\ \n")


_VT_EN = (("Mitte der Spanne", "middle of the range"), ("Mindestwert", "minimum"), ("Höchstwert", "maximum"),
          ("Typwert", "typical"), ("unklar", "unclear"))


def _value_type_text(s: str, lang: str) -> str:
    if lang == "de":
        return s
    for de, en in _VT_EN:
        s = s.replace(de, en)
    return s


def _mat_cite(b: Bundle, a, lang: str) -> str:
    """Literaturangabe der Kennwerte eines Vergleichswerkstoffs (Quelle und Basis aus der Werkstoffdatenbank)."""
    key = "mat-" + slugify(a.name, 30)
    rec = getattr(a, "cite", None)
    if rec:  # strukturierte Quelle (eigener Werkstoff): richtiger Eintragstyp mit Autoren, DOI, Jahr
        import labcite
        if not labcite.errors(rec):
            extra = {}
            if a.basis:
                note = labcite.clean(rec).get("note")
                extra["note"] = tex_escape("; ".join(x for x in (note, a.basis) if x))
            return labcite.to_bib(b, key, rec, extra)
    url = getattr(a, "url", "")
    note = a.source or ("Quelle nicht angegeben" if lang == "de" else "source not given")
    if getattr(a, "value_type", ""):
        note += ("; Wertart: " if lang == "de" else "; value type: ") + _value_type_text(a.value_type, lang)
    if getattr(a, "check_note", ""):
        note += ("; nicht geprüft: " if lang == "de" else "; not checked: ") + a.check_note
    b.add_citation(key, "misc", title=tex_escape(T[lang]["mat_title"].format(n=a.name)),
                   howpublished=tex_escape(a.basis), note=tex_escape(note),
                   year=tex_escape(getattr(a, "year", "")),
                   url=url if _safe_url(url) else "", urldate=getattr(a, "accessed", "") if _safe_url(url) else "")
    return key


# ----------------------------------------------------------------------------- Eine Messung
def _curve_data(b: Bundle, r: Result, lang: str, piece: str = "messdaten", name: str | None = None) -> None:
    """Die Messkurve als Datenteil: im Bericht und für andere Module (Diagramme, Rechner) lesbar."""
    st = r.mode == "Spannung"
    de = lang == "de"
    header = ["t_s", "F_N"] + (["sigma_MPa"] if st else []) + (["eps_pct"] if r.strain is not None else []) + ["phase"]
    rows = []
    for i in range(len(r.t)):
        row = [round(float(r.t[i]), 4), float(r.force[i])]
        if st:
            row.append(float(r.y[i]))
        if r.strain is not None:
            row.append(float(r.strain[i] * 100))
        row.append(PHASES[int(r.phases[i])] if i < len(r.phases) else "")
        rows.append(row)
    more = (", Spannung" if de else ", stress") if st else ""
    more += (", Dehnung" if de else ", strain") if r.strain is not None else ""
    labels = {"t_s": r"Zeit $t$ [s]" if de else r"Time $t$ [s]", "F_N": r"Kraft $F$ [N]" if de else r"Force $F$ [N]",
              "sigma_MPa": r"Spannung $\sigma$ [MPa]" if de else r"Stress $\sigma$ [MPa]",
              "eps_pct": r"Dehnung $\varepsilon$ [\%]" if de else r"Strain $\varepsilon$ [\%]",
              "phase": "Phase"}
    b.add_data_csv(piece, header, rows, T[lang]["data"].format(n=name or r.name, more=more),
                   labels={k: v for k, v in labels.items() if k in header},
                   plot={"x": "t_s", "y": "sigma_MPa" if st else "F_N"})


# ----------------------------------------------------------------------------- Punkte hinter den Abbildungen (IN-9)
# Jede Abbildung bekommt einen Datenteil "<Abbildung>-daten" mit den Punkten, die sie zeichnet (in der gemessenen
# Einheit, wie die Abbildung ohne Wahl der Einheit): so erreichen sie den CSV-Export und das Modul Diagramme. Der Verlauf
# einer Messung ist der Datenteil "messdaten" selbst; die Probenskizze ist eine Zeichnung ohne Daten.
def _yq(r: Result, lang: str) -> tuple[str, str, str, str]:
    """(Spalte, Symbol als LaTeX, Einheit, Grösse in Worten) der Auswertegrösse: σ in MPa oder F in N."""
    if r.mode == "Spannung":
        return "sigma_MPa", r"\sigma", "MPa", T[lang]["q_st"]
    return "F_N", "F", "N", T[lang]["q_f"]


def _t_label(lang: str) -> str:
    return r"Zeit $t$ [s]" if lang == "de" else r"Time $t$ [s]"


def _y_label(r: Result, lang: str, de_word: str = "", en_word: str = "") -> str:
    """Achsenbeschriftung der Auswertegrösse; ohne Wort "Spannung"/"Kraft"."""
    _c, sym, u, q = _yq(r, lang)
    word = (de_word if lang == "de" else en_word) or q[:1].upper() + q[1:]
    return f"{word} ${sym}$ [{u}]"


def _strain_label(lang: str, apparent: bool) -> str:
    return ((r"Dehnung $\varepsilon$ [\%]" if lang == "de" else r"Strain $\varepsilon$ [\%]")
            + ((" (scheinbar)" if lang == "de" else " (apparent)") if apparent else ""))


def _f(v):
    """Zahl für eine Zelle; None oder NaN wird eine leere Zelle."""
    if v is None:
        return None
    v = float(v)
    return v if np.isfinite(v) else None


def _fit_data(b: Bundle, r: Result, lang: str) -> None:
    """linear (chart2_fit, full): alle Messpunkte, die verlängerte Ausgleichsgerade ab t0 und das Fitfenster."""
    de = lang == "de"
    yc, _s, _u, q = _yq(r, lang)
    k, q0, lo, hi, t0 = float(r.fit.k), float(r.fit.q), r.fit.lo, r.fit.hi, float(r.t0)
    win = "Fitfenster" if de else "fit window"
    rows = [[round(float(t), 4), _f(y), (k * float(t) + q0) if t >= t0 else None, win if lo <= i <= hi else ""]
            for i, (t, y) in enumerate(zip(r.t, r.y))]
    fc = "fit_" + yc
    b.add_data_csv("linear-daten", ["t_s", yc, fc, "fitfenster"], rows, T[lang]["data_fit"].format(n=r.name, q=q),
                   labels={"t_s": _t_label(lang), yc: _y_label(r, lang),
                           fc: _y_label(r, lang, "Ausgleichsgerade", "Regression line")},
                   plot={"x": "t_s", "y": yc, "style": "marks"})


def _dev_data(b: Bundle, r: Result, lang: str) -> None:
    """abweichung (chart2_dev): Abweichung der Messpunkte von der Geraden im gezeigten Bereich, dazu die Schwelle."""
    yc, sym, u = _yq(r, lang)[:3]
    end = C._lin_end(r)
    start = max(0, r.fit.lo - int(1.5 * r.prep.rate_hz))
    thr_on = (r.kv.get("ep") or {}).get("on", True)          # ohne Einteilung elastisch/plastisch keine Schwelle
    thr = float(r.config.yield_threshold * r.y[r.imax])
    k, q0 = float(r.fit.k), float(r.fit.q)
    rows = [[round(float(r.t[i]), 4), _f(k * float(r.t[i]) + q0 - float(r.y[i]))] + ([thr] if thr_on else [])
            for i in range(start, end + 1)]
    dc, tc = "dev_" + yc, "thr_" + yc
    labels = {"t_s": _t_label(lang), dc: _y_label(r, lang, "Abweichung", "Deviation").replace("$" + sym, r"$\Delta " + sym)}
    if thr_on:
        labels[tc] = (f"Schwelle Fliessbeginn [{u}]" if lang == "de" else f"Yield-onset threshold [{u}]")
    b.add_data_csv("abweichung-daten", ["t_s", dc] + ([tc] if thr_on else []), rows,
                   T[lang]["data_dev"].format(n=r.name, thr=T[lang]["data_dev_thr"] if thr_on else ""),
                   labels=labels, plot={"x": "t_s", "y": dc})


def _field_data(b: Bundle, r: Result, lang: str) -> None:
    """feld (chart3): Messkurve, obere und untere Grenze, jede nummerierte Werkstoffkurve und die Referenz, untereinander
    mit dem Namen der Kurve in der letzten Spalte."""
    de = lang == "de"
    members = C.field_members(r)
    if not members:
        return
    group = sorted(r.alloys or [], key=lambda a: (a.rm, a.name))
    rows = []

    def add(xs, ys, name):
        rows.extend([float(x), float(y), name] for x, y in zip(xs, ys) if np.isfinite(x) and np.isfinite(y))
    add(*C.measured_strain_curve(r), r.name)
    eps, up, lo, curves = alloys_mod.envelope(group or members, eps_max=max(C._a_end(a) for a in members) / 100.0)
    add(eps * 100, up, "obere Grenze" if de else "upper bound")
    add(eps * 100, lo, "untere Grenze" if de else "lower bound")
    for nr, (a, c) in enumerate(zip(group, curves) if group else [], 1):
        add(eps * 100, c, f"{nr} {a.name}")
    for j, a in enumerate(members[len(group):]):
        add(eps * 100, alloys_mod.ideal_curve(a, eps), f"{len(group) + j + 1} {a.name}")
    ref = r.reference
    if ref is not None:
        e2 = np.linspace(0, C._a_end(ref) / 100.0, 800)
        add(e2 * 100, alloys_mod.ideal_curve(ref, e2), ("Referenz " if de else "Reference ") + ref.name)
    L = T[lang]
    b.add_data_csv("feld-daten", ["eps_pct", "sigma_MPa", "kurve"], rows,
                   L["data_field"].format(g=r.group, n=r.name, ref=L["data_field_ref"] if ref is not None else ""),
                   labels={"eps_pct": _strain_label(lang, r.config.displacement_source != "probe"),
                           "sigma_MPa": r"Spannung $\sigma$ [MPa]" if de else r"Stress $\sigma$ [MPa]"},
                   plot={"x": "eps_pct", "y": "sigma_MPa", "style": "marks"})


def _cand_data(b: Bundle, r: Result, lang: str, top: int = 6) -> None:
    """kandidaten (chart4): je Balkenpaar Fliessbeginn bzw. Rp0,2 und Rm; Nummer 0 ist die Messung."""
    de = lang == "de"
    rows_ = list(r.comparison["rows"][:top])
    ref = r.reference
    if ref is not None and all(x["name"] != ref.name for x in rows_):
        rows_.append({"name": ref.name, "Rp": ref.rp, "Rm": ref.rm})
    y = r.kv.get("yield")
    rows = [[0, _f(y["y"]) if y else None, _f(r.kv["Rm"]), r.name, "Messung" if de else "measurement"]]
    for i, x in enumerate(rows_, 1):
        is_ref = ref is not None and x["name"] == ref.name
        rows.append([i, _f(x.get("Rp")) or None, _f(x.get("Rm")), x["name"],
                     ("Referenz" if de else "reference") if is_ref else ("Vergleich" if de else "comparison")])
    b.add_data_csv("kandidaten-daten", ["nr", "Rp_MPa", "Rm_MPa", "werkstoff", "rolle"], rows,
                   T[lang]["data_cand"].format(n=r.name, g=r.group),
                   labels={"nr": "Nr." if de else "No.",
                           "Rp_MPa": (r"Fliessbeginn (Messung) bzw. $R_{p0,2}$ [MPa]" if de else
                                      r"Yield onset (measurement) or $R_{p0.2}$ [MPa]"),
                           "Rm_MPa": r"Zugfestigkeit $R_m$ [MPa]" if de else r"Tensile strength $R_m$ [MPa]"},
                   plot={"x": "nr", "y": "Rm_MPa", "style": "marks"})


def _peaks_data(b: Bundle, r: Result, lang: str) -> None:
    """lastspitzen (curve_figure): Spitzen und Täler mit ihren Kennwerten je Spitze (auch die Punkte des Panels
    "lastspitzen-werte"), dazu die Hüllkurven über der Zeit. Die Kurve selbst ist "messdaten"."""
    de = lang == "de"
    yc, _s, u, q = _yq(r, lang)
    pk = r.kv["peaks"]
    pts = pk["list"]
    fit = pk.get("fit") or {}
    cv = fit.get("curve") or {}
    best = fit.get("best")
    head = ["nr", "t_s", yc, "t_tal_s", "tal_" + yc]
    labels = {"nr": "Nr." if de else "No.", "t_s": _t_label(lang), yc: _y_label(r, lang, "Lastspitze", "Load peak"),
              "t_tal_s": r"Zeit des Tals $t$ [s]" if de else r"Time of the valley $t$ [s]",
              "tal_" + yc: _y_label(r, lang, "Tal", "Valley")}
    mcol = {"drop_y": "abfall_" + yc, "drop_pct": "abfall_pct", "dauer": "dauer_s", "ratio": "verhaeltnis",
            "k_N_s": "anstieg_N_s", "W_J": "arbeit_J"}
    munit = {"drop_y": u, "drop_pct": r"\%", "dauer": "s", "ratio": "", "k_N_s": "N/s", "W_J": "J"}
    mets = C.peak_metrics(r)
    for k in mets:
        head.append(mcol[k])
        labels[mcol[k]] = C.PEAK_METRICS[k][0 if de else 1] + (f" [{munit[k]}]" if munit[k] else "")
    env = [m for m in (best, "exp" if best == "line" else "line") if best and m in cv and cv.get("t")]
    if env:
        head.append("t_huelle_s")
        labels["t_huelle_s"] = r"Zeit der Hüllkurve $t$ [s]" if de else r"Time of the envelope $t$ [s]"
        for i, m in enumerate(env):
            c = ("huelle_" if i == 0 else "huelle2_") + yc
            head.append(c)
            labels[c] = (_y_label(r, lang, "Hüllkurve", "Envelope") if i == 0 else
                         _y_label(r, lang, "Anderes Modell", "Other model"))
    n_env = len(cv["t"]) if env else 0
    rows = []
    for i in range(max(len(pts), n_env)):
        row = [None] * (5 + len(mets))
        if i < len(pts):
            e = pts[i]
            row = [e["nr"], _f(e["t"]), _f(e["y"]), _f(e["valley_t"]), _f(e["valley_y"])] + [_f(e.get(k)) for k in mets]
        if env:
            row += [_f(cv["t"][i]) if i < n_env else None] + [_f(cv[m][i]) if i < n_env else None for m in env]
        rows.append(row)
    b.add_data_csv("lastspitzen-daten", head, rows,
                   T[lang]["data_peaks"].format(n=r.name, q=q, env=T[lang]["data_peaks_env"] if env else ""),
                   labels=labels, plot={"x": "t_s", "y": yc, "style": "marks"})


def _pkfit_data(b: Bundle, r: Result, lang: str) -> None:
    """lastspitzen-ausgleich (peaks_fit_figure): Spitzenlast über x bei der Spitze, ob sie im Ausgleich ist, und die
    Ausgleichskurven (Gerade, Exponentialfunktion) auf ihrem eigenen x-Raster."""
    de = lang == "de"
    yc = _yq(r, lang)[0]
    pk = r.kv["peaks"]
    pts = pk["list"]
    fit = pk.get("fit") or {}
    cv = fit.get("curve") or {}
    kind = pk["x_kind"]
    xc = {"strain": "eps_pct", "travel": "weg_mm", "time": "t_s"}[kind]
    base = {"strain": (r"Dehnung $\varepsilon$ [\%]", r"Strain $\varepsilon$ [\%]"),
            "travel": (r"Traversenweg $v\,(t - t_0)$ [mm]", r"Crosshead travel $v\,(t - t_0)$ [mm]"),
            "time": (r"Zeit $t$ [s]", r"Time $t$ [s]")}[kind][0 if de else 1]
    base += ((" (scheinbar)" if de else " (apparent)") if pk.get("x_apparent") else "")
    models = [m for m in ("line", "exp") if (fit.get(m) or {}).get("ok") and m in cv]
    mc = {"line": "gerade_" + yc, "exp": "exp_" + yc}
    head = ["nr", xc, yc] + (["fit_" + xc] + [mc[m] for m in models] if models else []) + ["im_ausgleich"]
    labels = {"nr": "Nr." if de else "No.", xc: base, yc: _y_label(r, lang, "Spitzenlast", "Peak load")}
    if models:
        labels["fit_" + xc] = ("Ausgleichskurven: " if de else "Fitted curves: ") + base
        for m in models:
            labels[mc[m]] = _y_label(r, lang, *{"line": ("Gerade", "Straight line"),
                                                 "exp": ("Exponentialfunktion", "Exponential")}[m])
    yes, no = ("ja", "nein") if de else ("yes", "no")
    n_cv = len(cv.get("x") or []) if models else 0
    rows = []
    for i in range(max(len(pts), n_cv)):
        e = pts[i] if i < len(pts) else None
        row = [e["nr"], _f(e["x"]), _f(e["y"])] if e else [None, None, None]
        if models:
            row += [_f(cv["x"][i]) if i < n_cv else None] + [_f(cv[m][i]) if i < n_cv else None for m in models]
        rows.append(row + [(no if e.get("excluded") else yes) if e else ""])
    xw = {"strain": ("Dehnung", "strain"), "travel": ("Traversenweg", "crosshead travel"),
          "time": ("Zeit", "time")}[kind][0 if de else 1]
    b.add_data_csv("lastspitzen-ausgleich-daten", head, rows, T[lang]["data_pkfit"].format(n=r.name, x=xw),
                   labels=labels, plot={"x": xc, "y": yc, "style": "marks"})


def _overlay_time_data(b: Bundle, results: list[Result], lang: str) -> None:
    """verlauf einer Serie (overlay_time): jede Messkurve über der Zeit, untereinander mit dem Namen der Messung."""
    r0 = results[0]
    st = r0.mode == "Spannung"
    yc, _s, _u, q = _yq(r0, lang)
    rows = []
    for r in results:
        rows.extend([round(float(r.t[i]), 4), _f(r.y[i])] + ([_f(r.force[i])] if st else []) + [r.name]
                    for i in range(len(r.t)))
    labels = {"t_s": _t_label(lang), yc: _y_label(r0, lang)}
    if st:
        labels["F_N"] = r"Kraft $F$ [N]" if lang == "de" else r"Force $F$ [N]"
    b.add_data_csv("verlauf-daten", ["t_s", yc] + (["F_N"] if st else []) + ["messung"], rows,
                   T[lang]["data_ov_time"].format(n=", ".join(r.name for r in results), q=q),
                   labels=labels, plot={"x": "t_s", "y": yc, "style": "marks"})


def _overlay_strain_data(b: Bundle, results: list[Result], lang: str) -> None:
    """dehnung einer Serie (overlay_strain): die Spannungs-Dehnungs-Kurve jeder Messung mit Dehnung."""
    rows, apparent = [], False
    for r in results:
        if r.strain is None or r.mode != "Spannung":
            continue
        apparent = apparent or r.config.displacement_source != "probe"
        x, y = C.measured_strain_curve(r)
        rows.extend([float(a), float(c), r.name] for a, c in zip(x, y) if np.isfinite(a) and np.isfinite(c))
    b.add_data_csv("dehnung-daten", ["eps_pct", "sigma_MPa", "messung"], rows,
                   T[lang]["data_ov_strain"].format(n=", ".join(r.name for r in results)),
                   labels={"eps_pct": _strain_label(lang, apparent),
                           "sigma_MPa": r"Spannung $\sigma$ [MPa]" if lang == "de" else r"Stress $\sigma$ [MPa]"},
                   plot={"x": "eps_pct", "y": "sigma_MPa", "style": "marks"})


def _kpi_data(b: Bundle, results: list[Result], lang: str) -> None:
    """kennwerte einer Serie (grouped_kpis): je Messung Fliessbeginn, Maximum, Wert vor dem Bruch und Plateau."""
    de = lang == "de"
    r0 = results[0]
    yc, _s, _u, _q = _yq(r0, lang)
    cols = [("fliessbeginn_" + yc, lambda r: r.kv["yield"]["y"] if r.kv.get("yield") else None, ("Fliessbeginn", "Yield onset")),
            ("max_" + yc, lambda r: r.y[r.imax], ("Maximum", "Maximum")),
            ("bruch_" + yc, lambda r: r.kv["break"]["y"] if r.kv.get("break") else None, ("Vor dem Bruch", "Before break")),
            ("plateau_" + yc, lambda r: (r.kv.get("plateau") or {}).get("mittel"), ("Plateau (Mittel)", "Plateau (mean)"))]
    rows = [[i] + [_f(fn(r)) for _c, fn, _w in cols] + [r.name] for i, r in enumerate(results, 1)]
    labels = {"nr": "Nr. der Messung" if de else "Measurement no."}
    labels.update({c: _y_label(r0, lang, *w) for c, _fn, w in cols})
    b.add_data_csv("kennwerte-daten", ["nr"] + [c for c, _fn, _w in cols] + ["messung"], rows,
                   T[lang]["data_kpis"].format(n=", ".join(r.name for r in results)),
                   labels=labels, plot={"x": "nr", "y": "max_" + yc, "style": "marks"})


def _single(b: Bundle, r: Result, lang: str, inc: dict, keep: set[str]):
    L = T[lang]
    st = r.mode == "Spannung"
    kv, u = r.kv, r.unit
    nd = 0 if st else 1
    thr = num(r.config.yield_threshold * 100, 1, lang)
    ref_lbl = "R_m" if st else "F_\\mathrm{max}"
    ref_lbl = f"${ref_lbl}$"
    n = tex_escape(r.name)
    q = ("Spannungs" if lang == "de" else "Stress") if st else ("Kraft" if lang == "de" else "Force")

    # Zitate zuerst: die Texte verweisen darauf
    cites = {}
    if inc.get("citations", True):
        nm = _norm(r)
        if nm:
            key, number, title, year = nm
            b.add_citation(key, "misc", title=f"{number}: {title}", author="{" + number.split()[0] + "}",
                           year=year, note="" if year else ("Ausgabe prüfen" if lang == "de" else "check edition"))
            cites["norm"] = key
        else:                                   # eigene Probenform mit Quelle aus der Bibliothek
            from .analyse import SHAPES
            own = SHAPES.get(r.config.shape, {}) if r.config.specimen_mode == "norm" else {}
            if own.get("own") and own.get("source"):
                import labcite
                cites["norm"] = labcite.to_bib(b, labcite.key_for("shape", own["source"]), own["source"])
        iso_new = _iso_items(r, lang)
        if r.kv.get("A_pct") is not None or iso_new:       # A = At − elastischer Anteil (Extensometerverfahren, ISO 6892-1)
            key, number, title, year = NORMS["ISO 6892-1"]
            b.add_citation(key, "misc", title=f"{number}: {title}", author="{" + number.split()[0] + "}", year=year,
                           **({"note": "Verfahren nicht am Original geprüft" if lang == "de" else "procedures not checked against the original"}
                              if iso_new else {}))
            cites["iso6892"] = key
        if r.kv.get("n_value") and any(x[0] == "nhard" for x in iso_new):
            import labcite
            from . import iso6892
            cites["iso10275"] = labcite.to_bib(b, "iso10275", iso6892.source("iso10275", lang))
        if any(x[0] == "rval" for x in iso_new):
            import labcite
            from . import iso6892
            cites["iso10113"] = labcite.to_bib(b, "iso10113", iso6892.source("iso10113", lang))
        if r.reference is not None:
            cites["mat"] = _mat_cite(b, r.reference, lang)
        if st and r.comparison and r.strain is not None:
            b.add_citation(RO_KEY, "techreport", author="Ramberg, Walter and Osgood, William R.",
                           title="Description of stress-strain curves by three parameters",
                           institution="National Advisory Committee for Aeronautics", type="Technical Note",
                           number="902", year="1943")
            cites["ro"] = RO_KEY
        if st and r.comparison:
            # jede Vergleichskurve im Feld und jeder Kandidat mit eigener Quelle; Gruppe, zusätzlich eingeblendete
            # Werkstoffe und Referenz getrennt, damit ein weggelassener Teil der Grafik seine Quellen mitnimmt
            members = C.field_members(r)
            n_grp = len(r.alloys or [])
            cites["group"] = [_mat_cite(b, a, lang) for a in members[:n_grp]]
            cites["extra"] = [_mat_cite(b, a, lang) for a in members[n_grp:]]
            cites["field"] = cites["group"] + [k for k in cites["extra"] if k not in cites["group"]]
            if "mat" in cites and cites["mat"] not in cites["field"]:
                cites["field"].append(cites["mat"])
            shown = [row["name"] for row in r.comparison["rows"][:6]]
            by_name = {a.name: a for a in r.alloys}
            cites["cand"] = [_mat_cite(b, by_name[n], lang) for n in shown if n in by_name]
            if "mat" in cites:
                cites["cand"].append(cites["mat"])
        d = r.device
        key = "data-" + b.slug
        o = d.get("origin")
        if o:                                     # I-03: Messdaten aus einem Datensatz des Projekts
            p = o.get("producer") or {}
            where = ", ".join(x for x in ("Folio Lab", p.get("env_name"), p.get("item_name")) if x)
            b.add_citation(key, "misc", title=tex_escape(f"{'Datensatz' if lang == 'de' else 'Dataset'} {o.get('title') or r.name}"),
                           howpublished=tex_escape(where), year=d["date"][-4:],
                           note=tex_escape((f"{'CSV-Datei' if lang == 'de' else 'CSV file'} {o.get('file') or ''}".strip()
                                            if o.get("mode") == "csv" else
                                            f"{o.get('share') or ''}, Version {o.get('version') or '?'}")))
        else:
            import labdevice
            b.add_citation(key, "misc", title=tex_escape(f"{'Rohdaten' if lang == 'de' else 'Raw data'} {r.name}.flps"),
                           howpublished=tex_escape(labdevice.label(b.device) if b.device else f"IMADA {d['model']}, SN {d['serial']}"),
                           year=d["date"][-4:], note=tex_escape(f"{d['start']} – {d['end']}"))
        cites["data"] = key

    # Werte (immer, sie kosten nichts und machen den Text lebendig)
    vals = []
    m = kv["max"]
    vals.append(("Fmax", L["rows"]["fmax"], num(m["F"], 1, lang, "N"), f"{m['F']:.1f} N"))
    vals.append(("tmax", "t(Fmax)", num(m["t"], 1, lang, "s"), f"{m['t']:.1f} s"))
    if st:
        vals.append(("Rm", L["rows"]["max_s"], num(kv["Rm"], 0, lang, "MPa"), f"{kv['Rm']:.0f} MPa"))
    y = kv["yield"]
    if y:
        vals.append(("yield", L["rows"]["yield"].format(thr=thr), num(y["y"], nd, lang, u), f"{y['y']:.{nd}f} {u}"))
        vals.append(("yieldF", "Kraft bei Fliessbeginn" if lang == "de" else "Force at yield onset", num(y["F"], 1, lang, "N"), f"{y['F']:.1f} N"))
    if kv["break"]:
        vals.append(("break", L["rows"]["brk"], num(kv["break"]["y"], nd, lang, u), f"{kv['break']['y']:.{nd}f} {u}"))
    if kv["drop"]:
        vals.append(("drop", L["rows"]["drop"], num(kv["drop"]["pct"], 1, lang, "%"), f"{kv['drop']['pct']:.1f} %"))
    vals.append(("hold", "Haltezeit" if lang == "de" else "Hold time", num(kv["hold"]["dauer"], 1, lang, "s"), f"{kv['hold']['dauer']:.1f} s"))
    hthr = kv["hold"]["schwelle"] * 100
    vals.append(("holdthr", "Halteschwelle" if lang == "de" else "Hold threshold", num(hthr, 0, lang) + r"\,\%", f"{hthr:.0f} %"))
    if kv["ratio"] is not None:
        vals.append(("ratio", L["rows"]["ratio"], num(kv["ratio"], 2, lang), f"{kv['ratio']:.2f}"))
    tol =kv["fit"]["tol"]
    vals.append(("tol", "Toleranz Fitfenster" if lang == "de" else "Fit-window tolerance", num(tol, 2, lang, u), f"{tol:.2f} {u}"))
    for key, rk, kk in (("Agt", "agt", "Agt_pct"), ("Ag", "ag", "Ag_pct"), ("At", "at", "At_pct"), ("A", "a", "A_pct")):
        if kv.get(kk) is not None:
            vals.append((key, L["rows"][rk], num(kv[kk], 2, lang, "%"), f"{kv[kk]:.2f} %"))
    if r.e_schein_gpa is not None:
        vals.append(("E", L["rows"]["e"], num(r.e_schein_gpa, 1, lang, "GPa"), f"{r.e_schein_gpa:.1f} GPa"))
    iso_items = _iso_items(r, lang)
    vals += [(k, lbl, tex, plain) for k, lbl, tex, plain, _nd, _u in iso_items]
    if r.a0:
        vals.append(("A0", L["rows"]["a0"], num(r.a0, 4, lang, "mm²"), f"{r.a0:.4f} mm²"))
    if r.l0:
        vals.append(("L0", L["rows"]["l0"], num(r.l0, 1, lang, "mm"), f"{r.l0:.1f} mm"))
    if r.config.speed_mm_min:
        vals.append(("v", L["rows"]["v"], num(r.config.speed_mm_min, 2, lang, "mm/min"), f"{r.config.speed_mm_min:.2f} mm/min"))
    vals.append(("rate", L["rows"]["rate"], num(kv["rate_hz"], 1, lang, "Hz"), f"{kv['rate_hz']:.1f} Hz"))
    vals.append(("thr", "Schwelle Fliessbeginn" if lang == "de" else "Yield-onset threshold", thr + r"\,\%", f"{r.config.yield_threshold * 100:.1f} %"))
    if r.reference is not None:
        vals.append(("refRm", "$R_m$ Referenz" if lang == "de" else "Reference $R_m$", num(r.reference.rm, 0, lang, "MPa"), f"{r.reference.rm:.0f} MPa"))
        if r.ref_cmp and r.ref_cmp.get("d_rm_pct") is not None:
            vals.append(("refdRm", "dRm (Referenz)" if lang == "de" else "dRm (reference)",num(r.ref_cmp["d_rm_pct"], 1, lang, "%"), f"{r.ref_cmp['d_rm_pct']:.1f} %"))
    has_pk = C.has_peaks(r)
    ep_on = (r.kv.get("ep") or {}).get("on", True)
    if has_pk:
        vals += _peak_values(r, lang)
    # die Methodenschritte, die ein einzeln eingefügter Wert braucht (seine Auswertung)
    vneeds = {k: ["linear"] for k in ("yield", "yieldF", "thr", "tol", "ratio")}
    vneeds["E"] = ["linear", "modul"]
    vneeds.update({k: ["haltezeit"] for k in ("hold", "holdthr")})
    vneeds.update({k: ["dehnung"] for k in ("Agt", "Ag", "At", "A")})
    vneeds.update({"Rp02": ["linear", "dehngrenze"], "Rt05": ["linear", "dehngrenze"], "ReH": ["linear", "streckgrenze"],
                   "ReL": ["linear", "streckgrenze"], "Z": ["einschnuerung"], "Alu": ["einschnuerung"],
                   "nhard": ["linear", "verfestigung"], "sigt": ["linear", "verfestigung"], "epst": ["linear", "verfestigung"], "rval": ["rwert"]})
    vneeds.update({k: ["referenz"] for k in ("refRm", "refdRm")})
    vneeds.update({k: ["lastspitzen"] for k in ("npk", "pkthr", "pkdelta")})
    vneeds.update({v[0]: ["lastspitzen", "ausgleich"] for v in vals if v[0].startswith("pk") and v[0] not in vneeds})
    if inc.get("values", True):
        b.add_values(vals, needs=vneeds)
        RV.add_single(b, r, lang)               # Gruppen, Gleichungen und alles, was Grafik und Tabellen sonst zeigen

    if inc.get("figures", True):
        de = lang == "de"
        data = inc.get("data", True)            # Punkte hinter jeder Abbildung (IN-9), wie "messdaten" abschaltbar
        # Verlauf: die Phasen folgen aus dem linearen Abschnitt (Fliessbeginn); Marken als Teile
        marks = {}
        if ep_on and r.yield_idx is not None:
            marks["fliessbeginn"] = f"Fliessbeginn ({thr}\\,\\% von {ref_lbl})" if de else f"yield onset ({thr}\\,\\% of {ref_lbl})"
        marks["maximum"] = "Maximum" if de else "maximum"
        if r.break_idx is not None:
            marks["bruch"] = "Bruch" if de else "break"
        cparts = _curve_parts(r, lang, "verlauf", marks)
        b.add_figure(_layers(lambda ax, show, opt: C.curve_figure(r, ax, lang, show, opt, "verlauf"), lang, keep), "verlauf",
                     L["fig_curve" if ep_on else "fig_curve_np"].format(q="{opt:einheit}", n=n) + _out_words(r), steps=["linear"],
                     parts=cparts,
                     parts_lead="mit" if de else ", with", options=_curve_options(r, lang),
                     presets=_curve_presets(r, lang, cparts), spread=C.has_peaks(r),
                     name=f"{q}-Verlauf" if de else f"{q} curve")
        # (die Punkte des Verlaufs sind der Datenteil "messdaten" unten)
        b.add_figure(_layers(lambda ax, show, opt: C.chart2_fit(r, ax, full=True, options=opt), lang, keep), "linear",
                     L["fig_fit"].format(n=n), steps=["linear"], options=_unit_option(r, lang))
        if data:
            _fit_data(b, r, lang)
        b.add_figure(_fig(lambda ax: C.chart2_dev(r, ax), lang, keep, (6.4, 2.8)), "abweichung",
                     L["fig_dev" if ep_on else "fig_dev_np"].format(thr=thr, ref=ref_lbl), steps=["linear"])
        if data:
            _dev_data(b, r, lang)
        if st and r.strain is not None and r.comparison:
            src = L["src_probe"] if r.config.displacement_source == "probe" else L["src_trav"]
            n_field = len(C.field_members(r))
            fparts = []
            if r.alloys:
                own = any(getattr(a, "curve", None) for a in C.field_members(r)[:len(r.alloys)])
                fparts.append({"id": "feld", "label": (f"Feld der Gruppe {r.group}" if de else f"Field of the group {r.group}"),
                               "cites": cites.get("group", []), "steps": ["vergleich"],
                               "caption": (f"im Feld der Vergleichsgruppe {tex_escape(r.group)}" if de else
                                           f"within the field of the comparison group {tex_escape(r.group)}"),
                               "note": L["fig_field_note"] + L["fig_field_key"]
                                       + ((" Werkstoffe mit eigener Kurve sind nicht idealisiert, sondern aus der angegebenen "
                                           "Quelle übernommen." if de else
                                           " Materials with their own curve are not idealised but taken from the source given.")
                                          if own else "")})
            if r.extras:
                nr0 = n_field - len(r.extras)
                lst = ", ".join(f"{nr0 + i + 1}~{tex_escape(a.name)}" for i, a in enumerate(r.extras))
                fparts.append({"id": "zusatz", "label": "Zusätzlich eingeblendete Werkstoffe" if de else "Additional materials",
                               "cites": cites.get("extra", []), "steps": ["zusatz"],
                               "note": (f"Zusätzlich eingeblendet (farbig, nicht Teil des Felds): {lst}." if de else
                                        f"Additionally shown (coloured, not part of the field): {lst}.")})
            if r.reference is not None:
                fparts.append({"id": "referenz", "label": (f"Referenz {r.reference.name}" if de else f"Reference {r.reference.name}"),
                               "cites": [cites["mat"]] if "mat" in cites else [], "steps": ["referenz"],
                               "caption": (f"mit dem Referenzwerkstoff {tex_escape(r.reference.name)}" if de else
                                           f"with the reference material {tex_escape(r.reference.name)}")})
            b.add_figure(_fig(lambda ax: C.chart3(r, ax, title=False, key="below"), lang, keep,
                              (6.4, 4.0 + C.key_height_in(n_field))), "feld",
                         L["fig_field"].format(src=src), steps=[], parts=fparts, parts_lead="")
            if data:
                _field_data(b, r, lang)
        if st and r.comparison:
            b.add_figure(_fig(lambda ax: C.chart4(r, ax, title=False), lang, keep), "kandidaten",
                         L["fig_cand"].format(g=tex_escape(r.group)), cites=cites.get("cand"),
                         steps=["vergleich", "rangfolge"] + (["referenz"] if r.reference is not None else []))
            if data:
                _cand_data(b, r, lang)
        if C.sketch_known(r):                       # free geometry without width or diameter: no placeholder figure
            b.add_figure(_fig(lambda ax: C.specimen_sketch(r, ax), lang, keep, (5.0, 2.0)), "probe",
                         L["fig_sketch"].format(s=tex_escape(specimen_label(r, lang))), width="0.6", steps=[])
        if has_pk:
            _peak_figures(b, r, lang, keep, data)

    if inc.get("tables", True):
        R = L["rows"]
        rows = []
        if r.a0:
            rows.append([R["a0"], num(r.a0, 4, lang, "mm²")])
        if r.l0:
            rows.append([R["l0"], num(r.l0, 1, lang, "mm")])
        if r.config.speed_mm_min:
            rows.append([R["v"], num(r.config.speed_mm_min, 2, lang, "mm/min")])
        if y:
            rows.append([R["yield"].format(thr=thr), num(y["y"], nd, lang, u)])
        rows.append([R["max_s"] if st else R["max_f"], num(m["y"], nd, lang, u)])
        if st:
            rows.append([R["fmax"], num(m["F"], 1, lang, "N")])
        if kv["break"]:
            rows.append([R["brk"], num(kv["break"]["y"], nd, lang, u)])
        if kv["drop"]:
            rows.append([R["drop"], num(kv["drop"]["pct"], 1, lang, "%")])
        rows.append([R["hold"].format(h=num(kv["hold"]["schwelle"] * 100, 0, lang)), num(kv["hold"]["dauer"], 1, lang, "s")])
        rows.append([R["ratio"], num(kv["ratio"], 2, lang)])
        if r.e_schein_gpa is not None:
            rows.append([R["e"], num(r.e_schein_gpa, 1, lang, "GPa")])
        app = R["app"] if r.config.displacement_source != "probe" else ""
        for rk, kk in (("agt", "Agt_pct"), ("ag", "Ag_pct"), ("at", "At_pct"), ("a", "A_pct")):
            if kv.get(kk) is not None:
                rows.append([R[rk] + app, num(kv[kk], 2, lang, "%")])
        for k_, lbl_, tex_, _plain, nd_, u_ in iso_items:
            rows.append([lbl_, tex_])
        rows.append([R["k"], num(kv["fit"]["k_N_s"], 3, lang, "N/s")])
        rows.append([R["r2"], num(kv["fit"]["r2"], 5, lang)])
        b.add_table("kennwerte", booktabs([L["col_q"], L["col_v"]], rows), L["tab_kv"].format(n=n),
                    steps=["linear", "haltezeit", "dehnung", "modul"]
                    + [sid for _k, sid in (("Rp02", "dehngrenze"), ("ReH", "streckgrenze"), ("Z", "einschnuerung"), ("nhard", "verfestigung"), ("rval", "rwert"))
                       if any(x[0] == _k for x in iso_items)])
        if r.reference is not None and st:
            ref = r.reference
            rr = [[R["max_s"], num(kv["Rm"], 0, lang), num(ref.rm, 0, lang), num(100 * (kv["Rm"] - ref.rm) / ref.rm, 1, lang, "%")]]
            if y and ref.rp:
                rr.append([R["yield_ref"].format(thr=thr),
                           num(y["y"], 0, lang), num(ref.rp, 0, lang), num(100 * (y["y"] - ref.rp) / ref.rp, 1, lang, "%")])
            if r.e_schein_gpa is not None:
                rr.append([R["e"] + " [GPa]", num(r.e_schein_gpa, 1, lang), num(ref.e_gpa, 1, lang),
                           num(100 * (r.e_schein_gpa - ref.e_gpa) / ref.e_gpa, 0, lang, "%")])
            b.add_table("referenz", booktabs([L["col_q"] + " [MPa]", L["col_meas"], L["col_ref"], L["col_dev"]], rr, "lrrr"),
                        L["tab_ref"].format(n=n, r=tex_escape(ref.name)), cites=cites.get("mat"),
                        steps=["referenz", "linear", "modul"])
        if st and r.comparison and "field" in cites:
            _source_tables(b, r, lang, cites)
        if has_pk:
            _peak_tables(b, r, lang)

    if inc.get("data", True):
        _curve_data(b, r, lang)

    eq_text = ""
    if r.equations and inc.get("values", True):
        from labcalc import formulas as Fm
        at = b.added_mark()
        eq_text = Fm.to_report(b, r.equations, lang, cite_prefix="eq").get("latex", "")
        _eq_needs(b, at, ["gleichungen"])
        RV.describe_equations(b, r.equations, at[1], lang, r.variables)

    uo = None
    if r.unc and inc.get("values", True):              # Messunsicherheit: Werte ±, Budgettabellen, Methodentext
        from . import uncertainty as UNC
        n_items, n_vals = len(b.items), len(b.values)
        uo = UNC.to_report(b, r, lang)
        if uo:                                          # Werte ± und Budgettabellen brauchen den Unsicherheitsschritt
            RV.group_since(b, n_vals, "Messunsicherheit", "Measurement uncertainty", lang)
            RV.describe_uncertainty(b, uo.get("results", {}).values(), lang)
            for v in b.values[n_vals:]:
                v["needs"] = ["unsicherheit"]
            for it in b.items[n_items:]:
                if it.get("kind") == "table":
                    it["needs"] = {"steps": ["unsicherheit"]}

    if inc.get("text", True):
        _texts(b, r, lang, cites, eq_text, uo)


def _eq_needs(b: Bundle, at: tuple, steps: list[str]):
    """Eigene Gleichungen: Tabelle, Budgets und Werte seit ``at`` brauchen den Gleichungsblock des Methodentexts."""
    for it in b.items[at[0]:]:
        if it.get("kind") == "table":
            it["needs"] = {"steps": list(steps)}
    b.needs_since(at, steps)


def _source_tables(b: Bundle, r: Result, lang: str, cites: dict, per_table: int = 40):
    """Quellentabelle zum Spannungs-Dehnungs-Feld: jede nummerierte Kurve mit Kennwerten und Literaturangabe.
    Lange Gruppen (z. B. "alle Werkstoffe") werden auf mehrere Tabellen verteilt, damit jede auf eine Seite passt."""
    L = T[lang]
    members = C.field_members(r)
    entries = [(str(i), a) for i, a in enumerate(members, 1)]
    if r.reference is not None and all(a.name != r.reference.name for a in members):
        entries.append(("R", r.reference))
    rows = []
    for nr, a in entries:
        key = _mat_cite(b, a, lang)
        mark = "*" if getattr(a, "check_note", "") else ""
        rows.append((key, [nr, tex_escape(a.name) + mark, num(a.rp, 0, lang) if a.rp else "--", num(a.rm, 0, lang),
                           num(a.a_pct, 0, lang), num(a.e_gpa, 1, lang), cite([key], sep="")]))
    star = any(getattr(a, "check_note", "") for _, a in entries)
    star_txt = (" Mit * markierte Einträge sind nicht geprüft (Grund in der Literaturangabe)." if lang == "de" else
                " Entries marked * are not checked (reason in the reference).") if star else ""
    wood = any(a.category == "Holz" for _, a in entries)
    wood_txt = (" Holz: $E$ ist der Biege-Elastizitätsmodul, nicht der Zug-Elastizitätsmodul." if lang == "de" else
                " Wood: $E$ is the modulus of elasticity in bending, not in tension.") if wood else ""
    for k in range(0, len(rows), per_table):
        chunk = rows[k:k + per_table]
        b.add_table("werkstoffe" + (f"-{k // per_table + 1}" if k else ""),
                    booktabs(L["h_src"], [row for _, row in chunk], "rlrrrrl", small=True, escape_header=False),
                    L["tab_src"].format(g=tex_escape(r.group), cont=L["cont"] if k else "") + star_txt + wood_txt,
                    cites=[key for key, _ in chunk],
                    steps=["vergleich"] + (["zusatz"] if r.extras else []) + (["referenz"] if r.reference is not None else []))


def _iso_items(r: Result, lang: str) -> list[tuple]:
    """Kennwerte nach ISO 6892-1, die in den Bericht kommen: (Schlüssel, Label, LaTeX, Klartext, Stellen, Einheit).
    Dehnungsbasierte Werte (Rp, Rt, ReH/ReL, n) nur, wenn die Dehnung an der Probe gemessen wurde (Weg: Probe);
    aus der Traverse sind sie scheinbar und stehen nur auf der Seite. Z und A(Lu) brauchen nur die Angaben nach dem Bruch."""
    kv, de = r.kv, lang == "de"
    out = []
    dec = lambda v, nd: f"{v:.{nd}f}"  # noqa: E731
    if r.mode == "Spannung" and r.config.displacement_source == "probe":
        rp = kv.get("Rp02")
        if rp:
            pc = num(rp["pct"], 1, lang)
            out.append(("Rp02", ("Dehngrenze" if de else "Proof strength") + f" $R_{{p{pc}}}$", num(rp["y"], 0, lang, "MPa"),
                        dec(rp["y"], 0) + " MPa", 0, "MPa"))
        rt = kv.get("Rt05")
        if rt:
            out.append(("Rt05", ("Gesamtdehnungsgrenze" if de else "Total-strain strength") + f" $R_{{t{num(rt['strain'] * 100, 1, lang)}}}$",
                        num(rt["y"], 0, lang, "MPa"), dec(rt["y"], 0) + " MPa", 0, "MPa"))
        yp = kv.get("ReH_ReL")
        if yp:
            out.append(("ReH", "Obere Streckgrenze $R_{eH}$" if de else "Upper yield strength $R_{eH}$", num(yp["ReH"], 0, lang, "MPa"),
                        dec(yp["ReH"], 0) + " MPa", 0, "MPa"))
            out.append(("ReL", "Untere Streckgrenze $R_{eL}$" if de else "Lower yield strength $R_{eL}$", num(yp["ReL"], 0, lang, "MPa"),
                        dec(yp["ReL"], 0) + " MPa", 0, "MPa"))
        nv = kv.get("n_value")
        if nv:
            out.append(("nhard", "Verfestigungsexponent $n$" if de else "Strain hardening exponent $n$", num(nv["n"], 3, lang),
                        dec(nv["n"], 3), 3, ""))
        tm = kv.get("true_max")
        if tm:
            out.append(("sigt", "Wahre Spannung bei Höchstkraft" if de else "True stress at maximum force",
                        num(tm["stress"], 0, lang, "MPa"), dec(tm["stress"], 0) + " MPa", 0, "MPa"))
            out.append(("epst", "Wahre Dehnung bei Höchstkraft" if de else "True strain at maximum force",
                        num(tm["strain"] * 100, 2, lang, "%"), dec(tm["strain"] * 100, 2) + " %", 2, "%"))
    if kv.get("Z_pct") is not None:
        out.append(("Z", "Brucheinschnürung $Z$" if de else "Reduction of area $Z$", num(kv["Z_pct"], 1, lang, "%"),
                    dec(kv["Z_pct"], 1) + " %", 1, "%"))
    if kv.get("A_lu_pct") is not None:
        out.append(("Alu", "Bruchdehnung $A$ aus $L_u$" if de else "Elongation after fracture $A$ from $L_u$",
                    num(kv["A_lu_pct"], 1, lang, "%"), dec(kv["A_lu_pct"], 1) + " %", 1, "%"))
    if kv.get("r_value"):                      # nur mit eingegebenen Massen nach dem Versuch
        out.append(("rval", "$r$-Wert (plastisches Dehnungsverhältnis)" if de else "$r$ value (plastic strain ratio)",
                    num(kv["r_value"]["r"], 2, lang), dec(kv["r_value"]["r"], 2), 2, ""))
    return out


def _protocol_text(r: Result, lang: str, V) -> str:
    """Was von Hand oder abweichend vom Standard gesetzt wurde (Protokoll, Bruchkriterium, Modul, Nachgiebigkeit)."""
    c, de = r.config, lang == "de"
    from .analyse import ops_state
    ops = ops_state(c)
    parts = []
    if ops["trim_start"] is not None or ops["trim_end"] is not None:
        a = ops["trim_start"] or 0
        e = ops["trim_end"]
        parts.append((f"Der Verlauf wurde auf die Messpunkte {a} bis {e if e is not None else 'Ende'} zugeschnitten" if de else
                      f"The record was trimmed to data points {a} to {e if e is not None else 'end'}"))
    if ops["fit"] is not None:
        parts.append((f"das Fitfenster für Steigung und Modul wurde von Hand auf die Messpunkte {ops['fit'][0]} bis {ops['fit'][1]} gesetzt" if de else
                      f"the fit window for slope and modulus was set by hand to data points {ops['fit'][0]} to {ops['fit'][1]}"))
    if ops["break"] is not None:
        parts.append((f"der Bruchpunkt wurde von Hand auf den Messpunkt {ops['break']} gesetzt" if de else
                      f"the fracture point was set by hand to data point {ops['break']}"))
    elif c.break_fall_pct:
        parts.append((f"als Bruch gilt der erste Punkt nach dem Maximum unter {num(c.break_fall_pct, 0, lang)}\\,\\% der Höchstkraft" if de else
                      f"fracture is the first point after the maximum below {num(c.break_fall_pct, 0, lang)}\\,\\% of the maximum force"))
    if c.modulus_method == "stress":
        parts.append((f"der Modul wurde aus dem Spannungsbereich {num(c.modulus_lo or 10, 0, lang)} bis {num(c.modulus_hi or 40, 0, lang)}\\,\\% von $R_m$ bestimmt" if de else
                      f"the modulus was determined from the stress range {num(c.modulus_lo or 10, 0, lang)} to {num(c.modulus_hi or 40, 0, lang)}\\,\\% of $R_m$"))
    elif c.modulus_method == "strain":
        parts.append((f"der Modul wurde als Sehne im Dehnungsbereich {num(c.modulus_lo if c.modulus_lo is not None else 0.05, 2, lang)} bis {num(c.modulus_hi if c.modulus_hi is not None else 0.25, 2, lang)}\\,\\% bestimmt" if de else
                      f"the modulus was determined as a chord in the strain range {num(c.modulus_lo if c.modulus_lo is not None else 0.05, 2, lang)} to {num(c.modulus_hi if c.modulus_hi is not None else 0.25, 2, lang)}\\,\\%"))
    if c.compliance_mm_kn:
        parts.append((f"von der Dehnung wurde die Nachgiebigkeit des Aufbaus von {num(c.compliance_mm_kn, 4, lang)}\\,mm/kN abgezogen (Verlängerung minus Kraft mal Nachgiebigkeit)" if de else
                      f"the compliance of the set-up of {num(c.compliance_mm_kn, 4, lang)}\\,mm/kN was subtracted from the strain (extension minus force times compliance)"))
    if not parts:
        return ""
    if de:
        s = "Abweichend vom Standardverfahren: " + "; ".join(parts) + "."
    else:
        s = "Deviating from the default procedure: " + "; ".join(parts) + "."
    return s


def _iso_steps(r: Result, lang: str, V, cites: dict) -> tuple[list, list]:
    """Neue Methodenschritte und Ergebnissätze (hinten angehängt, damit die laufenden Nummern gespeicherter Auswahlen gültig bleiben)."""
    kv, c, de = r.kv, r.config, lang == "de"
    items = {x[0] for x in _iso_items(r, lang)}
    ic = (("~" + _cite_cmd([cites["iso6892"]])) if "iso6892" in cites else "")
    m, res = [], []
    if items & {"Rp02", "Rt05"}:
        pc = num((kv.get("Rp02") or {}).get("pct", c.rp_offset_pct), 1, lang)
        tc = num(c.rt_strain_pct, 1, lang)
        if de:
            m.append(("dehngrenze", f"Die Dehngrenze ist die Spannung am ersten Schnittpunkt der Kurve mit der Parallelen zur Ausgleichsgeraden "
                      f"im Abstand von {pc}\\,\\% Dehnung, $R_t$ die Spannung bei {tc}\\,\\% Gesamtdehnung{ic}. Die Dehnung stammt aus der an der "
                      "Probe gemessenen Verlängerung und ist ab dem Fusspunkt der Ausgleichsgeraden gezählt; die Verfahrensbeschreibung ist nicht am Original der Norm geprüft."))
        else:
            m.append(("dehngrenze", f"The proof strength is the stress at the first intersection of the curve with the line parallel to the regression "
                      f"line at an offset of {pc}\\,\\% strain, $R_t$ the stress at {tc}\\,\\% total strain{ic}. The strain is the extension measured on the "
                      "specimen, counted from the foot point of the regression line; the description of the procedure was not checked against the original of the standard."))
        if "Rp02" in items:
            res.append((f"Die Dehngrenze betrug {V('Rp02')}" if de else f"The proof strength was {V('Rp02')}")
                       + ((f" und $R_t$ {V('Rt05')}." if de else f" and $R_t$ was {V('Rt05')}.") if "Rt05" in items else "."))
    if "ReH" in items:
        if de:
            m.append(("streckgrenze", "Als obere Streckgrenze $R_{eH}$ gilt die höchste Spannung vor dem ersten Kraftabfall nach dem elastischen Teil, "
                      "als untere Streckgrenze $R_{eL}$ die niedrigste Spannung danach, bis die Spannung wieder die obere Streckgrenze erreicht; "
                      "ein anfängliches Einschwingen wird nicht abgetrennt."))
            res.append(f"Die Probe zeigte eine ausgeprägte Streckgrenze mit $R_{{eH}} = $ {V('ReH')} und $R_{{eL}} = $ {V('ReL')}.")
        else:
            m.append(("streckgrenze", "The upper yield strength $R_{eH}$ is the highest stress before the first drop in force after the elastic part, "
                      "the lower yield strength $R_{eL}$ the lowest stress after it until the stress reaches the upper yield strength again; "
                      "an initial transient is not separated."))
            res.append(f"The specimen showed a distinct yield point with $R_{{eH}} = $ {V('ReH')} and $R_{{eL}} = $ {V('ReL')}.")
    if items & {"Z", "Alu"}:
        if de:
            m.append(("einschnuerung", "Nach dem Bruch wurden "
                      + ("der Querschnitt $S_u$ an der Bruchstelle (Brucheinschnürung $Z = (S_0 - S_u)/S_0$)" if "Z" in items else "")
                      + (" und " if items >= {"Z", "Alu"} else "")
                      + ("die Messlänge $L_u$ der zusammengesetzten Probe (Bruchdehnung $A = (L_u - L_0)/L_0$)" if "Alu" in items else "")
                      + f" von Hand gemessen und eingegeben{ic}."))
            if "Z" in items:
                res.append(f"Die Brucheinschnürung betrug $Z = $ {V('Z')}.")
            if "Alu" in items:
                res.append(f"Die an der gebrochenen Probe gemessene Bruchdehnung betrug {V('Alu')}.")
        else:
            m.append(("einschnuerung", "After fracture "
                      + ("the cross-section $S_u$ at the fracture (reduction of area $Z = (S_0 - S_u)/S_0$)" if "Z" in items else "")
                      + (" and " if items >= {"Z", "Alu"} else "")
                      + ("the gauge length $L_u$ of the reassembled specimen (elongation after fracture $A = (L_u - L_0)/L_0$)" if "Alu" in items else "")
                      + f" were measured by hand and entered{ic}."))
            if "Z" in items:
                res.append(f"The reduction of area was $Z = $ {V('Z')}.")
            if "Alu" in items:
                res.append(f"The elongation after fracture measured on the broken specimen was {V('Alu')}.")
    if "nhard" in items:
        nv = kv["n_value"]
        key = cites.get("iso10275")
        nc = ("~" + _cite_cmd([key])) if key else ""
        rng = f"{num(nv['lo_pct'], 1, lang)} bis {num(nv['hi_pct'], 1, lang)}" if de else f"{num(nv['lo_pct'], 1, lang)} to {num(nv['hi_pct'], 1, lang)}"
        if de:
            m.append(("verfestigung", "Wahre Spannung $\\sigma(1+\\varepsilon)$ und wahre Dehnung $\\ln(1+\\varepsilon)$ gelten nur bis zur Höchstkraft (gleichmässige Dehnung). "
                      f"Der Verfestigungsexponent $n$ ist die Steigung von $\\ln\\sigma_w$ über $\\ln\\varepsilon_{{w,pl}}$ im Bereich der wahren plastischen Dehnung von {rng}\\,\\%{nc}; "
                      "der Bereich ist eine Festlegung der Auswertung, das Verfahren ist nicht am Original der Norm geprüft."))
            res.append(f"Der Verfestigungsexponent betrug $n = $ {V('nhard')}.")
        else:
            m.append(("verfestigung", "True stress $\\sigma(1+\\varepsilon)$ and true strain $\\ln(1+\\varepsilon)$ are valid only up to the maximum force (uniform elongation). "
                      f"The strain hardening exponent $n$ is the slope of $\\ln\\sigma_t$ against $\\ln\\varepsilon_{{t,pl}}$ over the true plastic strain range {rng}\\,\\%{nc}; "
                      "the range is a choice of the evaluation, the procedure was not checked against the original of the standard."))
            res.append(f"The strain hardening exponent was $n = $ {V('nhard')}.")
    if "rval" in items:
        rv = kv["r_value"]
        key = cites.get("iso10113")
        rc = ("~" + _cite_cmd([key])) if key else ""
        if rv["method"] == "thickness":
            how_de = "der Dicke vor und nach dem Versuch ($\\varepsilon_t = \\ln(t_1/t_0)$)"
            how_en = "the thickness before and after the test ($\\varepsilon_t = \\ln(t_1/t_0)$)"
        else:
            how_de = "der Messlänge vor und nach dem Versuch (Dickendehnung aus der Volumenkonstanz, $\\varepsilon_t = -(\\varepsilon_l + \\varepsilon_b)$)"
            how_en = "the gauge length before and after the test (thickness strain from constancy of volume, $\\varepsilon_t = -(\\varepsilon_l + \\varepsilon_b)$)"
        el = rv.get("elong_pct")
        at_de = f" (Dehnung bei der Messung {num(el, 1, lang)}\\,\\%)" if el is not None else ""
        at_en = f" (strain at the measurement {num(el, 1, lang)}\\,\\%)" if el is not None else ""
        if de:
            m.append(("rwert", "Der $r$-Wert ist das Verhältnis der wahren Breitendehnung $\\varepsilon_b = \\ln(b_1/b_0)$ zur wahren Dickendehnung $\\varepsilon_t$"
                      f"{rc}; die Dickendehnung folgt aus {how_de}. Breite und Länge wurden nach dem Versuch von Hand gemessen und eingegeben"
                      f"{at_de}; die Definition ist nicht am Original der Norm geprüft."))
            res.append(f"Der $r$-Wert betrug $r = $ {V('rval')}.")
        else:
            m.append(("rwert", "The $r$ value is the ratio of the true width strain $\\varepsilon_b = \\ln(b_1/b_0)$ to the true thickness strain $\\varepsilon_t$"
                      f"{rc}; the thickness strain follows from {how_en}. Width and length were measured by hand after the test and entered"
                      f"{at_en}; the definition was not checked against the original of the standard."))
            res.append(f"The $r$ value was $r = $ {V('rval')}.")
    pt = _protocol_text(r, lang, V)
    if pt:
        m.append(("protokoll", pt))
    return m, res


def _texts(b: Bundle, r: Result, lang: str, cites: dict, eq_text: str = "", uo: dict | None = None):
    st = r.mode == "Spannung"
    s, c = b.slug, r.config
    V = lambda k: rf"\labval{{{s}}}{{{k}}}"  # noqa: E731
    d = r.device
    norm_c = (" " + _cite_cmd([cites["norm"]])) if "norm" in cites else ""
    data_c = (" " + _cite_cmd([cites["data"]])) if "data" in cites else ""
    spec = tex_escape(specimen_label(r, lang))
    o = d.get("origin")                           # I-03: aus einem Datensatz – kein Gerät, Zeitachse ggf. aus dem Weg
    rl = (o or {}).get("roles") or {}
    unit_of = lambda x: tex_escape(x.get("unit") or "1")  # noqa: E731
    grp = cites.get("group") or cites.get("field") or []
    # Methodenschritte als (id, Text): Grafiken, Tabellen und Werte nennen die ids, die sie brauchen (add_figure steps)
    if lang == "de":
        if o:
            cols = " und ".join(f"{tex_escape(x['name'])} [{unit_of(x)}]" for x in (rl.get("load"), rl.get("ext")) if x)
            m = [("messung", f"Ausgewertet wurde der Datensatz ,,{tex_escape(o.get('title') or r.name)}`` (Version {o.get('version') or '?'})"
                 f"{data_c} einer Probe {spec}{norm_c} mit den Spalten {cols}.")]
            if o.get("time_from") == "elongation":
                m.append(("zeitachse", f"Die Zeitachse der Auswertung wurde aus dem zurückgelegten Weg und der Prüfgeschwindigkeit {V('v')} "
                         "berechnet; Dehnung und Modul folgen damit dem gemessenen Weg."))
            elif c.speed_mm_min:
                m.append(("geschwindigkeit", f"Die Prüfgeschwindigkeit betrug {V('v')}."))
        else:
            if b.device:                               # eigenes Gerät aus der Bibliothek statt der Angabe aus der Datei
                b.device_named = True
                m = [("messung", f"Die Zugprüfung erfolgte an einer Probe {spec}{norm_c} auf dem Gerät {b.device_phrase()}{data_c}.")]
            else:
                m = [("messung", f"Die Zugprüfung erfolgte an einer Probe {spec}{norm_c} auf einem Kraftmessgerät IMADA {tex_escape(d['model'])}"
                     f" (SN {tex_escape(d['serial'])}){data_c}.")]
            if c.speed_mm_min:
                m.append(("geschwindigkeit", f"Die Prüfgeschwindigkeit betrug {V('v')}, die Kraft wurde mit {V('rate')} aufgezeichnet."))
            else:
                m.append(("geschwindigkeit", f"Die Kraft wurde mit {V('rate')} aufgezeichnet; die Prüfgeschwindigkeit ist nicht dokumentiert."))
        if st:
            m.append(("spannung", f"Die Spannung bezieht sich auf den Ausgangsquerschnitt $A_0 = $ {V('A0')}."))
        m.append(("linear", "Der lineare Abschnitt wurde ausgehend von der Stelle der grössten Steigung schrittweise um je einen "
                 "Messpunkt nach links und nach rechts erweitert, solange alle Messpunkte des Fensters um weniger als "
                 f"{V('tol')} von ihrer Ausgleichsgeraden abweichen; die Suche endet, sobald keine Seite mehr wachsen kann "
                 "(gierige Suche, nicht notwendig das längste solche Fenster). " + _ep_text(r, "de", V)))
        m.append(("haltezeit", f"Als Haltezeit gilt die Dauer des zusammenhängenden Abschnitts um das Maximum, in dem die Last mindestens "
                 f"{V('holdthr')} des Maximums beträgt."))
        if r.kv.get("A_pct") is not None:
            iso_c = (" " + _cite_cmd([cites["iso6892"]])) if "iso6892" in cites else ""
            m.append(("dehnung", "Die Dehnung wurde ab dem Fusspunkt der Ausgleichsgeraden gezählt. Die Bruchdehnung $A$ und die "
                     "plastische Dehnung bei Höchstkraft $A_g$ wurden wie beim Extensometerverfahren" + iso_c + " aus den "
                     "Gesamtdehnungen $A_t$ und $A_{gt}$ unter Last bestimmt, abzüglich des elastischen Anteils (Spannung "
                     "geteilt durch die Steigung des linearen Abschnitts derselben Kurve)."))
        if c.displacement_source != "probe" and r.e_schein_gpa is not None:
            m.append(("modul", "Ob der Weg an der Probe gemessen wurde, ist nicht dokumentiert; der berechnete Modul ist deshalb ein "
                     "scheinbarer Wert." if o else
                     "Die Dehnung stammt aus dem Traversenweg und enthält die Nachgiebigkeit des Aufbaus; der daraus "
                     "berechnete Modul ist ein scheinbarer Wert."))
        if cites.get("field"):
            ro_c = ("~" + _cite_cmd([cites["ro"]])) if "ro" in cites else ""
            one = len(r.alloys) == 1                  # one candidate only: singular
            m.append(("vergleich", ("Verglichen wurde mit dem einen Werkstoff" if one else f"Verglichen wurde mit den {len(r.alloys)} Werkstoffen")
                     + f" der Gruppe {tex_escape(r.group)}; "
                     + ("seine Spannungs-Dehnungs-Kurve ist" if one else "ihre Spannungs-Dehnungs-Kurven sind")
                     + " aus den Kennwerten $R_{p0,2}$, $R_m$, $A$ und $E$ "
                     "idealisiert (elastisch mit $E$, dann die Beziehung nach Ramberg und Osgood" + ro_c + " durch "
                     "$R_{p0,2}$ und $R_m$ bei $0{,}55\\,A$, danach ein linearer Abfall um 7\\,\\% bis $A$; ohne "
                     "$R_{p0,2}$ elastisch bis $R_m$). " + ("Sie dient" if one else "Sie dienen") + " nur der Orientierung und "
                     + ("ist keine Messkurve " if one else "sind keine Messkurven ")
                     + f"(Kennwerte nach{cite(grp)})."))
            m.append(("rangfolge", "Rangfolge der Kandidaten: zuerst nach Status, bei gleichem Status nach der Abweichung in $R_m$ "
                     "bezogen auf den Wert des Werkstoffs; " + ("das Verhältnis $R_m/R_{p0,2}$ der Messung senkt nur den Status, wenn es von dem des Werkstoffs abweicht."
                     if (r.comparison or {}).get("ratio_like") else "das Verhältnis von Maximum zu Fliessbeginn geht nicht in den Status ein, "
                     "weil der Fliessbeginn eine Schwelle und keine gemessene $R_{p0,2}$ ist.")))
            if r.extras and cites.get("extra"):
                lst = ", ".join(tex_escape(a.name) for a in r.extras)
                m.append(("zusatz", f"Zusätzlich eingeblendet, aber nicht Teil des Vergleichs, sind {lst}; ihre Kurven sind "
                                    f"auf dieselbe Weise idealisiert (Kennwerte nach{cite(cites['extra'])})."))
        if r.reference is not None and "mat" in cites:
            m.append(("referenz", f"Als Referenzwerkstoff dient {tex_escape(r.reference.name)} mit Sollwerten "
                                  f"nach{cite([cites['mat']])}; diese Werte sind nicht gemessen."))
        res = []
        if st:
            res.append(f"Die Probe erreichte eine Zugfestigkeit von {V('Rm')} (Maximalkraft {V('Fmax')} nach {V('tmax')}).")
        else:
            res.append(f"Die Maximalkraft betrug {V('Fmax')} nach {V('tmax')}.")
        if r.kv["yield"]:
            res.append(f"Der Fliessbeginn lag bei {V('yield')}, das Verhältnis von Maximum zu Fliessbeginn bei {V('ratio')}.")
        if r.kv["drop"]:
            res.append(f"Vom Maximum bis zum Bruch fiel die Last um {V('drop')}; die Last blieb {V('hold')} ohne "
                       f"Unterbrechung über {V('holdthr')} des Maximums.")
        if r.kv.get("A_pct") is not None:
            app = " (scheinbar, Weg nicht an der Probe gemessen)" if c.displacement_source != "probe" else ""
            res.append(f"Die Gesamtdehnung beim Bruch betrug $A_t = $ {V('At')}, die Bruchdehnung nach Abzug des "
                       f"elastischen Anteils $A = $ {V('A')}{app}.")
        if r.reference is not None and st:
            mat_c = (" " + _cite_cmd([cites["mat"]])) if "mat" in cites else ""
            res.append(f"Gegenüber dem Referenzwerkstoff {tex_escape(r.reference.name)} ($R_m = $ {V('refRm')}{mat_c}) "
                       f"weicht die Zugfestigkeit um {V('refdRm')} ab. Eine Übereinstimmung in $R_m$ allein bestimmt den "
                       "Werkstoff nicht.")
        if r.e_schein_gpa is not None:
            res.append(f"Der scheinbare Modul von {V('E')} ist kein Werkstoffkennwert.")
    else:
        if o:
            cols = " and ".join(f"{tex_escape(x['name'])} [{unit_of(x)}]" for x in (rl.get("load"), rl.get("ext")) if x)
            m = [("messung", f"The dataset ``{tex_escape(o.get('title') or r.name)}'' (version {o.get('version') or '?'}){data_c} of a "
                 f"specimen {spec}{norm_c} was evaluated, with the columns {cols}.")]
            if o.get("time_from") == "elongation":
                m.append(("zeitachse", f"The time axis of the evaluation was calculated from the travelled displacement and the test speed "
                         f"{V('v')}, so strain and modulus follow the measured displacement."))
            elif c.speed_mm_min:
                m.append(("geschwindigkeit", f"The test speed was {V('v')}."))
        else:
            if b.device:
                b.device_named = True
                m = [("messung", f"The tensile test was carried out on a specimen {spec}{norm_c} using the device {b.device_phrase()}{data_c}.")]
            else:
                m = [("messung", f"The tensile test was carried out on a specimen {spec}{norm_c} using an IMADA {tex_escape(d['model'])} force "
                     f"gauge (SN {tex_escape(d['serial'])}){data_c}.")]
            if c.speed_mm_min:
                m.append(("geschwindigkeit", f"The test speed was {V('v')}; force was recorded at {V('rate')}."))
            else:
                m.append(("geschwindigkeit", f"Force was recorded at {V('rate')}; the test speed was not documented."))
        if st:
            m.append(("spannung", f"Stress refers to the initial cross-section $A_0 = $ {V('A0')}."))
        m.append(("linear", "The linear section was found by growing a window from the point of steepest slope, one data point at a "
                 "time to the left and to the right, as long as all points of the window deviate from their regression "
                 f"line by less than {V('tol')}; the search stops when neither side can grow (a greedy search, not "
                 "necessarily the longest such window). " + _ep_text(r, "en", V)))
        m.append(("haltezeit", f"The hold time is the duration of the contiguous section around the maximum in which the load stays at "
                 f"or above {V('holdthr')} of the maximum."))
        if r.kv.get("A_pct") is not None:
            iso_c = (" " + _cite_cmd([cites["iso6892"]])) if "iso6892" in cites else ""
            m.append(("dehnung", "Strain was counted from the foot point of the regression line. The percentage elongation after "
                     "fracture $A$ and the plastic extension at maximum force $A_g$ were obtained as in the extensometer "
                     "method" + iso_c + " from the total extensions under load $A_t$ and $A_{gt}$, minus the elastic part "
                     "(stress divided by the slope of the linear section of the same curve)."))
        if c.displacement_source != "probe" and r.e_schein_gpa is not None:
            m.append(("modul", "Whether the displacement was measured on the specimen is not documented, so the calculated modulus is "
                     "an apparent value." if o else
                     "Strain was derived from the crosshead displacement and includes the compliance of the set-up; the "
                     "modulus calculated from it is an apparent value."))
        if cites.get("field"):
            ro_c = ("~" + _cite_cmd([cites["ro"]])) if "ro" in cites else ""
            one = len(r.alloys) == 1                  # one candidate only: singular
            m.append(("vergleich", ("The measurement was compared with the single material" if one
                                    else f"The measurement was compared with the {len(r.alloys)} materials")
                     + f" of the group {tex_escape(r.group)}; "
                     + ("its stress--strain curve is" if one else "their stress--strain curves are")
                     + " idealised from $R_{p0.2}$, $R_m$, $A$ and $E$ "
                     "(elastic with $E$, then the Ramberg--Osgood relation" + ro_c + " through $R_{p0.2}$ and $R_m$ at "
                     "$0.55\\,A$, then a linear drop of 7\\,\\% to $A$; without $R_{p0.2}$ elastic up to $R_m$). "
                     + ("It is" if one else "They are")
                     + " for orientation only and " + ("is not a measured curve" if one else "are not measured curves")
                     + f" (property values from{cite(grp)})."))
            m.append(("rangfolge", "Candidates are ranked first by status and, within the same status, by the deviation in $R_m$ "
                     "relative to the material value; " + ("the ratio $R_m/R_{p0.2}$ of the measurement only lowers the status when it differs from that of the material."
                     if (r.comparison or {}).get("ratio_like") else "the ratio of maximum to yield onset does not enter the status, "
                     "because the yield onset is a threshold, not a measured $R_{p0.2}$.")))
            if r.extras and cites.get("extra"):
                lst = ", ".join(tex_escape(a.name) for a in r.extras)
                m.append(("zusatz", f"Also shown, but not part of the comparison: {lst}; their curves are idealised in the "
                                    f"same way (property values from{cite(cites['extra'])})."))
        if r.reference is not None and "mat" in cites:
            m.append(("referenz", f"The reference material is {tex_escape(r.reference.name)}, with nominal values "
                                  f"from{cite([cites['mat']])}; these values are not measured."))
        res = []
        if st:
            res.append(f"The specimen reached a tensile strength of {V('Rm')} (maximum force {V('Fmax')} after {V('tmax')}).")
        else:
            res.append(f"The maximum force was {V('Fmax')} after {V('tmax')}.")
        if r.kv["yield"]:
            res.append(f"Yield onset was at {V('yield')}; the ratio of maximum to yield onset was {V('ratio')}.")
        if r.kv["drop"]:
            res.append(f"From the maximum to the break the load dropped by {V('drop')}; it stayed above {V('holdthr')} "
                       f"of the maximum for {V('hold')} without interruption.")
        if r.kv.get("A_pct") is not None:
            app = " (apparent; displacement not measured on the specimen)" if c.displacement_source != "probe" else ""
            res.append(f"The total extension at fracture was $A_t = $ {V('At')}, the percentage elongation after fracture "
                       f"without the elastic part $A = $ {V('A')}{app}.")
        if r.reference is not None and st:
            mat_c = (" " + _cite_cmd([cites["mat"]])) if "mat" in cites else ""
            res.append(f"Compared with the reference material {tex_escape(r.reference.name)} ($R_m = $ {V('refRm')}{mat_c}), "
                       f"the tensile strength deviates by {V('refdRm')}. Agreement in $R_m$ alone does not identify the material.")
        if r.e_schein_gpa is not None:
            res.append(f"The apparent modulus of {V('E')} is not a material property.")
    if C.has_peaks(r):
        pm, pr = _peak_texts(r, lang, V)
        m += pm
        res += pr
    L = T[lang]
    # jeder Satz ein Schritt mit laufender id (s1, s2, ...: gespeicherte Auswahl und Satzänderungen bleiben gültig),
    # "of" nennt die Auswertung, zu der er gehört; neue Schritte (zusatz, referenz) stehen deshalb hinten
    m = [x for x in m if x[0] not in ("zusatz", "referenz")] + [x for x in m if x[0] in ("zusatz", "referenz")]
    im, ir = _iso_steps(r, lang, V, cites)                 # ISO 6892-1: Rp, Rt, ReH/ReL, Z, n, Protokoll (ganz hinten)
    m += im
    res += ir
    steps = []
    for sid, txt in m:
        for sent in split_sentences(txt.replace("$ \\labval", "$\\labval")):
            steps.append({"of": sid, "text": sent})
    if uo:
        steps.append({"id": "unsicherheit", "title": "Messunsicherheit" if lang == "de" else "Measurement uncertainty",
                      "text": "\n\n" + uo["latex"]})
        got = [f"{tex_escape(x['label'])} {V(x['name'] + '-pm')}" for x in uo["results"].values()]
        res.append(("Mit Messunsicherheit: " if lang == "de" else "With measurement uncertainty: ") + "; ".join(got) + ".")
    # ein Satz für ein eingefügtes Stück ohne Auswertung (eine reine Messkurve): Messung, Norm, Software
    clause = b.software_clause()
    if o:       # der erste Satz sagt bei einem Datensatz schon "ausgewertet"
        clause = ("Software: " if lang == "de" else "software: ") + clause.split(" ", 2)[2]
    brief = m[0][1].replace("$ \\labval", "$\\labval").rstrip().rstrip(".") + "; " + clause + "."
    b.add_methods(steps, L["methods_t"], sep=" ", eq=eq_text or "", brief=brief)
    used = {s.get("of") or s.get("id") for s in steps}
    b.add_text("ergebnisse", " ".join(res) + "\n", L["results_t"],
               steps=[s for s in ("linear", "haltezeit", "dehnung", "modul", "referenz", "lastspitzen", "ausgleich",
                                  "unsicherheit") if s in used])


def _ep_text(r: Result, lang: str, V) -> str:
    """Methodensatz zur Einteilung elastisch/plastisch (Fliessbeginn), je nach Einstellung und Kurve."""
    ep = r.kv.get("ep") or {"on": True, "progressive": False, "setting": "auto"}
    de = lang == "de"
    if ep["on"]:
        until = (("vor der ersten Lastspitze" if de else "before the first load peak") if ep["progressive"]
                 else ("vor dem Maximum" if de else "before the maximum"))
        if de:
            return (f"Als Fliessbeginn gilt der erste Messpunkt nach diesem Fenster und {until}, der um mehr als "
                    f"{V('thr')} des Maximums von der verlängerten Geraden abweicht. Diese Schwelle ist eine Festlegung "
                    "und keine Dehngrenze $R_{p0,2}$.")
        return (f"Yield onset is the first point after this window and {until} that deviates from the extended line "
                f"by more than {V('thr')} of the maximum. This threshold is a convention, not a proof stress $R_{{p0.2}}$.")
    n_pk = (r.kv.get("peaks") or {}).get("n", 0)
    if de:
        why = (f", weil die Kurve {n_pk} Lastspitzen zeigt (fortschreitendes Versagen: Teile versagen nacheinander, eine "
               "Grenze auf der Kraftkurve beschreibt keinen Werkstoffzustand)" if ep["setting"] == "auto"
               else " (abgeschaltet)")
        return (f"Die Kurve wurde nicht in elastisch und plastisch eingeteilt{why}; sie ist in Anstieg"
                + (", Lastspitzen" if ep["progressive"] else "") + " und Abfall gegliedert. Ein Fliessbeginn und die "
                "plastischen Dehnungen $A_g$ und $A$ werden nicht angegeben; die Steigung des linearen Abschnitts "
                "beschreibt die Steifigkeit des Anstiegs.")
    why = (f" because the curve shows {n_pk} load peaks (progressive failure: parts fail one after another, so a limit "
           "on the force curve does not describe a state of the material)" if ep["setting"] == "auto" else " (switched off)")
    return (f"The curve was not divided into elastic and plastic{why}; it is divided into rise"
            + (", load peaks" if ep["progressive"] else "") + " and drop. No yield onset and no plastic extensions "
            "$A_g$ and $A$ are given; the slope of the linear section describes the stiffness of the rise.")


# ----------------------------------------------------------------------------- Lastspitzen (fortschreitendes Versagen)
PEAK_ROWS_PER_TABLE = 40
_MODEL = {"de": {"line": "Gerade", "exp": "Exponentialfunktion"}, "en": {"line": "straight line", "exp": "exponential"}}
_FORMULA = {"line": r"$y = a + b\,x$", "exp": r"$y = a\,\mathrm{e}^{b x}$"}


def _nd_sig(u, v, sig_u: int = 2, sig_v: int = 4) -> int:
    """Nachkommastellen: 2 geltende Ziffern der Unsicherheit, ohne sie 4 geltende Ziffern des Werts."""
    import math
    ref, sig = (u, sig_u) if (u is not None and u > 0 and math.isfinite(u)) else (abs(v) if v else 1.0, sig_v)
    if not ref or not math.isfinite(ref):
        return 2
    return max(0, min(8, sig - 1 - int(math.floor(math.log10(ref)))))


def _pm(v, u, lang, unit="") -> tuple[str, str]:
    """(LaTeX, Text) für Wert ± Standardunsicherheit."""
    nd = _nd_sig(u, v)
    if u is None:
        return num(v, nd, lang, unit), f"{v:.{nd}f} {unit}".strip()
    return (num(v, nd, lang) + r" $\pm$ " + num(u, nd, lang, unit), f"{v:.{nd}f} ± {u:.{nd}f} {unit}".strip())


def _x_text(pk: dict, lang: str) -> str:
    app = pk.get("x_apparent")
    if lang == "de":
        return {"strain": "die Dehnung bei der Spitze ($100\\,v\\,(t - t_0)/L_0$" + (", scheinbar)" if app else ")"),
                "travel": "den Traversenweg $v\\,(t - t_0)$ bei der Spitze (enthält die Nachgiebigkeit des Aufbaus)",
                "time": "die Zeit $t$ bei der Spitze (ohne Prüfgeschwindigkeit gibt es keine Verlängerung)"}[pk["x_kind"]]
    return {"strain": "the strain at the peak ($100\\,v\\,(t - t_0)/L_0$" + (", apparent)" if app else ")"),
            "travel": "the crosshead travel $v\\,(t - t_0)$ at the peak (it includes the compliance of the set-up)",
            "time": "the time $t$ at the peak (without a test speed there is no elongation)"}[pk["x_kind"]]


def _peak_values(r: Result, lang: str) -> list:
    pk = r.kv["peaks"]
    de = lang == "de"
    u = r.unit
    nd = _nd_sig(None, pk["delta"], sig_v=3)
    vals = [("npk", "Anzahl Lastspitzen" if de else "Number of load peaks", str(pk["n"]), str(pk["n"])),
            ("pkthr", "Schwelle Lastabfall" if de else "Load-drop threshold", num(pk["frac"] * 100, 1, lang) + r"\,\%",
             f"{pk['frac'] * 100:.1f} %"),
            ("pkdelta", "Mindestabfall Delta" if de else "Minimum drop Delta", num(pk["delta"], nd, lang, u),
             f"{pk['delta']:.{nd}f} {u}")]
    fit = pk.get("fit") or {}
    if not fit.get("reason"):
        vals.append(("pkn", "Spitzen im Ausgleich" if de else "Peaks in the fit", str(fit["n"]), str(fit["n"])))
        for m, tag in (("line", "L"), ("exp", "E")):
            d = fit.get(m)
            if not (d and d.get("ok")):
                continue
            name = _MODEL[lang][m]
            for p in ("a", "b"):
                lx, tx = _pm(d[p], d[p + "_u"], lang, d[p + "_unit"])
                vals.append((f"pk{tag}{p}", f"{name}: {p}", lx, tx))
            vals.append((f"pk{tag}R2", f"{name}: R2", num(d["r2"], 4, lang), f"{d['r2']:.4f}"))
        if fit.get("best"):
            nm = _MODEL[lang][fit["best"]]
            vals.append(("pkbest", "Besseres Modell" if de else "Better model", nm, nm))
    return vals


def _peak_figures(b: Bundle, r: Result, lang: str, keep: set[str], data: bool = True):
    pk = r.kv["peaks"]
    n = tex_escape(r.name)
    nd = _nd_sig(None, pk["delta"], sig_v=3)
    d = num(pk["delta"], nd, lang, r.unit)
    fit = pk.get("fit") or {}
    best = fit.get("best")
    de = lang == "de"
    # was die Grafik zeigt, als wählbare Teile (Verlauf mit allen Ebenen, siehe _curve_parts)
    marks = {"maximum": "Maximum" if de else "maximum"}
    if (r.kv.get("ep") or {}).get("on", True) and r.yield_idx is not None:
        marks["fliessbeginn"] = "Fliessbeginn" if de else "yield onset"
    if r.break_idx is not None:
        marks["bruch"] = "Bruch" if de else "break"
    parts = _curve_parts(r, lang, "lastspitzen", marks)
    cap = (f"Verlauf der Messung {n} (fortschreitendes Versagen){{parts}}." if de else
           f"Curve of measurement {n} (progressive failure){{parts}}.") + _out_words(r)
    b.add_figure(_layers(lambda ax, show, opt: C.curve_figure(r, ax, lang, show, opt, "lastspitzen"), lang, keep),
                 "lastspitzen", cap, steps=[], parts=parts, parts_lead="mit" if de else ", with",
                 options=_curve_options(r, lang), presets=_curve_presets(r, lang, parts), spread=True,
                 name="Verlauf mit Lastspitzen" if de else "Curve with load peaks")
    if data:
        _peaks_data(b, r, lang)
    if best:
        G = {"p": "Punkte" if de else "Points", "f": "Ausgleich" if de else "Fit"}
        fparts = [{"id": "punkte", "label": "Spitzenlasten" if de else "Peak loads", "group": G["p"]},
                  {"id": "punkte.nr", "label": "Nummern" if de else "Numbers", "group": G["p"], "parent": "punkte"},
                  {"id": "punkte.wert", "label": "Werte" if de else "Values", "group": G["p"], "parent": "punkte", "off": True}]
        if any(e.get("excluded") for e in pk["list"]):
            fparts.append({"id": "ausgeschlossen", "label": "Nicht im Ausgleich" if de else "Excluded from the fit", "group": G["p"]})
        fit_on = [m for m in ("line", "exp") if (fit.get(m) or {}).get("ok")]
        words = {"line": ("Gerade", "Straight line"), "exp": ("Exponentialfunktion", "Exponential")}
        for m in fit_on:
            fparts.append({"id": {"line": "gerade", "exp": "exp"}[m], "label": words[m][0 if de else 1], "group": G["f"],
                           "steps": ["ausgleich"]})
        fparts += _stat_parts(r, lang, {"k.n", "k.abfall", "k.delta", "k.ratio", "k.gl.line", "k.gl.exp"})
        cap = (f"Spitzenlasten der Messung {n} über {_x_text(pk, 'de')}{{?gerade| mit Ausgleichsgerade}}{{?exp|"
               " und Exponentialfunktion} (direkt nach kleinsten Quadraten in $y$); durchgezogen und kräftig die besser passende."
               if lang == "de" else
               f"Peak loads of measurement {n} against {_x_text(pk, 'en')}{{?gerade| with a straight line}}{{?exp|"
               " and an exponential} (direct least squares in $y$); solid and bold: the better fit.") + _out_words(r, "")
        b.add_figure(_layers(lambda ax, show, opt: C.peaks_fit_figure(r, ax, lang, show, opt), lang, keep, (6.4, 3.4)),
                     "lastspitzen-ausgleich", cap, steps=["lastspitzen", "ausgleich"], parts=fparts, parts_lead="",
                     options=[*_unit_option(r, lang, legend=True), *_leave_out(r, lang)], spread=True,
                     name="Spitzenlasten mit Ausgleich" if de else "Peak loads with fit")
        if data:
            _pkfit_data(b, r, lang)
    have = C.peak_metrics(r)
    if have:
        mets = [[k, C.PEAK_METRICS[k][0 if de else 1]] for k in have]
        b.add_panel(_layers(lambda ax, show, opt: C.peak_values_chart(r, ax, lang, show, opt), lang, keep), "lastspitzen-werte",
                    "Kennwert je Lastspitze" if de else "Value per load peak",
                    (f"{{opt:wert}} je Lastspitze der Messung {n}{{parts}}." if de else
                     f"{{opt:wert}} per load peak of measurement {n}{{parts}}."),
                    steps=["lastspitzen"], parts_lead="mit" if de else ", with",
                    parts=[{"id": "balken", "label": "Balken" if de else "Bars"},
                           {"id": "mittel", "label": "Mittelwert" if de else "Mean", "caption": "dem Mittelwert" if de else "the mean"},
                           {"id": "werte", "label": "Zahlenwerte" if de else "Values", "off": True}],
                    options=[*([{"id": "wert", "label": "Kennwert" if de else "Value", "choices": mets, "default": mets[0][0]}]
                               if len(mets) > 1 else []), *_unit_option(r, lang, legend=True)],
                    spread=True)


def _peak_tables(b: Bundle, r: Result, lang: str):
    pk = r.kv["peaks"]
    de = lang == "de"
    st = r.mode == "Spannung"
    n = tex_escape(r.name)
    xu = tex_escape(pk["x_unit"])
    has_w = any(e["W_J"] is not None for e in pk["list"])
    head = ["Nr.", "$t$ [s]", f"$x$ [{xu}]", "$F$ [N]"] + (["$\\sigma$ [MPa]"] if st else []) + \
        [("Abfall" if de else "Drop") + " [\\%]", ("Dauer" if de else "Duration") + " [s]", "$F_i/F_{i-1}$",
         "$k$ [N/s]"] + (["$W$ [J]"] if has_w else [])
    xnd = 1 if pk["x_unit"] == "s" else 2
    rows = []
    for e in pk["list"]:
        rows.append([str(e["nr"]) + ("*" if e.get("excluded") else ""), num(e["t"], 1, lang), num(e["x"], xnd, lang),
                     num(e["F"], 1, lang)] + ([num(e["y"], 1, lang)] if st else [])
                    + [num(e["drop_pct"], 1, lang), num(e["dauer"], 1, lang), num(e["ratio"], 3, lang),
                       num(e["k_N_s"], 3, lang)] + ([num(e["W_J"], 4, lang)] if has_w else []))
    dt = num(pk["dt"], 2, lang, "s") if pk.get("dt") else "--"
    star = any(e.get("excluded") for e in pk["list"])
    if de:
        cap = (f"Lastspitzen der Messung {n}. $x$: {_x_text(pk, 'de')}. Abfall: von der Spitze bis zum Tal danach, in "
               f"\\% der Spitze; Dauer: Spitze bis Tal ($\\pm$ ein Abtastintervall, {dt}); $F_i/F_{{i-1}}$: Verhältnis "
               "zur vorigen Spitze; $k$: Steigung des Wiederanstiegs zwischen 20 und 80\\,\\% des Anstiegs vom vorigen "
               "Tal (erste Spitze: ab $t_0$)"
               + ("; $W$: Arbeit vom vorigen Tal bis zum Tal nach der Spitze" if has_w else "")
               + (". * nicht im Ausgleich" if star else "") + ".")
        cont = ", Fortsetzung"
    else:
        cap = (f"Load peaks of measurement {n}. $x$: {_x_text(pk, 'en')}. Drop: from the peak to the following valley, "
               f"in \\% of the peak; duration: peak to valley ($\\pm$ one sampling interval, {dt}); $F_i/F_{{i-1}}$: "
               "ratio to the previous peak; $k$: slope of the reloading between 20 and 80\\,\\% of the rise from the "
               "previous valley (first peak: from $t_0$)"
               + ("; $W$: work from the previous valley to the valley after the peak" if has_w else "")
               + (". * excluded from the fit" if star else "") + ".")
        cont = ", continued"
    align = "r" * len(head)
    for k in range(0, len(rows), PEAK_ROWS_PER_TABLE):
        b.add_table("lastspitzen" + (f"-{k // PEAK_ROWS_PER_TABLE + 1}" if k else ""),
                    booktabs(head, rows[k:k + PEAK_ROWS_PER_TABLE], align, small=True, escape_header=False),
                    cap if not k else cap.split(". ")[0] + cont + ".", steps=["lastspitzen"])
    fit = pk.get("fit") or {}
    if fit.get("reason"):
        return
    frows = []
    for m in ("line", "exp"):
        d = fit.get(m)
        if not d:
            continue
        name = _MODEL[lang][m].capitalize() + " " + _FORMULA[m]
        if fit.get("best") == m:
            name = r"\textbf{" + name + "}"
        if not d.get("ok"):
            frows.append([name, "--", tex_escape(str(d.get("error"))), "", "", ""])
            continue
        for p in ("a", "b"):
            nd = _nd_sig(d[p + "_u"], d[p])
            frows.append([name if p == "a" else "", f"${p}$", num(d[p], nd, lang), num(d[p + "_u"], nd, lang),
                          num(d[p + "_ci"], nd, lang), tex_escape(d[p + "_unit"] or "")])
        frows.append(["", "$R^2$", num(d["r2"], 4, lang), "", "", ""])
    head = [("Modell" if de else "Model"), ("Parameter" if de else "Parameter"), ("Wert" if de else "Value"),
            "$u$", "$\\pm$ 95\\,\\%", ("Einheit" if de else "Unit")]
    nfit = fit["n"]
    if de:
        cap = (f"Ausgleich der Spitzenlasten der Messung {n} über {_x_text(pk, 'de')} mit {nfit} Spitzen. Beide Modelle "
               "direkt nach kleinsten Quadraten in $y$; beide haben zwei Parameter und dieselben $y$, also ist das Modell "
               "mit der kleineren Summe der Fehlerquadrate (dem grösseren $R^2$) das bessere (fett). $u$: "
               f"Standardunsicherheit; 95\\,\\%: Vertrauensbereich mit dem Student-$t$-Quantil für {nfit - 2} "
               "Freiheitsgrade.")
    else:
        cap = (f"Fit of the peak loads of measurement {n} against {_x_text(pk, 'en')}, {nfit} peaks. Both models are "
               "direct least squares in $y$; both have two parameters and the same $y$, so the model with the smaller "
               "sum of squared residuals (the larger $R^2$) is the better one (bold). $u$: standard uncertainty; "
               f"95\\,\\%: confidence interval with the Student $t$ quantile for {nfit - 2} degrees of freedom.")
    b.add_table("lastspitzen-ausgleich", booktabs(head, frows, "llrrrl", small=True, escape_header=False), cap,
                steps=["lastspitzen", "ausgleich"])


def _peak_texts(r: Result, lang: str, V) -> tuple[list[tuple[str, str]], list[str]]:
    pk = r.kv["peaks"]
    st = r.mode == "Spannung"
    ref = "$R_m$" if st else "$F_\\mathrm{max}$"
    fit = pk.get("fit") or {}
    best = fit.get("best")
    res_lim = pk["delta_basis"] == "aufloesung"
    if lang == "de":
        m = [("lastspitzen", f"Lastspitzen (fortschreitendes Versagen) wurden mit einer Schwellenregel mit Hysterese erkannt: Ein "
             f"laufendes Maximum gilt als Lastspitze, sobald die Last um mindestens $\\Delta = $ {V('pkdelta')} darunter "
             f"fällt ({V('pkthr')} von {ref}, mindestens das Dreifache der Anzeigeauflösung"
             + (", hier massgebend" if res_lim else "") + "); danach wird das Minimum (Tal) verfolgt, bis die Last "
             "wieder um mindestens $\\Delta$ darüber steigt, und die Suche nach der nächsten Spitze beginnt dort. Bei "
             "einem flachen Maximum oder Minimum zählt der erste Punkt; nach der letzten Spitze ist das Tal das Minimum "
             "bis zum Ende des aktiven Abschnitts. Die Schwelle ist eine Festlegung, keine Norm.")]
        if not fit.get("reason"):
            m.append(("ausgleich", f"Die Spitzenlasten wurden gegen {_x_text(pk, 'de')} mit einer Geraden {_FORMULA['line']} und "
                     f"einer Exponentialfunktion {_FORMULA['exp']} ausgeglichen, beide direkt nach kleinsten Quadraten "
                     "in $y$ (die Exponentialfunktion mit Levenberg--Marquardt). Da beide Modelle zwei Parameter haben "
                     "und an dieselben Werte angepasst sind, gilt das Modell mit der kleineren Summe der "
                     "Fehlerquadrate, also dem grösseren $R^2$, als das bessere. Die Unsicherheiten sind "
                     "Standardunsicherheiten aus der Kovarianzmatrix am Optimum, die Vertrauensbereiche 95\\,\\% mit "
                     "dem Student-$t$-Quantil für $n - 2$ Freiheitsgrade."))
        res = [f"Die Kurve zeigt {V('npk')} Lastspitzen (fortschreitendes Versagen); {ref} ist die höchste davon, "
               "Haltezeit, Plateau und Bruch beziehen sich auf dieses globale Maximum."]
        if best:
            o = "exp" if best == "line" else "line"
            tb, to = ("L", "E") if best == "line" else ("E", "L")
            dat = {"line": "Geraden", "exp": "Exponentialfunktion"}[best]
            res.append(f"Die Spitzenlasten folgen besser einer {dat} ($R^2 = $ {V('pk' + tb + 'R2')}"
                       + (f" gegenüber {V('pk' + to + 'R2')} für die {_MODEL['de'][o]}" if (fit.get(o) or {}).get("ok") else "")
                       + f"; $a = $ {V('pk' + tb + 'a')}, $b = $ {V('pk' + tb + 'b')}).")
        elif fit.get("reason"):
            res.append("Für einen Ausgleich der Spitzenlasten sind es zu wenige Spitzen (mindestens drei nötig).")
    else:
        m = [("lastspitzen", f"Load peaks (progressive failure) were detected with a threshold rule with hysteresis: a running maximum "
             f"counts as a load peak as soon as the load falls by at least $\\Delta = $ {V('pkdelta')} below it "
             f"({V('pkthr')} of {ref}, at least three times the display resolution"
             + (", which governs here" if res_lim else "") + "); then the minimum (valley) is tracked until the load "
             "rises again by at least $\\Delta$ above it, and the search for the next peak starts there. For a flat "
             "maximum or minimum the first point counts; after the last peak the valley is the minimum up to the end of "
             "the active section. The threshold is a convention, not a standard.")]
        if not fit.get("reason"):
            m.append(("ausgleich", f"The peak loads were fitted against {_x_text(pk, 'en')} with a straight line {_FORMULA['line']} "
                     f"and an exponential {_FORMULA['exp']}, both by direct least squares in $y$ (the exponential with "
                     "Levenberg--Marquardt). Both models have two parameters and are fitted to the same values, so the "
                     "model with the smaller sum of squared residuals, i.e. the larger $R^2$, is taken as the better "
                     "one. Uncertainties are standard uncertainties from the covariance matrix at the optimum; the 95\\,\\% "
                     "confidence intervals use the Student $t$ quantile for $n - 2$ degrees of freedom."))
        res = [f"The curve shows {V('npk')} load peaks (progressive failure); {ref} is the highest of them, and hold "
               "time, plateau and break refer to this global maximum."]
        if best:
            o = "exp" if best == "line" else "line"
            tb, to = ("L", "E") if best == "line" else ("E", "L")
            res.append(f"The peak loads are better described by the {_MODEL['en'][best]} ($R^2 = $ {V('pk' + tb + 'R2')}"
                       + (f" against {V('pk' + to + 'R2')} for the {_MODEL['en'][o]}" if (fit.get(o) or {}).get("ok") else "")
                       + f"; $a = $ {V('pk' + tb + 'a')}, $b = $ {V('pk' + tb + 'b')}).")
        elif fit.get("reason"):
            res.append("There are too few peaks to fit the peak loads (at least three are needed).")
    return m, res


# ----------------------------------------------------------------------------- Mehrere Messungen
def _unique_key(k: str, used: set) -> str:
    """Value key that is unique within the bundle: the first specimen keeps the key it always had, later ones with the
    same first 20 characters get -2, -3, ... (names of a series often differ only in the tail)."""
    out, i = k, 1
    while out in used:
        i += 1
        out = f"{k}-{i}"
    used.add(out)
    return out


def _num_s(v, nd, lang):
    return num(v, nd, lang) if v is not None else "--"


def _measurement_values(b: Bundle, r: Result, lang: str, keep: set[str]) -> list:
    """Die Werte, die der Bericht dieser einen Messung hätte, aus demselben Ablauf wie beim Einzelbericht."""
    one = Bundle(module=b.module, module_name=b.module_name, title=b.title, lang=lang, slug="messung")
    _single(one, r, lang, {"values": True, "figures": False, "tables": False, "data": False, "citations": False,
                           "text": False}, keep)
    for w in one.warnings:
        b.warn(f"{r.name}: {w.get('message') or w.get('msg') or w}", where=w.get("where") or "")
    return one.values


def _multi(b: Bundle, results: list[Result], lang: str, inc: dict, keep: set[str], excluded: set | None = None):
    from . import iso6892
    L = T[lang]
    de = lang == "de"
    excluded = set(excluded or ())
    st = results[0].mode == "Spannung"
    u = results[0].unit
    nd = 0 if st else 1
    names = ", ".join(tex_escape(r.name) for r in results)
    vals = []
    used: set[str] = set()
    spec_keys = []
    for i, r in enumerate(results):
        k = _unique_key(slugify(r.name, 20), used)
        spec_keys.append(k)
        vals.append((f"{k}-max", f"{r.name} max", num(r.kv["max"]["y"], nd, lang, u), ""))
        if r.kv["yield"]:
            vals.append((f"{k}-yield", f"{r.name} yield", num(r.kv["yield"]["y"], nd, lang, u), ""))
        if r.a0:
            vals.append((f"{k}-A0", f"{r.name} A0", num(r.a0, 4, lang, "mm²"), ""))
        for key, _de, _en, unit, dg in iso6892.PROPS:           # E, A, Rp, ReH ... je Probe, wenn vorhanden
            if key in ("Rm", "sy", "Fmax"):
                continue
            v = iso6892.property_value(r, key)
            if v is not None:
                vals.append((f"{k}-{key}", f"{r.name} {key}", num(v, dg, lang, unit), ""))
    stats_ = iso6892.series_stats(results, excluded, 0.05, lang)
    srows = [x for x in stats_["rows"] if x["n"] >= 1 and x["key"] != "sy"]
    n_used = stats_["n_used"]
    if inc.get("values", True):
        for x in srows:                                      # Serie: n, Mittelwert, s, VK je Kennwert
            if x["n"] < 1:
                continue
            kk = f"serie-{x['key']}"
            vals.append((f"{kk}-n", f"{x['label']} n", str(x["n"]), ""))
            vals.append((f"{kk}-mean", f"{x['label']} mean", num(x["mean"], x["digits"], lang, x["unit"]), ""))
            if x["s"] is not None:
                vals.append((f"{kk}-s", f"{x['label']} s", num(x["s"], x["digits"] + 1, lang, x["unit"]), ""))
            if x["cv"] is not None:
                vals.append((f"{kk}-cv", f"{x['label']} CV", num(x["cv"], 1, lang, "%"), ""))
        b.add_values(vals, needs={v[0]: ["serie"] for v in vals if v[0].startswith("serie-")})
        RV.add_series(b, results, spec_keys, srows, lang)
    steps_all = ["messung"]
    if inc.get("figures", True):
        data = inc.get("data", True)            # Punkte hinter jeder Abbildung (IN-9), wie "messdaten-*" abschaltbar
        b.add_figure(_layers(lambda ax, show, opt: C.overlay_time(results, ax, opt if all(r.a0 for r in results) else None),
                             lang, keep), "verlauf",
                     L["fig_ov_time"].format(n=names), steps=["messung"], options=_unit_option(results, lang))
        if data:
            _overlay_time_data(b, results, lang)
        if st and any(r.strain is not None for r in results):
            b.add_figure(_fig(lambda ax: C.overlay_strain(results, ax), lang, keep), "dehnung", L["fig_ov_strain"].format(n=names),
                         steps=["messung"])
            if data:
                _overlay_strain_data(b, results, lang)
        b.add_figure(_fig(lambda ax: C.grouped_kpis(results, ax), lang, keep), "kennwerte", L["fig_kpis"].format(n=names),
                     steps=["messung"])
        if data:
            _kpi_data(b, results, lang)
    if inc.get("tables", True):
        R = L["rows"]
        head = [L["col_name"], "$A_0$ [mm$^2$]", ("Fliessbeginn" if lang == "de" else "Yield onset") + f" [{u}]",
                f"{'$R_m$' if st else '$F_{max}$'} [{u}]", f"{R['brk']} [{u}]", f"{R['drop']} [\\%]"]
        rows = []
        for i, r in enumerate(results):
            kv = r.kv
            rows.append([tex_escape(r.name) + ("*" if i in excluded else ""), num(r.a0, 4, lang) if r.a0 else "--",
                         num(kv["yield"]["y"], nd, lang) if kv["yield"] else "--", num(kv["max"]["y"], nd, lang),
                         num(kv["break"]["y"], nd, lang) if kv["break"] else "--",
                         num(kv["drop"]["pct"], 1, lang) if kv["drop"] else "--"])
        cap = L["tab_cmp"] + ((" Mit * markierte Proben gehen nicht in die Serienstatistik ein." if de else
                              " Specimens marked * are not included in the series statistics.") if excluded else "")
        b.add_table("vergleich", booktabs(head, rows, "lrrrrr", small=True, escape_header=False), cap, steps=["messung"])
        if srows and len(results) >= 2:
            head = ["", "$n$", ("Mittelwert" if de else "Mean"), "$s$", "CV [\\%]", "Min", "Max"]
            trs = []
            for x in srows:
                nm = x["label"] + (f" [{x['unit']}]" if x["unit"] else "")
                flag = ""
                if x["outlier"] is not None:
                    flag = ("; Ausreisser (Grubbs): " if de else "; outlier (Grubbs): ") + results[x["outlier"]].name   # escaped once with the label below
                apparent = (x["key"] in ("E", "Agt", "Ag", "At", "A") and any(r.config.displacement_source != "probe" for r in results))
                trs.append([tex_escape(nm) + (" (scheinbar)" if de and apparent else " (apparent)" if apparent else "") + tex_escape(flag),
                            str(x["n"]), _num_s(x["mean"], x["digits"], lang), _num_s(x["s"], x["digits"] + 1, lang),
                            _num_s(x["cv"], 1, lang), _num_s(x["min"], x["digits"], lang), _num_s(x["max"], x["digits"], lang)])
            b.add_table("serie", booktabs(head, trs, "lrrrrrr", small=True, escape_header=False),
                        (f"Serie aus {n_used} Proben: Mittelwert, Standardabweichung $s$ und Variationskoeffizient je Kennwert." if de else
                         f"Series of {n_used} specimens: mean, standard deviation $s$ and coefficient of variation for each property."),
                        steps=["serie"])
    if inc.get("values", True) and any(r.unc for r in results):
        _series_unc(b, results, lang)
    if inc.get("values", True):                 # zuletzt: ein schon vergebener Schlüssel bleibt, wie er ist
        RV.add_catalogues(b, results, spec_keys, [_measurement_values(b, r, lang, keep) for r in results])
    if inc.get("data", True):                   # jede Messkurve, damit andere Module sie weiterverwenden können
        for r, k, name in zip(results, spec_keys, RV.distinct_names([x.name for x in results])):
            _curve_data(b, r, lang, f"messdaten-{k}", name)
    cites = {}
    if inc.get("citations", True):
        for r in results:
            nm = _norm(r)
            if nm:
                key, number, title, year = nm
                b.add_citation(key, "misc", title=f"{number}: {title}", author="{" + number.split()[0] + "}", year=year,
                               note="" if year else ("Ausgabe prüfen" if lang == "de" else "check edition"))
                cites.setdefault("norm", key)
        if any(r.kv.get("A_pct") is not None or r.kv.get("Rp02") for r in results):
            key, number, title, year = NORMS["ISO 6892-1"]
            b.add_citation(key, "misc", title=f"{number}: {title}", author="{" + number.split()[0] + "}", year=year)
            cites["iso6892"] = key
        if len(results) - len(excluded) >= 3:
            import labcite
            cites["grubbs"] = labcite.to_bib(b, "grubbs1969", iso6892.source("grubbs1969", lang))
    if inc.get("text", True):
        _multi_methods(b, results, lang, cites, excluded, n_used)


def _multi_methods(b: Bundle, results: list[Result], lang: str, cites: dict, excluded: set, n_used: int):
    """Methodentext einer Serie aus den Einstellungen der ersten Probe (Abweichungen unter den Proben werden genannt)."""
    de = lang == "de"
    r0, c0 = results[0], results[0].config
    names = ", ".join(tex_escape(r.name) for r in results)
    norm_c = (" " + _cite_cmd([cites["norm"]])) if "norm" in cites else ""
    iso_c = (" " + _cite_cmd([cites["iso6892"]])) if "iso6892" in cites else ""
    speeds = {r.config.speed_mm_min for r in results}
    same_speed = len(speeds) == 1 and c0.speed_mm_min
    o = r0.device.get("origin")
    m = []
    if o:
        what = ("Ausgewertet wurden Datensätze" if de else "The datasets evaluated were")
        m.append(("messung", f"{what} von {len(results)} Proben ({names}){norm_c}." if de else
                  f"{what} of {len(results)} specimens ({names}){norm_c}."))
    elif b.device:
        b.device_named = True
        m.append(("messung", f"Die Zugprüfung erfolgte an {len(results)} Proben ({names}){norm_c} auf dem Gerät {b.device_phrase()}." if de else
                  f"The tensile test was carried out on {len(results)} specimens ({names}){norm_c} using the device {b.device_phrase()}."))
    else:
        d = r0.device
        m.append(("messung", f"Die Zugprüfung erfolgte an {len(results)} Proben ({names}){norm_c} auf einem Kraftmessgerät IMADA "
                  f"{tex_escape(d['model'])} (SN {tex_escape(d['serial'])})." if de else
                  f"The tensile test was carried out on {len(results)} specimens ({names}){norm_c} using an IMADA {tex_escape(d['model'])} "
                  f"force gauge (SN {tex_escape(d['serial'])})."))
    if same_speed:
        m.append(("geschwindigkeit", f"Die Prüfgeschwindigkeit betrug {num(c0.speed_mm_min, 2, lang, 'mm/min')}." if de else
                  f"The test speed was {num(c0.speed_mm_min, 2, lang, 'mm/min')}."))
    elif any(speeds - {None}):
        m.append(("geschwindigkeit", "Die Prüfgeschwindigkeit ist in der Tabelle der Einzelwerte nicht gleich für alle Proben; sie steht je Probe in den Einstellungen." if de else
                  "The test speed is not the same for all specimens; it is given per specimen in the settings."))
    if r0.mode == "Spannung":
        m.append(("spannung", "Die Spannung bezieht sich je Probe auf den Ausgangsquerschnitt $A_0$ (Tabelle)." if de else
                  "Stress refers to the initial cross-section $A_0$ of each specimen (table)."))
    m.append(("linear", ("Der lineare Abschnitt jeder Probe wurde ausgehend von der Stelle der grössten Steigung schrittweise erweitert, solange alle "
                         "Messpunkte des Fensters um weniger als die Toleranz von ihrer Ausgleichsgeraden abweichen; Fliessbeginn ist die erste "
                         f"Abweichung von mehr als {num(c0.yield_threshold * 100, 1, lang)}\\,\\% von $R_m$ unter dieser Geraden, keine $R_{{p0,2}}$." if de else
                         "The linear section of each specimen was found by growing a window from the point of steepest slope as long as all points "
                         "of the window deviate from their regression line by less than the tolerance; yield onset is the first deviation of more than "
                         f"{num(c0.yield_threshold * 100, 1, lang)}\\,\\% of $R_m$ below this line, not an $R_{{p0.2}}$.")))
    ex = ""
    if excluded:
        lst = ", ".join(tex_escape(results[i].name) for i in sorted(excluded))
        ex = (f" Von der Statistik ausgeschlossen (auf Wunsch des Anwenders, die Messung bleibt im Bericht): {lst}." if de else
              f" Excluded from the statistics (at the user's request; the measurement stays in the report): {lst}.")
    gb = (("~" + _cite_cmd([cites["grubbs"]])) if "grubbs" in cites else "")
    if de:
        m.append(("serie", f"Für jeden Kennwert wurden aus den {n_used} berücksichtigten Proben der Mittelwert, die Standardabweichung $s$ "
                  "der Stichprobe (Nenner $n-1$) und der Variationskoeffizient $s/\\bar{x}$ gebildet." + ex
                  + (f" Ausreisser wurden mit dem zweiseitigen Grubbs-Test ($\\alpha = 0{{,}}05$){gb} nur markiert und nicht entfernt."
                     if "grubbs" in cites else "")))
    else:
        m.append(("serie", f"For each property the mean, the sample standard deviation $s$ (denominator $n-1$) and the coefficient of "
                  f"variation $s/\\bar{{x}}$ were calculated from the {n_used} specimens included." + ex
                  + (f" Outliers were only flagged, not removed, with the two-sided Grubbs test ($\\alpha = 0.05$){gb}."
                     if "grubbs" in cites else "")))
    if any(r.kv.get("Rp02") and r.config.displacement_source == "probe" for r in results):
        m.append(("dehngrenze", (f"Die Dehngrenze ist die Spannung am Schnittpunkt der Kurve mit der Parallelen zur Ausgleichsgeraden im Abstand "
                                 f"von {num(c0.rp_offset_pct, 1, lang)}\\,\\% Dehnung{iso_c}; das Verfahren ist nicht am Original der Norm geprüft." if de else
                                 f"The proof strength is the stress at the intersection of the curve with the line parallel to the regression line at an "
                                 f"offset of {num(c0.rp_offset_pct, 1, lang)}\\,\\% strain{iso_c}; the procedure was not checked against the original of the standard.")))
    pt = _protocol_text(r0, lang, None)
    if pt:
        m.append(("protokoll", pt + (" (Einstellungen der ersten Probe)" if de else " (settings of the first specimen)")))
    steps = []
    for sid, txt in m:
        for sent in split_sentences(txt):
            steps.append({"of": sid, "text": sent})
    brief = m[0][1].rstrip().rstrip(".") + "; " + b.software_clause() + "."
    b.add_methods(steps, T[lang]["methods_t"], sep=" ", brief=brief)

def _series_unc(b: Bundle, results: list[Result], lang: str):
    """Serie: Mittelwert ± Unsicherheit je Kennwert (Typ A aus der Streuung der Proben plus mittleres Einzelbudget)."""
    import labcite

    from labcalc import uncertainty as UN

    from . import uncertainty as UNC
    ser = UNC.series(results, lang)
    if not ser:
        return
    at = b.added_mark()
    uo = UN.to_report(b, list(ser.values()), lang, prefix="serie-")
    b.needs_since(at, [])
    RV.group_since(b, at[1], "Messunsicherheit der Serie", "Measurement uncertainty of the series", lang)
    RV.describe_uncertainty(b, ser.values(), lang, prefix="serie-")
    keys = [labcite.to_bib(b, k, UNC.source(k, lang)) for k in UNC.SOURCES]
    de = lang == "de"
    n = len([r for r in results if r.unc])
    head = (f"Serie aus {n} Proben: Mittelwert der Kennwerte mit der Standardunsicherheit des Mittelwerts aus der "
            "Streuung der Proben (Typ A, $s/\\sqrt{n}$) und dem Mittel der Einzelbudgets als voll korreliertem Beitrag "
            f"(konservativ){cite(keys)}." if de else
            f"Series of {n} specimens: mean of each property with the standard uncertainty of the mean from the scatter "
            "of the specimens (type A, $s/\\sqrt{n}$) and the mean single-test budget as a fully correlated contribution "
            f"(conservative){cite(keys)}.")
    vals = "; ".join(f"{tex_escape(x['label'])} \\labval{{{b.slug}}}{{serie-{x['name']}-pm}}" for x in ser.values())
    b.add_text("unsicherheit", head + "\n" + uo["latex"] + "\n\n" + vals + ".\n",
               "Messunsicherheit der Serie" if de else "Measurement uncertainty of the series", steps=[])


# ----------------------------------------------------------------------------- Einstieg
def build(results: list[Result], raw: dict[str, bytes], request: dict, lang: str = "de",
          include: dict | None = None, title: str | None = None) -> dict:
    lang = lang if lang in T else "de"
    inc = {"figures": True, "tables": True, "values": True, "data": True, "citations": True, "text": True,
           **(include or {})}
    if inc["text"]:  # Textbausteine verwenden \labval und \cite
        inc["values"] = inc["citations"] = True
    keep = {r.name for r in results}
    names = ", ".join(r.name for r in results)
    L = T[lang]
    title = title or (L["title1"] if len(results) == 1 else L["titleN"]).format(n=names)
    summary = " · ".join(
        f"{r.name}: {'Rm' if r.mode == 'Spannung' else 'Fmax'} {r.kv['max']['y']:.{0 if r.mode == 'Spannung' else 1}f} {r.unit}"
        for r in results)
    b = Bundle(module="zugversuch", module_name="Zugversuch" if lang == "de" else "Tensile test", title=title,
               lang=lang, slug=request.get("slug") or None, summary=summary)
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    if len(results) == 1:
        _single(b, results[0], lang, inc, keep)
    else:
        if len({r.mode for r in results}) > 1:
            raise ValueError("Messungen in Kraft und in Spannung lassen sich nicht in einem Bundle vergleichen.")
        _multi(b, results, lang, inc, keep,
               {i for i, it in enumerate(request.get("items") or []) if it.get("exclude")})
    b.set_source({**request, "slug": b.slug}, raw)
    return b.to_dict()
