"""Report values of the Elementrechner: every number of its key rows, result texts and tables, in groups and with the
equation it is calculated from.

The numbers are read from the result objects of the analysis, the same objects the figures and tables print. Only the
plain statistics of a measured or simulated series (mean, change, percent change) are worked out here; their equations
stand with the value. A number that is looked up or typed in gets no equation.
"""
from __future__ import annotations

import math
import os
import re
from fractions import Fraction

from labbundle import tex_escape
from labcalc import chem as C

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
          "sat": ("Sättigungsindex", "Saturation index"), "vap": ("Dampfdruck", "Vapour pressure"),
          "col": ("Kolligative Eigenschaften", "Colligative properties"), "spz": ("Speziation", "Speciation"),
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


class Cat:
    def __init__(self, b, lang, ntex, nplain, unit_tex):
        self.b, self.lang, self.de = b, lang, lang != "en"
        self.ntex, self.nplain, self.unit_tex = ntex, nplain, unit_tex
        self.taken = {v["key"] for v in b.values}
        self.info = {}

    def tr(self, de, en):
        return de if self.de else en

    def g(self, name, extra="") -> str:
        return GROUPS[name][0 if self.de else 1] + (f": {extra}" if extra else "")

    def n(self, v, d=4) -> str:
        return self.ntex(v, d, self.lang)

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

    def add(self, base, label, v, unit="", group="", sym="", eq="", eqn="", digits=4) -> str:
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
        self.b.describe_values({k: {"group": group, "sym": sym, "eq": one_line(eq), "eqn": one_line(eqn), "num": n, "unit": unit}})
        return k

    def desc(self, key, group, sym="", eq="", eqn="", num=None, unit=""):
        if key:
            self.info[key] = {"group": group, "sym": sym, "eq": one_line(eq), "eqn": one_line(eqn), "num": number(num), "unit": unit}

    def flush(self):
        self.b.describe_values(self.info)


def stats(cat, base, head, group, xs, ys, yt="y", xt="x", yu="", digits=4):
    """Mean, change and percent change of a series (x ascending in the order given)."""
    pts = [(number(a), number(b)) for a, b in zip(xs or [], ys or [])]
    pts = [p for p in pts if p[0] is not None and p[1] is not None]
    n = len(pts)
    if n < 2:
        return
    X, Y = [p[0] for p in pts], [p[1] for p in pts]
    first, last, lo, hi = Y[0], Y[-1], min(Y), max(Y)
    mean, delta = sum(Y) / n, last - first

    def add(suffix, de, en, v, unit=yu, sym="", eq="", eqn=""):
        cat.add(f"{base}-{suffix}", f"{head}: {cat.tr(de, en)}", v, unit, group, sym.replace("@", yt),
                eq.replace("@", yt).replace("#", xt), eqn, digits)

    add("erster", "erster Wert", "first value", first, sym="{@}_{1}")
    add("letzter", "letzter Wert", "last value", last, sym="{@}_{n}")
    add("min", "Minimum", "minimum", lo, sym=r"{@}_{\min}", eq=r"{@}_{\min} = \min_i {@}_{i}")
    add("max", "Maximum", "maximum", hi, sym=r"{@}_{\max}", eq=r"{@}_{\max} = \max_i {@}_{i}")
    add("mittel", "Mittelwert", "mean", mean, sym=r"\bar{@}", eq=r"\bar{@} = \frac{1}{n}\sum_{i=1}^{n} {@}_{i}")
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
        eq=r"\overline{\Delta @} = \frac{1}{n-1}\sum_{i=1}^{n-1}\left({@}_{i+1} - {@}_{i}\right) = \frac{{@}_{n} - {@}_{1}}{n-1}")
    if all(v != 0 for v in Y[:-1]):
        sp = [100 * (Y[i + 1] - Y[i]) / Y[i] for i in range(n - 1)]
        add("schritt-prozent", "mittlere prozentuale Änderung je Schritt (negativ: Abnahme)",
            "mean percent change per step (negative: decline)", sum(sp) / (n - 1), "%", r"\overline{\Delta {@}_{\%}}",
            r"\overline{\Delta {@}_{\%}} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{@}_{i}} " + PCT)
    if all(X[i + 1] != X[i] for i in range(n - 1)):
        sl = [(Y[i + 1] - Y[i]) / (X[i + 1] - X[i]) for i in range(n - 1)]
        add("steigung", "mittlere Steigung", "mean slope", sum(sl) / (n - 1), "", r"\overline{\Delta @/\Delta #}".replace("#", xt),
            r"\overline{\Delta @/\Delta #} = \frac{1}{n-1}\sum_{i=1}^{n-1}\frac{{@}_{i+1} - {@}_{i}}{{#}_{i+1} - {#}_{i}}")
    if hi != 0 and Y.index(hi) < n - 1:
        add("abfall", "Abnahme vom Maximum bis zum letzten Wert", "decline from the maximum to the last value",
            100 * (hi - last) / hi, "%", r"D_{\%}", r"D_{\%} = \frac{{@}_{\max} - {@}_{n}}{{@}_{\max}} " + PCT)


# ----------------------------------------------------------------------------- equation, stoichiometry
def _stoich(cat, eqr, used):
    cat.desc("gleichung" if cat.de else "equation", cat.g("eq"))
    gb = cat.g("eq", cat.tr("Bilanz", "balance"))
    for r in (eqr.get("balance") or [])[:MAX_ITEMS]:
        name = cat.tr("Ladung", "Charge") if r.get("row") == "Ladung" else _txt(str(r.get("row")))
        cat.add(f"bilanz-{r.get('row')}-l", f"{name}: {cat.tr('links', 'left side')}", r.get("left"), "", gb, digits=6)
        cat.add(f"bilanz-{r.get('row')}-r", f"{name}: {cat.tr('rechts', 'right side')}", r.get("right"), "", gb, digits=6)
    st = eqr.get("stoich")
    if not st:
        return
    g = cat.g("st")
    species = eqr["species"]
    nuc = bool(eqr.get("nuclear"))
    tex = [_sp(s.get("text"), nuc) for s in species]
    x = st["extent"]
    lim = st["limiting"]
    lim_row = next((r for r in st["rows"] if r["i"] == lim), {})
    nu_l, n_l = number(lim_row.get("nu")), number(lim_row.get("n_start"))
    eqn = (r"\xi = \frac{" + cat.n(n_l) + "}{" + cat.n(nu_l) + "} = " + cat.n(x)) if nu_l and n_l is not None else ""
    cat.desc("umsatz" if cat.de else "extent", g, r"\xi", r"\xi = \min_i \frac{n_i}{\nu_i}", eqn, x, "mol")
    cat.desc("limitierend" if cat.de else "limiting", g)
    used_w, left = cat.tr("umg", "used"), cat.tr("rest", "left")
    for r in st["rows"]:
        f, t = species[r["i"]]["formula"], tex[r["i"]]
        if r["side"] > 0:
            if r.get("m_theor") is not None:
                cat.desc(_take(used, "masse-" + f), g, r"m_{\mathrm{th}}", r"m_{\mathrm{th}} = n_{\mathrm{th}}\,M", "", r["m_theor"], "g")
            cat.desc(_take(used, "stoffmenge-" + f), g, r"n_{\mathrm{th}}", r"n_{\mathrm{th}} = \nu\,\xi", "", r["n_theor"], "mol")
            if r.get("yield_pct") is not None:
                cat.desc(_take(used, "ausbeute-" + f), g, r"\eta",
                         r"\eta = \frac{n_{\mathrm{ist}}}{n_{\mathrm{th}}} " + PCT if cat.de else r"\eta = \frac{n_{\mathrm{act}}}{n_{\mathrm{th}}} " + PCT,
                         "", r["yield_pct"], "%")
    for a in st.get("atom_economy") or []:
        f = species[a["i"]]["formula"]
        cat.desc(_take(used, "ae-" + f), g, r"\mathrm{AE}",
                 r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT, "", a["pct"], "%")
    for r in st["rows"][:MAX_ITEMS]:
        i, t = r["i"], tex[r["i"]]
        lab, base = _m(t), f"st-{i + 1}"
        cat.add(f"{base}-nu", r"$\nu$ " + lab, r.get("nu"), "", g, r"\nu", digits=6)
        cat.add(f"{base}-M", cat.tr("Molare Masse ", "Molar mass ") + lab, r.get("M"), "g/mol", g, "M",
                r"M = \sum_k n_k A_{\mathrm{r},k}", digits=6)
        if r["side"] < 0:
            cat.add(f"{base}-n0", cat.tr("Eingesetzte Stoffmenge ", "Initial amount ") + lab, r.get("n_start"), "mol", g, "n_0")
            cat.add(f"{base}-m0", cat.tr("Eingesetzte Masse ", "Initial mass ") + lab, r.get("m_start"), "g", g, "m_0", "m_0 = n_0 M")
            nsym = r"n_{\mathrm{" + used_w + "}}"
            cat.add(f"{base}-n", cat.tr("Umgesetzte Stoffmenge ", "Amount used ") + lab, r.get("n_used"), "mol", g, nsym, nsym + r" = \nu\,\xi")
            msym = r"m_{\mathrm{" + used_w + "}}"
            cat.add(f"{base}-m", cat.tr("Umgesetzte Masse ", "Mass used ") + lab, r.get("m_used"), "g", g, msym, msym + " = " + nsym + " M")
            nrs = r"n_{\mathrm{" + left + "}}"
            cat.add(f"{base}-nrest", cat.tr("Rest Stoffmenge ", "Amount left ") + lab, r.get("n_left"), "mol", g, nrs, nrs + r" = n_0 - \nu\,\xi")
            mrs = r"m_{\mathrm{" + left + "}}"
            cat.add(f"{base}-mrest", cat.tr("Rest Masse ", "Mass left ") + lab, r.get("m_left"), "g", g, mrs, mrs + " = " + nrs + " M")


# ----------------------------------------------------------------------------- thermochemistry
_DH, _DS, _DG = r"\Delta_{\mathrm{r}}H^\circ", r"\Delta_{\mathrm{r}}S^\circ", r"\Delta_{\mathrm{r}}G^\circ"


