"""Ergebnisse für den Berichtseditor (Folio Lab, Format folio-lab-bundle/1)."""
from __future__ import annotations

import re
import textwrap

import numpy as np

import labcite
from labbundle import Bundle, booktabs, cite, cite_keys, join_list, num, slugify, step_tag, tex_escape, tx

from . import charts as C
from . import peaks as PK
from . import quality as QA
from . import search as SR
from . import uncert as UC
from . import valuecat as VC
from .analysis import Analysis, arr, run
from .library import GRID, MODEL_ID
from .readers import XUNIT_CHOICES, YUNIT_CHOICES, load_bytes, ylabel
from .search import ALGOS

CM = r"cm$^{-1}$"


T = {
    "de": {
        "module": "FTIR", "title1": "FTIR {n}", "titleN": "FTIR-Vergleich", "fit_c": "Lage der angepassten Bande", "fit_a": "Fläche der angepassten Bande",
        "fig_spec": "FTIR-Spektrum von {n}{pk}.", "fig_spec_pk": " mit den gefundenen Banden (Wellenzahlen in " + CM + ")",
        "fig_cmp": "FTIR-Spektren im Vergleich: {n}.",
        "fig_search": "Bibliothekssuche für {n}: Probe (oben) und die besten Treffer ({a}).",
        "fig_mix": "Mischungsanalyse für {n}: Probe, angepasste Mischung und Anteile der Komponenten; unten der Rest.",
        "tab_peaks": "Banden von {n} mit möglichen Zuordnungen.",
        "tab_groups": "Funktionelle Gruppen in {n} (Hinweise aus der Korrelationstabelle).",
        "tab_hits": "Bibliothekssuche für {n} ({a}); HQI 100 = deckungsgleich.",
        "tab_mix": "Mischungsanalyse für {n} (HQI {h}); Flächenanteile am angepassten, normierten Absorbanzspektrum "
                   "(spektraler Beitrag), keine Massen- oder Volumenanteile.",
        "tab_bands": "Bandenflächen von {n}.", "tab_cmp": "FTIR-Proben im Vergleich.",
        "bands_basis": "Flächen und Höhen in {u} (aus {f} umgerechnet).",
        "h_peaks": ["Nr.", r"$\tilde\nu$ [" + CM + "]", "{y}", "Int.", "FWHM [" + CM + "]", "Zuordnung"],
        "h_groups": ["Stoffklasse", "Bewertung", "Banden"],
        "h_hits": ["Rang", "Referenz", "Bibliothek", "HQI"],
        "h_mix": ["Komponente", "Bibliothek", r"Flächenanteil [\%]"],
        "h_bands": ["Bande", "Bereich [" + CM + "]", "Fläche", "Höhe", "Lage [" + CM + "]"],
        "h_cmp": ["Probe", "Bester Treffer", "HQI", "Stärkste Bande [" + CM + "]", "Banden"],
        "verdict": {"wahrscheinlich": "wahrscheinlich", "möglich": "möglich", "unwahrscheinlich": "unwahrscheinlich"},
        "methods": "Methodik", "results": "Ergebnisse", "data_spec": "Spektrum {n} ({y}).", "data_peaks": "Banden von {n}.",
        "strongest": "stärkste Bande", "npeaks": "Anzahl Banden", "hit": "Bester Treffer", "hqi": "HQI bester Treffer",
        "mixhqi": "HQI Mischung", "ratio": "Verhältnis",
    },
    "en": {
        "module": "FTIR", "title1": "FTIR {n}", "titleN": "FTIR comparison", "fit_c": "Position of fitted band", "fit_a": "Area of fitted band",
        "fig_spec": "FTIR spectrum of {n}{pk}.", "fig_spec_pk": " with the detected bands (wavenumbers in " + CM + ")",
        "fig_cmp": "FTIR spectra compared: {n}.",
        "fig_search": "Library search for {n}: sample (top) and best hits ({a}).",
        "fig_mix": "Mixture analysis for {n}: sample, fitted mixture and component contributions; residual below.",
        "tab_peaks": "Bands of {n} with possible assignments.",
        "tab_groups": "Functional groups in {n} (indications from the correlation table).",
        "tab_hits": "Library search for {n} ({a}); HQI 100 = identical.",
        "tab_mix": "Mixture analysis for {n} (HQI {h}); area shares of the fitted, normalised absorbance spectrum "
                   "(spectral contribution), not mass or volume fractions.",
        "tab_bands": "Band areas of {n}.", "tab_cmp": "FTIR samples compared.",
        "bands_basis": "Areas and heights in {u} (converted from {f}).",
        "h_peaks": ["No.", r"$\tilde\nu$ [" + CM + "]", "{y}", "Int.", "FWHM [" + CM + "]", "Assignment"],
        "h_groups": ["Compound class", "Assessment", "Bands"],
        "h_hits": ["Rank", "Reference", "Library", "HQI"],
        "h_mix": ["Component", "Library", r"Area share [\%]"],
        "h_bands": ["Band", "Range [" + CM + "]", "Area", "Height", "Position [" + CM + "]"],
        "h_cmp": ["Sample", "Best hit", "HQI", "Strongest band [" + CM + "]", "Bands"],
        "verdict": {"wahrscheinlich": "likely", "möglich": "possible", "unwahrscheinlich": "unlikely"},
        "methods": "Methods", "results": "Results", "data_spec": "Spectrum {n} ({y}).", "data_peaks": "Bands of {n}.",
        "strongest": "strongest band", "npeaks": "Number of bands", "hit": "Best hit", "hqi": "HQI of best hit",
        "mixhqi": "HQI of mixture", "ratio": "Ratio",
    },
}

# Source records of this module (labcite record format). "savitzky1964" is a shared record of the SDK and is found there.
REFS = {
    "socrates2001": {"type": "book", "authors": "Socrates, George", "year": "2001", "edition": "3",
                     "title": "Infrared and Raman Characteristic Group Frequencies: Tables and Charts",
                     "container": "Wiley, Chichester"},
    "silverstein2014": {"type": "book", "year": "2014", "edition": "8", "container": "Wiley",
                        "authors": "Silverstein, Robert M.; Webster, Francis X.; Kiemle, David J.; Bryce, David L.",
                        "title": "Spectrometric Identification of Organic Compounds"},
    "eilers2005": {"type": "report", "authors": "Eilers, Paul H. C.; Boelens, Hans F. M.", "year": "2005",
                   "title": "Baseline Correction with Asymmetric Least Squares Smoothing",
                   "container": "Leiden University Medical Centre"},
    "marquardt1963": {"type": "article", "authors": "Marquardt, Donald W.", "year": "1963",
                      "title": "An Algorithm for Least-Squares Estimation of Nonlinear Parameters",
                      "container": "Journal of the Society for Industrial and Applied Mathematics", "volume": "11", "issue": "2",
                      "pages": "431-441", "doi": "10.1137/0111030", "note": "Angaben nicht am Original geprüft / details not checked against the original"},
    "lieber2003": {"type": "article", "authors": "Lieber, Chad A.; Mahadevan-Jansen, Anita", "year": "2003",
                   "title": "Automated method for subtraction of fluorescence from biological Raman spectra",
                   "container": "Applied Spectroscopy", "volume": "57", "issue": "11", "pages": "1363-1367"},
    "harrick1967": {"type": "book", "authors": "Harrick, N. J.", "year": "1967", "title": "Internal Reflection Spectroscopy",
                    "container": "Interscience Publishers, New York"},
    "lawson1974": {"type": "book", "authors": "Lawson, Charles L.; Hanson, Richard J.", "year": "1974",
                   "title": "Solving Least Squares Problems", "container": "Prentice-Hall, Englewood Cliffs"},
    "cowger2021": {"type": "article", "authors": "Cowger, Win; others", "year": "2021", "container": "Analytical Chemistry",
                   "title": "Microplastic spectral classification needs an open source community: Open Specy to the rescue!",
                   "volume": "93", "pages": "7543-7548", "doi": "10.1021/acs.analchem.1c00123"},
    "openspecy2025": {"type": "article", "authors": "Cowger, Win; others", "year": "2025", "container": "Analytical Chemistry",
                      "title": "Open Specy 1.0: Automated (Hyper)spectroscopy for Microplastics",
                      "volume": "97", "issue": "32", "pages": "17345-17356", "doi": "10.1021/acs.analchem.5c00962"},
}


def _cite(b: Bundle, key: str):
    return labcite.cite_record(b, key, refs=REFS)


MODEL_KEY = "folio-ftir-modell"


def _model_cite(b: Bundle, lang: str) -> str:
    de = lang == "de"
    b.add_citation(MODEL_KEY, "misc",
                   title=tex_escape("Modellbibliothek FTIR (Folio Lab): aus Literatur-Bandenlagen berechnete Referenzspektren"
                                    if de else "FTIR model library (Folio Lab): reference spectra calculated from literature "
                                    "band positions"),
                   howpublished=tex_escape("Folio Lab, Modul FTIR" if de else "Folio Lab, FTIR module"),
                   note=tex_escape("Keine gemessenen Spektren; Lage, relative Stärke und Halbwertsbreite der Hauptbanden nach "
                                   "gängigen Tabellenwerken (u. a. Socrates 2001)" if de else
                                   "Not measured spectra; position, relative intensity and width of the main bands from "
                                   "standard tables (e.g. Socrates 2001)"))
    return MODEL_KEY


def _structured(rec):
    """Gültige strukturierte Quelle oder None (ältere oder unvollständige Angaben fallen auf den Freitext zurück)."""
    return rec if isinstance(rec, dict) and labcite.is_record(rec) and not labcite.errors(rec) else None


def ref_keys(b: Bundle, refs, lang: str) -> list[str]:
    """Literaturangaben für Referenzspektren (Treffer, Mischungskomponenten, geöffnete Referenzen).

    Open Specy: Sammlung (Cowger et al. 2021 und 2025) und das ursprüngliche Labor/die ursprüngliche Datenbank des Spektrums.
    Modellbibliothek: eigener Eintrag mit dem Hinweis, dass es keine Messungen sind. Eigene Bibliotheken: die Bibliothek
    und, falls angegeben, die Quelle des Eintrags."""
    de = lang == "de"
    keys = []
    for h in refs or []:
        lib = h.get("lib") or ""
        src = (h.get("source") or "").strip()
        if str(lib).startswith("openspecy"):
            keys.append(_cite(b, "cowger2021"))
            keys.append(_cite(b, "openspecy2025"))
            if ":" in src:
                short, full = src.split(":", 1)
                key = "ref-" + re.sub(r"[^a-z0-9]+", "-", short.lower()).strip("-")
                b.add_citation(key, "misc", title=tex_escape(full.strip()), note=tex_escape(short.strip()))
                keys.append(key)
        elif lib == MODEL_ID:
            keys.append(_model_cite(b, lang))
        elif lib:
            name = h.get("lib_name") or lib
            key = "lib-" + slugify(name, 30)
            lc, ec = _structured(h.get("lib_cite")), _structured(h.get("cite"))
            if lc:   # Sammlung mit eigener Quelle (z. B. veröffentlichter Datensatz)
                labcite.to_bib(b, key, lc)
            else:
                b.add_citation(key, "misc", title=tex_escape((f"FTIR-Referenzbibliothek „{name}“" if de else f"FTIR reference library “{name}”")),
                               howpublished=tex_escape("eigene Bibliothek in Folio Lab" if de else "own library in Folio Lab"))
            keys.append(key)
            if ec:   # Quelle des einzelnen Spektrums: richtiger Eintragstyp mit Autoren, Jahr, DOI
                keys.append(labcite.to_bib(b, labcite.key_for("src", ec, h.get("name") or ""), ec))
            elif src:
                skey = "src-" + slugify(src, 40)
                b.add_citation(skey, "misc", title=tex_escape(src),
                               note=tex_escape((f"Referenz in der Bibliothek „{name}“" if de else f"reference in the library “{name}”")))
                keys.append(skey)
    return cite_keys(keys)


