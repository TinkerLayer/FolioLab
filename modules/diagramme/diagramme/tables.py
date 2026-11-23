"""Tables of a document: values, derived columns, and the rows one layer draws.

Data stays where it belongs: a dataset is read through a loader (see `datasets.py`) and never stored in the document;
inline tables hold their values in the columns. Formula columns are calculated here, in document order.
"""
from __future__ import annotations

import re

import numpy as np

from . import formula as FX
from .messages import DiagError, FormulaError, Notes


class Table:
    """One table with values: `cols` (meta), `data` {key: array}, `used` (rows not excluded), `info` (source)."""

    def __init__(self, tid: str, name: str, cols: list, data: dict, n: int, used=None, info=None):
        self.id, self.name, self.cols, self.data, self.n = tid, name, cols, data, n
        self.used = np.ones(n, dtype=bool) if used is None else np.asarray(used, dtype=bool)
        self.info = info or {}
        self._by = {c["key"]: c for c in cols}

    def col(self, key):
        return self._by.get(key)

    def values(self, key) -> np.ndarray:
        return self.data[key]

    def names(self) -> dict:
        """Variables of a formula: the column keys, and the column names where they are valid names and not taken."""
        out = {c["key"]: self.data[c["key"]] for c in self.cols if c["key"] in self.data}
        for c in self.cols:
            alias = _alias(c.get("name"))
            if alias and alias not in out and c["key"] in self.data:
                out[alias] = self.data[c["key"]]
        return out


def _alias(name) -> str:
    s = re.sub(r"[^\w]+", "_", str(name or "")).strip("_")
    return s if re.fullmatch(r"[^\W\d]\w{0,39}", s) else ""


def _as_number(values, n: int) -> np.ndarray:
    a = np.full(n, np.nan)
    for i, v in enumerate(values[:n]):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            a[i] = float(v)
    return a


def _as_text(values, n: int) -> np.ndarray:
    vals = ["" if v is None else str(v)[:200] for v in values[:n]]
    vals += [""] * (n - len(vals))
    return np.asarray(vals, dtype=str)


def build_table(t: dict, loader, notes: Notes) -> Table:
    """Values of one table of the document, with its formula columns."""
    src = t.get("source") or {}
    cols, data, used, info, n = [], {}, None, {}, 0
    loaded = None
    if src.get("type") == "dataset":
        if loader is None:
            notes.add(f"Tabelle „{t['name'] or t['id']}“: Datensatz nicht erreichbar.",
                      f"Table “{t['name'] or t['id']}”: dataset not reachable.", t["id"])
        else:
            try:
                loaded = loader(src, t)
            except (ValueError, KeyError, OSError) as e:
                import labmsg
                notes.add(f"Tabelle „{t['name'] or t['id']}“: {e}", f"Table “{t['name'] or t['id']}”: {labmsg.shared_en(str(e))}", t["id"])
    if loaded is not None:
        lcols, ldata, used, info = loaded
        n = len(next(iter(ldata.values()))) if ldata else 0
        for c in lcols:
            cols.append({k: c.get(k) for k in ("key", "name", "unit", "dtype", "u")})
            data[c["key"]] = ldata[c["key"]]
        have = {c["key"] for c in cols}
        for c in t.get("columns") or []:              # own formula columns kept in the plot document
            if c["key"] not in have and c.get("formula"):
                cols.append(dict(c))
    else:
        n = max((len(c.get("values") or []) for c in t.get("columns") or []), default=0)
        for c in t.get("columns") or []:
            meta = {k: c.get(k) for k in ("key", "name", "unit", "dtype", "u", "formula")}
            cols.append(meta)
            if c.get("formula"):
                continue
            data[c["key"]] = _as_text(c.get("values") or [], n) if c.get("dtype") == "text" else _as_number(c.get("values") or [], n)
    tab = Table(t["id"], t.get("name") or t["id"], cols, data, n, used, info)
    pending = [c for c in cols if c.get("formula") and c["key"] not in data]
    pending += [{"key": d["key"], "name": d["name"], "unit": d.get("unit", ""), "dtype": "number", "u": None,
                 "formula": d["formula"], "derived": True} for d in t.get("derived") or []]
    for c in pending:
        if c.get("derived"):
            tab.cols.append({k: c[k] for k in ("key", "name", "unit", "dtype", "u", "derived")})
            tab._by[c["key"]] = tab.cols[-1]
        try:
            tab.data[c["key"]] = FX.evaluate(c["formula"], tab.names(), n)
        except FormulaError as e:
            tab.data[c["key"]] = np.full(n, np.nan)
            notes.add(f"Spalte „{c['name']}“: {e.de}", f"Column “{c['name']}”: {e.en}", c["key"])
    return tab


