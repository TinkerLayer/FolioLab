"""Berichtswerte des TGA-Moduls: was Abbildungen, Legenden, Tabellen und Ergebnisfelder zeigen, auch als einzelner Wert.

Die Zahlen stammen aus denselben Ergebnisobjekten wie die Abbildungen (steps.analyse, composition, deconv, dsc, search,
kinetics.run_all). Bestehende Werte behalten Schlüssel und Text und bekommen nur Gruppe, Symbol, Gleichung und die genaue
Zahl. Die Gleichungen geben wieder, was der Code rechnet.
"""
from __future__ import annotations

import math
import re

import numpy as np
from labbundle import Bundle, distinct_names, tex_escape

from . import charts as C
from . import composition as CO
from . import kinetics as KI
from . import steps as ST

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

    def g(self, v, sig: int = 4) -> str:
        """Zahl mit signifikanten Stellen (für Steigungen und Quadratsummen beliebiger Grösse)."""
        s = f"{float(v):.{sig}g}"
        if "e" in s:
            m, ex = s.split("e")
            s = f"{m}\\cdot 10^{{{int(ex)}}}"
        return s.replace(".", "{,}") if self.de else s

    def put(self, tpl: str, *nums) -> str:
        """Gleichung mit eingesetzten Zahlen: #0, #1, … stehen für (Wert, Stellen[, "p"]). Stellen: 2 feste Dezimalen,
        "g4" signifikante Stellen; "p" setzt negative Zahlen in Klammern. Fehlt eine Zahl, gibt es keine Gleichung."""
        out = []
        for spec in nums:
            v, nd = spec[0], spec[1]
            if not _ok(v):
                return ""
            s = self.g(v, int(nd[1:])) if isinstance(nd, str) else self.n(v, nd)
            out.append(f"({s})" if len(spec) > 2 and float(v) < 0 else s)
        return re.sub(r"#(\d+)", lambda m: out[int(m.group(1))], tpl)

    def info(self, gid, sym="", eq="", eqn="", kind="") -> dict:
        out = {"group": self.group(gid)}
        for name, val in (("sym", sym), ("eq", eq), ("eqn", eqn), ("kind", kind)):
            if val:
                out[name] = val
        return out

    def add(self, key, de, en, value, nd, gid, steps=None, unit="", sym="", eq="", eqn="", kind="") -> bool:
        if self.has(self.k + key):
            return False
        return self.b.add_value(self.k + key, de if self.de else en, value, nd, unit, needs=steps,
                                **self.info(gid, sym, eq, eqn, kind))

    def text(self, key, de, en, shown, gid, steps=None, eq="", eqn="", kind="") -> None:
        full = self.k + key
        if self.has(full):
            return
        self.b.add_values([(full, de if self.de else en, tex_escape(shown), str(shown))], needs={full: steps} if steps else None)
        self.b.describe_values({full: self.info(gid, "", eq, eqn, kind)})

    def describe(self, key, gid, num=None, unit="", sym="", eq="", eqn="", kind="") -> None:
        d = self.info(gid, sym, eq, eqn, kind)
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
        c.add("m0", "Einwaage", "Sample mass", o.m0, 3, "mess", unit="mg", sym="m_0", kind="measured")
    if meta.get("rate"):
        if meta.get("rate_from") == "data":              # readers.heating_rate: kein Wert im Dateikopf
            c.add("rate", "Heizrate", "Heating rate", float(meta["rate"]), 1, "mess", unit="K/min", sym=r"\beta",
                  eq=r"\beta = \operatorname{median}(\Delta T/\Delta t)", eqn=c.put(r"\beta = \operatorname{median}(\Delta T/\Delta t) = #0", (meta["rate"], 1)))
        else:
            c.add("rate", "Heizrate", "Heating rate", float(meta["rate"]), 1, "mess", unit="K/min", sym=r"\beta", kind="input")


def _crossing(side: str) -> str:
    return (r"T_\mathrm{" + side + r"} = \frac{c_\mathrm{B}-c_\mathrm{W}}{k_\mathrm{W}-k_\mathrm{B}}")


def _crossing_n(c: _Cat, x: dict, side: str, value, sym: str = "T", nd: int = 1) -> str:
    """Schnitt der Wendetangente mit der Basislinie, mit den Geraden aus steps.characterise."""
    tang, base = x.get("tangent"), x.get("base_pre" if side == "on" else "base_post")
    if not tang or not base:
        return ""
    return c.put(sym + r"_\mathrm{" + side + r"} = \frac{#0-#1}{#2-#3} = #4", (base[1], 3, "p"), (tang[1], 3, "p"), (tang[0], "g4", "p"),
                 (base[0], "g4", "p"), (value, nd))


def _terms(c: _Cat, vals, nd: int = 2, most: int = 6) -> str:
    """Summanden einer Summe; bei vielen die ersten und der letzte."""
    txt = [(f"({c.n(v, nd)})" if float(v) < 0 else c.n(v, nd)) for v in vals]
    return " + ".join(txt) if len(txt) <= most else " + ".join(txt[:most - 1]) + r" + \dots + " + txt[-1]


