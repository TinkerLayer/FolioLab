"""Reference curves: another dataset superimposed on a module's graph.

A curve is plain data, so it can sit in a figure's style spec (``"overlays": [...]``) and travel with it into a report,
through Refresh and into variants. The module draws nothing for it: ``labstyle.apply`` adds the curves on top of the
finished figure, in the units of the axis.

Curve (every key but ``x`` and ``y`` optional)::

    {"id": "r1a2b3c4", "name": "Reference steel", "on": true, "color": "#D55E00", "ls": "--", "lw": 1.4, "ax": 0,
     "x": [...], "y": [...], "xunit": "%", "yunit": "MPa", "xshift": 0, "yshift": 0, "yscale": 1,
     "source": "where the data came from (shown in the window)", "cite": "reference for the report (free text)",
     "link": {"kind": "dataset", "id": "s-1234abcd", "x": "<column key>", "y": "<column key>"}}

``ax`` is the index in ``fig.axes``. A curve whose unit cannot be converted to the axis is not drawn and the figure gets a
note. It is never drawn in the wrong unit. The curves of an environment are kept in its folder (``overlays.json``, per
figure id); ``route`` serves ``/api/env/overlay_*`` for every module through ``ModuleEnvs.route``.
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
from pathlib import Path

__all__ = ["PALETTE", "LINESTYLES", "clean", "clean_one", "axis_unit", "conversion", "draw", "thin", "read_table", "route"]

MAX_CURVES = 8                     # per figure
MAX_POINTS = 3000                  # per curve; longer ones are thinned, keeping the extremes of every stretch
MAX_ROWS = 2_000_000
# Colour-blind safe (Okabe & Ito 2008) without its blue, the usual colour of a module's own curve. With the dashes they
# stay apart in a black-and-white print too.
PALETTE = ("#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#7B3294", "#000000", "#A6761D")
LINESTYLES = ("--", "-.", ":", "-")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_FIG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,79}$")
FILE_NAME = "overlays.json"


def _num(v, lo, hi, default):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return default if not math.isfinite(x) else min(hi, max(lo, x))


def _series(v) -> list | None:
    if not isinstance(v, (list, tuple)) or len(v) > MAX_ROWS:
        return None
    out = []
    for x in v:
        if x is None or isinstance(x, bool):
            out.append(None)
            continue
        try:
            f = float(x)
        except (TypeError, ValueError):
            out.append(None)
            continue
        out.append(f if math.isfinite(f) else None)
    return out


def clean_one(d, index: int = 0) -> dict | None:
    """One curve with checked values, or None when it holds no two points."""
    if not isinstance(d, dict):
        return None
    x, y = _series(d.get("x")), _series(d.get("y"))
    if x is None or y is None or len(x) != len(y):
        return None
    if sum(1 for a, b in zip(x, y) if a is not None and b is not None) < 2:
        return None
    if len(x) > MAX_POINTS:
        x, y = thin(x, y)
    rid = str(d.get("id") or "")
    out = {"id": rid if _ID.match(rid) else f"r{index}", "name": " ".join(str(d.get("name") or "").split())[:120] or f"Referenz {index + 1}",
           "on": d.get("on") is not False, "x": x, "y": y,
           "color": d["color"] if isinstance(d.get("color"), str) and _COLOR.match(d["color"]) else PALETTE[index % len(PALETTE)],
           "ls": d["ls"] if d.get("ls") in LINESTYLES else LINESTYLES[index % len(LINESTYLES)],
           "lw": _num(d.get("lw"), 0.3, 6, 1.4), "ax": int(_num(d.get("ax"), 0, 11, 0))}
    for k in ("xunit", "yunit"):
        if d.get(k):
            out[k] = str(d[k]).strip()[:40]
    for k, dv in (("xshift", 0.0), ("yshift", 0.0), ("yscale", 1.0)):
        v = _num(d.get(k), -1e300, 1e300, dv)
        if v != dv:
            out[k] = v
    for k, n in (("source", 240), ("cite", 400)):
        if d.get(k):
            out[k] = " ".join(str(d[k]).split())[:n]
    link = d.get("link")
    if isinstance(link, dict) and link.get("kind") == "dataset" and _ID.match(str(link.get("id") or "")):
        out["link"] = {"kind": "dataset", "id": str(link["id"]), "x": str(link.get("x") or "")[:60], "y": str(link.get("y") or "")[:60]}
        if isinstance(link.get("version"), int):
            out["link"]["version"] = link["version"]
    return out


def clean(curves) -> list:
    """The curves of one figure, checked; ids are unique."""
    if not isinstance(curves, list):
        return []
    out, seen = [], set()
    for d in curves[:MAX_CURVES]:
        c = clean_one(d, len(out))
        if c is None:
            continue
        if c["id"] in seen:
            c["id"] = f"{c['id'][:28]}-{len(out)}"
        seen.add(c["id"])
        out.append(c)
    return out


def thin(x, y, n: int = MAX_POINTS):
    """At most about ``n`` points in drawing order: per stretch the lowest and the highest y, so peaks stay."""
    import numpy as np
    m = len(x)
    if m <= n:
        return list(x), list(y)
    a = np.array([np.nan if v is None else v for v in y], float)
    keep = set()
    edges = np.linspace(0, m, max(1, n // 2) + 1).astype(int)
    for i0, i1 in zip(edges[:-1], edges[1:]):
        part = a[i0:i1]
        if part.size == 0:
            continue
        if np.all(np.isnan(part)):
            keep.add(int(i0))
            continue
        keep.add(int(i0 + np.nanargmin(part)))
        keep.add(int(i0 + np.nanargmax(part)))
    keep.update((0, m - 1))
    idx = sorted(keep)
    return [x[i] for i in idx], [y[i] for i in idx]


_BRACKET = re.compile(r"\[([^\[\]]+)\](?!.*\[)")    # the last bracket, also before a remark: "Strain [%] (apparent)"
_SLASH = re.compile(r"\s/\s*([^/]+?)\s*$")
_IN = re.compile(r"\b(?:in)\s+([^\s,;]+(?:\s*[/·*]\s*[^\s,;]+)*)\s*$")
_PAREN = re.compile(r"\(([^()]+)\)\s*$")


def axis_unit(label) -> str:
    """The unit in an axis label: ``Stress [MPa]``, ``Strain / %``, ``Force in N``, ``T (°C)``. "" when it names none."""
    from labbundle import latex_text
    from labcalc import units as U
    s = latex_text(re.sub(r"\\(?:mathrm|text|mathit)\{([^{}]*)\}", r"\1", str(label or "")))
    s = s.replace("{", "").replace("}", "").replace("\\", "").strip()
    for rx in (_BRACKET, _SLASH, _IN, _PAREN):
        m = rx.search(s)
        if not m:
            continue
        unit = m.group(1).strip()
        try:
            U.parse_unit(unit)
        except Exception:  # noqa: BLE001 - a word in brackets is no unit
            continue
        return unit
    return ""


def conversion(src, dst) -> dict:
    """``value_dst = value_src * scale + offset``. ``ok`` False: the two units do not measure the same thing."""
    src, dst = str(src or "").strip(), str(dst or "").strip()
    if not src or not dst or src == dst:
        return {"scale": 1.0, "offset": 0.0, "ok": True}
    from labcalc import units as U
    if not U.compatible(src, dst):
        return {"scale": 1.0, "offset": 0.0, "ok": False}
    fs, _, os_ = U.parse_unit(src)
    fd, _, od = U.parse_unit(dst)
    return {"scale": fs / fd, "offset": (os_ - od) / fd, "ok": True}


def _same_place(ax, other) -> bool:
    a, b = ax.get_position().bounds, other.get_position().bounds
    return all(abs(p - q) < 1e-4 for p, q in zip(a, b))


def _label_of(fig, ax, which: str) -> str:
    """The axis label; a twin axes often carries it on its partner only."""
    get = "get_xlabel" if which == "x" else "get_ylabel"
    text = getattr(ax, get)()
    if text or which == "y":
        return text
    for other in fig.axes:
        if other is not ax and _same_place(ax, other) and getattr(other, get)():
            return getattr(other, get)()
    return ""


def draw(fig, curves, lang: str = "de") -> tuple[list, list]:
    """Draw the curves that are on. Returns (what was drawn, notes). The range of the axes stays as it is."""
    import numpy as np
    done, notes = [], []
    word = "Reference" if lang == "en" else "Referenz"
    for c in curves or []:
        if not c.get("on", True) or not fig.axes:
            continue
        ax = fig.axes[c["ax"]] if c.get("ax", 0) < len(fig.axes) else fig.axes[0]
        xu, yu = axis_unit(_label_of(fig, ax, "x")), axis_unit(_label_of(fig, ax, "y"))
        fx, fy = conversion(c.get("xunit"), xu), conversion(c.get("yunit"), yu)
        if not (fx["ok"] and fy["ok"]):
            bad = (c.get("xunit"), xu) if not fx["ok"] else (c.get("yunit"), yu)
            notes.append(f"{c['name']}: {bad[0]} cannot be converted to the axis unit {bad[1]}; the curve is not drawn.")
            continue
        x = np.array([np.nan if v is None else v for v in c["x"]], float) * fx["scale"] + fx["offset"] + c.get("xshift", 0.0)
        y = np.array([np.nan if v is None else v for v in c["y"]], float) * c.get("yscale", 1.0) * fy["scale"] + fy["offset"] + c.get("yshift", 0.0)
        xl, yl = ax.get_xlim(), ax.get_ylim()
        name = c["name"].replace("$", r"\$")
        line, = ax.plot(x, y, color=c["color"], ls=c["ls"], lw=c["lw"], label=f"{word}: {name}", zorder=6)
        line._lab_overlay = c["id"]
        ax.set_xlim(xl)
        ax.set_ylim(yl)
        done.append({"id": c["id"], "name": c["name"], "ax": fig.axes.index(ax), "cite": c.get("cite", ""),
                     "x": x, "y": y, "xunit": xu or c.get("xunit", ""), "yunit": yu or c.get("yunit", "")})
    return done, notes


# ------------------------------------------------------------------------------------------------ reading a table
def _column_head(text) -> tuple[str, str]:
    """"Stress [MPa]" -> ("Stress", "MPa")."""
    s = " ".join(str(text if text is not None else "").split())
    m = re.match(r"^(.*?)\s*[\[(]([^\[\]()]{1,24})[\])]\s*$", s)
    return (m.group(1) or s, m.group(2)) if m else (s, "")


def _columns(header, units, rows) -> dict:
    n = max((len(r) for r in rows), default=0)
    cols = []
    for j in range(n):
        vals = []
        for r in rows:
            v = r[j] if j < len(r) else None
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                vals.append(None)
            else:
                vals.append(float(v))
        if sum(v is not None for v in vals) < 2:
            continue
        name, unit = _column_head(header[j] if header and j < len(header) and header[j] not in (None, "") else "")
        if units and j < len(units) and units[j]:
            unit = str(units[j]).strip("[]() ")
        cols.append({"key": f"c{j}", "name": name or f"Spalte {j + 1}", "unit": unit[:40], "values": vals})
    if len(cols) < 1:
        raise ValueError("Keine Zahlenspalte gefunden")
    return {"columns": cols, "rows": len(rows)}


# A header cell that is only a unit ("mL" under the title "Trial 1"): it becomes the column's unit, not part of its name.
_UNIT_HEAD = re.compile(r"^(?:[pnµum]?[LlgsVAN]|min|h|K|°C|%|m?M|kN|[kMG]?Pa|m?bar|[mµu]?S/cm|S/m|m?mol/L|[mµ]?g/L|"
                        r"nm|µm|mm|cm|m|k?J|m?W|Hz|rpm)$")
# Excel functions of a summary row under the measurements (mean, standard deviation, ...): such a row is no data point.
_AGGREGATE = re.compile(r"^=\s*(?:_xlfn\.)?(?:AVERAGEA?|MEDIAN|STDEVP?A?|STDEV\.[PS]|VARP?A?|VAR\.[PS]|SUM|MIN|MAX|COUNTA?|MODE(?:\.SNGL)?)\s*\(",
                        re.I)


def _blank(row) -> bool:
    return all(c in (None, "") for c in row)


def _is_number(c) -> bool:
    return isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(float(c))


def _is_head(row) -> bool:
    """A header row: mostly text (the rule the importer always used for the first row)."""
    filled = [c for c in row if c not in (None, "")]
    return bool(filled) and sum(isinstance(c, str) for c in filled) >= max(1, len(filled) / 2)


def _summary_rows(raw: bytes, sheet: str, n: int) -> set:
    """Rows whose numbers are all Excel aggregates (=AVERAGE(...), =STDEV.P(...)): statistics under a table, no data."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
    except Exception:  # noqa: BLE001 - without the formulas every row counts as data, as before
        return set()
    out = set()
    try:
        for i, row in enumerate(wb[sheet].iter_rows(values_only=True)):
            if i >= n:
                break
            formulas = [c for c in row if isinstance(c, str) and c.startswith("=")]
            if formulas and all(_AGGREGATE.match(c) for c in formulas) and not any(_is_number(c) for c in row):
                out.add(i)
    except Exception:  # noqa: BLE001
        return set()
    finally:
        wb.close()
    return out


