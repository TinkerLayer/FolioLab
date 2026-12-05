"""Local page of the Datenaufbereitung module (DP-03).

Runs on 127.0.0.1 only and fetches nothing from the network. Loaded files are kept as raw files in the active
environment (labproject), so they come back after a restart; the sheets themselves stay in memory.

Start:  python -m daten.server  [--port 8774] [--out Ausgaben] [--no-browser]
"""
from __future__ import annotations

import argparse
import hashlib
import math
import re
import sys
import threading
import uuid
from pathlib import Path

import numpy as np

import labfs
import lablib
import labserve
from labproject import EnvError, ModuleEnvs

from . import __version__
from .readers import ACCEPT, ReadError, is_text_file, load_bytes

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 200 * 1024 * 1024
MAX_WINDOW = (1000, 200)                 # rows × columns per /api/cells request
IMPORT_KEYS = ("sep", "decimal", "encoding")      # import options of a text file (page: "Import options")


def _opts(src) -> dict:
    """Import options from a request or from the stored entry: only the keys that differ from "auto"."""
    return {k: str(src.get(k)).strip() for k in IMPORT_KEYS if src.get(k) not in (None, "", "auto")}

class Item:
    def __init__(self, sheets, raw: bytes, fname: str, name: str, manual=None, opts=None):
        self.sheets, self.raw, self.fname, self.name = sheets, raw, fname, name
        self.opts = opts or {}                   # import options the sheets were read with (text files)
        self.manual = manual                    # DP-M1: Manual workbook when the entry is typed in the page
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.lock = threading.Lock()


class State:
    def __init__(self, out_root: Path):
        self.items: dict[str, Item] = {}
        self.lock = threading.Lock()
        self.out_root = out_root
        self.envs = ModuleEnvs(out_root, "datenaufbereitung")


STATE: State | None = None


def item(iid) -> Item:
    it = STATE.items.get(iid)
    if it is None:
        raise LookupError("Datei nicht geladen")
    return it


def sheet_of(iid, k):
    it = item(iid)
    try:
        return it.sheets[int(k or 0)]
    except (IndexError, ValueError, TypeError):
        raise LookupError("Blatt nicht gefunden") from None


def describe(iid) -> dict:
    it = item(iid)
    return {"id": iid, "name": it.name, "file": it.fname, "bytes": len(it.raw), "sha256": it.sha256,
            "manual": it.manual is not None, **({"rev": it.manual.rev} if it.manual else {}),
            "text": is_text_file(it.fname, it.raw) and it.manual is None, "import": it.opts,
            "dataset": ((STATE.envs.items.get(iid) or {}).get("extra") or {}).get("dataset"),
            "sheets": [s.describe() for s in it.sheets]}


def add_item(data: bytes, fname: str, name: str | None = None, iid: str | None = None, opts: dict | None = None) -> dict:
    from .manual import Manual, is_manual
    man = Manual.from_bytes(data) if is_manual(fname) else None
    opts = opts if man is None and is_text_file(fname, data) else {}
    sheets = man.sheets_view() if man else load_bytes(data, fname, opts)
    keep = iid is None
    iid = iid or uuid.uuid4().hex[:10]
    stem = Path(fname).name[:-len(".messung.json")] if man else Path(fname).stem
    name = (name or stem or "Tabelle")[:120]
    with STATE.lock:
        STATE.items[iid] = Item(sheets, data, fname, name, man, opts)
    if keep:
        STATE.envs.remember(iid, data, fname, 0, name, **({"import": opts} if opts else {}))
    return describe(iid)


def reread(req: dict) -> dict:
    """Import options: read a text file again with another delimiter, decimal sign or encoding. The sheets are new
    (cell ranges of marked steps stay as they are); the options are kept with the entry for the next start."""
    iid = str(req.get("id") or "")
    it = item(iid)
    if it.manual is not None or not is_text_file(it.fname, it.raw):
        raise ValueError("Importoptionen gelten nur für Textdateien (CSV, TXT, TSV …)")
    opts = _opts(req)
    sheets = load_bytes(it.raw, it.fname, opts)
    with STATE.lock:
        it.sheets, it.opts = sheets, opts
    STATE.envs.set_extra(iid, **{"import": opts})
    return describe(iid)


def reload_env() -> list[dict]:
    """Files of the active environment, read again after a restart or a switch."""
    with STATE.lock:
        STATE.items.clear()
    out = []
    for iid, raw, fname, _idx, name, extra in STATE.envs.stored():
        try:
            out.append(add_item(raw, fname, name, iid, _opts((extra or {}).get("import") or {})))
        except (ReadError, ValueError):
            continue
    return out


def _persist_manual(iid: str, it: Item) -> None:
    """Store the edited manual workbook as the entry's new raw file (new SHA-256)."""
    it.raw = it.manual.to_bytes()
    it.sha256 = hashlib.sha256(it.raw).hexdigest()
    STATE.envs.replace_raw(iid, it.raw)