def _step_values(c: _Cat, a) -> None:
    st = a.steps
    if not st:
        return
    losses = [float(x["loss"]) for x in st]
    rels = [100 * float(x["loss"]) / float(x["m_start"]) for x in st if _ok(x.get("m_start")) and float(x["m_start"]) > 0]
    mg = a.run.mg()
    c.add("steps-n", "Anzahl Stufen", "Number of steps", len(st), 0, "stufen", S_STEP, sym="n", kind="count")
    c.add("steps-total", "Summe der Massenverluste", "Sum of the mass losses", float(np.sum(losses)), 2, "stufen", S_STEP, unit="%",
          sym=r"\Delta m_\mathrm{ges}", eq=r"\Delta m_\mathrm{ges} = \sum_{i=1}^{n} \Delta m_i",
          eqn=r"\Delta m_\mathrm{ges} = " + _terms(c, losses) + " = " + c.n(np.sum(losses), 2))
    c.add("steps-mean", "Mittlerer Massenverlust je Stufe", "Mean mass loss per step", float(np.mean(losses)), 2, "stufen", S_STEP,
          unit="%", sym=r"\overline{\Delta m}", eq=r"\overline{\Delta m} = \frac{1}{n}\sum_{i=1}^{n} \Delta m_i",
          eqn=c.put(r"\overline{\Delta m} = \frac{#0}{" + str(len(losses)) + "} = #1", (np.sum(losses), 2), (np.mean(losses), 2)))
    if rels:
        c.add("steps-relmean", "Mittlerer relativer Rückgang je Stufe", "Mean relative decline per step", float(np.mean(rels)), 2,
              "stufen", S_STEP, unit="%", sym=r"\overline{D}", eq=r"\overline{D} = \frac{1}{n}\sum_{i=1}^{n} D_i,\quad D_i = 100\,\frac{m_{a,i}-m_{b,i}}{m_{a,i}}",
              eqn=c.put(r"\overline{D} = \frac{#0}{" + str(len(rels)) + "} = #1", (np.sum(rels), 2), (np.mean(rels), 2)))
    for pos, x in enumerate(st, 1):
        i = x["no"]
        rate_t = r"\mathrm{d}m/\mathrm{d}t" if x.get("gain") else r"-\mathrm{d}m/\mathrm{d}t"
        rate_T = r"\mathrm{d}m/\mathrm{d}T" if x.get("gain") else r"-\mathrm{d}m/\mathrm{d}T"
        ma, mb = x.get("m_start"), x.get("m_end")
        eqn = f"\\Delta m = {c.n(ma, 3)} - {c.n(mb, 3)} = {c.n(x['loss'], 3)}" if _ok(ma) and _ok(mb) else ""
        c.describe(f"step{i}-loss", "liste", num=x["loss"], unit="%", sym=r"\Delta m", eq=r"\Delta m = m_a - m_b", eqn=eqn)
        c.describe(f"step{i}-onset", "liste", num=x.get("T_onset"), unit="°C", sym=r"T_\mathrm{on}", eq=_crossing("on"),
                   eqn=_crossing_n(c, x, "on", x.get("T_onset")))
        c.describe(f"step{i}-peak", "liste", num=x.get("T_peak"), unit="°C", sym=r"T_\mathrm{p}",
                   eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_{a\le i\le b}(" + rate_t + ")_i",
                   eqn=c.put(r"T_\mathrm{p} = T_k = #0,\quad (" + rate_t + ")_k = #1", (x.get("T_peak"), 1), (x.get("rate_peak"), 3)))
        c.describe(f"step{i}-endset", "liste", num=x.get("T_endset"), unit="°C", sym=r"T_\mathrm{end}", eq=_crossing("end"),
                   eqn=_crossing_n(c, x, "end", x.get("T_endset")))
        if pos > MAX_ITEMS:
            continue
        de, en = f"Stufe {i}", f"Step {i}"
        mg_a, mg_b = (float(mg[x["a"]]), float(mg[x["b"]])) if mg is not None else (None, None)
        c.add(f"step{i}-lossmg", f"Verlust {de} in mg", f"Loss {en.lower()} in mg", x.get("loss_mg"), 3, "liste", S_STEP, unit="mg",
              sym=r"\Delta m_\mathrm{mg}", eq=r"\Delta m_\mathrm{mg} = m_{\mathrm{mg},a} - m_{\mathrm{mg},b}",
              eqn=c.put(r"\Delta m_\mathrm{mg} = #0 - #1 = #2", (mg_a, 4), (mg_b, 4), (x.get("loss_mg"), 3)))
        if _ok(ma) and float(ma) > 0:
            rel = 100 * float(x["loss"]) / float(ma)
            c.add(f"step{i}-rel", f"Relativer Rückgang {de}", f"Relative decline {en.lower()}", rel, 2, "liste", S_STEP, unit="%",
                  sym="D", eq=r"D = 100\,\frac{m_a-m_b}{m_a}",
                  eqn=f"D = 100\\cdot\\frac{{{c.n(ma, 3)}-{c.n(mb, 3)}}}{{{c.n(ma, 3)}}} = {c.n(rel, 2)}")
        c.add(f"step{i}-mstart", f"Masse am Beginn {de}", f"Mass at start of {en.lower()}", ma, 2, "liste", S_STEP, unit="%", sym="m_a", kind="measured")
        c.add(f"step{i}-mend", f"Masse am Ende {de}", f"Mass at end of {en.lower()}", mb, 2, "liste", S_STEP, unit="%", sym="m_b", kind="measured")
        c.add(f"step{i}-Tstart", f"Beginn {de}", f"Start of {en.lower()}", x.get("T_start"), 1, "liste", S_STEP, unit="°C", sym="T_a", kind="measured")
        c.add(f"step{i}-Tend", f"Ende {de}", f"End of {en.lower()}", x.get("T_end"), 1, "liste", S_STEP, unit="°C", sym="T_b", kind="measured")
        half = float(ma) - float(x["loss"]) / 2 if _ok(ma) else None
        c.add(f"step{i}-mid", f"Mittelpunkt {de}", f"Midpoint {en.lower()}", x.get("T_mid"), 1, "liste", S_STEP, unit="°C",
              sym=r"T_\mathrm{mid}", eq=r"m(T_\mathrm{mid}) = m_a - \Delta m/2",
              eqn=c.put(r"m(T_\mathrm{mid}) = #0 - #1/2 = #2 \Rightarrow T_\mathrm{mid} = #3", (ma, 3), (x["loss"], 3, "p"), (half, 3), (x.get("T_mid"), 1)))
        if x.get("x") == "T":
            slope = (x.get("tangent") or [None])[0]
            top = (slope if x.get("gain") else -slope) if _ok(slope) else None
            c.add(f"step{i}-inflection", f"Wendepunkt {de}", f"Inflection {en.lower()}", x.get("T_inflection"), 1, "liste", S_STEP,
                  unit="°C", sym=r"T_\mathrm{w}", eq=r"T_\mathrm{w} = T_q,\quad q = \arg\max_{a\le i\le b}(" + rate_T + ")_i",
                  eqn=c.put(r"T_\mathrm{w} = T_q = #0,\quad (" + rate_T + ")_q = #1", (x.get("T_inflection"), 1), (top, "g4")))
        c.add(f"step{i}-rate", f"Maximale Rate {de}", f"Maximum rate {en.lower()}", x.get("rate_peak"), 3, "liste", S_STEP, unit="%/min",
              sym=r"r_{\max}", eq=r"r_{\max} = \max_{a\le i\le b}(" + rate_t + ")_i",
              eqn=c.put(r"r_{\max} = (" + rate_t + r")_k = #0", (x.get("rate_peak"), 3)))
        c.add(f"step{i}-rateT", f"Maximale Rate je Kelvin {de}", f"Maximum rate per kelvin {en.lower()}", x.get("rate_peak_T"), 3, "liste",
              S_STEP, unit="%/°C", sym=r"r_{T}",
              eq=r"r_{T} = (" + rate_T + r")_k,\quad k = \arg\max_{a\le i\le b}(" + rate_t + ")_i",
              eqn=c.put(r"r_{T} = (" + rate_T + r")_k = #0", (x.get("rate_peak_T"), 3)))
        t_on, t_end = C._step_x(a.run, x, "onset", "t"), C._step_x(a.run, x, "endset", "t")
        on_t = x.get("x") == "t"                         # Stufe über der Zeit: die Tangente liegt schon in t
        times = {
            "timepeak": (r"t_\mathrm{p} = t_k,\quad k = \arg\max_{a\le i\le b}(" + rate_t + ")_i",
                         c.put(r"t_\mathrm{p} = t_k = #0,\quad (" + rate_t + ")_k = #1", (x.get("t_peak"), 2), (x.get("rate_peak"), 3))),
            "timemid": (r"m(t_\mathrm{mid}) = m_a - \Delta m/2",
                        c.put(r"m(t_\mathrm{mid}) = #0 - #1/2 = #2 \Rightarrow t_\mathrm{mid} = #3", (ma, 3), (x["loss"], 3, "p"), (half, 3), (x.get("t_mid"), 2))),
            "timeonset": ((_crossing("on").replace("T_", "t_", 1), _crossing_n(c, x, "on", t_on, "t", 2)) if on_t else
                          (r"t_\mathrm{on} = t(T_\mathrm{on})", c.put(r"t_\mathrm{on} = t(#0) = #1", (x.get("T_onset"), 1), (t_on, 2)))),
            "timeendset": ((_crossing("end").replace("T_", "t_", 1), _crossing_n(c, x, "end", t_end, "t", 2)) if on_t else
                           (r"t_\mathrm{end} = t(T_\mathrm{end})", c.put(r"t_\mathrm{end} = t(#0) = #1", (x.get("T_endset"), 1), (t_end, 2)))),
        }
        for kk, lab_de, lab_en, value in (("timestart", "Beginn", "start", x.get("t_start")), ("timeend", "Ende", "end", x.get("t_end")),
                                          ("timepeak", "DTG-Spitze", "DTG peak", x.get("t_peak")), ("timemid", "Mittelpunkt", "midpoint", x.get("t_mid")),
                                          ("timeonset", "Onset", "onset", t_on),
                                          ("timeendset", "Endset", "endset", t_end)):
            eq_t, eqn_t = times.get(kk, ("", ""))
            c.add(f"step{i}-{kk}", f"{lab_de} {de} (Zeit)", f"{lab_en} {en.lower()} (time)", value, 2, "liste", S_STEP, unit="min",
                  eq=eq_t, eqn=eqn_t, kind="" if eq_t else "measured")


def _loss_levels(c: _Cat, a) -> None:
    start = ST.loss_start(a.run)
    for lv, x in (a.st.get("loss_T") or {}).items():
        if not x:
            continue
        sym = f"T_{{{lv}\\%}}"
        target = start - float(lv)
        c.describe(f"t{lv}", "verlust", num=x.get("T"), unit="°C", sym=sym, eq=f"m({sym}) = m_\\mathrm{{S}} - {lv}\\,\\%",
                   eqn=c.put(f"m({sym}) = #0 - {lv}\\,\\% = #1 \\Rightarrow {sym} = #2", (start, 2), (target, 2), (x.get("T"), 1)))
        ts = f"t_{{{lv}\\%}}"
        c.add(f"t{lv}-time", f"Zeit bei {lv} % Massenverlust", f"Time at {lv} % mass loss", x.get("t"), 2, "verlust", unit="min", sym=ts,
              eq=f"m({ts}) = m_\\mathrm{{S}} - {lv}\\,\\%",
              eqn=c.put(f"m({ts}) = #0 - {lv}\\,\\% = #1 \\Rightarrow {ts} = #2", (start, 2), (target, 2), (x.get("t"), 2)))


def _residue(c: _Cat, a) -> None:
    res = a.st.get("residue") or {}
    if res.get("end") is None:
        return
    med = r"\operatorname{median}(m_{n-2},m_{n-1},m_n)"
    m, mg = a.run.pct(), a.run.mg()
    last = [(float(v), 3) for v in m[-3:]]
    c.describe("residue", "rest", num=res["end"], unit="%", sym=r"m_\mathrm{R}", eq=r"m_\mathrm{R} = " + med,
               eqn=c.put(r"m_\mathrm{R} = \operatorname{median}(#0,\,#1,\,#2) = #3", *last, (res["end"], 2)) if len(last) == 3 else
               c.put(r"m_\mathrm{R} = #0", (res["end"], 2)))
    last_mg = [(float(v), 4) for v in mg[-3:]] if mg is not None else []
    c.add("residue-mg", "Rückstand in mg", "Residue in mg", res.get("end_mg"), 3, "rest", unit="mg", sym=r"m_{\mathrm{R,mg}}",
          eq=r"m_{\mathrm{R,mg}} = \operatorname{median}(m_{\mathrm{mg},n-2},m_{\mathrm{mg},n-1},m_{\mathrm{mg},n})",
          eqn=c.put(r"m_{\mathrm{R,mg}} = \operatorname{median}(#0,\,#1,\,#2) = #3", *last_mg, (res.get("end_mg"), 3)) if len(last_mg) == 3 else
          c.put(r"m_{\mathrm{R,mg}} = #0", (res.get("end_mg"), 3)))
    c.add("residue-T", "Temperatur am Ende", "Temperature at the end", res.get("T_end"), 1, "rest", unit="°C", sym=r"T_\mathrm{E}", kind="measured")
    at = res.get("at") or {}
    if at.get("T") is not None:
        eq = r"m(T_x) = m_k,\quad k = \min\{i : T_i \ge T_x\}"
        hit = np.nonzero(a.run.T >= at["T"])[0]          # dieselbe Stelle wie steps.residue
        T_k = float(a.run.T[hit[0]]) if len(hit) else None
        c.add("residue-at-T", "Temperatur der Ablesung", "Temperature of the reading", at.get("T"), 1, "rest", unit="°C", sym="T_x", kind="input")
        c.add("residue-at", "Rückstand bei gewählter Temperatur", "Residue at the chosen temperature", at.get("m"), 2, "rest", unit="%",
              sym="m(T_x)", eq=eq, eqn=c.put(r"m(#0) = m_k = #1,\quad T_k = #2", (at["T"], 1), (at.get("m"), 2), (T_k, 2)))
        c.add("residue-at-mg", "Rückstand bei gewählter Temperatur in mg", "Residue at the chosen temperature in mg", at.get("mg"), 3, "rest",
              unit="mg", sym=r"m_\mathrm{mg}(T_x)", eq=r"m_\mathrm{mg}(T_x) = m_{\mathrm{mg},k},\quad k = \min\{i : T_i \ge T_x\}",
              eqn=c.put(r"m_\mathrm{mg}(#0) = m_{\mathrm{mg},k} = #1,\quad T_k = #2", (at["T"], 1), (at.get("mg"), 3), (T_k, 2)))


