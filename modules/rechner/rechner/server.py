"""Lokale Oberflaeche des Rechners.

Laeuft nur auf 127.0.0.1, ruft nichts aus dem Netz ab und speichert nichts: den Arbeitsstand haelt die Seite
(Browser-Speicher oder JSON-Datei) und schickt ihn bei jeder Anfrage mit.

Start:  python -m rechner.server  [--port 8767] [--aus Ausgaben] [--kein-browser]
"""
from __future__ import annotations

import argparse
import math
import sys
import threading
from pathlib import Path

import numpy as np

import labserve
import lablib
from labcalc import fitting as FIT
from labcalc import matops as MATOPS
from labproject import EnvError, ModuleEnvs

from . import __version__
from . import console as CON
from . import expr as E
from . import library as L
from . import messages as MSG
from . import plots as P
from . import solver as S
from . import units as U

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
_META = None


def materials_payload(lang: str = "de") -> dict:
    """Alle Werkstoffe (Kurzform), Klassen, Eigenschaften und Diffusionspaare für die Auswahl in der Bibliothek."""
    from labcalc import materials as MAT
    i = 0 if lang == "de" else 1
    return {"items": [MAT.summary(r, lang) for r in MAT.materials()],
            "classes": [{"key": k, "label": v[i]} for k, v in MAT.CLASSES.items()],
            "props": [{"key": k, "kind": v[0], "unit": v[1], "label": v[2 + i]} for k, v in MAT.PROPS.items()],
            "diffusion": [{"species": d["teilchen"], "host": d["wirt"]} for d in MAT._db()["diffusion"]],
            "shortcuts": MAT.SHORTCUTS}


def meta_payload() -> dict:
    global _META
    if _META is None:
        cats = []
        for e in L.EQUATIONS:
            c = next((c for c in cats if c["name"] == e.cat), None)
            if c is None:
                c = {"name": e.cat, "en": L.CATEGORY_EN.get(e.cat, e.cat), "subs": []}
                cats.append(c)
            s = next((s for s in c["subs"] if s["name"] == e.sub), None)
            if s is None:
                s = {"name": e.sub, "en": L.SUB_EN.get(e.sub, e.sub), "eqs": []}
                c["subs"].append(s)
            s["eqs"].append(e.id)
        _META = {
            "version": __version__,
            "kinds": [k.to_dict() for k in U.KINDS.values() if not k.key.startswith("dim:")],
            "constants": U.constants_list(),
            "functions": list(E.FUNC_DOC) + [(f"Matrizen: {g['de']}", [it["sig"] for it in g["items"]])
                                             for g in MATOPS.CATALOG],
            "equations": L.library_dict(),
            "categories": cats,
            "symbols": L.symbols_list(),
            "fits": {k: v[0] for k, v in P.FIT_MODELS.items()},
            "fitmodels": [{"key": k, "de": v[0], "en": v[1], "formula": v[2], "params": v[3], "lin": v[4]}   # G-02
                          for k, v in FIT.MODELS.items()],
        }
    return _META


def _on_library(lib):
    """Bibliothek geändert: eigene Gleichungen neu einhängen, Formelliste neu aufbauen."""
    global _META
    L.set_own(lib.items("equation"))                   # every scope: the Rechner is the generalist, an equation made in another module is listed here too
    _META = None
    from . import workspace as W
    W.clear_cache()                                    # own constants and units may have changed


lablib.on_sync(_on_library)


def sync_library():
    """Eigene Gleichungen, Konstanten, Einheiten und Werkstoffe aktuell halten (ohne Projektumgebung: nur Eingebautes)."""
    if ENVS is not None:
        try:
            lablib.sync_calc(lablib.Library.at(ENVS.suite.root))
        except (OSError, ValueError):
            pass


def library_sync():
    """None, or what the shared library could not load (for the page's folded note; see `lablib.sync_status`)."""
    return lablib.sync_status(ENVS.suite.root.parent) if ENVS is not None else None


ENVS: ModuleEnvs | None = None
MAX_DS_COLS = 20
_DS_ARR: dict = {}                    # (Freigabe, Version, Prüfsumme) -> Zahlenspalten; Versionen ändern sich nie
_DS_LOCK = threading.Lock()


