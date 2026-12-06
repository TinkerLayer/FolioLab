"""Ergebnisse fuer den Berichtseditor (Folio Lab, Format folio-lab-bundle/1)."""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

try:
    from labbundle import Bundle, booktabs, num, slugify, step_tag, tex_escape
except ImportError:  # Modul ausserhalb von Folio Lab gestartet
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk" / "python"))
    from labbundle import Bundle, booktabs, num, slugify, step_tag, tex_escape

from . import charts as C
from . import threshold as TH
from . import valuecat as VC
from .analysis import Analysis, display_for_pre, run
from .imageio import Stack
from .measure import line_scale, sample_line

T = {
    "de": {
        "module": "Mikroskopie", "title1": "Bildanalyse {n}", "titleN": "Bildanalyse {n}",
        "fig_img": "Aufnahme {n}{roi}.", "fig_img_roi": " mit den gemessenen Auswahlen",
        "fig_part": "Erkannte Partikel in {n} ({c} Partikel{{?umrisse|, Konturen türkis}}).",
        "fig_hist": "Grauwerthistogramm von {n}{thr}.", "fig_hist_thr": " mit Schwellenbereich ({m})",
        "fig_sizes": "Anzahlverteilung (Q0) des flächengleichen Kreisdurchmessers der Partikel in {n}{e}.",
        "fig_sizes_e": ", randkorrigiert nach Miles und Lantuéjoul",
        "fig_shape": "Zirkularität gegen Äquivalentdurchmesser der Partikel in {n}.",
        "fig_profile": "Grauwertprofil entlang der Linie {l} in {n}.",
        "fig_cmp": "Summenverteilung (Q0, nach Anzahl) des Äquivalentdurchmessers: {n}.",
        "tab_meas": "Messwerte der Auswahlen in {n}.", "tab_part": "Partikelanalyse von {n}.",
        "tab_cmp": "Partikelanalyse im Vergleich.",
        "data_part": "Partikel in {n}: Fläche, Umfang, Form, Feret, Lage, Intensität.",
        "data_prof": "Grauwertprofil entlang {l} in {n}.", "data_meas": "Messwerte der Auswahlen in {n}.",
        "h_quant": "Grösse", "h_val": "Wert",
        "rows": {"count": "Anzahl Partikel (vermessen)", "ncorr": "Anzahl randkorrigiert", "frac": "Flächenanteil",
                 "area": "Mittlere Fläche",
                 "ecd": "Äquivalentdurchmesser", "d": "D10 / D50 / D90 (Anzahl, Q0)",
                 "dv": "Dv10 / Dv50 / Dv90 (Volumen, Q3)", "circ": "Zirkularität",
                 "feret": "Feret-Durchmesser", "ar": "Seitenverhältnis", "sol": "Solidität",
                 "region": "Ausgewertete Fläche"},
        "meas_head": ["Auswahl", "Fläche", "Mittelwert", "Std.-Abw.", "Min", "Max"],
        "cmp_head": ["Bild", "n", "Flächenant. [\\%]", "ECD [{u}]", "D50 (Q0) [{u}]", "Zirk."],
        "fig_ovl": "Grössenverteilung der Partikel in {n}{{parts}} (relative Häufigkeit nach Anzahl, gestrichelt: $D_{{50}}$ (Q0)).",
        "tab_ovl": "Partikel in {n} und Vergleichsverteilung {c}.", "ovl_img": "Partikel (ECD)",
        "ovl_mean": "Mittelwert", "data_ovl": "Vergleichsverteilung {c}.",
        "methods": "Methodik", "results": "Ergebnisse",
        "comp": {                                       # Customise-Fenster: was eine Abbildung zeigen kann
            "g_ovl": "Überlagerungen", "g_data": "Daten", "g_mark": "Kennwerte", "g_key": "Kennzahlen in der Legende",
            "n_img": "Aufnahme", "n_part": "Erkannte Partikel", "n_hist": "Grauwerthistogramm", "n_sizes": "Grössenverteilung",
            "n_shape": "Form gegen Grösse", "n_ovl": "Vergleichsverteilung", "n_prof": "Grauwertprofil {l}",
            "n_cmp": "Summenverteilung im Vergleich", "n_cum": "Summenkurve (Q0, Q3)",
            "roi": "Auswahlen", "outl": "Partikelkonturen", "outl_c": "den Konturen der erkannten Partikel",
            "nums": "Partikelnummern", "nums_c": "den Partikelnummern", "bar": "Massstabsbalken",
            "grid": "Prüflinien der Korngrösse", "grid_c": "den Prüflinien der Korngrössenbestimmung",
            "plain": "Nur die Aufnahme", "hist": "Histogramm", "thr": "Schwellenbereich", "phases": "Phasenbereiche",
            "phases_c": "den Grauwertbereichen der Phasen", "k_thr": "Schwelle", "k_frac": "Flächenanteil", "k_n": "Anzahl Partikel",
            "k_len": "Länge der Linie", "y": "y-Achse", "x": "x-Achse", "log": "logarithmisch", "lin": "linear",
            "bars": "Balken", "weight": "Gewichtung", "w_q0": "Anzahl (Q0)", "w_q3": "Volumen (Q3)",
            "dist_q0": "Anzahlverteilung (Q0)", "dist_q3": "Volumenverteilung (Q3)", "quant": "D10 und D90",
            "quant_c": "den 10-\\%- und 90-\\%-Quantilen (gepunktet)", "quant_h": "Bei Volumen: Dv10 und Dv90",
            "mean": "Mittelwert", "mean_c": "dem Mittelwert (Q0)", "sd": "Standardabweichung als Band",
            "sd_c": "der Standardabweichung als Band", "sum": "Summenkurve", "sum_c": "der Summenkurve",
            "p_key": "Kennwerte", "p_sum": "Verteilung und Summe", "points": "Messpunkte", "y_mean": "Mittelwert des Formkennwerts",
            "y_mean_c": "dem Mittelwert des aufgetragenen Formkennwerts", "x_mean": "Mittlerer Äquivalentdurchmesser",
            "x_mean_c": "dem mittleren Äquivalentdurchmesser", "d50_c": "dem $D_{50}$ (Q0)", "curve": "Profil",
            "median": "Median", "median_c": "dem Median", "minmax": "Minimum und Maximum", "minmax_c": "Minimum und Maximum",
            "thr_c": "dem Schwellenbereich", "ovl_q": "$D_{10}$/$D_{90}$ der Partikel", "ovl_qc": "$D_{10}$/$D_{90}$ der Vergleichsverteilung",
            "ovl_m": "Mittelwert der Partikel", "ovl_mc": "Mittelwert der Vergleichsverteilung", "q_lbl": "D10/D90 der Partikel",
            "qc_lbl": "D10/D90 des Vergleichs", "m_lbl": "Mittelwert der Partikel", "mc_lbl": "Mittelwert des Vergleichs",
            "ovl_sum": "Summenkurven", "ovl_sum_c": "Summenkurven", "ratio": "D50 Partikel / Vergleich", "curves": "Summenkurven", "d50s": "D50 je Bild",
            "d50s_c": "den $D_{50}$-Werten", "vals": "Zahlenwerte", "d1090": "D10 und D90 je Bild",
            "d1090_c": "den $D_{10}$- und $D_{90}$-Werten", "cum_cap": "Summenverteilung des Äquivalentdurchmessers der Partikel in {n}{{parts}}.",
            "q0_c": "nach Anzahl (Q0)", "q3_c": "nach Volumen (Q3)", "q_d": "D-Werte",
        },
    },
    "en": {
        "module": "Microscopy", "title1": "Image analysis {n}", "titleN": "Image analysis {n}",
        "fig_img": "Micrograph {n}{roi}.", "fig_img_roi": " with the measured selections",
        "fig_part": "Detected particles in {n} ({c} particles{{?umrisse|, outlines in cyan}}).",
        "fig_hist": "Grey-value histogram of {n}{thr}.", "fig_hist_thr": " with threshold range ({m})",
        "fig_sizes": "Number distribution (Q0) of the equivalent circle diameter of the particles in {n}{e}.",
        "fig_sizes_e": ", edge-corrected after Miles and Lantuéjoul",
        "fig_shape": "Circularity versus equivalent diameter of the particles in {n}.",
        "fig_profile": "Grey-value profile along line {l} in {n}.",
        "fig_cmp": "Cumulative number distribution (Q0) of the equivalent diameter: {n}.",
        "tab_meas": "Measurements of the selections in {n}.", "tab_part": "Particle analysis of {n}.",
        "tab_cmp": "Particle analysis compared.",
        "data_part": "Particles in {n}: area, perimeter, shape, Feret, position, intensity.",
        "data_prof": "Grey-value profile along {l} in {n}.", "data_meas": "Measurements of the selections in {n}.",
        "h_quant": "Quantity", "h_val": "Value",
        "rows": {"count": "Number of particles (measured)", "ncorr": "Number, edge-corrected", "frac": "Area fraction",
                 "area": "Mean area",
                 "ecd": "Equivalent diameter", "d": "D10 / D50 / D90 (number, Q0)",
                 "dv": "Dv10 / Dv50 / Dv90 (volume, Q3)", "circ": "Circularity",
                 "feret": "Feret diameter", "ar": "Aspect ratio", "sol": "Solidity", "region": "Analysed area"},
        "meas_head": ["Selection", "Area", "Mean", "Std. dev.", "Min", "Max"],
        "cmp_head": ["Image", "n", "Area fr. [\\%]", "ECD [{u}]", "D50 (Q0) [{u}]", "Circ."],
        "fig_ovl": "Size distribution of the particles in {n}{{parts}} (relative frequency by number, dashed: $D_{{50}}$ (Q0)).",
        "tab_ovl": "Particles in {n} and comparison distribution {c}.", "ovl_img": "Particles (ECD)",
        "ovl_mean": "Mean", "data_ovl": "Comparison distribution {c}.",
        "methods": "Methods", "results": "Results",
        "comp": {
            "g_ovl": "Overlays", "g_data": "Data", "g_mark": "Characteristic values", "g_key": "Key figures in the legend",
            "n_img": "Micrograph", "n_part": "Detected particles", "n_hist": "Grey-value histogram", "n_sizes": "Size distribution",
            "n_shape": "Shape versus size", "n_ovl": "Comparison distribution", "n_prof": "Grey-value profile {l}",
            "n_cmp": "Cumulative distributions compared", "n_cum": "Cumulative curve (Q0, Q3)",
            "roi": "Selections", "outl": "Particle outlines", "outl_c": "the outlines of the detected particles",
            "nums": "Particle numbers", "nums_c": "the particle numbers", "bar": "Scale bar",
            "grid": "Grain-size test lines", "grid_c": "the test lines of the grain-size measurement",
            "plain": "Micrograph only", "hist": "Histogram", "thr": "Threshold range", "phases": "Phase ranges",
            "phases_c": "the grey-value ranges of the phases", "k_thr": "Threshold", "k_frac": "Area fraction", "k_n": "Number of particles",
            "k_len": "Line length", "y": "y axis", "x": "x axis", "log": "logarithmic", "lin": "linear",
            "bars": "Bars", "weight": "Weighting", "w_q0": "Number (Q0)", "w_q3": "Volume (Q3)",
            "dist_q0": "Number distribution (Q0)", "dist_q3": "Volume distribution (Q3)", "quant": "D10 and D90",
            "quant_c": "the 10\\,\\% and 90\\,\\% quantiles (dotted)", "quant_h": "By volume: Dv10 and Dv90",
            "mean": "Mean", "mean_c": "the mean (Q0)", "sd": "Standard deviation as band",
            "sd_c": "the standard deviation as a band", "sum": "Cumulative curve", "sum_c": "the cumulative curve",
            "p_key": "Characteristic values", "p_sum": "Distribution and cumulative", "points": "Data points", "y_mean": "Mean of the shape value",
            "y_mean_c": "the mean of the plotted shape value", "x_mean": "Mean equivalent diameter",
            "x_mean_c": "the mean equivalent diameter", "d50_c": "the $D_{50}$ (Q0)", "curve": "Profile",
            "median": "Median", "median_c": "the median", "minmax": "Minimum and maximum", "minmax_c": "minimum and maximum",
            "thr_c": "the threshold range", "ovl_q": "$D_{10}$/$D_{90}$ of the particles", "ovl_qc": "$D_{10}$/$D_{90}$ of the comparison",
            "ovl_m": "mean of the particles", "ovl_mc": "mean of the comparison", "q_lbl": "D10/D90 of the particles",
            "qc_lbl": "D10/D90 of the comparison", "m_lbl": "Mean of the particles", "mc_lbl": "Mean of the comparison",
            "ovl_sum": "Cumulative curves", "ovl_sum_c": "cumulative curves", "ratio": "D50 particles / comparison", "curves": "Cumulative curves", "d50s": "D50 per image",
            "d50s_c": "the $D_{50}$ values", "vals": "Values", "d1090": "D10 and D90 per image",
            "d1090_c": "the $D_{10}$ and $D_{90}$ values", "cum_cap": "Cumulative distribution of the equivalent diameter of the particles in {n}{{parts}}.",
            "q0_c": "by number (Q0)", "q3_c": "by volume (Q3)", "q_d": "D values",
        },
    },
}

PART_COLS = ["#", "Area", "Perim.", "Circ.", "ECD", "Feret", "FeretAngle", "MinFeret", "Major", "Minor", "Angle",
             "AR", "Round", "Solidity", "X", "Y", "BX", "BY", "Width", "Height", "Pixels", "Weight", "Mean", "StdDev",
             "Min", "Max", "IntDen"]


def _u(calib):
    return calib.unit if calib.calibrated else "px"


def _pm(m, s, nd, lang, unit=""):
    if m is None:
        return "--"
    out = num(m, nd, lang)
    if s is not None:
        out += r"\,$\pm$\," + num(s, nd, lang)
    return out + (r"\," + tex_escape(unit) if unit else "")


def _nd(v):
    """Sinnvolle Nachkommastellen fuer eine Laenge/Flaeche."""
    if v is None or v == 0:
        return 1
    a = abs(v)
    return 0 if a >= 100 else 1 if a >= 10 else 2 if a >= 1 else 3


def _fig(b, fig, id, caption, width="0.8", **kw):
    b.add_figure(fig, id, caption, width=width, dpi=150, **kw)