def manual_route(action: str, req: dict) -> dict:
    """DP-M1: create and edit manual sheets ("Einzelmessergebnisse")."""
    from .manual import SUFFIX, Manual, ManualError, clean_name
    if action == "new":
        name = clean_name(req.get("name"), "Einzelmessergebnisse")
        m = Manual([{"name": clean_name(req.get("sheet"), "Messung 1"), "cells": {}}])
        return {"files": [add_item(m.to_bytes(), name + SUFFIX, name)]}
    if action == "parse":                                # DP-M2: values of the sequential entry, unit kept per column
        from .manual import parse_entry
        texts = req.get("texts") or []
        if not isinstance(texts, list) or len(texts) > 20_000:
            raise ValueError("Werte ungültig")
        unit = str(req.get("unit") or "").strip()
        items = []
        for t in texts:
            x, u, cell = parse_entry(str(t)[:2000])
            rec = {"cell": cell, "value": x, "unit": u}
            if u and unit and u != unit:
                rec["error"] = (f"„{t}“: Einheit {u} passt nicht zur Spalte ({unit}) – den Wert ohne Einheit eingeben "
                                f"oder die Einheit der Spalte ändern")
                rec["mismatch"] = {"text": str(t)[:80], "unit": u, "col": unit}
                items.append(rec)
                break
            if u and not unit:
                unit = u
            items.append(rec)
        return {"items": items, "unit": unit}
    iid = str(req.get("id") or "")
    it = item(iid)
    if action == "probe" and it.manual is not None:    # DP-M2: where the sequential entry continues
        k, idx = int(req.get("sheet") or 0), int(req.get("idx") or 0)
        cells = it.manual._sheet(k)["cells"]
        down = req.get("dir") != "right"
        line = [(r if down else c) for (r, c) in cells if (c if down else r) == idx]
        hdr = cells.get((0, idx) if down else (idx, 0), "")
        import labtable as LT
        hnum = bool(hdr) and LT.number(hdr) is not None
        return {"next": max(line, default=0) + 1, "header": "" if hnum else hdr,
                "header_num": hnum}
    if it.manual is None:
        raise ValueError("Diese Tabelle ist eine Datei und lässt sich nicht bearbeiten – „Neue Messtabelle“ anlegen")
    try:
        with it.lock:
            if action == "write":
                k = int(req.get("sheet") or 0)
                before = it.manual.write(k, req.get("writes"))
                it.sheets[k] = it.manual.sheet(k)
                _persist_manual(iid, it)
                sh = it.sheets[k]
                cells = []
                for w in before:
                    r, c = w["r"], w["c"]
                    t = int(sh.typ[r, c]) if r < sh.rows and c < sh.cols else 0
                    cells.append({"r": r, "c": c, "t": t, "v": sh.display(r, c) if t else None})
                return {"rev": it.manual.rev, "sha256": it.sha256, "before": before, "cells": cells,
                        "sheet": sh.describe()}
            if action == "sheet":
                op = req.get("op")
                if op == "add":
                    k = it.manual.add_sheet(req.get("name"))
                elif op == "rename":
                    it.manual.rename_sheet(req.get("sheet"), str(req.get("name") or ""))
                    k = int(req.get("sheet") or 0)
                elif op == "remove":
                    it.manual.remove_sheet(req.get("sheet"))
                    k = 0
                else:
                    raise ValueError("unbekannte Blattaktion")
                it.sheets = it.manual.sheets_view()
                _persist_manual(iid, it)
                return {**describe(iid), "sheet": k}
    except ManualError as e:
        raise ValueError(str(e)) from None
    raise LookupError("unbekannte Aktion")


def unit_info(unit: str) -> dict:
    """DP-M3: is a unit readable, and which quantity kinds fit it (for the unit dialog)."""
    from labcalc import units as U
    from .recipe import _clean_unit, unit_problem
    u = _clean_unit(unit)[:30]
    msg = unit_problem(u) if u else None
    if msg:
        return {"unit": u, "ok": False, "msg": msg}
    _, dims, _ = U.parse_unit(u)
    ks = U.kinds_for_unit(u)                                              # U-01: most likely kind first (pH → pH-Wert)
    kinds = [{"key": k.key, "de": k.de, "en": k.en} for k in ks][:8]
    # same dimension and scale: the units to convert into (pH, dB, NTU … only into themselves)
    units = list(dict.fromkeys(x for k in ks for x in k.units if U.compatible(u, x)))[:40]
    return {"unit": u, "ok": True, "dims": U.dims_text(dims) or "1", "kinds": kinds, "units": units}


def ds_thumb(ds, n: int = 150) -> dict | None:
    """UI-18: small picture of a dataset for the box on the overview (shared with the import window, I-02)."""
    import labdataset
    return labdataset.thumb(ds, n)


