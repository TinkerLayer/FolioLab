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
    "lmp": ("Larson-Miller", "Larson-Miller"),
    "vorhersage": ("Vorhersage", "Prediction"),
    "norton": ("Norton", "Norton"),
    "unsicherheit": ("Messunsicherheit", "Measurement uncertainty"),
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

    def _info(self, group: str, sym: str, eq: str, eqn: str) -> dict:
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
        return d

    def add(self, key, label, value, nd=2, unit="", sym="", eq="", eqn="", group="") -> bool:
        k = self.key(key)
        if re.search(r"-eqn?$", k):                  # ...-eq und ...-eqn sind die Gleichungen eines Werts
            k += "-v"
        v = _num(value)
        if k in self.have or v is None:
            return False
        info = self._info(group, sym, eq, eqn)
        if v != 0 and (abs(v) < 0.5 * 10 ** -nd or abs(v) >= 1e7):    # sonst stünde dort 0,00
            tex = self._sci(v, self.lang) + (r"\," + self._tx(unit) if unit else "")
            self.b.add_values([(k, self._tx(label), tex, f"{v:.3e} {unit}".strip())])
            self.b.describe_values({k: {"num": v, "unit": unit, **info}})
        else:
            self.b.add_value(k, self._tx(label), v, nd, unit, **info)
        self.have.add(k)
        return True

    def say(self, key, sym="", eq="", eqn="", num=None, unit="", group="") -> None:
        k = self.key(key)
        if k not in self.have:
            return
        d = self._info(group, sym, eq, eqn)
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
    c.use("kennzahl")
    if ranked:
        c.say("best-M", "M", eq_m, num=ranked[0]["M"])
    c.add("nPunkte", c.t("Datenbank-Werkstoffe im Diagramm", "Database materials in the chart"), len(res.get("points") or []), 0, sym="n")
    if rk:
        c.add("nOk", c.t("Bewertete Werkstoffe", "Rated materials"), rk.get("n_ok"), 0, sym=r"n_{\mathrm{ok}}")
        c.add("nOut", c.t("Ausgeschlossene Werkstoffe", "Excluded materials"), rk.get("n_out"), 0, sym=r"n_{\mathrm{out}}")
    xa, ya = res["x"], res["y"]
    if res.get("slope") is not None and expo.get(ya["key"]):
        c.add("slope", c.t("Steigung der Linien gleicher Kennzahl", "Slope of the lines of equal index"), res["slope"], 3,
              sym="s", eq=r"s = -\frac{e_x}{e_y}",
              eqn=c.f(r"s = -\frac{#}{#} = #", (expo.get(xa["key"], 0), 3), (expo[ya["key"]], 3), (res["slope"], 3)))
    c.use("rang")
    for r in ranked[:20]:
        c.add(f"rank{r['rank']}-M", c.t(f"M, Rang {r['rank']}: {r['name']}", f"M, rank {r['rank']}: {r['name']}"), r["M"],
              3 if r["M"] < 10 else 2, sym="M", eq=eq_m)
    c.use("eigen")
    by_id = {r["id"]: r for r in ranked}
    ux, uy = _UNITS.get(xa["unit"], xa["unit"]), _UNITS.get(ya["unit"], ya["unit"])
    for i, p in enumerate((res.get("own") or [])[:MAX_ITEMS], 1):
        c.add(f"own{i}-x", f"{p['name']}: {xa['label']}", p["x"], _nd(p["x"]), ux, sym="x")
        c.add(f"own{i}-y", f"{p['name']}: {ya['label']}", p["y"], _nd(p["y"]), uy, sym="y")
        r = by_id.get(p["id"])
        if r and r.get("M") is not None:
            c.add(f"own{i}-M", f"{p['name']}: M", r["M"], 3 if r["M"] < 10 else 2, sym="M", eq=eq_m)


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
                c.add(f"m{j}-{prop}", name, w["v"], _nd(w["v"]), unit)
            if w.get("min") is not None and w.get("max") is not None:
                c.add(f"m{j}-{prop}-min", name + c.t(", untere Grenze", ", lower limit"), w["min"], _nd(w["min"]), unit)
                c.add(f"m{j}-{prop}-max", name + c.t(", obere Grenze", ", upper limit"), w["max"], _nd(w["max"]), unit)


# ----------------------------------------------------------------------------- Kristall, Struktur
_EQ_D_HKL = r"d = \left(\mathbf{h}^T G^{-1}\,\mathbf{h}\right)^{-1/2}"
_EQ_TTH = r"2\theta = 2\arcsin\frac{\lambda}{2d}"
_EQ_IREL = r"I_{\mathrm{rel}} = 100\,\frac{I}{I_{\max}},\quad I = m\,|F_{hkl}|^2\,LP"


def _kristall(c: Cat, res: dict, req: dict) -> None:
    cell = res["cell"]
    lam = res["lam"]
    c.use("zelle")
    c.say("a", "a", num=cell["a"], unit="Å")
    c.say("V", "V", r"V = \sqrt{\det G}", num=cell["V"], unit="Å³")
    c.say("rho", r"\rho", r"\rho = \frac{\sum_j A_j\,o_j}{N_A\,V}", num=res.get("rho"), unit="g/cm³")
    c.add("b", c.t("Gitterparameter b", "Lattice parameter b"), cell.get("b"), 4, "Å", sym="b")
    c.add("c", c.t("Gitterparameter c", "Lattice parameter c"), cell.get("c"), 4, "Å", sym="c")
    c.add("alpha", c.t("Zellwinkel α", "Cell angle α"), cell.get("alpha"), 2, "°", sym=r"\alpha")
    c.add("beta", c.t("Zellwinkel β", "Cell angle β"), cell.get("beta"), 2, "°", sym=r"\beta")
    c.add("gamma", c.t("Zellwinkel γ", "Cell angle γ"), cell.get("gamma"), 2, "°", sym=r"\gamma")
    c.add("Zat", c.t("Atome in der Zelle", "Atoms in the cell"), res.get("Z_atoms"), 0, sym="Z")
    c.add("lam", c.t("Wellenlänge λ", "Wavelength λ"), lam[0], 5, "Å", sym=r"\lambda")
    lines = res.get("lines") or []
    c.add("nLines", c.t("Zahl der Reflexe", "Number of reflections"), len(lines), 0, sym="n")
    if lines:
        c.use("stark")
        top = max(lines, key=lambda q: q["Irel"])
        name = c.t(f"Stärkster Reflex {top['hkl']}", f"Strongest reflection {top['hkl']}")
        c.add("top-d", name + ": d", top["d"], 4, "Å", sym="d", eq=_EQ_D_HKL)
        c.add("top-tth", name + ": 2θ", top["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
              eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (top["d"], 4), (top["tth"], 3)))
        c.add("top-m", name + c.t(": Flächenhäufigkeit m", ": multiplicity m"), top["m"], 0, sym="m")
    c.use("linien")
    for i, x in enumerate(lines[:MAX_ITEMS], 1):
        name = c.t(f"Reflex {i} ({x['hkl']})", f"Reflection {i} ({x['hkl']})")
        c.add(f"L{i}-d", name + ": d", x["d"], 4, "Å", sym="d", eq=_EQ_D_HKL)
        c.add(f"L{i}-tth", name + ": 2θ", x["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
              eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (x["d"], 4), (x["tth"], 3)))
        c.add(f"L{i}-m", name + ": m", x["m"], 0, sym="m")
        c.add(f"L{i}-I", name + c.t(": relative Intensität", ": relative intensity"), x["Irel"], 1, "%", sym=r"I_{\mathrm{rel}}", eq=_EQ_IREL)
    c.use("ebene")
    pl = res.get("plane") or {}
    if pl:
        h = "".join(str(v) for v in pl["hkl"])
        c.add("plane-d", c.t(f"Ebene ({h}): d", f"Plane ({h}): d"), pl["d"], 4, "Å", sym="d", eq=_EQ_D_HKL)
        if pl.get("tth") is not None:
            c.add("plane-tth", c.t(f"Ebene ({h}): 2θ", f"Plane ({h}): 2θ"), pl["tth"], 3, "°", sym=r"2\theta", eq=_EQ_TTH,
                  eqn=c.f(r"2\theta = 2\arcsin\frac{#}{2 \cdot #} = #", (lam[0], 5), (pl["d"], 4), (pl["tth"], 3)))
    di = res.get("direction") or {}
    if di:
        u = "".join(str(v) for v in di["uvw"])
        c.add("dir-len", c.t(f"Richtung [{u}]: Länge", f"Direction [{u}]: length"), di["length"], 4, "Å", sym="L",
              eq=r"L = \sqrt{\mathbf{u}^T G\,\mathbf{u}}")
    if res.get("angle_planes") is not None:
        c.add("angle", c.t("Winkel zwischen den Ebenen", "Angle between the planes"), res["angle_planes"], 2, "°", sym=r"\varphi",
              eq=r"\cos\varphi = \frac{\mathbf{h}_1^T G^{-1}\,\mathbf{h}_2}{\sqrt{(\mathbf{h}_1^T G^{-1}\,\mathbf{h}_1)(\mathbf{h}_2^T G^{-1}\,\mathbf{h}_2)}}")