def _isothermal(c: _Cat, a) -> None:
    if not a.run.has_T:
        return
    t, m = a.run.time(), a.run.pct()
    segs = {s["no"]: s for s in a.st.get("segments") or []}
    for i, x in enumerate((a.st.get("iso") or [])[:MAX_ITEMS], 1):
        s = segs.get(x.get("no"))
        t0, t1, m0, m1 = (float(t[s["i0"]]), float(t[s["i1"] - 1]), float(m[s["i0"]]), float(m[s["i1"] - 1])) if s else (None,) * 4
        m_h = m0 - float(x["loss_after"]) if s and _ok(x.get("loss_after")) else None    # m(t₀ + t_h), wie steps.isothermal
        c.add(f"iso{i}-T", f"Isotherm {i}: Temperatur", f"Isothermal {i}: temperature", x.get("T"), 1, "iso", unit="°C", sym="T", kind="measured")
        c.add(f"iso{i}-dur", f"Isotherm {i}: Dauer", f"Isothermal {i}: duration", x.get("duration"), 1, "iso", unit="min", sym=r"\Delta t",
              eq=r"\Delta t = t_1 - t_0", eqn=c.put(r"\Delta t = #0 - #1 = #2", (t1, 2), (t0, 2), (x.get("duration"), 1)))
        c.add(f"iso{i}-loss", f"Isotherm {i}: Verlust", f"Isothermal {i}: loss", x.get("loss"), 2, "iso", unit="%", sym=r"\Delta m",
              eq=r"\Delta m = m(t_0) - m(t_1)", eqn=c.put(r"\Delta m = #0 - #1 = #2", (m0, 3), (m1, 3), (x.get("loss"), 2)))
        c.add(f"iso{i}-lossafter", f"Isotherm {i}: Verlust nach Haltezeit", f"Isothermal {i}: loss after hold", x.get("loss_after"), 2, "iso",
              unit="%", sym=r"\Delta m_h", eq=r"\Delta m_h = m(t_0) - m(t_0+t_h)",
              eqn=c.put(r"\Delta m_h = #0 - m(#1 + #2) = #0 - #3 = #4", (m0, 3), (t0, 2), (x.get("after"), 1), (m_h, 3), (x.get("loss_after"), 2)))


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
    rows = comp.get("rows") or []
    ref = a.run.ref_mass()
    start = (read.get("S") or {}).get("pct")
    base = start / 100.0 * ref if d7582 and ref and _ok(start) else ref       # wie composition.compose
    moist = rows[0].get("pct") if d7582 and rows else None
    for i, r in enumerate(rows, 1):
        eq, eqn = _comp_eq(c, r, read)
        c.describe(f"comp{i}", "comp", num=r.get("pct"), unit="%", sym="w", eq=eq, eqn=eqn)
        if i > MAX_ITEMS:
            continue
        name = _plain(r.get("name"))
        c.add(f"comp{i}-mg", f"{name} in mg", f"{name} in mg", r.get("mg"), 3, "comp", S_COMP, unit="mg", sym=r"m_w",
              eq=(r"m_w = w\,m_{\mathrm{S,mg}}/100" if d7582 else r"m_w = w\,m_\mathrm{ref}/100"),
              eqn=c.put(r"m_w = #0\cdot #1/100 = #2", (r.get("pct"), 2, "p"), (base, 4), (r.get("mg"), 3)))
        c.add(f"comp{i}-dry", f"{name}, wasserfrei", f"{name}, moisture-free", r.get("dry"), 2, "comp", S_COMP, unit="%", sym=r"w_\mathrm{d}",
              eq=r"w_\mathrm{d} = 100\,w/(100-w_\mathrm{H_2O})",
              eqn=c.put(r"w_\mathrm{d} = 100\cdot #0/(100-#1) = #2", (r.get("pct"), 2, "p"), (moist, 2, "p"), (r.get("dry"), 2)))


def _theory_n(c: _Cat, key, value) -> str:
    """Theoretischer Verlust mit den Molmassen aus composition (Gase und Ausgangsstoff der Zersetzung)."""
    spec = next((x for x in CO.REACTIONS if x[0] == key), None)
    if spec is None or not _ok(value):
        return ""
    gases = " + ".join(f"{c.g(k, 3)}\\cdot {c.n(CO.formula_mass(g), 3)}" for k, g in spec[3])
    return r"L_\mathrm{th} = 100\cdot\frac{" + gases + "}{" + c.n(CO.formula_mass(spec[2]), 3) + "} = " + c.n(value, 3)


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
              sym=r"L_\mathrm{th}", eq=eq_th, eqn=_theory_n(c, r.get("key"), r.get("theory")))


def _calibration(c: _Cat, a) -> None:
    rows = (a.calib or {}).get("rows") or []
    eq_th = r"L_\mathrm{th} = 100\,\frac{\sum_g \nu_g M_g}{M}"
    for i, r in enumerate(rows[:MAX_ITEMS], 1):
        gas = _plain(r.get("gas"))
        key = CO.OXALATE[i - 1][1] if i <= len(CO.OXALATE) else None          # check_oxalate: Zeilen in dieser Reihenfolge
        st = next((s for s in a.steps if s.get("loss") == r.get("measured") and s.get("T_peak") == r.get("T_peak")), None) or {}
        c.add(f"cal{i}-theory", f"{gas}: theoretisch", f"{gas}: theory", r.get("theory"), 2, "cal", unit="%", sym=r"L_\mathrm{th}", eq=eq_th,
              eqn=_theory_n(c, key, r.get("theory")))
        c.add(f"cal{i}-measured", f"{gas}: gemessen", f"{gas}: measured", r.get("measured"), 2, "cal", unit="%", sym=r"L_\mathrm{m}",
              eq=r"L_\mathrm{m} = m_a - m_b",
              eqn=c.put(r"L_\mathrm{m} = #0 - #1 = #2", (st.get("m_start"), 3), (st.get("m_end"), 3), (r.get("measured"), 3)))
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
    c.add("dc-r2", "Trennung: R²", "Separation: R²", dc.get("r2"), 4, "trennung", S_DC, sym="R^2", eq=_R2,
          eqn=c.put(r"R^2 = 1 - \frac{#0}{#1} = #2", (dc.get("ss_res"), "g4"), (dc.get("ss_tot"), "g4"), (dc.get("r2"), 4)))
    lo, hi = (dc.get("range") or [None, None])[:2]
    c.add("dc-total", "Fläche der DTG im Bereich", "Area of the DTG in the range", dc.get("total"), 2, "trennung", S_DC, unit="%",
          sym=r"F_\mathrm{ges}", eq=r"F_\mathrm{ges} = \int \mathrm{DTG}\,\mathrm{d}T",
          eqn=c.put(r"F_\mathrm{ges} = \int_{#0}^{#1} \mathrm{DTG}\,\mathrm{d}T = #2", (lo, 1), (hi, 1), (dc.get("total"), 2)))
    model = (r"y(T) = \frac{F}{N}\exp\Bigl[-\ln 2\,\Bigl(\frac{\ln(1+2a(T-T_0)/w)}{a}\Bigr)^2\Bigr],\quad a = \ln(h_\mathrm{r}/h_\mathrm{l}),"
             r"\quad w = \frac{2a\,h_\mathrm{r}}{e^{a}-1},\quad N = \frac{w}{2}\sqrt{\frac{\pi}{\ln 2}}\,e^{a^2/(4\ln 2)}")
    syms = (("x0", "T_0", 1), ("area", "F", 2), ("hwl", r"h_\mathrm{l}", 1), ("hwr", r"h_\mathrm{r}", 1))

    def fitted(p: dict, own: str) -> str:
        """Anpassung: die drei übrigen Parameter der Spitze und der abgelesene."""
        rest = [(f, s, nd) for f, s, nd in syms if f != own]
        me = next(x for x in syms if x[0] == own)
        tpl = r"\mathrm{Fit}\,(R^2 = #0):\quad " + r",\,".join(f"{s} = #{j}" for j, (_f, s, _n) in enumerate(rest, 1))
        return c.put(tpl + r" \Rightarrow " + me[1] + " = #4", (dc.get("r2"), 4), *[(p.get(f), nd) for f, _s, nd in rest], (p.get(own), me[2]))

    for i, p in enumerate((dc.get("peaks") or [])[:MAX_ITEMS], 1):
        name = _plain(p.get("name"))
        c.add(f"dc{i}-x0", f"{name}: Lage", f"{name}: position", p.get("x0"), 1, "trennung", S_DC, unit="°C", sym="T_0", eq=model,
              eqn=fitted(p, "x0"))
        c.add(f"dc{i}-area", f"{name}: Fläche", f"{name}: area", p.get("area"), 2, "trennung", S_DC, unit="%", sym="F", eq=model,
              eqn=fitted(p, "area"))
        c.add(f"dc{i}-hwl", f"{name}: Halbwertsbreite links", f"{name}: left half width", p.get("hwl"), 1, "trennung", S_DC, unit="K",
              sym=r"h_\mathrm{l}", eq=model, eqn=fitted(p, "hwl"))
        c.add(f"dc{i}-hwr", f"{name}: Halbwertsbreite rechts", f"{name}: right half width", p.get("hwr"), 1, "trennung", S_DC, unit="K",
              sym=r"h_\mathrm{r}", eq=model, eqn=fitted(p, "hwr"))