def _thermo(cat, th):
    g, gf = cat.g("th"), cat.g("thf")
    for r in [x for x in th.get("rows") or [] if "error" not in x][:MAX_ITEMS]:
        lab, base = _lab(r.get("text") or r.get("species")), f"th-{r['i'] + 1}"
        cat.add(f"{base}-H", r"$\Delta_\mathrm{f}H^\circ$ " + lab, r.get("H"), "kJ/mol", gf, r"\Delta_{\mathrm{f}}H^\circ", digits=5)
        cat.add(f"{base}-G", r"$\Delta_\mathrm{f}G^\circ$ " + lab, r.get("G"), "kJ/mol", gf, r"\Delta_{\mathrm{f}}G^\circ", digits=5)
        cat.add(f"{base}-S", r"$S^\circ$ " + lab, r.get("S"), "J/(mol·K)", gf, r"S^\circ", digits=5)
        cat.add(f"{base}-Cp", r"$C_p^\circ$ " + lab, r.get("Cp"), "J/(mol·K)", gf, r"C_p^\circ", digits=5)
        cat.add(f"{base}-uH", r"$u(\Delta_\mathrm{f}H^\circ)$ " + lab, r.get("uH"), "kJ/mol", gf, r"u(\Delta_{\mathrm{f}}H^\circ)", digits=3)
        cat.add(f"{base}-uS", r"$u(S^\circ)$ " + lab, r.get("uS"), "J/(mol·K)", gf, r"u(S^\circ)", digits=3)
    if th.get("error"):
        return
    dH, dS, dG = th.get("dH"), th.get("dS"), th.get("dG")
    cat.desc("dH-r", g, _DH, _DH + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}H^\circ_i", "", dH, "kJ/mol")
    cat.desc("dS-r", g, _DS, _DS + r" = \sum_i \nu_i\,S^\circ_i", "", dS, "J/(mol·K)")
    if th.get("dG_HS") is not None:
        eq = _DG + " = " + _DH + r" - T^\circ\,\frac{" + _DS + "}{1000}"
        eqn = _DG + " = " + cat.n(dH, 6) + r" - 298{,}15 \cdot \frac{" .replace("{,}", "{,}" if cat.de else ".") + cat.n(dS, 6) + "}{1000} = " + cat.n(dG, 6)
    else:
        eq, eqn = _DG + r" = \sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i", ""
    cat.desc("dG-r", g, _DG, eq, eqn, dG, "kJ/mol")
    k_eq = r"K = \exp\left(-\frac{" + _DG + r" \cdot 1000}{R\,T^\circ}\right)"
    lg_eq = r"\lg K = -\frac{" + _DG + r" \cdot 1000}{R\,T^\circ \ln 10}"
    cat.desc("K-298", g, "K", k_eq, "", th.get("K"), "")
    cat.desc("lgK-298", g, r"\lg K", lg_eq, "", th.get("lgK"), "")
    cat.desc("T-star", g, "T^*", r"T^* = \frac{" + _DH + r" \cdot 1000}{" + _DS + "}", "", th.get("T_star"), "K")
    cat.add("th-lnK", r"$\ln K$ (298{,}15\,K)" if cat.de else r"$\ln K$ (298.15\,K)", th.get("lnK"), "", g, r"\ln K",
            r"\ln K = -\frac{" + _DG + r" \cdot 1000}{R\,T^\circ}", digits=5)
    cat.add("th-dGf", r"$\sum_i \nu_i\,\Delta_\mathrm{f}G^\circ_i$", th.get("dG_f"), "kJ/mol", g, r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{f}}",
            r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{f}} = \sum_i \nu_i\,\Delta_{\mathrm{f}}G^\circ_i", digits=6)
    cat.add("th-dCp", r"$\Delta_\mathrm{r}C_p^\circ$", th.get("dCp"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}C_p^\circ",
            r"\Delta_{\mathrm{r}}C_p^\circ = \sum_i \nu_i\,C^\circ_{p,i}", digits=5)
    cat.add("th-uH", r"$u(\Delta_\mathrm{r}H^\circ)$", th.get("uH"), "kJ/mol", g, r"u(" + _DH + ")",
            r"u(" + _DH + r") = \sqrt{\sum_i \left(\nu_i\,u(\Delta_{\mathrm{f}}H^\circ_i)\right)^2}", digits=3)
    cat.add("th-uS", r"$u(\Delta_\mathrm{r}S^\circ)$", th.get("uS"), "J/(mol·K)", g, r"u(" + _DS + ")",
            r"u(" + _DS + r") = \sqrt{\sum_i \left(\nu_i\,u(S^\circ_i)\right)^2}", digits=3)
    if th.get("dn_gas"):
        cat.add("th-dn", r"$\Delta n_\mathrm{g}$", th["dn_gas"], "", g, r"\Delta n_{\mathrm{g}}", r"\Delta n_{\mathrm{g}} = \sum_{i\,(\mathrm{g})} \nu_i", digits=4)
    cat.add("th-lgKc", r"$\lg K_c$", th.get("lgKc"), "", g, r"\lg K_c",
            r"\lg K_c = \lg K + \Delta n_{\mathrm{g}} \lg\frac{p^\circ}{R\,T^\circ c^\circ}", digits=4)
    cat.add("th-bond", cat.tr("Schätzung aus Bindungsenthalpien", "Estimate from bond enthalpies"),
            (th.get("bond_estimate") or {}).get("dH_est"), "kJ/mol", g, _DH, digits=4)
    ht = th.get("heat") or {}
    cat.desc("Q-r", g, "Q", r"Q = \xi\," + _DH, "", ht.get("Q_kJ"), "kJ")
    per = ht.get("per_reactant") or []
    if ht.get("combustion") and per:
        cat.desc("hv", g, r"H_{\mathrm{v}}", r"H_{\mathrm{v}} = -\frac{" + _DH + r"}{\nu\,M}", "", -per[0]["per_kg"] / 1000, "MJ/kg")
    for p in per[:MAX_ITEMS]:
        lab = _lab(p.get("species"))
        cat.add(f"th-q{p['i'] + 1}-mol", cat.tr("Reaktionsenthalpie je mol ", "Reaction enthalpy per mol of ") + lab, p.get("per_mol"), "kJ/mol", g,
                r"\Delta_{\mathrm{r}}H^\circ/\nu", _DH + r"/\nu", digits=5)
        cat.add(f"th-q{p['i'] + 1}-kg", cat.tr("Reaktionsenthalpie je kg ", "Reaction enthalpy per kg of ") + lab, p.get("per_kg"), "kJ/kg", g,
                r"q_{m}", r"q_{m} = \frac{" + _DH + r"}{\nu\,M} \cdot 1000", digits=5)
    _thermo_t(cat, th, dH, dS)


def _thermo_t(cat, th, dH, dS):
    g = cat.g("tt")
    ct = th.get("cpT") if th.get("cpT") and not th["cpT"].get("error") else None
    lg_t = r"\lg K(T) = -\frac{\Delta_{\mathrm{r}}G^\circ(T) \cdot 1000}{R\,T \ln 10}"
    dg_t = r"\Delta_{\mathrm{r}}G^\circ(T) = \Delta_{\mathrm{r}}H^\circ(T) - T\,\frac{\Delta_{\mathrm{r}}S^\circ(T)}{1000}"
    if ct and ct.get("model") in ("cp", "cp298"):
        cat.desc("dG-T", g, r"\Delta_{\mathrm{r}}G^\circ(T)", dg_t, "", ct.get("dG_T"), "kJ/mol")
        cat.desc("lgK-T", g, r"\lg K(T)", lg_t, "", ct.get("lgK_T"), "")
        cat.add("tt-T", cat.tr("Temperatur $T$", "Temperature $T$"), ct.get("T"), "K", g, "T", digits=5)
        if ct["model"] == "cp":
            eh = r"\Delta_{\mathrm{r}}H^\circ(T) = \Delta_{\mathrm{r}}H^\circ + \sum_i \nu_i\left[H_i^\circ(T) - H_i^\circ(T^\circ)\right]"
            es = r"\Delta_{\mathrm{r}}S^\circ(T) = \Delta_{\mathrm{r}}S^\circ + \sum_i \nu_i\left[S_i^\circ(T) - S_i^\circ(T^\circ)\right]"
        else:
            eh = r"\Delta_{\mathrm{r}}H^\circ(T) = \Delta_{\mathrm{r}}H^\circ + \frac{\Delta_{\mathrm{r}}C_p^\circ\,(T - T^\circ)}{1000}"
            es = r"\Delta_{\mathrm{r}}S^\circ(T) = \Delta_{\mathrm{r}}S^\circ + \Delta_{\mathrm{r}}C_p^\circ \ln\frac{T}{T^\circ}"
        cat.add("tt-dH", r"$\Delta_\mathrm{r}H^\circ(T)$", ct.get("dH_T"), "kJ/mol", g, r"\Delta_{\mathrm{r}}H^\circ(T)", eh, digits=6)
        cat.add("tt-dS", r"$\Delta_\mathrm{r}S^\circ(T)$", ct.get("dS_T"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}S^\circ(T)", es, digits=6)
        cat.add("tt-dCp", r"$\Delta_\mathrm{r}C_p^\circ(T)$", ct.get("dCp_T"), "J/(mol·K)", g, r"\Delta_{\mathrm{r}}C_p^\circ(T)",
                r"\Delta_{\mathrm{r}}C_p^\circ(T) = \sum_i \nu_i\,C^\circ_{p,i}(T)", digits=5)
        cat.add("tt-lgKc", r"$\lg K_c(T)$", ct.get("lgKc_T"), "", g, r"\lg K_c(T)",
                r"\lg K_c(T) = \lg K(T) + \Delta n_{\mathrm{g}} \lg\frac{p^\circ}{R\,T\,c^\circ}", digits=4)
        const = ct.get("const") or {}
        cat.add("tt-dG-konst", cat.tr(r"$\Delta_\mathrm{r}G^\circ(T)$ mit konstantem $\Delta H$, $\Delta S$",
                                      r"$\Delta_\mathrm{r}G^\circ(T)$ with constant $\Delta H$, $\Delta S$"), const.get("dG_T"), "kJ/mol", g,
                r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{konst}}(T)" if cat.de else r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{const}}(T)",
                (r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{konst}}(T)" if cat.de else r"\Delta_{\mathrm{r}}G^\circ_{\mathrm{const}}(T)")
                + " = " + _DH + r" - T\,\frac{" + _DS + "}{1000}", digits=6)
        cat.add("tt-lgK-konst", cat.tr(r"$\lg K(T)$ mit konstantem $\Delta H$, $\Delta S$", r"$\lg K(T)$ with constant $\Delta H$, $\Delta S$"),
                const.get("lgK_T"), "", g, r"\lg K(T)", digits=4)
        cat.add("tt-Teq", cat.tr(r"Temperatur mit $\Delta_\mathrm{r}G^\circ = 0$", r"Temperature with $\Delta_\mathrm{r}G^\circ = 0$"),
                ct.get("T_eq"), "K", g, r"T_{\mathrm{eq}}", r"\Delta_{\mathrm{r}}G^\circ(T_{\mathrm{eq}}) = 0", digits=5)
    elif th.get("approx_T") and th.get("dG_T") is not None:
        cat.add("tt-T", cat.tr("Temperatur $T$", "Temperature $T$"), th.get("T"), "K", g, "T", digits=5)
        cat.add("tt-dG", r"$\Delta_\mathrm{r}G^\circ(T)$", th.get("dG_T"), "kJ/mol", g, r"\Delta_{\mathrm{r}}G^\circ(T)",
                r"\Delta_{\mathrm{r}}G^\circ(T) = " + _DH + r" - T\,\frac{" + _DS + "}{1000}", digits=6)
        cat.add("tt-lgK", r"$\lg K(T)$", th.get("lgK_T"), "", g, r"\lg K(T)", lg_t, digits=4)