def _struktur(c: Cat, res: dict, req: dict) -> None:
    if res.get("mech"):
        c.use("struktur")
        fr = res.get("frames") or []
        c.add("nFrames", c.t("Bilder der Folge", "Frames of the sequence"), len(fr), 0, sym="n")
        for n, k in enumerate(sorted({round(j * (len(fr) - 1) / 7) for j in range(8)}), 1):     # die Bilder der Tabelle
            c.add(f"fr{n}-f", c.t(f"Bild {n}: Fortschritt", f"Frame {n}: progress"), 100 * fr[k].get("f", 0), 0, "%", sym="f")
        return
    if res.get("atlas"):
        c.use("struktur")
        hv = (res.get("info") or {}).get("hv") or []
        if len(hv) == 2:
            c.add("hvMin", c.t("Härte (typisch), untere Grenze", "Hardness (typical), lower limit"), hv[0], 0, "HV", sym="H")
            c.add("hvMax", c.t("Härte (typisch), obere Grenze", "Hardness (typical), upper limit"), hv[1], 0, "HV", sym="H")
        return
    if res.get("frames"):
        c.use("waerme")
        steps = res.get("steps") or []
        c.add("nSteps", c.t("Zahl der Schritte", "Number of steps"), len(steps), 0, sym="n")
        for i, x in enumerate(steps[:MAX_ITEMS], 1):
            name = c.t(f"Schritt {i}", f"Step {i}") + (f" ({x['name']})" if x.get("name") else "")
            c.add(f"st{i}-T", name + c.t(": Temperatur", ": temperature"), x.get("T", 0), 0, "°C", sym="T")
            c.add(f"st{i}-t", name + c.t(": Haltezeit", ": hold time"), x.get("t", 0) or 0, 2, "h", sym="t")
        c.use("bilder")
        fr = [f for f in res["frames"] if not f.get("inter")]
        c.add("nFrames", c.t("Zahl der Bilder", "Number of frames"), len(fr), 0, sym="n")
        for i, f in enumerate(fr[:MAX_ITEMS], 1):
            name = c.t(f"Bild {i}", f"Frame {i}") + (f" ({f['label']})" if f.get("label") else "")
            c.add(f"fr{i}-t", name + c.t(": Zeit", ": time"), f.get("t"), 2, "h", sym="t")
            c.add(f"fr{i}-T", name + c.t(": Temperatur", ": temperature"), f.get("T"), 0, "°C", sym="T")
        return
    c.use("struktur")
    c.add("T", c.t("Temperatur", "Temperature"), res.get("T"), 0, "°C", sym="T")
    cells = [p for p in res.get("panels") or [] if p.get("phase")]
    for i, p in enumerate(cells[:MAX_ITEMS], 1):
        ph = p["phase"]
        cell = ph.get("cell") or {}
        for k in ("a", "b", "c"):
            c.add(f"cell{i}-{k}", f"{ph.get('name') or i}: {k}", cell.get(k) or None, 3, "Å", sym=k)


# ----------------------------------------------------------------------------- Gitter
def _gitter(c: Cat, res: dict, req: dict) -> None:
    from . import gitter as GT
    lt, T, Tm = res["lattice"], res["T"], res["Tm"]
    g = (res.get("phase") or {}).get("gitter_id")
    T_K = T + 273.15
    c.use("gitter")
    c.add("T", c.t("Temperatur", "Temperature"), T, 0, "°C", sym="T")
    c.add("Tm", c.t("Schmelztemperatur", "Melting temperature"), Tm, 0, "°C", sym="T_m")
    if not res["liquid"]:
        a_eq = {"alpha": r"a(T) = a(T_0)\,[1 + \alpha\,(T - T_0)]",
                "interp": r"a(T) = a_1 + (a_2 - a_1)\,\frac{T - T_1}{T_2 - T_1}"}.get(lt.get("how"), "")
        c.say("a", "a", a_eq, num=lt["a"], unit="Å")
        if lt.get("c"):
            c.say("c", "c", r"c = c_0\,\frac{a}{a_0}", num=lt["c"], unit="Å")
        tpl = {"krz": (r"d_1 = \frac{\sqrt{3}}{2}\,a", r"d_1 = \frac{\sqrt{3}}{2} \cdot # = #"),
               "kfz": (r"d_1 = \frac{a}{\sqrt{2}}", r"d_1 = \frac{#}{\sqrt{2}} = #"),
               "hdp": (r"d_1 = a", r"d_1 = # = #")}.get(g)
        if tpl:
            c.say("d1", "d_1", tpl[0], c.f(tpl[1], (lt["a"], 4), (lt["dnn"], 3)), num=lt["dnn"], unit="Å")
        c.add("alpha", c.t("Ausdehnungskoeffizient", "Expansion coefficient"),
              lt["alpha"] * 1e6 if lt.get("alpha") is not None else None, 2, "10⁻⁶/K", sym=r"\alpha")
        c.add("rHost", c.t("Atomradius des Grundelements", "Atomic radius of the host"), lt.get("r_host"), 3, "Å", sym="r")
    hom = (T + 273.15) / (Tm + 273.15)
    c.say("TTm", "T/T_m", r"\frac{T}{T_m} = \frac{T_C + 273.15}{T_{m,C} + 273.15}",
          c.f(r"\frac{T}{T_m} = \frac{# + 273.15}{# + 273.15} = #", (T, 0), (Tm, 0), (hom, 3)), num=hom)
    c.say("N", "N", num=res["count"])
    vac = res.get("vac") or {}
    if vac.get("Hv"):
        c.use("leerstellen")
        c.say("cv", "c_v", r"c_v = \exp(S_v/k)\,\exp\left(-\frac{H_v}{k T}\right)",
              c.f(r"c_v = \exp(#)\,\exp\left(-\frac{#}{# \cdot #}\right) = #", (vac["Sv"], 2), (vac["Hv"], 2), (GT.K_EV, 8),
                  (T_K, 2), (vac["c"], 3)), num=vac["c"])
        c.add("Hv", c.t("Bildungsenthalpie der Leerstelle", "Vacancy formation enthalpy"), vac["Hv"], 2, "eV", sym="H_v")
        c.add("Sv", c.t("Bildungsentropie der Leerstelle (in k)", "Vacancy formation entropy (in k)"), vac["Sv"], 2, sym="S_v/k")
        c.add("vacSites", c.t("Gitterplätze für Leerstellen", "Lattice sites for vacancies"), vac.get("sites"), 0, sym="N_S")
        c.add("vacExp", c.t("Leerstellen erwartet", "Vacancies expected"), vac.get("expected"), 3, sym="N_v",
              eq=r"N_v = c_v\,N_S", eqn=c.f(r"N_v = # \cdot # = #", (vac["c"], 3), (vac.get("sites"), 0), (vac.get("expected"), 3)))
        c.add("vacShown", c.t("Leerstellen gezeigt", "Vacancies shown"), vac.get("placed"), 0, sym=r"N_{v,\mathrm{s}}")
    if res.get("sigma"):
        c.use("schwingung")
        c.say("u", r"\sqrt{\langle u_x^2\rangle}",
              r"\sqrt{\langle u_x^2\rangle} = \sqrt{\frac{3\hbar^2}{m k \theta_D}\left[\frac{\Phi(x)}{x} + \frac{1}{4}\right]},\quad x = \frac{\theta_D}{T}",
              num=res["sigma"], unit="Å")
        c.add("thetaD", c.t("Debye-Temperatur", "Debye temperature"), res.get("theta_D"), 0, "K", sym=r"\theta_D")
    c.use("fremd")
    for i, x in enumerate((res.get("solutes") or [])[:MAX_ITEMS], 1):
        el = x["el"]
        c.add(f"sol{i}-c", f"{el}: " + c.t("Gehalt", "content"), x.get("c"), 3, c.t("Gew.-%", "wt%") if x.get("einheit") != "at" else c.t("At.-%", "at%"), sym="c")
        c.add(f"sol{i}-misfit", f"{el}: " + c.t("Radienunterschied", "radius misfit"),
              100 * x["misfit"] if x.get("misfit") is not None else None, 1, "%", sym=r"\Delta r/r",
              eq=r"\frac{\Delta r}{r} = 100\,\frac{r_s - r_h}{r_h}")
        inter = x.get("site") != "sub"
        c.add(f"sol{i}-exp", f"{el}: " + c.t("erwartete Atome", "expected atoms"), x.get("expected"), 1, sym="N",
              eq=r"N = \frac{x_m}{1 - x_m}\,N_S" if inter else r"N = x_m\,N_S")
        c.add(f"sol{i}-placed", f"{el}: " + c.t("gezeigte Atome", "atoms shown"), x.get("placed"), 0, sym="N")
    c.use("zweite")
    for i, z in enumerate((res.get("second") or [])[:MAX_ITEMS], 1):
        c.add(f"sec{i}-f", f"{z.get('name')}: " + c.t("Anteil", "fraction"),
              100 * z["frac"] if z.get("frac") is not None else None, 1, "%", sym="f")
    d = res.get("disl") or {}
    if d:
        c.use("fehler")
        tpl = {"kfz": r"b = \frac{a}{\sqrt{2}}", "krz": r"b = \frac{\sqrt{3}}{2}\,a", "hdp": r"b = a"}.get(g, "")
        c.add("dislB", c.t("Burgers-Vektor", "Burgers vector"), d.get("b"), 3, "Å", sym="b", eq=tpl)
        c.add("dislNu", c.t("Querkontraktionszahl", "Poisson's ratio"), d.get("nu"), 2, sym=r"\nu")