def _dsc(c: _Cat, a) -> None:
    d = a.dsc or {}
    unit = _HF_UNIT.get(d.get("unit"), "")
    integral = r"\int(\Phi-\Phi_\mathrm{b})\,\mathrm{d}t"
    per_mass = d.get("unit") == "mW"
    m0 = d.get("m0")
    rate = d.get("rate")
    beta_s = float(rate) / 60.0 if _ok(rate) and float(rate) else None
    for i, p in enumerate([p for p in d.get("peaks") or [] if "error" not in p], 1):
        c.describe(f"dsc{i}-tp", "dsc", num=p.get("T_peak"), unit="°C", sym=r"T_\mathrm{p}",
                   eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_i|\Phi_i-\Phi_{\mathrm{b},i}|",
                   eqn=c.put(r"T_\mathrm{p} = T_k = #0,\quad |\Phi_k-\Phi_{\mathrm{b},k}| = #1", (p.get("T_peak"), 1), (p.get("height"), "g4")))
        body = (r"\frac{1}{m_0}\left|" + integral + r"\right|") if per_mass else (r"\left|" + integral + r"\right|")
        sign = "" if p.get("kind") == "endo" else "-"
        area_n = c.put(r"\frac{#0}{#1}", (p.get("area"), "g5"), (m0, 3)) if per_mass else c.put("#0", (p.get("area"), "g5"))
        if p.get("dH") is not None:
            c.describe(f"dsc{i}-dh", "dsc", num=p.get("dH_signed"), unit="J/g", sym=r"\Delta h", eq=r"\Delta h = " + sign + body,
                       eqn=(r"\Delta h = " + sign + area_n + " = " + c.n(p["dH_signed"], 2)) if area_n else "")
        if i > MAX_ITEMS:
            continue
        tag = f"Peak {i}"
        eq_tan = r"T = T_j - \frac{d_j}{(\mathrm{d}d/\mathrm{d}T)_j},\quad d = \Phi-\Phi_\mathrm{b}"

        def tan_n(side: str) -> str:
            j = p.get(side + "_tan") or [None, None, None]
            return c.put(r"T = #0 - \frac{#1}{#2} = #3", (j[0], 2), (j[1], "g4", "p"), (j[2], "g4", "p"), (p.get(side), 1))

        c.add(f"dsc{i}-onset", f"DSC {tag}: Onset", f"DSC {tag}: onset", p.get("T_onset"), 1, "dsc", S_DSC, unit="°C", sym=r"T_\mathrm{on}",
              eq=eq_tan, eqn=tan_n("T_onset"))
        c.add(f"dsc{i}-endset", f"DSC {tag}: Endset", f"DSC {tag}: endset", p.get("T_endset"), 1, "dsc", S_DSC, unit="°C", sym=r"T_\mathrm{end}",
              eq=eq_tan, eqn=tan_n("T_endset"))
        c.add(f"dsc{i}-lo", f"DSC {tag}: Beginn des Bereichs", f"DSC {tag}: start of the range", p.get("lo"), 1, "dsc", S_DSC, unit="°C", kind="input")
        c.add(f"dsc{i}-hi", f"DSC {tag}: Ende des Bereichs", f"DSC {tag}: end of the range", p.get("hi"), 1, "dsc", S_DSC, unit="°C", kind="input")
        c.add(f"dsc{i}-area", f"DSC {tag}: Fläche", f"DSC {tag}: area", p.get("area"), 2, "dsc", S_DSC, unit=str(p.get("area_unit") or ""),
              sym="Q", eq=r"Q = \left|" + integral + r"\right|",
              eqn=c.put(r"Q = \left|" + integral + r"\right| = #0,\quad T = #1\ldots #2", (p.get("area"), 2), (p.get("lo"), 1), (p.get("hi"), 1)))
        c.add(f"dsc{i}-height", f"DSC {tag}: Höhe", f"DSC {tag}: height", p.get("height"), 3, "dsc", S_DSC, unit=unit, sym="H",
              eq=r"H = \max_i|\Phi_i-\Phi_{\mathrm{b},i}|",
              eqn=c.put(r"H = |\Phi_k-\Phi_{\mathrm{b},k}| = #0,\quad T_k = #1", (p.get("height"), 3), (p.get("T_peak"), 1)))
        c.add(f"dsc{i}-dhabs", f"DSC {tag}: Enthalpie (Betrag)", f"DSC {tag}: enthalpy (magnitude)", p.get("dH"), 2, "dsc", S_DSC, unit="J/g",
              sym=r"|\Delta h|", eq=r"|\Delta h| = " + body,
              eqn=(r"|\Delta h| = " + area_n + " = " + c.n(p["dH"], 2)) if area_n and p.get("dH") is not None else "")
    beta = r"\beta"
    for i, g in enumerate([g for g in d.get("tg") or [] if "error" not in g], 1):
        ln = g.get("lines") or {}
        Tg = g.get("Tg_mid")
        f1 = ln["a1"] * Tg + ln["b1"] if ln and _ok(Tg) else None
        f2 = ln["a2"] * Tg + ln["b2"] if ln and _ok(Tg) else None
        c.describe(f"tg{i}", "glas", num=Tg, unit="°C", sym=r"T_\mathrm{g}",
                   eq=r"\Phi(T_\mathrm{g}) = \tfrac12\bigl[f_1(T_\mathrm{g})+f_2(T_\mathrm{g})\bigr]",
                   eqn=c.put(r"\Phi(#0) = \tfrac12\bigl[#1 + #2\bigr] = #3", (Tg, 1), (f1, "g5", "p"), (f2, "g5", "p"),
                             ((f1 + f2) / 2 if f1 is not None else None, "g5")))
        if i > MAX_ITEMS:
            continue
        tag = f"Tg {i}"

        def cross_n(sym: str, side: str, value) -> str:
            return c.put(sym + r" = \frac{#0-#1}{#2-#3} = #4", (ln.get("cW"), "g5", "p"), (ln.get("b" + side), "g5", "p"),
                         (ln.get("a" + side), "g4", "p"), (ln.get("kW"), "g4", "p"), (value, 1))

        c.add(f"tg{i}-onset", f"{tag}: Onset", f"{tag}: onset", g.get("T_onset"), 1, "glas", S_DSC, unit="°C", sym=r"T_\mathrm{g,on}",
              eq=r"T_\mathrm{g,on} = \frac{c_\mathrm{W}-b_1}{a_1-k_\mathrm{W}}", eqn=cross_n(r"T_\mathrm{g,on}", "1", g.get("T_onset")))
        c.add(f"tg{i}-endset", f"{tag}: Endset", f"{tag}: endset", g.get("T_endset"), 1, "glas", S_DSC, unit="°C", sym=r"T_\mathrm{g,end}",
              eq=r"T_\mathrm{g,end} = \frac{c_\mathrm{W}-b_2}{a_2-k_\mathrm{W}}", eqn=cross_n(r"T_\mathrm{g,end}", "2", g.get("T_endset")))
        c.add(f"tg{i}-step", f"{tag}: Stufenhöhe", f"{tag}: step height", g.get("step"), 3, "glas", S_DSC, unit=str(g.get("step_unit") or ""),
              sym=r"\Delta\Phi", eq=r"\Delta\Phi = \bigl|f_2(T_\mathrm{g})-f_1(T_\mathrm{g})\bigr|",
              eqn=c.put(r"\Delta\Phi = \bigl|#0 - #1\bigr| = #2", (f2, "g5", "p"), (f1, "g5", "p"), (g.get("step"), 3)))
        eq_cp = (r"\Delta c_p = \frac{\Delta\Phi}{m_0\," + beta + "}") if per_mass else (r"\Delta c_p = \frac{\Delta\Phi}{" + beta + "}")
        eqn_cp = (c.put(r"\Delta c_p = \frac{#0}{#1\cdot #2} = #3", (g.get("step"), "g4"), (m0, 3), (beta_s, "g4"), (g.get("dcp"), 3)) if per_mass else
                  c.put(r"\Delta c_p = \frac{#0}{#1} = #2", (g.get("step"), "g4"), (beta_s, "g4"), (g.get("dcp"), 3)))
        c.add(f"tg{i}-dcp", f"{tag}: Delta cp", f"{tag}: delta cp", g.get("dcp"), 3, "glas", S_DSC, unit="J/(g·K)", sym=r"\Delta c_p", eq=eq_cp, eqn=eqn_cp)


# ----------------------------------------------------------------------------- Suche, Mischung
def _hqi_parts(c: _Cat, s: dict, h: dict) -> tuple[str, str]:
    """Trefferwert, wie search.search ihn gebildet hat: (Gleichung, Gleichung mit Zahlen). Die Prüfung am gespeicherten
    Treffer zeigt, ob der Abzug für eine andere Atmosphäre dabei war. Passt keine Form, bleibt die Gleichung weg."""
    mode = (s or {}).get("mode") or "both"
    try:
        w = float(s.get("w_curve", 0.6) if s.get("w_curve") is not None else 0.6)
    except (TypeError, ValueError, AttributeError):
        w = 0.6
    C_, S_, hqi = h.get("curve"), h.get("step"), h.get("hqi")
    if not (_ok(C_) and _ok(S_) and _ok(hqi)):
        return "", ""
    if mode == "curve":
        base, body, nums = float(C_), "C", c.n(C_, 2)
    elif mode == "steps":
        base, body, nums = float(S_), "S", c.n(S_, 2)
    else:
        base = w * float(C_) + (1 - w) * float(S_)
        body = f"{c.n(w, 2)}\\,C + {c.n(1 - w, 2)}\\,S"
        nums = f"{c.n(w, 2)}\\cdot {c.n(C_, 2)} + {c.n(1 - w, 2)}\\cdot {c.n(S_, 2)}"
    end = " = " + c.n(hqi, 2)
    if abs(base - float(hqi)) <= 0.03:
        return r"\mathrm{HQI} = " + body, r"\mathrm{HQI} = " + nums + end
    if abs(0.85 * base - float(hqi)) <= 0.03:
        f = c.d("0.85")
        return r"\mathrm{HQI} = " + f + r"\,(" + body + ")", r"\mathrm{HQI} = " + f + r"\cdot(" + nums + ")" + end
    return "", ""


