"""Lokale Oberfläche des Werkstoffe-Moduls.

Läuft nur auf 127.0.0.1 und ruft nichts aus dem Netz ab. Geladene Dateien (Diffraktogramme, CIF, Tabellen) bleiben
im Speicher und in der aktiven Umgebung des Projekts.

Start:  python -m werk.server  [--port 8775] [--aus Ausgaben] [--kein-browser]
"""
from __future__ import annotations

import argparse
import base64
import re
import sys
import threading
import uuid
from pathlib import Path

import labentry as LE
import lablib
import labserve
import labshare
from labproject import EnvError, ModuleEnvs

from . import __version__
from . import cryst as C
from . import tools as T
from . import xrdio as IO

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
KINDS = ("xrd", "cif", "table", "hardtable")
MAX_FILE = 60 * 1024 * 1024


class State:
    def __init__(self, out_root: Path):
        self.items: dict = {}          # iid -> {"kind", "name", "obj"}
        self.raw: dict = {}            # iid -> Rohdaten
        self.lock = threading.Lock()
        self.out_root = out_root
        self.envs = ModuleEnvs(out_root, "werkstoffe")
        self.library_error: str | None = None      # Text, wenn die Bibliothek nicht gelesen werden konnte (für die Seite)
        self.restore_errors: list[str] = []         # Dateien der Umgebung, die nicht wiederhergestellt werden konnten

    def ctx(self) -> T.Ctx:
        with self.lock:
            return T.Ctx(dict(self.items))


STATE: State | None = None


def _on_library(lib):
    """Bibliothek geändert: eigene Phasen einhängen, Suchindizes über die Werkstoffe neu aufbauen."""
    from . import finder as FI
    from . import infoboard as IB
    from . import kompendium as KP
    from labcalc import polarisation as PZ
    C.set_library_phases(LE.rows_of(LE.phase_record, lib.items("phase")))
    PZ.set_library_classes(LE.corrclass_rows(lib.items("corrclass")))      # eigene Korrosionsklassen (EC-13)
    for fn in (FI._index, KP._mech_entries, KP._material_entries, KP._designation, KP._entries, KP._index,
               IB._figure_cached):
        fn.cache_clear()


lablib.on_sync(_on_library)


def sync_library() -> str | None:
    """Eigene Phasen, Werkstoffe, Einheiten aus der Bibliothek einhängen; der Fehlertext (oder None) geht an die Seite."""
    if STATE is None:
        return None
    STATE.library_error = lablib.sync_quiet(STATE.out_root)
    return STATE.library_error


def guess_kind(name: str) -> str:
    n = name.lower()
    if n.endswith(".cif"):
        return "cif"
    if n.endswith(IO.EXT) and not n.endswith((".csv", ".txt")):
        return "xrd"
    return "table"


def decode_text(data: bytes) -> str:
    import labtable
    return labtable.decode(data)


def parse_item(data: bytes, name: str, kind: str):
    """Datei -> Objekt des Werkzeugs; ValueError mit verständlicher Meldung."""
    if kind == "xrd":
        return IO.load(data, name)
    if kind == "cif":
        return C.parse_cif(decode_text(data))
    if kind in ("table", "hardtable"):
        text = decode_text(data)
        if kind == "hardtable":
            from .hardness import parse_table
            parse_table(text)                               # prüft das Format
        else:
            try:
                T.parse_table_text(text)
            except T.ERRORS:                                     # EC-Lab .mpt, Gamry .DTA: Kopf und mehrere Tabellen
                from labcalc import echem_files as EF
                try:
                    EF.read(text, name)
                except EF.EchemFileError as e:
                    raise ValueError(str(e)) from None
        return text
    raise ValueError(f"Dateiart {kind} unbekannt")


def describe(iid: str, it: dict) -> dict:
    d = {"id": iid, "kind": it["kind"], "name": it["name"]}
    o = it["obj"]
    if it["kind"] == "xrd":
        d.update(o.describe())
    elif it["kind"] == "cif":
        d.update({"phase": o.get("name"), "formula": o.get("formula", ""), "system": o.get("system"),
                  "cell": o.get("cell"), "phase_id": "cif:" + iid})
    else:
        d["lines"] = o.count("\n") + 1
    return d


