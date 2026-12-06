"""Lokale Oberfläche des Moduls Elektrochemie.

Läuft nur auf 127.0.0.1 und ruft nichts aus dem Netz ab. Geladene Messdateien bleiben im Speicher und in der aktiven
Umgebung des Projekts.

Start:  python -m echem.server  [--port 8781] [--out Ausgaben] [--no-browser]
"""
from __future__ import annotations

import argparse
import base64
import math
import re
import sys
import threading
import uuid
from pathlib import Path

import lablib
import labserve
from labproject import EnvError, ModuleEnvs

from . import __version__
from . import takeover as TK
from . import tools as T

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
KINDS = ("table",)
ACCEPTS = [".mpt", ".dta", ".txt", ".csv", ".tsv", ".dat"]
MAX_FILE = 60 * 1024 * 1024


class State:
    def __init__(self, out_root: Path):
        self.items: dict = {}          # iid -> {"kind", "name", "obj", "info"}
        self.raw: dict = {}            # iid -> Rohdaten
        self.lock = threading.Lock()
        self.out_root = out_root
        self.envs = ModuleEnvs(out_root, "elektrochemie")
        self.library_error: str | None = None
        self.restore_errors: list[str] = []

    def ctx(self) -> T.Ctx:
        with self.lock:
            return T.Ctx(dict(self.items))


STATE: State | None = None


def sync_library() -> str | None:
    """Eigene Einheiten und Messmittel aus der Bibliothek; der Fehlertext (oder None) geht an die Seite."""
    if STATE is None:
        return None
    STATE.library_error = lablib.sync_quiet(STATE.out_root)
    return STATE.library_error


def parse_item(data: bytes, name: str) -> tuple[str, dict]:
    """Messdatei -> (Text, Kurzinfo); ValueError mit verständlicher Meldung."""
    import labtable
    from labcalc import echem_files as EF
    text = labtable.decode(data)
    try:
        f = EF.read(text, name)
    except EF.EchemFileError as e:
        raise ValueError(f"{name}: {e}") from None
    a = EF.arrays(f)
    return text, {"format": f["format"], "kind": f["kind"], "n": f["n"],
                  "technique": f["meta"].get("technique") or f["meta"].get("TAG") or "",
                  "columns": sorted(k for k, v in a.items() if v is not None)}


def describe(iid: str, it: dict) -> dict:
    return {"id": iid, "kind": it["kind"], "name": it["name"], **(it.get("info") or {})}


def add_item(data: bytes, name: str, iid: str | None = None) -> dict:
    keep = iid is None
    text, info = parse_item(data, name)
    iid = iid or uuid.uuid4().hex[:10]
    with STATE.lock:
        STATE.items[iid] = {"kind": "table", "name": name, "obj": text, "info": info}
        STATE.raw[iid] = data
    if keep:
        STATE.envs.remember(iid, data, name, 0, name, kind="table")
    return describe(iid, STATE.items[iid])


def build_from(req: dict, items: dict, raws: dict) -> dict:
    """Bündel aus dem Berichtsauftrag der Seite und geladenen Einträgen {iid: {kind, name, obj}} mit Rohdaten."""
    from . import bundle as B
    files, finfo = {}, []
    for iid in B.used_items(req.get("sections") or []):
        it = items.get(iid)
        if it is None:
            raise T.ToolError("Eine verwendete Datei ist nicht mehr geladen")
        key = re.sub(r'[\\/:*?"<>|]', "_", f"{iid}-{it['name']}")[:120]     # flacher Name (der Hub nimmt keine Ordner)
        files[key] = raws[iid]
        finfo.append({"id": iid, "name": it["name"], "kind": it["kind"], "file": key})
    request = {"sections": req.get("sections") or [], "files": finfo, "lang": req.get("lang", "de"),
               "include": req.get("include") or {}, "title": req.get("title") or None,
               "slug": req.get("slug") or None, **({"device": req["device"]} if req.get("device") else {}),
               **{k: req[k] for k in ("styles", "preview") if req.get(k)}}
    if not request["sections"]:
        raise T.ToolError("Nichts für den Bericht gewählt.")
    return B.build(request, T.Ctx(items), files)