# ----------------------------------------------------------------------------- redox
def _redox(cat, rx):
    g = cat.g("rx")
    nE = number(rx.get("n"))
    cat.desc("n-e", g, "n", "", "", nE, "")
    E = rx.get("E_half") or {}
    if E.get("E0") is not None:
        cat.desc("E0-half", g, r"E^\circ", r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}", "", E["E0"], "V")
        cat.add("rx-dG-half", r"$\Delta_\mathrm{r}G^\circ$ " + cat.tr("der Halbreaktion", "of the half-reaction"), E.get("dG_red"), "kJ/mol", g,
                r"\Delta_{\mathrm{r}}G^\circ", digits=5)
    pot, hv = rx.get("potential") or {}, rx.get("halves") or {}
    E0 = pot.get("E0_cell", pot.get("E0"))
    if E0 is not None:
        cath, an = cat.tr("Kathode", "cathode"), cat.tr("Anode", "anode")
        eq = (r"E^\circ = E^\circ_{\mathrm{" + cath + r"}} - E^\circ_{\mathrm{" + an + "}}" if hv.get("E0_cell_halves") is not None
              else r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}")
        cat.desc("E0-r", g, r"E^\circ", eq, "", E0, "V")
        if nE:
            cat.add("rx-dG", r"$\Delta_\mathrm{r}G^\circ = -nFE^\circ$", -nE * C.FARADAY * float(E0) / 1000, "kJ/mol", g,
                    r"\Delta_{\mathrm{r}}G^\circ", r"\Delta_{\mathrm{r}}G^\circ = -\frac{n F E^\circ}{1000}", digits=5)
        if pot.get("E0_src") == "halves" and pot.get("E0") is not None:
            cat.add("rx-E0-dG", r"$E^\circ$ " + cat.tr(r"aus $\Delta_\mathrm{r}G^\circ$", r"from $\Delta_\mathrm{r}G^\circ$"), pot["E0"], "V", g,
                    r"E^\circ", r"E^\circ = -\frac{\Delta_{\mathrm{r}}G^\circ \cdot 1000}{n F}", digits=5)
    for side, de, en in (("oxidation", "Oxidation (Anode)", "Oxidation (anode)"), ("reduction", "Reduktion (Kathode)", "Reduction (cathode)")):
        h = hv.get(side) or {}
        cat.add(f"rx-E0-{side}", r"$E^\circ$ " + cat.tr(de, en), h.get("E0"), "V", g, r"E^\circ", digits=5)
    ne = rx.get("nernst") or {}
    if ne.get("E") is not None:
        if ne.get("lnQ"):
            cat.desc("E-r", g, "E", r"E = E^\circ - \frac{R T}{n F}\ln Q", "", ne["E"], "V")
        cat.add("rx-lnQ", r"$\ln Q$", ne.get("lnQ"), "", g, r"\ln Q", r"\ln Q = \sum_i \nu_i \ln a_i", digits=4)
        cat.add("rx-T", cat.tr("Temperatur (Nernst)", "Temperature (Nernst)"), ne.get("T"), "K", g, "T", digits=5)
    fa = rx.get("faraday") or {}
    if fa.get("Q") is None or fa.get("error"):
        return
    gf = cat.g("fa")
    cat.add("fa-Q", cat.tr("Ladung $Q$", "Charge $Q$"), fa["Q"], "C", gf, "Q", digits=5)
    cat.add("fa-ne", r"$n(\mathrm{e^-})$", fa.get("n_e"), "mol", gf, r"n(\mathrm{e^-})", r"n(\mathrm{e^-}) = \frac{Q}{F}")
    cat.add("fa-xi", r"$\xi$", fa.get("xi"), "mol", gf, r"\xi", r"\xi = \eta\,\frac{Q}{n F}")
    cat.add("fa-xi0", r"$\xi_0$ ($\eta = 1$)", fa.get("xi0"), "mol", gf, r"\xi_0", r"\xi_0 = \frac{Q}{n F}")
    if fa.get("eta") is not None:
        cat.add("fa-eta", cat.tr(r"Stromausbeute $\eta$", r"Current efficiency $\eta$"), 100 * fa["eta"], "%", gf, r"\eta", digits=4)
    for w in (fa.get("rows") or [])[:MAX_ITEMS]:
        t = _lab(w.get("species"))
        b = f"fa-{w['i'] + 1}"
        cat.add(f"{b}-n", "$n$ " + t, w.get("n_mol"), "mol", gf, "n", r"n = \nu\,\xi")
        cat.add(f"{b}-m", "$m$ " + t, w.get("m_g"), "g", gf, "m", r"m = \nu\,\xi\,M")
        cat.add(f"{b}-m0", "$m_0$ " + t, w.get("m0_g"), "g", gf, "m_0", r"m_0 = \nu\,\xi_0\,M")
        cat.add(f"{b}-mist", cat.tr("$m$ gemessen ", "$m$ measured ") + t, w.get("m_actual_g"), "g", gf, r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}")
        if w.get("yield") is not None:
            mi = r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}"
            cat.desc(f"Y-el{w['i']}", gf, r"Y", "Y = \\frac{" + mi + "}{m_0} " + PCT, "", 100 * w["yield"], "%")


# ----------------------------------------------------------------------------- equilibrium, pH, titration
def _equilibrium(cat, r, used):
    g = cat.g("gg")
    cat.desc(_take(used, "gleichgewicht-xi"), g, r"\xi", r"\sum_i \nu_i \ln a_i(\xi) = \ln K", "", r.get("xi"), "mol")
    cat.desc(_take(used, "gleichgewicht-lgk"), g, r"\lg K", r"\lg K = \frac{\ln K}{\ln 10}", "", r.get("lgK"), "")
    cat.add("gg-lnK", r"$\ln K$", r.get("lnK"), "", g, r"\ln K", digits=5)
    cat.add("gg-T", cat.tr("Temperatur $T$", "Temperature $T$"), r.get("T"), "K", g, "T", digits=5)
    cat.add("gg-p", cat.tr("Druck $p$", "Pressure $p$"), r.get("p_bar"), "bar", g, "p", digits=5)
    cat.add("gg-V", cat.tr("Volumen $V$", "Volume $V$"), r.get("V_L"), "L", g, "V", digits=5)
    if r.get("conversion") is not None:
        cat.add("gg-umsatzgrad", cat.tr("Umsatzgrad", "Conversion"), 100 * r["conversion"], "%", g, "X",
                r"X = \frac{\xi}{\min_i \left(n_{0,i}/\left|\nu_i\right|\right)} " + PCT, digits=4)
    for k, x in enumerate((r.get("rows") or [])[:MAX_ITEMS], 1):
        t = _m(x.get("tex")) or _txt(str(x.get("name")))
        cat.add(f"gg-{k}-n0", "$n_0$ " + t, x.get("n0"), "mol", g, "n_0")
        cat.add(f"gg-{k}-n", "$n$ " + t, x.get("n"), "mol", g, "n", r"n_i = n_{0,i} + \nu_i\,\xi", digits=5)
        cat.add(f"gg-{k}-x", "$x$ " + t, x.get("x"), "", g, "x", r"x_i = \frac{n_i}{\sum_{j\,(\mathrm{g})} n_j}")
        cat.add(f"gg-{k}-c", "$c$ " + t, x.get("c"), "mol/L", g, "c", r"c_i = \frac{n_i}{V}")
        cat.add(f"gg-{k}-p", "$p_i$ " + t, x.get("p_bar"), "bar", g, "p_i", r"p_i = x_i\,p")


def _ph(cat, ph):
    g, gs = cat.g("ph"), cat.g("phs")
    cat.desc("ph", g, r"\mathrm{pH}", r"\mathrm{pH} = -\lg c(\mathrm{H^+})", "", ph.get("pH"), "")
    cat.add("ph-poh", "pOH", ph.get("pOH"), "", g, r"\mathrm{pOH}", r"\mathrm{pOH} = \mathrm{p}K_{\mathrm{w}} - \mathrm{pH}", digits=4)
    cat.add("ph-pkw", r"p$K_\mathrm{w}$", ph.get("pKw"), "", g, r"\mathrm{p}K_{\mathrm{w}}", digits=4)
    cat.add("ph-neutral", cat.tr("Neutralpunkt", "Neutral point"), ph.get("pH_neutral"), "", g, r"\mathrm{pH}_{\mathrm{n}}",
            r"\mathrm{pH}_{\mathrm{n}} = \frac{\mathrm{p}K_{\mathrm{w}}}{2}", digits=4)
    cat.add("ph-h", r"$c(\mathrm{H^+})$", ph.get("H"), "mol/L", g, r"c(\mathrm{H^+})", digits=4)
    cat.add("ph-oh", r"$c(\mathrm{OH^-})$", ph.get("OH"), "mol/L", g, r"c(\mathrm{OH^-})", digits=4)
    cat.add("ph-i", cat.tr("Ionenstärke $I$", "Ionic strength $I$"), ph.get("I"), "mol/L", g, "I", r"I = \frac{1}{2}\sum_i c_i z_i^2", digits=4)
    a = ph.get("activity")
    if a:
        cat.desc("pH-akt" if cat.de else "pH-act", g, r"\mathrm{pH}", r"\mathrm{pH} = -\lg a(\mathrm{H^+})", "", a.get("pH"), "")
        cat.add("ph-ideal", cat.tr("pH (ideal)", "pH (ideal)"), a.get("pH_ideal"), "", g, r"\mathrm{pH}_{\mathrm{id}}", digits=4)
        cat.add("ph-dph", r"$\Delta$pH", a.get("dpH"), "", g, r"\Delta\mathrm{pH}", r"\Delta\mathrm{pH} = \mathrm{pH} - \mathrm{pH}_{\mathrm{id}}", digits=3)
        cat.add("ph-gamma", r"$\gamma(\mathrm{H^+})$", a.get("gamma_H"), "", g, r"\gamma(\mathrm{H^+})", digits=4)
        cat.add("ph-i-akt", cat.tr("Ionenstärke $I$ (Aktivität)", "Ionic strength $I$ (activity)"), a.get("I"), "mol/L", g, "I", digits=4)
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
                    r"\alpha_j = \frac{c_j}{c_{\mathrm{ges}}} " .replace("ges", cat.tr("ges", "tot")) + PCT, digits=3)
            cat.add(f"ph-sp{count}-c", "$c$ " + head, f_.get("c"), "mol/L", gs, "c_j",
                    r"c_j = \alpha_j\,c_{\mathrm{ges}}".replace("ges", cat.tr("ges", "tot")), digits=3)


def _titration(cat, ti):
    g = cat.g("ti")
    cat.add("ti-V0", cat.tr("Vorlage $V_0$", "Sample $V_0$"), ti.get("V0"), "mL", g, "V_0", digits=4)
    cat.add("ti-c", cat.tr("Konzentration Titrant", "Titrant concentration"), ti.get("c_t"), "mol/L", g, r"c_{\mathrm{t}}", digits=4)
    for k, e in enumerate(ti.get("equivalence") or [], 1):
        cat.desc(f"V-eq{k}", g, r"V_{\mathrm{eq}}", r"V_{\mathrm{eq}} = \arg\max_V \left|\frac{\mathrm{d\,pH}}{\mathrm{d}V}\right|", "", e.get("V"), "mL")
        cat.add(f"ti-eq{k}-pH", cat.tr(f"pH am Äquivalenzpunkt {k}", f"pH at equivalence point {k}"), e.get("pH"), "", g, r"\mathrm{pH}_{\mathrm{eq}}", digits=4)
        for j, x in enumerate((e.get("indicators") or [])[:MAX_ITEMS], 1):
            name = _txt(str(x.get("name") if cat.de else x.get("name_en")))
            b = f"ti-eq{k}-ind{j}"
            cat.add(f"{b}-lo", f"{name}: " + cat.tr("Umschlag von", "transition from"), x.get("low"), "", g, r"\mathrm{pH}_{\mathrm{u}}", digits=3)
            cat.add(f"{b}-hi", f"{name}: " + cat.tr("Umschlag bis", "transition to"), x.get("high"), "", g, r"\mathrm{pH}_{\mathrm{o}}", digits=3)
            cat.add(f"{b}-fehler", f"{name}: " + cat.tr("Titrierfehler", "titration error"), x.get("error_pct"), "%", g, r"e_{\mathrm{T}}",
                    r"e_{\mathrm{T}} = \frac{V_{\mathrm{m}} - V_{\mathrm{eq}}}{V_{\mathrm{eq}}} " + PCT, digits=3)
    pts = ti.get("points") or []
    stats(cat, "ti-kurve", "pH", cat.g("ti", cat.tr("Kurve", "curve")), [p[0] for p in pts], [p[1] for p in pts],
          r"\mathrm{pH}", "V")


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
        cat.add(f"mm{k}-u", f"$u(M)$ $" + t + "$", mm.get("u"), "g/mol", g, "u(M)", digits=2)
        for r in mm["rows"][:MAX_ITEMS]:
            el = str(r["el"])
            head = f"{_txt(el)} in ${t}$"
            b = f"mm{k}-{el}"
            cat.add(f"{b}-n", cat.tr("Anzahl ", "Count ") + head, r.get("n"), "", g, "n_i", digits=6)
            cat.add(f"{b}-Ar", "$A_\\mathrm{r}$ " + head, r.get("Ar"), "", g, r"A_{\mathrm{r}}", digits=6)
            cat.add(f"{b}-m", cat.tr("Massenanteil absolut ", "Mass contribution ") + head, r.get("mass"), "g/mol", g, r"M_i",
                    r"M_i = n_i A_{\mathrm{r},i}", digits=6)
            cat.add(f"{b}-w", cat.tr("Massenanteil ", "Mass fraction ") + head, 100 * r["frac"], "%", g, "w_i",
                    r"w_i = \frac{n_i A_{\mathrm{r},i}}{M} " + PCT)