def _scale_text(a: Analysis, lang: str) -> str:
    """Woher der Massstab stammt (Satz fuer den Methodentext, ohne Mikroskop-Angaben, die nur der Nutzer kennt).
    Von Hand gesetzt: Messstrecke oder eingegebene Pixelgroesse (state["scale_origin"]); sonst die Datei (info["calib_meta"])."""
    de = lang == "de"
    c = a.calib
    if not c.calibrated:
        return ""
    u = tex_escape(c.unit)
    org = a.state.get("scale_origin") or {}
    src = org.get("src") or {}
    frm = str(org.get("from") or "")
    if a.state.get("calib"):
        if src.get("mode") == "line" and src.get("L") and src.get("N"):
            L, N = float(src["L"]), float(src["N"])
            t = (f"Der Massstab wurde im Bild bestimmt: eine Strecke von {num(N, 1, lang)}\\,Pixel entspricht {num(L, 4, lang)}\\,{u}."
                 if de else
                 f"The scale was determined in the image: a distance of {num(N, 1, lang)}\\,pixels corresponds to {num(L, 4, lang)}\\,{u}.")
        elif src.get("mode") == "px":
            t = ("Die Pixelgrösse wurde von Hand eingegeben." if de else "The pixel size was entered by hand.")
        else:
            t = ("Der Massstab wurde von Hand festgelegt." if de else "The scale was set by hand.")
        if frm.startswith("übertragen von"):
            who = tex_escape(frm[len("übertragen von"):].strip())
            t += (f" Übernommen von {who}." if de else f" Carried over from {who}.")
        elif frm.startswith("automatisch übernommen"):
            t += (" Von der zuletzt gesetzten Kalibrierung automatisch übernommen." if de else
                  " Taken over automatically from the last calibration set.")
        return t
    meta = a.orig.info.get("calib_meta") or {}
    k = meta.get("kind")
    if not k:
        return ""
    per = {"cm": "cm", "in": "Zoll" if de else "inch", "m": "m"}.get(meta.get("per"), "")
    xr, yr = meta.get("xres"), meta.get("yres")
    g = lambda x: f"{x:g}".replace(".", "," if de else ".")          # noqa: E731
    res = (g(xr) + (f" × {g(yr)}" if yr and yr != xr else "")) if xr else ""
    if k == "tiff-unit":
        return (f"Der Massstab stammt aus der TIFF-Datei (ImageJ-Beschreibung, {res}\\,Pixel je {tex_escape(str(meta.get('unit')))})."
                if de else f"The scale is taken from the TIFF file (ImageJ description, {res}\\,pixels per {tex_escape(str(meta.get('unit')))}).")
    if k == "tiff-res":
        return (f"Der Massstab stammt aus der Auflösung der TIFF-Datei ({res}\\,Pixel je {per})."
                if de else f"The scale is taken from the resolution stored in the TIFF file ({res}\\,pixels per {per}).")
    if k == "png-phys":
        return (f"Der Massstab stammt aus der PNG-Datei (pHYs, {res}\\,Pixel je Meter)."
                if de else f"The scale is taken from the PNG file (pHYs, {res}\\,pixels per metre).")
    return ""


def _frames_text(a: Analysis, lang: str) -> str:
    """Hinweis, wenn beim Lesen Ebenen eines Stapels ausgelassen wurden (andere Groesse, oder mehr als die Obergrenze)."""
    inf = a.orig.info
    out = []
    if inf.get("dropped_frames"):
        n = int(inf["dropped_frames"])
        out.append(f"{n} Ebene(n) mit abweichender Bildgrösse wurden nicht gelesen." if lang == "de"
                   else f"{n} frame(s) of a different image size were not read.")
    if inf.get("truncated_frames"):
        n = int(inf["truncated_frames"])
        out.append(f"Gelesen wurden nur die ersten {n} Ebenen." if lang == "de" else f"Only the first {n} frames were read.")
    return " ".join(out)


def _ref_scale(analyses: list, lang: str) -> tuple[str, list]:
    """Bezugseinheit fuer mehrere Bilder (die des ersten) und der Faktor je Bild (Laengen mal f, Flaechen mal f^2).
    Ein Bild ohne Massstab neben kalibrierten laesst sich nicht vergleichen: ValueError mit der Meldung."""
    cal = [a for a in analyses if a.calib.calibrated]
    if not cal:
        return "px", [1.0] * len(analyses)
    if len(cal) != len(analyses):
        names = ", ".join(a.name for a in analyses if not a.calib.calibrated)
        raise ValueError((f"Bilder mit und ohne Massstab lassen sich nicht in einem Vergleich zusammenfassen. Ohne Massstab: {names}."
                          if lang == "de" else
                          f"Images with and without a scale cannot be compared together. Without scale: {names}."))
    from .compare import CompareError, metres_per
    ref = analyses[0].calib.unit
    try:
        m0 = metres_per(ref)
        return ref, [metres_per(a.calib.unit) / m0 for a in analyses]
    except CompareError as e:
        raise ValueError(str(e)) from None


def _unique_names(items: list) -> list:
    """Gleiche Dateinamen bekommen ein Suffix (x.tif, x (2).tif): Berichtsschluessel, Quelldateien und der Neuaufbau bleiben eindeutig."""
    seen, out = set(), []
    for st, raw, state in items:
        nm, i = st.name, 2
        while nm in seen:
            p = Path(st.name)
            nm = f"{p.stem} ({i}){p.suffix}"
            i += 1
        seen.add(nm)
        out.append((replace(st, name=nm) if nm != st.name else st, raw, state))
    return out


def _uniq_key(seen: set, k: str) -> str:
    if k not in seen:
        seen.add(k)
        return k
    i = 2
    while f"{k}-{i}" in seen:
        i += 1
    seen.add(f"{k}-{i}")
    return f"{k}-{i}"


def _cal_text(calib) -> str:
    """Pixelgrösse als Text: quadratisch „0.25 µm/px“, sonst „0.25 × 0.3 µm/px“ (Breite × Höhe)."""
    if calib.square:
        return f"{calib.pw:g} {calib.unit}/px"
    return f"{calib.pw:g} × {calib.ph:g} {calib.unit}/px"


def _data_cite(b: Bundle, a: Analysis, raw_len: int, lang: str):
    st = a.orig
    key = f"data-{b.slug}"
    cal = _cal_text(a.calib) if a.calib.calibrated else ("unkalibriert" if lang == "de" else "uncalibrated")
    b.add_citation(key, "misc", title=tex_escape(a.name),
                   howpublished=("Bilddatei" if lang == "de" else "Image file"),
                   note=tex_escape(f"{st.width}×{st.height} px, {st.type_label()}, {cal}, {raw_len / 1024:.0f} KiB"))
    return key


def _thr_cite(b: Bundle, a: Analysis):
    thr = a.proc.thr
    if not thr or not thr.get("method"):
        return None
    key = TH.METHODS[thr["method"]][1]
    ref = dict(TH.REFERENCES[key])
    et = ref.pop("entry_type")
    if key in TH.UNVERIFIED:
        ref["note"] = "Angaben nicht verifiziert" if b.lang == "de" else "not verified"
    b.add_citation(key, et, **{k: tex_escape(v) if k not in ("pages", "doi") else v for k, v in ref.items()})
    return key


def _uses_ws(a: Analysis) -> bool:
    return any(s.get("op") == "watershed" for s in (a.state.get("pipeline") or []))


def _ws_cite(b: Bundle, a: Analysis):
    """Quellen der Wasserscheide (MI-01), wenn der Schritt im Protokoll ist."""
    if not _uses_ws(a):
        return None
    from . import watershed as WS
    for key in WS.REFS:
        ref = dict(WS.REFERENCES[key])
        et = ref.pop("entry_type")
        b.add_citation(key, et, **{k: tex_escape(v) if k not in ("pages", "doi") else v for k, v in ref.items()})
    return ",".join(WS.REFS)


def _overlay(a: Analysis) -> dict | None:
    """I-04: Vergleichsverteilung aus dem Arbeitsstand (nur mit Partikelanalyse und Längenkalibrierung)."""
    from . import compare as CMP
    c = a.state.get("compare")
    if not c or not a.part or not a.part["rows"] or not a.calib.calibrated or not c.get("values_m"):
        return None
    try:
        vals = CMP.in_unit(c, a.calib.unit)
    except CMP.CompareError:
        return None
    ecd = np.array([r["ECD"] for r in a.part["rows"]], dtype=float)
    w = np.array([r.get("Weight", 1.0) for r in a.part["rows"]], dtype=float)   # Randkorrektur wie in der Zusammenfassung
    return {"cmp": c, "vals": vals, "ecd": ecd, "w": w, "s_img": CMP.stats(ecd, w), "s_ds": CMP.stats(vals)}


def _ovl_cite(b: Bundle, c: dict, lang: str) -> str:
    p = c.get("producer") or {}
    key = "ds-" + slugify(str(c.get("share") or "datensatz"), 30)
    where = ", ".join(x for x in ("Folio Lab", p.get("env_name"), p.get("item_name")) if x)
    col = f"{c.get('name') or c.get('key')} [{c.get('unit') or '1'}]"
    b.add_citation(key, "misc", title=tex_escape(f"{'Datensatz' if lang == 'de' else 'Dataset'} {c.get('title') or c.get('share')}"),
                   howpublished=tex_escape(where), year=str(c.get("created") or "")[:4] or None,
                   note=tex_escape(f"{c.get('share')}, Version {c.get('version')}, "
                                   f"{'Spalte' if lang == 'de' else 'column'} {col}"))
    return key


# ----------------------------------------------------------------------------- Korngrösse und Phasenanteile
def _per_area_unit(a: Analysis) -> str:
    return "mm$^{-2}$" if a.calib.calibrated and a.grain and a.grain.get("planimetric", {}).get("NA_mm2") is not None else "px$^{-2}$"


def _grain_cites(b: Bundle, a: Analysis, inc: dict) -> dict:
    """Quellen für Korngrösse (E112) und Punktzählung (E562); die Datensätze tragen den Vermerk „nicht am Original geprüft“."""
    out = {}
    if not inc.get("citations", True):
        return out
    import labcite

    from . import grain as GR
    from . import uncertainty as UNC
    if a.grain:
        out["e112"] = labcite.to_bib(b, "astm-e112", GR.SOURCES["astm-e112"])
    if a.phases and a.phases.get("grid"):
        out["e562"] = labcite.to_bib(b, "astm-e562", UNC.SOURCES["astm-e562"])
    return out


def _gp_values(a: Analysis, lang: str) -> tuple[list, dict]:
    """(Werte, needs) für Korngrösse und Phasen."""
    de = lang == "de"
    u = _u(a.calib)
    vals, need = [], {}

    def add(k, lbl, ltx, txt, step):
        vals.append((k, lbl, ltx, txt))
        need[k] = [step]
    g = a.grain
    if g:
        it, pl = g.get("intercept"), g.get("planimetric")
        if it:
            add("grainP", "Schnittpunkte" if de else "Intercepts", num(it["P"], 0, lang), str(it["P"]), "korngroesse")
            add("grainL", "Länge der Prüflinien" if de else "Total test line length", num(it["L"], _nd(it["L"]), lang, u), "", "korngroesse")
            if it.get("lbar") is not None:
                add("grainLbar", "Mittlere Sehnenlänge" if de else "Mean lineal intercept", num(it["lbar"], _nd(it["lbar"]), lang, u),
                    f"{it['lbar']:.4g} {u}", "korngroesse")
            if it.get("G") is not None:
                add("grainG", "Korngrössenzahl G (Linienschnitt)" if de else "Grain size number G (intercept)", num(it["G"], 2, lang),
                    f"{it['G']:.2f}", "korngroesse")
        if pl:
            add("grainN", "Körner (innen + Rand/2)" if de else "Grains (inside + intercepted/2)", num(pl["N"], 1, lang), f"{pl['N']:.1f}", "korngroesse")
            if pl.get("NA") is not None:
                if pl.get("NA_mm2") is not None:
                    add("grainNA", "Körner je Fläche" if de else "Grains per area", num(pl["NA_mm2"], 0 if pl["NA_mm2"] >= 100 else 1, lang) + r"\,mm$^{-2}$",
                        f"{pl['NA_mm2']:.4g} mm^-2", "korngroesse")
                else:
                    add("grainNA", "Körner je Fläche" if de else "Grains per area", num(pl["NA"], 4, lang) + r"\,px$^{-2}$", f"{pl['NA']:.4g} px^-2", "korngroesse")
            if pl.get("G") is not None:
                add("grainGpl", "Korngrössenzahl G (Planimetrie)" if de else "Grain size number G (planimetric)", num(pl["G"], 2, lang),
                    f"{pl['G']:.2f}", "korngroesse")
    ph = a.phases
    if ph:
        for i, r in enumerate(ph["rows"], 1):
            add(f"phase{i}Frac", f"{r['name']}: " + ("Flächenanteil" if de else "area fraction"), num(r["fraction"], 2, lang, "%"),
                f"{r['fraction']:.2f} %", "phasen")
            if r.get("points"):
                add(f"phase{i}Points", f"{r['name']}: " + ("Punktanteil" if de else "point fraction"), num(r["points"]["fraction"], 1, lang, "%"),
                    f"{r['points']['fraction']:.1f} %", "phasen")
        add("phaseRest", "Rest (keiner Phase zugeordnet)" if de else "Rest (no phase)", num(ph["rest"]["fraction"], 2, lang, "%"),
            f"{ph['rest']['fraction']:.2f} %", "phasen")
    return vals, need


