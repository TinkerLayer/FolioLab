"""Report values of a dataset: every number the figure's key rows and the column tables can show, as a single value.

The statistics come from the same `col_stats` and `u_rows` records as the figure and the tables (finite values of the rows
used); nothing is calculated a second way. The differences between points follow the order of the rows used, which is the
order the figure draws them in. Existing values keep their key and text and only get a group, a symbol and an equation.
"""
from __future__ import annotations

import math
import re

import numpy as np

from labbundle import tx

MAX_COLUMNS = 30


def _nd(v) -> int:
    """Decimals for about four significant digits."""
    a = abs(float(v))
    if a == 0:
        return 1
    if a >= 1000:
        return 0
    return int(min(12, max(0, 3 - math.floor(math.log10(a)))))


class _Cat:
    def __init__(self, b, lang: str):
        self.b, self.de = b, lang == "de"
        self.have = {v["key"] for v in b.values}

    def t(self, de: str, en: str) -> str:
        return de if self.de else en

    def n(self, v) -> str:
        """A number for an equation with the numbers put in."""
        s = f"{float(v):.4g}"
        if "e" in s:
            m, e = s.split("e")
            s = m + r"\cdot 10^{" + str(int(e)) + "}"
        return s.replace(".", "{,}") if self.de else s

    def add(self, key, label, value, nd=None, unit="", needs=None, **info) -> bool:
        if key in self.have or value is None:
            return False
        done = self.b.add_value(key, tx(label), value, _nd(value) if nd is None else nd, unit, needs=needs,
                                **{k: v for k, v in info.items() if v})
        if done:
            self.have.add(key)
        return done


def _formula_tex(note: str) -> str:
    """The expression of a formula column (its note "= expr") as text inside \\mathrm: one line, nothing LaTeX would read
    as a command. The expression itself stays as the user wrote it."""
    s = re.sub(r"[\\{}$~\s]+", " ", str(note)[1:]).strip().rstrip("^")
    return re.sub(r"([%&#_])", r"\\\1", s)


def _is_reading(ds, col: dict) -> bool:
    """A cell of this column is a reading: the dataset says it was read from a file or typed in, and the column is not
    one the module worked out (a derived column has a note; the source-row column counts rows)."""
    if col.get("note") or str(col.get("cells") or "").endswith("im Quellblatt"):
        return False
    p = ds.header.get("provenance") or {}
    while isinstance(p, dict) and p:
        if "files" in p or "recipe" in p:
            return True
        p = p.get("parent_provenance")
    return False


def _cell_info(ds, col: dict, c: _Cat, sym: str, index: str, value: float) -> dict:
    """What one cell of a column is, for its first and last value: a reading, or a cell of a calculated column."""
    if _is_reading(ds, col):
        return {"kind": "measured"}
    note = str(col.get("note") or "")
    if note.startswith("="):
        expr = r"\mathrm{" + _formula_tex(note) + "}"
        return {"eq": sym + " = " + expr, "eqn": sym + " = " + expr + " = " + c.n(value)}
    pick = "y_{j=" + index + "}"
    return {"eq": sym + " = y_{j=" + ("1" if index == "1" else "N") + "}", "eqn": sym + " = " + pick + " = " + c.n(value)}


def _col_keys(columns: list) -> dict:
    """Column key -> value key stem (letters, digits and hyphens, unique)."""
    out, seen = {}, set()
    for i, c in enumerate(columns, 1):
        base = re.sub(r"[^A-Za-z0-9-]+", "-", str(c["key"])).strip("-") or f"c{i}"
        k, j = base, 2
        while k in seen:
            k, j = f"{base}-{j}", j + 1
        seen.add(k)
        out[c["key"]] = "sp-" + k
    return out


