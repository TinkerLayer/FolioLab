"""Report values of the Elementrechner: every number of its key rows, result texts and tables, in groups and with the
equation it is calculated from.

The numbers are read from the result objects of the analysis, the same objects the figures and tables print. Only the
plain statistics of a measured or simulated series (mean, change, percent change) are worked out here; their equations
stand with the value. A number that is looked up or typed in gets no equation.
"""
from __future__ import annotations

import functools
import math
import os
import re
from fractions import Fraction

from labbundle import tex_escape
from labcalc import activity as ACT, chem as C, flame as FL, gas as GAS, joback as JB, kinetics as KIN, nuclear as NUC, prep as PR, \
    reaction_setup as RS, thermo as TH, vapor as VP

from . import chain as CH

MAX_ITEMS = 30          # individual items (rows, species, peaks) per list
PCT = r"\cdot 100\,\%"
_ERR = (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError, C.ChemError)

UNITS = {"g": r"\mathrm{g}", "mol": r"\mathrm{mol}", "g/mol": r"\mathrm{g\,mol^{-1}}", "kJ/mol": r"\mathrm{kJ\,mol^{-1}}",
         "J/(mol·K)": r"\mathrm{J\,mol^{-1}\,K^{-1}}", "V": r"\mathrm{V}", "K": r"\mathrm{K}", "mL": r"\mathrm{mL}",
         "L": r"\mathrm{L}", "mol/L": r"\mathrm{mol\,L^{-1}}", "mol/kg": r"\mathrm{mol\,kg^{-1}}", "kPa": r"\mathrm{kPa}",
         "bar": r"\mathrm{bar}", "Pa": r"\mathrm{Pa}", "MeV": r"\mathrm{MeV}", "u": r"\mathrm{u}", "Bq": r"\mathrm{Bq}",
         "Bq/g": r"\mathrm{Bq\,g^{-1}}", "a": r"\mathrm{a}", "s": r"\mathrm{s}", "1/s": r"\mathrm{s^{-1}}", "C": r"\mathrm{C}",
         "kJ": r"\mathrm{kJ}", "MJ/kg": r"\mathrm{MJ\,kg^{-1}}", "kJ/kg": r"\mathrm{kJ\,kg^{-1}}", "g/L": r"\mathrm{g\,L^{-1}}",
         "K·kg/mol": r"\mathrm{K\,kg\,mol^{-1}}", "%": r"\%", "min": r"\mathrm{min}", "h": r"\mathrm{h}", "d": r"\mathrm{d}"}

GROUPS = {"eq": ("Reaktionsgleichung", "Reaction equation"), "st": ("Stöchiometrie", "Stoichiometry"),
          "th": ("Thermochemie", "Thermochemistry"), "thf": ("Bildungsdaten", "Formation data"),
          "tt": ("Thermochemie bei T", "Thermochemistry at T"), "rx": ("Redox", "Redox"),
          "fa": ("Elektrolyse", "Electrolysis"), "gg": ("Gleichgewicht", "Equilibrium"), "ph": ("pH-Wert", "pH"),
          "phs": ("Speziesverteilung", "Species distribution"), "ti": ("Titration", "Titration"),
          "mm": ("Molare Masse", "Molar mass"), "emp": ("Elementaranalyse", "Elemental analysis"),
          "nuc": ("Kernchemie", "Nuclear chemistry"), "dec": ("Zerfall", "Decay"), "age": ("Datierung", "Dating"),
          "ech": ("Elektrochemie", "Electrochemistry"), "bat": ("Batterie", "Battery"), "gal": ("Galvanik", "Electroplating"),
          "sat": ("Sättigungsindex", "Saturation index"), "vap": ("Dampfdruck", "Vapour pressure"),
          "col": ("Kolligative Eigenschaften", "Colligative properties"), "spz": ("Speziation", "Speciation"),
          "spk": ("Speziation: Konstanten", "Speciation: constants"),
          "as": ("Gehaltsbestimmung", "Content determination"),
          "kin": ("Kinetik", "Kinetics"), "sim": ("Simulation", "Simulation"), "fl": ("Flammentemperatur", "Flame temperature"),
          "mol": ("Molekül", "Molecule"), "pr": ("Ansetzen", "Preparation"), "pl": ("Reaktionsansatz", "Reaction set-up"),
          "ch": ("Reaktionskette", "Reaction chain"), "tga": ("TGA-Vergleich", "TGA comparison"),
          "unc": ("Messunsicherheit", "Measurement uncertainty"), "val": ("Übernommene Werte", "Copied values")}


def one_line(s) -> str:
    """The equation when it can stand in a \\labset line, otherwise ''."""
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
        elif c in "%$\r\n" or ord(c) > 126:
            depth = -1
        i += 1
    return s if s and depth == 0 else ""


def number(v):
    if v is None or isinstance(v, (bool, complex)):
        return None
    try:
        n = float(Fraction(v)) if isinstance(v, str) else float(v)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def _sp(text, nuclear=False) -> str:
    try:
        return C.parse_species(str(text), bool(nuclear)).latex()
    except _ERR:
        return ""


def _m(s) -> str:
    return f"${s}$" if s else ""


def _uni(s) -> str:
    from .bundle import _uni_tex                # at call time: the bundle imports this module
    return _uni_tex(str(s))


def _txt(x) -> str:
    """Text for a label. Only Latin-1 may reach values.tex, so a formula in Unicode (SO₄²⁻) goes through math mode."""
    s = str(x)
    return tex_escape(s) if all(ord(c) < 256 for c in s) else "$" + _uni(s) + "$"


def _lab(x, nuclear=False) -> str:
    return _m(_sp(x, nuclear)) or _txt(x)


def _latin(s) -> str:
    return " ".join(str(s).encode("latin-1", "ignore").decode("latin-1").split())


def _take(used, base) -> str:
    """The key the section gave to the next value of this base."""
    keys = getattr(used, "by_base", {}).get(base) or []
    return keys.pop(0) if keys else ""


def _quiet(default):
    """For helpers that only word an equation: if a number is missing the value stays, with its general formula."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(*a, **k):
            try:
                return fn(*a, **k)
            except _ERR:
                return default
        return inner
    return wrap


def _try(fn, default=None):
    """One number of a worked equation, the same way."""
    try:
        return fn()
    except _ERR:
        return default


class E:
    """A worked equation: the right-hand side with <name> where a number goes, filled from the objects the result came
    from (a value is a number, (number, digits) or ready LaTeX). Cat puts the left-hand side and the result around it."""

    def __init__(self, rhs, **vals):
        self.rhs, self.vals = rhs, vals

    def fill(self, cat, digits=5) -> str:
        out, pos = [], 0
        for m in re.finditer(r"<(\w+)>", self.rhs):
            v, d = self.vals.get(m.group(1)), digits
            if isinstance(v, tuple):
                v, d = v
            if isinstance(v, str):
                if not v:
                    return ""
                t = v
            else:
                x = number(v)
                if x is None:
                    return ""
                t = cat.n(v if isinstance(v, int) and not isinstance(v, bool) else x, d)
                head = self.rhs[:m.start()].rstrip()
                power = self.rhs[m.end():m.end() + 1] == "^"
                if (x < 0 and head and head[-1] not in "{(=,;") or (power and (x < 0 or "^" in t)):
                    t = r"\left(" + t + r"\right)"
            out += [self.rhs[pos:m.start()], t]
            pos = m.end()
        return "".join(out) + self.rhs[pos:]


def _lhs(eq, sym="") -> str:
    s = str(eq or "")
    return s.split(" = ", 1)[0] if " = " in s else str(sym or "")


@_quiet("")
def _par(cat, v, d=5) -> str:
    x = number(v)
    if x is None:
        return ""
    return r"\left(" + cat.n(x, d) + r"\right)" if x < 0 else cat.n(x, d)


@_quiet("")
def _sq(cat, v, d=3) -> str:
    """v squared; a negative number or one with a power of ten goes in brackets."""
    t, x = cat.n(v, d), number(v)
    return (r"\left(" + t + r"\right)" if x is not None and (x < 0 or "^" in t) else t) + "^2"


def _shown(cat, key) -> str:
    """The number of a value as the report prints it, for results too large for a float."""
    v = next((x for x in cat.b.values if x.get("key") == key), None)
    return str((v or {}).get("latex") or "").strip("$")


@_quiet("")
def _coef(c) -> str:
    """A stoichiometric coefficient as LaTeX: 2 or \\frac{1}{2}."""
    f = Fraction(str(c))
    return str(f.numerator) if f.denominator == 1 else r"\frac{%d}{%d}" % (f.numerator, f.denominator)


@_quiet("")
def _plus(cat, xs, d=5, limit=6) -> str:
    """x_1 + x_2 + ... with signs; a long list is cut with \\ldots."""
    xs = [number(x) for x in xs]
    if not xs or any(x is None for x in xs):
        return ""
    out = cat.n(xs[0], d)
    for x in xs[1:limit]:
        out += (" - " if x < 0 else " + ") + cat.n(abs(x), d)
    return out + (r" + \ldots" if len(xs) > limit else "")


@_quiet("")
def _nusum(cat, pairs, d=5, limit=6) -> str:
    """nu_1 x_1 + nu_2 x_2 + ... from (nu, x) with signed nu."""
    pairs = [(number(a), number(b)) for a, b in pairs]
    if not pairs or any(a is None or b is None for a, b in pairs):
        return ""
    out = ""
    for k, (a, b) in enumerate(pairs[:limit]):
        sign = (" - " if a < 0 else " + ") if k else ("-" if a < 0 else "")
        out += sign + cat.n(abs(a), 4) + r" \cdot " + _par(cat, b, d)
    return out + (r" + \ldots" if len(pairs) > limit else "")


@_quiet("")
def _rss(cat, pairs, d=3, limit=6) -> str:
    """Root of the sum of squares of nu_i x_i."""
    pairs = [(number(a), number(b)) for a, b in pairs]
    if not pairs or any(a is None or b is None for a, b in pairs):
        return ""
    s = " + ".join(r"\left(" + cat.n(abs(a), 4) + r" \cdot " + cat.n(b, d) + r"\right)^2" for a, b in pairs[:limit])
    return r"\sqrt{" + s + (r" + \ldots" if len(pairs) > limit else "") + "}"


@_quiet("")
def _mm_terms(cat, sp) -> str:
    """The sum n_i A_r,i of a formula, from the same function that gave its molar mass."""
    try:
        rows = C.molar_mass(sp)["rows"]
    except _ERR:
        return ""
    return " + ".join(cat.n(number(r["n"]), 6) + r" \cdot " + cat.n(r["Ar"], 6) for r in rows)


class Cat:
    def __init__(self, b, lang, ntex, nplain, unit_tex, state=None):
        self.b, self.lang, self.de = b, lang, lang != "en"
        self.ntex, self.nplain, self.unit_tex = ntex, nplain, unit_tex
        self.taken = {v["key"] for v in b.values}
        self.info = {}
        self.state = state if isinstance(state, dict) else {}

    def tr(self, de, en):
        return de if self.de else en

    def g(self, name, extra="") -> str:
        return GROUPS[name][0 if self.de else 1] + (f": {extra}" if extra else "")

    def n(self, v, d=4) -> str:
        return _try(lambda: self.ntex(v, d, self.lang), "-")

    def key(self, base) -> str:
        k = str(base).translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}))
        k = re.sub(r"-+", "-", re.sub(r"[^A-Za-z0-9-]+", "-", k)).strip("-") or "wert"
        if k.lower().endswith(("-eq", "-eqn")):
            k += "-v"
        out, i = k, 2
        while out in self.taken:
            out, i = f"{k}-{i}", i + 1
        self.taken.add(out)
        return out

    def work(self, eq, eqn, sym, v, unit, digits) -> str:
        """The equation with its numbers, ending in the result. Without the numbers it still says what the result is."""
        if not eq:
            return ""
        if isinstance(eqn, str) and eqn:
            return eqn
        x, lhs = number(v), _lhs(eq, sym)
        res = (self.n(v if isinstance(v, int) and not isinstance(v, bool) else x, digits) + (r"\,\%" if unit == "%" else "")) if x is not None else ""
        rhs = _try(lambda: eqn.fill(self), "") if isinstance(eqn, E) else ""
        if rhs and rhs != res:
            return f"{lhs} = {rhs} = {res}" if res else f"{lhs} = {rhs}"
        return f"{lhs} = {res}" if lhs and res else ""

    def add(self, base, label, v, unit="", group="", sym="", eq="", eqn="", digits=4, kind="") -> str:
        n = number(v)
        if n is None:
            return ""
        k = self.key(base)
        count = isinstance(v, int) and not isinstance(v, bool)
        val_t, val_p = str(v) if count else self.ntex(n, digits, self.lang), str(v) if count else self.nplain(n, digits, self.lang)
        if unit in UNITS:
            latex = f"${val_t}" + r"\," + UNITS[unit] + "$"
        elif unit:
            latex = f"${val_t}$" + r"\," + self.unit_tex(unit)
        else:
            latex = f"${val_t}$"
        text = val_p + (f" {unit}" if unit else "")
        self.b.add_values([(k, _latin(label), _latin(latex), text)])
        d = {"group": group, "sym": sym, "eq": one_line(eq), "eqn": one_line(self.work(eq, eqn, sym, v, unit, digits)), "num": n, "unit": unit}
        if kind:
            d["kind"] = kind
        self.b.describe_values({k: d})
        return k

    def desc(self, key, group, sym="", eq="", eqn="", num=None, unit="", kind="", digits=5):
        if key:
            d = {"group": group, "sym": sym, "eq": one_line(eq), "eqn": one_line(self.work(eq, eqn, sym, num, unit, digits)),
                 "num": number(num), "unit": unit}
            if kind:
                d["kind"] = kind
            self.info[key] = d

    def flush(self):
        self.b.describe_values(self.info)


def stats(cat, base, head, group, xs, ys, yt="y", xt="x", yu="", digits=4, measured=False):
    """Mean, change and percent change of a series (x ascending in the order given). measured: the series was typed in or
    imported, so its first and last value are measurements; otherwise they are points of the calculated curve."""
    pts = [(number(a), number(b)) for a, b in zip(xs or [], ys or [])]
    pts = [p for p in pts if p[0] is not None and p[1] is not None]
    n = len(pts)
    if n < 2:
        return
    X, Y = [p[0] for p in pts], [p[1] for p in pts]
    first, last, lo, hi = Y[0], Y[-1], min(Y), max(Y)
    mean, delta = sum(Y) / n, last - first

    def add(suffix, de, en, v, unit=yu, sym="", eq="", eqn="", kind=""):
        cat.add(f"{base}-{suffix}", f"{head}: {cat.tr(de, en)}", v, unit, group, sym.replace("@", yt),
                eq.replace("@", yt).replace("#", xt), eqn, digits, kind)

    def end(suffix, de, en, v, sub, x):
        if measured:
            add(suffix, de, en, v, sym="{@}_{%s}" % sub, kind="measured")
        else:
            add(suffix, de, en, v, sym="{@}_{%s}" % sub, eq="{@}_{%s} = @({#}_{%s})" % (sub, sub), eqn=E(yt + "(<x>)", x=(x, digits + 1)))

    every = r"_{1 \le i \le <n>} {" + yt + "}_{i}"
    end("erster", "erster Wert", "first value", first, "1", X[0])
    end("letzter", "letzter Wert", "last value", last, "n", X[-1])
    add("min", "Minimum", "minimum", lo, sym=r"{@}_{\min}", eq=r"{@}_{\min} = \min_i {@}_{i}", eqn=E(r"\min" + every, n=n))
    add("max", "Maximum", "maximum", hi, sym=r"{@}_{\max}", eq=r"{@}_{\max} = \max_i {@}_{i}", eqn=E(r"\max" + every, n=n))
    add("mittel", "Mittelwert", "mean", mean, sym=r"\bar{@}", eq=r"\bar{@} = \frac{1}{n}\sum_{i=1}^{n} {@}_{i}",
        eqn=E(r"\frac{<s>}{<n>}", s=(sum(Y), digits + 2), n=n))
    pa = r"\left(" + cat.n(first, digits) + r"\right)" if first < 0 else cat.n(first, digits)
    add("delta", "Änderung erster bis letzter Wert", "change first to last value", delta, sym=r"\Delta @",
        eq=r"\Delta @ = {@}_{n} - {@}_{1}", eqn=r"\Delta " + yt + " = " + cat.n(last, digits) + " - " + pa + " = " + cat.n(delta, digits))
    if first != 0:
        pct = 100 * delta / first
        add("prozent", "prozentuale Änderung erster bis letzter Wert (negativ: Abnahme)",
            "percent change first to last value (negative: decline)", pct, "%", r"\Delta {@}_{\%}",
            r"\Delta {@}_{\%} = \frac{{@}_{n} - {@}_{1}}{{@}_{1}} " + PCT,
            r"\Delta {" + yt + r"}_{\%} = \frac{" + cat.n(last, digits) + " - " + pa + "}{" + cat.n(first, digits) + "} " + PCT
            + " = " + cat.n(pct, digits) + r"\,\%")
    add("schritt", "mittlere Änderung je Schritt", "mean change per step", delta / (n - 1), sym=r"\overline{\Delta @}",
        eq=r"\overline{\Delta @} = \frac{1}{n-1}\sum_{i=1}^{n-1}\left({@}_{i+1} - {@}_{i}\right) = \frac{{@}_{n} - {@}_{1}}{n-1}",
        eqn=E(r"\frac{<l> - <f>}{<m>}", l=(last, digits), f=(first, digits), m=n - 1))
    if all(v != 0 for v in Y[:-1]):
        sp = [100 * (Y[i + 1] - Y[i]) / Y[i] for i in range(n - 1)]
        add("schritt-prozent", "mittlere prozentuale Änderung je Schritt (negativ: Abnahme)",
            "mean percent change per step (negative: decline)", sum(sp) / (n - 1), "%", r"\overline{\Delta {@}_{\%}}",
            r"\overline{\Delta {@}_{\%}} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{@}_{i}} " + PCT,
            E(r"\frac{<s>\,\%}{<m>}", s=(sum(sp), digits + 1), m=n - 1))
    if all(X[i + 1] != X[i] for i in range(n - 1)):
        sl = [(Y[i + 1] - Y[i]) / (X[i + 1] - X[i]) for i in range(n - 1)]
        add("steigung", "mittlere Steigung", "mean slope", sum(sl) / (n - 1), "", r"\overline{\Delta @/\Delta #}".replace("#", xt),
            r"\overline{\Delta @/\Delta #} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{#}_{i+1} - {#}_{i}}",
            E(r"\frac{<s>}{<m>}", s=(sum(sl), digits + 1), m=n - 1))
    if hi != 0 and Y.index(hi) < n - 1:
        add("abfall", "Abnahme vom Maximum bis zum letzten Wert", "decline from the maximum to the last value",
            100 * (hi - last) / hi, "%", r"D_{\%}", r"D_{\%} = \frac{{@}_{\max} - {@}_{n}}{{@}_{\max}} " + PCT,
            E(r"\frac{<h> - <l>}{<h>} " + PCT, h=(hi, digits), l=(last, digits)))


# ----------------------------------------------------------------------------- equation, stoichiometry
@_quiet("")
def _balance_terms(row, coefs, side) -> str:
    """|a_ki| nu_i over the entries of one sign of a row of the composition matrix (reactants carry the negative sign)."""
    out = []
    for a, c in zip(row, coefs):
        f = Fraction(str(a))
        if (f < 0) == (side == "l") and f != 0:
            out.append(_coef(abs(f)) + r" \cdot " + _coef(c))
    return " + ".join(out) or "0"


@_quiet(("", "", ""))
def _amount_work(cat, entry, M):
    """How the amount typed for a species became n_0 (labcalc.chem.amount): (eq, worked equation, kind)."""
    e = entry if isinstance(entry, dict) else {}
    if e.get("n_mol") is not None:
        return "", "", "input"
    if e.get("mass_g") is not None:
        return r"n_0 = \frac{m_0}{M}", E(r"\frac{<m>}{<M>}", m=e["mass_g"], M=(M, 6)), ""
    if e.get("c_molL") is not None and e.get("V_L") is not None:
        return r"n_0 = c\,V", E(r"<c> \cdot <V>", c=e["c_molL"], V=e["V_L"]), ""
    if e.get("V_L") is not None:
        return r"n_0 = \frac{p\,V}{R\,T}", E(r"\frac{<p> \cdot <V> \cdot 10^{-3}}{<R> \cdot <T>}", p=float(e.get("p_Pa") or 101325.0), V=e["V_L"],
                                             R=(C.R_GAS, 7), T=float(e.get("T_K") or 273.15)), ""
    return "", "", "input"


def _stoich(cat, eqr, used):
    given = eqr.get("status") == "given_ok"
    coefs = eqr.get("coefs") or []
    nu_list = r"\vec{\nu} = \left(" + r";\,".join(_coef(c) for c in coefs) + r"\right)" if coefs else ""
    bal_eq = r"\mathbf{A}\,\vec{\nu} = \mathbf{0}"
    if given:
        cat.desc("gleichung" if cat.de else "equation", cat.g("eq"), kind="input")
    else:
        cat.desc("gleichung" if cat.de else "equation", cat.g("eq"), "", bal_eq, bal_eq + r",\quad " + nu_list if nu_list else "")
    gb = cat.g("eq", cat.tr("Bilanz", "balance"))
    matrix = eqr.get("matrix") or []
    for k, r in enumerate((eqr.get("balance") or [])[:MAX_ITEMS]):
        name = cat.tr("Ladung", "Charge") if r.get("row") == "Ladung" else _txt(str(r.get("row")))
        row = matrix[k] if k < len(matrix) else None
        for side, de, en, v in (("l", "links", "left side", r.get("left")), ("r", "rechts", "right side", r.get("right"))):
            sign = "<" if side == "l" else ">"
            eq = r"b_{\mathrm{" + side + r"}} = \sum_{a_{i} " + sign + r" 0} \left|a_{i}\right| \nu_i"
            cat.add(f"bilanz-{r.get('row')}-{side}", f"{name}: {cat.tr(de, en)}", v, "", gb, "", eq,
                    E(_balance_terms(row, coefs, side)) if row else "", digits=6)
    st = eqr.get("stoich")
    if not st:
        return
    g = cat.g("st")
    species = eqr["species"]
    nuc = bool(eqr.get("nuclear"))
    tex = [_sp(s.get("text"), nuc) for s in species]
    x = _try(lambda: st["extent"])
    lim = _try(lambda: st["limiting"])
    lim_row = _try(lambda: next((r for r in st["rows"] if r["i"] == lim), {}), {})
    nu_l, n_l = number(lim_row.get("nu")), number(lim_row.get("n_start"))
    eqn = (r"\xi = \frac{" + cat.n(n_l) + "}{" + cat.n(nu_l) + "} = " + cat.n(x)) if nu_l and n_l is not None else ""
    cat.desc("umsatz" if cat.de else "extent", g, r"\xi", r"\xi = \min_i \frac{n_i}{\nu_i}", eqn, x, "mol")
    cand = _try(lambda: [r"\frac{" + cat.n(r["n_start"]) + "}{" + _coef(r["nu"]) + "}" for r in st["rows"] if r["side"] < 0 and r.get("n_start") is not None], [])
    lim_eq = r"i^{*} = \arg\min_i \frac{n_i}{\nu_i}"
    cat.desc("limitierend" if cat.de else "limiting", g, "", lim_eq,
             r"i^{*} = \arg\min\left(" + r";\,".join(cand) + r"\right) = " + (tex[lim] or str(lim + 1)) if cand else "")
    used_w, left = cat.tr("umg", "used"), cat.tr("rest", "left")
    rows_by = _try(lambda: {r["i"]: r for r in st["rows"]}, {})
    masses_in = _try(lambda: [number(r["nu"]) * r["M"] for r in st["rows"] if r["side"] < 0 and r.get("M") and number(r.get("nu")) is not None], [])
    for r in st["rows"]:
        f, t = species[r["i"]]["formula"], tex[r["i"]]
        if r["side"] > 0:
            if r.get("m_theor") is not None:
                cat.desc(_take(used, "masse-" + f), g, r"m_{\mathrm{th}}", r"m_{\mathrm{th}} = n_{\mathrm{th}}\,M",
                         E(r"<n> \cdot <M>", n=r["n_theor"], M=(r["M"], 6)), r["m_theor"], "g")
            cat.desc(_take(used, "stoffmenge-" + f), g, r"n_{\mathrm{th}}", r"n_{\mathrm{th}} = \nu\,\xi",
                     E(r"<nu> \cdot <x>", nu=_coef(r["nu"]), x=x), r["n_theor"], "mol")
            if r.get("yield_pct") is not None:
                ni = r"n_{\mathrm{ist}}" if cat.de else r"n_{\mathrm{act}}"
                cat.desc(_take(used, "ausbeute-" + f), g, r"\eta", r"\eta = \frac{" + ni + r"}{n_{\mathrm{th}}} " + PCT,
                         E(r"\frac{<a>}{<t>} " + PCT, a=r["yield_pct"] * r["n_theor"] / 100, t=r["n_theor"]), r["yield_pct"], "%")
    for a in st.get("atom_economy") or []:
        f = species[a["i"]]["formula"]
        pr = rows_by.get(a["i"]) or {}
        cat.desc(_take(used, "ae-" + f), g, r"\mathrm{AE}",
                 r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT,
                 E(r"\frac{<p>}{<s>} " + PCT, p=(number(pr.get("nu")) * pr["M"], 6) if pr.get("M") and number(pr.get("nu")) is not None else None,
                   s=(sum(masses_in), 6)), a["pct"], "%")
    amounts = cat.state.get("amounts") if isinstance(cat.state.get("amounts"), dict) else {}
    for r in st["rows"][:MAX_ITEMS]:
        i, t = r["i"], tex[r["i"]]
        lab, base = _m(t), f"st-{i + 1}"
        nu_t = _coef(r.get("nu"))
        if given:
            cat.add(f"{base}-nu", r"$\nu$ " + lab, r.get("nu"), "", g, r"\nu", digits=6, kind="input")
        else:
            cat.add(f"{base}-nu", r"$\nu$ " + lab, r.get("nu"), "", g, r"\nu", bal_eq, bal_eq + r",\quad \nu_{" + str(i + 1) + "} = " + nu_t, digits=6)
        cat.add(f"{base}-M", cat.tr("Molare Masse ", "Molar mass ") + lab, r.get("M"), "g/mol", g, "M",
                r"M = \sum_k n_k A_{\mathrm{r},k}", E(_mm_terms(cat, species[i].get("text"))), digits=6)
        if r["side"] < 0:
            entry = amounts.get(str(i), amounts.get(i))
            n_eq, n_w, n_kind = _amount_work(cat, entry, r.get("M"))
            cat.add(f"{base}-n0", cat.tr("Eingesetzte Stoffmenge ", "Initial amount ") + lab, r.get("n_start"), "mol", g, "n_0", n_eq, n_w, kind=n_kind)
            if isinstance(entry, dict) and entry.get("n_mol") is None and entry.get("mass_g") is not None:
                cat.add(f"{base}-m0", cat.tr("Eingesetzte Masse ", "Initial mass ") + lab, r.get("m_start"), "g", g, "m_0", kind="input")
            else:
                cat.add(f"{base}-m0", cat.tr("Eingesetzte Masse ", "Initial mass ") + lab, r.get("m_start"), "g", g, "m_0", "m_0 = n_0 M",
                        E(r"<n> \cdot <M>", n=r.get("n_start"), M=(r.get("M"), 6)))
            nsym = r"n_{\mathrm{" + used_w + "}}"
            cat.add(f"{base}-n", cat.tr("Umgesetzte Stoffmenge ", "Amount used ") + lab, r.get("n_used"), "mol", g, nsym, nsym + r" = \nu\,\xi",
                    E(r"<nu> \cdot <x>", nu=nu_t, x=x))
            msym = r"m_{\mathrm{" + used_w + "}}"
            cat.add(f"{base}-m", cat.tr("Umgesetzte Masse ", "Mass used ") + lab, r.get("m_used"), "g", g, msym, msym + " = " + nsym + " M",
                    E(r"<n> \cdot <M>", n=r.get("n_used"), M=(r.get("M"), 6)))
            nrs = r"n_{\mathrm{" + left + "}}"
            cat.add(f"{base}-nrest", cat.tr("Rest Stoffmenge ", "Amount left ") + lab, r.get("n_left"), "mol", g, nrs, nrs + r" = n_0 - \nu\,\xi",
                    E(r"<n> - <nu> \cdot <x>", n=r.get("n_start"), nu=nu_t, x=x))
            mrs = r"m_{\mathrm{" + left + "}}"
            cat.add(f"{base}-mrest", cat.tr("Rest Masse ", "Mass left ") + lab, r.get("m_left"), "g", g, mrs, mrs + " = " + nrs + " M",
                    E(r"<n> \cdot <M>", n=r.get("n_left"), M=(r.get("M"), 6)))


# ----------------------------------------------------------------------------- thermochemistry
_DH, _DS, _DG = r"\Delta_{\mathrm{r}}H^\circ", r"\Delta_{\mathrm{r}}S^\circ", r"\Delta_{\mathrm{r}}G^\circ"


@_quiet("")
def _th_kind(r, f) -> str:
    """Where a formation value comes from: a table, the user's own substance, or '' when it is worked out from the others."""
    if (f == "G" and r.get("Gcalc")) or (f == "S" and r.get("Scalc")):
        return ""
    if f == "Cp" and r.get("Cp_src"):
        return "literature"
    return "input" if r.get("src") in ("own", "est", "estb") else "literature"