# ----------------------------------------------------------------------------- XRD
def _xrd(c: Cat, res: dict, req: dict) -> None:
    from .bundle import slugify
    from .xrd import DEFAULTS
    o = {**DEFAULTS, **(req.get("opt") or {})}
    pk = res.get("peaks") or []
    lam, K = res["lam1"], float(o["K"])
    c.use("messung")
    c.say("n", "n", num=len(pk))
    c.say("lam", r"\lambda", num=lam, unit="Å")
    if res.get("lam2"):
        c.add("lam2", c.t("Wellenlänge Kα2", "Wavelength Kα2"), res["lam2"], 5, "Å", sym=r"\lambda_2")
        c.add("ratio", c.t("Intensitätsverhältnis Kα2/Kα1", "Intensity ratio Kα2/Kα1"), res.get("ratio"), 3, sym="R")
    c.add("K", c.t("Scherrer-Konstante", "Scherrer constant"), K, 2, sym="K")
    hk = {q["peak"]: q["hkl"] for q in (res.get("ref_match") or {}).get("pairs", [])}
    inst = float(o.get("inst_fwhm") or 0) > 0 or bool(o.get("inst_U"))
    eq_b = (r"\beta_s = \beta - \beta_{\mathrm{inst}}" if o["correction"] == "linear" else
            r"\beta_s = \sqrt{\beta^2 - \beta_{\mathrm{inst}}^2}") if inst else r"\beta_s = \beta"
    eq_d = r"D = \frac{K\lambda}{\beta_s\cos\theta}"
    c.use("reflexe")
    for i, p in enumerate(pk[:MAX_ITEMS]):
        no = i + 1
        name = c.t(f"Reflex {no}", f"Peak {no}") + (f" ({hk[i]})" if i in hk else "")
        c.add(f"p{no}-tth", name + ": 2θ", p["tth"], 3, "°", sym=r"2\theta")
        c.add(f"p{no}-d", name + ": d", p["d"], 4, "Å", sym="d", eq=r"d = \frac{\lambda}{2\sin\theta}",
              eqn=c.f(r"d = \frac{#}{2\sin(#^\circ)} = #", (lam, 5), (p["tth"] / 2, 3), (p["d"], 4)))
        c.add(f"p{no}-fwhm", name + ": FWHM", p.get("fwhm"), 3, "°", sym=r"\beta")
        c.add(f"p{no}-I", name + c.t(": relative Intensität", ": relative intensity"), p["Irel"], 1, "%", sym=r"I_{\mathrm{rel}}",
              eq=r"I_{\mathrm{rel}} = 100\,\frac{h}{h_{\max}}")
        bs = p.get("b_sample")
        if bs is not None and (inst or o.get("breadth") != "fwhm"):
            c.add(f"p{no}-bs", name + c.t(": Probenbreite", ": sample breadth"), bs, 3, "°", sym=r"\beta_s", eq=eq_b)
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
                  sym="s_D", eq=r"s_D = \sqrt{\frac{1}{n-1}\sum_i (D_i - \bar D)^2}")
        c.add("Dmin", c.t("Kleinste Kristallitgrösse", "Smallest crystallite size"), min(ds), 1, "nm", sym=r"D_{\min}")
        c.add("Dmax", c.t("Grösste Kristallitgrösse", "Largest crystallite size"), max(ds), 1, "nm", sym=r"D_{\max}")
    c.use("verlauf")                                  # die Reflexe stehen nach steigendem 2θ
    _series(c, "fwhmSer", [p.get("fwhm") for p in pk], ("FWHM über 2θ", "FWHM over 2θ"), "w", "°", 3)
    _series(c, "DSer", [p.get("D_nm") for p in pk], ("Kristallitgrösse über 2θ", "Crystallite size over 2θ"), "D", "nm", 1)
    wh = res.get("wh")
    if wh:
        c.use("wh")
        line = r"\beta\cos\theta = c_0 + m\,(4\sin\theta)"
        if wh.get("D_nm") is not None:
            c.say("whD", "D", r"D = \frac{K\lambda}{c_0}",
                  c.f(r"D = \frac{# \cdot #}{#} \cdot 0.1 = #", (wh["K"], 2), (wh["lam"], 5), (wh["intercept"], 5), (wh["D_nm"], 1)),
                  num=wh["D_nm"], unit="nm")
        c.say("whStrain", r"\varepsilon", r"\varepsilon = 100\,m,\quad " + line,
              c.f(r"\varepsilon = 100 \cdot # = #", (wh["strain"], 6), (wh["strain"] * 100, 4)), num=wh["strain"] * 100, unit="%")
        c.add("whInt", c.t("Achsenabschnitt der Geraden", "Intercept of the line"), wh["intercept"] * 1e3, 3, "mrad", sym="c_0", eq=line)
        c.add("whSlope", c.t("Steigung der Geraden", "Slope of the line"), wh["strain"] * 1e3, 3, "mrad", sym="m", eq=line)
        c.add("whR2", "R² (Williamson-Hall)", wh.get("r2"), 4, sym="R^2", eq=_R2)
        c.add("whN", c.t("Reflexe in der Geraden", "Peaks in the line"), wh.get("n"), 0, sym="n")
        if wh.get("s_D") is not None:
            c.add("whsD", c.t("Standardfehler von D", "Standard error of D"), wh["s_D"], 2, "nm", sym="s_D",
                  eq=r"s_D = \frac{K\lambda}{c_0^2}\,s_{c_0}")
        if wh.get("s_strain") is not None:
            c.add("whsEps", c.t("Standardfehler der Mikrodehnung", "Standard error of the microstrain"), wh["s_strain"] * 100, 4, "%",
                  sym=r"s_\varepsilon")
    cr = res.get("cubic_refined")
    if cr and res.get("cubic"):
        c.use("gp")
        c.say("aCubic", "a", r"\frac{1}{d^2} = \frac{h^2 + k^2 + l^2}{a^2}", num=cr["a"], unit="Å")
        if cr.get("s_a") is not None:
            c.add("aCubicS", c.t("Standardfehler von a", "Standard error of a"), cr["s_a"], 5, "Å", sym="s_a")
        c.add("aCubicN", c.t("Reflexe in der Verfeinerung", "Peaks in the refinement"), cr.get("n"), 0, sym="n")
        nr = cr.get("nr")
        if nr:
            c.use("nr")
            line = r"a = a_0 + m\,f(\theta),\quad f(\theta) = \frac{1}{2}\left(\frac{\cos^2\theta}{\sin\theta} + \frac{\cos^2\theta}{\theta}\right)"
            c.say("aNR", "a_0", line, num=nr["a0"], unit="Å")
            c.add("nrSlope", c.t("Steigung der Geraden", "Slope of the line"), nr["slope"], 5, "Å", sym="m", eq=line)
            c.add("nrR2", "R² (Nelson-Riley)", nr.get("r2"), 4, sym="R^2", eq=_R2)
            c.add("nrN", c.t("Reflexe in der Geraden", "Peaks in the line"), len(nr.get("x") or []), 0, sym="n")
            if nr.get("s_a0") is not None:
                c.add("nrS", c.t("Standardfehler von a0", "Standard error of a0"), nr["s_a0"], 5, "Å", sym="s_{a_0}")
    rm = res.get("ref_match")
    if rm:
        c.use("match")
        c.say("refScore", "G", _EQ_SCORE, num=rm["score"])
        c.add("refCov", c.t("Abdeckung der Referenzintensität", "Coverage of the reference intensity"), 100 * rm.get("coverage", 0), 1, "%",
              sym="A", eq=r"A = 100\,\frac{\sum I_{\mathrm{ref,match}}}{\sum I_{\mathrm{ref}}}")
        c.add("refExpl", c.t("Erklärter Anteil der Messintensität", "Explained share of the measured intensity"),
              100 * rm.get("explained", 0), 1, "%", sym="E", eq=r"E = 100\,\frac{\sum A_{\mathrm{obs,match}}}{\sum A_{\mathrm{obs}}}")
        c.add("refShift", c.t("Gemeinsame Verschiebung", "Common shift"), round(rm.get("shift") or 0.0, 9) + 0.0, 3, "°",
              sym=r"\Delta 2\theta")                  # das Raster der Suche hinterlässt sonst Rundungsrauschen
        c.add("refPairs", c.t("Zugeordnete Linien", "Matched lines"), len(rm.get("pairs") or []), 0, sym="n")
        c.add("refNref", c.t("Linien der Vergleichsphase", "Lines of the reference phase"), rm.get("n_ref"), 0, sym=r"n_{\mathrm{ref}}")
    rr = res.get("ref_refined") or {}
    if rr and not rr.get("error"):
        c.use("match")
        for k in ("a", "b", "c"):
            c.add(f"ref-{k}", c.t(f"Gitterparameter {k} (Vergleichsphase)", f"Lattice parameter {k} (reference phase)"), rr.get(k), 4, "Å", sym=k)
    c.use("suche")
    for i, r in enumerate((res.get("search") or [])[:8], 1):
        nm = f"{i}. {r.get('name') or r['id']}"
        c.add(f"s{i}-score", nm + c.t(": Güte", ": score"), r["score"], 1, sym="G", eq=_EQ_SCORE)
        c.add(f"s{i}-cov", nm + c.t(": Abdeckung", ": coverage"), 100 * r["coverage"], 0, "%", sym="A")
        c.add(f"s{i}-expl", nm + c.t(": erklärt", ": explained"), 100 * r["explained"], 0, "%", sym="E")
        c.add(f"s{i}-shift", nm + ": Δ2θ", round(r["shift"], 9) + 0.0, 3, "°", sym=r"\Delta 2\theta")
    q = res.get("quant") or {}
    if q.get("rows"):
        c.use("quant")
        for i, r in enumerate(q["rows"][:MAX_ITEMS], 1):
            nm = r.get("name") or r["id"]
            c.say(f"mass-{slugify(r['name'], 16)}", "w", r"w_i = 100\,\frac{S_i\,\rho_i}{\sum_j S_j\,\rho_j}", num=100 * r["mass"], unit="%")
            c.add(f"q{i}-vol", c.t(f"Volumenanteil {nm}", f"Volume fraction {nm}"), 100 * r["vol"], 1, "%", sym="v",
                  eq=r"v_i = 100\,\frac{S_i}{\sum_j S_j}")
            c.add(f"q{i}-n", c.t(f"Linien {nm}", f"Lines {nm}"), r.get("n"), 0, sym="n")


