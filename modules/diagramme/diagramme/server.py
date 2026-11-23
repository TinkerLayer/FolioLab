"""HTTP server of the Diagramme module. Every route with request and answer is in README.md."""
from __future__ import annotations

import argparse
import base64
import io
import re
from pathlib import Path

import labdataset as DS
import labserve
import labtable
from labproject import EnvError, ModuleEnvs

from . import __version__
from . import bundle as B
from . import datasets as DT
from . import doc as D
from . import export as X
from . import figure as F
from . import fits as FT
from . import formula as FX
from . import messages as MSG
from . import script as SC
from . import tables as T
from .messages import DiagError, Notes

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
MAX_UPLOAD = 60 << 20
MAX_JSON = 120 << 20
MAX_PARSE_ROWS = D.LIMITS["rows"]


class State:
    def __init__(self, out_root):
        self.out_root = Path(out_root)
        self.envs = ModuleEnvs(self.out_root, DT.MODULE)
        self.store = SC.Store(self.out_root)


STATE: State | None = None


def _lang(req: dict) -> str:
    return "en" if req.get("lang") == "en" else "de"


def _doc(req: dict, notes: Notes) -> dict:
    return D.normalise(req.get("doc"), notes)


def _resolve(doc: dict, notes: Notes) -> dict:
    return T.resolve(doc, DT.loader(STATE.envs, None, notes), notes)


def _table_info(tabs: dict) -> dict:
    return {k: {"id": t.id, "name": t.name, "rows": t.n, "columns": t.cols, "excluded": int((~t.used).sum()), "source": t.info}
            for k, t in tabs.items()}


# ------------------------------------------------------------------------------ meta
def meta() -> dict:
    import lablib
    return {
        "version": __version__, "schema": D.SCHEMA, "out_root": str(STATE.out_root), "limits": D.LIMITS, "panel_kinds": D.PANEL_KINDS,
        "layer_types": D.LAYER_TYPES, "layers_3d": D.LAYERS_3D, "layers_polar": D.LAYERS_POLAR, "layers_ternary": D.LAYERS_TERNARY,
        "ops": D.OPS, "scales": D.SCALES, "tick_formats": D.TICK_FORMATS, "note_kinds": D.NOTE_KINDS, "note_coords": D.NOTE_COORDS,
        "legend_locs": D.LEGEND_LOCS, "script_modes": D.SCRIPT_MODES, "fit_models": D.FIT_MODELS, "markers": D.MARKERS,
        "linestyles": D.LINESTYLES, "formula_functions": sorted(FX.ALLOWED), "export_formats": list(X.MIME),
        "palettes": [{"id": k, "colors": v, "label": F.PALETTE_LABELS[k][0], "label_en": F.PALETTE_LABELS[k][1]} for k, v in F.PALETTES.items()],
        "presets": [{"id": k, "label": v["label"][0], "label_en": v["label"][1]} for k, v in F.PRESETS.items()],
        "fit_params": {m: _fit_params(m) for m in D.FIT_MODELS if m != "custom"},
        "library_sync": lablib.sync_status(STATE.out_root),
    }


def _fit_params(model: str) -> dict:
    m = FT.make_model({"model": model, "degree": 2})
    return {"params": m.params, "equation": m.eq, "tex": m.tex}


