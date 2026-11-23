"""Report values of the calculator beyond the table of quantities: calculation lines, fits, points of a figure, series,
matrices and uncertainty budgets, each with its group and, where it is calculated, the equation.

Every number comes from the result objects the page and the figures use; nothing is computed a second way except the
plain statistics of a series (mean, change, percent change), whose equations are given with the value.
"""
from __future__ import annotations

import math
import re

import numpy as np
from labbundle import tex_escape

from . import console as CON
from . import expr as E
from . import graph as G
from . import plots as P
from . import render as R

MAX_ITEMS = 30          # individual items (rows, cells, solutions, points) per list
DIGITS = 6
_PARSE_ERR = (E.CalcError, ValueError, TypeError, KeyError, SyntaxError, AttributeError, IndexError)

_TRANS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def one_line(s) -> str:
    """The equation when it can stand in a \\labset line, otherwise '' (so the bundle records no warning)."""
    s = str(s or "").strip()
    depth, i = 0, 0
    while i < len(s) and depth >= 0:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c in "%$\r\n":
            depth = -1
        i += 1
    return s if s and depth == 0 else ""


def number(v):
    """A finite real number or None."""
    if v is None or isinstance(v, (bool, str, complex)) or np.iscomplexobj(v):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _unit_parts(unit) -> tuple:
    u = str(unit or "")
    if not u or u == "?" or u == "1":
        return "", ""
    if u == "%":
        return r"\%", "%"
    if u.startswith("Δ"):
        plain = CON.unit_plain(u[1:])
        return r"\Delta " + R.unit_tex(plain), "Δ" + plain
    plain = CON.unit_plain(u)
    return R.unit_tex(plain), plain


def slug(s, limit=24) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", str(s).translate(_TRANS)).strip("-")[:limit].strip("-") or "z"


class Cat:
    """Adds values with unique keys and their description."""

    def __init__(self, b, lang):
        self.b, self.lang, self.de = b, lang, lang != "en"
        self.taken = {v["key"] for v in b.values}

    def tr(self, de, en):
        return de if self.de else en

    def key(self, base) -> str:
        k = re.sub(r"[^A-Za-z0-9-]+", "-", str(base).translate(_TRANS))
        k = re.sub(r"-+", "-", k).strip("-") or "wert"
        if k.lower().endswith(("-eq", "-eqn")):
            k += "-v"
        out, i = k, 2
        while out in self.taken:
            out, i = f"{k}-{i}", i + 1
        self.taken.add(out)
        return out

    def num(self, v, digits=DIGITS) -> str:
        return R.num_tex(v, self.lang, digits)

    def add(self, base, label, v, unit="", group="", sym="", eq="", eqn="", digits=DIGITS, needs=None, tex=None) -> str:
        n = number(v)
        if n is None:
            return ""
        k = self.key(base)
        ut, plain = _unit_parts(unit)
        body = tex or (R.num_tex(n, self.lang, digits) + (r"\," + ut if ut else ""))
        text = P.num_text(n, self.lang, digits) + (f" {plain}" if plain else "")
        self.b.add_values([(k, tex_escape(str(label)), f"${body}$", text)], needs={k: list(needs)} if needs else None)
        self.b.describe_values({k: {"group": group, "sym": sym, "eq": one_line(eq), "eqn": one_line(eqn), "num": n,
                                    "unit": plain}})
        return k


# ----------------------------------------------------------------------------- series
def _paren(cat, v) -> str:
    t = cat.num(v)
    return r"\left(" + t + r"\right)" if v < 0 else t


