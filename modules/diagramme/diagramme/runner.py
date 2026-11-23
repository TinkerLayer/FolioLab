"""Runs one approved script in its own process. Started by `script.py` as a copy in a temporary folder.

Input: `in.json`. Output: `result.json` and image files in the output folder. JSON and image files only, never pickle.
This file runs without the module on its import path until `in.json` says where it is.
"""
import json
import math
import os
import sys
import time
import traceback


def plain(v, depth=0):
    """What a script hands back in `results`: numbers, texts, booleans, and short lists and dictionaries of these."""
    if depth > 4:
        return None
    if v is None or isinstance(v, (bool, str)):
        return v[:2000] if isinstance(v, str) else v
    if isinstance(v, int):
        return v if abs(v) < 2 ** 53 else float(v)
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if hasattr(v, "tolist"):
        return plain(v.tolist(), depth)
    if isinstance(v, (list, tuple)):
        return [plain(x, depth + 1) for x in list(v)[:1000]]
    if isinstance(v, dict):
        return {str(k)[:80]: plain(x, depth + 1) for k, x in list(v.items())[:200]}
    return str(v)[:200]


def tables_of(job):
    import numpy as np
    from diagramme.tables import Table
    out = {}
    for t in job.get("tables") or []:
        data = {}
        for c in t["columns"]:
            vals = t["data"].get(c["key"])
            if vals is None:
                continue
            data[c["key"]] = np.asarray(vals, dtype=str) if c.get("dtype") == "text" else np.asarray(vals, dtype=float)
        out[t["id"]] = Table(t["id"], t["name"], t["columns"], data, int(t["n"]), t["used"], t.get("info"))
    return out


def main():
    job_dir = sys.argv[1]
    with open(os.path.join(job_dir, "in.json"), encoding="utf-8") as fh:
        job = json.load(fh)
    for p in reversed(job.get("paths") or []):
        sys.path.insert(0, p)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    out_dir = job["out"]
    result = {"ok": False, "error": "", "values": {}, "traceback": ""}
    t0 = time.time()
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        from diagramme import doc as D, figure as F
        from diagramme.messages import Notes
        notes = Notes()
        doc = job["doc"]
        tabs = tables_of(job)
        lang = job.get("lang") or "de"
        pix = int(job.get("dpi") or 150)
        with F.style_context(doc, notes):
            if job["mode"] == "after":
                scene = F.build(doc, tabs, lang, notes, dpi=pix)
                fig = scene.fig
                axes = {p.id: p.ax for p in scene.panels if p.ax is not None}
            else:
                fg = doc["figure"]
                fig = plt.figure(figsize=(fg["width_mm"] / 25.4, fg["height_mm"] / 25.4), dpi=pix, layout="constrained")
                axes = {}
            data = {tid: {k: v for k, v in tab.data.items()} for tid, tab in tabs.items()}
            results = {}
            space = {"__name__": "__main__", "fig": fig, "axes": axes, "tables": data, "results": results, "np": np, "plt": plt,
                     "matplotlib": matplotlib, "doc": doc}
            before = F.geometry(fig) if job["mode"] == "after" else None
            exec(compile(job["code"], "<script>", "exec"), space)
            final = space.get("fig", fig)
            if not hasattr(final, "savefig"):
                final = plt.gcf()
            same = False
            if before is not None and final is fig:
                try:
                    F.keep_inside(fig)
                    now = F.geometry(fig)
                    same = len(now) == len(before) and all(abs(a - b) <= 1e-4 * max(1.0, abs(b))
                                                           for p, q in zip(now, before) for a, b in zip(p, q))
                except Exception:  # noqa: BLE001 - a figure the script left unusual is still saved as it stands
                    same = False
            wanted = job.get("formats")
            for fmt in (["png"] if wanted is None else wanted):
                final.savefig(os.path.join(out_dir, "figure." + fmt), format=fmt, dpi=pix)
            result["values"] = plain(space.get("results", results)) or {}
            result["same_geometry"] = same
            result["ok"] = True
    except SystemExit as e:
        result["error"] = f"exit {e.code}"
    except BaseException as e:  # noqa: BLE001 - the script's own failure, reported to the page
        result["error"] = f"{type(e).__name__}: {e}"[:2000]
        result["traceback"] = traceback.format_exc()[-6000:]
    result["seconds"] = round(time.time() - t0, 3)
    tmp = os.path.join(out_dir, "result.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, allow_nan=False)
    os.replace(tmp, os.path.join(out_dir, "result.json"))
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