def _empirical(cat, emp):
    g = cat.g("emp")
    for el, v in list((emp.get("ratio") or {}).items())[:MAX_ITEMS]:
        cat.add(f"emp-{el}", cat.tr("Stoffmengenverhältnis ", "Mole ratio ") + _txt(str(el)), v, "", g, r"r_{\mathrm{" + str(el) + "}}",
                r"r_i = \frac{w_i / A_{\mathrm{r},i}}{\min_j\left(w_j / A_{\mathrm{r},j}\right)}")
    cat.add("emp-mult", cat.tr("Multiplikator", "Multiplier"), emp.get("multiplier"), "", g, "k")
    cat.add("emp-abw", cat.tr("Grösste Abweichung", "Largest deviation"), emp.get("max_deviation"), "", g, r"\delta_{\max}",
            r"\delta_{\max} = \max_i\left|k\,r_i - \mathrm{round}(k\,r_i)\right|", digits=3)
    cat.add("emp-summe", cat.tr("Summe der Anteile", "Sum of the fractions"), emp.get("sum_percent"), "%", g, r"\sum w_i", r"\sum_i w_i")
    cat.add("emp-faktor", cat.tr("Faktor Molekülformel", "Factor molecular formula"), emp.get("factor"), "", g, "f",
            r"f = \frac{M}{M_{\mathrm{emp}}}")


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


def _nuclear(cat, res, used):
    g = cat.g("nuc")
    for k, it in enumerate(res.get("nuclear") or [], 1):
        kind, r = it["kind"], it["result"]
        b = f"kern{k}"
        if kind in ("q", "equation"):
            nm = _nuc_label(r.get("parent")) if kind == "q" else cat.tr("Kerngleichung", "Nuclear equation")
            dm = r"\Delta m = " + _q_formula(r["formula"]) if r.get("formula") else ""
            if kind == "q":
                cat.desc(_take(used, f"q-{r['parent']}-{r['mode']}"), g, "Q", r"Q = \Delta m\,c^2", "", r.get("Q_MeV"), "MeV")
            else:
                cat.add(f"{b}-Q", "$Q$ " + nm, r.get("Q_MeV"), "MeV", g, "Q", r"Q = \Delta m\,c^2", digits=6)
            cat.add(f"{b}-dm", r"$\Delta m$ " + nm, r.get("dm_u"), "u", g, r"\Delta m", dm, digits=6)
            cat.add(f"{b}-uQ", "$u(Q)$ " + nm, r.get("u_MeV"), "MeV", g, "u(Q)", digits=2)
        elif kind == "binding":
            nm = _nuc_label(r["key"])
            cat.desc(_take(used, f"ba-{r['key']}"), g, "B/A", r"\frac{B}{A}", "", r.get("B_per_A_MeV"), "MeV")
            cat.add(f"{b}-B", "$B$ " + nm, r.get("B_MeV"), "MeV", g, "B",
                    r"B = \left[Z\,M(^{1}\mathrm{H}) + N\,m_{\mathrm{n}} - M\right]c^2", digits=6)
            cat.add(f"{b}-dm", cat.tr("Massendefekt ", "Mass defect ") + nm, r.get("mass_defect_u"), "u", g, r"\Delta m",
                    r"\Delta m = Z\,M(^{1}\mathrm{H}) + N\,m_{\mathrm{n}} - M", digits=6)
            for q in ("Z", "N", "A"):
                cat.add(f"{b}-{q}", f"${q}$ " + nm, r.get(q), "", g, q)
        elif kind == "decay":
            _decay(cat, b, it, r, used)
        elif kind == "chain":
            _chain_nuc(cat, b, r)
        elif kind == "dating":
            _dating(cat, b, r, used)
        elif kind == "pattern":
            f = _txt(str(r.get("formula")))
            for j, p in enumerate((r.get("peaks") or [])[:MAX_ITEMS], 1):
                cat.add(f"{b}-p{j}-m", cat.tr("Masse Peak ", "Mass of peak ") + f"{p.get('A')} ({f})", p.get("mass_u"), "u", g, "m", digits=7)
                cat.add(f"{b}-p{j}-rel", cat.tr("Rel. Intensität Peak ", "Rel. intensity of peak ") + f"{p.get('A')} ({f})", p.get("rel"), "", g,
                        r"I_{\mathrm{rel}}", r"I_{\mathrm{rel}} = \frac{I}{I_{\max}} \cdot 100")
        elif kind == "enriched":
            cat.add(f"{b}-M", cat.tr("Mittlere Atommasse", "Mean atomic mass"), r.get("M"), "u", g, r"\bar{M}", r"\bar{M} = \sum_k x_k M_k", digits=7)
            for kk, v in list((r.get("fractions") or {}).items())[:MAX_ITEMS]:
                cat.add(f"{b}-x-{kk}", cat.tr("Anteil ", "Fraction ") + _nuc_label(kk), 100 * v, "%", g, "x_k", digits=4)


def _decay(cat, b, it, r, used):
    g = cat.g("dec")
    sp = r.get("specific")
    nm = _nuc_label(sp["key"]) if sp else (_txt(str((it.get("req") or {}).get("nuclide") or "")) or cat.tr("Zerfall", "decay"))
    u = r.get("t_unit") or "a"
    fac = _T_FAC.get(u, 1)
    if sp:
        cat.desc(_take(used, f"a-{sp['key']}"), g, "a", r"a = \frac{\lambda N_{\mathrm{A}}}{M}", "", sp.get("a_Bq_g"), "Bq/g")
    def add(s, lab, v, unit, sym, eq="", d=4):
        cat.add(f"{b}-{s}", f"{lab} ({nm})", v, unit, g, sym, eq, digits=d)
    if r.get("T_half_s") is not None:
        add("T", cat.tr("Halbwertszeit", "Half-life"), r["T_half_s"] / fac, u, r"T_{1/2}", d=5)
    add("lambda", cat.tr("Zerfallskonstante", "Decay constant"), r.get("lambda_s"), "1/s", r"\lambda", r"\lambda = \frac{\ln 2}{T_{1/2}}")
    if r.get("tau_s") is not None:
        add("tau", cat.tr("Mittlere Lebensdauer", "Mean lifetime"), r["tau_s"] / fac, u, r"\tau", r"\tau = \frac{1}{\lambda}")
    if r.get("t_s") is not None:
        add("t", cat.tr("Zeit", "Time"), r["t_s"] / fac, u, "t")
    add("N0", "$N_0$", r.get("N0"), "", "N_0")
    add("N", "$N(t)$", r.get("N"), "", "N(t)", r"N(t) = N_0\,\mathrm{e}^{-\lambda t}")
    add("A0", "$A_0$", r.get("A0_Bq"), "Bq", "A_0", r"A_0 = \lambda N_0")
    add("A", "$A(t)$", r.get("A_Bq"), "Bq", "A(t)", r"A(t) = \lambda N(t)")
    add("m0", "$m_0$", r.get("m0_g"), "g", "m_0")
    add("m", "$m(t)$", r.get("m_g"), "g", "m(t)", r"m(t) = \frac{N(t)\,M}{N_{\mathrm{A}}}")
    f_ = number(r.get("fraction"))
    if f_ is not None:
        add("rest", cat.tr("Verbleibender Anteil", "Fraction remaining"), 100 * f_, "%", r"f", r"f = \mathrm{e}^{-\lambda t} " + PCT)
        add("abnahme", cat.tr("Prozentuale Abnahme", "Percent decline"), 100 * (1 - f_), "%", r"D_{\%}",
            r"D_{\%} = \left(1 - \mathrm{e}^{-\lambda t}\right) " + PCT)


def _chain_nuc(cat, b, r):
    g = cat.g("dec", cat.tr("Kette", "chain"))
    mem = r.get("members") or []
    u = r.get("t_unit") or "d"
    fac = _T_FAC.get(u, 1)
    times, N = r.get("times_s") or [], r.get("N") or []
    for j, m in enumerate(mem[:MAX_ITEMS]):
        nm = _nuc_label(m["key"])
        if m.get("T_half_s") and not m.get("stable"):
            cat.add(f"{b}-m{j + 1}-T", cat.tr("Halbwertszeit ", "Half-life ") + nm, m["T_half_s"] / fac, u, g, r"T_{1/2}", digits=5)
        ys = [row[j] for row in N if j < len(row)]
        if len(ys) == len(times):
            stats(cat, f"{b}-m{j + 1}-N", "$N$ " + nm, g, [t / fac for t in times], ys, "N", "t")
    e = r.get("equilibrium") or {}
    if number(e.get("ratio")) is not None:
        cat.add(f"{b}-ratio", cat.tr("Verhältnis der Halbwertszeiten", "Ratio of the half-lives"), e["ratio"], "", g, r"T_{1/2,\mathrm{P}}/T_{1/2,\mathrm{D}}",
                r"\frac{T_{1/2,\mathrm{P}}}{T_{1/2,\mathrm{D}}}", digits=3)


_AGE_EQ = {"c14": r"t = -8033\,\mathrm{a}\,\ln F", "kar": r"t = \frac{1}{\lambda}\ln\left(1 + \frac{\lambda}{\lambda_{\mathrm{e}}} R\right)",
           "arar": r"t = \frac{1}{\lambda}\ln\left(1 + J R\right)", "upb": r"t = \frac{1}{\lambda}\ln\left(1 + r\right)",
           "rbsr": r"t = \frac{1}{\lambda}\ln\left(1 + m\right)"}


def _dating(cat, b, r, used):
    g = cat.g("age")
    m = r["method"]
    age = {"c14": r.get("age_BP"), "kar": r.get("age_a"), "arar": r.get("age_a"),
           "upb": r.get("age_206_a") or r.get("age_207_a"), "rbsr": r.get("age_a")}.get(m)
    cat.desc(_take(used, f"alter-{m}"), g, "t", _AGE_EQ.get(m, ""), "", age, "a")
    if m == "c14":
        cat.add(f"{b}-F", r"F$^{14}$C", r.get("F14C"), "", g, r"F^{14}\mathrm{C}")
        cat.add(f"{b}-t5730", cat.tr("Alter mit 5730 a", "Age with 5730 a"), r.get("age_cambridge_a"), "a", g, "t",
                r"t = -\frac{5730\,\mathrm{a}}{\ln 2}\ln F", digits=5)
    elif m in ("kar", "arar"):
        cat.add(f"{b}-R", "$R$", r.get("R"), "", g, "R")
        if m == "arar":
            cat.add(f"{b}-J", "$J$", r.get("J"), "", g, "J")
    elif m == "upb":
        cat.add(f"{b}-t206", r"$^{206}$Pb/$^{238}$U", r.get("age_206_a"), "a", g, "t", _AGE_EQ["upb"], digits=5)
        cat.add(f"{b}-t207", r"$^{207}$Pb/$^{235}$U", r.get("age_207_a"), "a", g, "t", _AGE_EQ["upb"], digits=5)
    elif m == "rbsr":
        cat.add(f"{b}-m", cat.tr("Steigung $m$", "Slope $m$"), r.get("slope"), "", g, "m", digits=5)
        cat.add(f"{b}-um", "$u(m)$", r.get("u_slope"), "", g, "u(m)", digits=2)
        cat.add(f"{b}-b", r"($^{87}$Sr/$^{86}$Sr)$_0$", r.get("intercept"), "", g, r"(^{87}\mathrm{Sr}/^{86}\mathrm{Sr})_0", digits=6)
        cat.add(f"{b}-ut", "$u(t)$", r.get("u_age_a"), "a", g, "u(t)", r"u(t) = \frac{u(m)}{(1 + m)\,\lambda}", digits=2)
        cat.add(f"{b}-n", cat.tr("Anzahl Proben", "Number of samples"), len(r.get("residuals") or []), "", g, "n")