def _tags(a: Analysis, lang: str) -> list[str]:
    out = []
    for h in a.orig.meta.get("refs") or []:
        t = C.ref_tag(h, lang)
        if t not in out:
            out.append(t)
    return out


def _label(a: Analysis, lang: str) -> str:
    """Name für Legenden; Referenzspektren tragen ihre Herkunft („Calcit · Open Specy/RRUFF“)."""
    tags = _tags(a, lang)
    return a.name + (" · " + ", ".join(tags) if tags else "")


def _ref_libs(a: Analysis, lang: str) -> str:
    return ", ".join(tx(t) for t in _tags(a, lang))


def _is_model(a: Analysis) -> bool:
    refs = a.orig.meta.get("refs") or []
    return bool(refs) and all(h.get("lib") == MODEL_ID for h in refs)


def _n(v, nd, lang):
    return num(v, nd, lang) if v is not None and np.isfinite(v) else "--"


def _ynd(sp):
    return 1 if sp.yunit in ("T", "R") else 3


def _uses(a: Analysis, op, **kw):
    for st in a.state.get("pipeline") or []:
        if st.get("op") == op and all(st.get(k, None) == v for k, v in kw.items()):
            return True
    return False


def _uses_sg(a: Analysis) -> bool:
    """Savitzky-Golay im Protokoll: Glätten mit Verfahren "sg" (Standard, wenn nichts angegeben) oder eine Ableitung."""
    return any(st.get("op") == "deriv" or (st.get("op") == "smooth" and st.get("method", "sg") == "sg")
               for st in a.state.get("pipeline") or [])


def _uses_mean(a: Analysis) -> bool:
    return any(st.get("op") == "smooth" and st.get("method") == "mean" for st in a.state.get("pipeline") or [])


def _data_cite(b: Bundle, a: Analysis, fname: str, raw_len: int, lang: str, key: str):
    sp = a.orig
    fmt = sp.meta.get("format", "")
    note = f"{fmt}, {sp.x[-1]:.0f}–{sp.x[0]:.0f} cm-1, {len(sp.x)} Punkte" if lang == "de" else \
        f"{fmt}, {sp.x[-1]:.0f}–{sp.x[0]:.0f} cm-1, {len(sp.x)} points"
    d = sp.meta.get("dataset") or {}
    if d.get("share"):                                  # DP-13
        note += f", {'Datensatz' if lang == 'de' else 'dataset'} {d['share']} v{d.get('version')}"
    b.add_citation(key, "misc", title=tex_escape(a.name), howpublished=tex_escape(fname),
                   note=tex_escape(note + f", {raw_len / 1024:.0f} KiB"))
    return key


def _ds_sentence(a: Analysis, lang: str, named: bool = False) -> str:
    """DP-13: Herkunft eines Spektrums aus einem Datensatz der Datenaufbereitung (ID, Version, Spalten)."""
    d = (a.orig.meta or {}).get("dataset") or {}
    if not d.get("share"):
        return ""
    n = int(d.get("excluded") or 0)
    col = ((d.get("columns") or {}).get("y") or {}).get("name")
    if lang == "de":
        s = (f"Das Spektrum{' ' + a.name if named else ''} stammt aus dem Datensatz „{d.get('title') or d['share']}“ "
             f"(ID {d['share']}, Version {d.get('version')}{', Spalte ' + col if col else ''}) des Moduls Datenaufbereitung")
        if d.get("x_note"):
            s += "; die Wellenzahlen wurden aus Wellenlängen berechnet (1/λ)"
        s += f"; {n} als ausgeschlossen markierte Zeile{'n' if n != 1 else ''} blieb{'en' if n != 1 else ''} unberücksichtigt." if n else "."
    else:
        s = (f"The spectrum{' ' + a.name if named else ''} comes from dataset “{d.get('title') or d['share']}” "
             f"(ID {d['share']}, version {d.get('version')}{', column ' + col if col else ''}) of the Data Purification module")
        if d.get("x_note"):
            s += "; wavenumbers were calculated from wavelengths (1/λ)"
        s += f"; {n} row{'s' if n != 1 else ''} marked as excluded {'were' if n != 1 else 'was'} left out." if n else "."
    return tx(s)


def _regions(a: Analysis):
    return [(r["lo"], r["hi"], r["name"]) for r in a.bands if r.get("area") is not None]


def _with_lib(h: dict) -> dict:
    """Ältere gespeicherte Treffer ohne Bibliothekskennung: Modellbibliothek am Namen erkennen."""
    if not h.get("lib") and "Modell" in (h.get("lib_name") or ""):
        h["lib"] = MODEL_ID
    return h


def _search_parts(a: Analysis):
    s = a.state.get("search") or {}
    hits = [_with_lib(h) for h in s.get("hits") or []]
    q = arr(s.get("query"))
    for h in hits:
        if h.get("y") is not None:
            h["y"] = arr(h["y"])
    return s, hits, q


def _mix_parts(a: Analysis):
    m = a.state.get("mixture") or {}
    if not m.get("components"):
        return None
    out = dict(m)
    out["fit"] = arr(m.get("fit"))
    out["residual"] = arr(m.get("residual"))
    out["query"] = arr(m.get("query"))
    out["components"] = [_with_lib(dict(c, y=arr(c.get("y")))) for c in m["components"]]
    return out


def _draw(fn, *args, **kw):
    """A figure as a function (labcompose): drawn when written, and again with other choices or as a panel."""
    def make(show=None, options=None):
        return fn(*args, show=show, options=options, **kw)
    return make


# IN-11: die Punkte hinter jeder Abbildung als Datensatz (CSV-Export, Diagramme). Achsentitel sind LaTeX.
LAB_WN = r"$\tilde\nu$ [" + CM + "]"
YCOL = {"A": "A", "T": "T_pct", "R": "R_pct", "KM": "KM"}


def _lab_norm(lang: str) -> str:
    return "Absorbanz, normiert" if lang == "de" else "Absorbance, normalised"


