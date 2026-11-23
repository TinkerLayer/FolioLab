"""Berichtswerte des TGA-Moduls: was Abbildungen, Legenden, Tabellen und Ergebnisfelder zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie die Abbildungen (steps.analyse, composition, deconv, dsc, search,
kinetics.run_all). Bestehende Werte behalten Schlüssel und Text und bekommen nur Gruppe, Symbol, Gleichung und die genaue
Zahl. Die Gleichungen geben wieder, was der Code rechnet.
"""
from __future__ import annotations

import math
import re

import numpy as np
from labbundle import distinct_names, tex_escape

from . import charts as C

MAX_ITEMS = 30                                   # einzelne Stufen, Abschnitte, Spitzen

GROUPS = {
    "mess": ("Messung", "Measurement"),
    "stufen": ("Stufen", "Steps"),
    "liste": ("Einzelne Stufen (erste 30)", "Individual steps (first 30)"),
    "verlust": ("Temperatur bei Massenverlust", "Temperature at mass loss"),
    "rest": ("Rückstand", "Residue"),
    "iso": ("Isotherme Abschnitte", "Isothermal segments"),
    "comp": ("Zusammensetzung", "Composition"),
    "rx": ("Stöchiometrie", "Stoichiometry"),
    "cal": ("Kalibrierprüfung", "Calibration check"),
    "suche": ("Bibliothekssuche", "Library search"),
    "mischung": ("Mischungsanalyse", "Mixture analysis"),
    "trennung": ("DTG-Trennung", "DTG separation"),
    "dsc": ("DSC: Peaks", "DSC: peaks"),
    "glas": ("DSC: Glasübergänge", "DSC: glass transitions"),
    "wdh": ("Wiederholungen", "Replicates"),
    "k-mittel": ("Kinetik: Ea (Mittel)", "Kinetics: Ea (mean)"),
    "k-alpha": ("Kinetik: Ea je Umsatz", "Kinetics: Ea per conversion"),
    "k-kis": ("Kinetik: Kissinger", "Kinetics: Kissinger"),
    "k-lna": ("Kinetik: ln A", "Kinetics: ln A"),
    "k-cr": ("Kinetik: Coats-Redfern", "Kinetics: Coats-Redfern"),
    "k-master": ("Kinetik: Master-Plot", "Kinetics: master plot"),
    "k-life": ("Kinetik: Lebensdauer", "Kinetics: lifetime"),
    "k-beta": ("Kinetik: Heizraten", "Kinetics: heating rates"),
}

S_STEP = ["dtg", "stufen"]
S_COMP = ["zusammensetzung"]
S_RX = ["dtg", "stufen", "stoechiometrie"]
S_DSC = ["dsc"]
S_SEARCH = ["suche", "dtg"]
S_MIX = ["mischung", "dtg"]
S_DC = ["dtg", "trennung"]
S_KIN = ["kinetik"]

_R2 = r"R^2 = 1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i (y_i-\bar y)^2}"
_HF_UNIT = {"mW": "mW", "W/g": "W/g", "uV": "µV"}
_METHODS = ("friedman", "ofw", "kas", "starink", "vyazovkin")


def _ok(v) -> bool:
    try:
        return v is not None and math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _plain(s) -> str:
    return tex_escape(" ".join(str(s or "").split()))


class _Cat:
    """Schreibt Werte eines Laufs: Schlüssel mit Präfix, Gruppe in der Sprache des Berichts."""

    def __init__(self, b, lang: str, prefix: str = "", name: str = ""):
        self.b, self.lang, self.de = b, lang, lang == "de"
        self.k = (prefix + "-") if prefix else ""
        self.head = f"{name}: " if prefix else ""        # im Vergleich: „<Lauf>: <Gruppe>“
        self._n, self._keys = -1, set()

    def group(self, gid: str) -> str:
        return self.head + GROUPS[gid][0 if self.de else 1]

    def has(self, key: str) -> bool:
        """Gibt es den Schlüssel schon? Ein bestehender Wert gewinnt und bleibt, wie er ist."""
        if len(self.b.values) != self._n:
            self._n, self._keys = len(self.b.values), {v["key"] for v in self.b.values}
        return key in self._keys

    def n(self, v, nd: int = 2) -> str:
        """Zahl in einer Gleichung (Mathematikmodus)."""
        s = f"{float(v):.{nd}f}"
        if s.startswith("-") and not s.strip("-0."):
            s = s[1:]
        return s.replace(".", "{,}") if self.de else s

    def d(self, text: str) -> str:
        """Feste Dezimalzahl einer Gleichung im Format der Sprache."""
        return text.replace(".", "{,}") if self.de else text

    def info(self, gid, sym="", eq="", eqn="") -> dict:
        out = {"group": self.group(gid)}
        for name, val in (("sym", sym), ("eq", eq), ("eqn", eqn)):
            if val:
                out[name] = val
        return out

    def add(self, key, de, en, value, nd, gid, steps=None, unit="", sym="", eq="", eqn="") -> bool:
        if self.has(self.k + key):
            return False
        return self.b.add_value(self.k + key, de if self.de else en, value, nd, unit, needs=steps,
                                **self.info(gid, sym, eq, eqn))

    def text(self, key, de, en, shown, gid, steps=None) -> None:
        full = self.k + key
        if self.has(full):
            return
        self.b.add_values([(full, de if self.de else en, tex_escape(shown), str(shown))], needs={full: steps} if steps else None)
        self.b.describe_values({full: self.info(gid)})

    def describe(self, key, gid, num=None, unit="", sym="", eq="", eqn="") -> None:
        d = self.info(gid, sym, eq, eqn)
        if num is not None:
            d["num"] = num
        if unit:
            d["unit"] = unit
        self.b.describe_values({self.k + key: d})


# ----------------------------------------------------------------------------- Messung, Stufen, Kennwerte
def _measurement(c: _Cat, a) -> None:
    o = a.orig
    meta = o.meta or {}
    if o.m0:
        c.add("m0", "Einwaage", "Sample mass", o.m0, 3, "mess", unit="mg", sym="m_0")
    if meta.get("rate"):
        c.add("rate", "Heizrate", "Heating rate", float(meta["rate"]), 1, "mess", unit="K/min", sym=r"\beta")