# ------------------------------------------------------------------------------ rendering
def render_route(req: dict) -> dict:
    notes = Notes()
    doc = _doc(req, notes)
    lang = _lang(req)
    fmt = req.get("format") if req.get("format") in ("png", "svg") else "png"
    dpi = req.get("dpi") or min(doc["figure"]["dpi"], 150)
    tabs = _resolve(doc, notes)
    out = F.render(doc, None, lang, fmt, dpi, notes, hit=True, tabs=tabs)
    image, script = out["image"], None
    state = X._script_state(doc, STATE.store)
    if state == "refused":
        X.refused_note(notes)
        script = {"state": "refused", "sha256": SC.digest(doc["script"]["code"])}
    elif state == "approved" and req.get("run_script") is not False:
        res = SC.run(STATE.store, doc, tabs, lang, F.checked_dpi(doc, dpi, notes), (fmt,))
        script = {"state": "ran" if res["ok"] else "failed", "sha256": SC.digest(doc["script"]["code"]), "values": res["values"],
                  "stdout": res["stdout"], "stderr": res["stderr"], "error": res["error"], "traceback": res["traceback"],
                  "timed_out": res["timed_out"], "seconds": res["seconds"]}
        if res["ok"] and fmt in res["files"]:
            image = res["files"][fmt]
            script["hitmap_valid"] = bool(res.get("same_geometry"))     # the script left axes and limits where they were
    answer = {"format": fmt, "image": base64.b64encode(image).decode("ascii"), "hitmap": out["hitmap"], "fits": out["fits"],
              "tables": _table_info(tabs), "doc": doc if req.get("return_doc") else None, "script": script,
              "warnings": notes.items}
    return answer


def fit_route(req: dict) -> dict:
    notes = Notes()
    doc = _doc(req, notes)
    tabs = _resolve(doc, notes)
    fid = str(req.get("fit") or "")
    spec, layer = None, None
    for p in doc["panels"]:
        for f in p["fits"]:
            if not fid or f["id"] == fid:
                spec = f
                layer = next((x for q in doc["panels"] for x in q["layers"] if x["id"] == f["layer"]), None)
                break
        if spec:
            break
    if spec is None:
        raise DiagError("Fit nicht gefunden.", "Fit not found.")
    if layer is None or layer["table"] not in tabs:
        raise DiagError(f"Fit {spec['id']}: Ebene oder Tabelle fehlt.", f"Fit {spec['id']}: layer or table is missing.")
    res = FT.fit(spec, T.frame(tabs[layer["table"]], layer, notes), notes)
    out = res.to_dict()
    n = max(20, min(int(req.get("n") or spec["n_curve"]), 4000))
    import numpy as np
    xs = np.linspace(float(res.x.min()), float(res.x.max()), n)
    b = res.bands(xs)
    out["curve"] = {"x": xs, "y": b["y"], "conf": b["conf"], "pred": b["pred"]}
    out["residuals"] = {"row": res.rows, "x": res.x, "r": res.residuals()}
    out["notes"] = notes.items
    return {"fit": out, "warnings": notes.items}


MAX_FIT_POINTS = 20_000


def fit_points_route(req: dict) -> dict:
    """The data points of a fit's layer in axis units, with their row and whether the fit leaves them out: what the page
    needs to toggle a point by clicking it. Rows the fit leaves out are always included, also when the list is thinned."""
    import numpy as np
    notes = Notes()
    doc = _doc(req, notes)
    tabs = _resolve(doc, notes)
    fid = str(req.get("fit") or "")
    spec = next((f for p in doc["panels"] for f in p["fits"] if f["id"] == fid), None)
    if spec is None:
        raise DiagError("Fit nicht gefunden.", "Fit not found.")
    panel, layer = D.find_layer(doc, spec["layer"])
    if layer is None or layer["table"] not in tabs:
        raise DiagError(f"Fit {fid}: Ebene oder Tabelle fehlt.", f"Fit {fid}: layer or table is missing.")
    f = T.frame(tabs[layer["table"]], layer, notes)
    if f.get("y") is None:
        raise DiagError(f"Fit {fid}: die Ebene hat keine y-Werte.", f"Fit {fid}: the layer has no y values.")
    y = np.asarray(f["y"], float)
    x = np.arange(1, f.n + 1, dtype=float) if f.get("x") is None else np.asarray(f["x"], float)
    rows = np.arange(f.n) if f.get("row") is None else np.asarray(f["row"]).astype(int)
    good = np.isfinite(x) & np.isfinite(y)
    x, y, rows = x[good], y[good], rows[good]
    left_out = np.isin(rows, np.asarray(spec["omit"], dtype=int))
    total = int(x.size)
    if total > MAX_FIT_POINTS:
        keep = np.zeros(total, bool)
        keep[np.linspace(0, total - 1, MAX_FIT_POINTS).round().astype(int)] = True
        keep |= left_out
        x, y, rows, left_out = x[keep], y[keep], rows[keep], left_out[keep]
    return {"fit": fid, "layer": layer["id"], "panel": panel["id"], "on": layer["on"], "rows": rows.tolist(), "x": x.tolist(), "y": y.tolist(),
            "omitted": left_out.tolist(), "total": total, "thinned": total > x.size, "warnings": notes.items}