def _thermo(cat, th, eqr=None):
    eqr = eqr or {}
    g, gf = cat.g("th"), cat.g("thf")
    T0, R = TH.T0, C.R_GAS
    ok = [x for x in th.get("rows") or [] if "error" not in x]
    for r in ok[:MAX_ITEMS]:
        lab, base = _lab(r.get("text") or r.get("species")), f"th-{r['i'] + 1}"
        H, G_, S = number(r.get("H")), number(r.get("G")), number(r.get("S"))
        cat.add(f"{base}-H", r"$\Delta_\mathrm{f}H^\circ$ " + lab, r.get("H"), "kJ/mol", gf, r"\Delta_{\mathrm{f}}H^\circ", digits=5, kind=_th_kind(r, "H"))
        if _th_kind(r, "G") or H is None or G_ is None:
            cat.add(f"{base}-G", r"$\Delta_\mathrm{f}G^\circ$ " + lab, r.get("G"), "kJ/mol", gf, r"\Delta_{\mathrm{f}}G^\circ", digits=5,
                    kind=_th_kind(r, "G") or "literature")
        else:
            cat.add(f"{base}-G", r"$\Delta_\mathrm{f}G^\circ$ " + lab, r.get("G"), "kJ/mol", gf, r"\Delta_{\mathrm{f}}G^\circ",
                    r"\Delta_{\mathrm{f}}G^\circ = \Delta_{\mathrm{f}}H^\circ - T^\circ\,\frac{\Delta_{\mathrm{f}}S^\circ}{1000}",
                    E(r"<H> - <T> \cdot \frac{<dS>}{1000}", H=H, T=T0, dS=(H - G_) * 1000 / T0), digits=5)
        if _th_kind(r, "S") or H is None or G_ is None or S is None:
            cat.add(f"{base}-S", r"$S^\circ$ " + lab, r.get("S"), "J/(mol·K)", gf, r"S^\circ", digits=5, kind=_th_kind(r, "S") or "literature")
        else:
            cat.add(f"{base}-S", r"$S^\circ$ " + lab, r.get("S"), "J/(mol·K)", gf, r"S^\circ",
                    r"S^\circ = \frac{\left(\Delta_{\mathrm{f}}H^\circ - \Delta_{\mathrm{f}}G^\circ\right) \cdot 1000}{T^\circ} + \sum_k n_k S^\circ_k",
                    E(r"\frac{\left(<H> - <G>\right) \cdot 1000}{<T>} + <s>", H=H, G=G_, T=T0, s=S - (H - G_) * 1000 / T0), digits=5)
        cat.add(f"{base}-Cp", r"$C_p^\circ$ " + lab, r.get("Cp"), "J/(mol·K)", gf, r"C_p^\circ", digits=5, kind=_th_kind(r, "Cp"))
        cat.add(f"{base}-uH", r"$u(\Delta_\mathrm{f}H^\circ)$ " + lab, r.get("uH"), "kJ/mol", gf, r"u(\Delta_{\mathrm{f}}H^\circ)", digits=3, kind=_th_kind(r, "H"))
        cat.add(f"{base}-uS", r"$u(S^\circ)$ " + lab, r.get("uS"), "J/(mol·K)", gf, r"u(S^\circ)", digits=3, kind=_th_kind(r, "uS"))
    if th.get("error"):
        return
    dH, dS, dG = th.get("dH"), th.get("dS"), th.get("dG")
    pair = lambda k: [(x["nu"], x.get(k)) for x in ok]              # noqa: E731
    cat.desc("dH-r", g, _DH, _DH + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}H^\circ_i", E(_nusum(cat, pair("H"))), dH, "kJ/mol")
    cat.desc("dS-r", g, _DS, _DS + r" = \sum_i \nu_i\,S^\circ_i", E(_nusum(cat, pair("S"))), dS, "J/(mol·K)")
    if th.get("dG_HS") is not None:
        eq = _DG + " = " + _DH + r" - T^\circ\,\frac{" + _DS + "}{1000}"
        eqn = _DG + " = " + cat.n(dH, 6) + r" - 298{,}15 \cdot \frac{" .replace("{,}", "{,}" if cat.de else ".") + cat.n(dS, 6) + "}{1000} = " + cat.n(dG, 6)
    else:
        eq, eqn = _DG + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i", E(_nusum(cat, pair("G")))
    cat.desc("dG-r", g, _DG, eq, eqn, dG, "kJ/mol")
    k_eq = r"K = \exp\left(-\frac{" + _DG + r" \cdot 1000}{R\,T^\circ}\right)"
    lg_eq = r"\lg K = -\frac{" + _DG + r" \cdot 1000}{R\,T^\circ \ln 10}"
    gv = {"G": (dG, 6), "R": (R, 7), "T": (T0, 5)}
    k_w = E(r"\exp\left(-\frac{<G> \cdot 1000}{<R> \cdot <T>}\right)", **gv)
    if number(th.get("K")) is None and k_w.fill(cat) and _shown(cat, "K-298"):       # beyond the float range: the printed number
        k_w = "K = " + k_w.fill(cat) + " = " + _shown(cat, "K-298")
    cat.desc("K-298", g, "K", k_eq, k_w, th.get("K"), "")
    cat.desc("lgK-298", g, r"\lg K", lg_eq, E(r"-\frac{<G> \cdot 1000}{<R> \cdot <T> \cdot \ln 10}", **gv), th.get("lgK"), "")
    cat.desc("T-star", g, "T^*", r"T^* = \frac{" + _DH + r" \cdot 1000}{" + _DS + "}", E(r"\frac{<H> \cdot 1000}{<S>}", H=(dH, 6), S=(dS, 6)), th.get("T_star"), "K")
    cat.add("th-lnK", r"$\ln K$ (298{,}15\,K)" if cat.de else r"$\ln K$ (298.15\,K)", th.get("lnK"), "", g, r"\ln K",
            r"\ln K = -\frac{" + _DG + r" \cdot 1000}{R\,T^\circ}", E(r"-\frac{<G> \cdot 1000}{<R> \cdot <T>}", **gv), digits=5)
    cat.add("th-dGf", r"$\sum_i \nu_i\,\Delta_\mathrm{f}G^\circ_i$", th.get("dG_f"), "kJ/mol", g, r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{f}}",
            r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{f}} = \sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i", E(_nusum(cat, pair("G"))), digits=6)
    cat.add("th-dCp", r"$\Delta_\mathrm{r}C_p^\circ$", th.get("dCp"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}C_p^\circ",
            r"\Delta_{\mathrm{r}}C_p^\circ = \sum_i \nu_i\,C^\circ_{p,i}", E(_nusum(cat, pair("Cp"))), digits=5)
    cat.add("th-uH", r"$u(\Delta_\mathrm{r}H^\circ)$", th.get("uH"), "kJ/mol", g, r"u(" + _DH + ")",
            r"u(" + _DH + r") = \sqrt{\sum_i \left(\nu_i\,u(\Delta_{\mathrm{f}}H^\circ_i)\right)^2}",
            E(_rss(cat, [(x["nu"], x["uH"]) for x in ok if x.get("uH") is not None])), digits=3)
    cat.add("th-uS", r"$u(\Delta_\mathrm{r}S^\circ)$", th.get("uS"), "J/(mol·K)", g, r"u(" + _DS + ")",
            r"u(" + _DS + r") = \sqrt{\sum_i \left(\nu_i\,u(S^\circ_i)\right)^2}",
            E(_rss(cat, [(x["nu"], x["uS"]) for x in ok if x.get("uS") is not None])), digits=3)
    if th.get("dn_gas"):
        cat.add("th-dn", r"$\Delta n_\mathrm{g}$", th["dn_gas"], "", g, r"\Delta n_{\mathrm{g}}", r"\Delta n_{\mathrm{g}} = \sum_{i\,(\mathrm{g})} \nu_i",
                E(_plus(cat, [x["nu"] for x in ok if x.get("ph") == "g"], 4)), digits=4)
    cat.add("th-lgKc", r"$\lg K_c$", th.get("lgKc"), "", g, r"\lg K_c",
            r"\lg K_c = \lg K + \Delta n_{\mathrm{g}} \lg\frac{p^\circ}{R\,T^\circ c^\circ}",
            E(r"<k> + <dn> \cdot \lg\frac{<p>}{<R> \cdot <T> \cdot <c>}", k=th.get("lgK"), dn=(th.get("dn_gas"), 4), p=TH.P0, R=(R, 7), T=(T0, 5), c=TH.C0), digits=4)
    be = th.get("bond_estimate") or {}
    side = lambda s: _try(lambda: sum(x["nu"] * x["D_sum"] for x in be.get("rows") or [] if x["side"] == s))      # noqa: E731
    cat.add("th-bond", cat.tr("Schätzung aus Bindungsenthalpien", "Estimate from bond enthalpies"),
            be.get("dH_est"), "kJ/mol", g, _DH,
            _DH + r" = \sum_{\mathrm{E}} \nu_i D_i - \sum_{\mathrm{P}} \nu_i D_i", E(r"<a> - <b>", a=side(-1), b=side(1)), digits=4)
    ht = th.get("heat") or {}
    extent = (eqr.get("stoich") or {}).get("extent")
    cat.desc("Q-r", g, "Q", r"Q = \xi\," + _DH, E(r"<x> \cdot <H>", x=extent, H=(dH, 6)), ht.get("Q_kJ"), "kJ")
    per = ht.get("per_reactant") or []
    nus = _try(lambda: {x["i"]: abs(x["nu"]) for x in th.get("rows") or []}, {})
    cards = eqr.get("cards") or []
    M_of = lambda i: _try(lambda: cards[i].get("M") if i < len(cards) else None)    # noqa: E731
    if ht.get("combustion") and per:
        cat.desc("hv", g, r"H_{\mathrm{v}}", r"H_{\mathrm{v}} = -\frac{" + _DH + r"}{\nu\,M}",
                 E(r"-\frac{<H>}{<nu> \cdot <M>}", H=(dH, 6), nu=(nus.get(per[0]["i"]), 4), M=(M_of(per[0]["i"]), 6)), -per[0]["per_kg"] / 1000, "MJ/kg")
    for p in per[:MAX_ITEMS]:
        lab = _lab(p.get("species"))
        cat.add(f"th-q{p['i'] + 1}-mol", cat.tr("Reaktionsenthalpie je mol ", "Reaction enthalpy per mol of ") + lab, p.get("per_mol"), "kJ/mol", g,
                r"\Delta_{\mathrm{r}}H^\circ/\nu", _DH + r"/\nu", E(r"\frac{<H>}{<nu>}", H=(dH, 6), nu=(nus.get(p["i"]), 4)), digits=5)
        cat.add(f"th-q{p['i'] + 1}-kg", cat.tr("Reaktionsenthalpie je kg ", "Reaction enthalpy per kg of ") + lab, p.get("per_kg"), "kJ/kg", g,
                r"q_{m}", r"q_{m} = \frac{" + _DH + r"}{\nu\,M} \cdot 1000",
                E(r"\frac{<H>}{<nu> \cdot <M>} \cdot 1000", H=(dH, 6), nu=(nus.get(p["i"]), 4), M=(M_of(p["i"]), 6)), digits=5)
    _thermo_t(cat, th, dH, dS)


def _thermo_t(cat, th, dH, dS):
    g = cat.g("tt")
    R, T0 = C.R_GAS, TH.T0
    ct = th.get("cpT") if th.get("cpT") and not th["cpT"].get("error") else None
    lg_t = r"\lg K(T) = -\frac{\Delta_{\mathrm{r}}G^\circ(T) \cdot 1000}{R\,T \ln 10}"
    dg_t = r"\Delta_{\mathrm{r}}G^\circ(T) = \Delta_{\mathrm{r}}H^\circ(T) - T\,\frac{\Delta_{\mathrm{r}}S^\circ(T)}{1000}"
    lg_w = lambda G, T: E(r"-\frac{<G> \cdot 1000}{<R> \cdot <T> \cdot \ln 10}", G=(G, 6), R=(R, 7), T=(T, 5))     # noqa: E731
    if ct and ct.get("model") in ("cp", "cp298"):
        T = ct.get("T")
        cat.desc("dG-T", g, r"\Delta_{\mathrm{r}}G^\circ(T)", dg_t,
                 E(r"<H> - <T> \cdot \frac{<S>}{1000}", H=(ct.get("dH_T"), 6), T=(T, 5), S=(ct.get("dS_T"), 6)), ct.get("dG_T"), "kJ/mol")
        cat.desc("lgK-T", g, r"\lg K(T)", lg_t, lg_w(ct.get("dG_T"), T), ct.get("lgK_T"), "")
        cat.add("tt-T", cat.tr("Temperatur $T$", "Temperature $T$"), ct.get("T"), "K", g, "T", digits=5, kind="input")
        if ct["model"] == "cp":
            eh = r"\Delta_{\mathrm{r}}H^\circ(T) = \Delta_{\mathrm{r}}H^\circ + \sum_i \nu_i\left[H_i^\circ(T) - H_i^\circ(T^\circ)\right]"
            es = r"\Delta_{\mathrm{r}}S^\circ(T) = \Delta_{\mathrm{r}}S^\circ + \sum_i \nu_i\left[S_i^\circ(T) - S_i^\circ(T^\circ)\right]"
            wh = E(r"<a> + <b>", a=(dH, 6), b=(_try(lambda: ct["dH_T"] - dH), 6)) if ct.get("dH_T") is not None else ""
            ws = E(r"<a> + <b>", a=(dS, 6), b=(_try(lambda: ct["dS_T"] - dS), 6)) if ct.get("dS_T") is not None else ""
            ecp = r"\Delta_{\mathrm{r}}C_p^\circ(T) = \sum_i \nu_i\,C^\circ_{p,i}(T)"
            wcp = E(_try(lambda: _nusum(cat, [(x["nu"], x.get("Cp_T")) for x in ct.get("species") or []]), ""))
        else:
            eh = r"\Delta_{\mathrm{r}}H^\circ(T) = \Delta_{\mathrm{r}}H^\circ + \frac{\Delta_{\mathrm{r}}C_p^\circ\,(T - T^\circ)}{1000}"
            es = r"\Delta_{\mathrm{r}}S^\circ(T) = \Delta_{\mathrm{r}}S^\circ + \Delta_{\mathrm{r}}C_p^\circ \ln\frac{T}{T^\circ}"
            dc = th.get("dCp")
            wh = E(r"<a> + \frac{<c> \cdot \left(<T> - <T0>\right)}{1000}", a=(dH, 6), c=(dc, 5), T=(T, 5), T0=(T0, 5))
            ws = E(r"<a> + <c> \cdot \ln\frac{<T>}{<T0>}", a=(dS, 6), c=(dc, 5), T=(T, 5), T0=(T0, 5))
            ecp = r"\Delta_{\mathrm{r}}C_p^\circ(T) = \Delta_{\mathrm{r}}C_p^\circ(T^\circ)"
            wcp = ""
        cat.add("tt-dH", r"$\Delta_\mathrm{r}H^\circ(T)$", ct.get("dH_T"), "kJ/mol", g, r"\Delta_{\mathrm{r}}H^\circ(T)", eh, wh, digits=6)
        cat.add("tt-dS", r"$\Delta_\mathrm{r}S^\circ(T)$", ct.get("dS_T"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}S^\circ(T)", es, ws, digits=6)
        cat.add("tt-dCp", r"$\Delta_\mathrm{r}C_p^\circ(T)$", ct.get("dCp_T"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}C_p^\circ(T)", ecp, wcp, digits=5)
        cat.add("tt-lgKc", r"$\lg K_c(T)$", ct.get("lgKc_T"), "", g, r"\lg K_c(T)",
                r"\lg K_c(T) = \lg K(T) + \Delta n_{\mathrm{g}} \lg\frac{p^\circ}{R\,T\,c^\circ}",
                E(r"<k> + <dn> \cdot \lg\frac{<p>}{<R> \cdot <T> \cdot <c>}", k=ct.get("lgK_T"), dn=(ct.get("dn_gas"), 4), p=TH.P0, R=(R, 7), T=(T, 5), c=TH.C0), digits=4)
        const = ct.get("const") or {}
        ksym = r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{konst}}(T)" if cat.de else r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{const}}(T)"
        cat.add("tt-dG-konst", cat.tr(r"$\Delta_\mathrm{r}G^\circ(T)$ mit konstantem $\Delta H$, $\Delta S$",
                                      r"$\Delta_\mathrm{r}G^\circ(T)$ with constant $\Delta H$, $\Delta S$"), const.get("dG_T"), "kJ/mol", g,
                ksym, ksym + " = " + _DH + r" - T\,\frac{" + _DS + "}{1000}",
                E(r"<H> - <T> \cdot \frac{<S>}{1000}", H=(dH, 6), T=(T, 5), S=(dS, 6)), digits=6)
        cat.add("tt-lgK-konst", cat.tr(r"$\lg K(T)$ mit konstantem $\Delta H$, $\Delta S$", r"$\lg K(T)$ with constant $\Delta H$, $\Delta S$"),
                const.get("lgK_T"), "", g, r"\lg K(T)", r"\lg K(T) = -\frac{" + ksym + r" \cdot 1000}{R\,T \ln 10}", lg_w(const.get("dG_T"), T), digits=4)
        Teq = r"\Delta_{\mathrm{r}}G^\circ(T_{\mathrm{eq}}) = 0"
        cat.add("tt-Teq", cat.tr(r"Temperatur mit $\Delta_\mathrm{r}G^\circ = 0$", r"Temperature with $\Delta_\mathrm{r}G^\circ = 0$"),
                ct.get("T_eq"), "K", g, r"T_{\mathrm{eq}}", Teq,
                Teq + r",\quad T_{\mathrm{eq}} = " + cat.n(ct.get("T_eq"), 5) if ct.get("T_eq") is not None else "", digits=5)
    elif th.get("approx_T") and th.get("dG_T") is not None:
        T = th.get("T")
        cat.add("tt-T", cat.tr("Temperatur $T$", "Temperature $T$"), th.get("T"), "K", g, "T", digits=5, kind="input")
        cat.add("tt-dG", r"$\Delta_\mathrm{r}G^\circ(T)$", th.get("dG_T"), "kJ/mol", g, r"\Delta_{\mathrm{r}}G^\circ(T)",
                r"\Delta_{\mathrm{r}}G^\circ(T) = " + _DH + r" - T\,\frac{" + _DS + "}{1000}",
                E(r"<H> - <T> \cdot \frac{<S>}{1000}", H=(dH, 6), T=(T, 5), S=(dS, 6)), digits=6)
        cat.add("tt-lgK", r"$\lg K(T)$", th.get("lgK_T"), "", g, r"\lg K(T)", lg_t, lg_w(th.get("dG_T"), T), digits=4)


# ----------------------------------------------------------------------------- redox
def _redox(cat, rx, eqr=None):
    eqr = eqr or {}
    g = cat.g("rx")
    F, R = C.FARADAY, C.R_GAS
    nE = number(rx.get("n"))
    if rx.get("half"):
        cat.desc("n-e", g, "n", r"n = \left|\nu(\mathrm{e^-})\right|", "", nE, "", digits=4)
    else:
        up = _try(lambda: [x["up"] for x in rx.get("changes") or [] if x.get("up")], [])
        cat.desc("n-e", g, "n", r"n = \sum_k \Delta z_{k}", E(_plus(cat, up, 4)), nE, "", digits=4)
    dgw = lambda G, n_: E(r"-\frac{<G> \cdot 1000}{<n> \cdot <F>}", G=(G, 6), n=(n_, 4), F=(F, 7))       # noqa: E731
    E_h = rx.get("E_half") or {}
    if E_h.get("E0") is not None:
        cat.desc("E0-half", g, r"E^\circ", r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}", dgw(E_h.get("dG_red"), E_h.get("n")), E_h["E0"], "V")
        rows = _try(lambda: [(x["nu"], x.get("G")) for x in E_h.get("rows") or []], [])
        raw = _try(lambda: sum(a * b for a, b in rows if b is not None) if rows and all(b is not None for _, b in rows) else None)
        ox = _try(lambda: raw is not None and number(E_h.get("dG_red")) is not None and abs(raw + E_h["dG_red"]) < abs(raw - E_h["dG_red"]), False)
        sign = "-" if ox else ""
        body = _nusum(cat, rows)
        cat.add("rx-dG-half", r"$\Delta_\mathrm{r}G^\circ$ " + cat.tr("der Halbreaktion", "of the half-reaction"), E_h.get("dG_red"), "kJ/mol", g,
                r"\Delta_{\mathrm{r}}G^\circ", r"\Delta_{\mathrm{r}}G^\circ = " + sign + r"\sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i",
                E(sign + r"\left(" + body + r"\right)" if ox and body else body), digits=5)
    pot, hv = rx.get("potential") or {}, rx.get("halves") or {}
    E0 = pot.get("E0_cell", pot.get("E0"))
    dG_th = (eqr.get("thermo") or {}).get("dG")
    if E0 is not None:
        cath, an = cat.tr("Kathode", "cathode"), cat.tr("Anode", "anode")
        if hv.get("E0_cell_halves") is not None:
            eq = r"E^\circ = E^\circ_{\mathrm{" + cath + r"}} - E^\circ_{\mathrm{" + an + "}}"
            w = E(r"<c> - <a>", c=(_try(lambda: hv["reduction"]["E0"]), 5), a=(_try(lambda: hv["oxidation"]["E0"]), 5))
        else:
            eq = r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}"
            w = dgw(dG_th, nE)
        cat.desc("E0-r", g, r"E^\circ", eq, w, E0, "V")
        if nE:
            cat.add("rx-dG", r"$\Delta_\mathrm{r}G^\circ = -nFE^\circ$", -nE * C.FARADAY * float(E0) / 1000, "kJ/mol", g,
                    r"\Delta_{\mathrm{r}}G^\circ", r"\Delta_{\mathrm{r}}G^\circ = -\frac{n F E^\circ}{1000}",
                    E(r"-\frac{<n> \cdot <F> \cdot <E>}{1000}", n=(nE, 4), F=(F, 7), E=(E0, 6)), digits=5)
        if pot.get("E0_src") == "halves" and pot.get("E0") is not None:
            cat.add("rx-E0-dG", r"$E^\circ$ " + cat.tr(r"aus $\Delta_\mathrm{r}G^\circ$", r"from $\Delta_\mathrm{r}G^\circ$"), pot["E0"], "V", g,
                    r"E^\circ", r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}", dgw(dG_th, nE), digits=5)
    for side, de, en in (("oxidation", "Oxidation (Anode)", "Oxidation (anode)"), ("reduction", "Reduktion (Kathode)", "Reduction (cathode)")):
        h = hv.get(side) or {}
        cat.add(f"rx-E0-{side}", r"$E^\circ$ " + cat.tr(de, en), h.get("E0"), "V", g, r"E^\circ",
                r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ_{\mathrm{red}} \cdot 1000}{n F}", dgw(h.get("dG_red"), h.get("n")), digits=5)
    ne = rx.get("nernst") or {}
    if ne.get("E") is not None:
        E0n = E_h.get("E0") if rx.get("half") else E0
        n_n = E_h.get("n") if rx.get("half") else nE
        if ne.get("lnQ"):
            cat.desc("E-r", g, "E", r"E = E^\circ - \frac{R T}{n F}\ln Q",
                     E(r"<E0> - \frac{<R> \cdot <T>}{<n> \cdot <F>} \cdot <q>", E0=(E0n, 6), R=(R, 7), T=(ne.get("T"), 5), n=(n_n, 4), F=(F, 7), q=(ne.get("lnQ"), 5)),
                     ne["E"], "V")
        used_a = ne.get("used") or []
        ln_t = ""
        for k, x in enumerate(used_a[:6]):
            if not isinstance(x, dict):
                continue
            a = number(x.get("nu")) or 0
            ln_t += ((" - " if a < 0 else " + ") if k else ("-" if a < 0 else "")) + cat.n(abs(a), 4) + r" \ln " + cat.n(x.get("a"), 4)
        cat.add("rx-lnQ", r"$\ln Q$", ne.get("lnQ"), "", g, r"\ln Q", r"\ln Q = \sum_i \nu_i \ln a_i",
                E(ln_t + (r" + \ldots" if len(used_a) > 6 else "")), digits=4)
        cat.add("rx-T", cat.tr("Temperatur (Nernst)", "Temperature (Nernst)"), ne.get("T"), "K", g, "T", digits=5, kind="input")
    fa = rx.get("faraday") or {}
    if fa.get("Q") is None or fa.get("error"):
        return
    gf = cat.g("fa")
    fin = ((cat.state.get("redox") or {}).get("faraday") or {}) if isinstance(cat.state.get("redox"), dict) else {}
    if fin.get("Q") in (None, "") and fin.get("I") not in (None, "") and fin.get("t") not in (None, ""):
        cat.add("fa-Q", cat.tr("Ladung $Q$", "Charge $Q$"), fa["Q"], "C", gf, "Q", r"Q = I\,t", E(r"<I> \cdot <t>", I=float(fin["I"]), t=float(fin["t"])), digits=5)
    else:
        cat.add("fa-Q", cat.tr("Ladung $Q$", "Charge $Q$"), fa["Q"], "C", gf, "Q", digits=5, kind="input")
    fw = {"Q": (fa["Q"], 6), "F": (F, 7), "n": (nE, 4), "eta": (fa.get("eta"), 4)}
    cat.add("fa-ne", r"$n(\mathrm{e^-})$", fa.get("n_e"), "mol", gf, r"n(\mathrm{e^-})", r"n(\mathrm{e^-}) = \frac{Q}{F}", E(r"\frac{<Q>}{<F>}", **fw))
    cat.add("fa-xi", r"$\xi$", fa.get("xi"), "mol", gf, r"\xi", r"\xi = \eta\,\frac{Q}{n F}", E(r"<eta> \cdot \frac{<Q>}{<n> \cdot <F>}", **fw))
    cat.add("fa-xi0", r"$\xi_0$ ($\eta = 1$)", fa.get("xi0"), "mol", gf, r"\xi_0", r"\xi_0 = \frac{Q}{n F}", E(r"\frac{<Q>}{<n> \cdot <F>}", **fw))
    if fa.get("eta") is not None:
        cat.add("fa-eta", cat.tr(r"Stromausbeute $\eta$", r"Current efficiency $\eta$"), 100 * fa["eta"], "%", gf, r"\eta", digits=4, kind="input")
    coefs, cards = eqr.get("coefs") or [], eqr.get("cards") or []
    for w in (fa.get("rows") or [])[:MAX_ITEMS]:
        t = _lab(w.get("species"))
        b = f"fa-{w['i'] + 1}"
        nu_t = _coef(coefs[w["i"]]) if w["i"] < len(coefs) else None
        M_ = _try(lambda: cards[w["i"]].get("M") if w["i"] < len(cards) else None)
        cat.add(f"{b}-n", "$n$ " + t, w.get("n_mol"), "mol", gf, "n", r"n = \nu\,\xi", E(r"<nu> \cdot <x>", nu=nu_t, x=fa.get("xi")))
        cat.add(f"{b}-m", "$m$ " + t, w.get("m_g"), "g", gf, "m", r"m = \nu\,\xi\,M", E(r"<nu> \cdot <x> \cdot <M>", nu=nu_t, x=fa.get("xi"), M=(M_, 6)))
        cat.add(f"{b}-m0", "$m_0$ " + t, w.get("m0_g"), "g", gf, "m_0", r"m_0 = \nu\,\xi_0\,M", E(r"<nu> \cdot <x> \cdot <M>", nu=nu_t, x=fa.get("xi0"), M=(M_, 6)))
        cat.add(f"{b}-mist", cat.tr("$m$ gemessen ", "$m$ measured ") + t, w.get("m_actual_g"), "g", gf, r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}", kind="measured")
        if w.get("yield") is not None:
            mi = r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}"
            cat.desc(f"Y-el{w['i']}", gf, r"Y", "Y = \\frac{" + mi + "}{m_0} " + PCT,
                     E(r"\frac{<a>}{<b>} " + PCT, a=w.get("m_actual_g"), b=w.get("m0_g")), 100 * w["yield"], "%")


# ----------------------------------------------------------------------------- equilibrium, pH, titration
def _num(v):
    """A number as the page sends it (decimal comma allowed), None when it is not one."""
    if v in (None, ""):
        return None
    if isinstance(v, str):
        v = v.replace(",", ".").strip()
    return number(v)


def _equilibrium(cat, r, used):
    g = cat.g("gg")
    rows = r.get("rows") or []
    nus = {}
    try:
        eq_ = C.parse_equation(str(r.get("equation") or ""))
        coefs = C.balance(eq_).get("coefs") or []
        nus = {i: float(Fraction(str(c))) * eq_.terms[i].side for i, c in enumerate(coefs)}
    except _ERR:
        pass
    xi, lnK, T = r.get("xi"), r.get("lnK"), r.get("T")
    wxi = r"\sum_i \nu_i \ln a_i(\xi) = " + cat.n(lnK, 5) + r",\quad \xi = " + cat.n(xi, 5) if number(xi) is not None and number(lnK) is not None else ""
    cat.desc(_take(used, "gleichgewicht-xi"), g, r"\xi", r"\sum_i \nu_i \ln a_i(\xi) = \ln K", wxi, xi, "mol")
    cat.desc(_take(used, "gleichgewicht-lgk"), g, r"\lg K", r"\lg K = \frac{\ln K}{\ln 10}", E(r"\frac{<k>}{\ln 10}", k=lnK), r.get("lgK"), "")
    cat.add("gg-lnK", r"$\ln K$", r.get("lnK"), "", g, r"\ln K", r"\ln K = -\frac{\Delta_{\mathrm{r}}G^\circ(T) \cdot 1000}{R\,T}",
            E(r"-\frac{\Delta_{\mathrm{r}}G^\circ(T) \cdot 1000}{<R> \cdot <T>}", R=(C.R_GAS, 7), T=(T, 5)), digits=5)
    cat.add("gg-T", cat.tr("Temperatur $T$", "Temperature $T$"), r.get("T"), "K", g, "T", digits=5, kind="input")
    cat.add("gg-p", cat.tr("Druck $p$", "Pressure $p$"), r.get("p_bar"), "bar", g, "p", digits=5, kind="input")
    cat.add("gg-V", cat.tr("Volumen $V$", "Volume $V$"), r.get("V_L"), "L", g, "V", digits=5, kind="input")
    if r.get("conversion") is not None:
        lim = _try(lambda: [x["n0"] / abs(nus[x["i"]]) for x in rows if nus.get(x.get("i"), 0) < 0 and x.get("n0", 0) > 0], [])
        cat.add("gg-umsatzgrad", cat.tr("Umsatzgrad", "Conversion"), 100 * r["conversion"], "%", g, "X",
                r"X = \frac{\xi}{\min_i \left(n_{0,i}/\left|\nu_i\right|\right)} " + PCT,
                E(r"\frac{<x>}{<m>} " + PCT, x=xi, m=min(lim) if lim else None), digits=4)
    gas = sum(x["n"] for x in rows if x.get("phase") == "g")
    for k, x in enumerate((r.get("rows") or [])[:MAX_ITEMS], 1):
        t = _m(x.get("tex")) or _txt(str(x.get("name")))
        cat.add(f"gg-{k}-n0", "$n_0$ " + t, x.get("n0"), "mol", g, "n_0", kind="input")
        cat.add(f"gg-{k}-n", "$n$ " + t, x.get("n"), "mol", g, "n", r"n_i = n_{0,i} + \nu_i\,\xi",
                E(r"<a> + <nu> \cdot <x>", a=x.get("n0"), nu=(_try(lambda: nus.get(x.get("i"))), 4), x=xi), digits=5)
        cat.add(f"gg-{k}-x", "$x$ " + t, x.get("x"), "", g, "x", r"x_i = \frac{n_i}{\sum_{j\,(\mathrm{g})} n_j}",
                E(r"\frac{<a>}{<b>}", a=x.get("n"), b=gas))
        cat.add(f"gg-{k}-c", "$c$ " + t, x.get("c"), "mol/L", g, "c", r"c_i = \frac{n_i}{V}", E(r"\frac{<a>}{<b>}", a=x.get("n"), b=r.get("V_L")))
        cat.add(f"gg-{k}-p", "$p_i$ " + t, x.get("p_bar"), "bar", g, "p_i", r"p_i = x_i\,p", E(r"<a> \cdot <b>", a=x.get("x"), b=r.get("p_bar")))


@_quiet(("", ""))
def _gamma_h(cat, a):
    """lg gamma of H+ as labcalc.activity computes it at the final ionic strength."""
    m, I, T = a.get("model"), number(a.get("I")), number(a.get("T_C"))
    if m not in ("davies", "edh") or I is None or T is None:
        return "", ""
    A_, B_ = ACT.dh_constants(T)
    if m == "davies":
        return (r"\gamma(\mathrm{H^+}) = 10^{-A\left(\frac{\sqrt{I}}{1 + \sqrt{I}} - 0{,}3\,I\right)}".replace("{,}", "{,}" if cat.de else "."),
                E(r"10^{-<A> \left(\frac{\sqrt{<I>}}{1 + \sqrt{<I>}} - <c> \cdot <I>\right)}", A=A_, I=I, c=(0.3, 2)))
    return (r"\gamma(\mathrm{H^+}) = 10^{-\frac{A\sqrt{I}}{1 + B\,a\sqrt{I}}}",
            E(r"10^{-\frac{<A> \sqrt{<I>}}{1 + <B> \cdot <s> \cdot \sqrt{<I>}}}", A=A_, B=B_, I=I, s=ACT.SIZE_H / 100))


def _ph(cat, ph):
    g, gs = cat.g("ph"), cat.g("phs")
    cat.desc("ph", g, r"\mathrm{pH}", r"\mathrm{pH} = -\lg c(\mathrm{H^+})", E(r"-\lg <H>", H=ph.get("H")), ph.get("pH"), "")
    cat.add("ph-poh", "pOH", ph.get("pOH"), "", g, r"\mathrm{pOH}", r"\mathrm{pOH} = \mathrm{p}K_{\mathrm{w}} - \mathrm{pH}",
            E(r"<a> - <b>", a=ph.get("pKw"), b=ph.get("pH")), digits=4)
    cat.add("ph-pkw", r"p$K_\mathrm{w}$", ph.get("pKw"), "", g, r"\mathrm{p}K_{\mathrm{w}}", digits=4, kind="literature")
    cat.add("ph-neutral", cat.tr("Neutralpunkt", "Neutral point"), ph.get("pH_neutral"), "", g, r"\mathrm{pH}_{\mathrm{n}}",
            r"\mathrm{pH}_{\mathrm{n}} = \frac{\mathrm{p}K_{\mathrm{w}}}{2}", E(r"\frac{<a>}{2}", a=ph.get("pKw")), digits=4)
    cat.add("ph-h", r"$c(\mathrm{H^+})$", ph.get("H"), "mol/L", g, r"c(\mathrm{H^+})", r"c(\mathrm{H^+}) = 10^{-\mathrm{pH}}",
            E(r"10^{-<a>}", a=ph.get("pH")), digits=4)
    cat.add("ph-oh", r"$c(\mathrm{OH^-})$", ph.get("OH"), "mol/L", g, r"c(\mathrm{OH^-})", r"c(\mathrm{OH^-}) = 10^{-\mathrm{pOH}}",
            E(r"10^{-<a>}", a=ph.get("pOH")), digits=4)
    i_w = lambda v: E(r"\frac{1}{2} \cdot <s>", s=2 * v) if number(v) is not None else ""            # noqa: E731
    cat.add("ph-i", cat.tr("Ionenstärke $I$", "Ionic strength $I$"), ph.get("I"), "mol/L", g, "I", r"I = \frac{1}{2}\sum_i c_i z_i^2", i_w(ph.get("I")), digits=4)
    a = ph.get("activity")
    if a:
        gam = number(a.get("gamma_H"))
        cH = 10 ** -a["pH"] / gam if gam and number(a.get("pH")) is not None else None
        cat.desc("pH-akt" if cat.de else "pH-act", g, r"\mathrm{pH}", r"\mathrm{pH} = -\lg a(\mathrm{H^+}) = -\lg\left(\gamma(\mathrm{H^+})\,c(\mathrm{H^+})\right)",
                 E(r"-\lg\left(<g> \cdot <c>\right)", g=gam, c=cH), a.get("pH"), "")
        cat.add("ph-ideal", cat.tr("pH (ideal)", "pH (ideal)"), a.get("pH_ideal"), "", g, r"\mathrm{pH}_{\mathrm{id}}",
                r"\mathrm{pH}_{\mathrm{id}} = -\lg c(\mathrm{H^+})", E(r"-\lg <H>", H=10 ** -a["pH_ideal"] if number(a.get("pH_ideal")) is not None else None), digits=4)
        cat.add("ph-dph", r"$\Delta$pH", a.get("dpH"), "", g, r"\Delta\mathrm{pH}", r"\Delta\mathrm{pH} = \mathrm{pH} - \mathrm{pH}_{\mathrm{id}}",
                E(r"<a> - <b>", a=a.get("pH"), b=a.get("pH_ideal")), digits=3)
        ge, gw = _gamma_h(cat, a)
        cat.add("ph-gamma", r"$\gamma(\mathrm{H^+})$", a.get("gamma_H"), "", g, r"\gamma(\mathrm{H^+})", ge, gw, digits=4)
        cat.add("ph-i-akt", cat.tr("Ionenstärke $I$ (Aktivität)", "Ionic strength $I$ (activity)"), a.get("I"), "mol/L", g, "I",
                r"I = \frac{1}{2}\sum_i c_i z_i^2", i_w(a.get("I")), digits=4)
    count = 0
    for s in ph.get("species") or []:
        for f_ in sorted(s.get("forms") or [], key=lambda x: -x["j"]):
            count += 1
            if count > MAX_ITEMS:
                return
            j, q = f_["j"], f_["charge"]
            lab = ("H" + (f"_{{{j}}}" if j > 1 else "") if j else "") + "A" + (f"^{{{abs(q) if abs(q) > 1 else ''}{'+' if q > 0 else '-'}}}" if q else "")
            head = _txt(str(s.get("component"))) + r", $\mathrm{" + lab + "}$"
            cat.add(f"ph-sp{count}-alpha", cat.tr("Anteil ", "Fraction ") + head, 100 * f_["alpha"], "%", gs, r"\alpha_j",
                    r"\alpha_j = \frac{c_j}{c_{\mathrm{ges}}} " .replace("ges", cat.tr("ges", "tot")) + PCT,
                    E(r"\frac{<a>}{<b>} " + PCT, a=f_.get("c"), b=s.get("c")), digits=3)
            cat.add(f"ph-sp{count}-c", "$c$ " + head, f_.get("c"), "mol/L", gs, "c_j",
                    r"c_j = \alpha_j\,c_{\mathrm{ges}}".replace("ges", cat.tr("ges", "tot")), E(r"<a> \cdot <b>", a=f_.get("alpha"), b=s.get("c")), digits=3)


_S_PH = r"s_{\mathrm{pH}} = \sqrt{\frac{\sum_i w_i\left(\mathrm{pH}_{i,\mathrm{ber}} - \mathrm{pH}_{i,\mathrm{mess}}\right)^2}{\sum_i w_i}}"


def _misfit_terms(u, c=None):
    """(weight, deviation) of the key readings in the fit (labcalc.titration_unknown._misfit); empty for a measured series."""
    if u.get("series") or not c:
        return []
    t = []
    if c.get("d_pH0") is not None and u.get("pH0") is not None:
        t.append((1.0, c["d_pH0"]))
    for d in c.get("d_pHeq") or []:
        if d is not None:
            t.append((1.0, d))
    if c.get("d_pHf") is not None and u.get("pHf") is not None and not u.get("Vf_derived"):
        t.append((0.5, c["d_pHf"]))
    return t