def ds_route(action: str, req: dict) -> dict:
    """DP-M4/M5: save a prepared table as dataset (new version only on change), list, open, derive."""
    from . import datasets as D
    from . import recipe as RC
    import labdataset as DS
    envs = STATE.envs
    try:
        if action == "publish":
            iid, k = str(req.get("id") or ""), int(req.get("sheet") or 0)
            it, sh = item(iid), sheet_of(iid, k)
            steps = req.get("steps") or []
            if not isinstance(steps, list) or len(steps) > 500:
                raise ValueError("Rezept ungültig")
            tbl = RC.extract(sh, steps)
            rid = (envs.items.get(iid) or {}).get("raw")
            files = [{"name": it.fname, "sha256": it.sha256, "sheet": sh.name, "raw": rid,
                      "ranges": sorted({m["range"] for m in tbl["marks"] if m["kind"] == "data"})[:50]}]
            title = str(req.get("title") or it.name).strip()[:160] or it.name
            ds = RC.to_dataset(tbl, title, files, steps, __version__, source_row=bool(req.get("source_row")))
            res = D.publish(envs, D.producer(envs, __version__, iid, it.name, rid), ds, req.get("share") or None,
                            origin={"env": envs.eid, "item": iid, "sheet": k, "sheet_name": sh.name})
            try:
                th = ds_thumb(ds)
            except Exception:                                     # the picture is optional, the dataset is not
                th = None
            return {**res, "thumb": th} if isinstance(res, dict) and th else res
        if action == "list":
            return {"datasets": D.listing(envs), "env": envs.eid}
        sid = str(req.get("share") or "")
        if action == "open":
            ds, env = D.load(envs, sid, req.get("version"))
            name = f"{ds.header['title']} (v{env['version']})"[:120]
            data, fname = D.table_text(ds).encode("utf-8"), re.sub(r"[\\/:*?\"<>|]+", "_", name) + ".tsv"
            ref = {"share": sid, "version": env["version"]}
            if req.get("link"):                                   # opened through a connection from another environment
                ref["link"] = str(req["link"])[:80]
            old = str(req.get("item") or "")
            prev = ((envs.items.get(old) or {}).get("extra") or {}).get("dataset") or {} if old else {}
            if old and old in STATE.items and prev.get("share") == sid:     # the same table follows the new version
                with STATE.lock:
                    STATE.items[old] = Item(load_bytes(data, fname), data, fname, name, None)
                envs.replace_raw(old, data, fname, name)
                envs.set_extra(old, dataset=ref)
                return {"files": [describe(old)], "replaced": old}
            d = add_item(data, fname, name)
            envs.set_extra(d["id"], dataset=ref)
            return {"files": [describe(d["id"])]}
        if action == "preview":
            pds, penv = D.load(envs, sid, req.get("version"))
            if not req.get("ops") and isinstance(req.get("plot"), dict):     # graph before any step: the parent itself
                plot = _plot(pds, req["plot"])
                fig = _report_figure(pds, plot)                   # only here: with steps the graph is an unsaved result
                return {"bare": True, "plot": {**plot, "report": {"figure": fig, "version": penv["version"]}} if fig else plot}
            ds = D.derive(pds, req.get("ops"), str(req.get("title") or penv.get("title") or ""),
                          {"share": sid, "version": penv["version"]}, loader=lambda s2, v=None: D.load(envs, s2, v))
            from . import clean as C
            out = {"header": ds.header, "page": ds.page(0, 12), "steps": ds.header["provenance"].get("steps") or [],
                   "checks": C.checks(ds, _lang(req))}
            if _lang(req) == "en":                                # rule and reason of the first listed flags in English (stored flags keep one text)
                out["flags_en"] = [{"rule": C.en_text(f.get("rule") or ""), "reason": C.en_text(f.get("reason") or "")}
                                   for f in (ds.header.get("flags") or [])[:40]]
            if isinstance(req.get("plot"), dict):                 # the graph of one column (point exclusion)
                out["plot"] = _plot(ds, req["plot"])
            return out
        if action == "derive":
            return D.make_derived(envs, __version__, sid, req.get("ops"), str(req.get("title") or "").strip()[:160],
                                  str(req.get("mode") or "live"), req.get("target") or None, req.get("version"))
        if action == "refresh":                                   # pinned derived dataset → latest parent
            h = D.head(D.box(envs), sid) or {}
            d = h.get("derive")
            if not d:
                raise ValueError("Kein abgeleiteter Datensatz")
            return D.make_derived(envs, __version__, d["parent"], d.get("ops") or [], h.get("title") or "",
                                  str(req.get("mode") or d.get("mode") or "pin"), sid)
        if action == "delete":
            b = D.box(envs)
            h = D.head(b, sid)
            if not h or (h.get("producer") or {}).get("module") != D.MODULE:
                raise ValueError("Nur eigene Datensätze lassen sich löschen")
            b.delete(sid)
            return {"ok": True}
        if action == "checks":                                    # DP-08: check chips of a dataset
            from . import clean as C
            ds, env = D.load(envs, sid, req.get("version"))
            steps = [s for p in _prov_chain(ds.header.get("provenance") or {}) for s in (p.get("steps") or [])]
            return {"checks": C.checks(ds, _lang(req)), "version": env["version"], "steps": steps,
                    "flags": len(ds.header.get("flags") or [])}
        if action == "export":                                    # DP-10: CSV, XLSX (+ Protokoll), JSON, Parquet
            import base64
            from . import export as X
            ds, env = D.load(envs, sid, req.get("version"))
            fmt = str(req.get("format") or "csv")
            if fmt not in X.FORMATS:
                raise ValueError(f"Format „{fmt}“ unbekannt (csv, xlsx, json, parquet)")
            preset = str(req.get("csv") or "plain")
            data, mime = X.export(ds, fmt, describe_step, flags=req.get("flags", True) is not False, preset=preset, lang=_lang(req))
            stem = labfs.safe_name(f"{ds.header['title']}_v{env['version']}", maxlen=100)
            return {"data": base64.b64encode(data).decode("ascii"), "mime": mime, "filename": stem + X.FORMATS[fmt][1],
                    "bytes": len(data)}
    except (D.DeriveError, DS.DatasetError, RC.RecipeError) as e:
        raise ValueError(str(e)) from None
    raise LookupError("unbekannte Aktion")