def formula_route(req: dict) -> dict:
    src = str(req.get("formula") or "")
    try:
        FX.parse(src)
        names = sorted(FX.names_in(src))
    except MSG.FormulaError as e:
        return {"ok": False, "error": e.de, "error_en": e.en}
    return {"ok": True, "names": names}


# ------------------------------------------------------------------------------ data in
def _table_from_rows(name: str, header, rows, units) -> dict:
    """An inline table from parsed rows: numbers where a column reads as numbers, else text."""
    if not rows:
        raise DiagError("Keine Datenzeilen gefunden.", "No data rows found.")
    if len(rows) > MAX_PARSE_ROWS:
        raise DiagError(f"Zu viele Zeilen (höchstens {MAX_PARSE_ROWS}).", f"Too many rows (at most {MAX_PARSE_ROWS}).")
    n_col = max(len(r) for r in rows)
    if n_col > D.LIMITS["columns"]:
        raise DiagError(f"Zu viele Spalten (höchstens {D.LIMITS['columns']}).", f"Too many columns (at most {D.LIMITS['columns']}).")
    taken: set = set()
    cols = []
    for j in range(n_col):
        raw = header[j] if header and j < len(header) and header[j] not in (None, "") else f"Spalte {j + 1}"
        text, unit = labtable.name_unit(str(raw))
        if units and j < len(units) and units[j]:
            unit = str(units[j])
        key = DS.safe_key(text or f"c{j + 1}", taken)
        taken.add(key)
        vals = [r[j] if j < len(r) else None for r in rows]
        numbers = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v]
        texts = [v for v in vals if isinstance(v, str) and v.strip()]
        if texts and len(texts) >= len(numbers):
            cols.append({"key": key, "name": text or key, "unit": "", "dtype": "text", "values": ["" if v is None else str(v) for v in vals]})
        else:
            clean = [float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None
                     for v in vals]
            cols.append({"key": key, "name": text or key, "unit": unit, "dtype": "number", "values": clean})
    return {"name": str(name or "Tabelle")[:160], "source": {"type": "inline"}, "columns": cols}


def _loose_rows(text: str, sep, decimal) -> tuple:
    """A table with fewer than two numeric columns (one value column, or group names next to one): the SDK's numeric
    block needs two, so read every non-empty line. A first line without a number is the header. Returns (rows, header, units)."""
    s = labtable.sniff(text, sep=sep, decimal=decimal)
    sp = s["sep"]
    dsign = "," if s["dec_comma"] and sp != "," else "."
    lines = [ln for ln in text.splitlines() if ln.strip()]
    cells = [labtable.split(ln, sp) for ln in lines]
    header = units = None
    if len(cells) > 1 and not any(labtable.isnum(c) for c in cells[0]):
        header, cells = cells[0], cells[1:]
        if sp == " " and max(len(c) for c in cells) == 1:
            header = [lines[0].strip()]         # one column whose name holds a space
        if len(cells) > 1 and labtable.is_unit_row(cells[0]):
            units, cells = cells[0], cells[1:]
    rows = []
    for row in cells:
        vals = []
        for c in row:
            v = labtable.number(c, dsign, True) if c.strip() else None
            vals.append(v if v is not None else (c.strip() or None))
        rows.append(vals)
    return rows, header, units


_COMMA_CELL = re.compile(r"[-+−]?\d+,\d+")