def _cell(v):
    """Eine Zahl für die CSV; fehlend oder nicht endlich bleibt die Zelle leer."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def _columns(*cols, step: int = 1) -> list:
    """Zeilen aus Spalten verschiedener Länge (je Spalte jeder step-te Punkt); fehlende Werte als leere Zellen."""
    cols = [[] if c is None else np.asarray(c, float).ravel()[::step] for c in cols]
    n = max((len(c) for c in cols), default=0)
    return [[_cell(c[i]) if i < len(c) else None for c in cols] for i in range(n)]


def _search_data(b: Bundle, pid: str, q, drawn: list, n: str, lang: str):
    """fig_search: normierte Probe und die gezeichneten Treffer über dem Suchraster (ohne den Versatz der Zeichnung)."""
    de = lang == "de"
    head, cols, names = ["wn_cm1", "sample_norm"], [GRID, q], []
    for i, h in enumerate(drawn, 1):
        head.append(f"hit{i}_norm")
        cols.append(h["y"])
        names.append(f"hit{i}\\_norm = {tx(h.get('name') or i)}")
    b.add_data_csv(f"suche{pid}-daten", head, _columns(*cols),
                   (f"Bibliothekssuche {n}: normierte Absorbanz der Probe und der gezeichneten Treffer; " if de else
                    f"Library search {n}: normalised absorbance of the sample and of the drawn hits; ") + "; ".join(names) + ".",
                   labels={"wn_cm1": LAB_WN, **{h: _lab_norm(lang) for h in head[1:]}},
                   plot={"x": "wn_cm1", "y": "sample_norm", "xdir": "reverse"})


def _mix_data(b: Bundle, pid: str, mix: dict, n: str, lang: str):
    """fig_mixture: Probe, angepasste Mischung, Beitrag jeder Komponente und Rest über dem Suchraster."""
    de = lang == "de"
    q = np.asarray(mix["query"], float)
    fit = mix.get("fit")
    head = ["wn_cm1", "sample_norm", "fit_norm"]
    cols = [GRID, q, None if fit is None else np.where(np.isfinite(q), np.asarray(fit, float), np.nan)]
    names = []
    for i, c in enumerate(mix.get("components") or [], 1):
        head.append(f"comp{i}_norm")
        cols.append(c.get("y"))
        names.append(f"comp{i}\\_norm = {tx(c.get('name') or i)} ({num(100 * c['frac'], 0, lang)}~\\%)")
    head.append("residual")
    cols.append(mix.get("residual"))
    b.add_data_csv(f"mischung{pid}-daten", head, _columns(*cols),
                   (f"Mischungsanalyse {n}: Probe, Anpassung, Beitrag jeder Komponente (Flächenanteil) und Rest; " if de else
                    f"Mixture analysis {n}: sample, fit, contribution of each component (area share) and residual; ")
                   + "; ".join(names) + ".",
                   labels={"wn_cm1": LAB_WN, **{h: _lab_norm(lang) for h in head[1:-1]},
                           "residual": "Rest" if de else "Residual"},
                   plot={"x": "wn_cm1", "y": "sample_norm", "xdir": "reverse"})


def _fit_data(b: Bundle, i: int, pid: str, fr: dict, n: str, lang: str):
    """fig_fit: Messung, Summe der Banden, jede Bande (nummeriert wie in der Tabelle) und Rest; die Basislinie, falls linear."""
    de = lang == "de"
    x, y, fit = (np.asarray(fr[k], float) for k in ("x", "y", "fit"))
    bands = sorted(zip(fr.get("bands") or [], fr.get("components") or []), key=lambda t: -t[0]["center"])
    head = ["wn_cm1", "data", "fit"] + [f"band{j}" for j in range(1, len(bands) + 1)]
    cols = [x, y, fit] + [cv for _, cv in bands]
    yl = tx(ylabel(fr.get("basis", "A"), lang))
    labels = {"wn_cm1": LAB_WN, **{h: yl for h in head[1:]}}
    if fr.get("baseline") == "linear" and fr.get("baseline_curve") is not None:
        head.append("baseline")
        cols.append(fr["baseline_curve"])
        labels["baseline"] = yl
    head.append("residual")
    cols.append(y - fit)
    labels["residual"] = "Rest" if de else "Residual"
    names = "; ".join(f"band{j} = {num(bd['center'], 1, lang)}~" + CM for j, (bd, _) in enumerate(bands, 1))
    rng = f"{num(fr['hi'], 0, lang)}--{num(fr['lo'], 0, lang)}~" + CM
    b.add_data_csv(f"anpassung{i}{pid}-daten", head, _columns(*cols),
                   (f"Bandenanpassung {i} von {n} ({rng}, {SHAPE_NAME[fr['shape']][0]}): Messung, Summe der Banden, "
                    "Einzelbanden und Rest; " if de else
                    f"Band fit {i} of {n} ({rng}, {SHAPE_NAME[fr['shape']][1]}): data, sum of the bands, single bands and "
                    "residual; ") + names + ".",
                   labels=labels, plot={"x": "wn_cm1", "y": "data", "xdir": "reverse"})


def _compare_data(b: Bundle, analyses: list, lang: str):
    """Vergleich der Spektren: je Probe eigene Spalten (ohne den Versatz der gestapelten Zeichnung, höchstens etwa 4000 Punkte)."""
    de = lang == "de"
    head, cols, labels, names = [], [], {}, []
    for i, (a, _, _) in enumerate(analyses, 1):
        sp = a.sp
        step = max(1, len(sp.x) // 4000)
        yc = f"{YCOL.get(sp.yunit, 'y')}_{i}"
        head += [f"wn_cm1_{i}", yc]
        cols += [np.asarray(sp.x, float)[::step], np.asarray(sp.y, float)[::step]]
        labels.update({f"wn_cm1_{i}": LAB_WN, yc: tx(ylabel(sp.yunit, lang))})
        names.append(f"{i} = {tx(a.name)}")
    b.add_data_csv("vergleich-daten", head, _columns(*cols),
                   ("FTIR-Spektren im Vergleich, je Probe eigene Spalten; " if de else "FTIR spectra compared, columns per sample; ")
                   + "; ".join(names) + ".",
                   labels=labels, plot={"x": "wn_cm1_1", "y": head[1], "xdir": "reverse"})


def _spec_extra(a: Analysis, lang: str) -> dict:
    """What the spectrum figure can show besides the curve, all of it computed already. A missing value has no entry."""
    de = lang == "de"
    L = T[lang]
    sp = a.sp
    q = QA.assess(sp.x, sp.y, sp.yunit)
    rows = {}
    if a.peaks:
        top = max(a.peaks, key=lambda p: p["prom"])          # as the value "peak1"
        rows["k.n"] = [f"{L['npeaks']}: {len(a.peaks)}"]
        rows["k.top"] = [f"{L['strongest'][:1].upper()}{L['strongest'][1:]}: {C._fmt(top['x'], lang)} cm⁻¹"]
    if q["snr"] is not None:
        rows["k.snr"] = [f"S/N ≈ {C._fmt(q['snr'], lang)}"]
    areas = [r for r in a.bands if r.get("area") is not None]
    if areas:
        word = "Fläche" if de else "area"
        rows["k.flaechen"] = [f"{r['name']}: {word} {C._fmt(r['area'], lang, 3)}"
                              + (f" ({ylabel(r['basis'], lang)})" if sp.yunit in PK.AREA_BASIS else "") for r in areas]
    ratios = [r for r in a.ratios if r.get("value") is not None and np.isfinite(r["value"])]
    if ratios:
        rows["k.verhaeltnisse"] = [f"{L['ratio']} {r['name']}: {C._fmt(r['value'], lang, 3)}" for r in ratios]
    classes = (a.groups or {}).get("classes") or []
    lines = []
    for v in ("wahrscheinlich", "möglich"):
        names = [c["name"] for c in classes if c["verdict"] == v]
        if names:
            word = L["verdict"][v]
            lines.append(textwrap.fill(f"{word[:1].upper()}{word[1:]}: " + ", ".join(names), 58))
    if lines:
        rows["k.gruppen"] = lines
    return {"rows": rows, "noisy": [list(r) for r in q["noisy"]],
            "absent": [list(x["range"]) for x in (a.groups or {}).get("absent") or []],
            "positions": [r["pos"] for r in areas if r.get("pos") is not None]}


def _spec_parts(a: Analysis, lang: str, L: dict, tab_cites, extra: dict) -> list:
    """Everything the spectrum figure can show. "banden" and "flaechen" are on as before, the rest is off until chosen."""
    de = lang == "de"
    G = {"b": "Banden" if de else "Bands", "f": "Bandenflächen" if de else "Band areas",
         "q": "Qualität und Gruppen" if de else "Quality and groups", "k": "Kennzahlen in der Legende" if de else "Key figures in the legend"}
    pk = ["banden", "rauschen"]

    def part(pid, label, group, caption="", steps=(), parent="", hint="", cites=None):
        return {"id": pid, "label": label, "group": G[group], "off": True, "caption": caption, "steps": list(steps),
                "parent": parent, "hint": hint, "cites": cites or []}
    out = []
    if a.peaks:
        out.append({"id": "banden", "label": "Banden" if de else "Bands", "group": G["b"], "steps": pk,
                    "caption": L["fig_spec_pk"].split(" ", 2)[2]})
        out.append(part("banden.punkte", "Punkte an den Banden" if de else "Points at the bands", "b",
                        "Punkten an den Bandenlagen" if de else "points at the band positions", pk))
        out.append(part("banden.nr", "Nummern wie in der Tabelle" if de else "Numbers as in the table", "b",
                        "den Bandennummern" if de else "the band numbers", pk))
        if any(p.get("fwhm") is not None and np.isfinite(p["fwhm"]) for p in a.peaks):
            out.append(part("banden.fwhm", "Halbwertsbreiten" if de else "Band widths (FWHM)", "b",
                            "den Halbwertsbreiten (FWHM in " + CM + ")" if de else "the full widths at half maximum (FWHM in " + CM + ")", pk))
        if any(p.get("assign") for p in a.peaks):
            out.append(part("banden.zuordnung", "Mögliche Zuordnungen" if de else "Possible assignments", "b",
                            "möglichen Zuordnungen (Vorschläge)" if de else "possible assignments (suggestions)", pk,
                            hint="Erster Vorschlag der Korrelationstabelle, kurz; voller Wortlaut in der Bandentabelle" if de else
                                 "First suggestion of the correlation table, short; full wording in the table of bands",
                            cites=tab_cites))
    if _regions(a):
        out.append({"id": "flaechen", "label": "Bandenflächen" if de else "Band areas", "group": G["f"], "steps": ["flaechen"]})
        if extra["positions"]:
            out.append(part("flaechen.lage", "Lage des Maximums" if de else "Position of the maximum", "f",
                            "der Lage des Maximums je Bereich" if de else "the position of the maximum in each range", ["flaechen"],
                            parent="flaechen"))
    if extra["noisy"]:
        out.append(part("qa.rauschen", "Verrauschte Bereiche" if de else "Noisy ranges", "q",
                        "den verrauschten Bereichen (schraffiert)" if de else "the noisy ranges (hatched)", ["rauschen"],
                        hint="Bleiben bei Bandensuche, Gruppen und Suche unberücksichtigt" if de else
                             "Ignored for band picking, groups and search"))
    if extra["absent"]:
        out.append(part("gruppen.fehlend", "Bereiche ohne Schlüsselbande" if de else "Ranges without a key band", "q",
                        "den Bereichen ohne Schlüsselbande" if de else "the ranges without a key band", pk))
    rows = extra["rows"]
    names = {"k.n": ("Anzahl Banden", "Number of bands", pk), "k.top": ("Stärkste Bande", "Strongest band", pk),
             "k.snr": ("Signal-Rausch-Verhältnis", "Signal-to-noise ratio", ["rauschen"]),
             "k.flaechen": ("Bandenflächen", "Band areas", ["flaechen"]),
             "k.verhaeltnisse": ("Bandenverhältnisse", "Band ratios", ["flaechen"]),
             "k.gruppen": ("Funktionelle Gruppen", "Functional groups", pk)}
    for k, (nde, nen, st) in names.items():
        if k in rows:
            # the groups name their source, so their words carry the citation
            word = ("den Hinweisen auf funktionelle Gruppen" if de else "the indications of functional groups") if k == "k.gruppen" else ""
            out.append(part(k, nde if de else nen, "k", word, st, hint="Steht in der Legende" if de else "Shown in the legend",
                            cites=tab_cites if k == "k.gruppen" else None))
    return out


def _spec_presets(parts: list, lang: str) -> list:
    de = lang == "de"
    have = {p["id"] for p in parts}
    sets = [("standard", "Wie vorgegeben", "As delivered", ["banden", "flaechen"]),
            ("kurve", "Nur das Spektrum", "Spectrum only", []),
            ("banden", "Banden im Detail", "Bands in detail", ["banden", "banden.punkte", "banden.nr", "banden.fwhm"]),
            ("zuordnung", "Banden mit Zuordnung", "Bands with assignment", ["banden", "banden.punkte", "banden.zuordnung", "k.gruppen"]),
            ("flaechen", "Bandenflächen", "Band areas", ["flaechen", "flaechen.lage", "k.flaechen", "k.verhaeltnisse"]),
            ("qualitaet", "Signalqualität", "Signal quality", ["banden", "qa.rauschen", "k.snr"])]
    out = []
    for pid, nde, nen, on in sets:
        keep = [x for x in on if x in have]
        if pid == "kurve" or len(keep) >= (1 if pid == "standard" else 2):
            out.append({"id": pid, "label": nde if de else nen, "on": keep})
    return out if have else []


def _ref_parts(extra: dict, lang: str) -> list:
    """Layers over a search or mixture figure: the bands of the sample and, for the search, the noisy ranges."""
    de = lang == "de"
    out = []
    g = "Probe" if de else "Sample"
    if extra.get("bands"):
        out.append({"id": "probe.banden", "label": "Banden der Probe" if de else "Bands of the sample", "group": g, "off": True,
                    "caption": "den Bandenlagen der Probe" if de else "the band positions of the sample",
                    "steps": ["banden", "rauschen"]})
    if extra.get("noisy"):
        out.append({"id": "qa.rauschen", "label": "Verrauschte Bereiche" if de else "Noisy ranges", "group": g, "off": True,
                    "caption": "den verrauschten Bereichen (schraffiert)" if de else "the noisy ranges (hatched)",
                    "steps": ["rauschen"]})
    return out


def _fit_parts(fr: dict, lang: str) -> list:
    """Everything a band-fit figure can show. "summe" and "banden" are on as before, the rest is off until chosen."""
    de = lang == "de"
    G = {"c": "Kurven" if de else "Curves", "z": "Bandenzentren" if de else "Band centres",
         "k": "Kennzahlen in der Legende" if de else "Key figures in the legend"}
    out = [{"id": "summe", "label": "Summe der Banden" if de else "Sum of the bands", "group": G["c"]},
           {"id": "banden", "label": "Einzelbanden" if de else "Single bands", "group": G["c"]}]
    if fr.get("baseline") == "linear":
        out.append({"id": "basis", "label": "Basislinie der Anpassung" if de else "Baseline of the fit", "group": G["c"], "off": True,
                    "caption": "der angepassten Basislinie" if de else "the fitted baseline"})
    out.append({"id": "zentren", "label": "Bandenzentren" if de else "Band centres", "group": G["z"], "off": True,
                "caption": "den Bandenzentren (punktiert)" if de else "the band centres (dotted)"})
    out.append({"id": "zentren.text", "label": "Beschriftung" if de else "Label", "group": G["z"], "off": True, "parent": "zentren",
                "hint": "Was dort steht, wählt „Beschriftung der Zentren“" if de else "“Label of the centres” chooses what it says"})
    rows = C.fit_rows(fr, lang)
    names = {"k.r2": ("Bestimmtheitsmass R²", "Coefficient of determination R²"),
             "k.rmse": ("Standardabweichung des Rests", "Standard deviation of the residual"),
             "k.banden": ("Lage, FWHM und Fläche je Bande", "Position, FWHM and area per band")}
    for k, (nde, nen) in names.items():
        if k in rows:
            out.append({"id": k, "label": nde if de else nen, "group": G["k"], "off": True,
                        "hint": "Steht in der Legende" if de else "Shown in the legend"})
    return out


def _fit_options(lang: str) -> list:
    de = lang == "de"
    return [{"id": "wert", "label": "Beschriftung der Zentren" if de else "Label of the centres", "default": "nr",
             "choices": [["nr", "Nummer" if de else "Number"], ["lage", "Lage" if de else "Position"],
                         ["fwhm", "Halbwertsbreite" if de else "FWHM"], ["flaeche", "Fläche" if de else "Area"]]}]


def _fit_presets(lang: str) -> list:
    de = lang == "de"
    return [{"id": "standard", "label": "Wie vorgegeben" if de else "As delivered", "on": ["summe", "banden"]},
            {"id": "zerlegung", "label": "Zerlegung mit Zentren" if de else "Decomposition with centres",
             "on": ["summe", "banden", "basis", "zentren", "zentren.text"]},
            {"id": "guete", "label": "Güte der Anpassung" if de else "Quality of the fit", "on": ["summe", "k.r2", "k.rmse"]}]


def _single(b: Bundle, a: Analysis, fname: str, raw_len: int, lang: str, inc: dict, prefix: str = ""):
    L = T[lang]
    n = tx(a.name)
    sp = a.sp
    yl = ylabel(sp.yunit, lang)
    cites = {}
    if inc.get("citations", True):
        cites["data"] = _data_cite(b, a, fname, raw_len, lang, f"data-{b.slug}{('-' + prefix) if prefix else ''}")
        if a.peaks or a.groups:
            cites["tab"] = ",".join([_cite(b, "socrates2001"), _cite(b, "silverstein2014")])
        # Savitzky-Golay nur, wo es verwendet wird: Glätten mit SG (auch ohne Angabe: Standard), Ableitung, und die
        # Rauschschätzung für S/N (Rest einer SG-Glättung); der gleitende Mittelwert hat keine Quelle
        if _uses_sg(a) or QA.assess(a.sp.x, a.sp.y, a.sp.yunit)["snr"] is not None:
            cites["sg"] = _cite(b, "savitzky1964")
        if _uses(a, "baseline", method="als"):
            cites["als"] = _cite(b, "eilers2005")
        if _uses(a, "baseline", method="poly"):
            cites["poly"] = _cite(b, "lieber2003")
        if _uses(a, "atr"):
            cites["atr"] = _cite(b, "harrick1967")
        if any("error" not in fr for fr in a.fits):
            cites["lm"] = _cite(b, "marquardt1963")
    s, hits, q = _search_parts(a)
    mix = _mix_parts(a)
    if mix and inc.get("citations", True):
        cites["nnls"] = _cite(b, "lawson1974")
    self_refs = a.orig.meta.get("refs") or []      # das Spektrum ist (oder enthält) eine Bibliotheksreferenz
    comps = list((mix or {}).get("components") or [])
    drawn = [h for h in hits if h.get("y") is not None][:3]     # wie C.fig_search
    rk = {}                                                      # Literaturangaben je Bestandteil
    if inc.get("citations", True):
        rk = {"self": ref_keys(b, self_refs, lang), "drawn": ref_keys(b, drawn, lang),
              "hits": ref_keys(b, hits[:10], lang), "mix": ref_keys(b, comps, lang)}
        used = list(hits[:10]) + comps + list(self_refs)
        os_keys = [k for h in used if str(h.get("lib")).startswith("openspecy") for k in ref_keys(b, [h], lang)]
        if os_keys:
            cites["openspecy"] = "cowger2021,openspecy2025"
            origins = [k for k in cite_keys(os_keys) if k not in ("cowger2021", "openspecy2025")]
            if origins:
                cites["origins"] = ",".join(origins)
        if any(h.get("lib") == MODEL_ID for h in used):
            cites["model"] = MODEL_KEY
        own = cite_keys([ref_keys(b, [h], lang) for h in used if h.get("lib") not in (MODEL_ID, None, "") and not str(h.get("lib")).startswith("openspecy")])
        if own:
            cites["own"] = ",".join(own)
        if rk["self"]:
            cites["self"] = ",".join(rk["self"])
    algo = ALGOS.get(s.get("algo", "corr"), ALGOS["corr"])[0 if lang == "de" else 1]
    pid = prefix
    if inc.get("figures", True):
        de = lang == "de"
        who = f" {a.name}" if prefix else ""
        extra = _spec_extra(a, lang)
        series = [{"name": _label(a, lang), "x": sp.x, "y": sp.y}]
        # was abschaltbar ist: Banden, Bandenflächen, je Treffer und Komponente die eigene Referenz mit ihrer Quelle;
        # dazu, was bis zur Wahl aus bleibt (siehe _spec_parts)
        sparts = _spec_parts(a, lang, L, cites.get("tab"), extra)
        # no spread=True here: it can move a wavenumber label of the default view (a band at the edge of the spectrum);
        # the Customise window still offers it
        b.add_figure(_draw(C.fig_spectra, series, sp.yunit, lang, peaks=a.peaks, regions=_regions(a), extra=extra),
                     f"spektrum{pid}", L["fig_spec"].format(n=n, pk="{parts}"), width="0.9", dpi=150,
                     cites=rk.get("self"), steps=[], parts=sparts, presets=_spec_presets(sparts, lang),
                     name=("Spektrum" if de else "Spectrum") + who)
        if len([r for r in a.bands if r.get("area") is not None]) >= 2:
            b.add_panel(_draw(C.fig_band_values, [r for r in a.bands if r.get("area") is not None], lang), f"flaechen-werte{pid}",
                        ("Bandenflächen als Balken" if de else "Band areas as bars") + who,
                        f"{{opt:wert}} der Banden von {n}{{parts}}." if de else f"{{opt:wert}} of the bands of {n}{{parts}}.",
                        steps=["flaechen"], parts_lead=", mit" if de else ", with",
                        parts=[{"id": "balken", "label": "Balken" if de else "Bars"},
                               {"id": "werte", "label": "Zahlenwerte" if de else "Values", "off": True}],
                        options=[{"id": "wert", "label": "Kennwert" if de else "Value", "default": "area",
                                  "choices": [["area", "Fläche" if de else "Area"], ["height", "Höhe" if de else "Height"]]}],
                        spread=True)
        if hits and q is not None and drawn:
            ref_x = {"bands": [p["x"] for p in a.peaks], "noisy": extra["noisy"],
                     "rows": {"k.weitere": C.more_hits(hits, lang)} if C.more_hits(hits, lang) else {}}
            hparts = [{"id": f"treffer{i}", "label": h.get("name") or f"{i}", "cites": ref_keys(b, [h], lang) if rk else [],
                       "group": "Treffer" if de else "Hits"} for i, h in enumerate(drawn, 1)]
            hparts += _ref_parts(ref_x, lang)
            if ref_x["rows"]:
                rest = [h for h in hits[:10] if not any(h is d for d in drawn)]
                hparts.append({"id": "k.weitere", "label": "Weitere Treffer (ohne Kurve)" if de else "Further hits (no curve)",
                               "group": "Kennzahlen in der Legende" if de else "Key figures in the legend", "off": True,
                               "cites": ref_keys(b, rest, lang) if rk else [],
                               "hint": "Rang, Name und HQI der übrigen Treffer der Tabelle" if de else
                                       "Rank, name and HQI of the other hits of the table"})
            b.add_figure(_draw(C.fig_search, GRID, q, hits, lang, a.name, extra=ref_x), f"suche{pid}",
                         L["fig_search"].format(n=n, a=tex_escape(algo)), width="0.9", dpi=150, steps=["suche", "rauschen"],
                         parts=hparts, parts_lead=", mit" if de else ", with",
                         name=("Bibliothekssuche" if de else "Library search") + who)
            if inc.get("data", True):
                _search_data(b, pid, q, drawn, n, lang)
        for i, fr in enumerate(_fits_ok(a), 1):
            cap = ((f"Bandenanpassung von {n} im Bereich {num(fr['hi'], 0, lang)}--{num(fr['lo'], 0, lang)}~" + CM +
                    f" ({SHAPE_NAME[fr['shape']][0]}): Messung{{?summe|, Summe der Banden (gestrichelt)}}{{?banden|, Einzelbanden}} und Rest.")
                   if lang == "de" else
                   (f"Band fit of {n} between {num(fr['hi'], 0, lang)} and {num(fr['lo'], 0, lang)}~" + CM +
                    f" ({SHAPE_NAME[fr['shape']][1]}): data{{?summe|, sum of the bands (dashed)}}{{?banden|, single bands}} and residual."))
            b.add_figure(_draw(C.fig_fit, fr, lang, a.name), f"anpassung{i}{pid}", cap, width="0.9", dpi=150, steps=["anpassung"],
                         cites=[cites["lm"]] if "lm" in cites else None, parts=_fit_parts(fr, lang),
                         parts_lead=", mit" if de else ", with", options=_fit_options(lang), spread=True,
                         presets=_fit_presets(lang), name=(f"Bandenanpassung {i}" if de else f"Band fit {i}") + who)
            if inc.get("data", True):
                _fit_data(b, i, pid, fr, n, lang)
        if mix and mix["query"] is not None:
            mix_x = {"bands": [p["x"] for p in a.peaks]}
            mparts = [{"id": f"komponente{i}", "label": c.get("name") or f"{i}", "cites": ref_keys(b, [c], lang) if rk else [],
                       "group": "Komponenten" if de else "Components"} for i, c in enumerate(mix["components"], 1)]
            mparts += _ref_parts(mix_x, lang)
            b.add_figure(_draw(C.fig_mixture, GRID, mix["query"], mix, lang, a.name, extra=mix_x), f"mischung{pid}",
                         L["fig_mix"].format(n=n), width="0.9", dpi=150, steps=["mischung"], parts=mparts,
                         parts_lead=", mit" if de else ", with", name=("Mischungsanalyse" if de else "Mixture analysis") + who)
            if inc.get("data", True):
                _mix_data(b, pid, mix, n, lang)
            if len(mix["components"]) >= 2:
                b.add_panel(_draw(C.fig_shares, mix["components"], lang), f"mischung-anteile{pid}",
                            ("Flächenanteile als Balken" if de else "Area shares as bars") + who,
                            (f"Flächenanteile der Komponenten von {n} am angepassten Spektrum (spektraler Beitrag, keine Massen- "
                             "oder Volumenanteile){parts}." if de else
                             f"Area shares of the components of {n} in the fitted spectrum (spectral contribution, not mass or "
                             "volume fractions){parts}."),
                            cites=rk.get("mix"), steps=["mischung"], parts_lead=", mit" if de else ", with",
                            parts=[{"id": "balken", "label": "Balken" if de else "Bars"},
                                   {"id": "werte", "label": "Zahlenwerte" if de else "Values", "off": True}], spread=True)
    if inc.get("tables", True):
        if a.peaks:
            head = [h.replace("{y}", tx(yl)) for h in L["h_peaks"]]
            rows = []
            for i, p in enumerate(a.peaks, 1):
                rows.append([str(i), num(p["x"], 0, lang), num(p["y"], _ynd(sp), lang), p["strength"] + (" br" if p.get("shape") else ""),
                             _n(p["fwhm"], 0, lang), tx((p.get("assign") or ["–"])[0])])
            pnote = ""
            if sp.yunit in PK.AREA_BASIS:
                pnote = ("Halbwertsbreiten aus der in " + tx(ylabel(PK.AREA_BASIS[sp.yunit], lang)) + " umgerechneten Kurve."
                         if lang == "de" else
                         "FWHM from the curve converted to " + tx(ylabel(PK.AREA_BASIS[sp.yunit], lang)).lower() + ".")
            b.add_table(f"peaks{pid}", booktabs(head, rows, align="rrrlrp{5.6cm}", small=True, escape_header=False),
                        L["tab_peaks"].format(n=n), notes=pnote, steps=["banden", "rauschen"])
        if a.groups and a.groups.get("classes"):
            rows = [[tx(c["name"]), L["verdict"][c["verdict"]], f"{c['found']}/{c['needed']}"]
                    for c in a.groups["classes"] if c["verdict"] != "unwahrscheinlich"]
            if rows:
                notes = " ".join(tx(x["text"]) for x in a.groups.get("absent", []))
                b.add_table(f"gruppen{pid}", booktabs(L["h_groups"], rows, align="p{6.5cm}p{4.5cm}r", small=True), L["tab_groups"].format(n=n), notes=notes,
                            steps=["banden", "rauschen"])
        cell = (lambda h: tx(C.ref_tag(h, lang)) + (cite(ref_keys(b, [h], lang)) if rk else ""))  # noqa: E731
        if hits:
            rows = [[str(h.get("rank", i + 1)), tx(h["name"]), cell(h), num(h["hqi"], 1, lang)]
                    for i, h in enumerate(hits[:10])]
            hnote = " ".join(tx(f"{h.get('rank', i + 1)}. {h['name']}: {h['doubt'][lang if lang == 'en' else 'de']}")
                             for i, h in enumerate(hits[:10]) if h.get("doubt"))
            b.add_table(f"treffer{pid}", booktabs(L["h_hits"], rows, align="rp{6cm}p{4cm}r", small=True), L["tab_hits"].format(n=n, a=tex_escape(algo)),
                        cites=rk.get("hits"), notes=hnote, steps=["suche", "rauschen"])
        if mix:
            rows = [[tx(c["name"]), cell(c), num(100 * c["frac"], 0, lang)] for c in mix["components"]]
            mnote = " ".join(tx(w["de" if lang == "de" else "en"]) for w in mix.get("warnings") or [])
            b.add_table(f"mischung{pid}", booktabs(L["h_mix"], rows, align="p{6.5cm}p{4.5cm}r", small=True, escape_header=False),
                        L["tab_mix"].format(n=n, h=num(mix["hqi"], 1, lang)), cites=rk.get("mix"), notes=mnote, steps=["mischung"])
        for i, fr in enumerate(_fits_ok(a), 1):
            head = (["Nr.", r"$\tilde\nu$ [" + CM + "]", "FWHM [" + CM + "]", "Höhe", "Fläche"] if lang == "de" else
                    ["No.", r"$\tilde\nu$ [" + CM + "]", "FWHM [" + CM + "]", "Height", "Area"])
            rows = [[str(j), _pm(bd["center"], bd["u_center"], 1, lang), _pm(bd["fwhm"], bd["u_fwhm"], 1, lang),
                     _pm(bd["height"], bd["u_height"], 3, lang), _pm(bd["area"], bd["u_area"], 2, lang)]
                    for j, bd in enumerate(sorted(fr["bands"], key=lambda q: -q["center"]), 1)]
            if lang == "de":
                cap = (f"Bandenanpassung von {n} im Bereich {num(fr['hi'], 0, lang)}--{num(fr['lo'], 0, lang)}~" + CM +
                       f" ({SHAPE_NAME[fr['shape']][0]}, Standardunsicherheiten aus der Kovarianzmatrix).")
                note = (f"Bestimmtheitsmass $R^2$ = {num(fr['r2'], 5, lang)}, Standardabweichung des Rests {num(fr['rmse'], 4, lang)}, "
                        f"{fr['dof']} Freiheitsgrade; Flächen in {tx(ylabel(fr['basis'], lang))}.")
            else:
                cap = (f"Band fit of {n} between {num(fr['hi'], 0, lang)} and {num(fr['lo'], 0, lang)}~" + CM +
                       f" ({SHAPE_NAME[fr['shape']][1]}, standard uncertainties from the covariance matrix).")
                note = (f"Coefficient of determination $R^2$ = {num(fr['r2'], 5, lang)}, standard deviation of the residual "
                        f"{num(fr['rmse'], 4, lang)}, {fr['dof']} degrees of freedom; areas in {tx(ylabel(fr['basis'], lang)).lower()}.")
            b.add_table(f"anpassung{i}{pid}", booktabs(head, rows, align="rrrrr", small=True, escape_header=False), cap, notes=note,
                        cites=[cites["lm"]] if "lm" in cites else None, steps=["anpassung"])
        if a.bands:
            rows = [[tx(r["name"]), f"{num(r['hi'], 0, lang)}--{num(r['lo'], 0, lang)}", _n(r["area"], 3, lang),
                     _n(r["height"], 3, lang), _n(r["pos"], 0, lang)] for r in a.bands]
            notes = "; ".join(f"{tx(r['name'])}: {_n(r['value'], 3, lang)}" for r in a.ratios)
            if sp.yunit in PK.AREA_BASIS:            # T/R: Flächen auf Absorbanz bzw. log(1/R) gerechnet
                u_b, f_b = tx(ylabel(PK.AREA_BASIS[sp.yunit], lang)), tx(yl)
                if lang != "de":
                    u_b, f_b = u_b[:1].lower() + u_b[1:], f_b[:1].lower() + f_b[1:]
                basis = L["bands_basis"].format(u=u_b, f=f_b)
                notes = (notes + ". " if notes else "") + basis
            b.add_table(f"flaechen{pid}", booktabs(L["h_bands"], rows, align="p{5.5cm}rrrr", small=True, escape_header=False), L["tab_bands"].format(n=n), notes=notes,
                        steps=["flaechen"])
    if inc.get("values", True):
        vals = []
        k = (prefix + "-") if prefix else ""
        if a.peaks:
            vals.append((f"{k}npeaks", L["npeaks"], str(len(a.peaks)), str(len(a.peaks))))
            top = max(a.peaks, key=lambda p: p["prom"])
            vals.append((f"{k}peak1", L["strongest"], num(top["x"], 0, lang, ""), f"{top['x']:.0f} cm-1"))
        if hits:
            vals.append((f"{k}hit1", L["hit"], tx(hits[0]["name"]), hits[0]["name"]))
            vals.append((f"{k}hqi1", L["hqi"], num(hits[0]["hqi"], 1, lang), f"{hits[0]['hqi']:.1f}"))
        if mix:
            vals.append((f"{k}mixhqi", L["mixhqi"], num(mix["hqi"], 1, lang), f"{mix['hqi']:.1f}"))
        for i, r in enumerate(a.bands, 1):
            if r["area"] is not None:
                vals.append((f"{k}band{i}", tex_escape(r["name"]), num(r["area"], 3, lang), f"{r['area']:.4g}"))
        for i, r in enumerate(a.ratios, 1):
            if r["value"] is not None:
                vals.append((f"{k}ratio{i}", f"{L['ratio']} {tex_escape(r['name'])}", num(r["value"], 3, lang), f"{r['value']:.4g}"))
        for i, fr in enumerate(_fits_ok(a), 1):
            for j, bd in enumerate(sorted(fr["bands"], key=lambda q: -q["center"]), 1):
                vals.append((f"{k}fit{i}-c{j}", f"{L['fit_c']} {i}.{j}", num(bd["center"], 1, lang), f"{bd['center']:.1f}"))
                vals.append((f"{k}fit{i}-a{j}", f"{L['fit_a']} {i}.{j}", num(bd["area"], 3, lang), f"{bd['area']:.4g}"))
        if vals:
            need = {f"{k}npeaks": ["banden"], f"{k}peak1": ["banden"], f"{k}hit1": ["suche"], f"{k}hqi1": ["suche"],
                    f"{k}mixhqi": ["mischung"]}
            need.update({v[0]: ["flaechen"] for v in vals if re.fullmatch(re.escape(k) + r"(band|ratio)\d+", v[0])})
            need.update({v[0]: ["anpassung"] for v in vals if re.fullmatch(re.escape(k) + r"fit\d+-[ca]\d+", v[0])})
            b.add_values(vals, needs=need)
        if a.equations:     # eigene Gleichungen: Werte, Tabelle, abgesetzte Formeln (mit Quelle) für den Methodentext
            from labcalc import formulas as Fm
            at = b.added_mark()
            rep = Fm.to_report(b, a.equations, lang, prefix=(prefix + "-") if prefix else "", cite_prefix="eq")
            a.eq_latex = rep.get("latex", "")
            # ein Spektrum: Gleichungsblock im Methodentext; mehrere: die Formeln stehen in den Ergebnissen (build)
            for it in b.items[at[0]:]:
                if it.get("kind") == "table":
                    it["needs"] = {"steps": [] if prefix else ["gleichungen"]}
            b.needs_since(at, [] if prefix else ["gleichungen"])
    a.unc_report = None
    if a.unc and a.unc.get("results") and (inc.get("values", True) or inc.get("tables", True)):
        # \labval <id>-pm/-u/-U, Budgettabellen, Übersicht; Quellen der Angaben (z. B. Ph. Eur.) kommen über die Beiträge
        at = b.added_mark()
        a.unc_report = UC.report(b, a.unc, lang, prefix=(prefix + "-") if prefix else "")
        b.needs_since(at, ["unsicherheit"])
    if inc.get("values", True):                        # nach den bestehenden Werten: ein vorhandener Schlüssel gewinnt
        VC.add_catalogue(b, a, s, hits, mix, lang, prefix)   # alles Weitere aus Abbildungen und Tabellen, mit Gleichungen
    VC.describe_rest(b, lang, prefix, VC.run_name(a), a.equations, a)
    if inc.get("data", True):
        step = max(1, len(sp.x) // 4000)
        yname = {"A": "A", "T": "T_pct", "R": "R_pct", "KM": "KM"}.get(sp.yunit, "y")
        b.add_data_csv(f"spektrum{pid}", ["wn_cm1", yname], [[float(x), float(y)] for x, y in zip(sp.x[::step], sp.y[::step])],
                       L["data_spec"].format(n=n, y=tx(yl)), labels={"wn_cm1": r"$\tilde\nu$ [" + CM + "]", yname: tx(yl)},
                       plot={"x": "wn_cm1", "y": yname, "xdir": "reverse"})
        if a.peaks:
            b.add_data_csv(f"peaks{pid}", ["wn_cm1", yname, "fwhm_cm1"], [[p["x"], p["y"], p["fwhm"]] for p in a.peaks],
                           L["data_peaks"].format(n=n), labels={"wn_cm1": r"$\tilde\nu$ [" + CM + "]", yname: tx(yl)},
                           plot={"x": "wn_cm1", "y": yname, "style": "marks"})
    return cites, s, hits, mix, algo


def _zero_base(a: Analysis) -> bool:
    return any(isinstance(b, dict) and b.get("base") == "zero" for b in a.state.get("bands") or [])


def _read_notes(a: Analysis, lang: str) -> list[str]:
    """What the reader had to assume or was told: guessed or chosen x/y units (plain text, one sentence each)."""
    de = lang == "de"
    meta = a.orig.meta or {}
    out = []
    for w in meta.get("warnings") or []:
        if w.get("kind") in ("guess_x", "guess_y", "doubtful_reference"):
            t = re.sub(r"\s*(Falls falsch|If wrong).*$", "", str(w.get("de" if de else "en") or ""))
            if t:
                out.append(t if t.endswith(".") else t + ".")
    for key, names, de_n, en_n in (("x_unit", XUNIT_CHOICES, "x-Einheit", "x unit"), ("y_unit", YUNIT_CHOICES, "y-Einheit", "y unit")):
        v = str(meta.get(key) or "")
        if v.endswith("(gewählt)"):
            nm = names.get(v.split(" ")[0], v)
            out.append(f"Die {de_n} wurde gewählt, weil die Datei sie nicht angibt: {nm}." if de else
                       f"The {en_n} was chosen because the file does not state it: {nm}.")
    return out


def _read_t(a: Analysis, lang: str) -> str:
    return "".join(" " + tx(x) for x in _read_notes(a, lang))


def _baseline_on_tr(a: Analysis) -> bool:
    """True when a baseline step acts on a transmittance or reflectance spectrum (unit tracked through the pipeline)."""
    u = a.orig.yunit
    for st in a.state.get("pipeline") or []:
        op = st.get("op")
        if op == "baseline" and u in ("T", "R"):
            return True
        if op == "to_abs":
            u = "LR" if u == "R" else "A"
        elif op == "to_trans":
            u = "T"
        elif op == "km":
            u = "KM"
        elif op in ("deriv",):
            u = "D1" if int(st.get("order", 1) or 1) == 1 else "D2"
    return False


def _proc_text(a: Analysis, cites: dict, lang: str, named: bool = False) -> str:
    """Processing of one spectrum as sentences (steps, what the methods are based on, warnings); named: with its name."""
    c = lambda k: (r"~\cite{" + cites[k] + "}") if k in cites else ""  # noqa: E731
    steps = "; ".join(tx(x) for x in a.proc.steps)
    warn_t = " ".join(tx(w["de"] if lang == "de" else w["en"]) for w in a.proc.warnings)
    nm = tx(a.name)
    if lang == "de":
        t = (f" Bearbeitung{' von ' + nm if named else ''}: {steps}." if steps else
             (f" {nm} wurde" if named else " Das Spektrum wurde") + " unbearbeitet ausgewertet.")
        if _uses_sg(a):
            t += f" Geglättet bzw. abgeleitet wurde nach Savitzky und Golay{c('sg')}."
        if _uses_mean(a):
            t += " Der gleitende Mittelwert ist ungewichtet; an den Rändern wird mit dem Randwert aufgefüllt."
        if "als" in cites:
            t += (f" Die Basislinie wurde mit asymmetrischen kleinsten Quadraten bestimmt{c('als')}; "
                  + (r"$\lambda$ gilt je Datenpunkt." if _uses(a, "baseline", method="als", lam_ref="point") else
                     r"$\lambda$ ist auf 1~" + CM + r" Punktabstand bezogen (verwendet wird $\lambda\cdot(1/\Delta\tilde\nu)^4$ "
                     r"mit $\Delta\tilde\nu$ in " + CM + "), damit die Steifigkeit nicht vom Datenraster abhängt."))
        if "poly" in cites:
            t += f" Die Polynom-Basislinie wurde iterativ angepasst, Punkte über der Kurve jeweils auf die Kurve gesetzt{c('poly')}."
        if _baseline_on_tr(a):
            t += (" Bei Transmission und Reflexion wurde die Basislinie in Absorbanz angepasst und multiplikativ "
                  "berücksichtigt (Division durch die Basislinie, Lambert-Beer), nicht additiv in Prozent.")
        if "atr" in cites:
            t += (" Die ATR-Korrektur skaliert mit $\\tilde\\nu/\\tilde\\nu_{ref}$, weil die Eindringtiefe bei festem "
                  f"Einfallswinkel und konstanten Brechzahlen proportional zur Wellenlänge ist{c('atr')}; Brechzahlen, "
                  "Dispersion und Zahl der Reflexionen gehen nicht ein (einfache ATR-Korrektur).")
        if warn_t:
            t += " Hinweis: " + warn_t
    else:
        t = (f" Processing{' of ' + nm if named else ''}: {steps}." if steps else
             (f" {nm} was" if named else " The spectrum was") + " evaluated without processing.")
        if _uses_sg(a):
            t += f" Smoothing/derivatives followed Savitzky and Golay{c('sg')}."
        if _uses_mean(a):
            t += " The moving mean is unweighted; the ends are padded with the end values."
        if "als" in cites:
            t += (f" The baseline was estimated by asymmetric least squares{c('als')}; "
                  + (r"$\lambda$ acts per data point." if _uses(a, "baseline", method="als", lam_ref="point") else
                     r"$\lambda$ refers to a point spacing of 1~" + CM + r" (the solver uses $\lambda\cdot(1/\Delta\tilde\nu)^4$ "
                     r"with $\Delta\tilde\nu$ in " + CM + "), so the stiffness does not depend on the data spacing."))
        if "poly" in cites:
            t += f" The polynomial baseline was fitted iteratively, clipping points above the fit to the fit{c('poly')}."
        if _baseline_on_tr(a):
            t += (" For transmittance and reflectance the baseline was fitted in absorbance and applied multiplicatively "
                  "(division by the baseline, Beer-Lambert), not additively in percent.")
        if "atr" in cites:
            t += (" The ATR correction scales by $\\tilde\\nu/\\tilde\\nu_{ref}$ because the penetration depth is "
                  f"proportional to the wavelength at a fixed angle of incidence and constant refractive indices{c('atr')}; "
                  "refractive indices, dispersion and the number of reflections are not used (simple ATR correction).")
        if warn_t:
            t += " Note: " + warn_t
    return t


def _data_t(a: Analysis, cites: dict, lang: str) -> str:
    """Short description of one spectrum's data (range, points, instrument), for the items after the first."""
    de = lang == "de"
    o, meta = a.orig, a.orig.meta or {}
    src = [tx(v) for v in (meta.get("instrument"), meta.get("sampling")) if v]
    try:
        res = float(meta.get("resolution"))
        src.append(("Auflösung " if de else "resolution ") + num(res, 0 if res == int(res) else 1, lang) + "~" + CM)
    except (TypeError, ValueError):
        pass
    src = ", ".join(src)
    ck = (r"~\cite{" + cites["data"] + "}") if "data" in cites else ""
    rng = f"{num(o.x[-1], 0, lang)}--{num(o.x[0], 0, lang)}~" + CM
    if de:
        return (f"Das Spektrum {tx(a.name)}{ck} wurde im Bereich {rng} ausgewertet ({len(o.x)} Datenpunkte"
                f"{', ' + src if src else ''}).")
    return (f"Spectrum {tx(a.name)}{ck} was evaluated between {rng} ({len(o.x)} data points{', ' + src if src else ''}).")