@_quiet("")
def _misfit_work(cat, u, c):
    t = _misfit_terms(u, c)
    if not t:
        return ""
    w = sum(a for a, _ in t)
    head = " + ".join(cat.n(a, 2) + r" \cdot " + _sq(cat, d, 3) for a, d in t)
    return E(r"\sqrt{\frac{" + head + r"}{<w>}}", w=(w, 2))


@_quiet(None)
def _key_weight(u):
    """The sum of the weights of the key readings, or None for a measured series."""
    if u.get("series"):
        return None
    w = (1.0 if u.get("pH0") is not None else 0.0) + sum(1.0 for x in u.get("pH_turn") or [] if x is not None)
    if u.get("pHf") is not None and not u.get("Vf_derived"):
        w += 0.5
    return w or None


def _titration(cat, ti):
    g = cat.g("ti")
    u = ti.get("unknown") if isinstance(ti.get("unknown"), dict) else None
    role = (u or {}).get("role")
    cat.add("ti-V0", cat.tr("Vorlage $V_0$", "Sample $V_0$"), ti.get("V0"), "mL", g, "V_0", digits=4, kind="input")
    if u and role != "titrant":
        vt = (u.get("V_turn") or [None])[0]
        cat.add("ti-c", cat.tr("Konzentration Titrant", "Titrant concentration"), ti.get("c_t"), "mol/L", g, r"c_{\mathrm{t}}",
                r"c_{\mathrm{t}} = \frac{n_{\mathrm{eq}}}{V_{\mathrm{eq}}}", E(r"\frac{<n>}{<V>}", n=u.get("n_eq"), V=vt), digits=4)
    else:
        cat.add("ti-c", cat.tr("Konzentration Titrant", "Titrant concentration"), ti.get("c_t"), "mol/L", g, r"c_{\mathrm{t}}", digits=4, kind="input")
    typed = bool(u) and not u.get("turn_auto")
    for k, e in enumerate(ti.get("equivalence") or [], 1):
        if typed:
            cat.desc(f"V-eq{k}", g, r"V_{\mathrm{eq}}", num=e.get("V"), unit="mL", kind="input")
        else:
            cat.desc(f"V-eq{k}", g, r"V_{\mathrm{eq}}", r"V_{\mathrm{eq}} = \arg\max_V \left|\frac{\mathrm{d\,pH}}{\mathrm{d}V}\right|", "", e.get("V"), "mL")
        cat.add(f"ti-eq{k}-pH", cat.tr(f"pH am Äquivalenzpunkt {k}", f"pH at equivalence point {k}"), e.get("pH"), "", g, r"\mathrm{pH}_{\mathrm{eq}}",
                r"\mathrm{pH}_{\mathrm{eq}} = \mathrm{pH}(V_{\mathrm{eq}})", E(r"\mathrm{pH}(<V>)", V=e.get("V")), digits=4)
        for j, x in enumerate((e.get("indicators") or [])[:MAX_ITEMS], 1):
            name = _txt(str(x.get("name") if cat.de else x.get("name_en")))
            b = f"ti-eq{k}-ind{j}"
            cat.add(f"{b}-lo", f"{name}: " + cat.tr("Umschlag von", "transition from"), x.get("low"), "", g, r"\mathrm{pH}_{\mathrm{u}}", digits=3, kind="literature")
            cat.add(f"{b}-hi", f"{name}: " + cat.tr("Umschlag bis", "transition to"), x.get("high"), "", g, r"\mathrm{pH}_{\mathrm{o}}", digits=3, kind="literature")
            cat.add(f"{b}-fehler", f"{name}: " + cat.tr("Titrierfehler", "titration error"), x.get("error_pct"), "%", g, r"e_{\mathrm{T}}",
                    r"e_{\mathrm{T}} = \frac{V_{\mathrm{m}} - V_{\mathrm{eq}}}{V_{\mathrm{eq}}} " + PCT,
                    E(r"\frac{V_{\mathrm{m}} - <V>}{<V>} " + PCT, V=e.get("V")), digits=3)
    pts = ti.get("points") or []
    stats(cat, "ti-kurve", "pH", cat.g("ti", cat.tr("Kurve", "curve")), [p[0] for p in pts], [p[1] for p in pts],
          r"\mathrm{pH}", "V")
    _ti_compare(cat, ti.get("compare"))
    _ti_measured(cat, ti.get("measured"))
    kn = ti.get("known") if isinstance(ti.get("known"), dict) else None
    if kn and kn.get("unknown"):                          # unknown sample, indicator end points only
        gk = cat.g("ti", cat.tr("unbekannte Probe, Endpunkte", "unknown sample, end points"))
        e = kn.get("ends") or {}
        for j, (V, n) in enumerate(zip(e.get("V") or [], e.get("n") or []), 1):
            if j > MAX_ITEMS:
                break
            cat.add(f"ti-ep{j}-n", cat.tr(f"Äquivalente, Versuch {j}", f"Equivalents, run {j}"), n, "mmol", gk, r"n_{\mathrm{eq}}",
                    r"n_{\mathrm{eq}} = c_{\mathrm{t}}\,V", E(r"<c> \cdot <V>", c=ti.get("c_t"), V=V), digits=4)
        rep_stats(cat, "ti-ep-n", cat.tr("Äquivalente", "Equivalents"), e.get("n"), "mmol", r"n", gk)
        cat.add("ti-ep-c", cat.tr("Äquivalentkonzentration der Unbekannten", "Equivalent concentration of the unknown"), kn.get("c"), "mol/L", gk,
                r"c_{\mathrm{eq}}", r"c_{\mathrm{eq}} = \frac{\bar n}{V_0}", E(r"\frac{<n>}{<V>}", n=(e.get("n_stats") or {}).get("mean"), V=ti.get("V0")), digits=4)
        if kn.get("c_orig") is not None:
            cat.add("ti-ep-c-orig", cat.tr("Konzentration vor der Verdünnung", "Concentration before dilution"), kn["c_orig"], "mol/L", gk, r"c_0", r"c_0 = c_{\mathrm{eq}}\,\frac{V_0}{V_{\mathrm{P}}}", E(r"<c> \cdot \frac{<V>}{<Va>}", c=(kn.get("c"), 5), V=kn.get("V0"), Va=kn.get("Va")), digits=4)
    elif kn:                                              # known substance, unknown concentration
        gk = cat.g("ti", cat.tr("Probe bekannter Stoff", "sample of known substance"))
        # the charge balance solved for c at one point (V, pH); g_s, g_t: charge per mole of sample and titrant at that pH
        bal = r"c = \frac{1}{g_{\mathrm{s}}}\left(D + \frac{V}{V_0}\left(D - c_{\mathrm{t}}\,g_{\mathrm{t}}\right)\right),\quad D = [\mathrm{H^+}] - [\mathrm{OH^-}]"
        lsq = r"c = \arg\min_c \sum_i w_i\left(V_i - V(\mathrm{pH}_i, c)\right)^2"
        series = {"reihen": [x.get("c") for x in kn.get("runs") or [] if x.get("c") is not None], "endpunkte": (kn.get("ends") or {}).get("c") or []}
        src = next((xs for xs in series.values() if len(xs) > 1 and kn.get("c") is not None and abs(sum(xs) / len(xs) - kn["c"]) <= 1e-9 * abs(kn["c"])), None)
        cat.add("ti-probe-c", cat.tr("Konzentration der Probe", "Sample concentration"), kn.get("c"), "mol/L", gk, "c",
                r"c = \bar c = \frac{1}{n}\sum_i c_i" if src else lsq if kn.get("method") == "fit" else bal, E(r"\frac{<s>}{<n>}", s=(sum(src), 6), n=len(src)) if src else "", digits=4)
        for j, (V, c) in enumerate(zip((kn.get("ends") or {}).get("V") or [], series["endpunkte"]), 1):
            if j <= MAX_ITEMS:
                cat.add(f"ti-probe-ep{j}-c", cat.tr(f"Konzentration aus Endvolumen {j}", f"Concentration from end volume {j}"), c, "mol/L", gk, f"c_{{{j}}}", bal.replace("c = ", "c_i = ", 1).replace("{V}", "{V_i}"), digits=4)
        if kn.get("u_c") and not kn.get("runs"):
            cat.add("ti-probe-u", cat.tr("Standardunsicherheit", "Standard uncertainty"), kn["u_c"], "mol/L", gk, r"u(c)", digits=2)
        ft = kn.get("fit") or {}
        if ft:
            cat.add("ti-probe-c-fit", cat.tr("Konzentration aus der Kurve", "Concentration from the curve"), ft.get("c"), "mol/L", gk, r"c_{\mathrm{fit}}", lsq.replace("c =", r"c_{\mathrm{fit}} =", 1), digits=4)
            cat.add("ti-probe-u-fit", cat.tr("Standardunsicherheit (Anpassung)", "Standard uncertainty (fit)"), ft.get("u_c"), "mol/L", gk, r"u(c)", digits=2)
        for j, t in enumerate(kn.get("turns") or [], 1):
            cat.add(f"ti-probe-c-wp{j}", cat.tr(f"Konzentration aus Wendepunkt {j} (ÄP {t['k']})", f"Concentration from turning point {j} (EP {t['k']})"),
                    t.get("c"), "mol/L", gk, r"c_{\mathrm{WP}}", bal.replace("c =", r"c_{\mathrm{WP}} =", 1), digits=4)
        for key, st in (("reihen", kn.get("runs_stats")), ("endpunkte", (kn.get("ends") or {}).get("stats"))):
            xs = series[key]
            if st and st.get("s") is not None:
                n, m_, s_ = len(xs), st["mean"], st["s"]
                cat.add(f"ti-probe-{key}-mittel", cat.tr(f"Mittelwert ({key})", f"Mean ({'runs' if key == 'reihen' else 'end points'})"), m_, "mol/L", gk, r"\bar c",
                        r"\bar c = \frac{1}{n}\sum_{i=1}^{n} c_i", E(r"\frac{<s>}{<n>}", s=(sum(xs), 6), n=n), digits=4)
                cat.add(f"ti-probe-{key}-s", cat.tr("Standardabweichung", "Standard deviation"), s_, "mol/L", gk, "s", r"s = \sqrt{\frac{\sum_i \left(c_i - \bar c\right)^2}{n - 1}}",
                        E(r"\sqrt{\frac{<q>}{<m>}}", q=(sum((x - m_) ** 2 for x in xs), 4), m=n - 1), digits=2)
                from labcalc.stats import t_crit
                cat.add(f"ti-probe-{key}-ki95", cat.tr("95-%-Vertrauensbereich (±)", "95 % confidence interval (±)"), st["ci95"], "mol/L", gk, r"\Delta c",
                        r"\Delta c = t_{%s;\,n-1}\,\frac{s}{\sqrt{n}}" % ("0{,}95" if cat.de else "0.95"), E(r"<t> \cdot \frac{<s>}{\sqrt{<n>}}", t=(t_crit(0.95, n - 1), 4), s=(s_, 4), n=n), digits=2)
                outlier_values(cat, f"ti-probe-{key}", "$c$", xs, "c", gk)
        if kn.get("c_orig") is not None:
            cat.add("ti-probe-c-orig", cat.tr("Konzentration vor der Verdünnung", "Concentration before dilution"), kn["c_orig"], "mol/L", gk, r"c_0", r"c_0 = c\,\frac{V_0}{V_{\mathrm{P}}}", E(r"<c> \cdot \frac{<V>}{<Va>}", c=(kn.get("c"), 5), V=kn.get("V0"), Va=kn.get("Va")), digits=4)
        for p in kn.get("pka_meas") or []:
            if p.get("pKa") is not None:
                cat.add(f"ti-probe-pka{p['step']}", cat.tr(f"pKa Stufe {p['step']} (Messkurve)", f"pKa step {p['step']} (measured curve)"), p["pKa"], "", gk,
                        rf"\mathrm{{p}}K_{{\mathrm{{a}},{p['step']}}}", r"\mathrm{median}_i\;\mathrm{p}K_{\mathrm{a}}(V_i, \mathrm{pH}_i, c)", digits=3)
                if p.get("pKb") is not None:
                    cat.add(f"ti-probe-pkb{p['step']}", cat.tr(f"pKb Stufe {p['step']}", f"pKb step {p['step']}"), p["pKb"], "", gk,
                            rf"\mathrm{{p}}K_{{\mathrm{{b}},{p['step']}}}", r"\mathrm{p}K_{\mathrm{b}} = \mathrm{p}K_{\mathrm{w}} - \mathrm{p}K_{\mathrm{a}}", digits=3)
        for p in kn.get("pka_stats") or []:
            if p.get("n", 0) > 1:
                cat.add(f"ti-probe-pka{p['step']}-mittel", cat.tr(f"pKa Stufe {p['step']}, Mittel der Reihen", f"pKa step {p['step']}, mean of runs"), p["mean"], "", gk,
                        rf"\overline{{\mathrm{{p}}K_{{\mathrm{{a}},{p['step']}}}}}", digits=3)
    if not u:
        return
    _ti_replicates(cat, ti.get("replicates"), u, ti.get("V0"))
    gu = cat.g("ti", cat.tr("unbekannte Probe", "unknown sample"))
    ck, zk, vt = u.get("c_known"), u.get("z_known"), (u.get("V_turn") or [None])[0]
    if role == "titrant":
        en, wn = r"n_{\mathrm{eq}} = c\,z\,V_{\mathrm{eq}}", E(r"<c> \cdot <z> \cdot <V>", c=ck, z=zk, V=vt)
        ec, wc = r"c_{\mathrm{eq}} = \frac{n_{\mathrm{eq}}}{V_0}", E(r"\frac{<n>}{<V>}", n=u.get("n_eq"), V=ti.get("V0"))
    else:
        en, wn = r"n_{\mathrm{eq}} = c\,z\,V_0", E(r"<c> \cdot <z> \cdot <V>", c=ck, z=zk, V=ti.get("V0"))
        ec, wc = r"c_{\mathrm{eq}} = \frac{n_{\mathrm{eq}}}{V_{\mathrm{eq}}}", E(r"\frac{<n>}{<V>}", n=u.get("n_eq"), V=vt)
    cat.add("ti-u-n", cat.tr("Äquivalente am Wendepunkt", "Equivalents at the turning point"), u.get("n_eq"), "mmol", gu, r"n_{\mathrm{eq}}", en, wn, digits=4)
    cat.add("ti-u-c", cat.tr("Äquivalentkonzentration der Unbekannten", "Equivalent concentration of the unknown"), u.get("c_eq"), "mol/L", gu,
            r"c_{\mathrm{eq}}", ec, wc, digits=4)
    for k, x in enumerate(u.get("pKa_fit") or [], 1):
        cat.add(f"ti-u-pka{k}", cat.tr(f"angepasster pKa, Stufe {k}", f"fitted pKa, step {k}"), x, "", gu, rf"\mathrm{{p}}K_{{\mathrm{{a}},{k}}}",
                rf"\mathrm{{p}}K_{{\mathrm{{a}},{k}}} = \arg\min_{{\mathrm{{p}}K}} s_{{\mathrm{{pH}}}}", digits=3)
    w_ = _key_weight(u)
    cat.add("ti-u-rms", cat.tr("Abweichung der Anpassung (pH)", "Deviation of the fit (pH)"), u.get("fit_rms"), "", gu, r"s_{\mathrm{pH}}", _S_PH,
            E(r"\sqrt{\frac{\sum_i w_i d_i^2}{<w>}}", w=(w_, 2)) if w_ else "", digits=3)
    for r in (u.get("candidates") or [])[:MAX_ITEMS]:            # every row of the candidate table on the page
        name = _txt(str(r.get("name")))
        cat.add(f"ti-u-k{r['rank']}-rms", cat.tr(f"Kandidat {r['rank']}", f"Candidate {r['rank']}") + f" ({name}): " + cat.tr("Abweichung", "deviation"),
                r.get("rms"), "", gu, r"s_{\mathrm{pH}}", _S_PH, _misfit_work(cat, u, r), digits=3)
        cat.add(f"ti-u-k{r['rank']}-c", cat.tr(f"Kandidat {r['rank']}", f"Candidate {r['rank']}") + f" ({name}): $c$", r.get("c"), "mol/L", gu, "c",
                r"c = \frac{c_{\mathrm{eq}}}{k}", E(r"\frac{<c>}{<k>}", c=u.get("c_eq"), k=r.get("k")), digits=4)


def rep_stats(cat, base, head, xs, unit, sym, group, digits=4):
    """Mean, s (n − 1), relative s and the half width of the 95 % confidence interval of replicate values, each with its
    equation (labcalc.titration_runs.summary computes the same)."""
    X = [x for x in (number(v) for v in xs or []) if x is not None]
    n = len(X)
    if not n:
        return
    mean = sum(X) / n
    cat.add(f"{base}-mittel", f"{head}: " + cat.tr("Mittelwert", "mean"), mean, unit, group, rf"\bar{{{sym}}}",
            rf"\bar{{{sym}}} = \frac{{1}}{{n}}\sum_{{i=1}}^{{n}} {sym}_i", E(r"\frac{<s>}{<n>}", s=(sum(X), digits + 2), n=n), digits)
    if n < 2:
        return
    q = sum((x - mean) ** 2 for x in X)
    s = math.sqrt(q / (n - 1))
    cat.add(f"{base}-s", f"{head}: " + cat.tr("Standardabweichung", "standard deviation"), s, unit, group, rf"s_{{{sym}}}",
            rf"s_{{{sym}}} = \sqrt{{\frac{{\sum_i \left({sym}_i - \bar{{{sym}}}\right)^2}}{{n - 1}}}}", E(r"\sqrt{\frac{<q>}{<m>}}", q=(q, 4), m=n - 1), digits)
    if mean:
        cat.add(f"{base}-rsd", f"{head}: " + cat.tr("relative Standardabweichung", "relative standard deviation"), 100 * s / abs(mean), "%", group,
                rf"s_{{\mathrm{{r}}}}", rf"s_{{\mathrm{{r}}}} = \frac{{s_{{{sym}}}}}{{\left|\bar{{{sym}}}\right|}} " + PCT,
                E(r"\frac{<s>}{<m>} " + PCT, s=(s, digits), m=(abs(mean), digits + 1)), 3)
    from labcalc.stats import t_crit
    t = t_crit(0.95, n - 1)
    cat.add(f"{base}-ki", f"{head}: " + cat.tr("Vertrauensbereich 95 % (±)", "95 % confidence interval (±)"), t * s / math.sqrt(n), unit, group,
            rf"\Delta\bar{{{sym}}}", rf"\Delta\bar{{{sym}}} = t_{{0{{,}}95;\,n-1}}\,\frac{{s_{{{sym}}}}}{{\sqrt{{n}}}}".replace("{,}", "{,}" if cat.de else "."),
            E(r"<t> \cdot \frac{<s>}{\sqrt{<n>}}", t=(t, 4), s=(s, digits), n=n), digits)
    outlier_values(cat, base, head, X, sym, group)


def outlier_values(cat, base, head, xs, sym, group):
    """Grubbs' and Dixon's test of replicate values (labcalc.stats.outliers): test value and critical value, each with its equation."""
    from labcalc import stats as ST
    X = [x for x in (number(v) for v in xs or []) if x is not None]
    ot = ST.outliers(X)
    head = head + ": " if head else ""
    crit = "krit" if cat.de else "crit"
    if ot["grubbs"]:
        o, mean = ot["grubbs"], sum(X) / len(X)
        s = math.sqrt(sum((x - mean) ** 2 for x in X) / (len(X) - 1))
        cat.add(f"{base}-grubbs", head + cat.tr("Grubbs-Test", "Grubbs' test") + " $G$", o["G"], "", group, "G", rf"G = \frac{{\max_i \left|{sym}_i - \bar{{{sym}}}\right|}}{{s}}",
                E(r"\frac{\left|<x> - <m>\right|}{<s>}", x=(X[o["i"]], 6), m=(mean, 6), s=(s, 4)), 4)
        cat.add(f"{base}-grubbs-krit", head + cat.tr("Grubbs-Test, kritischer Wert (95 %)", "Grubbs' test, critical value (95 %)"), o["crit"], "", group, rf"G_{{\mathrm{{{crit}}}}}",
                rf"G_{{\mathrm{{{crit}}}}} = \frac{{n - 1}}{{\sqrt{{n}}}}\sqrt{{\frac{{t^2}}{{n - 2 + t^2}}}}", digits=4)
    if ot["dixon"]:
        o, ys = ot["dixon"], sorted(X)
        gap = ys[1] - ys[0] if X[o["i"]] == ys[0] else ys[-1] - ys[-2]
        cat.add(f"{base}-dixon", head + cat.tr("Dixon-Test", "Dixon's test") + " $Q$", o["Q"], "", group, "Q", rf"Q = \frac{{\left|{sym}_1 - {sym}_2\right|}}{{{sym}_{{\max}} - {sym}_{{\min}}}}",
                E(r"\frac{<a>}{<b>}", a=(gap, 4), b=(ys[-1] - ys[0], 4)), 4)
        cat.add(f"{base}-dixon-krit", head + cat.tr("Dixon-Test, kritischer Wert (95 %)", "Dixon's test, critical value (95 %)"), o["crit"], "", group, rf"Q_{{\mathrm{{{crit}}}}}", digits=3, kind="literature")


def _ti_replicates(cat, rep, u, V0):
    """Replicate runs of an unknown sample: the values of each run and their statistics."""
    if not isinstance(rep, dict) or not rep.get("runs"):
        return
    g = cat.g("ti", cat.tr("Wiederholungen", "replicates"))
    titrant, ck, zk = u.get("role") == "titrant", u.get("c_known"), u.get("z_known")
    runs = [r for r in rep["runs"] if not r.get("error")][:MAX_ITEMS]
    for k, r in enumerate(rep["runs"][:MAX_ITEMS], 1):
        if r.get("error"):
            continue
        nm = _txt(str(r.get("name")))
        for j, V in enumerate(r.get("V_turn") or [], 1):
            cat.add(f"ti-r{k}-V{j}", f"{nm}: " + cat.tr(f"Wendepunkt {j}", f"turning point {j}"), V, "mL", g, r"V_{\mathrm{eq}}",
                    r"V_{\mathrm{eq}} = \arg\max_V \left|\frac{\mathrm{d\,pH}}{\mathrm{d}V}\right|", digits=4)
        if r.get("matched"):
            vt = (r.get("V_turn") or [None])[0]
            if titrant:
                en, wn = r"n_{\mathrm{eq}} = c\,z\,V_{\mathrm{eq}}", E(r"<c> \cdot <z> \cdot <V>", c=ck, z=zk, V=vt)
                ec, wc = r"c_{\mathrm{eq}} = \frac{n_{\mathrm{eq}}}{V_0}", E(r"\frac{<n>}{<V>}", n=r.get("n_eq"), V=V0)
            else:
                en, wn = r"n_{\mathrm{eq}} = c\,z\,V_0", E(r"<c> \cdot <z> \cdot <V>", c=ck, z=zk, V=V0)
                ec, wc = r"c_{\mathrm{eq}} = \frac{n_{\mathrm{eq}}}{V_{\mathrm{eq}}}", E(r"\frac{<n>}{<V>}", n=r.get("n_eq"), V=vt)
            cat.add(f"ti-r{k}-c", f"{nm}: $c_{{\\mathrm{{eq}}}}$", r.get("c_eq"), "mol/L", g, r"c_{\mathrm{eq}}", ec, wc, digits=4)
            cat.add(f"ti-r{k}-n", f"{nm}: $n_{{\\mathrm{{eq}}}}$", r.get("n_eq"), "mmol", g, r"n_{\mathrm{eq}}", en, wn, digits=4)
            for j, x in enumerate(r.get("pKa_fit") or [], 1):
                cat.add(f"ti-r{k}-pka{j}", f"{nm}: " + cat.tr(f"angepasster pKa, Stufe {j}", f"fitted pKa, step {j}"), x, "", g,
                        rf"\mathrm{{p}}K_{{\mathrm{{a}},{j}}}", rf"\mathrm{{p}}K_{{\mathrm{{a}},{j}}} = \arg\min_{{\mathrm{{p}}K}} s_{{\mathrm{{pH}}}}", digits=3)
    whole = [r for r in runs if r.get("matched")]
    for j in range(rep.get("steps") or 0):
        rep_stats(cat, f"ti-r-V{j + 1}", cat.tr(f"Wendepunkt {j + 1}", f"Turning point {j + 1}"),
                  [r["V_turn"][j] for r in runs if j < len(r.get("V_turn") or [])], "mL", r"V", g)
    rep_stats(cat, "ti-r-c", cat.tr("Äquivalentkonzentration", "Equivalent concentration"), [r.get("c_eq") for r in whole], "mol/L", "c", g)
    rep_stats(cat, "ti-r-n", cat.tr("Äquivalente", "Equivalents"), [r.get("n_eq") for r in whole], "mmol", "n", g)
    steps = max([len(r.get("pKa_fit") or []) for r in whole] or [0])
    for j in range(steps):
        rep_stats(cat, f"ti-r-pka{j + 1}", cat.tr(f"pKa, Stufe {j + 1}", f"pKa, step {j + 1}"),
                  [r["pKa_fit"][j] for r in whole if j < len(r.get("pKa_fit") or [])], "", r"\mathrm{p}K", g, 3)


def _ti_compare(cat, rows):
    """Calculated comparison curves: their equivalence points."""
    g = cat.g("ti", cat.tr("Vergleichskurven", "comparison curves"))
    for i, r in enumerate((rows or [])[:MAX_ITEMS], 1):
        if not isinstance(r, dict) or r.get("error"):
            continue
        nm = _txt(str(r.get("label")))
        cat.add(f"ti-v{i}-c", f"{nm}: " + cat.tr("Konzentration Titrant", "titrant concentration"), r.get("c_t"), "mol/L", g, r"c_{\mathrm{t}}",
                digits=4, kind="input")
        cat.add(f"ti-v{i}-V0", f"{nm}: $V_0$", r.get("V0"), "mL", g, "V_0", digits=4, kind="input")
        for k, e in enumerate(r.get("equivalence") or [], 1):
            cat.add(f"ti-v{i}-eq{k}-V", f"{nm}: " + cat.tr(f"Äquivalenzpunkt {k}", f"equivalence point {k}"), e.get("V"), "mL", g,
                    r"V_{\mathrm{eq}}", r"V_{\mathrm{eq}} = \arg\max_V \left|\frac{\mathrm{d\,pH}}{\mathrm{d}V}\right|", digits=4)
            cat.add(f"ti-v{i}-eq{k}-pH", f"{nm}: " + cat.tr(f"pH am Äquivalenzpunkt {k}", f"pH at equivalence point {k}"), e.get("pH"), "", g,
                    r"\mathrm{pH}_{\mathrm{eq}}", r"\mathrm{pH}_{\mathrm{eq}} = \mathrm{pH}(V_{\mathrm{eq}})", E(r"\mathrm{pH}(<V>)", V=e.get("V")), digits=4)


def _ti_measured(cat, m):
    """Measured runs against the calculated curve: pH deviation and the shift of the turning points."""
    if not isinstance(m, dict):
        return
    g = cat.g("ti", cat.tr("Messung gegen Rechnung", "measured vs calculated"))
    d = r"\Delta\mathrm{pH}_i = \mathrm{pH}_{i,\mathrm{mess}} - \mathrm{pH}_{\mathrm{ber}}(V_i)".replace("mess", cat.tr("mess", "meas")).replace("ber", cat.tr("ber", "calc"))
    ok = []
    for i, r in enumerate((m.get("runs") or [])[:MAX_ITEMS], 1):
        if r.get("error"):
            continue
        nm = _txt(str(r.get("name")))
        n = r.get("n") or 0
        cat.add(f"ti-m{i}-n", f"{nm}: " + cat.tr("verglichene Punkte", "points compared"), n, "", g, "n", kind="count")
        if n:
            cat.add(f"ti-m{i}-bias", f"{nm}: " + cat.tr("mittlere Abweichung (pH)", "mean deviation (pH)"), r.get("bias"), "", g,
                    r"\overline{\Delta\mathrm{pH}}", r"\overline{\Delta\mathrm{pH}} = \frac{1}{n}\sum_{i=1}^{n} \Delta\mathrm{pH}_i,\quad " + d,
                    E(r"\frac{<s>}{<n>}", s=(r["bias"] * n, 4), n=n), digits=3)
            cat.add(f"ti-m{i}-rms", f"{nm}: " + cat.tr("Abweichung RMS (pH)", "deviation RMS (pH)"), r.get("rms"), "", g,
                    r"s_{\Delta\mathrm{pH}}", r"s_{\Delta\mathrm{pH}} = \sqrt{\frac{1}{n}\sum_{i=1}^{n} \Delta\mathrm{pH}_i^2}",
                    E(r"\sqrt{\frac{<q>}{<n>}}", q=(r["rms"] ** 2 * n, 4), n=n), digits=3)
            cat.add(f"ti-m{i}-max", f"{nm}: " + cat.tr("grösste Abweichung (pH)", "largest deviation (pH)"), r.get("max"), "", g,
                    r"\Delta\mathrm{pH}_{\max}", r"\Delta\mathrm{pH}_{\max} = \Delta\mathrm{pH}_j,\quad j = \arg\max_i \left|\Delta\mathrm{pH}_i\right|", digits=3)
        for t in r.get("turns") or []:
            k = t["k"]
            if t.get("V_meas") is None:
                continue
            cat.add(f"ti-m{i}-V{k}", f"{nm}: " + cat.tr(f"Wendepunkt {k}", f"turning point {k}"), t["V_meas"], "mL", g, r"V_{\mathrm{w}}",
                    r"V_{\mathrm{w}} = \arg\max_V \left|\frac{\mathrm{d\,pH}}{\mathrm{d}V}\right|", digits=4)
            cat.add(f"ti-m{i}-dV{k}", f"{nm}: " + cat.tr(f"Verschiebung Wendepunkt {k}", f"shift of turning point {k}"), t["dV"], "mL", g,
                    r"\Delta V", r"\Delta V = V_{\mathrm{w}} - V_{\mathrm{eq}}", E(r"<a> - <b>", a=t["V_meas"], b=t["V_calc"]), digits=3)
            cat.add(f"ti-m{i}-dVp{k}", f"{nm}: " + cat.tr(f"Verschiebung Wendepunkt {k} relativ", f"relative shift of turning point {k}"), t["dV_pct"], "%", g,
                    r"\Delta V_{\%}", r"\Delta V_{\%} = \frac{V_{\mathrm{w}} - V_{\mathrm{eq}}}{V_{\mathrm{eq}}} " + PCT,
                    E(r"\frac{<a> - <b>}{<b>} " + PCT, a=t["V_meas"], b=t["V_calc"]), digits=3)
        ok.append(r)
    for k in range(len(m.get("eqV") or [])):
        Vs = [t["V_meas"] for r in ok for t in r.get("turns") or [] if t["k"] == k + 1 and t.get("V_meas") is not None]
        if len(Vs) > 1:
            rep_stats(cat, f"ti-m-V{k + 1}", cat.tr(f"Wendepunkt {k + 1} der Messungen", f"Turning point {k + 1} of the measurements"), Vs, "mL", "V", g)


# ----------------------------------------------------------------------------- substances
def _species(cat, res, used):
    g = cat.g("mm")
    for k, card in enumerate(res.get("species") or [], 1):
        mm = card.get("molar_mass")
        if card.get("error") or not mm:
            continue
        sp = C.parse_species(card["text"])
        t = sp.latex()
        terms = " + ".join(f"{r['n']} \\cdot {cat.n(r['Ar'], 6)}" for r in mm["rows"])
        cat.desc(_take(used, "molmasse-" + sp.formula), g, f"M({t})", r"M = \sum_i n_i A_{\mathrm{r},i}",
                 f"M = {terms} = {cat.n(mm['M'], 6)}", mm["M"], "g/mol")
        cat.add(f"mm{k}-u", f"$u(M)$ $" + t + "$", mm.get("u"), "g/mol", g, "u(M)", r"u(M) = \sqrt{\sum_i \left(n_i\,u(A_{\mathrm{r},i})\right)^2}",
                E(_rss(cat, [(r["n"], r.get("u")) for r in mm["rows"]])), digits=2)
        for r in mm["rows"][:MAX_ITEMS]:
            el = str(r["el"])
            head = f"{_txt(el)} in ${t}$"
            b = f"mm{k}-{el}"
            cat.add(f"{b}-n", cat.tr("Anzahl ", "Count ") + head, r.get("n"), "", g, "n_i", digits=6, kind="count")
            cat.add(f"{b}-Ar", "$A_\\mathrm{r}$ " + head, r.get("Ar"), "", g, r"A_{\mathrm{r}}", digits=6, kind="literature")
            cat.add(f"{b}-m", cat.tr("Massenanteil absolut ", "Mass contribution ") + head, r.get("mass"), "g/mol", g, r"M_i",
                    r"M_i = n_i A_{\mathrm{r},i}", E(r"<n> \cdot <A>", n=(number(r.get("n")), 6), A=(r.get("Ar"), 6)), digits=6)
            cat.add(f"{b}-w", cat.tr("Massenanteil ", "Mass fraction ") + head, 100 * r["frac"], "%", g, "w_i",
                    r"w_i = \frac{n_i A_{\mathrm{r},i}}{M} " + PCT, E(r"\frac{<m>}{<M>} " + PCT, m=(r.get("mass"), 6), M=(mm["M"], 6)))


