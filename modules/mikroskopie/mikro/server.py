"""Lokale Oberflaeche des Mikroskopie-Moduls.

Laeuft nur auf 127.0.0.1 und ruft nichts aus dem Netz ab. Die Bilder bleiben im Speicher; geschrieben wird erst
bei "Exportieren".

Start:  python -m mikro.server  [--port 8766] [--aus Ausgaben] [--kein-browser]
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import sys
import threading
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

_SDK = Path(__file__).resolve().parents[3] / "sdk" / "python"
if _SDK.is_dir() and str(_SDK) not in sys.path:
    sys.path.insert(0, str(_SDK))

import labcite  # noqa: E402
import labfs  # noqa: E402
import labserve  # noqa: E402
from labproject import EnvError, ModuleEnvs  # noqa: E402

from . import charts as C
from . import measure as M
from . import messages as MSG
from . import ops
from . import threshold as TH
from .analysis import cache_drop, cached_apply, display_for_pre, run
from .imageio import load_bytes, sample_image

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
MAX_ROWS = 5000


class State:
    def __init__(self, out_root: Path):
        self.images: dict = {}       # id -> Stack (Original)
        self.raw: dict = {}          # id -> Rohdaten der Datei
        self.lock = threading.Lock()
        self.out_root = out_root
        self.envs = ModuleEnvs(out_root, "mikroskopie")   # A2: Umgebungen im aktiven Projekt
        # Eigene Gleichungen: in der Bibliothek der Suite (die frühere Datei wird einmal übernommen)
        import lablib
        self.eqs = lablib.view(out_root, "equation", "mikroskopie", out_root / "eigene_gleichungen.json", "folio-gleichungen/1")


STATE: State | None = None


def _unc_ready():
    """Eigene Messmittel der Suite für die Unsicherheitsrechnung bekannt machen (vor jeder Auswertung)."""
    import labunc
    labunc.ensure_own(STATE.envs)


def unc_payload(a, lang: str = "de") -> dict:
    """Messunsicherheit und eigene Gleichungen eines Arbeitsstands (leer ohne Einstellung bzw. Gleichungen)."""
    from . import uncertainty as UNC
    out = {}
    unc = UNC.evaluate_all(a, (a.state.get("unc") or {}).get("lang") or lang) if a.state.get("unc") else None
    if unc:
        out["unc"] = unc
    defs = a.state.get("equations")
    if a.part is not None:
        variables, eqs = UNC.evaluate_equations(a, unc, defs, lang)
        out["variables"] = [{"name": k, **v} for k, v in variables.items()]
        if eqs:
            out["equations"] = eqs
    return out


def add_image(st, data: bytes, name: str, iid: str | None = None) -> dict:
    keep = iid is None
    iid = iid or uuid.uuid4().hex[:10]
    with STATE.lock:
        STATE.images[iid] = st
        STATE.raw[iid] = data
    if keep:
        STATE.envs.remember(iid, data, name, 0, name)
    d = st.describe()
    d["id"] = iid
    return d


def env_bundle(stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung (nicht der aktiven) aus ihren Bildern und dem Berichtsauftrag der
    Seite (Körper von /api/bundle: items[{id, state}])."""
    from . import bundle as B
    by_id = {iid: (raw, fname) for iid, raw, fname, _i, _n, _x in stored}
    items, req_items = [], []
    _unc_ready()
    for it in report.get("items") or []:
        got = by_id.get(it.get("id"))
        if got is None:
            continue
        raw, fname = got
        st = load_bytes(raw, fname)
        state = it.get("state") or {}
        items.append((st, raw, state))
        req_items.append({"name": st.name, "state": state})
    if not items:
        raise EnvError("Kein Bild dieser Umgebung im Berichtsstand")
    request = {"items": req_items, "lang": lang, "include": report.get("include") or {},
               "title": report.get("title") or None, "slug": None,
               **({"device": report["device"]} if report.get("device") else {})}
    return B.build(items, request, lang=lang, include=request["include"], title=request["title"])