def _series(c: _Cat, ds, col: dict, k: str, name: str, unit: str, v: np.ndarray, group: str) -> None:
    """Differences between the first and the last point and per step, in the order of the rows used."""
    if v.size < 2:
        return
    first, last = float(v[0]), float(v[-1])
    n = int(v.size)
    c.add(f"{k}-first", f"{name}: " + c.t("erster Wert", "first value"), first, None, unit, group=group, sym="y_1",
          **_cell_info(ds, col, c, "y_1", "1", first))
    c.add(f"{k}-last", f"{name}: " + c.t("letzter Wert", "last value"), last, None, unit, group=group, sym="y_N",
          **_cell_info(ds, col, c, "y_N", str(n), last))
    delta = last - first
    c.add(f"{k}-delta", f"{name}: " + c.t("Differenz letzter - erster Wert", "difference last - first value"), delta, None, unit,
          group=group, sym=r"\Delta y", eq=r"\Delta y = y_N - y_1",
          eqn=r"\Delta y = " + c.n(last) + " - " + c.n(first) + " = " + c.n(delta))
    if first != 0:
        pct = delta / first * 100.0
        c.add(f"{k}-pct", f"{name}: " + c.t("Änderung erster bis letzter Wert", "change from first to last value"), pct, 2, "%",
              group=group, sym=r"\delta y", eq=r"\delta y = 100\,\% \cdot \frac{y_N - y_1}{y_1}",
              eqn=r"\delta y = 100\,\% \cdot \frac{" + c.n(last) + " - " + c.n(first) + "}{" + c.n(first) + "} = " + c.n(pct) + r"\,\%")
    step = np.diff(v)
    md = float(step.mean())
    c.add(f"{k}-mdelta", f"{name}: " + c.t("mittlere Differenz je Schritt", "mean difference per step"), md, None, unit, group=group,
          sym=r"\overline{\Delta y}", eq=r"\overline{\Delta y} = \frac{1}{N-1}\sum_{j=1}^{N-1}(y_{j+1} - y_j) = \frac{y_N - y_1}{N-1}",
          eqn=r"\overline{\Delta y} = \frac{" + c.n(delta) + "}{" + str(n - 1) + "} = " + c.n(md))
    if np.all(v[:-1] != 0):
        rel = step / v[:-1]
        mp = float(rel.mean() * 100.0)
        c.add(f"{k}-mpct", f"{name}: " + c.t("mittlere prozentuale Änderung je Schritt", "mean percent change per step"), mp, 3, "%",
              group=group, sym=r"\overline{\delta y}",
              eq=r"\overline{\delta y} = \frac{100\,\%}{N-1}\sum_{j=1}^{N-1}\frac{y_{j+1} - y_j}{y_j}",
              eqn=r"\overline{\delta y} = \frac{100\,\%}{" + str(n - 1) + r"} \cdot (" + c.n(float(rel.sum())) + ") = " + c.n(mp) + r"\,\%")


def _number_column(c: _Cat, ds, col: dict, k: str, used, col_stats) -> None:
    st = col_stats(ds, col, used)
    if not st:
        return
    name, unit = str(col["name"]), col.get("unit") or ""
    group = c.t("Spalte ", "Column ") + name
    v = ds.data[col["key"]][used]
    v = v[np.isfinite(v)]                                   # the values `col_stats` used
    n = st["n"]
    span = "y_1" if n == 1 else r"y_1, \dots, y_{" + str(n) + "}"
    c.add(f"{k}-n", f"{name}: " + c.t("Anzahl Werte", "number of values"), st["n"], 0, group=group, sym="n", kind="count")
    c.add(f"{k}-mean", f"{name}: " + c.t("Mittelwert", "mean"), st["mean"], None, unit, group=group, sym=r"\bar{y}",
          eq=r"\bar{y} = \frac{1}{n}\sum_{i=1}^{n} y_i",
          eqn=r"\bar{y} = \frac{" + c.n(float(v.sum())) + "}{" + str(n) + "} = " + c.n(st["mean"]))
    c.add(f"{k}-s", f"{name}: " + c.t("Standardabweichung", "standard deviation"), st["s"], None, unit, group=group, sym="s",
          eq=r"s = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n}(y_i - \bar{y})^2}",
          eqn=None if st["s"] is None else
          r"s = \sqrt{\frac{" + c.n(float(((v - v.mean()) ** 2).sum())) + "}{" + str(n - 1) + "}} = " + c.n(st["s"]))
    c.add(f"{k}-min", f"{name}: Minimum", st["min"], None, unit, group=group, sym=r"y_{\min}", eq=r"y_{\min} = \min_i y_i",
          eqn=r"y_{\min} = \min(" + span + ") = " + c.n(st["min"]))
    c.add(f"{k}-max", f"{name}: Maximum", st["max"], None, unit, group=group, sym=r"y_{\max}", eq=r"y_{\max} = \max_i y_i",
          eqn=r"y_{\max} = \max(" + span + ") = " + c.n(st["max"]))
    rng = st["max"] - st["min"]
    c.add(f"{k}-range", f"{name}: " + c.t("Spannweite", "range"), rng, None, unit, group=group, sym="R", eq=r"R = y_{\max} - y_{\min}",
          eqn="R = " + c.n(st["max"]) + " - " + c.n(st["min"]) + " = " + c.n(rng))
    if st["s"] is not None and st["mean"] != 0:
        cv = st["s"] / abs(st["mean"]) * 100.0
        c.add(f"{k}-cv", f"{name}: " + c.t("Variationskoeffizient", "coefficient of variation"), cv, 2, "%", group=group,
              sym=r"\mathrm{CV}", eq=r"\mathrm{CV} = 100\,\% \cdot \frac{s}{|\bar{y}|}",
              eqn=r"\mathrm{CV} = 100\,\% \cdot \frac{" + c.n(st["s"]) + "}{" + c.n(abs(st["mean"])) + "} = " + c.n(cv) + r"\,\%")
    _series(c, ds, col, k, name, unit, v, group)