def _empirical(cat, emp):
    g = cat.g("emp")
    st = cat.state.get("empirical") if isinstance(cat.state.get("empirical"), dict) else {}
    fr = {str(k): _num(v) for k, v in (st.get("fractions") or {}).items()} if isinstance(st.get("fractions"), dict) else {}
    mol = {}
    for el, w in fr.items():
        if w and w > 0:
            try:
                mol[el] = (w, C.element_weight(el)[0])
            except _ERR:
                pass
    mn = min(w / a for w, a in mol.values()) if mol else None
    for el, v in list((emp.get("ratio") or {}).items())[:MAX_ITEMS]:
        w_a = mol.get(str(el), (None, None))
        cat.add(f"emp-{el}", cat.tr("Stoffmengenverhältnis ", "Mole ratio ") + _txt(str(el)), v, "", g, r"r_{\mathrm{" + str(el) + "}}",
                r"r_i = \frac{w_i / A_{\mathrm{r},i}}{\min_j\left(w_j / A_{\mathrm{r},j}\right)}", E(r"\frac{<w> / <A>}{<m>}", w=w_a[0], A=(w_a[1], 6), m=mn))
    k_ = emp.get("multiplier")
    tol = cat.n(0.03, 2)
    if number(emp.get("max_deviation")) is not None and number(k_) is not None and emp["max_deviation"] <= 0.03 * k_:
        ek = r"k = \min\left\{k \in \{1,\ldots,12\} : \delta_{\max}(k) \le " + tol + r"\,k\right\}"
    else:
        ek = r"k = \arg\min_{1 \le k \le 12} \delta_{\max}(k)"
    cat.add("emp-mult", cat.tr("Multiplikator", "Multiplier"), emp.get("multiplier"), "", g, "k", ek)
    cat.add("emp-abw", cat.tr("Grösste Abweichung", "Largest deviation"), emp.get("max_deviation"), "", g, r"\delta_{\max}",
            r"\delta_{\max} = \max_i\left|k\,r_i - \mathrm{round}(k\,r_i)\right|",
            E(r"\max_i\left|<k> \cdot r_i - \mathrm{round}(<k> \cdot r_i)\right|", k=k_), digits=3)
    cat.add("emp-summe", cat.tr("Summe der Anteile", "Sum of the fractions"), emp.get("sum_percent"), "%", g, r"\sum w_i", r"\sum_i w_i",
            E(_plus(cat, list(fr.values()), 5)) if fr else "")
    me = None
    if emp.get("factor") is not None:
        try:
            me = C.molar_mass(emp["empirical"])["M"]
        except _ERR:
            me = None
    cat.add("emp-faktor", cat.tr("Faktor Molekülformel", "Factor molecular formula"), emp.get("factor"), "", g, "f",
            r"f = \frac{M}{M_{\mathrm{emp}}}", E(r"\frac{<M>}{<E>}", M=(_num(st.get("M")), 6), E=(me, 6)))


# ----------------------------------------------------------------------------- nuclear
_YR = 365.2422 * 86400
_T_FAC = {"s": 1, "min": 60, "h": 3600, "d": 86400, "a": _YR}


def _q_formula(s) -> str:
    f = str(s).replace("−", "-").replace("ₑ", "_e").replace("ₙ", "_n")
    f = re.sub(r"M\((\d+)([A-Za-z]+)\)", lambda m: r"M(^{%s}\mathrm{%s})" % (m.group(1), m.group(2)), f)
    return f.replace("M(⁴He)", r"M(^{4}\mathrm{He})").replace("M(¹H)", r"M(^{1}\mathrm{H})").replace("2m_e", r"2m_{\mathrm{e}}")


def _nuc_label(key) -> str:
    m = re.fullmatch(r"(\d+)([A-Za-z]+)", str(key))
    return r"$^{%s}\mathrm{%s}$" % (m.group(1), m.group(2)) if m else _txt(str(key))


@_quiet("")
def _dm_work(r):
    """The mass balance of a decay from the same AME2020 masses labcalc.nuclear.q_value uses."""
    P, D, mode = r.get("parent"), r.get("daughter"), r.get("mode")
    if not P or not D:
        return ""
    try:
        v = {"P": (NUC._mass(P), 8), "D": (NUC._mass(D), 8)}
        rhs = "<P> - <D>"
        if mode == "A":
            rhs += " - <x>"
            v["x"] = (NUC._mass("4He"), 8)
        elif mode == "B+":
            rhs += r" - 2 \cdot <x>"
            v["x"] = (NUC.ME_U, 6)
        elif mode == "p":
            rhs += " - <x>"
            v["x"] = (NUC._mass("1H"), 8)
        elif mode == "n":
            rhs += " - <x>"
            v["x"] = (NUC._mass("1n"), 8)
        return E(rhs, **v)
    except _ERR:
        return ""


@_quiet("")
def _uq_work(r):
    P, D = r.get("parent"), r.get("daughter")
    if not P or not D:
        return ""
    try:
        d = NUC._data()
        return E(r"\sqrt{<a>^2 + <b>^2} \cdot <c>", a=(d[P].get("u_u") or 0.0, 3), b=(d[D].get("u_u") or 0.0, 3), c=(NUC.U_MEV, 9))
    except _ERR:
        return ""


def _nuclear(cat, res, used):
    g = cat.g("nuc")
    for k, it in enumerate(res.get("nuclear") or [], 1):
        kind, r = it["kind"], it["result"]
        b = f"kern{k}"
        if kind in ("q", "equation"):
            nm = _nuc_label(r.get("parent")) if kind == "q" else cat.tr("Kerngleichung", "Nuclear equation")
            dm = r"\Delta m = " + _q_formula(r["formula"]) if r.get("formula") else ""
            dmv = r.get("dm_u")
            wq = E(r"<m> \cdot <c>", m=(dmv, 7), c=(NUC.U_MEV, 9)) if dmv is not None else E(r"\Delta m \cdot <c>", c=(NUC.U_MEV, 9))
            if kind == "q":
                cat.desc(_take(used, f"q-{r['parent']}-{r['mode']}"), g, "Q", r"Q = \Delta m\,c^2", wq, r.get("Q_MeV"), "MeV")
            else:
                cat.add(f"{b}-Q", "$Q$ " + nm, r.get("Q_MeV"), "MeV", g, "Q", r"Q = \Delta m\,c^2", wq, digits=6)
            cat.add(f"{b}-dm", r"$\Delta m$ " + nm, r.get("dm_u"), "u", g, r"\Delta m", dm, _dm_work(r), digits=6)
            wu = _uq_work(r)
            eu = r"u(Q) = \sqrt{u(M_{\mathrm{P}})^2 + u(M_{\mathrm{D}})^2}\,c^2" if wu else r"u(Q) = \sqrt{\sum_k \left(\nu_k\,u(M_k)\right)^2}\,c^2"
            cat.add(f"{b}-uQ", "$u(Q)$ " + nm, r.get("u_MeV"), "MeV", g, "u(Q)", eu, wu, digits=2)
        elif kind == "binding":
            nm = _nuc_label(r["key"])
            cat.desc(_take(used, f"ba-{r['key']}"), g, "B/A", r"\frac{B}{A}", E(r"\frac{<B>}{<A>}", B=(r.get("B_MeV"), 6), A=r.get("A")), r.get("B_per_A_MeV"), "MeV")
            try:
                mv = {"Z": r["Z"], "N": r["N"], "H": (NUC._mass("1H"), 8), "n": (NUC._mass("1n"), 8), "M": (NUC._mass(r["key"]), 8), "c": (NUC.U_MEV, 9)}
            except _ERR:
                mv = None
            bal = r"<Z> \cdot <H> + <N> \cdot <n> - <M>"
            cat.add(f"{b}-B", "$B$ " + nm, r.get("B_MeV"), "MeV", g, "B",
                    r"B = \left[Z\,M(^{1}\mathrm{H}) + N\,m_{\mathrm{n}} - M\right]c^2", E(r"\left[" + bal + r"\right] \cdot <c>", **mv) if mv else "", digits=6)
            cat.add(f"{b}-dm", cat.tr("Massendefekt ", "Mass defect ") + nm, r.get("mass_defect_u"), "u", g, r"\Delta m",
                    r"\Delta m = Z\,M(^{1}\mathrm{H}) + N\,m_{\mathrm{n}} - M", E(bal, **mv) if mv else "", digits=6)
            for q in ("Z", "N", "A"):
                if q == "N":
                    cat.add(f"{b}-{q}", f"${q}$ " + nm, r.get(q), "", g, q, "N = A - Z", E("<A> - <Z>", A=r.get("A"), Z=r.get("Z")))
                else:
                    cat.add(f"{b}-{q}", f"${q}$ " + nm, r.get(q), "", g, q, kind="count")
        elif kind == "decay":
            _decay(cat, b, it, r, used)
        elif kind == "chain":
            _chain_nuc(cat, b, r)
        elif kind == "dating":
            _dating(cat, b, r, used, it.get("req") or {})
        elif kind == "pattern":
            f = _txt(str(r.get("formula")))
            peaks = r.get("peaks") or []
            top = _try(lambda: max((p.get("frac") or 0 for p in peaks), default=None))
            q_ = r.get("charge") or 0
            em = r"\bar{m} = \frac{\sum_j p_j m_j}{\sum_j p_j}" + (r" - q\,m_{\mathrm{e}}" if q_ else "")
            for j, p in enumerate(peaks[:MAX_ITEMS], 1):
                wm = E(r"\frac{\sum_j p_j m_j}{<p>}" + (r" - <q> \cdot <e>" if q_ else ""), p=p.get("frac"), q=q_, e=(NUC.ME_U, 6))
                cat.add(f"{b}-p{j}-m", cat.tr("Masse Peak ", "Mass of peak ") + f"{p.get('A')} ({f})", p.get("mass_u"), "u", g, "m", em, wm, digits=7)
                cat.add(f"{b}-p{j}-rel", cat.tr("Rel. Intensität Peak ", "Rel. intensity of peak ") + f"{p.get('A')} ({f})", p.get("rel"), "", g,
                        r"I_{\mathrm{rel}}", r"I_{\mathrm{rel}} = \frac{I}{I_{\max}} \cdot 100", E(r"\frac{<a>}{<b>} \cdot 100", a=p.get("frac"), b=top))
        elif kind == "enriched":
            fr = r.get("fractions") or {}
            try:
                wM = E(_nusum(cat, [(v, NUC._mass(kk)) for kk, v in fr.items()], 7))
            except _ERR:
                wM = ""
            cat.add(f"{b}-M", cat.tr("Mittlere Atommasse", "Mean atomic mass"), r.get("M"), "u", g, r"\bar{M}", r"\bar{M} = \sum_k x_k M_k", wM, digits=7)
            typed = {}
            for part in re.split(r"[;\n]", _try(lambda: str((it.get("req") or {}).get("composition") or ""), "")):
                w = part.strip().split()
                if len(w) >= 2:
                    try:
                        typed[NUC.key(w[0])] = float(w[1].replace(",", ".").rstrip("%"))
                    except _ERR:
                        pass
            s_ = sum(typed.values())
            for kk, v in list(fr.items())[:MAX_ITEMS]:
                cat.add(f"{b}-x-{kk}", cat.tr("Anteil ", "Fraction ") + _nuc_label(kk), 100 * v, "%", g, "x_k", r"x_k = \frac{a_k}{\sum_j a_j} " + PCT,
                        E(r"\frac{<a>}{<s>} " + PCT, a=typed.get(kk), s=s_ if typed else None), digits=4)


_F, _R = 96485.33212, 8.314462618                 # CODATA 2022, wie labcalc.potentials


def _nu_exp(r) -> tuple[str, str]:
    """Exponents of a(Red) and a(Ox) in the Nernst equation: nothing for ν = 1, ^{2} for Cl₂ + 2e⁻ → 2Cl⁻."""
    return tuple("" if int(r.get(k) or 1) == 1 else "^{%d}" % int(r[k]) for k in ("nu_red", "nu_ox"))


def _echem(cat, res):
    """Tab „Elektrochemie“ (EC-3, EC-8): Umrechnung zwischen Bezugselektroden, Nernst, Zelle aus dem Zelldiagramm,
    Batterie auf dem Papier, Galvanik nach Faraday."""
    for k, it in enumerate(res.get("echem") or [], 1):
        kind, r, req = it["kind"], it["result"], it.get("req") or {}
        b, g = f"ec{k}", cat.g("ech")
        if kind == "convert":
            from labcalc import potentials as POT
            fr, to = r["from"], r["to"]
            nm = lambda x: POT.electrodes().get(x["ref"], {}).get("de" if cat.de else "en", x["ref"].upper()).replace("|", "/")   # noqa: E731
            vs = cat.tr(" gegen ", " vs ")
            cat.add(f"{b}-Ein", cat.tr("Gemessenes Potential", "Measured potential") + vs + nm(fr), r["E_in"], "V", g, "E", kind="input")
            cat.add(f"{b}-Efrom", nm(fr) + vs + "SHE", fr["E"], "V", g, r"E_{\mathrm{ref,1}}", kind="literature", digits=4)
            cat.add(f"{b}-Eto", nm(to) + vs + "SHE", to["E"], "V", g, r"E_{\mathrm{ref,2}}", kind="literature", digits=4)
            cat.add(f"{b}-E", cat.tr("Potential", "Potential") + vs + nm(to), r["E"], "V", g, "E'",
                    r"E' = E + E_{\mathrm{ref,1}} - E_{\mathrm{ref,2}}", E("<e> + <a> - <b>", e=(r["E_in"], 4), a=(fr["E"], 4), b=(to["E"], 4)))
        elif kind == "nernst":
            nm = r["couple"]
            cat.add(f"{b}-E0", "E° " + nm, r["E0"], "V", g, r"E^\circ", kind="literature", digits=4)
            cat.add(f"{b}-n", "n " + nm, r["n"], "", g, "n", kind="literature")
            s = r["slope"] * r["n"]                       # ln10·RT/F
            ph = r.get("pH")
            pr, po = _nu_exp(r)
            work = r"<e> - \frac{<R> \cdot <T>}{<n> \cdot <F>} \ln\frac{<ar>%s}{<ao>%s}" % (pr, po)
            vals = dict(e=(r["E0"], 4), R=(_R, 6), T=(r["T"], 5), n=r["n"], F=(_F, 2), ar=r["a_red"], ao=r["a_ox"])
            eq = r"E = E^\circ - \frac{RT}{nF}\ln\frac{a_{\mathrm{Red}}%s}{a_{\mathrm{Ox}}%s}" % (pr, po)
            if ph is not None and r.get("H"):
                work += r" - \frac{<h>}{<n>} \cdot <s> \cdot <p>"
                eq += r" - \frac{h}{n}\,s\,\mathrm{pH}"
                vals.update(h=r["H"], s=(s, 5), p=(ph, 2))
            if ph is not None and r.get("OH"):
                work += r" + \frac{<oh>}{<n>} \cdot <s> \cdot (14 - <p>)"
                eq += r" + \frac{m}{n}\,s\,(14 - \mathrm{pH})"
                vals.update(oh=r["OH"], s=(s, 5), p=(ph, 2))
            cat.add(f"{b}-E", "E " + nm, r["E"], "V", g, "E", eq, E(work, **vals))
        elif kind == "cell":
            for side, de, en in (("left", "links (Anode)", "left (anode)"), ("right", "rechts (Kathode)", "right (cathode)")):
                h = r[side]
                pr, po = _nu_exp(h)
                cat.add(f"{b}-E{side[0]}", f"E {h['couple']} " + cat.tr(de, en), h["E"], "V", g, f"E_{{\\mathrm{{{side[0].upper()}}}}}",
                        r"E = E^\circ - \frac{RT}{nF}\ln\frac{a_{\mathrm{Red}}%s}{a_{\mathrm{Ox}}%s}" % (pr, po),
                        E(r"<e> - \frac{<R> \cdot <T>}{<n> \cdot <F>} \ln\frac{<ar>%s}{<ao>%s}" % (pr, po), e=(h["E0"], 4), R=(_R, 6), T=(h["T"], 5), n=h["n"],
                          F=(_F, 2), ar=h["a_red"], ao=h["a_ox"]))
            cat.add(f"{b}-E", cat.tr("Zellspannung", "Cell voltage"), r["E"], "V", g, r"E_{\mathrm{Zelle}}",
                    r"E_{\mathrm{Zelle}} = E_{\mathrm{R}} - E_{\mathrm{L}}", E("<r> - <l>", r=(r["right"]["E"], 4), l=(r["left"]["E"], 4)))
            cat.add(f"{b}-n", cat.tr("Übertragene Elektronen", "Electrons transferred"), r["n"], "", g, "n",
                    r"n = \mathrm{" + cat.tr("kgV", "lcm") + r"}(n_{\mathrm{R}}, n_{\mathrm{L}})", E(r"\mathrm{" + cat.tr("kgV", "lcm") + r"}(<a>, <b>)", a=r["right"]["n"], b=r["left"]["n"]))
            cat.add(f"{b}-dG", cat.tr("Freie Reaktionsenthalpie", "Gibbs energy of reaction"), r["dG_kJ"], "kJ/mol", g, r"\Delta_r G",
                    r"\Delta_r G = -nFE_{\mathrm{Zelle}}", E(r"-<n> \cdot <F> \cdot <e> / 1000", n=r["n"], F=(_F, 2), e=(r["E"], 4)))
        elif kind == "battery":
            g = cat.g("bat")
            if r.get("mode") == "cell":
                c, a = r["rows"]
                for m, role in ((c, cat.tr("Kathode", "cathode")), (a, cat.tr("Anode", "anode"))):
                    cat.add(f"{b}-{m['id']}-E", f"E {m['id']} ({role}) vs Li/Li+", m["E"], "V", g, "E", kind="literature", digits=3)
                cat.add(f"{b}-Qc", "Q " + c["id"], r["Q_c"], "mAh/g", g, r"Q_{\mathrm{K}}", kind="literature", digits=4)
                cat.add(f"{b}-Qa", "Q " + a["id"], r["Q_a"], "mAh/g", g, r"Q_{\mathrm{A}}", kind="literature", digits=4)
                cat.add(f"{b}-U", cat.tr("Zellspannung", "Cell voltage"), r["U"], "V", g, "U", r"U = E_{\mathrm{K}} - E_{\mathrm{A}}",
                        E("<c> - <a>", c=(c["E"], 3), a=(a["E"], 3)))
                cat.add(f"{b}-Q", cat.tr("Kapazität je Masse beider Aktivmaterialien", "Capacity per mass of both active materials"), r["Q"], "mAh/g", g, "Q",
                        r"Q = \frac{Q_{\mathrm{K}}\,Q_{\mathrm{A}}}{Q_{\mathrm{K}} + Q_{\mathrm{A}}}", E(r"\frac{<c> \cdot <a>}{<c> + <a>}", c=(r["Q_c"], 4), a=(r["Q_a"], 4)))
                cat.add(f"{b}-W", cat.tr("Spezifische Energie", "Specific energy"), r["Wh_kg"], "Wh/kg", g, "W", "W = U\\,Q",
                        E(r"<u> \cdot <q>", u=(r["U"], 3), q=(r["Q"], 4)))
                cat.add(f"{b}-mr", cat.tr("Massenverhältnis Anode/Kathode", "Mass ratio anode/cathode"), r["m_ratio"], "", g, r"m_{\mathrm{A}}/m_{\mathrm{K}}",
                        r"m_{\mathrm{A}}/m_{\mathrm{K}} = Q_{\mathrm{K}}/Q_{\mathrm{A}}", E(r"<c> / <a>", c=(r["Q_c"], 4), a=(r["Q_a"], 4)))
            else:
                f = _txt(r.get("formula"))
                cat.add(f"{b}-M", "M " + f, r["M"], "g/mol", g, "M", kind="literature", digits=5)
                cat.add(f"{b}-n", "n " + f, r["n"], "", g, "n", kind="input")
                cat.add(f"{b}-Q", cat.tr("Theoretische Kapazität ", "Theoretical capacity ") + f, r["mAh_g"], "mAh/g", g, "Q",
                        r"Q = \frac{nF}{3.6\,M}", E(r"\frac{<n> \cdot <F>}{3.6 \cdot <M>}", n=r["n"], F=(_F, 2), M=(r["M"], 4)))
                if r.get("U") is not None:
                    cat.add(f"{b}-U", cat.tr("Spannung", "Voltage"), r["U"], "V", g, "U", kind="input")
                    cat.add(f"{b}-W", cat.tr("Spezifische Energie", "Specific energy"), r["Wh_kg"], "Wh/kg", g, "W", "W = U\\,Q",
                            E(r"<u> \cdot <q>", u=(r["U"], 3), q=(r["mAh_g"], 4)))
        elif kind == "plating":
            g = cat.g("gal")
            f = _txt(r.get("formula"))
            cat.add(f"{b}-M", "M " + f, r["M"], "g/mol", g, "M", kind="literature", digits=5)
            for s, lab, v, u in (("n", "n", r.get("n"), ""), ("I", "I", r.get("I"), "A"), ("rho", "ρ", r.get("rho"), "g/cm³"), ("A", "A", r.get("A"), "cm²"),
                                 ("eta", "η", 100 * r["eta"], "%")):
                cat.add(f"{b}-{s}", f"{lab} ({f})", v, u, g, {"rho": r"\rho", "eta": r"\eta"}.get(s, s), kind="input")
            if r.get("t") is not None:
                cat.add(f"{b}-t", cat.tr("Zeit", "Time") + f" ({f})", r["t"] / 60, "min", g, "t", kind="input")
                cat.add(f"{b}-m", cat.tr("Abgeschiedene Masse", "Deposited mass") + f" ({f})", r["m"] * 1000, "g", g, "m",
                        r"m = \frac{\eta\,M\,I\,t}{nF}", E(r"\frac{<e> \cdot <M> \cdot <I> \cdot <t>}{<n> \cdot <F>}", e=(r["eta"], 3), M=(r["M"], 4), I=(r["I"], 4),
                                                          t=(r["t"], 1), n=r["n"], F=(_F, 2)))
                cat.add(f"{b}-d", cat.tr("Schichtdicke", "Thickness") + f" ({f})", r["d"] * 1e6, "µm", g, "d",
                        r"d = \frac{m}{\rho A}", E(r"\frac{<m>}{<r> \cdot <A>} \cdot 10^4", m=(r["m"] * 1000, 5), r=(r["rho"], 4), A=(r["A"], 4)))
            if r.get("t_for_d") is not None:
                dt = _num((it.get("req") or {}).get("d_um"))
                cat.add(f"{b}-dt", cat.tr("Zielschichtdicke", "Target thickness") + f" ({f})", dt, "µm", g, r"d_{\mathrm{Ziel}}", kind="input")
                cat.add(f"{b}-tf", cat.tr("Zeit für die Zielschichtdicke", "Time for the target thickness") + f" ({f})", r["t_for_d"] / 60, "min", g, "t",
                        r"t = \frac{d\,\rho\,A\,nF}{\eta\,M\,I}",
                        E(r"\frac{<d> \cdot 10^{-4} \cdot <r> \cdot <A> \cdot <n> \cdot <F>}{<e> \cdot <M> \cdot <I> \cdot 60}", d=dt, r=(r["rho"], 4), A=(r["A"], 4),
                          n=r["n"], F=(_F, 2), e=(r["eta"], 3), M=(r["M"], 4), I=(r["I"], 4)))


def _decay(cat, b, it, r, used):
    g = cat.g("dec")
    sp = r.get("specific")
    req = it.get("req") or {}
    nm = _nuc_label(sp["key"]) if sp else (_txt(str((it.get("req") or {}).get("nuclide") or "")) or cat.tr("Zerfall", "decay"))
    u = r.get("t_unit") or "a"
    fac = _T_FAC.get(u, 1)
    lam, Na = r.get("lambda_s"), NUC.N_A
    M_ = (sp or {}).get("M_g_mol")
    if M_ is None and req.get("nuclide"):
        try:
            M_ = NUC._mass(NUC.key(str(req["nuclide"]).strip()))
        except _ERR:
            M_ = None
    if sp:
        cat.desc(_take(used, f"a-{sp['key']}"), g, "a", r"a = \frac{\lambda N_{\mathrm{A}}}{M}",
                 E(r"\frac{<l> \cdot <N>}{<M>}", l=sp.get("lambda_s"), N=(Na, 9), M=(sp.get("M_g_mol"), 8)), sp.get("a_Bq_g"), "Bq/g")
    def add(s, lab, v, unit, sym, eq="", w="", d=4, kind=""):
        cat.add(f"{b}-{s}", f"{lab} ({nm})", v, unit, g, sym, eq, w, digits=d, kind=kind)
    if r.get("T_half_s") is not None:
        add("T", cat.tr("Halbwertszeit", "Half-life"), r["T_half_s"] / fac, u, r"T_{1/2}", d=5, kind="input" if _num(req.get("T_half")) else "literature")
    add("lambda", cat.tr("Zerfallskonstante", "Decay constant"), r.get("lambda_s"), "1/s", r"\lambda", r"\lambda = \frac{\ln 2}{T_{1/2}}",
        E(r"\frac{\ln 2}{<T>}", T=r.get("T_half_s")))
    if r.get("tau_s") is not None:
        add("tau", cat.tr("Mittlere Lebensdauer", "Mean lifetime"), r["tau_s"] / fac, u, r"\tau", r"\tau = \frac{1}{\lambda}",
            E(r"\frac{1}{<l> \cdot <f>}", l=lam, f=(fac, 8)))
    if r.get("t_s") is not None:
        add("t", cat.tr("Zeit", "Time"), r["t_s"] / fac, u, "t", kind="input")
    if _num(req.get("N0")) is not None:
        add("N0", "$N_0$", r.get("N0"), "", "N_0", kind="input")
    elif _num(req.get("A0")) is not None:
        add("N0", "$N_0$", r.get("N0"), "", "N_0", r"N_0 = \frac{A_0}{\lambda}", E(r"\frac{<A>}{<l>}", A=r.get("A0_Bq"), l=lam))
    else:
        add("N0", "$N_0$", r.get("N0"), "", "N_0", r"N_0 = \frac{m_0\,N_{\mathrm{A}}}{M}",
            E(r"\frac{<m> \cdot <N>}{<M>}", m=_num(req.get("m0")), N=(Na, 9), M=(M_, 8)))
    ft = E(r"<N> \cdot \exp\left(-<l> \cdot <t>\right)", N=r.get("N0"), l=lam, t=r.get("t_s"))
    add("N", "$N(t)$", r.get("N"), "", "N(t)", r"N(t) = N_0\,\mathrm{e}^{-\lambda t}", ft)
    if _num(req.get("A0")) is not None:
        add("A0", "$A_0$", r.get("A0_Bq"), "Bq", "A_0", kind="input")
    else:
        add("A0", "$A_0$", r.get("A0_Bq"), "Bq", "A_0", r"A_0 = \lambda N_0", E(r"<l> \cdot <N>", l=lam, N=r.get("N0")))
    add("A", "$A(t)$", r.get("A_Bq"), "Bq", "A(t)", r"A(t) = \lambda N(t)", E(r"<l> \cdot <N>", l=lam, N=r.get("N")))
    if _num(req.get("m0")) is not None and _num(req.get("N0")) is None and _num(req.get("A0")) is None:
        add("m0", "$m_0$", r.get("m0_g"), "g", "m_0", kind="input")
    else:
        add("m0", "$m_0$", r.get("m0_g"), "g", "m_0", r"m_0 = \frac{N_0\,M}{N_{\mathrm{A}}}", E(r"\frac{<N> \cdot <M>}{<A>}", N=r.get("N0"), M=(M_, 8), A=(Na, 9)))
    add("m", "$m(t)$", r.get("m_g"), "g", "m(t)", r"m(t) = \frac{N(t)\,M}{N_{\mathrm{A}}}", E(r"\frac{<N> \cdot <M>}{<A>}", N=r.get("N"), M=(M_, 8), A=(Na, 9)))
    f_ = number(r.get("fraction"))
    if f_ is not None:
        ex = r"\exp\left(-<l> \cdot <t>\right)"
        add("rest", cat.tr("Verbleibender Anteil", "Fraction remaining"), 100 * f_, "%", r"f", r"f = \mathrm{e}^{-\lambda t} " + PCT,
            E(ex + " " + PCT, l=lam, t=r.get("t_s")))
        add("abnahme", cat.tr("Prozentuale Abnahme", "Percent decline"), 100 * (1 - f_), "%", r"D_{\%}",
            r"D_{\%} = \left(1 - \mathrm{e}^{-\lambda t}\right) " + PCT, E(r"\left(1 - " + ex + r"\right) " + PCT, l=lam, t=r.get("t_s")))


def _chain_nuc(cat, b, r):
    g = cat.g("dec", cat.tr("Kette", "chain"))
    mem = r.get("members") or []
    u = r.get("t_unit") or "d"
    fac = _T_FAC.get(u, 1)
    times, N = r.get("times_s") or [], r.get("N") or []
    for j, m in enumerate(mem[:MAX_ITEMS]):
        nm = _nuc_label(m["key"])
        if m.get("T_half_s") and not m.get("stable"):
            cat.add(f"{b}-m{j + 1}-T", cat.tr("Halbwertszeit ", "Half-life ") + nm, m["T_half_s"] / fac, u, g, r"T_{1/2}", digits=5, kind="literature")
        ys = [row[j] for row in N if j < len(row)]
        if len(ys) == len(times):
            stats(cat, f"{b}-m{j + 1}-N", "$N$ " + nm, g, [t / fac for t in times], ys, "N", "t")
    e = r.get("equilibrium") or {}
    if number(e.get("ratio")) is not None:
        by = _try(lambda: {m["key"]: m for m in mem}, {})
        cat.add(f"{b}-ratio", cat.tr("Verhältnis der Halbwertszeiten", "Ratio of the half-lives"), e["ratio"], "", g, r"T_{1/2,\mathrm{P}}/T_{1/2,\mathrm{D}}",
                r"\frac{T_{1/2,\mathrm{P}}}{T_{1/2,\mathrm{D}}}",
                E(r"\frac{<a>}{<b>}", a=(by.get(e.get("parent")) or {}).get("T_half_s"), b=(by.get(e.get("daughter")) or {}).get("T_half_s")), digits=3)


_AGE_EQ = {"c14": r"t = -8033\,\mathrm{a}\,\ln F", "kar": r"t = \frac{1}{\lambda}\ln\left(1 + \frac{\lambda}{\lambda_{\mathrm{e}}} R\right)",
           "arar": r"t = \frac{1}{\lambda}\ln\left(1 + J R\right)", "upb": r"t = \frac{1}{\lambda}\ln\left(1 + r\right)",
           "rbsr": r"t = \frac{1}{\lambda}\ln\left(1 + m\right)"}


@_quiet("")
def _age_work(r, req, what=""):
    m = r["method"]
    lg = r"\frac{1}{<l>} \cdot \ln\left(1 + <x>\right)"
    if m == "c14":
        return E(r"-8033 \cdot \ln <F>", F=r.get("F14C"))
    if m == "kar":
        return E(r"\frac{1}{<l>} \cdot \ln\left(1 + \frac{<l>}{<e>} \cdot <R>\right)", l=r.get("lambda"), e=r.get("lambda_e"), R=r.get("R"))
    if m == "arar":
        return E(r"\frac{1}{<l>} \cdot \ln\left(1 + <J> \cdot <R>\right)", l=NUC.LAMBDA["K40_total"][0], J=r.get("J"), R=r.get("R"))
    if m == "upb":
        if what == "207" or (not what and not r.get("age_206_a")):
            return E(lg, l=NUC.LAMBDA["U235"][0], x=_num(req.get("r207")))
        return E(lg, l=NUC.LAMBDA["U238"][0], x=_num(req.get("r206")))
    if m == "rbsr":
        return E(lg, l=r.get("lambda"), x=r.get("slope"))
    return ""


@_quiet(None)
def _isochron(req):
    """(n, mean x, mean y, S_xx, S_xy) of the typed isochron points, read as labcalc.nuclear.rb_sr receives them."""
    pts = []
    for ln in str(req.get("points") or "").replace(";", "\n").splitlines():
        f = [x for x in re.split(r"[\s\t]+", ln.strip().replace(",", ".")) if x]
        if len(f) >= 2:
            try:
                pts.append((float(f[0]), float(f[1])))
            except ValueError:
                return None
    if len(pts) < 3:
        return None
    n = len(pts)
    mx, my = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    return n, mx, my, sum((p[0] - mx) ** 2 for p in pts), sum((p[0] - mx) * (p[1] - my) for p in pts)


def _dating(cat, b, r, used, req=None):
    req = req or {}
    g = cat.g("age")
    m = r["method"]
    age = {"c14": r.get("age_BP"), "kar": r.get("age_a"), "arar": r.get("age_a"),
           "upb": r.get("age_206_a") or r.get("age_207_a"), "rbsr": r.get("age_a")}.get(m)
    cat.desc(_take(used, f"alter-{m}"), g, "t", _AGE_EQ.get(m, ""), _age_work(r, req), age, "a")
    if m == "c14":
        cat.add(f"{b}-F", r"F$^{14}$C", r.get("F14C"), "", g, r"F^{14}\mathrm{C}", kind="input")
        cat.add(f"{b}-t5730", cat.tr("Alter mit 5730 a", "Age with 5730 a"), r.get("age_cambridge_a"), "a", g, "t",
                r"t = -\frac{5730\,\mathrm{a}}{\ln 2}\ln F", E(r"-\frac{5730}{\ln 2} \cdot \ln <F>", F=r.get("F14C")), digits=5)
    elif m in ("kar", "arar"):
        cat.add(f"{b}-R", "$R$", r.get("R"), "", g, "R", kind="input")
        if m == "arar":
            cat.add(f"{b}-J", "$J$", r.get("J"), "", g, "J", kind="input")
    elif m == "upb":
        cat.add(f"{b}-t206", r"$^{206}$Pb/$^{238}$U", r.get("age_206_a"), "a", g, "t", _AGE_EQ["upb"], _age_work(r, req, "206"), digits=5)
        cat.add(f"{b}-t207", r"$^{207}$Pb/$^{235}$U", r.get("age_207_a"), "a", g, "t", _AGE_EQ["upb"], _age_work(r, req, "207"), digits=5)
    elif m == "rbsr":
        iso = _isochron(req)
        nres = len(r.get("residuals") or [])
        cat.add(f"{b}-m", cat.tr("Steigung $m$", "Slope $m$"), r.get("slope"), "", g, "m",
                r"m = \frac{\sum_i \left(x_i - \bar{x}\right)\left(y_i - \bar{y}\right)}{\sum_i \left(x_i - \bar{x}\right)^2}",
                E(r"\frac{<a>}{<b>}", a=iso[4], b=iso[3]) if iso else "", digits=5)
        rs = _try(lambda: sum(x * x for x in r.get("residuals") or []))
        cat.add(f"{b}-um", "$u(m)$", r.get("u_slope"), "", g, "u(m)",
                r"u(m) = \sqrt{\frac{\sum_i e_i^2}{\left(n - 2\right) \sum_i \left(x_i - \bar{x}\right)^2}}",
                E(r"\sqrt{\frac{<a>}{<n> \cdot <b>}}", a=(rs, 3), n=nres - 2, b=iso[3]) if iso and nres > 2 else "", digits=2)
        cat.add(f"{b}-b", r"($^{87}$Sr/$^{86}$Sr)$_0$", r.get("intercept"), "", g, r"(^{87}\mathrm{Sr}/^{86}\mathrm{Sr})_0",
                r"(^{87}\mathrm{Sr}/^{86}\mathrm{Sr})_0 = \bar{y} - m\,\bar{x}", E(r"<y> - <m> \cdot <x>", y=(iso[2], 7), m=r.get("slope"), x=iso[1]) if iso else "", digits=6)
        cat.add(f"{b}-ut", "$u(t)$", r.get("u_age_a"), "a", g, "u(t)", r"u(t) = \frac{u(m)}{(1 + m)\,\lambda}",
                E(r"\frac{<u>}{\left(1 + <m>\right) \cdot <l>}", u=(r.get("u_slope"), 3), m=r.get("slope"), l=r.get("lambda")), digits=2)
        cat.add(f"{b}-n", cat.tr("Anzahl Proben", "Number of samples"), len(r.get("residuals") or []), "", g, "n", kind="count")