def reload_env() -> list[dict]:
    """Bilder der aktiven Umgebung neu einlesen (A2); IDs bleiben gleich."""
    with STATE.lock:
        STATE.images.clear()
        STATE.raw.clear()
    cache_drop()
    out = []
    for iid, raw, fname, _idx, _name, _extra in STATE.envs.stored():
        try:
            out.append(add_image(load_bytes(raw, fname), raw, fname, iid))
        except ValueError:
            continue
    return out


clean = labserve.clean_json


def get_image(iid):
    st = STATE.images.get(iid)
    if st is None:
        raise LookupError("Bild nicht geladen")
    return st


def processed(iid, pipeline) -> ops.Proc:
    """Protokoll anwenden, Ergebnis zwischenspeichern (die Oberflaeche fragt oft nach demselben Stand)."""
    return cached_apply(get_image(iid), pipeline or [], "de")     # derselbe Speicher wie run(): Messen, Partikel, Export, Bericht


def proc_info(iid, proc: ops.Proc) -> dict:
    d = proc.stack.describe()
    d["id"] = iid
    d["steps"] = proc.steps
    d["thr"] = proc.thr
    d["notes"] = proc.notes
    d["has_pre"] = proc.pre is not None
    return d


def state_of(req) -> dict:
    """Arbeitsstand aus einer Anfrage (gleiche Form wie im Bericht gespeichert)."""
    st = {k: req.get(k) for k in ("pipeline", "slice", "display", "calib", "rois", "particles", "region", "scalebar", "compare")}
    for k in ("unc", "equations", "ext_values", "scale_origin", "grain", "phases"):   # nur, wenn gesetzt
        if req.get(k):
            st[k] = req[k]
    return st


def png_bytes(rgb_or_rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb_or_rgba).save(buf, format="PNG")
    return buf.getvalue()


def meta_payload() -> dict:
    return {
        "ops": ops.OPS,
        "methods": {k: v[0] for k, v in TH.METHODS.items()},
        "luts": C.all_luts(),
        "particle_defaults": M.DEFAULT_PARTICLE,
        "out_root": str(STATE.out_root),
        "version": __import__("mikro").__version__,
        "equations": _eq_items(),
        "library_sync": __import__("lablib").sync_status(STATE.out_root),   # None, or what the shared library could not load
    }


def _sync_library():
    """Eigene Einheiten und Konstanten aus dem Sammelfenster für die Gleichungen übernehmen."""
    import lablib
    if STATE is not None:
        try:
            lablib.sync(STATE.out_root)
        except (OSError, ValueError):
            pass


def _eq_items() -> list:
    try:
        return STATE.eqs.items()
    except (OSError, ValueError):
        return []


def particle_payload(a) -> dict:
    p = a.part
    rows = p["rows"]
    return {"count": len(rows), "rows": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS,
            "summary": p["summary"], "overlay": base64.b64encode(png_bytes(M.outline_rgba(p["labels"]))).decode("ascii")}


# ----------------------------------------------------------------------------- Datensatz (I-04)
def _ds_open(sid: str, mode: str, version=None):
    """(Datensatz, Umschlag, neueste Version) einer Freigabe; live = neueste Version, pin = die genannte."""
    from labshare import open_dataset
    return open_dataset(STATE.envs, "mikroskopie", sid, mode, version)


def dataset_route(action: str, req: dict) -> dict:
    """columns = Längenspalten des Datensatzes; compare = Vergleichsverteilung (Werte in m, Kennwerte in `unit`);
    latest = neueste Version je Freigabe (für „live“ verbundene Vergleiche)."""
    from labdataset import DatasetError

    from . import compare as CMP
    sid = str(req.get("id") or "")
    mode = "pin" if req.get("mode") == "pin" else "live"
    try:
        if action == "columns":
            ds, env, latest = _ds_open(sid, mode, req.get("version"))
            return {"columns": CMP.length_columns(ds), "title": env.get("title"), "version": env["version"],
                    "latest": latest, "rows": ds.rows}
        if action == "compare":
            ds, env, latest = _ds_open(sid, mode, req.get("version"))
            rec = CMP.record(ds, env, sid, mode, str(req.get("key") or ""))
            out = {"cmp": rec, "latest": latest}
            if req.get("unit"):
                out["stats"] = CMP.stats(CMP.in_unit(rec, str(req["unit"])))
            return out
        if action == "latest":
            from labshare import Sharebox
            STATE.envs.ensure()
            box = Sharebox(STATE.envs.suite, STATE.envs.project)
            out = {}
            for s in {str(x) for x in (req.get("ids") or [])}:
                try:
                    out[s] = box.resolve({"id": s, "mode": "live"}).get("latest")
                except (EnvError, OSError, ValueError):
                    out[s] = None
            return {"latest": out}
    except CMP.CompareError as e:
        raise ops.OpError(str(e)) from None
    except DatasetError as e:
        raise ops.OpError(str(e)) from None
    raise LookupError("Unbekannte Aktion")