def ds_resolve(spec: dict) -> dict:
    """G-01: Datensatz für die Grafik lesen (Zahlenspalten, ausgeschlossene Zeilen als NaN), zwischengespeichert."""
    from labshare import Sharebox

    from . import dsvars as DV
    if ENVS is None:
        raise EnvError("Keine Projektumgebung – Datensätze sind hier nicht lesbar")
    ENVS.ensure()
    box = Sharebox(ENVS.suite, ENVS.project)
    sid = str(spec.get("id") or "")
    mode = "pin" if spec.get("mode") == "pin" else "live"
    res = box.resolve({"id": sid, "mode": mode, "version": spec.get("version")}, "rechner")
    if res["status"] == "failed":
        raise EnvError(res.get("error") or "Datensatz nicht verfügbar")
    env = res["envelope"]
    key = (str(box.base), sid, env.get("version"), env.get("hash"))
    with _DS_LOCK:
        hit = _DS_ARR.pop(key, None)
    if hit is None:
        ds = DV._dataset(box, sid, env)
        used = ds.used_mask()
        cols = {}
        for c in ds.columns:
            if c["dtype"] != "number":
                continue
            a = np.array(ds.values(c["key"]), dtype=float)
            a[~used] = np.nan
            cols[c["key"]] = a
        hit = {"rows": ds.rows, "columns": [{f: c.get(f) for f in ("key", "name", "unit", "dtype", "role", "kind")} for c in ds.columns],
               "cols": cols}
    with _DS_LOCK:
        _DS_ARR[key] = hit
        while len(_DS_ARR) > 4:
            _DS_ARR.pop(next(iter(_DS_ARR)))
    p = env.get("producer") or {}
    return {**hit, "title": env.get("title"), "version": env["version"], "latest": res["latest"], "status": res["status"],
            "producer": {k: p.get(k) for k in ("module", "env_name", "item_name")}}


from . import graph as _G  # noqa: E402

_G.DATASETS = ds_resolve


class _NoEnvs:
    """Ohne Projektumgebung (Einzelstart ohne --aus, Tests): eingebaute Messmittel ja, eigene nicht."""

    def ensure(self):
        raise EnvError("Keine Projektumgebung – eigene Messmittel sind hier nicht verfügbar")


def unc_envs():
    return ENVS if ENVS is not None else _NoEnvs()


def load_own_instruments():
    """Eigene Messmittel der Suite für die Auswertung bekannt machen (Eingaben dürfen sie nennen)."""
    import labunc
    labunc.load_own(unc_envs())


def dataset_route(req: dict) -> dict:
    """DP-M6: datasets (`data.table`) addressed to the Rechner – list them, or read chosen columns of one version.
    mode live = newest version, pin = the version given (an update is offered when a newer one exists)."""
    import math
    from labshare import DATA_KIND, Sharebox, dataset_of
    ENVS.ensure()
    box = Sharebox(ENVS.suite, ENVS.project)
    if req.get("list"):
        out = []
        for m in box.list("rechner", DATA_KIND):
            try:
                env = box.get(m["id"], None, "rechner")
            except EnvError:
                continue
            h, p = env.get("dataset") or {}, m.get("producer") or {}
            out.append({"id": m["id"], "title": m.get("title"), "latest": m.get("latest"), "modified": m.get("modified"),
                        "rows": h.get("rows"), "derived": bool(m.get("derive")),
                        "producer": {k: p.get(k) for k in ("module", "env_name", "item_name")},
                        "columns": [{k: c.get(k) for k in ("key", "name", "unit", "dtype", "role", "kind")} for c in h.get("columns") or []]})
        return {"datasets": out}
    sid = str(req.get("id") or "")
    mode = "pin" if req.get("mode") == "pin" else "live"
    res = box.resolve({"id": sid, "mode": mode, "version": req.get("version")}, "rechner")
    if res["status"] == "failed":
        raise EnvError(res.get("error") or "Datensatz nicht verfügbar")
    env = res["envelope"]
    if req.get("meta"):                                # G-01: nur Spalten und Wertebereiche, die Werte liest die Grafik selbst
        d = ds_resolve({"id": sid, "mode": mode, "version": req.get("version")})
        ext = {}
        for k, a in d["cols"].items():
            f = a[np.isfinite(a)]
            ext[k] = [float(f.min()), float(f.max()), int(f.size)] if f.size else None
        return {"id": sid, "title": d["title"], "version": d["version"], "latest": d["latest"], "status": d["status"],
                "rows": d["rows"], "columns": [{f: c.get(f) for f in ("key", "name", "unit", "dtype", "role")} for c in d["columns"]],
                "ext": ext, "producer": d["producer"]}
    ds = dataset_of(env, box.base / sid)
    used = ds.used_mask()
    keys =[k for k in (req.get("keys") or []) if isinstance(k, str)][:MAX_DS_COLS] or [c["key"] for c in ds.columns][:MAX_DS_COLS]
    cols = []
    for k in keys:
        try:
            c = ds.col(k)
        except ValueError as e:                        # column gone in a newer version
            raise EnvError(str(e)) from None
        vals = ds.values(k)
        if c["dtype"] == "number":
            v = [None if not (u and math.isfinite(x)) else x for x, u in zip(vals.tolist(), used.tolist())]
        else:
            v = [str(x) if u else None for x, u in zip(vals.tolist(), used.tolist())]
        cols.append({**{f: c.get(f) for f in ("key", "name", "unit", "kind", "dtype", "role")}, "values": v})
    return {"id": sid, "title": env.get("title"), "version": env["version"], "latest": res["latest"], "status": res["status"],
            "rows": ds.rows, "columns": [{f: c.get(f) for f in ("key", "name", "unit", "dtype", "role")} for c in ds.columns],
            "cols": cols, "producer": {k: (env.get("producer") or {}).get(k) for k in ("module", "env_name", "item_name")}}