def _comma_column(text: str):
    """Lines like `1,5`: "one" = a header without a comma above them, so one column with decimal commas;
    "unclear" = no header, so it could also be two integer columns; None = neither."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2 or any("\t" in ln or ";" in ln for ln in lines):
        return None
    if not all(_COMMA_CELL.fullmatch(ln) for ln in lines[1:]):
        return None
    if _COMMA_CELL.fullmatch(lines[0]):
        return "unclear"
    return "one" if "," not in lines[0] else None


def parse_text(text: str, name: str, sep=None, decimal=None) -> dict:
    if not text.strip():
        raise DiagError("Keine Daten eingefügt.", "No data pasted.")
    unclear = False
    try:
        kind = _comma_column(text) if not sep else None
        comma = labtable.resolve_decimal(decimal or None)
        if kind == "one" and comma in (None, ",") or kind == "unclear" and comma == ",":
            rows, header, units = _loose_rows(text, "\t", ",")
            return _table_from_rows(name, header, rows, units)
        unclear = kind == "unclear" and comma is None
        rows, header, info = labtable.read_numeric_table(text, sep=sep or None, decimal=decimal or None, min_numeric=1)
        if not rows:
            rows, header, units = _loose_rows(text, sep or None, decimal or None)
            return _table_from_rows(name, header, rows, units)
    except (ValueError, IndexError, KeyError) as e:
        raise DiagError(f"Tabelle nicht lesbar: {e}", f"Table not readable: {e}") from None
    rows = [list(r) for r in rows]
    # a column without any number inside the block holds text (group names): read those cells as they stand
    lines = [ln for ln in text.splitlines()[info.get("start", 0):info.get("end", 0)] if ln.strip()]
    if rows and len(lines) == len(rows):
        cells = [labtable.split(ln, info["sep"]) for ln in lines]
        for j in range(max(len(r) for r in rows)):
            if all(j >= len(r) or r[j] is None or r[j] != r[j] for r in rows):
                texts = [c[j] if j < len(c) else "" for c in cells]
                if any(texts):
                    for r, v in zip(rows, texts):
                        r.extend([None] * (j + 1 - len(r)))
                        r[j] = v
    out = _table_from_rows(name, header, rows, info.get("units"))
    if unclear:
        out["comma_unclear"] = True
    return out


def parse_xlsx(raw: bytes, name: str, sheet=None) -> dict:
    try:
        import openpyxl
    except ImportError:
        raise DiagError("Excel-Dateien brauchen das Paket openpyxl.", "Excel files need the openpyxl package.") from None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - openpyxl raises many types for a broken file
        raise DiagError(f"Excel-Datei nicht lesbar: {type(e).__name__}", f"Excel file not readable: {type(e).__name__}") from None
    try:
        names = wb.sheetnames
        ws = wb[sheet] if sheet in names else wb[names[0]]
        grid = []
        for row in ws.iter_rows(values_only=True):
            if len(grid) > MAX_PARSE_ROWS + 1:
                break
            grid.append(list(row))
    finally:
        wb.close()
    grid = [r for r in grid if any(c not in (None, "") for c in r)]
    if not grid:
        raise DiagError("Das Blatt ist leer.", "The sheet is empty.")
    first_text = sum(isinstance(c, str) for c in grid[0])
    header = [c for c in grid[0]] if first_text >= max(1, sum(c is not None for c in grid[0]) / 2) else None
    body = grid[1:] if header else grid
    out = _table_from_rows(name, header, body, None)
    out["sheets"] = names
    out["sheet"] = ws.title
    return out


def parse_route(handler, query) -> dict:
    ctype = handler.headers.get("Content-Type", "")
    if "json" in ctype:
        req = handler.json()
        if req.get("base64"):
            try:
                raw = base64.b64decode(req["base64"])
            except (ValueError, TypeError):
                raise DiagError("Datei nicht lesbar.", "File not readable.") from None
            fname = str(req.get("name") or "")
            if fname.lower().endswith((".xlsx", ".xlsm")):
                out = parse_xlsx(raw, _stem(fname), req.get("sheet"))
            else:
                out = parse_text(labtable.decode(raw), _stem(fname), req.get("sep"), req.get("decimal"))
        else:
            out = parse_text(str(req.get("text") or ""), str(req.get("name") or ""), req.get("sep"), req.get("decimal"))
    else:
        raw = handler.body()
        fname = (query.get("name") or [""])[0]
        if fname.lower().endswith((".xlsx", ".xlsm")):
            out = parse_xlsx(raw, _stem(fname), (query.get("sheet") or [None])[0])
        else:
            out = parse_text(labtable.decode(raw), _stem(fname), (query.get("sep") or [None])[0], (query.get("decimal") or [None])[0])
    notes = Notes()
    if out.pop("comma_unclear", False):
        notes.add("Jede Zeile hat genau ein Komma: als zwei Spalten gelesen. Ist es eine Spalte mit Dezimalkomma, "
                  "bitte Dezimalzeichen Komma wählen.",
                  "Every line has exactly one comma: read as two columns. If it is one column with decimal commas, "
                  "choose comma as the decimal sign.")
    clean = D.normalise({"tables": [out]}, notes)["tables"][0]
    return {"table": {**clean, **{k: out[k] for k in ("sheets", "sheet") if k in out}}, "warnings": notes.items}


def _stem(name: str) -> str:
    return Path(str(name or "Tabelle")).stem[:160] or "Tabelle"


# ------------------------------------------------------------------------------ scripts
def script_route(action: str, req: dict) -> dict:
    store = STATE.store
    code = req.get("code")
    if code is None and isinstance(req.get("doc"), dict):
        code = (req["doc"].get("script") or {}).get("code")
    code = str(code or "")
    if action == "check":
        return SC.check(store, code)
    if action == "approve":
        sha = store.approve(code)
        return {**SC.check(store, code), "sha256": sha, "approved": True}
    if action == "revoke":
        store.revoke(code)
        return SC.check(store, code)
    if action == "run":
        notes = Notes()
        doc = _doc(req, notes)
        if req.get("code") is not None:
            doc["script"]["code"] = str(req["code"])[:D.LIMITS["script"]]
        if doc["script"]["mode"] == "off":
            doc["script"]["mode"] = req.get("mode") if req.get("mode") in ("after", "only") else "after"
        if req.get("approve") is True:                # the Run button: pressing it approves exactly this text
            store.approve(doc["script"]["code"])
        if not store.approved(doc["script"]["code"]):
            return {"ok": False, "approved": False, "sha256": SC.digest(doc["script"]["code"]), "values": {},
                    "error": "Skript nicht freigegeben: es wird nicht ausgeführt.", "error_en": "Script not approved: it is not run.",
                    "warnings": notes.items}
        tabs = _resolve(doc, notes)
        pix = F.checked_dpi(doc, req.get("dpi") or 150, notes)
        res = SC.run(store, doc, tabs, _lang(req), pix, ("png",), req.get("timeout"), use_cache=False)
        png = res["files"].get("png")
        return {"ok": res["ok"], "approved": True, "sha256": SC.digest(doc["script"]["code"]), "values": res["values"], "stdout": res["stdout"],
                "stderr": res["stderr"], "error": res["error"], "traceback": res["traceback"], "timed_out": res["timed_out"],
                "seconds": res["seconds"], "image": base64.b64encode(png).decode("ascii") if png else None, "warnings": notes.items}
    raise LookupError("nicht gefunden")


# ------------------------------------------------------------------------------ export and publish
def export_route(req: dict):
    notes = Notes()
    doc = _doc(req, notes)
    fmt = str(req.get("format") or "pdf")
    if fmt not in X.MIME:
        raise DiagError(f"Unbekanntes Exportformat: {fmt[:20]}", f"Unknown export format: {fmt[:20]}")
    tabs = _resolve(doc, notes) if fmt not in ("json", "template") else {}
    data = X.export(doc, tabs, fmt, _lang(req), req.get("dpi"), notes, STATE.store)
    name = X.file_name(doc, fmt)
    if req.get("inline"):
        return {"name": name, "mime": X.MIME[fmt], "base64": base64.b64encode(data).decode("ascii"), "warnings": notes.items}
    return labserve.Raw(data, X.MIME[fmt], headers={"Content-Disposition": f'attachment; filename="{name}"'})


def publish_route(req: dict) -> dict:
    notes = Notes()
    doc = _doc(req, notes)
    tid = str(req.get("table") or "")
    t = next((x for x in doc["tables"] if x["id"] == tid), None)
    if t is None:
        raise DiagError("Tabelle nicht gefunden.", "Table not found.")
    tabs = _resolve(doc, notes)
    keys = req.get("columns") if isinstance(req.get("columns"), list) else None
    out = DT.publish(STATE.envs, tabs[tid], t, str(req.get("title") or t["name"] or tid), keys, req.get("share") or None, __version__)
    return {**out, "warnings": notes.items}


def tables_route(req: dict) -> dict:
    notes = Notes()
    doc = _doc(req, notes)
    return {"tables": _table_info(_resolve(doc, notes)), "warnings": notes.items}


def preview_route(req: dict) -> dict:
    notes = Notes()
    doc = _doc(req, notes)
    tabs = _resolve(doc, notes)
    tid = str(req.get("table") or "")
    if tid not in tabs:
        raise DiagError("Tabelle nicht gefunden.", "Table not found.")
    return {**T.preview(tabs[tid], int(req.get("r0") or 0), int(req.get("r1") or 200)), "warnings": notes.items}


# ------------------------------------------------------------------------------ environments
def reload_env() -> list:
    """The module keeps its document in the environment's page state (`client`), so there are no files to load."""
    return []


