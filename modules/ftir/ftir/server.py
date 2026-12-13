"""Lokale Oberfläche des FTIR-Moduls.

Läuft nur auf 127.0.0.1 und ruft nichts aus dem Netz ab. Spektren bleiben im Speicher; geschrieben wird nur bei
"Exportieren" und in eigene Bibliotheken (<ausgaben>/bibliotheken).

Start:  python -m ftir.server  [--port 8767] [--out Ausgaben] [--no-browser]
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
from collections import OrderedDict
from pathlib import Path
from urllib.parse import unquote

import numpy as np

_SDK = Path(__file__).resolve().parents[3] / "sdk" / "python"
if _SDK.is_dir() and str(_SDK) not in sys.path:
    sys.path.insert(0, str(_SDK))

import labcite  # noqa: E402
import labfs  # noqa: E402
import labserve  # noqa: E402
import labunc  # noqa: E402
from labproject import EnvError, ModuleEnvs  # noqa: E402
import lablib  # noqa: E402

from . import __version__  # noqa: E402
from . import charts as C
from . import groups as GR
from . import peaks as PK
from . import process as PR
from . import quality as QA
from . import samples as SM
from . import search as SR
from . import uncert as UC
from .analysis import FUNCTIONS_DOC, arr, run
from .library import GRID, MODEL_ID, Libraries, prep
from . import messages as MSG
from .readers import (XUNIT_CHOICES, XUNIT_EN, YUNIT_CHOICES, YUNIT_EN, YUNITS, ReadError, Spectrum, load_bytes, to_csv,
                      to_jcamp)

STATIC = Path(__file__).resolve().parent / "static"
ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 200 * 1024 * 1024


class Item:
    def __init__(self, sp: Spectrum, raw: bytes, fname: str, idx: int):
        self.sp, self.raw, self.fname, self.idx = sp, raw, fname, idx


class State:
    def __init__(self, out_root: Path):
        self.items: dict[str, Item] = {}
        self.cache: OrderedDict = OrderedDict()
        self.lock = threading.Lock()
        self.out_root = out_root
        self.libs = Libraries(out_root / "bibliotheken")
        self.eqs = lablib.view(out_root, "equation", "ftir", out_root / "eigene_gleichungen.json", "folio-gleichungen/1")
        self.envs = ModuleEnvs(out_root, "ftir")                         # A2: Umgebungen im aktiven Projekt
        self.reload_errors: list[str] = []                               # Einträge, die beim Wiederherstellen fehlschlugen
        self.sync_error: str | None = None                               # Fehler der gemeinsamen Bibliothek (Sammelfenster)
        self.own_error: str | None = None                                # Fehler der eigenen Messmittel


STATE: State | None = None


def _on_library(lib):
    """Eigene IR-Banden in die Korrelationstabelle (Gruppenbewertung, Bandenzuordnung)."""
    import labentry as LE
    from labcalc import irbands as IRB
    IRB.set_own(LE.rows_of(LE.irband_row, lib.items("irband")))


lablib.on_sync(_on_library)


def sync_library():
    """Änderungen aus dem Sammelfenster übernehmen: Banden, Einheiten, Konstanten. Ein Fehler wird gemerkt (meta)."""
    if STATE is not None:
        STATE.sync_error = lablib.sync_quiet(STATE.out_root)


def item(iid) -> Item:
    it = STATE.items.get(iid)
    if it is None:
        raise LookupError("Spektrum nicht geladen")
    return it


def processed(iid, pipeline) -> PR.Proc:
    key = (iid, json.dumps(pipeline or [], sort_keys=True))
    with STATE.lock:
        if key in STATE.cache:
            STATE.cache.move_to_end(key)
            return STATE.cache[key]
    proc = PR.apply(item(iid).sp, pipeline or [])
    with STATE.lock:
        STATE.cache[key] = proc
        while len(STATE.cache) > 24:
            STATE.cache.popitem(last=False)
    return proc


def add_item(sp: Spectrum, raw: bytes, fname: str, idx: int, iid: str | None = None) -> dict:
    keep = iid is None
    iid = iid or uuid.uuid4().hex[:10]
    with STATE.lock:
        STATE.items[iid] = Item(sp, raw, fname, idx)
    if keep:
        ro = (sp.meta or {}).get("read_opts")
        if ro:                                         # Einheitenwahl beim Einlesen geht mit der Umgebung mit
            STATE.envs.remember(iid, raw, fname, idx, sp.name, read=ro)
        else:
            STATE.envs.remember(iid, raw, fname, idx, sp.name)
    return describe(iid)


def reread(req) -> dict:
    """Spektrum mit gewählten Einheiten neu einlesen (für Dateien, die x- oder y-Einheit nicht angeben)."""
    iid = str(req.get("id") or "")
    it = item(iid)
    opts = {"xunit": req.get("xunit") or "auto", "yunit": req.get("yunit") or "auto"}
    sps = load_bytes(it.raw, it.fname, opts)
    if it.idx >= len(sps):
        raise ReadError(f"{it.fname}: Spektrum {it.idx + 1} fehlt")
    sp = sps[it.idx]
    sp.name = it.sp.name
    with STATE.lock:
        STATE.items[iid] = Item(sp, it.raw, it.fname, it.idx)
        for k in [k for k in STATE.cache if k[0] == iid]:
            STATE.cache.pop(k, None)
    STATE.envs.set_extra(iid, read=sp.meta.get("read_opts"))
    return {"spectrum": describe(iid)}


def describe(iid) -> dict:
    it = item(iid)
    d = it.sp.describe()
    d.update(id=iid, file=it.fname, idx=it.idx)
    src = (it.sp.meta or {}).get("dataset") or {}
    if src.get("share"):                               # DP-13: neueste Version des Datensatzes (für „aktualisieren“)
        d["ds_latest"] = ds_latest(src["share"])
    return d


# ----------------------------------------------------------------------------- DP-13: Spektren aus Datensatz
def _box():
    from labshare import Sharebox
    STATE.envs.ensure()
    return Sharebox(STATE.envs.suite, STATE.envs.project)


def ds_latest(sid: str) -> int | None:
    try:
        return _box().resolve({"id": sid, "mode": "live"}, "ftir").get("latest")
    except (EnvError, OSError, ValueError):
        return None


def ds_list() -> dict:
    """Datensätze (`data.table`), die an das FTIR adressiert sind, mit Spalten und Vorschlag x/y je Spalte."""
    from labshare import DATA_KIND
    from . import dataset as DS
    box = _box()
    out = []
    for m in box.list("ftir", DATA_KIND):
        try:
            env = box.get(m["id"], None, "ftir")
        except EnvError:
            continue
        h, p = env.get("dataset") or {}, m.get("producer") or {}
        out.append({"id": m["id"], "title": m.get("title"), "latest": m.get("latest"), "modified": m.get("modified"),
                    "rows": h.get("rows"), "producer": {k: p.get(k) for k in ("module", "env_name", "item_name")},
                    "columns": [dict({k: c.get(k) for k in ("key", "name", "unit", "dtype", "kind")}, guess=DS.guess(c))
                                for c in h.get("columns") or []]})
    return {"datasets": out}


def ds_open(sid: str, mode: str, version=None):
    from labshare import dataset_of
    box = _box()
    res = box.resolve({"id": sid, "mode": mode, "version": version}, "ftir")
    if res["status"] == "failed":
        raise EnvError(res.get("error") or "Datensatz nicht verfügbar")
    env = res["envelope"]
    return dataset_of(env, box.base / sid), env


def _ds_source(sid: str, env: dict, mode: str) -> dict:
    p = env.get("producer") or {}
    return {"share": sid, "title": env.get("title"), "version": env["version"], "mode": mode,
            "producer": {k: p.get(k) for k in ("module", "env_name", "item_name")}}


def ds_spectra(req) -> list[dict]:
    """Je gewählter y-Spalte ein Spektrum; gespeichert wie eine geladene Datei (JCAMP-DX mit Herkunft)."""
    from . import dataset as DS
    sid = str(req.get("id") or "")
    mode = "pin" if req.get("mode") == "pin" else "live"
    ds, env = ds_open(sid, mode, req.get("version"))
    raws = DS.make_raws(ds, str(req.get("x") or ""), req.get("y") or [], str(req.get("yunit") or "auto"),
                        _ds_source(sid, env, mode))
    out = []
    for raw, fname in raws:                            # erst alle prüfen (make_raws), dann anlegen
        for d in load_file(raw, fname):
            STATE.envs.set_extra(d["id"], dataset={"share": sid, "version": env["version"], "mode": mode})
            out.append(d)
    return out


def ds_refresh(req) -> dict:
    """Spektrum aus einem Datensatz auf die neueste (oder genannte) Version bringen; Name und ID bleiben."""
    from . import dataset as DS
    iid = str(req.get("id") or "")
    it = item(iid)
    src = (it.sp.meta or {}).get("dataset") or {}
    if not src.get("share"):
        raise ValueError("Dieses Spektrum stammt nicht aus einem Datensatz.")
    ds, env = ds_open(src["share"], "pin" if req.get("version") else "live", req.get("version"))
    if env["version"] == src.get("version"):
        return {"spectrum": describe(iid), "changed": False}
    cols = src.get("columns") or {}
    (raw, fname), = DS.make_raws(ds, (cols.get("x") or {}).get("key"), [(cols.get("y") or {}).get("key")],
                                 src.get("choice") or "auto", _ds_source(src["share"], env, src.get("mode") or "live"))
    sp = load_bytes(raw, fname)[0]
    sp.name = it.sp.name
    with STATE.lock:
        STATE.items[iid] = Item(sp, raw, fname, 0)
        for k in [k for k in STATE.cache if k[0] == iid]:
            STATE.cache.pop(k, None)
    STATE.envs.replace_raw(iid, raw, fname)
    STATE.envs.set_extra(iid, dataset={"share": src["share"], "version": env["version"], "mode": src.get("mode") or "live"})
    return {"spectrum": describe(iid), "changed": True}


def reload_env() -> list[dict]:
    """Spektren der aktiven Umgebung neu einlesen (nach Neustart oder Wechsel); IDs bleiben gleich. Was sich nicht
    einlesen lässt, steht in STATE.reload_errors (und in der Antwort von /api/env/*), statt stumm zu fehlen."""
    with STATE.lock:
        STATE.items.clear()
        STATE.cache.clear()

    def loader(iid, raw, fname, idx, name, extra):
        sp = load_bytes(raw, fname, extra.get("read") or None)[idx]
        if name:
            sp.name = name
        return add_item(sp, raw, fname, idx, iid)

    out, STATE.reload_errors = STATE.envs.reload(loader)
    return out


def env_bundle(stored, report: dict, lang: str) -> dict:
    """Bündel einer gespeicherten Umgebung (nicht der aktiven) aus ihren Spektren und dem Berichtsauftrag der
    Seite (Körper von /api/bundle: items[{id, state}])."""
    from . import bundle as B
    by_id = {iid: (raw, fname, idx, name, extra) for iid, raw, fname, idx, name, extra in stored}
    labelled, req_items = [], []
    for x in report.get("items") or []:
        got = by_id.get(x.get("id"))
        if got is None:
            continue
        raw, fname, idx, name, extra = got
        read = (extra or {}).get("read") or None
        if not name:
            try:
                name = load_bytes(raw, fname, read)[idx].name
            except (ReadError, IndexError, ValueError):
                continue
        state = x.get("state") or {}
        rx = {"name": fname, "idx": idx, "label": name, "state": state}
        if read:
            rx["read"] = read
        ds = (extra or {}).get("dataset") or {}
        if ds.get("share"):
            rx["dataset"] = {"share": ds["share"], "version": ds.get("version"), "title": ds.get("title")}
        st = dict(state, _label=name, **({"_read": read} if read else {}))
        labelled.append((raw, fname, idx, st))
        req_items.append(rx)
    if not labelled:
        raise EnvError("Kein Spektrum dieser Umgebung im Berichtsstand")
    request = {"items": req_items, "lang": lang, "include": report.get("include") or {},
               "title": report.get("title") or None, "slug": None,
               **({"device": report["device"]} if report.get("device") else {})}
    if report.get("unc_replicates"):
        request["unc_replicates"] = True
    if any(UC.active(s) for _r, _f, _i, s in labelled):
        own_instruments()
    return B.build(labelled, request, lang=lang, include=request["include"], title=request["title"])


def load_file(data: bytes, name: str, opts: dict | None = None) -> list[dict]:
    sps = load_bytes(data, name, opts)
    return [add_item(sp, data, name, i) for i, sp in enumerate(sps)]


def state_of(req) -> dict:
    return {k: req.get(k) for k in ("pipeline", "peaks", "bands", "ratios", "groups", "search", "mixture", "equations",
                                    "ext_values", "unc", "unc_noise", "unc_method", "fits")}


def own_instruments():
    """Eigene Messmittel der Suite für labcalc.uncertainty bekannt machen (vor jeder Auswertung mit Unsicherheit)."""
    STATE.own_error = labunc.ensure_own(STATE.envs)


def _lang(req) -> str:
    return "en" if isinstance(req, dict) and req.get("lang") == "en" else "de"


def replicates_payload(req) -> dict:
    """Mean +/- U of band areas, heights, positions and ratios over the spectra named in req["items"] [{id, state}]."""
    items = req.get("items") or []
    if len(items) < 2:
        raise PR.OpError("Bitte mindestens zwei Spektren wählen.")
    lang = req.get("lang") if req.get("lang") in ("de", "en") else "de"
    states = [state_of(dict(x.get("state") or {}, id=x.get("id"))) for x in items]
    if any(UC.active(s) for s in states):
        own_instruments()
    analyses = [run(item(x.get("id")).sp, st, lang) for x, st in zip(items, states)]
    return UC.replicates(analyses, states[0], lang)


def share_peaks(req) -> dict:
    """A6: Peaktabelle und Gruppenhypothesen eines Spektrums für den Elementrechner teilen – nur Zahlen, nie das Spektrum.
    Dasselbe Spektrum in derselben Umgebung erneut geteilt = neue Version derselben Freigabe."""
    from labshare import Sharebox
    iid = req.get("id")
    it = item(iid)
    st = state_of(req)
    st["peaks"] = st.get("peaks") or {}
    st["groups"] = True
    st["mixture"] = None
    st["search"] = None
    if UC.active(st):
        own_instruments()
    a = run(it.sp, st, "de")
    pu = UC.plain(a.unc)
    outs = []
    for i, p in enumerate(sorted(a.peaks or [], key=lambda p: -p["x"]), 1):
        n = next((k for k, q in enumerate(a.peaks, 1) if q is p), None)
        uu = pu.get(f"peak{n}") or {}
        outs.append({"key": f"peak{i}", "label": f"Bande {i}: " + ", ".join((p.get("assign") or [])[:2]),
                     "quantity": {"value": round(float(p["x"]), 1), "unit": "cm-1",
                                  **({"u": round(float(uu["u"]), 3), "unc": uu} if uu.get("u") else {})},
                     "conditions": {"strength": p.get("strength") or "", "rel": round(float(p.get("prom_rel") or 0), 3),
                                    "fwhm": round(float(p.get("fwhm") or 0), 1)}})
    for c in (a.groups or {}).get("classes", []):
        outs.append({"key": f"class-{c['id']}", "label": c["name"], "quantity": {"value": float(c["score"]), "unit": ""},
                     "conditions": {"verdict": c["verdict"], "found": c["found"], "needed": c["needed"]}})
    for j, ab in enumerate((a.groups or {}).get("absent", []), 1):
        outs.append({"key": f"absent{j}", "label": ab["text"], "quantity": {"value": float(ab["range"][0]), "unit": "cm-1"},
                     "conditions": {"lo": float(ab["range"][1])}})
    if not any(o["key"].startswith("peak") for o in outs):
        raise ValueError("Keine Banden gefunden – nichts zu teilen.")
    envs = STATE.envs
    envs.ensure()
    box = Sharebox(envs.suite, envs.project)
    prev = next((m for m in box.list(kind="ftir.peaks") if (m.get("producer") or {}).get("item") == iid
                 and (m.get("producer") or {}).get("env") == envs.eid), None)
    env_name = next((e["name"] for e in envs.envs.list() if e["id"] == envs.eid), envs.eid)
    prod = {"module": "ftir", "env": envs.eid, "env_name": env_name, "item": iid, "item_name": it.sp.name,
            "raw": (envs.items.get(iid) or {}).get("raw"),  # A8: Rohdatei der Kette, auch wenn der Eintrag später geschlossen wird
            "module_version": __version__}
    return box.publish(prod, "ftir.peaks", it.sp.name, outs, req.get("recipients") or ["elementrechner"],
                       sources=[{"protocol": a.proc.steps}], share_id=prev["id"] if prev else None)


def libs_of(ids) -> list:
    ids = ids or [MODEL_ID]
    out = []
    for lid in ids:
        try:
            out.append(STATE.libs.get(lid))
        except LookupError:
            continue
    if not out:
        raise LookupError("Keine Bibliothek gewählt.")
    return out


def query_of(req):
    """Suchvektor aus dem bearbeiteten Spektrum; Ableitungen werden nicht durchsucht (dann das Original)."""
    it = item(req.get("id"))
    sp = processed(req.get("id"), req.get("pipeline")).spectrum
    if sp.yunit in ("D1", "D2", "au"):
        sp = it.sp
    blank = QA.assess(sp.x, sp.y, sp.yunit)["noisy"] if req.get("noise_mask", True) else []
    try:
        return prep(sp.x, sp.y, sp.yunit, blank=blank), sp, blank
    except ValueError as e:
        raise PR.OpError(str(e)) from e


def meta_payload() -> dict:
    return {
        "version": __version__,
        "ops": MSG.ops_en(PR.OPS),
        "algos": {k: v[0] for k, v in SR.ALGOS.items()},
        "algos_en": {k: v[1] for k, v in SR.ALGOS.items()},
        "exclude": SR.DEFAULT_EXCLUDE,
        "peak_defaults": PK.DEFAULT,
        "yunits": {k: v[0] for k, v in YUNITS.items()},
        "yunits_en": {k: v[1] for k, v in YUNITS.items()},
        "grid": {"x0": float(GRID[0]), "dx": float(GRID[1] - GRID[0]), "n": len(GRID)},
        "libs": STATE.libs.list(),
        "lib_errors": STATE.libs.errors,
        "sync_error": STATE.sync_error,                      # older flat text; the page prefers library_sync
        "library_sync": lablib.sync_status(STATE.out_root),
        "own_error": STATE.own_error,
        "reload_errors": STATE.reload_errors,
        "model_id": MODEL_ID,
        "samples": {k: v[0] for k, v in SM.SAMPLES.items()},
        "samples_en": SM.SAMPLES_EN,
        "out_root": str(STATE.out_root),
        "own_refs": STATE.libs.OWN_REFS,
        "eq_functions": FUNCTIONS_DOC,
        "read_units": {"x": XUNIT_CHOICES, "y": YUNIT_CHOICES},
        "read_units_en": {"x": XUNIT_EN, "y": YUNIT_EN},
        "unc_presets": {k: {"label": v["label"], "spec": v["spec"]} for k, v in UC.PRESETS.items()},
    }


def spectrum_payload(iid, pipeline, preview=False, lang="de") -> dict:
    it = item(iid)
    proc = processed(iid, pipeline)
    sp = proc.spectrum
    q = QA.assess(sp.x, sp.y, sp.yunit)
    # Hinweise zum Einlesen (geratene Einheiten) und zu Bearbeitungsschritten (z. B. CO₂-Brücke) vor denen zur Qualität
    q["warnings"] = list((it.sp.meta or {}).get("warnings") or []) + list(proc.warnings) + list(q["warnings"])
    out = {"id": iid, "name": it.sp.name, "x": sp.x.astype(np.float32), "y": sp.y.astype(np.float32), "yunit": sp.yunit,
           "steps": [PR.describe_step(s, lang) for s in pipeline or []] if len(proc.steps) == len(pipeline or []) else proc.steps, "orig": it.sp.describe(), "n": len(sp.x), "quality": q}
    if preview and pipeline:
        before = processed(iid, pipeline[:-1]).spectrum
        out["before"] = {"x": before.x.astype(np.float32), "y": before.y.astype(np.float32), "yunit": before.yunit}
        if proc.baseline is not None and pipeline[-1].get("op") == "baseline":
            out["baseline"] = proc.baseline.astype(np.float32)
    return out


def hits_payload(res, keep_y=10):
    for k, h in enumerate(res["hits"]):
        if "y" in h and k >= keep_y:
            h.pop("y")
    return {"algo": res["algo"], "hits": res["hits"], "query": res["query"], "repeated": res.get("repeated", False)}


# ----------------------------------------------------------------------------- Ableiten (Differenz, Mittel)
def derive(req) -> list[dict]:
    op = req.get("op")
    ids = req.get("ids") or []
    pipes = req.get("pipelines") or {}
    if op not in ("diff", "avg", "sum") or len(ids) < (2 if op != "avg" else 2):
        raise PR.OpError("Bitte mindestens zwei Spektren wählen.")
    sps = []
    for iid in ids:
        sp = processed(iid, pipes.get(iid) or []).spectrum
        if sp.yunit in ("T", "R"):
            sp = sp.copy(y=PR.to_absorbance(sp.y, sp.yunit), yunit="LR" if sp.yunit == "R" else "A")
        sps.append(sp)
    base = sps[0]
    lo = max(s.x[0] for s in sps)
    hi = min(s.x[-1] for s in sps)
    m = (base.x >= lo) & (base.x <= hi)
    if m.sum() < 10:
        raise PR.OpError("Die Spektren überlappen nicht.")
    x = base.x[m]
    ys = [np.interp(x, s.x, s.y) for s in sps]
    if op == "diff":
        b = ys[1]
        f = req.get("factor")
        if f in (None, "", "auto"):
            # Faktor so, dass die Differenz im gewählten Bereich möglichst klein wird (kleinste Quadrate)
            r = req.get("region") or [x[0], x[-1]]
            mm = (x >= min(r)) & (x <= max(r))
            bb = b[mm] - b[mm].mean()
            f = float(np.dot(ys[0][mm] - ys[0][mm].mean(), bb) / (np.dot(bb, bb) or 1.0))
        f = float(f)
        y = ys[0] - f * b
        name = f"{sps[0].name} − {f:.3g}·{sps[1].name}"
        info = {"factor": f}
    elif op == "avg":
        y = np.mean(ys, axis=0)
        name = "Mittel aus " + ", ".join(s.name for s in sps)
        info = {}
    else:
        y = np.sum(ys, axis=0)
        name = "Summe aus " + ", ".join(s.name for s in sps)
        info = {}
    unit = sps[0].yunit if all(s.yunit == sps[0].yunit for s in sps) else "au"
    refs = []                                  # Herkunft enthaltener Bibliotheksreferenzen weitergeben
    for s in sps:
        for ref in s.meta.get("refs") or []:
            if ref not in refs:
                refs.append(ref)
    meta = {"format": "berechnet", "origin": name}
    if refs:
        meta["refs"] = refs
    sp = Spectrum(name[:120], x, y, unit, meta)
    fname = labfs.safe_name(name, default="Spektrum") + ".jdx"
    raw = to_jcamp(sp, name).encode("utf-8")
    d = load_file(raw, fname)
    for x_ in d:
        x_.update(info)
    return d


# ----------------------------------------------------------------------------- Export
def _csv(path: Path, header, rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    for r in rows:
        w.writerow(["" if v is None else (f"{v:.6g}".replace(".", ",") if isinstance(v, float) else v) for v in r])
    labfs.atomic_write_text(path, buf.getvalue(), encoding="utf-8-sig")


def export(req) -> dict:
    import matplotlib.pyplot as plt
    it = item(req.get("id"))
    state = state_of(req)
    lang = _lang(req)
    T = (lambda de, en: en if lang == "en" else de)          # file names stay as they are; texts and headers follow the page language
    a = run(it.sp, state, lang)
    sp = a.sp
    stem = labfs.safe_name(it.sp.name, default="Spektrum")
    folder = STATE.out_root / stem
    if folder.exists() and any(folder.iterdir()) and not req.get("overwrite"):
        return {"exists": True, "folder": str(folder)}
    folder.mkdir(parents=True, exist_ok=True)
    files = []

    def fig(f, name):
        f.savefig(folder / name, dpi=200, bbox_inches="tight")
        plt.close(f)
        files.append(name)

    regions = [(r["lo"], r["hi"], r["name"]) for r in a.bands]
    fig(C.fig_spectra([{"name": a.name, "x": sp.x, "y": sp.y}], sp.yunit, lang, peaks=a.peaks, regions=regions), "spektrum.png")
    labfs.atomic_write_text(folder / "spektrum.jdx", to_jcamp(sp, a.name, {"$PROCESSING": "; ".join(a.proc.steps)}))
    labfs.atomic_write_text(folder / "spektrum.csv", to_csv(sp), encoding="utf-8-sig")
    files += ["spektrum.jdx", "spektrum.csv"]
    if a.peaks:
        fl = "" if sp.yunit not in PK.AREA_BASIS else "_" + PK.AREA_BASIS[sp.yunit]   # T/R: auf A bzw. log(1/R)
        _csv(folder / "banden.csv", [T("Wellenzahl_cm-1", "wavenumber_cm-1"), "y", T("rel_Intensitaet", "rel_intensity"),
                                     T("Staerke", "strength"), "FWHM_cm-1" + fl, T("Flaeche", "area") + fl, T("Zuordnung", "assignment")],
             [[p["x"], p["y"], p["rel"], p["strength"], p["fwhm"], p["area"], " | ".join(p.get("assign") or [])] for p in a.peaks])
        files.append("banden.csv")
    if a.groups:
        _csv(folder / "gruppen.csv", [T("Stoffklasse", "class"), T("Bewertung", "rating"), T("Punkte", "score"), T("Belege", "evidence")],
             [[c["name"], c["verdict"], c["score"],
               " | ".join(f"{e['band']} ({e['status']}{'' if e.get('at') is None else ', %.0f' % e['at']})"
                          for e in c.get("evidence") or [])] for c in a.groups["classes"]])
        files.append("gruppen.csv")
    if a.bands:
        fl = "" if sp.yunit not in PK.AREA_BASIS else "_" + PK.AREA_BASIS[sp.yunit]
        _csv(folder / "flaechen.csv", [T("Bande", "band"), T("von", "from"), T("bis", "to"), T("Flaeche", "area") + fl, T("Hoehe", "height") + fl,
                                      T("Lage", "position"), T("Schwerpunkt", "centroid")],
             [[r["name"], r["lo"], r["hi"], r["area"], r["height"], r["pos"], r.get("centroid")] for r in a.bands] +
             [[T("Verhältnis ", "Ratio ") + r["name"], None, None, r["value"], None, None, None] for r in a.ratios])
        files.append("flaechen.csv")
    s = state.get("search") or {}
    if s.get("hits"):
        _csv(folder / "treffer.csv", [T("Rang", "rank"), T("Referenz", "reference"), T("Bibliothek", "library"), T("Kategorie", "category"), "CAS", "HQI",
                                     T("Quelle", "source"), T("Messart/Lizenz", "kind/licence"), T("Hinweis", "note")],
             [[h.get("rank"), h["name"], h.get("lib_name"), h.get("category"), h.get("cas"), h["hqi"], h.get("source"),
               h.get("comment"), (h.get("doubt") or {}).get("en" if lang == "en" else "de")] for h in s["hits"]])
        files.append("treffer.csv")
        q = arr(s.get("query"))
        hits = [dict(h, y=arr(h["y"])) for h in s["hits"] if h.get("y") is not None]
        if q is not None and hits:
            fig(C.fig_search(GRID, q, hits, lang, a.name), "suche.png")
    m = state.get("mixture") or {}
    if m.get("components"):
        _csv(folder / "mischung.csv", [T("Komponente", "component"), T("Bibliothek", "library"),
                                       T("Flaechenanteil_Prozent (spektraler Beitrag, kein Massenanteil)",
                                         "area_share_percent (spectral contribution, not a mass fraction)"), T("Quelle", "source")],
             [[c["name"], c.get("lib_name"), 100 * c["frac"], c.get("source")] for c in m["components"]] + [["HQI", "", m["hqi"], ""]])
        files.append("mischung.csv")
        if m.get("query") is not None:
            combo = dict(m, fit=arr(m["fit"]), residual=arr(m["residual"]),
                         components=[dict(c, y=arr(c["y"])) for c in m["components"]])
            fig(C.fig_mixture(GRID, arr(m["query"]), combo, lang, a.name), "mischung.png")
    o = it.sp
    yu = YUNITS.get(o.yunit, ("?", "?"))[1 if lang == "en" else 0]
    lines = [T(f"Spektrum: {o.name}  (Datei {it.fname}, {o.x[0]:.0f}–{o.x[-1]:.0f} cm⁻¹, {len(o.x)} Punkte, {yu})",
               f"Spectrum: {o.name}  (file {it.fname}, {o.x[0]:.0f}–{o.x[-1]:.0f} cm⁻¹, {len(o.x)} points, {yu})"),
             "", T("Bearbeitung:", "Processing:")]
    lines += [f"  {i}. {t}" for i, t in enumerate(a.proc.steps, 1)] or [T("  (keine)", "  (none)")]
    lines += ["", T("Protokoll als JSON (in der Oberfläche unter Bearbeiten ▸ Protokoll laden wieder einlesbar):",
                     "Protocol as JSON (can be loaded again in the page under Edit ▸ Load protocol):"),
              json.dumps(state.get("pipeline") or [], ensure_ascii=False)]
    if s.get("hits"):
        algo = SR.ALGOS.get(s.get("algo", "corr"), ("?", "?"))[1 if lang == "en" else 0]
        lines += ["", T("Suche", "Search") + f" ({algo}): " + ", ".join(f"{h['name']} {h['hqi']:.1f}" for h in s["hits"][:5])]
    if any("Modell" in (h.get("lib_name") or "") or "model" in (h.get("lib_name") or "").lower() for h in s.get("hits") or []):
        lines.append(T("Hinweis: Die Modellbibliothek enthält berechnete, keine gemessenen Referenzspektren.",
                       "Note: The model library contains calculated, not measured, reference spectra."))
    # Quellen aller Referenzen, die in Treffern, Mischung oder im Spektrum selbst vorkommen
    used = list(o.meta.get("refs") or []) + list((s.get("hits") or [])[:10]) + list(m.get("components") or [])
    doubts = [f"{h.get('name', '')}: " + T(h["doubt"]["de"], h["doubt"]["en"]) for h in used if h.get("doubt")]
    lines += [x for i, x in enumerate(doubts) if x not in doubts[:i]]
    srcs = []
    for h in used:
        line = f"{h.get('name', '')}: {h.get('lib_name', '')}" + (f" – {h['source']}" if h.get("source") else "")
        if line not in srcs:
            srcs.append(line)
    if any(str(h.get("lib")).startswith("openspecy") for h in used):
        srcs.insert(0, "Open Specy: Cowger W. et al. (2021), Microplastic spectral classification needs an open source "
                       "community: Open Specy to the rescue!, Analytical Chemistry 93, 7543–7548, "
                       "doi:10.1021/acs.analchem.1c00123; Cowger W. et al. (2025), Open Specy 1.0, Analytical Chemistry, "
                       "doi:10.1021/acs.analchem.5c00962 " + T("(Angaben nicht geprüft)", "(details not verified)"))
    if srcs:
        lines += ["", T("Quellen der Referenzspektren:", "Sources of the reference spectra:")] + [f"  {x}" for x in srcs]
    labfs.atomic_write_text(folder / "protokoll.txt", "\n".join(lines) + "\n", encoding="utf-8-sig")
    files.append("protokoll.txt")
    return {"folder": str(folder), "files": files}


# ----------------------------------------------------------------------------- HTTP
class Handler(labserve.ModuleHandler):
    server_version = "FolioFTIR/1.0"
    module_id = "ftir"
    static_dir = STATIC
    errors = ((PR.OpError, 400), (ReadError, 400), (EnvError, 400))
    round_arrays = 6                      # Float-Felder der Antworten auf 6 Stellen (nie für Berichte)
    max_upload = MAX_FILE

    def send_error_json(self, code, message):
        """Every error carries its English wording as `error_en` (ftir/messages.py); the page shows its language."""
        if self.log_errors:
            print(f"[{self.module_id}] {self.command} {self.path.split('?', 1)[0]} -> {code}: {message}", file=sys.stderr)
        self.send_json({"error": message, "error_en": MSG.en(message)}, code)

    def before(self, method, path, query):
        if method == "POST" or path == "/api/meta":
            sync_library()

    def _json(self, obj, code: int = 200):
        self.send_json(obj, code)
        return True

    def _req(self) -> dict:
        return self.json()

    def get(self, path, query):
        if path == "/api/meta":
            return meta_payload()
        return None

    def post(self, path, query):
        return self._route(path, query)

    def _route(self, p, qs):
        if p == "/api/load":
            name = unquote(qs.get("name", ["Spektrum.csv"])[0])
            opts = {"xunit": qs.get("xunit", ["auto"])[0], "yunit": qs.get("yunit", ["auto"])[0]}
            return self._json({"spectra": load_file(self.body(), name, opts)})
        if p == "/api/reread":                         # Einheiten wählen, wenn die Datei sie nicht angibt
            return self._json(reread(self._req()))
        if p == "/api/sample":
            which = self._req().get("which") or "pet"
            data, name = SM.make(which)
            return self._json({"spectra": load_file(data, name)})
        if p == "/api/remove":
            iid = self._req().get("id")
            with STATE.lock:
                STATE.items.pop(iid, None)
                for k in [k for k in STATE.cache if k[0] == iid]:
                    STATE.cache.pop(k, None)
            STATE.envs.forget(str(iid))
            return self._json({"ok": True})
        if p.startswith("/api/env/"):
            res = STATE.envs.route(p.rsplit("/", 1)[1], self._req(), reload_env)
            if isinstance(res, dict) and "items" in res and STATE.reload_errors:
                res["errors"] = list(STATE.reload_errors)
            return self._json(res)
        if p.startswith("/api/index/"):                # A7: Projektindex
            import labindex
            return self._json(labindex.route(STATE.envs, "ftir", __version__, p.rsplit("/", 1)[1], self._req()))
        if p.startswith("/api/prov/"):                 # A8: Herkunftskette, Abhängigkeiten
            import labprov
            return self._json(labprov.route(STATE.envs, p.rsplit("/", 1)[1], self._req()))
        if p.startswith("/api/unc/"):                  # Messunsicherheit: Messmittel, Vorschau (labunc.js)
            import labunc
            return self._json(labunc.route(STATE.envs, p.rsplit("/", 1)[1], self._req()))
        if p == "/api/share/peaks":
            return self._json(share_peaks(self._req()))
        if p == "/api/dataset":                        # DP-13: Spektren aus einem Datensatz der Datenaufbereitung
            return self._json(ds_list())
        if p == "/api/dataset/spectra":
            return self._json({"spectra": ds_spectra(self._req())})
        if p == "/api/dataset/refresh":
            return self._json(ds_refresh(self._req()))
        if p == "/api/rename":
            req = self._req()
            it = item(req.get("id"))
            it.sp.name = (req.get("name") or it.sp.name).strip()[:120]
            STATE.envs.set_name(str(req.get("id")), it.sp.name)
            with STATE.lock:
                for k in [k for k in STATE.cache if k[0] == req.get("id")]:
                    STATE.cache.pop(k, None)
            return self._json({"ok": True, "name": it.sp.name})
        if p == "/api/spectrum":
            req = self._req()
            return self._json(spectrum_payload(req.get("id"), req.get("pipeline") or [], bool(req.get("preview")), _lang(req)))
        if p == "/api/analyse":
            # Peaks, Gruppen, Flächen (alles, was im Arbeitsstand angefordert ist)
            req = self._req()
            it = item(req.get("id"))
            st = state_of(req)
            st["mixture"] = None
            st["search"] = {"hits": ((req.get("search") or {}).get("hits") or [])[:1]}   # nur für hqi1
            if UC.active(st):
                own_instruments()
            a = run(it.sp, st, req.get("lang") if req.get("lang") in ("de", "en") else "de")
            return self._json({"peaks": a.peaks, "groups": a.groups, "bands": a.bands, "ratios": a.ratios, "unc": a.unc, "fits": a.fits,
                               "yunit": a.sp.yunit, "equations": a.equations, "assign_context": a.assign_context,
                               "variables": [{"name": k, **v} for k, v in a.variables.items()]})
        if p == "/api/assign":
            req = self._req()
            fw = req.get("fwhm")
            ctx = req.get("context") if isinstance(req.get("context"), dict) else None
            return self._json({"assign": GR.assign(float(req.get("x")), req.get("strength") or "m", _lang(req), n=6,
                                                   fwhm=float(fw) if fw is not None else None, context=ctx)})
        if p == "/api/grouptable":
            return self._json({"table": GR.table(_lang(self._req()))})
        if p == "/api/integrate":
            req = self._req()
            sp = processed(req.get("id"), req.get("pipeline")).spectrum
            return self._json(PK.integrate(sp.x, sp.y, req.get("lo"), req.get("hi"), sp.yunit, req.get("base", "linear")))
        if p == "/api/search":
            req = self._req()
            q, _, blank = query_of(req)
            res = SR.search(q, libs_of(req.get("libs")), req.get("algo") or "corr", req.get("include"),
                            req.get("exclude", SR.DEFAULT_EXCLUDE), int(req.get("n") or 25), req.get("category") or None,
                            collapse=bool(req.get("collapse", True)))
            return self._json({**hits_payload(res), "masked": blank})
        if p == "/api/mixture":
            req = self._req()
            q, _, blank = query_of(req)
            res = SR.mixture(q, libs_of(req.get("libs")), req.get("include"), req.get("exclude", SR.DEFAULT_EXCLUDE),
                             int(req.get("max") or 3))
            return self._json({"combos": res["combos"], "query": res.get("query"), "note": res.get("note", ""),
                               "masked": blank})
        if p == "/api/uncert/replicates":              # spectra of one sample: mean +/- U of bands and ratios
            return self._json(replicates_payload(self._req()))
        if p == "/api/derive":
            return self._json({"spectra": derive(self._req())})
        if p == "/api/save":
            req = self._req()
            it = item(req.get("id"))
            sp = processed(req.get("id"), req.get("pipeline")).spectrum
            stem = labfs.safe_name(it.sp.name, default="Spektrum")
            if req.get("format") == "csv":
                return self._json({"text": to_csv(sp), "filename": stem + ".csv", "mime": "text/csv"})
            return self._json({"text": to_jcamp(sp, it.sp.name), "filename": stem + ".jdx", "mime": "chemical/x-jcamp-dx"})
        if p.startswith("/api/library/"):
            return self._library(p.rsplit("/", 1)[1], qs)
        if p.startswith("/api/equations/"):
            return self._equations(p.rsplit("/", 1)[1])
        if p == "/api/export":
            return self._json(export(self._req()))
        if p in ("/api/bundle", "/api/bundle/rebuild"):
            return self._bundle(p)
        return None

    # ------------------------------------------------------------------- Bibliotheken
    def _library(self, action, qs):
        L = STATE.libs
        if action == "list":
            return self._json({"libs": L.list(), "errors": L.errors})
        if action == "import":
            lid = qs.get("lib", [""])[0]
            name = unquote(qs.get("name", ["Referenz.jdx"])[0])
            category = unquote(qs.get("category", [""])[0])
            label = unquote(qs.get("label", [""])[0]).strip()
            raw = self.body()                  # erst lesen: eine Ablehnung vor dem Lesen bricht unter Windows die Verbindung ab
            cite = None
            if qs.get("cite"):
                try:
                    cite = json.loads(unquote(qs["cite"][0]))
                except ValueError:
                    raise ValueError("Quelle: unlesbar") from None
            from .library import clean_cite
            cite = clean_cite(cite)            # prüfen, bevor etwas gespeichert wird
            lib = L.own_refs() if lid == L.OWN_REFS else L.get(lid)
            sps = load_bytes(raw, name)
            added, failed = [], []
            with L.lock:
                for sp in sps:
                    try:
                        nm = label if (label and len(sps) == 1) else sp.name
                        meta = {"name": nm, "category": category, "source": "" if cite else name}
                        if cite:
                            meta["cite"] = cite
                            meta["comment"] = f"Datei: {name}"
                        added.append(lib.add(sp, meta))
                    except ValueError as e:
                        failed.append(f"{sp.name}: {e}")
                lib.save()
            out = {"added": added, "failed": failed, "lib": lib.info(), "libs": L.list()}
            if qs.get("open", ["0"])[0] == "1":     # „Referenz aus Datei einblenden“: gleich als Spektrum öffnen
                out["spectra"] = [d for e in added for d in self._open_entry(lib, e["id"])]
            return self._json(out)
        req = self._req()
        if action == "create":
            lib = L.create(req.get("name", ""), req.get("description", ""), req.get("cite"))
            return self._json({"lib": lib.info(), "libs": L.list()})
        if action == "delete":
            L.delete(req.get("lib"))
            return self._json({"libs": L.list()})
        lib = L.get(req.get("lib"))
        if action == "entries":
            return self._json({"lib": lib.info(), "entries": lib.entries})
        if action == "add":
            sp = processed(req.get("id"), req.get("pipeline")).spectrum
            if sp.yunit in ("D1", "D2"):
                raise PR.OpError("Ableitungen lassen sich nicht als Referenz speichern.")
            with L.lock:
                e = lib.add(sp, req.get("meta") or {})
                lib.save()
            return self._json({"entry": e, "lib": lib.info()})
        if action == "remove":
            with L.lock:
                lib.remove(req.get("eid"))
                lib.save()
            return self._json({"lib": lib.info()})
        if action == "update":
            with L.lock:
                e = lib.update(req.get("eid"), req.get("meta") or {})
                lib.save()
            return self._json({"entry": e})
        if action == "spectrum":
            sp = lib.spectrum(req.get("eid"))
            return self._json({"name": sp.name, "x": sp.x.astype(np.float32), "y": sp.y.astype(np.float32), "yunit": sp.yunit,
                               "grid": lib.G[lib.index(req.get("eid"))]})
        if action == "open":
            return self._json({"spectra": self._open_entry(lib, req.get("eid"))})
        if action == "export":
            stem = labfs.safe_name(lib.name, default="Bibliothek")
            return self._json({"text": lib.to_jcamp(), "filename": stem + ".jdx", "mime": "chemical/x-jcamp-dx"})
        return None

    @staticmethod
    def _open_entry(lib, eid) -> list[dict]:
        sp = lib.spectrum(eid)
        fname = labfs.safe_name(sp.name, default="Referenz") + ".jdx"
        e = lib.entries[lib.index(eid)]
        sp.meta["refs"] = [lib.ref_of(e)]      # Herkunft geht mit (Bericht zitiert Bibliothek und Quelle)
        raw = to_jcamp(sp, sp.name, {"ORIGIN": f"{lib.name}: {e.get('source') or ''}", "CAS REGISTRY NO": e.get("cas")}).encode("utf-8")
        return load_file(raw, fname)

    # ------------------------------------------------------------------- Eigene Gleichungen
    def _equations(self, action):
        from labcalc import formulas as F
        S = STATE.eqs
        if action == "list":
            return self._json({"items": S.items()})
        req = self._req()
        if action == "save":
            d = F.clean_defs([req.get("item") or {}])
            if not d:
                raise ValueError("Gleichung leer")
            x = d[0]
            err = F.check_name(x["sym"], reserved=("A", "y", "area", "area0", "height"))
            if err:
                raise ValueError(err)
            if x["expr"]:                                  # Schreibfehler schon beim Speichern melden (nicht erst in der Liste)
                from labcalc import expr as _E
                _E.parse(x["expr"])
            if x.get("source"):
                e = labcite.errors(x["source"])
                if e:
                    raise ValueError("Quelle: " + "; ".join(e))
                x["source"] = labcite.clean(x["source"])
            x["id"] = (req.get("item") or {}).get("id")
            return self._json({"item": S.merge(x), "items": S.items()})
        if action == "delete":
            S.delete(req.get("id"))
            return self._json({"items": S.items()})
        if action == "export":
            return self._json({"text": json.dumps(S.export(), ensure_ascii=False, indent=1), "filename": "eigene_gleichungen.json",
                               "mime": "application/json"})
        if action == "import":
            n = S.import_(req.get("data") or {}, bool(req.get("replace")))
            return self._json({"added": n, "items": S.items()})
        return None

    # ------------------------------------------------------------------- Bericht
    def _bundle(self, p):
        from . import bundle as B
        req = self._req()
        items, req_items = [], []
        if p == "/api/bundle":
            for x in req.get("items", []):
                it = item(x.get("id"))
                state = x.get("state") or {}
                items.append((it.raw, it.fname, it.idx, state))
                rx = {"name": it.fname, "idx": it.idx, "label": it.sp.name, "state": state}
                if (it.sp.meta or {}).get("read_opts"):          # Einheitenwahl beim Einlesen (Bericht liest neu ein)
                    rx["read"] = it.sp.meta["read_opts"]
                src = (it.sp.meta or {}).get("dataset") or {}
                if src.get("share"):                   # DP-13: Datensatz-Version für Herkunft und Aufbewahrung (labprov)
                    rx["dataset"] = {"share": src["share"], "version": src.get("version"), "title": src.get("title")}
                req_items.append(rx)
        else:
            src = req.get("source") or {}
            files = {k: base64.b64decode(v) for k, v in (src.get("files") or {}).items()}
            for x in (src.get("request") or {}).get("items", []):
                data = files.get(x["name"])
                if data is None:
                    raise ValueError(f"Quelldatei {x['name']} fehlt im Bundle")
                items.append((data, x["name"], int(x.get("idx") or 0), x.get("state") or {}))
                req_items.append(x)
            old = src.get("request") or {}
            req = {**old, **{k: v for k, v in req.items() if k != "source"}}
        if not items:
            raise ValueError("Kein Spektrum gewählt.")
        # umbenannte Spektren: Name aus der Anfrage
        labelled = []
        for (raw, fname, idx, state), x in zip(items, req_items):
            st = dict(state)
            if x.get("label"):
                st["_label"] = x["label"]
            if x.get("read"):
                st["_read"] = x["read"]
            labelled.append((raw, fname, idx, st))
        request = {"items": req_items, "lang": req.get("lang", "de"), "include": req.get("include") or {},
                   "title": req.get("title") or None, "slug": req.get("slug") or None}
        # the hub's figure styles and the describe request for its editing window pass through (labbundle)
        for k in ("styles", "describe_figures", "preview", "device", "unc_replicates"):
            if k in req:
                request[k] = req[k]
        if any(UC.active(s) for _r, _f, _i, s in labelled):
            own_instruments()
        b = B.build(labelled, request, lang=request["lang"], include=request["include"], title=request["title"])
        return self._json(b)


def main(argv=None):
    global STATE
    ap = argparse.ArgumentParser(description="FTIR, lokale Oberfläche")
    labserve.add_cli(ap, default_port=8772, default_out=str(ROOT / "Ausgaben"))
    a = ap.parse_args(argv)
    STATE = State(Path(a.out).resolve())
    STATE.envs.env_bundle = env_bundle
    Handler.out_root = STATE.out_root
    print(f"Exporte und Bibliotheken unter {STATE.out_root}")
    if STATE.libs.errors:
        print("Bibliotheken mit Fehlern:", "; ".join(STATE.libs.errors))
    return labserve.serve(Handler, port=a.port, name="FTIR", open_browser=not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