# ----------------------------------------------------------------------------- Phasendiagramme
def _phasen(c: Cat, res: dict, req: dict) -> None:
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
        c.add("T", c.t("Temperatur am Punkt", "Temperature at the point"), lv.get("T"), 1, "°C", sym="T")
        c.add("x", c.t("Zusammensetzung am Punkt", "Composition at the point"), lv.get("x"), 3, unit_x, sym="x_0")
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
            elif two and i == 0:
                eq = r"f_l = 100\,\frac{x_r - x_0}{x_r - x_l}"
                eqn = c.f(r"f_l = 100\,\frac{# - #}{# - #} = #", (xr, 3), (x0, 3), (xr, 3), (xl, 3), (pct, 1))
            elif two:
                eq = r"f_r = 100\,\frac{x_0 - x_l}{x_r - x_l}"
                eqn = c.f(r"f_r = 100\,\frac{# - #}{# - #} = #", (x0, 3), (xl, 3), (xr, 3), (xl, 3), (pct, 1))
            c.say(f"frac-{k}", "f", eq, eqn, num=pct, unit="%")
            c.add(f"ph{i + 1}-x", c.t(f"Zusammensetzung {ph['name']}", f"Composition {ph['name']}"), ph["x"], 3, unit_x,
                  sym="x_l" if two and i == 0 else "x_r" if two else "x")
    if computed:
        c.use("modell")
        for k, de, en, u, sym in (("TmA", "Schmelztemperatur A", "Melting temperature A", "°C", "T_{m,A}"),
                                  ("TmB", "Schmelztemperatur B", "Melting temperature B", "°C", "T_{m,B}"),
                                  ("HA", "Schmelzenthalpie A", "Enthalpy of melting A", "kJ/mol", r"\Delta H_A"),
                                  ("HB", "Schmelzenthalpie B", "Enthalpy of melting B", "kJ/mol", r"\Delta H_B"),
                                  ("omega_L", "Wechselwirkung Schmelze", "Interaction parameter, liquid", "kJ/mol", r"\Omega_L"),
                                  ("omega_S", "Wechselwirkung Mischkristall", "Interaction parameter, solid", "kJ/mol", r"\Omega_S")):
            c.add(k.replace("_", ""), c.t(de, en), model.get(k), 1, u, sym=sym)
        return
    d = res.get("diagram") or {}
    invs = d.get("invariants") or []
    if req.get("x") not in (None, ""):
        x = float(req["x"])
        c.use("gefuege")
        for k, cst in enumerate((res.get("constituents") or [])[:MAX_ITEMS], 1):
            c.add(f"con{k}-T", c.t(f"Reaktion {cst['reaction']}: Temperatur", f"Reaction {cst['reaction']}: temperature"),
                  cst["T"], 0, "°C", sym="T")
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
                        eq = r"f_{\mathrm{prim}} = 100\,\frac{x - x_e}{x_r - x_e}" if j == 1 else r"f = 100 - f_{\mathrm{prim}}"
                        if j == 1:
                            eqn = c.f(r"f_{\mathrm{prim}} = 100\,\frac{# - #}{# - #} = #", (x, 3), (xe, 3), (xr, 3), (xe, 3), (pct, 1))
                c.add(f"con{k}-p{j}", f"{pt['name']} ({cst['reaction']})", pct, 1, "%", sym="f", eq=eq, eqn=eqn)
    co = res.get("cooling") or {}
    if co.get("events"):
        c.use("abkuehlung")
        c.add("nEv", c.t("Phasenwechsel beim Abkühlen", "Phase changes on cooling"), len(co["events"]), 0, sym="n")
        for i, e in enumerate(co["events"][:MAX_ITEMS], 1):
            c.add(f"ev{i}-T", c.t(f"Phasenwechsel {i}: {e['from']} zu {e['to']}", f"Phase change {i}: {e['from']} to {e['to']}"),
                  e["T"], 1, "°C", sym="T")
    c.use("invariant")
    for i, v in enumerate(invs[:MAX_ITEMS], 1):
        rx = v.get("reaction") or str(i)
        c.add(f"inv{i}-T", c.t(f"Reaktion {rx}: Temperatur", f"Reaction {rx}: temperature"), v.get("T"), 0, "°C", sym="T")
        xs = v.get("x") or []
        if len(xs) == 3:
            c.add(f"inv{i}-x", c.t(f"Reaktion {rx}: Zusammensetzung", f"Reaction {rx}: composition"), xs[1], 3, unit_x, sym="x_e")


