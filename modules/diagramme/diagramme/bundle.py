"""The report bundle of a plot document.

- the figure as a function, one part per layer, fit and annotation, so the report's Customise window can switch them;
- one table per fit, every fit result as a value (group, symbol, equation);
- the drawn data as CSV;
- `source.request` holds the document, `source.files` a snapshot of dataset tables and, with a script, the last drawn figure.

Refresh never runs a script that is not approved: the report keeps the stored figure and gets a warning.
"""
from __future__ import annotations

import base64
import json
import math
import re

import numpy as np
from labbundle import Bundle, booktabs, tx

from . import __version__
from . import datasets as DT
from . import doc as D
from . import figure as F
from . import fits as FT
from . import script as SC
from . import tables as T
from .messages import DiagError, Notes, ScriptError

MAX_CSV_ROWS = 5000
MAX_CSV_TABLES = 12
MAX_CORR = 8                # correlations are values for the first free parameters of a fit (28 pairs at most)
FIG_ID = "plot"
STORED_PDF, STORED_PNG, STORED_VALUES = "script_figure.pdf", "script_figure.png", "script_values.json"


def _w(lang: str, de: str, en: str) -> str:
    return en if lang == "en" else de


def _slug_key(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9-]+", "-", str(s)).strip("-") or "x"


def _layer_name(doc: dict, tabs: dict, lr: dict, lang: str) -> str:
    if lr["label"]:
        return lr["label"]
    tab = tabs.get(lr["table"])
    c = tab.col(lr["y"] or lr["x"]) if tab and (lr["y"] or lr["x"]) else None
    name = (c or {}).get("name") or (lr["formula"] if lr["type"] == "function" else "")
    return f"{lr['type']}: {name}" if name else lr["type"]


def parts_of(doc: dict, tabs: dict, lang: str) -> list:
    out = []
    for p in doc["panels"]:
        for lr in p["layers"]:
            out.append({"id": f"layer:{lr['id']}", "label": _layer_name(doc, tabs, lr, lang)[:80], "group": _w(lang, "Ebenen", "Layers"),
                        "off": bool(lr["hidden"])})
        for ft in p["fits"]:
            out.append({"id": f"fit:{ft['id']}", "label": (ft["label"] or f"Fit {ft['model']}")[:80], "group": "Fits", "off": bool(ft["hidden"]),
                        "caption": _w(lang, "Anpassung", "fit") + f" ({ft['model']})"})
        for n in p["notes"]:
            out.append({"id": f"note:{n['id']}", "label": (n["text"] or n["kind"])[:80], "group": _w(lang, "Anmerkungen", "Annotations"),
                        "off": bool(n["hidden"])})
    return out


def _source_text(doc: dict, tabs: dict, lang: str) -> list:
    out = []
    for t in doc["tables"]:
        tab = tabs.get(t["id"])
        if tab is None:
            continue
        src = t["source"]
        name = tab.name or t["id"]
        if src["type"] == "dataset":
            ver = tab.info.get("version") or src.get("version")
            out.append(_w(lang, f"Tabelle {tx(name)}: Datensatz {tx(src.get('dataset'))}, Version {ver}, {tab.n} Zeilen",
                          f"Table {tx(name)}: dataset {tx(src.get('dataset'))}, version {ver}, {tab.n} rows"))
        elif src["type"] == "module":
            out.append(_w(lang, f"Tabelle {tx(name)}: aus Modul {tx(src.get('module'))}, {tab.n} Zeilen",
                          f"Table {tx(name)}: from module {tx(src.get('module'))}, {tab.n} rows"))
        else:
            out.append(_w(lang, f"Tabelle {tx(name)}: {tab.n} Zeilen", f"Table {tx(name)}: {tab.n} rows"))
    return out


def _nd(v, u) -> int:
    if u is not None and u > 0 and math.isfinite(u):
        return max(0, min(10, 1 - int(math.floor(math.log10(u)))))
    if v:
        return max(0, min(10, 3 - int(math.floor(math.log10(abs(v))))))
    return 3


def _pm_tex(v, u, lang: str) -> str:
    s = FT.fmt_pm(v, u, lang)
    return tx(s.replace("±", "+-")).replace("+-", r"$\pm$").replace("−", "$-$")