# ----------------------------------------------------------------------------- saturation, vapour, speciation
def _saturation(cat, r):
    g = cat.g("sat")
    cat.desc("SI", g, r"\mathrm{SI}", r"\mathrm{SI} = \lg\mathrm{IAP} - \lg K_{\mathrm{sp}}",
             r"\mathrm{SI} = " + cat.n(r["lg_IAP"]) + " - " + (r"\left(" + cat.n(r["lgKsp"]) + r"\right)" if r["lgKsp"] < 0 else cat.n(r["lgKsp"]))
             + " = " + cat.n(r["SI"]), r.get("SI"), "")
    cat.add("si-lgiap", r"$\lg\mathrm{IAP}$", r.get("lg_IAP"), "", g, r"\lg\mathrm{IAP}",
            r"\lg\mathrm{IAP} = \nu_+\left(\lg c_+ + \lg\gamma_+\right) + \nu_-\left(\lg c_- + \lg\gamma_-\right)")
    cat.add("si-lgksp", r"$\lg K_\mathrm{sp}$", r.get("lgKsp"), "", g, r"\lg K_{\mathrm{sp}}")
    cat.add("si-i", cat.tr("Ionenstärke $I$", "Ionic strength $I$"), r.get("I"), "mol/L", g, "I")
    c, lg = r.get("c") or [None, None], r.get("lg_gamma") or [None, None]
    cat.add("si-c-kat", cat.tr("$c$ Kation", "$c$ cation"), c[0], "mol/L", g, "c_+")
    cat.add("si-c-an", cat.tr("$c$ Anion", "$c$ anion"), c[1], "mol/L", g, "c_-")
    cat.add("si-lgg-kat", cat.tr(r"$\lg\gamma$ Kation", r"$\lg\gamma$ cation"), lg[0], "", g, r"\lg\gamma_+")
    cat.add("si-lgg-an", cat.tr(r"$\lg\gamma$ Anion", r"$\lg\gamma$ anion"), lg[1], "", g, r"\lg\gamma_-")


def _vapor(cat, r):
    g, gc = cat.g("vap"), cat.g("col")
    v = r.get("pvap")
    if v:
        cat.desc("pdampf", g, "p", r"\lg\frac{p}{\mathrm{bar}} = A - \frac{B}{T/\mathrm{K} + C}", "", v.get("p_kPa"), "kPa")
        for q, d in (("A", 5), ("B", 4), ("C", 4)):
            cat.add(f"vap-{q}", f"Antoine ${q}$", v.get(q), "", g, q, digits=d)
        cat.add("vap-T", cat.tr("Temperatur $T$", "Temperature $T$"), v.get("T"), "K", g, "T", digits=5)
        cat.add("vap-pbar", "$p$ (Antoine)", v.get("p_bar"), "bar", g, "p", r"p = 10^{A - B/(T/\mathrm{K} + C)}\,\mathrm{bar}")
    v = r.get("bp")
    if v:
        cat.desc("tsiede", g, r"T_{\mathrm{b}}", r"T_{\mathrm{b}} = \frac{B}{A - \lg(p/\mathrm{bar})} - C", "", v.get("T"), "K")
        cat.add("vap-pb", cat.tr("Druck für $T_\\mathrm{b}$", "Pressure for $T_\\mathrm{b}$"), v.get("p_bar"), "bar", g, "p", digits=5)
    v = r.get("collig")
    if v:
        cat.add("col-b", cat.tr("Molalität $b$", "Molality $b$"), v.get("b"), "mol/kg", gc, "b")
        cat.add("col-i", "van-'t-Hoff-Faktor $i$" if cat.de else "van 't Hoff factor $i$", v.get("i"), "", gc, "i")
        cat.desc("dtf", gc, r"\Delta T_{\mathrm{f}}", r"\Delta T_{\mathrm{f}} = i\,K_{\mathrm{f}}\,b", "", v.get("dTf"), "K")
        cat.desc("dtb", gc, r"\Delta T_{\mathrm{b}}", r"\Delta T_{\mathrm{b}} = i\,K_{\mathrm{b}}\,b", "", v.get("dTb"), "K")
        cat.add("col-Kf", r"$K_\mathrm{f}$", v.get("Kf"), "K·kg/mol", gc, r"K_{\mathrm{f}}", digits=3)
        cat.add("col-Kb", r"$K_\mathrm{b}$", v.get("Kb"), "K·kg/mol", gc, r"K_{\mathrm{b}}", digits=3)
        cat.add("col-Tf0", r"$T_\mathrm{f,0}$", v.get("Tf0"), "K", gc, r"T_{\mathrm{f},0}", digits=5)
        cat.add("col-Tb0", r"$T_\mathrm{b,0}$", v.get("Tb0"), "K", gc, r"T_{\mathrm{b},0}", digits=5)
        if v.get("dTf") is not None:
            cat.add("col-Tf", r"$T_\mathrm{f}$", v.get("Tf"), "K", gc, r"T_{\mathrm{f}}", r"T_{\mathrm{f}} = T_{\mathrm{f},0} - \Delta T_{\mathrm{f}}", digits=6)
        if v.get("dTb") is not None:
            cat.add("col-Tb", r"$T_\mathrm{b}$", v.get("Tb"), "K", gc, r"T_{\mathrm{b}}", r"T_{\mathrm{b}} = T_{\mathrm{b},0} + \Delta T_{\mathrm{b}}", digits=6)


def _speciation(cat, r):
    g = cat.g("spz")
    for n, v in list((r.get("betas") or {}).items())[:MAX_ITEMS]:
        cat.add(f"spz-beta{n}", r"$\lg\beta_{" + str(n) + "}$", v, "", g, r"\lg\beta_{" + str(n) + "}", digits=4)
    cat.add("spz-kmhl", r"$\lg K_\mathrm{MHL}$", r.get("K_MHL"), "", g, r"\lg K_{\mathrm{MHL}}", digits=4)
    for n, v in list((r.get("lig_steps") or {}).items())[:MAX_ITEMS]:
        cat.add(f"spz-pka{n}", r"p$K_\mathrm{a}$ " + cat.tr("Ligand", "ligand") + f" {n}", v, "", g, r"\mathrm{p}K_{\mathrm{a}}", digits=4)
    cat.add("spz-cM", r"$c_\mathrm{M}$", r.get("c_M"), "mol/L", g, r"c_{\mathrm{M}}", digits=3)
    cat.add("spz-cL", r"$c_\mathrm{L}$", r.get("c_L"), "mol/L", g, r"c_{\mathrm{L}}", digits=3)
    cat.add("spz-rest", cat.tr("Grösster Rest der Massenbilanzen", "Largest mass-balance residual"), r.get("max_residual"), "", g, r"\varepsilon_{\max}", digits=2)
    pts = r.get("points") or []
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
                r"\alpha_{\max} = \max_{\mathrm{pH}} \alpha(\mathrm{pH})", digits=3)
        cat.add(f"spz-{slug_n(n)}-phmax", r"pH " + cat.tr("beim grössten Anteil ", "at the largest fraction ") + r"$\mathrm{" + lab + "}$", ph_m, "", g,
                r"\mathrm{pH}_{\max}", digits=3)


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
            _sim(cat, b, j, r, used)


def _fit_common(cat, b, g, r, lin):
    cat.add(f"{b}-r2", "$R^2$", r.get("r2"), "", g, "R^2", _R2 + r",\quad y = " + lin, digits=5)
    cat.add(f"{b}-s", cat.tr("Reststreuung $s$", "Residual standard deviation $s$"), r.get("s"), "", g, "s", _SFIT, digits=3)
    cat.add(f"{b}-n", cat.tr("Messpunkte $n$", "Data points $n$"), r.get("n"), "", g, "n")
    rng = r.get("T_range") or []
    if len(rng) == 2:
        cat.add(f"{b}-T1", r"$T_\mathrm{min}$", rng[0], "K", g, r"T_{\min}", digits=5)
        cat.add(f"{b}-T2", r"$T_\mathrm{max}$", rng[1], "K", g, r"T_{\max}", digits=5)


def _arrhenius(cat, b, j, r, name, used):
    g = cat.g("kin", "Arrhenius" + (f" ({name})" if name else "") + f" {j}")
    cat.desc(_take(used, f"Ea-{j}"), g, r"E_{\mathrm{a}}", r"E_{\mathrm{a}} = -\frac{b\,R}{1000},\quad \ln k = \ln A + \frac{b}{T}", "", r.get("Ea_kJ"), "kJ/mol")
    cat.desc(_take(used, f"A-{j}"), g, "A", r"A = \mathrm{e}^{\ln A}", "", r.get("A"), r.get("unit_k") or "")
    cat.add(f"{b}-uEa", r"$u(E_\mathrm{a})$", r.get("u_Ea_kJ"), "kJ/mol", g, r"u(E_{\mathrm{a}})", r"u(E_{\mathrm{a}}) = \frac{u(b)\,R}{1000}", digits=2)
    cat.add(f"{b}-lnA", r"$\ln A$", r.get("lnA"), "", g, r"\ln A", r"\ln A = a,\quad \ln k = a + \frac{b}{T}", digits=4)
    cat.add(f"{b}-ulnA", r"$u(\ln A)$", r.get("u_lnA"), "", g, r"u(\ln A)", digits=2)
    cat.add(f"{b}-uA", "$u(A)$", r.get("u_A"), r.get("unit_k") or "", g, "u(A)", r"u(A) = A\,u(\ln A)", digits=2)
    _fit_common(cat, b, g, r, r"\ln k")


def _eyring(cat, b, j, r, name, used):
    g = cat.g("kin", "Eyring" + (f" ({name})" if name else "") + f" {j}")
    cat.desc(_take(used, f"dHact-{j}"), g, r"\Delta H^\ddagger", r"\Delta H^\ddagger = -\frac{b\,R}{1000},\quad \ln\frac{k}{T} = a + \frac{b}{T}", "",
             r.get("dH_kJ"), "kJ/mol")
    cat.desc(_take(used, f"dSact-{j}"), g, r"\Delta S^\ddagger", r"\Delta S^\ddagger = \left(a - \ln\frac{k_{\mathrm{B}}}{h}\right) R", "",
             r.get("dS_J"), "J/(mol·K)")
    cat.add(f"{b}-uH", r"$u(\Delta H^\ddagger)$", r.get("u_dH_kJ"), "kJ/mol", g, r"u(\Delta H^\ddagger)", r"u(\Delta H^\ddagger) = \frac{u(b)\,R}{1000}", digits=2)
    cat.add(f"{b}-uS", r"$u(\Delta S^\ddagger)$", r.get("u_dS_J"), "J/(mol·K)", g, r"u(\Delta S^\ddagger)", r"u(\Delta S^\ddagger) = u(a)\,R", digits=2)
    _fit_common(cat, b, g, r, r"\ln(k/T)")