def add_series(cat, base, head, group, x, y, xs="x", ys="y", xu="", yu="", needs=None):
    """Statistics of a list of values (first, last, mean, change, percent change) and its first rows."""
    pts = [(number(a), number(b)) for a, b in zip(x or [], y or [])]
    pts = [p for p in pts if p[0] is not None and p[1] is not None]
    n = len(pts)
    if n < 2:
        return
    X, Y = [p[0] for p in pts], [p[1] for p in pts]
    yt, xt = R.sym_tex(ys or "y"), R.sym_tex(xs or "x")
    first, last, lo, hi = Y[0], Y[-1], min(Y), max(Y)
    mean = sum(Y) / n
    delta = last - first

    def add(suffix, de, en, v, unit=yu, sym="", eq="", eqn="", digits=DIGITS):
        cat.add(f"{base}-{suffix}", f"{head}: {cat.tr(de, en)}", v, unit, group, sym.replace("@", yt).replace("#", xt),
                eq.replace("@", yt).replace("#", xt), eqn, digits, needs)

    add("n", "Anzahl Werte", "Number of values", n, "", "n", digits=12)
    add("erster", "erster Wert", "first value", first, sym="{@}_{1}")
    add("letzter", "letzter Wert", "last value", last, sym="{@}_{n}")
    add("min", "Minimum", "minimum", lo, sym=r"{@}_{\min}", eq=r"{@}_{\min} = \min_i {@}_{i}")
    add("max", "Maximum", "maximum", hi, sym=r"{@}_{\max}", eq=r"{@}_{\max} = \max_i {@}_{i}")
    add("mittel", "Mittelwert", "mean", mean, sym=r"\bar{@}", eq=r"\bar{@} = \frac{1}{n}\sum_{i=1}^{n} {@}_{i}",
        eqn=r"\bar{%s} = \frac{%s}{%d} = %s" % (yt, cat.num(sum(Y)), n, cat.num(mean)))
    add("delta", "Änderung erster bis letzter Wert", "change first to last value", delta, sym=r"\Delta @",
        eq=r"\Delta @ = {@}_{n} - {@}_{1}",
        eqn=r"\Delta %s = %s - %s = %s" % (yt, cat.num(last), _paren(cat, first), cat.num(delta)))
    if first != 0:
        pct = 100 * delta / first
        add("prozent", "prozentuale Änderung erster bis letzter Wert (negativ: Abnahme)",
            "percent change first to last value (negative: decline)", pct, "%", r"\Delta {@}_{\%}",
            r"\Delta {@}_{\%} = \frac{{@}_{n} - {@}_{1}}{{@}_{1}} \cdot 100\,\%",
            r"\Delta {%s}_{\%%} = \frac{%s - %s}{%s} \cdot 100\,\%% = %s\,\%%" % (
                yt, cat.num(last), _paren(cat, first), cat.num(first), cat.num(pct)))
    step = delta / (n - 1)
    add("schritt", "mittlere Änderung je Schritt", "mean change per step", step, sym=r"\overline{\Delta @}",
        eq=r"\overline{\Delta @} = \frac{1}{n-1}\sum_{i=1}^{n-1}\left({@}_{i+1} - {@}_{i}\right) = \frac{{@}_{n} - {@}_{1}}{n-1}",
        eqn=r"\overline{\Delta %s} = \frac{%s}{%d} = %s" % (yt, cat.num(delta), n - 1, cat.num(step)))
    steps_pct = None
    if all(v != 0 for v in Y[:-1]):
        steps_pct = [100 * (Y[i + 1] - Y[i]) / Y[i] for i in range(n - 1)]
        add("schritt-prozent", "mittlere prozentuale Änderung je Schritt (negativ: Abnahme)",
            "mean percent change per step (negative: decline)", sum(steps_pct) / (n - 1), "%",
            r"\overline{\Delta {@}_{\%}}",
            r"\overline{\Delta {@}_{\%}} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{@}_{i}} \cdot 100\,\%")
    if all(X[i + 1] != X[i] for i in range(n - 1)):
        slopes = [(Y[i + 1] - Y[i]) / (X[i + 1] - X[i]) for i in range(n - 1)]
        add("steigung", "mittlere Steigung", "mean slope", sum(slopes) / (n - 1), _slope_unit(yu, xu),
            r"\overline{\Delta @/\Delta #}",
            r"\overline{\Delta @/\Delta #} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{#}_{i+1} - {#}_{i}}")
    k_hi = Y.index(hi)
    if hi != 0 and k_hi < n - 1:
        add("abfall", "Abnahme vom Maximum bis zum letzten Wert", "decline from the maximum to the last value",
            100 * (hi - last) / hi, "%", r"D_{\%}", r"D_{\%} = \frac{{@}_{\max} - {@}_{n}}{{@}_{\max}} \cdot 100\,\%")
    rows = f"{group}: " + cat.tr("Werte", "values")
    for i in range(min(n, MAX_ITEMS)):
        at = P.num_text(X[i], cat.lang, DIGITS)
        cat.add(f"{base}-x{i + 1}", f"{head}: {cat.tr('Zeile', 'row')} {i + 1}, {E.plain_name(xs or 'x')}", X[i], xu, rows,
                "{%s}_{%d}" % (xt, i + 1), needs=needs)
        cat.add(f"{base}-y{i + 1}", f"{head}: {cat.tr('Zeile', 'row')} {i + 1} ({E.plain_name(xs or 'x')} = {at})", Y[i], yu, rows,
                "{%s}_{%d}" % (yt, i + 1), needs=needs)
    if steps_pct:
        where = f"{group}: " + cat.tr("Änderung je Schritt", "change per step")
        for i, v in enumerate(steps_pct[:MAX_ITEMS]):
            a, b = i + 1, i + 2
            cat.add(f"{base}-dp{a}", f"{head}: {cat.tr('Zeile', 'row')} {a} → {b}, {cat.tr('prozentuale Änderung', 'percent change')}",
                    v, "%", where, r"\Delta {%s}_{\%%,%d}" % (yt, a),
                    r"\Delta {%s}_{\%%,%d} = \frac{{%s}_{%d} - {%s}_{%d}}{{%s}_{%d}} \cdot 100\,\%%" % (yt, a, yt, b, yt, a, yt, a),
                    r"\frac{%s - %s}{%s} \cdot 100\,\%% = %s\,\%%" % (cat.num(Y[i + 1]), _paren(cat, Y[i]), cat.num(Y[i]), cat.num(v)),
                    needs=needs)