def _stat_eq(key: str, st: dict) -> str:
    """The equation of a fit statistic, as `fits._statistics` calculates it (with weights where the fit has them)."""
    w = r"w_i\," if st.get("weighted") else ""
    bar = r"\bar{y}_w" if st.get("weighted") else r"\bar{y}"
    sse = r"\sum_i (y_i - \hat{y}_i)^2"
    if key == "aic":
        if st.get("chi2") is not None and st.get("aic") == st["chi2"] + 2 * st["k"]:
            return r"\mathrm{AIC} = \chi^2 + 2k"
        return r"\mathrm{AIC} = n \ln\frac{\mathrm{SSE}}{n} + 2(k + 1)"
    return {
        "r2": rf"R^2 = 1 - \frac{{\sum_i {w}(y_i - \hat{{y}}_i)^2}}{{\sum_i {w}(y_i - {bar})^2}}",
        "r2_adj": r"R^2_{\mathrm{adj}} = 1 - (1 - R^2)\,\frac{n - 1}{n - k}",
        "rmse": rf"\mathrm{{RMSE}} = \sqrt{{\frac{{1}}{{n}}{sse}}}",
        "chi2_red": r"\chi^2_\nu = \frac{\chi^2}{n - k}",
        "sse": rf"\mathrm{{SSE}} = {sse}",
        "s": rf"s = \sqrt{{\frac{{1}}{{n - k}}{sse}}}",
        "chi2": r"\chi^2 = \sum_i w_i\,(y_i - \hat{y}_i)^2",
    }[key]


def _tn(v, lang: str) -> str:
    """A number for an equation with the numbers put in: five significant digits, the report's decimal sign."""
    s = f"{float(v):.5g}"
    if "e" in s:
        m, e = s.split("e")
        s = m + r"\cdot 10^{" + str(int(e)) + "}"
    return s.replace(".", "{,}") if lang == "de" else s


def _tp(v, lang: str) -> str:
    """The same, in brackets when negative, for a number that follows an operator."""
    return f"({_tn(v, lang)})" if float(v) < 0 else _tn(v, lang)


def _stat_eqn(key: str, st: dict, lang: str) -> str:
    """`_stat_eq` with the numbers `fits._statistics` used."""
    if st.get(key) is None:
        return ""
    t = lambda k: _tn(st[k], lang)
    n, k, dof = st["n"], st["k"], st["dof"]
    if key == "aic":
        if st.get("chi2") is not None and st.get("aic") == st["chi2"] + 2 * k:
            return r"\mathrm{AIC} = " + t("chi2") + r" + 2 \cdot " + str(k) + " = " + t("aic")
        return r"\mathrm{AIC} = " + str(n) + r" \ln\frac{" + t("sse") + "}{" + str(n) + "} + 2(" + str(k) + " + 1) = " + t("aic")
    if key == "r2":
        return "R^2 = 1 - " + r"\frac{" + t("_ss") + "}{" + t("_tot") + "} = " + t("r2")
    if key == "r2_adj":
        return r"R^2_{\mathrm{adj}} = 1 - (1 - " + _tp(st["r2"], lang) + r")\,\frac{" + str(n - 1) + "}{" + str(dof) + "} = " + t("r2_adj")
    if key == "rmse":
        return r"\mathrm{RMSE} = \sqrt{\frac{" + t("sse") + "}{" + str(n) + "}} = " + t("rmse")
    if key == "chi2_red":
        return r"\chi^2_\nu = \frac{" + t("chi2") + "}{" + str(dof) + "} = " + t("chi2_red")
    if key == "sse":
        return r"\mathrm{SSE} = \sum_{i=1}^{" + str(n) + r"} (y_i - \hat{y}_i)^2 = " + t("sse")
    if key == "s":
        return r"s = \sqrt{\frac{" + t("sse") + "}{" + str(dof) + "}} = " + t("s")
    return r"\chi^2 = \sum_{i=1}^{" + str(n) + r"} w_i\,(y_i - \hat{y}_i)^2 = " + t("chi2")


