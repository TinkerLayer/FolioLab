import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import numpy as np  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from tga import charts as C  # noqa: E402


def tick_texts(fig):
    fig.canvas.draw()
    out = []
    for ax in fig.axes:
        out += [t.get_text() for t in ax.get_xticklabels() + ax.get_yticklabels() if t.get_text()]
    plt.close(fig)
    return out


class Ticks(unittest.TestCase):
    """German figures show the decimal comma on the axes like the tables; English ones the point."""

    def figs(self, lang):
        x = np.linspace(0, 1, 50)
        s = [{"name": "a", "x": x, "m": 100 - 50 * x, "dtg": 0.5 * x, "part": None}]
        yield C.fig_overlay(s, lang, "t")
        comp = {"rows": [{"name": "A", "pct": 62.5}, {"name": "B", "pct": 37.5}]}
        yield C.fig_composition(comp, lang)

    def test_german_axes_use_commas(self):
        texts = [t for f in self.figs("de") for t in tick_texts(f)]
        self.assertTrue(any("," in t for t in texts), texts)
        self.assertFalse(any("." in t for t in texts), texts)

    def test_english_axes_use_points(self):
        texts = [t for f in self.figs("en") for t in tick_texts(f)]
        self.assertTrue(any("." in t for t in texts), texts)
        self.assertFalse(any("," in t for t in texts), texts)


if __name__ == "__main__":
    unittest.main()