def _slope_unit(yu, xu) -> str:
    y, x = _unit_parts(yu)[1], _unit_parts(xu)[1]
    if y and x:
        return f"{y}/{x}" if "/" not in x and "*" not in x and "·" not in x else f"{y}/({x})"
    return y if y and not x else (f"1/{x}" if x and "/" not in x else "")


# ----------------------------------------------------------------------------- calculation lines
def _cells(val) -> list:
    try:
        a = np.asarray(val, dtype=float)
    except (TypeError, ValueError):
        return []
    if a.ndim == 1:
        return [((i + 1,), a[i]) for i in range(min(a.size, MAX_ITEMS))]
    if a.ndim == 2:
        out = [((i + 1, j + 1), a[i, j]) for i in range(a.shape[0]) for j in range(a.shape[1])]
        return out[:MAX_ITEMS]
    return []


def _one_line(cat, o, it, pre, where, group, steps, line_series):
    name = o.get("name") or ""
    plain = E.plain_name(name) if name else ""
    src = re.sub(r"\s+", " ", str(o.get("input") or it.get("src") or "")).strip()
    head = (plain or src[:48]) + (f" ({where})" if where else "")
    base = f"{pre}zeile-{slug(plain or it.get('id'))}"
    tex, rtex = o.get("tex") or "", o.get("result_tex") or ""
    res = o.get("result") or {}
    unit = o.get("unit") or ""
    sym = R.sym_tex(name) if name else ""
    rhs = src.split("=", 1)[-1].strip()
    typed = bool(re.fullmatch(r"[\[(].*[\])]", rhs)) and not re.search(r"[^\W\d]", rhs)     # a list as entered, not calculated
    calc = not (o.get("value_line") or o.get("pm") or o.get("qty") or o.get("slider") or typed)
    eq = tex if calc else ""
    kind = o.get("kind")
    word = cat.tr("Rechenzeile", "calculation line")
    if kind == "solve":
        for j, s in enumerate((o.get("solutions") or [])[:MAX_ITEMS], 1):
            nm = str(s.get("name") or name or "x")
            st = R.sym_tex(nm)
            cat.add(f"{base}-{j}", f"{E.plain_name(nm)}: {cat.tr('Lösung', 'solution')} {j} ({src[:40]})", s.get("value"),
                    s.get("unit") or unit, group, st, eq=tex, needs=steps)
        return
    if kind == "system":
        count = 0
        for sol in o.get("solutions") or []:
            for val in sol.get("vals") or []:
                count += 1
                if count > MAX_ITEMS:
                    return
                nm = str(val.get("name") or "x")
                cat.add(f"{base}-{slug(nm)}-{sol.get('k', 1)}", f"{E.plain_name(nm)}: {cat.tr('Lösung', 'solution')} {sol.get('k', 1)} ({src[:40]})",
                        val.get("value"), val.get("unit") or "", group, R.sym_tex(nm), eq=tex, needs=steps)
        return
    for p in (o.get("parts") or [])[:MAX_ITEMS]:
        pn = str(p.get("name") or "")
        cat.add(f"{base}-{slug(pn)}", f"{head}: {E.plain_name(pn)}", p.get("value"), p.get("unit") or "", group,
                R.sym_tex(pn) if pn else "", eq=tex, needs=steps)
    if o.get("parts"):
        return
    ser = line_series(o, cat.lang)
    if ser:
        add_series(cat, base, head, f"{group}: {plain or src[:24]}", ser["x"], ser["y"], ser["xs"], ser["ys"], ser["xu"],
                   ser["yu"], steps)
        return
    t = res.get("type")
    if t == "scalar":
        eqn = f"{tex} = {rtex}" if calc and tex and rtex else ""
        cat.add(base, f"{head}: {word}", res.get("value"), unit, group, sym, eq, eqn, needs=steps, tex=one_line(rtex) or None)
    elif t in ("vector", "matrix"):
        for idx, v in _cells(res.get("value")):
            at = ",".join(str(i) for i in idx)
            cat.add(f"{base}-{'-'.join(str(i) for i in idx)}", f"{head}[{at}]: {word}", v, unit, group,
                    "{%s}_{%s}" % (sym, at) if sym else "", eq, needs=steps)