# ----------------------------------------------------------------------------- Export
def _write_csv(path: Path, rows: list[dict], cols: list[str] | None = None):
    cols = cols or [k for k in rows[0] if not k.startswith("_")]
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";")
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else (f"{r[c]:.6g}".replace(".", ",") if isinstance(r.get(c), float) else r.get(c))
                    for c in cols])
    labfs.atomic_write_text(path, buf.getvalue(), encoding="utf-8-sig")


def export(iid, req) -> dict:
    import matplotlib.pyplot as plt
    st = get_image(iid)
    state = state_of(req)
    _unc_ready()
    a = run(st, state, "de")
    stem = labfs.safe_name(Path(st.name).stem, default="Bild")
    folder = STATE.out_root / stem
    if folder.exists() and any(folder.iterdir()) and not req.get("overwrite"):
        return {"exists": True, "folder": str(folder)}
    folder.mkdir(parents=True, exist_ok=True)
    files = []

    def fig(f, name):
        f.savefig(folder / name, dpi=200, bbox_inches="tight")
        plt.close(f)
        files.append(name)

    disp = display_for_pre(a) if a.kind == "binary" else (state.get("display") or {})
    base = a.intensity if a.kind == "binary" else a.img
    rgb = C.render(base, "rgb" if base.ndim == 3 else "gray", disp)
    sb = state.get("scalebar")
    fig(C.fig_image(rgb, a.calib, "de", rois=state.get("rois"), scalebar=sb), "bild.png")
    if a.kind == "binary":
        Image.fromarray((a.img > 0).astype(np.uint8) * 255).save(folder / "maske.png")
        files.append("maske.png")
    if a.measurements:
        _write_csv(folder / "messungen.csv", a.measurements,
                   ["Label", "Type", "Area", "Mean", "StdDev", "Min", "Max", "Median", "X", "Y", "Perim.", "Length", "Angle"])
        files.append("messungen.csv")
    if a.part:
        rows = a.part["rows"]
        if rows:
            _write_csv(folder / "partikel.csv", rows)
            files.append("partikel.csv")
        _write_csv(folder / "zusammenfassung.csv", [a.part["summary"]])
        files.append("zusammenfassung.csv")
        fig(C.fig_image(rgb, a.calib, "de", overlay=M.outline_rgba(a.part["labels"]), scalebar=sb,
                        labels=[r["_px"] for r in rows] if len(rows) <= 300 else None), "partikel.png")
        if len(rows) >= 3:
            unit = a.calib.unit if a.calib.calibrated else "px"
            fig(C.fig_sizes(rows, unit, "de"), "groessenverteilung.png")
        from .bundle import _overlay
        ov = _overlay(a)
        if ov:                                          # I-04: Vergleichsverteilung aus einem Datensatz
            fig(C.fig_sizes_overlay(ov["ecd"], ov["vals"], a.calib.unit, "de", ("Partikel", ov["cmp"].get("name") or "Datensatz"),
                                    weights=ov["w"]),
                "vergleichsverteilung.png")
            names = {"D10": "D10 (Q0)", "D50": "D50 (Q0)", "D90": "D90 (Q0)", "Dv10": "Dv10 (Q3)", "Dv50": "Dv50 (Q3)",
                     "Dv90": "Dv90 (Q3)", "mean": "Mittelwert (Q0)", "sd": "Std.-Abw. (Q0)"}
            _write_csv(folder / "vergleichsverteilung.csv",
                       [{"Grösse": names.get(k, k), "Partikel": ov["s_img"][k], "Datensatz": ov["s_ds"][k]}
                        for k in ("n", "D10", "D50", "D90", "Dv10", "Dv50", "Dv90", "mean", "sd")])
            files.append("vergleichsverteilung.csv")
        extra = unc_payload(a, "de")
        if extra.get("unc"):                            # Messunsicherheit: Ergebnis je Kennwert (Budgets im Bericht)
            _write_csv(folder / "messunsicherheit.csv",
                       [{"Kennwert": r.get("label") or k, "Ergebnis": r.get("error") or r.get("text"), "u": r.get("u"),
                         "U": r.get("U"), "k": r.get("k"), "Verfahren": r.get("method_name"), "Modell": r.get("model")}
                        for k, r in extra["unc"]["results"].items()])
            files.append("messunsicherheit.csv")
        if extra.get("equations"):
            _write_csv(folder / "gleichungen.csv",
                       [{"Symbol": e.get("sym"), "Ausdruck": e.get("expr"), "Wert": e.get("value"), "Einheit": e.get("unit"),
                         "Ergebnis": e.get("text_pm") or e.get("text") or e.get("error")} for e in extra["equations"]])
            files.append("gleichungen.csv")
    if a.intensity.ndim == 2:
        fig(C.fig_hist(a.intensity, "de", a.proc.thr), "histogramm.png")
    lines = [f"Bild: {st.name}  ({st.width}×{st.height} px, {st.type_label()}, {st.slices} Ebene(n))",
             ("Kalibrierung: " + (f"{a.calib.pw:g} {a.calib.unit}/px (quadratische Pixel"
                                  + (", angenommen" if a.calib.square_assumed else "") + ")" if a.calib.square
                                  else f"Pixelbreite {a.calib.pw:g} {a.calib.unit}, Pixelhöhe {a.calib.ph:g} {a.calib.unit}")
              if a.calib.calibrated else "Kalibrierung: keine"),
             "", "Protokoll:"]
    lines += [f"  {i}. {s}" for i, s in enumerate(a.proc.steps, 1)] or ["  (keine Bearbeitung)"]
    lines += ["", "Protokoll als JSON (in der Oberfläche unter Protokoll ▸ Laden wieder einlesbar):",
              json.dumps(state.get("pipeline") or [], ensure_ascii=False)]
    if a.part:
        lines += ["", "Partikelanalyse: " + json.dumps(clean(state.get("particles")), ensure_ascii=False)]
    labfs.atomic_write_text(folder / "protokoll.txt", "\n".join(lines) + "\n")
    files.append("protokoll.txt")
    return {"folder": str(folder), "files": files}