SHAPE_NAME = {"gauss": ("Gauss", "Gaussian"), "lorentz": ("Lorentz", "Lorentzian"), "pvoigt": ("Pseudo-Voigt", "pseudo-Voigt")}


def _fits_ok(a: Analysis) -> list:
    return [fr for fr in a.fits if "error" not in fr]


def _pm(v, u, nd, lang):
    return num(v, nd, lang) + (r" $\pm$ " + num(u, nd, lang) if u is not None and np.isfinite(u) and u > 0 else "")


def _fit_t(a: Analysis, cites: dict, lang: str, named: bool = False) -> str:
    """Methods sentences for the band fits of one spectrum."""
    ok = _fits_ok(a)
    if not ok:
        return ""
    de = lang == "de"
    c = (r"~\cite{" + cites["lm"] + "}") if "lm" in cites else ""
    rngs = ", ".join(f"{num(fr['hi'], 0, lang)}--{num(fr['lo'], 0, lang)}" for fr in ok)
    shapes = sorted({SHAPE_NAME[fr["shape"]][0 if de else 1] for fr in ok})
    who = (f" von {tx(a.name)}" if de else f" of {tx(a.name)}") if named else ""
    if de:
        return (f" Überlappende Banden{who} im Bereich {rngs}~" + CM + f" wurden als Summe von {'-, '.join(shapes)}-Profilen auf einer "
                "linearen Basislinie an die Absorbanz angepasst (nichtlineare kleinste Quadrate nach Levenberg und Marquardt" + c +
                "; Parameter je Bande: Höhe, Lage, Halbwertsbreite und beim Pseudo-Voigt-Profil der Lorentz-Anteil). Die "
                "Standardunsicherheiten folgen aus der Kovarianzmatrix $s^2(J^TJ)^{-1}$; sie beschreiben die Streuung der Messwerte "
                "um das Modell, nicht die Wahl des Modells, und sind bei stark überlappenden Banden gross. Die Fläche ist das Integral "
                r"des Profils (Gauss: $h\,w\sqrt{\pi/(4\ln 2)}$, Lorentz: $h\,w\,\pi/2$, Pseudo-Voigt: Mischung beider).")
    return (f" Overlapping bands{who} in {rngs}~" + CM + f" were fitted as a sum of {', '.join(shapes)} profiles on a linear baseline "
            "to the absorbance (non-linear least squares by Levenberg and Marquardt" + c + "; parameters per band: height, "
            "position, full width at half maximum and, for pseudo-Voigt, the Lorentz share). The standard uncertainties follow "
            "from the covariance matrix $s^2(J^TJ)^{-1}$; they describe the scatter of the data around the model, not the choice "
            "of model, and are large for strongly overlapping bands. The area is the integral of the profile (Gaussian: "
            r"$h\,w\sqrt{\pi/(4\ln 2)}$, Lorentzian: $h\,w\,\pi/2$, pseudo-Voigt: mixture of both).")