def add_all(b, ds, used, urows: list, lang: str, col_stats, plot_columns) -> None:
    """Describes the four dataset values and adds the statistics of the first columns."""
    c = _Cat(b, lang)
    gd = c.t("Datensatz", "Dataset")
    n_all, n_used = int(ds.rows), int(used.sum())
    b.describe_values({
        "zeilen": {"group": gd, "sym": "n", "num": n_all, "kind": "count"},
        "verwendet": {"group": gd, "sym": r"n_{\mathrm{v}}", "num": n_used, "kind": "count"},
        "ausgeschlossen": {"group": gd, "sym": r"n_{\mathrm{a}}", "num": n_all - n_used, "eq": r"n_{\mathrm{a}} = n - n_{\mathrm{v}}",
                           "eqn": r"n_{\mathrm{a}} = " + str(n_all) + " - " + str(n_used) + " = " + str(n_all - n_used)},
        "version": {"group": gd, "kind": "count"},
    })
    nums = [x for x in ds.columns if x["dtype"] == "number"]
    c.add("spalten", c.t("Spalten", "Columns"), len(ds.columns), 0, group=gd, sym="m", kind="count")
    c.add("zahlspalten", c.t("Zahlenspalten", "Number columns"), len(nums), 0, group=gd, sym=r"m_{\mathrm{z}}", kind="count")
    if n_all:
        pct = n_used / n_all * 100.0
        c.add("verwendetPct", c.t("Anteil verwendeter Zeilen", "Share of rows used"), pct, 1, "%", group=gd, sym=r"f_{\mathrm{v}}",
              eq=r"f_{\mathrm{v}} = 100\,\% \cdot \frac{n_{\mathrm{v}}}{n}",
              eqn=r"f_{\mathrm{v}} = 100\,\% \cdot \frac{" + str(n_used) + "}{" + str(n_all) + "} = " + c.n(pct) + r"\,\%")
    flags = ds.header.get("flags") or []
    gf = c.t("Markierungen", "Flags")
    if flags:
        c.add("markierungen", c.t("Markierungen", "Flags"), len(flags), 0, needs=["markierungen"], group=gf, sym=r"n_{\mathrm{M}}",
              kind="count")
    picked = plot_columns(ds)
    if picked:
        shown = {x["key"] for x in picked[1]}
        out = sum(1 for f in flags if f["code"] == "outlier" and f.get("col") in shown and not f.get("excluded"))
        if out:
            c.add("ausreisser", c.t("Ausreisser in der Abbildung", "Outliers in the figure"), out, 0, needs=["markierungen"], group=gf,
                  sym=r"n_{\mathrm{A}}", kind="count")
    keys = _col_keys(ds.columns)
    urec = {r["col"]["key"]: r for r in urows}
    for col in ds.columns[:MAX_COLUMNS]:
        k = keys[col["key"]]
        name = str(col["name"])
        group = c.t("Spalte ", "Column ") + name
        if col["dtype"] != "number":
            c.add(f"{k}-n", f"{name}: " + c.t("Anzahl Einträge", "number of entries"), int((ds.data[col["key"]][used] != "").sum()), 0,
                  group=group, sym="n", kind="count")
            continue
        _number_column(c, ds, col, k, used, col_stats)
        out = sum(1 for f in flags if f["code"] == "outlier" and f.get("col") == col["key"] and not f.get("excluded"))
        if out:
            c.add(f"{k}-ausreisser", f"{name}: " + c.t("markierte Ausreisser", "flagged outliers"), out, 0, needs=["markierungen"],
                  group=group, sym=r"n_{\mathrm{A}}", kind="count")
        r = urec.get(col["key"])
        if r:
            step = ["unsicherheit"]
            c.add(f"{k}-uN", f"{name}: " + c.t("Werte mit Unsicherheit", "values with uncertainty"), r["n"], 0, needs=step, group=group,
                  sym=r"n_u", kind="count")
            c.add(f"{k}-uMed", f"{name}: " + c.t("Median der Standardunsicherheit", "median standard uncertainty"), r["med"], None,
                  col.get("unit") or "", needs=step, group=group, sym=r"\tilde{u}", eq=r"\tilde{u} = \mathrm{median}_i\,u_i",
                  eqn=None if r["med"] is None else r"\tilde{u} = \mathrm{median}(u_1, \dots, u_{" + str(r["n"]) + "}) = " + c.n(r["med"]))
            c.add(f"{k}-uRel", f"{name}: " + c.t("Median der relativen Unsicherheit", "median relative uncertainty"), r["rel"], 3, "%",
                  needs=step, group=group, sym=r"\tilde{u}_{\mathrm{r}}",
                  eq=r"\tilde{u}_{\mathrm{r}} = 100\,\% \cdot \mathrm{median}_i\,\frac{u_i}{|y_i|}",
                  eqn=None if r["rel"] is None else r"\tilde{u}_{\mathrm{r}} = 100\,\% \cdot " + c.n(r["rel_median"]) + " = " + c.n(r["rel"]) + r"\,\%")