# ----------------------------------------------------------------------------- HTTP (labserve)
def _equations(action: str, req: dict):
    """Eigene Gleichungen (labcalc.formulas): Liste, Speichern, Löschen, Export, Import."""
    from labcalc import formulas as F
    S = STATE.eqs
    if action == "list":
        return {"items": S.items()}
    if action == "save":
        d = F.clean_defs([req.get("item") or {}])
        if not d:
            raise ops.OpError("Gleichung leer")
        x = d[0]
        err = F.check_name(x["sym"])
        if err:
            raise ops.OpError(err)
        if x["expr"]:                                      # Schreibfehler schon beim Speichern melden (nicht erst in der Liste)
            from labcalc import expr as _E
            _E.parse(x["expr"])
        if x.get("source"):
            e = labcite.errors(x["source"])
            if e:
                raise ops.OpError("Quelle: " + "; ".join(e))
            x["source"] = labcite.clean(x["source"])
        x["id"] = (req.get("item") or {}).get("id")
        return {"item": S.merge(x), "items": S.items()}
    if action == "delete":
        S.delete(req.get("id"))
        return {"items": S.items()}
    if action == "export":
        return {"text": json.dumps(S.export(), ensure_ascii=False, indent=1),
                "filename": "eigene_gleichungen.json", "mime": "application/json"}
    if action == "import":
        n = S.import_(req.get("data") or {}, bool(req.get("replace")))
        return {"added": n, "items": S.items()}
    return None


