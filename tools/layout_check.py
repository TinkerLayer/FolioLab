"""Measure G-3 and G-4 (docs/COMPLETENESS.md) over every figure a module's test suite saves.

Runs the module's tests with matplotlib's Figure.savefig wrapped: every figure saved is checked once with
labstyle.layout_faults (legend over data, text over text, text over the plot frame, text cut off). The summary lists
per figure id how many saved figures had which fault. The tests themselves run as usual.

    python -X utf8 tools/layout_check.py tga ftir            # some modules
    python -X utf8 tools/layout_check.py                     # all modules with figures

Each module runs in its own process (cwd modules/<m>, PYTHONPATH module + sdk/python). Used for CP-1."""
import collections
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULES = ["tga", "ftir", "mikroskopie", "elektrochemie", "datenaufbereitung", "diagramme", "rechner", "elementrechner",
           "zugversuch", "werkstoffe"]

CHILD = r'''
import inspect, json, os, sys, unittest
mod, out_path = sys.argv[1], sys.argv[2]
import matplotlib
matplotlib.use("Agg")
import matplotlib.figure as mfig
import labstyle
orig = mfig.Figure.savefig
out = open(out_path, "a", encoding="utf-8")
def where():
    fid = test = caller = None
    for fr in inspect.stack()[2:]:
        loc = fr.frame.f_locals
        if fid is None and fr.function == "_render" and "fid" in loc:
            fid = loc["fid"]
        if caller is None and "matplotlib" not in fr.filename and "<string>" not in fr.filename:
            caller = f"{os.path.basename(fr.filename)}:{fr.function}"
        s = loc.get("self")
        if isinstance(s, unittest.TestCase):
            test = s.id()
            break
    return fid, test, caller
def patched(self, *a, **k):
    r = orig(self, *a, **k)
    if getattr(self, "_layout_checked", False):
        return r
    self._layout_checked = True
    try:
        faults = labstyle.layout_faults(self)
    except Exception as e:
        faults = [{"kind": "check-error", "axes": -1, "text": repr(e)[:80], "other": ""}]
    fid, test, caller = where()
    out.write(json.dumps({"module": mod, "fid": fid, "test": test, "caller": caller, "faults": faults}, ensure_ascii=False) + "\n")
    out.flush()
    return r
mfig.Figure.savefig = patched
res = unittest.main(module=None, argv=["layout", "discover", "-s", "tests"], exit=False, verbosity=0).result
print(f"RESULT {mod} run={res.testsRun} fail={len(res.failures)} err={len(res.errors)}", flush=True)
'''


def summary(path: str) -> str:
    figs, bad, ex = collections.Counter(), collections.Counter(), {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        fid = re.sub(r"\d+", "#", r["fid"]) if r["fid"] else (r["caller"] or "?")
        figs[(r["module"], fid)] += 1
        for f in r["faults"]:
            k = (r["module"], fid, f["kind"])
            bad[k] += 1
            ex.setdefault(k, (f["text"], f["other"]))
    out = []
    for m in sorted({m for m, _ in figs}):
        keys = [k for k in figs if k[0] == m]
        clean = [k for k in keys if not any(b[:2] == k for b in bad)]
        out.append(f"## {m}: {len(keys)} figures, {len(clean)} without faults")
        for k in sorted(b for b in bad if b[0] == m):
            t, o = ex[k]
            out.append(f"  {k[1]:<28} {k[2]:<17} {bad[k]:>4} in {figs[k[:2]]:<4} e.g. '{t}' / '{o}'")
    return "\n".join(out)


def main(argv):
    mods = argv or MODULES
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    os.close(fd)
    child = os.path.join(tempfile.gettempdir(), "folio_layout_child.py")
    with open(child, "w", encoding="utf-8") as f:
        f.write(CHILD)
    for m in mods:
        cwd = os.path.join(ROOT, "modules", m)
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([cwd, os.path.join(ROOT, "sdk", "python")])}
        p = subprocess.run([sys.executable, "-X", "utf8", child, m, path], cwd=cwd, env=env, capture_output=True, text=True)
        print(next((l for l in p.stdout.splitlines() if l.startswith("RESULT")), f"RESULT {m} did not finish"), flush=True)
    print(summary(path))


if __name__ == "__main__":
    main(sys.argv[1:])
