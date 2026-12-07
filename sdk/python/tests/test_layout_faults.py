"""labstyle.layout_faults: the measured part of G-3 and G-4 (docs/COMPLETENESS.md)."""
import unittest

import labstyle as LS

LS.use_agg()
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def kinds(fig):
    return sorted({f["kind"] for f in LS.layout_faults(fig)})


class LayoutFaultsTest(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def curve(self):
        fig, ax = plt.subplots(figsize=(4, 3))
        x = np.linspace(0, 10, 200)
        ax.plot(x, np.full_like(x, 5.0), label="flat curve across the plot")
        ax.set_ylim(0, 10)
        ax.set_xlabel("x [s]")
        ax.set_ylabel("y [V]")
        return fig, ax

    def test_clean_figure(self):
        fig, ax = self.curve()
        self.assertEqual(LS.layout_faults(fig), [])

    def test_legend_over_data(self):
        fig, ax = self.curve()
        ax.legend(loc="center")
        self.assertIn("legend-over-data", kinds(fig))

    def test_legend_in_empty_corner(self):
        fig, ax = self.curve()
        ax.legend(loc="upper right")
        self.assertNotIn("legend-over-data", kinds(fig))

    def test_legend_below_is_fine(self):
        fig, ax = self.curve()
        LS.legend(ax, below=4)
        LS.legends_below(fig)
        self.assertEqual(LS.layout_faults(fig), [])

    def test_scatter_points_count(self):
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.scatter([5], [5], label="one point")
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        ax.legend(loc="center")
        self.assertIn("legend-over-data", kinds(fig))

    def test_texts_over_each_other(self):
        fig, ax = self.curve()
        ax.text(5, 7, "E_corr = -0.512 V")
        ax.text(5.1, 7.05, "i_corr = 1.2 uA/cm2")
        self.assertIn("text-over-text", kinds(fig))

    def test_text_over_frame(self):
        fig, ax = self.curve()
        ax.text(9.5, 2, "a long value label running out of the plot")
        self.assertIn("text-over-frame", kinds(fig))

    def test_text_placed_outside_is_fine(self):
        fig, ax = self.curve()
        ax.text(1.02, 0.5, "outside on purpose", transform=ax.transAxes)
        self.assertNotIn("text-over-frame", kinds(fig))

    def test_crowded_tick_labels(self):
        fig, ax = plt.subplots(figsize=(2, 2))
        ax.plot(range(30), range(30))
        ax.set_xticks(range(30))
        ax.set_xticklabels([f"name {i}" for i in range(30)])
        self.assertIn("text-over-text", kinds(fig))

    def test_slanted_tick_labels_count_by_their_spacing(self):
        names = ["EN AW-6060-T6", "8011A-O, Folie", "5754-O/H111", "1050A, weich", "6082-T6", "5086-H116/H32"]
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.bar(range(6), [1, 2, 3, 2, 1, 2])
        ax.set_xticks(range(6))
        ax.set_xticklabels(names, rotation=25, ha="right", rotation_mode="anchor", fontsize=8)
        self.assertNotIn("text-over-text", kinds(fig))              # upright boxes overlap, the slanted text does not
        fig2, ax2 = plt.subplots(figsize=(1.2, 3))
        ax2.bar(range(6), [1, 2, 3, 2, 1, 2])
        ax2.set_xticks(range(6))
        ax2.set_xticklabels(names, rotation=25, ha="right", rotation_mode="anchor", fontsize=8)
        self.assertIn("text-over-text", kinds(fig2))                # packed this tight they do overlap

    def test_twin_axes_shared_x_not_counted_twice(self):
        fig, ax = self.curve()
        ax2 = ax.twinx()
        ax2.plot([0, 10], [1, 2], color="k")
        ax2.set_ylabel("z [A]")
        self.assertEqual(LS.layout_faults(fig), [])


class FitTextsTest(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def curve(self):
        fig, ax = plt.subplots(figsize=(4, 3))
        x = np.linspace(0, 10, 200)
        ax.plot(x, x, label="rising curve")
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        return fig, ax

    def test_value_label_at_the_edge_comes_inside(self):
        fig, ax = self.curve()
        ax.annotate("140 MPa 53.9 s", (9.8, 9.8), xytext=(5, 5), textcoords="offset points")
        ax.text(9.5, 2, "a plain text running out")
        self.assertIn("text-over-frame", kinds(fig))
        self.assertEqual(LS.fit_texts(fig), 2)
        self.assertNotIn("text-over-frame", kinds(fig))

    def test_label_in_data_coordinates_comes_inside(self):
        fig, ax = self.curve()
        ax.annotate("160.0 °C\n5.0 J/g", (9.9, 5), ha="center", va="bottom")     # no offset: text at the point
        self.assertIn("text-over-frame", kinds(fig))
        self.assertEqual(LS.fit_texts(fig), 1)
        self.assertNotIn("text-over-frame", kinds(fig))

    def test_overlapping_value_labels_go_apart(self):
        fig, ax = self.curve()
        for v in (5.0, 5.05, 5.1):
            ax.annotate(f"{v * 66:.0f} MPa", (v, v), xytext=(4, 4), textcoords="offset points")
        self.assertIn("text-over-text", kinds(fig))
        LS.fit_texts(fig)
        self.assertNotIn("text-over-text", kinds(fig))
        fig2, ax2 = self.curve()
        for v in (5.0, 5.05):
            ax2.annotate(f"{v:.2f}", (v, v), xytext=(4, 4), textcoords="offset points")
        LS.fit_texts(fig2, spread=False)
        self.assertIn("text-over-text", kinds(fig2))                # switched off: only the frame is fixed

    def test_numbers_with_leader_lines_are_stacked(self):
        fig, ax = self.curve()
        for k in range(4):                                   # curve numbers at nearly one end point, with leader lines
            ax.annotate(str(k + 1), (8, 5 + 0.02 * k), xytext=(2.5, 3 * k), textcoords="offset points",
                        arrowprops={"arrowstyle": "-", "lw": 0.4})
        self.assertIn("text-over-text", kinds(fig))
        LS.fit_texts(fig)
        self.assertNotIn("text-over-text", kinds(fig))

    def test_too_wide_label_gets_smaller_and_fits(self):
        fig, ax = self.curve()
        t = ax.text(0.2, 5, "1. Calciumoxalat-Monohydrat CaC2O4·H2O (Suzanne et al.) · HQI 99.1", fontsize=8)
        LS.fit_texts(fig)
        self.assertLess(t.get_fontsize(), 8)
        self.assertGreaterEqual(t.get_fontsize(), 6)

    def test_text_outside_on_purpose_and_clean_figure_stay(self):
        fig, ax = self.curve()
        t = ax.text(1.02, 0.5, "outside on purpose", transform=ax.transAxes)
        ax.annotate("mid", (5, 2), xytext=(4, 4), textcoords="offset points")
        self.assertEqual(LS.fit_texts(fig), 0)
        self.assertEqual(t.get_position(), (1.02, 0.5))


class ClearLegendsTest(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_legend_over_data_goes_below_and_keeps_proxy_rows(self):
        from matplotlib.lines import Line2D
        fig, ax = plt.subplots(figsize=(4, 3))
        x = np.linspace(0, 10, 200)
        ax.plot(x, np.full_like(x, 5.0), label="curve")
        ax.set_ylim(0, 10)
        key = Line2D([], [], linestyle="none", label="E_corr = -0.51 V")       # a key-figure row, no artist of its own
        ax.legend(handles=[*ax.get_legend_handles_labels()[0], key], loc="center")
        self.assertEqual(LS.clear_legends(fig), 1)
        LS.legends_below(fig)
        self.assertEqual([t.get_text() for t in ax.get_legend().get_texts()], ["curve", "E_corr = -0.51 V"])
        self.assertEqual(LS.layout_faults(fig), [])

    def test_legend_in_empty_corner_stays(self):
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.plot([0, 10], [0, 1], label="low curve")
        ax.set_ylim(0, 10)
        ax.legend(loc="upper right")
        self.assertEqual(LS.clear_legends(fig), 0)
        self.assertFalse(LS._is_below(ax.get_legend()))

    def test_bundle_moves_it(self):
        import labbundle
        fig, ax = plt.subplots(figsize=(4, 3))
        x = np.linspace(0, 10, 200)
        ax.plot(x, np.full_like(x, 5.0), label="curve")
        ax.set_ylim(0, 10)
        ax.legend(loc="center")
        b = labbundle.Bundle("test", "Test", "Test")
        b.add_figure(fig, "f", "Caption", close=False)
        b.to_dict()
        self.assertTrue(LS._is_below(ax.get_legend()))
        self.assertEqual(LS.layout_faults(fig), [])


if __name__ == "__main__":
    unittest.main()