def _lang(req) -> str:
    return "en" if str((req or {}).get("lang") or "").lower().startswith("en") else "de"


PLOT_CAP = 20000                                  # points sent to the page graph; a longer column is thinned


def plot_series(ds, xkey, ykey, cap: int = PLOT_CAP) -> dict:
    """One column against another (or against the row number when `xkey` is empty) for the point-exclusion graph.
    `row` holds the 0-based row of every point in the dataset (a thinned series keeps first, last, min/max per section
    and every flagged row); `ex` is 1 for a row excluded by a recorded step, `fl` 1 for a flagged one."""
    from . import bundle as B
    cols = {c["key"]: c for c in ds.columns if c.get("dtype") == "number"}
    if ykey not in cols or (xkey and xkey not in cols):
        raise ValueError("Spalte für die Grafik nicht gefunden")
    y = np.asarray(ds.data[ykey], float)
    x = np.asarray(ds.data[xkey], float) if xkey else np.arange(1, ds.rows + 1, dtype=float)
    flags = ds.header.get("flags") or []
    flagged = {int(f["row"]) for f in flags}
    used = ds.used_mask()
    sel = B.thin_index(y, keep=sorted(flagged)[:2000], cap=cap)
    rows = np.arange(ds.rows) if sel is None else sel

    def lst(a):
        return [float(v) if math.isfinite(float(v)) else None for v in a]
    return {"x": xkey or "", "y": ykey, "rows": [int(r) for r in rows], "xv": lst(x[rows]), "yv": lst(y[rows]),
            "ex": [0 if used[r] else 1 for r in rows], "fl": [1 if int(r) in flagged else 0 for r in rows],
            "total": int(ds.rows), "thinned": sel is not None}


def _plot(ds, spec: dict) -> dict:
    """The graph must not take the whole preview down: a column that is gone in the result is reported inside `plot`."""
    try:
        return plot_series(ds, spec.get("x") or "", spec.get("y"))
    except ValueError as e:
        return {"error": str(e)}


def _report_figure(ds, plot: dict) -> str:
    """The report figure that shows the same as this graph of a published dataset: "vorschau" when the graph has the
    figure's x column and the figure's only y column. Other columns, or a figure with several y columns, match none."""
    from . import bundle as B
    picked = B.plot_columns(ds) if "error" not in plot else None
    if not picked:
        return ""
    xc, ys = picked
    return "vorschau" if plot.get("x") == xc["key"] and [c["key"] for c in ys] == [plot.get("y")] else ""


def _prov_chain(prov: dict) -> list[dict]:
    out, p = [], prov
    while isinstance(p, dict) and p:
        out.append(p)
        p = p.get("parent_provenance")
    return list(reversed(out))