def _gp_tables(b: Bundle, a: Analysis, lang: str, n: str, cites: dict):
    de = lang == "de"
    u = _u(a.calib)
    ue = tex_escape(u)
    g = a.grain
    if g:
        tab = []
        it, pl = g.get("intercept"), g.get("planimetric")
        pat = {"grid": "Gitter" if de else "grid", "horizontal": "waagerecht" if de else "horizontal", "vertical": "senkrecht" if de else "vertical",
               "circles": "Kreise" if de else "circles"}[g["settings"]["pattern"]]
        bnd = (("Korngrenzen = Vordergrund" if de else "grain boundaries = foreground") if g["settings"]["boundary"] == "fg"
               else ("Körner = Vordergrund" if de else "grains = foreground"))
        tab.append(["Binärbild" if de else "Binary image", bnd])
        if it:
            tab.append(["Prüflinien" if de else "Test lines", f"{pat}, {num(it['n_lines'], 0, lang)}"])
            tab.append(["Schnittpunkte $P$" if de else "Intercepts $P$", num(it["P"], 0, lang)])
            tab.append(["Gesamtlänge $L$" if de else "Total length $L$", num(it["L"], _nd(it["L"]), lang) + r"\," + ue])
            if it.get("lbar") is not None:
                tab.append(["Mittlere Sehnenlänge $\\bar\\ell = L/P$" if de else "Mean lineal intercept $\\bar\\ell = L/P$",
                            num(it["lbar"], _nd(it["lbar"]), lang) + r"\," + ue])
            if it.get("G") is not None:
                tab.append(["$G$ (Linienschnitt)" if de else "$G$ (intercept)", num(it["G"], 2, lang)])
        if pl:
            tab.append(["Körner innen / am Rand" if de else "Grains inside / intercepted", f"{num(pl['N_in'], 0, lang)} / {num(pl['N_int'], 0, lang)}"])
            if pl.get("NA") is not None:
                tab.append(["$N_A$"] + [num(pl["NA_mm2"], 0 if pl["NA_mm2"] >= 100 else 1, lang) + r"\,mm$^{-2}$" if pl.get("NA_mm2") is not None
                                       else num(pl["NA"], 4, lang) + r"\,px$^{-2}$"])
            if pl.get("G") is not None:
                tab.append(["$G$ (Planimetrie)" if de else "$G$ (planimetric)", num(pl["G"], 2, lang)])
        note = ((r"$G$ nach den Gleichungen von ASTM E112 wie im Modul Werkstoffe; Konstanten nicht am Normtext geprüft. Ein Schnittpunkt "
                 r"ist ein zusammenhängender Lauf von Korngrenzpixeln entlang der Prüflinie; die Zählregeln der Norm für Linienenden "
                 r"und Dreifachpunkte sind nicht angewendet." if de else
                 r"$G$ from the equations of ASTM E112 as in the Werkstoffe module; constants not checked against the standard text. An "
                 r"intercept is a connected run of boundary pixels along the test line; the counting rules of the standard for line "
                 r"ends and triple points are not applied."))
        b.add_table("korngroesse", booktabs(["Grösse" if de else "Quantity", "Wert" if de else "Value"], tab, "lr"),
                    ("Korngrösse von " if de else "Grain size of ") + n + ".", notes=note, cites=[cites["e112"]] if "e112" in cites else None,
                    steps=["korngroesse"])
    ph = a.phases
    if ph:
        head = ["Phase" if de else "Phase", "Grauwerte" if de else "Grey values", "Flächenanteil [%]" if de else "Area fraction [%]"]
        pts = bool(ph.get("grid"))
        if pts:
            head.append("Punktanteil [%]" if de else "Point fraction [%]")
        rows = []
        for r in ph["rows"]:
            row = [tex_escape(r["name"]), f"{num(r['lo'], 0, lang)}--{num(r['hi'], 0, lang)}", num(r["fraction"], 2, lang)]
            if pts:
                p = r["points"]
                row.append(f"{num(p['fraction'], 1, lang)}\\,$\\pm$\\,{num(p['se'], 1, lang)}")
            rows.append(row)
        rest = ["Rest" if de else "Rest", "--", num(ph["rest"]["fraction"], 2, lang)]
        if pts:
            p = ph["rest"]["points"]
            rest.append(f"{num(p['fraction'], 1, lang)}\\,$\\pm$\\,{num(p['se'], 1, lang)}")
        rows.append(rest)
        note = ((f"Flächenanteil: Pixel im Grauwertbereich (erste passende Phase) an allen Pixeln der ausgewerteten Fläche. Punktanteil: Raster "
                 f"{ph['grid']['rows']}$\\times${ph['grid']['cols']}, {ph['grid_points']} Punkte, $\\pm$ binomischer Standardfehler." if de else
                 f"Area fraction: pixels in the grey-value range (first matching phase) over all pixels of the analysed area. Point fraction: "
                 f"{ph['grid']['rows']}$\\times${ph['grid']['cols']} grid, {ph['grid_points']} points, $\\pm$ binomial standard error.")
                if pts else
                ("Flächenanteil: Pixel im Grauwertbereich (erste passende Phase) an allen Pixeln der ausgewerteten Fläche." if de else
                 "Area fraction: pixels in the grey-value range (first matching phase) over all pixels of the analysed area."))
        b.add_table("phasen", booktabs(head, rows, "llr" + ("r" if pts else ""), small=True),
                    ("Phasenanteile von " if de else "Phase fractions of ") + n + ".", notes=note,
                    cites=[cites["e562"]] if "e562" in cites else None, steps=["phasen"])


def _gp_methods(a: Analysis, lang: str, have: set, v, cites: dict) -> list:
    de = lang == "de"
    m = []
    g = a.grain
    if g:
        s = g["settings"]
        c = f" \\cite{{{cites['e112']}}}" if "e112" in cites else ""
        bnd = ((("Die Korngrenzen sind im Binärbild Vordergrund" if de else "The grain boundaries are the foreground of the binary image")
                if s["boundary"] == "fg" else ("Die Körner sind im Binärbild Vordergrund" if de else "The grains are the foreground of the binary image")))
        txt = bnd + ". "
        if g.get("intercept"):
            pat = {"grid": ("ein Gitter aus waagerechten und senkrechten Linien", "a grid of horizontal and vertical lines"),
                   "horizontal": ("waagerechte Linien", "horizontal lines"), "vertical": ("senkrechte Linien", "vertical lines"),
                   "circles": (f"{s['circles']} konzentrische Prüfkreise", f"{s['circles']} concentric test circles")}[s["pattern"]]
            if de:
                txt += (f"Linienschnitt: {pat[0]} ({g['intercept']['n_lines']} Linien); jeder zusammenhängende Lauf von Korngrenzpixeln entlang der "
                        f"Linie zählt als ein Schnittpunkt, die mittlere Sehnenlänge ist die kalibrierte Gesamtlänge geteilt durch die Zahl der "
                        f"Schnittpunkte. Die Zählregeln der Norm für Linienenden, Tangenten und Dreifachpunkte wurden nicht angewendet. ")
            else:
                txt += (f"Line intercept method: {pat[1]} ({g['intercept']['n_lines']} lines); each connected run of boundary pixels along the line "
                        f"counts as one intercept, and the mean lineal intercept is the calibrated total length divided by the number of "
                        f"intercepts. The counting rules of the standard for line ends, tangents and triple points were not applied. ")
        if g.get("planimetric"):
            txt += ((f"Planimetrie: Körner, die den Rand des Zählrahmens berühren, zählen halb, die übrigen ganz; Gebiete unter {s['min_px']} Pixel "
                     f"werden nicht gezählt. " if de else
                     f"Planimetric method: grains touching the border of the counting frame count one half, the others one; regions below "
                     f"{s['min_px']} pixels are not counted. "))
        txt += (("Die Korngrössenzahl $G$ folgt aus den Gleichungen von ASTM E112" + c + "; die Konstanten stammen aus dem Modul Werkstoffe und "
                 "sind nicht am Normtext geprüft." if de else
                 "The grain size number $G$ follows from the equations of ASTM E112" + c + "; the constants are those of the Werkstoffe module "
                 "and were not checked against the standard text."))
        m.append(step_tag("korngroesse") + txt)
        if not a.calib.calibrated:
            m.append(step_tag("korngroesse") + ("Ohne Längenkalibrierung lässt sich keine Korngrössenzahl angeben." if de else
                                                 "Without a length calibration no grain size number can be given."))
    ph = a.phases
    if ph:
        c = f" \\cite{{{cites['e562']}}}" if "e562" in cites else ""
        names = ", ".join(f"{tex_escape(r['name'])} ({num(r['lo'], 0, lang)}--{num(r['hi'], 0, lang)})" for r in ph["rows"])
        if de:
            txt = (f"Phasenanteile: Grauwertbereiche des Bildes vor der Schwelle ({names}); bei Überlappung gilt die erste Phase, Pixel ausserhalb aller "
                   f"Bereiche bilden den Rest, die Anteile ergeben zusammen 100 \\%.")
            if ph.get("grid"):
                txt += (f" Zusätzlich wurde mit einem regelmässigen Raster von {ph['grid']['rows']}$\\times${ph['grid']['cols']} Punkten gezählt{c}; "
                        f"die Streuung ist der binomische Standardfehler.")
        else:
            txt = (f"Phase fractions: grey-value ranges of the image before thresholding ({names}); where ranges overlap the first phase counts, pixels "
                   f"outside all ranges form the rest, and the fractions add up to 100 \\%.")
            if ph.get("grid"):
                txt += (f" In addition, a regular grid of {ph['grid']['rows']}$\\times${ph['grid']['cols']} points was counted{c}; "
                        f"the scatter given is the binomial standard error.")
        m.append(step_tag("phasen") + txt)
    return m


def _gp_results(a: Analysis, lang: str, have: set, v) -> list:
    de = lang == "de"
    r = []
    if a.grain:
        parts = []
        if "grainG" in have:
            parts.append((f"nach dem Linienschnittverfahren eine mittlere Sehnenlänge von {v('grainLbar')} und die Korngrössenzahl $G$ = {v('grainG')}" if de else
                          f"by the intercept method a mean lineal intercept of {v('grainLbar')} and the grain size number $G$ = {v('grainG')}"))
        if "grainGpl" in have:
            parts.append((f"nach der Planimetrie {v('grainNA')} und $G$ = {v('grainGpl')}" if de else
                          f"by the planimetric method {v('grainNA')} and $G$ = {v('grainGpl')}"))
        if parts:
            r.append(("Für die Korngrösse ergibt sich " if de else "The grain size is ") + (" und " if de else " and ").join(parts) + ".")
    if a.phases:
        got = [f"{tex_escape(x['name'])} {v(f'phase{i}Frac')}" for i, x in enumerate(a.phases["rows"], 1) if f"phase{i}Frac" in have]
        if got:
            r.append(("Die Flächenanteile der Phasen betragen: " if de else "The area fractions of the phases are: ") + "; ".join(got)
                     + (f"; Rest {v('phaseRest')}." if "phaseRest" in have else "."))
    return r


# ----------------------------------------------------------------------------- Abbildungen zum Zusammenstellen
def _part(pid, label, group, off=True, caption="", steps=(), parent="", hint="", cites=()) -> dict:
    return {"id": pid, "label": label, "group": group, "off": off, "caption": caption, "steps": list(steps),
            "parent": parent, "hint": hint, "cites": list(cites)}


def _v(x, lang, nd=3) -> str:
    return C._fmt(round(float(x), nd), lang)


def _image_extras(a: Analysis) -> dict:
    """Was die Auswertung für die Aufnahme schon berechnet hat: Konturen, Partikelnummern, Prüflinien der Korngrösse."""
    from .measure import AREA_TYPES, full_mask, outline_rgba
    ext = {}
    if a.part:
        ext["umrisse"] = outline_rgba(a.part["labels"])
        rows = a.part["rows"]
        if rows and len(rows) <= 300:
            ext["nummern"] = [r["_px"] for r in rows]
    it = (a.grain or {}).get("intercept") or {}
    if it.get("lines"):
        x0, y0 = 0, 0
        region = (a.state.get("grain") or {}).get("region")
        if region and region.get("type") in AREA_TYPES:
            ys, xs = np.nonzero(full_mask(region, a.img.shape[:2]))
            x0, y0 = int(xs.min()), int(ys.min())
        ext["pruefraster"] = {"lines": it["lines"], "box": (x0, y0, a.grain["width_px"], a.grain["height_px"])}
    return ext


def _image_fig(rgb, calib, lang, ext: dict, drawn: set, rois, scalebar):
    """Aufnahme als Funktion. drawn: Teile, die diese Abbildung immer gezeichnet hat; der Rest kommt nur auf Wunsch."""
    kw = {"scalebar": scalebar, "rois": rois if "auswahl" in drawn else None,
          "overlay": ext.get("umrisse") if "umrisse" in drawn else None,
          "labels": ext.get("nummern") if "nummern" in drawn else None}
    extra = {k: v for k, v in {**ext, "auswahl": rois}.items() if k not in drawn and v is not None}

    def make(show=None, options=None):
        return C.fig_image(rgb, calib, lang, show=show, extra=extra, **kw)
    return make


def _image_parts(a: Analysis, lang: str, cites: dict, ext: dict, drawn: set, rois, scalebar) -> list:
    L, K = T[lang], T[lang]["comp"]
    out = []

    def add(pid, label, caption="", **kw):
        on = pid in drawn
        out.append(_part(pid, label, K["g_ovl"], off=not on, caption=caption if pid == "auswahl" or not on else "", **kw))
    if rois:
        add("auswahl", K["roi"], L["fig_img_roi"].split(" ", 2)[2])
    if "umrisse" in ext:
        add("umrisse", K["outl"], K["outl_c"])
    if "nummern" in ext:
        add("nummern", K["nums"], K["nums_c"])
    if "pruefraster" in ext:
        add("pruefraster", K["grid"], K["grid_c"], steps=["korngroesse"], cites=[cites["e112"]] if "e112" in cites else [])
    if C.scalebar_opts(scalebar) and a.calib.calibrated:
        out.append(_part("massstab", K["bar"], K["g_ovl"], off=False))
    return out


def _image_presets(parts: list, lang: str) -> list | None:
    ids = [p["id"] for p in parts]
    if not [i for i in ids if i != "massstab"]:
        return None
    return [{"id": "rein", "label": T[lang]["comp"]["plain"], "on": [i for i in ids if i == "massstab"]}]


def _hist_view(a: Analysis, lang: str, thr, method: str) -> tuple:
    """(Teile, Kennzahlen für die Legende, Optionen) des Histogramms."""
    L, K = T[lang], T[lang]["comp"]
    parts = [_part("verteilung", K["hist"], K["g_data"], off=False)]
    rows = []
    if thr and thr.get("lo") is not None:
        parts.append(_part("schwelle", K["thr"], K["g_mark"], off=False, steps=["schwelle"],
                           caption=L["fig_hist_thr"].format(m=tex_escape(method)).split(" ", 2)[2]))
        parts.append(_part("k.schwelle", K["k_thr"], K["g_key"], parent="schwelle", steps=["schwelle"]))
        rows.append(("k.schwelle", f"{K['k_thr']}: {_v(thr['lo'], lang, 1)}–{_v(thr['hi'], lang, 1)}"))
    if a.phases:
        parts.append(_part("phasen", K["phases"], K["g_mark"], caption=K["phases_c"], steps=["phasen"]))
    if a.part:
        parts.append(_part("k.anteil", K["k_frac"], K["g_key"], steps=["partikel"]))
        rows.append(("k.anteil", f"{K['k_frac']} = {_v(a.part['summary']['AreaFraction'], lang, 2)} %"))
    opts = [{"id": "y", "label": K["y"], "default": "log", "choices": [["log", K["log"]], ["lin", K["lin"]]]}]
    return parts, rows, opts


def _key_rows(summ: dict, lang: str) -> tuple:
    """Anzahl und Flächenanteil als Teile und Zeilen der Legende."""
    K = T[lang]["comp"]
    parts = [_part("k.n", K["k_n"], K["g_key"]), _part("k.anteil", K["k_frac"], K["g_key"])]
    n = f"n = {summ['Count']}"
    if summ.get("EdgeCorrection") == "miles-lantuejoul" and summ.get("CountCorrected") is not None:
        n += f" ({'randkorrigiert' if lang == 'de' else 'edge-corrected'} {_v(summ['CountCorrected'], lang, 1)})"
    return parts, [("k.n", n), ("k.anteil", f"{K['k_frac']} = {_v(summ['AreaFraction'], lang, 2)} %")]


