"""A legend placed under the axis survives the report figure as the module drew it (not cut off by the tight box)."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from labbundle import Bundle  # noqa: E402


def curves(below: bool):
    fig, ax = plt.subplots(figsize=(5, 3.5))
    for k in range(3):
        ax.plot([0, 1, 2], [k, k + 1, k + 3], label=f"Probe M{k + 1}")
    ax.set_xlabel("|i| [µA/cm²]")
    ax.set_ylabel("E [V]")
    if below:                                   # as Werkstoffe charts._legend(below=True) places it
        lg = ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), borderaxespad=0, frameon=False)
        lg._lab_below = 0
        lg.set_in_layout(False)
    fig.tight_layout()
    return fig


class LegendBelow(unittest.TestCase):
    def test_the_image_grows_by_the_legend(self):
        b = Bundle("x", "X", "T", "de")
        b.add_figure(curves(True), "mit", "Kurven.")
        b.add_figure(curves(False), "ohne", "Kurven.")
        d = b.to_dict()
        files = getattr(b, "files", None) or d.get("files") or {}
        def height(name):
            png = next(v for k, v in files.items() if k.endswith(f"{name}.png"))
            if isinstance(png, str):
                import base64
                png = base64.b64decode(png)
            return mpimg.imread(io.BytesIO(png)).shape[0]
        self.assertGreater(height("mit"), height("ohne") + 20)   # three entries in one or more rows under the x label


if __name__ == "__main__":
    unittest.main()