def _bundle(p: str, req: dict):
    from . import bundle as B
    items, req_items = [], []
    if p == "/api/bundle":
        for it in req.get("items", []):
            st = get_image(it.get("id"))
            state = it.get("state") or {}
            items.append((st, STATE.raw[it["id"]], state))
            req_items.append({"name": st.name, "state": state})
    else:
        src = req.get("source") or {}
        files = {k: base64.b64decode(v) for k, v in (src.get("files") or {}).items()}
        for it in (src.get("request") or {}).get("items", []):
            data = files.get(it["name"])
            if data is None:
                raise ops.OpError(f"Quelldatei {it['name']} fehlt im Bundle")
            items.append((load_bytes(data, it["name"]), data, it.get("state") or {}))
            req_items.append(it)
        old = src.get("request") or {}
        req = {**old, **{k: v for k, v in req.items() if k != "source"}}
    if not items:
        raise ops.OpError("Kein Bild gewählt.")
    request = {"items": req_items, "lang": req.get("lang", "de"), "include": req.get("include") or {},
               "title": req.get("title") or None, "slug": req.get("slug") or None}
    # the hub's figure styles and the describe request for its editing window pass through (labbundle)
    for k in ("styles", "describe_figures", "preview", "device"):
        if k in req:
            request[k] = req[k]
    return B.build(items, request, lang=request["lang"], include=request["include"], title=request["title"])