def _sizes_view(summ: dict, lang: str, caption: str) -> tuple:
    """(Teile, Legendenzeilen, Optionen, Vorlagen, Bildunterschrift) der Grössenverteilung."""
    K = T[lang]["comp"]
    parts = [_part("balken", K["bars"], K["g_data"], off=False), _part("d50", "D50", K["g_mark"], off=False)]
    if summ.get("D10") is not None and summ.get("D90") is not None:
        parts.append(_part("quantile", K["quant"], K["g_mark"], caption=K["quant_c"], hint=K["quant_h"]))
    if summ.get("MeanECD") is not None:
        parts.append(_part("mittel", K["mean"], K["g_mark"], caption=K["mean_c"]))
        if summ.get("SDECD") is not None:
            parts.append(_part("streuung", K["sd"], K["g_mark"], caption=K["sd_c"], parent="mittel"))
    parts.append(_part("summe", K["sum"], K["g_data"], caption=K["sum_c"]))
    kp, rows = _key_rows(summ, lang)
    parts += kp
    opts = None
    if summ.get("Dv50") is not None:
        opts = [{"id": "gewicht", "label": K["weight"], "default": "q0", "choices": [["q0", K["w_q0"]], ["q3", K["w_q3"]]],
                 "words": {"q0": K["dist_q0"], "q3": K["dist_q3"]}}]
        caption = caption.replace(K["dist_q0"], "{opt:gewicht}", 1)
    presets = [{"id": "kennwerte", "label": K["p_key"], "on": ["balken", "d50", "quantile", "mittel", "streuung"]},
               {"id": "summe", "label": K["p_sum"], "on": ["balken", "d50", "summe"]}]
    return parts, rows, opts, presets, caption


def _shape_view(rows: list, summ: dict, lang: str, caption: str) -> tuple:
    """(Teile, Legendenzeilen, Optionen, Bildunterschrift) von Form gegen Grösse."""
    K = T[lang]["comp"]
    i = 1 if lang == "de" else 2
    have = [k for k, d in C.SHAPE_KEYS.items() if all(r.get(k) is not None for r in rows) and summ.get("Mean" + d[0]) is not None]
    parts = [_part("punkte", K["points"], K["g_data"], off=False)]
    if summ.get("MeanCirc") is not None:
        parts.append(_part("mittel.y", K["y_mean"], K["g_mark"], caption=K["y_mean_c"]))
        if all(summ.get("SD" + C.SHAPE_KEYS[k][0]) is not None for k in have):
            parts.append(_part("streuung.y", K["sd"], K["g_mark"], caption=K["sd_c"], parent="mittel.y"))
    if summ.get("MeanECD") is not None:
        parts.append(_part("mittel.x", K["x_mean"], K["g_mark"], caption=K["x_mean_c"]))
    if summ.get("D50") is not None:
        parts.append(_part("d50", "D50 (Q0)", K["g_mark"], caption=K["d50_c"], steps=["quantile"]))
    kp, lrows = _key_rows(summ, lang)
    parts += kp
    opts = None
    if len(have) > 1 and "Circ." in have:
        names = {k: C.SHAPE_KEYS[k][i] for k in have}
        opts = [{"id": "y", "label": K["y"], "default": "Circ.", "choices": [[k, names[k]] for k in have]}]
        caption = caption.replace(names["Circ."], "{opt:y}", 1)
    return parts, lrows, opts, caption


def _profile_view(m: dict, thr, u: str, lang: str) -> tuple:
    """(Teile, Legendenzeilen) eines Linienprofils aus den Messwerten derselben Linie."""
    K = T[lang]["comp"]
    parts = [_part("kurve", K["curve"], K["g_data"], off=False)]
    if m.get("Mean") is not None:
        parts.append(_part("mittel", K["mean"], K["g_mark"], caption=K["mean_c"].replace(" (Q0)", "")))
        if m.get("StdDev") is not None:
            parts.append(_part("streuung", K["sd"], K["g_mark"], caption=K["sd_c"], parent="mittel"))
    if m.get("Median") is not None:
        parts.append(_part("median", K["median"], K["g_mark"], caption=K["median_c"]))
    if m.get("Min") is not None and m.get("Max") is not None:
        parts.append(_part("minmax", K["minmax"], K["g_mark"], caption=K["minmax_c"]))
    if thr and thr.get("lo") is not None:
        parts.append(_part("schwelle", K["thr"], K["g_mark"], caption=K["thr_c"], steps=["schwelle"]))
    rows = []
    if m.get("Length") is not None:
        parts.append(_part("k.laenge", K["k_len"], K["g_key"]))
        rows.append(("k.laenge", f"{K['k_len']} = {_v(m['Length'], lang)} {u}"))
    return parts, rows


def _profile_fig(d, v, u, lang, m, thr, rows):
    def make(show=None, options=None):
        return C.fig_profile(d, v, u, lang, show=show, stats=m, thr=thr, legend_rows=rows)
    return make


def _overlay_parts(ov: dict, cites: dict, lang: str) -> tuple:
    """(Teile, Legendenzeilen) der Vergleichsverteilung; der Teil „vergleich“ bleibt, wie er war."""
    K = T[lang]["comp"]
    si, sd = ov["s_img"], ov["s_ds"]
    parts = [{"id": "vergleich", "label": _ovl_name(ov["cmp"]), "group": K["g_data"],
              "caption": ("Vergleichsverteilung " if lang == "de" else "comparison distribution ") + tex_escape(_ovl_name(ov["cmp"])),
              "cites": [cites["cmp"]] if "cmp" in cites else []}]
    if si.get("D10") is not None:
        parts.append(_part("quantile", K["q_lbl"], K["g_mark"], caption=K["ovl_q"]))
    if sd.get("D10") is not None:
        parts.append(_part("vergleich.quantile", K["qc_lbl"], K["g_mark"], caption=K["ovl_qc"], parent="vergleich"))
    if si.get("mean") is not None:
        parts.append(_part("mittel", K["m_lbl"], K["g_mark"], caption=K["ovl_m"]))
    if sd.get("mean") is not None:
        parts.append(_part("vergleich.mittel", K["mc_lbl"], K["g_mark"], caption=K["ovl_mc"], parent="vergleich"))
    parts.append(_part("summe", K["ovl_sum"], K["g_data"], caption=K["ovl_sum_c"]))
    rows = []
    r = _ovl_ratio(ov)
    if r is not None:
        parts.append(_part("k.ratio", K["ratio"], K["g_key"], parent="vergleich"))
        rows.append(("k.ratio", f"{K['ratio']} = {_v(r, lang, 2)}"))
    return parts, rows


def _base_values(a: Analysis, lang: str, ov: dict | None) -> tuple[list, dict]:
    """Die Grundwerte eines Bilds: (Schlüssel, Bezeichnung, LaTeX, Text) und die Schritte, die sie brauchen."""
    u = _u(a.calib)
    part = a.part
    summ = part["summary"] if part else {}
    vals = []
    if a.calib.calibrated:
        if a.calib.square:
            vals.append(("px", "Pixelgrösse" if lang == "de" else "Pixel size", num(a.calib.pw, 4, lang, f"{u}/px"), f"{a.calib.pw:g} {u}/px"))
        else:
            vals.append(("px", "Pixelgrösse (Breite × Höhe)" if lang == "de" else "Pixel size (width × height)",
                         num(a.calib.pw, 4, lang) + r"\,$\times$\," + num(a.calib.ph, 4, lang, f"{u}/px"), _cal_text(a.calib)))
    st = a.proc.stack
    vals.append(("imgW", "Bildbreite" if lang == "de" else "Image width", num(st.width * a.calib.pw, _nd(st.width * a.calib.pw), lang, u), ""))
    vals.append(("imgH", "Bildhöhe" if lang == "de" else "Image height", num(st.height * a.calib.ph, _nd(st.height * a.calib.ph), lang, u), ""))
    thr = a.proc.thr
    if thr:
        vals.append(("thr", "Schwelle" if lang == "de" else "Threshold", num(thr["lo"], 0, lang) + "--" + num(thr["hi"], 0, lang), f"{thr['lo']:.0f}–{thr['hi']:.0f}"))
        if thr.get("method"):
            vals.append(("thrMethod", "Schwellenmethode" if lang == "de" else "Threshold method", tex_escape(TH.METHODS[thr["method"]][0]), TH.METHODS[thr["method"]][0]))
    if part:
        nd = _nd(summ.get("MeanECD"))
        vals += [("n", "Anzahl Partikel" if lang == "de" else "Particle count", num(summ["Count"], 0, lang), str(summ["Count"])),
                 ("areaFrac", "Flächenanteil" if lang == "de" else "Area fraction", num(summ["AreaFraction"], 2, lang, "%"), f"{summ['AreaFraction']:.2f} %")]
        if summ["Count"]:
            vals += [("meanArea", "Mittlere Fläche" if lang == "de" else "Mean area", num(summ["AverageSize"], _nd(summ["AverageSize"]), lang, u + "²"), ""),
                     ("meanECD", "Mittlerer Äquivalentdurchmesser" if lang == "de" else "Mean equivalent diameter", num(summ["MeanECD"], nd, lang, u), f"{summ['MeanECD']:.{nd}f} {u}"),
                     ("sdECD", "Std.-Abw. Äquivalentdurchmesser" if lang == "de" else "SD of equivalent diameter", num(summ["SDECD"], nd, lang, u), ""),
                     ("meanCirc", "Mittlere Zirkularität" if lang == "de" else "Mean circularity", num(summ["MeanCirc"], 2, lang), f"{summ['MeanCirc']:.2f}"),
                     ("meanFeret", "Mittlerer Feret-Durchmesser" if lang == "de" else "Mean Feret diameter", num(summ["MeanFeret"], nd, lang, u), "")]
            if summ.get("D50") is not None:
                vals += [(k, f"{k} (Q0)", num(summ[k], nd, lang, u), f"{summ[k]:.{nd}f} {u}") for k in ("D10", "D50", "D90")]
            if summ.get("Dv50") is not None:
                vals += [(k, f"{k} (Q3)", num(summ[k], nd, lang, u), f"{summ[k]:.{nd}f} {u}") for k in ("Dv10", "Dv50", "Dv90")]
            if summ.get("EdgeCorrection") == "miles-lantuejoul":
                vals.append(("nCorr", "Anzahl randkorrigiert" if lang == "de" else "Number, edge-corrected",
                             num(summ["CountCorrected"], 1, lang), f"{summ['CountCorrected']:.1f}"))
    if ov:
        sd, cn = ov["s_ds"], ov["cmp"].get("name") or ""
        nd = _nd(sd.get("D50"))
        vals.append(("cmpN", f"{cn}: n", num(sd["n"], 0, lang), str(sd["n"])))
        vals += [(f"cmp{k}", f"{cn}: {k} (Q0)", num(sd[k], nd, lang, u), f"{sd[k]:.{nd}f} {u}") for k in ("D10", "D50", "D90")]
        vals += [(f"cmp{k}", f"{cn}: {k} (Q3)", num(sd[k], nd, lang, u), f"{sd[k]:.{nd}f} {u}") for k in ("Dv10", "Dv50", "Dv90")]
        r = _ovl_ratio(ov)
        if r is not None:
            vals.append(("cmpRatio", "D50 (Q0) Partikel / " + cn if lang == "de" else "D50 (Q0) particles / " + cn,
                         num(r, 2, lang), f"{r:.2f}"))
    for i, m in enumerate(a.measurements, 1):
        if m.get("Mean") is not None and m.get("Type") != "point":
            vals.append((f"roi{i}Mean", f"{m['Label']}: " + ("Mittelwert" if lang == "de" else "mean"), num(m["Mean"], 1, lang), f"{m['Mean']:.1f}"))
            if m.get("Area") is not None:
                vals.append((f"roi{i}Area", f"{m['Label']}: " + ("Fläche" if lang == "de" else "area"), num(m["Area"], _nd(m["Area"]), lang, u + "²"), ""))
            if m.get("Length") is not None:
                vals.append((f"roi{i}Length", f"{m['Label']}: " + ("Länge" if lang == "de" else "length"), num(m["Length"], 2, lang, u), ""))
            if m.get("AreaFraction") is not None:
                vals.append((f"roi{i}AreaFrac", f"{m['Label']}: " + ("Flächenanteil" if lang == "de" else "area fraction"),
                             num(m["AreaFraction"], 2, lang, "%"), f"{m['AreaFraction']:.2f} %"))
    need = {"thr": ["schwelle"], "thrMethod": ["schwelle"]}
    need.update({k: ["partikel"] for k in ("n", "areaFrac", "meanArea", "meanECD", "sdECD", "meanCirc", "meanFeret", "nCorr")})
    need.update({v[0]: ["partikel", "quantile"] for v in vals if v[0].startswith(("D10", "D50", "D90", "Dv", "cmp"))})
    return vals, need


def _particle_data(b: Bundle, rows: list, lang: str, piece: str, n: str, ue: str) -> None:
    """Die Partikeltabelle eines Bilds als Datenteil: im Bericht und für andere Module (Diagramme, Rechner) lesbar."""
    hdr = [c for c in PART_COLS if c in rows[0]]
    b.add_data_csv(piece, [_csv_col(c) for c in hdr], [[r.get(c) for c in hdr] for r in rows],
                   T[lang]["data_part"].format(n=n),
                   labels={"ECD": f"ECD [{ue}]", "Area": f"Fläche [{ue}$^2$]" if lang == "de" else f"Area [{ue}$^2$]",
                           "Circ": "Zirkularität" if lang == "de" else "Circularity",
                           "Feret": f"Feret [{ue}]", "Perim": f"Umfang [{ue}]" if lang == "de" else f"Perimeter [{ue}]",
                           "AR": "AR", "Solidity": "Solidity", "Mean": "Mittelwert" if lang == "de" else "Mean",
                           "Weight": "Gewicht (Randkorrektur)" if lang == "de" else "Weight (edge correction)",
                           "X": f"x [{ue}]", "Y": f"y [{ue}]"},
                   plot={"x": "ECD", "y": "Circ", "style": "marks"})