def _head_names(heads: list, width: int) -> list[tuple[str, str]]:
    """(name, unit) per column from a block's header rows. The last row names the columns; rows above it are titles that
    reach to the right up to the next title ("Trial 1" over the columns mL and pH)."""
    if not heads:
        return [("", "")] * width
    *titles, last = heads
    spans = []
    for t in titles:
        cur, row = "", []
        for j in range(width):
            v = t[j] if j < len(t) else None
            if v not in (None, ""):
                cur = " ".join(str(v).split())
            row.append(cur)
        spans.append(row)
    out = []
    for j in range(width):
        parts = [r[j] for r in spans if r[j]]
        head = last[j] if j < len(last) and last[j] not in (None, "") else ""
        name, unit = _column_head(head)
        if parts and name and not unit and _UNIT_HEAD.match(name):
            name, unit = "", name
        words = list(dict.fromkeys(parts + ([name] if name else [])))
        out.append((" · ".join(words)[:120], unit))
    return out


def _sheet_columns(grid: list, summary=frozenset()) -> dict:
    """Numeric columns of a sheet that may hold several tables: blocks one below the other (separated by empty rows) and
    side by side (separated by titles), each with its own header rows. A column of one block has values only in that
    block's rows, so x and y taken from one block stay paired and never mix with another block's numbers. Rows of
    statistics (=AVERAGE, =STDEV) are left out."""
    width = max(len(r) for r in grid)
    rows = [[None] * width if i in summary else list(r) + [None] * (width - len(r)) for i, r in enumerate(grid)]
    segments, cur = [], []
    for i, r in enumerate(rows):
        if _blank(r):
            if cur:
                segments.append(cur)
            cur = []
        else:
            cur.append(i)
    if cur:
        segments.append(cur)
    blocks, pending = [], []
    for seg in segments:
        k = 0
        while k < len(seg) and _is_head(rows[seg[k]]):
            k += 1
        heads, data = pending + [rows[i] for i in seg[:k]], seg[k:]
        if not data:
            pending = heads                     # a title above an empty row belongs to the table below it
            continue
        pending = []
        if not heads and blocks:
            blocks[-1][1].extend(data)          # an empty row inside a table: the same columns go on
        else:
            blocks.append((heads, list(data)))
    one = len(blocks) == 1
    cols = []
    for b, (heads, data) in enumerate(blocks):
        names = _head_names(heads, width)
        for j in range(width):
            vals = [None] * len(rows)
            for i in data:
                if _is_number(rows[i][j]):
                    vals[i] = float(rows[i][j])
            if sum(v is not None for v in vals) < 2:
                continue
            name, unit = names[j]
            cols.append({"key": f"c{j}" if one else f"b{b + 1}c{j}", "name": name or f"Spalte {j + 1}", "unit": unit[:40],
                         "values": vals})
    if not cols:
        raise ValueError("Keine Zahlenspalte gefunden")
    return {"columns": cols, "rows": len(rows)}