# ----------------------------------------------------------------------------- saturation, vapour, speciation
@_quiet(("", ""))
def _lg_gamma_work(cat, r, z):
    I, m = number(r.get("I")), r.get("model")
    if not m or I is None:
        return r"\lg\gamma = 0", ""
    A_, B_ = ACT.dh_constants(25.0)
    if m == "davies":
        return (r"\lg\gamma = -A\,z^2\left(\frac{\sqrt{I}}{1 + \sqrt{I}} - 0{,}3\,I\right)".replace("{,}", "{,}" if cat.de else "."),
                E(r"-<A> \cdot <z>^2 \cdot \left(\frac{\sqrt{<I>}}{1 + \sqrt{<I>}} - <c> \cdot <I>\right)", A=A_, z=abs(z), I=I, c=(0.3, 2)))
    a_ = ACT.SIZE_BY_CHARGE.get(min(abs(z), 4), 900.0) / 100.0
    return (r"\lg\gamma = -\frac{A\,z^2\sqrt{I}}{1 + B\,a\sqrt{I}}",
            E(r"-\frac{<A> \cdot <z>^2 \cdot \sqrt{<I>}}{1 + <B> \cdot <a> \cdot \sqrt{<I>}}", A=A_, B=B_, a=(a_, 3), z=abs(z), I=I))


def _saturation(cat, r):
    g = cat.g("sat")
    cat.desc("SI", g, r"\mathrm{SI}", r"\mathrm{SI} = \lg\mathrm{IAP} - \lg K_{\mathrm{sp}}",
             r"\mathrm{SI} = " + cat.n(r["lg_IAP"]) + " - " + (r"\left(" + cat.n(r["lgKsp"]) + r"\right)" if r["lgKsp"] < 0 else cat.n(r["lgKsp"]))
             + " = " + cat.n(r["SI"]), r.get("SI"), "")
    c, lg = r.get("c") or [None, None], r.get("lg_gamma") or [None, None]
    nu = r.get("nu") or [None, None]
    cat.add("si-lgiap", r"$\lg\mathrm{IAP}$", r.get("lg_IAP"), "", g, r"\lg\mathrm{IAP}",
            r"\lg\mathrm{IAP} = \nu_+\left(\lg c_+ + \lg\gamma_+\right) + \nu_-\left(\lg c_- + \lg\gamma_-\right)",
            E(r"<a> \cdot \left(\lg <c> + <g>\right) + <b> \cdot \left(\lg <d> + <h>\right)", a=nu[0], c=c[0], g=lg[0], b=nu[1], d=c[1], h=lg[1]))
    cat.add("si-lgksp", r"$\lg K_\mathrm{sp}$", r.get("lgKsp"), "", g, r"\lg K_{\mathrm{sp}}", kind="literature")
    # the charges follow from the salt's formula unit: nu_+ z_+ = nu_- |z_-| with the common factor taken out
    try:
        from labcalc import speciation as SP
        zc, za = SP._charge(r["cation"]), SP._charge(r["anion"])
    except _ERR:
        zc, za = None, None
    I0 = 0.5 * (c[0] * zc * zc + c[1] * za * za) if None not in (zc, za, c[0], c[1]) else None
    extra = (r["I"] - I0) if I0 is not None and number(r.get("I")) is not None else 0.0
    ei = r"I = \frac{1}{2}\left(c_+ z_+^2 + c_- z_-^2\right)" + (r" + I_{\mathrm{z}}" if abs(extra) > 1e-15 else "")
    wi = E(r"\frac{1}{2} \cdot \left(<a> \cdot <b>^2 + <c> \cdot <d>^2\right)" + (" + <x>" if abs(extra) > 1e-15 else ""),
           a=c[0], b=zc, c=c[1], d=abs(za) if za is not None else None, x=extra)
    cat.add("si-i", cat.tr("Ionenstärke $I$", "Ionic strength $I$"), r.get("I"), "mol/L", g, "I", ei, wi)
    cat.add("si-c-kat", cat.tr("$c$ Kation", "$c$ cation"), c[0], "mol/L", g, "c_+", kind="input")
    cat.add("si-c-an", cat.tr("$c$ Anion", "$c$ anion"), c[1], "mol/L", g, "c_-", kind="input")
    ec, wc = _lg_gamma_work(cat, r, zc or 1)
    ea, wa = _lg_gamma_work(cat, r, za or 1)
    cat.add("si-lgg-kat", cat.tr(r"$\lg\gamma$ Kation", r"$\lg\gamma$ cation"), lg[0], "", g, r"\lg\gamma_+", ec.replace(r"\lg\gamma", r"\lg\gamma_+", 1), wc)
    cat.add("si-lgg-an", cat.tr(r"$\lg\gamma$ Anion", r"$\lg\gamma$ anion"), lg[1], "", g, r"\lg\gamma_-", ea.replace(r"\lg\gamma", r"\lg\gamma_-", 1), wa)


@_quiet(None)
def _antoine(v):
    """(A, B, C) of the NIST range labcalc.vapor picked for this result."""
    try:
        for t0, t1, a, b_, c, _ref in VP.ANTOINE[v["name"]][1]:
            if [t0, t1] == list(v.get("range") or []):
                return a, b_, c
    except _ERR:
        pass
    return None


def _vapor(cat, r):
    g, gc = cat.g("vap"), cat.g("col")
    v = r.get("pvap")
    if v:
        pw = None
        if None not in (number(v.get("A")), number(v.get("B")), number(v.get("C")), number(v.get("T"))):
            pw = r"p = 100 \cdot 10^{" + cat.n(v["A"], 6) + r" - \frac{" + cat.n(v["B"], 6) + "}{" + cat.n(v["T"], 5) + " + " + _par(cat, v["C"], 5) + "}} = " + cat.n(v.get("p_kPa"), 5)
        cat.desc("pdampf", g, "p", r"\lg\frac{p}{\mathrm{bar}} = A - \frac{B}{T/\mathrm{K} + C}", pw or "", v.get("p_kPa"), "kPa")
        for q, d in (("A", 5), ("B", 4), ("C", 4)):
            cat.add(f"vap-{q}", f"Antoine ${q}$", v.get(q), "", g, q, digits=d, kind="literature")
        cat.add("vap-T", cat.tr("Temperatur $T$", "Temperature $T$"), v.get("T"), "K", g, "T", digits=5, kind="input")
        cat.add("vap-pbar", "$p$ (Antoine)", v.get("p_bar"), "bar", g, "p", r"p = 10^{A - B/(T/\mathrm{K} + C)}\,\mathrm{bar}",
                E(r"10^{<A> - \frac{<B>}{<T> + <C>}}", A=(v.get("A"), 6), B=(v.get("B"), 6), T=(v.get("T"), 5), C=(_par(cat, v.get("C"), 5), 5)))
    v = r.get("bp")
    if v:
        co = _antoine(v)
        cat.desc("tsiede", g, r"T_{\mathrm{b}}", r"T_{\mathrm{b}} = \frac{B}{A - \lg(p/\mathrm{bar})} - C",
                 E(r"\frac{<B>}{<A> - \lg <p>} - <C>", A=(co[0], 6), B=(co[1], 6), C=(_par(cat, co[2], 5), 5), p=v.get("p_bar")) if co else "", v.get("T"), "K")
        cat.add("vap-pb", cat.tr("Druck für $T_\\mathrm{b}$", "Pressure for $T_\\mathrm{b}$"), v.get("p_bar"), "bar", g, "p", digits=5, kind="input")
    v = r.get("collig")
    if v:
        cat.add("col-b", cat.tr("Molalität $b$", "Molality $b$"), v.get("b"), "mol/kg", gc, "b", kind="input")
        cat.add("col-i", "van-'t-Hoff-Faktor $i$" if cat.de else "van 't Hoff factor $i$", v.get("i"), "", gc, "i", kind="input")
        cat.desc("dtf", gc, r"\Delta T_{\mathrm{f}}", r"\Delta T_{\mathrm{f}} = i\,K_{\mathrm{f}}\,b", E(r"<i> \cdot <K> \cdot <b>", i=v.get("i"), K=v.get("Kf"), b=v.get("b")), v.get("dTf"), "K")
        cat.desc("dtb", gc, r"\Delta T_{\mathrm{b}}", r"\Delta T_{\mathrm{b}} = i\,K_{\mathrm{b}}\,b", E(r"<i> \cdot <K> \cdot <b>", i=v.get("i"), K=v.get("Kb"), b=v.get("b")), v.get("dTb"), "K")
        cat.add("col-Kf", r"$K_\mathrm{f}$", v.get("Kf"), "K·kg/mol", gc, r"K_{\mathrm{f}}", digits=3, kind="literature")
        cat.add("col-Kb", r"$K_\mathrm{b}$", v.get("Kb"), "K·kg/mol", gc, r"K_{\mathrm{b}}", digits=3, kind="literature")
        cat.add("col-Tf0", r"$T_\mathrm{f,0}$", v.get("Tf0"), "K", gc, r"T_{\mathrm{f},0}", digits=5, kind="literature")
        cat.add("col-Tb0", r"$T_\mathrm{b,0}$", v.get("Tb0"), "K", gc, r"T_{\mathrm{b},0}", digits=5, kind="literature")
        if v.get("dTf") is not None:
            cat.add("col-Tf", r"$T_\mathrm{f}$", v.get("Tf"), "K", gc, r"T_{\mathrm{f}}", r"T_{\mathrm{f}} = T_{\mathrm{f},0} - \Delta T_{\mathrm{f}}",
                    E(r"<a> - <b>", a=(v.get("Tf0"), 6), b=v.get("dTf")), digits=6)
        if v.get("dTb") is not None:
            cat.add("col-Tb", r"$T_\mathrm{b}$", v.get("Tb"), "K", gc, r"T_{\mathrm{b}}", r"T_{\mathrm{b}} = T_{\mathrm{b},0} + \Delta T_{\mathrm{b}}",
                    E(r"<a> + <b>", a=(v.get("Tb0"), 6), b=v.get("dTb")), digits=6)


def _spz_converted(cat, g, r):
    """Table value and its ionic strength for every constant that was converted or taken from another ionic strength."""
    items = [(f"beta{n}", r"\lg\beta_{" + str(n) + "}", s) for n, s in (r.get("src") or {}).items()]
    items += [(f"pka{n}", r"\mathrm{p}K_{\mathrm{a}," + str(n) + "}", s) for n, s in (r.get("lig_src") or {}).items()]
    if r.get("src_MHL"):
        items.append(("kmhl", r"\lg K_{\mathrm{MHL}}", r["src_MHL"]))
    for key, sym, s in items[:MAX_ITEMS]:
        if s.get("I_mode") in (None, "measured"):
            continue
        how = cat.tr("Tabellenwert", "table value")
        at = cat.tr("Ionenstärke des Tabellenwerts", "ionic strength of the table value")
        cat.add(f"spz-{key}-tab", f"${sym}$, {how}", s.get("value_src"), "", g, sym, digits=4, kind="literature")
        cat.add(f"spz-{key}-I", f"${sym}$, {at}", s.get("I"), "mol/L", g, "I", digits=3, kind="literature")


def _speciation(cat, r):
    if r.get("mode") == "multi":
        return _equilibria(cat, r)
    g = cat.g("spz")
    for n, v in list((r.get("betas") or {}).items())[:MAX_ITEMS]:
        cat.add(f"spz-beta{n}", r"$\lg\beta_{" + str(n) + "}$", v, "", g, r"\lg\beta_{" + str(n) + "}", digits=4, kind="literature")
    cat.add("spz-kmhl", r"$\lg K_\mathrm{MHL}$", r.get("K_MHL"), "", g, r"\lg K_{\mathrm{MHL}}", digits=4, kind="literature")
    for n, v in list((r.get("lig_steps") or {}).items())[:MAX_ITEMS]:
        cat.add(f"spz-pka{n}", r"p$K_\mathrm{a}$ " + cat.tr("Ligand", "ligand") + f" {n}", v, "", g, r"\mathrm{p}K_{\mathrm{a}}", digits=4, kind="literature")
    if r.get("I") is not None:
        cat.add("spz-I", cat.tr("Ionenstärke $I$ der Konstanten", "Ionic strength $I$ of the constants"), r["I"], "mol/L", g, "I", digits=3, kind="input")
        _spz_converted(cat, g, r)
    if r.get("pKw") is not None and r.get("I") is not None:
        cat.add("spz-pkw", r"p$K_\mathrm{w}$", r["pKw"], "", g, r"\mathrm{p}K_{\mathrm{w}}", digits=4, kind="literature")
    cat.add("spz-cM", r"$c_\mathrm{M}$", r.get("c_M"), "mol/L", g, r"c_{\mathrm{M}}", digits=3, kind="input")
    cat.add("spz-cL", r"$c_\mathrm{L}$", r.get("c_L"), "mol/L", g, r"c_{\mathrm{L}}", digits=3, kind="input")
    pts = r.get("points") or []
    cat.add("spz-rest", cat.tr("Grösster Rest der Massenbilanzen", "Largest mass-balance residual"), r.get("max_residual"), "", g, r"\varepsilon_{\max}",
            r"\varepsilon_{\max} = \max_{\mathrm{pH}} \max\left(\left|r_{\mathrm{M}}\right|, \left|r_{\mathrm{L}}\right|\right)",
            E(r"\max_{1 \le k \le <n>} \max\left(\left|r_{\mathrm{M},k}\right|, \left|r_{\mathrm{L},k}\right|\right)", n=len(pts)), digits=2)
    if not pts:
        return
    for k, r0 in enumerate(pts[0].get("rows") or []):
        n = r0["n"]
        lab = "M" if n == 0 else ("MHL" if n == "MHL" else ("ML" if n == 1 else f"ML_{{{n}}}"))
        fr = [(p["pH"], p["rows"][k]["frac"]) for p in pts if k < len(p.get("rows") or [])]
        if not fr:
            continue
        ph_m, a_m = max(fr, key=lambda x: x[1])
        cat.add(f"spz-{slug_n(n)}-max", cat.tr("Grösster Anteil ", "Largest fraction ") + r"$\mathrm{" + lab + "}$", 100 * a_m, "%", g, r"\alpha_{\max}",
                r"\alpha_{\max} = \max_{\mathrm{pH}} \alpha(\mathrm{pH})", E(r"\alpha(\mathrm{pH} = <p>)", p=(ph_m, 3)), digits=3)
        cat.add(f"spz-{slug_n(n)}-phmax", r"pH " + cat.tr("beim grössten Anteil ", "at the largest fraction ") + r"$\mathrm{" + lab + "}$", ph_m, "", g,
                r"\mathrm{pH}_{\max}", r"\mathrm{pH}_{\max} = \arg\max_{\mathrm{pH}} \alpha(\mathrm{pH})", digits=3)


_SUB_IN = str.maketrans("₀₁₂₃₄₅₆₇₈₉₋.", "0123456789-.")
_SUB_KEY = str.maketrans("₀₁₂₃₄₅₆₇₈₉₋", "0123456789m")       # H₋₂ and H₂ stay different keys


def sp_key(name) -> str:
    return slug_n(str(name).translate(_SUB_KEY))


def sp_math(name) -> str:
    """A species name of labcalc.equilibria (Cu₂(OH)₂, H₂(EDTA), Cu2+) as LaTeX math: \\mathrm{Cu_{2}(OH)_{2}}."""
    s = str(name)
    # with ^ the charge is marked; without it, digits after one element are the charge (Cu2+), in a longer formula the
    # last digit counts as charge only if another digit stands before it (NO3-, SO42-)
    m = (re.fullmatch(r"([A-Za-z0-9()]+)\^(\d*)([+-])", s) or re.fullmatch(r"([A-Z][a-z]?)(\d*)([+-])", s)
         or re.fullmatch(r"([A-Za-z0-9()]*\d)(\d)([+-])", s) or re.fullmatch(r"([A-Za-z0-9()]+)()([+-])", s))
    if m:
        s = re.sub(r"(\d+)", r"_{\1}", m.group(1)) + "^{" + m.group(2) + m.group(3) + "}"
    else:
        s = re.sub(r"[₀-₉₋.]*[₀-₉]", lambda k: "_{" + k.group(0).translate(_SUB_IN) + "}", s).replace("^", "")
    return r"\mathrm{" + re.sub(r"\s+", r"\\,", _latin(s).replace("%", "").replace("&", "").replace("#", "").replace("$", "")) + "}"


def _equilibria(cat, r):
    """Several metal ions and ligands with precipitation (labcalc.equilibria)."""
    g, gc = cat.g("spz"), cat.g("spk")
    at, Ms, Ls, sp, sd = r["at"], r["metals"], r["ligands"], r["species"], r["solids"]
    pH, tr = at["pH"], cat.tr
    here = tr(", pH der Auswertung", ", pH of the evaluation")
    if at["mode"] == "charge":
        cat.add("spm-ph", tr("pH der Auswertung (Ladungsbilanz)", "pH of the evaluation (charge balance)"), pH, "", g, r"\mathrm{pH}",
                r"\sum_j z_j c_j + [\mathrm{H^+}] - [\mathrm{OH^-}] + q = 0",
                r"\sum_j z_j c_j = " + cat.n(-at["counter"], 4) + r"\,\mathrm{mol\,L^{-1}} \Rightarrow \mathrm{pH} = " + cat.n(pH, 4))
    else:
        cat.add("spm-ph", tr("pH der Auswertung", "pH of the evaluation"), pH, "", g, r"\mathrm{pH}", kind="input")
        cat.add("spm-base", tr("Starke Base für diesen pH (negativ: Säure)", "Strong base for this pH (negative: acid)"), at["charge_needed"], "mol/L", g,
                r"c_{\mathrm{B}}", r"c_{\mathrm{B}} = -\left(\sum_j z_j c_j + [\mathrm{H^+}] - [\mathrm{OH^-}] + q\right)",
                E(r"-\left(<a> + <q>\right)", a=at["charge_rest"], q=(_par(cat, at["counter"]), 4)))
    cat.add("spm-i-ist", tr("Ionenstärke der gelösten Spezies", "Ionic strength of the dissolved species") + here, at["I"], "mol/L", g, "I",
            r"I = \frac{1}{2}\left(\sum_j z_j^2 c_j + [\mathrm{H^+}] + [\mathrm{OH^-}]\right)", digits=3)
    if r.get("I") is not None:
        cat.add("spm-i", tr("Ionenstärke $I$ der Konstanten", "Ionic strength $I$ of the constants"), r["I"], "mol/L", g, "I", digits=3, kind="input")
    cat.add("spm-pkw", r"p$K_\mathrm{w}$", r["pKw"], "", gc, r"\mathrm{p}K_{\mathrm{w}}", digits=4, kind="literature")
    for key, v, de, en in (("c-saeure", r["c_acid"], "Zugesetzte starke Säure", "Strong acid added"), ("c-base", r["c_base"], "Zugesetzte starke Base", "Strong base added")):
        if v:
            cat.add("spm-" + key, tr(de, en), v, "mol/L", g, "c", digits=3, kind="input")
    for i, (M, x) in enumerate(zip(Ms, at["metals"])):
        s, k = sp_math(M["name"]), "spm-" + slug_n(M["name"])
        lab = f": ${s}$"
        c = M["c"]
        cat.add(k + "-c", f"$c$ ${s}$", c, "mol/L", g, "c", digits=3, kind="input")
        cat.add(k + "-frei", tr("Frei", "Free") + lab + here, x["free"], "mol/L", g, "[" + s + "]",
                r"c = [\mathrm{M}] + \sum_j p_j c_j + \sum_k p_k n_k", "[" + s + "] = " + cat.n(x["free"], 3) + r"\,\mathrm{mol\,L^{-1}}", digits=3)
        cat.add(k + "-geloest", tr("Gelöst", "Dissolved") + lab + here, x["dissolved"], "mol/L", g, "S", r"S = [\mathrm{M}] + c_{\mathrm{OH}} + c_{\mathrm{L}}",
                E("<a> + <b> + <c>", a=(x["free"], 3), b=(x["hydroxo"], 3), c=(x["complexed"], 3)), digits=3)
        for q, de, en, sym in (("f_dissolved", "Anteil gelöst", "Fraction dissolved", "geloest"), ("f_precipitated", "Anteil gefällt", "Fraction precipitated", "gefaellt")):
            num = x["dissolved"] if q == "f_dissolved" else x["precipitated"]
            cat.add(f"{k}-{sym}-anteil", tr(de, en) + lab + here, 100 * x[q], "%", g, "f", r"f = \frac{c_i}{c}" + PCT, E(r"\frac{<a>}{<b>}" + PCT, a=(num, 4), b=(c, 4)), digits=4)
        cat.add(k + "-komplex-anteil", tr("Anteil an Liganden gebunden", "Fraction bound to ligands") + lab + here, 100 * x["complexed"] / c, "%", g, "f",
                r"f = \frac{c_{\mathrm{L}}}{c}" + PCT, E(r"\frac{<a>}{<b>}" + PCT, a=(x["complexed"], 4), b=(c, 4)), digits=4)
        cat.add(k + "-lgalpha", r"$\lg\alpha$" + lab + here, x["lg_alpha"], "", g, r"\lg\alpha", r"\lg\alpha = \lg\frac{S}{[\mathrm{M}]}",
                E(r"\lg\frac{<a>}{<b>}", a=(x["dissolved"], 3), b=(x["free"], 3)))
        z = r["summary"][i]
        for j, e in enumerate(z["onset"]):
            t = f" {j + 1}" if len(z["onset"]) > 1 else ""
            if not e[2]:
                cat.add(k + "-beginn", tr("pH, Beginn der Fällung", "pH, onset of precipitation") + t + lab, e[0], "", g, r"\mathrm{pH}", r"\lg\mathrm{IAP} = \lg K", digits=4,
                        eqn=r"\lg\mathrm{IAP}(\mathrm{pH} = " + cat.n(e[0], 4) + r") = \lg K")
            if not e[3]:
                cat.add(k + "-ende", tr("pH, Ende der Fällung", "pH, end of precipitation") + t + lab, e[1], "", g, r"\mathrm{pH}", r"\lg\mathrm{IAP} = \lg K", digits=4,
                        eqn=r"\lg\mathrm{IAP}(\mathrm{pH} = " + cat.n(e[1], 4) + r") = \lg K")
        for e in z.get("onset_bare") or []:
            if not e[2]:
                cat.add(k + "-beginn-ohne", tr("pH, Beginn der Fällung ohne Liganden", "pH, onset of precipitation without ligands") + lab, e[0], "", g, r"\mathrm{pH}",
                        r"\lg\mathrm{IAP} = \lg K", r"\lg\mathrm{IAP}(\mathrm{pH} = " + cat.n(e[0], 4) + r") = \lg K", digits=4)
        if z.get("masking") is not None:
            cat.add(k + "-geloest-ohne", tr("Gelöst ohne Liganden", "Dissolved without ligands") + lab + here, z["dissolved_bare"], "mol/L", g, "S_0",
                    r"S_0 = [\mathrm{M}] + c_{\mathrm{OH}}", "S_0 = " + cat.n(z["dissolved_bare"], 3) + r"\,\mathrm{mol\,L^{-1}}", digits=3)
            cat.add(k + "-maskierung", tr("Maskierungsfaktor", "Masking factor") + lab + here, z["masking"], "", g, r"S/S_0", r"F = \frac{S}{S_0}",
                    E(r"\frac{<a>}{<b>}", a=(x["dissolved"], 3), b=(z["dissolved_bare"], 3)), digits=3)
    for i, (L, x) in enumerate(zip(Ls, at["ligands"])):
        k, lab = "spm-" + slug_n(L["name"]), ": " + _txt(L["name"])
        cat.add(k + "-c", "$c$ " + _txt(L["name"]), L["c"], "mol/L", g, "c", digits=3, kind="input")
        cat.add(k + "-frei", tr("Freier Ligand (deprotoniert)", "Free ligand (deprotonated)") + lab + here, x["free"], "mol/L", g, r"[\mathrm{L}]",
                r"[\mathrm{L}] = \alpha_{\mathrm{L}}\,c_{\mathrm{L}}'", E(r"<a> \cdot <b>", a=(x["alpha"], 3), b=(x["unbound"], 3)), digits=3)
        for j, v in (L.get("pka") or {}).items():
            cat.add(f"{k}-pka{j}", r"p$K_\mathrm{a}$ " + _txt(L["name"]) + f" {j}", v, "", gc, r"\mathrm{p}K_{\mathrm{a}}", digits=4, kind="literature")
    for k, s in enumerate(sd):
        n = sp_math(s["name"])
        if at["solids"][k] > 0:
            cat.add("spm-n-" + sp_key(s["name"]), tr("Niederschlag ", "Precipitate ") + f"${n}$" + here, at["solids"][k], "mol/L", g, "n",
                    r"c_i = \sum_j \nu_{ij} c_j + \sum_k \nu_{ik} n_k", "n = " + cat.n(at["solids"][k], 4) + r"\,\mathrm{mol\,L^{-1}}", digits=4)
        if at["SI"]:
            cat.add("spm-si-" + sp_key(s["name"]), tr("Sättigungsindex ", "Saturation index ") + f"${n}$" + here, at["SI"][k], "", g, r"\mathrm{SI}",
                    r"\mathrm{SI} = \lg\mathrm{IAP} - \lg K",
                    E(r"<a> - <k>", a=(_par(cat, at["SI"][k] - s["lgb"]), 4), k=(_par(cat, -s["lgb"]), 4)), digits=3)
    for w in r["windows"]:
        for e in w["ranges"]:
            lab = f"${sp_math(w['precipitate'])}$ " + tr("gefällt, ", "precipitated, ") + f"${sp_math(w['dissolved'])}$ " + tr("gelöst", "dissolved")
            k = f"spm-fenster-{slug_n(w['precipitate'])}-{slug_n(w['dissolved'])}"
            q = r["targets"]
            eq = r"f_{\mathrm{s}} \ge " + cat.n(100 * q["precipitated"], 4) + r"\,\%,\ f_{\mathrm{aq}} \ge " + cat.n(100 * q["dissolved"], 4) + r"\,\%"
            for j, (suf, de, en) in enumerate((("von", "Trennfenster ab pH: ", "Separation window from pH: "), ("bis", "Trennfenster bis pH: ", "Separation window to pH: "))):
                edge = tr(" (Ende des gerechneten Bereichs)", " (end of the calculated range)") if e[2 + j] else ""
                cat.add(f"{k}-{suf}", tr(de, en) + lab + edge, e[j], "", g, r"\mathrm{pH}", eq, eq + r" \Rightarrow \mathrm{pH} = " + cat.n(e[j], 4), digits=4)
    for e in at["conditional"][:MAX_ITEMS]:
        cat.add("spm-kond-" + sp_key(e["species"]), tr("Konditionelle Konstante ", "Conditional constant ") + rf"$\lg\beta'({sp_math(e['species'])})$" + here,
                e["value"], "", g, r"\lg\beta'", r"\lg\beta' = \lg\beta - \lg\alpha_{\mathrm{M}} + n\,\lg\alpha_{\mathrm{L}}",
                E(r"<b> - <m> + <n> \cdot <l>", b=e["lgb"], m=e["lg_alpha_M"], n=int(e["n"]) if e["n"] == int(e["n"]) else e["n"], l=(_par(cat, e["lg_alpha_L"]), 4)), digits=4)
    for s in (sp + sd)[:4 * MAX_ITEMS]:
        if not s["src"]:
            continue
        solid = "form" in s
        sym = r"\lg\beta(" + sp_math(s["name"]) + (r"\,\mathrm{s}" if solid else "") + ")"
        own = any(x.get("I_mode") == "input" for x in s["src"])
        cat.add("spm-lgb-" + sp_key(s["name"]) + ("-s" if solid else ""), f"${sym}$", s["lgb"], "", gc, sym,
                digits=4, kind="input" if own else "literature")
    cat.add("spm-rest", tr("Grösster Rest der Massenbilanzen", "Largest mass-balance residual"), r["max_residual"], "", g, r"\varepsilon_{\max}",
            r"\varepsilon_{\max} = \max_{\mathrm{pH},\,i} \left|r_i\right|", digits=2)
    for i, M in enumerate(Ms):
        for k, s in enumerate(sp + sd):
            if s["metal"] != i:
                continue
            solid = k >= len(sp)
            fr = [(p["pH"], s["p"] * (p["solids"][k - len(sp)] if solid else p["c"][k]) / M["c"]) for p in r["points"]]
            ph_m, a_m = max(fr, key=lambda x: x[1])
            if a_m < 1e-4:
                continue
            base = "spm-" + sp_key(s["name"]) + ("-s" if solid else "")
            lab = f"${sp_math(s['name'])}$" + ("(s)" if solid else "")
            cat.add(base + "-max", tr("Grösster Anteil ", "Largest fraction ") + lab, 100 * a_m, "%", g, r"\alpha_{\max}",
                    r"\alpha_{\max} = \max_{\mathrm{pH}} \alpha(\mathrm{pH})", E(r"\alpha(\mathrm{pH} = <p>)", p=(ph_m, 3)), digits=3)
            cat.add(base + "-phmax", "pH " + tr("beim grössten Anteil ", "at the largest fraction ") + lab, ph_m, "", g,
                    r"\mathrm{pH}_{\max}", r"\mathrm{pH}_{\max} = \arg\max_{\mathrm{pH}} \alpha(\mathrm{pH})", digits=3)


_PLAIN = str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789" * 2)


def assay_names(items) -> list[str]:
    """Key of each determination for texts, tables and values: gehalt-cu, gehalt-ni, gehalt-cu-2."""
    out, seen = [], {}
    for it in items:
        s = slug_n(str(it.get("analyte") or "x").translate(_PLAIN)).lower()[:24]
        seen[s] = seen.get(s, 0) + 1
        out.append(f"gehalt-{s}" + (f"-{seen[s]}" if seen[s] > 1 else ""))
    return out