def _hqi_eq(c: _Cat, s: dict, h: dict) -> str:
    return _hqi_parts(c, s, h)[0]


def _search(c: _Cat, s: dict, hits: list, page: bool = False) -> None:
    """page: alle Treffer der Liste auf der Seite, auch die nach dem zehnten; sonst die Zeilen der Treffertabelle im Bericht."""
    if not hits:
        return
    eq_c = r"C = 100\,\max\bigl(0,\,\max_s\cos\theta_s\sqrt{c_s}\bigr)"
    eq_s = r"S = 100\exp\bigl(-\tfrac12\,\overline{\min(9,\chi_k^2)}\bigr)"
    eq_v = r"c_s = \frac{\sum_{i\in W}\max(G_{s,i},0)}{\sum_i\max(G_i,0)}"
    eq_shift = r"s = \arg\max_s\,\cos\theta_s\sqrt{c_s}"
    word = r"\mathrm{Rang}" if c.de else r"\mathrm{rank}"
    eq_hit = word + r"\,i:\quad \mathrm{HQI}_{(1)} \ge \mathrm{HQI}_{(2)} \ge \ldots"

    def hit_n(i: int, h: dict) -> str:
        return c.put(word + r"\," + str(i) + r":\quad \mathrm{HQI} = #0", (h.get("hqi"), 2))

    if not page:
        c.describe("hit1", "suche", eq=eq_hit, eqn=hit_n(1, hits[0]))
        q, qn = _hqi_parts(c, s, hits[0])
        c.describe("hqi1", "suche", num=hits[0].get("hqi"), sym=r"\mathrm{HQI}", eq=q, eqn=qn)
    for i, h in enumerate(hits if page else hits[:10], 1):          # die Zeilen der Treffertabelle
        if i > 1 or page:
            c.text(f"hit{i}", f"Treffer {i}", f"Hit {i}", h.get("name", ""), "suche", S_SEARCH, eq=eq_hit, eqn=hit_n(i, h))
            q, qn = _hqi_parts(c, s, h)
            c.add(f"hqi{i}", f"Trefferwert {i}", f"Hit score {i}", h.get("hqi"), 1, "suche", S_SEARCH, sym=r"\mathrm{HQI}", eq=q, eqn=qn)
        cov = h.get("coverage")
        c.add(f"hit{i}-curve", f"Treffer {i}: Kurvenwert", f"Hit {i}: curve score", h.get("curve"), 1, "suche", S_SEARCH, sym="C", eq=eq_c,
              eqn=c.put(r"C = 100\,\cos\theta_s\sqrt{c_s} = #0,\quad s = #1,\quad c_s = #2", (h.get("curve"), 2), (h.get("shift"), 0), (cov, 4)))
        chi = h.get("chi2")
        c.add(f"hit{i}-steps", f"Treffer {i}: Stufenwert", f"Hit {i}: step score", h.get("step"), 1, "suche", S_SEARCH, sym="S", eq=eq_s,
              eqn=(c.put(r"S = 100\exp\bigl(-\tfrac12\cdot #0\bigr) = #1", (chi, "g4"), (h.get("step"), 2)) if _ok(chi) else
                   c.put(r"S = #0", (h.get("step"), 2))))
        if _ok(cov):
            c.add(f"hit{i}-cov", f"Treffer {i}: Abdeckung", f"Hit {i}: coverage", 100 * float(cov), 1, "suche", S_SEARCH, unit="%",
                  sym="c", eq=r"c = 100\,c_s,\quad " + eq_v, eqn=c.put(r"c = 100\cdot #0 = #1", (cov, 4), (100 * float(cov), 1)))
        c.add(f"hit{i}-shift", f"Treffer {i}: Verschiebung", f"Hit {i}: shift", h.get("shift"), 0, "suche", S_SEARCH, unit="K", sym="s",
              eq=eq_shift, eqn=c.put(r"s = \arg\max_s\,\cos\theta_s\sqrt{c_s} = #0", (h.get("shift"), 0)))


def _mixture(c: _Cat, mix: dict | None) -> None:
    if not mix:
        return
    comps = mix.get("components") or []
    c.add("mix-hqi", "Anpassung der Mischung", "Fit of the mixture", mix.get("hqi"), 1, "mischung", S_MIX, sym=r"\mathrm{HQI}",
          eq=r"\mathrm{HQI} = 100\,\Bigl(1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i y_i^2}\Bigr)",
          eqn=(c.put(r"\mathrm{HQI} = 100\,\Bigl(1 - \frac{#0}{#1}\Bigr) = #2", (mix.get("ss_res"), "g4"), (mix.get("ss_tot"), "g4"), (mix.get("hqi"), 2))
               or c.put(r"\mathrm{HQI} = #0", (mix.get("hqi"), 2))))
    fracs = [float(x["frac"]) for x in comps if _ok(x.get("frac"))]
    for i, x in enumerate(comps[:MAX_ITEMS], 1):
        if not _ok(x.get("frac")):
            continue
        name = _plain(x.get("name"))
        c.add(f"mix{i}", f"Massenanteil {name}", f"Mass fraction {name}", 100 * float(x["frac"]), 1, "mischung", S_MIX, unit="%", sym="w_j",
              eq=r"y = \sum_j w_j\,G_j,\quad w_j \ge 0",
              eqn=c.put(r"w_j = #0 \Rightarrow 100\,w_j = #1", (x["frac"], 4), (100 * float(x["frac"]), 1)))
        c.add(f"mix{i}-shift", f"Verschiebung {name}", f"Shift {name}", x.get("shift"), 0, "mischung", S_MIX, unit="K", sym="s_j",
              eq=r"s_j = \arg\max_s\,\cos\theta_s\sqrt{c_s}", eqn=c.put(r"s_j = \arg\max_s\,\cos\theta_s\sqrt{c_s} = #0", (x.get("shift"), 0)))
    if mix.get("sum") is not None:
        c.add("mix-sum", "Summe der Anteile", "Sum of fractions", 100 * float(mix["sum"]), 1, "mischung", S_MIX, unit="%", sym=r"\sum w",
              eq=r"\sum w = 100\sum_j w_j",
              eqn=r"\sum w = 100\cdot(" + _terms(c, fracs, 4) + ") = " + c.n(100 * float(mix["sum"]), 1))
    if (mix.get("inert") or 0) > 0.005:                  # wie Tabelle und Legende
        c.add("mix-inert", "Anteil ohne Massenverlust", "Fraction without mass loss", 100 * float(mix["inert"]), 1, "mischung", S_MIX, unit="%",
              sym=r"w_\mathrm{inert}", eq=r"w_\mathrm{inert} = 100\,\max\bigl(0,\,1-\sum_j w_j\bigr)",
              eqn=c.put(r"w_\mathrm{inert} = 100\,\max\bigl(0,\,1-#0\bigr) = #1", (mix.get("sum"), 4), (100 * float(mix["inert"]), 1)))
    if mix.get("residue_pred") is not None and comps and all(x.get("residue") is not None for x in comps):
        parts = [f"{c.n(x['frac'], 4)}\\cdot {c.n(x['residue'], 2)}" for x in comps[:5]]
        if len(comps) > 5:
            parts.append(r"\dots")
        c.add("mix-residue", "Rückstand aus den Referenzen", "Residue from the references", mix["residue_pred"], 1, "mischung", S_MIX, unit="%",
              sym=r"m_\mathrm{R}", eq=r"m_\mathrm{R} = \sum_j w_j R_j + 100\,w_\mathrm{inert}",
              eqn=r"m_\mathrm{R} = " + " + ".join(parts) + c.put(r" + 100\cdot #0 = #1", (mix.get("inert") or 0.0, 4), (mix["residue_pred"], 1)))


def run_name(a) -> str:
    """Name des Laufs in den Wertegruppen eines Vergleichs."""
    return getattr(a, "value_run", None) or " ".join(str(a.name).split())


def name_runs(analyses) -> None:
    """Gleich benannte Läufe eines Vergleichs bekommen ihre Nummer, damit ihre Gruppen getrennt bleiben."""
    for a, n in zip(analyses, distinct_names([a.name for a in analyses])):
        a.value_run = n


def _own_eqn(row: dict, names: dict, lang: str) -> str:
    """Eigene Gleichung mit den Zahlen der Variablen und früherer Gleichungen, am Ende das Ergebnis."""
    from labcalc import formulas as F
    from labcalc import render as R
    try:
        node = F.E.parse(row["expr"], F.E.Ctx().callables() | {"m", "dtg", "loss"})
        subs = {}
        for n in R.names_in(node):
            if n in names:
                v = float(names[n])
                subs[n] = (R.num_tex(v, lang, 5), R.num_html(v, lang, 5), R.P_ATOM if v >= 0 else R.P_NEG)
        return f"{R.sym_tex(row['sym'])} = {R.to_tex(node, subs, lang)} = {R.num_tex(row['value'], lang, row.get('digits') or 4)}"
    except (F.E.CalcError, SyntaxError, ValueError, TypeError):
        return ""