def read_table(name: str, raw: bytes, *, sep=None, decimal=None, sheet=None) -> dict:
    """A CSV, TSV, TXT, DAT or Excel file as numeric columns: {name, columns: [{key, name, unit, values}], rows}."""
    stem = Path(str(name or "Daten")).stem[:120] or "Daten"
    if str(name or "").lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise ValueError("Excel-Dateien brauchen das Paket openpyxl") from None
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception as e:  # noqa: BLE001 - openpyxl raises many types for a broken file
            raise ValueError(f"Excel-Datei nicht lesbar: {type(e).__name__}") from None
        try:
            ws = wb[sheet] if sheet in wb.sheetnames else wb[wb.sheetnames[0]]
            names, title = list(wb.sheetnames), ws.title
            grid = []
            for row in ws.iter_rows(values_only=True):
                if len(grid) > MAX_ROWS:
                    break
                grid.append(list(row))
        finally:
            wb.close()
        while grid and _blank(grid[-1]):
            grid.pop()
        if not grid:
            raise ValueError("Das Blatt ist leer")
        summary = _summary_rows(raw, title, len(grid))
        return {"name": stem, **_sheet_columns(grid, summary), "sheets": names, "sheet": title}
    import labtable
    rows, header, info = labtable.read_numeric_table(labtable.decode(raw), sep=sep or None, decimal=decimal or None, min_numeric=1)
    if not rows:
        raise ValueError("Keine Zahlen in der Datei gefunden")
    return {"name": stem, **_columns(header, info.get("units"), rows)}


