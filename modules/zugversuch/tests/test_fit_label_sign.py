"""The label of the regression line in the fit figure shows the sign of the intercept as it is (no "- -0.03")."""
import unittest

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import zvsynth as Z  # noqa: E402
from flps.export import charts as C  # noqa: E402


class FitLineLabel(unittest.TestCase):
    def _label(self, shift):
        eps, sig = Z.steel(800)
        r = Z.run(*Z.with_break(eps, sig + shift), name="sign")
        fig, ax = plt.subplots()
        C.chart2_fit(r, ax, full=True)
        lab = [t for t in ax.get_legend_handles_labels()[1] if t.startswith("Gerade")][0]
        plt.close(fig)
        return lab, r.fit.q

    def test_no_double_minus(self):
        for shift in (0.0, 5.0, -5.0):
            lab, q = self._label(shift)
            self.assertNotIn("− −", lab, lab)
            self.assertNotIn("+ −", lab, lab)
            self.assertIn("−" if q < 0 else "+", lab.split("·t")[1], (q, lab))


if __name__ == "__main__":
    unittest.main()