def _pk_params(a: Analysis):
    if not a.peaks:
        return None
    p = (a.state.get("peaks") or {}).get("params") or {}
    return (float(p.get("prominence", 2)), float(p.get("distance", 8)), float(p.get("snr", PK.DEFAULT["snr"]) or 0))


def _pk_t(a: Analysis, lang: str) -> str:
    pr, di, sn = _pk_params(a)
    if lang == "de":
        return (f" Banden von {tx(a.name)}: lokale Maxima mit einer Prominenz von mindestens {num(pr, 1, lang)}~\\% des "
                f"Wertebereichs{', mindestens dem ' + num(sn, 0, lang) + '-fachen Rauschen' if sn else ''} und einem "
                f"Mindestabstand von {num(di, 0, lang)}~" + CM + ".")
    return (f" Bands of {tx(a.name)}: local maxima with a prominence of at least {num(pr, 1, lang)}~\\% of the data range"
            f"{', at least ' + num(sn, 0, lang) + ' times the noise' if sn else ''} and a minimum distance of "
            f"{num(di, 0, lang)}~" + CM + ".")


def _search_sig(a: Analysis, hits, algo: str):
    return (algo, tuple(sorted({str(h.get("lib_name", "")) for h in hits}))) if hits else None


def _search_t(a: Analysis, hits, algo: str, lang: str) -> str:
    libs = ", ".join(sorted({tx(h.get("lib_name", "")) for h in hits}))
    if lang == "de":
        return f" Die Bibliothekssuche für {tx(a.name)} ({tex_escape(algo)}) verglich das Spektrum mit {libs}."
    return f" The library search for {tx(a.name)} ({tex_escape(algo)}) compared the spectrum with {libs}."