# ----------------------------------------------------------------------------- Stahl
def _stahl(c: Cat, res: dict, req: dict) -> None:
    co = res.get("comp") or {}

    def e(k):
        return (co.get(k, 0.0), 3)
    c.use("zusammensetzung")
    for k, v in co.items():
        if v:
            c.add(f"comp-{k}", c.t(f"Gehalt {k}", f"Content {k}"), v, 3, "%", sym=rf"\mathrm{{{k}}}")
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
        c.add("d", c.t("Blechdicke", "Plate thickness"), ph["d"], 1, "mm", sym="d")
        c.add("HD", c.t("Wasserstoffgehalt", "Hydrogen content"), ph["HD"], 1, "ml/100 g", sym="H_D")
        c.add("Qw", c.t("Wärmeeinbringung", "Heat input"), ph["Q"], 2, "kJ/mm", sym="Q")
    hj = res.get("hj")
    if hj:
        c.use("anlassen")
        c.say("HJ", "P", r"P = T\,(C + \lg t)",
              c.f(r"P = (# + 273.15)\,(# + \lg #) = #", (hj["T_C"], 1), (hj["C"], 1), (hj["t_h"], 3), (hj["P"], 0)), num=hj["P"])
        c.add("HJ-C", c.t("Konstante C", "Constant C"), hj["C"], 1, sym="C")
        c.add("HJ-T1", c.t("Anlasstemperatur", "Tempering temperature"), hj["T_C"], 1, "°C", sym="T_1")
        c.add("HJ-t1", c.t("Anlasszeit", "Tempering time"), hj["t_h"], 3, "h", sym="t_1")
        eq = hj.get("equiv")
        if eq:
            c.add("HJ-T2", c.t("Gleichwertige Temperatur", "Equivalent temperature"), eq["T2_C"], 1, "°C", sym="T_2")
            c.add("HJ-t2", c.t("Gleichwertige Zeit", "Equivalent time"), eq["t2_h"], 3, "h", sym="t_2",
                  eq=r"t_2 = 10^{P/T_2 - C}",
                  eqn=c.f(r"t_2 = 10^{#/(# + 273.15) - #} = #", (eq["P"], 0), (eq["T2_C"], 1), (eq["C"], 1), (eq["t2_h"], 3)))
    cb = res.get("carb")
    if cb:
        c.use("aufkohlen")
        t_s = cb["t_h"] * 3600
        eq_x = r"x = 2\sqrt{D t}\;\mathrm{erf}^{-1}\left(\frac{c_s - c_x}{c_s - c_0}\right)"
        if cb.get("depth_mm") is not None:
            c.say("caseDepth", "x", eq_x, num=cb["depth_mm"], unit="mm")
        c.add("carbD", c.t("Diffusionskoeffizient D", "Diffusion coefficient D"), cb.get("D"), 3, "m²/s", sym="D",
              eq=r"D = D_0\exp\left(-\frac{Q}{R T}\right)",
              eqn=c.f(r"D = # \cdot \exp\left(-\frac{# \cdot 10^3}{8.314 \cdot #}\right) = #", (cb["D0"], 3), (cb["Q_kJ"], 1),
                      (cb["T_C"] + 273.15, 2), (cb["D"], 3)))
        c.add("carbD0", c.t("Vorfaktor D0", "Pre-exponential factor D0"), cb.get("D0"), 3, "m²/s", sym="D_0")
        c.add("carbQ", c.t("Aktivierungsenergie Q", "Activation energy Q"), cb.get("Q_kJ"), 1, "kJ/mol", sym="Q")
        c.add("carbT", c.t("Aufkohltemperatur", "Carburising temperature"), cb.get("T_C"), 0, "°C", sym="T")
        c.add("carbt", c.t("Aufkohlzeit", "Carburising time"), cb.get("t_h"), 2, "h", sym="t")
        c.add("cs", c.t("Randgehalt", "Surface content"), cb.get("cs"), 2, "%", sym="c_s")
        c.add("c0", c.t("Kerngehalt", "Core content"), cb.get("c0"), 2, "%", sym="c_0")
        c.add("cLim", c.t("Grenzgehalt", "Limit content"), cb.get("c_limit"), 2, "%", sym="c_x")
        c.add("carbL", c.t("Diffusionslänge", "Diffusion length"), 2e3 * math.sqrt(cb["D"] * t_s), 3, "mm", sym="L",
              eq=r"L = 2\sqrt{D t}", eqn=c.f(r"L = 2\sqrt{# \cdot #} \cdot 10^3 = #", (cb["D"], 3), (t_s, 0), (2e3 * math.sqrt(cb["D"] * t_s), 3)))
        ys, xs = cb.get("c") or [], cb.get("x_mm") or []
        if len(ys) >= 2 and xs[-1] > xs[0]:                  # Profil von der Oberfläche nach innen
            dc = ys[-1] - ys[0]
            span = xs[-1] - xs[0]
            c.add("cEnd", c.t("Gehalt am Ende des Profils", "Content at the end of the profile"), ys[-1], 3, "%", sym="c_n")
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


def _laminat(c: Cat, res: dict, req: dict) -> None:
    from .bundle import CRIT
    e = res["eng"]
    a_inv = r"a = A^{-1}"
    c.use("steifigkeit")
    c.say("Ex", "E_x", r"E_x = \frac{1}{h\,a_{11}},\quad " + a_inv, num=e["Ex"], unit="GPa")
    c.say("Ey", "E_y", r"E_y = \frac{1}{h\,a_{22}},\quad " + a_inv, num=e["Ey"], unit="GPa")
    c.say("Gxy", "G_{xy}", r"G_{xy} = \frac{1}{h\,a_{66}},\quad " + a_inv, num=e["Gxy"], unit="GPa")
    c.say("nuxy", r"\nu_{xy}", r"\nu_{xy} = -\frac{a_{12}}{a_{11}},\quad " + a_inv, num=e["nuxy"])
    c.add("nuyx", "ν_yx", e.get("nuyx"), 3, sym=r"\nu_{yx}", eq=r"\nu_{yx} = -\frac{a_{12}}{a_{22}},\quad " + a_inv)
    c.add("h", c.t("Laminatdicke", "Laminate thickness"), res.get("h"), 3, "mm", sym="h", eq=r"h = \sum_k t_k")
    c.add("nPly", c.t("Zahl der Lagen", "Number of plies"), len(res.get("angles") or []), 0, sym="n")
    c.use("lage")
    ply = res.get("ply") or {}
    for k, de, en, u, sym in (("E1", "Lage E1", "Ply E1", "GPa", "E_1"), ("E2", "Lage E2", "Ply E2", "GPa", "E_2"),
                              ("G12", "Lage G12", "Ply G12", "GPa", "G_{12}"), ("nu12", "Lage ν12", "Ply ν12", "", r"\nu_{12}"),
                              ("Xt", "Festigkeit Xt", "Strength Xt", "MPa", "X_t"), ("Xc", "Festigkeit Xc", "Strength Xc", "MPa", "X_c"),
                              ("Yt", "Festigkeit Yt", "Strength Yt", "MPa", "Y_t"), ("Yc", "Festigkeit Yc", "Strength Yc", "MPa", "Y_c"),
                              ("S12", "Festigkeit S12", "Strength S12", "MPa", "S_{12}")):
        c.add(f"ply-{k}", c.t(de, en), ply.get(k), 3 if k == "nu12" else 2 if u == "GPa" else 1, u, sym=sym)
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
        c.say(f"R-{k}", "R", eq, num=f["R"])
        c.add(f"ply-{k}", c.t(f"{name}: versagende Lage", f"{name}: failing ply"), f["ply"], 0, sym="k")
        c.add(f"ang-{k}", c.t(f"{name}: Winkel der Lage", f"{name}: ply angle"), f["angle"], 0, "°", sym=r"\theta")
    worst = min((f for f in fp.values() if f), key=lambda f: f["R"], default=None)
    if worst:
        c.add("Rmin", c.t("Kleinster Reservefaktor", "Smallest reserve factor"), worst["R"], 2, sym=r"R_{\min}", eq=r"R_{\min} = \min_j R_j")
        c.add("RminPly", c.t("Lage beim kleinsten Reservefaktor", "Ply at the smallest reserve factor"), worst["ply"], 0, sym="k")
        c.add("RminAng", c.t("Winkel beim kleinsten Reservefaktor", "Angle at the smallest reserve factor"), worst["angle"], 0, "°", sym=r"\theta")


# ----------------------------------------------------------------------------- Ermüdung
_EQ_LINE = r"\lg N = A + B\lg\sigma_a"
_EQ_SF = r"\sigma_f' = 10^{-A/B - b\lg 2}"


