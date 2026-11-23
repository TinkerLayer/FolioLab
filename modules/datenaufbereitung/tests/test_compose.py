"""Composed report figure: default-off layers, the x axis as an option and a second graph joined as vector graphics."""
import base64
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python"), str(HERE)]

import labdataset as DS                          # noqa: E402
from daten import bundle as B                    # noqa: E402


def data():
    return DS.from_columns("Probe", [
        {"key": "t", "name": "Zeit", "unit": "s", "role": "x", "values": [0.0, 1.0, 2.0, 3.0, 4.0]},
        {"key": "F", "name": "Kraft", "unit": "N", "role": "y", "u": "uF", "values": [10.0, 12.0, 11.0, 13.0, 14.0]},
        {"key": "uF", "name": "u(F)", "unit": "N", "role": "uncertainty", "u_type": "u",
         "values": [0.5, 0.5, 0.5, 0.5, 0.5]},
        {"key": "T", "name": "Temperatur", "unit": "K", "role": "", "values": [300.0, 301.0, 303.0, 302.0, 304.0]}])


def build(style=None, lang="de"):
    req = {"lang": lang, **({"styles": {"vorschau": style}} if style else {})}
    d = B.build(data(), {"share": "s1", "version": 1}, req, None)
    return d, next(i for i in d["items"] if i.get("id") == "vorschau")


class Composed(unittest.TestCase):
    def test_default_off_part_enters_and_leaves_the_caption(self):
        _, off = build()
        self.assertEqual(off["caption"], "Probe: Kraft über Zeit.")
        self.assertTrue(next(p for p in off["parts"] if p["id"] == "mittel")["off"])
        _, on = build({"parts": {"mittel": {"hidden": False}}})
        self.assertIn("mit dem Mittelwert der verwendeten Zeilen", on["caption"])
        _, again = build({"parts": {"mittel": {"hidden": True}}})
        self.assertNotIn("Mittelwert", again["caption"])

    def test_band_needs_the_mean(self):
        _, it = build({"parts": {"streuung": {"hidden": False}}})
        self.assertNotIn("Standardabweichung", it["caption"])
        _, it = build({"parts": {"mittel": {"hidden": False}, "streuung": {"hidden": False}}})
        self.assertIn("Standardabweichung", it["caption"])

    def test_x_axis_option_changes_the_caption(self):
        _, it = build({"options": {"x": "T"}})
        self.assertEqual(it["caption"], "Probe: Kraft über Temperatur.")

    def test_second_graph_joins_as_vector(self):
        d, it = build({"combine": {"figure": "spalte-T", "layout": "side"}})
        self.assertTrue(it["caption"].startswith("(a) Probe: Kraft über Zeit."), it["caption"])
        self.assertIn("(b) Temperatur über Zeit.", it["caption"])
        pdf = base64.b64decode(d["files"]["fig/vorschau.pdf"])
        self.assertNotIn(b"/Subtype /Image", pdf)

    def test_uncertainty_panel_cites_its_source(self):
        _, it = build({"combine": {"figure": "unsicherheit", "layout": "stack"}})
        self.assertIn("(b) Standardunsicherheit u von Kraft über Zeit", it["caption"])
        self.assertIn("unc-jcgm100", it["cites"])

    def test_english(self):
        _, it = build({"parts": {"mittel": {"hidden": False}}}, "en")
        self.assertIn("with the mean of the rows used", it["caption"])


if __name__ == "__main__":
    unittest.main()