def describe_unc(b, results: list, lang: str, prefix: str = "") -> None:
    """Rechenweg der Messunsicherheit (Schlüssel wie labcalc.uncertainty.to_report: <Name>-pm, -U, -u)."""
    from labcalc import uncertainty as UN
    c = _Cat(b, lang)
    loc = (lambda t: t.replace(".", "{,}")) if c.de else (lambda t: t)
    info = {}
    for r in results or []:
        if not r or r.get("error") or r.get("value") is None:
            continue
        key = re.sub(r"[^A-Za-z0-9-]", "-", f"{prefix}{r.get('name') or 'y'}").strip("-") or "y"
        m = r.get("method")
        u = r.get("u")
        if m in ("gum", "gauss"):
            ys, us, _ = UN.round_pm(r["value"], r["U"])
            info[f"{key}-pm"] = {"eq": r"Y = y \pm U,\quad U = k\,u",
                                 "eqn": c.put(r"Y = " + loc(ys) + r" \pm #0\cdot #1 = " + loc(ys) + r" \pm " + loc(us), (r.get("k"), "g4"), (u, "g4"))}
            info[f"{key}-U"] = {"eq": r"U = k\,u", "eqn": c.put(r"U = #0\cdot #1 = " + loc(us), (r.get("k"), "g4"), (u, "g4"))}
        else:
            Um = max(r.get("U_minus") or 0, r.get("U_plus") or 0)
            ys, _, d = UN.round_pm(r["value"], Um or 1e-12)
            dm = max(d, 0)
            shown = loc(ys) + r"\;[" + loc(f"{r['lo']:.{dm}f}") + r";\," + loc(f"{r['hi']:.{dm}f}") + "]"
            if m == "mc":
                p = 100 * float(r.get("p") or UN.P_DEFAULT)
                info[f"{key}-pm"] = {"eq": r"Y = \bar y\;[y_\mathrm{lo};\,y_\mathrm{hi}],\quad P(y_\mathrm{lo} \le Y \le y_\mathrm{hi}) = p",
                                     "eqn": f"Y = {shown},\\quad p = {c.n(p, 0)}\\,\\%,\\quad M = {int(r.get('M') or 0)}"}
            else:
                info[f"{key}-pm"] = {"eq": r"Y = y\;[\min_{x_i\pm a_i} f;\,\max_{x_i\pm a_i} f]",
                                     "eqn": f"Y = {shown}"}
        if u is not None:
            end = loc(UN.round_pm(r["value"], u)[1])
            if m == "mc":
                info[f"{key}-u"] = {"eq": r"u = s(y^{(r)}) = \sqrt{\frac{1}{M-1}\sum_r (y^{(r)}-\bar y)^2}",
                                    "eqn": f"u = s(y^{{(r)}}),\\quad M = {int(r.get('M') or 0)} \\Rightarrow u = {end}"}
            elif "ws_corr" in (r.get("notes") or []) or r.get("corr") is not None:
                info[f"{key}-u"] = {"eq": r"u = \sqrt{\sum_i\sum_j c_i u_i\,r_{ij}\,c_j u_j}", "eqn": f"u = {end}"}
            else:
                cu = [float(x["cu"]) for x in r.get("budget") or [] if not x.get("exact") and _ok(x.get("cu")) and float(x["cu"]) > 0]
                if len(cu) <= 6:
                    inner = " + ".join(f"{c.g(v, 3)}^2" for v in cu)
                else:
                    inner = c.g(sum(v * v for v in cu), 4)
                info[f"{key}-u"] = {"eq": r"u = \sqrt{\sum_i (c_i\,u_i)^2}",
                                    "eqn": (r"u = \sqrt{" + inner + "} = " + end) if cu else f"u = {end}"}
    b.describe_values(info)


def describe_rest(b, lang: str, prefix: str = "", name: str = "", equations=(), variables=None) -> None:
    """Gruppe für die Werte, die andere Teile schreiben: eigene Gleichungen (mit ihrer Formel) und Messunsicherheit."""
    from labcalc import formulas as F
    k = (prefix + "-") if prefix else ""
    head = f"{name}: " if prefix else ""
    i = 0 if lang == "de" else 1
    own, own_n = {}, {}
    names = {n: (v.get("value") if isinstance(v, dict) else v) for n, v in (variables or {}).items()}
    names = {n: v for n, v in names.items() if _ok(v)}
    for r in equations or []:
        if r.get("value") is None:
            continue
        key = f"{k}eq-{F._key(r['sym'])}"
        own[key] = r.get("tex") or ""
        own_n[key] = _own_eqn(r, names, lang)
        names[r["sym"]] = r["value"]                     # spätere Gleichungen dürfen frühere verwenden
        if isinstance(r.get("unc"), dict):
            describe_unc(b, [dict(r["unc"], name=key)], lang)
    info = {}
    for v in b.values:
        key = v["key"]
        if v.get("group") or not key.startswith(k):
            continue
        if key in own:
            d = {"group": head + ("Eigene Gleichungen", "Own equations")[i]}
            if own[key] and not re.search(r"(?<!\\)[%$]|[\r\n]", own[key]):
                d["eq"] = own[key]
                if own_n[key] and not re.search(r"(?<!\\)[%$]|[\r\n]", own_n[key]):
                    d["eqn"] = own_n[key]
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
        mean, sd = float(np.mean(v)), float(np.std(v, ddof=1))
        c.add(f"mean-{key}", f"{de}: Mittelwert", f"{en}: mean", mean, nd, "wdh", S_STEP, unit=unit, sym=r"\bar x",
              eq=r"\bar x = \frac{1}{n}\sum_{i=1}^{n} x_i",
              eqn=r"\bar x = \frac{" + _terms(c, v, nd + 1) + "}{" + str(len(v)) + "} = " + c.n(mean, nd))
        c.add(f"sd-{key}", f"{de}: Standardabweichung", f"{en}: standard deviation", sd, nd, "wdh", S_STEP, unit=unit,
              sym="s", eq=r"s = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n} (x_i-\bar x)^2}",
              eqn=c.put(r"s = \sqrt{\frac{#0}{" + str(len(v) - 1) + "}} = #1", (sum((x - mean) ** 2 for x in v), "g4"), (sd, nd)))


# ----------------------------------------------------------------------------- Kinetik
def _method_eq(c: _Cat, m: str) -> str:
    E = r"\frac{E_\alpha}{R\,T_\alpha}"
    return {"friedman": r"\ln\Bigl(\frac{\mathrm{d}\alpha}{\mathrm{d}t}\Bigr)_\alpha = \ln[A f(\alpha)] - " + E,
            "ofw": r"E_\alpha = -\frac{R}{b}\,\frac{\mathrm{d}\ln\beta}{\mathrm{d}(1/T_\alpha)}",
            "kas": r"\ln\frac{\beta}{T_\alpha^2} = C - " + E,
            "starink": r"\ln\frac{\beta}{T_\alpha^{" + c.d("1.92") + r"}} = C - " + c.d("1.0008") + r"\," + E,
            "vyazovkin": r"E_\alpha = \arg\min_E \sum_i\sum_{j\ne i}\frac{I(E,T_{\alpha,i})\,\beta_j}{I(E,T_{\alpha,j})\,\beta_i}"}[m]


def _r2_n(c: _Cat, r: dict) -> str:
    return c.put(r"R^2 = 1 - \frac{#0}{#1} = #2", (r.get("ss_res"), "g4"), (r.get("ss_tot"), "g4"), (r.get("r2"), 4))


def _line_n(c: _Cat, n, k, d, tail: str, *more) -> str:
    """Regression: Punktzahl, Steigung k und Achsenabschnitt d, dann die Formel des Ergebnisses (tail, ab #2)."""
    return c.put(r"n = " + str(n) + r",\quad k = #0,\quad d = #1 \Rightarrow " + tail, (k, "g5"), (d, "g5"), *more)


def _alpha_n(c: _Cat, m: str, r: dict) -> str:
    """Eₐ bei einem Umsatz aus den Zahlen der Regression (kinetics.isoconversional)."""
    if m == "vyazovkin":
        T = [float(t) for t in r.get("T") or [] if _ok(t)]
        if not T:
            return ""
        return c.put(r"n = " + str(len(T)) + r",\quad T_\alpha = #0\ldots #1\,\mathrm{K} \Rightarrow E_\alpha = \arg\min_E\Phi(E) = #2",
                     (min(T), 1), (max(T), 1), (r.get("E"), 1))
    k, d = r.get("slope"), r.get("intercept")
    gas = (KI.R, 3)
    if m == "ofw":
        return _line_n(c, r.get("n"), k, d, r"E_\alpha = -\frac{#2\cdot #3}{#4\cdot 1000} = #5", gas, (k, "g5", "p"), (r.get("b"), 4), (r.get("E"), 1))
    if m == "starink":
        return _line_n(c, r.get("n"), k, d, r"E_\alpha = -\frac{#2\cdot #3}{" + c.d("1.0008") + r"\cdot 1000} = #4", gas, (k, "g5", "p"), (r.get("E"), 1))
    return _line_n(c, r.get("n"), k, d, r"E_\alpha = -\frac{#2\cdot #3}{1000} = #4", gas, (k, "g5", "p"), (r.get("E"), 1))