def _ermuedung(c: Cat, res: dict, req: dict) -> None:
    from . import fatigue as FT
    f = res.get("fit")
    if f:
        c.use("basquin")
        best = f.get("mle") or f["lsq"]
        c.say("sigmaf", "\\sigma_f'", _EQ_SF,
              c.f(r"\sigma_f' = 10^{-#/# - # \cdot \lg 2} = #", (best["A"], 3), (best["B"], 3), (best["b"], 4), (best["sigma_f"], 0)),
              num=best["sigma_f"], unit="MPa")
        c.say("b", "b", "b = 1/B", c.f("b = 1/# = #", (best["B"], 3), (best["b"], 4)), num=best["b"])
        for k, de, en in (("lsq", "Kleinste Quadrate", "Least squares"), ("mle", "Maximum Likelihood", "Maximum likelihood")):
            p = f.get(k)
            if not p:
                continue
            nm = c.t(de, en)
            c.add(f"{k}-sf", f"{nm}: σ_f'".replace("_", ""), p["sigma_f"], 1, "MPa", sym="\\sigma_f'", eq=_EQ_SF,
                  eqn=c.f(r"\sigma_f' = 10^{-#/# - # \cdot \lg 2} = #", (p["A"], 3), (p["B"], 3), (p["b"], 4), (p["sigma_f"], 1)))
            c.add(f"{k}-b", nm + ": b", p["b"], 4, sym="b", eq="b = 1/B", eqn=c.f("b = 1/# = #", (p["B"], 3), (p["b"], 4)))
            c.add(f"{k}-A", nm + ": A", p["A"], 3, sym="A", eq=_EQ_LINE)
            c.add(f"{k}-B", nm + ": B", p["B"], 3, sym="B", eq=_EQ_LINE)
        if f.get("mle"):
            c.add("mle-s", c.t("Maximum Likelihood: Streuung von lg N", "Maximum likelihood: scatter of lg N"), f["mle"].get("s"), 3,
                  sym="s", eq=r"\lg N \sim \mathcal{N}(A + B\lg\sigma_a,\,s^2)")
        ls = f.get("lsq_fit") or {}
        c.add("lsq-s", c.t("Kleinste Quadrate: Streuung von lg N", "Least squares: scatter of lg N"), ls.get("s"), 3, sym="s",
              eq=r"s = \sqrt{\frac{\sum_i (y_i - \hat y_i)^2}{n - 2}}")
        c.add("r2", c.t("R² (kleinste Quadrate)", "R² (least squares)"), ls.get("r2"), 3, sym="R^2", eq=_R2)
        c.add("nFail", c.t("Brüche", "Failures"), f.get("n_fail"), 0, sym=r"n_{\mathrm{B}}")
        c.add("nRun", c.t("Durchläufer", "Run-outs"), f.get("n_runout"), 0, sym=r"n_{\mathrm{D}}")
        c.add("nTests", c.t("Versuche im Ausgleich", "Tests in the fit"), (f.get("n_fail") or 0) + (f.get("n_runout") or 0), 0, sym="n",
              eq=r"n = n_{\mathrm{B}} + n_{\mathrm{D}}")
        if res.get("S_at_N"):
            Nt = float(req["N_target"])
            c.say("SatN", "S(N)", r"S = 10^{(\lg N - A)/B}",
                  c.f(r"S = 10^{(\lg # - #)/#} = #", (Nt, 0), (best["A"], 3), (best["B"], 3), (res["S_at_N"], 1)),
                  num=res["S_at_N"], unit="MPa")
            c.add("Ntarget", c.t("Ziel-Lastwechselzahl", "Target life"), Nt, 0, sym="N")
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
        eq_kb, eqn_kb = "", ""
        if loading != "zug" and d not in (None, ""):
            dv = float(d)
            if 2.79 <= dv <= 51:
                eq_kb, eqn_kb = r"k_b = 1.24\,d^{-0.107}", c.f(r"k_b = 1.24 \cdot #^{-0.107} = #", (dv, 2), (mr["kb"], 3))
            elif 51 < dv <= 254:
                eq_kb, eqn_kb = r"k_b = 1.51\,d^{-0.157}", c.f(r"k_b = 1.51 \cdot #^{-0.157} = #", (dv, 2), (mr["kb"], 3))
        c.add("kb", c.t("Grössenfaktor", "Size factor") + " kb", mr["kb"], 3, sym="k_b", eq=eq_kb, eqn=eqn_kb)
        c.add("kc", c.t("Lastfaktor", "Load factor") + " kc", mr["kc"], 3, sym="k_c")
        c.add("kd", c.t("Temperaturfaktor", "Temperature factor") + " kd", mr["kd"], 3, sym="k_d")
        c.add("ke", c.t("Zuverlässigkeitsfaktor", "Reliability factor") + " ke", mr["ke"], 3, sym="k_e")
        c.add("rel", c.t("Zuverlässigkeit", "Reliability"), mr.get("reliability"), 3, "%", sym="P")
        prime_eq, prime_eqn = "", ""
        if q.get("Se_prime") in (None, ""):
            if Rm <= 1400:
                prime_eq, prime_eqn = r"S_e' = 0.5\,R_m", c.f(r"S_e' = 0.5 \cdot # = #", (Rm, 0), (mr["Se_prime"], 1))
            else:
                prime_eq = r"S_e' = 700"
        c.add("SePrime", c.t("Dauerfestigkeit der Probe", "Specimen endurance limit") + " Se'", mr["Se_prime"], 1, "MPa", sym="S_e'",
              eq=prime_eq, eqn=prime_eqn)
        c.say("Se", "S_e", r"S_e = k_a k_b k_c k_d k_e S_e'",
              c.f(r"S_e = # \cdot # \cdot # \cdot # \cdot # \cdot # = #", (mr["ka"], 3), (mr["kb"], 3), (mr["kc"], 3), (mr["kd"], 3),
                  (mr["ke"], 3), (mr["Se_prime"], 1), (mr["Se"], 1)), num=mr["Se"], unit="MPa")
    if res.get("haigh") and res.get("haigh_Se") is not None:
        c.add("haighSe", c.t("Dauerfestigkeit im Haigh-Diagramm", "Endurance limit in the Haigh diagram"), res["haigh_Se"], 1, "MPa",
              sym="S_e", group="marin")
    rf = res.get("rainflow")
    if rf:
        c.use("rainflow")
        c.add("nCyc", c.t("Zyklen (Rainflow)", "Cycles (rainflow)"), rf.get("n_cycles"), 1, sym="n")
        c.add("nRev", c.t("Umkehrpunkte", "Reversals"), rf.get("n_rev"), 0, sym=r"n_{\mathrm{rev}}")
        mi = res.get("miner")
        if mi:
            rep = float(req.get("repeats") or 1)
            c.say("D", "D", r"D = \sum_i \frac{n_i}{N_i}", num=mi["D"])
            bl = mi.get("blocks_to_failure")
            if bl and bl < 1e12:
                c.add("passes", c.t("Durchläufe bis zum Bruch", "Passes to failure"), bl, 1, sym=r"N_{\mathrm{D}}", eq=r"N_{\mathrm{D}} = \frac{w}{D}",
                      eqn=c.f(r"N_{\mathrm{D}} = \frac{#}{#} = #", (rep, 0), (mi["D"], 4), (bl, 1)))
            c.add("repeats", c.t("Wiederholungen je Durchlauf", "Repeats per pass"), rep, 0, sym="w")
            c.add("belowSe", c.t("Zyklen unter der Dauerfestigkeit", "Cycles below the endurance limit"), mi.get("below_Se"), 0, sym="n")


# ----------------------------------------------------------------------------- Weibull, Bruch
_EQ_MLE_M = r"\frac{\sum_i \sigma_i^m \ln\sigma_i}{\sum_i \sigma_i^m} - \frac{1}{m} - \frac{1}{n}\sum_i \ln\sigma_i = 0"
_EQ_MLE_S = r"\sigma_0 = \left(\frac{1}{n}\sum_i \sigma_i^m\right)^{1/m}"
_EQ_LSQ_M = r"\ln\ln\frac{1}{1 - F_i} = m\ln\sigma_i - m\ln\sigma_0"
_EQ_LSQ_S = r"\sigma_0 = \exp(-c/m),\quad \ln\ln\frac{1}{1 - F_i} = c + m\ln\sigma_i"
_EQ_F = r"F_i = \frac{i - 0.3}{n + 0.4}"