def _order(cat, b, j, r, name, used):
    g = cat.g("kin", cat.tr("Ordnung", "Order") + (f" ({name})" if name else "") + f" {j}")
    fits = r.get("fits") or []
    best = next((f for f in fits if f.get("valid") and f["order"] == r["best"]), None)
    cat.desc(_take(used, (f"ordnung-{j}" if cat.de else f"order-{j}")), g, "n", "", "", r.get("best"), "")
    if best:
        cat.desc(_take(used, f"k-{j}"), g, "k", _LAW.get(best["order"], ""), "", best.get("k"), r.get("unit_k") or "")
    for f in fits:
        if not f.get("valid"):
            continue
        o = f["order"]
        h = cat.tr(f"Ordnung {o}", f"order {o}")
        ob = f"{b}-o{o}"
        unit = (r.get("unit_k") or "") if f is best else ""
        if f is not best:
            cat.add(f"{ob}-k", f"$k$ ({h})", f.get("k"), unit, g, "k", _LAW.get(o, ""))
        cat.add(f"{ob}-uk", f"$u(k)$ ({h})", f.get("u_k"), unit, g, "u(k)", digits=2)
        cat.add(f"{ob}-c0", f"$c_0$ ({h})", f.get("c0"), "", g, "c_0", digits=4)
        cat.add(f"{ob}-r2", f"$R^2$ ({h})", f.get("r2"), "", g, "R^2", _R2 + r",\quad y = " + _LN_LAW.get(o, "c"), digits=5)
        cat.add(f"{ob}-rms", f"RMS ({h})", f.get("rms_c"), "", g, r"\mathrm{RMS}",
                r"\mathrm{RMS} = \sqrt{\frac{1}{n}\sum_i \left(c_i - \hat{c}_i\right)^2}", digits=3)
        cat.add(f"{ob}-th", r"$t_{1/2}$ (" + h + ")", f.get("t_half"), "", g, r"t_{1/2}", _HALF.get(o, ""))
    cat.add(f"{b}-n", cat.tr("Messpunkte $n$", "Data points $n$"), len(r.get("t") or []), "", g, "n")
    stats(cat, f"{b}-c", "$c$", cat.g("kin", cat.tr("Verlauf", "course") + f" {j}"), r.get("t"), r.get("c"), "c", "t")


def _sim(cat, b, j, r, used):
    g = cat.g("sim", str(j))
    for k_, v in list((r.get("params") or {}).items())[:MAX_ITEMS]:
        cat.add(f"{b}-p-{k_}", f"{_txt(str(k_))}", v, "", g, r"\mathrm{" + re.sub(r"[^A-Za-z0-9]", "", str(k_)) + "}")
    mod = str(r.get("model"))
    if r.get("t_half"):
        cat.desc(_take(used, f"thalb-{j}" if cat.de else f"thalf-{j}"), g, r"t_{1/2}", _HALF.get(int(mod), "") if mod in ("0", "1", "2") else "", "", r["t_half"], "")
    p_ = r.get("params") or {}
    same = abs(p_.get("k1", 0) - p_.get("k2", 0)) <= 1e-12 * max(p_.get("k1", 0), p_.get("k2", 0))
    cat.add(f"{b}-tb", r"$t(B_\mathrm{max})$", r.get("t_Bmax"), "", g, r"t_{\max}",
            r"t_{\max} = \frac{1}{k_1}" if same else r"t_{\max} = \frac{\ln(k_2/k_1)}{k_2 - k_1}")
    cat.add(f"{b}-K", "$K$", r.get("K"), "", g, "K", r"K = \frac{k_{\mathrm{f}}}{k_{\mathrm{r}}}")
    ck = r.get("check") or {}
    cat.add(f"{b}-dev", cat.tr("Grösste Abweichung zu RK4", "Largest deviation from RK4"), ck.get("max_dev"), "", g, r"\delta_{\max}", digits=2)
    cat.add(f"{b}-reldev", cat.tr("Relative Abweichung zu RK4", "Relative deviation from RK4"), ck.get("rel_dev"), "", g, r"\delta_{\mathrm{rel}}", digits=2)
    rows = r.get("rows") or []
    if rows:
        ts = [x.get("t") for x in rows]
        for s in [s for s in rows[0] if s != "t"][:MAX_ITEMS]:
            stats(cat, f"{b}-{s}", f"$c$({_txt(str(s))})", cat.g("sim", f"{j}, {s}"), ts, [x.get(s) for x in rows],
                  r"c_{\mathrm{" + re.sub(r"[^A-Za-z0-9]", "", str(s)) + "}}", "t")


def _flame(cat, b, j, r, used):
    g = cat.g("fl")
    cat.desc(_take(used, f"Tad-{j}"), g, r"T_{\mathrm{ad}}", r"\sum_{\mathrm{P}} \nu_i\left[\Delta_{\mathrm{f}}H_i^\circ + H_i(T_{\mathrm{ad}}) - H_i(T^\circ)\right] = \sum_{\mathrm{E}} \nu_i H_i(T_0)", "",
             r.get("T_ad"), "K")
    cat.add(f"{b}-phi", cat.tr(r"Äquivalenzverhältnis $\phi$", r"Equivalence ratio $\phi$"), r.get("phi"), "", g, r"\phi", digits=3)
    cat.add(f"{b}-T0", "$T_0$", r.get("T0"), "K", g, "T_0", digits=5)
    cat.add(f"{b}-dHc", r"$\Delta H_\mathrm{c}$", r.get("dH_comb"), "kJ/mol", g, r"\Delta H_{\mathrm{c}}",
            r"\Delta H_{\mathrm{c}} = \sum_{\mathrm{P}} \nu_i \Delta_{\mathrm{f}}H_i^\circ - \sum_{\mathrm{E}} \nu_i H_i(T_0)", digits=5)
    for p in (r.get("products") or [])[:MAX_ITEMS]:
        t = _lab(p.get("species"))
        s = slug_n(p.get("species"))
        cat.add(f"{b}-{s}-n", "$n$ " + t, p.get("n"), "mol", g, "n")
        cat.add(f"{b}-{s}-x", "$x$ " + t, p.get("x"), "", g, "x", r"x_i = \frac{n_i}{\sum_j n_j}")


# ----------------------------------------------------------------------------- molecule
def _design(cat, kept, used):
    if "design" not in kept:
        return
    r, o = kept["design"]
    g = cat.g("mol")
    cat.desc(_take(used, "molmasse-struktur"), g, "M", r"M = \sum_i n_i A_{\mathrm{r},i}", "", r.get("M"), "g/mol")
    cat.add("mol-mono", cat.tr("Monoisotopische Masse", "Monoisotopic mass"), r.get("mono"), "u", g, r"m_{\mathrm{mono}}", digits=7)
    cat.add("mol-dbe", cat.tr("Doppelbindungsäquivalente", "Double-bond equivalents"), r.get("dbe"), "", g, r"\mathrm{DBE}",
            r"\mathrm{DBE} = n_{\mathrm{C,Si}} - \frac{n_{\mathrm{H,X}}}{2} + \frac{n_{\mathrm{N,P}}}{2} + 1", digits=3)
    if r.get("charge"):
        cat.add("mol-q", cat.tr("Ladung", "Charge"), r["charge"], "", g, "q")
    for k, de, en, d in (("hbd", "H-Brücken-Donoren", "H-bond donors", 3), ("hba", "H-Brücken-Akzeptoren", "H-bond acceptors", 3),
                         ("rot", "Drehbare Bindungen", "Rotatable bonds", 3), ("stereo", "Stereozentren", "Stereocentres", 3),
                         ("logP", r"$\log P$", r"$\log P$", 3), ("logS", r"$\log S$", r"$\log S$", 3), ("tpsa", "TPSA", "TPSA", 4)):
        v = o.get(k)
        if v is not None and k in ("hbd", "hba", "rot", "stereo"):
            v = int(v)
        cat.add(f"mol-{k}", cat.tr(de, en), v, "", g, digits=d)
    names = {"dfH_g": (r"$\Delta_\mathrm{f}H^\circ$(g)", r"\Delta_{\mathrm{f}}H^\circ"), "S_g": (r"$S^\circ$(g)", r"S^\circ"),
             "Cp_g": (r"$C_p^\circ$(g)", r"C_p^\circ"), "dfG_g": (r"$\Delta_\mathrm{f}G^\circ$(g)", r"\Delta_{\mathrm{f}}G^\circ"),
             "Tb": (r"$T_\mathrm{b}$", r"T_{\mathrm{b}}"), "Tm": (r"$T_\mathrm{m}$", r"T_{\mathrm{m}}"), "Tc": (r"$T_\mathrm{c}$", r"T_{\mathrm{c}}"),
             "Pc": (r"$p_\mathrm{c}$", r"p_{\mathrm{c}}"), "Vc": (r"$V_\mathrm{c}$", r"V_{\mathrm{c}}"),
             "Hvap": (r"$\Delta H_\mathrm{vap}$", r"\Delta H_{\mathrm{vap}}"), "Hfus": (r"$\Delta H_\mathrm{fus}$", r"\Delta H_{\mathrm{fus}}")}
    for src, word in ((r.get("benson") or {}, "Benson"), (r.get("joback") or {}, "Joback")):
        for k, x in list((src.get("values") or {}).items())[:MAX_ITEMS]:
            if k not in names or not isinstance(x, dict) or x.get("v") is None:
                continue
            u = str(x.get("u") or ("K" if k in ("Tb", "Tm", "Tc") else ""))
            cat.add(f"mol-{word.lower()}-{k}", f"{names[k][0]} ({word})", x["v"], u, g, names[k][1], digits=4)


# ----------------------------------------------------------------------------- preparation
def _f_lab(x) -> str:
    return _lab(x)