def add_kinetics(b, res: dict, lang: str) -> None:
    """Alles aus Tabelle, Legende und Ergebnisfeld der Kinetik; die Schlüssel ea-<Verfahren> bestehen schon."""
    c = _Cat(b, lang)
    iso = res.get("iso") or {}
    label = C.METHOD_LABEL
    low, high = c.d("0.1"), c.d("0.9")
    eq_mean = r"\bar E = \frac{1}{n}\sum_{" + low + r"\le\alpha\le " + high + r"} E_\alpha"
    eq_ci = r"\mathrm{CI} = t_{95\,\%}\,\operatorname{se}(E)"
    eq_r2 = r"R^2 = 1 - \frac{\sum_i (y_i-\hat y_i)^2}{\sum_i (y_i-\bar y)^2}"
    Rg = KI.R
    for m in _METHODS:
        s = (iso.get("summary") or {}).get(m)
        rows = (iso.get("methods") or {}).get(m) or []
        if s:
            used = [r for r in rows if 0.1 <= r["alpha"] <= 0.9 and _ok(r.get("E"))]          # wie kinetics.isoconversional
            Es = [float(r["E"]) for r in used]
            nE = len(Es)
            Q = sum((x - s["mean"]) ** 2 for x in Es)
            lo_r = min(used, key=lambda r: r["E"]) if used else {}
            hi_r = max(used, key=lambda r: r["E"]) if used else {}
            c.describe(f"ea-{m}", "k-mittel", num=s["mean"], unit="kJ/mol", sym=r"\bar E", eq=eq_mean,
                       eqn=c.put(r"\bar E = \frac{#0}{" + str(nE) + "} = #1", (sum(Es), 2), (s["mean"], 1)))
            c.add(f"ea-{m}-sd", f"Ea {label[m]}: Standardabweichung", f"Ea {label[m]}: standard deviation", s.get("sd"), 1, "k-mittel", S_KIN,
                  unit="kJ/mol", sym=r"s_E", eq=r"s_E = \sqrt{\frac{1}{n-1}\sum_\alpha (E_\alpha-\bar E)^2}",
                  eqn=(c.put(r"s_E = \sqrt{\frac{#0}{" + str(nE - 1) + "}} = #1", (Q, "g4"), (s.get("sd"), 1)) if nE > 1 else
                       c.put(r"s_E = #0", (s.get("sd"), 1))))
            c.add(f"ea-{m}-min", f"Ea {label[m]}: Minimum", f"Ea {label[m]}: minimum", s.get("min"), 1, "k-mittel", S_KIN, unit="kJ/mol",
                  sym=r"E_{\min}", eq=r"E_{\min} = \min_\alpha E_\alpha",
                  eqn=c.put(r"E_{\min} = E(\alpha = #0) = #1", (lo_r.get("alpha"), 2), (s.get("min"), 1)))
            c.add(f"ea-{m}-max", f"Ea {label[m]}: Maximum", f"Ea {label[m]}: maximum", s.get("max"), 1, "k-mittel", S_KIN, unit="kJ/mol",
                  sym=r"E_{\max}", eq=r"E_{\max} = \max_\alpha E_\alpha",
                  eqn=c.put(r"E_{\max} = E(\alpha = #0) = #1", (hi_r.get("alpha"), 2), (s.get("max"), 1)))
        eq = _method_eq(c, m)
        for r in rows:
            if abs(round(r["alpha"] * 10) - r["alpha"] * 10) >= 1e-6:      # die Zeilen der Tabelle: alpha in Zehnteln
                continue
            aa = int(round(r["alpha"] * 100))
            txt = c.n(r["alpha"], 1)
            c.add(f"ea-{m}-a{aa:02d}", f"Ea {label[m]} bei alpha {txt}", f"Ea {label[m]} at alpha {txt}", r.get("E"), 1, "k-alpha", S_KIN,
                  unit="kJ/mol", sym=r"E_\alpha", eq=eq, eqn=_alpha_n(c, m, r))
            c.add(f"ea-{m}-a{aa:02d}-ci", f"Vertrauensbereich Ea {label[m]} bei alpha {txt}", f"Confidence interval Ea {label[m]} at alpha {txt}",
                  r.get("ci"), 1, "k-alpha", S_KIN, unit="kJ/mol", sym=r"\mathrm{CI}", eq=eq_ci,
                  eqn=c.put(r"\mathrm{CI} = #0\cdot #1 = #2", (iso.get("t95"), 3), (r.get("se"), "g4"), (r.get("ci"), 1)))
            c.add(f"ea-{m}-a{aa:02d}-r2", f"R² {label[m]} bei alpha {txt}", f"R² {label[m]} at alpha {txt}", r.get("r2"), 4, "k-alpha", S_KIN,
                  sym="R^2", eq=eq_r2, eqn=_r2_n(c, r))
    kis = res.get("kissinger") or {}
    if kis.get("E"):
        eq_k = r"\ln\frac{\beta}{T_\mathrm{p}^2} = \ln\frac{A R}{E} - \frac{E}{R\,T_\mathrm{p}}"
        c.describe("ea-kissinger", "k-kis", num=kis["E"], unit="kJ/mol", sym="E", eq=eq_k,
                   eqn=_line_n(c, kis.get("n"), kis.get("slope"), kis.get("d"), r"E = -\frac{#2\cdot #3}{1000} = #4", (Rg, 3),
                               (kis.get("slope"), "g5", "p"), (kis["E"], 1)))
        c.add("ea-kissinger-ci", "Vertrauensbereich Ea Kissinger", "Confidence interval Ea Kissinger", kis.get("ci"), 1, "k-kis", S_KIN,
              unit="kJ/mol", sym=r"\mathrm{CI}", eq=eq_ci,
              eqn=c.put(r"\mathrm{CI} = #0\cdot\frac{#1\cdot #2}{1000} = #3", (kis.get("t95"), 3), (kis.get("se"), "g4"), (Rg, 3), (kis.get("ci"), 1)))
        c.add("ea-kissinger-lna", "ln A Kissinger (A in 1/s)", "ln A Kissinger (A in 1/s)", kis.get("lnA"), 2, "k-kis", S_KIN, sym=r"\ln A",
              eq=r"\ln A = d + \ln(E/R) - \ln 60",
              eqn=c.put(r"\ln A = #0 + \ln(#1/#2) - \ln 60 = #3", (kis.get("d"), "g5", "p"), (kis["E"] * 1000, "g6"), (Rg, 3), (kis.get("lnA"), 2)))
        c.add("ea-kissinger-r2", "R² Kissinger", "R² Kissinger", kis.get("r2"), 4, "k-kis", S_KIN, sym="R^2", eq=eq_r2, eqn=_r2_n(c, kis))
        for i, (tp, beta) in enumerate(list(zip(kis.get("Tp") or [], kis.get("betas") or []))[:MAX_ITEMS], 1):
            rate = f"{beta:.1f}"
            rate_de = rate.replace(".", ",")
            c.add(f"kis-tp{i}", f"Tp bei {rate_de} K/min", f"Tp at {rate} K/min", tp, 1, "k-kis", S_KIN, unit="°C",
                  sym=r"T_\mathrm{p}", eq=r"T_\mathrm{p} = T_k,\quad k = \arg\max_i\,(\mathrm{d}\alpha/\mathrm{d}t)_i",
                  eqn=c.put(r"T_\mathrm{p}(\beta = #0) = T_k = #1", (beta, 1), (tp, 1)))
    for r in res.get("lnA") or []:
        if abs(round(r["alpha"] * 10) - r["alpha"] * 10) >= 1e-6:
            continue
        aa = int(round(r["alpha"] * 100))
        txt = c.n(r["alpha"], 1)
        c.add(f"lna-a{aa:02d}", f"ln A bei alpha {txt} (Modell {res.get('model')})", f"ln A at alpha {txt} (model {res.get('model')})", r.get("lnA"),
              2, "k-lna", S_KIN, sym=r"\ln A_\alpha", eq=r"\ln A_\alpha = \ln[A f(\alpha)] - \ln f(\alpha)",
              eqn=c.put(r"\ln A_\alpha = #0 - #1 = #2", (r.get("intercept"), 3), (r.get("ln_f"), 3, "p"), (r.get("lnA"), 2)))
    cr = res.get("coats_redfern") or {}
    for r in (cr.get("models") or [])[:MAX_ITEMS]:
        mm = r["model"]
        c.add(f"cr-{mm}-E", f"Coats-Redfern {mm}: Ea", f"Coats-Redfern {mm}: Ea", r.get("E"), 1, "k-cr", S_KIN, unit="kJ/mol", sym="E",
              eq=r"\ln\frac{g(\alpha)}{T^2} = \ln\frac{A R}{\beta E} - \frac{E}{R\,T}",
              eqn=_line_n(c, r.get("n"), r.get("slope"), r.get("d"), r"E = -\frac{#2\cdot #3}{1000} = #4", (Rg, 3), (r.get("slope"), "g5", "p"), (r.get("E"), 1)))
        c.add(f"cr-{mm}-lna", f"Coats-Redfern {mm}: ln A", f"Coats-Redfern {mm}: ln A", r.get("lnA"), 2, "k-cr", S_KIN, sym=r"\ln A",
              eq=r"\ln A = d + \ln(\beta E/R) - \ln 60",
              eqn=c.put(r"\ln A = #0 + \ln(#1\cdot #2/#3) - \ln 60 = #4", (r.get("d"), "g5", "p"), (cr.get("beta"), 2), (r["E"] * 1000, "g6"), (Rg, 3), (r.get("lnA"), 2)))
        c.add(f"cr-{mm}-r2", f"Coats-Redfern {mm}: R²", f"Coats-Redfern {mm}: R²", r.get("r2"), 4, "k-cr", S_KIN, sym="R^2", eq=eq_r2, eqn=_r2_n(c, r))
    comp = res.get("compensation") or {}
    eq_comp = r"\ln A = a\,E + b"
    comp_n = r"n = " + str(comp.get("n")) + r",\quad \ln A = #0\,E + #1 \Rightarrow "
    c.add("kcomp-a", "Kompensation: Steigung a", "Compensation: slope a", comp.get("a"), 4, "k-cr", S_KIN, unit="mol/kJ", sym="a", eq=eq_comp,
          eqn=c.put(comp_n + "a = #2", (comp.get("a"), "g5", "p"), (comp.get("b"), "g5", "p"), (comp.get("a"), 4)))
    c.add("kcomp-b", "Kompensation: Achsenabschnitt b", "Compensation: intercept b", comp.get("b"), 2, "k-cr", S_KIN, sym="b", eq=eq_comp,
          eqn=c.put(comp_n + "b = #2", (comp.get("a"), "g5", "p"), (comp.get("b"), "g5", "p"), (comp.get("b"), 2)))
    c.add("kcomp-r2", "Kompensation: R²", "Compensation: R²", comp.get("r2"), 4, "k-cr", S_KIN, sym="R^2", eq=eq_r2, eqn=_r2_n(c, comp))
    master = res.get("master") or {}
    ranking = master.get("ranking") or []
    if res.get("model"):
        best = ranking[0] if ranking else None
        if best and best.get("model") == res["model"]:
            word = r"\mathrm{Modell}" if c.de else r"\mathrm{model}"
            c.text("kin-model", "Reaktionsmodell (Master-Plot)", "Reaction model (master plot)", res["model"], "k-master", S_KIN,
                   eq=word + r" = \arg\min_f \mathrm{rms}_f",
                   eqn=c.put(word + r" = \mathrm{" + str(res["model"]) + r"},\quad \mathrm{rms} = #0", (best.get("rms"), 3)))
        else:                                            # von Hand gewählt (opts["model"])
            c.text("kin-model", "Reaktionsmodell (Master-Plot)", "Reaction model (master plot)", res["model"], "k-master", S_KIN, kind="input")
    half = c.d("0.5")
    eq_rms = (r"\mathrm{rms} = \sqrt{\overline{\Bigl(\frac{f(\alpha)}{f(" + half + r")}-\overline{\frac{y(\alpha)}{y(" + half + r")}}\Bigr)^2}},"
              r"\quad y = \frac{\mathrm{d}\alpha}{\mathrm{d}t}\,e^{E/(RT)}")
    mean = np.asarray(master.get("mean") or [], float)
    for r in ranking[:MAX_ITEMS]:
        th = np.asarray((master.get("models") or {}).get(r["model"]) or [], float)
        eqn = ""
        if len(th) == len(mean) and len(th):             # dieselben Punkte wie kinetics.master_plot (nanmean)
            dd = th - mean
            keep = ~np.isnan(dd)
            eqn = c.put(r"\mathrm{rms} = \sqrt{\frac{#0}{" + str(int(keep.sum())) + "}} = #1", (float(np.sum(dd[keep] ** 2)), "g4"), (r.get("rms"), 3))
        c.add(f"master-{r['model']}-rms", f"Master-Plot {r['model']}: Abweichung", f"Master plot {r['model']}: deviation", r.get("rms"), 3,
              "k-master", S_KIN, sym=r"\mathrm{rms}", eq=eq_rms, eqn=eqn)
    lt = res.get("lifetime") or {}
    if lt:
        toop = lt.get("method") == "toop"
        eq_t = (r"t_f = \frac{1}{60}\exp\Bigl[\overline{\ln\Bigl(\frac{E}{R\beta}\,p\bigl(\tfrac{E}{R T_c}\bigr)\Bigr)} + \frac{E}{R T}\Bigr]" if toop else
                r"t_f = \frac{g(\alpha_f)}{3600\,A\,e^{-E/(RT)}}")
        kelvin = c.d("273.15")
        eq_i = (r"T_\mathrm{i} = \frac{E}{R\,\bigl[\ln(60\,t_\mathrm{h}) - \overline{\ln C}\bigr]} - " + kelvin
                + r",\quad C = \frac{E}{R\beta}\,p\bigl(\tfrac{E}{R T_c}\bigr)" if toop else
                r"T_\mathrm{i} = \frac{E}{R\,\bigl[\ln A - \ln\bigl(g(\alpha_f)/(3600\,t_\mathrm{h})\bigr)\bigr]} - " + kelvin)
        E_J = float(lt["E"]) * 1000 if _ok(lt.get("E")) else None
        c.add("life-alpha", "Lebensdauer: Versagensumsatz", "Lifetime: failure conversion", lt.get("alpha_f"), 2, "k-life", S_KIN, sym=r"\alpha_f", kind="input")
        if toop:                                         # OFW-Wert bei α_f (kinetics.lifetime_toop)
            c.add("life-E", "Lebensdauer: Ea", "Lifetime: Ea", lt.get("E"), 1, "k-life", S_KIN, unit="kJ/mol", sym="E",
                  eq=r"E = -\frac{R}{b}\,\frac{\mathrm{d}\ln\beta}{\mathrm{d}(1/T_{\alpha_f})}",
                  eqn=c.put(r"E = -\frac{#0\cdot #1}{#2\cdot 1000} = #3", (Rg, 3), (lt.get("slope"), "g5", "p"), (lt.get("b"), 4), (lt.get("E"), 1)))
        else:                                            # Mittelwert der Isokonversion (kinetics.run_all: Eref)
            c.add("life-E", "Lebensdauer: Ea", "Lifetime: Ea", lt.get("E"), 1, "k-life", S_KIN, unit="kJ/mol", sym="E",
                  eq=r"E = \bar E", eqn=c.put(r"E = \bar E = #0", (lt.get("E"), 1)))
        for i, row in enumerate((lt.get("rows") or [])[:MAX_ITEMS], 1):
            tt = c.n(row["T"], 0)
            T_K = float(row["T"]) + 273.15
            if toop:
                eqn_t = c.put(r"t_f = \frac{1}{60}\exp\Bigl[#0 + \frac{#1}{#2\cdot #3}\Bigr] = #4", (lt.get("lnC_min"), "g5", "p"), (E_J, "g6"), (Rg, 3),
                              (T_K, 2), (row.get("t_h"), "g4"))
            else:
                eqn_t = c.put(r"t_f = \frac{#0}{3600\cdot e^{#1}\,e^{-#2/(#3\cdot #4)}} = #5", (lt.get("g_f"), "g4"), (lt.get("lnA"), 3), (E_J, "g6"),
                              (Rg, 3), (T_K, 2), (row.get("t_h"), "g4"))
            c.add(f"life{i}-T", f"Lebensdauer {i}: Temperatur", f"Lifetime {i}: temperature", row.get("T"), 0, "k-life", S_KIN, unit="°C", sym="T", kind="input")
            c.add(f"life{i}-h", f"Lebensdauer bei {tt} °C", f"Lifetime at {tt} °C", row.get("t_h"), 1, "k-life", S_KIN, unit="h", sym="t_f", eq=eq_t, eqn=eqn_t)
        if toop:
            eqn_i = c.put(r"T_\mathrm{i} = \frac{#0}{#1\,\bigl[\ln(60\cdot #2) - #3\bigr]} - " + kelvin + " = #4", (E_J, "g6"), (Rg, 3),
                          (lt.get("t_target_h"), "g5"), (lt.get("lnC_min"), "g5", "p"), (lt.get("T_index"), 1))
        else:
            eqn_i = c.put(r"T_\mathrm{i} = \frac{#0}{#1\,\bigl[#2 - \ln\bigl(#3/(3600\cdot #4)\bigr)\bigr]} - " + kelvin + " = #5", (E_J, "g6"), (Rg, 3),
                          (lt.get("lnA"), "g5", "p"), (lt.get("g_f"), "g4"), (lt.get("t_target_h"), "g5"), (lt.get("T_index"), 1))
        c.add("life-Tindex", "Temperaturindex", "Temperature index", lt.get("T_index"), 1, "k-life", S_KIN, unit="°C", sym=r"T_\mathrm{i}", eq=eq_i, eqn=eqn_i)
    for i, beta in enumerate((iso.get("betas") or [])[:MAX_ITEMS], 1):
        c.add(f"kin-beta{i}", f"Heizrate {i}", f"Heating rate {i}", beta, 1, "k-beta", S_KIN, unit="K/min", sym=r"\beta", kind="measured")


