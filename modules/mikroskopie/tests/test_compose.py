"""Composed figures: a part that is off stays out of drawing and caption until chosen, and two figures join as vectors."""
import base64
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from mikro import bundle  # noqa: E402
from mikro import charts as C  # noqa: E402
from mikro.imageio import load_bytes, sample_image  # noqa: E402

STATE = {"pipeline": [{"op": "background", "radius": 30}, {"op": "gauss", "sigma": 1.5},
                      {"op": "threshold", "method": "otsu", "dark": True}, {"op": "fill"}],
         "particles": {"size_min": 2}, "scalebar": {"pos": "bl", "len": 20, "box": True},
         "rois": [{"type": "line", "x1": 100, "y1": 300, "x2": 600, "y2": 320, "name": "L1"}]}


class Composed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = sample_image()

    def build(self, styles=None, lang="de"):
        st = load_bytes(self.raw, self.name)
        req = {"items": [{"name": self.name, "state": copy.deepcopy(STATE)}]}
        if styles:
            req["styles"] = styles
        return bundle.build([(st, self.raw, copy.deepcopy(STATE))], req, lang)

    @staticmethod
    def item(b, fid):
        return next(x for x in b["items"] if x.get("kind") == "figure" and x["id"] == fid)

    def test_off_part_appears_only_when_chosen(self):
        plain = self.build()
        self.assertNotIn("Quantilen", self.item(plain, "groessen")["caption"])
        self.assertTrue(next(p for p in self.item(plain, "groessen")["parts"] if p["id"] == "quantile")["off"])
        on = self.build({"groessen": {"parts": {"quantile": {"hidden": False}}}})
        self.assertIn("Quantilen", self.item(on, "groessen")["caption"])
        self.assertNotEqual(on["files"]["fig/groessen.png"], plain["files"]["fig/groessen.png"])

    def test_layer_is_not_on_the_axes_while_off(self):
        rows = [{"ECD": 1.0 + 0.1 * i, "Weight": 1.0} for i in range(20)]
        stats = {"D10": 1.2, "D90": 2.7}
        off = C.fig_sizes(rows, "µm", "de", show=set(), stats=stats)
        on = C.fig_sizes(rows, "µm", "de", show={"quantile"}, stats=stats)
        self.assertEqual(len(on.axes[0].lines), len(off.axes[0].lines) + 2)
        plt.close(off)
        plt.close(on)

    def test_two_figures_join_as_vector_graphics(self):
        spec = {"groessen": {"combine": {"figure": "summenkurve", "layout": "side"}}}
        b = self.build(spec)
        it = self.item(b, "groessen")
        self.assertTrue(it["caption"].startswith("(a) "))
        self.assertIn(" (b) Summenverteilung", it["caption"])
        self.assertTrue(base64.b64decode(b["files"]["fig/groessen.pdf"]).startswith(b"%PDF"))
        self.assertNotIn("A panel was drawn", " ".join((it.get("style") or {}).get("notes") or []))


if __name__ == "__main__":
    unittest.main()