def tpl_route(action: str, req: dict) -> dict:
    """DP-09: reading templates (recipe + anchors) and batches over several loaded files."""
    from . import datasets as D
    from . import recipe as RC
    from . import templates as T
    import labdataset as DS
    store = T.Store(STATE.out_root)
    try:
        if action == "list":
            return {"templates": [{k: t.get(k) for k in ("id", "name", "source", "saved", "anchors")} | {"steps": len(t["steps"])}
                                  for t in store.list()]}
        if action == "delete":
            store.delete(str(req.get("template") or ""))
            return {"ok": True}
        if action == "save":
            iid, k = str(req.get("id") or ""), int(req.get("sheet") or 0)
            it, sh = item(iid), sheet_of(iid, k)
            rec = store.save(sh, req.get("steps") or [], req.get("name"), {"file": it.name, "sheet": sh.name},
                             req.get("template") or None)
            return {"template": rec}
        tpl = store.get(str(req.get("template") or ""))
        if action in ("check", "apply"):
            iid, k = str(req.get("id") or ""), int(req.get("sheet") or 0)
            sh = sheet_of(iid, k)
            if action == "check":
                return {"problems": T.check(sh, tpl)}
            try:
                steps = T.apply(sh, tpl)
                RC.extract(sh, steps)
            except T.TemplateError as e:
                return {"error": str(e), "problems": e.problems}
            return {"steps": steps}
        if action == "batch":
            mode = "combined" if req.get("mode") == "combined" else "each"
            items = req.get("items") or []
            if not isinstance(items, list) or not items or len(items) > 200:
                raise ValueError("Dateien wählen (höchstens 200)")
            results, parts, files = [], [], []
            for x in items:
                iid, k = str((x or {}).get("id") or ""), int((x or {}).get("sheet") or 0)
                it, sh = item(iid), sheet_of(iid, k)
                rec = {"id": iid, "name": it.name, "sheet": k}
                try:
                    steps = T.apply(sh, tpl)
                    tbl = RC.extract(sh, steps)
                except (T.TemplateError, RC.RecipeError) as e:
                    results.append({**rec, "ok": False, "error": str(e), "problems": getattr(e, "problems", [])})
                    continue
                rid = (STATE.envs.items.get(iid) or {}).get("raw")
                fi = {"name": it.fname, "sha256": it.sha256, "sheet": sh.name, "raw": rid,
                      "ranges": sorted({m["range"] for m in tbl["marks"] if m["kind"] == "data"})[:50]}
                rec.update(ok=True, steps=steps, rows=tbl["rows"])
                if mode == "each":
                    title = f"{tpl['name']} – {it.name}"[:160]
                    prev = (((STATE.envs.items.get(iid) or {}).get("extra") or {}).get("batch") or {}).get(tpl["id"])
                    try:
                        ds = RC.to_dataset(tbl, title, [fi], steps, __version__)
                        p = D.publish(STATE.envs, D.producer(STATE.envs, __version__, iid, it.name, rid), ds, prev,
                                      origin={"env": STATE.envs.eid, "item": iid, "sheet": k, "sheet_name": sh.name,
                                              "template": tpl["id"]})
                    except DS.DatasetError as e:
                        rec.update(ok=False, error=str(e))
                    else:
                        STATE.envs.set_extra(iid, batch={**((((STATE.envs.items.get(iid) or {}).get("extra") or {})
                                                              .get("batch")) or {}), tpl["id"]: p["share"]})
                        rec.update(share=p["share"], version=p["version"], unchanged=p["unchanged"], title=title)
                else:
                    parts.append((it.name, tbl))
                    files.append(fi)
                results.append(rec)
            out = {"results": results, "mode": mode}
            if mode == "combined" and parts:
                tbl = T.combine(parts, str(req.get("title") or tpl["name"]))
                title = str(req.get("title") or f"{tpl['name']} ({len(parts)} Dateien)").strip()[:160]
                ds = RC.to_dataset(tbl, title, files, tpl["steps"], __version__)
                p = D.publish(STATE.envs, D.producer(STATE.envs, __version__, None, title), ds, req.get("share") or None,
                              origin={"env": STATE.envs.eid, "template": tpl["id"], "combined": True})
                out["combined"] = {"share": p["share"], "version": p["version"], "unchanged": p["unchanged"],
                                   "rows": ds.rows, "title": title, "notes": tbl["notes"][:10]}
            return out
    except T.TemplateError as e:
        raise ValueError(str(e)) from None
    except (DS.DatasetError, RC.RecipeError) as e:
        raise ValueError(str(e)) from None
    raise LookupError("unbekannte Aktion")


def env_default_report(_stored, _client, eid: str) -> dict | None:
    """Bericht einer Umgebung = ihr neuester veröffentlichter Datensatz (neueste Version, folgt der Quelle)."""
    mine = [d for d in STATE.envs.datasets()["datasets"]
            if (d.get("producer") or {}).get("module") == "datenaufbereitung" and (d.get("producer") or {}).get("env") == eid]
    if not mine:
        return None
    d = max(mine, key=lambda x: str(x.get("modified") or ""))
    return {"share": d["id"], "version": d.get("latest"), "mode": "live", "include": {}, "title": d.get("title")}


def bundle_route(action: str, req: dict) -> dict:
    """DP-10: report bundle of a dataset (share + version).

    Refresh (rebuild) follows the mode stored in the request: "pin" (default, also for bundles made before the mode
    existed) rebuilds the same version – the dataset kept in the bundle, else that version from the active project;
    "live" loads the newest version of the share from the active project and says in the summary and the methods
    text when it moved (if the share cannot be read there, the kept version is used and that is said instead)."""
    from . import bundle as B
    from . import datasets as D
    import labdataset as DS
    if action == "rebuild":
        src = req.get("source") or {}
        old = src.get("request") or {}
        request = {**old, **{k: v for k, v in req.items() if k != "source"}}
        mode = "live" if old.get("mode") == "live" else "pin"
        sid = str(old.get("share") or "")
        ds, meta, note = None, None, ""
        if mode == "live" and sid:
            try:
                ds, env = D.load(STATE.envs, sid, None)
                meta = {"share": sid, "version": env["version"]}
                if old.get("version") is not None and env["version"] != old.get("version"):
                    note = (f"Aktualisiert: Datensatz {sid} von Version {old.get('version')} auf die neueste Version "
                            f"{env['version']} (Bericht folgt der neuesten Version)")
            except (EnvError, DS.DatasetError, ValueError, KeyError, OSError) as e:
                ds, note = None, (f"Neueste Version von {sid} nicht lesbar ({e}); Version {old.get('version')} "
                                  f"beibehalten")
        if ds is None:
            ds = B.rebuild_dataset(src)
            if ds is None:
                ds, env = D.load(STATE.envs, sid, old.get("version"))
                meta = {"share": old.get("share"), "version": env["version"]}
            else:
                meta = {"share": old.get("share"), "version": old.get("version")}
        request["mode"] = mode
        return B.build(ds, meta, request, describe_step, note=note)
    sid = str(req.get("share") or "")
    if not sid:
        raise ValueError("Kein Datensatz gewählt")
    ds, env = D.load(STATE.envs, sid, req.get("version"))
    # styles and preview: the hub's figure styles and the drawing of one figure for the module's own plot (labbundle)
    request = {k: req.get(k) for k in ("lang", "include", "title", "slug", "device", "styles", "preview") if req.get(k) is not None}
    request["mode"] = "live" if req.get("mode") == "live" else "pin"
    return B.build(ds, {"share": sid, "version": env["version"]}, request, describe_step)