# IN-11: die Punkte hinter jeder Abbildung als Datensatz (CSV-Export, Diagramme). Achsentitel sind LaTeX. Aufnahmen und
# Überlagerungen auf dem Bild (bild, partikel, bild<i>) sind keine Diagramme; „form“ zeichnet die Spalten der Partikeltabelle.
def _cell(v):
    """Eine Zahl für die CSV; fehlend oder nicht endlich bleibt die Zelle leer."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def _columns(*cols) -> list:
    """Zeilen aus Spalten verschiedener Länge; fehlende Werte als leere Zellen."""
    cols = [[] if c is None else np.asarray(c, float).ravel() for c in cols]
    n = max((len(c) for c in cols), default=0)
    return [[_cell(c[i]) if i < len(c) else None for c in cols] for i in range(n)]


def _cum_pct(v, w):
    """Summenkurve wie in charts._cum: Werte aufsteigend, Summe der Gewichte in Prozent."""
    v, w = np.asarray(v, float), np.asarray(w, float)
    o = np.argsort(v, kind="stable")
    return v[o], np.cumsum(w[o]) / w.sum() * 100


def _lab_d(ue: str, lang: str) -> str:
    return ("Äquivalentdurchmesser" if lang == "de" else "Equivalent circle diameter") + f" [{ue}]"


def _lab_cum(q: str, lang: str) -> str:
    return ("Summenhäufigkeit " if lang == "de" else "Cumulative frequency ") + q + r" [\%]"


def _hist_data(b: Bundle, hv, n: str, lang: str) -> None:
    """fig_hist: Pixel je Grauwertklasse (256 Klassen über den Bereich der Werte, wie gezeichnet)."""
    de = lang == "de"
    v = np.asarray(hv, float)
    v = v[np.isfinite(v)].ravel()
    if v.size < 2:
        return
    cnt, edges = np.histogram(v, bins=256)
    b.add_data_csv("histogramm-daten", ["grey", "pixels", "grey_lo", "grey_hi"],
                   _columns((edges[:-1] + edges[1:]) / 2, cnt, edges[:-1], edges[1:]),
                   (f"Grauwerthistogramm von {n}: Pixel je Klasse (256 Klassen; Mitte, Unter- und Obergrenze)." if de else
                    f"Grey-value histogram of {n}: pixels per class (256 classes; centre, lower and upper limit)."),
                   labels={"grey": "Grauwert" if de else "Grey value", "pixels": "Pixel" if de else "Pixels",
                           "grey_lo": "Klassenuntergrenze" if de else "Lower class limit",
                           "grey_hi": "Klassenobergrenze" if de else "Upper class limit"},
                   plot={"x": "grey", "y": "pixels"})


def _sizes_data(b: Bundle, rows: list, summ: dict, n: str, ue: str, lang: str) -> None:
    """fig_sizes: die Balken (Anzahl Q0, mit Q3 auch Volumenanteil) und die Summenkurven je Partikel."""
    de = lang == "de"
    v = np.array([r["ECD"] for r in rows], dtype=float)
    w = C._weights(rows)
    corr = not np.allclose(w, 1.0)
    bins = max(5, min(40, int(math.sqrt(v.size)) * 2))
    cnt, edges = np.histogram(v, bins=bins, weights=w)
    vol = summ.get("Dv50") is not None
    head, cols = ["d_mid", "count"], [(edges[:-1] + edges[1:]) / 2, cnt]
    labels = {"d_mid": _lab_d(ue, lang),
              "count": ("Anzahl" if de else "Count") + ((" (randkorrigiert)" if de else " (edge-corrected)") if corr else "")}
    if vol:
        wv = w * v ** 3
        head.append("vol_pct")
        cols.append(np.histogram(v, bins=edges, weights=wv * 100.0 / wv.sum())[0])
        labels["vol_pct"] = r"Volumenanteil [\%]" if de else r"Volume fraction [\%]"
    xs, q0 = _cum_pct(v, w)
    head += ["d_lo", "d_hi", "d_sorted", "Q0_pct"]
    cols += [edges[:-1], edges[1:], xs, q0]
    labels.update({"d_lo": ("Klassenuntergrenze" if de else "Lower class limit") + f" [{ue}]",
                   "d_hi": ("Klassenobergrenze" if de else "Upper class limit") + f" [{ue}]",
                   "d_sorted": _lab_d(ue, lang), "Q0_pct": _lab_cum("Q0", lang)})
    if vol:
        head.append("Q3_pct")
        cols.append(_cum_pct(v, w * v ** 3)[1])
        labels["Q3_pct"] = _lab_cum("Q3", lang)
    b.add_data_csv("groessen-daten", head, _columns(*cols),
                   (f"Grössenverteilung von {n}: Klassenmitte und Anzahl je Klasse"
                    + (", Volumenanteil (Q3)" if vol else "") + "; dazu die Summenkurve" + ("n Q0 und Q3" if vol else " Q0")
                    + " je Partikel (d\\_sorted aufsteigend)." if de else
                    f"Size distribution of {n}: class centre and count per class"
                    + (", volume fraction (Q3)" if vol else "") + "; with the cumulative curve" + ("s Q0 and Q3" if vol else " Q0")
                    + " per particle (d\\_sorted ascending)."),
                   labels=labels, plot={"x": "d_mid", "y": "count", "style": "marks"})


def _overlay_data(b: Bundle, ov: dict, n: str, ue: str, lang: str) -> None:
    """fig_sizes_overlay: relative Häufigkeit beider Verteilungen in den gemeinsamen Klassen und ihre Summenkurven."""
    de = lang == "de"
    a, d = np.asarray(ov["ecd"], float), np.asarray(ov["vals"], float)
    if not a.size or not d.size:
        return
    wa = np.ones_like(a) if ov.get("w") is None else np.asarray(ov["w"], float)
    wd = np.ones_like(d)
    edges = C.overlay_bins(a, d)
    pa = np.histogram(a, bins=edges, weights=wa * 100.0 / wa.sum())[0]
    pd = np.histogram(d, bins=edges, weights=wd * 100.0 / wd.sum())[0]
    xa, qa = _cum_pct(a, wa)
    xd, qd = _cum_pct(d, wd)
    rel = r"Relative Häufigkeit [\%]" if de else r"Relative frequency [\%]"
    lab_x = ("Äquivalentdurchmesser / Länge" if de else "Equivalent diameter / length") + f" [{ue}]"
    head = ["d_mid", "particles_pct", "comparison_pct", "d_lo", "d_hi", "d_particles", "Q0_particles_pct",
            "d_comparison", "Q0_comparison_pct"]
    c = tex_escape(_ovl_name(ov["cmp"]))
    b.add_data_csv("vergleichsverteilung-daten", head,
                   _columns((edges[:-1] + edges[1:]) / 2, pa, pd, edges[:-1], edges[1:], xa, qa, xd, qd),
                   (f"Partikel von {n} und Vergleichsverteilung {c}: relative Häufigkeit (Anzahl) in gemeinsamen Klassen "
                    "und die Summenkurven Q0 je Wert." if de else
                    f"Particles of {n} and comparison distribution {c}: relative frequency (number) in common classes and "
                    "the cumulative curves Q0 per value."),
                   labels={"d_mid": lab_x, "particles_pct": rel, "comparison_pct": rel,
                           "d_lo": ("Klassenuntergrenze" if de else "Lower class limit") + f" [{ue}]",
                           "d_hi": ("Klassenobergrenze" if de else "Upper class limit") + f" [{ue}]",
                           "d_particles": lab_x, "Q0_particles_pct": _lab_cum("Q0", lang),
                           "d_comparison": lab_x, "Q0_comparison_pct": _lab_cum("Q0", lang)},
                   plot={"x": "d_mid", "y": "particles_pct", "style": "marks"})


def _compare_data(b: Bundle, series: list, ue: str, lang: str) -> None:
    """fig_compare: die Summenkurve Q0 jedes Bilds, je Bild eigene Spalten (in der Einheit des Vergleichs)."""
    de = lang == "de"
    head, cols, labels, names = [], [], {}, []
    for i, s in enumerate(series, 1):
        v = np.asarray(s[1], float)
        w = np.ones_like(v) if len(s) < 3 or s[2] is None else np.asarray(s[2], float)
        x, q = _cum_pct(v, w) if v.size else (v, v)
        head += [f"d_{i}", f"Q0_pct_{i}"]
        cols += [x, q]
        labels.update({f"d_{i}": _lab_d(ue, lang), f"Q0_pct_{i}": _lab_cum("Q0", lang)})
        names.append(f"{i} = {tex_escape(s[0])}")
    b.add_data_csv("vergleich-daten", head, _columns(*cols),
                   ("Summenverteilungen Q0 des Äquivalentdurchmessers im Vergleich, je Bild eigene Spalten; " if de else
                    "Cumulative distributions Q0 of the equivalent diameter compared, columns per image; ") + "; ".join(names) + ".",
                   labels=labels, plot={"x": "d_1", "y": "Q0_pct_1"})


def _single(b: Bundle, a: Analysis, raw_len: int, lang: str, inc: dict):
    L = T[lang]
    n = tex_escape(a.name)
    u = _u(a.calib)
    ue = tex_escape(u)
    cites = {}
    ov = _overlay(a)
    if ov and inc.get("citations", True):
        cites["cmp"] = _ovl_cite(b, ov["cmp"], lang)
    if inc.get("citations", True):
        cites["data"] = _data_cite(b, a, raw_len, lang)
        k = _thr_cite(b, a)
        if k:
            cites["thr"] = k
        k = _ws_cite(b, a)
        if k:
            cites["ws"] = k
        if a.part is not None:
            from .measure import QUANTILE_REF
            qk, qref = QUANTILE_REF
            qref = dict(qref)
            et = qref.pop("entry_type")
            b.add_citation(qk, et, **{k2: tex_escape(v) if k2 != "pages" else v for k2, v in qref.items()})
            cites["q"] = qk
    cites.update(_grain_cites(b, a, inc))
    part = a.part
    rows = part["rows"] if part else []
    summ = part["summary"] if part else {}

    if inc.get("figures", True):
        disp = a.state.get("display") or {}
        if a.kind == "binary":
            disp = display_for_pre(a)
            base = a.intensity
            kind = "gray" if base.ndim == 2 else "rgb"
        else:
            base, kind = a.img, a.kind
        rgb = C.render(base, kind, disp)
        area_rois = [r for r in (a.state.get("rois") or [])]
        sb = a.state.get("scalebar")
        K = L["comp"]
        ext = _image_extras(a)
        drawn = {"auswahl"}
        ip = _image_parts(a, lang, cites, ext, drawn, area_rois, sb)
        _fig(b, _image_fig(rgb, a.calib, lang, ext, drawn, area_rois, sb),
             "bild", L["fig_img"].format(n=n, roi="{parts}"), steps=[], parts=ip, presets=_image_presets(ip, lang),
             name=K["n_img"])
        if part:
            drawn = {"umrisse", "nummern"}
            ip = _image_parts(a, lang, cites, ext, drawn, area_rois, sb)
            _fig(b, _image_fig(rgb, a.calib, lang, ext, drawn, area_rois, sb),
                 "partikel", L["fig_part"].format(n=n, c=len(rows)), steps=["partikel", "schwelle", "wasserscheide"],
                 parts=ip, name=K["n_part"])
        hv = a.intensity
        if hv.ndim == 2:
            thr = a.proc.thr
            m = TH.METHODS.get(thr.get("method"), ("manuell" if lang == "de" else "manual",))[0] if thr else ""
            hparts, hrows, hopts = _hist_view(a, lang, thr, m)
            hphases = a.phases["rows"] if a.phases else None

            def draw_hist(show=None, options=None):
                return C.fig_hist(hv, lang, thr, show=show, options=options, phases=hphases, rows=hrows)
            _fig(b, draw_hist, "histogramm", L["fig_hist"].format(n=n, thr="{parts}"), "0.75", steps=[],
                 parts=hparts, options=hopts, name=K["n_hist"])
            if inc.get("data", True):
                _hist_data(b, hv, n, lang)
        if len(rows) >= 3:
            ecorr = summ.get("EdgeCorrection") == "miles-lantuejoul"
            sparts, srows, sopts, spresets, scap = _sizes_view(summ, lang, L["fig_sizes"].format(n=n, e=L["fig_sizes_e"] if ecorr else ""))

            def draw_sizes(show=None, options=None):
                return C.fig_sizes(rows, u, lang, show=show, options=options, stats=summ, legend_rows=srows)
            _fig(b, draw_sizes, "groessen", scap, "0.75", steps=["partikel", "quantile"], parts=sparts,
                 parts_lead=", mit" if lang == "de" else ", with", options=sopts, presets=spresets, name=K["n_sizes"])
            if inc.get("data", True):
                _sizes_data(b, rows, summ, n, ue, lang)
            fparts, frows, fopts, fcap = _shape_view(rows, summ, lang, L["fig_shape"].format(n=n))

            def draw_shape(show=None, options=None):
                return C.fig_shape(rows, u, lang, show=show, options=options, stats=summ, legend_rows=frows)
            _fig(b, draw_shape, "form", fcap, "0.75", steps=["partikel"], parts=fparts,
                 parts_lead=", mit" if lang == "de" else ", with", options=fopts, name=K["n_shape"])
            if summ.get("D50") is not None:
                def draw_cum(show=None, options=None):
                    return C.fig_cumulative(rows, u, lang, show=show, stats=summ)
                cum = [_part("q0", K["w_q0"], K["g_data"], off=False, caption=K["q0_c"]),
                       _part("q0.d", K["q_d"] + " (Q0)", K["g_mark"], off=False, parent="q0"),
                       _part("q3", K["w_q3"], K["g_data"], caption=K["q3_c"]),
                       _part("q3.d", K["q_d"] + " (Q3)", K["g_mark"], parent="q3")]
                b.add_panel(draw_cum, "summenkurve", K["n_cum"], K["cum_cap"].format(n=n), parts=cum,
                            steps=["partikel", "quantile"], parts_lead="", spread=True)
        if ov:
            cname = ov["cmp"].get("name") or ov["cmp"].get("key")
            oparts, orows = _overlay_parts(ov, cites, lang)

            def draw_overlay(show=None, options=None):
                return C.fig_sizes_overlay(ov["ecd"], ov["vals"], u, lang, (("Partikel" if lang == "de" else "Particles"), f"{cname}"),
                                           weights=ov["w"], show=show, stats=(ov["s_img"], ov["s_ds"]), legend_rows=orows)
            b.add_figure(draw_overlay, "vergleichsverteilung", L["fig_ovl"].format(n=n), width="0.8", dpi=150,
                         steps=["partikel", "quantile"], parts_lead="und" if lang == "de" else "and",
                         parts=oparts, name=K["n_ovl"])
            if inc.get("data", True):
                _overlay_data(b, ov, n, ue, lang)
        lines = [(j, r) for j, r in enumerate(a.state.get("rois") or []) if r.get("type") == "line"][:3]
        for i, (j, r) in enumerate(lines, 1):
            d, v = sample_line(a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], int(r.get("width") or 1))
            d = d * line_scale(a.calib, r["x2"] - r["x1"], r["y2"] - r["y1"])
            mrow = a.measurements[j] if j < len(a.measurements) else {}
            pparts, prows = _profile_view(mrow, a.proc.thr, u, lang)
            _fig(b, _profile_fig(d, v, u, lang, mrow, a.proc.thr, prows), f"profil{i}",
                 L["fig_profile"].format(n=n, l=tex_escape(r.get("name") or str(i))), "0.75", steps=[], parts=pparts,
                 parts_lead=", mit" if lang == "de" else ", with", name=K["n_prof"].format(l=r.get("name") or str(i)))

    if inc.get("tables", True):
        if a.measurements:
            head = list(L["meas_head"])
            head[1] += f" [{u}²]"
            with_frac = any(m.get("AreaFraction") is not None for m in a.measurements)
            if with_frac:
                head.append("Flächenant. [%]" if lang == "de" else "Area fr. [%]")
            body = []
            for m in a.measurements:
                if m.get("Type") == "point":
                    continue
                area = m.get("Area")
                label = tex_escape(m["Label"])
                if m.get("Length") is not None:
                    label += f" ({'Linie' if lang == 'de' else 'line'}, {num(m['Length'], 2, lang)}\\,{ue})"
                row = [label, num(area, _nd(area), lang) if area is not None else "--",
                       num(m.get("Mean"), 1, lang), num(m.get("StdDev"), 1, lang), num(m.get("Min"), 0, lang),
                       num(m.get("Max"), 0, lang)]
                if with_frac:
                    row.append(num(m["AreaFraction"], 2, lang) if m.get("AreaFraction") is not None else "--")
                body.append(row)
            if body:
                b.add_table("messungen", booktabs(head, body, "lrrrrr" + ("r" if with_frac else ""), small=True), L["tab_meas"].format(n=n), steps=[])
        if part:
            R = L["rows"]
            nd = _nd(summ.get("MeanECD"))
            ndA = _nd(summ.get("AverageSize"))
            ecorr = summ.get("EdgeCorrection") == "miles-lantuejoul"
            tab = [[R["count"], num(summ["Count"], 0, lang)]]
            if ecorr and summ.get("CountCorrected") is not None:
                tab.append([R["ncorr"], num(summ["CountCorrected"], 1, lang)])
            tab += [[R["region"], num(summ["RegionArea"], _nd(summ["RegionArea"]), lang) + r"\," + tex_escape(u + "²")],
                    [R["frac"], num(summ["AreaFraction"], 2, lang) + r"\,\%"],
                    [R["area"], _pm(summ.get("AverageSize"), summ.get("SDSize"), ndA, lang, u + "²")],
                    [R["ecd"], _pm(summ.get("MeanECD"), summ.get("SDECD"), nd, lang, u)]]
            if summ.get("D50") is not None:
                tab.append([R["d"], " / ".join(num(summ[k], nd, lang) for k in ("D10", "D50", "D90")) + r"\," + ue])
            if summ.get("Dv50") is not None:
                tab.append([R["dv"], " / ".join(num(summ[k], nd, lang) for k in ("Dv10", "Dv50", "Dv90")) + r"\," + ue])
            tab += [[R["circ"], _pm(summ.get("MeanCirc"), summ.get("SDCirc"), 2, lang)],
                    [R["feret"], _pm(summ.get("MeanFeret"), summ.get("SDFeret"), nd, lang, u)],
                    [R["ar"], _pm(summ.get("MeanAR"), summ.get("SDAR"), 2, lang)],
                    [R["sol"], _pm(summ.get("MeanSolidity"), summ.get("SDSolidity"), 2, lang)]]
            if lang == "de":
                note = (r"Mittelwert $\pm$ Standardabweichung; ECD: Durchmesser des flächengleichen Kreises. "
                        r"Q0: nach Anzahl gewichtet; Q3: nach Volumen gewichtet (ECD$^3$, Kugeln angenommen). "
                        r"Flächenanteil aus allen Partikeln einschliesslich der am Rand.")
                if ecorr:
                    note += (r" Mittelwerte, Standardabweichungen und D-Werte randkorrigiert: Partikel am Rand der "
                             r"Auswertungsfläche nicht vermessen, die übrigen nach Miles und Lantuéjoul gewichtet.")
            else:
                note = (r"Mean $\pm$ standard deviation; ECD: diameter of the circle of equal area. "
                        r"Q0: weighted by number; Q3: weighted by volume (ECD$^3$, spheres assumed). "
                        r"Area fraction from all particles including those at the border.")
                if ecorr:
                    note += (r" Means, standard deviations and D values edge-corrected: particles at the border of the "
                             r"analysed area not measured, the others weighted after Miles and Lantuéjoul.")
            b.add_table("partikel", booktabs([L["h_quant"], L["h_val"]], tab, "lr"), L["tab_part"].format(n=n), notes=note,
                        steps=["partikel", "quantile", "schwelle", "wasserscheide"])
        if ov:
            si, sd = ov["s_img"], ov["s_ds"]
            nd = _nd(si.get("D50"))
            tab = [["n", num(si["n"], 0, lang), num(sd["n"], 0, lang)]]
            tab += [[f"{k} (Q0)", num(si[k], nd, lang) + r"\," + ue, num(sd[k], nd, lang) + r"\," + ue] for k in ("D10", "D50", "D90")]
            tab += [[f"{k} (Q3)", num(si[k], nd, lang) + r"\," + ue, num(sd[k], nd, lang) + r"\," + ue] for k in ("Dv10", "Dv50", "Dv90")]
            tab.append([L["ovl_mean"] + " (Q0)", _pm(si["mean"], si["sd"], nd, lang, u), _pm(sd["mean"], sd["sd"], nd, lang, u)])
            b.add_table("vergleichsverteilung", booktabs([L["h_quant"], L["ovl_img"], tex_escape(ov["cmp"].get("name") or "")], tab, "lrr"),
                        L["tab_ovl"].format(n=n, c=tex_escape(_ovl_name(ov["cmp"]))),
                        cites=[cites["cmp"]] if "cmp" in cites else None, steps=["partikel", "quantile"],
                        notes=(r"Beide Spalten gleich berechnet: jeder Datensatzwert gilt als ein Teilchen; Q0 nach Anzahl, "
                               r"Q3 nach Volumen ($d^3$) gewichtet. Kennwerte einer Laserbeugungsverteilung (meist Q3) sind "
                               r"keine Einzelwerte und so nicht vergleichbar." if lang == "de" else
                               r"Both columns computed alike: each dataset value counts as one particle; Q0 weighted by "
                               r"number, Q3 by volume ($d^3$). Parameters of a laser-diffraction distribution (usually Q3) "
                               r"are not individual values and cannot be compared this way."))

    if inc.get("tables", True):
        _gp_tables(b, a, lang, n, cites)

    if inc.get("values", True):
        gv, gneed = _gp_values(a, lang)
        if gv:
            b.add_values([(k, tex_escape(lbl), ltx, txt) for k, lbl, ltx, txt in gv], needs=gneed)
        vals, need = _base_values(a, lang, ov)
        b.add_values([(k, tex_escape(lbl), ltx, txt) for k, lbl, ltx, txt in vals], needs=need)
        VC.single(b, a, lang, ov)                       # Gruppen, Gleichungen und alle weiteren Zahlen der Abbildungen

    if inc.get("data", True):
        if rows:
            _particle_data(b, rows, lang, "partikel", n, ue)
        if ov:
            b.add_data_csv("vergleichsverteilung", ["d"], [[float(x)] for x in ov["vals"]],
                           L["data_ovl"].format(c=tex_escape(_ovl_name(ov["cmp"]))),
                           labels={"d": f"{tex_escape(ov['cmp'].get('name') or 'd')} [{ue}]"})
        for i, r in enumerate([r for r in (a.state.get("rois") or []) if r.get("type") == "line"][:3], 1):
            d, v = sample_line(a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], int(r.get("width") or 1))
            d = d * line_scale(a.calib, r["x2"] - r["x1"], r["y2"] - r["y1"])
            b.add_data_csv(f"profil{i}", ["d", "value"], [[float(x), float(y)] for x, y in zip(d, v)],
                           L["data_prof"].format(n=n, l=tex_escape(r.get("name") or str(i))),
                           labels={"d": ("Abstand" if lang == "de" else "Distance") + f" [{ue}]",
                                   "value": "Grauwert" if lang == "de" else "Grey value"},
                           plot={"x": "d", "y": "value"})

    uo, eq_text = None, ""
    if inc.get("values", True) and a.part is not None:
        from . import uncertainty as UNC
        unc = UNC.evaluate_all(a, lang) if a.state.get("unc") else None
        if unc:                                         # Messunsicherheit: Werte ±, Budgettabellen, Methodentext
            at = b.added_mark()
            uo = UNC.to_report(b, a, lang, unc)
            b.needs_since(at, ["unsicherheit"])
            VC.tag_extra(b, lang)
            VC.tag_unc(b, lang, (uo or {}).get("results", {}).values(), "unc-")
        if a.state.get("equations"):                    # eigene Gleichungen (mit fortgepflanzter Unsicherheit)
            from labcalc import formulas as Fm
            _v, eqs = UNC.evaluate_equations(a, unc, a.state["equations"], lang)
            if eqs:
                mark = b.added_mark()
                eq_out = Fm.to_report(b, eqs, lang, cite_prefix="eq")
                eq_text = eq_out.get("latex", "")
                for it in b.items[mark[0]:]:            # Tabelle, Budgets und Werte brauchen den Gleichungsblock
                    if it.get("kind") == "table":
                        it["needs"] = {"steps": ["gleichungen"]}
                b.needs_since(mark, ["gleichungen"])
                VC.tag_extra(b, lang, eqs, eq_out.get("values"), _v)

    if inc.get("text", True):
        _texts(b, a, lang, cites, uo, eq_text)


def _csv_col(c):
    return {"#": "id", "Perim.": "Perim", "Circ.": "Circ"}.get(c, c)


def _ovl_name(c: dict) -> str:
    """,,Spalte`` aus ,,Datensatz`` (Version n) – für Bildunterschriften (vor tex_escape)."""
    return f"{c.get('name') or c.get('key')} ({c.get('title') or c.get('share')}, v{c.get('version')})"


def _ovl_ratio(ov: dict):
    from . import compare as CMP
    return CMP.ratio(ov["s_img"].get("D50"), ov["s_ds"].get("D50"))


def _texts(b: Bundle, a: Analysis, lang: str, cites: dict, uo: dict | None = None, eq_text: str = ""):
    s = b.slug
    v = lambda k: f"\\labval{{{s}}}{{{k}}}"  # noqa: E731
    have = {x["key"] for x in b.values}
    st = a.orig
    de = lang == "de"
    c_data = f" \\cite{{{cites['data']}}}" if "data" in cites else ""
    c_thr = f" \\cite{{{cites['thr']}}}" if "thr" in cites else ""
    steps = a.proc.steps
    m = []
    if de:
        m.append(f"Ausgewertet wurde die Aufnahme {tex_escape(a.name)}{c_data} ({st.width}\\,$\\times$\\,{st.height} Pixel, {tex_escape(st.type_label())}"
                 + (f", Pixelgrösse {v('px')}" if "px" in have else ", ohne Längenkalibrierung") + ").")
        if steps:
            m.append("Die Bearbeitung umfasste in dieser Reihenfolge: " + "; ".join(tex_escape(x) for x in steps) + ".")
        if a.proc.thr and a.proc.thr.get("method"):
            m.append(step_tag("schwelle") + f"Die Schwelle wurde automatisch nach der Methode {tex_escape(TH.METHODS[a.proc.thr['method']][0])}{c_thr} bestimmt"
                     + (f" ({v('thr')})." if "thr" in have else "."))
        if _uses_ws(a):
            c_ws = f" \\cite{{{cites['ws']}}}" if "ws" in cites else ""
            m.append(step_tag("wasserscheide") + "Sich berührende Teilchen wurden mit einer Wasserscheide auf der euklidischen Distanzkarte getrennt "
                     f"(Marker aus den h-Maxima, Flutung nach Vincent und Soille){c_ws}.")
        for extra in (_frames_text(a, lang), _scale_text(a, lang)):
            if extra:
                m.append(extra)
        if a.calib.calibrated:
            m.append("Die Pixel wurden als quadratisch behandelt" + (" (nur eine Pixelgrösse bekannt, Pixelhöhe gleich Pixelbreite angenommen)." if a.calib.square_assumed else ".")
                     if a.calib.square else
                     "Die Pixel sind nicht quadratisch; Flächen, Längen, Umfänge, Feret-Durchmesser und Ellipsenachsen wurden mit getrennter Pixelbreite und -höhe berechnet.")
        if a.part is not None:
            P = {**{"size_min": 0, "size_max": None, "circ_min": 0, "circ_max": 1}, **(a.state.get("particles") or {})}
            unit = "Pixel" if P.get("size_in_pixels") else tex_escape(_u(a.calib) + "²")
            smax = "∞" if P.get("size_max") in (None, "", "inf") else num(P["size_max"], 2, lang)
            total = P.get("perimeter") == "total" and not P.get("include_holes")
            m.append(step_tag("partikel") + f"Partikel wurden als zusammenhängende Bereiche des Binärbildes (8er-Nachbarschaft) erfasst, "
                     f"mit einer Fläche von {num(P.get('size_min') or 0, 2, lang)} bis {tex_escape(smax)}\\,{unit} und einer Zirkularität "
                     f"$4\\pi A/U^2$ von {num(P.get('circ_min') or 0, 2, lang)} bis {num(P.get('circ_max') if P.get('circ_max') is not None else 1, 2, lang)}"
                     + ("; Löcher wurden der Partikelfläche zugerechnet" if P.get("include_holes") else "") + ". "
                     "Der Umfang ist die Länge der Marching-Squares-Kontur zwischen den Pixelmitten (gerade Schritte eine "
                     "Pixelkante, Ecken als halbe Pixeldiagonale), "
                     + ("einschliesslich der Ränder von Löchern" if total else "nur die Aussenkontur (Löcher gefüllt)")
                     + "; der Äquivalentdurchmesser (ECD) ist der Durchmesser des flächengleichen Kreises.")
            if P.get("exclude_edges", True):
                m.append(step_tag("partikel") + "Vermessen wurden nur Partikel, deren Begrenzungsrechteck den Rand der ausgewerteten Fläche nicht "
                         "berührt; jedes wurde nach Miles und Lantuéjoul mit dem Kehrwert des Anteils der Lagen gewichtet, "
                         "in denen ein Rechteck seiner Grösse den Rand nicht berührt (Bild $W\\times H$, Rechteck $w\\times h$ "
                         "Pixel: $WH/((W-w-1)(H-h-1))$). Mittelwerte, Standardabweichungen und D-Werte sind mit diesen Gewichten "
                         "berechnet; der Flächenanteil enthält auch die Partikel am Rand.")
            else:
                m.append(step_tag("partikel") + "Partikel am Rand der ausgewerteten Fläche wurden mit ihrem sichtbaren Teil vermessen (keine Randkorrektur).")
            m.append(step_tag("quantile") + "$D_{10}$, $D_{50}$ und $D_{90}$ sind Quantile der Anzahlverteilung (Q0) des ECD, $D_{v10}$, $D_{v50}$ "
                     "und $D_{v90}$ der Volumenverteilung (Q3, Gewicht ECD$^3$, Kugeln angenommen); Quantile nach der "
                     "Mittelpunktsregel (bei gleichen Gewichten Definition 5 nach Hyndman und Fan"
                     + (f" \\cite{{{cites['q']}}}" if "q" in cites else "") + ").")
    else:
        m.append(f"The micrograph {tex_escape(a.name)}{c_data} ({st.width}\\,$\\times$\\,{st.height} pixels, {tex_escape(st.type_label())}"
                 + (f", pixel size {v('px')}" if "px" in have else ", without length calibration") + ") was analysed.")
        if steps:
            m.append("Processing comprised, in this order: " + "; ".join(tex_escape(x) for x in steps) + ".")
        if a.proc.thr and a.proc.thr.get("method"):
            m.append(step_tag("schwelle") + f"The threshold was set automatically with the {tex_escape(TH.METHODS[a.proc.thr['method']][0])} method{c_thr}"
                     + (f" ({v('thr')})." if "thr" in have else "."))
        if _uses_ws(a):
            c_ws = f" \\cite{{{cites['ws']}}}" if "ws" in cites else ""
            m.append(step_tag("wasserscheide") + "Touching particles were separated by a watershed on the Euclidean distance map "
                     f"(markers from the h-maxima, flooding after Vincent and Soille){c_ws}.")
        for extra in (_frames_text(a, lang), _scale_text(a, lang)):
            if extra:
                m.append(extra)
        if a.calib.calibrated:
            m.append("Pixels were treated as square" + (" (only one pixel size known; pixel height assumed equal to pixel width)." if a.calib.square_assumed else ".")
                     if a.calib.square else
                     "The pixels are not square; areas, lengths, perimeters, Feret diameters and ellipse axes were computed with separate pixel width and height.")
        if a.part is not None:
            P = {**{"size_min": 0, "size_max": None, "circ_min": 0, "circ_max": 1}, **(a.state.get("particles") or {})}
            unit = "pixels" if P.get("size_in_pixels") else tex_escape(_u(a.calib) + "²")
            smax = "∞" if P.get("size_max") in (None, "", "inf") else num(P["size_max"], 2, lang)
            total = P.get("perimeter") == "total" and not P.get("include_holes")
            m.append(step_tag("partikel") + f"Particles were detected as connected regions of the binary image (8-connectivity) with an area of "
                     f"{num(P.get('size_min') or 0, 2, lang)} to {tex_escape(smax)}\\,{unit} and a circularity $4\\pi A/P^2$ of "
                     f"{num(P.get('circ_min') or 0, 2, lang)} to {num(P.get('circ_max') if P.get('circ_max') is not None else 1, 2, lang)}"
                     + ("; holes were counted as particle area" if P.get("include_holes") else "") + ". "
                     "The perimeter is the length of the marching-squares contour between the pixel centres (straight steps "
                     "one pixel edge, corners cut by half a pixel diagonal), "
                     + ("including the boundaries of holes" if total else "outer contour only (holes filled)")
                     + "; the equivalent circle diameter (ECD) is the diameter of the circle of equal area.")
            if P.get("exclude_edges", True):
                m.append(step_tag("partikel") + "Only particles whose bounding box does not touch the border of the analysed area were measured; "
                         "each was weighted after Miles and Lantuéjoul by the inverse fraction of positions in which a box of "
                         "its size does not touch the border (image $W\\times H$, box $w\\times h$ pixels: "
                         "$WH/((W-w-1)(H-h-1))$). Means, standard deviations and D values use these weights; the area "
                         "fraction includes the particles at the border.")
            else:
                m.append(step_tag("partikel") + "Particles at the border of the analysed area were measured with their visible part (no edge correction).")
            m.append(step_tag("quantile") + "$D_{10}$, $D_{50}$ and $D_{90}$ are quantiles of the number distribution (Q0) of the ECD, $D_{v10}$, "
                     "$D_{v50}$ and $D_{v90}$ of the volume distribution (Q3, weight ECD$^3$, spheres assumed); quantiles by "
                     "the midpoint rule (for equal weights definition 5 of Hyndman and Fan"
                     + (f" \\cite{{{cites['q']}}}" if "q" in cites else "") + ").")
    m += _gp_methods(a, lang, have, v, cites)
    if uo:
        m.append({"id": "unsicherheit", "title": "Messunsicherheit" if de else "Measurement uncertainty",
                  "text": "\n\n" + uo["latex"]})
    b.add_methods(m, T[lang]["methods"], sep=" ", eq=eq_text, brief=b.brief_from(m[0], evaluated=True))

    r = []
    if a.part is not None and "n" in have:
        if de:
            r.append(f"In {tex_escape(a.name)} wurden {v('n')} Partikel vermessen"
                     + (f" (randkorrigiert {v('nCorr')})" if "nCorr" in have else "")
                     + f"; die Partikel bedecken {v('areaFrac')} der ausgewerteten Fläche.")
            if "meanECD" in have:
                r.append(f"Der mittlere Äquivalentdurchmesser beträgt {v('meanECD')} (Standardabweichung {v('sdECD')}), die mittlere Fläche {v('meanArea')}.")
            if "D50" in have:
                r.append(f"Die Anzahlverteilung (Q0) hat die Kennwerte $D_{{10}}$ = {v('D10')}, $D_{{50}}$ = {v('D50')} und $D_{{90}}$ = {v('D90')}"
                         + (f"; nach Volumen (Q3) ist $D_{{v50}}$ = {v('Dv50')}." if "Dv50" in have else "."))
            if "meanCirc" in have:
                r.append(f"Die mittlere Zirkularität liegt bei {v('meanCirc')} (1 entspricht einem Kreis), der mittlere Feret-Durchmesser bei {v('meanFeret')}.")
        else:
            r.append(f"{v('n')} particles were measured in {tex_escape(a.name)}"
                     + (f" (edge-corrected {v('nCorr')})" if "nCorr" in have else "")
                     + f"; the particles cover {v('areaFrac')} of the analysed area.")
            if "meanECD" in have:
                r.append(f"The mean equivalent diameter is {v('meanECD')} (standard deviation {v('sdECD')}), the mean area {v('meanArea')}.")
            if "D50" in have:
                r.append(f"The number distribution (Q0) has $D_{{10}}$ = {v('D10')}, $D_{{50}}$ = {v('D50')} and $D_{{90}}$ = {v('D90')}"
                         + (f"; by volume (Q3), $D_{{v50}}$ = {v('Dv50')}." if "Dv50" in have else "."))
            if "meanCirc" in have:
                r.append(f"The mean circularity is {v('meanCirc')} (1 is a circle); the mean Feret diameter is {v('meanFeret')}.")
    c = a.state.get("compare") or {}
    if "cmpD50" in have:                           # I-04: Vergleichsverteilung aus einem Datensatz
        col = f"{tex_escape(c.get('name') or c.get('key') or '')} [{tex_escape(c.get('unit') or '1')}]"
        ttl = tex_escape(c.get("title") or c.get("share") or "")
        c_cmp = f" \\cite{{{cites['cmp']}}}" if "cmp" in cites else ""
        if de:
            r.append(f"Zum Vergleich wurde die Spalte ,,{col}`` des Datensatzes ,,{ttl}`` (Version {c.get('version')}){c_cmp} "
                     f"herangezogen ({v('cmpN')} Werte, jeder als ein Teilchen gezählt). Ihre Anzahlverteilung (Q0) hat $D_{{10}}$ = {v('cmpD10')}, $D_{{50}}$ = {v('cmpD50')} "
                     f"und $D_{{90}}$ = {v('cmpD90')}"
                     + (f"; der $D_{{50}}$ (Q0) der Partikel beträgt das {v('cmpRatio')}-Fache davon." if "cmpRatio" in have else "."))
        else:
            r.append(f"For comparison, the column ``{col}'' of the dataset ``{ttl}'' (version {c.get('version')}){c_cmp} was used "
                     f"({v('cmpN')} values, each counted as one particle). Its number distribution (Q0) has $D_{{10}}$ = {v('cmpD10')}, $D_{{50}}$ = {v('cmpD50')} "
                     f"and $D_{{90}}$ = {v('cmpD90')}"
                     + (f"; the particle $D_{{50}}$ (Q0) is {v('cmpRatio')} times that value." if "cmpRatio" in have else "."))
    for i, mm in enumerate(a.measurements, 1):
        if f"roi{i}Mean" in have:
            lab = tex_escape(mm["Label"])
            if de:
                r.append(f"In der Auswahl {lab} beträgt der mittlere Grauwert {v(f'roi{i}Mean')}"
                         + (f" bei einer Fläche von {v(f'roi{i}Area')}" if f"roi{i}Area" in have else "")
                         + (f" über eine Länge von {v(f'roi{i}Length')}" if f"roi{i}Length" in have else "")
                         + (f"; der Flächenanteil des Vordergrunds im Binärbild beträgt {v(f'roi{i}AreaFrac')}" if f"roi{i}AreaFrac" in have else "")
                         + ".")
            else:
                r.append(f"In selection {lab} the mean grey value is {v(f'roi{i}Mean')}"
                         + (f" over an area of {v(f'roi{i}Area')}" if f"roi{i}Area" in have else "")
                         + (f" along a length of {v(f'roi{i}Length')}" if f"roi{i}Length" in have else "")
                         + (f"; the area fraction of the foreground in the binary image is {v(f'roi{i}AreaFrac')}" if f"roi{i}AreaFrac" in have else "")
                         + ".")
    r += _gp_results(a, lang, have, v)
    if uo:
        got = [f"{tex_escape(x['label'])} {v('unc-' + x['name'] + '-pm')}" for x in uo["results"].values()]
        r.append(("Mit Messunsicherheit: " if de else "With measurement uncertainty: ") + "; ".join(got) + ".")
    if r:
        b.add_text("ergebnisse", " ".join(r) + "\n", T[lang]["results"],
                   steps=["partikel", "quantile", "schwelle", "wasserscheide", "unsicherheit"]
                   + (["korngroesse"] if a.grain else []) + (["phasen"] if a.phases else []))


def _multi_methods(b: Bundle, analyses: list[Analysis], lang: str, cites: dict, ref: str, factors: list):
    """Methodentext fuer mehrere Bilder: je Bild Aufnahme, Massstab, Bearbeitung, Schwelle und Partikelfilter; es steht nur,
    was fuer jedes Bild tatsaechlich eingestellt war."""
    de = lang == "de"
    m = []
    uses_ws = False
    for i, a in enumerate(analyses, 1):
        st = a.orig
        s = []
        cal = (f", Pixelgrösse {num(a.calib.pw, 4, lang)}\\,{tex_escape(a.calib.unit)}/px" if de else
               f", pixel size {num(a.calib.pw, 4, lang)}\\,{tex_escape(a.calib.unit)}/px") if a.calib.calibrated else \
            (", ohne Längenkalibrierung" if de else ", without length calibration")
        c = f" \\cite{{{cites[a.name]['data']}}}" if a.name in cites and "data" in cites[a.name] else ""
        s.append((f"Bild {i}: {tex_escape(a.name)}{c} ({st.width}\\,$\\times$\\,{st.height} Pixel, {tex_escape(st.type_label())}{cal})."
                  if de else
                  f"Image {i}: {tex_escape(a.name)}{c} ({st.width}\\,$\\times$\\,{st.height} pixels, {tex_escape(st.type_label())}{cal})."))
        for extra in (_frames_text(a, lang), _scale_text(a, lang)):
            if extra:
                s.append(extra)
        if a.proc.steps:
            s.append(("Bearbeitung: " if de else "Processing: ") + "; ".join(tex_escape(x) for x in a.proc.steps) + ".")
        thr = a.proc.thr
        if thr and thr.get("method"):
            ck = cites.get(a.name, {}).get("thr")
            s.append((f"Schwelle: {tex_escape(TH.METHODS[thr['method']][0])}" if de else
                      f"Threshold: {tex_escape(TH.METHODS[thr['method']][0])}")
                     + (f" \\cite{{{ck}}}" if ck else "") + f" ({num(thr['lo'], 0, lang)}--{num(thr['hi'], 0, lang)}).")
        elif thr:
            s.append((f"Schwelle von Hand: {num(thr['lo'], 0, lang)}--{num(thr['hi'], 0, lang)}." if de else
                      f"Threshold set by hand: {num(thr['lo'], 0, lang)}--{num(thr['hi'], 0, lang)}."))
        if _uses_ws(a):
            uses_ws = True
        if a.part is not None:
            P = {**{"size_min": 0, "size_max": None, "circ_min": 0, "circ_max": 1}, **(a.state.get("particles") or {})}
            unit = ("Pixel" if de else "pixels") if P.get("size_in_pixels") else tex_escape(_u(a.calib) + "²")
            smax = "∞" if P.get("size_max") in (None, "", "inf") else num(P["size_max"], 2, lang)
            edge = P.get("exclude_edges", True)
            if de:
                s.append(f"Partikel: Fläche {num(P.get('size_min') or 0, 2, lang)} bis {tex_escape(smax)}\\,{unit}, Zirkularität "
                         f"{num(P.get('circ_min') or 0, 2, lang)} bis {num(P.get('circ_max') if P.get('circ_max') is not None else 1, 2, lang)}"
                         + ("; Löcher zur Fläche gezählt" if P.get("include_holes") else "")
                         + ("; Randpartikel nicht vermessen, die übrigen nach Miles und Lantuéjoul gewichtet." if edge
                            else "; Randpartikel mit ihrem sichtbaren Teil vermessen."))
            else:
                s.append(f"Particles: area {num(P.get('size_min') or 0, 2, lang)} to {tex_escape(smax)}\\,{unit}, circularity "
                         f"{num(P.get('circ_min') or 0, 2, lang)} to {num(P.get('circ_max') if P.get('circ_max') is not None else 1, 2, lang)}"
                         + ("; holes counted as area" if P.get("include_holes") else "")
                         + ("; border particles not measured, the others weighted after Miles and Lantuéjoul." if edge
                            else "; border particles measured with their visible part."))
        s += _gp_methods(a, lang, set(), lambda k: "", {})          # Korngrösse / Phasen dieses Bildes (ohne Quellen-Zitat je Bild)
        m.append(" ".join(s))
    if uses_ws:
        from . import watershed as WS
        c_ws = ",".join(WS.REFS) if "ws" in cites.get("_", {}) else ""
        m.append(("Sich berührende Teilchen wurden mit einer Wasserscheide auf der euklidischen Distanzkarte getrennt "
                  "(Marker aus den h-Maxima, Flutung nach Vincent und Soille)" if de else
                  "Touching particles were separated by a watershed on the Euclidean distance map "
                  "(markers from the h-maxima, flooding after Vincent and Soille)") + (f" \\cite{{{c_ws}}}." if c_ws else "."))
    if len({round(f, 12) for f in factors}) > 1:
        m.append((f"Längen und Flächen verschiedener Bilder sind in {tex_escape(ref)} umgerechnet." if de else
                  f"Lengths and areas of the different images are converted to {tex_escape(ref)}."))
    b.add_methods(m, T[lang]["methods"], sep="\n\n", brief=b.brief_from(m[0], evaluated=True))


def _gp_series(b: Bundle, analyses: list[Analysis], lang: str, fac: dict, u: str, cite: bool):
    """Mehrere Felder: Korngrösse und Phasenanteile je Bild und als Mittelwert mit 95-%-Vertrauensbereich (t·s/√n)."""
    from . import grain as GR
    from . import phases as PH
    de = lang == "de"
    gr = [a for a in analyses if a.grain]
    if gr:
        import labcite
        key = labcite.to_bib(b, "astm-e112", GR.SOURCES["astm-e112"]) if cite else None
        head = ["Bild" if de else "Image", f"$\\bar\\ell$ [{tex_escape(u)}]", "$G$ (" + ("Schnitt" if de else "intercept") + ")",
                "$N_A$ [mm$^{-2}$]", "$G$ (" + ("Planimetrie" if de else "planimetric") + ")"]
        rows = []
        for a in gr:
            it, pl = a.grain.get("intercept") or {}, a.grain.get("planimetric") or {}
            lb = it.get("lbar")
            rows.append([tex_escape(a.name), num(lb * fac[id(a)], _nd(lb * fac[id(a)]), lang) if lb else "--",
                         num(it.get("G"), 2, lang) if it.get("G") is not None else "--",
                         num(pl["NA_mm2"], 0 if pl["NA_mm2"] >= 100 else 1, lang) if pl.get("NA_mm2") is not None else "--",
                         num(pl.get("G"), 2, lang) if pl.get("G") is not None else "--"])
        ser = GR.series([a.grain for a in gr]) or {}
        if ser:
            def ci(k):
                s = ser.get(k)
                return f"{num(s['G_mean'], 2, lang)}\\,$\\pm$\\,{num(s['G_ci95'], 2, lang)}" if s else "--"
            rows.append([("Mittel $\\pm$ 95\\,\\%-Bereich" if de else "Mean $\\pm$ 95\\,\\% interval"), "", ci("intercept"), "", ci("planimetric")])
        b.add_table("korngroesse-serie", booktabs(head, rows, "lrrrr", small=True, escape_header=False),
                    "Korngrösse der Felder." if de else "Grain size of the fields.",
                    notes=(r"Bereich: $t\cdot s/\sqrt{n}$ aus der Streuung von $G$ zwischen den Feldern. $G$ nach den Gleichungen von ASTM E112 "
                           r"wie im Modul Werkstoffe, nicht am Normtext geprüft." if de else
                           r"Interval: $t\cdot s/\sqrt{n}$ from the scatter of $G$ between the fields. $G$ from the equations of ASTM E112 as in "
                           r"the Werkstoffe module, not checked against the standard text."),
                    cites=[key] if key else None, steps=[])
    ph = [a for a in analyses if a.phases]
    if ph:
        names = [r["name"] for r in ph[0].phases["rows"]]
        same = [a for a in ph if [r["name"] for r in a.phases["rows"]] == names]
        head = ["Bild" if de else "Image"] + [tex_escape(n) + " [\\%]" for n in names] + ["Rest [\\%]"]
        rows = [[tex_escape(a.name)] + [num(r["fraction"], 2, lang) for r in a.phases["rows"]] + [num(a.phases["rest"]["fraction"], 2, lang)]
                for a in same]
        ser = PH.series([a.phases for a in same])
        if ser:
            rows.append([("Mittel $\\pm$ 95\\,\\%-Bereich" if de else "Mean $\\pm$ 95\\,\\% interval")]
                        + [f"{num(x['mean'], 2, lang)}\\,$\\pm$\\,{num(x['ci95'], 2, lang)}" for x in ser["rows"]] + [""])
        b.add_table("phasen-serie", booktabs(head, rows, "l" + "r" * (len(names) + 1), small=True, escape_header=False),
                    "Phasenanteile der Felder." if de else "Phase fractions of the fields.", steps=[],
                    notes=(r"Flächenanteile; Bereich: $t\cdot s/\sqrt{n}$ aus der Streuung zwischen den Feldern." if de else
                           r"Area fractions; interval: $t\cdot s/\sqrt{n}$ from the scatter between the fields."))


def _item_values(a: Analysis, lang: str) -> list:
    """Der ganze Wertekatalog eines Bilds, wie ihn der Bericht nur dieses Bilds anbietet (auf einem Hilfs-Bundle)."""
    tmp = Bundle(module="mikroskopie", module_name=T[lang]["module"], title=a.name, lang=lang)
    gv, _gneed = _gp_values(a, lang)
    if gv:
        tmp.add_values([(k, tex_escape(lbl), ltx, txt) for k, lbl, ltx, txt in gv])
    ov = _overlay(a)
    vals, _need = _base_values(a, lang, ov)
    tmp.add_values([(k, tex_escape(lbl), ltx, txt) for k, lbl, ltx, txt in vals])
    VC.single(tmp, a, lang, ov)
    if a.part is not None:
        from . import uncertainty as UNC
        unc = UNC.evaluate_all(a, lang) if a.state.get("unc") else None
        if unc:
            uo = UNC.to_report(tmp, a, lang, unc)
            VC.tag_extra(tmp, lang)
            VC.tag_unc(tmp, lang, (uo or {}).get("results", {}).values(), "unc-")
        if a.state.get("equations"):
            from labcalc import formulas as Fm
            _v, eqs = UNC.evaluate_equations(a, unc, a.state["equations"], lang)
            if eqs:
                eq_out = Fm.to_report(tmp, eqs, lang, cite_prefix="eq")
                VC.tag_extra(tmp, lang, eqs, eq_out.get("values"), _v)
    return tmp.values


def _multi(b: Bundle, analyses: list[Analysis], raws: list[int], lang: str, inc: dict):
    L = T[lang]
    u, factors = _ref_scale(analyses, lang)
    fac = dict(zip((id(a) for a in analyses), factors))
    fac["unit"] = u
    cites: dict = {}
    if inc.get("citations", True):
        seen = set()
        for a, rl in zip(analyses, raws):
            st = a.orig
            dk = _uniq_key(seen, f"data-{slugify(a.name, 30)}")
            b.add_citation(dk, "misc", title=tex_escape(a.name),
                           howpublished="Bilddatei" if lang == "de" else "Image file",
                           note=tex_escape(f"{st.width}×{st.height} px, {st.type_label()}"))
            cites[a.name] = {"data": dk}
            k = _thr_cite(b, a)
            if k:
                cites[a.name]["thr"] = k
            if _ws_cite(b, a):
                cites.setdefault("_", {})["ws"] = True
    with_p = [a for a in analyses if a.part]
    if inc.get("figures", True):
        if with_p:
            series = [(a.name, [r["ECD"] * fac[id(a)] for r in a.part["rows"]], [r.get("Weight", 1.0) for r in a.part["rows"]])
                      for a in with_p]
            K = L["comp"]
            marks = [{k: a.part["summary"][k] * fac[id(a)] for k in ("D10", "D50", "D90") if a.part["summary"].get(k) is not None}
                     for a in with_p]
            cparts = [_part("kurven", K["curves"], K["g_data"], off=False)]
            if any("D50" in m for m in marks):
                cparts += [_part("d50", K["d50s"], K["g_mark"], caption=K["d50s_c"], steps=[]),
                           _part("d50.wert", K["vals"], K["g_mark"], parent="d50")]
            if any("D10" in m and "D90" in m for m in marks):
                cparts.append(_part("quantile", K["d1090"], K["g_mark"], caption=K["d1090_c"]))

            def draw_compare(show=None, options=None):
                return C.fig_compare(series, u, lang, show=show, options=options, marks=marks)
            b.add_figure(draw_compare, "vergleich",
                         L["fig_cmp"].format(n=tex_escape(", ".join(a.name for a in with_p))), width="0.8", dpi=150,
                         steps=[], parts=cparts, parts_lead=", mit" if lang == "de" else ", with",
                         options=[{"id": "x", "label": K["x"], "default": "lin", "choices": [["lin", K["lin"]], ["log", K["log"]]]}],
                         spread=True, name=K["n_cmp"])
            if inc.get("data", True):
                _compare_data(b, series, tex_escape(u), lang)
        for i, a in enumerate(analyses, 1):
            base = a.intensity if a.kind == "binary" else a.img
            kind = ("gray" if base.ndim == 2 else "rgb")
            disp = display_for_pre(a) if a.kind == "binary" else (a.state.get("display") or {})
            rgb = C.render(base, kind, disp)
            ext = _image_extras(a)
            drawn = {"umrisse"} if a.part else set()
            rois = list(a.state.get("rois") or [])
            sb = a.state.get("scalebar")
            ip = _image_parts(a, lang, {}, ext, drawn, rois, sb)
            b.add_figure(_image_fig(rgb, a.calib, lang, ext, drawn, rois, sb), f"bild{i}",
                         (L["fig_part"].format(n=tex_escape(a.name), c=len(a.part["rows"])) if a.part
                          else L["fig_img"].format(n=tex_escape(a.name), roi="")), width="0.48", dpi=130, steps=[],
                         parts=ip, presets=_image_presets(ip, lang), name=f"{L['comp']['n_img']} {i}")
    if inc.get("tables", True) and with_p:
        head = [h.format(u=tex_escape(u)) for h in L["cmp_head"]]
        rows = []
        for a in with_p:
            s = a.part["summary"]
            f = fac[id(a)]
            sc = lambda v: None if v is None else v * f          # noqa: E731
            nd = _nd(sc(s.get("MeanECD")))
            rows.append([tex_escape(a.name), num(s["Count"], 0, lang), num(s["AreaFraction"], 2, lang),
                         _pm(sc(s.get("MeanECD")), sc(s.get("SDECD")), nd, lang), num(sc(s.get("D50")), nd, lang),
                         num(s.get("MeanCirc"), 2, lang)])
        note = None
        if len({round(f, 12) for f in factors}) > 1:
            note = (f"Längen in {tex_escape(u)} umgerechnet." if lang == "de" else f"Lengths converted to {tex_escape(u)}.")
        b.add_table("vergleich", booktabs(head, rows, "lrrrrr", small=True, escape_header=False), L["tab_cmp"], steps=[],
                    **({"notes": note} if note else {}))
    if inc.get("tables", True) and any(a.grain or a.phases for a in analyses):
        _gp_series(b, analyses, lang, fac, u, inc.get("citations", True))
    if inc.get("values", True) and with_p:
        vals, seen = [], set()
        for a in with_p:
            k = _uniq_key(seen, slugify(a.name, 24))
            s = a.part["summary"]
            vals.append((f"{k}-n", f"{a.name}: n", num(s["Count"], 0, lang), str(s["Count"])))
            vals.append((f"{k}-areaFrac", f"{a.name}: %", num(s["AreaFraction"], 2, lang, "%"), ""))
            if s.get("D50") is not None:
                d50 = s["D50"] * fac[id(a)]
                vals.append((f"{k}-D50", f"{a.name}: D50", num(d50, _nd(d50), lang, u), ""))
        b.add_values([(k, tex_escape(lbl), ltx, txt) for k, lbl, ltx, txt in vals])
        if any(a.state.get("unc") for a in with_p):
            _series_unc(b, with_p, lang, fac)
    if inc.get("values", True):
        VC.multi(b, analyses, fac, u, lang, _uniq_key, lambda x: _item_values(x, lang))
        VC.tag_extra(b, lang)
    if inc.get("data", True):                   # jede Partikeltabelle, in der Einheit ihres Bilds
        seen: set = set()
        for a in with_p:
            _particle_data(b, a.part["rows"], lang, _uniq_key(seen, f"partikel-{slugify(a.name, 24)}"),
                           tex_escape(a.name), tex_escape(_u(a.calib)))
    if inc.get("text", True):
        _multi_methods(b, analyses, lang, cites, u, factors)


def _series_unc(b: Bundle, analyses: list[Analysis], lang: str, fac: dict | None = None):
    """Mehrere Bilder (Felder): Mittelwert ± Unsicherheit von Flächenanteil, ECD und D50 (ASTM E562: t·s/√n)."""
    import labcite
    from labbundle import cite

    from labcalc import uncertainty as UN

    from . import uncertainty as UNC
    ser = UNC.series(analyses, lang, fac)
    if not ser:
        return
    at = b.added_mark()
    uo = UN.to_report(b, list(ser.values()), lang, prefix="serie-")
    VC.tag_unc(b, lang, list(ser.values()), "serie-")
    b.needs_since(at, [])
    keys = [labcite.to_bib(b, "astm-e562", UNC.SOURCES["astm-e562"])]
    de = lang == "de"
    n = next(iter(ser.values()))["n"]
    head = (f"Serie aus {n} Bildern (Feldern): Mittelwert je Kennwert, Standardunsicherheit des Mittelwerts aus der "
            "Streuung der Felder ($s/\\sqrt{n}$, $n-1$ Freiheitsgrade, Vertrauensbereich mit dem $t$-Faktor wie bei der "
            f"Punktzählung){cite(keys)}; Längen zusätzlich mit der relativen Unsicherheit des Massstabs, der für alle Bilder "
            "gleich ist." if de else
            f"Series of {n} images (fields): mean of each parameter, standard uncertainty of the mean from the scatter of the "
            "fields ($s/\\sqrt{n}$, $n-1$ degrees of freedom, confidence interval with the $t$ factor as for point "
            f"counting){cite(keys)}; lengths additionally carry the relative uncertainty of the scale, which is the same for "
            "all images.")
    vals = "; ".join(f"{tex_escape(x['label'])} \\labval{{{b.slug}}}{{serie-{x['name']}-pm}}" for x in ser.values())
    b.add_text("unsicherheit", head + "\n" + uo["latex"] + "\n\n" + vals + ".\n",
               "Messunsicherheit der Serie" if de else "Measurement uncertainty of the series", steps=[])


def build(items: list[tuple[Stack, bytes, dict]], request: dict, lang: str = "de", include: dict | None = None,
          title: str | None = None) -> dict:
    """items: (Originalbild, Rohdaten, Arbeitsstand) je Bild."""
    lang = lang if lang in T else "de"
    inc = {"figures": True, "tables": True, "values": True, "data": True, "citations": True, "text": True,
           **(include or {})}
    if inc["text"]:
        inc["values"] = inc["citations"] = True
    items = _unique_names(items)
    ritems = request.get("items") or []
    if len(ritems) == len(items):                     # gleiche Dateinamen: Namen im Auftrag mitfuehren (Neuaufbau aus dem Bundle)
        request = {**request, "items": [{**it, "name": st.name} for it, (st, _r, _s) in zip(ritems, items)]}
    analyses = [run(st, state, lang) for st, _, state in items]
    names = ", ".join(a.name for a in analyses)
    L = T[lang]
    title = title or (L["title1"] if len(analyses) == 1 else L["titleN"]).format(n=names)
    parts = []
    for a in analyses:
        s = a.part["summary"] if a.part else None
        frac = f"{s['AreaFraction']:.1f}".replace(".", "," if lang == "de" else ".") if s else ""
        parts.append(f"{a.name}: " + (f"{s['Count']} {'Partikel' if lang == 'de' else 'particles'}, {frac} %" if s else
                                      f"{a.proc.stack.width}×{a.proc.stack.height} px"))
    b = Bundle(module="mikroskopie", module_name=L["module"], title=title, lang=lang,
               slug=request.get("slug") or None, summary=" · ".join(parts))
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    if len(analyses) == 1:
        _single(b, analyses[0], len(items[0][1]), lang, inc)
    else:
        _multi(b, analyses, [len(raw) for _, raw, _ in items], lang, inc)
    b.set_source({**request, "slug": b.slug}, {st.name: raw for st, raw, _ in items})
    return b.to_dict()