def _param_eqn(res, name: str, v: float, sym: str, lang: str) -> str:
    """The model with what the fit used and what it gave: a fit has no closed formula with its points put in."""
    tex, st = res.model.tex, res.stats
    if tex.count("{") != tex.count("}") or re.search(r"[%$\r\n]", tex):
        return ""                                   # the equation itself cannot stand in a value line
    if name in (res.spec.get("fixed") or {}):
        return tex + r",\; " + sym + " = " + _tn(v, lang) + r"\;\text{(" + _w(lang, "fest", "fixed") + ")}"
    what = r"\chi^2 = " + _tn(st["chi2"], lang) if st.get("chi2") is not None else r"\mathrm{SSE} = " + _tn(st["sse"], lang)
    return tex + r",\; n = " + str(st["n"]) + r",\; " + what + r"\;\Rightarrow\; " + sym + " = " + _tn(v, lang)


def _u_eq(res, sym: str) -> str:
    """The standard uncertainty of a parameter, from the covariance as `fits.fit_arrays` scales it."""
    if res.sigma is None:
        c = r"s^2\,(J^{\mathrm{T}} J)^{-1}"
    elif res.spec.get("sigma") == "absolute":
        c = r"(J^{\mathrm{T}} W J)^{-1}"
    else:
        c = r"\chi^2_\nu\,(J^{\mathrm{T}} W J)^{-1}"
    return "u(" + sym + r") = \sqrt{C_{jj}},\quad C = " + c


def _u_eqn(res, name: str, sym: str, u: float, lang: str) -> str:
    hit = np.nonzero(res.free == res.model.params.index(name))[0]
    return "u(" + sym + r") = \sqrt{" + _tn(float(res.cov[hit[0], hit[0]]), lang) + "} = " + _tn(u, lang)


def _add_fit(b: Bundle, res, doc: dict, lang: str, table: bool = True) -> None:
    spec = res.spec
    fid = spec["id"]
    group = _w(lang, f"Fit {spec['label'] or fid}", f"Fit {spec['label'] or fid}")
    rows, tag = [], _slug_key(fid)
    for name in res.model.params:
        v, u = res.value(name), res.u(name)
        sym = res.model.symbols.get(name, name)
        rows.append([f"${sym}$", _pm_tex(v, u, lang)])
        key = f"fit-{tag}-{_slug_key(name)}"
        b.add_value(key, f"{spec['label'] or fid}: {name}", v, _nd(v, u), group=group, sym=sym, eq=res.model.tex,
                    eqn=_param_eqn(res, name, v, sym, lang))
        if u is not None:
            b.add_value(key + "-u", f"{spec['label'] or fid}: u({name})", u, _nd(u, u), group=group, sym=f"u({sym})",
                        eq=_u_eq(res, sym), eqn=_u_eqn(res, name, sym, u, lang))
    st = res.stats
    for k, label, sym in (("r2", "R²", "R^2"), ("r2_adj", _w(lang, "korr. R²", "adj. R²"), r"R^2_{\mathrm{adj}}"), ("rmse", "RMSE", r"\mathrm{RMSE}"),
                          ("chi2_red", _w(lang, "red. χ²", "reduced χ²"), r"\chi^2_\nu"), ("aic", "AIC", r"\mathrm{AIC}")):
        v = st.get(k)
        if v is None:
            continue
        nd = 4 if k in ("r2", "r2_adj") else _nd(v, None)
        b.add_value(f"fit-{tag}-{_slug_key(k)}", f"{spec['label'] or fid}: {label}", v, nd, group=group, sym=sym, eq=_stat_eq(k, st),
                    eqn=_stat_eqn(k, st, lang))
        text = f"{v:.{nd}f}"
        rows.append([f"${sym}$", tx(text.replace(".", ",") if lang == "de" else text)])
    rows.append(["$n$", str(st["n"])])
    rows.append([tx(_w(lang, "Freiheitsgrade", "Degrees of freedom")), str(st["dof"])])
    _add_fit_extras(b, res, tag, group, lang)
    if not table:
        return
    cap = _w(lang, f"Parameter der Anpassung {tx(spec['label'] or fid)} ({tx(spec['model'])}) mit Standardunsicherheit.",
             f"Parameters of fit {tx(spec['label'] or fid)} ({tx(spec['model'])}) with standard uncertainty.")
    b.add_table(f"fit-{tag}", booktabs([_w(lang, "Grösse", "Quantity"), _w(lang, "Wert", "Value")], rows, "lr"), cap)