def _prep(cat, res, used):
    g = cat.g("pr")
    for k, it in enumerate(res.get("prep") or [], 1):
        kind, r = it["kind"], it["result"]
        b = f"an{k}"
        if kind == "solid":
            for j, c in enumerate((r.get("components") or [r])[:MAX_ITEMS], 1):
                _solid(cat, f"{b}-{j}", c, g, used)
        elif kind == "stock":
            f = r["form"]["formula"]
            lab = _f_lab(r["form"].get("text") or f)
            cat.desc(_take(used, "stamm-" + f), g, r"V_{\mathrm{St}}", r"V_{\mathrm{St}} = \frac{n}{c_{\mathrm{St}}}", "", r.get("V_stock_mL"), "mL")
            cat.add(f"{b}-cs", cat.tr("Konzentration Stammlösung ", "Stock concentration ") + lab, r.get("c_stock"), "mol/L", g, r"c_{\mathrm{St}}")
            cat.add(f"{b}-n", "$n$ " + lab, r.get("n_basis"), "mol", g, "n")
            cat.add(f"{b}-V", cat.tr("Endvolumen ", "Final volume ") + lab, 1000 * r["V_L"] if r.get("V_L") is not None else None, "mL", g, "V")
            cat.add(f"{b}-dil", cat.tr("Verdünnung ", "Dilution ") + lab, r.get("dilution"), "", g, "f", r"f = \frac{c_{\mathrm{St}}\,V}{n}")
            cat.add(f"{b}-ms", cat.tr("Masse Stammlösung ", "Mass of stock ") + lab, r.get("m_stock_g"), "g", g, r"m_{\mathrm{St}}",
                    r"m_{\mathrm{St}} = \rho\,V_{\mathrm{St}}")
        elif kind == "series":
            u = r.get("unit") or ""
            cat.add(f"{b}-c0", cat.tr("Verdünnungsreihe: $c_0$", "Dilution series: $c_0$"), r.get("c0"), u, g, "c_0")
            cat.add(f"{b}-f", cat.tr("Verdünnungsreihe: Faktor", "Dilution series: factor"), r.get("factor"), "", g, "f")
            cat.add(f"{b}-need", cat.tr("Verdünnungsreihe: benötigte Ausgangslösung", "Dilution series: starting solution needed"),
                    r.get("stock_needed_mL"), "mL", g, r"V_{\mathrm{0}}")
            for x in (r.get("rows") or [])[:MAX_ITEMS]:
                s = x["step"]
                h = cat.tr(f"Stufe {s}", f"step {s}")
                cat.add(f"{b}-s{s}-c", f"$c$ ({h})", x.get("c"), u, g, "c_s", r"c_s = \frac{c_0}{f^{s}}")
                cat.add(f"{b}-s{s}-tr", cat.tr("Übertrag ", "Transfer ") + f"({h})", x.get("transfer_mL"), "mL", g, r"V_{\mathrm{t}}",
                        r"V_{\mathrm{t}} = \frac{V_{\mathrm{ges}}}{f}" if cat.de else r"V_{\mathrm{t}} = \frac{V_{\mathrm{tot}}}{f}")
                cat.add(f"{b}-s{s}-fill", cat.tr("Auffüllen auf ", "Make up to ") + f"({h})", x.get("fill_to_mL"), "mL", g, r"V_{\mathrm{ges}}" if cat.de else r"V_{\mathrm{tot}}")
        elif kind == "mixsolve":
            eq = r"\sum_i c_i V_i = c\,V"
            for j, p in enumerate((r.get("parts") or [])[:MAX_ITEMS], 1):
                cat.add(f"{b}-p{j}-c", f"$c_{{{j}}}$", p.get("c"), "", g, f"c_{{{j}}}", eq if (r.get("solved") or {}).get("what") == "c"
                        and (r.get("solved") or {}).get("index") == j - 1 else "")
                cat.add(f"{b}-p{j}-V", f"$V_{{{j}}}$", p.get("V"), "mL", g, f"V_{{{j}}}", eq if (r.get("solved") or {}).get("what") == "V"
                        and (r.get("solved") or {}).get("index") == j - 1 else "")
            what = (r.get("solved") or {}).get("what")
            cat.add(f"{b}-cf", r"$c$ " + cat.tr("(Mischung)", "(mixture)"), r.get("c_final"), "", g, "c", eq if what == "cf" else "")
            cat.add(f"{b}-Vf", r"$V$ " + cat.tr("(Mischung)", "(mixture)"), r.get("V_final"), "mL", g, "V", eq if what == "Vf" else "")
            cat.add(f"{b}-fill", cat.tr("Auffüllen um", "Fill by"), r.get("fill_mL"), "mL", g, r"V_{\mathrm{f}}", r"V_{\mathrm{f}} = V - \sum_i V_i")
        elif kind == "buffer":
            cat.add(f"{b}-pH", cat.tr("Puffer: Ziel-pH", "Buffer: target pH"), r.get("pH"), "", g, r"\mathrm{pH}", digits=3)
            cat.add(f"{b}-c", cat.tr("Puffer: $c$", "Buffer: $c$"), r.get("c_total"), "mol/L", g, "c")
            chk = r.get("check") or {}
            cat.add(f"{b}-chk", cat.tr("Puffer: pH (Kontrolle)", "Buffer: pH (check)"), chk.get("pH"), "", g, r"\mathrm{pH}", digits=4)
            cat.add(f"{b}-I", cat.tr("Puffer: Ionenstärke", "Buffer: ionic strength"), chk.get("I"), "mol/L", g, "I", digits=3)
            for j, p in enumerate((r.get("parts") or [])[:MAX_ITEMS], 1):
                lab = _f_lab(p["substance"])
                cat.desc(_take(used, "puffer-" + p["substance"]), g, "m", r"m = \frac{c\,V\,M}{P}", "", p.get("mass_g"), "g")
                cat.add(f"{b}-p{j}-c", "$c$ " + lab, p.get("c"), "mol/L", g, "c")
                cat.add(f"{b}-p{j}-M", "$M$ " + lab, p.get("M"), "g/mol", g, "M", digits=6)
            t = r.get("titrant") or {}
            cat.add(f"{b}-tit-n", cat.tr("Titrant: Stoffmenge", "Titrant: amount"), t.get("n_mol"), "mol", g, "n")
            cat.add(f"{b}-tit-V", cat.tr("Titrant: Volumen", "Titrant: volume"), t.get("V_mL"), "mL", g, "V", r"V = \frac{n}{c}")
        elif kind == "gas":
            _gas(cat, b, r, g)
        elif kind == "reaction":
            _reaction(cat, b, r, cat.g("pl"), used)
    for k, p in enumerate(res.get("plans") or [], 1):
        m = p["result"].get("metrics")
        if m:
            _metrics(cat, f"plan{k}", m, cat.g("pl", _txt(str(p.get("label") or f"#{k}"))), None)


def _solid(cat, b, c, g, used):
    f = c["form"]["formula"]
    lab = _f_lab(c["form"].get("text") or f)
    m_ = c.get("mass_rounded_g") or c.get("mass_g")
    eq = r"m = \frac{n\,M}{P}"
    cat.desc(_take(used, "einwaage-" + f), g, "m", "" if c.get("mass_rounded_g") else eq, "", m_, "g")
    cat.add(f"{b}-M", "$M$ " + lab, (c.get("form") or {}).get("M"), "g/mol", g, "M", digits=6)
    cat.add(f"{b}-n", "$n$ " + lab, c.get("n_form"), "mol", g, "n")
    cat.add(f"{b}-m", cat.tr("Reine Masse ", "Pure mass ") + lab, c.get("m_pure_g"), "g", g, r"m_{\mathrm{rein}}" if cat.de else r"m_{\mathrm{pure}}", r"m = n\,M")
    cat.add(f"{b}-mt", cat.tr("Berechnete Einwaage ", "Calculated mass ") + lab, c.get("mass_g"), "g", g, "m", eq)
    if c.get("purity") is not None:
        cat.add(f"{b}-P", cat.tr("Reinheit ", "Purity ") + lab, 100 * c["purity"], "%", g, "P")
    tg = c.get("target") or {}
    cat.add(f"{b}-ziel", cat.tr("Zielwert ", "Target ") + lab, tg.get("value"), tg.get("unit") or "", g, r"x_{\mathrm{Z}}")
    cat.add(f"{b}-ist", cat.tr("Erreichter Wert ", "Achieved value ") + lab, c.get("actual_value"), tg.get("unit") or "", g, r"x_{\mathrm{ist}}" if cat.de else r"x_{\mathrm{act}}",
            r"x = x_{\mathrm{Z}}\,\frac{m_{\mathrm{gerundet}}}{m}" if cat.de else r"x = x_{\mathrm{Z}}\,\frac{m_{\mathrm{rounded}}}{m}")


def _gas(cat, b, r, g):
    gi = r.get("ideal")
    if gi:
        for q in ("p", "V", "n", "T"):
            u = gi["units"][q]
            cat.add(f"{b}-{q}", f"${q}$ " + cat.tr("(ideales Gas)", "(ideal gas)"), gi["values"].get(q), u, g, q,
                    r"p\,V = n\,R\,T" if q == gi.get("solved") else "", digits=5)
    gd = r.get("density")
    if gd:
        cat.add(f"{b}-rho", cat.tr(r"Gasdichte $\rho$", r"Gas density $\rho$"), gd.get("rho_g_L"), "g/L", g, r"\rho", r"\rho = \frac{p\,M}{R\,T}")
    gm = r.get("mixture")
    if gm:
        u = gm.get("p_unit") or ""
        for name, c in list((gm.get("components") or {}).items())[:MAX_ITEMS]:
            lab = _f_lab(name)
            cat.add(f"{b}-{slug_n(name)}-x", "$x$ " + lab, c.get("x"), "", g, "x_i", r"x_i = \frac{n_i}{\sum_j n_j}")
            cat.add(f"{b}-{slug_n(name)}-p", "$p_i$ " + lab, c.get("p"), u, g, "p_i", r"p_i = x_i\,p")