def _proc_sig(a: Analysis):
    return (tuple(a.proc.steps), tuple(w["de"] for w in a.proc.warnings), tuple(_read_notes(a, "de")),
            _baseline_on_tr(a))


def compare_methods(parts: list, lang: str) -> list[str]:
    """Methods paragraphs of a comparison. parts: [(Analysis, cites, s, hits, mix, algo)]. The first spectrum gets the
    full text; every other one its data, and its processing, band parameters and search when they differ from the first
    (otherwise one sentence names the spectra that were treated alike)."""
    a0, cites0, s0, hits0, mix0, algo0 = parts[0]
    out = [_methods(a0, cites0, s0, hits0, mix0, algo0, lang)]
    same = []
    sig0, pk0, se0 = _proc_sig(a0), _pk_params(a0), _search_sig(a0, hits0, algo0)
    for a, cites, s, hits, mix, algo in parts[1:]:
        t = _data_t(a, cites, lang)
        ds = _ds_sentence(a, lang, named=True)
        t += f" {ds}" if ds else ""
        if "self" in cites:
            t += (f" Es ist bzw. enthält ein Referenzspektrum aus {_ref_libs(a, lang)}~\\cite{{{cites['self']}}}." if lang == "de" else
                  f" It is or contains a reference spectrum from {_ref_libs(a, lang)}~\\cite{{{cites['self']}}}.")
        if _proc_sig(a) == sig0:
            same.append(tx(a.name))
        else:
            t += _read_t(a, lang) + _proc_text(a, cites, lang, named=True)
        if _pk_params(a) not in (None, pk0):
            t += _pk_t(a, lang)
        if _fits_ok(a):
            t += _fit_t(a, cites, lang, named=True)
        if _search_sig(a, hits, algo) not in (None, se0):
            t += _search_t(a, hits, algo, lang)
        out.append(t + "\n")
    if same:
        lst = join_list(same, lang)
        out.append((f"Die Spektren {lst} wurden wie {tx(a0.name)} bearbeitet (gleiche Bearbeitungsschritte, Einheiten und "
                    "Hinweise zum Einlesen).\n") if lang == "de" else
                   (f"Spectra {lst} were processed like {tx(a0.name)} (same processing steps, units and reading notes).\n"))
    return out