# ----------------------------------------------------------------------------- Für die Seite (Ergebnisoffenlegung)
def _page_map(b) -> dict:
    """{Schlüssel: {label, eq, eqn, kind}} für Zahlen, die die Seite nur aus den API-Antworten kennt."""
    out = {}
    for v in b.values:
        d = {f: v[f] for f in ("eq", "eqn", "kind") if v.get(f)}
        if d:
            d["label"] = re.sub(r"\\([_%&#$])", r"\1", str(v.get("label") or ""))
            out[v["key"]] = d
    return out


def _scratch(lang: str) -> Bundle:
    return Bundle("tga", "TGA", "disclosure", lang)


def search_disclosure(s: dict, hits: list, lang: str) -> dict:
    """Alle Treffer der Liste (Trefferwert, Kurve, Stufen, Abdeckung, Verschiebung)."""
    b = _scratch(lang)
    _search(_Cat(b, lang), s or {}, hits or [], page=True)
    return _page_map(b)


def mixture_disclosure(combo: dict, lang: str) -> dict:
    """Eine Kombination der Mischungsanalyse, mit denselben Schlüsseln wie im Bericht."""
    b = _scratch(lang)
    _mixture(_Cat(b, lang), combo)
    return _page_map(b)


def kinetics_disclosure(res: dict, lang: str) -> dict:
    """Die Werte, die die Seite aus der Kinetik zeigt (ohne die Zeilen je Umsatz, die nur der Bericht hat)."""
    b = _scratch(lang)
    add_kinetics(b, res, lang)
    return {k: v for k, v in _page_map(b).items() if not re.match(r"(ea-\w+-a\d\d|lna-a\d\d)", k)}


def run_disclosure(a, lang: str) -> dict:
    """Rechenwege der Vergleichstabelle: die anderen Läufe stehen nicht in den Werten der aktuellen Ansicht."""
    de = lang == "de"
    b = _scratch(lang)
    base = []
    for x in a.steps:
        i = x["no"]
        base.append((f"step{i}-loss", f"Verlust Stufe {i}" if de else f"Loss step {i}", "", ""))
        base.append((f"step{i}-peak", f"DTG-Spitze {i}" if de else f"DTG peak {i}", "", ""))
    if any(str(lv) == "5" and x for lv, x in (a.st.get("loss_T") or {}).items()):
        base.append(("t5", "T 5 %", "", ""))
    if (a.st.get("residue") or {}).get("end") is not None:
        base.append(("residue", "Rückstand" if de else "Residue", "", ""))
    if base:
        b.add_values(base)
    c = _Cat(b, lang)
    _step_values(c, a)
    _loss_levels(c, a)
    _residue(c, a)
    keep = re.compile(r"step\d+-(loss|peak|timepeak)$|t5$|residue$")
    return {k: v for k, v in _page_map(b).items() if keep.match(k)}