def add_lines(cat, runs, multi, env_name, has_unc, line_series):
    for env, n, _sh, out, _ok in runs:
        where = env_name[str(env.get("id"))] if multi else ""
        group = cat.tr("Rechenzeilen", "Calculation lines") + (f" ({where})" if where else "")
        rank = {k: i for i, k in enumerate(out.get("order") or [])}
        items = sorted(enumerate(env.get("items") or []), key=lambda p: (rank.get(str(p[1].get("id")), len(rank)), p[0]))
        ds_names, from_ds = set(out.get("ds_used") or []), set()
        for _, it in items:
            if it.get("type") != "calc" or it.get("report") is False:
                continue
            o = (out.get("lines") or {}).get(str(it.get("id"))) or {}
            if not o or o.get("error"):
                continue
            names = set(re.findall(r"[^\W\d]\w*", str(it.get("src") or "")))
            uses_ds = bool(names & (ds_names | from_ds))
            if uses_ds and o.get("name"):
                from_ds.add(o["name"])
            steps = (["daten"] if uses_ds else []) + (["unsicherheit"] if has_unc(o.get("unc")) else [])
            _one_line(cat, o, it, f"u{n}-" if multi else "", where, group, steps, line_series)


_NUM_TEX = re.compile(r"^-?\d+(?:\{,\}|[.,])?\d*(?:\\cdot 10\^\{-?\d+\})?$")


def add_console(cat, console):
    """Side calculations stored as text: only results that are a plain number can be values."""
    group = cat.tr("Nebenrechnungen", "Side calculations")
    k = 0
    for h in console or []:
        tex, rtex = str(h.get("tex") or ""), str(h.get("result_tex") or "").strip()
        if not tex or not _NUM_TEX.match(rtex) or k >= MAX_ITEMS:
            continue
        m = re.match(r"^(-?\d+(?:\{,\}|[.,])?\d*)(?:\\cdot 10\^\{(-?\d+)\})?$", rtex)
        try:
            v = float(m.group(1).replace("{,}", ".").replace(",", ".")) * (10.0 ** int(m.group(2)) if m.group(2) else 1.0)
        except (ValueError, OverflowError):
            continue
        k += 1
        cat.add(f"konsole-{k}", f"{cat.tr('Nebenrechnung', 'Side calculation')} {k}", v, "", group, "",
                f"{tex} = {rtex}", needs=None, tex=rtex)


def add_matrices(cat, matrices):
    group = cat.tr("Matrizen", "Matrices")
    for name, m in (matrices or {}).items():
        try:
            a = np.asarray(E.from_json(m))
        except (TypeError, ValueError):
            continue
        if a.ndim == 1:
            a = a.reshape(-1, 1)
        if a.ndim != 2 or a.size == 0 or np.iscomplexobj(a):
            continue
        norm = E.norm_name(name)
        st = R.sym_tex(norm)
        count = 0
        for i in range(a.shape[0]):
            for j in range(a.shape[1]):
                if count >= MAX_ITEMS:
                    break
                count += 1
                cat.add(f"matrix-{slug(name)}-{i + 1}-{j + 1}", f"{E.plain_name(norm)}[{i + 1},{j + 1}]",
                        a[i, j], "", group, "{%s}_{%d,%d}" % (st, i + 1, j + 1))


# ----------------------------------------------------------------------------- uncertainty
_U_EQ = {"gum": r"u_{\mathrm{c}} = \sqrt{\sum_{i,j} c_i u_i\, r_{ij}\, c_j u_j}",
         "gauss": r"u_{\mathrm{c}} = \sqrt{\sum_i \left(c_i u_i\right)^2}"}