def env_default_report(_stored, client, _eid):
    doc = client.get("doc") if isinstance(client, dict) else None
    return {"doc": doc} if isinstance(doc, dict) else None


class Handler(labserve.ModuleHandler):
    module_id = DT.MODULE
    static_dir = STATIC
    errors = ((EnvError, 400), (DS.DatasetError, 400))
    max_json = MAX_JSON
    max_upload = MAX_UPLOAD
    drop_private = True

    def send_json(self, obj, code=200):
        super().send_json(MSG.annotate(obj), code)

    def get(self, path, query):
        if path == "/api/meta":
            return meta()
        return None

    def post(self, p, qs):
        routes = {"/api/doc/normalise": self._normalise, "/api/render": lambda: render_route(self.json()),
                  "/api/fit": lambda: fit_route(self.json()), "/api/fit/points": lambda: fit_points_route(self.json()),
                  "/api/formula/check": lambda: formula_route(self.json()),
                  "/api/table/parse": lambda: parse_route(self, qs), "/api/table/preview": lambda: preview_route(self.json()),
                  "/api/tables/resolve": lambda: tables_route(self.json()), "/api/export": lambda: export_route(self.json()),
                  "/api/publish": lambda: publish_route(self.json()),
                  "/api/bundle": lambda: B.make(STATE.envs, STATE.store, self.json()),
                  "/api/bundle/rebuild": lambda: B.rebuild(STATE.envs, STATE.store, self.json())}
        if p in routes:
            return routes[p]()
        if p.startswith("/api/script/"):
            return script_route(p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), reload_env)
        if p.startswith("/api/index/"):
            import labindex
            return labindex.route(STATE.envs, DT.MODULE, __version__, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/prov/"):
            import labprov
            return labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        return None

    def _normalise(self) -> dict:
        notes = Notes()
        return {"doc": D.normalise(self.json().get("doc"), notes), "warnings": notes.items}


def setup(out_root) -> State:
    global STATE
    STATE = State(out_root)
    STATE.envs.env_bundle = lambda _stored, report, lang: B.make(STATE.envs, STATE.store, {**report, "lang": lang})
    STATE.envs.env_default_report = env_default_report
    return STATE


def main(argv=None):
    ap = argparse.ArgumentParser(description="Diagramme")
    labserve.add_cli(ap, default_port=8791, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    setup(Path(a.out))
    return labserve.serve(Handler, port=a.port, name="Diagramme", open_browser=not a.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
