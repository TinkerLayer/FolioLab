"""Composed figures (docs/MODULES.md): a layer that is off is neither drawn nor named; chosen, it is both; two figures join."""
import base64
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

from ftir import bundle, samples  # noqa: E402
from ftir import charts as C  # noqa: E402
from ftir.analysis import run  # noqa: E402
from ftir.readers import load_bytes  # noqa: E402

STATE = {"pipeline": [{"op": "to_abs"}], "peaks": {"params": {}}, "groups": True,
         "bands": [{"name": "C=O", "lo": 1650, "hi": 1780}, {"name": "Ring", "lo": 700, "hi": 745}],
         "ratios": [{"name": "C=O/Ring", "num": "C=O", "den": "Ring"}],
         "fits": [{"lo": 1660, "hi": 1780, "shape": "gauss", "baseline": "linear", "centers": [1715]}]}


def figure(b, fid):
    return next(i for i in b["items"] if i["kind"] == "figure" and i["id"] == fid)


class Composed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = samples.make("pet")

    def build(self, styles=None, lang="de"):
        return bundle.build([(self.raw, self.name, 0, STATE)], {"items": [], "styles": styles or {}}, lang)

    def test_off_part_is_offered_but_not_in_the_caption(self):
        fig = figure(self.build(), "spektrum")
        part = next(p for p in fig["parts"] if p["id"] == "banden.fwhm")
        self.assertTrue(part["off"])
        self.assertNotIn("Halbwertsbreiten", fig["caption"])

    def test_chosen_part_is_drawn_and_named(self):
        b = self.build({"spektrum": {"parts": {"banden.fwhm": {"hidden": False}}}})
        self.assertIn("Halbwertsbreiten", figure(b, "spektrum")["caption"])
        sp = load_bytes(self.raw, self.name)[0]
        a = run(sp, STATE)
        make = bundle._draw(C.fig_spectra, [{"name": "x", "x": a.sp.x, "y": a.sp.y}], a.sp.yunit, "de", peaks=a.peaks)
        for show, n in ((set(), 0), ({"banden.fwhm"}, 1)):
            f = make(show=show)
            drawn = [t for t in f.axes[0].texts if getattr(t, "_labpart", "") == "banden.fwhm"]
            self.assertEqual(bool(drawn), bool(n))
            plt.close(f)

    def test_citation_of_a_part_follows_it(self):
        off = figure(self.build(), "spektrum")
        on = figure(self.build({"spektrum": {"parts": {"banden.zuordnung": {"hidden": False}}}}), "spektrum")
        self.assertNotIn("socrates2001", off["cites"])
        self.assertIn("socrates2001", on["cites"])

    def test_fit_caption_follows_the_curves(self):
        b = self.build({"anpassung1": {"parts": {"banden": {"hidden": True}}}})
        cap = figure(b, "anpassung1")["caption"]
        self.assertNotIn("Einzelbanden", cap)
        self.assertIn("Summe der Banden", cap)

    def test_two_figures_join_as_vector_graphics(self):
        b = self.build({"spektrum": {"combine": {"figure": "flaechen-werte", "layout": "side", "options": {"wert": "height"}}}})
        fig = figure(b, "spektrum")
        self.assertTrue(fig["caption"].startswith("(a) "))
        self.assertIn("(b) Höhe der Banden", fig["caption"])
        pdf = base64.b64decode(b["files"][fig["file"]])
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertNotIn("300 dpi", " ".join((fig.get("style") or {}).get("notes") or []))


if __name__ == "__main__":
    unittest.main()