def add_uncertainty(cat, results):
    """Describe the existing ± values of the calculation lines; add the rows of their budgets."""
    group = cat.tr("Messunsicherheit", "Measurement uncertainty")
    info = {}
    for r in results or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", str(r.get("name") or "y")).strip("-") or "y"
        m, unit = r.get("method"), _unit_parts(r.get("unit"))[1]
        label = str(r.get("label") or "")
        sym = R.sym_tex(label) if re.fullmatch(r"[^\W\d]\w*", label) else ""
        info[f"{key}-pm"] = {"group": group, "sym": sym, "num": r.get("value"), "unit": unit,
                             "eq": r"Y = y \pm U" if m in _U_EQ else ""}
        kv = number(r.get("k"))
        info[f"{key}-U"] = {"group": group, "sym": "U", "num": r.get("U"), "unit": unit,
                            "eq": r"U = k\,u_{\mathrm{c}}" if m in _U_EQ else "",
                            "eqn": (r"U = %s \cdot %s = %s" % (cat.num(kv), cat.num(r["u"]), cat.num(r["U"]))
                                    if m in _U_EQ and kv is not None and number(r.get("u")) is not None
                                    and number(r.get("U")) is not None else "")}
        info[f"{key}-u"] = {"group": group, "sym": r"u_{\mathrm{c}}", "num": r.get("u"), "unit": unit,
                            "eq": _U_EQ.get(m, "")}
        if m in _U_EQ:
            _budget(cat, key, label, r, group)
    cat.b.describe_values(info)


def _budget(cat, key, label, r, group):
    where = f"{group}: {label}"
    for row in [x for x in r.get("budget") or [] if not x.get("exact")][:MAX_ITEMS]:
        nm = str(row.get("name") or "")
        st, base, head = R.sym_tex(nm), f"{key}-b-{slug(nm)}", f"{label}, {E.plain_name(nm)}"
        cat.add(f"{base}-u", f"{head}: {cat.tr('Standardunsicherheit', 'standard uncertainty')}", row.get("u"), row.get("unit") or "",
                where, r"u(%s)" % st, needs=["unsicherheit"])
        cat.add(f"{base}-c", f"{head}: {cat.tr('Sensitivität', 'sensitivity')}", row.get("c"), "", where, r"c_{%s}" % st,
                r"c_{%s} = \frac{\partial f}{\partial %s}" % (st, st), needs=["unsicherheit"])
        cat.add(f"{base}-cu", f"{head}: {cat.tr('Beitrag', 'contribution')}", row.get("cu"), r.get("unit") or "", where,
                r"\left|c_{%s}\right| u(%s)" % (st, st), needs=["unsicherheit"])
        cat.add(f"{base}-anteil", f"{head}: {cat.tr('Anteil', 'share')}", row.get("share"), "%", where, r"w_{%s}" % st,
                r"w_{%s} = \frac{\left(c_{%s} u(%s)\right)^2}{u_{\mathrm{c}}^2} \cdot 100\,\%%" % (st, st, st),
                needs=["unsicherheit"])


# ----------------------------------------------------------------------------- figures
FIT_TEX = {"lin": r"y = m\,x + b", "prop": r"y = m\,x", "poly2": r"y = a\,x^2 + b\,x + c",
           "poly3": r"y = a\,x^3 + b\,x^2 + c\,x + d", "log": r"y = a + b\ln x", "exp": r"y = a\,\mathrm{e}^{b\,x}",
           "pow": r"y = a\,x^{b}", "arrh": r"k = A\,\mathrm{e}^{-E_{\mathrm{a}}/(R\,T)}",
           "mm": r"v = \frac{V_{\max}\,S}{K_{\mathrm{m}} + S}"}
LEGACY_TEX = {"lin": r"y = k\,x + d", "prop": r"y = k\,x", "poly2": r"y = a_2 x^2 + a_1 x + a_0",
              "poly3": r"y = a_3 x^3 + a_2 x^2 + a_1 x + a_0", "log": r"y = a + b\ln x",
              "exp": r"y = a\,\mathrm{e}^{b x},\quad \ln y = \ln a + b\,x",
              "pow": r"y = a\,x^{b},\quad \ln y = \ln a + b\ln x"}
