import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import numpy as np  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from mikro import charts as C  # noqa: E402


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
        d = np.linspace(0, 1, 30)
        yield C.fig_profile(d, 100 + 50 * d, "µm", lang)
        rows = [{"ECD": 0.1 * i, "Circ.": 0.5 + 0.01 * i} for i in range(1, 30)]
        yield C.fig_shape(rows, "µm", lang)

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