def _add_fit_extras(b: Bundle, res, tag: str, group: str, lang: str) -> None:
    """The rest of what a fit calculates, so that every number the page shows is a value. The keys carry `stat-` or `corr-`
    so a parameter of an own model (called `s`, say) can never collide with them."""
    spec, st = res.spec, res.stats
    name = spec["label"] or spec["id"]
    for k, label, sym in (("sse", _w(lang, "Summe der Fehlerquadrate", "Sum of squared errors"), r"\mathrm{SSE}"),
                          ("s", _w(lang, "Reststandardabweichung", "Residual standard deviation"), "s"),
                          ("chi2", "χ²", r"\chi^2")):
        v = st.get(k)
        if v is not None:
            b.add_value(f"fit-{tag}-stat-{k}", f"{name}: {label}", v, _nd(v, None), group=group, sym=sym, eq=_stat_eq(k, st),
                        eqn=_stat_eqn(k, st, lang))
    for k, label, sym in (("n", _w(lang, "Punkte im Fit", "Points in the fit"), "n"),
                          ("k", _w(lang, "Freie Parameter", "Free parameters"), "k"),
                          ("dof", _w(lang, "Freiheitsgrade", "Degrees of freedom"), r"\nu")):
        if st.get(k) is not None:
            how = {"eq": r"\nu = n - k", "eqn": rf"\nu = {st['n']} - {st['k']} = {st['dof']}"} if k == "dof" else {"kind": "count"}
            b.add_value(f"fit-{tag}-stat-{k}", f"{name}: {label}", st[k], 0, group=group, sym=sym, **how)
    if res.cov is None or not np.isfinite(res.cov).all():
        return
    names = [res.model.params[i] for i in res.free]
    for i, a in enumerate(names[:MAX_CORR]):
        for j, c in enumerate(names[:MAX_CORR]):
            if j <= i:
                continue
            d = res.cov[i, i] * res.cov[j, j]
            if d > 0:
                b.add_value(f"fit-{tag}-corr-{_slug_key(a)}-{_slug_key(c)}", f"{name}: {_w(lang, 'Korrelation', 'correlation')} {a}, {c}",
                            float(res.cov[i, j] / math.sqrt(d)), 4, group=group, sym=rf"r_{{{a},{c}}}",
                            eq=rf"r_{{{a},{c}}} = " + r"\frac{C_{" + f"{a},{c}" + r"}}{\sqrt{C_{" + f"{a},{a}" + r"}\,C_{" + f"{c},{c}" + "}}}",
                            eqn=rf"r_{{{a},{c}}} = " + r"\frac{" + _tn(res.cov[i, j], lang) + r"}{\sqrt{" + _tp(res.cov[i, i], lang) + r" \cdot "
                            + _tp(res.cov[j, j], lang) + "}} = " + _tn(float(res.cov[i, j] / math.sqrt(d)), lang))


def _fits_only(doc: dict, tabs: dict, notes: Notes) -> dict:
    """The fit results without building a figure: what the Values window needs."""
    layers = {lr["id"]: lr for p in doc["panels"] for lr in p["layers"]}
    out = {}
    for p in doc["panels"]:
        for spec in p["fits"]:
            lr = layers.get(spec["layer"])
            tab = tabs.get(lr["table"]) if lr else None
            if tab is None:
                notes.add(f"Fit {spec['id']}: Ebene oder Tabelle fehlt.", f"Fit {spec['id']}: layer or table is missing.", spec["id"])
                continue
            try:
                out[spec["id"]] = FT.fit(spec, T.frame(tab, lr, notes), notes)
            except DiagError as e:
                notes.add(e.de, e.en, spec["id"])
            except F._SAFE as e:
                notes.add(f"Fit {spec['id']} fehlgeschlagen: {e}", f"Fit {spec['id']} failed: {e}", spec["id"])
    return out