_R2 = r"R^2 = 1 - \frac{\sum_i \left(y_i - \hat{y}_i\right)^2}{\sum_i \left(y_i - \bar{y}\right)^2}"
_R2_ORIGIN = r"R^2 = 1 - \frac{\sum_i \left(y_i - \hat{y}_i\right)^2}{\sum_i y_i^2}"
_R2_LIN = r"R^2_{\mathrm{lin}} = 1 - \frac{\sum_i \left(Y_i - \hat{Y}_i\right)^2}{\sum_i \left(Y_i - \bar{Y}\right)^2}"
_S = r"s = \sqrt{\frac{\sum_i \left(y_i - \hat{y}_i\right)^2}{n - p}}"


def _norm(s) -> str:
    try:
        return E.norm_name(str(s))
    except E.CalcError:
        return ""


def _names(plot, res, pctx) -> tuple:
    """(known names, callable names) of the rows of a figure, for showing their terms as LaTeX."""
    known = set(E.BUILTINS) | set(E.SPECIAL) | {"x", "y"} | {_norm(k) for k in (pctx.get("vars") or {})}
    funcs = set()
    for r in plot.get("rows") or []:
        for c in (r.get("table") or {}).get("cols") or []:
            if c.get("name"):
                known.add(_norm(c["name"]))
        o = res.get(str(r.get("id"))) or {}
        for s in o.get("series") or []:
            for nm in (s.get("col"), s.get("name")):
                if nm:
                    known.add(_norm(nm))
        for c in o.get("columns") or []:
            if isinstance(c, str):
                known.add(_norm(c))
        known.discard("")
        if r.get("kind") in ("table", "curve", "note", "dataset", "fit"):
            continue
        try:
            st = G.classify(r.get("src", ""))
        except _PARSE_ERR:
            continue
        if st[0] == "def":
            known.add(st[1])
        elif st[0] == "func":
            funcs.add(st[1])
    return known, funcs


def _term(src, known, funcs, lang) -> str:
    """A term as LaTeX, or '' when a name in it cannot be resolved here."""
    try:
        node, free, _ = G._parse(src, frozenset(E.BUILTINS) | frozenset(E.SPECIAL) | frozenset(E.MATFUNCS) | frozenset(funcs), known)
        return "" if free else R.to_tex(node, None, lang)
    except _PARSE_ERR:
        return ""


def _t_sym(cat) -> str:
    return r"t_{%s,\nu}" % cat.num(0.975, 3)


def _regression(cat, base, group, r, o, known, funcs, needs):
    src = str(r.get("src") or "").strip()
    params = o.get("params") or {}
    eq = ""
    try:
        st = G.classify(src)
    except _PARSE_ERR:
        st = ("",)
    if st[0] == "reg":
        here = known | set(params)
        a, b = _term(st[1], here, funcs, cat.lang), _term(st[2], here, funcs, cat.lang)
        if a and b:
            under = ",".join(R.sym_tex(p) for p in params)
            eq = r"\min_{%s} \sum_i \left[%s - \left(%s\right)\right]^2" % (under, a, b)
    us, ci = o.get("u") or {}, o.get("ci") or {}
    head = f"{cat.tr('Regression', 'Regression')} {src[:48]}"
    for p, v in list(params.items())[:MAX_ITEMS]:
        st_p, pb, pn = R.sym_tex(p), f"{base}-{slug(p)}", E.plain_name(p)
        cat.add(pb, f"{pn}: {head}", v, "", group, st_p, eq, needs=needs)
        cat.add(f"{pb}-u", f"u({pn}): {head}", us.get(p), "", group, r"u(%s)" % st_p,
                r"u(%s) = \sqrt{\frac{\mathrm{SSE}}{n - p}\left[\left(J^{\mathsf{T}} J\right)^{+}\right]_{%s%s}}" % (st_p, st_p, st_p),
                needs=needs)
        cat.add(f"{pb}-ci", f"U95({pn}): {head}", ci.get(p), "", group, r"U_{95}(%s)" % st_p,
                r"U_{95}(%s) = %s\, u(%s)" % (st_p, _t_sym(cat), st_p), needs=needs)
    cat.add(f"{base}-r2", f"R²: {head}", o.get("r2"), "", group, "R^2", _R2, needs=needs)
    _fit_counts(cat, base, head, group, o, needs)


def _fit_counts(cat, base, head, group, o, needs):
    cat.add(f"{base}-n", f"n: {head}", o.get("n"), "", group, "n", digits=12, needs=needs)
    if o.get("dof") is not None and o["dof"] > 0:
        cat.add(f"{base}-dof", f"{cat.tr('Freiheitsgrade', 'Degrees of freedom')}: {head}", o["dof"], "", group, r"\nu",
                r"\nu = n - p", digits=12, needs=needs)
    cat.add(f"{base}-t", f"t: {head}", o.get("t"), "", group, _t_sym(cat), needs=needs)