def _weibull(c: Cat, res: dict, req: dict) -> None:
    meth = res["method"]
    best = res[meth]
    c.use("weibull")
    c.say("m", "m", _EQ_MLE_M if meth == "mle" else _EQ_LSQ_M, num=best["m"])
    c.say("sigma0", r"\sigma_0", _EQ_MLE_S if meth == "mle" else _EQ_LSQ_S, num=best["sigma0"])
    L = res["lsq"]
    c.add("lsq-m", c.t("Rangregression: m", "Rank regression: m"), L["m"], 2, sym="m", eq=_EQ_LSQ_M)
    c.add("lsq-s0", c.t("Rangregression: σ₀", "Rank regression: σ₀"), L["sigma0"], 1, sym=r"\sigma_0", eq=_EQ_LSQ_S)
    c.add("lsq-r2", c.t("Rangregression: R²", "Rank regression: R²"), L.get("r2"), 4, sym="R^2", eq=_R2)
    M = res.get("mle") or {}
    c.add("mle-m", "Maximum Likelihood: m", M.get("m"), 2, sym="m", eq=_EQ_MLE_M)
    c.add("mle-s0", "Maximum Likelihood: σ₀", M.get("sigma0"), 1, sym=r"\sigma_0", eq=_EQ_MLE_S)
    c.add("nSpec", c.t("Zahl der Proben", "Number of specimens"), best.get("n"), 0, sym="n")
    bo = res.get("boot") or {}
    if bo:
        c.use("boot")
        lev = 100 * bo.get("level", 0.9)
        c.add("level", c.t("Niveau des Vertrauensbereichs", "Confidence level"), lev, 0, "%", sym="1 - \\alpha")
        c.add("bootB", c.t("Bootstrap-Stichproben", "Bootstrap samples"), bo.get("B"), 0, sym="B")
        for k, de, en, sym, nd in (("m_ci", "Weibull-Modul m", "Weibull modulus m", "m", 2), ("sigma0_ci", "σ₀", "σ₀", r"{\sigma_0}", 1)):
            lo, hi = bo[k]
            stem = "m" if k == "m_ci" else "s0"
            c.add(f"{stem}Lo", c.t(f"{de}: untere Grenze", f"{en}: lower limit"), lo, nd, sym=sym + r"_{\mathrm{u}}")
            c.add(f"{stem}Hi", c.t(f"{de}: obere Grenze", f"{en}: upper limit"), hi, nd, sym=sym + r"_{\mathrm{o}}")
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
            eq, eqn = {"zug": (r"V_{\mathrm{eff}} = V", ""),
                       "3pb": (r"V_{\mathrm{eff}} = \frac{V}{2(m + 1)^2}", c.f(r"V_{\mathrm{eff}} = \frac{#}{2(# + 1)^2} = #", (V, 3), (m, 2), (sz[f"Veff{no}"], 3))),
                       "4pb": (r"V_{\mathrm{eff}} = V\,\frac{m L_i/L + 1}{2(m + 1)^2}",
                               c.f(r"V_{\mathrm{eff}} = # \cdot \frac{# \cdot #/# + 1}{2(# + 1)^2} = #", (V, 3), (m, 2), (Li, 3), (Ls, 3), (m, 2), (sz[f"Veff{no}"], 3)))
                       }.get(kind, ("", ""))
            c.add(f"V{no}", c.t(f"Volumen {no}", f"Volume {no}"), V, 3, sym=f"V_{no}")
            c.add(f"Veff{no}", c.t(f"Effektives Volumen {no}", f"Effective volume {no}"), sz[f"Veff{no}"], 3,
                  sym=r"V_{\mathrm{eff}," + str(no) + "}", eq=eq, eqn=eqn)
    c.use("proben")
    xs, Fs = L.get("x") or [], L.get("F") or []
    n = len(xs)
    for i, (x, F) in enumerate(list(zip(xs, Fs))[:MAX_ITEMS], 1):
        c.add(f"x{i}", c.t(f"Probe {i} (sortiert): Festigkeit", f"Specimen {i} (sorted): strength"), x, 1, sym=r"\sigma_i")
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
        else:
            eq_k = r"K_Q = \frac{P}{B\sqrt{W}}\,f(a/W)"
            eqn_k = c.f(r"K_Q = \frac{#}{# \cdot \sqrt{#}} \cdot # \cdot 10^{-6} = #", (P * 1e3, 0), (B_ / 1e3, 4), (W / 1e3, 4), (kq["f"], 3),
                        (kq["K"], 2))
            eq_f = (r"f = \frac{(2 + \alpha)(0.886 + 4.64\alpha - 13.32\alpha^2 + 14.72\alpha^3 - 5.6\alpha^4)}"
                    r"{(1 - \alpha)^{3/2}},\quad \alpha = \frac{a}{W}")
        c.say("KQ", "K_Q", eq_k, eqn_k, num=kq["K"], unit="MPa√m")
        c.add("f", c.t("Geometriefunktion f(a/W)", "Geometry function f(a/W)"), kq["f"], 3, sym="f(a/W)", eq=eq_f)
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
            head = c.t(f"Prüfung {i} ({name})", f"Check {i} ({name})")
            is_len = name[:2] in ("a ", "B ", "W ")
            c.add(f"chk{i}-v", head + c.t(": Wert", ": value"), chk["value"], 3, "mm" if is_len else "", sym=sym,
                  eq=f"{sym} = {eq_v}" if eq_v and eq_v != sym else "")
            if lim is not None:
                c.add(f"chk{i}-lim", head + c.t(": Grenze", ": limit"), lim, 3, "mm", sym=r"2.5\,(K_Q/R_p)^2",
                      eq=r"g = " + _EQ_LIM, eqn=c.f(r"g = 2.5\left(\frac{#}{#}\right)^2 \cdot 10^3 = #", (kq["K"], 2), (float(k["Rp"]), 0), (lim, 3)))
    cr = res.get("crack")
    if cr:
        c.use("riss")
        c.say("ac", "a_c", r"a_c = \frac{1}{\pi}\left(\frac{K_{Ic}}{Y\,\sigma}\right)^2",
              c.f(r"a_c = \frac{10^3}{\pi}\left(\frac{#}{# \cdot #}\right)^2 = #", (cr["KIc"], 2), (cr["Y"], 3), (cr["sigma"], 1), (cr["a_c_mm"], 3)),
              num=cr["a_c_mm"], unit="mm")
        c.add("KIc", c.t("Bruchzähigkeit KIc", "Fracture toughness KIc"), cr["KIc"], 2, "MPa√m", sym="K_{Ic}")
        c.add("sigma", c.t("Spannung σ", "Stress σ"), cr["sigma"], 1, "MPa", sym=r"\sigma")
        c.add("Y", c.t("Geometriefaktor Y", "Geometry factor Y"), cr["Y"], 3, sym="Y")


# ----------------------------------------------------------------------------- Härte
_EQ_H = {"HV": r"\mathrm{HV} = 0.1891\,\frac{F}{d^2}", "HK": r"\mathrm{HK} = 1.451\,\frac{F}{d^2}",
         "HBW": r"\mathrm{HBW} = 0.102\,\frac{2F}{\pi D\,(D - \sqrt{D^2 - d^2})}"}