def rebuild(req: dict) -> dict:
    """Bericht aus seiner Quelle neu rechnen (Refresh im Berichtseditor)."""
    from . import bundle as B
    src = req.get("source") or {}
    raw = {k: base64.b64decode(v) for k, v in (src.get("files") or {}).items()}
    old = src.get("request") or {}
    items = {}
    for f in old.get("files") or []:
        data = raw.get(f["file"])
        if data is None:
            raise ValueError(f"Quelldatei {f['name']} fehlt im Bundle")
        text, info = parse_item(data, f["name"])
        items[f["id"]] = {"kind": f.get("kind") or "table", "name": f["name"], "obj": text, "info": info}
    request = {**old, **{k: v for k, v in req.items() if k != "source"}}
    if not request.get("sections"):
        raise ValueError("Nichts für den Bericht gewählt.")
    return B.build(request, T.Ctx(items), raw)


def env_bundle(stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung (nicht der aktiven) aus ihren Dateien und dem Berichtsauftrag."""
    items, raws = {}, {}
    for iid, raw, fname, _idx, _name, _extra in stored:
        try:
            text, info = parse_item(raw, fname)
        except ValueError:
            continue
        items[iid] = {"kind": "table", "name": fname, "obj": text, "info": info}
        raws[iid] = raw
    return build_from({**report, "lang": lang}, items, raws)


def reload_env() -> list[dict]:
    """Gespeicherte Dateien der aktiven Umgebung neu einlesen; was sich nicht lesen lässt, wird gemeldet."""
    with STATE.lock:
        STATE.items.clear()
        STATE.raw.clear()

    def load(iid, raw, fname, _idx, _name, _extra):
        return add_item(raw, fname, iid)

    out, errors = STATE.envs.reload(load)
    STATE.restore_errors = errors
    for e in errors:
        print(f"[elektrochemie] nicht wiederhergestellt: {e}", file=sys.stderr)
    return out


# ----------------------------------------------------------------------------- Datensatz (IN-3)
# Rolle -> Spaltenkopf, den labcalc.echem_files erkennt, und die Einheit, in die der Datensatz umgerechnet wird
DS_HEAD = {"t": "Time/s", "E": "Ewe/V", "I": "I/A", "cycle": "cycle", "f": "Freq/Hz", "Zre": "Zre/Ohm", "Zim": "Zim/Ohm",
           "Q": "Q/C"}
DS_UNIT = {"t": "s", "E": "V", "I": "A", "f": "Hz", "Zre": "Ω", "Zim": "Ω", "Q": "C"}


def dataset_route(action: str, req: dict) -> dict:
    """columns = Spalten eines freigegebenen Datensatzes; file = die gewählten Spalten als Messdatei laden (wie eine
    geöffnete Datei: Technik, Auswertung, Bericht). roles: {Rolle: Spaltenschlüssel}."""
    import labshare
    from labdataset import DatasetError
    sid = str(req.get("id") or "")
    mode = "pin" if req.get("mode") == "pin" else "live"
    try:
        ds, env, latest = labshare.open_dataset(STATE.envs, "elektrochemie", sid, mode, req.get("version"))
    except DatasetError as e:
        raise T.ToolError(str(e)) from None
    cols = {c["key"]: c for c in ds.columns}
    if action == "columns":
        return {"columns": [{"key": c["key"], "name": c.get("name") or c["key"], "unit": c.get("unit") or "",
                             "dtype": c.get("dtype") or "number"} for c in ds.columns],
                "title": env.get("title"), "version": env["version"], "latest": latest, "rows": ds.rows}
    if action != "file":
        raise LookupError("Unbekannte Aktion")
    roles = {r: str(k) for r, k in (req.get("roles") or {}).items() if r in DS_HEAD and k}
    bad = [k for k in roles.values() if k not in cols]
    if bad:
        raise T.ToolError(f"Spalte {bad[0]} fehlt im Datensatz")
    if not (("E" in roles and "I" in roles) or {"f", "Zre", "Zim"} <= set(roles) or ("I" in roles and "t" in roles)):
        raise T.ToolError("Mindestens E und I, t und I oder f, Z' und Z'' zuordnen.")
    order = [r for r in DS_HEAD if r in roles]
    data = []
    for r in order:
        c = cols[roles[r]]
        if c.get("dtype") == "text":
            raise T.ToolError(f"Spalte {c.get('name') or c['key']} ist Text")
        try:                                                # ohne Einheit: so übernommen (als SI gelesen)
            data.append(ds.in_unit(c["key"], DS_UNIT[r], True) if DS_UNIT.get(r) and c.get("unit") else ds.values(c["key"], True))
        except Exception as e:                              # DatasetError, UnitError: Einheit passt nicht zur Rolle
            raise T.ToolError(f"{c.get('name') or c['key']}: {e}") from None
    lines = [f"# Datensatz {sid} Version {env['version']} ({mode})", "\t".join(DS_HEAD[r] for r in order)]
    for row in zip(*data):
        try:
            vals = [float(v) for v in row]
        except (TypeError, ValueError):
            continue
        if all(math.isfinite(v) for v in vals):             # leere Zellen (NaN) fallen weg
            lines.append("\t".join(repr(v) for v in vals))
    if len(lines) < 4:
        raise T.ToolError("Zu wenige Zeilen mit Zahlen in den gewählten Spalten.")
    title = re.sub(r'[\\/:*?"<>|]', "_", str(env.get("title") or sid))[:80]
    return add_item("\n".join(lines).encode("utf-8"), f"{title} (v{env['version']}).txt")


def meta_payload() -> dict:
    from labechem import tool as ET
    from labechem import views as EW
    return {
        "version": __version__,
        "tools": list(T.TOOLS),
        "modes": list(ET.MODES),
        "views": {k: list(v) for k, v in EW.EC_VIEWS.items()},
        "accepts": ACCEPTS,
        "kinds": list(KINDS),
        "out_root": str(STATE.out_root),
        "items": [describe(k, v) for k, v in STATE.items.items()],
        "library_error": STATE.library_error,
        "library_sync": lablib.sync_status(STATE.out_root),
        "restore_errors": list(STATE.restore_errors),
    }


# ----------------------------------------------------------------------------- HTTP
class Handler(labserve.ModuleHandler):
    server_version = "FolioElektrochemie/1.0"
    module_id = "elektrochemie"
    static_dir = STATIC
    errors = tuple((e, 400) for e in T.ERRORS) + ((EnvError, 400),)
    max_upload = MAX_FILE

    def before(self, method, path, query):
        if method == "POST" or path == "/api/meta":
            sync_library()

    def get(self, path, query):
        if path == "/api/meta":
            return meta_payload()
        return None

    def post(self, path, query):
        p = path
        if p == "/api/load":
            name = query.get("name", ["Datei.txt"])[0]
            return add_item(self.body(), name)
        if p == "/api/remove":
            iid = str(self.json().get("id"))
            with STATE.lock:
                STATE.items.pop(iid, None)
                STATE.raw.pop(iid, None)
            STATE.envs.forget(iid)
            return {"ok": True}
        if p == "/api/items":
            return {"items": [describe(k, v) for k, v in STATE.ctx().items.items()]}
        if p.startswith("/api/tool/"):
            req = self.json()
            if req.get("unc"):                              # eigene Messmittel der Suite für die Unsicherheit
                import labunc
                err = labunc.ensure_own(STATE.envs)
                if err:
                    print(f"[elektrochemie] eigene Messmittel nicht lesbar: {err}", file=sys.stderr)
            return T.run(p.rsplit("/", 1)[1], req, STATE.ctx())
        if p == "/api/takeover/list":                       # Übernahme aus dem Werkstoffe-Werkzeug
            return {"envs": TK.candidates(STATE.envs)}
        if p == "/api/takeover/run":
            req = self.json()
            out = TK.take(STATE.envs, req.get("id"), str(req.get("name") or ""))
            reload_env()
            return out
        if p.startswith("/api/dataset/"):                   # IN-3: Messreihe aus einem Datensatz der Datenaufbereitung
            return dataset_route(p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), reload_env)
        if p.startswith("/api/index/"):
            import labindex
            return labindex.route(STATE.envs, "elektrochemie", __version__, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/prov/"):
            import labprov
            return labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/unc/"):                       # Messunsicherheit
            import labunc
            return labunc.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p == "/api/bundle":
            ctx = STATE.ctx()
            return build_from(self.json(), ctx.items, STATE.raw)
        if p == "/api/bundle/rebuild":
            return rebuild(self.json())
        return None


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Elektrochemie, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8781, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    STATE.envs.env_bundle = env_bundle
    Handler.out_root = STATE.out_root
    return labserve.serve(Handler, port=a.port, name="Elektrochemie", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