def _fit_row(cat, base, group, o, needs):
    model = o.get("model")
    eq = FIT_TEX.get(model, "")
    head = f"{cat.tr('Anpassung', 'Fit')} {o.get('name') or model}"
    for p in (o.get("params") or [])[:MAX_ITEMS]:
        s, st_p = str(p.get("sym") or ""), R.sym_tex(str(p.get("sym") or ""))
        pb, unit = f"{base}-{slug(s)}", p.get("unit") or ""
        cat.add(pb, f"{E.plain_name(s)}: {head}", p.get("value"), unit, group, st_p, eq, needs=needs)
        ueq = r"u(%s) = \sqrt{s^2 \left[\left(A^{\mathsf{T}} A\right)^{-1}\right]_{%s%s}}" % (st_p, st_p, st_p) \
            if o.get("u_method") == "linear" else ""
        cat.add(f"{pb}-u", f"u({E.plain_name(s)}): {head}", p.get("u"), unit, group, r"u(%s)" % st_p, ueq, needs=needs)
        cat.add(f"{pb}-ci", f"U95({E.plain_name(s)}): {head}", p.get("ci"), unit, group, r"U_{95}(%s)" % st_p,
                r"U_{95}(%s) = %s\, u(%s)" % (st_p, _t_sym(cat), st_p), needs=needs)
    cat.add(f"{base}-r2", f"R²: {head}", o.get("r2"), "", group, "R^2",
            _R2 if o.get("r2_centred", True) else _R2_ORIGIN, needs=needs)
    cat.add(f"{base}-r2lin", f"{cat.tr('R² der Geraden', 'R² of the line')}: {head}", o.get("r2_lin"), "", group,
            r"R^2_{\mathrm{lin}}", _R2_LIN, needs=needs)
    cat.add(f"{base}-s", f"{cat.tr('Reststreuung', 'Residual standard deviation')}: {head}", o.get("s"),
            o.get("yunit") or "", group, "s", _S, needs=needs)
    _fit_counts(cat, base, head, group, o, needs)
    rng = o.get("range")
    if rng and len(rng) == 2:
        cat.add(f"{base}-von", f"{cat.tr('Bereich von', 'Range from')}: {head}", rng[0], o.get("xunit") or "", group,
                r"x_{\min}", needs=needs)
        cat.add(f"{base}-bis", f"{cat.tr('Bereich bis', 'Range to')}: {head}", rng[1], o.get("xunit") or "", group,
                r"x_{\max}", needs=needs)


def _value_row(cat, base, group, r, o, known, funcs, needs):
    src = str(r.get("src") or "").strip()
    name = o.get("name") or ""
    eq, sym = "", R.sym_tex(_norm(name)) if name and _norm(name) else ""
    if o.get("type") == "value":
        try:
            st = G.classify(src)
        except _PARSE_ERR:
            st = ("",)
        if st[0] == "def":
            t = _term(st[2], known, funcs, cat.lang)
            eq = f"{R.sym_tex(st[1])} = {t}" if t else ""
        elif st[0] == "expr":
            eq = _term(st[1], known, funcs, cat.lang)
    cat.add(base, f"{name or src[:48]}: {cat.tr('Wert im Diagramm', 'value in the plot')}", o.get("value"), "", group, sym, eq, needs=needs)


_POI = {"root": ("Nullstelle", "Root", "nullstelle"), "max": ("Hochpunkt", "Maximum", "hochpunkt"),
        "min": ("Tiefpunkt", "Minimum", "tiefpunkt"), "yint": ("y-Achsenabschnitt", "y-intercept", "yachse"),
        "int": ("Schnittpunkt", "Intersection", "schnitt")}
_POI_X = {"root": ("x_{0}", r"f(x_{0}) = 0"), "max": (r"x_{\max}", r"x_{\max} = \arg\max_x f(x)"),
          "min": (r"x_{\min}", r"x_{\min} = \arg\min_x f(x)"),
          "int": (r"x_{\mathrm{S}}", r"f(x_{\mathrm{S}}) = g(x_{\mathrm{S}})")}