def stats(sh, ranges) -> dict:
    """Counts and sums of a selection (status bar): cells, numbers, texts that read as numbers, empty, errors."""
    from .sheet import EMPTY, ERROR, FORMULA, NUM, TEXT
    mask = np.zeros(sh.typ.shape, bool)
    for g in list(ranges)[:50]:
        try:
            r0, c0, r1, c1 = (int(g[k]) for k in ("r0", "c0", "r1", "c1"))
        except (KeyError, TypeError, ValueError):
            raise ValueError("Bereich ungültig") from None
        r0, r1 = sorted((r0, r1))
        c0, c1 = sorted((c0, c1))
        mask[max(r0, 0):r1 + 1, max(c0, 0):c1 + 1] = True
    t = sh.typ[mask]
    x = sh.num[mask][t == NUM]
    return {"cells": int(mask.sum()), "numbers": int(x.size), "empty": int((t == EMPTY).sum()),
            "text": int((t == TEXT).sum()), "text_numbers": int(((t == TEXT) & np.isfinite(sh.num[mask])).sum()),
            "errors": int((t == ERROR).sum()), "formulas": int((t == FORMULA).sum()),
            **({"sum": float(x.sum()), "mean": float(x.mean()), "min": float(x.min()), "max": float(x.max())} if x.size else {})}


def repeat_values(sh, ranges) -> list[float]:
    """Numbers of a selection, row by row (a column or a range of repeated readings)."""
    from .sheet import NUM
    out = []
    for g in list(ranges)[:50]:
        try:
            r0, c0, r1, c1 = (int(g[k]) for k in ("r0", "c0", "r1", "c1"))
        except (KeyError, TypeError, ValueError):
            raise ValueError("Bereich ungültig") from None
        r0, r1 = sorted((max(r0, 0), max(r1, 0)))
        c0, c1 = sorted((max(c0, 0), max(c1, 0)))
        typ, num = sh.typ[r0:r1 + 1, c0:c1 + 1], sh.num[r0:r1 + 1, c0:c1 + 1]
        out += [float(x) for x in num[(typ == NUM) & np.isfinite(num)].ravel().tolist()]
        if len(out) > 10000:
            raise ValueError("Wiederholmessung: höchstens 10 000 Werte")
    return out


def repeat_route(req: dict) -> dict:
    """Wiederholmessung: mean, s, u = s/√n, ν = n − 1 of the numbers in a selection (type A)."""
    from . import uncert as UC
    sh = sheet_of(req.get("id"), req.get("sheet"))
    try:
        r = UC.repeats(repeat_values(sh, req.get("ranges") or []))
    except UC.UncColError as e:
        raise ValueError(str(e)) from None
    r.pop("values")
    return r


def recipe_route(action: str, req: dict) -> dict:
    """DP-05: first guess, preview of the extracted long table, check as a dataset."""
    from . import recipe as RC
    iid, k = req.get("id"), int(req.get("sheet") or 0)
    sh = sheet_of(iid, k)
    if action == "guess":
        region = str(req.get("range") or "")[:40] or None        # DP-11: read only the selected area (a block lower down)
        steps = RC.guess(sh, loose=bool(sh.meta.get("manual")), region=region)
        ec = RC.echem_of(sh, steps)                              # EC-10: what the first guess recognised
        return {"steps": steps, "describe": [describe_step(s) for s in steps], "title": RC.title_of(sh, steps),
                **({"echem": {"kind": ec["kind"], "text": list(RC.EC_KINDS.get(ec["kind"], RC.EC_KINDS[""])),
                              "technique": ec["technique"], "n": len(ec["cols"])}} if ec else {})}
    steps = req.get("steps") or []
    if not isinstance(steps, list) or len(steps) > 500:
        raise ValueError("Rezept ungültig")
    try:
        tbl = RC.extract(sh, steps)
    except RC.RecipeError as e:
        return {"error": str(e), "describe": [describe_step(s) for s in steps]}
    if action == "extract":
        out = RC.preview(tbl, int(req.get("n") or 50))
        out["describe"] = [describe_step(s) for s in steps]
        return out
    if action == "dataset":
        import labdataset as DS
        it = item(iid)
        files = [{"name": it.fname, "sha256": it.sha256, "sheet": sh.name,
                  "ranges": sorted({m["range"] for m in tbl["marks"] if m["kind"] == "data"})[:50],
                  "raw": (STATE.envs.items.get(iid) or {}).get("raw")}]
        try:
            ds = RC.to_dataset(tbl, str(req.get("title") or it.name), files, steps, __version__,
                               source_row=bool(req.get("source_row")))
        except DS.DatasetError as e:
            return {"error": str(e)}
        return {"header": ds.header, "page": ds.page(0, 20)}
    raise LookupError("unbekannte Aktion")


_ROLE_DE = {"x": "x", "y": "y", "uncertainty": "Unsicherheit", "group": "Gruppe", "label": "Beschriftung",
            "condition": "Bedingung", "ignore": "ignorieren", "": "ohne Rolle"}
_ROLE_EN = {"x": "x", "y": "y", "uncertainty": "uncertainty", "group": "group", "label": "label",
            "condition": "condition", "ignore": "ignore", "": "no role"}