def _methods(a: Analysis, cites: dict, s: dict, hits, mix, algo: str, lang: str) -> str:
    c = lambda k: (r"~\cite{" + cites[k] + "}") if k in cites else ""  # noqa: E731
    sp, o = a.sp, a.orig
    de = lang == "de"
    meta = o.meta
    src = [tx(v) for v in (meta.get("instrument"), meta.get("sampling")) if v]
    try:
        res = float(meta.get("resolution"))
        src.append(("Auflösung " if de else "resolution ") + num(res, 0 if res == int(res) else 1, lang) + "~" + CM)
    except (TypeError, ValueError):
        pass
    src = ", ".join(src)
    q = QA.assess(sp.x, sp.y, sp.yunit)
    pk_snr = float(((a.state.get("peaks") or {}).get("params") or {}).get("snr", PK.DEFAULT["snr"]) or 0)
    rngs = ", ".join(f"{num(hi, 0, lang)}--{num(lo, 0, lang)}" for hi, lo in q["noisy"])
    t_basis = sp.yunit in PK.AREA_BASIS and (a.bands or a.peaks)
    if de:
        noise_t = ""
        if q["snr"] is not None:
            noise_t = (f" Das Signal-Rausch-Verhältnis beträgt etwa {num(q['snr'], 0, lang)}: Höhe der stärksten Bande "
                       "(Maximum des über 12~" + CM + " gleitend gemittelten Spektrums über einer Gummiband-Basislinie) "
                       "geteilt durch die Standardabweichung des Rauschens, geschätzt aus dem Rest einer "
                       f"Savitzky-Golay-Glättung (7 Punkte, kubisch){c('sg')} als robuste Standardabweichung "
                       "(1,4826 $\\cdot$ Median der Beträge) über die ruhigen Abschnitte.")
        if rngs:
            noise_t += (f" Der verrauschte Bereich {rngs}~" + CM + " (bei Diamant-ATR absorbiert der Kristall dort selbst) "
                        "blieb bei Bandensuche, Gruppenbewertung und Bibliothekssuche unberücksichtigt.")
    else:
        noise_t = ""
        if q["snr"] is not None:
            noise_t = (f" The signal-to-noise ratio is about {num(q['snr'], 0, lang)}: height of the strongest band "
                       "(maximum of the spectrum after a 12~" + CM + " moving mean, above a rubber-band baseline) divided by "
                       "the standard deviation of the noise, estimated from the residual of a Savitzky-Golay smooth "
                       f"(7 points, cubic){c('sg')} as a robust standard deviation (1.4826 $\\cdot$ median of the "
                       "absolute values) over the quiet sections.")
        if rngs:
            noise_t += (f" The noisy region {rngs}~" + CM + " (where a diamond ATR crystal absorbs) was ignored for band "
                        "picking, functional-group rating and library search.")
    if de:
        t = (f"Das Spektrum {tx(a.name)}{c('data')} wurde im Bereich {num(o.x[-1], 0, lang)}--{num(o.x[0], 0, lang)}~" + CM +
             f" ausgewertet ({len(o.x)} Datenpunkte{', ' + src if src else ''}).")
        ds = _ds_sentence(a, lang)
        t += f" {ds}" if ds else ""
        if "self" in cites:
            t += (f" Es ist bzw. enthält ein Referenzspektrum aus {_ref_libs(a, lang)}{c('self')}"
                  + (", nicht gemessen, sondern aus Bandenlagen berechnet" if _is_model(a) else "") + ".")
        t += _read_t(a, lang) + _proc_text(a, cites, lang)
        t += step_tag("banden")
        if a.peaks:
            p = (a.state.get("peaks") or {}).get("params") or {}
            t += (f" Banden wurden als lokale Maxima mit einer Prominenz von mindestens {num(p.get('prominence', 2), 1, lang)}~\\% "
                  f"des Wertebereichs" + (f", mindestens dem {num(pk_snr, 0, lang)}-fachen Rauschen" if pk_snr else "") +
                  f" und einem Mindestabstand von {num(p.get('distance', 8), 0, lang)}~" + CM +
                  f" gesucht und anhand einer Korrelationstabelle der Gruppenfrequenzen zugeordnet{c('tab')}; unter den "
                  "passenden Tabelleneinträgen stehen solche voran, deren Form zur Bande passt und deren Gruppe die "
                  "Gruppenbewertung des ganzen Spektrums stützt. Die Zuordnungen sind Vorschläge.")
        t += step_tag("flaechen")
        if t_basis:
            t += (" Flächen, Höhen und Halbwertsbreiten wurden auf dem in " + tx(ylabel(PK.AREA_BASIS[sp.yunit], lang))
                  + " umgerechneten Spektrum bestimmt.")
        if a.bands:
            t += (" Eine Bandenfläche ist das Trapezintegral zwischen den Grenzen über einer Geraden durch die Messwerte "
                  "an den beiden Grenzpunkten" + (" (bei „über null“ über der Nulllinie)" if _zero_base(a) else "") +
                  "; die Höhe ist der grösste Abstand zu dieser Basis, die Lage der Punkt dieses Maximums.")
        if _fits_ok(a):
            t += step_tag("anpassung") + _fit_t(a, cites, lang)
        t += step_tag("rauschen") + noise_t + step_tag("suche")
        if hits:
            libs = ", ".join(sorted({tx(h.get('lib_name', '')) for h in hits}))
            t += (f" Die Bibliothekssuche ({tex_escape(algo)}) verglich das Spektrum mit {libs}; Probe und Referenzen "
                  "wurden dafür gleich vorbereitet (Absorbanz, Raster 2~" + CM + ", Gummiband-Basislinie, Maximum 1), "
                  "die Bearbeitungsschritte oben gelten nur für die Probe. Die Trefferqualität HQI reicht von 0 bis 100.")
            if s.get("algo") == "peaks":
                t += (f" Banden gelten als übereinstimmend, wenn sie höchstens {num(SR.PEAK_TOL, 0, lang)}~" + CM +
                      f" + {num(100 * SR.PEAK_TOL_REL, 1, lang)}~\\% der Wellenzahl auseinanderliegen; für Probe und "
                      "Referenzen gelten dieselben Suchparameter.")
            if any(h.get("lib") == MODEL_ID for h in hits):
                t += (f" Die Modellbibliothek{c('model')} enthält aus Literatur-Bandenlagen berechnete, keine gemessenen "
                      "Referenzspektren; Treffer daraus sind als Hinweis zu verstehen.")
            if "openspecy" in cites:
                t += (f" Die gemessenen Referenzen stammen aus der Open-Specy-Sammlung{c('openspecy')}"
                      + (f" (ursprünglich{c('origins')})" if "origins" in cites else "") + ".")
            if "own" in cites:
                t += f" Eigene Referenzen:{c('own')}."
        t += step_tag("mischung")
        if mix:
            t += (" Für die Mischungsanalyse wurde für jede Kombination der Kandidaten (bis zur gewählten Zahl von "
                  "Komponenten) das Problem der nicht-negativen kleinsten Quadrate (NNLS"
                  f"{c('nnls')}) mit freiem Achsenabschnitt exakt gelöst, durch Aufzählen aller Teilmengen. "
                  "Die angegebenen Anteile sind Flächenanteile am angepassten, normierten Absorbanzspektrum "
                  "(spektraler Beitrag), keine Massen- oder Volumenanteile.")
    else:
        t = (f"Spectrum {tx(a.name)}{c('data')} was evaluated between {num(o.x[-1], 0, lang)} and {num(o.x[0], 0, lang)}~" + CM +
             f" ({len(o.x)} data points{', ' + src if src else ''}).")
        ds = _ds_sentence(a, lang)
        t += f" {ds}" if ds else ""
        if "self" in cites:
            t += (f" It is or contains a reference spectrum from {_ref_libs(a, lang)}{c('self')}"
                  + (", calculated from band positions, not measured" if _is_model(a) else "") + ".")
        t += _read_t(a, lang) + _proc_text(a, cites, lang)
        t += step_tag("banden")
        if a.peaks:
            p = (a.state.get("peaks") or {}).get("params") or {}
            t += (f" Bands were picked as local maxima with a prominence of at least {num(p.get('prominence', 2), 1, lang)}~\\% "
                  f"of the data range" + (f", at least {num(pk_snr, 0, lang)} times the noise" if pk_snr else "") +
                  f" and a minimum distance of {num(p.get('distance', 8), 0, lang)}~" + CM +
                  f", and assigned using a correlation table of group frequencies{c('tab')}; among the matching table "
                  "entries, those whose shape fits the band and whose group is supported by the functional-group rating "
                  "of the whole spectrum come first. The assignments are suggestions.")
        t += step_tag("flaechen")
        if t_basis:
            t += (" Areas, heights and band widths were determined on the spectrum converted to "
                  + tx(ylabel(PK.AREA_BASIS[sp.yunit], lang)).lower() + ".")
        if a.bands:
            t += (" A band area is the trapezoidal integral between the limits above a straight line through the data "
                  "points at the two limits" + (" (above the zero line where “zero” was chosen)" if _zero_base(a) else "") +
                  "; the height is the largest distance from this base and the position the point of that maximum.")
        if _fits_ok(a):
            t += step_tag("anpassung") + _fit_t(a, cites, lang)
        t += step_tag("rauschen") + noise_t + step_tag("suche")
        if hits:
            libs = ", ".join(sorted({tx(h.get('lib_name', '')) for h in hits}))
            t += (f" The library search ({tex_escape(algo)}) compared the spectrum with {libs}; sample and references were "
                  "prepared the same way (absorbance, 2~" + CM + " grid, rubber-band baseline, maximum 1), the processing "
                  "steps above apply to the sample only. The hit quality index HQI ranges from 0 to 100.")
            if s.get("algo") == "peaks":
                t += (f" Bands match when they are at most {num(SR.PEAK_TOL, 0, lang)}~" + CM +
                      f" + {num(100 * SR.PEAK_TOL_REL, 1, lang)}~\\% of the wavenumber apart; sample and references use "
                      "the same band-picking parameters.")
            if any(h.get("lib") == MODEL_ID for h in hits):
                t += (f" The model library{c('model')} contains references calculated from literature band positions, not "
                      "measured spectra; its hits are indications.")
            if "openspecy" in cites:
                t += (f" Measured references are from the Open Specy collection{c('openspecy')}"
                      + (f" (originally{c('origins')})" if "origins" in cites else "") + ".")
            if "own" in cites:
                t += f" Own references:{c('own')}."
        t += step_tag("mischung")
        if mix:
            t += (" For the mixture analysis, the non-negative least-squares problem (NNLS"
                  f"{c('nnls')}) with a free intercept was solved exactly for every combination of candidates (up to the "
                  "chosen number of components) by enumerating all subsets. The shares given are area "
                  "shares of the fitted, normalised absorbance spectrum (spectral contribution), not mass or volume fractions.")
    ut = UC.methods_text(a.unc, getattr(a, "unc_report", None), lambda ks: cite(ks) if ks else "", lang)
    if ut:                                             # Messunsicherheit: Verfahren, Rauschen, Modelle
        t += step_tag("unsicherheit") + " " + ut
    return t + "\n"