def add_item(data: bytes, name: str, kind: str, iid: str | None = None) -> dict:
    keep = iid is None
    obj = parse_item(data, name, kind)
    iid = iid or uuid.uuid4().hex[:10]
    with STATE.lock:
        STATE.items[iid] = {"kind": kind, "name": name, "obj": obj}
        STATE.raw[iid] = data
    if keep:
        STATE.envs.remember(iid, data, name, 0, name, kind=kind)
    return describe(iid, STATE.items[iid])


def own_phases_used(sections: list) -> list[dict]:
    """Kopien der eigenen Phasen, die ein Bericht verwendet."""
    out, seen = [], set()
    for s in sections or []:
        r = s.get("req") or {}
        o = r.get("opt") or {}
        for pid in [r.get("phase"), o.get("phase_ref"), *(o.get("overlay") or []), *(o.get("quant_ids") or []),
                    *(o.get("search_ids") or [])]:
            if isinstance(pid, str) and pid.startswith("own:") and pid not in seen and pid in C._LIBRARY:
                seen.add(pid)
                out.append(C._LIBRARY[pid])
    return out


def build_from(req: dict, items: dict, raws: dict) -> dict:
    """Bündel aus dem Berichtsauftrag der Seite und geladenen Einträgen {iid: {kind, name, obj}} mit Rohdaten."""
    from . import bundle as B
    used = B.used_items(req.get("sections") or [])
    files, finfo = {}, []
    for iid in used:
        it = items.get(iid)
        if it is None:
            raise T.ToolError("Eine verwendete Datei ist nicht mehr geladen")
        # flacher Name: der Hub nimmt in source.files keine Ordner an (lab.js: ohne \ / : * ? " < > |, ≤ 120)
        key = re.sub(r'[\\/:*?"<>|]', "_", f"{iid}-{it['name']}")[:120]
        files[key] = raws[iid]
        finfo.append({"id": iid, "name": it["name"], "kind": it["kind"], "file": key})
    request = {"sections": req.get("sections") or [], "files": finfo, "lang": req.get("lang", "de"),
               "include": req.get("include") or {}, "title": req.get("title") or None,
               "slug": req.get("slug") or None, **({"device": req["device"]} if req.get("device") else {}),
               **{k: req[k] for k in ("styles", "preview") if req.get(k)}}     # eigene Darstellung im Diagramm der Seite
    if not request["sections"]:
        raise T.ToolError("Nichts für den Bericht gewählt.")
    kept = req.get("own_phases") or own_phases_used(request["sections"])
    if kept:
        request["own_phases"] = kept                   # der Bericht behält seine Fassung der eigenen Phasen
    return B.build(request, T.Ctx(items, kept), files)