def describe_step(s: dict, lang: str = "de") -> str:
    """One line per recipe step for the page and the methods text (German or English)."""
    op = (s or {}).get("op")
    de = lang != "en"
    lines = lambda xs: ", ".join(str(int(x) + 1) for x in xs)  # noqa: E731
    if op == "block":
        return (f"Datenblock {s.get('range')}" if de else f"Data block {s.get('range')}")
    if op == "header":
        if s.get("lines"):
            return f"Kopfzeile(n) {lines(s['lines'])}" if de else f"Header row(s) {lines(s['lines'])}"
        return "Keine Kopfzeile" if de else "No header row"
    if op == "units":
        if s.get("line") is not None:
            return f"Einheitenzeile {int(s['line']) + 1}" if de else f"Units row {int(s['line']) + 1}"
        return "Keine Einheitenzeile" if de else "No units row"
    if op == "skip":
        return (f"Zeile(n) {lines(s.get('lines') or [])} überspringen (umschalten)" if de
                else f"Skip row(s) {lines(s.get('lines') or [])} (toggle)")
    if op == "role":
        names = _ROLE_DE if de else _ROLE_EN
        if de:
            of = f" von Spalte {int(s['of']) + 1}" if s.get("of") is not None else ""
            return f"Spalte {int(s.get('series', 0)) + 1} im Block: {names.get(s.get('role'), s.get('role'))}{of}"
        of = f" of column {int(s['of']) + 1}" if s.get("of") is not None else ""
        return f"Column {int(s.get('series', 0)) + 1} in the block: {names.get(s.get('role'), s.get('role'))}{of}"
    if op == "meta":
        if de:
            return (f"Metadatenzelle {s.get('cell')}" + (f" als „{s['name']}“" if s.get("name") else "")
                    + (f" [{s['unit']}]" if s.get("unit") else "") + (" (Spalte)" if s.get("as") == "column" else " (Bedingung)"))
        return (f"Metadata cell {s.get('cell')}" + (f" as “{s['name']}”" if s.get("name") else "")
                + (f" [{s['unit']}]" if s.get("unit") else "") + (" (column)" if s.get("as") == "column" else " (condition)"))
    if op == "meta_remove":
        return f"Metadatenzelle {s.get('cell')} entfernt" if de else f"Metadata cell {s.get('cell')} removed"
    if op == "repeat":
        if de:
            d = "nach rechts" if s.get("dir") != "down" else "nach unten"
            n = f"{s['count']}×" if s.get("count") else "bis leer"
            return f"Block wiederholt sich {d} alle {s.get('step')} ({n})" + (f", Beschriftung {s['label']}" if s.get("label") else "")
        d = "to the right" if s.get("dir") != "down" else "downwards"
        n = f"{s['count']} times" if s.get("count") else "until empty"
        return f"Block repeats {d} every {s.get('step')} ({n})" + (f", label {s['label']}" if s.get("label") else "")
    if op == "repeat_off":
        return "Keine Wiederholung" if de else "No repetition"
    if op == "wide":
        return (f"Breit → lang: Spalten {lines(s.get('series') or [])} → „{s.get('name')}“ mit „{s.get('cond')}“" if de
                else f"Wide → long: columns {lines(s.get('series') or [])} → “{s.get('name')}” with “{s.get('cond')}”")
    if op == "wide_off":
        return "Breit → lang aus" if de else "Wide → long off"
    if op == "transpose":
        if s.get("on", True):
            return "Zeilen und Spalten getauscht" if de else "Rows and columns swapped"
        return "Nicht getauscht" if de else "Not swapped"
    if op == "unit":
        if de:
            return f"Einheit {s.get('unit')} für {s.get('range')}" if s.get("unit") else f"Einheit für {s.get('range')} entfernt"
        return f"Unit {s.get('unit')} for {s.get('range')}" if s.get("unit") else f"Unit for {s.get('range')} removed"
    if op == "name":
        return f"Name „{s.get('name')}“ für {s.get('range')}" if de else f"Name “{s.get('name')}” for {s.get('range')}"
    if op == "colprop":
        parts = []
        if s.get("symbol") is not None:
            parts.append((f"Symbol {s['symbol']}" if s.get("symbol") else "ohne Symbol") if de
                         else (f"symbol {s['symbol']}" if s.get("symbol") else "no symbol"))
        if s.get("kind") is not None:
            parts.append((f"Grösse {s['kind']}" if s.get("kind") else "Grösse automatisch") if de
                         else (f"quantity {s['kind']}" if s.get("kind") else "quantity automatic"))
        if s.get("time"):
            if s["time"] == "elapsed":
                parts.append(("Datum/Zeit als Zeitspanne" + (f" in {s['time_unit']}" if s.get("time_unit") else "")) if de
                             else ("date/time as elapsed time" + (f" in {s['time_unit']}" if s.get("time_unit") else "")))
            else:
                parts.append("Datum/Zeit als Rohwert" if de else "date/time as raw value")
        if de:
            return f"Spalte {int(s.get('series', 0)) + 1} im Block: " + ", ".join(parts or ["Eigenschaften"])
        return f"Column {int(s.get('series', 0)) + 1} in the block: " + ", ".join(parts or ["properties"])
    return str(op)