def _add_data(b: Bundle, doc: dict, tabs: dict, lang: str) -> None:
    used = {lr["table"] for p in doc["panels"] for lr in p["layers"] if lr["table"]}
    for t in [x for x in doc["tables"] if x["id"] in used][:MAX_CSV_TABLES]:
        tab = tabs.get(t["id"])
        if tab is None or not tab.n:
            continue
        cols = [c for c in tab.cols if c["key"] in tab.data]
        cols = [c for c in cols if c.get("dtype") != "text"] + [c for c in cols if c.get("dtype") == "text"]
        if not cols:
            continue
        idx = np.nonzero(tab.used)[0]
        if idx.size > MAX_CSV_ROWS:
            idx = idx[np.linspace(0, idx.size - 1, MAX_CSV_ROWS).round().astype(int)]
            b.warn(_w(lang, f"Daten von {tab.name}: auf {MAX_CSV_ROWS} Zeilen ausgedünnt.", f"Data of {tab.name}: thinned to {MAX_CSV_ROWS} rows."),
                   where=t["id"])
        vals = [tab.data[c["key"]][idx].tolist() for c in cols]
        rows = [[(None if isinstance(v, float) and v != v else v) for v in row] for row in zip(*vals)]
        labels = {c["key"]: tx(c["name"] + (f" [{c['unit']}]" if c.get("unit") else "")) for c in cols if c.get("dtype") != "text"}
        nums = [c["key"] for c in cols if c.get("dtype") != "text"]
        plot = {"x": nums[0], "y": nums[1]} if len(nums) >= 2 else None
        desc = _w(lang, f"Daten der Tabelle {tab.name}", f"Data of table {tab.name}")
        kw = {"plot": plot} if plot else {}
        b.add_data_csv(f"data-{_slug_key(t['id'])}", [c["key"] for c in cols], rows, desc, nd=8, labels=labels, **kw)


def _methods(b: Bundle, doc: dict, tabs: dict, fits: dict, lang: str, script_state: str) -> None:
    paras = []
    src = _source_text(doc, tabs, lang)
    if src:
        paras.append(_w(lang, "Datengrundlage: ", "Data: ") + "; ".join(src) + ".")
    has_ops = sorted({o["op"] for p in doc["panels"] for lr in p["layers"] for o in lr["ops"]})
    if has_ops:
        paras.append(_w(lang, f"Vor dem Zeichnen angewandte Schritte: {', '.join(has_ops)}. Die Quelldaten blieben unverändert.",
                        f"Steps applied before drawing: {', '.join(has_ops)}. The source data stayed unchanged."))
    for res in fits.values():
        spec = res.spec
        how = _w(lang, "exakte gewichtete Kleinste-Quadrate-Lösung", "exact weighted least squares") if res.model.degree is not None and res.iterations == 1 \
            else _w(lang, "Levenberg-Marquardt-Verfahren", "Levenberg-Marquardt method")
        wt = _w(lang, "gewichtet mit den Unsicherheiten der Messwerte", "weighted by the uncertainties of the data") if res.sigma is not None \
            else _w(lang, "ungewichtet", "unweighted")
        level = spec["band"]["level"] * 100
        # C-9: the points the fit used (x range, rows left out)
        lo, hi = (spec.get("range") or [None, None])[:2]
        dec = (lambda v: f"{v:g}".replace(".", "{,}")) if lang != "en" else (lambda v: f"{v:g}")
        rng = ""
        if lo is not None or hi is not None:
            rng = _w(lang, f", nur $x$ von {dec(lo) if lo is not None else '--'} bis {dec(hi) if hi is not None else '--'}",
                     f", only $x$ from {dec(lo) if lo is not None else '--'} to {dec(hi) if hi is not None else '--'}")
        om = len(spec.get("omit") or [])
        if om:
            rng += _w(lang, f", {om} Zeile{'n' if om > 1 else ''} ausgelassen", f", {om} row{'s' if om > 1 else ''} left out")
        paras.append(_w(lang, f"Anpassung {tx(spec['label'] or spec['id'])}: ${res.model.tex}$, {how}, {wt}, n = {res.stats['n']}{rng}. "
                              f"Unsicherheiten sind Standardunsicherheiten aus der Kovarianzmatrix; Bänder mit {level:g}\\,\\% und dem t-Quantil.",
                        f"Fit {tx(spec['label'] or spec['id'])}: ${res.model.tex}$, {how}, {wt}, n = {res.stats['n']}{rng}. "
                        f"Uncertainties are standard uncertainties from the covariance matrix; bands at {level:g}\\,\\% with the t quantile."))
    if script_state == "run":
        paras.append(_w(lang, "Die Abbildung wurde zusätzlich mit einem vom Benutzer freigegebenen Python-Skript bearbeitet.",
                        "The figure was additionally processed by a Python script approved by the user."))
    elif script_state == "stored":
        paras.append(_w(lang, "Die Abbildung stammt aus dem letzten freigegebenen Lauf eines Python-Skripts.",
                        "The figure comes from the last approved run of a Python script."))
    if not paras:
        paras = [_w(lang, "Die Abbildung wurde aus den genannten Daten gezeichnet.", "The figure was drawn from the data named.")]
    text = "\n\n".join(paras)
    b.add_methods(paras, _w(lang, "Methodik der Abbildung", "Methods of the figure"), id="methodik", brief=b.brief_from(text))