def env_bundle(stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung (nicht der aktiven) aus ihren Dateien und dem Berichtsauftrag."""
    items, raws = {}, {}
    for iid, raw, fname, _idx, _name, extra in stored:
        kind = (extra or {}).get("kind") or guess_kind(fname)
        try:
            items[iid] = {"kind": kind, "name": fname, "obj": parse_item(raw, fname, kind)}
            raws[iid] = raw
        except ValueError:
            continue
    return build_from({**report, "lang": lang}, items, raws)


def reload_env() -> list[dict]:
    """Gespeicherte Dateien der aktiven Umgebung neu einlesen; was sich nicht lesen lässt, wird gemeldet (stderr, ``meta``)."""
    with STATE.lock:
        STATE.items.clear()
        STATE.raw.clear()

    def load(iid, raw, fname, _idx, _name, extra):
        return add_item(raw, fname, (extra or {}).get("kind") or guess_kind(fname), iid)

    out, errors = STATE.envs.reload(load)
    STATE.restore_errors = errors
    for e in errors:
        print(f"[werkstoffe] nicht wiederhergestellt: {e}", file=sys.stderr)
    return out


def _refel() -> list:
    """Bezugselektroden für die Auswahl der Seite: [id, de, en, E vs SHE]."""
    from labcalc import polarisation as PZ
    return [[k, v["de"], v["en"], v["E_vs_SHE"]] for k, v in PZ.references().items()]


def _electrolytes() -> list:
    from labcalc import polarisation as PZ
    return [[k, v["de"], v["en"]] for k, v in PZ.electrolytes().items()]


def _galvanic_rows() -> list:
    """Galvanische Reihe für die Auswahl im Korrosionswerkzeug: [id, de, en, E_lo, E_hi] (V vs. SCE), unedel zuerst."""
    from labcalc import galvanic as GV
    return [[r["id"], r["de"], r["en"], r["E"][0], r["E"][1]] for r in GV.series()]


def meta_payload(lang: str = "de") -> dict:
    from . import select as SL
    from . import phasediag as PD
    from . import fatigue as FT
    from . import gitter as GT
    from . import struktur as SK
    from . import gefuege as GF
    from . import kompendium as KP
    from labcalc import materials as M

    from . import corrcreep as CC
    plies = []
    for r in M.materials():
        if r.get("_teil") == "materials_mp":
            continue
        try:
            if M.value(r, "E1").get("si"):
                plies.append(M.summary(r, lang)["name"])
        except M.MatError:
            continue
    return {
        "plies": plies,
        "metals": sorted(CC.VALENCE),
        "refel": _refel(),
        "electrolytes": _electrolytes(),
        "galvanic": _galvanic_rows(),
        "version": __version__,
        "infoboard": True,
        "out_root": str(STATE.out_root),
        "tools": list(T.DISPATCH),
        "groups": KP.data()["groups"],
        "names": KP.data()["tools"],
        "tubes": {k: list(v) for k, v in C.TUBES.items()},
        "props": SL.props(lang),
        "props_en": SL.props("en"),
        "indices": {k: {"de": v[0], "en": v[1], "expo": v[2]} for k, v in SL.INDICES.items()},
        "classes": {k: {"de": v[0], "en": v[1]} for k, v in M.CLASSES.items()},
        "families": {k: {"de": v[0], "en": v[1]} for k, v in SL.FAMILY_NAMES.items()},
        "gitter": {"hosts": GT.hosts(lang), "solutes": GT.solute_list(), "examples": GT.examples("de"),
                   "examples_en": GT.examples("en")},
        "struktur": {"de": SK.materials("de"), "en": SK.materials("en")},
        "gefuege": {lg: {"atlas": [{"id": c["id"], "name": c["name"], "family": c["family"]} for c in GF.catalog(lg == "de")],
                         "mech": [{"id": k, "name": m["name"][0 if lg == "de" else 1], "kind": m["kind"]} for k, m in GF.MECHANISMS.items()]}
                    for lg in ("de", "en")},
        "systems": PD.systems("de"),
        "systems_en": PD.systems("en"),
        "mean_models": list(FT.MEAN_MODELS),
        "surfaces": list(FT.SURFACE),
        "kinds": list(KINDS),
        "accepts": list(IO.EXT) + [".cif"],
        "has_mp": any(r.get("_teil") == "materials_mp" for r in M.materials()),
        "items": [describe(k, v) for k, v in STATE.items.items()],
        "library_error": STATE.library_error,                # older flat text; the page prefers library_sync
        "library_sync": lablib.sync_status(STATE.out_root),
        "restore_errors": list(STATE.restore_errors),
    }


# ----------------------------------------------------------------------------- Datensatz
def dataset_route(action: str, req: dict) -> dict:
    """columns = Spalten eines freigegebenen Datensatzes; table = Werte (in SI oder Originaleinheit) als Zeilen."""
    from labdataset import DatasetError
    sid = str(req.get("id") or "")
    mode = "pin" if req.get("mode") == "pin" else "live"
    try:
        ds, env, latest = labshare.open_dataset(STATE.envs, "werkstoffe", sid, mode, req.get("version"))
        cols = [{"key": c["key"], "name": c.get("name") or c["key"], "unit": c.get("unit") or "", "dtype": c.get("dtype") or "number"}
                for c in ds.columns]                        # Spalten sind dicts (labdataset.Dataset.columns)
        if action == "columns":
            return {"columns": cols, "title": env.get("title"), "version": env["version"], "latest": latest,
                    "rows": ds.rows}
        if action == "table":
            keys = [k for k in (req.get("keys") or [c["key"] for c in cols]) if any(c["key"] == k for c in cols)]
            out = {}
            for k in keys:
                try:
                    out[k] = [None if v is None else float(v) for v in ds.values(k, True)]
                except (TypeError, ValueError):
                    out[k] = [None if v is None else str(v) for v in ds.values(k, True)]
            return {"columns": [c for c in cols if c["key"] in keys], "values": out, "title": env.get("title"),
                    "version": env["version"], "latest": latest}
    except DatasetError as e:
        raise T.ToolError(str(e)) from None
    raise LookupError("Unbekannte Aktion")


# ----------------------------------------------------------------------------- HTTP
class Handler(labserve.ModuleHandler):
    server_version = "FolioWerkstoffe/1.0"
    module_id = "werkstoffe"
    static_dir = STATIC
    errors = tuple((e, 400) for e in T.ERRORS) + ((EnvError, 400),)
    max_upload = MAX_FILE

    def before(self, method, path, query):
        if method == "POST" or path == "/api/meta":
            sync_library()

    def get(self, path, query):
        if path == "/api/meta":
            return meta_payload()
        if path == "/infoboard.js":
            return True if self.send_static("infoboard.js") else None
        return None

    def post(self, path, query):
        p = path
        if p == "/api/load":
            name = query.get("name", ["Datei.txt"])[0]
            kind = query.get("kind", [""])[0] or guess_kind(name)
            if kind not in KINDS:
                raise ValueError(f"Dateiart {kind} unbekannt")
            return add_item(self.body(), name, kind)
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
            name = p.rsplit("/", 1)[1]
            req = self.json()
            if req.get("unc"):                              # eigene Messmittel der Suite für die Unsicherheit
                import labunc
                err = labunc.ensure_own(STATE.envs)
                if err:
                    print(f"[werkstoffe] eigene Messmittel nicht lesbar: {err}", file=sys.stderr)
            return T.run(name, req, STATE.ctx())
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), reload_env)
        if p.startswith("/api/index/"):
            import labindex
            return labindex.route(STATE.envs, "werkstoffe", __version__, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/prov/"):
            import labprov
            return labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/unc/"):                       # Messunsicherheit
            import labunc
            return labunc.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/dataset/"):
            return dataset_route(p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/infoboard/"):                 # Infotafel: je Projekt gespeichert
            from . import infoboard as IB
            return IB.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            return self._bundle(p)
        return None

    def _bundle(self, p):
        from . import bundle as B
        req = self.json()
        if p == "/api/bundle":
            ctx = STATE.ctx()
            return build_from(req, ctx.items, STATE.raw)
        src = req.get("source") or {}
        raw = {k: base64.b64decode(v) for k, v in (src.get("files") or {}).items()}
        old = src.get("request") or {}
        items = {}
        for f in old.get("files") or []:
            data = raw.get(f["file"])
            if data is None:
                raise ValueError(f"Quelldatei {f['name']} fehlt im Bundle")
            try:
                items[f["id"]] = {"kind": f["kind"], "name": f["name"], "obj": parse_item(data, f["name"], f["kind"])}
            except ValueError as e:
                raise ValueError(f"{f['name']}: {e}") from None
        ctx = T.Ctx(items, old.get("own_phases"))
        request = {**old, **{k: v for k, v in req.items() if k != "source"}}
        if not request.get("sections"):
            raise ValueError("Nichts für den Bericht gewählt.")
        return B.build(request, ctx, raw)

def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Werkstoffe, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8775, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    STATE.envs.env_bundle = env_bundle
    Handler.out_root = STATE.out_root
    return labserve.serve(Handler, port=a.port, name="Werkstoffe", open_browser=not a.no_browser)

if __name__ == "__main__":
    sys.exit(main())