def _assay(cat, r):
    """Content determinations (labcalc.assay): ratio and constants, the steps of every run, statistics, tests, reagents."""
    items = [x for x in r["items"] if not x.get("error")]
    tr = cat.tr
    for it, k in ((x, x["key"]) for x in items):
        A, kind, q, u = it["analyte_tex"], it["kind"], it["quantity"], it["unit"]
        T = it.get("form_tex") or it.get("titrant_tex")
        R = it["excess_tex"] if it["back"] else T
        g = cat.g("as", it["name"] if it["name"].isascii() else "$" + A + "$")
        add = lambda s, lab, v, unit="", sym="", eq="", w="", d=4, kind="": cat.add(f"{k}-{s}", lab, v, unit, g, sym, eq, w, d, kind)      # noqa: E731
        dg = lambda key, d=5: (it.get("digits") or {}).get(key, d)                           # an input is printed with the digits typed      # noqa: E731
        # ---- ratios
        for s, x, (a_, b_), sy in (("verhaeltnis", it["ratio"], (A, R), "r"), ("verhaeltnis-rueck", it.get("ratio_back"), (it.get("excess_tex"), T), r"r_{\mathrm{R}}")):
            if not x:
                continue
            if x["how"] == "manual":
                add(s, tr("Stoffmengenverhältnis ", "Amount ratio ") + f"${a_}$ : ${b_}$", x["value"], "", sy, d=6, kind="input")
            else:
                num, den = ((x["n_a"], x["n_r"]) if x["how"] == "equations" else (x["text"], "1"))
                pa, pr = x.get("per_a", "1"), x.get("per_r", "1")
                w = E(r"\frac{<a>" + (" / <p>" if pa != "1" else "") + "}{<b>" + (" / <q>" if pr != "1" else "") + "}", a=_coef(num), b=_coef(den), p=_coef(pa), q=_coef(pr))
                add(s, tr("Stoffmengenverhältnis ", "Amount ratio ") + f"${a_}$ : ${b_}$", x["value"], "", sy, rf"{sy} = \frac{{n({a_})}}{{n({b_})}}", w, 6)
        # ---- constants and inputs
        need_M = q == "w" or it.get("by") == "m" or it.get("mean_m") is not None
        if need_M:
            add("m-analyt", f"$M({A})$", it["M_A"], "g/mol", "M", r"M = \sum_i n_i A_{\mathrm{r},i}", d=6)
        if kind == "gravimetry":
            add("m-form", f"$M({T})$", it["M_F"], "g/mol", r"M_{\mathrm{F}}", r"M_{\mathrm{F}} = \sum_i n_i A_{\mathrm{r},i}", d=6)
            add("faktor", tr("Gravimetrischer Faktor ", "Gravimetric factor ") + f"${A}$ / ${T}$", it["F"], "", "F", r"F = r\,\frac{M}{M_{\mathrm{F}}}",
                E(r"<r> \cdot \frac{<a>}{<b>}", r=(it["ratio"]["value"], 6), a=(it["M_A"], 6), b=(it["M_F"], 6)), 5)
        for s, key, unit, sy, de, en in (("c-titrant", "c_T", "mol/L", "c", "Nennkonzentration" if kind == "standard" else "Konzentration", "Nominal concentration" if kind == "standard" else "Concentration"),):
            if it.get(key) is not None:
                add(s, tr(de, en) + f" ${T}$", it[key], unit, sy, d=dg(key), kind="input")
        if it.get("f") not in (None, 1.0) and kind != "standard":
            add("titer", tr("Titer ", "Titre ") + f"${T}$", it["f"], "", "f", d=dg("f"), kind="input")
        for s, key, unit, sy, de, en in (("v-probeloesung", "V_s", "mL", r"V_{\mathrm{s}}", "Volumen der Probelösung", "Volume of the sample solution"),
                                         ("v-aliquot", "V_a", "mL", r"V_{\mathrm{a}}", "Aliquot", "Aliquot"), ("v-probe", "V_P", "mL", r"V_{\mathrm{P}}", "Probevolumen", "Sample volume"),
                                         ("c-reagenz", "c_R", "mol/L", r"c_{\mathrm{R}}", "Konzentration des Reagenzes", "Concentration of the reagent"),
                                         ("v-reagenz", "V_R", "mL", r"V_{\mathrm{R}}", "Volumen des Reagenzes", "Volume of the reagent"),
                                         ("c-urtiter", "c_S", "mol/L", r"c_{\mathrm{S}}", "Konzentration der Urtiterlösung", "Concentration of the standard solution"),
                                         ("v-urtiter", "V_S", "mL", r"V_{\mathrm{S}}", "Volumen der Urtiterlösung", "Volume of the standard solution")):
            if it.get(key) is not None:
                add(s, tr(de, en), it[key], unit, sy, d=dg(key), kind="input")
        if kind == "standard" and it["P"] != 100:
            add("reinheit", tr("Reinheit des Urtiters", "Purity of the primary standard"), it["P"], "%", "P", d=dg("P"), kind="input")
        if it["blank"]:
            add("blindwert", tr("Blindwert", "Blank"), it["blank"], "g" if kind == "gravimetry" else "mL", r"m_{\mathrm{b}}" if kind == "gravimetry" else r"V_{\mathrm{b}}", d=dg("blank", 4), kind="input")
        runs, masses = it["runs"][:MAX_ITEMS], {x["m_s"] for x in it["runs"]}
        if len(masses) == 1 and None not in masses:
            add("einwaage", tr("Einwaage", "Sample mass"), masses.copy().pop(), "g", r"m_{\mathrm{P}}", d=((runs[0].get("digits") or {}).get("m_s") or (5,))[0], kind="input")
        # ---- runs
        c, f, rr, al = it.get("c_T"), it.get("f") or 1.0, it["ratio"]["value"], it["V_s"] / it["V_a"] if it.get("V_s") else 1.0
        fe, fw = (r"f\,c", "<f> \\cdot <c>") if f != 1 else ("c", "<c>")
        ale, alw = (r"\,\frac{V_{\mathrm{s}}}{V_{\mathrm{a}}}", r" \cdot \frac{<Vs>}{<Va>}") if it.get("V_s") else ("", "")
        dve, dvw = (r"\left(V - V_{\mathrm{b}}\right)", r"\left(<V> - <Vb>\right)") if it["blank"] and kind != "gravimetry" else ("V", "<V>")
        for x in runs:
            h = tr("Bestimmung ", "Run ") + _txt(x["name"])
            i = x["i"]
            rd = lambda key, d=5, x=x: ((x.get("digits") or {}).get(key) or (d,))[0] or d     # noqa: E731
            common = dict(Vs=(it.get("V_s"), dg("V_s")), Va=(it.get("V_a"), dg("V_a")))
            if len(masses) > 1:
                add(f"{i}-einwaage", h + tr(": Einwaage", ": sample mass"), x["m_s"], "g", r"m_{\mathrm{P}}", d=rd("m_s"), kind="input")
            if kind == "gravimetry":
                if x["tare"]:
                    add(f"{i}-auswaage", h + tr(": Auswaage", ": weighed form"), x["x"], "g", r"m_{\mathrm{F}}", r"m_{\mathrm{F}} = m_{\mathrm{voll}} - m_{\mathrm{leer}}" if cat.de else
                        r"m_{\mathrm{F}} = m_{\mathrm{full}} - m_{\mathrm{empty}}", E("<a> - <b>", a=(x["gross"], rd("gross", 7)), b=(x["tare"], rd("tare", 7))), _sig_dec(x))
                else:
                    add(f"{i}-auswaage", h + tr(": Auswaage", ": weighed form"), x["x"], "g", r"m_{\mathrm{F}}", d=_sig_dec(x), kind="input")
                dm, dmw = (r"\left(m_{\mathrm{F}} - m_{\mathrm{b}}\right)", r"\left(<x> - <mb>\right)") if it["blank"] else (r"m_{\mathrm{F}}", "<x>")
                add(f"{i}-n", h + f": $n({A})$", x["n"], "mmol", "n", rf"n = 1000\,r\,\frac{{{dm}}}{{M_{{\mathrm{{F}}}}}}" + ale,
                    E(rf"1000 \cdot <r> \cdot \frac{{{dmw}}}{{<M>}}" + alw, r=(rr, 6), x=(x["x"], _sig_dec(x)), mb=(it["blank"], dg("blank", 4)), M=(it["M_F"], 6), **common), 5)
            else:
                add(f"{i}-v", h + tr(": Verbrauch", ": volume of titrant"), x["x"], "mL", "V", d=rd("x"), kind="input")
            if kind == "standard":
                pe, pw = (r"\,P", r" \cdot <P>") if it["P"] != 100 else ("", "")
                ia, iw = (r"\,\frac{V_{\mathrm{a}}}{V_{\mathrm{s}}}", r" \cdot \frac{<Va>}{<Vs>}") if it.get("V_s") else ("", "")
                if it["by"] == "m":
                    e1, w1 = rf"n_{{\mathrm{{S}}}} = 1000\,\frac{{m{pe}}}{{M}}{ia}", E(rf"1000 \cdot \frac{{<m>{pw}}}{{<M>}}{iw}", m=(x["m_s"], rd("m_s")), P=(it["P"] / 100, dg("P")), M=(it["M_A"], 6), **common)
                else:
                    e1, w1 = rf"n_{{\mathrm{{S}}}} = c_{{\mathrm{{S}}}}\,V_{{\mathrm{{S}}}}{pe}{ia}", E(rf"<c> \cdot <V>{pw}{iw}", c=(it["c_S"], dg("c_S")), V=(it["V_S"], dg("V_S")), P=(it["P"] / 100, dg("P")), **common)
                add(f"{i}-n", h + f": $n({A})$", x["n_S"], "mmol", r"n_{\mathrm{S}}", e1, w1, 5)
                add(f"{i}-c", h + f": $c({T})$", x["y"], "mol/L", "c", rf"c = \frac{{n_{{\mathrm{{S}}}}}}{{r\,{dve}}}",
                    E(rf"\frac{{<n>}}{{<r> \cdot {dvw}}}", n=(x["n_S"], 5), r=(rr, 6), V=(x["x"], rd("x")), Vb=(it["blank"], dg("blank"))), 5)
                continue
            if kind == "titration":
                vals = dict(c=(c, dg("c_T")), f=(f, dg("f")), V=(x["x"], rd("x")), Vb=(it["blank"], dg("blank")), r=(rr, 6), **common)
                if it["back"]:
                    rb = it["ratio_back"]["value"]
                    add(f"{i}-n-reagenz", h + f": $n({R})$ " + tr("verbraucht", "consumed"), x["n_R"], "mmol", r"n_{\mathrm{R}}",
                        rf"n_{{\mathrm{{R}}}} = r_{{\mathrm{{R}}}}\,{fe}\left(V_{{\mathrm{{b}}}} - V\right)" if it["blank_given"] else
                        rf"n_{{\mathrm{{R}}}} = c_{{\mathrm{{R}}}}\,V_{{\mathrm{{R}}}} - r_{{\mathrm{{R}}}}\,{fe}\,V",
                        E(rf"<q> \cdot {fw} \cdot \left(<Vb> - <V>\right)" if it["blank_given"] else rf"<cR> \cdot <VR> - <q> \cdot {fw} \cdot <V>",
                          q=(rb, 6), cR=(it.get("c_R"), dg("c_R")), VR=(it.get("V_R"), dg("V_R")), **vals), 5)
                    en, wn = r"n = r\,n_{\mathrm{R}}" + ale, E("<r> \\cdot <n>" + alw, n=(x["n_R"], 5), **vals)
                else:
                    en, wn = rf"n = r\,{fe}\,{dve}" + ale, E(rf"<r> \cdot {fw} \cdot {dvw}" + alw, **vals)
                add(f"{i}-n", h + f": $n({A})$", x["n"], "mmol", "n", en, wn, 5)
            add(f"{i}-m", h + f": $m({A})$", x["m"], "g", "m", r"m = \frac{n\,M}{1000}", E(r"\frac{<n> \cdot <M>}{1000}", n=(x["n"], 5), M=(it["M_A"], 6)), 5)
            if q == "w":
                add(f"{i}-w", h + f": $w({A})$", x["y"], "%", "w", r"w = \frac{m}{m_{\mathrm{P}}} " + PCT, E(r"\frac{<m>}{<s>} " + PCT, m=(x["m"], 5), s=(x["m_s"], rd("m_s"))), 5)
            elif q == "c":
                add(f"{i}-c", h + f": $c({A})$", x["y"], "mol/L", "c", r"c = \frac{n}{V_{\mathrm{P}}}", E(r"\frac{<n>}{<V>}", n=(x["n"], 5), V=(it["V_P"], 5)), 5)
                add(f"{i}-beta", h + rf": $\beta({A})$", x["beta"], "g/L", r"\beta", r"\beta = \frac{1000\,m}{V_{\mathrm{P}}}", E(r"\frac{1000 \cdot <m>}{<V>}", m=(x["m"], 5), V=(it["V_P"], 5)), 5)
        # ---- statistics of the runs that count
        use = [x for x in it["runs"] if not x["off"]]
        sy = {"w": "w", "c": "c", "n": "n", "c_T": "c"}[q]
        rep_stats(cat, k, f"${sy}({T if q == 'c_T' else A})$", [x["y"] for x in use], u, sy, g, 5)
        add("anzahl", tr("Anzahl Bestimmungen", "Number of runs"), len(use), "", "n", kind="input")
        if it.get("mean_beta") is not None and len(use) > 1:
            add("beta-mittel", rf"$\beta({A})$: " + tr("Mittelwert", "mean"), it["mean_beta"], "g/L", r"\bar{\beta}", r"\bar{\beta} = \frac{1}{n}\sum_{i=1}^{n} \beta_i",
                E(r"\frac{<s>}{<n>}", s=(sum(x["beta"] for x in use), 6), n=len(use)), 5)
        if it.get("titer"):
            add("titer", tr("Titer ", "Titre ") + f"${T}$", it["titer"], "", "f", r"f = \frac{\bar{c}}{c_{\mathrm{nom}}}", E(r"\frac{<a>}{<b>}", a=(it["mean"], 6), b=(it["c_T"], 5)), 5)
        st = it["stats"]
        if st["s"] is not None:
            add("streuung-grenze", tr("Grenze der relativen Standardabweichung", "Limit of the relative standard deviation"), it["max_rsd"], "%", r"s_{\mathrm{r,max}}",
                d=dg("max_rsd", 2), kind="input")
        d = it.get("reference")
        if d:
            add("sollwert", tr("Sollwert", "Reference value"), d["value"], u, "x_0", d=dg("reference"), kind="input")
            add("wiederfindung", tr("Wiederfindung", "Recovery"), d["recovery"], "%", "R", rf"R = \frac{{\bar{{{sy}}}}}{{x_0}} " + PCT, E(r"\frac{<a>}{<b>} " + PCT, a=(it["mean"], 5), b=(d["value"], 5)), 4)
            add("abweichung", tr("Abweichung vom Sollwert", "Deviation from the reference value"), d["diff"], u, r"\Delta", rf"\Delta = \bar{{{sy}}} - x_0",
                E("<a> - <b>", a=(it["mean"], 6), b=(d["value"], 6)), 3)
            if d["t"] is not None:
                add("t", tr("t-Test gegen den Sollwert: ", "t test against the reference value: ") + "$t$", d["t"], "", "t", r"t = \frac{\left|\Delta\right|\sqrt{n}}{s}",
                    E(r"\frac{<d> \cdot \sqrt{<n>}}{<s>}", d=(abs(d["diff"]), 4), n=st["n"], s=(st["s"], 4)), 3)
                add("t-krit", tr("t-Test: kritischer Wert (95 %)", "t test: critical value (95 %)"), d["t_crit"], "", r"t_{\mathrm{krit}}" if cat.de else r"t_{\mathrm{crit}}",
                    (r"t_{\mathrm{krit}}" if cat.de else r"t_{\mathrm{crit}}") + " = t_{" + ("0{,}95" if cat.de else "0.95") + r";\,n-1}", d=4)
        for x in it.get("reagents") or []:
            s, t = "reagenz-" + slug_n(x["species"].translate(_PLAIN)).lower(), "$" + x["tex"] + "$"
            add(s + "-n", tr("Zugegeben: ", "Added: ") + t, x["n"], "mmol", "n", d=max(x.get("digits") or 4, 4), kind="input")
            add(s + "-bedarf", tr("Gebraucht: ", "Needed: ") + t, x["need"], "mmol", r"n_{\min}", r"n_{\min} = \nu\,n_{\max}", E(r"<a> \cdot <b>", a=(x["per"], 6), b=(x["n_max"], 5)))
            add(s + "-faktor", tr("Überschuss: ", "Excess: ") + t, x["factor"], "", "k", r"k = \frac{n}{n_{\min}}", E(r"\frac{<a>}{<b>}", a=x["n"], b=x["need"]), 3)
            add(s + "-umsetzbar", tr("Höchstens umsetzbar mit ", "Can convert at most, ") + t, x["can"], "mmol", r"n_{\mathrm{A,max}}", r"n_{\mathrm{A,max}} = \frac{n}{\nu}", E(r"\frac{<a>}{<b>}", a=x["n"], b=(x["per"], 6)))
            if x.get("m_can") is not None:
                add(s + "-auswaage-max", tr("Grösste mögliche Auswaage mit ", "Heaviest possible precipitate with ") + t, x["m_can"], "g", r"m_{\mathrm{F,max}}",
                    r"m_{\mathrm{F,max}} = \frac{n\,M_{\mathrm{F}}}{\nu\,r}", E(r"\frac{<a> \cdot <M>}{1000 \cdot <b> \cdot <r>}", a=x["n"], M=(it["M_F"], 6), b=(x["per"], 6), r=(it["ratio"]["value"], 6)))
            if x.get("need_ref") is not None:
                mp = max((y["m_s"] for y in it["runs"] if y["m_s"] is not None), default=None)
                ia, iw = (r"\,\frac{V_{\mathrm{a}}}{V_{\mathrm{s}}}", r" \cdot \frac{<Va>}{<Vs>}") if it.get("V_s") else ("", "")
                e0, w0 = {"w": (r"\frac{10\,x_0\,m_{\mathrm{P}}}{M}", r"\frac{10 \cdot <x> \cdot <m>}{<M>}"), "c": (r"x_0\,V_{\mathrm{P}}", r"<x> \cdot <VP>")}.get(q, ("x_0", "<x>"))
                add(s + "-bedarf-soll", tr("Für den Sollwert gebraucht: ", "Needed for the reference value: ") + t, x["need_ref"], "mmol", r"n_{0}", r"n_0 = \nu\," + e0 + ia,
                    E(r"<a> \cdot " + w0 + iw, a=(x["per"], 6), x=(d["value"], 5), m=(mp, 5), M=(it["M_A"], 6), VP=(it.get("V_P"), 5), Va=(it.get("V_a"), 5), Vs=(it.get("V_s"), 5)))
                add(s + "-faktor-soll", tr("Überschuss beim Sollwert: ", "Excess at the reference value: ") + t, x["factor_ref"], "", "k_0", r"k_0 = \frac{n}{n_0}",
                    E(r"\frac{<a>}{<b>}", a=x["n"], b=x["need_ref"]), 3)
    t = r.get("total")
    if t:
        g = cat.g("as")
        ws = [x["mean"] for x in items if x["quantity"] == "w"]
        cat.add("gehalt-summe", tr("Summe der Massenanteile", "Sum of the mass fractions"), t["sum"], "%", g, r"\sum w", r"\sum w = \sum_j \bar{w}_j", _plus(cat, ws, 5) and E(_plus(cat, ws, 5)), 5)
        cat.add("gehalt-rest", tr("Rest zu 100 %", "Remainder to 100 %"), t["rest"], "%", g, r"w_{\mathrm{Rest}}" if cat.de else r"w_{\mathrm{rest}}",
                (r"w_{\mathrm{Rest}}" if cat.de else r"w_{\mathrm{rest}}") + r" = 100\,\% - \sum w", E(r"100\,\% - <s>\,\%", s=(t["sum"], 5)), 4)


def _sig_dec(x) -> int:
    """Significant digits of a weighed difference: as many decimals as the better of the two weighings (at least 2 digits)."""
    g = (x.get("digits") or {}).get("x")
    if not g or not x["x"]:
        return 5
    return min(max(int(math.floor(math.log10(abs(x["x"])) + 1e-12)) + 1 + g[1], 2), 9)


def slug_n(n) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", str(n)) or "x"


# ----------------------------------------------------------------------------- kinetics
_LAW = {0: r"c = c_0 - k\,t", 1: r"c = c_0\,\mathrm{e}^{-k t}", 2: r"c = \frac{c_0}{1 + k\,c_0\,t}"}
_HALF = {0: r"t_{1/2} = \frac{c_0}{2 k}", 1: r"t_{1/2} = \frac{\ln 2}{k}", 2: r"t_{1/2} = \frac{1}{k\,c_0}"}
_R2 = r"R^2 = 1 - \frac{\sum_i \left(y_i - \hat{y}_i\right)^2}{\sum_i \left(y_i - \bar{y}\right)^2}"
_SFIT = r"s = \sqrt{\frac{\sum_i \left(y_i - \hat{y}_i\right)^2}{n - 2}}"
_LN_LAW = {0: "c", 1: r"\ln c", 2: "1/c"}


def _kinetics(cat, res, used):
    for j, item in enumerate(res.get("kinetics") or [], 1):
        kind, r = item["kind"], item["result"]
        b = f"kin{j}"
        name = _txt(str(r.get("label_user"))) if r.get("label_user") else ""
        if kind == "flame":
            _flame(cat, b, j, r, used)
        elif kind == "arrhenius":
            _arrhenius(cat, b, j, r, name, used)
        elif kind == "eyring":
            _eyring(cat, b, j, r, name, used)
        elif kind == "order":
            _order(cat, b, j, r, name, used)
        elif kind == "sim":
            _sim(cat, b, j, r, used, item.get("req") or {})


_K_EQ = {0: r"k = -b,\quad c = a + b\,t", 1: r"k = -b,\quad \ln c = a + b\,t", 2: r"k = b,\quad \frac{1}{c} = a + b\,t"}


@_quiet(None)
def _fit_nums(r):
    """Sums of the straight-line fit, from the points the fit returned (labcalc.kinetics.linfit)."""
    pts = r.get("points") or []
    n = len(pts)
    if n < 3:
        return None
    xs, ys, res = [p["x"] for p in pts], [p["y"] for p in pts], [p["res"] for p in pts]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else None
    return {"n": n, "mx": mx, "my": my, "sxx": sxx, "b": b, "a": my - b * mx if b is not None else None,
            "ssr": sum(e * e for e in res), "syy": sum((y - my) ** 2 for y in ys)}


def _fit_common(cat, b, g, r, lin):
    f = _fit_nums(r) or {}
    cat.add(f"{b}-r2", "$R^2$", r.get("r2"), "", g, "R^2", _R2 + r",\quad y = " + lin,
            E(r"1 - \frac{<a>}{<b>}", a=(f.get("ssr"), 4), b=(f.get("syy"), 5)), digits=5)
    cat.add(f"{b}-s", cat.tr("Reststreuung $s$", "Residual standard deviation $s$"), r.get("s"), "", g, "s", _SFIT,
            E(r"\sqrt{\frac{<a>}{<m>}}", a=(f.get("ssr"), 4), m=(f["n"] - 2) if f else None), digits=3)
    cat.add(f"{b}-n", cat.tr("Messpunkte $n$", "Data points $n$"), r.get("n"), "", g, "n", kind="count")
    rng = r.get("T_range") or []
    if len(rng) == 2:
        cat.add(f"{b}-T1", r"$T_\mathrm{min}$", rng[0], "K", g, r"T_{\min}", r"T_{\min} = \min_i T_i", E(r"\min_{1 \le i \le <n>} T_i", n=r.get("n")), digits=5)
        cat.add(f"{b}-T2", r"$T_\mathrm{max}$", rng[1], "K", g, r"T_{\max}", r"T_{\max} = \max_i T_i", E(r"\max_{1 \le i \le <n>} T_i", n=r.get("n")), digits=5)


def _arrhenius(cat, b, j, r, name, used):
    g = cat.g("kin", "Arrhenius" + (f" ({name})" if name else "") + f" {j}")
    f = _fit_nums(r) or {}
    R_ = (KIN.R, 7)
    cat.desc(_take(used, f"Ea-{j}"), g, r"E_{\mathrm{a}}", r"E_{\mathrm{a}} = -\frac{b\,R}{1000},\quad \ln k = \ln A + \frac{b}{T}",
             E(r"-\frac{<b> \cdot <R>}{1000}", b=f.get("b"), R=R_), r.get("Ea_kJ"), "kJ/mol")
    cat.desc(_take(used, f"A-{j}"), g, "A", r"A = \mathrm{e}^{\ln A}", E(r"\mathrm{e}^{<a>}", a=(r.get("lnA"), 6)), r.get("A"), r.get("unit_k") or "")
    ub = f["ssr"] / (f["n"] - 2) / f["sxx"] if f and f.get("sxx") and f["n"] > 2 else None
    ub = math.sqrt(ub) if ub is not None else None
    cat.add(f"{b}-uEa", r"$u(E_\mathrm{a})$", r.get("u_Ea_kJ"), "kJ/mol", g, r"u(E_{\mathrm{a}})", r"u(E_{\mathrm{a}}) = \frac{u(b)\,R}{1000}",
            E(r"\frac{<u> \cdot <R>}{1000}", u=(ub, 3), R=R_), digits=2)
    cat.add(f"{b}-lnA", r"$\ln A$", r.get("lnA"), "", g, r"\ln A", r"\ln A = a,\quad \ln k = a + \frac{b}{T}",
            E(r"<y> - <b> \cdot <x>", y=f.get("my"), b=f.get("b"), x=f.get("mx")), digits=4)
    cat.add(f"{b}-ulnA", r"$u(\ln A)$", r.get("u_lnA"), "", g, r"u(\ln A)",
            r"u(\ln A) = s\,\sqrt{\frac{1}{n} + \frac{\bar{x}^2}{\sum_i \left(x_i - \bar{x}\right)^2}}",
            E(r"<s> \cdot \sqrt{\frac{1}{<n>} + \frac{<x>^2}{<q>}}", s=(r.get("s"), 3), n=f.get("n"), x=f.get("mx"), q=f.get("sxx")), digits=2)
    cat.add(f"{b}-uA", "$u(A)$", r.get("u_A"), r.get("unit_k") or "", g, "u(A)", r"u(A) = A\,u(\ln A)",
            E(r"<A> \cdot <u>", A=r.get("A"), u=(r.get("u_lnA"), 3)), digits=2)
    _fit_common(cat, b, g, r, r"\ln k")


def _eyring(cat, b, j, r, name, used):
    g = cat.g("kin", "Eyring" + (f" ({name})" if name else "") + f" {j}")
    f = _fit_nums(r) or {}
    R_ = (KIN.R, 7)
    cat.desc(_take(used, f"dHact-{j}"), g, r"\Delta H^\ddagger", r"\Delta H^\ddagger = -\frac{b\,R}{1000},\quad \ln\frac{k}{T} = a + \frac{b}{T}",
             E(r"-\frac{<b> \cdot <R>}{1000}", b=f.get("b"), R=R_), r.get("dH_kJ"), "kJ/mol")
    cat.desc(_take(used, f"dSact-{j}"), g, r"\Delta S^\ddagger", r"\Delta S^\ddagger = \left(a - \ln\frac{k_{\mathrm{B}}}{h}\right) R",
             E(r"\left(<a> - \ln\frac{<k>}{<h>}\right) \cdot <R>", a=f.get("a"), k=(KIN.KB, 7), h=(KIN.H, 7), R=R_), r.get("dS_J"), "J/(mol·K)")
    ub = math.sqrt(f["ssr"] / (f["n"] - 2) / f["sxx"]) if f and f.get("sxx") and f["n"] > 2 else None
    cat.add(f"{b}-uH", r"$u(\Delta H^\ddagger)$", r.get("u_dH_kJ"), "kJ/mol", g, r"u(\Delta H^\ddagger)", r"u(\Delta H^\ddagger) = \frac{u(b)\,R}{1000}",
            E(r"\frac{<u> \cdot <R>}{1000}", u=(ub, 3), R=R_), digits=2)
    ua = None
    if f and f.get("sxx") and number(r.get("s")) is not None:
        ua = r["s"] * math.sqrt(1 / f["n"] + f["mx"] ** 2 / f["sxx"])
    cat.add(f"{b}-uS", r"$u(\Delta S^\ddagger)$", r.get("u_dS_J"), "J/(mol·K)", g, r"u(\Delta S^\ddagger)", r"u(\Delta S^\ddagger) = u(a)\,R",
            E(r"<u> \cdot <R>", u=(ua, 3), R=R_), digits=2)
    _fit_common(cat, b, g, r, r"\ln(k/T)")


@_quiet(None)
def _order_fit_nums(r, f):
    """The straight-line fit of this order, run again with the function that produced it, for its sums."""
    try:
        fn = KIN._FORMS[f["order"]][1]
        lf = KIN.linfit(r["t"], [fn(v) for v in r["c"]])
    except _ERR:
        return None
    ys = [fn(v) for v in r["c"]]
    my = sum(ys) / len(ys)
    mt = sum(r["t"]) / len(r["t"])
    return {"ssr": sum(e * e for e in lf["residuals"]), "syy": sum((y - my) ** 2 for y in ys), "s": lf["s"],
            "stt": sum((t - mt) ** 2 for t in r["t"]), "a": lf["intercept"]}


def _order(cat, b, j, r, name, used):
    g = cat.g("kin", cat.tr("Ordnung", "Order") + (f" ({name})" if name else "") + f" {j}")
    fits = r.get("fits") or []
    best = next((f for f in fits if f.get("valid") and f["order"] == r["best"]), None)
    rms = [f for f in fits if f.get("valid")]
    wbest = (r"n = \arg\min\left(" + r";\,".join(r"\mathrm{RMS}_{%d} = %s" % (f["order"], cat.n(f["rms_c"], 3)) for f in rms) + r"\right) = " + str(r.get("best"))) if rms else ""
    cat.desc(_take(used, (f"ordnung-{j}" if cat.de else f"order-{j}")), g, "n", r"n = \arg\min_{n \in \{0,1,2\}} \mathrm{RMS}_n", wbest, r.get("best"), "")
    k_w = lambda f: E(r"-<b>", b=-f["k"]) if f["order"] < 2 else E("<b>", b=f["k"])       # noqa: E731
    if best:
        cat.desc(_take(used, f"k-{j}"), g, "k", _K_EQ.get(best["order"], ""), k_w(best), best.get("k"), r.get("unit_k") or "")
    for f in fits:
        if not f.get("valid"):
            continue
        o = f["order"]
        h = cat.tr(f"Ordnung {o}", f"order {o}")
        ob = f"{b}-o{o}"
        unit = (r.get("unit_k") or "") if f is best else ""
        nums = _order_fit_nums(r, f) or {}
        if f is not best:
            cat.add(f"{ob}-k", f"$k$ ({h})", f.get("k"), unit, g, "k", _K_EQ.get(o, ""), k_w(f))
        cat.add(f"{ob}-uk", f"$u(k)$ ({h})", f.get("u_k"), unit, g, "u(k)", r"u(k) = \frac{s}{\sqrt{\sum_i \left(t_i - \bar{t}\right)^2}}",
                E(r"\frac{<s>}{\sqrt{<q>}}", s=(nums.get("s"), 3), q=nums.get("stt")), digits=2)
        c0 = f.get("c0")
        ec0 = {0: "c_0 = a", 1: r"c_0 = \mathrm{e}^{a}", 2: r"c_0 = \frac{1}{a}"}.get(o, "")
        wc0 = {0: "", 1: E(r"\mathrm{e}^{<a>}", a=nums.get("a")), 2: E(r"\frac{1}{<a>}", a=nums.get("a"))}.get(o, "")
        cat.add(f"{ob}-c0", f"$c_0$ ({h})", c0, "", g, "c_0", ec0, wc0, digits=4)
        cat.add(f"{ob}-r2", f"$R^2$ ({h})", f.get("r2"), "", g, "R^2", _R2 + r",\quad y = " + _LN_LAW.get(o, "c"),
                E(r"1 - \frac{<a>}{<b>}", a=(nums.get("ssr"), 4), b=(nums.get("syy"), 5)), digits=5)
        res_c = f.get("residuals_c") or []
        cat.add(f"{ob}-rms", f"RMS ({h})", f.get("rms_c"), "", g, r"\mathrm{RMS}",
                r"\mathrm{RMS} = \sqrt{\frac{1}{n}\sum_i \left(c_i - \hat{c}_i\right)^2}",
                E(r"\sqrt{\frac{<a>}{<n>}}", a=(_try(lambda: sum(e * e for e in res_c)), 4), n=len(res_c)), digits=3)
        kv, thw = f.get("k"), ""
        if o == 0:
            thw = E(r"\frac{<c>}{2 \cdot <k>}", c=c0, k=kv)
        elif o == 1:
            thw = E(r"\frac{\ln 2}{<k>}", k=kv)
        elif o == 2:
            thw = E(r"\frac{1}{<k> \cdot <c>}", c=c0, k=kv)
        cat.add(f"{ob}-th", r"$t_{1/2}$ (" + h + ")", f.get("t_half"), "", g, r"t_{1/2}", _HALF.get(o, ""), thw)
    cat.add(f"{b}-n", cat.tr("Messpunkte $n$", "Data points $n$"), len(r.get("t") or []), "", g, "n", kind="count")
    stats(cat, f"{b}-c", "$c$", cat.g("kin", cat.tr("Verlauf", "course") + f" {j}"), r.get("t"), r.get("c"), "c", "t", measured=r.get("kind") == "c")


@_quiet(None)
def _k_from_ea(req):
    """k(T) when the simulation took it from E_a (labcalc.kinetics.k_at): (eq, worked equation) or None."""
    Ea, T = _num(req.get("Ea")), _num(req.get("T"))
    if Ea is None or T is None:
        return None
    A_, kr, Tr = _num(req.get("A")), _num(req.get("k_ref")), _num(req.get("T_ref"))
    if A_ is not None:
        return r"k = A\,\exp\left(-\frac{E_{\mathrm{a}} \cdot 1000}{R\,T}\right)", E(r"<A> \cdot \exp\left(-\frac{<E> \cdot 1000}{<R> \cdot <T>}\right)", A=A_, E=Ea, R=(KIN.R, 7), T=T)
    if kr is not None and Tr:
        return (r"k = k_{\mathrm{ref}}\,\exp\left(-\frac{E_{\mathrm{a}} \cdot 1000}{R}\left(\frac{1}{T} - \frac{1}{T_{\mathrm{ref}}}\right)\right)",
                E(r"<k> \cdot \exp\left(-\frac{<E> \cdot 1000}{<R>}\left(\frac{1}{<T>} - \frac{1}{<S>}\right)\right)", k=kr, E=Ea, R=(KIN.R, 7), T=T, S=Tr))
    return None


def _sim(cat, b, j, r, used, req=None):
    req = req or {}
    g = cat.g("sim", str(j))
    mod = str(r.get("model"))
    from_ea = _k_from_ea(req)
    k_name = "k" if "k" in KIN.MODELS.get(mod, ("", []))[1] else "k1"
    for k_, v in list((r.get("params") or {}).items())[:MAX_ITEMS]:
        sym = r"\mathrm{" + re.sub(r"[^A-Za-z0-9]", "", str(k_)) + "}"
        if from_ea and k_ == k_name:
            cat.add(f"{b}-p-{k_}", f"{_txt(str(k_))}", v, "", g, sym, from_ea[0], from_ea[1])
        else:
            cat.add(f"{b}-p-{k_}", f"{_txt(str(k_))}", v, "", g, sym, kind="input")
    p_ = r.get("params") or {}
    if r.get("t_half"):
        kv, c0 = p_.get("k"), p_.get("a0")
        tw = {"0": E(r"\frac{<c>}{2 \cdot <k>}", c=c0, k=kv), "1": E(r"\frac{\ln 2}{<k>}", k=kv), "2": E(r"\frac{1}{<k> \cdot <c>}", k=kv, c=c0)}.get(mod, "")
        cat.desc(_take(used, f"thalb-{j}" if cat.de else f"thalf-{j}"), g, r"t_{1/2}", _HALF.get(int(mod), "") if mod in ("0", "1", "2") else "", tw, r["t_half"], "")
    same = abs(p_.get("k1", 0) - p_.get("k2", 0)) <= 1e-12 * max(p_.get("k1", 0), p_.get("k2", 0))
    cat.add(f"{b}-tb", r"$t(B_\mathrm{max})$", r.get("t_Bmax"), "", g, r"t_{\max}",
            r"t_{\max} = \frac{1}{k_1}" if same else r"t_{\max} = \frac{\ln(k_2/k_1)}{k_2 - k_1}",
            E(r"\frac{1}{<a>}", a=p_.get("k1")) if same else E(r"\frac{\ln(<b>/<a>)}{<b> - <a>}", a=p_.get("k1"), b=p_.get("k2")))
    cat.add(f"{b}-K", "$K$", r.get("K"), "", g, "K", r"K = \frac{k_{\mathrm{f}}}{k_{\mathrm{r}}}", E(r"\frac{<a>}{<b>}", a=p_.get("kf"), b=p_.get("kr")))
    ck = r.get("check") or {}
    rows = r.get("rows") or []
    dv = r"\delta_{\max} = \max_{i,s}\left|c^{\mathrm{RK4}}_{s}(t_i) - c_{s}(t_i)\right|"
    cat.add(f"{b}-dev", cat.tr("Grösste Abweichung zu RK4", "Largest deviation from RK4"), ck.get("max_dev"), "", g, r"\delta_{\max}", dv,
            E(r"\max_{1 \le i \le <n>,\,s}\left|c^{\mathrm{RK4}}_{s}(t_i) - c_{s}(t_i)\right|", n=len(rows)), digits=2)
    scale = _try(lambda: max((abs(x[s]) for x in rows for s in x if s != "t"), default=0) or 1.0)
    cat.add(f"{b}-reldev", cat.tr("Relative Abweichung zu RK4", "Relative deviation from RK4"), ck.get("rel_dev"), "", g, r"\delta_{\mathrm{rel}}",
            r"\delta_{\mathrm{rel}} = \frac{\delta_{\max}}{\max_{i,s}\left|c_{s}(t_i)\right|}", E(r"\frac{<d>}{<m>}", d=(ck.get("max_dev"), 3), m=scale), digits=2)
    if rows:
        ts = [x.get("t") for x in rows]
        for s in [s for s in rows[0] if s != "t"][:MAX_ITEMS]:
            stats(cat, f"{b}-{s}", f"$c$({_txt(str(s))})", cat.g("sim", f"{j}, {s}"), ts, [x.get(s) for x in rows],
                  r"c_{\mathrm{" + re.sub(r"[^A-Za-z0-9]", "", str(s)) + "}}", "t")