class Handler(labserve.ModuleHandler):
    server_version = "FolioMikro/1.0"
    module_id = "mikroskopie"
    static_dir = STATIC
    errors = ((ops.OpError, 400), (EnvError, 400))
    max_json = 400 << 20                 # der Neuaufbau eines Berichts bringt die Bilder als Base64 mit

    def send_json(self, obj, code: int = 200) -> None:
        """Every error text (the answer of a failed request and errors inside results) gets its English wording as `error_en`
        (mikro/messages.py); the page shows the one of its language."""
        super().send_json(MSG.annotate(obj), code)

    def before(self, method, path, query):
        if method == "POST":
            _sync_library()

    def get(self, path, query):
        if path == "/api/meta":
            return meta_payload()
        return None

    def post(self, p, query):
        if p in ("/api/load", "/api/sample"):
            if p == "/api/sample":
                data, name = sample_image()
            else:
                name = (query.get("name") or ["Bild.tif"])[0]
                data = self.body()
            return add_image(load_bytes(data, name), data, name)
        if p == "/api/remove":
            iid = self.json().get("id")
            with STATE.lock:
                gone = STATE.images.pop(iid, None)
                STATE.raw.pop(iid, None)
            if gone is not None:
                cache_drop(gone)
            STATE.envs.forget(str(iid))
            return {"ok": True}
        if p.startswith("/api/env/"):
            return STATE.envs.route(p.rsplit("/", 1)[1], self.json(), reload_env)
        if p.startswith("/api/index/"):                # A7: Projektindex
            import labindex
            return labindex.route(STATE.envs, "mikroskopie", __import__("mikro").__version__, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/prov/"):                 # A8: Herkunftskette, Abhängigkeiten
            import labprov
            return labprov.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p == "/api/process":
            req = self.json()
            return proc_info(req.get("id"), processed(req.get("id"), req.get("pipeline")))
        if p == "/api/pixels":
            # Rohwerte einer Ebene: Graustufen als float32 (little endian), RGB als uint8 RGBRGB...
            req = self.json()
            proc = processed(req.get("id"), req.get("pipeline"))
            st = proc.stack
            s = min(max(int(req.get("slice") or 0), 0), st.slices - 1)
            if req.get("which") == "pre" and proc.pre is not None:
                arr, kind = proc.pre[min(s, proc.pre.shape[0] - 1)], "gray"
            else:
                arr, kind = st.data[s], st.kind
            body = np.ascontiguousarray(arr, dtype=np.uint8 if kind == "rgb" else "<f4").tobytes()
            return labserve.Raw(body, "application/octet-stream",
                                headers={"X-Kind": kind, "X-W": arr.shape[1], "X-H": arr.shape[0], "X-Slices": st.slices})
        if p == "/api/threshold":
            req = self.json()
            proc = processed(req.get("id"), req.get("pipeline"))
            st = proc.stack
            if st.kind != "gray":
                raise ops.OpError("Schwellen gehen nur mit Graustufenbildern.")
            s = min(max(int(req.get("slice") or 0), 0), st.slices - 1)
            src = st.data if req.get("stack") else st.data[s]
            method = req.get("method") or "default"
            if method == "all":
                return {"all": {k: TH.auto_range(src, st.bitdepth, k, bool(req.get("dark", True))) for k in TH.METHODS}}
            return TH.auto_range(src, st.bitdepth, method, bool(req.get("dark", True)))
        if p == "/api/measure":
            req = self.json()
            a = run(get_image(req.get("id")), {**state_of(req), "particles": None}, "de", with_particles=False)
            return {"rows": a.measurements, "unit": a.calib.unit if a.calib.calibrated else "px", "on_pre": a.pre is not None}
        if p == "/api/profile":
            req = self.json()
            a = run(get_image(req.get("id")), {**state_of(req), "rois": [], "particles": None}, "de", with_particles=False)
            r = req.get("roi") or {}
            d, v = M.sample_line(a.intensity, r["x1"], r["y1"], r["x2"], r["y2"], int(r.get("width") or 1))
            k = M.line_scale(a.calib, r["x2"] - r["x1"], r["y2"] - r["y1"])     # pw und ph je nach Richtung
            return {"d": d * k, "v": v, "unit": a.calib.unit if a.calib.calibrated else "px"}
        if p == "/api/particles":
            req = self.json()
            state = state_of(req)
            state["particles"] = req.get("params") or {}
            state["rois"] = []
            _unc_ready()
            a = run(get_image(req.get("id")), state, "de")
            out = particle_payload(a)
            out["unit"] = a.calib.unit if a.calib.calibrated else "px"
            out.update(unc_payload(a, req.get("lang") or "de"))
            return out
        if p in ("/api/grain", "/api/phases"):         # Korngrösse (Linienschnitt, Planimetrie) bzw. Phasenanteile (Fläche, Punktzählung)
            req = self.json()
            key = p.rsplit("/", 1)[1]
            state = {**state_of(req), "particles": None, "rois": [], "grain": None, "phases": None, key: req.get("params") or {}}
            a = run(get_image(req.get("id")), state, "de", with_particles=False)
            return {"result": a.grain if key == "grain" else a.phases}
        if p == "/api/unccompare":                     # alle vier Verfahren für einen Kennwert
            from . import uncertainty as UNC
            req = self.json()
            state = state_of(req)
            state["particles"] = req.get("params") or {}
            state["rois"] = []
            _unc_ready()
            a = run(get_image(req.get("id")), state, "de")
            return UNC.compare(a, str(req.get("name") or "D50"), req.get("lang"))      # ValueError: 400
        if p.startswith("/api/unc/"):                  # Messunsicherheit: Messmittel, Vorschau, Verfahren (labunc)
            import labunc
            return labunc.route(STATE.envs, p.rsplit("/", 1)[1], self.json())
        if p.startswith("/api/equations/"):
            action = p.rsplit("/", 1)[1]
            return _equations(action, {} if action == "list" else self.json())
        if p == "/api/export":
            req = self.json()
            return export(req.get("id"), req)
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            _unc_ready()
            return _bundle(p, self.json())
        if p.startswith("/api/dataset/"):              # I-04: Vergleichsverteilung aus einem Datensatz
            return dataset_route(p.rsplit("/", 1)[1], self.json())
        return None


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="Mikroskopie, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8766, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    STATE.envs.env_bundle = env_bundle
    Handler.out_root = STATE.out_root
    print(f"Exporte gehen nach {STATE.out_root}")
    return labserve.serve(Handler, port=a.port, name="Mikroskopie", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