class Handler(labserve.ModuleHandler):
    server_version = "FolioRechner/1.0"
    module_id = "rechner"
    static_dir = STATIC
    errors = ((E.CalcError, 400), (U.UnitError, 400), (E.DimError, 400), (EnvError, 400))
    max_json = 64 << 20                                   # the page sends the whole working state with every request

    def before(self, method, path, query):
        if method == "POST":
            sync_library()

    def _fail(self, e):
        """An error answers in the language of the page (`ui_lang` / `unc_lang` of the request) when the message has an English wording."""
        if isinstance(e, (E.CalcError, U.UnitError, E.DimError, EnvError, ValueError)) and not isinstance(e, labserve.HttpError):
            try:
                d = self.json() if self.command == "POST" else {}
                lang = d.get("ui_lang") or d.get("unc_lang") or ""
            except Exception:  # noqa: BLE001 - the answer must not fail because of the language
                lang = ""
            if str(lang).lower().startswith("en"):
                text = MSG.en(str(e))
                if text != str(e):
                    try:
                        e = type(e)(text)
                    except Exception:  # noqa: BLE001
                        e = ValueError(text)
        super()._fail(e)

    def get(self, path, query):
        if path == "/api/meta":
            sync_library()
            return dict(meta_payload(), library_sync=library_sync())    # outside the cached part: it changes with the file
        if path == "/matpanel.js":
            return self.send_static("matpanel.js") or None
        return None

    def post(self, p, query):
        req = self.json()
        if p.startswith("/api/env/"):
            # A2: der ganze Arbeitsstand (Blätter, Variablen, Grafik) ist der Seitenzustand der Umgebung; keine Dateien
            return ENVS.route(p.rsplit("/", 1)[1], req, list)
        if p.startswith("/api/index/"):                # A7: Projektindex
            import labindex
            return labindex.route(ENVS, "rechner", __version__, p.rsplit("/", 1)[1], req)
        if p.startswith("/api/prov/"):                 # A8: Herkunftskette, Abhängigkeiten
            import labprov
            return labprov.route(ENVS, p.rsplit("/", 1)[1], req)
        if p.startswith("/api/unc/"):                  # Messunsicherheit: Messmittel, Vorschau im ±-Fenster, Verfahren
            import labunc
            return labunc.route(unc_envs(), p.rsplit("/", 1)[1], req)
        if p.startswith("/api/matrix/"):               # Matrixfenster: Eigenschaften, Zerlegungen, Variablen bestimmen
            from . import matroutes as MR
            known = None
            if req.get("envs") is not None:            # cells may name what the sheet defines (k = 5)
                from . import dsvars as DV
                from . import workspace as W
                load_own_instruments()
                known = W.scalars_of(W.sheet_context(DV.attach({**req, "unc": "off"}, ENVS), req.get("env")))
            return MR.route(p.rsplit("/", 1)[1], req, known)
        if p == "/api/materials":                      # Werkstoffdatenbank für die Auswahl in der Bibliothek
            return materials_payload(req.get("lang") or "de")
        if p == "/api/material":
            from labcalc import materials as MAT
            try:
                return MAT.card(req.get("id") or "", req.get("lang") or "de")
            except MAT.MatError as e:
                raise labserve.HttpError(400, str(e)) from None
        if p == "/api/eval":
            if req.get("envs") is not None:            # one line in the context of a sheet: matrix window, equation system
                from . import dsvars as DV
                from . import workspace as W
                load_own_instruments()
                req = W.with_line_context(DV.attach({**req, "unc": "off"}, ENVS))
            out = CON.evaluate_safe(req)
            self.send_json(out, 400 if out.get("error") else 200)    # the page reads the line error from the body
            return True
        if p == "/api/sheet":
            return S.eval_sheet(req)
        if p == "/api/workspace":
            from . import dsvars as DV
            from . import workspace as W
            load_own_instruments()
            return W.evaluate(DV.attach(req, ENVS))    # DP-11: Datensatz-Spalten als Listenvariablen
        if p == "/api/workspace/compare":              # Messunsicherheit einer Zeile nach allen vier Verfahren
            from . import dsvars as DV
            from . import workspace as W
            load_own_instruments()
            return W.compare_line(DV.attach(req, ENVS))
        if p == "/api/export/csv":                     # results of all sheets as CSV (lists and matrices: one row per entry)
            from . import dsvars as DV
            from . import export as X
            load_own_instruments()
            return {"filename": "rechner-ergebnisse.csv", "csv": X.results_csv(DV.attach(req, ENVS), req.get("lang") or "de")}
        if p == "/api/dataset":                        # DP-M6: Tabelle aus einem Datensatz der Datenaufbereitung
            return dataset_route(req)
        if p == "/api/graph":
            from . import dsvars as DV
            from . import graph as G
            from . import workspace as W
            if req.get("envs") is not None:            # the graph sees what the sheet sees (line variables included)
                load_own_instruments()
                req = W.with_sheet_context(DV.attach({**req, "unc": "off"}, ENVS))
            return G.compute(req)
        if p == "/api/recognize":
            from . import recognize as RC
            return RC.recognize(req.get("name") or "", req.get("unit") or "", req.get("kind"), req.get("lang", "de"))
        if p == "/api/goal":
            from . import dsvars as DV
            from . import workspace as W
            load_own_instruments()
            return W.goal(DV.attach(req, ENVS))
        if p == "/api/curve":
            from . import dsvars as DV
            from . import workspace as W
            load_own_instruments()
            return W.card_curve(DV.attach(req, ENVS))
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            return self._bundle(p, req)
        return None

    def _bundle(self, p, req):
        from . import bundle as B
        from . import dsvars as DV
        if p == "/api/bundle/rebuild":
            src = req.get("source") or {}
            old = src.get("request") or {}
            req = {**old, **{k: v for k, v in req.items() if k != "source"}}
        req = DV.attach(req, ENVS)                     # DP-11: live = neueste Version, gepinnt bleibt
        load_own_instruments()
        lang = req.get("lang", "de")
        if not req.get("own_equations"):               # der Bericht behält seine Fassung der eigenen Gleichungen
            req["own_equations"] = L.own_copies(req.get("envs"))
        with L.using(req["own_equations"]):
            return B.build(req, lang=lang, include=req.get("include"), title=req.get("title"))      # ValueError -> 400

