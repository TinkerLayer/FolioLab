"""Report bundle of a dataset (DP-10): data CSV (pgfplots), preview figure, column and data tables, flags table,
values, methods text with the reading recipe, cleaning steps, exclusions and file hashes, and the sources of the
statistical methods used."""
from __future__ import annotations

import math

import numpy as np

import labcite
import labdataset as DS
import labstyle
from labbundle import Bundle, booktabs, num, step_tag, tx
from labcalc import units as U

from . import __version__
from . import clean as C
from . import uncert as UC
from .export import FLAG_NAMES, FLAG_NAMES_EN as FLAG_EN

MAX_EMBED = 4 * 1024 * 1024                  # dataset JSON kept in the bundle source for Refresh up to this size
MAX_EMBED_ROWS = 5000                        # more rows: the report keeps a thinned copy unless the user asks for all
MAX_PLOT_POINTS = 2000                       # points drawn in the figure (min/max per section)
MAX_LIST_STEPS = 30


def thin_index(y, keep=(), cap: int = MAX_PLOT_POINTS):
    """Row indices for a plot or a report table of a long series: the first and last row, the minimum and the maximum
    of `y` in each of cap/4 sections (so peaks survive), and every row in `keep` (flagged rows). None when the series
    is short enough to be used as it is. Sorted ascending."""
    y = np.asarray(y, float)
    n = y.size
    if n <= cap:
        return None
    edges = np.linspace(0, n, max(cap // 4, 1) + 1).astype(int)
    idx = {0, n - 1, *(int(k) for k in keep if 0 <= int(k) < n)}
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        w = y[a:b]
        idx.update((a, b - 1))
        if np.isfinite(w).any():
            idx.add(a + int(np.nanargmin(w)))
            idx.add(a + int(np.nanargmax(w)))
    return np.array(sorted(idx), dtype=int)


def _thin_note(shown: int, total: int, de: bool) -> str:
    return (f"Für den Bericht ausgedünnt: {shown} von {total} Zeilen (erste, letzte sowie Minimum und Maximum je Abschnitt; "
            "markierte Zeilen bleiben erhalten); die vollständige Tabelle steht im Export zur Verfügung." if de else
            f"Thinned for the report: {shown} of {total} rows (first, last, and minimum and maximum of each section; "
            "flagged rows are kept); the complete table is available in the export.")


def step_text(s: dict, lang: str) -> str:
    """Text of a stored cleaning step in the report language: the English twin written with the step (`text_en`), else
    the German text run through the phrase table of `clean.en_text` (steps stored by older versions)."""
    de = s.get("text") or s.get("op") or ""
    if lang != "en":
        return de
    return s.get("text_en") or C.en_text(de)


def _chain(prov: dict) -> list[dict]:
    out, p = [], prov
    while isinstance(p, dict) and p:
        out.append(p)
        p = p.get("parent_provenance")
    return out


def _fmt(v, lang) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "--"
    a = abs(float(v))
    nd = 0 if a >= 1000 else 1 if a >= 100 else 2 if a >= 10 else 3 if a >= 1 else 4
    if 0 < a < 1e-3 or a >= 1e7:
        m, e = f"{float(v):.3e}".split("e")
        return (m.replace(".", ",") if lang == "de" else m).replace("-", r"$-$") + rf"$\cdot10^{{{int(e)}}}$"
    return num(v, nd, lang)


def _col_fmt(vals, lang):
    """One number of decimals per table column (4 significant digits on the largest value; integers without
    decimals); falls back to _fmt per value when the column spans too many orders of magnitude."""
    x = [abs(float(v)) for v in vals if v is not None and math.isfinite(float(v))]
    if not x:
        return lambda v: _fmt(v, lang)
    m, small = max(x), min((a for a in x if a > 0), default=0.0)
    if all(float(a).is_integer() for a in x) and m < 1e7:
        nd = 0
    elif m < 1e-3 or m >= 1e7:
        return lambda v: _fmt(v, lang)
    else:
        nd = min(6, max(0, 3 - math.floor(math.log10(m))))
        if small and small < 10 ** -nd:
            return lambda v: _fmt(v, lang)
    return lambda v: "--" if v is None or not math.isfinite(float(v)) else num(float(v), nd, lang)


_part = labstyle.mark          # what the report can switch off with its caption and sources


def _axis(c) -> str:
    return c["name"] + (f" [{c['unit']}]" if c.get("unit") else "")


def figure(ds: DS.Dataset, lang: str = "de"):
    """x against up to four y columns; outlier flags as red rings, excluded rows as grey crosses. A series of more
    than MAX_PLOT_POINTS rows is drawn thinned (min/max per section)."""
    labstyle.use_agg()
    import matplotlib.pyplot as plt
    nums = [c for c in ds.columns if c["dtype"] == "number"]
    if not nums:
        return None
    xc = next((c for c in nums if c.get("role") == "x"), nums[0])
    ys = [c for c in nums if c is not xc and c.get("role") == "y"] or \
         [c for c in nums if c is not xc and c.get("role") in ("", "condition")][:1]
    if not ys:
        return None
    ys = [c for c in ys if (c.get("unit") or "") == (ys[0].get("unit") or "")][:4]     # one y axis, one unit
    x = ds.data[xc["key"]]
    used = ds.used_mask()
    fig, ax = plt.subplots(figsize=(6.0, 3.6))
    pos = np.nonzero(used)[0]
    for i, yc in enumerate(ys):
        y = ds.data[yc["key"]]
        u = UC.std_u(ds.columns, ds.data, yc["key"])[0] if yc.get("u") else None
        if u is None and yc.get("u"):                       # type not stated: the numbers as given
            u = ds.data[yc["u"]]
        lab = _axis(yc)
        keep = thin_index(y[pos], cap=MAX_PLOT_POINTS)
        sel = pos if keep is None else pos[keep]            # a long series is drawn thinned (see thin_index)
        if u is not None:
            eb = ax.errorbar(x[sel], y[sel], yerr=u[sel], fmt="o", ms=3.5, capsize=2, lw=0.8, label=lab, color=f"C{i}")
            _part(list(eb[1]) + list(eb[2]), "fehlerbalken")
        else:
            ax.plot(x[sel], y[sel], "o-" if ds.rows <= 60 else "-", ms=3.5, lw=1.0, label=lab, color=f"C{i}")
        out = [f["row"] for f in ds.header.get("flags") or [] if f["code"] == "outlier" and f.get("col") == yc["key"]
               and not f.get("excluded")]
        if out:
            _part(ax.plot(x[out], y[out], "o", ms=8, mfc="none", mec="#c0392b", mew=1.2), "ausreisser")
        if (~used).any():
            _part(ax.plot(x[~used], y[~used], "x", ms=6, color="0.55"), "ausgeschlossen")
    ax.set_xlabel(_axis(xc))
    ax.set_ylabel(_axis(ys[0]) if len(ys) == 1 else "")
    if len(ys) > 1:
        ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.25, lw=0.5)
    labstyle.comma_ticks(ax, lang)
    fig.tight_layout()
    return fig, xc, ys


def u_texts(ds: DS.Dataset, lang: str) -> list[str]:
    """"name: type" for every column with an uncertainty, e.g. "Masse: erweiterte Unsicherheit U (k = 2)", followed by
    the conversion into a standard uncertainty where one is needed ("→ u = U/k mit k = 2 (JCGM 100:2008, 4.3.3)")."""
    out = []
    by_key = {c["key"]: c for c in ds.columns}
    for c in ds.columns:
        if c.get("u") and c["u"] in by_key:
            u = by_key[c["u"]]
            src = u if u.get("u_type") or not c.get("u_type") else c
            f, how = UC.factor(src, lang)
            out.append(f"{c['name']}: " + DS.u_type_text(src, lang)
                       + (f" → {how}" if f is not None and src.get("u_type") not in ("u",) else ""))
    return out


def u_rows(ds: DS.Dataset, lang: str) -> list[dict]:
    """Value columns with a usable standard uncertainty: column, u column, how, median u and median relative u."""
    used = ds.used_mask()
    out = []
    for c in ds.columns:
        if c["dtype"] != "number" or not c.get("u"):
            continue
        u, how = UC.std_u(ds.columns, ds.data, c["key"], lang)
        uc = next((x for x in ds.columns if x["key"] == c["u"]), None)
        rec = {"col": c, "ucol": uc, "how": how, "n": 0, "med": None, "rel": None}
        if u is not None:
            ok = used & np.isfinite(u)
            rec["n"] = int(ok.sum())
            if ok.any():
                rec["med"] = float(np.median(u[ok]))
                x = np.abs(ds.data[c["key"]][ok])
                rr = u[ok][x > 0] / x[x > 0]
                rec["rel"] = float(np.median(rr)) * 100 if rr.size else None
        out.append(rec)
    return out


def methods(ds: DS.Dataset, meta: dict, lang: str, describe, cites: list[str], note: str = "",
            u_cite: list[str] | None = None, thin: tuple | None = None) -> str:
    h = ds.header
    chain = _chain(h.get("provenance") or {})
    files = next((p.get("files") for p in chain if p.get("files")), []) or []
    recipe = next((p.get("recipe") for p in chain if p.get("recipe")), []) or []
    mv = next((p.get("module_version") for p in chain if p.get("module_version")), "")
    steps = [s for p in reversed(chain) for s in (p.get("steps") or [])]
    used = ds.used_mask()
    de = lang == "de"
    parts = []
    if files:
        fl = "; ".join(f"{f.get('name', '')}" + (f", Blatt {f['sheet']}" if de and f.get("sheet") else f", sheet {f['sheet']}" if f.get("sheet") else "")
                       + f" (SHA-256 {str(f.get('sha256', ''))[:16]}...)" for f in files[:6])
        parts.append(tx(("Die Daten stammen aus " if de else "The data come from ") + fl + "."))
    if recipe and describe:
        more = (f"; … und {len(recipe) - MAX_LIST_STEPS} weitere Schritte" if de else
                f"; … and {len(recipe) - MAX_LIST_STEPS} more steps") if len(recipe) > MAX_LIST_STEPS else ""
        parts.append(tx(("Gelesen mit der Datenaufbereitung" if de else "They were read with the data preparation module")
                        + (f" {mv}" if mv else "") + ": " + "; ".join(describe(s, lang) for s in recipe[:MAX_LIST_STEPS])
                        + more + "."))
    if steps:
        more = (f"; … und {len(steps) - MAX_LIST_STEPS} weitere Schritte" if de else
                f"; … and {len(steps) - MAX_LIST_STEPS} more steps") if len(steps) > MAX_LIST_STEPS else ""
        parts.append(tx(("Bereinigung und Umrechnung: " if de else "Cleaning and conversion: ")
                        + "; ".join(f"{step_text(s, lang)} ({s.get('rows_before')} → {s.get('rows_after')} "
                                    + ("Zeilen)" if de else "rows)") for s in steps[:MAX_LIST_STEPS]) + more)
                     + (r"~\cite{" + ",".join(cites) + "}" if cites else "") + ".")
    if any(o.get("op") == "outliers" and o.get("method") == "dixon" for p in chain for o in (p.get("ops") or [])):
        parts.append(tx("Die tabellierten kritischen Werte des Dixon-Q-Tests sind nicht gegen die Veröffentlichung geprüft "
                        "(Angaben nicht verifiziert)." if de else
                        "The tabulated critical values of the Dixon Q test are not checked against the publication "
                        "(not verified)."))
    fl = h.get("flags") or []
    counts = {}
    for f in fl:
        counts[f["code"]] = counts.get(f["code"], 0) + 1
    if counts:
        names = FLAG_NAMES if de else FLAG_EN
        parts.append(step_tag("markierungen") + tx(("Markierungen (keine Zeile wurde dadurch entfernt): " if de else "Flags (no row was removed by a flag): ")
                        + ", ".join(f"{n} {names.get(k, k)}" for k, n in counts.items()) + "."))
    excl = [f for f in fl if f.get("excluded")]
    if excl:
        reasons = sorted({str(f.get("reason") or "").split("; ")[-1] for f in excl if f.get("reason")})
        rows = sorted({f["row"] + 1 for f in excl})
        parts.append(tx((f"Ausgeschlossen wurden {len(rows)} Zeile(n) (" if de else f"{len(rows)} row(s) were excluded (")
                        + ", ".join(str(r) for r in rows[:30]) + (" ..." if len(rows) > 30 else "") + ")"
                        + ((": " + "; ".join(reasons[:6])) if reasons else "") + "."))
    ut = u_texts(ds, lang)
    if ut:
        parts.append(step_tag("unsicherheit") + tx(("Art der angegebenen Unsicherheit: " if de else "Type of the stated uncertainty: ")
                        + "; ".join(ut[:8]) + "."))
    if u_cite is not None:                               # the dataset has standard uncertainties (list: their cites)
        ops = [o.get("op") for p in chain for o in (p.get("ops") or [])]
        s = ("Unsicherheiten sind als Standardunsicherheiten u angegeben (Angaben U, s oder Vertrauensbereich wie oben "
             "umgerechnet); Fehlerbalken der Abbildung zeigen ±u" if de else
             "Uncertainties are given as standard uncertainties u (stated U, s or confidence intervals converted as "
             "above); error bars in the figure show ±u")
        if "formula" in ops:
            s += ("; Formelspalten erhalten u zeilenweise nach dem linearen Fortpflanzungsgesetz des GUM für "
                  "unabhängige Eingangsgrössen" if de else
                  "; formula columns get u row by row from the linear GUM law of propagation for independent inputs")
        if "unc" in ops:
            s += ("; Typ-B-Spalten u_B stammen aus Messmittelangaben (Grenzen ±a, Rechteckverteilung u = a/√3, sofern "
                  "nicht anders angegeben)" if de else
                  "; type-B columns u_B come from instrument specifications (limits ±a, rectangular distribution "
                  "u = a/√3 unless stated otherwise)")
        parts.append(step_tag("unsicherheit") + tx(s) + (r"~\cite{" + ",".join(u_cite) + "}" if u_cite else "") + ".")
    cut = [t for p in chain for t in (p.get("truncations") or [])]
    if cut:
        parts.append(tx(("GEKÜRZT: " if de else "TRUNCATED: ") + "; ".join(
            f"{t.get('what', '')} ({t.get('kept')} " + ("von " if de else "of ") + f"{t.get('total')})" for t in cut[:6]) + "."))
    warn = [w for p in chain for w in (p.get("warnings") or [])]
    if warn:
        parts.append(tx(("Hinweise beim Lesen: " if de else "Notes from reading: ") + "; ".join(str(w) for w in warn[:6])
                        + ("" if str(warn[min(5, len(warn) - 1)]).endswith(".") else ".")))
    if note:
        parts.append(tx(note + ("" if note.endswith(".") else ".")))
    if thin:
        parts.append(tx(_thin_note(thin[0], thin[1], de)))
    sid, ver = meta.get("share") or "", meta.get("version")
    parts.append(tx((f"Der Datensatz „{h['title']}“" if de else f"The dataset “{h['title']}”")
                    + (f" (Version {ver}, Kennung {sid}" if de else f" (version {ver}, ID {sid}") + f", SHA-256 {h['data_hash'][:16]}...)"
                    + (f" umfasst {ds.rows} Zeilen und {len(ds.columns)} Spalten, davon {int(used.sum())} Zeilen verwendet."
                       if de else f" has {ds.rows} rows and {len(ds.columns)} columns; {int(used.sum())} rows are used.")))
    # a paragraph without a step of its own belongs to no step (the mark would otherwise run on)
    return "\n\n".join(p if p.startswith(step_tag("")[:1]) else step_tag("") + p for p in parts) + "\n"


def build(ds: DS.Dataset, meta: dict, request: dict, describe=None, note: str = "") -> dict:
    """`request["mode"]`: "pin" (Refresh keeps this version) or "live" (Refresh moves to the newest version);
    `note`: what Refresh changed (version moved, newest version unreadable), shown in the summary and methods."""
    lang = request.get("lang") or "de"
    de = lang == "de"
    inc = {k: True for k in ("figures", "tables", "values", "data", "citations", "text")}
    inc.update(request.get("include") or {})
    h = ds.header
    title = request.get("title") or h["title"]
    live = request.get("mode") == "live"
    b = Bundle("datenaufbereitung", "Datenaufbereitung" if de else "Data preparation", title, lang=lang,
               slug=request.get("slug") or None,
               summary=(f"{ds.rows} Zeilen × {len(ds.columns)} Spalten, v{meta.get('version')}"
                        + (" (folgt der neuesten Version)" if live else " (feste Version)") if de
                        else f"{ds.rows} rows × {len(ds.columns)} columns, v{meta.get('version')}"
                        + (" (follows the newest version)" if live else " (fixed version)"))
               + (f"; {note}" if note else ""))
    b.use_device(request.get("device"), cite=inc["citations"])     # the measuring device chosen in the header (shared device button)
    nums = [c for c in ds.columns if c["dtype"] == "number"]
    used = ds.used_mask()
    # sources of the methods in the recipe
    ops = [o for p in _chain(h.get("provenance") or {}) for o in (p.get("ops") or [])]
    srcs = []
    for o in ops:
        m = o.get("method") if o.get("op") == "outliers" else "smooth" if o.get("op") == "smooth" else None
        for k in C.METHOD_SOURCES.get(m, []) if m else []:
            if k not in srcs:
                srcs.append(k)
    cites = [C.SOURCES[k]["key"] for k in srcs] if inc["citations"] else []
    if inc["citations"]:
        for k in srcs:
            rec = {kk: vv for kk, vv in C.SOURCES[k].items() if kk != "key"}
            if k in C.UNVERIFIED:                            # the numbers taken from this source are not checked
                rec["note"] = C.UNVERIFIED[k][0 if de else 1]
            labcite.to_bib(b, C.SOURCES[k]["key"], rec)
    urows = [r for r in u_rows(ds, lang) if r["med"] is not None]
    u_cite = []
    if urows and inc["citations"]:
        from labcalc.sources import REFS
        u_cite.append(labcite.to_bib(b, UC.CITE, REFS[UC.REF]))
        for k, rec in UC.op_sources(ops):
            u_cite.append(labcite.to_bib(b, k, rec))
        u_cite = list(dict.fromkeys(u_cite))
    thin = None                                        # (rows kept, rows in the dataset) when the embedded table is thinned
    if inc["data"] and nums:
        texts = [c for c in ds.columns if c["dtype"] == "text"][:3]
        header = [c["key"] for c in nums] + ["used"] + [c["key"] for c in texts]
        xc = next((c for c in nums if c.get("role") == "x"), nums[0])
        yc = next((c for c in nums if c is not xc and c.get("role") == "y"), next((c for c in nums if c is not xc), xc))
        sel = None
        if ds.rows > MAX_EMBED_ROWS and inc.get("data_thin", True) is not False:       # all rows only when the user asks
            flagged = {f["row"] for f in h.get("flags") or []}
            sel = thin_index(ds.data[yc["key"]], keep=sorted(flagged)[:500], cap=MAX_PLOT_POINTS)
            if sel is not None:
                thin = (int(sel.size), ds.rows)
        order = range(ds.rows) if sel is None else sel.tolist()
        arrs = [ds.data[c["key"]] for c in nums]
        tarr = [ds.data[c["key"]] for c in texts]
        rows = [[None if not math.isfinite(float(a[r])) else float(a[r]) for a in arrs] + [1 if used[r] else 0]
                + [str(a[r]).replace(",", ";")[:60] for a in tarr] for r in order]
        b.add_data_csv("daten", header, rows,
                       description=tx(h["title"]) + (" (" + _thin_note(thin[0], thin[1], de) + ")" if thin else ""), nd=12,
                       labels={c["key"]: tx(_axis(c)) for c in nums},
                       plot={"x": xc["key"], "y": yc["key"], **({"style": "marks"} if ds.rows <= 200 else {})})
    if inc["figures"]:
        fr = figure(ds, lang)
        if fr:
            fig, xc, ys = fr
            cap = f"{h['title']}: " + ", ".join(c["name"] for c in ys) + (f" über {xc['name']}" if de else f" against {xc['name']}")
            shown = {c["key"] for c in ys}
            fc = [C.SOURCES[k]["key"] for k in srcs if inc["citations"] and k == "savgol"
                  and any("Savitzky" in (c.get("note") or "") for c in ys)]
            oc = [C.SOURCES[k]["key"] for k in srcs if inc["citations"] and k != "savgol"
                  and any(f["code"] == "outlier" and f.get("col") in shown for f in h.get("flags") or [])]
            fparts = []                                   # what can be switched off, with its sentence and sources
            if any(f["code"] == "outlier" and f.get("col") in shown and not f.get("excluded") for f in h.get("flags") or []):
                fparts.append({"id": "ausreisser", "label": "Ausreisser" if de else "Outliers", "cites": oc, "steps": ["markierungen"],
                               "note": "Rote Ringe: Ausreisser-Markierungen." if de else "Red rings: outlier flags."})
            if (~used).any():
                fparts.append({"id": "ausgeschlossen", "label": "Ausgeschlossene Zeilen" if de else "Excluded rows",
                               "note": "Graue Kreuze: ausgeschlossene Zeilen." if de else "Grey crosses: excluded rows."})
            if any(c.get("u") for c in ys):
                fparts.append({"id": "fehlerbalken", "label": "Fehlerbalken" if de else "Error bars", "steps": ["unsicherheit"]})
            b.add_figure(fig, "vorschau", tx(cap + "."), cites=fc, steps=[], parts=fparts)
    if inc["tables"]:
        rows = []
        for c in ds.columns:
            if c["dtype"] == "number":
                v = ds.data[c["key"]][used]
                v = v[np.isfinite(v)]
                kd = U.KINDS.get(c.get("kind") or "")
                kname = (kd.de if de else kd.en) if kd and not str(c.get("kind")).startswith("dim:") else ""
                rows.append([tx(c["name"]), tx(c.get("unit") or "--"), tx(kname), str(v.size),
                             _fmt(float(v.min()) if v.size else None, lang), _fmt(float(v.max()) if v.size else None, lang),
                             _fmt(float(v.mean()) if v.size else None, lang)])
            else:
                rows.append([tx(c["name"]), "--", "Text" if de else "text", str(int((ds.data[c["key"]][used] != "").sum())),
                             "", "", ""])
        hdr = ["Spalte", "Einheit", "Grösse", "n", "Min", "Max", "Mittelwert"] if de else \
              ["Column", "Unit", "Quantity", "n", "Min", "Max", "Mean"]
        b.add_table("spalten", booktabs(hdr, rows, align="lllrrrr"),
                    tx(f"Spalten des Datensatzes {h['title']} (verwendete Zeilen)." if de
                       else f"Columns of the dataset {h['title']} (rows used)."), steps=[])
        show = ds.columns[:6]
        drows, n15 = [], min(15, ds.rows)
        fmts = {c["key"]: _col_fmt(ds.data[c["key"]][:n15], lang) for c in show if c["dtype"] == "number"}
        for r in range(n15):
            drows.append([str(r + 1)] + [(fmts[c["key"]](float(ds.data[c["key"]][r])) if c["dtype"] == "number"
                                          else tx(str(ds.data[c["key"]][r])[:24])) for c in show])
        b.add_table("daten", booktabs(["#"] + [_axis(c) for c in show], [[x for x in row] for row in drows],
                                      align="r" + "".join("r" if c["dtype"] == "number" else "l" for c in show)),
                    tx((f"Erste {len(drows)} von {ds.rows} Zeilen." if de else f"First {len(drows)} of {ds.rows} rows.")), steps=[])
        if urows:                                         # uncertainty columns: what they hold and how they became u
            pct = lambda v: "--" if v is None else _fmt(v, lang) + r"\,\%"  # noqa: E731
            ur = [[tx(r["col"]["name"]), tx(r["ucol"]["name"] if r["ucol"] else "--"),
                   "{\\raggedright " + tx(r["how"]) + "\\par}", str(r["n"]),
                   _fmt(r["med"], lang) + (" " + tx(r["col"].get("unit")) if r["col"].get("unit") else ""), pct(r["rel"])]
                  for r in urows[:30]]
            b.add_table("unsicherheiten", booktabs(
                ["Spalte", "Unsicherheitsspalte", "Umrechnung in u", "n", "Median u", "Median u/|x|"] if de else
                ["Column", "Uncertainty column", "Conversion to u", "n", "Median u", "Median u/|x|"], ur,
                align="llp{5cm}rrr"),
                tx("Standardunsicherheiten u der Spalten (verwendete Zeilen)." if de
                   else "Standard uncertainties u of the columns (rows used)."), cites=u_cite, steps=["unsicherheit"])
        fl = h.get("flags") or []
        if fl:
            names = {c["key"]: c["name"] for c in ds.columns}
            fn = FLAG_NAMES if de else FLAG_EN
            def why(f):                                   # flag reason plus exclusion reason, left-aligned in the p column
                s = " ".join(str(f.get("reason") or f.get("raw") or "").split())
                if not de and f.get("reason"):
                    s = C.en_text(s)
                cut = s if len(s) <= 160 else s[:157].rsplit(" ", 1)[0]
                return "{\\raggedright " + tx(cut) + (" \\dots{}" if cut != s else "") + "\\par}" if s else ""
            frows = [[str(f["row"] + 1), tx(names.get(f.get("col"), "--")), tx(fn.get(f["code"], f["code"])),
                      ("ja" if de else "yes") if f.get("excluded") else "", why(f)]
                     for f in fl[:40]]
            b.add_table("markierungen", booktabs(["Zeile", "Spalte", "Markierung", "ausgeschlossen", "Grund"] if de else
                                                 ["Row", "Column", "Flag", "excluded", "Reason"], frows, align="rlllp{5cm}"),
                        tx((f"Markierungen ({len(fl)}" + (", erste 40)" if len(fl) > 40 else ")") + "; Markierungen entfernen keine Zeilen.")
                           if de else (f"Flags ({len(fl)}" + (", first 40)" if len(fl) > 40 else ")") + "; flags remove no rows.")),
                        cites=cites, steps=["markierungen"])
    if inc["values"]:
        b.add_values([("zeilen", "Zeilen" if de else "Rows", str(ds.rows), str(ds.rows)),
                      ("verwendet", "Verwendete Zeilen" if de else "Rows used", str(int(used.sum())), str(int(used.sum()))),
                      ("ausgeschlossen", "Ausgeschlossene Zeilen" if de else "Rows excluded", str(int((~used).sum())),
                       str(int((~used).sum()))),
                      ("version", "Version", str(meta.get("version") or ""), str(meta.get("version") or ""))])
    if inc["text"]:
        mt = methods(ds, meta, lang, describe, cites, note, u_cite if urows else None, thin)
        b.add_methods([mt], "Methodik" if de else "Methods", brief=b.brief_from(mt.strip().split("\n\n")[-1]))
    raw = None
    try:
        from .export import to_json
        raw = to_json(ds)
    except (TypeError, ValueError):
        raw = None
    files = {"datensatz.json": raw} if raw is not None and len(raw) <= MAX_EMBED else {}
    b.set_source({**{k: v for k, v in request.items() if k != "source"}, "share": meta.get("share"),
                  "version": meta.get("version"), "mode": "live" if live else "pin", "embedded": bool(files)}, files)
    d = b.to_dict()
    d["module_version"] = __version__        # the version of this running process (the hub records it as is)
    d["source"]["kind"] = "dataset"          # source files are the dataset version (datensatz.json), not raw files
    if note:
        d["refresh_note"] = note
    return d


def rebuild_dataset(source: dict) -> DS.Dataset | None:
    """The dataset kept in the bundle source (exact version used), or None."""
    import base64
    from .export import from_json
    raw = (source.get("files") or {}).get("datensatz.json")
    if not raw:
        return None
    return from_json(base64.b64decode(raw))