def _haerte(c: Cat, res: dict, req: dict) -> None:
    meth = res["method"]
    ok = [r for r in res["rows"] if "value" in r]
    if ok:
        st = res["stats"]
        u = ok[0]["scale"].split()[0]
        c.use("statistik")
        c.say("mean", r"\bar H", r"\bar H = \frac{1}{n}\sum_i H_i",
              c.f(r"\bar H = \frac{1}{#}\sum_i H_i = #", (st["n"], 0), (st["mean"], 1)), num=st["mean"], unit=u)
        c.say("sd", "s", r"s = \sqrt{\frac{1}{n-1}\sum_i (H_i - \bar H)^2}", num=st.get("sd"))
        c.add("n", c.t("Zahl der Eindrücke", "Number of indents"), st["n"], 0, sym="n")
        c.add("min", c.t("Kleinste Härte", "Lowest hardness"), st["min"], 1, u, sym=r"H_{\min}", eq=r"H_{\min} = \min_i H_i")
        c.add("max", c.t("Grösste Härte", "Highest hardness"), st["max"], 1, u, sym=r"H_{\max}", eq=r"H_{\max} = \max_i H_i")
        if st.get("ci95") is not None:
            c.add("ci95", c.t("Halbbreite des 95-%-Vertrauensbereichs", "Half-width of the 95 % confidence interval"), st["ci95"], 2, u,
                  sym=r"u_{95}", eq=r"u_{95} = t_{0.975,\,n-1}\,\frac{s}{\sqrt{n}}")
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
            c.add(f"i{i}-d", name + ": d", d, 4, "mm", sym="d", eq=eq_d, eqn=eqn_d)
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
        c.say("conv", "y", r"y = y_1 + (x - x_1)\,\frac{y_2 - y_1}{x_2 - x_1}", num=cv["value"],
              unit="Rm" if (req.get("convert") or {}).get("to") == "Rm" else "")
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
            c.add("NA", c.t("Körner je mm²", "Grains per mm²"), g.get("NA"), 2, "1/mm²", sym="N_A")
            c.add("dG", c.t("Mittlerer Korndurchmesser", "Mean grain diameter"), g.get("d_um"), 2, "µm", sym="d",
                  eq=r"d = \frac{10^3}{\sqrt{N_A}}", eqn=c.f(r"d = \frac{10^3}{\sqrt{#}} = #", (g["NA"], 2), (g["d_um"], 2)))
    hp = res.get("hp")
    if hp:
        c.use("hp")
        line = r"\sigma_y = \sigma_0 + k_y\,d^{-1/2}"
        c.say("hpSigma0", r"\sigma_0", line, num=hp["sigma0"], unit="MPa")
        c.say("hpK", "k_y", line, num=hp["k"], unit="MPa√m")
        c.add("hpS0", c.t("Standardfehler von σ₀", "Standard error of σ₀"), hp.get("s_sigma0"), 2, "MPa", sym=r"s_{\sigma_0}")
        c.add("hpSk", c.t("Standardfehler von ky", "Standard error of ky"), hp.get("s_k"), 4, "MPa√m", sym="s_{k_y}")
        c.add("hpR2", "R² (Hall-Petch)", hp.get("r2"), 4, sym="R^2", eq=_R2)
        c.add("hpN", c.t("Punkte der Geraden", "Points of the line"), hp.get("n"), 0, sym="n")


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
    c.add("fitAa", c.t("Anodische Gerade: Achsenabschnitt", "Anodic line: intercept"), fa["a"], 4, "V", sym="a_a", eq=line)
    c.add("fitAb", c.t("Anodische Gerade: Steigung", "Anodic line: slope"), fa["b"], 4, "V/dec", sym="b_a", eq=line)
    c.add("fitCa", c.t("Kathodische Gerade: Achsenabschnitt", "Cathodic line: intercept"), fc["a"], 4, "V", sym="a_c", eq=line)
    c.add("fitCb", c.t("Kathodische Gerade: Steigung", "Cathodic line: slope"), fc["b"], 4, "V/dec", sym="b_c", eq=line)
    c.add("r2a", c.t("R² anodisch", "R² anodic"), res.get("r2_a"), 3, sym="R_a^2", eq=_R2)
    c.add("r2c", c.t("R² kathodisch", "R² cathodic"), res.get("r2_c"), 3, sym="R_c^2", eq=_R2)
    c.add("nA", c.t("Punkte im anodischen Ast", "Points in the anodic branch"), res.get("n_a"), 0, sym="n_a")
    c.add("nC", c.t("Punkte im kathodischen Ast", "Points in the cathodic branch"), res.get("n_c"), 0, sym="n_c")
    c.add("Ecorr0", c.t("Ruhepotential der Auswertung", "Open-circuit potential used"), res.get("E_corr_input"), 3, "V", sym="E_0")
    if res.get("Rp"):
        c.use("rp")
        c.say("Rp", "R_p", r"R_p = \left.\frac{\mathrm{d}E}{\mathrm{d}i}\right|_{|\eta| \le 10\,\mathrm{mV}}", num=res["Rp"], unit="Ω·cm²")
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
        c.add("bvI", c.t("Butler-Volmer: i_corr", "Butler-Volmer: i_corr").replace("_", ""), bv["icorr"], 3, "µA/cm²", sym="i_{corr}", eq=eq)
        c.add("bvBa", "Butler-Volmer: β_a".replace("_", ""), bv["ba"], 0, "mV/dec", sym=r"\beta_a", eq=eq)
        c.add("bvBc", "Butler-Volmer: β_c".replace("_", ""), bv["bc"], 0, "mV/dec", sym=r"\beta_c", eq=eq)
        c.add("bvE", c.t("Butler-Volmer: E_corr", "Butler-Volmer: E_corr").replace("_", ""), bv.get("Ecorr"), 3, "V", sym="E_{corr}", eq=eq)
        c.add("bvN", c.t("Butler-Volmer: Punkte", "Butler-Volmer: points"), bv.get("n"), 0, sym="n")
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
              eqn=c.f("EW = #/# = #", (met.get("M"), 3), (met.get("n"), 0), (res["EW"], 3)) if same else "")
        c.add("rho", c.t("Dichte", "Density"), res.get("rho"), 3, "g/cm³", sym=r"\rho")
        c.add("K1", c.t("Konstante K1", "Constant K1"), K1, 5, "mm·g/(µA·cm·a)", sym="K_1")


def _kriechen(c: Cat, res: dict, req: dict) -> None:
    lmp = res.get("lmp")
    if lmp:
        c.use("lmp")
        fit_eq = r"\lg\sigma = \sum_k c_k\,p^k,\quad p = \frac{P}{1000},\quad P = T\,(C + \lg t_r)"
        c.say("C", "C", "" if not lmp.get("C_fitted") else       # sonst eine Eingabe
              r"C = \arg\min_C \sum_i (\lg\sigma_i - \widehat{\lg\sigma}_i)^2", num=lmp["C"])
        c.add("lmpR2", "R² (Larson-Miller)", lmp.get("r2"), 4, sym="R^2", eq=r"R^2 = 1 - \frac{\sum_i (\lg\sigma_i - \widehat{\lg\sigma}_i)^2}{\sum_i (\lg\sigma_i - \overline{\lg\sigma})^2}")
        c.add("lmpN", c.t("Zahl der Versuche", "Number of tests"), lmp.get("n"), 0, sym="n")
        c.add("lmpDeg", c.t("Grad des Polynoms", "Degree of the polynomial"), lmp.get("deg"), 0, sym="g")
        coef = lmp.get("coef") or []
        deg = len(coef) - 1
        for j, v in enumerate(coef):
            pw = deg - j
            c.add(f"lmpCoef{pw}", c.t(f"Koeffizient c{pw}", f"Coefficient c{pw}"), v, 4, sym=f"c_{{{pw}}}", eq=fit_eq)
        pr = res.get("predict") or {}
        if pr.get("t_h"):
            q = req.get("predict") or {}
            c.use("vorhersage")
            s_, T_ = float(q["s"]), float(q["T"])
            c.say("tr", "t_r", r"t_r = 10^{P/T - C}",
                  c.f(r"t_r = 10^{#/(# + 273.15) - #} = #", (pr["P"], 0), (T_, 1), (lmp["C"], 2), (pr["t_h"], 0)), num=pr["t_h"], unit="h")
            c.add("prP", c.t("Larson-Miller-Parameter bei der Vorhersage", "Larson-Miller parameter of the prediction"), pr["P"], 0, sym="P",
                  eq=r"\lg\sigma = \sum_k c_k\,(P/1000)^k")
            c.add("prS", c.t("Spannung der Vorhersage", "Stress of the prediction"), s_, 1, "MPa", sym=r"\sigma")
            c.add("prT", c.t("Temperatur der Vorhersage", "Temperature of the prediction"), T_, 1, "°C", sym="T")
    nt = res.get("norton")
    if nt:
        c.use("norton")
        with_q = nt.get("Q_kJ") is not None
        eq = r"\lg\dot\varepsilon = \lg A + n\lg\sigma" + (r" - \frac{Q}{R T\ln 10}" if with_q else "")
        c.say("n", "n", eq, num=nt["n"])
        if with_q:
            c.say("Q", "Q", eq, num=nt["Q_kJ"], unit="kJ/mol")
        c.add("lgA", c.t("Konstante lg A", "Constant lg A"), nt.get("lgA"), 4, sym=r"\lg A", eq=eq)
        c.add("sN", c.t("Standardfehler von n", "Standard error of n"), nt.get("s_n"), 3, sym="s_n")
        c.add("sQ", c.t("Standardfehler von Q", "Standard error of Q"), nt.get("s_Q"), 2, "kJ/mol", sym="s_Q")
        c.add("ntR2", "R² (Norton)", nt.get("r2"), 4, sym="R^2", eq=_R2)
        c.add("ntN", c.t("Punkte im Ausgleich", "Points in the fit"), nt.get("N"), 0, sym="N")


CATALOGUE = {"auswahl": _auswahl, "karten": _karten, "kristall": _kristall, "struktur": _struktur, "gitter": _gitter, "xrd": _xrd,
             "phasen": _phasen, "stahl": _stahl, "laminat": _laminat, "ermuedung": _ermuedung, "weibull": _weibull, "bruch": _bruch,
             "haerte": _haerte, "korrosion": _korrosion, "kriechen": _kriechen}


def extend(s, tool: str, res: dict, req: dict) -> None:
    """Werte eines Abschnitts ergänzen und beschreiben; ein Fehler bleibt sichtbar (kein Auffangen)."""
    c = Cat(s)
    CATALOGUE[tool](c, res, req)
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