_POI_Y = {"max": (r"y_{\max}", r"y_{\max} = f(x_{\max})"), "min": (r"y_{\min}", r"y_{\min} = f(x_{\min})"),
          "yint": ("y_{0}", r"y_{0} = f(0)"), "int": (r"y_{\mathrm{S}}", r"y_{\mathrm{S}} = f(x_{\mathrm{S}})")}


def add_points(cat, base, group, points, items, bounds, needs):
    names = {it.get("part"): it.get("name") for it in items}
    tx = 1e-4 * abs(bounds[1] - bounds[0]) or 1e-9
    seen, count = set(), {}
    where = f"{group}: " + cat.tr("Besondere Punkte", "Points of interest")
    for p in points or []:
        kind = p.get("kind")
        if kind not in _POI:
            continue
        mark = (kind, tuple(p.get("of") or []), round(p["x"] / tx))
        if mark in seen:
            continue
        seen.add(mark)
        count[kind] = count.get(kind, 0) + 1
        j = count[kind]
        if j > MAX_ITEMS:
            continue
        de, en, word = _POI[kind]
        of = ", ".join(str(names.get(q) or q) for q in p.get("of") or [])
        head = f"{cat.tr(de, en)} {j} ({of})"
        pb = f"{base}-{word}{j}"
        if kind in _POI_X:
            sx, ex = _POI_X[kind]
            cat.add(f"{pb}-x", f"x: {head}", p.get("x"), "", where, sx, ex, needs=needs)
        if kind in _POI_Y:
            sy, ey = _POI_Y[kind]
            cat.add(f"{pb}-y", f"y: {head}", p.get("y"), "", where, sy, ey, needs=needs)


def add_plot(cat, i, plot, rows, res, items, points, needs, pctx):
    """Everything a figure of the new form can show in its key rows and annotations."""
    title = str(plot.get("title") or "").strip()
    group = cat.tr("Diagramm", "Plot") + f" {i}" + (f": {title}" if title else "")
    base = f"d{i}"
    known, funcs = _names(plot, res, pctx or {})
    for r in rows:
        rid = str(r.get("id"))
        o = res.get(rid) or {}
        t = o.get("type")
        rb = f"{base}-{slug(rid)}"
        if t == "regression" and o.get("converged") is not False:
            _regression(cat, rb, group, r, o, known, funcs, needs)
        elif t == "fit" and o.get("converged") is not False:
            _fit_row(cat, rb, group, o, needs)
        elif t in ("value", "slider"):
            _value_row(cat, rb, group, r, o, known, funcs, needs)
        elif t == "table":
            for s in o.get("series") or []:
                n, sent = s.get("n"), s.get("sent")
                if n is not None and sent is not None and n > sent:
                    continue                   # thinned for the picture: its statistics would not be those of the data
                nm = str(s.get("name") or s.get("col") or "y")
                cols = o.get("columns") or []
                xn = str(cols[0]) if cols and isinstance(cols[0], str) else "x"
                add_series(cat, f"{rb}-{slug(s.get('col') if s.get('col') is not None else nm)}", E.plain_name(nm),
                           f"{group}: {E.plain_name(nm)}", s.get("x"), s.get("y"), xn, nm, "", "", needs)
    add_points(cat, base, group, points, items, G.view_bounds(plot), needs)


def add_legacy_fit(cat, i, j, plot, fr):
    title = str(plot.get("title") or "").strip()
    group = cat.tr("Diagramm", "Plot") + f" {i}" + (f": {title}" if title else "")
    base = f"d{i}-f{j}"
    model = fr.get("model")
    eq = LEGACY_TEX.get(model, "")
    eqn = fr.get("tex") if cat.de else str(fr.get("tex") or "").replace("{,}", ".")
    head = f"{cat.tr('Anpassung', 'Fit')} {P.FIT_MODELS[model][0 if cat.de else 1] if model in P.FIT_MODELS else model}"
    for p, v in (fr.get("params") or {}).items():
        cat.add(f"{base}-{slug(p)}", f"{p}: {head}", v, "", group, R.sym_tex(p), eq, eqn)
    cat.add(f"{base}-r2", f"R²: {head}", fr.get("r2"), "", group, "R^2", _R2)
    cat.add(f"{base}-n", f"n: {head}", fr.get("n"), "", group, "n", digits=12)


def add_legacy_points(cat, i, plot, points, items, bounds):
    title = str(plot.get("title") or "").strip()
    group = cat.tr("Diagramm", "Plot") + f" {i}" + (f": {title}" if title else "")
    add_points(cat, f"d{i}", group, points, items, bounds, None)
