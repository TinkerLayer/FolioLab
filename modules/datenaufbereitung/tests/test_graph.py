"""Graphical point exclusion (the series for the graph, the step the graph writes, the plain exclusion it ends up as) and the
"thin long tables" switch of the report dialog traced from the HTTP body to the bundle."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import labdataset as DS  # noqa: E402

from daten import bundle as B  # noqa: E402
from daten import datasets as D  # noqa: E402
from daten import server as S  # noqa: E402
from test_datasets import DatasetServerTest  # noqa: E402

LOGIC = ROOT / "daten" / "static" / "exclgraph.js"
NODE = next((p for p in (ROOT.parents[1] / "tools" / "node" / "node.exe", Path(shutil.which("node") or "")) if p and p.is_file()), None)


def two_cols(n=8, bad=3):
    t = np.arange(1, n + 1, dtype=float)
    y = 10 + 0.1 * np.arange(n)
    y[bad] = 99.0
    return DS.from_columns("Probe", [{"key": "t", "name": "t", "unit": "s", "role": "x", "values": t},
                                     {"key": "y", "name": "y", "unit": "mm", "role": "y", "values": y}])


def js(expr: str):
    """Evaluate `expr` against the page's pure exclusion logic (exclgraph.js) in Node."""
    code = f"const L = require({json.dumps(str(LOGIC))}); process.stdout.write(JSON.stringify({expr}));"
    r = subprocess.run([str(NODE), "-e", code], capture_output=True, text=True, timeout=60, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class PlotSeries(unittest.TestCase):
    def test_series_marks_excluded_and_flagged_rows(self):
        ds = D.derive(two_cols(), [{"op": "outliers", "method": "iqr", "col": "y", "k": 1.5},
                                   {"op": "exclude", "rows": [3], "reason": "Luftblase"}], "P")
        s = S.plot_series(ds, "t", "y")
        self.assertEqual(s["rows"], list(range(8)))
        self.assertEqual(s["ex"], [0, 0, 0, 1, 0, 0, 0, 0])
        self.assertEqual(s["fl"][3], 1)
        self.assertEqual(s["yv"][3], 99.0)
        self.assertFalse(s["thinned"])
        idx = S.plot_series(ds, "", "y")                                   # no x column: the row number
        self.assertEqual(idx["xv"], [float(i) for i in range(1, 9)])

    def test_long_column_is_thinned_but_keeps_peaks_and_flags(self):
        n = 30000
        y = np.sin(np.arange(n) / 500)
        y[12345] = 40.0
        ds = DS.from_columns("Lang", [{"key": "y", "name": "y", "unit": "mm", "role": "y", "values": y}])
        s = S.plot_series(ds, "", "y", cap=2000)
        self.assertTrue(s["thinned"] and s["total"] == n)
        self.assertLess(len(s["rows"]), 2600)
        self.assertIn(12345, s["rows"])                                    # the peak is the point to click
        self.assertEqual(len(s["rows"]), len(s["xv"]))

    def test_unknown_column_is_reported_not_raised_by_the_route_helper(self):
        self.assertIn("error", S._plot(two_cols(), {"y": "gibtsnicht"}))
        with self.assertRaises(ValueError):
            S.plot_series(two_cols(), "", "gibtsnicht")


@unittest.skipUnless(NODE, "node not available")
class GraphStep(unittest.TestCase):
    """What a click or a box does to the list of cleaning steps, and that the result is an ordinary exclusion."""

    def test_click_adds_an_exclude_step_and_merges_with_the_same_reason(self):
        a = js("L.change([], [3], 'Luftblase', 'exclude')")
        self.assertEqual(a["ops"], [{"op": "exclude", "rows": [3], "codes": [], "reason": "Luftblase"}])
        b = js("L.change(%s, [5, 3, 1], ' Luftblase ', 'exclude')" % json.dumps(a["ops"]))
        self.assertEqual(b["ops"][0]["rows"], [1, 3, 5])
        c = js("L.change(%s, [6], 'Anderes', 'exclude')" % json.dumps(a["ops"]))
        self.assertEqual(len(c["ops"]), 2)
        self.assertEqual(js("L.change([], [3], '', 'exclude')")["done"], [])        # a reason is required

    def test_restore_only_takes_rows_out_of_the_last_exclude_step(self):
        ops = [{"op": "exclude", "rows": [2], "reason": "frueher"}, {"op": "sort", "col": "y"},
               {"op": "exclude", "rows": [3, 4], "reason": "Grafik"}]
        r = js("L.change(%s, [4, 2], '', 'restore')" % json.dumps(ops))
        self.assertEqual(r["done"], [4])
        self.assertEqual(r["skipped"], [2])                                           # belongs to an earlier step
        self.assertEqual(r["ops"][2]["rows"], [3])
        gone = js("L.change(%s, [3], '', 'restore')" % json.dumps([{"op": "exclude", "rows": [3], "reason": "x"}]))
        self.assertEqual(gone["ops"], [])                                              # an emptied step disappears

    def test_hit_test_and_box(self):
        pts = [{"px": 10, "py": 10}, None, {"px": 50, "py": 52}, {"px": 90, "py": 20}]
        self.assertEqual(js("L.nearest(%s, 48, 50, 8)" % json.dumps(pts)), 2)
        self.assertEqual(js("L.nearest(%s, 30, 30, 8)" % json.dumps(pts)), -1)
        self.assertEqual(js("L.inBox(%s, 100, 60, 0, 0)" % json.dumps(pts)), [0, 2, 3])
        ser = {"rows": [7, 8, 9], "ex": [0, 1, 0]}
        self.assertEqual(js("L.pick(%s, [0, 1, 2], false)" % json.dumps(ser)), [7, 9])
        self.assertEqual(js("L.pick(%s, [0, 1, 2], true)" % json.dumps(ser)), [8])

    def test_the_graph_step_is_an_ordinary_fingerprinted_exclusion(self):
        ops = js("L.change([], [3], 'Luftblase', 'exclude')")["ops"]
        v1 = D.derive(two_cols(), ops, "P")
        self.assertEqual({f["row"] for f in v1.header["flags"] if f.get("excluded")}, {3})
        self.assertIn("fp", ops[0])                                                    # stored like any other exclusion
        shifted = D.derive(DS.from_columns("Probe", [
            {"key": "t", "name": "t", "unit": "s", "role": "x", "values": [0.0] + list(range(1, 9))},
            {"key": "y", "name": "y", "unit": "mm", "role": "y", "values": [9.9] + [10 + 0.1 * i if i != 3 else 99.0 for i in range(8)]}]),
            ops, "P")
        self.assertEqual({f["row"] for f in shifted.header["flags"] if f.get("excluded")}, {4})   # re-sorted/imported: it follows the row
        self.assertEqual(float(shifted.data["y"][4]), 99.0)
        text = v1.header["provenance"]["steps"][0]["text"]
        self.assertIn("Luftblase", text)
        b = B.build(v1, {"share": "s", "version": 1}, {"lang": "en"}, S.describe_step)
        tex = base64.b64decode(b["files"]["text-methodik.tex"]).decode("utf-8")
        self.assertIn("Luftblase", tex)                                                # appears in the report methods
        self.assertIn("excluded", tex)


class GraphRoute(DatasetServerTest):
    def test_preview_returns_the_series_and_survives_a_missing_column(self):
        iid, steps = self.sheet()
        st, p = self.post("/api/ds/publish", {"id": iid, "sheet": 0, "steps": steps, "title": "Zugprobe"})
        sid = p["share"]
        ops = [{"op": "exclude", "rows": [1], "reason": "Grafik"}]
        st, pv = self.post("/api/ds/preview", {"share": sid, "ops": ops, "plot": {"x": "F", "y": "dL"}})
        self.assertEqual(st, 200, pv)
        self.assertEqual(pv["plot"]["ex"], [0, 1, 0])
        self.assertEqual(pv["plot"]["yv"], [0.0, 0.1, 0.2])
        st, bare = self.post("/api/ds/preview", {"share": sid, "ops": [], "plot": {"x": "", "y": "dL"}})
        self.assertEqual(st, 200, bare)
        self.assertEqual(bare["plot"]["ex"], [0, 0, 0])                                # the graph also works before any step
        st, bad = self.post("/api/ds/preview", {"share": sid, "ops": ops, "plot": {"x": "", "y": "weg"}})
        self.assertEqual(st, 200)
        self.assertIn("error", bad["plot"])
        self.assertIn("page", bad)

    def test_bundle_preview_draws_only_the_styled_figure(self):
        """What Lab.figureView asks for: `vorschau` as PNG with its style, no PDF and no other figure; and the graph counts as
        that figure only with the figure's columns and before any step."""
        iid, steps = self.sheet()
        st, p = self.post("/api/ds/publish", {"id": iid, "sheet": 0, "steps": steps, "title": "Zugprobe"})
        sid = p["share"]
        body = {"share": sid, "lang": "de", "preview": {"item": "vorschau", "svg": False}}
        st, plain = self.post("/api/bundle", body)
        self.assertEqual(st, 200, plain)
        st, styled = self.post("/api/bundle", {**body, "styles": {"vorschau": {"parts": {"mittel": {"hidden": False}}}}})
        self.assertEqual(st, 200, styled)
        for b in (plain, styled):
            self.assertEqual([k for k in b["files"] if k.startswith("fig/")], ["fig/vorschau.png"])
            self.assertTrue(base64.b64decode(b["files"]["fig/vorschau.png"]).startswith(b"\x89PNG"))
        self.assertNotEqual(styled["files"]["fig/vorschau.png"], plain["files"]["fig/vorschau.png"])
        it = next(i for i in styled["items"] if i.get("id") == "vorschau")
        self.assertIn("Mittelwert", it["caption"])
        ds, _ = D.load(S.STATE.envs, sid, None)
        xc, ys = B.plot_columns(ds)
        same = {"x": xc["key"], "y": ys[0]["key"]}
        st, g = self.post("/api/ds/preview", {"share": sid, "ops": [], "plot": same})
        self.assertEqual(g["plot"]["report"], {"figure": "vorschau", "version": p["version"]})
        st, g = self.post("/api/ds/preview", {"share": sid, "ops": [], "plot": {"x": "", "y": same["y"]}})
        self.assertNotIn("report", g["plot"])                                          # row number on x: not the figure
        ops = [{"op": "exclude", "rows": [1], "reason": "Grafik"}]
        st, g = self.post("/api/ds/preview", {"share": sid, "ops": ops, "plot": same})
        self.assertNotIn("report", g["plot"])                                          # an unsaved result: no report figure


class ThinSwitchReachesTheBundle(DatasetServerTest):
    """The report dialog's box "thin long tables": page -> shared send dialog (name=inc, value=data_thin, checked) ->
    api('api/bundle', {include}) -> module route -> bundle.build -> inc.get('data_thin') -> table rows."""

    N = 5200

    def make(self):
        st, j = self.post("/api/manual/new", {"name": "Lang"})
        iid = j["files"][0]["id"]
        w = [{"r": 0, "c": 0, "v": "t"}, {"r": 0, "c": 1, "v": "y"}]
        for i in range(self.N):
            w += [{"r": 1 + i, "c": 0, "v": str(i)}, {"r": 1 + i, "c": 1, "v": str((i * 7) % 13)}]
        self.post("/api/manual/write", {"id": iid, "sheet": 0, "writes": w})
        st, g = self.post("/api/recipe/guess", {"id": iid, "sheet": 0})
        st, p = self.post("/api/ds/publish", {"id": iid, "sheet": 0, "steps": g["steps"], "title": "Lang"})
        self.assertEqual(st, 200, p)
        return p["share"]

    @staticmethod
    def rows(b):
        return len(base64.b64decode(b["files"]["data/daten.csv"]).decode("utf-8").strip().splitlines()) - 1

    def test_unticked_box_gives_all_rows_ticked_gives_a_thinned_table(self):
        sid = self.make()
        # exactly what sdk.js sends for a ticked and an unticked box: {data_thin: true|false} among the other switches
        st, on = self.post("/api/bundle", {"share": sid, "lang": "de", "include": {"data": True, "data_thin": True}})
        self.assertEqual(st, 200, on)
        self.assertLess(self.rows(on), 2600)
        st, off = self.post("/api/bundle", {"share": sid, "lang": "de", "include": {"data": True, "data_thin": False}})
        self.assertEqual(self.rows(off), self.N)
        self.assertFalse(off["source"]["request"]["include"]["data_thin"])             # kept for Refresh
        st, rb = self.post("/api/bundle/rebuild", {"source": off["source"]})
        self.assertEqual(st, 200, rb)
        self.assertEqual(self.rows(rb), self.N)                                        # Refresh keeps the user's choice


if __name__ == "__main__":
    unittest.main()