def unit_kinds() -> list[dict]:
    """Quantity kinds with their units (labcalc, as in the Rechner) – suggestions for every unit field."""
    from labcalc import units as U
    return [{"key": k.key, "de": k.de, "en": k.en, "si": k.si, "dims": U.dims_text(k.dims) or "1", "units": list(k.units)}
            for k in U.KINDS.values() if not k.key.startswith("dim:") and k.units]


LIBRARY_ERROR: list = [None]          # text of the last failed library sync (unreadable file, clashing own unit) or None


def _sync_library():
    """Bring the library's own units and constants into this process; remember a failure for `meta`."""
    if STATE is not None:
        LIBRARY_ERROR[0] = lablib.sync_quiet(STATE.out_root)


def meta_payload() -> dict:
    return {"version": __version__, "accept": ACCEPT, "out_root": str(STATE.out_root),
            "window": {"rows": MAX_WINDOW[0], "cols": MAX_WINDOW[1]}, "kinds": unit_kinds(),
            "library_error": LIBRARY_ERROR[0],            # older flat text; the page prefers library_sync
            "library_sync": lablib.sync_status(STATE.out_root)}


class Handler(labserve.ModuleHandler):
    server_version = "FolioDaten/0.5"
    module_id = "datenaufbereitung"
    static_dir = STATIC
    errors = ((ReadError, 400), (EnvError, 400))
    drop_private = True
    max_upload = MAX_FILE

    def before(self, method, path, query):
        """Own units, constants and materials of the library are known before every route (unit dialog, recipes, ...)."""
        if method == "POST" or path == "/api/meta":
            _sync_library()

    def get(self, path, query):
        if path == "/api/meta":
            return meta_payload()
        return None

    def post(self, p, qs):
        if p == "/api/load":
            name = (qs.get("name", ["Tabelle.csv"])[0])[:200]
            opts = _opts({k: (qs.get(k) or [None])[0] for k in IMPORT_KEYS})
            return {"files": [add_item(self.body(), name, opts=opts)]}
        if p == "/api/paste":
            req = self.json()
            text = str(req.get("text") or "")
            if not text.strip():
                raise ValueError("Nichts eingefügt")
            name = re.sub(r"[\\/:*?\"<>|]+", "_", str(req.get("name") or "Eingefügt").strip())[:80] or "Eingefügt"
            return {"files": [add_item(text.encode("utf-8"), name + ".tsv", name, opts=_opts(req))]}
        if p == "/api/reread":                              # import options: read the same file again
            return reread(self.json())
        if p == "/api/remove":
            iid = str(self.json().get("id"))
            with STATE.lock:
                STATE.items.pop(iid, None)
            STATE.envs.forget(iid)
            return {"ok": True}
        if p == "/api/rename":
            req = self.json()
            it = item(req.get("id"))
            it.name = (str(req.get("name") or "") or it.name).strip()[:120]
            STATE.envs.set_name(str(req.get("id")), it.name)
            return {"ok": True, "name": it.name}
        if p == "/api/file":
            return describe(self.json().get("id"))
        if p == "/api/cells":
            req = self.json()
            sh = sheet_of(req.get("id"), req.get("sheet"))
            r0, c0 = int(req.get("r0") or 0), int(req.get("c0") or 0)
            r1 = min(int(req.get("r1") if req.get("r1") is not None else r0 + 100), r0 + MAX_WINDOW[0])
            c1 = min(int(req.get("c1") if req.get("c1") is not None else c0 + 30), c0 + MAX_WINDOW[1])
            return sh.window(r0, r1, c0, c1)
        if p == "/api/unit":
            return unit_info(str(self.json().get("unit") or ""))
        if p.startswith("/api/manual/"):
            return manual_route(p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/ds/"):
            action = p.rsplit("/", 1)[1]
            if action in ("preview", "derive", "refresh", "publish"):    # own instruments of the suite for "unc" steps
                import labunc
                labunc.load_own(STATE.envs)
            return ds_route(action, self.json())
        if p == "/api/repeat":
            return repeat_route(self.json())
        if p.startswith("/api/unc/"):                       # measurement uncertainty: instruments, preview, methods
            import labunc
            return labunc.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/recipe/"):
            return recipe_route(p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/tpl/"):
            return tpl_route(p.rsplit("/", 1)[1], self.json())
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            import labunc
            labunc.load_own(STATE.envs)
            return bundle_route("rebuild" if p.endswith("rebuild") else "build", self.json())
        if p == "/api/stats":
            req = self.json()
            return stats(sheet_of(req.get("id"), req.get("sheet")), req.get("ranges") or [])
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), reload_env)
        if p.startswith("/api/index/"):
            import labindex
            return labindex.route(STATE.envs, "datenaufbereitung", __version__, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/prov/"):
            import labprov
            return labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        return None


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Datenaufbereitung, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8774, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    # Der Bericht eines Datensatzes hängt nur an Freigabe und Version (projektweit), nicht an Dateien der Umgebung
    STATE.envs.env_bundle = lambda _stored, report, lang: bundle_route("bundle", {**report, "lang": lang})
    STATE.envs.env_default_report = env_default_report
    return labserve.serve(Handler, port=a.port, name="Datenaufbereitung", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())