@_quiet(("", ""))
def _flame_n(cat, r, sp):
    """(eq, worked equation) of a product amount, by the balance in labcalc.flame.adiabatic."""
    try:
        comp = {k: float(v) for k, v in C.parse_species(r["fuel"]).counts.items()}
    except _ERR:
        return "", ""
    c, h, n_, s = (comp.get(k, 0) for k in "CHNS")
    o2_st, phi = r.get("O2_stoich"), r.get("phi")
    if number(o2_st) is None or not phi:
        return "", ""
    o2 = o2_st / phi
    air = o2 * FL.AIR_N2_O2 if r.get("oxidant") == "air" else 0.0
    if sp == "CO2":
        return r"n = n_{\mathrm{C}}", E("<a>", a=c)
    if sp == "H2O":
        return r"n = \frac{n_{\mathrm{H}}}{2}", E(r"\frac{<a>}{2}", a=h)
    if sp == "SO2":
        return r"n = n_{\mathrm{S}}", E("<a>", a=s)
    if sp == "N2":
        return r"n = \frac{n_{\mathrm{N}}}{2} + n(\mathrm{N_2},\mathrm{Luft})".replace("Luft", cat.tr("Luft", "air")), E(r"\frac{<a>}{2} + <b>", a=n_, b=air)
    if sp == "O2":
        return r"n = n(\mathrm{O_2}) - n_{\mathrm{st}}(\mathrm{O_2})", E(r"<a> - <b>", a=o2, b=o2_st)
    return "", ""


def _flame(cat, b, j, r, used):
    g = cat.g("fl")
    Tw = r"T_{\mathrm{ad}} = " + cat.n(r["T_ad"], 5) if number(r.get("T_ad")) is not None else ""
    cat.desc(_take(used, f"Tad-{j}"), g, r"T_{\mathrm{ad}}", r"\sum_{\mathrm{P}} \nu_i\left[\Delta_{\mathrm{f}}H_i^\circ + H_i(T_{\mathrm{ad}}) - H_i(T^\circ)\right] = \sum_{\mathrm{E}} \nu_i H_i(T_0)", Tw,
             r.get("T_ad"), "K")
    cat.add(f"{b}-phi", cat.tr(r"Äquivalenzverhältnis $\phi$", r"Equivalence ratio $\phi$"), r.get("phi"), "", g, r"\phi", digits=3, kind="input")
    cat.add(f"{b}-T0", "$T_0$", r.get("T0"), "K", g, "T_0", digits=5, kind="input")
    rows = r.get("rows") or []
    hp = _try(lambda: sum(x["n"] * x["H"] for x in rows if x.get("side") == "P"))
    he = _try(lambda: hp - r["dH_comb"]) if number(r.get("dH_comb")) is not None else None
    cat.add(f"{b}-dHc", r"$\Delta H_\mathrm{c}$", r.get("dH_comb"), "kJ/mol", g, r"\Delta H_{\mathrm{c}}",
            r"\Delta H_{\mathrm{c}} = \sum_{\mathrm{P}} \nu_i \Delta_{\mathrm{f}}H_i^\circ - \sum_{\mathrm{E}} \nu_i H_i(T_0)", E(r"<a> - <b>", a=hp, b=he), digits=5)
    tot = sum(p.get("n") or 0 for p in r.get("products") or [])
    for p in (r.get("products") or [])[:MAX_ITEMS]:
        t = _lab(p.get("species"))
        s = slug_n(p.get("species"))
        en, wn = _flame_n(cat, r, str(p.get("species")))
        cat.add(f"{b}-{s}-n", "$n$ " + t, p.get("n"), "mol", g, "n", en, wn, kind="" if en else "input")
        cat.add(f"{b}-{s}-x", "$x$ " + t, p.get("x"), "", g, "x", r"x_i = \frac{n_i}{\sum_j n_j}", E(r"\frac{<a>}{<b>}", a=p.get("n"), b=tot))


# ----------------------------------------------------------------------------- molecule
_JB_OFFSET = {"Tb": ("Tb", 198.2), "Tm": ("Tm", 122.5), "Vc": ("Vc", 17.5), "dfH_g": ("H", 68.29), "dfG_g": ("G", 53.88),
              "Hvap": ("Hvap", 15.30), "Hfus": ("Hfus", -0.88)}


@_quiet(("", ""))
def _joback_work(cat, k, x, src, sym, atoms):
    """(eq, worked equation) of a Joback value, as labcalc.joback.estimate computes it."""
    groups = {g["group"]: g["n"] for g in src.get("groups") or []}
    v = src.get("values") or {}
    if k in _JB_OFFSET:
        col, c0 = _JB_OFFSET[k]
        s = JB._sum(groups, col)
        head = cat.n(abs(c0), 4)
        lead = ("-" if c0 < 0 else "") + head
        return sym + " = " + lead + r" + \sum_i n_i\,x_i", E(lead + " + <s>", s=s)
    if k == "Tc":
        s = JB._sum(groups, "Tc")
        a, b_ = cat.n(0.584, 3), cat.n(0.965, 3)
        return (sym + r" = \frac{T_{\mathrm{b}}}{" + a + " + " + b_ + r"\,S - S^2},\quad S = \sum_i n_i\,x_i",
                E(r"\frac{<T>}{" + a + " + " + b_ + r" \cdot <s> - <s>^2}", T=(v["Tb"]["v"], 6), s=s))
    if k == "Pc":
        s = JB._sum(groups, "Pc")
        a, b_ = cat.n(0.113, 3), cat.n(0.0032, 2)
        return (sym + r" = \left(" + a + " + " + b_ + r"\,n_{\mathrm{A}} - S\right)^{-2},\quad S = \sum_i n_i\,x_i",
                E(r"\left(" + a + " + " + b_ + r" \cdot <n> - <s>\right)^{-2}", n=atoms, s=s))
    if k == "Cp_g":
        q = src.get("cp_poly") or {}
        return (sym + r" = A + B\,T + C\,T^2 + D\,T^3",
                E(r"<A> + <B> \cdot <T> + <C> \cdot <T>^2 + <D> \cdot <T>^3", A=q.get("A"), B=q.get("B"), C=q.get("C"), D=q.get("D"), T=(298.15, 5)))
    if k == "S_g":
        H, G_, S = (v.get("dfH_g") or {}).get("v"), (v.get("dfG_g") or {}).get("v"), x.get("v")
        if None in (H, G_, S):
            return sym + r" = \frac{\left(\Delta_{\mathrm{f}}H^\circ - \Delta_{\mathrm{f}}G^\circ\right) \cdot 1000}{T^\circ} + \sum_k n_k S^\circ_k", ""
        return (sym + r" = \frac{\left(\Delta_{\mathrm{f}}H^\circ - \Delta_{\mathrm{f}}G^\circ\right) \cdot 1000}{T^\circ} + \sum_k n_k S^\circ_k",
                E(r"\frac{\left(<H> - <G>\right) \cdot 1000}{<T>} + <s>", H=H, G=G_, T=(TH.T0, 5), s=S - (H - G_) * 1000 / TH.T0))
    return "", ""


@_quiet(("", ""))
def _benson_work(cat, k, src, sym):
    col = {"dfH_g": "dfH", "Cp_g": "Cp", "S_g": "S"}.get(k)
    if not col:
        return "", ""
    pairs = [(x["n"], (x.get("values") or {}).get(col)) for x in src.get("groups") or []]
    body = _nusum(cat, pairs)
    if k != "S_g":
        return sym + r" = \sum_g n_g\,x_g", E(body) if body else ""
    from labcalc import benson as BN
    Rb = BN.table()["meta"]["R"]
    return (sym + r" = \sum_g n_g\,S_g - R \ln\sigma + R \ln\eta",
            E(body + r" - <R> \cdot \ln <s> + <R> \cdot \ln <e>", R=(Rb, 6), s=src.get("sigma"), e=src.get("eta")) if body else "")


def _design(cat, kept, used):
    if "design" not in kept:
        return
    r, o = kept["design"]
    g = cat.g("mol")
    cat.desc(_take(used, "molmasse-struktur"), g, "M", r"M = \sum_i n_i A_{\mathrm{r},i}", E(_mm_terms(cat, r.get("formula") or r.get("hill"))), r.get("M"), "g/mol")
    cat.add("mol-uM", cat.tr("Standardunsicherheit der molaren Masse", "Standard uncertainty of the molar mass"), r.get("uM"), "g/mol", g,
            "u(M)", r"u(M) = \sqrt{\sum_i \left(n_i\,u(A_{\mathrm{r},i})\right)^2}", digits=2)
    cat.add("mol-mono", cat.tr("Monoisotopische Masse", "Monoisotopic mass"), r.get("mono"), "u", g, r"m_{\mathrm{mono}}",
            r"m_{\mathrm{mono}} = \sum_i n_i\,m_i - q\,m_{\mathrm{e}}", digits=7)
    counts = {}
    try:
        counts = {k: float(v) for k, v in C.parse_species(str(r.get("hill") or "")).counts.items()}
    except _ERR:
        pass
    n_c = counts.get("C", 0) + counts.get("Si", 0)
    n_h = counts.get("H", 0) + sum(counts.get(x, 0) for x in ("F", "Cl", "Br", "I"))
    n_n = counts.get("N", 0) + counts.get("P", 0)
    cat.add("mol-dbe", cat.tr("Doppelbindungsäquivalente", "Double-bond equivalents"), r.get("dbe"), "", g, r"\mathrm{DBE}",
            r"\mathrm{DBE} = n_{\mathrm{C,Si}} - \frac{n_{\mathrm{H,X}}}{2} + \frac{n_{\mathrm{N,P}}}{2} + 1",
            E(r"<c> - \frac{<h>}{2} + \frac{<n>}{2} + 1", c=n_c, h=n_h, n=n_n) if counts else "", digits=3)
    if r.get("charge"):
        cat.add("mol-q", cat.tr("Ladung", "Charge"), r["charge"], "", g, "q", kind="count")
    lw = r.get("lewis")
    if lw:
        full = lw["valence"] is not None and not lw["undrawn"]
        q = lw["charge"]
        if lw["valence"] is not None:
            cat.add("mol-lewis-n", cat.tr("Valenzelektronen", "Valence electrons"), lw["valence"], "", g, "N", r"N = \sum_i n_i\,V_i - q",
                    "N = " + " + ".join(rf"{n} \cdot {v}" for _, n, v in lw["terms"]) + (f" {'-' if q > 0 else '+'} {abs(q)}" if q else "")
                    + f" = {lw['valence']}", kind="count")
        cat.add("mol-lewis-bp", cat.tr("Bindungspaare", "Bonding pairs"), lw["bonding_pairs"], "", g, r"n_{\mathrm{B}}",
                r"n_{\mathrm{B}} = \sum_k b_k", kind="count")
        cat.add("mol-lewis-lp", cat.tr("Freie Elektronenpaare", "Lone pairs"), lw["lone_pairs"], "", g, r"n_{\mathrm{L}}",
                r"n_{\mathrm{L}} = \frac{N - 2\,n_{\mathrm{B}} - n_{\mathrm{u}}}{2}" if full else "",
                rf"n_{{\mathrm{{L}}}} = \frac{{{lw['valence']} - 2 \cdot {lw['bonding_pairs']} - {lw['unpaired']}}}{{2}} = {lw['lone_pairs']}"
                if full else "", kind="count")
        if lw["unpaired"]:
            cat.add("mol-lewis-u", cat.tr("Ungepaarte Elektronen", "Unpaired electrons"), lw["unpaired"], "", g, r"n_{\mathrm{u}}",
                    r"n_{\mathrm{u}} = N - 2\,(n_{\mathrm{B}} + n_{\mathrm{L}})" if full else "", kind="count")
        for k, de, en in (("over", "über dem Oktett", "above the octet"), ("under", "unter dem Oktett", "below the octet")):
            for el, n in sorted({(x["el"], x["n"]) for x in lw[k]})[:MAX_ITEMS]:
                cat.add(f"mol-lewis-{k}-{el.lower()}-{n}", cat.tr(f"Elektronen um {el}, {de}", f"Electrons around {el}, {en}"), n, "", g, "n",
                        r"n = 2 \sum_k b_k + n_{\mathrm{%s}}" % cat.tr("frei", "free"), kind="count")
    for k, de, en, d in (("hbd", "H-Brücken-Donoren", "H-bond donors", 3), ("hba", "H-Brücken-Akzeptoren", "H-bond acceptors", 3),
                         ("rot", "Drehbare Bindungen", "Rotatable bonds", 3), ("stereo", "Stereozentren", "Stereocentres", 3),
                         ("logP", r"$\log P$", r"$\log P$", 3), ("logS", r"$\log S$", r"$\log S$", 3), ("tpsa", "TPSA", "TPSA", 4)):
        v = o.get(k)
        if v is not None and k in ("hbd", "hba", "rot", "stereo"):
            v = int(v)
        # logP, logS and TPSA come from OpenChemLib in the browser: the method's sum, without its terms
        eq = {"logP": r"\log P = \sum_i n_i\,a_i", "logS": r"\log S = \sum_i n_i\,s_i", "tpsa": r"\mathrm{TPSA} = \sum_i n_i\,\mathrm{PSA}_i"}.get(k, "")
        cat.add(f"mol-{k}", cat.tr(de, en), v, "Å²" if k == "tpsa" else "", g, eq=eq, digits=d, kind="count" if k in ("hbd", "hba", "rot", "stereo") else "")
    names = {"dfH_g": (r"$\Delta_\mathrm{f}H^\circ$(g)", r"\Delta_{\mathrm{f}}H^\circ"), "S_g": (r"$S^\circ$(g)", r"S^\circ"),
             "Cp_g": (r"$C_p^\circ$(g)", r"C_p^\circ"), "dfG_g": (r"$\Delta_\mathrm{f}G^\circ$(g)", r"\Delta_{\mathrm{f}}G^\circ"),
             "Tb": (r"$T_\mathrm{b}$", r"T_{\mathrm{b}}"), "Tm": (r"$T_\mathrm{m}$", r"T_{\mathrm{m}}"), "Tc": (r"$T_\mathrm{c}$", r"T_{\mathrm{c}}"),
             "Pc": (r"$p_\mathrm{c}$", r"p_{\mathrm{c}}"), "Vc": (r"$V_\mathrm{c}$", r"V_{\mathrm{c}}"),
             "Hvap": (r"$\Delta H_\mathrm{vap}$", r"\Delta H_{\mathrm{vap}}"), "Hfus": (r"$\Delta H_\mathrm{fus}$", r"\Delta H_{\mathrm{fus}}")}
    atoms = int(sum(counts.values())) if counts else None
    for src, word in ((r.get("benson") or {}, "Benson"), (r.get("joback") or {}, "Joback")):
        for k, x in list((src.get("values") or {}).items())[:MAX_ITEMS]:
            if k not in names or not isinstance(x, dict) or x.get("v") is None:
                continue
            u = str(x.get("u") or ("K" if k in ("Tb", "Tm", "Tc") else ""))
            try:
                ee, ww = _benson_work(cat, k, src, names[k][1]) if word == "Benson" else _joback_work(cat, k, x, src, names[k][1], atoms)
            except _ERR:
                ee, ww = "", ""
            cat.add(f"mol-{word.lower()}-{k}", f"{names[k][0]} ({word})", x["v"], u, g, names[k][1], ee, ww, digits=4)


# ----------------------------------------------------------------------------- preparation
def _f_lab(x) -> str:
    return _lab(x)


@_quiet(("", ""))
def _nb_work(tg, V_L, M_b, k=1.0):
    """(eq, worked equation) of the amount of the form, by labcalc.prep.basis_moles and the per-unit factor k."""
    kind, x = (tg or {}).get("kind"), (tg or {}).get("x")
    over = "" if abs((k or 1.0) - 1) < 1e-12 else "k"
    den = (r" \cdot " + "<k>") if over else ""
    if kind == "molar":
        if over:
            return r"n = \frac{c\,V}{k}", E(r"\frac{<x> \cdot <V>}{<k>}", x=x, V=V_L, k=k)
        return r"n = c\,V", E(r"<x> \cdot <V>", x=x, V=V_L)
    if kind == "mass":
        return (r"n = \frac{\beta\,V}{k\,M}" if over else r"n = \frac{\beta\,V}{M}"), E(r"\frac{<x> \cdot <V>}{<M>" + den + "}", x=x, V=V_L, M=(M_b, 6), k=k)
    if kind == "wv":
        return (r"n = \frac{x\,V \cdot 1000}{k\,M}" if over else r"n = \frac{x\,V \cdot 1000}{M}"), E(r"\frac{<x> \cdot <V> \cdot 1000}{<M>" + den + "}", x=x, V=V_L, M=(M_b, 6), k=k)
    if kind == "w":
        return (r"n = \frac{w\,\rho\,V}{k\,M}" if over else r"n = \frac{w\,\rho\,V}{M}"), ""
    if kind == "b":
        return (r"n = \frac{b\,m_{\mathrm{LM}}}{k}" if over else r"n = b\,m_{\mathrm{LM}}"), ""
    return "", ""


def _prep(cat, res, used):
    g = cat.g("pr")
    for k, it in enumerate(res.get("prep") or [], 1):
        kind, r = it["kind"], it["result"]
        req = it.get("req") or {}
        b = f"an{k}"
        if kind == "solid":
            for j, c in enumerate((r.get("components") or [r])[:MAX_ITEMS], 1):
                _solid(cat, f"{b}-{j}", c, g, used, req)
        elif kind == "stock":
            f = r["form"]["formula"]
            lab = _f_lab(r["form"].get("text") or f)
            cat.desc(_take(used, "stamm-" + f), g, r"V_{\mathrm{St}}", r"V_{\mathrm{St}} = \frac{n}{c_{\mathrm{St}}}",
                     E(r"\frac{<n>}{<c>} \cdot 1000", n=r.get("n_basis"), c=r.get("c_stock")), r.get("V_stock_mL"), "mL")
            cs_e, cs_w, cs_k = _stock_c_work(r, req)
            cat.add(f"{b}-cs", cat.tr("Konzentration Stammlösung ", "Stock concentration ") + lab, r.get("c_stock"), "mol/L", g, r"c_{\mathrm{St}}", cs_e, cs_w, kind=cs_k)
            en, wn = _nb_work(r.get("target"), r.get("V_L"), (r.get("basis") or {}).get("M"))
            cat.add(f"{b}-n", "$n$ " + lab, r.get("n_basis"), "mol", g, "n", en, wn)
            cat.add(f"{b}-V", cat.tr("Endvolumen ", "Final volume ") + lab, 1000 * r["V_L"] if r.get("V_L") is not None else None, "mL", g, "V", kind="input")
            cat.add(f"{b}-dil", cat.tr("Verdünnung ", "Dilution ") + lab, r.get("dilution"), "", g, "f", r"f = \frac{c_{\mathrm{St}}\,V}{n}",
                    E(r"\frac{<c> \cdot <V>}{<n>}", c=r.get("c_stock"), V=r.get("V_L"), n=r.get("n_basis")))
            rho = None
            try:
                rho = (PR.density((req.get("stock") or {}).get("density")) or {}).get("g_mL")
            except _ERR:
                rho = None
            cat.add(f"{b}-ms", cat.tr("Masse Stammlösung ", "Mass of stock ") + lab, r.get("m_stock_g"), "g", g, r"m_{\mathrm{St}}",
                    r"m_{\mathrm{St}} = \rho\,V_{\mathrm{St}}", E(r"<r> \cdot <V>", r=rho, V=r.get("V_stock_mL")))
        elif kind == "series":
            u = r.get("unit") or ""
            cat.add(f"{b}-c0", cat.tr("Verdünnungsreihe: $c_0$", "Dilution series: $c_0$"), r.get("c0"), u, g, "c_0", kind="input")
            cat.add(f"{b}-f", cat.tr("Verdünnungsreihe: Faktor", "Dilution series: factor"), r.get("factor"), "", g, "f", kind="input")
            rows = r.get("rows") or []
            cat.add(f"{b}-need", cat.tr("Verdünnungsreihe: benötigte Ausgangslösung", "Dilution series: starting solution needed"),
                    r.get("stock_needed_mL"), "mL", g, r"V_{\mathrm{0}}", r"V_{\mathrm{0}} = V_{\mathrm{t},1}", E("<a>", a=_try(lambda: rows[0].get("transfer_mL"))))
            tot = cat.tr("ges", "tot")
            for x in (r.get("rows") or [])[:MAX_ITEMS]:
                s = x["step"]
                h = cat.tr(f"Stufe {s}", f"step {s}")
                cat.add(f"{b}-s{s}-c", f"$c$ ({h})", x.get("c"), u, g, "c_s", r"c_s = \frac{c_0}{f^{s}}",
                        E(r"\frac{<c>}{<f>^{<s>}}", c=r.get("c0"), f=r.get("factor"), s=s))
                cat.add(f"{b}-s{s}-tr", cat.tr("Übertrag ", "Transfer ") + f"({h})", x.get("transfer_mL"), "mL", g, r"V_{\mathrm{t}}",
                        r"V_{\mathrm{t}} = \frac{V_{\mathrm{ges}}}{f}" if cat.de else r"V_{\mathrm{t}} = \frac{V_{\mathrm{tot}}}{f}",
                        E(r"\frac{<T>}{<f>}", T=x.get("total_mL"), f=r.get("factor")))
                nxt = _try(lambda: rows[s]["transfer_mL"] if s < len(rows) else 0.0)
                cat.add(f"{b}-s{s}-fill", cat.tr("Auffüllen auf ", "Make up to ") + f"({h})", x.get("fill_to_mL"), "mL", g, r"V_{\mathrm{ges}}" if cat.de else r"V_{\mathrm{tot}}",
                        r"V_{\mathrm{" + tot + r"}} = V_{\mathrm{Rest}} + V_{\mathrm{t},s+1}".replace("Rest", cat.tr("Rest", "keep")),
                        E(r"<k> + <t>", k=x.get("keep_mL"), t=nxt))
        elif kind == "mixsolve":
            parts = r.get("parts") or []
            sv = r.get("solved") or {}
            what, idx = sv.get("what"), sv.get("index")
            def rest(skip):
                return _try(lambda: sum(p["c"] * p["V"] for q, p in enumerate(parts) if q != skip))
            def solved_part(q, j):
                if what == "c" and idx == j - 1:
                    return (r"c_{%d} = \frac{c\,V - \sum_{j \ne %d} c_j V_j}{V_{%d}}" % (j, j, j),
                            E(r"\frac{<c> \cdot <V> - <s>}{<W>}", c=r.get("c_final"), V=r.get("V_final"), s=rest(j - 1), W=parts[j - 1].get("V")))
                if what == "V" and idx == j - 1:
                    return (r"V_{%d} = \frac{c\,V - \sum_{j \ne %d} c_j V_j}{c_{%d}}" % (j, j, j),
                            E(r"\frac{<c> \cdot <V> - <s>}{<W>}", c=r.get("c_final"), V=r.get("V_final"), s=rest(j - 1), W=parts[j - 1].get("c")))
                return "", ""
            for j, p in enumerate(parts[:MAX_ITEMS], 1):
                ec, wc = solved_part("c", j) if what == "c" else ("", "")
                cat.add(f"{b}-p{j}-c", f"$c_{{{j}}}$", p.get("c"), "", g, f"c_{{{j}}}", ec, wc, kind="" if ec else "input")
                ev, wv = solved_part("V", j) if what == "V" else ("", "")
                cat.add(f"{b}-p{j}-V", f"$V_{{{j}}}$", p.get("V"), "mL", g, f"V_{{{j}}}", ev, wv, kind="" if ev else "input")
            all_n = sum((p.get("c") or 0) * (p.get("V") or 0) for p in parts)
            ecf, wcf = (r"c = \frac{\sum_i c_i V_i}{V}", E(r"\frac{<s>}{<V>}", s=all_n, V=r.get("V_final"))) if what == "cf" else ("", "")
            cat.add(f"{b}-cf", r"$c$ " + cat.tr("(Mischung)", "(mixture)"), r.get("c_final"), "", g, "c", ecf, wcf, kind="" if ecf else "input")
            eVf, wVf = (r"V = \frac{\sum_i c_i V_i}{c}", E(r"\frac{<s>}{<c>}", s=all_n, c=r.get("c_final"))) if what == "Vf" else ("", "")
            cat.add(f"{b}-Vf", r"$V$ " + cat.tr("(Mischung)", "(mixture)"), r.get("V_final"), "mL", g, "V", eVf, wVf, kind="" if eVf else "input")
            cat.add(f"{b}-fill", cat.tr("Auffüllen um", "Fill by"), r.get("fill_mL"), "mL", g, r"V_{\mathrm{f}}", r"V_{\mathrm{f}} = V - \sum_i V_i",
                    E(r"<V> - <s>", V=r.get("V_final"), s=sum(p.get("V") or 0 for p in parts)))
        elif kind == "buffer":
            cat.add(f"{b}-pH", cat.tr("Puffer: Ziel-pH", "Buffer: target pH"), r.get("pH"), "", g, r"\mathrm{pH}", digits=3, kind="input")
            cat.add(f"{b}-c", cat.tr("Puffer: $c$", "Buffer: $c$"), r.get("c_total"), "mol/L", g, "c", kind="input")
            chk = r.get("check") or {}
            cpH = chk.get("pH")
            cat.add(f"{b}-chk", cat.tr("Puffer: pH (Kontrolle)", "Buffer: pH (check)"), cpH, "", g, r"\mathrm{pH}", r"\mathrm{pH} = -\lg c(\mathrm{H^+})",
                    E(r"-\lg <H>", H=10 ** -cpH if number(cpH) is not None else None), digits=4)
            cI = chk.get("I")
            cat.add(f"{b}-I", cat.tr("Puffer: Ionenstärke", "Buffer: ionic strength"), cI, "mol/L", g, "I", r"I = \frac{1}{2}\sum_i c_i z_i^2",
                    E(r"\frac{1}{2} \cdot <s>", s=2 * cI if number(cI) is not None else None), digits=3)
            pair = r.get("mode") == "pair"
            for j, p in enumerate((r.get("parts") or [])[:MAX_ITEMS], 1):
                lab = _f_lab(p["substance"])
                cat.desc(_take(used, "puffer-" + p["substance"]), g, "m", r"m = \frac{c\,V\,M}{P}",
                         E(r"\frac{<c> \cdot <V> \cdot <M>}{<P>}", c=p.get("c"), V=r.get("V_L"), M=(p.get("M"), 6), P=p.get("purity")), p.get("mass_g"), "g")
                if pair:
                    frac = p["c"] / r["c_total"] if r.get("c_total") and number(p.get("c")) is not None else None
                    cat.add(f"{b}-p{j}-c", "$c$ " + lab, p.get("c"), "mol/L", g, "c", r"c = x\,c_{\mathrm{" + cat.tr("ges", "tot") + "}}",
                            E(r"<x> \cdot <c>", x=frac, c=r.get("c_total")))
                else:
                    cat.add(f"{b}-p{j}-c", "$c$ " + lab, p.get("c"), "mol/L", g, "c", kind="input")
                cat.add(f"{b}-p{j}-M", "$M$ " + lab, p.get("M"), "g/mol", g, "M", r"M = \sum_k n_k A_{\mathrm{r},k}", E(_mm_terms(cat, p["substance"])), digits=6)
            t = r.get("titrant") or {}
            cat.add(f"{b}-tit-n", cat.tr("Titrant: Stoffmenge", "Titrant: amount"), t.get("n_mol"), "mol", g, "n", r"n = c\,V",
                    E(r"<c> \cdot <V>", c=t.get("c_in_buffer"), V=r.get("V_L")))
            cst = None
            if t.get("V_mL") is not None:
                try:
                    cst = PR.stock_molarity(req.get("stock") or {}, PR.form(t.get("substance"))["M"], PR.Sheet(), str(t.get("substance")))
                except _ERR:
                    cst = None
            cat.add(f"{b}-tit-V", cat.tr("Titrant: Volumen", "Titrant: volume"), t.get("V_mL"), "mL", g, "V", r"V = \frac{n}{c}",
                    E(r"\frac{<n>}{<c>} \cdot 1000", n=t.get("n_mol"), c=cst))
        elif kind == "gas":
            _gas(cat, b, r, g, req)
        elif kind == "reaction":
            _reaction(cat, b, r, cat.g("pl"), used)
    for k, p in enumerate(res.get("plans") or [], 1):
        m = p["result"].get("metrics")
        if m:
            _metrics(cat, f"plan{k}", m, cat.g("pl", _txt(str(p.get("label") or f"#{k}"))), None, p["result"].get("plan"))


@_quiet(("", "", ""))
def _stock_c_work(r, req):
    """(eq, worked equation, kind) of the stock concentration, by labcalc.prep.stock_molarity and from_stock."""
    st = req.get("stock") or {}
    try:
        tg = PR.target(st.get("value"), st.get("unit") or "mol/L")
    except _ERR:
        return "", "", "input"
    fm, ba = r.get("form") or {}, r.get("basis") or {}
    as_form = (st.get("basis") or "form") == "form"
    differs = fm.get("formula") != ba.get("formula")
    k_ = 1.0
    if as_form and differs:
        try:
            k_ = PR.per_unit(fm, ba)
        except _ERR:
            return "", "", ""
    M_ = fm.get("M") if as_form else ba.get("M")
    scaled = as_form and differs
    head, tail = (r"k\,", r" \cdot <k>") if scaled else ("", "")
    kind, x = tg["kind"], tg["x"]
    if kind == "molar":
        if not scaled:
            return "", "", "input"
        return r"c_{\mathrm{St}} = k\,c", E(r"<x>" + tail, x=x, k=k_), ""
    if kind == "mass":
        return r"c_{\mathrm{St}} = " + head + r"\frac{\beta}{M}", E(r"\frac{<x>}{<M>}" + tail, x=x, M=(M_, 6), k=k_), ""
    if kind == "wv":
        return r"c_{\mathrm{St}} = " + head + r"\frac{x \cdot 1000}{M}", E(r"\frac{<x> \cdot 1000}{<M>}" + tail, x=x, M=(M_, 6), k=k_), ""
    if kind == "w":
        rho = (PR.density(st.get("density")) or {}).get("g_mL")
        return (r"c_{\mathrm{St}} = " + head + r"\frac{w\,\rho \cdot 1000}{M}",
                E(r"\frac{<x> \cdot <r> \cdot 1000}{<M>}" + tail, x=x, r=rho, M=(M_, 6), k=k_), "")
    return "", "", ""


def _solid(cat, b, c, g, used, req=None):
    req = req or {}
    f = c["form"]["formula"]
    lab = _f_lab(c["form"].get("text") or f)
    m_ = c.get("mass_rounded_g") or c.get("mass_g")
    eq = r"m = \frac{n\,M}{P}"
    M_ = (c.get("form") or {}).get("M")
    wm = E(r"\frac{<n> \cdot <M>}{<P>}", n=c.get("n_form"), M=(M_, 6), P=c.get("purity"))
    d_ = _num(req.get("balance_d"))
    if c.get("mass_rounded_g"):
        cat.desc(_take(used, "einwaage-" + f), g, "m", r"m = \mathrm{round}\left(\frac{m_{\mathrm{ber}}}{d}\right) d",
                 E(r"\mathrm{round}\left(\frac{<m>}{<d>}\right) \cdot <d>", m=c.get("mass_g"), d=d_), m_, "g")
    else:
        cat.desc(_take(used, "einwaage-" + f), g, "m", eq, wm, m_, "g")
    cat.add(f"{b}-M", "$M$ " + lab, (c.get("form") or {}).get("M"), "g/mol", g, "M", r"M = \sum_k n_k A_{\mathrm{r},k}",
            E(_mm_terms(cat, c["form"].get("text") or f)), digits=6)
    en, wn = _nb_work(c.get("target"), c.get("V_L"), (c.get("basis") or {}).get("M"), c.get("per_unit") or 1.0)
    cat.add(f"{b}-n", "$n$ " + lab, c.get("n_form"), "mol", g, "n", en, wn)
    cat.add(f"{b}-m", cat.tr("Reine Masse ", "Pure mass ") + lab, c.get("m_pure_g"), "g", g, r"m_{\mathrm{rein}}" if cat.de else r"m_{\mathrm{pure}}", r"m = n\,M",
            E(r"<n> \cdot <M>", n=c.get("n_form"), M=(M_, 6)))
    cat.add(f"{b}-mt", cat.tr("Berechnete Einwaage ", "Calculated mass ") + lab, c.get("mass_g"), "g", g, "m", eq, wm)
    if c.get("purity") is not None:
        cat.add(f"{b}-P", cat.tr("Reinheit ", "Purity ") + lab, 100 * c["purity"], "%", g, "P", kind="input")
    tg = c.get("target") or {}
    cat.add(f"{b}-ziel", cat.tr("Zielwert ", "Target ") + lab, tg.get("value"), tg.get("unit") or "", g, r"x_{\mathrm{Z}}", kind="input")
    cat.add(f"{b}-ist", cat.tr("Erreichter Wert ", "Achieved value ") + lab, c.get("actual_value"), tg.get("unit") or "", g, r"x_{\mathrm{ist}}" if cat.de else r"x_{\mathrm{act}}",
            r"x = x_{\mathrm{Z}}\,\frac{m_{\mathrm{gerundet}}}{m}" if cat.de else r"x = x_{\mathrm{Z}}\,\frac{m_{\mathrm{rounded}}}{m}",
            E(r"<x> \cdot \frac{<r>}{<m>}", x=tg.get("value"), r=c.get("mass_rounded_g"), m=c.get("mass_g")))


