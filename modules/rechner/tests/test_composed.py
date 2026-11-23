"""Composed report figures: what a diagram can show, what is off by default, and a second diagram beside it."""
import base64
import copy
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import image as mimage  # noqa: E402

from rechner import bundle as B  # noqa: E402
from rechner import graph as G  # noqa: E402

VIEW = {"xmin": -3, "xmax": 3, "ymin": -2, "ymax": 6}
REQ = {"plots": [{"title": "Parabel", "view": VIEW, "rows": [{"id": "1", "src": "y = x^2 - 1"}, {"id": "2", "src": "y = x + 1"},
                                                             {"id": "3", "src": "a = 1.5"}]},
                 {"title": "Alt", "view": VIEW, "functions": [{"kind": "fx", "expr": "x^2 - 1"}]}]}


def build(styles=None, lang="de"):
    req = copy.deepcopy(REQ)
    if styles:
        req["styles"] = styles
    return B.build(req, lang=lang)


def figure(d, fid="diagramm1"):
    return next(i for i in d["items"] if i.get("kind") == "figure" and i["id"] == fid)


def part(it, pid):
    return next(p for p in it["parts"] if p["id"] == pid)


class Parts(unittest.TestCase):
    def test_curves_are_on_and_points_off(self):
        it = figure(build())
        self.assertNotIn("off", part(it, "z.1"))
        self.assertTrue(part(it, "poi.null")["off"])
        self.assertEqual(part(it, "poi.null.wert")["parent"], "poi.null")
        self.assertEqual(it["caption"], "Parabel")

    def test_default_off_part_enters_and_leaves_the_caption(self):
        on = figure(build({"diagramm1": {"parts": {"poi.null": {"hidden": False}}}}))
        self.assertIn("Nullstellen", on["caption"])
        self.assertNotIn("shown", part(on, "poi.null"))
        off = figure(build({"diagramm1": {"parts": {"poi.null": {"hidden": True}}}}))
        self.assertEqual(off["caption"], "Parabel")
        self.assertIs(part(off, "poi.null")["shown"], False)

    def test_points_are_those_of_the_curves(self):
        res, fns = G.evaluate(REQ["plots"][0], {}, "de")
        items, _ = G.plan(REQ["plots"][0], res, "de")
        pts = G.report_points(fns, {i["row"]: i["part"] for i in items if i.get("row") in fns}, (-3, 3, -2, 6))
        roots = sorted(p["x"] for p in pts if p["kind"] == "root" and p["of"] == ["z.1"])
        self.assertEqual(len(roots), 2)
        self.assertAlmostEqual(roots[0], -1.0, places=6)
        self.assertAlmostEqual(roots[1], 1.0, places=6)
        low = [p for p in pts if p["kind"] == "min"]
        self.assertEqual(len(low), 1)
        self.assertEqual((low[0]["x"], round(low[0]["y"], 6)), (0.0, -1.0))
        self.assertEqual(sorted(round(p["x"], 6) for p in pts if p["kind"] == "int"), [-1.0, 2.0])

    def test_no_invented_points(self):
        for src in ("y = floor(x)", "y = 1/x", "y = 0*x"):
            plot = {"view": VIEW, "rows": [{"id": "1", "src": src}]}
            res, fns = G.evaluate(plot, {}, "de")
            items, _ = G.plan(plot, res, "de")
            pts = G.report_points(fns, {"1": items[0]["part"]}, (-3, 3, -2, 6))
            with self.subTest(src):
                self.assertEqual([p for p in pts if p["kind"] in ("max", "min", "root")], [])

    def test_point_leaves_with_its_curve(self):
        plot = REQ["plots"][0]
        res, fns = G.evaluate(plot, {}, "de")
        items, _ = G.plan(plot, res, "de")
        pts = G.report_points(fns, {i["row"]: i["part"] for i in items if i.get("row") in fns}, (-3, 3, -2, 6))
        fig = G.painter(plot, items, "de", None, pts, [])(show={"z.2", "poi.schnitt", "poi.min", "gitter"})
        marked = [a for a in fig.axes[0].lines if getattr(a, "_labpart", "") == "poi.schnitt"]
        low = [a for a in fig.axes[0].lines if getattr(a, "_labpart", "") == "poi.min"]
        self.assertFalse(marked[0].get_visible())         # the intersection needs both curves
        self.assertFalse(low[0].get_visible())
        plt.close(fig)

    def test_point_of_two_kinds_has_one_label(self):
        plot = REQ["plots"][0]
        res, fns = G.evaluate(plot, {}, "de")
        items, _ = G.plan(plot, res, "de")
        pts = G.report_points(fns, {i["row"]: i["part"] for i in items if i.get("row") in fns}, (-3, 3, -2, 6))
        fig = G.painter(plot, items, "de", None, pts, [])(
            show={"z.1", "z.2", "poi.null", "poi.null.wert", "poi.schnitt", "poi.schnitt.wert"})
        texts = [t.get_text() for t in fig.axes[0].texts]
        self.assertEqual(texts.count("(−1 | 0)"), 1)      # root of one curve and intersection of both
        plt.close(fig)


class Combined(unittest.TestCase):
    def test_two_panels_are_drawn(self):
        d = build({"diagramm1": {"parts": {"poi.max": {"hidden": True}, "poi.min": {"hidden": False}, "poi.min.wert": {"hidden": False}},
                                 "combine": {"figure": "diagramm2", "layout": "side",
                                             "parts": {"poi.null": {"hidden": False}}}}})
        it = figure(d)
        self.assertTrue(it["caption"].startswith("(a) Parabel mit den Tiefpunkten"))
        self.assertIn("(b) Alt mit den Nullstellen", it["caption"])
        self.assertTrue(base64.b64decode(d["files"][it["file"]]).startswith(b"%PDF"))
        png = mimage.imread(io.BytesIO(base64.b64decode(d["files"][it["preview"]])), format="png")
        self.assertGreater(png.shape[1], png.shape[0])     # side by side
        self.assertGreater(np.ptp(png[..., :3]), 0.5)


if __name__ == "__main__":
    unittest.main()
