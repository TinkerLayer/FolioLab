"""Ergebnisse für den Berichtseditor (Folio Lab, Format folio-lab-bundle/1)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

try:
    import labcite
    from labbundle import Bundle, booktabs, cite, cite_keys, num, step_tag, tex_escape
except ImportError:  # Modul ausserhalb von Folio Lab gestartet
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk" / "python"))
    import labcite
    from labbundle import Bundle, booktabs, cite, cite_keys, num, step_tag, tex_escape

from . import charts as C
from . import kinetics as K
from . import steps as ST
from . import uncert as UC
from . import valuecat as VC
from .analysis import Analysis, arr, run
from .lang import one
from .library import GRID, MODEL_ID
from .readers import load_bytes
from .refs import REFS

T = {
    "de": {"module": "TGA", "title1": "TGA {n}", "titleN": "TGA-Vergleich", "methods": "Methodik", "results": "Ergebnisse",
           "fig_tg": "Thermogravimetrie von {n}: Masse (TG){{parts}}.", "fig_tg_dtg": "Massenverlustrate (DTG)", "fig_tg_st": "Stufen mit extrapolierten Onsets",
           "fig_cmp": "TG- und DTG-Kurven im Vergleich: {n}.", "fig_search": "Bibliothekssuche für {n}: DTG der Probe (oben) und die besten Treffer{mod}.",
           "fig_search_mod": "; Modellreferenzen sind aus Literaturwerten berechnet, nicht gemessen",
           "fig_mix": "Mischungsanalyse für {n}: DTG der Probe, {{?anpassung|angepasste Mischung und }}Komponenten{{?rest|; unten der Rest}}.",
           "fig_comp": "Zusammensetzung von {n} ({p}).", "fig_dc": "Trennung der DTG von {n} in Fraser-Suzuki-Spitzen.",
           "fig_kin": "Kinetik aus {k} Heizraten: Umsatz α(T) und Aktivierungsenergie Eₐ(α).",
           "tab_steps": "Massenverluststufen von {n}.", "tab_char": "Kennwerte von {n}: Temperatur bei x~\\% Massenverlust und Rückstand.",
           "tab_comp": "Zusammensetzung von {n} ({p}).", "tab_rx": "Gehalte aus der Stöchiometrie der Zersetzung ({n}).",
           "tab_cal": "Kalibrierprüfung mit Calciumoxalat-Monohydrat ({n}).", "tab_hits": "Bibliothekssuche für {n}; 100 = deckungsgleich.",
           "tab_mix": "Mischungsanalyse für {n} (Anpassung {h}); Gewichte = Massenanteile.", "tab_dc": "Fraser-Suzuki-Spitzen der DTG von {n}.",
           "tab_cmp": "TGA-Läufe im Vergleich.", "tab_kin": "Aktivierungsenergie Eₐ [kJ/mol] je Umsatz α (± 95-\\%-Vertrauensbereich).",
           "h_steps": ["Nr.", r"$T_\mathrm{on}$ [\textdegree{}C]", r"$T_\mathrm{p}$ [\textdegree{}C]", r"$T_\mathrm{end}$ [\textdegree{}C]", r"Verlust [\%]", "Verlust [mg]"],
           "h_char": ["Kennwert", "Wert"], "h_comp": ["Anteil", "Bereich", r"[\%]"], "h_rx": ["Zersetzung", "Stufe", r"theor. Verlust [\%]", r"Gehalt [\%]"],
           "h_cal": ["Abgabe", r"theoretisch [\%]", r"gemessen [\%]", "Abweichung"], "h_hits": ["Rang", "Referenz", "Herkunft", "Wert", "Verschiebung [K]"],
           "h_mix": ["Komponente", "Herkunft", r"Anteil [\%]"], "h_dc": ["Spitze", r"$T_\mathrm{p}$ [\textdegree{}C]", r"Fläche [\%]"],
           "h_cmp": ["Probe", r"$T_{5\%}$ [\textdegree{}C]", r"Stufe 1 [\%]", r"$T_\mathrm{p,1}$ [\textdegree{}C]", r"Rückstand [\%]"],
           "res": "Rückstand", "mean": "Mittelwert ± s"},
    "en": {"module": "TGA", "title1": "TGA {n}", "titleN": "TGA comparison", "methods": "Methods", "results": "Results",
           "fig_tg": "Thermogravimetry of {n}: mass (TG){{parts}}.", "fig_tg_dtg": "rate of mass loss (DTG)", "fig_tg_st": "steps with extrapolated onsets",
           "fig_cmp": "TG and DTG curves compared: {n}.", "fig_search": "Library search for {n}: DTG of the sample (top) and best hits{mod}.",
           "fig_search_mod": "; model references are calculated from literature values, not measured",
           "fig_mix": "Mixture analysis for {n}: sample DTG, {{?anpassung|fitted mixture and }}components{{?rest|; residual below}}.",
           "fig_comp": "Composition of {n} ({p}).", "fig_dc": "Separation of the DTG of {n} into Fraser-Suzuki peaks.",
           "fig_kin": "Kinetics from {k} heating rates: conversion α(T) and activation energy Eₐ(α).",
           "tab_steps": "Mass loss steps of {n}.", "tab_char": "Characteristic values of {n}: temperature at x~\\% mass loss and residue.",
           "tab_comp": "Composition of {n} ({p}).", "tab_rx": "Contents from decomposition stoichiometry ({n}).",
           "tab_cal": "Calibration check with calcium oxalate monohydrate ({n}).", "tab_hits": "Library search for {n}; 100 = identical.",
           "tab_mix": "Mixture analysis for {n} (fit {h}); weights = mass fractions.", "tab_dc": "Fraser-Suzuki peaks of the DTG of {n}.",
           "tab_cmp": "TGA runs compared.", "tab_kin": "Activation energy Eₐ [kJ/mol] per conversion α (± 95~\\% confidence interval).",
           "h_steps": ["No.", r"$T_\mathrm{on}$ [\textdegree{}C]", r"$T_\mathrm{p}$ [\textdegree{}C]", r"$T_\mathrm{end}$ [\textdegree{}C]", r"Loss [\%]", "Loss [mg]"],
           "h_char": ["Quantity", "Value"], "h_comp": ["Fraction", "Range", r"[\%]"], "h_rx": ["Decomposition", "Step", r"theor. loss [\%]", r"Content [\%]"],
           "h_cal": ["Released", r"theory [\%]", r"measured [\%]", "Deviation"], "h_hits": ["Rank", "Reference", "Origin", "Score", "Shift [K]"],
           "h_mix": ["Component", "Origin", r"Fraction [\%]"], "h_dc": ["Peak", r"$T_\mathrm{p}$ [\textdegree{}C]", r"Area [\%]"],
           "h_cmp": ["Sample", r"$T_{5\%}$ [\textdegree{}C]", r"Step 1 [\%]", r"$T_\mathrm{p,1}$ [\textdegree{}C]", r"Residue [\%]"],
           "res": "Residue", "mean": "Mean ± s"},
}
MODEL_KEY = "folio-tga-modell"


def tx(s) -> str:
    return tex_escape(str(s)).replace("₂", "$_2$").replace("₃", "$_3$").replace("ₐ", "$_a$").replace("α", r"$\alpha$")


def _n(v, nd, lang):
    return num(v, nd, lang) if v is not None and np.isfinite(v) else "--"


# IN-9: die Punkte hinter jeder Abbildung als Datensatz (CSV-Export, Diagramme). Achsentitel sind LaTeX.
LAB_T = r"T [\textdegree{}C]"
LAB_DTG = r"DTG [\%/\textdegree{}C]"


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
    """fig_search: DTG der Probe und der gezeichneten Treffer, je auf ihr Maximum normiert (ohne den Versatz der Zeichnung)."""
    de = lang == "de"
    top = float(np.nanmax(q)) or 1.0
    head, cols = ["T_C", "sample_norm"], [GRID, np.asarray(q, float) / top]
    names = []
    for i, h in enumerate(drawn, 1):
        y = np.asarray(h["y"], float)
        head.append(f"hit{i}_norm")
        cols.append(y / (float(np.nanmax(y)) or 1.0))
        names.append(f"hit{i}\\_norm = {tx(h.get('name') or i)}")
    norm = "DTG, normiert" if de else "DTG, normalised"
    b.add_data_csv(f"suche{pid}-daten", head, _columns(*cols),
                   (f"Bibliothekssuche {n}: DTG je auf das Maximum normiert, Probe und " if de else
                    f"Library search {n}: DTG normalised to its maximum, sample and ") + "; ".join(names) + ".",
                   labels={"T_C": LAB_T, **{h: norm for h in head[1:]}}, plot={"x": "T_C", "y": "sample_norm"})


def _mix_data(b: Bundle, pid: str, mix: dict, n: str, lang: str):
    """fig_mixture: DTG der Probe, angepasste Mischung, Komponenten und Rest über dem Temperaturraster."""
    de = lang == "de"
    q = mix["query"]
    v = np.isfinite(q)
    head = ["T_C", "sample_dtg", "fit_dtg"]
    fit = mix.get("fit")
    cols = [GRID, q, np.where(v, fit, np.nan) if fit is not None else None]
    names = []
    for i, c in enumerate(mix.get("components") or [], 1):
        head.append(f"comp{i}_dtg")
        cols.append(c.get("y"))
        names.append(f"comp{i}\\_dtg = {tx(c.get('name') or i)} ({num(100 * c['frac'], 1, lang)}~\\%)")
    head.append("residual_dtg")
    cols.append(mix.get("residual"))
    rest = r"Rest [\%/\textdegree{}C]" if de else r"Residual [\%/\textdegree{}C]"
    b.add_data_csv(f"mischung{pid}-daten", head, _columns(*cols),
                   (f"Mischungsanalyse {n}: DTG der Probe, Anpassung, Komponenten und Rest; " if de else
                    f"Mixture analysis {n}: sample DTG, fit, components and residual; ") + "; ".join(names) + ".",
                   labels={"T_C": LAB_T, **{h: LAB_DTG for h in head[1:-1]}, "residual_dtg": rest},
                   plot={"x": "T_C", "y": "sample_dtg"})


def _comp_data(b: Bundle, pid: str, comp: dict, n: str, lang: str):
    """fig_composition: die Balken, je Anteil eine Zeile (Nummer, Werte, Name zuletzt)."""
    de = lang == "de"
    rows = [r for r in comp["rows"] if r.get("pct") is not None and r["pct"] > 0]
    keys = C.comp_values(comp)
    col = {"pct": "pct", "dry": "dry_pct", "mg": "m_mg"}
    lab = {"pct": r"Anteil [\%]" if de else r"Fraction [\%]",
           "dry": r"Anteil, wasserfrei [\%]" if de else r"Fraction, moisture-free [\%]",
           "mg": "Masse [mg]" if de else "Mass [mg]"}
    b.add_data_csv(f"zusammensetzung{pid}-daten", ["no"] + [col[k] for k in keys] + ["name"],
                   [[i] + [_cell(r.get(k)) for k in keys] + [str(r["name"])] for i, r in enumerate(rows, 1)],
                   (f"Zusammensetzung {n} ({tx(comp['label'])}): ein Balken je Anteil." if de else
                    f"Composition {n} ({tx(comp['label'])}): one bar per fraction."),
                   labels={"no": "Nr." if de else "No.", **{col[k]: lab[k] for k in keys}},
                   plot={"x": "no", "y": "pct", "style": "marks"})


def _dc_data(b: Bundle, pid: str, dc: dict, n: str, lang: str):
    """fig_deconv: gemessene DTG, Summe der Spitzen, jede Spitze und Rest."""
    de = lang == "de"
    peaks = dc["peaks"]
    head = ["T_C", "dtg", "sum"] + [f"peak{i}" for i in range(1, len(peaks) + 1)] + ["residual"]
    rate = r"$-\mathrm{d}m/\mathrm{d}T$ [\%/\textdegree{}C]"
    names = "; ".join(f"peak{i} = {tx(p.get('name') or i)}" for i, p in enumerate(peaks, 1))
    b.add_data_csv(f"trennung{pid}-daten", head,
                   _columns(dc["x"], dc["y"], dc.get("fit"), *[p.get("y") for p in peaks], dc.get("residual")),
                   (f"DTG-Trennung {n}: Messung, Summe, Fraser-Suzuki-Spitzen und Rest; " if de else
                    f"DTG separation {n}: measurement, sum, Fraser-Suzuki peaks and residual; ") + names + ".",
                   labels={"T_C": LAB_T, **{h: rate for h in head[1:-1]},
                           "residual": (r"Rest [\%/\textdegree{}C]" if de else r"Residual [\%/\textdegree{}C]")},
                   plot={"x": "T_C", "y": "dtg"})


def _dsc_data(b: Bundle, pid: str, r, dsc: dict, n: str, lang: str):
    """fig_dsc: Wärmestrom über T und die lineare Basislinie jedes ausgewerteten Peaks (leer ausserhalb seines Bereichs)."""
    de = lang == "de"
    T, hf = np.asarray(r.T, float), np.asarray(r.extra["hf"], float)
    unit = dsc.get("unit") or "mW"
    uc = {"mW": "mW", "W/g": "W_g", "uV": "uV"}.get(unit, "mW")
    ul = {"mW": "mW", "W/g": "W/g", "uV": r"$\mu$V"}.get(unit, "mW")
    flow = "Wärmestrom" if de else "Heat flow"
    head, cols = ["T_C", f"hf_{uc}"], [T, hf]
    labels = {"T_C": LAB_T, f"hf_{uc}": f"{flow} [{ul}]"}
    for i, p in enumerate(p for p in dsc.get("peaks") or [] if "error" not in p):
        k = np.nonzero((T >= p["lo"]) & (T <= p["hi"]))[0]
        if len(k) < 2:
            continue
        x, y = T[k], hf[k]
        base = np.full(len(T), np.nan)
        base[k] = np.interp(x, [x[0], x[-1]], [y[: max(3, len(x) // 40)].mean(), y[-max(3, len(x) // 40):].mean()])
        head.append(f"baseline{i + 1}_{uc}")
        cols.append(base)
        labels[head[-1]] = f"{'Basislinie Peak' if de else 'Baseline peak'} {i + 1} [{ul}]"
    b.add_data_csv(f"dsc{pid}-daten", head, _columns(*cols, step=max(1, len(T) // 3000)),
                   (f"DSC {n}: Wärmestrom und lineare Basislinie je Peak." if de else f"DSC {n}: heat flow and linear baseline per peak."),
                   labels=labels, plot={"x": "T_C", "y": f"hf_{uc}"})


def _kin_data(b: Bundle, res: dict, lang: str):
    """fig_kinetics: links Umsatz α(T) je Heizrate, rechts Eₐ(α) je Verfahren mit 95-%-Vertrauensbereich."""
    de = lang == "de"
    curves = res.get("curves") or []
    head, cols, names = [], [], []
    for i, c in enumerate(curves, 1):
        head += [f"T_C_{i}", f"alpha_{i}"]
        cols += [c["T"], c["a"]]
        names.append(f"{i}: {num(c['beta'], 1, lang)}~K/min ({tx(c.get('name') or '')})")
    conv = r"Umsatz $\alpha$" if de else r"Conversion $\alpha$"
    if curves:
        b.add_data_csv("kinetik-umsatz", head, _columns(*cols),
                       ("Kinetik: Umsatz über der Temperatur je Heizrate; " if de else "Kinetics: conversion over temperature per heating rate; ")
                       + "; ".join(names) + ".",
                       labels={h: (LAB_T if h.startswith("T_C") else conv) for h in head}, plot={"x": "T_C_1", "y": "alpha_1"})
    meth = res["iso"]["methods"]
    ms = [m for m in (*C.KIN_METHODS, "starink") if meth.get(m)]
    if not ms:
        return
    al = sorted({round(float(r["alpha"]), 6) for m in ms for r in meth[m]})
    by = {m: {round(float(r["alpha"]), 6): r for r in meth[m]} for m in ms}
    head = ["alpha"]
    labels = {"alpha": r"$\alpha$"}
    for m in ms:
        lab = C.METHOD_LABEL[m]
        head += [f"Ea_{m}_kJ_mol", f"ci_{m}_kJ_mol"]
        labels[f"Ea_{m}_kJ_mol"] = f"$E_a$ {lab} [kJ/mol]"
        labels[f"ci_{m}_kJ_mol"] = (f"95-\\%-Vertrauensbereich {lab} [kJ/mol]" if de else f"95~\\% confidence interval {lab} [kJ/mol]")
    rows = [[a] + [_cell((by[m].get(a) or {}).get(k)) for m in ms for k in ("E", "ci")] for a in al]
    b.add_data_csv("kinetik-daten", head, rows,
                   ("Kinetik: Aktivierungsenergie je Umsatz und Verfahren, mit halber Breite des 95-\\%-Vertrauensbereichs." if de else
                    "Kinetics: activation energy per conversion and method, with the half width of the 95~\\% confidence interval."),
                   labels=labels, plot={"x": "alpha", "y": f"Ea_{ms[0]}_kJ_mol"})


def _overlay_data(b: Bundle, series: list, lang: str):
    """fig_overlay: je Lauf Zeit, Temperatur, Masse und DTG (je Lauf höchstens etwa 3000 Punkte)."""
    de = lang == "de"
    head, cols, labels, names = [], [], {}, []
    for i, s in enumerate(series, 1):
        step = max(1, len(s["m"]) // 3000)
        part = [(f"t_min_{i}", s.get("t"), "t [min]"), (f"T_C_{i}", s["x"], LAB_T),
                (f"m_pct_{i}", s["m"], r"m [\%]"), (f"dtg_pct_C_{i}", s["dtg"], LAB_DTG)]
        if s.get("dtg_t") is not None:
            part.append((f"dtg_pct_min_{i}", s["dtg_t"], r"DTG [\%/min]"))
        for h, c, lab in part:
            head.append(h)
            cols.append(None if c is None else np.asarray(c, float)[::step])
            labels[h] = lab
        names.append(f"{i} = {tx(s['name'])}")
    b.add_data_csv("vergleich-daten", head, _columns(*cols),
                   ("TG- und DTG-Kurven im Vergleich, je Lauf eigene Spalten; " if de else "TG and DTG curves compared, columns per run; ")
                   + "; ".join(names) + ".",
                   labels=labels, plot={"x": "T_C_1", "y": "m_pct_1"})


def mcite(b: Bundle, key: str) -> str:
    return labcite.to_bib(b, "tga-" + key, REFS[key])


def ref_keys(b: Bundle, refs, lang: str) -> list[str]:
    """Literatur der verwendeten Referenzen: Quelle des Eintrags; Modellbibliothek zusätzlich mit Hinweis."""
    de = lang == "de"
    keys = []
    for h in refs or []:
        src = h.get("source")
        if h.get("lib") == MODEL_ID:
            b.add_citation(MODEL_KEY, "misc", title=tex_escape(
                "Modellbibliothek TGA (Folio Lab): aus veröffentlichten Stufenwerten berechnete DTG-Kurven" if de else
                "TGA model library (Folio Lab): DTG curves calculated from published step values"),
                howpublished=tex_escape("Folio Lab, Modul TGA" if de else "Folio Lab, TGA module"),
                note=tex_escape("Keine gemessenen Kurven; Werte je Eintrag mit eigener Quelle" if de else
                                "Not measured curves; values of each entry with their own source"))
            keys.append(MODEL_KEY)
        elif h.get("lib"):
            name = h.get("lib_name") or h["lib"]
            k = "tgalib-" + labcite.key_for("", {"title": name})
            b.add_citation(k, "misc", title=tex_escape(f"TGA-Referenzbibliothek „{name}“" if de else f"TGA reference library “{name}”"),
                           howpublished=tex_escape("eigene Bibliothek in Folio Lab" if de else "own library in Folio Lab"))
            keys.append(k)
        if labcite.is_record(src):
            keys.append(labcite.to_bib(b, labcite.key_for("tgaref", src, h.get("name", "")), src))
        elif isinstance(src, str) and src.strip():
            r = labcite.from_legacy(src)
            keys.append(labcite.to_bib(b, labcite.key_for("tgaref", r, h.get("name", "")), r))
    return cite_keys(keys)


def _uses(a: Analysis, op):
    return any(st.get("op") == op for st in a.state.get("pipeline") or [])


def _search(a: Analysis):
    s = a.state.get("search") or {}
    hits = [dict(h, y=arr(h.get("y"))) for h in s.get("hits") or []]
    return s, hits, arr(s.get("query"))


def _mix(a: Analysis):
    m = a.state.get("mixture") or {}
    if not m.get("components"):
        return None
    return dict(m, fit=arr(m.get("fit")), residual=arr(m.get("residual")), query=arr(m.get("query")),
                components=[dict(c, y=arr(c.get("y"))) for c in m["components"]])


def _eq_needs(b: Bundle, at: tuple, steps: list):
    """Eigene Gleichungen: Tabelle, Budgets und Werte seit ``at`` brauchen den Gleichungsblock des Methodentexts."""
    for it in b.items[at[0]:]:
        if it.get("kind") == "table":
            it["needs"] = {"steps": list(steps)}
    b.needs_since(at, steps)


# ----------------------------------------------------------------------------- was jede Abbildung zeigen kann (labcompose)
def _opt_part(pid, label, group, caption="", steps=(), parent="", hint="", cites=()):
    """Ein Teil, der angeboten, aber erst auf Wunsch gezeichnet wird."""
    return {"id": pid, "label": label, "group": group, "off": True, "caption": caption, "steps": list(steps), "parent": parent,
            "hint": hint, "cites": list(cites)}


def _key_group(lang: str) -> str:
    return "Kennzahlen in der Legende" if lang == "de" else "Key figures in the legend"


def _x_options(a: Analysis, lang: str) -> list:
    if not a.run.has_T:
        return []
    de = lang == "de"
    return [{"id": "x", "label": "x-Achse" if de else "x axis", "default": "T",
             "choices": [["T", "Temperatur" if de else "temperature"], ["t", "Zeit" if de else "time"]]}]


def _tg_options(a: Analysis, lang: str) -> list:
    out = _x_options(a, lang)
    if C._mg_factor(a.run):
        out.append({"id": "y", "label": "Masse in" if lang == "de" else "Mass in", "default": "pct", "choices": [["pct", "%"], ["mg", "mg"]]})
    return out


def _tg_parts(b: Bundle, a: Analysis, L: dict, ovs: list, lang: str, cit: bool) -> list:
    """Alles, was die TG-Abbildung dieses Laufs zeigen kann. Die bisherigen Teile behalten ID, Zustand und Reihenfolge."""
    de = lang == "de"
    st = a.steps
    need = ["dtg", "stufen"]
    G = {"k": "Kurven" if de else "Curves", "s": "Stufen" if de else "Steps",
         "t": "Temperatur bei Massenverlust" if de else "Temperature at mass loss", "r": "Rückstand" if de else "Residue",
         "a": "Abschnitte des Laufs" if de else "Segments of the run", "f": "Referenzen" if de else "References"}
    out = [{"id": "dtg", "label": "DTG", "group": G["k"], "steps": ["dtg"], "caption": L["fig_tg_dtg"]}]
    if st:
        out.append({"id": "stufen", "label": "Stufen" if de else "Steps", "group": G["s"], "steps": ["dtg", "stufen"], "caption": L["fig_tg_st"]})
        ends = any(s.get(f"{s['x']}_endset") is not None for s in st)
        if ends:
            out.append(_opt_part("stufen.endset", "Endset" if de else "Endset", G["s"], "extrapolierten Endsets" if de else "extrapolated endsets",
                                 need, "stufen", "Gepunktete Linie am Ende jeder Stufe" if de else "Dotted line at the end of each step"))
        if ends or any(s.get(f"{s['x']}_onset") is not None for s in st):
            out.append(_opt_part("stufen.werte", "Werte von Onset und Endset" if de else "Onset and endset values", G["s"],
                                 "Zahlenwerten von Onset und Endset" if de else "onset and endset values", need, "stufen"))
        out.append(_opt_part("stufen.spitze", "DTG-Spitzen" if de else "DTG peaks", G["s"], "DTG-Spitzentemperaturen" if de else "DTG peak temperatures",
                             need, "dtg"))
        if any(s.get("T_mid") is not None or s.get("t_mid") is not None for s in st):
            out.append(_opt_part("stufen.mitte", "Mittelpunkt der Stufe" if de else "Step midpoint", G["s"],
                                 "Mittelpunkttemperaturen" if de else "midpoint temperatures", need, "stufen",
                                 "Halber Massenverlust der Stufe" if de else "Half the mass loss of the step"))
        if any(s.get("tangent") for s in st):
            out.append(_opt_part("stufen.tangenten", "Wendetangenten und Basislinien" if de else "Inflection tangents and baselines", G["s"],
                                 "Wendetangenten und Basislinien" if de else "inflection tangents and baselines", need, "stufen",
                                 "Daraus folgen Onset und Endset" if de else "Onset and endset follow from them"))
        if any(s.get("loss_mg") is not None for s in st):
            out.append(_opt_part("stufen.mg", "Verlust auch in mg" if de else "Loss also in mg", G["s"],
                                 "Massenverlust in mg" if de else "mass loss in mg", need, "stufen"))
    for lv, x in (a.st.get("loss_T") or {}).items():
        if x and (x.get("T") is not None or x.get("t") is not None):
            sym = "T" if x.get("T") is not None else "t"
            out.append(_opt_part(f"t{lv}", f"{sym}{C.LEVEL_SUB.get(str(lv), str(lv))} ({lv} % " + ("Massenverlust)" if de else "mass loss)"), G["t"],
                                 f"${sym}_{{{lv}\\%}}$", need))
    res = a.st.get("residue") or {}
    if res.get("end") is not None:
        out.append({"id": "rueckstand", "label": "Rückstand" if de else "Residue", "group": G["r"]})
        at = res.get("at") or {}
        if at.get("T") is not None:
            tx_T = num(at["T"], 0, lang)
            out.append(_opt_part("rueckstand.bei", f"Rückstand bei {tx_T} °C" if de else f"Residue at {tx_T} °C", G["r"],
                                 f"Rückstand bei {tx_T}~\\textdegree{{}}C" if de else f"residue at {tx_T}~\\textdegree{{}}C", parent="rueckstand"))
    if C.iso_segments(a):
        out.append(_opt_part("abschnitte.iso", "Isotherme Abschnitte" if de else "Isothermal segments", G["a"],
                             "isothermen Abschnitten" if de else "isothermal segments"))
    if C.gas_changes(a):
        out.append(_opt_part("abschnitte.gas", "Gaswechsel" if de else "Gas switch", G["a"], "Gaswechsel" if de else "gas switch"))
    for i, o in enumerate(ovs, 1):                     # jede eingeblendete Referenz mit ihrer eigenen Quelle
        out.append({"id": f"referenz{i}", "label": o.get("name") or f"{i}", "group": G["f"], "list": "Gestrichelt zum Vergleich:" if de else "Dashed for comparison:",
                    "note": tx(o.get("name", "")) + (((" (modelliert aus Literaturwerten)" if de else " (modelled from literature values)"))
                                                     if o.get("modelled") else ""),
                    "cites": ref_keys(b, [o], lang) if cit else []})
    words = {"k.einwaage": ("Einwaage", "Sample mass"), "k.heizrate": ("Heizrate", "Heating rate"), "k.atmosphaere": ("Atmosphäre", "Atmosphere"),
             "k.stufen": ("Verlust je Stufe (% und mg)", "Loss per step (% and mg)"), "k.rueckstand": ("Rückstand in mg", "Residue in mg"),
             "k.iso": ("Verlust je isothermem Abschnitt", "Loss per isothermal segment")}
    steps = {"k.stufen": need, "k.rueckstand": need}
    for pid in C.tg_stats(a, lang):
        out.append(_opt_part(pid, words[pid][0 if de else 1], _key_group(lang), steps=steps.get(pid, ())))
    return out


def _tg_presets(parts: list, lang: str) -> list:
    de = lang == "de"
    have = {p["id"] for p in parts}
    out = [{"id": "bericht", "label": "Standard", "on": [p["id"] for p in parts if not p.get("off")]}]
    if "stufen" in have:
        out.append({"id": "stufen", "label": "Stufen im Detail" if de else "Steps in detail",
                    "on": ["dtg", "stufen", "stufen.endset", "stufen.werte", "stufen.spitze", "stufen.tangenten", "rueckstand"]})
    lev = [p for p in ("t5", "t10", "t50") if p in have]
    if lev:
        out.append({"id": "verlust", "label": "T₅, T₁₀, T₅₀", "on": [*lev, "rueckstand"]})
    out.append({"id": "schlicht", "label": "Nur die TG-Kurve" if de else "TG curve only", "on": []})
    return out


def _search_parts(drawn: list, hparts: list, lang: str) -> list:
    de = lang == "de"
    g = "Treffer" if de else "Hits"
    out = [dict(p, group=g) for p in hparts]
    out.append(_opt_part("probe", "Probe über jedem Treffer" if de else "Sample over each hit", g,
                         hint="Gepunktet, zum direkten Vergleich der Form" if de else "Dotted, to compare the shape directly"))
    if any(h.get(k) is not None for h in drawn for k in ("curve", "step", "coverage")):
        out.append(_opt_part("teilwerte", "Teilwerte (Kurve, Stufen, Abdeckung)" if de else "Partial scores (curve, steps, coverage)", g))
    return out


def _mix_parts(mix: dict, mparts: list, lang: str) -> list:
    de = lang == "de"
    gk, gc = "Kurven" if de else "Curves", "Komponenten" if de else "Components"
    out = [{"id": "anpassung", "label": "Angepasste Mischung" if de else "Fitted mixture", "group": gk},
           {"id": "rest", "label": "Rest (untere Tafel)" if de else "Residual (lower panel)", "group": gk}]
    out += [dict(p, group=gc) for p in mparts]
    out.append(_opt_part("werte", "Anteile an den Spitzen" if de else "Fractions at the peaks", gc,
                         "den Anteilen an den Spitzen" if de else "the fractions at the peaks"))
    words = {"k.summe": ("Summe der Anteile", "Sum of fractions"), "k.inert": ("Anteil ohne Massenverlust", "Fraction without mass loss"),
             "k.rueckstand": ("Rückstand aus den Referenzen", "Residue from the references")}
    for pid in C.mix_stats(mix, lang):
        out.append(_opt_part(pid, words[pid][0 if de else 1], _key_group(lang)))
    return out


def _comp_options(comp: dict, lang: str) -> list:
    de = lang == "de"
    have = C.comp_values(comp)
    if len(have) < 2:
        return []
    names = {"pct": "Anteil wie bestimmt" if de else "Fraction as determined", "dry": "Anteil wasserfrei" if de else "Fraction, moisture-free",
             "mg": "Masse in mg" if de else "Mass in mg"}
    words = {"pct": "", "dry": ", wasserfrei" if de else ", moisture-free", "mg": ", in mg"}
    return [{"id": "wert", "label": "Wert" if de else "Value", "default": "pct", "choices": [[k, names[k]] for k in have],
             "words": {k: words[k] for k in have}}]


def _dc_parts(dc: dict, lang: str) -> list:
    de = lang == "de"
    gk, gs = "Kurven" if de else "Curves", "Spitzen" if de else "Peaks"
    out = [{"id": "summe", "label": "Summe der Spitzen" if de else "Sum of the peaks", "group": gk},
           {"id": "rest", "label": "Rest (untere Tafel)" if de else "Residual (lower panel)", "group": gk}]
    out += [{"id": f"spitze{i}", "label": p.get("name") or f"{i}", "group": gs} for i, p in enumerate(dc["peaks"], 1)]
    out.append(_opt_part("werte", "Lage und Fläche an den Spitzen" if de else "Position and area at the peaks", gs,
                         "Lage und Fläche an den Spitzen" if de else "position and area at the peaks"))
    words = {"k.gesamt": ("Fläche der DTG im Bereich", "Area of the DTG in the range"),
             "k.breiten": ("Halbwertsbreiten (links / rechts)", "Half widths (left / right)")}
    for pid in C.dc_stats(dc, lang):
        out.append(_opt_part(pid, words[pid][0 if de else 1], _key_group(lang)))
    return out


def _dsc_parts(dsc: dict, dk: list, lang: str) -> list:
    de = lang == "de"
    gp, gg = "Peaks", "Glasübergänge" if de else "Glass transitions"
    pk = [p for p in dsc.get("peaks") or [] if "error" not in p]
    gs = [g for g in dsc.get("tg") or [] if "error" not in g]
    out = []
    if pk:
        out.append({"id": "peaks", "label": "Peaks", "group": gp, "cites": dk[:1],
                    "caption": ("ausgewerteten Peaks (Basislinie gestrichelt, Fläche schattiert)" if de else
                                "evaluated peaks (baseline dashed, area shaded)")})
        if any(p.get("T_onset") is not None for p in pk):
            out.append(_opt_part("peaks.onset", "Onset", gp, "extrapolierten Onsets der Peaks" if de else "extrapolated peak onsets", parent="peaks"))
        if any(p.get("T_endset") is not None for p in pk):
            out.append(_opt_part("peaks.endset", "Endset", gp, "extrapolierten Endsets der Peaks" if de else "extrapolated peak endsets", parent="peaks"))
    if gs:
        out.append({"id": "glas", "label": gg, "group": gg, "cites": dk[-1:], "caption": "Glasübergängen" if de else "glass transitions"})
        if any(g.get("T_onset") is not None for g in gs):
            out.append(_opt_part("glas.onset", "Onset", gg, "Onset der Glasübergänge" if de else "glass transition onsets", parent="glas"))
        if any(g.get("T_endset") is not None for g in gs):
            out.append(_opt_part("glas.endset", "Endset", gg, "Endset der Glasübergänge" if de else "glass transition endsets", parent="glas"))
    words = {"k.peaks": ("Art und Enthalpie je Peak", "Type and enthalpy per peak"), "k.dcp": ("Δcp je Glasübergang", "Δcp per glass transition")}
    for pid in C.dsc_stats(dsc, lang):
        out.append(_opt_part(pid, words[pid][0 if de else 1], _key_group(lang),
                             parent="peaks" if pid == "k.peaks" else "glas"))
    return out


def _kin_parts(res: dict, keys: dict, lang: str) -> list:
    """Die Verfahren tragen ihre Quellen selbst: ein abgewähltes Verfahren verlässt auch die Bildunterschrift."""
    de = lang == "de"
    g = "Verfahren" if de else "Methods"
    meth = res["iso"]["methods"]
    src = {"friedman": "friedman", "ofw": "ozawa", "kas": "kas", "vyazovkin": "vyazovkin1997"}
    out = [{"id": m, "label": C.METHOD_LABEL[m], "group": g, "cites": [keys[src[m]]] if src[m] in keys else []}
           for m in C.KIN_METHODS if meth.get(m)]
    if any(r.get("ci") for m in C.KIN_METHODS for r in meth.get(m) or []):
        out.append({"id": "ci", "label": "95-%-Vertrauensbereiche" if de else "95 % confidence intervals", "group": g})
    if meth.get("starink"):
        out.append(_opt_part("starink", "Starink", g, "Starink", cites=[keys["starink"]] if "starink" in keys else []))
    gk = _key_group(lang)
    if res["iso"].get("summary"):
        out.append(_opt_part("k.mittel", "Mittleres Eₐ je Verfahren (α = 0,1–0,9)" if de else "Mean Eₐ per method (α = 0.1–0.9)", gk))
    stats = C.kin_stats(res, lang)
    if "k.kissinger" in stats:
        out.append(_opt_part("k.kissinger", "Eₐ nach Kissinger" if de else "Eₐ by Kissinger", gk, cites=[keys["kissinger"]] if "kissinger" in keys else []))
    if "k.modell" in stats:
        out.append(_opt_part("k.modell", "Reaktionsmodell aus dem Master-Plot" if de else "Reaction model from the master plot", gk,
                             cites=[keys["ictac2011"]] if "ictac2011" in keys else []))
    return out


def _single(b: Bundle, a: Analysis, fname: str, raw_len: int, lang: str, inc: dict, prefix: str = ""):
    L = T[lang]
    n = tx(a.name)
    pid = prefix
    k = (prefix + "-") if prefix else ""
    cit = inc.get("citations", True)
    cites = {}
    if cit:
        fmt = a.orig.meta.get("format", "")
        cites["data"] = f"data-{b.slug}{('-' + prefix) if prefix else ''}"
        dsrc = a.orig.meta.get("dataset") or {}
        if dsrc.get("share"):                          # DP-13: statt des Dateiformats die Datensatz-Version
            fmt = f"{'Datensatz' if lang == 'de' else 'dataset'} {dsrc['share']} v{dsrc.get('version')}"
        b.add_citation(cites["data"], "misc", title=tex_escape(a.name), howpublished=tex_escape(fname),
                       note=tex_escape(f"{fmt}, {len(a.orig.m)} " + ("Punkte" if lang == "de" else "points") + f", {raw_len / 1024:.0f} KiB"))
        cites["iso"] = mcite(b, "iso11358-1")
        if _uses(a, "smooth") or True:
            cites["sg"] = mcite(b, "savgol")
        if a.comp and a.comp.get("ref"):
            cites["comp"] = mcite(b, a.comp["ref"])
        if a.reactions:
            cites["stoich"] = ",".join([mcite(b, "ciaaw2021"), mcite(b, "brown2001")])
        if a.deconv and not a.deconv.get("error"):
            cites["fs"] = ",".join([mcite(b, "frasersuzuki"), mcite(b, "perejon2011")] +
                                   ([mcite(b, "yang2007")] if a.deconv.get("preset") == "biomass" else []))
        if _uses(a, "tcal"):
            cites["tcal"] = mcite(b, "astm-e1582")
        if a.dsc and (a.dsc.get("peaks") or a.dsc.get("tg")):
            cites["dsc"] = ",".join(mcite(b, x) for x in (["iso11357-1"] + (["iso11357-2"] if a.dsc.get("tg") else [])))
    s, hits, q = _search(a)
    mix = _mix(a)
    drawn = [h for h in hits if h.get("y") is not None][:3]
    rk = {}
    if cit and (hits or mix):
        cites["schindler"] = mcite(b, "schindler2017")
        rk = {"drawn": ref_keys(b, drawn, lang), "hits": ref_keys(b, hits[:10], lang),
              "mix": ref_keys(b, (mix or {}).get("components") or [], lang)}
        cites["refs"] = ",".join(cite_keys(rk["hits"] + rk["mix"]))
    ovs = [o for o in a.state.get("overlays") or [] if o.get("tg") is not None]
    if cit and ovs:
        rk["overlay"] = ref_keys(b, ovs, lang)
    st = a.steps
    if inc.get("figures", True):
        de = lang == "de"
        of = f" ({a.name})" if prefix else ""          # im Vergleich: Name des Laufs in der Liste der Abbildungen
        tparts = _tg_parts(b, a, L, ovs, lang, cit)
        # das Entzerren liefe auch ohne Wahl und verschöbe die bisherigen Beschriftungen; es bleibt im Fenster wählbar
        b.add_figure(lambda show=None, options=None: C.fig_tg_dtg(a, lang, show=show, options=options), f"tg{pid}",
                     L["fig_tg"].format(n=n), width="0.9", dpi=150, cites=[cites["data"]] if cit else None, steps=[], parts=tparts,
                     options=_tg_options(a, lang), presets=_tg_presets(tparts, lang), name="TG/DTG" + of)
        b.add_panel(lambda show=None, options=None: C.fig_dtg(a, lang, show=show, options=options), f"dtg{pid}", "DTG" + of,
                    (f"Massenverlustrate (DTG) von {n}{{parts}}." if de else f"Rate of mass loss (DTG) of {n}{{parts}}."),
                    cites=[cites["data"]] if cit else None, steps=["dtg"], options=_x_options(a, lang),
                    parts=([{"id": "spitzen", "label": "DTG-Spitzen" if de else "DTG peaks", "steps": ["dtg", "stufen"],
                             "caption": "DTG-Spitzen" if de else "DTG peaks"}] if st else []), spread=True)
        if hits and q is not None and drawn:
            mod = any(h.get("modelled") for h in drawn)
            hparts = [{"id": f"treffer{i}", "label": h.get("name") or f"{i}", "cites": ref_keys(b, [h], lang) if cit else []}
                      for i, h in enumerate(drawn, 1)]
            b.add_figure(lambda show=None, options=None: C.fig_search(GRID, q, hits, lang, a.name, show=show, options=options), f"suche{pid}",
                         L["fig_search"].format(n=n, mod=L["fig_search_mod"] if mod else ""), width="0.9", dpi=150,
                         steps=["suche", "dtg"], parts=_search_parts(drawn, hparts, lang),
                         name=("Bibliothekssuche" if de else "Library search") + of)
            if inc.get("data", True):
                _search_data(b, pid, q, drawn, n, lang)
        if mix and mix["query"] is not None:
            mparts = [{"id": f"komponente{i}", "label": x.get("name") or f"{i}", "cites": ref_keys(b, [x], lang) if cit else []}
                      for i, x in enumerate(mix.get("components") or [], 1)]
            b.add_figure(lambda show=None, options=None: C.fig_mixture(GRID, mix["query"], mix, lang, a.name, show=show, options=options),
                         f"mischung{pid}", L["fig_mix"].format(n=n), width="0.9", dpi=150, steps=["mischung", "dtg"],
                         parts=_mix_parts(mix, mparts, lang), spread=True, name=("Mischung" if de else "Mixture") + of)
            if inc.get("data", True):
                _mix_data(b, pid, mix, n, lang)
        if a.comp and a.comp.get("rows"):
            copt = _comp_options(a.comp, lang)
            ccap = L["fig_comp"].format(n=n, p=tx(a.comp["label"]))
            b.add_figure(lambda show=None, options=None: C.fig_composition(a.comp, lang, show=show, options=options), f"zusammensetzung{pid}",
                         ccap[:-1] + "{opt:wert}." if copt else ccap,
                         width="0.9", dpi=150, cites=[cites["comp"]] if cites.get("comp") else None, steps=["zusammensetzung"],
                         parts=[{"id": "werte", "label": "Zahlenwerte in den Balken" if de else "Values in the bars"}]
                         + ([_opt_part("bereiche", "Bereiche in der Legende" if de else "Ranges in the legend", "")]
                            if any(r.get("from") for r in a.comp["rows"]) else []),
                         options=copt, name=("Zusammensetzung" if de else "Composition") + of)
            if inc.get("data", True):
                _comp_data(b, pid, a.comp, n, lang)
        if a.deconv and not a.deconv.get("error"):
            b.add_figure(lambda show=None, options=None: C.fig_deconv(a.deconv, lang, a.name, show=show, options=options), f"trennung{pid}",
                         L["fig_dc"].format(n=n), width="0.9", dpi=150, cites=cites["fs"].split(",") if cites.get("fs") else None,
                         steps=["dtg", "trennung"], parts=_dc_parts(a.deconv, lang), spread=True,
                         name=("DTG-Trennung" if de else "DTG separation") + of)
            if inc.get("data", True):
                _dc_data(b, pid, a.deconv, n, lang)
        if a.dsc and any("error" not in p for p in (a.dsc.get("peaks") or []) + (a.dsc.get("tg") or [])):
            dk = cites["dsc"].split(",") if cites.get("dsc") else []
            dparts = _dsc_parts(a.dsc, dk, lang)
            dpre = [{"id": "bericht", "label": "Standard", "on": [p["id"] for p in dparts if not p.get("off")]},
                    {"id": "detail", "label": "Onset und Endset" if de else "Onset and endset",
                     "on": ["peaks", "peaks.onset", "peaks.endset", "glas", "glas.onset", "glas.endset"]},
                    {"id": "schlicht", "label": "Nur die Kurve" if de else "Curve only", "on": []}]
            b.add_figure(lambda show=None, options=None: C.fig_dsc(a.run, a.dsc, lang, show=show, options=options), f"dsc{pid}",
                         f"Wärmestrom von {n}{{parts}}." if lang == "de" else f"Heat flow of {n}{{parts}}.",
                         width="0.9", dpi=150, steps=["dsc"], parts=dparts, presets=dpre, spread=True, name="DSC" + of)
            if inc.get("data", True):
                _dsc_data(b, pid, a.run, a.dsc, n, lang)
    if inc.get("tables", True):
        if st:
            rows = [[str(x["no"]), _n(x.get("T_onset"), 1, lang), _n(x.get("T_peak"), 1, lang), _n(x.get("T_endset"), 1, lang),
                     _n(x["loss"], 2, lang), _n(x.get("loss_mg"), 3, lang)] for x in st]
            gain = any(x.get("gain") for x in st)
            b.add_table(f"stufen{pid}", booktabs(L["h_steps"], rows, align="rrrrrr", small=True, escape_header=False),
                        L["tab_steps"].format(n=n), cites=[cites["iso"]] if cit else None, steps=["dtg", "stufen"],
                        notes=(("Negative Verluste sind Massenzunahmen." if lang == "de" else "Negative losses are mass gains.") if gain else ""))
        rows = []
        for lv, x in (a.st.get("loss_T") or {}).items():
            if x and x.get("T") is not None:
                rows.append([f"$T_{{{lv}\\%}}$", _n(x["T"], 1, lang) + r"~\textdegree{}C"])
        res = a.st.get("residue") or {}
        if res.get("end") is not None:
            rows.append([L["res"] + (f" ({_n(res.get('T_end'), 0, lang)}~\\textdegree{{}}C)" if res.get("T_end") is not None else ""),
                         _n(res["end"], 2, lang) + r"~\%"])
        if rows:
            b.add_table(f"kennwerte{pid}", booktabs(L["h_char"], rows, align="lr", small=True), L["tab_char"].format(n=n), steps=[])
        if a.comp and a.comp.get("rows"):
            basis = a.comp.get("basis")
            rows = []
            for r in a.comp["rows"]:
                row = [tx(r["name"]), tx(f"{r['from']} – {r['to']}" if r.get("to") else r["from"]), _n(r["pct"], 2, lang)]
                if basis:                                  # ASTM D7582: wie bestimmt und wasserfrei
                    row.append(_n(r.get("dry"), 2, lang))
                rows.append(row)
            notes = " ".join(tx(w) for w in ([basis[lang if lang in basis else "en"]] if basis else []) + list(a.comp.get("warnings") or []))
            head = L["h_comp"] + ([r"trocken [\%]" if lang == "de" else r"dry [\%]"] if basis else [])
            b.add_table(f"zusammensetzung{pid}", booktabs(head, rows, align="p{5cm}p{3.5cm}rr" if basis else "p{5.5cm}p{4cm}r", small=True, escape_header=False),
                        L["tab_comp"].format(n=n, p=tx(a.comp["label"])), notes=notes,
                        cites=[cites["comp"]] if cites.get("comp") else None, steps=["zusammensetzung"])
        if a.reactions:
            rows = [[tx(r["label"]), str(r["step"]), _n(r["theory"], 2, lang), _n(r["content"], 1, lang)] for r in a.reactions]
            b.add_table(f"stoechiometrie{pid}", booktabs(L["h_rx"], rows, align="p{6.5cm}rrr", small=True, escape_header=False),
                        L["tab_rx"].format(n=n), cites=cites["stoich"].split(",") if cites.get("stoich") else None,
                        steps=["dtg", "stufen", "stoechiometrie"])
        if a.calib and a.calib.get("rows"):
            rows = [[tx(r["gas"]), _n(r["theory"], 2, lang), _n(r["measured"], 2, lang), _n(r["delta"], 2, lang)] for r in a.calib["rows"]]
            b.add_table(f"kalibrierung{pid}", booktabs(L["h_cal"], rows, align="lrrr", small=True, escape_header=False), L["tab_cal"].format(n=n), steps=[])
        cell = (lambda h: tx(C.ref_tag(h, lang)) + (cite(ref_keys(b, [h], lang)) if rk else ""))  # noqa: E731
        if hits:
            rows = [[str(h.get("rank", i + 1)), tx(h["name"]), cell(h), num(h["hqi"], 1, lang), f"{h.get('shift', 0):+d}"]
                    for i, h in enumerate(hits[:10])]
            b.add_table(f"treffer{pid}", booktabs(L["h_hits"], rows, align="rp{5cm}p{3.5cm}lr", small=True), L["tab_hits"].format(n=n), cites=rk.get("hits"),
                        steps=["suche", "dtg"])
        if mix:
            rows = [[tx(c["name"]), cell(c), num(100 * c["frac"], 1, lang)] for c in mix["components"]]
            if mix.get("inert", 0) > 0.005:
                rows.append([tx("ohne Massenverlust (inert)" if lang == "de" else "no mass loss (inert)"), "", num(100 * mix["inert"], 1, lang)])
            b.add_table(f"mischung{pid}", booktabs(L["h_mix"], rows, align="p{6.5cm}p{4.5cm}r", small=True, escape_header=False),
                        L["tab_mix"].format(n=n, h=num(mix["hqi"], 1, lang)), cites=rk.get("mix"), steps=["mischung", "dtg"])
        if a.deconv and not a.deconv.get("error"):
            rows = [[tx(p["name"]), _n(p["x0"], 1, lang), _n(p["area"], 2, lang)] for p in a.deconv["peaks"]]
            b.add_table(f"trennung{pid}", booktabs(L["h_dc"], rows, align="p{6.5cm}rr", small=True, escape_header=False), L["tab_dc"].format(n=n),
                        steps=["dtg", "trennung"])
        pk = [p for p in (a.dsc or {}).get("peaks") or [] if "error" not in p]
        if pk:
            de = lang == "de"
            kind = {"endo": "endotherm" if de else "endothermic", "exo": "exotherm" if de else "exothermic"}
            rows = [[str(i), kind[p["kind"]], _n(p["lo"], 0, lang) + "--" + _n(p["hi"], 0, lang), _n(p.get("T_onset"), 1, lang),
                     _n(p["T_peak"], 1, lang), _n(p.get("T_endset"), 1, lang),
                     _n(p["dH"], 2, lang) if p.get("dH") is not None else _n(p["area"], 2, lang) + " " + tx(p["area_unit"])]
                    for i, p in enumerate(pk, 1)]
            hdr = (["Nr.", "Art", r"Bereich [\textdegree{}C]", r"$T_\mathrm{on}$ [\textdegree{}C]", r"$T_\mathrm{p}$ [\textdegree{}C]", r"$T_\mathrm{end}$ [\textdegree{}C]", r"$\Delta h$ [J/g]"]
                   if de else ["No.", "Type", r"Range [\textdegree{}C]", r"$T_\mathrm{on}$ [\textdegree{}C]", r"$T_\mathrm{p}$ [\textdegree{}C]", r"$T_\mathrm{end}$ [\textdegree{}C]", r"$\Delta h$ [J/g]"])
            b.add_table(f"dsc-peaks{pid}", booktabs(hdr, rows, align="llrrrrr", small=True, escape_header=False),
                        (f"DSC-Peaks von {n} (lineare Basislinie, Enthalpie bezogen auf die Einwaage)." if de else
                         f"DSC peaks of {n} (linear baseline, enthalpy per initial mass)."),
                        cites=cites["dsc"].split(",")[:1] if cites.get("dsc") else None, steps=["dsc"])
        gs = [g for g in (a.dsc or {}).get("tg") or [] if "error" not in g]
        if gs:
            de = lang == "de"
            rows = [[str(i), _n(g.get("T_onset"), 1, lang), _n(g["Tg_mid"], 1, lang), _n(g.get("T_endset"), 1, lang),
                     _n(g.get("dcp"), 3, lang)] for i, g in enumerate(gs, 1)]
            hdr = (["Nr.", r"$T_\mathrm{g,on}$ [\textdegree{}C]", r"$T_\mathrm{g,mid}$ [\textdegree{}C]", r"$T_\mathrm{g,end}$ [\textdegree{}C]", r"$\Delta c_p$ [J/(g\,K)]"])
            b.add_table(f"dsc-tg{pid}", booktabs(hdr, rows, align="lrrrr", small=True, escape_header=False),
                        (f"Glasübergänge von {n} (Mittelpunkt bei halber Stufenhöhe)." if de else
                         f"Glass transitions of {n} (midpoint at half step height)."),
                        cites=cites["dsc"].split(",")[-1:] if cites.get("dsc") else None, steps=["dsc"])
    eq = None
    if a.equations and any(r.get("value") is not None for r in a.equations):
        from labcalc import formulas as F
        at = b.added_mark()
        eq = F.to_report(b, a.equations, lang, prefix=k)
        # im Methodentext stehen nur die Gleichungen des ersten Laufs (build); weitere Läufe brauchen keinen Schritt
        _eq_needs(b, at, ["gleichungen"] if prefix in ("", "p1") else [])
    a.unc_report = None
    if a.unc and a.unc.get("results") and (inc.get("values", True) or inc.get("tables", True)):
        at = b.added_mark()
        a.unc_report = UC.report(b, a.unc, lang, prefix=k)     # \labval <id>-pm/-u/-U, Budgets, Übersicht
        b.needs_since(at, ["unsicherheit"])
        ks = set(a.unc.get("keys") or [])
        if a.unc_report and cit:                       # Grundlagen der Modelle: Kalibrierung von Temperatur und Waage
            a.unc_report["cites"] = list(a.unc_report.get("cites") or []) + \
                ([mcite(b, "astm-e1582")] if "T_cal" in ks else []) + ([mcite(b, "astm-e2040")] if ks & {"bal", "drift"} else [])
    if inc.get("values", True):
        vals = []
        for x in st:
            i = x["no"]
            vals.append((f"{k}step{i}-loss", f"Verlust Stufe {i}" if lang == "de" else f"Loss step {i}", num(x["loss"], 2, lang) + r"\,\%", f"{x['loss']:.2f} %"))
            for key, lab in (("T_onset", "Onset"), ("T_peak", "DTG-Spitze" if lang == "de" else "DTG peak"), ("T_endset", "Endset")):
                if x.get(key) is not None:
                    vals.append((f"{k}step{i}-{key[2:]}", f"{lab} {i}", num(x[key], 1, lang) + r"\,\textdegree{}C", f"{x[key]:.1f} °C"))
        for lv, x in (a.st.get("loss_T") or {}).items():
            if x and x.get("T") is not None:
                vals.append((f"{k}t{lv}", f"T {lv} %", num(x["T"], 1, lang) + r"\,\textdegree{}C", f"{x['T']:.1f} °C"))
        res = a.st.get("residue") or {}
        if res.get("end") is not None:
            vals.append((f"{k}residue", L["res"], num(res["end"], 2, lang) + r"\,\%", f"{res['end']:.2f} %"))
        if a.comp:
            for i, r in enumerate(a.comp.get("rows") or [], 1):
                vals.append((f"{k}comp{i}", tx(r["name"]), num(r["pct"], 2, lang) + r"\,\%", f"{r['pct']:.2f} %"))
        for i, r in enumerate(a.reactions, 1):
            vals.append((f"{k}content{i}", tx(r["label"]), num(r["content"], 1, lang) + r"\,\%", f"{r['content']:.1f} %"))
        for i, p in enumerate([p for p in (a.dsc or {}).get("peaks") or [] if "error" not in p], 1):
            vals.append((f"{k}dsc{i}-tp", f"DSC Peak {i}", num(p["T_peak"], 1, lang) + r"\,\textdegree{}C", f"{p['T_peak']:.1f} °C"))
            if p.get("dH") is not None:
                vals.append((f"{k}dsc{i}-dh", f"Delta h {i}", num(p["dH_signed"], 2, lang) + r"\,J/g", f"{p['dH_signed']:.2f} J/g"))
        for i, g in enumerate([g for g in (a.dsc or {}).get("tg") or [] if "error" not in g], 1):
            vals.append((f"{k}tg{i}", f"Tg {i}", num(g["Tg_mid"], 1, lang) + r"\,\textdegree{}C", f"{g['Tg_mid']:.1f} °C"))
        if hits:
            vals.append((f"{k}hit1", "Bester Treffer" if lang == "de" else "Best hit", tx(hits[0]["name"]), hits[0]["name"]))
            vals.append((f"{k}hqi1", "Trefferwert" if lang == "de" else "Hit score", num(hits[0]["hqi"], 1, lang), f"{hits[0]['hqi']:.1f}"))
        if vals:
            b.add_values(vals, needs={v[0]: _value_steps(v[0][len(k):]) for v in vals if _value_steps(v[0][len(k):])})
        VC.add_catalogue(b, a, s, hits, mix, lang, prefix)   # alles Weitere aus Abbildungen und Tabellen, mit Gleichungen
    VC.describe_rest(b, lang, prefix, VC.run_name(a), a.equations, a.variables)
    if inc.get("data", True):
        r = a.run
        step = max(1, len(r.m) // 3000)
        d = a.st.get("dtg") or {}
        dt = -np.nan_to_num(d.get("dT"), nan=0.0) if d.get("dT") is not None else np.zeros(len(r.m))
        b.add_data_csv(f"tg{pid}", ["t_min", "T_C", "m_pct", "dtg_pct_C"],
                       [[float(x), float(y), float(z), float(w)] for x, y, z, w in
                        zip(r.time()[::step], np.nan_to_num(r.T[::step]), r.pct()[::step], dt[::step])],
                       f"TG/DTG {n}.", labels={"T_C": r"T [\textdegree{}C]", "m_pct": r"m [\%]", "dtg_pct_C": r"DTG [\%/\textdegree{}C]"},
                       plot={"x": "T_C", "y": "m_pct"})
    return cites, hits, mix, eq


def _value_steps(key: str) -> list[str]:
    """Methodenschritte, die ein einzeln eingefügter Wert braucht (Schlüssel ohne Präfix der Messung)."""
    for pre, steps in (("step", ["dtg", "stufen"]), ("comp", ["zusammensetzung"]), ("content", ["dtg", "stufen", "stoechiometrie"]),
                       ("dsc", ["dsc"]), ("tg", ["dsc"]), ("hit", ["suche", "dtg"]), ("hqi", ["suche", "dtg"])):
        if key.startswith(pre):
            return steps
    return []


_RESULT_STEPS = ["dtg", "stufen", "zusammensetzung", "stoechiometrie", "trennung", "suche", "mischung", "dsc", "unsicherheit"]


def _dsc_text(a: Analysis, c, lang: str) -> str:
    """Methodensatz zur Wärmestromauswertung (TGA-03)."""
    d = a.dsc or {}
    if not any("error" not in p for p in (d.get("peaks") or []) + (d.get("tg") or [])):
        return ""
    de = lang == "de"
    conv = ("exotherm nach oben" if d["sign"] == "exo_up" else "endotherm nach oben") if de else \
        ("exothermic up" if d["sign"] == "exo_up" else "endothermic up")
    if de:
        t = (f" Das Wärmestromsignal ({conv}) wurde nach ISO~11357-1{c('dsc')} ausgewertet: lineare Basislinie zwischen den "
             "Bereichsgrenzen, Peakfläche über der Zeit, extrapolierte Onset- und Endtemperatur als Schnitt der Wendetangente "
             "mit der Basislinie; Enthalpien sind auf die Einwaage bezogen und endotherm positiv.")
        if d.get("tg"):
            t += " Glasübergänge: Mittelpunkttemperatur bei halber Stufenhöhe zwischen den extrapolierten Basislinien (ISO~11357-2)."
        if d["unit"] == "uV":
            t += " Das Signal liegt in µV vor (nicht kalibriert); angegeben sind nur Flächen."
        t += " Temperatur- und Wärmestromkalibrierung stammen aus dem Gerät und wurden nicht geprüft."
    else:
        t = (f" The heat-flow signal ({conv}) was evaluated according to ISO~11357-1{c('dsc')}: linear baseline between the range "
             "limits, peak area over time, extrapolated onset and endset as intersection of the inflection tangent with the "
             "baseline; enthalpies refer to the initial mass and are positive for endothermic events.")
        if d.get("tg"):
            t += " Glass transitions: midpoint temperature at half step height between the extrapolated baselines (ISO~11357-2)."
        if d["unit"] == "uV":
            t += " The signal is in µV (not calibrated); only areas are given."
        t += " Temperature and heat-flow calibration come from the instrument and were not checked."
    return t


def _ds_sentence(a: Analysis, lang: str, named: bool = False) -> str:
    """DP-13: Herkunft eines Laufs aus einem Datensatz der Datenaufbereitung (ID und Version)."""
    d = (a.orig.meta or {}).get("dataset") or {}
    if not d.get("share"):
        return ""
    n = int(d.get("excluded") or 0)
    if lang == "de":
        s = (f"Die Messwerte{' von ' + a.name if named else ''} stammen aus dem Datensatz „{d.get('title') or d['share']}“ "
             f"(ID {d['share']}, Version {d.get('version')}) der Datenaufbereitung")
        s += f"; {n} als ausgeschlossen markierte Zeile{'n' if n != 1 else ''} blieb{'en' if n != 1 else ''} unberücksichtigt." if n else "."
    else:
        s = (f"The data{' of ' + a.name if named else ''} come from dataset “{d.get('title') or d['share']}” "
             f"(ID {d['share']}, version {d.get('version')}) of the data preparation module")
        s += f"; {n} row{'s' if n != 1 else ''} marked as excluded {'were' if n != 1 else 'was'} left out." if n else "."
    return tx(s)


def _weights_text(a: Analysis, lang: str) -> str:
    """Gewichtung des Trefferwerts (Kurve/Stufen), wie sie bei der Suche gewählt war."""
    s = a.state.get("search") or {}
    mode = s.get("mode") or "both"
    de = lang == "de"
    if mode == "curve":
        return " Trefferwert: nur Kurvenvergleich." if de else " Hit score: curve comparison only."
    if mode == "steps":
        return " Trefferwert: nur Stufenvergleich." if de else " Hit score: step comparison only."
    try:
        w = float(s.get("w_curve", 0.6) if s.get("w_curve") is not None else 0.6)
    except (TypeError, ValueError):
        w = 0.6
    pc, ps = num(100 * w, 0, lang), num(100 * (1 - w), 0, lang)
    return (f" Trefferwert: {pc}~\\% Kurven- und {ps}~\\% Stufenvergleich." if de else
            f" Hit score: {pc}~\\% curve and {ps}~\\% step comparison.")


def _hold_text(a: Analysis, lang: str) -> str:
    """Wo die Massen für Feuchte und flüchtige Anteile abgelesen wurden (nach der Haltestufe oder beim ersten Erreichen)."""
    comp = a.comp or {}
    hold = comp.get("hold")
    if not hold or comp.get("preset") not in ("e1131", "d7582"):
        return ""
    p = comp.get("params") or {}
    de = lang == "de"
    out = ""
    for key, what_de, what_en in (("T1", "Feuchte bzw. leichtflüchtige Anteile", "moisture or light volatiles"),
                                  ("T2", "Flüchtige Anteile", "volatile matter")):
        if key == "T2" and comp.get("switch"):
            continue
        T = num(float(p.get(key, 0)), 0, lang)
        if hold.get(key):
            out += (f" {what_de} wurden am Ende der isothermen Haltestufe bei {T}~\\textdegree{{}}C abgelesen." if de else
                    f" {what_en[0].upper() + what_en[1:]} were read at the end of the isothermal hold at {T}~\\textdegree{{}}C.")
        else:
            out += (f" {what_de} wurden beim ersten Erreichen von {T}~\\textdegree{{}}C abgelesen (kein isothermer Abschnitt)." if de else
                    f" {what_en[0].upper() + what_en[1:]} were read on first reaching {T}~\\textdegree{{}}C (no isothermal segment).")
    return out


def _conditions(a: Analysis, lang: str) -> list[str]:
    """Messbedingungen eines Laufs für den Methodentext; eine geratene Einwaage wird als solche genannt."""
    de = lang == "de"
    o = a.orig
    meta = o.meta
    bits = []
    if o.m0 and meta.get("m0_from"):
        bits.append((f"Einwaage nicht in der Datei, aus dem ersten Messwert angenommen: {num(o.m0, 3, lang)}~mg" if de else
                     f"sample mass not in the file, assumed from the first reading: {num(o.m0, 3, lang)}~mg"))
    elif o.m0:
        bits.append((f"Einwaage {num(o.m0, 3, lang)}~mg" if de else f"sample mass {num(o.m0, 3, lang)}~mg"))
    if meta.get("rate"):
        bits.append((f"Heizrate {num(meta['rate'], 1, lang)}~K/min" if de else f"heating rate {num(meta['rate'], 1, lang)}~K/min"))
    if meta.get("gas"):
        g = " → ".join(meta.get("gases") or [meta["gas"]])
        bits.append(("Atmosphäre " if de else "atmosphere ") + tx(g))
    if meta.get("crucible"):
        bits.append(("Tiegel " if de else "crucible ") + tx(meta["crucible"]))
    if meta.get("instrument"):
        bits.append(tx(meta["instrument"]))
    return bits


def _derived_text(a: Analysis, lang: str) -> str:
    """Abgeleiteter Lauf (Leerkurve abgezogen, Mittel mehrerer Läufe): der Bericht nennt, was gerechnet wurde."""
    meta = a.orig.meta
    d = meta.get("derived")
    if not d:
        o = str(meta.get("origin") or "")             # ältere gespeicherte Läufe: nur die Herkunftszeile
        d = o if re.search(r"Leerkurve|^Mittel aus", o) else ""
    if not d:
        return ""
    return tx((f"Die Kurve ist abgeleitet: {d}." if lang == "de" else f"The curve is derived: {d}."))


def _read_text(a: Analysis, lang: str) -> str:
    """Was beim Einlesen geraten oder angenommen wurde (Temperatureinheit, Spaltenrollen, Masse ohne Leerkurvenkorrektur)."""
    meta = a.orig.meta
    out = []
    if meta.get("guessed") and not meta.get("derived"):
        out.append("Die Spaltenzuordnung wurde aus der Reihenfolge der Spalten geraten." if lang == "de" else
                   "The column assignment was guessed from the column order.")
    for nt in meta.get("read_notes") or []:
        out.append(one(str(nt), lang))
    if not out:
        return ""
    head = " Hinweise beim Einlesen: " if lang == "de" else " Notes from reading the file: "
    return head + " ".join(tx(x) for x in out)


def _step_opts(a: Analysis) -> dict:
    return {**ST.DEFAULT, **((a.state.get("steps") or {}).get("opts") or {})}


def _proc_sig(a: Analysis) -> tuple:
    """Alles, was die Bearbeitung und Stufenerkennung eines Laufs bestimmt (für den Vergleich mehrerer Läufe)."""
    o = _step_opts(a)
    return (tuple(a.proc.steps), round(float(a.st.get("width", o["width"])), 3), round(float(o["rel"]), 4), round(float(o["min_loss"]), 4),
            round(float(o["edge"]), 4), bool(a.st.get("manual")))


def _differs(a1: Analysis, a: Analysis, lang: str) -> str:
    """Satz zu einem weiteren Lauf eines Vergleichs, wenn er sich in Messbedingungen, Ableitung, Einleseannahmen oder
    in der Bearbeitung vom ersten unterscheidet (sonst leer). Jeder Lauf hat seine eigene Bearbeitung."""
    de = lang == "de"
    parts = []
    c1, c2 = _conditions(a1, lang), _conditions(a, lang)
    if c1 != c2:
        parts.append((f"Messbedingungen: {', '.join(c2) if c2 else 'nicht in der Datei'}." if de else
                      f"Conditions: {', '.join(c2) if c2 else 'not in the file'}."))
    dv = _derived_text(a, lang)
    if dv and dv != _derived_text(a1, lang):
        parts.append(dv)
    rt = _read_text(a, lang)
    if rt and rt != _read_text(a1, lang):
        parts.append(rt.strip())
    if _proc_sig(a1) != _proc_sig(a):
        proc = "; ".join(tx(x) for x in a.proc.steps)
        w = _step_opts(a)
        wd = a.st.get("width", w["width"])
        extra = (f" DTG-Fenster {num(wd, 0, lang)}~K." if de else f" DTG window {num(wd, 0, lang)}~K.")
        if a.st.get("manual"):
            extra += (" Stufengrenzen von Hand gesetzt." if de else " Step limits set by hand.")
        parts.append((f"Bearbeitung: {proc if proc else 'keine'}." if de else f"Processing: {proc if proc else 'none'}.") + extra)
    if not parts:
        return ""
    return (f"Für {tx(a.name)}: " if de else f"For {tx(a.name)}: ") + " ".join(parts)


def _methods(a: Analysis, cites: dict, hits, mix, eq, lang: str) -> str:
    c = lambda k: (r"~\cite{" + cites[k] + "}") if cites.get(k) else ""  # noqa: E731
    de = lang == "de"
    r, o = a.run, a.orig
    meta = o.meta
    bits = _conditions(a, lang)
    st_ = a.steps
    proc = "; ".join(tx(x) for x in a.proc.steps)
    w = _step_opts(a)
    width = a.st.get("width", w.get("width", 4.0))
    if de:
        t = (f"Der Lauf {tx(a.name)}{c('data')} ({', '.join(bits) if bits else 'Messbedingungen nicht in der Datei'}) wurde nach "
             f"ISO~11358-1{c('iso')} ausgewertet.")
        dv = _derived_text(a, lang)
        t += f" {dv}" if dv else ""
        t += _read_text(a, lang)
        ds = _ds_sentence(a, lang)
        t += f" {ds}" if ds else ""
        t += f" Bearbeitung: {proc}." if proc else ""
        if cites.get("tcal"):
            t += (f" Die Temperaturachse wurde linear korrigiert ($T' = a + bT$; zur Temperaturkalibrierung von Thermowaagen vgl. "
                  f"ASTM~E1582{c('tcal')}); $a$ und $b$ wurden vom Anwender vorgegeben.")
        t += step_tag("dtg")
        t += (f" Die DTG wurde mit einem Savitzky-Golay-Filter{c('sg')} über etwa {num(width, 0, lang)}~K berechnet"
              + (f" (Fenster wegen Messrauschens von {num(w['width'], 0, lang)} auf {num(width, 0, lang)}~K erweitert)"
                 if width > float(w["width"]) + 1e-9 else "") + "."
              + step_tag("stufen") + " Stufen wurden aus den Spitzen der Massenverlustrate bestimmt" +
              (" (Grenzen von Hand gesetzt)" if a.st.get("manual") else
               f" (Spitzen von Verlust und Zunahme mit mindestens {num(100 * w['rel'], 0, lang)}~\\% der höchsten Spitze und dem "
               f"{num(ST.SNR_PEAK, 0, lang)}-fachen Rauschen der DTG; Mindestmassenänderung {num(w['min_loss'], 1, lang)}~\\%; Grenzen im "
               f"Minimum der Rate zwischen zwei Spitzen bzw. am Rand dort, wo die Rate auf {num(100 * w['edge'], 0, lang)}~\\% der Spitze fällt)") +
              "; die extrapolierte Onset- und Endtemperatur ist der Schnittpunkt der Tangente im Wendepunkt der TG-Kurve über "
              "der Temperatur (örtliche Steigung dm/dT) mit der verlängerten Basislinie vor bzw. nach der Stufe. "
              "$T_{x\\%}$ ist die Temperatur, bei der der Massenverlust $x$~\\% der Bezugsmasse (100~\\%) erreicht (lineare Interpolation); "
              "der Rückstand ist der Median der letzten drei Messpunkte.")
        if a.st.get("noisy"):
            t += " Die Massenkurve ist verrauscht; Stufen und Onsets sind entsprechend unsicher."
        if any(s.get("gain") for s in st_):
            t += " Negative Verluste bezeichnen Massenzunahmen."
        if a.comp and a.comp.get("rows"):
            t += step_tag("zusammensetzung") + f" {tx(a.comp.get('sentence') or 'Die Zusammensetzung folgt ' + str(a.comp['label']))}{c('comp')}."
            t += _hold_text(a, lang)
        if a.reactions:
            t += step_tag("stoechiometrie") + f" Gehalte aus Stufen wurden über die theoretischen Massenverluste der Zersetzung berechnet (Atomgewichte nach IUPAC{c('stoich')})."
        if a.deconv and not a.deconv.get("error"):
            t += step_tag("trennung") + f" Überlappende Stufen wurden durch Anpassung von Fraser-Suzuki-Spitzen an die DTG getrennt{c('fs')}."
        if hits:
            libs = ", ".join(sorted({tx(h.get('lib_name', '')) for h in hits}))
            t += step_tag("suche") + (f" Zur Identifizierung wurde die DTG mit Referenzen aus {libs} verglichen (Kurvenähnlichkeit und Stufenwerte, "
                  f"vgl. Schindler u.~a.{c('schindler')}); Referenzen durften um bis zu ±{int((a.state.get('search') or {}).get('shift', 20))}~K verschoben werden.")
            t += _weights_text(a, lang)
            if any(h.get("lib") == MODEL_ID for h in hits):
                t += " Modellreferenzen sind aus veröffentlichten Stufenwerten berechnet, nicht gemessen; Treffer daraus sind Hinweise."
            if cites.get("refs"):
                t += f" Quellen der Referenzen:{c('refs')}."
        if mix:
            t += step_tag("mischung") + " Für die Mischungsanalyse wurde die DTG als nichtnegative Summe von Referenz-DTGs angepasst; die Gewichte sind Massenanteile."
        t += step_tag("dsc") + _dsc_text(a, c, lang)
        if eq and eq.get("latex"):
            t += step_tag("gleichungen") + "\n\n" + eq["latex"]
    else:
        t = (f"Run {tx(a.name)}{c('data')} ({', '.join(bits) if bits else 'conditions not in the file'}) was evaluated according to "
             f"ISO~11358-1{c('iso')}.")
        dv = _derived_text(a, lang)
        t += f" {dv}" if dv else ""
        t += _read_text(a, lang)
        ds = _ds_sentence(a, lang)
        t += f" {ds}" if ds else ""
        t += f" Processing: {proc}." if proc else ""
        if cites.get("tcal"):
            t += (f" The temperature axis was corrected linearly ($T' = a + bT$; for the temperature calibration of thermogravimetric "
                  f"analyzers cf. ASTM~E1582{c('tcal')}); $a$ and $b$ were set by the user.")
        t += step_tag("dtg")
        t += (f" The DTG was calculated with a Savitzky-Golay filter{c('sg')} over about {num(width, 0, lang)}~K"
              + (f" (window widened from {num(w['width'], 0, lang)} to {num(width, 0, lang)}~K because of measurement noise)"
                 if width > float(w["width"]) + 1e-9 else "") + "."
              + step_tag("stufen") + " Steps were taken from the peaks of the mass loss rate" +
              (" (limits set by hand)" if a.st.get("manual") else
               f" (peaks of loss and gain of at least {num(100 * w['rel'], 0, lang)}~\\% of the highest peak and {num(ST.SNR_PEAK, 0, lang)} times "
               f"the DTG noise; minimum mass change {num(w['min_loss'], 1, lang)}~\\%; limits at the minimum of the rate between two peaks "
               f"or, at the edge, where the rate falls to {num(100 * w['edge'], 0, lang)}~\\% of the peak)") +
              "; the extrapolated onset and endset are the intersections of the tangent at the inflection point of the TG "
              "curve over temperature (local slope dm/dT) with the extended baseline before and after the step. "
              "$T_{x\\%}$ is the temperature at which the mass loss reaches $x$~\\% of the reference mass (100~\\%), by linear "
              "interpolation; the residue is the median of the last three data points.")
        if a.st.get("noisy"):
            t += " The mass curve is noisy; steps and onsets are correspondingly uncertain."
        if any(s.get("gain") for s in st_):
            t += " Negative losses denote mass gains."
        if a.comp and a.comp.get("rows"):
            t += step_tag("zusammensetzung") + f" {tx(a.comp.get('sentence') or 'The composition follows ' + str(a.comp['label']))}{c('comp')}."
            t += _hold_text(a, lang)
        if a.reactions:
            t += step_tag("stoechiometrie") + f" Contents were calculated from theoretical decomposition losses (IUPAC atomic weights{c('stoich')})."
        if a.deconv and not a.deconv.get("error"):
            t += step_tag("trennung") + f" Overlapping steps were separated by fitting Fraser-Suzuki peaks to the DTG{c('fs')}."
        if hits:
            libs = ", ".join(sorted({tx(h.get('lib_name', '')) for h in hits}))
            t += step_tag("suche") + (f" For identification the DTG was compared with references from {libs} (curve similarity and step values, cf. "
                  f"Schindler et al.{c('schindler')}).")
            t += _weights_text(a, lang)
            if any(h.get("lib") == MODEL_ID for h in hits):
                t += " Model references are calculated from published step values, not measured; their hits are indications."
            if cites.get("refs"):
                t += f" Sources of the references:{c('refs')}."
        if mix:
            t += step_tag("mischung") + " For the mixture analysis the DTG was fitted as a non-negative sum of reference DTGs; weights are mass fractions."
        t += step_tag("dsc") + _dsc_text(a, c, lang)
        if eq and eq.get("latex"):
            t += step_tag("gleichungen") + "\n\n" + eq["latex"]
    ut = UC.methods_text(a.unc, getattr(a, "unc_report", None), lambda ks: cite(ks) if ks else "", lang)
    if ut:                                             # Messunsicherheit: Verfahren, Eingangsgrössen, Modelle
        t += step_tag("unsicherheit") + "\n\n" + ut
    return t + "\n"


def _results(a: Analysis, hits, mix, lang: str, slug: str, prefix: str) -> str:
    de = lang == "de"
    k = (prefix + "-") if prefix else ""
    parts = []
    st = a.steps
    if st:
        lst = ", ".join(f"\\labval{{{slug}}}{{{k}step{x['no']}-loss}}" + (f" (Spitze \\labval{{{slug}}}{{{k}step{x['no']}-peak}})" if de and x.get("T_peak") is not None
                                                                            else f" (peak \\labval{{{slug}}}{{{k}step{x['no']}-peak}})" if x.get("T_peak") is not None else "")
                        for x in st)
        parts.append((f"{tx(a.name)} verliert in {len(st)} Stufe{'n' if len(st) > 1 else ''} Masse: {lst}." if de else
                      f"{tx(a.name)} loses mass in {len(st)} step{'s' if len(st) > 1 else ''}: {lst}."))
    if (a.st.get("loss_T") or {}).get("5"):
        parts.append((f"5~\\% Massenverlust sind bei \\labval{{{slug}}}{{{k}t5}} erreicht." if de else
                      f"5~\\% mass loss is reached at \\labval{{{slug}}}{{{k}t5}}."))
    if (a.st.get("residue") or {}).get("end") is not None:
        parts.append((f"Der Rückstand beträgt \\labval{{{slug}}}{{{k}residue}}." if de else f"The residue is \\labval{{{slug}}}{{{k}residue}}."))
    if a.calib and a.calib.get("rows"):
        parts.append(("Die Kalibrierprüfung mit Calciumoxalat ist " + ("bestanden." if a.calib["ok"] else "nicht bestanden.")) if de else
                     ("The calcium oxalate check " + ("passed." if a.calib["ok"] else "failed.")))
    if hits:
        parts.append((f"Bester Bibliothekstreffer ist \\labval{{{slug}}}{{{k}hit1}} (Wert \\labval{{{slug}}}{{{k}hqi1}})." if de else
                      f"The best library hit is \\labval{{{slug}}}{{{k}hit1}} (score \\labval{{{slug}}}{{{k}hqi1}})."))
    if mix:
        comp = ", ".join(f"{tx(c['name'])} ({num(100 * c['frac'], 0, lang)}~\\%)" for c in mix["components"])
        parts.append((f"Als Mischung passt {comp}." if de else f"As a mixture, {comp} fits."))
    return " ".join(parts) + "\n" if parts else ""


def _kinetics(b: Bundle, analyses, req: dict, lang: str, inc: dict) -> str:
    de = lang == "de"
    ids = set(req.get("names") or [])
    runs = [a.run for a, _, _ in analyses if not ids or a.name in ids]
    res = K.run_all(runs, float(req["T_lo"]), float(req["T_hi"]), req.get("opts"), lang)
    keys = {}
    if inc.get("citations", True):
        for kk in ("friedman", "ozawa", "flynnwall", "kas", "starink", "vyazovkin1997", "senumyang", "kissinger", "coatsredfern",
                   "ictac2011", "ictac2014", "astm-e1641", "doyle"):
            keys[kk] = mcite(b, kk)
        if any("2020" in w for w in res["iso"]["warnings"]):   # die Warnung nennt ICTAC 2020: Eintrag mitführen
            keys["ictac2020"] = mcite(b, "ictac2020")
        if res.get("lifetime"):
            keys["e1877"] = mcite(b, "astm-e1877")
            if res["lifetime"].get("method") == "toop":
                keys["toop"] = mcite(b, "toop1971")
    if inc.get("figures", True):
        kparts = _kin_parts(res, keys, lang)
        kpre = [{"id": "bericht", "label": "Standard", "on": [p["id"] for p in kparts if not p.get("off")]},
                {"id": "alle", "label": "Alle Verfahren" if de else "All methods", "on": [*C.KIN_METHODS, "starink", "ci"]},
                {"id": "friedman", "label": "Nur Friedman" if de else "Friedman only", "on": ["friedman", "ci"]}]
        b.add_figure(lambda show=None, options=None: C.fig_kinetics(res, lang, show=show, options=options), "kinetik",
                     T[lang]["fig_kin"].format(k=len(runs)).replace("ₐ", "$_a$").replace("α", r"$\alpha$"),
                     width="0.95", dpi=150, steps=["kinetik"], parts=kparts, presets=kpre, name="Kinetik" if de else "Kinetics")
        if inc.get("data", True):
            _kin_data(b, res, lang)
        if (res.get("master") or {}).get("ranking"):
            best = res["master"]["ranking"][0]["model"]
            b.add_panel(lambda show=None, options=None: C.fig_master(res, lang, show=show, options=options), "kinetik-master", "Master-Plot",
                        ("Master-Plot der Kinetik: y(α)/y(0,5) über dem Umsatz α{parts}." if de else
                         "Master plot of the kinetics: y(α)/y(0.5) over conversion α{parts}.").replace("α", r"$\alpha$"),
                        cites=[keys["ictac2011"]] if "ictac2011" in keys else None, steps=["kinetik"],
                        parts=[{"id": "messung", "label": "Messung je Heizrate" if de else "Measurement per heating rate",
                                "caption": "den Messungen je Heizrate" if de else "the measurements per heating rate"},
                               {"id": "mittel", "label": "Mittel der Messung" if de else "Mean of the measurement",
                                "caption": "ihrem Mittel" if de else "their mean"},
                               {"id": "bestes", "label": f"Bestes Modell ({best})" if de else f"Best model ({best})",
                                "caption": f"dem am besten passenden Modell {tx(best)}" if de else f"the best-fitting model {tx(best)}"},
                               _opt_part("modelle", "Alle übrigen Modelle" if de else "All other models", "",
                                         "den übrigen Reaktionsmodellen" if de else "the other reaction models")])
    meths = ["friedman", "ofw", "kas", "starink", "vyazovkin"]
    if inc.get("tables", True):
        al = [x for x in res["iso"]["alphas"] if abs(round(x * 10) - x * 10) < 1e-6]
        rows = []
        for x in al:
            row = [num(x, 1, lang)]
            for m in meths:
                r = next((y for y in res["iso"]["methods"][m] if abs(y["alpha"] - x) < 1e-6), None)
                row.append("--" if r is None else num(r["E"], 1, lang) + (f" ± {num(r['ci'], 1, lang)}" if r.get("ci") else ""))
            rows.append(row)
        head = [r"$\alpha$", "Friedman", "OFW", "KAS", "Starink", "Vyazovkin"]
        b.add_table("kinetik", booktabs(head, rows, align="rrrrrr", small=True, escape_header=False), T[lang]["tab_kin"].replace("ₐ", "$_a$"), steps=["kinetik"])
    vals = []
    for m in meths:
        s = res["iso"]["summary"].get(m)
        if s:
            vals.append((f"ea-{m}", f"Eₐ {C.METHOD_LABEL[m]}".replace("ₐ", "a"), num(s["mean"], 1, lang) + r"\,kJ/mol", f"{s['mean']:.1f} kJ/mol"))
    kis = res.get("kissinger") or {}
    if kis.get("E"):
        vals.append(("ea-kissinger", "Ea Kissinger", num(kis["E"], 1, lang) + r"\,kJ/mol", f"{kis['E']:.1f} kJ/mol"))
    if inc.get("values", True) and vals:
        b.add_values(vals, needs={v[0]: ["kinetik"] for v in vals})
    if inc.get("values", True):
        VC.add_kinetics(b, res, lang)
    st0 = next((a.state for a, _, _ in analyses if UC.active(a.state)), None)
    kin_unc = ""
    if st0 is not None:                                # Vertrauensbereiche im Stil der Messunsicherheit (nicht doppelt)
        ku = UC.kinetics(res, st0, lang)
        uo = UC.report(b, None, lang, extra=ku, table="unsicherheit-kinetik") if ku else None
        if uo:
            kin_unc = " " + UC.methods_text({"method": UC.method(st0), "keys": []}, uo,
                                            lambda ks: cite(ks) if ks else "", lang, kin=True)
    c = lambda *ks: r"~\cite{" + ",".join(keys[x] for x in ks if x in keys) + "}" if keys else ""  # noqa: E731

    def warn_tex(w: str) -> str:
        """Warnung als LaTeX; „(ICTAC 2011, 2020)“ wird zu einem echten Zitat."""
        mark = "XXICTACXX"
        out = tx(w.replace("(ICTAC 2011, 2020)", mark))
        return out.replace(mark, "(ICTAC" + c("ictac2011", "ictac2020") + ")")
    s = res["iso"]["summary"]
    betas = ", ".join(num(x, 1, lang) for x in res["iso"]["betas"])
    doyle = res["iso"].get("ofw") == "doyle"
    lt = res.get("lifetime")
    rep = res.get("replicates") or []
    n_rate = len(res["iso"]["betas"])
    sds = [g["T_sd"] for g in rep if g.get("T_sd") is not None]
    if de:
        runs_de = (f"{len(runs)} Läufen bei {n_rate} Heizraten ({betas}~K/min; Wiederholungen derselben Heizrate wurden bei gleichem Umsatz "
                   f"gemittelt, Streuung der Temperatur im Mittel {num(float(np.mean(sds)), 1, lang)}~K)" if rep and sds else
                   f"{len(runs)} Läufen mit {betas}~K/min")
        t = (f"Die Kinetik der Stufe zwischen {num(req['T_lo'], 0, lang)} und {num(req['T_hi'], 0, lang)}~\\textdegree{{}}C wurde aus {runs_de} "
             f"nach den Empfehlungen des ICTAC{c('ictac2011', 'ictac2014')} bestimmt: isokonversional nach Friedman{c('friedman')}, "
             f"Ozawa-Flynn-Wall{c('ozawa', 'flynnwall', 'astm-e1641')}, Kissinger-Akahira-Sunose{c('kas')}, Starink{c('starink')} und "
             f"Vyazovkin{c('vyazovkin1997', 'senumyang')}, dazu Kissinger{c('kissinger')} und Coats-Redfern{c('coatsredfern')}. "
             "Die Heizrate jedes Laufs wurde aus dem Temperaturverlauf im ausgewerteten Bereich bestimmt (Median von d$T$/d$t$); "
             "eine Angabe der Datei gilt nur, wenn sie um höchstens 3~\\% davon abweicht.")
        if doyle:
            t += (f" Für OFW wurde der konstante Faktor 1,052 der Doyle-Näherung{c('doyle')} verwendet (nicht iteriert); E$_a$ ist dadurch "
                  "für E$_a$/(RT) um 30 um etwa 1~\\% zu hoch.")
        else:
            t += (f" Für OFW wurde E$_a$ ausgehend von der Doyle-Näherung{c('doyle')} (Faktor 1,052) wie in ASTM~E1641 iterativ mit dem Faktor "
                  f"$b(E_a/RT)$ verfeinert; $b$ wurde aus der exakten Ableitung des Temperaturintegrals (Näherung nach Senum und Yang{c('senumyang')}) "
                  "berechnet, nicht aus der Tabelle der Norm.")
        t += (" Das Vyazovkin-Verfahren ist in seiner Grundform umgesetzt (Temperaturintegral von 0 bis $T_\\alpha$ bei linearem Heizen). "
              "Vertrauensbereiche: 95~\\%, Student-$t$ mit $n-2$ Freiheitsgraden ($n$ = Zahl der Heizraten).")
        if s.get("friedman"):
            t += f" Im Bereich $\\alpha$~=~0,1--0,9 beträgt E$_a$ nach Friedman im Mittel {num(s['friedman']['mean'], 1, lang)}~kJ/mol (Spanne {num(s['friedman']['min'], 0, lang)}--{num(s['friedman']['max'], 0, lang)})."
        if res.get("model"):
            t += f" Der Master-Plot passt am besten zum Modell {tx(res['model'])} ({tx(K.MODELS[res['model']][0])})."
        for w in res["iso"]["warnings"]:
            t += " " + warn_tex(w)
        if lt and lt.get("method") == "toop":
            t += (f" Die Lebensdauer bis {num(100 * lt['alpha_f'], 0, lang)}~\\% Umsatz wurde ohne Reaktionsmodell über die "
                  f"Toop-Beziehung{c('toop')} berechnet, auf der ASTM~E1877{c('e1877')} beruht: "
                  "$t_f = (E_a/(R\\beta))\\,p(E_a/(RT_c))\\,\\exp(E_a/(RT))$, mit $T_c$ der Temperatur bei diesem Umsatz im dynamischen "
                  f"Lauf und E$_a$~=~{num(lt['E'], 1, lang)}~kJ/mol (OFW bei diesem Umsatz, iteriert). Die Umsetzung wurde nicht gegen "
                  "den Text der Norm geprüft. Sie ist eine Extrapolation weit unter den Messtemperaturen und nur als Anhaltswert zu verstehen.")
        elif lt:
            t += (f" Die Lebensdauer bis {num(100 * lt['alpha_f'], 0, lang)}~\\% Umsatz wurde durch Arrhenius-Extrapolation mit dem Modell "
                  f"{tx(lt.get('model') or '')} und $A$ aus den Friedman-Achsenabschnitten berechnet (in Anlehnung an ASTM~E1877{c('e1877')}, "
                  "nicht gegen den Text der Norm geprüft). Sie ist eine Extrapolation weit unter den Messtemperaturen und nur als "
                  "Anhaltswert zu verstehen.")
    else:
        runs_en = (f"{len(runs)} runs at {n_rate} heating rates ({betas}~K/min; replicates at the same heating rate were averaged at "
                   f"equal conversion, mean scatter of the temperature {num(float(np.mean(sds)), 1, lang)}~K)" if rep and sds else
                   f"{len(runs)} runs at {betas}~K/min")
        t = (f"The kinetics of the step between {num(req['T_lo'], 0, lang)} and {num(req['T_hi'], 0, lang)}~\\textdegree{{}}C were determined from {runs_en} "
             f"following the ICTAC recommendations{c('ictac2011', 'ictac2014')}: isoconversional methods of Friedman{c('friedman')}, "
             f"Ozawa-Flynn-Wall{c('ozawa', 'flynnwall', 'astm-e1641')}, Kissinger-Akahira-Sunose{c('kas')}, Starink{c('starink')} and "
             f"Vyazovkin{c('vyazovkin1997', 'senumyang')}, plus Kissinger{c('kissinger')} and Coats-Redfern{c('coatsredfern')}. "
             "The heating rate of each run was determined from the temperature course in the evaluated range (median of d$T$/d$t$); "
             "a value stated in the file is used only if it deviates from it by at most 3~\\%.")
        if doyle:
            t += (f" For OFW the constant factor 1.052 of Doyle's approximation{c('doyle')} was used (not iterated); E$_a$ is therefore about "
                  "1~\\% too high for E$_a$/(RT) near 30.")
        else:
            t += (f" For OFW, E$_a$ was refined iteratively as in ASTM~E1641, starting from Doyle's approximation{c('doyle')} (factor 1.052), with "
                  f"the factor $b(E_a/RT)$; $b$ was calculated from the exact derivative of the temperature integral (Senum-Yang{c('senumyang')} "
                  "approximation), not taken from the table of the standard.")
        t += (" The Vyazovkin method is implemented in its basic form (temperature integral from 0 to $T_\\alpha$ for linear heating). "
              "Confidence intervals: 95~\\%, Student $t$ with $n-2$ degrees of freedom ($n$ = number of heating rates).")
        if s.get("friedman"):
            t += f" For $\\alpha$~=~0.1--0.9 the mean Friedman E$_a$ is {num(s['friedman']['mean'], 1, lang)}~kJ/mol."
        for w in res["iso"]["warnings"]:
            t += " " + warn_tex(w)
        if lt and lt.get("method") == "toop":
            t += (f" The lifetime to {num(100 * lt['alpha_f'], 0, lang)}~\\% conversion was calculated without a reaction model from the "
                  f"Toop relation{c('toop')}, on which ASTM~E1877{c('e1877')} is based: "
                  "$t_f = (E_a/(R\\beta))\\,p(E_a/(RT_c))\\,\\exp(E_a/(RT))$, with $T_c$ the temperature at this conversion in the "
                  f"dynamic run and E$_a$~=~{num(lt['E'], 1, lang)}~kJ/mol (OFW at this conversion, iterated). The implementation was "
                  "not checked against the text of the standard. It is an extrapolation far below the measured temperatures and "
                  "only an indication.")
        elif lt:
            t += (f" The lifetime to {num(100 * lt['alpha_f'], 0, lang)}~\\% conversion was calculated by Arrhenius extrapolation with "
                  f"model {tx(lt.get('model') or '')} and $A$ from the Friedman intercepts (following ASTM~E1877{c('e1877')}, not "
                  "checked against the text of the standard). It is an extrapolation far below the measured temperatures and only "
                  "an indication.")
    return t + kin_unc + "\n"


def build(items, request: dict, lang: str = "de", include: dict | None = None, title: str | None = None) -> dict:
    """items: [(rohdaten, dateiname, mapping, state)]."""
    inc = {k: True for k in ("figures", "tables", "values", "data", "citations", "text")}
    inc.update(include or {})
    L = T[lang]
    analyses = []
    for raw, fname, mapping, state in items:
        r = load_bytes(raw, fname, mapping or None)[int(state.get("_idx") or 0)]    # Lauf idx einer Datei mit mehreren Läufen
        if state.get("_label"):
            r.name = str(state["_label"])
        analyses.append((run(r, state, lang), fname, len(raw)))
    if not analyses:
        raise ValueError("Kein Lauf gewählt.")
    title = title or (L["title1"].format(n=analyses[0][0].name) if len(analyses) == 1 else L["titleN"])
    b = Bundle(module="tga", module_name=L["module"], title=title, lang=lang, slug=request.get("slug"))
    b.use_device(request.get("device"), cite=inc.get("citations", True))
    meth, res = [], []
    if len(analyses) == 1:
        a, fname, rl = analyses[0]
        cites, hits, mix, eq = _single(b, a, fname, rl, lang, inc)
        meth.append(_methods(a, cites, hits, mix, eq, lang))
        res.append(_results(a, hits, mix, lang, b.slug, ""))
        b.summary = f"{a.name}: {len(a.steps)} " + ("Stufen" if lang == "de" else "steps")
    else:
        if inc.get("figures", True):
            series = []
            for a, _, _ in analyses:
                d = a.st.get("dtg") or {}
                series.append({"name": a.name, "x": a.run.T, "m": a.run.pct(), "dtg": -d["dT"] if d.get("dT") is not None else np.zeros(len(a.run.m)),
                               "t": a.run.time(), "dtg_t": -d["dt"] if d.get("dt") is not None else None,
                               "t5": (a.st.get("loss_T") or {}).get("5"), "res": (a.st.get("residue") or {}).get("end"),
                               "peaks": [s["t_peak"] for s in a.steps]})
            for i, se in enumerate(series, 1):
                se["part"] = f"lauf{i}"
            de = lang == "de"
            gl, gm = "Läufe" if de else "Runs", "Marken je Lauf" if de else "Marks per run"
            head = "Markiert:" if de else "Marked:"
            vparts = [{"id": f"lauf{i}", "label": a.name, "caption": tx(a.name), "group": gl} for i, (a, _, _) in enumerate(analyses, 1)]
            if any((se["t5"] or {}).get("t") is not None for se in series):
                vparts += [dict(_opt_part("t5", "T₅ (5 % Massenverlust)" if de else "T₅ (5 % mass loss)", gm, steps=["dtg", "stufen"]),
                                note=r"$T_{5\%}$", list=head),
                           _opt_part("t5.wert", "Wert" if de else "Value", gm, parent="t5")]
            if any(se["peaks"] for se in series):
                vparts += [dict(_opt_part("spitzen", "DTG-Spitzen" if de else "DTG peaks", gm, steps=["dtg", "stufen"]),
                                note="DTG-Spitzen" if de else "DTG peaks", list=head),
                           _opt_part("spitzen.wert", "Werte" if de else "Values", gm, parent="spitzen")]
            if any(se["res"] is not None for se in series):
                vparts += [dict(_opt_part("rueckstand", "Rückstand" if de else "Residue", gm, steps=["dtg", "stufen"]),
                                note="Rückstand" if de else "residue", list=head),
                           _opt_part("rueckstand.wert", "Wert" if de else "Value", gm, parent="rueckstand")]
            vopt = _x_options(analyses[0][0], lang) if all(a.run.has_T and se["dtg_t"] is not None
                                                           for (a, _, _), se in zip(analyses, series)) else []
            b.add_figure(lambda show=None, options=None: C.fig_overlay(series, lang, show=show, options=options), "vergleich",
                         L["fig_cmp"].format(n="").replace(": .", "{parts}."),
                         width="0.9", dpi=150, steps=[], parts_lead=":", parts=vparts, options=vopt, spread=True,
                         name="Vergleich" if de else "Comparison")
            if inc.get("data", True):
                _overlay_data(b, series, lang)
        rows, raw_vals = [], []
        differing = 0
        VC.name_runs([a for a, _, _ in analyses])
        for i, (a, fname, rl) in enumerate(analyses, 1):
            cites, hits, mix, eq = _single(b, a, fname, rl, lang, inc, prefix=f"p{i}")
            t5 = (a.st.get("loss_T") or {}).get("5") or {}
            s1 = a.steps[0] if a.steps else {}
            vals_i = [t5.get("T"), s1.get("loss"), s1.get("T_peak"), (a.st.get("residue") or {}).get("end")]
            raw_vals.append(vals_i)                       # volle Genauigkeit für Mittelwert und s
            rows.append([tx(a.name)] + [_n(v, nd, lang) for v, nd in zip(vals_i, (1, 2, 1, 2))])
            if i == 1:
                meth.append(_methods(a, cites, hits, mix, eq, lang))
            else:                                         # weitere Läufe: was sich von Lauf 1 unterscheidet
                ex = _differs(analyses[0][0], a, lang)
                if ex:
                    meth.append(ex + "\n")
                    differing += 1
                if _ds_sentence(a, lang):                  # DP-13: Herkunft weiterer Läufe aus Datensätzen
                    meth.append(_ds_sentence(a, lang, named=True) + "\n")
            res.append(_results(a, hits, mix, lang, b.slug, f"p{i}"))
        if not differing:
            n1 = tx(analyses[0][0].name)
            meth.append((f"Die übrigen Läufe wurden mit denselben Messbedingungen (soweit der Datei zu entnehmen), derselben Bearbeitung und "
                         f"denselben Einstellungen der Stufenerkennung ausgewertet wie {n1}.\n") if lang == "de" else
                        (f"The other runs were evaluated with the same measurement conditions (as far as the files state them), the same "
                         f"processing and the same step detection settings as {n1}.\n"))
        if inc.get("tables", True):
            def ms(col):
                v = [float(r[col]) for r in raw_vals if r[col] is not None and np.isfinite(r[col])]
                return f"{num(np.mean(v), 2, lang)} ± {num(np.std(v, ddof=1), 2, lang)}" if len(v) > 1 else "--"
            # Mittelwert ± s nur für Wiederholungen derselben Probe (Anwender markiert sie); sonst mischt die Zeile Materialien
            repl = bool(request.get("unc_replicates"))
            if repl:
                rows.append([L["mean"]] + [ms(j) for j in range(4)])
            b.add_table("vergleich", booktabs(L["h_cmp"], rows, align="lrrrr", small=True, escape_header=False),
                        L["tab_cmp"] + ((f" Mittelwert ± s aus n = {len(analyses)} Wiederholungen." if lang == "de" else
                                         f" Mean ± s of n = {len(analyses)} replicates.") if repl else ""),
                        steps=["dtg", "stufen"])
        if inc.get("values", True) and request.get("unc_replicates"):
            VC.add_replicates(b, raw_vals, lang)
        if request.get("unc_replicates"):              # Wiederholungen derselben Probe: Mittelwert ± U (Typ A + B)
            st0 = (items[0][3] if items else {}) or {}
            rep = UC.replicates([a for a, _, _ in analyses], st0, lang)
            at = b.added_mark()
            uo = UC.report(b, None, lang, extra=rep["results"], table="unsicherheit-wiederholungen") if rep["results"] else None
            b.needs_since(at, ["unsicherheit"])
            if uo:
                meth.append(step_tag("unsicherheit") + UC.methods_text({"method": rep["method"], "keys": sorted(UC.specs(st0))}, uo,
                                                                       lambda ks: cite(ks) if ks else "", lang, rep=len(analyses)) + "\n")
        b.summary = ", ".join(a.name for a, _, _ in analyses)
    kin = request.get("kinetics")
    if kin and len(analyses) >= 3:
        try:
            kt = _kinetics(b, analyses, kin, lang, inc)
        except K.KinError as e:                      # z. B. weniger als drei verschiedene Heizraten: der Bericht entsteht trotzdem
            kt = ((f"Die Kinetik wurde nicht berechnet: {tx(e)}" if lang == "de" else f"The kinetics were not calculated: {tx(e)}") + "\n")
            kin = None
        if kt:
            meth.append(step_tag("kinetik") + kt)
    if inc.get("text", True):
        b.add_methods(meth, L["methods"], sep="\n", brief=b.brief_from(meth[0], evaluated=True) if meth else "")
        r = "\n".join(x for x in res if x)
        if r:
            b.add_text("ergebnisse", r, L["results"], steps=_RESULT_STEPS + (["kinetik"] if kin else []))
    VC.describe_rest(b, lang)
    files = {fname: raw for (raw, fname, _, _) in items}
    b.set_source(request, files)
    return b.to_dict()