def _gas(cat, b, r, g, req=None):
    req = req or {}
    gi = r.get("ideal")
    if gi:
        si, solved = gi.get("si") or {}, gi.get("solved")
        forms = {"p": (r"p = \frac{n\,R\,T}{V}", r"\frac{<n> \cdot <R> \cdot <T>}{<V>}"), "V": (r"V = \frac{n\,R\,T}{p}", r"\frac{<n> \cdot <R> \cdot <T>}{<p>}"),
                 "n": (r"n = \frac{p\,V}{R\,T}", r"\frac{<p> \cdot <V>}{<R> \cdot <T>}"), "T": (r"T = \frac{p\,V}{n\,R}", r"\frac{<p> \cdot <V>}{<n> \cdot <R>}")}
        for q in ("p", "V", "n", "T"):
            u = gi["units"][q]
            if q == solved:
                ee, rhs = forms[q]
                shown, raw = number(gi["values"].get(q)), number(si.get(q))
                if q == "T":
                    rhs += r" - 273{,}15".replace("{,}", "{,}" if cat.de else ".") if u in ("°C", "C") else ""
                elif shown is not None and raw and abs(shown / raw - 1) > 1e-12:
                    rhs += r" \cdot " + cat.n(shown / raw, 6)
                vals = {x: (si.get(x), 6) for x in si if x != q}
                vals["R"] = (GAS.R, 7)
                cat.add(f"{b}-{q}", f"${q}$ " + cat.tr("(ideales Gas)", "(ideal gas)"), gi["values"].get(q), u, g, q, ee, E(rhs, **vals), digits=5)
            else:
                cat.add(f"{b}-{q}", f"${q}$ " + cat.tr("(ideales Gas)", "(ideal gas)"), gi["values"].get(q), u, g, q, digits=5, kind="input")
    gd = r.get("density")
    if gd:
        cat.add(f"{b}-rho", cat.tr(r"Gasdichte $\rho$", r"Gas density $\rho$"), gd.get("rho_g_L"), "g/L", g, r"\rho", r"\rho = \frac{p\,M}{R\,T}",
                E(r"\frac{<p> \cdot <M>}{<R> \cdot <T> \cdot 1000}", p=gd.get("p_Pa"), M=(gd.get("M"), 6), R=(GAS.R, 7), T=gd.get("T_K")))
    gm = r.get("mixture")
    if gm:
        u = gm.get("p_unit") or ""
        typed = {str(k): _num(v) for k, v in (req.get("mix") or {}).items()} if isinstance(req.get("mix"), dict) else {}
        s_ = sum(v for v in typed.values() if v is not None) if typed else None
        for name, c in list((gm.get("components") or {}).items())[:MAX_ITEMS]:
            lab = _f_lab(name)
            cat.add(f"{b}-{slug_n(name)}-x", "$x$ " + lab, c.get("x"), "", g, "x_i", r"x_i = \frac{n_i}{\sum_j n_j}", E(r"\frac{<a>}{<s>}", a=typed.get(str(name)), s=s_))
            cat.add(f"{b}-{slug_n(name)}-p", "$p_i$ " + lab, c.get("p"), u, g, "p_i", r"p_i = x_i\,p", E(r"<x> \cdot <p>", x=c.get("x"), p=gm.get("p_total")))


def _reaction(cat, b, r, g, used):
    p = r["plan"]
    ins = r.get("inputs") or {}
    xi, tgt = p.get("xi"), ins.get("target")
    rows = p.get("reactants") or []
    ref = next((x for x in rows if x.get("ref")), None) or {}
    n_ref = ref.get("n_mol")
    if tgt:
        pr = next((x for x in p.get("products") or [] if x.get("i") == int(tgt.get("i", -1))), {})
        y_ = (_num(tgt.get("yield_pct")) or 100) / 100
        try:
            n_t = RS._amount_mol(tgt, pr.get("M"), "")
        except _ERR:
            n_t = None
        cat.add(f"{b}-xi", r"$\xi$", xi, "mol", g, r"\xi", r"\xi = \frac{n_{\mathrm{Z}}}{\nu_{\mathrm{Z}}\,\eta}",
                E(r"\frac{<n>}{<nu> \cdot <y>}", n=n_t, nu=(pr.get("nu"), 4), y=(y_, 4)))
    else:
        cat.add(f"{b}-xi", r"$\xi$", xi, "mol", g, r"\xi", r"\xi = \frac{n_{\mathrm{B}}}{\nu_{\mathrm{B}}}",
                E(r"\frac{<n>}{<nu>}", n=n_ref, nu=(ref.get("nu"), 4)))
    reag = {str(k): v for k, v in (ins.get("reagents") or {}).items()}
    for j, x in enumerate((p.get("reactants") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species"))
        rb = f"{b}-e{j}"
        spec = reag.get(str(x.get("i"))) or {}
        cat.add(f"{rb}-eq", cat.tr("Äquivalente ", "Equivalents ") + lab, x.get("equiv"), "", g, "e", digits=3, kind="input")
        cat.add(f"{rb}-n", "$n$ " + lab, x.get("n_mol"), "mol", g, "n", r"n = e\,\nu\,\xi",
                E(r"<e> \cdot <nu> \cdot <x>", e=(x.get("equiv"), 4), nu=(x.get("nu"), 4), x=xi))
        cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m", r"m = \frac{n\,M}{P}",
                E(r"\frac{<n> \cdot <M>}{<P>}", n=x.get("n_mol"), M=(x.get("M"), 6), P=x.get("purity")))
        ev, wv = "", ""
        try:
            if spec.get("stock"):
                c_ = PR.stock_molarity(spec["stock"], x.get("M") or 1, PR.Sheet(), str(x.get("species")))
                ev, wv = r"V = \frac{n}{c}", E(r"\frac{<n>}{<c>} \cdot 1000", n=x.get("n_mol"), c=c_)
            elif spec.get("density"):
                ev, wv = r"V = \frac{m}{\rho}", E(r"\frac{<m>}{<r>}", m=x.get("m_g"), r=PR.density(spec["density"])["g_mL"])
        except _ERR:
            pass
        cat.add(f"{rb}-V", "$V$ " + lab, x.get("V_mL"), "mL", g, "V", ev or r"V = \frac{m}{\rho}", wv)
    typed = ins.get("extras") or []
    for j, x in enumerate((p.get("extras") or [])[:MAX_ITEMS], 1):
        lab = _txt(str(x.get("name")))
        rb = f"{b}-x{j}"
        spec = typed[j - 1] if j - 1 < len(typed) and isinstance(typed[j - 1], dict) else {}
        u_, val = x.get("unit"), x.get("value")
        rho = None
        try:
            rho = (PR.density(spec.get("density")) or {}).get("g_mL") if spec.get("density") else None
        except _ERR:
            rho = None
        if u_ == "mol%":
            cat.add(f"{rb}-n", "$n$ " + lab, x.get("n_mol"), "mol", g, "n", r"n = \frac{x}{100}\,n_{\mathrm{B}}", E(r"\frac{<x>}{100} \cdot <n>", x=val, n=n_ref))
        else:
            cat.add(f"{rb}-n", "$n$ " + lab, x.get("n_mol"), "mol", g, "n", kind="input")
        if rho is not None and x.get("V_mL") is not None:
            cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m", r"m = V\,\rho", E(r"<V> \cdot <r>", V=x.get("V_mL"), r=rho))
        elif u_ == "mol%" and spec.get("formula"):
            try:
                M_e = PR.form(spec["formula"])["M"]
            except _ERR:
                M_e = None
            cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m", "m = n M", E(r"<n> \cdot <M>", n=x.get("n_mol"), M=(M_e, 6)))
        else:
            cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m", kind="input")
        if u_ == "mol/L":
            cat.add(f"{rb}-V", "$V$ " + lab, x.get("V_mL"), "mL", g, "V", r"V = \frac{n_{\mathrm{B}}}{c} \cdot 1000", E(r"\frac{<n>}{<c>} \cdot 1000", n=n_ref, c=val))
        else:
            cat.add(f"{rb}-V", "$V$ " + lab, x.get("V_mL"), "mL", g, "V", kind="input")
    xl = p.get("xi_limiting")
    for j, x in enumerate((p.get("products") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species"))
        rb = f"{b}-p{j}"
        cat.add(f"{rb}-n", r"$n_\mathrm{th}$ " + lab, x.get("n_theor_mol"), "mol", g, r"n_{\mathrm{th}}", r"n_{\mathrm{th}} = \nu\,\xi_{\mathrm{lim}}",
                E(r"<nu> \cdot <x>", nu=(x.get("nu"), 4), x=xl))
        cat.add(f"{rb}-m", r"$m_\mathrm{th}$ " + lab, x.get("m_theor_g"), "g", g, r"m_{\mathrm{th}}", r"m_{\mathrm{th}} = n_{\mathrm{th}}\,M",
                E(r"<n> \cdot <M>", n=x.get("n_theor_mol"), M=(x.get("M"), 6)))
    sp = {t["i"]: t["species"] for t in r.get("terms") or []}
    prod_by = {x.get("i"): x for x in p.get("products") or []}
    for i, o in (p.get("observed") or {}).items():
        if o.get("kind") == "product":
            lab = _f_lab(sp.get(int(i), ""))
            cat.add(f"{b}-obs{i}-m", cat.tr("Isoliert ", "Isolated ") + lab, o.get("m_g"), "g", g, r"m_{\mathrm{iso}}", kind="measured")
            if o.get("yield") is not None:
                cat.add(f"{b}-obs{i}-y", cat.tr("Ausbeute ", "Yield ") + lab, 100 * o["yield"], "%", g, r"\eta",
                        r"\eta = \frac{m_{\mathrm{iso}}}{m_{\mathrm{th}}} " + PCT,
                        E(r"\frac{<a>}{<b>} " + PCT, a=o.get("m_g"), b=(prod_by.get(int(i)) or {}).get("m_theor_g")), digits=3)
    if r.get("metrics"):
        _metrics(cat, b, r["metrics"], g, used, p)


def _metrics(cat, b, m, g, used, plan=None):
    Ee = r"E = \frac{m_{\mathrm{ein}} - m_{\mathrm{P}}}{m_{\mathrm{P}}}" if cat.de else r"E = \frac{m_{\mathrm{in}} - m_{\mathrm{P}}}{m_{\mathrm{P}}}"
    Pe = r"\mathrm{PMI} = \frac{m_{\mathrm{ein}}}{m_{\mathrm{P}}}" if cat.de else r"\mathrm{PMI} = \frac{m_{\mathrm{in}}}{m_{\mathrm{P}}}"
    Re = r"\mathrm{RME} = \frac{m_{\mathrm{P}}}{m_{\mathrm{stoich}}} " + PCT
    plan = plan or {}
    mi, mp = m.get("m_in_g"), m.get("m_product_g")
    rows = plan.get("reactants") or []
    m_st = sum(x["m_g"] for x in rows if x.get("m_g") is not None) if rows else None
    we = E(r"\frac{<i> - <p>}{<p>}", i=mi, p=mp)
    wp = E(r"\frac{<i>}{<p>}", i=mi, p=mp)
    wr = E(r"\frac{<p>}{<s>} " + PCT, p=mp, s=m_st)
    if used is not None:
        cat.desc(_take(used, "e-faktor"), g, "E", Ee, we, m.get("E_factor"), "")
        cat.desc(_take(used, "pmi"), g, r"\mathrm{PMI}", Pe, wp, m.get("PMI"), "")
        cat.desc(_take(used, "rme"), g, r"\mathrm{RME}", Re, wr, 100 * m["RME"] if m.get("RME") is not None else None, "%")
    else:
        cat.add(f"{b}-E", cat.tr("E-Faktor", "E-factor"), m.get("E_factor"), "", g, "E", Ee, we, digits=3)
        cat.add(f"{b}-PMI", "PMI", m.get("PMI"), "", g, r"\mathrm{PMI}", Pe, wp, digits=3)
        cat.add(f"{b}-RME", "RME", 100 * m["RME"] if m.get("RME") is not None else None, "%", g, r"\mathrm{RME}", Re, wr, digits=3)
    if m.get("product_basis") == "isoliert":
        cat.add(f"{b}-mp", cat.tr("Produktmasse", "Product mass"), mp, "g", g, r"m_{\mathrm{P}}", kind="measured")
    else:
        cat.add(f"{b}-mp", cat.tr("Produktmasse", "Product mass"), mp, "g", g, r"m_{\mathrm{P}}", r"m_{\mathrm{P}} = m_{\mathrm{th}}", E("<a>", a=mp))
    msym = r"m_{\mathrm{ein}}" if cat.de else r"m_{\mathrm{in}}"
    parts = m.get("parts") or []
    cat.add(f"{b}-min", cat.tr("Einsatz", "Input"), mi, "g", g, msym, msym + r" = \sum_k m_k", E(_try(lambda: _plus(cat, [x.get("m_g") for x in parts]), "")) if parts else "")
    if m.get("solvent_share") is not None:
        ms = _try(lambda: sum(x["m_g"] for x in parts if x.get("kind") == "solvent"))
        cat.add(f"{b}-lm", cat.tr("Lösungsmittelanteil", "Solvent share"), 100 * m["solvent_share"], "%", g, r"w_{\mathrm{LM}}",
                r"w_{\mathrm{LM}} = \frac{m_{\mathrm{LM}}}{m_{\mathrm{ein}}} " .replace("ein", cat.tr("ein", "in")) + PCT,
                E(r"\frac{<a>}{<b>} " + PCT, a=ms, b=mi), digits=3)
    if m.get("atom_economy"):
        prod = next((x for x in plan.get("products") or [] if x.get("species") == m.get("product")), None)
        s_ = _try(lambda: sum(x["nu"] * x["M"] for x in rows if x.get("M")))
        wa = E(r"\frac{<p>}{<s>} " + PCT, p=(_try(lambda: prod["nu"] * prod["M"] if prod and prod.get("M") else None), 6), s=(s_, 6))
        cat.add(f"{b}-ae", cat.tr("Atomökonomie", "Atom economy"), 100 * m["atom_economy"], "%", g, r"\mathrm{AE}",
                r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT, wa, digits=3)


# ----------------------------------------------------------------------------- chain, shared, uncertainty, copied values
def _chain(cat, kept):
    r = kept.get("chain")
    if not r:
        return
    g = cat.g("ch")
    ok = [s for s in r.get("steps") or [] if s.get("ok")]
    h = r.get("hess") or {}
    by = {x.get("id"): x for x in h.get("rows") or []}
    f_eq = r"f_j = \max_t \frac{\sum_k \nu_{k,t}\,f_k}{\nu_{j,t}}"
    lg_w = lambda G: E(r"-\frac{<G> \cdot 1000}{<R> \cdot <T> \cdot \ln 10}", G=(G, 6), R=(C.R_GAS, 7), T=(TH.T0, 5))    # noqa: E731
    for s in ok[:MAX_ITEMS]:
        n = s["n"]
        lab = cat.tr(f"Schritt {n}", f"step {n}")
        cat.add(f"ke-s{n}-y", cat.tr("Ausbeute ", "Yield ") + lab, s.get("yield"), "%", g, r"\eta_{" + str(n) + "}", digits=3, kind="input")
        cat.add(f"ke-s{n}-f", cat.tr("Faktor ", "Factor ") + lab, s.get("mult"), "", g, r"f_{" + str(n) + "}", f_eq, digits=4)
        x = by.get(s.get("id")) or {}
        cat.add(f"ke-s{n}-dH", r"$\Delta_\mathrm{r}H^\circ$ " + lab, x.get("dH"), "kJ/mol", g, _DH, _DH + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}H^\circ_i", digits=5)
        cat.add(f"ke-s{n}-dG", r"$\Delta_\mathrm{r}G^\circ$ " + lab, x.get("dG"), "kJ/mol", g, _DG, _DG + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i", digits=5)
        cat.add(f"ke-s{n}-lgK", r"$\lg K$ " + lab, x.get("lgK"), "", g, r"\lg K", r"\lg K = -\frac{" + _DG + r" \cdot 1000}{R\,T^\circ \ln 10}",
                lg_w(x.get("dG")) if x.get("dG") is not None else "", digits=4)
    mults = [(s.get("mult"), s.get("n")) for s in ok if s.get("mult")]
    rsym = r"\mathrm{R}_{\mathrm{ges}}" if cat.de else r"\mathrm{R}_{\mathrm{tot}}"
    wtot = rsym + " = " + " + ".join(_coef(a) + r" \cdot \mathrm{R}_{" + str(b_) + "}" for a, b_ in mults[:8]) if mults else ""
    cat.desc("kette-gesamt", g, "", rsym + r" = \sum_s f_s\,\mathrm{R}_s", wtot)
    hr = h.get("rows") or []
    hsum = lambda q: _nusum(cat, [(x.get("mult"), x.get(q)) for x in hr])          # noqa: E731
    cat.desc("kette-dh", g, _DH, _DH + r" = \sum_s f_s\,\Delta_{\mathrm{r}}H^\circ_s", E(hsum("dH")), h.get("dH"), "kJ/mol")
    cat.add("ke-dG", r"$\Delta_\mathrm{r}G^\circ$ " + cat.tr("der Kette", "of the chain"), h.get("dG"), "kJ/mol", g, _DG,
            _DG + r" = \sum_s f_s\,\Delta_{\mathrm{r}}G^\circ_s", E(hsum("dG")), digits=5)
    cat.add("ke-lgK", r"$\lg K$ " + cat.tr("der Kette", "of the chain"), h.get("lgK"), "", g, r"\lg K", r"\lg K = \sum_s f_s\,\lg K_s", E(hsum("lgK")), digits=4)
    a = r.get("amounts") or {}
    p = a.get("product") or {}
    ni, nt = r"n_{\mathrm{ist}}" if cat.de else r"n_{\mathrm{act}}", r"n_{\mathrm{th}}"
    mi_ = r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}"
    target = a.get("mode") == "target"
    main = a.get("main") or {}
    M_ = main.get("M")
    st_m = next((s for s in ok if s.get("n") == main.get("n")), {})
    nu_m = next((Fraction(x["nu"]) for x in st_m.get("rows") or [] if x.get("species") == main.get("species") and x.get("side") == 1), None)
    if target:
        ys = [s["yield"] for s in ok if s.get("n", 0) <= (main.get("n") or 0) and s.get("xi")]
        wy = E(r"\left(" + r" \cdot ".join(cat.n(y_ / 100, 4) for y_ in ys) + r"\right) " + PCT) if ys else ""
        cat.desc("kette-ausbeute", g, r"\eta", r"\eta = \prod_s \eta_s", wy, a.get("yield_overall"), "%")
    else:
        cat.desc("kette-ausbeute", g, r"\eta", r"\eta = \frac{" + ni + "}{" + nt + "} " + PCT,
                 E(r"\frac{<a>}{<t>} " + PCT, a=p.get("n_actual"), t=p.get("n_theor")), a.get("yield_overall"), "%")
    spec_t = ((cat.state.get("chain") or {}).get("target") or {}) if isinstance(cat.state.get("chain"), dict) else {}
    t_mass = target and (CH.UNITS.get(str(spec_t.get("unit") or "g")) or ("",))[0] != "n"
    if target and not t_mass:
        cat.add("ke-n", cat.tr("Produkt: Stoffmenge", "Product: amount"), p.get("n_actual"), "mol", g, ni, kind="input")
    elif target:
        cat.add("ke-n", cat.tr("Produkt: Stoffmenge", "Product: amount"), p.get("n_actual"), "mol", g, ni, ni + " = " + mi_ + "/M",
                E(r"\frac{<m>}{<M>}", m=p.get("m_actual"), M=(M_, 6)))
    else:
        y_m = st_m.get("yield")
        cat.add("ke-n", cat.tr("Produkt: Stoffmenge", "Product: amount"), p.get("n_actual"), "mol", g, ni, ni + r" = \nu\,\xi\,\eta",
                E(r"<nu> \cdot <x> \cdot <y>", nu=_coef(nu_m) if nu_m is not None else None, x=st_m.get("xi"), y=(y_m / 100 if y_m is not None else None, 4)))
    if target and t_mass:
        cat.add("ke-m", cat.tr("Produkt: Masse", "Product: mass"), p.get("m_actual"), "g", g, mi_, kind="input")
    else:
        cat.add("ke-m", cat.tr("Produkt: Masse", "Product: mass"), p.get("m_actual"), "g", g, mi_, mi_ + " = " + ni + r"\,M", E(r"<n> \cdot <M>", n=p.get("n_actual"), M=(M_, 6)))
    cat.add("ke-nth", cat.tr("Produkt: Stoffmenge theoretisch", "Product: theoretical amount"), p.get("n_theor"), "mol", g, nt, nt + r" = \nu\,\xi_{100\,\%}",
            E(r"<nu> \cdot \xi_{100\,\%}", nu=_coef(nu_m) if nu_m is not None else None))
    cat.add("ke-mth", cat.tr("Produkt: Masse theoretisch", "Product: theoretical mass"), p.get("m_theor"), "g", g, r"m_{\mathrm{th}}", r"m_{\mathrm{th}} = " + nt + r"\,M",
            E(r"<n> \cdot <M>", n=p.get("n_theor"), M=(M_, 6)))
    feeds_in = ((cat.state.get("chain") or {}).get("feeds") or {}) if isinstance(cat.state.get("chain"), dict) else {}
    for j, x in enumerate((a.get("feeds") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species")) + " (" + cat.tr("Schritt ", "step ") + str(x.get("n_step")) + ")"
        st_ = next((s for s in ok if s.get("id") == x.get("step")), {})
        row = next((y for y in st_.get("rows") or [] if y.get("species") == x.get("species") and y.get("side") == -1), {})
        Mf = row.get("M")
        if Mf is None and x.get("n") and x.get("m") is not None:
            Mf = x["m"] / x["n"]
        if target:
            nu_f = next((t for t in [row.get("nu")] if t is not None), None)
            cat.add(f"ke-f{j}-n", "$n$ " + lab, x.get("n"), "mol", g, "n", r"n = \nu\,\xi", E(r"<nu> \cdot <x>", nu=_coef(nu_f) if nu_f else None, x=st_.get("xi")))
            cat.add(f"ke-f{j}-m", "$m$ " + lab, x.get("m"), "g", g, "m", "m = n M", E(r"<n> \cdot <M>", n=x.get("n"), M=(Mf, 6)))
        else:
            sp_ = _try(lambda: feeds_in.get(f"{x.get('step')}|{x.get('species')}") or {}, {})
            is_n = _try(lambda: (CH.UNITS.get(str(sp_.get("unit") or "g")) or ("",))[0] == "n", False)
            if is_n:
                cat.add(f"ke-f{j}-n", "$n$ " + lab, x.get("n"), "mol", g, "n", kind="input")
                cat.add(f"ke-f{j}-m", "$m$ " + lab, x.get("m"), "g", g, "m", "m = n M", E(r"<n> \cdot <M>", n=x.get("n"), M=(Mf, 6)))
            else:
                cat.add(f"ke-f{j}-n", "$n$ " + lab, x.get("n"), "mol", g, "n", r"n = \frac{m}{M}", E(r"\frac{<m>}{<M>}", m=x.get("m"), M=(Mf, 6)))
                cat.add(f"ke-f{j}-m", "$m$ " + lab, x.get("m"), "g", g, "m", kind="input")
    gr = r.get("green") or {}
    ov = r.get("overall") or {}
    spx = ov.get("species") or []
    pr_ = next((s for s in spx if s.get("key") == main.get("species") and s.get("side") == 1), None)
    in_ = [s for s in spx if s.get("side") == -1]
    wae = ""
    if pr_ and pr_.get("M") and in_ and all(s.get("M") for s in in_):
        wae = E(r"\frac{<p>}{<s>} " + PCT, p=(float(Fraction(pr_["coef"])) * pr_["M"], 6), s=(sum(float(Fraction(s["coef"])) * s["M"] for s in in_), 6))
    cat.add("ke-ae", cat.tr("Atomökonomie", "Atom economy"), gr.get("AE"), "%", g, r"\mathrm{AE}",
            r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT, wae, digits=3)
    ms = r"\sum m_{\mathrm{ein}}" if cat.de else r"\sum m_{\mathrm{feed}}"
    feed_m = [x["m"] for x in a.get("feeds") or [] if x.get("m") is not None]
    sum_f, mprod = sum(feed_m) if feed_m else None, p.get("m_actual")
    cat.add("ke-E", cat.tr("E-Faktor", "E-factor"), gr.get("E"), "", g, "E", r"E = \frac{" + ms + r" - m_{\mathrm{P}}}{m_{\mathrm{P}}}",
            E(r"\frac{<s> - <p>}{<p>}", s=sum_f, p=mprod), digits=3)
    cat.add("ke-PMI", "PMI", gr.get("PMI"), "", g, r"\mathrm{PMI}", r"\mathrm{PMI} = \frac{" + ms + r"}{m_{\mathrm{P}}}", E(r"\frac{<s>}{<p>}", s=sum_f, p=mprod), digits=3)


@_quiet(None)
def _loss_nums(cat, r):
    """(sum nu_g M_g, nu_E, M_B) of a TGA comparison row, by elementrechner.shared.theoretical_loss."""
    from . import shared as SH
    bound = cat.state.get("shared") if isinstance(cat.state.get("shared"), dict) else {}
    row = next((x for x in bound.get("rows") or [] if isinstance(x, dict) and x.get("key") == r.get("key")), None)
    if not row:
        return None
    try:
        th = SH.theoretical_loss(row["equation"], row.get("basis") or "")
        eq_ = C.parse_equation(row["equation"])
        coefs = C.balance(eq_)["coefs"]
        nu_r = next(float(c) for c, t in zip(coefs, eq_.terms) if t.side < 0)
    except _ERR:
        return None
    return sum(x["coef"] * x["M"] for x in th["gases"]), nu_r, th["M_basis"]


def _shared(cat, kept):
    g = cat.g("tga")
    for r in (kept.get("shared") or [])[:MAX_ITEMS]:
        lab = _txt(str(r.get("label")))
        k = f"tga-{r.get('key')}"
        cat.add(f"{k}-gem", cat.tr("Gemessener Verlust ", "Measured loss ") + lab, r.get("measured"), "%", g, r"w_{\mathrm{gem}}" if cat.de else r"w_{\mathrm{meas}}", digits=4, kind="measured")
        if r.get("error"):
            continue
        ln = _loss_nums(cat, r)
        cat.desc(f"{k}-theo", g, r"w_{\mathrm{th}}", r"w_{\mathrm{th}} = \frac{\sum \nu_{\mathrm{g}} M_{\mathrm{g}}}{\nu_{\mathrm{E}} M_{\mathrm{B}}} " + PCT,
                 E(r"\frac{<a>}{<b> \cdot <c>} " + PCT, a=(ln[0], 6), b=(ln[1], 4), c=(ln[2], 6)) if ln else "", r.get("theory"), "%")
        wm = r"w_{\mathrm{gem}}" if cat.de else r"w_{\mathrm{meas}}"
        cat.add(f"{k}-delta", r"$\Delta$ " + lab, r.get("delta"), "%", g, r"\Delta w", r"\Delta w = " + wm + r" - w_{\mathrm{th}}",
                E(r"<a>\,\% - <b>\,\%", a=r.get("measured"), b=r.get("theory")), digits=4)


_U_EQ = {"gum": r"u_{\mathrm{c}} = \sqrt{\sum_{i,j} c_i u_i\, r_{ij}\, c_j u_j}",
         "gauss": r"u_{\mathrm{c}} = \sqrt{\sum_i \left(c_i u_i\right)^2}"}


_ROOT = {"rect": r"\sqrt{3}", "tri": r"\sqrt{6}", "arcsine": r"\sqrt{2}", "normal": "3"}


@_quiet(("", "", ""))
def _u_input_work(cat, row):
    """(eq, worked equation, kind) of the standard uncertainty of an input, by labcalc.uncertainty.make_input and _part."""
    parts = [p for p in row.get("parts") or [] if isinstance(p, dict) and p.get("u") is not None]
    if len(parts) > 1:
        return r"u_i = \sqrt{\sum_k u_{i,k}^2}", E(r"\sqrt{" + " + ".join(_sq(cat, p["u"], 3) for p in parts[:6]) + (r" + \ldots" if len(parts) > 6 else "") + "}"), ""
    if not parts:
        return "", "", "input"
    p = parts[0]
    kd, a_, u_ = p.get("kind"), p.get("a"), p.get("u")
    if kd == "u":
        return "", "", "input"
    if kd == "U" and a_ and u_:
        return r"u_i = \frac{U}{k}", E(r"\frac{<a>}{<k>}", a=(a_, 4), k=(a_ / u_, 3)), ""
    if kd in ("limits", "rel", "spec", "resolution") and p.get("dist") in _ROOT:
        return r"u_i = \frac{a}{" + _ROOT[p["dist"]] + "}", E(r"\frac{<a>}{" + _ROOT[p["dist"]] + "}", a=(a_, 4)), ""
    if kd in ("repeats", "sd"):
        return r"u_i = \frac{s}{\sqrt{n}}", "", ""
    if kd == "ci":
        return r"u_i = \frac{a}{z}", "", ""
    return "", "", "input"


def _uncertainty(cat, kept):
    g = cat.g("unc")
    for r in kept.get("unc") or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", f"unc-{r.get('name') or 'y'}").strip("-") or "y"
        m, unit = r.get("method"), str(r.get("unit") or "")
        y_, U_, uc = r.get("value"), r.get("U"), r.get("u")
        pm = r"Y = " + cat.n(y_, 5) + r" \pm " + cat.n(U_, 3) if number(y_) is not None and number(U_) is not None else ""
        cat.desc(f"{key}-pm", g, "", r"Y = y \pm U", pm, y_, unit)
        rows = [x for x in r.get("budget") or [] if not x.get("exact")]
        if m in _U_EQ:
            cat.desc(f"{key}-U", g, "U", r"U = k\,u_{\mathrm{c}}", E(r"<k> \cdot <u>", k=(r.get("k"), 4), u=(uc, 4)), U_, unit)
            rss = math.sqrt(sum((x.get("cu") or 0) ** 2 for x in rows))
            plain = number(uc) is not None and abs(rss - uc) <= 1e-9 * max(abs(uc), 1e-300)
            wu = E(r"\sqrt{" + " + ".join(_sq(cat, x["cu"], 3) for x in rows[:6]) + (r" + \ldots" if len(rows) > 6 else "") + "}") if rows and plain else ""
            cat.desc(f"{key}-u", g, r"u_{\mathrm{c}}", _U_EQ[m], wu, uc, unit)
        elif m == "mc":
            cat.desc(f"{key}-U", g, "U", r"U = \max\left(\bar{y} - y_{\mathrm{u}},\,y_{\mathrm{o}} - \bar{y}\right)",
                     E(r"\max\left(<y> - <a>,\,<b> - <y>\right)", y=(y_, 6), a=(r.get("lo"), 6), b=(r.get("hi"), 6)), U_, unit)
            cat.desc(f"{key}-u", g, r"u_{\mathrm{c}}", r"u_{\mathrm{c}} = \sqrt{\frac{1}{M - 1}\sum_j \left(y_j - \bar{y}\right)^2}", "", uc, unit)
        elif m == "worst":
            cat.desc(f"{key}-U", g, "U", r"U = \max\left(U_-,\,U_+\right)", E(r"\max\left(<a>,\,<b>\right)", a=(r.get("U_minus"), 5), b=(r.get("U_plus"), 5)), U_, unit)
            cat.desc(f"{key}-u", g, r"u_{\mathrm{c}}", r"u_{\mathrm{c}} = \sqrt{\sum_i \left(c_i u_i\right)^2}", "", uc, unit)
        else:
            cat.desc(f"{key}-U", g, "U", "", "", U_, unit)
            cat.desc(f"{key}-u", g, r"u_{\mathrm{c}}", "", "", uc, unit)
        if m not in _U_EQ:
            continue
        label = _txt(str(r.get("label") or key))
        where = cat.g("unc", label)
        for row in rows[:MAX_ITEMS]:
            nm = str(row.get("name") or "")
            b, head = f"{key}-b-{slug_n(nm)}", _txt(nm)
            ue, uw, uk = _u_input_work(cat, row)
            cat.add(f"{b}-u", f"$u$ {head}", row.get("u"), str(row.get("unit") or ""), where, "u_i", ue, uw, digits=3, kind=uk)
            cat.add(f"{b}-c", f"$c$ {head}", row.get("c"), "", where, "c_i", r"c_i = \frac{\partial f}{\partial x_i}", digits=3)
            cat.add(f"{b}-cu", cat.tr("Beitrag ", "Contribution ") + head, row.get("cu"), unit, where, r"\left|c_i\right| u_i", r"\left|c_i\right| u_i",
                    E(r"\left|<c>\right| \cdot <u>", c=(row.get("c"), 4), u=(row.get("u"), 3)), digits=3)
            cat.add(f"{b}-anteil", cat.tr("Anteil ", "Share ") + head, row.get("share"), "%", where, "w_i",
                    r"w_i = \frac{\left(c_i u_i\right)^2}{u_{\mathrm{c}}^2} " + PCT, E(r"\frac{<a>^2}{<b>^2} " + PCT, a=(row.get("cu"), 3), b=(uc, 3)), digits=3)


def _copied(cat, values):
    g = cat.g("val")
    count = 0
    for v in values or []:
        if not isinstance(v, dict) or count >= MAX_ITEMS:
            continue
        try:
            n = float(str(v.get("value")).replace(",", ".").strip())
        except ValueError:
            continue
        count += 1
        name = str(v.get("label") or v.get("sym") or count)[:60]
        cat.add(f"wert-{count}", _txt(name), n, str(v.get("unit") or "")[:20], g, digits=6, kind="literature" if v.get("source") else "input")


# ----------------------------------------------------------------------------- entry point
def add_catalogue(b, lang, res, state, used, ntex, nplain, unit_tex):
    """All values beyond the ones the sections print, and the description of those they do."""
    cat = Cat(b, lang, ntex, nplain, unit_tex, state)
    kept = getattr(used, "kept", {})
    eqr = res.get("equation") or {}
    ok = eqr.get("status") in ("ok", "given_ok")
    th, rx = eqr.get("thermo"), eqr.get("redox")
    steps = []
    if ok:
        steps.append(lambda: _stoich(cat, eqr, used))
        if th and th.get("rows"):
            steps.append(lambda: _thermo(cat, th, eqr))
        if rx and not rx.get("skip") and (rx.get("redox") or rx.get("half")):
            steps.append(lambda: _redox(cat, rx, eqr))
    for name, fn in (("equilibrium", lambda: _equilibrium(cat, res["equilibrium"], used)), ("ph", lambda: _ph(cat, res["ph"])),
                     ("titration", lambda: _titration(cat, res["titration"])), ("species", lambda: _species(cat, res, used)),
                     ("empirical", lambda: _empirical(cat, res["empirical"])), ("nuclear", lambda: _nuclear(cat, res, used)),
                     ("saturation", lambda: _saturation(cat, res["saturation"])), ("vapor", lambda: _vapor(cat, res["vapor"])),
                     ("speciation", lambda: _speciation(cat, res["speciation"])), ("assay", lambda: _assay(cat, res["assay"])), ("kinetics", lambda: _kinetics(cat, res, used)),
                     ("echem", lambda: _echem(cat, res))):
        if res.get(name):
            steps.append(fn)
    steps.append(lambda: _design(cat, kept, used))
    if res.get("prep") or res.get("plans"):
        steps.append(lambda: _prep(cat, res, used))
    steps += [lambda: _chain(cat, kept), lambda: _shared(cat, kept), lambda: _uncertainty(cat, kept),
              lambda: _copied(cat, state.get("values") if isinstance(state.get("values"), list) else None)]
    for step in steps:
        try:
            step()
        except _ERR:                     # a value list must never take the report down
            if os.environ.get("FOLIO_STRICT_IDS"):
                raise
    cat.flush()
