"""Berichtswerte der Werkstoffe: alles, was Legende, Beschriftung, Ergebnis und Tabelle zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie Abbildungen und Tabellen (tools.run); hier wird nichts auf einem
zweiten Weg gerechnet. Bestehende Werte behalten Schlüssel und Text und bekommen nur Gruppe, Symbol, Gleichung und die
genaue Zahl. Eine Gleichung gibt wieder, was der Code tut; wo das nicht sicher ist, steht keine.

Folgen mit natürlicher Reihenfolge (Eindrücke in Messfolge, Reflexe über 2θ, Kohlenstoffprofil von aussen nach innen)
bekommen zusätzlich Differenz, prozentuale Änderung und deren Mittel je Schritt. Sortierte Grössen (Festigkeiten, Ränge)
bekommen das nicht: ihre Reihenfolge sagt nichts.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

MAX_ITEMS = 30                                   # einzelne Reflexe, Proben, Eindrücke, Linien, Ränge

GROUPS = {
    "kennzahl": ("Leistungskennzahl", "Performance index"),
    "rang": ("Rangliste (erste 20)", "Ranking (first 20)"),
    "eigen": ("Eigene Werte", "Own values"),
    "karten": ("Kennwerte im Vergleich", "Properties compared"),
    "k-mech": ("Mechanische Kennwerte", "Mechanical properties"),
    "k-therm": ("Thermische Kennwerte", "Thermal properties"),
    "k-phys": ("Physikalische Kennwerte", "Physical properties"),
    "k-ud": ("Unidirektionale Schicht", "Unidirectional ply"),
    "zelle": ("Elementarzelle", "Unit cell"),
    "stark": ("Stärkster Reflex", "Strongest reflection"),
    "linien": ("Berechnete Reflexe (erste 30)", "Computed reflections (first 30)"),
    "ebene": ("Ebene und Richtung", "Plane and direction"),
    "struktur": ("Struktur", "Structure"),
    "waerme": ("Wärmebehandlung", "Heat treatment"),
    "bilder": ("Bilder der Wärmebehandlung", "Frames of the heat treatment"),
    "gitter": ("Gitter", "Lattice"),
    "leerstellen": ("Leerstellen", "Vacancies"),
    "schwingung": ("Gitterschwingung", "Lattice vibration"),
    "fremd": ("Fremdatome", "Solute atoms"),
    "zweite": ("Zweite Phase", "Second phase"),
    "fehler": ("Gitterfehler", "Lattice defects"),
    "messung": ("Messung", "Measurement"),
    "reflexe": ("Reflexe (erste 30)", "Peaks (first 30)"),
    "scherrer": ("Scherrer", "Scherrer"),
    "verlauf": ("Reflexe: Verlauf", "Peaks: trend"),
    "wh": ("Williamson-Hall", "Williamson-Hall"),
    "gp": ("Gitterparameter", "Lattice parameter"),
    "nr": ("Nelson-Riley", "Nelson-Riley"),
    "match": ("Vergleichsphase", "Reference phase"),
    "suche": ("Phasensuche", "Phase search"),
    "quant": ("Phasenanteile", "Phase fractions"),
    "punkt": ("Punkt im Diagramm", "Point in the diagram"),
    "hebel": ("Hebelgesetz", "Lever rule"),
    "gefuege": ("Gefügebestandteile", "Microconstituents"),
    "abkuehlung": ("Abkühlung", "Cooling"),
    "invariant": ("Invariante Reaktionen", "Invariant reactions"),
    "modell": ("Lösungsmodell", "Solution model"),
    "zusammensetzung": ("Zusammensetzung", "Composition"),
    "ce": ("Kohlenstoffäquivalente", "Carbon equivalents"),
    "umwandlung": ("Umwandlungstemperaturen", "Transformation temperatures"),
    "vorwaermen": ("Vorwärmen", "Preheating"),
    "anlassen": ("Anlassen", "Tempering"),
    "aufkohlen": ("Aufkohlen", "Carburising"),
    "steifigkeit": ("Ingenieurkonstanten", "Engineering constants"),
    "lage": ("Lagenwerte", "Ply properties"),
    "versagen": ("Erstes Lagenversagen", "First-ply failure"),
    "basquin": ("Wöhlerlinie (Basquin)", "S-N curve (Basquin)"),
    "marin": ("Marin-Faktoren", "Marin factors"),
    "rainflow": ("Rainflow und Miner", "Rainflow and Miner"),
    "weibull": ("Weibull-Parameter", "Weibull parameters"),
    "boot": ("Vertrauensbereiche", "Confidence intervals"),
    "quantile": ("Festigkeit je Ausfallwahrscheinlichkeit", "Strength per failure probability"),
    "groesse": ("Grösseneffekt", "Size effect"),
    "proben": ("Einzelne Proben (erste 30)", "Individual specimens (first 30)"),
    "e399": ("ASTM E399", "ASTM E399"),
    "riss": ("Kritische Risslänge", "Critical crack length"),
    "statistik": ("Härte: Statistik", "Hardness: statistics"),
    "eindruecke": ("Eindrücke (erste 30)", "Indents (first 30)"),
    "serie": ("Härte: Verlauf der Messfolge", "Hardness: trend over the sequence"),
    "umwertung": ("Umwertung", "Conversion"),
    "korn": ("Korngrösse", "Grain size"),
    "hp": ("Hall-Petch", "Hall-Petch"),
    "tafel": ("Tafel-Auswertung", "Tafel evaluation"),
    "rp": ("Polarisationswiderstand", "Polarisation resistance"),
    "bv": ("Butler-Volmer", "Butler-Volmer"),
    "rate": ("Abtragsrate", "Corrosion rate"),
    "ocp": ("Ruhepotential", "Open-circuit potential"),
    "passiv": ("Passivbereich und Durchbruch", "Passive range and breakdown"),
    "ident": ("Einordnung des Metalls", "Classification of the metal"),
    "zyklisch": ("Zyklische Polarisation", "Cyclic polarisation"),
    "lochfrass": ("Lochfrass-Kennwerte", "Pitting indices"),
    "galvanisch": ("Galvanische Kopplung", "Galvanic coupling"),
    "pourbaix": ("Potential-pH-Diagramm", "Potential–pH diagram"),
    "coupon": ("Massenverlust (Coupons)", "Mass loss (coupons)"),
    "kks": ("Kathodischer Schutz", "Cathodic protection"),
    "referenz": ("Vergleich mit der Referenzkurve", "Comparison with the reference curve"),
    "vergleich": ("Mehrere Proben", "Several samples"),
    "lmp": ("Larson-Miller", "Larson-Miller"),
    "vorhersage": ("Vorhersage", "Prediction"),
    "norton": ("Norton", "Norton"),
    "unsicherheit": ("Messunsicherheit", "Measurement uncertainty"),
    "ec-datei": ("Messdatei und Eingaben", "Data file and inputs"),
    "ec-cv": ("Zyklovoltammogramm", "Cyclic voltammogram"),
    "ec-rs": ("Randles–Ševčík", "Randles–Ševčík"),
    "ec-eis": ("Ersatzschaltbild", "Equivalent circuit"),
    "ec-rc": ("RC-Glieder", "RC elements"),
    "ec-zyklen": ("Kapazität je Zyklus (erste 30)", "Capacity per cycle (first 30)"),
    "ec-fade": ("Kapazitätsverlust", "Capacity fade"),
    "ec-dqdv": ("dQ/dV-Peaks", "dQ/dV peaks"),
    "ec-cottrell": ("Cottrell", "Cottrell"),
    "ec-polar": ("Polarisationskurve", "Polarisation curve"),
}

_R2 = r"R^2 = 1 - \frac{\sum_i (y_i - \hat y_i)^2}{\sum_i (y_i - \bar y)^2}"
_EQ_SCORE = r"G = A\,(0.5 + 0.5\,L),\quad L = 1 - \frac{\overline{|\Delta 2\theta|}}{\mathrm{tol}}"     # A in Prozent
_UNITS = {"g/cm^3": "g/cm³", "µm/(m*K)": "10⁻⁶/K", "W/(m*K)": "W/(m·K)", "J/(kg*K)": "J/(kg·K)",
          "µOhm*cm": "µΩ·cm", "MPa*m^0.5": "MPa·√m", "1": ""}


def _num(v):
    """v als endliche Zahl, sonst None."""
    if v is None or isinstance(v, str):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _nd(v, digits: int = 4) -> int:
    """Nachkommastellen für ``digits`` gültige Ziffern."""
    v = _num(v)
    if not v:
        return 1
    s = f"{v:.{digits}g}"                        # wie die Kennwertkarte: {:.4g}, ohne Nullen am Ende
    return len(s.split(".")[1]) if "." in s and "e" not in s else 0


class Cat:
    """Schreibt Werte und ihre Beschreibung; ein Schlüssel, den das Bundle schon hat, wird nicht noch einmal angelegt."""

    def __init__(self, s):
        from .bundle import _sci, tx                 # hier: bundle importiert dieses Modul
        self.s, self.b, self.pid, self.lang, self.de = s, s.b, s.pid, s.lang, s.lang == "de"
        self._tx, self._sci = tx, _sci
        self.have = {v["key"] for v in s.b.values}
        self.g = ""

    def use(self, group: str) -> None:
        """Gruppe der folgenden Werte."""
        self.g = group

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def key(self, k: str) -> str:
        """Wie Sec.val: so findet ``say`` den Wert des Abschnitts."""
        return re.sub(r"[^A-Za-z0-9-]+", "-", f"{self.pid}-{k}").strip("-")

    def n(self, v, nd: int = 3) -> str:
        """Zahl für eine eingesetzte Gleichung."""
        x = float(v)
        if x != 0 and (abs(x) < 0.5 * 10 ** -nd or abs(x) >= 1e6):
            m, e = f"{x:.2e}".split("e")
            s = m + r"\cdot 10^{" + str(int(e)) + "}"
        else:
            s = f"{x:.{nd}f}"
            if s.startswith("-") and not s.strip("-0."):
                s = s[1:]
        return s.replace(".", "{,}") if self.de else s

    def f(self, template: str, *vals) -> str:
        """Gleichung mit eingesetzten Zahlen: jedes # wird zu einem Wert (Zahl oder (Zahl, Stellen)). Fehlt eine Zahl,
        gibt es keine eingesetzte Gleichung. Negative Zahlen und Zehnerpotenzen vor einem Exponenten stehen in Klammern."""
        parts = template.split("#")
        if len(parts) != len(vals) + 1:
            raise ValueError(f"equation template needs {len(parts) - 1} numbers: {template}")
        out = parts[0]
        for tail, item in zip(parts[1:], vals):
            x, nd = item if isinstance(item, tuple) else (item, 3)
            x = _num(x)
            if x is None:
                return ""
            t = self.n(x, nd)
            negative = t.startswith("-")
            before = out.rstrip()[-1:]
            power = tail.lstrip().startswith("^")
            if (negative and (power or before not in ("", "=", "(", "{", "["))) or (power and r"\cdot" in t):
                t = "(" + t + ")"
            out += t + tail
        return out

    def _math(self, s: str) -> str:
        """Dezimalzeichen der Sprache auch in den festen Zahlen einer Gleichung."""
        return re.sub(r"(?<=\d)\.(?=\d)", "{,}", s) if self.de else s

    def _info(self, group: str, sym: str, eq: str, eqn: str, kind: str = "") -> dict:
        g = group or self.g
        d = {}
        if g:
            d["group"] = GROUPS[g][0 if self.de else 1] if g in GROUPS else g      # sonst schon der fertige Name
        if sym:
            d["sym"] = self._math(sym)
        if eq:
            d["eq"] = self._math(eq)
        if eqn:
            d["eqn"] = self._math(eqn)
        if kind:                                     # nicht gerechnet: measured, input, literature, count
            d["kind"] = kind
        return d

    def add(self, key, label, value, nd=2, unit="", sym="", eq="", eqn="", group="", kind="") -> bool:
        k = self.key(key)
        if re.search(r"-eqn?$", k):                  # ...-eq und ...-eqn sind die Gleichungen eines Werts
            k += "-v"
        v = _num(value)
        if k in self.have or v is None:
            return False
        info = self._info(group, sym, eq, eqn, kind)
        if v != 0 and (abs(v) < 0.5 * 10 ** -nd or abs(v) >= 1e7):    # sonst stünde dort 0,00
            tex = self._sci(v, self.lang) + (r"\," + self._tx(unit) if unit else "")
            self.b.add_values([(k, self._tx(label), tex, f"{v:.3e} {unit}".strip())])
            self.b.describe_values({k: {"num": v, "unit": unit, **info}})
        else:
            self.b.add_value(k, self._tx(label), v, nd, unit, **info)
        self.have.add(k)
        return True

    def say(self, key, sym="", eq="", eqn="", num=None, unit="", group="", kind="") -> None:
        k = self.key(key)
        if k not in self.have:
            return
        d = self._info(group, sym, eq, eqn, kind)
        if unit:
            d["unit"] = unit
        if _num(num) is not None:
            d["num"] = _num(num)
        self.b.describe_values({k: d})

    def finish(self, tool: str) -> None:
        """Was der Abschnitt sonst noch geschrieben hat (Messunsicherheit), steht ebenfalls in einer Gruppe."""
        from .bundle import NAMES
        i = 0 if self.de else 1
        info = {}
        for v in self.b.values:
            if v["key"].startswith(self.pid + "-") and not v.get("group"):
                name = GROUPS["unsicherheit"] if re.search(r"-(pm|U|u)$", v["key"]) else NAMES[tool]
                info[v["key"]] = {"group": name[i]}
        self.b.describe_values(info)


def _series(c: Cat, stem: str, vals, what: tuple, sym: str, unit: str, nd: int) -> None:
    """Differenz, prozentuale Änderung und deren Mittel je Schritt einer Folge mit natürlicher Reihenfolge."""
    y = [float(v) for v in vals if _num(v) is not None]
    n = len(y)
    if n < 2:
        return
    w = c.t(*what)
    d = y[-1] - y[0]
    # in der eingesetzten Gleichung so viele Stellen, dass die Differenz der beiden Zahlen sichtbar bleibt
    ne = min(max(nd, 1 - math.floor(math.log10(abs(d)))), 8) if d else nd
    c.add(f"{stem}-delta", w + c.t(": Differenz letzter minus erster", ": difference last minus first"), d, nd, unit,
          sym=r"\Delta " + sym, eq=rf"\Delta {sym} = {sym}_n - {sym}_1",
          eqn=c.f(rf"\Delta {sym} = # - # = #", (y[-1], ne), (y[0], ne), (d, ne)))
    if y[0] != 0:
        p = 100 * d / y[0]
        c.add(f"{stem}-pct", w + c.t(": Änderung erster zu letzter (negativ: Abfall)",
                                     ": change first to last (negative: decline)"), p, 2, "%",
              sym=r"\Delta_{\%} " + sym, eq=r"\Delta_{\%} " + sym + rf" = 100\,\frac{{{sym}_n - {sym}_1}}{{{sym}_1}}",
              eqn=c.f(r"\Delta_{\%} " + sym + r" = 100\,\frac{# - #}{#} = #", (y[-1], ne), (y[0], ne), (y[0], ne), (p, 2)))
    step = d / (n - 1)
    c.add(f"{stem}-step", w + c.t(": mittlere Differenz je Schritt", ": mean difference per step"), step, nd, unit,
          sym=rf"\overline{{\Delta {sym}}}", eq=rf"\overline{{\Delta {sym}}} = \frac{{{sym}_n - {sym}_1}}{{n - 1}}",
          eqn=c.f(rf"\overline{{\Delta {sym}}} = \frac{{# - #}}{{# - 1}} = #", (y[-1], ne), (y[0], ne), (n, 0), (step, ne + 1)))
    if all(v != 0 for v in y[:-1]):
        ps = 100 / (n - 1) * sum((b - a) / a for a, b in zip(y, y[1:]))
        lhs = r"\overline{\Delta_{\%} " + sym + "}"
        c.add(f"{stem}-pctstep", w + c.t(": mittlere prozentuale Änderung je Schritt (negativ: Abfall)",
                                         ": mean percent change per step (negative: decline)"), ps, 2, "%", sym=lhs,
              eq=lhs + rf" = \frac{{100}}{{n - 1}}\sum_{{i=2}}^{{n}}\frac{{{sym}_i - {sym}_{{i-1}}}}{{{sym}_{{i-1}}}}",
              eqn=lhs + c.f(r" = #", (ps, 2)))


# ----------------------------------------------------------------------------- Eingesetzte Gleichungen
_EQ_SE_A = r"s_a = s\sqrt{\frac{1}{n} + \frac{\bar x^2}{S_{xx}}}"
_EQ_SE_B = r"s_b = \frac{s}{\sqrt{S_{xx}}}"


def _v(x) -> tuple:
    """Zahl mit vier gültigen Ziffern für eine eingesetzte Gleichung."""
    return (x, _nd(x))


def _sse_sst(x, y, a, b) -> tuple:
    """Quadratsummen der Geraden y = a + b x, wie der Ausgleich sie rechnet."""
    import numpy as np
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    return float(((y - (a + b * x)) ** 2).sum()), float(((y - y.mean()) ** 2).sum())


def _r2n(c: Cat, x, y, a, b, r2) -> str:
    """R² mit den beiden Quadratsummen."""
    sse, sst = _sse_sst(x, y, a, b)
    return c.f(r"R^2 = 1 - \frac{#}{#} = #", _v(sse), _v(sst), (r2, 4))


def _fit_eqn(c: Cat, line: str, a, b, n, lhs: str, v, nd: int = 4) -> str:
    """Ausgleichsgerade mit ihren Koeffizienten (zwei # in line), Zahl der Punkte und der gesuchten Grösse."""
    return c.f(line + r",\quad n = #,\quad " + lhs + " = #", _v(a), _v(b), (n, 0), (v, nd))


def _se_a(c: Cat, fit: dict, lhs: str, v, nd: int) -> str:
    """Standardfehler des Achsenabschnitts aus den Grössen des Ausgleichs."""
    return c.f(lhs + r" = # \cdot \sqrt{\frac{1}{#} + \frac{#^2}{#}} = #", _v(fit.get("s")), (fit["n"], 0), _v(fit["xm"]),
               _v(fit["sxx"]), (v, nd))


def _se_b(c: Cat, fit: dict, lhs: str, v, nd: int, pre: str = "") -> str:
    """Standardfehler der Steigung aus den Grössen des Ausgleichs."""
    return c.f(lhs + " = " + pre + r"\frac{#}{\sqrt{#}} = #", _v(fit.get("s")), _v(fit["sxx"]), (v, nd))


def _expo_tex(e: float) -> str:
    """Exponent einer Kennzahl: als Bruch, wenn er genau einer ist."""
    f = Fraction(e).limit_denominator(6)
    if abs(float(f) - e) > 1e-9:
        return f"{e:.4g}"
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def _index_eqn(c: Cat, expo: dict, vals: dict, M) -> str:
    """Kennzahl mit den Werten, aus denen sie gerechnet wurde."""
    if not expo or any(vals.get(p) is None for p in expo):
        return ""
    parts = ["#" if e == 1 else "#^{" + _expo_tex(e) + "}" for e in expo.values()]
    return c.f("M = " + r" \cdot ".join(parts) + " = #", *[_v(vals[p]) for p in expo], (M, 3 if M < 10 else 2))


def _rank_vals(r: dict, expo: dict, own: list, px: str, py: str) -> dict:
    """Die Werte eines Eintrags der Rangliste in Anzeigeeinheiten, wie select.index_value sie nimmt."""
    from labcalc import materials as MT
    from . import select as SL
    if r.get("own"):
        p = next((q for q in own if q["id"] == r["id"]), None)
        return {px: p["x"], py: p["y"]} if p else {}
    try:
        rec = MT.find(r["id"])
    except MT.MatError:
        return {}
    out = {}
    for k in expo:
        v = SL._val(rec, k)
        out[k] = SL.disp(v["si"], k) if v else None
    return out


def _unc(c: Cat, res: dict) -> None:
    """Werte der Messunsicherheit (labcalc schreibt nur Zahl und Text): Gleichung des gewählten Verfahrens."""
    info = {}
    c.use("")                                         # die Gruppe setzt finish
    for k, r in (res.get("unc") or {}).items():
        if not isinstance(r, dict) or r.get("error") or r.get("value") is None:
            continue
        stem = re.sub(r"[^A-Za-z0-9-]", "-", c.s.id("" if k == c.pid else str(k).lower())).strip("-") or "y"
        y, u, n_in = r["value"], r.get("u"), len(r.get("budget") or [])
        if r.get("method") in ("gum", "gauss"):
            info[f"{stem}-pm"] = c._info("", "", r"Y = y \pm U", c.f(r"Y = # \pm #", _v(y), _v(r["U"])))
            info[f"{stem}-U"] = c._info("", "", r"U = k\,u_c", c.f(r"U = # \cdot # = #", (r["k"], 3), _v(u), _v(r["U"])))
            eq_u = (r"u_c = \sqrt{\sum_{i,j} c_i u_i\,r_{ij}\,c_j u_j}" if r["method"] == "gum" else r"u_c = \sqrt{\sum_i (c_i u_i)^2}")
            info[f"{stem}-u"] = c._info("", "", eq_u, c.f(r"n = #,\quad u_c = \sqrt{#} = #", (n_in, 0), _v(u * u), _v(u)))
        else:
            info[f"{stem}-pm"] = c._info("", "", r"Y = y\;[y_{\mathrm{lo}};\,y_{\mathrm{hi}}]",
                                         c.f(r"Y = #\;[#;\,#]", _v(y), _v(r.get("lo")), _v(r.get("hi"))))
            if u is not None:
                eq_u = r"u = \sqrt{\frac{1}{M - 1}\sum_k (y_k - \bar y)^2}"
                info[f"{stem}-u"] = c._info("", "", eq_u, eq_u + c.f(" = #", _v(u)))
    c.b.describe_values({k: d for k, d in info.items() if k in c.have})


# ----------------------------------------------------------------------------- Auswahl, Karten
def _index_form(expo: dict) -> str:
    """Kennzahl wie im Bericht, solange die Exponenten dort genau stehen."""
    from .bundle import idx_tex
    if not expo or any(abs(float(Fraction(abs(e)).limit_denominator(6)) - abs(e)) > 1e-9 for e in expo.values()):
        return ""
    return idx_tex(expo).strip("$")


def _auswahl(c: Cat, res: dict, req: dict) -> None:
    rk = res.get("rank") or {}
    ranked = rk.get("ranked") or []
    expo = res.get("expo") or {}
    form = _index_form(expo)
    eq_m = "M = " + form if form else (r"M = \prod_k P_k^{e_k}" if expo else "")
    own_pts = res.get("own") or []

    def m_eqn(r):
        return _index_eqn(c, expo, _rank_vals(r, expo, own_pts, res["x"]["key"], res["y"]["key"]), r["M"])
    c.use("kennzahl")
    if ranked:
        c.say("best-M", "M", eq_m, num=ranked[0]["M"], eqn=m_eqn(ranked[0]))
    c.add("nPunkte", c.t("Datenbank-Werkstoffe im Diagramm", "Database materials in the chart"), len(res.get("points") or []), 0, sym="n", kind="count")
    if rk:
        c.add("nOk", c.t("Bewertete Werkstoffe", "Rated materials"), rk.get("n_ok"), 0, sym=r"n_{\mathrm{ok}}", kind="count")
        c.add("nOut", c.t("Ausgeschlossene Werkstoffe", "Excluded materials"), rk.get("n_out"), 0, sym=r"n_{\mathrm{out}}", kind="count")
    xa, ya = res["x"], res["y"]
    if res.get("slope") is not None and expo.get(ya["key"]):
        c.add("slope", c.t("Steigung der Linien gleicher Kennzahl", "Slope of the lines of equal index"), res["slope"], 3,
              sym="s", eq=r"s = -\frac{e_x}{e_y}",
              eqn=c.f(r"s = -\frac{#}{#} = #", (expo.get(xa["key"], 0), 3), (expo[ya["key"]], 3), (res["slope"], 3)))
    c.use("rang")
    for r in ranked[:20]:
        c.add(f"rank{r['rank']}-M", c.t(f"M, Rang {r['rank']}: {r['name']}", f"M, rank {r['rank']}: {r['name']}"), r["M"],
              3 if r["M"] < 10 else 2, sym="M", eq=eq_m, eqn=m_eqn(r))
    c.use("eigen")
    by_id = {r["id"]: r for r in ranked}
    ux, uy = _UNITS.get(xa["unit"], xa["unit"]), _UNITS.get(ya["unit"], ya["unit"])
    for i, p in enumerate((res.get("own") or [])[:MAX_ITEMS], 1):
        c.add(f"own{i}-x", f"{p['name']}: {xa['label']}", p["x"], _nd(p["x"]), ux, sym="x", kind="input")
        c.add(f"own{i}-y", f"{p['name']}: {ya['label']}", p["y"], _nd(p["y"]), uy, sym="y", kind="input")
        r = by_id.get(p["id"])
        if r and r.get("M") is not None:
            c.add(f"own{i}-M", f"{p['name']}: M", r["M"], 3 if r["M"] < 10 else 2, sym="M", eq=eq_m, eqn=m_eqn(r))


_PROP_GROUP = {**{p: "k-mech" for p in ("E", "G", "K", "nu", "Rp", "Rm", "A", "sigma_c", "sigma_f", "HV", "KIc", "m_W")},
               **{p: "k-therm" for p in ("Tm", "Tg", "alpha", "lambda", "cp")},
               **{p: "k-phys" for p in ("rho", "rho_el", "Eg", "a", "c")},
               **{p: "k-ud" for p in ("E1", "E2", "G12", "nu12", "Xt", "Xc", "Yt", "Yc", "S12", "phi_f")}}


def _karten(c: Cat, res: dict, req: dict) -> None:
    """Je Werkstoff seine ganze Karte (Werte, Spannen, Eigenschaften nur mit Spanne), wie sie das Werkzeug ``werkstoff`` zeigt."""
    from . import tools as T
    for j, card in enumerate((res.get("cards") or [])[:MAX_ITEMS], 1):
        mat = card["name"]
        full = T.werkstoff({"name": card.get("id") or mat, "lang": c.lang}, None)["card"]
        for w in full["werte"]:
            prop = w["prop"]
            unit = _UNITS.get(w.get("unit") or "", w.get("unit") or "")
            c.use(f"{mat}: " + c.t(*GROUPS[_PROP_GROUP.get(prop, "karten")]))
            name = f"{mat}: {w['label']}"
            if w.get("v") is not None:
                c.add(f"m{j}-{prop}", name, w["v"], _nd(w["v"]), unit, kind="literature")
            if w.get("min") is not None and w.get("max") is not None:
                c.add(f"m{j}-{prop}-min", name + c.t(", untere Grenze", ", lower limit"), w["min"], _nd(w["min"]), unit, kind="literature")
                c.add(f"m{j}-{prop}-max", name + c.t(", obere Grenze", ", upper limit"), w["max"], _nd(w["max"]), unit, kind="literature")


# ----------------------------------------------------------------------------- Kristall, Struktur
_EQ_D_HKL = r"d = \left(\mathbf{h}^T G^{-1}\,\mathbf{h}\right)^{-1/2}"
_EQ_TTH = r"2\theta = 2\arcsin\frac{\lambda}{2d}"
_EQ_IREL = r"I_{\mathrm{rel}} = 100\,\frac{I}{I_{\max}},\quad I = m\,|F_{hkl}|^2\,LP"


def _kristall(c: Cat, res: dict, req: dict) -> None:
    cell = res["cell"]
    lam = res["lam"]
    import numpy as np
    from labcalc import chem
    from . import cryst as CR, tools as TL
    cl = CR.Cell.of(cell)                             # alle sechs Parameter stehen im Ergebnis: dieselbe Zelle
    src = "input" if req.get("custom") else "literature"
    lam_kind = "input" if req.get("lam1") else "literature"

    def d_eqn(hkl, d):
        h = np.asarray(hkl, float)
        return c.f(r"d = \left(#\right)^{-1/2} = #", _v(float(h @ cl.Gs @ h)), (d, 4))
    rho_eqn = ""
    if res.get("rho") is not None:
        mc = sum(chem.element_weight(a["el"])[0] * a["occ"] for a in res.get("atoms") or [])
        rho_eqn = c.f(r"\rho = \frac{#}{6.02214076 \cdot 10^{23} \cdot # \cdot 10^{-24}} = #", (mc, 3), (cell["V"], 3), (res["rho"], 3))
    c.use("zelle")
    c.say("a", "a", num=cell["a"], unit="Å", kind=src)
    c.say("V", "V", r"V = \sqrt{\det G}", num=cell["V"], unit="Å³", eqn=c.f(r"V = \sqrt{#} = #", _v(float(np.linalg.det(cl.G))), (cell["V"], 3)))
    c.say("rho", r"\rho", r"\rho = \frac{\sum_j A_j\,o_j}{N_A\,V}", num=res.get("rho"), unit="g/cm³", eqn=rho_eqn)
    c.add("b", c.t("Gitterparameter b", "Lattice parameter b"), cell.get("b"), 4, "Å", sym="b", kind=src)
    c.add("c", c.t("Gitterparameter c", "Lattice parameter c"), cell.get("c"), 4, "Å", sym="c", kind=src)
    c.add("alpha", c.t("Zellwinkel α", "Cell angle α"), cell.get("alpha"), 2, "°", sym=r"\alpha", kind=src)
    c.add("beta", c.t("Zellwinkel β", "Cell angle β"), cell.get("beta"), 2, "°", sym=r"\beta", kind=src)
    c.add("gamma", c.t("Zellwinkel γ", "Cell angle γ"), cell.get("gamma"), 2, "°", sym=r"\gamma", kind=src)
    c.add("Zat", c.t("Atome in der Zelle", "Atoms in the cell"), res.get("Z_atoms"), 0, sym="Z", kind="count")
    c.add("lam", c.t("Wellenlänge λ", "Wavelength λ"), lam[0], 5, "Å", sym=r"\lambda", kind=lam_kind)
    lines = res.get("lines") or []
    c.add("nLines", c.t("Zahl der Reflexe", "Number of reflections"), len(lines), 0, sym="n", kind="count")
    if lines:
        c.use("stark")
        top = max(lines, key=lambda q: q["Irel"])
        i_max = top["I"] * 100 / top["Irel"]          # Bezug von Irel; kann ausserhalb des gezeigten Bereichs liegen
        name = c.t(f"Stärkster Reflex {top['hkl']}", f"Strongest reflection {top['hkl']}")
        c.add("top-d", name + ": d", top["d"], 4, "Å", sym="d", eq=_EQ_D_HKL, eqn=d_eqn(top["hkl_list"][0], top["d"]))
        c.add("top-tth", name + ": 2θ", top["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
              eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (top["d"], 4), (top["tth"], 3)))
        c.add("top-m", name + c.t(": Flächenhäufigkeit m", ": multiplicity m"), top["m"], 0, sym="m", kind="count")
    c.use("linien")
    for i, x in enumerate(lines[:MAX_ITEMS], 1):
        name = c.t(f"Reflex {i} ({x['hkl']})", f"Reflection {i} ({x['hkl']})")
        c.add(f"L{i}-d", name + ": d", x["d"], 4, "Å", sym="d", eq=_EQ_D_HKL, eqn=d_eqn(x["hkl_list"][0], x["d"]))
        c.add(f"L{i}-tth", name + ": 2θ", x["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
              eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (x["d"], 4), (x["tth"], 3)))
        c.add(f"L{i}-m", name + ": m", x["m"], 0, sym="m", kind="count")
        c.add(f"L{i}-I", name + c.t(": relative Intensität", ": relative intensity"), x["Irel"], 1, "%", sym=r"I_{\mathrm{rel}}", eq=_EQ_IREL, eqn=c.f(r"I_{\mathrm{rel}} = 100\,\frac{#}{#} = #", _v(x["I"]), _v(i_max), (x["Irel"], 1)))
    c.use("ebene")
    pl = res.get("plane") or {}
    if pl:
        h = "".join(str(v) for v in pl["hkl"])
        c.add("plane-d", c.t(f"Ebene ({h}): d", f"Plane ({h}): d"), pl["d"], 4, "Å", sym="d", eq=_EQ_D_HKL, eqn=d_eqn(pl["hkl"], pl["d"]))
        if pl.get("tth") is not None:
            c.add("plane-tth", c.t(f"Ebene ({h}): 2θ", f"Plane ({h}): 2θ"), pl["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
                  eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (pl["d"], 4), (pl["tth"], 3)))
    di = res.get("direction") or {}
    if di:
        u = "".join(str(v) for v in di["uvw"])
        uv = np.asarray(di["uvw"], float)
        c.add("dir-len", c.t(f"Richtung [{u}]: Länge", f"Direction [{u}]: length"), di["length"], 4, "Å", sym="L",
              eq=r"L = \sqrt{\mathbf{u}^T G\,\mathbf{u}}", eqn=c.f(r"L = \sqrt{#} = #", _v(float(uv @ cl.G @ uv)), (di["length"], 4)))
    if res.get("angle_planes") is not None:
        h1, h2 = np.asarray(pl["hkl"], float), np.asarray(TL._triple(req.get("hkl2"), "hkl2"), float)
        c.add("angle", c.t("Winkel zwischen den Ebenen", "Angle between the planes"), res["angle_planes"], 2, "°", sym=r"\varphi",
              eq=r"\cos\varphi = \frac{\mathbf{h}_1^T G^{-1}\,\mathbf{h}_2}{\sqrt{(\mathbf{h}_1^T G^{-1}\,\mathbf{h}_1)(\mathbf{h}_2^T G^{-1}\,\mathbf{h}_2)}}", eqn=c.f(r"\cos\varphi = \frac{#}{\sqrt{# \cdot #}},\quad \varphi = #", _v(float(h1 @ cl.Gs @ h2)), _v(float(h1 @ cl.Gs @ h1)),
                      _v(float(h2 @ cl.Gs @ h2)), (res["angle_planes"], 2)))


def _struktur(c: Cat, res: dict, req: dict) -> None:
    if res.get("mech"):
        c.use("struktur")
        fr = res.get("frames") or []
        c.add("nFrames", c.t("Bilder der Folge", "Frames of the sequence"), len(fr), 0, sym="n", kind="count")
        for n, k in enumerate(sorted({round(j * (len(fr) - 1) / 7) for j in range(8)}), 1):     # die Bilder der Tabelle
            c.add(f"fr{n}-f", c.t(f"Bild {n}: Fortschritt", f"Frame {n}: progress"), 100 * fr[k].get("f", 0), 0, "%", sym="f", kind="input")
        return
    if res.get("atlas"):
        c.use("struktur")
        hv = (res.get("info") or {}).get("hv") or []
        if len(hv) == 2:
            c.add("hvMin", c.t("Härte (typisch), untere Grenze", "Hardness (typical), lower limit"), hv[0], 0, "HV", sym="H", kind="literature")
            c.add("hvMax", c.t("Härte (typisch), obere Grenze", "Hardness (typical), upper limit"), hv[1], 0, "HV", sym="H", kind="literature")
        return
    if res.get("frames"):
        c.use("waerme")
        steps = res.get("steps") or []
        c.add("nSteps", c.t("Zahl der Schritte", "Number of steps"), len(steps), 0, sym="n", kind="count")
        for i, x in enumerate(steps[:MAX_ITEMS], 1):
            name = c.t(f"Schritt {i}", f"Step {i}") + (f" ({x['name']})" if x.get("name") else "")
            c.add(f"st{i}-T", name + c.t(": Temperatur", ": temperature"), x.get("T", 0), 0, "°C", sym="T", kind="input")
            c.add(f"st{i}-t", name + c.t(": Haltezeit", ": hold time"), x.get("t", 0) or 0, 2, "h", sym="t", kind="input")
        c.use("bilder")
        fr = [f for f in res["frames"] if not f.get("inter")]
        c.add("nFrames", c.t("Zahl der Bilder", "Number of frames"), len(fr), 0, sym="n", kind="count")
        for i, f in enumerate(fr[:MAX_ITEMS], 1):
            name = c.t(f"Bild {i}", f"Frame {i}") + (f" ({f['label']})" if f.get("label") else "")
            c.add(f"fr{i}-t", name + c.t(": Zeit", ": time"), f.get("t"), 2, "h", sym="t", kind="input")
            c.add(f"fr{i}-T", name + c.t(": Temperatur", ": temperature"), f.get("T"), 0, "°C", sym="T", kind="input")
        return
    c.use("struktur")
    c.add("T", c.t("Temperatur", "Temperature"), res.get("T"), 0, "°C", sym="T", kind="input")
    _struktur_steel(c, res.get("steel") or {})
    cells =[p for p in res.get("panels") or [] if p.get("phase")]
    for i, p in enumerate(cells[:MAX_ITEMS], 1):
        ph = p["phase"]
        cell = ph.get("cell") or {}
        for k in ("a", "b", "c"):
            c.add(f"cell{i}-{k}", f"{ph.get('name') or i}: {k}", cell.get(k) or None, 3, "Å", sym=k, kind="input" if ph.get("art") == "own" else "literature")


def _struktur_steel(c: Cat, st: dict) -> None:
    """Umwandlungstemperaturen nach Andrews und die gleichwertige Anlasstemperatur, wie sie die Aussagen nennen."""
    co = st.get("comp") or {}

    def e(k):
        return (co.get(k, 0.0), 3)
    if st.get("Ac1") is not None:
        c.add("Ac1", c.t("Ac1 nach Andrews", "Ac1 by Andrews"), st["Ac1"], 0, "°C", sym="A_{c1}",
              eq=r"A_{c1} = 723 - 10.7\,\mathrm{Mn} - 16.9\,\mathrm{Ni} + 29.1\,\mathrm{Si} + 16.9\,\mathrm{Cr} + 290\,\mathrm{As} + 6.38\,\mathrm{W}",
              eqn=c.f(r"A_{c1} = 723 - 10.7 \cdot # - 16.9 \cdot # + 29.1 \cdot # + 16.9 \cdot # + 290 \cdot # + 6.38 \cdot # = #", e("Mn"), e("Ni"),
                      e("Si"), e("Cr"), e("As"), e("W"), (st["Ac1"], 1)))
    if st.get("Ac3") is not None:
        c.add("Ac3", c.t("Ac3 nach Andrews", "Ac3 by Andrews"), st["Ac3"], 0, "°C", sym="A_{c3}",
              eq=r"A_{c3} = 910 - 203\sqrt{\mathrm{C}} - 15.2\,\mathrm{Ni} + 44.7\,\mathrm{Si} + 104\,\mathrm{V} + 31.5\,\mathrm{Mo} + 13.1\,\mathrm{W}",
              eqn=c.f(r"A_{c3} = 910 - 203\sqrt{#} - 15.2 \cdot # + 44.7 \cdot # + 104 \cdot # + 31.5 \cdot # + 13.1 \cdot # = #", e("C"), e("Ni"),
                      e("Si"), e("V"), e("Mo"), e("W"), (st["Ac3"], 1)))
    if st.get("Ms") is not None:
        c.add("Ms", c.t("Ms nach Andrews", "Ms by Andrews"), st["Ms"], 0, "°C", sym="M_s",
              eq=r"M_s = 539 - 423\,\mathrm{C} - 30.4\,\mathrm{Mn} - 17.7\,\mathrm{Ni} - 12.1\,\mathrm{Cr} - 7.5\,\mathrm{Mo}",
              eqn=c.f(r"M_s = 539 - 423 \cdot # - 30.4 \cdot # - 17.7 \cdot # - 12.1 \cdot # - 7.5 \cdot # = #", e("C"), e("Mn"), e("Ni"),
                      e("Cr"), e("Mo"), (st["Ms"], 1)))
    tp = st.get("temper")
    if tp:
        c.add("T1h", c.t("Gleichwertige Anlasstemperatur für 1 h", "Equivalent tempering temperature for 1 h"), tp["T1"], 0, "°C", sym="T_{1h}",
              eq=r"T_{1h} = \frac{(T + 273.15)\,(20 + \lg t)}{20} - 273.15",
              eqn=c.f(r"T_{1h} = \frac{(# + 273.15)\,(20 + \lg #)}{20} - 273.15 = #", (tp["T"], 1), (tp["t"], 3), (tp["T1"], 1)))
        c.add("t1h", c.t("Gleichwertige Anlasstemperatur: Bezugszeit", "Equivalent tempering temperature: reference time"), 1, 0, "h",
              sym="t", kind="input")
        if tp.get("stage") is not None:
            c.add("stage", c.t("Stufe des Anlassens", "Stage of tempering"), tp["stage"], 0, sym="s",
                  eq=r"s = \begin{cases} 0 & T_{1h} < 80 \\ 1 & T_{1h} < 200 \\ 2 & T_{1h} < 300 \\ 3 & T_{1h} < 500 \\ 4 & \mathrm{" + c.t("sonst", "otherwise") + r"} \end{cases}",
                  eqn=c.f(r"T_{1h} = # \Rightarrow s = #", (tp["T1"], 1), (tp["stage"], 0)))


# ----------------------------------------------------------------------------- Gitter
def _radius_info(c: Cat, el: str, r) -> dict:
    """Metallradius: aus dem eigenen Gitter bei 20 °C gerechnet (gitter.metal_radius), sonst Tabellenwert."""
    from . import gitter as GT
    d = GT._data()
    if el not in d["elemente"]:
        return {"kind": "literature"}
    f = d["elemente"][el]["formen"][0]
    a = GT.lattice_param(el, f, 20.0)["a"]
    eq, tpl = {"krz": (r"r = \frac{\sqrt{3}}{4}\,a_{20}", r"r = \frac{\sqrt{3}}{4} \cdot # = #"),
               "kfz": (r"r = \frac{\sqrt{2}}{4}\,a_{20}", r"r = \frac{\sqrt{2}}{4} \cdot # = #")
               }.get(f["gitter"], (r"r = \frac{a_{20}}{2}", r"r = \frac{#}{2} = #"))
    return {"eq": eq, "eqn": c.f(tpl, (a, 4), (r, 3))}


def _second_info(c: Cat, res: dict, z: dict, pct: float) -> dict:
    """Anteil der zweiten Phase: Hebelgesetz im Diagramm; lag der Punkt am Rand des Diagramms, die Ergänzung zur Matrix."""
    ph = res.get("phase") or {}
    oth = next((p for p in ph.get("phases") or [] if p.get("label") != z.get("label")), None)
    if oth is None:
        return {"eq": r"f = 100\,f_2", "eqn": c.f(r"f = 100 \cdot # = #", (z["frac"], 4), (pct, 1))}
    sol = next((s for s in res.get("solutes") or [] if s.get("el") == (ph.get("diagram") or {}).get("solute")), None)
    xm, xz = oth.get("x_wt"), z.get("x_wt")
    if sol and xm is not None and xz is not None and xz != xm and abs((sol["w_tot"] - xm) / (xz - xm) - z["frac"]) < 1e-6:
        return {"eq": r"f = 100\,\frac{x_0 - x_m}{x_p - x_m}",
                "eqn": c.f(r"f = 100\,\frac{# - #}{# - #} = #", (sol["w_tot"], 3), (xm, 3), (xz, 3), (xm, 3), (pct, 1))}
    return {"eq": r"f = 100 - f_m", "eqn": c.f(r"f = 100 - # = #", (100 * oth["frac"], 1), (pct, 1))}


def _gitter(c: Cat, res: dict, req: dict) -> None:
    from . import gitter as GT
    lt, T, Tm = res["lattice"], res["T"], res["Tm"]
    g = (res.get("phase") or {}).get("gitter_id")
    T_K = T + 273.15
    c.use("gitter")
    c.add("T", c.t("Temperatur", "Temperature"), T, 0, "°C", sym="T", kind="input")
    c.add("Tm", c.t("Schmelztemperatur", "Melting temperature"), Tm, 0, "°C", sym="T_m", kind="literature")
    if not res["liquid"]:
        a_eq = {"alpha": r"a(T) = a(T_0)\,[1 + \alpha\,(T - T_0)]",
                "interp": r"a(T) = a_1 + (a_2 - a_1)\,\frac{T - T_1}{T_2 - T_1}"}.get(lt.get("how"), "")
        cc = lt.get("calc") or {}
        a_eqn = (c.f(r"a(T) = #\,[1 + # \cdot (# - #)] = #", (cc.get("a0"), 5), _v(lt.get("alpha")), (T, 1), (cc.get("T0"), 1), (lt["a"], 5))
                 if lt.get("how") == "alpha" else
                 c.f(r"a(T) = # + (# - #)\,\frac{# - #}{# - #} = #", (cc.get("a1"), 5), (cc.get("a2"), 5), (cc.get("a1"), 5), (T, 1),
                     (cc.get("T1"), 1), (cc.get("T2"), 1), (cc.get("T1"), 1), (lt["a"], 5)))
        c.say("a", "a", a_eq, a_eqn, num=lt["a"], unit="Å")
        if lt.get("c"):
            c.say("c", "c", r"c = c_0\,\frac{a}{a_0}",
                  c.f(r"c = # \cdot \frac{#}{#} = #", (cc.get("c_ref"), 5), (lt["a"], 5), (cc.get("a_ref"), 5), (lt["c"], 5)),
                  num=lt["c"], unit="Å")
        tpl = {"krz": (r"d_1 = \frac{\sqrt{3}}{2}\,a", r"d_1 = \frac{\sqrt{3}}{2} \cdot # = #"),
               "kfz": (r"d_1 = \frac{a}{\sqrt{2}}", r"d_1 = \frac{#}{\sqrt{2}} = #"),
               "hdp": (r"d_1 = a", r"d_1 = # = #")}.get(g)
        if tpl:
            c.say("d1", "d_1", tpl[0], c.f(tpl[1], (lt["a"], 4), (lt["dnn"], 3)), num=lt["dnn"], unit="Å")
        c.add("alpha", c.t("Ausdehnungskoeffizient", "Expansion coefficient"),
              lt["alpha"] * 1e6 if lt.get("alpha") is not None else None, 2, "10⁻⁶/K", sym=r"\alpha", kind="literature")
        c.add("rHost", c.t("Atomradius des Grundelements", "Atomic radius of the host"), lt.get("r_host"), 3, "Å", sym="r", **_radius_info(c, res["host"], lt.get("r_host")))
    hom = (T + 273.15) / (Tm + 273.15)
    c.say("TTm", "T/T_m", r"\frac{T}{T_m} = \frac{T_C + 273.15}{T_{m,C} + 273.15}",
          c.f(r"\frac{T}{T_m} = \frac{# + 273.15}{# + 273.15} = #", (T, 0), (Tm, 0), (hom, 3)), num=hom)
    c.say("N", "N", num=res["count"], kind="count")
    vac = res.get("vac") or {}
    if vac.get("Hv"):
        c.use("leerstellen")
        c.say("cv", "c_v", r"c_v = \exp(S_v/k)\,\exp\left(-\frac{H_v}{k T}\right)",
              c.f(r"c_v = \exp(#)\,\exp\left(-\frac{#}{# \cdot #}\right) = #", (vac["Sv"], 2), (vac["Hv"], 2), (GT.K_EV, 8),
                  (T_K, 2), (vac["c"], 3)), num=vac["c"])
        c.add("Hv", c.t("Bildungsenthalpie der Leerstelle", "Vacancy formation enthalpy"), vac["Hv"], 2, "eV", sym="H_v", kind="literature")
        c.add("Sv", c.t("Bildungsentropie der Leerstelle (in k)", "Vacancy formation entropy (in k)"), vac["Sv"], 2, sym="S_v/k", kind="literature")
        c.add("vacSites", c.t("Gitterplätze für Leerstellen", "Lattice sites for vacancies"), vac.get("sites"), 0, sym="N_S", kind="count")
        c.add("vacExp", c.t("Leerstellen erwartet", "Vacancies expected"), vac.get("expected"), 3, sym="N_v",
              eq=r"N_v = c_v\,N_S", eqn=c.f(r"N_v = # \cdot # = #", (vac["c"], 3), (vac.get("sites"), 0), (vac.get("expected"), 3)))
        c.add("vacShown", c.t("Leerstellen gezeigt", "Vacancies shown"), vac.get("placed"), 0, sym=r"N_{v,\mathrm{s}}", kind="count")
    if res.get("sigma"):
        c.use("schwingung")
        c.say("u", r"\sqrt{\langle u_x^2\rangle}",
              r"\sqrt{\langle u_x^2\rangle} = \sqrt{\frac{3\hbar^2}{m k \theta_D}\left[\frac{\Phi(x)}{x} + \frac{1}{4}\right]},\quad x = \frac{\theta_D}{T}",
              num=res["sigma"], unit="Å", eqn=c.f(r"x = \frac{#}{#} = #,\quad m = #,\quad \sqrt{\langle u_x^2\rangle} = \sqrt{#} = #", (res["theta_D"], 0), (T_K, 2),
                      (res["theta_D"] / T_K, 3), (GT.mass(res["host"]), 3), _v(res.get("u2")), (res["sigma"], 4)))
        c.add("thetaD", c.t("Debye-Temperatur", "Debye temperature"), res.get("theta_D"), 0, "K", sym=r"\theta_D", kind="literature")
    c.use("fremd")
    for i, x in enumerate((res.get("solutes") or [])[:MAX_ITEMS], 1):
        el = x["el"]
        c.add(f"sol{i}-c", f"{el}: " + c.t("Gehalt", "content"), x.get("c"), 3, c.t("Gew.-%", "wt%") if x.get("einheit") != "at" else c.t("At.-%", "at%"), sym="c", kind="input")
        c.add(f"sol{i}-misfit", f"{el}: " + c.t("Radienunterschied", "radius misfit"),
              100 * x["misfit"] if x.get("misfit") is not None else None, 1, "%", sym=r"\Delta r/r",
              eq=r"\frac{\Delta r}{r} = 100\,\frac{r_s - r_h}{r_h}", eqn=c.f(r"\frac{\Delta r}{r} = 100\,\frac{# - #}{#} = #", (x.get("r"), 4), (lt.get("r_host"), 4), (lt.get("r_host"), 4),
                      (100 * x["misfit"], 1)) if x.get("misfit") is not None else "")
        inter = x.get("site") != "sub"
        c.add(f"sol{i}-exp", f"{el}: " + c.t("erwartete Atome", "expected atoms"), x.get("expected"), 1, sym="N",
              eq=r"N = \frac{x_m}{1 - x_m}\,N_S" if inter else r"N = x_m\,N_S", eqn=(c.f(r"N = \frac{#}{1 - #} \cdot # = #", _v(x.get("x_m")), _v(x.get("x_m")), (x.get("n_sites"), 0), (x.get("expected"), 1))
                   if inter else c.f(r"N = # \cdot # = #", _v(x.get("x_m")), (x.get("n_sites"), 0), (x.get("expected"), 1))))
        c.add(f"sol{i}-placed", f"{el}: " + c.t("gezeigte Atome", "atoms shown"), x.get("placed"), 0, sym="N", kind="count")
    c.use("zweite")
    for i, z in enumerate((res.get("second") or [])[:MAX_ITEMS], 1):
        c.add(f"sec{i}-f", f"{z.get('name')}: " + c.t("Anteil", "fraction"),
              100 * z["frac"] if z.get("frac") is not None else None, 1, "%", sym="f", **(_second_info(c, res, z, 100 * z["frac"]) if z.get("frac") is not None else {}))
    d = res.get("disl") or {}
    if d:
        c.use("fehler")
        tpl = {"kfz": r"b = \frac{a}{\sqrt{2}}", "krz": r"b = \frac{\sqrt{3}}{2}\,a", "hdp": r"b = a"}.get(g, "")
        tpl_n = {"kfz": r"b = \frac{#}{\sqrt{2}} = #", "krz": r"b = \frac{\sqrt{3}}{2} \cdot # = #", "hdp": r"b = # = #"}.get(g)
        c.add("dislB", c.t("Burgers-Vektor", "Burgers vector"), d.get("b"), 3, "Å", sym="b", eq=tpl, eqn=c.f(tpl_n, (lt["a"], 4), (d.get("b"), 3)) if tpl_n else "")
        c.add("dislNu", c.t("Querkontraktionszahl", "Poisson's ratio"), d.get("nu"), 2, sym=r"\nu", kind="literature" if (GT._pure().get(res["host"]) or {}).get("nu") else "input")


# ----------------------------------------------------------------------------- XRD
_EQ_PV = (r"y = h\left[\frac{\eta}{1 + u^2} + (1 - \eta)\,e^{-\ln 2\,u^2}\right],\quad "
          r"u = \frac{2\theta - 2\theta_0}{w/2}")
_EQ_COV = r"A = 100\,\frac{\sum I_{\mathrm{ref,match}}}{\sum I_{\mathrm{ref}}}"
_EQ_EXPL = r"E = 100\,\frac{\sum A_{\mathrm{obs,match}}}{\sum A_{\mathrm{obs}}}"
_EQ_REFINE = r"\frac{1}{d^2} = \sum_j A_j\,X_j(hkl),\quad a_j = A_j^{-1/2}"


def _score_eqn(c: Cat, m: dict, tol: float) -> str:
    """Güte aus Abdeckung und mittlerer Lageabweichung der zugeordneten Linien (xrd.match_phase)."""
    err = [abs(q["dtth"]) for q in m.get("pairs") or []]
    pos = 1 - (sum(err) / len(err) / tol if err else 1)
    return c.f(r"G = # \cdot (0.5 + 0.5 \cdot #) = #", (100 * m["coverage"], 2), (pos, 4), (m["score"], 2))


def _cov_eqn(c: Cat, m: dict) -> str:
    if not m.get("sum_ref"):
        return c.f("A = #", (100 * m.get("coverage", 0), 1))
    return c.f(r"A = 100\,\frac{#}{#} = #", _v(sum(q["I_ref"] for q in m["pairs"])), _v(m["sum_ref"]), (100 * m["coverage"], 1))


def _expl_eqn(c: Cat, m: dict) -> str:
    if not m.get("sum_obs"):
        return c.f("E = #", (100 * m.get("explained", 0), 1))
    return c.f(r"E = 100\,\frac{#}{#} = #", _v(m["sum_obs_match"]), _v(m["sum_obs"]), (100 * m["explained"], 1))


def _shift_info(c: Cat, o: dict, s: float) -> dict:
    """Gemeinsame Verschiebung: Suche über ±2 tol; ohne Suche ist sie die Vorgabe 0."""
    if not o.get("shift"):
        return {"kind": "input"}
    return {"eq": r"\Delta 2\theta = \arg\max_{|s| \le 2\,\mathrm{tol}} G(s)",
            "eqn": c.f(r"\Delta 2\theta = \arg\max_{|s| \le #} G(s) = #", (2 * float(o["tol"]), 3), (s, 3))}


def _xrd(c: Cat, res: dict, req: dict) -> None:
    from . import xrd as XR
    from .bundle import slugify
    from .fit import linreg
    from .xrd import DEFAULTS, inst_fwhm
    o = {**DEFAULTS, **(req.get("opt") or {})}
    pk = res.get("peaks") or []
    lam, K = res["lam1"], float(o["K"])
    tol = float(o["tol"])
    lam_kind = "literature" if str(res.get("lam_src") or "").startswith("angenommen") or (
        not req.get("lam1") and (req.get("tube") or "file") != "file") else "input"
    h_max = max([p["height"] for p in pk] or [0])
    spec = o.get("inst_U") and {"U": o.get("inst_U"), "V": o.get("inst_V"), "W": o.get("inst_W")} or o["inst_fwhm"]
    c.use("messung")
    c.say("n", "n", num=len(pk), kind="count")
    c.say("lam", r"\lambda", num=lam, unit="Å", kind=lam_kind)
    if res.get("lam2"):
        c.add("lam2", c.t("Wellenlänge Kα2", "Wavelength Kα2"), res["lam2"], 5, "Å", sym=r"\lambda_2", kind=lam_kind)
        c.add("ratio", c.t("Intensitätsverhältnis Kα2/Kα1", "Intensity ratio Kα2/Kα1"), res.get("ratio"), 3, sym="R", kind=lam_kind)
    c.add("K", c.t("Scherrer-Konstante", "Scherrer constant"), K, 2, sym="K", kind="input")
    hk = {q["peak"]: q["hkl"] for q in (res.get("ref_match") or {}).get("pairs", [])}
    inst = float(o.get("inst_fwhm") or 0) > 0 or bool(o.get("inst_U"))
    eq_b = (r"\beta_s = \beta - \beta_{\mathrm{inst}}" if o["correction"] == "linear" else
            r"\beta_s = \sqrt{\beta^2 - \beta_{\mathrm{inst}}^2}") if inst else r"\beta_s = \beta"
    eq_d = r"D = \frac{K\lambda}{\beta_s\cos\theta}"
    c.use("reflexe")
    for i, p in enumerate(pk[:MAX_ITEMS]):
        no = i + 1
        name = c.t(f"Reflex {no}", f"Peak {no}") + (f" ({hk[i]})" if i in hk else "")
        if p.get("fitted"):
            info_t = {"eq": _EQ_PV, "eqn": c.f(r"h = #,\quad w = #,\quad \eta = #,\quad 2\theta_0 = #", _v(p["height"]), (p["fwhm"], 3),
                                               (p["eta"], 3), (p["tth"], 3))}
            info_w = {"eq": _EQ_PV, "eqn": c.f(r"h = #,\quad 2\theta_0 = #,\quad \eta = #,\quad w = #", _v(p["height"]), (p["tth"], 3),
                                               (p["eta"], 3), (p["fwhm"], 3))}
        else:                                         # Lage des Maximums und Schätzung der Breite ohne Anpassung
            info_t = {"kind": "measured"}
            info_w = {"eq": r"w = \max(2\theta_r - 2\theta_l,\,3\Delta)",
                      "eqn": c.f(r"w = \max(2\theta_r - 2\theta_l,\,3 \cdot #) = #", _v(res.get("step")), (p.get("fwhm"), 3))}
        c.add(f"p{no}-tth", name + ": 2θ", p["tth"], 3, "°", sym=r"2\theta", **info_t)
        c.add(f"p{no}-d", name + ": d", p["d"], 4, "Å", sym="d", eq=r"d = \frac{\lambda}{2\sin\theta}",
              eqn=c.f(r"d = \frac{#}{2\sin(#^\circ)} = #", (lam, 5), (p["tth"] / 2, 3), (p["d"], 4)))
        c.add(f"p{no}-fwhm", name + ": FWHM", p.get("fwhm"), 3, "°", sym=r"\beta", **info_w)
        c.add(f"p{no}-I", name + c.t(": relative Intensität", ": relative intensity"), p["Irel"], 1, "%", sym=r"I_{\mathrm{rel}}",
              eq=r"I_{\mathrm{rel}} = 100\,\frac{h}{h_{\max}}", eqn=c.f(r"I_{\mathrm{rel}} = 100\,\frac{#}{#} = #", _v(p["height"]), _v(h_max), (p["Irel"], 1)))
        bs = p.get("b_sample")
        if bs is not None and (inst or o.get("breadth") != "fwhm"):
            b_in = p["fwhm"] if o["breadth"] == "fwhm" else p["beta"]
            b_i = float(inst_fwhm([p["tth"]], spec)[0])
            eqn_b = (c.f(r"\beta_s = # = #", (b_in, 4), (bs, 3)) if not inst else
                     c.f(r"\beta_s = # - # = #", (b_in, 4), (b_i, 4), (bs, 3)) if o["correction"] == "linear" else
                     c.f(r"\beta_s = \sqrt{#^2 - #^2} = #", (b_in, 4), (b_i, 4), (bs, 3)))
            c.add(f"p{no}-bs", name + c.t(": Probenbreite", ": sample breadth"), bs, 3, "°", sym=r"\beta_s", eq=eq_b, eqn=eqn_b)
        if p.get("D_nm") is not None:
            c.add(f"p{no}-D", name + ": D", p["D_nm"], 1, "nm", sym="D", eq=eq_d,
                  eqn=c.f(r"D = \frac{# \cdot #}{# \cdot \cos(#^\circ)} \cdot 0.1 = #", (K, 2), (lam, 5),
                          (math.radians(bs), 5), (p["tth"] / 2, 3), (p["D_nm"], 1)))
    ds = [p["D_nm"] for p in pk if _num(p.get("D_nm")) is not None]
    if ds:
        c.use("scherrer")
        mean = sum(ds) / len(ds)
        c.add("Dmean", c.t("Mittlere Kristallitgrösse (Scherrer)", "Mean crystallite size (Scherrer)"), mean, 1, "nm",
              sym=r"\bar D", eq=r"\bar D = \frac{1}{n}\sum_i D_i", eqn=c.f(r"\bar D = \frac{1}{#}\sum_i D_i = #", (len(ds), 0), (mean, 1)))
        if len(ds) > 1:
            sd = math.sqrt(sum((v - mean) ** 2 for v in ds) / (len(ds) - 1))
            c.add("Dsd", c.t("Standardabweichung der Kristallitgrösse", "Standard deviation of the crystallite size"), sd, 1, "nm",
                  sym="s_D", eq=r"s_D = \sqrt{\frac{1}{n-1}\sum_i (D_i - \bar D)^2}", eqn=c.f(r"s_D = \sqrt{\frac{#}{# - 1}} = #", _v(sum((v - mean) ** 2 for v in ds)), (len(ds), 0), (sd, 1)))
        c.add("Dmin", c.t("Kleinste Kristallitgrösse", "Smallest crystallite size"), min(ds), 1, "nm", sym=r"D_{\min}", eq=r"D_{\min} = \min_i D_i", eqn=c.f(r"D_{\min} = \min_{i \le #} D_i = #", (len(ds), 0), (min(ds), 1)))
        c.add("Dmax", c.t("Grösste Kristallitgrösse", "Largest crystallite size"), max(ds), 1, "nm", sym=r"D_{\max}", eq=r"D_{\max} = \max_i D_i", eqn=c.f(r"D_{\max} = \max_{i \le #} D_i = #", (len(ds), 0), (max(ds), 1)))
    c.use("verlauf")                                  # die Reflexe stehen nach steigendem 2θ
    _series(c, "fwhmSer", [p.get("fwhm") for p in pk], ("FWHM über 2θ", "FWHM over 2θ"), "w", "°", 3)
    _series(c, "DSer", [p.get("D_nm") for p in pk], ("Kristallitgrösse über 2θ", "Crystallite size over 2θ"), "D", "nm", 1)
    wh = res.get("wh")
    if wh:
        c.use("wh")
        line = r"\beta\cos\theta = c_0 + m\,(4\sin\theta)"
        wf = linreg(wh["x"], wh["y"])
        wl = r"\beta\cos\theta = # + # \cdot (4\sin\theta)"
        if wh.get("D_nm") is not None:
            c.say("whD", "D", r"D = \frac{K\lambda}{c_0}",
                  c.f(r"D = \frac{# \cdot #}{#} \cdot 0.1 = #", (wh["K"], 2), (wh["lam"], 5), (wh["intercept"], 5), (wh["D_nm"], 1)),
                  num=wh["D_nm"], unit="nm")
        c.say("whStrain", r"\varepsilon", r"\varepsilon = 100\,m,\quad " + line,
              c.f(r"\varepsilon = 100 \cdot # = #", (wh["strain"], 6), (wh["strain"] * 100, 4)), num=wh["strain"] * 100, unit="%")
        c.add("whInt", c.t("Achsenabschnitt der Geraden", "Intercept of the line"), wh["intercept"] * 1e3, 3, "mrad", sym="c_0", eq=line, eqn=c.f(wl + r",\quad n = #,\quad c_0 = 10^3 \cdot # = #", _v(wf["a"]), _v(wf["b"]), (wf["n"], 0), _v(wh["intercept"]),
                      (wh["intercept"] * 1e3, 3)))
        c.add("whSlope", c.t("Steigung der Geraden", "Slope of the line"), wh["strain"] * 1e3, 3, "mrad", sym="m", eq=line, eqn=c.f(wl + r",\quad n = #,\quad m = 10^3 \cdot # = #", _v(wf["a"]), _v(wf["b"]), (wf["n"], 0), _v(wh["strain"]),
                      (wh["strain"] * 1e3, 3)))
        c.add("whR2", "R² (Williamson-Hall)", wh.get("r2"), 4, sym="R^2", eq=_R2, eqn=_r2n(c, wh["x"], wh["y"], wf["a"], wf["b"], wh.get("r2")))
        c.add("whN", c.t("Reflexe in der Geraden", "Peaks in the line"), wh.get("n"), 0, sym="n", kind="count")
        if wh.get("s_D") is not None:
            c.add("whsD", c.t("Standardfehler von D", "Standard error of D"), wh["s_D"], 2, "nm", sym="s_D",
                  eq=r"s_D = \frac{K\lambda}{c_0^2}\,s_{c_0}", eqn=c.f(r"s_D = \frac{# \cdot #}{#^2} \cdot # \cdot 0.1 = #", (wh["K"], 2), (wh["lam"], 5), _v(wh["intercept"]), _v(wf.get("sa")),
                      (wh["s_D"], 2)))
        if wh.get("s_strain") is not None:
            c.add("whsEps", c.t("Standardfehler der Mikrodehnung", "Standard error of the microstrain"), wh["s_strain"] * 100, 4, "%",
                  sym=r"s_\varepsilon", eq=r"s_\varepsilon = 100\,\frac{s}{\sqrt{S_{xx}}}", eqn=_se_b(c, wf, r"s_\varepsilon", wh["s_strain"] * 100, 4, r"100 \cdot "))
    cr = res.get("cubic_refined")
    if cr and res.get("cubic"):
        c.use("gp")
        c.say("aCubic", "a", r"\frac{1}{d^2} = \frac{h^2 + k^2 + l^2}{a^2}", num=cr["a"], unit="Å", eqn=c.f(r"\frac{1}{a^2} = #,\quad n = #,\quad a = #", _v((cr.get("coef") or {}).get("a")), (cr.get("n"), 0), (cr["a"], 5)))
        if cr.get("s_a") is not None:
            c.add("aCubicS", c.t("Standardfehler von a", "Standard error of a"), cr["s_a"], 5, "Å", sym="s_a", eq=r"s_a = \frac{a}{2A}\,s_A,\quad A = \frac{1}{a^2}",
                  eqn=c.f(r"s_a = \frac{#}{2 \cdot #} \cdot # = #", (cr["a"], 5), _v((cr.get("coef") or {}).get("a")),
                          _v((cr.get("s_coef") or {}).get("a")), (cr["s_a"], 5)))
        c.add("aCubicN", c.t("Reflexe in der Verfeinerung", "Peaks in the refinement"), cr.get("n"), 0, sym="n", kind="count")
        nr = cr.get("nr")
        if nr:
            c.use("nr")
            line = r"a = a_0 + m\,f(\theta),\quad f(\theta) = \frac{1}{2}\left(\frac{\cos^2\theta}{\sin\theta} + \frac{\cos^2\theta}{\theta}\right)"
            nf = linreg(nr["x"], nr["y"])
            nl = r"a = # + # \cdot f(\theta)"
            c.say("aNR", "a_0", line, num=nr["a0"], unit="Å", eqn=_fit_eqn(c, nl, nf["a"], nf["b"], nf["n"], "a_0", nr["a0"], 5))
            c.add("nrSlope", c.t("Steigung der Geraden", "Slope of the line"), nr["slope"], 5, "Å", sym="m", eq=line, eqn=_fit_eqn(c, nl, nf["a"], nf["b"], nf["n"], "m", nr["slope"], 5))
            c.add("nrR2", "R² (Nelson-Riley)", nr.get("r2"), 4, sym="R^2", eq=_R2, eqn=_r2n(c, nr["x"], nr["y"], nf["a"], nf["b"], nr.get("r2")))
            c.add("nrN", c.t("Reflexe in der Geraden", "Peaks in the line"), len(nr.get("x") or []), 0, sym="n", kind="count")
            if nr.get("s_a0") is not None:
                c.add("nrS", c.t("Standardfehler von a0", "Standard error of a0"), nr["s_a0"], 5, "Å", sym="s_{a_0}", eq=_EQ_SE_A.replace("s_a", "s_{a_0}"), eqn=_se_a(c, nf, "s_{a_0}", nr["s_a0"], 5))
    rm = res.get("ref_match")
    if rm:
        c.use("match")
        c.say("refScore", "G", _EQ_SCORE, num=rm["score"], eqn=_score_eqn(c, rm, tol))
        c.add("refCov", c.t("Abdeckung der Referenzintensität", "Coverage of the reference intensity"), 100 * rm.get("coverage", 0), 1, "%",
              sym="A", eq=_EQ_COV, eqn=_cov_eqn(c, rm))
        c.add("refExpl", c.t("Erklärter Anteil der Messintensität", "Explained share of the measured intensity"),
              100 * rm.get("explained", 0), 1, "%", sym="E", eq=_EQ_EXPL, eqn=_expl_eqn(c, rm))
        c.add("refShift", c.t("Gemeinsame Verschiebung", "Common shift"), round(rm.get("shift") or 0.0, 9) + 0.0, 3, "°",
              sym=r"\Delta 2\theta", **_shift_info(c, o, round(rm.get("shift") or 0.0, 9) + 0.0))                  # das Raster der Suche hinterlässt sonst Rundungsrauschen
        c.add("refPairs", c.t("Zugeordnete Linien", "Matched lines"), len(rm.get("pairs") or []), 0, sym="n", kind="count")
        c.add("refNref", c.t("Linien der Vergleichsphase", "Lines of the reference phase"), rm.get("n_ref"), 0, sym=r"n_{\mathrm{ref}}", kind="count")
    rr = res.get("ref_refined") or {}
    if rr and not rr.get("error"):
        c.use("match")
        for k in ("a", "b", "c"):
            c.add(f"ref-{k}", c.t(f"Gitterparameter {k} (Vergleichsphase)", f"Lattice parameter {k} (reference phase)"), rr.get(k), 4, "Å", sym=k, eq=_EQ_REFINE, eqn=c.f(rf"n = #,\quad {k} = \left(#\right)^{{-1/2}} = #", (rr.get("n"), 0), _v((rr.get("coef") or {}).get(k)), (rr.get(k), 4)))
    c.use("suche")
    for i, r in enumerate((res.get("search") or [])[:8], 1):
        nm = f"{i}. {r.get('name') or r['id']}"
        c.add(f"s{i}-score", nm + c.t(": Güte", ": score"), r["score"], 1, sym="G", eq=_EQ_SCORE, eqn=_score_eqn(c, r, tol))
        c.add(f"s{i}-cov", nm + c.t(": Abdeckung", ": coverage"), 100 * r["coverage"], 0, "%", sym="A", eq=_EQ_COV, eqn=_cov_eqn(c, r))
        c.add(f"s{i}-expl", nm + c.t(": erklärt", ": explained"), 100 * r["explained"], 0, "%", sym="E", eq=_EQ_EXPL, eqn=_expl_eqn(c, r))
        c.add(f"s{i}-shift", nm + ": Δ2θ", round(r["shift"], 9) + 0.0, 3, "°", sym=r"\Delta 2\theta", **_shift_info(c, o, round(r["shift"], 9) + 0.0))
    q = res.get("quant") or {}
    if q.get("rows"):
        c.use("quant")
        sum_s = sum(r["S"] for r in q["rows"])
        sum_w = sum(r["S"] * r["rho"] for r in q["rows"])
        for i, r in enumerate(q["rows"][:MAX_ITEMS], 1):
            nm = r.get("name") or r["id"]
            c.say(f"mass-{slugify(r['name'], 16)}", "w", r"w_i = 100\,\frac{S_i\,\rho_i}{\sum_j S_j\,\rho_j}", num=100 * r["mass"], unit="%", eqn=c.f(r"w_i = 100\,\frac{# \cdot #}{#} = #", _v(r["S"]), (r["rho"], 3), _v(sum_w), (100 * r["mass"], 1)))
            c.add(f"q{i}-vol", c.t(f"Volumenanteil {nm}", f"Volume fraction {nm}"), 100 * r["vol"], 1, "%", sym="v",
                  eq=r"v_i = 100\,\frac{S_i}{\sum_j S_j}", eqn=c.f(r"v_i = 100\,\frac{#}{#} = #", _v(r["S"]), _v(sum_s), (100 * r["vol"], 1)))
            c.add(f"q{i}-n", c.t(f"Linien {nm}", f"Lines {nm}"), r.get("n"), 0, sym="n", kind="count")


# ----------------------------------------------------------------------------- Phasendiagramme
def _phasen(c: Cat, res: dict, req: dict) -> None:
    from . import phasediag as PD
    from .bundle import phase_keys
    computed = bool(res.get("computed"))
    model = res.get("model") or {}
    if computed:
        unit_x = c.t("Gew.-%", "wt%") if (req.get("unit") or "wt") == "wt" else c.t("At.-%", "at%")
    else:                                             # steht in der Achsenbeschriftung, z. B. "Kohlenstoff [Gew.-%]"
        m_x = re.search(r"\[([^\]]+)\]", (res.get("diagram") or {}).get("x_label") or "")
        unit_x = m_x.group(1) if m_x else ""
    by_mass = computed and (req.get("unit") or "wt") == "wt" and bool(model.get("MA"))
    lv = res.get("lever")
    if lv:
        c.use("punkt")
        c.add("T", c.t("Temperatur am Punkt", "Temperature at the point"), lv.get("T"), 1, "°C", sym="T", kind="input")
        c.add("x", c.t("Zusammensetzung am Punkt", "Composition at the point"), lv.get("x"), 3, unit_x, sym="x_0", kind="input")
    if lv and lv.get("phases"):
        c.use("hebel")
        phases = lv["phases"]
        keys, _ = phase_keys([ph["name"] for ph in phases])
        two = len(phases) == 2 and lv.get("tie") is not None
        x0 = lv["x"]
        if two:
            xl, xr = phases[0]["x"], phases[1]["x"]
        for i, (ph, k) in enumerate(zip(phases, keys)):
            eq, eqn = "", ""
            pct = 100 * ph["frac"]
            if two and by_mass:
                eq = (r"w_l = 100\,\frac{n_l M_l}{n_l M_l + n_r M_r},\quad n_l = \frac{x_r - x_0}{x_r - x_l},\quad "
                      r"M_j = x_j M_B + (1 - x_j) M_A" if i == 0 else r"w_r = 100 - w_l")
                x_m0, x_ml, x_mr = (float(PD.wt_to_x(model, v)) for v in (x0, xl, xr))    # Stoffmengenanteile
                n_l = (x_mr - x_m0) / (x_mr - x_ml)
                M_l, M_r = (v * model["MB"] + (1 - v) * model["MA"] for v in (x_ml, x_mr))
                eqn = (c.f(r"w_l = 100\,\frac{# \cdot #}{# \cdot # + # \cdot #} = #", (n_l, 4), (M_l, 3), (n_l, 4), (M_l, 3), (1 - n_l, 4),
                           (M_r, 3), (pct, 1)) if i == 0 else
                       c.f(r"w_r = 100 - # = #", (100 * phases[0]["frac"], 1), (pct, 1)))
            elif two and i == 0:
                eq = r"f_l = 100\,\frac{x_r - x_0}{x_r - x_l}"
                eqn = c.f(r"f_l = 100\,\frac{# - #}{# - #} = #", (xr, 3), (x0, 3), (xr, 3), (xl, 3), (pct, 1))
            elif two:
                eq = r"f_r = 100\,\frac{x_0 - x_l}{x_r - x_l}"
                eqn = c.f(r"f_r = 100\,\frac{# - #}{# - #} = #", (x0, 3), (xl, 3), (xr, 3), (xl, 3), (pct, 1))
            elif len(phases) == 1:
                eq, eqn = "f = 100", c.f("f = #", (pct, 1))
            c.say(f"frac-{k}", "f", eq, eqn, num=pct, unit="%")
            sym_x = "x_l" if two and i == 0 else "x_r" if two else "x"
            info_x = ({"kind": "input"} if not two else {"kind": "literature"} if not computed else
                      {"eq": r"\frac{\partial G_l}{\partial x}\bigg|_{x_l} = \frac{\partial G_r}{\partial x}\bigg|_{x_r} = "
                             r"\frac{G_r(x_r) - G_l(x_l)}{x_r - x_l}",
                       "eqn": c.f(rf"T = #,\quad {sym_x} = #", (lv["T"], 1), (ph["x"], 3))})
            c.add(f"ph{i + 1}-x", c.t(f"Zusammensetzung {ph['name']}", f"Composition {ph['name']}"), ph["x"], 3, unit_x,
                  sym=sym_x, **info_x)
    if computed:
        c.use("modell")
        for k, de, en, u, sym in (("TmA", "Schmelztemperatur A", "Melting temperature A", "°C", "T_{m,A}"),
                                  ("TmB", "Schmelztemperatur B", "Melting temperature B", "°C", "T_{m,B}"),
                                  ("HA", "Schmelzenthalpie A", "Enthalpy of melting A", "kJ/mol", r"\Delta H_A"),
                                  ("HB", "Schmelzenthalpie B", "Enthalpy of melting B", "kJ/mol", r"\Delta H_B"),
                                  ("omega_L", "Wechselwirkung Schmelze", "Interaction parameter, liquid", "kJ/mol", r"\Omega_L"),
                                  ("omega_S", "Wechselwirkung Mischkristall", "Interaction parameter, solid", "kJ/mol", r"\Omega_S")):
            c.add(k.replace("_", ""), c.t(de, en), model.get(k), 1, u, sym=sym, kind="input" if (req.get("model") or {}).get(k) not in (None, "") else "literature")
        return
    d = res.get("diagram") or {}
    invs = d.get("invariants") or []
    if req.get("x") not in (None, ""):
        x = float(req["x"])
        c.use("gefuege")
        for k, cst in enumerate((res.get("constituents") or [])[:MAX_ITEMS], 1):
            c.add(f"con{k}-T", c.t(f"Reaktion {cst['reaction']}: Temperatur", f"Reaction {cst['reaction']}: temperature"),
                  cst["T"], 0, "°C", sym="T", kind="literature")
            inv = next((v for v in invs if v.get("T") == cst["T"] and v.get("reaction") == cst["reaction"]), None)
            for j, pt in enumerate(cst["parts"], 1):
                eq, eqn = "", ""
                pct = 100 * pt["frac"]
                if inv:
                    xl, xe, xr = inv["x"]
                    if x <= xe:
                        eq = r"f_{\mathrm{prim}} = 100\,\frac{x_e - x}{x_e - x_l}" if j == 1 else r"f = 100 - f_{\mathrm{prim}}"
                        if j == 1:
                            eqn = c.f(r"f_{\mathrm{prim}} = 100\,\frac{# - #}{# - #} = #", (xe, 3), (x, 3), (xe, 3), (xl, 3), (pct, 1))
                        else:
                            eqn = c.f(r"f = 100 - # = #", (100 * cst["parts"][0]["frac"], 1), (pct, 1))
                    else:
                        eq = r"f_{\mathrm{prim}} = 100\,\frac{x - x_e}{x_r - x_e}" if j == 1 else r"f = 100 - f_{\mathrm{prim}}"
                        if j == 1:
                            eqn = c.f(r"f_{\mathrm{prim}} = 100\,\frac{# - #}{# - #} = #", (x, 3), (xe, 3), (xr, 3), (xe, 3), (pct, 1))
                        else:
                            eqn = c.f(r"f = 100 - # = #", (100 * cst["parts"][0]["frac"], 1), (pct, 1))
                c.add(f"con{k}-p{j}", f"{pt['name']} ({cst['reaction']})", pct, 1, "%", sym="f", eq=eq, eqn=eqn)
    co = res.get("cooling") or {}
    if co.get("events"):
        c.use("abkuehlung")
        c.add("nEv", c.t("Phasenwechsel beim Abkühlen", "Phase changes on cooling"), len(co["events"]), 0, sym="n", kind="count")
        for i, e in enumerate(co["events"][:MAX_ITEMS], 1):
            c.add(f"ev{i}-T", c.t(f"Phasenwechsel {i}: {e['from']} zu {e['to']}", f"Phase change {i}: {e['from']} to {e['to']}"),
                  e["T"], 1, "°C", sym="T", kind="literature")
    c.use("invariant")
    for i, v in enumerate(invs[:MAX_ITEMS], 1):
        rx = v.get("reaction") or str(i)
        c.add(f"inv{i}-T", c.t(f"Reaktion {rx}: Temperatur", f"Reaction {rx}: temperature"), v.get("T"), 0, "°C", sym="T", kind="literature")
        xs = v.get("x") or []
        if len(xs) == 3:
            c.add(f"inv{i}-x", c.t(f"Reaktion {rx}: Zusammensetzung", f"Reaction {rx}: composition"), xs[1], 3, unit_x, sym="x_e", kind="literature")


# ----------------------------------------------------------------------------- Stahl
def _stahl(c: Cat, res: dict, req: dict) -> None:
    co = res.get("comp") or {}

    def e(k):
        return (co.get(k, 0.0), 3)
    c.use("zusammensetzung")
    for k, v in co.items():
        if v:
            c.add(f"comp-{k}", c.t(f"Gehalt {k}", f"Content {k}"), v, 3, "%", sym=rf"\mathrm{{{k}}}", kind="input")
    c.use("ce")
    if res.get("CE") is not None:
        c.say("CE", r"\mathrm{CE}",
              r"\mathrm{CE} = \mathrm{C} + \frac{\mathrm{Mn}}{6} + \frac{\mathrm{Cr} + \mathrm{Mo} + \mathrm{V}}{5} + \frac{\mathrm{Ni} + \mathrm{Cu}}{15}",
              c.f(r"\mathrm{CE} = # + \frac{#}{6} + \frac{# + # + #}{5} + \frac{# + #}{15} = #", e("C"), e("Mn"), e("Cr"), e("Mo"), e("V"),
                  e("Ni"), e("Cu"), (res["CE"], 3)), num=res["CE"])
    if res.get("CET") is not None:
        c.say("CET", r"\mathrm{CET}",
              r"\mathrm{CET} = \mathrm{C} + \frac{\mathrm{Mn} + \mathrm{Mo}}{10} + \frac{\mathrm{Cr} + \mathrm{Cu}}{20} + \frac{\mathrm{Ni}}{40}",
              c.f(r"\mathrm{CET} = # + \frac{# + #}{10} + \frac{# + #}{20} + \frac{#}{40} = #", e("C"), e("Mn"), e("Mo"), e("Cr"), e("Cu"),
                  e("Ni"), (res["CET"], 3)), num=res["CET"])
    if res.get("Pcm") is not None:
        c.say("Pcm", r"P_{\mathrm{cm}}",
              r"P_{\mathrm{cm}} = \mathrm{C} + \frac{\mathrm{Si}}{30} + \frac{\mathrm{Mn} + \mathrm{Cu} + \mathrm{Cr}}{20} + \frac{\mathrm{Ni}}{60} + \frac{\mathrm{Mo}}{15} + \frac{\mathrm{V}}{10} + 5\,\mathrm{B}",
              c.f(r"P_{\mathrm{cm}} = # + \frac{#}{30} + \frac{# + # + #}{20} + \frac{#}{60} + \frac{#}{15} + \frac{#}{10} + 5 \cdot # = #",
                  e("C"), e("Si"), e("Mn"), e("Cu"), e("Cr"), e("Ni"), e("Mo"), e("V"), e("B"), (res["Pcm"], 3)), num=res["Pcm"])
    c.use("umwandlung")
    if res.get("Ms") is not None:
        c.say("Ms", "M_s", r"M_s = 539 - 423\,\mathrm{C} - 30.4\,\mathrm{Mn} - 17.7\,\mathrm{Ni} - 12.1\,\mathrm{Cr} - 7.5\,\mathrm{Mo}",
              c.f(r"M_s = 539 - 423 \cdot # - 30.4 \cdot # - 17.7 \cdot # - 12.1 \cdot # - 7.5 \cdot # = #", e("C"), e("Mn"), e("Ni"), e("Cr"),
                  e("Mo"), (res["Ms"], 1)), num=res["Ms"], unit="°C")
    if res.get("Ac1") is not None:
        c.say("Ac1", "A_{c1}",
              r"A_{c1} = 723 - 10.7\,\mathrm{Mn} - 16.9\,\mathrm{Ni} + 29.1\,\mathrm{Si} + 16.9\,\mathrm{Cr} + 290\,\mathrm{As} + 6.38\,\mathrm{W}",
              c.f(r"A_{c1} = 723 - 10.7 \cdot # - 16.9 \cdot # + 29.1 \cdot # + 16.9 \cdot # + 290 \cdot # + 6.38 \cdot # = #", e("Mn"), e("Ni"),
                  e("Si"), e("Cr"), e("As"), e("W"), (res["Ac1"], 1)), num=res["Ac1"], unit="°C")
    if res.get("Ac3") is not None:
        c.say("Ac3", "A_{c3}",
              r"A_{c3} = 910 - 203\sqrt{\mathrm{C}} - 15.2\,\mathrm{Ni} + 44.7\,\mathrm{Si} + 104\,\mathrm{V} + 31.5\,\mathrm{Mo} + 13.1\,\mathrm{W}",
              c.f(r"A_{c3} = 910 - 203\sqrt{#} - 15.2 \cdot # + 44.7 \cdot # + 104 \cdot # + 31.5 \cdot # + 13.1 \cdot # = #", e("C"), e("Ni"),
                  e("Si"), e("V"), e("Mo"), e("W"), (res["Ac3"], 1)), num=res["Ac3"], unit="°C")
    ph = res.get("preheat")
    if ph:
        c.use("vorwaermen")
        c.say("Tp", "T_p", r"T_p = 697\,\mathrm{CET} + 160\tanh\frac{d}{35} + 62\,H_D^{0.35} + (53\,\mathrm{CET} - 32)\,Q - 328",
              c.f(r"T_p = 697 \cdot # + 160\tanh\frac{#}{35} + 62 \cdot #^{0.35} + (53 \cdot # - 32) \cdot # - 328 = #", (res["CET"], 3),
                  (ph["d"], 1), (ph["HD"], 1), (res["CET"], 3), (ph["Q"], 2), (ph["Tp"], 1)), num=ph["Tp"], unit="°C")
        c.add("d", c.t("Blechdicke", "Plate thickness"), ph["d"], 1, "mm", sym="d", kind="input")
        c.add("HD", c.t("Wasserstoffgehalt", "Hydrogen content"), ph["HD"], 1, "ml/100 g", sym="H_D", kind="input")
        c.add("Qw", c.t("Wärmeeinbringung", "Heat input"), ph["Q"], 2, "kJ/mm", sym="Q", kind="input")
    hj = res.get("hj")
    if hj:
        c.use("anlassen")
        c.say("HJ", "P", r"P = T\,(C + \lg t)",
              c.f(r"P = (# + 273.15)\,(# + \lg #) = #", (hj["T_C"], 1), (hj["C"], 1), (hj["t_h"], 3), (hj["P"], 0)), num=hj["P"])
        c.add("HJ-C", c.t("Konstante C", "Constant C"), hj["C"], 1, sym="C", kind="input")
        c.add("HJ-T1", c.t("Anlasstemperatur", "Tempering temperature"), hj["T_C"], 1, "°C", sym="T_1", kind="input")
        c.add("HJ-t1", c.t("Anlasszeit", "Tempering time"), hj["t_h"], 3, "h", sym="t_1", kind="input")
        eq = hj.get("equiv")
        if eq:
            c.add("HJ-T2", c.t("Gleichwertige Temperatur", "Equivalent temperature"), eq["T2_C"], 1, "°C", sym="T_2", kind="input")
            c.add("HJ-t2", c.t("Gleichwertige Zeit", "Equivalent time"), eq["t2_h"], 3, "h", sym="t_2",
                  eq=r"t_2 = 10^{P/T_2 - C}",
                  eqn=c.f(r"t_2 = 10^{#/(# + 273.15) - #} = #", (eq["P"], 0), (eq["T2_C"], 1), (eq["C"], 1), (eq["t2_h"], 3)))
    cb = res.get("carb")
    if cb:
        c.use("aufkohlen")
        t_s = cb["t_h"] * 3600
        eq_x = r"x = 2\sqrt{D t}\;\mathrm{erf}^{-1}\left(\frac{c_s - c_x}{c_s - c_0}\right)"
        if cb.get("depth_mm") is not None:
            c.say("caseDepth", "x", eq_x, num=cb["depth_mm"], unit="mm", eqn=c.f(r"x = 2\sqrt{# \cdot #}\;\mathrm{erf}^{-1}\left(\frac{# - #}{# - #}\right) \cdot 10^3 = #", (cb["D"], 3), (t_s, 0), (cb["cs"], 2),
                          (cb["c_limit"], 2), (cb["cs"], 2), (cb["c0"], 2), (cb["depth_mm"], 3)))
        c.add("carbD", c.t("Diffusionskoeffizient D", "Diffusion coefficient D"), cb.get("D"), 3, "m²/s", sym="D",
              eq=r"D = D_0\exp\left(-\frac{Q}{R T}\right)",
              eqn=c.f(r"D = # \cdot \exp\left(-\frac{# \cdot 10^3}{8.314 \cdot #}\right) = #", (cb["D0"], 3), (cb["Q_kJ"], 1),
                      (cb["T_C"] + 273.15, 2), (cb["D"], 3)))
        c.add("carbD0", c.t("Vorfaktor D0", "Pre-exponential factor D0"), cb.get("D0"), 3, "m²/s", sym="D_0", kind="literature" if cb.get("src") else "input")
        c.add("carbQ", c.t("Aktivierungsenergie Q", "Activation energy Q"), cb.get("Q_kJ"), 1, "kJ/mol", sym="Q", kind="literature" if cb.get("src") else "input")
        c.add("carbT", c.t("Aufkohltemperatur", "Carburising temperature"), cb.get("T_C"), 0, "°C", sym="T", kind="input")
        c.add("carbt", c.t("Aufkohlzeit", "Carburising time"), cb.get("t_h"), 2, "h", sym="t", kind="input")
        c.add("cs", c.t("Randgehalt", "Surface content"), cb.get("cs"), 2, "%", sym="c_s", kind="input")
        c.add("c0", c.t("Kerngehalt", "Core content"), cb.get("c0"), 2, "%", sym="c_0", kind="input")
        c.add("cLim", c.t("Grenzgehalt", "Limit content"), cb.get("c_limit"), 2, "%", sym="c_x", kind="input")
        c.add("carbL", c.t("Diffusionslänge", "Diffusion length"), 2e3 * math.sqrt(cb["D"] * t_s), 3, "mm", sym="L",
              eq=r"L = 2\sqrt{D t}", eqn=c.f(r"L = 2\sqrt{# \cdot #} \cdot 10^3 = #", (cb["D"], 3), (t_s, 0), (2e3 * math.sqrt(cb["D"] * t_s), 3)))
        ys, xs = cb.get("c") or [], cb.get("x_mm") or []
        if len(ys) >= 2 and xs[-1] > xs[0]:                  # Profil von der Oberfläche nach innen
            dc = ys[-1] - ys[0]
            span = xs[-1] - xs[0]
            c.add("cEnd", c.t("Gehalt am Ende des Profils", "Content at the end of the profile"), ys[-1], 3, "%", sym="c_n", eq=r"c(x) = c_s - (c_s - c_0)\,\mathrm{erf}\left(\frac{x}{2\sqrt{D t}}\right)",
                  eqn=c.f(r"c_n = # - (# - #)\,\mathrm{erf}\left(\frac{#}{2\sqrt{# \cdot #}}\right) = #", (cb["cs"], 2), (cb["cs"], 2), (cb["c0"], 2),
                          (xs[-1] * 1e-3, 5), (cb["D"], 3), (t_s, 0), (ys[-1], 3)))
            c.add("cDelta", c.t("Profil: Differenz Ende minus Rand", "Profile: difference end minus surface"), dc, 3, "%", sym=r"\Delta c",
                  eq=r"\Delta c = c(x_n) - c(0)", eqn=c.f(r"\Delta c = # - # = #", (ys[-1], 3), (ys[0], 3), (dc, 3)))
            if ys[0] != 0:
                p = 100 * dc / ys[0]
                c.add("cPct", c.t("Profil: Änderung gegen den Rand (negativ: Abfall)", "Profile: change against the surface (negative: decline)"),
                      p, 2, "%", sym=r"\Delta_{\%} c", eq=r"\Delta_{\%} c = 100\,\frac{c(x_n) - c(0)}{c(0)}",
                      eqn=c.f(r"\Delta_{\%} c = 100\,\frac{# - #}{#} = #", (ys[-1], 3), (ys[0], 3), (ys[0], 3), (p, 2)))
                c.add("cPctMm", c.t("Profil: mittlere prozentuale Änderung je mm", "Profile: mean percent change per mm"), p / span, 2, "%/mm",
                      sym=r"\overline{\Delta_{\%} c}", eq=r"\overline{\Delta_{\%} c} = \frac{100}{x_n}\,\frac{c(x_n) - c(0)}{c(0)}",
                      eqn=c.f(r"\overline{\Delta_{\%} c} = \frac{#}{#} = #", (p, 2), (span, 3), (p / span, 2)))
            c.add("cGrad", c.t("Profil: mittlere Änderung je mm", "Profile: mean change per mm"), dc / span, 3, "%/mm",
                  sym=r"\overline{\Delta c}", eq=r"\overline{\Delta c} = \frac{c(x_n) - c(0)}{x_n}",
                  eqn=c.f(r"\overline{\Delta c} = \frac{#}{#} = #", (dc, 3), (span, 3), (dc / span, 3)))


# ----------------------------------------------------------------------------- Laminat
_HASHIN = {"Faser Zug": r"R = \left[\left(\frac{\sigma_1}{X_t}\right)^2 + \left(\frac{\tau_{12}}{S_{12}}\right)^2\right]^{-1/2}",
           "Faser Druck": r"R = \frac{X_c}{|\sigma_1|}",
           "Matrix Zug": r"R = \left[\left(\frac{\sigma_2}{Y_t}\right)^2 + \left(\frac{\tau_{12}}{S_{12}}\right)^2\right]^{-1/2}",
           "Matrix Druck": r"\left[\left(\frac{\sigma_2}{2 S_T}\right)^2 + \left(\frac{\tau_{12}}{S_{12}}\right)^2\right] R^2 + "
                           r"\left[\left(\frac{Y_c}{2 S_T}\right)^2 - 1\right]\frac{\sigma_2}{Y_c}\,R = 1"}
_CRIT_EQ = {"maxstress": r"R = \min\left(\frac{X}{|\sigma_1|},\,\frac{Y}{|\sigma_2|},\,\frac{S_{12}}{|\tau_{12}|}\right)",
            "tsaihill": r"\frac{1}{R^2} = \left(\frac{\sigma_1}{X}\right)^2 - \frac{\sigma_1\sigma_2}{X^2} + \left(\frac{\sigma_2}{Y}\right)^2 + \left(\frac{\tau_{12}}{S_{12}}\right)^2",
            "tsaiwu": r"(F_{11}\sigma_1^2 + F_{22}\sigma_2^2 + F_{66}\tau_{12}^2 + 2F_{12}\sigma_1\sigma_2)\,R^2 + (F_1\sigma_1 + F_2\sigma_2)\,R = 1"}


def _fpf_eqn(c: Cat, res: dict, k: str, f: dict) -> str:
    """Reservefaktor mit den Spannungen und Festigkeiten am massgebenden Punkt der versagenden Lage."""
    S = res["strengths"]
    pt = next(q for q in res["plies"][f["ply"] - 1]["points"] if q["pos"] == f["pos"])
    s1, s2, t = (float(v) for v in pt["sig_12"])
    X = S["Xt"] if s1 >= 0 else S["Xc"]
    Y = S["Yt"] if s2 >= 0 else S["Yc"]
    R_ = (f["R"], 3)
    if k == "maxstress":
        terms = [(a, abs(b)) for a, b in ((X, s1), (Y, s2), (S["S12"], t)) if abs(b) > 1e-12]
        tpl = r"R = \min\left(" + r",\,".join([r"\frac{#}{#}"] * len(terms)) + r"\right) = #"
        return c.f(tpl, *[y for ab in terms for y in (_v(ab[0]), _v(ab[1]))], R_)
    if k == "tsaihill":
        return c.f(r"\frac{1}{R^2} = \left(\frac{#}{#}\right)^2 - \frac{# \cdot #}{#^2} + \left(\frac{#}{#}\right)^2 + "
                   r"\left(\frac{#}{#}\right)^2,\quad R = #", _v(s1), _v(X), _v(s1), _v(s2), _v(X), _v(s2), _v(Y), _v(t), _v(S["S12"]), R_)
    if k == "tsaiwu":
        tw = pt["R"]["tsaiwu"]
        return c.f(r"#\,R^2 + #\,R = 1,\quad R = #", _v(tw["a"]), _v(tw["b"]), R_)
    mode = f.get("mode")
    if mode == "Faser Druck":
        return c.f(r"R = \frac{#}{#} = #", _v(S["Xc"]), _v(abs(s1)), R_)
    if mode == "Matrix Druck":
        aa = (s2 / (2 * S["ST"])) ** 2 + (t / S["S12"]) ** 2
        bb = ((S["Yc"] / (2 * S["ST"])) ** 2 - 1) * s2 / S["Yc"]
        return c.f(r"#\,R^2 + #\,R = 1,\quad R = #", _v(aa), _v(bb), R_)
    v, lim = (s1, S["Xt"]) if mode == "Faser Zug" else (s2, S["Yt"])
    return c.f(r"R = \left[\left(\frac{#}{#}\right)^2 + \left(\frac{#}{#}\right)^2\right]^{-1/2} = #", _v(v), _v(lim), _v(t), _v(S["S12"]), R_)


def _laminat(c: Cat, res: dict, req: dict) -> None:
    import numpy as np
    from .bundle import CRIT
    e = res["eng"]
    a_inv = r"a = A^{-1}"
    am = np.linalg.inv(np.asarray(res["A"], float))
    h_ = res.get("h")
    ts = [p["t"] for p in res.get("plies") or []]
    own_ply = req.get("ply") or {}
    c.use("steifigkeit")
    c.say("Ex", "E_x", r"E_x = \frac{1}{h\,a_{11}},\quad " + a_inv, num=e["Ex"], unit="GPa", eqn=c.f(r"E_x = \frac{1}{# \cdot #} \cdot 10^{-3} = #", (h_, 3), _v(float(am[0, 0])), (e["Ex"], 2)))
    c.say("Ey", "E_y", r"E_y = \frac{1}{h\,a_{22}},\quad " + a_inv, num=e["Ey"], unit="GPa", eqn=c.f(r"E_y = \frac{1}{# \cdot #} \cdot 10^{-3} = #", (h_, 3), _v(float(am[1, 1])), (e["Ey"], 2)))
    c.say("Gxy", "G_{xy}", r"G_{xy} = \frac{1}{h\,a_{66}},\quad " + a_inv, num=e["Gxy"], unit="GPa", eqn=c.f(r"G_{xy} = \frac{1}{# \cdot #} \cdot 10^{-3} = #", (h_, 3), _v(float(am[2, 2])), (e["Gxy"], 2)))
    c.say("nuxy", r"\nu_{xy}", r"\nu_{xy} = -\frac{a_{12}}{a_{11}},\quad " + a_inv, num=e["nuxy"], eqn=c.f(r"\nu_{xy} = -\frac{#}{#} = #", _v(float(am[0, 1])), _v(float(am[0, 0])), (e["nuxy"], 3)))
    c.add("nuyx", "ν_yx", e.get("nuyx"), 3, sym=r"\nu_{yx}", eq=r"\nu_{yx} = -\frac{a_{12}}{a_{22}},\quad " + a_inv, eqn=c.f(r"\nu_{yx} = -\frac{#}{#} = #", _v(float(am[0, 1])), _v(float(am[1, 1])), (e["nuyx"], 3)))
    c.add("h", c.t("Laminatdicke", "Laminate thickness"), res.get("h"), 3, "mm", sym="h", eq=r"h = \sum_k t_k", eqn=(c.f(r"h = # \cdot # = #", (len(ts), 0), _v(ts[0]), (h_, 3)) if ts and len(set(ts)) == 1 else
                       c.f(r"h = \sum_{k=1}^{#} t_k = #", (len(ts), 0), (h_, 3))))
    c.add("nPly", c.t("Zahl der Lagen", "Number of plies"), len(res.get("angles") or []), 0, sym="n", kind="count")
    c.use("lage")
    ply = res.get("ply") or {}
    for k, de, en, u, sym in (("E1", "Lage E1", "Ply E1", "GPa", "E_1"), ("E2", "Lage E2", "Ply E2", "GPa", "E_2"),
                              ("G12", "Lage G12", "Ply G12", "GPa", "G_{12}"), ("nu12", "Lage ν12", "Ply ν12", "", r"\nu_{12}"),
                              ("Xt", "Festigkeit Xt", "Strength Xt", "MPa", "X_t"), ("Xc", "Festigkeit Xc", "Strength Xc", "MPa", "X_c"),
                              ("Yt", "Festigkeit Yt", "Strength Yt", "MPa", "Y_t"), ("Yc", "Festigkeit Yc", "Strength Yc", "MPa", "Y_c"),
                              ("S12", "Festigkeit S12", "Strength S12", "MPa", "S_{12}")):
        c.add(f"ply-{k}", c.t(de, en), ply.get(k), 3 if k == "nu12" else 2 if u == "GPa" else 1, u, sym=sym, kind="input" if not res.get("material") or own_ply.get(k) not in (None, "") else "literature")
    fp = res.get("fpf") or {}
    if not fp:
        return
    c.use("versagen")
    i = 0 if c.de else 1
    for k, f in fp.items():
        if not f:
            continue
        name = CRIT.get(k, (k, k))[i]
        eq = _HASHIN.get(f.get("mode") or "", "") if k == "hashin" else _CRIT_EQ.get(k, "")
        c.say(f"R-{k}", "R", eq, num=f["R"], eqn=_fpf_eqn(c, res, k, f))
        c.add(f"ply-{k}", c.t(f"{name}: versagende Lage", f"{name}: failing ply"), f["ply"], 0, sym="k", kind="count")
        c.add(f"ang-{k}", c.t(f"{name}: Winkel der Lage", f"{name}: ply angle"), f["angle"], 0, "°", sym=r"\theta", kind="input")
    worst = min((f for f in fp.values() if f), key=lambda f: f["R"], default=None)
    if worst:
        c.add("Rmin", c.t("Kleinster Reservefaktor", "Smallest reserve factor"), worst["R"], 2, sym=r"R_{\min}", eq=r"R_{\min} = \min_j R_j", eqn=c.f(r"R_{\min} = \min(" + r",\,".join(["#"] * sum(1 for x in fp.values() if x)) + ") = #",
                      *[(x["R"], 3) for x in fp.values() if x], (worst["R"], 3)))
        c.add("RminPly", c.t("Lage beim kleinsten Reservefaktor", "Ply at the smallest reserve factor"), worst["ply"], 0, sym="k", kind="count")
        c.add("RminAng", c.t("Winkel beim kleinsten Reservefaktor", "Angle at the smallest reserve factor"), worst["angle"], 0, "°", sym=r"\theta", kind="input")


# ----------------------------------------------------------------------------- Ermüdung
_EQ_LINE = r"\lg N = A + B\lg\sigma_a"
_EQ_SF = r"\sigma_f' = 10^{-A/B - b\lg 2}"


def _ermuedung(c: Cat, res: dict, req: dict) -> None:
    import numpy as np
    from . import fatigue as FT
    f = res.get("fit")
    if f:
        c.use("basquin")
        best = f.get("mle") or f["lsq"]
        broke = [q for q in res.get("points") or [] if not q.get("runout") and q["sar"] > 0 and q["N"] > 0]    # wie basquin_fit
        x_f, y_f = np.log10([q["sar"] for q in broke]), np.log10([q["N"] for q in broke])
        line_n = r"\lg N = # + # \lg\sigma_a"
        c.say("sigmaf", "\\sigma_f'", _EQ_SF,
              c.f(r"\sigma_f' = 10^{-#/# - # \cdot \lg 2} = #", (best["A"], 3), (best["B"], 3), (best["b"], 4), (best["sigma_f"], 0)),
              num=best["sigma_f"], unit="MPa")
        c.say("b", "b", "b = 1/B", c.f("b = 1/# = #", (best["B"], 3), (best["b"], 4)), num=best["b"])
        for k, de, en in (("lsq", "Kleinste Quadrate", "Least squares"), ("mle", "Maximum Likelihood", "Maximum likelihood")):
            p = f.get(k)
            if not p:
                continue
            nm = c.t(de, en)
            n_fit = f["n_fail"] if k == "lsq" else f["n_fail"] + f["n_runout"]
            c.add(f"{k}-sf", f"{nm}: σ_f'".replace("_", ""), p["sigma_f"], 1, "MPa", sym="\\sigma_f'", eq=_EQ_SF,
                  eqn=c.f(r"\sigma_f' = 10^{-#/# - # \cdot \lg 2} = #", (p["A"], 3), (p["B"], 3), (p["b"], 4), (p["sigma_f"], 1)))
            c.add(f"{k}-b", nm + ": b", p["b"], 4, sym="b", eq="b = 1/B", eqn=c.f("b = 1/# = #", (p["B"], 3), (p["b"], 4)))
            c.add(f"{k}-A", nm + ": A", p["A"], 3, sym="A", eq=_EQ_LINE, eqn=_fit_eqn(c, line_n, p["A"], p["B"], n_fit, "A", p["A"], 3))
            c.add(f"{k}-B", nm + ": B", p["B"], 3, sym="B", eq=_EQ_LINE, eqn=_fit_eqn(c, line_n, p["A"], p["B"], n_fit, "B", p["B"], 3))
        if f.get("mle"):
            c.add("mle-s", c.t("Maximum Likelihood: Streuung von lg N", "Maximum likelihood: scatter of lg N"), f["mle"].get("s"), 3,
                  sym="s", eq=r"\lg N \sim \mathcal{N}(A + B\lg\sigma_a,\,s^2)", eqn=c.f(r"\lg N \sim \mathcal{N}(# + # \lg\sigma_a,\,#^2),\quad s = #", _v(f["mle"]["A"]), _v(f["mle"]["B"]), (f["mle"].get("s"), 3),
                          (f["mle"].get("s"), 3)))
        ls = f.get("lsq_fit") or {}
        c.add("lsq-s", c.t("Kleinste Quadrate: Streuung von lg N", "Least squares: scatter of lg N"), ls.get("s"), 3, sym="s",
              eq=r"s = \sqrt{\frac{\sum_i (y_i - \hat y_i)^2}{n - 2}}", eqn=c.f(r"s = \sqrt{\frac{#}{# - 2}} = #", _v(_sse_sst(x_f, y_f, ls["a"], ls["b"])[0]), (ls.get("n"), 0), (ls.get("s"), 3)))
        c.add("r2", c.t("R² (kleinste Quadrate)", "R² (least squares)"), ls.get("r2"), 3, sym="R^2", eq=_R2, eqn=_r2n(c, x_f, y_f, ls["a"], ls["b"], ls.get("r2")))
        c.add("nFail", c.t("Brüche", "Failures"), f.get("n_fail"), 0, sym=r"n_{\mathrm{B}}", kind="count")
        c.add("nRun", c.t("Durchläufer", "Run-outs"), f.get("n_runout"), 0, sym=r"n_{\mathrm{D}}", kind="count")
        c.add("nTests", c.t("Versuche im Ausgleich", "Tests in the fit"), (f.get("n_fail") or 0) + (f.get("n_runout") or 0), 0, sym="n",
              eq=r"n = n_{\mathrm{B}} + n_{\mathrm{D}}", eqn=c.f("n = # + # = #", (f.get("n_fail") or 0, 0), (f.get("n_runout") or 0, 0), ((f.get("n_fail") or 0) + (f.get("n_runout") or 0), 0)))
        if res.get("S_at_N"):
            Nt = float(req["N_target"])
            c.say("SatN", "S(N)", r"S = 10^{(\lg N - A)/B}",
                  c.f(r"S = 10^{(\lg # - #)/#} = #", (Nt, 0), (best["A"], 3), (best["B"], 3), (res["S_at_N"], 1)),
                  num=res["S_at_N"], unit="MPa")
            c.add("Ntarget", c.t("Ziel-Lastwechselzahl", "Target life"), Nt, 0, sym="N", kind="input")
    mr = res.get("marin")
    if mr:
        c.use("marin")
        q = req.get("marin") or {}
        Rm = float(q["Rm"])
        surf = q.get("surface") or "bearbeitet"
        a, b = FT.SURFACE[surf]
        c.add("ka", c.t("Oberflächenfaktor", "Surface factor") + " ka", mr["ka"], 3, sym="k_a", eq=r"k_a = a\,R_m^{\,b}",
              eqn=c.f(r"k_a = # \cdot #^{#} = #", (a, 3), (Rm, 0), (b, 3), (mr["ka"], 3)))
        d = q.get("d")
        loading = q.get("loading") or "biegung"
        eq_kb, eqn_kb = "k_b = 1", "k_b = 1"          # Zug, kein Durchmesser oder ausserhalb 2,79 bis 254 mm
        if loading != "zug" and d not in (None, ""):
            dv = float(d)
            if 2.79 <= dv <= 51:
                eq_kb, eqn_kb = r"k_b = 1.24\,d^{-0.107}", c.f(r"k_b = 1.24 \cdot #^{-0.107} = #", (dv, 2), (mr["kb"], 3))
            elif 51 < dv <= 254:
                eq_kb, eqn_kb = r"k_b = 1.51\,d^{-0.157}", c.f(r"k_b = 1.51 \cdot #^{-0.157} = #", (dv, 2), (mr["kb"], 3))
        c.add("kb", c.t("Grössenfaktor", "Size factor") + " kb", mr["kb"], 3, sym="k_b", eq=eq_kb, eqn=eqn_kb)
        c.add("kc", c.t("Lastfaktor", "Load factor") + " kc", mr["kc"], 3, sym="k_c", kind="literature")
        c.add("kd", c.t("Temperaturfaktor", "Temperature factor") + " kd", mr["kd"], 3, sym="k_d", kind="input")
        c.add("ke", c.t("Zuverlässigkeitsfaktor", "Reliability factor") + " ke", mr["ke"], 3, sym="k_e", kind="literature")
        c.add("rel", c.t("Zuverlässigkeit", "Reliability"), mr.get("reliability"), 3, "%", sym="P", kind="input")
        prime_eq, prime_eqn = "", ""
        if q.get("Se_prime") in (None, ""):
            if Rm <= 1400:
                prime_eq, prime_eqn = r"S_e' = 0.5\,R_m", c.f(r"S_e' = 0.5 \cdot # = #", (Rm, 0), (mr["Se_prime"], 1))
            else:
                prime_eq, prime_eqn = r"S_e' = 700", c.f("S_e' = #", (mr["Se_prime"], 1))
        c.add("SePrime", c.t("Dauerfestigkeit der Probe", "Specimen endurance limit") + " Se'", mr["Se_prime"], 1, "MPa", sym="S_e'",
              eq=prime_eq, eqn=prime_eqn, kind="" if prime_eq else "input")
        c.say("Se", "S_e", r"S_e = k_a k_b k_c k_d k_e S_e'",
              c.f(r"S_e = # \cdot # \cdot # \cdot # \cdot # \cdot # = #", (mr["ka"], 3), (mr["kb"], 3), (mr["kc"], 3), (mr["kd"], 3),
                  (mr["ke"], 3), (mr["Se_prime"], 1), (mr["Se"], 1)), num=mr["Se"], unit="MPa")
    if res.get("haigh") and res.get("haigh_Se") is not None:
        mh = res.get("marin") or {}
        info_h = ({"kind": "input"} if req.get("Se") not in (None, "") else
                  {"eq": r"S_e = k_a k_b k_c k_d k_e S_e'",
                   "eqn": c.f(r"S_e = # \cdot # \cdot # \cdot # \cdot # \cdot # = #", (mh.get("ka"), 3), (mh.get("kb"), 3), (mh.get("kc"), 3),
                              (mh.get("kd"), 3), (mh.get("ke"), 3), (mh.get("Se_prime"), 1), (res["haigh_Se"], 1))})
        c.add("haighSe", c.t("Dauerfestigkeit im Haigh-Diagramm", "Endurance limit in the Haigh diagram"), res["haigh_Se"], 1, "MPa",
              sym="S_e", group="marin", **info_h)
    rf = res.get("rainflow")
    if rf:
        c.use("rainflow")
        c.add("nCyc", c.t("Zyklen (Rainflow)", "Cycles (rainflow)"), rf.get("n_cycles"), 1, sym="n", kind="count")
        c.add("nRev", c.t("Umkehrpunkte", "Reversals"), rf.get("n_rev"), 0, sym=r"n_{\mathrm{rev}}", kind="count")
        mi = res.get("miner")
        if mi:
            rep = float(req.get("repeats") or 1)
            c.say("D", "D", r"D = \sum_i \frac{n_i}{N_i}", num=mi["D"], eqn=c.f(r"n = #,\quad D = \sum_i \frac{n_i}{N_i} = #", (rf.get("n_cycles"), 1), _v(mi["D"])) or r"D = \infty")
            bl = mi.get("blocks_to_failure")
            if bl and bl < 1e12:
                c.add("passes", c.t("Durchläufe bis zum Bruch", "Passes to failure"), bl, 1, sym=r"N_{\mathrm{D}}", eq=r"N_{\mathrm{D}} = \frac{w}{D}",
                      eqn=c.f(r"N_{\mathrm{D}} = \frac{#}{#} = #", (rep, 0), (mi["D"], 4), (bl, 1)))
            c.add("repeats", c.t("Wiederholungen je Durchlauf", "Repeats per pass"), rep, 0, sym="w", kind="input")
            c.add("belowSe", c.t("Zyklen unter der Dauerfestigkeit", "Cycles below the endurance limit"), mi.get("below_Se"), 0, sym="n", kind="count")


# ----------------------------------------------------------------------------- Weibull, Bruch
_EQ_MLE_M = r"\frac{\sum_i \sigma_i^m \ln\sigma_i}{\sum_i \sigma_i^m} - \frac{1}{m} - \frac{1}{n}\sum_i \ln\sigma_i = 0"
_EQ_MLE_S = r"\sigma_0 = \left(\frac{1}{n}\sum_i \sigma_i^m\right)^{1/m}"
_EQ_LSQ_M = r"\ln\ln\frac{1}{1 - F_i} = m\ln\sigma_i - m\ln\sigma_0"
_EQ_LSQ_S = r"\sigma_0 = \exp(-c/m),\quad \ln\ln\frac{1}{1 - F_i} = c + m\ln\sigma_i"
_EQ_F = r"F_i = \frac{i - 0.3}{n + 0.4}"


def _weibull(c: Cat, res: dict, req: dict) -> None:
    import numpy as np
    from .fit import linreg
    meth = res["method"]
    best = res[meth]
    L = res["lsq"]
    M = res.get("mle") or {}
    lf = linreg(L["X"], L["Y"])
    line_n = r"\ln\ln\frac{1}{1 - F_i} = # + # \ln\sigma_i"
    sx = np.asarray(L["x"], float)                    # dieselbe sortierte Stichprobe; σ/σ_max wie in weibull_mle

    def mle_m():
        w = (sx / sx.max()) ** M["m"]
        return c.f(r"# - \frac{1}{#} - # = 0,\quad n = #,\quad m = #", (float((w * np.log(sx)).sum() / w.sum()), 4), (M["m"], 4),
                   (float(np.log(sx).mean()), 4), (M["n"], 0), (M["m"], 2))

    def mle_s():
        w = (sx / sx.max()) ** M["m"]
        return c.f(r"\sigma_0 = # \cdot \left(\frac{#}{#}\right)^{1/#} = #", _v(float(sx.max())), _v(float(w.sum())), (M["n"], 0), (M["m"], 4),
                   (M["sigma0"], 1))

    def lsq_m():
        return _fit_eqn(c, line_n, lf["a"], lf["b"], lf["n"], "m", L["m"], 2)

    def lsq_s():
        return c.f(r"\sigma_0 = \exp\left(-\frac{#}{#}\right) = #", _v(lf["a"]), _v(lf["b"]), (L["sigma0"], 1))
    c.use("weibull")
    c.say("m", "m", _EQ_MLE_M if meth == "mle" else _EQ_LSQ_M, num=best["m"], eqn=mle_m() if meth == "mle" else lsq_m())
    c.say("sigma0", r"\sigma_0", _EQ_MLE_S if meth == "mle" else _EQ_LSQ_S, num=best["sigma0"], eqn=mle_s() if meth == "mle" else lsq_s())
    c.add("lsq-m", c.t("Rangregression: m", "Rank regression: m"), L["m"], 2, sym="m", eq=_EQ_LSQ_M, eqn=lsq_m())
    c.add("lsq-s0", c.t("Rangregression: σ₀", "Rank regression: σ₀"), L["sigma0"], 1, sym=r"\sigma_0", eq=_EQ_LSQ_S, eqn=lsq_s())
    c.add("lsq-r2", c.t("Rangregression: R²", "Rank regression: R²"), L.get("r2"), 4, sym="R^2", eq=_R2, eqn=_r2n(c, L["X"], L["Y"], lf["a"], lf["b"], L.get("r2")))
    c.add("mle-m", "Maximum Likelihood: m", M.get("m"), 2, sym="m", eq=_EQ_MLE_M, eqn=mle_m() if M else "")
    c.add("mle-s0", "Maximum Likelihood: σ₀", M.get("sigma0"), 1, sym=r"\sigma_0", eq=_EQ_MLE_S, eqn=mle_s() if M else "")
    c.add("nSpec", c.t("Zahl der Proben", "Number of specimens"), best.get("n"), 0, sym="n", kind="count")
    bo = res.get("boot") or {}
    if bo:
        c.use("boot")
        lev = 100 * bo.get("level", 0.9)
        c.add("level", c.t("Niveau des Vertrauensbereichs", "Confidence level"), lev, 0, "%", sym="1 - \\alpha", kind="input")
        c.add("bootB", c.t("Bootstrap-Stichproben", "Bootstrap samples"), bo.get("B"), 0, sym="B", kind="count")
        for k, de, en, sym, nd in (("m_ci", "Weibull-Modul m", "Weibull modulus m", "m", 2), ("sigma0_ci", "σ₀", "σ₀", r"{\sigma_0}", 1)):
            lo, hi = bo[k]
            stem = "m" if k == "m_ci" else "s0"
            q_lo, q_hi = (1 - bo["level"]) / 2, (1 + bo["level"]) / 2
            tail = r"\left(" + sym + r"^*_1,\ldots," + sym + r"^*_B\right)"
            tail_n = r"\left(" + sym + r"^*_1,\ldots," + sym + r"^*_{#}\right) = #"
            c.add(f"{stem}Lo", c.t(f"{de}: untere Grenze", f"{en}: lower limit"), lo, nd, sym=sym + r"_{\mathrm{u}}", eq=sym + r"_{\mathrm{u}} = Q_{(1-\gamma)/2}" + tail,
                  eqn=c.f(sym + r"_{\mathrm{u}} = Q_{#}" + tail_n, (q_lo, 4), (bo.get("B"), 0), (lo, nd)))
            c.add(f"{stem}Hi", c.t(f"{de}: obere Grenze", f"{en}: upper limit"), hi, nd, sym=sym + r"_{\mathrm{o}}", eq=sym + r"_{\mathrm{o}} = Q_{(1+\gamma)/2}" + tail,
                  eqn=c.f(sym + r"_{\mathrm{o}} = Q_{#}" + tail_n, (q_hi, 4), (bo.get("B"), 0), (hi, nd)))
    c.use("quantile")
    for P, v in (res.get("q") or {}).items():
        pct = float(P) * 100
        c.add("q" + f"{pct:g}".replace(".", "-"), c.t(f"Festigkeit bei P_f = {pct:g} %", f"Strength at P_f = {pct:g} %").replace("P_f", "Pf"),
              v, 1, sym=r"\sigma_P", eq=r"\sigma_P = \sigma_0\,\left(-\ln(1 - P)\right)^{1/m}",
              eqn=c.f(r"\sigma_P = # \cdot \left(-\ln(1 - #)\right)^{1/#} = #", (best["sigma0"], 1), (float(P), 2), (best["m"], 2), (v, 1)))
    sz = res.get("size")
    if sz:
        c.use("groesse")
        sp = sz.get("spec") or {}
        m = best["m"]
        c.say("sigma2", r"\sigma_2", r"\sigma_2 = \sigma_0\left(\frac{V_{\mathrm{eff},1}}{V_{\mathrm{eff},2}}\right)^{1/m}",
              c.f(r"\sigma_2 = # \cdot \left(\frac{#}{#}\right)^{1/#} = #", (best["sigma0"], 1), (sz["Veff1"], 3), (sz["Veff2"], 3), (m, 2),
                  (sz["sigma2"], 1)), num=sz["sigma2"])
        for no in (1, 2):
            kind = sp.get(f"kind{no}")
            V, Li, Ls = sp.get(f"V{no}"), sp.get(f"Li{no}"), sp.get(f"L{no}")
            eq, eqn = {"zug": (r"V_{\mathrm{eff}} = V", c.f(r"V_{\mathrm{eff}} = #", (sz[f"Veff{no}"], 3))),
                       "3pb": (r"V_{\mathrm{eff}} = \frac{V}{2(m + 1)^2}", c.f(r"V_{\mathrm{eff}} = \frac{#}{2(# + 1)^2} = #", (V, 3), (m, 2), (sz[f"Veff{no}"], 3))),
                       "4pb": (r"V_{\mathrm{eff}} = V\,\frac{m L_i/L + 1}{2(m + 1)^2}",
                               c.f(r"V_{\mathrm{eff}} = # \cdot \frac{# \cdot #/# + 1}{2(# + 1)^2} = #", (V, 3), (m, 2), (Li, 3), (Ls, 3), (m, 2), (sz[f"Veff{no}"], 3)))
                       }.get(kind, ("", ""))
            c.add(f"V{no}", c.t(f"Volumen {no}", f"Volume {no}"), V, 3, sym=f"V_{no}", kind="input")
            c.add(f"Veff{no}", c.t(f"Effektives Volumen {no}", f"Effective volume {no}"), sz[f"Veff{no}"], 3,
                  sym=r"V_{\mathrm{eff}," + str(no) + "}", eq=eq, eqn=eqn)
    c.use("proben")
    xs, Fs = L.get("x") or [], L.get("F") or []
    n = len(xs)
    for i, (x, F) in enumerate(list(zip(xs, Fs))[:MAX_ITEMS], 1):
        c.add(f"x{i}", c.t(f"Probe {i} (sortiert): Festigkeit", f"Specimen {i} (sorted): strength"), x, 1, sym=r"\sigma_i", kind="measured")
        c.add(f"F{i}", c.t(f"Probe {i} (sortiert): Rang F", f"Specimen {i} (sorted): rank F"), F, 4, sym="F_i", eq=_EQ_F,
              eqn=c.f(r"F_i = \frac{# - 0.3}{# + 0.4} = #", (i, 0), (n, 0), (F, 4)))


_EQ_LIM = r"2.5\left(\frac{K_Q}{R_p}\right)^2"


def _bruch(c: Cat, res: dict, req: dict) -> None:
    kq = res.get("kq")
    if kq:
        c.use("e399")
        k = req.get("kq") or {}
        geom = k.get("geom") or "senb"
        P, B_, W, a = (float(k[x]) for x in ("P", "B", "W", "a"))
        if geom == "senb":
            S = float(k["S"]) if k.get("S") not in (None, "") else 4 * W
            eq_k = r"K_Q = \frac{P\,S}{B\,W^{3/2}}\,f(a/W)"
            eqn_k = c.f(r"K_Q = \frac{# \cdot #}{# \cdot #^{3/2}} \cdot # \cdot 10^{-6} = #", (P * 1e3, 0), (S / 1e3, 4), (B_ / 1e3, 4),
                        (W / 1e3, 4), (kq["f"], 3), (kq["K"], 2))
            eq_f = (r"f = \frac{3\sqrt{\alpha}\,[1.99 - \alpha(1 - \alpha)(2.15 - 3.93\alpha + 2.7\alpha^2)]}"
                    r"{2(1 + 2\alpha)(1 - \alpha)^{3/2}},\quad \alpha = \frac{a}{W}")
            al = (kq["a_W"], 4)
            eqn_f = c.f(r"f = \frac{3\sqrt{#}\,[1.99 - # \cdot (1 - #)(2.15 - 3.93 \cdot # + 2.7 \cdot #^2)]}{2(1 + 2 \cdot #)(1 - #)^{3/2}} = #",
                        al, al, al, al, al, al, al, (kq["f"], 3))
        else:
            eq_k = r"K_Q = \frac{P}{B\sqrt{W}}\,f(a/W)"
            eqn_k = c.f(r"K_Q = \frac{#}{# \cdot \sqrt{#}} \cdot # \cdot 10^{-6} = #", (P * 1e3, 0), (B_ / 1e3, 4), (W / 1e3, 4), (kq["f"], 3),
                        (kq["K"], 2))
            eq_f = (r"f = \frac{(2 + \alpha)(0.886 + 4.64\alpha - 13.32\alpha^2 + 14.72\alpha^3 - 5.6\alpha^4)}"
                    r"{(1 - \alpha)^{3/2}},\quad \alpha = \frac{a}{W}")
            al = (kq["a_W"], 4)
            eqn_f = c.f(r"f = \frac{(2 + #)(0.886 + 4.64 \cdot # - 13.32 \cdot #^2 + 14.72 \cdot #^3 - 5.6 \cdot #^4)}{(1 - #)^{3/2}} = #",
                        al, al, al, al, al, al, (kq["f"], 3))
        c.say("KQ", "K_Q", eq_k, eqn_k, num=kq["K"], unit="MPa√m")
        c.add("f", c.t("Geometriefunktion f(a/W)", "Geometry function f(a/W)"), kq["f"], 3, sym="f(a/W)", eq=eq_f, eqn=eqn_f)
        c.add("aW", c.t("Risslängenverhältnis a/W", "Crack length ratio a/W"), kq["a_W"], 3, sym="a/W", eq=r"\frac{a}{W}",
              eqn=c.f(r"\frac{a}{W} = \frac{#}{#} = #", (a, 2), (W, 2), (kq["a_W"], 3)))
        for i, chk in enumerate(kq.get("checks") or [], 1):
            name = chk["name"]
            lim = chk.get("limit")
            if name.startswith("0,45"):
                eq_v, sym = r"\frac{a}{W}", "a/W"
            elif name.startswith("a "):
                eq_v, sym = "", "a"
            elif name.startswith("B "):
                eq_v, sym = "", "B"
            elif name.startswith("W "):
                eq_v, sym = "W - a", "W - a"
            else:
                eq_v, sym = r"\frac{P_{\max}}{P_Q}", r"P_{\max}/P_Q"
            chk_eqn, chk_kind = "", ""
            if name.startswith("0,45"):
                chk_eqn = c.f(r"a/W = \frac{#}{#} = #", (a, 2), (W, 2), (chk["value"], 3))
            elif name.startswith(("a ", "B ")):
                chk_kind = "input"
            elif name.startswith("W "):
                chk_eqn = c.f("W - a = # - # = #", (W, 2), (a, 2), (chk["value"], 3))
            else:
                chk_eqn = c.f(r"P_{\max}/P_Q = \frac{#}{#} = #", (float(k["Pmax"]), 2), (P, 2), (chk["value"], 3))
            head = c.t(f"Prüfung {i} ({name})", f"Check {i} ({name})")
            is_len = name[:2] in ("a ", "B ", "W ")
            c.add(f"chk{i}-v", head + c.t(": Wert", ": value"), chk["value"], 3, "mm" if is_len else "", sym=sym,
                  eq=(f"{sym} = {eq_v}" if eq_v != sym else eq_v) if eq_v else "", eqn=chk_eqn, kind=chk_kind)
            if lim is not None:
                c.add(f"chk{i}-lim", head + c.t(": Grenze", ": limit"), lim, 3, "mm", sym=r"2.5\,(K_Q/R_p)^2",
                      eq=r"g = " + _EQ_LIM, eqn=c.f(r"g = 2.5\left(\frac{#}{#}\right)^2 \cdot 10^3 = #", (kq["K"], 2), (float(k["Rp"]), 0), (lim, 3)))
    cr = res.get("crack")
    if cr:
        c.use("riss")
        c.say("ac", "a_c", r"a_c = \frac{1}{\pi}\left(\frac{K_{Ic}}{Y\,\sigma}\right)^2",
              c.f(r"a_c = \frac{10^3}{\pi}\left(\frac{#}{# \cdot #}\right)^2 = #", (cr["KIc"], 2), (cr["Y"], 3), (cr["sigma"], 1), (cr["a_c_mm"], 3)),
              num=cr["a_c_mm"], unit="mm")
        c.add("KIc", c.t("Bruchzähigkeit KIc", "Fracture toughness KIc"), cr["KIc"], 2, "MPa√m", sym="K_{Ic}", kind="input")
        c.add("sigma", c.t("Spannung σ", "Stress σ"), cr["sigma"], 1, "MPa", sym=r"\sigma", kind="input")
        c.add("Y", c.t("Geometriefaktor Y", "Geometry factor Y"), cr["Y"], 3, sym="Y", kind="input")


# ----------------------------------------------------------------------------- Härte
_EQ_H = {"HV": r"\mathrm{HV} = 0.1891\,\frac{F}{d^2}", "HK": r"\mathrm{HK} = 1.451\,\frac{F}{d^2}",
         "HBW": r"\mathrm{HBW} = 0.102\,\frac{2F}{\pi D\,(D - \sqrt{D^2 - d^2})}"}


def _haerte(c: Cat, res: dict, req: dict) -> None:
    from labcalc.stats import t_ppf
    from .fit import linreg
    meth = res["method"]
    ok = [r for r in res["rows"] if "value" in r]
    if ok:
        st = res["stats"]
        u = ok[0]["scale"].split()[0]
        c.use("statistik")
        c.say("mean", r"\bar H", r"\bar H = \frac{1}{n}\sum_i H_i",
              c.f(r"\bar H = \frac{1}{#}\sum_i H_i = #", (st["n"], 0), (st["mean"], 1)), num=st["mean"], unit=u)
        c.say("sd", "s", r"s = \sqrt{\frac{1}{n-1}\sum_i (H_i - \bar H)^2}", num=st.get("sd"), eqn=c.f(r"s = \sqrt{\frac{#}{# - 1}} = #", _v(sum((r["value"] - st["mean"]) ** 2 for r in ok)), (st["n"], 0), (st.get("sd"), 2)))
        c.add("n", c.t("Zahl der Eindrücke", "Number of indents"), st["n"], 0, sym="n", kind="count")
        c.add("min", c.t("Kleinste Härte", "Lowest hardness"), st["min"], 1, u, sym=r"H_{\min}", eq=r"H_{\min} = \min_i H_i", eqn=c.f(r"H_{\min} = \min_{i \le #} H_i = #", (st["n"], 0), (st["min"], 1)))
        c.add("max", c.t("Grösste Härte", "Highest hardness"), st["max"], 1, u, sym=r"H_{\max}", eq=r"H_{\max} = \max_i H_i", eqn=c.f(r"H_{\max} = \max_{i \le #} H_i = #", (st["n"], 0), (st["max"], 1)))
        if st.get("ci95") is not None:
            c.add("ci95", c.t("Halbbreite des 95-%-Vertrauensbereichs", "Half-width of the 95 % confidence interval"), st["ci95"], 2, u,
                  sym=r"u_{95}", eq=r"u_{95} = t_{0.975,\,n-1}\,\frac{s}{\sqrt{n}}", eqn=c.f(r"u_{95} = # \cdot \frac{#}{\sqrt{#}} = #", (t_ppf(0.975, st["n"] - 1), 3), (st["sd"], 2), (st["n"], 0), (st["ci95"], 2)))
        if st.get("sd") is not None and st["mean"]:
            cv = 100 * st["sd"] / st["mean"]
            c.add("cv", c.t("Variationskoeffizient", "Coefficient of variation"), cv, 2, "%", sym="v",
                  eq=r"v = 100\,\frac{s}{\bar H}", eqn=c.f(r"v = 100\,\frac{#}{#} = #", (st["sd"], 2), (st["mean"], 1), (cv, 2)))
        c.use("eindruecke")
        for i, r in enumerate(ok[:MAX_ITEMS], 1):
            row = r.get("row") or {}
            F = _float(row.get("F"))
            d = r["d"]
            H = r["value"]
            nd = 0 if H >= 100 else 1
            name = c.t(f"Eindruck {i}", f"Indent {i}")
            d2 = row.get("d2")
            eq_d, eqn_d = "", ""
            if meth != "HK" and d2 not in (None, ""):
                eq_d = r"d = \frac{d_1 + d_2}{2}"
                eqn_d = c.f(r"d = \frac{# + #}{2} = #", (float(row["d1"]), 4), (float(d2), 4), (d, 4))
            c.add(f"i{i}-d", name + ": d", d, 4, "mm", sym="d", eq=eq_d, eqn=eqn_d, kind="" if eq_d else "measured")
            if meth == "HV":
                eqn = c.f(r"\mathrm{HV} = 0.1891\,\frac{#}{#^2} = #", (F, 2), (d, 4), (H, 1))
            elif meth == "HK":
                eqn = c.f(r"\mathrm{HK} = 1.451\,\frac{#}{#^2} = #", (F, 2), (d, 4), (H, 1))
            else:
                D = _float(row.get("D") or req.get("D"))
                eqn = c.f(r"\mathrm{HBW} = 0.102\,\frac{2 \cdot #}{\pi \cdot # \cdot (# - \sqrt{#^2 - #^2})} = #", (F, 2), (D, 3), (D, 3), (D, 3),
                          (d, 4), (H, 1))
            c.add(f"i{i}-H", name + c.t(": Härte", ": hardness"), H, nd, u, sym="H_i", eq=_EQ_H[meth], eqn=eqn)
        c.use("serie")                                # die Eindrücke stehen in der Reihenfolge der Messung
        _series(c, "ser", [r["value"] for r in ok], ("Härte", "Hardness"), "H", u, 1)
    c.use("umwertung")
    cv = res.get("converted")
    if cv and cv.get("value") is not None:
        x1, y1, x2, y2 = cv.get("bracket") or (None, None, None, None)
        eqn_cv = c.f(r"y = # + (# - #)\,\frac{# - #}{# - #} = #", _v(y1), _v(res["stats"]["mean"]), _v(x1), _v(y2), _v(y1), _v(x2), _v(x1),
                     _v(cv["value"]))
        c.say("conv", "y", r"y = y_1 + (x - x_1)\,\frac{y_2 - y_1}{x_2 - x_1}", num=cv["value"],
              unit="Rm" if (req.get("convert") or {}).get("to") == "Rm" else "", eqn=eqn_cv)
    if res.get("rule") and not res.get("converted"):
        c.say("RmRule", "R_m", r"R_m \approx 3.3\,\mathrm{HV}",
              c.f(r"R_m \approx 3.3 \cdot # = #", (res["stats"]["mean"], 1), (res["rule"]["value"], 0)), num=res["rule"]["value"], unit="MPa")
    g = res.get("grain")
    if g:
        c.use("korn")
        if "l_mm" in g:
            q = req.get("grain") or {}
            c.say("G", "G", r"G = -6.6457\lg\bar\ell - 3.298",
                  c.f(r"G = -6.6457\lg # - 3.298 = #", (g["l_mm"], 4), (g["G"], 2)), num=g["G"])
            c.say("l", r"\bar\ell", r"\bar\ell = \frac{L_T}{M\,N}",
                  c.f(r"\bar\ell = \frac{#}{# \cdot #} \cdot 10^3 = #", (_float(q.get("L")), 2), (_float(q.get("M") or 1), 0),
                      (_float(q.get("N")), 0), (g["l_um"], 2)), num=g["l_um"], unit="µm")
        else:
            c.say("G", "G", r"G = 3.321928\lg N_A - 2.954",
                  c.f(r"G = 3.321928\lg # - 2.954 = #", (g["NA"], 2), (g["G"], 2)), num=g["G"])
            c.add("NA", c.t("Körner je mm²", "Grains per mm²"), g.get("NA"), 2, "1/mm²", sym="N_A", kind="input")
            c.add("dG", c.t("Mittlerer Korndurchmesser", "Mean grain diameter"), g.get("d_um"), 2, "µm", sym="d",
                  eq=r"d = \frac{10^3}{\sqrt{N_A}}", eqn=c.f(r"d = \frac{10^3}{\sqrt{#}} = #", (g["NA"], 2), (g["d_um"], 2)))
    hp = res.get("hp")
    if hp:
        c.use("hp")
        line = r"\sigma_y = \sigma_0 + k_y\,d^{-1/2}"
        hf = linreg(hp["x"], hp["y"])
        hl = r"\sigma_y = # + #\,d^{-1/2}"
        c.say("hpSigma0", r"\sigma_0", line, num=hp["sigma0"], unit="MPa", eqn=_fit_eqn(c, hl, hf["a"], hf["b"], hf["n"], r"\sigma_0", hp["sigma0"], 2))
        c.say("hpK", "k_y", line, num=hp["k"], unit="MPa√m", eqn=_fit_eqn(c, hl, hf["a"], hf["b"], hf["n"], "k_y", hp["k"], 4))
        c.add("hpS0", c.t("Standardfehler von σ₀", "Standard error of σ₀"), hp.get("s_sigma0"), 2, "MPa", sym=r"s_{\sigma_0}", eq=_EQ_SE_A.replace("s_a", r"s_{\sigma_0}"), eqn=_se_a(c, hf, r"s_{\sigma_0}", hp.get("s_sigma0"), 2))
        c.add("hpSk", c.t("Standardfehler von ky", "Standard error of ky"), hp.get("s_k"), 4, "MPa√m", sym="s_{k_y}", eq=_EQ_SE_B.replace("s_b", "s_{k_y}"), eqn=_se_b(c, hf, "s_{k_y}", hp.get("s_k"), 4))
        c.add("hpR2", "R² (Hall-Petch)", hp.get("r2"), 4, sym="R^2", eq=_R2, eqn=_r2n(c, hp["x"], hp["y"], hf["a"], hf["b"], hp.get("r2")))
        c.add("hpN", c.t("Punkte der Geraden", "Points of the line"), hp.get("n"), 0, sym="n", kind="count")


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------- Korrosion, Kriechen
def _korrosion(c: Cat, res: dict, req: dict) -> None:
    fa, fc = res["fit_a"], res["fit_c"]
    c.use("tafel")
    lgi = math.log10(res["icorr"])
    c.say("Ecorr", "E_{corr}", r"E_{corr} = a_a + b_a\lg i_{corr}",
          c.f(r"E_{corr} = # + # \cdot # = #", (fa["a"], 4), (fa["b"], 4), (lgi, 3), (res["Ecorr"], 3)), num=res["Ecorr"], unit="V")
    c.say("icorr", "i_{corr}", r"\lg i_{corr} = \frac{a_c - a_a}{b_a - b_c}",
          c.f(r"\lg i_{corr} = \frac{# - #}{# - #} = #", (fc["a"], 4), (fa["a"], 4), (fa["b"], 4), (fc["b"], 4), (lgi, 3)),
          num=res["icorr"], unit="µA/cm²")
    c.say("ba", r"\beta_a", r"\beta_a = 10^3\,b_a", c.f(r"\beta_a = 10^3 \cdot # = #", (fa["b"], 4), (res["ba"], 1)), num=res["ba"], unit="mV/dec")
    c.say("bc", r"\beta_c", r"\beta_c = -10^3\,b_c", c.f(r"\beta_c = -10^3 \cdot # = #", (fc["b"], 4), (res["bc"], 1)), num=res["bc"], unit="mV/dec")
    line = r"E = a + b\lg i"
    ln = r"E = # + # \lg i"
    c.add("fitAa", c.t("Anodische Gerade: Achsenabschnitt", "Anodic line: intercept"), fa["a"], 4, "V", sym="a_a", eq=line, eqn=_fit_eqn(c, ln, fa["a"], fa["b"], res.get("n_a"), "a_a", fa["a"], 4))
    c.add("fitAb", c.t("Anodische Gerade: Steigung", "Anodic line: slope"), fa["b"], 4, "V/dec", sym="b_a", eq=line, eqn=_fit_eqn(c, ln, fa["a"], fa["b"], res.get("n_a"), "b_a", fa["b"], 4))
    c.add("fitCa", c.t("Kathodische Gerade: Achsenabschnitt", "Cathodic line: intercept"), fc["a"], 4, "V", sym="a_c", eq=line, eqn=_fit_eqn(c, ln, fc["a"], fc["b"], res.get("n_c"), "a_c", fc["a"], 4))
    c.add("fitCb", c.t("Kathodische Gerade: Steigung", "Cathodic line: slope"), fc["b"], 4, "V/dec", sym="b_c", eq=line, eqn=_fit_eqn(c, ln, fc["a"], fc["b"], res.get("n_c"), "b_c", fc["b"], 4))
    c.add("r2a", c.t("R² anodisch", "R² anodic"), res.get("r2_a"), 3, sym="R_a^2", eq=_R2, eqn=c.f(r"n = #,\quad " + _R2 + " = #", (res.get("n_a"), 0), (res.get("r2_a"), 3)))
    c.add("r2c", c.t("R² kathodisch", "R² cathodic"), res.get("r2_c"), 3, sym="R_c^2", eq=_R2, eqn=c.f(r"n = #,\quad " + _R2 + " = #", (res.get("n_c"), 0), (res.get("r2_c"), 3)))
    c.add("nA", c.t("Punkte im anodischen Ast", "Points in the anodic branch"), res.get("n_a"), 0, sym="n_a", kind="count")
    c.add("nC", c.t("Punkte im kathodischen Ast", "Points in the cathodic branch"), res.get("n_c"), 0, sym="n_c", kind="count")
    c.add("Ecorr0", c.t("Ruhepotential der Auswertung", "Open-circuit potential used"), res.get("E_corr_input"), 3, "V", sym="E_0", kind="input" if req.get("Ecorr") not in (None, "") else "measured")
    if res.get("Rp"):
        c.use("rp")
        c.say("Rp", "R_p", r"R_p = \left.\frac{\mathrm{d}E}{\mathrm{d}i}\right|_{|\eta| \le 10\,\mathrm{mV}}", num=res["Rp"], unit="Ω·cm²", eqn=c.f(r"n = #,\quad R_p = \left.\frac{\mathrm{d}E}{\mathrm{d}i}\right|_{|\eta| \le 10\,\mathrm{mV}} = #", (res.get("n_Rp"), 0), _v(res["Rp"])))
        c.add("B", c.t("Stern-Geary-Konstante", "Stern-Geary constant"), res.get("B"), 4, "V", sym="B",
              eq=r"B = \frac{\beta_a\,\beta_c}{2.303\,(\beta_a + \beta_c)}",
              eqn=c.f(r"B = \frac{# \cdot #}{2.303\,(# + #)} \cdot 10^{-3} = #", (res["ba"], 1), (res["bc"], 1), (res["ba"], 1), (res["bc"], 1),
                      (res.get("B"), 4)))
        if res.get("icorr_sg") is not None:
            c.add("icorrSG", c.t("Korrosionsstromdichte nach Stern-Geary", "Corrosion current density after Stern-Geary"), res["icorr_sg"], 3,
                  "µA/cm²", sym=r"i_{corr,SG}", eq=r"i_{corr,SG} = \frac{B}{R_p}",
                  eqn=c.f(r"i_{corr,SG} = \frac{#}{#} \cdot 10^6 = #", (res["B"], 4), (res["Rp"], 1), (res["icorr_sg"], 3)))
    bv = res.get("bv") or {}
    if bv and not bv.get("error"):
        c.use("bv")
        eq = r"i = i_{corr}\left[10^{\eta/\beta_a} - 10^{-\eta/\beta_c}\right],\quad \eta = E - E_{corr}"

        def bv_eqn(lhs, v, nd):
            return c.f(r"i = #\left[10^{\eta/#} - 10^{-\eta/#}\right],\quad \eta = E - #,\quad n = #,\quad " + lhs + " = #", (bv["icorr"], 3),
                       (bv["ba"] / 1e3, 4), (bv["bc"] / 1e3, 4), (bv.get("Ecorr"), 3), (bv.get("n"), 0), (v, nd))
        c.add("bvI", c.t("Butler-Volmer: i_corr", "Butler-Volmer: i_corr").replace("_", ""), bv["icorr"], 3, "µA/cm²", sym="i_{corr}", eq=eq, eqn=bv_eqn("i_{corr}", bv["icorr"], 3))
        c.add("bvBa", "Butler-Volmer: β_a".replace("_", ""), bv["ba"], 0, "mV/dec", sym=r"\beta_a", eq=eq, eqn=bv_eqn(r"\beta_a", bv["ba"], 0))
        c.add("bvBc", "Butler-Volmer: β_c".replace("_", ""), bv["bc"], 0, "mV/dec", sym=r"\beta_c", eq=eq, eqn=bv_eqn(r"\beta_c", bv["bc"], 0))
        c.add("bvE", c.t("Butler-Volmer: E_corr", "Butler-Volmer: E_corr").replace("_", ""), bv.get("Ecorr"), 3, "V", sym="E_{corr}", eq=eq, eqn=bv_eqn("E_{corr}", bv.get("Ecorr"), 3))
        c.add("bvN", c.t("Butler-Volmer: Punkte", "Butler-Volmer: points"), bv.get("n"), 0, sym="n", kind="count")
    rt = res.get("rate")
    if rt:
        from .corrcreep import K1
        c.use("rate")
        c.say("CR", "CR", r"CR = K_1\,\frac{i_{corr}\,EW}{\rho}",
              c.f(r"CR = # \cdot \frac{# \cdot #}{#} = #", (K1, 5), (res["icorr"], 3), (res["EW"], 3), (res["rho"], 3), (rt["mm_a"], 4)),
              num=rt["mm_a"], unit="mm/a")
        c.add("mpy", c.t("Abtragsrate in mpy", "Corrosion rate in mpy"), rt.get("mpy"), 3, "mpy", sym=r"CR_{\mathrm{mpy}}",
              eq=r"CR_{\mathrm{mpy}} = \frac{CR}{0.0254}", eqn=c.f(r"CR_{\mathrm{mpy}} = \frac{#}{0.0254} = #", (rt["mm_a"], 4), (rt["mpy"], 3)))
        c.add("uma", c.t("Abtragsrate in µm/a", "Corrosion rate in µm/a"), rt.get("um_a"), 2, "µm/a", sym=r"CR_{\mu\mathrm{m}}",
              eq=r"CR_{\mu\mathrm{m}} = 10^3\,CR", eqn=c.f(r"CR_{\mu\mathrm{m}} = 10^3 \cdot # = #", (rt["mm_a"], 4), (rt["um_a"], 2)))
        met = res.get("metal") or {}
        same = met and abs(float(met.get("EW") or 0) - float(res["EW"])) < 1e-12
        c.add("EW", c.t("Äquivalentgewicht", "Equivalent weight"), res.get("EW"), 3, "g/mol", sym="EW", eq="EW = M/n" if same else "",
              eqn=c.f("EW = #/# = #", (met.get("M"), 3), (met.get("n"), 0), (res["EW"], 3)) if same else "", kind="" if same else "input")
        c.add("rho", c.t("Dichte", "Density"), res.get("rho"), 3, "g/cm³", sym=r"\rho", kind="literature" if met.get("rho") is not None and abs(float(met["rho"]) - float(res["rho"])) < 1e-12 else "input")
        c.add("K1", c.t("Konstante K1", "Constant K1"), K1, 5, "mm·g/(µA·cm·a)", sym="K_1", kind="literature")
    _polarisation(c, res, req)


def _polarisation(c: Cat, res: dict, req: dict) -> None:
    """Ruhepotential, Passivbereich, Durchbruch, Transienten und Einordnung (labcalc.polarisation)."""
    o = res.get("ocp")
    if o:
        c.use("ocp")
        mean = r"E_{OCP} = \frac{1}{n}\sum_{i} E_i"
        c.say("ocpE", "E_{OCP}", mean, c.f(r"n = #,\quad E_{OCP} = \frac{1}{n}\sum_i E_i = #", (o["n"], 0), (o["E_end"] * 1e3, 1)), num=o["E_end"] * 1e3, unit="mV")
        c.say("ocpDrift", r"\dot E", r"E = a + b\,(t - t_0),\quad \dot E = 6\cdot 10^4\,b",
              c.f(r"E = # + #\,(t - t_0),\quad n = #,\quad \dot E = 6\cdot 10^4 \cdot # = #", _v(o["fit"]["a"]), _v(o["fit"]["b"]), (o["n"], 0), _v(o["fit"]["b"]), (o["drift"], 2)),
              num=o["drift"], unit="mV/min")
        c.add("ocpN", c.t("Punkte im Mittelungsfenster", "Points in the averaging window"), o["n"], 0, sym="n", kind="count")
        c.add("ocpWindow", c.t("Mittelungsfenster", "Averaging window"), o["window_s"], 0, "s", sym="t_w", kind="input")
        c.add("ocpT", c.t("Dauer der Aufzeichnung", "Length of the record"), o["t_total"], 0, "s", sym="t", kind="measured")
        c.add("ocpStart", c.t("Ruhepotential zu Beginn", "Open-circuit potential at the start"), o["E_start"] * 1e3, 1, "mV", sym="E_1", kind="measured")
        c.add("ocpLimit", c.t("Driftgrenze", "Drift limit"), o["drift_limit"], 1, "mV/min", sym=r"\dot E_{max}", kind="input")
        if o.get("E_device") is not None:
            c.add("ocpDevice", c.t("Ruhepotential laut Gerät", "Open-circuit potential as given by the instrument"), o["E_device"] * 1e3, 1, "mV", sym="E_{OCP,dev}", kind="measured")
        if o.get("dE_corr") is not None:
            c.add("ocpDE", c.t("Abstand E_corr zum Ruhepotential", "Distance of E_corr from the open-circuit potential"), o["dE_corr"] * 1e3, 1, "mV",
                  sym=r"\Delta E", eq=r"\Delta E = E_{corr} - E_{OCP}", eqn=c.f(r"\Delta E = # - # = #", (res["Ecorr"] * 1e3, 1), (o["E_end"] * 1e3, 1), (o["dE_corr"] * 1e3, 1)))
    pas, br = res.get("passive"), res.get("breakdown")
    if pas or br or res.get("flags") or res.get("ident"):
        c.use("passiv")
    if pas:
        crit = r"\left|\frac{\mathrm{d}\lg j}{\mathrm{d}E}\right| < 0.5\,\mathrm{dec/V},\ E > E_{corr} + 0.1\,\mathrm{V},\ j < 10^3\,\mu\mathrm{A/cm^2}"
        c.say("passE0", "E_{p,1}", r"E_{p,1} = \min\{E : " + crit + r"\}",
              c.f(r"n = #,\quad E_{p,1} = #", (pas["n"], 0), (pas["E0"], 3)), num=pas["E0"], unit="V")
        c.say("passE1", "E_{p,2}", r"E_{p,2} = \max\{E : " + crit + r"\}",
              c.f(r"n = #,\quad E_{p,2} = #", (pas["n"], 0), (pas["E1"], 3)), num=pas["E1"], unit="V")
        c.say("ipass", "i_{pass}", r"i_{pass} = \operatorname{median}\,j(E),\quad E_{p,1} \le E \le E_{p,2}",
              c.f(r"n = #,\quad j_{min} = #,\quad j_{max} = #,\quad i_{pass} = #", (pas["n"], 0), _v(pas["j_min"]), _v(pas["j_max"]), _v(pas["j_pass"])),
              num=pas["j_pass"], unit="µA/cm²")
        c.add("passWidth", c.t("Breite des Passivbereichs", "Width of the passive range"), pas["width"], 3, "V", sym=r"\Delta E_p",
              eq=r"\Delta E_p = E_{p,2} - E_{p,1}", eqn=c.f(r"\Delta E_p = # - # = #", (pas["E1"], 3), (pas["E0"], 3), (pas["width"], 3)))
        c.add("passN", c.t("Punkte im Passivbereich", "Points in the passive range"), pas["n"], 0, sym="n_p", kind="count")
    if br:
        c.say("Eb", "E_b", r"E_b = E_i + (E_{i+1} - E_i)\,\frac{\lg j_b - \lg j_i}{\lg j_{i+1} - \lg j_i},\quad j_i < j_b \le j_{i+1}",
              c.f(r"E_b = # + (# - #)\,\frac{\lg # - \lg #}{\lg # - \lg #} = #", (br["E_before"], 3), (br["E_after"], 3), (br["E_before"], 3),
                  _v(br["level"]), _v(br["j_before"]), _v(br["j_after"]), _v(br["j_before"]), (br["E_b"], 3)), num=br["E_b"], unit="V")
    c.add("jb", c.t("Durchbruchkriterium", "Breakdown criterion"), res.get("j_b"), 0, "µA/cm²", sym="j_b", kind="input")
    c.say("nTrans", "n_t", r"n_t = \#\{i:\ j_{i-1} > 2\,j_i,\ E_i > E_{i-1}\}", c.f(r"n_t = #", (res.get("transients"), 0)), num=res.get("transients"))
    fl = res.get("flags") or {}
    if fl:
        c.add("nOver", c.t("Punkte mit Überlastmeldung", "Points flagged overload"), fl.get("n_over"), 0, sym="n_{ov}", kind="count")
        c.add("nLost", c.t("Punkte mit nicht gehaltenem Potential", "Points with the potential not held"), fl.get("n_lost"), 0, sym="n_{iR}",
              eq=r"n_{iR} = \#\{i:\ |E_{appl,i} - E_{WE,i}| > 0.05\,\mathrm{V}\}", eqn=c.f(r"n_{iR} = #", (fl.get("n_lost"), 0)))
    c.add("Emax", c.t("Endpotential des Durchlaufs", "Final potential of the scan"), res.get("E_max"), 3, "V", sym="E_{max}", kind="measured")
    ide = res.get("ident")
    if ide and ide.get("candidates"):
        c.use("ident")
        sc = r"S = \frac{n_{+} + 0{,}5\,n_{(+)}}{n}" if c.de else r"S = \frac{n_{+} + 0.5\,n_{(+)}}{n}"
        top = ide["candidates"][0]
        c.say("identScore", "S", sc, c.f(r"S = \frac{# + 0{,}5\cdot #}{#} = #\,\%" if c.de else r"S = \frac{# + 0.5\cdot #}{#} = #\,\%",
                                         (top["n_ok"], 0), (top["n_weak"], 0), (top["n"], 0), (top["score"] * 100, 0)),
              num=top["score"] * 100, unit="%")
        for k, cnd in enumerate(ide["candidates"][:6]):
            c.add(f"ident-{cnd['id']}", c.t(f"Übereinstimmung: {cnd['de']}", f"Consistency: {cnd['en']}"), cnd["score"] * 100, 0, "%", sym=f"S_{{{k + 1}}}", eq=sc,
                  eqn=c.f(r"S = \frac{# + 0{,}5\cdot #}{#} = #\,\%" if c.de else r"S = \frac{# + 0.5\cdot #}{#} = #\,\%",
                          (cnd["n_ok"], 0), (cnd["n_weak"], 0), (cnd["n"], 0), (cnd["score"] * 100, 0)))
            if cnd.get("rate"):
                from .corrcreep import K1
                c.add(f"ident-{cnd['id']}-CR", c.t(f"Abtragsrate, falls {cnd['de']}", f"Corrosion rate if {cnd['en']}"), cnd["rate"]["mm_a"], 4, "mm/a", sym="CR",
                      eq=r"CR = K_1\,\frac{i_{corr}\,EW}{\rho}", eqn=c.f(r"CR = # \cdot \frac{# \cdot EW}{\rho} = #", (K1, 5), (res["icorr"], 3), (cnd["rate"]["mm_a"], 4)))
        ob = ide.get("observed") or {}
        if ob.get("Ecorr_sce") is not None:
            from labcalc import polarisation as PZ
            r = PZ.references().get(ide.get("ref") or "") or {}
            c.add("EcorrSCE", c.t("E_corr auf der SCE-Skala", "E_corr on the SCE scale"), ob["Ecorr_sce"], 3, "V", sym="E_{corr,SCE}",
                  eq=r"E_{SCE} = E + (E_{ref} - 0.2412\,\mathrm{V})", eqn=c.f(r"E_{corr,SCE} = # + (# - 0.2412) = #", (res["Ecorr"], 3), (r.get("E_vs_SHE"), 4), (ob["Ecorr_sce"], 3)))
            if ob.get("Eb_sce") is not None:
                c.add("EbSCE", c.t("E_b auf der SCE-Skala", "E_b on the SCE scale"), ob["Eb_sce"], 3, "V", sym="E_{b,SCE}",
                      eq=r"E_{SCE} = E + (E_{ref} - 0.2412\,\mathrm{V})", eqn=c.f(r"E_{b,SCE} = # + (# - 0.2412) = #", ((res.get("breakdown") or {}).get("E_b"), 3), (r.get("E_vs_SHE"), 4), (ob["Eb_sce"], 3)))
    _cyclic(c, res)


def _cyclic(c: Cat, res: dict) -> None:
    """Rücklauf (ASTM G61), PREN und kritische Lochfrasstemperatur (ASTM G150)."""
    cy = res.get("cyclic")
    if cy:
        c.use("zyklisch")
        c.say("Evertex", "E_{v}", r"E_{v} = \max_i E_i", c.f(r"E_{v} = #", (cy["E_vertex"], 3)), num=cy["E_vertex"], unit="V")
        c.add("Evertex", c.t("Umkehrpotential", "Vertex potential"), cy["E_vertex"], 3, "V", sym="E_{v}", eq=r"E_{v} = \max_i E_i",
              eqn=c.f(r"E_{v} = #", (cy["E_vertex"], 3)))
        d = r"d(E) = \lg|j_{rev}(E)| - \lg|j_{fwd}(E)|"
        if cy.get("E_prot") is not None:
            c.say("Eprot", "E_{prot}", d + r",\quad d(E_{prot}) = 0", c.f(r"n = #,\quad E_{prot} = #", (cy["n_rev"], 0), (cy["E_prot"], 3)), num=cy["E_prot"], unit="V")
            if cy.get("E_prot_minus_Ecorr") is not None:
                c.add("EprotEcorr", c.t("Abstand E_prot zu E_corr", "Distance of E_prot from E_corr"), cy["E_prot_minus_Ecorr"] * 1e3, 0, "mV", sym=r"\Delta E_{prot}",
                      eq=r"\Delta E_{prot} = E_{prot} - E_{corr}", eqn=c.f(r"\Delta E_{prot} = # - # = #", (cy["E_prot"] * 1e3, 0), (res["Ecorr"] * 1e3, 0), (cy["E_prot_minus_Ecorr"] * 1e3, 0)))
            if cy.get("Eb_minus_E_prot") is not None:
                c.add("EbEprot", c.t("Abstand E_b zu E_prot", "Distance of E_b from E_prot"), cy["Eb_minus_E_prot"] * 1e3, 0, "mV", sym=r"\Delta E_{b}",
                      eq=r"\Delta E_{b} = E_b - E_{prot}", eqn=c.f(r"\Delta E_{b} = # - # = #", (res["breakdown"]["E_b"] * 1e3, 0), (cy["E_prot"] * 1e3, 0), (cy["Eb_minus_E_prot"] * 1e3, 0)))
        if cy.get("area_decV") is not None:
            c.say("loopDec", "A_{lg}", r"A_{lg} = \int d(E)\,\mathrm{d}(-E)", c.f(r"n = #,\quad A_{lg} = #", (cy["n_rev"], 0), (cy["area_decV"], 3)), num=cy["area_decV"], unit="dec·V")
            c.add("loopCur", c.t("Schleifenfläche im Strom", "Loop area in current"), cy["area_uAV"], 3, "µA·V/cm²", sym="A_j",
                  eq=r"A_j = \int (|j_{rev}| - |j_{fwd}|)\,\mathrm{d}(-E)", eqn=c.f(r"A_j = #", _v(cy["area_uAV"])))
        if cy.get("E_rcorr") is not None:
            c.add("Ercorr", c.t("Zweites Korrosionspotential im Rücklauf", "Second corrosion potential on the reverse scan"), cy["E_rcorr"], 3, "V", sym="E_{corr,2}",
                  eq=r"j_{rev}(E_{corr,2}) = 0", eqn=c.f(r"E_{corr,2} = #", (cy["E_rcorr"], 3)))
    pr = res.get("pren")
    if pr or res.get("cpt"):
        c.use("lochfrass")
    if pr:
        k = {"N16": (3.3, 16, 0), "N30": (3.3, 30, 0), "W": (3.3, 16, 1.65)}[pr["form"]]
        cm = pr["composition"]
        eq = c.f(r"PREN = Cr + #\,Mo + #\,N" + (r" + #\,W" if k[2] else ""), *([(k[0], 1), (k[1], 0)] + ([(k[2], 2)] if k[2] else [])))
        c.say("PREN", "PREN", eq, c.f(r"PREN = # + # \cdot # + # \cdot #" + (r" + # \cdot #" if k[2] else "") + " = #",
                                       *([(cm["Cr"], 2), (k[0], 1), (cm["Mo"], 2), (k[1], 0), (cm["N"], 3)] + ([(k[2], 2), (cm["W"], 2)] if k[2] else []) + [(pr["PREN"], 1)])),
              num=pr["PREN"])
    cp = (res.get("cpt") or {}).get("result")
    if cp:
        c.say("CPT", "CPT", r"CPT = T(t_1),\quad |j(t)| > j_{c}\ \forall\, t \in [t_1, t_1 + t_h]",
              c.f(r"j_c = #,\quad t_h = #,\quad CPT = #", (res["cpt"]["level"], 0), (res["cpt"]["hold_s"], 0), (cp["CPT"], 1)), num=cp["CPT"], unit="°C")
        c.add("CPTt", c.t("Zeit bis zum Kriterium", "Time to the criterion"), cp["t"], 0, "s", sym="t_1", kind="measured")
    _galvanic(c, res)
    _pourbaix(c, res)
    _refcurve(c, res)
    _overlay(c, res)
    _coupon(c, res)
    _cp(c, res)


def _overlay(c: Cat, res: dict) -> None:
    """Mehrere Proben in einem Bild (EC-5): Mittelwert und Standardabweichung über die Kurven."""
    ov = res.get("overlay")
    if not ov:
        return
    st = ov["stats"]
    c.use("vergleich")
    n = st["n"]
    c.say("ovN", "n", num=n, kind="count")

    def mean_sd(km, ks, sym, symk, d, nd):
        """Mittelwert (und Standardabweichung) einer Grösse über die Kurven; ``symk`` ist ihr Zeichen mit Index k."""
        v = d.get("values") or []
        m = d["mean"]
        c.say(km, r"\overline{" + sym + "}", r"\overline{" + sym + r"} = \frac{1}{n}\sum_k " + symk,
              c.f(r"\overline{" + sym + r"} = \frac{" + " + ".join(["(#)"] * len(v)) + "}{#} = #", *[(x, nd) for x in v], (len(v), 0), (m, nd))
              if 0 < len(v) <= 8 else c.f(r"\overline{" + sym + "} = #", (m, nd)), num=m, unit="V" if sym.startswith("E") else "")
        if d.get("s") is not None and ks:
            ss = sum((x - m) ** 2 for x in v)
            c.say(ks, "s_{" + sym + "}", "s_{" + sym + r"} = \sqrt{\frac{\sum_k (" + symk + r" - \overline{" + sym + r"})^2}{n - 1}}",
                  c.f("s_{" + sym + r"} = \sqrt{\frac{#}{#}} = #", (ss, 6), (len(v) - 1, 0), (d["s"], nd)), num=d["s"])
    mean_sd("ovEm", None, "E_{corr}", "E_{corr,k}", st["Ecorr"], 3)
    if st["Ecorr"].get("s") is not None:
        e = st["Ecorr"]
        ss = sum((x - e["mean"]) ** 2 for x in e["values"])
        c.say("ovEs", r"s_{E_{corr}}", r"s_{E_{corr}} = \sqrt{\frac{\sum_k (E_{corr,k} - \overline{E_{corr}})^2}{n - 1}}",
              c.f(r"s_{E_{corr}} = \sqrt{\frac{#\,\mathrm{mV^2}}{#}} = #", (ss * 1e6, 1), (e["n"] - 1, 0), (e["s"] * 1e3, 0)), num=e["s"] * 1e3, unit="mV")
    lg = st["lg_icorr"]
    if lg.get("s") is not None:
        mean_sd("ovLgm", "ovLgs", r"\lg i_{corr}", r"\lg i_{corr,k}", lg, 3)
        c.say("ovF", "f_s", r"f_s = 10^{s_{\lg i_{corr}}}", c.f(r"f_s = 10^{#} = #", (lg["s"], 3), (st["icorr_factor"], 2)), num=st["icorr_factor"])
    c.say("ovIgm", r"i_{corr,g}", r"i_{corr,g} = 10^{\overline{\lg i_{corr}}}", c.f(r"i_{corr,g} = 10^{#} = #", (lg["mean"], 3), _v(st["icorr_gm"])),
          num=st["icorr_gm"], unit="µA/cm²")
    eb = st["Eb"]
    if eb.get("s") is not None:
        mean_sd("ovEbm", None, "E_b", "E_{b,k}", eb, 3)
        ss = sum((x - eb["mean"]) ** 2 for x in eb["values"])
        c.say("ovEbs", r"s_{E_b}", r"s_{E_b} = \sqrt{\frac{\sum_k (E_{b,k} - \overline{E_b})^2}{n_b - 1}}",
              c.f(r"s_{E_b} = \sqrt{\frac{#\,\mathrm{mV^2}}{#}} = #", (ss * 1e6, 1), (eb["n"] - 1, 0), (eb["s"] * 1e3, 0)), num=eb["s"] * 1e3, unit="mV")


def _coupon(c: Cat, res: dict) -> None:
    """Massenverlust gewogener Coupons, ASTM G1 §8.1 (EC-6)."""
    m = res.get("coupon")
    if not m:
        return
    c.use("coupon")
    n = m["n"]
    c.add("mlN", c.t("Zahl der Coupons", "Number of coupons"), n, 0, sym="n", kind="count")
    c.add("mlA", c.t("Fläche je Coupon", "Area per coupon"), m["A"], 3, "cm²", sym="A", kind="input")
    c.add("mlT", c.t("Auslagerungsdauer", "Exposure time"), m["t_h"], 1, "h", sym="T", kind="input")
    if m.get("rho"):
        c.add("mlRho", c.t("Dichte", "Density"), m["rho"], 3, "g/cm³", sym=r"\rho", kind="input" if m["rho_from"] == "coupon" else "literature")
    if n > 1:
        W = m["W_mg"]
        c.add("mlW", c.t("Mittlerer Massenverlust", "Mean mass loss"), m["W_mean"], 2, "mg", sym=r"\bar W", eq=r"\bar W = \frac{1}{n}\sum_i W_i",
              eqn=c.f(r"\bar W = \frac{" + " + ".join(["#"] * n) + "}{#} = #", *[(w, 2) for w in W], (n, 0), (m["W_mean"], 2)) if n <= 6
              else c.f(r"\bar W = \frac{#}{#} = #", (sum(W), 2), (n, 0), (m["W_mean"], 2)))
    elif not (m.get("clean") or {}).get("used"):
        c.add("mlW", c.t("Massenverlust", "Mass loss"), m["W_mean"], 2, "mg", sym="W", kind="measured")
    cc = m.get("clean")
    if cc:
        a1, b1, a2, b2 = cc["AB"]["a"], cc["AB"]["b"], cc["BC"]["a"], cc["BC"]["b"]
        c.add("mlCleanN", c.t("Reinigungsschritte", "Cleaning steps"), cc["n"], 0, sym="k", kind="count")
        c.add("mlnB", c.t("Reinigungen bis Punkt B", "Cleanings to point B"), cc["n_B"], 2, sym="n_B", eq=r"n_B = \frac{a_2 - a_1}{b_1 - b_2}",
              eqn=c.f(r"n_B = \frac{# - #}{# - #} = #", (a2, 3), (a1, 3), (b1, 3), (b2, 3), (cc["n_B"], 2)))
        c.say("mlWB", "W_B", r"W_B = a_1 + b_1\,n_B", c.f(r"W_B = # + # \cdot # = #", (a1, 3), (b1, 3), (cc["n_B"], 2), (cc["W_B"], 2)), num=cc["W_B"], unit="mg")
        for k, (a, b), lab in (("mlAB", (a1, b1), ("Gerade AB (Korrosionsprodukte)", "Line AB (corrosion products)")),
                               ("mlBC", (a2, b2), ("Gerade BC (Grundmetall)", "Line BC (base metal)"))):
            c.add(k + "b", c.t(*lab) + c.t(": Steigung", ": slope"), b, 3, "mg", sym="b", eq=r"W = a + b\,n",
                  eqn=c.f(r"W = # + # \cdot n", (a, 3), (b, 3)))
    flux = r"\dot m = \frac{2.40\cdot 10^{5}\,W}{A\,T}"
    c.say("mlFlux", r"\dot m", flux, c.f(r"\dot m = \frac{2.40\cdot 10^{5} \cdot #}{# \cdot #} = #", (m["W_mean"] / 1000, 5), (m["A"], 3), (m["t_h"], 1), _v(m["flux"])),
          num=m["flux"], unit="g/(m²·d)")
    if m.get("mm_a") is not None:
        cr = r"CR = \frac{8.76\cdot 10^{4}\,W}{A\,T\,\rho}"
        c.say("mlCR", "CR", cr, c.f(r"CR = \frac{8.76\cdot 10^{4} \cdot #}{# \cdot # \cdot #} = #", (m["W_mean"] / 1000, 5), (m["A"], 3), (m["t_h"], 1), (m["rho"], 3), _v(m["mm_a"])),
              num=m["mm_a"], unit="mm/a")
        c.add("mlMpy", c.t("Abtragsrate in mpy", "Corrosion rate in mpy"), m["mpy"], 3, "mpy", sym=r"CR_{mpy}",
              eq=r"CR_{mpy} = \frac{3.45\cdot 10^{6}\,W}{A\,T\,\rho}",
              eqn=c.f(r"CR_{mpy} = \frac{3.45\cdot 10^{6} \cdot #}{# \cdot # \cdot #} = #", (m["W_mean"] / 1000, 5), (m["A"], 3), (m["t_h"], 1), (m["rho"], 3), _v(m["mpy"])))
        if m.get("s") is not None:
            c.add("mlS", c.t("Standardabweichung der Abtragsrate", "Standard deviation of the corrosion rate"), m["s"], 4, "mm/a", sym="s_{CR}",
                  eq=r"s_{CR} = \sqrt{\frac{\sum_i (CR_i - \overline{CR})^2}{n - 1}}",
                  eqn=c.f(r"s_{CR} = \sqrt{\frac{#}{#}} = #", _v(sum((x - m["mm_a"]) ** 2 for x in m["per_mm"])), (n - 1, 0), _v(m["s"])))
            c.say("mlRsd", "s_{rel}", r"s_{rel} = s_{CR} / \overline{CR}", c.f(r"s_{rel} = # / # = #", _v(m["s"]), _v(m["mm_a"]), (m["rsd"] * 100, 1)),
                  num=m["rsd"] * 100, unit="%")
        if m.get("ratio") is not None:
            c.say("mlRatio", r"CR_{EC}/CR_{G1}", r"CR_{EC}/CR_{G1}",
                  c.f(r"CR_{EC}/CR_{G1} = # / # = #", _v(m["ec_mm_a"]), _v(m["mm_a"]), (m["ratio"], 2)), num=m["ratio"])


def _cp(c: Cat, res: dict) -> None:
    """Schutzstrombedarf und Anodenmasse nach DNV-RP-B401 (2010), EC-6."""
    d = res.get("cp")
    if not d:
        return
    c.use("kks")
    fc, i = d["f_c"], d["i"]
    c.add("cpA", c.t("Geschützte Fläche", "Protected area"), d["A"], 2, "m²", sym="A_c", kind="input")
    c.add("cpTf", c.t("Auslegungsdauer", "Design life"), d["t_f"], 0, "a", sym="t_f", kind="input")
    for key, k, lab, sym in (("cpii", "initial", ("Schutzstromdichte Anfang", "Design current density, initial"), "i_{ci}"),
                             ("cpim", "mean", ("Schutzstromdichte Mittel", "Design current density, mean"), "i_{cm}"),
                             ("cpif", "final", ("Schutzstromdichte Ende", "Design current density, final"), "i_{cf}")):
        c.add(key, c.t(*lab), i[k], 3, "A/m²", sym=sym, kind="literature")
    if fc.get("a") is not None:
        c.add("cpa", c.t("Beschichtungskonstante a", "Coating constant a"), fc["a"], 3, sym="a", kind="literature")
        c.add("cpb", c.t("Beschichtungskonstante b", "Coating constant b"), fc["b"], 3, "1/a", sym="b", kind="literature")
        c.add("cpfci", c.t("Beschichtungsfaktor Anfang", "Coating breakdown factor, initial"), fc["fci"], 3, sym="f_{ci}", eq="f_{ci} = a", eqn=c.f("f_{ci} = #", (fc["fci"], 3)))
        c.add("cpfcm", c.t("Beschichtungsfaktor Mittel", "Coating breakdown factor, mean"), fc["fcm"], 3, sym="f_{cm}", eq=r"f_{cm} = a + b\,t_f/2",
              eqn=c.f(r"f_{cm} = # + # \cdot # / 2 = #", (fc["a"], 3), (fc["b"], 3), (d["t_f"], 0), (fc["fcm"], 3)))
        c.add("cpfcf", c.t("Beschichtungsfaktor Ende", "Coating breakdown factor, final"), fc["fcf"], 3, sym="f_{cf}", eq=r"f_{cf} = a + b\,t_f",
              eqn=c.f(r"f_{cf} = # + # \cdot # = #", (fc["a"], 3), (fc["b"], 3), (d["t_f"], 0), (fc["fcf"], 3)))
    for k, s, ik, fk in (("cpIci", "I_{ci}", "initial", "fci"), ("cpIcm", "I_{cm}", "mean", "fcm"), ("cpIcf", "I_{cf}", "final", "fcf")):
        val = {"cpIci": d["I_ci"], "cpIcm": d["I_cm"], "cpIcf": d["I_cf"]}[k]
        lab = {"cpIci": ("Schutzstrom Anfang", "Current demand, initial"), "cpIcm": ("Schutzstrom Mittel", "Current demand, mean"),
               "cpIcf": ("Schutzstrom Ende", "Current demand, final")}[k]
        eq = s + r" = A_c\,i_{c" + ik[0] + r"}\,f_{c" + ik[0] + "}"
        eqn = c.f(s + r" = # \cdot # \cdot # = #", (d["A"], 2), (i[ik], 3), (fc[fk], 3), _v(val))
        if not c.add(k, c.t(*lab), val, 2, "A", sym=s, eq=eq, eqn=eqn):
            c.say(k, s, eq, eqn, num=val, unit="A")
    c.add("cpEps", c.t("Elektrochemische Kapazität der Anode", "Electrochemical capacity of the anode"), d["eps"], 0, "Ah/kg", sym=r"\varepsilon", kind="literature")
    c.add("cpU", c.t("Ausnutzungsfaktor", "Utilisation factor"), d["u"], 2, sym="u", kind="literature")
    c.add("cpEcc", c.t("Arbeitspotential der Anode (vs. Ag/AgCl/Meerwasser)", "Closed-circuit potential of the anode (vs Ag/AgCl/seawater)"), d["E_cc"], 2, "V", sym="E_{a}", kind="literature")
    c.say("cpM", "M_a", r"M_a = \frac{I_{cm}\,t_f\cdot 8760}{u\,\varepsilon}",
          c.f(r"M_a = \frac{# \cdot # \cdot 8760}{# \cdot #} = #", _v(d["I_cm"]), (d["t_f"], 0), (d["u"], 2), (d["eps"], 0), _v(d["M_a"])), num=d["M_a"], unit="kg")


def _pourbaix(c: Cat, res: dict) -> None:
    """Gemessenes E_corr im Potential-pH-Diagramm (EC-7)."""
    pb = res.get("pourbaix")
    if not pb:
        return
    p = pb["point"]
    c.use("pourbaix")
    c.say("EcorrSHE", r"E_{corr,SHE}", r"E_{corr,SHE} = E_{corr} + E_{ref,SHE}",
          c.f(r"E_{corr,SHE} = # + # = #,\quad pH = #", (p["E_meas"], 3), (p["shift"], 3), (p["E"], 3), (p["pH"], 1)),
          num=p["E"], unit="V")


def _refcurve(c: Cat, res: dict) -> None:
    """Abstand der Probe zu einer gespeicherten Referenzkurve (EC-13)."""
    rc = res.get("refcurve")
    if not rc:
        return
    d = rc["compare"]
    c.use("referenz")
    if "dEcorr" in d:
        c.say("refDEcorr", r"\Delta E_{corr}", r"\Delta E_{corr} = E_{corr} - E_{corr,ref}",
              c.f(r"\Delta E_{corr} = # - # = #", (res["Ecorr"] * 1e3, 0), (rc["Ecorr"] * 1e3, 0), (d["dEcorr"] * 1e3, 0)), num=d["dEcorr"] * 1e3, unit="mV")
    if "dlg_icorr" in d:
        c.say("refDlgI", r"\Delta\lg i_{corr}", r"\Delta\lg i_{corr} = \lg i_{corr} - \lg i_{corr,ref}",
              c.f(r"\Delta\lg i_{corr} = \lg # - \lg # = #", _v(res["icorr"]), _v(rc["icorr"]), (d["dlg_icorr"], 2)), num=d["dlg_icorr"])
    if "dEb" in d:
        c.say("refDEb", r"\Delta E_{b}", r"\Delta E_{b} = E_{b} - E_{b,ref}",
              c.f(r"\Delta E_{b} = # - # = #", (res["breakdown"]["E_b"] * 1e3, 0), (rc["Eb"] * 1e3, 0), (d["dEb"] * 1e3, 0)), num=d["dEb"] * 1e3, unit="mV")


def _galvanic(c: Cat, res: dict) -> None:
    """Galvanische Reihe (Paar) und Evans-Kopplung zweier Kurven (EC-5)."""
    g = res.get("galvanic") or {}
    gs, ev = g.get("series"), g.get("evans")
    if not (gs or ev):
        return
    c.use("galvanisch")
    if gs:
        a, k = gs["anode"], gs["cathode"]
        c.say("galvDE", r"\Delta E", r"\Delta E = \bar E_{K} - \bar E_{A},\quad \bar E = (E_{lo} + E_{hi})/2",
              c.f(r"\Delta E = # - # = #", (k["mid"], 3), (a["mid"], 3), (gs["dE"], 3)), num=gs["dE"], unit="V")
        c.add("galvDEmax", c.t("Grösste Differenz der Spannen", "Largest difference of the ranges"), gs["dE_max"], 2, "V", sym=r"\Delta E_{max}",
              eq=r"\Delta E_{max} = E_{K,hi} - E_{A,lo}", eqn=c.f(r"\Delta E_{max} = # - # = #", (k["E"][1], 2), (a["E"][0], 2), (gs["dE_max"], 2)))
        c.add("galvLimit", c.t("Grenze der Umgebung", "Limit of the environment"), gs["limit"], 2, "V", sym=r"\Delta E_{zul}", kind="input")
    if ev:
        A1, A2 = ev["areas"]
        c.say("Ecouple", "E_c", r"A_1\,j_1(E_c) + A_2\,j_2(E_c) = 0", c.f(r"A_1 = #,\quad A_2 = #,\quad E_c = #", (A1, 3), (A2, 3), (ev["E_couple"], 3)),
              num=ev["E_couple"], unit="V")
        c.say("Igalv", "I_g", r"I_g = A_A\,j_A(E_c)", c.f(r"I_g = #", _v(ev["I_galv"])), num=ev["I_galv"], unit="µA")
        c.say("jGalvAnode", "j_A", r"j_A = I_g / A_A", c.f(r"j_A = # / # = #", _v(ev["I_galv"]), (A1 if ev["anode"] == 1 else A2, 3), _v(ev["j_anode"])),
              num=ev["j_anode"], unit="µA/cm²")


def _kriechen(c: Cat, res: dict, req: dict) -> None:
    import numpy as np
    lmp = res.get("lmp")
    if lmp:
        c.use("lmp")
        fit_eq = r"\lg\sigma = \sum_k c_k\,p^k,\quad p = \frac{P}{1000},\quad P = T\,(C + \lg t_r)"
        c.say("C", "C", "" if not lmp.get("C_fitted") else       # sonst eine Eingabe
              r"C = \arg\min_C \sum_i (\lg\sigma_i - \widehat{\lg\sigma}_i)^2", num=lmp["C"], eqn=c.f(r"C = \arg\min_C \sum_i (\lg\sigma_i - \widehat{\lg\sigma}_i)^2 = #", (lmp["C"], 3)) if lmp.get("C_fitted") else "",
              kind="" if lmp.get("C_fitted") else "input")
        ly = np.asarray(lmp["lg_sigma"], float)
        lres = ly - np.polyval(lmp["coef"], np.asarray(lmp["P"], float) / 1e3)
        c.add("lmpR2", "R² (Larson-Miller)", lmp.get("r2"), 4, sym="R^2", eq=r"R^2 = 1 - \frac{\sum_i (\lg\sigma_i - \widehat{\lg\sigma}_i)^2}{\sum_i (\lg\sigma_i - \overline{\lg\sigma})^2}", eqn=c.f(r"R^2 = 1 - \frac{#}{#} = #", _v(float((lres ** 2).sum())), _v(float(((ly - ly.mean()) ** 2).sum())), (lmp.get("r2"), 4)))
        c.add("lmpN", c.t("Zahl der Versuche", "Number of tests"), lmp.get("n"), 0, sym="n", kind="count")
        c.add("lmpDeg", c.t("Grad des Polynoms", "Degree of the polynomial"), lmp.get("deg"), 0, sym="g", kind="input")
        coef = lmp.get("coef") or []
        deg = len(coef) - 1
        poly = " + ".join("#" + (rf"\,p^{{{deg - j}}}" if deg - j > 1 else r"\,p" if deg - j == 1 else "") for j in range(deg + 1))
        for j, v in enumerate(coef):
            pw = deg - j
            c.add(f"lmpCoef{pw}", c.t(f"Koeffizient c{pw}", f"Coefficient c{pw}"), v, 4, sym=f"c_{{{pw}}}", eq=fit_eq, eqn=c.f(r"\lg\sigma = " + poly + rf",\quad c_{{{pw}}} = #", *[_v(x) for x in coef], (v, 4)))
        pr = res.get("predict") or {}
        if pr.get("t_h"):
            q = req.get("predict") or {}
            c.use("vorhersage")
            s_, T_ = float(q["s"]), float(q["T"])
            p_ = pr["P"] / 1e3
            poly_p = " + ".join(r"# \cdot #" + (f"^{{{deg - j}}}" if deg - j > 1 else "") if deg - j >= 1 else "#" for j in range(deg + 1))
            poly_v = [y for j, x in enumerate(coef) for y in ((_v(x), (p_, 4)) if deg - j >= 1 else (_v(x),))]
            c.say("tr", "t_r", r"t_r = 10^{P/T - C}",
                  c.f(r"t_r = 10^{#/(# + 273.15) - #} = #", (pr["P"], 0), (T_, 1), (lmp["C"], 2), (pr["t_h"], 0)), num=pr["t_h"], unit="h")
            c.add("prP", c.t("Larson-Miller-Parameter bei der Vorhersage", "Larson-Miller parameter of the prediction"), pr["P"], 0, sym="P",
                  eq=r"\lg\sigma = \sum_k c_k\,(P/1000)^k", eqn=c.f(r"\lg # = " + poly_p + r",\quad P = 10^3 \cdot # = #", (s_, 1), *poly_v, (p_, 4), (pr["P"], 0)))
            c.add("prS", c.t("Spannung der Vorhersage", "Stress of the prediction"), s_, 1, "MPa", sym=r"\sigma", kind="input")
            c.add("prT", c.t("Temperatur der Vorhersage", "Temperature of the prediction"), T_, 1, "°C", sym="T", kind="input")
    nt = res.get("norton")
    if nt:
        c.use("norton")
        with_q = nt.get("Q_kJ") is not None
        eq = r"\lg\dot\varepsilon = \lg A + n\lg\sigma" + (r" - \frac{Q}{R T\ln 10}" if with_q else "")

        def nt_eqn(lhs, v, nd):
            if with_q:
                return c.f(r"\lg\dot\varepsilon = # + # \lg\sigma - \frac{# \cdot 10^3}{R T\ln 10},\quad N = #,\quad " + lhs + " = #",
                           _v(nt.get("lgA")), _v(nt["n"]), _v(nt["Q_kJ"]), (nt.get("N"), 0), (v, nd))
            return c.f(r"\lg\dot\varepsilon = # + # \lg\sigma,\quad N = #,\quad " + lhs + " = #", _v(nt.get("lgA")), _v(nt["n"]),
                       (nt.get("N"), 0), (v, nd))
        eq_se = r"\sqrt{s^2\,[(X^T X)^{-1}]_{jj}}"
        from .corrcreep import R as R_GAS
        pts = nt.get("points") or []
        ye = np.log10([q["rate"] for q in pts])
        yh = nt.get("lgA") + nt["n"] * np.log10([q["s"] for q in pts])
        if with_q:
            yh = yh - nt["Q_kJ"] * 1e3 / (R_GAS * (np.asarray([q["T"] for q in pts], float) + 273.15) * math.log(10))
        c.say("n", "n", eq, num=nt["n"], eqn=nt_eqn("n", nt["n"], 3))
        if with_q:
            c.say("Q", "Q", eq, num=nt["Q_kJ"], unit="kJ/mol", eqn=nt_eqn("Q", nt["Q_kJ"], 2))
        c.add("lgA", c.t("Konstante lg A", "Constant lg A"), nt.get("lgA"), 4, sym=r"\lg A", eq=eq, eqn=nt_eqn(r"\lg A", nt.get("lgA"), 4))
        c.add("sN", c.t("Standardfehler von n", "Standard error of n"), nt.get("s_n"), 3, sym="s_n", eq="s_n = " + eq_se, eqn=c.f(r"N = #,\quad s_n = " + eq_se + " = #", (nt.get("N"), 0), (nt.get("s_n"), 3)))
        c.add("sQ", c.t("Standardfehler von Q", "Standard error of Q"), nt.get("s_Q"), 2, "kJ/mol", sym="s_Q", eq="s_Q = " + eq_se, eqn=c.f(r"N = #,\quad s_Q = " + eq_se + " = #", (nt.get("N"), 0), (nt.get("s_Q"), 2)))
        c.add("ntR2", "R² (Norton)", nt.get("r2"), 4, sym="R^2", eq=_R2, eqn=c.f(r"R^2 = 1 - \frac{#}{#} = #", _v(float(((ye - yh) ** 2).sum())), _v(float(((ye - ye.mean()) ** 2).sum())), (nt.get("r2"), 4)))
        c.add("ntN", c.t("Punkte im Ausgleich", "Points in the fit"), nt.get("N"), 0, sym="N", kind="count")


_F, _RG = 96485.33212, 8.314462618


def _elektrochemie(c: Cat, res: dict, req: dict) -> None:
    from .bundle import _amp
    c.use("ec-datei")
    c.add("nRows", c.t("Zeilen der Messdatei", "Rows of the data file"), res["file"]["n"], 0, sym="N", kind="count")
    for k, de, en, nd, u, sym in (("area", "Elektrodenfläche", "Electrode area", 4, "cm²", "A"), ("n", "Zahl der Elektronen", "Number of electrons", 0, "", "n")):
        if res.get(k) is not None:
            c.add(k, c.t(de, en), res[k], nd, u, sym=sym, kind="input")
    if res.get("T") is not None:
        c.add("T", c.t("Temperatur", "Temperature"), res["T"] - 273.15, 1, "°C", sym="T", kind="input")
    mode = res["mode"]
    if mode == "cv":
        pk = res["peaks"]
        c.use("ec-cv")
        c.add("vertex", c.t("Umkehrpotential", "Vertex potential"), pk.get("vertex"), 3, "V", sym=r"E_{\lambda}", kind="measured")
        if res.get("v"):
            c.add("v", c.t("Vorschubgeschwindigkeit", "Scan rate"), res["v"] * 1e3, 2, "mV/s", sym="v",
                  kind="measured" if res.get("v_file") and req.get("v") in (None, "") else "input")
        for side, key in (("anodic", "a"), ("cathodic", "c")):
            p = pk.get(side)
            if not p:
                continue
            u, f = _amp(p["ip"], c.lang)
            sd = ("anodisch", "anodic") if key == "a" else ("kathodisch", "cathodic")
            c.say("Ep" + key, f"E_{{p{key}}}", kind="measured")
            c.say("ip" + key, f"i_{{p{key}}}", rf"i_{{p{key}}} = i(E_{{p{key}}}) - (a + b\,E_{{p{key}}})",
                  c.f(rf"i_{{p{key}}} = # - (# + # \cdot #) = #", (p["i"] * f, 4), (p["baseline"][1] * f, 4), (p["baseline"][0] * f, 4), (p["E"], 3), (p["ip"] * f, 4)))
            bl = c.f(r"i_{base} = # + # \cdot E", (p["baseline"][1] * f, 4), (p["baseline"][0] * f, 4))
            c.add(f"base{key}-b", c.t(f"Grundlinie {sd[0]}: Steigung", f"Baseline {sd[1]}: slope"), p["baseline"][0] * f, 4, f"{u}/V", sym="b",
                  eq=r"i_{base} = a + b\,E", eqn=bl + c.f(r",\quad b = #", (p["baseline"][0] * f, 4)))
            c.add(f"base{key}-a", c.t(f"Grundlinie {sd[0]}: Achsenabschnitt", f"Baseline {sd[1]}: intercept"), p["baseline"][1] * f, 4, u, sym="a",
                  eq=r"i_{base} = a + b\,E", eqn=bl + c.f(r",\quad a = #", (p["baseline"][1] * f, 4)))
        if pk.get("dEp") is not None:
            c.say("dEp", r"\Delta E_p", r"\Delta E_p = E_{pa} - E_{pc}", c.f(r"\Delta E_p = # - # = # \,\mathrm{mV}", (pk["Epa"], 3), (pk["Epc"], 3), (pk["dEp"] * 1e3, 0)))
            c.say("Ehalf", "E_{1/2}", r"E_{1/2} = (E_{pa} + E_{pc})/2", c.f(r"E_{1/2} = (# + #)/2 = #", (pk["Epa"], 3), (pk["Epc"], 3), (pk["E_half"], 4)))
            c.add("dEpRev", c.t("ΔE_p reversibel erwartet", "ΔE_p expected if reversible"), pk["dEp_rev"] * 1e3, 1, "mV", sym=r"\Delta E_{p,rev}",
                  eq=r"\Delta E_{p,rev} = 2.218\,RT/(nF)", eqn=c.f(r"\Delta E_{p,rev} = 2.218 \cdot 8.314 \cdot #/(# \cdot 96485) = # \,\mathrm{mV}", (res["T"], 2), (res["n"], 0), (pk["dEp_rev"] * 1e3, 1)))
            c.add("ratio", c.t("Verhältnis der Peakströme", "Ratio of the peak currents"), pk.get("ratio"), 3, sym=r"|i_{pc}/i_{pa}|",
                  eq=r"|i_{pc}/i_{pa}|", eqn=c.f(r"|#/#| = #", (pk["ipc"] * 1e6, 4), (pk["ipa"] * 1e6, 4), (pk.get("ratio"), 3)))
        d = res.get("D_peak")
        if d:
            c.add("Dpeak", c.t("Diffusionskoeffizient aus i_pa", "Diffusion coefficient from i_pa"), d["D"], 3, "cm²/s", sym="D",
                  eq=r"D = \left(\frac{i_{pa}}{0.4463\,nFAc}\right)^2 \frac{RT}{nFv}",
                  eqn=c.f(r"D = \left(\frac{#}{0.4463 \cdot # \cdot 96485 \cdot # \cdot #}\right)^2 \frac{8.314 \cdot #}{# \cdot 96485 \cdot #} = #",
                          (d["ip"], 4), (res["n"], 0), (res["area"], 4), (d["C"] / 1000, 4), (res["T"], 2), (res["n"], 0), (res["v"], 4), (d["D"], 3)))
            c.add("C", c.t("Konzentration", "Concentration"), d["C"], 4, "mol/L", sym="c", kind="input")
        rs = res.get("rs")
        if rs:
            c.use("ec-rs")
            c.add("rsD", c.t("D aus Randles–Ševčík", "D from Randles–Ševčík"), rs["D"], 3, "cm²/s", sym="D",
                  eq=r"D = \left(\frac{s}{0.4463\,nFAc}\right)^2 \frac{RT}{nF}",
                  eqn=c.f(r"D = \left(\frac{#}{0.4463 \cdot # \cdot 96485 \cdot # \cdot #}\right)^2 \frac{8.314 \cdot #}{# \cdot 96485} = #",
                          (rs["slope"], 4), (res["n"], 0), (res["area"], 4), (float(req.get("C")) / 1000, 4), (res["T"], 2), (res["n"], 0), (rs["D"], 3)))
            a6, b6 = rs["intercept"] * 1e6, rs["slope"] * 1e6
            ln = r"i_p = # + # \sqrt v"
            c.add("rsS", c.t("Steigung i_p über √v", "Slope i_p against √v"), b6, 4, "µA/(V/s)^0.5", sym="s", eq=r"i_p = a + s\,\sqrt v",
                  eqn=_fit_eqn(c, ln, a6, b6, rs["n"], "s", b6))
            c.add("rsA", c.t("Achsenabschnitt", "Intercept"), a6, 4, "µA", sym="a", eq=r"i_p = a + s\,\sqrt v",
                  eqn=_fit_eqn(c, ln, a6, b6, rs["n"], "a", a6))
            c.add("rsR2", "R² (Randles–Ševčík)", rs.get("r2"), 4, sym="R^2", eq=_R2,
                  eqn=_r2n(c, [v ** 0.5 for v in rs["v"]], [i * 1e6 for i in rs["ip"]], a6, b6, rs.get("r2")))
            c.add("rsN", c.t("Vorschubgeschwindigkeiten", "Scan rates"), rs["n"], 0, sym="N", kind="count")
            if rs.get("s_D") is not None:
                c.add("rsSD", c.t("Standardfehler von D", "Standard error of D"), rs["s_D"], 3, "cm²/s", sym="s_D", eq=r"s_D = 2D\,s_s/|s|",
                      eqn=c.f(r"s_D = 2 \cdot # \cdot #/|#| = #", (rs["D"], 3), _v(rs["s_slope"] * 1e6), _v(b6), (rs["s_D"], 3)))
    elif mode == "eis":
        c.use("ec-eis")
        c.add("nF", c.t("Frequenzen im Ausgleich", "Frequencies in the fit"), res["n_points"], 0, sym="N", kind="count")
        if res.get("chi2_red"):
            c.add("chi2", c.t("χ² je Freiheitsgrad", "χ² per degree of freedom"), res["chi2_red"], 4, sym=r"\chi^2_{red}",
                  eq=r"\chi^2_{red} = \frac{1}{N_{dof}} \sum_i \frac{|Z_i - \hat Z_i|^2}{|Z_i|^2}",
                  eqn=c.f(r"\chi^2_{red} = \frac{#}{#} = #", _v(res["chi2"]), (round(res["chi2"] / res["chi2_red"]), 0), _v(res["chi2_red"])))
        c.add("resMax", c.t("Grösste relative Abweichung", "Largest relative deviation"), 100 * res["rel_res_max"], 2, "%", sym=r"\delta_{max}",
              eq=r"\delta_{max} = 100\,\max_i |Z_i - \hat Z_i|/|Z_i|",
              eqn=c.f(r"\delta_{max} = 100\,\max_{i \le #} |Z_i - \hat Z_i|/|Z_i| = # \,\%", (res["n_points"], 0), _v(100 * res["rel_res_max"])))
        unit = {"R": "Ω", "C": "F", "Q": "F·s^(α−1)", "W": "Ω·s^-0.5", "L": "H"}
        for n in res["names"]:
            kind = "alpha" if n.endswith("_alpha") else n[0]
            base = n[:-6] if kind == "alpha" else n
            sym = (r"\alpha_{" + base + "}") if kind == "alpha" else (base[0] + "_{" + base[1:] + "}" if len(base) > 1 else base)
            am = sym + r" = \arg\min \sum_{i} |Z_i - \hat Z_i|^2/|Z_i|^2"
            c.add(f"p-{n}", c.t(f"Parameter {n}", f"Parameter {n}"), res["params"][n], 4, "" if kind == "alpha" else unit.get(kind, ""), sym=sym,
                  eq=am, eqn=c.f(sym + r" = \arg\min \sum_{i \le #} |Z_i - \hat Z_i|^2/|Z_i|^2 = #", (res["n_points"], 0), _v(res["params"][n])))
            se = (res.get("stderr") or {}).get(n)
            if se is not None:                   # Ausgleich in q = ln p (α: q = logit α), zurück mit der Delta-Methode
                x = res["params"][n]
                g = x * (1 - x) if kind == "alpha" else x
                lhs = r"s_{" + sym + "}"
                sq = lhs + (r" = " + sym + r"(1-" + sym + r")\,s_q,\ q = \mathrm{logit}\," + sym if kind == "alpha" else r" = " + sym + r"\,s_q,\ q = \ln " + sym)
                c.add(f"se-{n}", c.t(f"Standardfehler {n}", f"Standard error {n}"), se, 4, "" if kind == "alpha" else unit.get(kind, ""), sym=lhs,
                      eq=sq, eqn=c.f(lhs + r" = # \cdot # = #", _v(g), _v(se / g if g else 0), _v(se)))
        c.use("ec-rc")
        for d in res["derived"]:
            r = d["R"]
            c.say(f"Rct-{r}", r"R_{ct}", kind="measured")
            if d["kind"] == "Q":
                c.add(f"C-{r}", c.t(f"Kapazität des CPE {d['el']}", f"Capacitance of the CPE {d['el']}"), d["C"], 4, "F", sym="C",
                      eq=r"C = Q^{1/\alpha} R^{(1-\alpha)/\alpha}",
                      eqn=c.f(r"C = #^{1/#} \cdot #^{(1-#)/#} = #", (d["Q"], 4), (d["alpha"], 3), (d["Rct"], 2), (d["alpha"], 3), (d["alpha"], 3), (d["C"], 4)))
            else:
                c.add(f"C-{r}", c.t(f"Kapazität {d['el']}", f"Capacitance {d['el']}"), d["C"], 4, "F", sym="C")
            c.add(f"Ca-{r}", c.t(f"Flächenkapazität ({d['el']})", f"Areal capacitance ({d['el']})"), d["C_area"] * 1e6, 3, "µF/cm²", sym="C/A",
                  eq="C/A", eqn=c.f(r"# / # = # \,\mathrm{\mu F/cm^2}", (d["C"], 4), (res["area"], 4), (d["C_area"] * 1e6, 3)))
            c.add(f"fp-{r}", c.t(f"Scheitelfrequenz ({r})", f"Apex frequency ({r})"), d["f_peak"], 2, "Hz", sym="f_{max}",
                  eq=r"f_{max} = \frac{1}{2\pi R C}", eqn=c.f(r"f_{max} = \frac{1}{2\pi \cdot # \cdot #} = #", (d["Rct"], 2), (d["C"], 4), (d["f_peak"], 2)))
            c.add(f"i0-{r}", c.t(f"Austauschstrom ({r})", f"Exchange current ({r})"), d["i0"], 4, "A", sym="i_0",
                  eq=r"i_0 = \frac{RT}{nF R_{ct}}", eqn=c.f(r"i_0 = \frac{8.314 \cdot #}{# \cdot 96485 \cdot #} = #", (res["T"], 2), (res["n"], 0), (d["Rct"], 2), (d["i0"], 4)))
            c.add(f"j0-{r}", c.t(f"Austauschstromdichte ({r})", f"Exchange current density ({r})"), d["j0"], 4, "A/cm²", sym="j_0",
                  eq=r"j_0 = i_0/A", eqn=c.f(r"j_0 = #/# = #", (d["i0"], 4), (res["area"], 4), (d["j0"], 4)))
    elif mode == "zyklen":
        spec = bool(res.get("mass"))
        key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
        c.use("ec-zyklen")
        c.add("nCyc", c.t("Zahl der Zyklen", "Number of cycles"), res["n_cycles"], 0, sym="N", kind="count")
        if spec:
            c.add("mass", c.t("Aktivmasse", "Active mass"), res["mass"], 3, "mg", sym="m", kind="input")
        def q_eqn(sym, r, part):
            """Kapazität als Integral des Stroms über den Halbzyklus; je Masse durch m geteilt."""
            if spec:
                return (sym + r" = \frac{1}{m}\int |I|\,dt",
                        c.f(sym + r" = \frac{#}{#} = #", _v(r["Q_" + part]), _v(res["mass"] / 1000), _v(r["q_" + part])))
            return sym + r" = \int |I|\,dt", c.f(sym + r" = \int_{" + part + r"} |I|\,dt = #", _v(r["Q_" + part]))

        if res["cycles"]:
            c.say("Qdis1", f"{key}_{{dis,1}}", *q_eqn(f"{key}_{{dis,1}}", res["cycles"][0], "dis"))
        for r in res["cycles"][:MAX_ITEMS]:
            k = r["cycle"]
            c.add(f"c{k}-ch", c.t(f"Zyklus {k}: Ladekapazität", f"Cycle {k}: charge capacity"), r[key + "_ch"], 3, unit, sym=f"{key}_{{ch,{k}}}",
                  **dict(zip(("eq", "eqn"), q_eqn(f"{key}_{{ch,{k}}}", r, "ch"))))
            c.add(f"c{k}-dis", c.t(f"Zyklus {k}: Entladekapazität", f"Cycle {k}: discharge capacity"), r[key + "_dis"], 3, unit, sym=f"{key}_{{dis,{k}}}",
                  **dict(zip(("eq", "eqn"), q_eqn(f"{key}_{{dis,{k}}}", r, "dis"))))
            if r.get("CE") is not None:
                c.add(f"c{k}-ce", c.t(f"Zyklus {k}: Coulomb-Effizienz", f"Cycle {k}: coulombic efficiency"), 100 * r["CE"], 3, "%", sym=f"CE_{{{k}}}",
                      eq=r"CE = Q_{dis}/Q_{ch}", eqn=c.f(r"CE = #/# = # \,\%", (r["Q_dis"], 3), (r["Q_ch"], 3), (100 * r["CE"], 3)))
            if r.get("EE") is not None:
                c.add(f"c{k}-ee", c.t(f"Zyklus {k}: Energieeffizienz", f"Cycle {k}: energy efficiency"), 100 * r["EE"], 3, "%", sym=f"EE_{{{k}}}",
                      eq=r"EE = E_{dis}/E_{ch}", eqn=c.f(r"EE = #/# = # \,\%", (r["E_dis"], 5), (r["E_ch"], 5), (100 * r["EE"], 3)))
            if r.get("U_dis") is not None:
                c.add(f"c{k}-u", c.t(f"Zyklus {k}: mittlere Entladespannung", f"Cycle {k}: mean discharge voltage"), r["U_dis"], 4, "V", sym=f"U_{{dis,{k}}}",
                      eq=r"U_{dis} = E_{dis}/Q_{dis}", eqn=c.f(r"U_{dis} = \frac{1000 \cdot # \,\mathrm{Wh}}{# \,\mathrm{mAh}} = #", _v(r["E_dis"]), _v(r["Q_dis"]), (r["U_dis"], 4)))
        fd = res.get("fade")
        if fd:
            c.use("ec-fade")
            c.say("loss", r"\Delta Q", r"\Delta Q = -b/Q_{dis,1}", c.f(r"\Delta Q = -(#)/# = # \,\%", (fd["slope"], 4), (res["cycles"][0]["Q_dis"], 3), (fd["loss_pct_per_cycle"], 3)))
            full = [r for r in res["cycles"] if r["Q_dis"] > 0 and r["Q_ch"] > 0]
            c.say("ret", r"Q_{dis,n}/Q_{dis,1}", r"Q_{dis,n}/Q_{dis,1}",
                  c.f(r"100 \cdot #/# = # \,\%", _v(full[-1]["Q_dis"]), _v(full[0]["Q_dis"]), (100 * fd["retention_last"], 1)))
            ln = r"Q_{dis} = # + # \, k"
            c.add("slope", c.t("Steigung der Geraden", "Slope of the line"), fd["slope"], 4, "mAh", sym="b", eq=r"Q_{dis} = a + b\,k",
                  eqn=_fit_eqn(c, ln, fd["intercept"], fd["slope"], len(full), "b", fd["slope"]))
            c.add("icpt", c.t("Achsenabschnitt der Geraden", "Intercept of the line"), fd["intercept"], 3, "mAh", sym="a", eq=r"Q_{dis} = a + b\,k",
                  eqn=_fit_eqn(c, ln, fd["intercept"], fd["slope"], len(full), "a", fd["intercept"], 3))
            c.add("limit", c.t("Grenze des Lebensendes", "End-of-life limit"), 100 * fd["limit"], 1, "%", sym="L", kind="input")
            if fd.get("cycle_at_limit") is not None:
                c.add("eol", c.t("Zyklus an der Grenze", "Cycle at the limit"), fd["cycle_at_limit"], 1, sym="k_L",
                      eq=r"k_L = (L\,Q_{dis,1} - a)/b" if fd.get("extrapolated") else "",
                      eqn=c.f(r"k_L = (# \cdot # - #)/(#) = #", (fd["limit"], 3), (res["cycles"][0]["Q_dis"], 3), (fd["intercept"], 3), (fd["slope"], 4), (fd["cycle_at_limit"], 1)) if fd.get("extrapolated") else "",
                      kind="" if fd.get("extrapolated") else "measured")
        dq = res.get("dqdv") or {}
        if dq:
            c.use("ec-dqdv")
            c.add("dU", c.t("Spannungsraster", "Voltage grid"), res["dU"] * 1e3, 2, "mV", sym=r"\Delta U", kind="input")
            c.add("smooth", c.t("Glättung (Punkte)", "Smoothing (points)"), res["smooth"], 0, sym="w", kind="input")
            for kind, de, en in (("charge", "Laden", "charge"), ("discharge", "Entladen", "discharge")):
                for j, p in enumerate(((dq.get(kind) or {}).get("peaks") or [])[:10], 1):
                    c.add(f"{kind[:2]}{j}-U", c.t(f"{de}: Peak {j}, Spannung", f"{en.capitalize()}: peak {j}, voltage"), p["U"], 3, "V", sym=f"U_{{{j}}}", kind="measured")
                    c.add(f"{kind[:2]}{j}-h", c.t(f"{de}: Peak {j}, Höhe", f"{en.capitalize()}: peak {j}, height"), p["dQdV"], 1, "mAh/V", sym=r"dQ/dU",
                          kind="measured")
    elif mode == "polar":
        _ec_polar(c, res)
    elif mode == "ca":
        c.use("ec-cottrell")
        w0, w1 = res["window"]
        c.add("t0", c.t("Beginn des Zeitfensters", "Start of the time window"), w0, 4, "s", sym="t_0", kind="measured")
        c.add("t1", c.t("Ende des Zeitfensters", "End of the time window"), w1, 3, "s", sym="t_1", kind="measured")
        c.add("nFit", c.t("Punkte im Ausgleich", "Points in the fit"), res["n_fit"], 0, sym="N", kind="count")
        ct = res.get("cottrell")
        if ct:
            c.add("D", c.t("Diffusionskoeffizient", "Diffusion coefficient"), ct["D"], 3, "cm²/s", sym="D", eq=r"D = \pi\,\left(\frac{s}{nFAc}\right)^2",
                  eqn=c.f(r"D = \pi \left(\frac{#}{# \cdot 96485 \cdot # \cdot #}\right)^2 = #", (ct["slope"], 4), (res["n"], 0), (res["area"], 4), (ct["C"] / 1000, 4), (ct["D"], 3)))
            ln = r"|I| = # + # \, t^{-1/2}"
            c.add("slope", c.t("Steigung |I| über t^−1/2", "Slope |I| against t^−1/2"), ct["slope"], 4, "A·s^0.5", sym="s", eq=r"|I| = a + s\,t^{-1/2}",
                  eqn=_fit_eqn(c, ln, ct["intercept"], ct["slope"], ct["n"], "s", ct["slope"]))
            c.add("C", c.t("Konzentration", "Concentration"), ct["C"], 4, "mol/L", sym="c", kind="input")
            fp = res.get("fitpts") or {}
            c.add("r2", "R² (Cottrell)", ct.get("r2"), 4, sym="R^2", eq=_R2,
                  eqn=_r2n(c, fp.get("x", []), fp.get("y", []), ct["intercept"], ct["slope"], ct.get("r2")))


def _ec_polar(c: Cat, res: dict) -> None:
    """Polarisationskurve (EC-10): Anpassung, Wasser-Spannungen, Bezugspunkt, Wirkungsgrad, Leistung."""
    c.use("ec-polar")
    f, w = res["fit"], res["water"]
    fc = res["device"] == "fuelcell"
    c.add("polN", c.t("Punkte mit i > 0", "Points with i > 0"), res["n_fit"], 0, sym="N", kind="count")
    c.add("polDH", c.t("Reaktionsenthalpie H₂ + ½ O₂ → H₂O(l)", "Reaction enthalpy H₂ + ½ O₂ → H₂O(l)"), w["dH"] / 1000, 2, "kJ/mol", sym=r"\Delta_rH", kind="literature")
    c.add("polDS", c.t("Reaktionsentropie", "Reaction entropy"), w["dS"], 3, "J/(mol·K)", sym=r"\Delta_rS",
          eq=r"\Delta_rS = S(\mathrm{H_2O}) - S(\mathrm{H_2}) - \frac{1}{2}\,S(\mathrm{O_2})",
          eqn=c.f(r"\Delta_rS = # - # - \frac{1}{2} \cdot # = #", (w["S"]["H2O"], 3), (w["S"]["H2"], 3), (w["S"]["O2"], 3), (w["dS"], 3))
          if w.get("S") else c.f(r"\Delta_rS = #", (w["dS"], 3)))
    c.add("polErev", c.t("Reversible Zellspannung", "Reversible cell voltage"), w["E_rev"], 4, "V", sym="E_{rev}",
          eq=r"E_{rev} = -\frac{\Delta_rH - T\,\Delta_rS}{2F}",
          eqn=c.f(r"E_{rev} = -\frac{# - # \cdot (#)}{2 \cdot 96485} = #", (w["dH"], 0), (res["T"], 2), (w["dS"], 3), (w["E_rev"], 4)))
    c.add("polEtn", c.t("Thermoneutrale Spannung", "Thermoneutral voltage"), w["E_tn"], 4, "V", sym="E_{tn}", eq=r"E_{tn} = -\frac{\Delta_rH}{2F}",
          eqn=c.f(r"E_{tn} = -\frac{#}{2 \cdot 96485} = #", (w["dH"], 0), (w["E_tn"], 4)))
    model = r"U = E_0 - b\lg i - R\,i - m\,e^{n i}" if fc else r"U = E_0 + b\lg i + R\,i"
    lsq = r"\min \sum_k (U_k - U(i_k))^2"
    c.add("polE0", c.t("Anpassungskonstante E₀", "Fit constant E₀"), f["E0"], 4, "V", sym="E_0", eq=model + r",\quad " + lsq, eqn=c.f("E_0 = #", (f["E0"], 4)))
    c.say("polB", "b", model + r",\quad " + lsq, c.f("b = #", (f["b"] * 1000, 1)), num=f["b"] * 1000, unit="mV/dec")
    c.say("polR", "R", model + r",\quad " + lsq, c.f("R = #", (f["R"], 4)), num=f["R"], unit="Ω·cm²")
    if f.get("m"):
        c.add("polM", c.t("Stofftransport: Vorfaktor m", "Mass transport: prefactor m"), f["m"], 3, "V", sym="m", eq=model + r",\quad " + lsq, eqn=c.f("m = #", _v(f["m"])))
        c.add("polNexp", c.t("Stofftransport: Exponent n", "Mass transport: exponent n"), f["n"], 3, "cm²/A", sym="n", eq=model + r",\quad " + lsq, eqn=c.f("n = #", (f["n"], 3)))
    c.add("polRmse", c.t("RMS-Abweichung der Anpassung", "RMS deviation of the fit"), f["rmse"] * 1000, 2, "mV", sym=r"s_U",
          eq=r"s_U = \sqrt{\frac{1}{N}\sum_k (U_k - U(i_k))^2}", eqn=c.f(r"s_U = \sqrt{\frac{#}{#}} = #", _v(f["sse"]), (res["n_fit"], 0), (f["rmse"] * 1000, 2)))
    if res["at_src"] == "input":
        c.add("polIat", c.t("Bezugsstromdichte", "Reference current density"), res["i_at"], 4, "A/cm²", sym="i_{ref}", kind="input")
    elif res["at_src"] == "pmax":
        c.add("polIat", c.t("Bezugsstromdichte (Leistungsmaximum)", "Reference current density (power maximum)"), res["i_at"], 4, "A/cm²", sym="i_{ref}",
              eq=r"i_{ref} = \arg\max_k\,U_k i_k", eqn=c.f(r"i_{ref} = \arg\max_k\,U_k i_k = #", (res["i_at"], 4)))
    else:
        c.add("polIat", c.t("Bezugsstromdichte", "Reference current density"), res["i_at"], 4, "A/cm²", sym="i_{ref}", kind="measured")
    c.say("polUat", "U(i_{ref})", r"U(i_{ref}) = U_k + \frac{U_{k+1} - U_k}{i_{k+1} - i_k}(i_{ref} - i_k)", c.f(r"U(i_{ref}) = #", (res["U_at"], 3)),
          num=res["U_at"], unit="V")
    eh = r"\eta_{HHV} = U/E_{tn}" if fc else r"\eta_{HHV} = E_{tn}/U"
    c.say("polEffH", r"\eta_{HHV}", eh, c.f(r"\eta_{HHV} = # / # = #", *(((res["U_at"], 3), (w["E_tn"], 4)) if fc else ((w["E_tn"], 4), (res["U_at"], 3))),
                                               (100 * res["eff"]["hhv"], 1)), num=100 * res["eff"]["hhv"], unit="%")
    c.add("polEffR", c.t("Spannungswirkungsgrad (reversibel)", "Voltage efficiency (reversible)"), 100 * res["eff"]["rev"], 1, "%", sym=r"\eta_{rev}",
          eq=r"\eta_{rev} = U/E_{rev}" if fc else r"\eta_{rev} = E_{rev}/U",
          eqn=c.f(r"\eta_{rev} = # / # = #", *(((res["U_at"], 3), (w["E_rev"], 4)) if fc else ((w["E_rev"], 4), (res["U_at"], 3))), (100 * res["eff"]["rev"], 1)))
    if res.get("i0"):
        c.say("polI0", "i_0", (r"\lg i_0 = (E_0 - E_{rev})/b" if fc else r"\lg i_0 = (E_{rev} - E_0)/b"),
              c.f(r"\lg i_0 = (# - #)/# = #", *(((f["E0"], 4), (w["E_rev"], 4)) if fc else ((w["E_rev"], 4), (f["E0"], 4))), (f["b"], 4), (math.log10(res["i0"]), 3)),
              num=res["i0"], unit="A/cm²")
    pw = res.get("power")
    if pw:
        c.say("polPmax", "P_{max}", r"P_{max} = \max_k\,U_k i_k", c.f(r"P_{max} = # \cdot # = #", (pw["U_Pmax"], 3), (pw["i_Pmax"], 4), (pw["P_max"], 4)),
              num=pw["P_max"], unit="W/cm²")
        c.add("polUP", c.t("Spannung beim Leistungsmaximum", "Voltage at the power maximum"), pw["U_Pmax"], 3, "V", sym="U(P_{max})", kind="measured")


CATALOGUE = {"auswahl": _auswahl, "karten": _karten, "kristall": _kristall, "struktur": _struktur, "gitter": _gitter, "xrd": _xrd,
             "phasen": _phasen, "stahl": _stahl, "laminat": _laminat, "ermuedung": _ermuedung, "weibull": _weibull, "bruch": _bruch,
             "haerte": _haerte, "korrosion": _korrosion, "kriechen": _kriechen, "elektrochemie": _elektrochemie}


def extend(s, tool: str, res: dict, req: dict) -> None:
    """Werte eines Abschnitts ergänzen und beschreiben; ein Fehler bleibt sichtbar (kein Auffangen)."""
    c = Cat(s)
    CATALOGUE[tool](c, res, req)
    _unc(c, res)
    c.finish(tool)


def name_section(s, tool: str, res: dict, req: dict, nth: int, used: set) -> None:
    """Dasselbe Werkzeug mehrmals im Bundle: die Gruppen jedes Abschnitts tragen den Namen seines Gegenstands."""
    from .bundle import NAMES
    if tool == "karten":                         # dort steht schon der Werkstoff in der Gruppe
        return
    item = next((x.strip() for x in (res.get("name"), req.get("name"), req.get("material"), req.get("phase"))
                 if isinstance(x, str) and x.strip()), f"{NAMES[tool][0 if s.lang == 'de' else 1]} {nth}")
    if item in used:
        item = f"{item} ({nth})"
    used.add(item)
    stem = s.pid + "-"
    s.b.describe_values({v["key"]: {"group": f"{item}: {v['group']}"} for v in s.b.values
                         if v["key"].startswith(stem) and v.get("group")})