def resolve(doc: dict, loader=None, notes: Notes | None = None) -> dict:
    """{table id: Table} of a normalised document."""
    notes = notes if notes is not None else Notes()
    return {t["id"]: build_table(t, loader, notes) for t in doc.get("tables") or []}


# ------------------------------------------------------------------------------ the rows of a layer
class Frame:
    """Equal-length columns of one layer after filter and operations. `cats` holds category names of a text x column."""

    def __init__(self, cols: dict, n: int):
        self.c, self.n = cols, n
        self.cats = None
        self.series: list = []                     # (key, name, unit) of the columns in `ys`

    def __getitem__(self, k):
        return self.c[k]

    def get(self, k):
        return self.c.get(k)

    def __contains__(self, k):
        return k in self.c

    def take(self, idx) -> "Frame":
        idx = np.asarray(idx)
        out = Frame({k: v[idx] for k, v in self.c.items()}, int(idx.sum()) if idx.dtype == bool else int(idx.size))
        out.cats, out.series = self.cats, self.series
        return out

    def with_cols(self, cols: dict) -> "Frame":
        n = len(next(iter(cols.values()))) if cols else 0
        out = Frame(cols, n)
        out.cats, out.series = self.cats, self.series
        return out


def _err(tab: Table, spec: dict, base, f: Frame, prefix: str, idx) -> None:
    kind = (spec or {}).get("kind", "none")
    if kind == "none" or base is None:
        return
    if kind == "const":
        v = float(spec.get("value") or 0.0)
        e = np.abs(base) * v if spec.get("relative") else np.full(base.shape, v)
        lo, hi = e, e
    elif kind == "u":
        return
    elif kind == "col":
        k = spec.get("col")
        if not tab.col(k) or tab.col(k).get("dtype") == "text":
            return
        lo = hi = np.abs(tab.values(k)[idx])
    else:
        ka, kb = spec.get("minus"), spec.get("plus")
        if not (tab.col(ka) and tab.col(kb)) or "text" in (tab.col(ka).get("dtype"), tab.col(kb).get("dtype")):
            return
        lo, hi = np.abs(tab.values(ka)[idx]), np.abs(tab.values(kb)[idx])
    f.c[prefix + "_lo"], f.c[prefix + "_hi"] = lo, hi


def _u_err(tab: Table, axis_key: str, spec: dict, f: Frame, prefix: str, idx) -> None:
    if (spec or {}).get("kind") != "u" or not axis_key:
        return
    meta = tab.col(axis_key) or {}
    ukey = meta.get("u")
    if ukey and tab.col(ukey) and tab.col(ukey).get("dtype") != "text":
        lo = np.abs(tab.values(ukey)[idx])
        f.c[prefix + "_lo"], f.c[prefix + "_hi"] = lo, lo