def _reaction(cat, b, r, g, used):
    p = r["plan"]
    cat.add(f"{b}-xi", r"$\xi$", p.get("xi"), "mol", g, r"\xi", r"\xi = \min_i \frac{n_i}{\nu_i}")
    for j, x in enumerate((p.get("reactants") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species"))
        rb = f"{b}-e{j}"
        cat.add(f"{rb}-eq", cat.tr("Äquivalente ", "Equivalents ") + lab, x.get("equiv"), "", g, "e", digits=3)
        cat.add(f"{rb}-n", "$n$ " + lab, x.get("n_mol"), "mol", g, "n")
        cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m", "m = n M")
        cat.add(f"{rb}-V", "$V$ " + lab, x.get("V_mL"), "mL", g, "V", r"V = \frac{m}{\rho}")
    for j, x in enumerate((p.get("extras") or [])[:MAX_ITEMS], 1):
        lab = _txt(str(x.get("name")))
        rb = f"{b}-x{j}"
        cat.add(f"{rb}-n", "$n$ " + lab, x.get("n_mol"), "mol", g, "n")
        cat.add(f"{rb}-m", "$m$ " + lab, x.get("m_g"), "g", g, "m")
        cat.add(f"{rb}-V", "$V$ " + lab, x.get("V_mL"), "mL", g, "V")
    for j, x in enumerate((p.get("products") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species"))
        rb = f"{b}-p{j}"
        cat.add(f"{rb}-n", r"$n_\mathrm{th}$ " + lab, x.get("n_theor_mol"), "mol", g, r"n_{\mathrm{th}}", r"n_{\mathrm{th}} = \nu\,\xi")
        cat.add(f"{rb}-m", r"$m_\mathrm{th}$ " + lab, x.get("m_theor_g"), "g", g, r"m_{\mathrm{th}}", r"m_{\mathrm{th}} = n_{\mathrm{th}}\,M")
    sp = {t["i"]: t["species"] for t in r.get("terms") or []}
    for i, o in (p.get("observed") or {}).items():
        if o.get("kind") == "product":
            lab = _f_lab(sp.get(int(i), ""))
            cat.add(f"{b}-obs{i}-m", cat.tr("Isoliert ", "Isolated ") + lab, o.get("m_g"), "g", g, r"m_{\mathrm{iso}}")
            if o.get("yield") is not None:
                cat.add(f"{b}-obs{i}-y", cat.tr("Ausbeute ", "Yield ") + lab, 100 * o["yield"], "%", g, r"\eta",
                        r"\eta = \frac{m_{\mathrm{iso}}}{m_{\mathrm{th}}} " + PCT, digits=3)
    if r.get("metrics"):
        _metrics(cat, b, r["metrics"], g, used)


def _metrics(cat, b, m, g, used):
    Ee = r"E = \frac{m_{\mathrm{ein}} - m_{\mathrm{P}}}{m_{\mathrm{P}}}" if cat.de else r"E = \frac{m_{\mathrm{in}} - m_{\mathrm{P}}}{m_{\mathrm{P}}}"
    Pe = r"\mathrm{PMI} = \frac{m_{\mathrm{ein}}}{m_{\mathrm{P}}}" if cat.de else r"\mathrm{PMI} = \frac{m_{\mathrm{in}}}{m_{\mathrm{P}}}"
    Re = r"\mathrm{RME} = \frac{m_{\mathrm{P}}}{m_{\mathrm{stoich}}} " + PCT
    if used is not None:
        cat.desc(_take(used, "e-faktor"), g, "E", Ee, "", m.get("E_factor"), "")
        cat.desc(_take(used, "pmi"), g, r"\mathrm{PMI}", Pe, "", m.get("PMI"), "")
        cat.desc(_take(used, "rme"), g, r"\mathrm{RME}", Re, "", 100 * m["RME"] if m.get("RME") is not None else None, "%")
    else:
        cat.add(f"{b}-E", cat.tr("E-Faktor", "E-factor"), m.get("E_factor"), "", g, "E", Ee, digits=3)
        cat.add(f"{b}-PMI", "PMI", m.get("PMI"), "", g, r"\mathrm{PMI}", Pe, digits=3)
        cat.add(f"{b}-RME", "RME", 100 * m["RME"] if m.get("RME") is not None else None, "%", g, r"\mathrm{RME}", Re, digits=3)
    cat.add(f"{b}-mp", cat.tr("Produktmasse", "Product mass"), m.get("m_product_g"), "g", g, r"m_{\mathrm{P}}")
    cat.add(f"{b}-min", cat.tr("Einsatz", "Input"), m.get("m_in_g"), "g", g, r"m_{\mathrm{ein}}" if cat.de else r"m_{\mathrm{in}}")
    if m.get("solvent_share") is not None:
        cat.add(f"{b}-lm", cat.tr("Lösungsmittelanteil", "Solvent share"), 100 * m["solvent_share"], "%", g, r"w_{\mathrm{LM}}",
                r"w_{\mathrm{LM}} = \frac{m_{\mathrm{LM}}}{m_{\mathrm{ein}}} " .replace("ein", cat.tr("ein", "in")) + PCT, digits=3)
    if m.get("atom_economy"):
        cat.add(f"{b}-ae", cat.tr("Atomökonomie", "Atom economy"), 100 * m["atom_economy"], "%", g, r"\mathrm{AE}",
                r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT, digits=3)


# ----------------------------------------------------------------------------- chain, shared, uncertainty, copied values
def _chain(cat, kept):
    r = kept.get("chain")
    if not r:
        return
    g = cat.g("ch")
    ok = [s for s in r.get("steps") or [] if s.get("ok")]
    h = r.get("hess") or {}
    by = {x.get("id"): x for x in h.get("rows") or []}
    for s in ok[:MAX_ITEMS]:
        n = s["n"]
        lab = cat.tr(f"Schritt {n}", f"step {n}")
        cat.add(f"ke-s{n}-y", cat.tr("Ausbeute ", "Yield ") + lab, s.get("yield"), "%", g, r"\eta_{" + str(n) + "}", digits=3)
        cat.add(f"ke-s{n}-f", cat.tr("Faktor ", "Factor ") + lab, s.get("mult"), "", g, r"f_{" + str(n) + "}", digits=4)
        x = by.get(s.get("id")) or {}
        cat.add(f"ke-s{n}-dH", r"$\Delta_\mathrm{r}H^\circ$ " + lab, x.get("dH"), "kJ/mol", g, _DH, digits=5)
        cat.add(f"ke-s{n}-dG", r"$\Delta_\mathrm{r}G^\circ$ " + lab, x.get("dG"), "kJ/mol", g, _DG, digits=5)
        cat.add(f"ke-s{n}-lgK", r"$\lg K$ " + lab, x.get("lgK"), "", g, r"\lg K", digits=4)
    cat.desc("kette-gesamt", g)
    cat.desc("kette-dh", g, _DH, _DH + r" = \sum_s f_s\,\Delta_{\mathrm{r}}H^\circ_s", "", h.get("dH"), "kJ/mol")
    cat.add("ke-dG", r"$\Delta_\mathrm{r}G^\circ$ " + cat.tr("der Kette", "of the chain"), h.get("dG"), "kJ/mol", g, _DG,
            _DG + r" = \sum_s f_s\,\Delta_{\mathrm{r}}G^\circ_s", digits=5)
    cat.add("ke-lgK", r"$\lg K$ " + cat.tr("der Kette", "of the chain"), h.get("lgK"), "", g, r"\lg K", r"\lg K = \sum_s f_s\,\lg K_s", digits=4)
    a = r.get("amounts") or {}
    p = a.get("product") or {}
    ni, nt = r"n_{\mathrm{ist}}" if cat.de else r"n_{\mathrm{act}}", r"n_{\mathrm{th}}"
    cat.desc("kette-ausbeute", g, r"\eta", r"\eta = \frac{" + ni + "}{" + nt + "} " + PCT, "", a.get("yield_overall"), "%")
    cat.add("ke-n", cat.tr("Produkt: Stoffmenge", "Product: amount"), p.get("n_actual"), "mol", g, ni)
    cat.add("ke-m", cat.tr("Produkt: Masse", "Product: mass"), p.get("m_actual"), "g", g, r"m_{\mathrm{ist}}" if cat.de else r"m_{\mathrm{act}}")
    cat.add("ke-nth", cat.tr("Produkt: Stoffmenge theoretisch", "Product: theoretical amount"), p.get("n_theor"), "mol", g, nt)
    cat.add("ke-mth", cat.tr("Produkt: Masse theoretisch", "Product: theoretical mass"), p.get("m_theor"), "g", g, r"m_{\mathrm{th}}")
    for j, x in enumerate((a.get("feeds") or [])[:MAX_ITEMS], 1):
        lab = _f_lab(x.get("species")) + " (" + cat.tr("Schritt ", "step ") + str(x.get("n_step")) + ")"
        cat.add(f"ke-f{j}-n", "$n$ " + lab, x.get("n"), "mol", g, "n")
        cat.add(f"ke-f{j}-m", "$m$ " + lab, x.get("m"), "g", g, "m")
    gr = r.get("green") or {}
    cat.add("ke-ae", cat.tr("Atomökonomie", "Atom economy"), gr.get("AE"), "%", g, r"\mathrm{AE}",
            r"\mathrm{AE} = \frac{\nu_{\mathrm{P}} M_{\mathrm{P}}}{\sum_{\mathrm{E}} \nu_{\mathrm{E}} M_{\mathrm{E}}} " + PCT, digits=3)
    ms = r"\sum m_{\mathrm{ein}}" if cat.de else r"\sum m_{\mathrm{feed}}"
    cat.add("ke-E", cat.tr("E-Faktor", "E-factor"), gr.get("E"), "", g, "E", r"E = \frac{" + ms + r" - m_{\mathrm{P}}}{m_{\mathrm{P}}}", digits=3)
    cat.add("ke-PMI", "PMI", gr.get("PMI"), "", g, r"\mathrm{PMI}", r"\mathrm{PMI} = \frac{" + ms + r"}{m_{\mathrm{P}}}", digits=3)


def _shared(cat, kept):
    g = cat.g("tga")
    for r in (kept.get("shared") or [])[:MAX_ITEMS]:
        lab = _txt(str(r.get("label")))
        k = f"tga-{r.get('key')}"
        cat.add(f"{k}-gem", cat.tr("Gemessener Verlust ", "Measured loss ") + lab, r.get("measured"), "%", g, r"w_{\mathrm{gem}}" if cat.de else r"w_{\mathrm{meas}}", digits=4)
        if r.get("error"):
            continue
        cat.desc(f"{k}-theo", g, r"w_{\mathrm{th}}", r"w_{\mathrm{th}} = \frac{\sum \nu_{\mathrm{g}} M_{\mathrm{g}}}{\nu_{\mathrm{E}} M_{\mathrm{B}}} " + PCT, "", r.get("theory"), "%")
        wm = r"w_{\mathrm{gem}}" if cat.de else r"w_{\mathrm{meas}}"
        cat.add(f"{k}-delta", r"$\Delta$ " + lab, r.get("delta"), "%", g, r"\Delta w", r"\Delta w = " + wm + r" - w_{\mathrm{th}}", digits=4)


_U_EQ = {"gum": r"u_{\mathrm{c}} = \sqrt{\sum_{i,j} c_i u_i\, r_{ij}\, c_j u_j}",
         "gauss": r"u_{\mathrm{c}} = \sqrt{\sum_i \left(c_i u_i\right)^2}"}


def _uncertainty(cat, kept):
    g = cat.g("unc")
    for r in kept.get("unc") or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", f"unc-{r.get('name') or 'y'}").strip("-") or "y"
        m, unit = r.get("method"), str(r.get("unit") or "")
        cat.desc(f"{key}-pm", g, "", r"Y = y \pm U" if m in _U_EQ else "", "", r.get("value"), unit)
        cat.desc(f"{key}-U", g, "U", r"U = k\,u_{\mathrm{c}}" if m in _U_EQ else "", "", r.get("U"), unit)
        cat.desc(f"{key}-u", g, r"u_{\mathrm{c}}", _U_EQ.get(m, ""), "", r.get("u"), unit)
        if m not in _U_EQ:
            continue
        label = _txt(str(r.get("label") or key))
        where = cat.g("unc", label)
        for row in [x for x in r.get("budget") or [] if not x.get("exact")][:MAX_ITEMS]:
            nm = str(row.get("name") or "")
            b, head = f"{key}-b-{slug_n(nm)}", _txt(nm)
            cat.add(f"{b}-u", f"$u$ {head}", row.get("u"), str(row.get("unit") or ""), where, "u_i", digits=3)
            cat.add(f"{b}-c", f"$c$ {head}", row.get("c"), "", where, "c_i", r"c_i = \frac{\partial f}{\partial x_i}", digits=3)
            cat.add(f"{b}-cu", cat.tr("Beitrag ", "Contribution ") + head, row.get("cu"), unit, where, r"\left|c_i\right| u_i", digits=3)
            cat.add(f"{b}-anteil", cat.tr("Anteil ", "Share ") + head, row.get("share"), "%", where, "w_i",
                    r"w_i = \frac{\left(c_i u_i\right)^2}{u_{\mathrm{c}}^2} " + PCT, digits=3)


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
        cat.add(f"wert-{count}", _txt(name), n, str(v.get("unit") or "")[:20], g, digits=6)


# ----------------------------------------------------------------------------- entry point
def add_catalogue(b, lang, res, state, used, ntex, nplain, unit_tex):
    """All values beyond the ones the sections print, and the description of those they do."""
    cat = Cat(b, lang, ntex, nplain, unit_tex)
    kept = getattr(used, "kept", {})
    eqr = res.get("equation") or {}
    ok = eqr.get("status") in ("ok", "given_ok")
    th, rx = eqr.get("thermo"), eqr.get("redox")
    steps = []
    if ok:
        steps.append(lambda: _stoich(cat, eqr, used))
        if th and th.get("rows"):
            steps.append(lambda: _thermo(cat, th))
        if rx and not rx.get("skip") and (rx.get("redox") or rx.get("half")):
            steps.append(lambda: _redox(cat, rx))
    for name, fn in (("equilibrium", lambda: _equilibrium(cat, res["equilibrium"], used)), ("ph", lambda: _ph(cat, res["ph"])),
                     ("titration", lambda: _titration(cat, res["titration"])), ("species", lambda: _species(cat, res, used)),
                     ("empirical", lambda: _empirical(cat, res["empirical"])), ("nuclear", lambda: _nuclear(cat, res, used)),
                     ("saturation", lambda: _saturation(cat, res["saturation"])), ("vapor", lambda: _vapor(cat, res["vapor"])),
                     ("speciation", lambda: _speciation(cat, res["speciation"])), ("kinetics", lambda: _kinetics(cat, res, used))):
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