def _stored_figure(b: Bundle, pdf: bytes, png: bytes, caption: str) -> None:
    """A figure kept from an earlier run (a script): files only, no redraw."""
    b.files[f"fig/{FIG_ID}.pdf"] = pdf
    b.files[f"fig/{FIG_ID}.png"] = png
    b.items.append({"kind": "figure", "id": FIG_ID, "file": f"fig/{FIG_ID}.pdf", "preview": f"fig/{FIG_ID}.png", "caption": caption,
                    "label": f"fig:{b.slug}-{FIG_ID}", "width": "0.9", "cites": []})


def build(doc: dict, tabs: dict, request: dict, notes: Notes, store, stored: dict | None = None) -> dict:
    """A bundle dict. `stored` = the files of the earlier bundle's source (name -> bytes) on a rebuild."""
    stored = stored or {}
    lang = "en" if request.get("lang") == "en" else "de"
    title = str(request.get("title") or doc.get("title") or _w(lang, "Diagramm", "Graph"))[:160]
    b = Bundle("diagramme", _w(lang, "Diagramme", "Graphs"), title, lang, slug=request.get("slug") or None,
               summary=_w(lang, f"{len(doc['panels'])} Panel(s), {sum(len(p['layers']) for p in doc['panels'])} Ebene(n)",
                          f"{len(doc['panels'])} panel(s), {sum(len(p['layers']) for p in doc['panels'])} layer(s)"))
    caption = str(request.get("caption") or doc.get("title") or _w(lang, "Diagramm", "Graph"))
    if not caption.endswith("."):
        caption += "."
    caption = tx(caption)
    sc = doc["script"]
    active = sc["mode"] != "off" and bool(sc["code"].strip())
    approved = active and store is not None and store.approved(sc["code"])
    files: dict = {}
    script_state = "none"
    script_values: dict = {}
    drawn_by_script = False
    pv = request.get("preview") if isinstance(request.get("preview"), dict) else {}
    only_values = pv.get("item") == "@values"       # the Values window: every value, nothing drawn
    if approved and only_values:
        res = SC.run(store, doc, tabs, lang, 72, ())
        if res["ok"]:
            script_state, script_values = "run", res["values"]
        else:
            msg = res["error"] or "error"
            b.warn(_w(lang, f"Skript fehlgeschlagen ({msg}).", f"Script failed ({msg})."), where="script")
    elif approved:
        res = SC.run(store, doc, tabs, lang, F.checked_dpi(doc, 200, notes), ("pdf", "png"))
        if res["ok"] and "pdf" in res["files"] and "png" in res["files"]:
            drawn_by_script, script_state, script_values = True, "run", res["values"]
            _stored_figure(b, res["files"]["pdf"], res["files"]["png"], caption)
            files[STORED_PDF], files[STORED_PNG] = res["files"]["pdf"], res["files"]["png"]
            files[STORED_VALUES] = json.dumps(script_values, ensure_ascii=False).encode("utf-8")
        else:
            msg = res["error"] or "error"
            b.warn(_w(lang, f"Skript fehlgeschlagen ({msg}).", f"Script failed ({msg})."), where="script")
    elif active:
        de, en = "Skript nicht freigegeben: es wurde nicht ausgeführt.", "Script not approved: it was not run."
        if stored.get(STORED_PDF) and stored.get(STORED_PNG):
            de += " Die Abbildung ist die zuletzt gezeichnete."
            en += " The figure is the one drawn last."
            drawn_by_script, script_state = True, "stored"
            _stored_figure(b, stored[STORED_PDF], stored[STORED_PNG], caption)
            files[STORED_PDF], files[STORED_PNG] = stored[STORED_PDF], stored[STORED_PNG]
            if stored.get(STORED_VALUES):
                files[STORED_VALUES] = stored[STORED_VALUES]
                try:
                    script_values = json.loads(stored[STORED_VALUES].decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    script_values = {}
        else:
            de += " Die Abbildung zeigt das Dokument ohne Skript."
            en += " The figure shows the document without the script."
        b.warn(_w(lang, de, en), where="script")
        notes.add(de, en, "script")
    # fits are always calculated from the document, also when a script drew the figure
    if only_values:
        fits = _fits_only(doc, tabs, notes)
    else:
        with F.style_context(doc, notes):
            scene = F.build(doc, tabs, lang, notes, dpi=100)
            fits = scene.fits
            F.plt.close(scene.fig)
    inc = request.get("include") if isinstance(request.get("include"), dict) else {}
    want = lambda key: inc.get(key, True) is not False          # the switches of the send dialog; a missing one counts as on
    if drawn_by_script and not want("figures"):
        b.items = [i for i in b.items if i.get("kind") != "figure"]
        b.files.pop(f"fig/{FIG_ID}.pdf", None)
        b.files.pop(f"fig/{FIG_ID}.png", None)
    if not drawn_by_script and want("figures"):
        parts = parts_of(doc, tabs, lang)

        def draw(show=None, options=None):
            quiet = Notes()
            with F.style_context(doc, quiet):
                s = F.build(doc, tabs, lang, quiet, show=show, dpi=max(100, min(doc["figure"]["dpi"], 300)))
            return s.fig
        b.add_figure(draw, FIG_ID, caption + "{parts}", parts=parts, name=title[:60])
    for res in fits.values():
        _add_fit(b, res, doc, lang, table=want("tables"))
    for k, v in (script_values or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            key = f"script-{_slug_key(k)}"[:60]
            b.add_value(key, f"{_w(lang, 'Skript', 'Script')}: {k}", v, _nd(v, None), group=_w(lang, "Skript", "Script"))
            b.describe_values({key: {"kind": "script"}})         # the calculation is the user's code, not a formula
    if not want("values"):
        b.values.clear()
    if not only_values:
        if want("data"):
            _add_data(b, doc, tabs, lang)
        if want("text"):
            _methods(b, doc, tabs, fits, lang, script_state)
    for r in notes.items:
        b.warn(r["en" if lang == "en" else "de"], where=r.get("where", ""))
    snap = DT.snapshot_bytes(doc, tabs) if not only_values else None
    if snap:
        files[DT.SNAPSHOT] = snap
    elif stored.get(DT.SNAPSHOT):
        files[DT.SNAPSHOT] = stored[DT.SNAPSHOT]
    req = {k: v for k, v in request.items() if k not in ("doc", "source")}
    req["doc"] = doc
    req["module_version"] = __version__
    b.set_source(req, files)
    with F.LOCK:
        return b.to_dict()


def decode_files(source: dict) -> dict:
    out = {}
    for k, v in ((source or {}).get("files") or {}).items():
        try:
            out[str(k)] = base64.b64decode(v)
        except (ValueError, TypeError):
            continue
    return out


def make(envs, store, req: dict) -> dict:
    """`/api/bundle`: a bundle from a document in the request."""
    notes = Notes()
    doc = D.normalise(req.get("doc"), notes)
    tabs = T.resolve(doc, DT.loader(envs, None, notes), notes)
    return build(doc, tabs, req, notes, store)


def rebuild(envs, store, req: dict) -> dict:
    """`/api/bundle/rebuild`: Refresh from `source`. Datasets follow their binding; what cannot be read comes from the snapshot."""
    source = req.get("source") if isinstance(req.get("source"), dict) else {}
    old = source.get("request") if isinstance(source.get("request"), dict) else {}
    request = {**old, **{k: v for k, v in req.items() if k != "source"}}
    stored = decode_files(source)
    notes = Notes()
    doc = D.normalise(request.get("doc"), notes)
    snaps = DT.read_snapshots(stored.get(DT.SNAPSHOT))
    tabs = T.resolve(doc, DT.loader(envs, snaps, notes), notes)
    return build(doc, tabs, request, notes, store, stored)
