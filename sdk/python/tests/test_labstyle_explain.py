"""Result disclosure for chart labels: labstyle.explain names the value a label shows, value_texts carries it to the page."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import labstyle  # noqa: E402


def _boxes(fig):
    fig.canvas.draw()
    bb = fig.get_tightbbox(fig.canvas.get_renderer())
    return labstyle.value_texts(fig, bb)


class Explain(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_each_line_of_a_label_is_its_own_box_with_its_value(self):
        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1])
        ax.annotate("8 MPa\n123,4 s", (0.5, 0.5))
        labstyle.explain(ax, "8 MPa", key="Rm")
        labstyle.explain(ax, "123,4 s", key="tmax")
        boxes = _boxes(fig)
        self.assertEqual([(b["text"], b.get("key")) for b in boxes], [("8 MPa", "Rm"), ("123,4 s", "tmax")])
        self.assertLess(boxes[0]["box"][1], boxes[1]["box"][1])          # the first line above the second
        self.assertAlmostEqual(boxes[0]["box"][3], boxes[1]["box"][1], places=4)

    def test_a_legend_entry_carries_a_calculated_equation(self):
        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1], label="Gerade, R² = 0,9876")
        ax.legend()
        labstyle.explain(ax, "Gerade, R² = 0,9876", eq="R^2 = 1 - a/b", eqn="R^2 = 0{,}9876", label="R²")
        (box,) = _boxes(fig)
        self.assertEqual((box["eq"], box["eqn"], box["label"]), ("R^2 = 1 - a/b", "R^2 = 0{,}9876", "R²"))

    def test_one_text_for_two_values_is_left_to_matching(self):
        fig, ax = plt.subplots()
        ax.annotate("8 MPa", (0.2, 0.2))
        labstyle.explain(ax, "8 MPa", key="yield")
        labstyle.explain(ax, "8 MPa", key="Rm")
        self.assertNotIn("key", _boxes(fig)[0])

    def test_unexplained_labels_stay_as_before(self):
        fig, ax = plt.subplots()
        ax.annotate("Maximum 512 MPa", (0.2, 0.2))
        self.assertEqual(set(_boxes(fig)[0]), {"ax", "text", "box"})


if __name__ == "__main__":
    unittest.main()