def env_bundle(_stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung aus dem Berichtsauftrag ihrer Seite (keine Dateien)."""
    from . import bundle as B
    from . import dsvars as DV
    sync_library()
    req = DV.attach({**report, "lang": lang}, ENVS)
    load_own_instruments()
    if not req.get("own_equations"):
        req["own_equations"] = L.own_copies(req.get("envs"))
    with L.using(req["own_equations"]):
        return B.build(req, lang=lang, include=req.get("include"), title=req.get("title"))


def env_default_report(_stored, client: dict, _eid: str = "") -> dict | None:
    """Umgebungen, die vor dem Import aus Folio gespeichert wurden: Blätter, Werte und Variablen aus dem Seitenzustand; Diagramme
    brauchen die Seite (Kurvendaten) und fehlen, bis die Umgebung einmal geöffnet war."""
    ex = (client or {}).get("extra") or {}
    if not isinstance(ex, dict) or not ex.get("envs"):
        return None
    vars_ = ex.get("vars") or {}
    mats: dict = {}                                     # Matrizen erst mit dem Berichtsauftrag der Seite
    return {"values": ex.get("values") or [], "vars": vars_, "dsvars": ex.get("dsvars") or [], "plots": [],
            "envs": [{"id": e.get("id"), "name": e.get("name"), "items": e.get("items") or [], "derive": e.get("derive") is not False,
                      **({"unc": e["unc"]} if isinstance(e.get("unc"), dict) else {})}
                     for e in ex["envs"] if isinstance(e, dict)],
            "matrices": mats, "angle": ex.get("angle"), "complex": ex.get("complex"), "digits": ex.get("digits"),
            "include": {}, "title": "Berechnung"}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rechner, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8767, default_out=str(ROOT / "Ausgaben"))     # --aus / --kein-browser still work
    a = ap.parse_args(argv)
    global ENVS
    ENVS = ModuleEnvs(Path(a.out).resolve(), "rechner")
    ENVS.env_bundle = env_bundle
    ENVS.env_default_report = env_default_report
    return labserve.serve(Handler, port=a.port, name="Rechner", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())