_RESULT_STEPS = ["banden", "flaechen", "rauschen", "suche", "mischung", "unsicherheit"]


def _results(a: Analysis, hits, mix, lang: str, slug: str, prefix: str) -> str:
    de = lang == "de"
    k = (prefix + "-") if prefix else ""
    parts = []
    if a.peaks:
        top = sorted(a.peaks, key=lambda p: -p["prom"])[:5]
        lst = ", ".join(num(p["x"], 0, lang) for p in sorted(top, key=lambda p: -p["x"]))
        parts.append((f"Das Spektrum von {tx(a.name)} zeigt \\labval{{{slug}}}{{{k}npeaks}} Banden; die stärksten liegen bei {lst}~" + CM + ".")
                     if de else (f"The spectrum of {tx(a.name)} shows \\labval{{{slug}}}{{{k}npeaks}} bands; the strongest are at {lst}~" + CM + "."))
    if a.groups and a.groups.get("classes"):
        likely = [tx(c["name"]) for c in a.groups["classes"] if c["verdict"] == "wahrscheinlich"][:5]
        if likely:
            parts.append(("Die Bandenlagen sprechen für: " if de else "The band positions indicate: ") + ", ".join(likely) + ".")
        for x in a.groups.get("absent", [])[:2]:
            parts.append(tx(x["text"]))
    if hits:
        parts.append((f"Bester Bibliothekstreffer ist \\labval{{{slug}}}{{{k}hit1}} mit einem HQI von \\labval{{{slug}}}{{{k}hqi1}}."
                       if de else f"The best library hit is \\labval{{{slug}}}{{{k}hit1}} with an HQI of \\labval{{{slug}}}{{{k}hqi1}}."))
        if hits[0].get("doubt"):
            parts.append(tx(hits[0]["doubt"]["de" if de else "en"]))
        if len(hits) > 1 and hits[0]["hqi"] - hits[1]["hqi"] < 3:
            parts.append(f"Der zweite Treffer ({tx(hits[1]['name'])}, HQI {num(hits[1]['hqi'], 1, lang)}) liegt dicht dahinter."
                         if de else f"The second hit ({tx(hits[1]['name'])}, HQI {num(hits[1]['hqi'], 1, lang)}) is close.")
    if mix:
        comp = ", ".join(f"{tx(c['name'])} ({num(100 * c['frac'], 0, lang)}~\\%)" for c in mix["components"])
        parts.append((f"Als Mischung passt {comp} (HQI \\labval{{{slug}}}{{{k}mixhqi}}); die Prozente sind Flächenanteile "
                      "am Absorbanzspektrum, keine Massenanteile." if de else
                      f"As a mixture, {comp} fits (HQI \\labval{{{slug}}}{{{k}mixhqi}}); the percentages are area shares "
                      "of the absorbance spectrum, not mass fractions."))
    return " ".join(parts) + "\n" if parts else ""


def build(items, request: dict, lang: str = "de", include: dict | None = None, title: str | None = None) -> dict:
    """items: [(rohdaten, dateiname, index_in_datei, state)]."""
    inc = {k: True for k in ("figures", "tables", "values", "data", "citations", "text")}
    inc.update(include or {})
    L = T[lang]
    analyses = []
    for raw, fname, idx, state in items:
        sps = load_bytes(raw, fname, state.get("_read") or None)      # Einheitenwahl beim Einlesen
        if idx >= len(sps):
            raise ValueError(f"{fname}: Spektrum {idx + 1} fehlt")
        sp = sps[idx]
        if state.get("_label"):
            sp.name = str(state["_label"])
        a = run(sp, state, lang)
        analyses.append((a, fname, len(raw)))
    if not analyses:
        raise ValueError("Kein Spektrum gewählt.")
    if len(analyses) == 1:
        default_title = L["title1"].format(n=analyses[0][0].name)
    else:
        default_title = L["titleN"]
    b = Bundle(module="ftir", module_name=L["module"], title=title or default_title, lang=lang, slug=request.get("slug"))
    b.strict_ids = True                       # a duplicate id or key is a bug here, not a silent overwrite
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    if len(analyses) == 1:
        a, fname, rl = analyses[0]
        cites, s, hits, mix, algo = _single(b, a, fname, rl, lang, inc)
        b.summary = f"{a.name}: {len(a.peaks)} " + ("Banden" if lang == "de" else "bands") + \
            (f", {hits[0]['name']} (HQI {hits[0]['hqi']:.1f})" if hits else "")
        if inc.get("text", True):
            eq = getattr(a, "eq_latex", "")
            mt = _methods(a, cites, s, hits, mix, algo, lang)
            b.add_methods([mt], L["methods"], eq=eq or "", brief=b.brief_from(mt, evaluated=True))
            res = _results(a, hits, mix, lang, b.slug, "")
            if res:
                b.add_text("ergebnisse", res, L["results"], steps=_RESULT_STEPS)
    else:
        rows, parts_m, res = [], [], []
        any_hits = False
        if inc.get("figures", True):
            de = lang == "de"
            series = [{"name": _label(a, lang), "x": a.sp.x, "y": a.sp.y, "bands": a.peaks} for a, _, _ in analyses]
            units = {a.sp.yunit for a, _, _ in analyses}
            refs = [h for a, _, _ in analyses for h in a.orig.meta.get("refs") or []]
            for i, se in enumerate(series, 1):
                se["part"] = f"probe{i}"
            g_cmp = "Proben" if de else "Samples"
            cparts, rows_cmp = [], {}
            for i, (a, _, _) in enumerate(analyses, 1):
                cparts.append({"id": f"probe{i}", "label": a.name, "caption": tx(a.name), "group": g_cmp,
                               "cites": ref_keys(b, a.orig.meta.get("refs") or [], lang) if inc.get("citations", True) else []})
                if a.peaks:          # a sentence after the caption: inside the list of names it would read as a sample
                    cparts.append({"id": f"probe{i}.banden", "label": "Bandenlagen" if de else "Band positions", "group": g_cmp,
                                   "off": True, "parent": f"probe{i}", "steps": ["banden", "rauschen"], "note": tx(a.name),
                                   "list": "Markiert sind die Banden von" if de else "Marked are the bands of"})
                    top = max(a.peaks, key=lambda p: p["prom"])
                    rows_cmp[f"k.top{i}"] = [f"{a.name}: {L['strongest']} {C._fmt(top['x'], lang)} cm⁻¹"]
                    cparts.append({"id": f"k.top{i}", "label": "Stärkste Bande" if de else "Strongest band", "group": g_cmp,
                                   "off": True, "parent": f"probe{i}", "steps": ["banden", "rauschen"],
                                   "hint": "Steht in der Legende" if de else "Shown in the legend"})
            yu = next(iter(units)) if len(units) == 1 else "au"
            copts = None
            if len(units) == 1:      # different units on one axis would not be comparable
                copts = [{"id": "anordnung", "label": "Anordnung" if de else "Arrangement", "default": "stack",
                          "choices": [["stack", "gestapelt" if de else "stacked"], ["overlay", "überlagert" if de else "overlaid"]]}]
            b.add_figure(_draw(C.fig_spectra, series, yu, lang, stacked=True, extra={"rows": rows_cmp}), "vergleich",
                         L["fig_cmp"].format(n="").replace(": .", "{parts}."), width="0.9", dpi=150, steps=[], parts=cparts,
                         parts_lead=":", options=copts, name="Vergleich der Spektren" if de else "Spectra compared")
            if inc.get("data", True):
                _compare_data(b, analyses, lang)
        VC.name_runs([a for a, _, _ in analyses])
        for i, (a, fname, rl) in enumerate(analyses, 1):
            cites, s, hits, mix, algo = _single(b, a, fname, rl, lang, inc, prefix=f"p{i}")
            any_hits = any_hits or bool(hits)
            top = max(a.peaks, key=lambda p: p["prom"]) if a.peaks else None
            rows.append([tx(a.name), tx(hits[0]["name"]) if hits else "--", num(hits[0]["hqi"], 1, lang) if hits else "--",
                         num(top["x"], 0, lang) if top else "--", str(len(a.peaks))])
            parts_m.append((a, cites, s, hits, mix, algo))
            res.append(_results(a, hits, mix, lang, b.slug, f"p{i}"))
            if getattr(a, "eq_latex", ""):
                res.append(f"{tx(a.name)}: " + a.eq_latex)
        if inc.get("tables", True):
            b.add_table("vergleich", booktabs(L["h_cmp"], rows, align="llrrr", small=True, escape_header=False), L["tab_cmp"],
                        steps=["banden", "rauschen"] + (["suche"] if any_hits else []))
        rep_t = ""
        if request.get("unc_replicates"):               # spectra of the same sample: mean +/- U of bands and ratios
            rep = UC.replicates([a for a, _, _ in analyses], items[0][3] or {}, lang)
            if rep["results"] and (inc.get("tables", True) or inc.get("values", True)):
                at = b.added_mark()
                uo = UC.report(b, None, lang, extra=rep["results"], table="unsicherheit-wiederholungen")
                VC.describe_unc(b, lang, [dict(r["res"], name=r["id"]) for r in rep["results"]])
                b.needs_since(at, ["unsicherheit"])
                rep_t = step_tag("unsicherheit") + " " + UC.replicates_text(rep, uo, lambda ks: cite(ks) if ks else "", lang) + "\n"
        if inc.get("text", True):
            meth = compare_methods(parts_m, lang)       # every spectrum's own processing, not the first one's only
            if rep_t:
                meth.append(rep_t)
            b.add_methods(meth, L["methods"], sep="", brief=b.brief_from(meth[0], evaluated=True))
            r = "\n".join(x for x in res if x)
            if r:
                b.add_text("ergebnisse", r, L["results"], steps=_RESULT_STEPS)
        b.summary = ", ".join(a.name for a, _, _ in analyses)
    VC.describe_rest(b, lang)
    files = {}
    for (a, fname, _), (raw, _, _, _) in zip(analyses, items):
        files[fname] = raw
    b.set_source(request, files)
    return b.to_dict()