def _crossing(side: str) -> str:
    return (r"T_\mathrm{" + side + r"} = \frac{c_\mathrm{B}-c_\mathrm{W}}{k_\mathrm{W}-k_\mathrm{B}}")


def _step_values(c: _Cat, a) -> None:
    st = a.steps
    if not st:
        return
    losses = [float(x["loss"]) for x in st]
    rels = [100 * float(x["loss"]) / float(x["m_start"]) for x in st if _ok(x.get("m_start")) and float(x["m_start"]) > 0]
    c.add("steps-n", "Anzahl Stufen", "Number of steps", len(st), 0, "stufen", S_STEP, sym="n")
    c.add("steps-total", "Summe der Massenverluste", "Sum of the mass losses", float(np.sum(losses)), 2, "stufen", S_STEP, unit="%",
          sym=r"\Delta m_\mathrm{ges}", eq=r"\Delta m_\mathrm{ges} = \sum_{i=1}^{n} \Delta m_i")
    c.add("steps-mean", "Mittlerer Massenverlust je Stufe", "Mean mass loss per step", float(np.mean(losses)), 2, "stufen", S_STEP,
          unit="%", sym=r"\overline{\Delta m}", eq=r"\overline{\Delta m} = \frac{1}{n}\sum_{i=1}^{n} \Delta m_i")
    if rels:
        c.add("steps-relmean", "Mittlerer relativer Rückgang je Stufe", "Mean relative decline per step", float(np.mean(rels)), 2,
              "stufen", S_STEP, unit="%", sym=r"\overline{D}", eq=r"\overline{D} = \frac{1}{n}\sum_{i=1}^{n} D_i,\quad D_i = 100\,\frac{m_{a,i}-m_{b,i}}{m_{a,i}}")
    for pos, x in enumerate(st, 1):
        i = x["no"]
        rate_t = r"\mathrm{d}m/\mathrm{d}t" if x.get("gain") else r"-\mathrm{d}m/\mathrm{d}t"
        rate_T = r"\mathrm{d}m/\mathrm{d}T" if x.get("gain") else r"-\mathrm{d}m/\mathrm{d}T"
        ma, mb = x.get("m_start"), x.get("m_end")
        eqn = f"\\Delta m = {c.n(ma, 3)} - {c.n(mb, 3)} = {c.n(x['loss'], 3)}" if _ok(ma) and _ok(mb) else ""
        c.describe(f"step{i}-loss", "liste", num=x["loss"], unit="%", sym=r"\Delta m", eq=r"\Delta m = m_a - m_b", eqn=eqn)
        c.describe(f"step{i}-onset", "liste", num=x.get("T_onset"), unit="°C", sym=r"T_\mathrm{on}", eq=_crossing("on"))
        c.describe(f"step{i}-peak", "liste", num=x.get("T_peak"), unit="°C", sym=r"T_\mathrm{p}",
                   eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_{a\le i\le b}(" + rate_t + ")_i")
        c.describe(f"step{i}-endset", "liste", num=x.get("T_endset"), unit="°C", sym=r"T_\mathrm{end}", eq=_crossing("end"))
        if pos > MAX_ITEMS:
            continue
        de, en = f"Stufe {i}", f"Step {i}"
        c.add(f"step{i}-lossmg", f"Verlust {de} in mg", f"Loss {en.lower()} in mg", x.get("loss_mg"), 3, "liste", S_STEP, unit="mg",
              sym=r"\Delta m_\mathrm{mg}", eq=r"\Delta m_\mathrm{mg} = m_{\mathrm{mg},a} - m_{\mathrm{mg},b}")
        if _ok(ma) and float(ma) > 0:
            rel = 100 * float(x["loss"]) / float(ma)
            c.add(f"step{i}-rel", f"Relativer Rückgang {de}", f"Relative decline {en.lower()}", rel, 2, "liste", S_STEP, unit="%",
                  sym="D", eq=r"D = 100\,\frac{m_a-m_b}{m_a}",
                  eqn=f"D = 100\\cdot\\frac{{{c.n(ma, 3)}-{c.n(mb, 3)}}}{{{c.n(ma, 3)}}} = {c.n(rel, 2)}")
        c.add(f"step{i}-mstart", f"Masse am Beginn {de}", f"Mass at start of {en.lower()}", ma, 2, "liste", S_STEP, unit="%", sym="m_a")
        c.add(f"step{i}-mend", f"Masse am Ende {de}", f"Mass at end of {en.lower()}", mb, 2, "liste", S_STEP, unit="%", sym="m_b")
        c.add(f"step{i}-Tstart", f"Beginn {de}", f"Start of {en.lower()}", x.get("T_start"), 1, "liste", S_STEP, unit="°C", sym="T_a")
        c.add(f"step{i}-Tend", f"Ende {de}", f"End of {en.lower()}", x.get("T_end"), 1, "liste", S_STEP, unit="°C", sym="T_b")
        c.add(f"step{i}-mid", f"Mittelpunkt {de}", f"Midpoint {en.lower()}", x.get("T_mid"), 1, "liste", S_STEP, unit="°C",
              sym=r"T_\mathrm{mid}", eq=r"m(T_\mathrm{mid}) = m_a - \Delta m/2")
        if x.get("x") == "T":
            c.add(f"step{i}-inflection", f"Wendepunkt {de}", f"Inflection {en.lower()}", x.get("T_inflection"), 1, "liste", S_STEP,
                  unit="°C", sym=r"T_\mathrm{w}", eq=r"T_\mathrm{w} = T_q,\quad q = \arg\max_{a\le i\le b}(" + rate_T + ")_i")
        c.add(f"step{i}-rate", f"Maximale Rate {de}", f"Maximum rate {en.lower()}", x.get("rate_peak"), 3, "liste", S_STEP, unit="%/min",
              sym=r"r_{\max}", eq=r"r_{\max} = \max_{a\le i\le b}(" + rate_t + ")_i")
        c.add(f"step{i}-rateT", f"Maximale Rate je Kelvin {de}", f"Maximum rate per kelvin {en.lower()}", x.get("rate_peak_T"), 3, "liste",
              S_STEP, unit="%/°C", sym=r"r_{T}",
              eq=r"r_{T} = (" + rate_T + r")_k,\quad k = \arg\max_{a\le i\le b}(" + rate_t + ")_i")
        for kk, lab_de, lab_en, value in (("timestart", "Beginn", "start", x.get("t_start")), ("timeend", "Ende", "end", x.get("t_end")),
                                          ("timepeak", "DTG-Spitze", "DTG peak", x.get("t_peak")), ("timemid", "Mittelpunkt", "midpoint", x.get("t_mid")),
                                          ("timeonset", "Onset", "onset", C._step_x(a.run, x, "onset", "t")),
                                          ("timeendset", "Endset", "endset", C._step_x(a.run, x, "endset", "t"))):
            c.add(f"step{i}-{kk}", f"{lab_de} {de} (Zeit)", f"{lab_en} {en.lower()} (time)", value, 2, "liste", S_STEP, unit="min")


def _loss_levels(c: _Cat, a) -> None:
    for lv, x in (a.st.get("loss_T") or {}).items():
        if not x:
            continue
        sym = f"T_{{{lv}\\%}}"
        c.describe(f"t{lv}", "verlust", num=x.get("T"), unit="°C", sym=sym, eq=f"m({sym}) = m_\\mathrm{{S}} - {lv}\\,\\%")
        ts = f"t_{{{lv}\\%}}"
        c.add(f"t{lv}-time", f"Zeit bei {lv} % Massenverlust", f"Time at {lv} % mass loss", x.get("t"), 2, "verlust", unit="min", sym=ts,
              eq=f"m({ts}) = m_\\mathrm{{S}} - {lv}\\,\\%")


def _residue(c: _Cat, a) -> None:
    res = a.st.get("residue") or {}
    if res.get("end") is None:
        return
    med = r"\operatorname{median}(m_{n-2},m_{n-1},m_n)"
    c.describe("residue", "rest", num=res["end"], unit="%", sym=r"m_\mathrm{R}", eq=r"m_\mathrm{R} = " + med)
    c.add("residue-mg", "Rückstand in mg", "Residue in mg", res.get("end_mg"), 3, "rest", unit="mg", sym=r"m_{\mathrm{R,mg}}",
          eq=r"m_{\mathrm{R,mg}} = \operatorname{median}(m_{\mathrm{mg},n-2},m_{\mathrm{mg},n-1},m_{\mathrm{mg},n})")
    c.add("residue-T", "Temperatur am Ende", "Temperature at the end", res.get("T_end"), 1, "rest", unit="°C", sym=r"T_\mathrm{E}")
    at = res.get("at") or {}
    if at.get("T") is not None:
        eq = r"m(T_x) = m_k,\quad k = \min\{i : T_i \ge T_x\}"
        c.add("residue-at-T", "Temperatur der Ablesung", "Temperature of the reading", at.get("T"), 1, "rest", unit="°C", sym="T_x")
        c.add("residue-at", "Rückstand bei gewählter Temperatur", "Residue at the chosen temperature", at.get("m"), 2, "rest", unit="%",
              sym="m(T_x)", eq=eq)
        c.add("residue-at-mg", "Rückstand bei gewählter Temperatur in mg", "Residue at the chosen temperature in mg", at.get("mg"), 3, "rest",
              unit="mg", sym=r"m_\mathrm{mg}(T_x)")


def _isothermal(c: _Cat, a) -> None:
    if not a.run.has_T:
        return
    for i, x in enumerate((a.st.get("iso") or [])[:MAX_ITEMS], 1):
        c.add(f"iso{i}-T", f"Isotherm {i}: Temperatur", f"Isothermal {i}: temperature", x.get("T"), 1, "iso", unit="°C", sym="T")
        c.add(f"iso{i}-dur", f"Isotherm {i}: Dauer", f"Isothermal {i}: duration", x.get("duration"), 1, "iso", unit="min", sym=r"\Delta t",
              eq=r"\Delta t = t_1 - t_0")
        c.add(f"iso{i}-loss", f"Isotherm {i}: Verlust", f"Isothermal {i}: loss", x.get("loss"), 2, "iso", unit="%", sym=r"\Delta m",
              eq=r"\Delta m = m(t_0) - m(t_1)")
        c.add(f"iso{i}-lossafter", f"Isotherm {i}: Verlust nach Haltezeit", f"Isothermal {i}: loss after hold", x.get("loss_after"), 2, "iso",
              unit="%", sym=r"\Delta m_h", eq=r"\Delta m_h = m(t_0) - m(t_0+t_h)")


# ----------------------------------------------------------------------------- Zusammensetzung, Stöchiometrie, Kalibrierung
_READ = {"S": r"m_\mathrm{S}", "M1": "m_1", "M2": "m_2", "E": r"m_\mathrm{E}"}


def _read_sym(key: str) -> str:
    return _READ.get(key) or (f"m_{{\\mathrm{{{key}}}}}")


def _comp_eq(c: _Cat, row: dict, read: dict) -> tuple[str, str]:
    """Gleichung einer Zeile aus den Ablesungen, die composition.compose dazu festgehalten hat."""
    t = row.get("_terms") or {}
    plus, minus = t.get("plus"), t.get("minus")
    if not plus or plus not in read:
        return "", ""
    sp, vp = _read_sym(plus), c.n(read[plus]["pct"], 2)
    if minus and minus in read:
        sm, vm = _read_sym(minus), c.n(read[minus]["pct"], 2)
        body, nums = f"{sp} - {sm}", f"{vp} - {vm}"
    else:
        body, nums = sp, vp
    if t.get("basis") == "S" and "S" in read:
        vs = c.n(read["S"]["pct"], 2)
        return f"w = 100\\,({body})/{_READ['S']}", f"w = 100\\cdot({nums})/{vs} = {c.n(row['pct'], 2)}"
    return f"w = {body}", f"w = {nums} = {c.n(row['pct'], 2)}"


def _composition(c: _Cat, a) -> None:
    comp = a.comp
    if not comp:
        return
    read = comp.get("_read") or {}
    d7582 = comp.get("preset") == "d7582"
    for i, r in enumerate(comp.get("rows") or [], 1):
        eq, eqn = _comp_eq(c, r, read)
        c.describe(f"comp{i}", "comp", num=r.get("pct"), unit="%", sym="w", eq=eq, eqn=eqn)
        if i > MAX_ITEMS:
            continue
        name = _plain(r.get("name"))
        c.add(f"comp{i}-mg", f"{name} in mg", f"{name} in mg", r.get("mg"), 3, "comp", S_COMP, unit="mg", sym=r"m_w",
              eq=(r"m_w = w\,m_{\mathrm{S,mg}}/100" if d7582 else r"m_w = w\,m_\mathrm{ref}/100"))
        c.add(f"comp{i}-dry", f"{name}, wasserfrei", f"{name}, moisture-free", r.get("dry"), 2, "comp", S_COMP, unit="%", sym=r"w_\mathrm{d}",
              eq=r"w_\mathrm{d} = 100\,w/(100-w_\mathrm{H_2O})")


def _reactions(c: _Cat, a) -> None:
    by = {s["no"]: s for s in a.steps}
    eq_th = r"L_\mathrm{th} = 100\,\frac{\sum_g \nu_g M_g}{M}"
    for i, r in enumerate(a.reactions, 1):
        s = by.get(r.get("step"))
        eqn = ""
        if s is not None and _ok(r.get("theory")):
            eqn = f"w = 100\\cdot {c.n(s['loss'], 3)}/{c.n(r['theory'], 3)} = {c.n(r['content'], 2)}"
        c.describe(f"content{i}", "rx", num=r.get("content"), unit="%", sym="w", eq=r"w = 100\,L/L_\mathrm{th}", eqn=eqn)
        if i > MAX_ITEMS:
            continue
        name = _plain(r.get("label"))
        c.add(f"content{i}-theory", f"{name}: theoretischer Verlust", f"{name}: theoretical loss", r.get("theory"), 2, "rx", S_RX, unit="%",
              sym=r"L_\mathrm{th}", eq=eq_th)


def _calibration(c: _Cat, a) -> None:
    rows = (a.calib or {}).get("rows") or []
    eq_th = r"L_\mathrm{th} = 100\,\frac{\sum_g \nu_g M_g}{M}"
    for i, r in enumerate(rows[:MAX_ITEMS], 1):
        gas = _plain(r.get("gas"))
        c.add(f"cal{i}-theory", f"{gas}: theoretisch", f"{gas}: theory", r.get("theory"), 2, "cal", unit="%", sym=r"L_\mathrm{th}", eq=eq_th)
        c.add(f"cal{i}-measured", f"{gas}: gemessen", f"{gas}: measured", r.get("measured"), 2, "cal", unit="%", sym=r"L_\mathrm{m}",
              eq=r"L_\mathrm{m} = m_a - m_b")
        eqn = ""
        if _ok(r.get("measured")) and _ok(r.get("theory")):
            eqn = f"\\Delta = {c.n(r['measured'], 3)} - {c.n(r['theory'], 3)} = {c.n(r['delta'], 3)}"
        c.add(f"cal{i}-delta", f"{gas}: Abweichung", f"{gas}: deviation", r.get("delta"), 2, "cal", unit="%", sym=r"\Delta",
              eq=r"\Delta = L_\mathrm{m} - L_\mathrm{th}", eqn=eqn)


# ----------------------------------------------------------------------------- Trennung, DSC
def _deconv(c: _Cat, a) -> None:
    dc = a.deconv
    if not dc or dc.get("error"):
        return
    c.add("dc-r2", "Trennung: R²", "Separation: R²", dc.get("r2"), 4, "trennung", S_DC, sym="R^2", eq=_R2)
    c.add("dc-total", "Fläche der DTG im Bereich", "Area of the DTG in the range", dc.get("total"), 2, "trennung", S_DC, unit="%",
          sym=r"F_\mathrm{ges}", eq=r"F_\mathrm{ges} = \int \mathrm{DTG}\,\mathrm{d}T")
    model = (r"y(T) = \frac{F}{N}\exp\Bigl[-\ln 2\,\Bigl(\frac{\ln(1+2a(T-T_0)/w)}{a}\Bigr)^2\Bigr],\quad a = \ln(h_\mathrm{r}/h_\mathrm{l}),"
             r"\quad w = \frac{2a\,h_\mathrm{r}}{e^{a}-1},\quad N = \frac{w}{2}\sqrt{\frac{\pi}{\ln 2}}\,e^{a^2/(4\ln 2)}")
    for i, p in enumerate((dc.get("peaks") or [])[:MAX_ITEMS], 1):
        name = _plain(p.get("name"))
        c.add(f"dc{i}-x0", f"{name}: Lage", f"{name}: position", p.get("x0"), 1, "trennung", S_DC, unit="°C", sym="T_0", eq=model)
        c.add(f"dc{i}-area", f"{name}: Fläche", f"{name}: area", p.get("area"), 2, "trennung", S_DC, unit="%", sym="F", eq=model)
        c.add(f"dc{i}-hwl", f"{name}: Halbwertsbreite links", f"{name}: left half width", p.get("hwl"), 1, "trennung", S_DC, unit="K",
              sym=r"h_\mathrm{l}", eq=model)
        c.add(f"dc{i}-hwr", f"{name}: Halbwertsbreite rechts", f"{name}: right half width", p.get("hwr"), 1, "trennung", S_DC, unit="K",
              sym=r"h_\mathrm{r}", eq=model)


def _dsc(c: _Cat, a) -> None:
    d = a.dsc or {}
    unit = _HF_UNIT.get(d.get("unit"), "")
    integral = r"\int(\Phi-\Phi_\mathrm{b})\,\mathrm{d}t"
    per_mass = d.get("unit") == "mW"
    for i, p in enumerate([p for p in d.get("peaks") or [] if "error" not in p], 1):
        c.describe(f"dsc{i}-tp", "dsc", num=p.get("T_peak"), unit="°C", sym=r"T_\mathrm{p}",
                   eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_i|\Phi_i-\Phi_{\mathrm{b},i}|")
        body = (r"\frac{1}{m_0}\left|" + integral + r"\right|") if per_mass else (r"\left|" + integral + r"\right|")
        sign = "" if p.get("kind") == "endo" else "-"
        if p.get("dH") is not None:
            c.describe(f"dsc{i}-dh", "dsc", num=p.get("dH_signed"), unit="J/g", sym=r"\Delta h", eq=r"\Delta h = " + sign + body)
        if i > MAX_ITEMS:
            continue
        tag = f"Peak {i}"
        eq_tan = r"T = T_j - \frac{d_j}{(\mathrm{d}d/\mathrm{d}T)_j},\quad d = \Phi-\Phi_\mathrm{b}"
        c.add(f"dsc{i}-onset", f"DSC {tag}: Onset", f"DSC {tag}: onset", p.get("T_onset"), 1, "dsc", S_DSC, unit="°C", sym=r"T_\mathrm{on}", eq=eq_tan)
        c.add(f"dsc{i}-endset", f"DSC {tag}: Endset", f"DSC {tag}: endset", p.get("T_endset"), 1, "dsc", S_DSC, unit="°C", sym=r"T_\mathrm{end}", eq=eq_tan)
        c.add(f"dsc{i}-lo", f"DSC {tag}: Beginn des Bereichs", f"DSC {tag}: start of the range", p.get("lo"), 1, "dsc", S_DSC, unit="°C")
        c.add(f"dsc{i}-hi", f"DSC {tag}: Ende des Bereichs", f"DSC {tag}: end of the range", p.get("hi"), 1, "dsc", S_DSC, unit="°C")
        c.add(f"dsc{i}-area", f"DSC {tag}: Fläche", f"DSC {tag}: area", p.get("area"), 2, "dsc", S_DSC, unit=str(p.get("area_unit") or ""),
              sym="Q", eq=r"Q = \left|" + integral + r"\right|")
        c.add(f"dsc{i}-height", f"DSC {tag}: Höhe", f"DSC {tag}: height", p.get("height"), 3, "dsc", S_DSC, unit=unit, sym="H",
              eq=r"H = \max_i|\Phi_i-\Phi_{\mathrm{b},i}|")
        c.add(f"dsc{i}-dhabs", f"DSC {tag}: Enthalpie (Betrag)", f"DSC {tag}: enthalpy (magnitude)", p.get("dH"), 2, "dsc", S_DSC, unit="J/g",
              sym=r"|\Delta h|", eq=r"|\Delta h| = " + body)
    beta = r"\beta"
    for i, g in enumerate([g for g in d.get("tg") or [] if "error" not in g], 1):
        c.describe(f"tg{i}", "glas", num=g.get("Tg_mid"), unit="°C", sym=r"T_\mathrm{g}",
                   eq=r"\Phi(T_\mathrm{g}) = \tfrac12\bigl[f_1(T_\mathrm{g})+f_2(T_\mathrm{g})\bigr]")
        if i > MAX_ITEMS:
            continue
        tag = f"Tg {i}"
        c.add(f"tg{i}-onset", f"{tag}: Onset", f"{tag}: onset", g.get("T_onset"), 1, "glas", S_DSC, unit="°C", sym=r"T_\mathrm{g,on}",
              eq=r"T_\mathrm{g,on} = \frac{c_\mathrm{W}-b_1}{a_1-k_\mathrm{W}}")
        c.add(f"tg{i}-endset", f"{tag}: Endset", f"{tag}: endset", g.get("T_endset"), 1, "glas", S_DSC, unit="°C", sym=r"T_\mathrm{g,end}",
              eq=r"T_\mathrm{g,end} = \frac{c_\mathrm{W}-b_2}{a_2-k_\mathrm{W}}")
        c.add(f"tg{i}-step", f"{tag}: Stufenhöhe", f"{tag}: step height", g.get("step"), 3, "glas", S_DSC, unit=str(g.get("step_unit") or ""),
              sym=r"\Delta\Phi", eq=r"\Delta\Phi = \bigl|f_2(T_\mathrm{g})-f_1(T_\mathrm{g})\bigr|")
        eq_cp = (r"\Delta c_p = \frac{\Delta\Phi}{m_0\," + beta + "}") if per_mass else (r"\Delta c_p = \frac{\Delta\Phi}{" + beta + "}")
        c.add(f"tg{i}-dcp", f"{tag}: Delta cp", f"{tag}: delta cp", g.get("dcp"), 3, "glas", S_DSC, unit="J/(g·K)", sym=r"\Delta c_p", eq=eq_cp)


# ----------------------------------------------------------------------------- Suche, Mischung
def _hqi_eq(c: _Cat, s: dict, h: dict) -> str:
    """Trefferwert, wie search.search ihn gebildet hat; die Prüfung am gespeicherten Treffer zeigt, ob der Abzug für eine
    andere Atmosphäre dabei war. Passt keine Form, bleibt die Gleichung weg."""
    mode = (s or {}).get("mode") or "both"
    try:
        w = float(s.get("w_curve", 0.6) if s.get("w_curve") is not None else 0.6)
    except (TypeError, ValueError, AttributeError):
        w = 0.6
    C_, S_, hqi = h.get("curve"), h.get("step"), h.get("hqi")
    if not (_ok(C_) and _ok(S_) and _ok(hqi)):
        return ""
    if mode == "curve":
        base, body = float(C_), "C"
    elif mode == "steps":
        base, body = float(S_), "S"
    else:
        base, body = w * float(C_) + (1 - w) * float(S_), f"{c.n(w, 2)}\\,C + {c.n(1 - w, 2)}\\,S"
    if abs(base - float(hqi)) <= 0.03:
        return r"\mathrm{HQI} = " + body
    if abs(0.85 * base - float(hqi)) <= 0.03:
        return r"\mathrm{HQI} = " + c.d("0.85") + r"\,(" + body + ")"
    return ""


def _search(c: _Cat, s: dict, hits: list) -> None:
    if not hits:
        return
    eq_c = r"C = 100\,\max\bigl(0,\,\max_s\cos\theta_s\sqrt{c_s}\bigr)"
    eq_s = r"S = 100\exp\bigl(-\tfrac12\,\overline{\min(9,\chi_k^2)}\bigr)"
    eq_v = r"c_s = \frac{\sum_{i\in W}\max(G_{s,i},0)}{\sum_i\max(G_i,0)}"
    c.describe("hit1", "suche")
    c.describe("hqi1", "suche", num=hits[0].get("hqi"), sym=r"\mathrm{HQI}", eq=_hqi_eq(c, s, hits[0]))
    for i, h in enumerate(hits[:10], 1):                 # die Zeilen der Treffertabelle
        if i > 1:
            c.text(f"hit{i}", f"Treffer {i}", f"Hit {i}", h.get("name", ""), "suche", S_SEARCH)
            c.add(f"hqi{i}", f"Trefferwert {i}", f"Hit score {i}", h.get("hqi"), 1, "suche", S_SEARCH, sym=r"\mathrm{HQI}", eq=_hqi_eq(c, s, h))
        c.add(f"hit{i}-curve", f"Treffer {i}: Kurvenwert", f"Hit {i}: curve score", h.get("curve"), 1, "suche", S_SEARCH, sym="C", eq=eq_c)
        c.add(f"hit{i}-steps", f"Treffer {i}: Stufenwert", f"Hit {i}: step score", h.get("step"), 1, "suche", S_SEARCH, sym="S", eq=eq_s)
        if _ok(h.get("coverage")):
            c.add(f"hit{i}-cov", f"Treffer {i}: Abdeckung", f"Hit {i}: coverage", 100 * float(h["coverage"]), 1, "suche", S_SEARCH, unit="%",
                  sym="c", eq=r"c = 100\,c_s,\quad " + eq_v)
        c.add(f"hit{i}-shift", f"Treffer {i}: Verschiebung", f"Hit {i}: shift", h.get("shift"), 0, "suche", S_SEARCH, unit="K", sym="s")


def _mixture(c: _Cat, mix: dict | None) -> None:
    if not mix:
        return
    comps = mix.get("components") or []
    c.add("mix-hqi", "Anpassung der Mischung", "Fit of the mixture", mix.get("hqi"), 1, "mischung", S_MIX, sym=r"\mathrm{HQI}",
          eq=r"\mathrm{HQI} = 100\,\Bigl(1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i y_i^2}\Bigr)")
    for i, x in enumerate(comps[:MAX_ITEMS], 1):
        if not _ok(x.get("frac")):
            continue
        name = _plain(x.get("name"))
        c.add(f"mix{i}", f"Massenanteil {name}", f"Mass fraction {name}", 100 * float(x["frac"]), 1, "mischung", S_MIX, unit="%", sym="w_j",
              eq=r"y = \sum_j w_j\,G_j,\quad w_j \ge 0")
        c.add(f"mix{i}-shift", f"Verschiebung {name}", f"Shift {name}", x.get("shift"), 0, "mischung", S_MIX, unit="K", sym="s_j")
    if mix.get("sum") is not None:
        c.add("mix-sum", "Summe der Anteile", "Sum of fractions", 100 * float(mix["sum"]), 1, "mischung", S_MIX, unit="%", sym=r"\sum w",
              eq=r"\sum w = 100\sum_j w_j")
    if (mix.get("inert") or 0) > 0.005:                  # wie Tabelle und Legende
        c.add("mix-inert", "Anteil ohne Massenverlust", "Fraction without mass loss", 100 * float(mix["inert"]), 1, "mischung", S_MIX, unit="%",
              sym=r"w_\mathrm{inert}", eq=r"w_\mathrm{inert} = 100\,\max\bigl(0,\,1-\sum_j w_j\bigr)")
    if mix.get("residue_pred") is not None and comps and all(x.get("residue") is not None for x in comps):
        c.add("mix-residue", "Rückstand aus den Referenzen", "Residue from the references", mix["residue_pred"], 1, "mischung", S_MIX, unit="%",
              sym=r"m_\mathrm{R}", eq=r"m_\mathrm{R} = \sum_j w_j R_j + 100\,w_\mathrm{inert}")


def run_name(a) -> str:
    """Name des Laufs in den Wertegruppen eines Vergleichs."""
    return getattr(a, "value_run", None) or " ".join(str(a.name).split())


def name_runs(analyses) -> None:
    """Gleich benannte Läufe eines Vergleichs bekommen ihre Nummer, damit ihre Gruppen getrennt bleiben."""
    for a, n in zip(analyses, distinct_names([a.name for a in analyses])):
        a.value_run = n


def describe_rest(b, lang: str, prefix: str = "", name: str = "", equations=()) -> None:
    """Gruppe für die Werte, die andere Teile schreiben: eigene Gleichungen (mit ihrer Formel) und Messunsicherheit."""
    from labcalc import formulas as F
    k = (prefix + "-") if prefix else ""
    head = f"{name}: " if prefix else ""
    i = 0 if lang == "de" else 1
    own = {f"{k}eq-{F._key(r['sym'])}": r.get("tex") or "" for r in equations or [] if r.get("value") is not None}
    info = {}
    for v in b.values:
        key = v["key"]
        if v.get("group") or not key.startswith(k):
            continue
        if key in own:
            d = {"group": head + ("Eigene Gleichungen", "Own equations")[i]}
            if own[key] and not re.search(r"(?<!\\)[%$]|[\r\n]", own[key]):
                d["eq"] = own[key]
        elif key.endswith(("-pm", "-U", "-u")):
            d = {"group": head + ("Messunsicherheit", "Measurement uncertainty")[i]}
            if key.endswith("-U"):                       # nur GUM und Fehlerfortpflanzung schreiben -U (labcalc.uncertainty)
                d["eq"] = r"U = k\,u"
        else:
            d = {"group": head + ("Weitere Werte", "Other values")[i]}
        info[key] = d
    b.describe_values(info)


def add_catalogue(b, a, s: dict, hits: list, mix: dict | None, lang: str, prefix: str = "") -> None:
    """Neue Werte eines Laufs anlegen und die bestehenden beschreiben."""
    c = _Cat(b, lang, prefix, run_name(a))
    _measurement(c, a)
    _step_values(c, a)
    _loss_levels(c, a)
    _residue(c, a)
    _isothermal(c, a)
    _composition(c, a)
    _reactions(c, a)
    _calibration(c, a)
    _deconv(c, a)
    _dsc(c, a)
    _search(c, s, hits)
    _mixture(c, mix)


# ----------------------------------------------------------------------------- Vergleich: Mittelwert ± s
def add_replicates(b, raw_vals: list, lang: str) -> None:
    """Die Zeile „Mittelwert ± s“ der Vergleichstabelle als Werte (dieselben Spalten, dieselbe Rechnung)."""
    c = _Cat(b, lang)
    cols = (("t5", "T bei 5 % Massenverlust", "T at 5 % mass loss", "°C", 1), ("loss1", "Verlust Stufe 1", "Loss step 1", "%", 2),
            ("tp1", "DTG-Spitze Stufe 1", "DTG peak step 1", "°C", 1), ("residue", "Rückstand", "Residue", "%", 2))
    for j, (key, de, en, unit, nd) in enumerate(cols):
        v = [float(r[j]) for r in raw_vals if r[j] is not None and np.isfinite(r[j])]
        if len(v) < 2:
            continue
        c.add(f"mean-{key}", f"{de}: Mittelwert", f"{en}: mean", float(np.mean(v)), nd, "wdh", S_STEP, unit=unit, sym=r"\bar x",
              eq=r"\bar x = \frac{1}{n}\sum_{i=1}^{n} x_i")
        c.add(f"sd-{key}", f"{de}: Standardabweichung", f"{en}: standard deviation", float(np.std(v, ddof=1)), nd, "wdh", S_STEP, unit=unit,
              sym="s", eq=r"s = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n} (x_i-\bar x)^2}")


# ----------------------------------------------------------------------------- Kinetik
def _method_eq(c: _Cat, m: str) -> str:
    E = r"\frac{E_\alpha}{R\,T_\alpha}"
    return {"friedman": r"\ln\Bigl(\frac{\mathrm{d}\alpha}{\mathrm{d}t}\Bigr)_\alpha = \ln[A f(\alpha)] - " + E,
            "ofw": r"E_\alpha = -\frac{R}{b}\,\frac{\mathrm{d}\ln\beta}{\mathrm{d}(1/T_\alpha)}",
            "kas": r"\ln\frac{\beta}{T_\alpha^2} = C - " + E,
            "starink": r"\ln\frac{\beta}{T_\alpha^{" + c.d("1.92") + r"}} = C - " + c.d("1.0008") + r"\," + E,
            "vyazovkin": r"E_\alpha = \arg\min_E \sum_i\sum_{j\ne i}\frac{I(E,T_{\alpha,i})\,\beta_j}{I(E,T_{\alpha,j})\,\beta_i}"}[m]


def add_kinetics(b, res: dict, lang: str) -> None:
    """Alles aus Tabelle, Legende und Ergebnisfeld der Kinetik; die Schlüssel ea-<Verfahren> bestehen schon."""
    c = _Cat(b, lang)
    iso = res.get("iso") or {}
    label = C.METHOD_LABEL
    low, high = c.d("0.1"), c.d("0.9")
    eq_mean = r"\bar E = \frac{1}{n}\sum_{" + low + r"\le\alpha\le " + high + r"} E_\alpha"
    eq_ci = r"\mathrm{CI} = t_{95\,\%}\,\operatorname{se}(E)"
    eq_r2 = r"R^2 = 1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i (y_i-\bar y)^2}"
    for m in _METHODS:
        s = (iso.get("summary") or {}).get(m)
        if s:
            c.describe(f"ea-{m}", "k-mittel", num=s["mean"], unit="kJ/mol", sym=r"\bar E", eq=eq_mean)
            c.add(f"ea-{m}-sd", f"Ea {label[m]}: Standardabweichung", f"Ea {label[m]}: standard deviation", s.get("sd"), 1, "k-mittel", S_KIN,
                  unit="kJ/mol", sym=r"s_E", eq=r"s_E = \sqrt{\frac{1}{n-1}\sum_\alpha (E_\alpha-\bar E)^2}")
            c.add(f"ea-{m}-min", f"Ea {label[m]}: Minimum", f"Ea {label[m]}: minimum", s.get("min"), 1, "k-mittel", S_KIN, unit="kJ/mol",
                  sym=r"E_{\min}", eq=r"E_{\min} = \min_\alpha E_\alpha")
            c.add(f"ea-{m}-max", f"Ea {label[m]}: Maximum", f"Ea {label[m]}: maximum", s.get("max"), 1, "k-mittel", S_KIN, unit="kJ/mol",
                  sym=r"E_{\max}", eq=r"E_{\max} = \max_\alpha E_\alpha")
        eq = _method_eq(c, m)
        for r in (iso.get("methods") or {}).get(m) or []:
            if abs(round(r["alpha"] * 10) - r["alpha"] * 10) >= 1e-6:      # die Zeilen der Tabelle: alpha in Zehnteln
                continue
            aa = int(round(r["alpha"] * 100))
            txt = c.n(r["alpha"], 1)
            c.add(f"ea-{m}-a{aa:02d}", f"Ea {label[m]} bei alpha {txt}", f"Ea {label[m]} at alpha {txt}", r.get("E"), 1, "k-alpha", S_KIN,
                  unit="kJ/mol", sym=r"E_\alpha", eq=eq)
            c.add(f"ea-{m}-a{aa:02d}-ci", f"Vertrauensbereich Ea {label[m]} bei alpha {txt}", f"Confidence interval Ea {label[m]} at alpha {txt}",
                  r.get("ci"), 1, "k-alpha", S_KIN, unit="kJ/mol", sym=r"\mathrm{CI}", eq=eq_ci)
            c.add(f"ea-{m}-a{aa:02d}-r2", f"R² {label[m]} bei alpha {txt}", f"R² {label[m]} at alpha {txt}", r.get("r2"), 4, "k-alpha", S_KIN,
                  sym="R^2", eq=eq_r2)
    kis = res.get("kissinger") or {}
    if kis.get("E"):
        eq_k = r"\ln\frac{\beta}{T_\mathrm{p}^2} = \ln\frac{A R}{E} - \frac{E}{R\,T_\mathrm{p}}"
        c.describe("ea-kissinger", "k-kis", num=kis["E"], unit="kJ/mol", sym="E", eq=eq_k)
        c.add("ea-kissinger-ci", "Vertrauensbereich Ea Kissinger", "Confidence interval Ea Kissinger", kis.get("ci"), 1, "k-kis", S_KIN,
              unit="kJ/mol", sym=r"\mathrm{CI}", eq=eq_ci)
        c.add("ea-kissinger-lna", "ln A Kissinger (A in 1/s)", "ln A Kissinger (A in 1/s)", kis.get("lnA"), 2, "k-kis", S_KIN, sym=r"\ln A",
              eq=r"\ln A = d + \ln(E/R) - \ln 60")
        c.add("ea-kissinger-r2", "R² Kissinger", "R² Kissinger", kis.get("r2"), 4, "k-kis", S_KIN, sym="R^2", eq=eq_r2)
        for i, (tp, beta) in enumerate(list(zip(kis.get("Tp") or [], kis.get("betas") or []))[:MAX_ITEMS], 1):
            rate = f"{beta:.1f}"
            rate_de = rate.replace(".", ",")
            c.add(f"kis-tp{i}", f"Tp bei {rate_de} K/min", f"Tp at {rate} K/min", tp, 1, "k-kis", S_KIN, unit="°C",
                  sym=r"T_\mathrm{p}", eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_i\,(\mathrm{d}\alpha/\mathrm{d}t)_i")
    for r in res.get("lnA") or []:
        if abs(round(r["alpha"] * 10) - r["alpha"] * 10) >= 1e-6:
            continue
        aa = int(round(r["alpha"] * 100))
        txt = c.n(r["alpha"], 1)
        c.add(f"lna-a{aa:02d}", f"ln A bei alpha {txt} (Modell {res.get('model')})", f"ln A at alpha {txt} (model {res.get('model')})", r.get("lnA"),
              2, "k-lna", S_KIN, sym=r"\ln A_\alpha", eq=r"\ln A_\alpha = \ln[A f(\alpha)] - \ln f(\alpha)")
    cr = res.get("coats_redfern") or {}
    for r in (cr.get("models") or [])[:MAX_ITEMS]:
        mm = r["model"]
        c.add(f"cr-{mm}-E", f"Coats-Redfern {mm}: Ea", f"Coats-Redfern {mm}: Ea", r.get("E"), 1, "k-cr", S_KIN, unit="kJ/mol", sym="E",
              eq=r"\ln\frac{g(\alpha)}{T^2} = \ln\frac{A R}{\beta E} - \frac{E}{R\,T}")
        c.add(f"cr-{mm}-lna", f"Coats-Redfern {mm}: ln A", f"Coats-Redfern {mm}: ln A", r.get("lnA"), 2, "k-cr", S_KIN, sym=r"\ln A",
              eq=r"\ln A = d + \ln(\beta E/R) - \ln 60")
        c.add(f"cr-{mm}-r2", f"Coats-Redfern {mm}: R²", f"Coats-Redfern {mm}: R²", r.get("r2"), 4, "k-cr", S_KIN, sym="R^2", eq=eq_r2)
    comp = res.get("compensation") or {}
    eq_comp = r"\ln A = a\,E + b"
    c.add("kcomp-a", "Kompensation: Steigung a", "Compensation: slope a", comp.get("a"), 4, "k-cr", S_KIN, unit="mol/kJ", sym="a", eq=eq_comp)
    c.add("kcomp-b", "Kompensation: Achsenabschnitt b", "Compensation: intercept b", comp.get("b"), 2, "k-cr", S_KIN, sym="b", eq=eq_comp)
    c.add("kcomp-r2", "Kompensation: R²", "Compensation: R²", comp.get("r2"), 4, "k-cr", S_KIN, sym="R^2", eq=eq_r2)
    if res.get("model"):
        c.text("kin-model", "Reaktionsmodell (Master-Plot)", "Reaction model (master plot)", res["model"], "k-master", S_KIN)
    half = c.d("0.5")
    eq_rms = (r"\mathrm{rms} = \sqrt{\overline{\Bigl(\frac{f(\alpha)}{f(" + half + r")}-\overline{\frac{y(\alpha)}{y(" + half + r")}}\Bigr)^2}},"
              r"\quad y = \frac{\mathrm{d}\alpha}{\mathrm{d}t}\,e^{E/(RT)}")
    for r in ((res.get("master") or {}).get("ranking") or [])[:MAX_ITEMS]:
        c.add(f"master-{r['model']}-rms", f"Master-Plot {r['model']}: Abweichung", f"Master plot {r['model']}: deviation", r.get("rms"), 3,
              "k-master", S_KIN, sym=r"\mathrm{rms}", eq=eq_rms)
    lt = res.get("lifetime") or {}
    if lt:
        toop = lt.get("method") == "toop"
        eq_t = (r"t_f = \frac{1}{60}\exp\Bigl[\overline{\ln\Bigl(\frac{E}{R\beta}\,p\bigl(\tfrac{E}{R T_c}\bigr)\Bigr)} + \frac{E}{R T}\Bigr]" if toop else
                r"t_f = \frac{g(\alpha_f)}{3600\,A\,e^{-E/(RT)}}")
        kelvin = c.d("273.15")
        eq_i = (r"T_\mathrm{i} = \frac{E}{R\,\bigl[\ln(60\,t_\mathrm{h}) - \overline{\ln C}\bigr]} - " + kelvin
                + r",\quad C = \frac{E}{R\beta}\,p\bigl(\tfrac{E}{R T_c}\bigr)" if toop else
                r"T_\mathrm{i} = \frac{E}{R\,\bigl[\ln A - \ln\bigl(g(\alpha_f)/(3600\,t_\mathrm{h})\bigr)\bigr]} - " + kelvin)
        c.add("life-alpha", "Lebensdauer: Versagensumsatz", "Lifetime: failure conversion", lt.get("alpha_f"), 2, "k-life", S_KIN, sym=r"\alpha_f")
        c.add("life-E", "Lebensdauer: Ea", "Lifetime: Ea", lt.get("E"), 1, "k-life", S_KIN, unit="kJ/mol", sym="E")
        for i, row in enumerate((lt.get("rows") or [])[:MAX_ITEMS], 1):
            tt = c.n(row["T"], 0)
            c.add(f"life{i}-T", f"Lebensdauer {i}: Temperatur", f"Lifetime {i}: temperature", row.get("T"), 0, "k-life", S_KIN, unit="°C", sym="T")
            c.add(f"life{i}-h", f"Lebensdauer bei {tt} °C", f"Lifetime at {tt} °C", row.get("t_h"), 1, "k-life", S_KIN, unit="h", sym="t_f", eq=eq_t)
        c.add("life-Tindex", "Temperaturindex", "Temperature index", lt.get("T_index"), 1, "k-life", S_KIN, unit="°C", sym=r"T_\mathrm{i}", eq=eq_i)
    for i, beta in enumerate((iso.get("betas") or [])[:MAX_ITEMS], 1):
        c.add(f"kin-beta{i}", f"Heizrate {i}", f"Heating rate {i}", beta, 1, "k-beta", S_KIN, unit="K/min", sym=r"\beta")