# ------------------------------------------------------------------------------------------------ server side
def _store(me) -> Path:
    me.ensure()
    return me.envs._dir(me.eid) / FILE_NAME


def _load(me) -> dict:
    from labproject import read_json
    d = read_json(_store(me), {})
    if not isinstance(d, dict):
        return {}
    return {k: clean(v) for k, v in d.items() if _FIG.match(str(k))}


def dataset_columns(me, share_id: str, version=None) -> dict:
    """The numeric columns of a project dataset, without the rows marked as excluded."""
    import numpy as np
    from labshare import Sharebox, dataset_of
    me.ensure()
    box = Sharebox(me.suite, me.project)
    env = box.get(share_id, int(version) if version else None, me.module)
    ds = dataset_of(env, box.base / share_id)
    used = ds.used_mask()
    cols = []
    for c in ds.columns:
        if c.get("dtype") != "number":
            continue
        a = np.asarray(ds.values(c["key"]), float)[used]
        cols.append({"key": c["key"], "name": c.get("name") or c["key"], "unit": c.get("unit") or "",
                     "values": [float(v) if math.isfinite(v) else None for v in a.tolist()]})
    return {"id": share_id, "name": env.get("title") or share_id, "version": env.get("version"), "columns": cols,
            "rows": int(used.sum())}


