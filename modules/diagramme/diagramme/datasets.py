"""Dataset binding: read shared datasets live or pinned, and publish a table with its derived columns as a new dataset.

A dataset is read through the share, never changed, and never stored in the plot document. A report keeps a compressed
snapshot of what it drew, so a Refresh still works when the share is gone (with a warning).
"""
from __future__ import annotations

import gzip
import json

import labdataset as DS
import labshare
import numpy as np
from labproject import EnvError

from .messages import DiagError, Notes
from .tables import Table

MODULE = "diagramme"
RECIPIENTS = ["datenaufbereitung", "rechner", "elementrechner", "tga", "ftir", MODULE]
SNAPSHOT = "snapshots.json.gz"


def loader(envs, snapshots: dict | None = None, notes: Notes | None = None):
    """`loader(src, table)` for `tables.resolve`: the dataset's columns, values, used rows and version information. Excluded
    rows stay in the table and are marked as not used. With `snapshots`, a share that cannot be read falls back to the
    report's snapshot and says so."""

    def load(src: dict, t: dict):
        sid = src.get("dataset") or ""
        snap = (snapshots or {}).get(t["id"])
        try:
            if not sid:
                raise EnvError("Datensatz nicht verfügbar")
            ds, env, latest = labshare.open_dataset(envs, MODULE, sid, src.get("mode") or "live", src.get("version"))
        except (EnvError, DS.DatasetError, ValueError, KeyError, OSError) as e:
            if snap is None:
                raise ValueError(str(e)) from None
            if notes is not None:
                ver = snap["info"].get("version")
                notes.add(f"Tabelle „{t['name'] or t['id']}“: Datensatz {sid} nicht lesbar; gespeicherte Version {ver} verwendet.",
                          f"Table “{t['name'] or t['id']}”: dataset {sid} not readable; stored version {ver} used.", t["id"])
            return from_snapshot(snap)
        cols = [{"key": c["key"], "name": c.get("name") or c["key"], "unit": c.get("unit") or "", "dtype": c.get("dtype") or "number",
                 "u": c.get("u") or None} for c in ds.columns]
        data = {c["key"]: ds.data[c["key"]] for c in ds.columns}
        info = {"type": "dataset", "dataset": sid, "version": env.get("version"), "latest": latest, "title": ds.header.get("title"),
                "mode": src.get("mode") or "live", "newer": bool(latest and env.get("version") and latest > env["version"]),
                "excluded": int((~ds.used_mask()).sum())}
        if info["newer"] and notes is not None:
            notes.add(f"Tabelle „{t['name'] or t['id']}“: neuere Version {latest} verfügbar (verwendet: {env.get('version')}).",
                      f"Table “{t['name'] or t['id']}”: newer version {latest} available (used: {env.get('version')}).", t["id"])
        return cols, data, ds.used_mask(), info
    return load


# ------------------------------------------------------------------------------ snapshots for Refresh
def snapshot_bytes(doc: dict, tabs: dict) -> bytes | None:
    """The dataset tables as drawn, gzip-compressed JSON. None when the document has no dataset table."""
    out = {}
    for t in doc["tables"]:
        if (t.get("source") or {}).get("type") != "dataset":
            continue
        tab = tabs.get(t["id"])
        if tab is None or not tab.n or tab.info.get("type") != "dataset":
            continue
        keys = [c for c in tab.cols if not c.get("derived") and not c.get("formula") and c["key"] in tab.data]
        vals = {}
        for c in keys:
            a = tab.data[c["key"]]
            vals[c["key"]] = a.tolist() if a.dtype.kind == "U" else [None if x != x else x for x in a.tolist()]
        out[t["id"]] = {"columns": [{k: c.get(k) for k in ("key", "name", "unit", "dtype", "u")} for c in keys], "data": vals,
                        "used": tab.used.astype(int).tolist(), "info": tab.info}
    if not out:
        return None
    return gzip.compress(json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"), 6)


def read_snapshots(raw: bytes | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(gzip.decompress(raw).decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return {}
    return data if isinstance(data, dict) else {}


def from_snapshot(snap: dict):
    cols = snap["columns"]
    data = {}
    for c in cols:
        vals = snap["data"][c["key"]]
        data[c["key"]] = np.asarray(vals, dtype=str) if c.get("dtype") == "text" else np.asarray(vals, dtype=float)
    return cols, data, np.asarray(snap["used"], dtype=bool), {**snap.get("info", {}), "snapshot": True}


# ------------------------------------------------------------------------------ publish
def to_dataset(tab: Table, title: str, keys=None, source: dict | None = None, version: str = "") -> DS.Dataset:
    """The table (with its derived columns) as a checked dataset. Excluded rows stay, as excluded rows."""
    wanted = [c for c in tab.cols if c["key"] in tab.data and (not keys or c["key"] in keys)]
    if not wanted:
        raise DiagError("Keine Spalten zum Veröffentlichen gewählt.", "No columns chosen to publish.")
    have = {c["key"] for c in wanted}
    columns = []
    for c in wanted:
        a = tab.data[c["key"]]
        rec = {"key": c["key"], "name": c.get("name") or c["key"], "unit": c.get("unit") or "", "dtype": c.get("dtype") or "number"}
        if rec["dtype"] == "number":
            a = np.where(np.isinf(a.astype(float)), np.nan, a.astype(float))
        if c.get("u") and c["u"] in have and c["u"] != c["key"]:
            rec["u"] = c["u"]
        rec["values"] = a
        columns.append(rec)
    formulas = [{"key": c["key"], "name": c.get("name"), "formula": next((d["formula"] for d in (source or {}).get("derived") or []
                                                                         if d["key"] == c["key"]), None)}
                for c in wanted if c.get("derived")]
    prov = {"module_version": version, "derived_in": "diagramme", "recipe": [{"op": "formula", **f} for f in formulas]}
    src = (source or {}).get("source") or {}
    if src.get("type") == "dataset":
        prov["derived_from"] = {"share": src.get("dataset"), "version": tab.info.get("version")}
    flags = [{"row": int(i), "code": "excluded", "excluded": True, "reason": "excluded in source"} for i in np.nonzero(~tab.used)[0][:100_000]]
    try:
        return DS.from_columns(title, columns, provenance=prov, flags=flags)
    except DS.DatasetError as e:
        raise DiagError(f"Datensatz nicht gültig: {e}", f"Dataset not valid: {e}") from None


def publish(envs, tab: Table, t: dict, title: str, keys=None, share_id: str | None = None, version: str = "") -> dict:
    title = str(title or tab.name or "Tabelle")[:160]
    ds = to_dataset(tab, title, keys, t, version)
    envs.ensure()
    box = labshare.Sharebox(envs.suite, envs.project)
    producer = {"module": MODULE, "env": envs.eid, "env_name": None, "item": t["id"], "item_name": tab.name, "module_version": version,
                "raw": None}
    try:
        env = box.publish_dataset(producer, title, ds, RECIPIENTS, share_id=share_id or None)
    except (EnvError, ValueError, OSError) as e:
        raise DiagError(f"Veröffentlichen fehlgeschlagen: {e}", f"Publishing failed: {e}") from None
    return {"share": env["id"], "version": env["version"], "title": title, "rows": ds.rows, "columns": [c["key"] for c in ds.columns]}