def frame(tab: Table, layer: dict, notes: Notes) -> Frame:
    """The rows this layer draws: used rows that pass `where`, as a Frame. Operations are applied by `ops.apply`."""
    from . import ops as OP
    n = tab.n
    try:
        m = tab.used & FX.mask(layer.get("where"), tab.names(), n)
    except FormulaError as e:
        notes.add(f"Ebene {layer['id']}: {e.de}", f"Layer {layer['id']}: {e.en}", layer["id"])
        m = tab.used.copy()
    idx = np.nonzero(m)[0]
    cols: dict = {"row": idx.astype(float)}
    cats = None

    def num(key):
        c = tab.col(key)
        if not c:
            return None
        if c.get("dtype") == "text":
            return None
        return tab.values(key)[idx]

    for role in ("y", "y2", "z", "u", "v", "size_by", "color_by"):
        k = layer.get(role)
        if k:
            a = num(k)
            if a is None:
                what = tab.col(k)
                if what is None:
                    notes.add(f"Ebene {layer['id']}: Spalte „{k}“ fehlt.", f"Layer {layer['id']}: column “{k}” is missing.", layer["id"])
                else:
                    notes.add(f"Ebene {layer['id']}: Spalte „{what['name']}“ ist Text.",
                              f"Layer {layer['id']}: column “{what['name']}” is text.", layer["id"])
            else:
                cols[role] = a
    xk = layer.get("x")
    if xk:
        c = tab.col(xk)
        if c is None:
            notes.add(f"Ebene {layer['id']}: Spalte „{xk}“ fehlt.", f"Layer {layer['id']}: column “{xk}” is missing.", layer["id"])
        elif c.get("dtype") == "text":
            vals = tab.values(xk)[idx]
            cats = list(dict.fromkeys(vals.tolist()))
            pos = {name: i for i, name in enumerate(cats)}
            cols["x"] = np.asarray([pos[v] for v in vals.tolist()], float)
            cols["x_text"] = vals
        else:
            cols["x"] = tab.values(xk)[idx]
    if layer.get("labels"):
        c = tab.col(layer["labels"])
        if c:
            a = tab.values(layer["labels"])[idx]
            cols["labels"] = a if a.dtype.kind == "U" else np.asarray([f"{v:g}" for v in a.tolist()], dtype=str)
    series = []
    for k in layer.get("ys") or []:
        c = tab.col(k)
        if c and c.get("dtype") != "text":
            cols["ys:" + k] = tab.values(k)[idx]
            series.append((k, c.get("name") or k, c.get("unit") or ""))
        elif c is None:
            notes.add(f"Ebene {layer['id']}: Spalte „{k}“ fehlt.", f"Layer {layer['id']}: column “{k}” is missing.", layer["id"])
    for o in layer.get("ops") or []:
        by = o.get("by") if o.get("op") == "group" else None
        if by and by not in ("x",) and tab.col(by):
            a = tab.values(by)[idx]
            cols["group"] = a if a.dtype.kind != "U" else np.asarray(a, dtype=str)
    f = Frame(cols, int(idx.size))
    f.cats, f.series = cats, series
    err = layer.get("err") or {}
    _err(tab, err.get("y"), cols.get("y"), f, "yerr", idx)
    _err(tab, err.get("x"), cols.get("x"), f, "xerr", idx)
    _u_err(tab, layer.get("y") or "", err.get("y"), f, "yerr", idx)
    _u_err(tab, layer.get("x") or "", err.get("x"), f, "xerr", idx)
    return OP.apply(f, layer.get("ops") or [], notes, layer["id"])


def preview(tab: Table, r0: int = 0, r1: int = 200) -> dict:
    """A row range of a table for the page's table view (numbers, texts, excluded rows)."""
    r0 = max(0, int(r0))
    r1 = min(tab.n, max(r0, int(r1)))
    if r1 - r0 > 5000:
        raise DiagError("Höchstens 5000 Zeilen je Abfrage.", "At most 5000 rows per request.")
    vals = {}
    for c in tab.cols:
        a = tab.data.get(c["key"])
        if a is None:
            continue
        part = a[r0:r1]
        vals[c["key"]] = part.tolist() if part.dtype.kind == "U" else [None if x != x else x for x in part.tolist()]
    return {"id": tab.id, "name": tab.name, "rows": tab.n, "r0": r0, "r1": r1, "columns": tab.cols, "values": vals,
            "excluded": [int(i) for i in np.nonzero(~tab.used[r0:r1])[0] + r0][:2000], "source": tab.info}