def _follow(me, curves: list) -> bool:
    """A curve linked to a dataset without a fixed version follows its newest version. If the dataset is gone, the last
    data stays."""
    changed = False
    for c in curves:
        link = c.get("link")
        if not link or link.get("version"):
            continue
        try:
            d = dataset_columns(me, link["id"])
        except Exception:  # noqa: BLE001 - a deleted dataset must not take the graph down
            c["stale"] = True
            continue
        by = {k["key"]: k["values"] for k in d["columns"]}
        if link.get("x") not in by or link.get("y") not in by:
            c["stale"] = True
            continue
        x, y = thin(by[link["x"]], by[link["y"]])
        c.pop("stale", None)
        if x != c["x"] or y != c["y"]:
            c["x"], c["y"] = x, y
            changed = True
    return changed


def route(me, action: str, req: dict) -> dict:
    """``/api/env/overlay_<...>`` of every module."""
    from labproject import EnvError, _write
    req = req if isinstance(req, dict) else {}
    if action == "overlay_load":
        with me.lock:
            data = _load(me)
            changed = False
            for curves in data.values():
                changed = _follow(me, curves) or changed
            if changed:
                _write(_store(me), {k: [{f: v for f, v in c.items() if f != "stale"} for c in cs] for k, cs in data.items()})
            return {"env": me.eid, "curves": data}
    if action == "overlay_save":
        fig = str(req.get("figure") or "")
        if not _FIG.match(fig):
            raise EnvError("Ungültige Abbildung")
        with me.lock:
            data = _load(me)
            curves = clean(req.get("curves"))
            if curves:
                data[fig] = curves
            else:
                data.pop(fig, None)
            _write(_store(me), data)
            return {"env": me.eid, "figure": fig, "curves": curves}
    if action == "overlay_parse":
        try:
            raw = base64.b64decode(str(req.get("base64") or "")) if req.get("base64") else str(req.get("text") or "").encode("utf-8")
            if not raw.strip():
                raise ValueError("Die Datei ist leer")
            return read_table(str(req.get("name") or ""), raw, sep=req.get("sep"), decimal=req.get("decimal"), sheet=req.get("sheet"))
        except (ValueError, IndexError, KeyError) as e:
            raise EnvError(f"Datei nicht lesbar: {e}") from None
    if action == "overlay_datasets":
        return me.datasets()
    if action == "overlay_dataset":
        return dataset_columns(me, str(req.get("id") or ""), req.get("version"))
    if action == "overlay_factor":
        return conversion(req.get("from"), req.get("to"))
    raise EnvError("unbekannte Aktion")


def to_json(curves) -> str:
    return json.dumps(curves, ensure_ascii=False)
